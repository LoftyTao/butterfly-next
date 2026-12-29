# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Configure integrated lift, drag, and moment coefficients on one or more wall
patches.
_
Uses SI units for reference velocity, length, and projected area. Multiple
patch names are integrated together as a single force group without inserting
point probes into the solver controlDict.
-

    Args:
        _patches: List of OpenFOAM patch names, Butterfly Faces, or
            "BF Edge Boundary" objects to integrate.
        _velocity: Rhino Vector3d for the reference freestream velocity in m/s.
            Its direction defines the drag axis.
        _length: Positive number for the reference length in metres.
        _area: Positive number for the projected reference area in m2
            (including extrusion depth for 2D cases).
        lift_: Optional Rhino Vector3d for the lift direction perpendicular to
            drag. (Default: world +Y).
        center_: Optional Rhino Point3d for the moment center in metres.
            (Default: (0, 0, 0)).

    Returns:
        report: Reports, errors, warnings, etc.
        forces: A Butterfly ForceCoefficients settings object ready for
            "BF Incompressible Recipe".
"""

ghenv.Component.Name = 'BF Force Coefficients'
ghenv.Component.NickName = 'ForceCoeffs'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '5 :: Recipes'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from butterfly.forces import ForceCoefficients
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.boundaryutil import inlet_velocity
    from butterfly_grasshopper.diagnostics import emit_error
    from butterfly_grasshopper.meshutil import mesh_point
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

forces = None
if all_required_inputs(ghenv.Component):
    try:
        names = [getattr(p, 'identifier', p) for p in _patches]
        lift_axis = inlet_velocity(lift_) if lift_ is not None else None
        center = mesh_point(center_) if center_ is not None else (0, 0, 0)
        forces = ForceCoefficients(names, inlet_velocity(_velocity), _length, _area, lift_axis, center)
        print(forces.ToString())
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, ghenv.Component.Name, exc)
