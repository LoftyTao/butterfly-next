# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for carbonfly-09.

Targets ``examples/grasshopper/carbonfly/09_fan_recirc_transient.gh``
(4.0x4.0x3.0 m room with south-wall ``door_bottom_gap`` pressure anchor
[0.1..1.3]x[0.0..0.15], pedestal electric fan housing ``fan``
[2.7..2.9]x[0.8..1.0]x[0.0..1.2] with front/back cutouts for ``fan_supply``
(``fan_supply``, +1.5 m/s +Y, area 0.144 m2, iso-T and iso-CO2 mapped from
``fan_return`` via native OF13 ``outletMappedUniformInlet``) and ``fan_return``
(``fan_return``, +1.5 m/s +Y extracting into fan back at y = 0.8), dynamic
sinusoidal respiration LOD0 human manikin at (2.80, 3.10, 0.20) facing the fan
(-Y) at 12 bpm / 7.2 L/min / 46667 ppm CO2, ``BF Auto Mesh`` cell_size 0.28 m
+ ``BF SnappyHexMesh Settings`` 4 MPI ranks, transient 0-180 s OpenFOAM v13
``multicomponentFluid`` from 28.0 C / 800 ppm with P1 radiation and
``RNGkEpsilon``, decoupled YZ-plane X = 2.80 m 24x20 time-series sampling,
7-standard Carbonfly IAQ evaluation, and Gagge two-node thermal comfort at
1.4 met).

Reuses ``capture_gh_snippets.SnippetBuilder`` so every snippet has straight
horizontal port-aligned wires, zero bounding-box or Sunglasses overlaps, real
Rhino Brep/Mesh objects on typed geometry ports, no error-printing report
panels, and zero spurious warning badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_carbonfly_09 import build_carbonfly_09_snippets
    build_carbonfly_09_snippets("wiki/assets/carbonfly-09-fan-recirc-transient")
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
    ("LEHB (JP)", '"LEHB"'),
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


def _shift_below_group(lower_objs, upper_objs, clearance=44.0):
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


