"""Tests for spatial post-processing payloads (cutting planes, surfaces, streamlines, CLI contract)."""
from __future__ import annotations

from contextlib import contextmanager
import json
import math
from pathlib import Path
from typing import Any, Iterator
from unittest import mock

from click.testing import CliRunner
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
import pytest

from butterfly.boundarycondition import PressureOutletBC, SymmetryBC, VelocityInletBC, WallBC
from butterfly.model import Model
from butterfly.probe import CuttingPlane, IsoSurface, PatchSample, PostProcessSettings, ProbeCloud, StreamLines
from butterfly.result import MeshResult, ProbeResult
from butterfly.surface import BoundarySurface

from butterfly_openfoam.cli import openfoam as openfoam_cli
from butterfly_openfoam.postprocess import (
    _vtk_to_mesh_result,
    run_post_process,
    run_surfaces,
    serialize_post_process_results,
)
from butterfly_openfoam.postprocess_parser import (
    ParsedVTKPolyData,
    parse_ascii_vtk,
    parse_ascii_vtk_file,
    parse_sets_directory,
)
from butterfly_openfoam.wsl import CommandResult, WSLConfig


# ---------------------------------------------------------------------------
# Helpers / fixtures
# ---------------------------------------------------------------------------

def _make_model_with_spatial_queries(
    *,
    surface_format: str = "vtk",
    include_probes: bool = True,
    include_surfaces: bool = True,
    include_streamlines: bool = True,
) -> Model:
    faces = [
        BoundarySurface(
            "inlet",
            Face3D([Point3D(0, 0, 0), Point3D(0, 4, 0), Point3D(0, 4, 4), Point3D(0, 0, 4)]),
            VelocityInletBC(Vector3D(2.0, 0.0, 0.0)),
        ),
        BoundarySurface(
            "outlet",
            Face3D([Point3D(10, 0, 0), Point3D(10, 4, 0), Point3D(10, 4, 4), Point3D(10, 0, 4)]),
            PressureOutletBC(0.0),
        ),
        BoundarySurface(
            "ground",
            Face3D([Point3D(0, 0, 0), Point3D(10, 0, 0), Point3D(10, 4, 0), Point3D(0, 4, 0)]),
            WallBC(),
        ),
        BoundarySurface(
            "top",
            Face3D([Point3D(0, 0, 4), Point3D(10, 0, 4), Point3D(10, 4, 4), Point3D(0, 4, 4)]),
            SymmetryBC(),
        ),
    ]
    pp = PostProcessSettings(
        probe_clouds=(
            [ProbeCloud("pgrid", [Point3D(1, 2, 1.5), Point3D(99, 99, 99)], fields=["U", "p"])]
            if include_probes
            else []
        ),
        cutting_planes=(
            [
                CuttingPlane("cut_interp", Point3D(5, 2, 1.5), Vector3D(0, 0, 1), fields=["U", "p"], interpolate=True),
                CuttingPlane("cut_cell", Point3D(5, 2, 2.5), Vector3D(0, 0, 1), fields=["U", "p"], interpolate=False),
                CuttingPlane("cut_empty", Point3D(5, 2, 99.0), Vector3D(0, 0, 1), fields=["U", "p"], interpolate=True),
            ]
            if include_surfaces
            else []
        ),
        iso_surfaces=(
            [IsoSurface("iso_u", iso_field="U", iso_value=2.0, fields=["U", "p"])]
            if include_surfaces
            else []
        ),
        patch_samples=(
            [PatchSample("patch_ground", patches=["ground"], fields=["p", "U"], interpolate=False)]
            if include_surfaces
            else []
        ),
        stream_lines=(
            [
                StreamLines("sl_valid", [Point3D(1, 2, 1.5)], fields=["U", "p"]),
                StreamLines("sl_empty", [Point3D(99, 99, 99)], fields=["U", "p"]),
            ]
            if include_streamlines
            else []
        ),
        set_format="raw",
        surface_format=surface_format,
    )
    return Model("spatial_demo", surfaces=faces, post_process=pp)


