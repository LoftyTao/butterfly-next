"""Click CLI for ``butterfly-umcf`` (registered as ``butterfly umcf``)."""
from __future__ import annotations

import inspect
import json
from pathlib import Path
import sys

import click

from butterfly_openfoam.monitor import ExecutionMonitor
from butterfly_openfoam.tui import run_with_ui
from butterfly_openfoam.wsl import WSLConfig, written_time_directory

from ..ham import is_coupled_ham_model, run_ham
from ..properties import WindRoseSettings
from ..windrose import bin_epw_wind_rose, generate_wind_rose_cases
from ..writer import (
    check_umcf_solver,
    is_multiregion_case,
    is_multiregion_umcf_model,
    run_calc_lai,
    run_umcf_case,
    write_umcf_case,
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


@click.group(
    name="umcf",
    help="Urban Microclimate Foam (OpenFOAM v13 urbanMicroclimate), wind-rose, and UTCI tools.",
)
def umcf() -> None:
    """UMCF urban microclimate case writing, solving, and wind-rose CLI."""
    pass


@umcf.command("check-solver")
@click.option("--distro", default="Ubuntu-24.04", show_default=True, help="WSL2 distro name.")
@click.option(
    "--bashrc",
    default="/opt/openfoam13/etc/bashrc",
    show_default=True,
    help="OpenFOAM bashrc path inside WSL2.",
)
@click.option("--output-file", "-f", default="-", show_default=True, help="JSON output path or '-'.")
def check_solver_cmd(distro: str, bashrc: str, output_file: str) -> None:
    """Verify WSL2 OpenFOAM v13 ``foamRun``, ``liburbanMicroclimate.so``, ``calcLAI``, and ``solarRayTracingGen``."""
    try:
        cfg = WSLConfig(distro=distro, openfoam_bashrc=bashrc)
        status = check_umcf_solver(cfg)
        _emit_json(status, output_file)
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@umcf.command("write")
@click.argument("model_file", type=click.Path(exists=True, dir_okay=False, resolve_path=True))
@click.option(
    "--case-dir",
    "-o",
    required=True,
    type=click.Path(file_okay=False, resolve_path=True),
    help="Target UMCF OpenFOAM v13 case directory.",
)
@click.option(
    "--include-libs",
    is_flag=True,
    default=False,
    help='Explicitly emit libs ("liburbanMicroclimate.so"); in system/controlDict.',
)
@click.option("--output-file", "-f", default="-", show_default=True, help="JSON output path or '-'.")
def write_cmd(model_file: str, case_dir: str, include_libs: bool, output_file: str) -> None:
    """Translate a Butterfly .bfjson Model into a runnable OpenFOAM v13 UMCF case."""
    try:
        from butterfly.model import Model

        model = Model.from_bfjson(model_file)
        out = write_umcf_case(model, case_dir, include_libs=include_libs)
        coupled_ham = is_coupled_ham_model(model)
        multi_region = coupled_ham or is_multiregion_case(out) or is_multiregion_umcf_model(model)
        solver_name = "bfUrbanHAM" if coupled_ham else ("foamMultiRun" if multi_region else "urbanMicroclimate")
        _emit_json(
            {
                "case_dir": str(out),
                "model": model.identifier,
                "solver": solver_name,
                "multi_region": multi_region,
            },
            output_file,
        )
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@umcf.command("run")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False, resolve_path=True))
@click.option(
    "--mesh-backend",
    type=click.Choice(["auto", "blockMesh", "snappyHexMesh", "none"]),
    default="auto",
    show_default=True,
    help="Meshing backend before solver ('auto' detects snappyHexMeshDict, 'none' keeps existing polyMesh).",
)
@click.option(
    "--block-mesh/--no-block-mesh",
    default=None,
    help="Legacy alias: --no-block-mesh maps to --mesh-backend none.",
)
@click.option("--calc-lai", is_flag=True, default=False, help="Run calcLAI before solver.")
@click.option("--ray-tracing", is_flag=True, default=False, help="Run solarRayTracingGen before solver.")
@click.option(
    "--multi-region/--single-region",
    default=None,
    help="Force foamMultiRun or single-region foamRun (default: auto-detect from system/controlDict regionSolvers).",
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
    mesh_backend: str,
    block_mesh: bool | None,
    calc_lai: bool,
    ray_tracing: bool,
    multi_region: bool | None,
    n_processors: int,
    distro: str,
    stage: bool,
    ui: str,
    output_file: str,
) -> None:
    """Run ``foamRun -solver urbanMicroclimate`` (or ``foamMultiRun``) in WSL2 and report final residuals."""
    try:
        effective_mesh_backend = (
            "none" if (block_mesh is False and mesh_backend == "auto") else mesh_backend
        )
        detected_multi_region = (
            is_multiregion_case(case_dir) if multi_region is None else bool(multi_region)
        )
        cfg = WSLConfig(distro=distro, stage_to_linux=stage)
        solver_name = "foamMultiRun" if detected_multi_region else "urbanMicroclimate"
        monitor = ExecutionMonitor(
            case_dir=case_dir,
            solver_label=solver_name,
            dialect="foundation_v13",
            distro=distro,
            stage_to_linux=stage,
            n_processors=n_processors,
        )

        call_kwargs: dict[str, object] = {
            "mesh_backend": effective_mesh_backend,
            "run_block_mesh": block_mesh,
            "run_calc_lai_hook": calc_lai,
            "run_ray_tracing_hook": ray_tracing,
            "multi_region": multi_region,
            "n_processors": n_processors,
            "config": cfg,
            "check": False,
        }
        try:
            sig = inspect.signature(run_umcf_case)
            if "monitor" in sig.parameters or any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
            ):
                call_kwargs["monitor"] = monitor
        except (TypeError, ValueError):
            pass

        res, residuals = run_with_ui(
            monitor,
            ui,
            lambda: run_umcf_case(case_dir, **call_kwargs),  # type: ignore[arg-type]
            output_file=output_file,
        )
        early_stopped = bool(getattr(res, "early_stopped", False) or monitor.early_stopped)
        stage_stopped = bool(getattr(res, "stage_stopped", False) or monitor.stage_stopped)
        stopped_stage = getattr(res, "stopped_after_stage", None) or monitor.stopped_after_stage
        payload: dict[str, object] = {
            "ok": res.ok,
            "returncode": res.returncode,
            "multi_region": detected_multi_region,
            "solver": solver_name,
            "duration_seconds": round(res.duration_seconds, 3),
            "final_residuals": {k: v[-1] for k, v in residuals.items() if v},
            "iterations": {k: len(v) for k, v in residuals.items()},
            "early_stopped": early_stopped,
            "stage_stopped": stage_stopped,
        }
        if res.ok and not stage_stopped:
            payload["result_time"] = written_time_directory(case_dir, getattr(res, "stdout", ""))
        if early_stopped and monitor.early_stop_time is not None:
            payload["early_stop_time"] = monitor.early_stop_time
        if stage_stopped and stopped_stage:
            payload["stopped_after_stage"] = stopped_stage
        if monitor.abort_requested or getattr(res, "aborted", False):
            payload["aborted"] = True
        if not res.ok:
            combined = (res.stdout or "") + ("\n" + res.stderr if res.stderr else "")
            payload["output_tail"] = "\n".join(combined.splitlines()[-25:])
        _emit_json(payload, output_file)
        if not res.ok:
            sys.exit(res.returncode or 1)
    except SystemExit:
        raise
    except Exception as exc:
        _emit_error_json(exc, output_file)
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@umcf.command("run-ham")
@click.argument("model_file", type=click.Path(exists=True, dir_okay=False, resolve_path=True))
@click.option(
    "--output-dir",
    "-o",
    required=True,
    type=click.Path(file_okay=False, resolve_path=True),
    help="Parent directory where a fresh coupled UMCF-HAM case directory will be created.",
)
@click.option(
    "--action",
    type=click.Choice(["write", "prepare", "solve"]),
    default="solve",
    show_default=True,
)
@click.option("--distro", default="Ubuntu-24.04", show_default=True)
@click.option(
    "--ui",
    type=click.Choice(["auto", "tui", "cli", "silent"]),
    default="auto",
    show_default=True,
)
@click.option("--timeout", type=float, default=None)
@click.option("--output-file", "-f", default="-", show_default=True)
def run_ham_cmd(
    model_file: str,
    output_dir: str,
    action: str,
    distro: str,
    ui: str,
    timeout: float | None,
    output_file: str,
) -> None:
    """Write, mesh, pre-process, and solve a coupled UMCF-HAM model with OF13 ``bfUrbanHAM``."""
    from butterfly_openfoam.workflow import execute_workflow

    try:
        data = execute_workflow(
            run_ham,
            model_file,
            output_dir,
            action,
            distro,
            ui,
            output_file,
            timeout=timeout,
        )
        _emit_json(data, output_file)
    except Exception as exc:
        _emit_error_json(exc, output_file)
        raise click.ClickException(str(exc)) from exc


