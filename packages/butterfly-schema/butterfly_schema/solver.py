"""Solver settings and study recipe schemas."""
from enum import Enum
from typing import Annotated, Dict, List, Literal, Union
from pydantic import Field, model_validator

from ._base import NoExtraBaseModel, OPENFOAM_ID_PATTERN
from .geometry import FloatTuple3
from .turbulence import (
    BuoyancyModel,
    FluidProperties,
    KOmegaSST,
    RNGKEpsilon,
    RealizableKE,
    TurbulenceModelUnion,
)


CellZoneBox = Annotated[List[FloatTuple3], Field(min_length=2, max_length=2)]


class OpenFOAMDialect(str, Enum):
    """Supported OpenFOAM dictionary / CLI dialects."""

    foundation_v13 = 'foundation_v13'
    foundation_v12 = 'foundation_v12'
    esi_v2412 = 'esi_v2412'
    esi_v2406 = 'esi_v2406'


class SchemesPreset(str, Enum):
    """Numerical discretization preset for system/fvSchemes."""

    robust_first_order = 'robust_first_order'
    standard_second_order = 'standard_second_order'
    high_accuracy_les = 'high_accuracy_les'
    laminar_central = 'laminar_central'


class RegionSolver(str, Enum):
    """Supported OpenFOAM v13 foamMultiRun per-region solver modules."""

    fluid = 'fluid'
    solid = 'solid'
    urban_microclimate = 'urbanMicroclimate'
    multicomponent_fluid = 'multicomponentFluid'


class MultiRegionMeshingStrategy(str, Enum):
    """Multi-region mesh partitioning strategy."""

    create_zones = 'createZones'
    snappy_cell_zones = 'snappyCellZones'
    extrude_solid = 'extrudeSolid'


class SolidMaterial(NoExtraBaseModel):
    """Solid thermophysical material for OpenFOAM v13 heSolidThermo solid regions."""

    type: Literal['SolidMaterial'] = 'SolidMaterial'

    identifier: str = Field(
        ...,
        pattern=OPENFOAM_ID_PATTERN,
        min_length=1,
        max_length=64,
        description='OpenFOAM-safe solid material identifier.'
    )

    density: float = Field(
        default=2200.0,
        gt=0.0,
        description='Solid mass density rho [kg/m3].'
    )

    specific_heat: float = Field(
        default=900.0,
        gt=0.0,
        description='Solid specific heat capacity Cv [J/(kg*K)] for OpenFOAM v13 heSolidThermo.'
    )

    thermal_conductivity: float = Field(
        default=1.5,
        gt=0.0,
        description='Solid isotropic thermal conductivity kappa [W/(m*K)].'
    )

    mol_weight: float = Field(
        default=50.0,
        gt=0.0,
        description='Nominal molecular weight [kg/kmol] required by OpenFOAM specie thermo.'
    )

    emissivity: float = Field(
        default=0.9,
        ge=0.0,
        le=1.0,
        description='Thermal longwave surface emissivity (0-1).'
    )


class RegionSpec(NoExtraBaseModel):
    """Specification of a single fluid or solid region in OpenFOAM v13 foamMultiRun."""

    type: Literal['RegionSpec'] = 'RegionSpec'

    name: str = Field(
        ...,
        pattern=OPENFOAM_ID_PATTERN,
        min_length=1,
        max_length=64,
        description='OpenFOAM-safe region name (e.g. air, ground_solid, wall_solid).'
    )

    solver: RegionSolver = Field(
        ...,
        description='OpenFOAM v13 foamMultiRun region solver module.'
    )

    steady: Union[bool, None] = Field(
        default=None,
        description='Per-region steady-state override (None inherits SolverSettings.steady; '
        'True/False enables OpenFOAM v13 mixed steady/transient regions).'
    )

    solid_material: Union[SolidMaterial, None] = Field(
        default=None,
        description='Solid material thermophysical properties (used when solver is solid).'
    )

    initial_temperature_k: float = Field(
        default=293.15,
        gt=0.0,
        description='Initial uniform region temperature [K].'
    )

    cell_zone_box: Union[CellZoneBox, None] = Field(
        default=None,
        description='Optional axis-aligned [[xmin, ymin, zmin], [xmax, ymax, zmax]] box '
        'for system/createZonesDict.'
    )

    outer_temperature_k: Union[float, None] = Field(
        default=None,
        gt=0.0,
        description='Optional fixed temperature [K] on non-coupled outer faces of a solid '
        'region; None uses zeroGradient adiabatic.'
    )

    surface_heat_flux_w_m2: Union[float, None] = Field(
        default=None,
        description='Optional interface heat flux qs [W/m2] on coupledTemperature patches.'
    )

    thickness_layers: List[Annotated[float, Field(gt=0.0)]] = Field(
        default_factory=list,
        description='Optional thin-wall layer thicknesses [m] on coupledTemperature patches.'
    )

    kappa_layers: List[Annotated[float, Field(gt=0.0)]] = Field(
        default_factory=list,
        description='Optional thin-wall layer thermal conductivities [W/(m*K)] matching '
        'thickness_layers.'
    )
    residual_controls: Dict[
        Annotated[str, Field(pattern=OPENFOAM_ID_PATTERN)],
        Annotated[float, Field(gt=0, allow_inf_nan=False, strict=True)],
    ] = Field(default_factory=dict, description='Steady residual targets for this region.')

    @model_validator(mode='after')
    def check_box_and_layers(self) -> 'RegionSpec':
        if self.cell_zone_box is not None:
            min_pt, max_pt = self.cell_zone_box
            for axis_idx, axis_name in enumerate(('x', 'y', 'z')):
                if min_pt[axis_idx] > max_pt[axis_idx]:
                    raise ValueError(
                        f'RegionSpec cell_zone_box min {axis_name} ({min_pt[axis_idx]}) '
                        f'must be <= max {axis_name} ({max_pt[axis_idx]}).'
                    )
        if len(self.thickness_layers) != len(self.kappa_layers):
            raise ValueError(
                f'RegionSpec thickness_layers length ({len(self.thickness_layers)}) '
                f'must match kappa_layers length ({len(self.kappa_layers)}).'
            )
        return self


