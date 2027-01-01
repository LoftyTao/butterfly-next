# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create a typed Butterfly physics-level BoundaryCondition object.
_
Physics boundary conditions are automatically mapped to OpenFOAM Foundation v13
or ESI patch dictionaries according to the selected solver and turbulence model.
-

    Args:
        _bc_type_: Text or integer selecting the boundary condition type.
            Choose from the following options:
            * 0 - WallBC (default; no-slip or slip wall with optional roughness
                  and thermal condition)
            * 1 - VelocityInletBC (fixed velocity inlet vector)
            * 2 - ABLInletBC (atmospheric boundary layer log wind profile)
            * 3 - PressureOutletBC (gauge pressure outlet with backflow control)
            * 4 - OpeningBC (bidirectional natural ventilation pressure opening)
            * 5 - SymmetryBC (single flat symmetryPlane patch)
            * symmetry - Local face symmetry for snapped or non-planar patches
            * 6 - CoupledThermalBC (multi-region or convective thermal interface)
            * 7 - EmptyBC (2D empty boundary)
            * 8 - HumanRespirationBC (occupant CO2 breathing jet per Persily &
                  De Jonge)
            * 9 - RecirculationBC (paired split-AC / fan recirculation boundary)
        velocity_: Optional Rhino Vector3d or (vx, vy, vz) tuple in m/s for
            VelocityInletBC, wind flow direction for ABLInletBC, or jet direction
            for HumanRespirationBC and RecirculationBC.
        temperature_c_: Optional number for temperature in degrees Celsius
            (converted internally to Kelvin). Applies to WallBC (fixed T),
            VelocityInletBC, ABLInletBC, PressureOutletBC, OpeningBC,
            CoupledThermalBC, and HumanRespirationBC (default exhale: 34.0 C).
        heat_flux_: Optional number for fixed wall heat flux in W/m2 (WallBC)
            or occupant body heat flux in W/m2 (HumanRespirationBC).
        pressure_: Optional number for gauge or total pressure on
            PressureOutletBC and OpeningBC. Use Pa for compressible/buoyant
            fluid solvers or m2/s2 (pressure divided by density) for
            incompressibleFluid. (Default: 0.0).
        roughness_z0_: Optional number for aerodynamic roughness length z0 in
            metres (WallBC and ABLInletBC).
        no_slip_: Boolean to set WallBC to no-slip (True) or slip (False).
            (Default: True).
        turb_intensity_: Optional number between 0 and 1 for turbulence
            intensity fraction on VelocityInletBC or RecirculationBC.
            (Default: 0.05).
        ref_speed_: Optional number for reference wind speed Uref in m/s on
            ABLInletBC. (Default: 5.0 m/s).
        ref_height_: Optional number for reference height Zref in metres on
            ABLInletBC. (Default: 10.0 m).
        neighbor_region_: Optional text name of the neighboring region for
            CoupledThermalBC. (Default: "solid").
        htc_: Optional number for convective heat transfer coefficient in
            W/(m2*K) on CoupledThermalBC.
        moisture_coupled_: Boolean to enable moisture coupling on
            CoupledThermalBC. (Default: False).
        co2_ppm_: Optional number for CO2 concentration in ppm (>= 0) on
            VelocityInletBC, ABLInletBC, PressureOutletBC, OpeningBC, or
            HumanRespirationBC. (Default: 38000.0 ppm for HumanRespirationBC).
        breathing_rate_: Optional number for occupant minute ventilation
            breathing rate in L/min on HumanRespirationBC. (Default: 8.0 L/min).
        pair_patch_: Optional text identifier of the paired return/supply
            OpenFOAM patch for RecirculationBC. (Default: "recirc_pair").

    Returns:
        report: Reports, errors, warnings, etc.
        bc: A typed Butterfly BoundaryCondition object.
