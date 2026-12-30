# coding: utf-8
"""Tests for CLI bridge, catalog manifest, installer junctions, ghuser_builder, and runtime smoke."""
import ast
import json
import os
import sys
import types
from pathlib import Path

import pytest

from butterfly.boundarycondition import (
    ABLInletBC,
    HumanRespirationBC,
    RecirculationBC,
    VelocityInletBC,
    WallBC,
)
from butterfly.model import Model
from butterfly.result import ProbeResult
from butterfly.solver import IndoorBuoyancyRecipe, IndoorCO2Recipe, OutdoorWindRecipe
from butterfly.surface import BoundarySurface
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from butterfly_grasshopper import BUTTERFLY_FOLDER_MAP, TAB_PACKAGES
from butterfly_grasshopper.bridge import (
    ButterflyCLIError,
    _workspace_python,
    build_cli_command,
    dump_temp_bfjson,
    read_json_utf8,
    read_text_utf8,
    resolve_python_exe,
    run_butterfly_cli,
    write_json_utf8,
)
from butterfly_grasshopper.ghuser_builder import (
    LIST_INPUTS,
    PURE_GEOM_INPUTS,
    build_user_object_plan,
    render_component_icon,
)
from butterfly_grasshopper.install import _is_junction, install_user_dev
from butterfly_grasshopper.manifest import build_catalog, write_catalog


def test_catalog_generation_and_explicit_export(tmp_path):
    saved = build_catalog()
    assert saved['component_count'] == 70
    assert saved['tabs'] == ['Butterfly']
    assert saved['tabs'] == [t for t, _ in TAB_PACKAGES]
    assert saved['tab_counts'] == {'Butterfly': 70}
    assert {entry['tab_folder'] for entry in saved['components']} == {'butterfly'}

    out_path, written = write_catalog(output_path=str(tmp_path / 'out_catalog.json'))
    assert os.path.isfile(out_path)
    assert json.loads(Path(out_path).read_text(encoding='utf-8')) == written == saved


def test_component_artwork_is_optional(tmp_path, monkeypatch):
    from butterfly_grasshopper.manifest import parse_component_file

    src = tmp_path / 'butterfly' / 'src' / 'BF_Face.py'
    src.parent.mkdir(parents=True)
    entry = next(item for item in build_user_object_plan() if item['name'] == 'BF Face')
    src.write_bytes(Path(entry['source_path']).read_bytes())
    assert parse_component_file(str(src), str(tmp_path))['icon_path'] is None
    assert render_component_icon(None) is None
    svg = src.parent.parent / 'icon' / 'BF_Face.svg'
    svg.parent.mkdir()
    svg.write_text('<svg/>', encoding='utf-8')
    assert parse_component_file(str(src), str(tmp_path))['icon_path'] == 'butterfly/icon/BF_Face.svg'
    ui = types.ModuleType('Rhino.UI')
    ui.DrawingUtilities = types.SimpleNamespace(BitmapFromSvg=lambda *args: args)
    monkeypatch.setitem(sys.modules, 'Rhino.UI', ui)
    assert render_component_icon(str(svg)) == ('<svg/>', 24, 24, False)


def test_workspace_python_resolves_ironpython_junction(tmp_path):
    src = tmp_path / 'repo with spaces' / 'packages' / 'butterfly-grasshopper'
    module = Path('butterfly_grasshopper/bridge.py')
    expected = tmp_path / 'repo with spaces' / '.venv' / 'Scripts' / 'python.exe'
    assert Path(_workspace_python(str(src / module))) == expected
    (tmp_path / 'butterfly_next_dev.pth').write_text(
        'import ignored\n' + str(src) + '\n', encoding='utf-8')
    assert Path(_workspace_python(str(tmp_path / module))) == expected


def test_bridge_dry_run_and_live_info(tmp_path):
    exe = resolve_python_exe()
    assert os.path.isfile(exe)

    cmd = build_cli_command(['openfoam', 'check-env', '--distro', 'Ubuntu-24.04'])
    assert cmd[0] == exe
    assert cmd[1:3] == ['-m', 'butterfly']
    assert cmd[3:] == ['openfoam', 'check-env', '--distro', 'Ubuntu-24.04']

    dry = run_butterfly_cli(['openfoam', 'mesh', 'C:/tmp/case'], dry_run=True)
    assert dry['dry_run'] is True
    assert dry['returncode'] == 0
    assert dry['data'] is None
    assert dry['command'][-3:] == ['openfoam', 'mesh', 'C:/tmp/case']

    # Live call against butterfly-core's `butterfly info` CLI
    live = run_butterfly_cli(['info'], parse_json=True)
    assert live['dry_run'] is False
    assert live['returncode'] == 0
    assert isinstance(live['data'], dict)
    assert 'version' in live['data']
    assert 'config' in live['data']

    # Error handling test
    with pytest.raises(ButterflyCLIError) as exc_info:
        run_butterfly_cli(['definitely-not-a-real-subcommand'], check=True)
    assert exc_info.value.returncode != 0

    # dump_temp_bfjson & UTF-8 JSON helper round-trip (including non-ASCII Unicode)
    face = Face3D([Point3D(0, 0, 0), Point3D(4, 0, 0), Point3D(4, 3, 0), Point3D(0, 3, 0)])
    model = Model(
        'bridge_test',
        surfaces=[BoundarySurface('floor', face, WallBC(), display_name='南墙_Floor_25°C')],
    )
    bfjson = dump_temp_bfjson(model, str(tmp_path))
    assert os.path.isfile(bfjson)
    reloaded = Model.from_bfjson(bfjson)
    assert reloaded.identifier == 'bridge_test'
    assert reloaded.surfaces[0].display_name == '南墙_Floor_25°C'

    utf8_path = str(tmp_path / 'unicode_test.json')
    write_json_utf8(utf8_path, {'label': '教室_CO2_ümlaut_°C', 'val': 420.5})
    parsed = read_json_utf8(utf8_path)
    assert parsed['label'] == '教室_CO2_ümlaut_°C'
    assert '教室_CO2' in read_text_utf8(utf8_path)


