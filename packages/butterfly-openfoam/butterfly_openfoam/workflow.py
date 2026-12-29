"""Reusable paths for a Butterfly model, a native case folder and a probe series."""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
from shlex import quote
from tempfile import TemporaryDirectory
from uuid import uuid4

from butterfly.model import Model
from butterfly.probe import ProbeCloud
from butterfly.result import ProbeResult
from butterfly.typing import valid_identifier

from . import case_steps
from .meshing import run_meshing
from .monitor import ExecutionMonitor, monitor_command_kwargs
from .postprocess import _resolve_postproc_func_dir, write_probe_cloud_dict
from .postprocess_parser import SampledSetData, align_samples_to_query_points, parse_sets_directory
from .tui import run_with_ui
from .writer import run_solver, write_openfoam_case
from .wsl import WSLConfig, run_command, staged_case, wsl_to_win_path

INDEX = "bf_case.json"
VERSIONS = ("foundation_v13",)
TIME_NAME = re.compile(r"\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\Z")


def _win_path(path):
    from .wsl import win_to_wsl_path
    return win_to_wsl_path(Path(path).resolve(), use_wslpath=False)


def _environment(version):
    if version not in VERSIONS:
        raise ValueError("Supported runtimes: " + ", ".join(VERSIONS))
    return ('test "$WM_PROJECT_VERSION" = 13 || { echo "Expected Foundation 13" >&2; exit 1; }\n'
            'set -eo pipefail\n')


def _new_directory(root):
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        raise FileExistsError(f"Choose a new output directory: {root}")
    return root


def _save(root, data, filename=INDEX):
    path = root / filename
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)
    return {**data, "ok": True, "case_dir": str(root), "manifest": str(path)}


def _times(root, requested="all"):
    available = sorted([d.name for d in root.iterdir()
                        if d.is_dir() and TIME_NAME.fullmatch(d.name) and float(d.name) > 0],
                       key=float)
    if not available:
        raise ValueError("No positive solution times were written.")
    if requested in (None, [], "latest"):
        return available[-1:]
    if requested == "all":
        return available
    if not isinstance(requested, (list, tuple)):
        raise ValueError("Select all, latest or a list of written times.")
    by_time = {float(t): t for t in available}
    selected = sorted({float(t) for t in requested})
    if not set(selected).issubset(by_time):
        raise ValueError("Selected times must have been written by the solver.")
    return [by_time[t] for t in selected]


def solve_model(output_dir, request, action="solve", config=None, monitor=None):
    """Use the regular model writer, mesher and solver in a single CLI job."""
    model = Model.from_dict(request)
    if action not in ("write", "prepare", "solve"):
        raise ValueError("Invalid model action")
    ss, ms = model.solver_settings, model.mesh_settings
    if ss.solver != "incompressibleFluid" or ss.multi_region or ss.dialect != "foundation_v13":
        raise ValueError("This workflow accepts single-region OF13 incompressibleFluid models.")
    if ss.n_processors != 1 or ms.n_processors != 1:
        raise ValueError("Use a serial model to keep every written solution time.")
    root = _new_directory(output_dir)
    write_openfoam_case(model, root)
    model.to_bfjson(str(root), name=model.identifier)
    meta = dict(runtime=ss.dialect, solver=ss.solver, steady=ss.steady, stage="written")
    if action == "write":
        return _save(root, meta)
    mesh = run_meshing(root, backend=ms.backend, config=config, monitor=monitor,
                       quality_thresholds=ms.quality_thresholds)
    meta.update(stage="prepared", mesh=mesh.to_dict())
    if monitor and monitor.stage_stopped:
        _save(root, meta)
        raise RuntimeError("Stopped after preparing the mesh.")
    if action == "prepare":
        return _save(root, meta)
    if not mesh.passed:
        _save(root, meta)
        raise RuntimeError("Mesh failed its quality limits. Inspect log.checkMesh.")
    solved, residuals = run_solver(root, solver=ss.solver, steady=ss.steady,
                                   init_with_potential_foam=ss.init_with_potential_foam,
                                   config=config, monitor=monitor)
    solved.raise_for_status()
    meta.update(stage="solved", times=_times(root),
                final_residuals={k: v[-1] for k, v in residuals.items() if v},
                early_stopped=solved.early_stopped)
    return _save(root, meta)


def _run_private(root, script, runtime, cfg, monitor, copy_all):
    """Start with an empty work directory. Keep source templates and results intact."""
    if not cfg.stage_to_linux:
        raise ValueError("Case folders and time series require private ext4 staging.")
    destination = quote(_win_path(root))
    with staged_case(root, config=cfg, run_id="bf_workflow_" + uuid4().hex,
                     sync_back=False, cleanup=True) as native:
        if monitor:
            monitor.set_stage_context(native, cfg)
            monitor.mark_stage_start("solver" if copy_all else "sampling", is_solver=copy_all)
        try:
            run_command(_environment(runtime) + script, config=cfg, cwd=native, check=True,
                        source_openfoam=True,
                        **monitor_command_kwargs(monitor))
        finally:
            if monitor:
                monitor.on_sync_start()
            # The native solve also writes input dictionaries and region data.
            # The sampler only needs to return raw samples and its own logs.
            which = "." if copy_all else "log.* postProcessing"
            run_command(f'for f in {which}; do if test -e "$f"; then '
                        f'cp -rn "$f" {destination}/ || exit 1; fi; done',
                        config=cfg, cwd=native, source_openfoam=False, check=True)
            if monitor:
                monitor.on_sync_done()
        if monitor:
            monitor.mark_stage_done("solver" if copy_all else "sampling")


