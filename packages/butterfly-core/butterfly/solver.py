# coding: utf-8
"""Turbulence models, fluid properties, solver settings, and study recipe presets."""
from ladybug_geometry.geometry3d.pointvector import Vector3D

from ._lockable import lockable
from .config import VALID_DIALECTS
from .geometry import coerce_vector3d
from .typing import (
    INFPOS,
    float_in_range,
    float_positive,
    float_strictly_positive,
    int_in_range,
    is_text,
    valid_identifier,
)

WALL_TREATMENTS = ('standard_wall_function', 'all_y_plus', 'low_re', 'atm_rough_wall', 'none')
BUOYANCY_MODELS = ('none', 'boussinesq', 'incompressiblePerfectGas', 'perfectGas')
SCHEMES_PRESETS = ('robust_first_order', 'standard_second_order', 'high_accuracy_les',
                   'laminar_central')
SUPPORTED_SOLVERS = (
    'incompressibleFluid', 'fluid', 'isothermalFluid', 'multicomponentFluid',
    'urbanMicroclimate', 'bfUrbanHAM', 'foamMultiRun', 'simpleFoam', 'pimpleFoam',
    'buoyantBoussinesqSimpleFoam', 'buoyantSimpleFoam', 'buoyantPimpleFoam',
)
VALID_SOLVERS = SUPPORTED_SOLVERS
REGION_SOLVERS = ('fluid', 'solid', 'urbanMicroclimate', 'multicomponentFluid')
MESHING_STRATEGIES = ('createZones', 'snappyCellZones', 'extrudeSolid')


@lockable
class TurbulenceModel(object):
    """Abstract base class for CFD turbulence closure models."""
    __slots__ = ('_locked', '_wall_treatment')

    regime = 'RAS'
    model_name = ''

    def __init__(self, wall_treatment='standard_wall_function'):
        self._locked = False
        self.wall_treatment = wall_treatment

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or 'type' not in data:
            raise ValueError('TurbulenceModel dict must contain a "type" key.')
        t_type = data['type']
        t_cls = _TURB_REGISTRY.get(t_type)
        if t_cls is None:
            raise ValueError(
                'Unknown TurbulenceModel type {!r}. Supported: {}'.format(
                    t_type, ', '.join(sorted(_TURB_REGISTRY.keys()))
                )
            )
        return t_cls._from_dict_impl(data)

    @classmethod
    def _from_dict_impl(cls, data):
        return cls(wall_treatment=data.get('wall_treatment', 'standard_wall_function'))

    @property
    def wall_treatment(self):
        return self._wall_treatment

    @wall_treatment.setter
    def wall_treatment(self, value):
        if value not in WALL_TREATMENTS:
            raise ValueError(
                'Invalid wall_treatment {!r}. Choose from: {}'.format(
                    value, ', '.join(WALL_TREATMENTS)
                )
            )
        self._wall_treatment = value

    def to_dict(self):
        return {
            'type': self.__class__.__name__,
            'regime': self.regime,
            'model_name': self.model_name,
            'wall_treatment': self._wall_treatment,
        }

    def duplicate(self):
        return self.__class__._from_dict_impl(self.to_dict())

    def __eq__(self, other):
        return isinstance(other, self.__class__) and self.to_dict() == other.to_dict()

    def __ne__(self, other):
        return not self.__eq__(other)

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return '{}(regime={!r}, model={!r})'.format(
            self.__class__.__name__, self.regime, self.model_name
        )


@lockable
class Laminar(TurbulenceModel):
    """Laminar flow (no turbulence closure)."""
    __slots__ = ()
    regime = 'laminar'
    model_name = 'laminar'

    def __init__(self, wall_treatment='none'):
        super(Laminar, self).__init__(wall_treatment=wall_treatment)

    @classmethod
    def _from_dict_impl(cls, data):
        return cls(wall_treatment=data.get('wall_treatment', 'none'))


class _LimitedRASModel(TurbulenceModel):
    """Optional Foundation v13 limiter for epsilon or omega."""
    __slots__ = ('_nut_max_coeff',)
    _default_wall_treatment = 'standard_wall_function'

    def __init__(self, wall_treatment='standard_wall_function', nut_max_coeff=None):
        super(_LimitedRASModel, self).__init__(wall_treatment)
        self.nut_max_coeff = nut_max_coeff

    @property
    def nut_max_coeff(self):
        """RAS nutMaxCoeff, or None to retain OpenFOAM's default."""
        return self._nut_max_coeff

    @nut_max_coeff.setter
    def nut_max_coeff(self, value):
        self._nut_max_coeff = (
            None if value is None else float_strictly_positive(value, 'nut_max_coeff')
        )

    @classmethod
    def _from_dict_impl(cls, data):
        return cls(wall_treatment=data.get('wall_treatment', cls._default_wall_treatment),
                   nut_max_coeff=data.get('nut_max_coeff'))

    def to_dict(self):
        data = super(_LimitedRASModel, self).to_dict()
        if self._nut_max_coeff is not None:
            data['nut_max_coeff'] = self._nut_max_coeff
        return data


@lockable
class KEpsilon(_LimitedRASModel):
    """Standard k-epsilon 2-equation RANS turbulence model."""
    __slots__ = ()
    regime = 'RAS'
    model_name = 'kEpsilon'


@lockable
class RNGKEpsilon(_LimitedRASModel):
    """RNG k-epsilon RANS model (recommended for indoor HVAC & recirculating flows)."""
    __slots__ = ()
    regime = 'RAS'
    model_name = 'RNGkEpsilon'


@lockable
class RealizableKE(_LimitedRASModel):
    """Realizable k-epsilon RANS model (recommended for outdoor urban wind flows)."""
    __slots__ = ()
    regime = 'RAS'
    model_name = 'realizableKE'


@lockable
class KOmegaSST(_LimitedRASModel):
    """Menter k-omega SST blended RANS model (default general-purpose & UMCF model)."""
    __slots__ = ()
    regime = 'RAS'
    model_name = 'kOmegaSST'

    _default_wall_treatment = 'all_y_plus'

    def __init__(self, wall_treatment='all_y_plus', nut_max_coeff=None):
        super(KOmegaSST, self).__init__(wall_treatment, nut_max_coeff)


@lockable
class SpalartAllmaras(TurbulenceModel):
    """Spalart-Allmaras 1-equation RANS model."""
    __slots__ = ()
    regime = 'RAS'
    model_name = 'SpalartAllmaras'

    def __init__(self, wall_treatment='all_y_plus'):
        super(SpalartAllmaras, self).__init__(wall_treatment=wall_treatment)

    @classmethod
    def _from_dict_impl(cls, data):
        return cls(wall_treatment=data.get('wall_treatment', 'all_y_plus'))


@lockable
class WALE(TurbulenceModel):
    """Wall-Adapting Local Eddy-viscosity (WALE) LES subgrid-scale model."""
    __slots__ = ('_delta',)
    regime = 'LES'
    model_name = 'WALE'

    def __init__(self, delta='cubeRootVol', wall_treatment='all_y_plus'):
        super(WALE, self).__init__(wall_treatment=wall_treatment)
        self.delta = delta

    @property
    def delta(self):
        return self._delta

    @delta.setter
    def delta(self, value):
        if not is_text(value) or not value.strip():
            raise ValueError('delta must be a non-empty string.')
        self._delta = value.strip()

    @classmethod
    def _from_dict_impl(cls, data):
        return cls(
            delta=data.get('delta', 'cubeRootVol'),
            wall_treatment=data.get('wall_treatment', 'all_y_plus'),
        )

    def to_dict(self):
        base = super(WALE, self).to_dict()
        base['delta'] = self._delta
        return base


_TURB_REGISTRY = {
    'Laminar': Laminar,
    'KEpsilon': KEpsilon,
    'RNGKEpsilon': RNGKEpsilon,
    'RealizableKE': RealizableKE,
    'KOmegaSST': KOmegaSST,
    'SpalartAllmaras': SpalartAllmaras,
    'WALE': WALE,
}


