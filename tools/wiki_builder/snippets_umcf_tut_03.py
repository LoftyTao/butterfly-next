# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for umcf-tut-03.

Targets ``examples/grasshopper/umcf_tutorials/03_streetCanyon_CFDHAM_grass.gh``
(UMCF official tutorial replica 03: street canyon porous soil HAM and grass
evapotranspiration coupling with H/W = 1.0, L/H = 5.0 driven by linked
``Roof (m) = 10.0`` slider on ``bldg_west`` and ``bldg_east`` ``BF Room``
boxes, 230 x 250 x 60 m ``BF BlockMesh Settings`` generating the 28-block
conformal street-canyon ``blockMesh``, ``BF UMCF Weather`` at 5.0 m/s /
270 deg / 0.0 K offset, ``BF HAM Set`` ``GrassCanyon`` preset with 0.09 m
10-layer ``Hamstad5Brick`` walls at albedo 0.4 and 2.0 m 16-layer ``Soil``
street at albedo 0.15 coupled with ``BF UMCF Surface Props`` ``land_cover=grass``
and ``Grass LAI = 2.0``, ``BF UMCF Properties`` routing to ``bfUrbanHAM``
with 120 air iterations / 1 h / 30 s solid step / coarse grid, ``BF Run UMCF``
+ ``BF Check Mesh`` on region ``air``, and decoupled Y = 125 m 70 x 25 XZ-plane
sampling via ``BF Post Probe Grid`` -> ``BF Probe Series`` -> ``List Item`` ->
``BF Load Probe Result`` -> ``LB Preview VisualizationSet``).

Reuses ``capture_gh_snippets.SnippetBuilder`` so every snippet has straight
horizontal port-aligned wires, zero bounding-box or Sunglasses overlaps, real
Rhino/SDK geometry on typed inputs, and zero spurious warning or error badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_umcf_tut_03 import build_umcf_tut_03_snippets
    build_umcf_tut_03_snippets("wiki/assets/umcf-tutorial-03-streetcanyon-cfdham-grass")
