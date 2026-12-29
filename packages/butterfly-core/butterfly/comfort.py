# coding: utf-8
"""Unified outdoor UTCI and indoor ISO 7730 PMV/PPD/Draught Rate thermal comfort module.

Pure-Python IronPython 2.7 + CPython 3.12 dual-compatible module consolidating:
- Psychrometrics (``saturated_vapor_pressure_hpa``, ``humidity_ratio_to_rh``,
  ``rh_to_humidity_ratio``, ``specific_humidity_to_rh_pct``) and log-law wind scaling
  (``scale_wind_to_10m``).
- Outdoor UTCI (Bröde et al. 2009/2012 6th-order polynomial with optional
  ``ladybug_comfort`` delegation, ``utci_stress_category``, NaN-safe
  ``compute_spatial_utci``).
- Indoor thermal comfort (ISO 7730 Fanger ``compute_pmv_ppd`` with optional
  ``ladybug_comfort`` delegation, ``compute_draught_rate``, ``pmv_comfort_category``,
  NaN-safe ``compute_spatial_pmv``).
"""
import math

from .result import ProbeResult


def _is_missing(val):
    if val is None:
        return True
    if isinstance(val, bool):
        return True
    if isinstance(val, (int, float)):
        return math.isnan(val) or math.isinf(val)
    if isinstance(val, (list, tuple)):
        return any(_is_missing(v) for v in val)
    return False


def _sanitize_json_float(val):
    if _is_missing(val):
        return None
    return float(val)


def _expand_per_point(value, n_points, name):
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        v = float(value)
        return [None if _is_missing(v) else v] * n_points
    seq = list(value)
    if len(seq) != n_points:
        raise ValueError(
            '{} length ({}) must match ProbeResult point count ({}).'.format(
                name, len(seq), n_points
            )
        )
    return [None if _is_missing(v) else float(v) for v in seq]


def _extract_temp_c(raw_t):
    if _is_missing(raw_t):
        return None
    val = float(raw_t)
    # OpenFOAM temperatures are in Kelvin (>150 K); convert K -> C automatically
    return val - 273.15 if val > 150.0 else val


# ---------------------------------------------------------------------------
# Psychrometrics & Wind Height Scaling
# ---------------------------------------------------------------------------


def saturated_vapor_pressure_hpa(temp_c):
    """Saturation vapor pressure [hPa] over liquid water (UTCI / WMO equation)."""
    if _is_missing(temp_c):
        return float('nan')
    g = (
        -2836.5744,
        -6028.076559,
        19.54263612,
        -0.02737830188,
        0.000016261698,
        7.0229056e-10,
        -1.8680009e-13,
    )
    tk = float(temp_c) + 273.15
    if tk <= 0.0:
        return 0.0
    es = 2.7150305 * math.log(tk)
    for i, coeff in enumerate(g):
        es += coeff * (tk ** (i - 2))
    return math.exp(es) * 0.01


def humidity_ratio_to_rh(w, temp_k, pressure_pa=101325.0):
    """Convert specific humidity / humidity ratio ``w`` [kg_v/kg_a] and ``T`` [K] to RH [%]."""
    if _is_missing(w) or _is_missing(temp_k) or _is_missing(pressure_pa):
        return float('nan')
    w_eff = max(0.0, float(w))
    temp_c = float(temp_k) - 273.15
    es_pa = saturated_vapor_pressure_hpa(temp_c) * 100.0
    if es_pa <= 0.0:
        return 0.0
    e_pa = (w_eff * float(pressure_pa)) / (0.621945 + w_eff)
    rh = 100.0 * e_pa / es_pa
    return max(0.0, min(100.0, rh))


def rh_to_humidity_ratio(rh_pct, temp_k, pressure_pa=101325.0):
    """Convert relative humidity [%] and air temperature ``T`` [K] to humidity ratio ``w`` [kg_v/kg_a]."""
    if _is_missing(rh_pct) or _is_missing(temp_k) or _is_missing(pressure_pa):
        return float('nan')
    temp_c = float(temp_k) - 273.15
    es_pa = saturated_vapor_pressure_hpa(temp_c) * 100.0
    rh_clamped = max(0.0, min(100.0, float(rh_pct)))
    e_pa = (rh_clamped / 100.0) * es_pa
    denom = max(float(pressure_pa) - e_pa, 1.0)
    return 0.621945 * e_pa / denom


def specific_humidity_to_rh_pct(humidity_ratio_w, temp_c, pressure_pa=101325.0):
    """Convert specific humidity / humidity ratio ``w`` [kg_v/kg_a] and ``T`` [C] to RH [%]."""
    if _is_missing(humidity_ratio_w) or _is_missing(temp_c):
        return float('nan')
    return humidity_ratio_to_rh(humidity_ratio_w, float(temp_c) + 273.15, pressure_pa=pressure_pa)


def adjust_met_wind_speed(u_met, z_target=10.0, z0_target=0.1,
                          z_met=10.0, z0_met=0.03, z_blend=60.0):
    """Translate meteorological-station wind speed to site reference height via log-law blending."""
    if u_met <= 0.0:
        return 0.0
    if abs(z_target - z_met) < 1e-9 and abs(z0_target - z0_met) < 1e-9:
        return float(u_met)
    z0_m = max(float(z0_met), 1e-4)
    z0_t = max(float(z0_target), 1e-4)
    zb = max(float(z_blend), float(z_met) + 1.0, float(z_target) + 1.0)
    u_blend = float(u_met) * math.log((zb + z0_m) / z0_m) / math.log((float(z_met) + z0_m) / z0_m)
    return u_blend * math.log((float(z_target) + z0_t) / z0_t) / math.log((zb + z0_t) / z0_t)


