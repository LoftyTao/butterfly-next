# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create a uniform velocity inlet boundary condition. Point the velocity vector
into the fluid domain.
_
The vector magnitude sets the inlet speed. Use "BF HVAC Inlet" when specifying
a flow rate and diffuser area, or "BF ABL Inlet" for a height-varying wind
profile.
-

    Args:
        _velocity: A non-zero Rhino Vector3d or Ladybug Vector3D in m/s in world
            coordinates (for example, Unit X with factor 2 for a 2 m/s jet along
            +X).
        _temperature_c_: Optional number for supply air temperature in degrees
            Celsius used by thermal recipes. (Default: 20.0 C).

    Returns:
        report: Reports, errors, warnings, etc.
        bc: A Butterfly VelocityInletBC object ready for "BF Face" (_bc_) or
            "BF Set Boundary Condition" (_bc).
"""

ghenv.Component.Name = 'BF Inlet'
ghenv.Component.NickName = 'Inlet'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '0 :: Create'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from butterfly.boundarycondition import VelocityInletBC
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.boundaryutil import inlet_velocity, temperature_k, warn_invalid_bc
    from butterfly_grasshopper.diagnostics import format_waiting_report
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

bc = None
if not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Inlet', '_velocity', 'Connect a velocity vector pointing into the domain (m/s).'
    ))
else:
    try:
        v = inlet_velocity(_velocity)
        t = temperature_k(20.0 if _temperature_c_ is None else _temperature_c_)
        bc = VelocityInletBC(velocity=v, temperature_k=t)
        print('[OK] BF Inlet | U = ({:g}, {:g}, {:g}) m/s | supply {:g} C'.format(
            v.x, v.y, v.z, t - 273.15))
    except (TypeError, ValueError, OverflowError) as exc:
        warn_invalid_bc(ghenv.Component, give_warning, exc)