@lockable
class FluidProperties(object):
    """Thermophysical and transport properties of the simulated fluid (default air at 20 C)."""
    __slots__ = (
        '_locked', '_fluid_name', '_density', '_kinematic_viscosity',
        '_dynamic_viscosity', '_thermal_expansion_beta', '_reference_temperature_k',
        '_reference_pressure', '_prandtl', '_turbulent_prandtl',
        '_specific_heat_cp', '_molecular_weight', '_gravity', '_buoyancy_model',
    )

    def __init__(
        self,
        fluid_name='air',
        density=1.225,
        kinematic_viscosity=1.5e-5,
        dynamic_viscosity=1.8e-5,
        thermal_expansion_beta=3.3e-3,
        reference_temperature_k=293.15,
        reference_pressure=101325.0,
        prandtl=0.71,
        turbulent_prandtl=0.85,
        specific_heat_cp=1005.0,
        molecular_weight=28.97,
        gravity=Vector3D(0.0, 0.0, -9.81),
        buoyancy_model='none',
    ):
        self._locked = False
        self.fluid_name = fluid_name
        self.density = density
        self.kinematic_viscosity = kinematic_viscosity
        self.dynamic_viscosity = dynamic_viscosity
        self.thermal_expansion_beta = thermal_expansion_beta
        self.reference_temperature_k = reference_temperature_k
        self.reference_pressure = reference_pressure
        self.prandtl = prandtl
        self.turbulent_prandtl = turbulent_prandtl
        self.specific_heat_cp = specific_heat_cp
        self.molecular_weight = molecular_weight
        self.gravity = gravity
        self.buoyancy_model = buoyancy_model

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'FluidProperties':
            raise ValueError('Expected FluidProperties dict, got type={!r}.'.format(data.get('type')))
        return cls(
            fluid_name=data.get('fluid_name', 'air'),
            density=data.get('density', 1.225),
            kinematic_viscosity=data.get('kinematic_viscosity', 1.5e-5),
            dynamic_viscosity=data.get('dynamic_viscosity', 1.8e-5),
            thermal_expansion_beta=data.get('thermal_expansion_beta', 3.3e-3),
            reference_temperature_k=data.get('reference_temperature_k', 293.15),
            reference_pressure=data.get('reference_pressure', 101325.0),
            prandtl=data.get('prandtl', 0.71),
            turbulent_prandtl=data.get('turbulent_prandtl', 0.85),
            specific_heat_cp=data.get('specific_heat_cp', 1005.0),
            molecular_weight=data.get('molecular_weight', 28.97),
            gravity=coerce_vector3d(data.get('gravity', Vector3D(0.0, 0.0, -9.81)), 'gravity'),
            buoyancy_model=data.get('buoyancy_model', 'none'),
        )

    @property
    def fluid_name(self):
        return self._fluid_name

    @fluid_name.setter
    def fluid_name(self, value):
        self._fluid_name = str(value)

    @property
    def density(self):
        return self._density

    @density.setter
    def density(self, value):
        self._density = float_strictly_positive(value, 'density')

    @property
    def kinematic_viscosity(self):
        return self._kinematic_viscosity

    @kinematic_viscosity.setter
    def kinematic_viscosity(self, value):
        self._kinematic_viscosity = float_strictly_positive(value, 'kinematic_viscosity')

    @property
    def dynamic_viscosity(self):
        return self._dynamic_viscosity

    @dynamic_viscosity.setter
    def dynamic_viscosity(self, value):
        self._dynamic_viscosity = float_strictly_positive(value, 'dynamic_viscosity')

    @property
    def thermal_expansion_beta(self):
        return self._thermal_expansion_beta

    @thermal_expansion_beta.setter
    def thermal_expansion_beta(self, value):
        self._thermal_expansion_beta = float_positive(value, 'thermal_expansion_beta')

    @property
    def reference_temperature_k(self):
        return self._reference_temperature_k

    @reference_temperature_k.setter
    def reference_temperature_k(self, value):
        self._reference_temperature_k = float_strictly_positive(value, 'reference_temperature_k')

    @property
    def reference_pressure(self):
        return self._reference_pressure

    @reference_pressure.setter
    def reference_pressure(self, value):
        self._reference_pressure = float_strictly_positive(value, 'reference_pressure')

    @property
    def prandtl(self):
        return self._prandtl

    @prandtl.setter
    def prandtl(self, value):
        self._prandtl = float_strictly_positive(value, 'prandtl')

    @property
    def turbulent_prandtl(self):
        return self._turbulent_prandtl

    @turbulent_prandtl.setter
    def turbulent_prandtl(self, value):
        self._turbulent_prandtl = float_strictly_positive(value, 'turbulent_prandtl')

    @property
    def specific_heat_cp(self):
        return self._specific_heat_cp

    @specific_heat_cp.setter
    def specific_heat_cp(self, value):
        self._specific_heat_cp = float_strictly_positive(value, 'specific_heat_cp')

    @property
    def molecular_weight(self):
        return self._molecular_weight

    @molecular_weight.setter
    def molecular_weight(self, value):
        self._molecular_weight = float_strictly_positive(value, 'molecular_weight')

    @property
    def gravity(self):
        return self._gravity

    @gravity.setter
    def gravity(self, value):
        self._gravity = coerce_vector3d(value, 'gravity')

    @property
    def buoyancy_model(self):
        return self._buoyancy_model

    @buoyancy_model.setter
    def buoyancy_model(self, value):
        if value not in BUOYANCY_MODELS:
            raise ValueError(
                'Invalid buoyancy_model {!r}. Choose from: {}'.format(
                    value, ', '.join(BUOYANCY_MODELS)
                )
            )
        self._buoyancy_model = value

    def duplicate(self):
        return FluidProperties.from_dict(self.to_dict())

    def to_dict(self):
        return {
            'type': 'FluidProperties',
            'fluid_name': self._fluid_name,
            'density': self._density,
            'kinematic_viscosity': self._kinematic_viscosity,
            'dynamic_viscosity': self._dynamic_viscosity,
            'thermal_expansion_beta': self._thermal_expansion_beta,
            'reference_temperature_k': self._reference_temperature_k,
            'reference_pressure': self._reference_pressure,
            'prandtl': self._prandtl,
            'turbulent_prandtl': self._turbulent_prandtl,
            'specific_heat_cp': self._specific_heat_cp,
            'molecular_weight': self._molecular_weight,
            'gravity': self._gravity.to_dict(),
            'buoyancy_model': self._buoyancy_model,
        }

    def __eq__(self, other):
        return isinstance(other, FluidProperties) and self.to_dict() == other.to_dict()

    def __ne__(self, other):
        return not self.__eq__(other)

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'FluidProperties({}, rho={}, buoyancy={!r})'.format(
            self._fluid_name, self._density, self._buoyancy_model
        )


