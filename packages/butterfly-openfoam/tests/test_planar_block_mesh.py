"""Offline geometry, topology and initial-field checks for single-layer blockMesh."""
from collections import Counter
import math

from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D
import pytest

from butterfly.boundarycondition import EmptyBC, PressureOutletBC, VelocityInletBC, WallBC
from butterfly.mesh import BlockMeshSettings, MeshSettings
from butterfly.model import Model
from butterfly.surface import BoundarySurface
from butterfly_openfoam.foamfile import FoamFile, parse_foam_file
from butterfly_openfoam.meshing import build_block_mesh_dict
from butterfly_openfoam.writer import write_openfoam_case


STEP = [(0, 1), (4, 1), (4, 0), (24, 0), (24, 2), (0, 2)]
ROOM = [(0, 0), (9, 0), (9, 3), (0, 3)]
SLOTS = [(0, 0), (9, 0), (9, 0.48), (9, 3), (0, 3), (0, 2.832)]


def _model(profile=ROOM, perimeter=SLOTS, *, depth=0.06, cells=(180, 1, 60),
           axis=1, back=None, units="Meters", inlet=4, outlet=1):
    def xyz(x, z, d):
        coords = [x, z]
        coords.insert(axis, d)
        return Point3D(*coords)

    back = back or profile
    surfaces = [
        BoundarySurface("farCap", Face3D([xyz(x, z, depth) for x, z in
                                          reversed(back[1:] + back[:1])]), EmptyBC()),
        BoundarySurface("nearCap", Face3D([xyz(x, z, 0) for x, z in profile]), EmptyBC()),
    ]
    for i, (a, b) in enumerate(zip(perimeter, perimeter[1:] + perimeter[:1])):
        quad = [xyz(*a, 0), xyz(*a, depth), xyz(*b, depth), xyz(*b, 0)]
        if i == inlet:
            name, bc = "supply", VelocityInletBC((4, 0, 0), turbulence_intensity=0.1)
        elif i == outlet:
            name, bc = "extract", PressureOutletBC()
        else:
            name, bc = f"wall_{i}", WallBC()
        surfaces.append(BoundarySurface(name, Face3D(quad if i % 2 else quad[::-1]), bc))
    block = BlockMeshSettings(xyz(0, 0, 0), xyz(max(x for x, z in profile),
                                               max(z for x, z in profile), depth), n_cells=cells)
    return Model("planar", surfaces, mesh_settings=MeshSettings("blockMesh", block),
                 study_type="indoor", units=units)


def _topology(data):
    """Count exterior faces independently by vertex ownership, including shared nodes."""
    vertices, blocks, boundary = (data[k] for k in ("vertices", "blocks", "boundary"))
    assert len(vertices) == len(set(map(tuple, vertices)))
    patches = dict(zip(boundary[::2], boundary[1::2]))
    owners = Counter()
    spans = {}
    for start in range(0, len(blocks), 5):
        kind, ids, cells, grading, ratios = blocks[start:start + 5]
        assert (kind, grading, ratios) == ("hex", "simpleGrading", [1, 1, 1])
        assert len(set(ids)) == 8
        lo, hi = vertices[ids[0]], vertices[ids[6]]
        assert all(a < b for a, b in zip(lo, hi))
        for k, corner in enumerate((1, 3, 4)):
            p = lo[:]
            p[k] = hi[k]
            assert vertices[ids[corner]] == p
            for value in (lo[k], hi[k]):
                face = frozenset(i for i in ids if vertices[i][k] == value)
                assert len(face) == 4
                owners[face] += 1
        spans[tuple(lo), tuple(hi)] = tuple(cells)
    assert max(owners.values()) == 2
    assert Counter(frozenset(f) for p in patches.values() for f in p["faces"]) == {
        face: 1 for face, count in owners.items() if count == 1
    }
    return spans, patches


def test_backward_step_shared_interfaces_and_missing_lower_left():
    model = _model(STEP, STEP, depth=0.1, cells=(240, 1, 20), inlet=5, outlet=3)
    data = parse_foam_file(build_block_mesh_dict(model).to_string()).data
    spans, patches = _topology(data)
    assert spans == {
        ((0, 0, 1), (4, 0.1, 2)): (40, 1, 10),
        ((4, 0, 0), (24, 0.1, 1)): (200, 1, 10),
        ((4, 0, 1), (24, 0.1, 2)): (200, 1, 10),
    }
    assert sum(math.prod(n) for n in spans.values()) == 4400
    assert len(data["vertices"]) == 16
    assert {name: len(p["faces"]) for name, p in patches.items()} == {
        "nearCap": 3, "farCap": 3, "supply": 1, "extract": 2,
        "wall_0": 1, "wall_1": 1, "wall_2": 1, "wall_4": 2,
    }


