"""Exercise the actual GH scripts and case writers without Rhino, WSL or a console."""
import json
from pathlib import Path

import pytest
from click.testing import CliRunner
from ladybug_geometry.geometry3d.pointvector import Point3D

from butterfly.boundarycondition import ABLInletBC
from butterfly.mesh import wind_direction_to_flow_vector
from butterfly.model import Model
from butterfly.probe import ProbeCloud
from butterfly.result import ProbeResult
from butterfly.room import Room
from butterfly.solver import (
    IndoorBuoyancyRecipe, OutdoorWindRecipe, RegionSpec, SolidMaterial, SolverSettings,
)
from butterfly_grasshopper import bridge
from butterfly_grasshopper.manifest import parse_component_file
from butterfly_grasshopper.solution import ButterflySolution
from butterfly_grasshopper.windstudy import WindStudySolution, wind_settings
from butterfly_openfoam.cli import openfoam
from butterfly_openfoam.dialect import get_dialect
from butterfly_schema import solver as solver_schema, turbulence as turbulence_schema
from butterfly_umcf.cli import umcf
from test_multiregion_components import _exec_gh


INDOOR = 'Indoor_Airflow_Recipe'
OUTDOOR = 'Outdoor_Wind_Recipe'
MULTI = 'MultiRegion_Recipe'
RECIPES = (INDOOR, OUTDOOR, MULTI)
ROOT = Path(__file__).parents[1] / 'butterfly_grasshopper'


def _gh(monkeypatch, name, legacy=False, **inputs):
    tab = 'butterfly' if name in ('ABL_Inlet', 'Model') else 'bf_foam'
    rel = Path(tab) / 'src' / ('BF_' + name + '.py')
    ports = parse_component_file(str(ROOT / rel))['Inputs']
    for port in ports:
        if not legacy or port['name'] not in ('model_', '_folder_', '_write_', 'run_'):
            inputs.setdefault(port['name'], None)
    ready = all(inputs.get(p['name']) is not None for p in ports if p['required'])
    return _exec_gh(str(rel), inputs, monkeypatch, required_ok=ready)


def _inputs(name):
    model = Model.from_rooms_and_faces('case', rooms=[Room.from_box('box')])
    if name == MULTI:
        solid = RegionSpec(name='slab', solver='solid', solid_material=SolidMaterial.concrete(),
                           cell_zone_box=((0, 0, -1), (4, 4, 0)))
        return {'_model': model, '_solid_regions': [solid]}
    return {'model_': model}


def _tunnel(monkeypatch, cylindrical=False):
    inlet = _gh(monkeypatch, 'ABL_Inlet', _wind_speed_=8.5, _wind_dir_=135,
                _z0_=0.35, _ref_height_=18, _c1_=0.3, _temp_c_=28, _humidity_=0.007)['bc']
    tunnel = _gh(monkeypatch, 'Wind_Tunnel', _faces=[Room.from_box('building')],
                 wind_=inlet, _cylindrical_=cylindrical, _n_sectors_=8)
    mesh = _gh(monkeypatch, 'SnappyHexMesh_Settings', block_mesh_=tunnel['block_mesh'],
               loc_in_mesh_=tunnel['loc_in_mesh'])['mesh_settings']
    model = _gh(monkeypatch, 'Model', faces_=tunnel['faces'], mesh_settings_=mesh,
                _name_='site')['model']
    return model, inlet


def _rose(monkeypatch):
    site, _ = _tunnel(monkeypatch, cylindrical=True)
    return _gh(monkeypatch, 'Wind_Rose', model_=site, directions_=[270, 45])['model']


def _response(data, code=0):
    return {'data': data, 'returncode': code, 'stdout': json.dumps(data), 'stderr': ''}


