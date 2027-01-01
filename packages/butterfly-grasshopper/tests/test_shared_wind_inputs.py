# coding: utf-8
"""Component-level and unit tests for shared wind-environment inputs (`wind_`).

Covers:
    1. Port preservation & IronPython 2.7 AST compliance for windutil + 3 Butterfly wind components.
    2. End-to-end consistency from BF Outdoor Wind Recipe.recipe -> BF Wind Tunnel.wind_
       (rectangular & cylindrical, cardinal & oblique wind directions, non-default height/z0)
       and BF Wind Rose.wind_.
    3. Lossless preservation of extended BF ABL Inlet.bc (ABLInletBC) parameters
       (temperature_k, c1, c2, ground_z, humidity_ratio, co2_ppm, flow_direction) on
       BF Wind Tunnel, plus non-silent handling on BF Wind Rose.
    4. Strict non-silent conflict detection between wind_ and legacy scalar ports, plus
       clear rejection of SolverSettings wired to wind_.
    5. Backward compatibility with legacy scalar inputs and old canvases lacking `wind_`.
"""
import ast
import io
import os
import sys
import types
from contextlib import redirect_stdout

import pytest
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.plane import Plane
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
from ladybug_geometry.geometry3d.polyface import Polyface3D

from butterfly.boundarycondition import ABLInletBC, PressureOutletBC, SymmetryBC, WallBC
from butterfly.face import Face
from butterfly.mesh import WindTunnelBuilder, wind_direction_to_flow_vector
from butterfly.model import Model
from butterfly.room import Room
from butterfly.solver import OutdoorWindRecipe, SolverSettings
from butterfly_schema.model import Model as SchemaModel
from butterfly_schema.umcf import WindRoseSettings as SchemaWindRoseSettings

import butterfly_grasshopper
from butterfly_grasshopper.manifest import parse_component_file
from butterfly_grasshopper.windutil import (
    angles_match,
    flow_vector_to_wind_direction_deg,
    resolve_wind_rose_inputs,
    resolve_wind_tunnel_inputs,
)


def _exec_gh_component(rel_path, inputs, monkeypatch, required_ok=True):
    """Execute a real Grasshopper component script under mocked ghenv / ladybug_rhino."""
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

    lbr_to = types.ModuleType('ladybug_rhino.togeometry')
    lbr_to.to_vector3d = lambda v: v
    lbr_to.to_point3d = lambda p: p

    lbr_from = types.ModuleType('ladybug_rhino.fromgeometry')
    lbr_from.from_point3d = lambda p: p
    lbr_from.from_vector3d = lambda v: v

    monkeypatch.setitem(sys.modules, 'ladybug_rhino', lbr_pkg)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.grasshopper', lbr_gh)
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


def _sample_building_room(origin=(0.0, 0.0, 0.0), w=10.0, d=10.0, h=12.0, name='tower_a'):
    base_plane = Plane(Vector3D(0.0, 0.0, 1.0), Point3D(*origin), Vector3D(1.0, 0.0, 0.0))
    pf = Polyface3D.from_box(w, d, h, base_plane)
    return Room.from_polyface3d(name, pf)


def _outer_faces_by_id(faces, n_target=6):
    outer = faces[n_target:]
    return {f.identifier: f for f in outer}


# ---------------------------------------------------------------------------
# 1. Static port order, docstring contract, and IronPython 2.7 AST guard
# ---------------------------------------------------------------------------


def test_ports_preserved_and_wind_appended_at_end_with_clear_help():
    pkg_dir = os.path.dirname(os.path.abspath(butterfly_grasshopper.__file__))

    recipe_meta = parse_component_file(
        os.path.join(pkg_dir, 'bf_foam', 'src', 'BF_Outdoor_Wind_Recipe.py')
    )
    assert [i['name'] for i in recipe_meta['Inputs']] == [
        '_wind_speed_', '_wind_dir_', '_ref_height_', '_z0_',
        'turbulence_', '_end_time_', '_potential_init_', '_dialect_', '_n_procs_',
        'model_', '_folder_', '_write_', 'run_', 'momentum_relaxation_',
    ]
    assert [o['name'] for o in recipe_meta['Outputs']] == [
        'report', 'solver_settings', 'recipe', 'model', 'case_dir', 'solution',
    ]
    ss_desc = recipe_meta['Outputs'][1]['description'].lower()
    rc_desc = recipe_meta['Outputs'][2]['description'].lower()
    assert 'solver' in ss_desc and 'does not' in ss_desc
    assert 'bf wind tunnel' in rc_desc and 'wind_' in rc_desc

    wt_meta = parse_component_file(
        os.path.join(pkg_dir, 'bf_foam', 'src', 'BF_Wind_Tunnel.py')
    )
    assert [i['name'] for i in wt_meta['Inputs']] == [
        '_faces', '_wind_speed_', '_wind_dir_', '_ref_height_', '_z0_',
        '_cylindrical_', '_n_sectors_', '_cell_size_', '_max_blockage_', 'wind_',
    ]
    assert wt_meta['Inputs'][-1]['kind'] == 'optional'
    assert wt_meta['Inputs'][-1]['required'] is False
    assert [o['name'] for o in wt_meta['Outputs']] == [
        'report', 'faces', 'block_mesh', 'loc_in_mesh', 'blockage',
    ]

    wr_meta = parse_component_file(
        os.path.join(pkg_dir, 'bf_foam', 'src', 'BF_Wind_Rose.py')
    )
    assert [i['name'] for i in wr_meta['Inputs']] == [
        'model_', 'epw_file_', '_n_directions_', 'directions_',
        '_ref_speed_', '_ref_height_', '_z0_', '_cylindrical_', '_criteria_', 'wind_',
    ]
    assert wr_meta['Inputs'][-1]['kind'] == 'optional'
    assert wr_meta['Inputs'][-1]['required'] is False
    assert [o['name'] for o in wr_meta['Outputs']] == [
        'report', 'model', 'directions', 'frequencies', 'wind_rose',
    ]


