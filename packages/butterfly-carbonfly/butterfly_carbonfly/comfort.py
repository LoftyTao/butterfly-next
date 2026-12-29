"""Pure-Python Gagge two-node thermal comfort models (awake & sleep) and spatial evaluation.

Zero-numpy implementation adapted from ``pythermalcomfort`` (Federico Tartarini,
MIT License) and Carbonfly (E3D RWTH Aachen University, SoftwareX 2026):
- Gagge, A. P., Fobelets, A. P., & Berglund, L. G. (1986): Two-node awake model.
- Yan, S., Xiong, J., Kim, J., & de Dear, R. (2022): Two-node sleep model.
"""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence


POSTURE_SITTING = "sitting"
POSTURE_STANDING = "standing"
POSTURE_SLEEPING = "sleeping"
MET_TO_W_M2 = 58.2


def _is_missing(val: Any) -> bool:
    if val is None or isinstance(val, bool):
        return True
    if isinstance(val, (int, float)):
        return math.isnan(val) or math.isinf(val)
    if isinstance(val, (list, tuple)):
        return any(_is_missing(v) for v in val)
    return False


def _p_sat_torr(temp_c: float) -> float:
    """Estimate saturation vapor pressure [torr] at dry-bulb temperature [°C]."""
    return math.exp(18.6686 - 4030.183 / (temp_c + 235.0))


def _extract_temp_c(raw_t: Any) -> float | None:
    if _is_missing(raw_t):
        return None
    val = float(raw_t)
    return val - 273.15 if val > 150.0 else val


def _expand_per_point(value: Any, n_points: int, label: str) -> list[float | None] | None:
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        fval = float(value)
        return [None if _is_missing(fval) else fval] * n_points
    seq = list(value)
    if len(seq) != n_points:
        raise ValueError(f"{label} length ({len(seq)}) must match point count ({n_points}).")
    return [None if _is_missing(v) else float(v) for v in seq]