@lockable
class SolidMaterial(object):
    """Solid thermophysical material for OpenFOAM v13 heSolidThermo solid regions.

    OpenFOAM v13 ``heSolidThermo`` (``constIso`` / ``eConst``) uses constant
    specific heat capacity ``Cv`` [J/(kg*K)], density ``rho`` [kg/m3], and
    isotropic thermal conductivity ``kappa`` [W/(m*K)].
    """
    __slots__ = (
        '_locked', '_identifier', '_density', '_specific_heat',
        '_thermal_conductivity', '_mol_weight', '_emissivity',
    )

    def __init__(
        self,
        identifier,
        density=2200.0,
        specific_heat=900.0,
        thermal_conductivity=1.5,
        mol_weight=50.0,
        emissivity=0.9,
    ):
        self._locked = False
        self.identifier = identifier
        self.density = density
        self.specific_heat = specific_heat
        self.thermal_conductivity = thermal_conductivity
        self.mol_weight = mol_weight
        self.emissivity = emissivity

    @classmethod
    def concrete(cls, identifier='concrete'):
        """Standard structural concrete preset (rho=2200, Cv=900, kappa=1.5)."""
        return cls(
            identifier=identifier,
            density=2200.0,
            specific_heat=900.0,
            thermal_conductivity=1.5,
            mol_weight=50.0,
            emissivity=0.9,
        )

    @classmethod
    def asphalt(cls, identifier='asphalt'):
        """Urban road / paving asphalt preset (rho=2100, Cv=920, kappa=0.75)."""
        return cls(
            identifier=identifier,
            density=2100.0,
            specific_heat=920.0,
            thermal_conductivity=0.75,
            mol_weight=50.0,
            emissivity=0.93,
        )

    @classmethod
    def brick(cls, identifier='brick'):
        """Masonry clay brick preset (rho=1800, Cv=840, kappa=0.72)."""
        return cls(
            identifier=identifier,
            density=1800.0,
            specific_heat=840.0,
            thermal_conductivity=0.72,
            mol_weight=50.0,
            emissivity=0.9,
        )

    @classmethod
    def soil(cls, identifier='soil'):
        """Natural ground soil preset (rho=1600, Cv=1100, kappa=1.2)."""
        return cls(
            identifier=identifier,
            density=1600.0,
            specific_heat=1100.0,
            thermal_conductivity=1.2,
            mol_weight=50.0,
            emissivity=0.92,
        )

    @classmethod
    def insulation(cls, identifier='insulation'):
        """Thermal mineral wool / foam insulation preset (rho=35, Cv=1450, kappa=0.035)."""
        return cls(
            identifier=identifier,
            density=35.0,
            specific_heat=1450.0,
            thermal_conductivity=0.035,
            mol_weight=50.0,
            emissivity=0.9,
        )

    @classmethod
    def wood(cls, identifier='wood'):
        """Timber / construction wood preset (rho=600, Cv=1600, kappa=0.15)."""
        return cls(
            identifier=identifier,
            density=600.0,
            specific_heat=1600.0,
            thermal_conductivity=0.15,
            mol_weight=50.0,
            emissivity=0.9,
        )

    @classmethod
    def steel(cls, identifier='steel'):
        """Structural carbon steel preset (rho=7850, Cv=490, kappa=50.0)."""
        return cls(
            identifier=identifier,
            density=7850.0,
            specific_heat=490.0,
            thermal_conductivity=50.0,
            mol_weight=55.85,
            emissivity=0.25,
        )

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or data.get('type') != 'SolidMaterial':
            raise ValueError(
                'Expected SolidMaterial dict, got type={!r}.'.format(
                    data.get('type') if isinstance(data, dict) else type(data)
                )
            )
        if 'identifier' not in data:
            raise ValueError('SolidMaterial dict missing required "identifier" key.')
        return cls(
            identifier=data['identifier'],
            density=data.get('density', 2200.0),
            specific_heat=data.get('specific_heat', 900.0),
            thermal_conductivity=data.get('thermal_conductivity', 1.5),
            mol_weight=data.get('mol_weight', 50.0),
            emissivity=data.get('emissivity', 0.9),
        )

    @property
    def identifier(self):
        return self._identifier

    @identifier.setter
    def identifier(self, value):
        self._identifier = valid_identifier(value, 'identifier')

    @property
    def density(self):
        return self._density

    @density.setter
    def density(self, value):
        self._density = float_strictly_positive(value, 'density')

    @property
    def specific_heat(self):
        return self._specific_heat

    @specific_heat.setter
    def specific_heat(self, value):
        self._specific_heat = float_strictly_positive(value, 'specific_heat')

    @property
    def thermal_conductivity(self):
        return self._thermal_conductivity

    @thermal_conductivity.setter
    def thermal_conductivity(self, value):
        self._thermal_conductivity = float_strictly_positive(value, 'thermal_conductivity')

    @property
    def mol_weight(self):
        return self._mol_weight

    @mol_weight.setter
    def mol_weight(self, value):
        self._mol_weight = float_strictly_positive(value, 'mol_weight')

    @property
    def emissivity(self):
        return self._emissivity

    @emissivity.setter
    def emissivity(self, value):
        self._emissivity = float_in_range(value, 0.0, 1.0, 'emissivity')

    def duplicate(self):
        return SolidMaterial.from_dict(self.to_dict())

    def to_dict(self):
        return {
            'type': 'SolidMaterial',
            'identifier': self._identifier,
            'density': self._density,
            'specific_heat': self._specific_heat,
            'thermal_conductivity': self._thermal_conductivity,
            'mol_weight': self._mol_weight,
            'emissivity': self._emissivity,
        }

    def __eq__(self, other):
        return isinstance(other, SolidMaterial) and self.to_dict() == other.to_dict()

    def __ne__(self, other):
        return not self.__eq__(other)

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'SolidMaterial({}, rho={}, Cv={}, kappa={})'.format(
            self._identifier, self._density, self._specific_heat, self._thermal_conductivity
        )


@lockable
class RegionSpec(object):
    """Specification of a single fluid or solid region in OpenFOAM v13 foamMultiRun."""
    __slots__ = (
        '_locked', '_name', '_solver', '_steady', '_solid_material',
        '_initial_temperature_k', '_cell_zone_box', '_outer_temperature_k',
        '_surface_heat_flux_w_m2', '_thickness_layers', '_kappa_layers',
        '_residual_controls',
    )

    def __init__(
        self,
        name,
        solver,
        steady=None,
        solid_material=None,
        initial_temperature_k=293.15,
        cell_zone_box=None,
        outer_temperature_k=None,
        surface_heat_flux_w_m2=None,
        thickness_layers=None,
        kappa_layers=None,
        residual_controls=None,
    ):
        self._locked = False
        self.name = name
        self.solver = solver
        self.steady = steady
        self.solid_material = solid_material
        self.initial_temperature_k = initial_temperature_k
        self.cell_zone_box = cell_zone_box
        self.outer_temperature_k = outer_temperature_k
        self.surface_heat_flux_w_m2 = surface_heat_flux_w_m2
        self.thickness_layers = () if thickness_layers is None else thickness_layers
        self.kappa_layers = () if kappa_layers is None else kappa_layers
        self.residual_controls = residual_controls
        if len(self._thickness_layers) != len(self._kappa_layers):
            raise ValueError(
                'thickness_layers length ({}) must match kappa_layers length ({}).'.format(
                    len(self._thickness_layers), len(self._kappa_layers)
                )
            )

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or data.get('type') != 'RegionSpec':
            raise ValueError(
                'Expected RegionSpec dict, got type={!r}.'.format(
                    data.get('type') if isinstance(data, dict) else type(data)
                )
            )
        if 'name' not in data:
            raise ValueError('RegionSpec dict missing required "name" key.')
        if 'solver' not in data:
            raise ValueError('RegionSpec dict missing required "solver" key.')
        raw_mat = data.get('solid_material')
        solid_mat = SolidMaterial.from_dict(raw_mat) if raw_mat is not None else None
        return cls(
            name=data['name'],
            solver=data['solver'],
            steady=data.get('steady', None),
            solid_material=solid_mat,
            initial_temperature_k=data.get('initial_temperature_k', 293.15),
            cell_zone_box=data.get('cell_zone_box', None),
            outer_temperature_k=data.get('outer_temperature_k', None),
            surface_heat_flux_w_m2=data.get('surface_heat_flux_w_m2', None),
            thickness_layers=data.get('thickness_layers', ()),
            kappa_layers=data.get('kappa_layers', ()),
            residual_controls=data.get('residual_controls'),
        )

    @property
    def residual_controls(self):
        """Per-field steady residual targets for this region. Empty disables the test."""
        return dict(self._residual_controls)

    @residual_controls.setter
    def residual_controls(self, value):
        if value is not None and not isinstance(value, dict):
            raise TypeError('Region residual_controls must be a dict.')
        self._residual_controls = {
            valid_identifier(k, 'residual field'): float_strictly_positive(
                v, 'residual_controls[{}]'.format(k))
            for k, v in (value or {}).items()
        }

    @property
    def name(self):
        return self._name

    @name.setter
    def name(self, value):
        self._name = valid_identifier(value, 'name')

    @property
    def solver(self):
        return self._solver

    @solver.setter
    def solver(self, value):
        if value not in REGION_SOLVERS:
            raise ValueError(
                'Invalid region solver {!r}. Choose from: {}'.format(
                    value, ', '.join(REGION_SOLVERS)
                )
            )
        self._solver = REGION_SOLVERS[REGION_SOLVERS.index(value)]

    @property
    def steady(self):
        return self._steady

    @steady.setter
    def steady(self, value):
        if value is None:
            self._steady = None
        elif isinstance(value, bool):
            self._steady = value
        else:
            raise TypeError(
                'steady must be a bool or None. Got {}: {!r}.'.format(type(value), value)
            )

    @property
    def solid_material(self):
        return self._solid_material

    @solid_material.setter
    def solid_material(self, value):
        if value is not None and not isinstance(value, SolidMaterial):
            raise TypeError(
                'solid_material must be a SolidMaterial or None. Got {}.'.format(type(value))
            )
        self._solid_material = value

    @property
    def initial_temperature_k(self):
        return self._initial_temperature_k

    @initial_temperature_k.setter
    def initial_temperature_k(self, value):
        self._initial_temperature_k = float_strictly_positive(value, 'initial_temperature_k')

    @property
    def cell_zone_box(self):
        return self._cell_zone_box

    @cell_zone_box.setter
    def cell_zone_box(self, value):
        if value is None:
            self._cell_zone_box = None
            return
        if not isinstance(value, (list, tuple)) or len(value) != 2:
            raise ValueError(
                'cell_zone_box must be a 2-sequence ((xmin,ymin,zmin), (xmax,ymax,zmax)) or None. '
                'Got {!r}.'.format(value)
            )
        raw_min, raw_max = value[0], value[1]
        if hasattr(raw_min, 'x') and hasattr(raw_min, 'y') and hasattr(raw_min, 'z'):
            raw_min = (raw_min.x, raw_min.y, raw_min.z)
        if hasattr(raw_max, 'x') and hasattr(raw_max, 'y') and hasattr(raw_max, 'z'):
            raw_max = (raw_max.x, raw_max.y, raw_max.z)
        if not isinstance(raw_min, (list, tuple)) or len(raw_min) != 3:
            raise ValueError('cell_zone_box min_xyz must be a 3-sequence. Got {!r}.'.format(raw_min))
        if not isinstance(raw_max, (list, tuple)) or len(raw_max) != 3:
            raise ValueError('cell_zone_box max_xyz must be a 3-sequence. Got {!r}.'.format(raw_max))
        min_pt = tuple(
            float_in_range(raw_min[i], input_name='cell_zone_box[0][{}]'.format(i))
            for i in range(3)
        )
        max_pt = tuple(
            float_in_range(raw_max[i], input_name='cell_zone_box[1][{}]'.format(i))
            for i in range(3)
        )
        for i in range(3):
            if min_pt[i] > max_pt[i]:
                raise ValueError(
                    'cell_zone_box min[{}] ({}) must be <= max[{}] ({}).'.format(
                        i, min_pt[i], i, max_pt[i]
                    )
                )
        self._cell_zone_box = (min_pt, max_pt)

    @property
    def outer_temperature_k(self):
        return self._outer_temperature_k

    @outer_temperature_k.setter
    def outer_temperature_k(self, value):
        if value is None:
            self._outer_temperature_k = None
        else:
            self._outer_temperature_k = float_strictly_positive(value, 'outer_temperature_k')

    @property
    def surface_heat_flux_w_m2(self):
        return self._surface_heat_flux_w_m2

    @surface_heat_flux_w_m2.setter
    def surface_heat_flux_w_m2(self, value):
        if value is None:
            self._surface_heat_flux_w_m2 = None
        else:
            self._surface_heat_flux_w_m2 = float_in_range(
                value, input_name='surface_heat_flux_w_m2'
            )

    @property
    def thickness_layers(self):
        return self._thickness_layers

    @thickness_layers.setter
    def thickness_layers(self, value):
        if value is None:
            self._thickness_layers = ()
            return
        if isinstance(value, (dict,)) or is_text(value):
            raise TypeError('thickness_layers must be a sequence of positive floats.')
        self._thickness_layers = tuple(
            float_strictly_positive(v, 'thickness_layers[{}]'.format(i))
            for i, v in enumerate(value)
        )

    @property
    def kappa_layers(self):
        return self._kappa_layers

    @kappa_layers.setter
    def kappa_layers(self, value):
        if value is None:
            self._kappa_layers = ()
            return
        if isinstance(value, (dict,)) or is_text(value):
            raise TypeError('kappa_layers must be a sequence of positive floats.')
        self._kappa_layers = tuple(
            float_strictly_positive(v, 'kappa_layers[{}]'.format(i))
            for i, v in enumerate(value)
        )

    def duplicate(self):
        return RegionSpec.from_dict(self.to_dict())

    def to_dict(self):
        if len(self._thickness_layers) != len(self._kappa_layers):
            raise ValueError(
                'thickness_layers length ({}) must match kappa_layers length ({}).'.format(
                    len(self._thickness_layers), len(self._kappa_layers)
                )
            )
        data = {
            'type': 'RegionSpec',
            'name': self._name,
            'solver': self._solver,
            'steady': self._steady,
            'solid_material': (
                self._solid_material.to_dict()
                if self._solid_material is not None
                else None
            ),
            'initial_temperature_k': self._initial_temperature_k,
            'cell_zone_box': (
                [list(self._cell_zone_box[0]), list(self._cell_zone_box[1])]
                if self._cell_zone_box is not None
                else None
            ),
            'outer_temperature_k': self._outer_temperature_k,
            'surface_heat_flux_w_m2': self._surface_heat_flux_w_m2,
            'thickness_layers': list(self._thickness_layers),
            'kappa_layers': list(self._kappa_layers),
        }
        if self._residual_controls:
            data['residual_controls'] = self.residual_controls
        return data

    def __eq__(self, other):
        return isinstance(other, RegionSpec) and self.to_dict() == other.to_dict()

    def __ne__(self, other):
        return not self.__eq__(other)

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'RegionSpec(name={!r}, solver={!r}, steady={!r})'.format(
            self._name, self._solver, self._steady
        )


