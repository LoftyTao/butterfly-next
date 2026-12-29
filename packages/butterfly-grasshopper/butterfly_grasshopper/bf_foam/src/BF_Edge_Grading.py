# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Set cell divisions and geometric growth along directed edges of a structured
planar quad grid.
_
The grading propagates automatically to opposite edges of connected quads.
Reverse the input line to reverse the growth direction; leave other strips
unspecified to use the automatic cell size rule.
-

    Args:
        _edges: One or more directed Rhino Line or Arc curves from the planar
            quad block layout.
        _count: Positive integer number of cells along each selected edge.
        ratio_: Optional positive number for the last cell width divided by the
            first cell width. (Default: 1.0, uniform spacing).

    Returns:
        report: Reports, errors, warnings, etc.
        grading: An EdgeGrading control object ready for "BF Extruded Mesh".
"""

ghenv.Component.Name = 'BF Edge Grading'
ghenv.Component.NickName = 'EdgeGrade'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '4 :: Domain & Mesh'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from butterfly_grasshopper.diagnostics import emit_error
    from butterfly_grasshopper.extrudeutil import EdgeGrading
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

grading = None
if all_required_inputs(ghenv.Component):
    try:
        grading = EdgeGrading(_edges, _count, ratio_)
        print(grading.ToString())
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, ghenv.Component.Name, exc)
