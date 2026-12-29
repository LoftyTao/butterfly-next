"""Unit tests for OpenFOAM polyMesh parsing, slicing, checkMesh sets, and CLI endpoints."""
from __future__ import annotations

import gzip
import json
import math
from pathlib import Path

from click.testing import CliRunner
import pytest

import butterfly_openfoam
from butterfly_openfoam import (
    MeshSet,
    PatchInfo,
    PolyMesh,
    read_poly_mesh,
    run_check_mesh,
)
from butterfly_openfoam.checkmesh_parser import parse_check_mesh
from butterfly_openfoam.cli import openfoam as openfoam_cli
from butterfly_openfoam.meshing import build_check_mesh_command
from butterfly_openfoam.polymesh import (
    parse_boundary,
    parse_faces,
    parse_label_list,
    parse_points,
    read_foam_header,
    resolve_polymesh_dir,
)


# ---------------------------------------------------------------------------
# Synthetic 2-cell (2x1x1) hexahedral polyMesh fixture builder
# ---------------------------------------------------------------------------

def _write_two_cell_case(
    case_dir: Path,
    *,
    compress: bool = False,
    with_sets: bool = True,
    with_log: bool = False,
) -> Path:
    """Create a valid 2-cell (x in [0,2], y in [0,1], z in [0,1]) ASCII polyMesh."""
    pm = case_dir / "constant" / "polyMesh"
    pm.mkdir(parents=True, exist_ok=True)

    # 12 vertices: 3 x-slices (x=0, 1, 2) x 4 corners in (y, z)
    # 0:(0,0,0) 1:(1,0,0) 2:(2,0,0)
    # 3:(0,1,0) 4:(1,1,0) 5:(2,1,0)
    # 6:(0,0,1) 7:(1,0,1) 8:(2,0,1)
    # 9:(0,1,1) 10:(1,1,1) 11:(2,1,1)
    points_txt = """/*--------------------------------*- C++ -*----------------------------------*\\
FoamFile
{
    format      ascii;
    class       vectorField;
    location    "constant/polyMesh";
    object      points;
}
// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //

12
(
(0 0 0)
(1 0 0)
(2 0 0)
(0 1 0)
(1 1 0)
(2 1 0)
(0 0 1)
(1 0 1)
(2 0 1)
(0 1 1)
(1 1 1)
(2 1 1)
)
"""

    # 11 faces:
    # Face 0 (internal between cell 0 and cell 1): x=1 plane -> (1 4 10 7)
    # Boundary faces (1..10):
    #   inlet (startFace=1, nFaces=1):   1: (0 6 9 3)
    #   outlet (startFace=2, nFaces=1):  2: (2 5 11 8)
    #   ground (startFace=3, nFaces=2):  3: (0 3 4 1), 4: (1 4 5 2)
    #   top (startFace=5, nFaces=2):     5: (6 7 10 9), 6: (7 8 11 10)
    #   walls_side (startFace=7, nFaces=4):
    #     7: (0 1 7 6), 8: (1 2 8 7), 9: (3 9 10 4), 10: (4 10 11 5)
    faces_txt = """FoamFile
{
    format      ascii;
    class       faceList;
    location    "constant/polyMesh";
    object      faces;
}

11
(
4(1 4 10 7)
4(0 6 9 3)
4(2 5 11 8)
4(0 3 4 1)
4(1 4 5 2)
4(6 7 10 9)
4(7 8 11 10)
4(0 1 7 6)
4(1 2 8 7)
4(3 9 10 4)
4(4 10 11 5)
)
"""

    owner_txt = """FoamFile
{
    format      ascii;
    class       labelList;
    note        "nPoints:12 nCells:2 nFaces:11 nInternalFaces:1";
    location    "constant/polyMesh";
    object      owner;
}

11
(
0
0
1
0
1
0
1
0
1
0
1
)
"""

    neighbour_txt = """FoamFile
{
    format      ascii;
    class       labelList;
    note        "nPoints:12 nCells:2 nFaces:11 nInternalFaces:1";
    location    "constant/polyMesh";
    object      neighbour;
}

1
(
1
)
"""

    # Mix OF13 `List<word> 1(wall)`, ESI `1(wall)`, multi-group, arbitrary key ordering, comments
    boundary_txt = """FoamFile
{
    format      ascii;
    class       polyBoundaryMesh;
    location    "constant/polyMesh";
    object      boundary;
}
// patch definitions
5
(
    inlet
    {
        nFaces          1;
        startFace       1;
        type            patch;
    }

    outlet
    {
        type            patch;
        startFace       2;
        nFaces          1;
    }

    ground
    {
        type            wall;
        inGroups        List<word> 1(wall);
        nFaces          2;
        startFace       3;
    }

    top
    {
        type            patch;
        inGroups        List<word> 0();
        nFaces          2;
        startFace       5;
    }

    walls_side
    {
        /* ESI style inGroups with extra subdict */
        inGroups        2(wall exterior);
        extraDict
        {
            nestedKey   nestedVal;
        }
        type            wall;
        nFaces          4;
        startFace       7;
    }
)
"""

    def _dump(path: Path, text: str) -> None:
        if compress:
            with gzip.open(Path(str(path) + ".gz"), "wb") as fh:
                fh.write(text.encode("utf-8"))
        else:
            path.write_text(text, encoding="utf-8", newline="\n")

    _dump(pm / "points", points_txt)
    _dump(pm / "faces", faces_txt)
    _dump(pm / "owner", owner_txt)
    _dump(pm / "neighbour", neighbour_txt)
    _dump(pm / "boundary", boundary_txt)

    if with_sets:
        sets_dir = pm / "sets"
        sets_dir.mkdir(parents=True, exist_ok=True)
        face_set_txt = """FoamFile
{
    format      ascii;
    class       faceSet;
    location    "constant/polyMesh/sets";
    object      nonOrthoFaces;
}

2
(
0
3
)
"""
        cell_set_txt = """FoamFile
{
    format      ascii;
    class       cellSet;
    location    "constant/polyMesh/sets";
    object      zeroVolumeCells;
}

1
(
1
)
"""
        point_set_txt = """FoamFile
{
    format      ascii;
    class       pointSet;
    location    "constant/polyMesh/sets";
    object      badPoints;
}

3(0 5 11)
"""
        _dump(sets_dir / "nonOrthoFaces", face_set_txt)
        _dump(sets_dir / "zeroVolumeCells", cell_set_txt)
        _dump(sets_dir / "badPoints", point_set_txt)

    if with_log:
        log_txt = """Mesh stats
    points:           12
    faces:            11
    internal faces:   1
    cells:            2
    faces per cell:   6
    boundary patches: 5

Overall number of cells of each type:
    hexahedra:     2

Checking geometry...
    Overall domain bounding box (0 0 0) (2 1 1)
    Max aspect ratio = 1 OK.
    Minimum face area = 1. Maximum face area = 1.  Face area magnitudes OK.
    Min volume = 1. Max volume = 1.  Total volume = 2.  Cell volumes OK.
    Mesh non-orthogonality Max: 74.5 average: 12.1
   *Number of severely non-orthogonal (> 70 degrees) faces: 2.
  <<Writing 2 non-orthogonal faces to set nonOrthoFaces
  <<Writing 1 zero volume cells to set zeroVolumeCells
    Max skewness = 1.2 OK.

Failed 1 mesh checks.
"""
        (case_dir / "log.checkMesh").write_text(log_txt, encoding="utf-8", newline="\n")

    return case_dir


