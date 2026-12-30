# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for carbonfly-03c.

Targets ``examples/grasshopper/carbonfly/03c_simple_nat_vent_human_lod0_boundingbox.gh``
(7x14x7.5 m outdoor bounding box with 0.1 m/s 12.0 C 400 ppm wind inflow,
0.20 m thick architectural room shell with punched south window opening,
36-degree inward-opening single-side casement window leaf, ``room_zone``
level-1 ``BF Refinement Region``, watertight LOD0 human manikin via
``BF Carbonfly Manikin``, explicit ``BF BlockMesh Settings`` +
``BF SnappyHexMesh Settings`` (4 MPI ranks), transient 0-600 s OpenFOAM v13
``multicomponentFluid`` with P1 radiation and ``RNGkEpsilon``, decoupled
indoor-outdoor YZ-plane X = 2.0 m time-series sampling, 7-standard Carbonfly
IAQ evaluation, and Gagge two-node thermal comfort).

Reuses ``capture_gh_snippets.SnippetBuilder`` so every snippet has straight
horizontal port-aligned wires, zero bounding-box or Sunglasses overlaps, real
Rhino Brep/Mesh objects on typed geometry ports, no error-printing report
panels, and zero spurious warning badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_carbonfly_03c import build_carbonfly_03c_snippets
    build_carbonfly_03c_snippets("wiki/assets/carbonfly-03c-nat-vent-boundingbox")