def gagge_two_node(
    tdb: float,
    tr: float,
    v: float,
    rh: float,
    met: float = 1.2,
    clo: float = 0.5,
    wme: float = 0.0,
    body_surface_area: float = 1.8258,
    p_atm: float = 101325.0,
    position: str = POSTURE_SITTING,
    max_skin_blood_flow: float = 90.0,
    max_sweating: float = 500.0,
    w_max: float | None = None,
    *,
    round_output: bool = True,
    calculate_ce: bool = False,
) -> dict[str, float]:
    """Pure-Python scalar Gagge Two-Node thermal comfort model (Gagge et al. 1986).

    Args:
        tdb: Dry-bulb air temperature [°C].
        tr: Mean radiant temperature [°C].
        v: Air speed [m/s].
        rh: Relative humidity [%].
        met: Metabolic rate [met] (default 1.2).
        clo: Clothing insulation [clo] (default 0.5).
        wme: External mechanical work [met] (default 0.0).
        body_surface_area: Du Bois body surface area [m²] (default 1.8258).
        p_atm: Atmospheric pressure [Pa] (default 101325.0).
        position: ``'sitting'`` or ``'standing'`` (default ``'sitting'``).
        max_skin_blood_flow: Maximum skin blood flow [L/(h·m²)] (default 90.0).
        max_sweating: Maximum regulatory sweating [g/(h·m²)] (default 500.0).
        w_max: Optional override for maximum skin wettedness.
        round_output: Round output scalars to 2 decimal places (default True).
        calculate_ce: Cooling effect mode flag (default False).

    Returns:
        Dict with keys ``e_skin``, ``e_rsw``, ``e_max``, ``q_sensible``, ``q_skin``,
        ``q_res``, ``t_core``, ``t_skin``, ``m_bl``, ``m_rsw``, ``w``, ``w_max``,
        ``set``, ``et``, ``pmv_gagge``, ``pmv_set``, ``disc``, ``t_sens``.
    """
    tdb_f = float(tdb)
    tr_f = float(tr)
    rh_f = max(0.0, min(100.0, float(rh)))
    met_f = float(met)
    clo_f = max(0.0, float(clo))
    wme_f = float(wme)
    bsa_f = float(body_surface_area)
    p_atm_f = float(p_atm)
    pos = str(position).strip().lower()
    if pos not in (POSTURE_SITTING, POSTURE_STANDING):
        pos = POSTURE_STANDING

    vapor_pressure = rh_f * _p_sat_torr(tdb_f) / 100.0
    air_speed = max(float(v), 0.1)

    k_clo = 0.25
    body_weight = 70.0
    met_factor = MET_TO_W_M2
    sbc = 5.6697e-8
    c_sw = 170.0
    c_dil = 120.0
    c_str = 0.5

    temp_skin_neutral = 33.7
    temp_core_neutral = 36.8
    alfa = 0.1
    temp_body_neutral = alfa * temp_skin_neutral + (1.0 - alfa) * temp_core_neutral
    skin_blood_flow_neutral = 6.3

    t_skin = temp_skin_neutral
    t_core = temp_core_neutral
    m_bl = skin_blood_flow_neutral

    e_skin = 0.1 * met_f
    q_sensible = 0.0
    w = 0.0
    e_rsw = 0.0
    e_diff = 0.0
    e_max = 0.0
    m_rsw = 0.0
    e_req = 0.0
    r_ea = 0.0
    r_ecl = 0.0

    pressure_in_atm = p_atm_f / 101325.0
    sim_minutes = 60

    r_clo = 0.155 * clo_f
    f_a_cl = 1.0 + 0.15 * clo_f
    lr = 2.2 / pressure_in_atm
    rm = (met_f - wme_f) * met_factor
    m = met_f * met_factor

    e_comfort = max(0.42 * (rm - met_factor), 0.0)
    i_cl = 0.45 if clo_f > 0.0 else 1.0

    if w_max is None:
        w_max_val = (0.59 * (air_speed ** -0.08)) if clo_f > 0.0 else (0.38 * (air_speed ** -0.29))
    else:
        w_max_val = float(w_max)

    h_cc = 3.0 * (pressure_in_atm ** 0.53)
    h_fc = 8.600001 * ((air_speed * pressure_in_atm) ** 0.53)
    h_cc = max(h_cc, h_fc)
    if (not calculate_ce) and met_f > 0.85:
        h_c_met = 5.66 * ((met_f - 0.85) ** 0.39)
        h_cc = max(h_cc, h_c_met)

    h_r = 4.7
    h_t = h_r + h_cc
    r_a = 1.0 / (f_a_cl * h_t)
    t_op = (h_r * tr_f + h_cc * tdb_f) / h_t

    t_body = alfa * t_skin + (1.0 - alfa) * t_core
    q_res = 0.0023 * m * (44.0 - vapor_pressure)
    c_res = 0.0014 * m * (34.0 - tdb_f)

    area_ratio = 0.7 if pos == POSTURE_SITTING else 0.73

    for _ in range(sim_minutes):
        t_cl = (r_a * t_skin + r_clo * t_op) / (r_a + r_clo)
        for _iter in range(150):
            h_r = 4.0 * 0.95 * sbc * (((t_cl + tr_f) / 2.0 + 273.15) ** 3.0) * area_ratio
            h_t = h_r + h_cc
            r_a = 1.0 / (f_a_cl * h_t)
            t_op = (h_r * tr_f + h_cc * tdb_f) / h_t
            t_cl_new = (r_a * t_skin + r_clo * t_op) / (r_a + r_clo)
            if abs(t_cl_new - t_cl) <= 0.01:
                t_cl = t_cl_new
                break
            t_cl = t_cl_new

        q_sensible = (t_skin - t_op) / (r_a + r_clo)
        hf_cs = (t_core - t_skin) * (5.28 + 1.163 * m_bl)
        s_core = m - hf_cs - q_res - c_res - wme_f
        s_skin = hf_cs - q_sensible - e_skin
        tc_sk = 0.97 * alfa * body_weight
        tc_cr = 0.97 * (1.0 - alfa) * body_weight
        d_t_sk = (s_skin * bsa_f) / (tc_sk * 60.0)
        d_t_cr = (s_core * bsa_f) / (tc_cr * 60.0)
        t_skin += d_t_sk
        t_core += d_t_cr
        t_body = alfa * t_skin + (1.0 - alfa) * t_core

        sk_sig = t_skin - temp_skin_neutral
        warm_sk = sk_sig if sk_sig > 0.0 else 0.0
        colds = (-sk_sig) if (-sk_sig) > 0.0 else 0.0

        c_reg_sig = t_core - temp_core_neutral
        c_warm = c_reg_sig if c_reg_sig > 0.0 else 0.0
        c_cold = (-c_reg_sig) if (-c_reg_sig) > 0.0 else 0.0

        bd_sig = t_body - temp_body_neutral
        warm_b = bd_sig if bd_sig > 0.0 else 0.0

        m_bl = (skin_blood_flow_neutral + c_dil * c_warm) / (1.0 + c_str * colds)
        m_bl = max(0.5, min(m_bl, float(max_skin_blood_flow)))

        m_rsw = min(c_sw * warm_b * math.exp(warm_sk / 10.7), float(max_sweating))
        e_rsw = 0.68 * m_rsw

        r_ea = 1.0 / (lr * f_a_cl * h_cc)
        r_ecl = r_clo / (lr * i_cl)
        e_req = rm - q_res - c_res - q_sensible
        e_max = (_p_sat_torr(t_skin) - vapor_pressure) / (r_ea + r_ecl)
        if e_max == 0.0:
            e_max = 1e-3

        p_rsw = e_rsw / e_max
        w = 0.06 + 0.94 * p_rsw
        e_diff = w * e_max - e_rsw
        if w > w_max_val:
            w = w_max_val
            p_rsw = w_max_val / 0.94
            e_rsw = p_rsw * e_max
            e_diff = 0.06 * (1.0 - p_rsw) * e_max
        if e_max < 0.0:
            e_diff = 0.0
            e_rsw = 0.0
            w = w_max_val

        e_skin = e_rsw + e_diff
        m_rsw = e_rsw / 0.68
        met_shivering = 19.4 * colds * c_cold
        m = rm + met_shivering
        alfa = 0.0417737 + 0.7451833 / (m_bl + 0.585417)

    q_skin = q_sensible + e_skin
    p_s_sk = _p_sat_torr(t_skin)

    # Standard environment for SET
    h_r_s = h_r
    h_c_s = 3.0 * (pressure_in_atm ** 0.53)
    if (not calculate_ce) and met_f > 0.85:
        h_c_met = 5.66 * ((met_f - 0.85) ** 0.39)
        h_c_s = max(h_c_s, h_c_met)
    h_c_s = max(h_c_s, 3.0)
    h_t_s = h_c_s + h_r_s

    r_clo_s = 1.52 / ((met_f - wme_f / met_factor) + 0.6944) - 0.1835
    r_cl_s = 0.155 * r_clo_s
    f_a_cl_s = 1.0 + k_clo * r_clo_s
    f_cl_s = 1.0 / (1.0 + 0.155 * f_a_cl_s * h_t_s * r_clo_s)
    i_m_s = 0.45
    i_cl_s = i_m_s * h_c_s / h_t_s * (1.0 - f_cl_s) / (h_c_s / h_t_s - f_cl_s * i_m_s)
    r_a_s = 1.0 / (f_a_cl_s * h_t_s)
    r_ea_s = 1.0 / (lr * f_a_cl_s * h_c_s)
    r_ecl_s = r_cl_s / (lr * i_cl_s)
    h_d_s = 1.0 / (r_a_s + r_cl_s)
    h_e_s = 1.0 / (r_ea_s + r_ecl_s)

    delta = 1e-4
    dx = 1e6
    _set = round(t_skin - q_skin / h_d_s, 2)
    for _ in range(200):
        if abs(dx) <= 0.01:
            break
        err_1 = q_skin - h_d_s * (t_skin - _set) - w * h_e_s * (p_s_sk - 0.5 * _p_sat_torr(_set))
        err_2 = q_skin - h_d_s * (t_skin - (_set + delta)) - w * h_e_s * (p_s_sk - 0.5 * _p_sat_torr(_set + delta))
        denom = err_2 - err_1
        if abs(denom) < 1e-12:
            break
        new_set = _set - delta * err_1 / denom
        dx = new_set - _set
        _set = new_set

    h_d = 1.0 / (r_a + r_clo)
    h_e = 1.0 / (r_ea + r_ecl)
    et = t_skin - q_skin / h_d
    dx = 1e6
    for _ in range(200):
        if abs(dx) <= 0.01:
            break
        err_1 = q_skin - h_d * (t_skin - et) - w * h_e * (p_s_sk - 0.5 * _p_sat_torr(et))
        err_2 = q_skin - h_d * (t_skin - (et + delta)) - w * h_e * (p_s_sk - 0.5 * _p_sat_torr(et + delta))
        denom = err_2 - err_1
        if abs(denom) < 1e-12:
            break
        new_et = et - delta * err_1 / denom
        dx = new_et - et
        et = new_et

    tbm_l = (0.194 / MET_TO_W_M2) * rm + 36.301
    tbm_h = (0.347 / MET_TO_W_M2) * rm + 36.669

    if t_body < tbm_l:
        t_sens = 0.4685 * (t_body - tbm_l)
    elif t_body < tbm_h:
        t_sens = w_max_val * 4.7 * (t_body - tbm_l) / (tbm_h - tbm_l)
    else:
        t_sens = w_max_val * 4.7 + 0.4685 * (t_body - tbm_h)

    disc_denom = e_max * w_max_val - e_comfort - e_diff
    disc = 4.7 * (e_rsw - e_comfort) / disc_denom if abs(disc_denom) > 1e-12 else t_sens
    if disc <= 0.0:
        disc = t_sens

    pmv_gagge = (0.303 * math.exp(-0.036 * m) + 0.028) * (e_req - e_comfort - e_diff)
    dry_set = h_d_s * (t_skin - _set)
    e_req_set = rm - c_res - q_res - dry_set
    pmv_set = (0.303 * math.exp(-0.036 * m) + 0.028) * (e_req_set - e_comfort - e_diff)

    out: dict[str, float] = {
        "e_skin": e_skin,
        "e_rsw": e_rsw,
        "e_max": e_max,
        "q_sensible": q_sensible,
        "q_skin": q_skin,
        "q_res": q_res,
        "t_core": t_core,
        "t_skin": t_skin,
        "m_bl": m_bl,
        "m_rsw": m_rsw,
        "w": w,
        "w_max": w_max_val,
        "set": _set,
        "et": et,
        "pmv_gagge": pmv_gagge,
        "pmv_set": pmv_set,
        "disc": disc,
        "t_sens": t_sens,
    }
    if round_output:
        for k, val in out.items():
            out[k] = round(float(val), 2)
    return out


