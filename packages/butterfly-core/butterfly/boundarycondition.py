# coding: utf-8
"""Typed physics-level CFD boundary condition hierarchy."""
from ladybug_geometry.geometry3d.pointvector import Vector3D

from ._lockable import lockable
from .geometry import coerce_vector3d
from .typing import (
    float_in_range, float_positive, float_strictly_positive, is_text, valid_identifier,
)


@lockable
class BoundaryCondition(object):
    """Abstract base class for all Butterfly boundary conditions."""
    __slots__ = ('_locked',)

    def __init__(self):
        self._locked = False

    @classmethod
    def from_dict(cls, data):
        """Deserialize any BoundaryCondition subclass using its ``type`` discriminator."""
        if not isinstance(data, dict) or 'type' not in data:
            raise ValueError('BoundaryCondition dict must contain a "type" key.')
        bc_type = data['type']
        bc_cls = _BC_REGISTRY.get(bc_type)
        if bc_cls is None:
            raise ValueError(
                'Unknown BoundaryCondition type {!r}. Supported: {}'.format(
                    bc_type, ', '.join(sorted(_BC_REGISTRY.keys()))
                )
            )
        return bc_cls._from_dict_impl(data)

    @classmethod
    def _from_dict_impl(cls, data):
        raise NotImplementedError

    def to_dict(self):
        raise NotImplementedError

    def duplicate(self):
        return self.__copy__()

    def __copy__(self):
        return self.__class__._from_dict_impl(self.to_dict())

    def __eq__(self, other):
        return isinstance(other, self.__class__) and self.to_dict() == other.to_dict()

    def __ne__(self, other):
        return not self.__eq__(other)

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return '{}()'.format(self.__class__.__name__)


@lockable
class WallBC(BoundaryCondition):
    """Wall boundary condition (no-slip or slip, roughness, thermal metadata).

    Args:
        no_slip: True for standard no-slip wall, False for slip wall. (Default: True).
        roughness_z0: Optional aerodynamic roughness length z0 in meters (for outdoor
            atmospheric ground surfaces).
        roughness_ks: Optional Nikuradse sand-grain roughness height Ks in meters.
        roughness_cs: Roughness constant Cs (typically 0.5). (Default: 0.5).
        temperature_k: Optional fixed wall temperature in Kelvin. None = adiabatic
            unless ``heat_flux_w_m2`` is specified.
        heat_flux_w_m2: Optional fixed wall heat flux in W/m2 (positive into fluid).
        emissivity: Longwave surface emissivity in [0, 1]. (Default: 0.9).
        solar_absorptance: Shortwave solar absorptance in [0, 1]. (Default: 0.7).
    """
    __slots__ = (
        '_no_slip', '_roughness_z0', '_roughness_ks', '_roughness_cs',
        '_temperature_k', '_heat_flux_w_m2', '_emissivity', '_solar_absorptance',
    )

    def __init__(
        self,
        no_slip=True,
        roughness_z0=None,
        roughness_ks=None,
        roughness_cs=0.5,
        temperature_k=None,
        heat_flux_w_m2=None,
        emissivity=0.9,
        solar_absorptance=0.7,
    ):
        super(WallBC, self).__init__()
        self.no_slip = no_slip
        self.roughness_z0 = roughness_z0
        self.roughness_ks = roughness_ks
        self.roughness_cs = roughness_cs
        self.temperature_k = temperature_k
        self.heat_flux_w_m2 = heat_flux_w_m2
        self.emissivity = emissivity
        self.solar_absorptance = solar_absorptance

    @property
    def no_slip(self):
        return self._no_slip

    @no_slip.setter
    def no_slip(self, value):
        self._no_slip = bool(value)

    @property
    def roughness_z0(self):
        return self._roughness_z0

    @roughness_z0.setter
    def roughness_z0(self, value):
        self._roughness_z0 = None if value is None else float_positive(value, 'roughness_z0')

    @property
    def roughness_ks(self):
        return self._roughness_ks

    @roughness_ks.setter
    def roughness_ks(self, value):
        self._roughness_ks = None if value is None else float_positive(value, 'roughness_ks')

    @property
    def roughness_cs(self):
        return self._roughness_cs

    @roughness_cs.setter
    def roughness_cs(self, value):
        val = float_in_range(value, 0.0, 1.0, 'roughness_cs')
        if val <= 0.0:
            raise ValueError('Input roughness_cs must be > 0 and <= 1.0. Got {}.'.format(value))
        self._roughness_cs = val

    @property
    def temperature_k(self):
        return self._temperature_k

    @temperature_k.setter
    def temperature_k(self, value):
        self._temperature_k = None if value is None else float_strictly_positive(value, 'temperature_k')

    @property
    def heat_flux_w_m2(self):
        return self._heat_flux_w_m2

    @heat_flux_w_m2.setter
    def heat_flux_w_m2(self, value):
        self._heat_flux_w_m2 = None if value is None else float(value)

    @property
    def emissivity(self):
        return self._emissivity

    @emissivity.setter
    def emissivity(self, value):
        self._emissivity = float_in_range(value, 0.0, 1.0, 'emissivity')

    @property
    def solar_absorptance(self):
        return self._solar_absorptance

    @solar_absorptance.setter
    def solar_absorptance(self, value):
        self._solar_absorptance = float_in_range(value, 0.0, 1.0, 'solar_absorptance')

    @classmethod
    def _from_dict_impl(cls, data):
        return cls(
            no_slip=data.get('no_slip', True),
            roughness_z0=data.get('roughness_z0'),
            roughness_ks=data.get('roughness_ks'),
            roughness_cs=data.get('roughness_cs', 0.5),
            temperature_k=data.get('temperature_k'),
            heat_flux_w_m2=data.get('heat_flux_w_m2'),
            emissivity=data.get('emissivity', 0.9),
            solar_absorptance=data.get('solar_absorptance', 0.7),
        )

    def to_dict(self):
        return {
            'type': 'WallBC',
            'no_slip': self._no_slip,
            'roughness_z0': self._roughness_z0,
            'roughness_ks': self._roughness_ks,
            'roughness_cs': self._roughness_cs,
            'temperature_k': self._temperature_k,
            'heat_flux_w_m2': self._heat_flux_w_m2,
            'emissivity': self._emissivity,
            'solar_absorptance': self._solar_absorptance,
        }

    def __repr__(self):
        return 'WallBC(no_slip={}, T={}K, z0={})'.format(
            self._no_slip, self._temperature_k, self._roughness_z0
        )


