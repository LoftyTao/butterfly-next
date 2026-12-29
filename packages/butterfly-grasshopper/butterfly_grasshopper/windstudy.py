# coding: utf-8
"""Single-wire wind study and asynchronous Grasshopper CLI handoff."""
from __future__ import absolute_import

import json
import os

from butterfly.config import folders
from butterfly.model import Model
from butterfly.typing import is_text

from . import bridge
from .jobs import dispatch, _owner, _jobs, begin_evaluation
from .solution import ButterflySolution, apply_independent_samplers


class WindStudySolution(ButterflySolution):
    """Reference a completed study. No per-sector geometry on the GH wire."""
    __slots__ = ('study_id', 'directions', 'case_dirs')

    def __init__(self, model, data, distro, stage):
        super(WindStudySolution, self).__init__(
            data['case_dir'], model, distro=distro, stage=stage,
            solver=model.solver_settings.solver, dialect=model.solver_settings.dialect)
        self.study_id = data['study_id']
        self.directions = tuple(data['directions'])
        self.case_dirs = tuple(os.path.normpath(os.path.join(self.case_dir, e['case']))
                               for e in data['cases'])

    def duplicate(self):
        """Return a copy referencing the same wind study directory."""
        data = {
            'case_dir': self.case_dir, 'study_id': self.study_id, 'directions': self.directions,
            'cases': [{'case': os.path.relpath(p, self.case_dir)} for p in self.case_dirs],
        }
        return WindStudySolution(self.model, data, self.distro, self.stage)

    def __repr__(self):
        return 'WindStudySolution({}, {} directions)'.format(self.model.identifier, len(self.directions))


def wind_settings(model):
    """Handle installed CPython extension and IronPython raw extension equally."""
    props = getattr(model, 'properties', None)
    if props is None:
        return None
    raw = getattr(props, '_raw_extensions', {}).get('umcf') or {}
    typed = getattr(getattr(props, '_umcf', None), 'wind_rose', None)
    return typed.to_dict() if typed is not None else raw.get('wind_rose')


def study_folder(source):
    """Return the wind study root folder from a solution or path, else None."""
    if getattr(source, 'study_id', None):
        return source.case_dir
    if is_text(source):
        source = source.strip()
        if os.path.basename(source) == 'wind_study.json':
            return os.path.dirname(os.path.abspath(source))
        if os.path.isfile(os.path.join(source, 'wind_study.json')):
            return source
    return None


def _progress(path, sampling):
    """Read one atomic status record. The worker never accesses the GH canvas."""
    data = bridge.read_json_utf8(path)
    cases = data.get('cases', [])
    total = len(data['settings']['directions_deg'])
    if sampling:
        return 'Sample {}/{}'.format(len(cases), total)
    done = sum(1 for record in cases if record['status'] in ('complete', 'prepared'))
    active = next((r for r in cases if r['status'] in ('meshing', 'solving')), None)
    if active:
        step = 'Mesh' if active['status'] == 'meshing' else 'Solve'
        return '{} {}/{} | {:g} deg'.format(step, done + 1, total, active['direction'])
    return 'Wind {}/{}'.format(done, total)


def _dispatch(component, args, payload, ui):
    sampling = args[1] == 'sample-wind'
    folder = args[2] if sampling else args[args.index('--output-dir') + 1]
    name = 'wind_results.json' if sampling else (
        'wind_prepared.json' if '--write-only' in args else 'wind_study.json')
    label = 'Sampling' if sampling else 'Preparing wind study'
    return dispatch(component, args, payload, ui, label, os.path.join(folder, name),
                    lambda p: _progress(p, sampling))


def solve_study(component, model, folder, distro, stage, run_mode, mesh, force=False, calc_lai=False):
    """Issue a single process request for all sectors."""
    run, ui = bridge.resolve_run_mode(run_mode)
    root = folder or os.path.join(folders.default_simulation_folder, model.identifier, 'wind_rose')
    args = ['umcf', 'wind-study', None, '--output-dir', root, '--distro', distro,
            '--stage' if stage else '--no-stage']
    if not run:
        args.append('--write-only')
    if run and mesh is not None and not mesh:
        args.append('--reuse-mesh-only')
    if run and force:
        args.append('--force')
    if calc_lai:
        args.append('--calc-lai')
    data = _dispatch(component, args, model.to_dict(), ui)
    if data is None:
        return None
    if data.get('status') == 'complete':
        data['solution'] = WindStudySolution(model, data, distro, stage)
    return data


def run_study_component(component, model, folder, write, run_mode, distro, stage, mesh,
                        force=False, calc_lai=False):
    """The two existing outdoor solver components expose identical study outputs."""
    from .diagnostics import format_idle_report, format_success_report
    root = folder or os.path.join(folders.default_simulation_folder, model.identifier, 'wind_rose')
    info = wind_settings(model)
    empty = (None, '{}', False, None, [], [])
    if not write:
        print(format_idle_report(
            component.Name, 'Enable _write and run_ to solve or resume the wind study.',
            ready_summary='{} directions | {} m/s | {}'.format(
                len(info['directions_deg']), info['reference_velocity'], root)))
        return empty
    batch = solve_study(component, model, root, str(distro or folders.wsl_distro),
                        stage is None or bool(stage), run_mode, mesh, force, calc_lai)
    if batch is None:
        name = 'wind_study.json' if bridge.resolve_run_mode(run_mode)[0] else 'wind_prepared.json'
        print('Wind study running. Progress: {}'.format(os.path.join(root, name)))
        return empty
    case_dir = batch['case_dir']
    solution = batch.get('solution')
    directions = batch['directions']
    case_dirs = [os.path.normpath(os.path.join(case_dir, e['case'])) for e in batch['cases']]
    residuals = json.dumps({
        str(e['direction']): e.get('final_residuals', {}) for e in batch['cases']})
    print(format_success_report(component.Name, [
        'Wind study: {} | {} directions | {} cached'.format(
            batch['status'], len(directions), sum(1 for e in batch['cases'] if e['reused'])),
        'Index: {}'.format(batch['manifest']),
    ], next_step=('Connect solution to BF Run PostProcess for all directions.' if solution
                  else 'Enable run_ to solve the prepared wind directions.')))
    return case_dir, residuals, solution is not None, solution, directions, case_dirs


def sample_study(component, source, samplers, time, override, distro, stage, region):
    """One request for all sector samples. Read camera/field changes locally."""
    if override is not None or region:
        raise ValueError('A wind study supplies its models and single region. Leave model_ and region_ empty.')
    root = study_folder(source)
    plan = bridge.read_json_utf8(os.path.join(root, 'wind_study.json'))
    if (distro and str(distro) != plan['distro']) or (stage is not None and bool(stage) != plan['stage']):
        raise ValueError('The wind study already stores its distro and staging settings.')
    args = ['umcf', 'sample-wind', root, '--study-id', getattr(source, 'study_id', plan['study_id'])]
    if time is not None and str(time).strip():
        args.extend(['--time', str(time).strip()])
    model, custom, error = apply_independent_samplers(Model('samples'), samplers)
    if error:
        raise ValueError(error['headline'])
    if custom:
        args.extend(['--samplers', None])
    return _dispatch(component, args, model.post_process.to_dict() if custom else None, None)
