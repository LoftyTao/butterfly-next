# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Group ordered meshing, region, and preprocessing operations for a native
OpenFOAM case.
_
Enter one supported utility command per line (for example, "blockMesh -region
air" or "snappyHexMesh -overwrite"). Use "copy" and "move" with relative paths,
"uniform 0/U 1 0 0" to set uniform initial fields, and "hydrostatic REGION P0
DENSITY GZ" to initialize hydrostatic pressure. Only trusted, supported
operations are permitted.
-

    Args:
        _commands: List of text command lines in execution order. Use
            "{region}" as a placeholder when repeating across regions_.
        regions_: Optional list of region names substituted for "{region}".
            Each region executes the entire command group in order.
        enabled_: Optional boolean. Set to False to skip this step group.
            (Default: True).

    Returns:
        report: Reports, errors, warnings, etc.
        steps: List of preparation commands ready for "BF Case Recipe" steps_.
"""

ghenv.Component.Name = 'BF Case Steps'
ghenv.Component.NickName = 'CaseSteps'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '7 :: Simulate'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from butterfly_grasshopper.diagnostics import emit_error
    from butterfly_grasshopper.workflowutil import case_steps
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

steps = []
if all_required_inputs(ghenv.Component):
    try:
        steps = case_steps(_commands, regions_, enabled_)
        print('\n'.join(steps) if steps else 'Group disabled.')
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, ghenv.Component.Name, exc)
