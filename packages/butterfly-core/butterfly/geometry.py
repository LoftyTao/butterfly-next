# coding: utf-8
"""Geometry helpers wrapping ladybug-geometry primitives."""
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
from ladybug_geometry.geometry3d.plane import Plane
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.mesh import Mesh3D


def coerce_point3d(value, name='point'):
    """Convert a Point3D, dict, or 3-sequence into a ladybug_geometry Point3D."""
    if isinstance(value, Point3D):
        return value
    if isinstance(value, dict):
        return Point3D.from_dict(value)
    if isinstance(value, (list, tuple)) and len(value) == 3:
        return Point3D(float(value[0]), float(value[1]), float(value[2]))
    raise TypeError(
        'Expected Point3D, dict, or (x, y, z) for {}. Got {!r}.'.format(name, value)
    )


def coerce_vector3d(value, name='vector'):
    """Convert a Vector3D, dict, or 3-sequence into a ladybug_geometry Vector3D."""
    if isinstance(value, Vector3D):
        return value
    if isinstance(value, dict):
        return Vector3D.from_dict(value)
    if isinstance(value, (list, tuple)) and len(value) == 3:
        return Vector3D(float(value[0]), float(value[1]), float(value[2]))
    raise TypeError(
        'Expected Vector3D, dict, or (x, y, z) for {}. Got {!r}.'.format(name, value)
    )


class BoundingBox3D(object):
    """Axis-aligned 3D bounding box defined by min_point and max_point.

    Args:
        min_point: Minimum corner Point3D (or 3-tuple).
        max_point: Maximum corner Point3D (or 3-tuple).
    """
    __slots__ = ('_min_point', '_max_point')

    def __init__(self, min_point, max_point):
        p_min = coerce_point3d(min_point, 'min_point')
        p_max = coerce_point3d(max_point, 'max_point')
        if p_max.x < p_min.x or p_max.y < p_min.y or p_max.z < p_min.z:
            raise ValueError(
                'max_point {} must be >= min_point {} in all axes.'.format(p_max, p_min)
            )
        self._min_point = p_min
        self._max_point = p_max

    @classmethod
    def from_points(cls, points):
        """Build a BoundingBox3D enclosing an iterable of Point3D objects."""
        pts = [coerce_point3d(p) for p in points]
        if not pts:
            raise ValueError('Cannot compute BoundingBox3D from empty points.')
        min_pt = Point3D(
            min(p.x for p in pts),
            min(p.y for p in pts),
            min(p.z for p in pts),
        )
        max_pt = Point3D(
            max(p.x for p in pts),
            max(p.y for p in pts),
            max(p.z for p in pts),
        )
        return cls(min_pt, max_pt)

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'BoundingBox3D':
            raise ValueError(
                'Expected BoundingBox3D dict, got type={!r}.'.format(data.get('type'))
            )
        return cls(
            Point3D.from_dict(data['min_point']),
            Point3D.from_dict(data['max_point']),
        )

    @property
    def min_point(self):
        return self._min_point

    @property
    def max_point(self):
        return self._max_point

    @property
    def dx(self):
        return self._max_point.x - self._min_point.x

    @property
    def dy(self):
        return self._max_point.y - self._min_point.y

    @property
    def dz(self):
        return self._max_point.z - self._min_point.z

    @property
    def center(self):
        return Point3D(
            0.5 * (self._min_point.x + self._max_point.x),
            0.5 * (self._min_point.y + self._max_point.y),
            0.5 * (self._min_point.z + self._max_point.z),
        )

    @property
    def volume(self):
        return self.dx * self.dy * self.dz

    def contains_point(self, point, margin=0.0):
        """Return True if a 3D point lies within this box expanded by margin."""
        p = coerce_point3d(point)
        return (
            self._min_point.x - margin <= p.x <= self._max_point.x + margin
            and self._min_point.y - margin <= p.y <= self._max_point.y + margin
            and self._min_point.z - margin <= p.z <= self._max_point.z + margin
        )

    def move(self, moving_vec):
        """Translate this bounding box along a 3D vector in place."""
        vec = coerce_vector3d(moving_vec)
        return BoundingBox3D(self._min_point.move(vec), self._max_point.move(vec))

    def scale(self, factor, origin=None):
        """Scale this bounding box by a factor from an origin in place."""
        p1 = self._min_point.scale(factor, origin)
        p2 = self._max_point.scale(factor, origin)
        return BoundingBox3D.from_points((p1, p2))

    def duplicate(self):
        return BoundingBox3D(self._min_point, self._max_point)

    def to_dict(self):
        return {
            'type': 'BoundingBox3D',
            'min_point': self._min_point.to_dict(),
            'max_point': self._max_point.to_dict(),
        }

    def __eq__(self, other):
        return (
            isinstance(other, BoundingBox3D)
            and self._min_point == other._min_point
            and self._max_point == other._max_point
        )

    def __ne__(self, other):
        return not self.__eq__(other)

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'BoundingBox3D({}, {})'.format(self._min_point, self._max_point)


__all__ = [
    'Point3D',
    'Vector3D',
    'Plane',
    'Face3D',
    'Mesh3D',
    'BoundingBox3D',
    'coerce_point3d',
    'coerce_vector3d',
]