def scale_wind_to_10m(speed_ped, z_ped=1.1, z0=0.1):
    """Scale pedestrian-height wind speed [m/s] to 10 m equivalent speed for UTCI via log-law."""
    if _is_missing(speed_ped) or float(speed_ped) < 0.0:
        return float('nan')
    spd = float(speed_ped)
    if abs(float(z_ped) - 10.0) <= 1e-9:
        return max(0.0, spd)
    z0_eff = max(float(z0), 1e-4)
    z_eff = max(float(z_ped), z0_eff * 1.1)
    factor = math.log((10.0 + z0_eff) / z0_eff) / math.log((z_eff + z0_eff) / z0_eff)
    return max(0.0, spd * factor)


# ---------------------------------------------------------------------------
# Outdoor UTCI (Bröde et al. 2009/2012 6th-order polynomial + ladybug_comfort hook)
# ---------------------------------------------------------------------------


def _utci_polynomial(ta, d_tr, vel, pa_pr):
    """Official Bröde et al. (2009/2012) / Fiala 6th-order UTCI polynomial approximation."""
    ta2 = ta * ta
    ta3 = ta2 * ta
    ta4 = ta2 * ta2
    ta5 = ta4 * ta
    ta6 = ta3 * ta3
    vel2 = vel * vel
    vel3 = vel2 * vel
    vel4 = vel2 * vel2
    vel5 = vel4 * vel
    vel6 = vel3 * vel3
    d_tr2 = d_tr * d_tr
    d_tr3 = d_tr2 * d_tr
    d_tr4 = d_tr2 * d_tr2
    d_tr5 = d_tr4 * d_tr
    d_tr6 = d_tr3 * d_tr3
    pa_pr2 = pa_pr * pa_pr
    pa_pr3 = pa_pr2 * pa_pr
    pa_pr4 = pa_pr2 * pa_pr2
    pa_pr5 = pa_pr4 * pa_pr
    pa_pr6 = pa_pr3 * pa_pr3

    return (
        ta
        + 0.607562052
        - 0.0227712343 * ta
        + 8.06470249e-4 * ta2
        - 1.54271372e-4 * ta3
        - 3.24651735e-6 * ta4
        + 7.32602852e-8 * ta5
        + 1.35959073e-9 * ta6
        - 2.25836520 * vel
        + 0.0880326035 * ta * vel
        + 0.00216844454 * ta2 * vel
        - 1.53347087e-5 * ta3 * vel
        - 5.72983704e-7 * ta4 * vel
        - 2.55090145e-9 * ta5 * vel
        - 0.751269505 * vel2
        - 0.00408350271 * ta * vel2
        - 5.21670675e-5 * ta2 * vel2
        + 1.94544667e-6 * ta3 * vel2
        + 1.14099531e-8 * ta4 * vel2
        + 0.158137256 * vel3
        - 6.57263143e-5 * ta * vel3
        + 2.22697524e-7 * ta2 * vel3
        - 4.16117031e-8 * ta3 * vel3
        - 0.0127762753 * vel4
        + 9.66891875e-6 * ta * vel4
        + 2.52785852e-9 * ta2 * vel4
        + 4.56306672e-4 * vel5
        - 1.74202546e-7 * ta * vel5
        - 5.91491269e-6 * vel6
        + 0.398374029 * d_tr
        + 1.83945314e-4 * ta * d_tr
        - 1.73754510e-4 * ta2 * d_tr
        - 7.60781159e-7 * ta3 * d_tr
        + 3.77830287e-8 * ta4 * d_tr
        + 5.43079673e-10 * ta5 * d_tr
        - 0.0200518269 * vel * d_tr
        + 8.92859837e-4 * ta * vel * d_tr
        + 3.45433048e-6 * ta2 * vel * d_tr
        - 3.77925774e-7 * ta3 * vel * d_tr
        - 1.69699377e-9 * ta4 * vel * d_tr
        + 1.69992415e-4 * vel2 * d_tr
        - 4.99204314e-5 * ta * vel2 * d_tr
        + 2.47417178e-7 * ta2 * vel2 * d_tr
        + 1.07596466e-8 * ta3 * vel2 * d_tr
        + 8.49242932e-5 * vel3 * d_tr
        + 1.35191328e-6 * ta * vel3 * d_tr
        - 6.21531254e-9 * ta2 * vel3 * d_tr
        - 4.99410301e-6 * vel4 * d_tr
        - 1.89489258e-8 * ta * vel4 * d_tr
        + 8.15300114e-8 * vel5 * d_tr
        + 7.55043090e-4 * d_tr2
        - 5.65095215e-5 * ta * d_tr2
        - 4.52166564e-7 * ta2 * d_tr2
        + 2.46688878e-8 * ta3 * d_tr2
        + 2.42674348e-10 * ta4 * d_tr2
        + 1.54547250e-4 * vel * d_tr2
        + 5.24110970e-6 * ta * vel * d_tr2
        - 8.75874982e-8 * ta2 * vel * d_tr2
        - 1.50743064e-9 * ta3 * vel * d_tr2
        - 1.56236307e-5 * vel2 * d_tr2
        - 1.33895614e-7 * ta * vel2 * d_tr2
        + 2.49709824e-9 * ta2 * vel2 * d_tr2
        + 6.51711721e-7 * vel3 * d_tr2
        + 1.94960053e-9 * ta * vel3 * d_tr2
        - 1.00361113e-8 * vel4 * d_tr2
        - 1.21206673e-5 * d_tr3
        - 2.18203660e-7 * ta * d_tr3
        + 7.51269482e-9 * ta2 * d_tr3
        + 9.79063848e-11 * ta3 * d_tr3
        + 1.25006734e-6 * vel * d_tr3
        - 1.81584736e-9 * ta * vel * d_tr3
        - 3.52197671e-10 * ta2 * vel * d_tr3
        - 3.36514630e-8 * vel2 * d_tr3
        + 1.35908359e-10 * ta * vel2 * d_tr3
        + 4.17032620e-10 * vel3 * d_tr3
        - 1.30369025e-9 * d_tr4
        + 4.13908461e-10 * ta * d_tr4
        + 9.22652254e-12 * ta2 * d_tr4
        - 5.08220384e-9 * vel * d_tr4
        - 2.24730961e-11 * ta * vel * d_tr4
        + 1.17139133e-10 * vel2 * d_tr4
        + 6.62154879e-10 * d_tr5
        + 4.03863260e-13 * ta * d_tr5
        + 1.95087203e-12 * vel * d_tr5
        - 4.73602469e-12 * d_tr6
        + 5.12733497 * pa_pr
        - 0.312788561 * ta * pa_pr
        - 0.0196701861 * ta2 * pa_pr
        + 9.99690870e-4 * ta3 * pa_pr
        + 9.51738512e-6 * ta4 * pa_pr
        - 4.66426341e-7 * ta5 * pa_pr
        + 0.548050612 * vel * pa_pr
        - 0.00330552823 * ta * vel * pa_pr
        - 0.00164119440 * ta2 * vel * pa_pr
        - 5.16670694e-6 * ta3 * vel * pa_pr
        + 9.52692432e-7 * ta4 * vel * pa_pr
        - 0.0429223622 * vel2 * pa_pr
        + 0.00500845667 * ta * vel2 * pa_pr
        + 1.00601257e-6 * ta2 * vel2 * pa_pr
        - 1.81748644e-6 * ta3 * vel2 * pa_pr
        - 1.25813502e-3 * vel3 * pa_pr
        - 1.79330391e-4 * ta * vel3 * pa_pr
        + 2.34994441e-6 * ta2 * vel3 * pa_pr
        + 1.29735808e-4 * vel4 * pa_pr
        + 1.29064870e-6 * ta * vel4 * pa_pr
        - 2.28558686e-6 * vel5 * pa_pr
        - 0.0369476348 * d_tr * pa_pr
        + 0.00162325322 * ta * d_tr * pa_pr
        - 3.14279680e-5 * ta2 * d_tr * pa_pr
        + 2.59835559e-6 * ta3 * d_tr * pa_pr
        - 4.77136523e-8 * ta4 * d_tr * pa_pr
        + 8.64203390e-3 * vel * d_tr * pa_pr
        - 6.87405181e-4 * ta * vel * d_tr * pa_pr
        - 9.13863872e-6 * ta2 * vel * d_tr * pa_pr
        + 5.15916806e-7 * ta3 * vel * d_tr * pa_pr
        - 3.59217476e-5 * vel2 * d_tr * pa_pr
        + 3.28696511e-5 * ta * vel2 * d_tr * pa_pr
        - 7.10542454e-7 * ta2 * vel2 * d_tr * pa_pr
        - 1.24382300e-5 * vel3 * d_tr * pa_pr
        - 7.38584400e-9 * ta * vel3 * d_tr * pa_pr
        + 2.20609296e-7 * vel4 * d_tr * pa_pr
        - 7.32469180e-4 * d_tr2 * pa_pr
        - 1.87381964e-5 * ta * d_tr2 * pa_pr
        + 4.80925239e-6 * ta2 * d_tr2 * pa_pr
        - 8.75492040e-8 * ta3 * d_tr2 * pa_pr
        + 2.77862930e-5 * vel * d_tr2 * pa_pr
        - 5.06004592e-6 * ta * vel * d_tr2 * pa_pr
        + 1.14325367e-7 * ta2 * vel * d_tr2 * pa_pr
        + 2.53016723e-6 * vel2 * d_tr2 * pa_pr
        - 1.72857035e-8 * ta * vel2 * d_tr2 * pa_pr
        - 3.95079398e-8 * vel3 * d_tr2 * pa_pr
        - 3.59413173e-7 * d_tr3 * pa_pr
        + 7.04388046e-7 * ta * d_tr3 * pa_pr
        - 1.89309167e-8 * ta2 * d_tr3 * pa_pr
        - 4.79768731e-7 * vel * d_tr3 * pa_pr
        + 7.96079978e-9 * ta * vel * d_tr3 * pa_pr
        + 1.62897058e-9 * vel2 * d_tr3 * pa_pr
        + 3.94367674e-8 * d_tr4 * pa_pr
        - 1.18566247e-9 * ta * d_tr4 * pa_pr
        + 3.34678041e-10 * vel * d_tr4 * pa_pr
        - 1.15606447e-10 * d_tr5 * pa_pr
        - 2.80626406 * pa_pr2
        + 0.548712484 * ta * pa_pr2
        - 0.00399428410 * ta2 * pa_pr2
        - 9.54009191e-4 * ta3 * pa_pr2
        + 1.93090978e-5 * ta4 * pa_pr2
        - 0.308806365 * vel * pa_pr2
        + 0.0116952364 * ta * vel * pa_pr2
        + 4.95271903e-4 * ta2 * vel * pa_pr2
        - 1.90710882e-5 * ta3 * vel * pa_pr2
        + 0.00210787756 * vel2 * pa_pr2
        - 6.98445738e-4 * ta * vel2 * pa_pr2
        + 2.30109073e-5 * ta2 * vel2 * pa_pr2
        + 4.17856590e-4 * vel3 * pa_pr2
        - 1.27043871e-5 * ta * vel3 * pa_pr2
        - 3.04620472e-6 * vel4 * pa_pr2
        + 0.0514507424 * d_tr * pa_pr2
        - 0.00432510997 * ta * d_tr * pa_pr2
        + 8.99281156e-5 * ta2 * d_tr * pa_pr2
        - 7.14663943e-7 * ta3 * d_tr * pa_pr2
        - 2.66016305e-4 * vel * d_tr * pa_pr2
        + 2.63789586e-4 * ta * vel * d_tr * pa_pr2
        - 7.01199003e-6 * ta2 * vel * d_tr * pa_pr2
        - 1.06823306e-4 * vel2 * d_tr * pa_pr2
        + 3.61341136e-6 * ta * vel2 * d_tr * pa_pr2
        + 2.29748967e-7 * vel3 * d_tr * pa_pr2
        + 3.04788893e-4 * d_tr2 * pa_pr2
        - 6.42070836e-5 * ta * d_tr2 * pa_pr2
        + 1.16257971e-6 * ta2 * d_tr2 * pa_pr2
        + 7.68023384e-6 * vel * d_tr2 * pa_pr2
        - 5.47446896e-7 * ta * vel * d_tr2 * pa_pr2
        - 3.59937910e-8 * vel2 * d_tr2 * pa_pr2
        - 4.36497725e-6 * d_tr3 * pa_pr2
        + 1.68737969e-7 * ta * d_tr3 * pa_pr2
        + 2.67489271e-8 * vel * d_tr3 * pa_pr2
        + 3.23926897e-9 * d_tr4 * pa_pr2
        - 0.0353874123 * pa_pr3
        - 0.221201190 * ta * pa_pr3
        + 0.0155126038 * ta2 * pa_pr3
        - 2.63917279e-4 * ta3 * pa_pr3
        + 0.0453433455 * vel * pa_pr3
        - 0.00432943862 * ta * vel * pa_pr3
        + 1.45389826e-4 * ta2 * vel * pa_pr3
        + 2.17508610e-4 * vel2 * pa_pr3
        - 6.66724702e-5 * ta * vel2 * pa_pr3
        + 3.33217140e-5 * vel3 * pa_pr3
        - 0.00226921615 * d_tr * pa_pr3
        + 3.80261982e-4 * ta * d_tr * pa_pr3
        - 5.45314314e-9 * ta2 * d_tr * pa_pr3
        - 7.96355448e-4 * vel * d_tr * pa_pr3
        + 2.53458034e-5 * ta * vel * d_tr * pa_pr3
        - 6.31223658e-6 * vel2 * d_tr * pa_pr3
        + 3.02122035e-4 * d_tr2 * pa_pr3
        - 4.77403547e-6 * ta * d_tr2 * pa_pr3
        + 1.73825715e-6 * vel * d_tr2 * pa_pr3
        - 4.09087898e-7 * d_tr3 * pa_pr3
        + 0.614155345 * pa_pr4
        - 0.0616755931 * ta * pa_pr4
        + 0.00133374846 * ta2 * pa_pr4
        + 0.00355375387 * vel * pa_pr4
        - 5.13027851e-4 * ta * vel * pa_pr4
        + 1.02449757e-4 * vel2 * pa_pr4
        - 0.00148526421 * d_tr * pa_pr4
        - 4.11469183e-5 * ta * d_tr * pa_pr4
        - 6.80434415e-6 * vel * d_tr * pa_pr4
        - 9.77675906e-6 * d_tr2 * pa_pr4
        + 0.0882773108 * pa_pr5
        - 0.00301859306 * ta * pa_pr5
        + 0.00104452989 * vel * pa_pr5
        + 2.47090539e-4 * d_tr * pa_pr5
        + 0.00148348065 * pa_pr6
    )