class VelocityProfile(object):
    """Spatial multiplier of a reference velocity along a line, in metres.

    With positions, factors are linearly interpolated table ordinates.
    Otherwise they are polynomial coefficients, beginning with the constant.
    """
    __slots__ = ('direction', 'factors', 'positions', 'origin')

    def __init__(self, direction, factors, positions=None, origin=0):
        axis = coerce_vector3d(direction, 'profile direction')
        float_strictly_positive(axis.magnitude, 'profile axis length')
        self.direction = axis.normalize()
        self.origin = float_in_range(origin, input_name='origin')
        self.factors = tuple(float_in_range(x, input_name='factor') for x in factors)
        if not self.factors:
            raise ValueError('Provide a profile coefficient or table.')
        self.positions = None
        if positions is not None:
            pts = tuple(float_in_range(x, input_name='position') for x in positions)
            if len(pts) != len(self.factors) or len(pts) < 2 or any(
                    a >= b for a, b in zip(pts, pts[1:])):
                raise ValueError('Provide a factor at each of two or more increasing positions.')
            self.positions = pts

    def to_dict(self):
        return dict(type='VelocityProfile', direction=self.direction.to_dict(),
                    factors=list(self.factors), origin=self.origin,
                    positions=list(self.positions) if self.positions else None)

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'VelocityProfile':
            raise ValueError('Expected VelocityProfile.')
        return cls(data['direction'], data['factors'], data.get('positions'), data.get('origin', 0))


@lockable
class VelocityInletBC(BoundaryCondition):
    """Fixed velocity inlet boundary condition (HVAC diffusers, ducts, uniform inlets).

    Args:
        velocity: Inlet velocity Vector3D (or 3-tuple) in m/s.
        temperature_k: Inlet air temperature in Kelvin. (Default: 293.15).
        turbulence_intensity: Turbulence intensity fraction in (0, 1]. (Default: 0.05).
        mixing_length: Turbulence mixing length in meters (> 0). (Default: 0.1).
        humidity_ratio: Optional specific humidity in kg/kg.
        co2_ppm: Optional inlet CO2 concentration in ppm (>= 0).
    """
    __slots__ = (
        '_velocity', '_temperature_k', '_turbulence_intensity',
        '_mixing_length', '_humidity_ratio', '_co2_ppm', '_profile',
    )

    def __init__(
        self,
        velocity=Vector3D(1.0, 0.0, 0.0),
        temperature_k=293.15,
        turbulence_intensity=0.05,
        mixing_length=0.1,
        humidity_ratio=None,
        co2_ppm=None,
        profile=None,
    ):
        super(VelocityInletBC, self).__init__()
        self.velocity = velocity
        self.temperature_k = temperature_k
        self.turbulence_intensity = turbulence_intensity
        self.mixing_length = mixing_length
        self.humidity_ratio = humidity_ratio
        self.co2_ppm = co2_ppm
        self.profile = profile

    @property
    def profile(self):
        return self._profile

    @profile.setter
    def profile(self, value):
        if value is not None and not isinstance(value, VelocityProfile):
            raise TypeError('Expected a VelocityProfile.')
        self._profile = value

    @property
    def velocity(self):
        return self._velocity

    @velocity.setter
    def velocity(self, value):
        self._velocity = coerce_vector3d(value, 'velocity')

    @property
    def temperature_k(self):
        return self._temperature_k

    @temperature_k.setter
    def temperature_k(self, value):
        self._temperature_k = float_strictly_positive(value, 'temperature_k')

    @property
    def turbulence_intensity(self):
        return self._turbulence_intensity

    @turbulence_intensity.setter
    def turbulence_intensity(self, value):
        self._turbulence_intensity = float_in_range(value, 0.0, 1.0, 'turbulence_intensity')

    @property
    def mixing_length(self):
        return self._mixing_length

    @mixing_length.setter
    def mixing_length(self, value):
        self._mixing_length = float_strictly_positive(value, 'mixing_length')

    @property
    def humidity_ratio(self):
        return self._humidity_ratio

    @humidity_ratio.setter
    def humidity_ratio(self, value):
        self._humidity_ratio = (
            None if value is None else float_in_range(value, 0.0, 1.0, 'humidity_ratio')
        )

    @property
    def co2_ppm(self):
        return self._co2_ppm

    @co2_ppm.setter
    def co2_ppm(self, value):
        self._co2_ppm = None if value is None else float_positive(value, 'co2_ppm')

    @classmethod
    def _from_dict_impl(cls, data):
        return cls(
            velocity=coerce_vector3d(data['velocity'], 'velocity'),
            profile=VelocityProfile.from_dict(data['profile']) if data.get('profile') else None,
            temperature_k=data.get('temperature_k', 293.15),
            turbulence_intensity=data.get('turbulence_intensity', 0.05),
            mixing_length=data.get('mixing_length', 0.1),
            humidity_ratio=data.get('humidity_ratio'),
            co2_ppm=data.get('co2_ppm'),
        )

    def to_dict(self):
        d = {
            'type': 'VelocityInletBC',
            'velocity': self._velocity.to_dict(),
            'temperature_k': self._temperature_k,
            'turbulence_intensity': self._turbulence_intensity,
            'mixing_length': self._mixing_length,
            'humidity_ratio': self._humidity_ratio,
        }
        if self._profile is not None:
            d['profile'] = self._profile.to_dict()
        if self._co2_ppm is not None:
            d['co2_ppm'] = self._co2_ppm
        return d

    def __repr__(self):
        return 'VelocityInletBC(U={}, T={}K)'.format(self._velocity, self._temperature_k)