"""

ghenv.Component.Name = 'BF Boundary Condition'
ghenv.Component.NickName = 'BoundaryCond'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '0 :: Create'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from ladybug_geometry.geometry3d.pointvector import Vector3D
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_geometry:\n\t{}'.format(e))

try:
    from butterfly.boundarycondition import (
        ABLInletBC, CoupledThermalBC, EmptyBC, HumanRespirationBC, OpeningBC,
        PressureOutletBC, RecirculationBC, SymmetryBC, VelocityInletBC, WallBC,
    )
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

_BC_INDEX_MAP = {
    '0': 'WallBC',
    '1': 'VelocityInletBC',
    '2': 'ABLInletBC',
    '3': 'PressureOutletBC',
    '4': 'OpeningBC',
    '5': 'SymmetryBC',
    '6': 'CoupledThermalBC',
    '7': 'EmptyBC',
    '8': 'HumanRespirationBC',
    '9': 'RecirculationBC',
}


def _to_vec(val, default):
    val = coerce_vector(val)
    if val is None:
        return default
    if isinstance(val, Vector3D):
        return val
    if isinstance(val, (list, tuple)) and len(val) == 3:
        return Vector3D(float(val[0]), float(val[1]), float(val[2]))
    return to_vector3d(val)


raw_type = str(_bc_type_).strip() if _bc_type_ is not None else 'WallBC'
bc_type = _BC_INDEX_MAP.get(raw_type, raw_type)
temp_k = (float(temperature_c_) + 273.15) if temperature_c_ is not None else None
_co2_in = globals().get('co2_ppm_')
_breath_in = globals().get('breathing_rate_')
_pair_in = globals().get('pair_patch_')
co2_val = float(_co2_in) if _co2_in is not None else None

if bc_type == 'WallBC':
    bc = WallBC(
        no_slip=True if no_slip_ is None else bool(no_slip_),
        roughness_z0=float(roughness_z0_) if roughness_z0_ is not None else None,
        temperature_k=temp_k,
        heat_flux_w_m2=float(heat_flux_) if heat_flux_ is not None else None,
    )
elif bc_type == 'VelocityInletBC':
    bc = VelocityInletBC(
        velocity=_to_vec(velocity_, Vector3D(1.0, 0.0, 0.0)),
        temperature_k=temp_k if temp_k is not None else 293.15,
        turbulence_intensity=float(turb_intensity_) if turb_intensity_ is not None else 0.05,
        co2_ppm=co2_val,
    )
elif bc_type == 'ABLInletBC':
    bc = ABLInletBC(
        reference_velocity=float(ref_speed_) if ref_speed_ is not None else 5.0,
        reference_height=float(ref_height_) if ref_height_ is not None else 10.0,
        roughness_z0=float(roughness_z0_) if roughness_z0_ is not None else 0.1,
        flow_direction=_to_vec(velocity_, Vector3D(1.0, 0.0, 0.0)),
        temperature_k=temp_k if temp_k is not None else 293.15,
        co2_ppm=co2_val,
    )
elif bc_type == 'PressureOutletBC':
    bc = PressureOutletBC(
        gauge_pressure=float(pressure_) if pressure_ is not None else 0.0,
        temperature_k=temp_k if temp_k is not None else 293.15,
        backflow_prevention=True,
        co2_ppm=co2_val,
    )
elif bc_type == 'OpeningBC':
    bc = OpeningBC(
        total_pressure=float(pressure_) if pressure_ is not None else 0.0,
        ambient_temperature_k=temp_k if temp_k is not None else 293.15,
        co2_ppm=co2_val,
    )
elif bc_type in ('SymmetryBC', 'symmetryPlane', 'symmetry'):
    bc = SymmetryBC(planar=bc_type != 'symmetry')
elif bc_type == 'EmptyBC':
    bc = EmptyBC()
elif bc_type == 'CoupledThermalBC':
    bc = CoupledThermalBC(
        neighbor_region=str(neighbor_region_) if neighbor_region_ else 'solid',
        heat_transfer_coefficient=float(htc_) if htc_ is not None else None,
        ambient_temperature_k=temp_k,
        moisture_coupled=bool(moisture_coupled_) if moisture_coupled_ is not None else False,
    )
elif bc_type == 'HumanRespirationBC':
    bc = HumanRespirationBC(
        co2_ppm=co2_val if co2_val is not None else 38000.0,
        breathing_rate_l_min=float(_breath_in) if _breath_in is not None else 8.0,
        exhale_temp_k=temp_k if temp_k is not None else 307.15,
        direction=_to_vec(velocity_, Vector3D(1.0, 0.0, 0.0)),
        body_heat_flux_w_m2=float(heat_flux_) if heat_flux_ is not None else None,
    )
elif bc_type == 'RecirculationBC':
    pair_id = clean_identifier(str(_pair_in)) if _pair_in else 'recirc_pair'
    bc = RecirculationBC(
        pair_patch=pair_id,
        role='supply',
        direction=_to_vec(velocity_, Vector3D(0.0, 0.0, -1.0)),
        turbulence_intensity=float(turb_intensity_) if turb_intensity_ is not None else 0.08,
    )
else:
    raise ValueError(
        'Unsupported _bc_type_ {!r}. Choose from: WallBC, VelocityInletBC, '
        'ABLInletBC, PressureOutletBC, OpeningBC, SymmetryBC, symmetry, CoupledThermalBC, '
        'EmptyBC, HumanRespirationBC, RecirculationBC.'.format(bc_type)
    )

print(bc)