def test_install_user_dev_dry_run_and_isolated_apply_with_junctions(tmp_path):
    # Default must be dry_run=True and never write to disk
    target_site = tmp_path / 'fake_site_packages'
    target_uo = tmp_path / 'fake_user_objects'

    plan = install_user_dev(
        user_site_packages=str(target_site),
        user_objects_dir=str(target_uo),
    )
    assert plan['dry_run'] is True
    assert not target_site.exists()
    assert not target_uo.exists()
    assert plan['component_count'] == 70
    assert plan['tabs'] == ['Butterfly']
    assert set(plan['folder_map'].keys()) == set(BUTTERFLY_FOLDER_MAP.keys())
    assert any(p.endswith('butterfly-core') for p in plan['package_paths'])
    assert any(p.endswith('butterfly-grasshopper') for p in plan['package_paths'])
    assert 'build_all_user_objects' in plan['rhino_export_script']
    assert 'BUTTERFLY_FOLDER_MAP' in plan['rhino_export_script']

    # Only IronPython-safe packages (butterfly + butterfly_grasshopper) are junctioned
    planned_junction_names = [j['name'] for j in plan['junctions']]
    assert planned_junction_names == ['butterfly', 'butterfly_grasshopper']

    # Explicit dry_run=False inside isolated tmp_path writes .pth AND NTFS junctions on Windows
    try:
        applied = install_user_dev(
            user_site_packages=str(target_site),
            user_objects_dir=str(target_uo),
            dry_run=False,
        )
        assert applied['dry_run'] is False
        pth_path = target_site / 'butterfly_next_dev.pth'
        assert pth_path.is_file()
        lines = [ln.strip() for ln in pth_path.read_text(encoding='utf-8').splitlines() if ln.strip()]
        assert len(lines) == len(applied['package_paths'])
        assert target_uo.is_dir()

        if os.name == 'nt':
            for j in applied['junctions']:
                assert j['status'] == 'created'
                assert _is_junction(j['link'])
                assert os.path.isfile(os.path.join(j['link'], '__init__.py'))
            # Py3-only packages must NOT be junctioned into IronPython site-packages
            for py3_only in ('butterfly_schema', 'butterfly_openfoam', 'butterfly_umcf', 'butterfly_honeybee'):
                assert not (target_site / py3_only).exists()

            # Second run must be safely idempotent
            reapplied = install_user_dev(
                user_site_packages=str(target_site),
                user_objects_dir=str(target_uo),
                dry_run=False,
            )
            assert [j['status'] for j in reapplied['junctions']] == ['existing', 'existing']
    finally:
        # Remove only the junction reparse points cleanly without touching repo targets
        for name in ('butterfly', 'butterfly_grasshopper'):
            link_p = target_site / name
            if os.path.lexists(str(link_p)) and _is_junction(str(link_p)):
                os.rmdir(str(link_p))


