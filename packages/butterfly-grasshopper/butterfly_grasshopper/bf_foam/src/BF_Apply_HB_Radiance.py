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
    lines = content.splitlines()
    start_idx = 0
    if lines and lines[0].lstrip().startswith('#?RADIANCE'):
        for idx, line in enumerate(lines):
            if line.strip() == '':
                start_idx = idx + 1
                break
    for line in lines[start_idx:]:
        s = line.strip()
        if not s or s.startswith('#'):
            continue
        if '=' in s and not s[0].isdigit() and s[0] not in '+-.':
            continue
        parts = s.split()
        if not parts:
            continue
        try:
            row = [float(p) for p in parts]
        except ValueError:
            continue
        if len(row) == 1:
            vals.append(row[0])
        elif 0 <= hoy_idx < len(row):
            vals.append(row[hoy_idx])
        else:
            vals.append(row[0])
    return vals


def _is_radiance_result_path(path):
    """Return True for Radiance irradiance/illuminance result files (skip metadata like sun-up-hours.txt)."""
    if not is_text(path) or not os.path.isfile(path):
        return False
    ext = os.path.splitext(path)[1].lower()
    return ext in ('.ill', '.res', '.da', '.cda')


def _norm_key(text):
    return str(text).strip().lower()


model = None
irradiance = []

raw_sources = _res_file
if isinstance(raw_sources, (list, tuple)):
    raw_sources = [x for x in raw_sources if x is not None and (not is_text(x) or str(x).strip())]
elif raw_sources is None or (is_text(raw_sources) and not str(raw_sources).strip()):
    raw_sources = []
else:
    raw_sources = [raw_sources]

if not raw_sources and _model is not None:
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

        # Unwrap single dict or merge multiple dicts
        if all(isinstance(src, dict) for src in raw_sources):
            for src in raw_sources:
                for k, v in src.items():
                    surface_map[_norm_key(k)] = float(v)
                    irradiance.append(float(v))
        else:
            file_paths = [p for p in raw_sources if is_text(p)]
            # Filter out companion recipe metadata files (e.g. sun-up-hours.txt) when .ill/.res files are present
            rad_files = [p for p in file_paths if _is_radiance_result_path(p)]
            if not rad_files:
                # Fallback: allow a single existing arbitrary ASCII file path
                rad_files = [p for p in file_paths if os.path.isfile(p)]

            if not rad_files:
                valid_source = False
                emit_error(
                    ghenv.Component,
                    give_warning,
                    'BF Apply HB Radiance',
                    'Radiance .ill/.res file not found or invalid input: {}'.format(_res_file),
                    context='Radiance solar coupling',
                )
            elif len(rad_files) == 1:
                irradiance = _read_radiance_file(rad_files[0], hoy_idx=hoy_idx)
                mean_irr = sum(irradiance) / float(len(irradiance)) if irradiance else 0.0
                if _patches_:
                    target_ids = [str(p) for p in _patches_]
                    for idx, pid in enumerate(target_ids):
                        surface_map[_norm_key(pid)] = (
                            irradiance[idx] if len(irradiance) == len(target_ids) else mean_irr
                        )
                else:
                    stem = _norm_key(os.path.splitext(os.path.basename(rad_files[0]))[0])
                    matched_stem = [
                        s.identifier for s in model.surfaces
                        if _norm_key(s.identifier) == stem
                        or _norm_key((s.user_data or {}).get('hb_identifier', '')) == stem
                    ]
                    if matched_stem:
                        for pid in matched_stem:
                            surface_map[_norm_key(pid)] = mean_irr
                    else:
                        for s in model.surfaces:
                            surface_map[_norm_key(s.identifier)] = mean_irr
            else:
                # Multi-grid output from HB Annual Irradiance.results: map each .ill file by filename stem
                # (or 1-to-1 with _patches_ when lengths match).
                explicit_patches = [str(p) for p in _patches_] if _patches_ else []
                use_positional = bool(explicit_patches) and len(explicit_patches) == len(rad_files)
                for idx, rf in enumerate(rad_files):
                    vals = _read_radiance_file(rf, hoy_idx=hoy_idx)
                    if not vals:
                        continue
                    mean_irr = sum(vals) / float(len(vals))
                    irradiance.append(mean_irr)
                    key = explicit_patches[idx] if use_positional else os.path.splitext(os.path.basename(rf))[0]
                    surface_map[_norm_key(key)] = mean_irr

        if valid_source:
            updated = 0
            umcf_loads = {}
            for surf in model.surfaces:
                hb_id = (surf.user_data or {}).get('hb_identifier')
                irr = surface_map.get(_norm_key(surf.identifier))
                if irr is None and hb_id:
                    irr = surface_map.get(_norm_key(hb_id))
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
