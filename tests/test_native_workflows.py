"""General native folders, region operations and time series can be used independently."""
import importlib
import json
from pathlib import Path
import sys

import pytest

from butterfly.probe import ProbeCloud
from butterfly_grasshopper.workflowutil import case_steps, case_value, run_workflow
from butterfly_openfoam import workflow
from butterfly_openfoam.case_steps import parse_step, prepare, validate_steps
from butterfly_openfoam.dialect import get_dialect


ROOT = Path(__file__).resolve().parents[1]


def test_region_groups_are_explicit_and_ordered():
    cmds = ['blockMesh -region {region}\ncheckMesh -region {region}']
    steps = case_steps(cmds, ['liquid', 'insert'], True)
    assert steps == ['blockMesh -region liquid', 'checkMesh -region liquid',
                     'blockMesh -region insert', 'checkMesh -region insert']
    assert validate_steps(steps)[1] == ['checkMesh', '-region', 'liquid']
    assert case_steps(cmds, ['insert'], False) == []
    with pytest.raises(ValueError):
        case_steps(cmds, [], True)
    setting = case_value('system/fvSolution', 'SIMPLE/nNonOrthogonalCorrectors', 2)
    assert parse_step(setting)[-1] == '2'
    assert parse_step('uniform 0/core/T 300')[-1] == '300'
    assert parse_step('uniform 0/U 1 -2 0')[-3:] == ['1', '-2', '0']


@pytest.mark.parametrize('line', [
    'run application', 'rm constant/abc', 'blockMesh -case /opt/elsewhere',
    'blockMesh -lib example', 'copy ../system system/backup', 'move system /tmp/work',
    'copy system/thing system/thing/other', 'topoSet -dict system/../not_here',
    'copy constant/a constant/a', 'set system/controlDict endTime nan',
    'set system/controlDict endTime 1;echo', 'hydrostatic air 100000 -123 4',
    'blockMesh -region side;echo', 'move system/f1 foo/escaped',
    'uniform 0/U 1 2', 'uniform system/foo 8', 'uniform 0/air/U nan 0 0',
])
def test_case_steps_reject_unknown_commands_flags_and_unsafe_paths(line):
    with pytest.raises(ValueError):
        parse_step(line)


def test_write_only_native_copy_never_mutates_template(tmp_path, monkeypatch):
    src, stage = tmp_path / 'source', tmp_path / 'stage'
    for name in ('system', '0', 'constant', '1000', 'dynamicCode'):
        (src/name).mkdir(parents=True)
    original = src/'system/controlDict'
    original.write_text('endTime 500;')
    stage.mkdir()
    monkeypatch.chdir(stage)
    plan = dict(template=str(src), solver='incompressibleFluid', settings=[], steps=['blockMesh'])
    prepare(plan, 'write')
    assert {p.name for p in stage.iterdir()} == {'system', '0', 'constant'}
    (stage/'system/controlDict').write_text('endTime 10;')
    assert original.read_text() == 'endTime 500;'
    with pytest.raises(FileExistsError):
        prepare(plan, 'write')


def test_uniform_field_commands_preserve_precision_and_group_vectors(monkeypatch):
    from butterfly_openfoam import case_steps as runner
    calls = []
    monkeypatch.setattr(runner, '_run', lambda args, log: calls.append(args))
    for n, cmd in enumerate(('uniform 0/air/U 2 0 -0.2', 'uniform 0/T 286.5572',
                             'set system/controlDict deltaT 0.000000125')):
        runner._operate(parse_step(cmd), n)
    assert calls[0][5] == 'uniform (2 0 -0.2)'
    assert calls[1][5] == 'uniform 286.5572'
    assert all(args[-2:] == ['-writePrecision', '15'] for args in calls)


def test_time_selection_is_numeric_and_excludes_zero(tmp_path):
    for value in ('0', '1', '1.2', '1e-3', '12', '3', 'constant', 'system', 'log.1'):
        (tmp_path / value).mkdir()
    assert workflow._times(tmp_path) == ['1e-3', '1', '1.2', '3', '12']
    assert workflow._times(tmp_path, 'latest') == ['12']
    assert workflow._times(tmp_path, [12, .001, 12]) == ['1e-3', '12']
    with pytest.raises(ValueError):
        workflow._times(tmp_path, [0])
    with pytest.raises(ValueError):
        workflow._times(tmp_path, [7])