# ---------------------------------------------------------------------------
# checkmesh_parser tests
# ---------------------------------------------------------------------------

def test_checkmesh_parser_of13_severe_non_ortho_and_failed_sets() -> None:
    of13_log = """Mesh stats
    points:           250
    faces:            600
    internal faces:   450
    cells:            180
    faces per cell:   6.0
    boundary patches: 6

Checking geometry...
    Overall domain bounding box (0 0 0) (10 5 4)
    Max aspect ratio = 3.2 OK.
    Minimum face area = 0.01. Maximum face area = 0.5.
    Min volume = 0.001. Max volume = 0.25.  Total volume = 200.
    Mesh non-orthogonality Max: 76.8 average: 14.3
   *Number of severely non-orthogonal (> 70 degrees) faces: 6.
  <<Writing 6 non-orthogonal faces to set nonOrthoFaces
  <<Writing 2 zero volume cells to set zeroVolumeCells
    Max skewness = 2.1 OK.

Failed 2 mesh checks.
"""
    parsed = parse_check_mesh(of13_log)
    assert parsed.n_severely_non_orthogonal == 6
    assert parsed.failed_sets == {
        "nonOrthoFaces": 6,
        "zeroVolumeCells": 2,
    }
    assert parsed.n_failed_checks == 2
    assert parsed.passed is False
    assert parsed.recommended_non_orthogonal_correctors == 3

    # Ensure to_dict() remains backward-compatible with MeshQualityReport schema
    d = parsed.to_dict()
    assert d["type"] == "MeshQualityReport"
    assert d["n_cells"] == 180
    assert "failed_sets" not in d


