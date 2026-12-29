# coding: utf-8
"""Post-processing probe definitions decoupled from solver execution."""
import io
import math
from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from ._base import _Base
from .geometry import coerce_point3d, coerce_vector3d
from .typing import int_positive

INTERPOLATION_SCHEMES = ('cell', 'cellPoint', 'cellPointFace', 'pointMVC')
STREAMLINE_DIRECTIONS = ('forward', 'backward', 'both')
SET_FORMATS = ('csv', 'raw', 'vtk')
SURFACE_FORMATS = ('vtk', 'raw')


def subdivide_probe_mesh(mesh, divisions):
    """Split every sampling face into n² faces, sharing edges by vertex ID.

    Quads use bilinear coordinates and triangles use barycentric coordinates.
    A cut or an unwelded seam remains disconnected. The source mesh and the CFD
    mesh are untouched. No scalar field is resampled or interpolated here.
    """
    if not isinstance(mesh, Mesh3D):
        raise TypeError('Expected a Mesh3D for subdivision.')
    n = int_positive(divisions, 'subdivide')
    if not n or n != float(divisions):
        raise ValueError('subdivide must be a positive whole number.')
    if n == 1:
        return mesh
    xyz = list(mesh.vertices)
    faces, edges = [], {}

    def edge(a, b, k):
        if k == 0:
            return a
        if k == n:
            return b
        if b < a:
            a, b, k = b, a, n - k
        key = (a, b, k)
        if key not in edges:
            edges[key] = len(xyz)
            xyz.append(xyz[a].move((xyz[b] - xyz[a]) * (float(k) / n)))
        return edges[key]

    for face in mesh.faces:
        a, b, c = face[:3]
        d = face[-1]
        tri = len(face) == 3
        local = {}
        for j in range(n + 1):
            width = n - j if tri else n
            for i in range(width + 1):
                if j == 0:
                    k = edge(a, b, i)
                elif i == 0:
                    k = edge(a, d, j)
                elif i == width:
                    k = edge(b, c, j)
                elif j == n:
                    k = edge(d, c, i)
                else:
                    u, v = float(i) / n, float(j) / n
                    k = len(xyz)
                    if tri:
                        p = xyz[a].move((xyz[b] - xyz[a]) * u + (xyz[c] - xyz[a]) * v)
                    else:
                        p = xyz[a].move((xyz[b] - xyz[a]) * u)
                        q = xyz[d].move((xyz[c] - xyz[d]) * u)
                        p = p.move((q - p) * v)
                    xyz.append(p)
                local[i, j] = k
        for j in range(n):
            width = n - j if tri else n
            for i in range(width):
                x, y, z = local[i, j], local[i+1, j], local[i, j+1]
                if tri:
                    faces.append((x, y, z))
                    if i < width - 1:
                        faces.append((y, local[i+1, j+1], z))
                else:
                    faces.append((x, y, local[i+1, j+1], z))
    return Mesh3D(xyz, faces)


