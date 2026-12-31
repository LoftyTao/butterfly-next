# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Write and run an OpenFOAM Foundation v13 Carbonfly indoor CO2 and thermal CFD
case in WSL2.
_
Invokes the CPython 3 Butterfly CLI bridge ("butterfly carbonfly write" and
"butterfly carbonfly run") to generate OpenFOAM v13 multicomponentFluid or
passive-scalar dictionaries (0/CO2, 0/air, 0/T, 0/U, 0/p_rgh, P1 radiation, and
native mapped recirculation BCs), optionally mesh, and solve inside WSL2
Ubuntu-24.04 using native Linux ext4 staging.
-

    Args:
        _model: A Butterfly Model configured with "BF Carbonfly Properties".
        _folder_: Optional output case directory. Defaults to
            <default_simulation_folder>/<model.identifier>.
        _distro_: Optional text name of the WSL2 Linux distribution.
            (Default: "Ubuntu-24.04").
        _run_mesh_: Boolean to run meshing (--mesh) before executing the
            Carbonfly solver. (Default: True).
        _stage_: Boolean to stage the case to native WSL2 Linux ext4 for fast
            OpenFOAM I/O. (Default: True).
        _write: Boolean. Set to True to write the OpenFOAM v13 Carbonfly case
            directory.
        run_: Boolean or integer controlling solver execution (requires
            _write = True). Choose from:
            * 0 - Do not run (default; write case only)
            * 1 - Interactive TUI console window with live residuals and
                  [W]/[S]/[K] controls (equivalent to True)
            * 2 - Silent background run with no console window (for parametric
                  or batch studies)
        _numerics_: Optional Carbonfly numerical profile. For steady OF13
            rooms with exhalation use steady-staged (warm-up then limited
            linear upwind) or steady-robust (first-order upwind). Use
            steady-excess for a single supply without indoor CO2 sources.
            For dynamic breathing use transient-robust to check every step.
            These profiles require the Butterfly Carbonfly library.
            Leave empty to use transient-v13 on compatible OF13 transients
            or standard on other OF13 multicomponent models. Use transient-damped
            for stronger under-relaxation. Both transient-v13 and transient-damped
            use the native OF13 wall function. Set the iteration or time limit
            on BF Carbonfly Properties.
        _manikin_mesh_: Optional text. Leave empty to keep the model settings.
            Use fine to raise snappyHexMesh refinement on body surfaces to
            at least (5, 7) and mouths to (6, 8). Rebuild the mesh before solving.

    Returns:
        report: Check here to see a report of the Carbonfly OpenFOAM run.
        case_dir: Path to the OpenFOAM v13 Carbonfly case directory.
        residuals_json: JSON text of final field residuals (U, p_rgh, h, CO2,
            k, epsilon).
        ok: Boolean indicating a successful run. With steady-staged, both
            phases must finish and all final initial residuals must be below
            1e-5. With transient-robust or transient-damped, every step must pass
            through the requested end time. The native transient-v13 profile reports
            unmet steps as a warning. A manual stop is reported separately.
        solution: A ButterflySolution handle for single-wire handoff to
            "BF Run PostProcess" (None when idle, write-only, stopped, or
            failed).
