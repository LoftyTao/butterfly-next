# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Map EnergyPlus .sql surface temperatures and ventilation airflows onto a
Butterfly Model.
_
Couples Honeybee-Energy simulation results (eplusout.sql) to Butterfly CFD
boundary conditions at a selected hour-of-year (HOY) without mutating the
upstream Model. Runs through the CPython 3 CLI bridge when executed inside
Rhino 8 IronPython.
-

    Args:
        _model: A Butterfly Model (typically created with "BF From HB Model" so
            Honeybee Face and Room identifiers are preserved).
        _sql_file: File path to an EnergyPlus SQLite result file
            (eplusout.sql).
        _hoy_: Optional integer Hour of Year (0-8759) at which to sample
            surface temperatures and ventilation rates. (Default: 4380).
        _side_: Optional text selecting the surface temperature side. Defaults
            automatically from _model.study_type. Choose from:
            * inside (for indoor CFD)
            * outside (for outdoor and UMCF facades)
        _apply_airflow_: Boolean to also map EnergyPlus zone ventilation and
            infiltration airflow rates onto inlet or opening BCs.
            (Default: True).
        _run: Boolean. Set to True to apply the EnergyPlus .sql boundary
            conditions.

    Returns:
        report: Reports, errors, warnings, etc.
        model: Updated duplicate Butterfly Model with coupled EnergyPlus
            thermal and airflow boundary conditions.
        matched: Integer count of Butterfly surfaces matched to EnergyPlus SQL
            records.
"""

ghenv.Component.Name = 'BF Apply HB Energy SQL'
ghenv.Component.NickName = 'ApplyHBEnergy'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '9 :: Coupling & Comfort'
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
        format_success_report,
        format_waiting_report,
        format_warning_report,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


model = None
matched = 0

if _model is not None and not _run:
    model = _model.duplicate()
    if not is_text(_sql_file) or not os.path.isfile(_sql_file):
        print(format_waiting_report(
            'BF Apply HB Energy SQL',
            'existing _sql_file on disk',
            'Run your Honeybee-Energy / EnergyPlus simulation first to generate eplusout.sql, then set _run = True. Passing through upstream model unchanged.',
        ))
    else:
        hoy_preview = int(_hoy_) if _hoy_ is not None else 4380
        side_preview = str(_side_).strip().lower() if _side_ else (
            'inside' if getattr(_model, 'study_type', 'outdoor') == 'indoor' else 'outside'
        )
        print(format_idle_report(
            'BF Apply HB Energy SQL',
            'Set _run = True to map EnergyPlus surface temperatures and ventilation airflows onto the Butterfly Model.',
            ready_summary='SQL: {} | HOY={} | side={}'.format(_sql_file, hoy_preview, side_preview),
        ))
elif not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Apply HB Energy SQL',
        ['_model', '_sql_file', '_run'],
        'Connect a Butterfly Model (ideally from BF From HB Model), an EnergyPlus eplusout.sql file path, and a Boolean Toggle to _run.',
    ))
else:
    if not is_text(_sql_file) or not os.path.isfile(_sql_file):
        model = _model.duplicate()
        matched = 0
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Apply HB Energy SQL',
            'EnergyPlus SQL file not found: {}'.format(_sql_file),
            context='EnergyPlus SQL coupling',
        )
    else:
        try:
            hoy = int(_hoy_) if _hoy_ is not None else 4380
            side = str(_side_).strip().lower() if _side_ else (
                'inside' if _model.study_type == 'indoor' else 'outside'
            )
            apply_airflow = True if _apply_airflow_ is None else bool(_apply_airflow_)

            work_dir = tempfile.mkdtemp(prefix='bf_hb_sql_')
            in_bfjson = dump_temp_bfjson(_model, work_dir, name='in_model')
            out_bfjson = os.path.join(work_dir, 'coupled_model.bfjson')
            report_json = os.path.join(work_dir, 'coupling_report.json')

            cli_args = [
                'honeybee', 'apply-energy-sql',
                in_bfjson, _sql_file,
                '--hoy', str(hoy),
                '--side', side,
                '--report-file', report_json,
                '--output-file', out_bfjson,
            ]
            if apply_airflow:
                cli_args.append('--convert-openings')
            else:
                cli_args.append('--keep-openings')

            res = run_butterfly_cli(cli_args, parse_json=False, check=False)
            if res['returncode'] != 0:
                emit_error(
                    ghenv.Component,
                    give_warning,
                    'BF Apply HB Energy SQL',
                    res,
                    context='EnergyPlus SQL coupling',
                )
                model = _model.duplicate()
                matched = 0
            else:
                coupled_dict = read_json_utf8(out_bfjson)
                model = Model.from_dict(coupled_dict)
                info = {}
                if os.path.isfile(report_json):
                    info = read_json_utf8(report_json)
                matched_raw = info.get('matched_surfaces')
                if isinstance(matched_raw, (dict, list)):
                    matched = len(matched_raw)
                else:
                    matched = int(info.get('n_matched', 0))
                total_surfs = len(model.surfaces)
                unmatched = max(0, total_surfs - matched)

                if matched == 0:
                    sample_ids = [s.identifier for s in model.surfaces[:8]]
                    short_w, rep_w = format_warning_report(
                        'BF Apply HB Energy SQL',
                        '0 of {} surface(s) matched EnergyPlus SQL records at HOY={}.'.format(total_surfs, hoy),
                        cause='Butterfly surface identifiers did not match any EnergyPlus SQL surface names.',
                        next_steps=[
                            'Create your Butterfly Model via "BF From HB Model" so Honeybee surface IDs are preserved.',
                            'Inspect model patch identifiers with "BF Label Faces" (_attribute_ = "identifier").',
                            'Verify EnergyPlus requested Surface Inside/Outside Face Temperature outputs in eplusout.sql.',
                        ],
                        details=['Model patches (sample): {}'.format(', '.join(sample_ids))],
                    )
                    give_warning(ghenv.Component, short_w)
                    print(rep_w)
                else:
                    print(format_success_report(
                        'BF Apply HB Energy SQL',
                        [
                            'HOY={} | side={} | apply_airflow={}'.format(hoy, side, apply_airflow),
                            'Matched surfaces: {} / {} ({} unmatched).'.format(matched, total_surfs, unmatched),
                        ],
                        next_step='Connect model to BF Validate Model, BF Run OpenFOAM, or BF Run UMCF.',
                    ))
        except Exception as exc:
            model = _model.duplicate()
            matched = 0
            emit_error(
                ghenv.Component,
                give_warning,
                'BF Apply HB Energy SQL',
                exc,
                context='EnergyPlus SQL coupling',
            )
