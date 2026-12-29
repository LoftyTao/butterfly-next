# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Compute spatial indoor thermal comfort (PMV, PPD, and Draught Rate) and
EN 16798-1 CO2 IAQ.
_
Combines post-processed CFD velocity |U|, air temperature T, turbulent kinetic
energy k, and optional CO2 scalar field with Mean Radiant Temperature (MRT) and
relative humidity using butterfly.comfort (ISO 7730 / Fanger PMV, PPD, DR) and
butterfly.iaq (EN 16798-1:2019 Categories I-IV), preserving NaN/None indices.
-

    Args:
        _probe_result: A Butterfly ProbeResult object (from
            "BF Load Probe Result" or "BF Run PostProcess") containing at least
            velocity "U" (and optionally "T", "k", and "CO2").
        _mrt_c_: Optional Mean Radiant Temperature in degrees Celsius (scalar
            or list matching probe points). (Default: 22.0 C).
        _rh_: Optional relative humidity percentage [0-100] (scalar or list).
            (Default: 50.0 %).
        _default_temp_c_: Optional fallback air temperature in degrees Celsius
            when "T" is absent from _probe_result. (Default: 22.0 C).
        _met_: Optional number for occupant metabolic rate in met.
            (Default: 1.1 met).
        _clo_: Optional number for clothing insulation in clo.
            (Default: 0.7 clo).
        _outdoor_co2_: Optional number for outdoor baseline CO2 concentration
            in ppm used for EN 16798-1:2019 classification when "CO2" is
            present. (Default: 420.0 ppm).
        legend_par_: Optional Ladybug LegendParameters for the PMV preview.

    Returns:
        report: Reports, errors, warnings, etc.
        pmv: List of spatial PMV values (None for out-of-domain points).
        ppd: List of spatial PPD percentages (None for out-of-domain points).
        draught_rate: List of ISO 7730 Draught Rate percentages [0-100].
        co2_ppm: List of sampled CO2 concentrations in ppm when "CO2" is
            present (None where missing; empty list if "CO2" absent).
        iaq_category: List of EN 16798-1:2019 IAQ category labels
            ("Category_I" to "Category_IV", None where missing; empty list if
            "CO2" absent).
        result: Butterfly ProbeResult containing PMV, PPD, DR, and available
            CO2_ppm fields.
        vis_set: A ladybug_display VisualizationSet showing the PMV heatmap.
            Use "LB Preview VisualizationSet" data_set_ to switch to PPD,
            draught rate, or CO2 layers.