def _real_write(args, **kwargs):
    """Allow only in-process Click commands that write dictionaries."""
    if args[:2] == ['umcf', 'wind-study'] and '--write-only' in args:
        assert kwargs['ui_mode'] == 'silent'
        result = CliRunner().invoke(umcf, args[1:] + ['--ui', 'silent'])
    elif args[0] == 'openfoam' and args[1] in ('write', 'write-multiregion'):
        result = CliRunner().invoke(openfoam, args[1:])
    else:
        pytest.fail('Unexpected command during write-only: {}'.format(args))
    assert result.exit_code == 0, result.output
    return _response(json.loads(result.output))


@pytest.mark.parametrize('kind', ['KEpsilon', 'RNGKEpsilon', 'RealizableKE', 'KOmegaSST'])
def test_abl_viscosity_limit_is_opt_in_and_survives_direct_recipe(monkeypatch, tmp_path, kind):
    monkeypatch.setattr(bridge, 'run_butterfly_cli', _real_write)
    defaults = _gh(monkeypatch, 'Turbulence_Model', _model_=kind)['turbulence']
    assert 'nut_max_coeff' not in defaults.to_dict()
    model = _gh(monkeypatch, 'Turbulence_Model', _model_=kind,
                nut_max_coeff_='10000000')['turbulence']
    assert model.duplicate().nut_max_coeff == 1e7
    parsed = getattr(turbulence_schema, kind).model_validate(model.to_dict())
    assert parsed.nut_max_coeff == 1e7
    out = _gh(monkeypatch, OUTDOOR, _folder_=str(tmp_path), _write_=True, run_=False,
              turbulence_=model, **_inputs(OUTDOOR))
    assert not out['_warnings'], out['_report']
    assert Model.from_bfjson(str(tmp_path / 'case.bfjson')).solver_settings.turbulence_model == model
    text = (tmp_path / 'constant' / 'momentumTransport').read_text().split()
    assert text[text.index('nutMaxCoeff') + 1] == '10000000;'
    assert text.index('RAS') < text.index('nutMaxCoeff') < len(text)
    model.lock()
    with pytest.raises(AttributeError):
        model.nut_max_coeff = 2
    with pytest.raises(ValueError, match='Foundation v13'):
        get_dialect('esi_v2412').build_turbulence_dict(
            'RAS', model.model_name, nut_max_coeff=1.e7)


@pytest.mark.parametrize('bad', [0, -1, True, float('inf'), float('nan')])
def test_bad_viscosity_limit(monkeypatch, bad):
    with pytest.raises((ValueError, TypeError)):
        _gh(monkeypatch, 'Turbulence_Model', _model_='KEpsilon', nut_max_coeff_=bad)
    with pytest.raises(ValueError):
        turbulence_schema.KEpsilon(nut_max_coeff=bad)


def test_viscosity_limit_requires_supported_two_equation_model(monkeypatch):
    with pytest.raises(ValueError, match='nut_max_coeff'):
        _gh(monkeypatch, 'Turbulence_Model', _model_='Laminar', nut_max_coeff_=1e7)
    with pytest.raises(ValueError):
        turbulence_schema.SpalartAllmaras(nut_max_coeff=1e7)
    with pytest.raises(ValueError, match='nutMaxCoeff'):
        get_dialect('foundation_v13').build_turbulence_dict('RAS', 'SpalartAllmaras', nut_max_coeff=1e7)
    _, default = get_dialect('foundation_v13').build_turbulence_dict('RAS', 'kEpsilon')
    assert 'nutMaxCoeff' not in default.to_string()


def test_wind_momentum_relaxation_does_not_change_residual_targets(monkeypatch):
    default = OutdoorWindRecipe()
    assert 'momentum_relaxation' not in default.to_dict()
    assert default.to_solver_settings().relaxation_factors['U'] == 0.7
    out = _gh(monkeypatch, OUTDOOR, momentum_relaxation_='0.45')
    data = out['recipe'].to_dict()
    assert solver_schema.OutdoorWindRecipe.model_validate(data).momentum_relaxation == 0.45
    ss = OutdoorWindRecipe.from_dict(data).to_solver_settings()
    assert ss.relaxation_factors['U'] == 0.45
    assert ss.residual_controls == default.to_solver_settings().residual_controls
    with pytest.raises(ValueError):
        OutdoorWindRecipe(momentum_relaxation=0)