@pytest.mark.parametrize("dialect", ["foundation_v13", "esi_v2412"])
def test_annex20_partial_slots_are_real_initial_field_patches(tmp_path, dialect):
    # Different redundant points on the caps, neither of which must drive grid cuts.
    model = _model(back=[(0, 0), (5, 0)] + SLOTS[1:])
    write_openfoam_case(Model.from_dict(model.to_dict()), tmp_path, dialect=dialect)
    data = FoamFile.from_file(tmp_path / "system/blockMeshDict").data
    spans, patches = _topology(data)
    assert spans == {
        ((0, 0, 0), (9, 0.06, 0.48)): (180, 1, 10),
        ((0, 0, 0.48), (9, 0.06, 2.832)): (180, 1, 47),
        ((0, 0, 2.832), (9, 0.06, 3)): (180, 1, 3),
    }
    assert set(patches) == {s.identifier for s in model.surfaces}
    for name, x, z0, z1 in (("supply", 0, 2.832, 3), ("extract", 9, 0, 0.48)):
        assert patches[name]["type"] == "patch"
        face, = patches[name]["faces"]
        assert {tuple(data["vertices"][i]) for i in face} == {
            (x, y, z) for y in (0, 0.06) for z in (z0, z1)
        }
    fields = {p.name: FoamFile.from_file(p).data for p in (tmp_path / "0").iterdir()}
    assert fields["U"]["internalField"].value == [4, 0, 0]
    assert fields["k"]["internalField"].value == pytest.approx(0.24)
    assert fields["U"]["boundaryField"]["supply"]["type"] == "fixedValue"
    assert fields["p"]["boundaryField"]["extract"]["type"] == "fixedValue"
    assert "pRefCell" not in (tmp_path / "system/fvSolution").read_text()
    for field in fields.values():
        assert field["boundaryField"].keys() == patches.keys()
        for name in ("nearCap", "farCap"):
            assert patches[name]["type"] == field["boundaryField"][name]["type"] == "empty"


def test_closed_planar_case_uses_pressure_reference(tmp_path):
    model = _model()
    for s in model.surfaces[2:]:
        s.boundary_condition = WallBC()
    write_openfoam_case(model, tmp_path)
    assert "pRefCell" in (tmp_path / "system/fvSolution").read_text()
    assert FoamFile.from_file(tmp_path / "0/U").data["internalField"].value == [0, 0, 0]


def test_scanline_can_leave_and_reenter_a_concave_profile():
    profile = [(0, 0), (5, 0), (5, 3), (4, 3), (4, 1), (1, 1), (1, 3), (0, 3)]
    model = _model(profile, profile, cells=None, inlet=7)
    model.mesh_settings.block_mesh.cell_size = 0.5
    spans, _ = _topology(parse_foam_file(build_block_mesh_dict(model).to_string()).data)
    assert len(spans) == 5
    assert sum(math.prod(n) for n in spans.values()) == 36
    assert ((1, 0, 1), (4, 0.06, 3)) not in spans


@pytest.mark.parametrize("axis", [0, 1, 2])
def test_other_axes_scaled_and_minimum_one_cell_per_slice(axis):
    counts = [20, 4]
    counts.insert(axis, 1)
    model = _model(axis=axis, cells=counts, units="Millimeters")
    data = parse_foam_file(build_block_mesh_dict(model).to_string()).data
    spans, _ = _topology(data)
    assert len(spans) == 3
    assert all(n[axis] == 1 for n in spans.values())
    assert sorted(math.prod(n) for n in spans.values()) == [20, 20, 40]
    assert max(p[axis] for p in data["vertices"]) == pytest.approx(0.00006)


