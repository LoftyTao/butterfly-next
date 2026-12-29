# coding: utf-8
"""First-class indoor CFD Room (subclass of Zone with canonical schema role='room')."""
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.plane import Plane
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
from ladybug_geometry.geometry3d.polyface import Polyface3D

from .boundarycondition import BoundaryCondition, WallBC, bc_from_name
from .face import get_surface_type_from_normal, infer_surface_type_from_normal
from .geometry import BoundingBox3D, coerce_point3d
from .surface import BoundarySurface
from .typing import clean_identifier, float_strictly_positive, is_text
from .zone import Zone

_BOX_FACE_SUFFIXES = (
    'floor',
    'wall_north',
    'wall_east',
    'wall_south',
    'wall_west',
    'roof',
)


def _resolve_bc(bc_spec):
    """Resolve None, a shorthand string, or a BoundaryCondition into a fresh BC object."""
    if bc_spec is None:
        return WallBC(no_slip=True)
    if is_text(bc_spec):
        return bc_from_name(bc_spec)
    if isinstance(bc_spec, BoundaryCondition):
        return bc_spec.duplicate()
    raise TypeError(
        'boundary_condition must be a BoundaryCondition, shorthand string, or None. '
        'Got {}.'.format(type(bc_spec))
    )


def _unique_face_id(room_id, suffix, used_ids):
    """Build a unique OpenFOAM-safe face identifier <= 64 chars."""
    base = clean_identifier(room_id, max_length=48)
    suf = clean_identifier(suffix, max_length=15)
    candidate = '{}_{}'.format(base, suf)
    if len(candidate) > 64:
        candidate = candidate[:64]
    if candidate not in used_ids:
        used_ids.add(candidate)
        return candidate
    idx = 1
    while True:
        tag = '_{}'.format(idx)
        trimmed = candidate[: 64 - len(tag)] + tag
        if trimmed not in used_ids:
            used_ids.add(trimmed)
            return trimmed
        idx += 1


def _build_polyface(face3ds, tolerance=0.01):
    """Attempt to build a Polyface3D from Face3D sequence, returning None on failure."""
    if not face3ds:
        return None
    tol = float(tolerance) if tolerance is not None and float(tolerance) > 0.0 else 0.01
    try:
        pf = Polyface3D.from_faces(tuple(face3ds), tol)
        if not pf.is_solid:
            try:
                pf_merged = pf.merge_overlapping_edges(tol)
                if pf_merged.is_solid:
                    pf = pf_merged
            except Exception:
                pass
        return pf
    except Exception:
        return None


def _compute_interior_point(polyface, face3ds, bounding_box):
    """Compute a guaranteed interior Point3D for a closed room (centroid fallback if open)."""
    if polyface is not None:
        center = polyface.center
        if polyface.is_solid:
            try:
                if polyface.is_point_inside(center):
                    return center
            except Exception:
                return center
            # Non-convex solid (e.g. L/U-shaped room): probe slightly inward from face centers
            dx = polyface.max.x - polyface.min.x
            dy = polyface.max.y - polyface.min.y
            dz = polyface.max.z - polyface.min.z
            diag = max(dx, dy, dz, 1e-3)
            for face in polyface.faces:
                fc = face.center
                fn = face.normal
                for frac in (0.05, 0.01, 0.1, 0.002):
                    step = frac * diag
                    for sign in (-1.0, 1.0):
                        cand = Point3D(
                            fc.x + sign * step * fn.x,
                            fc.y + sign * step * fn.y,
                            fc.z + sign * step * fn.z,
                        )
                        try:
                            if polyface.is_point_inside(cand):
                                return cand
                        except Exception:
                            pass
        return center

    if face3ds:
        n = float(len(face3ds))
        cx = sum(f.center.x for f in face3ds) / n
        cy = sum(f.center.y for f in face3ds) / n
        cz = sum(f.center.z for f in face3ds) / n
        return Point3D(cx, cy, cz)

    if bounding_box is not None:
        return bounding_box.center

    return None


def _extract_face3ds_from_surface(surf):
    """Return list of Face3D geometries representing a BoundarySurface."""
    geo = surf.geometry
    if isinstance(geo, Face3D):
        return [geo]
    if isinstance(geo, Mesh3D):
        faces = []
        for p0, p1, p2 in surf.triangles():
            try:
                faces.append(Face3D([p0, p1, p2]))
            except Exception:
                pass
        return faces
    return []