@umcf.command("calc-lai")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False, resolve_path=True))
@click.option("--write-fields/--no-write-fields", default=True, show_default=True)
@click.option("--region", default=None, help="Optional region name.")
@click.option("--distro", default="Ubuntu-24.04", show_default=True)
@click.option("--stage/--no-stage", default=True, show_default=True)
@click.option("--output-file", "-f", default="-", show_default=True)
def calc_lai_cmd(
    case_dir: str,
    write_fields: bool,
    region: str | None,
    distro: str,
    stage: bool,
    output_file: str,
) -> None:
    """Run the compiled UMCF ``calcLAI`` utility on a case directory in WSL2."""
    try:
        cfg = WSLConfig(distro=distro, stage_to_linux=stage)
        res = run_calc_lai(
            case_dir,
            write_fields=write_fields,
            region=region,
            config=cfg,
            check=False,
        )
        _emit_json(
            {
                "ok": res.ok,
                "returncode": res.returncode,
                "duration_seconds": round(res.duration_seconds, 3),
            },
            output_file,
        )
        if not res.ok:
            sys.exit(1)
    except SystemExit:
        raise
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@umcf.command("wind-rose")
@click.argument("model_file", type=click.Path(exists=True, dir_okay=False, resolve_path=True))
@click.option(
    "--output-dir",
    "-o",
    required=True,
    type=click.Path(file_okay=False, resolve_path=True),
    help="Root directory for generated directional cases.",
)
@click.option("--n-directions", "-n", type=int, default=8, show_default=True)
@click.option("--u-ref", type=float, default=5.0, show_default=True, help="Reference velocity [m/s].")
@click.option("--z-ref", type=float, default=10.0, show_default=True, help="Reference height [m].")
@click.option("--z0", type=float, default=0.1, show_default=True, help="Roughness length z0 [m].")
@click.option(
    "--cylindrical/--per-direction",
    default=True,
    show_default=True,
    help="Use zero-remesh cylindrical domain or per-direction rotated tunnels.",
)
@click.option(
    "--epw",
    type=click.Path(exists=True, dir_okay=False, resolve_path=True),
    default=None,
    help="Optional EPW weather file to bin directional wind frequencies.",
)
@click.option(
    "--criteria",
    type=click.Choice(["lawson_lddc", "nen_8100", "davenport"]),
    default="lawson_lddc",
    show_default=True,
)
@click.option("--output-file", "-f", default="-", show_default=True)
def wind_rose_cmd(
    model_file: str,
    output_dir: str,
    n_directions: int,
    u_ref: float,
    z_ref: float,
    z0: float,
    cylindrical: bool,
    epw: str | None,
    criteria: str,
    output_file: str,
) -> None:
    """Generate multi-direction outdoor wind-rose cases and optional EPW binning."""
    try:
        from butterfly.model import Model

        model = Model.from_bfjson(model_file)
        settings = WindRoseSettings.from_n_directions(
            n_directions=n_directions,
            reference_velocity=u_ref,
            reference_height=z_ref,
            roughness_z0=z0,
            use_cylindrical_domain=cylindrical,
            epw_file=epw,
            comfort_criteria=criteria,
        )
        plan = generate_wind_rose_cases(model, output_dir, settings=settings)
        payload = plan.to_dict()
        if epw is not None:
            payload["epw_binning"] = bin_epw_wind_rose(
                epw,
                directions_deg=settings.directions_deg,
                z_ref=z_ref,
                z0_site=z0,
            ).to_dict()
        _emit_json(payload, output_file)
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)