def test_windutil_ironpython27_ast_and_absolute_import():
    from test_components_ast_and_conventions import assert_ironpython27_dual_compatible

    pkg_dir = os.path.dirname(os.path.abspath(butterfly_grasshopper.__file__))
    windutil_path = os.path.join(pkg_dir, 'windutil.py')
    with open(windutil_path, 'r', encoding='utf-8') as fp:
        src = fp.read()

    assert_ironpython27_dual_compatible(
        windutil_path,
        src,
        forbid_bare_isinstance_str=True,
        forbid_bare_open=True,
    )
    tree = ast.parse(src, filename=windutil_path)
    has_abs = any(
        isinstance(node, ast.ImportFrom)
        and node.module == '__future__'
        and any(a.name == 'absolute_import' for a in node.names)
        for node in tree.body
    )
    assert has_abs, 'windutil.py must declare from __future__ import absolute_import'

    py3_math = {'inf', 'nan', 'isfinite', 'isclose', 'tau', 'prod', 'dist'}
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == 'math':
            assert node.attr not in py3_math, 'windutil.py uses Py3-only math.{}'.format(node.attr)


# ---------------------------------------------------------------------------
# 2. windutil math & validation unit tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize('deg', [0.0, 30.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0, 359.5])
def test_flow_vector_wind_direction_roundtrip(deg):
    vec = wind_direction_to_flow_vector(deg)
    recovered = flow_vector_to_wind_direction_deg(vec)
    assert angles_match(recovered, deg, tol=1e-6)
    re_vec = wind_direction_to_flow_vector(recovered)
    assert pytest.approx(re_vec.x, abs=1e-9) == vec.x
    assert pytest.approx(re_vec.y, abs=1e-9) == vec.y
    assert pytest.approx(re_vec.z, abs=1e-9) == 0.0


def test_windutil_angle_matching_and_invalid_values():
    assert angles_match(0.0, 360.0)
    assert angles_match(-90.0, 270.0)
    assert angles_match(359.99999, 0.0)
    assert not angles_match(90.0, 270.0)

    with pytest.raises(TypeError):
        resolve_wind_tunnel_inputs(wind_speed=True)
    with pytest.raises(ValueError):
        resolve_wind_tunnel_inputs(wind_speed=float('nan'))
    with pytest.raises(ValueError):
        resolve_wind_tunnel_inputs(wind_dir=float('inf'))
    with pytest.raises(ValueError):
        resolve_wind_rose_inputs(ref_speed=0.0)
    with pytest.raises(ValueError):
        resolve_wind_rose_inputs(z0=-0.1)


# ---------------------------------------------------------------------------
# 3. BF Outdoor Wind Recipe -> BF Wind Tunnel & BF Wind Rose consistency
# ---------------------------------------------------------------------------