@lockable
class ABLInletBC(BoundaryCondition):
    """Atmospheric Boundary Layer (ABL) logarithmic wind profile inlet.

    Args:
        reference_velocity: Reference wind speed Uref [m/s] at reference_height.
        reference_height: Reference height Zref [m] (default 10.0 m).
        roughness_z0: Aerodynamic roughness length z0 [m] (default 0.1 m).
        ground_z: Ground plane Z elevation [m] (default 0.0 m).
        flow_direction: Horizontal wind flow direction Vector3D (normalized).
        z_direction: Vertical up direction Vector3D (default (0, 0, 1)).
        temperature_k: Ambient air temperature [K] (default 293.15).
        c1: Yang et al. TKE profile constant C1 (default 0.0).
        c2: Yang et al. TKE profile constant C2 (default 1.0).
        humidity_ratio: Optional ambient specific humidity [kg/kg].
        co2_ppm: Optional ambient CO2 concentration in ppm (>= 0).
    """
    __slots__ = (
        '_reference_velocity', '_reference_height', '_roughness_z0', '_ground_z',
        '_flow_direction', '_z_direction', '_temperature_k', '_c1', '_c2',
        '_humidity_ratio', '_co2_ppm',
    )

    def __init__(
        self,
        reference_velocity=5.0,
        reference_height=10.0,
        roughness_z0=0.1,
        ground_z=0.0,
        flow_direction=Vector3D(1.0, 0.0, 0.0),
        z_direction=Vector3D(0.0, 0.0, 1.0),
        temperature_k=293.15,
        c1=0.0,
        c2=1.0,
        humidity_ratio=None,
        co2_ppm=None,
    ):
        super(ABLInletBC, self).__init__()
        self.reference_velocity = reference_velocity
        self.reference_height = reference_height
        self.roughness_z0 = roughness_z0
        self.ground_z = ground_z
        self.flow_direction = flow_direction
        self.z_direction = z_direction
        self.temperature_k = temperature_k
        self.c1 = c1
        self.c2 = c2
        self.humidity_ratio = humidity_ratio
        self.co2_ppm = co2_ppm

    @property
    def reference_velocity(self):
        return self._reference_velocity

    @reference_velocity.setter
    def reference_velocity(self, value):
        self._reference_velocity = float_strictly_positive(value, 'reference_velocity')

    @property
    def reference_height(self):
        return self._reference_height

    @reference_height.setter
    def reference_height(self, value):
        self._reference_height = float_strictly_positive(value, 'reference_height')

    @property
    def roughness_z0(self):
        return self._roughness_z0

    @roughness_z0.setter
    def roughness_z0(self, value):
        self._roughness_z0 = float_strictly_positive(value, 'roughness_z0')

    @property
    def ground_z(self):
        return self._ground_z

    @ground_z.setter
    def ground_z(self, value):
        self._ground_z = float(value)

    @property
    def flow_direction(self):
        return self._flow_direction

    @flow_direction.setter
    def flow_direction(self, value):
        vec = coerce_vector3d(value, 'flow_direction')
        if vec.magnitude == 0:
            raise ValueError('flow_direction cannot be the zero vector.')
        self._flow_direction = vec if abs(vec.magnitude - 1.0) <= 1e-12 else vec.normalize()

    @property
    def z_direction(self):
        return self._z_direction

    @z_direction.setter
    def z_direction(self, value):
        vec = coerce_vector3d(value, 'z_direction')
        if vec.magnitude == 0:
            raise ValueError('z_direction cannot be the zero vector.')
        self._z_direction = vec if abs(vec.magnitude - 1.0) <= 1e-12 else vec.normalize()

    @property
    def temperature_k(self):
        return self._temperature_k

    @temperature_k.setter
    def temperature_k(self, value):
        self._temperature_k = float_strictly_positive(value, 'temperature_k')

    @property
    def c1(self):
        return self._c1

    @c1.setter
    def c1(self, value):
        self._c1 = float(value)

    @property
    def c2(self):
        return self._c2

    @c2.setter
    def c2(self, value):
        self._c2 = float(value)

    @property
    def humidity_ratio(self):
        return self._humidity_ratio

    @humidity_ratio.setter
    def humidity_ratio(self, value):
        self._humidity_ratio = (
            None if value is None else float_in_range(value, 0.0, 1.0, 'humidity_ratio')
        )

    @property
    def co2_ppm(self):
        return self._co2_ppm

    @co2_ppm.setter
    def co2_ppm(self, value):
        self._co2_ppm = None if value is None else float_positive(value, 'co2_ppm')

    @classmethod
    def _from_dict_impl(cls, data):
        return cls(
            reference_velocity=data.get('reference_velocity', 5.0),
            reference_height=data.get('reference_height', 10.0),
            roughness_z0=data.get('roughness_z0', 0.1),
            ground_z=data.get('ground_z', 0.0),
            flow_direction=coerce_vector3d(
                data.get('flow_direction', Vector3D(1.0, 0.0, 0.0)), 'flow_direction'
            ),
            z_direction=coerce_vector3d(
                data.get('z_direction', Vector3D(0.0, 0.0, 1.0)), 'z_direction'
            ),
            temperature_k=data.get('temperature_k', 293.15),
            c1=data.get('c1', 0.0),
            c2=data.get('c2', 1.0),
            humidity_ratio=data.get('humidity_ratio'),
            co2_ppm=data.get('co2_ppm'),
        )

    def to_dict(self):
        d = {
            'type': 'ABLInletBC',
            'reference_velocity': self._reference_velocity,
            'reference_height': self._reference_height,
            'roughness_z0': self._roughness_z0,
            'ground_z': self._ground_z,
            'flow_direction': self._flow_direction.to_dict(),
            'z_direction': self._z_direction.to_dict(),
            'temperature_k': self._temperature_k,
            'c1': self._c1,
            'c2': self._c2,
            'humidity_ratio': self._humidity_ratio,
        }
        if self._co2_ppm is not None:
            d['co2_ppm'] = self._co2_ppm
        return d

    def __repr__(self):
        return 'ABLInletBC(Uref={}m/s, Zref={}m, z0={}m)'.format(
            self._reference_velocity, self._reference_height, self._roughness_z0
        )


