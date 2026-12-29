"""A small, explicit vocabulary for preparing native OpenFOAM case folders.

Also executed by python3 inside WSL. This module uses only the standard library.
An operation is an argv list or a file operation in an isolated, fresh copy.
Nothing is passed to a shell. A case's own OpenFOAM dictionaries must be trusted.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import subprocess

TOOLS = frozenset((
    "blockMesh", "surfaceFeatures", "snappyHexMesh", "extrudeMesh", "createPatch",
    "changeDictionary", "splitMeshRegions", "topoSet", "setFields", "createZones",
    "renumberMesh", "checkMesh", "potentialFoam", "faceAgglomerate", "viewFactorsGen",
    "calcLAI", "solarRayTracingGen",
))
SOLVERS = ("incompressibleFluid", "fluid", "isothermalFluid", "multicomponentFluid",
           "urbanMicroclimate", "bfUrbanHAM", "foamMultiRun")
NAME = re.compile(r"[A-Za-z_][A-Za-z_0-9.-]*\Z")


def _name(token):
    if not NAME.fullmatch(token) or ".." in token:
        raise ValueError("Expected one OpenFOAM name, got " + token)
    return token


def _relative(path):
    posix = PurePosixPath(path)
    if (not posix.parts or posix.is_absolute() or
            posix.parts[0] not in ("system", "constant", "0")
            and not posix.parts[0].isdecimal()):
        raise ValueError("Use a relative case path: " + path)
    if any(not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", v) or ".." in v for v in posix.parts):
        raise ValueError("Invalid case path: " + path)
    return str(posix)


def _number(text):
    value = float(text)
    if not math.isfinite(value) or not re.fullmatch(r"[.0-9+eE-]+", text):
        raise ValueError("Expected a finite number")
    return value


def parse_step(line):
    """Validate *all* arguments, including dictionary and region names."""
    args = shlex.split(line)
    if not args:
        raise ValueError("Empty preparation step")
    op = args[0]
    if op in TOOLS:
        i = 1
        while i < len(args):
            flag = args[i]
            i += 1
            if flag in ("-overwrite", "-cellZones", "-allRegions", "-allGeometry",
                        "-allTopology", "-writeSets", "-noFunctionObjects"):
                continue
            if flag in ("-region", "-dict") and i < len(args):
                if flag == "-dict":
                    _relative(args[i])
                else:
                    _name(args[i])
                i += 1
            else:
                raise ValueError("Unsupported tool option: " + flag)
    elif op in ("copy", "move") and len(args) == 3:
        a, b = map(_relative, args[1:])
        if a == b or a.startswith(b + "/") or b.startswith(a + "/"):
            raise ValueError("Case copy paths must be disjoint.")
    elif op == "set" and len(args) == 4:
        _relative(args[1])
        for part in args[2].split("/"):
            _name(part)
        _number(args[3])
    elif op == "uniform" and len(args) in (3, 5):
        if not _relative(args[1]).startswith("0/"):
            raise ValueError("Use an initial scalar or vector field under 0/.")
        for token in args[2:]:
            _number(token)
    elif op == "hydrostatic" and len(args) == 5:
        _name(args[1])
        values = [_number(v) for v in args[2:]]
        if values[1] <= 0:
            raise ValueError("Density must be positive")
    else:
        raise ValueError("Unknown preparation step or argument count: " + line)
    return args


def validate_steps(steps):
    """Validate and tokenize ordered native OpenFOAM case preparation steps."""
    if not isinstance(steps, list) or not all(isinstance(s, str) for s in steps):
        raise ValueError("Expected a list of preparation lines")
    return [parse_step(s) for s in steps]


def _local(path):
    path = Path(_relative(path))
    if not path.resolve().is_relative_to(Path.cwd()):
        raise ValueError("Case path leaves the work directory")
    return path


def _copy(src, dst, move=False):
    if src.is_symlink() or (src.is_dir() and any(f.is_symlink() for f in src.rglob("*"))):
        raise ValueError("Only self-contained case assets can be staged: " + str(src))
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        if move and dst.exists():
            raise FileExistsError("Choose an empty destination for " + str(dst))
        if move:
            src.rename(dst)
        else:
            shutil.copytree(src, dst, dirs_exist_ok=True)
    elif src.is_file():
        if move:
            src.rename(dst)
        else:
            shutil.copyfile(src, dst)
    else:
        raise FileNotFoundError(src)


def _run(args, log, stream=False):
    print("+", *args, flush=True)
    with log.open("wb") as sink:
        if stream:
            # Keep the full log on ext4. Report only progress and residuals to
            # the UI instead of buffering the entire multi-region run in RAM.
            with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT) as proc:
                for line in proc.stdout:
                    sink.write(line)
                    if (line.startswith((b"ExecutionTime", b"Time = ", b"Internal iteration",
                                         b"--> FOAM", b"End", b"Min/max T:"))
                            or b"Solving for Ux," in line or b"Solving for p," in line):
                        print(line.decode(errors="replace").rstrip(), flush=True)
                code = proc.wait()
        else:
            code = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=sink,
                                  stderr=subprocess.STDOUT, check=False).returncode
    if code:
        with log.open("rb") as source:
            source.seek(max(0, log.stat().st_size - 2200))
            raise RuntimeError(f"{log} exited {code}\n" + source.read().decode(errors="replace"))


def _hydrostatic(region, pressure, density, gravity):
    """Initialise a uniform-density column, with z=0 as the reference datum."""
    subdir = [] if region == "default" else [region]
    folder = Path("0", *subdir)
    opts = ["-region", region] if subdir else []
    _run(["foamPostProcess", *opts, "-func", "writeCellCentres", "-time", "0"],
         Path("log.centres." + region))
    path = folder / "Ccz"
    data = (path.read_text() if path.is_file() else
            gzip.decompress(path.with_suffix(".gz").read_bytes()).decode())
    values = data.split("internalField", 1)[1].split("(", 1)[1].split(")", 1)[0].split()
    p = "\n".join("%.12g" % (pressure + density * gravity * float(z)) for z in values)
    field = folder / "p"
    replacement = "internalField nonuniform List<scalar>\n%d\n(\n%s\n);" % (len(values), p)
    text, n = re.subn(r"^internalField[^;]*;", replacement, field.read_text(), flags=re.M)
    if n != 1:
        raise ValueError("Expected one internalField in " + str(field))
    field.write_text(text)
    for name in ("C", "Ccx", "Ccy", "Ccz"):
        for suffix in ("", ".gz"):
            (folder / (name + suffix)).unlink(missing_ok=True)


def _operate(args, index):
    op = args[0]
    if op in ("copy", "move"):
        _copy(_local(args[1]), _local(args[2]), op == "move")
    elif op == "hydrostatic":
        _hydrostatic(args[1], *map(float, args[2:]))
    else:
        if op == "set":
            args = ["foamDictionary", args[1], "-entry", args[2], "-set", args[3]]
        elif op == "uniform":
            field = args[2] if len(args) == 3 else "(" + " ".join(args[2:]) + ")"
            args = ["foamDictionary", args[1], "-entry", "internalField",
                    "-set", "uniform " + field]
        if op in ("set", "uniform"):
            # foamDictionary otherwise rounds every edited scalar to 6 significant digits.
            args.extend(["-writePrecision", "15"])
        _run(args, Path("log.%03d.%s" % (index, op)))


def prepare(plan, action):
    """Execute validated case preparation steps on a private working copy."""
    source = Path(plan["template"]).expanduser().resolve(strict=True)
    solver = plan["solver"]
    if solver not in SOLVERS:
        raise ValueError("Choose a supported OpenFOAM solver")
    settings, steps = validate_steps(plan["settings"]), validate_steps(plan["steps"])
    if any(s[0] != "set" for s in settings):
        raise ValueError("Settings accept numeric dictionary overrides only.")
    if any(Path.cwd().iterdir()) or Path.cwd().is_relative_to(source):
        raise FileExistsError("Use a separate, empty staging directory")
    for name in ("0", "constant", "system"):
        _copy(source / name, Path(name))
    execute_steps(solver, settings, steps, action)


def execute_steps(solver, settings, steps, action):
    """Execute validated operations in a freshly written case."""
    for i, args in enumerate(settings):
        _operate(args, i)
    if action == "write":
        return
    for i, args in enumerate(steps, len(settings)):
        _operate(args, i)
    regions = [p.parent.name for p in sorted(Path("constant").glob("*/polyMesh"))]
    if Path("constant/polyMesh").is_dir():
        regions.insert(0, "default")
    if not regions:
        raise ValueError("No polyMesh found. Supply the required preparation steps.")
    report = {}
    for region in regions:
        _name(region)
        arg = ["-region", region] if region != "default" else []
        log = Path("log.checkMesh." + region)
        _run(["checkMesh", *arg], log)
        text = log.read_text(errors="replace")
        report[region] = dict(cells=int(re.search(r"\bcells:\s+(\d+)", text)[1]),
                              passed="Mesh OK." in text)
    Path("mesh_report.json").write_text(json.dumps(report, indent=2))
    if action == "solve":
        invocation = ([solver] if solver in ("foamMultiRun", "bfUrbanHAM")
                      else ["foamRun", "-solver", solver])
        _run(invocation, Path("log." + invocation[0]), True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("request", type=Path)
    parser.add_argument("action", choices=("write", "prepare", "solve"))
    options = parser.parse_args()
    prepare(json.loads(options.request.read_text(encoding="utf-8-sig")), options.action)