class MultiRegionSettings(NoExtraBaseModel):
    """Configuration for OpenFOAM v13 foamMultiRun multi-region CHT simulations."""

    type: Literal['MultiRegionSettings'] = 'MultiRegionSettings'

    regions: List[RegionSpec] = Field(
        ...,
        min_length=2,
        description='Ordered list of at least 2 regions with unique names.'
    )

    n_outer_correctors: int = Field(
        default=1,
        ge=1,
        description='Number of global multi-region outer corrector loops '
        '(1 => SIMPLE/PISO, >1 => PIMPLE).'
    )

    n_energy_correctors: int = Field(
        default=1,
        ge=1,
        description='Number of energy/temperature corrector loops per iteration.'
    )

    meshing_strategy: MultiRegionMeshingStrategy = Field(
        default=MultiRegionMeshingStrategy.create_zones,
        description='Multi-region mesh partitioning strategy.'
    )

    @model_validator(mode='after')
    def check_unique_region_names(self) -> 'MultiRegionSettings':
        seen = set()
        for reg in self.regions:
            if reg.name in seen:
                raise ValueError(
                    f'Duplicate region name in MultiRegionSettings: {reg.name!r}.'
                )
            seen.add(reg.name)
        return self


class ForceCoefficients(NoExtraBaseModel):
    type: Literal['ForceCoefficients'] = 'ForceCoefficients'
    patches: List[Annotated[str, Field(pattern=OPENFOAM_ID_PATTERN)]] = Field(min_length=1)
    velocity: FloatTuple3
    length: float = Field(gt=0, allow_inf_nan=False)
    area: float = Field(gt=0, allow_inf_nan=False)
    lift: FloatTuple3 = Field(default_factory=lambda: [0., 1., 0.])
    origin: FloatTuple3 = Field(default_factory=lambda: [0., 0., 0.])

    @model_validator(mode='after')
    def validate_axes(self):
        import math
        u, v = self.velocity, self.lift
        m = math.hypot(*u) * math.hypot(*v)
        if (not math.isfinite(m) or not m or abs(sum(a*b for a, b in zip(u, v))) > 1.e-6*m
                or not all(math.isfinite(x) for x in self.origin)):
            raise ValueError('Expected orthogonal finite nonzero axes and a finite centre.')
        if len(set(self.patches)) != len(self.patches):
            raise ValueError('Force patch names must be distinct.')
        return self