def compute_utci(ta_c, tr_c, vel_10m, rh_pct):
    """Compute Universal Thermal Climate Index (UTCI) [C].

    Delegates to ``ladybug_comfort.utci.universal_thermal_climate_index`` when
    installed; otherwise evaluates the canonical Bröde et al. (2009) 6th-order
    polynomial. Returns ``float('nan')`` if any input is None/NaN/inf.
    """
    if (
        _is_missing(ta_c)
        or _is_missing(tr_c)
        or _is_missing(vel_10m)
        or _is_missing(rh_pct)
    ):
        return float('nan')
    ta = float(ta_c)
    tr = float(tr_c)
    v10 = float(vel_10m)
    rh_in = float(rh_pct)

    try:
        from ladybug_comfort.utci import universal_thermal_climate_index as lbc_utci
        return float(lbc_utci(ta, tr, v10, rh_in))
    except ImportError:
        pass

    vel = max(0.5, min(17.0, v10))
    rh = max(0.0, min(100.0, rh_in))
    eh_pa = saturated_vapor_pressure_hpa(ta) * (rh / 100.0)
    pa_pr = eh_pa / 10.0  # hPa -> kPa
    d_tr = tr - ta
    return float(_utci_polynomial(ta, d_tr, vel, pa_pr))


universal_thermal_climate_index = compute_utci
calc_utci = compute_utci