class ProbeCloud(_Base):
    """Point-cloud post-processing probe set with optional 1:1 Mesh3D link.

    Args:
        identifier: OpenFOAM-safe probe set identifier.
        points: Sequence of ``Point3D`` sample coordinates.
        fields: Sequence of OpenFOAM field names (default ``('U', 'p')``).
        mesh: Optional ``Mesh3D`` aligned 1:1 with ``points`` for visualization.
        interpolation_scheme: OpenFOAM sets interpolation scheme (default ``'cellPoint'``).
        display_name: Optional human-readable label.
        user_data: Optional metadata dict.
    """
    __slots__ = ('_points', '_fields', '_mesh', '_interpolation_scheme')

    def __init__(
        self,
        identifier,
        points,
        fields=('U', 'p'),
        mesh=None,
        interpolation_scheme='cellPoint',
        display_name=None,
        user_data=None,
    ):
        super(ProbeCloud, self).__init__(identifier, display_name=display_name, user_data=user_data)
        self.points = points
        self.fields = fields
        self.mesh = mesh
        self.interpolation_scheme = interpolation_scheme

    @classmethod
    def from_points(cls, identifier, points, fields=('U', 'p'), interpolation_scheme='cellPoint'):
        """Create a ProbeCloud from an iterable of Point3D or (x, y, z) tuples."""
        return cls(
            identifier=identifier,
            points=points,
            fields=fields,
            interpolation_scheme=interpolation_scheme,
        )

    @classmethod
    def from_mesh3d(
        cls,
        identifier,
        mesh,
        fields=('U', 'p'),
        offset=0.0,
        use_face_centroids=True,
        interpolation_scheme='cellPoint',
        subdivide=1,
    ):
        """Create a ProbeCloud aligned 1:1 with a ``Mesh3D``'s face centroids or vertices.

        Args:
            identifier: OpenFOAM-safe identifier.
            mesh: A ``ladybug_geometry`` ``Mesh3D``.
            fields: Field names to sample.
            offset: Optional Z offset along face normals (or +Z for vertices).
            use_face_centroids: If True, sample at ``mesh.face_centroids``; else ``mesh.vertices``.
            interpolation_scheme: OpenFOAM interpolation scheme.
            subdivide: Segments per edge of the sampling mesh. Default 1.
        """
        if not isinstance(mesh, Mesh3D):
            raise TypeError('Expected ladybug_geometry Mesh3D. Got {}.'.format(type(mesh)))
        mesh = subdivide_probe_mesh(mesh, subdivide)
        if use_face_centroids:
            raw_pts = mesh.face_centroids
            if offset != 0.0:
                normals = mesh.face_normals
                pts = [
                    p.move(n * float(offset))
                    for p, n in zip(raw_pts, normals)
                ]
            else:
                pts = list(raw_pts)
        else:
            raw_pts = mesh.vertices
            if offset != 0.0:
                vec = Vector3D(0.0, 0.0, float(offset))
                pts = [p.move(vec) for p in raw_pts]
            else:
                pts = list(raw_pts)
        return cls(
            identifier=identifier,
            points=pts,
            fields=fields,
            mesh=mesh,
            interpolation_scheme=interpolation_scheme,
        )

    @classmethod
    def from_radiance_pts(
        cls,
        identifier,
        pts_file_path,
        fields=('U', 'p'),
        interpolation_scheme='cellPoint',
    ):
        """Create a ProbeCloud from a Radiance ``.pts`` sensor file (``x y z dx dy dz``)."""
        points = []
        with io.open(pts_file_path, 'r', encoding='utf-8') as fp:
            for line in fp:
                stripped = line.strip()
                if not stripped or stripped.startswith('#'):
                    continue
                parts = stripped.split()
                if len(parts) < 3:
                    continue
                points.append(Point3D(float(parts[0]), float(parts[1]), float(parts[2])))
        if not points:
            raise ValueError('No valid points found in Radiance .pts file: {}'.format(pts_file_path))
        return cls(
            identifier=identifier,
            points=points,
            fields=fields,
            interpolation_scheme=interpolation_scheme,
        )

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'ProbeCloud':
            raise ValueError('Expected ProbeCloud dict, got type={!r}.'.format(data.get('type')))
        pts = [Point3D.from_dict(p) for p in data['points']]
        mesh = Mesh3D.from_dict(data['mesh']) if data.get('mesh') else None
        return cls(
            identifier=data['identifier'],
            points=pts,
            fields=data.get('fields', ('U', 'p')),
            mesh=mesh,
            interpolation_scheme=data.get('interpolation_scheme', 'cellPoint'),
            display_name=data.get('display_name'),
            user_data=data.get('user_data'),
        )

    @property
    def points(self):
        return self._points

    @points.setter
    def points(self, value):
        pts = tuple(coerce_point3d(p, 'probe point') for p in value)
        if not pts:
            raise ValueError('ProbeCloud must contain at least one point.')
        self._points = pts

    @property
    def fields(self):
        return self._fields

    @fields.setter
    def fields(self, value):
        flds = tuple(str(f) for f in value)
        if not flds:
            raise ValueError('ProbeCloud must specify at least one field.')
        self._fields = flds

    @property
    def mesh(self):
        return self._mesh

    @mesh.setter
    def mesh(self, value):
        if value is not None and not isinstance(value, Mesh3D):
            raise TypeError('mesh must be a Mesh3D or None. Got {}.'.format(type(value)))
        self._mesh = value

    @property
    def interpolation_scheme(self):
        return self._interpolation_scheme

    @interpolation_scheme.setter
    def interpolation_scheme(self, value):
        if value not in INTERPOLATION_SCHEMES:
            raise ValueError(
                'Invalid interpolation_scheme {!r}. Choose from: {}'.format(
                    value, ', '.join(INTERPOLATION_SCHEMES)
                )
            )
        self._interpolation_scheme = value

    def sanitize_points(self, bounds_min, bounds_max, margin=0.0):
        """Filter points against domain bounds while preserving 1:1 original indices.

        Points with NaN/Inf coordinates or lying outside ``[bounds_min + margin, bounds_max - margin]``
        are recorded in ``out_of_bounds_indices`` so post-processing parsers can map
        results back to exact indices ``0..N-1`` with ``NaN``/``None`` placeholders.

        Returns:
            Tuple ``(valid_indices, valid_points, out_of_bounds_indices)``.
        """
        bmin = coerce_point3d(bounds_min, 'bounds_min')
        bmax = coerce_point3d(bounds_max, 'bounds_max')
        m = float(margin)
        valid_indices = []
        valid_points = []
        out_of_bounds_indices = []
        for idx, pt in enumerate(self._points):
            finite = (
                not (math.isnan(pt.x) or math.isinf(pt.x))
                and not (math.isnan(pt.y) or math.isinf(pt.y))
                and not (math.isnan(pt.z) or math.isinf(pt.z))
            )
            inside = (
                finite
                and (bmin.x + m <= pt.x <= bmax.x - m)
                and (bmin.y + m <= pt.y <= bmax.y - m)
                and (bmin.z + m <= pt.z <= bmax.z - m)
            )
            if inside:
                valid_indices.append(idx)
                valid_points.append(pt)
            else:
                out_of_bounds_indices.append(idx)
        return valid_indices, valid_points, out_of_bounds_indices

    def move(self, moving_vec):
        """Translate all probe points along a 3D vector in place."""
        self._points = tuple(p.move(moving_vec) for p in self._points)
        if self._mesh is not None:
            self._mesh = self._mesh.move(moving_vec)

    def scale(self, factor, origin=None):
        """Scale all probe points by a factor from an origin in place."""
        self._points = tuple(p.scale(factor, origin) for p in self._points)
        if self._mesh is not None:
            self._mesh = self._mesh.scale(factor, origin)

    def to_dict(self):
        base = self._base_dict()
        base['points'] = [p.to_dict() for p in self._points]
        base['fields'] = list(self._fields)
        base['mesh'] = self._mesh.to_dict() if self._mesh is not None else None
        base['interpolation_scheme'] = self._interpolation_scheme
        return base

    def __copy__(self):
        return ProbeCloud(
            identifier=self._identifier,
            points=self._points,
            fields=self._fields,
            mesh=self._mesh,
            interpolation_scheme=self._interpolation_scheme,
            display_name=self._display_name,
            user_data=None if self._user_data is None else dict(self._user_data),
        )


