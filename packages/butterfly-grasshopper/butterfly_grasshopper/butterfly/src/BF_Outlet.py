# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create a fixed pressure outlet boundary condition. Leave both inputs empty for
zero gauge pressure.
_
Air normally exits freely; on reverse flow the velocity is switched to zero.
For a bidirectional pressure opening, use "BF Boundary Condition" with
OpeningBC.
-

    Args:
        _pressure_: Optional number for gauge pressure. Use Pa for OpenFOAM v13
            fluid solvers and m2/s2 (pressure divided by density) for
            incompressibleFluid. (Default: 0.0).
        _temperature_c_: Optional number for backflow air temperature in degrees
            Celsius used by thermal recipes. Normal outflow takes its
            temperature from inside the domain. (Default: 20.0 C).

    Returns:
        report: Reports, errors, warnings, etc.
        bc: A Butterfly PressureOutletBC object ready for "BF Face" (_bc_) or
            "BF Set Boundary Condition" (_bc).
"""

ghenv.Component.Name = 'BF Outlet'
ghenv.Component.NickName = 'Outlet'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '0 :: Create'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from butterfly.boundarycondition import PressureOutletBC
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
    p = 0.0 if _pressure_ is None else float_in_range(_pressure_, input_name='_pressure_')
    t = temperature_k(20.0 if _temperature_c_ is None else _temperature_c_)
    bc = PressureOutletBC(gauge_pressure=p, temperature_k=t)
    print('[OK] BF Outlet | gauge {:g} (fluid Pa, incompressibleFluid m2/s2) | '
          'backflow {:g} C'.format(p, t - 273.15))
except (TypeError, ValueError, OverflowError) as exc:
    warn_invalid_bc(ghenv.Component, give_warning, exc)