@umcf.command("wind-study")
@click.argument("model_file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--output-dir", "-o", required=True, type=click.Path(file_okay=False, path_type=Path))
@click.option("--write-only", is_flag=True, help="Only prepare case dictionaries.")
@click.option("--force", is_flag=True, help="Solve fresh cases, retaining the previous results.")
@click.option("--reuse-mesh-only", is_flag=True, help="Reject unmatched meshes instead of remeshing.")
@click.option("--calc-lai", is_flag=True, help="Run the UMCF calcLAI preprocessor.")
@click.option("--distro", default="Ubuntu-24.04", show_default=True)
@click.option("--stage/--no-stage", default=True, show_default=True)
@click.option("--ui", type=click.Choice(["auto", "tui", "cli", "silent"]), default="auto")
@click.option("--output-file", "-f", default="-")
def wind_study_cmd(model_file: Path, output_dir: Path, write_only: bool, force: bool,
                   reuse_mesh_only: bool, calc_lai: bool, distro: str, stage: bool,
                   ui: str, output_file: str) -> None:
    """Solve or resume the wind rose attached to an outdoor or UMCF model."""
    from butterfly.model import Model
    from ..study import PREPARED_FILE, STUDY_FILE, run_wind_study

    try:
        model = Model.from_bfjson(str(model_file))
        root = output_dir.resolve()
        ss = model.solver_settings
        monitor = ExecutionMonitor(case_dir=root, solver_label=ss.solver, dialect=ss.dialect,
                                   distro=distro, stage_to_linux=stage, n_processors=ss.n_processors)
        cfg = WSLConfig(distro=distro, stage_to_linux=stage)
        plan = run_with_ui(monitor, ui, lambda: run_wind_study(
            model, root, write_only=write_only, force=force, allow_mesh=not reuse_mesh_only,
            run_calc_lai=calc_lai, config=cfg, monitor=monitor), output_file=output_file)
        _emit_json({
            "ok": plan["status"] in ("prepared", "complete"),
            "status": plan["status"], "study_id": plan["study_id"],
            "case_dir": str(root), "manifest": str(root / (PREPARED_FILE if write_only else STUDY_FILE)),
            "directions": plan["settings"]["directions_deg"],
            "cases": plan["cases"],
        }, output_file)
        if plan["status"] == "stopped":
            raise click.exceptions.Exit(2)
    except click.exceptions.Exit:
        raise
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc


@umcf.command("sample-wind")
@click.argument("study", type=click.Path(exists=True, path_type=Path))
@click.option("--samplers", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="PostProcessSettings JSON or model BFJSON. Omit to use saved samplers.")
@click.option("--study-id", default=None, help="Guard against a changed case directory.")
@click.option("--time", "time_step", default=None, help="Written time, latest by default.")
@click.option("--force", is_flag=True, help="Repeat spatial sampling, preserving the CFD solutions.")
@click.option("--output-file", "-f", default="-")
def sample_wind_cmd(study: Path, samplers: Path | None, study_id: str | None, time_step: str | None,
                    force: bool, output_file: str) -> None:
    """Sample all wind directions and save a portable result index for Grasshopper."""
    from butterfly.probe import PostProcessSettings
    from ..study import RESULT_FILE, sample_wind_study

    try:
        query = None
        if samplers is not None:
            raw = json.loads(samplers.read_text(encoding="utf-8-sig"))
            query = PostProcessSettings.from_dict(raw.get("post_process", raw))
        index = sample_wind_study(study, samplers=query, time=time_step, study_id=study_id, force=force)
        root = study.resolve() if study.is_dir() else study.resolve().parent
        snapshot = root / f"wind_results_{index['sample_id'][:16]}.json"
        _emit_json({"ok": True, "result_json": str(snapshot), "latest_json": str(root / RESULT_FILE),
                    "sample_id": index["sample_id"], "cases": index["cases"],
                    "directions": index["settings"]["directions_deg"]}, output_file)
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc


@umcf.command("pack-wind")
@click.argument("source", type=click.Path(exists=True, path_type=Path))
@click.option("--output", "-o", required=True, type=click.Path(dir_okay=False, path_type=Path))
@click.option("--epw-file", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="Include annual wind speed counts by sector for offline comfort maps.")
def pack_wind_cmd(source: Path, output: Path, epw_file: Path | None) -> None:
    """Export one portable JSON containing all sampled wind directions."""
    from ..study import pack_wind_results

    try:
        data = pack_wind_results(source, output, epw_file=epw_file)
        _emit_json({"ok": True, "result_json": str(output.resolve()),
                    "directions": data["settings"]["directions_deg"],
                    "weather": (data.get("wind_statistics") or {}).get("source")}, "-")
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc
