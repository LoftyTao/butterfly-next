# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Evaluate Carbonfly CO2 Indoor Air Quality (IAQ) across seven international
standards and Gagge two-node thermal comfort.
_
Computes spatial CO2 IAQ (EN 16798-1, LEHB, SS 554, HK EPD, UBA, DOSH, NBR)
with mass-fraction-to-ppmv conversion, plus Gagge two-node awake or Yan (2022)
sleeping comfort (SET, skin/core temperature, PMV_gagge) while preserving 1:1
None indices for out-of-domain points. Executes directly in CPython 3 or via
a single batch CLI call in Rhino 8 IronPython 2.7.
-

    Args:
        _probe_result: A Butterfly ProbeResult object (from
            "BF Run PostProcess") or a path to a saved ProbeResult .json file
            containing "CO2", "T", and/or "U".
        _iaq_std_: Optional text selecting the international CO2 IAQ standard.
            Choose from:
            * EN (default; EN 16798-1)
            * LEHB
            * SS (SS 554)
            * HK (HK EPD)
            * UBA
            * DOSH
            * NBR
        _outdoor_co2_: Optional number for outdoor baseline CO2 concentration
            in ppm. (Default: 400.0 ppm).
        _mass_frac_: Boolean indicating whether the CFD "CO2" field is mass
            fraction Y_CO2 [0-1] (True, multicomponentFluid default) or already
            ppmv (False). Overridden by co2_unit_ when supplied.
            (Default: True).
        _mrt_c_: Optional Mean Radiant Temperature in degrees Celsius (scalar
            or per-point list; defaults to sampled air temperature T).
        _rh_: Optional relative humidity percentage [0-100] (scalar or
            per-point list). (Default: 50.0 %).
        _met_: Optional number for occupant metabolic rate in met.
            (Default: 1.2 met).
        _clo_: Optional number for clothing insulation in clo.
            (Default: 0.5 clo).
        _position_: Optional text selecting occupant posture. Choose from:
            * sitting (default)
            * standing
            * sleeping
        _quilt_cm_: Optional number for quilt thickness in cm. Supplying a
            value or setting _position_ = "sleeping" activates the Yan (2022)
            sleeping comfort model.
        co2_unit_: Optional text explicitly declaring the CO2 field unit.
            Overrides _mass_frac_. Choose from:
            * mass_fraction
            * volume_fraction
            * ppm
        legend_par_: Optional Ladybug LegendParameters for the spatial preview.

    Returns:
        report: Reports, errors, warnings, etc.
        iaq_categories: List of per-point IAQ category labels (None where
            missing).
        iaq_codes: List of per-point integer IAQ category codes (1..4, None
            where missing).
        iaq_fractions: JSON text mapping each IAQ category label to its
            percentage share.
        co2_ppm: List of per-point CO2 concentrations in ppm (None where
            missing).
        set_c: List of per-point Standard Effective Temperature (SET) values in
            degrees Celsius.
        t_skin_c: List of per-point skin temperatures in degrees Celsius.
        t_core_c: List of per-point core temperatures in degrees Celsius.
        pmv_gagge: List of per-point Gagge PMV values (None in sleeping mode).
        result: Butterfly ProbeResult containing available CO2_ppm, SET,
            PMV_Gagge, T_skin_C, and T_core_C fields.
        vis_set: A ladybug_display VisualizationSet showing CO2 (ppm) or SET.
            Use "LB Preview VisualizationSet" data_set_ to switch layers.
