# coding: utf-8
"""Targeted GH regression tests for ButterflySolution handoff and BF Run PostProcess."""
import io
import json
import os
import sys
import types
from contextlib import redirect_stdout

import pytest
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from butterfly.boundarycondition import WallBC
from butterfly.model import Model
from butterfly.probe import (
    CuttingPlane,
    IsoSurface,
    PostProcessSettings,
    ProbeCloud,
)
from butterfly.result import ProbeResult
from butterfly.solver import (
    MultiRegionSettings,
    OutdoorWindRecipe,
    RegionSpec,
    SolidMaterial,
)
from butterfly.surface import BoundarySurface

import butterfly_grasshopper.bridge as bridge_mod
from butterfly_grasshopper.manifest import parse_component_file
from butterfly_grasshopper.solution import (
    ButterflySolution,
    count_probe_valid_points,
    is_solution,
    solver_completed_for_solution,
)


def _component_path(rel_path):
    pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(pkg_root, 'butterfly_grasshopper', rel_path)


def _exec_gh(rel_path, inputs, monkeypatch, required_ok=None):
    """Execute a GH component script under mocked ghenv and ladybug_rhino.

    When ``required_ok`` is None, emulates real ``ladybug_rhino.grasshopper.all_required_inputs``
    against the component's docstring ``Args:`` (checking every ``_name`` without trailing ``_``).
    """
    full_path = _component_path(rel_path)
    meta = parse_component_file(full_path)
    warnings_recorded = []

    def _real_like_all_required(comp):
        if required_ok is not None:
            return required_ok
        missing = False
        for inp in meta['Inputs']:
            if inp['required']:
                name = inp['name']
                if name not in inputs or inputs[name] is None:
                    msg = 'Input parameter {} failed to collect data!'.format(name)
                    print(msg)
                    warnings_recorded.append(msg)
                    missing = True
        return not missing

    lbr_pkg = types.ModuleType('ladybug_rhino')
    lbr_gh = types.ModuleType('ladybug_rhino.grasshopper')
    lbr_gh.all_required_inputs = _real_like_all_required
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
    # Populate optional docstring inputs as None (matching GhPython unconnected ports)
    for inp in meta['Inputs']:
        ns.setdefault(inp['name'], None)
    ns.update(inputs)

    buf = io.StringIO()
    with open(full_path, 'r', encoding='utf-8') as fp:
        code = compile(fp.read(), full_path, 'exec')
    with redirect_stdout(buf):
        exec(code, ns)
    ns['_report'] = buf.getvalue()
    ns['_warnings'] = warnings_recorded
    return ns


def _make_model(identifier='sol_demo', dialect='foundation_v13', with_probe=True, multi_region=False):
    face = Face3D([Point3D(0, 0, 0), Point3D(4, 0, 0), Point3D(4, 4, 0), Point3D(0, 4, 0)])
    ss = OutdoorWindRecipe(dialect=dialect).to_solver_settings()
    if multi_region:
        ss.solver = 'foamMultiRun'
        ss.multi_region = MultiRegionSettings(
            regions=[
                RegionSpec('air', 'fluid', initial_temperature_k=295.15, cell_zone_box=((0, 0, 0), (4, 4, 3))),
                RegionSpec(
                    'ground_solid',
                    'solid',
                    solid_material=SolidMaterial.concrete(),
                    initial_temperature_k=290.15,
                    cell_zone_box=((0, 0, -1), (4, 4, 0)),
                ),
            ]
        )
    pp = (
        PostProcessSettings(
            probe_clouds=[ProbeCloud('model_grid', [Point3D(1.0, 1.0, 1.5)], fields=['U', 'p'])]
        )
        if with_probe
        else PostProcessSettings()
    )
    return Model(
        identifier,
        surfaces=[BoundarySurface('ground', face, WallBC())],
        solver_settings=ss,
        post_process=pp,
    )


# ---------------------------------------------------------------------------
# 1. Static contract & IronPython 2.7 dual compatibility
# ---------------------------------------------------------------------------


