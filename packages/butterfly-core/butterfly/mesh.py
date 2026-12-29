# coding: utf-8
"""Meshing settings, COST 732/AIJ/Franke WindTunnelBuilder, and MeshQualityReport."""
import math
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from .boundarycondition import ABLInletBC, PressureOutletBC, SymmetryBC, WallBC
from .geometry import BoundingBox3D, coerce_point3d
from .surface import BoundarySurface
from .typing import (
    float_in_range,
    float_positive,
    float_strictly_positive,
    int_in_range,
    int_positive,
    tuple_with_length,
)

MESH_BACKENDS = ('blockMesh', 'snappyHexMesh', 'cfMesh')


def _cell_count(value, name='n_cells'):
    count = float_strictly_positive(value, name)
    if int(count) != count:
        raise ValueError('{} must be an integer. Got {}.'.format(name, value))
    return int(count)


def _axis_grading(value):
    """Accept a single end/start ratio or (length, cells, ratio) weights."""
    if not isinstance(value, (tuple, list)):
        return float_strictly_positive(value, 'grading')
    if not value:
        raise ValueError('An axis grading needs at least one segment.')
    return tuple(tuple_with_length(row, 3, float_strictly_positive, 'grading segment')
                 for row in value)


def _segment_counts(segments, count):
    """Match OpenFOAM lineDivide rounding, including its largest-section correction."""
    weights = [row[1] for row in segments]
    total = sum(weights)
    counts = [int(w / total * count + 0.5) for w in weights]
    counts[weights.index(max(weights))] += count - sum(counts)
    if min(counts) < 1:
        raise ValueError('A grading segment would have zero cells. Increase n_cells '
                         'or adjust the cell weights {}.'.format(weights))
    return counts


def _validate_grading(grading, counts):
    for axis, count in zip(grading, counts):
        if isinstance(axis, tuple):
            _segment_counts(axis, count)


class BlockMeshSettings(object):
    """Cartesian block with per-axis end/start ratios or multi-grading segments.

    Each multi-grading segment is a positive triple of relative length, relative
    cell count and end/start cell width ratio, ordered from min to max.
    """
    __slots__ = ('_min_point', '_max_point', '_cell_size', '_n_cells', '_grading')

    def __init__(
        self,
        min_point,
        max_point,
        cell_size=1.0,
        n_cells=None,
        grading=(1.0, 1.0, 1.0),
    ):
        pmin = coerce_point3d(min_point, 'min_point')
        pmax = coerce_point3d(max_point, 'max_point')
        for pt in (pmin, pmax):
            for coord in pt:
                float_in_range(coord, input_name='block bounds')
        if pmax.x <= pmin.x or pmax.y <= pmin.y or pmax.z <= pmin.z:
            raise ValueError('BlockMesh max_point must be strictly greater than min_point on all axes.')
        self._min_point = pmin
        self._max_point = pmax
        self.cell_size = cell_size
        self.n_cells = n_cells
        self.grading = grading

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'BlockMeshSettings':
            raise ValueError('Expected BlockMeshSettings dict, got type={!r}.'.format(data.get('type')))
        return cls(
            min_point=Point3D.from_dict(data['min_point']),
            max_point=Point3D.from_dict(data['max_point']),
            cell_size=data.get('cell_size', 1.0),
            n_cells=data.get('n_cells'),
            grading=data.get('grading', (1.0, 1.0, 1.0)),
        )

    @property
    def min_point(self):
        return self._min_point

    @property
    def max_point(self):
        return self._max_point

    @property
    def cell_size(self):
        return self._cell_size

    @cell_size.setter
    def cell_size(self, value):
        size = float_strictly_positive(value, 'cell_size')
        if hasattr(self, '_grading') and self._n_cells is None:
            _validate_grading(self._grading, self._counts_from_size(size))
        self._cell_size = size

    @property
    def n_cells(self):
        return self._n_cells

    @n_cells.setter
    def n_cells(self, value):
        nc = None if value is None else tuple_with_length(value, 3, _cell_count, 'n_cells')
        if hasattr(self, '_grading'):
            _validate_grading(self._grading, nc or self._counts_from_size(self._cell_size))
        self._n_cells = nc

    def _counts_from_size(self, size):
        return tuple(max(1, int(math.ceil((hi - lo) / size)))
                     for lo, hi in zip(self._min_point, self._max_point))

    @property
    def resolved_n_cells(self):
        """Return explicit ``n_cells`` or auto-computed ``(nx, ny, nz)`` from ``cell_size``."""
        return self._n_cells or self._counts_from_size(self._cell_size)

    @property
    def grading(self):
        return self._grading

    @grading.setter
    def grading(self, value):
        gr = tuple_with_length(value, 3, _axis_grading, 'grading')
        _validate_grading(gr, self.resolved_n_cells)
        self._grading = gr

    def axis_edges(self, axis):
        """Return ordered cell edge coordinates on axis 0, 1 or 2 before snappy."""
        grading = self.grading[axis]
        segments = grading if isinstance(grading, tuple) else ((1.0, 1.0, grading),)
        counts = _segment_counts(segments, self.resolved_n_cells[axis])
        start = self.min_point[axis]
        scale = (self.max_point[axis] - start) / sum(seg[0] for seg in segments)
        edges = [start]
        for (length, _, ratio), count in zip(segments, counts):
            span = length * scale
            step = math.log(ratio) / (count - 1) if count > 1 else 0.0
            denominator = math.expm1(step * count) if step else count
            for i in range(1, count):
                fraction = (math.expm1(step * i) if step else float(i)) / denominator
                edges.append(start + span * fraction)
            start += span
            edges.append(start)
        edges[-1] = self.max_point[axis]
        return edges

    def scale(self, factor, origin=None):
        """Scale block coordinates and cell size by a factor from an origin."""
        p1 = self._min_point.scale(factor, origin)
        p2 = self._max_point.scale(factor, origin)
        bbox = BoundingBox3D.from_points((p1, p2))
        self._min_point = bbox.min_point
        self._max_point = bbox.max_point
        self._cell_size *= factor

    def duplicate(self):
        return BlockMeshSettings(
            min_point=self._min_point,
            max_point=self._max_point,
            cell_size=self._cell_size,
            n_cells=self._n_cells,
            grading=self._grading,
        )

    def to_dict(self):
        return {
            'type': 'BlockMeshSettings',
            'min_point': self._min_point.to_dict(),
            'max_point': self._max_point.to_dict(),
            'cell_size': self._cell_size,
            'n_cells': list(self._n_cells) if self._n_cells is not None else None,
            'grading': [[list(row) for row in axis] if isinstance(axis, tuple) else axis
                        for axis in self._grading],
        }

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'BlockMeshSettings(n_cells={}, cell_size={})'.format(
            self.resolved_n_cells, self._cell_size
        )


