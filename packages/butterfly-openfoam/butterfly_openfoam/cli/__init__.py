"""Click CLI for ``butterfly-openfoam`` (also registered as ``butterfly openfoam``)."""
from __future__ import annotations

import json
from pathlib import Path
import sys

import click

from ..dialect import SUPPORTED_DIALECTS
from ..meshing import run_check_mesh, run_meshing
from ..monitor import ExecutionMonitor
from ..multiregion import (
    parse_region_solvers,
    run_multiregion_case,
    write_multiregion_case,
)
from ..polymesh import read_poly_mesh
from ..postprocess import result_context, run_post_process, serialize_post_process_results
from ..tui import run_with_ui
from ..writer import run_solver, write_openfoam_case
from ..wsl import WSLConfig, convergence_iterations, detect_environment, written_time_directory


def _emit_json(
    payload: object,
    output_file: str | None,
    *,
    compact: bool = False,
    allow_nan: bool = True,
) -> None:
    if compact:
        text = json.dumps(
            payload, separators=(",", ":"), ensure_ascii=False, allow_nan=allow_nan
        )
    else:
        text = json.dumps(
            payload, indent=2, ensure_ascii=False, allow_nan=allow_nan
        )
    if output_file and output_file != "-":
        out_path = Path(output_file)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text + "\n", encoding="utf-8")
    else:
        try:
            click.echo(text)
        except UnicodeEncodeError:
            if compact:
                click.echo(
                    json.dumps(
                        payload,
                        separators=(",", ":"),
                        ensure_ascii=True,
                        allow_nan=allow_nan,
                    )
                )
            else:
                click.echo(
                    json.dumps(
                        payload, indent=2, ensure_ascii=True, allow_nan=allow_nan
                    )
                )


def _parse_csv_list(value: str | None) -> list[str] | None:
    if not value:
        return None
    items = [part.strip() for part in value.split(",") if part.strip()]
    return items or None


def _parse_vec3(value: str, option_name: str) -> tuple[float, float, float]:
    raw_parts = value.split(",") if "," in value else value.split()
    parts = [p.strip() for p in raw_parts if p.strip()]
    if len(parts) != 3:
        raise click.BadParameter(
            f"{option_name} must contain exactly 3 numbers formatted as 'x,y,z' (got {value!r})."
        )
    try:
        return (float(parts[0]), float(parts[1]), float(parts[2]))
    except ValueError as exc:
        raise click.BadParameter(
            f"{option_name} contains non-numeric coordinates: {value!r}."
        ) from exc


@click.group(name="openfoam", help="OpenFOAM Foundation v13 & ESI case writer, mesher, solver, and post-processor.")
def openfoam() -> None:
    """OpenFOAM v13 / ESI case generation, meshing, solving, and post-processing CLI."""
    pass


def _workflow_options(func):
    for option in (
        click.argument("request", type=click.Path(exists=True, dir_okay=False, path_type=Path)),
        click.option("--output-dir", "-o", required=True, type=click.Path(file_okay=False, path_type=Path)),
        click.option("--distro", default="Ubuntu-24.04"),
        click.option("--timeout", type=click.FloatRange(min=0., min_open=True),
                     help="Wall-clock limit per WSL command in seconds. Native solves have no default limit."),
        click.option("--ui", type=click.Choice(["auto", "tui", "cli", "silent"]), default="auto"),
        click.option("--output-file", "-f", default="-"),
    ):
        func = option(func)
    return func


def _emit_error_json(exc: Exception, output_file: str | None) -> None:
    """Persist structured error details when invoked with --output-file (e.g. TUI console)."""
    if output_file and output_file != "-":
        try:
            _emit_json(
                {
                    "ok": False,
                    "error": str(exc),
                    "error_type": type(exc).__name__,
                },
                output_file,
            )
        except Exception:
            pass


def _execute(worker, request, output_dir, distro, ui, output_file, action="solve", timeout=None):
    from ..workflow import execute_workflow
    try:
        data = execute_workflow(worker, request, output_dir, action, distro, ui, output_file,
                                timeout=timeout)
        _emit_json(data, output_file)
    except Exception as exc:
        _emit_error_json(exc, output_file)
        raise click.ClickException(str(exc)) from exc


@openfoam.command("solve-model")
@_workflow_options
@click.option("--action", type=click.Choice(["write", "prepare", "solve"]), default="solve")
def solve_model_cmd(**args):
    """Prepare or run an isothermal incompressible BFJSON model."""
    from ..workflow import solve_model
    _execute(solve_model, **args)


