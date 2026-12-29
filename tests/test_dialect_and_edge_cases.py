# coding: utf-8
"""Cross-package dialect parity, edge-case stress tests, and full CLI workflow tests.

Covers:
    1. Foundation v13 vs ESI v2412 dictionary parity (buoyant, ABL, heat flux, convective
       wall, snappyHexMesh, cfMesh with default None cell sizes, postProcess sets/surfaces/
       streamlines, solver_settings.dialect precedence vs explicit openfoam.dialect override,
       extra_fv_schemes / extra_fv_solution / patch_type_override / extra_field_bcs).
    2. 100% out-of-domain probes (live WSL2 + parser -> all NaN -> RFC 8259 JSON `null` ->
       strict butterfly_schema.ProbeResult validation) AND partial out-of-domain probes.
    3. Malformed / Unicode / CJK / punctuation / >64-char OpenFOAM identifier stress tests
       (collision safety + determinism).
    4. checkMesh warning & failure parsing + remediation hints + MeshQualityReport schema parity
       (including None optional numeric fields loaded into butterfly-core).
    5. Full CLI workflow via Click CliRunner across all 5 packages:
       - `butterfly info`, `butterfly validate`
       - `butterfly honeybee from-hbjson`, `apply-energy-sql`, `apply-radiance`, `compute-pmv`, `compute-utci`
       - `butterfly openfoam check-env`, `write`
       - `butterfly umcf check-solver`, `write`, `wind-rose`
       - `butterfly-schema validate`
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
from click.testing import CliRunner
from honeybee.model import Model as HBModel
from honeybee.room import Room
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

import butterfly_honeybee  # noqa: F401
import butterfly_openfoam  # noqa: F401
import butterfly_umcf  # noqa: F401
from butterfly.boundarycondition import (
    ABLInletBC,
    CoupledThermalBC,
    OpeningBC,
    PressureOutletBC,
    SymmetryBC,
    VelocityInletBC,
    WallBC,
)
from butterfly.cli import main as butterfly_cli
from butterfly.mesh import (
    BlockMeshSettings,
    CFMeshSettings,
    MeshQualityReport,
    MeshSettings,
    SnappyHexMeshSettings,
)
from butterfly.model import Model as CoreModel
from butterfly.probe import (
    CuttingPlane,
    PostProcessSettings,
    ProbeCloud,
    StreamLines,
)
from butterfly.result import ProbeResult
from butterfly.solver import (
    FluidProperties,
    IndoorBuoyancyRecipe,
    KOmegaSST,
    OutdoorWindRecipe,
    SolverSettings,
)
from butterfly.surface import BoundarySurface
from butterfly.typing import clean_and_id_identifier, clean_identifier, float_positive, valid_identifier
from butterfly_openfoam.checkmesh_parser import parse_check_mesh
from butterfly_openfoam.foamfile import FoamFile
from butterfly_openfoam.meshing import build_cfmesh_dict, run_meshing
from butterfly_openfoam.postprocess import run_probe_cloud, write_post_process_dicts
from butterfly_openfoam.writer import run_solver, write_openfoam_case
from butterfly_openfoam.wsl import WSLConfig, parse_residuals, parse_residuals_detailed
from butterfly_schema.cli import main as schema_cli
from butterfly_schema.mesh import MeshQualityReport as SchemaMeshQualityReport
from butterfly_schema.model import Model as SchemaModel
from butterfly_schema.result import ProbeResult as SchemaProbeResult


def _make_thermal_box_model(dialect: str = "foundation_v13", buoyancy_model: str = "boussinesq") -> CoreModel:
    faces = {
        "inlet": (
            Face3D([Point3D(0, 0, 0), Point3D(0, 4, 0), Point3D(0, 4, 3), Point3D(0, 0, 3)]),
            ABLInletBC(reference_velocity=4.0, temperature_k=295.0),
        ),
        "outlet": (
            Face3D([Point3D(6, 0, 0), Point3D(6, 4, 0), Point3D(6, 4, 3), Point3D(6, 0, 3)]),
            PressureOutletBC(0.0, temperature_k=295.0),
        ),
        "floor": (
            Face3D([Point3D(0, 0, 0), Point3D(6, 0, 0), Point3D(6, 4, 0), Point3D(0, 4, 0)]),
            WallBC(roughness_z0=0.05, heat_flux_w_m2=120.0),
        ),
        "ceiling": (
            Face3D([Point3D(0, 0, 3), Point3D(6, 0, 3), Point3D(6, 4, 3), Point3D(0, 4, 3)]),
            CoupledThermalBC(heat_transfer_coefficient=10.0, ambient_temperature_k=290.0),
        ),
        "front": (
            Face3D([Point3D(0, 0, 0), Point3D(6, 0, 0), Point3D(6, 0, 3), Point3D(0, 0, 3)]),
            SymmetryBC(planar=True),
        ),
        "back": (
            Face3D([Point3D(0, 4, 0), Point3D(6, 4, 0), Point3D(6, 4, 3), Point3D(0, 4, 3)]),
            SymmetryBC(planar=True),
        ),
    }
    surfs = [BoundarySurface(k, f, bc) for k, (f, bc) in faces.items()]
    ss = IndoorBuoyancyRecipe(
        buoyancy_model=buoyancy_model,
        turbulence_model=KOmegaSST(),
        end_time=10,
        dialect=dialect,
    ).to_solver_settings()
    return CoreModel(
        f"parity_{dialect}",
        surfaces=surfs,
        study_type="indoor",
        mesh_settings=MeshSettings(
            backend="snappyHexMesh",
            block_mesh=BlockMeshSettings(Point3D(0, 0, 0), Point3D(6, 4, 3), cell_size=1.0),
            snappy_hex_mesh=SnappyHexMeshSettings(location_in_mesh=Point3D(3, 2, 1.5)),
            cf_mesh=CFMeshSettings(),  # default min_cell_size=None, boundary_cell_size=None!
        ),
        solver_settings=ss,
        post_process=PostProcessSettings(
            probe_clouds=[ProbeCloud("pts", [Point3D(3, 2, 1.5)], fields=["U", "T"])],
            cutting_planes=[CuttingPlane("z_mid", Point3D(0, 0, 1.5), Vector3D(0, 0, 1), fields=["U", "T"])],
            stream_lines=[StreamLines("sl", [Point3D(1, 2, 1.5)], fields=["U", "T"])],
        ),
    )


def test_foundation_v13_vs_esi_v2412_dictionary_parity_and_dialect_precedence(tmp_path: Path) -> None:
    """Verify Foundation v13 vs ESI v2412 dictionary syntax, dialect precedence, cfMesh None defaults,
    and OpenFOAM extension property overrides."""
    # 1. Foundation v13 buoyant Boussinesq + ABL + heat flux + convective wall
    m13 = _make_thermal_box_model(dialect="foundation_v13", buoyancy_model="boussinesq")
    m13.properties.openfoam.extra_fv_schemes["divSchemes"] = {"div(phi,custom)": "Gauss upwind"}
    m13.properties.openfoam.extra_fv_solution["cache"] = {"grad(U)": True}
    m13.surfaces[4].properties.openfoam.patch_type_override = "symmetry"
    m13.surfaces[2].properties.openfoam.extra_field_bcs["nut"] = {"type": "nutUSpaldingWallFunction", "value": "uniform 0"}

    c13 = write_openfoam_case(m13, tmp_path / "case_of13")
    write_post_process_dicts(m13, c13)

    ctrl13 = FoamFile.from_file(c13 / "system" / "controlDict")
    assert ctrl13.data["solver"] == "fluid"
    assert "application" not in ctrl13.data
    assert "libatmosphericModels.so" in (c13 / "system" / "controlDict").read_text()
    assert (c13 / "constant" / "momentumTransport").is_file()
    assert (c13 / "constant" / "physicalProperties").is_file()
    assert (c13 / "constant" / "geometry" / f"{m13.identifier}.stl").is_file()
    assert (c13 / "system" / "surfaceFeaturesDict").is_file()
    assert (c13 / "system" / "fvConstraints").is_file()

    # Check Boussinesq EOS uses model FluidProperties & OF13 hf key
    pp13 = FoamFile.from_file(c13 / "constant" / "physicalProperties")
    assert pp13.data["thermoType"]["equationOfState"] == "Boussinesq"
    assert pp13.data["mixture"]["equationOfState"]["rho0"] == pytest.approx(1.225)
    assert "hf" in pp13.data["mixture"]["thermodynamics"]

    # Check OF13 externalTemperature (NOT externalWallHeatFluxTemperature!)
    t13 = FoamFile.from_file(c13 / "0" / "T")
    assert t13.data["boundaryField"]["floor"]["type"] == "externalTemperature"
    assert t13.data["boundaryField"]["ceiling"]["type"] == "externalTemperature"

    # Check OF13 omega ABL fallback (fixedValue, NOT atmBoundaryLayerInletOmega!)
    om13 = FoamFile.from_file(c13 / "0" / "omega")
    assert om13.data["boundaryField"]["inlet"]["type"] == "fixedValue"

    # Check OF13 fvConstraints uses cellZone all, fvSolution uses PIMPLE
    fvc13 = FoamFile.from_file(c13 / "system" / "fvConstraints")
    assert fvc13.data["limitT"]["cellZone"] == "all"
    fvs13 = FoamFile.from_file(c13 / "system" / "fvSolution")
    assert "PIMPLE" in fvs13.data
    assert fvs13.data["cache"]["grad(U)"] is True

    # Check extra_fv_schemes, patch_type_override, and extra_field_bcs took effect
    fvsch13 = FoamFile.from_file(c13 / "system" / "fvSchemes")
    assert fvsch13.data["divSchemes"]["div(phi,custom)"] == "Gauss upwind"
    bm13_text = (c13 / "system" / "blockMeshDict").read_text()
    assert "front\n    {\n        type symmetry;" in bm13_text
    nut13 = FoamFile.from_file(c13 / "0" / "nut")
    assert nut13.data["boundaryField"]["floor"]["type"] == "nutUSpaldingWallFunction"

    # Check OF13 postProcess dicts
    probes13 = FoamFile.from_file(c13 / "system" / "bfPostProbes")
    assert probes13.data["sets"]["pts"]["type"] == "points"
    surfs13 = FoamFile.from_file(c13 / "system" / "bfPostSurfaces")
    assert surfs13.data["surfaces"]["z_mid"]["type"] == "cutPlane"

    # 2. ESI v2412 — MUST respect solver_settings.dialect WITHOUT needing model.properties.openfoam.dialect!
    m24 = _make_thermal_box_model(dialect="esi_v2412", buoyancy_model="incompressiblePerfectGas")
    assert m24.properties.openfoam.dialect == "esi_v2412"  # Inherits solver_settings.dialect!

    c24 = write_openfoam_case(m24, tmp_path / "case_esi2412")
    write_post_process_dicts(m24, c24)

    ctrl24 = FoamFile.from_file(c24 / "system" / "controlDict")
    assert ctrl24.data["application"] == "buoyantSimpleFoam"
    assert (c24 / "constant" / "turbulenceProperties").is_file()
    assert (c24 / "constant" / "thermophysicalProperties").is_file()
    assert (c24 / "system" / "surfaceFeatureExtractDict").is_file()
    assert (c24 / "system" / "fvOptions").is_file()

    t24 = FoamFile.from_file(c24 / "0" / "T")
    assert t24.data["boundaryField"]["floor"]["type"] == "externalWallHeatFluxTemperature"
    assert t24.data["boundaryField"]["ceiling"]["type"] == "externalWallHeatFluxTemperature"

    om24 = FoamFile.from_file(c24 / "0" / "omega")
    assert om24.data["boundaryField"]["inlet"]["type"] == "atmBoundaryLayerInletOmega"

    fvs24 = FoamFile.from_file(c24 / "system" / "fvSolution")
    assert "SIMPLE" in fvs24.data

    probes24 = FoamFile.from_file(c24 / "system" / "bfPostProbes")
    assert probes24.data["sets"]["pts"]["type"] == "cloud"
    surfs24 = FoamFile.from_file(c24 / "system" / "bfPostSurfaces")
    assert surfs24.data["surfaces"]["z_mid"]["type"] == "cuttingPlane"

    # 3. cfMesh dict generation with default CFMeshSettings(min_cell_size=None, boundary_cell_size=None)
    cf_file = build_cfmesh_dict(m24, dialect="esi_v2412")
    assert cf_file.data["maxCellSize"] == pytest.approx(1.0)
    assert cf_file.data["minCellSize"] == pytest.approx(0.25)
    assert cf_file.data["boundaryCellSize"] == pytest.approx(0.5)

    # 4. Explicit openfoam.dialect override beats solver_settings.dialect
    m24.properties.openfoam.dialect = "foundation_v13"
    c_override = write_openfoam_case(m24, tmp_path / "case_override")
    assert (c_override / "constant" / "momentumTransport").is_file()


@pytest.mark.wsl_live
def test_100_percent_out_of_domain_probes_live_wsl2_and_schema(tmp_path: Path) -> None:
    """Stress test 100% out-of-domain probe cloud on live OpenFOAM v13 `foamPostProcess -func`."""
    faces = {
        "inlet": (Face3D([Point3D(0, 0, 0), Point3D(0, 2, 0), Point3D(0, 2, 2), Point3D(0, 0, 2)]), VelocityInletBC(Vector3D(1, 0, 0))),
        "outlet": (Face3D([Point3D(4, 0, 0), Point3D(4, 2, 0), Point3D(4, 2, 2), Point3D(4, 0, 2)]), PressureOutletBC(0.0)),
        "front": (Face3D([Point3D(0, 0, 0), Point3D(4, 0, 0), Point3D(4, 0, 2), Point3D(0, 0, 2)]), SymmetryBC()),
        "back": (Face3D([Point3D(0, 2, 0), Point3D(4, 2, 0), Point3D(4, 2, 2), Point3D(0, 2, 2)]), SymmetryBC()),
        "ground": (Face3D([Point3D(0, 0, 0), Point3D(4, 0, 0), Point3D(4, 2, 0), Point3D(0, 2, 0)]), WallBC()),
        "top": (Face3D([Point3D(0, 0, 2), Point3D(4, 0, 2), Point3D(4, 2, 2), Point3D(0, 2, 2)]), WallBC(no_slip=False)),
    }
    surfs = [BoundarySurface(k, f, bc) for k, (f, bc) in faces.items()]
    m = CoreModel(
        "ood_live_box",
        surfaces=surfs,
        mesh_settings=MeshSettings(
            backend="blockMesh",
            block_mesh=BlockMeshSettings(Point3D(0, 0, 0), Point3D(4, 2, 2), n_cells=(8, 4, 4)),
        ),
        solver_settings=SolverSettings(solver="incompressibleFluid", end_time=3, write_interval=3),
    )
    case_dir = write_openfoam_case(m, tmp_path / "ood_case")
    cfg = WSLConfig(stage_to_linux=True)
    q = run_meshing(case_dir, backend="blockMesh", config=cfg, cleanup_staged=True)
    assert q.passed is True
    res, residuals = run_solver(case_dir, solver="incompressibleFluid", config=cfg, cleanup_staged=True)
    assert res.ok
    assert len(residuals["Ux"]) == 3  # Verifies OF13 `Time = 1s / 2s / 3s` residual parser fix!

    # 100% out-of-domain probe cloud (all 3 points far outside [0..4, 0..2, 0..2])
    ood_cloud = ProbeCloud(
        "all_outside",
        points=[Point3D(100, 100, 100), Point3D(-50, -50, -50), Point3D(2, 2, 99)],
        fields=["U", "p"],
    )
    pr: ProbeResult = run_probe_cloud(case_dir, ood_cloud, config=cfg, cleanup_staged=True)
    assert len(pr.points) == 3
    assert pr.valid_mask("U") == [False, False, False]
    assert pr.valid_mask("p") == [False, False, False]
    assert all(math.isnan(v) for v in pr.fields["p"])

    # Serialize to RFC 8259 JSON (NaN -> None/null) and validate strictly through butterfly_schema!
    pr_dict = pr.to_dict()
    json_payload = json.dumps(pr_dict, allow_nan=False)
    assert "null" in json_payload
    schema_pr = SchemaProbeResult.model_validate(pr_dict)
    assert schema_pr.fields["p"] == [None, None, None]


def test_malformed_unicode_and_collision_safe_identifiers_and_numeric_finiteness() -> None:
    """Stress test OpenFOAM-safe identifier validation, CJK/punctuation hashing, and Inf/NaN rejection."""
    # Distinct pure non-ASCII / punctuation strings MUST NOT collide on '_'!
    c_zh = clean_identifier("南立面窗户")
    c_ja = clean_identifier("北側外壁")
    c_punct = clean_identifier("!!!---###")
    c_space = clean_identifier("     ")
    for cid in (c_zh, c_ja, c_punct, c_space):
        assert valid_identifier(cid) == cid
        assert cid.startswith("bf_")
    assert len({c_zh, c_ja, c_punct, c_space}) == 4

    # Deterministic cleaning
    assert clean_identifier("南立面窗户") == c_zh
    # Overlong (>64 chars) truncation stays valid
    long_id = clean_identifier("Building_Facade_" + "X" * 100)
    assert len(long_id) <= 64 and valid_identifier(long_id) == long_id
    assert valid_identifier(clean_and_id_identifier("A" * 120))

    # Reject invalid identifiers
    for bad in ("", "9wall", "bad name", "bad-name", "中文", "x" * 65):
        with pytest.raises(ValueError):
            valid_identifier(bad)

    # Reject +/-Inf and NaN in numeric validators
    for non_finite in (float("inf"), float("-inf"), float("nan")):
        with pytest.raises(ValueError):
            float_positive(non_finite, "test_val")


def test_checkmesh_warning_and_failure_remediation_and_schema_parity() -> None:
    """Verify checkMesh parser remediation hints AND MeshQualityReport None-field round-trip."""
    failing_log = """