@lockable
class PressureOutletBC(BoundaryCondition):
    """Fixed-pressure outlet boundary condition with optional backflow prevention."""
    __slots__ = (
        '_gauge_pressure', '_temperature_k', '_backflow_prevention', '_humidity_ratio',
        '_co2_ppm',
    )

    def __init__(
        self,
        gauge_pressure=0.0,
        temperature_k=293.15,
        backflow_prevention=True,
        humidity_ratio=None,
        co2_ppm=None,
    ):
        super(PressureOutletBC, self).__init__()
        self.gauge_pressure = gauge_pressure
        self.temperature_k = temperature_k
        self.backflow_prevention = backflow_prevention
        self.humidity_ratio = humidity_ratio
        self.co2_ppm = co2_ppm

    @property
    def gauge_pressure(self):
        return self._gauge_pressure

    @gauge_pressure.setter
    def gauge_pressure(self, value):
        self._gauge_pressure = float(value)

    @property
    def temperature_k(self):
        return self._temperature_k

    @temperature_k.setter
    def temperature_k(self, value):
        self._temperature_k = float_strictly_positive(value, 'temperature_k')

    @property
    def backflow_prevention(self):
        return self._backflow_prevention

    @backflow_prevention.setter
    def backflow_prevention(self, value):
        self._backflow_prevention = bool(value)

    @property
    def humidity_ratio(self):
        return self._humidity_ratio

    @humidity_ratio.setter
    def humidity_ratio(self, value):
        self._humidity_ratio = (
            None if value is None else float_in_range(value, 0.0, 1.0, 'humidity_ratio')
        )

    @property
    def co2_ppm(self):
        return self._co2_ppm

    @co2_ppm.setter
    def co2_ppm(self, value):
        self._co2_ppm = None if value is None else float_positive(value, 'co2_ppm')

    @classmethod
    def _from_dict_impl(cls, data):
        return cls(
            gauge_pressure=data.get('gauge_pressure', 0.0),
            temperature_k=data.get('temperature_k', 293.15),
            backflow_prevention=data.get('backflow_prevention', True),
            humidity_ratio=data.get('humidity_ratio'),
            co2_ppm=data.get('co2_ppm'),
        )

    def to_dict(self):
        d = {
            'type': 'PressureOutletBC',
            'gauge_pressure': self._gauge_pressure,
            'temperature_k': self._temperature_k,
            'backflow_prevention': self._backflow_prevention,
            'humidity_ratio': self._humidity_ratio,
        }
        if self._co2_ppm is not None:
            d['co2_ppm'] = self._co2_ppm
        return d

    def __repr__(self):
        return 'PressureOutletBC(p={}, backflow_prevention={})'.format(
            self._gauge_pressure, self._backflow_prevention
        )


@lockable
class OpeningBC(BoundaryCondition):
    """Bidirectional natural ventilation / pressure opening (totalPressure + pressureInletOutletVelocity)."""
    __slots__ = (
        '_total_pressure', '_ambient_temperature_k', '_discharge_coefficient',
        '_humidity_ratio', '_co2_ppm',
    )

    def __init__(
        self,
        total_pressure=0.0,
        ambient_temperature_k=293.15,
        discharge_coefficient=None,
        humidity_ratio=None,
        co2_ppm=None,
    ):
        super(OpeningBC, self).__init__()
        self.total_pressure = total_pressure
        self.ambient_temperature_k = ambient_temperature_k
        self.discharge_coefficient = discharge_coefficient
        self.humidity_ratio = humidity_ratio
        self.co2_ppm = co2_ppm

    @property
    def total_pressure(self):
        return self._total_pressure

    @total_pressure.setter
    def total_pressure(self, value):
        self._total_pressure = float(value)

    @property
    def ambient_temperature_k(self):
        return self._ambient_temperature_k

    @ambient_temperature_k.setter
    def ambient_temperature_k(self, value):
        self._ambient_temperature_k = float_strictly_positive(value, 'ambient_temperature_k')

    @property
    def discharge_coefficient(self):
        return self._discharge_coefficient

    @discharge_coefficient.setter
    def discharge_coefficient(self, value):
        if value is None:
            self._discharge_coefficient = None
        else:
            val = float_in_range(value, 0.0, 1.0, 'discharge_coefficient')
            if val <= 0.0:
                raise ValueError(
                    'Input discharge_coefficient must be > 0 and <= 1.0. Got {}.'.format(value)
                )
            self._discharge_coefficient = val

    @property
    def humidity_ratio(self):
        return self._humidity_ratio

    @humidity_ratio.setter
    def humidity_ratio(self, value):
        self._humidity_ratio = (
            None if value is None else float_in_range(value, 0.0, 1.0, 'humidity_ratio')
        )

    @property
    def co2_ppm(self):
        return self._co2_ppm

    @co2_ppm.setter
    def co2_ppm(self, value):
        self._co2_ppm = None if value is None else float_positive(value, 'co2_ppm')

    @classmethod
    def _from_dict_impl(cls, data):
        return cls(
            total_pressure=data.get('total_pressure', 0.0),
            ambient_temperature_k=data.get('ambient_temperature_k', 293.15),
            discharge_coefficient=data.get('discharge_coefficient'),
            humidity_ratio=data.get('humidity_ratio'),
            co2_ppm=data.get('co2_ppm'),
        )

    def to_dict(self):
        d = {
            'type': 'OpeningBC',
            'total_pressure': self._total_pressure,
            'ambient_temperature_k': self._ambient_temperature_k,
            'discharge_coefficient': self._discharge_coefficient,
            'humidity_ratio': self._humidity_ratio,
        }
        if self._co2_ppm is not None:
            d['co2_ppm'] = self._co2_ppm
        return d

    def __repr__(self):
        return 'OpeningBC(p0={}, Tamb={}K)'.format(
            self._total_pressure, self._ambient_temperature_k
        )


@lockable
class SymmetryBC(BoundaryCondition):
    """Symmetry boundary condition (symmetryPlane if planar, else symmetry)."""
    __slots__ = ('_planar',)

    def __init__(self, planar=True):
        super(SymmetryBC, self).__init__()
        self.planar = planar

    @property
    def planar(self):
        return self._planar

    @planar.setter
    def planar(self, value):
        self._planar = bool(value)

    @classmethod
    def _from_dict_impl(cls, data):
        return cls(planar=data.get('planar', True))

    def to_dict(self):
        return {
            'type': 'SymmetryBC',
            'planar': self._planar,
        }

    def __repr__(self):
        return 'SymmetryBC(planar={})'.format(self._planar)