def test_poiseuille_tightens_matrices_only(monkeypatch, tmp_path):
    from butterfly_openfoam.writer import write_openfoam_case
    out = _gh(monkeypatch, 'Incompressible_Recipe', _nu_=0.001, linear_tolerance_='1e-10')
    model = _inputs(INDOOR)['model_']
    ss = out['solver_settings']
    assert ss.residual_controls == {'p': 1e-6, 'U': 1e-7}
    assert 'linear_tolerance' not in SolverSettings().to_dict()
    assert solver_schema.SolverSettings.model_validate(ss.to_dict()).linear_tolerance == 1e-10
    model.solver_settings = SolverSettings.from_dict(ss.to_dict())
    write_openfoam_case(model, tmp_path)
    text = (tmp_path / 'system' / 'fvSolution').read_text().split()
    values = [float(text[i+1].rstrip(';')) for i, k in enumerate(text) if k == 'tolerance']
    assert len(values) >= 2 and set(values) == {1e-10}
    control = text[text.index('residualControl'):]
    assert float(control[control.index('U') + 1].rstrip(';')) == 1e-7


def test_cavity_recipe_preserves_thermal_targets(monkeypatch):
    standard = IndoorBuoyancyRecipe()
    assert 'robust_numerics' not in standard.to_dict()
    assert standard.to_solver_settings().schemes_preset == 'standard_second_order'
    turb = _gh(monkeypatch, 'Turbulence_Model', _model_='KOmegaSST')['turbulence']
    out = _gh(monkeypatch, INDOOR, _buoyant_=True, robust_buoyancy_=True,
              _ref_temp_c_=25, _non_ortho_=0, turbulence_=turb)
    data = out['recipe'].to_dict()
    assert solver_schema.IndoorBuoyancyRecipe.model_validate(data).robust_numerics
    settings = IndoorBuoyancyRecipe.from_dict(data).to_solver_settings()
    assert settings.schemes_preset == 'robust_first_order'
    assert settings.relaxation_factors['U'] == 0.15
    assert settings.linear_tolerance == 1e-9
    assert settings.n_non_orthogonal_correctors == 0
    assert settings.fluid_properties.reference_temperature_k == 298.15
    assert settings.residual_controls == {
        'p_rgh': 1e-4, 'U': 1e-4, 'h': 1e-4, 'k': 1e-4, 'omega': 1e-4}
    with pytest.raises(ValueError, match='buoyant flow'):
        _gh(monkeypatch, INDOOR, robust_buoyancy_=True)


def test_multiregion_residuals_and_matrix_tolerance_are_independent(monkeypatch, tmp_path):
    monkeypatch.setattr(bridge, 'run_butterfly_cli', _real_write)
    inputs = _inputs(MULTI)
    out = _gh(monkeypatch, MULTI, _folder_=str(tmp_path), _write_=True,
              linear_tolerance_='1e-10', residual_='1e-4', turbulence_residual_='5e-3', **inputs)
    assert not out['_warnings'], out['_report']
    assert inputs['_solid_regions'][0].residual_controls == {}
    settings = Model.from_bfjson(str(tmp_path / 'case.bfjson')).solver_settings
    solver_schema.SolverSettings.model_validate(settings.to_dict())
    assert settings.linear_tolerance == 1e-10
    for name, expected in (
        ('air', {'U': 1e-4, 'h': 1e-4, 'k': 5e-3, 'omega': 5e-3}),
        ('slab', {'e': 1e-4}),
    ):
        region = settings.multi_region.get_region(name)
        assert region.residual_controls == expected
        region.residual_controls.clear()
        assert region.residual_controls == expected
        fv = (tmp_path / 'system' / name / 'fvSolution').read_text()
        assert 'tolerance' in fv and '1e-10;' in fv
        entries = fv.split('residualControl')[1].split('{')[1].split('}')[0].split(';')
        assert {v.split()[0]: float(v.split()[1]) for v in entries if v.strip()} == expected
    with pytest.raises(ValueError, match='steady'):
        _gh(monkeypatch, MULTI, _steady_=False, residual_=1e-4, **inputs)
    with pytest.raises(ValueError, match='residual_'):
        _gh(monkeypatch, MULTI, turbulence_residual_=1e-4, **inputs)