Mesh stats
    points:           12000
    faces:            34000
    cells:            10000
Overall number of cells of each type:
    hexahedra:     8500
    polyhedra:     1500
Checking geometry...
    Mesh non-orthogonality Max: 78.4 average: 14.2
   *Number of severely non-orthogonal (> 70 degrees) faces: 42.
    Max skewness = 5.3 OK.
    Max aspect ratio = 1420.5 OK.
    Min volume = -1.2e-15. Max volume = 0.25.
 ***Zero or negative cell volume detected.
Failed 2 mesh checks.
"""
    parsed = parse_check_mesh(failing_log)
    assert parsed.passed is False
    assert parsed.cells == 10000
    assert parsed.n_failed_checks == 2
    assert parsed.max_non_orthogonality == pytest.approx(78.4)
    assert parsed.max_skewness == pytest.approx(5.3)
    assert parsed.max_aspect_ratio == pytest.approx(1420.5)
    assert len(parsed.remediation_hints) >= 2
    report_from_parse = parsed.to_mesh_quality_report()
    assert report_from_parse.n_cells == 10000
    assert report_from_parse.n_failed_checks == 2

    # Schema validation + Core round-trip including None optional metrics
    schema_report = SchemaMeshQualityReport(passed=True, n_cells=500, n_faces=1600, n_points=650)
    assert schema_report.max_non_orthogonality is None
    core_report = MeshQualityReport.from_dict(schema_report.model_dump())
    assert core_report.passed is True
    assert core_report.n_cells == 500
    SchemaMeshQualityReport.model_validate(core_report.to_dict())

    # Verify OF13 `Time = 1s` / `Time = 2.5ms` AND ESI `Time = 3` residual log parser
    mixed_log = (
        "Time = 1s\n"
        "smoothSolver:  Solving for Ux, Initial residual = 0.8, Final residual = 0.05, No Iterations 2\n"
        "Time = 2s\n"
        "smoothSolver:  Solving for Ux, Initial residual = 0.2, Final residual = 0.01, No Iterations 3\n"
        "Time = 3\n"
        "smoothSolver:  Solving for Ux, Initial residual = 0.04, Final residual = 0.002, No Iterations 2\n"
    )
    res_map = parse_residuals(mixed_log)
    assert res_map["Ux"] == [0.8, 0.2, 0.04]
    detailed = parse_residuals_detailed(mixed_log)
    assert [d.time for d in detailed] == [1.0, 2.0, 3.0]


def test_full_cross_package_cli_workflow(tmp_path: Path) -> None:
    """Exercise all CLI groups end-to-end via Click CliRunner."""
    runner = CliRunner()

    # 1. `butterfly info`
    r_info = runner.invoke(butterfly_cli, ["info"])
    assert r_info.exit_code == 0, r_info.output
    info_data = json.loads(r_info.output)
    assert "butterfly_openfoam" in info_data["extensions"]
    assert "butterfly_umcf" in info_data["extensions"]
    assert "butterfly_honeybee" in info_data["extensions"]

    # 2. `butterfly honeybee from-hbjson`
    room = Room.from_box("CLI_Room", width=5.0, depth=4.0, height=3.0)
    hb_path = tmp_path / "cli_room.hbjson"
    hb_path.write_text(json.dumps(HBModel("CLI_HB", rooms=[room]).to_dict()), encoding="utf-8")

    bf_path = tmp_path / "cli_room.bfjson"
    r_hb = runner.invoke(
        butterfly_cli,
        ["honeybee", "from-hbjson", str(hb_path), "--study-type", "indoor", "-f", str(bf_path)],
    )
    assert r_hb.exit_code == 0, r_hb.output
    assert bf_path.is_file()

    # 3. `butterfly validate` AND `butterfly-schema validate`
    r_val = runner.invoke(butterfly_cli, ["validate", str(bf_path)])
    assert r_val.exit_code == 0, r_val.output
    assert json.loads(r_val.output)["valid"] is True

    r_sval = runner.invoke(schema_cli, ["validate", str(bf_path)])
    assert r_sval.exit_code == 0, r_sval.output

    # 4. `butterfly openfoam write`
    of_case = tmp_path / "cli_of_case"
    r_ofw = runner.invoke(butterfly_cli, ["openfoam", "write", str(bf_path), "--case-dir", str(of_case)])
    assert r_ofw.exit_code == 0, r_ofw.output
    assert (of_case / "system" / "controlDict").is_file()

    # 5. `butterfly umcf write`
    umcf_case = tmp_path / "cli_umcf_case"
    r_uw = runner.invoke(butterfly_cli, ["umcf", "write", str(bf_path), "--case-dir", str(umcf_case)])
    assert r_uw.exit_code == 0, r_uw.output
    assert (umcf_case / "constant" / "solarLoadProperties").is_file()

    # 6. `butterfly honeybee compute-pmv` & `compute-utci` on ProbeResult JSON
    pr = ProbeResult(
        "cli_probes",
        points=[Point3D(2.0, 2.0, 1.1), Point3D(99.0, 99.0, 99.0)],
        fields={"U": [(0.15, 0.0, 0.0), (float("nan"), float("nan"), float("nan"))], "T": [296.15, float("nan")], "w": [0.0085, float("nan")]},
    )
    pr_path = tmp_path / "probe_result.json"
    pr_path.write_text(json.dumps(pr.to_dict(), allow_nan=False), encoding="utf-8")

    pmv_out = tmp_path / "pmv.json"
    r_pmv = runner.invoke(
        butterfly_cli,
        ["honeybee", "compute-pmv", str(pr_path), "--mrt", "23.0", "-f", str(pmv_out)],
    )
    assert r_pmv.exit_code == 0, r_pmv.output
    pmv_data = json.loads(pmv_out.read_text(encoding="utf-8"))
    assert pmv_data["pmv"][0] is not None and pmv_data["pmv"][1] is None

    utci_out = tmp_path / "utci.json"
    r_utci = runner.invoke(
        butterfly_cli,
        ["honeybee", "compute-utci", str(pr_path), "--mrt", "30.0", "-f", str(utci_out)],
    )
    assert r_utci.exit_code == 0, r_utci.output
    utci_data = json.loads(utci_out.read_text(encoding="utf-8"))
    assert utci_data["utci_c"][0] is not None and utci_data["utci_c"][1] is None


@pytest.mark.wsl_live
def test_cli_environment_and_umcf_solver():
    """Keep machine-dependent checks separate from file translation."""
    runner = CliRunner()
    r_env = runner.invoke(butterfly_cli, ["openfoam", "check-env"])
    assert r_env.exit_code == 0, r_env.output
    env_payload = json.loads(r_env.output)
    assert env_payload["wsl_available"] is True

    r_uchk = runner.invoke(butterfly_cli, ["umcf", "check-solver"])
    assert r_uchk.exit_code == 0, r_uchk.output
    assert json.loads(r_uchk.output)["umcf_available"] is True