@lockable
class EmptyBC(BoundaryCondition):
    """2D empty boundary condition for front/back faces of 2D domains."""
    __slots__ = ()

    @classmethod
    def _from_dict_impl(cls, data):
        return cls()

    def to_dict(self):
        return {'type': 'EmptyBC'}


@lockable
class CoupledThermalBC(BoundaryCondition):
    """Coupled thermal / multi-region / external convective wall boundary condition."""
    __slots__ = (
        '_neighbor_region', '_thermal_resistance', '_heat_transfer_coefficient',
        '_ambient_temperature_k', '_emissivity', '_solar_absorptance',
        '_moisture_coupled',
    )

    def __init__(
        self,
        neighbor_region='solid',
        thermal_resistance=0.0,
        heat_transfer_coefficient=None,
        ambient_temperature_k=None,
        emissivity=0.9,
        solar_absorptance=0.7,
        moisture_coupled=False,
    ):
        super(CoupledThermalBC, self).__init__()
        self.neighbor_region = neighbor_region
        self.thermal_resistance = thermal_resistance
        self.heat_transfer_coefficient = heat_transfer_coefficient
        self.ambient_temperature_k = ambient_temperature_k
        self.emissivity = emissivity
        self.solar_absorptance = solar_absorptance
        self.moisture_coupled = moisture_coupled

    @property
    def neighbor_region(self):
        return self._neighbor_region

    @neighbor_region.setter
    def neighbor_region(self, value):
        if not is_text(value) or not value.strip():
            raise ValueError('neighbor_region must be a non-empty string.')
        self._neighbor_region = value.strip()

    @property
    def thermal_resistance(self):
        return self._thermal_resistance

    @thermal_resistance.setter
    def thermal_resistance(self, value):
        self._thermal_resistance = float_positive(value, 'thermal_resistance')

    @property
    def heat_transfer_coefficient(self):
        return self._heat_transfer_coefficient

    @heat_transfer_coefficient.setter
    def heat_transfer_coefficient(self, value):
        self._heat_transfer_coefficient = (
            None if value is None else float_positive(value, 'heat_transfer_coefficient')
        )

    @property
    def ambient_temperature_k(self):
        return self._ambient_temperature_k

    @ambient_temperature_k.setter
    def ambient_temperature_k(self, value):
        self._ambient_temperature_k = (
            None if value is None else float_strictly_positive(value, 'ambient_temperature_k')
        )

    @property
    def emissivity(self):
        return self._emissivity

    @emissivity.setter
    def emissivity(self, value):
        self._emissivity = float_in_range(value, 0.0, 1.0, 'emissivity')

    @property
    def solar_absorptance(self):
        return self._solar_absorptance

    @solar_absorptance.setter
    def solar_absorptance(self, value):
        self._solar_absorptance = float_in_range(value, 0.0, 1.0, 'solar_absorptance')

    @property
    def moisture_coupled(self):
        return self._moisture_coupled

    @moisture_coupled.setter
    def moisture_coupled(self, value):
        self._moisture_coupled = bool(value)

    @classmethod
    def _from_dict_impl(cls, data):
        return cls(
            neighbor_region=data.get('neighbor_region', 'solid'),
            thermal_resistance=data.get('thermal_resistance', 0.0),
            heat_transfer_coefficient=data.get('heat_transfer_coefficient'),
            ambient_temperature_k=data.get('ambient_temperature_k'),
            emissivity=data.get('emissivity', 0.9),
            solar_absorptance=data.get('solar_absorptance', 0.7),
            moisture_coupled=data.get('moisture_coupled', False),
        )

    def to_dict(self):
        return {
            'type': 'CoupledThermalBC',
            'neighbor_region': self._neighbor_region,
            'thermal_resistance': self._thermal_resistance,
            'heat_transfer_coefficient': self._heat_transfer_coefficient,
            'ambient_temperature_k': self._ambient_temperature_k,
            'emissivity': self._emissivity,
            'solar_absorptance': self._solar_absorptance,
            'moisture_coupled': self._moisture_coupled,
        }

    def __repr__(self):
        return 'CoupledThermalBC(neighbor_region={!r}, moisture_coupled={})'.format(
            self._neighbor_region, self._moisture_coupled
        )


def _schofield_bmr_mj_day(body_mass_kg, age, sex):
    """Schofield (1985) / Persily & De Jonge (2017) Basal Metabolic Rate in MJ/day."""
    sex_norm = str(sex).strip().lower()
    if sex_norm not in ('male', 'female', 'average'):
        raise ValueError(
            'Invalid sex {!r}. Choose from "male", "female", or "average".'.format(sex)
        )

    def _male(m, a):
        if a < 3.0:
            return 0.249 * m - 0.127
        if a < 10.0:
            return 0.095 * m + 2.110
        if a < 18.0:
            return 0.074 * m + 2.754
        if a < 30.0:
            return 0.063 * m + 2.896
        if a < 60.0:
            return 0.048 * m + 3.653
        return 0.049 * m + 2.459

    def _female(m, a):
        if a < 3.0:
            return 0.244 * m - 0.130
        if a < 10.0:
            return 0.085 * m + 2.033
        if a < 18.0:
            return 0.056 * m + 2.898
        if a < 30.0:
            return 0.062 * m + 2.036
        if a < 60.0:
            return 0.034 * m + 3.538
        return 0.038 * m + 2.755

    if sex_norm == 'male':
        return max(0.5, _male(body_mass_kg, age))
    if sex_norm == 'female':
        return max(0.5, _female(body_mass_kg, age))
    return max(0.5, 0.5 * (_male(body_mass_kg, age) + _female(body_mass_kg, age)))