@lockable
class MultiRegionSettings(object):
    """Configuration for OpenFOAM v13 foamMultiRun multi-region CHT simulations."""
    __slots__ = (
        '_locked', '_regions', '_n_outer_correctors',
        '_n_energy_correctors', '_meshing_strategy',
    )

    def __init__(
        self,
        regions,
        n_outer_correctors=1,
        n_energy_correctors=1,
        meshing_strategy='createZones',
    ):
        self._locked = False
        self.regions = regions
        self.n_outer_correctors = n_outer_correctors
        self.n_energy_correctors = n_energy_correctors
        self.meshing_strategy = meshing_strategy

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or data.get('type') != 'MultiRegionSettings':
            raise ValueError(
                'Expected MultiRegionSettings dict, got type={!r}.'.format(
                    data.get('type') if isinstance(data, dict) else type(data)
                )
            )
        if 'regions' not in data:
            raise ValueError('MultiRegionSettings dict missing required "regions" key.')
        regions = [
            r if isinstance(r, RegionSpec) else RegionSpec.from_dict(r)
            for r in data['regions']
        ]
        return cls(
            regions=regions,
            n_outer_correctors=data.get('n_outer_correctors', 1),
            n_energy_correctors=data.get('n_energy_correctors', 1),
            meshing_strategy=data.get('meshing_strategy', 'createZones'),
        )

    @property
    def regions(self):
        return self._regions

    @regions.setter
    def regions(self, value):
        if isinstance(value, dict) or is_text(value):
            raise TypeError('regions must be a sequence of RegionSpec objects.')
        regs = tuple(value)
        if len(regs) < 2:
            raise ValueError(
                'MultiRegionSettings requires at least 2 regions. Got {}.'.format(len(regs))
            )
        seen = set()
        for reg in regs:
            if not isinstance(reg, RegionSpec):
                raise TypeError('Every element of regions must be a RegionSpec. Got {}.'.format(type(reg)))
            if reg.name in seen:
                raise ValueError('Duplicate region name in MultiRegionSettings: {!r}.'.format(reg.name))
            seen.add(reg.name)
        self._regions = regs

    @property
    def region_names(self):
        return tuple(r.name for r in self._regions)

    @property
    def fluid_regions(self):
        return tuple(r for r in self._regions if r.solver != 'solid')

    @property
    def solid_regions(self):
        return tuple(r for r in self._regions if r.solver == 'solid')

    def get_region(self, name):
        """Return the RegionSpec matching ``name`` or raise KeyError."""
        for reg in self._regions:
            if reg.name == name:
                return reg
        raise KeyError('Region {!r} not found in MultiRegionSettings.'.format(name))

    @property
    def n_outer_correctors(self):
        return self._n_outer_correctors

    @n_outer_correctors.setter
    def n_outer_correctors(self, value):
        self._n_outer_correctors = int_in_range(value, 1, INFPOS, 'n_outer_correctors')

    @property
    def n_energy_correctors(self):
        return self._n_energy_correctors

    @n_energy_correctors.setter
    def n_energy_correctors(self, value):
        self._n_energy_correctors = int_in_range(value, 1, INFPOS, 'n_energy_correctors')

    @property
    def meshing_strategy(self):
        return self._meshing_strategy

    @meshing_strategy.setter
    def meshing_strategy(self, value):
        if value not in MESHING_STRATEGIES:
            raise ValueError(
                'Invalid meshing_strategy {!r}. Choose from: {}'.format(
                    value, ', '.join(MESHING_STRATEGIES)
                )
            )
        self._meshing_strategy = MESHING_STRATEGIES[MESHING_STRATEGIES.index(value)]

    def duplicate(self):
        return MultiRegionSettings.from_dict(self.to_dict())

    def to_dict(self):
        return {
            'type': 'MultiRegionSettings',
            'regions': [r.to_dict() for r in self._regions],
            'n_outer_correctors': self._n_outer_correctors,
            'n_energy_correctors': self._n_energy_correctors,
            'meshing_strategy': self._meshing_strategy,
        }

    def __len__(self):
        return len(self._regions)

    def __iter__(self):
        return iter(self._regions)

    def __eq__(self, other):
        return isinstance(other, MultiRegionSettings) and self.to_dict() == other.to_dict()

    def __ne__(self, other):
        return not self.__eq__(other)

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'MultiRegionSettings(regions=[{}], strategy={!r})'.format(
            ', '.join(r.name for r in self._regions), self._meshing_strategy
        )