SAMPLE_MIXED_NGON_CELL_VTK = """# vtk DataFile Version 2.0
sampleSurface
ASCII
DATASET POLYDATA
POINTS 8 float
0 0 1.5
1 0 1.5
2 0 1.5
2 1 1.5
1 2 1.5
0 2 1.5
-1 1 1.5
0 1 1.5
POLYGONS 3 16
3 0 1 7
4 1 2 3 7
6 0 7 3 4 5 6
CELL_DATA 3
FIELD attributes 2
p 1 3 float
10.0 20.0 30.0
U 3 3 float
1 0 0 2 0 0 3 0 0
"""

SAMPLE_INTERP_POINT_VTK = """# vtk DataFile Version 2.0
sampleSurface
ASCII
DATASET POLYDATA
POINTS 5 float
0 0 1.5
2 0 1.5
2 2 1.5
1 3 1.5
0 2 1.5
POLYGONS 1 6
5 0 1 2 3 4
POINT_DATA 5
FIELD attributes 2
p 1 5 float
0.5 1.5 nan inf -2.0
U 3 5 float
1 0 0
2 0 0
3 0 0
inf 0 0
5 0 0
"""

SAMPLE_OF13_STREAMLINES_VTK = """# vtk DataFile Version 2.0
tracks
ASCII
DATASET POLYDATA
POINTS 6 float
0 0 1.5
1 0 1.5
2 0.2 1.5
0 1 1.5
1 1 1.5
2 1.1 1.5
LINES 2 8
3 0 1 2
3 3 4 5
POINT_DATA 6
FIELD attributes 3
age 1 6 float
0.0 0.5 1.0 0.0 0.4 0.9
p 1 6 float
1.0 0.8 0.6 1.1 nan 0.5
U 3 6 float
2 0 0 2.1 0.1 0 2.2 0.2 0
1.9 0 0 2.0 0 0 2.1 0.1 0
"""


# ---------------------------------------------------------------------------
# 1. VTK parser format validation & diagnostics (no fake success)
# ---------------------------------------------------------------------------


def test_parse_ascii_vtk_rejects_binary_xml_and_non_polydata(tmp_path: Path) -> None:
    binary_vtk = tmp_path / "binary.vtk"
    binary_vtk.write_bytes(
        b"# vtk DataFile Version 2.0\nsampleSurface\nBINARY\nDATASET POLYDATA\nPOINTS 1 float\n\x00\x00\x80\x3f\x00\x00\x00\x00\x00\x00\x00\x00"
    )
    with pytest.raises(ValueError, match="(?i)binary"):
        parse_ascii_vtk_file(binary_vtk)

    vtp_file = tmp_path / "cut.vtp"
    vtp_file.write_text('<?xml version="1.0"?>\n<VTKFile type="PolyData"></VTKFile>\n', encoding="utf-8")
    with pytest.raises(ValueError, match="(?i)xml"):
        parse_ascii_vtk_file(vtp_file)

    xml_in_vtk = tmp_path / "disguised.vtk"
    xml_in_vtk.write_text('<VTKFile type="PolyData"></VTKFile>\n', encoding="utf-8")
    with pytest.raises(ValueError, match="(?i)xml"):
        parse_ascii_vtk_file(xml_in_vtk)

    unstructured = """# vtk DataFile Version 2.0
grid
ASCII
DATASET UNSTRUCTURED_GRID
POINTS 1 float
0 0 0
"""
    with pytest.raises(ValueError, match="UNSTRUCTURED_GRID"):
        parse_ascii_vtk(unstructured)

    with pytest.raises(ValueError, match="(?i)empty"):
        parse_ascii_vtk("   \n\t ")

    with pytest.raises(ValueError, match="(?i)header"):
        parse_ascii_vtk("not a vtk file\n1 2 3\n")

    truncated = """# vtk DataFile Version 2.0
cut
ASCII
DATASET POLYDATA
POINTS 3 float
0 0 0
1 0 0
"""
    with pytest.raises(ValueError, match="(?i)truncated"):
        parse_ascii_vtk(truncated)


