# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Write an OpenFOAM case and run WSL2 blockMesh, surfaceFeatures, snappyHexMesh,
and checkMesh.
_
Executes in CPython 3 through the Butterfly CLI bridge using native Linux ext4
staging for high I/O speed, returning a structured MeshQualityReport with
automated quality gating and remediation hints.
-

    Args:
        _model: A Butterfly Model object with MeshSettings configured.
        _folder_: Optional output case directory. Defaults to
            <default_simulation_folder>/<model.identifier>.
        _distro_: Optional text name of the WSL2 Linux distribution.
            (Default: "Ubuntu-24.04").
        _stage_: Boolean to stage the case to native WSL2 Linux ext4 for faster
            meshing I/O. (Default: True).
        _write: Boolean. Set to True to write the .bfjson and OpenFOAM case
            files to disk.
        run_: Boolean or integer controlling WSL2 meshing execution (requires
            _write = True). Choose from:
            * 0 - Do not run (default; write case only)
            * 1 - Interactive TUI console window with live progress and [S]/[K]
                  controls (equivalent to True)
            * 2 - Silent background run with no console window (for parametric
                  or batch studies)

    Returns:
        report: Check here to see a report of the OpenFOAM meshing run.
        case_dir: Path to the generated OpenFOAM case directory.
        quality: A Butterfly MeshQualityReport object (when run_ is enabled).
        passed: Boolean indicating whether checkMesh passed all quality gates.
