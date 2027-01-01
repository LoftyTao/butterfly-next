"""Turbulence model and fluid property schemas."""
from enum import Enum
from typing import Annotated, Literal, Union
from pydantic import Field

from ._base import NoExtraBaseModel
from .geometry import Vector3D


class WallTreatment(str, Enum):
    """Near-wall turbulence treatment mode."""

    none = 'none'
    standard_wall_function = 'standard_wall_function'
    low_re = 'low_re'
    atm_rough_wall = 'atm_rough_wall'
    all_y_plus = 'all_y_plus'


class BuoyancyModel(str, Enum):
    """Buoyancy / density treatment model."""

    none = 'none'
    boussinesq = 'boussinesq'
    incompressible_perfect_gas = 'incompressiblePerfectGas'
    perfect_gas = 'perfectGas'


class Laminar(NoExtraBaseModel):
    """Laminar flow model (no turbulence closure)."""

    type: Literal['Laminar'] = 'Laminar'
    regime: Literal['laminar'] = 'laminar'
    model_name: Literal['laminar'] = 'laminar'
    wall_treatment: Union[str, None] = Field(
        default='none',
        description='Wall treatment ("none" for laminar flow).'
    )


class _LimitedRASModel(NoExtraBaseModel):
    nut_max_coeff: Union[float, None] = Field(
        default=None, gt=0, allow_inf_nan=False, strict=True,
        description='Optional Foundation v13 RAS coefficient used to bound epsilon or omega.'
    )


class KEpsilon(_LimitedRASModel):
    """Standard k-epsilon 2-equation RANS turbulence model."""

    type: Literal['KEpsilon'] = 'KEpsilon'
    regime: Literal['RAS'] = 'RAS'
    model_name: Literal['kEpsilon'] = 'kEpsilon'
    wall_treatment: str = Field(
        default='standard_wall_function',
        description='Near-wall function strategy.'
    )


class RNGKEpsilon(_LimitedRASModel):
    """RNG k-epsilon 2-equation RANS turbulence model (recommended for indoor HVAC)."""

    type: Literal['RNGKEpsilon'] = 'RNGKEpsilon'
    regime: Literal['RAS'] = 'RAS'
    model_name: Literal['RNGkEpsilon'] = 'RNGkEpsilon'
    wall_treatment: str = Field(
        default='standard_wall_function',
        description='Near-wall function strategy.'
    )


class RealizableKE(_LimitedRASModel):
    """Realizable k-epsilon RANS model (recommended for outdoor urban wind)."""

    type: Literal['RealizableKE'] = 'RealizableKE'
    regime: Literal['RAS'] = 'RAS'
    model_name: Literal['realizableKE'] = 'realizableKE'
    wall_treatment: str = Field(
        default='standard_wall_function',
        description='Near-wall function strategy.'
    )


class KOmegaSST(_LimitedRASModel):
    """Menter k-omega SST blended RANS turbulence model."""

    type: Literal['KOmegaSST'] = 'KOmegaSST'
    regime: Literal['RAS'] = 'RAS'
    model_name: Literal['kOmegaSST'] = 'kOmegaSST'
    wall_treatment: str = Field(
        default='all_y_plus',
        description='Near-wall function strategy.'
    )


class SpalartAllmaras(NoExtraBaseModel):
    """Spalart-Allmaras 1-equation RANS turbulence model."""

    type: Literal['SpalartAllmaras'] = 'SpalartAllmaras'
    regime: Literal['RAS'] = 'RAS'
    model_name: Literal['SpalartAllmaras'] = 'SpalartAllmaras'
    wall_treatment: str = Field(
        default='all_y_plus',
        description='Near-wall function strategy.'
    )


class WALE(NoExtraBaseModel):
    """Wall-Adapting Local Eddy-viscosity (WALE) LES sub-grid scale model."""

    type: Literal['WALE'] = 'WALE'
    regime: Literal['LES'] = 'LES'
    model_name: Literal['WALE'] = 'WALE'
    delta: str = Field(
        default='cubeRootVol',
        description='LES filter width delta model (e.g. cubeRootVol, vanDriest).'
    )
    wall_treatment: str = Field(
        default='all_y_plus',
        description='Near-wall function strategy.'
    )


TurbulenceModelUnion = Annotated[
    Union[
        Laminar,
        KEpsilon,
        RNGKEpsilon,
        RealizableKE,
        KOmegaSST,
        SpalartAllmaras,
        WALE,
    ],
    Field(discriminator='type')
]


class FluidProperties(NoExtraBaseModel):
    """Thermophysical and transport properties of the working fluid."""

    type: Literal['FluidProperties'] = 'FluidProperties'

    fluid_name: str = Field(
        default='air',
        min_length=1,
        description='Name of the fluid (default: air).'
    )

    density: float = Field(
        default=1.205,
        gt=0.0,
        description='Reference fluid density rho [kg/m3].'
    )

    kinematic_viscosity: float = Field(
        default=1.516e-5,
        gt=0.0,
        description='Kinematic viscosity nu [m2/s].'
    )

    dynamic_viscosity: float = Field(
        default=1.825e-5,
        gt=0.0,
        description='Dynamic viscosity mu [Pa*s].'
    )

    thermal_expansion_beta: float = Field(
        default=3.4e-3,
        ge=0.0,
        description='Volumetric thermal expansion coefficient beta [1/K].'
    )

    reference_temperature_k: float = Field(
        default=293.15,
        gt=0.0,
        description='Reference temperature TRef [K].'
    )

    reference_pressure: float = Field(
        default=101325.0,
        gt=0.0,
        description='Reference atmospheric pressure pRef [Pa].'
    )

    prandtl: float = Field(
        default=0.71,
        gt=0.0,
        description='Laminar Prandtl number Pr.'
    )

    turbulent_prandtl: float = Field(
        default=0.85,
        gt=0.0,
        description='Turbulent Prandtl number Prt.'
    )

    specific_heat_cp: float = Field(
        default=1005.0,
        gt=0.0,
        description='Specific heat capacity at constant pressure Cp [J/(kg*K)].'
    )

    molecular_weight: float = Field(
        default=28.97,
        gt=0.0,
        description='Molecular weight [g/mol].'
    )

    gravity: Vector3D = Field(
        default_factory=lambda: Vector3D(x=0.0, y=0.0, z=-9.81),
        description='Gravitational acceleration vector g [m/s2].'
    )

    buoyancy_model: BuoyancyModel = Field(
        default=BuoyancyModel.none,
        description='Buoyancy / compressibility equation-of-state model.'
    )