def test_solution_module_and_component_port_contracts():
    from test_components_ast_and_conventions import assert_ironpython27_dual_compatible

    sol_path = _component_path('solution.py')
    with open(sol_path, 'r', encoding='utf-8') as fp:
        sol_src = fp.read()
    assert_ironpython27_dual_compatible(
        sol_path,
        sol_src,
        forbid_bare_isinstance_str=True,
        forbid_bare_open=True,
    )
    assert 'from __future__ import absolute_import' in sol_src

    # Preserve all existing output positions. Outdoor solvers add wind-study lists.
    for rel in (
        os.path.join('bf_foam', 'src', 'BF_Run_OpenFOAM.py'),
        os.path.join('bf_foam', 'src', 'BF_Run_Carbonfly.py'),
        os.path.join('bf_foam', 'src', 'BF_Run_UMCF.py'),
    ):
        meta = parse_component_file(_component_path(rel))
        out_names = [o['name'] for o in meta['Outputs']]
        extra = [] if 'Carbonfly' in rel else ['directions', 'case_dirs']
        assert out_names == ['report', 'case_dir', 'residuals_json', 'ok', 'solution'] + extra

    # BF Run PostProcess: `_case_dir` required at 0, `model_` optional at exact index 1, `_run` required
    pp_meta = parse_component_file(_component_path(os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py')))
    inp_names = [i['name'] for i in pp_meta['Inputs']]
    assert inp_names[0] == '_case_dir'
    assert inp_names[1] == 'model_'
    assert inp_names[2] == 'samplers_'
    assert pp_meta['Inputs'][0]['required'] is True
    assert pp_meta['Inputs'][1]['required'] is False
    required_names = [i['name'] for i in pp_meta['Inputs'] if i['required']]
    assert required_names == ['_case_dir', '_run']


def test_solver_completed_gate_and_no_fake_convergence():
    assert solver_completed_for_solution(0, {'ok': True}) is True
    assert solver_completed_for_solution(0, {'ok': True, 'early_stopped': True}) is True
    assert solver_completed_for_solution(1, {'ok': True}) is False
    assert solver_completed_for_solution(0, {'ok': False}) is False
    assert solver_completed_for_solution(0, {'ok': True, 'stage_stopped': True}) is False
    assert solver_completed_for_solution(0, {'ok': True, 'stopped_after_stage': 'meshing'}) is False
    assert solver_completed_for_solution(0, {'ok': True, 'aborted': True}) is False
    assert solver_completed_for_solution(0, {'ok': True, 'solver_executed': False}) is False

    m = _make_model()
    sol = ButterflySolution('C:/sim/demo', m, distro='Ubuntu-24.04', stage=True, solver='incompressibleFluid')
    assert is_solution(sol) is True
    assert not hasattr(sol, 'converged')
    assert 'converged' not in sol.ToString().lower()
    assert 'converged' not in repr(sol).lower()


# ---------------------------------------------------------------------------
# 2. All 3 solvers: emit solution ONLY when solver ran and exited cleanly
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    'rel_path,cli_prefix,extra_inputs',
    [
        (os.path.join('bf_foam', 'src', 'BF_Run_OpenFOAM.py'), 'openfoam', {'_run_mesh_': True}),
        (os.path.join('bf_foam', 'src', 'BF_Run_Carbonfly.py'), 'carbonfly', {'_run_mesh_': True}),
        (
            os.path.join('bf_foam', 'src', 'BF_Run_UMCF.py'),
            'umcf',
            {'_run_mesh_': True, '_run_calc_lai_': False},
        ),
    ],
)
def test_three_solvers_solution_emission_lifecycle(monkeypatch, tmp_path, rel_path, cli_prefix, extra_inputs):
    model = _make_model('life_' + cli_prefix)
    base = {
        '_model': model,
        '_folder_': str(tmp_path),
        '_distro_': 'Ubuntu-22.04',
        '_stage_': False,
        '_write': True,
        'run_': 2,
    }
    base.update(extra_inputs)

    # A. Waiting (missing required inputs) -> no solution
    ns_wait = _exec_gh(rel_path, {'_model': None, '_write': None}, monkeypatch)
    assert ns_wait['solution'] is None

    # B. Idle (_write=False) -> no solution
    ns_idle = _exec_gh(rel_path, dict(base, _write=False), monkeypatch)
    assert ns_idle['solution'] is None
    assert ns_idle['ok'] is False

    # C. Write-only (_write=True, run_=False) -> no solution
    def _write_only_cli(cli_args, **kw):
        assert cli_args[:2] == [cli_prefix, 'write']
        return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path)}}

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _write_only_cli)
    ns_write = _exec_gh(rel_path, dict(base, run_=False), monkeypatch)
    assert ns_write['case_dir'] == str(tmp_path)
    assert ns_write['ok'] is False
    assert ns_write['solution'] is None

    # D. Stage-stopped at meshing -> ok=True, MUST NOT emit solution!
    def _stage_stop_cli(cli_args, **kw):
        if cli_args[:2] == [cli_prefix, 'write']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path)}}
        if cli_args[:2] == ['openfoam', 'mesh']:
            return {
                'returncode': 0,
                'stdout': '',
                'stderr': '',
                'data': {'passed': True, 'n_cells': 64, 'stage_stopped': True, 'stopped_after_stage': 'meshing'},
            }
        return {
            'returncode': 0,
            'stdout': '',
            'stderr': '',
            'data': {'ok': True, 'stage_stopped': True, 'stopped_after_stage': 'meshing', 'final_residuals': {}},
        }

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _stage_stop_cli)
    ns_stage = _exec_gh(rel_path, base, monkeypatch)
    assert ns_stage['ok'] is True
    assert ns_stage['solution'] is None

    # E. Pre-solver stage stop inside solver CLI (e.g. decomposePar) -> ok=True, MUST NOT emit solution!
    def _presolver_stage_cli(cli_args, **kw):
        if cli_args[:2] == [cli_prefix, 'write']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path)}}
        if cli_args[:2] == ['openfoam', 'mesh']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'passed': True, 'n_cells': 64}}
        return {
            'returncode': 0,
            'stdout': '',
            'stderr': '',
            'data': {'ok': True, 'stage_stopped': True, 'stopped_after_stage': 'decomposePar', 'final_residuals': {}},
        }

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _presolver_stage_cli)
    ns_pre = _exec_gh(rel_path, base, monkeypatch)
    assert ns_pre['ok'] is True
    assert ns_pre['solution'] is None

    # F. Solver failure (rc=1 / ok=False) -> no solution
    def _fail_cli(cli_args, **kw):
        if cli_args[:2] == [cli_prefix, 'write']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path)}}
        if cli_args[:2] == ['openfoam', 'mesh']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'passed': True, 'n_cells': 64}}
        return {'returncode': 1, 'stdout': '', 'stderr': 'SIGFPE', 'data': {'ok': False}}

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _fail_cli)
    ns_fail = _exec_gh(rel_path, base, monkeypatch)
    assert ns_fail['ok'] is False
    assert ns_fail['solution'] is None

    # G. Clean solver completion -> emits ButterflySolution with frozen snapshot, distro, stage!
    def _ok_cli(cli_args, **kw):
        if cli_args[:2] == [cli_prefix, 'write']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path)}}
        if cli_args[:2] == ['openfoam', 'mesh']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'passed': True, 'n_cells': 64}}
        return {
            'returncode': 0,
            'stdout': '',
            'stderr': '',
            'data': {
                'ok': True,
                'early_stopped': True,
                'early_stop_time': 25.0,
                'final_residuals': {'U': 1e-4},
            },
        }

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _ok_cli)
    ns_ok = _exec_gh(rel_path, base, monkeypatch)
    assert ns_ok['ok'] is True
    sol = ns_ok['solution']
    assert isinstance(sol, ButterflySolution)
    assert sol.case_dir == str(tmp_path)
    assert sol.distro == 'Ubuntu-22.04'
    assert sol.stage is False
    assert sol.early_stopped is True
    assert sol.early_stop_time == 25.0
    assert sol.model is not model
    assert sol.model.identifier == model.identifier

    # Verify model snapshot isolation: mutating upstream model does NOT alter sol.model
    model.post_process = PostProcessSettings()
    assert len(sol.model.post_process.probe_clouds) == 1
    assert sol.model.post_process.probe_clouds[0].identifier == 'model_grid'