def test_recipe_drives_rectangular_wind_tunnel_geometry_abl_and_ground(monkeypatch):
    # Non-default speed, oblique direction (135 deg SE -> NW), ref height (18 m), z0 (0.5 m)
    ns_rec = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Outdoor_Wind_Recipe.py'),
        {
            '_wind_speed_': 8.5,
            '_wind_dir_': 135.0,
            '_ref_height_': 18.0,
            '_z0_': 0.5,
            'turbulence_': None,
            '_end_time_': 800,
            '_potential_init_': True,
            '_dialect_': 'foundation_v13',
            '_n_procs_': 4,
        },
        monkeypatch,
    )
    recipe = ns_rec['recipe']
    solver_settings = ns_rec['solver_settings']
    assert isinstance(recipe, OutdoorWindRecipe)
    assert isinstance(solver_settings, SolverSettings)
    assert 'solver_settings' in ns_rec['_report']
    assert 'BF Wind Tunnel.wind_' in ns_rec['_report']

    # Also test elevated ground at z = 10.0 m (building z in [10, 22])
    bldg = _sample_building_room(origin=(0.0, 0.0, 10.0), w=10.0, d=10.0, h=12.0)

    ns_wt_recipe = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Tunnel.py'),
        {
            '_faces': [bldg],
            '_wind_speed_': None,
            '_wind_dir_': None,
            '_ref_height_': None,
            '_z0_': None,
            '_cylindrical_': False,
            '_n_sectors_': 12,
            '_cell_size_': 4.0,
            '_max_blockage_': 0.03,
            'wind_': recipe,
        },
        monkeypatch,
    )
    assert ns_wt_recipe['_warnings'] == []
    assert 'OutdoorWindRecipe' in ns_wt_recipe['_report']

    # Compare directly against WindTunnelBuilder constructed with the exact recipe parameters
    ref_builder = WindTunnelBuilder(
        surfaces=bldg.boundary_surfaces,
        wind_speed=8.5,
        wind_direction_deg=135.0,
        reference_height=18.0,
        roughness_z0=0.5,
        max_blockage_ratio=0.03,
        cell_size=4.0,
    )
    ref_dom = ref_builder.build_rectangular_domain()
    assert ns_wt_recipe['block_mesh'].min_point == ref_dom['block_mesh'].min_point
    assert ns_wt_recipe['block_mesh'].max_point == ref_dom['block_mesh'].max_point
    assert ns_wt_recipe['loc_in_mesh'] == ref_dom['location_in_mesh']
    assert pytest.approx(ns_wt_recipe['blockage'], rel=1e-9) == ref_dom['blockage_ratio']

    # Verify geometry orientation: 135 deg SE wind blows (-X, +Y), so xmax/ymin are upwind (5H)
    # and xmin/ymax are downwind (15H).
    bm_min = ns_wt_recipe['block_mesh'].min_point
    bm_max = ns_wt_recipe['block_mesh'].max_point
    assert (0.0 - bm_min.x) > (bm_max.x - 10.0)  # downwind -X > upwind +X
    assert (bm_max.y - 10.0) > (0.0 - bm_min.y)  # downwind +Y > upwind -Y
    assert pytest.approx(bm_min.z, abs=1e-9) == 10.0  # elevated ground datum

    outer = _outer_faces_by_id(ns_wt_recipe['faces'], n_target=6)
    assert set(outer.keys()) == {
        'outlet_xmin', 'inlet_xmax', 'inlet_ymin', 'outlet_ymax', 'ground', 'top',
    }
    exp_flow = wind_direction_to_flow_vector(135.0)
    for inlet_name in ('inlet_xmax', 'inlet_ymin'):
        bc = outer[inlet_name].boundary_condition
        assert isinstance(bc, ABLInletBC)
        assert pytest.approx(bc.reference_velocity, rel=1e-9) == 8.5
        assert pytest.approx(bc.reference_height, rel=1e-9) == 18.0
        assert pytest.approx(bc.roughness_z0, rel=1e-9) == 0.5
        assert pytest.approx(bc.ground_z, abs=1e-9) == 10.0
        assert pytest.approx(bc.flow_direction.x, abs=1e-9) == exp_flow.x
        assert pytest.approx(bc.flow_direction.y, abs=1e-9) == exp_flow.y

    assert isinstance(outer['ground'].boundary_condition, WallBC)
    assert pytest.approx(outer['ground'].boundary_condition.roughness_z0, rel=1e-9) == 0.5
    assert isinstance(outer['top'].boundary_condition, SymmetryBC)


def test_recipe_non_default_north_wind_reorients_tunnel_vs_default_west(monkeypatch):
    bldg = _sample_building_room(origin=(0.0, 0.0, 0.0), w=10.0, d=10.0, h=10.0)
    north_recipe = OutdoorWindRecipe(
        wind_speed=6.5,
        wind_direction_deg=0.0,  # North wind blowing South (-Y)
        reference_height=15.0,
        roughness_z0=0.3,
    )
    ns_north = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Tunnel.py'),
        {
            '_faces': [bldg],
            '_wind_speed_': None,
            '_wind_dir_': None,
            '_ref_height_': None,
            '_z0_': None,
            '_cylindrical_': False,
            '_n_sectors_': 12,
            '_cell_size_': None,
            '_max_blockage_': 0.03,
            'wind_': north_recipe,
        },
        monkeypatch,
    )
    assert ns_north['_warnings'] == []
    outer_n = _outer_faces_by_id(ns_north['faces'], n_target=6)
    assert set(outer_n.keys()) == {
        'side_xmin', 'side_xmax', 'outlet_ymin', 'inlet_ymax', 'ground', 'top',
    }
    # Downwind is -Y (15H = 150m), upwind is +Y (5H = 50m)
    assert pytest.approx(0.0 - ns_north['block_mesh'].min_point.y, abs=1e-6) == 150.0
    assert pytest.approx(ns_north['block_mesh'].max_point.y - 10.0, abs=1e-6) == 50.0
    inlet_bc = outer_n['inlet_ymax'].boundary_condition
    assert isinstance(inlet_bc, ABLInletBC)
    assert pytest.approx(inlet_bc.flow_direction.x, abs=1e-9) == 0.0
    assert pytest.approx(inlet_bc.flow_direction.y, abs=1e-9) == -1.0
    assert pytest.approx(inlet_bc.reference_velocity, rel=1e-9) == 6.5
    assert pytest.approx(inlet_bc.reference_height, rel=1e-9) == 15.0
    assert pytest.approx(inlet_bc.roughness_z0, rel=1e-9) == 0.3
    assert pytest.approx(outer_n['ground'].boundary_condition.roughness_z0, rel=1e-9) == 0.3