def test_parse_ascii_vtk_supports_vtk51_offsets_and_scalars_vectors_in_cell_data() -> None:
    vtk51_text = """# vtk DataFile Version 5.1
cutPlane
ASCII
DATASET POLYDATA
POINTS 5 float
0 0 0
1 0 0
1 1 0
0 1 0
0.5 2 0
POLYGONS 3 7
OFFSETS vtktypeint64
0 4 7
CONNECTIVITY vtktypeint64
0 1 2 3 3 2 4
CELL_DATA 2
SCALARS p float 1
LOOKUP_TABLE default
11.5 22.5
VECTORS U float
1 0 0
0 2 0
"""
    parsed = parse_ascii_vtk(vtk51_text)
    assert len(parsed.points) == 5
    assert parsed.faces == [(0, 1, 2, 3), (3, 2, 4)]
    assert parsed.cell_data["p"] == pytest.approx([11.5, 22.5])
    assert parsed.cell_data["U"] == [pytest.approx((1.0, 0.0, 0.0)), pytest.approx((0.0, 2.0, 0.0))]


def test_parse_ascii_vtk_empty_valid_polydata() -> None:
    empty_vtk = """# vtk DataFile Version 2.0
emptySurface
ASCII
DATASET POLYDATA
POINTS 0 float
POLYGONS 0 0
"""
    parsed = parse_ascii_vtk(empty_vtk)
    assert parsed.points == []
    assert parsed.faces == []
    assert parsed.lines == []
    assert _vtk_to_mesh_result(parsed, identifier="empty_plane", time_step="60") is None


# ---------------------------------------------------------------------------
# 2. Polygon triangulation, cell_data count preservation, finite remapping
# ---------------------------------------------------------------------------


def test_vtk_to_mesh_result_preserves_cell_data_across_ngon_triangulation() -> None:
    parsed = parse_ascii_vtk(SAMPLE_MIXED_NGON_CELL_VTK)
    assert len(parsed.faces) == 3  # 1 tri + 1 quad + 1 hexagon

    mr = _vtk_to_mesh_result(parsed, identifier="cut_cell", time_step="60")
    assert isinstance(mr, MeshResult)
    # 1 tri + 1 quad + 4 fan-triangles from 6-gon = 6 faces total
    assert len(mr.mesh.faces) == 6
    assert len(mr.fields["p"]) == 6
    assert len(mr.fields["U"]) == 6

    assert mr.fields["p"] == pytest.approx([10.0, 20.0, 30.0, 30.0, 30.0, 30.0])
    assert mr.fields["U"] == [
        pytest.approx((1.0, 0.0, 0.0)),
        pytest.approx((2.0, 0.0, 0.0)),
        pytest.approx((3.0, 0.0, 0.0)),
        pytest.approx((3.0, 0.0, 0.0)),
        pytest.approx((3.0, 0.0, 0.0)),
        pytest.approx((3.0, 0.0, 0.0)),
    ]

    # Roundtrip through MeshResult.to_dict() -> strict JSON -> MeshResult.from_dict()
    as_dict = mr.to_dict()
    encoded = json.dumps(as_dict, allow_nan=False)
    reloaded = MeshResult.from_dict(json.loads(encoded))
    assert len(reloaded.mesh.faces) == 6
    assert len(reloaded.fields["p"]) == 6
    assert reloaded.time_step == pytest.approx(60.0)