def test_checkmesh_parser_legacy_severe_non_ortho_still_works() -> None:
    legacy_log = """Mesh stats
    points: 100
    faces: 200
    cells: 50
Checking geometry...
    Mesh non-orthogonality Max: 72.0 average: 10.0
    Number of severely non-orthogonal faces: 11.
Failed 1 mesh checks.
"""
    parsed = parse_check_mesh(legacy_log)
    assert parsed.n_severely_non_orthogonal == 11


# ---------------------------------------------------------------------------
# Low-level polyMesh parser tests (ASCII, .gz, binary guard, inline, uniform, 12-gon)
# ---------------------------------------------------------------------------

def test_binary_format_guard_raises_clear_error(tmp_path: Path) -> None:
    bin_file = tmp_path / "points"
    header = (
        b"FoamFile\n{\n    version 2.0;\n    format binary;\n"
        b"    class vectorField;\n    object points;\n}\n"
        b"100\n(\x00\xff\xfe\x80\x81\x82binary_payload)"
    )
    bin_file.write_bytes(header)

    with pytest.raises(ValueError) as excinfo:
        read_foam_header(bin_file)
    msg = str(excinfo.value)
    assert "binary" in msg.lower()
    assert "writeFormat ascii;" in msg
    assert "foamFormatConvert -constant" in msg

    with pytest.raises(ValueError, match="foamFormatConvert -constant"):
        parse_points(bin_file)


def test_inline_points_and_uniform_and_empty_label_lists(tmp_path: Path) -> None:
    pts_inline = tmp_path / "points"
    pts_inline.write_text(
        "FoamFile { format ascii; class vectorField; object points; }\n"
        "3((0 0 0) (1.5e1 -2.0 0.5) (3 4 5))\n",
        encoding="utf-8",
    )
    pts = parse_points(pts_inline, scale=2.0)
    assert pts == [
        (0.0, 0.0, 0.0),
        (30.0, -4.0, 1.0),
        (6.0, 8.0, 10.0),
    ]

    empty_pts = tmp_path / "points_empty"
    empty_pts.write_text(
        "FoamFile { format ascii; class vectorField; object points; }\n0()\n",
        encoding="utf-8",
    )
    assert parse_points(empty_pts) == []

    # Uniform labelList N{v}
    uni = tmp_path / "owner_uni"
    uni.write_text(
        'FoamFile { format ascii; class labelList; note "nPoints:8 nCells:1 nFaces:6 nInternalFaces:0"; object owner; }\n'
        "6{0}\n",
        encoding="utf-8",
    )
    vals, meta = parse_label_list(uni)
    assert vals == [0, 0, 0, 0, 0, 0]
    assert meta == {"nPoints": 8, "nCells": 1, "nFaces": 6, "nInternalFaces": 0}

    # Inline labelList
    inl = tmp_path / "set_inline"
    inl.write_text(
        "FoamFile { format ascii; class faceSet; object s; }\n4(10 20 30 40)\n",
        encoding="utf-8",
    )
    vals2, _ = parse_label_list(inl)
    assert vals2 == [10, 20, 30, 40]

    # Empty labelList
    emp = tmp_path / "set_empty"
    emp.write_text(
        "FoamFile { format ascii; class faceSet; object empty; }\n0()\n",
        encoding="utf-8",
    )
    vals3, _ = parse_label_list(emp)
    assert vals3 == []