def test_native_run_uses_explicit_timeout_or_solver_stop(tmp_path, monkeypatch):
    from butterfly_openfoam.wsl import WSLConfig
    assert WSLConfig.from_dict(WSLConfig(default_timeout=None).to_dict()).default_timeout is None
    assert WSLConfig.from_dict({}).default_timeout == 3600
    request = tmp_path/'case.json'
    request.write_text('{}')
    monkeypatch.setattr(workflow, 'run_with_ui', lambda monitor, ui, call, **kw: call())
    monkeypatch.setattr(workflow, 'run_case', lambda path, plan, action, config, monitor:
                        config.default_timeout)
    def run(action, timeout=None):
        return workflow.execute_workflow(workflow.run_case, request, tmp_path, action,
                                         'Ubuntu-24.04', 'silent', None, timeout)
    assert run('solve') is None
    assert run('solve', 172800.) == 172800.
    assert run('prepare') == 86400
    with pytest.raises(ValueError):
        run('solve', float("nan"))


def test_two_sample_formats_and_holes(tmp_path):
    points = [(0,0,0), (1,0,0), (2,0,0)]
    for version in ('12', '13'):
        data = get_dialect('foundation_v' + version).build_sets_function_object(
            'bfProbeSeries', ['U', 'p'], points).to_string()
        assert ('sets\n{' if version == '13' else 'sets\n(') in data
        assert 'points' in data
    cloud = ProbeCloud.from_points('line', points, fields=('U', 'omegaZ'))
    for label in ('2', '3'):
        d = tmp_path/'postProcessing/liquid/bfProbeSeries'/label
        d.mkdir(parents=True)
        (d/'line.xy').write_text(
            '# x y z U_x U_y U_z vorticity_x vorticity_y vorticity_z\n'
            '2 0 0 3 0 0 1 1 -7\n0 0 0 1 0 0 1 1 5\n')
    frames = workflow.collect_series(tmp_path, cloud, ['2', '3'], 'liquid')
    assert [r['valid'] for r in frames] == [2, 2]
    for row in frames:
        frame = json.loads((tmp_path/row['file']).read_text())['probe_results']['line']
        assert frame['time_step'] == row['time']
        assert frame['fields']['omegaZ'] == [5., None, -7.]
        assert frame['fields']['U'][2] == [3., 0., 0.]


def test_dormant_workflows_and_write_veto(monkeypatch):
    class Component:
        Message = ''

    def refuse(*args, **kwargs):
        raise AssertionError('An idle component must not dispatch a CLI request')

    monkeypatch.setattr('butterfly_grasshopper.workflowutil.dispatch', refuse)
    for mode, write in ((None, None), (0, None), (True, False), (2, False)):
        assert run_workflow(Component(), 'run-case', {'a': 1}, None, mode, write) is None


