"""Unit tests for core-independent butterfly_openfoam modules."""
from __future__ import annotations

import math
from pathlib import Path
from unittest import mock

import pytest

from butterfly_openfoam.checkmesh_parser import parse_check_mesh
from butterfly_openfoam.dialect import (
    ESI_V2406,
    ESI_V2412,
    FOUNDATION_V13,
    get_dialect,
)
from butterfly_openfoam.foamfile import (
    DIM_KINEMATIC_VISCOSITY,
    DIM_VELOCITY,
    FoamDimension,
    FoamDimensionedValue,
    FoamFile,
    FoamHeader,
    FoamInclude,
    FoamList,
    FoamQuoted,
    FoamUniform,
    parse_foam_file,
)
from butterfly_openfoam.postprocess_parser import (
    SampledSetData,
    align_samples_to_query_points,
    parse_ascii_vtk,
    parse_sets_csv,
    parse_sets_directory,
    parse_sets_raw,
    parse_surface_field_value,
)
from butterfly_openfoam.wsl import (
    WSLConfig,
    parse_continuity_errors,
    convergence_iterations,
    written_time_directory,
    parse_residuals,
    parse_residuals_detailed,
    win_to_wsl_path,
    wsl_to_win_path,
)


# ---------------------------------------------------------------------------
# foamfile tests
# ---------------------------------------------------------------------------


def test_foamfile_roundtrip_and_formatting(tmp_path: Path) -> None:
    ff = FoamFile(
        header=FoamHeader(foam_class="dictionary", foam_object="fvSolution", location="system"),
        includes=[FoamInclude("include/extraDict")],
        data={
            "solvers": {
                "p": {"solver": "GAMG", "tolerance": 1e-6, "relTol": 0.1},
                "(U|k|epsilon|omega)": {
                    "solver": "smoothSolver",
                    "smoother": "symGaussSeidel",
                    "tolerance": 1e-5,
                    "relTol": 0.1,
                },
            },
            "SIMPLE": {
                "nNonOrthogonalCorrectors": 1,
                "consistent": True,
                "residualControl": {"p": 1e-4, "U": 1e-4},
            },
        },
    )
    rendered = ff.to_string()
    assert "Version:  13" in rendered
    assert 'object      fvSolution;' in rendered
    assert '#include "include/extraDict"' in rendered
    assert '"(U|k|epsilon|omega)"' in rendered
    assert "consistent       true;" in rendered

    out_path = ff.write(tmp_path / "system" / "fvSolution")
    raw_bytes = out_path.read_bytes()
    assert b"\r\n" not in raw_bytes  # LF endings for WSL2/Linux

    parsed = FoamFile.from_file(out_path)
    assert parsed.header.foam_object == "fvSolution"
    assert parsed.header.location == "system"
    assert parsed.data["solvers"]["p"]["solver"] == "GAMG"
    assert parsed.data["solvers"]["(U|k|epsilon|omega)"]["smoother"] == "symGaussSeidel"
    assert parsed.data["SIMPLE"]["consistent"] is True
    assert parsed.data["SIMPLE"]["nNonOrthogonalCorrectors"] == 1
    assert len(parsed.includes) == 1
    assert parsed.includes[0].path == "include/extraDict"


def test_foamfile_dimensions_uniform_and_comments() -> None:
    sample = """
    /* multi-line
       header comment */
    FoamFile
    {
        version 2.0;
        format ascii;
        class volVectorField;
        object U;
    }
    // single line comment
    dimensions [0 1 -1 0 0 0 0];
    internalField uniform (5 0 0);
    boundaryField
    {
        inlet
        {
            type fixedValue;
            value uniform (5 0 0);
        }
        walls
        {
            type noSlip;
        }
    }
    """
    parsed = parse_foam_file(sample)
    assert parsed.header.foam_class == "volVectorField"
    assert parsed.header.include_version is True
    assert parsed.data["dimensions"] == DIM_VELOCITY
    assert parsed.data["internalField"] == FoamUniform([5, 0, 0])
    assert parsed.data["boundaryField"]["walls"]["type"] == "noSlip"

    # Dimensioned value formatting
    dv = FoamDimensionedValue("nu", DIM_KINEMATIC_VISCOSITY, 1.5e-5)
    assert dv.format() == "nu [0 2 -1 0 0 0 0] 1.5e-05"
    assert FoamDimension.parse("[0 2 -1 0 0 0 0]") == DIM_KINEMATIC_VISCOSITY


# ---------------------------------------------------------------------------
# dialect tests
# ---------------------------------------------------------------------------


