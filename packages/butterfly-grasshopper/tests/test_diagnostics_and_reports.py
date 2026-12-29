# coding: utf-8
"""Tests for UTF-8/UTF-16LE bridge decoding, diagnostics.py scenarios, and GH report UX."""
import io
import json
import os
import sys
import types
from contextlib import redirect_stdout

import pytest
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.plane import Plane
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
from ladybug_geometry.geometry3d.polyface import Polyface3D

from butterfly.boundarycondition import WallBC
from butterfly.face import Face
from butterfly.model import Model
from butterfly.result import ProbeResult
from butterfly.room import Room
from butterfly.solver import OutdoorWindRecipe

import butterfly_grasshopper.bridge as bridge_mod
from butterfly_grasshopper.bridge import (
    ButterflyCLIError,
    _sanitized_env,
    decode_subprocess_output,
)
from butterfly_grasshopper.diagnostics import (
    format_cli_error_report,
    format_idle_report,
    format_waiting_report,
)


def _exec_gh_capture(rel_path, inputs, monkeypatch, required_ok=True):
    """Execute a GH component script and capture both printed report and warnings."""
    pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    full_path = os.path.join(pkg_root, 'butterfly_grasshopper', rel_path)

    warnings_recorded = []
    remarks_recorded = []

    lbr_pkg = types.ModuleType('ladybug_rhino')
    lbr_gh = types.ModuleType('ladybug_rhino.grasshopper')
    lbr_gh.all_required_inputs = lambda comp: required_ok
    lbr_gh.turn_off_old_tag = lambda comp: None
    lbr_gh.give_warning = lambda comp, msg: warnings_recorded.append(msg)
    lbr_gh.give_remark = lambda comp, msg: remarks_recorded.append(msg)
    lbr_gh.hide_output = lambda comp, idx: None
    lbr_gh.wrap_output = lambda out: list(out)
    lbr_gh.longest_list = lambda vals, idx: vals[idx] if idx < len(vals) else vals[-1]
    lbr_gh.document_counter = lambda name: 1

    lbr_cfg = types.ModuleType('ladybug_rhino.config')
    lbr_cfg.units_system = lambda: 'Meters'
    lbr_cfg.current_tolerance = lambda: 0.01
    lbr_cfg.conversion_to_meters = lambda: 1.0
    lbr_cfg.angle_tolerance = 1.0

    lbr_to = types.ModuleType('ladybug_rhino.togeometry')
    lbr_to.to_face3d = lambda g: list(g.faces) if isinstance(g, Polyface3D) else [g]
    lbr_to.to_polyface3d = lambda g: g
    lbr_to.to_mesh3d = lambda g: g
    lbr_to.to_point3d = lambda p: p
    lbr_to.to_vector3d = lambda v: v
    lbr_to.to_plane = lambda pl: pl

    lbr_from = types.ModuleType('ladybug_rhino.fromgeometry')
    lbr_from.from_face3d = lambda f: f
    lbr_from.from_mesh3d = lambda m: m
    lbr_from.from_point3d = lambda p: p
    lbr_from.from_vector3d = lambda v: v
    lbr_from.from_plane = lambda pl: pl

    monkeypatch.setitem(sys.modules, 'ladybug_rhino', lbr_pkg)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.grasshopper', lbr_gh)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.config', lbr_cfg)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.togeometry', lbr_to)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.fromgeometry', lbr_from)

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
    ns['_remarks'] = remarks_recorded
    return ns


# ---------------------------------------------------------------------------
# bridge.py UTF-8 env & multi-encoding decoder tests
# ---------------------------------------------------------------------------


