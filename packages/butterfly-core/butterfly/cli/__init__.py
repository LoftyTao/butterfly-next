# coding: utf-8
"""Command Line Interface (CLI) entry point for butterfly-core and extensions.

Extensions register their Click command groups via::

    from butterfly.cli import main
    main.add_command(openfoam)
"""
import json
import sys
import click

import butterfly
from butterfly.config import folders
from butterfly.logutil import get_logger
from butterfly.model import Model

_logger = get_logger(__name__)


@click.group()
@click.version_option(version=butterfly.__version__, prog_name='butterfly')
def main():
    """Butterfly CFD Command Line Interface (Ladybug Tools SDK)."""
    pass


@main.command('info')
@click.option(
    '--output-file', '-f',
    help='Optional file path to write JSON info (default: stdout).',
    type=click.File('w'),
    default='-',
    show_default=True,
)
def info(output_file):
    """Output JSON information on butterfly-core configuration and loaded extensions."""
    try:
        payload = {
            'version': butterfly.__version__,
            'extensions': sorted(butterfly.extensions.keys()),
            'config': folders.to_dict(),
        }
        output_file.write(json.dumps(payload, indent=2) + '\n')
    except Exception as exc:
        _logger.exception('Failed to retrieve butterfly info: {}'.format(exc))
        click.echo('Error: {}'.format(exc), err=True)
        sys.exit(1)


@main.command('validate')
@click.argument(
    'model-file',
    type=click.Path(exists=True, file_okay=True, dir_okay=False, resolve_path=True),
)
@click.option(
    '--check-watertight/--no-check-watertight',
    default=True,
    show_default=True,
    help='Include geometry watertightness diagnostics in the validation report.',
)
@click.option(
    '--output-file', '-f',
    help='Optional file path to write JSON validation report (default: stdout).',
    type=click.File('w'),
    default='-',
    show_default=True,
)
def validate(model_file, check_watertight, output_file):
    """Validate a Butterfly .bfjson model file."""
    try:
        model = Model.from_bfjson(model_file)
        errors = model.check_all()
        diagnostics = model.check_watertightness() if check_watertight else None
        report = {
            'valid': len(errors) == 0,
            'identifier': model.identifier,
            'study_type': model.study_type,
            'units': model.units,
            'n_surfaces': len(model.surfaces),
            'n_zones': len(model.zones),
            'errors': errors,
            'geometry_diagnostics': diagnostics,
        }
        output_file.write(json.dumps(report, indent=2) + '\n')
        if errors:
            sys.exit(1)
    except SystemExit:
        raise
    except Exception as exc:
        _logger.exception('Validation failed: {}'.format(exc))
        click.echo('Validation error: {}'.format(exc), err=True)
        sys.exit(1)


@main.group('translate')
def translate():
    """Translate between Butterfly .bfjson and sibling LBT formats."""
    pass


@translate.command('from-hbjson')
@click.argument(
    'hbjson-file',
    type=click.Path(exists=True, file_okay=True, dir_okay=False, resolve_path=True),
)
@click.option(
    '--mode', '-m',
    type=click.Choice(['indoor', 'outdoor', 'umcf']),
    default='indoor',
    show_default=True,
    help='Target CFD study mode.',
)
@click.option(
    '--include-shades/--no-shades',
    default=True,
    show_default=True,
    help='Include Honeybee shades in the Butterfly model.',
)
@click.option(
    '--output-file', '-f',
    help='Output .bfjson file path (default: stdout).',
    type=click.File('w'),
    default='-',
    show_default=True,
)
def from_hbjson(hbjson_file, mode, include_shades, output_file):
    """Translate a Honeybee .hbjson file into a Butterfly .bfjson model (SI meters)."""
    try:
        try:
            from honeybee.model import Model as HBModel
        except ImportError as imp_err:
            raise ImportError(
                'honeybee-core is required for "translate from-hbjson": {}'.format(imp_err)
            )
        hb_model = HBModel.from_hbjson(hbjson_file)
        bf_model = Model.from_honeybee(hb_model, mode=mode, include_shades=include_shades)
        output_file.write(json.dumps(bf_model.to_dict(), indent=2) + '\n')
    except Exception as exc:
        _logger.exception('HBJSON translation failed: {}'.format(exc))
        click.echo('Translation error: {}'.format(exc), err=True)
        sys.exit(1)


if __name__ == '__main__':
    main()