class CuttingPlane(_Base):
    """Post-processing cutting plane slice definition."""
    __slots__ = ('_origin', '_normal', '_fields', '_interpolate', '_offsets')

    def __init__(
        self,
        identifier,
        origin,
        normal=Vector3D(0.0, 0.0, 1.0),
        fields=('U', 'p'),
        interpolate=True,
        offsets=(),
        display_name=None,
        user_data=None,
    ):
        super(CuttingPlane, self).__init__(identifier, display_name=display_name, user_data=user_data)
        self.origin = origin
        self.normal = normal
        self.fields = fields
        self.interpolate = interpolate
        self.offsets = offsets

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'CuttingPlane':
            raise ValueError('Expected CuttingPlane dict, got type={!r}.'.format(data.get('type')))
        return cls(
            identifier=data['identifier'],
            origin=Point3D.from_dict(data['origin']),
            normal=Vector3D.from_dict(data['normal']),
            fields=data.get('fields', ('U', 'p')),
            interpolate=data.get('interpolate', True),
            offsets=data.get('offsets', ()),
            display_name=data.get('display_name'),
            user_data=data.get('user_data'),
        )

    @property
    def origin(self):
        return self._origin

    @origin.setter
    def origin(self, value):
        self._origin = coerce_point3d(value, 'origin')

    @property
    def normal(self):
        return self._normal

    @normal.setter
    def normal(self, value):
        vec = coerce_vector3d(value, 'normal')
        if vec.magnitude == 0:
            raise ValueError('CuttingPlane normal cannot be zero vector.')
        self._normal = vec if abs(vec.magnitude - 1.0) <= 1e-12 else vec.normalize()

    @property
    def fields(self):
        return self._fields

    @fields.setter
    def fields(self, value):
        flds = tuple(str(f) for f in value)
        if not flds:
            raise ValueError('CuttingPlane must specify at least one field.')
        self._fields = flds

    @property
    def interpolate(self):
        return self._interpolate

    @interpolate.setter
    def interpolate(self, value):
        self._interpolate = bool(value)

    @property
    def offsets(self):
        return self._offsets

    @offsets.setter
    def offsets(self, value):
        self._offsets = tuple(float(v) for v in value)

    def scale(self, factor, origin=None):
        """Scale the cutting plane origin and offsets by a factor from an origin."""
        self._origin = self._origin.scale(factor, origin)
        self._offsets = tuple(o * factor for o in self._offsets)

    def to_dict(self):
        base = self._base_dict()
        base['origin'] = self._origin.to_dict()
        base['normal'] = self._normal.to_dict()
        base['fields'] = list(self._fields)
        base['interpolate'] = self._interpolate
        base['offsets'] = list(self._offsets)
        return base

    def __copy__(self):
        return CuttingPlane(
            identifier=self._identifier,
            origin=self._origin,
            normal=self._normal,
            fields=self._fields,
            interpolate=self._interpolate,
            offsets=self._offsets,
            display_name=self._display_name,
            user_data=None if self._user_data is None else dict(self._user_data),
        )