class LayerSettings(object):
    """Prismatic boundary layer controls for snappyHexMesh and cfMesh."""
    __slots__ = (
        '_enabled', '_n_surface_layers', '_expansion_ratio',
        '_final_layer_thickness', '_first_layer_thickness', '_min_thickness',
        '_relative_sizes', '_feature_angle', '_n_layer_iter',
    )

    def __init__(
        self,
        enabled=False,
        n_surface_layers=3,
        expansion_ratio=1.2,
        final_layer_thickness=0.5,
        first_layer_thickness=None,
        min_thickness=0.1,
        relative_sizes=True,
        feature_angle=60.0,
        n_layer_iter=50,
    ):
        self.enabled = enabled
        self.n_surface_layers = n_surface_layers
        self.expansion_ratio = expansion_ratio
        self.final_layer_thickness = final_layer_thickness
        self.first_layer_thickness = first_layer_thickness
        self.min_thickness = min_thickness
        self.relative_sizes = relative_sizes
        self.feature_angle = feature_angle
        self.n_layer_iter = n_layer_iter

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'LayerSettings':
            raise ValueError('Expected LayerSettings dict, got type={!r}.'.format(data.get('type')))
        return cls(
            enabled=data.get('enabled', False),
            n_surface_layers=data.get('n_surface_layers', 3),
            expansion_ratio=data.get('expansion_ratio', 1.2),
            final_layer_thickness=data.get('final_layer_thickness', 0.5),
            first_layer_thickness=data.get('first_layer_thickness'),
            min_thickness=data.get('min_thickness', 0.1),
            relative_sizes=data.get('relative_sizes', True),
            feature_angle=data.get('feature_angle', 60.0),
            n_layer_iter=data.get('n_layer_iter', 50),
        )

    @property
    def enabled(self):
        return self._enabled

    @enabled.setter
    def enabled(self, value):
        self._enabled = bool(value)

    @property
    def n_surface_layers(self):
        return self._n_surface_layers

    @n_surface_layers.setter
    def n_surface_layers(self, value):
        self._n_surface_layers = int_positive(value, 'n_surface_layers')

    @property
    def expansion_ratio(self):
        return self._expansion_ratio

    @expansion_ratio.setter
    def expansion_ratio(self, value):
        self._expansion_ratio = float_in_range(value, 1.0, 5.0, 'expansion_ratio')

    @property
    def final_layer_thickness(self):
        return self._final_layer_thickness

    @final_layer_thickness.setter
    def final_layer_thickness(self, value):
        self._final_layer_thickness = float_strictly_positive(value, 'final_layer_thickness')

    @property
    def first_layer_thickness(self):
        return self._first_layer_thickness

    @first_layer_thickness.setter
    def first_layer_thickness(self, value):
        self._first_layer_thickness = (
            None if value is None else float_strictly_positive(value, 'first_layer_thickness')
        )

    @property
    def min_thickness(self):
        return self._min_thickness

    @min_thickness.setter
    def min_thickness(self, value):
        self._min_thickness = float_strictly_positive(value, 'min_thickness')

    @property
    def relative_sizes(self):
        return self._relative_sizes

    @relative_sizes.setter
    def relative_sizes(self, value):
        self._relative_sizes = bool(value)

    @property
    def feature_angle(self):
        return self._feature_angle

    @feature_angle.setter
    def feature_angle(self, value):
        self._feature_angle = float_in_range(value, 0.0, 180.0, 'feature_angle')

    @property
    def n_layer_iter(self):
        return self._n_layer_iter

    @n_layer_iter.setter
    def n_layer_iter(self, value):
        self._n_layer_iter = int_positive(value, 'n_layer_iter')

    def duplicate(self):
        return LayerSettings.from_dict(self.to_dict())

    def to_dict(self):
        return {
            'type': 'LayerSettings',
            'enabled': self._enabled,
            'n_surface_layers': self._n_surface_layers,
            'expansion_ratio': self._expansion_ratio,
            'final_layer_thickness': self._final_layer_thickness,
            'first_layer_thickness': self._first_layer_thickness,
            'min_thickness': self._min_thickness,
            'relative_sizes': self._relative_sizes,
            'feature_angle': self._feature_angle,
            'n_layer_iter': self._n_layer_iter,
        }


