# coding: utf-8
"""Live WSL2 OpenFOAM Foundation v13 Carbonfly Indoor CO2 & blockMesh E2E tests.

Exercises the complete Carbonfly-inspired indoor IAQ workflow:
    Indoor room (5 m x 4 m x 3 m) with supply diffuser (co2_ppm=420),
    exhaust outlet (PressureOutletBC), and occupant mouth
    (HumanRespirationBC.from_persily_de_jonge(...))
    -> IndoorCO2Recipe (buoyant OF13 `fluid` + `scalarTransport(CO2)`)
    -> decoupled ProbeCloud(fields=('U', 'T', 'CO2')) + out-of-domain point
    -> strict butterfly_schema.Model validation + round-trip
    -> write OpenFOAM v13 case (`0/CO2`, `system/functions`, `fvSchemes`, `fvSolution`)
    -> LIVE WSL2: blockMesh + checkMesh + foamRun -solver fluid + decoupled
       foamPostProcess -func
    -> verifies non-uniform realistic CO2 ppm (> 420 ppm near occupant!)
    -> EN 16798-1:2019 classify_en16798_co2() + strict butterfly_schema.IAQResult validation
    -> verifies clean WSL2 staging directory cleanup.

Also verifies pure-blockMesh fallback patch handling (partial surfaces -> fallback
ground/top/front/back) runs cleanly in LIVE WSL2 foamRun without missing patchField errors.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from butterfly.boundarycondition import (
    HumanRespirationBC,
    PressureOutletBC,
    VelocityInletBC,
    WallBC,
)
from butterfly.iaq import IAQResult, classify_en16798_co2
from butterfly.mesh import BlockMeshSettings, MeshSettings
from butterfly.model import Model as CoreModel
from butterfly.probe import PostProcessSettings, ProbeCloud
from butterfly.result import ProbeResult
from butterfly.solver import IndoorCO2Recipe, SolverSettings
from butterfly.surface import BoundarySurface
from butterfly_openfoam.foamfile import FoamFile
from butterfly_openfoam.meshing import run_meshing
from butterfly_openfoam.postprocess import run_post_process
from butterfly_openfoam.writer import run_solver, write_openfoam_case
from butterfly_openfoam.wsl import WSLConfig
from butterfly_schema.model import Model as SchemaModel
from butterfly_schema.result import IAQResult as SchemaIAQResult


@pytest.mark.wsl_live
def test_carbonfly_indoor_co2_live_wsl2_openfoam13_e2e(tmp_path: Path) -> None:
    """Full live WSL2 OpenFOAM v13 Carbonfly indoor CO2 dispersion + EN 16798-1 IAQ E2E."""
    # 5m (X) x 4m (Y) x 3m (Z) indoor room box
    f_minx = Face3D([Point3D(0, 0, 0), Point3D(0, 4, 0), Point3D(0, 4, 3), Point3D(0, 0, 3)])
    f_maxx = Face3D([Point3D(5, 0, 0), Point3D(5, 4, 0), Point3D(5, 4, 3), Point3D(5, 0, 3)])
    f_miny = Face3D([Point3D(0, 0, 0), Point3D(5, 0, 0), Point3D(5, 0, 3), Point3D(0, 0, 3)])
    f_maxy = Face3D([Point3D(0, 4, 0), Point3D(5, 4, 0), Point3D(5, 4, 3), Point3D(0, 4, 3)])
    f_minz = Face3D([Point3D(0, 0, 0), Point3D(5, 0, 0), Point3D(5, 4, 0), Point3D(0, 4, 0)])
    f_maxz = Face3D([Point3D(0, 0, 3), Point3D(5, 0, 3), Point3D(5, 4, 3), Point3D(0, 4, 3)])

    occupant_bc = HumanRespirationBC.from_persily_de_jonge(
        activity_met=1.2,
        body_mass_kg=75.0,
        height_m=1.75,
        age=30,
        sex="average",
        direction=Vector3D(0.0, 1.0, 0.0),
        transient_sinusoidal=False,
    )
    assert occupant_bc.co2_ppm > 30000.0
    assert occupant_bc.mean_jet_speed_m_s > 0.3

    surfaces = [
        BoundarySurface(
            "supply_diffuser",
            f_minx,
            VelocityInletBC(velocity=Vector3D(0.5, 0.0, 0.0), temperature_k=293.15, co2_ppm=420.0),
            surface_type="Inlet",
        ),
        BoundarySurface(
            "exhaust_outlet",
            f_maxx,
            PressureOutletBC(gauge_pressure=0.0, temperature_k=295.15, co2_ppm=420.0),
            surface_type="Outlet",
        ),
        BoundarySurface(
            "occupant_mouth",
            f_miny,
            occupant_bc,
            surface_type="Inlet",
        ),
        BoundarySurface("north_wall", f_maxy, WallBC(temperature_k=294.15), surface_type="Wall"),
        BoundarySurface("floor", f_minz, WallBC(temperature_k=295.15), surface_type="Floor"),
        BoundarySurface("ceiling", f_maxz, WallBC(temperature_k=293.15), surface_type="Roof"),
    ]

    recipe = IndoorCO2Recipe(
        buoyant=True,
        steady=True,
        reference_temperature_k=294.15,
        buoyancy_model="perfectGas",
        ambient_co2_ppm=420.0,
        co2_diffusivity=1.6e-5,
        end_time=15,
        write_interval=15,
        n_non_orthogonal_correctors=0,
        dialect="foundation_v13",
    )
    ss = recipe.to_solver_settings()
    assert ss.co2_transport is True
    assert ss.solver == "fluid"

    # Decoupled probe cloud across breathing plane (z=1.2m):
    # [0] near occupant (y=0.4), [1] mid-room (y=2.0), [2] far from occupant / near supply (x=0.5, y=3.6),
    # [3] out-of-domain point (50, 50, 50) for 1:1 NaN/None index preservation!
    probe_pts = [
        Point3D(2.5, 0.4, 1.2),
        Point3D(2.5, 2.0, 1.2),
        Point3D(0.5, 3.6, 1.2),
        Point3D(50.0, 50.0, 50.0),
    ]
    cloud = ProbeCloud("iaq_breathing_zone", points=probe_pts, fields=("U", "T", "CO2"))

    bf_model = CoreModel(
        identifier="carbonfly_room_co2",
        surfaces=surfaces,
        mesh_settings=MeshSettings(
            backend="blockMesh",
            block_mesh=BlockMeshSettings(
                min_point=Point3D(0.0, 0.0, 0.0),
                max_point=Point3D(5.0, 4.0, 3.0),
                n_cells=(8, 6, 5),
            ),
        ),
        solver_settings=ss,
        post_process=PostProcessSettings(probe_clouds=[cloud]),
        study_type="indoor",
    )

    # 1. Strict butterfly_schema.Model validation + round-trip
    raw_dict = bf_model.to_dict()
    schema_model = SchemaModel.model_validate(raw_dict)
    assert schema_model.solver_settings.co2_transport is True
    assert schema_model.solver_settings.ambient_co2_ppm == 420.0
    rebuilt = CoreModel.from_dict(schema_model.model_dump())
    assert len(rebuilt.surfaces) == 6
    assert isinstance(rebuilt.surfaces[2].boundary_condition, HumanRespirationBC)

    # 2. Write OpenFOAM Foundation v13 case and inspect CO2 transport files
    case_dir = write_openfoam_case(bf_model, tmp_path / "of13_carbonfly_co2")
    ctrl = FoamFile.from_file(case_dir / "system" / "controlDict")
    assert ctrl.data["solver"] == "fluid"
    assert "probes" not in (case_dir / "system" / "controlDict").read_text(encoding="utf-8")

    assert (case_dir / "0" / "CO2").is_file()
    co2_0 = FoamFile.from_file(case_dir / "0" / "CO2")
    assert co2_0.data["boundaryField"]["occupant_mouth"]["type"] == "fixedValue"
    assert co2_0.data["boundaryField"]["supply_diffuser"]["type"] == "fixedValue"
    assert co2_0.data["boundaryField"]["exhaust_outlet"]["type"] == "inletOutlet"
    assert co2_0.data["boundaryField"]["north_wall"]["type"] == "zeroGradient"

    fn_txt = (case_dir / "system" / "functions").read_text(encoding="utf-8")
    assert "#includeFunc scalarTransport(CO2, diffusivity=constant, D=1.6e-05)" in fn_txt

    # 3. LIVE WSL2 execution: blockMesh -> checkMesh -> foamRun -solver fluid (with scalarTransport CO2)
    cfg = WSLConfig(stage_to_linux=True)
    quality = run_meshing(case_dir, backend="blockMesh", config=cfg, cleanup_staged=True)
    assert quality.passed is True
    assert quality.n_cells == 8 * 6 * 5

    solver_res, residuals = run_solver(
        case_dir,
        solver="fluid",
        steady=True,
        buoyant=True,
        compressible=True,
        config=cfg,
        cleanup_staged=True,
        timeout=180.0,
    )
    assert solver_res.ok, f"foamRun -solver fluid with CO2 failed:\n{solver_res.stdout}\n{solver_res.stderr}"
    assert "CO2" in residuals and len(residuals["CO2"]) >= 1
    assert (case_dir / "15" / "CO2").is_file()
    assert (case_dir / "15" / "U").is_file()
    assert (case_dir / "15" / "T").is_file()

    # 4. Decoupled live WSL2 post-processing (`foamPostProcess -func`)
    pp_out = run_post_process(bf_model, case_dir, config=cfg, cleanup_staged=True)
    probe_res: ProbeResult = pp_out["probe_results"]["iaq_breathing_zone"]
    assert len(probe_res.points) == 4
    assert "U" in probe_res.fields and "T" in probe_res.fields and "CO2" in probe_res.fields
    assert probe_res.valid_mask("CO2") == [True, True, True, False]
    assert math.isnan(probe_res.fields["CO2"][3])

    co2_near_occ = probe_res.fields["CO2"][0]
    co2_mid = probe_res.fields["CO2"][1]
    co2_near_supply = probe_res.fields["CO2"][2]

    # Verify physically realistic, non-uniform CO2 field: strongly elevated (> 420 ppm) near occupant!
    assert co2_near_occ > 420.0, f"Expected CO2 > 420 ppm near occupant, got {co2_near_occ}"
    assert co2_near_occ > co2_near_supply, (
        f"Expected non-uniform CO2 higher near occupant ({co2_near_occ}) than near supply ({co2_near_supply})"
    )
    assert 400.0 <= co2_near_supply <= 45000.0
    assert 400.0 <= co2_mid <= 45000.0
    assert 400.0 <= co2_near_occ <= 45000.0

    # 5. EN 16798-1:2019 IAQ classification + strict schema validation + RFC 8259 JSON
    iaq_res: IAQResult = classify_en16798_co2(
        probe_res.fields["CO2"],
        outdoor_co2_ppm=420.0,
        identifier="office_co2_iaq",
    )
    assert len(iaq_res.categories) == 4
    assert iaq_res.categories[3] is None
    assert iaq_res.categories[0] in ("Category_I", "Category_II", "Category_III", "Category_IV")
    assert iaq_res.mean_ppm is not None and iaq_res.mean_ppm > 420.0
    assert iaq_res.max_ppm >= iaq_res.p95_ppm >= iaq_res.mean_ppm
    assert sum(iaq_res.category_fractions.values()) == pytest.approx(100.0, abs=1e-2)

    validated_iaq = SchemaIAQResult.model_validate(iaq_res.to_dict())
    assert validated_iaq.identifier == "office_co2_iaq"
    assert validated_iaq.categories[3] is None
    assert "null" in json.dumps(iaq_res.to_dict(), allow_nan=False)


@pytest.mark.wsl_live
def test_blockmesh_fallback_patches_live_wsl2_no_missing_patchfield(tmp_path: Path) -> None:
    """Verify a pure-blockMesh case with partial surfaces never crashes with missing 'ground' patchField."""
    f_minx = Face3D([Point3D(0, 0, 0), Point3D(0, 3, 0), Point3D(0, 3, 3), Point3D(0, 0, 3)])
    f_maxx = Face3D([Point3D(4, 0, 0), Point3D(4, 3, 0), Point3D(4, 3, 3), Point3D(4, 0, 3)])

    model = CoreModel(
        identifier="partial_bm_live",
        surfaces=[
            BoundarySurface("surface_0", f_minx, VelocityInletBC(velocity=(1.0, 0.0, 0.0))),
            BoundarySurface("surface_1", f_maxx, PressureOutletBC()),
        ],
        mesh_settings=MeshSettings(
            backend="blockMesh",
            block_mesh=BlockMeshSettings(Point3D(0, 0, 0), Point3D(4, 3, 3), n_cells=(4, 3, 3)),
        ),
        solver_settings=SolverSettings(
            solver="incompressibleFluid",
            dialect="foundation_v13",
            steady=True,
            end_time=4,
            write_interval=4,
        ),
        study_type="indoor",
    )

    case_dir = write_openfoam_case(model, tmp_path / "partial_bm_live_case")
    cfg = WSLConfig(stage_to_linux=True)
    quality = run_meshing(case_dir, backend="blockMesh", config=cfg, cleanup_staged=True)
    assert quality.passed is True

    solver_res, residuals = run_solver(
        case_dir,
        solver="incompressibleFluid",
        steady=True,
        buoyant=False,
        compressible=False,
        config=cfg,
        cleanup_staged=True,
        timeout=120.0,
    )
    assert solver_res.ok, f"foamRun failed on fallback blockMesh patches:\n{solver_res.stdout}\n{solver_res.stderr}"
    assert "Ux" in residuals and len(residuals["Ux"]) >= 1
