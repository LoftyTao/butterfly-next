# coding: utf-8
"""Volumetric and distance-based mesh refinement regions."""
from ladybug_geometry.geometry3d.mesh import Mesh3D

from ._base import _Base
from .geometry import BoundingBox3D
from .typing import float_positive, int_positive

REFINEMENT_MODES = ('inside', 'outside', 'distance')


class RefinementRegion(_Base):
    """Volumetric or distance-shell mesh refinement region.

    Args:
        identifier: OpenFOAM-safe region identifier.
        bounding_box: Optional ``BoundingBox3D`` for box refinement.
        geometry: Optional ``Mesh3D`` for arbitrary surface/shell refinement.
        mode: Refinement mode: ``'inside'``, ``'outside'``, or ``'distance'``.
        levels: Sequence of ``(distance_m, level)`` pairs (default ``((1e15, 1),)``).
        display_name: Optional human-readable label.
        user_data: Optional metadata dictionary.
    """
    __slots__ = ('_bounding_box', '_geometry', '_mode', '_levels')

    def __init__(
        self,
        identifier,
        bounding_box=None,
        geometry=None,
        mode='inside',
        levels=((1e15, 1),),
        display_name=None,
        user_data=None,
    ):
        super(RefinementRegion, self).__init__(identifier, display_name=display_name, user_data=user_data)
        if bounding_box is None and geometry is None:
            raise ValueError('RefinementRegion requires either bounding_box or geometry.')
        if bounding_box is not None and not isinstance(bounding_box, BoundingBox3D):
            raise TypeError('bounding_box must be a BoundingBox3D. Got {}.'.format(type(bounding_box)))
        if geometry is not None and not isinstance(geometry, Mesh3D):
            raise TypeError('geometry must be a Mesh3D. Got {}.'.format(type(geometry)))
        self._bounding_box = bounding_box
        self._geometry = geometry
        self.mode = mode
        self.levels = levels

    @classmethod
    def from_box(cls, identifier, min_point, max_point, level=1, mode='inside'):
        """Create an axis-aligned box RefinementRegion."""
        bbox = BoundingBox3D(min_point, max_point)
        return cls(
            identifier=identifier,
            bounding_box=bbox,
            mode=mode,
            levels=((1e15, int_positive(level, 'level')),),
        )

    @classmethod
    def from_distance(cls, identifier, geometry, levels):
        """Create a distance-mode RefinementRegion around a Mesh3D."""
        return cls(
            identifier=identifier,
            geometry=geometry,
            mode='distance',
            levels=levels,
        )

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'RefinementRegion':
            raise ValueError(
                'Expected RefinementRegion dict, got type={!r}.'.format(data.get('type'))
            )
        bbox = BoundingBox3D.from_dict(data['bounding_box']) if data.get('bounding_box') else None
        geo = Mesh3D.from_dict(data['geometry']) if data.get('geometry') else None
        return cls(
            identifier=data['identifier'],
            bounding_box=bbox,
            geometry=geo,
            mode=data.get('mode', 'inside'),
            levels=data.get('levels', ((1e15, 1),)),
            display_name=data.get('display_name'),
            user_data=data.get('user_data'),
        )

    @property
    def bounding_box(self):
        return self._bounding_box

    @property
    def geometry(self):
        return self._geometry

    @property
    def mode(self):
        return self._mode

    @mode.setter
    def mode(self, value):
        if value not in REFINEMENT_MODES:
            raise ValueError(
                'Invalid refinement mode {!r}. Choose from: {}'.format(
                    value, ', '.join(REFINEMENT_MODES)
                )
            )
        self._mode = value

    @property
    def levels(self):
        return self._levels

    @levels.setter
    def levels(self, value):
        parsed = []
        for item in value:
            if len(item) != 2:
                raise ValueError('Each level entry must be (distance, level). Got {!r}.'.format(item))
            parsed.append((float_positive(item[0], 'distance'), int_positive(item[1], 'level')))
        if not parsed:
            raise ValueError('levels must contain at least one (distance, level) pair.')
        self._levels = tuple(parsed)

    def move(self, moving_vec):
        """Translate this refinement region along a 3D vector in place."""
        if self._bounding_box is not None:
            self._bounding_box = self._bounding_box.move(moving_vec)
        if self._geometry is not None:
            self._geometry = self._geometry.move(moving_vec)

    def scale(self, factor, origin=None):
        """Scale this refinement region by a factor from an origin in place."""
        if self._bounding_box is not None:
            self._bounding_box = self._bounding_box.scale(factor, origin)
        if self._geometry is not None:
            self._geometry = self._geometry.scale(factor, origin)
        if self._mode == 'distance':
            self._levels = tuple((d * factor, lvl) for d, lvl in self._levels)

    def to_dict(self):
        base = self._base_dict()
        base['bounding_box'] = self._bounding_box.to_dict() if self._bounding_box is not None else None
        base['geometry'] = self._geometry.to_dict() if self._geometry is not None else None
        base['mode'] = self._mode
        base['levels'] = [[d, lvl] for d, lvl in self._levels]
        return base

    def __copy__(self):
        return RefinementRegion(
            identifier=self._identifier,
            bounding_box=None if self._bounding_box is None else self._bounding_box.duplicate(),
            geometry=self._geometry,
            mode=self._mode,
            levels=self._levels,
            display_name=self._display_name,
            user_data=None if self._user_data is None else dict(self._user_data),
        )

    def __repr__(self):
        return 'RefinementRegion: {} [{} {}]'.format(
            self.display_name, self._mode, self._levels
        )