def test_ham_replicas_generate_fresh_of13_inputs(tmp_path, monkeypatch):
    from butterfly_schema.model import Model as SchemaModel
    from butterfly_umcf.ham import write_ham_case
    monkeypatch.syspath_prepend(str(ROOT / 'examples/openfoam/umcf'))
    plans = importlib.import_module('plans')
    assert len(plans.TUTORIALS) == 6
    for name in plans.TUTORIALS:
        for fine in (True, False):
            model = plans.plan(name, 8, fine)
            assert model['type'] == 'Model'
            assert 'template' not in model and 'steps' not in model
            SchemaModel.model_validate(model)
            root = tmp_path / name / str(fine)
            steps = validate_steps(write_ham_case(model, root))
            text = (root/'system/controlDict').read_text()
            assert 'application bfUrbanHAM;' in text and 'endTime 28800;' in text
            assert 'functions' not in text and 'runTimeModifiable true;' in text
            district = name.startswith('wind')
            assert 'maxFluidIteration {};'.format(2000 if district else 1000) in text
            if 'HAM' in name:
                inlet = 'west' if district else 'inlet'
                assert 'humidityReferencePatch {};'.format(inlet) in text
            else:
                assert 'humidityReferencePatch' not in text
            air = (root/'system/air/fvSolution').read_text()
            controls = air.split('residualControl')[1].split('{')[1].split('}')[0]
            targets = {k.strip('"'): float(v.rstrip(';')) for k, v in
                       (line.split() for line in controls.splitlines() if line.strip())}
            expected = {'p_rgh': 1e-3, 'U': 1e-4, '(h|e)': 1e-4, 'w': 1e-4,
                        '(k|epsilon|omega)': 1e-4}
            if name.endswith('_veg'):
                expected['Tl'] = 1e-4
            assert targets == expected
            ras = (root/'constant/air/momentumTransport').read_text().split()
            assert ras[ras.index('RASModel')+1] == ('realizableKE;' if district else 'kEpsilon;')
            assert float(ras[ras.index('nutMaxCoeff')+1].rstrip(';')) == (1e7 if district else 1e6)
            assert steps[0][0] == 'blockMesh'
            assert any(s[0] == 'calcLAI' for s in steps) == name.endswith('_veg')
            assert any(s[0] == 'viewFactorsGen' for s in steps) == ('HAM' in name)
            assert any(s[0] == 'hydrostatic' for s in steps)
            if name.endswith('_grass'):
                assert 'LAI 2;' in (root/'constant/air/grassProperties').read_text()
            if name.endswith('_veg'):
                assert 'transform none;' in (root/'system/vegetation/changeDictionaryDict').read_text()
                assert 'LAD 1);' in (root/'system/air/setFieldsDict').read_text()
            if name.startswith('wind'):
                assert 'blending true;' not in text
                assert (root/'0/air/U').read_text().count('pressureInletOutletVelocity') == 3
                assert (root/'0/air/T').read_text().count('uniformFixedValue') == 5
                assert (root/'0/air/w').read_text().count('uniformFixedValue') == 4
                assert 'cellZone all;' in (root/'system/air/fvConstraints').read_text()
                ext = (root/'system/ground/extrudeMeshDict_ground_layer1').read_text()
                assert 'nLayers' in ext.split('linearNormalCoeffs')[1]
            ham_regions = ((model.get('properties') or {}).get('umcf') or {}).get('ham', {}).get('regions', [])
            for reg in ham_regions:
                assert (root/'0'/reg['name']/'pc').is_file()
                assert (root/'0'/reg['name']/'ws').is_file()
            with pytest.raises(FileExistsError):
                write_ham_case(model, root)
    with pytest.raises(ValueError):
        workflow._environment('foundation_v12')


def test_ham_explicit_settings_override_only_requested_fields(tmp_path, monkeypatch):
    from butterfly_umcf.ham import write_ham_case
    monkeypatch.syspath_prepend(str(ROOT / 'examples/openfoam/umcf'))
    plans = importlib.import_module('plans')
    model = plans.build_model('windAroundBuildings_CFDHAM', iterations=17)
    model.properties.umcf.weather.wind_dir = 90.0
    ss = model.solver_settings
    ss.residual_controls.update({'k': 3e-5, 'epsilon': 7e-5})
    ss.linear_tolerance = 1e-11
    write_ham_case(model.to_dict(), tmp_path)
    control = (tmp_path/'system/controlDict').read_text()
    assert 'maxFluidIteration 17;' in control
    assert 'humidityReferencePatch east;' in control
    air = (tmp_path/'system/air/fvSolution').read_text()
    assert air.count('1e-11;') == 3
    criteria = air.split('residualControl')[1].split('}')[0].split()
    for k, v in {'k': 3e-5, 'epsilon': 7e-5, 'p_rgh': 1e-3, 'U': 1e-4}.items():
        assert float(criteria[criteria.index(k)+1].rstrip(';')) == v


