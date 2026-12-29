# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Compute spatial outdoor UTCI from UMCF CFD fields (U, T, and w) and Radiance
Mean Radiant Temperature (MRT).
_
Delegates to butterfly.comfort (Brode et al. 6th-order UTCI polynomial /
ladybug_comfort with WMO saturation vapor pressure psychrometrics) to evaluate
spatial UTCI in degrees Celsius and thermal stress categories while preserving
NaN/None indices for out-of-domain points.
-

    Args:
        _probe_result: A Butterfly ProbeResult object containing UMCF or CFD
            fields "U", "T", and optionally "w" (specific humidity in
            kg_v/kg_a).
        _mrt_c_: Optional Mean Radiant Temperature in degrees Celsius (scalar
            or list aligned 1:1 with probe points, such as from HB-Radiance).
            (Default: 35.0 C).
        _rh_: Optional fallback relative humidity percentage [0-100] when "w"
            is absent from _probe_result. (Default: 50.0 %).
        _default_temp_c_: Optional fallback air temperature in degrees Celsius
            when "T" is absent from _probe_result. (Default: 25.0 C).
        _wind_factor_: Optional positive multiplier converting local pedestrian
            wind speed (z = 1.5 m) to 10 m UTCI reference wind speed.
            (Default: 1.5).
        legend_par_: Optional Ladybug LegendParameters for the UTCI preview.

    Returns:
        report: Reports, errors, warnings, etc.
        utci: List of spatial UTCI temperatures in degrees Celsius (None for
            out-of-domain points).
        stress_category: List of UTCI thermal stress category labels aligned
            1:1 with probe points.
        rh_values: List of computed relative humidity percentages [0-100] per
            point.
        result: Butterfly ProbeResult containing UTCI and RH fields for
            "BF Load Probe Result".
        vis_set: A ladybug_display VisualizationSet showing the UTCI heatmap
            with relative humidity on matching valid cells.
"""

ghenv.Component.Name = 'BF Spatial UTCI'
ghenv.Component.NickName = 'SpatialUTCI'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '9 :: Coupling & Comfort'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

import math

try:
    from butterfly.comfort import (
        compute_utci,
        specific_humidity_to_rh_pct,
        utci_stress_category,
    )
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


def _is_missing(v):
    return v is None or (isinstance(v, float) and math.isnan(v))


def _prepare_mrt(val, default_val):
    if val is None:
        return [float(default_val)]
    if isinstance(val, (list, tuple)):
        cleaned = [None if _is_missing(v) else float(v) for v in val]
        return cleaned if cleaned else [float(default_val)]
    return [float(val)]


utci = []
stress_category = []
rh_values = []
result = vis_set = None

if _probe_result is None or not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Spatial UTCI',
        '_probe_result',
        'Connect a ProbeResult from BF Run PostProcess containing UMCF/CFD velocity "U" (and optionally "T", "w").',
    ))
else:
    try:
        if not hasattr(_probe_result, 'fields') or 'U' not in _probe_result.fields:
            avail = sorted(_probe_result.fields.keys()) if hasattr(_probe_result, 'fields') else []
            short_w, rep_w = format_warning_report(
                'BF Spatial UTCI',
                'Velocity field "U" is missing from _probe_result.',
                cause='Spatial UTCI requires sampled pedestrian wind speed "U".',
                next_steps=[
                    'Include "U" (and "T", "w" for UMCF) in BF Post Probe Grid._fields_ and re-run BF Run PostProcess.',
                ],
                details=['Available fields: {}'.format(', '.join(avail) if avail else '(none)')],
            )
            give_warning(ghenv.Component, short_w)
            print(rep_w)
        else:
            n_pts = len(_probe_result.points)
            rh_fallback = float(_rh_) if _rh_ is not None else 50.0
            ta_fallback = float(_default_temp_c_) if _default_temp_c_ is not None else 25.0
            wind_factor = float(_wind_factor_) if _wind_factor_ is not None else 1.5

            mrt_vals = _prepare_mrt(_mrt_c_, 35.0)
            speeds = _probe_result.velocity_magnitudes('U', nan_for_missing=False)
            t_vals = _probe_result.fields.get('T')
            w_vals = _probe_result.fields.get('w')

            for i in range(n_pts):
                vel = speeds[i]
                if (_is_missing(vel) or _is_missing(longest_list(mrt_vals, i))
                        or (t_vals is not None and _is_missing(t_vals[i]))
                        or (w_vals is not None and _is_missing(w_vals[i]))):
                    utci.append(None)
                    stress_category.append('OutOfDomain')
                    rh_values.append(None)
                    continue

                if t_vals is not None and not _is_missing(t_vals[i]):
                    raw_t = float(t_vals[i])
                    ta_c = raw_t - 273.15 if raw_t > 150.0 else raw_t
                else:
                    ta_c = ta_fallback

                if w_vals is not None and not _is_missing(w_vals[i]):
                    rh_pct = specific_humidity_to_rh_pct(float(w_vals[i]), ta_c)
                else:
                    rh_pct = rh_fallback

                mrt_i = float(longest_list(mrt_vals, i))
                va10 = max(0.5, float(vel) * wind_factor)
                raw_utci = compute_utci(ta_c, mrt_i, va10, rh_pct)
                if _is_missing(raw_utci):
                    utci.append(None)
                    stress_category.append('OutOfDomain')
                    rh_values.append(None)
                else:
                    u_val = round(raw_utci, 2)
                    utci.append(u_val)
                    stress_category.append(utci_stress_category(u_val))
                    rh_values.append(round(rh_pct, 2))

            result, vis_set = comfort_result(_probe_result, {'UTCI': utci, 'RH': rh_values},
                                             'UTCI', globals().get('legend_par_'))
            valid_vals = [v for v in utci if v is not None]
            if valid_vals:
                cat_counts = {}
                for cat in stress_category:
                    cat_counts[cat] = cat_counts.get(cat, 0) + 1
                print(format_success_report(
                    'BF Spatial UTCI',
                    [
                        'Valid points: {} / {} ({} out-of-domain)'.format(
                            len(valid_vals), n_pts, n_pts - len(valid_vals)
                        ),
                        'UTCI: min={:.1f}C, mean={:.1f}C, max={:.1f}C (wind_factor={})'.format(
                            min(valid_vals), sum(valid_vals) / float(len(valid_vals)), max(valid_vals), wind_factor
                        ),
                        'Sources: T={}, RH={}'.format(
                            'CFD field T' if t_vals is not None else 'fallback {:.1f}C'.format(ta_fallback),
                            'UMCF field w' if w_vals is not None else 'fallback {:.0f}%'.format(rh_fallback),
                        ),
                        'Stress breakdown: {}'.format(cat_counts),
                    ],
                    next_step='Connect vis_set to LB Preview VisualizationSet or inspect result with BF Load Probe Result.',
                ))
            else:
                short_w, rep_w = format_warning_report(
                    'BF Spatial UTCI',
                    'No valid probe points found in _probe_result.',
                    cause='All sampled velocity points were NaN/None (outside the CFD mesh).',
                    next_steps=[
                        'Check probe point coordinates against the outdoor fluid domain and re-run BF Run PostProcess.',
                    ],
                )
                give_warning(ghenv.Component, short_w)
                print(rep_w)
    except Exception as exc:
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Spatial UTCI',
            exc,
            context='spatial UTCI calculation',
        )
