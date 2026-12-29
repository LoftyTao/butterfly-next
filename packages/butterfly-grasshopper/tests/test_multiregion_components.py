# coding: utf-8
"""Unit tests for OpenFOAM v13 foamMultiRun GH components and --region forwarding."""
import io
import json
import os
import sys
import types
from contextlib import redirect_stdout

import pytest
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from butterfly.boundarycondition import WallBC
from butterfly.model import Model
from butterfly.probe import PostProcessSettings, ProbeCloud
from butterfly.result import ProbeResult
from butterfly.solver import MultiRegionSettings, RegionSpec, SolidMaterial
from butterfly.surface import BoundarySurface

import butterfly_grasshopper.bridge as bridge_mod


def _exec_gh(rel_path, inputs, monkeypatch, required_ok=True, conv_to_meters=1.0):
    """Execute a GH component script under mocked ghenv and ladybug_rhino."""
    pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    full_path = os.path.join(pkg_root, 'butterfly_grasshopper', rel_path)

    warnings_recorded = []

    lbr_pkg = types.ModuleType('ladybug_rhino')
    lbr_gh = types.ModuleType('ladybug_rhino.grasshopper')
    lbr_gh.all_required_inputs = lambda comp: required_ok
    lbr_gh.turn_off_old_tag = lambda comp: None
    lbr_gh.give_warning = lambda comp, msg: warnings_recorded.append(msg)
    lbr_gh.give_remark = lambda comp, msg: None
    lbr_gh.hide_output = lambda comp, idx: None
    lbr_gh.wrap_output = lambda out: list(out)
    lbr_gh.longest_list = lambda vals, idx: vals[idx] if idx < len(vals) else vals[-1]
    lbr_gh.document_counter = lambda name: 1

    lbr_cfg = types.ModuleType('ladybug_rhino.config')
    lbr_cfg.units_system = lambda: 'Meters' if conv_to_meters == 1.0 else 'Millimeters'
    lbr_cfg.current_tolerance = lambda: 0.01
    lbr_cfg.conversion_to_meters = lambda: conv_to_meters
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
    return ns


def _box_mesh(x0, y0, z0, x1, y1, z1):
    verts = [
        Point3D(x0, y0, z0),
        Point3D(x1, y0, z0),
        Point3D(x1, y1, z0),
        Point3D(x0, y1, z0),
        Point3D(x0, y0, z1),
        Point3D(x1, y0, z1),
        Point3D(x1, y1, z1),
        Point3D(x0, y1, z1),
    ]
    faces = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (2, 3, 7, 6),
        (0, 4, 7, 3),
        (1, 2, 6, 5),
    ]
    return Mesh3D(verts, faces)


def _sample_fluid_model(units='Meters', scale=1.0):
    f_bot = Face3D([
        Point3D(0, 0, 0),
        Point3D(10 * scale, 0, 0),
        Point3D(10 * scale, 8 * scale, 0),
        Point3D(0, 8 * scale, 0),
    ])
    f_top = Face3D([
        Point3D(0, 0, 4 * scale),
        Point3D(10 * scale, 0, 4 * scale),
        Point3D(10 * scale, 8 * scale, 4 * scale),
        Point3D(0, 8 * scale, 4 * scale),
    ])
    return Model(
        'cht_demo',
        surfaces=[
            BoundarySurface('floor', f_bot, WallBC()),
            BoundarySurface('ceiling', f_top, WallBC()),
        ],
        units=units,
    )


# ---------------------------------------------------------------------------
# 1. BF_Solid_Region
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    'preset,expected_rho,expected_cv,expected_kappa',
    [
        ('concrete', 2200.0, 900.0, 1.5),
        ('asphalt', 2100.0, 920.0, 0.75),
        ('brick', 1800.0, 840.0, 0.72),
        ('soil', 1600.0, 1100.0, 1.2),
        ('insulation', 35.0, 1450.0, 0.035),
        ('wood', 600.0, 1600.0, 0.15),
        ('steel', 7850.0, 490.0, 50.0),
    ],
)
def test_bf_solid_region_presets_and_si_conversion(
    monkeypatch, preset, expected_rho, expected_cv, expected_kappa
):
    # Geometry in millimeters (10000 x 8000 x -1000 mm -> 10 x 8 x -1 m)
    solid_geo_mm = _box_mesh(0.0, 0.0, -1000.0, 10000.0, 8000.0, 0.0)
    ns = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Solid_Region.py'),
        {
            '_name': 'ground_solid',
            '_geo': solid_geo_mm,
            '_material_': preset,
            'density_': None,
            'cp_': None,
            'kappa_': None,
            '_init_temp_c_': 18.0,
            'outer_temp_c_': 15.0,
            'heat_flux_': 250.0,
        },
        monkeypatch,
        conv_to_meters=0.001,
    )
    reg = ns['region']
    mat = ns['material']
    assert isinstance(reg, RegionSpec)
    assert isinstance(mat, SolidMaterial)
    assert reg.name == 'ground_solid'
    assert reg.solver == 'solid'
    assert mat.density == pytest.approx(expected_rho)
    assert mat.specific_heat == pytest.approx(expected_cv)
    assert mat.thermal_conductivity == pytest.approx(expected_kappa)
    assert reg.solid_material == mat
    assert reg.initial_temperature_k == pytest.approx(291.15)
    assert reg.outer_temperature_k == pytest.approx(288.15)
    assert reg.surface_heat_flux_w_m2 == pytest.approx(250.0)
    assert reg.cell_zone_box == ((0.0, 0.0, -1.0), (10.0, 8.0, 0.0))