def test_ghuser_builder_plan_list_inputs_and_safety(tmp_path):
    catalog = build_catalog()
    by_name = {c['Name']: c for c in catalog['components']}

    # Exact 70-component coverage in LIST_INPUTS including unified UMCF + HAMSet components
    assert len(LIST_INPUTS) == 70
    assert set(LIST_INPUTS.keys()) == set(by_name.keys())
    assert 'BF Face' in LIST_INPUTS
    assert 'BF Room' in LIST_INPUTS
    assert 'BF Surface' not in LIST_INPUTS
    assert 'BF Run OpenFOAM' in LIST_INPUTS
    assert LIST_INPUTS['BF Model'] == (
        'rooms_', 'faces_', 'non_room_zones_', 'refinements_', 'post_process_')
    assert [o['name'] for o in by_name['BF Deconstruct Model']['Outputs']][1:4] == [
        'faces', 'rooms', 'non_room_zones']
    assert LIST_INPUTS['BF Auto Mesh'] == ('focus_',)
    assert LIST_INPUTS['BF Mesh Grading'] == ('x_', 'y_', 'z_', 'n_cells_')
    assert LIST_INPUTS['BF Load Mesh'] == ('patches_', 'exclude_patches_')
    assert LIST_INPUTS['BF Check Mesh'] == ()
    assert LIST_INPUTS['BF Carbonfly Manikin'] == ()
    assert LIST_INPUTS['BF Carbonfly Properties'] == ()
    assert LIST_INPUTS['BF Run Carbonfly'] == ()
    assert LIST_INPUTS['BF Carbonfly IAQ Comfort'] == ('_mrt_c_', '_rh_')
    assert LIST_INPUTS['BF Solid Region'] == ()
    assert LIST_INPUTS['BF MultiRegion Recipe'] == ('_solid_regions',)

    # Critical GhPython TypeHint contract: BF Face._geo uses GH_GeometryBaseHint,
    # while BF Room._geo stays on NoChangeHint so BOTH Rhino solids AND BF Face objects work!
    assert ('BF Face', '_geo') in PURE_GEOM_INPUTS
    assert ('BF Room', '_geo') not in PURE_GEOM_INPUTS
    assert ('BF HAM Set', 'objs_') not in PURE_GEOM_INPUTS

    # Cover all ten panels and retire the old panel numbers.
    all_subcats = {c['SubCategory'] for c in catalog['components']}
    assert sorted(int(label.split()[0]) for label in all_subcats) == list(range(10))

    # Every parameter listed in LIST_INPUTS must match a real input port in that component
    for comp_name, list_ports in LIST_INPUTS.items():
        actual_inputs = {inp['name'] for inp in by_name[comp_name]['Inputs']}
        for port_name in list_ports:
            assert port_name in actual_inputs, (
                'LIST_INPUTS[{!r}] references unknown port {!r} (actual: {})'.format(
                    comp_name, port_name, sorted(actual_inputs)
                )
            )

    plan = build_user_object_plan(output_root=str(tmp_path))
    assert len(plan) == len({item['ghuser_path'] for item in plan}) == 70
    for item in plan:
        assert item['category'] == 'Butterfly'
        assert item['tab_folder'] == 'butterfly'
        assert Path(item['ghuser_path']) == tmp_path / 'butterfly' / (item['name'] + '.ghuser')

    # Verify ghuser_builder.py NEVER calls LoadExternalFiles and is IronPython 2.7 safe
    pkg_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    builder_path = os.path.join(pkg_dir, 'butterfly_grasshopper', 'ghuser_builder.py')
    with open(builder_path, 'r', encoding='utf-8') as fp:
        builder_src = fp.read()
    tree = ast.parse(builder_src, filename=builder_path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            assert node.func.attr != 'LoadExternalFiles', (
                'ghuser_builder.py must NEVER call ComponentServer.LoadExternalFiles()'
            )
        assert not isinstance(node, ast.JoinedStr)


def _exec_gh_component(rel_path, inputs, monkeypatch):
    """Execute a GH component script under mocked ghenv and ladybug_rhino."""
    pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    full_path = os.path.join(pkg_root, 'butterfly_grasshopper', rel_path)

    # Lightweight stub modules for ladybug_rhino (no Rhino runtime needed)
    lbr_pkg = types.ModuleType('ladybug_rhino')
    lbr_gh = types.ModuleType('ladybug_rhino.grasshopper')
    lbr_gh.all_required_inputs = lambda comp: True
    lbr_gh.turn_off_old_tag = lambda comp: None
    lbr_gh.give_warning = lambda comp, msg: None
    lbr_gh.give_remark = lambda comp, msg: None
    lbr_gh.hide_output = lambda comp, idx: None
    lbr_gh.wrap_output = lambda out: list(out)
    lbr_gh.longest_list = lambda vals, idx: vals[idx] if idx < len(vals) else vals[-1]
    _counters = {}
    def _doc_counter(name):
        _counters[name] = _counters.get(name, 0) + 1
        return _counters[name]
    lbr_gh.document_counter = _doc_counter

    lbr_cfg = types.ModuleType('ladybug_rhino.config')
    lbr_cfg.units_system = lambda: 'Meters'
    lbr_cfg.current_tolerance = lambda: 0.01
    lbr_cfg.conversion_to_meters = lambda: 1.0
    lbr_cfg.angle_tolerance = 1.0

    lbr_to = types.ModuleType('ladybug_rhino.togeometry')
    lbr_to.to_face3d = lambda g: [g]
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
    lbr_from.from_linesegment3d = lambda seg: seg
    lbr_from.from_face3ds_to_colored_mesh = lambda fs, col: {'faces': list(fs), 'color': col}
    lbr_from.from_mesh3ds_to_colored_mesh = lambda ms, col: {'meshes': list(ms), 'color': col}
    lbr_from.from_face3d_to_wireframe = lambda f: list(f.boundary_segments)
    lbr_from.from_mesh3d_to_wireframe = lambda m: list(m.faces)

    lbr_text = types.ModuleType('ladybug_rhino.text')
    lbr_text.text_objects = lambda text, plane, height, font='Arial', horizontal_alignment=0, vertical_alignment=5: {
        'text': text, 'plane': plane, 'height': height, 'font': font,
    }

    monkeypatch.setitem(sys.modules, 'ladybug_rhino', lbr_pkg)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.grasshopper', lbr_gh)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.config', lbr_cfg)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.togeometry', lbr_to)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.fromgeometry', lbr_from)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.text', lbr_text)

    class _DummyComp(object):
        pass

    class _DummyEnv(object):
        Component = _DummyComp()

    ns = {'ghenv': _DummyEnv()}
    ns.update(inputs)
    with open(full_path, 'r', encoding='utf-8') as fp:
        code = compile(fp.read(), full_path, 'exec')
    exec(code, ns)
    return ns


