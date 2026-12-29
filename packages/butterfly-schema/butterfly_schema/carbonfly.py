"""Pydantic v2 schemas for Carbonfly indoor CO2 dispersion, radiation, and IAQ/comfort."""
from enum import Enum
from typing import List, Literal, Union
from pydantic import Field

from ._base import NoExtraBaseModel
from .geometry import FloatTuple3


class CarbonflySimulationMode(str, Enum):
    """Time integration mode for Carbonfly CFD simulations."""

    steady = 'steady'
    transient = 'transient'


class CarbonflySolverMode(str, Enum):
    """Species transport solver formulation for CO2 dispersion."""

    multicomponent = 'multicomponent'
    passive_scalar = 'passive_scalar'


class CarbonflyTurbulenceModel(str, Enum):
    """Supported RANS / laminar turbulence models for Carbonfly."""

    rng_k_epsilon = 'RNGkEpsilon'
    k_epsilon = 'kEpsilon'
    k_omega_sst = 'kOmegaSST'
    laminar = 'laminar'


class CarbonflyRadiationModel(str, Enum):
    """Supported thermal radiation models for Carbonfly."""

    p1 = 'P1'
    none = 'none'


class CarbonflySurfaceRole(str, Enum):
    """Physical role of a boundary patch in a Carbonfly indoor CFD model."""

    wall = 'wall'
    body = 'body'
    mouth = 'mouth'
    inlet = 'inlet'
    outlet = 'outlet'
    dynamic_window = 'dynamic_window'
    recirc_supply = 'recirc_supply'
    recirc_return = 'recirc_return'
    fan_supply = 'fan_supply'
    fan_return = 'fan_return'


class IAQStandard(str, Enum):
    """Indoor Air Quality (IAQ) CO2 assessment standard."""

    en = 'EN'
    lehb = 'LEHB'
    ss = 'SS'
    hk = 'HK'
    uba = 'UBA'
    dosh = 'DOSH'
    nbr = 'NBR'


class ManikinActivity(str, Enum):
    """Occupant physical activity level for breathing rate estimation."""

    light = 'light'
    medium = 'medium'
    heavy = 'heavy'


class OccupantPosition(str, Enum):
    """Occupant posture / position for thermal comfort evaluation."""

    sitting = 'sitting'
    standing = 'standing'
    sleeping = 'sleeping'


class CarbonflyRadiationSettings(NoExtraBaseModel):
    """Thermal radiation settings for Carbonfly simulations."""

    type: Literal['CarbonflyRadiationSettings'] = 'CarbonflyRadiationSettings'

    enabled: bool = Field(
        default=True,
        description='Enable thermal radiation coupling.'
    )

    model: CarbonflyRadiationModel = Field(
        default=CarbonflyRadiationModel.p1,
        description='Thermal radiation model (P1 or none).'
    )

    emissivity: float = Field(
        default=0.98,
        ge=0.0,
        le=1.0,
        description='Default surface radiative emissivity (0-1).'
    )

    absorptivity: float = Field(
        default=0.98,
        ge=0.0,
        le=1.0,
        description='Default surface radiative absorptivity (0-1).'
    )

    solver_freq: int = Field(
        default=1,
        ge=1,
        description='Radiation solver update frequency in iterations/time steps.'
    )


class ManikinSpec(NoExtraBaseModel):
    """Parametric thermal and respiratory specification for a human manikin."""

    type: Literal['ManikinSpec'] = 'ManikinSpec'

    identifier: str = Field(
        ...,
        min_length=1,
        max_length=100,
        pattern=r'^[A-Za-z_][A-Za-z0-9_.-]*$',
        description='Unique identifier for the manikin.'
    )

    base_point: FloatTuple3 = Field(
        default_factory=lambda: [0.0, 0.0, 0.0],
        description='Base anchor point [x, y, z] in meters.'
    )

    width: float = Field(
        default=0.4,
        gt=0.0,
        description='Manikin shoulder width [m].'
    )

    height: float = Field(
        default=1.7,
        gt=0.0,
        description='Manikin total height [m].'
    )

    stv_height: float = Field(
        default=0.17,
        gt=0.0,
        description='Sampling/breathing zone vertical offset (STV height) [m].'
    )

    activity: ManikinActivity = Field(
        default=ManikinActivity.light,
        description='Occupant activity level (light, medium, heavy).'
    )

    breathing_flow_rate_l_min: float = Field(
        default=7.2,
        gt=0.0,
        description='Minute ventilation / breathing flow rate [L/min].'
    )

    mouth_scaling: float = Field(
        default=4.0,
        ge=1.0,
        le=10.0,
        description='Mouth opening geometric scaling factor (1-10).'
    )

    angle_deg: float = Field(
        default=0.0,
        description='Manikin facing azimuth angle [deg].'
    )

    body_temperature_k: float = Field(
        default=307.15,
        gt=0.0,
        description='Manikin body surface temperature [K].'
    )

    exhale_temperature_k: float = Field(
        default=309.15,
        gt=0.0,
        description='Exhaled air temperature [K].'
    )

    exhale_co2_ppm: float = Field(
        default=38000.0,
        gt=0.0,
        description='Exhaled air CO2 concentration [ppm].'
    )

    transient_sinusoidal: bool = Field(
        default=False,
        description='Use sinusoidal breathing cycle for transient runs.'
    )

    breathing_freq_bpm: float = Field(
        default=15.0,
        gt=0.0,
        description='Breathing frequency [breaths/min].'
    )


