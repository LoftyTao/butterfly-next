"""Pydantic v2 schemas for UMCF (urbanMicroclimateFoam / OpenFOAM v13 foamRun & bfUrbanHAM)."""
from enum import Enum
from typing import Any, Dict, List, Literal, Tuple, Union
from pydantic import Field, FiniteFloat, field_validator

from ._base import NoExtraBaseModel, OPENFOAM_ID_PATTERN


class WaterSurfaceModelType(str, Enum):
    """Valid waterSurfaceModel options parsed by liburbanMicroclimate.so."""

    none = 'none'
    fixed_temperature = 'fixedTemperature'
    mixed_layer = 'mixedLayer'


class GrassModelType(str, Enum):
    """Valid grassModel options parsed by liburbanMicroclimate.so."""

    none = 'none'
    simple_grass = 'simpleGrass'


class SoilMaterialModelType(str, Enum):
    """Valid soilMaterialModel options parsed by liburbanMicroclimate.so."""

    none = 'none'
    metadata = 'metadata'


class SolarLoadModelType(str, Enum):
    """Valid solarLoadModel options parsed by liburbanMicroclimate.so."""

    none = 'none'
    metadata = 'metadata'


class VegetationModelType(str, Enum):
    """Valid vegetationModel options parsed by liburbanMicroclimate.so."""

    none = 'none'
    simplified_vegetation = 'simplifiedVegetation'


class HAMMaterialModelType(str, Enum):
    """Compiled HAM buildingMaterialModel types in libbuildingMaterialModel.so."""

    asphalt_concrete = 'AsphaltConcrete'
    calcium_silicate = 'CalciumSilicate'
    hamstad1_brick = 'Hamstad1Brick'
    hamstad2_concrete = 'Hamstad2Concrete'
    hamstad3_insulation = 'Hamstad3Insulation'
    hamstad4_mortar = 'Hamstad4Mortar'
    hamstad4_plaster = 'Hamstad4Plaster'
    impermeable = 'Impermeable'
    osb = 'OSB'
    porous_asphalt = 'PorousAsphalt'
    saba_brick = 'SabaBrick'
    savonnieres = 'Savonnieres'
    soil = 'Soil'
    van_genuchten = 'VanGenuchten'
    van_genuchten_vap_diff = 'VanGenuchtenVapDiff'


class WaterSurfaceFeature(NoExtraBaseModel):
    """Single water body entry in constant/waterSurfaceProperties."""

    type: Literal['WaterSurfaceFeature'] = 'WaterSurfaceFeature'

    patches: List[str] = Field(..., min_length=1, description='Patch names for the water body.')
    temperature: float = Field(default=293.15, gt=0.0, description='Water surface temperature [K].')
    depth: float = Field(default=1.0, gt=0.0, description='Water depth [m].')
    humidity_ratio: float = Field(
        default=0.014,
        ge=0.0,
        le=1.0,
        description='Equilibrium surface specific humidity ratio [kg_v/kg_a].'
    )


class WaterSurfaceProperties(NoExtraBaseModel):
    """Schema for constant/waterSurfaceProperties in UMCF v13."""

    type: Literal['WaterSurfaceProperties'] = 'WaterSurfaceProperties'

    water_surface_model: WaterSurfaceModelType = Field(
        default=WaterSurfaceModelType.none,
        description='Water surface coupling model (none, fixedTemperature, mixedLayer).'
    )

    surfaces: Dict[str, WaterSurfaceFeature] = Field(
        default_factory=dict,
        description='Named water surface entries.'
    )


class GrassFeature(NoExtraBaseModel):
    """Single grass cover entry in constant/grassProperties."""

    type: Literal['GrassFeature'] = 'GrassFeature'

    patches: List[str] = Field(..., min_length=1, description='Patch names covered by grass.')
    height: float = Field(default=0.1, ge=0.0, description='Grass blade height [m].')
    leaf_area_index: float = Field(default=2.0, ge=0.0, description='Grass Leaf Area Index (LAI).')
    soil_moisture: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description='Normalized root-zone soil moisture availability (0-1).'
    )


