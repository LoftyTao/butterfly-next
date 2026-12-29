# coding: utf-8
"""Click CLI commands for ``butterfly-honeybee`` (``butterfly honeybee ...``)."""
from __future__ import annotations

import json
import sys

import click

from butterfly.logutil import get_logger
from butterfly.model import Model
from butterfly.result import ProbeResult, SimulationResult

from butterfly_honeybee.convert import hbjson_to_butterfly
from butterfly_honeybee.energy import apply_energy_sql
from butterfly_honeybee.radiance import (
    apply_radiance_solar_flux,
    compute_spatial_pmv,
    compute_spatial_utci,
    read_radiance_results,
)

_logger = get_logger(__name__)


def _load_probe_result_json(file_path: str, probe_id: str | None = None) -> ProbeResult:
    """Load a ProbeResult from either a ProbeResult JSON or SimulationResult JSON."""
    with open(file_path, "r", encoding="utf-8") as fp:
        data = json.load(fp)
    dtype = data.get("type")
    if dtype == "ProbeResult":
        return ProbeResult.from_dict(data)
    if dtype == "SimulationResult":
        sim = SimulationResult.from_dict(data)
        if not sim.probe_results:
            raise ValueError(f"SimulationResult in {file_path!r} contains no probe_results.")
        if probe_id is not None:
            if probe_id not in sim.probe_results:
                raise KeyError(
                    f"ProbeResult {probe_id!r} not found. Available: {list(sim.probe_results.keys())}"
                )
            return sim.probe_results[probe_id]
        return next(iter(sim.probe_results.values()))
    raise ValueError(
        f"Expected ProbeResult or SimulationResult JSON in {file_path!r}, got type={dtype!r}."
    )


def _load_mrt_values(mrt: float | None, mrt_file: str | None, hoy: int | None) -> float | list[float] | None:
    if mrt_file is not None:
        if mrt_file.lower().endswith(".json"):
            with open(mrt_file, "r", encoding="utf-8") as fp:
                raw = json.load(fp)
            if isinstance(raw, list):
                return [float(v) for v in raw]
            if isinstance(raw, dict) and "mrt_c" in raw:
                return [float(v) for v in raw["mrt_c"]]
            raise ValueError(f"Unsupported MRT JSON structure in {mrt_file!r}.")
        return read_radiance_results(mrt_file, hoy=hoy)
    return mrt


@click.group("honeybee")
def honeybee() -> None:
    """Honeybee, HB-Energy, and HB-Radiance CFD coupling commands."""
    pass


