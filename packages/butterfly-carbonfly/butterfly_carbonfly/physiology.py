"""Pure-Python occupant physiology, natural ventilation, wind pressure, and CO2 unit utilities.

References:
- Du Bois, D., & Du Bois, E. F. (1916): Body Surface Area (BSA).
- Persily, A., & De Jonge, L. (2017): Carbon dioxide generation rates for building
  occupants, *Indoor Air* 27(5), 868–879. DOI: ``10.1111/ina.12383``.
- Maas, A. (1995): Experimental quantification of air exchange during window
  ventilation, PhD Thesis, University of Kassel.
- DIN EN 1991-1-4:2010-12: Eurocode 1 — Wind actions on structures.
- Carbonfly (Qirui Huang et al., E3D RWTH Aachen University, SoftwareX 2026).
"""
from __future__ import annotations

import math
from typing import Any


MOLAR_MASS_CO2 = 44.01  # g/mol
MOLAR_MASS_AIR = 28.9647  # g/mol (dry air)

PERSILY_MET_LEVELS: tuple[float, ...] = (1.0, 1.2, 1.4, 1.6, 2.0, 3.0, 4.0)

# Persily & De Jonge (2017) lookup table:
# (min_age_inclusive, max_age_exclusive, mean_mass_kg, bmr_mj_day, [co2_L_s per met_level])
_PERSILY_TABLE: dict[str, list[tuple[float | None, float | None, float, float, list[float]]]] = {
    "male": [
        (None, 1, 8.0, 1.86, [0.0009, 0.0011, 0.0013, 0.0014, 0.0018, 0.0027, 0.0036]),
        (1, 3, 12.8, 3.05, [0.0015, 0.0018, 0.0021, 0.0024, 0.0030, 0.0044, 0.0059]),
        (3, 6, 18.8, 3.90, [0.0019, 0.0023, 0.0026, 0.0030, 0.0038, 0.0057, 0.0075]),
        (6, 11, 31.9, 5.14, [0.0025, 0.0030, 0.0035, 0.0040, 0.0050, 0.0075, 0.0100]),
        (11, 16, 57.6, 7.02, [0.0034, 0.0041, 0.0048, 0.0054, 0.0068, 0.0102, 0.0136]),
        (16, 21, 77.3, 7.77, [0.0037, 0.0045, 0.0053, 0.0060, 0.0075, 0.0113, 0.0150]),
        (21, 30, 84.9, 8.24, [0.0039, 0.0048, 0.0056, 0.0064, 0.0080, 0.0120, 0.0160]),
        (30, 40, 87.0, 7.83, [0.0037, 0.0046, 0.0053, 0.0061, 0.0076, 0.0114, 0.0152]),
        (40, 50, 90.5, 8.00, [0.0038, 0.0046, 0.0054, 0.0062, 0.0077, 0.0116, 0.0155]),
        (50, 60, 89.5, 7.95, [0.0038, 0.0046, 0.0054, 0.0062, 0.0077, 0.0116, 0.0154]),
        (60, 70, 89.5, 6.84, [0.0033, 0.0040, 0.0046, 0.0053, 0.0066, 0.0099, 0.0133]),
        (70, 80, 83.9, 6.57, [0.0031, 0.0038, 0.0045, 0.0051, 0.0064, 0.0095, 0.0127]),
        (80, None, 76.1, 6.19, [0.0030, 0.0036, 0.0042, 0.0048, 0.0060, 0.0090, 0.0120]),
    ],
    "female": [
        (None, 1, 7.7, 1.75, [0.0008, 0.0010, 0.0012, 0.0014, 0.0017, 0.0025, 0.0034]),
        (1, 3, 12.3, 2.88, [0.0014, 0.0017, 0.0020, 0.0022, 0.0028, 0.0042, 0.0056]),
        (3, 6, 18.3, 3.59, [0.0017, 0.0021, 0.0024, 0.0028, 0.0035, 0.0052, 0.0070]),
        (6, 11, 31.7, 4.73, [0.0023, 0.0027, 0.0032, 0.0037, 0.0046, 0.0069, 0.0092]),
        (11, 16, 55.9, 6.03, [0.0029, 0.0035, 0.0041, 0.0047, 0.0058, 0.0088, 0.0117]),
        (16, 21, 65.9, 6.12, [0.0029, 0.0036, 0.0042, 0.0047, 0.0059, 0.0089, 0.0119]),
        (21, 30, 71.9, 6.49, [0.0031, 0.0038, 0.0044, 0.0050, 0.0063, 0.0094, 0.0126]),
        (30, 40, 74.8, 6.08, [0.0029, 0.0035, 0.0041, 0.0047, 0.0059, 0.0088, 0.0118]),
        (40, 50, 77.1, 6.16, [0.0029, 0.0036, 0.0042, 0.0048, 0.0060, 0.0090, 0.0119]),
        (50, 60, 77.5, 6.17, [0.0030, 0.0036, 0.0042, 0.0048, 0.0060, 0.0090, 0.0120]),
        (60, 70, 76.8, 5.67, [0.0027, 0.0033, 0.0038, 0.0044, 0.0055, 0.0082, 0.0110]),
        (70, 80, 70.8, 5.45, [0.0026, 0.0032, 0.0037, 0.0042, 0.0053, 0.0079, 0.0106]),
        (80, None, 64.1, 5.19, [0.0025, 0.0030, 0.0035, 0.0040, 0.0050, 0.0075, 0.0101]),
    ],
}

