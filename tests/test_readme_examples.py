"""Execute the published quick starts in fresh directories, without touching user cases."""
import json
import math
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

import click
import pytest

from butterfly.cli import main
from butterfly_schema.cli import main as schema_main
from butterfly_schema.model import Model


ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / "README.md", *ROOT.glob("packages/*/README.md"), *ROOT.glob("examples/**/README.md"),
        *ROOT.glob("tools/**/README.md")]
PYTHON = r".\.venv\Scripts\python.exe "
EXAMPLE = re.compile(r"<!-- example:([\w-]+) -->\n```(python|powershell)\n(.*?)\n```", re.S)


def _block(name, package=None):
    parent = ROOT / "packages" / ("butterfly-" + package) if package else ROOT
    text = (parent / "README.md").read_text(encoding="utf-8")
    (block,) = [(lang, body) for key, lang, body in EXAMPLE.findall(text) if key == name]
    return block


def _python(name, package=None):
    lang, body = _block(name, package)
    assert lang == "python"
    namespace = {}
    exec(compile(body, f"README.md#{name}", "exec"), namespace)
    return namespace


def _commands(name, package=None):
    lang, body = _block(name, package)
    assert lang == "powershell"
    for line in body.splitlines():
        assert line.startswith(PYTHON), line
        args = shlex.split(line[len(PYTHON):])
        if args[0] == "examples/openfoam/quickstart.py":
            args[0] = str(ROOT / args[0])
        else:
            assert args[:2] in (["-m", "butterfly"], ["-m", "butterfly_schema"])
        run = subprocess.run(
            [sys.executable, "-B", *args], text=True, encoding="utf-8", capture_output=True,
            env={**os.environ, "PYTHONUTF8": "1"}, timeout=600,
        )
        assert run.returncode == 0, f"{line}\n{run.stdout[-2000:]}\n{run.stderr[-2000:]}"
        yield run.stdout


def _report(stdout):
    # Progress lines can precede the CLI's final JSON report.
    return json.loads(stdout[stdout.index("{\n"):])


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(ROOT))
    return tmp_path / "runs"


@pytest.fixture
def wind(workspace):
    _python("wind")
    list(_commands("wind-write"))
    return workspace


@pytest.fixture
def extensions(workspace):
    list(_commands("inputs"))
    list(_commands("extensions-write"))
    return workspace


def test_wind_model_and_sampling(wind):
    model = _read(wind / "urban_wind_demo/urban_wind_demo.bfjson")
    building = [s["geometry"]["boundary"] for s in model["surfaces"] if s["surface_type"] == "Building"]
    assert len(building) == 6
    assert {tuple(pt) for face in building for pt in face} == {
        (x, y, z) for x in (0, 10) for y in (0, 10) for z in (0, 10)
    }
    domain = model["mesh_settings"]["block_mesh"]
    post = model["post_process"]
    points = post["probe_clouds"][0]["points"]
    assert len(points) == 3
    for point in points:
        assert all(domain["min_point"][a] < point[a] < domain["max_point"][a] for a in "xyz")
        assert point["z"] == domain["min_point"]["z"] + 1.5
        assert not all(0 <= point[a] <= 10 for a in "xyz")
    assert post["cutting_planes"][0]["origin"]["z"] == points[0]["z"]
    system = wind / "of_case/system"
    assert (system / "snappyHexMeshDict").is_file()
    assert "probes" not in (system / "controlDict").read_text(encoding="utf-8").lower()


def test_extension_cases_and_honeybee_conversion(extensions):
    for name in ("classroom", "umcf_demo", "office"):
        Model.model_validate_json((extensions / (name + ".bfjson")).read_bytes())
    assert (extensions / "classroom_cf/0/CO2").is_file()
    assert (extensions / "umcf_case/constant/waterSurfaceProperties").is_file()
    assert len(_read(extensions / "office.bfjson")["surfaces"]) == 6
    for name in ("carbonfly", "umcf"):
        assert _block(name + "-run", name) == _block(name + "-run")
    assert _block("carbonfly-write", "carbonfly")[1] in _block("extensions-write")[1]
    mesh, *solve = _block("wind-run")[1].splitlines()
    assert _block("openfoam", "openfoam")[1].splitlines()[-1] == mesh
    assert _block("openfoam-solve", "openfoam")[1].splitlines() == solve