class Room(Zone):
    """A first-class indoor CFD Room volume enclosed by BoundarySurface (Face) patches.

    Subclasses ``Zone`` with canonical schema ``role='room'`` so ``to_dict()`` emits a
    strictly valid ``butterfly-schema`` ``Zone`` dictionary (``type='Zone'``,
    ``role='room'``) with zero breaking wire-format changes.

    Args:
        identifier: OpenFOAM-safe room / cellZone identifier.
        faces: Optional sequence of ``BoundarySurface`` (``Face``) and/or ``Face3D``
            objects enclosing the room.
        boundary_condition: Optional default ``BoundaryCondition`` (or shorthand string)
            applied when wrapping raw ``Face3D`` objects (ignored for pre-built
            ``BoundarySurface`` objects). Defaults to ``WallBC(no_slip=True)``.
        heat_source_w: Optional total volumetric sensible heat source [W].
        heat_source_w_m3: Optional volumetric sensible heat density [W/m3].
        porosity: Optional porous void fraction in (0, 1].
        location_point: Optional interior ``Point3D`` for ``snappyHexMesh`` / cellZone.
            Auto-computed at the room's interior centroid if omitted.
        bounding_box: Optional ``BoundingBox3D`` (auto-computed from faces if omitted).
        darcy_coeff: Optional Darcy viscous resistance vector ``(dx, dy, dz)`` [1/m2].
        forchheimer_coeff: Optional Forchheimer inertial resistance ``(fx, fy, fz)`` [1/m].
        refinement_level: 2-tuple ``(min_level, max_level)`` for raw ``Face3D`` wrapping.
        n_surface_layers: Boundary layer count for raw ``Face3D`` wrapping.
        tolerance: Geometric merge tolerance for closed-solid detection (default ``0.01``).
        role: Canonical ``'room'`` (also accepts alias ``'indoor_room'`` normalized to
            ``'room'``).
        display_name: Optional human-readable room name.
        user_data: Optional JSON-serializable metadata dictionary.
    """
    __slots__ = ('_boundary_surfaces', '_polyface')

    def __init__(
        self,
        identifier,
        faces=None,
        boundary_condition=None,
        heat_source_w=None,
        heat_source_w_m3=None,
        porosity=None,
        location_point=None,
        bounding_box=None,
        darcy_coeff=None,
        forchheimer_coeff=None,
        refinement_level=(0, 0),
        n_surface_layers=0,
        tolerance=0.01,
        role='room',
        display_name=None,
        user_data=None,
    ):
        norm_role = 'room' if role in ('room', 'indoor_room', None) else role
        if norm_role != 'room':
            raise ValueError(
                "Room role must be 'room' (or alias 'indoor_room'). Got {!r}.".format(role)
            )

        bf_surfaces = []
        face3ds = []
        used_ids = set()

        if faces is not None:
            raw_faces = tuple(faces)
            for item in raw_faces:
                if isinstance(item, BoundarySurface):
                    bf_surfaces.append(item)
                    used_ids.add(item.identifier)
                    face3ds.extend(_extract_face3ds_from_surface(item))
                elif isinstance(item, Face3D):
                    stype = infer_surface_type_from_normal(item.normal)
                    surf_id = _unique_face_id(identifier, stype.lower(), used_ids)
                    bc_obj = _resolve_bc(boundary_condition)
                    bf_surf = BoundarySurface(
                        identifier=surf_id,
                        geometry=item,
                        boundary_condition=bc_obj,
                        surface_type=stype,
                        refinement_level=refinement_level,
                        n_surface_layers=n_surface_layers,
                    )
                    bf_surfaces.append(bf_surf)
                    face3ds.append(item)
                else:
                    raise TypeError(
                        'Room faces must be BoundarySurface (Face) or Face3D objects. '
                        'Got {}.'.format(type(item))
                    )

        polyface = _build_polyface(face3ds, tolerance=tolerance)

        # Compute bounding_box early if needed for interior location_point fallback
        eff_bbox = bounding_box
        if eff_bbox is None and bf_surfaces and not face3ds:
            pts = []
            for s in bf_surfaces:
                pts.append(s.min)
                pts.append(s.max)
            eff_bbox = BoundingBox3D.from_points(pts)

        eff_loc = location_point
        if eff_loc is None:
            eff_loc = _compute_interior_point(polyface, face3ds, eff_bbox)

        super(Room, self).__init__(
            identifier=identifier,
            role='room',
            faces=face3ds if face3ds else None,
            bounding_box=eff_bbox,
            porosity=porosity,
            darcy_coeff=darcy_coeff,
            forchheimer_coeff=forchheimer_coeff,
            heat_source_w_m3=heat_source_w_m3,
            heat_source_w=heat_source_w,
            location_point=eff_loc,
            display_name=display_name,
            user_data=user_data,
        )
        self._boundary_surfaces = tuple(bf_surfaces)
        self._polyface = polyface

    @classmethod
    def from_faces(
        cls,
        identifier,
        faces,
        boundary_condition=None,
        heat_source_w=None,
        heat_source_w_m3=None,
        porosity=None,
        location_point=None,
        refinement_level=(0, 0),
        n_surface_layers=0,
        tolerance=0.01,
        display_name=None,
        user_data=None,
    ):
        """Construct a Room from a non-empty sequence of Face/BoundarySurface or Face3D objects.

        When ``BoundarySurface`` (``Face``) objects are passed, their exact objects
        (including custom BCs, surface types, refinement levels, and metadata) are
        preserved on ``room.boundary_surfaces`` while their ``Face3D`` geometries are
        stored on ``Zone.faces``.
        """
        face_tuple = tuple(faces)
        if not face_tuple:
            raise ValueError('Room.from_faces requires at least one face.')
        return cls(
            identifier=identifier,
            faces=face_tuple,
            boundary_condition=boundary_condition,
            heat_source_w=heat_source_w,
            heat_source_w_m3=heat_source_w_m3,
            porosity=porosity,
            location_point=location_point,
            refinement_level=refinement_level,
            n_surface_layers=n_surface_layers,
            tolerance=tolerance,
            display_name=display_name,
            user_data=user_data,
        )

    @classmethod
    def from_polyface3d(
        cls,
        identifier,
        polyface,
        roof_angle=60.0,
        floor_angle=120.0,
        boundary_condition=None,
        default_bc=None,
        refinement_level=(0, 0),
        n_surface_layers=0,
        heat_source_w=None,
        heat_source_w_m3=None,
        porosity=None,
        location_point=None,
        display_name=None,
        user_data=None,
    ):
        """Construct a Room by exploding a ``ladybug_geometry`` ``Polyface3D`` solid.

        Auto-classifies each face as ``'Roof'``, ``'Floor'``, or ``'Wall'`` via
        ``get_surface_type_from_normal`` and assigns an interior ``location_point``
        when omitted.
        """
        if not isinstance(polyface, Polyface3D):
            raise TypeError('Expected ladybug_geometry Polyface3D. Got {}.'.format(type(polyface)))
        bc_spec = boundary_condition if boundary_condition is not None else default_bc
        bf_faces = []
        used_ids = set()
        for idx, face3d in enumerate(polyface.faces):
            stype = get_surface_type_from_normal(
                face3d.normal, roof_angle=roof_angle, floor_angle=floor_angle
            )
            surf_id = _unique_face_id(identifier, '{}_{}'.format(stype.lower(), idx), used_ids)
            bf_faces.append(
                BoundarySurface(
                    identifier=surf_id,
                    geometry=face3d,
                    boundary_condition=_resolve_bc(bc_spec),
                    surface_type=stype,
                    refinement_level=refinement_level,
                    n_surface_layers=n_surface_layers,
                )
            )
        eff_loc = location_point
        if eff_loc is None:
            eff_loc = _compute_interior_point(polyface, polyface.faces, None)
        room = cls(
            identifier=identifier,
            faces=bf_faces,
            heat_source_w=heat_source_w,
            heat_source_w_m3=heat_source_w_m3,
            porosity=porosity,
            location_point=eff_loc,
            tolerance=0.0,
            display_name=display_name,
            user_data=user_data,
        )
        room._polyface = polyface
        return room

    @classmethod
    def from_box(
        cls,
        identifier,
        origin=(0.0, 0.0, 0.0),
        width=4.0,
        depth=4.0,
        height=3.0,
        boundary_condition=None,
        refinement_level=(0, 0),
        n_surface_layers=0,
        heat_source_w=None,
        heat_source_w_m3=None,
        porosity=None,
        location_point=None,
        display_name=None,
        user_data=None,
    ):
        """Construct a rectangular box Room aligned to the global XYZ axes.

        Args:
            identifier: OpenFOAM-safe room identifier.
            origin: Minimum corner ``Point3D`` or ``(x, y, z)`` tuple (default ``(0, 0, 0)``).
            width: Box extent along X [m] (> 0, default ``4.0``).
            depth: Box extent along Y [m] (> 0, default ``4.0``).
            height: Box extent along Z [m] (> 0, default ``3.0``).
            boundary_condition: Optional default ``BoundaryCondition`` or shorthand string
                for all 6 box faces (duplicated per face; default ``WallBC(no_slip=True)``).
            refinement_level: 2-tuple ``(min_level, max_level)`` for box faces.
            n_surface_layers: Boundary layer count for box faces.
            heat_source_w: Optional total volumetric sensible heat source [W].
            heat_source_w_m3: Optional volumetric sensible heat density [W/m3].
            porosity: Optional porous void fraction in (0, 1].
            location_point: Optional interior ``Point3D`` override (defaults to box center).
            display_name: Optional human-readable label.
            user_data: Optional metadata dictionary.
        """
        origin_pt = coerce_point3d(origin, 'origin')
        w = float_strictly_positive(width, 'width')
        d = float_strictly_positive(depth, 'depth')
        h = float_strictly_positive(height, 'height')

        base_plane = Plane(Vector3D(0.0, 0.0, 1.0), origin_pt, Vector3D(1.0, 0.0, 0.0))
        polyface = Polyface3D.from_box(w, d, h, base_plane)

        bf_faces = []
        used_ids = set()
        for idx, face3d in enumerate(polyface.faces):
            suffix = _BOX_FACE_SUFFIXES[idx] if idx < len(_BOX_FACE_SUFFIXES) else 'face_{}'.format(idx)
            surf_id = _unique_face_id(identifier, suffix, used_ids)
            stype = infer_surface_type_from_normal(face3d.normal)
            bf_faces.append(
                BoundarySurface(
                    identifier=surf_id,
                    geometry=face3d,
                    boundary_condition=_resolve_bc(boundary_condition),
                    surface_type=stype,
                    refinement_level=refinement_level,
                    n_surface_layers=n_surface_layers,
                )
            )

        eff_loc = location_point
        if eff_loc is None:
            eff_loc = Point3D(
                origin_pt.x + 0.5 * w,
                origin_pt.y + 0.5 * d,
                origin_pt.z + 0.5 * h,
            )

        room = cls(
            identifier=identifier,
            faces=bf_faces,
            heat_source_w=heat_source_w,
            heat_source_w_m3=heat_source_w_m3,
            porosity=porosity,
            location_point=eff_loc,
            tolerance=0.0,
            display_name=display_name,
            user_data=user_data,
        )
        room._polyface = polyface
        return room

    @classmethod
    def from_dict(cls, data):
        """Deserialize a Room from a canonical ``Zone`` (``role='room'``) or ``Room`` dict."""
        dtype = data.get('type')
        if dtype not in ('Zone', 'Room'):
            raise ValueError('Expected Zone or Room dict, got type={!r}.'.format(dtype))
        raw_role = data.get('role', 'room')
        if raw_role not in ('room', 'indoor_room', None):
            raise ValueError('Expected Zone dict with role="room", got {!r}.'.format(raw_role))
        faces = [Face3D.from_dict(f) for f in data['faces']] if data.get('faces') else None
        bbox = BoundingBox3D.from_dict(data['bounding_box']) if data.get('bounding_box') else None
        loc = Point3D.from_dict(data['location_point']) if data.get('location_point') else None
        obj = cls(
            identifier=data['identifier'],
            faces=faces,
            bounding_box=bbox,
            porosity=data.get('porosity'),
            darcy_coeff=data.get('darcy_coeff'),
            forchheimer_coeff=data.get('forchheimer_coeff'),
            heat_source_w_m3=data.get('heat_source_w_m3'),
            heat_source_w=data.get('heat_source_w'),
            location_point=loc,
            display_name=data.get('display_name'),
            user_data=data.get('user_data'),
        )
        # Preserve explicit None location_point if serialized as None in dict
        if 'location_point' in data and data['location_point'] is None:
            obj._location_point = None
        if 'properties' in data and data['properties'] is not None:
            obj._properties._load_extension_attr_from_dict(data['properties'])
        return obj

    @Zone.role.setter
    def role(self, value):
        norm = 'room' if value in ('room', 'indoor_room') else value
        if norm != 'room':
            raise ValueError(
                "Room role must be 'room' (or alias 'indoor_room'). Got {!r}.".format(value)
            )
        self._role = 'room'

    @property
    def boundary_surfaces(self):
        """Tuple of enclosing ``BoundarySurface`` (``Face``) objects."""
        return self._boundary_surfaces

    @property
    def location_in_mesh(self):
        """Alias for interior ``location_point`` ``Point3D`` (for snappyHexMesh)."""
        return self._location_point

    @location_in_mesh.setter
    def location_in_mesh(self, value):
        self.location_point = value

    @property
    def polyface(self):
        """Underlying ``Polyface3D`` shell if constructed from faces, else None."""
        return self._polyface

    @property
    def geometry(self):
        """Alias for ``polyface`` (matching ``honeybee.room.Room.geometry``)."""
        return self._polyface

    @property
    def volume_estimate(self):
        """Estimated room volume in model cubic units (exact Polyface3D volume if solid)."""
        if self._polyface is not None and self._polyface.is_solid:
            try:
                return float(abs(self._polyface.volume))
            except Exception:
                pass
        if self._bounding_box is not None:
            return float(self._bounding_box.volume)
        return 0.0

    @property
    def volume(self):
        """Alias for ``volume_estimate``."""
        return self.volume_estimate

    @property
    def floor_area_estimate(self):
        """Estimated floor area in model square units."""
        floor_area = 0.0
        for surf in self._boundary_surfaces:
            if surf.surface_type == 'Floor':
                floor_area += float(surf.area)
        if floor_area > 0.0:
            return floor_area
        if self._faces:
            for f in self._faces:
                if infer_surface_type_from_normal(f.normal) == 'Floor':
                    floor_area += float(f.area)
            if floor_area > 0.0:
                return floor_area
        if self._bounding_box is not None:
            return float(self._bounding_box.dx * self._bounding_box.dy)
        return 0.0

    @property
    def floor_area(self):
        """Alias for ``floor_area_estimate``."""
        return self.floor_area_estimate

    def check_solid(self, tolerance=0.01, raise_exception=False):
        """Check whether this Room's faces form a closed solid volume.

        Args:
            tolerance: Distance tolerance for vertex/edge matching (default ``0.01``).
            raise_exception: If True, raise ``ValueError`` when not a closed solid.

        Returns:
            ``True`` if closed solid, else ``False``.
        """
        pf = self._polyface
        if pf is None and self._faces:
            pf = _build_polyface(self._faces, tolerance=tolerance)
            self._polyface = pf
        is_closed = bool(pf is not None and pf.is_solid)
        if not is_closed and raise_exception:
            raise ValueError(
                'Room "{}" does not form a closed solid volume within tolerance {}.'.format(
                    self.display_name, tolerance
                )
            )
        return is_closed

    def move(self, moving_vec, _skip_surfaces=None):
        """Translate this Room and its enclosing faces along a 3D vector."""
        super(Room, self).move(moving_vec)
        if self._polyface is not None:
            self._polyface = self._polyface.move(moving_vec)
        for surf in self._boundary_surfaces:
            if _skip_surfaces is None or id(surf) not in _skip_surfaces:
                surf.move(moving_vec)

    def scale(self, factor, origin=None, _skip_surfaces=None):
        """Scale this Room and its enclosing faces by a factor from an origin."""
        super(Room, self).scale(factor, origin)
        if self._polyface is not None:
            self._polyface = self._polyface.scale(factor, origin)
        for surf in self._boundary_surfaces:
            if _skip_surfaces is None or id(surf) not in _skip_surfaces:
                surf.scale(factor, origin)

    def to_dict(self, abridged=False, include=None):
        """Emit canonical ``Zone`` dict (``type='Zone'``, ``role='room'``) for strict schema compatibility."""
        base = super(Room, self).to_dict(abridged=abridged, include=include)
        base['type'] = 'Zone'
        base['role'] = 'room'
        return base

    def __copy__(self):
        dup_surfs = tuple(s.duplicate() for s in self._boundary_surfaces)
        new_obj = Room(
            identifier=self._identifier,
            faces=dup_surfs if dup_surfs else self._faces,
            bounding_box=None if self._bounding_box is None else self._bounding_box.duplicate(),
            porosity=self._porosity,
            darcy_coeff=self._darcy_coeff,
            forchheimer_coeff=self._forchheimer_coeff,
            heat_source_w_m3=self._heat_source_w_m3,
            heat_source_w=self._heat_source_w,
            location_point=self._location_point,
            tolerance=0.0,
            display_name=self._display_name,
            user_data=None if self._user_data is None else dict(self._user_data),
        )
        new_obj._polyface = None if self._polyface is None else self._polyface.duplicate()
        new_obj._location_point = self._location_point
        new_obj._properties._duplicate_extension_attr(self._properties)
        return new_obj

    def __repr__(self):
        return 'Room: {} [{} faces]'.format(self.display_name, len(self._boundary_surfaces))


__all__ = ['Room']