class SolverSettings(object):
    """Numerical solver, dialect, turbulence, fluid, and convergence settings."""
    __slots__ = (
        '_solver', '_dialect', '_steady', '_end_time', '_delta_t',
        '_write_interval', '_turbulence_model', '_fluid_properties',
        '_residual_controls', '_relaxation_factors', '_linear_tolerance',
        '_n_non_orthogonal_correctors', '_init_with_potential_foam',
        '_schemes_preset', '_n_processors',
        '_co2_transport', '_ambient_co2_ppm', '_co2_diffusivity',
        '_multi_region', '_force_coefficients', '_purge_write',
    )

    def __init__(
        self,
        solver='incompressibleFluid',
        dialect='foundation_v13',
        steady=True,
        end_time=1000.0,
        delta_t=1.0,
        write_interval=100.0,
        turbulence_model=None,
        fluid_properties=None,
        residual_controls=None,
        relaxation_factors=None,
        n_non_orthogonal_correctors=1,
        init_with_potential_foam=False,
        schemes_preset='standard_second_order',
        n_processors=1,
        co2_transport=False,
        ambient_co2_ppm=420.0,
        co2_diffusivity=1.6e-5,
        multi_region=None,
        force_coefficients=None,
        purge_write=0,
        linear_tolerance=None,
    ):
        self.solver = solver
        self.dialect = dialect
        self.steady = steady
        self.end_time = end_time
        self.delta_t = delta_t
        self.write_interval = write_interval
        self.turbulence_model = turbulence_model if turbulence_model is not None else KOmegaSST()
        self.fluid_properties = fluid_properties if fluid_properties is not None else FluidProperties()
        self.residual_controls = (
            dict(residual_controls)
            if residual_controls is not None
            else {'p': 1e-4, 'U': 1e-4, 'k': 1e-4, 'omega': 1e-4}
        )
        self.relaxation_factors = (
            dict(relaxation_factors)
            if relaxation_factors is not None
            else {'p': 0.3, 'U': 0.7, 'k': 0.7, 'omega': 0.7}
        )
        self.n_non_orthogonal_correctors = n_non_orthogonal_correctors
        self.init_with_potential_foam = init_with_potential_foam
        self.linear_tolerance = linear_tolerance
        self.schemes_preset = schemes_preset
        self.n_processors = n_processors
        self.co2_transport = co2_transport
        self.ambient_co2_ppm = ambient_co2_ppm
        self.co2_diffusivity = co2_diffusivity
        self.multi_region = multi_region
        from .forces import ForceCoefficients
        if force_coefficients is not None and not isinstance(force_coefficients, ForceCoefficients):
            raise TypeError('Expected ForceCoefficients.')
        self._force_coefficients = force_coefficients
        self._purge_write = int_in_range(purge_write, 0, 10000000, 'purge_write')
        if float(purge_write) != self._purge_write:
            raise ValueError('purge_write must be a whole number.')

    @property
    def force_coefficients(self):
        return self._force_coefficients

    @property
    def purge_write(self):
        return self._purge_write

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'SolverSettings':
            raise ValueError('Expected SolverSettings dict, got type={!r}.'.format(data.get('type')))
        turb = (
            TurbulenceModel.from_dict(data['turbulence_model'])
            if data.get('turbulence_model')
            else KOmegaSST()
        )
        fluid = (
            FluidProperties.from_dict(data['fluid_properties'])
            if data.get('fluid_properties')
            else FluidProperties()
        )
        raw_mr = data.get('multi_region')
        from .forces import ForceCoefficients
        force = data.get('force_coefficients')
        multi_region = (
            MultiRegionSettings.from_dict(raw_mr)
            if raw_mr is not None
            else None
        )
        return cls(
            solver=data.get('solver', 'incompressibleFluid'),
            dialect=data.get('dialect', 'foundation_v13'),
            steady=data.get('steady', True),
            end_time=data.get('end_time', 1000.0),
            delta_t=data.get('delta_t', 1.0),
            write_interval=data.get('write_interval', 100.0),
            turbulence_model=turb,
            fluid_properties=fluid,
            residual_controls=data.get('residual_controls'),
            relaxation_factors=data.get('relaxation_factors'),
            n_non_orthogonal_correctors=data.get('n_non_orthogonal_correctors', 1),
            init_with_potential_foam=data.get('init_with_potential_foam', False),
            schemes_preset=data.get('schemes_preset', 'standard_second_order'),
            n_processors=data.get('n_processors', 1),
            co2_transport=data.get('co2_transport', False),
            ambient_co2_ppm=data.get('ambient_co2_ppm', 420.0),
            co2_diffusivity=data.get('co2_diffusivity', 1.6e-5),
            multi_region=multi_region,
            force_coefficients=ForceCoefficients.from_dict(force) if force else None,
            purge_write=data.get('purge_write', 0),
            linear_tolerance=data.get('linear_tolerance'),
        )

    @property
    def linear_tolerance(self):
        """Absolute linear solver tolerance. None preserves each solver's settings."""
        return self._linear_tolerance

    @linear_tolerance.setter
    def linear_tolerance(self, value):
        self._linear_tolerance = (
            None if value is None else float_strictly_positive(value, 'linear_tolerance')
        )

    @property
    def solver(self):
        return self._solver

    @solver.setter
    def solver(self, value):
        if value not in SUPPORTED_SOLVERS:
            raise ValueError(
                'Invalid solver {!r}. Choose from: {}'.format(value, ', '.join(SUPPORTED_SOLVERS))
            )
        self._solver = value

    @property
    def dialect(self):
        return self._dialect

    @dialect.setter
    def dialect(self, value):
        if value not in VALID_DIALECTS:
            raise ValueError(
                'Invalid dialect {!r}. Choose from: {}'.format(value, ', '.join(VALID_DIALECTS))
            )
        self._dialect = value

    @property
    def steady(self):
        return self._steady

    @steady.setter
    def steady(self, value):
        self._steady = bool(value)

    @property
    def end_time(self):
        return self._end_time

    @end_time.setter
    def end_time(self, value):
        self._end_time = float_strictly_positive(value, 'end_time')

    @property
    def delta_t(self):
        return self._delta_t

    @delta_t.setter
    def delta_t(self, value):
        self._delta_t = float_strictly_positive(value, 'delta_t')

    @property
    def write_interval(self):
        return self._write_interval

    @write_interval.setter
    def write_interval(self, value):
        self._write_interval = float_strictly_positive(value, 'write_interval')

    @property
    def turbulence_model(self):
        return self._turbulence_model

    @turbulence_model.setter
    def turbulence_model(self, value):
        if not isinstance(value, TurbulenceModel):
            raise TypeError('turbulence_model must be a TurbulenceModel. Got {}.'.format(type(value)))
        self._turbulence_model = value

    @property
    def fluid_properties(self):
        return self._fluid_properties

    @fluid_properties.setter
    def fluid_properties(self, value):
        if not isinstance(value, FluidProperties):
            raise TypeError('fluid_properties must be FluidProperties. Got {}.'.format(type(value)))
        self._fluid_properties = value

    @property
    def residual_controls(self):
        return self._residual_controls

    @residual_controls.setter
    def residual_controls(self, value):
        if not isinstance(value, dict):
            raise TypeError('residual_controls must be a dict.')
        self._residual_controls = {
            str(k): float_strictly_positive(v, 'residual_control[{}]'.format(k))
            for k, v in value.items()
        }

    @property
    def relaxation_factors(self):
        return self._relaxation_factors

    @relaxation_factors.setter
    def relaxation_factors(self, value):
        if not isinstance(value, dict):
            raise TypeError('relaxation_factors must be a dict.')
        self._relaxation_factors = {
            str(k): float_in_range(v, 0.01, 1.0, 'relaxation_factor[{}]'.format(k))
            for k, v in value.items()
        }

    @property
    def n_non_orthogonal_correctors(self):
        return self._n_non_orthogonal_correctors

    @n_non_orthogonal_correctors.setter
    def n_non_orthogonal_correctors(self, value):
        self._n_non_orthogonal_correctors = int_in_range(value, 0, 10, 'n_non_orthogonal_correctors')

    @property
    def init_with_potential_foam(self):
        return self._init_with_potential_foam

    @init_with_potential_foam.setter
    def init_with_potential_foam(self, value):
        self._init_with_potential_foam = bool(value)

    @property
    def schemes_preset(self):
        return self._schemes_preset

    @schemes_preset.setter
    def schemes_preset(self, value):
        if value not in SCHEMES_PRESETS:
            raise ValueError(
                'Invalid schemes_preset {!r}. Choose from: {}'.format(
                    value, ', '.join(SCHEMES_PRESETS)
                )
            )
        self._schemes_preset = value

    @property
    def n_processors(self):
        return self._n_processors

    @n_processors.setter
    def n_processors(self, value):
        self._n_processors = int_in_range(value, 1, 4096, 'n_processors')

    @property
    def co2_transport(self):
        return self._co2_transport

    @co2_transport.setter
    def co2_transport(self, value):
        self._co2_transport = bool(value)

    @property
    def ambient_co2_ppm(self):
        return self._ambient_co2_ppm

    @ambient_co2_ppm.setter
    def ambient_co2_ppm(self, value):
        self._ambient_co2_ppm = float_positive(value, 'ambient_co2_ppm')

    @property
    def co2_diffusivity(self):
        return self._co2_diffusivity

    @co2_diffusivity.setter
    def co2_diffusivity(self, value):
        self._co2_diffusivity = float_strictly_positive(value, 'co2_diffusivity')

    @property
    def multi_region(self):
        return self._multi_region

    @multi_region.setter
    def multi_region(self, value):
        if value is not None and not isinstance(value, MultiRegionSettings):
            raise TypeError(
                'multi_region must be a MultiRegionSettings or None. Got {}.'.format(type(value))
            )
        self._multi_region = value

    def duplicate(self):
        return SolverSettings.from_dict(self.to_dict())

    def to_dict(self):
        d = {
            'type': 'SolverSettings',
            'solver': self._solver,
            'dialect': self._dialect,
            'steady': self._steady,
            'end_time': self._end_time,
            'delta_t': self._delta_t,
            'write_interval': self._write_interval,
            'turbulence_model': self._turbulence_model.to_dict(),
            'fluid_properties': self._fluid_properties.to_dict(),
            'residual_controls': dict(self._residual_controls),
            'relaxation_factors': dict(self._relaxation_factors),
            'n_non_orthogonal_correctors': self._n_non_orthogonal_correctors,
            'init_with_potential_foam': self._init_with_potential_foam,
            'schemes_preset': self._schemes_preset,
            'n_processors': self._n_processors,
        }
        if self._linear_tolerance is not None:
            d['linear_tolerance'] = self._linear_tolerance
        if self._co2_transport:
            d['co2_transport'] = True
            d['ambient_co2_ppm'] = self._ambient_co2_ppm
            d['co2_diffusivity'] = self._co2_diffusivity
        elif self._ambient_co2_ppm != 420.0 or self._co2_diffusivity != 1.6e-5:
            d['co2_transport'] = False
            d['ambient_co2_ppm'] = self._ambient_co2_ppm
            d['co2_diffusivity'] = self._co2_diffusivity
        if self._multi_region is not None:
            d['multi_region'] = self._multi_region.to_dict()
        if self._force_coefficients is not None:
            d['force_coefficients'] = self._force_coefficients.to_dict()
        if self._purge_write:
            d['purge_write'] = self._purge_write
        return d

    def __eq__(self, other):
        return isinstance(other, SolverSettings) and self.to_dict() == other.to_dict()

    def __ne__(self, other):
        return not self.__eq__(other)

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'SolverSettings(solver={!r}, dialect={!r}, turb={})'.format(
            self._solver, self._dialect, self._turbulence_model.model_name
        )


