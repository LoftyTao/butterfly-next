# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Vary an inlet velocity along a spatial axis using a lookup table or polynomial.
_
The axis vector is normalized internally. Distance s is the projected point
coordinate minus origin_ in metres, and the resulting factor scales the inlet
velocity vector while retaining temperature and turbulence settings.
-

    Args:
        _inlet: A reference Butterfly VelocityInletBC from "BF Inlet" or
            "BF HVAC Inlet".
        _axis: Rhino Vector3d defining the direction along which the speed
            varies (for example, Unit Y).
        _factors: List of dimensionless speed multipliers. When positions_ is
            omitted, supply ascending polynomial coefficients c0, c1, c2, ...
            for c0 + c1*s + c2*s^2 + ...
        positions_: Optional list of strictly increasing coordinates in metres,
            one per factor, for piecewise linear interpolation.
        origin_: Optional number for the profile origin coordinate along _axis
            in metres. (Default: 0.0 m).

    Returns:
        report: Reports, errors, warnings, etc.
        bc: A Butterfly VelocityInletBC with a spatial profile ready for
            "BF Face" or "BF Edge Boundary".
"""

ghenv.Component.Name = 'BF Velocity Profile'
ghenv.Component.NickName = 'VelProfile'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '0 :: Create'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from butterfly_grasshopper.diagnostics import emit_error
    from butterfly_grasshopper.extrudeutil import profile_inlet
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

bc = None
if all_required_inputs(ghenv.Component):
    try:
        bc = profile_inlet(_inlet, _axis, _factors, positions_, origin_)
        print('Spatial velocity profile: {} coefficients'.format(len(bc.profile.factors)))
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, ghenv.Component.Name, exc)