@lockable
class HumanRespirationBC(BoundaryCondition):
    """Occupant mouth/nose respiration BC (Carbonfly Persily & De Jonge 2017 model).

    Args:
        co2_ppm: Exhaled CO2 concentration in ppm (default: 38000.0).
        breathing_rate_l_min: Pulmonary minute ventilation in L/min (default: 8.0).
        exhale_temp_k: Exhaled air temperature in Kelvin (default: 307.15 K / 34 C).
        mouth_area_m2: Effective mouth/nostril opening area in m2 (default: 0.0002).
        direction: Unit exhalation jet direction Vector3D (default: (1, 0, 0)).
        breathing_frequency_hz: Breathing cycle frequency in Hz (default: 0.25 Hz = 15 bpm).
        transient_sinusoidal: If True, emit Carbonfly-style transient sinusoidal
            codedFixedValue breathing cycle on U; otherwise steady mean jet.
        activity_met: Occupant metabolic activity level in met (default: 1.2).
        body_heat_flux_w_m2: Optional occupant body sensible heat flux in W/m2.
    """
    __slots__ = (
        '_co2_ppm', '_breathing_rate_l_min', '_exhale_temp_k', '_mouth_area_m2',
        '_direction', '_breathing_frequency_hz', '_transient_sinusoidal',
        '_activity_met', '_body_heat_flux_w_m2',
    )

    def __init__(
        self,
        co2_ppm=38000.0,
        breathing_rate_l_min=8.0,
        exhale_temp_k=307.15,
        mouth_area_m2=0.0002,
        direction=Vector3D(1.0, 0.0, 0.0),
        breathing_frequency_hz=0.25,
        transient_sinusoidal=False,
        activity_met=1.2,
        body_heat_flux_w_m2=None,
    ):
        super(HumanRespirationBC, self).__init__()
        self.co2_ppm = co2_ppm
        self.breathing_rate_l_min = breathing_rate_l_min
        self.exhale_temp_k = exhale_temp_k
        self.mouth_area_m2 = mouth_area_m2
        self.direction = direction
        self.breathing_frequency_hz = breathing_frequency_hz
        self.transient_sinusoidal = transient_sinusoidal
        self.activity_met = activity_met
        self.body_heat_flux_w_m2 = body_heat_flux_w_m2

    @classmethod
    def from_persily_de_jonge(
        cls,
        activity_met=1.2,
        body_mass_kg=75.0,
        height_m=1.75,
        age=30,
        sex='average',
        direction=Vector3D(1.0, 0.0, 0.0),
        transient_sinusoidal=False,
        mouth_area_m2=0.0002,
        exhale_temp_k=307.15,
        breathing_frequency_hz=0.25,
        ambient_co2_ppm=420.0,
    ):
        """Construct a HumanRespirationBC from Persily & De Jonge (2017) physiology.

        Computes Schofield BMR (MJ/day) -> CO2 generation rate V_CO2 (L/s) at 20 C /
        101.325 kPa with RQ=0.85 -> minute ventilation (L/min) and mass-conserving
        exhaled CO2 ppm, plus Du Bois BSA sensible body heat flux (W/m2).
        """
        met = float_strictly_positive(activity_met, 'activity_met')
        mass = float_strictly_positive(body_mass_kg, 'body_mass_kg')
        height = float_strictly_positive(height_m, 'height_m')
        age_val = float_positive(age, 'age')
        amb_co2 = float_positive(ambient_co2_ppm, 'ambient_co2_ppm')

        bmr_mj_day = _schofield_bmr_mj_day(mass, age_val, sex)
        # Persily & De Jonge (2017) Eq. (5) at T=293.15 K, P=101.325 kPa, RQ=0.85
        rq = 0.85
        v_co2_l_s = rq * bmr_mj_day * met * (293.15 / 101.325) * 0.000211

        # Ventilatory equivalent V_E / V_CO2 (~26.5 at rest, ~25.0 at high met)
        vent_equiv = max(24.0, 27.0 - 0.5 * min(met, 4.0))
        breathing_rate_l_min = round(v_co2_l_s * 60.0 * vent_equiv, 4)

        # Mass-conserving exhaled CO2 ppm: V_E * (C_ex - C_amb) / 1e6 = V_CO2
        delta_co2_ppm = (v_co2_l_s * 60.0 / breathing_rate_l_min) * 1.0e6
        exhaled_co2_ppm = round(amb_co2 + delta_co2_ppm, 1)

        # Du Bois body surface area [m2] and sensible metabolic heat flux [W/m2]
        bsa_m2 = 0.202 * (mass ** 0.425) * (height ** 0.725)
        metabolic_power_w = (bmr_mj_day * 1.0e6 / 86400.0) * met
        sensible_heat_flux = round(0.65 * metabolic_power_w / bsa_m2, 2)

        return cls(
            co2_ppm=exhaled_co2_ppm,
            breathing_rate_l_min=breathing_rate_l_min,
            exhale_temp_k=exhale_temp_k,
            mouth_area_m2=mouth_area_m2,
            direction=direction,
            breathing_frequency_hz=breathing_frequency_hz,
            transient_sinusoidal=transient_sinusoidal,
            activity_met=met,
            body_heat_flux_w_m2=sensible_heat_flux,
        )

    @property
    def co2_ppm(self):
        return self._co2_ppm

    @co2_ppm.setter
    def co2_ppm(self, value):
        self._co2_ppm = float_positive(value, 'co2_ppm')

    @property
    def breathing_rate_l_min(self):
        return self._breathing_rate_l_min

    @breathing_rate_l_min.setter
    def breathing_rate_l_min(self, value):
        self._breathing_rate_l_min = float_strictly_positive(value, 'breathing_rate_l_min')

    @property
    def exhale_temp_k(self):
        return self._exhale_temp_k

    @exhale_temp_k.setter
    def exhale_temp_k(self, value):
        self._exhale_temp_k = float_strictly_positive(value, 'exhale_temp_k')

    @property
    def mouth_area_m2(self):
        return self._mouth_area_m2

    @mouth_area_m2.setter
    def mouth_area_m2(self, value):
        self._mouth_area_m2 = float_strictly_positive(value, 'mouth_area_m2')

    @property
    def direction(self):
        return self._direction

    @direction.setter
    def direction(self, value):
        vec = coerce_vector3d(value, 'direction')
        if vec.magnitude == 0:
            raise ValueError('direction cannot be the zero vector.')
        self._direction = vec if abs(vec.magnitude - 1.0) <= 1e-12 else vec.normalize()

    @property
    def breathing_frequency_hz(self):
        return self._breathing_frequency_hz

    @breathing_frequency_hz.setter
    def breathing_frequency_hz(self, value):
        self._breathing_frequency_hz = float_strictly_positive(value, 'breathing_frequency_hz')

    @property
    def transient_sinusoidal(self):
        return self._transient_sinusoidal

    @transient_sinusoidal.setter
    def transient_sinusoidal(self, value):
        self._transient_sinusoidal = bool(value)

    @property
    def activity_met(self):
        return self._activity_met

    @activity_met.setter
    def activity_met(self, value):
        self._activity_met = float_strictly_positive(value, 'activity_met')

    @property
    def body_heat_flux_w_m2(self):
        return self._body_heat_flux_w_m2

    @body_heat_flux_w_m2.setter
    def body_heat_flux_w_m2(self, value):
        self._body_heat_flux_w_m2 = (
            None if value is None else float_positive(value, 'body_heat_flux_w_m2')
        )

    @property
    def mean_jet_speed_m_s(self):
        """Mean exhalation jet speed [m/s] = (breathing_rate_l_min / 60000.0) / mouth_area_m2."""
        return (self._breathing_rate_l_min / 60000.0) / self._mouth_area_m2

    @property
    def co2_generation_rate_l_s(self):
        """Gross exhaled CO2 volumetric flow rate [L/s]."""
        return (self._breathing_rate_l_min / 60.0) * (self._co2_ppm / 1.0e6)

    @classmethod
    def _from_dict_impl(cls, data):
        return cls(
            co2_ppm=data.get('co2_ppm', 38000.0),
            breathing_rate_l_min=data.get('breathing_rate_l_min', 8.0),
            exhale_temp_k=data.get('exhale_temp_k', 307.15),
            mouth_area_m2=data.get('mouth_area_m2', 0.0002),
            direction=coerce_vector3d(
                data.get('direction', Vector3D(1.0, 0.0, 0.0)), 'direction'
            ),
            breathing_frequency_hz=data.get('breathing_frequency_hz', 0.25),
            transient_sinusoidal=data.get('transient_sinusoidal', False),
            activity_met=data.get('activity_met', 1.2),
            body_heat_flux_w_m2=data.get('body_heat_flux_w_m2'),
        )

    def to_dict(self):
        return {
            'type': 'HumanRespirationBC',
            'co2_ppm': self._co2_ppm,
            'breathing_rate_l_min': self._breathing_rate_l_min,
            'exhale_temp_k': self._exhale_temp_k,
            'mouth_area_m2': self._mouth_area_m2,
            'direction': self._direction.to_dict(),
            'breathing_frequency_hz': self._breathing_frequency_hz,
            'transient_sinusoidal': self._transient_sinusoidal,
            'activity_met': self._activity_met,
            'body_heat_flux_w_m2': self._body_heat_flux_w_m2,
        }

    def __repr__(self):
        return 'HumanRespirationBC(CO2={}ppm, V_E={}L/min, U_mean={:.2f}m/s)'.format(
            self._co2_ppm, self._breathing_rate_l_min, self.mean_jet_speed_m_s
        )