def test_polyhedral_12_vertex_faces_and_fan_triangulation(tmp_path: Path) -> None:
    pm_dir = tmp_path / "constant" / "polyMesh"
    pm_dir.mkdir(parents=True)

    # 12 points around a unit circle at z=0
    pts_lines = [
        f"({math.cos(2 * math.pi * i / 12):.6f} {math.sin(2 * math.pi * i / 12):.6f} 0)"
        for i in range(12)
    ]
    (pm_dir / "points").write_text(
        "FoamFile { format ascii; class vectorField; object points; }\n12\n(\n"
        + "\n".join(pts_lines)
        + "\n)\n",
        encoding="utf-8",
    )
    # Face 0: triangle, Face 1: quad, Face 2: 12-vertex polyhedral snappyHexMesh face
    (pm_dir / "faces").write_text(
        "FoamFile { format ascii; class faceList; object faces; }\n3\n(\n"
        "3(0 1 2)\n"
        "4(0 3 6 9)\n"
        "12(0 1 2 3 4 5 6 7 8 9 10 11)\n"
        ")\n",
        encoding="utf-8",
    )
    (pm_dir / "boundary").write_text(
        "FoamFile { format ascii; class polyBoundaryMesh; object boundary; }\n1\n(\n"
        "  polyPatch { type wall; inGroups List<word> 1(wall); nFaces 3; startFace 0; }\n"
        ")\n",
        encoding="utf-8",
    )

    pm = read_poly_mesh(tmp_path, load_owner_neighbour=False, load_sets=False)
    assert len(pm.faces) == 3
    assert len(pm.faces[2]) == 12

    compact = pm.patch_compact_mesh("polyPatch")
    # 1 tri + 1 quad + 10 fan-triangulated tris from 12-gon = 12 output faces
    assert len(compact["faces"]) == 1 + 1 + 10
    assert len(compact["faces"][0]) == 3
    assert len(compact["faces"][1]) == 4
    assert all(len(f) == 3 for f in compact["faces"][2:])

    # Ladybug Mesh3D conversion succeeds cleanly
    mesh3d = pm.patch_mesh3d("polyPatch")
    assert len(mesh3d.vertices) == 12
    assert len(mesh3d.faces) == 12


@pytest.mark.parametrize("compress", [False, True])
def test_read_poly_mesh_ascii_and_gz_full_features(tmp_path: Path, compress: bool) -> None:
    case_dir = _write_two_cell_case(tmp_path / f"case_gz_{compress}", compress=compress, with_sets=True)
    pm = read_poly_mesh(case_dir)

    assert isinstance(pm, PolyMesh)
    assert len(pm.points) == 12
    assert len(pm.faces) == 11
    assert pm.n_internal_faces == 1
    assert pm.n_cells == 2
    assert pm.bounding_box() == ((0.0, 0.0, 0.0), (2.0, 1.0, 1.0))

    # Boundary parsing (OF13 List<word>, ESI 2(...), empty 0(), arbitrary key order)
    patch_by_name = {p.name: p for p in pm.patches}
    assert set(patch_by_name.keys()) == {"inlet", "outlet", "ground", "top", "walls_side"}
    assert patch_by_name["ground"].in_groups == ("wall",)
    assert patch_by_name["top"].in_groups == ()
    assert patch_by_name["walls_side"].in_groups == ("wall", "exterior")
    assert patch_by_name["walls_side"].patch_type == "wall"

    # Glob filtering & exclusion
    wall_meshes = pm.all_patch_compact_meshes(patch_filter=["ground", "walls_*"])
    assert [m["name"] for m in wall_meshes] == ["ground", "walls_side"]
    no_walls = pm.all_patch_compact_meshes(exclude_patches=["walls_*", "ground"])
    assert [m["name"] for m in no_walls] == ["inlet", "outlet", "top"]

    # Mesh3D dict
    m3d_map = pm.all_patch_meshes(patch_filter=["inlet", "ground"])
    assert set(m3d_map.keys()) == {"inlet", "ground"}
    assert len(m3d_map["ground"].faces) == 2

    # Cell centers from owner/neighbour
    centers, trunc = pm.compute_cell_centers()
    assert trunc is False
    assert len(centers) == 2
    assert centers[0] == pytest.approx([0.5, 0.5, 0.5])
    assert centers[1] == pytest.approx([1.5, 0.5, 0.5])

    # Deterministic stride downsampling on cell centers & mesh points
    centers_ds, trunc_c = pm.compute_cell_centers(max_points=1)
    assert trunc_c is True
    assert len(centers_ds) == 1
    pts_ds, trunc_p = pm.mesh_points(max_points=5)
    assert trunc_p is True
    assert len(pts_ds) == 5

    # Inner mesh
    inner = pm.extract_inner_mesh()
    assert inner["n_total_internal_faces"] == 1
    assert inner["truncated"] is False
    assert len(inner["faces"]) == 1
    assert len(inner["vertices"]) == 4

    # Sets extraction: faceSet, cellSet, pointSet
    assert set(pm.sets.keys()) == {"nonOrthoFaces", "zeroVolumeCells", "badPoints"}

    fs = pm.extract_set_geometry("nonOrthoFaces")
    assert fs["class"] == "faceSet"
    assert fs["count"] == 2
    assert len(fs["faces"]) == 2
    assert len(fs["vertices"]) == 6  # face 0 + face 3 share edge (1,4)

    cs = pm.extract_set_geometry("zeroVolumeCells")
    assert cs["class"] == "cellSet"
    assert cs["count"] == 1
    assert len(cs["faces"]) == 6  # all 6 faces bounding cell 1
    assert len(cs["centers"]) == 1
    assert cs["centers"][0] == pytest.approx([1.5, 0.5, 0.5])

    ps = pm.extract_set_geometry("badPoints")
    assert ps["class"] == "pointSet"
    assert ps["count"] == 3
    assert ps["points"] == [[0.0, 0.0, 0.0], [2.0, 1.0, 0.0], [2.0, 1.0, 1.0]]


