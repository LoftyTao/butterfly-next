# coding: utf-8
"""Tests for bridge.py run_ modes, CREATE_NEW_CONSOLE + --output-file handoff, and GH early/stage stop UX."""
import io
import json
import os
import subprocess
import sys
import types
from contextlib import redirect_stdout

import pytest
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from butterfly.boundarycondition import WallBC
from butterfly.model import Model
from butterfly.solver import MultiRegionSettings, OutdoorWindRecipe, RegionSpec, SolidMaterial
from butterfly.surface import BoundarySurface

import butterfly_grasshopper.bridge as bridge_mod
from butterfly_grasshopper.bridge import resolve_run_mode, run_butterfly_cli


def _exec_gh(rel_path, inputs, monkeypatch):
    pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    full_path = os.path.join(pkg_root, 'butterfly_grasshopper', rel_path)
    warnings_recorded = []

    lbr_pkg = types.ModuleType('ladybug_rhino')
    lbr_gh = types.ModuleType('ladybug_rhino.grasshopper')
    lbr_gh.all_required_inputs = lambda comp: True
    lbr_gh.turn_off_old_tag = lambda comp: None
    lbr_gh.give_warning = lambda comp, msg: warnings_recorded.append(msg)
    lbr_gh.give_remark = lambda comp, msg: None
    monkeypatch.setitem(sys.modules, 'ladybug_rhino', lbr_pkg)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.grasshopper', lbr_gh)

    class _DummyComp(object):
        pass

    class _DummyEnv(object):
        Component = _DummyComp()

    ns = {'ghenv': _DummyEnv()}
    ns.update(inputs)
    buf = io.StringIO()
    with open(full_path, 'r', encoding='utf-8') as fp:
        code = compile(fp.read(), full_path, 'exec')
    with redirect_stdout(buf):
        exec(code, ns)
    ns['_report'] = buf.getvalue()
    ns['_warnings'] = warnings_recorded
    return ns


def test_resolve_run_mode_all_inputs():
    for off_val in (None, False, 0, 0.0, '', '0', 'false', 'False', 'off', 'no'):
        assert resolve_run_mode(off_val) == (False, 'silent')

    for tui_val in (True, 1, 1.0, '1', '1.0', 'true', 'True', 'tui', 'console', 'interactive'):
        assert resolve_run_mode(tui_val) == (True, 'tui')

    for silent_val in (2, 2.0, '2', '2.0', 'silent', 'headless', 'background'):
        assert resolve_run_mode(silent_val) == (True, 'silent')


def test_bridge_headless_guard_and_new_console_output_file_handoff(monkeypatch, tmp_path):
    # 1. Under pytest (without BUTTERFLY_ALLOW_TEST_CONSOLE), ui_mode='tui' falls back safely to silent
    dry = run_butterfly_cli(['openfoam', 'run', str(tmp_path)], ui_mode='tui', dry_run=True)
    assert '--ui' in dry['command']
    assert dry['command'][dry['command'].index('--ui') + 1] == 'silent'

    # 2. Explicitly enabling test console verifies CREATE_NEW_CONSOLE + temp --output-file handoff
    if os.name == 'nt':
        monkeypatch.setenv('BUTTERFLY_ALLOW_TEST_CONSOLE', '1')
        monkeypatch.delenv('BUTTERFLY_HEADLESS', raising=False)

        captured = {}

        class _FakeProc(object):
            def __init__(self, cmd, **kwargs):
                captured['cmd'] = list(cmd)
                captured['kwargs'] = dict(kwargs)
                out_idx = cmd.index('--output-file') + 1
                self._out_path = cmd[out_idx]
                captured['temp_out_path'] = self._out_path
                with open(self._out_path, 'w', encoding='utf-8') as fp:
                    json.dump({'ok': True, 'early_stopped': True, 'early_stop_time': 15.0}, fp)

            def wait(self, timeout=None):
                return 0

        monkeypatch.setattr(subprocess, 'Popen', _FakeProc)
        res = run_butterfly_cli(['openfoam', 'run', str(tmp_path)], ui_mode='tui', parse_json=True)
        assert res['returncode'] == 0
        assert res['data'] == {'ok': True, 'early_stopped': True, 'early_stop_time': 15.0}
        assert '--ui' in captured['cmd']
        assert captured['cmd'][captured['cmd'].index('--ui') + 1] == 'tui'
        assert captured['kwargs']['creationflags'] == subprocess.CREATE_NEW_CONSOLE
        assert 'stdout' not in captured['kwargs']
        assert 'stderr' not in captured['kwargs']
        assert 'startupinfo' not in captured['kwargs']
        # Temp JSON handoff file cleaned up after read
        assert not os.path.exists(captured['temp_out_path'])