def utci_stress_category(utci_c, title_case=True):
    """Map UTCI [C] to the official 10-level UTCI thermal stress classification.

    Args:
        utci_c: UTCI value in degrees Celsius (or None/NaN -> ``'Unknown'``).
        title_case: If True (default), return Title Case labels (e.g.
            ``'No Thermal Stress'``); if False, return sentence case (e.g.
            ``'No thermal stress'``).
    """
    if _is_missing(utci_c):
        return 'Unknown'
    val = float(utci_c)
    if val > 46.0:
        label = 'Extreme Heat Stress'
    elif val > 38.0:
        label = 'Very Strong Heat Stress'
    elif val > 32.0:
        label = 'Strong Heat Stress'
    elif val > 26.0:
        label = 'Moderate Heat Stress'
    elif val >= 9.0:
        label = 'No Thermal Stress'
    elif val >= 0.0:
        label = 'Slight Cold Stress'
    elif val >= -13.0:
        label = 'Moderate Cold Stress'
    elif val >= -27.0:
        label = 'Strong Cold Stress'
    elif val >= -40.0:
        label = 'Very Strong Cold Stress'
    else:
        label = 'Extreme Cold Stress'

    if not title_case:
        return label[0] + label[1:].lower()
    return label


def utci_thermal_stress_category(utci_c):
    """Sentence-case UTCI thermal stress classification (e.g. ``'No thermal stress'``)."""
    return utci_stress_category(utci_c, title_case=False)