# DIN EN 1991-1-4:2010-12 Table 4.1 terrain categories
_EN1991_TERRAIN: dict[int, dict[str, float]] = {
    0: {"z0": 0.003, "zmin": 1.0},
    1: {"z0": 0.010, "zmin": 1.0},
    2: {"z0": 0.050, "zmin": 2.0},
    3: {"z0": 0.300, "zmin": 5.0},
    4: {"z0": 1.000, "zmin": 10.0},
}

_TERRAIN_ALIASES: dict[str, int] = {
    "0": 0,
    "1": 1,
    "I": 1,
    "2": 2,
    "II": 2,
    "3": 3,
    "III": 3,
    "4": 4,
    "IV": 4,
}

# DIN EN 1991-1-4 Table 7.1 external pressure coefficients
_EN1991_CPE10: dict[tuple[str, str], float] = {
    ("A", "0.25"): -1.2, ("A", "1"): -1.2, ("A", "5"): -1.2,
    ("B", "0.25"): -0.8, ("B", "1"): -0.8, ("B", "5"): -0.8,
    ("C", "0.25"): -0.5, ("C", "1"): -0.5, ("C", "5"): -0.5,
    ("D", "0.25"): +0.7, ("D", "1"): +0.8, ("D", "5"): +0.8,
    ("E", "0.25"): -0.3, ("E", "1"): -0.5, ("E", "5"): -0.7,
}

_EN1991_CPE1: dict[tuple[str, str], float] = {
    ("A", "0.25"): -1.4, ("A", "1"): -1.4, ("A", "5"): -1.4,
    ("B", "0.25"): -1.1, ("B", "1"): -1.1, ("B", "5"): -1.1,
    ("C", "0.25"): -0.5, ("C", "1"): -0.5, ("C", "5"): -0.5,
    ("D", "0.25"): +1.0, ("D", "1"): +1.0, ("D", "5"): +1.0,
    ("E", "0.25"): -0.3, ("E", "1"): -0.5, ("E", "5"): -0.7,
}


def bsa_du_bois(height_cm: float, weight_kg: float) -> float:
    """Compute human Body Surface Area [m²] using the Du Bois formula.

    ``BSA = 0.007184 * height_cm^0.725 * weight_kg^0.425``
    """
    h = float(height_cm)
    w = float(weight_kg)
    if not (math.isfinite(h) and math.isfinite(w)):
        raise ValueError("height_cm and weight_kg must be finite numbers.")
    if h < 0.0 or w < 0.0:
        raise ValueError("height_cm and weight_kg must be >= 0.")
    if h == 0.0 or w == 0.0:
        return 0.0
    return 0.007184 * (h ** 0.725) * (w ** 0.425)


