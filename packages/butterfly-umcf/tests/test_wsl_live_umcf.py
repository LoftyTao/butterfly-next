"""Live WSL2 OpenFOAM Foundation v13 ``foamRun -solver urbanMicroclimate`` integration tests."""
from __future__ import annotations

import math
from pathlib import Path
import re
import pytest
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from butterfly.boundarycondition import PressureOutletBC, VelocityInletBC, WallBC
from butterfly.mesh import BlockMeshSettings, MeshSettings
from butterfly.model import Model
from butterfly.result import ProbeResult
from butterfly.solver import KEpsilon, SolverSettings
from butterfly.surface import BoundarySurface
from butterfly_openfoam.postprocess import run_probe_cloud
from butterfly_openfoam.wsl import WSLConfig

from butterfly_umcf.windrose import compute_spatial_utci
from butterfly_umcf.writer import check_umcf_solver, run_umcf_case


pytestmark = pytest.mark.wsl_live


def test_wsl_live_check_umcf_solver():
    status = check_umcf_solver()
    assert status["wsl_available"] is True
    assert status["openfoam_version"].startswith("13")
    assert status["umcf_available"] is True
    assert status["foam_run"] is not None
    assert status["lib_urban_microclimate"] is not None
    assert status["calc_lai"] is not None
    assert status["solar_ray_tracing_gen"] is not None


