# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for carbonfly-01a.

Targets ``examples/grasshopper/carbonfly/01a_simple_mech_vent_transient.gh``
(3x3x3 m mechanically ventilated mixing room with perforated ceiling supply/return
openings, 0.9 m central heated solid cube at 31.85 C, snappyHexMesh, transient
0-300 s OpenFOAM v13 multicomponentFluid with P1 radiation and RNGkEpsilon,
decoupled YZ-plane time-series sampling, 7-standard IAQ, and Gagge two-node
thermal comfort). Reuses ``capture_gh_snippets.SnippetBuilder`` so every snippet
has straight horizontal port-aligned wires, zero bounding-box or Sunglasses
overlaps, real Rhino Brep/Mesh objects on typed geometry ports, no error-prone
report panels, and zero spurious warning badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_carbonfly_01a import build_carbonfly_01a_snippets
    build_carbonfly_01a_snippets("wiki/assets/carbonfly-01a-mech-vent-transient")
"""
from __future__ import print_function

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


def _shift_below_group(lower_objs, upper_objs, clearance=38.0):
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


def _make_box_brep(x0, x1, y0, y1, z0, z1):
    box = rg.Box(
        rg.Plane.WorldXY,
        rg.Interval(float(x0), float(x1)),
        rg.Interval(float(y0), float(y1)),
        rg.Interval(float(z0), float(z1)),
    )
    return box.ToBrep()


def _make_planar_rect_brep(plane, u0, u1, v0, v1):
    rect = rg.Rectangle3d(plane, rg.Interval(float(u0), float(u1)), rg.Interval(float(v0), float(v1)))
    breps = rg.Brep.CreatePlanarBreps([rect.ToNurbsCurve()], 1e-4)
    return breps[0] if breps and len(breps) > 0 else None


def _make_room_wall_breps():
    """Create real Rhino Breps for the 5 intact walls + perforated ceiling."""
    xy0 = rg.Plane.WorldXY
    xy3 = rg.Plane(rg.Point3d(0.0, 0.0, 3.0), rg.Vector3d.XAxis, rg.Vector3d.YAxis)
    yz0 = rg.Plane(rg.Point3d(0.0, 0.0, 0.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis)
    yz3 = rg.Plane(rg.Point3d(3.0, 0.0, 0.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis)
    xz0 = rg.Plane(rg.Point3d(0.0, 0.0, 0.0), rg.Vector3d.XAxis, rg.Vector3d.ZAxis)
    xz3 = rg.Plane(rg.Point3d(0.0, 3.0, 0.0), rg.Vector3d.XAxis, rg.Vector3d.ZAxis)

    floor_b = _make_planar_rect_brep(xy0, 0.0, 3.0, 0.0, 3.0)
    west_b = _make_planar_rect_brep(yz0, 0.0, 3.0, 0.0, 3.0)
    east_b = _make_planar_rect_brep(yz3, 0.0, 3.0, 0.0, 3.0)
    north_b = _make_planar_rect_brep(xz3, 0.0, 3.0, 0.0, 3.0)
    south_b = _make_planar_rect_brep(xz0, 0.0, 3.0, 0.0, 3.0)

    c_outer = rg.Rectangle3d(xy3, rg.Interval(0.0, 3.0), rg.Interval(0.0, 3.0)).ToNurbsCurve()
    c_in = rg.Rectangle3d(xy3, rg.Interval(1.5, 2.1), rg.Interval(0.3, 0.9)).ToNurbsCurve()
    c_out = rg.Rectangle3d(xy3, rg.Interval(1.5, 2.1), rg.Interval(1.8, 2.4)).ToNurbsCurve()
    ceil_breps = rg.Brep.CreatePlanarBreps([c_outer, c_in, c_out], 1e-4)
    ceil_b = ceil_breps[0] if ceil_breps and len(ceil_breps) > 0 else _make_planar_rect_brep(xy3, 0.0, 3.0, 0.0, 3.0)

    inlet_b = _make_planar_rect_brep(xy3, 1.5, 2.1, 0.3, 0.9)
    outlet_b = _make_planar_rect_brep(xy3, 1.5, 2.1, 1.8, 2.4)
    cube_b = _make_box_brep(1.05, 1.95, 1.05, 1.95, 1.05, 1.95)
    return [floor_b, west_b, east_b, north_b, south_b, ceil_b], inlet_b, outlet_b, cube_b


def _make_yz_probe_mesh(x_val=1.5, nu=24, nv=24):
    """Build a real 24x24 Rhino Mesh on YZ plane X = 1.5 m covering [0, 3] x [0, 3]."""
    mesh = rg.Mesh()
    for j in range(nv + 1):
        z = 3.0 * float(j) / float(nv)
        for i in range(nu + 1):
            y = 3.0 * float(i) / float(nu)
            mesh.Vertices.Add(float(x_val), y, z)
    stride = nu + 1
    for j in range(nv):
        for i in range(nu):
            a = j * stride + i
            mesh.Faces.AddFace(a, a + 1, a + stride + 1, a + stride)
    mesh.Normals.ComputeNormals()
    mesh.Compact()
    return mesh


def build_carbonfly_01a_snippets(output_dir):
    """Generate 5 crisp, port-aligned, zero-warning Grasshopper snippets for carbonfly-01a."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    from ladybug_geometry.geometry3d.pointvector import Point3D
    from butterfly.result import ProbeResult

    wall_breps, inlet_brep, outlet_brep, cube_brep = _make_room_wall_breps()
    probe_mesh_rg = _make_yz_probe_mesh(1.5, 24, 24)

    sample_pts = [Point3D(1.5, y, z) for z in (0.5, 1.5, 2.5) for y in (0.5, 1.5, 2.5)]
    sample_res = ProbeResult(
        "cf_slice",
        sample_pts,
        {
            "CO2": [0.00072] * len(sample_pts),
            "T": [295.15] * len(sample_pts),
            "U": [[0.0, 0.08, -0.12]] * len(sample_pts),
        },
        time_step=300.0,
    )

    # ------------------------------------------------------------------
    # Snippet 1: Parametric Room Envelope, Perforated Ceiling & Heated Cube
    # Pure native Rhino geometry + BF Room (solve=True)
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()

    # Lane 1 (top): Room Envelope Domain Box [0..3]^3 -> BF Room (room_env)
    rm_env = s1.comp("BF Room", 940.0, 90.0, nick="Mesh Envelope")
    p_rm_name = s1.compact_panel("room_env", width=74, height=17)
    s1.align_left_of_port(p_rm_name, rm_env, "_name_", gap_x=50.0)
    s1.wire(p_rm_name, rm_env, "_name_")

    env_box = s1.comp("Domain Box", 0, 0, nick="Room Envelope", preview=False)
    env_gap = (float(_refresh_layout(rm_env).Left) - float(_refresh_layout(p_rm_name).Left)) + 58.0
    s1.align_left_of_port(env_box, rm_env, "_geo", src_out="B", gap_x=env_gap)
    s1.wire(env_box, rm_env, "_geo", "B")

    s1.stack_inputs_aligned(env_box, [
        ("X", s1.compact_panel("0 To 3.0", width=70, height=17)),
        ("Y", s1.compact_panel("0 To 3.0", width=70, height=17)),
        ("Z", s1.compact_panel("0 To 3.0", width=70, height=17)),
    ], gap_x=48.0, min_gap_y=4.0)
    lane1_s1 = list(s1.doc.Objects)

    # Lane 2 (middle): Perforated Ceiling (XY Plane 0,0,3 -> 3 Rectangles -> Boundary Surfaces)
    ceil_srf = s1.comp("Boundary Surfaces", 940.0, 340.0, nick="Ceiling (Cutout)", preview=False)
    in_srf = s1.comp("Boundary Surfaces", 940.0, 455.0, nick="Inlet Patch", preview=False)
    out_srf = s1.comp("Boundary Surfaces", 940.0, 560.0, nick="Outlet Patch", preview=False)

    m_ceil = s1.merge_comp(0, 0, 3, nick="Ceiling Curves")
    s1.align_left_of_port(m_ceil, ceil_srf, "E", src_out="R", gap_x=56.0)
    s1.wire(m_ceil, ceil_srf, "E", "R")

    r_outer = s1.comp("Rectangle", 0, 0, nick="Outer Rect", preview=False)
    r_in = s1.comp("Rectangle", 0, 0, nick="Inlet Rect", preview=False)
    r_out = s1.comp("Rectangle", 0, 0, nick="Outlet Rect", preview=False)

    r_x = float(_refresh_layout(m_ceil).Left) - 210.0
    bne._place_top_left(r_outer, r_x, 280.0)
    bne._place_top_left(r_in, r_x, 420.0)
    bne._place_top_left(r_out, r_x, 560.0)
    for rc in (r_outer, r_in, r_out):
        _refresh_layout(rc)

    # Align inlet/outlet Boundary Surfaces cleanly right of their rectangles
    s1.align_right_of_port(in_srf, r_in, src_out="R", dst_port="E", gap_x=235.0)
    s1.align_right_of_port(out_srf, r_out, src_out="R", dst_port="E", gap_x=235.0)

    s1.wire(r_outer, m_ceil, 0, "R")
    s1.wire(r_in, m_ceil, 1, "R")
    s1.wire(r_out, m_ceil, 2, "R")
    s1.wire(r_in, in_srf, "E", "R")
    s1.wire(r_out, out_srf, "E", "R")

    s1.stack_inputs_aligned(r_outer, [
        ("X", s1.compact_panel("0 To 3.0", width=74, height=17)),
        ("Y", s1.compact_panel("0 To 3.0", width=74, height=17)),
    ], gap_x=44.0, min_gap_y=4.0)
    s1.stack_inputs_aligned(r_in, [
        ("X", s1.compact_panel("1.5 To 2.1", width=78, height=17)),
        ("Y", s1.compact_panel("0.3 To 0.9", width=78, height=17)),
    ], gap_x=44.0, min_gap_y=4.0)
    s1.stack_inputs_aligned(r_out, [
        ("X", s1.compact_panel("1.5 To 2.1", width=78, height=17)),
        ("Y", s1.compact_panel("1.8 To 2.4", width=78, height=17)),
    ], gap_x=44.0, min_gap_y=4.0)

    # Shared XY Plane at (0,0,3.0) strictly left of the rectangle panels
    rect_pan_left = min(
        float(_refresh_layout(o).Left)
        for o in s1.doc.Objects if o not in lane1_s1
    )
    xy_ceil = s1.comp("XY Plane", 0, 0, nick="Ceiling XY", preview=False)
    xy_gap = (float(_refresh_layout(r_outer).Left) - rect_pan_left) + 54.0
    s1.align_left_of_port(xy_ceil, r_outer, "P", src_out="P", gap_x=xy_gap)
    s1.wire(xy_ceil, r_outer, "P", "P")
    s1.wire(xy_ceil, r_in, "P", "P", faint=True)
    s1.wire(xy_ceil, r_out, "P", "P", faint=True)

    p_corg = s1.compact_panel("0,0,3.0", width=62, height=17)
    s1.align_left_of_port(p_corg, xy_ceil, "O", gap_x=44.0)
    s1.wire(p_corg, xy_ceil, "O")

    lane2_s1 = [o for o in s1.doc.Objects if o not in lane1_s1]
    _shift_below_group(lane2_s1, lane1_s1, clearance=44.0)

    # Lane 3 (bottom): Central Heated Cube Domain Box [1.05..1.95]^3
    cube_box = s1.comp("Domain Box", float(_refresh_layout(r_outer).Left), 760.0, nick="Heated Cube", preview=False)
    s1.stack_inputs_aligned(cube_box, [
        ("X", s1.compact_panel("1.05 To 1.95", width=88, height=17)),
        ("Y", s1.compact_panel("1.05 To 1.95", width=88, height=17)),
        ("Z", s1.compact_panel("1.05 To 1.95", width=88, height=17)),
    ], gap_x=48.0, min_gap_y=4.0)
    lane3_s1 = [o for o in s1.doc.Objects if o not in lane1_s1 and o not in lane2_s1]
    _shift_below_group(lane3_s1, lane1_s1 + lane2_s1, clearance=44.0)

    _assert_snippet_no_overlap(s1, "gh_snippet_01_room_cutout_cube.png")
    outputs["gh_snippet_01_room_cutout_cube.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_room_cutout_cube.png", zoom=1.28, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 2: Four Boundary Condition Lanes & BF Face Assembly
    # Real Rhino Breps on every _geo capsule, generous lane spacing
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()
    face_col_x = 1040.0

    # Lane 1: Room Walls (6 Breps) + BF Wall (22 C) -> BF Face (wall, 1..2)
    f_wall = s2.comp("BF Face", face_col_x, 80.0, nick="wall")
    cap_walls = _named_brep(s2, "Room Walls (6)", wall_breps)
    p_wname = s2.compact_panel("wall", width=52, height=17)
    bc_wall = s2.comp("BF Wall", 0, 0, nick="Wall 22C")
    p_wrmin = s2.compact_panel("1", width=36, height=17)
    p_wrmax = s2.compact_panel("2", width=36, height=17)

    s2.stack_inputs_aligned(f_wall, [
        ("_geo", cap_walls),
        ("_name_", p_wname),
        ("_bc_", bc_wall, "bc"),
        ("_refine_min_", p_wrmin),
        ("_refine_max_", p_wrmax),
    ], gap_x=54.0, min_gap_y=8.0)

    sl_wt = s2.slider("Wall T (C)", 22.0, 15.0, 30.0, 1, 0, 0)
    s2.align_left_of_port(sl_wt, bc_wall, "temperature_c_", gap_x=48.0)
    s2.wire(sl_wt, bc_wall, "temperature_c_")
    lane1_s2 = list(s2.doc.Objects)

    # Lane 2: Inlet Patch + BF HVAC Inlet (supply, -0.5 m/s, 10 C, 400 ppm) -> BF Face (inlet, 2..3)
    f_in = s2.comp("BF Face", face_col_x, 420.0, nick="inlet")
    cap_in = _named_brep(s2, "Inlet Patch", inlet_brep)
    p_iname = s2.compact_panel("inlet", width=52, height=17)
    p_itype = s2.compact_panel("Inlet", width=52, height=17)
    p_irmin = s2.compact_panel("2", width=36, height=17)
    p_irmax = s2.compact_panel("3", width=36, height=17)

    s2.stack_inputs_aligned(f_in, [
        ("_geo", cap_in),
        ("_name_", p_iname),
        ("_type_", p_itype),
        ("_refine_min_", p_irmin),
        ("_refine_max_", p_irmax),
    ], gap_x=54.0, min_gap_y=8.0)

    # Place tall BF HVAC Inlet strictly left of the close column on f_in
    in_close_left = min(
        float(_refresh_layout(o).Left)
        for o in (cap_in, p_iname, p_itype, p_irmin, p_irmax)
    )
    bc_in = s2.comp("BF HVAC Inlet", 0, 0, nick="Supply BC")
    bc_in_gap = (float(_refresh_layout(f_in).Left) - in_close_left) + 56.0
    s2.align_left_of_port(bc_in, f_in, "_bc_", src_out="bc", gap_x=bc_in_gap)
    s2.wire(bc_in, f_in, "_bc_", "bc")

    p_srole = s2.compact_panel("supply", width=60, height=17)
    vec_in = s2.comp("Unit Z", 0, 0, nick="Supply U")
    sl_st = s2.slider("Supply T (C)", 10.0, 5.0, 26.0, 1, 0, 0)
    p_co2 = s2.compact_panel("400", width=48, height=17)
    s2.stack_inputs_aligned(bc_in, [
        ("_role_", p_srole),
        ("_velocity_", vec_in, "V"),
        ("_supply_temp_c_", sl_st),
        ("co2_ppm_", p_co2),
    ], gap_x=50.0, min_gap_y=8.0)

    sl_uin = s2.slider("U_in (m/s)", -0.5, -2.0, -0.05, 2, 0, 0)
    s2.align_left_of_port(sl_uin, vec_in, "F", gap_x=46.0)
    s2.wire(sl_uin, vec_in, "F")

    lane2_s2 = [o for o in s2.doc.Objects if o not in lane1_s2]
    _shift_below_group(lane2_s2, lane1_s2, clearance=44.0)

    # Lane 3: Outlet Patch + BF HVAC Inlet (return) -> BF Face (outlet, 2..3)
    f_out = s2.comp("BF Face", face_col_x, 860.0, nick="outlet")
    cap_out = _named_brep(s2, "Outlet Patch", outlet_brep)
    p_oname = s2.compact_panel("outlet", width=56, height=17)
    p_otype = s2.compact_panel("Outlet", width=56, height=17)
    p_ormin = s2.compact_panel("2", width=36, height=17)
    p_ormax = s2.compact_panel("3", width=36, height=17)

    s2.stack_inputs_aligned(f_out, [
        ("_geo", cap_out),
        ("_name_", p_oname),
        ("_type_", p_otype),
        ("_refine_min_", p_ormin),
        ("_refine_max_", p_ormax),
    ], gap_x=54.0, min_gap_y=8.0)

    out_close_left = min(
        float(_refresh_layout(o).Left)
        for o in (cap_out, p_oname, p_otype, p_ormin, p_ormax)
    )
    bc_out = s2.comp("BF HVAC Inlet", 0, 0, nick="Return BC")
    bc_out_gap = (float(_refresh_layout(f_out).Left) - out_close_left) + 56.0
    s2.align_left_of_port(bc_out, f_out, "_bc_", src_out="bc", gap_x=bc_out_gap)
    s2.wire(bc_out, f_out, "_bc_", "bc")

    p_rrole = s2.compact_panel("return", width=58, height=17)
    s2.align_left_of_port(p_rrole, bc_out, "_role_", gap_x=48.0)
    s2.wire(p_rrole, bc_out, "_role_")

    lane3_s2 = [o for o in s2.doc.Objects if o not in lane1_s2 and o not in lane2_s2]
    _shift_below_group(lane3_s2, lane1_s2 + lane2_s2, clearance=44.0)

    # Lane 4: Heated Cube + BF Wall (31.85 C) -> BF Face (body, 2..3, _as_mesh_=True)
    f_body = s2.comp("BF Face", face_col_x, 1260.0, nick="body")
    cap_cube = _named_brep(s2, "Heated Cube", cube_brep)
    p_bname = s2.compact_panel("body", width=52, height=17)
    bc_body = s2.comp("BF Wall", 0, 0, nick="Body 31.85C")
    p_brmin = s2.compact_panel("2", width=36, height=17)
    p_brmax = s2.compact_panel("3", width=36, height=17)
    t_single = s2.toggle("Single Patch", True, 0, 0)

    s2.stack_inputs_aligned(f_body, [
        ("_geo", cap_cube),
        ("_name_", p_bname),
        ("_bc_", bc_body, "bc"),
        ("_refine_min_", p_brmin),
        ("_refine_max_", p_brmax),
        ("_as_mesh_", t_single),
    ], gap_x=54.0, min_gap_y=8.0)

    sl_bt = s2.slider("Body T (C)", 31.85, 25.0, 45.0, 2, 0, 0)
    s2.align_left_of_port(sl_bt, bc_body, "temperature_c_", gap_x=48.0)
    s2.wire(sl_bt, bc_body, "temperature_c_")

    lane4_s2 = [
        o for o in s2.doc.Objects
        if o not in lane1_s2 and o not in lane2_s2 and o not in lane3_s2
    ]
    _shift_below_group(lane4_s2, lane1_s2 + lane2_s2 + lane3_s2, clearance=44.0)

    # Rightmost Merge collecting all 4 BF Face groups
    fw_b = _refresh_layout(f_wall)
    fb_b = _refresh_layout(f_body)
    mid_y2 = 0.5 * (float(fw_b.Top) + float(fb_b.Bottom))
    faces_m = s2.merge_comp(float(fw_b.Right) + 120.0, mid_y2 - 36.0, 4, nick="All Faces")
    s2.wire(f_wall, faces_m, 0, "faces")
    s2.wire(f_in, faces_m, 1, "faces")
    s2.wire(f_out, faces_m, 2, "faces")
    s2.wire(f_body, faces_m, 3, "faces")

    _assert_snippet_no_overlap(s2, "gh_snippet_02_hvac_and_faces.png")
    outputs["gh_snippet_02_hvac_and_faces.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_hvac_and_faces.png", zoom=1.15, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: BF Auto Mesh -> BF SnappyHexMesh Settings -> BF Model
    #            -> BF Carbonfly Properties & BF Visualize by BC
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()

    am = s3.comp("BF Auto Mesh", 480.0, 140.0)
    cap_rm = s3.named_data("Mesh Envelope", "room_env")
    p_cs = s3.compact_panel("0.25", width=48, height=17)
    pt_in = s3.comp("Construct Point", 0, 0, nick="Inside Point", preview=False)

    s3.stack_inputs_aligned(am, [
        ("_domain", cap_rm),
        ("cell_size_", p_cs),
        ("loc_in_mesh_", pt_in, "Pt"),
    ], gap_x=54.0, min_gap_y=12.0)

    bne._move_obj(pt_in, -44.0, 18.0)
    _refresh_layout(pt_in)
    s3.stack_inputs_aligned(pt_in, [
        ("X", s3.compact_panel("0.597", width=52, height=17)),
        ("Y", s3.compact_panel("1.5", width=44, height=17)),
        ("Z", s3.compact_panel("1.5", width=44, height=17)),
    ], gap_x=42.0, min_gap_y=2.0)

    shm = s3.comp("BF SnappyHexMesh Settings", 0, 0)
    s3.align_right_of_port(shm, am, src_out="block_mesh", dst_port="block_mesh_", gap_x=110.0)
    s3.wire(am, shm, "block_mesh_", "block_mesh")
    s3.wire(am, shm, "loc_in_mesh_", "loc_in_mesh")
    p_np = s3.compact_panel("4", width=36, height=17)
    s3.align_left_of_port(p_np, shm, "_n_procs_", gap_x=48.0)
    s3.wire(p_np, shm, "_n_procs_")

    mdl = s3.comp("BF Model", 0, 0)
    s3.align_right_of_port(mdl, shm, src_out="mesh_settings", dst_port="mesh_settings_", gap_x=245.0)
    s3.wire(shm, mdl, "mesh_settings_", "mesh_settings")
    s3.flatten(mdl, "faces_")

    cap_faces = s3.named_data("All Faces", "all_faces")
    p_stype = s3.compact_panel("indoor", width=58, height=17)
    p_mname = s3.compact_panel("01a_simple_mech_vent_transient", width=192, height=17)
    s3.align_left_of_port(cap_faces, mdl, "faces_", gap_x=50.0)
    s3.wire(cap_faces, mdl, "faces_")
    s3.stack_inputs_aligned(mdl, [
        ("_study_type_", p_stype),
        ("_name_", p_mname),
    ], gap_x=50.0, min_gap_y=4.0)

    # Ensure mdl inputs clear shm cleanly
    shm_right = float(_refresh_layout(shm).Right)
    mdl_in_left = min(
        float(_refresh_layout(o).Left) for o in (cap_faces, p_stype, p_mname)
    )
    if mdl_in_left < shm_right + 44.0:
        _shift_group([mdl, cap_faces, p_stype, p_mname], (shm_right + 44.0) - mdl_in_left, 0.0)

    # BF Carbonfly Properties to the right of BF Model
    cf_props = s3.comp("BF Carbonfly Properties", 0, 0)
    s3.align_right_of_port(cf_props, mdl, src_out="model", dst_port="_model", gap_x=280.0)
    s3.wire(mdl, cf_props, "_model", "model")

    p_mode = s3.compact_panel("transient", width=74, height=17)
    p_amb_co2 = s3.compact_panel("1000.0", width=58, height=17)
    p_amb_t = s3.compact_panel("26.85", width=54, height=17)
    t_rad = s3.toggle("P1 Radiation", True, 0, 0)
    p_turb = s3.compact_panel("RNGkEpsilon", width=92, height=17)
    sl_end = s3.slider("End Time", 300, 10, 5000, 0, 0, 0)
    p_dt = s3.compact_panel("0.05", width=48, height=17)
    p_wi = s3.compact_panel("5", width=36, height=17)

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

    # BF Visualize by BC cleanly below BF Carbonfly Properties
    viz_bc = s3.comp("BF Visualize by BC", float(_refresh_layout(cf_props).Left), 520.0)
    s3.wire(mdl, viz_bc, "_bf_objs", "model", faint=True)
    _shift_below_group([viz_bc], [cf_props] + cf_inputs, clearance=38.0)

    _assert_snippet_no_overlap(s3, "gh_snippet_03_mesh_model_cfprops.png")
    outputs["gh_snippet_03_mesh_model_cfprops.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_mesh_model_cfprops.png", zoom=1.18, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: BF Validate Model, BF Run Carbonfly, BF Check Mesh & BF Load Mesh
    # No error-printing report panels
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()

    cap_cf_mdl = s4.named_data("CF Model", "cf_model", 100.0, 250.0)
    cap_right = float(_refresh_layout(cap_cf_mdl).Right)
    col_x = cap_right + 220.0

    # Row 1: BF Validate Model
    val = s4.comp("BF Validate Model", col_x, 70.0)
    t_val = s4.toggle("Validate", True, 0, 0)
    s4.wire(cap_cf_mdl, val, "_model")
    s4.align_left_of_port(t_val, val, "_validate", gap_x=50.0)
    s4.wire(t_val, val, "_validate")
    row1_s4 = [val, t_val]

    # Row 2: BF Run Carbonfly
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

    # Ensure Row 1 and Row 2 controls clear cap_cf_mdl on the left
    left_ctrl = min(float(_refresh_layout(o).Left) for o in (t_val, t_rmesh, t_stage, t_write, t_run))
    if left_ctrl < cap_right + 56.0:
        _shift_group(row1_s4 + row2_s4, (cap_right + 56.0) - left_ctrl, 0.0)

    # Row 3 (right of BF Run Carbonfly): BF Check Mesh & BF Load Mesh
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
    # Snippet 5: YZ Slice Probe Series, Dual Field/IAQ-Gagge Branches & LB Preview
    # Two clean horizontal bands with generous vertical separation
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    # Band 1 (top): Slice X -> Construct Point -> YZ Plane -> Rectangle -> Boundary Surfaces
    #               -> Mesh Surface (24x24) -> BF Post Probe Grid -> BF Probe Series -> List Item
    pick = s5.comp("List Item", 2140.0, 110.0, nick="Time Frame")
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
        ("U", s5.compact_panel("24", width=40, height=17)),
        ("V", s5.compact_panel("24", width=40, height=17)),
    ], gap_x=46.0, min_gap_y=4.0)

    rect_sl = s5.comp("Rectangle", 0, 0, preview=False)
    s5.align_left_of_port(rect_sl, bsrf, "E", src_out="R", gap_x=48.0)
    s5.wire(rect_sl, bsrf, "E", "R")

    yz_pln = s5.comp("YZ Plane", 0, 0, nick="YZ Plane", preview=False)
    s5.stack_inputs_aligned(rect_sl, [
        ("P", yz_pln, "P"),
        ("X", s5.compact_panel("0 To 3.0", width=72, height=17)),
        ("Y", s5.compact_panel("0 To 3.0", width=72, height=17)),
    ], gap_x=46.0, min_gap_y=4.0)
    bne._move_obj(yz_pln, -42.0, 0.0)
    _refresh_layout(yz_pln)

    pt_sl = s5.comp("Construct Point", 0, 0, nick="Slice Origin", preview=False)
    s5.align_left_of_port(pt_sl, yz_pln, "O", src_out="Pt", gap_x=46.0)
    s5.wire(pt_sl, yz_pln, "O", "Pt")
    sl_x = s5.slider("Slice X (m)", 1.5, 0.2, 2.8, 2, 0, 0)
    s5.align_left_of_port(sl_x, pt_sl, "X", gap_x=44.0)
    s5.wire(sl_x, pt_sl, "X")

    band1_s5 = list(s5.doc.Objects)

    # Band 2 (lower): Branch A (BF Load Probe Result) + Branch B (BF Carbonfly IAQ Comfort)
    #                 + LB Color Range / Legend Parameters -> Stream Filter -> LB Preview VisualizationSet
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

    # Shared LB Color Range + LB Legend Parameters strictly left of both branches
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

    # Right side of Band 2: Stream Filter (3 streams) -> LB Preview VisualizationSet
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