def run_case(output_dir, request, action="solve", config=None, monitor=None):
    """Run a trusted, self-contained native template with explicit preparation steps."""
    if action not in ("write", "prepare", "solve"):
        raise ValueError("Invalid case action")
    template = str(request["template"])
    if not template.startswith(("/", "~/")):
        source = Path(template).resolve()
        if not source.is_dir() or source == Path(output_dir).resolve():
            raise ValueError("Choose an existing, separate template folder.")
        template = _win_path(source)
    runtime = request.get("runtime", VERSIONS[0])
    plan = dict(template=template, solver=request["solver"],
                steps=request.get("steps", []), settings=request.get("settings", []))
    return execute_case_plan(output_dir, plan, runtime, action, config, monitor)


def execute_case_plan(output_dir, plan, runtime, action, config, monitor, environment=""):
    """Stage generated or imported inputs; only SDK code may supply the environment."""
    cfg = config or WSLConfig(default_timeout=None if action == "solve" else 86400)
    if action not in ("write", "prepare", "solve"):
        raise ValueError("Invalid case action")
    _environment(runtime)
    case_steps.validate_steps(plan["steps"])
    case_steps.validate_steps(plan["settings"])
    if plan["solver"] not in case_steps.SOLVERS:
        raise ValueError("Unknown OpenFOAM solver.")
    root = _new_directory(output_dir)
    with TemporaryDirectory(prefix="bf_case_") as temp:
        file = Path(temp) / "plan.json"
        file.write_text(json.dumps(plan), encoding="utf-8")
        script = (f"nice -n 12 python3 {quote(_win_path(case_steps.__file__))} "
                  f"{quote(_win_path(file))} {action}")
        _run_private(root, environment + script, runtime, cfg, monitor, True)
    meta = dict(runtime=runtime, solver=plan["solver"], stage="written",
                steps=plan["steps"], settings=plan["settings"])
    if action != "write":
        meta.update(stage="prepared", mesh=json.loads((root / "mesh_report.json").read_text()))
    if action == "solve":
        meta.update(stage="solved", times=_times(root))
    return _save(root, meta)


def _empty_set_fields(root, label, identifier):
    """Accept an empty set only when the solver confirms it and names the fields."""
    path = root / "log.series"
    if not path.is_file():
        return {}
    parts = re.split(r"^Time = ([\d.eE+-]+)s?\s*$", path.read_text(errors="replace"),
                     flags=re.M)
    # A sampler can report an empty set at construction or when writing a frame.
    notice = f"Sample set {identifier} has zero points."
    for time, lines in zip(parts[1::2], parts[2::2]):
        if float(time) != float(label) or (notice not in lines and notice not in parts[0]):
            continue
        fields = {}
        for kind, names in re.findall(r"vol(Scalar|Vector)Fields?:[ \t]*([^\n]*)", lines):
            fields.update((k, kind.lower()) for k in names.split())
        return fields
    return {}


def collect_series(root, cloud, labels, region=None):
    """Restore raw sample order, even at invalid points and inside obstacles."""
    base = _resolve_postproc_func_dir(root, "bfProbeSeries", region)
    dst = root / "frames"
    dst.mkdir(exist_ok=True)
    points = [tuple(p) for p in cloud.points]
    min_dist = max(1e-7, min(0.001, max(abs(x) for p in points for x in p) * 1e-5))
    frames = []
    for label in labels:
        path = base / label
        if not path.is_dir() and base.is_dir():
            path = next((d for d in base.iterdir() if TIME_NAME.fullmatch(d.name)
                         and float(d.name) == float(label)), path)
        sampled = (parse_sets_directory(path, set_name=cloud.identifier)
                   if path.is_dir() else SampledSetData())
        keys = set(cloud.fields)
        if keys.intersection(("omegaX", "omegaY", "omegaZ")):
            keys.difference_update(("omegaX", "omegaY", "omegaZ"))
            keys.add("vorticity")
        empty = {} if sampled.points else _empty_set_fields(root, label, cloud.identifier)
        missing = keys.difference(sampled.fields if sampled.points else empty)
        if missing:
            raise ValueError(f"Missing fields {sorted(missing)} at {path}")
        data = align_samples_to_query_points(points, sampled, tolerance=min_dist,
                                             expected_fields=empty)
        fields = {}
        for name in cloud.fields:
            if name in ("omegaX", "omegaY", "omegaZ"):
                idx = "XYZ".index(name[-1])
                fields[name] = [v[idx] for v in data.fields["vorticity"]]
            else:
                fields[name] = data.fields[name]
        result = ProbeResult(cloud.identifier, cloud.points, fields, cloud.mesh, float(label))
        payload = {"probe_results": {cloud.identifier: result.to_dict()}}
        filename = "frames/" + label + ".json"
        (root / filename).write_text(json.dumps(payload, separators=(",", ":"), allow_nan=False),
                                     encoding="utf-8")
        frames.append(dict(time=float(label), file=filename, valid=data.n_valid, total=len(points)))
    return frames