"""

ghenv.Component.Name = 'BF Indoor Comfort'
ghenv.Component.NickName = 'IndoorComfort'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '9 :: Coupling & Comfort'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

import math

try:
    from butterfly.comfort import compute_draught_rate, compute_pmv_ppd
    from butterfly.iaq import classify_en16798_co2
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.diagnostics import (
        emit_error,
        format_success_report,
        format_waiting_report,
        format_warning_report,
    )
    from butterfly_grasshopper.resultutil import comfort_result
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import (
        all_required_inputs,
        give_warning,
        longest_list,
    )
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


def _is_nan(v):
    return v is None or (isinstance(v, float) and math.isnan(v))


def _prepare_values(val, default_val):
    if val is None:
        return [float(default_val)]
    if isinstance(val, (list, tuple)):
        cleaned = [None if _is_nan(v) else float(v) for v in val]
        return cleaned if cleaned else [float(default_val)]
    return [float(val)]


pmv = []
ppd = []
draught_rate = []
co2_ppm = []
iaq_category = []
result = vis_set = None

if _probe_result is None or not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Indoor Comfort',
        '_probe_result',
        'Connect a ProbeResult from BF Run PostProcess containing velocity field "U" (and optionally "T", "k", "CO2").',
    ))
else:
    try:
        if not hasattr(_probe_result, 'fields') or 'U' not in _probe_result.fields:
            avail = sorted(_probe_result.fields.keys()) if hasattr(_probe_result, 'fields') else []
            short_w, rep_w = format_warning_report(
                'BF Indoor Comfort',
                'Velocity field "U" is missing from _probe_result.',
                cause='Indoor PMV/PPD/Draught Rate evaluation requires sampled air velocity "U".',
                next_steps=[
                    'Ensure "U" is included in BF Post Probe Grid._fields_ and re-run BF Run PostProcess.',
                ],
                details=['Available fields: {}'.format(', '.join(avail) if avail else '(none)')],
            )
            give_warning(ghenv.Component, short_w)
            print(rep_w)
        else:
            n_pts = len(_probe_result.points)
            ta_fallback = float(_default_temp_c_) if _default_temp_c_ is not None else 22.0
            met = float(_met_) if _met_ is not None else 1.1
            clo = float(_clo_) if _clo_ is not None else 0.7

            mrt_vals = _prepare_values(_mrt_c_, 22.0)
            rh_vals = _prepare_values(_rh_, 50.0)

            speeds = _probe_result.velocity_magnitudes('U', nan_for_missing=False)
            t_vals = _probe_result.fields.get('T')
            k_vals = _probe_result.fields.get('k')

            for i in range(n_pts):
                vel = speeds[i]
                if (_is_nan(vel) or _is_nan(longest_list(mrt_vals, i))
                        or _is_nan(longest_list(rh_vals, i))
                        or (t_vals is not None and _is_nan(t_vals[i]))):
                    pmv.append(None)
                    ppd.append(None)
                    draught_rate.append(None)
                    continue

                if t_vals is not None and not _is_nan(t_vals[i]):
                    raw_t = float(t_vals[i])
                    ta_c = raw_t - 273.15 if raw_t > 150.0 else raw_t
                else:
                    ta_c = ta_fallback

                mrt_i = float(longest_list(mrt_vals, i))
                rh_i = float(longest_list(rh_vals, i))

                tu_pct = 40.0
                if k_vals is not None and not _is_nan(k_vals[i]) and vel > 1e-4:
                    tu_pct = min(100.0, 100.0 * math.sqrt(max(0.0, (2.0 / 3.0) * float(k_vals[i]))) / vel)

                p_val, ppd_val = compute_pmv_ppd(ta_c, mrt_i, float(vel), rh_i, met=met, clo=clo)
                dr_val = compute_draught_rate(ta_c, float(vel), tu_pct=tu_pct)
                pmv.append(None if _is_nan(p_val) else round(p_val, 3))
                ppd.append(None if _is_nan(ppd_val) else round(ppd_val, 2))
                draught_rate.append(None if _is_nan(dr_val) else round(dr_val, 2))

            co2_raw = _probe_result.fields.get('CO2')
            if co2_raw is not None:
                _out_co2_in = globals().get('_outdoor_co2_')
                outdoor_co2 = float(_out_co2_in) if _out_co2_in is not None else 420.0
                iaq_res = classify_en16798_co2(
                    co2_raw,
                    outdoor_co2_ppm=outdoor_co2,
                    identifier=_probe_result.identifier,
                )
                co2_ppm = iaq_res.co2_ppm_values
                iaq_category = iaq_res.categories
            else:
                iaq_res = None

            result, vis_set = comfort_result(
                _probe_result, {'PMV': pmv, 'PPD': ppd, 'DR': draught_rate, 'CO2_ppm': co2_ppm},
                'PMV', globals().get('legend_par_'))
            valid_pmv = [v for v in pmv if v is not None]
            valid_ppd = [v for v in ppd if v is not None]
            valid_dr = [v for v in draught_rate if v is not None]
            if valid_pmv:
                summary_lines = [
                    'Valid points: {} / {} ({} out-of-domain preserved as None)'.format(
                        len(valid_pmv), n_pts, n_pts - len(valid_pmv)
                    ),
                    'PMV range: [{:.2f}, {:.2f}] | max PPD: {:.1f}% | max Draught Rate: {:.1f}%'.format(
                        min(valid_pmv), max(valid_pmv), max(valid_ppd), max(valid_dr) if valid_dr else 0.0
                    ),
                    'Inputs: met={}, clo={}, T_source={}'.format(
                        met, clo, 'CFD field T' if t_vals is not None else 'fallback {:.1f}C'.format(ta_fallback)
                    ),
                ]
                if iaq_res is not None and iaq_res.mean_ppm is not None:
                    summary_lines.append(
                        'EN 16798-1 CO2: mean={:.0f} ppm, p95={:.0f} ppm, max={:.0f} ppm'.format(
                            iaq_res.mean_ppm, iaq_res.p95_ppm, iaq_res.max_ppm
                        )
                    )
                print(format_success_report(
                    'BF Indoor Comfort',
                    summary_lines,
                    next_step='Visualize pmv, ppd, draught_rate, or co2_ppm on the probe mesh using LB Spatial Heatmap.',
                ))
            else:
                short_w, rep_w = format_warning_report(
                    'BF Indoor Comfort',
                    'No valid probe points found in _probe_result.',
                    cause='All velocity samples were NaN/None (probe points outside the indoor mesh).',
                    next_steps=[
                        'Check probe point coordinates against the room volume and re-run BF Run PostProcess.',
                    ],
                )
                give_warning(ghenv.Component, short_w)
                print(rep_w)
    except Exception as exc:
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Indoor Comfort',
            exc,
            context='indoor comfort calculation',
        )