# ---------------------------------------------------------------------------
# Indoor Thermal Comfort: ISO 7730 Fanger PMV/PPD & Draught Rate (DR)
# ---------------------------------------------------------------------------


def compute_pmv_ppd(ta_c, tr_c, vel_m_s, rh_pct, met=1.1, clo=0.7, wme=0.0):
    """Compute ISO 7730 / Fanger PMV and PPD [%].

    Delegates to ``ladybug_comfort.pmv.fanger_pmv`` when installed; otherwise runs
    the exact pure-Python ISO 7730 iterative solver. Returns ``(nan, nan)`` if any
    input is None/NaN/inf.
    """
    if (
        _is_missing(ta_c)
        or _is_missing(tr_c)
        or _is_missing(vel_m_s)
        or _is_missing(rh_pct)
        or _is_missing(met)
        or _is_missing(clo)
        or _is_missing(wme)
    ):
        return (float('nan'), float('nan'))

    ta = float(ta_c)
    tr = float(tr_c)
    vel = max(0.0, float(vel_m_s))
    rh = max(0.0, min(100.0, float(rh_pct)))
    met_f = float(met)
    clo_f = float(clo)
    wme_f = float(wme)

    try:
        from ladybug_comfort.pmv import fanger_pmv
        pmv, ppd, _ = fanger_pmv(ta, tr, vel, rh, met_f, clo_f, wme_f)
        return (float(pmv), float(ppd))
    except ImportError:
        pass

    pa = rh * 10.0 * math.exp(16.6536 - 4030.183 / (ta + 235.0))

    icl = 0.155 * clo_f
    m = met_f * 58.15
    w = wme_f * 58.15
    mw = m - w
    fcl = 1.0 + 1.29 * icl if icl <= 0.078 else 1.05 + 0.645 * icl

    hcf = 12.1 * math.sqrt(vel)
    taa = ta + 273.0
    tra = tr + 273.0
    tcla = taa + (35.5 - ta) / (3.5 * icl + 0.1)

    p1 = icl * fcl
    p2 = p1 * 3.96
    p3 = p1 * 100.0
    p4 = p1 * taa
    p5 = 308.7 - 0.028 * mw + p2 * ((tra / 100.0) ** 4)
    xn = tcla / 100.0
    xf = tcla / 50.0
    eps = 0.00015

    n = 0
    hc = hcf
    while abs(xn - xf) > eps:
        xf = (xf + xn) / 2.0
        hcn = 2.38 * (abs(100.0 * xf - taa) ** 0.25)
        hc = hcf if hcf > hcn else hcn
        xn = (p5 + p4 * hc - p2 * (xf ** 4)) / (100.0 + p3 * hc)
        n += 1
        if n > 150:
            break

    tcl = 100.0 * xn - 273.0
    hl1 = 3.05e-3 * (5733.0 - 6.99 * mw - pa)
    hl2 = 0.42 * (mw - 58.15) if mw > 58.15 else 0.0
    hl3 = 1.7e-5 * m * (5867.0 - pa)
    hl4 = 0.0014 * m * (34.0 - ta)
    hl5 = 3.96 * fcl * ((xn ** 4) - ((tra / 100.0) ** 4))
    hl6 = fcl * hc * (tcl - ta)

    ts = 0.303 * math.exp(-0.036 * m) + 0.028
    pmv = ts * (mw - hl1 - hl2 - hl3 - hl4 - hl5 - hl6)
    ppd = 100.0 - 95.0 * math.exp(-0.03353 * (pmv ** 4) - 0.2179 * (pmv ** 2))
    return (float(pmv), float(ppd))


