"""Post-processed CFD simulation result schemas."""
from typing import Dict, List, Literal, Union
from pydantic import Field

from ._base import OPENFOAM_ID_PATTERN, NoExtraBaseModel
from .geometry import FloatTuple3, Mesh3D, Point3D, Vector3D
from .mesh import MeshQualityReport


ScalarOrVectorSample = Union[float, Vector3D, FloatTuple3, None]


class ProbeResult(NoExtraBaseModel):
    """Index-preserving point cloud / SensorGrid post-processing result.

    Out-of-domain or NaN samples are serialized as None for strict RFC 8259 JSON.
    """

    type: Literal['ProbeResult'] = 'ProbeResult'

    identifier: str = Field(
        ...,
        pattern=OPENFOAM_ID_PATTERN,
        min_length=1,
        max_length=64,
        description='Unique OpenFOAM-safe identifier for this probe result.'
    )

    points: List[Point3D] = Field(
        default_factory=list,
        description='Ordered 3D sample points (1:1 aligned with field value lists).'
    )

    fields: Dict[str, List[ScalarOrVectorSample]] = Field(
        default_factory=dict,
        description='Mapping from field name (e.g. U, p, T) to index-aligned values '
        '(None indicates an out-of-domain / NaN probe point).'
    )

    mesh: Union[Mesh3D, None] = Field(
        default=None,
        description='Optional Mesh3D associated 1:1 with the probe points.'
    )

    time_step: Union[float, None] = Field(
        default=None,
        description='Simulation time step or iteration from which values were sampled.'
    )


class MeshResult(NoExtraBaseModel):
    """Sampled surface / cutting plane / iso-surface mesh result."""

    type: Literal['MeshResult'] = 'MeshResult'

    identifier: str = Field(
        ...,
        pattern=OPENFOAM_ID_PATTERN,
        min_length=1,
        max_length=64,
        description='Unique identifier for this surface mesh result.'
    )

    mesh: Mesh3D = Field(
        ...,
        description='Sampled surface geometry as Mesh3D.'
    )

    fields: Dict[str, List[ScalarOrVectorSample]] = Field(
        default_factory=dict,
        description='Per-face or per-vertex scalar/vector fields.'
    )

    time_step: Union[float, None] = Field(
        default=None,
        description='Simulation time step or iteration.'
    )


class WindComfortResult(NoExtraBaseModel):
    """Pedestrian wind comfort classification result (Lawson LDDC / NEN 8100)."""

    type: Literal['WindComfortResult'] = 'WindComfortResult'

    identifier: str = Field(
        ...,
        pattern=OPENFOAM_ID_PATTERN,
        min_length=1,
        max_length=64,
        description='Unique identifier for this wind comfort result.'
    )

    standard: Literal['lawson_lddc', 'nen8100'] = Field(
        default='lawson_lddc',
        description='Wind comfort standard used for classification.'
    )

    points: List[Point3D] = Field(
        default_factory=list,
        description='Ordered pedestrian evaluation points.'
    )

    categories: List[str] = Field(
        default_factory=list,
        description='Comfort category label per point.'
    )

    exceedance_probabilities: Dict[str, List[float]] = Field(
        default_factory=dict,
        description='Mapping from speed threshold string (e.g. "4.0", "5.0", "15.0") to '
        'per-point exceedance probability (0-1).'
    )

    safety_exceeded: List[bool] = Field(
        default_factory=list,
        description='Per-point boolean flag indicating safety distress exceedance.'
    )

    mesh: Union[Mesh3D, None] = Field(
        default=None,
        description='Optional pedestrian analysis Mesh3D.'
    )


class IAQResult(NoExtraBaseModel):
    """EN 16798-1:2019 spatial indoor CO2 air quality classification result."""

    type: Literal['IAQResult'] = 'IAQResult'

    identifier: str = Field(
        ...,
        pattern=OPENFOAM_ID_PATTERN,
        min_length=1,
        max_length=64,
        description='Unique OpenFOAM-safe identifier for this IAQ classification result.'
    )

    outdoor_co2_ppm: float = Field(
        default=420.0,
        ge=0.0,
        description='Outdoor baseline CO2 concentration [ppm].'
    )

    co2_ppm_values: List[Union[float, None]] = Field(
        default_factory=list,
        description='Index-aligned spatial CO2 concentrations [ppm] (None for missing/out-of-domain).'
    )

    categories: List[
        Union[Literal['Category_I', 'Category_II', 'Category_III', 'Category_IV'], None]
    ] = Field(
        default_factory=list,
        description='EN 16798-1:2019 category label per point (None for missing/out-of-domain).'
    )

    category_fractions: Dict[str, float] = Field(
        default_factory=dict,
        description='Percentage [0-100] of valid points in each EN 16798-1 category.'
    )

    mean_ppm: Union[float, None] = Field(
        default=None,
        description='Mean CO2 concentration across valid points [ppm].'
    )

    p95_ppm: Union[float, None] = Field(
        default=None,
        description='95th-percentile CO2 concentration across valid points [ppm].'
    )

    max_ppm: Union[float, None] = Field(
        default=None,
        description='Maximum CO2 concentration across valid points [ppm].'
    )


class SimulationResult(NoExtraBaseModel):
    """Top-level structured result container for a completed Butterfly CFD run."""

    type: Literal['SimulationResult'] = 'SimulationResult'

    case_id: str = Field(
        ...,
        pattern=OPENFOAM_ID_PATTERN,
        min_length=1,
        max_length=64,
        description='Unique OpenFOAM-safe identifier of the simulated case.'
    )

    time_step: Union[float, None] = Field(
        default=None,
        description='Latest time step / iteration written by the solver.'
    )

    converged: bool = Field(
        default=False,
        description='True if solver satisfied residual convergence criteria.'
    )

    mesh_quality: Union[MeshQualityReport, None] = Field(
        default=None,
        description='Parsed checkMesh quality report.'
    )

    residuals: Dict[str, List[float]] = Field(
        default_factory=dict,
        description='Per-field solver residual history.'
    )

    probe_results: Dict[str, ProbeResult] = Field(
        default_factory=dict,
        description='Post-processed ProbeCloud results keyed by probe identifier.'
    )

    mesh_results: Dict[str, MeshResult] = Field(
        default_factory=dict,
        description='Post-processed cutting plane / iso-surface / patch MeshResults.'
    )

    wind_comfort: Union[WindComfortResult, None] = Field(
        default=None,
        description='Optional pedestrian wind comfort analysis result.'
    )