def co2_generation_rate(
    age: float,
    met: float,
    gender: str | None = None,
    breathing_flow_rate_l_min: float = 7.2,
) -> dict[str, float]:
    """Compute occupant CO₂ generation rate and exhaled concentration (Persily & De Jonge 2017).

    Args:
        age: Occupant age in years (0 to 100).
        met: Metabolic activity level in met; must be one of
            ``(1.0, 1.2, 1.4, 1.6, 2.0, 3.0, 4.0)``.
        gender: ``'male'``, ``'female'``, or ``None`` / ``'average'`` (mean of male & female).
        breathing_flow_rate_l_min: Average minute ventilation [L/min] (default: 7.2).

    Returns:
        Dictionary with keys ``mass_kg``, ``bmr_mj_day``, ``co2_l_s``,
        ``exhale_co2_vol_fraction``, and ``exhale_co2_ppm``.
    """
    age_f = float(age)
    met_f = float(met)
    flow_l_min = float(breathing_flow_rate_l_min)
    if not (math.isfinite(age_f) and 0.0 <= age_f <= 100.0):
        raise ValueError(f"age must be between 0 and 100, got {age}.")
    if met_f not in PERSILY_MET_LEVELS:
        raise ValueError(f"met must be one of {list(PERSILY_MET_LEVELS)}, got {met}.")
    if not (math.isfinite(flow_l_min) and flow_l_min > 0.0):
        raise ValueError(f"breathing_flow_rate_l_min must be > 0, got {breathing_flow_rate_l_min}.")

    idx = PERSILY_MET_LEVELS.index(met_f)

    def _lookup(g: str) -> tuple[float, float, float]:
        for lo, hi, mass, bmr, co2_list in _PERSILY_TABLE[g]:
            if (lo is None or age_f >= lo) and (hi is None or age_f < hi):
                return mass, bmr, co2_list[idx]
        raise ValueError(f"No Persily & De Jonge age range found for age={age_f} ({g}).")

    g_norm = None if gender is None else str(gender).strip().lower()
    if g_norm in (None, "", "average"):
        m_mass, m_bmr, m_co2 = _lookup("male")
        f_mass, f_bmr, f_co2 = _lookup("female")
        mass_kg = 0.5 * (m_mass + f_mass)
        bmr_mj_day = 0.5 * (m_bmr + f_bmr)
        co2_l_s = 0.5 * (m_co2 + f_co2)
    elif g_norm in ("male", "female"):
        mass_kg, bmr_mj_day, co2_l_s = _lookup(g_norm)
    else:
        raise ValueError("gender must be 'male', 'female', 'average', or None.")

    flow_l_s = flow_l_min / 60.0
    exhale_vol_frac = co2_l_s / flow_l_s
    exhale_ppm = exhale_vol_frac * 1.0e6

    return {
        "mass_kg": mass_kg,
        "bmr_mj_day": bmr_mj_day,
        "co2_l_s": co2_l_s,
        "exhale_co2_vol_fraction": exhale_vol_frac,
        "exhale_co2_ppm": exhale_ppm,
    }


def air_exchange_rate_maas1995(
    window_area_eff_m2: float,
    wind_speed_m_s: float,
    window_height_m: float,
    delta_temp_k: float,
) -> float:
    """Compute single-sided window air exchange rate [m³/h] per Maas (1995).

    ``Qdot = 3600 * 0.5 * A_eff * sqrt(0.0056 * u^2 + 0.0037 * H * delta_T + 0.012)``
    """
    a_eff = float(window_area_eff_m2)
    u = float(wind_speed_m_s)
    h = float(window_height_m)
    dt = float(delta_temp_k)
    if a_eff < 0.0:
        raise ValueError(f"window_area_eff_m2 must be >= 0, got {a_eff}.")
    if h < 0.0:
        raise ValueError(f"window_height_m must be >= 0, got {h}.")
    c1 = 0.0056
    c2 = 0.0037
    c3 = 0.012
    inner = c1 * (u ** 2) + c2 * h * dt + c3
    if inner < 0.0:
        inner = 0.0
    return 3600.0 * 0.5 * a_eff * math.sqrt(inner)


def _cpe_for_area(area_m2: float, cpe1: float, cpe10: float) -> float:
    area = max(1e-9, float(area_m2))
    if area <= 1.0:
        return cpe1
    if area >= 10.0:
        return cpe10
    return cpe1 + math.log10(area) * (cpe10 - cpe1)


def _hd_bucket(h_to_d: float) -> str:
    if h_to_d <= 0.25:
        return "0.25"
    return "1" if h_to_d < 3.0 else "5"


def _normalize_terrain(terrain_category: int | str) -> int:
    if isinstance(terrain_category, int) and not isinstance(terrain_category, bool):
        if terrain_category in _EN1991_TERRAIN:
            return terrain_category
    key = str(terrain_category).strip().upper()
    if key in _TERRAIN_ALIASES:
        return _TERRAIN_ALIASES[key]
    raise ValueError(
        f"Invalid terrain_category {terrain_category!r}. Expected 0, 1 (I), 2 (II), 3 (III), or 4 (IV)."
    )


