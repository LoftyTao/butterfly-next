"""Command Line Interface (CLI) for butterfly-schema."""
import json
import logging
import sys
import click
from pydantic import ValidationError

from .model import Model
from .openapi import SCHEMA_VERSION, get_json_schema, get_openapi_schema
from .result import SimulationResult


_logger = logging.getLogger(__name__)


@click.group()
@click.version_option(version=SCHEMA_VERSION)
def main():
    """Butterfly CFD Schema CLI (JSON Schema, OpenAPI 3.0.2, and .bfjson validation)."""
    pass


@main.command('export-json-schema')
@click.option(
    '--output-file', '-f',
    type=click.File('w', encoding='utf-8'),
    default='-',
    show_default=True,
    help='Output file path for the JSON Schema (defaults to stdout).'
)
@click.option(
    '--openapi', is_flag=True, default=False,
    help='Emit OpenAPI 3.0.2 schema instead of pure JSON Schema.'
)
@click.option(
    '--inheritance/--flat', default=False, show_default=True,
    help='When --openapi is set, emit inheritance-aware OpenAPI schemas.'
)
@click.option(
    '--indent', type=int, default=2, show_default=True,
    help='JSON indentation level.'
)
def export_json_schema_cmd(output_file, openapi, inheritance, indent):
    """Export Butterfly Model JSON Schema (or OpenAPI 3.0.2 schema)."""
    try:
        if openapi:
            payload = get_openapi_schema(inheritance=inheritance)
        else:
            payload = get_json_schema(Model)
        output_file.write(json.dumps(payload, indent=indent))
        output_file.write('\n')
    except Exception as exc:
        _logger.exception('Failed to export schema: %s', exc)
        click.echo(f'Error exporting schema: {exc}', err=True)
        sys.exit(1)


@main.command('export-openapi')
@click.option(
    '--output-file', '-f',
    type=click.File('w', encoding='utf-8'),
    default='-',
    show_default=True,
    help='Output file path for OpenAPI 3.0.2 JSON (defaults to stdout).'
)
@click.option(
    '--inheritance/--flat', default=False, show_default=True,
    help='Emit inheritance-aware OpenAPI schemas.'
)
@click.option(
    '--indent', type=int, default=2, show_default=True,
    help='JSON indentation level.'
)
def export_openapi_cmd(output_file, inheritance, indent):
    """Export OpenAPI 3.0.2 schema for Butterfly models."""
    try:
        payload = get_openapi_schema(inheritance=inheritance)
        output_file.write(json.dumps(payload, indent=indent))
        output_file.write('\n')
    except Exception as exc:
        _logger.exception('Failed to export OpenAPI schema: %s', exc)
        click.echo(f'Error exporting OpenAPI schema: {exc}', err=True)
        sys.exit(1)


@main.command('validate')
@click.argument(
    'model_file',
    type=click.Path(exists=True, file_okay=True, dir_okay=False, resolve_path=True),
)
@click.option(
    '--result', is_flag=True, default=False,
    help='Validate against SimulationResult schema instead of Model.'
)
@click.option(
    '--json-output', is_flag=True, default=False,
    help='Emit structured JSON validation report to stdout.'
)
def validate_cmd(model_file, result, json_output):
    """Validate a .bfjson file against the Butterfly Pydantic v2 schema."""
    target_cls = SimulationResult if result else Model
    try:
        with open(model_file, 'r', encoding='utf-8') as fh:
            data = json.load(fh)
        obj = target_cls.model_validate(data)
    except (json.JSONDecodeError, OSError) as exc:
        report = {
            'valid': False,
            'file': model_file,
            'schema': target_cls.__name__,
            'errors': [{'msg': str(exc)}],
        }
        if json_output:
            click.echo(json.dumps(report, indent=2))
        else:
            click.echo(f'INVALID ({model_file}): {exc}', err=True)
        sys.exit(1)
    except ValidationError as exc:
        report = {
            'valid': False,
            'file': model_file,
            'schema': target_cls.__name__,
            'errors': exc.errors(include_url=False),
        }
        if json_output:
            click.echo(json.dumps(report, indent=2))
        else:
            click.echo(f'INVALID ({model_file}): {exc.error_count()} validation error(s)', err=True)
            click.echo(str(exc), err=True)
        sys.exit(1)

    obj_id = obj.case_id if result else obj.identifier
    report = {
        'valid': True,
        'file': model_file,
        'schema': target_cls.__name__,
        'identifier': obj_id,
        'schema_version': SCHEMA_VERSION,
    }
    if json_output:
        click.echo(json.dumps(report, indent=2))
    else:
        click.echo(f'VALID {target_cls.__name__} "{obj_id}" ({model_file})')


if __name__ == '__main__':
    main()
