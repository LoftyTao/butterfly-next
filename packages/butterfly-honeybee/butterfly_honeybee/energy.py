# coding: utf-8
"""HB-Energy EnergyPlus ``.sql`` coupling onto Butterfly boundary conditions."""
from __future__ import annotations

import math
import os
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Mapping, Sequence

from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Vector3D

from butterfly.boundarycondition import (
    CoupledThermalBC,
    OpeningBC,
    PressureOutletBC,
    VelocityInletBC,
    WallBC,
)
from butterfly.typing import clean_identifier
from butterfly.units import conversion_factor_to_meters

EP_SURF_OUTSIDE_TEMP = "Surface Outside Face Temperature"
EP_SURF_INSIDE_TEMP = "Surface Inside Face Temperature"
EP_SURF_INSIDE_HC = "Surface Inside Face Convection Heat Transfer Coefficient"
EP_SURF_OUTSIDE_HC = "Surface Outside Face Convection Heat Transfer Coefficient"
EP_ZONE_MEAN_AIR_TEMP = "Zone Mean Air Temperature"
EP_ZONE_RH = "Zone Air Relative Humidity"
EP_ZONE_VENT_MASS_FLOW = "Zone Ventilation Mass Flow Rate"
EP_ZONE_INFIL_VOL_FLOW = "Zone Infiltration Volume Flow Rate"
EP_ZONE_MECH_VENT_MASS_FLOW = "Zone Mechanical Ventilation Mass Flow Rate"
EP_ZONE_INFIL_MASS_FLOW = "Zone Infiltration Mass Flow Rate"
EP_ZONE_VENT_VOL_FLOW = "Zone Ventilation Volume Flow Rate"


@dataclass
class EnergyCouplingReport:
    """Structured report summarizing EnergyPlus ``.sql`` coupling results."""

    sql_path: str
    side: str
    selection_mode: str
    hoy: int | None = None
    timestamp: str | None = None
    window: tuple[int, int] | None = None
    aggregation: str | None = None
    matched_surfaces: dict[str, float] = field(default_factory=dict)
    unmatched_surfaces: list[str] = field(default_factory=list)
    matched_convection_surfaces: dict[str, float] = field(default_factory=dict)
    matched_zones: dict[str, float] = field(default_factory=dict)
    unmatched_zones: list[str] = field(default_factory=list)
    temperature_min_k: float | None = None
    temperature_max_k: float | None = None
    applied_airflows: dict[str, dict[str, Any]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    @property
    def temperature_range_k(self) -> tuple[float, float] | None:
        if self.temperature_min_k is None or self.temperature_max_k is None:
            return None
        return (self.temperature_min_k, self.temperature_max_k)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "EnergyCouplingReport",
            "sql_path": self.sql_path,
            "side": self.side,
            "selection_mode": self.selection_mode,
            "hoy": self.hoy,
            "timestamp": self.timestamp,
            "window": list(self.window) if self.window is not None else None,
            "aggregation": self.aggregation,
            "matched_surfaces": dict(self.matched_surfaces),
            "unmatched_surfaces": list(self.unmatched_surfaces),
            "matched_convection_surfaces": dict(self.matched_convection_surfaces),
            "matched_zones": dict(self.matched_zones),
            "unmatched_zones": list(self.unmatched_zones),
            "temperature_min_k": self.temperature_min_k,
            "temperature_max_k": self.temperature_max_k,
            "applied_airflows": {k: dict(v) for k, v in self.applied_airflows.items()},
            "warnings": list(self.warnings),
        }

    def ToString(self) -> str:
        return self.__repr__()


def _parse_timestamp_mdh(ts: datetime | str | Any) -> tuple[int, int, int, str]:
    """Parse a datetime / Ladybug DateTime / ISO string into ``(month, day, hour, iso_str)``."""
    if isinstance(ts, datetime):
        return ts.month, ts.day, ts.hour, ts.isoformat()
    if hasattr(ts, "month") and hasattr(ts, "day") and hasattr(ts, "hour"):
        return (
            int(ts.month),
            int(ts.day),
            int(ts.hour),
            f"{int(ts.month):02d}-{int(ts.day):02d} {int(ts.hour):02d}:00",
        )
    if isinstance(ts, str):
        text = ts.strip()
        try:
            dt = datetime.fromisoformat(text)
            return dt.month, dt.day, dt.hour, dt.isoformat()
        except ValueError:
            pass
        m = re.match(
            r"^(?:\d{4}[-/])?(\d{1,2})[-/](\d{1,2})[T\s]+(\d{1,2})(?::(\d{2}))?",
            text,
        )
        if m:
            month, day, hour = int(m.group(1)), int(m.group(2)), int(m.group(3))
            return month, day, hour, f"{month:02d}-{day:02d} {hour:02d}:00"
    raise ValueError(
        f"Could not parse timestamp {ts!r}. Provide datetime, Ladybug DateTime, "
        f"or ISO string like '2024-07-15T14:00:00' or '07-15 14:00'."
    )