calc_pmv_ppd = compute_pmv_ppd


def compute_draught_rate(ta_c, vel_m_s, tu_pct=40.0):
    """Compute ISO 7730 Draught Rate (DR) [%].

    ``DR = (34 - Ta) * (v - 0.05)^0.62 * (0.37 * v * Tu + 3.14)``

    Returns ``float('nan')`` if any input is None/NaN/inf.
    """
    if _is_missing(ta_c) or _is_missing(vel_m_s) or _is_missing(tu_pct):
        return float('nan')
    ta = float(ta_c)
    vel = float(vel_m_s)
    if vel <= 0.05 or ta >= 34.0:
        return 0.0
    tu = max(0.0, min(100.0, float(tu_pct)))
    dr = (34.0 - ta) * ((vel - 0.05) ** 0.62) * (0.37 * vel * tu + 3.14)
    return float(max(0.0, min(100.0, dr)))


calc_draught_rate = compute_draught_rate


def pmv_comfort_category(pmv):
    """Classify indoor thermal comfort per ISO 7730 from ``|PMV|``."""
    if _is_missing(pmv):
        return 'Unknown'
    ap = abs(float(pmv))
    if ap <= 0.2:
        return 'Category A'
    if ap <= 0.5:
        return 'Category B'
    if ap <= 0.7:
        return 'Category C'
    return 'Outside'


# ---------------------------------------------------------------------------
# Spatial Comfort Result Containers & NaN-Safe Evaluators
# ---------------------------------------------------------------------------


class SpatialUTCIResult(object):
    """Per-point spatial outdoor UTCI result aligned 1:1 with a ``ProbeResult``."""

    __slots__ = (
        'identifier', 'points', 'utci_c', 'categories', 'air_temp_c',
        'mrt_c', 'rh_pct', 'wind_speed_ped', 'wind_speed_10m', 'mesh',
    )

    def __init__(
        self,
        identifier,
        points,
        utci_c,
        categories,
        air_temp_c,
        mrt_c,
        rh_pct,
        wind_speed_ped,
        wind_speed_10m,
        mesh=None,
    ):
        self.identifier = identifier
        self.points = tuple(points)
        self.utci_c = list(utci_c)
        self.categories = list(categories)
        self.air_temp_c = list(air_temp_c)
        self.mrt_c = list(mrt_c)
        self.rh_pct = list(rh_pct)
        self.wind_speed_ped = list(wind_speed_ped)
        self.wind_speed_10m = list(wind_speed_10m)
        self.mesh = mesh

    @property
    def thermal_stress_categories(self):
        return self.categories

    @property
    def wind_speed_10m_m_s(self):
        return self.wind_speed_10m

    @property
    def relative_humidity_pct(self):
        return self.rh_pct

    def to_dict(self):
        return {
            'type': 'SpatialUTCIResult',
            'identifier': self.identifier,
            'points': [p.to_dict() for p in self.points],
            'utci_c': [_sanitize_json_float(v) for v in self.utci_c],
            'categories': list(self.categories),
            'air_temp_c': [_sanitize_json_float(v) for v in self.air_temp_c],
            'mrt_c': [_sanitize_json_float(v) for v in self.mrt_c],
            'rh_pct': [_sanitize_json_float(v) for v in self.rh_pct],
            'wind_speed_ped': [_sanitize_json_float(v) for v in self.wind_speed_ped],
            'wind_speed_10m': [_sanitize_json_float(v) for v in self.wind_speed_10m],
            'mesh': self.mesh.to_dict() if self.mesh is not None else None,
        }

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'SpatialUTCIResult({}, points={})'.format(self.identifier, len(self.points))


class SpatialPMVResult(object):
    """Per-point spatial indoor PMV / PPD / Draught Rate result aligned 1:1 with ``ProbeResult``."""

    __slots__ = (
        'identifier', 'points', 'pmv', 'ppd', 'draught_rate',
        'comfort_categories', 'air_temp_c', 'mrt_c', 'air_speed_m_s',
        'relative_humidity_pct', 'met', 'clo', 'mesh',
    )

    def __init__(
        self,
        identifier,
        points,
        pmv,
        ppd,
        draught_rate,
        comfort_categories,
        air_temp_c,
        mrt_c,
        air_speed_m_s,
        relative_humidity_pct,
        met=1.1,
        clo=0.7,
        mesh=None,
    ):
        self.identifier = identifier
        self.points = tuple(points)
        self.pmv = list(pmv)
        self.ppd = list(ppd)
        self.draught_rate = list(draught_rate)
        self.comfort_categories = list(comfort_categories)
        self.air_temp_c = list(air_temp_c)
        self.mrt_c = list(mrt_c)
        self.air_speed_m_s = list(air_speed_m_s)
        self.relative_humidity_pct = list(relative_humidity_pct)
        self.met = float(met)
        self.clo = float(clo)
        self.mesh = mesh

    def to_dict(self):
        return {
            'type': 'SpatialPMVResult',
            'identifier': self.identifier,
            'points': [p.to_dict() for p in self.points],
            'pmv': [_sanitize_json_float(v) for v in self.pmv],
            'ppd': [_sanitize_json_float(v) for v in self.ppd],
            'draught_rate': [_sanitize_json_float(v) for v in self.draught_rate],
            'comfort_categories': list(self.comfort_categories),
            'air_temp_c': [_sanitize_json_float(v) for v in self.air_temp_c],
            'mrt_c': [_sanitize_json_float(v) for v in self.mrt_c],
            'air_speed_m_s': [_sanitize_json_float(v) for v in self.air_speed_m_s],
            'relative_humidity_pct': [_sanitize_json_float(v) for v in self.relative_humidity_pct],
            'met': self.met,
            'clo': self.clo,
            'mesh': self.mesh.to_dict() if self.mesh is not None else None,
        }

    def ToString(self):
        return self.__repr__()

    def __repr__(self):
        return 'SpatialPMVResult({}, points={})'.format(self.identifier, len(self.points))