def _needs_coordinate_precision(points):
    """Detect coordinates at risk of collisions with standard six-digit output."""
    rounded = {}
    for point in points:
        xyz = tuple(point)
        if max(map(abs, xyz)) >= 1000:
            return True
        short = tuple(format(c, ".6g") for c in xyz)
        if short in rounded and rounded[short] != xyz:
            return True
        rounded[short] = xyz
    return False


def sample_series(output_dir, request, action="solve", config=None, monitor=None):
    """Sample one ProbeCloud over selected written times, with no solver rerun."""
    if action != "solve":
        raise ValueError("Sampling uses an existing, solved directory.")
    config = config or WSLConfig()
    raw = str(request["case_dir"])
    if raw.startswith("/"):
        # Native ext4 cases stay on ext4, including the large time directories.
        case = Path(wsl_to_win_path(raw, distro=config.distro, use_wslpath=False)).resolve(strict=True)
        native_case = quote(raw)
    else:
        case = Path(raw).resolve(strict=True)
        native_case = quote(_win_path(case))
    cloud = ProbeCloud.from_dict(request["probe_cloud"])
    valid_identifier(cloud.identifier)
    region = request.get("region") or None
    if region:
        valid_identifier(region)
    meta_file = case / INDEX
    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.is_file() else {}
    runtime = request.get("runtime") or meta.get("runtime", VERSIONS[0])
    labels = _times(case, request.get("times", "all"))
    names = list(dict.fromkeys("vorticity" if f in ("omegaX", "omegaY", "omegaZ")
                               else valid_identifier(f) for f in cloud.fields))
    if len(labels) > 1024:
        raise ValueError("Select at most 1024 times in one pass.")
    root = _new_directory(output_dir)
    options = ("-region " + region if region else "") + " -time " + ",".join(labels)
    with TemporaryDirectory(prefix="bf_probes_") as temp:
        write_probe_cloud_dict(temp, [tuple(p) for p in cloud.points], names,
                               func_name="bfProbeSeries", set_name=cloud.identifier,
                               interpolation_scheme=cloud.interpolation_scheme,
                               region=region, dialect=runtime)
        script = [f"src={native_case}", 'cp -r "$src/constant" "$src/system" "$src/0" .',
                  'for t in ' + " ".join(labels) + '; do cp -r "$src/$t" .; done',
                  f"cp -r {quote(_win_path(Path(temp) / 'system'))}/. system/"]
        if _needs_coordinate_precision(cloud.points):
            # Only the private sampler copy is changed. The saved solution,
            # controlDict and time precision in the original case stay intact.
            script.append("foamDictionary system/controlDict -entry writePrecision "
                          "-set 15 -writePrecision 15 > log.precision")
        if "vorticity" in names:
            script.append(f"nice -n 12 foamPostProcess {options} -func vorticity 2>&1 | tee log.curl")
        script.append(f"nice -n 12 foamPostProcess {options} -func bfProbeSeries 2>&1 | tee log.series")
        _run_private(root, "\n".join(script), runtime, config, monitor, False)
    frames = collect_series(root, cloud, labels, region)
    return _save(root, dict(stage="sampled", frames=frames, region=region, runtime=runtime,
                            sampler=cloud.identifier, fields=cloud.fields), "bf_series.json")


def execute_workflow(worker, request_file, output_dir, action, distro, ui, output_file, timeout=None):
    """Run a manifest-tracked OpenFOAM workflow worker and emit JSON status."""
    request = json.loads(Path(request_file).read_text(encoding="utf-8-sig"))
    # A physical day can require several wall-clock days on an original grid.
    # Keep the explicit monitor stop controls available during native solves.
    long_solve = worker is run_case or getattr(worker, "long_solve", False)
    if timeout is None and (action != "solve" or not long_solve):
        timeout = 86400
    if timeout is not None and (not math.isfinite(timeout) or timeout <= 0):
        raise ValueError("The WSL timeout must be a positive number of seconds.")
    config = WSLConfig(distro=distro, default_timeout=timeout)
    monitor = ExecutionMonitor(case_dir=output_dir, solver_label=worker.__name__,
                               dialect=request.get("runtime") or VERSIONS[0], distro=distro)
    return run_with_ui(monitor, ui, lambda: worker(output_dir, request, action, config, monitor),
                       output_file=output_file)