def test_vtk_to_mesh_result_sanitizes_nonfinite_vertices_duplicates_and_fields() -> None:
    # Point 2 is NaN -> face 1 referencing point 2 is dropped, remaining vertices remapped 0..4 -> 0..3
    # Face 0 has closing duplicate (0,1,3,0) -> cleaned to tri (0,1,2) in remapped space
    # Face 2 is degenerate (0,1) -> skipped
    # Face 3 is valid quad (0,1,4,3) -> remapped to (0,1,3,2)
    vtk = ParsedVTKPolyData(
        points=[
            (0.0, 0.0, 0.0),
            (1.0, 0.0, 0.0),
            (float("nan"), 0.0, 0.0),  # bad vertex at index 2
            (0.0, 1.0, 0.0),
            (1.0, 1.0, 0.0),
        ],
        faces=[
            (0, 1, 3, 0),       # orig 0: valid tri after dedup
            (0, 1, 2),          # orig 1: touches NaN point -> dropped
            (0, 1),             # orig 2: degenerate -> dropped
            (0, 1, 4, 3),       # orig 3: valid quad
        ],
        point_data={
            "T": [290.0, float("inf"), 295.0, 300.0, 1e200],
        },
        cell_data={
            "p": [1.0, 2.0, 3.0, 4.0],
        },
    )
    mr = _vtk_to_mesh_result(vtk, identifier="clean-slice.1", time_step="100")
    assert isinstance(mr, MeshResult)
    assert mr.identifier == "clean_slice_1"
    assert len(mr.mesh.vertices) == 4
    assert len(mr.mesh.faces) == 2
    # All face indices in range 0..3
    for face in mr.mesh.faces:
        assert all(0 <= vi < 4 for vi in face)
    # POINT_DATA remapped to 4 finite vertices; inf and 1e200 become NaN -> JSON None
    assert len(mr.fields["T"]) == 4
    # CELL_DATA preserved for kept faces orig 0 and orig 3 only -> length 2 == len(faces)
    assert mr.fields["p"] == pytest.approx([1.0, 4.0])

    d = mr.to_dict()
    encoded = json.dumps(d, allow_nan=False)
    parsed_json = json.loads(encoded)
    assert parsed_json["fields"]["T"] == [290.0, None, 300.0, None]
    assert parsed_json["fields"]["p"] == [1.0, 4.0]
    MeshResult.from_dict(parsed_json)


def test_vtk_to_mesh_result_interpolated_ngon_with_nan_inf_fields() -> None:
    parsed = parse_ascii_vtk(SAMPLE_INTERP_POINT_VTK)
    mr = _vtk_to_mesh_result(parsed, identifier="cut_interp", time_step="60")
    assert isinstance(mr, MeshResult)
    assert len(mr.mesh.vertices) == 5
    # 5-gon fan-triangulated into 3 triangles
    assert len(mr.mesh.faces) == 3
    assert len(mr.fields["p"]) == 5
    assert len(mr.fields["U"]) == 5

    d = mr.to_dict()
    encoded = json.dumps(d, allow_nan=False)
    reloaded = json.loads(encoded)
    assert reloaded["fields"]["p"] == [0.5, 1.5, None, None, -2.0]
    assert reloaded["fields"]["U"][3] is None
    assert reloaded["fields"]["U"][4] == [5.0, 0.0, 0.0]


# ---------------------------------------------------------------------------
# 3. Streamlines serialization (finite coords, splits, cell_data, empty)
# ---------------------------------------------------------------------------