def compute_spatial_utci(
    probe_result,
    mrt_c=None,
    relative_humidity_pct=50.0,
    default_air_temp_c=None,
    pedestrian_height_m=1.1,
    roughness_z0=0.1,
    velocity_field='U',
    temperature_field='T',
    humidity_field='w',
    pressure_pa=101325.0,
    identifier=None,
    nan_for_missing=False,
    title_case_categories=True,
):
    """Compute NaN-safe spatial outdoor UTCI across a ``ProbeResult``.

    Preserves 1:1 point indexing for out-of-domain probes (emitting ``None`` when
    ``nan_for_missing=False`` or ``float('nan')`` when ``nan_for_missing=True``,
    with ``'Unknown'`` stress category).
    """
    if not isinstance(probe_result, ProbeResult):
        raise TypeError('Expected ProbeResult, got {}.'.format(type(probe_result).__name__))
    if velocity_field not in probe_result.fields:
        raise KeyError(
            'Velocity field {!r} not found in ProbeResult fields: {}'.format(
                velocity_field, list(probe_result.fields.keys())
            )
        )

    missing_val = float('nan') if nan_for_missing else None
    n_pts = len(probe_result.points)
    u_mags = probe_result.velocity_magnitudes(field_name=velocity_field, nan_for_missing=False)
    t_vals = probe_result.fields.get(temperature_field)
    w_vals = probe_result.fields.get(humidity_field)

    mrt_list = _expand_per_point(mrt_c, n_pts, 'mrt_c')
    rh_fallback = _expand_per_point(relative_humidity_pct, n_pts, 'relative_humidity_pct')

    utci_out = []
    cats_out = []
    ta_out = []
    mrt_out = []
    rh_out = []
    v_ped_out = []
    v10_out = []

    for i in range(n_pts):
        spd = u_mags[i]
        raw_mrt = None if mrt_list is None else mrt_list[i]

        if t_vals is not None:
            ta = _extract_temp_c(t_vals[i])
        elif default_air_temp_c is not None and not _is_missing(default_air_temp_c):
            ta = float(default_air_temp_c)
        else:
            ta = None

        if _is_missing(spd) or ta is None:
            utci_out.append(missing_val)
            cats_out.append('Unknown')
            ta_out.append(missing_val if ta is None else ta)
            mrt_out.append(missing_val if raw_mrt is None else raw_mrt)
            rh_out.append(missing_val)
            v_ped_out.append(missing_val if _is_missing(spd) else float(spd))
            v10_out.append(missing_val)
            continue

        tr = ta if mrt_list is None else raw_mrt
        if tr is None:
            utci_out.append(missing_val)
            cats_out.append('Unknown')
            ta_out.append(ta)
            mrt_out.append(missing_val)
            rh_out.append(missing_val)
            v_ped_out.append(float(spd))
            v10_out.append(missing_val)
            continue

        if w_vals is not None and not _is_missing(w_vals[i]):
            rh = humidity_ratio_to_rh(float(w_vals[i]), ta + 273.15, pressure_pa=pressure_pa)
        else:
            rh_val = None if rh_fallback is None else rh_fallback[i]
            rh = 50.0 if rh_val is None else float(rh_val)

        v_ped = max(0.0, float(spd))
        v10 = scale_wind_to_10m(v_ped, z_ped=pedestrian_height_m, z0=roughness_z0)
        u_val = compute_utci(ta, tr, v10, rh)

        if _is_missing(u_val):
            utci_out.append(missing_val)
            cats_out.append('Unknown')
        else:
            utci_out.append(u_val)
            cats_out.append(utci_stress_category(u_val, title_case=title_case_categories))
        ta_out.append(ta)
        mrt_out.append(tr)
        rh_out.append(rh)
        v_ped_out.append(v_ped)
        v10_out.append(v10)

    return SpatialUTCIResult(
        identifier=identifier if identifier is not None else probe_result.identifier,
        points=probe_result.points,
        utci_c=utci_out,
        categories=cats_out,
        air_temp_c=ta_out,
        mrt_c=mrt_out,
        rh_pct=rh_out,
        wind_speed_ped=v_ped_out,
        wind_speed_10m=v10_out,
        mesh=probe_result.mesh,
    )


