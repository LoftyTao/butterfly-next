# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Validate a Butterfly Model for core geometry, CFD readiness, watertightness,
and Pydantic v2 schema compliance.
_
Mirrors Ladybug Tools "HB Validate Model": accepts either a live Butterfly
Model or a .bfjson file path and runs Model.check_all(),
Model.check_cfd_readiness(), optional Model.check_watertightness(), and optional
butterfly-schema CLI validation.
-

    Args:
        _model: A Butterfly Model object or a file path to a .bfjson file.
        _check_watertight_: Boolean to run triangle watertightness, open-edge,
            and non-manifold diagnostics via model.check_watertightness().
            (Default: True).
        _check_schema_: Boolean to validate against the strict Pydantic v2
            butterfly-schema via the CPython 3 CLI bridge. (Default: True).
        _validate: Boolean. Set to True to execute validation checks and report
            errors and warnings.

    Returns:
        report: Reports, errors, warnings, etc.
        valid: Boolean (True if no hard validation errors were found).
        errors: List of hard validation error messages.
        warnings: List of advisory warning messages.
"""

ghenv.Component.Name = 'BF Validate Model'
ghenv.Component.NickName = 'ValidateModel'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '3 :: Serialize'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

import os
import tempfile

try:
    from butterfly.model import Model
    from butterfly.typing import is_text
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.bridge import (
        dump_temp_bfjson,
        read_json_utf8,
        run_butterfly_cli,
    )
    from butterfly_grasshopper.diagnostics import (
        emit_error,
        format_idle_report,
        format_waiting_report,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


valid = False
errors = []
warnings = []

if not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Validate Model',
        ['_model', '_validate'],
        'Connect a Butterfly Model (or .bfjson path) to _model and a Boolean Toggle to _validate.',
    ))
elif not _validate:
    print(format_idle_report(
        'BF Validate Model',
        'Set _validate = True to run geometry, CFD readiness, watertightness, and butterfly-schema checks.',
    ))
else:
    bfjson_path = None
    parsed_model = None

    try:
        if isinstance(_model, Model):
            parsed_model = _model
        elif is_text(_model) and os.path.isfile(_model):
            bfjson_path = str(_model)
            parsed_model = Model.from_dict(read_json_utf8(bfjson_path))
        else:
            err_msg = (
                'Expected Butterfly Model object or existing .bfjson file path. Got {}.'.format(type(_model))
            )
            errors.append(err_msg)
            emit_error(
                ghenv.Component,
                give_warning,
                'BF Validate Model',
                err_msg,
                context='model input validation',
            )
    except Exception as exc:
        errors.append('Failed to load model: {}'.format(exc))
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Validate Model',
            exc,
            context='model input validation',
        )

    if parsed_model is not None:
        # 1. Core structural checks
        core_errs = list(parsed_model.check_all())
        errors.extend(core_errs)

        # 2. CFD/OpenFOAM pre-flight readiness checks
        cfd_errs, cfd_warns = parsed_model.check_cfd_readiness()
        errors.extend(cfd_errs)
        warnings.extend(cfd_warns)

        # 3. Optional watertightness diagnostics
        wt_status = 'SKIPPED'
        wt_warns = []
        if _check_watertight_ is None or bool(_check_watertight_):
            wt = parsed_model.check_watertightness()
            wt_warns = list(wt.get('warnings') or [])
            warnings.extend(wt_warns)
            wt_status = 'WARN ({} issue(s))'.format(len(wt_warns)) if wt_warns else 'PASS'

        # 4. Optional strict Pydantic v2 butterfly-schema validation
        schema_status = 'SKIPPED'
        schema_errs = []
        if _check_schema_ is None or bool(_check_schema_):
            try:
                target_file = bfjson_path
                if target_file is None:
                    work_dir = tempfile.mkdtemp(prefix='bf_validate_')
                    target_file = dump_temp_bfjson(parsed_model, work_dir, name=parsed_model.identifier)
                res = run_butterfly_cli(
                    ['validate', target_file, '--json-output'],
                    module='butterfly_schema',
                    parse_json=True,
                    check=False,
                )
                if res['returncode'] != 0:
                    data = res.get('data')
                    if isinstance(data, dict) and data.get('errors'):
                        for item in data['errors']:
                            schema_errs.append('Schema error: {}'.format(item))
                    else:
                        detail = (res.get('stderr') or res.get('stdout') or 'Unknown schema error').strip()
                        schema_errs.append('Schema validation failed: {}'.format(detail))
                    errors.extend(schema_errs)
                    schema_status = 'FAIL ({} error(s))'.format(len(schema_errs))
                else:
                    schema_status = 'PASS'
            except Exception as exc:
                schema_errs.append('Schema CLI error: {}'.format(exc))
                errors.extend(schema_errs)
                schema_status = 'FAIL (CLI error)'

        checklist = [
            'Checklist for "{}":'.format(parsed_model.identifier),
            '  1. Core geometry & IDs : {}'.format('PASS' if not core_errs else 'FAIL ({} error(s))'.format(len(core_errs))),
            '  2. CFD readiness       : {}'.format('PASS' if not cfd_errs else 'FAIL ({} error(s))'.format(len(cfd_errs))),
            '  3. Watertightness      : {}'.format(wt_status),
            '  4. Butterfly schema v2 : {}'.format(schema_status),
        ]

        valid = len(errors) == 0
        if valid:
            lines = ['[OK] Congratulations! Your Butterfly Model is valid!'] + checklist
            if warnings:
                lines.append('Advisory warnings ({}):'.format(len(warnings)))
                for w in warnings:
                    lines.append('  [WARN] {}'.format(w))
            lines.append('Next Step: Connect the model to an airflow Recipe or the appropriate Run component.')
            print('\n'.join(lines))
        else:
            lines = ['[ERROR] Butterfly Model validation failed with {} error(s):'.format(len(errors))] + checklist
            lines.append('Errors:')
            for e in errors:
                lines.append('  [ERROR] {}'.format(e))
            if warnings:
                lines.append('Advisory warnings ({}):'.format(len(warnings)))
                for w in warnings:
                    lines.append('  [WARN] {}'.format(w))
            lines.append('Next Steps:')
            lines.append('  1. Fix each [ERROR] above (check patch names with BF Label Faces and BCs with BF Visualize by BC).')
            lines.append('  2. Re-run BF Validate Model until valid = True before meshing/solving.')
            msg = '\n'.join(lines)
            give_warning(
                ghenv.Component,
                'BF Validate Model: {} error(s) found (see report for checklist).'.format(len(errors)),
            )
            print(msg)
