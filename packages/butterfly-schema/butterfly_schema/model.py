"""Top-level Butterfly CFD Model (.bfjson), BoundarySurface, Zone, and Properties schemas."""
from enum import Enum
from typing import Annotated, Any, Dict, List, Literal, Union
from pydantic import Field, model_validator

from ._base import ExtensiblePropertiesBase, IDdBaseModel
from .boundarycondition import BoundaryConditionUnion, WallBC
from .carbonfly import (
    CarbonflyModelProperties,
    CarbonflySurfaceProperties,
    CarbonflyZoneProperties,
)
from .geometry import BoundingBox3D, Face3D, FloatTuple3, Mesh3D, Point3D
from .mesh import MeshSettings, RefinementRegion
from .probe import PostProcessSettings
from .solver import SolverSettings
from .umcf import UMCFModelProperties, UMCFSurfaceProperties, UMCFZoneProperties


class Units(str, Enum):
    """Supported geometric unit systems (matching honeybee-schema)."""

    meters = 'Meters'
    millimeters = 'Millimeters'
    feet = 'Feet'
    inches = 'Inches'
    centimeters = 'Centimeters'


class StudyType(str, Enum):
    """High-level CFD study category."""

    outdoor = 'outdoor'
    indoor = 'indoor'
    umcf = 'umcf'


class SurfaceType(str, Enum):
    """Architectural / CFD boundary surface classification."""

    wall = 'Wall'
    floor = 'Floor'
    roof = 'Roof'
    ground = 'Ground'
    window = 'Window'
    door = 'Door'
    inlet = 'Inlet'
    outlet = 'Outlet'
    opening = 'Opening'
    symmetry = 'Symmetry'
    terrain = 'Terrain'
    building = 'Building'
    context = 'Context'
    coupled_interface = 'CoupledInterface'


class ZoneRole(str, Enum):
    """Volumetric subdomain role for a Butterfly Zone / cellZone."""

    fluid_air = 'fluid_air'
    room = 'room'
    solid_building = 'solid_building'
    solid_ground = 'solid_ground'
    vegetation_canopy = 'vegetation_canopy'
    porous_media = 'porous_media'
    heat_source = 'heat_source'


class BoundarySurfaceProperties(ExtensiblePropertiesBase):
    """Extensible extension properties container for BoundarySurface."""

    type: Literal['BoundarySurfaceProperties', 'BoundarySurfacePropertiesAbridged'] = 'BoundarySurfaceProperties'

    openfoam: Union[Dict[str, Any], None] = Field(
        default=None,
        description='Optional OpenFOAM extension properties.'
    )

    umcf: Union[UMCFSurfaceProperties, None] = Field(
        default=None,
        description='Optional UMCF microclimate surface properties.'
    )

    carbonfly: Union[CarbonflySurfaceProperties, None] = Field(
        default=None,
        description='Optional Carbonfly indoor CO2 / IAQ surface properties.'
    )

    honeybee: Union[Dict[str, Any], None] = Field(
        default=None,
        description='Optional Honeybee traceability/coupling metadata.'
    )


class BoundarySurface(IDdBaseModel):
    """A geometric CFD boundary patch carrying physics BC and local mesh controls."""

    type: Literal['BoundarySurface'] = 'BoundarySurface'

    geometry: Union[Face3D, Mesh3D] = Field(
        ...,
        description='Patch geometry as Face3D or Mesh3D.'
    )

    boundary_condition: BoundaryConditionUnion = Field(
        default_factory=WallBC,
        description='Physics-level boundary condition assigned to this patch.'
    )

    surface_type: str = Field(
        default=SurfaceType.wall.value,
        description='Architectural / CFD surface classification.'
    )

    refinement_level: Annotated[List[Annotated[int, Field(ge=0)]], Field(min_length=2, max_length=2)] = Field(
        default_factory=lambda: [0, 0],
        description='snappyHexMesh surface refinement [min_level, max_level].'
    )

    n_surface_layers: int = Field(
        default=0,
        ge=0,
        le=50,
        description='Number of boundary layers extruded on this patch.'
    )

    properties: BoundarySurfaceProperties = Field(
        default_factory=BoundarySurfaceProperties,
        description='Extension properties (openfoam, umcf, honeybee, etc.).'
    )

    @model_validator(mode='after')
    def check_refinement_level_order(self) -> 'BoundarySurface':
        if self.refinement_level[0] > self.refinement_level[1]:
            raise ValueError(
                f'refinement_level min ({self.refinement_level[0]}) must be <= '
                f'max ({self.refinement_level[1]}).'
            )
        return self


class ZoneProperties(ExtensiblePropertiesBase):
    """Extensible extension properties container for Zone."""

    type: Literal['ZoneProperties', 'ZonePropertiesAbridged'] = 'ZoneProperties'

    openfoam: Union[Dict[str, Any], None] = Field(
        default=None,
        description='Optional OpenFOAM extension properties.'
    )

    umcf: Union[UMCFZoneProperties, None] = Field(
        default=None,
        description='Optional UMCF microclimate zone properties.'
    )

    carbonfly: Union[CarbonflyZoneProperties, None] = Field(
        default=None,
        description='Optional Carbonfly indoor CO2 / IAQ zone properties.'
    )

    honeybee: Union[Dict[str, Any], None] = Field(
        default=None,
        description='Optional Honeybee room/zone traceability metadata.'
    )