"""
from __future__ import print_function

from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[2]
for _p in (
    REPO / "tools" / "example_builder",
    REPO / "tools" / "wiki_builder",
    REPO / "packages" / "butterfly-core",
    REPO / "packages" / "butterfly-openfoam",
    REPO / "packages" / "butterfly-grasshopper",
    REPO / "packages" / "butterfly-umcf",
    Path.home() / "ladybug_tools" / "python" / "Lib" / "site-packages",
):
    _ps = str(_p)
    if _p.is_dir() and _ps not in sys.path:
        sys.path.insert(0, _ps)

import Grasshopper as gh
from Grasshopper.Kernel import GH_IconDisplayMode
import Rhino.Geometry as rg
import build_native_examples as bne
from capture_gh_snippets import SnippetBuilder, _refresh_layout


def _assert_snippet_no_overlap(builder, label):
    """Fail fast if any two objects (with Sunglasses header pad) overlap."""
    items = []
    for obj in builder.doc.Objects:
        b = _refresh_layout(obj)
        top_pad = 22.0 if bne._needs_sunglasses_pad(obj) else 1.0
        items.append((
            obj.NickName or obj.Name,
            float(b.Left), float(b.Top) - top_pad, float(b.Right), float(b.Bottom),
        ))
    hits = []
    for i in range(len(items)):
        k1, l1, t1, r1, b1 = items[i]
        for j in range(i + 1, len(items)):
            k2, l2, t2, r2, b2 = items[j]
            if l1 < r2 and r1 > l2 and t1 < b2 and b1 > t2:
                hits.append("{} <-> {}".format(k1, k2))
    if hits:
        raise AssertionError(
            "Snippet {} overlap detected: {}".format(label, ", ".join(hits[:8]))
        )


def _group_bounds(objs):
    lefts, tops, rights, bottoms = [], [], [], []
    for obj in objs:
        b = _refresh_layout(obj)
        top_pad = 24.0 if bne._needs_sunglasses_pad(obj) else 2.0
        lefts.append(float(b.Left))
        tops.append(float(b.Top) - top_pad)
        rights.append(float(b.Right))
        bottoms.append(float(b.Bottom))
    return min(lefts), min(tops), max(rights), max(bottoms)


def _shift_group(objs, dx, dy):
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return
    for obj in objs:
        bne._move_obj(obj, dx, dy)
        _refresh_layout(obj)


def _shift_below_group(lower_objs, upper_objs, clearance=44.0):
    """Push ``lower_objs`` downward as a unit if they encroach on ``upper_objs``."""
    _, _, _, upper_bottom = _group_bounds(upper_objs)
    _, lower_top, _, _ = _group_bounds(lower_objs)
    delta = (upper_bottom + float(clearance)) - lower_top
    if delta > 0.0:
        _shift_group(lower_objs, 0.0, delta)


def _shift_right_of_group(right_objs, left_objs, clearance=52.0):
    """Push ``right_objs`` rightward as a unit if they encroach on ``left_objs``."""
    _, _, left_right, _ = _group_bounds(left_objs)
    right_left, _, _, _ = _group_bounds(right_objs)
    delta = (left_right + float(clearance)) - right_left
    if delta > 0.0:
        _shift_group(right_objs, delta, 0.0)


def _make_rhino_box_brep(x0, x1, y0, y1, z0, z1):
    """Create a real closed Rhino Brep box matching the canyon building volumes."""
    box = rg.Box(
        rg.Plane.WorldXY,
        rg.Interval(float(x0), float(x1)),
        rg.Interval(float(y0), float(y1)),
        rg.Interval(float(z0), float(z1)),
    )
    return box.ToBrep()


def _make_xz_probe_rhino_mesh(
    x0=30.0, x1=100.0, z0=0.0, z1=25.0, y=125.0, nx=70, nz=25
):
    """Build a real 70 x 25 Rhino Mesh on Y = 125.0 m matching section probe grid."""
    mesh = rg.Mesh()
    dx = (x1 - x0) / float(nx)
    dz = (z1 - z0) / float(nz)
    for j in range(nz + 1):
        z = z0 + j * dz
        for i in range(nx + 1):
            x = x0 + i * dx
            mesh.Vertices.Add(x, float(y), z)
    stride = nx + 1
    for j in range(nz):
        for i in range(nx):
            a = j * stride + i
            mesh.Faces.AddFace(a, a + 1, a + stride + 1, a + stride)
    mesh.Normals.ComputeNormals()
    mesh.Compact()
    return mesh


def _make_xz_probe_surface(x0=30.0, x1=100.0, z0=0.0, z1=25.0, y=125.0):
    """Build a real Rhino planar Brep surface on Y = 125.0 m for Mesh Surface.S."""
    pln = rg.Plane(
        rg.Point3d(float(x0), float(y), float(z0)),
        rg.Vector3d(1.0, 0.0, 0.0),
        rg.Vector3d(0.0, 0.0, 1.0),
    )
    rect = rg.Rectangle3d(
        pln,
        rg.Interval(0.0, float(x1 - x0)),
        rg.Interval(0.0, float(z1 - z0)),
    )
    breps = rg.Brep.CreatePlanarBreps(rect.ToNurbsCurve(), 1e-4)
    return breps[0] if breps and len(breps) > 0 else rg.NurbsSurface.CreateFromCorners(
        rg.Point3d(x0, y, z0),
        rg.Point3d(x1, y, z0),
        rg.Point3d(x1, y, z1),
        rg.Point3d(x0, y, z1),
    ).ToBrep()


def _named_brep(builder, nick, brep, x=0.0, y=0.0):
    """Create a named Brep parameter capsule populated with a real Rhino Brep."""
    p = gh.Kernel.Parameters.Param_Brep()
    p.NickName = nick
    p.Name = nick
    p.IconDisplayMode = GH_IconDisplayMode.name
    p.Hidden = True
    if brep is not None:
        p.PersistentData.Append(gh.Kernel.Types.GH_Brep(brep))
    builder.doc.AddObject(p, False)
    bne._place_top_left(p, x, y)
    _refresh_layout(p)
    return p


def _build_sample_sdk_objects():
    """Construct real Butterfly SDK objects so typed capsules carry valid data."""
    from ladybug_geometry.geometry3d.plane import Plane
    from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
    from ladybug_geometry.geometry3d.polyface import Polyface3D

    from butterfly.boundarycondition import WallBC
    from butterfly.face import Face
    from butterfly.mesh import BlockMeshSettings, MeshSettings
    from butterfly.model import Model
    from butterfly.result import ProbeResult
    from butterfly.solver import SolverSettings
    from butterfly_grasshopper.hamutil import ham_set
    from butterfly_grasshopper.umcfutil import UMCFFeature
    import butterfly_umcf._extend_butterfly  # noqa: F401
    from butterfly_umcf.properties import (
        HAMCouplingSettings,
        HAMMaterialLayer,
        HAMRegionConfig,
        UMCFWeatherConfig,
    )

    def _box_faces(prefix, x0, y0, z0, x1, y1, z1):
        pln = Plane(n=Vector3D(0, 0, 1), o=Point3D(x0, y0, z0), x=Vector3D(1, 0, 0))
        pf = Polyface3D.from_box(x1 - x0, y1 - y0, z1 - z0, base_plane=pln)
        return [
            Face("{}_{}".format(prefix, i), f3d, WallBC(no_slip=True), surface_type="Building")
            for i, f3d in enumerate(pf.faces)
        ]

    surfaces = (
        _box_faces("bldg_west", 50.0, 100.0, 0.0, 60.0, 150.0, 10.0)
        + _box_faces("bldg_east", 70.0, 100.0, 0.0, 80.0, 150.0, 10.0)
    )
    bm = BlockMeshSettings(
        min_point=Point3D(0.0, 0.0, 0.0),
        max_point=Point3D(230.0, 250.0, 60.0),
        cell_size=5.0,
    )
    base_model = Model(
        identifier="streetCanyon_CFDHAM_grass",
        surfaces=surfaces,
        mesh_settings=MeshSettings(backend="blockMesh", block_mesh=bm),
        study_type="umcf",
    )

    weather_obj = UMCFWeatherConfig(wind_speed=5.0, wind_dir=270.0)
    grass_ham_set = ham_set(
        preset="GrassCanyon",
        wall_albedo=0.4,
        ground_albedo=0.15,
        indoor_temp=20.0,
    )
    grass_feature = UMCFFeature(
        "grass",
        ["street"],
        "street_grass",
        grass_height=0.1,
        lai=2.0,
    )

    umcf_model = base_model.duplicate()
    umcf_model.solver_settings = SolverSettings(
        solver="bfUrbanHAM",
        dialect="foundation_v13",
        steady=True,
        end_time=120.0,
    )
    umcf_model.properties.umcf.solver_module = "bfUrbanHAM"
    umcf_model.properties.umcf.multi_region = True
    umcf_model.properties.umcf.weather = weather_obj
    umcf_model.properties.umcf.grass.add_feature(
        "street_grass", ["street"], height=0.1, leaf_area_index=2.0
    )
    brick_wall = HAMMaterialLayer(
        zone="brick", model="Hamstad5Brick", thickness=0.09, n_layers=10,
        density=1600.0, capacity=1000.0, conductivity=0.682,
    )
    soil_all = HAMMaterialLayer(
        zone="soil", model="Soil", thickness=2.0, n_layers=16,
        density=1150.0, capacity=650.0, conductivity=1.5,
    )
    umcf_model.properties.umcf.ham = HAMCouplingSettings(
        hours=1,
        iterations=120,
        max_solid_step=30.0,
        mesh_mode="block_mesh",
        fine_grid=False,
        roughness_z0=0.03,
        regions=[
            HAMRegionConfig(
                name="street",
                materials=[soil_all],
                bbox=((60.0, 100.0, -2.0), (70.0, 150.0, 0.0)),
                albedo=0.15,
                emissivity=0.9,
            ),
            HAMRegionConfig(
                name="leeward",
                materials=[brick_wall],
                bbox=((59.91, 100.0, 0.0), (60.0, 150.0, 10.0)),
                albedo=0.4,
                emissivity=0.9,
                indoor_temp_k=293.15,
            ),
            HAMRegionConfig(
                name="windward",
                materials=[brick_wall],
                bbox=((70.0, 100.0, 0.0), (70.09, 150.0, 10.0)),
                albedo=0.4,
                emissivity=0.9,
                indoor_temp_k=293.15,
            ),
        ],
    )

    sample_pts = [Point3D(x, 125.0, 5.0) for x in (40.0, 65.0, 90.0)]
    sample_res = ProbeResult(
        "section",
        sample_pts,
        {
            "U": [[3.6, 0.0, 0.2], [-0.4, 0.0, -0.3], [0.5, 0.0, -0.2]],
            "T": [286.1, 287.4, 287.1],
            "w": [0.0075, 0.0078, 0.0076],
        },
        time_step=3600.0,
    )
    return base_model, weather_obj, grass_ham_set, grass_feature, umcf_model, sample_res


def build_umcf_tut_03_snippets(output_dir):
    """Generate 4 port-aligned, zero-warning Grasshopper snippets for umcf-tut-03."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    bldg_west_brep = _make_rhino_box_brep(50.0, 60.0, 100.0, 150.0, 0.0, 10.0)
    bldg_east_brep = _make_rhino_box_brep(70.0, 80.0, 100.0, 150.0, 0.0, 10.0)
    probe_srf = _make_xz_probe_surface()
    probe_mesh = _make_xz_probe_rhino_mesh()
    (
        base_model,
        weather_obj,
        grass_ham_set,
        grass_feature,
        umcf_model,
        sample_res,
    ) = _build_sample_sdk_objects()

    # ------------------------------------------------------------------
    # Snippet 1: Linked Roof Slider, Canyon BF Rooms, BlockMesh, BF Model
    #            and BF UMCF Weather (Stage 1)
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()

    sl_roof = s1.slider("Roof (m)", 10.0, 6.0, 20.0, 1, 60.0, 220.0)

    # Lane A (Building West): Domain Box -> BF Room (bldg_west)
    dz_w = s1.comp("Construct Domain", 260.0, 150.0, nick="Z Dom W")
    p_z0_w = s1.compact_panel("0", width=36, height=17)

    bx_w = s1.comp("Domain Box", 560.0, 110.0, nick="Building West", preview=False)
    p_xw = s1.compact_panel("50 To 60", width=76, height=17)
    p_yw = s1.compact_panel("100 To 150", width=84, height=17)
    s1.stack_inputs_aligned(bx_w, [
        ("X", p_xw),
        ("Y", p_yw),
        ("Z", dz_w, "I"),
    ], gap_x=48.0, min_gap_y=8.0)
    s1.align_left_of_port(p_z0_w, dz_w, 0, gap_x=42.0)
    s1.wire(p_z0_w, dz_w, 0)
    s1.wire(sl_roof, dz_w, 1)

    r_bw = s1.comp("BF Room", 0, 0, nick="bldg_west")
    s1.align_right_of_port(r_bw, bx_w, src_out=0, dst_port="_geo", gap_x=130.0)
    s1.wire(bx_w, r_bw, "_geo")
    p_nw = s1.compact_panel("bldg_west", width=78, height=17)
    s1.align_left_of_port(p_nw, r_bw, "_name_", gap_x=44.0)
    s1.wire(p_nw, r_bw, "_name_")
    _shift_right_of_group([r_bw, p_nw], [bx_w, p_xw, p_yw], clearance=44.0)
    west_grp = [dz_w, p_z0_w, bx_w, p_xw, p_yw, r_bw, p_nw]

    # Lane B (Building East): Domain Box -> BF Room (bldg_east)
    dz_e = s1.comp("Construct Domain", 260.0, 390.0, nick="Z Dom E")
    p_z0_e = s1.compact_panel("0", width=36, height=17)

    bx_e = s1.comp("Domain Box", 560.0, 350.0, nick="Building East", preview=False)
    p_xe = s1.compact_panel("70 To 80", width=76, height=17)
    p_ye = s1.compact_panel("100 To 150", width=84, height=17)
    s1.stack_inputs_aligned(bx_e, [
        ("X", p_xe),
        ("Y", p_ye),
        ("Z", dz_e, "I"),
    ], gap_x=48.0, min_gap_y=8.0)
    s1.align_left_of_port(p_z0_e, dz_e, 0, gap_x=42.0)
    s1.wire(p_z0_e, dz_e, 0)
    s1.wire(sl_roof, dz_e, 1)

    dx_align_bx = float(_refresh_layout(bx_w).Left) - float(_refresh_layout(bx_e).Left)
    _shift_group([dz_e, p_z0_e, bx_e, p_xe, p_ye], dx_align_bx, 0.0)

    r_be = s1.comp("BF Room", 0, 0, nick="bldg_east")
    s1.align_right_of_port(r_be, bx_e, src_out=0, dst_port="_geo", gap_x=110.0)
    s1.wire(bx_e, r_be, "_geo")
    p_ne = s1.compact_panel("bldg_east", width=78, height=17)
    s1.align_left_of_port(p_ne, r_be, "_name_", gap_x=44.0)
    s1.wire(p_ne, r_be, "_name_")
    dx_align_r = float(_refresh_layout(r_bw).Left) - float(_refresh_layout(r_be).Left)
    _shift_group([r_be, p_ne], dx_align_r, 0.0)

    east_grp = [dz_e, p_z0_e, bx_e, p_xe, p_ye, r_be, p_ne]
    _shift_below_group(east_grp, west_grp, clearance=44.0)

    dz_left = min(
        float(_refresh_layout(p_z0_w).Left),
        float(_refresh_layout(p_z0_e).Left),
    )
    sl_b = _refresh_layout(sl_roof)
    mid_z_y = 0.5 * (float(_refresh_layout(dz_w).Top) + float(_refresh_layout(dz_e).Bottom))
    _shift_group(
        [sl_roof],
        (dz_left - 56.0) - float(sl_b.Right),
        mid_z_y - 0.5 * (float(sl_b.Top) + float(sl_b.Bottom)),
    )

    r_right = max(float(_refresh_layout(r_bw).Right), float(_refresh_layout(r_be).Right))
    mid_r_y = 0.5 * (float(_refresh_layout(r_bw).Top) + float(_refresh_layout(r_be).Bottom))
    rooms_m = s1.merge_comp(r_right + 72.0, mid_r_y - 24.0, 2, nick="Canyon Rooms")
    s1.wire(r_bw, rooms_m, 0, "room")
    s1.wire(r_be, rooms_m, 1, "room")

    # Lane C (Bottom-left): Domain Min (0,0,0), Domain Max (230,250,60), Cell 5.0
    p_min = s1.comp("Construct Point", 360.0, 620.0, nick="Domain Min", preview=False)
    pm_x = s1.compact_panel("0", width=42, height=17)
    pm_y = s1.compact_panel("0", width=42, height=17)
    pm_z = s1.compact_panel("0", width=42, height=17)
    s1.stack_inputs_aligned(p_min, [("X", pm_x), ("Y", pm_y), ("Z", pm_z)], gap_x=38.0, min_gap_y=6.0)
    pmin_grp = [p_min, pm_x, pm_y, pm_z]

    p_max = s1.comp("Construct Point", 360.0, 760.0, nick="Domain Max", preview=False)
    px_x = s1.compact_panel("230", width=46, height=17)
    px_y = s1.compact_panel("250", width=46, height=17)
    px_z = s1.compact_panel("60", width=46, height=17)
    s1.stack_inputs_aligned(p_max, [("X", px_x), ("Y", px_y), ("Z", px_z)], gap_x=38.0, min_gap_y=6.0)
    pmax_grp = [p_max, px_x, px_y, px_z]
    _shift_below_group(pmax_grp, pmin_grp, clearance=44.0)

    bm = s1.comp("BF BlockMesh Settings", 0, 0, nick="Air Domain Mesh")
    s1.align_right_of_port(bm, p_min, src_out=0, dst_port="_min_pt", gap_x=115.0)
    s1.wire(p_min, bm, "_min_pt")
    s1.wire(p_max, bm, "_max_pt")
    p_cs = s1.compact_panel("5.0", width=48, height=17)
    s1.align_left_of_port(p_cs, bm, "_cell_size_", gap_x=44.0)
    s1.wire(p_cs, bm, "_cell_size_")
    _shift_right_of_group([bm, p_cs], pmin_grp + pmax_grp, clearance=46.0)
    bm_grp = pmin_grp + pmax_grp + [bm, p_cs]
    _shift_below_group(bm_grp, west_grp + east_grp + [sl_roof, rooms_m], clearance=48.0)

    rooms_right = float(_refresh_layout(rooms_m).Right)
    bm_right = float(_refresh_layout(bm).Right)
    if bm_right < rooms_right:
        _shift_group(bm_grp, rooms_right - bm_right, 0.0)

    # Right column top: BF Model
    mdl = s1.comp("BF Model", 0, 0, nick="Model")
    s1.align_right_of_port(mdl, rooms_m, src_out="R", dst_port="rooms_", gap_x=250.0)
    s1.wire(rooms_m, mdl, "rooms_", "R")
    s1.flatten(mdl, "rooms_")
    s1.wire(bm, mdl, "mesh_settings_", "block_mesh")

    p_st = s1.compact_panel("umcf", width=56, height=17)
    p_mname = s1.compact_panel("03_streetCanyon_CFDHAM_grass", width=196, height=17)
    s1.stack_inputs_aligned(mdl, [
        ("_study_type_", p_st),
        ("_name_", p_mname),
    ], gap_x=46.0, min_gap_y=8.0)
    mdl_grp = [mdl, p_st, p_mname]
    _shift_right_of_group(mdl_grp, [rooms_m, bm], clearance=48.0)

    # Right column bottom: BF UMCF Weather
    wx = s1.comp("BF UMCF Weather", float(_refresh_layout(mdl).Left), 560.0, nick="UMCFWeather")
    sl_wspd = s1.slider("Wind (m/s)", 5.0, 1.0, 12.0, 1, 0, 0)
    sl_wdir = s1.slider("Wind Dir (deg)", 270, 0, 360, 0, 0, 0)
    sl_toff = s1.slider("Temp Offset (K)", 0.0, -5.0, 5.0, 1, 0, 0)
    s1.stack_inputs_aligned(wx, [
        ("_wind_speed_", sl_wspd),
        ("_wind_dir_", sl_wdir),
        ("temp_offset_", sl_toff),
    ], gap_x=48.0, min_gap_y=12.0)
    wx_grp = [wx, sl_wspd, sl_wdir, sl_toff]
    _shift_below_group(wx_grp, mdl_grp, clearance=52.0)
    _shift_right_of_group(wx_grp, bm_grp + [rooms_m], clearance=170.0)

    # Align BF Model left edge cleanly while keeping Weather clear of BlockMesh wire
    if float(_refresh_layout(mdl).Left) < float(_refresh_layout(bm).Right) + 52.0:
        _shift_group(mdl_grp, (float(_refresh_layout(bm).Right) + 52.0) - float(_refresh_layout(mdl).Left), 0.0)

    _ = (bldg_west_brep, bldg_east_brep)

    _assert_snippet_no_overlap(s1, "gh_snippet_01_canyon_rooms_and_model.png")
    outputs["gh_snippet_01_canyon_rooms_and_model.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_canyon_rooms_and_model.png", zoom=1.06, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 2: Cooperative BF HAM Set (GrassCanyon) + BF UMCF Surface Props
    #            (Street Grass, land_cover = grass, Grass LAI = 2.0)
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()

    # Left block: BF HAM Set (GrassCanyon preset)
    hs = s2.comp("BF HAM Set", 460.0, 110.0, nick="GrassCanyon")
    p_preset = s2.compact_panel("GrassCanyon", width=96, height=17)
    p_walb = s2.compact_panel("0.4", width=48, height=17)
    p_galb = s2.compact_panel("0.15", width=52, height=17)
    sl_tin = s2.slider("Indoor T (C)", 20.0, 16.0, 28.0, 1, 0, 0)
    s2.stack_inputs_aligned(hs, [
        ("_preset_", p_preset),
        ("wall_albedo_", p_walb),
        ("ground_albedo_", p_galb),
        ("indoor_temp_", sl_tin),
    ], gap_x=48.0, min_gap_y=10.0)
    hs_grp = [hs, p_preset, p_walb, p_galb, sl_tin]

    # Right block: BF UMCF Surface Props (Street Grass)
    sp = s2.comp("BF UMCF Surface Props", 1040.0, 110.0, nick="Street Grass")
    p_pat = s2.compact_panel("street", width=62, height=17)
    p_lc = s2.compact_panel("grass", width=58, height=17)
    p_sname = s2.compact_panel("street_grass", width=92, height=17)
    sl_lai = s2.slider("Grass LAI", 2.0, 0.5, 5.0, 1, 0, 0)
    s2.stack_inputs_aligned(sp, [
        ("_patches", p_pat),
        ("_land_cover_", p_lc),
        ("_name_", p_sname),
        ("_lai_", sl_lai),
    ], gap_x=48.0, min_gap_y=10.0)
    sp_grp = [sp, p_pat, p_lc, p_sname, sl_lai]
    _shift_right_of_group(sp_grp, hs_grp, clearance=84.0)

    # Align tops of both cooperative definition components for crisp visual balance
    dy_top = float(_refresh_layout(hs).Top) - float(_refresh_layout(sp).Top)
    _shift_group(sp_grp, 0.0, dy_top)

    _assert_snippet_no_overlap(s2, "gh_snippet_02_grass_ham_and_surface_props.png")
    outputs["gh_snippet_02_grass_ham_and_surface_props.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_grass_ham_and_surface_props.png", zoom=1.18, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: BF UMCF Properties (bfUrbanHAM + HAMSet + Grass) ->
    #            BF Run UMCF -> BF Check Mesh (region = air, no error panels)
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()

    up = s3.comp("BF UMCF Properties", 480.0, 90.0, nick="UMCFProps")
    cap_mdl = s3.named_data("BF Model", base_model)
    sl_iter = s3.slider("Air Iterations", 120, 10, 1000, 0, 0, 0)
    cap_feat = s3.named_data("Street Grass", grass_feature)
    cap_wx = s3.named_data("UMCF Weather", weather_obj)
    cap_hset = s3.named_data("GrassCanyon", grass_ham_set)
    p_solv = s3.compact_panel("bfUrbanHAM", width=88, height=17)
    sl_hrs = s3.slider("Hours (1-24)", 1, 1, 24, 0, 0, 0)
    sl_step = s3.slider("Solid Step (s)", 30, 5, 120, 0, 0, 0)
    t_fine = s3.toggle("Fine Grid", False, 0, 0)

    s3.stack_inputs_aligned(up, [
        ("_model", cap_mdl),
        ("_end_time_", sl_iter),
        ("features_", cap_feat),
        ("weather_", cap_wx),
        ("ham_set_", cap_hset),
        ("_solver_", p_solv),
        ("_hours_", sl_hrs),
        ("_max_step_", sl_step),
        ("fine_grid_", t_fine),
    ], gap_x=50.0, min_gap_y=8.0)
    up_grp = [up, cap_mdl, sl_iter, cap_feat, cap_wx, cap_hset, p_solv, sl_hrs, sl_step, t_fine]

    runner = s3.comp("BF Run UMCF", 0, 0, nick="RunUMCF")
    s3.align_right_of_port(runner, up, src_out="model", dst_port="_model", gap_x=210.0)
    s3.wire(up, runner, "_model", "model")
    t_write = s3.toggle("Write Case", False, 0, 0)
    t_run = s3.toggle("Run UMCF", False, 0, 0)
    s3.stack_inputs_aligned(runner, [
        ("_write", t_write),
        ("run_", t_run),
    ], gap_x=48.0, min_gap_y=12.0)
    run_grp = [runner, t_write, t_run]
    _shift_right_of_group(run_grp, up_grp, clearance=52.0)

    chk = s3.comp("BF Check Mesh", 0, 0, nick="CheckMesh")
    s3.align_right_of_port(chk, runner, src_out="case_dir", dst_port="_case_dir", gap_x=210.0)
    s3.wire(runner, chk, "_case_dir", "case_dir")
    p_reg = s3.compact_panel("air", width=48, height=17)
    t_chk = s3.toggle("Check Mesh", False, 0, 0)
    s3.stack_inputs_aligned(chk, [
        ("region_", p_reg),
        ("_run", t_chk),
    ], gap_x=48.0, min_gap_y=12.0)
    chk_grp = [chk, p_reg, t_chk]
    _shift_right_of_group(chk_grp, run_grp, clearance=52.0)

    _ = umcf_model

    _assert_snippet_no_overlap(s3, "gh_snippet_03_umcf_props_and_run.png")
    outputs["gh_snippet_03_umcf_props_and_run.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_umcf_props_and_run.png", zoom=1.10, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Decoupled XZ Probe Slice, BF Probe Series & Ladybug Preview
    #   Row 1: Slice Origin (Slice Y = 125.0 m) -> XZ Plane -> Rectangle (70 x 25)
    #          -> Boundary Surfaces -> Mesh Surface (70 x 25)
    #   Row 2: Probe Mesh -> BF Post Probe Grid -> BF Probe Series (region=air)
    #          -> List Item (Hour Index) -> BF Load Probe Result -> LB Preview
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()

    pt_org = s4.comp("Construct Point", 360.0, 90.0, nick="Slice Origin", preview=False)
    p_ox = s4.compact_panel("30", width=42, height=17)
    sl_sy = s4.slider("Slice Y (m)", 125.0, 100.0, 150.0, 1, 0, 0)
    p_oz = s4.compact_panel("0", width=42, height=17)
    s4.stack_inputs_aligned(pt_org, [
        ("X", p_ox),
        ("Y", sl_sy),
        ("Z", p_oz),
    ], gap_x=46.0, min_gap_y=10.0)
    org_grp = [pt_org, p_ox, sl_sy, p_oz]

    xzp = s4.comp("XZ Plane", 0, 0, preview=False)
    s4.align_right_of_port(xzp, pt_org, src_out=0, dst_port="O", gap_x=64.0)
    s4.wire(pt_org, xzp, "O")

    rect = s4.comp("Rectangle", 0, 0, preview=False)
    s4.align_right_of_port(rect, xzp, src_out=0, dst_port="P", gap_x=135.0)
    s4.wire(xzp, rect, "P")
    p_rx = s4.compact_panel("0 To 70", width=66, height=17)
    p_ry = s4.compact_panel("0 To 25", width=66, height=17)
    s4.stack_inputs_aligned(rect, [("X", p_rx), ("Y", p_ry)], gap_x=42.0, min_gap_y=8.0)
    _shift_right_of_group([rect, p_rx, p_ry], [xzp], clearance=44.0)

    bsrf = s4.comp("Boundary Surfaces", 0, 0, preview=False)
    s4.align_right_of_port(bsrf, rect, src_out="R", dst_port="E", gap_x=64.0)
    s4.wire(rect, bsrf, "E", "R")

    msrf = s4.comp("Mesh Surface", 0, 0, nick="Probe Mesh", preview=False)
    s4.align_right_of_port(msrf, bsrf, src_out=0, dst_port="S", gap_x=115.0)
    s4.wire(bsrf, msrf, "S")
    p_u = s4.compact_panel("70", width=44, height=17)
    p_v = s4.compact_panel("25", width=44, height=17)
    s4.stack_inputs_aligned(msrf, [("U", p_u), ("V", p_v)], gap_x=40.0, min_gap_y=8.0)
    _shift_right_of_group([msrf, p_u, p_v], [bsrf], clearance=44.0)

    _ = probe_srf
    row1_s4 = org_grp + [xzp, rect, p_rx, p_ry, bsrf, msrf, p_u, p_v]

    # Row 2: Post Probe Grid -> Probe Series -> List Item -> Load Probe -> LB Preview
    ppg = s4.comp("BF Post Probe Grid", 320.0, 380.0, nick="PostProbeGrid")
    m_probe = s4.named_mesh("Probe Mesh", probe_mesh)
    p_pname = s4.compact_panel("section", width=66, height=17)
    p_pfields = s4.panel(
        "U\nT\nw", 0, 0, nick="Fields", width=56, height=58, multiline=True
    )
    s4.stack_inputs_aligned(ppg, [
        ("_geo", m_probe),
        ("_name_", p_pname),
        ("_fields_", p_pfields),
    ], gap_x=46.0, min_gap_y=8.0)
    ppg_grp = [ppg, m_probe, p_pname, p_pfields]

    ps = s4.comp("BF Probe Series", 0, 0, nick="ProbeSeries")
    s4.align_right_of_port(ps, ppg, src_out="probe_cloud", dst_port="_probe_cloud", gap_x=175.0)
    s4.wire(ppg, ps, "_probe_cloud", "probe_cloud")
    cap_cdir = s4.named_data("case_dir", "03_streetCanyon_CFDHAM_grass")
    p_sreg = s4.compact_panel("air", width=46, height=17)
    t_srun = s4.toggle("Run Probe", False, 0, 0)
    s4.align_left_of_port(cap_cdir, ps, "_case_dir", gap_x=46.0)
    s4.wire(cap_cdir, ps, "_case_dir")
    s4.stack_inputs_aligned(ps, [
        ("region_", p_sreg),
        ("run_", t_srun),
    ], gap_x=46.0, min_gap_y=10.0)
    _shift_below_group([p_sreg, t_srun], [cap_cdir], clearance=24.0)
    ps_grp = [ps, cap_cdir, p_sreg, t_srun]
    _shift_right_of_group(ps_grp, ppg_grp, clearance=46.0)

    pick = s4.comp("List Item", 0, 0, nick="Pick Hour")
    s4.align_right_of_port(pick, ps, src_out="results", dst_port="L", gap_x=195.0)
    s4.wire(ps, pick, "L", "results")
    sl_hr = s4.slider("Hour Index", 0, 0, 23, 0, 0, 0)
    s4.align_left_of_port(sl_hr, pick, "i", gap_x=44.0)
    s4.wire(sl_hr, pick, "i")
    pick_grp = [pick, sl_hr]
    _shift_right_of_group(pick_grp, ps_grp, clearance=46.0)

    loader = s4.comp("BF Load Probe Result", 0, 0, nick="LoadProbe")
    s4.align_right_of_port(loader, pick, src_out="i", dst_port="_probe_result", gap_x=235.0)
    s4.wire(pick, loader, "_probe_result", "i")
    vl_field = s4.value_list(
        "Field",
        [("Velocity (U)", '"U"'), ("Air Temp (T)", '"T"'), ("Humidity (w)", '"w"')],
        selected_idx=0,
    )
    p_cm = s4.compact_panel("1", width=38, height=17)
    s4.stack_inputs_aligned(loader, [
        ("_field_", vl_field),
        ("color_mode_", p_cm),
    ], gap_x=46.0, min_gap_y=10.0)
    loader_grp = [loader, vl_field, p_cm]
    _shift_right_of_group(loader_grp, pick_grp, clearance=46.0)

    vis = s4.comp("LB Preview VisualizationSet", 0, 0, nick="LB Preview")
    s4.align_right_of_port(vis, loader, src_out="vis_set", dst_port="_vis_set", gap_x=86.0)
    s4.wire(loader, vis, "_vis_set", "vis_set")

    # Color legend lane below Row 2 feeding BF Load Probe Result.legend_par_
    lp = s4.comp("LB Legend Parameters", 0, 0, nick="LegendPar")
    cr = s4.comp("LB Color Range", 0, 0, nick="ColorRange")
    p_cidx = s4.compact_panel("0", width=38, height=17)
    s4.align_left_of_port(p_cidx, cr, "_index_", gap_x=42.0)
    s4.wire(p_cidx, cr, "_index_")
    s4.align_right_of_port(lp, cr, src_out="colors", dst_port="colors_", gap_x=56.0)
    s4.wire(cr, lp, "colors_", "colors")

    leg_grp = [p_cidx, cr, lp]
    dx_leg = float(_refresh_layout(loader).Left) - 56.0 - float(_refresh_layout(lp).Right)
    _shift_group(leg_grp, dx_leg, 0.0)
    row2_main = ppg_grp + ps_grp + pick_grp + loader_grp + [vis]
    _shift_below_group(leg_grp, row2_main, clearance=48.0)
    s4.wire(lp, loader, "legend_par_", "leg_par")

    row2_all = row2_main + leg_grp
    _shift_below_group(row2_all, row1_s4, clearance=52.0)

    _ = sample_res

    _assert_snippet_no_overlap(s4, "gh_snippet_04_post_probe_and_preview.png")
    outputs["gh_snippet_04_post_probe_and_preview.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_post_probe_and_preview.png", zoom=1.08, solve=False
    )

    return outputs
