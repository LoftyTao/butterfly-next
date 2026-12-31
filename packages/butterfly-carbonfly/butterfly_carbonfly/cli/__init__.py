"""Click CLI for ``butterfly-carbonfly`` (registered as ``butterfly carbonfly``)."""
from __future__ import annotations

import inspect
import json
from pathlib import Path
import sys
from typing import Any
import warnings

import click

from butterfly_openfoam.dialect import get_dialect
from butterfly_openfoam.monitor import ExecutionMonitor
from butterfly_openfoam.tui import run_with_ui
from butterfly_openfoam.wsl import WSLConfig, written_time_directory

from ..comfort import evaluate_spatial_gagge, gagge_two_node, gagge_two_node_sleep
from ..convergence import audit_steady, audit_transient
from ..iaq import (
    CO2_UNITS,
    evaluate_co2_iaq,
    evaluate_probe_result_iaq,
    normalize_co2_unit,
)
from ..manikin import create_lod0_manikin
from ..physiology import (
    air_exchange_rate_maas1995,
    bsa_du_bois,
    co2_generation_rate,
    co2_mass_fraction_to_ppm,
    co2_ppm_to_mass_fraction,
    wind_pressure_en1991,
)
from ..properties import IAQ_STANDARDS, ManikinSpec
from ..writer import (
    MANIKIN_MESHES,
    NUMERICS,
    _audit_result,
    _case_checks,
    _resolve_numerics,
    check_carbonfly_solver,
    postprocess_carbonfly_case,
    run_carbonfly_case,
    write_carbonfly_case,
)


def _emit_json(payload: object, output_file: str | None) -> None:
    text = json.dumps(payload, indent=2)
    if output_file and output_file != "-":
        Path(output_file).write_text(text + "\n", encoding="utf-8")
    else:
        click.echo(text)


def _emit_error_json(exc: Exception, output_file: str | None) -> None:
    if output_file and output_file != "-":
        try:
            _emit_json(
                {"ok": False, "error": str(exc), "error_type": type(exc).__name__},
                output_file,
            )
        except Exception:
            pass


def _parse_scalar_or_seq(raw: str | None) -> float | list[float | None] | None:
    """Parse a CLI option as either a single float or a sequence of floats/nulls."""
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        return None
    candidate = Path(text)
    if candidate.is_file():
        text = candidate.read_text(encoding="utf-8").strip()
    if text.startswith("["):
        arr = json.loads(text)
        return [
            None
            if (v is None or (isinstance(v, str) and v.strip().lower() in ("none", "null", "nan", "")))
            else float(v)
            for v in arr
        ]
    if "," in text:
        return [
            None if tok.strip().lower() in ("none", "null", "nan", "") else float(tok.strip())
            for tok in text.split(",")
        ]
    if text.lower() in ("none", "null", "nan"):
        return None
    return float(text)


@click.group(
    name="carbonfly",
    help="Carbonfly indoor CO2 dispersion, multicomponent OpenFOAM v13 CFD, 7-standard IAQ, Gagge comfort, and manikin tools.",
)
def carbonfly() -> None:
    """Carbonfly indoor CO2 dispersion, radiation, IAQ, and Gagge comfort CLI."""
    pass


@carbonfly.command("check-solver")
@click.option("--distro", default="Ubuntu-24.04", show_default=True, help="WSL2 distro name.")
@click.option(
    "--bashrc",
    default="/opt/openfoam13/etc/bashrc",
    show_default=True,
    help="OpenFOAM bashrc path inside WSL2.",
)
@click.option("--output-file", "-f", default="-", show_default=True)
def check_solver_cmd(distro: str, bashrc: str, output_file: str) -> None:
    """Verify WSL2 OpenFOAM v13 ``foamRun`` and ``libmulticomponentFluid.so`` availability."""
    try:
        cfg = WSLConfig(distro=distro, openfoam_bashrc=bashrc)
        _emit_json(check_carbonfly_solver(cfg), output_file)
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@carbonfly.command("write")
@click.argument("model_file", type=click.Path(exists=True, dir_okay=False, resolve_path=True))
@click.option(
    "--case-dir",
    "-o",
    required=True,
    type=click.Path(file_okay=False, resolve_path=True),
    help="Target Carbonfly OpenFOAM v13 case directory.",
)
@click.option(
    "--dialect",
    default="foundation_v13",
    show_default=True,
    help="OpenFOAM dialect.",
)
@click.option("--write-mesh/--no-write-mesh", default=True, show_default=True)
@click.option("--manikin-mesh", type=click.Choice(MANIKIN_MESHES), default="model", show_default=True,
              help="Fine raises snappyHexMesh body and mouth levels to at least (5 7) and (6 8).")
