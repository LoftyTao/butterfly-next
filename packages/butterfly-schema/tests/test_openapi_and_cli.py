"""Tests for JSON Schema export, OpenAPI 3.0.2 export, and CLI commands."""
import json
from click.testing import CliRunner

from butterfly_schema.cli import main
from butterfly_schema.geometry import Face3D
from butterfly_schema.model import BoundarySurface, Model
from butterfly_schema.openapi import (
    SCHEMA_VERSION,
    export_json_schema,
    export_openapi_schema,
    get_json_schema,
    get_openapi_schema,
)
from butterfly_schema.result import SimulationResult


def test_json_schema_and_openapi_export(tmp_path):
    js = get_json_schema(Model)
    assert js['title'] == 'Model'
    assert 'properties' in js
    assert 'surfaces' in js['properties']

    oa_flat = get_openapi_schema(inheritance=False)
    assert oa_flat['openapi'] == '3.0.2'
    assert oa_flat['info']['version'] == SCHEMA_VERSION
    schemas = oa_flat['components']['schemas']
    assert '$defs' not in schemas
    for name in (
        'Model', 'BoundarySurface', 'WallBC', 'ABLInletBC',
        'HumanRespirationBC', 'RecirculationBC', 'IndoorCO2Recipe',
        'KOmegaSST', 'UMCFModelProperties', 'SimulationResult', 'IAQResult',
    ):
        assert name in schemas

    oa_inh = get_openapi_schema(inheritance=True, add_discriminator=True)
    assert oa_inh['openapi'] == '3.0.2'
    assert 'Model' in oa_inh['components']['schemas']

    js_file = export_json_schema(tmp_path / 'butterfly_model.schema.json')
    oa_file = export_openapi_schema(tmp_path / 'butterfly_openapi.json')
    assert json.loads(js_file.read_text(encoding='utf-8'))['title'] == 'Model'
    assert json.loads(oa_file.read_text(encoding='utf-8'))['openapi'] == '3.0.2'


def test_cli_export_and_validate(tmp_path):
    runner = CliRunner()

    # export-json-schema to stdout
    res = runner.invoke(main, ['export-json-schema'])
    assert res.exit_code == 0, res.output
    parsed = json.loads(res.output)
    assert parsed['title'] == 'Model'

    # export-json-schema --openapi to file
    oa_out = tmp_path / 'openapi.json'
    res = runner.invoke(main, ['export-json-schema', '--openapi', '-f', str(oa_out)])
    assert res.exit_code == 0, res.output
    assert json.loads(oa_out.read_text(encoding='utf-8'))['openapi'] == '3.0.2'

    # export-openapi command
    res = runner.invoke(main, ['export-openapi'])
    assert res.exit_code == 0, res.output
    assert json.loads(res.output)['openapi'] == '3.0.2'

    # validate valid .bfjson
    model = Model(
        identifier='cli_test_model',
        surfaces=[
            BoundarySurface(
                identifier='floor',
                geometry=Face3D(boundary=[[0, 0, 0], [5, 0, 0], [5, 5, 0], [0, 5, 0]]),
            )
        ],
    )
    bfjson_path = tmp_path / 'valid.bfjson'
    bfjson_path.write_text(model.model_dump_json(indent=2), encoding='utf-8')

    res = runner.invoke(main, ['validate', str(bfjson_path), '--json-output'])
    assert res.exit_code == 0, res.output
    report = json.loads(res.output)
    assert report['valid'] is True
    assert report['identifier'] == 'cli_test_model'

    # validate invalid .bfjson (extra forbidden key + bad id)
    bad_path = tmp_path / 'invalid.bfjson'
    bad_path.write_text(
        json.dumps({'type': 'Model', 'identifier': '1bad-id', 'extra_bad': True}),
        encoding='utf-8',
    )
    res = runner.invoke(main, ['validate', str(bad_path), '--json-output'])
    assert res.exit_code == 1
    bad_report = json.loads(res.output)
    assert bad_report['valid'] is False
    assert len(bad_report['errors']) >= 1

    # validate SimulationResult with --result
    sim_res = SimulationResult(case_id='sim_01', converged=True)
    res_path = tmp_path / 'result.json'
    res_path.write_text(sim_res.model_dump_json(), encoding='utf-8')
    res = runner.invoke(main, ['validate', '--result', str(res_path)])
    assert res.exit_code == 0, res.output
    assert 'VALID SimulationResult' in res.output