"""
from __future__ import print_function

import math
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[2]
for _p in (
    REPO / "tools" / "example_builder",
    REPO / "tools" / "wiki_builder",
    REPO / "packages" / "butterfly-core",
    REPO / "packages" / "butterfly-grasshopper",
    Path.home() / "ladybug_tools" / "python" / "Lib" / "site-packages",
):
    _ps = str(_p)
    if _p.is_dir() and _ps not in sys.path:
        sys.path.insert(0, _ps)

import Grasshopper as gh
from Grasshopper.Kernel import GH_IconDisplayMode
from Grasshopper.Kernel.Types import GH_Brep
import Rhino.Geometry as rg

import build_native_examples as bne
from capture_gh_snippets import SnippetBuilder, _refresh_layout


_IAQ_STD_ITEMS = [
    ("EN 16798-1 (EU)", '"EN"'),
    ("LEHB (DE)", '"LEHB"'),
    ("SS 554 (SG)", '"SS"'),
    ("HK EPD", '"HK"'),
    ("UBA (DE)", '"UBA"'),
    ("DOSH (MY)", '"DOSH"'),
    ("NBR (BR)", '"NBR"'),
]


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


def _shift_below_group(lower_objs, upper_objs, clearance=40.0):
    """Push ``lower_objs`` downward as a unit if they encroach on ``upper_objs``."""
    _, _, _, upper_bottom = _group_bounds(upper_objs)
    _, lower_top, _, _ = _group_bounds(lower_objs)
    delta = (upper_bottom + float(clearance)) - lower_top
    if delta > 0.0:
        _shift_group(lower_objs, 0.0, delta)


def _named_brep(builder, nick, breps, x=0.0, y=0.0):
    """Create a named Brep parameter capsule populated with real Rhino Breps."""
    p = gh.Kernel.Parameters.Param_Brep()
    p.NickName = nick
    p.Name = nick
    p.IconDisplayMode = GH_IconDisplayMode.name
    p.Hidden = True
    seq = breps if isinstance(breps, (list, tuple)) else [breps]
    for br in seq:
        if br is not None:
            p.PersistentData.Append(GH_Brep(br))
    builder.doc.AddObject(p, False)
    bne._place_top_left(p, x, y)
    _refresh_layout(p)
    return p


def _make_planar_rect_brep(plane, u0, u1, v0, v1):
    rect = rg.Rectangle3d(
        plane,
        rg.Interval(float(u0), float(u1)),
        rg.Interval(float(v0), float(v1)),
    )
    breps = rg.Brep.CreatePlanarBreps([rect.ToNurbsCurve()], 1e-4)
    return breps[0] if breps and len(breps) > 0 else None


def _make_bbox_and_room_breps_03c():
    """Create real Rhino Breps for 03c bounding box faces, thick shell, casement leaf & refine box."""
    xz_in = rg.Plane(rg.Point3d(0.0, -7.0, 0.0), rg.Vector3d.XAxis, rg.Vector3d.ZAxis)
    xz_out = rg.Plane(rg.Point3d(0.0, 7.0, 0.0), rg.Vector3d.XAxis, rg.Vector3d.ZAxis)
    yz_w = rg.Plane(rg.Point3d(-1.75, 0.0, 0.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis)
    yz_e = rg.Plane(rg.Point3d(5.25, 0.0, 0.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis)
    xy_g = rg.Plane(rg.Point3d(0.0, 0.0, 0.0), rg.Vector3d.XAxis, rg.Vector3d.YAxis)
    xy_t = rg.Plane(rg.Point3d(0.0, 0.0, 7.5), rg.Vector3d.XAxis, rg.Vector3d.YAxis)

    bb_in = _make_planar_rect_brep(xz_in, -1.75, 5.25, 0.0, 7.5)
    bb_out = _make_planar_rect_brep(xz_out, -1.75, 5.25, 0.0, 7.5)
    bb_sides = [
        _make_planar_rect_brep(yz_w, -7.0, 7.0, 0.0, 7.5),
        _make_planar_rect_brep(yz_e, -7.0, 7.0, 0.0, 7.5),
        _make_planar_rect_brep(xy_g, -1.75, 5.25, -7.0, 7.0),
        _make_planar_rect_brep(xy_t, -1.75, 5.25, -7.0, 7.0),
    ]

    leaf_box = rg.Box(
        rg.Plane.WorldXY,
        rg.Interval(1.28, 2.52),
        rg.Interval(0.10, 0.18),
        rg.Interval(1.18, 2.22),
    ).ToBrep()
    if leaf_box is not None:
        xf = rg.Transform.Rotation(
            math.radians(36.0),
            rg.Vector3d.ZAxis,
            rg.Point3d(1.28, 0.14, 1.18),
        )
        leaf_box.Transform(xf)

    ref_box = rg.Box(
        rg.Plane.WorldXY,
        rg.Interval(-0.6, 4.2),
        rg.Interval(-1.6, 4.2),
        rg.Interval(0.0, 3.8),
    ).ToBrep()

    return bb_in, bb_out, bb_sides, leaf_box, ref_box


def build_carbonfly_03c_snippets(output_dir):
    """Generate 5 crisp, port-aligned, zero-warning Grasshopper snippets for carbonfly-03c."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    from ladybug_geometry.geometry3d.pointvector import Point3D
    from butterfly.result import ProbeResult

    bb_in_b, bb_out_b, bb_sides_b, _, _ = _make_bbox_and_room_breps_03c()

    sample_pts = [
        Point3D(2.0, y, z)
        for z in (0.5, 1.5, 2.5, 3.5)
        for y in (-2.0, 0.5, 2.0, 4.0)
    ]
    sample_res = ProbeResult(
        "cf_slice",
        sample_pts,
        {
            "CO2": [0.00072] * len(sample_pts),
            "T": [290.15] * len(sample_pts),
            "U": [[0.0, 0.08, -0.02]] * len(sample_pts),
        },
        time_step=600.0,
    )

    # ------------------------------------------------------------------
    # Snippet 1: Outdoor Bounding Box BCs + Thick Hollow Room Shell Boolean
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()
    face_col_x = 1040.0

    # Lane 0 (top): boundingBoxIn (Unit Y 0.1 m/s -> BF HVAC Inlet supply 12C 400 ppm -> BF Face)
    f_bb_in = s1.comp("BF Face", face_col_x, 70.0, nick="boundingBoxIn")
    cap_bb_in = _named_brep(s1, "BBox Inlet (y=-7)", bb_in_b)
    p_in_name = s1.compact_panel("boundingBoxIn", width=102, height=17)
    p_in_type = s1.compact_panel("Inlet", width=52, height=17)
    s1.stack_inputs_aligned(f_bb_in, [
        ("_geo", cap_bb_in),
        ("_name_", p_in_name),
        ("_type_", p_in_type),
    ], gap_x=52.0, min_gap_y=8.0)

    in_close_left = min(
        float(_refresh_layout(o).Left) for o in (cap_bb_in, p_in_name, p_in_type)
    )
    bc_bb_in = s1.comp("BF HVAC Inlet", 0, 0, nick="BBox In BC")
    bc_in_gap = (float(_refresh_layout(f_bb_in).Left) - in_close_left) + 54.0
    s1.align_left_of_port(bc_bb_in, f_bb_in, "_bc_", src_out="bc", gap_x=bc_in_gap)
    s1.wire(bc_bb_in, f_bb_in, "_bc_", "bc")

    p_role = s1.compact_panel("supply", width=58, height=17)
    vec_bb = s1.comp("Unit Y", 0, 0, nick="Wind U")
    p_sup_t = s1.compact_panel("12.0", width=48, height=17)
    p_sup_co2 = s1.compact_panel("400", width=46, height=17)
    s1.stack_inputs_aligned(bc_bb_in, [
        ("_role_", p_role),
        ("_velocity_", vec_bb, "V"),
        ("_supply_temp_c_", p_sup_t),
        ("co2_ppm_", p_sup_co2),
    ], gap_x=48.0, min_gap_y=6.0)
    bne._move_obj(vec_bb, -42.0, 0.0)
    _refresh_layout(vec_bb)
    sl_wind = s1.slider("Wind (m/s)", 0.10, 0.02, 2.0, 2, 0, 0)
    s1.align_left_of_port(sl_wind, vec_bb, "F", gap_x=44.0)
    s1.wire(sl_wind, vec_bb, "F")

    lane0_s1 = list(s1.doc.Objects)

    # Lane 1 (middle-upper): boundingBoxOut (BF Outlet) & boundingBox (4 side faces -> BF Wall 12C)
    f_bb_out = s1.comp("BF Face", face_col_x, 340.0, nick="boundingBoxOut")
    cap_bb_out = _named_brep(s1, "BBox Outlet (y=7)", bb_out_b)
    p_out_name = s1.compact_panel("boundingBoxOut", width=112, height=17)
    p_out_type = s1.compact_panel("Outlet", width=56, height=17)
    bc_bb_out = s1.comp("BF Outlet", 0, 0, nick="BBox Out BC")
    s1.stack_inputs_aligned(f_bb_out, [
        ("_geo", cap_bb_out),
        ("_name_", p_out_name),
        ("_type_", p_out_type),
        ("_bc_", bc_bb_out, "bc"),
    ], gap_x=52.0, min_gap_y=8.0)

    lane1_s1 = [o for o in s1.doc.Objects if o not in lane0_s1]
    _shift_below_group(lane1_s1, lane0_s1, clearance=40.0)

    # Lane 2 (middle-lower): boundingBox 4 sides (West, East, Ground, Top) + BF Wall (12.0 C)
    f_bb_w = s1.comp("BF Face", face_col_x, 560.0, nick="boundingBox")
    cap_bb_sides = _named_brep(s1, "BBox Sides (4)", bb_sides_b)
    p_bbw_name = s1.compact_panel("boundingBox", width=92, height=17)
    bc_bb_wall = s1.comp("BF Wall", 0, 0, nick="Outdoor 12C")
    s1.stack_inputs_aligned(f_bb_w, [
        ("_geo", cap_bb_sides),
        ("_name_", p_bbw_name),
        ("_bc_", bc_bb_wall, "bc"),
    ], gap_x=52.0, min_gap_y=8.0)
    p_ot = s1.compact_panel("12.0", width=48, height=17)
    s1.align_left_of_port(p_ot, bc_bb_wall, "temperature_c_", gap_x=44.0)
    s1.wire(p_ot, bc_bb_wall, "temperature_c_")

    lane2_s1 = [o for o in s1.doc.Objects if o not in lane0_s1 and o not in lane1_s1]
    _shift_below_group(lane2_s1, lane0_s1 + lane1_s1, clearance=40.0)

    # Lane 3 (bottom): 0.20 m Thick Room Shell Boolean (Room Outer - (Room Interior U Window Opening)) -> BF Face (wall)
    f_wall = s1.comp("BF Face", face_col_x, 820.0, nick="wall")
    p_wname = s1.compact_panel("wall", width=48, height=17)
    p_wrmin = s1.compact_panel("1", width=36, height=17)
    p_wrmax = s1.compact_panel("2", width=36, height=17)
    t_wmesh = s1.toggle("Single Patch", True, 0, 0)
    s1.stack_inputs_aligned(f_wall, [
        ("_name_", p_wname),
        ("_refine_min_", p_wrmin),
        ("_refine_max_", p_wrmax),
        ("_as_mesh_", t_wmesh),
    ], gap_x=52.0, min_gap_y=4.0)

    wall_close_left = min(
        float(_refresh_layout(o).Left) for o in (p_wname, p_wrmin, p_wrmax, t_wmesh)
    )
    rm_shell = s1.comp("Solid Difference", 0, 0, nick="Hollow Room Shell", preview=False)
    shell_gap = (float(_refresh_layout(f_wall).Left) - wall_close_left) + 52.0
    s1.align_left_of_port(rm_shell, f_wall, "_geo", src_out="R", gap_x=shell_gap)
    s1.wire(rm_shell, f_wall, "_geo", "R")

    bc_rm = s1.comp("BF Wall", 0, 0, nick="Room Wall 22C")
    s1.align_left_of_port(bc_rm, f_wall, "_bc_", src_out="bc", gap_x=shell_gap)
    s1.wire(bc_rm, f_wall, "_bc_", "bc")
    _shift_below_group([bc_rm], [rm_shell], clearance=26.0)
    p_rm_t = s1.compact_panel("22.0", width=48, height=17)
    s1.align_left_of_port(p_rm_t, bc_rm, "temperature_c_", gap_x=44.0)
    s1.wire(p_rm_t, bc_rm, "temperature_c_")

    # Upstream Boolean geometry feeding Solid Difference (A = Room Outer, B = Solid Union(Room Interior, Window Opening))
    cav_u = s1.comp("Solid Union", 0, 0, nick="Room+Win Cavity", preview=False)
    s1.align_left_of_port(cav_u, rm_shell, "B", src_out="R", gap_x=56.0, y_offset=28.0)
    s1.wire(cav_u, rm_shell, "B", "R")

    cav_m = s1.merge_comp(0, 0, 2, nick="Cavity Pair")
    s1.align_left_of_port(cav_m, cav_u, "B", src_out="R", gap_x=48.0)
    s1.wire(cav_m, cav_u, "B", "R")

    rm_outer = s1.comp("Domain Box", 0, 0, nick="Room Outer", preview=False)
    outer_gap = (float(_refresh_layout(rm_shell).Left) - float(_refresh_layout(cav_m).Left)) + 56.0
    s1.align_left_of_port(rm_outer, rm_shell, "A", src_out="B", gap_x=outer_gap, y_offset=-34.0)
    s1.wire(rm_outer, rm_shell, "A", "B")
    s1.stack_inputs_aligned(rm_outer, [
        ("X", s1.compact_panel("-0.20 To 3.70", width=92, height=17)),
        ("Y", s1.compact_panel("-0.20 To 3.70", width=92, height=17)),
        ("Z", s1.compact_panel("0.0 To 3.20", width=84, height=17)),
    ], gap_x=40.0, min_gap_y=2.0)

    rm_inner = s1.comp("Domain Box", 0, 0, nick="Room Interior", preview=False)
    s1.align_left_of_port(rm_inner, cav_m, 0, src_out="B", gap_x=56.0, y_offset=-20.0)
    s1.wire(rm_inner, cav_m, 0, "B")
    rm_inner_ins = s1.stack_inputs_aligned(rm_inner, [
        ("X", s1.compact_panel("0.0 To 3.5", width=76, height=17)),
        ("Y", s1.compact_panel("0.0 To 3.5", width=76, height=17)),
        ("Z", s1.compact_panel("0.20 To 3.0", width=84, height=17)),
    ], gap_x=40.0, min_gap_y=2.0)

    win_cut = s1.comp("Domain Box", 0, 0, nick="Window Opening", preview=False)
    s1.align_left_of_port(win_cut, cav_m, 1, src_out="B", gap_x=56.0, y_offset=20.0)
    s1.wire(win_cut, cav_m, 1, "B")
    win_cut_ins = s1.stack_inputs_aligned(win_cut, [
        ("X", s1.compact_panel("1.2 To 2.6", width=76, height=17)),
        ("Y", s1.compact_panel("-0.35 To 0.35", width=92, height=17)),
        ("Z", s1.compact_panel("1.1 To 2.3", width=76, height=17)),
    ], gap_x=40.0, min_gap_y=2.0)

    # Separate the three Domain Box groups vertically without collision
    outer_grp = [rm_outer] + [
        o for o in s1.doc.Objects
        if o not in lane0_s1 and o not in lane1_s1 and o not in lane2_s1
        and float(_refresh_layout(o).Right) < float(_refresh_layout(rm_outer).Left) + 2.0
        and abs(float(_refresh_layout(o).Top) - float(_refresh_layout(rm_outer).Top)) < 85.0
    ]
    inner_grp = [rm_inner] + list(rm_inner_ins)
    wincut_grp = [win_cut] + list(win_cut_ins)
    _shift_below_group(inner_grp, outer_grp, clearance=32.0)
    _shift_below_group(wincut_grp, inner_grp, clearance=32.0)

    # Keep Room Wall 22C + its panel cleanly below the Solid Union / Merge chain
    cav_chain = [cav_u, cav_m] + inner_grp + wincut_grp
    bc_rm_left = float(_refresh_layout(p_rm_t).Left)
    cav_right = float(_refresh_layout(cav_u).Right)
    if bc_rm_left < cav_right + 30.0:
        _shift_below_group([bc_rm, p_rm_t], [rm_shell, cav_u], clearance=36.0)

    lane3_s1 = [
        o for o in s1.doc.Objects
        if o not in lane0_s1 and o not in lane1_s1 and o not in lane2_s1
    ]
    _shift_below_group(lane3_s1, lane0_s1 + lane1_s1 + lane2_s1, clearance=46.0)

    _assert_snippet_no_overlap(s1, "gh_snippet_01_bbox_and_thick_shell.png")
    outputs["gh_snippet_01_bbox_and_thick_shell.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_bbox_and_thick_shell.png", zoom=1.08, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 2: 36 deg Casement Leaf, Room Refinement Region, LOD0 Manikin & Merge(All Faces)
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()
    face_col_x2 = 1040.0

    # Lane 0 (top): 36 deg rotated Casement Leaf -> BF Face (window, 2..3, Single Patch)
    f_leaf = s2.comp("BF Face", face_col_x2, 80.0, nick="window")
    p_lname = s2.compact_panel("window", width=62, height=17)
    bc_rm2 = s2.named_data("Room Wall 22C", "wall_22c")
    p_lrmin = s2.compact_panel("2", width=36, height=17)
    p_lrmax = s2.compact_panel("3", width=36, height=17)
    t_lmesh = s2.toggle("Single Patch", True, 0, 0)
    s2.stack_inputs_aligned(f_leaf, [
        ("_name_", p_lname),
        ("_bc_", bc_rm2),
        ("_refine_min_", p_lrmin),
        ("_refine_max_", p_lrmax),
        ("_as_mesh_", t_lmesh),
    ], gap_x=52.0, min_gap_y=4.0)

    leaf_close_left = min(
        float(_refresh_layout(o).Left) for o in (p_lname, bc_rm2, p_lrmin, p_lrmax, t_lmesh)
    )
    leaf_rot = s2.comp("Rotate 3D", 0, 0, nick="Open Casement", preview=False)
    rot_gap = (float(_refresh_layout(f_leaf).Left) - leaf_close_left) + 54.0
    s2.align_left_of_port(leaf_rot, f_leaf, "_geo", src_out="G", gap_x=rot_gap)
    s2.wire(leaf_rot, f_leaf, "_geo", "G")

    leaf0 = s2.comp("Domain Box", 0, 0, nick="Casement Leaf", preview=False)
    ang_rad = s2.comp("Multiplication", 0, 0, nick="Deg->Rad")
    hinge_pt = s2.comp("Construct Point", 0, 0, nick="Hinge Point", preview=False)
    hinge_ax = s2.comp("Unit Z", 0, 0, nick="Hinge Axis")

    s2.stack_inputs_aligned(leaf_rot, [
        ("G", leaf0, "B"),
        ("A", ang_rad, "R"),
        ("C", hinge_pt, "Pt"),
        ("X", hinge_ax, "V"),
    ], gap_x=54.0, min_gap_y=26.0)

    leaf0_ins = s2.stack_inputs_aligned(leaf0, [
        ("X", s2.compact_panel("1.28 To 2.52", width=88, height=17)),
        ("Y", s2.compact_panel("0.10 To 0.18", width=88, height=17)),
        ("Z", s2.compact_panel("1.18 To 2.22", width=88, height=17)),
    ], gap_x=42.0, min_gap_y=2.0)

    sl_ang = s2.slider("Casement Angle (deg)", 36.0, 5.0, 90.0, 0, 0, 0)
    p_d2r = s2.compact_panel("0.01745329", width=82, height=17)
    ang_ins = s2.stack_inputs_aligned(ang_rad, [
        ("A", sl_ang),
        ("B", p_d2r),
    ], gap_x=42.0, min_gap_y=4.0)

    hinge_ins = s2.stack_inputs_aligned(hinge_pt, [
        ("X", s2.compact_panel("1.28", width=48, height=17)),
        ("Y", s2.compact_panel("0.14", width=48, height=17)),
        ("Z", s2.compact_panel("1.18", width=48, height=17)),
    ], gap_x=42.0, min_gap_y=2.0)

    g_leaf0 = [leaf0] + list(leaf0_ins)
    g_ang = [ang_rad] + list(ang_ins)
    g_hinge = [hinge_pt] + list(hinge_ins)
    _shift_below_group(g_ang, g_leaf0, clearance=28.0)
    _shift_below_group(g_hinge, g_ang, clearance=28.0)
    _shift_below_group([hinge_ax], g_hinge, clearance=24.0)

    lane0_s2 = list(s2.doc.Objects)

    # Lane 1 (middle): Room Refinement Box -> BF Refinement Region (room_zone, level 1)
    ref_reg = s2.comp("BF Refinement Region", face_col_x2, 480.0, nick="Room Zone Refine")
    ref_box_c = s2.comp("Domain Box", 0, 0, nick="Room Refine Box", preview=False)
    p_rname = s2.compact_panel("room_zone", width=80, height=17)
    p_rlev = s2.compact_panel("1", width=36, height=17)
    s2.stack_inputs_aligned(ref_reg, [
        ("_geo", ref_box_c, "B"),
        ("_name_", p_rname),
        ("_level", p_rlev),
    ], gap_x=52.0, min_gap_y=8.0)
    bne._move_obj(ref_box_c, -64.0, 0.0)
    _refresh_layout(ref_box_c)
    s2.stack_inputs_aligned(ref_box_c, [
        ("X", s2.compact_panel("-0.6 To 4.2", width=84, height=17)),
        ("Y", s2.compact_panel("-1.6 To 4.2", width=84, height=17)),
        ("Z", s2.compact_panel("0.0 To 3.8", width=78, height=17)),
    ], gap_x=42.0, min_gap_y=2.0)

    lane1_s2 = [o for o in s2.doc.Objects if o not in lane0_s2]
    _shift_below_group(lane1_s2, lane0_s2, clearance=44.0)

    # Lane 2 (bottom): LOD0 Manikin (Occupant Base 2.0, 2.2, 0.25 + 13 scalar/toggle inputs)
    mk = s2.comp("BF Carbonfly Manikin", face_col_x2, 760.0, nick="LOD0 Manikin")

    pt_base = s2.comp("Construct Point", 0, 0, nick="Occupant Base", preview=False)
    p_mname = s2.compact_panel("occupant_1", width=86, height=17)
    p_mw = s2.compact_panel("0.34", width=48, height=17)
    p_mh = s2.compact_panel("1.08", width=48, height=17)
    p_mstv = s2.compact_panel("0.17", width=48, height=17)
    p_mact = s2.compact_panel("heavy", width=56, height=17)
    p_mbr = s2.compact_panel("7.2", width=44, height=17)
    p_mscale = s2.compact_panel("10.0", width=48, height=17)
    p_mang = s2.compact_panel("180.0", width=54, height=17)
    p_mbt = s2.compact_panel("34.7", width=48, height=17)
    p_met = s2.compact_panel("36.0", width=48, height=17)
    p_mco2 = s2.compact_panel("46000", width=56, height=17)
    t_msin = s2.toggle("Sinusoidal Breath", False, 0, 0)
    p_mwt = s2.compact_panel("60.0", width=48, height=17)

    close_mk_inputs = s2.stack_inputs_aligned(mk, [
        ("_name_", p_mname),
        ("_width_", p_mw),
        ("_height_", p_mh),
        ("_stv_height_", p_mstv),
        ("_activity_", p_mact),
        ("_breath_rate_", p_mbr),
        ("_mouth_scale_", p_mscale),
        ("_angle_", p_mang),
        ("_body_temp_c_", p_mbt),
        ("_exhale_temp_c_", p_met),
        ("_exhale_co2_", p_mco2),
        ("_transient_", t_msin),
        ("_weight_kg_", p_mwt),
    ], gap_x=52.0, min_gap_y=2.0)

    close_left = min(float(_refresh_layout(o).Left) for o in close_mk_inputs)
    pt_gap = (float(_refresh_layout(mk).Left) - close_left) + 56.0
    s2.align_left_of_port(pt_base, mk, "_base_pt_", src_out="Pt", gap_x=pt_gap)
    s2.wire(pt_base, mk, "_base_pt_", "Pt")
    s2.stack_inputs_aligned(pt_base, [
        ("X", s2.compact_panel("2.0", width=44, height=17)),
        ("Y", s2.compact_panel("2.2", width=44, height=17)),
        ("Z", s2.compact_panel("0.25", width=48, height=17)),
    ], gap_x=42.0, min_gap_y=2.0)

    lane2_s2 = [o for o in s2.doc.Objects if o not in lane0_s2 and o not in lane1_s2]
    _shift_below_group(lane2_s2, lane0_s2 + lane1_s2, clearance=46.0)

    # Right column: 6-channel Merge (All Faces) — ordered top-to-bottom for zero wire crossings
    right_col = max(float(_refresh_layout(o).Right) for o in (f_leaf, ref_reg, mk))
    all_faces = s2.merge_comp(right_col + 220.0, float(_refresh_layout(ref_reg).Top) - 20.0, 6, nick="All Faces")

    cap_f0 = s2.named_data("boundingBoxIn", "bb_in")
    cap_f1 = s2.named_data("boundingBoxOut", "bb_out")
    cap_f2 = s2.named_data("boundingBox", "bb_sides")
    cap_f3 = s2.named_data("wall", "rm_shell")
    s2.wire(f_leaf, all_faces, 0, "faces")
    s2.stack_inputs_aligned(all_faces, [
        (1, cap_f0),
        (2, cap_f1),
        (3, cap_f2),
        (4, cap_f3),
    ], gap_x=46.0, min_gap_y=4.0)
    s2.wire(mk, all_faces, 5, "faces")

    caps_left = min(float(_refresh_layout(o).Left) for o in (cap_f0, cap_f1, cap_f2, cap_f3))
    if caps_left < right_col + 44.0:
        _shift_group([all_faces, cap_f0, cap_f1, cap_f2, cap_f3], (right_col + 44.0) - caps_left, 0.0)

    _assert_snippet_no_overlap(s2, "gh_snippet_02_casement_and_manikin.png")
    outputs["gh_snippet_02_casement_and_manikin.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_casement_and_manikin.png", zoom=1.05, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: BF BlockMesh Settings -> BF SnappyHexMesh Settings -> BF Model
    #            -> BF Carbonfly Properties (Transient 0-600 s) & BF Visualize by BC
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()

    bm = s3.comp("BF BlockMesh Settings", 460.0, 120.0)
    pt_min = s3.comp("Construct Point", 0, 0, nick="Box Min", preview=False)
    pt_max = s3.comp("Construct Point", 0, 0, nick="Box Max", preview=False)
    p_cs = s3.compact_panel("0.40", width=48, height=17)

    s3.stack_inputs_aligned(bm, [
        ("_min_pt", pt_min, "Pt"),
        ("_max_pt", pt_max, "Pt"),
        ("_cell_size_", p_cs),
    ], gap_x=54.0, min_gap_y=28.0)

    min_ins = s3.stack_inputs_aligned(pt_min, [
        ("X", s3.compact_panel("-1.75", width=52, height=17)),
        ("Y", s3.compact_panel("-7.0", width=48, height=17)),
        ("Z", s3.compact_panel("0.0", width=44, height=17)),
    ], gap_x=40.0, min_gap_y=2.0)

    max_ins = s3.stack_inputs_aligned(pt_max, [
        ("X", s3.compact_panel("5.25", width=48, height=17)),
        ("Y", s3.compact_panel("7.0", width=44, height=17)),
        ("Z", s3.compact_panel("7.5", width=44, height=17)),
    ], gap_x=40.0, min_gap_y=2.0)

    g_min = [pt_min] + list(min_ins)
    g_max = [pt_max] + list(max_ins)
    _shift_below_group(g_max, g_min, clearance=28.0)
    _shift_below_group([p_cs], g_max, clearance=20.0)

    shm = s3.comp("BF SnappyHexMesh Settings", 0, 0)
    s3.align_right_of_port(shm, bm, src_out="block_mesh", dst_port="block_mesh_", gap_x=170.0)
    s3.wire(bm, shm, "block_mesh_", "block_mesh")

    pt_in = s3.comp("Construct Point", 0, 0, nick="Inside Point", preview=False)
    p_np = s3.compact_panel("4", width=36, height=17)
    s3.stack_inputs_aligned(shm, [
        ("loc_in_mesh_", pt_in, "Pt"),
        ("_n_procs_", p_np),
    ], gap_x=48.0, min_gap_y=12.0)
    in_ins = s3.stack_inputs_aligned(pt_in, [
        ("X", s3.compact_panel("0.6", width=44, height=17)),
        ("Y", s3.compact_panel("2.1", width=44, height=17)),
        ("Z", s3.compact_panel("1.5", width=44, height=17)),
    ], gap_x=38.0, min_gap_y=2.0)

    bm_right = float(_refresh_layout(bm).Right)
    g_in = [pt_in] + list(in_ins)
    in_left = min(float(_refresh_layout(o).Left) for o in g_in)
    if in_left < bm_right + 36.0:
        _shift_group([shm, p_np] + g_in, (bm_right + 36.0) - in_left, 0.0)
    # Keep Inside Point cleanly below Box Max / cell_size if overlapping horizontally
    _shift_below_group(g_in, [bm], clearance=24.0)
    _shift_below_group([p_np], g_in, clearance=14.0)

    mdl = s3.comp("BF Model", 0, 0)
    s3.align_right_of_port(mdl, shm, src_out="mesh_settings", dst_port="mesh_settings_", gap_x=310.0)
    s3.wire(shm, mdl, "mesh_settings_", "mesh_settings")
    s3.flatten(mdl, "faces_")

    cap_faces = s3.named_data("All Faces", "all_faces")
    cap_ref = s3.named_data("Room Zone Refine", "room_zone")
    p_stype = s3.compact_panel("indoor", width=58, height=17)
    p_mname3 = s3.compact_panel("03c_simple_nat_vent_human_lod0_boundingbox", width=278, height=17)
    s3.align_left_of_port(cap_faces, mdl, "faces_", gap_x=50.0)
    s3.wire(cap_faces, mdl, "faces_")
    s3.stack_inputs_aligned(mdl, [
        ("refinements_", cap_ref),
        ("_study_type_", p_stype),
        ("_name_", p_mname3),
    ], gap_x=50.0, min_gap_y=4.0)

    shm_right = float(_refresh_layout(shm).Right)
    mdl_in_left = min(
        float(_refresh_layout(o).Left) for o in (cap_faces, cap_ref, p_stype, p_mname3)
    )
    if mdl_in_left < shm_right + 44.0:
        _shift_group(
            [mdl, cap_faces, cap_ref, p_stype, p_mname3],
            (shm_right + 44.0) - mdl_in_left,
            0.0,
        )

    cf_props = s3.comp("BF Carbonfly Properties", 0, 0)
    s3.align_right_of_port(cf_props, mdl, src_out="model", dst_port="_model", gap_x=280.0)
    s3.wire(mdl, cf_props, "_model", "model")

    p_mode = s3.compact_panel("transient", width=74, height=17)
    p_amb_co2 = s3.compact_panel("1000.0", width=58, height=17)
    p_amb_t = s3.compact_panel("26.85", width=54, height=17)
    t_rad = s3.toggle("P1 Radiation", True, 0, 0)
    p_turb = s3.compact_panel("RNGkEpsilon", width=92, height=17)
    sl_end = s3.slider("End Time", 600, 10, 5000, 0, 0, 0)
    p_dt = s3.compact_panel("0.05", width=48, height=17)
    p_wi = s3.compact_panel("10", width=38, height=17)

    cf_inputs = [p_mode, p_amb_co2, p_amb_t, t_rad, p_turb, sl_end, p_dt, p_wi]
    s3.stack_inputs_aligned(cf_props, [
        ("_sim_mode_", p_mode),
        ("_amb_co2_ppm_", p_amb_co2),
        ("_amb_temp_c_", p_amb_t),
        ("_radiation_", t_rad),
        ("_turbulence_", p_turb),
        ("_end_time_", sl_end),
        ("_delta_t_", p_dt),
        ("_write_int_", p_wi),
    ], gap_x=52.0, min_gap_y=4.0)

    mdl_right = float(_refresh_layout(mdl).Right)
    cf_in_left = min(float(_refresh_layout(o).Left) for o in cf_inputs)
    if cf_in_left < mdl_right + 48.0:
        _shift_group([cf_props] + cf_inputs, (mdl_right + 48.0) - cf_in_left, 0.0)

    viz_bc = s3.comp("BF Visualize by BC", float(_refresh_layout(cf_props).Left), 520.0)
    s3.wire(mdl, viz_bc, "_bf_objs", "model", faint=True)
    _shift_below_group([viz_bc], [cf_props] + cf_inputs, clearance=38.0)

    _assert_snippet_no_overlap(s3, "gh_snippet_03_blockmesh_refine_cfprops.png")
    outputs["gh_snippet_03_blockmesh_refine_cfprops.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_blockmesh_refine_cfprops.png", zoom=1.10, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: BF Validate Model, BF Run Carbonfly, BF Check Mesh & BF Load Mesh
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()

    cap_cf_mdl = s4.named_data("CF Model", "cf_model", 100.0, 250.0)
    cap_right = float(_refresh_layout(cap_cf_mdl).Right)
    col_x = cap_right + 220.0

    val = s4.comp("BF Validate Model", col_x, 70.0)
    t_val = s4.toggle("Validate", True, 0, 0)
    s4.wire(cap_cf_mdl, val, "_model")
    s4.align_left_of_port(t_val, val, "_validate", gap_x=50.0)
    s4.wire(t_val, val, "_validate")
    row1_s4 = [val, t_val]

    run_cf = s4.comp("BF Run Carbonfly", col_x, 260.0)
    t_rmesh = s4.toggle("Run Mesh", True, 0, 0)
    t_stage = s4.toggle("Stage ext4", True, 0, 0)
    t_write = s4.toggle("Write Case", False, 0, 0)
    t_run = s4.toggle("Run Solver", False, 0, 0)
    s4.wire(cap_cf_mdl, run_cf, "_model")
    s4.stack_inputs_aligned(run_cf, [
        ("_run_mesh_", t_rmesh),
        ("_stage_", t_stage),
        ("_write", t_write),
        ("run_", t_run),
    ], gap_x=50.0, min_gap_y=6.0)
    row2_s4 = [run_cf, t_rmesh, t_stage, t_write, t_run]
    _shift_below_group(row2_s4, row1_s4, clearance=42.0)

    left_ctrl = min(float(_refresh_layout(o).Left) for o in (t_val, t_rmesh, t_stage, t_write, t_run))
    if left_ctrl < cap_right + 56.0:
        _shift_group(row1_s4 + row2_s4, (cap_right + 56.0) - left_ctrl, 0.0)

    rcf_b = _refresh_layout(run_cf)
    qa_x = float(rcf_b.Right) + 220.0
    chk = s4.comp("BF Check Mesh", qa_x, float(rcf_b.Top) - 40.0)
    t_chk = s4.toggle("Check Mesh", False, 0, 0)
    s4.wire(run_cf, chk, "_case_dir", "case_dir")
    s4.align_left_of_port(t_chk, chk, "_run", gap_x=48.0)
    s4.wire(t_chk, chk, "_run")
    chk_grp = [chk, t_chk]

    ld_msh = s4.comp("BF Load Mesh", qa_x, float(rcf_b.Bottom) + 40.0)
    t_ldm = s4.toggle("Load Mesh", False, 0, 0)
    s4.wire(run_cf, ld_msh, "_case_dir", "case_dir")
    s4.align_left_of_port(t_ldm, ld_msh, "_load", gap_x=48.0)
    s4.wire(t_ldm, ld_msh, "_load")
    ldm_grp = [ld_msh, t_ldm]
    _shift_below_group(ldm_grp, chk_grp, clearance=42.0)

    qa_left = min(float(_refresh_layout(t_chk).Left), float(_refresh_layout(t_ldm).Left))
    if qa_left < float(rcf_b.Right) + 52.0:
        _shift_group(chk_grp + ldm_grp, (float(rcf_b.Right) + 52.0) - qa_left, 0.0)

    _assert_snippet_no_overlap(s4, "gh_snippet_04_validate_and_run_cf.png")
    outputs["gh_snippet_04_validate_and_run_cf.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_validate_and_run_cf.png", zoom=1.28, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: Indoor-Outdoor YZ Slice (X=2.0 m, 7.5x4.0 m, 30x16) Probe Series,
    #            Dual Field/IAQ-Gagge & LB Preview
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    # Band 1 (top): Slice Origin (X=2.0, Y=-3.0, Z=0.0) -> YZ Plane -> Rectangle (7.5x4.0)
    #               -> Boundary Surfaces -> Mesh Surface (30x16) -> BF Post Probe Grid
    #               -> BF Probe Series -> List Item (Frame Index 60)
    pick = s5.comp("List Item", 2180.0, 110.0, nick="Time Frame")
    sl_fr = s5.slider("Frame Index", 60, 0, 60, 0, 0, 0)
    s5.align_left_of_port(sl_fr, pick, "i", gap_x=48.0, y_offset=28.0)
    s5.wire(sl_fr, pick, "i")

    series = s5.comp("BF Probe Series", 0, 0)
    ser_gap = (float(_refresh_layout(pick).Left) - float(_refresh_layout(sl_fr).Left)) + 52.0
    s5.align_left_of_port(series, pick, "L", src_out="results", gap_x=ser_gap)
    s5.wire(series, pick, "L", "results")

    cap_sol = s5.named_data("solution", "case_dir")
    t_post = s5.toggle("Run Post", False, 0, 0)
    s5.align_left_of_port(cap_sol, series, "_case_dir", gap_x=52.0)
    s5.wire(cap_sol, series, "_case_dir")
    s5.align_left_of_port(t_post, series, "run_", gap_x=52.0)
    s5.wire(t_post, series, "run_")
    _shift_below_group([t_post], [cap_sol], clearance=18.0)

    ppg = s5.comp("BF Post Probe Grid", 0, 0)
    ser_in_left = min(float(_refresh_layout(cap_sol).Left), float(_refresh_layout(t_post).Left))
    ppg_gap = (float(_refresh_layout(series).Left) - ser_in_left) + 52.0
    s5.align_left_of_port(ppg, series, "_probe_cloud", src_out="probe_cloud", gap_x=ppg_gap)
    s5.wire(ppg, series, "_probe_cloud", "probe_cloud")

    msrf = s5.comp("Mesh Surface", 0, 0, nick="Probe Mesh", preview=False)
    p_pname = s5.compact_panel("cf_slice", width=68, height=17)
    p_pflds = s5.panel("CO2\nT\nU", 0, 0, width=60, height=58)
    s5.stack_inputs_aligned(ppg, [
        ("_geo", msrf, "M"),
        ("_name_", p_pname),
        ("_fields_", p_pflds),
    ], gap_x=48.0, min_gap_y=8.0)
    bne._move_obj(msrf, -54.0, 0.0)
    _refresh_layout(msrf)

    bsrf = s5.comp("Boundary Surfaces", 0, 0, preview=False)
    s5.stack_inputs_aligned(msrf, [
        ("S", bsrf, "S"),
        ("U", s5.compact_panel("30", width=40, height=17)),
        ("V", s5.compact_panel("16", width=40, height=17)),
    ], gap_x=46.0, min_gap_y=4.0)

    rect_sl = s5.comp("Rectangle", 0, 0, preview=False)
    s5.align_left_of_port(rect_sl, bsrf, "E", src_out="R", gap_x=48.0)
    s5.wire(rect_sl, bsrf, "E", "R")

    yz_pln = s5.comp("YZ Plane", 0, 0, nick="YZ Plane", preview=False)
    s5.stack_inputs_aligned(rect_sl, [
        ("P", yz_pln, "P"),
        ("X", s5.compact_panel("0 To 7.5", width=72, height=17)),
        ("Y", s5.compact_panel("0 To 4.0", width=72, height=17)),
    ], gap_x=46.0, min_gap_y=4.0)
    bne._move_obj(yz_pln, -42.0, 0.0)
    _refresh_layout(yz_pln)

    pt_sl = s5.comp("Construct Point", 0, 0, nick="Slice Origin", preview=False)
    s5.align_left_of_port(pt_sl, yz_pln, "O", src_out="Pt", gap_x=46.0)
    s5.wire(pt_sl, yz_pln, "O", "Pt")
    sl_x = s5.slider("Slice X (m)", 2.0, 0.2, 3.3, 2, 0, 0)
    p_sy = s5.compact_panel("-3.0", width=46, height=17)
    p_sz = s5.compact_panel("0.0", width=44, height=17)
    s5.stack_inputs_aligned(pt_sl, [
        ("X", sl_x),
        ("Y", p_sy),
        ("Z", p_sz),
    ], gap_x=44.0, min_gap_y=4.0)

    band1_s5 = list(s5.doc.Objects)

    # Band 2 (lower): Branch A (BF Load Probe Result) + Branch B (BF Carbonfly IAQ Comfort)
    #                 + LB Color Range / Legend Parameters -> Stream Filter -> LB Preview
    mid_x = float(_refresh_layout(ppg).Left) + 120.0
    ld_res = s5.comp("BF Load Probe Result", mid_x, 420.0)
    cap_fr_a = s5.named_data("Frame Result", sample_res)
    vl_fld = s5.value_list(
        "CFD Field",
        [("CO2 (mass frac)", '"CO2"'), ("Air Temp (C)", '"T_C"'), ("Velocity (U)", '"U"')],
        selected_idx=0,
    )
    sl_arr = s5.slider("Arrow Scale", 0.0, 0.0, 1.0, 2, 0, 0)
    p_cm = s5.compact_panel("1", width=36, height=17)

    s5.stack_inputs_aligned(ld_res, [
        ("_probe_result", cap_fr_a),
        ("_field_", vl_fld),
        ("vector_scale_", sl_arr),
        ("color_mode_", p_cm),
    ], gap_x=52.0, min_gap_y=8.0)
    branch_a = [ld_res, cap_fr_a, vl_fld, sl_arr, p_cm]

    iaq_c = s5.comp("BF Carbonfly IAQ Comfort", mid_x, 760.0, nick="IAQ & Gagge")
    cap_fr_b = s5.named_data("Frame Result", sample_res)
    vl_iaq = s5.value_list("IAQ Standard", _IAQ_STD_ITEMS, selected_idx=0)
    p_out_co2 = s5.compact_panel("400", width=46, height=17)
    p_rh = s5.compact_panel("50.0", width=48, height=17)
    p_met = s5.compact_panel("1.2", width=44, height=17)
    p_clo = s5.compact_panel("0.5", width=44, height=17)
    p_pos = s5.compact_panel("sitting", width=62, height=17)
    p_unit = s5.compact_panel("mass_fraction", width=98, height=17)

    s5.stack_inputs_aligned(iaq_c, [
        ("_probe_result", cap_fr_b),
        ("_iaq_std_", vl_iaq),
        ("_outdoor_co2_", p_out_co2),
        ("_rh_", p_rh),
        ("_met_", p_met),
        ("_clo_", p_clo),
        ("_position_", p_pos),
        ("co2_unit_", p_unit),
    ], gap_x=52.0, min_gap_y=4.0)
    branch_b = [iaq_c, cap_fr_b, vl_iaq, p_out_co2, p_rh, p_met, p_clo, p_pos, p_unit]
    _shift_below_group(branch_b, branch_a, clearance=44.0)

    ab_left = min(float(_refresh_layout(o).Left) for o in branch_a + branch_b)
    lp = s5.comp("LB Legend Parameters", ab_left - 240.0, 580.0)
    cr = s5.comp("LB Color Range", 0, 0)
    s5.align_left_of_port(cr, lp, "colors_", src_out="colors", gap_x=48.0)
    s5.wire(cr, lp, "colors_", "colors")
    p_cidx = s5.compact_panel("0", width=36, height=17)
    s5.align_left_of_port(p_cidx, cr, "_index_", gap_x=40.0)
    s5.wire(p_cidx, cr, "_index_")

    s5.wire(lp, ld_res, "legend_par_", "leg_par", faint=True)
    s5.wire(lp, iaq_c, "legend_par_", "leg_par", faint=True)

    ab_right = max(float(_refresh_layout(ld_res).Right), float(_refresh_layout(iaq_c).Right))
    ab_mid_y = 0.5 * (float(_refresh_layout(ld_res).Top) + float(_refresh_layout(iaq_c).Bottom))
    sf = s5.stream_filter(ab_right + 220.0, ab_mid_y - 40.0, n_streams=3, nick="Layer")
    vl_layer = s5.value_list(
        "Preview Layer",
        [
            ("0: Model BCs", "0"),
            ("1: CFD Slice (CO2/T/U)", "1"),
            ("2: Carbonfly IAQ / Gagge", "2"),
        ],
        selected_idx=2,
    )
    cap_bc_vis = s5.named_data("Model BCs", "bc_vis_set")
    s5.stack_inputs_aligned(sf, [
        ("G", vl_layer),
        ("0", cap_bc_vis),
    ], gap_x=46.0, min_gap_y=8.0)
    s5.wire(ld_res, sf, "1", "vis_set")
    s5.wire(iaq_c, sf, "2", "vis_set")

    sf_in_left = min(float(_refresh_layout(vl_layer).Left), float(_refresh_layout(cap_bc_vis).Left))
    if sf_in_left < ab_right + 44.0:
        _shift_group([sf, vl_layer, cap_bc_vis], (ab_right + 44.0) - sf_in_left, 0.0)

    pvs = s5.comp("LB Preview VisualizationSet", 0, 0)
    s5.align_right_of_port(pvs, sf, src_out="S", dst_port="_vis_set", gap_x=230.0)
    s5.wire(sf, pvs, "_vis_set", "S")

    vl_ds = s5.value_list(
        "IAQ / Comfort Metric",
        [
            ("CO2 (ppm)", "0"),
            ("SET (C)", "1"),
            ("PMV (Gagge)", "2"),
            ("T_skin (C)", "3"),
            ("T_core (C)", "4"),
        ],
        selected_idx=0,
    )
    s5.align_left_of_port(vl_ds, pvs, "data_set_", gap_x=46.0, y_offset=28.0)
    s5.wire(vl_ds, pvs, "data_set_")

    sf_right = float(_refresh_layout(sf).Right)
    vlds_left = float(_refresh_layout(vl_ds).Left)
    if vlds_left < sf_right + 42.0:
        _shift_group([pvs, vl_ds], (sf_right + 42.0) - vlds_left, 0.0)

    band2_s5 = [o for o in s5.doc.Objects if o not in band1_s5]
    _shift_below_group(band2_s5, band1_s5, clearance=54.0)

    _assert_snippet_no_overlap(s5, "gh_snippet_05_post_iaq_preview.png")
    outputs["gh_snippet_05_post_iaq_preview.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_post_iaq_preview.png", zoom=1.10, solve=False
    )

    return outputs