RECIRCULATION_ROLES = ('supply', 'return')


@lockable
class RecirculationBC(BoundaryCondition):
    """Paired split-AC / fan recirculation boundary condition (Carbonfly design).

    Args:
        pair_patch: OpenFOAM-safe identifier of the paired return or supply patch.
        role: ``'supply'`` or ``'return'``. (Default: ``'supply'``).
        flow_rate_m3_s: Recirculated volumetric airflow rate in m3/s (default: 0.15).
        area_m2: Effective grille/outlet free area in m2 (default: 0.1).
        direction: Unit jet direction Vector3D for supply (default: (0, 0, -1)).
        delta_temp_k: Supply-minus-return temperature offset in Kelvin (default: -6.0).
        filtration_efficiency: Fractional scalar/CO2 removal efficiency in [0, 1]
            (default: 0.0).
        turbulence_intensity: Supply jet turbulence intensity fraction in [0, 1]
            (default: 0.08).
    """
    __slots__ = (
        '_pair_patch', '_role', '_flow_rate_m3_s', '_area_m2', '_direction',
        '_delta_temp_k', '_filtration_efficiency', '_turbulence_intensity',
    )

    def __init__(
        self,
        pair_patch='recirc_pair',
        role='supply',
        flow_rate_m3_s=0.15,
        area_m2=0.1,
        direction=Vector3D(0.0, 0.0, -1.0),
        delta_temp_k=-6.0,
        filtration_efficiency=0.0,
        turbulence_intensity=0.08,
    ):
        super(RecirculationBC, self).__init__()
        self.pair_patch = pair_patch
        self.role = role
        self.flow_rate_m3_s = flow_rate_m3_s
        self.area_m2 = area_m2
        self.direction = direction
        self.delta_temp_k = delta_temp_k
        self.filtration_efficiency = filtration_efficiency
        self.turbulence_intensity = turbulence_intensity

    @property
    def pair_patch(self):
        return self._pair_patch

    @pair_patch.setter
    def pair_patch(self, value):
        self._pair_patch = valid_identifier(value, 'pair_patch')

    @property
    def role(self):
        return self._role

    @role.setter
    def role(self, value):
        if value not in RECIRCULATION_ROLES:
            raise ValueError(
                'Invalid RecirculationBC role {!r}. Choose from: {}'.format(
                    value, ', '.join(RECIRCULATION_ROLES)
                )
            )
        self._role = value

    @property
    def flow_rate_m3_s(self):
        return self._flow_rate_m3_s

    @flow_rate_m3_s.setter
    def flow_rate_m3_s(self, value):
        self._flow_rate_m3_s = float_strictly_positive(value, 'flow_rate_m3_s')

    @property
    def area_m2(self):
        return self._area_m2

    @area_m2.setter
    def area_m2(self, value):
        self._area_m2 = float_strictly_positive(value, 'area_m2')

    @property
    def direction(self):
        return self._direction

    @direction.setter
    def direction(self, value):
        vec = coerce_vector3d(value, 'direction')
        if vec.magnitude == 0:
            raise ValueError('direction cannot be the zero vector.')
        self._direction = vec if abs(vec.magnitude - 1.0) <= 1e-12 else vec.normalize()

    @property
    def delta_temp_k(self):
        return self._delta_temp_k

    @delta_temp_k.setter
    def delta_temp_k(self, value):
        self._delta_temp_k = float(value)

    @property
    def filtration_efficiency(self):
        return self._filtration_efficiency

    @filtration_efficiency.setter
    def filtration_efficiency(self, value):
        self._filtration_efficiency = float_in_range(
            value, 0.0, 1.0, 'filtration_efficiency'
        )

    @property
    def turbulence_intensity(self):
        return self._turbulence_intensity

    @turbulence_intensity.setter
    def turbulence_intensity(self, value):
        self._turbulence_intensity = float_in_range(
            value, 0.0, 1.0, 'turbulence_intensity'
        )

    @property
    def jet_speed_m_s(self):
        """Nominal supply/return face speed [m/s] = flow_rate_m3_s / area_m2."""
        return self._flow_rate_m3_s / self._area_m2

    @classmethod
    def _from_dict_impl(cls, data):
        return cls(
            pair_patch=data.get('pair_patch', 'recirc_pair'),
            role=data.get('role', 'supply'),
            flow_rate_m3_s=data.get('flow_rate_m3_s', 0.15),
            area_m2=data.get('area_m2', 0.1),
            direction=coerce_vector3d(
                data.get('direction', Vector3D(0.0, 0.0, -1.0)), 'direction'
            ),
            delta_temp_k=data.get('delta_temp_k', -6.0),
            filtration_efficiency=data.get('filtration_efficiency', 0.0),
            turbulence_intensity=data.get('turbulence_intensity', 0.08),
        )

    def to_dict(self):
        return {
            'type': 'RecirculationBC',
            'pair_patch': self._pair_patch,
            'role': self._role,
            'flow_rate_m3_s': self._flow_rate_m3_s,
            'area_m2': self._area_m2,
            'direction': self._direction.to_dict(),
            'delta_temp_k': self._delta_temp_k,
            'filtration_efficiency': self._filtration_efficiency,
            'turbulence_intensity': self._turbulence_intensity,
        }

    def __repr__(self):
        return 'RecirculationBC(role={!r}, pair={!r}, Q={}m3/s, dT={}K)'.format(
            self._role, self._pair_patch, self._flow_rate_m3_s, self._delta_temp_k
        )