def test_gh_components_run_modes_stage_stop_and_early_stop(monkeypatch, tmp_path):
    face = Face3D([Point3D(0, 0, 0), Point3D(4, 0, 0), Point3D(4, 4, 0), Point3D(0, 4, 0)])
    model = Model(
        'tui_gh_demo',
        surfaces=[BoundarySurface('ground', face, WallBC())],
        solver_settings=OutdoorWindRecipe().to_solver_settings(),
    )

    # 1. BF_Run_OpenFOAM: run_=2 -> ui_mode='silent'; run_='1' -> ui_mode='tui'
    calls = []

    def _rec_cli(cli_args, **kw):
        calls.append((list(cli_args), kw.get('ui_mode')))
        if cli_args[:2] == ['openfoam', 'write']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path)}}
        if cli_args[:2] == ['openfoam', 'mesh']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'passed': True, 'n_cells': 128}}
        return {
            'returncode': 0,
            'stdout': '',
            'stderr': '',
            'data': {
                'ok': True,
                'early_stopped': True,
                'early_stop_time': 42.0,
                'final_residuals': {'U': 2e-4, 'p': 5e-4},
            },
        }

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _rec_cli)
    ns_silent = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_OpenFOAM.py'),
        {
            '_model': model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_run_mesh_': True,
            '_stage_': True,
            '_write': True,
            'run_': 2,
        },
        monkeypatch,
    )
    assert ns_silent['ok'] is True
    assert calls[0][1] is None  # write step stays silent
    assert calls[1][1] == 'silent'  # mesh step honors run_=2
    assert calls[2][1] == 'silent'  # solver step honors run_=2
    assert 'Early stopped cleanly' in ns_silent['_report']
    assert '42.0' in ns_silent['_report']

    # 2. BF_Run_OpenFOAM: stage_stopped during meshing skips openfoam run!
    calls.clear()

    def _stage_stop_mesh_cli(cli_args, **kw):
        calls.append((list(cli_args), kw.get('ui_mode')))
        if cli_args[:2] == ['openfoam', 'write']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path)}}
        if cli_args[:2] == ['openfoam', 'mesh']:
            return {
                'returncode': 0,
                'stdout': '',
                'stderr': '',
                'data': {
                    'passed': True,
                    'n_cells': 512,
                    'stage_stopped': True,
                    'stopped_after_stage': 'meshing',
                },
            }
        raise AssertionError('openfoam run must NOT be called after mesh stage_stopped!')

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _stage_stop_mesh_cli)
    ns_stage = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_OpenFOAM.py'),
        {
            '_model': model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_run_mesh_': True,
            '_stage_': True,
            '_write': True,
            'run_': '1',
        },
        monkeypatch,
    )
    assert ns_stage['ok'] is True
    assert [c[0][:2] for c in calls] == [['openfoam', 'write'], ['openfoam', 'mesh']]
    assert calls[1][1] == 'tui'
    assert 'Stop After Stage' in ns_stage['_report']

    # 3. BF_Run_Mesh with run_='2' and stage_stopped
    calls.clear()
    ns_mesh = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_Mesh.py'),
        {
            '_model': model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_stage_': True,
            '_write': True,
            'run_': '2',
        },
        monkeypatch,
    )
    assert ns_mesh['passed'] is True
    assert calls[1][1] == 'silent'
    assert 'Stop After Stage' in ns_mesh['_report']

    # 4. BF_Run_UMCF early_stopped & run_=1
    calls.clear()

    def _umcf_early_cli(cli_args, **kw):
        calls.append((list(cli_args), kw.get('ui_mode')))
        if cli_args[:2] == ['umcf', 'write']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path)}}
        return {
            'returncode': 0,
            'stdout': '',
            'stderr': '',
            'data': {
                'ok': True,
                'early_stopped': True,
                'early_stop_time': 18.0,
                'final_residuals': {'U': 3e-4, 'w': 1e-4},
            },
        }

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _umcf_early_cli)
    ns_umcf = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_UMCF.py'),
        {
            '_model': model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_run_mesh_': True,
            '_run_calc_lai_': False,
            '_stage_': True,
            '_write': True,
            'run_': 1,
        },
        monkeypatch,
    )
    assert ns_umcf['ok'] is True
    assert calls[1][1] == 'tui'
    assert 'Early stopped cleanly' in ns_umcf['_report']

    # 5. BF_Run_Carbonfly stage_stopped & run_=2
    calls.clear()

    def _cf_stage_cli(cli_args, **kw):
        calls.append((list(cli_args), kw.get('ui_mode')))
        if cli_args[:2] == ['carbonfly', 'write']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path)}}
        return {
            'returncode': 0,
            'stdout': '',
            'stderr': '',
            'data': {
                'ok': True,
                'stage_stopped': True,
                'stopped_after_stage': 'meshing',
                'final_residuals': {},
            },
        }

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _cf_stage_cli)
    ns_cf = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_Carbonfly.py'),
        {
            '_model': model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_run_mesh_': True,
            '_stage_': True,
            '_write': True,
            'run_': 2,
        },
        monkeypatch,
    )
    assert ns_cf['ok'] is True
    assert calls[1][1] == 'silent'
    assert 'Stop After Stage' in ns_cf['_report']