def test_openfoam_multiregion_solution_and_stage_stop(monkeypatch, tmp_path):
    mr_model = _make_model('mr_sol', multi_region=True)

    # 1. Stage-stopped during multi-region meshing -> no solution
    def _mr_stage_cli(cli_args, **kw):
        if cli_args[:2] == ['openfoam', 'write-multiregion']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path), 'regions': ['air', 'ground_solid']}}
        return {
            'returncode': 0,
            'stdout': '',
            'stderr': '',
            'data': {'ok': True, 'regions': ['air', 'ground_solid'], 'stage_stopped': True, 'stopped_after_stage': 'meshing'},
        }

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _mr_stage_cli)
    ns_mr_stop = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_OpenFOAM.py'),
        {'_model': mr_model, '_folder_': str(tmp_path), '_distro_': 'Ubuntu-24.04', '_run_mesh_': True, '_stage_': True, '_write': True, 'run_': 2},
        monkeypatch,
    )
    assert ns_mr_stop['ok'] is True
    assert ns_mr_stop['solution'] is None

    # 2. Completed multi-region solve -> solution carries regions
    def _mr_ok_cli(cli_args, **kw):
        if cli_args[:2] == ['openfoam', 'write-multiregion']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path), 'regions': ['air', 'ground_solid']}}
        return {
            'returncode': 0,
            'stdout': '',
            'stderr': '',
            'data': {'ok': True, 'regions': ['air', 'ground_solid'], 'final_residuals': {'h': 1e-5}},
        }

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _mr_ok_cli)
    ns_mr_ok = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_OpenFOAM.py'),
        {'_model': mr_model, '_folder_': str(tmp_path), '_distro_': 'Ubuntu-24.04', '_run_mesh_': True, '_stage_': False, '_write': True, 'run_': 2},
        monkeypatch,
    )
    sol = ns_mr_ok['solution']
    assert isinstance(sol, ButterflySolution)
    assert sol.solver == 'foamMultiRun'
    assert sol.regions == ('air', 'ground_solid')
    assert sol.stage is False