@pytest.mark.parametrize('bad', [True, 0, -1, float('inf'), float('nan')])
def test_reject_bad_steady_tolerances(bad):
    for cls in (SolverSettings, solver_schema.SolverSettings):
        with pytest.raises((ValueError, TypeError)):
            cls(linear_tolerance=bad)
    for cls in (RegionSpec, solver_schema.RegionSpec):
        with pytest.raises((ValueError, TypeError)):
            cls(name='air', solver='fluid', residual_controls={'U': bad})


def test_umcf_gh_air_controls_are_opt_in(monkeypatch):
    from butterfly_umcf.writer import build_umcf_control_dict
    base = _inputs(INDOOR)['model_']
    turb = _gh(monkeypatch, 'Turbulence_Model', _model_='KEpsilon',
               nut_max_coeff_=1e6)['turbulence']
    single = _gh(monkeypatch, 'UMCF_Properties', _model=base,
                 humidity_reference_='inlet', turbulence_=turb)['model']
    assert single.solver_settings.turbulence_model.nut_max_coeff == 1e6
    assert single.solver_settings.residual_controls['p_rgh'] == 1e-4
    assert single.properties.umcf.humidity_reference_patch == 'inlet'
    assert 'humidityReferencePatch' in str(build_umcf_control_dict(single))
    single.solver_settings.steady = False
    with pytest.raises(ValueError, match='steady'):
        build_umcf_control_dict(single)
    coupled = _gh(monkeypatch, 'UMCF_Properties', _model=base,
                  _solver_='bfUrbanHAM', air_scheme_='standard_second_order',
                  humidity_reference_='auto', turbulence_=turb)['model']
    assert coupled.solver_settings.residual_controls['p_rgh'] == 1e-3
    assert coupled.solver_settings.relaxation_factors['U'] == 0.7
    assert coupled.solver_settings.relaxation_factors['h'] == 0.72
    assert base.properties.umcf.humidity_reference_patch is None
    with pytest.raises(ValueError, match='bfUrbanHAM'):
        _gh(monkeypatch, 'UMCF_Properties', _model=base, pressure_outlets_=True)


def test_building_faces_ready_for_auto_tunnel_do_not_warn_about_inlet(monkeypatch, forbid_io):
    building = Room.from_box('tower')
    faces = [face.duplicate() for face in building.boundary_surfaces]
    for face in faces:
        face.surface_type = 'Building'
    result = _gh(monkeypatch, 'Model', faces_=faces)
    assert not result['_warnings'], result['_report']
    assert 'BF Outdoor Wind Recipe.model_' in result['_report']
    out = _gh(monkeypatch, OUTDOOR, model_=result['model'])
    assert not out['_warnings'], out['_report']
    assert any(s.bc_type == 'ABLInletBC' for s in out['model'].surfaces)
    assert len(result['model'].surfaces) == 6


