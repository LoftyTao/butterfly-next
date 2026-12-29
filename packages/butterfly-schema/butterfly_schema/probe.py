"""Post-processing probe, slice, surface, and streamline query schemas."""
from enum import Enum
from typing import List, Literal, Union
from pydantic import Field

from ._base import IDdBaseModel, NoExtraBaseModel
from .geometry import Mesh3D, Point3D, Vector3D


class InterpolationScheme(str, Enum):
    """OpenFOAM field interpolation schemes for postProcess sets/surfaces."""

    cell = 'cell'
    cell_point = 'cellPoint'
    cell_point_face = 'cellPointFace'
    point_mvc = 'pointMVC'


class ProbeCloud(IDdBaseModel):
    """Arbitrary 3D point cloud for decoupled postProcess sets/cloud extraction."""

    type: Literal['ProbeCloud'] = 'ProbeCloud'

    points: List[Point3D] = Field(
        ...,
        min_length=1,
        description='Ordered list of 3D probe points.'
    )

    fields: List[str] = Field(
        default_factory=lambda: ['U', 'p'],
        min_length=1,
        description='OpenFOAM field names to sample.'
    )

    mesh: Union[Mesh3D, None] = Field(
        default=None,
        description='Optional Mesh3D aligned 1:1 with points for contour visualization.'
    )

    interpolation_scheme: InterpolationScheme = Field(
        default=InterpolationScheme.cell_point,
        description='Field interpolation scheme.'
    )


class CuttingPlane(IDdBaseModel):
    """Planar slice extracted via postProcess surfaces (type cuttingPlane)."""

    type: Literal['CuttingPlane'] = 'CuttingPlane'

    origin: Point3D = Field(
        ...,
        description='Base point on the cutting plane.'
    )

    normal: Vector3D = Field(
        default_factory=lambda: Vector3D(x=0.0, y=0.0, z=1.0),
        description='Normal vector defining the cutting plane orientation.'
    )

    fields: List[str] = Field(
        default_factory=lambda: ['U', 'p'],
        min_length=1,
        description='OpenFOAM field names to sample on the slice.'
    )

    interpolate: bool = Field(
        default=True,
        description='Interpolate cell values to slice vertices.'
    )

    offsets: List[float] = Field(
        default_factory=list,
        description='Optional offset distances [m] along the normal for parallel slices.'
    )


class IsoSurface(IDdBaseModel):
    """Scalar iso-surface contour extracted via postProcess surfaces."""

    type: Literal['IsoSurface'] = 'IsoSurface'

    iso_field: str = Field(
        default='U',
        min_length=1,
        description='Scalar field name defining the iso-surface (e.g. U, T, p).'
    )

    iso_value: float = Field(
        default=1.0,
        description='Contour iso-value.'
    )

    fields: List[str] = Field(
        default_factory=lambda: ['U', 'p'],
        min_length=1,
        description='Additional fields to map onto the iso-surface.'
    )

    interpolate: bool = Field(
        default=True,
        description='Interpolate field values onto iso-surface vertices.'
    )


class PatchSample(IDdBaseModel):
    """Boundary patch surface sampling via postProcess surfaces (type patch)."""

    type: Literal['PatchSample'] = 'PatchSample'

    patches: List[str] = Field(
        ...,
        min_length=1,
        description='Patch names (or OpenFOAM regex patterns) to sample.'
    )

    fields: List[str] = Field(
        default_factory=lambda: ['p', 'U'],
        min_length=1,
        description='Fields to sample on the patches.'
    )

    interpolate: bool = Field(
        default=False,
        description='Interpolate patch face values to vertices.'
    )


class StreamLines(IDdBaseModel):
    """3D airflow streamlines seeded from a cloud or line via postProcess streamLines."""

    type: Literal['StreamLines'] = 'StreamLines'

    seed_points: List[Point3D] = Field(
        ...,
        min_length=1,
        description='Seed points for streamline integration.'
    )

    velocity_field: str = Field(
        default='U',
        min_length=1,
        description='Velocity field name used for streamline integration.'
    )

    fields: List[str] = Field(
        default_factory=lambda: ['U', 'p'],
        min_length=1,
        description='Fields recorded along each streamline.'
    )

    direction: Literal['forward', 'backward', 'both'] = Field(
        default='both',
        description='Integration direction from seed points.'
    )

    life_time: int = Field(
        default=1000,
        ge=0,
        description='Maximum number of integration steps per streamline.'
    )


class PostProcessSettings(NoExtraBaseModel):
    """Collection of post-processing queries run via foamPostProcess -func after solving."""

    type: Literal['PostProcessSettings'] = 'PostProcessSettings'

    probe_clouds: List[ProbeCloud] = Field(
        default_factory=list,
        description='Point cloud / SensorGrid sampling definitions.'
    )

    cutting_planes: List[CuttingPlane] = Field(
        default_factory=list,
        description='Planar cutting-plane slice definitions.'
    )

    iso_surfaces: List[IsoSurface] = Field(
        default_factory=list,
        description='Scalar iso-surface contour definitions.'
    )

    patch_samples: List[PatchSample] = Field(
        default_factory=list,
        description='Boundary patch sampling definitions.'
    )

    stream_lines: List[StreamLines] = Field(
        default_factory=list,
        description='3D streamline definitions.'
    )

    set_format: Literal['csv', 'raw', 'vtk'] = Field(
        default='csv',
        description='Output format for sampled point sets.'
    )

    surface_format: Literal['vtk', 'raw', 'ensight'] = Field(
        default='vtk',
        description='Output format for sampled surfaces.'
    )