@pytest.mark.parametrize("datum, ranks", [(None, 1), ("inlet", 1), ("inlet", 2)])
def test_wsl_live_umcf_foamrun_smoke_and_postprobes(tmp_path: Path, datum, ranks):
    """End-to-end live WSL2 smoke test:
    Model -> to_umcf_case -> blockMesh -> foamRun -solver urbanMicroclimate
    -> verify U, T, w, p_rgh fields -> foamPostProcess -func probes -> spatial UTCI.
    """
    x0, x1 = 0.0, 10.0
    y0, y1 = 0.0, 4.0
    z0, z1 = 0.0, 4.0

    surfaces = [
        BoundarySurface(
            "inlet",
            Face3D([Point3D(x0, y0, z0), Point3D(x0, y1, z0), Point3D(x0, y1, z1), Point3D(x0, y0, z1)]),
            VelocityInletBC(
                velocity=Vector3D(5.0, 0.0, 0.0),
                temperature_k=300.0,
                turbulence_intensity=0.05,
                mixing_length=0.5,
                humidity_ratio=0.0075,
            ),
            surface_type="Inlet",
        ),
        BoundarySurface(
            "outlet",
            Face3D([Point3D(x1, y0, z0), Point3D(x1, y1, z0), Point3D(x1, y1, z1), Point3D(x1, y0, z1)]),
            PressureOutletBC(gauge_pressure=0.0, temperature_k=300.0, humidity_ratio=0.0075),
            surface_type="Outlet",
        ),
        BoundarySurface(
            "water",
            Face3D([Point3D(x0, y0, z0), Point3D(x1, y0, z0), Point3D(x1, y1, z0), Point3D(x0, y1, z0)]),
            WallBC(no_slip=True, temperature_k=295.0),
            surface_type="Ground",
        ),
        BoundarySurface(
            "top",
            Face3D([Point3D(x0, y0, z1), Point3D(x1, y0, z1), Point3D(x1, y1, z1), Point3D(x0, y1, z1)]),
            WallBC(no_slip=False),
            surface_type="Wall",
        ),
        BoundarySurface(
            "side1",
            Face3D([Point3D(x0, y0, z0), Point3D(x1, y0, z0), Point3D(x1, y0, z1), Point3D(x0, y0, z1)]),
            WallBC(no_slip=False),
            surface_type="Wall",
        ),
        BoundarySurface(
            "side2",
            Face3D([Point3D(x0, y1, z0), Point3D(x1, y1, z0), Point3D(x1, y1, z1), Point3D(x0, y1, z1)]),
            WallBC(no_slip=False),
            surface_type="Wall",
        ),
    ]

    model = Model(
        "umcf_live_smoke",
        surfaces=surfaces,
        mesh_settings=MeshSettings(
            backend="blockMesh",
            block_mesh=BlockMeshSettings(
                min_point=Point3D(x0, y0, z0),
                max_point=Point3D(x1, y1, z1),
                n_cells=(8, 4, 4),
            ),
        ),
        solver_settings=SolverSettings(
            solver="urbanMicroclimate",
            dialect="foundation_v13",
            steady=True,
            end_time=3,
            delta_t=1,
            write_interval=3,
            turbulence_model=KEpsilon(),
            n_processors=ranks,
        ),
        study_type="umcf",
    )
    model.properties.umcf.initial_humidity_ratio = 0.0075
    model.properties.umcf.humidity_reference_patch = datum
    # In parallel keep w exactly uniform. An internal processor face must
    # contribute no net physical source to this constant solution.
    if ranks == 1:
        model.properties.umcf.water_surface.add_surface(
            "pond", ["water"], temperature=295.0, depth=0.5, humidity_ratio=0.009
        )
        model.properties.umcf.soil_material.add_feature(
            "soil", ["water"], soil_type="loam", moisture=0.3)

    case_dir = model.to_umcf_case(tmp_path / "umcf_live_smoke")
    cfg = WSLConfig(stage_to_linux=True)

    # 1. Run blockMesh + foamRun -solver urbanMicroclimate (auto-cleans WSL2 staged dir!)
    res, residuals = run_umcf_case(
        case_dir,
        run_block_mesh=True,
        n_processors=ranks,
        config=cfg,
        cleanup_staged=True,
        timeout=180.0,
    )
    assert res.ok, f"UMCF solver failed:\n{res.stdout}\n{res.stderr}"
    assert res.returncode == 0
    assert "Ux" in residuals and len(residuals["Ux"]) >= 1
    assert "p_rgh" in residuals
    defects = [float(v) for v in re.findall(r"w physical L1 defect / supply = (\S+)", res.stdout)]
    assert len(defects) == (3 if datum else 0)
    if ranks > 1:
        assert max(defects) < 1e-10

    # 2. Verify output time directory contains U, T, w, p_rgh
    latest = case_dir / "3"
    assert latest.is_dir(), f"Expected time dir 3 in {list(case_dir.iterdir())}"
    for fld in ("U", "T", "w", "p_rgh"):
        assert (latest / fld).is_file(), f"Missing solved field 3/{fld}"

    # 3. Decoupled foamPostProcess -func sampling (3 interior points + 1 out-of-domain point)
    probe_pts = [
        (2.0, 2.0, 1.5),
        (5.0, 2.0, 1.5),
        (8.0, 2.0, 1.5),
        (50.0, 50.0, 50.0),  # out-of-domain -> must be NaN at index 3!
    ]
    probe_res = run_probe_cloud(
        case_dir,
        points=probe_pts,
        fields=("U", "T", "w", "p_rgh"),
        func_name="bfUmcfProbes",
        set_name="pedestrian",
        dialect="foundation_v13",
        config=cfg,
        cleanup_staged=True,
        timeout=60.0,
    )
    assert isinstance(probe_res, ProbeResult)
    assert probe_res.valid_mask("T") == [True, True, True, False]
    assert probe_res.valid_mask("w") == [True, True, True, False]
    assert probe_res.valid_mask("U") == [True, True, True, False]

    # Verify physically reasonable solved T (~295-305 K) and w (~0.005-0.015)
    for idx in (0, 1, 2):
        assert 285.0 < probe_res.fields["T"][idx] < 315.0
        assert 0.001 < probe_res.fields["w"][idx] < 0.03
        if ranks > 1:
            assert probe_res.fields["w"][idx] == pytest.approx(0.0075)

    # 4. Feed live UMCF probe output directly into spatial UTCI calculation
    utci = compute_spatial_utci(probe_res, mrt_c=35.0)
    assert not math.isnan(utci.utci_c[0])
    assert 15.0 < utci.utci_c[0] < 45.0
    assert math.isnan(utci.utci_c[3])
    assert utci.categories[3] == "Unknown"
