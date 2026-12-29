# coding: utf-8
"""HB-Radiance coupling: SensorGrid/.pts probes, .ill/.res readers, solar flux, and spatial UTCI/PMV."""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from butterfly.boundarycondition import CoupledThermalBC, WallBC
from butterfly.comfort import (
    compute_draught_rate,
    compute_pmv_ppd,
    compute_spatial_pmv as _core_compute_spatial_pmv,
    compute_spatial_utci as _core_compute_spatial_utci,
    compute_utci,
    pmv_comfort_category as _pmv_comfort_category,
    saturated_vapor_pressure_hpa,
    specific_humidity_to_rh_pct,
    utci_stress_category,
)
from butterfly.probe import ProbeCloud
from butterfly.result import ProbeResult
from butterfly.typing import clean_identifier


def _is_missing(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, (int, float)):
        return math.isnan(val) or math.isinf(val)
    if isinstance(val, (list, tuple)):
        return any(_is_missing(v) for v in val)
    return False


def _sanitize_float(val: float | None) -> float | None:
    if val is None or math.isnan(val) or math.isinf(val):
        return None
    return float(val)


def probe_cloud_from_sensor_grid(
    sensor_grid: Any,
    fields: Sequence[str] = ("U", "p", "T"),
    identifier: str | None = None,
    scale_factor: float = 1.0,
    interpolation_scheme: str = "cellPoint",
) -> ProbeCloud:
    """Convert a ``honeybee_radiance.sensorgrid.SensorGrid`` into a ``ProbeCloud``.

    Preserves exact 1:1 sensor index alignment, sensor directions, and optional ``Mesh3D``.

    Args:
        sensor_grid: A ``honeybee_radiance.sensorgrid.SensorGrid`` (or compatible object
            exposing ``identifier``, ``positions``, ``directions``, and optional ``mesh``).
        fields: OpenFOAM fields to sample on this probe cloud.
        identifier: Optional OpenFOAM-safe identifier override (defaults to cleaned
            ``sensor_grid.identifier``).
        scale_factor: Multiplicative length scale factor (e.g., to convert model units to meters).
        interpolation_scheme: OpenFOAM ``sets`` interpolation scheme (default ``'cellPoint'``).

    Returns:
        A ``butterfly.probe.ProbeCloud`` with 1:1 index alignment to ``sensor_grid``.
    """
    raw_positions = list(sensor_grid.positions)
    if not raw_positions:
        raise ValueError(
            f"SensorGrid {getattr(sensor_grid, 'identifier', '')!r} contains no sensor positions."
        )

    scale = float(scale_factor)
    points: list[Point3D] = []
    for pos in raw_positions:
        if isinstance(pos, Point3D):
            pt = pos
        else:
            pt = Point3D(float(pos[0]), float(pos[1]), float(pos[2]))
        if scale != 1.0:
            pt = pt.scale(scale)
        points.append(pt)

    directions = []
    raw_dirs = getattr(sensor_grid, "directions", None)
    if raw_dirs is not None:
        for d in raw_dirs:
            directions.append([float(d[0]), float(d[1]), float(d[2])])

    mesh = getattr(sensor_grid, "mesh", None)
    if mesh is not None and scale != 1.0:
        try:
            mesh = mesh.scale(scale)
        except TypeError:
            # Guard against upstream ladybug_geometry Mesh3D._transfer_properties_scale
            # bug when honeybee_radiance stores a scalar float in mesh._face_areas
            mesh = Mesh3D(
                [v.scale(scale) for v in mesh.vertices],
                mesh.faces,
                colors=getattr(mesh, "colors", None),
            )

    hb_grid_id = getattr(sensor_grid, "identifier", "sensor_grid")
    cloud_id = clean_identifier(identifier if identifier is not None else hb_grid_id)
    display_name = getattr(sensor_grid, "display_name", hb_grid_id)

    user_data: dict[str, Any] = {
        "hb_sensor_grid_identifier": hb_grid_id,
        "sensor_count": len(points),
    }
    if directions:
        user_data["hb_sensor_directions"] = directions

    return ProbeCloud(
        identifier=cloud_id,
        points=points,
        fields=tuple(fields),
        mesh=mesh,
        interpolation_scheme=interpolation_scheme,
        display_name=display_name,
        user_data=user_data,
    )