class SolverSettings(NoExtraBaseModel):
    """Numerical solver configuration (controlDict, fvSchemes, fvSolution, turbulence, fluid)."""

    type: Literal['SolverSettings'] = 'SolverSettings'
    force_coefficients: Union[ForceCoefficients, None] = None
    purge_write: int = Field(default=0, ge=0, le=10000000)

    solver: str = Field(
        default='incompressibleFluid',
        min_length=1,
        description='OpenFOAM solver module or executable name (e.g. incompressibleFluid, '
        'fluid, simpleFoam, buoyantSimpleFoam, buoyantBoussinesqSimpleFoam, '
        'pimpleFoam, urbanMicroclimate, bfUrbanHAM, foamMultiRun).'
    )

    dialect: OpenFOAMDialect = Field(
        default=OpenFOAMDialect.foundation_v13,
        description='Target OpenFOAM dialect.'
    )

    steady: bool = Field(
        default=True,
        description='True for steady-state SIMPLE, False for transient PIMPLE.'
    )

    end_time: float = Field(
        default=1000.0,
        gt=0.0,
        description='End iteration count (steady) or end simulation time [s] (transient).'
    )

    delta_t: float = Field(
        default=1.0,
        gt=0.0,
        description='Iteration step (1.0 for steady) or time step [s] (transient).'
    )

    write_interval: float = Field(
        default=100.0,
        gt=0.0,
        description='Result write interval (iterations or seconds).'
    )

    turbulence_model: TurbulenceModelUnion = Field(
        default_factory=KOmegaSST,
        description='Turbulence closure model.'
    )

    fluid_properties: FluidProperties = Field(
        default_factory=FluidProperties,
        description='Working fluid thermophysical and transport properties.'
    )

    residual_controls: Dict[str, float] = Field(
        default_factory=lambda: {'p': 1e-4, 'U': 1e-4, 'k': 1e-4, 'omega': 1e-4},
        description='Convergence residual targets per field.'
    )
    linear_tolerance: Union[float, None] = Field(
        default=None, gt=0, allow_inf_nan=False, strict=True,
        description='Optional absolute tolerance for the linear equation solvers.'
    )

    relaxation_factors: Dict[str, float] = Field(
        default_factory=lambda: {'p': 0.3, 'U': 0.7, 'k': 0.7, 'omega': 0.7},
        description='Under-relaxation factors for fields/equations.'
    )

    n_non_orthogonal_correctors: int = Field(
        default=1,
        ge=0,
        le=10,
        description='Number of non-orthogonal pressure corrector loops.'
    )

    init_with_potential_foam: bool = Field(
        default=False,
        description='Run potentialFoam prior to main solver for flow-field initialization.'
    )

    schemes_preset: SchemesPreset = Field(
        default=SchemesPreset.standard_second_order,
        description='Discretization schemes accuracy/stability preset.'
    )

    n_processors: int = Field(
        default=1,
        ge=1,
        description='Number of MPI processors for parallel solving.'
    )

    co2_transport: bool = Field(
        default=False,
        description='Enable passive scalar CO2 dispersion transport (Carbonfly indoor IAQ).'
    )

    ambient_co2_ppm: float = Field(
        default=420.0,
        ge=0.0,
        description='Outdoor / initial internal CO2 concentration [ppm].'
    )

    co2_diffusivity: float = Field(
        default=1.6e-5,
        gt=0.0,
        description='Molecular diffusivity of CO2 in air [m2/s].'
    )

    multi_region: Union[MultiRegionSettings, None] = Field(
        default=None,
        description='Optional OpenFOAM v13 foamMultiRun multi-region coupling configuration.'
    )


class OutdoorWindRecipe(NoExtraBaseModel):
    """Preset recipe for steady isothermal outdoor pedestrian wind CFD studies."""

    type: Literal['OutdoorWindRecipe'] = 'OutdoorWindRecipe'

    wind_speed: float = Field(
        default=5.0,
        gt=0.0,
        description='Reference wind speed Uref [m/s] at reference_height.'
    )

    wind_direction_deg: float = Field(
        default=270.0,
        ge=0.0,
        le=360.0,
        description='Meteorological wind direction [deg] clockwise from North (0=N, 270=W).'
    )

    reference_height: float = Field(
        default=10.0,
        gt=0.0,
        description='Reference meteorological measurement height [m].'
    )

    roughness_z0: float = Field(
        default=0.1,
        gt=0.0,
        description='Terrain aerodynamic roughness length z0 [m].'
    )

    turbulence_model: TurbulenceModelUnion = Field(
        default_factory=lambda: RealizableKE(wall_treatment='atm_rough_wall'),
        description='Turbulence closure model for outdoor wind.'
    )

    end_time: float = Field(
        default=1000.0,
        gt=0.0,
        description='Maximum steady-state iterations.'
    )

    init_with_potential_foam: bool = Field(
        default=True,
        description='Initialize flow field with potentialFoam.'
    )
    momentum_relaxation: float = Field(
        default=0.7, ge=0.01, le=1.0, strict=True,
        description='Under-relaxation of the steady momentum equation.'
    )

    dialect: OpenFOAMDialect = Field(
        default=OpenFOAMDialect.foundation_v13,
        description='Target OpenFOAM dialect.'
    )

    n_processors: int = Field(
        default=1,
        ge=1,
        description='Number of MPI processors.'
    )