class GrassProperties(NoExtraBaseModel):
    """Schema for constant/grassProperties in UMCF v13."""

    type: Literal['GrassProperties'] = 'GrassProperties'

    grass_model: GrassModelType = Field(
        default=GrassModelType.none,
        description='Grass cover evapotranspiration model (none, simpleGrass).'
    )

    features: Dict[str, GrassFeature] = Field(
        default_factory=dict,
        description='Named grass cover feature entries.'
    )


class SoilMaterialFeature(NoExtraBaseModel):
    """Single soil material entry in constant/soilMaterialProperties."""

    type: Literal['SoilMaterialFeature'] = 'SoilMaterialFeature'

    patches: List[str] = Field(..., min_length=1, description='Ground patch names.')
    soil_type: str = Field(default='loam', min_length=1, description='Soil classification label.')
    moisture: float = Field(
        default=0.3,
        ge=0.0,
        le=1.0,
        description='Volumetric or normalized soil moisture (0-1).'
    )


class SoilMaterialProperties(NoExtraBaseModel):
    """Schema for constant/soilMaterialProperties in UMCF v13."""

    type: Literal['SoilMaterialProperties'] = 'SoilMaterialProperties'

    soil_material_model: SoilMaterialModelType = Field(
        default=SoilMaterialModelType.none,
        description='Soil material model (none, metadata).'
    )

    features: Dict[str, SoilMaterialFeature] = Field(
        default_factory=dict,
        description='Named soil material feature entries.'
    )


class SolarLoadEntry(NoExtraBaseModel):
    """Mapped shortwave solar load entry in constant/solarLoadProperties."""

    type: Literal['SolarLoadEntry'] = 'SolarLoadEntry'

    patches: List[str] = Field(..., min_length=1, description='Target patch names.')
    values: List[float] = Field(
        ...,
        min_length=1,
        description='Mapped shortwave solar flux values [W/m2].'
    )
    units: str = Field(default='W/m2', description='Flux units (default: W/m2).')


class SolarLoadProperties(NoExtraBaseModel):
    """Schema for constant/solarLoadProperties in UMCF v13."""

    type: Literal['SolarLoadProperties'] = 'SolarLoadProperties'

    solar_load_model: SolarLoadModelType = Field(
        default=SolarLoadModelType.none,
        description='Solar load mapping model (none, metadata).'
    )

    loads: Dict[str, SolarLoadEntry] = Field(
        default_factory=dict,
        description='Named solar load entries.'
    )


class VegetationFeature(NoExtraBaseModel):
    """Single vegetation canopy feature in constant/vegetationProperties."""

    type: Literal['VegetationFeature'] = 'VegetationFeature'

    patches: List[str] = Field(
        default_factory=list,
        description='Patch or cellZone names associated with the vegetation feature.'
    )
    height: float = Field(default=6.0, gt=0.0, description='Canopy height [m].')
    leaf_area_index: float = Field(default=3.0, ge=0.0, description='Leaf Area Index (LAI).')
    moisture_availability: float = Field(
        default=0.8,
        ge=0.0,
        le=1.0,
        description='Canopy moisture availability for transpiration (0-1).'
    )
    leaf_area_density: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Optional volumetric Leaf Area Density LAD [m2/m3].'
    )
    drag_coefficient: float = Field(
        default=0.2,
        ge=0.0,
        description='Aerodynamic canopy drag coefficient Cd.'
    )


class VegetationProperties(NoExtraBaseModel):
    """Schema for constant/vegetationProperties (and calcLAI inputs) in UMCF v13."""

    type: Literal['VegetationProperties'] = 'VegetationProperties'

    vegetation_model: VegetationModelType = Field(
        default=VegetationModelType.none,
        description='Vegetation source model (none, simplifiedVegetation).'
    )

    kc: float = Field(
        default=0.6,
        gt=0.0,
        description='Beer-Lambert radiation extinction coefficient kc (used by calcLAI).'
    )

    min_cell_size_factor: float = Field(
        default=0.5,
        gt=0.0,
        description='Minimum cell size factor used by calcLAI.'
    )

    features: Dict[str, VegetationFeature] = Field(
        default_factory=dict,
        description='Named vegetation canopy feature entries.'
    )