"""

ghenv.Component.Name = 'BF Carbonfly IAQ Comfort'
ghenv.Component.NickName = 'CFIAQComfort'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '9 :: Coupling & Comfort'
ghenv.Component.AdditionalHelpFromDocStrings = '3'

import json
import math
import os
import tempfile
import warnings

CO2_UNITS = ('mass_fraction', 'volume_fraction', 'ppm')

try:
    from butterfly.result import ProbeResult
    from butterfly.typing import clean_identifier, is_text
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.bridge import (
        read_json_utf8,
        run_butterfly_cli,
        write_json_utf8,
    )
    from butterfly_grasshopper.carbonflyutil import IAQ_STANDARDS
    from butterfly_grasshopper.diagnostics import (
        emit_error,
        format_success_report,
        format_waiting_report,
        format_warning_report,
    )
    from butterfly_grasshopper.resultutil import comfort_result, result_catalog, select_result
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


def _is_missing_val(v):
    if v is None or isinstance(v, bool):
        return True
    if isinstance(v, (int, float)):
        return math.isnan(v) or math.isinf(v)
    if isinstance(v, (list, tuple)):
        return any(_is_missing_val(x) for x in v)
    return False


def _normalize_spatial_param(raw_val, default_val, n_pts):
    """Normalize GH list-access or scalar input into None, float, or n_pts-length list."""
    if raw_val is None:
        return default_val
    if isinstance(raw_val, (list, tuple)):
        if len(raw_val) == 0:
            return default_val
        if len(raw_val) == 1:
            v0 = raw_val[0]
            return default_val if _is_missing_val(v0) else float(v0)
        cleaned = [None if _is_missing_val(v) else float(v) for v in raw_val]
        if n_pts > 0 and len(cleaned) != n_pts:
            if len(cleaned) < n_pts:
                cleaned = cleaned + [cleaned[-1]] * (n_pts - len(cleaned))
            else:
                cleaned = cleaned[:n_pts]
        return cleaned
    return default_val if _is_missing_val(raw_val) else float(raw_val)


iaq_categories = []
iaq_codes = []
iaq_fractions = '{}'
co2_ppm = []
set_c = []
t_skin_c = []
t_core_c = []
pmv_gagge = []
result = vis_set = None

if _probe_result is None or not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Carbonfly IAQ Comfort',
        '_probe_result',
        'Connect a ProbeResult from BF Run PostProcess containing "CO2" and/or "T" and "U".',
    ))
else:
    try:
        pr = _probe_result
        if is_text(pr):
            catalog = result_catalog(pr)
            if len(catalog) > 1:
                raise ValueError('Use BF Load Probe Result.result_name_ to choose a grid: {}.'.format(
                    ', '.join(sorted(catalog))))
            pr = select_result(catalog)
        if not hasattr(pr, 'fields') or not hasattr(pr, 'points'):
            emit_error(
                ghenv.Component,
                give_warning,
                'BF Carbonfly IAQ Comfort',
                'Expected a Butterfly ProbeResult object or .json path. Got {}.'.format(type(pr)),
                context='loading probe result',
            )
            pr = None

        if pr is not None:
            std = str(_iaq_std_).strip().upper() if _iaq_std_ else 'EN'
            if std not in IAQ_STANDARDS:
                raise ValueError(
                    'Invalid _iaq_std_ {!r}. Expected one of: {}'.format(std, ', '.join(IAQ_STANDARDS))
                )
            outdoor_co2 = float(_outdoor_co2_) if _outdoor_co2_ is not None else 400.0
            mass_frac = True if _mass_frac_ is None else bool(_mass_frac_)
            raw_co2_unit = globals().get('co2_unit_', None)
            if raw_co2_unit is not None:
                if not is_text(raw_co2_unit):
                    raise ValueError(
                        'Invalid co2_unit_ {!r}. Expected one of: {}'.format(
                            raw_co2_unit, ', '.join(CO2_UNITS)
                        )
                    )
                unit_norm = raw_co2_unit.strip().lower()
                if not unit_norm:
                    co2_unit = 'mass_fraction' if mass_frac else 'ppm'
                elif unit_norm not in CO2_UNITS:
                    raise ValueError(
                        'Invalid co2_unit_ {!r}. Expected one of: {}'.format(
                            raw_co2_unit, ', '.join(CO2_UNITS)
                        )
                    )
                else:
                    co2_unit = str(unit_norm)
            else:
                co2_unit = 'mass_fraction' if mass_frac else 'ppm'
            n_pts = len(pr.points)
            mrt_val = _normalize_spatial_param(_mrt_c_, None, n_pts)
            rh_val = _normalize_spatial_param(_rh_, 50.0, n_pts)
            met_val = float(_met_) if _met_ is not None else 1.2
            clo_val = float(_clo_) if _clo_ is not None else 0.5
            position = str(_position_).strip().lower() if _position_ else 'sitting'
            if position not in ('sitting', 'standing', 'sleeping'):
                raise ValueError(
                    'Invalid _position_ {!r}. Expected "sitting", "standing", or "sleeping".'.format(position)
                )
            quilt_cm = float(_quilt_cm_) if _quilt_cm_ is not None else None

            has_co2 = 'CO2' in pr.fields
            has_temp = 'T' in pr.fields
            if not has_co2 and not has_temp:
                avail = sorted(pr.fields.keys())
                short_w, rep_w = format_warning_report(
                    'BF Carbonfly IAQ Comfort',
                    'Neither "CO2" nor "T" field found in _probe_result.',
                    cause='Carbonfly IAQ requires "CO2" and Gagge comfort requires "T" (and optionally "U").',
                    next_steps=[
                        'Include "CO2", "T", and "U" in BF Post Probe Grid._fields_ and re-run BF Run PostProcess.',
                    ],
                    details=['Available fields: {}'.format(', '.join(avail) if avail else '(none)')],
                )
                give_warning(ghenv.Component, short_w)
                print(rep_w)
            else:
                direct_ok = False
                if not globals().get('_force_cli_bridge', False):
                    try:
                        from butterfly_carbonfly.comfort import evaluate_spatial_gagge
                        from butterfly_carbonfly.iaq import evaluate_probe_result_iaq
                        direct_ok = True
                    except ImportError:
                        direct_ok = False

                iaq_summary_line = None
                iaq_warnings = []
                comfort_summary_line = None

                if direct_ok:
                    if has_co2:
                        with warnings.catch_warnings():
                            warnings.simplefilter('ignore', UserWarning)
                            iaq_res = evaluate_probe_result_iaq(
                                pr,
                                standard=std,
                                outdoor_co2_ppm=outdoor_co2,
                                field='CO2',
                                co2_unit=co2_unit,
                                identifier=pr.identifier,
                            )
                        co2_ppm = list(iaq_res.co2_ppm_values)
                        iaq_categories = list(iaq_res.category_labels)
                        iaq_codes = list(iaq_res.category_codes)
                        iaq_fractions = json.dumps(iaq_res.category_fractions, indent=2)
                        iaq_warnings = list(getattr(iaq_res, 'warnings', []))
                        if iaq_res.mean_ppm is not None:
                            iaq_summary_line = 'IAQ ({}, unit={}): mean={:.0f} ppm, p95={:.0f} ppm, max={:.0f} ppm ({} valid)'.format(
                                std, co2_unit, iaq_res.mean_ppm, iaq_res.p95_ppm, iaq_res.max_ppm, iaq_res.n_valid
                            )
                        else:
                            iaq_summary_line = 'IAQ ({}, unit={}): 0 valid / {} missing'.format(
                                std, co2_unit, iaq_res.n_missing
                            )
                    if has_temp:
                        comf = evaluate_spatial_gagge(
                            pr,
                            mrt_c=mrt_val,
                            rh=rh_val,
                            met=met_val,
                            clo=clo_val,
                            position=position,
                            quilt_thickness_cm=quilt_cm,
                            identifier=pr.identifier,
                        )
                        set_c = list(comf['set_c'])
                        t_skin_c = list(comf['t_skin_c'])
                        t_core_c = list(comf['t_core_c'])
                        pmv_gagge = list(comf['pmv_gagge'])
                        csum = comf.get('summary') or {}
                        comfort_summary_line = 'Gagge ({}, {}): mean SET={} C | mean T_skin={} C | mean T_core={} C ({} valid)'.format(
                            comf.get('mode', 'awake'),
                            position,
                            csum.get('mean_set_c'),
                            csum.get('mean_t_skin_c'),
                            csum.get('mean_t_core_c'),
                            comf.get('n_valid', 0),
                        )
                else:
                    # IronPython 2.7 single-shot batch CLI bridge path (avoids O(N) spawns & 32 KB CLI limits)
                    tmp_dir = tempfile.gettempdir()
                    safe_id = clean_identifier(pr.identifier) if getattr(pr, 'identifier', None) else 'probe'
                    probe_tmp = os.path.join(tmp_dir, 'bf_cf_probe_{}.json'.format(safe_id))
                    eval_out = os.path.join(tmp_dir, 'bf_cf_eval_{}.json'.format(safe_id))
                    write_json_utf8(probe_tmp, pr.to_dict())

                    eval_args = [
                        'carbonfly', 'evaluate-probe', probe_tmp,
                        '--standard', std,
                        '--outdoor-co2', str(outdoor_co2),
                        '--co2-unit', co2_unit,
                        '--met', str(met_val),
                        '--clo', str(clo_val),
                        '--position', position,
                        '--output-file', eval_out,
                    ]
                    if mrt_val is not None:
                        if isinstance(mrt_val, (list, tuple)):
                            mrt_tmp = os.path.join(tmp_dir, 'bf_cf_mrt_{}.json'.format(safe_id))
                            write_json_utf8(mrt_tmp, list(mrt_val))
                            eval_args.extend(['--mrt', mrt_tmp])
                        else:
                            eval_args.extend(['--mrt', str(mrt_val)])
                    if isinstance(rh_val, (list, tuple)):
                        rh_tmp = os.path.join(tmp_dir, 'bf_cf_rh_{}.json'.format(safe_id))
                        write_json_utf8(rh_tmp, list(rh_val))
                        eval_args.extend(['--rh', rh_tmp])
                    else:
                        eval_args.extend(['--rh', str(rh_val)])
                    if quilt_cm is not None:
                        eval_args.extend(['--quilt-cm', str(quilt_cm)])

                    eval_cli = run_butterfly_cli(eval_args, parse_json=True, check=True)
                    eval_payload = (
                        read_json_utf8(eval_out)
                        if os.path.isfile(eval_out)
                        else (eval_cli['data'] or {})
                    )

                    iaq_payload = eval_payload.get('iaq')
                    if isinstance(iaq_payload, dict):
                        co2_ppm = list(iaq_payload.get('co2_ppm_values', eval_payload.get('co2_ppm', [])))
                        iaq_categories = list(iaq_payload.get('category_labels', []))
                        iaq_codes = list(iaq_payload.get('category_codes', []))
                        iaq_fractions = json.dumps(iaq_payload.get('category_fractions', {}), indent=2)
                        iaq_warnings = list(iaq_payload.get('warnings', []))
                        # JSON null also represents outside probes. Preserve the
                        # diagnostic about infinities before that distinction is lost.
                        n_inf = sum(1 for v in pr.fields.get('CO2', ())
                                    if v is not None and math.isinf(float(v)))
                        if n_inf:
                            iaq_warnings.insert(0, (
                                '{} CO2 probe value(s) were non-finite (+/-inf) for '
                                'co2_unit={!r} and were set to None without clamping.'
                            ).format(n_inf, co2_unit))
                        if iaq_payload.get('mean_ppm') is not None:
                            iaq_summary_line = 'IAQ ({}, unit={}): mean={:.0f} ppm, p95={:.0f} ppm, max={:.0f} ppm ({} valid)'.format(
                                std,
                                co2_unit,
                                float(iaq_payload['mean_ppm']),
                                float(iaq_payload.get('p95_ppm', iaq_payload['mean_ppm'])),
                                float(iaq_payload.get('max_ppm', iaq_payload['mean_ppm'])),
                                int(iaq_payload.get('n_valid', 0)),
                            )
                        else:
                            iaq_summary_line = 'IAQ ({}, unit={}): 0 valid / {} missing'.format(
                                std,
                                co2_unit,
                                int(iaq_payload.get('n_missing', len(co2_ppm))),
                            )

                    comf_payload = eval_payload.get('comfort')
                    if isinstance(comf_payload, dict):
                        set_c = list(comf_payload.get('set_c', []))
                        t_skin_c = list(comf_payload.get('t_skin_c', []))
                        t_core_c = list(comf_payload.get('t_core_c', []))
                        pmv_gagge = list(comf_payload.get('pmv_gagge', []))
                        csum = comf_payload.get('summary') or {}
                        comfort_summary_line = 'Gagge ({}, {}): mean SET={} C | mean T_skin={} C | mean T_core={} C ({} valid)'.format(
                            comf_payload.get('mode', 'awake'),
                            position,
                            csum.get('mean_set_c'),
                            csum.get('mean_t_skin_c'),
                            csum.get('mean_t_core_c'),
                            int(comf_payload.get('n_valid', 0)),
                        )

                result, vis_set = comfort_result(
                    pr, {'CO2_ppm': co2_ppm, 'SET': set_c, 'PMV_Gagge': pmv_gagge,
                         'T_skin_C': t_skin_c, 'T_core_C': t_core_c},
                    'CO2_ppm' if co2_ppm else 'SET', globals().get('legend_par_'))
                for wmsg in iaq_warnings:
                    give_warning(ghenv.Component, wmsg)

                summary_lines = [
                    'ProbeResult: "{}" ({} points)'.format(pr.identifier, len(pr.points)),
                ]
                if iaq_summary_line:
                    summary_lines.append(iaq_summary_line)
                for wmsg in iaq_warnings:
                    summary_lines.append('Warning: {}'.format(wmsg))
                if comfort_summary_line:
                    summary_lines.append(comfort_summary_line)
                print(format_success_report(
                    'BF Carbonfly IAQ Comfort',
                    summary_lines,
                    next_step='Visualize co2_ppm, set_c, or pmv_gagge on your probe mesh with LB Spatial Heatmap.',
                ))
    except Exception as exc:
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Carbonfly IAQ Comfort',
            exc,
            context='Carbonfly IAQ & comfort evaluation',
        )
