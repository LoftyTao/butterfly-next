"""Live WSL2 OpenFOAM Foundation v13 end-to-end integration test.

Creates a small 3D wind-channel case -> writes OpenFOAM v13 case ->
runs ``blockMesh`` -> runs ``checkMesh`` -> runs ``foamRun -solver incompressibleFluid`` ->
runs decoupled ``foamPostProcess -func bfPostProbes -latestTime`` (including an
out-of-domain probe point!) -> verifies valid velocity/pressure values AND exact
index-preserving ``NaN`` handling -> cleans up temporary Linux staged dirs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
from typing import Any

from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
import pytest

from butterfly_openfoam.meshing import run_check_mesh, run_meshing
from butterfly_openfoam.monitor import ExecutionMonitor
from butterfly_openfoam.polymesh import read_poly_mesh
from butterfly_openfoam.postprocess import run_probe_cloud, run_surfaces
from butterfly_openfoam.writer import run_solver, write_openfoam_case
from butterfly_openfoam.wsl import (
    WSLConfig,
    detect_environment,
    run_command as run_wsl_command,
    staged_case,
    win_to_wsl_path,
    wsl_to_win_path,
)


def _wsl_of13_available() -> bool:
    info = detect_environment(WSLConfig())
    return info.wsl_available and info.openfoam_available


pytestmark = pytest.mark.wsl_live


@pytest.mark.skipif("not _wsl_of13_available()", reason="WSL2 OpenFOAM v13 not available")
def test_wsl_live_environment_and_wslpath(tmp_path: Path) -> None:
    info = detect_environment(WSLConfig())
    assert info.wsl_available is True
    assert info.openfoam_available is True
    assert info.openfoam_version == "13"
    assert info.dialect == "foundation_v13"
    assert info.foam_run is not None
    assert info.block_mesh is not None
    assert info.snappy_hex_mesh is not None
    assert info.foam_post_process is not None
    assert info.cpu_count >= 1
    assert info.umcf_available is True
    assert info.calc_lai is not None
    assert info.solar_ray_tracing_gen is not None

    posix = win_to_wsl_path(tmp_path)
    assert posix.startswith("/mnt/")
    win_back = wsl_to_win_path(posix)
    assert Path(win_back).resolve() == tmp_path.resolve()


@pytest.mark.skipif("not _wsl_of13_available()", reason="WSL2 OpenFOAM v13 not available")
def test_wsl_live_openfoam13_end_to_end_channel_and_postprobes(tmp_path: Path) -> None:
    """Full live OpenFOAM v13 run: blockMesh -> checkMesh -> foamRun -> foamPostProcess."""
    # Reuse lightweight duck-typed model (also tested with real butterfly.Model once installed)
    from test_writer_meshing_postprocess import (
        KOmegaSST,
        PressureOutletBC,
        SymmetryBC,
        VelocityInletBC,
        WallBC,
        _StubBlockMesh,
        _StubFluid,
        _StubMeshSettings,
        _StubModel,
        _StubSolverSettings,
        _StubSurface,
    )

    inlet = Face3D([Point3D(0, 0, 0), Point3D(0, 2, 0), Point3D(0, 2, 2), Point3D(0, 0, 2)])
    outlet = Face3D([Point3D(6, 0, 0), Point3D(6, 2, 0), Point3D(6, 2, 2), Point3D(6, 0, 2)])
    front = Face3D([Point3D(0, 0, 0), Point3D(6, 0, 0), Point3D(6, 0, 2), Point3D(0, 0, 2)])
    back = Face3D([Point3D(0, 2, 0), Point3D(6, 2, 0), Point3D(6, 2, 2), Point3D(0, 2, 2)])
    ground = Face3D([Point3D(0, 0, 0), Point3D(6, 0, 0), Point3D(6, 2, 0), Point3D(0, 2, 0)])
    top = Face3D([Point3D(0, 0, 2), Point3D(6, 0, 2), Point3D(6, 2, 2), Point3D(0, 2, 2)])

    surfaces = [
        _StubSurface("inlet", inlet, VelocityInletBC(Vector3D(3.0, 0.0, 0.0))),
        _StubSurface("outlet", outlet, PressureOutletBC(0.0)),
        _StubSurface("front", front, SymmetryBC(planar=True)),
        _StubSurface("back", back, SymmetryBC(planar=True)),
        _StubSurface("ground", ground, WallBC(no_slip=True)),
        _StubSurface("top", top, WallBC(no_slip=False)),
    ]

    ms = _StubMeshSettings(
        backend="blockMesh",
        block_mesh=_StubBlockMesh(Point3D(0, 0, 0), Point3D(6, 2, 2), n_cells=(12, 4, 4)),
    )
    ss = _StubSolverSettings(
        solver="incompressibleFluid",
        dialect="foundation_v13",
        steady=True,
        end_time=25,
        delta_t=1,
        write_interval=25,
        turbulence_model=KOmegaSST(),
        fluid_properties=_StubFluid(),
        schemes_preset="robust_first_order",
        n_non_orthogonal_correctors=0,
    )
    model = _StubModel("live_of13_duct", surfaces, ms, ss)

    case_dir = write_openfoam_case(model, tmp_path / "live_of13_duct", dialect="foundation_v13")
    cfg = WSLConfig(stage_to_linux=True)

    # 1. blockMesh + checkMesh (staged to Linux ext4 and cleaned up after sync!)
    mesh_report = run_meshing(
        case_dir,
        backend="blockMesh",
        dialect="foundation_v13",
        config=cfg,
        cleanup_staged=True,
        return_core_report=False,
    )
    assert mesh_report.passed is True
    assert mesh_report.cells == 12 * 4 * 4
    assert mesh_report.max_non_orthogonality < 5.0
    assert (case_dir / "constant" / "polyMesh" / "points").is_file()

    # 2. foamRun -solver incompressibleFluid
    cmd_res, residuals = run_solver(
        case_dir,
        solver="incompressibleFluid",
        steady=True,
        dialect="foundation_v13",
        config=cfg,
        cleanup_staged=True,
    )
    assert cmd_res.ok is True
    assert "Ux" in residuals and len(residuals["Ux"]) >= 1
    assert "p" in residuals and len(residuals["p"]) >= 1
    assert (case_dir / "25" / "U").is_file()

    # 3. Decoupled foamPostProcess -func bfPostProbes -latestTime
    # Include 3 in-domain points AND 1 out-of-domain point at index 2!
    query_points = [
        (1.0, 1.0, 1.0),
        (3.0, 1.0, 1.0),
        (50.0, 50.0, 50.0),  # OUT OF DOMAIN -> MUST BE NaN at index 2!
        (5.0, 1.0, 1.0),
    ]
    probe_data = run_probe_cloud(
        case_dir,
        query_points,
        fields=("U", "p"),
        func_name="bfPostProbes",
        set_name="channel_probes",
        dialect="foundation_v13",
        config=cfg,
        cleanup_staged=True,
        return_core_result=False,
    )

    assert probe_data.n_points == 4
    assert probe_data.out_of_domain_indices == [2]
    assert "U" in probe_data.fields and "p" in probe_data.fields

    # Valid in-domain velocities near inlet speed ~3 m/s in +X
    for idx in (0, 1, 3):
        ux, uy, uz = probe_data.fields["U"][idx]
        assert not math.isnan(ux)
        assert 1.5 < ux < 4.5
        assert not math.isnan(probe_data.fields["p"][idx])

    # Out-of-domain point at index 2 preserved as NaN (no index shift!)
    assert math.isnan(probe_data.fields["p"][2])
    assert all(math.isnan(c) for c in probe_data.fields["U"][2])

    # 4. Decoupled cutting plane surface extraction (ASCII VTK)
    surf_results = run_surfaces(
        case_dir,
        {
            "mid_plane": {
                "kind": "cuttingPlane",
                "point": (3.0, 1.0, 1.0),
                "normal": (0.0, 0.0, 1.0),
                "interpolate": True,
            }
        },
        fields=("U", "p"),
        dialect="foundation_v13",
        config=cfg,
        cleanup_staged=True,
        return_core_result=False,
    )
    assert len(surf_results) >= 1
    vtk = next(iter(surf_results.values()))
    assert len(vtk.points) > 0
    assert len(vtk.faces) > 0


@pytest.mark.skipif("not _wsl_of13_available()", reason="WSL2 OpenFOAM v13 not available")
def test_wsl_live_openfoam13_polymesh_checkmesh_sets_and_slice(tmp_path: Path) -> None:
    """Live OF13 test: sheared blockMesh -> run_check_mesh (-writeSets -writeSurfaces) -> read_poly_mesh + slice."""
    case_dir = tmp_path / "live_of13_polymesh"
    (case_dir / "system").mkdir(parents=True)
    (case_dir / "constant").mkdir(parents=True)

    # Minimal controlDict required by OpenFOAM utilities
    (case_dir / "system" / "controlDict").write_text(
        """FoamFile
{
    format      ascii;
    class       dictionary;
    location    "system";
    object      controlDict;
}
application     incompressibleFluid;
startFrom       startTime;
startTime       0;
stopAt          endTime;
endTime         1;
deltaT          1;
writeControl    timeStep;
writeInterval   1;
writeFormat     ascii;
writePrecision  6;
writeCompression off;
timeFormat      general;
timePrecision   6;
runTimeModifiable true;
""",
        encoding="utf-8",
        newline="\n",
    )

    # Slightly sheared 4x2x2 hex block (top shifted +1.0 in X -> ~26 deg non-orthogonality)
    # so checkMesh -nonOrthThreshold 10 triggers real OF13 nonOrthoFaces set writing!
    (case_dir / "system" / "blockMeshDict").write_text(
        """FoamFile
{
    format      ascii;
    class       dictionary;
    location    "system";
    object      blockMeshDict;
}
scale   1;
vertices
(
    (0 0 0)
    (4 0 0)
    (4 2 0)
    (0 2 0)
    (1 0 2)
    (5 0 2)
    (5 2 2)
    (1 2 2)
);
blocks
(
    hex (0 1 2 3 4 5 6 7) (4 2 2) simpleGrading (1 1 1)
);
edges ();
boundary
(
    inlet
    {
        type patch;
        faces ((0 4 7 3));
    }
    outlet
    {
        type patch;
        faces ((1 2 6 5));
    }
    ground
    {
        type wall;
        faces ((0 3 2 1));
    }
    top
    {
        type wall;
        faces ((4 5 6 7));
    }
    sides
    {
        type symmetry;
        faces
        (
            (0 1 5 4)
            (3 7 6 2)
        );
    }
);
mergePatchPairs ();
""",
        encoding="utf-8",
        newline="\n",
    )

    cfg = WSLConfig(stage_to_linux=True)
    # Emulate re-running a recipe in its existing folder. The ext4 staging
    # copy must not replace the new Windows log when the context exits.
    log = case_dir / "log.blockMesh"
    log.write_text("previous mesh log", encoding="utf8")
    with staged_case(case_dir, config=cfg, sync_back=True, cleanup=True) as run_dir:
        run_wsl_command(
            "blockMesh",
            cwd=run_dir,
            config=cfg,
            log_file=log,
            check=True,
        )
    assert "blockMesh" in log.read_text(encoding="utf8")

    # 1. Run checkMesh with OF13 -nonOrthThreshold 10 -skewThreshold 4 -writeSets -writeSurfaces
    cm = run_check_mesh(
        case_dir,
        dialect="foundation_v13",
        config=cfg,
        write_sets=True,
        non_ortho_threshold=10.0,
        skew_threshold=4.0,
        include_set_geometry=True,
        cleanup_staged=True,
    )
    assert cm["quality"]["n_cells"] == 4 * 2 * 2
    assert cm["n_severely_non_orthogonal"] > 0
    assert "nonOrthoFaces" in cm["failed_sets"]
    nof = cm["failed_sets"]["nonOrthoFaces"]
    assert nof["class"] == "faceSet"
    assert nof["count"] == cm["n_severely_non_orthogonal"]
    assert len(nof["vertices"]) > 0
    assert len(nof["faces"]) == nof["count"]

    # 2. Pure-Python polyMesh read on real OF13 output (including OF13 List<word> inGroups)
    pm = read_poly_mesh(case_dir, load_owner_neighbour=True, load_sets=True)
    assert pm.n_cells == 16
    assert len(pm.patches) == 5
    ground_patch = next(p for p in pm.patches if p.name == "ground")
    assert "wall" in ground_patch.in_groups

    # 3. Exact plane slicing & cell centers & Mesh3D conversion
    sl = pm.slice_mesh(origin=(2.5, 1.0, 1.0), normal=(0.0, 0.0, 1.0))
    assert sl["n_cut_faces"] > 0
    assert sl["n_edges"] > 0
    for seg in sl["edges"]:
        assert seg[0][2] == pytest.approx(1.0, abs=1e-5)
        assert seg[1][2] == pytest.approx(1.0, abs=1e-5)

    centers, trunc = pm.compute_cell_centers()
    assert trunc is False
    assert len(centers) == 16
    for c in centers:
        assert 0.0 <= c[1] <= 2.0
        assert 0.0 <= c[2] <= 2.0

    m3ds = pm.all_patch_meshes()
    assert set(m3ds.keys()) == {"inlet", "outlet", "ground", "top", "sides"}
    assert len(m3ds["ground"].faces) == 8


@pytest.mark.skipif("not _wsl_of13_available()", reason="WSL2 OpenFOAM v13 not available")
def test_wsl_live_openfoam13_graceful_write_now_and_staged_sync(tmp_path: Path) -> None:
    """Live OF13 test: trigger graceful writeNow mid-run (between writeInterval steps) on staged ext4."""
    from test_writer_meshing_postprocess import (
        KOmegaSST,
        PressureOutletBC,
        SymmetryBC,
        VelocityInletBC,
        WallBC,
        _StubBlockMesh,
        _StubFluid,
        _StubMeshSettings,
        _StubModel,
        _StubSolverSettings,
        _StubSurface,
    )

    inlet = Face3D([Point3D(0, 0, 0), Point3D(0, 2, 0), Point3D(0, 2, 2), Point3D(0, 0, 2)])
    outlet = Face3D([Point3D(6, 0, 0), Point3D(6, 2, 0), Point3D(6, 2, 2), Point3D(6, 0, 2)])
    front = Face3D([Point3D(0, 0, 0), Point3D(6, 0, 0), Point3D(6, 0, 2), Point3D(0, 0, 2)])
    back = Face3D([Point3D(0, 2, 0), Point3D(6, 2, 0), Point3D(6, 2, 2), Point3D(0, 2, 2)])
    ground = Face3D([Point3D(0, 0, 0), Point3D(6, 0, 0), Point3D(6, 2, 0), Point3D(0, 2, 0)])
    top = Face3D([Point3D(0, 0, 2), Point3D(6, 0, 2), Point3D(6, 2, 2), Point3D(0, 2, 2)])

    surfaces = [
        _StubSurface("inlet", inlet, VelocityInletBC(Vector3D(3.0, 0.0, 0.0))),
        _StubSurface("outlet", outlet, PressureOutletBC(0.0)),
        _StubSurface("front", front, SymmetryBC(planar=True)),
        _StubSurface("back", back, SymmetryBC(planar=True)),
        _StubSurface("ground", ground, WallBC(no_slip=True)),
        _StubSurface("top", top, WallBC(no_slip=False)),
    ]

    # 40x14x14 = 7,840 cells; endTime=300, writeInterval=150 so NO time < 150 would write
    # unless our runtime `stopAt writeNow;` mutation actually triggers in WSL2 ext4!
    ms = _StubMeshSettings(
        backend="blockMesh",
        block_mesh=_StubBlockMesh(Point3D(0, 0, 0), Point3D(6, 2, 2), n_cells=(40, 14, 14)),
    )
    ss = _StubSolverSettings(
        solver="incompressibleFluid",
        dialect="foundation_v13",
        steady=True,
        end_time=300,
        delta_t=1,
        write_interval=150,
        turbulence_model=KOmegaSST(),
        fluid_properties=_StubFluid(),
        schemes_preset="robust_first_order",
        n_non_orthogonal_correctors=0,
        residual_controls={"p": 1e-12, "U": 1e-12, "k": 1e-12},
    )
    model = _StubModel("live_of13_writenow", surfaces, ms, ss)
    case_dir = write_openfoam_case(model, tmp_path / "live_of13_writenow", dialect="foundation_v13")
    cfg = WSLConfig(stage_to_linux=True)

    # 1. Mesh
    mesh_rep = run_meshing(
        case_dir,
        backend="blockMesh",
        dialect="foundation_v13",
        config=cfg,
        cleanup_staged=True,
        return_core_report=False,
    )
    assert mesh_rep.passed is True

    # 2. Run solver with ExecutionMonitor and trigger writeNow at Time >= 3
    monitor = ExecutionMonitor(
        case_dir=case_dir,
        solver_label="incompressibleFluid",
        dialect="foundation_v13",
        distro=cfg.distro,
        stage_to_linux=True,
    )
    triggered = {"sent": False}

    def _trigger_on_iter(line: str) -> None:
        if not triggered["sent"] and monitor.solver.current_time is not None and monitor.solver.current_time >= 3.0:
            triggered["sent"] = True
            monitor.request_write_now(background=True)

    cmd_res, residuals = run_solver(
        case_dir,
        solver="incompressibleFluid",
        steady=True,
        dialect="foundation_v13",
        config=cfg,
        cleanup_staged=True,
        stream_callback=_trigger_on_iter,
        monitor=monitor,
    )

    assert triggered["sent"] is True
    assert cmd_res.ok is True
    assert cmd_res.early_stopped is True
    assert monitor.early_stopped is True
    assert monitor.early_stop_time is not None
    assert 3.0 <= monitor.early_stop_time < 150.0
    assert "Ux" in residuals and len(residuals["Ux"]) >= 3

    # Verify early-stopped time directory (>0 and <150) was written & synced to Windows case_dir!
    written_times = sorted(
        (float(p.name), p)
        for p in case_dir.iterdir()
        if p.is_dir() and p.name.replace(".", "", 1).isdigit() and float(p.name) > 0.0
    )
    assert len(written_times) >= 1, f"Expected synced early-stop time dir in {case_dir}"
    stop_t, stop_dir = written_times[-1]
    assert 3.0 <= stop_t < 150.0, f"Expected early stop strictly before writeInterval=150, got {stop_t}"
    assert (stop_dir / "U").is_file()
    assert (stop_dir / "p").is_file()

    # Verify staged Linux directory under ~/OpenFOAM/butterfly_runs was cleaned up
    staged_path = monitor.active_run_dir
    assert staged_path and "butterfly_runs" in staged_path
    chk = run_wsl_command(
        f'test ! -e "{staged_path}" && echo CLEAN',
        config=cfg,
        source_openfoam=False,
        check=True,
    )
    assert "CLEAN" in chk.stdout