# ---------------------------------------------------------------------------
# 3. Single-wire solution -> BF Run PostProcess + legacy compat + samplers_
# ---------------------------------------------------------------------------


def _make_fake_postprocess_cli(recorded, probe_payload):
    def _fake_cli(cli_args, **kw):
        recorded.append(list(cli_args))
        out_path = cli_args[cli_args.index('--output-file') + 1]
        with open(out_path, 'w', encoding='utf-8') as fp:
            json.dump(probe_payload, fp)
        return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': probe_payload}

    return _fake_cli


def test_postprocess_single_wire_solution_handoff_and_independent_samplers(monkeypatch, tmp_path):
    # Produce a real solution from BF Run OpenFOAM with custom dialect, distro, stage=False
    model = _make_model('single_wire_demo', dialect='esi_v2412', with_probe=True)

    def _run_of_cli(cli_args, **kw):
        if cli_args[:2] == ['openfoam', 'write']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path)}}
        if cli_args[:2] == ['openfoam', 'mesh']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'passed': True, 'n_cells': 100}}
        return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'ok': True, 'final_residuals': {'U': 5e-5}}}

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _run_of_cli)
    ns_run = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_OpenFOAM.py'),
        {
            '_model': model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-22.04',
            '_run_mesh_': False,
            '_stage_': False,
            '_write': True,
            'run_': 2,
        },
        monkeypatch,
    )
    sol = ns_run['solution']
    assert isinstance(sol, ButterflySolution)

    # Mutate original model after solving -> PostProcess MUST still use sol's frozen snapshot!
    model.post_process = PostProcessSettings()

    # 1. Idle state with single-wire solution (model_, _distro_, _stage_ all unconnected)
    ns_idle = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': sol, '_run': False},
        monkeypatch,
    )
    assert ns_idle['_warnings'] == []
    assert '[READY / IDLE]' in ns_idle['_report']
    assert 'Ubuntu-22.04' in ns_idle['_report']
    assert 'stage=False' in ns_idle['_report']

    # 2. Single-wire execution: inherits case_dir, model snapshot, distro, stage, dialect!
    recorded = []
    pr_out = ProbeResult(
        identifier='model_grid',
        points=[Point3D(1.0, 1.0, 1.5)],
        fields={'U': [[1.5, 0.0, 0.0]], 'p': [0.2]},
    )
    monkeypatch.setattr(
        bridge_mod,
        'run_butterfly_cli',
        _make_fake_postprocess_cli(
            recorded,
            {'probe_results': {'model_grid': pr_out.to_dict()}, 'surface_results': [], 'streamlines': []},
        ),
    )
    ns_pp = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': sol, '_run': True},
        monkeypatch,
    )
    assert ns_pp['_warnings'] == []
    assert len(ns_pp['probe_results']) == 1
    cmd = recorded[-1]
    assert cmd[:3] == ['openfoam', 'postprocess', str(tmp_path)]
    assert cmd[cmd.index('--distro') + 1] == 'Ubuntu-22.04'
    assert '--no-stage' in cmd
    assert cmd[cmd.index('--dialect') + 1] == 'esi_v2412'

    # Verify temp bfjson dumped for postprocess came from frozen snapshot (still had model_grid)
    model_file = cmd[cmd.index('--model-file') + 1]
    dumped = Model.from_bfjson(model_file)
    assert [c.identifier for c in dumped.post_process.probe_clouds] == ['model_grid']

    # 3. Switch to independent samplers_ without mutating sol.model or re-running solver
    recorded.clear()
    new_cloud = ProbeCloud('custom_grid', [Point3D(2.0, 2.0, 1.2)], fields=['U'])
    new_plane = CuttingPlane('z_mid', Point3D(2.0, 2.0, 1.2), Vector3D(0.0, 0.0, 1.0), fields=['U'])
    pr_custom = ProbeResult(
        identifier='custom_grid',
        points=[Point3D(2.0, 2.0, 1.2)],
        fields={'U': [[2.0, 0.0, 0.0]]},
    )
    monkeypatch.setattr(
        bridge_mod,
        'run_butterfly_cli',
        _make_fake_postprocess_cli(
            recorded,
            {
                'probe_results': {'custom_grid': pr_custom.to_dict()},
                'surface_results': ['z_mid'],
                'streamlines': [],
            },
        ),
    )
    ns_indep = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': sol, 'samplers_': [new_cloud, new_plane], '_run': True},
        monkeypatch,
    )
    assert ns_indep['_warnings'] == []
    assert len(ns_indep['probe_results']) == 1
    assert ns_indep['probe_results'][0].identifier == 'custom_grid'

    dumped2 = Model.from_bfjson(recorded[-1][recorded[-1].index('--model-file') + 1])
    # Independent samplers_ REPLACED model_grid cleanly with custom_grid + z_mid!
    assert [c.identifier for c in dumped2.post_process.probe_clouds] == ['custom_grid']
    assert [p.identifier for p in dumped2.post_process.cutting_planes] == ['z_mid']
    # Original solution model snapshot must remain completely untouched
    assert [c.identifier for c in sol.model.post_process.probe_clouds] == ['model_grid']
    assert list(sol.model.post_process.cutting_planes) == []


