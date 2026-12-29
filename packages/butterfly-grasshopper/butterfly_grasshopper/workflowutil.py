# coding: utf-8
"""Common model, case directory, field series and force history handoffs."""
from __future__ import absolute_import, print_function

from collections import OrderedDict
import glob
import json
import os

from butterfly.config import folders
from butterfly.forces import read_coefficients
from butterfly.typing import float_in_range, is_text, valid_identifier

from . import bridge
from .jobs import _owner, begin_evaluation, dispatch
from .openfoamrun import _recipe_switch

_finished = OrderedDict()


def case_steps(lines, regions, enabled):
    """Expand a visible list of native preparation operations in the supplied order."""
    if enabled is not None and not _recipe_switch(enabled, '_enabled_'):
        return []
    commands = [line.strip() for item in lines or () for line in item.splitlines() if line.strip()]
    if not commands:
        raise ValueError('Connect one preparation operation per line.')
    used = any('{region}' in line for line in commands)
    if bool(regions) != used:
        raise ValueError('Use {region} and regions_ together for repeating steps.')
    return [line.replace('{region}', valid_identifier(name)) if name else line
            for name in (regions or [None]) for line in commands]


def case_value(path, key, value):
    """Format a validated dictionary numeric override directive for BF Case Recipe."""
    if not is_text(path) or not is_text(key) or any(c.isspace() for c in path + key):
        raise ValueError('Use a relative file path and a dictionary key without spaces.')
    return 'set {} {} {:.15g}'.format(path, key, float_in_range(value, input_name='_value'))


def run_workflow(component, command, request, parent, run_mode, write=None, label=None):
    """Avoid another launch when the document recomputes with identical inputs."""
    begin_evaluation(component)
    should_run, ui = bridge.resolve_run_mode(_recipe_switch(run_mode, 'run_'))
    enabled = should_run if write is None else _recipe_switch(write, '_write_')
    doc = component.OnPingDocument() if hasattr(component, 'OnPingDocument') else None
    owner = _owner(component, doc) if doc is not None else None
    if not enabled or not request:
        _finished.pop(owner, None)
        component.Message = 'Ready'
        return None
    folder = parent or os.path.join(folders.default_simulation_folder, request.get('identifier', command))
    args = ['openfoam', command, None, '--output-dir', folder, '--distro', folders.wsl_distro]
    if not should_run:
        args.extend(['--action', 'write'])
    key = (tuple(args), json.dumps(request, sort_keys=True, separators=(',', ':')), ui)
    previous = _finished.get(owner)
    if previous and previous[0] == key and os.path.isfile(previous[1]['manifest']):
        data = previous[1]
    else:
        _finished.pop(owner, None)
        label = (label or 'Solving') if should_run else 'Writing'
        data = dispatch(component, args, request, ui, label, fresh=True)
        if data is None:
            print('Working in a new run folder under {}'.format(folder))
            return None
        if owner is not None:
            _finished[owner] = (key, data)
            if len(_finished) > 32:
                _finished.popitem(last=False)
    component.Message = data['stage'].capitalize()
    print('{} | {}'.format(component.Message, data['case_dir']))
    return data


def case_folder(source):
    """Return the OpenFOAM case directory path from a solution or string."""
    return getattr(source, 'case_dir', source)


def force_values(source, start, end):
    """Accept an explicit file or a single unambiguous force history in a case."""
    path = case_folder(source)
    if not (is_text(path) and '\n' in path) and os.path.isdir(path):
        parent = os.path.join(path, 'postProcessing')
        matches = glob.glob(os.path.join(parent, '*', '*', 'forceCoeffs.dat'))
        matches += glob.glob(os.path.join(parent, '*', '*', 'coefficient.dat'))
        if len(matches) != 1:
            raise ValueError('Found {} force histories. Connect one file explicitly.'.format(
                len(matches)))
        path = matches[0]
    t0 = float_in_range(start, input_name='start_') if start is not None else None
    t1 = float_in_range(end, input_name='end_') if end is not None else None
    return read_coefficients(path, t0, t1)


def probe_series(component, source, cloud, region, times, runtime, run):
    """Dispatch decoupled foamPostProcess probe sampling across one or more times."""
    request, parent = None, None
    if source and cloud is not None:
        path = case_folder(source)
        region = valid_identifier(region) if region else None
        selected = 'all'
        if times:
            if len(times) == 1 and str(times[0]).lower() in ('all', 'latest'):
                selected = str(times[0]).lower()
            else:
                selected = [float_in_range(t, input_name='times_') for t in times]
        request = dict(case_dir=path, probe_cloud=cloud.to_dict(), times=selected,
                       region=region, runtime=str(runtime) if runtime else None)
        parent = os.path.join(folders.default_simulation_folder if path.startswith('/') else path,
                              'bf_samples')
    data = run_workflow(component, 'probe-series', request, parent, run, label='Sampling')
    if not data:
        return [], []
    records = data['frames']
    paths = [os.path.join(data['case_dir'], r['file']) for r in records]
    return paths, [r['time'] for r in records]
