"""Verify parametric UMCF tutorial replicas and pure-Python SDK flow examples."""
from importlib import import_module
import json
from pathlib import Path
import re
import sys
import zlib

import pytest

from butterfly_grasshopper.manifest import build_catalog

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples' / 'grasshopper'
GH = ROOT / 'packages' / 'butterfly-grasshopper' / 'butterfly_grasshopper'

UMCF_TUTORIAL_FILES = (
    'umcf_tutorials/01_streetCanyon_CFD.gh',
    'umcf_tutorials/02_streetCanyon_CFDHAM.gh',
    'umcf_tutorials/03_streetCanyon_CFDHAM_grass.gh',
    'umcf_tutorials/04_streetCanyon_CFDHAM_veg.gh',
    'umcf_tutorials/05_windAroundBuildings_CFDHAM.gh',
    'umcf_tutorials/06_windAroundBuildings_CFDHAM_veg.gh',
)


def test_generic_component_and_case_boundaries(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / 'examples/openfoam/umcf'))
    plans = import_module('plans')
    components = build_catalog()['components']
    names = {item['Name'] for item in components}
    assert len(names) == len(components) == 70
    assert len(list(EXAMPLES.rglob('*.gh'))) == 38
    assert not any('Cylinder' in name or 'Tutorial' in name for name in names)
    for c in components:
        script = (GH / c['source_path']).read_text(encoding='utf-8')
        assert not any(k in script for k in plans.TUTORIALS)


@pytest.mark.parametrize('rel_path', UMCF_TUTORIAL_FILES)
def test_umcf_tutorial_definitions_are_native_and_parametric(rel_path):
    path = EXAMPLES / rel_path
    raw = zlib.decompress(path.read_bytes(), -15)
    nodes = re.findall(rb"ghenv\.Component\.Name = '(BF [^'\r\n]+)'", raw)
    for required in (
        b'BF Model',
        b'BF UMCF Weather',
        b'BF UMCF Properties',
        b'BF Run UMCF',
        b'BF Post Probe Grid',
        b'BF Probe Series',
        b'BF Load Probe Result',
    ):
        assert nodes.count(required) == 1, (rel_path, required)
    if 'streetCanyon' in rel_path:
        assert b'BF Room' in nodes, (rel_path, 'missing BF Room')
    else:
        assert b'BF Face' in nodes, (rel_path, 'missing BF Face')
    assert not set(nodes).intersection((
        b'BF HAM Mesh', b'BF HAM Recipe', b'BF HAM Weather',
        b'BF Case Recipe', b'BF Case Steps', b'BF Case Value',
    ))
    has_ham = 'HAM' in rel_path
    assert (b'BF HAM Set' in nodes) == has_ham
    if 'windAroundBuildings' in rel_path:
        assert b'BF HAM Material' in nodes
    if rel_path.endswith('06_windAroundBuildings_CFDHAM_veg.gh'):
        assert b'BF HAM Region' in nodes
    assert (b'BF UMCF Surface Props' in nodes) == ('_grass' in rel_path)
    assert (b'BF UMCF Vegetation' in nodes) == ('_veg' in rel_path)
    assert b'LB Preview VisualizationSet' in raw
    assert b'Scribble' in raw


@pytest.mark.parametrize('shape,mean,step,count', [
    ('open', 0.2, None, 4510),
    ('circle', 0.2, None, 14000),
    ('square', 0.2, None, 14000),
    ('circle', 1.0, 0.002, 14000),
])
def test_same_sdk_inputs_allow_different_channel_geometries(monkeypatch, shape, mean, step, count):
    monkeypatch.syspath_prepend(str(EXAMPLES.parent / 'openfoam'))
    from channel_inputs import build_model, section
    from butterfly.model import Model
    from butterfly_schema.model import Model as Schema

    model = build_model(shape, mean=mean, step=step)
    Schema.model_validate(model.to_dict())
    m = Model.from_dict(model.to_dict())
    assert m.mesh_settings.extrusion.cell_count == count
    assert (m.solver_settings.force_coefficients is None) == (shape == 'open')
    assert m.solver_settings.steady == (step is None)
    assert m.check_watertightness()['is_watertight']
    assert len(section(m).points) == 9020
    assert len(section(m, 15, 9).points) == 135


@pytest.mark.wsl_live
def test_general_case_copy_and_dense_solid_mask_live(tmp_path, monkeypatch):
    from butterfly_openfoam.wsl import detect_environment, WSLConfig
    from butterfly_openfoam.workflow import solve_model, run_case, sample_series
    from butterfly.probe import ProbeCloud

    cfg = WSLConfig()
    env = detect_environment(cfg)
    if not (env.wsl_available and env.openfoam_available and env.openfoam_version == '13'):
        pytest.skip('OpenFOAM Foundation 13 on WSL is unavailable')
    monkeypatch.syspath_prepend(str(EXAMPLES.parent / 'openfoam'))
    from channel_inputs import build_model

    model = build_model('square', end=5)
    original = tmp_path / 'source'
    solve_model(original, model.to_dict(), action='write', config=cfg)
    path = original / 'system/controlDict'
    before = path.read_bytes()
    result = run_case(
        tmp_path / 'case',
        dict(
            template=str(original),
            solver='incompressibleFluid',
            settings=['set system/controlDict endTime 10'],
            steps=['blockMesh'],
        ),
        config=cfg,
    )
    assert result['stage'] == 'solved'
    assert result['mesh']['default'] == {'passed': True, 'cells': 14000}
    assert before == path.read_bytes() and not (original / 'constant/polyMesh').exists()
    control = Path(result['case_dir']) / 'system/controlDict'
    solver_dict = control.read_bytes()
    assert b'bfProbeSeries' not in solver_dict
    for name, coords, expected in [
        ('mask', [0.2499999, 0.2500001, 0.30], 2),
        ('void', [0.19, 0.20], 0),
    ]:
        cloud = ProbeCloud('section', [(x, 0.2, 0.005) for x in coords], fields=['U', 'p', 'omegaZ'])
        frames = sample_series(
            tmp_path / name,
            dict(case_dir=result['case_dir'], probe_cloud=cloud.to_dict(), times='all'),
            config=cfg,
        )['frames']
        assert [f['time'] for f in frames] == [5, 10]
        for frame in frames:
            item = json.loads((tmp_path / name / frame['file']).read_text())['probe_results']['section']
            assert frame['valid'] == expected
            assert [x is not None for x in item['fields']['U']] == (
                [False, True, True] if expected else [False, False]
            )
    assert control.read_bytes() == solver_dict