def compute_spatial_pmv(
    probe_result,
    mrt_c=None,
    rh_pct=50.0,
    met=1.1,
    clo=0.7,
    wme=0.0,
    default_air_temp_c=22.0,
    velocity_field='U',
    temp_field='T',
    humidity_field='w',
    tke_field='k',
    default_tu_pct=40.0,
    pressure_pa=101325.0,
    identifier=None,
    nan_for_missing=False,
):
    """Compute NaN-safe indoor spatial PMV, PPD [%], and Draught Rate [%] from ``ProbeResult``.

    Preserves 1:1 point indexing for out-of-domain probes (emitting ``None`` when
    ``nan_for_missing=False`` or ``float('nan')`` when ``nan_for_missing=True``).
    """
    if not isinstance(probe_result, ProbeResult):
        raise TypeError('Expected ProbeResult, got {}.'.format(type(probe_result).__name__))
    if velocity_field not in probe_result.fields:
        raise KeyError(
            'Velocity field {!r} not found in ProbeResult fields: {}'.format(
                velocity_field, list(probe_result.fields.keys())
            )
        )

    missing_val = float('nan') if nan_for_missing else None
    n_pts = len(probe_result.points)
    speeds = probe_result.velocity_magnitudes(velocity_field, nan_for_missing=False)
    t_vals = probe_result.fields.get(temp_field)
    w_vals = probe_result.fields.get(humidity_field)
    k_vals = probe_result.fields.get(tke_field)

    mrt_list = _expand_per_point(mrt_c, n_pts, 'mrt_c')
    rh_fallback = _expand_per_point(rh_pct, n_pts, 'rh_pct')

    pmv_out = []
    ppd_out = []
    dr_out = []
    cats_out = []
    ta_out = []
    mrt_out = []
    vel_out = []
    rh_out = []

    for i in range(n_pts):
        spd = speeds[i]
        raw_mrt = None if mrt_list is None else mrt_list[i]

        if _is_missing(spd):
            pmv_out.append(missing_val)
            ppd_out.append(missing_val)
            dr_out.append(missing_val)
            cats_out.append('Unknown')
            ta_out.append(missing_val)
            mrt_out.append(missing_val if raw_mrt is None else raw_mrt)
            vel_out.append(missing_val)
            rh_out.append(missing_val)
            continue

        if t_vals is not None:
            ta = _extract_temp_c(t_vals[i])
        elif default_air_temp_c is not None and not _is_missing(default_air_temp_c):
            ta = float(default_air_temp_c)
        else:
            ta = None

        if ta is None:
            pmv_out.append(missing_val)
            ppd_out.append(missing_val)
            dr_out.append(missing_val)
            cats_out.append('Unknown')
            ta_out.append(missing_val)
            mrt_out.append(missing_val if raw_mrt is None else raw_mrt)
            vel_out.append(missing_val)
            rh_out.append(missing_val)
            continue

        tr = ta if mrt_list is None else raw_mrt
        if tr is None:
            pmv_out.append(missing_val)
            ppd_out.append(missing_val)
            dr_out.append(missing_val)
            cats_out.append('Unknown')
            ta_out.append(ta)
            mrt_out.append(missing_val)
            vel_out.append(missing_val)
            rh_out.append(missing_val)
            continue

        if w_vals is not None and not _is_missing(w_vals[i]):
            rh = humidity_ratio_to_rh(float(w_vals[i]), ta + 273.15, pressure_pa=pressure_pa)
        else:
            rh_val = None if rh_fallback is None else rh_fallback[i]
            rh = 50.0 if rh_val is None else float(rh_val)

        v = max(0.0, float(spd))
        if k_vals is not None and not _is_missing(k_vals[i]) and v > 1e-6:
            k_val = max(0.0, float(k_vals[i]))
            tu_pct = min(100.0, 100.0 * math.sqrt((2.0 / 3.0) * k_val) / v)
        else:
            tu_pct = float(default_tu_pct)

        pmv_val, ppd_val = compute_pmv_ppd(ta, tr, v, rh, met=met, clo=clo, wme=wme)
        dr_val = compute_draught_rate(ta, v, tu_pct=tu_pct)

        if _is_missing(pmv_val):
            pmv_out.append(missing_val)
            ppd_out.append(missing_val)
            dr_out.append(missing_val)
            cats_out.append('Unknown')
        else:
            pmv_out.append(pmv_val)
            ppd_out.append(ppd_val)
            dr_out.append(dr_val)
            cats_out.append(pmv_comfort_category(pmv_val))
        ta_out.append(ta)
        mrt_out.append(tr)
        vel_out.append(v)
        rh_out.append(rh)

    return SpatialPMVResult(
        identifier=identifier if identifier is not None else probe_result.identifier,
        points=probe_result.points,
        pmv=pmv_out,
        ppd=ppd_out,
        draught_rate=dr_out,
        comfort_categories=cats_out,
        air_temp_c=ta_out,
        mrt_c=mrt_out,
        air_speed_m_s=vel_out,
        relative_humidity_pct=rh_out,
        met=met,
        clo=clo,
        mesh=probe_result.mesh,
    )


__all__ = [
    'saturated_vapor_pressure_hpa',
    'humidity_ratio_to_rh',
    'rh_to_humidity_ratio',
    'specific_humidity_to_rh_pct',
    'scale_wind_to_10m',
    'compute_utci',
    'universal_thermal_climate_index',
    'calc_utci',
    'utci_stress_category',
    'utci_thermal_stress_category',
    'compute_pmv_ppd',
    'calc_pmv_ppd',
    'compute_draught_rate',
    'calc_draught_rate',
    'pmv_comfort_category',
    'SpatialUTCIResult',
    'SpatialPMVResult',
    'compute_spatial_utci',
    'compute_spatial_pmv',
]
