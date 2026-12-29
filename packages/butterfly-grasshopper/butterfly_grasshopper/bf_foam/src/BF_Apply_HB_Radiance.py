# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Map Honeybee-Radiance .ill or .res solar irradiance onto Butterfly CFD or UMCF
surfaces.
_
Reads Radiance irradiance results (file path at a selected HOY or per-surface
dictionary), computes absorbed shortwave flux q = alpha * I using each
BoundarySurface's solar_absorptance, updates WallBC.heat_flux_w_m2, and
optionally populates UMCF solarLoadProperties identically in IronPython 2.7 and
CPython 3.
-

    Args:
        _model: A Butterfly Model to receive solar irradiance loads (duplicated
            before modification).
        _res_file: File path to a Radiance .ill or .res irradiance file, or a
            dictionary mapping surface identifiers to incident irradiance in
            W/m2. Leave empty to pass through the model unchanged.
        _patches_: Optional list of target Butterfly surface identifiers used
            when mapping a single .res or .ill file.
        _hoy_: Optional zero-based integer Hour of Year column index for annual
            .ill matrices. (Default: 0).
        _apply_umcf_: Boolean to also populate UMCF solarLoadProperties
            metadata on the model. (Default: True).

    Returns:
        report: Reports, errors, warnings, etc.
        model: Updated duplicate Butterfly Model with solar heat flux BCs.
        irradiance: List of mapped incident irradiance values in W/m2.
"""

ghenv.Component.Name = 'BF Apply HB Radiance'
ghenv.Component.NickName = 'ApplyHBRadiance'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '9 :: Coupling & Comfort'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

import os

try:
    from butterfly.boundarycondition import WallBC
    from butterfly.typing import is_text
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.bridge import read_text_utf8
    from butterfly_grasshopper.diagnostics import (
        emit_error,
        format_success_report,
        format_waiting_report,
        format_warning_report,
    )
    from butterfly_grasshopper.umcfutil import apply_umcf_solar_loads
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


def _read_radiance_file(path, hoy_idx=0):
    """Read Radiance ASCII/UTF-8 .res or .ill file (single-column or annual matrix)."""
    vals = []
    content = read_text_utf8(path)
    for line in content.splitlines():
        s = line.strip()
        if not s or s.startswith('#'):
            continue
        parts = s.split()
        if not parts:
            continue
        if len(parts) == 1:
            vals.append(float(parts[0]))
        elif hoy_idx < len(parts):
            vals.append(float(parts[hoy_idx]))
        else:
            vals.append(float(parts[0]))
    return vals


model = None
irradiance = []

if _res_file is None and _model is not None:
    model = _model.duplicate()
    print('No Radiance source connected. Passing through the original boundary conditions.')
elif not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Apply HB Radiance',
        ['_model', '_res_file'],
        'Connect a Butterfly Model to _model and a Radiance .ill/.res file path (or {patch_name: W/m2} dict) to _res_file.',
    ))
else:
    model = _model.duplicate()
    try:
        hoy_idx = int(_hoy_) if _hoy_ is not None else 0
        apply_umcf = True if _apply_umcf_ is None else bool(_apply_umcf_)

        surface_map = {}
        irradiance = []
        valid_source = True

        if isinstance(_res_file, dict):
            for k, v in _res_file.items():
                surface_map[str(k)] = float(v)
                irradiance.append(float(v))
        elif is_text(_res_file) and os.path.isfile(_res_file):
            irradiance = _read_radiance_file(_res_file, hoy_idx=hoy_idx)
            mean_irr = sum(irradiance) / float(len(irradiance)) if irradiance else 0.0
            target_ids = [str(p) for p in _patches_] if _patches_ else [s.identifier for s in model.surfaces]
            for idx, pid in enumerate(target_ids):
                surface_map[pid] = irradiance[idx] if len(irradiance) == len(target_ids) else mean_irr
        else:
            valid_source = False
            emit_error(
                ghenv.Component,
                give_warning,
                'BF Apply HB Radiance',
                'Radiance .ill/.res file not found or invalid input: {}'.format(_res_file),
                context='Radiance solar coupling',
            )

        if valid_source:
            updated = 0
            umcf_loads = {}
            for surf in model.surfaces:
                hb_id = (surf.user_data or {}).get('hb_identifier')
                irr = surface_map.get(surf.identifier, surface_map.get(hb_id))
                if irr is None:
                    continue
                if isinstance(surf.boundary_condition, WallBC):
                    bc = surf.boundary_condition.duplicate()
                    bc.heat_flux_w_m2 = round(bc.solar_absorptance * float(irr), 4)
                    surf.boundary_condition = bc
                    updated += 1
                umcf_loads[surf.identifier] = float(irr)

            if apply_umcf and umcf_loads:
                apply_umcf_solar_loads(model, umcf_loads, load_name='radiance_solar')

            if updated == 0:
                wall_ids = [
                    s.identifier for s in model.surfaces
                    if isinstance(s.boundary_condition, WallBC)
                ]
                short_w, rep_w = format_warning_report(
                    'BF Apply HB Radiance',
                    'No WallBC surfaces matched the provided Radiance irradiance data.',
                    cause='Surface names in _res_file / _patches_ did not match any WallBC patch in _model.',
                    next_steps=[
                        'Inspect patch names with "BF Label Faces" (_attribute_ = "identifier").',
                        'Pass matching patch identifiers to _patches_ or keys in the _res_file dict.',
                    ],
                    details=['Available WallBC patches: {}'.format(
                        ', '.join(wall_ids[:10]) if wall_ids else '(none)'
                    )],
                )
                give_warning(ghenv.Component, short_w)
                print(rep_w)
            else:
                irr_summary = (
                    'Irradiance range: {:.1f} to {:.1f} W/m2'.format(min(irradiance), max(irradiance))
                    if irradiance else 'No scalar irradiance values'
                )
                print(format_success_report(
                    'BF Apply HB Radiance',
                    [
                        'Mapped solar irradiance onto {} WallBC surface(s) (HOY={}, UMCF_solar={}).'.format(
                            updated, hoy_idx, apply_umcf
                        ),
                        irr_summary,
                    ],
                    next_step='Connect model to BF Run UMCF or BF Run OpenFOAM.',
                ))
    except Exception as exc:
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Apply HB Radiance',
            exc,
            context='Radiance solar coupling',
        )