def test_bf_solid_region_custom_overrides_material_obj_and_waiting(monkeypatch):
    # Waiting state when required inputs are not connected
    ns_wait = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Solid_Region.py'),
        {'_name': None, '_geo': None},
        monkeypatch,
        required_ok=False,
    )
    assert ns_wait['region'] is None
    assert ns_wait['material'] is None
    assert '[WAITING]' in ns_wait['_report']

    # Existing SolidMaterial + property overrides + adiabatic outer boundary
    custom_mat = SolidMaterial('rammed_earth', density=2000.0, specific_heat=950.0, thermal_conductivity=1.1)
    ns = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Solid_Region.py'),
        {
            '_name': 'wall_solid',
            '_geo': _box_mesh(-0.3, 0.0, 0.0, 0.0, 8.0, 4.0),
            '_material_': custom_mat,
            'density_': 2050.0,
            'cp_': None,
            'kappa_': 1.25,
            '_init_temp_c_': None,
            'outer_temp_c_': None,
            'heat_flux_': None,
        },
        monkeypatch,
    )
    assert ns['material'].identifier == 'rammed_earth'
    assert ns['material'].density == pytest.approx(2050.0)
    assert ns['material'].specific_heat == pytest.approx(950.0)
    assert ns['material'].thermal_conductivity == pytest.approx(1.25)
    assert ns['region'].initial_temperature_k == pytest.approx(293.15)
    assert ns['region'].outer_temperature_k is None
    assert ns['region'].surface_heat_flux_w_m2 is None
    assert 'adiabatic' in ns['_report']


# ---------------------------------------------------------------------------
# 2. BF_MultiRegion_Recipe
# ---------------------------------------------------------------------------