@click.option("--steady-iterations", type=click.IntRange(min=1),
              help="Override the steady iteration limit without editing the source model.")
@click.option(
    "--numerics", type=click.Choice(NUMERICS), default="default", show_default=True,
    help="Use steady-staged for rooms with exhalation, steady-staged-co2 to retain first-order "
         "enthalpy transport, or steady-excess for simple source-free ventilation. "
         "Use transient-robust for breathing with OF13 velocity limiting, a smooth "
         "epsilon wall function and strict per-step checks. Reserve transient-excess for a "
         "uniform, unfiltered recirculation loop without a CO2 source. "
         "These profiles require the optional Carbonfly library. Default uses transient-v13 "
         "for compatible OF13 transients and standard for other OF13 multicomponent cases. "
         "Use transient-damped to test stronger equation relaxation.",
)
@click.option("--output-file", "-f", default="-", show_default=True)
def write_cmd(
    model_file: str,
    case_dir: str,
    dialect: str,
    write_mesh: bool,
    manikin_mesh: str,
    steady_iterations: int | None,
    numerics: str,
    output_file: str,
) -> None:
    """Translate a Butterfly .bfjson Model into a runnable OpenFOAM v13 Carbonfly case."""
    try:
        from butterfly.model import Model

        model = Model.from_bfjson(model_file)
        cf = model.properties.carbonfly
        if steady_iterations is not None:
            if cf.simulation_mode != "steady":
                raise ValueError("--steady-iterations requires a steady model")
            cf.end_time = steady_iterations
        numerics = _resolve_numerics(numerics, cf, get_dialect(dialect))
        out = write_carbonfly_case(
            model, case_dir, dialect=dialect, write_mesh_files=write_mesh, numerics=numerics,
            manikin_mesh=manikin_mesh,
        )
        _emit_json(
            {
                "case_dir": str(out),
                "model": model.identifier,
                "solver_mode": cf.solver_mode,
                "simulation_mode": cf.simulation_mode,
                "numerics": numerics,
                "manikin_mesh": manikin_mesh,
            },
            output_file,
        )
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@carbonfly.command("check-convergence")
@click.argument("log_file", type=click.File("r", encoding="utf-8", errors="replace"))
@click.option("--steady", is_flag=True, help="Check the final steady iteration and PIMPLE stop.")
@click.option("--end-time", type=click.FloatRange(min=0, min_open=True))
@click.option("--output-file", "-f", default="-", show_default=True)
def check_convergence_cmd(log_file, steady: bool, end_time: float | None, output_file: str) -> None:
    """Audit an OF13 RNGkEpsilon/P1 log against 1e-5."""
    if steady == (end_time is not None):
        raise click.UsageError("Specify --steady or --end-time SECONDS, exclusively.")
    report = audit_steady(log_file) if steady else audit_transient(log_file, end_time)
    _emit_json(report, output_file)
    if not report["ok"]:
        raise click.exceptions.Exit(1)