def test_bridge_sanitized_env_and_decode_subprocess_output():
    env = _sanitized_env()
    assert env['PYTHONHOME'] == ''
    assert env['PYTHONUTF8'] == '1'
    assert env['PYTHONIOENCODING'] == 'utf-8'
    assert env['WSL_UTF8'] == '1'

    zh_wsl = u'灾难性故障\r\n错误代码: Wsl/Service/E_UNEXPECTED\r\n'
    assert decode_subprocess_output(b'\xff\xfe' + zh_wsl.encode('utf-16-le')) == zh_wsl
    assert decode_subprocess_output(zh_wsl.encode('utf-16-le')) == zh_wsl

    zh_crlf = u'没有具有所提供名称的分发。\r\n'
    assert decode_subprocess_output(zh_crlf.encode('utf-16-le')) == zh_crlf

    gbk_err = u'错误：系统找不到指定的路径。'
    assert decode_subprocess_output(gbk_err.encode('gbk')) == gbk_err

    utf8_ok = u'OpenFOAM v13 ready (温度 25°C)'
    assert decode_subprocess_output(utf8_ok.encode('utf-8')) == utf8_ok


# ---------------------------------------------------------------------------
# diagnostics.py 8 scenario tests + idle/waiting formatters
# ---------------------------------------------------------------------------


def test_diagnostics_idle_waiting_and_all_eight_error_scenarios():
    idle = format_idle_report('BF Run Mesh', 'Set _write = True.', ready_summary='Model demo')
    assert '[READY / IDLE]' in idle
    assert '_write = True' in idle

    wait = format_waiting_report(
        'BF Run PostProcess',
        ['_case_dir', '_model'],
        'Connect case_dir from BF Run OpenFOAM.',
    )
    assert '[WAITING]' in wait
    assert '_case_dir' in wait

    # 1. WSL2 launcher / 4294967295 + mojibake + Chinese message
    wsl_exc = ButterflyCLIError(
        ['python', '-m', 'butterfly', 'openfoam', 'mesh', 'C:/sim/demo'],
        returncode=1,
        stderr=(
            'Exception in thread Thread-1 (_readerthread):\n'
            'UnicodeDecodeError: gbk codec cannot decode byte 0xff\n'
            'Error: WSL2 OpenFOAM command exited with code 4294967295: printf "$HOME"\n'
            '--- output tail ---\n'
            '\ufffd|\ufffd~D\ufffd\ufffdn'
        ),
    )
    warn1, rep1 = format_cli_error_report('BF Run Mesh', wsl_exc, distro='Ubuntu-24.04')
    assert 'WSL2' in warn1
    assert 'wsl --list --verbose' in rep1
    assert 'wsl -d Ubuntu-24.04 -- echo ok' in rep1
    assert 'wsl --shutdown' in rep1
    assert '--no-stage' in rep1
    assert '\ufffd|' not in rep1

    # 1b. Real-world Chinese Windows HCS/ERROR_NO_SYSTEM_RESOURCES
    warn1b, rep1b = format_cli_error_report(
        'BF Run Mesh',
        u'系统资源不足，无法完成请求的服务。\n错误代码： Wsl/Service/CreateInstance/CreateVm/HCS/ERROR_NO_SYSTEM_RESOURCES',
        distro='Ubuntu-24.04',
    )
    assert 'RAM' in warn1b
    assert '.wslconfig' in rep1b
    assert 'wsl --shutdown' in rep1b

    # 2. OpenFOAM not found / 127 / bashrc
    warn2, rep2 = format_cli_error_report(
        'BF Run OpenFOAM',
        {'returncode': 127, 'stderr': 'bash: foamRun: command not found', 'stdout': ''},
    )
    assert 'BF Check WSL Env' in warn2
    assert '/opt/openfoam13/etc/bashrc' in rep2

    # 3. Patch / boundaryField mismatch & UMCF missing patch
    warn3, rep3 = format_cli_error_report(
        'BF Run OpenFOAM',
        'FOAM FATAL IO ERROR: Cannot find patchField entry for building_north',
    )
    assert 'building_north' in warn3
    assert 'BF Label Faces' in rep3

    warn3b, rep3b = format_cli_error_report(
        'BF Run UMCF',
        'FOAM FATAL ERROR: vegetationProperties references missing patch canopy_01',
    )
    assert 'canopy_01' in warn3b
    assert 'BF UMCF Vegetation' in rep3b

    # 4. Meshing / locationInMesh failure
    warn4, rep4 = format_cli_error_report(
        'BF Run Mesh',
        'FOAM FATAL ERROR: locationInMesh point is not inside mesh',
    )
    assert 'locationInMesh' in warn4
    assert 'BF Wind Tunnel' in rep4
    assert 'BF Validate Model' in rep4

    # 5. Solver divergence / SIGFPE
    warn5, rep5 = format_cli_error_report(
        'BF Run OpenFOAM',
        'Floating point exception (SIGFPE) during time step continuity errors',
    )
    assert 'BF Visualize by BC' in warn5
    assert 'BF Run Mesh' in rep5

    # 6. Missing file (.sql / .epw / postProcessing / .bfjson)
    warn6_sql, rep6_sql = format_cli_error_report('BF Apply HB Energy SQL', 'EnergyPlus SQL file not found: a.sql')
    assert '.sql' in warn6_sql
    assert 'eplusout.sql' in rep6_sql

    warn6_epw, rep6_epw = format_cli_error_report('BF Lawson Wind Comfort', 'EPW file not found: site.epw')
    assert '.epw' in warn6_epw
    assert 'LB Download Weather' in rep6_epw

    # 7. Schema validation failure
    warn7, rep7 = format_cli_error_report(
        'BF Dump BFJSON',
        'pydantic.ValidationError: extra_forbidden on properties.umcf.unknown_key',
    )
    assert 'Schema' in warn7
    assert 'BF Validate Model' in rep7

    # 8. Generic fallback strips raw Python traceback frames
    raw_tb = (
        'Traceback (most recent call last):\n'
        '  File "C:\\repo\\foo.py", line 42, in run\n'
        '    do_something()\n'
        'RuntimeError: unexpected custom hardware failure'
    )
    warn8, rep8 = format_cli_error_report('BF Run OpenFOAM', raw_tb)
    assert 'unexpected custom hardware failure' in warn8
    assert 'Traceback (most recent call last)' not in rep8
    assert 'BF Check WSL Env' in rep8
    assert 'BF Validate Model' in rep8