def test_bf_multiregion_recipe_steady_transient_and_umcf(monkeypatch):
    base_model = _sample_fluid_model(units='Millimeters', scale=1000.0)
    ground_reg = RegionSpec(
        name='ground_solid',
        solver='solid',
        solid_material=SolidMaterial.soil(),
        initial_temperature_k=290.15,
        cell_zone_box=((0.0, 0.0, -1.0), (10.0, 8.0, 0.0)),
    )
    wall_reg = RegionSpec(
        name='wall_solid',
        solver='solid',
        solid_material=SolidMaterial.concrete(),
        initial_temperature_k=294.15,
        cell_zone_box=((-0.3, 0.0, 0.0), (0.0, 8.0, 4.0)),
    )

    # Steady default -> auto fluid box in SI meters from mm model, immutable copy
    ns_steady = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_MultiRegion_Recipe.py'),
        {
            '_model': base_model,
            '_solid_regions': [ground_reg, wall_reg],
            '_fluid_name_': None,
            '_fluid_solver_': None,
            '_fluid_box_': None,
            '_init_temp_c_': None,
            '_steady_': True,
            '_end_time_': None,
            '_delta_t_': None,
            '_n_outer_': None,
            '_n_energy_': None,
        },
        monkeypatch,
    )
    m_steady = ns_steady['model']
    assert base_model.solver_settings.multi_region is None  # original untouched
    assert m_steady.solver_settings.solver == 'foamMultiRun'
    assert m_steady.solver_settings.steady is True
    assert m_steady.solver_settings.end_time == pytest.approx(50.0)
    assert m_steady.solver_settings.delta_t == pytest.approx(1.0)
    mr = m_steady.solver_settings.multi_region
    assert isinstance(mr, MultiRegionSettings)
    assert mr.region_names == ('air', 'ground_solid', 'wall_solid')
    assert mr.n_outer_correctors == 1
    assert mr.n_energy_correctors == 1
    fluid_reg = mr.get_region('air')
    assert fluid_reg.solver == 'fluid'
    assert fluid_reg.initial_temperature_k == pytest.approx(295.15)
    assert fluid_reg.cell_zone_box == ((0.0, 0.0, 0.0), (10.0, 8.0, 4.0))

    # Round-trip through bfjson dict
    reloaded = Model.from_dict(m_steady.to_dict())
    assert reloaded.solver_settings.multi_region == mr

    # Transient + urbanMicroclimate + explicit _fluid_box_
    ns_umcf = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_MultiRegion_Recipe.py'),
        {
            '_model': _sample_fluid_model(),
            '_solid_regions': [ground_reg],
            '_fluid_name_': 'urban_air',
            '_fluid_solver_': 'urbanMicroclimate',
            '_fluid_box_': _box_mesh(0.0, 0.0, 0.0, 20.0, 20.0, 12.0),
            '_init_temp_c_': 28.0,
            '_steady_': False,
            '_end_time_': None,
            '_delta_t_': None,
            '_n_outer_': None,
            '_n_energy_': 2,
        },
        monkeypatch,
    )
    m_umcf = ns_umcf['model']
    assert m_umcf.study_type == 'umcf'
    assert m_umcf.solver_settings.solver == 'foamMultiRun'
    assert m_umcf.solver_settings.steady is False
    assert m_umcf.solver_settings.end_time == pytest.approx(10.0)
    assert m_umcf.solver_settings.delta_t == pytest.approx(0.5)
    mr_u = m_umcf.solver_settings.multi_region
    assert mr_u.n_outer_correctors == 2
    assert mr_u.n_energy_correctors == 2
    assert mr_u.get_region('urban_air').solver == 'urbanMicroclimate'
    assert mr_u.get_region('urban_air').initial_temperature_k == pytest.approx(301.15)
    assert mr_u.get_region('urban_air').cell_zone_box == ((0.0, 0.0, 0.0), (20.0, 20.0, 12.0))

    # multicomponentFluid solver
    ns_mc = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_MultiRegion_Recipe.py'),
        {
            '_model': _sample_fluid_model(),
            '_solid_regions': [wall_reg],
            '_fluid_name_': 'room_air',
            '_fluid_solver_': 'multicomponentFluid',
            '_fluid_box_': None,
            '_init_temp_c_': 23.0,
            '_steady_': True,
            '_end_time_': 100.0,
            '_delta_t_': 1.0,
            '_n_outer_': 1,
            '_n_energy_': 1,
        },
        monkeypatch,
    )
    m_mc = ns_mc['model']
    assert m_mc.solver_settings.solver == 'foamMultiRun'
    assert m_mc.solver_settings.multi_region.get_region('room_air').solver == 'multicomponentFluid'
    assert m_mc.solver_settings.end_time == pytest.approx(100.0)


# ---------------------------------------------------------------------------
# 3. BF_Run_OpenFOAM multi-region auto-dispatch
# ---------------------------------------------------------------------------


