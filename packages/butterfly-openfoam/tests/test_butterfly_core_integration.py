"""End-to-end integration tests wiring butterfly-openfoam with butterfly-core."""
from __future__ import annotations

import json
import math
from pathlib import Path

from click.testing import CliRunner
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
import pytest

import butterfly
from butterfly.boundarycondition import (
    ABLInletBC,
    PressureOutletBC,
    SymmetryBC,
    VelocityInletBC,
    WallBC,
)
from butterfly.cli import main as butterfly_cli_main
from butterfly.geometry import BoundingBox3D
from butterfly.mesh import (
    BlockMeshSettings,
    LayerSettings,
    MeshQualityReport,
    MeshSettings,
    SnappyHexMeshSettings,
    WindTunnelBuilder,
)
from butterfly.model import Model
from butterfly.probe import CuttingPlane, PostProcessSettings, ProbeCloud
from butterfly.refinement import RefinementRegion
from butterfly.result import MeshResult, ProbeResult
from butterfly.solver import (
    FluidProperties,
    IndoorBuoyancyRecipe,
    KEpsilon,
    KOmegaSST,
    Laminar,
    OutdoorWindRecipe,
    SolverSettings,
)
from butterfly.surface import BoundarySurface
from butterfly.zone import Zone

from butterfly_openfoam.meshing import run_meshing
from butterfly_openfoam.postprocess import run_post_process
from butterfly_openfoam.properties import (
    BoundarySurfaceOpenFOAMProperties,
    ModelOpenFOAMProperties,
    ZoneOpenFOAMProperties,
)
from butterfly_openfoam.writer import run_solver, write_openfoam_case
from butterfly_openfoam.wsl import WSLConfig, detect_environment


def _box_faces(x0: float, y0: float, z0: float, x1: float, y1: float, z1: float) -> dict[str, Face3D]:
    return {
        "inlet": Face3D([Point3D(x0, y0, z0), Point3D(x0, y1, z0), Point3D(x0, y1, z1), Point3D(x0, y0, z1)]),
        "outlet": Face3D([Point3D(x1, y0, z0), Point3D(x1, y1, z0), Point3D(x1, y1, z1), Point3D(x1, y0, z1)]),
        "front": Face3D([Point3D(x0, y0, z0), Point3D(x1, y0, z0), Point3D(x1, y0, z1), Point3D(x0, y0, z1)]),
        "back": Face3D([Point3D(x0, y1, z0), Point3D(x1, y1, z0), Point3D(x1, y1, z1), Point3D(x0, y1, z1)]),
        "ground": Face3D([Point3D(x0, y0, z0), Point3D(x1, y0, z0), Point3D(x1, y1, z0), Point3D(x0, y1, z0)]),
        "top": Face3D([Point3D(x0, y0, z1), Point3D(x1, y0, z1), Point3D(x1, y1, z1), Point3D(x0, y1, z1)]),
    }


def _cube_obstacle_surfaces(
    prefix: str, x0: float, y0: float, z0: float, x1: float, y1: float, z1: float
) -> list[BoundarySurface]:
    faces = _box_faces(x0, y0, z0, x1, y1, z1)
    return [
        BoundarySurface(
            identifier=f"{prefix}_{side}",
            geometry=face,
            boundary_condition=WallBC(no_slip=True),
            refinement_level=(1, 1),
        )
        for side, face in faces.items()
    ]