def test_runtime_smoke_key_components(monkeypatch, tmp_path):
    # 1. BF_Boundary_Condition -> ABLInletBC (Butterfly :: 0 :: Create)
    ns_bc = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Boundary_Condition.py'),
        {
            '_bc_type_': 'ABLInletBC',
            'velocity_': (1.0, 0.0, 0.0),
            'temperature_c_': 25.0,
            'heat_flux_': None,
            'pressure_': None,
            'roughness_z0_': 0.5,
            'no_slip_': None,
            'turb_intensity_': None,
            'ref_speed_': 6.0,
            'ref_height_': 10.0,
            'neighbor_region_': None,
            'htc_': None,
            'moisture_coupled_': None,
        },
        monkeypatch,
    )
    assert isinstance(ns_bc['bc'], ABLInletBC)
    assert ns_bc['bc'].reference_velocity == 6.0
    assert ns_bc['bc'].roughness_z0 == 0.5

    # 2. BF_Turbulence_Model -> RealizableKE (5 :: Recipes)
    ns_turb = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Turbulence_Model.py'),
        {'_model_': 'RealizableKE', '_wall_treatment_': 'atm_rough_wall', '_les_delta_': None},
        monkeypatch,
    )
    assert ns_turb['turbulence'].model_name == 'realizableKE'

    # 3. BF_Post_Probe_Grid preserves 1-element list unwrap fix (8 :: Post-Process)
    mesh = Mesh3D(
        [Point3D(0, 0, 1.5), Point3D(2, 0, 1.5), Point3D(2, 2, 1.5), Point3D(0, 2, 1.5)],
        [(0, 1, 2, 3)],
    )
    ns_probe = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Post_Probe_Grid.py'),
        {
            '_geo': [mesh],  # 1-element list delivered by Grasshopper list access
            '_name_': 'pedestrian_grid',
            '_fields_': ['U', 'p'],
            '_offset_': 0.0,
            '_interp_': 'cellPoint',
            '_use_centroids_': True,
        },
        monkeypatch,
    )
    assert ns_probe['probe_cloud'].identifier == 'pedestrian_grid'
    assert len(ns_probe['points']) == 1

    # 4. BF_Spatial_UTCI with NaN out-of-domain preservation & 1-element list MRT
    pr = ProbeResult(
        identifier='pedestrian',
        points=[Point3D(0, 0, 1.5), Point3D(5, 0, 1.5)],
        fields={
            'U': [[2.0, 0.0, 0.0], [float('nan'), float('nan'), float('nan')]],
            'T': [303.15, float('nan')],
            'w': [0.012, float('nan')],
        },
    )
    ns_utci = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Spatial_UTCI.py'),
        {
            '_probe_result': pr,
            '_mrt_c_': [45.0],
            '_rh_': 50.0,
            '_default_temp_c_': 25.0,
            '_wind_factor_': 1.5,
        },
        monkeypatch,
    )
    assert len(ns_utci['utci']) == 2
    assert isinstance(ns_utci['utci'][0], float)
    assert ns_utci['utci'][1] is None
    assert ns_utci['stress_category'][1] == 'OutOfDomain'

    # 5. BF_Load_Probe_Result with NaN-safe index preservation
    ns_load = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Load_Probe_Result.py'),
        {
            '_probe_result': pr,
            '_field_': 'U',
            '_nan_value_': None,
            '_build_vis_': False,
        },
        monkeypatch,
    )
    assert len(ns_load['points']) == 2
    assert pytest.approx(ns_load['values'][0], rel=1e-6) == 2.0
    assert ns_load['values'][1] is None

    # 5b. BF_Indoor_Comfort handles GH list-access empty/1-element/per-point MRT & RH
    ns_ic = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Indoor_Comfort.py'),
        {
            '_probe_result': pr,
            '_mrt_c_': [23.0, 24.0],
            '_rh_': [],
            '_default_temp_c_': 22.0,
            '_met_': 1.1,
            '_clo_': 0.7,
        },
        monkeypatch,
    )
    assert len(ns_ic['pmv']) == 2
    assert isinstance(ns_ic['pmv'][0], float)
    assert ns_ic['pmv'][1] is None

    # 6. BF_Run_OpenFOAM (7 :: Simulate)
    import butterfly_grasshopper.bridge as bridge_mod
    recorded_of_cmds = []

    def _fake_openfoam_cli(cli_args, **kw):
        recorded_of_cmds.append(list(cli_args))
        if cli_args[:2] == ['openfoam', 'write']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path)}}
        if cli_args[:2] == ['openfoam', 'mesh']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'passed': True, 'n_cells': 512}}
        return {
            'returncode': 0,
            'stdout': '',
            'stderr': '',
            'data': {'ok': True, 'final_residuals': {'U': 8e-5, 'p': 5e-5}},
        }

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _fake_openfoam_cli)
    face = Face3D([Point3D(0, 0, 0), Point3D(4, 0, 0), Point3D(4, 4, 0), Point3D(0, 4, 0)])
    outdoor_model = Model(
        'of_wind_demo',
        surfaces=[BoundarySurface('ground', face, WallBC())],
        solver_settings=OutdoorWindRecipe().to_solver_settings(),
    )
    ns_run_of = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Run_OpenFOAM.py'),
        {
            '_model': outdoor_model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_run_mesh_': True,
            '_stage_': True,
            '_write': True,
            'run_': True,
        },
        monkeypatch,
    )
    assert ns_run_of['ok'] is True
    assert ns_run_of['case_dir'] == str(tmp_path)
    assert json.loads(ns_run_of['residuals_json']) == {'U': 8e-5, 'p': 5e-5}
    assert [cmd[:2] for cmd in recorded_of_cmds] == [
        ['openfoam', 'write'],
        ['openfoam', 'mesh'],
        ['openfoam', 'run'],
    ]
    assert '--potential-init' in recorded_of_cmds[2]
    assert '--steady' in recorded_of_cmds[2]
    assert '--buoyant' not in recorded_of_cmds[2]

    # Verify _run_mesh_=False skips mesh and buoyant recipe passes --buoyant
    recorded_of_cmds.clear()
    buoyant_model = Model(
        'of_buoyant_demo',
        surfaces=[BoundarySurface('floor', face, WallBC())],
        solver_settings=IndoorBuoyancyRecipe().to_solver_settings(),
    )
    ns_run_buoy = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Run_OpenFOAM.py'),
        {
            '_model': buoyant_model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_run_mesh_': False,
            '_stage_': False,
            '_write': True,
            'run_': True,
        },
        monkeypatch,
    )
    assert ns_run_buoy['ok'] is True
    assert [cmd[:2] for cmd in recorded_of_cmds] == [['openfoam', 'write'], ['openfoam', 'run']]
    assert '--buoyant' in recorded_of_cmds[1]
    assert '--no-stage' in recorded_of_cmds[1]