class HAMMaterialProperties(NoExtraBaseModel):
    """Heat, Air, and Moisture (HAM) solid building/ground material properties."""

    type: Literal['HAMMaterialProperties'] = 'HAMMaterialProperties'

    material_model: HAMMaterialModelType = Field(
        default=HAMMaterialModelType.asphalt_concrete,
        description='OpenFOAM buildingMaterialModel class name.'
    )

    density: float = Field(default=2200.0, gt=0.0, description='Dry bulk density [kg/m3].')
    specific_heat: float = Field(default=920.0, gt=0.0, description='Specific heat capacity [J/(kg*K)].')
    thermal_conductivity: float = Field(default=1.4, gt=0.0, description='Dry thermal conductivity [W/(m*K)].')
    porosity: float = Field(default=0.15, ge=0.0, le=1.0, description='Open porosity fraction (0-1).')
    thickness_m: float = Field(default=0.3, gt=0.0, description='Extruded solid thickness [m].')
    n_solid_layers: int = Field(default=10, ge=1, description='Number of solid mesh layers.')
    initial_temperature_k: float = Field(default=293.15, gt=0.0, description='Initial solid temperature Ts [K].')
    initial_capillary_pressure: float = Field(
        default=-1.0e7,
        le=0.0,
        description='Initial capillary pressure pc [Pa] (<= 0).'
    )


class WindRoseSettings(NoExtraBaseModel):
    """Multi-direction pedestrian wind rose simulation settings."""

    type: Literal['WindRoseSettings'] = 'WindRoseSettings'

    directions_deg: List[FiniteFloat] = Field(
        default_factory=lambda: [0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0],
        min_length=1,
        description='Wind azimuth angles [deg] clockwise from North.'
    )

    @field_validator('directions_deg')
    @classmethod
    def distinct_directions(cls, angles):
        normalized = [a % 360.0 for a in angles]
        if len(set(normalized)) != len(normalized):
            raise ValueError('Wind directions must be distinct after normalization.')
        return normalized

    reference_velocity: FiniteFloat = Field(
        default=5.0,
        gt=0.0,
        description='Reference ABL wind speed Uref [m/s].'
    )

    reference_height: FiniteFloat = Field(
        default=10.0,
        gt=0.0,
        description='Reference ABL height Zref [m].'
    )

    roughness_z0: FiniteFloat = Field(
        default=0.1,
        gt=0.0,
        description='Terrain aerodynamic roughness length z0 [m].'
    )

    use_cylindrical_domain: bool = Field(
        default=True,
        description='Use a single cylindrical/polygonal mesh across all wind directions.'
    )

    epw_file: Union[str, None] = Field(
        default=None,
        description='Optional EPW weather file path for annual wind comfort weighting.'
    )

    comfort_criteria: Literal['lawson_lddc', 'nen_8100', 'davenport'] = Field(
        default='lawson_lddc',
        description='Pedestrian wind comfort classification standard.'
    )


class HAMMaterialLayer(NoExtraBaseModel):
    """Single porous building or soil material layer for coupled UMCF HAM solid regions."""

    type: Literal['HAMMaterialLayer'] = 'HAMMaterialLayer'

    zone: str = Field(
        ...,
        pattern=OPENFOAM_ID_PATTERN,
        min_length=1,
        max_length=64,
        description='OpenFOAM cellZone identifier for this porous material layer.'
    )
    model: str = Field(
        default='Hamstad5Brick',
        min_length=1,
        max_length=64,
        description='UMCF buildingMaterialModel name (e.g. Hamstad5Brick, Soil, Hamstad5Insulation).'
    )
    thickness: float = Field(default=0.1, gt=0.0, description='Layer thickness [m].')
    n_layers: int = Field(default=6, ge=1, description='Number of solid mesh cells across thickness.')
    expansion_ratio: float = Field(default=1.2, gt=0.0, description='Mesh grading expansion ratio.')
    density: float = Field(default=1600.0, gt=0.0, description='Dry bulk density [kg/m3].')
    capacity: float = Field(default=1000.0, gt=0.0, description='Dry specific heat capacity [J/(kg*K)].')
    conductivity: float = Field(default=0.682, gt=0.0, description='Dry thermal conductivity [W/(m*K)].')
    moisture: float = Field(default=0.0, ge=0.0, description='Moisture-dependent conductivity slope lambda2 [W/(m*K)].')