def test_postprocess_legacy_case_dir_string_with_model_and_legacy_underscore_model(monkeypatch, tmp_path):
    model = _make_model('legacy_demo', with_probe=True)
    pr = ProbeResult('model_grid', [Point3D(1.0, 1.0, 1.5)], {'U': [[1.0, 0.0, 0.0]]})
    payload = {'probe_results': {'model_grid': pr.to_dict()}, 'surface_results': [], 'streamlines': []}

    # A. New `model_` port with string `_case_dir`
    recorded = []
    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _make_fake_postprocess_cli(recorded, payload))
    ns_new = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': str(tmp_path), 'model_': model, '_distro_': 'Ubuntu-24.04', '_stage_': True, '_run': True},
        monkeypatch,
    )
    assert ns_new['_warnings'] == []
    assert len(ns_new['probe_results']) == 1
    assert '--stage' in recorded[-1]

    # B. Legacy `_model` global name (for old tests/scripts) with string `_case_dir`
    recorded.clear()
    ns_old = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': str(tmp_path), '_model': model, '_distro_': 'Ubuntu-24.04', '_stage_': False, '_run': True},
        monkeypatch,
    )
    assert ns_old['_warnings'] == []
    assert len(ns_old['probe_results']) == 1
    assert '--no-stage' in recorded[-1]

    # C. String `_case_dir` without any model -> waiting when _run=False, error when _run=True
    recorded.clear()
    ns_wait = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': str(tmp_path), '_run': False},
        monkeypatch,
    )
    assert '[WAITING]' in ns_wait['_report']
    assert recorded == []

    ns_err = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': str(tmp_path), '_run': True},
        monkeypatch,
    )
    assert len(ns_err['_warnings']) == 1
    assert '[ERROR]' in ns_err['_report']
    assert recorded == []


# ---------------------------------------------------------------------------
# 4. Explicit conflict detection (CLI must NEVER be invoked on conflict)
# ---------------------------------------------------------------------------


