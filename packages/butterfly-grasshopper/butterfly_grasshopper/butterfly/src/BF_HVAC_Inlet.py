# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create an HVAC supply diffuser, return/exhaust grille, or recirculation terminal
BoundaryCondition.
_
For supply diffusers, accepts either a direct jet velocity vector or volumetric
flow rate (m3/s) with diffuser area (m2) and direction to compute a
VelocityInletBC. For return/exhaust grilles, creates a PressureOutletBC. For
split-AC or electric fan recirculation units, creates a Carbonfly
RecirculationBC paired with pair_patch_.
-

    Args:
        _role_: Text selecting the HVAC terminal role. Choose from:
            * supply (default; creates VelocityInletBC)
            * return (creates PressureOutletBC)
            * recirc_supply / recirc_return (creates RecirculationBC with
              cooling/heating delta_temp_c_)
            * fan_supply / fan_return (creates Carbonfly electric fan
              RecirculationBC with delta_temp_k = 0.0, preserving CO2 and T)
        _velocity_: Rhino Vector3d or (vx, vy, vz) tuple for the supply jet
            velocity in m/s, or the unit jet direction when flow_rate_ and
            area_ are provided. (Default: (0, 0, -1.5) m/s ceiling supply).
        flow_rate_: Optional number for volumetric supply airflow rate in m3/s.
            Combined with area_, sets jet speed to flow_rate_ / area_.
        area_: Optional number for effective diffuser free area in m2 (used with
            flow_rate_ and recirculation roles; default 0.1 m2 for
            recirculation).
        _supply_temp_c_: Number for supply or ambient air temperature in degrees
            Celsius. (Default: 16.0 C for supply, 22.0 C for return).
        _turb_intensity_: Number between 0 and 1 for supply jet turbulence
            intensity fraction. (Default: 0.08).
        _mixing_length_: Number for characteristic diffuser hydraulic mixing
            length in metres. (Default: 0.05 m).
        _humidity_: Optional number for specific humidity ratio w in kg_v/kg_a.
        _gauge_pressure_: Number for gauge pressure on "return"
            PressureOutletBC. Use Pa for compressible/buoyant fluid solvers or
            m2/s2 (pressure divided by density) for incompressibleFluid.
            (Default: 0.0).
        co2_ppm_: Optional number for CO2 concentration in ppm (>= 0) on supply
            or return terminals (for example, 420.0 ppm outdoor supply air).
        pair_patch_: Optional text identifier of the paired OpenFOAM patch when
            _role_ is a recirculation or fan role. (Default: "recirc_pair").
        delta_temp_c_: Optional number for supply-minus-return temperature
            offset in K (or delta C) for recirc_supply / recirc_return.
            (Default: -6.0 K).

    Returns:
        report: Reports, errors, warnings, etc.
        bc: A Butterfly VelocityInletBC, PressureOutletBC, or RecirculationBC
            object.
"""

ghenv.Component.Name = 'BF HVAC Inlet'
ghenv.Component.NickName = 'HVACInlet'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '0 :: Create'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from ladybug_geometry.geometry3d.pointvector import Vector3D
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_geometry:\n\t{}'.format(e))

try:
    from butterfly.boundarycondition import PressureOutletBC, RecirculationBC, VelocityInletBC
    from butterfly.typing import clean_identifier
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import turn_off_old_tag
    from ladybug_rhino.togeometry import to_vector3d
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.rhinoutil import coerce_vector
except ImportError:
    def coerce_vector(x):
        return x

turn_off_old_tag(ghenv.Component)


def _coerce_vec(val, default):
    val = coerce_vector(val)
    if val is None:
        return default
    if isinstance(val, Vector3D):
        return val
    if isinstance(val, (list, tuple)) and len(val) == 3:
        return Vector3D(float(val[0]), float(val[1]), float(val[2]))
    return to_vector3d(val)


role = str(_role_).strip().lower() if _role_ else 'supply'
humidity = float(_humidity_) if _humidity_ is not None else None
_co2_in = globals().get('co2_ppm_')
_pair_in = globals().get('pair_patch_')
_dt_in = globals().get('delta_temp_c_')
co2_val = float(_co2_in) if _co2_in is not None else None

if role in ('return', 'exhaust', 'outlet'):
    temp_c = float(_supply_temp_c_) if _supply_temp_c_ is not None else 22.0
    bc = PressureOutletBC(
        gauge_pressure=float(_gauge_pressure_) if _gauge_pressure_ is not None else 0.0,
        temperature_k=temp_c + 273.15,
        backflow_prevention=True,
        humidity_ratio=humidity,
        co2_ppm=co2_val,
    )
elif role in ('supply', 'diffuser', 'inlet'):
    vec = _coerce_vec(_velocity_, Vector3D(0.0, 0.0, -1.5))
    if flow_rate_ is not None and area_ is not None:
        area_val = float(area_)
        if area_val <= 0.0:
            raise ValueError('area_ must be strictly positive.')
        speed = float(flow_rate_) / area_val
        direction = vec.normalize() if vec.magnitude > 0 else Vector3D(0.0, 0.0, -1.0)
        vec = Vector3D(direction.x * speed, direction.y * speed, direction.z * speed)
    temp_c = float(_supply_temp_c_) if _supply_temp_c_ is not None else 16.0
    bc = VelocityInletBC(
        velocity=vec,
        temperature_k=temp_c + 273.15,
        turbulence_intensity=float(_turb_intensity_) if _turb_intensity_ is not None else 0.08,
        mixing_length=float(_mixing_length_) if _mixing_length_ is not None else 0.05,
        humidity_ratio=humidity,
        co2_ppm=co2_val,
    )
elif role in (
    'recirc_supply', 'recirc_return',
    'recirculation_supply', 'recirculation_return',
    'fan_supply', 'fan_return',
):
    recirc_role = 'supply' if 'supply' in role else 'return'
    vec = _coerce_vec(_velocity_, Vector3D(0.0, 0.0, -1.0))
    area_val = float(area_) if area_ is not None else 0.1
    if area_val <= 0.0:
        raise ValueError('area_ must be strictly positive.')
    if flow_rate_ is not None:
        flow_val = float(flow_rate_)
    elif vec.magnitude > 0:
        flow_val = vec.magnitude * area_val
    else:
        flow_val = 0.15
    direction = vec.normalize() if vec.magnitude > 0 else Vector3D(0.0, 0.0, -1.0)
    pair_id = clean_identifier(str(_pair_in)) if _pair_in else 'recirc_pair'
    if role in ('fan_supply', 'fan_return'):
        delta_t = 0.0
    else:
        delta_t = float(_dt_in) if _dt_in is not None else -6.0
    bc = RecirculationBC(
        pair_patch=pair_id,
        role=recirc_role,
        flow_rate_m3_s=flow_val,
        area_m2=area_val,
        direction=direction,
        delta_temp_k=delta_t,
        turbulence_intensity=float(_turb_intensity_) if _turb_intensity_ is not None else 0.08,
    )
else:
    raise ValueError(
        'Invalid _role_ {!r}. Choose "supply", "return", "recirc_supply", '
        '"recirc_return", "fan_supply", or "fan_return".'.format(role)
    )

print(bc)