def test_regression_verifier_five_fixes(monkeypatch, tmp_path):
    face = Face3D([Point3D(0, 0, 0), Point3D(4, 0, 0), Point3D(4, 4, 0), Point3D(0, 4, 0)])
    base_model = Model('umcf_gh_test', surfaces=[BoundarySurface('ground_grass', face, WallBC())])

    # 1a. BF_UMCF_Properties + BF_UMCF_Surface_Props + BF_UMCF_Vegetation + BF_Apply_HB_Radiance
    ns_props = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_UMCF_Properties.py'),
        {
            '_model': base_model,
            '_init_humidity_': 0.01,
            '_ref_temp_c_': 28.0,
            '_end_time_': 200,
            '_steady_': True,
            '_multi_region_': False,
            'epw_file_': None,
            '_n_procs_': 1,
        },
        monkeypatch,
    )
    m = ns_props['model']
    assert m.to_dict()['properties']['umcf']['initial_humidity_ratio'] == 0.01

    ns_surf = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_UMCF_Surface_Props.py'),
        {
            '_model': m,
            '_patches': ['ground_grass'],
            '_land_cover_': 'grass',
            '_name_': 'lawn',
            '_temp_c_': None,
            '_depth_': None,
            '_humidity_': None,
            '_grass_height_': 0.15,
            '_lai_': 2.5,
            '_moisture_': 0.6,
            '_soil_type_': None,
            '_solar_flux_': [],
            '_ham_model_': 'Soil',
        },
        monkeypatch,
    )
    m2 = ns_surf['model']
    d2 = m2.to_dict()
    assert d2['properties']['umcf']['grass']['grass_model'] == 'simpleGrass'
    assert 'lawn' in d2['properties']['umcf']['grass']['features']
    assert d2['surfaces'][0]['properties']['umcf']['land_cover'] == 'grass'
    assert d2['surfaces'][0]['properties']['umcf']['ham_material']['material_model'] == 'Soil'

    ns_veg = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_UMCF_Vegetation.py'),
        {
            '_model': m2,
            '_name_': 'park_trees',
            '_patches_': ['park_trees'],
            '_height_': 8.0,
            '_lai_': 4.0,
            '_lad_': 0.5,
            '_cd_': 0.25,
            '_moisture_': 0.75,
            '_kc_': 0.6,
            'canopy_geo_': face,
        },
        monkeypatch,
    )
    m3 = ns_veg['model']
    d3 = m3.to_dict()
    assert d3['properties']['umcf']['vegetation']['vegetation_model'] == 'simplifiedVegetation'
    assert 'park_trees' in d3['properties']['umcf']['vegetation']['features']
    assert len(m3.zones) == 1
    assert d3['zones'][0]['properties']['umcf']['leaf_area_density'] == 0.5

    ns_rad = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Apply_HB_Radiance.py'),
        {
            '_model': m3,
            '_res_file': {'ground_grass': 600.0},
            '_patches_': None,
            '_hoy_': 0,
            '_apply_umcf_': True,
        },
        monkeypatch,
    )
    m4 = ns_rad['model']
    d4 = m4.to_dict()
    assert d4['properties']['umcf']['solar_load']['solar_load_model'] == 'metadata'
    assert 'radiance_solar' in d4['properties']['umcf']['solar_load']['loads']
    assert d4['surfaces'][0]['properties']['umcf']['solar_flux_w_m2'] == 600.0

    # 2. BF_Check_WSL_Env recognizes umcf_available / libraries['liburbanMicroclimate.so']
    import butterfly_grasshopper.bridge as bridge_mod
    monkeypatch.setattr(
        bridge_mod,
        'run_butterfly_cli',
        lambda *a, **kw: {
            'returncode': 0,
            'stdout': '{}',
            'stderr': '',
            'data': {
                'openfoam_version': '13',
                'umcf_available': True,
                'libraries': {'liburbanMicroclimate.so': '/home/u/lib/liburbanMicroclimate.so'},
            },
        },
    )
    ns_env = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Check_WSL_Env.py'),
        {'_distro_': 'Ubuntu-24.04', '_bashrc_': '/opt/openfoam13/etc/bashrc', '_check': True},
        monkeypatch,
    )
    assert ns_env['has_umcf'] is True
    assert ns_env['openfoam_version'] == '13'

    # 3. BF_Apply_HB_Energy_SQL counts dict matched_surfaces properly
    fake_sql = tmp_path / 'eplusout.sql'
    fake_sql.write_text('', encoding='utf-8')

    def _fake_energy_cli(cli_args, **kw):
        rep_idx = cli_args.index('--report-file') + 1
        out_idx = cli_args.index('--output-file') + 1
        with open(cli_args[rep_idx], 'w', encoding='utf-8') as rfp:
            json.dump({'matched_surfaces': {'ground_grass': 298.15, 'wall_2': 300.0}}, rfp)
        with open(cli_args[out_idx], 'w', encoding='utf-8') as ofp:
            json.dump(base_model.to_dict(), ofp)
        return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': None}

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _fake_energy_cli)
    ns_sql = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Apply_HB_Energy_SQL.py'),
        {
            '_model': base_model,
            '_sql_file': str(fake_sql),
            '_hoy_': 4380,
            '_side_': 'inside',
            '_apply_airflow_': True,
            '_run': True,
        },
        monkeypatch,
    )
    assert ns_sql['matched'] == 2

    # 4. BF_Run_UMCF passes --calc-lai and --mesh-backend auto/none to `umcf run`
    recorded_umcf_cmds = []

    def _fake_umcf_cli(cli_args, **kw):
        recorded_umcf_cmds.append(list(cli_args))
        if cli_args[:2] == ['umcf', 'write']:
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path)}}
        return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'ok': True, 'final_residuals': {'U': 1e-5}}}

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _fake_umcf_cli)
    ns_umcf_run = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Run_UMCF.py'),
        {
            '_model': m4,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_run_mesh_': True,
            '_run_calc_lai_': True,
            '_stage_': True,
            '_write': True,
            'run_': True,
        },
        monkeypatch,
    )
    assert ns_umcf_run['ok'] is True
    assert len(recorded_umcf_cmds) == 2
    assert recorded_umcf_cmds[1][:2] == ['umcf', 'run']
    assert '--calc-lai' in recorded_umcf_cmds[1]
    mb_idx = recorded_umcf_cmds[1].index('--mesh-backend')
    assert recorded_umcf_cmds[1][mb_idx + 1] == 'auto'

    # _run_mesh_=False passes --mesh-backend none so pre-meshed cases are preserved
    recorded_umcf_cmds.clear()
    ns_umcf_nomesh = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Run_UMCF.py'),
        {
            '_model': m4,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_run_mesh_': False,
            '_run_calc_lai_': False,
            '_stage_': True,
            '_write': True,
            'run_': True,
        },
        monkeypatch,
    )
    assert ns_umcf_nomesh['ok'] is True
    mb_idx2 = recorded_umcf_cmds[1].index('--mesh-backend')
    assert recorded_umcf_cmds[1][mb_idx2 + 1] == 'none'

    # 5. BF_Run_Mesh dispatches openfoam/umcf/carbonfly write and handles cells payloads
    recorded_mesh_cmds = []

    def _fake_mesh_cli(cli_args, **kw):
        recorded_mesh_cmds.append(list(cli_args))
        if len(cli_args) >= 2 and cli_args[1] == 'write':
            return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': {'case_dir': str(tmp_path)}}
        return {
            'returncode': 0,
            'stdout': '',
            'stderr': '',
            'data': {
                'type': 'MeshQualityReport',
                'passed': True,
                'cells': 256,
                'faces': 800,
                'points': 400,
                'max_non_orthogonality': 12.5,
            },
        }

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _fake_mesh_cli)
    ns_mesh = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Run_Mesh.py'),
        {
            '_model': base_model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_stage_': True,
            '_write': True,
            'run_': True,
        },
        monkeypatch,
    )
    assert ns_mesh['passed'] is True
    assert ns_mesh['quality'].n_cells == 256
    assert recorded_mesh_cmds[0][:2] == ['openfoam', 'write']

    # UMCF model -> ['umcf', 'write', ...]
    recorded_mesh_cmds.clear()
    ns_mesh_umcf = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Run_Mesh.py'),
        {
            '_model': m4,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_stage_': True,
            '_write': True,
            'run_': False,
        },
        monkeypatch,
    )
    assert ns_mesh_umcf['case_dir'] == str(tmp_path)
    assert recorded_mesh_cmds[0][:2] == ['umcf', 'write']
    assert '--dialect' not in recorded_mesh_cmds[0]

    # Carbonfly model (Py3 & IronPython _raw_extensions) -> ['carbonfly', 'write', ...]
    cf_model = Model('cf_mesh_test', surfaces=[BoundarySurface('floor', face, WallBC())], study_type='indoor')
    cf_model.properties._raw_extensions['carbonfly'] = {'type': 'CarbonflyModelProperties'}
    recorded_mesh_cmds.clear()
    ns_mesh_cf = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Run_Mesh.py'),
        {
            '_model': cf_model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_stage_': True,
            '_write': True,
            'run_': False,
        },
        monkeypatch,
    )
    assert ns_mesh_cf['case_dir'] == str(tmp_path)
    assert recorded_mesh_cmds[0][:2] == ['carbonfly', 'write']
    assert '--dialect' not in recorded_mesh_cmds[0]


