# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Write and run an OpenFOAM Foundation v13 UMCF microclimate or coupled UMCF-HAM
case in WSL2.
_
Single unified execution component for all UMCF models from "BF UMCF Properties":
- Single-region microclimate (foamRun -solver urbanMicroclimate) with grass,
  water, soil, solar loads, vegetation, Radiance coupling, and Wind Rose studies.
- Coupled multi-region heat-air-moisture (bfUrbanHAM) with porous solid regions
  ("BF HAM Region"), grass ("BF UMCF Surface Props"), tree canopies
  ("BF UMCF Vegetation"), and hourly weather ("BF UMCF Weather").
- Multi-region conjugate heat transfer (foamMultiRun) when paired with
  "BF MultiRegion Recipe".
-

    Args:
        _model: A Butterfly Model configured with "BF UMCF Properties".
        _folder_: Optional output case directory. Defaults to
            <default_simulation_folder>/<model.identifier>.
        _distro_: Optional text name of the WSL2 Linux distribution.
            (Default: "Ubuntu-24.04").
        _run_mesh_: Boolean to run meshing (--mesh-backend auto) before solving,
            or False (--mesh-backend none) to reuse an already-meshed case from
            "BF Run Mesh". (Default: True).
        _run_calc_lai_: Boolean to run the UMCF calcLAI utility before solving
            when vegetationProperties is enabled (in bfUrbanHAM mode calcLAI
            runs automatically whenever a vegetation canopy is present).
            (Default: False).
        _stage_: Boolean to stage the case to native WSL2 Linux ext4 for fast
            OpenFOAM I/O. (Default: True).
        _write: Boolean. Set to True to write the OpenFOAM v13 UMCF case
            directory.
        run_: Boolean or integer controlling solver execution (requires
            _write = True). Choose from:
            * 0 - Do not run (default; write case only)
            * 1 - Interactive TUI console window with live residuals and
                  [W]/[S]/[K] controls (equivalent to True)
            * 2 - Silent background run with no console window (for parametric
                  or batch studies)
        force_: Optional boolean for "BF Wind Rose" models. Set True to re-solve
            every wind direction instead of resuming matching solutions.
            (Default: False).

    Returns:
        report: Check here to see a report of the UMCF OpenFOAM run.
        case_dir: Path to the OpenFOAM v13 UMCF case directory (or the folder
            containing wind_study.json for wind rose studies).
        residuals_json: JSON text of final field residuals (or written time
            steps and per-region mesh summary for bfUrbanHAM).
        ok: Boolean indicating whether the solver exited cleanly (code 0).
        solution: A ButterflySolution handle (or full wind study for
            "BF Wind Rose" models) for single-wire handoff to
            "BF Run PostProcess" or "BF Probe Series". Empty when idle,
            write-only, stopped, or failed.
        directions: List of wind study azimuth angles in degrees (in input
            order).
        case_dirs: List of sector OpenFOAM case directories for individual mesh
            and field inspection.
