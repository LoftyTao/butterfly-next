"""Directional study lifecycle with real case writers and deterministic solver doubles."""
import json
import math
from types import SimpleNamespace

from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D
import pytest

from butterfly.boundarycondition import ABLInletBC, WallBC
from butterfly.mesh import MeshSettings, SnappyHexMeshSettings
from butterfly.model import Model
from butterfly.probe import PostProcessSettings, ProbeCloud
from butterfly.result import ProbeResult
from butterfly.resultio import WindResults, read_result_source
from butterfly.solver import OutdoorWindRecipe
from butterfly.surface import BoundarySurface
from butterfly_umcf import WindRoseSettings, study
from butterfly_umcf.windrose import direction_label, directional_model


def queries(z=1.5):
    grid = ProbeCloud("walk", [Point3D(0, 0, z), Point3D(9, 2, z)], fields=["U"])
    return PostProcessSettings(probe_clouds=[grid])


@pytest.fixture
def site():
    wall = BoundarySurface("wall_a", Face3D([
        Point3D(-1, -2, 0), Point3D(4, -2, 0), Point3D(4, -2, 4), Point3D(-1, -2, 4)]),
        WallBC(), surface_type="Building")
    model = Model("plaza", surfaces=[wall], post_process=queries(),
                  mesh_settings=MeshSettings(snappy_hex_mesh=SnappyHexMeshSettings()),
                  solver_settings=OutdoorWindRecipe(end_time=240).to_solver_settings())
    model.properties.umcf.wind_rose = WindRoseSettings([270, 0, 22.5], reference_velocity=6)
    return model


@pytest.fixture
def calls(monkeypatch):
    state = SimpleNamespace(mesh=0, solve=0, sample=0, fail=None, stop=None, quality=True)

    def mesh(case, **kwargs):
        state.mesh += 1
        poly = case / "constant/polyMesh"
        poly.mkdir()
        for name in ("points", "faces", "owner", "neighbour", "boundary"):
            (poly / name).write_text(name)
        return SimpleNamespace(passed=state.quality, n_cells=20, to_dict=lambda: {
            "passed": state.quality, "n_cells": 20})

    def solve(model, case, engine, cfg, monitor, run_calc_lai):
        assert engine == "openfoam"
        assert (case / "constant/polyMesh/points").exists()
        assert "probes" not in (case / "system/controlDict").read_text()
        state.solve += 1
        if state.solve == state.fail:
            raise RuntimeError("artificial failure")
        for time in ("120", "240"):
            output = case / time
            output.mkdir()
            (output / "U").write_text(model.identifier + time)
        return SimpleNamespace(aborted=False, stage_stopped=False, duration_seconds=2,
                               early_stopped=state.stop == state.solve,
                               raise_for_status=lambda: None), {"Ux": [0.2, 0.004]}

    def sample(model, case, time, cfg):
        state.sample += 1
        probe = model.post_process.probe_clouds[0]
        speed = 3 if "dir_270" in model.identifier else 4
        result = ProbeResult(probe.identifier, probe.points,
                             {"U": [(speed, 0, 0), None]}, time_step=float(time.name))
        return {"probe_results": {"walk": result.to_dict()}, "mesh_results": {},
                "streamline_results": {}}

    monkeypatch.setattr(study, "run_meshing", mesh)
    monkeypatch.setattr(study, "_solve", solve)
    monkeypatch.setattr(study, "_sample_case", sample)
    return state