def test_carbonfly_indoor_gh_components_and_rhinoutil_coercion(monkeypatch):
    # 1. BF_Boundary_Condition: 8 / HumanRespirationBC, 9 / RecirculationBC, co2_ppm_ on VelocityInletBC
    base_bc_inputs = {
        'velocity_': (0.0, 1.0, 0.0),
        'temperature_c_': 34.0,
        'heat_flux_': 35.0,
        'pressure_': None,
        'roughness_z0_': None,
        'no_slip_': None,
        'turb_intensity_': 0.08,
        'ref_speed_': None,
        'ref_height_': None,
        'neighbor_region_': None,
        'htc_': None,
        'moisture_coupled_': None,
        'co2_ppm_': 39000.0,
        'breathing_rate_': 9.0,
        'pair_patch_': 'ac_return',
    }
    ns_resp = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Boundary_Condition.py'),
        dict(base_bc_inputs, _bc_type_='8'),
        monkeypatch,
    )
    assert isinstance(ns_resp['bc'], HumanRespirationBC)
    assert ns_resp['bc'].co2_ppm == 39000.0
    assert ns_resp['bc'].breathing_rate_l_min == 9.0

    ns_rec = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Boundary_Condition.py'),
        dict(base_bc_inputs, _bc_type_='9'),
        monkeypatch,
    )
    assert isinstance(ns_rec['bc'], RecirculationBC)
    assert ns_rec['bc'].pair_patch == 'ac_return'

    ns_vel = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Boundary_Condition.py'),
        dict(base_bc_inputs, _bc_type_='VelocityInletBC', co2_ppm_=420.0),
        monkeypatch,
    )
    assert isinstance(ns_vel['bc'], VelocityInletBC)
    assert ns_vel['bc'].co2_ppm == 420.0

    # 2. BF_HVAC_Inlet: recirc_supply, recirc_return, supply with co2_ppm_
    base_hvac = {
        '_velocity_': (0.0, 0.0, -1.0),
        'flow_rate_': 0.18,
        'area_': 0.12,
        '_supply_temp_c_': 18.0,
        '_turb_intensity_': 0.08,
        '_mixing_length_': 0.05,
        '_humidity_': None,
        '_gauge_pressure_': 0.0,
        'co2_ppm_': 420.0,
        'pair_patch_': 'split_return',
        'delta_temp_c_': -7.0,
    }
    ns_rs = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_HVAC_Inlet.py'),
        dict(base_hvac, _role_='recirc_supply'),
        monkeypatch,
    )
    assert isinstance(ns_rs['bc'], RecirculationBC)
    assert ns_rs['bc'].role == 'supply'
    assert ns_rs['bc'].pair_patch == 'split_return'
    assert ns_rs['bc'].delta_temp_k == -7.0

    ns_rr = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_HVAC_Inlet.py'),
        dict(base_hvac, _role_='recirc_return', pair_patch_='split_supply'),
        monkeypatch,
    )
    assert isinstance(ns_rr['bc'], RecirculationBC)
    assert ns_rr['bc'].role == 'return'

    # 3. BF_Indoor_Airflow_Recipe with _co2_transport_=True -> IndoorCO2Recipe
    ns_rec_co2 = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Indoor_Airflow_Recipe.py'),
        {
            '_buoyant_': True,
            '_ref_temp_c_': 22.0,
            '_buoyancy_model_': 'perfectGas',
            'turbulence_': None,
            '_end_time_': 500,
            '_non_ortho_': 1,
            '_dialect_': 'foundation_v13',
            '_n_procs_': 1,
            '_co2_transport_': True,
            '_ambient_co2_': 450.0,
        },
        monkeypatch,
    )
    assert isinstance(ns_rec_co2['recipe'], IndoorCO2Recipe)
    assert ns_rec_co2['solver_settings'].co2_transport is True
    assert ns_rec_co2['solver_settings'].ambient_co2_ppm == 450.0

    # 4. BF_Indoor_Comfort with CO2 field (EN 16798-1 I-IV + None preservation) & without CO2
    pr_co2 = ProbeResult(
        identifier='iaq_probe',
        points=[Point3D(1, 1, 1.2), Point3D(2, 1, 1.2), Point3D(99, 99, 99)],
        fields={
            'U': [[0.2, 0.0, 0.0], [0.1, 0.0, 0.0], [float('nan'), float('nan'), float('nan')]],
            'T': [295.15, 296.15, float('nan')],
            'CO2': [650.0, 2100.0, float('nan')],
        },
    )
    ns_ic_co2 = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Indoor_Comfort.py'),
        {
            '_probe_result': pr_co2,
            '_mrt_c_': [22.0],
            '_rh_': [50.0],
            '_default_temp_c_': 22.0,
            '_met_': 1.1,
            '_clo_': 0.7,
            '_outdoor_co2_': 420.0,
        },
        monkeypatch,
    )
    assert ns_ic_co2['co2_ppm'] == [650.0, 2100.0, None]
    assert ns_ic_co2['iaq_category'] == ['Category_I', 'Category_IV', None]

    pr_no_co2 = ProbeResult(
        identifier='no_co2_probe',
        points=[Point3D(1, 1, 1.2)],
        fields={'U': [[0.2, 0.0, 0.0]], 'T': [295.15]},
    )
    ns_ic_plain = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Indoor_Comfort.py'),
        {
            '_probe_result': pr_no_co2,
            '_mrt_c_': [22.0],
            '_rh_': [50.0],
            '_default_temp_c_': 22.0,
            '_met_': 1.1,
            '_clo_': 0.7,
            '_outdoor_co2_': 420.0,
        },
        monkeypatch,
    )
    assert ns_ic_plain['co2_ppm'] == []
    assert ns_ic_plain['iaq_category'] == []

    # 5. BF_BlockMesh_Settings, BF_SnappyHexMesh_Settings, BF_Cutting_Plane with rhinoutil coercion
    ns_bm = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_BlockMesh_Settings.py'),
        {
            '_min_pt': (0.0, 0.0, 0.0),
            '_max_pt': (5.0, 4.0, 3.0),
            '_cell_size_': 0.5,
            'n_cells_': None,
            '_grading_': None,
        },
        monkeypatch,
    )
    assert ns_bm['n_cells'] == [10, 8, 6]

    ns_shm = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_SnappyHexMesh_Settings.py'),
        {
            'block_mesh_': ns_bm['block_mesh'],
            'loc_in_mesh_': (2.5, 2.0, 1.5),
            '_castellated_': True,
            '_snap_': True,
            '_add_layers_': False,
            '_n_layers_': 3,
            '_expansion_': 1.2,
            '_feature_angle_': 150.0,
            '_cells_between_': 3,
            '_max_global_cells_': 100000,
            '_n_procs_': 1,
        },
        monkeypatch,
    )
    assert ns_shm['snappy_settings'].location_in_mesh == Point3D(2.5, 2.0, 1.5)

    ns_cp = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Cutting_Plane.py'),
        {
            '_kind_': 'cutting_plane',
            '_name_': 'breath_plane',
            '_origin_': (0.0, 0.0, 1.2),
            '_normal_': (0.0, 0.0, 1.0),
            'offsets_': None,
            '_iso_field_': None,
            '_iso_value_': None,
            'seed_points_': None,
            '_direction_': None,
            '_life_time_': None,
            '_fields_': ['U', 'T', 'CO2'],
        },
        monkeypatch,
    )
    assert 'CO2' in ns_cp['sampler'].fields