def test_bf_run_openfoam_multiregion_dispatch(monkeypatch, tmp_path):
    base_model = _sample_fluid_model()
    mr = MultiRegionSettings(
        regions=[
            RegionSpec('air', 'fluid', initial_temperature_k=295.15, cell_zone_box=((0, 0, 0), (10, 8, 4))),
            RegionSpec(
                'ground_solid', 'solid', solid_material=SolidMaterial.concrete(),
                initial_temperature_k=290.15, cell_zone_box=((0, 0, -1), (10, 8, 0)),
            ),
        ],
        n_outer_correctors=1,
        n_energy_correctors=1,
    )
    base_model.solver_settings.solver = 'foamMultiRun'
    base_model.solver_settings.multi_region = mr
    base_model.solver_settings.n_processors = 4

    recorded = []

    def _fake_cli(cli_args, **kw):
        recorded.append(list(cli_args))
        if cli_args[:2] == ['openfoam', 'write-multiregion']:
            return {
                'returncode': 0,
                'stdout': '',
                'stderr': '',
                'data': {'case_dir': str(tmp_path), 'regions': ['air', 'ground_solid']},
            }
        if cli_args[:2] == ['openfoam', 'run-multiregion']:
            return {
                'returncode': 0,
                'stdout': '',
                'stderr': '',
                'data': {
                    'ok': True,
                    'regions': ['air', 'ground_solid'],
                    'final_residuals': {'h': 1.2e-5, 'p_rgh': 4.5e-5},
                },
            }
        raise AssertionError('Unexpected CLI call: {}'.format(cli_args))

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _fake_cli)

    # With _run_mesh_=True -> write-multiregion + run-multiregion --run-mesh
    ns = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_OpenFOAM.py'),
        {
            '_model': base_model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_run_mesh_': True,
            '_stage_': True,
            '_write': True,
            'run_': True,
        },
        monkeypatch,
    )
    assert ns['ok'] is True
    assert ns['case_dir'] == str(tmp_path)
    assert json.loads(ns['residuals_json']) == {'h': 1.2e-5, 'p_rgh': 4.5e-5}
    assert [c[:2] for c in recorded] == [
        ['openfoam', 'write-multiregion'],
        ['openfoam', 'run-multiregion'],
    ]
    assert '--run-mesh' in recorded[1]
    assert '--stage' in recorded[1]
    assert '--n-processors' in recorded[1]
    assert recorded[1][recorded[1].index('--n-processors') + 1] == '4'

    # With _run_mesh_=False and _stage_=False -> --no-mesh and --no-stage
    recorded.clear()
    ns2 = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_OpenFOAM.py'),
        {
            '_model': base_model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_run_mesh_': False,
            '_stage_': False,
            '_write': True,
            'run_': True,
        },
        monkeypatch,
    )
    assert ns2['ok'] is True
    assert [c[:2] for c in recorded] == [
        ['openfoam', 'write-multiregion'],
        ['openfoam', 'run-multiregion'],
    ]
    assert '--no-mesh' in recorded[1]
    assert '--no-stage' in recorded[1]

    # With run_=False -> only write-multiregion
    recorded.clear()
    ns3 = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_OpenFOAM.py'),
        {
            '_model': base_model,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_run_mesh_': True,
            '_stage_': True,
            '_write': True,
            'run_': False,
        },
        monkeypatch,
    )
    assert ns3['ok'] is False
    assert [c[:2] for c in recorded] == [['openfoam', 'write-multiregion']]
    assert 'foamMultiRun' in ns3['_report']


# ---------------------------------------------------------------------------
# 4. --region forwarding on BF_Check_Mesh, BF_Load_Mesh, BF_Run_PostProcess
# ---------------------------------------------------------------------------


