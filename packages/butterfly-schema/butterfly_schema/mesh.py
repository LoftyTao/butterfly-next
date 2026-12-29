"""Meshing settings, refinement regions, and checkMesh quality report schemas."""
import math
from enum import Enum
from typing import Annotated, Dict, List, Literal, Tuple, Union
from pydantic import Field, model_validator

from ._base import IDdBaseModel, NoExtraBaseModel
from .geometry import BoundingBox3D, Mesh3D, Point3D


GradingValue = Annotated[float, Field(gt=0, allow_inf_nan=False)]
GradingSegment = Annotated[List[GradingValue], Field(min_length=3, max_length=3)]
AxisGrading = Union[GradingValue, Annotated[List[GradingSegment], Field(min_length=1)]]


class MesherBackend(str, Enum):
    """Supported OpenFOAM meshing backends."""

    block_mesh = 'blockMesh'
    snappy_hex_mesh = 'snappyHexMesh'
    cf_mesh = 'cfMesh'


class RefinementMode(str, Enum):
    """Volumetric refinement mode in snappyHexMesh / cfMesh."""

    inside = 'inside'
    outside = 'outside'
    distance = 'distance'


class BlockMeshSettings(NoExtraBaseModel):
    """Background Cartesian blockMesh settings."""

    type: Literal['BlockMeshSettings'] = 'BlockMeshSettings'

    min_point: Point3D = Field(
        ...,
        description='Minimum corner point of the background blockMesh domain.'
    )

    max_point: Point3D = Field(
        ...,
        description='Maximum corner point of the background blockMesh domain.'
    )

    cell_size: float = Field(
        default=1.0,
        gt=0.0,
        allow_inf_nan=False,
        description='Target background cell edge length [m].'
    )

    n_cells: Union[Annotated[List[Annotated[int, Field(ge=1)]], Field(min_length=3, max_length=3)], None] = Field(
        default=None,
        description='Optional explicit [nx, ny, nz] cell counts.'
    )

    grading: List[AxisGrading] = Field(
        default_factory=lambda: [1.0, 1.0, 1.0],
        min_length=3, max_length=3,
        description='XYZ end/start ratios or lists of [length weight, cell weight, ratio].'
    )

    @model_validator(mode='after')
    def check_bounds(self) -> 'BlockMeshSettings':
        for i, axis in enumerate(('x', 'y', 'z')):
            lo = getattr(self.min_point, axis)
            hi = getattr(self.max_point, axis)
            if not (math.isfinite(lo) and math.isfinite(hi) and lo < hi):
                raise ValueError(
                    f'BlockMeshSettings min_point.{axis} ({lo}) must be < '
                    f'max_point.{axis} ({hi}).'
                )
            segments = self.grading[i]
            if isinstance(segments, list):
                # OpenFOAM lineDivide adjusts the first largest section for rounding.
                n = self.n_cells[i] if self.n_cells else math.ceil((hi - lo) / self.cell_size)
                weights = [row[1] for row in segments]
                total = sum(weights)
                counts = [int(w / total * n + 0.5) for w in weights]
                counts[weights.index(max(weights))] += n - sum(counts)
                if min(counts) < 1:
                    raise ValueError(f'Zero-cell grading segment on axis {axis}.')
        return self


class LayerSettings(NoExtraBaseModel):
    """Boundary layer inflation settings for snappyHexMesh / cfMesh."""

    type: Literal['LayerSettings'] = 'LayerSettings'

    enabled: bool = Field(
        default=False,
        description='Whether to generate prismatic boundary layers.'
    )

    n_surface_layers: int = Field(
        default=3,
        ge=0,
        le=50,
        description='Default number of boundary layers on wall patches.'
    )

    expansion_ratio: float = Field(
        default=1.2,
        ge=1.0,
        le=5.0,
        description='Layer-to-layer thickness growth ratio.'
    )

    final_layer_thickness: float = Field(
        default=0.5,
        gt=0.0,
        description='Final layer thickness (relative when relative_sizes=True).'
    )

    first_layer_thickness: Union[float, None] = Field(
        default=None,
        gt=0.0,
        description='Optional absolute first-layer cell height [m].'
    )

    min_thickness: float = Field(
        default=0.1,
        gt=0.0,
        description='Minimum allowed layer thickness before collapse.'
    )

    relative_sizes: bool = Field(
        default=True,
        description='Interpret layer thicknesses relative to undistorted cell size.'
    )

    feature_angle: float = Field(
        default=60.0,
        ge=0.0,
        le=180.0,
        description='Angle above which layers are not extruded [deg].'
    )

    n_layer_iter: int = Field(
        default=50,
        ge=0,
        description='Maximum number of layer addition iterations.'
    )


