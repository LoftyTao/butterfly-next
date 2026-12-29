# coding: utf-8
"""Unified Butterfly CFD Model with bfjson serialization, diagnostics, and Honeybee translation."""
import io
import json
import math
import os
from collections import defaultdict

from ._base import _Base
from .boundarycondition import ABLInletBC, OpeningBC, RecirculationBC, WallBC
from .geometry import BoundingBox3D
from .mesh import MeshSettings, SnappyHexMeshSettings
from .probe import PostProcessSettings
from .properties import ModelProperties
from .refinement import RefinementRegion
from .room import Room
from .solver import IndoorAirflowRecipe, OutdoorWindRecipe, SolverSettings
from .surface import BoundarySurface
from .typing import clean_identifier, float_strictly_positive
from .units import UNITS, conversion_factor_to_meters
from .zone import Zone

STUDY_TYPES = ('outdoor', 'indoor', 'umcf')
SCHEMA_VERSION = '0.1.0'


def _unique_id(base_name, used_ids):
    """Return a unique OpenFOAM-safe identifier not present in ``used_ids``."""
    candidate = clean_identifier(base_name)
    if candidate not in used_ids:
        used_ids.add(candidate)
        return candidate
    idx = 1
    while True:
        suffix = '_{}'.format(idx)
        trimmed = candidate[: 64 - len(suffix)] + suffix
        if trimmed not in used_ids:
            used_ids.add(trimmed)
            return trimmed
        idx += 1


def _quantized_point_key(pt, decimals=4):
    return (round(pt.x, decimals), round(pt.y, decimals), round(pt.z, decimals))