@carbonfly.command("run")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False, resolve_path=True))
@click.option("--mesh/--no-mesh", "run_mesh", default=False, show_default=True)
@click.option(
    "--mesh-backend",
    type=click.Choice(["blockMesh", "snappyHexMesh"]),
    default="blockMesh",
    show_default=True,
)
@click.option("--n-processors", "-n", type=int, default=1, show_default=True)
@click.option("--distro", default="Ubuntu-24.04", show_default=True)
@click.option("--stage/--no-stage", default=True, show_default=True)
@click.option(
    "--ui",
    type=click.Choice(["auto", "tui", "cli", "silent"]),
    default="auto",
    show_default=True,
    help="Progress UI mode (auto, tui, cli, silent).",
)
@click.option("--output-file", "-f", default="-", show_default=True)
def run_cmd(
    case_dir: str,
    run_mesh: bool,
    mesh_backend: str,
    n_processors: int,
    distro: str,
    stage: bool,
    ui: str,
    output_file: str,
) -> None:
    """Run the written Carbonfly case in WSL2 and report final residuals."""
    try:
        cfg = WSLConfig(distro=distro, stage_to_linux=stage)
        monitor = ExecutionMonitor(
            case_dir=case_dir,
            solver_label="Carbonfly",
            dialect="foundation_v13",
            distro=distro,
            stage_to_linux=stage,
            n_processors=n_processors,
        )
        call_kwargs: dict[str, Any] = {
            "run_mesh": run_mesh,
            "mesh_backend": mesh_backend,
            "n_processors": n_processors,
            "config": cfg,
            "check": False,
        }
        try:
            sig = inspect.signature(run_carbonfly_case)
            if "monitor" in sig.parameters or any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
            ):
                call_kwargs["monitor"] = monitor
        except (TypeError, ValueError):
            pass

        res, residuals = run_with_ui(
            monitor,
            ui,
            lambda: run_carbonfly_case(case_dir, **call_kwargs),
            output_file=output_file,
        )
        early_stopped = bool(getattr(res, "early_stopped", False) or monitor.early_stopped)
        stage_stopped = bool(getattr(res, "stage_stopped", False) or monitor.stage_stopped)
        stopped_stage = getattr(res, "stopped_after_stage", None) or monitor.stopped_after_stage
        payload: dict[str, Any] = {
            "ok": res.ok,
            "returncode": res.returncode,
            "duration_seconds": round(res.duration_seconds, 3),
            "final_residuals": {k: v[-1] for k, v in residuals.items() if v},
            "iterations": {k: len(v) for k, v in residuals.items()},
            "early_stopped": early_stopped,
            "stage_stopped": stage_stopped,
        }
        stages, transient_end = _case_checks(Path(case_dir), include_reports=True)
        if not stage_stopped and not early_stopped and (stages or transient_end is not None):
            audit = _audit_result(res, transient_end)
            payload["steady_convergence" if stages else "transient_convergence"] = audit
            if not audit["ok"] and transient_end is not None and res.ok:
                # The native default reports convergence without discarding a completed run.
                payload["warning"] = "Transient convergence was not verified at every step. See transient_convergence."
            elif not audit["ok"] and audit["ended"]:
                payload["ok"] = False
                if transient_end is not None:
                    payload["error"] = "Check transient_convergence for failed steps or a missed endTime."
                elif audit["phase"] == "warmup":
                    payload["error"] = "Warm-up ended without a refinement. Check the iteration limit and the 1e-4 stop."
                else:
                    payload["error"] = "The steady solve ended before verified 1e-5 convergence."
        if res.ok and not stage_stopped:
            payload["result_time"] = written_time_directory(case_dir, getattr(res, "stdout", ""))
        if early_stopped and monitor.early_stop_time is not None:
            payload["early_stop_time"] = monitor.early_stop_time
        if stage_stopped and stopped_stage:
            payload["stopped_after_stage"] = stopped_stage
        if monitor.abort_requested or getattr(res, "aborted", False):
            payload["aborted"] = True
        if not payload["ok"]:
            combined = (res.stdout or "") + ("\n" + res.stderr if res.stderr else "")
            payload["output_tail"] = "\n".join(combined.splitlines()[-25:])
        _emit_json(payload, output_file)
        if not payload["ok"]:
            sys.exit(res.returncode or 1)
    except SystemExit:
        raise
    except Exception as exc:
        _emit_error_json(exc, output_file)
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@carbonfly.command("postprocess")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False, resolve_path=True))
@click.option(
    "--points-json",
    required=True,
    help="JSON array of [x, y, z] probe points or path to a JSON file containing them.",
)
@click.option(
    "--fields",
    default="CO2,T,U",
    show_default=True,
    help="Comma-separated OpenFOAM fields to sample.",
)
@click.option(
    "--standard",
    type=click.Choice(list(IAQ_STANDARDS)),
    default="EN",
    show_default=True,
)
@click.option("--outdoor-co2", type=float, default=400.0, show_default=True)
@click.option("--mass-fraction/--ppm", "mass_fraction", default=True, show_default=True)
@click.option(
    "--co2-unit",
    type=click.Choice(list(CO2_UNITS), case_sensitive=False),
    default=None,
    help="Explicit CO2 field unit: mass_fraction, volume_fraction, or ppm (overrides --mass-fraction/--ppm).",
)
@click.option("--comfort/--no-comfort", default=False, show_default=True)
@click.option("--rh", type=float, default=50.0, show_default=True)
@click.option("--met", type=float, default=1.2, show_default=True)
@click.option("--clo", type=float, default=0.5, show_default=True)
@click.option("--distro", default="Ubuntu-24.04", show_default=True)
@click.option("--output-file", "-f", default="-", show_default=True)
def postprocess_cmd(
    case_dir: str,
    points_json: str,
    fields: str,
    standard: str,
    outdoor_co2: float,
    mass_fraction: bool,
    co2_unit: str | None,
    comfort: bool,
    rh: float,
    met: float,
    clo: float,
    distro: str,
    output_file: str,
) -> None:
    """Sample solved Carbonfly fields via ``foamPostProcess`` with IAQ and optional Gagge comfort."""
    try:
        pt_path = Path(points_json)
        pts = json.loads(pt_path.read_text(encoding="utf-8")) if pt_path.is_file() else json.loads(points_json)
        field_list = [f.strip() for f in fields.split(",") if f.strip()]
        cfg = WSLConfig(distro=distro)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            out = postprocess_carbonfly_case(
                case_dir,
                pts,
                fields=field_list,
                mass_fraction_to_ppm=mass_fraction,
                co2_unit=co2_unit,
                iaq_standard=standard,
                outdoor_co2_ppm=outdoor_co2,
                evaluate_comfort=comfort,
                rh=rh,
                met=met,
                clo=clo,
                config=cfg,
            )
        payload = {
            "probe_result": out["probe_result"].to_dict(),
            "co2_ppm": out["co2_ppm"],
            "co2_unit": out["co2_unit"],
            "iaq": out["iaq"].to_dict() if out["iaq"] is not None else None,
            "comfort": out["comfort"],
            "warnings": out["warnings"],
        }
        _emit_json(payload, output_file)
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@carbonfly.command("iaq")
@click.option(
    "--co2",
    required=True,
    help="Comma-separated CO2 ppm values (or 'null'/'nan' for missing) or JSON array.",
)
@click.option(
    "--standard",
    type=click.Choice(list(IAQ_STANDARDS)),
    default="EN",
    show_default=True,
)
@click.option("--outdoor-co2", type=float, default=400.0, show_default=True)
@click.option("--identifier", default="carbonfly_iaq", show_default=True)
@click.option("--output-file", "-f", default="-", show_default=True)
def iaq_cmd(
    co2: str,
    standard: str,
    outdoor_co2: float,
    identifier: str,
    output_file: str,
) -> None:
    """Evaluate CO2-based Indoor Air Quality under any of the 7 international standards."""
    try:
        raw = co2.strip()
        if raw.startswith("["):
            vals = json.loads(raw)
        else:
            vals = [
                None if tok.strip().lower() in ("none", "null", "nan", "") else float(tok.strip())
                for tok in raw.split(",")
            ]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            res = evaluate_co2_iaq(
                vals,
                standard=standard,
                outdoor_co2_ppm=outdoor_co2,
                identifier=identifier,
            )
        _emit_json(res.to_dict(), output_file)
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@carbonfly.command("comfort")
@click.option("--tdb", type=float, required=True, help="Dry-bulb air temperature [C].")
@click.option("--tr", type=float, default=None, help="Mean radiant temperature [C] (defaults to tdb).")
@click.option("--v", type=float, default=0.1, show_default=True, help="Air speed [m/s].")
@click.option("--rh", type=float, default=50.0, show_default=True, help="Relative humidity [%].")
@click.option("--met", type=float, default=1.2, show_default=True)
@click.option("--clo", type=float, default=0.5, show_default=True)
@click.option(
    "--position",
    type=click.Choice(["sitting", "standing", "sleeping"]),
    default="sitting",
    show_default=True,
)
@click.option("--quilt-cm", type=float, default=None, help="Quilt thickness [cm] (enables sleep model).")
@click.option("--output-file", "-f", default="-", show_default=True)
def comfort_cmd(
    tdb: float,
    tr: float | None,
    v: float,
    rh: float,
    met: float,
    clo: float,
    position: str,
    quilt_cm: float | None,
    output_file: str,
) -> None:
    """Compute Gagge two-node thermal comfort (awake or Yan 2022 sleep model)."""
    try:
        tr_eff = tdb if tr is None else tr
        if position == "sleeping" or quilt_cm is not None:
            res = gagge_two_node_sleep(
                tdb=tdb,
                tr=tr_eff,
                v=v,
                rh=rh,
                thickness_quilt=1.76 if quilt_cm is None else quilt_cm,
                clo=clo,
            )
            mode = "sleep"
        else:
            res = gagge_two_node(
                tdb=tdb,
                tr=tr_eff,
                v=v,
                rh=rh,
                met=met,
                clo=clo,
                position=position,
            )
            mode = "awake"
        _emit_json({"mode": mode, "result": res}, output_file)
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@carbonfly.command("physiology")
@click.option("--age", type=float, default=30.0, show_default=True)
@click.option("--met", type=float, default=1.2, show_default=True)
@click.option("--gender", default=None, help="male, female, or omit for average.")
@click.option("--breathing-rate", type=float, default=7.2, show_default=True, help="L/min.")
@click.option("--height-cm", type=float, default=175.0, show_default=True)
@click.option("--weight-kg", type=float, default=70.0, show_default=True)
@click.option("--output-file", "-f", default="-", show_default=True)
def physiology_cmd(
    age: float,
    met: float,
    gender: str | None,
    breathing_rate: float,
    height_cm: float,
    weight_kg: float,
    output_file: str,
) -> None:
    """Compute Du Bois BSA, Persily & De Jonge CO2 generation, and mass fraction conversion."""
    try:
        bsa = bsa_du_bois(height_cm, weight_kg)
        co2_info = co2_generation_rate(
            age=age,
            met=met,
            gender=gender,
            breathing_flow_rate_l_min=breathing_rate,
        )
        exhale_y = co2_ppm_to_mass_fraction(co2_info["exhale_co2_ppm"])
        payload = {
            "bsa_m2": round(bsa, 6),
            "co2": co2_info,
            "exhale_co2_mass_fraction": exhale_y,
            "roundtrip_ppm": round(co2_mass_fraction_to_ppm(exhale_y), 3),
        }
        _emit_json(payload, output_file)
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@carbonfly.command("manikin")
@click.option("--identifier", default="manikin_1", show_default=True)
@click.option("--x", type=float, default=0.0, show_default=True)
@click.option("--y", type=float, default=0.0, show_default=True)
@click.option("--z", type=float, default=0.0, show_default=True)
@click.option("--width", type=float, default=0.4, show_default=True)
@click.option("--height", type=float, default=1.7, show_default=True)
@click.option("--stv-height", type=float, default=0.17, show_default=True)
@click.option(
    "--activity",
    type=click.Choice(["light", "medium", "heavy"]),
    default="light",
    show_default=True,
)
@click.option("--breathing-rate", type=float, default=7.2, show_default=True)
@click.option("--mouth-scaling", type=float, default=4.0, show_default=True)
@click.option("--angle-deg", type=float, default=0.0, show_default=True)
@click.option("--output-file", "-f", default="-", show_default=True)
def manikin_cmd(
    identifier: str,
    x: float,
    y: float,
    z: float,
    width: float,
    height: float,
    stv_height: float,
    activity: str,
    breathing_rate: float,
    mouth_scaling: float,
    angle_deg: float,
    output_file: str,
) -> None:
    """Generate a CAD-agnostic LOD0 manikin specification and report geometry & flow metrics."""
    try:
        spec = ManikinSpec(
            identifier=identifier,
            base_point=(x, y, z),
            width=width,
            height=height,
            stv_height=stv_height,
            activity=activity,
            breathing_flow_rate_l_min=breathing_rate,
            mouth_scaling=mouth_scaling,
            angle_deg=angle_deg,
        )
        res = create_lod0_manikin(spec)
        _emit_json(res.to_dict(), output_file)
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@carbonfly.command("evaluate-probe")
@click.argument("probe_file", type=click.Path(exists=True, dir_okay=False, resolve_path=True))
@click.option(
    "--standard",
    type=click.Choice(list(IAQ_STANDARDS), case_sensitive=False),
    default="EN",
    show_default=True,
    help="CO2 IAQ standard (EN, LEHB, SS, HK, UBA, DOSH, NBR).",
)
@click.option("--outdoor-co2", type=float, default=400.0, show_default=True, help="Outdoor CO2 baseline [ppm].")
@click.option("--field", default="CO2", show_default=True, help="ProbeResult CO2 field name.")
@click.option(
    "--mass-fraction/--volume-fraction",
    "mass_fraction",
    default=True,
    show_default=True,
    help="Legacy toggle: --mass-fraction uses mass_fraction; --volume-fraction preserves legacy ppm semantics (use --co2-unit volume_fraction for mole/volume fraction [0, 1]).",
)
@click.option(
    "--co2-unit",
    type=click.Choice(list(CO2_UNITS), case_sensitive=False),
    default=None,
    help="Explicit CO2 field unit: mass_fraction, volume_fraction, or ppm (overrides --mass-fraction/--volume-fraction).",
)
@click.option("--mrt", type=str, default=None, help="Optional MRT [C] as float or comma-separated floats.")
@click.option("--rh", type=str, default="50.0", show_default=True, help="Relative humidity [%] as float or comma-separated floats.")
@click.option("--met", type=float, default=1.2, show_default=True, help="Metabolic rate [met].")
@click.option("--clo", type=float, default=0.5, show_default=True, help="Clothing insulation [clo].")
@click.option(
    "--position",
    type=click.Choice(["sitting", "standing", "sleeping"], case_sensitive=False),
    default="sitting",
    show_default=True,
)
@click.option("--quilt-cm", type=float, default=None, help="Optional quilt thickness [cm] (enables sleep model).")
@click.option(
    "--output-file",
    "-f",
    default=None,
    type=str,
    help="Optional JSON output file path (compact JSON is always echoed to stdout).",
)
def evaluate_probe_cmd(
    probe_file: str,
    standard: str,
    outdoor_co2: float,
    field: str,
    mass_fraction: bool,
    co2_unit: str | None,
    mrt: str | None,
    rh: str,
    met: float,
    clo: float,
    position: str,
    quilt_cm: float | None,
    output_file: str | None,
) -> None:
    """Batch-evaluate 7-standard CO2 IAQ and Gagge two-node comfort from a ProbeResult JSON in one call."""
    try:
        from butterfly.result import ProbeResult

        raw = json.loads(Path(probe_file).read_text(encoding="utf-8"))
        if isinstance(raw, dict) and raw.get("type") == "ProbeResult":
            probe_obj: Any = ProbeResult.from_dict(raw)
        elif isinstance(raw, dict) and isinstance(raw.get("probe_result"), dict):
            probe_obj = ProbeResult.from_dict(raw["probe_result"])
        elif isinstance(raw, dict) and isinstance(raw.get("probe_results"), dict) and raw["probe_results"]:
            first_key = sorted(raw["probe_results"].keys())[0]
            probe_obj = ProbeResult.from_dict(raw["probe_results"][first_key])
        elif isinstance(raw, dict) and "points" in raw and "fields" in raw:
            probe_obj = raw
        else:
            raise ValueError(f"JSON file does not contain a valid ProbeResult: {probe_file}")

        fields = probe_obj.fields if hasattr(probe_obj, "fields") else probe_obj.get("fields", {})
        ident = (
            probe_obj.identifier
            if hasattr(probe_obj, "identifier")
            else str(probe_obj.get("identifier", "probe"))
        )
        n_points = (
            len(probe_obj.points)
            if hasattr(probe_obj, "points")
            else len(probe_obj.get("points", []))
        )

        std_norm = standard.strip().upper()
        pos_norm = position.strip().lower()
        resolved_unit = normalize_co2_unit(co2_unit, mass_fraction_input=mass_fraction)
        mrt_val = _parse_scalar_or_seq(mrt)
        rh_parsed = _parse_scalar_or_seq(rh)
        rh_val: float | list[float | None] = 50.0 if rh_parsed is None else rh_parsed

        iaq_payload: dict[str, Any] | None = None
        if field in fields:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                iaq_res = evaluate_probe_result_iaq(
                    probe_obj,
                    standard=std_norm,
                    outdoor_co2_ppm=outdoor_co2,
                    field=field,
                    co2_unit=resolved_unit,
                    identifier=ident,
                )
            iaq_payload = iaq_res.to_dict()

        comfort_payload: dict[str, Any] | None = None
        if "T" in fields:
            comfort_payload = evaluate_spatial_gagge(
                probe_obj,
                mrt_c=mrt_val,
                rh=rh_val,
                met=met,
                clo=clo,
                position=pos_norm,
                quilt_thickness_cm=quilt_cm,
                identifier=ident,
            )

        payload: dict[str, Any] = {
            "identifier": ident,
            "n_points": n_points,
            "co2_unit": resolved_unit,
            "iaq": iaq_payload,
            "comfort": comfort_payload,
        }
        compact = json.dumps(payload, separators=(",", ":"))
        if output_file and output_file != "-":
            out_path = Path(output_file)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(compact + "\n", encoding="utf-8")
        click.echo(compact)
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)