def probe_cloud_from_pts(
    pts_path: str | os.PathLike[str],
    identifier: str | None = None,
    fields: Sequence[str] = ("U", "p", "T"),
    scale_factor: float = 1.0,
    interpolation_scheme: str = "cellPoint",
) -> ProbeCloud:
    """Create a ``ProbeCloud`` from a Radiance ``.pts`` file with exact 1:1 sensor indexing.

    Args:
        pts_path: Path to ASCII Radiance ``.pts`` file (``x y z [dx dy dz]`` per line).
        identifier: Optional OpenFOAM-safe identifier (defaults to cleaned file stem).
        fields: OpenFOAM fields to sample.
        scale_factor: Optional unit scale factor (default ``1.0``).
        interpolation_scheme: OpenFOAM interpolation scheme.

    Returns:
        A ``butterfly.probe.ProbeCloud`` aligned 1:1 with the lines in ``pts_path``.
    """
    path_str = os.fspath(pts_path)
    if not os.path.isfile(path_str):
        raise FileNotFoundError(f"Radiance .pts file not found: {path_str}")

    scale = float(scale_factor)
    points: list[Point3D] = []
    directions: list[list[float]] = []

    with open(path_str, "r", encoding="utf-8") as fp:
        for line in fp:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            parts = stripped.split()
            if len(parts) < 3:
                continue
            pt = Point3D(float(parts[0]), float(parts[1]), float(parts[2]))
            if scale != 1.0:
                pt = pt.scale(scale)
            points.append(pt)
            if len(parts) >= 6:
                directions.append([float(parts[3]), float(parts[4]), float(parts[5])])

    if not points:
        raise ValueError(f"No valid sensor points found in Radiance .pts file: {path_str}")

    if identifier is None:
        stem = os.path.splitext(os.path.basename(path_str))[0]
        cloud_id = clean_identifier(stem or "radiance_pts")
    else:
        cloud_id = clean_identifier(identifier)

    user_data: dict[str, Any] = {
        "radiance_pts_path": os.path.abspath(path_str),
        "sensor_count": len(points),
    }
    if len(directions) == len(points):
        user_data["hb_sensor_directions"] = directions

    return ProbeCloud(
        identifier=cloud_id,
        points=points,
        fields=tuple(fields),
        interpolation_scheme=interpolation_scheme,
        display_name=os.path.basename(path_str),
        user_data=user_data,
    )


def read_radiance_results(
    res_path: str | os.PathLike[str],
    hoy: int | None = None,
    aggregation: str = "mean",
) -> list[float]:
    """Read Radiance ASCII result files (``.ill``, ``.res``, ``.da``, ``.cda``).

    Supports both single-value-per-sensor files (1 column) and multi-column annual
    irradiance/illuminance matrices (``N_sensors x N_timesteps``).

    Args:
        res_path: Path to ``.ill``, ``.res``, ``.da``, or ``.cda`` ASCII file.
        hoy: Optional 0-based column index (e.g., hour-of-year) to extract from a
            multi-column matrix file. Ignored for single-column files.
        aggregation: Reduction across columns when a file has multiple columns and
            ``hoy`` is None. One of ``'mean'``, ``'max'``, ``'min'``, ``'sum'``.

    Returns:
        List of floats aligned 1:1 with the sensor rows in the file.
    """
    path_str = os.fspath(res_path)
    if not os.path.isfile(path_str):
        raise FileNotFoundError(f"Radiance result file not found: {path_str}")

    agg = aggregation.lower()
    if agg not in ("mean", "max", "min", "sum"):
        raise ValueError(
            f"Unsupported aggregation {aggregation!r}. Choose from: mean, max, min, sum."
        )

    rows: list[list[float]] = []
    with open(path_str, "r", encoding="utf-8") as fp:
        lines = fp.readlines()

    # Skip Radiance ASCII header block if present (starts with #?RADIANCE until blank line)
    start_idx = 0
    if lines and lines[0].lstrip().startswith("#?RADIANCE"):
        for idx, line in enumerate(lines):
            if line.strip() == "":
                start_idx = idx + 1
                break

    for line in lines[start_idx:]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        # Skip non-numeric header keys like FORMAT=ascii / NROWS=... / NCOLS=...
        if "=" in stripped and not stripped[0].isdigit() and stripped[0] not in "+-.":
            continue
        parts = stripped.split()
        try:
            vals = [float(p) for p in parts]
        except ValueError:
            continue
        if vals:
            rows.append(vals)

    if not rows:
        raise ValueError(f"No numeric sensor values found in Radiance file: {path_str}")

    results: list[float] = []
    for row_idx, vals in enumerate(rows):
        if len(vals) == 1:
            results.append(vals[0])
        elif hoy is not None:
            if hoy < 0 or hoy >= len(vals):
                raise IndexError(
                    f"Requested HOY/column index {hoy} out of range [0, {len(vals) - 1}] "
                    f"at sensor row {row_idx} in {path_str}."
                )
            results.append(vals[hoy])
        else:
            if agg == "mean":
                results.append(sum(vals) / len(vals))
            elif agg == "max":
                results.append(max(vals))
            elif agg == "min":
                results.append(min(vals))
            elif agg == "sum":
                results.append(sum(vals))

    return results