class SnappyHexMeshSettings(object):
    """3-stage snappyHexMesh (castellatedMesh, snap, addLayers) settings."""
    __slots__ = (
        '_castellated_mesh', '_snap', '_add_layers', '_location_in_mesh',
        '_max_local_cells', '_max_global_cells', '_min_refinement_cells',
        '_n_cells_between_levels', '_resolve_feature_angle',
        '_feature_included_angle', '_explicit_feature_snap',
        '_n_smooth_patch', '_snap_tolerance', '_n_solve_iter',
        '_n_relax_iter', '_n_feature_snap_iter', '_layers',
    )

    def __init__(
        self,
        castellated_mesh=True,
        snap=True,
        add_layers=False,
        location_in_mesh=None,
        max_local_cells=100000,
        max_global_cells=2000000,
        min_refinement_cells=10,
        n_cells_between_levels=3,
        resolve_feature_angle=30.0,
        feature_included_angle=150.0,
        explicit_feature_snap=True,
        n_smooth_patch=3,
        snap_tolerance=2.0,
        n_solve_iter=30,
        n_relax_iter=5,
        n_feature_snap_iter=10,
        layers=None,
    ):
        self.castellated_mesh = castellated_mesh
        self.snap = snap
        self.add_layers = add_layers
        self.location_in_mesh = location_in_mesh
        self.max_local_cells = max_local_cells
        self.max_global_cells = max_global_cells
        self.min_refinement_cells = min_refinement_cells
        self.n_cells_between_levels = n_cells_between_levels
        self.resolve_feature_angle = resolve_feature_angle
        self.feature_included_angle = feature_included_angle
        self.explicit_feature_snap = explicit_feature_snap
        self.n_smooth_patch = n_smooth_patch
        self.snap_tolerance = snap_tolerance
        self.n_solve_iter = n_solve_iter
        self.n_relax_iter = n_relax_iter
        self.n_feature_snap_iter = n_feature_snap_iter
        self.layers = layers if layers is not None else LayerSettings(enabled=add_layers)

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'SnappyHexMeshSettings':
            raise ValueError(
                'Expected SnappyHexMeshSettings dict, got type={!r}.'.format(data.get('type'))
            )
        loc = Point3D.from_dict(data['location_in_mesh']) if data.get('location_in_mesh') else None
        layers = LayerSettings.from_dict(data['layers']) if data.get('layers') else LayerSettings()
        return cls(
            castellated_mesh=data.get('castellated_mesh', True),
            snap=data.get('snap', True),
            add_layers=data.get('add_layers', False),
            location_in_mesh=loc,
            max_local_cells=data.get('max_local_cells', 100000),
            max_global_cells=data.get('max_global_cells', 2000000),
            min_refinement_cells=data.get('min_refinement_cells', 10),
            n_cells_between_levels=data.get('n_cells_between_levels', 3),
            resolve_feature_angle=data.get('resolve_feature_angle', 30.0),
            feature_included_angle=data.get('feature_included_angle', 150.0),
            explicit_feature_snap=data.get('explicit_feature_snap', True),
            n_smooth_patch=data.get('n_smooth_patch', 3),
            snap_tolerance=data.get('snap_tolerance', 2.0),
            n_solve_iter=data.get('n_solve_iter', 30),
            n_relax_iter=data.get('n_relax_iter', 5),
            n_feature_snap_iter=data.get('n_feature_snap_iter', 10),
            layers=layers,
        )

    @property
    def castellated_mesh(self):
        return self._castellated_mesh

    @castellated_mesh.setter
    def castellated_mesh(self, value):
        self._castellated_mesh = bool(value)

    @property
    def snap(self):
        return self._snap

    @snap.setter
    def snap(self, value):
        self._snap = bool(value)

    @property
    def add_layers(self):
        return self._add_layers

    @add_layers.setter
    def add_layers(self, value):
        self._add_layers = bool(value)

    @property
    def location_in_mesh(self):
        return self._location_in_mesh

    @location_in_mesh.setter
    def location_in_mesh(self, value):
        self._location_in_mesh = None if value is None else coerce_point3d(value, 'location_in_mesh')

    @property
    def max_local_cells(self):
        return self._max_local_cells

    @max_local_cells.setter
    def max_local_cells(self, value):
        self._max_local_cells = int_in_range(value, 1, input_name='max_local_cells')

    @property
    def max_global_cells(self):
        return self._max_global_cells

    @max_global_cells.setter
    def max_global_cells(self, value):
        self._max_global_cells = int_in_range(value, 1, input_name='max_global_cells')

    @property
    def min_refinement_cells(self):
        return self._min_refinement_cells

    @min_refinement_cells.setter
    def min_refinement_cells(self, value):
        self._min_refinement_cells = int_positive(value, 'min_refinement_cells')

    @property
    def n_cells_between_levels(self):
        return self._n_cells_between_levels

    @n_cells_between_levels.setter
    def n_cells_between_levels(self, value):
        self._n_cells_between_levels = int_in_range(value, 1, 20, 'n_cells_between_levels')

    @property
    def resolve_feature_angle(self):
        return self._resolve_feature_angle

    @resolve_feature_angle.setter
    def resolve_feature_angle(self, value):
        self._resolve_feature_angle = float_in_range(value, 0.0, 180.0, 'resolve_feature_angle')

    @property
    def feature_included_angle(self):
        return self._feature_included_angle

    @feature_included_angle.setter
    def feature_included_angle(self, value):
        self._feature_included_angle = float_in_range(value, 0.0, 180.0, 'feature_included_angle')

    @property
    def explicit_feature_snap(self):
        return self._explicit_feature_snap

    @explicit_feature_snap.setter
    def explicit_feature_snap(self, value):
        self._explicit_feature_snap = bool(value)

    @property
    def n_smooth_patch(self):
        return self._n_smooth_patch

    @n_smooth_patch.setter
    def n_smooth_patch(self, value):
        self._n_smooth_patch = int_positive(value, 'n_smooth_patch')

    @property
    def snap_tolerance(self):
        return self._snap_tolerance

    @snap_tolerance.setter
    def snap_tolerance(self, value):
        self._snap_tolerance = float_strictly_positive(value, 'snap_tolerance')

    @property
    def n_solve_iter(self):
        return self._n_solve_iter

    @n_solve_iter.setter
    def n_solve_iter(self, value):
        self._n_solve_iter = int_positive(value, 'n_solve_iter')

    @property
    def n_relax_iter(self):
        return self._n_relax_iter

    @n_relax_iter.setter
    def n_relax_iter(self, value):
        self._n_relax_iter = int_positive(value, 'n_relax_iter')

    @property
    def n_feature_snap_iter(self):
        return self._n_feature_snap_iter

    @n_feature_snap_iter.setter
    def n_feature_snap_iter(self, value):
        self._n_feature_snap_iter = int_positive(value, 'n_feature_snap_iter')

    @property
    def layers(self):
        return self._layers

    @layers.setter
    def layers(self, value):
        if not isinstance(value, LayerSettings):
            raise TypeError('layers must be LayerSettings. Got {}.'.format(type(value)))
        self._layers = value

    def scale(self, factor, origin=None):
        """Scale location_in_mesh and distance controls by a factor from an origin."""
        if self._location_in_mesh is not None:
            self._location_in_mesh = self._location_in_mesh.scale(factor, origin)

    def duplicate(self):
        return SnappyHexMeshSettings.from_dict(self.to_dict())

    def to_dict(self):
        return {
            'type': 'SnappyHexMeshSettings',
            'castellated_mesh': self._castellated_mesh,
            'snap': self._snap,
            'add_layers': self._add_layers,
            'location_in_mesh': self._location_in_mesh.to_dict() if self._location_in_mesh is not None else None,
            'max_local_cells': self._max_local_cells,
            'max_global_cells': self._max_global_cells,
            'min_refinement_cells': self._min_refinement_cells,
            'n_cells_between_levels': self._n_cells_between_levels,
            'resolve_feature_angle': self._resolve_feature_angle,
            'feature_included_angle': self._feature_included_angle,
            'explicit_feature_snap': self._explicit_feature_snap,
            'n_smooth_patch': self._n_smooth_patch,
            'snap_tolerance': self._snap_tolerance,
            'n_solve_iter': self._n_solve_iter,
            'n_relax_iter': self._n_relax_iter,
            'n_feature_snap_iter': self._n_feature_snap_iter,
            'layers': self._layers.to_dict(),
        }


