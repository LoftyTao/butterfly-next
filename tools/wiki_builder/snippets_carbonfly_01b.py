# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for carbonfly-01b.

Targets ``examples/grasshopper/carbonfly/01b_simple_mech_vent_steadystate.gh``
(3x3x3 m mechanically ventilated mixing room with ceiling cutouts for supply
and exhaust diffusers, central 0.9 m heated solid cube at 31.85 C, steady-state
OpenFOAM v13 ``multicomponentFluid`` + P1 radiation + RNG k-epsilon solver for
2000 iterations, decoupled ``BF Run PostProcess`` YZ slice sampling, 7-standard
Carbonfly IAQ classification, Gagge two-node thermal comfort, and Ladybug Tools
``Stream Filter`` visualization).

Reuses ``capture_gh_snippets.SnippetBuilder`` so every snippet has straight
horizontal port-aligned wires, zero bounding-box or Sunglasses overlaps, named
parameter capsules carrying real Rhino/Butterfly geometry where needed, and
zero spurious warning or error badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_carbonfly_01b import build_carbonfly_01b_snippets
    build_carbonfly_01b_snippets("wiki/assets/carbonfly-01b-mech-vent-steady")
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
    """Fail fast if any two objects (with Sunglasses header pad) overlap in a snippet."""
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
        top_pad = 22.0 if bne._needs_sunglasses_pad(obj) else 2.0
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


def _clear_band_below(builder, lower_objs, excluded_objs=(), pad_x=18.0, pad_y=28.0):
    """Push a lower sub-chain downward if it collides with any upper-lane objects."""
    low_set = set(lower_objs)
    excl = low_set | set(excluded_objs)
    low_top = min(
        float(_refresh_layout(o).Top) - (24.0 if bne._needs_sunglasses_pad(o) else 4.0)
        for o in lower_objs
    )
    low_left = min(float(_refresh_layout(o).Left) for o in lower_objs)
    low_right = max(float(_refresh_layout(o).Right) for o in lower_objs)

    need_shift = 0.0
    for obj in builder.doc.Objects:
        if obj in excl:
            continue
        ob = _refresh_layout(obj)
        if float(ob.Right) + pad_x > low_left and float(ob.Left) - pad_x < low_right:
            overlap = (float(ob.Bottom) + pad_y) - low_top
            if overlap > need_shift:
                need_shift = overlap
    if need_shift > 0.0:
        for obj in lower_objs:
            bne._move_obj(obj, 0.0, need_shift)
            _refresh_layout(obj)


def _rect_brep(plane, u0, u1, v0, v1):
    rec = rg.Rectangle3d(plane, rg.Interval(float(u0), float(u1)), rg.Interval(float(v0), float(v1)))
    breps = rg.Brep.CreatePlanarBreps(rec.ToNurbsCurve(), 1e-4)
    return breps[0] if breps else None


def _box_brep(x0, x1, y0, y1, z0, z1):
    box = rg.Box(
        rg.Plane.WorldXY,
        rg.Interval(float(x0), float(x1)),
        rg.Interval(float(y0), float(y1)),
        rg.Interval(float(z0), float(z1)),
    )
    return box.ToBrep()


def _make_yz_probe_mesh(x_val=1.5, nu=24, nv=24):
    """Build a real 24x24 Rhino Mesh on the YZ plane at X = x_val covering [0, 3] x [0, 3]."""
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


