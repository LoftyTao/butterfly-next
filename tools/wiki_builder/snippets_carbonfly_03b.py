# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for carbonfly-03b.

Targets ``examples/grasshopper/carbonfly/03b_simple_nat_vent_human_lod0_steadystate.gh``
(3.5x3.5x3.0 m naturally ventilated room with a south-wall cutout split into a
lower supply patch ``window_bottom`` [z = 1.1..1.94 m, 0.01 m/s, 12 C, 400 ppm]
and an upper exhaust patch ``window_top`` [z = 1.94..2.30 m, PressureOutlet],
watertight 9-panel + mouth LOD0 seated human manikin via ``BF Carbonfly Manikin``,
4-rank snappyHexMesh, steady-state 5000-iteration OpenFOAM v13
``multicomponentFluid`` + P1 radiation + ``RNGkEpsilon`` solver, decoupled
``BF Run PostProcess`` YZ-plane X = 2.0 m sampling, 7-standard Carbonfly IAQ
classification, Gagge two-node thermal comfort, and Ladybug Tools
``Stream Filter`` visualization).

Reuses ``capture_gh_snippets.SnippetBuilder`` so every snippet has straight
horizontal port-aligned wires, zero bounding-box or Sunglasses overlaps, real
Rhino Brep/Mesh or Butterfly SDK objects on typed ports, no error-printing
report panels, and zero spurious warning badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_carbonfly_03b import build_carbonfly_03b_snippets
    build_carbonfly_03b_snippets("wiki/assets/carbonfly-03b-nat-vent-human-steady")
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