def test_bf_ham_set_component_room_face_model_and_schema(monkeypatch):
    """Verify BF HAM Set applies to Room/Face/Model, routes BF UMCF Properties, and passes strict schema."""
    from butterfly.room import Room
    from butterfly_schema.model import Model as SchemaModel

    # 1. Standalone preset mode (zero geometry wiring)
    ns_set = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_HAM_Set.py'),
        {
            'objs_': [],
            '_preset_': 'UrbanDistrict',
            'wall_mats_': [],
            'roof_mats_': [],
            'ground_mats_': [],
            'wall_albedo_': 0.35,
            'ground_albedo_': None,
            'emissivity_': None,
            'init_temp_': None,
            'indoor_temp_': 23.0,
            '_name_': 'MyDistrictSet',
        },
        monkeypatch,
    )
    hs = ns_set['ham_set']
    assert hs is not None
    assert ns_set['objs'] is None
    assert hs['identifier'] == 'MyDistrictSet'
    assert hs['wall_construction']['albedo'] == pytest.approx(0.35)
    assert hs['indoor_temp_k'] == pytest.approx(296.15)

    # 2. Apply directly to BF Room & BF Face without mutating originals
    room = Room.from_box('bldg_room', origin=(0, 0, 0), width=10, depth=10, height=12)
    gnd_face = BoundarySurface(
        'ground',
        Face3D([Point3D(-20, -20, 0), Point3D(30, -20, 0), Point3D(30, 30, 0), Point3D(-20, 30, 0)]),
        WallBC(),
        surface_type='Ground',
    )
    ns_apply = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_HAM_Set.py'),
        {
            'objs_': [room, gnd_face],
            '_preset_': 'TimberDistrict',
            'wall_mats_': [],
            'roof_mats_': [],
            'ground_mats_': [],
            'wall_albedo_': None,
            'ground_albedo_': 0.2,
            'emissivity_': None,
            'init_temp_': None,
            'indoor_temp_': 24.0,
            '_name_': None,
        },
        monkeypatch,
    )
    upd_room, upd_gnd = ns_apply['objs']
    assert upd_room is not room
    assert upd_gnd is not gnd_face
    assert room.to_dict()['properties'].get('umcf', {}).get('ham_set') is None
    assert upd_room.to_dict()['properties']['umcf']['ham_set']['identifier'] == 'TimberDistrict'
    assert upd_room.to_dict()['properties']['umcf']['indoor_temp_k'] == pytest.approx(297.15)
    assert upd_gnd.to_dict()['properties']['umcf']['ham_construction']['albedo'] == pytest.approx(0.2)

    # 3. Assemble Model and verify BF UMCF Properties auto-routes to bfUrbanHAM via Room/Face HAM or ham_set_
    model = Model.from_rooms_and_faces(
        identifier='gh_hamset_test',
        rooms=[upd_room],
        faces=[upd_gnd],
        study_type='umcf',
    )
    ns_umcf = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_UMCF_Properties.py'),
        {
            '_model': model,
            '_init_humidity_': None,
            '_ref_temp_c_': None,
            '_end_time_': 60,
            '_steady_': True,
            '_multi_region_': None,
            'epw_file_': None,
            '_n_procs_': 1,
            'features_': [],
            'weather_': None,
            'ham_regions_': [],
            'ham_set_': hs,
            '_solver_': 'auto',
            '_hours_': 1,
            '_max_step_': 30.0,
            'damping_': None,
            'fine_grid_': False,
        },
        monkeypatch,
    )
    out_model = ns_umcf['model']
    assert out_model.solver_settings.solver == 'bfUrbanHAM'
    out_dict = out_model.to_dict()
    assert out_dict['properties']['umcf']['ham_set']['identifier'] == 'MyDistrictSet'
    # Strict Pydantic v2 schema validation
    validated = SchemaModel.model_validate(out_dict)
    assert validated.properties.umcf.ham_set.identifier == 'MyDistrictSet'
    assert validated.zones[0].properties.umcf.ham_set.identifier == 'TimberDistrict'
    assert validated.surfaces[-1].properties.umcf.ham_construction.albedo == pytest.approx(0.2)


