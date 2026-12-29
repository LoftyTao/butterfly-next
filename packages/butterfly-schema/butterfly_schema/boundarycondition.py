"""Physics-level CFD boundary condition schemas."""
from typing import Annotated, List, Literal, Union
from pydantic import Field, model_validator

from ._base import OPENFOAM_ID_PATTERN, NoExtraBaseModel
from .geometry import Vector3D


class WallBC(NoExtraBaseModel):
    """Wall boundary condition (no-slip or slip, roughness, optional thermal)."""

    type: Literal['WallBC'] = 'WallBC'

    no_slip: bool = Field(
        default=True,
        description='True for no-slip wall (U=0), False for slip wall.'
    )

    roughness_z0: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Aerodynamic roughness length z0 [m] for atmospheric rough walls '
        '(atmNutkWallFunction).'
    )

    roughness_ks: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Nikuradse equivalent sand-grain roughness height Ks [m] '
        '(nutkRoughWallFunction).'
    )

    roughness_cs: float = Field(
        default=0.5,
        gt=0.0,
        le=1.0,
        description='Roughness constant Cs for sand-grain wall functions.'
    )

    temperature_k: Union[float, None] = Field(
        default=None,
        gt=0.0,
        description='Optional fixed wall surface temperature [K].'
    )

    heat_flux_w_m2: Union[float, None] = Field(
        default=None,
        description='Optional fixed wall heat flux [W/m2] (positive into fluid).'
    )

    emissivity: float = Field(
        default=0.9,
        ge=0.0,
        le=1.0,
        description='Longwave thermal emissivity (0-1).'
    )

    solar_absorptance: float = Field(
        default=0.7,
        ge=0.0,
        le=1.0,
        description='Shortwave solar absorptance (0-1).'
    )


class VelocityProfile(NoExtraBaseModel):
    type: Literal['VelocityProfile'] = 'VelocityProfile'
    direction: Vector3D
    origin: float = Field(0, allow_inf_nan=False)
    factors: List[Annotated[float, Field(allow_inf_nan=False)]] = Field(min_length=1)
    positions: Union[List[Annotated[float, Field(allow_inf_nan=False)]], None] = None

    @model_validator(mode='after')
    def check_profile(self):
        pts = self.positions
        if not any((self.direction.x, self.direction.y, self.direction.z)):
            raise ValueError('Profile direction cannot be zero.')
        if pts is not None and (len(pts) < 2 or len(pts) != len(self.factors)
                                or any(a >= b for a, b in zip(pts, pts[1:]))):
            raise ValueError('Profile positions must be increasing and match the factors.')
        return self


class VelocityInletBC(NoExtraBaseModel):
    """Fixed velocity inlet boundary condition."""

    type: Literal['VelocityInletBC'] = 'VelocityInletBC'
    profile: Union[VelocityProfile, None] = None

    velocity: Vector3D = Field(
        default_factory=lambda: Vector3D(x=1.0, y=0.0, z=0.0),
        description='Inlet velocity vector [m/s].'
    )

    temperature_k: float = Field(
        default=293.15,
        gt=0.0,
        description='Inlet air temperature [K].'
    )

    turbulence_intensity: float = Field(
        default=0.05,
        ge=0.0,
        le=1.0,
        description='Inlet turbulence intensity fraction (e.g. 0.05 for 5%).'
    )

    mixing_length: float = Field(
        default=0.1,
        gt=0.0,
        description='Turbulent mixing length scale [m].'
    )

    humidity_ratio: Union[float, None] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description='Optional inlet specific humidity w [kg_v/kg_a].'
    )

    co2_ppm: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Optional inlet CO2 concentration [ppm].'
    )


