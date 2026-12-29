# coding: utf-8
"""BoundarySurface wrapping Face3D or Mesh3D with CFD BC, refinement, and ASCII STL export."""
import math

from ladybug.color import Color
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from ._base import _Base
from .boundarycondition import BoundaryCondition, WallBC
from .properties import BoundarySurfaceProperties
from .typing import int_positive, tuple_with_length

SURFACE_TYPES = (
    'Wall', 'Floor', 'Roof', 'Ground', 'Window', 'Door',
    'Inlet', 'Outlet', 'Opening', 'Symmetry', 'Terrain',
    'Building', 'Context', 'CoupledInterface',
)


def _triangle_normal_and_area(p0, p1, p2):
    """Compute unit normal (nx, ny, nz) and area of triangle (p0, p1, p2)."""
    ux, uy, uz = p1.x - p0.x, p1.y - p0.y, p1.z - p0.z
    vx, vy, vz = p2.x - p0.x, p2.y - p0.y, p2.z - p0.z
    cx = uy * vz - uz * vy
    cy = uz * vx - ux * vz
    cz = ux * vy - uy * vx
    mag = (cx * cx + cy * cy + cz * cz) ** 0.5
    if mag <= 0.0:
        return (0.0, 0.0, 0.0), 0.0
    return (cx / mag, cy / mag, cz / mag), 0.5 * mag