def _make_room_wall_breps():
    """Build real Rhino Breps for the 5 intact room walls and the ceiling with 2 cutouts."""
    xy0 = rg.Plane.WorldXY
    xy3 = rg.Plane(rg.Point3d(0.0, 0.0, 3.0), rg.Vector3d.XAxis, rg.Vector3d.YAxis)
    yz0 = rg.Plane(rg.Point3d(0.0, 0.0, 0.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis)
    yz3 = rg.Plane(rg.Point3d(3.0, 0.0, 0.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis)
    xz0 = rg.Plane(rg.Point3d(0.0, 0.0, 0.0), rg.Vector3d.XAxis, rg.Vector3d.ZAxis)
    xz3 = rg.Plane(rg.Point3d(0.0, 3.0, 0.0), rg.Vector3d.XAxis, rg.Vector3d.ZAxis)

    floor_b = _rect_brep(xy0, 0.0, 3.0, 0.0, 3.0)
    west_b = _rect_brep(yz0, 0.0, 3.0, 0.0, 3.0)
    east_b = _rect_brep(yz3, 0.0, 3.0, 0.0, 3.0)
    north_b = _rect_brep(xz3, 0.0, 3.0, 0.0, 3.0)
    south_b = _rect_brep(xz0, 0.0, 3.0, 0.0, 3.0)

    outer_crv = rg.Rectangle3d(xy3, rg.Interval(0.0, 3.0), rg.Interval(0.0, 3.0)).ToNurbsCurve()
    in_crv = rg.Rectangle3d(xy3, rg.Interval(1.5, 2.1), rg.Interval(0.3, 0.9)).ToNurbsCurve()
    out_crv = rg.Rectangle3d(xy3, rg.Interval(1.5, 2.1), rg.Interval(1.8, 2.4)).ToNurbsCurve()
    ceil_breps = rg.Brep.CreatePlanarBreps([outer_crv, in_crv, out_crv], 1e-4)
    ceil_b = ceil_breps[0] if ceil_breps else _rect_brep(xy3, 0.0, 3.0, 0.0, 3.0)

    in_b = _rect_brep(xy3, 1.5, 2.1, 0.3, 0.9)
    out_b = _rect_brep(xy3, 1.5, 2.1, 1.8, 2.4)
    cube_b = _box_brep(1.05, 1.95, 1.05, 1.95, 1.05, 1.95)
    return [floor_b, west_b, east_b, north_b, south_b, ceil_b], in_b, out_b, cube_b


def _make_real_sdk_objects():
    """Create real Butterfly Room, Faces, Model, and ProbeResult for clean downstream capsules."""
    from ladybug_geometry.geometry3d.face import Face3D
    from ladybug_geometry.geometry3d.mesh import Mesh3D
    from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
    from ladybug_geometry.geometry3d.polyface import Polyface3D

    from butterfly.boundarycondition import PressureOutletBC, VelocityInletBC, WallBC
    from butterfly.face import Face
    from butterfly.model import Model
    from butterfly.result import ProbeResult
    from butterfly.room import Room

    room_env = Room.from_polyface3d(
        identifier="room_env",
        polyface=Polyface3D.from_box(3.0, 3.0, 3.0),
        boundary_condition=WallBC(no_slip=True),
        display_name="room_env",
    )

    in_pts = [Point3D(1.5, 0.3, 3.0), Point3D(2.1, 0.3, 3.0), Point3D(2.1, 0.9, 3.0), Point3D(1.5, 0.9, 3.0)]
    out_pts = [Point3D(1.5, 1.8, 3.0), Point3D(2.1, 1.8, 3.0), Point3D(2.1, 2.4, 3.0), Point3D(1.5, 2.4, 3.0)]
    f_wall = Face(
        "wall_0",
        Face3D([Point3D(0, 0, 0), Point3D(3, 0, 0), Point3D(3, 3, 0), Point3D(0, 3, 0)]),
        boundary_condition=WallBC(no_slip=True, temperature_k=295.15),
        refinement_level=(1, 2),
    )
    f_in = Face(
        "inlet",
        Face3D(in_pts),
        boundary_condition=VelocityInletBC(Vector3D(0, 0, -0.5), temperature_k=283.15, co2_ppm=400.0),
        surface_type="Inlet",
        refinement_level=(2, 3),
    )
    f_out = Face(
        "outlet",
        Face3D(out_pts),
        boundary_condition=PressureOutletBC(gauge_pressure=0.0, temperature_k=295.15),
        surface_type="Outlet",
        refinement_level=(2, 3),
    )
    cube_pf = Polyface3D.from_box(0.9, 0.9, 0.9).move(Vector3D(1.05, 1.05, 1.05))
    f_body = Face(
        "body",
        Mesh3D.from_face_vertices([f.vertices for f in cube_pf.faces]),
        boundary_condition=WallBC(no_slip=True, temperature_k=305.0),
        surface_type="Building",
        refinement_level=(2, 3),
    )
    faces = [f_wall, f_in, f_out, f_body]
    model = Model("bf_01b_simple_mech_vent_steadystate", faces=faces, study_type="indoor")

    pts = [Point3D(1.5, y, z) for z in (0.5, 2.5) for y in (0.5, 1.5, 2.5)]
    sample_res = ProbeResult(
        "cf_slice",
        pts,
        {
            "CO2": [0.0006077] * len(pts),
            "T": [293.15] * len(pts),
            "U": [[0.0, 0.05, -0.15]] * len(pts),
        },
    )
    return room_env, faces, model, sample_res


def build_carbonfly_01b_snippets(output_dir):
    """Generate 5 port-aligned, zero-warning Grasshopper snippets for carbonfly-01b."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    wall_breps, in_brep, out_brep, cube_brep = _make_room_wall_breps()
    probe_mesh = _make_yz_probe_mesh(x_val=1.5, nu=24, nv=24)
    room_env, sdk_faces, sdk_model, sample_res = _make_real_sdk_objects()

    # ------------------------------------------------------------------
    # Snippet 1: Room Envelope -> BF Room, Ceiling Cutouts (Inlet/Outlet) & Heated Cube
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()

    # Top lane: Domain Box (0..3)^3 -> BF Room ("room_env")
    env_box = s1.comp("Domain Box", 460.0, 70.0, nick="Room Envelope", preview=False)
    s1.stack_inputs_aligned(env_box, [
        ("X", s1.compact_panel("0 To 3.0", width=70)),
        ("Y", s1.compact_panel("0 To 3.0", width=70)),
        ("Z", s1.compact_panel("0 To 3.0", width=70)),
    ], gap_x=44.0, min_gap_y=2.0)

    rm_env = s1.comp("BF Room", 0, 0, nick="Mesh Envelope")
    s1.align_right_of_port(rm_env, env_box, src_out="B", dst_port="_geo", gap_x=170.0)
    s1.wire(env_box, rm_env, "_geo", "B")
    p_rname = s1.compact_panel("room_env", width=76)
    s1.align_left_of_port(p_rname, rm_env, "_name_", gap_x=42.0)
    s1.wire(p_rname, rm_env, "_name_")

    # Heated Cube Domain Box positioned cleanly right of BF Room on the top lane
    cube_box = s1.comp("Domain Box", 0, 0, nick="Heated Cube", preview=False)
    rm_b = _refresh_layout(rm_env)
    bne._place_top_left(cube_box, float(rm_b.Right) + 185.0, float(rm_b.Top) + 12.0)
    s1.stack_inputs_aligned(cube_box, [
        ("X", s1.compact_panel("1.05 To 1.95", width=88)),
        ("Y", s1.compact_panel("1.05 To 1.95", width=88)),
        ("Z", s1.compact_panel("1.05 To 1.95", width=88)),
    ], gap_x=40.0, min_gap_y=2.0)

    top_objs = [env_box, rm_env, p_rname, cube_box]
    for c in (env_box, cube_box):
        for p in c.Params.Input:
            if p.Sources.Count > 0:
                top_objs.append(p.Sources[0])
    _, _, _, top_bot = _group_bounds(top_objs)

    # Bottom lane: Ceiling Cutout (XY Plane 0,0,3.0 -> 3 Rectangles -> Merge -> Ceiling + Inlet/Outlet)
    ceil_y = top_bot + 54.0
    r_out = s1.comp("Rectangle", 500.0, ceil_y, nick="Outer Rect", preview=False)
    pln_c = s1.comp("XY Plane", 0, 0, nick="Ceiling XY", preview=False)
    p_cx = s1.compact_panel("0 To 3.0", width=70)
    p_cy = s1.compact_panel("0 To 3.0", width=70)
    s1.stack_inputs_aligned(r_out, [
        ("P", pln_c, "P"),
        ("X", p_cx),
        ("Y", p_cy),
    ], gap_x=46.0, min_gap_y=2.0)
    bne._move_obj(pln_c, -86.0, 0.0)
    _refresh_layout(pln_c)
    p_corg = s1.compact_panel("0,0,3.0", width=66)
    s1.align_left_of_port(p_corg, pln_c, "O", gap_x=40.0)
    s1.wire(p_corg, pln_c, "O")

    r_out_grp = [r_out, pln_c, p_cx, p_cy, p_corg]
    _, _, _, r_out_bot = _group_bounds(r_out_grp)

    r_in = s1.comp("Rectangle", 500.0, r_out_bot + 86.0, nick="Inlet Patch Rect", preview=False)
    s1.wire(pln_c, r_in, "P", "P", faint=True)
    p_inx = s1.compact_panel("1.5 To 2.1", width=76)
    p_iny = s1.compact_panel("0.3 To 0.9", width=76)
    s1.stack_inputs_aligned(r_in, [("X", p_inx), ("Y", p_iny)], gap_x=46.0, min_gap_y=2.0)

    r_in_grp = [r_in, p_inx, p_iny]
    _, _, _, r_in_bot = _group_bounds(r_in_grp)

    r_ex = s1.comp("Rectangle", 500.0, r_in_bot + 86.0, nick="Outlet Patch Rect", preview=False)
    s1.wire(pln_c, r_ex, "P", "P", faint=True)
    p_exx = s1.compact_panel("1.5 To 2.1", width=76)
    p_exy = s1.compact_panel("1.8 To 2.4", width=76)
    s1.stack_inputs_aligned(r_ex, [("X", p_exx), ("Y", p_exy)], gap_x=46.0, min_gap_y=2.0)

    # Downstream: Merge(Outer+Holes) -> Boundary Surfaces(Ceiling Cutout), plus Inlet Patch & Outlet Patch
    cm = s1.merge_comp(740.0, float(_refresh_layout(r_out).Top), 3, nick="Outer+Holes")
    s1.wire(r_out, cm, 0, "R")
    s1.wire(r_in, cm, 1, "R")
    s1.wire(r_ex, cm, 2, "R")

    s_ceil = s1.comp("Boundary Surfaces", 0, 0, nick="Ceiling (Cutout)", preview=False)
    s1.align_right_of_port(s_ceil, cm, src_out="R", dst_port="E", gap_x=72.0)
    s1.wire(cm, s_ceil, "E", "R")

    s_in = s1.comp("Boundary Surfaces", 0, 0, nick="Inlet Patch", preview=False)
    s1.align_right_of_port(s_in, r_in, src_out="R", dst_port="E", gap_x=290.0)
    s1.wire(r_in, s_in, "E", "R")

    s_ex = s1.comp("Boundary Surfaces", 0, 0, nick="Outlet Patch", preview=False)
    s1.align_right_of_port(s_ex, r_ex, src_out="R", dst_port="E", gap_x=290.0)
    s1.wire(r_ex, s_ex, "E", "R")

    bot_objs = r_out_grp + r_in_grp + [r_ex, p_exx, p_exy, cm, s_ceil, s_in, s_ex]
    _clear_band_below(s1, bot_objs, excluded_objs=(), pad_x=24.0, pad_y=36.0)
    _assert_snippet_no_overlap(s1, "gh_snippet_01_room_cutout_cube.png")
    outputs["gh_snippet_01_room_cutout_cube.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_room_cutout_cube.png", zoom=1.22, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 2: Four Boundary Condition & BF Face Lanes -> Merge (All Faces)
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()

    # Lane 0: wall (6 walls, WallBC 22 C, refine 1..2)
    f_wall = s2.comp("BF Face", 960.0, 70.0, nick="wall")
    cap_walls = s2.named_data("Room Walls (6)", wall_breps)
    p_wn = s2.compact_panel("wall", width=52)
    bc_wall = s2.comp("BF Wall", 0, 0, nick="Wall 22C")
    p_wr1 = s2.compact_panel("1", width=36)
    p_wr2 = s2.compact_panel("2", width=36)
    s2.stack_inputs_aligned(f_wall, [
        ("_geo", cap_walls),
        ("_name_", p_wn),
        ("_bc_", bc_wall, "bc"),
        ("_refine_min_", p_wr1),
        ("_refine_max_", p_wr2),
    ], gap_x=54.0, min_gap_y=4.0)
    bne._move_obj(bc_wall, -120.0, 0.0)
    _refresh_layout(bc_wall)
    sl_wt = s2.slider("Wall T (C)", 22.0, 15.0, 30.0, 1, 0, 0)
    s2.align_left_of_port(sl_wt, bc_wall, "temperature_c_", gap_x=44.0)
    s2.wire(sl_wt, bc_wall, "temperature_c_")

    l0 = [f_wall, cap_walls, p_wn, bc_wall, sl_wt, p_wr1, p_wr2]
    _, _, _, l0_bot = _group_bounds(l0)

    # Lane 1: inlet (supply, (0,0,-0.5) m/s, 10 C, 400 ppm, refine 2..3)
    f_in = s2.comp("BF Face", 960.0, l0_bot + 72.0, nick="inlet")
    cap_in = s2.named_data("Inlet Patch", in_brep)
    p_in_n = s2.compact_panel("inlet", width=52)
    p_in_t = s2.compact_panel("Inlet", width=52)
    bc_in = s2.comp("BF HVAC Inlet", 0, 0, nick="Supply BC")
    p_ir1 = s2.compact_panel("2", width=36)
    p_ir2 = s2.compact_panel("3", width=36)
    s2.stack_inputs_aligned(f_in, [
        ("_geo", cap_in),
        ("_name_", p_in_n),
        ("_type_", p_in_t),
        ("_bc_", bc_in, "bc"),
        ("_refine_min_", p_ir1),
        ("_refine_max_", p_ir2),
    ], gap_x=54.0, min_gap_y=4.0)
    bne._move_obj(bc_in, -120.0, 0.0)
    _refresh_layout(bc_in)

    p_role_s = s2.compact_panel("supply", width=58)
    vec_z = s2.comp("Unit Z", 0, 0, nick="Supply U")
    sl_st = s2.slider("Supply T (C)", 10.0, 5.0, 26.0, 1, 0, 0)
    p_co2 = s2.compact_panel("400", width=46)
    s2.stack_inputs_aligned(bc_in, [
        ("_role_", p_role_s),
        ("_velocity_", vec_z, "V"),
        ("_supply_temp_c_", sl_st),
        ("co2_ppm_", p_co2),
    ], gap_x=48.0, min_gap_y=8.0)
    bne._move_obj(vec_z, -160.0, 0.0)
    _refresh_layout(vec_z)
    sl_u = s2.slider("U_in (m/s)", -0.5, -2.0, -0.05, 2, 0, 0)
    s2.align_left_of_port(sl_u, vec_z, "F", gap_x=42.0)
    s2.wire(sl_u, vec_z, "F")

    l1 = [f_in, cap_in, p_in_n, p_in_t, bc_in, p_ir1, p_ir2, p_role_s, vec_z, sl_u, sl_st, p_co2]
    _, l1_top, _, _ = _group_bounds(l1)
    if l1_top < l0_bot + 34.0:
        _shift_group(l1, 0.0, (l0_bot + 34.0) - l1_top)
    _, _, _, l1_bot = _group_bounds(l1)

    # Lane 2: outlet (return, refine 2..3)
    f_out = s2.comp("BF Face", 960.0, l1_bot + 64.0, nick="outlet")
    cap_out = s2.named_data("Outlet Patch", out_brep)
    p_on = s2.compact_panel("outlet", width=56)
    p_ot = s2.compact_panel("Outlet", width=56)
    bc_out = s2.comp("BF HVAC Inlet", 0, 0, nick="Return BC")
    p_or1 = s2.compact_panel("2", width=36)
    p_or2 = s2.compact_panel("3", width=36)
    s2.stack_inputs_aligned(f_out, [
        ("_geo", cap_out),
        ("_name_", p_on),
        ("_type_", p_ot),
        ("_bc_", bc_out, "bc"),
        ("_refine_min_", p_or1),
        ("_refine_max_", p_or2),
    ], gap_x=54.0, min_gap_y=4.0)
    bne._move_obj(bc_out, -120.0, 0.0)
    _refresh_layout(bc_out)
    p_role_r = s2.compact_panel("return", width=56)
    s2.align_left_of_port(p_role_r, bc_out, "_role_", gap_x=44.0)
    s2.wire(p_role_r, bc_out, "_role_")

    l2 = [f_out, cap_out, p_on, p_ot, bc_out, p_or1, p_or2, p_role_r]
    _, l2_top, _, _ = _group_bounds(l2)
    if l2_top < l1_bot + 34.0:
        _shift_group(l2, 0.0, (l1_bot + 34.0) - l2_top)
    _, _, _, l2_bot = _group_bounds(l2)

    # Lane 3: body (Heated Cube, 31.85 C, refine 2..3, Single Patch = True)
    f_body = s2.comp("BF Face", 960.0, l2_bot + 64.0, nick="body")
    cap_body = s2.named_data("Heated Cube", cube_brep)
    p_bn = s2.compact_panel("body", width=52)
    bc_body = s2.comp("BF Wall", 0, 0, nick="Body 31.85C")
    p_br1 = s2.compact_panel("2", width=36)
    p_br2 = s2.compact_panel("3", width=36)
    t_single = s2.toggle("Single Patch", True, 0, 0)
    s2.stack_inputs_aligned(f_body, [
        ("_geo", cap_body),
        ("_name_", p_bn),
        ("_bc_", bc_body, "bc"),
        ("_refine_min_", p_br1),
        ("_refine_max_", p_br2),
        ("_as_mesh_", t_single),
    ], gap_x=54.0, min_gap_y=4.0)
    bne._move_obj(bc_body, -120.0, 0.0)
    _refresh_layout(bc_body)
    sl_bt = s2.slider("Body T (C)", 31.85, 25.0, 45.0, 2, 0, 0)
    s2.align_left_of_port(sl_bt, bc_body, "temperature_c_", gap_x=44.0)
    s2.wire(sl_bt, bc_body, "temperature_c_")

    l3 = [f_body, cap_body, p_bn, bc_body, sl_bt, p_br1, p_br2, t_single]
    _, l3_top, _, _ = _group_bounds(l3)
    if l3_top < l2_bot + 34.0:
        _shift_group(l3, 0.0, (l2_bot + 34.0) - l3_top)

    # Rightmost Merge collecting all 4 BF Face lanes
    fw_b = _refresh_layout(f_wall)
    fb_b = _refresh_layout(f_body)
    mid_y = 0.5 * (float(fw_b.Top) + float(fb_b.Bottom))
    all_faces = s2.merge_comp(float(fw_b.Right) + 120.0, mid_y - 36.0, 4, nick="All Faces")
    s2.wire(f_wall, all_faces, 0, "faces")
    s2.wire(f_in, all_faces, 1, "faces")
    s2.wire(f_out, all_faces, 2, "faces")
    s2.wire(f_body, all_faces, 3, "faces")

    _assert_snippet_no_overlap(s2, "gh_snippet_02_hvac_and_faces.png")
    outputs["gh_snippet_02_hvac_and_faces.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_hvac_and_faces.png", zoom=1.18, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: BF Auto Mesh -> BF SnappyHexMesh Settings -> BF Model
    #            -> BF Carbonfly Properties (Steady 2000) & BF Visualize by BC
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()

    am = s3.comp("BF Auto Mesh", 520.0, 140.0)
    cap_env = s3.named_data("Mesh Envelope", room_env)
    p_cs = s3.compact_panel("0.25", width=50)
    loc_pt = s3.comp("Construct Point", 0, 0, nick="Inside Point", preview=False)
    s3.stack_inputs_aligned(am, [
        ("_domain", cap_env),
        ("cell_size_", p_cs),
        ("loc_in_mesh_", loc_pt, "Pt"),
    ], gap_x=52.0, min_gap_y=8.0)
    bne._move_obj(loc_pt, -46.0, 14.0)
    _refresh_layout(loc_pt)
    s3.stack_inputs_aligned(loc_pt, [
        ("X", s3.compact_panel("0.597", width=54)),
        ("Y", s3.compact_panel("1.5", width=44)),
        ("Z", s3.compact_panel("1.5", width=44)),
    ], gap_x=38.0, min_gap_y=2.0)

    snappy = s3.comp("BF SnappyHexMesh Settings", 0, 0)
    s3.align_right_of_port(snappy, am, src_out="block_mesh", dst_port="block_mesh_", gap_x=130.0)
    s3.wire(am, snappy, "block_mesh_", "block_mesh")
    s3.wire(am, snappy, "loc_in_mesh_", "loc_in_mesh")
    p_np = s3.compact_panel("4", width=36)
    s3.align_left_of_port(p_np, snappy, "_n_procs_", gap_x=42.0)
    s3.wire(p_np, snappy, "_n_procs_")

    mdl = s3.comp("BF Model", 0, 0)
    s3.align_right_of_port(mdl, snappy, src_out="mesh_settings", dst_port="mesh_settings_", gap_x=220.0)
    s3.wire(snappy, mdl, "mesh_settings_", "mesh_settings")
    cap_faces = s3.named_data("All Faces", sdk_faces)
    s3.align_left_of_port(cap_faces, mdl, "faces_", gap_x=46.0)
    s3.wire(cap_faces, mdl, "faces_")
    s3.flatten(mdl, "faces_")
    p_st = s3.compact_panel("indoor", width=62)
    p_mn = s3.compact_panel("01b_simple_mech_vent_steadystate", width=215)
    s3.stack_inputs_aligned(mdl, [
        ("_study_type_", p_st),
        ("_name_", p_mn),
    ], gap_x=44.0, min_gap_y=3.0)
    # Shift mdl right if p_mn overlaps snappy
    sn_r = float(_refresh_layout(snappy).Right)
    pmn_l = float(_refresh_layout(p_mn).Left)
    if pmn_l < sn_r + 28.0:
        shift_x = (sn_r + 28.0) - pmn_l
        _shift_group([mdl, cap_faces, p_st, p_mn], shift_x, 0.0)

    cf_props = s3.comp("BF Carbonfly Properties", 0, 0)
    s3.align_right_of_port(cf_props, mdl, src_out="model", dst_port="_model", gap_x=265.0)
    s3.wire(mdl, cf_props, "_model", "model")

    p_mode = s3.compact_panel("steady", width=60)
    p_co2_a = s3.compact_panel("1000", width=52)
    p_t_a = s3.compact_panel("26.85", width=54)
    t_rad = s3.toggle("P1 Radiation", True, 0, 0)
    p_turb = s3.compact_panel("RNGkEpsilon", width=94)
    sl_end = s3.slider("End Time", 2000, 10, 5000, 0, 0, 0)
    p_dt = s3.compact_panel("1.0", width=44)
    p_wi = s3.compact_panel("100", width=46)
    cf_inputs = s3.stack_inputs_aligned(cf_props, [
        ("_sim_mode_", p_mode),
        ("_amb_co2_ppm_", p_co2_a),
        ("_amb_temp_c_", p_t_a),
        ("_radiation_", t_rad),
        ("_turbulence_", p_turb),
        ("_end_time_", sl_end),
        ("_delta_t_", p_dt),
        ("_write_int_", p_wi),
    ], gap_x=48.0, min_gap_y=2.0)

    # Ensure none of cf_inputs touch mdl
    mdl_r = float(_refresh_layout(mdl).Right)
    cf_in_l = min(float(_refresh_layout(o).Left) for o in cf_inputs)
    if cf_in_l < mdl_r + 30.0:
        _shift_group([cf_props] + cf_inputs, (mdl_r + 30.0) - cf_in_l, 0.0)

    # BF Visualize by BC cleanly below BF Carbonfly Properties
    cf_b = _refresh_layout(cf_props)
    _, _, _, cf_grp_bot = _group_bounds([cf_props] + cf_inputs)
    viz_bc = s3.comp("BF Visualize by BC", 0.0, 0.0)
    bne._place_top_left(viz_bc, float(cf_b.Left), cf_grp_bot + 46.0)
    s3.wire(mdl, viz_bc, "_bf_objs", "model", faint=True)

    _assert_snippet_no_overlap(s3, "gh_snippet_03_mesh_model_steady_cf.png")
    outputs["gh_snippet_03_mesh_model_steady_cf.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_mesh_model_steady_cf.png", zoom=1.18, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: BF Validate Model, BF Run Carbonfly, BF Check Mesh & BF Load Mesh
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()

    val = s4.comp("BF Validate Model", 460.0, 60.0)
    cap_m1 = s4.named_data("CF Model", sdk_model)
    t_val = s4.toggle("Validate", True, 0, 0)
    s4.stack_inputs_aligned(val, [
        ("_model", cap_m1),
        ("_validate", t_val),
    ], gap_x=52.0, min_gap_y=8.0)

    val_grp = [val, cap_m1, t_val]
    _, _, _, val_bot = _group_bounds(val_grp)

    run_cf = s4.comp("BF Run Carbonfly", 460.0, val_bot + 62.0)
    cap_m2 = s4.named_data("CF Model", sdk_model)
    t_mesh = s4.toggle("Run Mesh", True, 0, 0)
    t_stage = s4.toggle("Stage ext4", True, 0, 0)
    t_write = s4.toggle("Write Case", False, 0, 0)
    t_run = s4.toggle("Run Solver", False, 0, 0)
    s4.stack_inputs_aligned(run_cf, [
        ("_model", cap_m2),
        ("_run_mesh_", t_mesh),
        ("_stage_", t_stage),
        ("_write", t_write),
        ("run_", t_run),
    ], gap_x=52.0, min_gap_y=5.0)

    run_grp = [run_cf, cap_m2, t_mesh, t_stage, t_write, t_run]
    _, run_top, _, _ = _group_bounds(run_grp)
    if run_top < val_bot + 38.0:
        _shift_group(run_grp, 0.0, (val_bot + 38.0) - run_top)

    # Downstream QA lane cleanly right of BF Run Carbonfly: BF Check Mesh (upper) & BF Load Mesh (lower)
    chk = s4.comp("BF Check Mesh", 0, 0)
    s4.align_right_of_port(chk, run_cf, src_out="case_dir", dst_port="_case_dir", gap_x=170.0, y_offset=-45.0)
    s4.wire(run_cf, chk, "_case_dir", "case_dir")
    t_chk = s4.toggle("Check Mesh", False, 0, 0)
    s4.align_left_of_port(t_chk, chk, "_run", gap_x=44.0)
    s4.wire(t_chk, chk, "_run")

    chk_grp = [chk, t_chk]
    _, _, _, chk_bot = _group_bounds(chk_grp)

    ld_msh = s4.comp("BF Load Mesh", float(_refresh_layout(chk).Left), chk_bot + 54.0)
    s4.wire(run_cf, ld_msh, "_case_dir", "case_dir", faint=True)
    t_ld = s4.toggle("Load Mesh", False, 0, 0)
    s4.align_left_of_port(t_ld, ld_msh, "_load", gap_x=44.0)
    s4.wire(t_ld, ld_msh, "_load")

    ld_grp = [ld_msh, t_ld]
    _, ld_top, _, _ = _group_bounds(ld_grp)
    if ld_top < chk_bot + 36.0:
        _shift_group(ld_grp, 0.0, (chk_bot + 36.0) - ld_top)

    # Ensure toggles left of chk / ld_msh never touch run_cf
    rcf_r = float(_refresh_layout(run_cf).Right)
    qa_l = min(float(_refresh_layout(t_chk).Left), float(_refresh_layout(t_ld).Left))
    if qa_l < rcf_r + 36.0:
        _shift_group([chk, t_chk, ld_msh, t_ld], (rcf_r + 36.0) - qa_l, 0.0)

    _assert_snippet_no_overlap(s4, "gh_snippet_04_validate_and_run_cf.png")
    outputs["gh_snippet_04_validate_and_run_cf.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_validate_and_run_cf.png", zoom=1.25, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: Steady-State BF Post Probe Grid -> BF Run PostProcess
    #            -> BF Load Probe Result + BF Carbonfly IAQ Comfort
    #            -> Stream Filter -> LB Preview VisualizationSet
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    ppg = s5.comp("BF Post Probe Grid", 420.0, 140.0)
    mesh_cap = s5.named_mesh("YZ Probe Mesh (24x24)", probe_mesh)
    p_pname = s5.compact_panel("cf_slice", width=68)
    p_fields = s5.panel("CO2\nT\nU", 0, 0, width=54, height=58)
    s5.stack_inputs_aligned(ppg, [
        ("_geo", mesh_cap),
        ("_name_", p_pname),
        ("_fields_", p_fields),
    ], gap_x=48.0, min_gap_y=6.0)

    rpp = s5.comp("BF Run PostProcess", 0, 0)
    s5.align_right_of_port(rpp, ppg, src_out="probe_cloud", dst_port="samplers_", gap_x=155.0)
    s5.wire(ppg, rpp, "samplers_", "probe_cloud")
    cap_sol = s5.named_data("solution", "01b_solution")
    s5.align_left_of_port(cap_sol, rpp, "_case_dir", gap_x=48.0)
    s5.wire(cap_sol, rpp, "_case_dir")
    t_post = s5.toggle("Run Post", False, 0, 0)
    s5.align_left_of_port(t_post, rpp, "_run", gap_x=48.0)
    s5.wire(t_post, rpp, "_run")

    # Ensure cap_sol and t_post clear ppg horizontally/vertically
    ppg_r = float(_refresh_layout(ppg).Right)
    rpp_ctrl_l = min(float(_refresh_layout(cap_sol).Left), float(_refresh_layout(t_post).Left))
    if rpp_ctrl_l < ppg_r + 28.0:
        _shift_group([rpp, cap_sol, t_post], (ppg_r + 28.0) - rpp_ctrl_l, 0.0)

    # Branch A (upper): BF Load Probe Result
    lpr = s5.comp("BF Load Probe Result", 0, 0)
    s5.align_right_of_port(lpr, rpp, src_out="result_json", dst_port="_probe_result", gap_x=245.0, y_offset=-65.0)
    s5.wire(rpp, lpr, "_probe_result", "result_json")

    fld_vl = s5.value_list(
        "CFD Field",
        [("CO2 (mass frac)", '"CO2"'), ("Air Temp (C)", '"T_C"'), ("Velocity (U)", '"U"')],
        0, 0, 0,
    )
    sl_arr = s5.slider("Arrow Scale", 0.0, 0.0, 1.0, 2, 0, 0)
    p_cm = s5.compact_panel("1", width=36)
    lpr_inputs = s5.stack_inputs_aligned(lpr, [
        ("_field_", fld_vl),
        ("vector_scale_", sl_arr),
        ("color_mode_", p_cm),
    ], gap_x=48.0, min_gap_y=4.0)

    rpp_r = float(_refresh_layout(rpp).Right)
    lpr_in_l = min(float(_refresh_layout(o).Left) for o in lpr_inputs)
    if lpr_in_l < rpp_r + 36.0:
        _shift_group([lpr] + lpr_inputs, (rpp_r + 36.0) - lpr_in_l, 0.0)

    _, _, _, lpr_bot = _group_bounds([lpr] + lpr_inputs)

    # Branch B (lower): BF Carbonfly IAQ Comfort (7-standard IAQ + Gagge two-node)
    iaq = s5.comp("BF Carbonfly IAQ Comfort", float(_refresh_layout(lpr).Left), lpr_bot + 64.0, nick="IAQ & Gagge")
    s5.wire(rpp, iaq, "_probe_result", "result_json", faint=True)
    iaq_vl = s5.value_list("IAQ Standard", _IAQ_STD_ITEMS, 0, 0, 0)
    p_out_co2 = s5.compact_panel("400", width=46)
    p_rh = s5.compact_panel("50.0", width=48)
    p_met = s5.compact_panel("1.2", width=44)
    p_clo = s5.compact_panel("0.5", width=44)
    p_pos = s5.compact_panel("sitting", width=62)
    p_unit = s5.compact_panel("mass_fraction", width=102)
    iaq_inputs = s5.stack_inputs_aligned(iaq, [
        ("_iaq_std_", iaq_vl),
        ("_outdoor_co2_", p_out_co2),
        ("_rh_", p_rh),
        ("_met_", p_met),
        ("_clo_", p_clo),
        ("_position_", p_pos),
        ("co2_unit_", p_unit),
    ], gap_x=48.0, min_gap_y=2.0)

    iaq_grp = [iaq] + iaq_inputs
    _, iaq_top, _, _ = _group_bounds(iaq_grp)
    if iaq_top < lpr_bot + 38.0:
        _shift_group(iaq_grp, 0.0, (lpr_bot + 38.0) - iaq_top)

    # Shared Ladybug Color Range -> Legend Parameters cleanly below ppg/rpp on the left
    _, _, _, left_bot = _group_bounds([ppg, mesh_cap, p_pname, p_fields, rpp, cap_sol, t_post])
    cr = s5.comp("LB Color Range", float(_refresh_layout(ppg).Left) + 30.0, left_bot + 72.0)
    p_idx = s5.compact_panel("0", width=36)
    s5.align_left_of_port(p_idx, cr, "_index_", gap_x=38.0)
    s5.wire(p_idx, cr, "_index_")

    lp = s5.comp("LB Legend Parameters", 0, 0)
    s5.align_right_of_port(lp, cr, src_out="colors", dst_port="colors_", gap_x=64.0)
    s5.wire(cr, lp, "colors_", "colors")
    _, leg_top, _, _ = _group_bounds([cr, p_idx, lp])
    if leg_top < left_bot + 42.0:
        _shift_group([cr, p_idx, lp], 0.0, (left_bot + 42.0) - leg_top)
    s5.wire(lp, lpr, "legend_par_", "leg_par", faint=True)
    s5.wire(lp, iaq, "legend_par_", "leg_par", faint=True)

    # Rightmost: Stream Filter (0: Model BCs, 1: CFD Slice, 2: Carbonfly IAQ / Gagge) -> LB Preview
    lpr_b = _refresh_layout(lpr)
    iaq_b = _refresh_layout(iaq)
    sf_x = max(float(lpr_b.Right), float(iaq_b.Right)) + 230.0
    sf_y = 0.5 * (float(lpr_b.Top) + float(iaq_b.Bottom)) - 42.0
    sf = s5.stream_filter(sf_x, sf_y, n_streams=3, nick="Layer")

    layer_vl = s5.value_list(
        "Preview Layer",
        [
            ("0: Model BCs", "0"),
            ("1: CFD Slice (CO2/T/U)", "1"),
            ("2: Carbonfly IAQ / Gagge", "2"),
        ],
        2, 0, 0,
    )
    cap_bc = s5.named_data("Model BCs", "viz_bc_set")
    s5.stack_inputs_aligned(sf, [
        ("G", layer_vl),
        ("0", cap_bc),
    ], gap_x=46.0, min_gap_y=8.0)
    s5.wire(lpr, sf, "1", "vis_set")
    s5.wire(iaq, sf, "2", "vis_set")

    # Ensure layer_vl & cap_bc clear lpr / iaq horizontally
    mid_right = max(float(lpr_b.Right), float(iaq_b.Right))
    sf_in_l = min(float(_refresh_layout(layer_vl).Left), float(_refresh_layout(cap_bc).Left))
    if sf_in_l < mid_right + 34.0:
        _shift_group([sf, layer_vl, cap_bc], (mid_right + 34.0) - sf_in_l, 0.0)

    pvs = s5.comp("LB Preview VisualizationSet", 0, 0)
    s5.align_right_of_port(pvs, sf, src_out="S", dst_port="_vis_set", gap_x=175.0)
    s5.wire(sf, pvs, "_vis_set", "S")

    ds_vl = s5.value_list(
        "IAQ / Comfort Metric",
        [
            ("CO2 (ppm)", "0"),
            ("SET (C)", "1"),
            ("PMV (Gagge)", "2"),
            ("T_skin (C)", "3"),
            ("T_core (C)", "4"),
        ],
        0, 0, 0,
    )
    s5.align_left_of_port(ds_vl, pvs, "data_set_", gap_x=42.0, y_offset=26.0)
    s5.wire(ds_vl, pvs, "data_set_")

    # Ensure ds_vl clears sf horizontally
    sf_r = float(_refresh_layout(sf).Right)
    dsvl_l = float(_refresh_layout(ds_vl).Left)
    if dsvl_l < sf_r + 28.0:
        _shift_group([pvs, ds_vl], (sf_r + 28.0) - dsvl_l, 0.0)

    # Also ensure lp doesn't touch iaq_inputs horizontally
    iaq_in_l = min(float(_refresh_layout(o).Left) for o in iaq_inputs)
    lp_r = float(_refresh_layout(lp).Right)
    if lp_r > iaq_in_l - 24.0:
        _shift_group([cr, p_idx, lp], (iaq_in_l - 24.0) - lp_r, 0.0)

    _assert_snippet_no_overlap(s5, "gh_snippet_05_steady_post_iaq_preview.png")
    outputs["gh_snippet_05_steady_post_iaq_preview.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_steady_post_iaq_preview.png", zoom=1.15, solve=False
    )

    return outputs
