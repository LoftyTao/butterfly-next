# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Name a group of planar boundary edges and assign their CFD boundary condition.
_
The order of boundary groups is arbitrary. Line and arc endpoints must match
vertices of the planar quad layout passed to "BF Extruded Mesh".
-

    Args:
        _edges: List of Rhino Line or circular Arc curves representing exterior
            edges of the planar coarse mesh.
        _name: Text identifier for the OpenFOAM patch name. Also usable by
            force coefficient calculations.
        _bc: A Butterfly BoundaryCondition object (for example, from "BF Wall",
            "BF Inlet", or "BF Outlet").

    Returns:
        report: Reports, errors, warnings, etc.
        boundary: A named EdgeBoundary object ready for "BF Extruded Mesh".
"""

ghenv.Component.Name = 'BF Edge Boundary'
ghenv.Component.NickName = 'EdgeBC'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '0 :: Create'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from butterfly_grasshopper.diagnostics import emit_error
    from butterfly_grasshopper.extrudeutil import EdgeBoundary
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

boundary = None
if all_required_inputs(ghenv.Component):
    try:
        boundary = EdgeBoundary(_edges, _name, _bc)
        print(boundary.ToString())
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, ghenv.Component.Name, exc)