@dataclass
class RadianceCouplingReport:
    """Structured report returned by :func:`apply_radiance_solar_flux`."""

    source: str | None = None
    hoy: int | None = None
    matched_surfaces: dict[str, float] = field(default_factory=dict)
    unmatched_surfaces: list[str] = field(default_factory=list)
    incident_irradiance_w_m2: dict[str, float] = field(default_factory=dict)
    absorbed_heat_flux_w_m2: dict[str, float] = field(default_factory=dict)
    umcf_updated: bool = False
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "RadianceCouplingReport",
            "source": self.source,
            "hoy": self.hoy,
            "matched_surfaces": dict(self.matched_surfaces),
            "unmatched_surfaces": list(self.unmatched_surfaces),
            "incident_irradiance_w_m2": dict(self.incident_irradiance_w_m2),
            "absorbed_heat_flux_w_m2": dict(self.absorbed_heat_flux_w_m2),
            "umcf_updated": self.umcf_updated,
            "warnings": list(self.warnings),
        }

    def ToString(self) -> str:
        return self.__repr__()


def _surface_lookup_keys(surface: Any) -> list[str]:
    """Return ordered uppercase candidate matching keys for a BoundarySurface."""
    keys: list[str] = []
    hb_props = getattr(surface.properties, "honeybee", None)
    if hb_props is not None and hb_props.hb_identifier:
        keys.append(hb_props.hb_identifier.strip().upper())
    user_data = surface.user_data or {}
    if user_data.get("hb_identifier"):
        k = str(user_data["hb_identifier"]).strip().upper()
        if k not in keys:
            keys.append(k)
    sid = surface.identifier.strip().upper()
    if sid not in keys:
        keys.append(sid)
    if surface.display_name:
        dn = surface.display_name.strip().upper()
        if dn not in keys:
            keys.append(dn)
    return keys


def _update_umcf_solar_load(
    bf_model: Any,
    surface: Any,
    incident_w_m2: float,
    absorbed_w_m2: float,
) -> bool:
    """Update ``model.properties.umcf.solar_load`` (and surface UMCF props) if loaded."""
    updated = False
    model_props = getattr(bf_model, "properties", None)
    if model_props is not None and hasattr(model_props, "umcf"):
        try:
            umcf_props = model_props.umcf
            solar_load = getattr(umcf_props, "solar_load", None)
            if solar_load is not None:
                # Set solar_load_model = 'metadata' when supported
                if hasattr(solar_load, "solar_load_model"):
                    solar_load.solar_load_model = "metadata"
                elif hasattr(solar_load, "model"):
                    solar_load.model = "metadata"

                entry_key = f"rad_{surface.identifier}"
                if hasattr(solar_load, "loads") and isinstance(solar_load.loads, dict):
                    # Try constructing typed entry if butterfly_umcf provides one
                    entry_obj: Any = {
                        "type": "SolarLoadEntry",
                        "patches": [surface.identifier],
                        "values": [float(absorbed_w_m2)],
                        "units": "W/m2",
                    }
                    try:
                        from butterfly_umcf.properties import SolarLoadEntry  # type: ignore

                        entry_obj = SolarLoadEntry(
                            patches=[surface.identifier],
                            values=[float(absorbed_w_m2)],
                            units="W/m2",
                        )
                    except Exception:
                        pass
                    solar_load.loads[entry_key] = entry_obj
                    updated = True
                elif hasattr(solar_load, "direct_irradiance") and hasattr(
                    solar_load, "diffuse_irradiance"
                ):
                    solar_load.direct_irradiance = float(incident_w_m2)
                    updated = True
        except Exception:
            pass

    surf_props = getattr(surface, "properties", None)
    if surf_props is not None and hasattr(surf_props, "umcf"):
        try:
            if hasattr(surf_props.umcf, "solar_flux_w_m2"):
                surf_props.umcf.solar_flux_w_m2 = float(incident_w_m2)
                updated = True
        except Exception:
            pass

    return updated