def test_recipe_drives_cylindrical_wind_tunnel_and_wind_rose_together(monkeypatch):
    recipe = OutdoorWindRecipe(
        wind_speed=7.2,
        wind_direction_deg=90.0,  # East wind blowing West (-X)
        reference_height=20.0,
        roughness_z0=0.45,
    )
    bldg = _sample_building_room(origin=(0.0, 0.0, 0.0), w=8.0, d=8.0, h=10.0)

    # 1. Cylindrical BF Wind Tunnel driven by recipe
    ns_cyl = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Tunnel.py'),
        {
            '_faces': [bldg],
            '_wind_speed_': None,
            '_wind_dir_': None,
            '_ref_height_': None,
            '_z0_': None,
            '_cylindrical_': True,
            '_n_sectors_': 8,
            '_cell_size_': None,
            '_max_blockage_': 0.03,
            'wind_': recipe,
        },
        monkeypatch,
    )
    assert ns_cyl['_warnings'] == []
    assert ns_cyl['blockage'] is None
    outer = _outer_faces_by_id(ns_cyl['faces'], n_target=6)
    inlet_sectors = [f for f in outer.values() if isinstance(f.boundary_condition, ABLInletBC)]
    assert len(inlet_sectors) == 4
    exp_flow = wind_direction_to_flow_vector(90.0)
    for sec in inlet_sectors:
        bc = sec.boundary_condition
        assert pytest.approx(bc.reference_velocity, rel=1e-9) == 7.2
        assert pytest.approx(bc.reference_height, rel=1e-9) == 20.0
        assert pytest.approx(bc.roughness_z0, rel=1e-9) == 0.45
        assert pytest.approx(bc.flow_direction.x, abs=1e-9) == exp_flow.x
        assert pytest.approx(bc.flow_direction.y, abs=1e-9) == exp_flow.y
    assert pytest.approx(outer['ground'].boundary_condition.roughness_z0, rel=1e-9) == 0.45

    # 2. BF Wind Rose inheriting (Uref, Zref, z0) from the SAME recipe
    base_model = Model('wind_rose_shared', surfaces=ns_cyl['faces'])
    ns_wr = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Rose.py'),
        {
            'model_': base_model,
            'epw_file_': None,
            '_n_directions_': 8,
            'directions_': [],
            '_ref_speed_': None,
            '_ref_height_': None,
            '_z0_': None,
            '_cylindrical_': True,
            '_criteria_': 'lawson_lddc',
            'wind_': recipe,
        },
        monkeypatch,
    )
    assert ns_wr['_warnings'] == []
    wr = ns_wr['wind_rose']
    assert wr['reference_velocity'] == pytest.approx(7.2)
    assert wr['reference_height'] == pytest.approx(20.0)
    assert wr['roughness_z0'] == pytest.approx(0.45)
    assert len(wr['directions_deg']) == 8  # directions remain wind-rose controlled
    assert ns_wr['model'] is not base_model
    SchemaWindRoseSettings.model_validate(wr)
    SchemaModel.model_validate(ns_wr['model'].to_dict())


# ---------------------------------------------------------------------------
# 4. BF ABL Inlet.bc (ABLInletBC) support & lossless extended parameter preservation
# ---------------------------------------------------------------------------