class BoundarySurface(_Base):
    """A geometric CFD boundary patch carrying physics BC and local mesh controls.

    Args:
        identifier: OpenFOAM-safe patch identifier.
        geometry: A ``ladybug_geometry`` ``Face3D`` or ``Mesh3D``.
        boundary_condition: A ``BoundaryCondition`` instance (default ``WallBC()``).
        surface_type: Semantic surface type string (default ``'Wall'``).
        refinement_level: 2-tuple ``(min_level, max_level)`` for snappyHexMesh.
        n_surface_layers: Number of boundary layers on this surface (default 0).
        display_name: Optional human-readable label.
        user_data: Optional JSON-serializable dict.
    """
    __slots__ = (
        '_geometry', '_boundary_condition', '_surface_type',
        '_refinement_level', '_n_surface_layers',
    )

    BC_COLORS = {
        'WallBC': Color(215, 175, 105),
        'VelocityInletBC': Color(0, 175, 255),
        'ABLInletBC': Color(0, 175, 255),
        'PressureOutletBC': Color(235, 85, 75),
        'OpeningBC': Color(45, 200, 130),
        'SymmetryBC': Color(190, 195, 205),
        'EmptyBC': Color(190, 195, 205),
        'CoupledThermalBC': Color(245, 155, 35),
        'HumanRespirationBC': Color(185, 70, 220),
        'RecirculationBC': Color(20, 185, 195),
    }

    TYPE_COLORS = {
        'Wall': Color(230, 180, 60),
        'Floor': Color(128, 128, 128),
        'Roof': Color(128, 20, 20),
        'Ground': Color(165, 82, 0),
        'Terrain': Color(165, 82, 0),
        'Window': Color(64, 180, 255),
        'Door': Color(64, 180, 255),
        'Inlet': Color(0, 200, 180),
        'Outlet': Color(0, 200, 180),
        'Opening': Color(0, 200, 180),
        'Symmetry': Color(190, 195, 205),
        'Building': Color(205, 110, 70),
        'Context': Color(160, 145, 200),
        'CoupledInterface': Color(160, 145, 200),
    }

    def __init__(
        self,
        identifier,
        geometry,
        boundary_condition=None,
        surface_type='Wall',
        refinement_level=(0, 0),
        n_surface_layers=0,
        display_name=None,
        user_data=None,
    ):
        super(BoundarySurface, self).__init__(identifier, display_name=display_name, user_data=user_data)
        self.geometry = geometry
        self.boundary_condition = boundary_condition if boundary_condition is not None else WallBC()
        self.surface_type = surface_type
        self.refinement_level = refinement_level
        self.n_surface_layers = n_surface_layers
        self._properties = BoundarySurfaceProperties(self)

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'BoundarySurface':
            raise ValueError(
                'Expected BoundarySurface dict, got type={!r}.'.format(data.get('type'))
            )
        geo_dict = data['geometry']
        geo_type = geo_dict.get('type')
        if geo_type == 'Face3D':
            geo = Face3D.from_dict(geo_dict)
        elif geo_type == 'Mesh3D':
            geo = Mesh3D.from_dict(geo_dict)
        else:
            raise ValueError(
                'BoundarySurface geometry must be Face3D or Mesh3D, got {!r}.'.format(geo_type)
            )
        bc = BoundaryCondition.from_dict(data['boundary_condition']) if 'boundary_condition' in data else WallBC()
        obj = cls(
            identifier=data['identifier'],
            geometry=geo,
            boundary_condition=bc,
            surface_type=data.get('surface_type', 'Wall'),
            refinement_level=tuple(data.get('refinement_level', (0, 0))),
            n_surface_layers=data.get('n_surface_layers', 0),
            display_name=data.get('display_name'),
            user_data=data.get('user_data'),
        )
        if 'properties' in data and data['properties'] is not None:
            obj._properties._load_extension_attr_from_dict(data['properties'])
        return obj

    @property
    def geometry(self):
        return self._geometry

    @geometry.setter
    def geometry(self, value):
        if not isinstance(value, (Face3D, Mesh3D)):
            raise TypeError(
                'BoundarySurface geometry must be Face3D or Mesh3D. Got {}.'.format(type(value))
            )
        self._geometry = value

    @property
    def boundary_condition(self):
        return self._boundary_condition

    @boundary_condition.setter
    def boundary_condition(self, value):
        if not isinstance(value, BoundaryCondition):
            raise TypeError(
                'boundary_condition must be a BoundaryCondition. Got {}.'.format(type(value))
            )
        self._boundary_condition = value

    @property
    def surface_type(self):
        return self._surface_type

    @surface_type.setter
    def surface_type(self, value):
        if value not in SURFACE_TYPES:
            raise ValueError(
                'Invalid surface_type {!r}. Choose from: {}'.format(
                    value, ', '.join(SURFACE_TYPES)
                )
            )
        self._surface_type = value

    @property
    def refinement_level(self):
        return self._refinement_level

    @refinement_level.setter
    def refinement_level(self, value):
        lvl = tuple_with_length(value, 2, int, 'refinement_level')
        if lvl[0] < 0 or lvl[1] < 0:
            raise ValueError('refinement_level entries must be >= 0. Got {}.'.format(lvl))
        if lvl[0] > lvl[1]:
            raise ValueError(
                'refinement_level min ({}) cannot exceed max ({}).'.format(lvl[0], lvl[1])
            )
        self._refinement_level = lvl

    @property
    def n_surface_layers(self):
        return self._n_surface_layers

    @n_surface_layers.setter
    def n_surface_layers(self, value):
        self._n_surface_layers = int_positive(value, 'n_surface_layers')

    @property
    def bc_type(self):
        """Return the BoundaryCondition class name (e.g. ``'WallBC'``)."""
        return self._boundary_condition.__class__.__name__

    @property
    def min(self):
        return self._geometry.min

    @property
    def max(self):
        return self._geometry.max

    @property
    def area(self):
        return self._geometry.area

    @property
    def normal(self):
        """Return unit outward normal Vector3D (area-weighted average for Mesh3D)."""
        if isinstance(self._geometry, Face3D):
            return self._geometry.normal
        nx, ny, nz = 0.0, 0.0, 0.0
        for p0, p1, p2 in self.triangles():
            tri_n, tri_a = _triangle_normal_and_area(p0, p1, p2)
            nx += tri_n[0] * tri_a
            ny += tri_n[1] * tri_a
            nz += tri_n[2] * tri_a
        mag = (nx * nx + ny * ny + nz * nz) ** 0.5
        if mag <= 0.0:
            return Vector3D(0.0, 0.0, 1.0)
        return Vector3D(nx / mag, ny / mag, nz / mag)

    @property
    def center(self):
        """Return geometric center Point3D of this surface."""
        if isinstance(self._geometry, Face3D):
            return self._geometry.center
        mn = self._geometry.min
        mx = self._geometry.max
        return Point3D(
            0.5 * (mn.x + mx.x),
            0.5 * (mn.y + mx.y),
            0.5 * (mn.z + mx.z),
        )

    @property
    def triangulated_mesh3d(self):
        """Get a triangulated Mesh3D representation of this surface."""
        if isinstance(self._geometry, Face3D):
            return self._geometry.triangulated_mesh3d
        return self._geometry

    def triangles(self, scale_factor=1.0):
        """Yield ``(p0, p1, p2)`` triangles for this surface, optionally scaled."""
        mesh = self.triangulated_mesh3d
        if scale_factor != 1.0:
            mesh = mesh.scale(scale_factor)
        verts = mesh.vertices
        for face in mesh.faces:
            if len(face) == 3:
                yield (verts[face[0]], verts[face[1]], verts[face[2]])
            elif len(face) == 4:
                yield (verts[face[0]], verts[face[1]], verts[face[2]])
                yield (verts[face[0]], verts[face[2]], verts[face[3]])

    def to_stl_string(self, solid_name=None, scale_factor=1.0, min_area=1e-12):
        """Serialize surface geometry as an ASCII STL solid block.

        Args:
            solid_name: Optional STL solid name (defaults to ``self.identifier``).
            scale_factor: Multiplicative scale factor (e.g. unit conversion to meters).
            min_area: Degenerate triangle area threshold below which facets are skipped.

        Returns:
            ASCII STL string ``solid <name> ... endsolid <name>``.
        """
        name = solid_name or self._identifier
        lines = ['solid {}'.format(name)]
        for p0, p1, p2 in self.triangles(scale_factor=scale_factor):
            normal, area = _triangle_normal_and_area(p0, p1, p2)
            if area < min_area:
                continue
            lines.append(
                '  facet normal {:.8g} {:.8g} {:.8g}'.format(normal[0], normal[1], normal[2])
            )
            lines.append('    outer loop')
            lines.append('      vertex {:.8g} {:.8g} {:.8g}'.format(p0.x, p0.y, p0.z))
            lines.append('      vertex {:.8g} {:.8g} {:.8g}'.format(p1.x, p1.y, p1.z))
            lines.append('      vertex {:.8g} {:.8g} {:.8g}'.format(p2.x, p2.y, p2.z))
            lines.append('    endloop')
            lines.append('  endfacet')
        lines.append('endsolid {}'.format(name))
        return '\n'.join(lines)

    def move(self, moving_vec):
        """Translate this BoundarySurface along a 3D vector in place."""
        self._geometry = self._geometry.move(moving_vec)
        self._properties.move(moving_vec)

    def rotate(self, axis, angle, origin):
        """Rotate this surface by an angle in degrees around an axis and origin."""
        self._geometry = self._geometry.rotate(axis, math.radians(angle), origin)
        self._properties.rotate(axis, angle, origin)

    def rotate_xy(self, angle, origin):
        """Rotate this surface counterclockwise in the XY plane by an angle in degrees."""
        self._geometry = self._geometry.rotate_xy(math.radians(angle), origin)
        self._properties.rotate_xy(angle, origin)

    def reflect(self, plane):
        """Reflect this BoundarySurface across a Plane in place."""
        self._geometry = self._geometry.reflect(plane.n, plane.o)
        self._properties.reflect(plane)

    def scale(self, factor, origin=None):
        """Scale this BoundarySurface by a factor from an origin in place."""
        self._geometry = self._geometry.scale(factor, origin)
        self._properties.scale(factor, origin)

    def to_dict(self, abridged=False, include=None):
        base = self._base_dict()
        base['geometry'] = self._geometry.to_dict()
        base['boundary_condition'] = self._boundary_condition.to_dict()
        base['surface_type'] = self._surface_type
        base['refinement_level'] = list(self._refinement_level)
        base['n_surface_layers'] = self._n_surface_layers
        base['properties'] = self._properties.to_dict(abridged=abridged, include=include)
        return base

    def __copy__(self):
        new_obj = BoundarySurface(
            identifier=self._identifier,
            geometry=self._geometry,
            boundary_condition=self._boundary_condition.duplicate(),
            surface_type=self._surface_type,
            refinement_level=self._refinement_level,
            n_surface_layers=self._n_surface_layers,
            display_name=self._display_name,
            user_data=None if self._user_data is None else dict(self._user_data),
        )
        new_obj._properties._duplicate_extension_attr(self._properties)
        return new_obj

    def __repr__(self):
        return 'BoundarySurface: {} [{} | {}]'.format(
            self.display_name, self._surface_type, self._boundary_condition.__class__.__name__
        )