def apply_radiance_solar_flux(
    bf_model: Any,
    surface_irradiance_w_m2: Mapping[str, float | Sequence[float]],
    *,
    default_absorptance: float = 0.7,
    source: str | None = None,
    hoy: int | None = None,
    update_umcf: bool = True,
) -> RadianceCouplingReport:
    """Convert incident solar irradiance ``I`` [W/m2] into absorbed heat flux ``q = alpha * I``.

    Applies ``q`` onto matching ``WallBC.heat_flux_w_m2`` boundaries (using each surface's
    ``solar_absorptance`` when available, else ``default_absorptance``), stores provenance in
    ``surface.properties.honeybee`` and ``model.properties.honeybee``, and updates
    ``model.properties.umcf.solar_load`` when ``butterfly_umcf`` is loaded.

    Args:
        bf_model: Target ``butterfly.model.Model`` (modified in place).
        surface_irradiance_w_m2: Mapping from Honeybee/Butterfly surface identifier to
            incident solar irradiance ``I`` in W/m2 (or sequence of sensor values to average).
        default_absorptance: Fallback solar absorptance in [0, 1] when not on surface BC.
        source: Optional metadata string (e.g., ``.ill`` / ``.res`` path).
        hoy: Optional hour-of-year metadata.
        update_umcf: If True and ``butterfly_umcf`` is loaded on ``bf_model``, also
            populate ``model.properties.umcf.solar_load``.

    Returns:
        :class:`RadianceCouplingReport` detailing matched/unmatched surfaces and applied fluxes.
    """
    report = RadianceCouplingReport(source=source, hoy=hoy)

    # Build normalized lookup from uppercase surface key -> mean incident irradiance [W/m2]
    irrad_lookup: dict[str, float] = {}
    cleaned_lookup: dict[str, float] = {}
    for raw_key, raw_val in surface_irradiance_w_m2.items():
        if isinstance(raw_val, (list, tuple)):
            finite = [float(v) for v in raw_val if not _is_missing(v)]
            if not finite:
                report.warnings.append(f"Irradiance sequence for {raw_key!r} has no finite values.")
                continue
            val_w_m2 = sum(finite) / len(finite)
        else:
            if _is_missing(raw_val):
                report.warnings.append(f"Irradiance value for {raw_key!r} is NaN/None; skipping.")
                continue
            val_w_m2 = float(raw_val)
        key_upper = str(raw_key).strip().upper()
        irrad_lookup[key_upper] = val_w_m2
        cleaned_lookup[clean_identifier(str(raw_key)).upper()] = val_w_m2

    for surf in bf_model.surfaces:
        matched_irrad: float | None = None
        for cand in _surface_lookup_keys(surf):
            if cand in irrad_lookup:
                matched_irrad = irrad_lookup[cand]
                break
            if cand in cleaned_lookup:
                matched_irrad = cleaned_lookup[cand]
                break

        if matched_irrad is None:
            report.unmatched_surfaces.append(surf.identifier)
            continue

        bc = surf.boundary_condition
        if isinstance(bc, (WallBC, CoupledThermalBC)):
            alpha = float(bc.solar_absorptance)
        else:
            alpha = float(default_absorptance)

        absorbed_q = alpha * matched_irrad

        if isinstance(bc, WallBC):
            new_bc = bc.duplicate() if getattr(bc, "_locked", False) else bc
            new_bc.heat_flux_w_m2 = absorbed_q
            if new_bc is not bc:
                surf.boundary_condition = new_bc
        elif isinstance(bc, CoupledThermalBC):
            # CoupledThermalBC does not have heat_flux_w_m2; record in user_data and honeybee props
            if surf.user_data is None:
                surf.user_data = {}
            surf.user_data["radiance_absorbed_flux_w_m2"] = absorbed_q
        else:
            report.warnings.append(
                f"Surface {surf.identifier!r} has BC {type(bc).__name__}; recorded solar flux in metadata only."
            )

        hb_props = getattr(surf.properties, "honeybee", None)
        if hb_props is not None:
            hb_props.radiance_irradiance_w_m2 = matched_irrad
            if source is not None:
                hb_props.radiance_source = source

        report.matched_surfaces[surf.identifier] = absorbed_q
        report.incident_irradiance_w_m2[surf.identifier] = matched_irrad
        report.absorbed_heat_flux_w_m2[surf.identifier] = absorbed_q

        if update_umcf and _update_umcf_solar_load(bf_model, surf, matched_irrad, absorbed_q):
            report.umcf_updated = True

    model_hb = getattr(bf_model.properties, "honeybee", None)
    if model_hb is not None:
        if source is not None:
            model_hb.radiance_irradiance_source = source
        if hoy is not None:
            model_hb.radiance_hoy = hoy

    return report