def _make_room_breps_03b():
    """Create real Rhino Breps for the 3.5x3.5x3.0 m room walls and split south window."""
    lx, ly, lz = 3.5, 3.5, 3.0
    xy0 = rg.Plane.WorldXY
    xy_top = rg.Plane(rg.Point3d(0.0, 0.0, lz), rg.Vector3d.XAxis, rg.Vector3d.YAxis)
    yz0 = rg.Plane(rg.Point3d(0.0, 0.0, 0.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis)
    yz_max = rg.Plane(rg.Point3d(lx, 0.0, 0.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis)
    xz0 = rg.Plane(rg.Point3d(0.0, 0.0, 0.0), rg.Vector3d.XAxis, rg.Vector3d.ZAxis)
    xz_max = rg.Plane(rg.Point3d(0.0, ly, 0.0), rg.Vector3d.XAxis, rg.Vector3d.ZAxis)

    floor_b = _make_planar_rect_brep(xy0, 0.0, lx, 0.0, ly)
    west_b = _make_planar_rect_brep(yz0, 0.0, ly, 0.0, lz)
    east_b = _make_planar_rect_brep(yz_max, 0.0, ly, 0.0, lz)
    north_b = _make_planar_rect_brep(xz_max, 0.0, lx, 0.0, lz)
    ceil_b = _make_planar_rect_brep(xy_top, 0.0, lx, 0.0, ly)

    c_outer = rg.Rectangle3d(xz0, rg.Interval(0.0, lx), rg.Interval(0.0, lz)).ToNurbsCurve()
    c_hole = rg.Rectangle3d(xz0, rg.Interval(1.2, 2.6), rg.Interval(1.1, 2.3)).ToNurbsCurve()
    south_breps = rg.Brep.CreatePlanarBreps([c_outer, c_hole], 1e-4)
    south_b = (
        south_breps[0]
        if south_breps and len(south_breps) > 0
        else _make_planar_rect_brep(xz0, 0.0, lx, 0.0, lz)
    )

    win_bot_b = _make_planar_rect_brep(xz0, 1.2, 2.6, 1.1, 1.94)
    win_top_b = _make_planar_rect_brep(xz0, 1.2, 2.6, 1.94, 2.3)
    return [floor_b, west_b, east_b, north_b, ceil_b, south_b], win_bot_b, win_top_b


def _make_real_sdk_objects_03b():
    """Create real Butterfly Room, Faces, Model, and ProbeResult for clean downstream capsules."""
    from ladybug_geometry.geometry3d.face import Face3D
    from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
    from ladybug_geometry.geometry3d.polyface import Polyface3D

    from butterfly.boundarycondition import PressureOutletBC, VelocityInletBC, WallBC
    from butterfly.face import Face
    from butterfly.model import Model
    from butterfly.result import ProbeResult
    from butterfly.room import Room
    from butterfly_grasshopper.carbonflyutil import build_lod0_manikin_faces

    room_env_sdk = Room.from_polyface3d(
        identifier="room_env",
        polyface=Polyface3D.from_box(3.5, 3.5, 3.0),
        boundary_condition=WallBC(no_slip=True),
        display_name="room_env",
    )

    wb_pts = [
        Point3D(1.2, 0.0, 1.10),
        Point3D(2.6, 0.0, 1.10),
        Point3D(2.6, 0.0, 1.94),
        Point3D(1.2, 0.0, 1.94),
    ]
    wt_pts = [
        Point3D(1.2, 0.0, 1.94),
        Point3D(2.6, 0.0, 1.94),
        Point3D(2.6, 0.0, 2.30),
        Point3D(1.2, 0.0, 2.30),
    ]
    f_wall = Face(
        "wall_0",
        Face3D([Point3D(0, 0, 0), Point3D(3.5, 0, 0), Point3D(3.5, 3.5, 0), Point3D(0, 3.5, 0)]),
        boundary_condition=WallBC(no_slip=True, temperature_k=295.15),
        refinement_level=(1, 2),
    )
    f_wb = Face(
        "window_bottom",
        Face3D(wb_pts),
        boundary_condition=VelocityInletBC(
            Vector3D(0.0, 0.01, 0.0),
            temperature_k=285.15,
            co2_ppm=400.0,
        ),
        surface_type="Inlet",
        refinement_level=(2, 3),
    )
    f_wt = Face(
        "window_top",
        Face3D(wt_pts),
        boundary_condition=PressureOutletBC(gauge_pressure=0.0, temperature_k=293.15),
        surface_type="Outlet",
        refinement_level=(2, 3),
    )
    mk = build_lod0_manikin_faces(
        identifier="occupant_1",
        base_point=(2.0, 2.2, 0.2),
        width=0.34,
        height=1.08,
        stv_height=0.17,
        activity="heavy",
        breathing_flow_rate_l_min=7.2,
        mouth_scaling=10.0,
        angle_deg=180.0,
        body_temperature_k=34.7 + 273.15,
        exhale_temperature_k=36.0 + 273.15,
        exhale_co2_ppm=46000.0,
        transient_sinusoidal=False,
        weight_kg=60.0,
    )
    sdk_faces = [f_wall, f_wb, f_wt] + list(mk["faces"])
    sdk_model = Model(
        "bf_03b_simple_nat_vent_human_lod0_steadystate",
        faces=sdk_faces,
        study_type="indoor",
    )

    sample_pts = [Point3D(2.0, y, z) for z in (0.5, 1.5, 2.5) for y in (0.6, 1.75, 2.9)]
    sample_res = ProbeResult(
        "cf_slice",
        sample_pts,
        {
            "CO2": [0.00130] * len(sample_pts),
            "T": [294.15] * len(sample_pts),
            "U": [[0.0, 0.03, 0.04]] * len(sample_pts),
        },
        time_step=5000.0,
    )
    return room_env_sdk, [f_wall], f_wb, f_wt, sdk_faces, sdk_model, sample_res


def build_carbonfly_03b_snippets(output_dir):
    """Generate 5 crisp, port-aligned, zero-warning Grasshopper snippets for carbonfly-03b."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    wall_breps, win_bot_brep, win_top_brep = _make_room_breps_03b()
    (
        room_env_sdk,
        wall_faces_sdk,
        win_bot_face_sdk,
        win_top_face_sdk,
        sdk_faces,
        sdk_model,
        sample_res,
    ) = _make_real_sdk_objects_03b()

    # ------------------------------------------------------------------
    # Snippet 1: Room Envelope (BF Room), South Wall Window Cutout & Two Split Window Patches
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()

    # Band 0 (top): Domain Box [0..3.5]x[0..3.5]x[0..3.0] -> BF Room ("room_env")
    env_box = s1.comp("Domain Box", 460.0, 70.0, nick="Room Envelope", preview=False)
    s1.stack_inputs_aligned(env_box, [
        ("X", s1.compact_panel("0 To 3.5", width=70, height=17)),
        ("Y", s1.compact_panel("0 To 3.5", width=70, height=17)),
        ("Z", s1.compact_panel("0 To 3.0", width=70, height=17)),
    ], gap_x=44.0, min_gap_y=4.0)

    rm_env = s1.comp("BF Room", 0, 0, nick="Mesh Envelope")
    s1.align_right_of_port(rm_env, env_box, src_out="B", dst_port="_geo", gap_x=175.0)
    s1.wire(env_box, rm_env, "_geo", "B")
    p_rm_name = s1.compact_panel("room_env", width=76, height=17)
    s1.align_left_of_port(p_rm_name, rm_env, "_name_", gap_x=44.0)
    s1.wire(p_rm_name, rm_env, "_name_")
    band0_s1 = list(s1.doc.Objects)

    # Band 1: South Wall Cutout (XZ Plane 0,0,0 -> Outer Rect + Window Hole -> Merge -> Boundary Surfaces)
    r_outer = s1.comp("Rectangle", 520.0, 290.0, nick="Outer Rect", preview=False)
    pln_xz = s1.comp("XZ Plane", 0, 0, nick="South XZ", preview=False)
    p_ox = s1.compact_panel("0 To 3.5", width=70, height=17)
    p_oz = s1.compact_panel("0 To 3.0", width=70, height=17)
    s1.stack_inputs_aligned(r_outer, [
        ("P", pln_xz, "P"),
        ("X", p_ox),
        ("Y", p_oz),
    ], gap_x=48.0, min_gap_y=4.0)
    bne._move_obj(pln_xz, -82.0, 0.0)
    _refresh_layout(pln_xz)
    p_org = s1.compact_panel("0,0,0", width=56, height=17)
    s1.align_left_of_port(p_org, pln_xz, "O", gap_x=42.0)
    s1.wire(p_org, pln_xz, "O")
    r_outer_grp = [r_outer, pln_xz, p_ox, p_oz, p_org]
    _, _, _, r_outer_bot = _group_bounds(r_outer_grp)

    r_hole = s1.comp("Rectangle", 520.0, r_outer_bot + 62.0, nick="Window Hole", preview=False)
    s1.wire(pln_xz, r_hole, "P", "P", faint=True)
    p_hx = s1.compact_panel("1.2 To 2.6", width=76, height=17)
    p_hz = s1.compact_panel("1.1 To 2.3", width=76, height=17)
    s1.stack_inputs_aligned(r_hole, [("X", p_hx), ("Y", p_hz)], gap_x=48.0, min_gap_y=4.0)
    r_hole_grp = [r_hole, p_hx, p_hz]
    _shift_below_group(r_hole_grp, r_outer_grp, clearance=34.0)
    _, _, _, r_hole_bot = _group_bounds(r_hole_grp)

    cm_south = s1.merge_comp(770.0, float(_refresh_layout(r_outer).Top) + 28.0, 2, nick="Outer+Hole")
    s1.wire(r_outer, cm_south, 0, "R")
    s1.wire(r_hole, cm_south, 1, "R")

    s_south = s1.comp("Boundary Surfaces", 0, 0, nick="South Wall (Cutout)", preview=False)
    s1.align_right_of_port(s_south, cm_south, src_out="R", dst_port="E", gap_x=74.0)
    s1.wire(cm_south, s_south, "E", "R")

    # Band 2: Two independent split window patches on the same South XZ plane
    r_wb = s1.comp("Rectangle", 520.0, r_hole_bot + 72.0, nick="Win Bottom Rect", preview=False)
    s1.wire(pln_xz, r_wb, "P", "P", faint=True)
    p_wbx = s1.compact_panel("1.2 To 2.6", width=76, height=17)
    p_wbz = s1.compact_panel("1.1 To 1.94", width=80, height=17)
    s1.stack_inputs_aligned(r_wb, [("X", p_wbx), ("Y", p_wbz)], gap_x=48.0, min_gap_y=4.0)
    s_wb = s1.comp("Boundary Surfaces", 0, 0, nick="Window Bottom", preview=False)
    s1.align_right_of_port(s_wb, r_wb, src_out="R", dst_port="E", gap_x=295.0)
    s1.wire(r_wb, s_wb, "E", "R")
    r_wb_grp = [r_wb, p_wbx, p_wbz, s_wb]
    _shift_below_group(r_wb_grp, r_hole_grp + [cm_south, s_south], clearance=38.0)
    _, _, _, r_wb_bot = _group_bounds(r_wb_grp)

    r_wt = s1.comp("Rectangle", 520.0, r_wb_bot + 62.0, nick="Win Top Rect", preview=False)
    s1.wire(pln_xz, r_wt, "P", "P", faint=True)
    p_wtx = s1.compact_panel("1.2 To 2.6", width=76, height=17)
    p_wtz = s1.compact_panel("1.94 To 2.3", width=80, height=17)
    s1.stack_inputs_aligned(r_wt, [("X", p_wtx), ("Y", p_wtz)], gap_x=48.0, min_gap_y=4.0)
    s_wt = s1.comp("Boundary Surfaces", 0, 0, nick="Window Top", preview=False)
    s1.align_right_of_port(s_wt, r_wt, src_out="R", dst_port="E", gap_x=295.0)
    s1.wire(r_wt, s_wt, "E", "R")
    r_wt_grp = [r_wt, p_wtx, p_wtz, s_wt]
    _shift_below_group(r_wt_grp, r_wb_grp, clearance=36.0)

    lower_s1 = [o for o in s1.doc.Objects if o not in band0_s1]
    _shift_below_group(lower_s1, band0_s1, clearance=46.0)

    _assert_snippet_no_overlap(s1, "gh_snippet_01_room_and_split_window.png")
    outputs["gh_snippet_01_room_and_split_window.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_room_and_split_window.png", zoom=1.22, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 2: Wall + Split Window BCs + LOD0 Manikin -> Merge (All Faces)
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()
    face_col_x = 1040.0

    # Lane 0: Room Walls (6) + BF Wall (22.0 C) -> BF Face (wall, refine 1..2)
    f_wall = s2.comp("BF Face", face_col_x, 70.0, nick="wall")
    cap_walls = _named_brep(s2, "Room Walls (6)", wall_breps)
    p_wname = s2.compact_panel("wall", width=52, height=17)
    p_wrmin = s2.compact_panel("1", width=36, height=17)
    p_wrmax = s2.compact_panel("2", width=36, height=17)
    s2.stack_inputs_aligned(f_wall, [
        ("_geo", cap_walls),
        ("_name_", p_wname),
        ("_refine_min_", p_wrmin),
        ("_refine_max_", p_wrmax),
    ], gap_x=54.0, min_gap_y=8.0)

    wall_close_left = min(
        float(_refresh_layout(o).Left) for o in (cap_walls, p_wname, p_wrmin, p_wrmax)
    )
    bc_wall = s2.comp("BF Wall", 0, 0, nick="Wall 22C")
    bc_wall_gap = (float(_refresh_layout(f_wall).Left) - wall_close_left) + 56.0
    s2.align_left_of_port(bc_wall, f_wall, "_bc_", src_out="bc", gap_x=bc_wall_gap)
    s2.wire(bc_wall, f_wall, "_bc_", "bc")
    p_wt_c = s2.compact_panel("22.0", width=48, height=17)
    s2.align_left_of_port(p_wt_c, bc_wall, "temperature_c_", gap_x=44.0)
    s2.wire(p_wt_c, bc_wall, "temperature_c_")
    lane0_s2 = list(s2.doc.Objects)

    # Lane 1: Window Bottom + BF HVAC Inlet (supply, +Y 0.01 m/s, 12.0 C, 400 ppm) -> BF Face (2..3)
    f_wb = s2.comp("BF Face", face_col_x, 340.0, nick="window_bottom")
    cap_wb = _named_brep(s2, "Window Bottom", win_bot_brep)
    p_wbn = s2.compact_panel("window_bottom", width=106, height=17)
    p_wbt = s2.compact_panel("Inlet", width=52, height=17)
    p_wbr1 = s2.compact_panel("2", width=36, height=17)
    p_wbr2 = s2.compact_panel("3", width=36, height=17)
    s2.stack_inputs_aligned(f_wb, [
        ("_geo", cap_wb),
        ("_name_", p_wbn),
        ("_type_", p_wbt),
        ("_refine_min_", p_wbr1),
        ("_refine_max_", p_wbr2),
    ], gap_x=54.0, min_gap_y=8.0)

    wb_close_left = min(
        float(_refresh_layout(o).Left) for o in (cap_wb, p_wbn, p_wbt, p_wbr1, p_wbr2)
    )
    bc_wb = s2.comp("BF HVAC Inlet", 0, 0, nick="Win Bottom BC")
    bc_wb_gap = (float(_refresh_layout(f_wb).Left) - wb_close_left) + 56.0
    s2.align_left_of_port(bc_wb, f_wb, "_bc_", src_out="bc", gap_x=bc_wb_gap)
    s2.wire(bc_wb, f_wb, "_bc_", "bc")

    p_role = s2.compact_panel("supply", width=58, height=17)
    vec_y = s2.comp("Unit Y", 0, 0, nick="Inflow U")
    sl_ot = s2.slider("Outdoor T (C)", 12.0, 0.0, 26.0, 1, 0, 0)
    p_co2 = s2.compact_panel("400", width=46, height=17)
    s2.stack_inputs_aligned(bc_wb, [
        ("_role_", p_role),
        ("_velocity_", vec_y, "V"),
        ("_supply_temp_c_", sl_ot),
        ("co2_ppm_", p_co2),
    ], gap_x=48.0, min_gap_y=8.0)

    # Shift Unit Y left so slider U_win clears Outdoor T (C) cleanly
    sl_ot_l = float(_refresh_layout(sl_ot).Left)
    vec_r = float(_refresh_layout(vec_y).Right)
    if vec_r > sl_ot_l - 34.0:
        bne._move_obj(vec_y, (sl_ot_l - 34.0) - vec_r, 0.0)
        _refresh_layout(vec_y)
    sl_uwin = s2.slider("U_win (m/s)", 0.01, 0.005, 0.5, 3, 0, 0)
    s2.align_left_of_port(sl_uwin, vec_y, "F", gap_x=42.0)
    s2.wire(sl_uwin, vec_y, "F")

    lane1_s2 = [o for o in s2.doc.Objects if o not in lane0_s2]
    _shift_below_group(lane1_s2, lane0_s2, clearance=44.0)

    # Lane 2: Window Top + BF Outlet -> BF Face (window_top, Outlet, 2..3)
    f_wt = s2.comp("BF Face", face_col_x, 700.0, nick="window_top")
    cap_wt = _named_brep(s2, "Window Top", win_top_brep)
    p_wtn = s2.compact_panel("window_top", width=88, height=17)
    p_wtt = s2.compact_panel("Outlet", width=56, height=17)
    p_wtr1 = s2.compact_panel("2", width=36, height=17)
    p_wtr2 = s2.compact_panel("3", width=36, height=17)
    s2.stack_inputs_aligned(f_wt, [
        ("_geo", cap_wt),
        ("_name_", p_wtn),
        ("_type_", p_wtt),
        ("_refine_min_", p_wtr1),
        ("_refine_max_", p_wtr2),
    ], gap_x=54.0, min_gap_y=8.0)

    wt_close_left = min(
        float(_refresh_layout(o).Left) for o in (cap_wt, p_wtn, p_wtt, p_wtr1, p_wtr2)
    )
    bc_wt = s2.comp("BF Outlet", 0, 0, nick="Win Top BC")
    bc_wt_gap = (float(_refresh_layout(f_wt).Left) - wt_close_left) + 56.0
    s2.align_left_of_port(bc_wt, f_wt, "_bc_", src_out="bc", gap_x=bc_wt_gap)
    s2.wire(bc_wt, f_wt, "_bc_", "bc")

    lane2_s2 = [o for o in s2.doc.Objects if o not in lane0_s2 and o not in lane1_s2]
    _shift_below_group(lane2_s2, lane0_s2 + lane1_s2, clearance=44.0)

    # Lane 3: BF Carbonfly Manikin (13 inputs, seated heavy activity, facing south window 180 deg)
    mk = s2.comp("BF Carbonfly Manikin", face_col_x, 1060.0, nick="LOD0 Manikin")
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
    ], gap_x=54.0, min_gap_y=2.0)

    close_left = min(float(_refresh_layout(o).Left) for o in close_mk_inputs)
    pt_gap = (float(_refresh_layout(mk).Left) - close_left) + 56.0
    s2.align_left_of_port(pt_base, mk, "_base_pt_", src_out="Pt", gap_x=pt_gap)
    s2.wire(pt_base, mk, "_base_pt_", "Pt")
    s2.stack_inputs_aligned(pt_base, [
        ("X", s2.compact_panel("2.0", width=44, height=17)),
        ("Y", s2.compact_panel("2.2", width=44, height=17)),
        ("Z", s2.compact_panel("0.2", width=44, height=17)),
    ], gap_x=42.0, min_gap_y=2.0)

    lane3_s2 = [
        o for o in s2.doc.Objects
        if o not in lane0_s2 and o not in lane1_s2 and o not in lane2_s2
    ]
    _shift_below_group(lane3_s2, lane0_s2 + lane1_s2 + lane2_s2, clearance=44.0)

    # Rightmost Merge collecting all 4 boundary groups
    right_col_r = max(
        float(_refresh_layout(o).Right) for o in (f_wall, f_wb, f_wt, mk)
    )
    mid_y = 0.5 * (float(_refresh_layout(f_wall).Top) + float(_refresh_layout(mk).Bottom))
    all_faces = s2.merge_comp(right_col_r + 140.0, mid_y - 36.0, 4, nick="All Faces")
    s2.wire(f_wall, all_faces, 0, "faces")
    s2.wire(f_wb, all_faces, 1, "faces")
    s2.wire(f_wt, all_faces, 2, "faces")
    s2.wire(mk, all_faces, 3, "faces")

    _assert_snippet_no_overlap(s2, "gh_snippet_02_window_bcs_and_manikin.png")
    outputs["gh_snippet_02_window_bcs_and_manikin.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_window_bcs_and_manikin.png", zoom=1.10, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: BF Auto Mesh -> BF SnappyHexMesh Settings -> BF Model
    #            -> BF Carbonfly Properties (Steady 5000) & BF Visualize by BC
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()

    am = s3.comp("BF Auto Mesh", 480.0, 140.0)
    cap_rm = s3.named_data("Mesh Envelope", room_env_sdk)
    p_cs = s3.compact_panel("0.28", width=48, height=17)
    pt_in = s3.comp("Construct Point", 0, 0, nick="Inside Point", preview=False)

    s3.stack_inputs_aligned(am, [
        ("_domain", cap_rm),
        ("cell_size_", p_cs),
        ("loc_in_mesh_", pt_in, "Pt"),
    ], gap_x=54.0, min_gap_y=12.0)

    bne._move_obj(pt_in, -44.0, 18.0)
    _refresh_layout(pt_in)
    s3.stack_inputs_aligned(pt_in, [
        ("X", s3.compact_panel("0.6", width=44, height=17)),
        ("Y", s3.compact_panel("2.1", width=44, height=17)),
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
    s3.align_right_of_port(mdl, shm, src_out="mesh_settings", dst_port="mesh_settings_", gap_x=310.0)
    s3.wire(shm, mdl, "mesh_settings_", "mesh_settings")
    s3.flatten(mdl, "faces_")

    cap_faces = s3.named_data("All Faces", sdk_faces)
    p_stype = s3.compact_panel("indoor", width=58, height=17)
    p_mname3 = s3.compact_panel("03b_simple_nat_vent_human_lod0_steadystate", width=278, height=17)
    s3.align_left_of_port(cap_faces, mdl, "faces_", gap_x=50.0)
    s3.wire(cap_faces, mdl, "faces_")
    s3.stack_inputs_aligned(mdl, [
        ("_study_type_", p_stype),
        ("_name_", p_mname3),
    ], gap_x=50.0, min_gap_y=4.0)

    shm_right = float(_refresh_layout(shm).Right)
    mdl_in_left = min(
        float(_refresh_layout(o).Left) for o in (cap_faces, p_stype, p_mname3)
    )
    if mdl_in_left < shm_right + 44.0:
        _shift_group([mdl, cap_faces, p_stype, p_mname3], (shm_right + 44.0) - mdl_in_left, 0.0)

    cf_props = s3.comp("BF Carbonfly Properties", 0, 0)
    s3.align_right_of_port(cf_props, mdl, src_out="model", dst_port="_model", gap_x=280.0)
    s3.wire(mdl, cf_props, "_model", "model")

    p_mode = s3.compact_panel("steady", width=60, height=17)
    p_amb_co2 = s3.compact_panel("1000.0", width=58, height=17)
    p_amb_t = s3.compact_panel("26.85", width=54, height=17)
    t_rad = s3.toggle("P1 Radiation", True, 0, 0)
    p_turb = s3.compact_panel("RNGkEpsilon", width=92, height=17)
    sl_end = s3.slider("End Time", 5000, 10, 10000, 0, 0, 0)
    p_dt = s3.compact_panel("1.0", width=44, height=17)
    p_wi = s3.compact_panel("100", width=46, height=17)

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

    _assert_snippet_no_overlap(s3, "gh_snippet_03_mesh_model_steady_cf.png")
    outputs["gh_snippet_03_mesh_model_steady_cf.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_mesh_model_steady_cf.png", zoom=1.15, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: BF Validate Model, BF Run Carbonfly, BF Check Mesh & BF Load Mesh
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()

    cap_cf_mdl = s4.named_data("CF Model", sdk_model, 100.0, 250.0)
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
    # Snippet 5: Steady-State YZ Slice (X = 2.0 m) -> BF Run PostProcess
    #            -> BF Load Probe Result + BF Carbonfly IAQ Comfort
    #            -> Stream Filter -> LB Preview VisualizationSet
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    # Band 1 (top): Slice X (2.0) -> Construct Point -> YZ Plane -> Rectangle (3.5 x 3.0)
    #               -> Boundary Surfaces -> Mesh Surface (24x24) -> BF Post Probe Grid
    #               -> BF Run PostProcess
    rpp = s5.comp("BF Run PostProcess", 1840.0, 110.0)
    cap_sol = s5.named_data("solution", "03b_solution")
    t_post = s5.toggle("Run Post", False, 0, 0)
    s5.align_left_of_port(cap_sol, rpp, "_case_dir", gap_x=52.0)
    s5.wire(cap_sol, rpp, "_case_dir")
    s5.align_left_of_port(t_post, rpp, "_run", gap_x=52.0)
    s5.wire(t_post, rpp, "_run")
    _shift_below_group([t_post], [cap_sol], clearance=18.0)

    ppg = s5.comp("BF Post Probe Grid", 0, 0)
    rpp_in_left = min(float(_refresh_layout(cap_sol).Left), float(_refresh_layout(t_post).Left))
    ppg_gap = (float(_refresh_layout(rpp).Left) - rpp_in_left) + 52.0
    s5.align_left_of_port(ppg, rpp, "samplers_", src_out="probe_cloud", gap_x=ppg_gap)
    s5.wire(ppg, rpp, "samplers_", "probe_cloud")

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
        ("X", s5.compact_panel("0 To 3.5", width=72, height=17)),
        ("Y", s5.compact_panel("0 To 3.0", width=72, height=17)),
    ], gap_x=46.0, min_gap_y=4.0)
    bne._move_obj(yz_pln, -42.0, 0.0)
    _refresh_layout(yz_pln)

    pt_sl = s5.comp("Construct Point", 0, 0, nick="Slice Origin", preview=False)
    s5.align_left_of_port(pt_sl, yz_pln, "O", src_out="Pt", gap_x=46.0)
    s5.wire(pt_sl, yz_pln, "O", "Pt")
    sl_x = s5.slider("Slice X (m)", 2.0, 0.2, 3.3, 2, 0, 0)
    s5.align_left_of_port(sl_x, pt_sl, "X", gap_x=44.0)
    s5.wire(sl_x, pt_sl, "X")

    band1_s5 = list(s5.doc.Objects)

    # Band 2 (lower): Branch A (BF Load Probe Result) + Branch B (BF Carbonfly IAQ Comfort)
    #                 + LB Color Range / Legend Parameters -> Stream Filter -> LB Preview
    mid_x = float(_refresh_layout(ppg).Left) + 120.0
    ld_res = s5.comp("BF Load Probe Result", mid_x, 420.0)
    cap_res_a = s5.named_data("Post Result", sample_res)
    vl_fld = s5.value_list(
        "CFD Field",
        [("CO2 (mass frac)", '"CO2"'), ("Air Temp (C)", '"T_C"'), ("Velocity (U)", '"U"')],
        selected_idx=0,
    )
    sl_arr = s5.slider("Arrow Scale", 0.0, 0.0, 1.0, 2, 0, 0)
    p_cm = s5.compact_panel("1", width=36, height=17)

    s5.stack_inputs_aligned(ld_res, [
        ("_probe_result", cap_res_a),
        ("_field_", vl_fld),
        ("vector_scale_", sl_arr),
        ("color_mode_", p_cm),
    ], gap_x=52.0, min_gap_y=8.0)
    branch_a = [ld_res, cap_res_a, vl_fld, sl_arr, p_cm]

    iaq_c = s5.comp("BF Carbonfly IAQ Comfort", mid_x, 760.0, nick="IAQ & Gagge")
    cap_res_b = s5.named_data("Post Result", sample_res)
    vl_iaq = s5.value_list("IAQ Standard", _IAQ_STD_ITEMS, selected_idx=0)
    p_out_co2 = s5.compact_panel("400", width=46, height=17)
    p_rh = s5.compact_panel("50.0", width=48, height=17)
    p_met = s5.compact_panel("1.2", width=44, height=17)
    p_clo = s5.compact_panel("0.5", width=44, height=17)
    p_pos = s5.compact_panel("sitting", width=62, height=17)
    p_unit = s5.compact_panel("mass_fraction", width=98, height=17)

    s5.stack_inputs_aligned(iaq_c, [
        ("_probe_result", cap_res_b),
        ("_iaq_std_", vl_iaq),
        ("_outdoor_co2_", p_out_co2),
        ("_rh_", p_rh),
        ("_met_", p_met),
        ("_clo_", p_clo),
        ("_position_", p_pos),
        ("co2_unit_", p_unit),
    ], gap_x=52.0, min_gap_y=4.0)
    branch_b = [iaq_c, cap_res_b, vl_iaq, p_out_co2, p_rh, p_met, p_clo, p_pos, p_unit]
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

    _assert_snippet_no_overlap(s5, "gh_snippet_05_steady_post_iaq_preview.png")
    outputs["gh_snippet_05_steady_post_iaq_preview.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_steady_post_iaq_preview.png", zoom=1.10, solve=False
    )

    return outputs