def test_extension_auto_discovery_and_properties_roundtrip(tmp_path: Path) -> None:
    assert "butterfly_openfoam" in butterfly.extensions

    faces = _box_faces(0, 0, 0, 4, 2, 2)
    surfaces = [
        BoundarySurface("inlet", faces["inlet"], VelocityInletBC(Vector3D(2, 0, 0))),
        BoundarySurface("outlet", faces["outlet"], PressureOutletBC(0.0)),
        BoundarySurface("front", faces["front"], SymmetryBC()),
        BoundarySurface("back", faces["back"], SymmetryBC()),
        BoundarySurface("ground", faces["ground"], WallBC()),
        BoundarySurface("top", faces["top"], WallBC(no_slip=False)),
    ]
    zone = Zone(
        "room_1",
        bounding_box=BoundingBox3D(Point3D(0, 0, 0), Point3D(4, 2, 2)),
    )
    model = Model("ext_test", surfaces=surfaces, zones=[zone])

    # Extension properties attached automatically via _extend_butterfly.py
    assert isinstance(model.properties.openfoam, ModelOpenFOAMProperties)
    assert isinstance(surfaces[0].properties.openfoam, BoundarySurfaceOpenFOAMProperties)
    assert isinstance(zone.properties.openfoam, ZoneOpenFOAMProperties)
    assert hasattr(model, "to_openfoam_case")
    import butterfly.writer.model as bf_writer_model
    assert getattr(bf_writer_model, "openfoam_case", None) is write_openfoam_case

    model.properties.openfoam.dialect = "esi_v2412"
    model.properties.openfoam.extra_control_dict["writePrecision"] = 8

    # Round-trip through bfjson preserves openfoam extension properties!
    bfjson_path = model.to_bfjson(str(tmp_path), name="ext_test")
    reloaded = Model.from_bfjson(bfjson_path)
    assert reloaded.properties.openfoam.dialect == "esi_v2412"
    assert reloaded.properties.openfoam.extra_control_dict["writePrecision"] == 8

    # CLI integration: `butterfly openfoam` is registered on `butterfly.cli.main`
    assert "openfoam" in butterfly_cli_main.commands
    runner = CliRunner()
    res = runner.invoke(
        butterfly_cli_main,
        ["openfoam", "write", str(bfjson_path), "--case-dir", str(tmp_path / "cli_case")],
    )
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)
    assert payload["model"] == "ext_test"
    assert (tmp_path / "cli_case" / "system" / "controlDict").is_file()
    assert (tmp_path / "cli_case" / "constant" / "turbulenceProperties").is_file()


def test_real_model_unit_scaling_and_recipes(tmp_path: Path) -> None:
    # Model in Millimeters -> OpenFOAM case must scale vertices/points to SI meters!
    faces_mm = _box_faces(0, 0, 0, 6000, 2000, 2000)
    surfaces = [
        BoundarySurface("inlet", faces_mm["inlet"], VelocityInletBC(Vector3D(1.5, 0, 0))),
        BoundarySurface("outlet", faces_mm["outlet"], PressureOutletBC()),
        BoundarySurface("front", faces_mm["front"], SymmetryBC()),
        BoundarySurface("back", faces_mm["back"], SymmetryBC()),
        BoundarySurface("ground", faces_mm["ground"], WallBC(temperature_k=303.15)),
        BoundarySurface("top", faces_mm["top"], WallBC(temperature_k=293.15)),
    ]
    model = Model(
        "indoor_mm",
        surfaces=surfaces,
        study_type="indoor",
        units="Millimeters",
        mesh_settings=MeshSettings(
            backend="blockMesh",
            block_mesh=BlockMeshSettings(
                min_point=Point3D(0, 0, 0),
                max_point=Point3D(6000, 2000, 2000),
                n_cells=(6, 2, 2),
            ),
        ),
        solver_settings=IndoorBuoyancyRecipe().to_solver_settings(),
    )

    case_dir = model.to_openfoam_case(tmp_path / "indoor_case")
    bm_txt = (case_dir / "system" / "blockMeshDict").read_text(encoding="utf-8")
    assert "(6 2 2)" in bm_txt
    assert "6000" not in bm_txt
    assert (case_dir / "constant" / "g").is_file()
    assert (case_dir / "0" / "T").is_file()
    assert (case_dir / "0" / "p_rgh").is_file()