def test_slice_mesh_midplane_coplanar_and_slab(tmp_path: Path) -> None:
    case_dir = _write_two_cell_case(tmp_path / "slice_case", with_sets=False)
    pm = read_poly_mesh(case_dir)

    # 1. Mid-cell horizontal plane z = 0.5: cuts 7 vertical faces (1 internal + 6 boundary)
    sl = pm.slice_mesh(origin=(0.0, 0.0, 0.5), normal=(0.0, 0.0, 1.0))
    assert sl["n_cut_faces"] == 7
    assert sl["n_edges"] == 7  # 2 cell cross-sections share internal edge at x=1 -> 7 unique segments
    assert len(sl["edges"]) == 7
    assert sl["truncated"] is False
    # Every edge endpoint must lie on z == 0.5
    for seg in sl["edges"]:
        assert seg[0][2] == pytest.approx(0.5)
        assert seg[1][2] == pytest.approx(0.5)

    # 2. Internal faces only (include_boundary=False)
    sl_int = pm.slice_mesh(origin=(0.0, 0.0, 0.5), normal=(0.0, 0.0, 1.0), include_boundary=False)
    assert sl_int["n_cut_faces"] == 1
    assert sl_int["n_edges"] == 1
    seg = sl_int["edges"][0]
    assert {tuple(round(c, 5) for c in seg[0]), tuple(round(c, 5) for c in seg[1])} == {
        (1.0, 0.0, 0.5),
        (1.0, 1.0, 0.5),
    }

    # 3. Coplanar vertical slice at x = 1.0 (directly on internal face 0)
    sl_coplanar = pm.slice_mesh(origin=(1.0, 0.0, 0.0), normal=(1.0, 0.0, 0.0))
    assert sl_coplanar["n_edges"] == 4  # 4 edges of the 1x1 square at x=1.0
    for seg in sl_coplanar["edges"]:
        assert seg[0][0] == pytest.approx(1.0)
        assert seg[1][0] == pytest.approx(1.0)

    # 4. Thickness slab capturing all faces near z = 0.5 with thickness = 1.2 (covers z in [-0.1, 1.1])
    sl_thick = pm.slice_mesh(origin=(0.0, 0.0, 0.5), normal=(0.0, 0.0, 1.0), thickness=1.2)
    assert sl_thick["n_cut_faces"] == 11  # all 11 faces within slab

    # 5. Truncation cap
    sl_trunc = pm.slice_mesh(origin=(0.0, 0.0, 0.5), normal=(0.0, 0.0, 1.0), max_faces=3)
    assert sl_trunc["truncated"] is True
    assert len(sl_trunc["faces"]) == 3