def test_single_box_and_nonplanar_backends_keep_original_grading():
    model = _model(perimeter=ROOM, depth=0.0001, inlet=3)
    model.mesh_settings.block_mesh.grading = (((1, 1, 2), (2, 1, 0.5)), 1, 3)
    assert set(parse_foam_file(build_block_mesh_dict(model).to_string()).data["boundary"][::2]) == {
        s.identifier for s in model.surfaces
    }
    text = build_block_mesh_dict(model, patch_map={"minX": ("custom", "patch")}).to_string()
    assert "custom" in text and "simpleGrading (((1 1 2) (2 1 0.5)) 1 3)" in text
    model = _model()
    model.mesh_settings.backend = "snappyHexMesh"
    assert build_block_mesh_dict(model).to_string().count("hex (") == 1
    model.mesh_settings.backend = "blockMesh"
    model.surfaces[1].boundary_condition = WallBC()
    assert build_block_mesh_dict(model).to_string().count("hex (") == 1


@pytest.mark.parametrize("grading", [(2, 1, 1), (1, 1, ((1, 1, 1), (1, 1, 1)))])
def test_reject_unsupported_multiblock_controls(grading):
    model = _model()
    model.mesh_settings.block_mesh.grading = grading
    with pytest.raises(ValueError, match="uniform grading"):
        build_block_mesh_dict(model)
    with pytest.raises(ValueError, match="perimeter patches"):
        build_block_mesh_dict(_model(), patch_map={"minX": ("custom", "patch")})


@pytest.mark.parametrize("cells,reason", [
    ((20, 2, 10), "one cell along Y"), ((20, 1, 2), "Increase n_cells"),
    ((100000, 1, 100000), "capacity"),
])
def test_invalid_cell_counts(cells, reason):
    with pytest.raises(ValueError, match=reason):
        build_block_mesh_dict(_model(cells=cells))


def test_grid_capacity_guard(monkeypatch):
    monkeypatch.setattr("butterfly_openfoam.planar._MAX_BLOCKS", 2)
    with pytest.raises(ValueError, match="block limit"):
        build_block_mesh_dict(_model())


def test_hole_overlap_gap_and_internal_patch():
    model = _model()
    geom = model.surfaces[1].geometry
    hole = [Point3D(x, 0, z) for x, z in ((1, 1), (2, 1), (2, 2), (1, 2))]
    model.surfaces[1].geometry = Face3D(geom.boundary, holes=[hole])
    with pytest.raises(ValueError, match="without holes"):
        build_block_mesh_dict(model)
    model = _model()
    model.add_surface(BoundarySurface("double", model.surfaces[-1].geometry))
    with pytest.raises(ValueError, match="Overlapping"):
        build_block_mesh_dict(model)
    model = _model()
    gap = Model("gap", model.surfaces[:-1], mesh_settings=model.mesh_settings)
    with pytest.raises(ValueError, match="gap"):
        build_block_mesh_dict(gap)
    model.add_surface(BoundarySurface("inside", Face3D([
        Point3D(1, y, z) for y, z in ((0, 0), (0.06, 0), (0.06, 3), (0, 3))
    ])))
    with pytest.raises(ValueError, match="not on"):
        build_block_mesh_dict(model)


def test_mismatched_diagonal_and_self_intersecting_caps():
    with pytest.raises(ValueError, match="do not match"):
        build_block_mesh_dict(_model(back=[(0, 0), (8, 0), (8, 3), (0, 3)]))
    with pytest.raises(ValueError, match="axis-aligned"):
        build_block_mesh_dict(_model(back=[(0, 0), (8, 0), (9, 3), (0, 3)]))
    crossing = [(0, 0), (4, 0), (4, 3), (2, 3), (2, 1), (5, 1), (5, 4), (0, 4)]
    with pytest.raises(ValueError, match="Self-intersecting"):
        build_block_mesh_dict(_model(crossing, crossing))


def test_side_must_span_both_caps():
    model = _model()
    model.surfaces[-1].geometry = Face3D([
        Point3D(0, y, z) for y, z in ((0, 2.832), (0.03, 2.832), (0.03, 3), (0, 3))
    ])
    with pytest.raises(ValueError, match="full-thickness"):
        build_block_mesh_dict(model)


def test_inconsistent_mesh_bounds_or_empty_patch_override_is_not_ignored():
    model = _model()
    model.mesh_settings.block_mesh = BlockMeshSettings(
        (0, 0, 0), (10, 0.06, 3), n_cells=(180, 1, 60)
    )
    with pytest.raises(ValueError, match="bounds"):
        build_block_mesh_dict(model)
    model = _model()
    model.surfaces[0].properties.openfoam.patch_type_override = "wall"
    with pytest.raises(ValueError, match="overrides"):
        build_block_mesh_dict(model)