def gagge_two_node_sleep(
    tdb: float,
    tr: float,
    v: float,
    rh: float,
    thickness_quilt: float = 1.76,
    height: float = 1.7,
    weight: float = 65.0,
    p_atm: float = 101325.0,
    *,
    clo: float = 0.5,
    wme: float = 0.0,
    ltime: int = 1,
    c_sw: float = 170.0,
    c_dil: float = 120.0,
    c_str: float = 0.5,
    temp_skin_neutral: float = 33.7,
    temp_core_neutral: float = 36.8,
    e_skin: float = 0.094,
    alfa: float = 0.1,
    skin_blood_flow: float = 6.3,
    met_shivering: float = 0.0,
    round_output: bool = True,
) -> dict[str, float]:
    """Pure-Python Gagge two-node model adapted for sleeping thermal environments (Yan et al. 2022).

    Note:
        ``height`` accepts either meters (e.g. ``1.7``) or centimeters (e.g. ``170.0``);
        values ``<= 3.0`` are automatically converted to centimeters for the Mosteller BSA formula.
    """
    tdb_f = float(tdb)
    tr_f = float(tr)
    v_eff = max(float(v), 0.1)
    rh_f = max(0.0, min(100.0, float(rh)))
    clo_f = max(0.0, float(clo))
    thick_f = max(0.0, float(thickness_quilt))
    wme_f = float(wme)
    p_atm_f = float(p_atm)
    weight_f = float(weight)
    height_cm = float(height) * 100.0 if float(height) <= 3.0 else float(height)

    # Polynomial metabolic rate & neutral core temperature at start of sleep (Yan et al. 2022)
    step_hr = -1.0 / 60.0
    met = (
        -5.75e-13 * (step_hr ** 5)
        + 7.85521e-10 * (step_hr ** 4)
        - 3.9173563e-7 * (step_hr ** 3)
        + 8.7620232151e-5 * (step_hr ** 2)
        - 8.801558913211e-3 * step_hr
        + 1.09952538864493
    )
    t_core_poly = 0.022234 * (step_hr ** 2) - 0.27677 * step_hr + 37.02

    m = met * MET_TO_W_M2
    w_ext = wme_f * MET_TO_W_M2
    k_clo = 0.25
    temp_body_neutral = 36.49
    skin_blood_flow_neutral = 6.3
    sbc = 5.6697e-8
    sa = ((height_cm * weight_f) / 3600.0) ** 0.5

    t_skin = float(temp_skin_neutral)
    t_core = float(t_core_poly if temp_core_neutral == 36.8 else temp_core_neutral)
    t_core_ref = t_core
    rmm = m
    e_skin_v = float(e_skin)
    alfa_v = float(alfa)
    sbf = float(skin_blood_flow)
    met_shiv = float(met_shivering)

    e_rsw = 0.0
    e_diff = 0.0
    e_max = 1e-3
    dry = 0.0
    r_ea = 1.0
    r_ecl = 0.0
    p_wet = 0.06
    t_body = alfa_v * t_skin + (1.0 - alfa_v) * t_core

    pressure_in_atm = p_atm_f / 101325.0
    r_clo = 0.155 * clo_f
    f_a_cl = max(0.1, 0.0308 * thick_f + 0.7695)
    lr = 2.2 / pressure_in_atm
    pa = rh_f * _p_sat_torr(tdb_f) / 100.0

    if clo_f <= 0.0:
        w_max_val = 0.38 * (v_eff ** -0.29)
        i_cl = 1.0
    else:
        w_max_val = 0.59 * (v_eff ** -0.08)
        i_cl = 0.45

    temp_diff = max(abs(t_skin - tdb_f), 1e-3)
    chc = max(0.5, 4.4854 * (temp_diff ** 0.2740) * (v_eff ** 0.1242))
    h_r = 3.235
    ctc = h_r + chc
    r_a = 1.0 / (f_a_cl * ctc)
    t_op = (h_r * tr_f + chc * tdb_f) / ctc
    t_cl = t_op + (t_skin - t_op) / (ctc * (r_a + r_clo))
    t_cl_old = t_cl
    converged = False

    n_steps = max(1, int(ltime))
    for _ in range(n_steps):
        if converged:
            t_cl = (r_a * t_skin + r_clo * t_op) / (r_a + r_clo)
            if abs(t_cl - t_cl_old) > 0.01:
                converged = False
                t_cl_old = t_cl

        for _iter in range(100):
            if converged:
                break
            h_r = 4.0 * sbc * (((t_cl + tr_f) / 2.0 + 273.15) ** 3.0) * 0.72
            ctc = h_r + chc
            r_a = 1.0 / (f_a_cl * ctc)
            t_op = (h_r * tr_f + chc * tdb_f) / ctc
            t_cl = (r_a * t_skin + r_clo * t_op) / (r_a + r_clo)
            if abs(t_cl - t_cl_old) <= 0.01:
                converged = True
            else:
                t_cl_old = t_cl

        dry = (t_skin - t_op) / (r_a + r_clo)
        hf_cs = (t_core - t_skin) * (5.28 + 1.163 * sbf)
        q_res = 0.0023 * m * (44.0 - pa)
        c_res = 0.0014 * m * (34.0 - tdb_f)
        s_core = m - hf_cs - q_res - c_res - w_ext
        s_skin = hf_cs - dry - e_skin_v
        tc_sk = 0.97 * alfa_v * weight_f
        tc_cr = 0.97 * (1.0 - alfa_v) * weight_f
        t_skin += (s_skin * sa) / (tc_sk * 60.0)
        t_core += (s_core * sa) / (tc_cr * 60.0)
        t_body = alfa_v * t_skin + (1.0 - alfa_v) * t_core

        warm_sk = max(t_skin - 33.7, 0.0)
        cold_s = max(33.7 - t_skin, 0.0)
        warm_c = max(t_core - t_core_ref, 0.0)
        cold_c = max(t_core_ref - t_core, 0.0)
        warm_b = max(t_body - temp_body_neutral, 0.0)

        sbf = (skin_blood_flow_neutral + c_dil * warm_c) / (1.0 + c_str * cold_s)
        sbf = max(0.5, min(sbf, 90.0))
        reg_sw = min(c_sw * warm_b * math.exp(warm_sk / 10.7), 500.0)
        e_rsw = 0.68 * reg_sw
        r_ea = 1.0 / (lr * f_a_cl * chc)
        r_ecl = r_clo / (lr * i_cl)
        e_max = (_p_sat_torr(t_skin) - pa) / (r_ea + r_ecl)
        if abs(e_max) < 1e-6:
            e_max = 1e-3 if e_max >= 0 else -1e-3
        p_rsw = e_rsw / e_max
        p_wet = 0.06 + 0.94 * p_rsw
        e_diff = p_wet * e_max - e_rsw
        if p_wet > w_max_val:
            p_wet = w_max_val
            p_rsw = w_max_val / 0.94
            e_rsw = p_rsw * e_max
            e_diff = 0.06 * (1.0 - p_rsw) * e_max
        if e_max < 0.0:
            e_diff = 0.0
            e_rsw = 0.0
            p_wet = w_max_val
        e_skin_v = e_rsw + e_diff
        met_shiv = 19.4 * cold_s * cold_c
        m = rmm + met_shiv
        alfa_v = 0.0417737 + 0.7451833 / (sbf + 0.585417)

    q_skin = dry + e_skin_v
    rn = m - w_ext
    e_comfort = max(0.42 * (rn - 58.2), 0.0)
    e_max_eff = e_max * w_max_val
    wet = p_wet
    p_s_sk = _p_sat_torr(t_skin)

    chrs = h_r
    chcs = max(3.0, 5.66 * ((met - 0.85) ** 0.39) if met >= 0.85 else 0.0)
    ctcs = chcs + chrs
    r_clo_s = 1.52 / ((met - wme_f) + 0.6944) - 0.1835
    r_cl_s = 0.155 * r_clo_s
    f_a_cl_s = 1.0 + k_clo * r_clo_s
    f_cl_s = 1.0 / (1.0 + 0.155 * f_a_cl_s * ctcs * r_clo_s)
    i_m_s = 0.45
    i_cl_s = i_m_s * chcs / ctcs * (1.0 - f_cl_s) / (chcs / ctcs - f_cl_s * i_m_s)
    r_a_s = 1.0 / (f_a_cl_s * ctcs)
    r_ea_s = 1.0 / (lr * f_a_cl_s * chcs)
    r_ecl_s = r_cl_s / (lr * i_cl_s)
    h_d_s = 1.0 / (r_a_s + r_cl_s)
    h_e_s = 1.0 / (r_ea_s + r_ecl_s)

    delta = 1e-4
    x = t_skin - q_skin / h_d_s
    for _ in range(200):
        err1 = q_skin - h_d_s * (t_skin - x) - wet * h_e_s * (p_s_sk - 0.5 * _p_sat_torr(x))
        err2 = q_skin - h_d_s * (t_skin - (x + delta)) - wet * h_e_s * (p_s_sk - 0.5 * _p_sat_torr(x + delta))
        diff = err2 - err1
        if abs(diff) < 1e-12:
            break
        x_new = x - delta * err1 / diff
        if abs(x_new - x) <= 0.01:
            x = x_new
            break
        x = x_new

    set_temp = x
    tbm_l = (0.194 / 58.15) * rn + 36.301
    tbm_h = (0.347 / 58.15) * rn + 36.669
    if t_body < tbm_l:
        t_sens = 0.4685 * (t_body - tbm_l)
    elif t_body < tbm_h:
        t_sens = w_max_val * 4.7 * (t_body - tbm_l) / (tbm_h - tbm_l)
    else:
        t_sens = w_max_val * 4.7 + 0.4685 * (t_body - tbm_h)

    disc_denom = e_max_eff - e_comfort - e_diff
    disc = 4.7 * (e_rsw - e_comfort) / disc_denom if abs(disc_denom) > 1e-12 else t_sens
    if disc < 0.0:
        disc = t_sens

    out: dict[str, float] = {
        "set": set_temp,
        "t_core": t_core,
        "t_skin": t_skin,
        "wet": wet,
        "t_sens": t_sens,
        "disc": disc,
        "e_skin": e_skin_v,
        "met_shivering": met_shiv,
        "alfa": alfa_v,
        "skin_blood_flow": sbf,
    }
    if round_output:
        for k, val in out.items():
            out[k] = round(float(val), 2)
    return out