class IsoSurface(_Base):
    """Post-processing 3D iso-surface extraction definition."""
    __slots__ = ('_iso_field', '_iso_value', '_fields', '_interpolate')

    def __init__(
        self,
        identifier,
        iso_field='U',
        iso_value=1.0,
        fields=('U', 'p'),
        interpolate=True,
        display_name=None,
        user_data=None,
    ):
        super(IsoSurface, self).__init__(identifier, display_name=display_name, user_data=user_data)
        self.iso_field = iso_field
        self.iso_value = iso_value
        self.fields = fields
        self.interpolate = interpolate

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'IsoSurface':
            raise ValueError('Expected IsoSurface dict, got type={!r}.'.format(data.get('type')))
        return cls(
            identifier=data['identifier'],
            iso_field=data.get('iso_field', 'U'),
            iso_value=data.get('iso_value', 1.0),
            fields=data.get('fields', ('U', 'p')),
            interpolate=data.get('interpolate', True),
            display_name=data.get('display_name'),
            user_data=data.get('user_data'),
        )

    @property
    def iso_field(self):
        return self._iso_field

    @iso_field.setter
    def iso_field(self, value):
        self._iso_field = str(value)

    @property
    def iso_value(self):
        return self._iso_value

    @iso_value.setter
    def iso_value(self, value):
        self._iso_value = float(value)

    @property
    def fields(self):
        return self._fields

    @fields.setter
    def fields(self, value):
        flds = tuple(str(f) for f in value)
        if not flds:
            raise ValueError('IsoSurface must specify at least one field.')
        self._fields = flds

    @property
    def interpolate(self):
        return self._interpolate

    @interpolate.setter
    def interpolate(self, value):
        self._interpolate = bool(value)

    def to_dict(self):
        base = self._base_dict()
        base['iso_field'] = self._iso_field
        base['iso_value'] = self._iso_value
        base['fields'] = list(self._fields)
        base['interpolate'] = self._interpolate
        return base

    def __copy__(self):
        return IsoSurface(
            identifier=self._identifier,
            iso_field=self._iso_field,
            iso_value=self._iso_value,
            fields=self._fields,
            interpolate=self._interpolate,
            display_name=self._display_name,
            user_data=None if self._user_data is None else dict(self._user_data),
        )