"""

ghenv.Component.Name = 'BF Run Carbonfly'
ghenv.Component.NickName = 'RunCarbonfly'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '7 :: Simulate'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

import json
import os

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

if not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Run Carbonfly',
        ['_model', '_write'],
        'Connect a Carbonfly-configured Model (from BF Carbonfly Properties) to _model and a Boolean Toggle to _write.',
    ))
elif not _write:
    distro_preview = str(_distro_) if _distro_ else folders.wsl_distro
    run_mesh_preview = True if _run_mesh_ is None else bool(_run_mesh_)
    print(format_idle_report(
        'BF Run Carbonfly',
        'Set _write = True to write the OpenFOAM v13 Carbonfly case; also set run_ = True to solve in WSL2.',
        ready_summary='Model "{}" | distro={} | run_mesh={}'.format(
            getattr(_model, 'identifier', 'unnamed'),
            distro_preview,
            run_mesh_preview,
        ),
    ))
else:
    distro = str(_distro_) if _distro_ else folders.wsl_distro
    stage_enabled = True if (_stage_ is None or bool(_stage_)) else False
    run_model_snapshot = None
    try:
        base_folder = _folder_ if _folder_ else os.path.join(
            folders.default_simulation_folder, _model.identifier
        )
        stage_flag = '--stage' if stage_enabled else '--no-stage'
        run_mesh = True if _run_mesh_ is None else bool(_run_mesh_)
        run_model_snapshot = _model.duplicate()

        bfjson_path = dump_temp_bfjson(run_model_snapshot, base_folder, name=run_model_snapshot.identifier)
        write_args = ['carbonfly', 'write', bfjson_path, '--case-dir', base_folder]
        profile = str(globals().get('_numerics_') or '').strip()
        if profile:
            write_args.extend(['--numerics', profile])
        manikin_mesh = str(globals().get('_manikin_mesh_') or '').strip().lower()
        if manikin_mesh:
            write_args.extend(['--manikin-mesh', manikin_mesh])
        write_res = run_butterfly_cli(write_args, parse_json=True)
        case_dir = (write_res['data'] or {}).get('case_dir', base_folder)
    except Exception as exc:
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Run Carbonfly',
            exc,
            distro=distro,
            context='Carbonfly case writing',
        )
        case_dir = None

    if case_dir is not None:
        should_run, ui_mode = resolve_run_mode(run_)
        if not should_run:
            w_data = write_res['data'] or {}
            print(format_idle_report(
                'BF Run Carbonfly',
                'Set run_ = True (1 = interactive TUI, 2 = silent) to execute the Carbonfly case inside WSL2.',
                ready_summary='Carbonfly case written to: {} (solver_mode={}, sim_mode={}, numerics={}, manikin_mesh={})'.format(
                    case_dir,
                    w_data.get('solver_mode', 'multicomponent'),
                    w_data.get('simulation_mode', 'steady'),
                    w_data.get('numerics', 'default'),
                    w_data.get('manikin_mesh', 'model'),
                ),
            ))
        else:
            n_procs = getattr(getattr(_model, 'solver_settings', None), 'n_processors', 1) or 1
            mesh_backend = getattr(getattr(_model, 'mesh_settings', None), 'backend', 'blockMesh')
            if mesh_backend not in ('blockMesh', 'snappyHexMesh'):
                mesh_backend = 'snappyHexMesh'

            run_args = [
                'carbonfly', 'run', case_dir,
                '--mesh' if run_mesh else '--no-mesh',
                '--mesh-backend', str(mesh_backend),
                '--n-processors', str(int(n_procs)),
                '--distro', distro,
                stage_flag,
            ]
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
                    'BF Run Carbonfly',
                    exc,
                    distro=distro,
                    context='Carbonfly solver',
                )
                run_res = None

            if run_res is not None:
                payload = run_res['data'] or {}
                ok = (run_res['returncode'] == 0) and bool(payload.get('ok', True))
                residuals_json = json.dumps(payload.get('final_residuals', payload), indent=2)
                if not ok:
                    failure = (payload.get('transient_convergence') or {}).get('first_failure')
                    if failure:
                        print('First failed time step at {} s. {}'.format(
                            failure.get('time'), failure.get('reason') or failure.get('initial')
                        ))
                    emit_error(
                        ghenv.Component,
                        give_warning,
                        'BF Run Carbonfly',
                        run_res,
                        distro=distro,
                        context='Carbonfly solver',
                    )
                else:
                    summary_lines = [
                        'Case dir: {}'.format(case_dir),
                        'Solver: Carbonfly OpenFOAM v13 (mesh={}, backend={})'.format(
                            run_mesh, mesh_backend
                        ),
                    ]
                    summary_lines.append('Numerics: {}'.format(
                        (write_res['data'] or {}).get('numerics', 'default')
                    ))
                    convergence = payload.get('steady_convergence')
                    if convergence and convergence.get('warmup_iteration') is not None:
                        summary_lines.append('Warm-up ended at iteration {}.'.format(
                            convergence['warmup_iteration']
                        ))
                    if convergence and convergence.get('ok') and convergence.get('initial'):
                        initial = convergence['initial']
                        peak = max(initial, key=initial.get)
                        summary_lines.append(
                            'Iteration {} passed 1e-5. Largest initial residual {} = {:.7g}.'.format(
                                convergence['converged_in'], peak, initial[peak]
                            )
                        )
                        defect = convergence.get('co2_l1_defect_over_supply')
                        if defect is not None:
                            summary_lines.append('CO2 physical L1 defect / supply = {:.7g}.'.format(defect))
                    transient = payload.get('transient_convergence')
                    if transient and not transient.get('ok'):
                        warning = '{} of {} steps passed 1e-5. Check transient convergence.'.format(
                            transient.get('passed', 0), transient.get('steps', 0)
                        )
                        summary_lines.append(warning)
                        give_warning(ghenv.Component, warning)
                    if transient and transient.get('ok') and transient.get('worst'):
                        worst = transient['worst']
                        summary_lines.append(
                            '{}/{} time steps passed 1e-5. Largest final-sweep initial residual '
                            '{} = {:.7g} at {} s.'.format(
                                transient['passed'], transient['steps'], worst['field'],
                                worst['initial'], worst['time']
                            )
                        )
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
                            solution = build_solution(
                                case_dir=case_dir,
                                model=run_model_snapshot,
                                distro=distro,
                                stage=stage_enabled,
                                solver='carbonfly',
                                dialect='foundation_v13',
                                payload=payload,
                            )
                        next_hint = 'Connect solution directly to BF Run PostProcess._case_dir (_run = True), then wire probe_results into BF Carbonfly IAQ Comfort.'
                    print(format_success_report(
                        'BF Run Carbonfly',
                        summary_lines,
                        next_step=next_hint,
                    ))