def test_reuse_extend_and_invalidate(site, tmp_path, calls):
    original = site.to_dict()
    first = study.run_wind_study(site, tmp_path)
    assert first["status"] == "complete"
    assert [r["direction"] for r in first["cases"]] == [270, 0, 22.5]
    assert [r["mesh_reused"] for r in first["cases"]] == [False, True, True]
    assert all(r["final_residuals"]["Ux"] == 0.004 for r in first["cases"])
    assert calls.mesh == 1 and calls.solve == 3 and site.to_dict() == original
    same = study.run_wind_study(site, tmp_path, allow_mesh=False)
    assert same["study_id"] == first["study_id"]
    assert all(r["reused"] for r in same["cases"])
    site.post_process = queries(3)
    extra = study.run_wind_study(site, tmp_path, settings=WindRoseSettings([22.5, 90, 270], 6))
    assert [r["reused"] for r in extra["cases"]] == [True, False, True]
    assert calls.mesh == 1 and calls.solve == 4
    # A modified or missing time directory can never be considered a completed case.
    case = tmp_path / first["cases"][1]["case"]
    (case / "240/U").write_text("changed")
    repaired = study.run_wind_study(site, tmp_path)
    assert [r["reused"] for r in repaired["cases"]] == [True, False, True]
    assert repaired["cases"][1]["case"] != first["cases"][1]["case"]
    assert (case / "240/U").read_text() == "changed"
    assert calls.mesh == 1 and calls.solve == 5
    study.run_wind_study(site, tmp_path, settings=WindRoseSettings([0], 7))
    assert calls.mesh == 1 and calls.solve == 6
    site.mesh_settings.snappy_hex_mesh.n_cells_between_levels += 1
    with pytest.raises(RuntimeError, match="checked wind-study mesh"):
        study.run_wind_study(site, tmp_path, allow_mesh=False)
    study.run_wind_study(site, tmp_path)
    assert calls.mesh == 2 and calls.solve == 9


def test_resume_after_failure_stop_and_quality_gate(site, tmp_path, calls):
    calls.quality = False
    with pytest.raises(RuntimeError, match="checkMesh"):
        study.run_wind_study(site, tmp_path)
    assert calls.solve == 0
    calls.quality = True
    calls.fail = 2
    with pytest.raises(RuntimeError, match="artificial failure"):
        study.run_wind_study(site, tmp_path)
    interrupted = json.loads((tmp_path / "wind_study.json").read_text())
    assert [r["status"] for r in interrupted["cases"]] == ["complete", "failed", "pending"]
    with pytest.raises(ValueError, match="Incomplete study"):
        study.sample_wind_study(tmp_path)
    calls.stop = 3
    stopped = study.run_wind_study(site, tmp_path)
    assert stopped["status"] == "stopped" and stopped["cases"][1]["status"] == "stopped"
    final = study.run_wind_study(site, tmp_path)
    assert [r["reused"] for r in final["cases"]] == [True, False, False]
    assert calls.mesh == 2 and calls.solve == 5
    with study._study_lock(tmp_path):
        with pytest.raises(RuntimeError, match="already running"):
            study.run_wind_study(site, tmp_path)
        with pytest.raises(RuntimeError, match="already running"):
            study.sample_wind_study(tmp_path)


def test_saved_results_and_independent_resampling(site, tmp_path, calls):
    first = study.run_wind_study(site, tmp_path)
    ident = first["study_id"]
    a = study.sample_wind_study(tmp_path, study_id=ident)
    assert calls.sample == 3
    b = study.sample_wind_study(tmp_path / "wind_study.json")
    assert a["sample_id"] == b["sample_id"] and all(r["reused"] for r in b["cases"])
    original = tmp_path / ("wind_results_" + a["sample_id"][:16] + ".json")
    c = study.sample_wind_study(tmp_path, samplers=queries(2.5))
    assert c["sample_id"] != a["sample_id"] and calls.sample == 6
    assert next(read_result_source(str(original)).probes()).points[0].z == 1.5
    assert next(read_result_source(str(tmp_path)).probes()).points[0].z == 2.5
    earlier = study.sample_wind_study(tmp_path, time="120")
    assert calls.sample == 9 and all(r["time"] == "120" for r in earlier["cases"])
    assert calls.mesh == 1 and calls.solve == 3
    out = tmp_path / "share.wind.json"
    packed = study.pack_wind_results(tmp_path, out)
    assert all("file" not in item for item in packed["cases"])
    assert str(tmp_path) not in out.read_text()
    loaded = read_result_source(out.read_text())
    assert isinstance(loaded, WindResults) and loaded.directions == [270, 0, 22.5]
    assert loaded.statistic(None, "U", "max", None)[2] == [0, None]
    assert loaded.statistic("walk", "Uxy", "mean", None)[1] == [11 / 3, None]
    missing = tmp_path / earlier["cases"][1]["file"]
    missing.write_text("{}")
    with pytest.raises(ValueError, match="changed on disk"):
        read_result_source(str(tmp_path)).data(0)
    study.sample_wind_study(tmp_path, time="120")
    assert calls.sample == 10
    study.run_wind_study(site, tmp_path, write_only=True)
    again = study.run_wind_study(site, tmp_path, write_only=True)
    assert all(r["reused"] for r in again["cases"])
    assert read_result_source(str(tmp_path)).directions == loaded.directions
    forced = study.run_wind_study(site, tmp_path, force=True)
    assert forced["study_id"] != ident and calls.solve == 6
    with pytest.raises(ValueError, match="different study"):
        study.sample_wind_study(tmp_path, study_id=ident)
    with pytest.raises(ValueError, match="complete samples"):
        read_result_source(str(tmp_path))
    assert next(read_result_source(str(original)).probes()).time_step == 240