def incompressible_settings(kinematic_viscosity=1.5e-5, end_time=1000.0, time_step=None,
                            write_interval=None, keep=0, forces=None, turbulence=None):
    """Isothermal pressure-based flow, steady or transient in SI units."""
    steady = time_step is None
    dt = 1.0 if steady else float_strictly_positive(time_step, 'time step')
    end = float_strictly_positive(end_time, 'end time')
    interval = end if write_interval is None else float_strictly_positive(write_interval, 'interval')
    if not dt <= interval <= end:
        raise ValueError('Choose a write interval from one step to the end time.')
    laminar = turbulence is None or isinstance(turbulence, Laminar)
    if steady or laminar:
        for value in (end, interval):
            if abs(value / dt - round(value / dt)) > 1.e-7:
                raise ValueError('End time and write interval must be whole numbers of steps.')
    if abs(end / interval - round(end / interval)) > 1.e-7:
        raise ValueError('Choose an interval that writes the last step.')
    return SolverSettings(
        steady=steady, end_time=end, delta_t=dt, write_interval=interval,
        fluid_properties=FluidProperties(kinematic_viscosity=kinematic_viscosity),
        turbulence_model=turbulence.duplicate() if turbulence is not None else Laminar(),
        n_non_orthogonal_correctors=0 if laminar else 1, purge_write=keep,
        residual_controls={'p': 1.e-6, 'U': 1.e-7} if laminar else None,
        schemes_preset='laminar_central' if laminar else 'standard_second_order',
        force_coefficients=forces)