def test_carbonfly_sdk(workspace):
    ns = _python("carbonfly-sdk", "carbonfly")
    assert ns["iaq"].n_valid == 2
    assert ns["manikin"].surfaces and math.isfinite(ns["comfort"]["set"])
    Model.model_validate_json((workspace / "classroom.bfjson").read_bytes())


@pytest.mark.parametrize("package", ["core", "schema", "honeybee"])
def test_package_cli_examples(workspace, package):
    list(_commands(package, package))
    if package == "schema":
        assert _read(workspace / "schema.json")
        assert _read(workspace / "openapi.json")["openapi"]
    else:
        name = "solar_coupled" if package == "honeybee" else "office"
        Model.model_validate_json((workspace / (name + ".bfjson")).read_bytes())


def test_readme_cli_flags_and_local_links():
    for doc in DOCS:
        text = doc.read_text(encoding="utf-8")
        for link in re.findall(r"\]\(([^)]+)\)", text):
            target = link.split("#", 1)[0]
            if target and "://" not in target and not target.startswith("mailto:"):
                assert (doc.parent / target).exists(), (doc, link)
        for module, tail in re.findall(r"^.*? -m (butterfly(?:_schema)?) (.+)$", text, re.M):
            args = shlex.split(tail)
            command = main if module == "butterfly" else schema_main
            while isinstance(command, click.Group):
                name = args.pop(0)
                assert name in command.commands, (doc, tail)
                command = command.commands[name]
            options = {flag for p in command.params for flag in p.opts + p.secondary_opts}
            for arg in args:
                if arg.startswith("-"):
                    assert arg.split("=")[0] in options, (doc, tail, arg)


@pytest.mark.wsl_live
def test_wind_mesh_solve_and_postprocess(wind):
    commands = _commands("wind-run")
    assert _report(next(commands))["passed"]
    list(_commands("mesh-inspect", "openfoam"))
    assert _read(wind / "checkmesh.json")["quality"]["passed"]
    assert _read(wind / "mesh_preview.json")["slice"]["n_edges"] > 0
    report = _report(next(commands))
    assert report["ok"] and report["convergence_iterations"]
    list(commands)
    result = _read(wind / "wind_results.json")
    fields = result["probe_results"]["pedestrian_line"]["fields"]
    assert len(fields["U"]) == len(fields["p"]) == 3
    assert all(len(v) == 3 and all(map(math.isfinite, v)) for v in fields["U"])
    assert all(map(math.isfinite, fields["p"]))
    assert result["surface_results"] == ["slice_z15"]
    plane = result["mesh_results"]["slice_z15"]
    assert plane["mesh"]["vertices"] and plane["mesh"]["faces"]
    assert plane["fields"]["U"] and plane["fields"]["p"]


@pytest.mark.wsl_live
def test_classroom_solve_and_comfort(extensions):
    list(_commands("carbonfly-run"))
    result = _read(extensions / "classroom_results.json")
    assert result["co2_ppm"] == pytest.approx([500, 500], abs=5)
    assert result["iaq"]["n_valid"] == result["comfort"]["n_valid"] == 2
    assert all(map(math.isfinite, result["comfort"]["set_c"]))
    _python("probe-export", "honeybee")
    list(_commands("probe-comfort", "honeybee"))
    for name, field in (("pmv", "pmv"), ("utci", "utci_c")):
        values = _read(extensions / (name + ".json"))[field]
        assert len(values) == 2 and all(map(math.isfinite, values))


@pytest.mark.wsl_live
def test_water_channel_solver(extensions):
    report = _report(next(_commands("umcf-run")))
    assert report["ok"] and float(report["result_time"]) > 0
    result = extensions / "umcf_case" / report["result_time"]
    for field in ("U", "T", "w"):
        assert any((result / (field + ext)).is_file() for ext in ("", ".gz"))