@openfoam.command("solve-ham")
@_workflow_options
@click.option("--action", type=click.Choice(["write", "prepare", "solve"]), default="solve")
def solve_ham_cmd(**args):
    """Build and solve a coupled Butterfly UMCF region model on Foundation 13."""
    from butterfly_umcf.ham import run_ham
    _execute(run_ham, **args)


@openfoam.command("run-case")
@_workflow_options
@click.option("--action", type=click.Choice(["write", "prepare", "solve"]), default="solve")
def run_case_cmd(**args):
    """Apply a JSON preparation plan to a private copy of a trusted native case."""
    from ..workflow import run_case
    _execute(run_case, **args)


@openfoam.command("probe-series")
@_workflow_options
def probe_series_cmd(**args):
    """Sample a ProbeCloud at written solution times in a JSON request."""
    from ..workflow import sample_series
    _execute(sample_series, **args)


@openfoam.command("check-env")
@click.option("--distro", default="Ubuntu-24.04", show_default=True, help="WSL2 distribution name.")
@click.option(
    "--bashrc",
    default="/opt/openfoam13/etc/bashrc",
    show_default=True,
    help="OpenFOAM bashrc path inside WSL2.",
)
@click.option("--output-file", "-f", default="-", show_default=True, help="Output JSON path or '-' for stdout.")
def check_env_cmd(distro: str, bashrc: str, output_file: str) -> None:
    """Detect WSL2 OpenFOAM version, dialect, CPU count, and UMCF libraries."""
    try:
        cfg = WSLConfig(distro=distro, openfoam_bashrc=bashrc)
        info = detect_environment(cfg)
        _emit_json(info.to_dict(), output_file)
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@openfoam.command("write")
@click.argument("model_file", type=click.Path(exists=True, dir_okay=False, resolve_path=True))
@click.option(
    "--case-dir",
    "-o",
    required=True,
    type=click.Path(file_okay=False, resolve_path=True),
    help="Target OpenFOAM case directory.",
)
@click.option(
    "--dialect",
    type=click.Choice(SUPPORTED_DIALECTS),
    default=None,
    help="OpenFOAM dialect override (defaults to model setting or foundation_v13).",
)
def write_cmd(model_file: str, case_dir: str, dialect: str | None) -> None:
    """Translate a Butterfly .bfjson Model into a complete OpenFOAM case."""
    try:
        from butterfly.model import Model

        model = Model.from_bfjson(model_file)
        out = write_openfoam_case(model, case_dir, dialect=dialect)
        _emit_json({"case_dir": str(out), "model": model.identifier}, "-")
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@openfoam.command("mesh")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False, resolve_path=True))
@click.option(
    "--backend",
    type=click.Choice(["blockMesh", "snappyHexMesh", "cfMesh"]),
    default="snappyHexMesh",
    show_default=True,
)
@click.option("--n-processors", "-n", type=int, default=1, show_default=True)
@click.option("--dialect", type=click.Choice(SUPPORTED_DIALECTS), default="foundation_v13", show_default=True)
@click.option("--distro", default="Ubuntu-24.04", show_default=True)
@click.option("--stage/--no-stage", default=True, show_default=True, help="Stage case to native Linux ext4.")
@click.option(
    "--ui",
    type=click.Choice(["auto", "tui", "cli", "silent"]),
    default="auto",
    show_default=True,
    help="Progress UI mode (auto, tui, cli, silent).",
)
@click.option("--output-file", "-f", default="-", show_default=True)
def mesh_cmd(
    case_dir: str,
    backend: str,
    n_processors: int,
    dialect: str,
    distro: str,
    stage: bool,
    ui: str,
    output_file: str,
) -> None:
    """Run OpenFOAM meshing pipeline and checkMesh in WSL2."""
    try:
        cfg = WSLConfig(distro=distro, stage_to_linux=stage)
        monitor = ExecutionMonitor(
            case_dir=case_dir,
            solver_label=f"Mesh ({backend})",
            dialect=dialect,
            distro=distro,
            stage_to_linux=stage,
            n_processors=n_processors,
        )
        report = run_with_ui(
            monitor,
            ui,
            lambda: run_meshing(
                case_dir,
                backend=backend,
                n_processors=n_processors,
                dialect=dialect,
                config=cfg,
                return_core_report=True,
                monitor=monitor,
            ),
            output_file=output_file,
        )
        payload = report.to_dict()
        payload["early_stopped"] = False
        payload["stage_stopped"] = bool(monitor.stage_stopped)
        if monitor.stage_stopped and monitor.stopped_after_stage:
            payload["stopped_after_stage"] = monitor.stopped_after_stage
        _emit_json(payload, output_file)
        if monitor.abort_requested:
            sys.exit(130)
    except SystemExit:
        raise
    except Exception as exc:
        _emit_error_json(exc, output_file)
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@openfoam.command("run")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False, resolve_path=True))
@click.option("--solver", default="incompressibleFluid", show_default=True)
@click.option("--steady/--transient", default=True, show_default=True)
@click.option("--buoyant", is_flag=True, default=False)
@click.option("--n-processors", "-n", type=int, default=1, show_default=True)
@click.option("--potential-init", is_flag=True, default=False)
@click.option("--dialect", type=click.Choice(SUPPORTED_DIALECTS), default="foundation_v13", show_default=True)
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
    solver: str,
    steady: bool,
    buoyant: bool,
    n_processors: int,
    potential_init: bool,
    dialect: str,
    distro: str,
    stage: bool,
    ui: str,
    output_file: str,
) -> None:
    """Run OpenFOAM solver inside WSL2 and output final residuals."""
    try:
        cfg = WSLConfig(distro=distro, stage_to_linux=stage)
        monitor = ExecutionMonitor(
            case_dir=case_dir,
            solver_label=solver,
            dialect=dialect,
            distro=distro,
            stage_to_linux=stage,
            n_processors=n_processors,
        )
        res, residuals = run_with_ui(
            monitor,
            ui,
            lambda: run_solver(
                case_dir,
                solver=solver,
                steady=steady,
                buoyant=buoyant,
                n_processors=n_processors,
                init_with_potential_foam=potential_init,
                dialect=dialect,
                config=cfg,
                monitor=monitor,
            ),
            output_file=output_file,
        )
        early_stopped = bool(res.early_stopped or monitor.early_stopped)
        stage_stopped = bool(res.stage_stopped or monitor.stage_stopped)
        stopped_stage = res.stopped_after_stage or monitor.stopped_after_stage
        payload: dict[str, object] = {
            "ok": res.ok,
            "returncode": res.returncode,
            "duration_seconds": round(res.duration_seconds, 3),
            "final_residuals": {k: v[-1] for k, v in residuals.items() if v},
            "iterations": {k: len(v) for k, v in residuals.items()},
            "early_stopped": early_stopped,
            "stage_stopped": stage_stopped,
        }
        if res.ok and not stage_stopped:
            payload["result_time"] = written_time_directory(case_dir, res.stdout)
        if steady and res.ok and not (stage_stopped or early_stopped):
            payload["convergence_iterations"] = convergence_iterations(res.stdout)
        if early_stopped and monitor.early_stop_time is not None:
            payload["early_stop_time"] = monitor.early_stop_time
        if stage_stopped and stopped_stage:
            payload["stopped_after_stage"] = stopped_stage
        if monitor.abort_requested or res.aborted:
            payload["aborted"] = True
        _emit_json(payload, output_file)
        if not res.ok:
            sys.exit(res.returncode or 1)
    except SystemExit:
        raise
    except Exception as exc:
        _emit_error_json(exc, output_file)
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@openfoam.command("postprocess")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False, resolve_path=True))
@click.option(
    "--model-file",
    "-m",
    required=True,
    type=click.Path(exists=True, dir_okay=False, resolve_path=True),
    help="Butterfly .bfjson model defining post_process probe/surface queries.",
)
@click.option("--time", "time_step", default=None, help="Specific time directory (defaults to latestTime).")
@click.option("--region", default=None, help="Multi-region mesh name.")
@click.option("--dialect", type=click.Choice(SUPPORTED_DIALECTS), default="foundation_v13", show_default=True)
@click.option("--distro", default="Ubuntu-24.04", show_default=True)
@click.option("--stage/--no-stage", default=True, show_default=True)
@click.option("--output-file", "-f", default="-", show_default=True)
def postprocess_cmd(
    case_dir: str,
    model_file: str,
    time_step: str | None,
    region: str | None,
    dialect: str,
    distro: str,
    stage: bool,
    output_file: str,
) -> None:
    """Run decoupled foamPostProcess sampling for probes, planes, and streamlines."""
    try:
        from butterfly.model import Model

        model = Model.from_bfjson(model_file)
        cfg = WSLConfig(distro=distro, stage_to_linux=stage)
        results = run_post_process(
            model,
            case_dir,
            time=time_step,
            region=region,
            dialect=dialect,
            config=cfg,
            return_core_result=True,
        )
        summary = serialize_post_process_results(results)
        if not region:
            context = result_context(model)
            if context:
                summary["context"] = context
        _emit_json(summary, output_file, allow_nan=False)
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@openfoam.command("write-multiregion")
@click.argument("model_file", type=click.Path(exists=True, dir_okay=False, resolve_path=True))
@click.option(
    "--case-dir",
    "-o",
    required=True,
    type=click.Path(file_okay=False, resolve_path=True),
    help="Target OpenFOAM multi-region case directory.",
)
@click.option(
    "--dialect",
    type=click.Choice(SUPPORTED_DIALECTS),
    default="foundation_v13",
    show_default=True,
    help="OpenFOAM dialect.",
)
@click.option("--mesh-files/--no-mesh-files", default=True, show_default=True)
def write_multiregion_cmd(
    model_file: str,
    case_dir: str,
    dialect: str,
    mesh_files: bool,
) -> None:
    """Translate a multi-region Butterfly .bfjson or JSON model into a foamMultiRun case."""
    try:
        model: object
        raw_data = json.loads(Path(model_file).read_text(encoding="utf-8"))
        try:
            from butterfly.model import Model

            if isinstance(raw_data, dict) and raw_data.get("type") == "Model":
                model = Model.from_bfjson(model_file)
            else:
                model = raw_data
        except Exception:
            model = raw_data

        out = write_multiregion_case(
            model,
            case_dir,
            dialect=dialect,
            write_mesh_files=mesh_files,
        )
        regions = parse_region_solvers(out)
        model_id = getattr(model, "identifier", None) or (
            model.get("identifier") if isinstance(model, dict) else Path(model_file).stem
        )
        _emit_json(
            {
                "case_dir": str(out),
                "model": str(model_id),
                "regions": list(regions.keys()),
                "region_solvers": regions,
            },
            "-",
        )
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@openfoam.command("run-multiregion")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False, resolve_path=True))
@click.option(
    "--run-mesh/--no-mesh",
    default=True,
    show_default=True,
    help="Run blockMesh, createZones, splitMeshRegions, and per-region checkMesh before foamMultiRun.",
)
@click.option("--n-processors", "-n", type=int, default=1, show_default=True)
@click.option("--dialect", type=click.Choice(SUPPORTED_DIALECTS), default="foundation_v13", show_default=True)
@click.option("--distro", default="Ubuntu-24.04", show_default=True)
@click.option("--stage/--no-stage", default=True, show_default=True, help="Stage case to native Linux ext4.")
@click.option(
    "--ui",
    type=click.Choice(["auto", "tui", "cli", "silent"]),
    default="auto",
    show_default=True,
    help="Progress UI mode (auto, tui, cli, silent).",
)
@click.option("--output-file", "-f", default="-", show_default=True)
def run_multiregion_cmd(
    case_dir: str,
    run_mesh: bool,
    n_processors: int,
    dialect: str,
    distro: str,
    stage: bool,
    ui: str,
    output_file: str,
) -> None:
    """Run OpenFOAM Foundation v13 foamMultiRun multi-region solver inside WSL2."""
    try:
        cfg = WSLConfig(distro=distro, stage_to_linux=stage)
        monitor = ExecutionMonitor(
            case_dir=case_dir,
            solver_label="foamMultiRun",
            dialect=dialect,
            distro=distro,
            stage_to_linux=stage,
            n_processors=n_processors,
        )
        result = run_with_ui(
            monitor,
            ui,
            lambda: run_multiregion_case(
                case_dir,
                run_mesh=run_mesh,
                n_processors=n_processors,
                dialect=dialect,
                config=cfg,
                monitor=monitor,
            ),
            output_file=output_file,
        )
        result.setdefault("early_stopped", bool(monitor.early_stopped))
        result.setdefault("stage_stopped", bool(monitor.stage_stopped))
        if monitor.stage_stopped and monitor.stopped_after_stage:
            result.setdefault("stopped_after_stage", monitor.stopped_after_stage)
        if monitor.abort_requested:
            result["aborted"] = True
        _emit_json(result, output_file)
        if not result.get("ok", True):
            sys.exit(int(result.get("exit_code", 1)) or 1)
    except SystemExit:
        raise
    except Exception as exc:
        _emit_error_json(exc, output_file)
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@openfoam.command("check-mesh")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False, resolve_path=True))
@click.option("--dialect", type=click.Choice(SUPPORTED_DIALECTS), default="foundation_v13", show_default=True)
@click.option("--distro", default="Ubuntu-24.04", show_default=True)
@click.option("--stage/--no-stage", default=True, show_default=True, help="Stage case to native Linux ext4.")
@click.option("--time", "time_step", default=None, help="Specific time directory (defaults to constant).")
@click.option("--region", default=None, help="Multi-region mesh name.")
@click.option("--all-geometry", is_flag=True, default=False, help="Include extra geometry checks.")
@click.option("--all-topology", is_flag=True, default=False, help="Include extra topology checks.")
@click.option("--write-sets/--no-write-sets", default=True, show_default=True, help="Write failed mesh sets.")
@click.option("--non-ortho-limit", type=float, default=70.0, show_default=True)
@click.option("--skew-limit", type=float, default=4.0, show_default=True)
@click.option("--aspect-limit", type=float, default=1000.0, show_default=True)
@click.option("--include-set-geometry/--no-set-geometry", default=True, show_default=True)
@click.option("--max-set-faces", type=int, default=20000, show_default=True)
@click.option("--parse-log-only", is_flag=True, default=False, help="Skip WSL2 and parse existing log.checkMesh.")
@click.option("--output-file", "-f", default="-", show_default=True, help="Output JSON path or '-' for stdout.")
def check_mesh_cmd(
    case_dir: str,
    dialect: str,
    distro: str,
    stage: bool,
    time_step: str | None,
    region: str | None,
    all_geometry: bool,
    all_topology: bool,
    write_sets: bool,
    non_ortho_limit: float,
    skew_limit: float,
    aspect_limit: float,
    include_set_geometry: bool,
    max_set_faces: int,
    parse_log_only: bool,
    output_file: str,
) -> None:
    """Run checkMesh (or parse existing log.checkMesh) and inspect failed mesh sets."""
    try:
        cfg = WSLConfig(distro=distro, stage_to_linux=stage)
        result = run_check_mesh(
            case_dir,
            dialect=dialect,
            config=cfg,
            time=time_step,
            region=region,
            all_geometry=all_geometry,
            all_topology=all_topology,
            write_sets=write_sets,
            non_ortho_threshold=non_ortho_limit,
            skew_threshold=skew_limit,
            max_aspect_ratio=aspect_limit,
            parse_log_only=parse_log_only,
            include_set_geometry=include_set_geometry,
            max_set_faces=max_set_faces,
        )
        if output_file and output_file != "-":
            _emit_json(result, output_file, compact=False)
            quality = result["quality"]
            summary = {
                "output_file": str(Path(output_file).resolve()),
                "passed": quality["passed"],
                "n_cells": quality["n_cells"],
                "n_faces": quality["n_faces"],
                "n_points": quality["n_points"],
                "max_non_orthogonality": quality["max_non_orthogonality"],
                "max_skewness": quality["max_skewness"],
                "n_failed_checks": quality["n_failed_checks"],
                "recommended_non_ortho_correctors": result["recommended_non_ortho_correctors"],
                "failed_sets": {
                    k: v.get("count", 0) for k, v in result["failed_sets"].items()
                },
            }
            _emit_json(summary, "-")
        else:
            _emit_json(result, "-")
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@openfoam.command("load-mesh")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False, resolve_path=True))
@click.option("--time", "time_step", default=None, help="Time directory (defaults to constant).")
@click.option("--region", default=None, help="Multi-region mesh name.")
@click.option("--unit-scale", type=float, default=1.0, show_default=True, help="Coordinate scale factor.")
@click.option("--patches", default=None, help="Comma-separated glob patterns of patches to include.")
@click.option("--exclude-patches", default=None, help="Comma-separated glob patterns of patches to exclude.")
@click.option("--inner-mesh", is_flag=True, default=False, help="Include internal faces mesh.")
@click.option("--slice-origin", default=None, help="Slice plane origin formatted as 'x,y,z'.")
@click.option("--slice-normal", default=None, help="Slice plane normal formatted as 'nx,ny,nz'.")
@click.option("--slice-thickness", type=float, default=None, help="Optional slice slab thickness.")
@click.option(
    "--points-mode",
    type=click.Choice(["none", "cell_centers", "vertices"]),
    default="none",
    show_default=True,
)
@click.option("--max-elements", type=int, default=50000, show_default=True)
@click.option("--output-file", "-f", default="-", show_default=True, help="Output JSON path or '-' for stdout.")
def load_mesh_cmd(
    case_dir: str,
    time_step: str | None,
    region: str | None,
    unit_scale: float,
    patches: str | None,
    exclude_patches: str | None,
    inner_mesh: bool,
    slice_origin: str | None,
    slice_normal: str | None,
    slice_thickness: float | None,
    points_mode: str,
    max_elements: int,
    output_file: str,
) -> None:
    """Pure-Python OpenFOAM polyMesh loader, patch extractor, and plane slicer (no WSL2 required)."""
    try:
        pm = read_poly_mesh(
            case_dir,
            time=time_step,
            region=region,
            load_owner_neighbour=True,
            load_sets=False,
            scale=unit_scale,
        )
        patch_filter = _parse_csv_list(patches)
        exclude_list = _parse_csv_list(exclude_patches)
        patch_meshes = pm.all_patch_compact_meshes(
            patch_filter=patch_filter,
            exclude_patches=exclude_list,
        )

        inner_data = (
            pm.extract_inner_mesh(max_faces=max_elements) if inner_mesh else None
        )

        slice_data = None
        if slice_origin is not None or slice_normal is not None:
            bbox = pm.bounding_box()
            if slice_origin is not None:
                origin_vec = _parse_vec3(slice_origin, "--slice-origin")
            elif bbox is not None:
                origin_vec = (
                    0.5 * (bbox[0][0] + bbox[1][0]),
                    0.5 * (bbox[0][1] + bbox[1][1]),
                    0.5 * (bbox[0][2] + bbox[1][2]),
                )
            else:
                origin_vec = (0.0, 0.0, 0.0)
            normal_vec = (
                _parse_vec3(slice_normal, "--slice-normal")
                if slice_normal is not None
                else (0.0, 0.0, 1.0)
            )
            slice_data = pm.slice_mesh(
                origin_vec,
                normal_vec,
                thickness=slice_thickness,
                include_boundary=True,
                max_faces=max_elements,
            )

        pts: list[list[float]] | None = None
        pts_trunc = False
        if points_mode == "cell_centers":
            pts, pts_trunc = pm.compute_cell_centers(max_points=max_elements)
        elif points_mode == "vertices":
            pts, pts_trunc = pm.mesh_points(max_points=max_elements)

        bbox = pm.bounding_box()
        payload = {
            "type": "PolyMeshData",
            "polymesh_dir": str(pm.polymesh_dir) if pm.polymesh_dir else None,
            "unit_scale": unit_scale,
            "n_points": len(pm.points),
            "n_faces": len(pm.faces),
            "n_internal_faces": pm.n_internal_faces,
            "n_cells": pm.n_cells,
            "bounding_box": (
                {"min": list(bbox[0]), "max": list(bbox[1])} if bbox is not None else None
            ),
            "patches": patch_meshes,
            "inner_mesh": inner_data,
            "slice": slice_data,
            "points_mode": points_mode,
            "points": pts,
            "points_truncated": pts_trunc,
        }

        if output_file and output_file != "-":
            _emit_json(payload, output_file, compact=True)
            meta = {
                "output_file": str(Path(output_file).resolve()),
                "polymesh_dir": payload["polymesh_dir"],
                "unit_scale": unit_scale,
                "n_points": payload["n_points"],
                "n_faces": payload["n_faces"],
                "n_internal_faces": payload["n_internal_faces"],
                "n_cells": payload["n_cells"],
                "bounding_box": payload["bounding_box"],
                "patch_names": [p["name"] for p in patch_meshes],
                "has_inner_mesh": inner_data is not None,
                "has_slice": slice_data is not None,
                "slice_edges": slice_data["n_edges"] if slice_data is not None else 0,
                "points_mode": points_mode,
                "n_output_points": len(pts) if pts is not None else 0,
                "points_truncated": pts_trunc,
            }
            _emit_json(meta, "-")
        else:
            _emit_json(payload, "-")
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


# Attach to butterfly.cli.main when imported directly
try:
    from butterfly.cli import main as _bf_main

    if "openfoam" not in getattr(_bf_main, "commands", {}):
        _bf_main.add_command(openfoam)
except Exception:
    pass
