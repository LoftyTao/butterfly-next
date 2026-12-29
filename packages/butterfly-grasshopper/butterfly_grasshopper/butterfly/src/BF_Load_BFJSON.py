# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Load a Butterfly Model or Butterfly object from a .bfjson file on disk.
_
Reads UTF-8 JSON safely in both IronPython 2.7 and CPython 3, deserializes via
butterfly.dictutil.dict_to_object or Model.from_dict, and checks Rhino document
units and tolerance alignment (matching "HB Load Objects").
-

    Args:
        _bfjson_file: File path to a .bfjson file previously created with
            "BF Dump BFJSON" or the Butterfly CLI.
        _load_: Optional boolean controlling loading. Defaults to True for
            immediate loading when wired. (Default: True).

    Returns:
        report: Reports, errors, warnings, etc.
        model: A Butterfly Model (or deserialized Butterfly object).
"""

ghenv.Component.Name = 'BF Load BFJSON'
ghenv.Component.NickName = 'LoadBFJSON'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '3 :: Serialize'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

import os

try:
    from butterfly.dictutil import dict_to_object
    from butterfly.model import Model
    from butterfly.typing import is_text
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.bridge import read_json_utf8
    from butterfly_grasshopper.diagnostics import (
        emit_error,
        format_idle_report,
        format_success_report,
        format_waiting_report,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.config import current_tolerance, units_system
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


model = None
_should_load = globals().get('_load_')

if (_bfjson_file is None and _should_load is False) or not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Load BFJSON',
        '_bfjson_file',
        'Connect a .bfjson file path (from BF Dump BFJSON or a File Path parameter) to _bfjson_file.',
    ))
elif not (_should_load is None or bool(_should_load)):
    print(format_idle_report(
        'BF Load BFJSON',
        'Set _load_ = True (or leave disconnected) to load the Butterfly .bfjson file.',
        ready_summary='Target file: {}'.format(_bfjson_file),
    ))
elif not is_text(_bfjson_file) or not os.path.isfile(_bfjson_file):
    emit_error(
        ghenv.Component,
        give_warning,
        'BF Load BFJSON',
        'BFJSON file not found: {}'.format(_bfjson_file),
        context='loading .bfjson',
    )
else:
    try:
        data = read_json_utf8(_bfjson_file)
        if data.get('type') == 'Model':
            model = Model.from_dict(data)
        else:
            model = dict_to_object(data)

        summary_lines = ['Loaded: {}'.format(model), 'Source: {}'.format(_bfjson_file)]
        if isinstance(model, Model):
            doc_units = units_system()
            if model.units != doc_units:
                msg = (
                    'Imported Model units "{}" differ from active Rhino document units "{}". '
                    'OpenFOAM CFD cases expect SI Meters.'
                ).format(model.units, doc_units)
                give_warning(ghenv.Component, msg)
                summary_lines.append('[WARN] {}'.format(msg))

            doc_tol = current_tolerance()
            if doc_tol and doc_tol > 0.0 and (model.tolerance / float(doc_tol)) >= 100.0:
                tol_msg = (
                    'Imported Model tolerance ({}) is significantly coarser than the '
                    'current Rhino document tolerance ({}).'
                ).format(model.tolerance, doc_tol)
                give_warning(ghenv.Component, tol_msg)
                summary_lines.append('[WARN] {}'.format(tol_msg))

        print(format_success_report(
            'BF Load BFJSON',
            summary_lines,
            next_step='Connect model to BF Visualize by BC, BF Validate Model, or BF Run OpenFOAM.',
        ))
    except Exception as exc:
        model = None
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Load BFJSON',
            exc,
            context='loading .bfjson',
        )
