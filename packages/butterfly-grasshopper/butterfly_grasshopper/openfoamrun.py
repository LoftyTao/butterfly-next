# coding: utf-8
"""Shared Grasshopper execution path for BF Run OpenFOAM and direct recipes."""
from __future__ import absolute_import, print_function

import json
import os

from butterfly.config import folders
from butterfly.model import Model

from . import bridge
from .diagnostics import (
    emit_error, format_idle_report, format_success_report, format_waiting_report,
    format_warning_report,
)
from .solution import build_solution, solver_completed_for_solution
from .windstudy import run_study_component, wind_settings


_BUOYANT_SOLVERS = (
    'fluid', 'multicomponentFluid', 'buoyantSimpleFoam',
    'buoyantBoussinesqSimpleFoam', 'buoyantPimpleFoam',
)


def single_region_model(source, settings, study_type):
    """Install independent solver controls without dropping another study's setup."""
    if source is None:
        return None
    if not isinstance(source, Model):
        raise TypeError('Connect a Butterfly Model to model_.')
    ss = source.solver_settings
    if ss.multi_region is not None or ss.solver == 'foamMultiRun':
        raise ValueError('Use BF MultiRegion Recipe for a multi-region model.')
    if source.study_type == 'umcf' or ss.solver == 'urbanMicroclimate':
        raise ValueError('Use BF Run UMCF for an urban microclimate model.')
    if ss.solver == 'multicomponentFluid':
        raise ValueError('Use BF Run Carbonfly for a multicomponentFluid model.')
    if study_type == 'indoor' and wind_settings(source):
        raise ValueError('Use BF Outdoor Wind Recipe for a wind rose model.')
    model = source.duplicate()
    model.solver_settings = settings.duplicate()
    model.study_type = study_type
    return model


def _recipe_switch(value, name):
    """Reject stray panel text before the bridge's legacy truthy/TUI fallback."""
    if value is None:
        return False
    token = u'{}'.format(value).strip().lower()
    if token in ('', 'false', 'no', 'off', 'none'):
        return False
    if token in ('true', 'yes', 'on'):
        return True
    if name == 'run_' and token in (
            'tui', 'console', 'interactive', 'silent', 'headless', 'background', 'quiet'):
        return token
    try:
        number = float(token)
    except ValueError:
        number = None
    if number in (0, 1) or (number == 2 and name == 'run_'):
        return int(number)
    choices = '0, 1 or 2' if name == 'run_' else 'False or True'
    raise ValueError('Set {} to {}.'.format(name, choices))


def run_recipe(component, give_warning, model, folder, write, run_mode):
    """A disconnected write toggle follows run_. Explicit False always vetoes I/O."""
    try:
        if write is not None and not _recipe_switch(write, '_write_'):
            if model is not None:
                print(format_idle_report(component.Name, 'Disconnect _write_ or set it to True to enable execution.'))
            return None, None
        mode = _recipe_switch(run_mode, 'run_')
        if write is None and not bridge.resolve_run_mode(mode)[0]:
            if model is not None:
                print(format_idle_report(
                    component.Name, 'Set run_ to 1 (TUI) or 2 (silent). For files only set _write_ to True.'))
            return None, None
        if model is None:
            print(format_waiting_report(component.Name, 'model_', 'Connect BF Model.model to model_.'))
            return None, None
        if model.solver_settings.multi_region is not None and wind_settings(model):
            raise ValueError('Disconnect BF Wind Rose. Directional studies require a single fluid region.')
    except ValueError as exc:
        give_warning(component, str(exc))
        print('[ERROR] {}'.format(exc))
        return None, None
    outputs = run_openfoam(component, give_warning, model, folder, True, mode)
    return outputs[0], outputs[3]