# ---------------------------------------------------------------------------
# Psychrometrics, UTCI (Bröde 2009/2012), & PMV/DR (ISO 7730) -> butterfly.comfort
# ---------------------------------------------------------------------------


def calc_utci(ta_c: float, tr_c: float, vel_10m: float, rh_pct: float) -> float:
    """Compute UTCI [C] delegating to ``butterfly.comfort.compute_utci``."""
    return compute_utci(ta_c, tr_c, vel_10m, rh_pct)


def calc_pmv_ppd(
    ta_c: float,
    tr_c: float,
    vel_m_s: float,
    rh_pct: float,
    met: float = 1.1,
    clo: float = 0.7,
    wme: float = 0.0,
) -> tuple[float, float]:
    """Compute ISO 7730 / Fanger PMV and PPD [%] via ``butterfly.comfort.compute_pmv_ppd``."""
    return compute_pmv_ppd(ta_c, tr_c, vel_m_s, rh_pct, met=met, clo=clo, wme=wme)


def calc_draught_rate(ta_c: float, vel_m_s: float, tu_pct: float = 40.0) -> float:
    """Compute ISO 7730 Draught Rate (DR) [%] via ``butterfly.comfort.compute_draught_rate``."""
    return compute_draught_rate(ta_c, vel_m_s, tu_pct=tu_pct)


@dataclass
class SpatialUTCIResult:
    """Spatial outdoor UTCI thermal comfort result aligned 1:1 with a ``ProbeResult``."""

    identifier: str
    points: tuple[Point3D, ...]
    utci_c: list[float | None]
    thermal_stress_categories: list[str]
    air_temp_c: list[float | None]
    mrt_c: list[float | None]
    wind_speed_10m_m_s: list[float | None]
    relative_humidity_pct: list[float | None]
    mesh: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "SpatialUTCIResult",
            "identifier": self.identifier,
            "points": [p.to_dict() for p in self.points],
            "utci_c": [_sanitize_float(v) for v in self.utci_c],
            "thermal_stress_categories": list(self.thermal_stress_categories),
            "air_temp_c": [_sanitize_float(v) for v in self.air_temp_c],
            "mrt_c": [_sanitize_float(v) for v in self.mrt_c],
            "wind_speed_10m_m_s": [_sanitize_float(v) for v in self.wind_speed_10m_m_s],
            "relative_humidity_pct": [_sanitize_float(v) for v in self.relative_humidity_pct],
            "mesh": self.mesh.to_dict() if self.mesh is not None else None,
        }

    def ToString(self) -> str:
        return self.__repr__()


@dataclass
class SpatialPMVResult:
    """Spatial indoor PMV / PPD / Draught Rate result aligned 1:1 with a ``ProbeResult``."""

    identifier: str
    points: tuple[Point3D, ...]
    pmv: list[float | None]
    ppd: list[float | None]
    draught_rate: list[float | None]
    comfort_categories: list[str]
    air_temp_c: list[float | None]
    mrt_c: list[float | None]
    air_speed_m_s: list[float | None]
    relative_humidity_pct: list[float | None]
    met: float = 1.1
    clo: float = 0.7
    mesh: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "SpatialPMVResult",
            "identifier": self.identifier,
            "points": [p.to_dict() for p in self.points],
            "pmv": [_sanitize_float(v) for v in self.pmv],
            "ppd": [_sanitize_float(v) for v in self.ppd],
            "draught_rate": [_sanitize_float(v) for v in self.draught_rate],
            "comfort_categories": list(self.comfort_categories),
            "air_temp_c": [_sanitize_float(v) for v in self.air_temp_c],
            "mrt_c": [_sanitize_float(v) for v in self.mrt_c],
            "air_speed_m_s": [_sanitize_float(v) for v in self.air_speed_m_s],
            "relative_humidity_pct": [_sanitize_float(v) for v in self.relative_humidity_pct],
            "met": self.met,
            "clo": self.clo,
            "mesh": self.mesh.to_dict() if self.mesh is not None else None,
        }

    def ToString(self) -> str:
        return self.__repr__()