def test_postprocess_explicit_conflict_detection(monkeypatch, tmp_path):
    model = _make_model('conflict_demo', with_probe=True, multi_region=True)
    sol = ButterflySolution(
        case_dir=str(tmp_path),
        model=model,
        distro='Ubuntu-24.04',
        stage=False,
        solver='foamMultiRun',
        dialect='foundation_v13',
        regions=('air', 'ground_solid'),
    )

    def _forbid_cli(*args, **kwargs):
        raise AssertionError('CLI must NOT be called when inputs conflict!')

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _forbid_cli)

    # 1. solution + model_ connected simultaneously -> conflict (both _run=False and _run=True)
    for run_flag in (False, True):
        ns = _exec_gh(
            os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
            {'_case_dir': sol, 'model_': model, '_run': run_flag},
            monkeypatch,
        )
        assert len(ns['_warnings']) == 1
        assert 'Conflicting model inputs' in ns['_report']
        assert ns['probe_results'] == []

    # 2. solution + conflicting _distro_ -> conflict
    ns_d = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': sol, '_distro_': 'Ubuntu-22.04', '_run': True},
        monkeypatch,
    )
    assert len(ns_d['_warnings']) == 1
    assert 'Conflicting _distro_' in ns_d['_report']

    # 3. solution + conflicting _stage_ -> conflict
    ns_s = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': sol, '_stage_': True, '_run': True},
        monkeypatch,
    )
    assert len(ns_s['_warnings']) == 1
    assert 'Conflicting _stage_' in ns_s['_report']

    # 4. solution + unknown region_ -> conflict listing valid regions
    ns_r = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': sol, 'region_': 'missing_region', '_run': True},
        monkeypatch,
    )
    assert len(ns_r['_warnings']) == 1
    assert 'Unknown region_' in ns_r['_report']
    assert 'air' in ns_r['_report'] and 'ground_solid' in ns_r['_report']

    # 5. Duplicate ProbeCloud identifiers in samplers_ -> conflict
    dup_a = ProbeCloud('dup_grid', [Point3D(1, 1, 1)], fields=['U'])
    dup_b = ProbeCloud('dup_grid', [Point3D(2, 2, 1)], fields=['U'])
    ns_dup_c = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': sol, 'samplers_': [dup_a, dup_b], '_run': True},
        monkeypatch,
    )
    assert len(ns_dup_c['_warnings']) == 1
    assert 'duplicate ProbeCloud' in ns_dup_c['_report']

    # 6. Duplicate surface sampler identifiers across CuttingPlane & IsoSurface -> conflict
    cp = CuttingPlane('shared_surf', Point3D(1, 1, 1), Vector3D(0, 0, 1))
    iso = IsoSurface('shared_surf', iso_field='U', iso_value=1.0)
    ns_dup_s = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': sol, 'samplers_': [cp, iso], '_run': True},
        monkeypatch,
    )
    assert len(ns_dup_s['_warnings']) == 1
    assert 'duplicate surface sampler' in ns_dup_s['_report']

    # 7. Unsupported object type in samplers_ -> error
    ns_bad_samp = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': sol, 'samplers_': ['not_a_sampler'], '_run': True},
        monkeypatch,
    )
    assert len(ns_bad_samp['_warnings']) == 1
    assert 'Unsupported object type' in ns_bad_samp['_report']

    # 8. Matching _distro_ / _stage_ / valid region_ does NOT conflict!
    recorded = []
    pr = ProbeResult('model_grid', [Point3D(1, 1, 1.5)], {'T': [295.0]})
    monkeypatch.setattr(
        bridge_mod,
        'run_butterfly_cli',
        _make_fake_postprocess_cli(
            recorded,
            {'probe_results': {'model_grid': pr.to_dict()}, 'surface_results': [], 'streamlines': []},
        ),
    )
    ns_match = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {
            '_case_dir': sol,
            '_distro_': 'Ubuntu-24.04',
            '_stage_': False,
            'region_': 'air',
            '_run': True,
        },
        monkeypatch,
    )
    assert ns_match['_warnings'] == []
    assert len(ns_match['probe_results']) == 1
    assert '--region' in recorded[-1]
    assert recorded[-1][recorded[-1].index('--region') + 1] == 'air'
    assert '--no-stage' in recorded[-1]


# ---------------------------------------------------------------------------
# 5. Fix: ProbeResult valid-point reporting (no nonexistent out_of_domain_indices!)
# ---------------------------------------------------------------------------