class Model(_Base):
    """Unified Butterfly CFD Model container (root ``.bfjson`` object).

    Args:
        identifier: OpenFOAM-safe model identifier.
        surfaces: Optional sequence of ``BoundarySurface`` objects.
        zones: Optional sequence of ``Zone`` objects.
        refinement_regions: Optional sequence of ``RefinementRegion`` objects.
        mesh_settings: Optional ``MeshSettings`` (defaults to ``MeshSettings()``).
        solver_settings: Optional ``SolverSettings`` (defaults to ``SolverSettings()``).
        post_process: Optional ``PostProcessSettings`` (defaults to ``PostProcessSettings()``).
        study_type: ``'outdoor'``, ``'indoor'``, or ``'umcf'`` (default ``'outdoor'``).
        units: Length units system (default ``'Meters'``).
        tolerance: Geometric distance tolerance in model units (default ``0.01``).
        angle_tolerance: Geometric angle tolerance in degrees (default ``1.0``).
        version: Schema version string (default ``'0.1.0'``).
        display_name: Optional human-readable model name.
        user_data: Optional metadata dictionary.
    """
    __slots__ = (
        '_surfaces', '_zones', '_refinement_regions', '_mesh_settings',
        '_solver_settings', '_post_process', '_study_type', '_units',
        '_tolerance', '_angle_tolerance', '_version',
    )

    def __init__(
        self,
        identifier,
        surfaces=(),
        zones=(),
        refinement_regions=(),
        mesh_settings=None,
        solver_settings=None,
        post_process=None,
        study_type='outdoor',
        units='Meters',
        tolerance=0.01,
        angle_tolerance=1.0,
        version=SCHEMA_VERSION,
        display_name=None,
        user_data=None,
        rooms=(),
        faces=(),
    ):
        super(Model, self).__init__(identifier, display_name=display_name, user_data=user_data)
        self._surfaces = []
        for s in surfaces:
            self.add_surface(s)
        for f in faces:
            self.add_surface(f)
        self._zones = []
        for z in zones:
            self.add_zone(z)
        for rm in rooms:
            self.add_room(rm)
        self._refinement_regions = []
        for r in refinement_regions:
            self.add_refinement_region(r)
        self.mesh_settings = mesh_settings if mesh_settings is not None else MeshSettings()
        self.solver_settings = solver_settings if solver_settings is not None else SolverSettings()
        self.post_process = post_process if post_process is not None else PostProcessSettings()
        self.study_type = study_type
        self.units = units
        self.tolerance = tolerance
        self.angle_tolerance = angle_tolerance
        self._version = str(version)
        self._properties = ModelProperties(self)

    @classmethod
    def from_dict(cls, data):
        """Deserialize a Model from a dictionary (``.bfjson`` payload)."""
        if data.get('type') != 'Model':
            raise ValueError('Expected Model dict, got type={!r}.'.format(data.get('type')))
        surfaces = [BoundarySurface.from_dict(s) for s in data.get('surfaces', ())]
        zones = [Zone.from_dict(z) for z in data.get('zones', ())]
        refinements = [RefinementRegion.from_dict(r) for r in data.get('refinement_regions', ())]
        mesh_settings = (
            MeshSettings.from_dict(data['mesh_settings'])
            if data.get('mesh_settings')
            else MeshSettings()
        )
        solver_settings = (
            SolverSettings.from_dict(data['solver_settings'])
            if data.get('solver_settings')
            else SolverSettings()
        )
        post_process = (
            PostProcessSettings.from_dict(data['post_process'])
            if data.get('post_process')
            else PostProcessSettings()
        )
        model = cls(
            identifier=data['identifier'],
            surfaces=surfaces,
            zones=zones,
            refinement_regions=refinements,
            mesh_settings=mesh_settings,
            solver_settings=solver_settings,
            post_process=post_process,
            study_type=data.get('study_type', 'outdoor'),
            units=data.get('units', 'Meters'),
            tolerance=data.get('tolerance', 0.01),
            angle_tolerance=data.get('angle_tolerance', 1.0),
            version=data.get('version', SCHEMA_VERSION),
            display_name=data.get('display_name'),
            user_data=data.get('user_data'),
        )
        if 'properties' in data and data['properties'] is not None:
            model._properties.apply_properties_from_dict(data)
        return model

    @classmethod
    def from_bfjson(cls, file_path):
        """Load a Butterfly Model from a ``.bfjson`` file on disk."""
        with io.open(file_path, 'r', encoding='utf-8') as fp:
            data = json.load(fp)
        return cls.from_dict(data)

    @classmethod
    def from_rooms_and_faces(
        cls,
        identifier,
        rooms=None,
        faces=None,
        zones=None,
        refinement_regions=(),
        mesh_settings=None,
        solver_settings=None,
        post_process=None,
        study_type=None,
        units='Meters',
        tolerance=0.01,
        angle_tolerance=1.0,
        version=SCHEMA_VERSION,
        display_name=None,
        user_data=None,
    ):
        """Build a Model from optional ``rooms`` and/or explicit ``faces``.

        Any explicit ``Face`` (``BoundarySurface``) in ``faces`` whose ``identifier``
        matches a face belonging to a ``Room`` in ``rooms`` cleanly overrides that
        room face (deduplicating by identifier while preserving deterministic order).
        This enables the standard Ladybug Tools split-modify-rejoin workflow:
        ``BF Room -> BF Filter Faces -> BF Set BC -> BF Model(rooms_, faces_)``.

        Args:
            identifier: OpenFOAM-safe model identifier.
            rooms: Optional sequence of ``Room`` (or ``Zone`` with ``role='room'``).
            faces: Optional sequence of explicit ``Face`` (``BoundarySurface``) objects.
            zones: Optional additional non-room ``Zone`` objects.
            refinement_regions: Optional sequence of ``RefinementRegion`` objects.
            mesh_settings: Optional ``MeshSettings``. When ``study_type`` resolves to
                ``'indoor'``, ``backend == 'snappyHexMesh'``, and ``location_in_mesh``
                is unset, auto-injects the first room's ``location_point`` onto a copy.
            solver_settings: Optional ``SolverSettings``.
            post_process: Optional ``PostProcessSettings``.
            study_type: ``'outdoor'``, ``'indoor'``, or ``'umcf'``. If omitted (None),
                auto-defaults to ``'indoor'`` when ``rooms`` is non-empty and no face
                has ``ABLInletBC``, otherwise ``'outdoor'``.
            units: Length units system (default ``'Meters'``).
            tolerance: Geometric distance tolerance (default ``0.01``).
            angle_tolerance: Geometric angle tolerance in degrees (default ``1.0``).
            version: Schema version string.
            display_name: Optional human-readable label.
            user_data: Optional metadata dictionary.

        Returns:
            A deduplicated Butterfly ``Model``.
        """
        room_list = tuple(rooms) if rooms is not None else ()
        face_list = tuple(faces) if faces is not None else ()
        extra_zones = tuple(zones) if zones is not None else ()

        for rm in room_list:
            if not isinstance(rm, Zone):
                raise TypeError('Expected Room or Zone(role="room"). Got {}.'.format(type(rm)))
            if rm.role != 'room':
                raise ValueError(
                    'All items in rooms must have role="room". Got {!r} on {!r}.'.format(
                        rm.role, rm.identifier
                    )
                )

        # Merge faces with explicit-face override precedence and deduplication by ID
        ordered_surf_ids = []
        surf_by_id = {}
        for rm in room_list:
            for surf in getattr(rm, 'boundary_surfaces', ()):
                if surf.identifier not in surf_by_id:
                    ordered_surf_ids.append(surf.identifier)
                surf_by_id[surf.identifier] = surf

        for face in face_list:
            if not isinstance(face, BoundarySurface):
                raise TypeError('Expected Face/BoundarySurface. Got {}.'.format(type(face)))
            if face.identifier not in surf_by_id:
                ordered_surf_ids.append(face.identifier)
            surf_by_id[face.identifier] = face

        merged_surfaces = [surf_by_id[sid] for sid in ordered_surf_ids]

        # Merge rooms + extra zones, deduplicating by identifier
        ordered_zone_ids = []
        zone_by_id = {}
        for rm in room_list:
            if rm.identifier not in zone_by_id:
                ordered_zone_ids.append(rm.identifier)
            zone_by_id[rm.identifier] = rm
        for z in extra_zones:
            if not isinstance(z, Zone):
                raise TypeError('Expected Zone. Got {}.'.format(type(z)))
            if z.identifier not in zone_by_id:
                ordered_zone_ids.append(z.identifier)
            zone_by_id[z.identifier] = z

        merged_zones = [zone_by_id[zid] for zid in ordered_zone_ids]

        # Smart study_type default when omitted
        if study_type is None:
            has_abl = any(isinstance(s.boundary_condition, ABLInletBC) for s in merged_surfaces)
            eff_study_type = 'indoor' if (room_list and not has_abl) else 'outdoor'
        else:
            eff_study_type = study_type

        # Auto-inject room interior location_point for indoor snappyHexMesh if unset
        eff_mesh = mesh_settings
        if eff_study_type == 'indoor' and room_list:
            room_loc = None
            for rm in room_list:
                if rm.location_point is not None:
                    room_loc = rm.location_point
                    break
            if room_loc is not None:
                cand_mesh = mesh_settings.duplicate() if mesh_settings is not None else MeshSettings()
                if cand_mesh.backend == 'snappyHexMesh':
                    if cand_mesh.snappy_hex_mesh is None:
                        cand_mesh.snappy_hex_mesh = SnappyHexMeshSettings(location_in_mesh=room_loc)
                        eff_mesh = cand_mesh
                    elif cand_mesh.snappy_hex_mesh.location_in_mesh is None:
                        cand_mesh.snappy_hex_mesh.location_in_mesh = room_loc
                        eff_mesh = cand_mesh

        return cls(
            identifier=identifier,
            surfaces=merged_surfaces,
            zones=merged_zones,
            refinement_regions=refinement_regions,
            mesh_settings=eff_mesh,
            solver_settings=solver_settings,
            post_process=post_process,
            study_type=eff_study_type,
            units=units,
            tolerance=tolerance,
            angle_tolerance=angle_tolerance,
            version=version,
            display_name=display_name,
            user_data=user_data,
        )

    @classmethod
    def from_honeybee(
        cls,
        hb_model,
        mode='indoor',
        include_shades=True,
        operable_as_opening=True,
    ):
        """Translate a ``honeybee.model.Model`` into a Butterfly ``Model`` in SI meters.

        Key guarantees:
            - Uses ``face.punched_geometry`` so apertures/doors never produce coplanar
              overlapping triangles in STL/snappyHexMesh.
            - Normalizes all geometry and tolerance to SI ``Meters`` regardless of the
              input Honeybee model's unit system.
            - Preserves upstream traceability in ``user_data['hb_identifier']`` and
              ``user_data['hb_parent_room']``.

        Args:
            hb_model: A ``honeybee.model.Model`` instance.
            mode: ``'indoor'``, ``'outdoor'``, or ``'umcf'`` (default ``'indoor'``).
            include_shades: Include indoor shades (indoor mode) or outdoor/orphaned
                shades (outdoor/umcf mode). (Default: True).
            operable_as_opening: In indoor mode, assign ``OpeningBC`` to operable
                apertures instead of ``WallBC``. (Default: True).

        Returns:
            A Butterfly ``Model`` normalized to ``units='Meters'``.
        """
        if mode not in STUDY_TYPES:
            raise ValueError('Invalid mode {!r}. Choose from: {}'.format(mode, ', '.join(STUDY_TYPES)))

        hb_units = getattr(hb_model, 'units', 'Meters')
        scale_to_m = conversion_factor_to_meters(hb_units)
        hb_tol = getattr(hb_model, 'tolerance', 0.01) * scale_to_m
        hb_ang_tol = getattr(hb_model, 'angle_tolerance', 1.0)

        used_surf_ids = set()
        used_zone_ids = set()
        surfaces = []
        zones = []

        def _scale_face(face3d):
            return face3d.scale(scale_to_m) if scale_to_m != 1.0 else face3d

        def _map_face_type(hb_face_type_name):
            mapping = {
                'Wall': 'Wall',
                'Floor': 'Floor',
                'RoofCeiling': 'Roof',
            }
            return mapping.get(hb_face_type_name, 'Wall')

        rooms = getattr(hb_model, 'rooms', ()) or ()
        for room in rooms:
            room_id = _unique_id(room.identifier, used_zone_ids)
            room_faces_scaled = []
            room_bf_surfaces = []
            for face in getattr(room, 'faces', ()):
                ftype_name = type(face.type).__name__
                bc_name = type(face.boundary_condition).__name__

                # Indoor mode removes internal AirBoundary partitions so connected rooms merge
                if mode == 'indoor' and ftype_name == 'AirBoundary':
                    continue
                # Outdoor / UMCF mode keeps only exterior building envelope faces
                if mode in ('outdoor', 'umcf') and bc_name not in ('Outdoors', 'Ground'):
                    continue

                punched = _scale_face(face.punched_geometry)
                room_faces_scaled.append(punched)

                surf_id = _unique_id(face.identifier, used_surf_ids)
                if bc_name == 'Ground' and mode in ('outdoor', 'umcf'):
                    surf_type = 'Ground'
                    bc = WallBC(no_slip=True, roughness_z0=0.1)
                else:
                    surf_type = _map_face_type(ftype_name)
                    bc = WallBC(no_slip=True)

                bf_face = BoundarySurface(
                    identifier=surf_id,
                    geometry=punched,
                    boundary_condition=bc,
                    surface_type=surf_type,
                    display_name=getattr(face, 'display_name', None),
                    user_data={
                        'hb_identifier': face.identifier,
                        'hb_parent_room': room.identifier,
                        'hb_boundary_condition': bc_name,
                    },
                )
                surfaces.append(bf_face)
                room_bf_surfaces.append(bf_face)

                # Separate non-overlapping Aperture surfaces
                for ap in getattr(face, 'apertures', ()):
                    ap_geo = _scale_face(ap.geometry)
                    ap_id = _unique_id(ap.identifier, used_surf_ids)
                    is_op = bool(getattr(ap, 'is_operable', False))
                    if mode == 'indoor' and operable_as_opening and is_op:
                        ap_bc = OpeningBC()
                        ap_stype = 'Opening'
                    else:
                        ap_bc = WallBC(no_slip=True)
                        ap_stype = 'Window'
                    ap_surf = BoundarySurface(
                        identifier=ap_id,
                        geometry=ap_geo,
                        boundary_condition=ap_bc,
                        surface_type=ap_stype,
                        display_name=getattr(ap, 'display_name', None),
                        user_data={
                            'hb_identifier': ap.identifier,
                            'hb_parent_face': face.identifier,
                            'hb_parent_room': room.identifier,
                            'is_operable': is_op,
                        },
                    )
                    surfaces.append(ap_surf)
                    room_bf_surfaces.append(ap_surf)

                # Separate non-overlapping Door surfaces
                for dr in getattr(face, 'doors', ()):
                    dr_geo = _scale_face(dr.geometry)
                    dr_id = _unique_id(dr.identifier, used_surf_ids)
                    dr_surf = BoundarySurface(
                        identifier=dr_id,
                        geometry=dr_geo,
                        boundary_condition=WallBC(no_slip=True),
                        surface_type='Door',
                        display_name=getattr(dr, 'display_name', None),
                        user_data={
                            'hb_identifier': dr.identifier,
                            'hb_parent_face': face.identifier,
                            'hb_parent_room': room.identifier,
                        },
                    )
                    surfaces.append(dr_surf)
                    room_bf_surfaces.append(dr_surf)

                # Face-attached shades
                if include_shades:
                    shd_list = (
                        getattr(face, 'indoor_shades', ())
                        if mode == 'indoor'
                        else getattr(face, 'outdoor_shades', ())
                    )
                    for shd in shd_list:
                        shd_id = _unique_id(shd.identifier, used_surf_ids)
                        surfaces.append(
                            BoundarySurface(
                                identifier=shd_id,
                                geometry=_scale_face(shd.geometry),
                                boundary_condition=WallBC(no_slip=True),
                                surface_type='Context' if mode != 'indoor' else 'Wall',
                                display_name=getattr(shd, 'display_name', None),
                                user_data={
                                    'hb_identifier': shd.identifier,
                                    'hb_parent_room': room.identifier,
                                },
                            )
                        )

            # Room-level shades
            if include_shades:
                r_shades = (
                    getattr(room, 'indoor_shades', ())
                    if mode == 'indoor'
                    else getattr(room, 'outdoor_shades', ())
                )
                for shd in r_shades:
                    shd_id = _unique_id(shd.identifier, used_surf_ids)
                    surfaces.append(
                        BoundarySurface(
                            identifier=shd_id,
                            geometry=_scale_face(shd.geometry),
                            boundary_condition=WallBC(no_slip=True),
                            surface_type='Context' if mode != 'indoor' else 'Wall',
                            display_name=getattr(shd, 'display_name', None),
                            user_data={
                                'hb_identifier': shd.identifier,
                                'hb_parent_room': room.identifier,
                            },
                        )
                    )

            # Create Room (indoor) or Zone (outdoor/umcf) for each HB room
            if room_faces_scaled:
                loc_pt = None
                room_geo = getattr(room, 'geometry', None)
                if room_geo is not None and hasattr(room_geo, 'center'):
                    c = room_geo.center
                    loc_pt = c.scale(scale_to_m) if scale_to_m != 1.0 else c
                if mode == 'indoor':
                    zones.append(
                        Room(
                            identifier=room_id,
                            faces=room_bf_surfaces,
                            location_point=loc_pt,
                            tolerance=0.0,
                            display_name=getattr(room, 'display_name', None),
                            user_data={'hb_identifier': room.identifier},
                        )
                    )
                else:
                    zones.append(
                        Zone(
                            identifier=room_id,
                            role='solid_building',
                            faces=room_faces_scaled,
                            location_point=loc_pt,
                            display_name=getattr(room, 'display_name', None),
                            user_data={'hb_identifier': room.identifier},
                        )
                    )

        # Orphaned faces
        for face in getattr(hb_model, 'orphaned_faces', ()) or ():
            surf_id = _unique_id(face.identifier, used_surf_ids)
            surfaces.append(
                BoundarySurface(
                    identifier=surf_id,
                    geometry=_scale_face(face.punched_geometry),
                    boundary_condition=WallBC(no_slip=True),
                    surface_type=_map_face_type(type(face.type).__name__),
                    display_name=getattr(face, 'display_name', None),
                    user_data={'hb_identifier': face.identifier},
                )
            )

        # Orphaned shades (context buildings, canopies, terrain)
        if include_shades:
            for shd in getattr(hb_model, 'orphaned_shades', ()) or ():
                surf_id = _unique_id(shd.identifier, used_surf_ids)
                surfaces.append(
                    BoundarySurface(
                        identifier=surf_id,
                        geometry=_scale_face(shd.geometry),
                        boundary_condition=WallBC(no_slip=True),
                        surface_type='Context',
                        display_name=getattr(shd, 'display_name', None),
                        user_data={'hb_identifier': shd.identifier},
                    )
                )

        solver = (
            IndoorAirflowRecipe().to_solver_settings()
            if mode == 'indoor'
            else OutdoorWindRecipe().to_solver_settings()
        )
        model_id = clean_identifier(getattr(hb_model, 'identifier', 'butterfly_model'))
        return cls(
            identifier=model_id,
            surfaces=surfaces,
            zones=zones,
            solver_settings=solver,
            study_type=mode,
            units='Meters',
            tolerance=max(hb_tol, 1e-6),
            angle_tolerance=hb_ang_tol,
            display_name=getattr(hb_model, 'display_name', None),
            user_data={
                'hb_identifier': getattr(hb_model, 'identifier', None),
                'hb_source_units': hb_units,
            },
        )

    @property
    def surfaces(self):
        return tuple(self._surfaces)

    @property
    def faces(self):
        """Alias for ``surfaces`` returning all ``Face`` (``BoundarySurface``) patches."""
        return tuple(self._surfaces)

    @property
    def zones(self):
        return tuple(self._zones)

    @property
    def rooms(self):
        """Return tuple of ``Zone``/``Room`` objects with canonical ``role == 'room'``."""
        return tuple(z for z in self._zones if z.role == 'room')

    @property
    def refinement_regions(self):
        return tuple(self._refinement_regions)

    @property
    def mesh_settings(self):
        return self._mesh_settings

    @mesh_settings.setter
    def mesh_settings(self, value):
        if not isinstance(value, MeshSettings):
            raise TypeError('mesh_settings must be MeshSettings. Got {}.'.format(type(value)))
        self._mesh_settings = value

    @property
    def solver_settings(self):
        return self._solver_settings

    @solver_settings.setter
    def solver_settings(self, value):
        if not isinstance(value, SolverSettings):
            raise TypeError('solver_settings must be SolverSettings. Got {}.'.format(type(value)))
        self._solver_settings = value

    @property
    def post_process(self):
        return self._post_process

    @post_process.setter
    def post_process(self, value):
        if not isinstance(value, PostProcessSettings):
            raise TypeError('post_process must be PostProcessSettings. Got {}.'.format(type(value)))
        self._post_process = value

    @property
    def study_type(self):
        return self._study_type

    @study_type.setter
    def study_type(self, value):
        if value not in STUDY_TYPES:
            raise ValueError('Invalid study_type {!r}. Choose from: {}'.format(value, ', '.join(STUDY_TYPES)))
        self._study_type = value

    @property
    def units(self):
        return self._units

    @units.setter
    def units(self, value):
        if value not in UNITS:
            raise ValueError('Invalid units {!r}. Choose from: {}'.format(value, ', '.join(UNITS)))
        self._units = value

    @property
    def tolerance(self):
        return self._tolerance

    @tolerance.setter
    def tolerance(self, value):
        self._tolerance = float_strictly_positive(value, 'tolerance')

    @property
    def angle_tolerance(self):
        return self._angle_tolerance

    @angle_tolerance.setter
    def angle_tolerance(self, value):
        self._angle_tolerance = float_strictly_positive(value, 'angle_tolerance')

    @property
    def version(self):
        return self._version

    @property
    def bounding_box(self):
        """Compute enclosing BoundingBox3D across all surfaces (or None if empty)."""
        if not self._surfaces:
            return None
        pts = []
        for s in self._surfaces:
            pts.append(s.min)
            pts.append(s.max)
        return BoundingBox3D.from_points(pts)

    def add_surface(self, surface):
        """Add a BoundarySurface (Face) to this Model."""
        if not isinstance(surface, BoundarySurface):
            raise TypeError('Expected BoundarySurface. Got {}.'.format(type(surface)))
        self._surfaces.append(surface)

    def add_face(self, face):
        """Alias for ``add_surface`` (LBT naming parity)."""
        self.add_surface(face)

    def add_zone(self, zone):
        """Add a Zone or Room to this Model."""
        if not isinstance(zone, Zone):
            raise TypeError('Expected Zone. Got {}.'.format(type(zone)))
        self._zones.append(zone)

    def add_room(self, room, override_existing_faces=False):
        """Add a ``Room`` (or ``Zone`` with ``role='room'``) and merge its boundary faces.

        Existing explicit faces in the model with matching identifiers are preserved by
        default (``override_existing_faces=False``) so edited faces override room defaults.
        """
        if not isinstance(room, Zone):
            raise TypeError('Expected Room or Zone(role="room"). Got {}.'.format(type(room)))
        if room.role != 'room':
            raise ValueError('add_room requires role="room". Got {!r}.'.format(room.role))
        self._zones.append(room)
        existing_idx = {s.identifier: idx for idx, s in enumerate(self._surfaces)}
        for surf in getattr(room, 'boundary_surfaces', ()):
            if surf.identifier in existing_idx:
                if override_existing_faces:
                    self._surfaces[existing_idx[surf.identifier]] = surf
            else:
                existing_idx[surf.identifier] = len(self._surfaces)
                self._surfaces.append(surf)

    def add_refinement_region(self, region):
        """Add a RefinementRegion to this Model."""
        if not isinstance(region, RefinementRegion):
            raise TypeError('Expected RefinementRegion. Got {}.'.format(type(region)))
        self._refinement_regions.append(region)

    def surface_by_identifier(self, identifier):
        """Return the BoundarySurface matching identifier, or raise ValueError."""
        for s in self._surfaces:
            if s.identifier == identifier:
                return s
        raise KeyError('No BoundarySurface found with identifier {!r}.'.format(identifier))

    def face_by_identifier(self, identifier):
        """Alias for ``surface_by_identifier`` (LBT naming parity)."""
        return self.surface_by_identifier(identifier)

    def convert_to_units(self, target_units='Meters'):
        """Scale all geometry, zones, refinements, probes, and mesh settings to ``target_units``."""
        if target_units not in UNITS:
            raise ValueError('Invalid target_units {!r}. Choose from: {}'.format(target_units, ', '.join(UNITS)))
        if target_units == self._units:
            return
        factor = conversion_factor_to_meters(self._units) / conversion_factor_to_meters(target_units)
        scaled_surf_ids = set(id(s) for s in self._surfaces)
        for s in self._surfaces:
            s.scale(factor)
        for z in self._zones:
            if isinstance(z, Room):
                z.scale(factor, _skip_surfaces=scaled_surf_ids)
            else:
                z.scale(factor)
        for r in self._refinement_regions:
            r.scale(factor)
        self._mesh_settings.scale(factor)
        self._post_process.scale(factor)
        self._properties.scale(factor)
        self._tolerance *= factor
        self._units = target_units

    def check_watertightness(self, tolerance=None, min_triangle_area=1e-10):
        """Inspect triangulated surfaces for open/naked edges and degenerate triangles.

        Args:
            tolerance: Quantization distance tolerance (defaults to ``self.tolerance``).
            min_triangle_area: Area below which a triangle is flagged as degenerate.

        Returns:
            Dict with keys: ``is_watertight``, ``n_surfaces``, ``n_triangles``,
            ``n_open_edges``, ``n_non_manifold_edges``, ``n_degenerate_triangles``,
            ``warnings``.
        """
        tol = self._tolerance if tolerance is None else float_strictly_positive(tolerance, 'tolerance')
        decimals = max(0, min(8, int(round(-1 * (0 if tol >= 1 else math.log10(tol)))) + 1))

        edge_counts = defaultdict(int)
        n_triangles = 0
        n_degenerate = 0

        for surf in self._surfaces:
            for p0, p1, p2 in surf.triangles():
                n_triangles += 1
                ux, uy, uz = p1.x - p0.x, p1.y - p0.y, p1.z - p0.z
                vx, vy, vz = p2.x - p0.x, p2.y - p0.y, p2.z - p0.z
                cx = uy * vz - uz * vy
                cy = uz * vx - ux * vz
                cz = ux * vy - uy * vx
                area = 0.5 * ((cx * cx + cy * cy + cz * cz) ** 0.5)
                if area < min_triangle_area:
                    n_degenerate += 1
                    continue
                k0 = _quantized_point_key(p0, decimals)
                k1 = _quantized_point_key(p1, decimals)
                k2 = _quantized_point_key(p2, decimals)
                for a, b in ((k0, k1), (k1, k2), (k2, k0)):
                    if a == b:
                        continue
                    edge = (a, b) if a < b else (b, a)
                    edge_counts[edge] += 1

        n_open = sum(1 for c in edge_counts.values() if c == 1)
        n_non_manifold = sum(1 for c in edge_counts.values() if c > 2)
        is_watertight = (n_triangles > 0 and n_open == 0 and n_non_manifold == 0)

        warnings = []
        if n_triangles == 0:
            warnings.append('Model contains no triangles.')
        if n_open > 0:
            warnings.append('Detected {} open/naked boundary edges.'.format(n_open))
        if n_non_manifold > 0:
            warnings.append('Detected {} non-manifold edges (shared by >2 triangles).'.format(n_non_manifold))
        if n_degenerate > 0:
            warnings.append('Detected {} degenerate triangles (area < {:.1e}).'.format(n_degenerate, min_triangle_area))

        return {
            'is_watertight': is_watertight,
            'n_surfaces': len(self._surfaces),
            'n_triangles': n_triangles,
            'n_open_edges': n_open,
            'n_non_manifold_edges': n_non_manifold,
            'n_degenerate_triangles': n_degenerate,
            'warnings': warnings,
        }

    def check_all(self):
        """Run core validation checks and return a list of error strings (empty if valid)."""
        errors = []
        if not self._surfaces:
            errors.append('Model "{}" has no BoundarySurface objects.'.format(self._identifier))

        seen_surf = set()
        for s in self._surfaces:
            if s.identifier in seen_surf:
                errors.append('Duplicate BoundarySurface identifier: "{}"'.format(s.identifier))
            seen_surf.add(s.identifier)

        seen_zone = set()
        for z in self._zones:
            if z.identifier in seen_zone:
                errors.append('Duplicate Zone identifier: "{}"'.format(z.identifier))
            seen_zone.add(z.identifier)

        seen_ref = set()
        for r in self._refinement_regions:
            if r.identifier in seen_ref:
                errors.append('Duplicate RefinementRegion identifier: "{}"'.format(r.identifier))
            seen_ref.add(r.identifier)

        return errors

    def check_cfd_readiness(self):
        """Run CFD/OpenFOAM pre-flight readiness checks returning ``(errors, warnings)``."""
        errors = []
        warnings = []

        surf_ids = set(s.identifier for s in self._surfaces)

        # 1. Zero-area patches & paired RecirculationBC validation
        for s in self._surfaces:
            if s.area < 1e-10:
                errors.append(
                    'Surface "{}" has near-zero area ({:.3e}).'.format(s.identifier, s.area)
                )
            bc = s.boundary_condition
            if isinstance(bc, RecirculationBC):
                if bc.pair_patch not in surf_ids:
                    errors.append(
                        'RecirculationBC on "{}" references missing pair_patch "{}".'.format(
                            s.identifier, bc.pair_patch
                        )
                    )

        # 2. Mesher readiness
        ms = self._mesh_settings
        if ms.backend == 'snappyHexMesh':
            shm = ms.snappy_hex_mesh
            if shm is None or shm.location_in_mesh is None:
                has_room_loc = any(r.location_point is not None for r in self.rooms)
                if has_room_loc:
                    warnings.append(
                        'snappyHexMesh.location_in_mesh is unset; a Room location_point is available.'
                    )
                else:
                    errors.append(
                        'snappyHexMesh backend requires mesh_settings.snappy_hex_mesh.location_in_mesh '
                        '(or a Room with location_point).'
                    )
        elif ms.backend == 'blockMesh':
            if ms.block_mesh is None and ms.extrusion is None:
                bb = self.bounding_box
                if bb is None or bb.dx <= 0.0 or bb.dy <= 0.0 or bb.dz <= 0.0:
                    errors.append(
                        'blockMesh backend requires block_mesh settings or surfaces with a '
                        'non-degenerate 3D bounding box.'
                    )

        # 3. Study type vs solver advisory check
        if self._study_type == 'umcf' and self._solver_settings.solver != 'urbanMicroclimate':
            warnings.append(
                'study_type is "umcf" but solver_settings.solver is {!r} '
                '(expected "urbanMicroclimate").'.format(self._solver_settings.solver)
            )

        # 4. Non-Meter units advisory check
        if self._units != 'Meters':
            warnings.append(
                'Model units are {!r}; OpenFOAM cases expect SI Meters.'.format(self._units)
            )

        return errors, warnings

    def to_stl_string(self, scale_to_meters=True):
        """Export all surfaces as a combined multi-solid ASCII STL string."""
        scale = conversion_factor_to_meters(self._units) if scale_to_meters else 1.0
        blocks = [s.to_stl_string(scale_factor=scale) for s in self._surfaces]
        return '\n'.join(blocks) + ('\n' if blocks else '')

    def to_dict(self, include=None):
        """Serialize Model to a dictionary matching ``butterfly-schema``."""
        base = self._base_dict()
        base['version'] = self._version
        base['study_type'] = self._study_type
        base['units'] = self._units
        base['tolerance'] = self._tolerance
        base['angle_tolerance'] = self._angle_tolerance
        base['surfaces'] = [s.to_dict(abridged=True, include=include) for s in self._surfaces]
        base['zones'] = [z.to_dict(abridged=True, include=include) for z in self._zones]
        base['refinement_regions'] = [r.to_dict() for r in self._refinement_regions]
        base['mesh_settings'] = self._mesh_settings.to_dict()
        base['solver_settings'] = self._solver_settings.to_dict()
        base['post_process'] = self._post_process.to_dict()
        base['properties'] = self._properties.to_dict(include=include)
        return base

    def to_bfjson(self, folder, name=None, indent=2):
        """Write this Model to a ``.bfjson`` file in ``folder`` and return the file path."""
        if not os.path.isdir(folder):
            os.makedirs(folder)
        fname = name if name is not None else self._identifier
        if not fname.endswith('.bfjson'):
            fname += '.bfjson'
        file_path = os.path.join(folder, fname)
        payload = json.dumps(self.to_dict(), indent=indent)
        with io.open(file_path, 'w', encoding='utf-8') as fp:
            fp.write(payload if isinstance(payload, type(u'')) else payload.decode('utf-8'))
        return file_path

    def __copy__(self):
        new_model = Model(
            identifier=self._identifier,
            surfaces=[s.duplicate() for s in self._surfaces],
            zones=[z.duplicate() for z in self._zones],
            refinement_regions=[r.duplicate() for r in self._refinement_regions],
            mesh_settings=self._mesh_settings.duplicate(),
            solver_settings=self._solver_settings.duplicate(),
            post_process=self._post_process.duplicate(),
            study_type=self._study_type,
            units=self._units,
            tolerance=self._tolerance,
            angle_tolerance=self._angle_tolerance,
            version=self._version,
            display_name=self._display_name,
            user_data=None if self._user_data is None else dict(self._user_data),
        )
        new_model._properties._duplicate_extension_attr(self._properties)
        return new_model

    def __repr__(self):
        return 'Butterfly Model: {} [{} | {} surfaces | {} zones]'.format(
            self.display_name, self._study_type, len(self._surfaces), len(self._zones)
        )