def _make_room_and_fan_breps_09():
    """Create real Rhino Breps for the 4.0x4.0x3.0 m room, door gap, and pedestal fan."""
    lx, ly, lz = 4.0, 4.0, 3.0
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

    # South wall (y = 0) with edge-touching door bottom gap notch [0.1..1.3] x [0.0..0.15]
    south_poly = rg.Polyline([
        rg.Point3d(0.0, 0.0, 0.0),
        rg.Point3d(0.1, 0.0, 0.0),
        rg.Point3d(0.1, 0.0, 0.15),
        rg.Point3d(1.3, 0.0, 0.15),
        rg.Point3d(1.3, 0.0, 0.0),
        rg.Point3d(lx, 0.0, 0.0),
        rg.Point3d(lx, 0.0, lz),
        rg.Point3d(0.0, 0.0, lz),
        rg.Point3d(0.0, 0.0, 0.0),
    ]).ToNurbsCurve()
    south_breps = rg.Brep.CreatePlanarBreps([south_poly], 1e-4)
    south_b = (
        south_breps[0]
        if south_breps and len(south_breps) > 0
        else _make_planar_rect_brep(xz0, 0.0, lx, 0.0, lz)
    )
    gap_b = _make_planar_rect_brep(xz0, 0.1, 1.3, 0.0, 0.15)

    # Pedestal fan housing [2.7..2.9] x [0.8..1.0] x [0.0..1.2]
    fan_yz_w = rg.Plane(rg.Point3d(2.7, 0.0, 0.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis)
    fan_yz_e = rg.Plane(rg.Point3d(2.9, 0.0, 0.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis)
    fan_xy_top = rg.Plane(rg.Point3d(0.0, 0.0, 1.2), rg.Vector3d.XAxis, rg.Vector3d.YAxis)
    fan_xz_front = rg.Plane(rg.Point3d(0.0, 1.0, 0.0), rg.Vector3d.XAxis, rg.Vector3d.ZAxis)
    fan_xz_back = rg.Plane(rg.Point3d(0.0, 0.8, 0.0), rg.Vector3d.XAxis, rg.Vector3d.ZAxis)

    fan_w_b = _make_planar_rect_brep(fan_yz_w, 0.8, 1.0, 0.0, 1.2)
    fan_e_b = _make_planar_rect_brep(fan_yz_e, 0.8, 1.0, 0.0, 1.2)
    fan_top_b = _make_planar_rect_brep(fan_xy_top, 2.7, 2.9, 0.8, 1.0)
    fan_bot_b = _make_planar_rect_brep(xy0, 2.7, 2.9, 0.8, 1.0)

    c_ff_out = rg.Rectangle3d(
        fan_xz_front, rg.Interval(2.7, 2.9), rg.Interval(0.0, 1.2)
    ).ToNurbsCurve()
    c_ff_sup = rg.Rectangle3d(
        fan_xz_front, rg.Interval(2.72, 2.88), rg.Interval(0.2, 1.1)
    ).ToNurbsCurve()
    ff_breps = rg.Brep.CreatePlanarBreps([c_ff_out, c_ff_sup], 1e-4)
    fan_front_b = (
        ff_breps[0]
        if ff_breps and len(ff_breps) > 0
        else _make_planar_rect_brep(fan_xz_front, 2.7, 2.9, 0.0, 1.2)
    )

    c_fb_out = rg.Rectangle3d(
        fan_xz_back, rg.Interval(2.7, 2.9), rg.Interval(0.0, 1.2)
    ).ToNurbsCurve()
    c_fb_ret = rg.Rectangle3d(
        fan_xz_back, rg.Interval(2.72, 2.88), rg.Interval(0.2, 1.1)
    ).ToNurbsCurve()
    fb_breps = rg.Brep.CreatePlanarBreps([c_fb_out, c_fb_ret], 1e-4)
    fan_back_b = (
        fb_breps[0]
        if fb_breps and len(fb_breps) > 0
        else _make_planar_rect_brep(fan_xz_back, 2.7, 2.9, 0.0, 1.2)
    )

    fan_sup_b = _make_planar_rect_brep(fan_xz_front, 2.72, 2.88, 0.2, 1.1)
    fan_ret_b = _make_planar_rect_brep(fan_xz_back, 2.72, 2.88, 0.2, 1.1)

    wall_breps = [floor_b, west_b, east_b, north_b, ceil_b, south_b]
    fan_breps = [fan_w_b, fan_e_b, fan_top_b, fan_bot_b, fan_front_b, fan_back_b]
    return wall_breps, gap_b, fan_breps, fan_sup_b, fan_ret_b


def _make_yz_probe_mesh_09(x_val=2.80, nu=24, nv=20):
    """Build a real 24x20 Rhino Mesh on YZ plane X = 2.80 m covering [0, 4.0] x [0, 3.0]."""
    mesh = rg.Mesh()
    for j in range(nv + 1):
        z = 3.0 * float(j) / float(nv)
        for i in range(nu + 1):
            y = 4.0 * float(i) / float(nu)
            mesh.Vertices.Add(float(x_val), y, z)
    stride = nu + 1
    for j in range(nv):
        for i in range(nu):
            a = j * stride + i
            mesh.Faces.AddFace(a, a + 1, a + stride + 1, a + stride)
    mesh.Normals.ComputeNormals()
    mesh.Compact()
    return mesh


def build_carbonfly_09_snippets(output_dir):
    """Generate 5 crisp, port-aligned, zero-warning Grasshopper snippets for carbonfly-09."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    from ladybug_geometry.geometry3d.pointvector import Point3D
    from ladybug_geometry.geometry3d.polyface import Polyface3D
    from butterfly.boundarycondition import WallBC
    from butterfly.result import ProbeResult
    from butterfly.room import Room

    wall_breps, gap_brep, fan_breps, fan_sup_brep, fan_ret_brep = _make_room_and_fan_breps_09()
    _ = _make_yz_probe_mesh_09(2.80, 24, 20)
    room_env_sdk = Room.from_polyface3d(
        identifier="room_env",
        polyface=Polyface3D.from_box(4.0, 4.0, 3.0),
        boundary_condition=WallBC(no_slip=True),
        display_name="room_env",
    )

    sample_pts = [Point3D(2.80, y, z) for z in (0.5, 1.5, 2.5) for y in (0.8, 2.0, 3.2)]
    sample_res = ProbeResult(
        "cf_slice",
        sample_pts,
        {
            "CO2": [0.00125] * len(sample_pts),
            "T": [298.15] * len(sample_pts),
            "U": [[0.0, 0.85, 0.02]] * len(sample_pts),
        },
        time_step=180.0,
    )

    # ------------------------------------------------------------------
    # Snippet 1: Room Envelope, Room Walls (South Notch), Door Bottom Gap & Fan Housing
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()
    face_col_x = 1040.0

    # Lane 0 (top): Domain Box [0..4.0]x[0..4.0]x[0..3.0] -> BF Room (room_env)
    rm_env = s1.comp("BF Room", face_col_x, 70.0, nick="Mesh Envelope")
    p_rm_name = s1.compact_panel("room_env", width=74, height=17)
    s1.align_left_of_port(p_rm_name, rm_env, "_name_", gap_x=52.0)
    s1.wire(p_rm_name, rm_env, "_name_")

    env_box = s1.comp("Domain Box", 0, 0, nick="Room Envelope", preview=False)
    env_gap = (float(_refresh_layout(rm_env).Left) - float(_refresh_layout(p_rm_name).Left)) + 56.0
    s1.align_left_of_port(env_box, rm_env, "_geo", src_out="B", gap_x=env_gap)
    s1.wire(env_box, rm_env, "_geo", "B")
    s1.stack_inputs_aligned(env_box, [
        ("X", s1.compact_panel("0 To 4.0", width=70, height=17)),
        ("Y", s1.compact_panel("0 To 4.0", width=70, height=17)),
        ("Z", s1.compact_panel("0 To 3.0", width=70, height=17)),
    ], gap_x=46.0, min_gap_y=4.0)
    lane0_s1 = list(s1.doc.Objects)

    # Lane 1: Room Walls (6 Breps, South notched) + BF Wall (22.0 C) -> BF Face (wall, 1..2)
    f_wall = s1.comp("BF Face", face_col_x, 320.0, nick="wall")
    cap_walls = _named_brep(s1, "Room Walls (6)", wall_breps)
    p_wname = s1.compact_panel("wall", width=52, height=17)
    bc_wall = s1.comp("BF Wall", 0, 0, nick="Wall 22C")
    p_wrmin = s1.compact_panel("1", width=36, height=17)
    p_wrmax = s1.compact_panel("2", width=36, height=17)

    s1.stack_inputs_aligned(f_wall, [
        ("_geo", cap_walls),
        ("_name_", p_wname),
        ("_bc_", bc_wall, "bc"),
        ("_refine_min_", p_wrmin),
        ("_refine_max_", p_wrmax),
    ], gap_x=54.0, min_gap_y=8.0)

    p_wt = s1.compact_panel("22.0", width=48, height=17)
    s1.align_left_of_port(p_wt, bc_wall, "temperature_c_", gap_x=46.0)
    s1.wire(p_wt, bc_wall, "temperature_c_")
    lane1_s1 = [o for o in s1.doc.Objects if o not in lane0_s1]
    _shift_below_group(lane1_s1, lane0_s1, clearance=44.0)

    # Lane 2: Door Bottom Gap [0.1..1.3]x[0.0..0.15] + BF Outlet -> BF Face (door_bottom_gap, 2..3)
    f_gap = s1.comp("BF Face", face_col_x, 660.0, nick="door_bottom_gap")
    cap_gap = _named_brep(s1, "Door Bottom Gap", gap_brep)
    p_gname = s1.compact_panel("door_bottom_gap", width=124, height=17)
    p_gtype = s1.compact_panel("Outlet", width=56, height=17)
    bc_gap = s1.comp("BF Outlet", 0, 0, nick="Door Gap BC")
    p_grmin = s1.compact_panel("2", width=36, height=17)
    p_grmax = s1.compact_panel("3", width=36, height=17)

    s1.stack_inputs_aligned(f_gap, [
        ("_geo", cap_gap),
        ("_name_", p_gname),
        ("_type_", p_gtype),
        ("_bc_", bc_gap, "bc"),
        ("_refine_min_", p_grmin),
        ("_refine_max_", p_grmax),
    ], gap_x=54.0, min_gap_y=8.0)
    lane2_s1 = [o for o in s1.doc.Objects if o not in lane0_s1 and o not in lane1_s1]
    _shift_below_group(lane2_s1, lane0_s1 + lane1_s1, clearance=44.0)

    # Lane 3: Fan Housing (6 Breps, front/back cutouts) + Wall 22C + _as_mesh_=True -> BF Face (fan, 2..3)
    f_fan = s1.comp("BF Face", face_col_x, 1040.0, nick="fan")
    cap_fan = _named_brep(s1, "Fan Housing (6)", fan_breps)
    p_fname = s1.compact_panel("fan", width=46, height=17)
    bc_fwall = s1.comp("BF Wall", 0, 0, nick="Wall 22C")
    p_frmin = s1.compact_panel("2", width=36, height=17)
    p_frmax = s1.compact_panel("3", width=36, height=17)
    t_asmesh = s1.toggle("Single Patch", True, 0, 0)

    s1.stack_inputs_aligned(f_fan, [
        ("_geo", cap_fan),
        ("_name_", p_fname),
        ("_bc_", bc_fwall, "bc"),
        ("_refine_min_", p_frmin),
        ("_refine_max_", p_frmax),
        ("_as_mesh_", t_asmesh),
    ], gap_x=54.0, min_gap_y=8.0)

    p_ft = s1.compact_panel("22.0", width=48, height=17)
    s1.align_left_of_port(p_ft, bc_fwall, "temperature_c_", gap_x=46.0)
    s1.wire(p_ft, bc_fwall, "temperature_c_")
    lane3_s1 = [
        o for o in s1.doc.Objects
        if o not in lane0_s1 and o not in lane1_s1 and o not in lane2_s1
    ]
    _shift_below_group(lane3_s1, lane0_s1 + lane1_s1 + lane2_s1, clearance=44.0)

    _assert_snippet_no_overlap(s1, "gh_snippet_01_room_gap_and_fan_housing.png")
    outputs["gh_snippet_01_room_gap_and_fan_housing.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_room_gap_and_fan_housing.png", zoom=1.18, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 2: FanSupply (fan_supply), FanReturn (fan_return),
    #            Dynamic Respiration Manikin -> Merge (All Faces)
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()
    col_face_s2 = 1220.0

    # Lane 0 (top): fan_supply (fan_supply, +1.5 m/s +Y, area 0.144, pair fan_return, iso-T & iso-CO2)
    f_sup = s2.comp("BF Face", col_face_s2, 80.0, nick="fan_supply")
    cap_sup = _named_brep(s2, "Fan Supply Patch", fan_sup_brep)
    p_sname = s2.compact_panel("fan_supply", width=84, height=17)
    p_stype = s2.compact_panel("Inlet", width=52, height=17)
    p_srmin = s2.compact_panel("2", width=36, height=17)
    p_srmax = s2.compact_panel("3", width=36, height=17)

    s2.stack_inputs_aligned(f_sup, [
        ("_geo", cap_sup),
        ("_name_", p_sname),
        ("_type_", p_stype),
        ("_refine_min_", p_srmin),
        ("_refine_max_", p_srmax),
    ], gap_x=52.0, min_gap_y=8.0)

    sup_close_left = min(
        float(_refresh_layout(o).Left)
        for o in (cap_sup, p_sname, p_stype, p_srmin, p_srmax)
    )
    bc_sup = s2.comp("BF HVAC Inlet", 0, 0, nick="FanSupply")
    bc_sup_gap = (float(_refresh_layout(f_sup).Left) - sup_close_left) + 56.0
    s2.align_left_of_port(bc_sup, f_sup, "_bc_", src_out="bc", gap_x=bc_sup_gap)
    s2.wire(bc_sup, f_sup, "_bc_", "bc")

    p_srole = s2.compact_panel("fan_supply", width=84, height=17)
    vec_sup = s2.comp("Unit Y", 0, 0, nick="Fan U")
    p_sarea = s2.compact_panel("0.144", width=52, height=17)
    p_spair = s2.compact_panel("fan_return", width=82, height=17)
    s2.stack_inputs_aligned(bc_sup, [
        ("_role_", p_srole),
        ("_velocity_", vec_sup, "V"),
        ("area_", p_sarea),
        ("pair_patch_", p_spair),
    ], gap_x=50.0, min_gap_y=6.0)

    sl_ufan = s2.slider("U_fan (m/s)", 1.5, 0.3, 4.0, 2, 0, 0)
    sup_u_left = min(float(_refresh_layout(p_srole).Left), float(_refresh_layout(vec_sup).Left))
    ufan_gap = (float(_refresh_layout(vec_sup).Left) - sup_u_left) + 48.0
    s2.align_left_of_port(sl_ufan, vec_sup, "F", gap_x=ufan_gap)
    s2.wire(sl_ufan, vec_sup, "F")
    lane0_s2 = list(s2.doc.Objects)

    # Lane 1 (mid): fan_return (fan_return, +1.5 m/s +Y extracting into fan back, area 0.144, pair fan_supply)
    f_ret = s2.comp("BF Face", col_face_s2, 460.0, nick="fan_return")
    cap_ret = _named_brep(s2, "Fan Return Patch", fan_ret_brep)
    p_rname = s2.compact_panel("fan_return", width=82, height=17)
    p_rtype = s2.compact_panel("Outlet", width=56, height=17)
    p_rrmin = s2.compact_panel("2", width=36, height=17)
    p_rrmax = s2.compact_panel("3", width=36, height=17)

    s2.stack_inputs_aligned(f_ret, [
        ("_geo", cap_ret),
        ("_name_", p_rname),
        ("_type_", p_rtype),
        ("_refine_min_", p_rrmin),
        ("_refine_max_", p_rrmax),
    ], gap_x=52.0, min_gap_y=8.0)

    ret_close_left = min(
        float(_refresh_layout(o).Left)
        for o in (cap_ret, p_rname, p_rtype, p_rrmin, p_rrmax)
    )
    bc_ret = s2.comp("BF HVAC Inlet", 0, 0, nick="FanReturn")
    bc_ret_gap = (float(_refresh_layout(f_ret).Left) - ret_close_left) + 56.0
    s2.align_left_of_port(bc_ret, f_ret, "_bc_", src_out="bc", gap_x=bc_ret_gap)
    s2.wire(bc_ret, f_ret, "_bc_", "bc")

    p_rrole = s2.compact_panel("fan_return", width=82, height=17)
    vec_ret = s2.comp("Unit Y", 0, 0, nick="Fan U")
    p_rarea = s2.compact_panel("0.144", width=52, height=17)
    p_rpair = s2.compact_panel("fan_supply", width=84, height=17)
    s2.stack_inputs_aligned(bc_ret, [
        ("_role_", p_rrole),
        ("_velocity_", vec_ret, "V"),
        ("area_", p_rarea),
        ("pair_patch_", p_rpair),
    ], gap_x=50.0, min_gap_y=6.0)

    p_uret = s2.compact_panel("1.5", width=44, height=17)
    ret_u_left = min(float(_refresh_layout(p_rrole).Left), float(_refresh_layout(vec_ret).Left))
    uret_gap = (float(_refresh_layout(vec_ret).Left) - ret_u_left) + 48.0
    s2.align_left_of_port(p_uret, vec_ret, "F", gap_x=uret_gap)
    s2.wire(p_uret, vec_ret, "F")
    lane1_s2 = [o for o in s2.doc.Objects if o not in lane0_s2]
    _shift_below_group(lane1_s2, lane0_s2, clearance=44.0)

    # Lane 2 (bottom): BF Carbonfly Manikin (15 inputs, 12 bpm sinusoidal respiration at 2.80, 3.10, 0.20)
    mk = s2.comp("BF Carbonfly Manikin", col_face_s2, 900.0, nick="Dynamic Manikin")
    pt_base = s2.comp("Construct Point", 0, 0, nick="Occupant Base", preview=False)
    p_mname = s2.compact_panel("occupant_1", width=86, height=17)
    p_mw = s2.compact_panel("0.40", width=48, height=17)
    p_mh = s2.compact_panel("1.055", width=52, height=17)
    p_mstv = s2.compact_panel("0.17", width=48, height=17)
    p_mact = s2.compact_panel("heavy", width=56, height=17)
    p_mbr = s2.compact_panel("7.2", width=44, height=17)
    p_mscale = s2.compact_panel("10.0", width=48, height=17)
    p_mang = s2.compact_panel("180.0", width=54, height=17)
    p_mbt = s2.compact_panel("34.4", width=48, height=17)
    p_met = s2.compact_panel("36.9", width=48, height=17)
    p_mco2 = s2.compact_panel("46667", width=58, height=17)
    t_msin = s2.toggle("Sinusoidal Breath", True, 0, 0)
    p_mbpm = s2.compact_panel("12.0", width=48, height=17)
    p_mwt = s2.compact_panel("75.0", width=48, height=17)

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
        ("_breath_bpm_", p_mbpm),
        ("_weight_kg_", p_mwt),
    ], gap_x=54.0, min_gap_y=2.0)

    close_left = min(float(_refresh_layout(o).Left) for o in close_mk_inputs)
    pt_gap = (float(_refresh_layout(mk).Left) - close_left) + 56.0
    s2.align_left_of_port(pt_base, mk, "_base_pt_", src_out="Pt", gap_x=pt_gap)
    s2.wire(pt_base, mk, "_base_pt_", "Pt")
    s2.stack_inputs_aligned(pt_base, [
        ("X", s2.compact_panel("2.80", width=48, height=17)),
        ("Y", s2.compact_panel("3.10", width=48, height=17)),
        ("Z", s2.compact_panel("0.20", width=48, height=17)),
    ], gap_x=42.0, min_gap_y=2.0)

    lane2_s2 = [o for o in s2.doc.Objects if o not in lane0_s2 and o not in lane1_s2]
    _shift_below_group(lane2_s2, lane0_s2 + lane1_s2, clearance=48.0)

    # Right column: Merge (All Faces) placed at top-right so y(caps) < y(f_sup) < y(f_ret) < y(mk)
    # guaranteeing strictly monotonic Y order with zero wire crossings over capsules.
    right_max = max(
        float(_refresh_layout(f_sup).Right),
        float(_refresh_layout(f_ret).Right),
        float(_refresh_layout(mk).Right),
    )
    all_faces = s2.merge_comp(right_max + 260.0, float(_refresh_layout(f_sup).Top) + 20.0, 6, nick="All Faces")
    cap_fw = s2.named_data("wall faces", "wall_faces")
    cap_fg = s2.named_data("door_gap face", "gap_face")
    cap_ffan = s2.named_data("fan faces", "fan_faces")
    s2.stack_inputs_aligned(all_faces, [
        (0, cap_fw),
        (1, cap_fg),
        (2, cap_ffan),
    ], gap_x=52.0, min_gap_y=8.0)
    s2.wire(f_sup, all_faces, 3, "faces")
    s2.wire(f_ret, all_faces, 4, "faces")
    s2.wire(mk, all_faces, 5, "faces")

    caps_left = min(float(_refresh_layout(o).Left) for o in (cap_fw, cap_fg, cap_ffan))
    if caps_left < right_max + 54.0:
        _shift_group(
            [all_faces, cap_fw, cap_fg, cap_ffan],
            (right_max + 54.0) - caps_left,
            0.0,
        )

    _assert_snippet_no_overlap(s2, "gh_snippet_02_fan_recirc_and_manikin.png")
    outputs["gh_snippet_02_fan_recirc_and_manikin.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_fan_recirc_and_manikin.png", zoom=1.10, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: BF Auto Mesh -> BF SnappyHexMesh Settings -> BF Model
    #            -> BF Carbonfly Properties (Transient 0-180 s, 28.0 C, 800 ppm, write_int=1)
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
    s3.align_right_of_port(mdl, shm, src_out="mesh_settings", dst_port="mesh_settings_", gap_x=290.0)
    s3.wire(shm, mdl, "mesh_settings_", "mesh_settings")
    s3.flatten(mdl, "faces_")

    cap_faces = s3.named_data("All Faces", "all_faces")
    p_stype3 = s3.compact_panel("indoor", width=58, height=17)
    p_mname3 = s3.compact_panel("09_fan_recirc_transient", width=174, height=17)
    s3.align_left_of_port(cap_faces, mdl, "faces_", gap_x=50.0)
    s3.wire(cap_faces, mdl, "faces_")
    s3.stack_inputs_aligned(mdl, [
        ("_study_type_", p_stype3),
        ("_name_", p_mname3),
    ], gap_x=50.0, min_gap_y=4.0)

    shm_right = float(_refresh_layout(shm).Right)
    mdl_in_left = min(
        float(_refresh_layout(o).Left) for o in (cap_faces, p_stype3, p_mname3)
    )
    if mdl_in_left < shm_right + 44.0:
        _shift_group([mdl, cap_faces, p_stype3, p_mname3], (shm_right + 44.0) - mdl_in_left, 0.0)

    cf_props = s3.comp("BF Carbonfly Properties", 0, 0)
    s3.align_right_of_port(cf_props, mdl, src_out="model", dst_port="_model", gap_x=280.0)
    s3.wire(mdl, cf_props, "_model", "model")

    p_mode = s3.compact_panel("transient", width=74, height=17)
    p_amb_co2 = s3.compact_panel("800.0", width=54, height=17)
    p_amb_t = s3.compact_panel("28.0", width=48, height=17)
    t_rad = s3.toggle("P1 Radiation", True, 0, 0)
    p_turb = s3.compact_panel("RNGkEpsilon", width=92, height=17)
    sl_end = s3.slider("End Time", 180, 10, 5000, 0, 0, 0)
    p_dt = s3.compact_panel("0.02", width=48, height=17)
    p_wi = s3.compact_panel("1", width=36, height=17)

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

    _assert_snippet_no_overlap(s3, "gh_snippet_03_mesh_model_cfprops.png")
    outputs["gh_snippet_03_mesh_model_cfprops.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_mesh_model_cfprops.png", zoom=1.15, solve=False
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
    # Snippet 5: YZ Slice (X = 2.80 m, 24x20) Probe Series, Dual Field/IAQ-Gagge & LB Preview
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    # Band 1 (top): Slice X (2.80) -> Construct Point -> YZ Plane -> Rectangle (4.0 x 3.0)
    #               -> Boundary Surfaces -> Mesh Surface (24x20) -> BF Post Probe Grid
    #               -> BF Probe Series -> List Item (Frame Index)
    pick = s5.comp("List Item", 2140.0, 110.0, nick="Time Frame")
    sl_fr = s5.slider("Frame Index", 180, 0, 180, 0, 0, 0)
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
        ("V", s5.compact_panel("20", width=40, height=17)),
    ], gap_x=46.0, min_gap_y=4.0)

    rect_sl = s5.comp("Rectangle", 0, 0, preview=False)
    s5.align_left_of_port(rect_sl, bsrf, "E", src_out="R", gap_x=48.0)
    s5.wire(rect_sl, bsrf, "E", "R")

    yz_pln = s5.comp("YZ Plane", 0, 0, nick="YZ Plane", preview=False)
    s5.stack_inputs_aligned(rect_sl, [
        ("P", yz_pln, "P"),
        ("X", s5.compact_panel("0 To 4.0", width=72, height=17)),
        ("Y", s5.compact_panel("0 To 3.0", width=72, height=17)),
    ], gap_x=46.0, min_gap_y=4.0)
    bne._move_obj(yz_pln, -42.0, 0.0)
    _refresh_layout(yz_pln)

    pt_sl = s5.comp("Construct Point", 0, 0, nick="Slice Origin", preview=False)
    s5.align_left_of_port(pt_sl, yz_pln, "O", src_out="Pt", gap_x=46.0)
    s5.wire(pt_sl, yz_pln, "O", "Pt")
    sl_x = s5.slider("Slice X (m)", 2.80, 0.2, 3.8, 2, 0, 0)
    s5.align_left_of_port(sl_x, pt_sl, "X", gap_x=44.0)
    s5.wire(sl_x, pt_sl, "X")

    band1_s5 = list(s5.doc.Objects)

    # Band 2 (lower): Branch A (BF Load Probe Result) + Branch B (BF Carbonfly IAQ Comfort)
    #                 + LB Color Range / Legend Parameters -> Stream Filter -> LB Preview
    mid_x = float(_refresh_layout(ppg).Left) + 120.0
    ld_res = s5.comp("BF Load Probe Result", mid_x, 420.0)
    cap_fr_a = s5.named_data("Frame Result", sample_res)
    vl_fld = s5.value_list(
        "CFD Field",
        [("CO2 (mass frac)", '"CO2"'), ("Air Temp (C)", '"T_C"'), ("Velocity (U)", '"U"')],
        selected_idx=2,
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
    p_met = s5.compact_panel("1.4", width=44, height=17)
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
        selected_idx=1,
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
        selected_idx=1,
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