class CFMeshSettings(object):
    """Optional cfMesh (cartesianMesh) settings."""
    __slots__ = (
        '_max_cell_size', '_min_cell_size', '_boundary_cell_size',
        '_keep_cells_intersecting_boundary', '_layers',
    )

    def __init__(
        self,
        max_cell_size=1.0,
        min_cell_size=None,
        boundary_cell_size=None,
        keep_cells_intersecting_boundary=True,
        layers=None,
    ):
        self.max_cell_size = max_cell_size
        self.min_cell_size = min_cell_size
        self.boundary_cell_size = boundary_cell_size
        self.keep_cells_intersecting_boundary = keep_cells_intersecting_boundary
        self.layers = layers if layers is not None else LayerSettings()

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'CFMeshSettings':
            raise ValueError('Expected CFMeshSettings dict, got type={!r}.'.format(data.get('type')))
        layers = LayerSettings.from_dict(data['layers']) if data.get('layers') else LayerSettings()
        return cls(
            max_cell_size=data.get('max_cell_size', 1.0),
            min_cell_size=data.get('min_cell_size'),
            boundary_cell_size=data.get('boundary_cell_size'),
            keep_cells_intersecting_boundary=data.get('keep_cells_intersecting_boundary', True),
            layers=layers,
        )

    @property
    def max_cell_size(self):
        return self._max_cell_size

    @max_cell_size.setter
    def max_cell_size(self, value):
        self._max_cell_size = float_strictly_positive(value, 'max_cell_size')

    @property
    def min_cell_size(self):
        return self._min_cell_size

    @min_cell_size.setter
    def min_cell_size(self, value):
        self._min_cell_size = None if value is None else float_strictly_positive(value, 'min_cell_size')

    @property
    def boundary_cell_size(self):
        return self._boundary_cell_size

    @boundary_cell_size.setter
    def boundary_cell_size(self, value):
        self._boundary_cell_size = (
            None if value is None else float_strictly_positive(value, 'boundary_cell_size')
        )

    @property
    def keep_cells_intersecting_boundary(self):
        return self._keep_cells_intersecting_boundary

    @keep_cells_intersecting_boundary.setter
    def keep_cells_intersecting_boundary(self, value):
        self._keep_cells_intersecting_boundary = bool(value)

    @property
    def layers(self):
        return self._layers

    @layers.setter
    def layers(self, value):
        if not isinstance(value, LayerSettings):
            raise TypeError('layers must be LayerSettings. Got {}.'.format(type(value)))
        self._layers = value

    def scale(self, factor, origin=None):
        """Scale cfMesh cell sizes by a factor."""
        self._max_cell_size *= factor
        if self._min_cell_size is not None:
            self._min_cell_size *= factor
        if self._boundary_cell_size is not None:
            self._boundary_cell_size *= factor

    def duplicate(self):
        return CFMeshSettings.from_dict(self.to_dict())

    def to_dict(self):
        return {
            'type': 'CFMeshSettings',
            'max_cell_size': self._max_cell_size,
            'min_cell_size': self._min_cell_size,
            'boundary_cell_size': self._boundary_cell_size,
            'keep_cells_intersecting_boundary': self._keep_cells_intersecting_boundary,
            'layers': self._layers.to_dict(),
        }


class MeshQualityThresholds(object):
    """Automated checkMesh quality gating thresholds."""
    __slots__ = ('_max_non_orthogonality', '_max_skewness', '_max_aspect_ratio', '_min_volume')

    def __init__(
        self,
        max_non_orthogonality=65.0,
        max_skewness=4.0,
        max_aspect_ratio=1000.0,
        min_volume=1e-13,
    ):
        self.max_non_orthogonality = max_non_orthogonality
        self.max_skewness = max_skewness
        self.max_aspect_ratio = max_aspect_ratio
        self.min_volume = min_volume

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'MeshQualityThresholds':
            raise ValueError(
                'Expected MeshQualityThresholds dict, got type={!r}.'.format(data.get('type'))
            )
        return cls(
            max_non_orthogonality=data.get('max_non_orthogonality', 65.0),
            max_skewness=data.get('max_skewness', 4.0),
            max_aspect_ratio=data.get('max_aspect_ratio', 1000.0),
            min_volume=data.get('min_volume', 1e-13),
        )

    @property
    def max_non_orthogonality(self):
        return self._max_non_orthogonality

    @max_non_orthogonality.setter
    def max_non_orthogonality(self, value):
        self._max_non_orthogonality = float_in_range(value, 0.0, 90.0, 'max_non_orthogonality')

    @property
    def max_skewness(self):
        return self._max_skewness

    @max_skewness.setter
    def max_skewness(self, value):
        self._max_skewness = float_strictly_positive(value, 'max_skewness')

    @property
    def max_aspect_ratio(self):
        return self._max_aspect_ratio

    @max_aspect_ratio.setter
    def max_aspect_ratio(self, value):
        self._max_aspect_ratio = float_strictly_positive(value, 'max_aspect_ratio')

    @property
    def min_volume(self):
        return self._min_volume

    @min_volume.setter
    def min_volume(self, value):
        self._min_volume = float_positive(value, 'min_volume')

    def duplicate(self):
        return MeshQualityThresholds.from_dict(self.to_dict())

    def to_dict(self):
        return {
            'type': 'MeshQualityThresholds',
            'max_non_orthogonality': self._max_non_orthogonality,
            'max_skewness': self._max_skewness,
            'max_aspect_ratio': self._max_aspect_ratio,
            'min_volume': self._min_volume,
        }


class MeshSettings(object):
    """Unified meshing settings container on a Butterfly Model."""
    __slots__ = (
        '_backend', '_block_mesh', '_snappy_hex_mesh',
        '_cf_mesh', '_quality_thresholds', '_n_processors', '_extrusion',
    )

    def __init__(
        self,
        backend='snappyHexMesh',
        block_mesh=None,
        snappy_hex_mesh=None,
        cf_mesh=None,
        quality_thresholds=None,
        n_processors=1,
        extrusion=None,
    ):
        self.backend = backend
        self.block_mesh = block_mesh
        self.snappy_hex_mesh = snappy_hex_mesh
        self.cf_mesh = cf_mesh
        self.quality_thresholds = (
            quality_thresholds if quality_thresholds is not None else MeshQualityThresholds()
        )
        self.n_processors = n_processors
        if extrusion is not None:
            from .extrusion import ExtrudedLayout
            if not isinstance(extrusion, ExtrudedLayout):
                raise TypeError('Expected an ExtrudedLayout.')
            if backend != 'blockMesh' or block_mesh is not None:
                raise ValueError('An extrusion defines its own blockMesh layout.')
        self._extrusion = extrusion

    @property
    def extrusion(self):
        return self._extrusion

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'MeshSettings':
            raise ValueError('Expected MeshSettings dict, got type={!r}.'.format(data.get('type')))
        bm = BlockMeshSettings.from_dict(data['block_mesh']) if data.get('block_mesh') else None
        shm = (
            SnappyHexMeshSettings.from_dict(data['snappy_hex_mesh'])
            if data.get('snappy_hex_mesh')
            else None
        )
        cfm = CFMeshSettings.from_dict(data['cf_mesh']) if data.get('cf_mesh') else None
        from .extrusion import ExtrudedLayout
        layout = data.get('extrusion')
        qt = (
            MeshQualityThresholds.from_dict(data['quality_thresholds'])
            if data.get('quality_thresholds')
            else MeshQualityThresholds()
        )
        return cls(
            backend=data.get('backend', 'snappyHexMesh'),
            block_mesh=bm,
            snappy_hex_mesh=shm,
            cf_mesh=cfm,
            extrusion=ExtrudedLayout.from_dict(layout) if layout else None,
            quality_thresholds=qt,
            n_processors=data.get('n_processors', 1),
        )

    @property
    def backend(self):
        return self._backend

    @backend.setter
    def backend(self, value):
        if getattr(self, '_extrusion', None) and value != 'blockMesh':
            raise ValueError('An extrusion requires blockMesh.')
        if value not in MESH_BACKENDS:
            raise ValueError('Invalid backend {!r}. Choose from: {}'.format(value, ', '.join(MESH_BACKENDS)))
        self._backend = value

    @property
    def block_mesh(self):
        return self._block_mesh

    @block_mesh.setter
    def block_mesh(self, value):
        if value is not None and getattr(self, '_extrusion', None):
            raise ValueError('An extrusion defines its own blockMesh layout.')
        if value is not None and not isinstance(value, BlockMeshSettings):
            raise TypeError('block_mesh must be BlockMeshSettings or None.')
        self._block_mesh = value

    @property
    def snappy_hex_mesh(self):
        return self._snappy_hex_mesh

    @snappy_hex_mesh.setter
    def snappy_hex_mesh(self, value):
        if value is not None and not isinstance(value, SnappyHexMeshSettings):
            raise TypeError('snappy_hex_mesh must be SnappyHexMeshSettings or None.')
        self._snappy_hex_mesh = value

    @property
    def cf_mesh(self):
        return self._cf_mesh

    @cf_mesh.setter
    def cf_mesh(self, value):
        if value is not None and not isinstance(value, CFMeshSettings):
            raise TypeError('cf_mesh must be CFMeshSettings or None.')
        self._cf_mesh = value

    @property
    def quality_thresholds(self):
        return self._quality_thresholds

    @quality_thresholds.setter
    def quality_thresholds(self, value):
        if not isinstance(value, MeshQualityThresholds):
            raise TypeError('quality_thresholds must be MeshQualityThresholds.')
        self._quality_thresholds = value

    @property
    def n_processors(self):
        return self._n_processors

    @n_processors.setter
    def n_processors(self, value):
        self._n_processors = int_in_range(value, 1, 4096, 'n_processors')

    def scale(self, factor, origin=None):
        """Scale active mesh backend settings by a factor from an origin."""
        if self._extrusion is not None:
            self._extrusion = self._extrusion.scaled(factor, origin)
        if self._block_mesh is not None:
            self._block_mesh.scale(factor, origin)
        if self._snappy_hex_mesh is not None:
            self._snappy_hex_mesh.scale(factor, origin)
        if self._cf_mesh is not None:
            self._cf_mesh.scale(factor, origin)

    def duplicate(self):
        return MeshSettings.from_dict(self.to_dict())

    def to_dict(self):
        data = {
            'type': 'MeshSettings',
            'backend': self._backend,
            'block_mesh': self._block_mesh.to_dict() if self._block_mesh is not None else None,
            'snappy_hex_mesh': self._snappy_hex_mesh.to_dict() if self._snappy_hex_mesh is not None else None,
            'cf_mesh': self._cf_mesh.to_dict() if self._cf_mesh is not None else None,
            'quality_thresholds': self._quality_thresholds.to_dict(),
            'n_processors': self._n_processors,
        }
        if self._extrusion is not None:
            data['extrusion'] = self._extrusion.to_dict()
        return data