def test_streamline_to_dict_valid_and_splitting_nonfinite() -> None:
    parsed = parse_ascii_vtk(SAMPLE_OF13_STREAMLINES_VTK)
    parsed.time_step = 60.0
    payload = parsed.to_streamline_dict(identifier="sl_valid")

    encoded = json.dumps(payload, allow_nan=False)
    decoded = json.loads(encoded)
    assert decoded["type"] == "StreamlineResult"
    assert decoded["identifier"] == "sl_valid"
    assert decoded["time_step"] == 60.0
    assert len(decoded["points"]) == 6
    assert decoded["lines"] == [[0, 1, 2], [3, 4, 5]]
    assert len(decoded["point_data"]["age"]) == 6
    assert decoded["point_data"]["p"][4] is None
    assert decoded["point_data"]["U"][0] == [2.0, 0.0, 0.0]
    assert decoded["cell_data"] == {}

    # Non-finite point in middle of a polyline splits cleanly & preserves cell_data
    dirty = ParsedVTKPolyData(
        points=[
            (0.0, 0.0, 0.0),
            (1.0, 0.0, 0.0),
            (float("inf"), 0.0, 0.0),  # invalid index 2
            (3.0, 0.0, 0.0),
            (4.0, 0.0, 0.0),
        ],
        lines=[
            (0, 1, 1, 2, 3, 4),  # splits into [0,1] and [2,3] (new indices)
            (0,),                # degenerate <2 points -> dropped
        ],
        point_data={"p": [10.0, 20.0, 99.0, 30.0, float("nan")]},
        cell_data={"track_id": [7.0, 8.0]},
        time_step=12.5,
    )
    sp = dirty.to_streamline_dict(identifier="sl_split")
    json.dumps(sp, allow_nan=False)
    assert len(sp["points"]) == 4
    assert sp["lines"] == [[0, 1], [2, 3]]
    assert sp["point_data"]["p"] == [10.0, 20.0, 30.0, None]
    assert sp["cell_data"]["track_id"] == [7.0, 7.0]

    # Empty streamline
    empty_sl = ParsedVTKPolyData(time_step=None).to_streamline_dict(identifier="sl_empty")
    assert empty_sl["points"] == []
    assert empty_sl["lines"] == []
    assert empty_sl["point_data"] == {}
    assert empty_sl["cell_data"] == {}


# ---------------------------------------------------------------------------
# 4. End-to-end CLI & run_post_process contract tests (mocked WSL)
# ---------------------------------------------------------------------------


def _mock_staged_case(win_case_dir: Any, **kwargs: Any) -> Iterator[str]:
    @contextmanager
    def _cm() -> Iterator[str]:
        yield str(win_case_dir)

    return _cm()