@honeybee.command("from-hbjson")
@click.argument(
    "hbjson-file",
    type=click.Path(exists=True, file_okay=True, dir_okay=False, resolve_path=True),
)
@click.option(
    "--study-type",
    "--mode",
    "-m",
    "study_type",
    type=click.Choice(["indoor", "outdoor", "umcf"]),
    default="indoor",
    show_default=True,
    help="Target Butterfly CFD study type.",
)
@click.option(
    "--include-shades/--no-shades",
    default=True,
    show_default=True,
    help="Include Honeybee shades in the Butterfly model.",
)
@click.option(
    "--extract-sensor-grids/--no-sensor-grids",
    default=True,
    show_default=True,
    help="Automatically convert attached HB-Radiance SensorGrids to ProbeClouds.",
)
@click.option(
    "--use-coupled-thermal/--no-coupled-thermal",
    default=False,
    show_default=True,
    help="Upgrade opaque WallBC surfaces to CoupledThermalBC with extracted optical props.",
)
@click.option(
    "--output-file",
    "-f",
    type=click.File("w"),
    default="-",
    show_default=True,
    help="Output .bfjson file path (default: stdout).",
)
def from_hbjson_cmd(
    hbjson_file: str,
    study_type: str,
    include_shades: bool,
    extract_sensor_grids: bool,
    use_coupled_thermal: bool,
    output_file,
) -> None:
    """Convert a Honeybee .hbjson into an enriched Butterfly .bfjson model."""
    try:
        bf_model = hbjson_to_butterfly(
            hbjson_file,
            study_type=study_type,
            include_shades=include_shades,
            extract_sensor_grids=extract_sensor_grids,
            use_coupled_thermal=use_coupled_thermal,
        )
        output_file.write(json.dumps(bf_model.to_dict(), indent=2) + "\n")
    except Exception as exc:
        _logger.exception("HBJSON conversion failed: %s", exc)
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@honeybee.command("apply-energy-sql")
@click.argument(
    "model-file",
    type=click.Path(exists=True, file_okay=True, dir_okay=False, resolve_path=True),
)
@click.argument(
    "sql-file",
    type=click.Path(exists=True, file_okay=True, dir_okay=False, resolve_path=True),
)
@click.option("--hoy", type=int, default=None, help="Hour-of-year (0..8759) to extract.")
@click.option(
    "--timestamp",
    type=str,
    default=None,
    help="Timestamp string (e.g. '2024-07-15T14:00:00' or '07-15 14:00').",
)
@click.option(
    "--window",
    type=str,
    default=None,
    help="Inclusive HOY window 'start,end' for aggregation (e.g. '4000,4023').",
)
@click.option(
    "--aggregation",
    type=click.Choice(["mean", "max", "min", "peak"]),
    default="mean",
    show_default=True,
    help="Aggregation function when selecting a window or full series.",
)
@click.option(
    "--side",
    type=click.Choice(["auto", "inside", "outside"]),
    default="auto",
    show_default=True,
    help="Which EnergyPlus surface face temperatures to apply.",
)
@click.option(
    "--convert-openings/--keep-openings",
    default=False,
    show_default=True,
    help="Convert OpeningBC surfaces receiving airflow into VelocityInletBC.",
)
@click.option(
    "--report-file",
    type=click.Path(file_okay=True, dir_okay=False, resolve_path=True),
    default=None,
    help="Optional JSON file path to write EnergyCouplingReport.",
)
@click.option(
    "--output-file",
    "-f",
    type=click.File("w"),
    default="-",
    show_default=True,
    help="Output updated .bfjson file path (default: stdout).",
)
def apply_energy_sql_cmd(
    model_file: str,
    sql_file: str,
    hoy: int | None,
    timestamp: str | None,
    window: str | None,
    aggregation: str,
    side: str,
    convert_openings: bool,
    report_file: str | None,
    output_file,
) -> None:
    """Apply EnergyPlus .sql temperatures, convection h, and ventilation airflows onto a .bfjson."""
    try:
        bf_model = Model.from_bfjson(model_file)
        parsed_window = None
        if window is not None:
            parts = [p.strip() for p in window.split(",")]
            if len(parts) != 2:
                raise ValueError(f"--window must be 'start,end', got {window!r}.")
            parsed_window = (int(parts[0]), int(parts[1]))

        report = apply_energy_sql(
            bf_model,
            sql_file,
            hoy=hoy,
            timestamp=timestamp,
            window=parsed_window,
            aggregation=aggregation,
            side=side,
            convert_openings_to_inlet=convert_openings,
        )
        if report_file is not None:
            with open(report_file, "w", encoding="utf-8") as rfp:
                json.dump(report.to_dict(), rfp, indent=2)
        else:
            click.echo(
                f"Matched {len(report.matched_surfaces)} surfaces, "
                f"{len(report.matched_zones)} zones, "
                f"{len(report.applied_airflows)} airflows.",
                err=True,
            )
        output_file.write(json.dumps(bf_model.to_dict(), indent=2) + "\n")
    except Exception as exc:
        _logger.exception("EnergyPlus SQL coupling failed: %s", exc)
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@honeybee.command("apply-radiance")
@click.argument(
    "model-file",
    type=click.Path(exists=True, file_okay=True, dir_okay=False, resolve_path=True),
)
@click.argument(
    "irradiance-file",
    type=click.Path(exists=True, file_okay=True, dir_okay=False, resolve_path=True),
)
@click.option(
    "--surface-id",
    type=str,
    default=None,
    help="Target surface identifier when irradiance-file is a Radiance .ill/.res/.da file.",
)
@click.option(
    "--hoy",
    type=int,
    default=None,
    help="Optional 0-based HOY column index for multi-column Radiance .ill files.",
)
@click.option(
    "--aggregation",
    type=click.Choice(["mean", "max", "min", "sum"]),
    default="mean",
    show_default=True,
    help="Column aggregation for multi-column Radiance files when --hoy is omitted.",
)
@click.option(
    "--report-file",
    type=click.Path(file_okay=True, dir_okay=False, resolve_path=True),
    default=None,
    help="Optional JSON file path to write RadianceCouplingReport.",
)
@click.option(
    "--output-file",
    "-f",
    type=click.File("w"),
    default="-",
    show_default=True,
    help="Output updated .bfjson file path (default: stdout).",
)
def apply_radiance_cmd(
    model_file: str,
    irradiance_file: str,
    surface_id: str | None,
    hoy: int | None,
    aggregation: str,
    report_file: str | None,
    output_file,
) -> None:
    """Apply HB-Radiance incident solar irradiance (q = alpha * I) onto a .bfjson model."""
    try:
        bf_model = Model.from_bfjson(model_file)
        if irradiance_file.lower().endswith(".json"):
            with open(irradiance_file, "r", encoding="utf-8") as fp:
                irrad_map = json.load(fp)
            if not isinstance(irrad_map, dict):
                raise ValueError("JSON irradiance file must contain a {surface_id: W/m2} object.")
        else:
            if not surface_id:
                raise ValueError(
                    "--surface-id is required when passing a Radiance .ill/.res/.da file."
                )
            values = read_radiance_results(irradiance_file, hoy=hoy, aggregation=aggregation)
            irrad_map = {surface_id: values}

        report = apply_radiance_solar_flux(
            bf_model,
            irrad_map,
            source=irradiance_file,
            hoy=hoy,
        )
        if report_file is not None:
            with open(report_file, "w", encoding="utf-8") as rfp:
                json.dump(report.to_dict(), rfp, indent=2)
        else:
            click.echo(
                f"Applied solar heat flux to {len(report.matched_surfaces)} surfaces "
                f"(umcf_updated={report.umcf_updated}).",
                err=True,
            )
        output_file.write(json.dumps(bf_model.to_dict(), indent=2) + "\n")
    except Exception as exc:
        _logger.exception("Radiance solar coupling failed: %s", exc)
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@honeybee.command("compute-utci")
@click.argument(
    "probe-result-file",
    type=click.Path(exists=True, file_okay=True, dir_okay=False, resolve_path=True),
)
@click.option("--probe-id", type=str, default=None, help="ProbeResult key inside SimulationResult.")
@click.option("--mrt", type=float, default=None, help="Uniform mean radiant temperature [C].")
@click.option(
    "--mrt-file",
    type=click.Path(exists=True, file_okay=True, dir_okay=False, resolve_path=True),
    default=None,
    help="Per-sensor MRT file (.json, .res, or .ill).",
)
@click.option("--hoy", type=int, default=None, help="HOY column when reading multi-column --mrt-file.")
@click.option(
    "--rh",
    type=float,
    default=50.0,
    show_default=True,
    help="Fallback relative humidity [%] when CFD specific humidity 'w' is absent.",
)
@click.option(
    "--default-temp",
    type=float,
    default=25.0,
    show_default=True,
    help="Fallback air temperature [C] when CFD field 'T' is absent.",
)
@click.option(
    "--wind-height",
    type=float,
    default=1.1,
    show_default=True,
    help="Probe height [m] for log-law scaling to 10 m equivalent wind speed.",
)
@click.option(
    "--z0",
    type=float,
    default=0.1,
    show_default=True,
    help="Aerodynamic roughness length z0 [m] for 10 m scaling.",
)
@click.option(
    "--output-file",
    "-f",
    type=click.File("w"),
    default="-",
    show_default=True,
    help="Output SpatialUTCIResult JSON path (default: stdout).",
)
def compute_utci_cmd(
    probe_result_file: str,
    probe_id: str | None,
    mrt: float | None,
    mrt_file: str | None,
    hoy: int | None,
    rh: float,
    default_temp: float,
    wind_height: float,
    z0: float,
    output_file,
) -> None:
    """Compute spatial outdoor UTCI from a CFD ProbeResult JSON + MRT."""
    try:
        probe_res = _load_probe_result_json(probe_result_file, probe_id=probe_id)
        mrt_vals = _load_mrt_values(mrt, mrt_file, hoy=hoy)
        utci_res = compute_spatial_utci(
            probe_res,
            mrt_c=mrt_vals,
            relative_humidity_pct=rh,
            default_air_temp_c=default_temp,
            wind_height_m=wind_height,
            roughness_z0=z0,
        )
        output_file.write(json.dumps(utci_res.to_dict(), indent=2) + "\n")
    except Exception as exc:
        _logger.exception("UTCI calculation failed: %s", exc)
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@honeybee.command("compute-pmv")
@click.argument(
    "probe-result-file",
    type=click.Path(exists=True, file_okay=True, dir_okay=False, resolve_path=True),
)
@click.option("--probe-id", type=str, default=None, help="ProbeResult key inside SimulationResult.")
@click.option("--mrt", type=float, default=None, help="Uniform mean radiant temperature [C].")
@click.option(
    "--mrt-file",
    type=click.Path(exists=True, file_okay=True, dir_okay=False, resolve_path=True),
    default=None,
    help="Per-sensor MRT file (.json, .res, or .ill).",
)
@click.option("--hoy", type=int, default=None, help="HOY column when reading multi-column --mrt-file.")
@click.option(
    "--rh",
    type=float,
    default=50.0,
    show_default=True,
    help="Fallback relative humidity [%] when CFD specific humidity 'w' is absent.",
)
@click.option("--met", type=float, default=1.1, show_default=True, help="Metabolic rate [met].")
@click.option("--clo", type=float, default=0.7, show_default=True, help="Clothing insulation [clo].")
@click.option(
    "--default-temp",
    type=float,
    default=22.0,
    show_default=True,
    help="Fallback air temperature [C] when CFD field 'T' is absent.",
)
@click.option(
    "--output-file",
    "-f",
    type=click.File("w"),
    default="-",
    show_default=True,
    help="Output SpatialPMVResult JSON path (default: stdout).",
)
def compute_pmv_cmd(
    probe_result_file: str,
    probe_id: str | None,
    mrt: float | None,
    mrt_file: str | None,
    hoy: int | None,
    rh: float,
    met: float,
    clo: float,
    default_temp: float,
    output_file,
) -> None:
    """Compute indoor spatial PMV, PPD, and Draught Rate from a CFD ProbeResult JSON."""
    try:
        probe_res = _load_probe_result_json(probe_result_file, probe_id=probe_id)
        mrt_vals = _load_mrt_values(mrt, mrt_file, hoy=hoy)
        pmv_res = compute_spatial_pmv(
            probe_res,
            mrt_c=mrt_vals,
            rh_pct=rh,
            met=met,
            clo=clo,
            default_air_temp_c=default_temp,
        )
        output_file.write(json.dumps(pmv_res.to_dict(), indent=2) + "\n")
    except Exception as exc:
        _logger.exception("PMV calculation failed: %s", exc)
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)