def _outer_segment(length, size, growth, reverse):
    """Fit a geometric series to the available length with a bounded growth rate."""
    # ceil ensures that matching the centre cell never requires faster growth.
    units = length / size
    count = max(1, int(math.ceil(math.log1p(units * (growth - 1)) / math.log(growth))))
    ratio = 1.0
    if 1 < count < units:
        low, high = 1.0, growth
        for _ in range(40):
            mid = (low + high) * 0.5
            if math.expm1(count * math.log(mid)) < units * (mid - 1):
                low = mid
            else:
                high = mid
        ratio = low ** (count - 1)
    return (length, count, 1.0 / ratio if reverse else ratio)


def _graded_axis(lo, hi, start, end, size, growth):
    # Absorb short tails instead of creating a sliver at the domain boundary.
    if start - lo < 1.5 * size:
        start = lo
    if hi - end < 1.5 * size:
        end = hi
    if growth == 1.0 or (start == lo and end == hi):
        return int(math.ceil((hi - lo) / size)), 1.0
    width = end - start
    count = int(math.ceil(width / size))
    segments = [(width, count, 1.0)]
    if start > lo:
        segments.insert(0, _outer_segment(start - lo, width / count, growth, True))
    if end < hi:
        segments.append(_outer_segment(hi - end, width / count, growth, False))
    return sum(row[1] for row in segments), tuple(segments)


def auto_mesh_settings(domain, focus=None, cell_size=None, resolution=None,
                       growth=1.15, padding=2, refine_level=0, location_in_mesh=None):
    """Return (snappy MeshSettings, optional RefinementRegion) in model units.

    A Room gets a two-cell outer block on all sides. A BlockMeshSettings domain
    keeps its original bounds. The optional focus is a BoundingBox3D padded in
    target cell widths. The caller attaches the refinement to Model separately.
    """
    from .refinement import RefinementRegion
    from .room import Room

    indoor = isinstance(domain, Room)
    if indoor:
        bounds = domain.bounding_box
    elif isinstance(domain, BlockMeshSettings):
        bounds = BoundingBox3D(domain.min_point, domain.max_point)
    else:
        raise TypeError('Expected a Room or a rectangular BlockMeshSettings domain.')
    if bounds is None or bounds.volume <= 0:
        raise ValueError('The domain must enclose a non-zero volume.')
    if focus is not None and not isinstance(focus, BoundingBox3D):
        raise TypeError('focus must be a BoundingBox3D.')
    growth = float_in_range(growth, 1.0, 2.0, 'growth')
    padding = float_positive(padding, 'padding')
    refine_level = float_positive(refine_level, 'refine_level')
    if refine_level:
        refine_level = _cell_count(refine_level, 'refine_level')
        if focus is None:
            raise ValueError('Specify a focus for local refinement.')
    if cell_size is not None:
        size = float_strictly_positive(cell_size, 'cell_size')
    elif not indoor and focus is None and resolution is None:
        size = domain.cell_size
    else:
        span = min(bounds.dx, bounds.dy, bounds.dz)
        if not indoor and focus is not None and focus.dz > 0:
            span = focus.dz
        divisions = (12 if indoor else 6) if resolution is None else _cell_count(resolution, 'resolution')
        size = span / divisions

    lo, hi = bounds.min_point, bounds.max_point
    if indoor:
        lo = Point3D(*(v - 2 * size for v in lo))
        hi = Point3D(*(v + 2 * size for v in hi))
    block = BlockMeshSettings(lo, hi, size)
    region = None
    if focus is not None:
        if any(b < x or a > y for a, b, x, y in
               zip(focus.min_point, focus.max_point, lo, hi)):
            raise ValueError('The focus lies outside the background block.')
        start = Point3D(*(max(a, x - padding * size) for a, x in zip(lo, focus.min_point)))
        end = Point3D(*(min(b, x + padding * size) for b, x in zip(hi, focus.max_point)))
        if any(b <= a for a, b in zip(start, end)):
            raise ValueError('Focus has zero thickness. Increase padding.')
        axes = [_graded_axis(a, b, x, y, size, growth)
                for a, b, x, y in zip(lo, hi, start, end)]
        block.n_cells = [row[0] for row in axes]
        block.grading = [row[1] for row in axes]
        if refine_level:
            region = RefinementRegion.from_box('auto_focus', start, end, refine_level)

    if location_in_mesh is None:
        if indoor:
            location_in_mesh = domain.location_in_mesh
        else:
            # Aim above the building envelope. For unusual obstructions supply
            # an explicit point, e.g. the one from WindTunnelBuilder.
            top = focus.max_point.z if focus is not None else lo.z + 0.7 * bounds.dz
            if top >= hi.z:
                raise ValueError('Focus reaches the domain top. Specify location_in_mesh.')
            location_in_mesh = Point3D(bounds.center.x, bounds.center.y, (top + hi.z) / 2.0)
    if location_in_mesh is None:
        raise ValueError('Specify location_in_mesh inside the fluid.')
    loc = coerce_point3d(location_in_mesh)
    if not all(a < v < b for a, v, b in zip(lo, loc, hi)):
        raise ValueError('location_in_mesh must lie strictly inside the background block.')
    if indoor:
        if not all(a < v < b for a, v, b in zip(bounds.min_point, loc, bounds.max_point)):
            raise ValueError('location_in_mesh must lie inside the room, outside the padding.')
        if domain.polyface is not None and domain.polyface.is_solid and not domain.polyface.is_point_inside(loc):
            raise ValueError('location_in_mesh must lie inside the room.')
    snappy = SnappyHexMeshSettings(location_in_mesh=loc)
    return MeshSettings(block_mesh=block, snappy_hex_mesh=snappy), region