def _solver_args(case_dir, settings, multi, mesh, options):
    if multi:
        args = ['openfoam', 'run-multiregion', case_dir]
    else:
        args = ['openfoam', 'run', case_dir, '--solver', settings.solver,
                '--steady' if settings.steady else '--transient']
    args.extend(['--n-processors', str(settings.n_processors)] + options)
    if multi:
        args.append('--run-mesh' if mesh else '--no-mesh')
    else:
        if (settings.fluid_properties.buoyancy_model != 'none'
                or settings.solver in _BUOYANT_SOLVERS):
            args.append('--buoyant')
        if settings.init_with_potential_foam:
            args.append('--potential-init')
    return args


def _mesh_summary(component, give_warning, data):
    cells = data.get('n_cells', data.get('cells', 0))
    passed = data.get('passed', True)
    if not passed:
        warning, report = format_warning_report(
            component.Name,
            'checkMesh reported quality warnings ({} cells).'.format(cells),
            cause='; '.join(data.get('warnings') or []) or 'Mesh quality checks reported warnings.',
            next_steps=data.get('remediation_hints') or [
                'Run BF Run Mesh to inspect the full MeshQualityReport and log.checkMesh.',
                'Tighten _cell_size_ or verify geometry watertightness with BF Validate Model.',
            ],
        )
        give_warning(component, warning)
        print(report)
    return 'Meshed case: {} cells (checkMesh passed={}).'.format(cells, passed)


def _report_stop(component, lines, data, default_stage):
    stage = data.get('stopped_after_stage') or default_stage
    lines.append('Stopped cleanly after stage "{}" ([S] Stop After Stage). Solver skipped.'.format(stage))
    print(format_success_report(
        component.Name, lines, next_step='Inspect the synced files in case_dir before running again.'))


def _report_solution(component, lines, data, residuals_json, multi):
    if data.get('early_stopped'):
        time = data.get('early_stop_time')
        iterations = data.get('iterations')
        at = ''
        if time is not None:
            at = ' at Time = {}'.format(time)
        elif isinstance(iterations, dict) and iterations:
            at = ' after {} iterations'.format(max(iterations.values()))
        lines.append('Early stopped cleanly ([W] Write Now){}. Fields synced to case_dir.'.format(at))
    residuals = data.get('final_residuals')
    if isinstance(residuals, dict) and residuals:
        residuals_json = ', '.join('{}={:.2e}'.format(k, float(v)) for k, v in sorted(residuals.items()))
    if not data.get('early_stopped') and 'convergence_iterations' in data:
        iterations = data['convergence_iterations']
        if iterations is None:
            lines.append('Run finished without a steady convergence message. '
                         'Review the log and monitored values before using the result.')
        else:
            lines.append('OpenFOAM reported convergence after {} iterations.'.format(iterations))
    lines.append('Last initial residuals: {}'.format(residuals_json))
    hint = 'Connect solution to BF Run PostProcess._case_dir.'
    if multi:
        hint += ' Select a region with region_.'
    print(format_success_report(component.Name, lines, next_step=hint))