def compute_spatial_utci(
    probe_result: ProbeResult,
    *,
    mrt_c: float | Sequence[float | None] | None = None,
    relative_humidity_pct: float | Sequence[float | None] = 50.0,
    default_air_temp_c: float = 25.0,
    wind_height_m: float = 1.1,
    roughness_z0: float = 0.1,
    velocity_field: str = "U",
    temp_field: str = "T",
    humidity_field: str = "w",
    pressure_pa: float = 101325.0,
) -> SpatialUTCIResult:
    """Compute spatial outdoor UTCI from CFD ``ProbeResult`` and Radiance-derived MRT.

    Delegates core evaluation to ``butterfly.comfort.compute_spatial_utci`` and
    returns a :class:`SpatialUTCIResult` with exact 1:1 point alignment.
    """
    core_res = _core_compute_spatial_utci(
        probe_result,
        mrt_c=mrt_c,
        relative_humidity_pct=relative_humidity_pct,
        default_air_temp_c=default_air_temp_c,
        pedestrian_height_m=wind_height_m,
        roughness_z0=roughness_z0,
        velocity_field=velocity_field,
        temperature_field=temp_field,
        humidity_field=humidity_field,
        pressure_pa=pressure_pa,
        identifier=probe_result.identifier,
        nan_for_missing=False,
        title_case_categories=True,
    )
    return SpatialUTCIResult(
        identifier=core_res.identifier,
        points=core_res.points,
        utci_c=core_res.utci_c,
        thermal_stress_categories=core_res.categories,
        air_temp_c=core_res.air_temp_c,
        mrt_c=core_res.mrt_c,
        wind_speed_10m_m_s=core_res.wind_speed_10m,
        relative_humidity_pct=core_res.rh_pct,
        mesh=core_res.mesh,
    )


def compute_spatial_pmv(
    probe_result: ProbeResult,
    *,
    mrt_c: float | Sequence[float | None] | None = None,
    rh_pct: float | Sequence[float | None] = 50.0,
    met: float = 1.1,
    clo: float = 0.7,
    wme: float = 0.0,
    default_air_temp_c: float = 22.0,
    velocity_field: str = "U",
    temp_field: str = "T",
    humidity_field: str = "w",
    tke_field: str = "k",
    default_tu_pct: float = 40.0,
    pressure_pa: float = 101325.0,
) -> SpatialPMVResult:
    """Compute indoor spatial PMV, PPD [%], and ISO 7730 Draught Rate [%] from ``ProbeResult``.

    Delegates core evaluation to ``butterfly.comfort.compute_spatial_pmv`` and
    returns a :class:`SpatialPMVResult` with exact 1:1 point alignment.
    """
    core_res = _core_compute_spatial_pmv(
        probe_result,
        mrt_c=mrt_c,
        rh_pct=rh_pct,
        met=met,
        clo=clo,
        wme=wme,
        default_air_temp_c=default_air_temp_c,
        velocity_field=velocity_field,
        temp_field=temp_field,
        humidity_field=humidity_field,
        tke_field=tke_field,
        default_tu_pct=default_tu_pct,
        pressure_pa=pressure_pa,
        identifier=probe_result.identifier,
        nan_for_missing=False,
    )
    return SpatialPMVResult(
        identifier=core_res.identifier,
        points=core_res.points,
        pmv=core_res.pmv,
        ppd=core_res.ppd,
        draught_rate=core_res.draught_rate,
        comfort_categories=core_res.comfort_categories,
        air_temp_c=core_res.air_temp_c,
        mrt_c=core_res.mrt_c,
        air_speed_m_s=core_res.air_speed_m_s,
        relative_humidity_pct=core_res.relative_humidity_pct,
        met=core_res.met,
        clo=core_res.clo,
        mesh=core_res.mesh,
    )
