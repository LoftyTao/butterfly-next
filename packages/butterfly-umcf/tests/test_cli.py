"""CLI tests for ``butterfly umcf`` Click command group."""
from __future__ import annotations

import json
from pathlib import Path
from click.testing import CliRunner
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from butterfly.boundarycondition import WallBC
from butterfly.cli import main as butterfly_main
from butterfly.model import Model
from butterfly.surface import BoundarySurface


def _save_sample_model(path: Path) -> Path:
    surf = BoundarySurface(
        "ground",
        Face3D([Point3D(0, 0, 0), Point3D(10, 0, 0), Point3D(10, 10, 0), Point3D(0, 10, 0)]),
        WallBC(),
        surface_type="Ground",
    )
    model = Model("cli_umcf_test", surfaces=[surf], study_type="umcf")
    model.properties.umcf.water_surface.add_surface("pond", ["ground"], temperature=294.0)
    bfjson = model.to_bfjson(str(path), name="cli_umcf_test")
    return Path(bfjson)


def test_cli_umcf_registered_and_write_and_wind_rose(tmp_path: Path):
    runner = CliRunner()
    res_help = runner.invoke(butterfly_main, ["umcf", "--help"])
    assert res_help.exit_code == 0
    for cmd in ("write", "run", "calc-lai", "wind-rose", "check-solver"):
        assert cmd in res_help.output

    bfjson_path = _save_sample_model(tmp_path)

    case_dir = tmp_path / "case_out"
    res_write = runner.invoke(
        butterfly_main,
        ["umcf", "write", str(bfjson_path), "--case-dir", str(case_dir)],
    )
    assert res_write.exit_code == 0, res_write.output
    payload = json.loads(res_write.output)
    assert payload["solver"] == "urbanMicroclimate"
    assert payload["multi_region"] is False
    assert (case_dir / "system" / "controlDict").is_file()
    assert (case_dir / "0" / "w").is_file()
    assert (case_dir / "constant" / "waterSurfaceProperties").is_file()

    rose_dir = tmp_path / "rose_out"
    res_rose = runner.invoke(
        butterfly_main,
        ["umcf", "wind-rose", str(bfjson_path), "--output-dir", str(rose_dir), "-n", "4"],
    )
    assert res_rose.exit_code == 0, res_rose.output
    rose_payload = json.loads(res_rose.output)
    assert rose_payload["mode"] == "cylindrical_zero_remesh"
    assert len(rose_payload["cases"]) == 4


def test_cli_umcf_run_mesh_backend_and_legacy_no_block_mesh(tmp_path: Path, monkeypatch):
    import butterfly_umcf.cli as umcf_cli
    from butterfly_openfoam.wsl import CommandResult

    case_dir = tmp_path / "run_case"
    case_dir.mkdir()

    calls: list[dict] = []

    def _fake_run_umcf_case(cdir, **kwargs):
        calls.append({"case_dir": cdir, **kwargs})
        return (
            CommandResult(
                command="foamRun -solver urbanMicroclimate",
                returncode=0,
                stdout="",
                stderr="",
                duration_seconds=0.1,
            ),
            {"Ux": [1e-4]},
        )

    monkeypatch.setattr(umcf_cli, "run_umcf_case", _fake_run_umcf_case)
    runner = CliRunner()

    # Default -> mesh_backend="auto"
    r1 = runner.invoke(butterfly_main, ["umcf", "run", str(case_dir)])
    assert r1.exit_code == 0, r1.output
    assert calls[-1]["mesh_backend"] == "auto"

    # Explicit --mesh-backend snappyHexMesh
    r2 = runner.invoke(
        butterfly_main, ["umcf", "run", str(case_dir), "--mesh-backend", "snappyHexMesh"]
    )
    assert r2.exit_code == 0, r2.output
    assert calls[-1]["mesh_backend"] == "snappyHexMesh"

    # Explicit --mesh-backend none
    r3 = runner.invoke(
        butterfly_main, ["umcf", "run", str(case_dir), "--mesh-backend", "none"]
    )
    assert r3.exit_code == 0, r3.output
    assert calls[-1]["mesh_backend"] == "none"

    # Legacy --no-block-mesh maps cleanly to mesh_backend="none"
    r4 = runner.invoke(butterfly_main, ["umcf", "run", str(case_dir), "--no-block-mesh"])
    assert r4.exit_code == 0, r4.output
    assert calls[-1]["mesh_backend"] == "none"
    assert calls[-1]["run_block_mesh"] is False
    p4 = json.loads(r4.output)
    assert p4["multi_region"] is False
    assert p4["solver"] == "urbanMicroclimate"