def test_parsed_checkmesh_dict_matches_core_and_schema() -> None:
    from butterfly_openfoam.checkmesh_parser import parse_check_mesh
    from butterfly_schema.mesh import MeshQualityReport as SchemaMeshQualityReport

    sample = """
Mesh stats
    points:           1000
    faces:            2800
    internal faces:   2500
    cells:            800
Checking geometry...
    Max aspect ratio = 2.1 OK.
    Min volume = 0.01. Max volume = 0.2.  Total volume = 80.
    Mesh non-orthogonality Max: 15.2 average: 2.3
    Max skewness = 0.4 OK.
Mesh OK.
"""
    parsed = parse_check_mesh(sample)
    d = parsed.to_dict()
    assert d["n_cells"] == 800
    assert d["n_faces"] == 2800
    assert d["n_points"] == 1000

    core_rep = MeshQualityReport.from_dict(d)
    assert core_rep.passed is True
    assert core_rep.n_cells == 800

    schema_rep = SchemaMeshQualityReport.model_validate(d)
    assert schema_rep.n_cells == 800
    assert schema_rep.n_faces == 2800
    assert schema_rep.n_points == 1000
    assert SchemaMeshQualityReport.model_validate(parsed.to_mesh_quality_report().to_dict()).n_cells == 800


def _wsl_of13_available() -> bool:
    info = detect_environment(WSLConfig())
    return info.wsl_available and info.openfoam_available