class HAMRegionConfig(NoExtraBaseModel):
    """Coupled porous solid HAM region (building wall, facade, or ground/street).

    Grass evapotranspiration and tree canopy vegetation are configured separately
    via UMCF GrassProperties and VegetationProperties and coupled automatically.
    """

    type: Literal['HAMRegionConfig'] = 'HAMRegionConfig'

    name: str = Field(
        ...,
        pattern=OPENFOAM_ID_PATTERN,
        min_length=1,
        max_length=64,
        description='OpenFOAM solid region identifier (e.g. street, leeward, windward, buildings, ground).'
    )
    materials: List[HAMMaterialLayer] = Field(
        ...,
        min_length=1,
        description='Ordered porous material layers from exterior air interface inward.'
    )
    bbox: Union[Tuple[Tuple[float, float, float], Tuple[float, float, float]], None] = Field(
        default=None,
        description='Optional axis-aligned solid bounding box ((xmin,ymin,zmin), (xmax,ymax,zmax)) in SI metres.'
    )
    mesh: Union[Dict[str, Any], None] = Field(
        default=None,
        description='Optional ladybug_geometry Mesh3D dictionary for extruded solid mesh generation.'
    )
    init_temp_k: float = Field(default=300.0, gt=0.0, description='Initial solid temperature Ts [K].')
    init_pc: float = Field(default=-1.0e7, le=0.0, description='Initial capillary pressure pc [Pa] (<= 0).')
    init_ws: float = Field(default=2.5, ge=0.0, description='Initial moisture content ws [kg/m3].')
    albedo: float = Field(default=0.3, ge=0.0, le=1.0, description='Shortwave solar albedo (0-1).')
    emissivity: float = Field(default=0.9, ge=0.0, le=1.0, description='Longwave thermal emissivity (0-1).')
    indoor_temp_k: float = Field(default=293.15, gt=0.0, description='Interior boundary air temperature [K].')


class HAMConstruction(NoExtraBaseModel):
    """Geometry-free porous multi-layer HAM envelope assembly (wall, roof, or ground)."""

    type: Literal['HAMConstruction'] = 'HAMConstruction'

    identifier: str = Field(
        default='ham_construction',
        pattern=OPENFOAM_ID_PATTERN,
        min_length=1,
        max_length=64,
        description='OpenFOAM-safe identifier for this HAM construction assembly.'
    )
    materials: List[HAMMaterialLayer] = Field(
        ...,
        min_length=1,
        max_length=2,
        description='Ordered porous material layers from exterior air interface inward (1 or 2 layers).'
    )
    init_temp_k: float = Field(default=300.0, gt=0.0, description='Initial solid temperature Ts [K].')
    init_pc: float = Field(default=-1.0e7, le=0.0, description='Initial capillary pressure pc [Pa] (<= 0).')
    init_ws: float = Field(default=2.5, ge=0.0, description='Initial moisture content ws [kg/m3].')
    albedo: float = Field(default=0.3, ge=0.0, le=1.0, description='Shortwave solar albedo (0-1).')
    emissivity: float = Field(default=0.9, ge=0.0, le=1.0, description='Longwave thermal emissivity (0-1).')
    indoor_temp_k: float = Field(default=293.15, gt=0.0, description='Interior boundary air temperature [K].')


class HAMSet(NoExtraBaseModel):
    """Reusable set of default HAM constructions for walls, roofs, and ground (LBT ConstructionSet pattern)."""

    type: Literal['HAMSet'] = 'HAMSet'

    identifier: str = Field(
        default='UrbanDistrict',
        pattern=OPENFOAM_ID_PATTERN,
        min_length=1,
        max_length=64,
        description='OpenFOAM-safe identifier for this HAM construction set.'
    )
    wall_construction: Union[HAMConstruction, None] = Field(
        default=None,
        description='Default porous HAM construction for exterior building walls and facades.'
    )
    roof_construction: Union[HAMConstruction, None] = Field(
        default=None,
        description='Optional porous HAM construction for roofs (falls back to wall_construction when None).'
    )
    ground_construction: Union[HAMConstruction, None] = Field(
        default=None,
        description='Default porous HAM construction for ground, streets, and urban soil.'
    )
    indoor_temp_k: Union[float, None] = Field(
        default=None,
        gt=0.0,
        description='Optional interior room air temperature override [K] for building wall back faces.'
    )