def test_dialect_foundation_v13_vs_esi() -> None:
    of13 = get_dialect("foundation_v13")
    esi = get_dialect("esi_v2412")
    assert of13 is FOUNDATION_V13
    assert esi is ESI_V2412
    assert get_dialect("esi_v2406") is ESI_V2406

    # Solver resolution
    s13 = of13.resolve_solver("simpleFoam", steady=True)
    assert s13.control_dict_key == "solver"
    assert s13.control_dict_value == "incompressibleFluid"
    assert s13.command == ("foamRun", "-solver", "incompressibleFluid")

    s13_buoy = of13.resolve_solver("buoyantSimpleFoam", steady=True, buoyant=True)
    assert s13_buoy.control_dict_value == "fluid"
    assert s13_buoy.command == ("foamRun", "-solver", "fluid")

    s13_umcf = of13.resolve_solver("urbanMicroclimate")
    assert s13_umcf.command == ("foamRun", "-solver", "urbanMicroclimate")

    s_esi = esi.resolve_solver("simpleFoam", steady=True)
    assert s_esi.control_dict_key == "application"
    assert s_esi.control_dict_value == "simpleFoam"
    assert s_esi.command == ("simpleFoam",)

    s_esi_b = esi.resolve_solver("buoyantBoussinesqSimpleFoam", steady=True, buoyant=True)
    assert s_esi_b.command == ("buoyantBoussinesqSimpleFoam",)

    # Turbulence dicts
    p13, f13 = of13.build_turbulence_dict("RAS", "kOmegaSST")
    assert p13 == "constant/momentumTransport"
    assert "model            kOmegaSST;" in f13.to_string()

    pe, fe = esi.build_turbulence_dict("RAS", "kOmegaSST")
    assert pe == "constant/turbulenceProperties"
    assert "RASModel         kOmegaSST;" in fe.to_string()

    # Physical/transport properties
    pp13, fp13 = of13.build_incompressible_properties(1.5e-5)
    assert pp13 == "constant/physicalProperties"
    assert "viscosityModel   constant;" in fp13.to_string()

    ppe, fpe = esi.build_incompressible_properties(1.5e-5)
    assert ppe == "constant/transportProperties"
    assert "transportModel   Newtonian;" in fpe.to_string()

    # Surface features
    sf13, sff13 = of13.build_surface_features_dict(["model.stl"])
    assert sf13 == "system/surfaceFeaturesDict"
    assert '"model.stl"' in sff13.to_string()

    sfe, sffe = esi.build_surface_features_dict(["model.stl"])
    assert sfe == "system/surfaceFeatureExtractDict"
    assert "extractFromSurface" in sffe.to_string()

    # Post-processing sets
    sets13 = of13.build_sets_function_object("bfPostProbes", ["U", "p"], [(1, 2, 3)])
    assert "type             points;" in sets13.to_string()
    assert of13.post_process_command("bfPostProbes") == [
        "foamPostProcess",
        "-func",
        "bfPostProbes",
        "-latestTime",
    ]

    sets_esi = esi.build_sets_function_object("bfPostProbes", ["U", "p"], [(1, 2, 3)])
    assert "type             cloud;" in sets_esi.to_string()
    assert esi.post_process_command("bfPostProbes") == [
        "postProcess",
        "-func",
        "bfPostProbes",
        "-latestTime",
    ]


# ---------------------------------------------------------------------------
# checkMesh parser tests
# ---------------------------------------------------------------------------


SAMPLE_CHECKMESH_OK = """
Mesh stats
    points:           12345
    faces:            34567
    internal faces:   32100
    cells:            11000
    faces per cell:   6.02
    boundary patches: 6
    point zones:      0
    face zones:       0
    cell zones:       0

Overall number of cells of each type:
    hexahedra:     10500
    prisms:        300
    wedges:        0
    pyramids:      0
    tet wedges:    0
    tetrahedra:    0
    polyhedra:     200

Checking geometry...
    Overall domain bounding box (0 0 0) (20 10 8)
    Max aspect ratio = 4.25 OK.
    Minimum face area = 0.0025. Maximum face area = 1.0.  Face area magnitudes OK.
    Min volume = 0.000125. Max volume = 1.0.  Total volume = 1600.  Cell volumes OK.
    Mesh non-orthogonality Max: 52.3 average: 8.1
    Non-orthogonality check OK.
    Face pyramids OK.
    Max skewness = 1.45 OK.

Mesh OK.
"""

SAMPLE_CHECKMESH_BAD = """
Mesh stats
    points:           500
    faces:            1200
    internal faces:   1000
    cells:            350
Checking geometry...
    Max aspect ratio = 150.0 OK.
    Min volume = -1e-6. Max volume = 0.5.  Total volume = 100.
    Mesh non-orthogonality Max: 78.4 average: 18.2
    Number of severely non-orthogonal faces: 14.
    Max skewness = 5.2 not OK.
Failed 2 mesh checks.
"""