class ABLInletBC(NoExtraBaseModel):
    """Atmospheric Boundary Layer (ABL) logarithmic inlet profile."""

    type: Literal['ABLInletBC'] = 'ABLInletBC'

    reference_velocity: float = Field(
        default=5.0,
        gt=0.0,
        description='Reference wind speed Uref [m/s] at reference_height.'
    )

    reference_height: float = Field(
        default=10.0,
        gt=0.0,
        description='Reference height Zref [m] above ground.'
    )

    roughness_z0: float = Field(
        default=0.1,
        gt=0.0,
        description='Aerodynamic surface roughness length z0 [m].'
    )

    ground_z: float = Field(
        default=0.0,
        description='Ground elevation zGround [m].'
    )

    flow_direction: Vector3D = Field(
        default_factory=lambda: Vector3D(x=1.0, y=0.0, z=0.0),
        description='Unit wind flow direction vector (direction wind blows toward).'
    )

    z_direction: Vector3D = Field(
        default_factory=lambda: Vector3D(x=0.0, y=0.0, z=1.0),
        description='Vertical upward unit vector.'
    )

    temperature_k: float = Field(
        default=293.15,
        gt=0.0,
        description='Ambient inlet air temperature [K].'
    )

    c1: float = Field(
        default=0.0,
        description='Yang et al. ABL TKE coefficient C1 (0.0 for Richards & Hoxey).'
    )

    c2: float = Field(
        default=1.0,
        description='Yang et al. ABL TKE coefficient C2 (1.0 for Richards & Hoxey).'
    )

    humidity_ratio: Union[float, None] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description='Optional ambient specific humidity w [kg_v/kg_a].'
    )

    co2_ppm: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Optional ambient CO2 concentration [ppm].'
    )


class PressureOutletBC(NoExtraBaseModel):
    """Fixed gauge pressure outlet boundary condition."""

    type: Literal['PressureOutletBC'] = 'PressureOutletBC'

    gauge_pressure: float = Field(
        default=0.0,
        description='Fixed gauge static pressure [Pa or m2/s2 for incompressible].'
    )

    temperature_k: float = Field(
        default=293.15,
        gt=0.0,
        description='Backflow ambient temperature [K].'
    )

    backflow_prevention: bool = Field(
        default=True,
        description='Use inletOutlet on U/scalars to stabilize reverse flow at outlet.'
    )

    humidity_ratio: Union[float, None] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description='Optional backflow specific humidity w [kg_v/kg_a].'
    )

    co2_ppm: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Optional backflow CO2 concentration [ppm].'
    )


class OpeningBC(NoExtraBaseModel):
    """Bi-directional natural ventilation / pressure opening boundary condition."""

    type: Literal['OpeningBC'] = 'OpeningBC'

    total_pressure: float = Field(
        default=0.0,
        description='Total pressure p0 [Pa or m2/s2] at the opening.'
    )

    ambient_temperature_k: float = Field(
        default=293.15,
        gt=0.0,
        description='Ambient temperature [K] for inflow through the opening.'
    )

    discharge_coefficient: Union[float, None] = Field(
        default=None,
        gt=0.0,
        le=1.0,
        description='Optional opening discharge coefficient Cd (typically 0.6-0.65).'
    )

    humidity_ratio: Union[float, None] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description='Optional ambient specific humidity w [kg_v/kg_a].'
    )

    co2_ppm: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Optional ambient inflow CO2 concentration [ppm].'
    )


class SymmetryBC(NoExtraBaseModel):
    """Symmetry or symmetryPlane boundary condition."""

    type: Literal['SymmetryBC'] = 'SymmetryBC'

    planar: bool = Field(
        default=True,
        description='If True, emit OpenFOAM symmetryPlane instead of symmetry.'
    )


class EmptyBC(NoExtraBaseModel):
    """Empty boundary condition for 2D OpenFOAM cases."""

    type: Literal['EmptyBC'] = 'EmptyBC'