class MeshQualityReport(object):
    """Structured report parsed from OpenFOAM ``checkMesh`` output."""
    __slots__ = (
        '_passed', '_n_cells', '_n_faces', '_n_points',
        '_max_non_orthogonality', '_avg_non_orthogonality',
        '_max_skewness', '_max_aspect_ratio', '_min_volume',
        '_n_failed_checks', '_cell_types', '_warnings', '_remediation_hints',
    )

    def __init__(
        self,
        passed,
        n_cells,
        n_faces,
        n_points,
        max_non_orthogonality=0.0,
        avg_non_orthogonality=0.0,
        max_skewness=0.0,
        max_aspect_ratio=1.0,
        min_volume=0.0,
        n_failed_checks=0,
        cell_types=None,
        warnings=None,
        remediation_hints=None,
    ):
        self._passed = bool(passed)
        self._n_cells = int_positive(n_cells, 'n_cells')
        self._n_faces = int_positive(n_faces, 'n_faces')
        self._n_points = int_positive(n_points, 'n_points')
        self._max_non_orthogonality = 0.0 if max_non_orthogonality is None else float(max_non_orthogonality)
        self._avg_non_orthogonality = 0.0 if avg_non_orthogonality is None else float(avg_non_orthogonality)
        self._max_skewness = 0.0 if max_skewness is None else float(max_skewness)
        self._max_aspect_ratio = 1.0 if max_aspect_ratio is None else float(max_aspect_ratio)
        self._min_volume = 0.0 if min_volume is None else float(min_volume)
        self._n_failed_checks = int_positive(n_failed_checks, 'n_failed_checks')
        self._cell_types = dict(cell_types) if cell_types is not None else {}
        self._warnings = list(warnings) if warnings is not None else []
        self._remediation_hints = list(remediation_hints) if remediation_hints is not None else []

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'MeshQualityReport':
            raise ValueError(
                'Expected MeshQualityReport dict, got type={!r}.'.format(data.get('type'))
            )
        return cls(
            passed=data['passed'],
            n_cells=data['n_cells'],
            n_faces=data['n_faces'],
            n_points=data['n_points'],
            max_non_orthogonality=data.get('max_non_orthogonality', 0.0),
            avg_non_orthogonality=data.get('avg_non_orthogonality', 0.0),
            max_skewness=data.get('max_skewness', 0.0),
            max_aspect_ratio=data.get('max_aspect_ratio', 1.0),
            min_volume=data.get('min_volume', 0.0),
            n_failed_checks=data.get('n_failed_checks', 0),
            cell_types=data.get('cell_types'),
            warnings=data.get('warnings'),
            remediation_hints=data.get('remediation_hints'),
        )

    @property
    def passed(self):
        return self._passed

    @property
    def n_cells(self):
        return self._n_cells

    @property
    def n_faces(self):
        return self._n_faces

    @property
    def n_points(self):
        return self._n_points

    @property
    def max_non_orthogonality(self):
        return self._max_non_orthogonality

    @property
    def avg_non_orthogonality(self):
        return self._avg_non_orthogonality

    @property
    def max_skewness(self):
        return self._max_skewness

    @property
    def max_aspect_ratio(self):
        return self._max_aspect_ratio

    @property
    def min_volume(self):
        return self._min_volume

    @property
    def n_failed_checks(self):
        return self._n_failed_checks

    @property
    def cell_types(self):
        return dict(self._cell_types)

    @property
    def warnings(self):
        return list(self._warnings)

    @property
    def remediation_hints(self):
        return list(self._remediation_hints)

    def evaluate_thresholds(self, thresholds=None):
        """Evaluate metrics against MeshQualityThresholds and return list of violations."""
        th = thresholds if thresholds is not None else MeshQualityThresholds()
        issues = []
        if self._n_failed_checks > 0:
            issues.append('checkMesh reported {} failed checks.'.format(self._n_failed_checks))
        if self._max_non_orthogonality > th.max_non_orthogonality:
            issues.append(
                'max_non_orthogonality ({:.1f} deg) exceeds threshold ({:.1f} deg).'.format(
                    self._max_non_orthogonality, th.max_non_orthogonality
                )
            )
        if self._max_skewness > th.max_skewness:
            issues.append(
                'max_skewness ({:.2f}) exceeds threshold ({:.2f}).'.format(
                    self._max_skewness, th.max_skewness
                )
            )
        if self._max_aspect_ratio > th.max_aspect_ratio:
            issues.append(
                'max_aspect_ratio ({:.1f}) exceeds threshold ({:.1f}).'.format(
                    self._max_aspect_ratio, th.max_aspect_ratio
                )
            )
        if self._min_volume < th.min_volume:
            issues.append(
                'min_volume ({:.3e}) below threshold ({:.3e}).'.format(
                    self._min_volume, th.min_volume
                )
            )
        return issues

    def to_dict(self):
        return {
            'type': 'MeshQualityReport',
            'passed': self._passed,
            'n_cells': self._n_cells,
            'n_faces': self._n_faces,
            'n_points': self._n_points,
            'max_non_orthogonality': self._max_non_orthogonality,
            'avg_non_orthogonality': self._avg_non_orthogonality,
            'max_skewness': self._max_skewness,
            'max_aspect_ratio': self._max_aspect_ratio,
            'min_volume': self._min_volume,
            'n_failed_checks': self._n_failed_checks,
            'cell_types': dict(self._cell_types),
            'warnings': list(self._warnings),
            'remediation_hints': list(self._remediation_hints),
        }

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'MeshQualityReport(passed={}, cells={}, maxNonOrtho={:.1f})'.format(
            self._passed, self._n_cells, self._max_non_orthogonality
        )