def test_region_forwarding_check_mesh_load_mesh_and_postprocess(monkeypatch, tmp_path):
    recorded = []

    def _fake_region_cli(cli_args, **kw):
        recorded.append(list(cli_args))
        sub = cli_args[1]
        out_idx = cli_args.index('--output-file') + 1
        out_path = cli_args[out_idx]
        if sub == 'check-mesh':
            payload = {
                'quality': {
                    'type': 'MeshQualityReport',
                    'passed': True,
                    'n_cells': 64,
                    'n_faces': 200,
                    'n_points': 100,
                    'max_non_orthogonality': 0.0,
                    'avg_non_orthogonality': 0.0,
                    'max_skewness': 0.0,
                    'max_aspect_ratio': 1.0,
                    'min_volume': 0.1,
                    'n_failed_checks': 0,
                    'warnings': [],
                    'remediation_hints': [],
                },
                'failed_sets': {},
            }
        elif sub == 'load-mesh':
            payload = {
                'type': 'PolyMeshData',
                'polymesh_dir': str(tmp_path / 'constant' / 'ground_solid' / 'polyMesh'),
                'n_cells': 64,
                'n_faces': 200,
                'n_internal_faces': 120,
                'n_points': 100,
                'patches': [
                    {
                        'name': 'ground_solid_to_air',
                        'patch_type': 'mappedWall',
                        'vertices': [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]],
                        'faces': [[0, 1, 2, 3]],
                    }
                ],
                'points': [],
            }
        elif sub == 'postprocess':
            pr = ProbeResult(
                identifier='air_probes',
                points=[Point3D(1.0, 1.0, 1.5)],
                fields={'T': [295.5]},
            )
            payload = {
                'probe_results': {'air_probes': pr.to_dict()},
                'surface_results': [],
                'streamlines': [],
            }
        else:
            raise AssertionError('Unexpected subcommand: {}'.format(cli_args))

        with open(out_path, 'w', encoding='utf-8') as fp:
            json.dump(payload, fp)
        return {'returncode': 0, 'stdout': '', 'stderr': '', 'data': payload}

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _fake_region_cli)

    # 1. BF_Check_Mesh with region_ -> --region ground_solid + bf_check_mesh_ground_solid.json
    ns_cm = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Check_Mesh.py'),
        {
            '_case_dir': str(tmp_path),
            '_max_non_ortho_': 70.0,
            '_max_skew_': 4.0,
            '_all_checks_': False,
            '_write_sets_': True,
            '_parse_log_only_': False,
            '_distro_': 'Ubuntu-24.04',
            '_stage_': True,
            'region_': 'ground_solid',
            '_run': True,
        },
        monkeypatch,
    )
    assert ns_cm['passed'] is True
    assert ns_cm['quality'].n_cells == 64
    cm_cmd = recorded[-1]
    assert '--region' in cm_cmd
    assert cm_cmd[cm_cmd.index('--region') + 1] == 'ground_solid'
    assert os.path.basename(cm_cmd[cm_cmd.index('--output-file') + 1]) == 'bf_check_mesh_ground_solid.json'

    # 2. BF_Load_Mesh with region_ -> --region ground_solid + bf_load_mesh_ground_solid.json
    ns_lm = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Load_Mesh.py'),
        {
            '_case_dir': str(tmp_path),
            'patches_': None,
            'exclude_patches_': None,
            'slice_plane_': None,
            '_inner_mesh_': False,
            '_points_mode_': 'none',
            '_max_elements_': 1000,
            '_time_': None,
            'region_': 'ground_solid',
            '_load': True,
        },
        monkeypatch,
    )
    assert ns_lm['patch_names'] == ['ground_solid_to_air']
    lm_cmd = recorded[-1]
    assert '--region' in lm_cmd
    assert lm_cmd[lm_cmd.index('--region') + 1] == 'ground_solid'
    assert os.path.basename(lm_cmd[lm_cmd.index('--output-file') + 1]) == 'bf_load_mesh_ground_solid.json'

    # 3. BF_Run_PostProcess with region_ -> --region air + bf_postprocess_air.json
    m_post = _sample_fluid_model()
    m_post.post_process = PostProcessSettings(
        probe_clouds=[ProbeCloud('air_probes', [Point3D(1.0, 1.0, 1.5)], fields=['T'])]
    )
    ns_pp = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {
            '_case_dir': str(tmp_path),
            '_model': m_post,
            'samplers_': None,
            '_time_': None,
            '_distro_': 'Ubuntu-24.04',
            '_stage_': True,
            'region_': 'air',
            '_run': True,
        },
        monkeypatch,
    )
    assert len(ns_pp['probe_results']) == 1
    assert ns_pp['probe_results'][0].fields['T'] == [295.5]
    pp_cmd = recorded[-1]
    assert '--region' in pp_cmd
    assert pp_cmd[pp_cmd.index('--region') + 1] == 'air'
    assert os.path.basename(pp_cmd[pp_cmd.index('--output-file') + 1]) == 'bf_postprocess_air.json'

    # 4. Backward compatibility: omitting region_ omits --region on all three
    recorded.clear()
    _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Check_Mesh.py'),
        {
            '_case_dir': str(tmp_path),
            '_max_non_ortho_': 70.0,
            '_max_skew_': 4.0,
            '_all_checks_': False,
            '_write_sets_': True,
            '_parse_log_only_': False,
            '_distro_': 'Ubuntu-24.04',
            '_stage_': True,
            '_run': True,
        },
        monkeypatch,
    )
    assert '--region' not in recorded[-1]
    assert os.path.basename(recorded[-1][recorded[-1].index('--output-file') + 1]) == 'bf_check_mesh_result.json'

    _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Load_Mesh.py'),
        {
            '_case_dir': str(tmp_path),
            'patches_': None,
            'exclude_patches_': None,
            'slice_plane_': None,
            '_inner_mesh_': False,
            '_points_mode_': 'none',
            '_max_elements_': 1000,
            '_time_': None,
            '_load': True,
        },
        monkeypatch,
    )
    assert '--region' not in recorded[-1]
    assert os.path.basename(recorded[-1][recorded[-1].index('--output-file') + 1]) == 'bf_load_mesh_data.json'

    _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_PostProcess.py'),
        {
            '_case_dir': str(tmp_path),
            '_model': m_post,
            'samplers_': None,
            '_time_': None,
            '_distro_': 'Ubuntu-24.04',
            '_stage_': True,
            '_run': True,
        },
        monkeypatch,
    )
    assert '--region' not in recorded[-1]
    assert os.path.basename(recorded[-1][recorded[-1].index('--output-file') + 1]) == 'bf_postprocess_result.json'