class Zone(IDdBaseModel):
    """A volumetric subdomain representing a room, porous zone, canopy, or heat source."""

    type: Literal['Zone'] = 'Zone'

    role: str = Field(
        default=ZoneRole.fluid_air.value,
        description='Physical role of the zone (fluid_air, porous_media, heat_source, '
        'vegetation_canopy, solid_building, solid_ground).'
    )

    faces: Union[List[Face3D], None] = Field(
        default=None,
        description='Optional list of Face3D enclosing the zone volume.'
    )

    bounding_box: Union[BoundingBox3D, None] = Field(
        default=None,
        description='Optional BoundingBox3D of the zone.'
    )

    porosity: Union[float, None] = Field(
        default=None,
        gt=0.0,
        le=1.0,
        description='Optional porous medium void fraction (0 < porosity <= 1).'
    )

    darcy_coeff: Union[FloatTuple3, None] = Field(
        default=None,
        description='Optional Darcy viscous resistance coefficients d [1/m2] as [dx, dy, dz].'
    )

    forchheimer_coeff: Union[FloatTuple3, None] = Field(
        default=None,
        description='Optional Forchheimer inertial resistance coefficients f [1/m] as [fx, fy, fz].'
    )

    heat_source_w_m3: Union[float, None] = Field(
        default=None,
        description='Optional volumetric heat source [W/m3].'
    )

    heat_source_w: Union[float, None] = Field(
        default=None,
        description='Optional total sensible heat source [W].'
    )

    location_point: Union[Point3D, None] = Field(
        default=None,
        description='Optional interior point identifying this zone/region.'
    )

    properties: ZoneProperties = Field(
        default_factory=ZoneProperties,
        description='Extension properties (openfoam, umcf, honeybee, etc.).'
    )


class ModelProperties(ExtensiblePropertiesBase):
    """Extensible extension properties container for top-level Butterfly Model."""

    type: Literal['ModelProperties'] = 'ModelProperties'

    openfoam: Union[Dict[str, Any], None] = Field(
        default=None,
        description='Optional OpenFOAM extension properties.'
    )

    umcf: Union[UMCFModelProperties, None] = Field(
        default=None,
        description='Optional UMCF microclimate model properties.'
    )

    carbonfly: Union[CarbonflyModelProperties, None] = Field(
        default=None,
        description='Optional Carbonfly indoor CO2 / IAQ model properties.'
    )

    honeybee: Union[Dict[str, Any], None] = Field(
        default=None,
        description='Optional Honeybee source model metadata.'
    )


class Model(IDdBaseModel):
    """Top-level Butterfly CFD Model schema (.bfjson)."""

    type: Literal['Model'] = 'Model'

    version: str = Field(
        default='0.1.0',
        pattern=r'^([0-9]+)\.([0-9]+)\.([0-9]+)$',
        description='Semantic version string of the butterfly-schema format.'
    )

    study_type: StudyType = Field(
        default=StudyType.outdoor,
        description='High-level CFD study type (outdoor, indoor, umcf).'
    )

    units: Units = Field(
        default=Units.meters,
        description='Geometric units system of the model coordinates.'
    )

    tolerance: float = Field(
        default=0.01,
        ge=0.0,
        description='Geometric distance tolerance in model units.'
    )

    angle_tolerance: float = Field(
        default=1.0,
        ge=0.0,
        description='Geometric angle tolerance in degrees.'
    )

    surfaces: List[BoundarySurface] = Field(
        default_factory=list,
        description='Boundary surfaces defining the CFD domain and obstacles.'
    )

    zones: List[Zone] = Field(
        default_factory=list,
        description='Volumetric zones (rooms, canopies, porous media, heat sources).'
    )

    refinement_regions: List[RefinementRegion] = Field(
        default_factory=list,
        description='Volumetric mesh refinement regions.'
    )

    mesh_settings: MeshSettings = Field(
        default_factory=MeshSettings,
        description='Meshing engine and quality gate settings.'
    )

    solver_settings: SolverSettings = Field(
        default_factory=SolverSettings,
        description='Numerical solver, turbulence, and fluid configuration.'
    )

    post_process: PostProcessSettings = Field(
        default_factory=PostProcessSettings,
        description='Decoupled post-processing probes, slices, and streamlines.'
    )

    properties: ModelProperties = Field(
        default_factory=ModelProperties,
        description='Extension properties (openfoam, umcf, honeybee, etc.).'
    )

    @model_validator(mode='after')
    def check_unique_identifiers(self) -> 'Model':
        surf_ids = [s.identifier for s in self.surfaces]
        if len(surf_ids) != len(set(surf_ids)):
            dups = sorted({i for i in surf_ids if surf_ids.count(i) > 1})
            raise ValueError(f'Duplicate BoundarySurface identifiers found: {dups}')
        zone_ids = [z.identifier for z in self.zones]
        if len(zone_ids) != len(set(zone_ids)):
            dups = sorted({i for i in zone_ids if zone_ids.count(i) > 1})
            raise ValueError(f'Duplicate Zone identifiers found: {dups}')
        ref_ids = [r.identifier for r in self.refinement_regions]
        if len(ref_ids) != len(set(ref_ids)):
            dups = sorted({i for i in ref_ids if ref_ids.count(i) > 1})
            raise ValueError(f'Duplicate RefinementRegion identifiers found: {dups}')
        return self