@pytest.mark.wsl_live
@pytest.mark.skipif("not _wsl_of13_available()", reason="WSL2 OpenFOAM v13 not available")
def test_wsl_live_butterfly_model_with_snappy_obstacle_and_nan_probe(tmp_path: Path) -> None:
    """Real butterfly.Model -> snappyHexMesh obstacle -> checkMesh -> foamRun -> foamPostProcess.

    Places a 1x1x1 m solid building cube at [2..3, 0.5..1.5, 0..1] inside a 6x2x2 m
    wind tunnel, runs ``blockMesh`` + ``surfaceFeatures`` + ``snappyHexMesh -overwrite`` +
    ``checkMesh`` + ``foamRun -solver incompressibleFluid`` + decoupled
    ``foamPostProcess -func bfPostProbes -latestTime``, and verifies:
    - ``MeshQualityReport`` passes
    - Valid velocity/pressure at fluid probes upwind/downwind of obstacle
    - Exact ``NaN`` (and JSON ``None``) for the probe point inside the solid obstacle
      AND the probe point outside the domain, with ZERO index shift!
    """
    # Building cube surfaces (solid obstacle inside fluid channel)
    obstacle_surfs = _cube_obstacle_surfaces("bldg", 2.0, 0.5, 0.0, 3.0, 1.5, 1.0)
    # Outer wind-channel boundary faces (used by blockMesh patches + 0/ BCs)
    outer_faces = _box_faces(0.0, 0.0, 0.0, 6.0, 2.0, 2.0)
    outer_surfs = [
        BoundarySurface("inlet", outer_faces["inlet"], VelocityInletBC(Vector3D(3.0, 0.0, 0.0))),
        BoundarySurface("outlet", outer_faces["outlet"], PressureOutletBC(0.0)),
        BoundarySurface("front", outer_faces["front"], SymmetryBC(planar=True)),
        BoundarySurface("back", outer_faces["back"], SymmetryBC(planar=True)),
        BoundarySurface("ground", outer_faces["ground"], WallBC(no_slip=True)),
        BoundarySurface("top", outer_faces["top"], WallBC(no_slip=False)),
    ]

    # Note: for snappyHexMesh, write ONLY the obstacle surfaces into STL so blockMesh
    # keeps clean outer patches while snappyHexMesh carves out the solid building cube!
    all_surfs = outer_surfs + obstacle_surfs
    ms = MeshSettings(
        backend="snappyHexMesh",
        block_mesh=BlockMeshSettings(
            min_point=Point3D(0, 0, 0),
            max_point=Point3D(6, 2, 2),
            n_cells=(12, 4, 4),
        ),
        snappy_hex_mesh=SnappyHexMeshSettings(
            castellated_mesh=True,
            snap=True,
            add_layers=False,
            location_in_mesh=Point3D(0.5, 1.0, 1.5),
            explicit_feature_snap=True,
            n_cells_between_levels=2,
        ),
    )
    ss = SolverSettings(
        solver="incompressibleFluid",
        dialect="foundation_v13",
        steady=True,
        end_time=20,
        delta_t=1,
        write_interval=20,
        turbulence_model=KOmegaSST(),
        fluid_properties=FluidProperties(),
        schemes_preset="robust_first_order",
        n_non_orthogonal_correctors=0,
    )
    probe_cloud = ProbeCloud(
        identifier="pedestrian_grid",
        points=[
            Point3D(0.75, 1.0, 0.5),   # idx 0: upwind fluid (valid)
            Point3D(2.5, 1.0, 0.5),    # idx 1: INSIDE solid building obstacle! -> NaN
            Point3D(4.75, 1.0, 0.5),   # idx 2: downwind wake fluid (valid)
            Point3D(50.0, 50.0, 50.0), # idx 3: outside domain! -> NaN
        ],
        fields=["U", "p"],
    )
    cut_plane = CuttingPlane(
        identifier="pedestrian_z05",
        origin=Point3D(3.0, 1.0, 0.5),
        normal=Vector3D(0.0, 0.0, 1.0),
        fields=["U", "p"],
    )
    model = Model(
        identifier="obstacle_cfd",
        surfaces=all_surfs,
        study_type="outdoor",
        mesh_settings=ms,
        solver_settings=ss,
        post_process=PostProcessSettings(
            probe_clouds=[probe_cloud],
            cutting_planes=[cut_plane],
            set_format="raw",
            surface_format="vtk",
        ),
    )

    case_dir = model.to_openfoam_case(tmp_path / "obstacle_cfd")

    cfg = WSLConfig(stage_to_linux=True)

    # 1. blockMesh -> surfaceFeatures -> snappyHexMesh -overwrite -> checkMesh
    report = run_meshing(
        case_dir,
        backend="snappyHexMesh",
        dialect="foundation_v13",
        config=cfg,
        cleanup_staged=True,
        return_core_report=True,
    )
    assert isinstance(report, MeshQualityReport)
    assert report.passed is True
    assert report.n_cells > 100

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
    assert "Ux" in residuals and "p" in residuals

    # 3. Decoupled post-processing via model.post_process
    post_results = run_post_process(
        model,
        case_dir,
        dialect="foundation_v13",
        config=cfg,
        cleanup_staged=True,
        return_core_result=True,
    )
    pr = post_results["probe_results"]["pedestrian_grid"]
    assert isinstance(pr, ProbeResult)
    assert len(pr.points) == 4
    assert pr.valid_mask("p") == [True, False, True, False]
    assert pr.valid_mask("U") == [True, False, True, False]
    assert pr.n_valid("U") == 2
    assert pr.n_out_of_domain("U") == 2

    mags = pr.velocity_magnitudes("U")
    assert 0.5 < mags[0] < 5.0
    assert math.isnan(mags[1])
    assert mags[2] >= 0.0 and not math.isnan(mags[2])
    assert math.isnan(mags[3])

    # JSON serialization converts NaN cleanly to None (RFC 8259)
    pr_dict = pr.to_dict()
    assert pr_dict["fields"]["p"][1] is None
    assert pr_dict["fields"]["p"][3] is None
    assert pr_dict["fields"]["U"][1] is None
    assert pr_dict["fields"]["U"][3] is None
    assert isinstance(pr_dict["fields"]["p"][0], float)

    # Cutting plane MeshResult parsed into ladybug_geometry Mesh3D
    assert len(post_results["surface_results"]) >= 1
    mr = next(iter(post_results["surface_results"].values()))
    assert isinstance(mr, MeshResult)
    assert len(mr.mesh.faces) > 0