def test_abl_inlet_bc_drives_wind_tunnel_preserving_all_extended_parameters(monkeypatch):
    ns_abl = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_ABL_Inlet.py'),
        {
            '_wind_speed_': 9.2,
            '_wind_dir_': 45.0,  # NE wind blowing SW (-0.707, -0.707, 0)
            '_ref_height_': 22.0,
            '_z0_': 0.65,
            '_ground_z_': 1.5,
            '_temp_c_': 32.0,
            '_humidity_': 0.013,
            '_c1_': 0.05,
            '_c2_': 0.85,
        },
        monkeypatch,
    )
    abl_bc = ns_abl['bc']
    abl_bc.co2_ppm = 480.0
    abl_bc.lock()  # Must not mutate upstream locked BC!

    bldg = _sample_building_room(origin=(0.0, 0.0, 0.0), w=10.0, d=10.0, h=12.0)

    # Rectangular domain
    ns_wt = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Tunnel.py'),
        {
            '_faces': [bldg],
            '_wind_speed_': None,
            '_wind_dir_': None,
            '_ref_height_': None,
            '_z0_': None,
            '_cylindrical_': False,
            '_n_sectors_': 12,
            '_cell_size_': None,
            '_max_blockage_': 0.03,
            'wind_': abl_bc,
        },
        monkeypatch,
    )
    assert ns_wt['_warnings'] == []
    assert 'ABLInletBC' in ns_wt['_report']
    assert 'temperature_k=305.15 K' in ns_wt['_report']
    assert 'c1=0.05' in ns_wt['_report']

    outer = _outer_faces_by_id(ns_wt['faces'], n_target=6)
    # NE wind (45 deg) blows SW (-X, -Y): xmax & ymax are inlets; xmin & ymin are outlets
    assert set(outer.keys()) == {
        'outlet_xmin', 'inlet_xmax', 'outlet_ymin', 'inlet_ymax', 'ground', 'top',
    }
    inlet_x_bc = outer['inlet_xmax'].boundary_condition
    inlet_y_bc = outer['inlet_ymax'].boundary_condition
    assert inlet_x_bc is not abl_bc
    assert inlet_y_bc is not abl_bc
    assert inlet_x_bc is not inlet_y_bc  # independent duplicates per patch

    for ibc in (inlet_x_bc, inlet_y_bc):
        assert isinstance(ibc, ABLInletBC)
        assert ibc == abl_bc
        assert pytest.approx(ibc.reference_velocity, rel=1e-9) == 9.2
        assert pytest.approx(ibc.reference_height, rel=1e-9) == 22.0
        assert pytest.approx(ibc.roughness_z0, rel=1e-9) == 0.65
        assert pytest.approx(ibc.ground_z, abs=1e-9) == 1.5
        assert pytest.approx(ibc.temperature_k, abs=1e-6) == 305.15
        assert pytest.approx(ibc.c1, abs=1e-9) == 0.05
        assert pytest.approx(ibc.c2, abs=1e-9) == 0.85
        assert pytest.approx(ibc.humidity_ratio, abs=1e-9) == 0.013
        assert pytest.approx(ibc.co2_ppm, abs=1e-9) == 480.0

    # Outlets inherit ambient temperature/humidity/CO2 for consistent backflow
    for out_name in ('outlet_xmin', 'outlet_ymin'):
        obc = outer[out_name].boundary_condition
        assert isinstance(obc, PressureOutletBC)
        assert pytest.approx(obc.temperature_k, abs=1e-6) == 305.15
        assert pytest.approx(obc.humidity_ratio, abs=1e-9) == 0.013
        assert pytest.approx(obc.co2_ppm, abs=1e-9) == 480.0

    # Ground wall roughness matches z0
    assert pytest.approx(outer['ground'].boundary_condition.roughness_z0, rel=1e-9) == 0.65

    # Cylindrical domain also preserves all extended ABLInletBC fields
    ns_cyl = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Tunnel.py'),
        {
            '_faces': [bldg],
            '_wind_speed_': None,
            '_wind_dir_': None,
            '_ref_height_': None,
            '_z0_': None,
            '_cylindrical_': True,
            '_n_sectors_': 8,
            '_cell_size_': None,
            '_max_blockage_': 0.03,
            'wind_': abl_bc,
        },
        monkeypatch,
    )
    assert ns_cyl['_warnings'] == []
    cyl_outer = _outer_faces_by_id(ns_cyl['faces'], n_target=6)
    cyl_inlets = [f.boundary_condition for f in cyl_outer.values() if isinstance(f.boundary_condition, ABLInletBC)]
    assert len(cyl_inlets) >= 3
    for ibc in cyl_inlets:
        assert ibc == abl_bc
        assert ibc is not abl_bc

    # Vector-driven BF ABL Inlet (flow +Y => South wind 180 deg) aligns rectangular tunnel to +Y
    ns_abl_vec = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_ABL_Inlet.py'),
        {
            '_wind_speed_': 6.8,
            '_wind_dir_': Vector3D(0.0, 2.0, 0.0),
            '_ref_height_': 14.0,
            '_z0_': 0.3,
            '_ground_z_': 0.0,
            '_temp_c_': 26.0,
            '_humidity_': None,
            '_c1_': 0.02,
            '_c2_': 0.95,
        },
        monkeypatch,
    )
    ns_wt_vec = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Tunnel.py'),
        {
            '_faces': [bldg],
            '_wind_speed_': None,
            '_wind_dir_': None,
            '_ref_height_': None,
            '_z0_': None,
            '_cylindrical_': False,
            '_n_sectors_': 12,
            '_cell_size_': None,
            '_max_blockage_': 0.03,
            'wind_': ns_abl_vec['bc'],
        },
        monkeypatch,
    )
    assert ns_wt_vec['_warnings'] == []
    vec_outer = _outer_faces_by_id(ns_wt_vec['faces'], n_target=6)
    assert set(vec_outer.keys()) == {
        'side_xmin', 'side_xmax', 'inlet_ymin', 'outlet_ymax', 'ground', 'top',
    }
    assert vec_outer['inlet_ymin'].boundary_condition == ns_abl_vec['bc']

    # Full pipeline schema validation: recipe.solver_settings + wind-tunnel faces -> Model
    schema_model = Model(
        'shared_abl_pipeline',
        surfaces=ns_wt['faces'],
        solver_settings=OutdoorWindRecipe(wind_speed=9.2, wind_direction_deg=45.0).to_solver_settings(),
        study_type='outdoor',
    )
    SchemaModel.model_validate(schema_model.to_dict())