def test_postprocess_accurate_valid_point_count_with_ood_points(monkeypatch, tmp_path):
    model = _make_model('ood_demo', with_probe=True)
    sol = ButterflySolution(str(tmp_path), model, distro='Ubuntu-24.04', stage=True)

    # 1 valid point, 2 out-of-domain (None / NaN)
    pr_partial = ProbeResult(
        identifier='partial_cloud',
        points=[Point3D(1, 1, 1.5), Point3D(50, 50, 50), Point3D(-10, -10, -10)],
        fields={
            'U': [[2.5, 0.0, 0.0], [float('nan'), float('nan'), float('nan')], None],
            'p': [0.1, float('nan'), None],
        },
    )
    # 100% out-of-domain
    pr_all_ood = ProbeResult(
        identifier='all_ood_cloud',
        points=[Point3D(99, 99, 99), Point3D(100, 100, 100)],
        fields={
            'T': [float('nan'), None],
        },
    )
    # Mixed field availability (U valid on 2/3, T valid on 1/3)
    pr_mixed = ProbeResult(
        identifier='mixed_cloud',
        points=[Point3D(1, 1, 1), Point3D(2, 1, 1), Point3D(99, 99, 99)],
        fields={
            'U': [[1.0, 0.0, 0.0], [1.2, 0.0, 0.0], None],
            'T': [296.0, None, None],
        },
    )

    assert not hasattr(pr_partial, 'out_of_domain_indices')
    assert count_probe_valid_points(pr_partial)[:2] == (1, 3)
    assert count_probe_valid_points(pr_all_ood)[:2] == (0, 2)
    assert count_probe_valid_points(pr_mixed)[:2] == (2, 3)

    recorded = []
    monkeypatch.setattr(
        bridge_mod,
        'run_butterfly_cli',
        _make_fake_postprocess_cli(
            recorded,
            {
                'probe_results': {
                    'partial_cloud': pr_partial.to_dict(),
                    'all_ood_cloud': pr_all_ood.to_dict(),
                    'mixed_cloud': pr_mixed.to_dict(),
                },
                'surface_results': [],
                'streamlines': [],
            },
        ),
    )
    ns = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': sol, '_run': True},
        monkeypatch,
    )
    assert ns['_warnings'] == []
    assert 'ProbeCloud "partial_cloud": 1/3 valid pts | fields=[U, p]' in ns['_report']
    assert 'ProbeCloud "all_ood_cloud": 0/2 valid pts | fields=[T]' in ns['_report']
    assert 'ProbeCloud "mixed_cloud": 2/3 valid pts | fields=[T(1/3), U(2/3)]' in ns['_report']


def test_carbonfly_and_umcf_end_to_end_single_wire_and_reload_duck_type(monkeypatch, tmp_path):
    # 1. Carbonfly -> BF Run PostProcess single-wire handoff forces foundation_v13 dialect
    cf_model = _make_model('cf_handoff', dialect='esi_v2412', with_probe=True)

    def _cf_cli(cli_args, **kw):
        if cli_args[:2] == ['carbonfly', 'write']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path)}}
        return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'ok': True, 'final_residuals': {'CO2': 1e-6}}}

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _cf_cli)
    ns_cf = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_Carbonfly.py'),
        {
            '_model': cf_model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_run_mesh_': False,
            '_stage_': True,
            '_write': True,
            'run_': 2,
        },
        monkeypatch,
    )
    cf_sol = ns_cf['solution']
    assert isinstance(cf_sol, ButterflySolution)
    assert cf_sol.dialect == 'foundation_v13'

    recorded = []
    pr = ProbeResult('model_grid', [Point3D(1, 1, 1.5)], {'CO2': [0.0007]})
    monkeypatch.setattr(
        bridge_mod,
        'run_butterfly_cli',
        _make_fake_postprocess_cli(
            recorded,
            {'probe_results': {'model_grid': pr.to_dict()}, 'surface_results': [], 'streamlines': []},
        ),
    )
    # Also verify samplers_=[None] gracefully falls back to solution.model.post_process
    ns_pp_cf = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': cf_sol, 'samplers_': [None], '_run': True},
        monkeypatch,
    )
    assert ns_pp_cf['_warnings'] == []
    assert recorded[-1][recorded[-1].index('--dialect') + 1] == 'foundation_v13'
    assert '--stage' in recorded[-1]

    # 2. UMCF -> BF Run PostProcess single-wire handoff
    umcf_model = _make_model('umcf_handoff', dialect='esi_v2412', with_probe=True)

    def _umcf_cli(cli_args, **kw):
        if cli_args[:2] == ['umcf', 'write']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path), 'solver': 'urbanMicroclimate'}}
        return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'ok': True, 'solver': 'urbanMicroclimate', 'final_residuals': {'w': 1e-5}}}

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _umcf_cli)
    ns_umcf = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_UMCF.py'),
        {
            '_model': umcf_model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-22.04',
            '_run_mesh_': False,
            '_run_calc_lai_': False,
            '_stage_': False,
            '_write': True,
            'run_': 2,
        },
        monkeypatch,
    )
    umcf_sol = ns_umcf['solution']
    assert isinstance(umcf_sol, ButterflySolution)
    assert umcf_sol.dialect == 'foundation_v13'
    assert umcf_sol.distro == 'Ubuntu-22.04'
    assert umcf_sol.stage is False

    recorded.clear()
    monkeypatch.setattr(
        bridge_mod,
        'run_butterfly_cli',
        _make_fake_postprocess_cli(
            recorded,
            {'probe_results': {'model_grid': pr.to_dict()}, 'surface_results': [], 'streamlines': []},
        ),
    )
    ns_pp_umcf = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': umcf_sol, '_run': True},
        monkeypatch,
    )
    assert ns_pp_umcf['_warnings'] == []
    assert recorded[-1][recorded[-1].index('--distro') + 1] == 'Ubuntu-22.04'
    assert '--no-stage' in recorded[-1]
    assert recorded[-1][recorded[-1].index('--dialect') + 1] == 'foundation_v13'

    # 3. Reloaded-module duck-typed ButterflySolution still recognized & conflict-checked with legacy _model
    class _ReloadedSol(object):
        type = 'ButterflySolution'
        case_dir = str(tmp_path)
        model = umcf_model.duplicate()
        distro = 'Ubuntu-24.04'
        stage = True
        dialect = 'foundation_v13'
        regions = ()
        early_stopped = False

    duck_sol = _ReloadedSol()
    assert is_solution(duck_sol) is True
    ns_duck_conflict = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {'_case_dir': duck_sol, '_model': umcf_model, '_run': True},
        monkeypatch,
    )
    assert len(ns_duck_conflict['_warnings']) == 1
    assert 'Conflicting model inputs' in ns_duck_conflict['_report']