class CarbonflyModelProperties(NoExtraBaseModel):
    """Model-level Carbonfly extension properties (Model.properties.carbonfly)."""

    type: Literal['CarbonflyModelProperties'] = 'CarbonflyModelProperties'

    simulation_mode: CarbonflySimulationMode = Field(
        default=CarbonflySimulationMode.steady,
        description='Steady-state or transient simulation mode.'
    )

    solver_mode: CarbonflySolverMode = Field(
        default=CarbonflySolverMode.multicomponent,
        description='CO2 transport formulation (multicomponent or passive_scalar).'
    )

    ambient_co2_ppm: float = Field(
        default=400.0,
        gt=0.0,
        description='Ambient / initial indoor CO2 concentration [ppm].'
    )

    ambient_temperature_k: float = Field(
        default=295.15,
        gt=0.0,
        description='Ambient / initial indoor air temperature [K].'
    )

    reference_pressure_pa: float = Field(
        default=100000.0,
        gt=0.0,
        description='Reference thermodynamic pressure [Pa].'
    )

    mass_fraction_conversion: bool = Field(
        default=True,
        description='Convert CO2 concentrations between ppm and mass fraction.'
    )

    turbulence_model: CarbonflyTurbulenceModel = Field(
        default=CarbonflyTurbulenceModel.rng_k_epsilon,
        description='Turbulence closure model.'
    )

    prandtl_number_t: float = Field(
        default=0.85,
        gt=0.0,
        description='Turbulent Prandtl number Pr_t.'
    )

    schmidt_number_t: float = Field(
        default=0.7,
        gt=0.0,
        description='Turbulent Schmidt number Sc_t.'
    )

    use_native_mapped_bcs: bool = Field(
        default=True,
        description='Use native OpenFOAM mapped boundary conditions for recirculation.'
    )

    end_time: float = Field(
        default=1000.0,
        gt=0.0,
        description='Simulation end time [s] or max iterations for steady runs.'
    )

    delta_t: float = Field(
        default=1.0,
        gt=0.0,
        description='Initial time step size [s] or steady pseudo-time step.'
    )

    write_interval: float = Field(
        default=100.0,
        gt=0.0,
        description='Field output write interval.'
    )

    max_co: float = Field(
        default=1.0,
        gt=0.0,
        description='Maximum Courant number for adjustable transient time stepping.'
    )

    max_delta_t: float = Field(
        default=0.2,
        gt=0.0,
        description='Maximum allowed transient time step [s].'
    )

    radiation: CarbonflyRadiationSettings = Field(
        default_factory=CarbonflyRadiationSettings,
        description='Thermal radiation configuration.'
    )

    manikins: List[ManikinSpec] = Field(
        default_factory=list,
        description='List of thermal/respiratory occupant manikin specifications.'
    )


class CarbonflySurfaceProperties(NoExtraBaseModel):
    """Surface-level Carbonfly extension properties (BoundarySurface.properties.carbonfly)."""

    type: Literal['CarbonflySurfaceProperties'] = 'CarbonflySurfaceProperties'

    role: CarbonflySurfaceRole = Field(
        default=CarbonflySurfaceRole.wall,
        description='Carbonfly physical role of this boundary surface.'
    )

    emissivity: float = Field(
        default=0.98,
        ge=0.0,
        le=1.0,
        description='Surface thermal radiative emissivity (0-1).'
    )

    convective_h: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Optional external convective heat transfer coefficient [W/(m2*K)].'
    )

    ambient_temperature_k: Union[float, None] = Field(
        default=None,
        gt=0.0,
        description='Optional exterior/ambient temperature for convective wall BC [K].'
    )

    supply_temperature_k: Union[float, None] = Field(
        default=None,
        gt=0.0,
        description='Optional supply air temperature for inlet/recirculation/fan patches [K].'
    )

    pair_return_patch: Union[str, None] = Field(
        default=None,
        description='Optional paired return patch identifier for recirculation/fan supply.'
    )

    wind_pressure_pa: float = Field(
        default=0.0,
        description='Wind pressure offset for dynamic window openings [Pa].'
    )

    breathing_freq_bpm: Union[float, None] = Field(
        default=None,
        gt=0.0,
        description='Optional mouth patch breathing frequency [breaths/min].'
    )

    minute_ventilation_l_min: Union[float, None] = Field(
        default=None,
        gt=0.0,
        description='Optional mouth patch minute ventilation [L/min].'
    )

    mouth_scaling: Union[float, None] = Field(
        default=None,
        ge=1.0,
        le=10.0,
        description='Optional mouth patch area scaling factor (1-10).'
    )


class CarbonflyZoneProperties(NoExtraBaseModel):
    """Zone-level Carbonfly extension properties (Zone.properties.carbonfly)."""

    type: Literal['CarbonflyZoneProperties'] = 'CarbonflyZoneProperties'

    iaq_standard: IAQStandard = Field(
        default=IAQStandard.en,
        description='Indoor Air Quality evaluation standard.'
    )

    outdoor_co2_ppm: float = Field(
        default=400.0,
        gt=0.0,
        description='Outdoor reference CO2 concentration [ppm].'
    )

    occupant_count: int = Field(
        default=1,
        ge=0,
        description='Number of occupants in this zone.'
    )

    met: float = Field(
        default=1.2,
        gt=0.0,
        description='Occupant metabolic rate [met].'
    )

    clo: float = Field(
        default=0.5,
        ge=0.0,
        description='Occupant clothing insulation [clo].'
    )

    position: OccupantPosition = Field(
        default=OccupantPosition.sitting,
        description='Occupant posture/position (sitting, standing, sleeping).'
    )

    quilt_thickness_cm: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Optional bedding/quilt thickness for sleeping comfort [cm].'
    )