def test_parse_check_mesh_ok_and_bad() -> None:
    ok = parse_check_mesh(SAMPLE_CHECKMESH_OK)
    assert ok.passed is True
    assert ok.cells == 11000
    assert ok.points == 12345
    assert ok.faces == 34567
    assert ok.max_non_orthogonality == pytest.approx(52.3)
    assert ok.avg_non_orthogonality == pytest.approx(8.1)
    assert ok.max_skewness == pytest.approx(1.45)
    assert ok.max_aspect_ratio == pytest.approx(4.25)
    assert ok.cell_types["hexahedra"] == 10500
    assert ok.bounding_box_min == (0.0, 0.0, 0.0)
    assert ok.bounding_box_max == (20.0, 10.0, 8.0)
    assert ok.recommended_non_orthogonal_correctors == 0

    bad = parse_check_mesh(SAMPLE_CHECKMESH_BAD)
    assert bad.passed is False
    assert bad.n_failed_checks == 2
    assert bad.n_severely_non_orthogonal == 14
    assert bad.recommended_non_orthogonal_correctors == 3
    assert len(bad.warnings) >= 3
    assert len(bad.remediation_hints) >= 3


# ---------------------------------------------------------------------------
# postprocess_parser tests
# ---------------------------------------------------------------------------


def test_postprocess_sets_and_index_preserving_nan(tmp_path: Path) -> None:
    # Simulate OpenFOAM `sets` raw output where middle point (inside building) was dropped!
    raw_u = """
# x y z U
1.0 1.0 1.5 2.5 0.1 -0.2
5.0 1.0 1.5 3.0 0.0 0.0
"""
    raw_p = """
# x y z p
1.0 1.0 1.5 1.25
5.0 1.0 1.5 -0.4
"""
    (tmp_path / "cloud_U.xy").write_text(raw_u, encoding="utf-8")
    (tmp_path / "cloud_p.xy").write_text(raw_p, encoding="utf-8")

    merged = parse_sets_directory(tmp_path, set_name="cloud")
    assert len(merged.points) == 2
    assert merged.fields["U"][0] == pytest.approx((2.5, 0.1, -0.2))
    assert merged.fields["p"][1] == pytest.approx(-0.4)

    query_points = [
        (1.0, 1.0, 1.5),
        (3.0, 1.0, 1.5),  # Out of domain / inside obstacle!
        (5.0, 1.0, 1.5),
        (99.0, 99.0, 99.0),  # Way outside domain!
    ]
    aligned = align_samples_to_query_points(query_points, merged)
    assert aligned.n_points == 4
    assert aligned.n_valid == 2
    assert aligned.out_of_domain_indices == [1, 3]
    assert aligned.fields["p"][0] == pytest.approx(1.25)
    assert math.isnan(aligned.fields["p"][1])  # type: ignore[arg-type]
    assert aligned.fields["p"][2] == pytest.approx(-0.4)
    assert math.isnan(aligned.fields["p"][3])  # type: ignore[arg-type]
    assert aligned.fields["U"][0] == pytest.approx((2.5, 0.1, -0.2))
    assert all(math.isnan(c) for c in aligned.fields["U"][1])  # type: ignore[union-attr]
    assert aligned.fields["U"][2] == pytest.approx((3.0, 0.0, 0.0))


def test_parse_sets_csv_and_vtk_and_balance() -> None:
    csv_text = "x,y,z,p,U_x,U_y,U_z\n0.5,0.5,1.5,0.12,4.0,0.5,-0.1\n"
    parsed_csv = parse_sets_csv(csv_text)
    assert parsed_csv.points == [(0.5, 0.5, 1.5)]
    assert parsed_csv.fields["p"] == [pytest.approx(0.12)]
    assert parsed_csv.fields["U"] == [pytest.approx((4.0, 0.5, -0.1))]

    vtk_text = """# vtk DataFile Version 2.0
cutPlane
ASCII
DATASET POLYDATA
POINTS 4 float
0 0 1.5
1 0 1.5
1 1 1.5
0 1 1.5
POLYGONS 1 5
4 0 1 2 3
POINT_DATA 4
FIELD attributes 2
p 1 4 float
0.1 0.2 0.3 0.4
U 3 4 float
1 0 0 2 0 0 3 0 0 4 0 0
"""
    vtk = parse_ascii_vtk(vtk_text)
    assert len(vtk.points) == 4
    assert vtk.faces == [(0, 1, 2, 3)]
    assert vtk.point_data["p"] == pytest.approx([0.1, 0.2, 0.3, 0.4])
    assert vtk.point_data["U"][2] == pytest.approx((3.0, 0.0, 0.0))

    dat_text = "# Time sum(phi)\n10 0.00012\n20 -0.00003\n"
    bal = parse_surface_field_value(dat_text)
    assert bal["Time"] == [10.0, 20.0]
    assert bal["sum(phi)"] == pytest.approx([0.00012, -0.00003])