def run_openfoam(component, give_warning, model, folder, write, run_mode,
                 distro=None, stage=None, mesh=None, force=False, calc_lai=False):
    """Return case_dir, residuals_json, ok, solution, directions and case_dirs.

    Call windstudy.begin_evaluation before validating inputs on components that
    can submit wind jobs, including when inputs have just been disconnected.
    """
    case_dir, residuals_json = None, '{}'
    distro = str(distro or folders.wsl_distro)
    stage = stage is None or bool(stage)
    mesh = mesh is None or bool(mesh)
    context = 'case writing'
    try:
        if wind_settings(model):
            context = 'directional wind study'
            return run_study_component(
                component, model, folder, write, run_mode, distro, stage, mesh, force, calc_lai)
        if not write:
            print(format_idle_report(
                component.Name, 'Enable _write to write the case and run_ to solve.',
                ready_summary='Model "{}" | solver={} | dialect={} | distro={}'.format(
                    model.identifier, model.solver_settings.solver, model.solver_settings.dialect, distro)))
            return None, '{}', False, None, [], []

        snapshot = model.duplicate()
        ss = snapshot.solver_settings
        multi = ss.multi_region is not None or ss.solver == 'foamMultiRun'
        solver = 'foamMultiRun' if multi else ss.solver
        root = folder or os.path.join(folders.default_simulation_folder, snapshot.identifier)
        path = bridge.dump_temp_bfjson(snapshot, root, name=snapshot.identifier)
        command = 'write-multiregion' if multi else 'write'
        written = bridge.run_butterfly_cli(
            ['openfoam', command, path, '--case-dir', root, '--dialect', ss.dialect],
            parse_json=True)
        write_data = written['data'] or {}
        if written['returncode'] or write_data.get('ok') is False:
            emit_error(component, give_warning, component.Name, written, distro=distro, context=context)
            return None, '{}', False, None, [], []
        if not write_data:
            raise ValueError('No case writing result received. Check the CLI output before solving.')
        case_dir = write_data.get('case_dir', root)
        should_run, ui_mode = bridge.resolve_run_mode(run_mode)
        if not should_run:
            print(format_idle_report(
                component.Name, 'Set run_ to 1 (TUI) or 2 (silent) to execute "{}".'.format(solver),
                ready_summary='OpenFOAM ({}) case written to: {}'.format(ss.dialect, case_dir)))
            return case_dir, '{}', False, None, [], []

        options = ['--dialect', ss.dialect, '--distro', distro, '--stage' if stage else '--no-stage']
        lines = ['Case dir: {}'.format(case_dir)]
        if mesh and not multi:
            context = 'meshing'
            ms = snapshot.mesh_settings
            meshed = bridge.run_butterfly_cli(
                ['openfoam', 'mesh', case_dir, '--backend', ms.backend,
                 '--n-processors', str(ms.n_processors)] + options,
                parse_json=True, check=False, ui_mode=ui_mode)
            quality = meshed['data'] or {}
            if meshed['returncode'] or quality.get('ok') is False or quality.get('aborted'):
                emit_error(component, give_warning, component.Name, meshed, distro=distro, context=context)
                return case_dir, '{}', False, None, [], []
            if not quality:
                raise ValueError('No meshing result received. Check the mesh logs before solving.')
            lines.append(_mesh_summary(component, give_warning, quality))
            if quality.get('stage_stopped') or quality.get('stopped_after_stage'):
                _report_stop(component, lines, quality, 'meshing')
                return case_dir, '{}', True, None, [], []

        context = 'solver'
        result = bridge.run_butterfly_cli(
            _solver_args(case_dir, ss, multi, mesh, options),
            parse_json=True, check=False, ui_mode=ui_mode)
        data = result['data'] or {}
        residuals_json = json.dumps(data.get('final_residuals', data), indent=2)
        if result['returncode'] or not data.get('ok', True) or data.get('aborted'):
            emit_error(component, give_warning, component.Name, result, distro=distro, context=context)
            return case_dir, residuals_json, False, None, [], []
        if not data:
            raise ValueError('No solver result received. Check the solver logs before post-processing.')
        lines.append('Solver: {} ({}, dialect={})'.format(
            solver, 'steady' if ss.steady else 'transient', ss.dialect))
        regions = data.get('regions') or write_data.get('regions') or []
        if regions:
            lines.append('Regions: {}'.format(', '.join(str(r) for r in regions)))
        if not solver_completed_for_solution(result['returncode'], data):
            _report_stop(component, lines, data, 'pre-solver')
            return case_dir, residuals_json, True, None, [], []
        solution = build_solution(case_dir, snapshot, distro, stage=stage, solver=solver,
                                  dialect=ss.dialect, payload=data, regions=regions)
        _report_solution(component, lines, data, residuals_json, multi)
        return case_dir, residuals_json, True, solution, [], []
    except Exception as exc:
        emit_error(component, give_warning, component.Name, exc, distro=distro, context=context)
        return case_dir, residuals_json, False, None, [], []