def test_resolve_polymesh_dir_time_and_region(tmp_path: Path) -> None:
    # Multi-region + numeric time dirs
    r_const = tmp_path / "constant" / "fluid" / "polyMesh"
    r_t2 = tmp_path / "2" / "fluid" / "polyMesh"
    for d in (r_const, r_t2):
        d.mkdir(parents=True)
        (d / "points").write_text("FoamFile { format ascii; }\n0()\n", encoding="utf-8")
        (d / "faces").write_text("FoamFile { format ascii; }\n0()\n", encoding="utf-8")

    assert resolve_polymesh_dir(tmp_path, region="fluid") == r_const
    assert resolve_polymesh_dir(tmp_path, time="2", region="fluid") == r_t2
    assert resolve_polymesh_dir(tmp_path, time="latestTime", region="fluid") == r_t2
    assert resolve_polymesh_dir(r_const) == r_const


# ---------------------------------------------------------------------------
# Dialect-aware checkMesh command & parse_log_only tests
# ---------------------------------------------------------------------------

def test_build_check_mesh_command_foundation_vs_esi() -> None:
    cmd_of13 = build_check_mesh_command(
        dialect="foundation_v13",
        all_geometry=True,
        all_topology=True,
        write_sets=True,
        non_ortho_threshold=65.0,
        skew_threshold=3.5,
        time="1",
        region="fluid",
    )
    assert cmd_of13 == [
        "checkMesh",
        "-allGeometry",
        "-allTopology",
        "-nonOrthThreshold",
        "65",
        "-skewThreshold",
        "3.5",
        "-writeSets",
        "-writeSurfaces",
        "-time",
        "1",
        "-region",
        "fluid",
    ]
    assert "vtk" not in cmd_of13

    cmd_esi = build_check_mesh_command(
        dialect="esi_v2412",
        all_geometry=True,
        write_sets=True,
        time="0",
    )
    assert cmd_esi == [
        "checkMesh",
        "-allGeometry",
        "-writeSets",
        "vtk",
        "-time",
        "0",
    ]
    assert "-nonOrthThreshold" not in cmd_esi
    assert "-writeSurfaces" not in cmd_esi


def test_run_check_mesh_parse_log_only_and_sets(tmp_path: Path) -> None:
    case_dir = _write_two_cell_case(tmp_path / "cm_case", with_sets=True, with_log=True)
    res = run_check_mesh(case_dir, parse_log_only=True, include_set_geometry=True)

    assert res["quality"]["n_cells"] == 2
    assert res["quality"]["passed"] is False
    assert res["n_severely_non_orthogonal"] == 2
    assert res["internal_faces"] == 1
    assert res["boundary_patches"] == 5
    assert res["recommended_non_ortho_correctors"] == 2
    assert res["bounding_box"] == {"min": [0.0, 0.0, 0.0], "max": [2.0, 1.0, 1.0]}
    assert res["log_file"] == str((case_dir / "log.checkMesh").resolve())

    # Geometry extracted for all three sets
    assert set(res["failed_sets"].keys()) == {"nonOrthoFaces", "zeroVolumeCells", "badPoints"}
    assert res["failed_sets"]["nonOrthoFaces"]["class"] == "faceSet"
    assert len(res["failed_sets"]["nonOrthoFaces"]["faces"]) == 2
    assert res["failed_sets"]["zeroVolumeCells"]["class"] == "cellSet"
    assert len(res["failed_sets"]["zeroVolumeCells"]["centers"]) == 1
    assert res["failed_sets"]["badPoints"]["class"] == "pointSet"
    assert len(res["failed_sets"]["badPoints"]["points"]) == 3

    # Without set geometry
    res_no_geom = run_check_mesh(case_dir, parse_log_only=True, include_set_geometry=False)
    assert "vertices" not in res_no_geom["failed_sets"]["nonOrthoFaces"]
    assert res_no_geom["failed_sets"]["nonOrthoFaces"]["count"] == 2


