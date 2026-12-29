# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create a stationary no-slip wall boundary condition. Leave both inputs empty for
an adiabatic wall.
_
Provide either a fixed surface temperature or a heat flux (not both). Only
thermal recipes solve temperature; use "BF Boundary Condition" for slip or
aerodynamic roughness.
-

    Args:
        temperature_c_: Optional number for fixed wall surface temperature in
            degrees Celsius.
        heat_flux_: Optional number for fixed wall heat flux in W/m2. Positive
            values heat the fluid and negative values cool it. Used by the
            standard buoyant OpenFOAM recipe (Carbonfly and UMCF do not read
            this wall flux).

    Returns:
        report: Reports, errors, warnings, etc.
        bc: A Butterfly WallBC object ready for "BF Face" (_bc_) or
            "BF Set Boundary Condition" (_bc).
"""

ghenv.Component.Name = 'BF Wall'
ghenv.Component.NickName = 'Wall'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '0 :: Create'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from butterfly.boundarycondition import WallBC
    from butterfly.typing import float_in_range
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.boundaryutil import temperature_k, warn_invalid_bc
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import give_warning, turn_off_old_tag
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

turn_off_old_tag(ghenv.Component)
bc = None
try:
    if temperature_c_ is not None and heat_flux_ is not None:
        raise ValueError('Connect either temperature_c_ or heat_flux_. Disconnect the other.')
    if temperature_c_ is not None:
        t = temperature_k(temperature_c_, 'temperature_c_')
        bc = WallBC(temperature_k=t)
        thermal = 'fixed temperature {:g} C'.format(t - 273.15)
    elif heat_flux_ is not None:
        q = float_in_range(heat_flux_, input_name='heat_flux_')
        bc = WallBC(heat_flux_w_m2=q)
        thermal = 'heat flux {:g} W/m2 (standard buoyant OpenFOAM recipe)'.format(q)
    else:
        bc = WallBC()
        thermal = 'adiabatic'
    print('[OK] BF Wall | no slip | {}'.format(thermal))
except (TypeError, ValueError, OverflowError) as exc:
    warn_invalid_bc(ghenv.Component, give_warning, exc)