def test_wind_solution_stays_a_single_wire_after_copy(monkeypatch, tmp_path):
    from butterfly.model import Model
    from butterfly_grasshopper import windstudy

    request = []
    def mock_dispatch(component, args, payload, ui):
        request.append((args, payload, ui))
        return {'status': 'complete', 'study_id': 'gen2', 'case_dir': str(tmp_path),
                'directions': [90, 270], 'cases': [{'case': 'cases/e'}, {'case': 'cases/w'}]}
    monkeypatch.setattr(windstudy, '_dispatch', mock_dispatch)
    model = Model('shared')
    data = windstudy.solve_study(None, model, str(tmp_path), 'Ubuntu-24.04', True, 2, False, True)
    args, payload, ui = request.pop()
    assert ui == 'silent' and '--reuse-mesh-only' in args and '--force' in args
    assert '--write-only' not in args and payload['identifier'] == 'shared'
    original = data['solution']
    duplicate = original.duplicate()
    assert duplicate.model is not original.model
    assert duplicate.study_id == 'gen2' and duplicate.directions == (90, 270)
    assert duplicate.case_dirs == original.case_dirs
    assert windstudy.study_folder(duplicate) == str(tmp_path)
    assert windstudy.study_folder(str(tmp_path / 'wind_study.json')) == str(tmp_path)
    windstudy.solve_study(None, model, str(tmp_path), 'Ubuntu-24.04', True, False, True, True)
    args, payload, ui = request.pop()
    assert '--write-only' in args and '--force' not in args


def test_wind_jobs_belong_to_document_instances():
    from types import SimpleNamespace
    from butterfly_grasshopper.windstudy import _owner, begin_evaluation, _jobs
    doc_a = SimpleNamespace(DocumentID='same', RuntimeID=65)
    doc_b = SimpleNamespace(DocumentID='same', RuntimeID=66)
    component = SimpleNamespace(InstanceGuid='solver', OnPingDocument=lambda: doc_b)
    owner_a = _owner(component, doc_a)
    owner_b = _owner(component, doc_b)
    assert owner_a != owner_b
    _jobs[owner_a] = {'active': True}
    _jobs[owner_b] = {'active': True}
    try:
        begin_evaluation(component)
        assert _jobs[owner_a]['active'] and not _jobs[owner_b]['active']
    finally:
        _jobs.pop(owner_a)
        _jobs.pop(owner_b)