class PatchSample(_Base):
    """Post-processing boundary patch field sampling definition (e.g. facade Cp, wall T)."""
    __slots__ = ('_patches', '_fields', '_interpolate')

    def __init__(
        self,
        identifier,
        patches,
        fields=('p', 'U'),
        interpolate=False,
        display_name=None,
        user_data=None,
    ):
        super(PatchSample, self).__init__(identifier, display_name=display_name, user_data=user_data)
        self.patches = patches
        self.fields = fields
        self.interpolate = interpolate

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'PatchSample':
            raise ValueError('Expected PatchSample dict, got type={!r}.'.format(data.get('type')))
        return cls(
            identifier=data['identifier'],
            patches=data['patches'],
            fields=data.get('fields', ('p', 'U')),
            interpolate=data.get('interpolate', False),
            display_name=data.get('display_name'),
            user_data=data.get('user_data'),
        )

    @property
    def patches(self):
        return self._patches

    @patches.setter
    def patches(self, value):
        ptchs = tuple(str(p) for p in value)
        if not ptchs:
            raise ValueError('PatchSample must specify at least one patch.')
        self._patches = ptchs

    @property
    def fields(self):
        return self._fields

    @fields.setter
    def fields(self, value):
        flds = tuple(str(f) for f in value)
        if not flds:
            raise ValueError('PatchSample must specify at least one field.')
        self._fields = flds

    @property
    def interpolate(self):
        return self._interpolate

    @interpolate.setter
    def interpolate(self, value):
        self._interpolate = bool(value)

    def to_dict(self):
        base = self._base_dict()
        base['patches'] = list(self._patches)
        base['fields'] = list(self._fields)
        base['interpolate'] = self._interpolate
        return base

    def __copy__(self):
        return PatchSample(
            identifier=self._identifier,
            patches=self._patches,
            fields=self._fields,
            interpolate=self._interpolate,
            display_name=self._display_name,
            user_data=None if self._user_data is None else dict(self._user_data),
        )


