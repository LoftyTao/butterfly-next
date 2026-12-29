# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Override one numeric entry in a native OpenFOAM case dictionary.
_
Changes are applied only to the private working copy before case preparation,
leaving the source template directory untouched.
-

    Args:
        _file: Text for the relative dictionary path (for example,
            "system/controlDict").
        _entry: Text for the OpenFOAM keyword or slash-separated nested key
            (for example, "endTime" or "SIMPLE/nNonOrthogonalCorrectors").
        _value: Finite numeric value in the units expected by the target
            dictionary.

    Returns:
        report: Reports, errors, warnings, etc.
        setting: A numeric override entry ready for "BF Case Recipe" settings_.
"""

ghenv.Component.Name = 'BF Case Value'
ghenv.Component.NickName = 'CaseValue'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '7 :: Simulate'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from butterfly_grasshopper.diagnostics import emit_error
    from butterfly_grasshopper.workflowutil import case_value
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

setting = None
if all_required_inputs(ghenv.Component):
    try:
        setting = case_value(_file, _entry, _value)
        print(setting)
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, ghenv.Component.Name, exc)