def test_cli_postprocess_emits_mesh_and_streamline_payloads_and_handles_empty(tmp_path: Path) -> None:
    case_dir = tmp_path / "case"
    case_dir.mkdir()
    model = _make_model_with_spatial_queries()
    bfjson = model.to_bfjson(str(tmp_path), name="spatial_demo")

    def _fake_run_command(cmd: list[str], **kwargs: Any) -> CommandResult:
        func_name = cmd[cmd.index("-func") + 1]
        if func_name == "bfPostProbes":
            tdir = case_dir / "postProcessing" / "bfPostProbes" / "60"
            tdir.mkdir(parents=True, exist_ok=True)
            (tdir / "pgrid_p.xy").write_text("# x y z p\n1 2 1.5 0.42\n", encoding="utf-8")
            (tdir / "pgrid_U.xy").write_text("# x y z U\n1 2 1.5 2.5 0.1 0.0\n", encoding="utf-8")
        elif func_name == "bfPostSurfaces":
            tdir = case_dir / "postProcessing" / "bfPostSurfaces" / "60"
            tdir.mkdir(parents=True, exist_ok=True)
            (tdir / "cut_interp.vtk").write_text(SAMPLE_INTERP_POINT_VTK, encoding="utf-8")
            (tdir / "cut_cell.vtk").write_text(SAMPLE_MIXED_NGON_CELL_VTK, encoding="utf-8")
            (tdir / "patch_ground.vtk").write_text(SAMPLE_MIXED_NGON_CELL_VTK, encoding="utf-8")
            # Stale surface from an earlier run MUST be ignored!
            (tdir / "stale_old_plane.vtk").write_text(SAMPLE_MIXED_NGON_CELL_VTK, encoding="utf-8")
            # cut_empty and iso_u produce no files (OF13 default writeEmpty=false)
        elif func_name == "bfPostStreamlines_sl_valid":
            tdir = case_dir / "postProcessing" / "bfPostStreamlines_sl_valid" / "60"
            tdir.mkdir(parents=True, exist_ok=True)
            (tdir / "tracks.vtk").write_text(SAMPLE_OF13_STREAMLINES_VTK, encoding="utf-8")
        elif func_name == "bfPostStreamlines_sl_empty":
            # OF13 does not create postProcessing/bfPostStreamlines_sl_empty when 0 tracks!
            pass
        return CommandResult(" ".join(cmd), 0, "", "", 0.01)

    out_json = tmp_path / "bf_postprocess_result.json"
    runner = CliRunner()
    with (
        mock.patch("butterfly_openfoam.postprocess.staged_case", side_effect=_mock_staged_case),
        mock.patch("butterfly_openfoam.postprocess.run_command", side_effect=_fake_run_command),
    ):
        res = runner.invoke(
            openfoam_cli,
            [
                "postprocess",
                str(case_dir),
                "--model-file",
                str(bfjson),
                "--no-stage",
                "--output-file",
                str(out_json),
            ],
        )

    assert res.exit_code == 0, res.output
    raw_text = out_json.read_text(encoding="utf-8")
    assert "NaN" not in raw_text and "Infinity" not in raw_text
    payload = json.loads(raw_text)

    # 1. Existing keys preserved
    assert set(payload["probe_results"].keys()) == {"pgrid"}
    pr = ProbeResult.from_dict(payload["probe_results"]["pgrid"])
    assert pr.n_valid("p") == 1
    assert pr.n_out_of_domain("p") == 1

    assert isinstance(payload["surface_results"], list)
    assert set(payload["surface_results"]) == {"cut_interp", "cut_cell", "patch_ground"}
    assert "stale_old_plane" not in payload["surface_results"]

    assert isinstance(payload["streamlines"], list)
    assert payload["streamlines"] == ["sl_valid", "sl_empty"]

    # 2. New mesh_results contract: every entry passes MeshResult.from_dict()
    assert set(payload["mesh_results"].keys()) == set(payload["surface_results"])
    mr_cell = MeshResult.from_dict(payload["mesh_results"]["cut_cell"])
    assert len(mr_cell.mesh.faces) == 6
    assert len(mr_cell.fields["p"]) == 6
    assert len(mr_cell.fields["U"]) == 6

    mr_interp = MeshResult.from_dict(payload["mesh_results"]["cut_interp"])
    assert len(mr_interp.mesh.vertices) == 5
    assert len(mr_interp.mesh.faces) == 3
    assert payload["mesh_results"]["cut_interp"]["fields"]["p"] == [0.5, 1.5, None, None, -2.0]

    # 3. New streamline_results contract
    assert set(payload["streamline_results"].keys()) == {"sl_valid", "sl_empty"}
    sl_valid = payload["streamline_results"]["sl_valid"]
    assert sl_valid["type"] == "StreamlineResult"
    assert len(sl_valid["points"]) == 6
    assert sl_valid["lines"] == [[0, 1, 2], [3, 4, 5]]
    assert set(sl_valid["point_data"].keys()) == {"age", "p", "U"}
    assert sl_valid["point_data"]["p"][4] is None

    sl_empty = payload["streamline_results"]["sl_empty"]
    assert sl_empty["points"] == []
    assert sl_empty["lines"] == []
    assert sl_empty["point_data"] == {}


def test_cli_postprocess_rejects_unsupported_surface_format_without_fake_success(tmp_path: Path) -> None:
    case_dir = tmp_path / "case_raw"
    case_dir.mkdir()
    model = _make_model_with_spatial_queries(
        surface_format="raw", include_probes=False, include_surfaces=True, include_streamlines=False
    )
    bfjson = model.to_bfjson(str(tmp_path), name="raw_demo")

    runner = CliRunner()
    res = runner.invoke(
        openfoam_cli,
        ["postprocess", str(case_dir), "--model-file", str(bfjson), "--no-stage"],
    )
    assert res.exit_code != 0
    assert "raw" in res.output.lower() and "vtk" in res.output.lower()