def test_cli_umcf_write_and_run_report_multi_region_true(tmp_path: Path, monkeypatch):
    from butterfly.geometry import BoundingBox3D
    from butterfly.zone import Zone
    import butterfly_openfoam.multiregion as bf_mr
    from butterfly_openfoam.wsl import CommandResult

    # Build a multi-region UMCF model (.bfjson) with solid building zone
    surf = BoundarySurface(
        "ground",
        Face3D([Point3D(0, 0, 0), Point3D(10, 0, 0), Point3D(10, 10, 0), Point3D(0, 10, 0)]),
        WallBC(),
        surface_type="Ground",
    )
    model = Model("cli_umcf_mr", surfaces=[surf], study_type="umcf")
    model.properties.umcf.multi_region = True
    model.add_zone(
        Zone(
            "building",
            role="solid_building",
            bounding_box=BoundingBox3D(Point3D(2, 2, 0), Point3D(4, 4, 3)),
        )
    )
    bfjson_path = Path(model.to_bfjson(str(tmp_path), name="cli_umcf_mr"))

    def _fake_write_mr(m, cdir, *, dialect="foundation_v13", write_mesh_files=True):
        out = Path(cdir)
        (out / "system").mkdir(parents=True, exist_ok=True)
        (out / "system" / "controlDict").write_text(
            "regionSolvers\n{\n    air urbanMicroclimate;\n    building solid;\n}\n",
            encoding="utf-8",
        )
        return out

    mr_run_calls: list[dict] = []

    def _fake_run_mr(cdir, *, run_mesh=True, n_processors=1, config=None, cleanup_staged=True, timeout=None):
        mr_run_calls.append({"case_dir": Path(cdir), "run_mesh": run_mesh, "n_processors": n_processors})
        return (
            CommandResult(
                command="foamMultiRun",
                returncode=0,
                stdout="",
                stderr="",
                duration_seconds=0.2,
            ),
            {"h": [1e-4]},
        )

    monkeypatch.setattr(bf_mr, "write_multiregion_case", _fake_write_mr)
    monkeypatch.setattr(bf_mr, "run_multiregion_case", _fake_run_mr)

    runner = CliRunner()
    mr_case_dir = tmp_path / "mr_case_out"
    res_write = runner.invoke(
        butterfly_main,
        ["umcf", "write", str(bfjson_path), "--case-dir", str(mr_case_dir)],
    )
    assert res_write.exit_code == 0, res_write.output
    write_payload = json.loads(res_write.output)
    assert write_payload["multi_region"] is True
    assert write_payload["solver"] == "foamMultiRun"
    assert (mr_case_dir / "constant" / "air" / "solarLoadProperties").is_file()
    assert (mr_case_dir / "0" / "air" / "w").is_file()

    # Now `butterfly umcf run` auto-detects regionSolvers and runs foamMultiRun
    res_run = runner.invoke(
        butterfly_main,
        ["umcf", "run", str(mr_case_dir), "--mesh-backend", "none", "-n", "2"],
    )
    assert res_run.exit_code == 0, res_run.output
    run_payload = json.loads(res_run.output)
    assert run_payload["ok"] is True
    assert run_payload["multi_region"] is True
    assert run_payload["solver"] == "foamMultiRun"
    assert len(mr_run_calls) == 1
    assert mr_run_calls[0]["run_mesh"] is False
    assert mr_run_calls[0]["n_processors"] == 2