def wind_pressure_en1991(
    terrain_category: int | str,
    height_m: float,
    wind_speed_vb0_m_s: float,
    zone: str,
    h_to_d: float,
    window_area_m2: float = 10.0,
    c_dir: float = 1.0,
    c_season: float = 1.0,
    c0: float = 1.0,
    rho: float = 1.25,
    k_i: float = 1.0,
) -> dict[str, float]:
    """Compute external facade wind pressure [Pa] per DIN EN 1991-1-4:2010-12.

    Returns:
        Dictionary with keys ``vb``, ``kr``, ``cr``, ``vm``, ``iv``, ``qp``,
        ``cpe``, and ``we_pa``.
    """
    terrain = _normalize_terrain(terrain_category)
    z = float(height_m)
    vb0 = float(wind_speed_vb0_m_s)
    hd = float(h_to_d)
    if z <= 0.0 or z > 200.0:
        raise ValueError(f"height_m must be in (0, 200], got {z}.")
    if vb0 < 0.0:
        raise ValueError(f"wind_speed_vb0_m_s must be >= 0, got {vb0}.")
    if hd <= 0.0 or hd > 5.0:
        raise ValueError(f"h_to_d must be in (0, 5.0], got {hd}.")

    z_norm = str(zone).strip().upper()
    if z_norm not in ("A", "B", "C", "D", "E"):
        raise ValueError(f"zone must be one of A/B/C/D/E, got {zone!r}.")

    bucket = _hd_bucket(hd)
    cpe10 = _EN1991_CPE10[(z_norm, bucket)]
    cpe1 = _EN1991_CPE1[(z_norm, bucket)]
    cpe = _cpe_for_area(window_area_m2, cpe1, cpe10)

    z0 = _EN1991_TERRAIN[terrain]["z0"]
    zmin = _EN1991_TERRAIN[terrain]["zmin"]
    z_eff = max(z, zmin)

    vb = float(c_dir) * float(c_season) * vb0
    kr = 0.19 * (z0 / 0.05) ** 0.07
    cr = kr * math.log(z_eff / z0)
    vm = cr * float(c0) * vb
    iv = float(k_i) / (float(c0) * math.log(z_eff / z0))
    qp = 0.5 * float(rho) * (vm ** 2) * (1.0 + 7.0 * iv)
    we_pa = qp * cpe

    return {
        "vb": vb,
        "kr": kr,
        "cr": cr,
        "vm": vm,
        "iv": iv,
        "qp": qp,
        "cpe": cpe,
        "we_pa": we_pa,
    }


def co2_ppm_to_volume_fraction(ppm: float) -> float:
    """Convert CO₂ concentration from ppmv to molar/volume fraction ``x_CO2`` in [0, 1]."""
    val = float(ppm)
    if val < 0.0:
        raise ValueError(f"CO2 ppm must be >= 0, got {val}.")
    return val * 1.0e-6


def co2_volume_fraction_to_ppm(x_co2: float) -> float:
    """Convert CO₂ molar/volume fraction ``x_CO2`` to ppmv."""
    val = float(x_co2)
    if val < 0.0:
        raise ValueError(f"CO2 volume fraction must be >= 0, got {val}.")
    return val * 1.0e6


def co2_ppm_to_mass_fraction(
    ppm: float,
    *,
    m_co2: float = MOLAR_MASS_CO2,
    m_air: float = MOLAR_MASS_AIR,
) -> float:
    """Convert CO₂ concentration [ppmv] to mass fraction ``Y_CO2`` [kg_CO2 / kg_mix].

    Uses ``M_CO2 = 44.01`` g/mol and ``M_AIR = 28.9647`` g/mol.
    """
    x = co2_ppm_to_volume_fraction(ppm)
    if x > 1.0:
        raise ValueError(f"CO2 ppm cannot exceed 1e6, got {ppm}.")
    denom = x * m_co2 + (1.0 - x) * m_air
    if denom <= 0.0:
        return 0.0
    return (x * m_co2) / denom


def co2_mass_fraction_to_ppm(
    y_co2: float,
    *,
    m_co2: float = MOLAR_MASS_CO2,
    m_air: float = MOLAR_MASS_AIR,
) -> float:
    """Convert CO₂ mass fraction ``Y_CO2`` [kg_CO2 / kg_mix] to concentration [ppmv].

    Uses ``M_CO2 = 44.01`` g/mol and ``M_AIR = 28.9647`` g/mol.
    """
    y = float(y_co2)
    if y < 0.0 or y > 1.0:
        raise ValueError(f"CO2 mass fraction must be in [0, 1], got {y}.")
    n_co2 = y / m_co2
    n_air = (1.0 - y) / m_air
    total = n_co2 + n_air
    if total <= 0.0:
        return 0.0
    return (n_co2 / total) * 1.0e6


__all__ = [
    "MOLAR_MASS_CO2",
    "MOLAR_MASS_AIR",
    "PERSILY_MET_LEVELS",
    "bsa_du_bois",
    "co2_generation_rate",
    "air_exchange_rate_maas1995",
    "wind_pressure_en1991",
    "co2_ppm_to_volume_fraction",
    "co2_volume_fraction_to_ppm",
    "co2_ppm_to_mass_fraction",
    "co2_mass_fraction_to_ppm",
]