"""

ghenv.Component.Name = 'BF Run UMCF'
ghenv.Component.NickName = 'RunUMCF'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '7 :: Simulate'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

import json
import os
import tempfile
import time

try:
    from butterfly.config import folders
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.bridge import (
        dump_temp_bfjson,
        resolve_run_mode,
        run_butterfly_cli,
    )
    from butterfly_grasshopper.diagnostics import (
        emit_error,
        format_idle_report,
        format_success_report,
        format_waiting_report,
    )
    from butterfly_grasshopper.solution import (
        build_solution,
        solver_completed_for_solution,
    )
    from butterfly_grasshopper.umcfutil import is_coupled_ham_model_gh
    from butterfly_grasshopper.windstudy import begin_evaluation, run_study_component, wind_settings
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


case_dir = None
residuals_json = '{}'
ok = False
solution = None
directions, case_dirs = [], []
begin_evaluation(ghenv.Component)

if not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Run UMCF',
        ['_model', '_write'],
        'Connect a UMCF-configured Model (from BF UMCF Properties) to _model and a Boolean Toggle to _write.',
    ))
elif wind_settings(_model):
    try:
        case_dir, residuals_json, ok, solution, directions, case_dirs = run_study_component(
            ghenv.Component, _model, _folder_, _write, run_, _distro_, _stage_,
            globals().get('_run_mesh_'), globals().get('force_'), globals().get('_run_calc_lai_'))
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, 'BF Run UMCF', exc, context='directional wind study')
elif not _write:
    distro_preview = str(_distro_) if _distro_ else folders.wsl_distro
    _rm_prev = globals().get('_run_mesh_')
    run_mesh_preview = True if _rm_prev is None else bool(_rm_prev)
    coupled_ham_preview = is_coupled_ham_model_gh(_model)
    solver_hint = 'bfUrbanHAM' if coupled_ham_preview else 'foamRun -solver urbanMicroclimate'
    print(format_idle_report(
        'BF Run UMCF',
        'Set _write = True to write the OpenFOAM v13 UMCF case; also set run_ = True to run {}.'.format(solver_hint),
        ready_summary='Model "{}" | solver={} | distro={} | run_mesh={} | calcLAI={}'.format(
            getattr(_model, 'identifier', 'unnamed'),
            'bfUrbanHAM' if coupled_ham_preview else 'urbanMicroclimate',
            distro_preview,
            run_mesh_preview,
            bool(_run_calc_lai_),
        ),
    ))
else:
    distro = str(_distro_) if _distro_ else folders.wsl_distro
    stage_enabled = True if (_stage_ is None or bool(_stage_)) else False
    coupled_ham = is_coupled_ham_model_gh(_model)
    base_folder = _folder_ if _folder_ else os.path.join(
        folders.default_simulation_folder, _model.identifier
    )
    run_model_snapshot = _model.duplicate()
    should_run, ui_mode = resolve_run_mode(run_)

    if coupled_ham:
        # Coupled UMCF-HAM pipeline (bfUrbanHAM + calcLAI + viewFactorsGen + solarRayTracingGen)
        try:
            bfjson_path = dump_temp_bfjson(
                run_model_snapshot,
                tempfile.gettempdir(),
                name='bf_umcf_ham_{}'.format(run_model_snapshot.identifier),
            )
            if not should_run:
                write_res = run_butterfly_cli(
                    ['umcf', 'write', bfjson_path, '--case-dir', base_folder],
                    parse_json=True,
                )
                case_dir = (write_res['data'] or {}).get('case_dir', base_folder)
                print(format_idle_report(
                    'BF Run UMCF',
                    'Set run_ = True (1 = interactive TUI, 2 = silent) to execute bfUrbanHAM inside WSL2.',
                    ready_summary='OpenFOAM v13 coupled UMCF-HAM case written to: {}'.format(case_dir),
                ))
            else:
                target_out = base_folder
                if os.path.isdir(target_out) and os.listdir(target_out):
                    stamp = time.strftime('%Y%m%d_%H%M%S')
                    cand = os.path.join(base_folder, 'run_{}'.format(stamp))
                    idx = 1
                    while os.path.exists(cand):
                        idx += 1
                        cand = os.path.join(base_folder, 'run_{}_{}'.format(stamp, idx))
                    target_out = cand
                run_res = run_butterfly_cli(
                    [
                        'umcf', 'run-ham', bfjson_path,
                        '--output-dir', target_out,
                        '--action', 'solve',
                        '--distro', distro,
                    ],
                    parse_json=True,
                    check=False,
                    ui_mode=ui_mode,
                )
                payload = run_res['data'] or {}
                ok = (run_res['returncode'] == 0) and bool(payload.get('ok', True))
                case_dir = payload.get('case_dir', base_folder)
                checks = payload.get('mesh') or {}
                reg_names = sorted(checks.keys()) if isinstance(checks, dict) else []
                times_written = payload.get('times') or []
                residuals_json = json.dumps(
                    {'solver': 'bfUrbanHAM', 'times': times_written, 'mesh': checks},
                    indent=2,
                )
                if not ok:
                    emit_error(
                        ghenv.Component,
                        give_warning,
                        'BF Run UMCF',
                        run_res,
                        distro=distro,
                        context='UMCF-HAM solver (bfUrbanHAM)',
                    )
                else:
                    mesh_all_ok = all(checks[r].get('passed', True) for r in reg_names) if reg_names else True
                    if not mesh_all_ok:
                        give_warning(ghenv.Component, 'One or more HAM regions reported checkMesh warnings.')
                    summary_lines = [
                        'Case dir: {}'.format(case_dir),
                        'Solver: bfUrbanHAM (coupled UMCF + porous HAM + radiation)',
                        'Times written: {}'.format(', '.join(str(t) for t in times_written) or 'none'),
                    ]
                    if reg_names:
                        summary_lines.append(
                            'Regions: ' + ' | '.join(
                                '{}: {} cells (ok={})'.format(r, checks[r].get('cells', 0), checks[r].get('passed', True))
                                for r in reg_names
                            )
                        )
                    solution = build_solution(
                        case_dir=case_dir,
                        model=run_model_snapshot,
                        distro=distro,
                        stage=stage_enabled,
                        solver='bfUrbanHAM',
                        dialect='foundation_v13',
                        payload=payload,
                        regions=reg_names or ['air'],
                    )
                    print(format_success_report(
                        'BF Run UMCF',
                        summary_lines,
                        next_step='Connect case_dir or solution to BF Probe Series / BF Run PostProcess (region_="air") or BF Check Mesh.',
                    ))
        except Exception as exc:
            emit_error(
                ghenv.Component,
                give_warning,
                'BF Run UMCF',
                exc,
                distro=distro,
                context='UMCF-HAM execution',
            )
    else:
        # Single-region urbanMicroclimate / foamMultiRun CHT pipeline
        try:
            stage_flag = '--stage' if stage_enabled else '--no-stage'
            bfjson_path = dump_temp_bfjson(
                run_model_snapshot, base_folder, name=run_model_snapshot.identifier
            )
            write_res = run_butterfly_cli(
                ['umcf', 'write', bfjson_path, '--case-dir', base_folder],
                parse_json=True,
            )
            case_dir = (write_res['data'] or {}).get('case_dir', base_folder)
        except Exception as exc:
            emit_error(
                ghenv.Component,
                give_warning,
                'BF Run UMCF',
                exc,
                distro=distro,
                context='UMCF case writing',
            )
            case_dir = None

        if case_dir is not None:
            if not should_run:
                print(format_idle_report(
                    'BF Run UMCF',
                    'Set run_ = True (1 = interactive TUI, 2 = silent) to execute foamRun -solver urbanMicroclimate inside WSL2.',
                    ready_summary='OpenFOAM v13 UMCF case written to: {}'.format(case_dir),
                ))
            else:
                _rm_in = globals().get('_run_mesh_')
                run_mesh = True if _rm_in is None else bool(_rm_in)
                mesh_backend_flag = 'auto' if run_mesh else 'none'
                run_args = [
                    'umcf', 'run', case_dir,
                    '--mesh-backend', mesh_backend_flag,
                    '--distro', distro,
                    '--n-processors', str(_model.solver_settings.n_processors),
                    stage_flag,
                ]
                if _run_calc_lai_:
                    run_args.append('--calc-lai')

                try:
                    run_res = run_butterfly_cli(
                        run_args,
                        parse_json=True,
                        check=False,
                        ui_mode=ui_mode,
                    )
                except Exception as exc:
                    emit_error(
                        ghenv.Component,
                        give_warning,
                        'BF Run UMCF',
                        exc,
                        distro=distro,
                        context='UMCF solver',
                    )
                    run_res = None

                if run_res is not None:
                    payload = run_res['data'] or {}
                    ok = (run_res['returncode'] == 0) and bool(payload.get('ok', True))
                    residuals_json = json.dumps(payload.get('final_residuals', payload), indent=2)
                    if not ok:
                        emit_error(
                            ghenv.Component,
                            give_warning,
                            'BF Run UMCF',
                            run_res,
                            distro=distro,
                            context='UMCF solver',
                        )
                    else:
                        summary_lines = [
                            'Case dir: {}'.format(case_dir),
                            'Solver: foamRun -solver urbanMicroclimate (mesh_backend={}, calcLAI={})'.format(
                                mesh_backend_flag, bool(_run_calc_lai_)
                            ),
                        ]
                        if payload.get('stage_stopped'):
                            stopped_st = payload.get('stopped_after_stage') or 'meshing'
                            summary_lines.append(
                                'Stopped cleanly after stage "{}" per user request ([S] Stop After Stage); results synced to case_dir.'.format(
                                    stopped_st
                                )
                            )
                            next_hint = 'Inspect mesh with BF Load Mesh / BF Check Mesh, then re-run with _run_mesh_ = False.'
                        else:
                            if payload.get('early_stopped'):
                                stop_t = payload.get('early_stop_time')
                                iters_map = payload.get('iterations')
                                iter_count = max(iters_map.values()) if (isinstance(iters_map, dict) and iters_map) else None
                                at_txt = ''
                                if stop_t is not None:
                                    at_txt = ' at Time = {}'.format(stop_t)
                                elif iter_count is not None:
                                    at_txt = ' after {} iterations'.format(iter_count)
                                summary_lines.append(
                                    'Early stopped cleanly ([W] Write Now){} -- all fields written and synced for BF Run PostProcess.'.format(
                                        at_txt
                                    )
                                )
                            final_res = payload.get('final_residuals')
                            if isinstance(final_res, dict) and final_res:
                                res_pairs = ', '.join(
                                    '{}={:.2e}'.format(k, float(v))
                                    for k, v in sorted(final_res.items())
                                )
                                summary_lines.append('Final residuals: {}'.format(res_pairs))
                            else:
                                summary_lines.append('Final residuals: {}'.format(residuals_json))
                            if solver_completed_for_solution(run_res['returncode'], payload):
                                w_data = write_res['data'] or {}
                                solver_name = payload.get('solver') or w_data.get('solver') or 'urbanMicroclimate'
                                solution = build_solution(
                                    case_dir=case_dir,
                                    model=run_model_snapshot,
                                    distro=distro,
                                    stage=stage_enabled,
                                    solver=solver_name,
                                    dialect='foundation_v13',
                                    payload=payload,
                                    regions=payload.get('regions'),
                                )
                            next_hint = 'Connect solution directly to BF Run PostProcess._case_dir (_run = True) to extract U, T, and w for BF Spatial UTCI.'
                        print(format_success_report(
                            'BF Run UMCF',
                            summary_lines,
                            next_step=next_hint,
                        ))