@pytest.mark.parametrize("angle", [0, 22.5, 90, 180, 270])
@pytest.mark.parametrize("cylindrical", [True, False])
def test_world_geometry_and_inlet_direction(site, angle, cylindrical):
    wr = WindRoseSettings([angle], use_cylindrical_domain=cylindrical)
    model = directional_model(site, wr, angle)
    assert model.surfaces[0].geometry == site.surfaces[0].geometry
    assert model.post_process.to_dict() == site.post_process.to_dict()
    assert len(model.identifier) <= 64 and model.properties.umcf.wind_rose is None
    inlets = [s.boundary_condition for s in model.surfaces if isinstance(s.boundary_condition, ABLInletBC)]
    assert inlets
    for bc in inlets:
        assert bc.flow_direction.x == pytest.approx(-math.sin(math.radians(angle)), abs=1e-9)
        assert bc.flow_direction.y == pytest.approx(-math.cos(math.radians(angle)), abs=1e-9)


def test_duplicate_angles_and_precise_labels():
    for angles in ([0, 360], [-90, 270], [math.inf], [math.nan], []):
        with pytest.raises(ValueError):
            WindRoseSettings(angles)
    assert direction_label(22.5) == "dir_022.5"
    assert direction_label(0.0) != direction_label(1e-12)
    assert direction_label(22.5) != direction_label(22.50000000001)


@pytest.mark.wsl_live
def test_two_real_sectors_one_mesh_and_independent_probes(tmp_path):
    from butterfly.mesh import BlockMeshSettings
    from butterfly_openfoam.wsl import WSLConfig, detect_environment
    from butterfly_umcf.windrose import build_cylindrical_sector_surfaces

    env = detect_environment(WSLConfig())
    if not env.wsl_available or not env.openfoam_available:
        pytest.skip("WSL2 OpenFOAM v13 unavailable")
    boundaries, _, _ = build_cylindrical_sector_surfaces(
        (0, 0, 0), radius=18, height=12, n_sectors=12)
    model = Model(
        "sector_smoke", surfaces=boundaries,
        mesh_settings=MeshSettings(backend="blockMesh",
                                   block_mesh=BlockMeshSettings((-18, -18, 0), (18, 18, 12), 2)),
        solver_settings=OutdoorWindRecipe(end_time=30).to_solver_settings())
    model.properties.umcf.wind_rose = WindRoseSettings([0, 90])
    first = study.run_wind_study(model, tmp_path)
    assert first["status"] == "complete"
    assert [sample["mesh_reused"] for sample in first["cases"]] == [False, True]
    assert len({sample["mesh_digest"] for sample in first["cases"]}) == 1
    grid = ProbeCloud("site", [(0, 0, 5), (80, 0, 5), (0, 0, 8)], fields=("U", "p"))
    query = PostProcessSettings(probe_clouds=[grid])
    study.sample_wind_study(tmp_path, samplers=query)
    north, east = list(read_result_source(str(tmp_path)).probes())
    assert north.valid_mask("U") == east.valid_mask("U") == [True, False, True]
    assert north.fields["U"][0][1] < -1 and east.fields["U"][0][0] < -1
    assert abs(north.fields["U"][0][0]) < 0.5 and abs(east.fields["U"][0][1]) < 0.5
    assert all(r["reused"] for r in study.run_wind_study(model, tmp_path)["cases"])
    assert all(r["reused"] for r in study.sample_wind_study(tmp_path, samplers=query)["cases"])