def test_abl_inlet_bc_on_wind_rose_warns_when_extended_fields_cannot_be_stored(monkeypatch):
    # Custom extended ABL fields -> BF Wind Rose inherits Uref/Zref/z0 and warns transparently
    ext_abl = ABLInletBC(
        reference_velocity=6.0,
        reference_height=12.0,
        roughness_z0=0.35,
        temperature_k=303.15,
        c1=0.04,
        c2=0.9,
        humidity_ratio=0.011,
    )
    ns_wr_ext = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Rose.py'),
        {
            'model_': None,
            'epw_file_': None,
            '_n_directions_': 12,
            'directions_': [],
            '_ref_speed_': None,
            '_ref_height_': None,
            '_z0_': None,
            '_cylindrical_': True,
            '_criteria_': 'lawson_lddc',
            'wind_': ext_abl,
        },
        monkeypatch,
    )
    assert ns_wr_ext['wind_rose']['reference_velocity'] == pytest.approx(6.0)
    assert ns_wr_ext['wind_rose']['reference_height'] == pytest.approx(12.0)
    assert ns_wr_ext['wind_rose']['roughness_z0'] == pytest.approx(0.35)
    SchemaWindRoseSettings.model_validate(ns_wr_ext['wind_rose'])
    assert len(ns_wr_ext['_warnings']) == 1
    assert 'extended ABLInletBC' in ns_wr_ext['_warnings'][0]
    assert 'temperature_k=303.15 K' in ns_wr_ext['_report']

    # Default extended ABL fields -> zero warnings
    plain_abl = ABLInletBC(
        reference_velocity=6.0,
        reference_height=12.0,
        roughness_z0=0.35,
    )
    ns_wr_plain = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Rose.py'),
        {
            'model_': None,
            'epw_file_': None,
            '_n_directions_': 12,
            'directions_': [],
            '_ref_speed_': None,
            '_ref_height_': None,
            '_z0_': None,
            '_cylindrical_': True,
            '_criteria_': 'lawson_lddc',
            'wind_': plain_abl,
        },
        monkeypatch,
    )
    assert ns_wr_plain['_warnings'] == []
    assert ns_wr_plain['wind_rose']['reference_velocity'] == pytest.approx(6.0)


def test_abl_inlet_bc_non_horizontal_flow_rejected_explicitly(monkeypatch):
    tilted_abl = ABLInletBC(
        reference_velocity=5.0,
        flow_direction=Vector3D(1.0, 0.0, 0.5),
    )
    bldg = _sample_building_room()
    ns = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Tunnel.py'),
        {
            '_faces': [bldg],
            '_wind_speed_': None,
            '_wind_dir_': None,
            '_ref_height_': None,
            '_z0_': None,
            '_cylindrical_': False,
            '_n_sectors_': 12,
            '_cell_size_': None,
            '_max_blockage_': 0.03,
            'wind_': tilted_abl,
        },
        monkeypatch,
    )
    assert len(ns['_warnings']) == 1
    assert 'non-zero vertical Z' in ns['_report']
    assert ns['faces'] == []
    assert ns['block_mesh'] is None


# ---------------------------------------------------------------------------
# 5. Non-silent conflict detection & wrong-object rejection
# ---------------------------------------------------------------------------