def _steady_write_interval(end_time, delta_t=1.0):
    """Choose up to five evenly spaced checkpoints including the last iteration."""
    steps = max(1, int(round(float(end_time) / float(delta_t))))
    for count in range(min(5, steps // 100), 1, -1):
        if steps % count == 0:
            return steps // count
    return steps


class OutdoorWindRecipe(object):
    """Preset recipe for steady isothermal outdoor wind / pedestrian wind comfort studies."""

    def __init__(
        self,
        wind_speed=5.0,
        wind_direction_deg=270.0,
        reference_height=10.0,
        roughness_z0=0.1,
        turbulence_model=None,
        end_time=1000.0,
        init_with_potential_foam=True,
        dialect='foundation_v13',
        n_processors=1,
        momentum_relaxation=0.7,
    ):
        self.wind_speed = float_strictly_positive(wind_speed, 'wind_speed')
        self.wind_direction_deg = float(wind_direction_deg) % 360.0
        self.reference_height = float_strictly_positive(reference_height, 'reference_height')
        self.roughness_z0 = float_strictly_positive(roughness_z0, 'roughness_z0')
        self.turbulence_model = (
            turbulence_model if turbulence_model is not None else RealizableKE(wall_treatment='atm_rough_wall')
        )
        self.end_time = float_strictly_positive(end_time, 'end_time')
        self.init_with_potential_foam = bool(init_with_potential_foam)
        self.momentum_relaxation = float_in_range(
            momentum_relaxation, 0.01, 1.0, 'momentum_relaxation'
        )
        self.dialect = dialect
        self.n_processors = int_in_range(n_processors, 1, 4096, 'n_processors')

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'OutdoorWindRecipe':
            raise ValueError('Expected OutdoorWindRecipe dict, got type={!r}.'.format(data.get('type')))
        turb = (
            TurbulenceModel.from_dict(data['turbulence_model'])
            if data.get('turbulence_model')
            else RealizableKE(wall_treatment='atm_rough_wall')
        )
        return cls(
            wind_speed=data.get('wind_speed', 5.0),
            wind_direction_deg=data.get('wind_direction_deg', 270.0),
            reference_height=data.get('reference_height', 10.0),
            roughness_z0=data.get('roughness_z0', 0.1),
            turbulence_model=turb,
            end_time=data.get('end_time', 1000.0),
            init_with_potential_foam=data.get('init_with_potential_foam', True),
            momentum_relaxation=data.get('momentum_relaxation', 0.7),
            dialect=data.get('dialect', 'foundation_v13'),
            n_processors=data.get('n_processors', 1),
        )

    def to_solver_settings(self):
        """Convert this OutdoorWindRecipe into a SolverSettings object."""
        solver = 'incompressibleFluid' if self.dialect.startswith('foundation') else 'simpleFoam'
        is_omega = isinstance(self.turbulence_model, KOmegaSST)
        turb_field = 'omega' if is_omega else 'epsilon'
        res = {'p': 1e-4, 'U': 1e-4, 'k': 1e-4, turb_field: 1e-4}
        rel = {'p': 0.3, 'U': self.momentum_relaxation, 'k': 0.7, turb_field: 0.7}
        return SolverSettings(
            solver=solver,
            dialect=self.dialect,
            steady=True,
            end_time=self.end_time,
            delta_t=1.0,
            write_interval=_steady_write_interval(self.end_time),
            turbulence_model=self.turbulence_model.duplicate(),
            fluid_properties=FluidProperties(buoyancy_model='none'),
            residual_controls=res,
            relaxation_factors=rel,
            n_non_orthogonal_correctors=1,
            init_with_potential_foam=self.init_with_potential_foam,
            schemes_preset='standard_second_order',
            n_processors=self.n_processors,
        )

    def to_dict(self):
        data = {
            'type': 'OutdoorWindRecipe',
            'wind_speed': self.wind_speed,
            'wind_direction_deg': self.wind_direction_deg,
            'reference_height': self.reference_height,
            'roughness_z0': self.roughness_z0,
            'turbulence_model': self.turbulence_model.to_dict(),
            'end_time': self.end_time,
            'init_with_potential_foam': self.init_with_potential_foam,
            'dialect': self.dialect,
            'n_processors': self.n_processors,
        }
        if self.momentum_relaxation != 0.7:
            data['momentum_relaxation'] = self.momentum_relaxation
        return data


class IndoorAirflowRecipe(object):
    """Preset recipe for steady isothermal indoor ventilation / HVAC airflow studies."""

    def __init__(
        self,
        turbulence_model=None,
        end_time=1000.0,
        n_non_orthogonal_correctors=1,
        dialect='foundation_v13',
        n_processors=1,
    ):
        self.turbulence_model = (
            turbulence_model if turbulence_model is not None else RNGKEpsilon()
        )
        self.end_time = float_strictly_positive(end_time, 'end_time')
        self.n_non_orthogonal_correctors = int_in_range(
            n_non_orthogonal_correctors, 0, 10, 'n_non_orthogonal_correctors'
        )
        self.dialect = dialect
        self.n_processors = int_in_range(n_processors, 1, 4096, 'n_processors')

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'IndoorAirflowRecipe':
            raise ValueError('Expected IndoorAirflowRecipe dict, got type={!r}.'.format(data.get('type')))
        turb = (
            TurbulenceModel.from_dict(data['turbulence_model'])
            if data.get('turbulence_model')
            else RNGKEpsilon()
        )
        return cls(
            turbulence_model=turb,
            end_time=data.get('end_time', 1000.0),
            n_non_orthogonal_correctors=data.get('n_non_orthogonal_correctors', 1),
            dialect=data.get('dialect', 'foundation_v13'),
            n_processors=data.get('n_processors', 1),
        )

    def to_solver_settings(self):
        """Convert this IndoorAirflowRecipe into a SolverSettings object."""
        solver = 'incompressibleFluid' if self.dialect.startswith('foundation') else 'simpleFoam'
        turb_field = 'omega' if isinstance(self.turbulence_model, KOmegaSST) else 'epsilon'
        return SolverSettings(
            solver=solver,
            dialect=self.dialect,
            steady=True,
            end_time=self.end_time,
            delta_t=1.0,
            write_interval=_steady_write_interval(self.end_time),
            turbulence_model=self.turbulence_model.duplicate(),
            fluid_properties=FluidProperties(buoyancy_model='none'),
            residual_controls={'p': 1e-4, 'U': 1e-4, 'k': 1e-4, turb_field: 1e-4},
            relaxation_factors={'p': 0.3, 'U': 0.7, 'k': 0.7, turb_field: 0.7},
            n_non_orthogonal_correctors=self.n_non_orthogonal_correctors,
            init_with_potential_foam=False,
            schemes_preset='standard_second_order',
            n_processors=self.n_processors,
        )

    def to_dict(self):
        return {
            'type': 'IndoorAirflowRecipe',
            'turbulence_model': self.turbulence_model.to_dict(),
            'end_time': self.end_time,
            'n_non_orthogonal_correctors': self.n_non_orthogonal_correctors,
            'dialect': self.dialect,
            'n_processors': self.n_processors,
        }


class IndoorBuoyancyRecipe(object):
    """Preset recipe for steady buoyant thermal indoor airflow / stack ventilation studies."""

    def __init__(
        self,
        reference_temperature_k=293.15,
        buoyancy_model='incompressiblePerfectGas',
        turbulence_model=None,
        end_time=1500.0,
        n_non_orthogonal_correctors=1,
        dialect='foundation_v13',
        n_processors=1,
        robust_numerics=False,
    ):
        if not isinstance(robust_numerics, bool):
            raise TypeError('robust_numerics must be a boolean.')
        self.robust_numerics = robust_numerics
        self.reference_temperature_k = float_strictly_positive(
            reference_temperature_k, 'reference_temperature_k'
        )
        if buoyancy_model not in ('boussinesq', 'incompressiblePerfectGas', 'perfectGas'):
            raise ValueError('Invalid buoyancy_model for IndoorBuoyancyRecipe: {!r}.'.format(buoyancy_model))
        self.buoyancy_model = buoyancy_model
        self.turbulence_model = (
            turbulence_model if turbulence_model is not None else RNGKEpsilon()
        )
        self.end_time = float_strictly_positive(end_time, 'end_time')
        self.n_non_orthogonal_correctors = int_in_range(
            n_non_orthogonal_correctors, 0, 10, 'n_non_orthogonal_correctors'
        )
        self.dialect = dialect
        self.n_processors = int_in_range(n_processors, 1, 4096, 'n_processors')

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'IndoorBuoyancyRecipe':
            raise ValueError('Expected IndoorBuoyancyRecipe dict, got type={!r}.'.format(data.get('type')))
        turb = (
            TurbulenceModel.from_dict(data['turbulence_model'])
            if data.get('turbulence_model')
            else RNGKEpsilon()
        )
        return cls(
            reference_temperature_k=data.get('reference_temperature_k', 293.15),
            buoyancy_model=data.get('buoyancy_model', 'incompressiblePerfectGas'),
            turbulence_model=turb,
            end_time=data.get('end_time', 1500.0),
            robust_numerics=data.get('robust_numerics', False),
            n_non_orthogonal_correctors=data.get('n_non_orthogonal_correctors', 1),
            dialect=data.get('dialect', 'foundation_v13'),
            n_processors=data.get('n_processors', 1),
        )

    def to_solver_settings(self):
        """Convert this IndoorBuoyancyRecipe into a SolverSettings object."""
        if self.dialect.startswith('foundation'):
            solver = 'fluid'
        else:
            solver = 'buoyantBoussinesqSimpleFoam' if self.buoyancy_model == 'boussinesq' else 'buoyantSimpleFoam'
        turb_field = 'omega' if isinstance(self.turbulence_model, KOmegaSST) else 'epsilon'
        robust = self.robust_numerics
        turb_factor = 0.3 if robust else 0.7
        return SolverSettings(
            solver=solver,
            dialect=self.dialect,
            steady=True,
            end_time=self.end_time,
            delta_t=1.0,
            write_interval=_steady_write_interval(self.end_time),
            turbulence_model=self.turbulence_model.duplicate(),
            fluid_properties=FluidProperties(
                reference_temperature_k=self.reference_temperature_k,
                buoyancy_model=self.buoyancy_model,
            ),
            residual_controls={'p_rgh': 1e-4, 'U': 1e-4, 'h': 1e-4, 'k': 1e-4, turb_field: 1e-4},
            relaxation_factors={
                'p_rgh': 0.25 if robust else 0.7,
                'rho': 1.0,
                'U': 0.15 if robust else 0.3,
                'h': 0.16 if robust else 0.3,
                'k': turb_factor,
                turb_field: turb_factor,
            },
            n_non_orthogonal_correctors=self.n_non_orthogonal_correctors,
            init_with_potential_foam=False,
            schemes_preset='robust_first_order' if robust else 'standard_second_order',
            linear_tolerance=1e-9 if robust else None,
            n_processors=self.n_processors,
        )

    def to_dict(self):
        data = {
            'type': 'IndoorBuoyancyRecipe',
            'reference_temperature_k': self.reference_temperature_k,
            'buoyancy_model': self.buoyancy_model,
            'turbulence_model': self.turbulence_model.to_dict(),
            'end_time': self.end_time,
            'n_non_orthogonal_correctors': self.n_non_orthogonal_correctors,
            'dialect': self.dialect,
            'n_processors': self.n_processors,
        }
        if self.robust_numerics:
            data['robust_numerics'] = True
        return data


class IndoorCO2Recipe(object):
    """Preset recipe for indoor CO2 dispersion & ventilation (Carbonfly design).

    Supports:
        - Steady or transient simulation (``steady=True`` / ``steady=False``).
        - Thermal buoyancy + passive scalar CO2 transport (``buoyant=True`` -> OF13
          ``fluid`` + ``scalarTransport(CO2)``).
        - Isothermal airflow + passive scalar CO2 transport (``buoyant=False`` -> OF13
          ``incompressibleFluid`` + ``scalarTransport(CO2)``).
        - Compressible multicomponent species transport (``multicomponent=True`` -> OF13
          ``multicomponentFluid`` with chemistry off).
    """

    def __init__(
        self,
        buoyant=True,
        steady=True,
        multicomponent=False,
        reference_temperature_k=293.15,
        buoyancy_model='incompressiblePerfectGas',
        ambient_co2_ppm=420.0,
        co2_diffusivity=1.6e-5,
        turbulence_model=None,
        end_time=None,
        delta_t=None,
        write_interval=None,
        n_non_orthogonal_correctors=1,
        dialect='foundation_v13',
        n_processors=1,
    ):
        self.buoyant = bool(buoyant)
        self.steady = bool(steady)
        self.multicomponent = bool(multicomponent)
        self.reference_temperature_k = float_strictly_positive(
            reference_temperature_k, 'reference_temperature_k'
        )
        if buoyancy_model not in BUOYANCY_MODELS:
            raise ValueError(
                'Invalid buoyancy_model for IndoorCO2Recipe: {!r}.'.format(buoyancy_model)
            )
        self.buoyancy_model = buoyancy_model
        self.ambient_co2_ppm = float_positive(ambient_co2_ppm, 'ambient_co2_ppm')
        self.co2_diffusivity = float_strictly_positive(co2_diffusivity, 'co2_diffusivity')
        self.turbulence_model = (
            turbulence_model if turbulence_model is not None else RNGKEpsilon()
        )
        if end_time is None:
            if self.steady:
                self.end_time = 1500.0 if (self.buoyant or self.multicomponent) else 1000.0
            else:
                self.end_time = 60.0
        else:
            self.end_time = float_strictly_positive(end_time, 'end_time')
        if delta_t is None:
            self.delta_t = 1.0 if self.steady else 0.1
        else:
            self.delta_t = float_strictly_positive(delta_t, 'delta_t')
        if write_interval is None:
            self.write_interval = (
                _steady_write_interval(self.end_time, self.delta_t)
                if self.steady
                else max(1.0, self.end_time / 10.0)
            )
        else:
            self.write_interval = float_strictly_positive(write_interval, 'write_interval')
        self.n_non_orthogonal_correctors = int_in_range(
            n_non_orthogonal_correctors, 0, 10, 'n_non_orthogonal_correctors'
        )
        if dialect not in VALID_DIALECTS:
            raise ValueError(
                'Invalid dialect {!r}. Choose from: {}'.format(dialect, ', '.join(VALID_DIALECTS))
            )
        self.dialect = dialect
        self.n_processors = int_in_range(n_processors, 1, 4096, 'n_processors')

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'IndoorCO2Recipe':
            raise ValueError(
                'Expected IndoorCO2Recipe dict, got type={!r}.'.format(data.get('type'))
            )
        turb = (
            TurbulenceModel.from_dict(data['turbulence_model'])
            if data.get('turbulence_model')
            else RNGKEpsilon()
        )
        return cls(
            buoyant=data.get('buoyant', True),
            steady=data.get('steady', True),
            multicomponent=data.get('multicomponent', False),
            reference_temperature_k=data.get('reference_temperature_k', 293.15),
            buoyancy_model=data.get('buoyancy_model', 'incompressiblePerfectGas'),
            ambient_co2_ppm=data.get('ambient_co2_ppm', 420.0),
            co2_diffusivity=data.get('co2_diffusivity', 1.6e-5),
            turbulence_model=turb,
            end_time=data.get('end_time'),
            delta_t=data.get('delta_t'),
            write_interval=data.get('write_interval'),
            n_non_orthogonal_correctors=data.get('n_non_orthogonal_correctors', 1),
            dialect=data.get('dialect', 'foundation_v13'),
            n_processors=data.get('n_processors', 1),
        )

    def to_solver_settings(self):
        """Convert this IndoorCO2Recipe into a SolverSettings object."""
        is_foundation = self.dialect.startswith('foundation')
        turb_field = 'omega' if isinstance(self.turbulence_model, KOmegaSST) else 'epsilon'
        eff_buoyant = self.buoyant or self.multicomponent

        if self.multicomponent:
            solver = (
                'multicomponentFluid'
                if is_foundation
                else ('buoyantSimpleFoam' if self.steady else 'buoyantPimpleFoam')
            )
            bm = 'perfectGas' if self.buoyancy_model == 'none' else self.buoyancy_model
        elif self.buoyant:
            if is_foundation:
                solver = 'fluid'
            elif self.steady:
                solver = (
                    'buoyantBoussinesqSimpleFoam'
                    if self.buoyancy_model == 'boussinesq'
                    else 'buoyantSimpleFoam'
                )
            else:
                solver = 'buoyantPimpleFoam'
            bm = (
                'incompressiblePerfectGas'
                if self.buoyancy_model == 'none'
                else self.buoyancy_model
            )
        else:
            if is_foundation:
                solver = 'incompressibleFluid'
            else:
                solver = 'simpleFoam' if self.steady else 'pimpleFoam'
            bm = 'none'

        if eff_buoyant:
            res = {'p_rgh': 1e-4, 'U': 1e-4, 'h': 1e-4, 'CO2': 1e-4, 'k': 1e-4, turb_field: 1e-4}
            rel = {
                'p_rgh': 0.7,
                'rho': 1.0,
                'U': 0.3,
                'h': 0.3,
                'CO2': 0.7,
                'k': 0.7,
                turb_field: 0.7,
            }
        else:
            res = {'p': 1e-4, 'U': 1e-4, 'CO2': 1e-4, 'k': 1e-4, turb_field: 1e-4}
            rel = {'p': 0.3, 'U': 0.7, 'CO2': 0.7, 'k': 0.7, turb_field: 0.7}

        return SolverSettings(
            solver=solver,
            dialect=self.dialect,
            steady=self.steady,
            end_time=self.end_time,
            delta_t=self.delta_t,
            write_interval=self.write_interval,
            turbulence_model=self.turbulence_model.duplicate(),
            fluid_properties=FluidProperties(
                reference_temperature_k=self.reference_temperature_k,
                buoyancy_model=bm,
            ),
            residual_controls=res,
            relaxation_factors=rel,
            n_non_orthogonal_correctors=self.n_non_orthogonal_correctors,
            init_with_potential_foam=False,
            schemes_preset='standard_second_order',
            n_processors=self.n_processors,
            co2_transport=True,
            ambient_co2_ppm=self.ambient_co2_ppm,
            co2_diffusivity=self.co2_diffusivity,
        )

    def to_dict(self):
        return {
            'type': 'IndoorCO2Recipe',
            'buoyant': self.buoyant,
            'steady': self.steady,
            'multicomponent': self.multicomponent,
            'reference_temperature_k': self.reference_temperature_k,
            'buoyancy_model': self.buoyancy_model,
            'ambient_co2_ppm': self.ambient_co2_ppm,
            'co2_diffusivity': self.co2_diffusivity,
            'turbulence_model': self.turbulence_model.to_dict(),
            'end_time': self.end_time,
            'delta_t': self.delta_t,
            'write_interval': self.write_interval,
            'n_non_orthogonal_correctors': self.n_non_orthogonal_correctors,
            'dialect': self.dialect,
            'n_processors': self.n_processors,
        }

    def __eq__(self, other):
        return isinstance(other, IndoorCO2Recipe) and self.to_dict() == other.to_dict()

    def __ne__(self, other):
        return not self.__eq__(other)

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'IndoorCO2Recipe(buoyant={}, steady={}, multicomponent={}, ambCO2={}ppm)'.format(
            self.buoyant, self.steady, self.multicomponent, self.ambient_co2_ppm
        )


__all__ = [
    'SUPPORTED_SOLVERS',
    'VALID_SOLVERS',
    'REGION_SOLVERS',
    'MESHING_STRATEGIES',
    'TurbulenceModel',
    'Laminar',
    'KEpsilon',
    'RNGKEpsilon',
    'RealizableKE',
    'KOmegaSST',
    'SpalartAllmaras',
    'WALE',
    'FluidProperties',
    'SolidMaterial',
    'RegionSpec',
    'MultiRegionSettings',
    'SolverSettings',
    'OutdoorWindRecipe',
    'IndoorAirflowRecipe',
    'IndoorBuoyancyRecipe',
    'IndoorCO2Recipe',
]