# ---------------------------------------------------------------------------
# End-to-end GH component actionable report tests (zero red crashes!)
# ---------------------------------------------------------------------------


def test_execution_components_idle_and_error_reports_never_crash(monkeypatch, tmp_path):
    face = Face3D([Point3D(0, 0, 0), Point3D(4, 0, 0), Point3D(4, 4, 0), Point3D(0, 4, 0)])
    model = Model(
        'outdoor_wind_demo',
        surfaces=[Face('ground', face, WallBC())],
        solver_settings=OutdoorWindRecipe().to_solver_settings(),
    )

    # 1. BF Run Mesh: idle when _write=False
    ns_idle = _exec_gh_capture(
        os.path.join('bf_foam', 'src', 'BF_Run_Mesh.py'),
        {
            '_model': model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_stage_': True,
            '_write': False,
            'run_': False,
        },
        monkeypatch,
    )
    assert '[READY / IDLE]' in ns_idle['_report']
    assert '_write = True' in ns_idle['_report']
    assert ns_idle['passed'] is False
    assert ns_idle['_warnings'] == []

    # 2. BF Run Mesh: reproduces exact user WSL2 4294967295 failure -> orange warning + clean report, NO crash!
    def _fail_wsl_cli(cli_args, **kw):
        if cli_args[:2] == ['openfoam', 'write']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path)}}
        raise ButterflyCLIError(
            ['python', '-m', 'butterfly'] + list(cli_args),
            returncode=1,
            stderr='Error: WSL2 OpenFOAM command exited with code 4294967295\n\ufffd|\ufffd~D',
        )

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _fail_wsl_cli)
    ns_fail = _exec_gh_capture(
        os.path.join('bf_foam', 'src', 'BF_Run_Mesh.py'),
        {
            '_model': model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_stage_': True,
            '_write': True,
            'run_': True,
        },
        monkeypatch,
    )
    assert ns_fail['passed'] is False
    assert len(ns_fail['_warnings']) == 1
    assert 'WSL2' in ns_fail['_warnings'][0]
    assert 'wsl --list --verbose' in ns_fail['_report']
    assert 'wsl --shutdown' in ns_fail['_report']
    assert '\ufffd|' not in ns_fail['_report']

    # 3. BF Run Mesh: checkMesh failed quality gate -> remediation hints in report
    def _bad_mesh_cli(cli_args, **kw):
        if cli_args[:2] == ['openfoam', 'write']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path)}}
        return {
            'returncode': 0,
            'stdout': '',
            'stderr': '',
            'data': {
                'passed': False,
                'cells': 100,
                'max_non_orthogonality': 82.5,
                'max_skewness': 5.1,
                'warnings': ['High non-orthogonality'],
                'remediation_hints': ['Refine cell size near corners'],
            },
        }

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _bad_mesh_cli)
    ns_q = _exec_gh_capture(
        os.path.join('bf_foam', 'src', 'BF_Run_Mesh.py'),
        {
            '_model': model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_stage_': True,
            '_write': True,
            'run_': True,
        },
        monkeypatch,
    )
    assert ns_q['passed'] is False
    assert len(ns_q['_warnings']) == 1
    assert 'Refine cell size near corners' in ns_q['_report']

    # 4. BF Run PostProcess: missing case_dir -> clean [ERROR], NO ValueError crash!
    ns_pp = _exec_gh_capture(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {
            '_case_dir': str(tmp_path / 'does_not_exist'),
            '_model': model,
            'samplers_': [],
            '_time_': None,
            '_distro_': 'Ubuntu-24.04',
            '_stage_': True,
            '_run': True,
        },
        monkeypatch,
    )
    assert ns_pp['probe_results'] == []
    assert len(ns_pp['_warnings']) == 1
    assert '[ERROR]' in ns_pp['_report']
    assert 'BF Run OpenFOAM' in ns_pp['_report']

    # 5. BF Check WSL Env: wsl_available=False -> clean [ERROR] + troubleshooting
    monkeypatch.setattr(
        bridge_mod,
        'run_butterfly_cli',
        lambda *a, **kw: {
            'returncode': 0,
            'stdout': '{}',
            'stderr': '',
            'data': {
                'wsl_available': False,
                'openfoam_version': '',
                'warnings': ['[WSL2 DISTRO NOT FOUND] Ubuntu-99 not found'],
            },
        },
    )
    ns_env = _exec_gh_capture(
        os.path.join('butterfly', 'src', 'BF_Check_WSL_Env.py'),
        {'_distro_': 'Ubuntu-99', '_bashrc_': '/opt/openfoam13/etc/bashrc', '_check': True},
        monkeypatch,
    )
    assert ns_env['has_umcf'] is False
    assert len(ns_env['_warnings']) == 1
    assert 'wsl --list --verbose' in ns_env['_report']

    # 6. BF Load BFJSON: missing file -> clean [ERROR], NO ValueError crash!
    ns_load = _exec_gh_capture(
        os.path.join('butterfly', 'src', 'BF_Load_BFJSON.py'),
        {'_bfjson_file': str(tmp_path / 'missing.bfjson'), '_load_': True},
        monkeypatch,
    )
    assert ns_load['model'] is None
    assert len(ns_load['_warnings']) == 1
    assert 'BF Dump BFJSON' in ns_load['_report']