"""

ghenv.Component.Name = 'BF Run Mesh'
ghenv.Component.NickName = 'RunMesh'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '7 :: Simulate'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

import os

try:
    from butterfly.config import folders
    from butterfly.mesh import MeshQualityReport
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
        format_warning_report,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


def _detect_case_writer(model):
    """Select the appropriate Butterfly CLI case writer ('umcf', 'carbonfly', or 'openfoam')."""
    study_type = str(getattr(model, 'study_type', '') or '').strip().lower()
    if study_type == 'umcf':
        return 'umcf'
    props = getattr(model, 'properties', None)
    raw_ext = getattr(props, '_raw_extensions', None) or {}
    if raw_ext.get('carbonfly') is not None:
        return 'carbonfly'
    ss = getattr(model, 'solver_settings', None)
    if getattr(ss, 'solver', None) == 'multicomponentFluid':
        return 'carbonfly'
    cf_obj = getattr(props, '_carbonfly', None)
    if cf_obj is not None:
        try:
            is_modified = cf_obj.to_dict() != cf_obj.__class__().to_dict()
        except Exception:
            is_modified = False
        if study_type == 'indoor' or is_modified:
            return 'carbonfly'
    for surf in getattr(model, 'surfaces', ()):
        if getattr(surf, 'bc_type', None) in ('HumanRespirationBC', 'RecirculationBC'):
            return 'carbonfly'
        s_props = getattr(surf, 'properties', None)
        s_raw = getattr(s_props, '_raw_extensions', None) or {}
        if s_raw.get('carbonfly') is not None:
            return 'carbonfly'
    return 'openfoam'


case_dir = None
quality = None
passed = False

if not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Run Mesh',
        ['_model', '_write'],
        'Connect a Butterfly Model (from BF Model) to _model and a Boolean Toggle to _write.',
    ))
elif not _write:
    distro_preview = str(_distro_) if _distro_ else folders.wsl_distro
    backend_preview = getattr(getattr(_model, 'mesh_settings', None), 'backend', 'snappyHexMesh')
    dialect_preview = getattr(getattr(_model, 'solver_settings', None), 'dialect', 'foundation_v13')
    print(format_idle_report(
        'BF Run Mesh',
        'Set _write = True to export the OpenFOAM case; also set run_ = True to execute WSL2 meshing and checkMesh.',
        ready_summary='Model "{}" | backend={} | dialect={} | distro={}'.format(
            getattr(_model, 'identifier', 'unnamed'),
            backend_preview,
            dialect_preview,
            distro_preview,
        ),
    ))
else:
    distro = str(_distro_) if _distro_ else folders.wsl_distro
    try:
        base_folder = _folder_ if _folder_ else os.path.join(
            folders.default_simulation_folder, _model.identifier
        )
        stage_flag = '--stage' if (_stage_ is None or bool(_stage_)) else '--no-stage'
        dialect = _model.solver_settings.dialect

        writer_kind = _detect_case_writer(_model)
        bfjson_path = dump_temp_bfjson(_model, base_folder, name=_model.identifier)
        if writer_kind == 'umcf':
            write_cmd = ['umcf', 'write', bfjson_path, '--case-dir', base_folder]
        elif writer_kind == 'carbonfly':
            write_cmd = ['carbonfly', 'write', bfjson_path, '--case-dir', base_folder]
        else:
            write_cmd = ['openfoam', 'write', bfjson_path, '--case-dir', base_folder, '--dialect', dialect]
        write_res = run_butterfly_cli(
            write_cmd,
            parse_json=True,
        )
        case_dir = (write_res['data'] or {}).get('case_dir', base_folder)
    except Exception as exc:
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Run Mesh',
            exc,
            distro=distro,
            context='case writing',
        )
        case_dir = None

    if case_dir is not None:
        should_run, ui_mode = resolve_run_mode(run_)
        if not should_run:
            backend = _model.mesh_settings.backend
            print(format_idle_report(
                'BF Run Mesh',
                'Set run_ = True (1 = interactive TUI, 2 = silent) to execute WSL2 {} meshing and checkMesh quality audit.'.format(backend),
                ready_summary='OpenFOAM ({}) case written to: {}'.format(dialect, case_dir),
            ))
        else:
            backend = _model.mesh_settings.backend
            n_procs = str(_model.mesh_settings.n_processors)
            try:
                mesh_res = run_butterfly_cli(
                    [
                        'openfoam', 'mesh', case_dir,
                        '--backend', backend,
                        '--n-processors', n_procs,
                        '--dialect', dialect,
                        '--distro', distro,
                        stage_flag,
                    ],
                    parse_json=True,
                    ui_mode=ui_mode,
                )
            except Exception as exc:
                emit_error(
                    ghenv.Component,
                    give_warning,
                    'BF Run Mesh',
                    exc,
                    distro=distro,
                    context='meshing',
                )
                mesh_res = None

            if mesh_res is not None:
                q_data = mesh_res['data'] or {}
                if q_data.get('type') == 'MeshQualityReport' and 'n_cells' in q_data:
                    quality = MeshQualityReport.from_dict(q_data)
                    passed = quality.passed
                else:
                    quality = MeshQualityReport(
                        passed=bool(q_data.get('passed', False)),
                        n_cells=int(q_data.get('n_cells', q_data.get('cells', 0))),
                        n_faces=int(q_data.get('n_faces', q_data.get('faces', 0))),
                        n_points=int(q_data.get('n_points', q_data.get('points', 0))),
                        max_non_orthogonality=float(q_data.get('max_non_orthogonality', 0.0)),
                        avg_non_orthogonality=float(q_data.get('avg_non_orthogonality', 0.0)),
                        max_skewness=float(q_data.get('max_skewness', 0.0)),
                        max_aspect_ratio=float(q_data.get('max_aspect_ratio', 1.0)),
                        min_volume=float(q_data.get('min_volume', 0.0)),
                        n_failed_checks=int(q_data.get('n_failed_checks', 0)),
                        warnings=q_data.get('warnings', []),
                        remediation_hints=q_data.get('remediation_hints', []),
                    )
                    passed = quality.passed
                stage_stopped = bool(q_data.get('stage_stopped', False))
                stopped_stage = q_data.get('stopped_after_stage') or 'meshing'
                if passed:
                    summary_lines = [
                        'Case dir: {}'.format(case_dir),
                        'Quality: {}'.format(quality),
                    ]
                    if stage_stopped:
                        summary_lines.append(
                            'Stopped cleanly after stage "{}" per user request ([S] Stop After Stage); polyMesh synced to case_dir.'.format(
                                stopped_stage
                            )
                        )
                    print(format_success_report(
                        'BF Run Mesh',
                        summary_lines,
                        next_step='Proceed to BF Run OpenFOAM (set _run_mesh_ = False to reuse this mesh) or BF Run UMCF.',
                    ))
                else:
                    hints = list(quality.remediation_hints) if quality.remediation_hints else [
                        'Verify loc_in_mesh_ lies strictly inside the fluid region.',
                        'Adjust _cell_size_ or reduce snappyHexMesh surface refinement / boundary layers.',
                        'Run BF Validate Model (_check_watertight_ = True) and inspect log.checkMesh.',
                    ]
                    warn_cause = '; '.join(quality.warnings) if quality.warnings else 'One or more checkMesh quality thresholds failed.'
                    short_warn, rep = format_warning_report(
                        'BF Run Mesh',
                        'checkMesh failed quality gate ({} cells, maxNonOrtho={:.1f}, maxSkew={:.2f}).'.format(
                            quality.n_cells,
                            quality.max_non_orthogonality,
                            quality.max_skewness,
                        ),
                        cause=warn_cause,
                        next_steps=hints,
                        details=[str(quality), 'Inspect log.checkMesh in: {}'.format(case_dir)],
                    )
                    give_warning(ghenv.Component, short_warn)
                    print(rep)