@pytest.fixture
def forbid_io(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail('Unexpected external work: {}'.format(args))
    monkeypatch.setattr(bridge, 'run_butterfly_cli', unexpected)
    monkeypatch.setattr(bridge, 'dump_temp_bfjson', unexpected)


@pytest.mark.parametrize('name', RECIPES)
def test_pure_config_on_legacy_canvas_and_missing_model(monkeypatch, forbid_io, name):
    inputs = _inputs(name) if name == MULTI else {}
    old = _gh(monkeypatch, name, legacy=True, **inputs)
    assert not old['_warnings']
    assert old['solution'] is old['case_dir'] is None
    if name == MULTI:
        assert old['model'].solver_settings.solver == 'foamMultiRun'
    else:
        model = _gh(monkeypatch, 'Model', rooms_=[Room.from_box('box')],
                    solver_settings_=old['solver_settings'])['model']
        assert model.solver_settings.to_dict() == old['recipe'].to_solver_settings().to_dict()
    waiting = _gh(monkeypatch, name, run_=2)
    assert '[WAITING]' in waiting['_report']
    assert waiting['solution'] is waiting['case_dir'] is None


@pytest.mark.parametrize('name', RECIPES)
@pytest.mark.parametrize('write,run', [(None, None), (None, 0), (False, 2), ('False', True),
                                      ('bad', 2), (None, 'mistyped'), (None, 3)])
def test_config_only_or_disabled_does_no_io(monkeypatch, forbid_io, tmp_path, name, write, run):
    inputs = _inputs(name)
    source = inputs.get('model_') or inputs['_model']
    before = source.to_dict()
    out = _gh(monkeypatch, name, _folder_=str(tmp_path / 'off'), _write_=write, run_=run, **inputs)
    assert out['solution'] is out['case_dir'] is None
    assert out['model'] is not source and source.to_dict() == before
    assert not (tmp_path / 'off').exists()
    assert bool(out['_warnings']) == (write == 'bad' or run in ('mistyped', 3))


@pytest.mark.parametrize('name', RECIPES)
def test_real_cli_write_only(monkeypatch, tmp_path, name):
    monkeypatch.setattr(bridge, 'run_butterfly_cli', _real_write)
    inputs = _inputs(name)
    if name == INDOOR:
        inputs.update(_buoyant_=True, _co2_transport_=True, _ambient_co2_=510)
    elif name == OUTDOOR:
        inputs.update(_wind_speed_=7.5, _wind_dir_=0, _ref_height_=15, _z0_=0.25)
    out = _gh(monkeypatch, name, _folder_=str(tmp_path), _write_=True, run_=False, **inputs)
    assert not out['_warnings'], out['_report']
    assert Path(out['case_dir']) == tmp_path and out['solution'] is None
    model = Model.from_bfjson(str(tmp_path / 'case.bfjson'))
    control = (tmp_path / 'system' / 'controlDict').read_text()
    assert 'probes' not in control
    if name == INDOOR:
        assert model.study_type == 'indoor' and model.solver_settings.solver == 'fluid'
        assert (tmp_path / '0' / 'CO2').is_file() and (tmp_path / '0' / 'T').is_file()
    elif name == OUTDOOR:
        assert model.study_type == 'outdoor' and len(model.surfaces) == 12
        assert len(inputs['model_'].surfaces) == 6
        assert model.mesh_settings.snappy_hex_mesh.location_in_mesh.z > 3
        assert model.surface_by_identifier('ground').boundary_condition.roughness_z0 == 0.25
        assert model.surface_by_identifier('inlet_ymax').boundary_condition.reference_velocity == 7.5
        u = (tmp_path / '0' / 'U').read_text()
        assert 'atmBoundaryLayerInletVelocity' in u and '7.5' in u and '0.25' in u
        assert 'inlet_ymax' in (tmp_path / 'system' / 'blockMeshDict').read_text()
    else:
        assert 'regionSolvers' in control and 'slab' in control
        assert model.solver_settings.multi_region.region_names == ('air', 'slab')
        assert (tmp_path / '0' / 'slab' / 'T').is_file()


@pytest.mark.parametrize('cylindrical', [False, True])
def test_inherit_existing_abl_preserve_profile_and_reject_conflicts(monkeypatch, forbid_io, cylindrical):
    source, inlet = _tunnel(monkeypatch, cylindrical)
    before = source.to_dict()
    for azimuth in (None, -225.0):
        out = _gh(monkeypatch, OUTDOOR, model_=source, _wind_dir_=azimuth)
        assert not out['_warnings'], out['_report']
        recipe = out['recipe']
        assert (recipe.wind_speed, recipe.wind_direction_deg, recipe.reference_height,
                recipe.roughness_z0) == pytest.approx((8.5, 135, 18, 0.35))
        model = out['model']
        assert model.mesh_settings.to_dict() == source.mesh_settings.to_dict()
        assert len(model.surfaces) == len(source.surfaces)
        actual = [s.boundary_condition.to_dict() for s in model.surfaces
                  if isinstance(s.boundary_condition, ABLInletBC)]
        assert len(actual) > 1 and all(bc == inlet.to_dict() for bc in actual)
    for key, value in [('_wind_speed_', 2), ('_wind_dir_', 0), ('_ref_height_', 10), ('_z0_', 0.2)]:
        conflict = _gh(monkeypatch, OUTDOOR, model_=source, run_=2, **{key: value})
        assert conflict['model'] is conflict['solution'] is None
        assert key in conflict['_warnings'][0]
    assert source.to_dict() == before
    ground = source.surface_by_identifier('ground')
    ground.boundary_condition.roughness_z0 = 0.9
    assert 'roughness' in _gh(monkeypatch, OUTDOOR, model_=source, run_=2)['_warnings'][0]
    patch = next(s for s in source.surfaces if isinstance(s.boundary_condition, ABLInletBC))
    patch.boundary_condition.flow_direction = wind_direction_to_flow_vector(180)
    assert 'disagree' in _gh(monkeypatch, OUTDOOR, model_=source, run_=2)['_warnings'][0]


def test_fixed_ground_and_ambiguous_domain_are_never_replaced(monkeypatch, forbid_io):
    model, _ = _tunnel(monkeypatch)
    ground = model.surface_by_identifier('ground')
    ground.boundary_condition.roughness_z0 = None
    result = _gh(monkeypatch, OUTDOOR, model_=model)
    assert result['model'].surface_by_identifier('ground').boundary_condition.roughness_z0 == 0.35
    assert ground.boundary_condition.roughness_z0 is None
    # Keep the user's background block, but remove the wind-tunnel boundary faces.
    ambiguous = Model('ambiguous', surfaces=model.surfaces[:6], mesh_settings=model.mesh_settings)
    before = ambiguous.to_dict()
    blocked = _gh(monkeypatch, OUTDOOR, model_=ambiguous, run_=2)
    assert blocked['model'] is None and 'BF Wind Tunnel' in blocked['_warnings'][0]
    assert ambiguous.to_dict() == before


def test_incompatible_studies_do_not_dispatch(monkeypatch, forbid_io):
    rose = _rose(monkeypatch)
    assert 'Outdoor Wind' in _gh(monkeypatch, INDOOR, model_=rose, run_=2)['_warnings'][0]
    solid = _inputs(MULTI)['_solid_regions']
    bad = _gh(monkeypatch, MULTI, _model=rose, _solid_regions=solid, run_=2)
    assert bad['solution'] is None and 'single fluid region' in bad['_warnings'][0]
    multi = _gh(monkeypatch, MULTI, **_inputs(MULTI))['model']
    for name in (INDOOR, OUTDOOR):
        assert 'MultiRegion' in _gh(monkeypatch, name, model_=multi, run_=2)['_warnings'][0]
        for solver, hint in [('urbanMicroclimate', 'UMCF'), ('multicomponentFluid', 'Carbonfly')]:
            model = _inputs(INDOOR)['model_']
            model.solver_settings.solver = solver
            assert hint in _gh(monkeypatch, name, model_=model, run_=2)['_warnings'][0]


@pytest.mark.parametrize('name', RECIPES)
@pytest.mark.parametrize('mode,ui', [(2, 'silent'), ('2', 'silent'), (True, 'tui')])
def test_direct_solve_same_dispatch_as_runner_then_postprocess(monkeypatch, tmp_path, name, mode, ui):
    calls = []

    def cli(args, **kw):
        calls.append((args, kw.get('ui_mode')))
        if args[1] in ('write', 'write-multiregion'):
            return _response({'case_dir': str(tmp_path), 'regions': ['air', 'slab'] if name == MULTI else []})
        if args[1] == 'mesh':
            return _response({'n_cells': 128, 'passed': True})
        if args[1] == 'postprocess':
            result = ProbeResult('grid', [Point3D(1, 1, 1)], {'U': [[1, 0, 0]]})
            bridge.write_json_utf8(args[args.index('--output-file') + 1],
                                   {'probe_results': {'grid': result.to_dict()}})
        return _response({'ok': True, 'final_residuals': {'U': 0.0001}, 'result_time': '50'})

    monkeypatch.setattr(bridge, 'run_butterfly_cli', cli)
    inputs = _inputs(name)
    if name == INDOOR:
        inputs.update(_buoyant_=True, _n_procs_=3)
    source = inputs.get('model_') or inputs['_model']
    before = source.to_dict()
    out = _gh(monkeypatch, name, _folder_=str(tmp_path), run_=mode, **inputs)
    assert not out['_warnings'], out['_report']
    solution = out['solution']
    assert isinstance(solution, ButterflySolution) and solution.stage
    assert solution.duplicate().result_time == '50'
    assert solution.model is not out['model'] and solution.final_residuals == {'U': 0.0001}
    assert source.to_dict() == before
    if name == MULTI:
        assert [a[1] for a, _ in calls] == ['write-multiregion', 'run-multiregion']
        assert '--run-mesh' in calls[-1][0] and solution.regions == ('air', 'slab')
    else:
        assert [a[1] for a, _ in calls] == ['write', 'mesh', 'run']
        assert ('--buoyant' in calls[-1][0]) == (name == INDOOR)
        assert ('--potential-init' in calls[-1][0]) == (name == OUTDOOR)
    assert all(m == ui and '--stage' in args for args, m in calls[1:])
    direct = list(calls)
    calls.clear()
    runner = _gh(monkeypatch, 'Run_OpenFOAM', _model=out['model'], _folder_=str(tmp_path),
                 _write=True, run_=mode)
    assert runner['ok'] and calls == direct
    out['model'].solver_settings.end_time = 9999
    pp = _gh(monkeypatch, 'Run_PostProcess', _case_dir=solution, _run=True,
             samplers_=[ProbeCloud('grid', [Point3D(1, 1, 1)], fields=['U'])],
             region_='air' if name == MULTI else None)
    assert not pp['_warnings'], pp['_report']
    assert pp['probe_results'][0].identifier == 'grid'
    command = calls[-1][0]
    assert command[1] == 'postprocess' and ('--region' in command) == (name == MULTI)
    assert command[command.index('--time') + 1] == '50'
    saved = Model.from_bfjson(command[command.index('--model-file') + 1])
    assert saved.solver_settings.end_time == solution.model.solver_settings.end_time != 9999
    assert not solution.model.post_process.probe_clouds
    explicit = _gh(monkeypatch, 'Run_PostProcess', _case_dir=solution, _run=True,
                   _time_='100', samplers_=[ProbeCloud('grid', [Point3D(1, 1, 1)], fields=['U'])],
                   region_='air' if name == MULTI else None)
    assert not explicit['_warnings']
    command = calls[-1][0]
    assert command[command.index('--time') + 1] == '100'


@pytest.mark.parametrize('iteration,message', [
    (None, 'without a steady convergence message'),
    (48, 'reported convergence after 48 iterations'),
])
def test_completed_run_is_distinct_from_solver_convergence(monkeypatch, tmp_path, iteration, message):
    def cli(args, **kwargs):
        if args[1] == 'write':
            return _response({'case_dir': str(tmp_path)})
        if args[1] == 'mesh':
            return _response({'n_cells': 100, 'passed': True})
        return _response({'ok': True, 'convergence_iterations': iteration})

    monkeypatch.setattr(bridge, 'run_butterfly_cli', cli)
    result = _gh(monkeypatch, INDOOR, _folder_=str(tmp_path), run_=2, **_inputs(INDOOR))
    assert result['solution'] is not None
    assert message in result['_report']


@pytest.mark.parametrize('stage,data,code,has_solution', [
    ('write', None, 0, False), ('mesh', None, 0, False), ('run', None, 0, False),
    ('write', {}, 1, False), ('mesh', {}, 1, False), ('mesh', {'stage_stopped': True}, 0, False),
    ('run', {'ok': False}, 0, False), ('run', {'ok': True}, 1, False),
    ('run', {'ok': True, 'stage_stopped': True}, 0, False),
    ('run', {'ok': True, 'aborted': True}, 0, False),
    ('run', {'ok': True, 'early_stopped': True, 'early_stop_time': 17}, 0, True),
])
def test_failure_and_stop_handoff(monkeypatch, tmp_path, stage, data, code, has_solution):
    calls = []

    def cli(args, **kw):
        calls.append(args[1])
        if args[1] == stage:
            return _response(data, code)
        return _response({'case_dir': str(tmp_path), 'passed': True})

    monkeypatch.setattr(bridge, 'run_butterfly_cli', cli)
    out = _gh(monkeypatch, INDOOR, _folder_=str(tmp_path), _write_=True, run_=2, **_inputs(INDOOR))
    assert calls[-1] == stage
    assert (out['solution'] is not None) == has_solution
    if has_solution:
        assert out['solution'].early_stop_time == 17


def test_real_wind_rose_write_only_and_explicit_conflicts(monkeypatch, tmp_path):
    source = _rose(monkeypatch)
    before = source.to_dict()
    monkeypatch.setattr(bridge, 'run_butterfly_cli', _real_write)
    out = _gh(monkeypatch, OUTDOOR, model_=source, _write_=True, _folder_=str(tmp_path))
    assert not out['_warnings'], out['_report']
    assert out['solution'] is None and Path(out['case_dir']) == tmp_path
    assert out['recipe'].wind_speed == 8.5 and out['recipe'].wind_direction_deg == 270
    plan = bridge.read_json_utf8(tmp_path / 'wind_prepared.json')
    assert plan['status'] == 'prepared' and not (tmp_path / 'wind_study.json').exists()
    assert [case['direction'] for case in plan['cases']] == [270, 45]
    for case in plan['cases']:
        sector = Model.from_bfjson(str(tmp_path / case['case'] / 'model.bfjson'))
        abl = next(s.boundary_condition for s in sector.surfaces if isinstance(s.boundary_condition, ABLInletBC))
        assert abl.reference_velocity == 8.5
        assert abl.flow_direction == wind_direction_to_flow_vector(case['direction'])
    for override in ({'_wind_speed_': 9}, {'_wind_dir_': 270}):
        out = _gh(monkeypatch, OUTDOOR, model_=source, run_=2, **override)
        assert out['_warnings'] and out['model'] is None
    assert source.to_dict() == before


def test_wind_study_one_request_and_one_wire_to_sampling(monkeypatch, tmp_path):
    source = _rose(monkeypatch)
    calls = []

    def cli(args, **kw):
        calls.append(args[1])
        batch = {'ok': True, 'status': 'complete', 'study_id': 'run_id',
                 'directions': [270, 45], 'case_dir': str(tmp_path),
                 'cases': [{'case': str(a), 'direction': a, 'reused': False} for a in [270, 45]]}
        if args[1] == 'wind-study':
            assert kw['ui_mode'] == 'silent' and '--write-only' not in args
            assert wind_settings(Model.from_bfjson(args[2]))['directions_deg'] == [270, 45]
            batch['manifest'] = str(tmp_path / 'wind_study.json')
            bridge.write_json_utf8(batch['manifest'], {'distro': 'Ubuntu-24.04', 'stage': True,
                                                       'study_id': batch['study_id']})
        else:
            assert args[1] == 'sample-wind' and args[args.index('--study-id') + 1] == 'run_id'
            batch['result_json'] = str(tmp_path / 'results.json')
        return _response(batch)

    monkeypatch.setattr(bridge, 'run_butterfly_cli', cli)
    out = _gh(monkeypatch, OUTDOOR, model_=source, _folder_=str(tmp_path), run_=2)
    assert not out['_warnings'], out['_report']
    assert isinstance(out['solution'], WindStudySolution)
    pp = _gh(monkeypatch, 'Run_PostProcess', _case_dir=out['solution'], _run=True)
    assert not pp['_warnings'], pp['_report']
    assert pp['directions'] == [270, 45] and calls == ['wind-study', 'sample-wind']