def test_wind_tunnel_rejects_conflicting_scalar_inputs_and_never_silent(monkeypatch):
    recipe = OutdoorWindRecipe(
        wind_speed=8.0,
        wind_direction_deg=135.0,
        reference_height=15.0,
        roughness_z0=0.4,
    )
    bldg = _sample_building_room()

    # Single conflict (_wind_dir_)
    ns_dir_conflict = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Tunnel.py'),
        {
            '_faces': [bldg],
            '_wind_speed_': None,
            '_wind_dir_': 270.0,  # conflicts with 135.0!
            '_ref_height_': None,
            '_z0_': None,
            '_cylindrical_': False,
            '_n_sectors_': 12,
            '_cell_size_': None,
            '_max_blockage_': 0.03,
            'wind_': recipe,
        },
        monkeypatch,
    )
    assert len(ns_dir_conflict['_warnings']) == 1
    assert '_wind_dir_' in ns_dir_conflict['_warnings'][0]
    assert 'Conflicting wind inputs' in ns_dir_conflict['_report']
    assert ns_dir_conflict['faces'] == []
    assert ns_dir_conflict['block_mesh'] is None
    assert ns_dir_conflict['loc_in_mesh'] is None
    assert ns_dir_conflict['blockage'] is None

    # Multiple simultaneous conflicts (_wind_speed_, _ref_height_, _z0_)
    ns_multi = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Tunnel.py'),
        {
            '_faces': [bldg],
            '_wind_speed_': 3.0,
            '_wind_dir_': 135.0,  # matches
            '_ref_height_': 10.0,
            '_z0_': 0.1,
            '_cylindrical_': False,
            '_n_sectors_': 12,
            '_cell_size_': None,
            '_max_blockage_': 0.03,
            'wind_': recipe,
        },
        monkeypatch,
    )
    assert len(ns_multi['_warnings']) == 1
    for port in ('_wind_speed_', '_ref_height_', '_z0_'):
        assert port in ns_multi['_warnings'][0]
        assert port in ns_multi['_report']
    assert '_wind_dir_' not in ns_multi['_warnings'][0]
    assert ns_multi['faces'] == []

    # Matching scalars (including modular equivalent angle -225 deg == 135 deg) succeed cleanly
    ns_match = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Tunnel.py'),
        {
            '_faces': [bldg],
            '_wind_speed_': 8.0,
            '_wind_dir_': -225.0,  # equivalent to 135.0 deg mod 360
            '_ref_height_': 15.0,
            '_z0_': 0.4,
            '_cylindrical_': False,
            '_n_sectors_': 12,
            '_cell_size_': None,
            '_max_blockage_': 0.03,
            'wind_': recipe,
        },
        monkeypatch,
    )
    assert ns_match['_warnings'] == []
    assert len(ns_match['faces']) == 12
    assert ns_match['block_mesh'] is not None


def test_wind_rose_rejects_conflicting_scalar_inputs_and_allows_matching(monkeypatch):
    recipe = OutdoorWindRecipe(
        wind_speed=9.0,
        wind_direction_deg=180.0,
        reference_height=16.0,
        roughness_z0=0.5,
    )
    face = Face3D([Point3D(0, 0, 0), Point3D(5, 0, 0), Point3D(5, 5, 0), Point3D(0, 5, 0)])
    base_model = Model('wr_conflict_model', surfaces=[Face('ground', face, WallBC())])

    ns_conf = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Rose.py'),
        {
            'model_': base_model,
            'epw_file_': None,
            '_n_directions_': 8,
            'directions_': [],
            '_ref_speed_': 5.0,  # conflicts with 9.0
            '_ref_height_': None,
            '_z0_': 0.1,  # conflicts with 0.5
            '_cylindrical_': True,
            '_criteria_': 'lawson_lddc',
            'wind_': recipe,
        },
        monkeypatch,
    )
    assert len(ns_conf['_warnings']) == 1
    assert '_ref_speed_' in ns_conf['_warnings'][0]
    assert '_z0_' in ns_conf['_warnings'][0]
    assert ns_conf['model'] is None
    assert ns_conf['wind_rose'] is None
    assert ns_conf['directions'] == []

    # Matching scalars pass cleanly
    ns_ok = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Rose.py'),
        {
            'model_': base_model,
            'epw_file_': None,
            '_n_directions_': 8,
            'directions_': [],
            '_ref_speed_': 9.0,
            '_ref_height_': 16.0,
            '_z0_': 0.5,
            '_cylindrical_': True,
            '_criteria_': 'lawson_lddc',
            'wind_': recipe,
        },
        monkeypatch,
    )
    assert ns_ok['_warnings'] == []
    assert ns_ok['wind_rose']['reference_velocity'] == pytest.approx(9.0)
    assert ns_ok['model'] is not None


