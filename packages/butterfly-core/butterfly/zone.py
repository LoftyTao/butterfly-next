# coding: utf-8
"""Volumetric Zone (room / cellZone / porous media / volumetric heat source)."""
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from ._base import _Base
from .geometry import BoundingBox3D, coerce_point3d
from .properties import ZoneProperties
from .typing import float_in_range, tuple_with_length

ZONE_ROLES = (
    'room', 'fluid_air', 'solid_building', 'solid_ground',
    'vegetation_canopy', 'porous_media', 'heat_source',
)


class Zone(_Base):
    """A volumetric CFD subdomain (room, cellZone, porous canopy, or heat source).

    Args:
        identifier: OpenFOAM-safe cellZone / region identifier.
        role: Semantic zone role (default ``'room'``).
        faces: Optional sequence of ``Face3D`` forming the zone shell.
        bounding_box: Optional ``BoundingBox3D`` (auto-computed from ``faces`` if omitted).
        porosity: Optional porosity fraction in (0, 1].
        darcy_coeff: Optional Darcy viscous resistance vector ``(dx, dy, dz)`` [1/m2].
        forchheimer_coeff: Optional Forchheimer inertial resistance ``(fx, fy, fz)`` [1/m].
        heat_source_w_m3: Optional volumetric sensible heat source [W/m3].
        heat_source_w: Optional total sensible heat source [W].
        location_point: Optional interior ``Point3D`` (e.g., for snappyHexMesh / cellZone).
        display_name: Optional human-readable label.
        user_data: Optional metadata dictionary.
    """
    __slots__ = (
        '_role', '_faces', '_bounding_box', '_porosity',
        '_darcy_coeff', '_forchheimer_coeff', '_heat_source_w_m3',
        '_heat_source_w', '_location_point',
    )

    def __init__(
        self,
        identifier,
        role='room',
        faces=None,
        bounding_box=None,
        porosity=None,
        darcy_coeff=None,
        forchheimer_coeff=None,
        heat_source_w_m3=None,
        heat_source_w=None,
        location_point=None,
        display_name=None,
        user_data=None,
    ):
        super(Zone, self).__init__(identifier, display_name=display_name, user_data=user_data)
        self.role = role
        self._faces = None
        if faces is not None:
            face_tuple = tuple(faces)
            for f in face_tuple:
                if not isinstance(f, Face3D):
                    raise TypeError('Zone faces must be Face3D objects. Got {}.'.format(type(f)))
            self._faces = face_tuple

        if bounding_box is not None:
            if not isinstance(bounding_box, BoundingBox3D):
                raise TypeError('bounding_box must be a BoundingBox3D. Got {}.'.format(type(bounding_box)))
            self._bounding_box = bounding_box
        elif self._faces:
            pts = []
            for f in self._faces:
                pts.append(f.min)
                pts.append(f.max)
            self._bounding_box = BoundingBox3D.from_points(pts)
        else:
            self._bounding_box = None

        self.porosity = porosity
        self.darcy_coeff = darcy_coeff
        self.forchheimer_coeff = forchheimer_coeff
        self.heat_source_w_m3 = heat_source_w_m3
        self.heat_source_w = heat_source_w
        self.location_point = location_point
        self._properties = ZoneProperties(self)

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'Zone':
            raise ValueError('Expected Zone dict, got type={!r}.'.format(data.get('type')))
        faces = [Face3D.from_dict(f) for f in data['faces']] if data.get('faces') else None
        bbox = BoundingBox3D.from_dict(data['bounding_box']) if data.get('bounding_box') else None
        loc = Point3D.from_dict(data['location_point']) if data.get('location_point') else None
        obj = cls(
            identifier=data['identifier'],
            role=data.get('role', 'room'),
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
        if 'properties' in data and data['properties'] is not None:
            obj._properties._load_extension_attr_from_dict(data['properties'])
        return obj

    @property
    def role(self):
        return self._role

    @role.setter
    def role(self, value):
        if value not in ZONE_ROLES:
            raise ValueError('Invalid zone role {!r}. Choose from: {}'.format(value, ', '.join(ZONE_ROLES)))
        self._role = value

    @property
    def faces(self):
        return self._faces

    @property
    def bounding_box(self):
        return self._bounding_box

    @property
    def porosity(self):
        return self._porosity

    @porosity.setter
    def porosity(self, value):
        if value is None:
            self._porosity = None
        else:
            val = float_in_range(value, 0.0, 1.0, 'porosity')
            if val <= 0.0:
                raise ValueError('Input porosity must be > 0 and <= 1.0. Got {}.'.format(value))
            self._porosity = val

    @property
    def darcy_coeff(self):
        return self._darcy_coeff

    @darcy_coeff.setter
    def darcy_coeff(self, value):
        self._darcy_coeff = None if value is None else tuple_with_length(value, 3, float, 'darcy_coeff')

    @property
    def forchheimer_coeff(self):
        return self._forchheimer_coeff

    @forchheimer_coeff.setter
    def forchheimer_coeff(self, value):
        self._forchheimer_coeff = None if value is None else tuple_with_length(value, 3, float, 'forchheimer_coeff')

    @property
    def heat_source_w_m3(self):
        return self._heat_source_w_m3

    @heat_source_w_m3.setter
    def heat_source_w_m3(self, value):
        self._heat_source_w_m3 = None if value is None else float(value)

    @property
    def heat_source_w(self):
        return self._heat_source_w

    @heat_source_w.setter
    def heat_source_w(self, value):
        self._heat_source_w = None if value is None else float(value)

    @property
    def location_point(self):
        return self._location_point

    @location_point.setter
    def location_point(self, value):
        self._location_point = None if value is None else coerce_point3d(value, 'location_point')

    def move(self, moving_vec):
        """Translate this Zone and its faces along a 3D vector in place."""
        if self._faces is not None:
            self._faces = tuple(f.move(moving_vec) for f in self._faces)
        if self._bounding_box is not None:
            self._bounding_box = self._bounding_box.move(moving_vec)
        if self._location_point is not None:
            self._location_point = self._location_point.move(moving_vec)
        self._properties.move(moving_vec)

    def scale(self, factor, origin=None):
        """Scale this Zone and its faces by a factor from an origin in place."""
        if self._faces is not None:
            self._faces = tuple(f.scale(factor, origin) for f in self._faces)
        if self._bounding_box is not None:
            self._bounding_box = self._bounding_box.scale(factor, origin)
        if self._location_point is not None:
            self._location_point = self._location_point.scale(factor, origin)
        self._properties.scale(factor, origin)

    def to_dict(self, abridged=False, include=None):
        base = self._base_dict()
        base['role'] = self._role
        base['faces'] = [f.to_dict() for f in self._faces] if self._faces is not None else None
        base['bounding_box'] = self._bounding_box.to_dict() if self._bounding_box is not None else None
        base['porosity'] = self._porosity
        base['darcy_coeff'] = list(self._darcy_coeff) if self._darcy_coeff is not None else None
        base['forchheimer_coeff'] = list(self._forchheimer_coeff) if self._forchheimer_coeff is not None else None
        base['heat_source_w_m3'] = self._heat_source_w_m3
        base['heat_source_w'] = self._heat_source_w
        base['location_point'] = self._location_point.to_dict() if self._location_point is not None else None
        base['properties'] = self._properties.to_dict(abridged=abridged, include=include)
        return base

    def __copy__(self):
        new_obj = Zone(
            identifier=self._identifier,
            role=self._role,
            faces=self._faces,
            bounding_box=None if self._bounding_box is None else self._bounding_box.duplicate(),
            porosity=self._porosity,
            darcy_coeff=self._darcy_coeff,
            forchheimer_coeff=self._forchheimer_coeff,
            heat_source_w_m3=self._heat_source_w_m3,
            heat_source_w=self._heat_source_w,
            location_point=self._location_point,
            display_name=self._display_name,
            user_data=None if self._user_data is None else dict(self._user_data),
        )
        new_obj._properties._duplicate_extension_attr(self._properties)
        return new_obj

    def __repr__(self):
        return 'Zone: {} [{}]'.format(self.display_name, self._role)