class StreamLines(_Base):
    """Post-processing 3D streamline integration definition."""
    __slots__ = ('_seed_points', '_velocity_field', '_fields', '_direction', '_life_time')

    def __init__(
        self,
        identifier,
        seed_points,
        velocity_field='U',
        fields=('U', 'p'),
        direction='both',
        life_time=1000,
        display_name=None,
        user_data=None,
    ):
        super(StreamLines, self).__init__(identifier, display_name=display_name, user_data=user_data)
        self.seed_points = seed_points
        self.velocity_field = velocity_field
        self.fields = fields
        self.direction = direction
        self.life_time = life_time

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'StreamLines':
            raise ValueError('Expected StreamLines dict, got type={!r}.'.format(data.get('type')))
        pts = [Point3D.from_dict(p) for p in data['seed_points']]
        return cls(
            identifier=data['identifier'],
            seed_points=pts,
            velocity_field=data.get('velocity_field', 'U'),
            fields=data.get('fields', ('U', 'p')),
            direction=data.get('direction', 'both'),
            life_time=data.get('life_time', 1000),
            display_name=data.get('display_name'),
            user_data=data.get('user_data'),
        )

    @property
    def seed_points(self):
        return self._seed_points

    @seed_points.setter
    def seed_points(self, value):
        pts = tuple(coerce_point3d(p, 'seed_point') for p in value)
        if not pts:
            raise ValueError('StreamLines must contain at least one seed point.')
        self._seed_points = pts

    @property
    def velocity_field(self):
        return self._velocity_field

    @velocity_field.setter
    def velocity_field(self, value):
        self._velocity_field = str(value)

    @property
    def fields(self):
        return self._fields

    @fields.setter
    def fields(self, value):
        flds = tuple(str(f) for f in value)
        if not flds:
            raise ValueError('StreamLines must specify at least one field.')
        self._fields = flds

    @property
    def direction(self):
        return self._direction

    @direction.setter
    def direction(self, value):
        if value not in STREAMLINE_DIRECTIONS:
            raise ValueError(
                'Invalid streamline direction {!r}. Choose from: {}'.format(
                    value, ', '.join(STREAMLINE_DIRECTIONS)
                )
            )
        self._direction = value

    @property
    def life_time(self):
        return self._life_time

    @life_time.setter
    def life_time(self, value):
        self._life_time = int_positive(value, 'life_time')

    def scale(self, factor, origin=None):
        """Scale all streamline seed points by a factor from an origin."""
        self._seed_points = tuple(p.scale(factor, origin) for p in self._seed_points)

    def to_dict(self):
        base = self._base_dict()
        base['seed_points'] = [p.to_dict() for p in self._seed_points]
        base['velocity_field'] = self._velocity_field
        base['fields'] = list(self._fields)
        base['direction'] = self._direction
        base['life_time'] = self._life_time
        return base

    def __copy__(self):
        return StreamLines(
            identifier=self._identifier,
            seed_points=self._seed_points,
            velocity_field=self._velocity_field,
            fields=self._fields,
            direction=self._direction,
            life_time=self._life_time,
            display_name=self._display_name,
            user_data=None if self._user_data is None else dict(self._user_data),
        )