def test_solver_settings_connected_to_wind_gives_clear_error(monkeypatch):
    ss = OutdoorWindRecipe(wind_speed=7.0, wind_direction_deg=45.0).to_solver_settings()
    bldg = _sample_building_room()

    ns_wt = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Tunnel.py'),
        {
            '_faces': [bldg],
            '_wind_speed_': None,
            '_wind_dir_': None,
            '_ref_height_': None,
            '_z0_': None,
            '_cylindrical_': False,
            '_n_sectors_': 12,
            '_cell_size_': None,
            '_max_blockage_': 0.03,
            'wind_': ss,
        },
        monkeypatch,
    )
    assert len(ns_wt['_warnings']) == 1
    assert 'SolverSettings' in ns_wt['_warnings'][0]
    assert 'OutdoorWindRecipe' in ns_wt['_warnings'][0]
    assert ns_wt['faces'] == []
    assert ns_wt['block_mesh'] is None

    ns_wr = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Rose.py'),
        {
            'model_': None,
            'epw_file_': None,
            '_n_directions_': 12,
            'directions_': [],
            '_ref_speed_': None,
            '_ref_height_': None,
            '_z0_': None,
            '_cylindrical_': True,
            '_criteria_': 'lawson_lddc',
            'wind_': ss,
        },
        monkeypatch,
    )
    assert len(ns_wr['_warnings']) == 1
    assert 'SolverSettings' in ns_wr['_warnings'][0]
    assert ns_wr['wind_rose'] is None

    # Conflicting scalar against ABLInletBC & unsupported arbitrary type are also rejected
    abl_bc = ABLInletBC(
        reference_velocity=7.0,
        reference_height=15.0,
        roughness_z0=0.4,
        flow_direction=wind_direction_to_flow_vector(90.0),
    )
    ns_abl_conf = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Tunnel.py'),
        {
            '_faces': [bldg],
            '_wind_speed_': None,
            '_wind_dir_': 270.0,  # conflicts with 90.0 deg from ABLInletBC
            '_ref_height_': None,
            '_z0_': 0.1,  # conflicts with 0.4 from ABLInletBC
            '_cylindrical_': False,
            '_n_sectors_': 12,
            '_cell_size_': None,
            '_max_blockage_': 0.03,
            'wind_': abl_bc,
        },
        monkeypatch,
    )
    assert len(ns_abl_conf['_warnings']) == 1
    assert '_wind_dir_' in ns_abl_conf['_warnings'][0]
    assert '_z0_' in ns_abl_conf['_warnings'][0]
    assert ns_abl_conf['faces'] == []

    ns_bad_type = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Tunnel.py'),
        {
            '_faces': [bldg],
            '_wind_speed_': None,
            '_wind_dir_': None,
            '_ref_height_': None,
            '_z0_': None,
            '_cylindrical_': False,
            '_n_sectors_': 12,
            '_cell_size_': None,
            '_max_blockage_': 0.03,
            'wind_': 'invalid_wind_obj',
        },
        monkeypatch,
    )
    assert len(ns_bad_type['_warnings']) == 1
    assert 'OutdoorWindRecipe' in ns_bad_type['_warnings'][0]
    assert ns_bad_type['faces'] == []


# ---------------------------------------------------------------------------
# 6. Legacy scalar interface & old-canvas compatibility (without `wind_` key)
# ---------------------------------------------------------------------------


def test_legacy_canvas_without_wind_input_works_on_wind_tunnel_and_wind_rose(monkeypatch):
    bldg = _sample_building_room(origin=(0.0, 0.0, 0.0), w=10.0, d=10.0, h=12.0)

    # Deliberately omit 'wind_' from globals (simulates saved pre-update .gh canvas)
    ns_wt_legacy = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Tunnel.py'),
        {
            '_faces': [bldg],
            '_wind_speed_': 6.0,
            '_wind_dir_': 180.0,  # South wind blowing North (+Y)
            '_ref_height_': 14.0,
            '_z0_': 0.25,
            '_cylindrical_': False,
            '_n_sectors_': 12,
            '_cell_size_': None,
            '_max_blockage_': 0.03,
        },
        monkeypatch,
    )
    assert ns_wt_legacy['_warnings'] == []
    outer = _outer_faces_by_id(ns_wt_legacy['faces'], n_target=6)
    assert set(outer.keys()) == {
        'side_xmin', 'side_xmax', 'inlet_ymin', 'outlet_ymax', 'ground', 'top',
    }
    ibc = outer['inlet_ymin'].boundary_condition
    assert isinstance(ibc, ABLInletBC)
    assert pytest.approx(ibc.reference_velocity, rel=1e-9) == 6.0
    assert pytest.approx(ibc.reference_height, rel=1e-9) == 14.0
    assert pytest.approx(ibc.roughness_z0, rel=1e-9) == 0.25
    assert pytest.approx(outer['ground'].boundary_condition.roughness_z0, rel=1e-9) == 0.25

    # Legacy BF Wind Rose without 'wind_' key in globals
    ns_wr_legacy = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Rose.py'),
        {
            'model_': None,
            'epw_file_': None,
            '_n_directions_': 16,
            'directions_': [],
            '_ref_speed_': 4.5,
            '_ref_height_': 11.0,
            '_z0_': 0.2,
            '_cylindrical_': True,
            '_criteria_': 'nen_8100',
        },
        monkeypatch,
    )
    assert ns_wr_legacy['_warnings'] == []
    assert ns_wr_legacy['wind_rose']['reference_velocity'] == pytest.approx(4.5)
    assert ns_wr_legacy['wind_rose']['reference_height'] == pytest.approx(11.0)
    assert ns_wr_legacy['wind_rose']['roughness_z0'] == pytest.approx(0.2)
    assert len(ns_wr_legacy['directions']) == 16