class SnappyHexMeshSettings(NoExtraBaseModel):
    """Settings for OpenFOAM snappyHexMesh (castellated, snap, layers)."""

    type: Literal['SnappyHexMeshSettings'] = 'SnappyHexMeshSettings'

    castellated_mesh: bool = Field(default=True, description='Run castellatedMesh stage.')
    snap: bool = Field(default=True, description='Run snap stage.')
    add_layers: bool = Field(default=False, description='Run addLayers stage.')

    location_in_mesh: Union[Point3D, None] = Field(
        default=None,
        description='Point strictly inside the fluid region to keep.'
    )

    max_local_cells: int = Field(default=1000000, ge=1)
    max_global_cells: int = Field(default=8000000, ge=1)
    min_refinement_cells: int = Field(default=10, ge=0)
    n_cells_between_levels: int = Field(default=3, ge=1, le=20)
    resolve_feature_angle: float = Field(default=30.0, ge=0.0, le=180.0)
    feature_included_angle: float = Field(default=150.0, ge=0.0, le=180.0)
    explicit_feature_snap: bool = Field(default=True)

    n_smooth_patch: int = Field(default=3, ge=0)
    snap_tolerance: float = Field(default=2.0, gt=0.0)
    n_solve_iter: int = Field(default=30, ge=0)
    n_relax_iter: int = Field(default=5, ge=0)
    n_feature_snap_iter: int = Field(default=10, ge=0)

    layers: LayerSettings = Field(
        default_factory=LayerSettings,
        description='Boundary layer inflation settings.'
    )


class CFMeshSettings(NoExtraBaseModel):
    """Settings for optional cfMesh (cartesianMesh) backend."""

    type: Literal['CFMeshSettings'] = 'CFMeshSettings'

    max_cell_size: float = Field(
        default=1.0,
        gt=0.0,
        description='Maximum cell size in the domain [m].'
    )

    min_cell_size: Union[float, None] = Field(
        default=None,
        gt=0.0,
        description='Optional minimum cell size [m].'
    )

    boundary_cell_size: Union[float, None] = Field(
        default=None,
        gt=0.0,
        description='Optional cell size on boundary surfaces [m].'
    )

    keep_cells_intersecting_boundary: bool = Field(
        default=True,
        description='Set keepCellsIntersectingBoundary in meshDict.'
    )

    layers: LayerSettings = Field(
        default_factory=LayerSettings,
        description='Boundary layer inflation settings.'
    )


class RefinementRegion(IDdBaseModel):
    """Volumetric or distance-based mesh refinement region."""

    type: Literal['RefinementRegion'] = 'RefinementRegion'

    bounding_box: Union[BoundingBox3D, None] = Field(
        default=None,
        description='Optional axis-aligned BoundingBox3D for box refinement.'
    )

    geometry: Union[Mesh3D, None] = Field(
        default=None,
        description='Optional closed Mesh3D for arbitrary volume refinement.'
    )

    mode: RefinementMode = Field(
        default=RefinementMode.inside,
        description='Refinement mode (inside, outside, or distance).'
    )

    levels: List[Tuple[float, int]] = Field(
        default_factory=lambda: [(1.0, 2)],
        min_length=1,
        description='List of [distance, level] pairs.'
    )

    @model_validator(mode='after')
    def check_geometry_and_levels(self) -> 'RefinementRegion':
        if self.bounding_box is None and self.geometry is None:
            raise ValueError(
                'RefinementRegion requires either bounding_box or geometry.'
            )
        for dist, lvl in self.levels:
            if dist < 0:
                raise ValueError(f'Refinement distance must be >= 0, got {dist}.')
            if lvl < 0:
                raise ValueError(f'Refinement level must be >= 0, got {lvl}.')
        return self