class UMCFWeatherConfig(NoExtraBaseModel):
    """Hourly meteorological boundary forcing for UMCF microclimate simulations."""

    type: Literal['UMCFWeatherConfig'] = 'UMCFWeatherConfig'

    epw_file: Union[str, None] = Field(
        default=None,
        description='Optional EnergyPlus Weather (.epw) file path. Defaults to Zurich summer 24h reference.'
    )
    start_month: int = Field(default=7, ge=1, le=12, description='Start month (1-12) for EPW extraction.')
    start_day: int = Field(default=21, ge=1, le=31, description='Start day of month (1-31) for EPW extraction.')
    wind_speed: float = Field(default=5.0, gt=0.0, description='Reference ABL wind speed Uref [m/s].')
    wind_dir: float = Field(default=270.0, description='Meteorological wind-from direction [deg, 0=N, 270=W].')
    temp_offset: float = Field(default=0.0, description='Uniform air temperature offset [K].')
    air_temp: Union[List[float], None] = Field(
        default=None,
        description='Optional hourly dry-bulb temperature override series (Celsius or Kelvin).'
    )
    rel_humid: Union[List[float], None] = Field(
        default=None,
        description='Optional hourly relative humidity override series (0-100 %).'
    )
    direct_rad: Union[List[float], None] = Field(
        default=None,
        description='Optional hourly direct normal solar radiation override series [W/m2].'
    )
    diffuse_rad: Union[List[float], None] = Field(
        default=None,
        description='Optional hourly diffuse horizontal solar radiation override series [W/m2].'
    )


class HAMCouplingSettings(NoExtraBaseModel):
    """Coupled multi-region UMCF-HAM solver controls (OpenFOAM Foundation v13 bfUrbanHAM)."""

    type: Literal['HAMCouplingSettings'] = 'HAMCouplingSettings'

    hours: int = Field(default=1, ge=1, le=24, description='Coupled simulation duration in whole hours (1-24).')
    iterations: int = Field(default=120, ge=1, description='Maximum fluid iterations per hourly meteorological step.')
    max_solid_step: float = Field(default=30.0, gt=0.0, description='Maximum porous solid HAM substep [s].')
    damping: Union[float, None] = Field(
        default=None,
        gt=0.0,
        description='Optional horizontal boundary blending layer thickness [m] for district domains.'
    )
    mesh_mode: Literal['auto', 'block_mesh', 'snappy_hex_mesh'] = Field(
        default='auto',
        description='Air-domain meshing strategy for bfUrbanHAM (auto, block_mesh, snappy_hex_mesh).'
    )
    pressure_outlets: bool = Field(
        default=False, strict=True,
        description='Use pressure outlets, hourly lateral T and w, and hourly top T in districts.'
    )
    fine_grid: bool = Field(
        default=False,
        description='Use fine reference tutorial grid density when True.'
    )
    roughness_z0: Union[float, None] = Field(
        default=None,
        gt=0.0,
        description='Optional terrain aerodynamic roughness length z0 [m].'
    )
    regions: List[HAMRegionConfig] = Field(
        default_factory=list,
        description='Coupled porous solid HAM regions attached to the UMCF model.'
    )