def test_hb_radiance_multi_ill_and_energy_sql_idle_passthrough(monkeypatch, tmp_path):
    """BF Apply HB Radiance handles HB Annual Irradiance .ill lists + headers; SQL passes through when idle."""
    from ladybug_geometry.geometry3d.face import Face3D
    from ladybug_geometry.geometry3d.pointvector import Point3D
    from butterfly.boundarycondition import WallBC
    from butterfly.face import Face
    from butterfly.model import Model

    f_gnd = Face(
        'ground',
        Face3D([Point3D(0, 0, 0), Point3D(4, 0, 0), Point3D(4, 4, 0), Point3D(0, 4, 0)]),
        WallBC(no_slip=True, solar_absorptance=0.7),
    )
    f_roof = Face(
        'pavilion_roof',
        Face3D([Point3D(0, 0, 3), Point3D(4, 0, 3), Point3D(4, 4, 3), Point3D(0, 4, 3)]),
        WallBC(no_slip=True, solar_absorptance=0.7),
    )
    mdl = Model('rad_multi_test', surfaces=[f_gnd, f_roof], study_type='umcf')

    # 1. Empty list passes through model cleanly
    ns_empty = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Apply_HB_Radiance.py'),
        {'_model': mdl, '_res_file': [], '_patches_': [], '_hoy_': 1, '_apply_umcf_': True},
        monkeypatch,
    )
    assert ns_empty['model'] is not None
    assert ns_empty['model'] is not mdl

    # 2. Multi-file HB Annual Irradiance output with #?RADIANCE header + sun-up-hours.txt
    ill_gnd = tmp_path / 'ground_ExteriorFaces.ill'
    ill_gnd.write_text('#?RADIANCE\nNROWS=2\nNCOLS=2\nFORMAT=ascii\n\n500.0 800.0\n600.0 900.0\n', encoding='utf-8')
    ill_roof = tmp_path / 'pavilion_roof_ExteriorFaces.ill'
    ill_roof.write_text('700.0 950.0\n720.0 970.0\n', encoding='utf-8')
    sun_up = tmp_path / 'sun-up-hours.txt'
    sun_up.write_text('12.5\n13.5\n', encoding='utf-8')

    ns_multi = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Apply_HB_Radiance.py'),
        {
            '_model': mdl,
            '_res_file': [str(ill_gnd), str(ill_roof), str(sun_up)],
            '_patches_': ['ground', 'pavilion_roof'],
            '_hoy_': 1,
            '_apply_umcf_': True,
        },
        monkeypatch,
    )
    m_rad = ns_multi['model']
    by_id = {s.identifier: s for s in m_rad.surfaces}
    assert by_id['ground'].boundary_condition.heat_flux_w_m2 == pytest.approx(0.7 * 850.0, rel=1e-4)
    assert by_id['pavilion_roof'].boundary_condition.heat_flux_w_m2 == pytest.approx(0.7 * 960.0, rel=1e-4)

    # 3. BF Apply HB Energy SQL passes through duplicate model when _run = False
    ns_sql_idle = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Apply_HB_Energy_SQL.py'),
        {'_model': mdl, '_sql_file': None, '_hoy_': 4839, '_side_': 'inside', '_apply_airflow_': False, '_run': False},
        monkeypatch,
    )
    assert ns_sql_idle['model'] is not None
    assert ns_sql_idle['model'] is not mdl
    assert ns_sql_idle['matched'] == 0