class MeshQualityThresholds(NoExtraBaseModel):
    """Acceptable checkMesh quality gate thresholds."""

    type: Literal['MeshQualityThresholds'] = 'MeshQualityThresholds'

    max_non_orthogonality: float = Field(
        default=65.0,
        ge=0.0,
        le=90.0,
        description='Maximum acceptable mesh non-orthogonality [deg].'
    )

    max_skewness: float = Field(
        default=4.0,
        gt=0.0,
        description='Maximum acceptable face skewness.'
    )

    max_aspect_ratio: float = Field(
        default=1000.0,
        ge=1.0,
        description='Maximum acceptable cell aspect ratio.'
    )

    min_volume: float = Field(
        default=1e-13,
        ge=0.0,
        description='Minimum required cell volume [m3].'
    )


class MeshQualityReport(NoExtraBaseModel):
    """Structured result parsed from OpenFOAM checkMesh output."""

    type: Literal['MeshQualityReport'] = 'MeshQualityReport'

    passed: bool = Field(
        ...,
        description='True if mesh passed all OpenFOAM topology and threshold checks.'
    )

    n_cells: int = Field(default=0, ge=0, description='Total number of mesh cells.')
    n_faces: int = Field(default=0, ge=0, description='Total number of mesh faces.')
    n_points: int = Field(default=0, ge=0, description='Total number of mesh points.')

    max_non_orthogonality: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Maximum non-orthogonality [deg].'
    )

    avg_non_orthogonality: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Average non-orthogonality [deg].'
    )

    max_skewness: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Maximum mesh skewness.'
    )

    max_aspect_ratio: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Maximum cell aspect ratio.'
    )

    min_volume: Union[float, None] = Field(
        default=None,
        description='Minimum cell volume [m3].'
    )

    n_failed_checks: int = Field(
        default=0,
        ge=0,
        description='Number of failed checkMesh checks.'
    )

    cell_types: Dict[str, int] = Field(
        default_factory=dict,
        description='Cell count breakdown by type (hexahedra, prisms, polyhedra, etc.).'
    )

    warnings: List[str] = Field(
        default_factory=list,
        description='Warning messages parsed from checkMesh.'
    )

    remediation_hints: List[str] = Field(
        default_factory=list,
        description='Actionable hints to improve mesh quality.'
    )


class ExtrusionEdge(NoExtraBaseModel):
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    patch: Union[str, None] = None
    through: Union[List[Annotated[float, Field(allow_inf_nan=False)]], None] = Field(
        default=None, min_length=3, max_length=3)
    n_cells: Union[int, None] = Field(default=None, ge=1)
    ratio: Union[GradingValue, None] = None


class ExtrudedLayout(NoExtraBaseModel):
    type: Literal['ExtrudedLayout'] = 'ExtrudedLayout'
    mesh: Mesh3D
    depth: GradingValue
    cell_size: GradingValue
    edges: list[ExtrusionEdge] = Field(min_length=1)

    @model_validator(mode='after')
    def validate_layout(self):
        if any(len(f) != 4 for f in self.mesh.faces):
            raise ValueError('Extrusions require a planar mesh of quads.')
        if any(e.start == e.end or max(e.start, e.end) >= len(self.mesh.vertices)
               for e in self.edges):
            raise ValueError('Invalid extrusion edge.')
        return self


class MeshSettings(NoExtraBaseModel):
    """Top-level meshing configuration for a Butterfly Model."""

    type: Literal['MeshSettings'] = 'MeshSettings'
    extrusion: Union[ExtrudedLayout, None] = None

    @model_validator(mode='after')
    def validate_extrusion(self):
        if self.extrusion and (self.backend != 'blockMesh' or self.block_mesh):
            raise ValueError('An extrusion replaces the Cartesian blockMesh layout.')
        return self

    backend: MesherBackend = Field(
        default=MesherBackend.snappy_hex_mesh,
        description='Meshing engine backend.'
    )

    block_mesh: Union[BlockMeshSettings, None] = Field(
        default=None,
        description='Optional background blockMesh settings.'
    )

    snappy_hex_mesh: Union[SnappyHexMeshSettings, None] = Field(
        default=None,
        description='Optional snappyHexMesh settings.'
    )

    cf_mesh: Union[CFMeshSettings, None] = Field(
        default=None,
        description='Optional cfMesh settings when backend is cfMesh.'
    )

    quality_thresholds: MeshQualityThresholds = Field(
        default_factory=MeshQualityThresholds,
        description='Automated checkMesh quality thresholds.'
    )

    n_processors: int = Field(
        default=1,
        ge=1,
        description='Number of MPI processors for parallel meshing.'
    )