def test_coupling_postprocess_and_modeling_diagnostics(monkeypatch, tmp_path):
    face = Face3D([Point3D(0, 0, 0), Point3D(4, 0, 0), Point3D(4, 4, 0), Point3D(0, 4, 0)])
    model = Model('diag_model', surfaces=[Face('south_wall', face, WallBC())])

    # 1. BF Apply HB Energy SQL: 0 matched -> warns and hints BF Label Faces & BF From HB Model
    fake_sql = tmp_path / 'eplusout.sql'
    fake_sql.write_text('', encoding='utf-8')

    def _zero_match_sql(cli_args, **kw):
        rep_idx = cli_args.index('--report-file') + 1
        out_idx = cli_args.index('--output-file') + 1
        with open(cli_args[rep_idx], 'w', encoding='utf-8') as fp:
            json.dump({'matched_surfaces': {}}, fp)
        with open(cli_args[out_idx], 'w', encoding='utf-8') as fp:
            json.dump(model.to_dict(), fp)
        return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': None}

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _zero_match_sql)
    ns_sql = _exec_gh_capture(
        os.path.join('bf_foam', 'src', 'BF_Apply_HB_Energy_SQL.py'),
        {
            '_model': model,
            '_sql_file': str(fake_sql),
            '_hoy_': 4380,
            '_side_': 'inside',
            '_apply_airflow_': True,
            '_run': True,
        },
        monkeypatch,
    )
    assert ns_sql['matched'] == 0
    assert len(ns_sql['_warnings']) == 1
    assert 'BF Label Faces' in ns_sql['_report']

    # 2. BF Load Probe Result: missing _field_ -> warning listing available fields (NO KeyError crash!)
    pr = ProbeResult('p1', [Point3D(1, 1, 1.5)], {'U': [[2.0, 0.0, 0.0]], 'p': [0.1]})
    ns_lp = _exec_gh_capture(
        os.path.join('bf_foam', 'src', 'BF_Load_Probe_Result.py'),
        {'_probe_result': pr, '_field_': 'T', '_nan_value_': None, '_build_vis_': False},
        monkeypatch,
    )
    assert ns_lp['values'] == []
    assert len(ns_lp['_warnings']) == 1
    assert 'U, p' in ns_lp['_report']

    # 3. BF Lawson Wind Comfort: missing .epw -> clean [ERROR], NO ValueError crash!
    ns_law = _exec_gh_capture(
        os.path.join('bf_foam', 'src', 'BF_Lawson_Wind_Comfort.py'),
        {
            '_probe_results': [pr],
            '_directions': [270.0],
            '_epw_file': str(tmp_path / 'no_such.epw'),
            '_u_ref_': 5.0,
            '_standard_': 'lawson_lddc',
            '_name_': 'demo',
        },
        monkeypatch,
    )
    assert ns_law['comfort'] is None
    assert len(ns_law['_warnings']) == 1
    assert '.epw' in ns_law['_report']

    # 4. BF Model: all WallBC -> warns no inlet/outlet assigned yet
    ns_mod = _exec_gh_capture(
        os.path.join('butterfly', 'src', 'BF_Model.py'),
        {
            'rooms_': [],
            'faces_': [Face('wall_only', face, WallBC())],
            'zones_': [],
            'refinements_': [],
            'mesh_settings_': None,
            'solver_settings_': None,
            'post_process_': [],
            '_study_type_': None,
            '_name_': 'passive_only',
        },
        monkeypatch,
    )
    assert ns_mod['model'] is not None
    assert any('inlet or outlet' in w for w in ns_mod['_warnings'])
    assert 'BF Wind Tunnel' in ns_mod['_report']
    assert 'BF Set Boundary Condition' in ns_mod['_report']

    # 5. BF Filter Faces: 0 matches -> lists available patch names, BC types, and surface types
    ns_flt = _exec_gh_capture(
        os.path.join('butterfly', 'src', 'BF_Filter_Faces.py'),
        {
            '_bf_objs': [model],
            'name_pattern_': ['*nonexistent*'],
            'bc_type_': [],
            'surface_type_': [],
            'normal_dir_': None,
            '_angle_tol_': 30.0,
            'attribute_': None,
            'attr_value_': None,
        },
        monkeypatch,
    )
    assert ns_flt['matched'] == []
    assert len(ns_flt['_warnings']) == 1
    assert 'south_wall' in ns_flt['_report']
    assert 'WallBC' in ns_flt['_report']

    # 6. BF Set Boundary Condition: unmatched patch_names_ -> lists existing patch names
    ns_set = _exec_gh_capture(
        os.path.join('butterfly', 'src', 'BF_Set_Boundary_Condition.py'),
        {
            '_bf_objs': [model],
            '_bc': 'Outlet',
            'patch_names_': ['wrong_patch_id'],
            'surface_type_': None,
            'refine_min_': None,
            'refine_max_': None,
            'n_layers_': None,
        },
        monkeypatch,
    )
    assert len(ns_set['_warnings']) == 1
    assert 'south_wall' in ns_set['_report']

    # 7. BF Room: <4 faces (not closed) -> clear warning + loc_in_mesh info
    ns_rm = _exec_gh_capture(
        os.path.join('butterfly', 'src', 'BF_Room.py'),
        {
            '_geo': [Face('single_floor', face, WallBC())],
            '_name_': 'open_room',
            '_bc_': None,
            '_roof_angle_': 60.0,
            'heat_source_w_': None,
            'heat_source_w_m3_': None,
            'porosity_': None,
            'loc_in_mesh_': None,
            '_refine_min_': None,
            '_refine_max_': None,
            '_n_layers_': None,
        },
        monkeypatch,
    )
    assert len(ns_rm['_warnings']) == 1
    assert 'closed' in ns_rm['_warnings'][0]
    assert 'loc_in_mesh=' in ns_rm['_report']