def _safe_mean(values: Sequence[float | None]) -> float | None:
    valid = [float(v) for v in values if v is not None and not _is_missing(v)]
    if not valid:
        return None
    return round(sum(valid) / len(valid), 4)


def evaluate_spatial_gagge(
    probe_result: Any,
    *,
    mrt_c: float | Sequence[float | None] | None = None,
    rh: float | Sequence[float | None] = 50.0,
    met: float = 1.2,
    clo: float = 0.5,
    position: str = POSTURE_SITTING,
    quilt_thickness_cm: float | None = None,
    velocity_field: str = "U",
    temperature_field: str = "T",
    identifier: str | None = None,
) -> dict[str, Any]:
    """Evaluate Gagge two-node comfort across a ``ProbeResult`` with 1:1 NaN/None preservation.

    Automatically dispatches to :func:`gagge_two_node_sleep` when
    ``position == 'sleeping'`` or ``quilt_thickness_cm is not None``; otherwise
    runs :func:`gagge_two_node`.
    """
    if isinstance(probe_result, Mapping):
        pts_raw = probe_result.get("points", [])
        fields = probe_result.get("fields", {})
        ident = identifier or str(probe_result.get("identifier", "gagge_comfort"))
    else:
        pts_raw = getattr(probe_result, "points", [])
        fields = getattr(probe_result, "fields", {})
        ident = identifier or str(getattr(probe_result, "identifier", "gagge_comfort"))

    n_pts = len(pts_raw)
    points_out: list[list[float]] = []
    for p in pts_raw:
        if hasattr(p, "x"):
            points_out.append([float(p.x), float(p.y), float(p.z)])
        elif isinstance(p, Mapping):
            points_out.append([float(p["x"]), float(p["y"]), float(p["z"])])
        else:
            points_out.append([float(p[0]), float(p[1]), float(p[2])])

    u_raw = fields.get(velocity_field)
    t_raw = fields.get(temperature_field)
    if t_raw is None:
        raise KeyError(
            f"Temperature field {temperature_field!r} not found in probe fields: {list(fields.keys())}"
        )

    mrt_list = _expand_per_point(mrt_c, n_pts, "mrt_c")
    rh_list = _expand_per_point(rh, n_pts, "rh")

    sleep_mode = (str(position).strip().lower() == POSTURE_SLEEPING) or (
        quilt_thickness_cm is not None
    )
    eff_quilt = 1.76 if quilt_thickness_cm is None else float(quilt_thickness_cm)

    set_list: list[float | None] = []
    t_core_list: list[float | None] = []
    t_skin_list: list[float | None] = []
    pmv_list: list[float | None] = []
    t_sens_list: list[float | None] = []
    disc_list: list[float | None] = []

    n_valid = 0
    for i in range(n_pts):
        ta = _extract_temp_c(t_raw[i])
        if u_raw is not None:
            u_val = u_raw[i]
            if _is_missing(u_val):
                spd = None
            elif isinstance(u_val, (list, tuple)) and len(u_val) == 3:
                spd = math.sqrt(
                    float(u_val[0]) ** 2 + float(u_val[1]) ** 2 + float(u_val[2]) ** 2
                )
            else:
                spd = abs(float(u_val))
        else:
            spd = 0.1

        tr_val = ta if mrt_list is None else mrt_list[i]
        rh_val = 50.0 if rh_list is None else rh_list[i]

        if ta is None or spd is None or tr_val is None or rh_val is None:
            set_list.append(None)
            t_core_list.append(None)
            t_skin_list.append(None)
            pmv_list.append(None)
            t_sens_list.append(None)
            disc_list.append(None)
            continue

        if sleep_mode:
            res = gagge_two_node_sleep(
                tdb=ta,
                tr=tr_val,
                v=spd,
                rh=rh_val,
                thickness_quilt=eff_quilt,
                clo=clo,
            )
            pmv_val: float | None = None
        else:
            res = gagge_two_node(
                tdb=ta,
                tr=tr_val,
                v=spd,
                rh=rh_val,
                met=met,
                clo=clo,
                position=position,
            )
            pmv_val = float(res["pmv_gagge"])

        set_list.append(float(res["set"]))
        t_core_list.append(float(res["t_core"]))
        t_skin_list.append(float(res["t_skin"]))
        pmv_list.append(pmv_val)
        t_sens_list.append(float(res["t_sens"]))
        disc_list.append(float(res["disc"]))
        n_valid += 1

    return {
        "type": "GaggeComfortResult",
        "identifier": ident,
        "mode": "sleep" if sleep_mode else "awake",
        "position": str(position),
        "points": points_out,
        "set_c": set_list,
        "t_core_c": t_core_list,
        "t_skin_c": t_skin_list,
        "pmv_gagge": pmv_list,
        "t_sens": t_sens_list,
        "disc": disc_list,
        "n_valid": n_valid,
        "n_missing": n_pts - n_valid,
        "summary": {
            "mean_set_c": _safe_mean(set_list),
            "mean_t_core_c": _safe_mean(t_core_list),
            "mean_t_skin_c": _safe_mean(t_skin_list),
            "mean_pmv_gagge": _safe_mean(pmv_list),
            "mean_t_sens": _safe_mean(t_sens_list),
            "mean_disc": _safe_mean(disc_list),
        },
    }