def test_run_surfaces_and_postprocess_diagnose_unexpected_non_vtk_files(tmp_path: Path) -> None:
    case_dir = tmp_path / "case_vtp"
    case_dir.mkdir()

    def _fake_vtp_cmd(cmd: list[str], **kwargs: Any) -> CommandResult:
        tdir = case_dir / "postProcessing" / "bfPostSurfaces" / "100"
        tdir.mkdir(parents=True, exist_ok=True)
        (tdir / "plane.vtp").write_text("<VTKFile/>", encoding="utf-8")
        return CommandResult(" ".join(cmd), 0, "", "", 0.01)

    with (
        mock.patch("butterfly_openfoam.postprocess.staged_case", side_effect=_mock_staged_case),
        mock.patch("butterfly_openfoam.postprocess.run_command", side_effect=_fake_vtp_cmd),
    ):
        with pytest.raises(ValueError, match="plane.vtp"):
            run_surfaces(
                case_dir,
                {"plane": {"kind": "cuttingPlane", "point": (0, 0, 1), "normal": (0, 0, 1)}},
                config=WSLConfig(stage_to_linux=False),
            )


def test_multiregion_spatial_paths_and_serialize_helper(tmp_path: Path) -> None:
    case_dir = tmp_path / "case_mr"
    case_dir.mkdir()
    model = _make_model_with_spatial_queries(
        include_probes=False, include_surfaces=True, include_streamlines=True
    )

    def _fake_mr_cmd(cmd: list[str], **kwargs: Any) -> CommandResult:
        assert "-region" in cmd and "air" in cmd
        func_name = cmd[cmd.index("-func") + 1]
        if func_name == "bfPostSurfaces":
            tdir = case_dir / "postProcessing" / "air" / "bfPostSurfaces" / "50"
            tdir.mkdir(parents=True, exist_ok=True)
            (tdir / "cut_cell.vtk").write_text(SAMPLE_MIXED_NGON_CELL_VTK, encoding="utf-8")
        elif func_name == "bfPostStreamlines_sl_valid":
            tdir = case_dir / "postProcessing" / "air" / "bfPostStreamlines_sl_valid" / "50"
            tdir.mkdir(parents=True, exist_ok=True)
            (tdir / "tracks.vtk").write_text(SAMPLE_OF13_STREAMLINES_VTK, encoding="utf-8")
        return CommandResult(" ".join(cmd), 0, "", "", 0.01)

    with (
        mock.patch("butterfly_openfoam.postprocess.staged_case", side_effect=_mock_staged_case),
        mock.patch("butterfly_openfoam.postprocess.run_command", side_effect=_fake_mr_cmd),
    ):
        raw = run_post_process(
            model,
            case_dir,
            region="air",
            time="50.0",
            config=WSLConfig(stage_to_linux=False),
            return_core_result=True,
        )

    assert set(raw["surface_results"].keys()) == {"cut_cell"}
    assert set(raw["streamlines"].keys()) == {"sl_valid", "sl_empty"}
    serialized = serialize_post_process_results(raw)
    assert serialized["surface_results"] == ["cut_cell"]
    assert serialized["mesh_results"]["cut_cell"]["time_step"] == 50.0
    assert serialized["streamline_results"]["sl_valid"]["time_step"] == 50.0
    assert serialized["streamline_results"]["sl_empty"]["points"] == []


def test_parse_sets_directory_supports_vtk_and_rejects_unknown_files(tmp_path: Path) -> None:
    vtk_dir = tmp_path / "vtk_sets"
    vtk_dir.mkdir()
    (vtk_dir / "cloud.vtk").write_text(
        """# vtk DataFile Version 2.0
cloud
ASCII
DATASET POLYDATA
POINTS 2 float
1 2 3
4 5 6
POINT_DATA 2
FIELD attributes 1
p 1 2 float
0.1 0.2
""",
        encoding="utf-8",
    )
    sampled = parse_sets_directory(vtk_dir, set_name="cloud")
    assert sampled.points == [(1.0, 2.0, 3.0), (4.0, 5.0, 6.0)]
    assert sampled.fields["p"] == pytest.approx([0.1, 0.2])

    bad_dir = tmp_path / "bad_sets"
    bad_dir.mkdir()
    (bad_dir / "cloud.vtp").write_text("<VTKFile/>", encoding="utf-8")
    with pytest.raises(ValueError, match="cloud.vtp"):
        parse_sets_directory(bad_dir, set_name="cloud")