# ---------------------------------------------------------------------------
# CLI endpoint tests (check-mesh & load-mesh)
# ---------------------------------------------------------------------------

def test_cli_check_mesh_and_load_mesh(tmp_path: Path) -> None:
    case_dir = _write_two_cell_case(tmp_path / "cli_case", with_sets=True, with_log=True)
    runner = CliRunner()

    # 1. check-mesh to stdout (--parse-log-only)
    r1 = runner.invoke(openfoam_cli, ["check-mesh", str(case_dir), "--parse-log-only"])
    assert r1.exit_code == 0, r1.output
    data1 = json.loads(r1.output)
    assert data1["quality"]["n_cells"] == 2
    assert "nonOrthoFaces" in data1["failed_sets"]
    assert len(data1["failed_sets"]["nonOrthoFaces"]["faces"]) == 2

    # 2. check-mesh to --output-file -> file has full JSON, stdout has compact summary
    cm_out = tmp_path / "out" / "checkmesh.json"
    r2 = runner.invoke(
        openfoam_cli,
        ["check-mesh", str(case_dir), "--parse-log-only", "-f", str(cm_out)],
    )
    assert r2.exit_code == 0, r2.output
    summary2 = json.loads(r2.output)
    assert summary2["n_cells"] == 2
    assert summary2["failed_sets"]["nonOrthoFaces"] == 2
    assert cm_out.is_file()
    full_cm = json.loads(cm_out.read_text(encoding="utf-8"))
    assert "vertices" in full_cm["failed_sets"]["nonOrthoFaces"]

    # 3. load-mesh to --output-file (pure Python, no WSL2)
    lm_out = tmp_path / "out" / "mesh.json"
    r3 = runner.invoke(
        openfoam_cli,
        [
            "load-mesh",
            str(case_dir),
            "--unit-scale",
            "1000.0",
            "--patches",
            "inlet,ground,walls_*",
            "--exclude-patches",
            "walls_*",
            "--inner-mesh",
            "--slice-origin",
            "0,0,500",
            "--slice-normal",
            "0,0,1",
            "--points-mode",
            "cell_centers",
            "-f",
            str(lm_out),
        ],
    )
    assert r3.exit_code == 0, r3.output
    meta3 = json.loads(r3.output)
    assert meta3["n_cells"] == 2
    assert meta3["patch_names"] == ["inlet", "ground"]
    assert meta3["has_inner_mesh"] is True
    assert meta3["has_slice"] is True
    assert meta3["slice_edges"] == 7
    assert meta3["n_output_points"] == 2

    full_lm = json.loads(lm_out.read_text(encoding="utf-8"))
    assert full_lm["bounding_box"]["max"] == pytest.approx([2000.0, 1000.0, 1000.0])
    assert full_lm["points"][0] == pytest.approx([500.0, 500.0, 500.0])

    # 4. load-mesh to stdout directly
    r4 = runner.invoke(openfoam_cli, ["load-mesh", str(case_dir), "--patches", "inlet"])
    assert r4.exit_code == 0, r4.output
    full4 = json.loads(r4.output)
    assert len(full4["patches"]) == 1
    assert full4["patches"][0]["name"] == "inlet"


def test_top_level_exports() -> None:
    for name in ("PolyMesh", "PatchInfo", "MeshSet", "read_poly_mesh", "run_check_mesh"):
        assert hasattr(butterfly_openfoam, name)


def test_region_check_mesh_uses_only_the_selected_region_log(tmp_path: Path) -> None:
    case_dir = _write_two_cell_case(tmp_path / "regional", with_sets=False, with_log=True)
    air = case_dir / "log.checkMesh.air"
    air.write_bytes((case_dir / "log.checkMesh").read_bytes())
    result = run_check_mesh(case_dir, region="air", parse_log_only=True)
    assert result["log_file"] == str(air.resolve())
    assert result["quality"]["n_cells"] == 2
    with pytest.raises(FileNotFoundError, match="log.checkMesh.solid"):
        run_check_mesh(case_dir, region="solid", parse_log_only=True)
    with pytest.raises(ValueError):
        run_check_mesh(case_dir, region="../wrong", parse_log_only=True)