def boundary_condition_from_dict(data):
    """Deserialize any registered BoundaryCondition subclass from a dictionary."""
    return BoundaryCondition.from_dict(data)


def bc_from_name(name):
    """Create a default BoundaryCondition from a case-insensitive shorthand name.

    Matches Ladybug Tools ``boundary_conditions.by_name()`` ergonomics.

    Args:
        name: Case-insensitive BC name or shorthand string, such as
            ``'Wall'`` / ``'WallBC'``, ``'SlipWall'``, ``'Inlet'`` /
            ``'VelocityInletBC'``, ``'ABL'`` / ``'ABLInletBC'``, ``'Outlet'`` /
            ``'PressureOutletBC'``, ``'Opening'`` / ``'OpeningBC'``,
            ``'Symmetry'`` / ``'SymmetryBC'``, ``'Empty'`` / ``'EmptyBC'``,
            ``'Coupled'`` / ``'CoupledThermalBC'``, ``'Respiration'`` /
            ``'HumanRespirationBC'``, or ``'Recirculation'`` /
            ``'RecirculationBC'``.

    Returns:
        A fresh ``BoundaryCondition`` instance.
    """
    if not is_text(name):
        raise TypeError('BC name must be a text string. Got {}: {!r}.'.format(type(name), name))
    key = name.strip().lower().replace(' ', '').replace('_', '').replace('-', '')
    factory = _BC_NAME_FACTORIES.get(key)
    if factory is None:
        raise ValueError(
            'Unknown BoundaryCondition name {!r}. Supported names: {}'.format(
                name, ', '.join(sorted(_BC_REGISTRY.keys()))
            )
        )
    return factory()


_BC_REGISTRY = {
    'WallBC': WallBC,
    'VelocityInletBC': VelocityInletBC,
    'ABLInletBC': ABLInletBC,
    'PressureOutletBC': PressureOutletBC,
    'OpeningBC': OpeningBC,
    'SymmetryBC': SymmetryBC,
    'EmptyBC': EmptyBC,
    'CoupledThermalBC': CoupledThermalBC,
    'HumanRespirationBC': HumanRespirationBC,
    'RecirculationBC': RecirculationBC,
}

_BC_NAME_FACTORIES = {
    'wall': lambda: WallBC(no_slip=True),
    'wallbc': lambda: WallBC(no_slip=True),
    'noslip': lambda: WallBC(no_slip=True),
    'noslipwall': lambda: WallBC(no_slip=True),
    'slip': lambda: WallBC(no_slip=False),
    'slipwall': lambda: WallBC(no_slip=False),
    'inlet': VelocityInletBC,
    'velocityinlet': VelocityInletBC,
    'velocityinletbc': VelocityInletBC,
    'abl': ABLInletBC,
    'ablinlet': ABLInletBC,
    'ablinletbc': ABLInletBC,
    'outlet': PressureOutletBC,
    'pressureoutlet': PressureOutletBC,
    'pressureoutletbc': PressureOutletBC,
    'opening': OpeningBC,
    'openingbc': OpeningBC,
    'symmetry': SymmetryBC,
    'symmetrybc': SymmetryBC,
    'empty': EmptyBC,
    'emptybc': EmptyBC,
    'coupled': CoupledThermalBC,
    'coupledthermal': CoupledThermalBC,
    'coupledthermalbc': CoupledThermalBC,
    'respiration': HumanRespirationBC,
    'humanrespiration': HumanRespirationBC,
    'humanrespirationbc': HumanRespirationBC,
    'recirculation': RecirculationBC,
    'recirculationbc': RecirculationBC,
}


__all__ = [
    'BoundaryCondition',
    'boundary_condition_from_dict',
    'bc_from_name',
    'WallBC',
    'VelocityInletBC',
    'ABLInletBC',
    'PressureOutletBC',
    'OpeningBC',
    'SymmetryBC',
    'EmptyBC',
    'CoupledThermalBC',
    'HumanRespirationBC',
    'RecirculationBC',
    'RECIRCULATION_ROLES',
]