def to_ladybug_data_collection(
    values: Sequence[float | None],
    data_type: Any,
    unit: str,
    *,
    metadata: Mapping[str, Any] | None = None,
) -> Any:
    """Wrap spatial comfort / IAQ values in a Ladybug ``BaseCollection``.

    Args:
        values: Sequence of numeric values (``None`` entries are converted to
            ``float('nan')`` so Ladybug preserves exact index alignment).
        data_type: Either a ``ladybug.datatype`` instance or a string label
            (wrapped via ``ladybug.datatype.generic.GenericType``).
        unit: Unit string (e.g. ``'C'``, ``'ppm'``, ``'PMV'``).
        metadata: Optional metadata dict stored on the Ladybug ``Header``.
    """
    from ladybug.analysisperiod import AnalysisPeriod
    from ladybug.datacollection import BaseCollection
    from ladybug.datatype.base import DataTypeBase
    from ladybug.datatype.generic import GenericType
    from ladybug.header import Header

    if isinstance(data_type, DataTypeBase):
        dt_obj = data_type
    else:
        dt_obj = GenericType(str(data_type), str(unit))

    header = Header(
        data_type=dt_obj,
        unit=str(unit),
        analysis_period=AnalysisPeriod(),
        metadata=dict(metadata) if metadata else None,
    )
    cleaned = [float("nan") if _is_missing(v) else float(v) for v in values]
    return BaseCollection(header, cleaned, list(range(len(cleaned))))


__all__ = [
    "POSTURE_SITTING",
    "POSTURE_STANDING",
    "POSTURE_SLEEPING",
    "gagge_two_node",
    "gagge_two_node_sleep",
    "evaluate_spatial_gagge",
    "to_ladybug_data_collection",
]