def wind_direction_to_flow_vector(wind_direction_deg):
    """Convert meteorological wind-from angle (0=N, 90=E, 180=S, 270=W) to unit flow Vector3D."""
    rad = math.radians(float(wind_direction_deg))
    # Meteorological wind comes FROM angle theta (clockwise from +Y North):
    # Blowing vector points opposite: (-sin(theta), -cos(theta), 0)
    return Vector3D(-math.sin(rad), -math.cos(rad), 0.0).normalize()


class WindTunnelBuilder(object):
    """Automated COST 732 / AIJ / Franke outdoor wind-tunnel domain builder.

    Sizes an external aerodynamic domain around target building surfaces using
    best-practice clearances:
        - Upwind fetch: ``5 * H_max`` (default)
        - Downwind wake: ``15 * H_max`` (default)
        - Lateral clearance: ``5 * H_max`` each side (auto-expanded if blockage ratio > 3%)
        - Top clearance: ``5 * H_max`` above tallest roof (6 * H_max total height)

    Also supports building a cylindrical/polygonal multi-sector wind-rose domain
    so a single mesh can be reused across 8, 12, or 16 wind directions.
    """

    def __init__(
        self,
        surfaces,
        wind_speed=5.0,
        wind_direction_deg=270.0,
        reference_height=10.0,
        roughness_z0=0.1,
        upwind_factor=5.0,
        downwind_factor=15.0,
        side_factor=5.0,
        top_factor=5.0,
        max_blockage_ratio=0.03,
        cell_size=None,
    ):
        if not surfaces:
            raise ValueError('WindTunnelBuilder requires at least one BoundarySurface.')
        self.surfaces = tuple(surfaces)
        self.wind_speed = float_strictly_positive(wind_speed, 'wind_speed')
        self.wind_direction_deg = float(wind_direction_deg) % 360.0
        self.reference_height = float_strictly_positive(reference_height, 'reference_height')
        self.roughness_z0 = float_strictly_positive(roughness_z0, 'roughness_z0')
        self.upwind_factor = float_strictly_positive(upwind_factor, 'upwind_factor')
        self.downwind_factor = float_strictly_positive(downwind_factor, 'downwind_factor')
        self.side_factor = float_strictly_positive(side_factor, 'side_factor')
        self.top_factor = float_strictly_positive(top_factor, 'top_factor')
        self.max_blockage_ratio = float_in_range(max_blockage_ratio, 0.001, 0.5, 'max_blockage_ratio')
        self._cell_size = cell_size

        pts = []
        for s in self.surfaces:
            pts.append(s.min)
            pts.append(s.max)
        self._target_bbox = BoundingBox3D.from_points(pts)
        self._ground_z = self._target_bbox.min_point.z
        self._h_max = max(self._target_bbox.dz, 1.0)
        self._flow_dir = wind_direction_to_flow_vector(self.wind_direction_deg)

    @property
    def target_bbox(self):
        return self._target_bbox

    @property
    def h_max(self):
        return self._h_max

    @property
    def ground_z(self):
        return self._ground_z

    @property
    def flow_direction(self):
        return self._flow_dir

    def compute_rectangular_bounds(self):
        """Compute COST 732 / AIJ wind-aligned domain bounding box and blockage ratio.

        Note: For simplicity and axis-aligned ``blockMesh`` compatibility, when
        wind is aligned with X/Y axes (e.g. 270 deg = +X flow), upwind/downwind
        apply directly along the flow axis. For oblique angles, clearances expand
        along projected wind/cross-wind axes so all 5H/15H requirements are met.

        Returns:
            Tuple ``(BoundingBox3D, blockage_ratio)``.
        """
        h = self._h_max
        ux, uy = self._flow_dir.x, self._flow_dir.y
        # Cross-wind lateral unit vector in XY
        lx, ly = -uy, ux

        # Project target bbox corners onto flow and lateral axes
        bb = self._target_bbox
        corners_xy = [
            (bb.min_point.x, bb.min_point.y),
            (bb.max_point.x, bb.min_point.y),
            (bb.max_point.x, bb.max_point.y),
            (bb.min_point.x, bb.max_point.y),
        ]
        proj_lat = [cx * lx + cy * ly for cx, cy in corners_xy]
        projected_width = max(proj_lat) - min(proj_lat)
        projected_area = projected_width * h

        side_pad = self.side_factor * h
        top_height = (1.0 + self.top_factor) * h
        domain_width = projected_width + 2.0 * side_pad
        blockage = projected_area / (domain_width * top_height)

        # Auto-expand lateral clearance if blockage ratio exceeds limit
        if blockage > self.max_blockage_ratio:
            required_width = projected_area / (self.max_blockage_ratio * top_height)
            side_pad = max(side_pad, 0.5 * (required_width - projected_width))
            domain_width = projected_width + 2.0 * side_pad
            blockage = projected_area / (domain_width * top_height)

        # Axis-aligned bounding clearances preserving >= 5H upwind, >= 15H downwind, >= side_pad lateral
        up_pad = self.upwind_factor * h
        down_pad = self.downwind_factor * h

        pad_xmin = max(side_pad, up_pad if ux > 0 else (down_pad if ux < 0 else side_pad))
        pad_xmax = max(side_pad, down_pad if ux > 0 else (up_pad if ux < 0 else side_pad))
        pad_ymin = max(side_pad, up_pad if uy > 0 else (down_pad if uy < 0 else side_pad))
        pad_ymax = max(side_pad, down_pad if uy > 0 else (up_pad if uy < 0 else side_pad))

        # For pure axis-aligned winds, keep exact side_pad on perpendicular axis
        if abs(uy) < 1e-9:
            pad_ymin = side_pad
            pad_ymax = side_pad
        if abs(ux) < 1e-9:
            pad_xmin = side_pad
            pad_xmax = side_pad

        dom_min = Point3D(
            bb.min_point.x - pad_xmin,
            bb.min_point.y - pad_ymin,
            self._ground_z,
        )
        dom_max = Point3D(
            bb.max_point.x + pad_xmax,
            bb.max_point.y + pad_ymax,
            self._ground_z + top_height,
        )
        return BoundingBox3D(dom_min, dom_max), blockage

    def build_rectangular_domain(self):
        """Build rectangular wind-tunnel outer surfaces, BlockMeshSettings, and location_in_mesh.

        Returns:
            Dict with keys: ``bounding_box``, ``blockage_ratio``, ``block_mesh``,
            ``location_in_mesh``, ``surfaces`` (list of 6 outer BoundarySurfaces).
        """
        dom_bb, blockage = self.compute_rectangular_bounds()
        p0, p1 = dom_bb.min_point, dom_bb.max_point
        x0, y0, z0 = p0.x, p0.y, p0.z
        x1, y1, z1 = p1.x, p1.y, p1.z

        # Construct 6 axis-aligned box faces
        faces = {
            'xmin': Face3D([Point3D(x0, y0, z0), Point3D(x0, y0, z1), Point3D(x0, y1, z1), Point3D(x0, y1, z0)]),
            'xmax': Face3D([Point3D(x1, y0, z0), Point3D(x1, y1, z0), Point3D(x1, y1, z1), Point3D(x1, y0, z1)]),
            'ymin': Face3D([Point3D(x0, y0, z0), Point3D(x1, y0, z0), Point3D(x1, y0, z1), Point3D(x0, y0, z1)]),
            'ymax': Face3D([Point3D(x0, y1, z0), Point3D(x0, y1, z1), Point3D(x1, y1, z1), Point3D(x1, y1, z0)]),
            'ground': Face3D([Point3D(x0, y0, z0), Point3D(x1, y0, z0), Point3D(x1, y1, z0), Point3D(x0, y1, z0)]),
            'top': Face3D([Point3D(x0, y0, z1), Point3D(x0, y1, z1), Point3D(x1, y1, z1), Point3D(x1, y0, z1)]),
        }

        inlet_bc = ABLInletBC(
            reference_velocity=self.wind_speed,
            reference_height=self.reference_height,
            roughness_z0=self.roughness_z0,
            ground_z=self._ground_z,
            flow_direction=self._flow_dir,
        )
        outlet_bc = PressureOutletBC(gauge_pressure=0.0, backflow_prevention=True)
        sym_bc = SymmetryBC(planar=True)
        ground_bc = WallBC(no_slip=True, roughness_z0=self.roughness_z0)

        ux, uy = self._flow_dir.x, self._flow_dir.y
        # Classify side faces as inlet / outlet / symmetry based on flow direction
        side_defs = [
            ('xmin', (-1.0, 0.0)),
            ('xmax', (1.0, 0.0)),
            ('ymin', (0.0, -1.0)),
            ('ymax', (0.0, 1.0)),
        ]
        wt_surfaces = []
        for side_name, (nx, ny) in side_defs:
            dot = nx * ux + ny * uy
            if dot < -1e-6:
                bc = inlet_bc.duplicate()
                stype = 'Inlet'
                ident = 'inlet_{}'.format(side_name)
            elif dot > 1e-6:
                bc = outlet_bc.duplicate()
                stype = 'Outlet'
                ident = 'outlet_{}'.format(side_name)
            else:
                bc = sym_bc.duplicate()
                stype = 'Symmetry'
                ident = 'side_{}'.format(side_name)
            wt_surfaces.append(
                BoundarySurface(ident, faces[side_name], boundary_condition=bc, surface_type=stype)
            )

        wt_surfaces.append(
            BoundarySurface('ground', faces['ground'], boundary_condition=ground_bc, surface_type='Ground')
        )
        wt_surfaces.append(
            BoundarySurface('top', faces['top'], boundary_condition=sym_bc.duplicate(), surface_type='Symmetry')
        )

        cell_size = self._cell_size if self._cell_size is not None else max(self._h_max / 2.0, 1.0)
        block_mesh = BlockMeshSettings(p0, p1, cell_size=cell_size)

        # Safe interior fluid point high above target buildings
        loc_in_mesh = Point3D(
            self._target_bbox.center.x,
            self._target_bbox.center.y,
            self._ground_z + 0.5 * (self._h_max + (p1.z - self._ground_z)),
        )

        return {
            'bounding_box': dom_bb,
            'blockage_ratio': blockage,
            'block_mesh': block_mesh,
            'location_in_mesh': loc_in_mesh,
            'surfaces': wt_surfaces,
        }

    def build_cylindrical_domain(self, n_sectors=12):
        """Build a polygonal cylindrical wind-rose domain with ``n_sectors`` perimeter patches.

        Enables single-mesh multi-direction pedestrian wind comfort studies where
        upwind sectors receive ``ABLInletBC`` and downwind sectors receive ``PressureOutletBC``.

        Returns:
            Dict with keys: ``radius``, ``height``, ``center``, ``bounding_box``,
            ``block_mesh``, ``location_in_mesh``, ``surfaces`` (sector patches + ground + top).
        """
        n_sec = int_in_range(n_sectors, 4, 72, 'n_sectors')
        bb = self._target_bbox
        cx, cy = bb.center.x, bb.center.y
        study_radius = 0.5 * math.hypot(bb.dx, bb.dy)
        radius = study_radius + self.downwind_factor * self._h_max
        height = (1.0 + self.top_factor) * self._h_max
        z0 = self._ground_z
        z1 = z0 + height

        ring_bottom = []
        ring_top = []
        for i in range(n_sec):
            theta = 2.0 * math.pi * i / n_sec
            px = cx + radius * math.cos(theta)
            py = cy + radius * math.sin(theta)
            ring_bottom.append(Point3D(px, py, z0))
            ring_top.append(Point3D(px, py, z1))

        inlet_bc = ABLInletBC(
            reference_velocity=self.wind_speed,
            reference_height=self.reference_height,
            roughness_z0=self.roughness_z0,
            ground_z=z0,
            flow_direction=self._flow_dir,
        )
        outlet_bc = PressureOutletBC(gauge_pressure=0.0, backflow_prevention=True)

        wt_surfaces = []
        for i in range(n_sec):
            j = (i + 1) % n_sec
            mid_angle = math.pi * (2 * i + 1) / n_sec
            nx, ny = math.cos(mid_angle), math.sin(mid_angle)
            dot = nx * self._flow_dir.x + ny * self._flow_dir.y
            deg_label = int(round(math.degrees(mid_angle))) % 360
            ident = 'sector_{:03d}'.format(deg_label)
            face = Face3D([ring_bottom[i], ring_bottom[j], ring_top[j], ring_top[i]])
            if dot < -1e-6:
                bc = inlet_bc.duplicate()
                stype = 'Inlet'
            else:
                bc = outlet_bc.duplicate()
                stype = 'Outlet'
            wt_surfaces.append(
                BoundarySurface(ident, face, boundary_condition=bc, surface_type=stype)
            )

        ground_face = Face3D(ring_bottom)
        top_face = Face3D(list(reversed(ring_top)))
        wt_surfaces.append(
            BoundarySurface(
                'ground',
                ground_face,
                boundary_condition=WallBC(no_slip=True, roughness_z0=self.roughness_z0),
                surface_type='Ground',
            )
        )
        wt_surfaces.append(
            BoundarySurface(
                'top',
                top_face,
                boundary_condition=SymmetryBC(planar=True),
                surface_type='Symmetry',
            )
        )

        dom_bb = BoundingBox3D(
            Point3D(cx - radius, cy - radius, z0),
            Point3D(cx + radius, cy + radius, z1),
        )
        cell_size = self._cell_size if self._cell_size is not None else max(self._h_max / 2.0, 1.0)
        block_mesh = BlockMeshSettings(dom_bb.min_point, dom_bb.max_point, cell_size=cell_size)
        loc_in_mesh = Point3D(cx, cy, z0 + 0.5 * (self._h_max + height))

        return {
            'radius': radius,
            'height': height,
            'center': Point3D(cx, cy, z0),
            'bounding_box': dom_bb,
            'block_mesh': block_mesh,
            'location_in_mesh': loc_in_mesh,
            'surfaces': wt_surfaces,
        }