class IndoorAirflowRecipe(NoExtraBaseModel):
    """Preset recipe for steady isothermal indoor ventilation / HVAC airflow studies."""

    type: Literal['IndoorAirflowRecipe'] = 'IndoorAirflowRecipe'

    turbulence_model: TurbulenceModelUnion = Field(
        default_factory=RNGKEpsilon,
        description='Turbulence closure model for indoor airflow.'
    )

    end_time: float = Field(
        default=1000.0,
        gt=0.0,
        description='Maximum steady-state iterations.'
    )

    n_non_orthogonal_correctors: int = Field(
        default=1,
        ge=0,
        le=10,
        description='Number of non-orthogonal pressure corrector loops.'
    )

    dialect: OpenFOAMDialect = Field(
        default=OpenFOAMDialect.foundation_v13,
        description='Target OpenFOAM dialect.'
    )

    n_processors: int = Field(
        default=1,
        ge=1,
        description='Number of MPI processors.'
    )


class IndoorBuoyancyRecipe(NoExtraBaseModel):
    """Preset recipe for steady buoyant indoor thermal comfort / stack ventilation."""

    type: Literal['IndoorBuoyancyRecipe'] = 'IndoorBuoyancyRecipe'

    robust_numerics: bool = Field(
        default=False, strict=True,
        description='Use bounded upwind convection and stronger relaxation for buoyant flow.'
    )

    reference_temperature_k: float = Field(
        default=293.15,
        gt=0.0,
        description='Reference indoor air temperature [K].'
    )

    buoyancy_model: BuoyancyModel = Field(
        default=BuoyancyModel.incompressible_perfect_gas,
        description='Buoyancy equation of state (boussinesq, incompressiblePerfectGas, perfectGas).'
    )

    turbulence_model: TurbulenceModelUnion = Field(
        default_factory=RNGKEpsilon,
        description='Turbulence closure model for indoor buoyant flow.'
    )

    end_time: float = Field(
        default=1500.0,
        gt=0.0,
        description='Maximum steady-state iterations.'
    )

    n_non_orthogonal_correctors: int = Field(
        default=1,
        ge=0,
        le=10,
        description='Number of non-orthogonal pressure corrector loops.'
    )

    dialect: OpenFOAMDialect = Field(
        default=OpenFOAMDialect.foundation_v13,
        description='Target OpenFOAM dialect.'
    )

    n_processors: int = Field(
        default=1,
        ge=1,
        description='Number of MPI processors.'
    )


class IndoorCO2Recipe(NoExtraBaseModel):
    """Preset recipe for indoor CO2 dispersion & ventilation (Carbonfly design)."""

    type: Literal['IndoorCO2Recipe'] = 'IndoorCO2Recipe'

    buoyant: bool = Field(
        default=True,
        description='True for buoyant thermal + CO2 CFD (OF13 fluid), False for isothermal '
        '(OF13 incompressibleFluid).'
    )

    steady: bool = Field(
        default=True,
        description='True for steady-state SIMPLE, False for transient PIMPLE.'
    )

    multicomponent: bool = Field(
        default=False,
        description='True to target OpenFOAM v13 multicomponentFluid with chemistry off.'
    )

    reference_temperature_k: float = Field(
        default=293.15,
        gt=0.0,
        description='Reference indoor air temperature [K].'
    )

    buoyancy_model: BuoyancyModel = Field(
        default=BuoyancyModel.incompressible_perfect_gas,
        description='Buoyancy equation of state when buoyant or multicomponent is True.'
    )

    ambient_co2_ppm: float = Field(
        default=420.0,
        ge=0.0,
        description='Outdoor / initial internal CO2 concentration [ppm].'
    )

    co2_diffusivity: float = Field(
        default=1.6e-5,
        gt=0.0,
        description='Molecular diffusivity of CO2 in air [m2/s].'
    )

    multi_region: Union[MultiRegionSettings, None] = Field(
        default=None,
        description='Optional OpenFOAM v13 foamMultiRun multi-region coupling configuration.'
    )

    turbulence_model: TurbulenceModelUnion = Field(
        default_factory=RNGKEpsilon,
        description='Turbulence closure model for indoor CO2 dispersion.'
    )

    end_time: float = Field(
        default=1500.0,
        gt=0.0,
        description='End iteration count (steady) or simulation end time [s] (transient).'
    )

    delta_t: float = Field(
        default=1.0,
        gt=0.0,
        description='Iteration step (1.0 for steady) or time step [s] (transient).'
    )

    write_interval: float = Field(
        default=300.0,
        gt=0.0,
        description='Result write interval (iterations or seconds).'
    )

    n_non_orthogonal_correctors: int = Field(
        default=1,
        ge=0,
        le=10,
        description='Number of non-orthogonal pressure corrector loops.'
    )

    dialect: OpenFOAMDialect = Field(
        default=OpenFOAMDialect.foundation_v13,
        description='Target OpenFOAM dialect.'
    )

    n_processors: int = Field(
        default=1,
        ge=1,
        description='Number of MPI processors.'
    )


RecipeUnion = Annotated[
    Union[
        OutdoorWindRecipe,
        IndoorAirflowRecipe,
        IndoorBuoyancyRecipe,
        IndoorCO2Recipe,
    ],
    Field(discriminator='type')
]