def test_ham_inputs_drive_mesh_weather_and_physics(tmp_path, monkeypatch):
    from butterfly_umcf.ham import write_ham_case
    monkeypatch.syspath_prepend(str(ROOT / 'examples/openfoam/umcf'))
    plans = importlib.import_module('plans')
    model = plans.build_model('streetCanyon_CFDHAM_grass')
    model.properties.umcf.weather.temp_offset = 2.0
    model.properties.umcf.weather.wind_speed = 4.0
    # Raise both building boxes from 10 m to 12 m on the Butterfly Model
    for s in model.surfaces:
        if s.identifier.startswith(('bldg_west', 'bldg_east')):
            s.scale(1.0)
    # Build fresh 12m canyon boxes
    from butterfly.boundarycondition import WallBC
    from butterfly.face import Face
    b12 = plans._box_faces('bldg_west', 50.0, 100.0, 0.0, 60.0, 150.0, 12.0) + \
          plans._box_faces('bldg_east', 70.0, 100.0, 0.0, 80.0, 150.0, 12.0)
    model._surfaces = b12
    model.properties.umcf.grass.features['street_grass'].leaf_area_index = 3.0
    model.properties.umcf.ham.regions[0].materials[0].density = 1234.0
    write_ham_case(model, tmp_path)
    assert 'Uref                 4;' in (tmp_path/'0/air/include/ABLConditions').read_text()
    assert '288.5572' in (tmp_path/'0/air/Tambient').read_text()
    assert 'LAI 3;' in (tmp_path/'constant/air/grassProperties').read_text()
    assert 'rho 1234;' in (tmp_path/'constant/street/transportProperties').read_text()
    for region in ('air', 'windward', 'leeward'):
        assert ' 12)' in (tmp_path/'system'/region/'blockMeshDict').read_text()
    assert ' 12.5)' in (tmp_path/'system/leeward/topoSetDict').read_text()


def test_one_reported_sample_cannot_paint_across_a_wall():
    from butterfly_openfoam.postprocess_parser import SampledSetData, align_samples_to_query_points
    outside, fluid = (.2499999, .2, .005), (.2500001, .2, .005)
    sample = SampledSetData([fluid], {'p': [.014]})
    result = align_samples_to_query_points([outside, fluid, fluid], sample)
    assert result.out_of_domain_indices == [0]
    assert result.fields['p'][1:] == [.014, .014]
    assert workflow._needs_coordinate_precision([outside, fluid])
    assert workflow._needs_coordinate_precision([(178512., 0., 0.)])
    assert not workflow._needs_coordinate_precision([fluid, fluid, (1,0,0)])


@pytest.mark.parametrize('during_setup', [False, True])
def test_empty_series_frame_preserves_all_fields_and_does_not_hide_typos(tmp_path, during_setup):
    cloud = ProbeCloud('section', [(.2,.2,.005),(.201,.2,.005)], fields=('U','p','omegaZ'))
    log = tmp_path / 'log.series'
    notice = 'Sample set section has zero points.\n'
    fields = 'Time = 550s\nReading fields:\n    volScalarFields: p\n    volVectorFields: vorticity U\n'
    log.write_text((notice + fields if during_setup else fields + notice) + 'End\n')
    entries = workflow.collect_series(tmp_path, cloud, ['550'])
    assert entries[0]['valid'] == 0 and entries[0]['total'] == 2
    record = json.loads((tmp_path/entries[0]['file']).read_text())['probe_results']['section']
    assert record['fields']['p'] == record['fields']['omegaZ'] == [None,None]
    assert record['fields']['U'] == [None, None]  # one null per missing vector in BFJSON
    assert len(record['points']) == 2
    log.write_text(log.read_text().replace('volScalarFields: p', 'volScalarFields: T'))
    with pytest.raises(ValueError, match='Missing fields'):
        workflow.collect_series(tmp_path, cloud, ['550'])


def test_split_field_files_are_combined_by_coordinates_even_at_equal_count(tmp_path):
    from butterfly_openfoam.postprocess_parser import parse_sets_directory
    (tmp_path/'line_p.xy').write_text('# x y z p\n0 0 0 1\n2 0 0 3\n')
    (tmp_path/'line_U.xy').write_text('# x y z U_x U_y U_z\n2 0 0 3 0 0\n0 0 0 1 0 0\n')
    result = parse_sets_directory(tmp_path, set_name='line')
    assert len(result.points) == 2
    assert result.fields['p'] == [v[0] for v in result.fields['U']]