class PostProcessSettings(object):
    """Collection of post-processing definitions executed via ``postProcess -func``."""
    __slots__ = (
        '_probe_clouds', '_cutting_planes', '_iso_surfaces',
        '_patch_samples', '_stream_lines', '_set_format', '_surface_format',
    )

    def __init__(
        self,
        probe_clouds=(),
        cutting_planes=(),
        iso_surfaces=(),
        patch_samples=(),
        stream_lines=(),
        set_format='csv',
        surface_format='vtk',
    ):
        self.probe_clouds = probe_clouds
        self.cutting_planes = cutting_planes
        self.iso_surfaces = iso_surfaces
        self.patch_samples = patch_samples
        self.stream_lines = stream_lines
        self.set_format = set_format
        self.surface_format = surface_format

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'PostProcessSettings':
            raise ValueError(
                'Expected PostProcessSettings dict, got type={!r}.'.format(data.get('type'))
            )
        return cls(
            probe_clouds=[ProbeCloud.from_dict(d) for d in data.get('probe_clouds', ())],
            cutting_planes=[CuttingPlane.from_dict(d) for d in data.get('cutting_planes', ())],
            iso_surfaces=[IsoSurface.from_dict(d) for d in data.get('iso_surfaces', ())],
            patch_samples=[PatchSample.from_dict(d) for d in data.get('patch_samples', ())],
            stream_lines=[StreamLines.from_dict(d) for d in data.get('stream_lines', ())],
            set_format=data.get('set_format', 'csv'),
            surface_format=data.get('surface_format', 'vtk'),
        )

    @property
    def probe_clouds(self):
        return self._probe_clouds

    @probe_clouds.setter
    def probe_clouds(self, value):
        items = tuple(value)
        for item in items:
            if not isinstance(item, ProbeCloud):
                raise TypeError('Expected ProbeCloud. Got {}.'.format(type(item)))
        self._probe_clouds = items

    @property
    def cutting_planes(self):
        return self._cutting_planes

    @cutting_planes.setter
    def cutting_planes(self, value):
        items = tuple(value)
        for item in items:
            if not isinstance(item, CuttingPlane):
                raise TypeError('Expected CuttingPlane. Got {}.'.format(type(item)))
        self._cutting_planes = items

    @property
    def iso_surfaces(self):
        return self._iso_surfaces

    @iso_surfaces.setter
    def iso_surfaces(self, value):
        items = tuple(value)
        for item in items:
            if not isinstance(item, IsoSurface):
                raise TypeError('Expected IsoSurface. Got {}.'.format(type(item)))
        self._iso_surfaces = items

    @property
    def patch_samples(self):
        return self._patch_samples

    @patch_samples.setter
    def patch_samples(self, value):
        items = tuple(value)
        for item in items:
            if not isinstance(item, PatchSample):
                raise TypeError('Expected PatchSample. Got {}.'.format(type(item)))
        self._patch_samples = items

    @property
    def stream_lines(self):
        return self._stream_lines

    @stream_lines.setter
    def stream_lines(self, value):
        items = tuple(value)
        for item in items:
            if not isinstance(item, StreamLines):
                raise TypeError('Expected StreamLines. Got {}.'.format(type(item)))
        self._stream_lines = items

    @property
    def set_format(self):
        return self._set_format

    @set_format.setter
    def set_format(self, value):
        if value not in SET_FORMATS:
            raise ValueError('Invalid set_format {!r}. Choose from: {}'.format(value, ', '.join(SET_FORMATS)))
        self._set_format = value

    @property
    def surface_format(self):
        return self._surface_format

    @surface_format.setter
    def surface_format(self, value):
        if value not in SURFACE_FORMATS:
            raise ValueError(
                'Invalid surface_format {!r}. Choose from: {}'.format(value, ', '.join(SURFACE_FORMATS))
            )
        self._surface_format = value

    def scale(self, factor, origin=None):
        """Scale all attached post-processing samplers by a factor from an origin."""
        for p in self._probe_clouds:
            p.scale(factor, origin)
        for c in self._cutting_planes:
            c.scale(factor, origin)
        for s in self._stream_lines:
            s.scale(factor, origin)

    def duplicate(self):
        return PostProcessSettings(
            probe_clouds=[p.duplicate() for p in self._probe_clouds],
            cutting_planes=[c.duplicate() for c in self._cutting_planes],
            iso_surfaces=[i.duplicate() for i in self._iso_surfaces],
            patch_samples=[p.duplicate() for p in self._patch_samples],
            stream_lines=[s.duplicate() for s in self._stream_lines],
            set_format=self._set_format,
            surface_format=self._surface_format,
        )

    def to_dict(self):
        return {
            'type': 'PostProcessSettings',
            'probe_clouds': [p.to_dict() for p in self._probe_clouds],
            'cutting_planes': [c.to_dict() for c in self._cutting_planes],
            'iso_surfaces': [i.to_dict() for i in self._iso_surfaces],
            'patch_samples': [p.to_dict() for p in self._patch_samples],
            'stream_lines': [s.to_dict() for s in self._stream_lines],
            'set_format': self._set_format,
            'surface_format': self._surface_format,
        }

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'PostProcessSettings(probes={}, planes={}, isos={}, patches={}, streamlines={})'.format(
            len(self._probe_clouds),
            len(self._cutting_planes),
            len(self._iso_surfaces),
            len(self._patch_samples),
            len(self._stream_lines),
        )
