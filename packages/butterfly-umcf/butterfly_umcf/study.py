"""Resumable wind studies. CFD, independent spatial samples and display stay separate."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any
import uuid

from butterfly.model import Model
from butterfly.probe import PostProcessSettings
from butterfly_openfoam.meshing import run_meshing
from butterfly_openfoam.monitor import ExecutionMonitor
from butterfly_openfoam.postprocess import result_context, run_post_process, serialize_post_process_results
from butterfly_openfoam.writer import run_solver, write_openfoam_case
from butterfly_openfoam.wsl import WSLConfig, detect_environment

from .properties import WindRoseSettings
from .windrose import (
    _nearest_sector_index, _outer_ids, bin_epw_wind_rose, direction_label, directional_model,
)
from .writer import is_multiregion_umcf_model, run_umcf_case, write_umcf_case


STUDY_FILE = "wind_study.json"
PREPARED_FILE = "wind_prepared.json"
RESULT_FILE = "wind_results.json"
# Bump this when output dictionaries, meshing or sampling semantics change.
CACHE_VERSION = 1


def _key(payload: Any) -> str:
    raw = json.dumps(payload, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _save(path: Path, data: Any) -> None:
    """Publish complete JSON to readers even if the process is interrupted."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False,
                                  separators=(",", ":")) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _load(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid wind study record: {path}")
    return data


def _cached(path: Path) -> dict[str, Any]:
    try:
        return _load(path)
    except (OSError, ValueError):
        return {}


def _child(root: Path, relative: str) -> Path:
    """A portable manifest may refer only to its own study tree."""
    path = (root / relative).resolve()
    if Path(relative).is_absolute() or not path.is_relative_to(root) or path == root:
        raise ValueError(f"Invalid study path: {relative}")
    return path


@contextmanager
def _study_lock(root: Path):
    """OS lock released automatically on crash. Readers do not need the lock."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".wind.lock").open("a+b") as stream:
        try:
            if os.name == "nt":
                import msvcrt
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError(f"A wind study is already running in {root}.") from exc
        yield


def _new_folder(root: Path, relative: str) -> Path:
    """Do not overwrite an old time directory, a failed attempt or user data."""
    path = _child(root, relative)
    if path.exists():
        path = path.with_name(path.name + "_" + uuid.uuid4().hex[:8])
    path.mkdir(parents=True)
    return path


def _digest(files: list[Path], base: Path) -> str:
    digest = hashlib.sha256()
    for file in sorted(files):
        digest.update(file.relative_to(base).as_posix().encode())
        digest.update(str(file.stat().st_size).encode() + b"\0")
        with file.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def _mesh_digest(case: Path) -> str:
    poly = case / "constant" / "polyMesh"
    parts = ("points", "faces", "owner", "neighbour", "boundary")
    files = [poly / n if (poly / n).is_file() else poly / (n + ".gz") for n in parts]
    return _digest(files, poly)


def _time_dir(case: Path, time: str | None = None) -> Path:
    candidates = []
    for child in case.iterdir():
        if not child.is_dir() or child.is_symlink():
            continue
        try:
            n = float(child.name)
        except ValueError:
            continue
        if math.isfinite(n) and n > 0 and (time is None or n == float(time)):
            candidates.append((n, child))
    if not candidates:
        raise ValueError(f"No written solver time {time or '> 0'} in {case}.")
    path = max(candidates)[1]
    if not any((path / filename).is_file() for filename in ("U", "U.gz")):
        raise ValueError(f"Missing velocity field in {path}.")
    return path


def _field_digest(folder: Path) -> str:
    return _digest([p for p in folder.iterdir() if p.is_file()], folder)


def _mesh_key(model: Model, config: WSLConfig) -> str:
    """Only mesh inputs enter this key. Both inlet and outlet are 'patch'."""
    from butterfly_openfoam.meshing import _surface_patch_type
    geometry = [(s.identifier, s.geometry.to_dict(), s.refinement_level, _surface_patch_type(s))
                for s in model.surfaces]
    return _key([CACHE_VERSION, model.solver_settings.dialect, config.distro,
                 config.openfoam_bashrc, model.units, model.mesh_settings.to_dict(), geometry,
                 [r.to_dict() for r in model.refinement_regions]])


def _solution_valid(root: Path, record: dict[str, Any], key: str) -> bool:
    if record.get("key") != key or record.get("status") != "complete":
        return False
    try:
        case = _child(root, record["case"])
        time = _time_dir(case)
        return (time.name == record["time"] and _mesh_digest(case) == record["mesh_digest"]
                and _field_digest(time) == record["field_digest"]
                and _key(_load(case / "model.bfjson")) == record["model_digest"])
    except (OSError, KeyError, ValueError, TypeError):
        return False


def _prepared_valid(root: Path, record: dict[str, Any], key: str) -> bool:
    if record.get("key") != key or record.get("status") != "prepared":
        return False
    try:
        case = _child(root, record["case"])
        return (case.is_dir() and record["input_digest"] ==
                _digest([p for p in case.rglob("*") if p.is_file()], case))
    except (OSError, KeyError, ValueError, TypeError):
        return False


def _mesh_record(root: Path, key: str) -> dict[str, Any]:
    record = _cached(root / "cache" / f"mesh_{key}.json")
    try:
        if record.get("key") == key and record["quality"]["passed"]:
            if _mesh_digest(_child(root, record["case"])) == record["digest"]:
                return record
    except (OSError, KeyError, ValueError, TypeError):
        pass
    return {}


def _prepare_mesh(root: Path, model: Model, key: str, config: WSLConfig,
                  monitor: ExecutionMonitor, label: str, allow_mesh: bool, writer) -> dict[str, Any]:
    """Only a mesh with a passing quality gate may be shared across directions."""
    hit = _mesh_record(root, key)
    if hit:
        return dict(hit, reused=True)
    if not allow_mesh:
        raise ValueError("No matching checked wind-study mesh. Enable _run_mesh_ to build it.")
    directory = _new_folder(root, f"meshes/{key[:16]}")
    ms = model.mesh_settings
    dialect = model.solver_settings.dialect
    writer(model, directory, dialect=dialect, write_mesh_files=True)
    monitor.begin_case(directory, label + " | mesh")
    report = run_meshing(directory, backend=ms.backend, n_processors=ms.n_processors,
                         dialect=dialect, config=config, quality_thresholds=ms.quality_thresholds,
                         monitor=monitor)
    if monitor.stage_stopped or monitor.abort_requested:
        raise InterruptedError("Stopped during meshing.")
    if not report.passed or not report.n_cells:
        raise ValueError(f"Wind mesh failed checkMesh. Inspect {directory / 'log.checkMesh'}.")
    record = {"key": key, "case": directory.relative_to(root).as_posix(),
              "digest": _mesh_digest(directory), "quality": report.to_dict(), "reused": False}
    _save(root / "cache" / f"mesh_{key}.json", record)
    return record


def _solve(model: Model, case: Path, engine: str, config: WSLConfig, monitor: ExecutionMonitor,
           run_calc_lai: bool):
    ss = model.solver_settings
    if engine == "umcf":
        return run_umcf_case(case, mesh_backend="none", run_calc_lai_hook=run_calc_lai,
                             n_processors=ss.n_processors, config=config, monitor=monitor)
    return run_solver(case, solver=ss.solver, steady=ss.steady, n_processors=ss.n_processors,
                      dialect=ss.dialect, init_with_potential_foam=ss.init_with_potential_foam,
                      config=config, monitor=monitor)


def _engine(model: Model) -> str:
    ss = model.solver_settings
    if ss.multi_region is not None or is_multiregion_umcf_model(model):
        raise ValueError("Directional studies require a single fluid region.")
    if ss.solver == "urbanMicroclimate":
        return "umcf"
    if ss.solver not in ("incompressibleFluid", "simpleFoam", "pimpleFoam"):
        raise ValueError(f"Unsupported wind solver {ss.solver}. Use an outdoor wind or UMCF recipe.")
    return "openfoam"


def run_wind_study(model: Model, directory: str | Path, *, settings: WindRoseSettings | None = None,
                   config: WSLConfig | None = None, write_only: bool = False, force: bool = False,
                   allow_mesh: bool = True, run_calc_lai: bool = False,
                   monitor: ExecutionMonitor | None = None) -> dict[str, Any]:
    """Prepare, run, resume or extend a set of directional CFD cases.

    The top-level index is atomically updated after each stage. A failed sector
    never becomes a cache hit. Repeating the request retries just the missing
    sectors and keeps earlier results available in their original folders.
    """
    root = Path(directory).resolve()
    cfg = config or WSLConfig()
    wr = settings or model.properties.umcf.wind_rose
    if wr is None:
        raise ValueError("Connect BF Wind Rose.model or specify WindRoseSettings.")
    wr = WindRoseSettings.from_dict(wr.to_dict())
    engine = _engine(model)
    ss = model.solver_settings
    monitor = monitor or ExecutionMonitor(case_dir=root, solver_label=ss.solver,
                                         dialect=ss.dialect, distro=cfg.distro,
                                         stage_to_linux=cfg.stage_to_linux, n_processors=ss.n_processors)
    # Exclude display/weather inputs and post-processing geometry from solver identity.
    source = model.duplicate()
    source.post_process = PostProcessSettings()
    source.properties.umcf.wind_rose = None
    options = [CACHE_VERSION, cfg.distro, cfg.openfoam_bashrc, engine,
               detect_environment(cfg).lib_urban_microclimate if engine == "umcf" else None, run_calc_lai]
    records = [{"direction": a, "status": "pending", "reused": False} for a in wr.directions_deg]
    plan = {
        "type": "ButterflyWindStudy", "version": CACHE_VERSION, "model": model.identifier,
        "settings": wr.to_dict(), "engine": engine, "solver": ss.solver, "dialect": ss.dialect,
        "distro": cfg.distro, "stage": cfg.stage_to_linux, "status": "preparing", "cases": records,
        "study_id": _key([source.to_dict(), options, wr.to_dict()]),
        "samplers": model.post_process.to_dict(),
    }
    # Preparing dictionaries must not replace the current solve or invalidate a live result.
    path = root / (PREPARED_FILE if write_only else STUDY_FILE)
    with _study_lock(root):
        _save(path, plan)
        for index, record in enumerate(records):
            direction = record["direction"]
            label = f"{model.identifier} | {index+1}/{len(records)} | {direction:g} deg"
            try:
                if monitor.abort_requested or monitor.stage_stopped:
                    raise InterruptedError("Wind study stopped.")
                dm = directional_model(source, wr, direction)
                if dm.mesh_settings.backend == "blockMesh" and any(
                    s.identifier not in _outer_ids(dm) for s in dm.surfaces
                ):
                    raise ValueError("Internal obstacles require snappyHexMesh. Connect BF SnappyHexMesh Settings.")
                payload = dm.to_dict()
                key = _key([payload, options])
                mesh_key = _mesh_key(dm, cfg)
                record.update(key=key, mesh_key=mesh_key)
                kind = "prepared" if write_only else "solution"
                pointer = root / "cache" / f"{kind}_{key}.json"
                previous = _cached(pointer)
                valid = _prepared_valid if write_only else _solution_valid
                if not force and valid(root, previous, key):
                    record.update(previous, reused=True, mesh_reused=not write_only)
                    _save(path, plan)
                    continue
                record["status"] = "preparing"
                base = "prepared" if write_only else "cases"
                case = _new_folder(root, f"{base}/{direction_label(direction)}_{key[:12]}")
                record["case"] = case.relative_to(root).as_posix()
                _save(case / "model.bfjson", payload)
                record["model_digest"] = _key(payload)
                writer = write_umcf_case if engine == "umcf" else write_openfoam_case
                writer(dm, case, dialect=ss.dialect, write_mesh_files=write_only)
                if write_only:
                    record["status"] = "prepared"
                    record["input_digest"] = _digest([p for p in case.rglob("*") if p.is_file()], case)
                    _save(pointer, record)
                    _save(path, plan)
                    continue
                plan["status"] = "running"
                record["status"] = "meshing"
                _save(path, plan)
                mesh = _prepare_mesh(root, dm, mesh_key, cfg, monitor, label, allow_mesh, writer)
                mesh_dir = _child(root, mesh["case"])
                shutil.copytree(mesh_dir / "constant/polyMesh", case / "constant/polyMesh")
                record.update(mesh_reused=mesh["reused"], quality=mesh["quality"],
                              status="solving", mesh_case=mesh["case"])
                _save(path, plan)
                monitor.begin_case(case, label + " | solve")
                res, residuals = _solve(dm, case, engine, cfg, monitor, run_calc_lai)
                if res.aborted or res.stage_stopped or monitor.abort_requested or monitor.stage_stopped:
                    raise InterruptedError("Stopped before completing this sector.")
                res.raise_for_status()
                written = _time_dir(case)
                record.update(time=written.name, field_digest=_field_digest(written),
                              mesh_digest=_mesh_digest(case), duration_seconds=res.duration_seconds,
                              final_residuals={k: vals[-1] for k, vals in residuals.items() if vals})
                if res.early_stopped or monitor.early_stopped:
                    raise InterruptedError("Early stop saved the current fields. Resume to complete the study.")
                record["status"] = "complete"
                _save(pointer, record)
                _save(path, plan)
            except (Exception, KeyboardInterrupt) as exc:
                stopped = isinstance(exc, (InterruptedError, KeyboardInterrupt)) or monitor.abort_requested
                record["status"] = plan["status"] = "stopped" if stopped else "failed"
                record["error"] = str(exc) or "Interrupted"
                _save(path, plan)
                if stopped:
                    return plan
                raise RuntimeError(f"{label}: {exc}") from exc
        plan["status"] = "prepared" if write_only else "complete"
        # A forced solve with the same inputs is a distinct generation. Cached
        # runs of unchanged artifacts keep their identity across GH recomputes.
        plan["study_id"] = _key([plan["study_id"], plan["samplers"], [
            [r["case"], r.get("time"), r.get("field_digest"), r.get("mesh_digest")]
            for r in records
        ]])
        _save(path, plan)
    return plan


def _sample_case(model: Model, case: Path, time_dir: Path, cfg: WSLConfig) -> dict[str, Any]:
    """Isolate function objects from previous samples, including empty VTK output."""
    with tempfile.TemporaryDirectory(prefix="bf_sample_", dir=case.parent) as scratch:
        work = Path(scratch)
        for src in (case / "system", case / "constant", case / "0", time_dir):
            shutil.copytree(src, work / src.name)
        data = run_post_process(model, work, config=cfg, dialect=model.solver_settings.dialect,
                                time=time_dir.name, latest_time=False)
        return serialize_post_process_results(data)


def _check_queries(settings: PostProcessSettings) -> None:
    ids = [obj.identifier for group in (settings.probe_clouds, settings.cutting_planes,
           settings.iso_surfaces, settings.patch_samples, settings.stream_lines) for obj in group]
    if not ids:
        raise ValueError("Connect one or more post-processing samplers.")
    if len(ids) != len(set(ids)):
        raise ValueError("Use unique identifiers for all grids, surfaces and streamlines.")


def _include_ranges(index: dict[str, Any], data: dict[str, Any]) -> None:
    """Store global display ranges once. Switching azimuth must not read all sectors."""
    from butterfly.resultio import field_data, select_result

    for family in ("probe_results", "mesh_results"):
        for name in data.get(family, {}):
            result = select_result(data[family], name)
            fields = set(result.fields)
            if "U" in fields:
                fields.update(("Uxy", "Uxz", "Uyz"))
            if "T" in fields:
                fields.add("T_C")
            ranges = index.setdefault("ranges", {}).setdefault(name, {})
            for field in sorted(fields):
                try:
                    values = field_data(result, field)[1]
                except (TypeError, ValueError):
                    continue  # Leave unsupported tensor fields in the saved result.
                valid = [v for v in values if v is not None]
                if valid:
                    lo, hi = ranges.get(field, (min(valid), max(valid)))
                    ranges[field] = [min(lo, min(valid)), max(hi, max(valid))]


def sample_wind_study(directory: str | Path, *, samplers: PostProcessSettings | None = None,
                      time: str | None = None, study_id: str | None = None, force: bool = False,
                      config: WSLConfig | None = None) -> dict[str, Any]:
    """Sample all sectors in declared order without launching a mesh or flow solver.

    Reuse is keyed by the actual written fields, the chosen time and sampler
    geometry/settings. The portable index refers to relative JSON files only.
    """
    root = Path(directory).resolve()
    if root.is_file():
        if root.name != STUDY_FILE:
            raise ValueError(f"Expected {STUDY_FILE}.")
        root = root.parent
    if not (root / STUDY_FILE).is_file():
        raise ValueError(f"No wind study at {root}.")
    with _study_lock(root):
        study = _load(root / STUDY_FILE)
        if study.get("type") != "ButterflyWindStudy" or study.get("version") != CACHE_VERSION:
            raise ValueError("Unknown wind study format.")
        if study["status"] != "complete":
            raise ValueError("Incomplete study. Resume the wind run before sampling.")
        if study_id and study_id != study["study_id"]:
            raise ValueError("This folder now holds a different study. Reconnect its current solution.")
        cfg = config or WSLConfig(distro=study["distro"], stage_to_linux=study["stage"])
        if samplers is None:
            samplers = PostProcessSettings.from_dict(study["samplers"])
        _check_queries(samplers)
        queries = samplers.to_dict()
        settings = WindRoseSettings.from_dict(study["settings"])
        if [item["direction"] for item in study["cases"]] != settings.directions_deg:
            raise ValueError("Wind study has missing or misordered directions.")
        records = []
        index = {
            "type": "ButterflyWindResults", "version": CACHE_VERSION,
            "study_id": study["study_id"], "model": study["model"], "solver": study["solver"],
            "settings": settings.to_dict(), "status": "sampling", "cases": records,
        }
        index_file = root / RESULT_FILE
        _save(index_file, index)
        try:
            for entry in study["cases"]:
                angle = entry["direction"]
                if not _solution_valid(root, entry, entry["key"]):
                    raise ValueError(f"Incomplete or modified solution for {angle:g}°. Resume the wind study.")
                case = _child(root, entry["case"])
                written = _time_dir(case, time)
                if not records:
                    index["context"] = result_context(Model.from_bfjson(str(case / "model.bfjson")))
                key = _key([CACHE_VERSION, entry["key"], entry["mesh_digest"], written.name,
                            _field_digest(written), queries])
                prefix = f"results/{direction_label(angle)}_{key[:16]}"
                pointer = root / "cache" / f"sample_{key}.json"
                hit = _cached(pointer)
                file = _child(root, hit.get("file", prefix + ".json"))
                payload = _cached(file) if not force else {}
                reused = (payload.get("type") == "ButterflyWindSample" and
                          payload.get("sample_key") == key and payload.get("time") == written.name and
                          payload.get("direction") == angle and
                          payload.get("checksum") == _key(payload.get("data")))
                if not reused:
                    model = Model.from_bfjson(str(case / "model.bfjson"))
                    model.post_process = samplers.duplicate()
                    data = _sample_case(model, case, written, cfg)
                    if any(c.identifier not in data["probe_results"] for c in samplers.probe_clouds):
                        raise ValueError(f"Missing probe grid at {angle:g}°.")
                    payload = {"type": "ButterflyWindSample", "sample_key": key,
                               "direction": angle, "time": written.name, "data": data,
                               "checksum": _key(data)}
                    # Never overwrite the files of an earlier snapshot.
                    file = _child(root, prefix + "_" + payload["checksum"][:16] + ".json")
                    if file.exists() and _cached(file) != payload:
                        file = _child(root, prefix + "_" + uuid.uuid4().hex[:16] + ".json")
                    if not file.exists():
                        _save(file, payload)
                    _save(pointer, {"file": file.relative_to(root).as_posix()})
                data = payload["data"]
                _include_ranges(index, data)
                records.append({
                    "direction": angle, "time": written.name, "reused": reused,
                    "file": file.relative_to(root).as_posix(), "sample_key": key,
                    "file_sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
                    "probes": list(data["probe_results"]), "surfaces": list(data["mesh_results"]),
                    "streamlines": list(data["streamline_results"]),
                })
                _save(index_file, index)
            index["status"] = "complete"
            index["sample_id"] = _key([study["study_id"], index.get("context"), [
                (r["sample_key"], r["file"], r["file_sha256"]) for r in records]])
            snapshot = root / f"wind_results_{index['sample_id'][:16]}.json"
            if not snapshot.exists() or "ranges" not in _cached(snapshot):
                _save(snapshot, index)
            _save(index_file, index)
        except Exception as exc:
            index["status"] = "failed"
            index["error"] = str(exc)
            _save(index_file, index)
            raise
    return index


def pack_wind_results(source: str | Path, output: str | Path, *,
                      epw_file: str | Path | None = None) -> dict[str, Any]:
    """Export a standalone index with the samples and optional annual sector statistics.

    Only a direction/speed histogram is embedded. Hour-by-hour reconstruction
    still requires a user-provided EPW. Local solver and weather paths are omitted.
    """
    from butterfly.resultio import WindResults, read_result_source

    src, path = Path(source).resolve(), Path(output).resolve()
    if path == src or path.name in (STUDY_FILE, RESULT_FILE, PREPARED_FILE):
        raise ValueError("Use a distinct export file, separate from the study index.")
    results = read_result_source(str(src))
    if not isinstance(results, WindResults):
        raise ValueError("Select a complete wind result index or study folder.")
    package = results.to_dict(embedded=True)
    if "ranges" not in package:
        for entry in package["cases"]:
            _include_ranges(package, entry["data"])
    if epw_file is not None:
        from collections import Counter
        settings = results.settings
        binned = bin_epw_wind_rose(epw_file, directions_deg=results.directions,
                                   z_ref=settings["reference_height"],
                                   z0_site=settings["roughness_z0"])
        freq = Counter(
            (results.directions[_nearest_sector_index(az, results.directions)], speed)
            for az, speed in zip(binned.hourly_directions, binned.hourly_speeds)
            if az is not None and speed is not None)
        if not freq:
            raise ValueError("Weather file has no valid wind records.")
        package["wind_statistics"] = {
            "source": Path(epw_file).name, "valid_hours": sum(freq.values()),
            "bins": [[angle, speed, n] for (angle, speed), n in sorted(freq.items())],
        }
    _save(path, package)
    return package