def _month_day_hour_to_hoy(month: int, day: int, hour: int) -> int:
    """Compute standard non-leap-year 0-based HOY (0..8759) from month, day, hour."""
    days_before_month = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
    if month < 1 or month > 12:
        return 0
    doy = days_before_month[month - 1] + (day - 1)
    # EnergyPlus Time table uses Hour 1..24; normalize 24 -> hour 23 (end of day) or 0..23
    h_zero = max(0, min(23, hour - 1 if hour >= 1 else hour))
    return doy * 24 + h_zero


def _aggregate_values(values: Sequence[float], aggregation: str) -> float:
    finite = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not finite:
        raise ValueError("No finite values available for EnergyPlus aggregation.")
    agg = aggregation.lower()
    if agg == "mean":
        return sum(finite) / len(finite)
    if agg in ("max", "peak"):
        return max(finite)
    if agg == "min":
        return min(finite)
    raise ValueError(
        f"Unsupported aggregation {aggregation!r}. Choose from: mean, max, min, peak."
    )


def _select_from_series(
    entries: Sequence[tuple[int, int, int, int, float]],
    *,
    hoy: int | None = None,
    timestamp: datetime | str | Any | None = None,
    window: tuple[int, int] | None = None,
    aggregation: str = "mean",
) -> float:
    """Select or aggregate a scalar value from ``[(hoy, month, day, hour, value), ...]``."""
    if not entries:
        raise ValueError("EnergyPlus time series is empty.")

    if timestamp is not None:
        m, d, h, _ = _parse_timestamp_mdh(timestamp)
        # Match exact (month, day, hour) in 0..23 convention, or EP 1..24 convention (hour+1)
        exact = [val for (_, em, ed, eh, val) in entries if em == m and ed == d and eh == h]
        if exact:
            return _aggregate_values(exact, aggregation)
        ep_1based = [
            val for (_, em, ed, eh, val) in entries if em == m and ed == d and eh == (h + 1)
        ]
        if ep_1based:
            return _aggregate_values(ep_1based, aggregation)
        # Fallback: match computed HOY
        target_hoy = _month_day_hour_to_hoy(m, d, h + 1)
        by_hoy = [val for (ehoy, _, _, _, val) in entries if ehoy == target_hoy]
        if by_hoy:
            return _aggregate_values(by_hoy, aggregation)
        raise KeyError(
            f"Timestamp ({m:02d}-{d:02d} {h:02d}:00) not found in EnergyPlus time series."
        )

    if hoy is not None:
        target = int(hoy)
        by_hoy = [val for (ehoy, _, _, _, val) in entries if ehoy == target]
        if by_hoy:
            return _aggregate_values(by_hoy, aggregation)
        if 0 <= target < len(entries):
            return float(entries[target][4])
        raise IndexError(
            f"Requested HOY {target} not found in EnergyPlus series (len={len(entries)})."
        )

    if window is not None:
        start_h, end_h = int(window[0]), int(window[1])
        if start_h > end_h:
            start_h, end_h = end_h, start_h
        in_win = [val for (ehoy, _, _, _, val) in entries if start_h <= ehoy <= end_h]
        if not in_win and 0 <= start_h < len(entries):
            in_win = [e[4] for e in entries[start_h : min(len(entries), end_h + 1)]]
        if not in_win:
            raise ValueError(
                f"No EnergyPlus records found within HOY window [{start_h}, {end_h}]."
            )
        return _aggregate_values(in_win, aggregation)

    return _aggregate_values([e[4] for e in entries], aggregation)


def _read_ep_sql_via_ladybug(
    sql_path: str,
    variable_name: str,
) -> dict[str, list[tuple[int, int, int, int, float]]]:
    """Read an EnergyPlus variable using ``ladybug.sql.SQLiteResult``."""
    from ladybug.sql import SQLiteResult

    sql = SQLiteResult(sql_path)
    collections = sql.data_collections_by_output_name(variable_name)
    out: dict[str, list[tuple[int, int, int, int, float]]] = {}
    for col in collections:
        meta = col.header.metadata or {}
        key = (
            meta.get("Surface")
            or meta.get("Zone")
            or meta.get("System")
            or meta.get("KeyValue")
        )
        if not key:
            # Fallback to any non-'type' metadata value
            for mk, mv in meta.items():
                if mk != "type" and mv:
                    key = str(mv)
                    break
        if not key:
            continue
        series: list[tuple[int, int, int, int, float]] = []
        dts = col.datetimes
        vals = col.values
        for idx, (dt, val) in enumerate(zip(dts, vals)):
            ehoy = int(round(dt.hoy)) if hasattr(dt, "hoy") else idx
            series.append((ehoy, int(dt.month), int(dt.day), int(dt.hour), float(val)))
        out[str(key).strip().upper()] = series
    return out


def _read_ep_sql_direct(
    sql_path: str,
    variable_name: str,
) -> dict[str, list[tuple[int, int, int, int, float]]]:
    """Direct ``sqlite3`` reader/fallback for EnergyPlus SQLite databases."""
    conn = sqlite3.connect(sql_path)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT ReportDataDictionaryIndex, KeyValue, ReportingFrequency "
            "FROM ReportDataDictionary WHERE Name = ?",
            (variable_name,),
        )
        dict_rows = cur.fetchall()
        if not dict_rows:
            return {}

        # Keep first reporting frequency consistently (matches ladybug.sql behavior)
        target_freq = dict_rows[0][2]
        dict_rows = [r for r in dict_rows if r[2] == target_freq]

        out: dict[str, list[tuple[int, int, int, int, float]]] = {}
        for rdd_idx, key_val, _freq in dict_rows:
            cur.execute(
                "SELECT t.Month, t.Day, t.Hour, rd.Value "
                "FROM ReportData rd "
                "JOIN Time t ON rd.TimeIndex = t.TimeIndex "
                "WHERE rd.ReportDataDictionaryIndex = ? "
                "ORDER BY rd.TimeIndex",
                (rdd_idx,),
            )
            rows = cur.fetchall()
            series: list[tuple[int, int, int, int, float]] = []
            for m, d, h, val in rows:
                m_i, d_i, h_i = int(m), int(d), int(h)
                ehoy = _month_day_hour_to_hoy(m_i, d_i, h_i)
                # Normalize hour to 0..23 for consistent timestamp matching
                h_norm = h_i - 1 if h_i >= 1 else 0
                series.append((ehoy, m_i, d_i, h_norm, float(val)))
            if key_val is not None and series:
                out[str(key_val).strip().upper()] = series
        return out
    finally:
        conn.close()


def read_energy_sql_variables(
    sql_path: str | os.PathLike[str],
    variable_names: Sequence[str],
    *,
    hoy: int | None = None,
    timestamp: datetime | str | Any | None = None,
    window: tuple[int, int] | None = None,
    aggregation: str = "mean",
    use_sqlite_fallback: bool = False,
) -> dict[str, dict[str, float]]:
    """Read and reduce EnergyPlus output variables from an ``.sql`` file.

    Uses ``ladybug.sql.SQLiteResult`` by default and falls back automatically to direct
    ``sqlite3`` queries if needed (or when ``use_sqlite_fallback=True``).

    Args:
        sql_path: Path to EnergyPlus SQLite file (e.g., ``eplusout.sql``).
        variable_names: EnergyPlus output variable names to read.
        hoy: Optional hour-of-year (0..8759) or 0-based index for single-step extraction.
        timestamp: Optional datetime/ISO string for single-step extraction.
        window: Optional ``(start_hoy, end_hoy)`` inclusive window for aggregation.
        aggregation: Reduction method (``'mean'``, ``'max'``, ``'min'``, ``'peak'``).
        use_sqlite_fallback: Force direct ``sqlite3`` query path instead of ``SQLiteResult``.

    Returns:
        Dict ``{variable_name: {UPPERCASE_KEY: float_value}}``.
    """
    path_str = os.fspath(sql_path)
    if not os.path.isfile(path_str):
        raise FileNotFoundError(f"EnergyPlus SQLite file not found: {path_str}")

    results: dict[str, dict[str, float]] = {}
    for var_name in variable_names:
        raw_series: dict[str, list[tuple[int, int, int, int, float]]] = {}
        if not use_sqlite_fallback:
            try:
                raw_series = _read_ep_sql_via_ladybug(path_str, var_name)
            except Exception:
                raw_series = _read_ep_sql_direct(path_str, var_name)
        else:
            raw_series = _read_ep_sql_direct(path_str, var_name)

        reduced: dict[str, float] = {}
        for key_upper, series in raw_series.items():
            reduced[key_upper] = _select_from_series(
                series,
                hoy=hoy,
                timestamp=timestamp,
                window=window,
                aggregation=aggregation,
            )
        results[var_name] = reduced

    return results


def _build_ep_matcher(
    ep_values: Mapping[str, float],
) -> tuple[dict[str, tuple[str, float]], dict[str, tuple[str, float]]]:
    """Build exact-uppercase and cleaned-identifier lookup tables for deterministic matching."""
    exact: dict[str, tuple[str, float]] = {}
    cleaned: dict[str, tuple[str, float]] = {}
    for ep_key, val in ep_values.items():
        k_up = ep_key.strip().upper()
        exact[k_up] = (ep_key, float(val))
        c_up = clean_identifier(ep_key).upper()
        if c_up not in cleaned:
            cleaned[c_up] = (ep_key, float(val))
    return exact, cleaned


def _match_surface_ep(
    surface: Any,
    exact: Mapping[str, tuple[str, float]],
    cleaned: Mapping[str, tuple[str, float]],
) -> tuple[str, float] | None:
    """Deterministically match a Butterfly surface against EnergyPlus uppercase keys."""
    candidates: list[str] = []
    s_hb = getattr(surface.properties, "honeybee", None)
    if s_hb is not None and s_hb.hb_identifier:
        candidates.append(s_hb.hb_identifier.strip().upper())
    ud = surface.user_data or {}
    if ud.get("hb_identifier"):
        candidates.append(str(ud["hb_identifier"]).strip().upper())
    candidates.append(surface.identifier.strip().upper())
    if surface.display_name:
        candidates.append(surface.display_name.strip().upper())

    for cand in candidates:
        if cand in exact:
            return exact[cand]
    for cand in candidates:
        c_up = clean_identifier(cand).upper()
        if c_up in cleaned:
            return cleaned[c_up]
    return None


def _match_zone_ep(
    zone: Any,
    exact: Mapping[str, tuple[str, float]],
    cleaned: Mapping[str, tuple[str, float]],
) -> tuple[str, float] | None:
    """Deterministically match a Butterfly zone against EnergyPlus uppercase zone keys."""
    candidates: list[str] = []
    z_hb = getattr(zone.properties, "honeybee", None)
    if z_hb is not None and z_hb.hb_room_identifier:
        candidates.append(z_hb.hb_room_identifier.strip().upper())
    ud = zone.user_data or {}
    if ud.get("hb_identifier"):
        candidates.append(str(ud["hb_identifier"]).strip().upper())
    candidates.append(zone.identifier.strip().upper())
    if zone.display_name:
        candidates.append(zone.display_name.strip().upper())

    for cand in candidates:
        if cand in exact:
            return exact[cand]
    for cand in candidates:
        c_up = clean_identifier(cand).upper()
        if c_up in cleaned:
            return cleaned[c_up]
    return None


def _surface_inlet_direction(surface: Any) -> Vector3D:
    """Determine unit inlet flow direction vector for a surface."""
    bc = surface.boundary_condition
    if isinstance(bc, VelocityInletBC) and bc.velocity.magnitude > 1e-12:
        return bc.velocity.normalize()
    geo = surface.geometry
    if isinstance(geo, Face3D):
        # Honeybee outward normal points out of room -> negate for inward airflow into room
        n = geo.normal
        if n.magnitude > 1e-12:
            return Vector3D(-n.x, -n.y, -n.z).normalize()
    return Vector3D(1.0, 0.0, 0.0)


def _surface_belongs_to_zone(surface: Any, zone: Any) -> bool:
    """Check whether ``surface`` is associated with ``zone`` via Honeybee room metadata."""
    zone_ids: set[str] = {zone.identifier.strip().upper()}
    z_hb = getattr(zone.properties, "honeybee", None)
    if z_hb is not None and z_hb.hb_room_identifier:
        zone_ids.add(z_hb.hb_room_identifier.strip().upper())
    z_ud = zone.user_data or {}
    if z_ud.get("hb_identifier"):
        zone_ids.add(str(z_ud["hb_identifier"]).strip().upper())

    s_hb = getattr(surface.properties, "honeybee", None)
    if s_hb is not None and s_hb.hb_parent_room:
        if s_hb.hb_parent_room.strip().upper() in zone_ids:
            return True
    s_ud = surface.user_data or {}
    if s_ud.get("hb_parent_room"):
        if str(s_ud["hb_parent_room"]).strip().upper() in zone_ids:
            return True
    return False