class UMCFModelProperties(NoExtraBaseModel):
    """Model-level UMCF extension properties (Model.properties.umcf)."""

    type: Literal['UMCFModelProperties'] = 'UMCFModelProperties'

    solver_module: Literal['urbanMicroclimate', 'bfUrbanHAM'] = 'urbanMicroclimate'

    multi_region: bool = Field(
        default=False,
        description='False for single-region foamRun -solver urbanMicroclimate; '
        'True for multi-region HAM or foamMultiRun CHT cases.'
    )

    water_surface: WaterSurfaceProperties = Field(
        default_factory=WaterSurfaceProperties,
        description='Settings for constant/waterSurfaceProperties.'
    )

    grass: GrassProperties = Field(
        default_factory=GrassProperties,
        description='Settings for constant/grassProperties.'
    )

    soil_material: SoilMaterialProperties = Field(
        default_factory=SoilMaterialProperties,
        description='Settings for constant/soilMaterialProperties.'
    )

    solar_load: SolarLoadProperties = Field(
        default_factory=SolarLoadProperties,
        description='Settings for constant/solarLoadProperties.'
    )

    vegetation: VegetationProperties = Field(
        default_factory=VegetationProperties,
        description='Settings for constant/vegetationProperties.'
    )

    wind_rose: Union[WindRoseSettings, None] = Field(
        default=None,
        description='Optional multi-direction wind rose orchestration settings.'
    )

    weather: Union[UMCFWeatherConfig, None] = Field(
        default=None,
        description='Optional hourly UMCF meteorological forcing (EPW, hourly overrides, or Zurich reference).'
    )

    ham: Union[HAMCouplingSettings, None] = Field(
        default=None,
        description='Optional coupled porous HAM solid regions and bfUrbanHAM controls.'
    )

    ham_set: Union[HAMSet, None] = Field(
        default=None,
        description='Optional model-level default HAM construction set applied to exterior buildings and ground.'
    )

    humidity_reference_patch: Union[str, None] = Field(
        default=None, pattern=OPENFOAM_ID_PATTERN,
        description='Uniform fixed-value inlet used for steady humidity differences.'
    )
    initial_humidity_ratio: float = Field(
        default=0.008,
        ge=0.0,
        le=1.0,
        description='Initial internal air specific humidity w [kg_v/kg_a].'
    )

    ambient_temperature_schedule: Union[List[Tuple[float, float]], None] = Field(
        default=None,
        description='Optional (time [s], T_ambient [K]) table for 0/Tambient.'
    )

    ambient_humidity_schedule: Union[List[Tuple[float, float]], None] = Field(
        default=None,
        description='Optional (time [s], w_ambient [kg_v/kg_a]) table for 0/wambient.'
    )

    epw_file: Union[str, None] = Field(
        default=None,
        description='Optional EPW weather file path for diurnal microclimate forcing.'
    )


class UMCFSurfaceProperties(NoExtraBaseModel):
    """Surface-level UMCF extension properties (BoundarySurface.properties.umcf)."""

    type: Literal['UMCFSurfaceProperties'] = 'UMCFSurfaceProperties'

    land_cover: Literal['building', 'pavement', 'soil', 'grass', 'water', 'vegetation'] = Field(
        default='building',
        description='Urban microclimate land-cover classification.'
    )

    albedo: float = Field(default=0.3, ge=0.0, le=1.0, description='Shortwave surface albedo.')
    emissivity: float = Field(default=0.9, ge=0.0, le=1.0, description='Longwave thermal emissivity.')
    solar_flux_w_m2: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Optional mapped incident shortwave solar irradiance [W/m2].'
    )
    ham_material: Union[HAMMaterialProperties, None] = Field(
        default=None,
        description='Optional HAM solid material properties for multi-region coupling.'
    )
    ham_construction: Union[HAMConstruction, None] = Field(
        default=None,
        description='Optional multi-layer HAM construction overriding room/model HAMSet on this surface.'
    )


class UMCFZoneProperties(NoExtraBaseModel):
    """Zone-level UMCF extension properties (Zone.properties.umcf)."""

    type: Literal['UMCFZoneProperties'] = 'UMCFZoneProperties'

    zone_kind: Literal['air', 'solid', 'vegetation', 'water'] = Field(
        default='vegetation',
        description='Physical role of the zone in UMCF.'
    )

    leaf_area_density: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Volumetric Leaf Area Density LAD [m2/m3] for tree canopy cellZones.'
    )

    drag_coefficient: float = Field(
        default=0.2,
        ge=0.0,
        description='Aerodynamic canopy drag coefficient Cd.'
    )

    stomatal_resistance: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Minimum stomatal resistance rs [s/m] for transpiration.'
    )

    ham_material: Union[HAMMaterialProperties, None] = Field(
        default=None,
        description='Optional HAM solid material properties for solid zones.'
    )

    ham_set: Union[HAMSet, None] = Field(
        default=None,
        description='Optional zone/room-level HAM construction set overriding model-level defaults.'
    )

    indoor_temp_k: Union[float, None] = Field(
        default=None,
        gt=0.0,
        description='Optional interior air temperature [K] for building rooms coupled to exterior HAM walls.'
    )