@pytest.mark.wsl_live
def test_coupled_ham_generated_case_live(tmp_path, monkeypatch):
    from butterfly_openfoam.wsl import WSLConfig, detect_environment, run_command
    from butterfly_umcf.ham import HAM_ROOT, run_ham
    cfg = WSLConfig()
    env = detect_environment(cfg)
    if not env.openfoam_available or env.openfoam_version != '13':
        pytest.skip('Requires Foundation 13')
    if run_command('test -x "{}/bin/bfUrbanHAM"'.format(HAM_ROOT),
                   config=cfg, check=False).returncode:
        pytest.skip('Build the OF13 HAM solver first')
    monkeypatch.syspath_prepend(str(ROOT / 'examples/openfoam/umcf'))
    plans = importlib.import_module('plans')
    model = plans.build_model('streetCanyon_CFDHAM_grass', iterations=10)
    b11 = plans._box_faces('bldg_west', 50.0, 100.0, 0.0, 60.0, 150.0, 11.0) + \
          plans._box_faces('bldg_east', 70.0, 100.0, 0.0, 80.0, 150.0, 11.0)
    model._surfaces = b11
    model.properties.umcf.grass.features['street_grass'].leaf_area_index = 2.5
    result = run_ham(tmp_path/'generated', model, config=cfg)
    assert result['times'] == ['3600']
    assert all(r['passed'] for r in result['mesh'].values())
    for field in ('air/U', 'air/T', 'air/w', 'street/Ts', 'street/pc', 'street/ws'):
        assert (tmp_path/'generated/3600'/(field+'.gz')).is_file()


@pytest.mark.wsl_live
def test_ham_uniform_humidity_requires_homogeneous_equation(tmp_path, monkeypatch):
    """A wall and inlet agree only in hour two. Keep both nonuniform solutions."""
    import gzip
    import re
    from butterfly_openfoam.wsl import WSLConfig, detect_environment, run_command
    from butterfly_umcf import ham

    cfg = WSLConfig()
    env = detect_environment(cfg)
    if not env.openfoam_available or env.openfoam_version != '13':
        pytest.skip('Requires Foundation 13')
    if run_command('test -x "{}/bin/bfUrbanHAM"'.format(ham.HAM_ROOT),
                   config=cfg, check=False).returncode:
        pytest.skip('Build the OF13 HAM solver first')

    monkeypatch.syspath_prepend(str(ROOT / 'examples/openfoam/umcf'))
    plans = importlib.import_module('plans')
    model = plans.build_model('streetCanyon_CFD', hours=3, iterations=4)
    model.properties.umcf.humidity_reference_patch = 'inlet'
    # The fixed wall humidity in this air-only example is 0.008.
    weather = list(ham.ZURICH_SUMMER_24H['wambient'])
    weather[1:4] = [0.007, 0.008, 0.007]
    monkeypatch.setitem(ham.ZURICH_SUMMER_24H, 'wambient', weather)
    case = tmp_path/'humidity'
    ham.run_ham(case, model, config=cfg)
    log = (case/'log.bfUrbanHAM').read_text(errors='replace')
    hours = log.split('air region solution ended in')[:-1]
    assert len(hours) == 3
    marker = 'uniform inlet solution satisfies the source-free steady equation exactly'
    assert [marker in hour for hour in hours] == [False, True, False]
    residuals = [float(x) for x in re.findall('Solving for w, Initial residual = ([^,]+)', hours[1])]
    assert residuals[0] > 0 and residuals[-1] == 0
    for step in (3600, 7200, 10800):
        with gzip.open(case/str(step)/'air/w.gz', 'rt') as stream:
            internal = stream.read().split('internalField')[1].split(';')[0].split()
        if step == 7200:
            assert internal == ['uniform', '0.008']
        else:
            assert internal[0] == 'nonuniform'