def apply_energy_sql(
    bf_model: Any,
    sql_path: str | os.PathLike[str],
    *,
    hoy: int | None = None,
    timestamp: datetime | str | Any | None = None,
    window: tuple[int, int] | None = None,
    aggregation: str = "mean",
    side: str = "auto",
    apply_convection_h: bool = True,
    apply_airflows: bool = True,
    convert_openings_to_inlet: bool = False,
    upgrade_wall_to_coupled_for_h: bool = False,
    air_density_kg_m3: float | None = None,
    use_sqlite_fallback: bool = False,
) -> EnergyCouplingReport:
    """Couple EnergyPlus ``.sql`` outputs onto a Butterfly ``Model``.

    Reads and maps:
    - ``Surface Outside Face Temperature`` / ``Surface Inside Face Temperature`` (C -> K)
      onto ``WallBC.temperature_k`` / ``CoupledThermalBC.ambient_temperature_k``.
    - ``Surface Inside/Outside Face Convection Heat Transfer Coefficient`` onto
      ``CoupledThermalBC.heat_transfer_coefficient`` (and ``surface.properties.honeybee``).
    - ``Zone Mean Air Temperature`` (C -> K) onto indoor ambient/inlet BCs
      (``VelocityInletBC``, ``OpeningBC``, ``PressureOutletBC``) and
      ``solver_settings.fluid_properties.reference_temperature_k``.
    - ``Zone Mechanical Ventilation Mass Flow Rate``, ``Zone Ventilation Mass Flow Rate``,
      and ``Zone Infiltration Volume Flow Rate`` -> computes inlet velocity
      ``v = Q / A_aperture`` for ``VelocityInletBC`` / ``OpeningBC``.

    Args:
        bf_model: Target ``butterfly.model.Model`` (modified in place).
        sql_path: Path to EnergyPlus SQLite result file.
        hoy: Optional hour-of-year (0..8759) or 0-based index for single-step coupling.
        timestamp: Optional datetime/ISO string for single-step coupling.
        window: Optional ``(start_hoy, end_hoy)`` inclusive window for aggregation.
        aggregation: Reduction mode (``'mean'``, ``'max'``, ``'min'``, ``'peak'``).
        side: ``'auto'`` (indoor -> inside, outdoor/umcf -> outside), ``'inside'``, or ``'outside'``.
        apply_convection_h: Map surface convection coefficients when available.
        apply_airflows: Compute and apply ventilation/infiltration inlet velocities.
        convert_openings_to_inlet: If True, convert ``OpeningBC`` apertures receiving
            EnergyPlus airflow into ``VelocityInletBC`` with velocity ``v = Q / A``.
        upgrade_wall_to_coupled_for_h: If True, upgrade ``WallBC`` to ``CoupledThermalBC``
            when convection heat transfer coefficients are present.
        air_density_kg_m3: Optional air density [kg/m3] override for mass -> volume flow
            conversion (defaults to ``bf_model.solver_settings.fluid_properties.density``).
        use_sqlite_fallback: Force direct ``sqlite3`` reader instead of ``SQLiteResult``.

    Returns:
        :class:`EnergyCouplingReport` detailing matched surfaces, temperatures, and airflows.
    """
    if side not in ("auto", "inside", "outside"):
        raise ValueError(f"Invalid side {side!r}. Choose from: auto, inside, outside.")

    resolved_side = (
        ("inside" if bf_model.study_type == "indoor" else "outside")
        if side == "auto"
        else side
    )

    ts_label: str | None = None
    if timestamp is not None:
        _, _, _, ts_label = _parse_timestamp_mdh(timestamp)
        sel_mode = "timestamp"
    elif hoy is not None:
        sel_mode = "hoy"
    elif window is not None:
        sel_mode = f"window_{aggregation.lower()}"
    else:
        sel_mode = aggregation.lower()

    path_str = os.path.abspath(os.fspath(sql_path))
    report = EnergyCouplingReport(
        sql_path=path_str,
        side=resolved_side,
        selection_mode=sel_mode,
        hoy=hoy,
        timestamp=ts_label,
        window=window,
        aggregation=aggregation.lower(),
    )

    temp_var = EP_SURF_INSIDE_TEMP if resolved_side == "inside" else EP_SURF_OUTSIDE_TEMP
    hc_var = EP_SURF_INSIDE_HC if resolved_side == "inside" else EP_SURF_OUTSIDE_HC

    vars_to_read = [
        temp_var,
        EP_ZONE_MEAN_AIR_TEMP,
        EP_ZONE_RH,
    ]
    if apply_convection_h:
        vars_to_read.append(hc_var)
    if apply_airflows:
        vars_to_read.extend(
            [
                EP_ZONE_VENT_MASS_FLOW,
                EP_ZONE_INFIL_VOL_FLOW,
                EP_ZONE_MECH_VENT_MASS_FLOW,
                EP_ZONE_INFIL_MASS_FLOW,
                EP_ZONE_VENT_VOL_FLOW,
            ]
        )

    ep_data = read_energy_sql_variables(
        path_str,
        vars_to_read,
        hoy=hoy,
        timestamp=timestamp,
        window=window,
        aggregation=aggregation,
        use_sqlite_fallback=use_sqlite_fallback,
    )

    # 1. Surface Temperatures (C -> K)
    surf_temp_exact, surf_temp_clean = _build_ep_matcher(ep_data.get(temp_var, {}))
    surf_hc_exact, surf_hc_clean = _build_ep_matcher(ep_data.get(hc_var, {}))

    applied_temps: list[float] = []
    for surf in bf_model.surfaces:
        match_t = _match_surface_ep(surf, surf_temp_exact, surf_temp_clean)
        match_h = (
            _match_surface_ep(surf, surf_hc_exact, surf_hc_clean)
            if apply_convection_h
            else None
        )

        s_hb = getattr(surf.properties, "honeybee", None)

        if match_t is not None:
            ep_key, temp_c = match_t
            temp_k = float(temp_c) + 273.15
            bc = surf.boundary_condition

            if isinstance(bc, WallBC):
                new_bc = bc.duplicate() if getattr(bc, "_locked", False) else bc
                new_bc.temperature_k = temp_k
                if new_bc is not bc:
                    surf.boundary_condition = new_bc
            elif isinstance(bc, CoupledThermalBC):
                new_bc = bc.duplicate() if getattr(bc, "_locked", False) else bc
                new_bc.ambient_temperature_k = temp_k
                if new_bc is not bc:
                    surf.boundary_condition = new_bc
            elif isinstance(bc, OpeningBC):
                new_bc = bc.duplicate() if getattr(bc, "_locked", False) else bc
                new_bc.ambient_temperature_k = temp_k
                if new_bc is not bc:
                    surf.boundary_condition = new_bc

            if s_hb is not None:
                s_hb.energy_surface_key = ep_key
                s_hb.energy_temperature_k = temp_k

            report.matched_surfaces[surf.identifier] = temp_k
            applied_temps.append(temp_k)
        else:
            report.unmatched_surfaces.append(surf.identifier)

        if match_h is not None:
            ep_h_key, h_val = match_h
            h_pos = max(0.0, float(h_val))
            bc = surf.boundary_condition
            if isinstance(bc, CoupledThermalBC):
                new_bc = bc.duplicate() if getattr(bc, "_locked", False) else bc
                new_bc.heat_transfer_coefficient = h_pos
                if new_bc is not bc:
                    surf.boundary_condition = new_bc
            elif upgrade_wall_to_coupled_for_h and isinstance(bc, WallBC):
                surf.boundary_condition = CoupledThermalBC(
                    neighbor_region="solid",
                    heat_transfer_coefficient=h_pos,
                    ambient_temperature_k=bc.temperature_k,
                    emissivity=bc.emissivity,
                    solar_absorptance=bc.solar_absorptance,
                )
            if s_hb is not None:
                if s_hb.energy_surface_key is None:
                    s_hb.energy_surface_key = ep_h_key
                s_hb.energy_convection_h = h_pos
            report.matched_convection_surfaces[surf.identifier] = h_pos

    if applied_temps:
        report.temperature_min_k = min(applied_temps)
        report.temperature_max_k = max(applied_temps)

    # 2. Zone Mean Air Temperature (C -> K) & RH%
    zone_temp_exact, zone_temp_clean = _build_ep_matcher(
        ep_data.get(EP_ZONE_MEAN_AIR_TEMP, {})
    )
    zone_rh_exact, zone_rh_clean = _build_ep_matcher(ep_data.get(EP_ZONE_RH, {}))

    zone_temps_k: dict[str, float] = {}
    for zone in bf_model.zones:
        z_hb = getattr(zone.properties, "honeybee", None)
        match_zt = _match_zone_ep(zone, zone_temp_exact, zone_temp_clean)
        if match_zt is not None:
            ep_zkey, z_temp_c = match_zt
            z_temp_k = float(z_temp_c) + 273.15
            zone_temps_k[zone.identifier] = z_temp_k
            report.matched_zones[zone.identifier] = z_temp_k
            if z_hb is not None:
                z_hb.energy_zone_key = ep_zkey
                z_hb.energy_mean_air_temp_k = z_temp_k
        else:
            report.unmatched_zones.append(zone.identifier)

        match_rh = _match_zone_ep(zone, zone_rh_exact, zone_rh_clean)
        if match_rh is not None and z_hb is not None:
            z_hb.energy_relative_humidity_pct = float(match_rh[1])

    # Apply Zone Mean Air Temperature onto indoor ambient/inlet/outlet BCs & fluid ref T
    if zone_temps_k and resolved_side == "inside":
        mean_zone_temp_k = sum(zone_temps_k.values()) / len(zone_temps_k)
        # Update fluid reference temperature for buoyancy consistency
        fp = bf_model.solver_settings.fluid_properties
        if hasattr(fp, "reference_temperature_k"):
            try:
                new_fp = fp.duplicate() if getattr(fp, "_locked", False) else fp
                new_fp.reference_temperature_k = mean_zone_temp_k
                if new_fp is not fp:
                    bf_model.solver_settings.fluid_properties = new_fp
            except Exception:
                pass

        for surf in bf_model.surfaces:
            bc = surf.boundary_condition
            if not isinstance(bc, (VelocityInletBC, OpeningBC, PressureOutletBC)):
                continue
            target_t_k = mean_zone_temp_k
            for zone in bf_model.zones:
                if zone.identifier in zone_temps_k and _surface_belongs_to_zone(surf, zone):
                    target_t_k = zone_temps_k[zone.identifier]
                    break
            new_bc = bc.duplicate() if getattr(bc, "_locked", False) else bc
            if isinstance(new_bc, OpeningBC):
                new_bc.ambient_temperature_k = target_t_k
            else:
                new_bc.temperature_k = target_t_k
            if new_bc is not bc:
                surf.boundary_condition = new_bc

    # 3. Zone Ventilation / Infiltration / Mechanical Ventilation Flow Rates -> v = Q / A
    if apply_airflows:
        rho = (
            float(air_density_kg_m3)
            if air_density_kg_m3 is not None
            else float(bf_model.solver_settings.fluid_properties.density)
        )
        if rho <= 0.0:
            rho = 1.225

        vent_m_exact, vent_m_clean = _build_ep_matcher(
            ep_data.get(EP_ZONE_VENT_MASS_FLOW, {})
        )
        infil_v_exact, infil_v_clean = _build_ep_matcher(
            ep_data.get(EP_ZONE_INFIL_VOL_FLOW, {})
        )
        mech_m_exact, mech_m_clean = _build_ep_matcher(
            ep_data.get(EP_ZONE_MECH_VENT_MASS_FLOW, {})
        )
        infil_m_exact, infil_m_clean = _build_ep_matcher(
            ep_data.get(EP_ZONE_INFIL_MASS_FLOW, {})
        )
        vent_v_exact, vent_v_clean = _build_ep_matcher(
            ep_data.get(EP_ZONE_VENT_VOL_FLOW, {})
        )

        unit_scale = conversion_factor_to_meters(bf_model.units)
        area_scale = unit_scale * unit_scale

        for zone in bf_model.zones:
            z_hb = getattr(zone.properties, "honeybee", None)
            m_vent = _match_zone_ep(zone, vent_m_exact, vent_m_clean)
            v_infil = _match_zone_ep(zone, infil_v_exact, infil_v_clean)
            m_mech = _match_zone_ep(zone, mech_m_exact, mech_m_clean)
            m_infil = _match_zone_ep(zone, infil_m_exact, infil_m_clean)
            v_vent = _match_zone_ep(zone, vent_v_exact, vent_v_clean)

            q_m3_s = 0.0
            mass_total_kg_s = 0.0
            sources: list[str] = []

            if m_mech is not None:
                val = max(0.0, float(m_mech[1]))
                mass_total_kg_s += val
                q_m3_s += val / rho
                sources.append(EP_ZONE_MECH_VENT_MASS_FLOW)
                if z_hb is not None:
                    z_hb.energy_mech_vent_mass_flow_kg_s = val

            if m_vent is not None:
                val = max(0.0, float(m_vent[1]))
                mass_total_kg_s += val
                q_m3_s += val / rho
                sources.append(EP_ZONE_VENT_MASS_FLOW)
                if z_hb is not None:
                    z_hb.energy_ventilation_mass_flow_kg_s = val
            elif v_vent is not None:
                val = max(0.0, float(v_vent[1]))
                q_m3_s += val
                mass_total_kg_s += val * rho
                sources.append(EP_ZONE_VENT_VOL_FLOW)
                if z_hb is not None:
                    z_hb.energy_ventilation_mass_flow_kg_s = val * rho

            if v_infil is not None:
                val = max(0.0, float(v_infil[1]))
                q_m3_s += val
                mass_total_kg_s += val * rho
                sources.append(EP_ZONE_INFIL_VOL_FLOW)
                if z_hb is not None:
                    z_hb.energy_infiltration_vol_flow_m3_s = val
            elif m_infil is not None:
                val = max(0.0, float(m_infil[1]))
                mass_total_kg_s += val
                q_m3_s += val / rho
                sources.append(EP_ZONE_INFIL_MASS_FLOW)
                if z_hb is not None:
                    z_hb.energy_infiltration_vol_flow_m3_s = val / rho

            if not sources:
                continue

            # Identify inlet/opening apertures belonging to this zone
            candidates = [
                s
                for s in bf_model.surfaces
                if _surface_belongs_to_zone(s, zone)
                and (
                    isinstance(s.boundary_condition, (VelocityInletBC, OpeningBC))
                    or s.surface_type in ("Inlet", "Opening")
                )
            ]
            if not candidates and len(bf_model.zones) == 1:
                candidates = [
                    s
                    for s in bf_model.surfaces
                    if isinstance(s.boundary_condition, (VelocityInletBC, OpeningBC))
                    or s.surface_type in ("Inlet", "Opening")
                ]

            if not candidates:
                report.warnings.append(
                    f"Zone {zone.identifier!r} has airflow Q={q_m3_s:.4f} m3/s "
                    f"but no VelocityInletBC/OpeningBC apertures to apply velocity."
                )
                continue

            total_area_m2 = sum(float(s.area) * area_scale for s in candidates)
            if total_area_m2 <= 1e-12:
                report.warnings.append(
                    f"Zone {zone.identifier!r} candidate apertures have zero area."
                )
                continue

            velocity_m_s = q_m3_s / total_area_m2
            zone_t_k = zone_temps_k.get(zone.identifier)

            for surf in candidates:
                bc = surf.boundary_condition
                direction = _surface_inlet_direction(surf)
                vel_vec = Vector3D(
                    direction.x * velocity_m_s,
                    direction.y * velocity_m_s,
                    direction.z * velocity_m_s,
                )

                if isinstance(bc, VelocityInletBC):
                    new_bc = bc.duplicate() if getattr(bc, "_locked", False) else bc
                    new_bc.velocity = vel_vec
                    if zone_t_k is not None:
                        new_bc.temperature_k = zone_t_k
                    if new_bc is not bc:
                        surf.boundary_condition = new_bc
                elif isinstance(bc, OpeningBC):
                    if convert_openings_to_inlet:
                        t_in = zone_t_k if zone_t_k is not None else bc.ambient_temperature_k
                        surf.boundary_condition = VelocityInletBC(
                            velocity=vel_vec,
                            temperature_k=t_in,
                            humidity_ratio=bc.humidity_ratio,
                        )
                    else:
                        if surf.user_data is None:
                            surf.user_data = {}
                        surf.user_data["energy_inlet_velocity_m_s"] = velocity_m_s
                        surf.user_data["energy_flow_rate_m3_s"] = (
                            velocity_m_s * float(surf.area) * area_scale
                        )

                s_hb = getattr(surf.properties, "honeybee", None)
                if s_hb is not None:
                    s_hb.energy_inlet_velocity_m_s = velocity_m_s

                surf_area_m2 = float(surf.area) * area_scale
                report.applied_airflows[surf.identifier] = {
                    "zone_id": zone.identifier,
                    "velocity_m_s": velocity_m_s,
                    "flow_m3_s": velocity_m_s * surf_area_m2,
                    "zone_total_flow_m3_s": q_m3_s,
                    "zone_total_mass_flow_kg_s": mass_total_kg_s,
                    "aperture_area_m2": surf_area_m2,
                    "zone_total_aperture_area_m2": total_area_m2,
                    "source_variables": list(sources),
                    "bc_type": type(surf.boundary_condition).__name__,
                }

    # 4. Record coupling provenance on Model.properties.honeybee
    m_hb = getattr(bf_model.properties, "honeybee", None)
    if m_hb is not None:
        m_hb.energy_sql_path = path_str
        m_hb.energy_hoy = hoy
        m_hb.energy_timestamp = ts_label
        m_hb.energy_aggregation = sel_mode

    return report