def test_lawson_accepts_one_portable_study_and_rejects_conflicts(monkeypatch):
    import json
    from butterfly.result import ProbeResult
    from butterfly.resultio import read_result_source
    cases = []
    for az, speeds in [(90, [3, 5]), (0, [4, 7])]:
        probe = ProbeResult('walk', [(0, 0, 1), (1, 0, 1), (2, 0, 1)],
                            {'U': [[s, 0, 0] for s in speeds] + [None]})
        cases.append({'direction': az, 'data': {'probe_results': {'walk': probe.to_dict()}}})
    index = {'type': 'ButterflyWindResults', 'version': 1, 'status': 'complete',
             'settings': {'directions_deg': [90, 0], 'reference_velocity': 5.0},
             'wind_statistics': {'source': 'city.epw', 'valid_hours': 8,
                                 'bins': [[90, 5, 4], [0, 5, 4]]}, 'cases': cases}
    payload = json.dumps(index)
    path = os.path.join('bf_foam', 'src', 'BF_Lawson_Wind_Comfort.py')
    inputs = {'_probe_results': [payload], '_directions': [], '_epw_file': None,
              '_standard_': None, '_name_': None, '_u_ref_': None}
    result = _exec_gh_capture(path, inputs, monkeypatch, required_ok=False)
    assert not result['_warnings'], result['_report']
    assert result['categories'] == ['Sitting', 'Strolling', 'Unknown']
    assert result['safety_exceeded'] == [False, False, None]
    assert result['result'].fields['exceed_4'] == [0.0, 100.0, None]
    assert result['vis_set'].geometry[0].data_sets[0].values == (0, 2)
    inputs['_probe_results'] = [read_result_source(payload)]
    inputs.update({'_standard_': 'nen_8100', 'metric_': 'exceedance'})
    nen = _exec_gh_capture(path, inputs, monkeypatch)
    assert nen['categories'] == ['A', 'E', 'Unknown']
    assert nen['vis_set'].geometry[0].data_sets[0].values == (0, 50)
    for change in ({'_directions': [0, 90]}, {'_u_ref_': 6}, {'hoy_': 12}):
        bad = _exec_gh_capture(path, dict(inputs, **change), monkeypatch)
        assert bad['comfort'] is None and bad['_warnings']


def test_cutting_plane_and_streamlines_share_one_sampler(monkeypatch):
    from butterfly.probe import PostProcessSettings
    path = os.path.join('bf_foam', 'src', 'BF_Cutting_Plane.py')
    args = {'_kind_': 'plane_and_streamlines', '_name_': 'wake', '_origin_': None,
            '_normal_': None, 'offsets_': [], 'seed_points_': [(1, 2, 3), (3, 4, 5)],
            '_fields_': ['U', 'p'], '_direction_': 'forward', '_life_time_': 250}
    result = _exec_gh_capture(path, args, monkeypatch)
    bundle = result['sampler']
    assert isinstance(bundle, PostProcessSettings)
    assert bundle.cutting_planes[0].identifier == 'wake'
    assert bundle.stream_lines[0].identifier == 'wake_lines'
    assert len(bundle.stream_lines[0].seed_points) == 2
