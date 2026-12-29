# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Serialize a Butterfly Model to a .bfjson file and optionally validate it
against butterfly-schema.
_
The generated .bfjson file can be reloaded with "BF Load BFJSON" or passed to
the Butterfly CPython 3 CLI for OpenFOAM case generation, meshing, solving, and
post-processing.
-

    Args:
        _model: A Butterfly Model object to serialize.
        _name_: Optional text for the output filename (without extension).
            Defaults to the Model identifier.
        _folder_: Optional folder path into which the .bfjson file will be
            written. Defaults to butterfly's default_simulation_folder.
        _validate_: Boolean to validate the written .bfjson file through the
            butterfly-schema CLI bridge. (Default: True).
        _dump: Boolean. Set to True to write the .bfjson file to disk.

    Returns:
        report: Reports, errors, warnings, etc.
        bfjson_file: Full path to the saved .bfjson file.
        valid: Boolean indicating whether schema validation passed.
"""

ghenv.Component.Name = 'BF Dump BFJSON'
ghenv.Component.NickName = 'DumpBFJSON'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '3 :: Serialize'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

import json
import os
import sys

try:
    from butterfly.config import folders
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.bridge import dump_temp_bfjson, run_butterfly_cli
    from butterfly_grasshopper.diagnostics import (
        emit_error,
        format_idle_report,
        format_success_report,
        format_waiting_report,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


bfjson_file = None
valid = False

if not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Dump BFJSON',
        ['_model', '_dump'],
        'Connect a Butterfly Model (from BF Model) to _model and a Boolean Toggle to _dump.',
    ))
elif not _dump:
    print(format_idle_report(
        'BF Dump BFJSON',
        'Set _dump = True to serialize the Model to .bfjson and run optional schema validation.',
        ready_summary='Model "{}" ({} surface(s))'.format(
            getattr(_model, 'identifier', 'unnamed'),
            len(getattr(_model, 'surfaces', []) or []),
        ),
    ))
else:
    try:
        folder = _folder_ if _folder_ else folders.default_simulation_folder
        name = _name_ if _name_ else _model.identifier
        bfjson_file = dump_temp_bfjson(_model, folder, name=name)
        valid = True

        if _validate_ is None or bool(_validate_):
            res = run_butterfly_cli(
                ['validate', bfjson_file, '--json-output'],
                module='butterfly_schema',
                parse_json=True,
                check=False,
            )
            valid = (res['returncode'] == 0)
            if not valid:
                emit_error(
                    ghenv.Component,
                    give_warning,
                    'BF Dump BFJSON',
                    res,
                    context='schema validation',
                )
            else:
                print(format_success_report(
                    'BF Dump BFJSON',
                    [
                        'Saved .bfjson: {}'.format(bfjson_file),
                        'Schema validation: PASSED.',
                    ],
                    next_step='Reload with BF Load BFJSON or run via the Butterfly CLI.',
                ))
        else:
            print(format_success_report(
                'BF Dump BFJSON',
                [
                    'Saved .bfjson: {}'.format(bfjson_file),
                    'Schema validation: skipped (_validate_ = False).',
                ],
                next_step='Reload with BF Load BFJSON or connect to BF Validate Model.',
            ))
    except Exception as exc:
        valid = False
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Dump BFJSON',
            exc,
            context='serialization',
        )