# ---------------------------------------------------------------------------
# WSL helpers & residual parser tests
# ---------------------------------------------------------------------------


SAMPLE_SOLVER_LOG = """
Time = 1
smoothSolver:  Solving for Ux, Initial residual = 1.0, Final residual = 0.05, No Iterations 4
smoothSolver:  Solving for Uy, Initial residual = 0.8, Final residual = 0.04, No Iterations 3
smoothSolver:  Solving for Uz, Initial residual = 0.5, Final residual = 0.02, No Iterations 3
GAMG:  Solving for p, Initial residual = 0.9, Final residual = 0.08, No Iterations 5
GAMG:  Solving for p, Initial residual = 0.3, Final residual = 0.01, No Iterations 4
time step continuity errors : sum local = 1.2e-05, global = -3.4e-08, cumulative = -3.4e-08
smoothSolver:  Solving for k, Initial residual = 0.4, Final residual = 0.01, No Iterations 3
smoothSolver:  Solving for omega, Initial residual = 0.6, Final residual = 0.02, No Iterations 4
smoothSolver:  Solving for w, Initial residual = 0.2, Final residual = 0.005, No Iterations 2

Time = 2
smoothSolver:  Solving for Ux, Initial residual = 0.12, Final residual = 0.005, No Iterations 3
GAMG:  Solving for p, Initial residual = 0.15, Final residual = 0.009, No Iterations 4
"""


def test_steady_convergence_requires_an_explicit_current_run_marker() -> None:
    for solver in ("SIMPLE", "PIMPLE"):
        log = f"Time = 45s\n{solver} solution converged in 45 iterations\n\nEnd\n"
        assert convergence_iterations(log) == 45
        assert convergence_iterations(log + "Time = 1s\nEnd") is None
    assert convergence_iterations("PIMPLE: converged in 3 iterations\nEnd") is None
    assert convergence_iterations("Time = 20s\nFinal residual = 1e-9\nEnd") is None


def test_result_time_matches_current_run_even_with_newer_old_folders(tmp_path):
    for label in ('0', '50', '100', '0.013', 'postProcessing'):
        (tmp_path / label).mkdir()
    assert written_time_directory(tmp_path, 'Time = 100s\nTime = 50s\nEnd') == '50'
    assert written_time_directory(tmp_path, 'Time = 50.0\nEnd') == '50'
    assert written_time_directory(tmp_path, '  Time = 1.3e-2 s\nEnd') == '0.013'
    assert written_time_directory(tmp_path, 'Time = 0s') is None
    assert written_time_directory(tmp_path, 'Time = 27s') is None
    assert written_time_directory(tmp_path, 'Time = ..') is None
    assert written_time_directory(tmp_path, 'ExecutionTime = 100 s') is None


def test_parse_residuals_and_paths() -> None:
    res = parse_residuals(SAMPLE_SOLVER_LOG)
    assert res["Ux"] == [1.0, 0.12]
    assert res["p"] == [0.9, 0.15]  # First initial residual per time step
    assert res["k"] == [0.4]
    assert res["omega"] == [0.6]
    assert res["w"] == [0.2]

    detailed = parse_residuals_detailed(SAMPLE_SOLVER_LOG)
    assert len(detailed) == 10
    assert detailed[0].time == 1.0
    assert detailed[-1].time == 2.0

    cont = parse_continuity_errors(SAMPLE_SOLVER_LOG)
    assert len(cont) == 1
    assert cont[0]["sum_local"] == pytest.approx(1.2e-5)

    # Pure-Python fallback path translation
    assert win_to_wsl_path(r"C:\work\butterfly-next", use_wslpath=False) == "/mnt/c/work/butterfly-next"
    assert wsl_to_win_path("/mnt/c/work/butterfly-next", use_wslpath=False) == r"C:\work\butterfly-next"
    assert (
        wsl_to_win_path("/home/demo/OpenFOAM", distro="Ubuntu-24.04", use_wslpath=False)
        == r"\\wsl.localhost\Ubuntu-24.04\home\demo\OpenFOAM"
    )

    cfg = WSLConfig()
    assert WSLConfig.from_dict(cfg.to_dict()) == cfg