class CoupledThermalBC(NoExtraBaseModel):
    """Coupled thermal / multi-region interface boundary condition."""

    type: Literal['CoupledThermalBC'] = 'CoupledThermalBC'

    neighbor_region: str = Field(
        default='solid',
        min_length=1,
        description='Coupled neighbor region name (e.g. solid).'
    )

    thermal_resistance: float = Field(
        default=0.0,
        ge=0.0,
        description='Interface thermal contact resistance [m2*K/W].'
    )

    heat_transfer_coefficient: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Optional convective heat transfer coefficient h [W/(m2*K)].'
    )

    ambient_temperature_k: Union[float, None] = Field(
        default=None,
        gt=0.0,
        description='Optional exterior/interior reference temperature [K].'
    )

    emissivity: float = Field(
        default=0.9,
        ge=0.0,
        le=1.0,
        description='Longwave thermal emissivity (0-1).'
    )

    solar_absorptance: float = Field(
        default=0.7,
        ge=0.0,
        le=1.0,
        description='Shortwave solar absorptance (0-1).'
    )

    moisture_coupled: bool = Field(
        default=False,
        description='True if coupled to a porous solid HAM moisture/heat region.'
    )


class HumanRespirationBC(NoExtraBaseModel):
    """Occupant mouth/nose respiration boundary condition (Persily & De Jonge 2017)."""

    type: Literal['HumanRespirationBC'] = 'HumanRespirationBC'

    co2_ppm: float = Field(
        default=38000.0,
        ge=0.0,
        description='Exhaled CO2 concentration [ppm].'
    )

    breathing_rate_l_min: float = Field(
        default=8.0,
        gt=0.0,
        description='Pulmonary minute ventilation breathing rate [L/min].'
    )

    exhale_temp_k: float = Field(
        default=307.15,
        gt=0.0,
        description='Exhaled air temperature [K] (default 34 C).'
    )

    mouth_area_m2: float = Field(
        default=0.0002,
        gt=0.0,
        description='Effective mouth/nostril opening area [m2].'
    )

    direction: Vector3D = Field(
        default_factory=lambda: Vector3D(x=1.0, y=0.0, z=0.0),
        description='Unit exhalation jet direction vector.'
    )

    breathing_frequency_hz: float = Field(
        default=0.25,
        gt=0.0,
        description='Breathing cycle frequency [Hz] (default 0.25 Hz = 15 bpm).'
    )

    transient_sinusoidal: bool = Field(
        default=False,
        description='If True, emit transient sinusoidal codedFixedValue breathing cycle on U.'
    )

    activity_met: float = Field(
        default=1.2,
        gt=0.0,
        description='Occupant metabolic activity level [met].'
    )

    body_heat_flux_w_m2: Union[float, None] = Field(
        default=None,
        ge=0.0,
        description='Optional occupant sensible body surface heat flux [W/m2].'
    )


class RecirculationBC(NoExtraBaseModel):
    """Paired split-AC / fan recirculation boundary condition (Carbonfly design)."""

    type: Literal['RecirculationBC'] = 'RecirculationBC'

    pair_patch: str = Field(
        default='recirc_pair',
        pattern=OPENFOAM_ID_PATTERN,
        min_length=1,
        max_length=64,
        description='OpenFOAM-safe identifier of paired return/supply patch.'
    )

    role: Literal['supply', 'return'] = Field(
        default='supply',
        description='Recirculation terminal role ("supply" or "return").'
    )

    flow_rate_m3_s: float = Field(
        default=0.15,
        gt=0.0,
        description='Recirculated volumetric airflow rate [m3/s].'
    )

    area_m2: float = Field(
        default=0.1,
        gt=0.0,
        description='Effective supply/return grille free area [m2].'
    )

    direction: Vector3D = Field(
        default_factory=lambda: Vector3D(x=0.0, y=0.0, z=-1.0),
        description='Unit supply jet direction vector.'
    )

    delta_temp_k: float = Field(
        default=-6.0,
        description='Supply-minus-return temperature offset [K] (negative for cooling).'
    )

    filtration_efficiency: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description='Fractional scalar/CO2 removal efficiency in [0, 1].'
    )

    turbulence_intensity: float = Field(
        default=0.08,
        ge=0.0,
        le=1.0,
        description='Supply jet turbulence intensity fraction in [0, 1].'
    )


BoundaryConditionUnion = Annotated[
    Union[
        WallBC,
        VelocityInletBC,
        ABLInletBC,
        PressureOutletBC,
        OpeningBC,
        SymmetryBC,
        EmptyBC,
        CoupledThermalBC,
        HumanRespirationBC,
        RecirculationBC,
    ],
    Field(discriminator='type')
]
