# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for classic-06.

Targets ``examples/grasshopper/classics/06_roof_lantern.gh`` (3D steady buoyant
mixed convection in an atrium with a central roof lantern, warm floor, low-level
cool air inlet, and high-level lantern exhaust). Reuses
``capture_gh_snippets.SnippetBuilder`` so every snippet has straight horizontal
port-aligned wires, zero bounding-box or Sunglasses overlaps, named parameter
capsules carrying real Rhino geometry where needed, and zero spurious warning
or error badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_classic_06 import build_classic_06_snippets
    build_classic_06_snippets("wiki/assets/classic-06-roof-lantern")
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


def _rect_brep(plane, u_len, v_len):
    rec = rg.Rectangle3d(plane, float(u_len), float(v_len))
    breps = rg.Brep.CreatePlanarBreps(rec.ToNurbsCurve(), 1e-4)
    return breps[0] if breps else None


def _build_planar_rect_row(builder, plane_name, origin_text, u_text, v_text, nick, srf_x, srf_y):
    """Build Plane -> Rectangle -> Boundary Surfaces aligned horizontally at (srf_x, srf_y)."""
    srf = builder.comp("Boundary Surfaces", srf_x, srf_y, nick=nick, preview=False)
    rect = builder.comp("Rectangle", 0, 0, preview=False)
    builder.align_left_of_port(rect, srf, "E", src_out="R", gap_x=48.0)
    builder.wire(rect, srf, "E", "R")

    pln = builder.comp(plane_name, 0, 0, preview=False)
    px = builder.compact_panel(u_text, width=76)
    py = builder.compact_panel(v_text, width=76)
    builder.stack_inputs_aligned(rect, [
        ("P", pln, "P"),
        ("X", px),
        ("Y", py),
    ], gap_x=46.0, min_gap_y=2.0)

    bne._move_obj(pln, -86.0, 0.0)
    _refresh_layout(pln)

    p_org = builder.compact_panel(origin_text, width=78)
    builder.align_left_of_port(p_org, pln, "O", gap_x=40.0)
    builder.wire(p_org, pln, "O")

    return srf, [srf, rect, pln, px, py, p_org]


def build_classic_06_snippets(output_dir):
    """Generate 5 port-aligned, zero-warning Grasshopper snippets for 06_roof_lantern."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    from ladybug_geometry.geometry3d.pointvector import Point3D
    from butterfly.result import ProbeResult

    # Real Rhino Brep geometry so no BF Face or Mesh Surface ever turns red
    b_roof_east = _rect_brep(
        rg.Plane(rg.Point3d(8.0, 0.0, 4.0), rg.Vector3d.XAxis, rg.Vector3d.YAxis), 4.0, 0.4
    )
    b_west_up = _rect_brep(
        rg.Plane(rg.Point3d(0.0, 0.0, 0.6), rg.Vector3d.YAxis, rg.Vector3d.ZAxis), 0.4, 3.4
    )
    b_east_wall = _rect_brep(
        rg.Plane(rg.Point3d(12.0, 0.0, 0.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis), 0.4, 4.0
    )
    b_lan_e_low = _rect_brep(
        rg.Plane(rg.Point3d(8.0, 0.0, 4.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis), 0.4, 1.2
    )
    b_lan_e_top = _rect_brep(
        rg.Plane(rg.Point3d(8.0, 0.0, 6.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis), 0.4, 0.5
    )
    other_wall_breps = [b_roof_east, b_west_up, b_east_wall, b_lan_e_low, b_lan_e_top]

    sym_breps = [
        _rect_brep(rg.Plane(rg.Point3d(0.0, 0.0, 0.0), rg.Vector3d.XAxis, rg.Vector3d.ZAxis), 12.0, 4.0),
        _rect_brep(rg.Plane(rg.Point3d(0.0, 0.4, 0.0), rg.Vector3d.XAxis, rg.Vector3d.ZAxis), 12.0, 4.0),
        _rect_brep(rg.Plane(rg.Point3d(4.0, 0.0, 4.0), rg.Vector3d.XAxis, rg.Vector3d.ZAxis), 4.0, 2.5),
        _rect_brep(rg.Plane(rg.Point3d(4.0, 0.4, 4.0), rg.Vector3d.XAxis, rg.Vector3d.ZAxis), 4.0, 2.5),
    ]
    in_brep = _rect_brep(
        rg.Plane(rg.Point3d(0.0, 0.0, 0.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis), 0.4, 0.6
    )
    out_brep = _rect_brep(
        rg.Plane(rg.Point3d(8.0, 0.0, 5.2), rg.Vector3d.YAxis, rg.Vector3d.ZAxis), 0.4, 0.8
    )

    sample_pts = [Point3D(x, 0.2, z) for z in (1.0, 3.0) for x in (2.0, 6.0, 10.0)]
    sample_res = ProbeResult(
        "probe_grid",
        sample_pts,
        {
            "U": [[0.25, 0.0, 0.15]] * len(sample_pts),
            "T": [296.15] * len(sample_pts),
            "p_rgh": [0.0] * len(sample_pts),
        },
    )

    # ------------------------------------------------------------------
    # Snippet 1: Warm Floor (30 C) & Opaque Atrium/Lantern Walls -> BF Face
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()

    # Lane A (top): Warm Floor (0,0,0 -> 12x0.4) + BF Wall (30 C) -> BF Face (floor)
    s_flr, flr_row = _build_planar_rect_row(
        s1, "XY Plane", "0,0,0", "0 To 12.0", "0 To 0.4", "Warm Floor", 680.0, 80.0
    )
    f_flr = s1.comp("BF Face", 0, 0, nick="floor")
    s1.align_right_of_port(f_flr, s_flr, src_out="S", dst_port="_geo", gap_x=380.0)
    s1.wire(s_flr, f_flr, "_geo", "S")

    p_flr_name = s1.compact_panel("floor", width=56)
    s1.align_left_of_port(p_flr_name, f_flr, "_name_", gap_x=48.0)
    s1.wire(p_flr_name, f_flr, "_name_")

    bc_flr = s1.comp("BF Wall", 0, 0, nick="Warm Floor BC")
    s1.align_left_of_port(bc_flr, f_flr, "_bc_", src_out="bc", gap_x=125.0, y_offset=44.0)
    s1.wire(bc_flr, f_flr, "_bc_", "bc")

    sl_temp = s1.slider("Floor Temp (C)", 30.0, 22.0, 45.0, 1, 0, 0)
    s1.align_left_of_port(sl_temp, bc_flr, "temperature_c_", gap_x=44.0)
    s1.wire(sl_temp, bc_flr, "temperature_c_")

    flr_objs = flr_row + [f_flr, p_flr_name, bc_flr, sl_temp]
    _, _, _, flr_bot = _group_bounds(flr_objs)

    # Lane B (below): 3 representative opaque walls + remaining 5 wall Breps -> Merge -> BF Face
    wall_specs = (
        ("XY Plane", "0,0,4.0", "0 To 4.0", "0 To 0.4", "Roof West"),
        ("XY Plane", "4.0,0,6.5", "0 To 4.0", "0 To 0.4", "Lantern Roof"),
        ("YZ Plane", "4.0,0,4.0", "0 To 0.4", "0 To 2.5", "Lantern West"),
    )
    cursor_y = flr_bot + 42.0
    srf_comps = []
    for plane_name, org_txt, u_txt, v_txt, nick in wall_specs:
        srf, row_objs = _build_planar_rect_row(
            s1, plane_name, org_txt, u_txt, v_txt, nick, 680.0, cursor_y
        )
        _, r_top, _, r_bot = _group_bounds(row_objs)
        if r_top < cursor_y:
            _shift_group(row_objs, 0.0, cursor_y - r_top)
            _, r_top, _, r_bot = _group_bounds(row_objs)
        cursor_y = r_bot + 26.0
        srf_comps.append(srf)

    other_cap = s1.named_data("Other 5 Walls", other_wall_breps, 580.0, cursor_y)
    _, oc_top, _, oc_bot = _group_bounds([other_cap])
    if oc_top < cursor_y:
        _shift_group([other_cap], 0.0, cursor_y - oc_top)
    # Right-align Other 5 Walls capsule with Boundary Surfaces column
    srf_right = float(_refresh_layout(srf_comps[-1]).Right)
    oc_b = _refresh_layout(other_cap)
    bne._move_obj(other_cap, srf_right - float(oc_b.Right), 0.0)
    _refresh_layout(other_cap)

    mid_y = 0.5 * (
        float(_refresh_layout(srf_comps[0]).Top) + float(_refresh_layout(other_cap).Bottom)
    )
    walls_m = s1.merge_comp(880.0, mid_y - 36.0, 4, nick="Atrium Walls")
    for idx, sw in enumerate(srf_comps):
        s1.wire(sw, walls_m, idx, "S")
    s1.wire(other_cap, walls_m, 3)

    f_walls = s1.comp("BF Face", 0, 0, nick="walls")
    s1.align_right_of_port(f_walls, walls_m, src_out="R", dst_port="_geo", gap_x=155.0)
    # Align walls BF Face horizontally with floor BF Face
    flr_left = float(_refresh_layout(f_flr).Left)
    fw_left = float(_refresh_layout(f_walls).Left)
    if flr_left > fw_left:
        bne._move_obj(f_walls, flr_left - fw_left, 0.0)
        _refresh_layout(f_walls)
    s1.wire(walls_m, f_walls, "_geo", "R")

    p_wname = s1.compact_panel("atrium_wall", width=86)
    s1.align_left_of_port(p_wname, f_walls, "_name_", gap_x=48.0)
    s1.wire(p_wname, f_walls, "_name_")

    _assert_snippet_no_overlap(s1, "gh_snippet_01_atrium_floor_walls.png")
    outputs["gh_snippet_01_atrium_floor_walls.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_atrium_floor_walls.png", zoom=1.32, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 2: Symmetry Planes, Refined Low Inlet (0.5 m/s, 20 C),
    #            Refined Lantern Outlet & Merge All Faces (crossing-free)
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()
    face_x = 920.0

    # Lane 0: Symmetry planes (4 XZ planes on Y=0, 0.4)
    f_sym = s2.comp("BF Face", face_x, 165.0, nick="symmetry")
    sym_geo = s2.named_data("Symmetry Geos (4)", sym_breps)
    sym_name = s2.compact_panel("symmetry", width=72, height=17)
    bc_sym = s2.comp("BF Boundary Condition", 0, 0, nick="Symmetry BC")
    s2.align_left_of_port(sym_geo, f_sym, "_geo", gap_x=54.0, y_offset=-6.0)
    s2.wire(sym_geo, f_sym, "_geo")
    s2.align_left_of_port(sym_name, f_sym, "_name_", gap_x=54.0, y_offset=2.0)
    s2.wire(sym_name, f_sym, "_name_")
    s2.align_left_of_port(bc_sym, f_sym, "_bc_", src_out="bc", gap_x=185.0)
    s2.wire(bc_sym, f_sym, "_bc_", "bc")

    p_sym_type = s2.compact_panel("SymmetryBC", width=92, height=17)
    s2.align_left_of_port(p_sym_type, bc_sym, "_bc_type_", gap_x=44.0)
    s2.wire(p_sym_type, bc_sym, "_bc_type_")

    lane0_objs = [f_sym, sym_geo, sym_name, bc_sym, p_sym_type]
    _, _, _, l0_bot = _group_bounds(lane0_objs)

    # Lane 1: Low Inlet (x=0, z in [0, 0.6], U=(0.5,0,0), T=20 C, refine 1..2)
    f_in = s2.comp("BF Face", face_x, l0_bot + 56.0, nick="inlet")
    in_geo = s2.named_data("Low Inlet", in_brep)
    in_name = s2.compact_panel("inlet", width=52, height=17)
    p_in_rmin = s2.compact_panel("1", width=36, height=17)
    p_in_rmax = s2.compact_panel("2", width=36, height=17)
    bc_in = s2.comp("BF Inlet", 0, 0)

    s2.align_left_of_port(in_geo, f_in, "_geo", gap_x=54.0, y_offset=-6.0)
    s2.wire(in_geo, f_in, "_geo")
    s2.align_left_of_port(in_name, f_in, "_name_", gap_x=54.0, y_offset=2.0)
    s2.wire(in_name, f_in, "_name_")
    s2.align_left_of_port(p_in_rmin, f_in, "_refine_min_", gap_x=54.0, y_offset=-1.0)
    s2.wire(p_in_rmin, f_in, "_refine_min_")
    s2.align_left_of_port(p_in_rmax, f_in, "_refine_max_", gap_x=54.0, y_offset=2.0)
    s2.wire(p_in_rmax, f_in, "_refine_max_")
    s2.align_left_of_port(bc_in, f_in, "_bc_", src_out="bc", gap_x=185.0)
    s2.wire(bc_in, f_in, "_bc_", "bc")

    vec_in = s2.comp("Unit X", 0, 0, nick="U_in")
    p_tin = s2.compact_panel("20.0", width=48, height=17)
    s2.stack_inputs_aligned(bc_in, [
        ("_velocity", vec_in, "V"),
        ("_temperature_c_", p_tin),
    ], gap_x=48.0, min_gap_y=6.0)
    p_u = s2.compact_panel("0.5", width=44, height=17)
    s2.align_left_of_port(p_u, vec_in, "F", gap_x=40.0)
    s2.wire(p_u, vec_in, "F")

    lane1_objs = [f_in, in_geo, in_name, p_in_rmin, p_in_rmax, bc_in, vec_in, p_tin, p_u]
    _, l1_top, _, l1_bot = _group_bounds(lane1_objs)
    if l1_top < l0_bot + 32.0:
        _shift_group(lane1_objs, 0.0, (l0_bot + 32.0) - l1_top)
        _, l1_top, _, l1_bot = _group_bounds(lane1_objs)

    # Lane 2: Lantern Outlet (x=8.0, z in [5.2, 6.0], p=0, refine 1..2)
    f_out = s2.comp("BF Face", face_x, l1_bot + 56.0, nick="outlet")
    out_geo = s2.named_data("Lantern Outlet", out_brep)
    out_name = s2.compact_panel("outlet", width=56, height=17)
    p_out_rmin = s2.compact_panel("1", width=36, height=17)
    p_out_rmax = s2.compact_panel("2", width=36, height=17)
    bc_out = s2.comp("BF Outlet", 0, 0)

    s2.align_left_of_port(out_geo, f_out, "_geo", gap_x=54.0, y_offset=-6.0)
    s2.wire(out_geo, f_out, "_geo")
    s2.align_left_of_port(out_name, f_out, "_name_", gap_x=54.0, y_offset=2.0)
    s2.wire(out_name, f_out, "_name_")
    s2.align_left_of_port(p_out_rmin, f_out, "_refine_min_", gap_x=54.0, y_offset=-1.0)
    s2.wire(p_out_rmin, f_out, "_refine_min_")
    s2.align_left_of_port(p_out_rmax, f_out, "_refine_max_", gap_x=54.0, y_offset=2.0)
    s2.wire(p_out_rmax, f_out, "_refine_max_")
    s2.align_left_of_port(bc_out, f_out, "_bc_", src_out="bc", gap_x=185.0)
    s2.wire(bc_out, f_out, "_bc_", "bc")

    lane2_objs = [f_out, out_geo, out_name, p_out_rmin, p_out_rmax, bc_out]
    _, l2_top, _, _ = _group_bounds(lane2_objs)
    if l2_top < l1_bot + 32.0:
        _shift_group(lane2_objs, 0.0, (l1_bot + 32.0) - l2_top)

    # Upstream Floor Face & Wall Faces capsules positioned cleanly ABOVE f_sym,
    # right-aligned with the BF Face column so all 5 wires to All Faces flow strictly
    # top-to-bottom with zero crossings over any component.
    f_sym_b = _refresh_layout(f_sym)
    flr_cap = s2.named_data("Floor Face", "floor", float(f_sym_b.Left), float(f_sym_b.Top) - 96.0)
    w_cap = s2.named_data("Wall Faces", "atrium_wall", float(f_sym_b.Left), float(f_sym_b.Top) - 58.0)
    for cap_obj in (flr_cap, w_cap):
        cb = _refresh_layout(cap_obj)
        bne._move_obj(cap_obj, float(f_sym_b.Right) - float(cb.Right), 0.0)
        _refresh_layout(cap_obj)

    all_m = s2.merge_comp(float(f_sym_b.Right) + 170.0, float(_refresh_layout(f_in).Top) - 24.0, 5, nick="All Faces")
    s2.wire(flr_cap, all_m, 0)
    s2.wire(w_cap, all_m, 1)
    s2.wire(f_sym, all_m, 2, "faces")
    s2.wire(f_in, all_m, 3, "faces")
    s2.wire(f_out, all_m, 4, "faces")

    _assert_snippet_no_overlap(s2, "gh_snippet_02_openings_and_symmetry.png")
    outputs["gh_snippet_02_openings_and_symmetry.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_openings_and_symmetry.png", zoom=1.28, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 3: Domain Envelope -> BF Room -> BF Auto Mesh (0.25, Fluid Point)
    #            -> BF Model (indoor, 06_roof_lantern)
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()
    am = s3.comp("BF Auto Mesh", 980.0, 140.0)

    p_cs = s3.compact_panel("0.25", width=50)
    s3.align_left_of_port(p_cs, am, "cell_size_", gap_x=52.0)
    s3.wire(p_cs, am, "cell_size_")

    loc_pt = s3.comp("Construct Point", 0, 0, nick="Fluid Point", preview=False)
    s3.align_left_of_port(loc_pt, am, "loc_in_mesh_", src_out="Pt", gap_x=56.0)
    s3.wire(loc_pt, am, "loc_in_mesh_", "Pt")
    p_lx = s3.compact_panel("6.0", width=44)
    p_ly = s3.compact_panel("0.2", width=44)
    p_lz = s3.compact_panel("2.0", width=44)
    s3.stack_inputs_aligned(loc_pt, [
        ("X", p_lx),
        ("Y", p_ly),
        ("Z", p_lz),
    ], gap_x=40.0, min_gap_y=2.0)

    room = s3.comp("BF Room", 0, 0, nick="Mesh Envelope")
    s3.align_left_of_port(room, am, "_domain", src_out="room", gap_x=320.0)
    s3.wire(room, am, "_domain", "room")

    p_rname = s3.compact_panel("atrium_env", width=86)
    s3.align_left_of_port(p_rname, room, "_name_", gap_x=48.0)
    s3.wire(p_rname, room, "_name_")

    env_box = s3.comp("Domain Box", 0, 0, nick="Domain Envelope", preview=False)
    s3.align_left_of_port(env_box, room, "_geo", src_out="B", gap_x=170.0)
    s3.wire(env_box, room, "_geo", "B")
    s3.stack_inputs_aligned(env_box, [
        ("X", s3.compact_panel("0 To 12.0", width=76)),
        ("Y", s3.compact_panel("0 To 0.4", width=70)),
        ("Z", s3.compact_panel("0 To 6.5", width=70)),
    ], gap_x=42.0, min_gap_y=2.0)

    mdl = s3.comp("BF Model", 0, 0)
    s3.align_right_of_port(mdl, am, src_out="mesh_settings", dst_port="mesh_settings_", gap_x=235.0)
    s3.wire(am, mdl, "mesh_settings_", "mesh_settings")

    all_cap = s3.named_data("All Faces", "faces")
    s3.align_left_of_port(all_cap, mdl, "faces_", gap_x=52.0)
    s3.wire(all_cap, mdl, "faces_")
    s3.flatten(mdl, "faces_")

    s3.stack_inputs_aligned(mdl, [
        ("_study_type_", s3.compact_panel("indoor", width=62)),
        ("_name_", s3.compact_panel("06_roof_lantern", width=116)),
    ], gap_x=52.0, min_gap_y=4.0)

    _clear_band_below(s3, (loc_pt, p_lx, p_ly, p_lz), excluded_objs=(am, mdl, all_cap))

    _assert_snippet_no_overlap(s3, "gh_snippet_03_mesh_and_model.png")
    outputs["gh_snippet_03_mesh_and_model.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_mesh_and_model.png", zoom=1.25, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: RealizableKE Closure & Buoyant BF Indoor Airflow Recipe
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()
    rec = s4.comp("BF Indoor Airflow Recipe", 900.0, 120.0)

    t_buoy = s4.toggle("Buoyant", True, 0, 0)
    sl_iter = s4.slider("Iterations", 800, 50, 2000, 0, 0, 0)
    m_cap = s4.named_data("BF Model", "model")
    t_write = s4.toggle("Write Only", False, 0, 0)
    t_run = s4.toggle("Run CFD", False, 0, 0)

    s4.stack_inputs_aligned(rec, [
        ("_buoyant_", t_buoy),
        ("_end_time_", sl_iter),
        ("model_", m_cap),
        ("_write_", t_write),
        ("run_", t_run),
    ], gap_x=54.0, min_gap_y=6.0)

    sl_left = float(_refresh_layout(sl_iter).Left)
    rec_left = float(_refresh_layout(rec).Left)
    turb_gap = (rec_left - sl_left) + 52.0
    turb = s4.comp("BF Turbulence Model", 0, 0)
    s4.align_left_of_port(turb, rec, "turbulence_", src_out="turbulence", gap_x=turb_gap)
    s4.wire(turb, rec, "turbulence_", "turbulence")

    p_turb = s4.compact_panel("RealizableKE", width=94)
    s4.align_left_of_port(p_turb, turb, "_model_", gap_x=44.0)
    s4.wire(p_turb, turb, "_model_")

    _assert_snippet_no_overlap(s4, "gh_snippet_04_buoyant_solve.png")
    outputs["gh_snippet_04_buoyant_solve.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_buoyant_solve.png", zoom=1.40, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: XZ-Plane Probe Sampling (60x32) & Ladybug Tools Preview
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    # Row 1: XZ Plane (0,0.2,0) -> Rectangle (12x6.5) -> Boundary Surfaces
    #        -> Mesh Surface (60x32) -> BF Post Probe Grid -> BF Run PostProcess
    rpp = s5.comp("BF Run PostProcess", 1480.0, 120.0)
    ppg = s5.comp("BF Post Probe Grid", 0, 0)
    sol_cap = s5.named_data("solution", "C:/runs/06_roof_lantern")
    t_post = s5.toggle("Run Post", False, 0, 0)
    s5.stack_inputs_aligned(rpp, [
        ("_case_dir", sol_cap),
        ("samplers_", ppg, "probe_cloud"),
        ("_run", t_post),
    ], gap_x=58.0, min_gap_y=12.0)
    bne._move_obj(ppg, -70.0, 0.0)
    _refresh_layout(ppg)

    msrf = s5.comp("Mesh Surface", 0, 0, nick="Probe Mesh", preview=False)
    s5.stack_inputs_aligned(ppg, [
        ("_geo", msrf, "M"),
        ("_name_", s5.compact_panel("probe_grid", width=82)),
        ("_fields_", s5.panel("U\nT\np_rgh", 0, 0, width=74, height=62)),
    ], gap_x=50.0, min_gap_y=10.0)
    bne._move_obj(msrf, -58.0, 0.0)
    _refresh_layout(msrf)

    bsrf = s5.comp("Boundary Surfaces", 0, 0, preview=False)
    s5.stack_inputs_aligned(msrf, [
        ("S", bsrf, "S"),
        ("U", s5.compact_panel("60", width=44)),
        ("V", s5.compact_panel("32", width=44)),
    ], gap_x=48.0, min_gap_y=8.0)

    rect = s5.comp("Rectangle", 0, 0, preview=False)
    s5.align_left_of_port(rect, bsrf, "E", src_out="R", gap_x=52.0)
    s5.wire(rect, bsrf, "E", "R")

    xz = s5.comp("XZ Plane", 0, 0, nick="XZ", preview=False)
    s5.stack_inputs_aligned(rect, [
        ("P", xz, "P"),
        ("X", s5.compact_panel("0 To 12.0", width=76)),
        ("Y", s5.compact_panel("0 To 6.5", width=72)),
    ], gap_x=48.0, min_gap_y=8.0)

    p_orig = s5.compact_panel("0,0.2,0", width=74)
    s5.align_left_of_port(p_orig, xz, "O", gap_x=42.0)
    s5.wire(p_orig, xz, "O")

    # Row 2: BF Load Probe Result + LB Color Range / Legend -> LB Preview VisualizationSet
    lpr = s5.comp("BF Load Probe Result", 1040.0, 560.0)
    res_cap = s5.named_data("result_json", sample_res)
    fld_vl = s5.value_list("Field", [("U", '"U"'), ("T", '"T"'), ("p_rgh", '"p_rgh"')], 1, 0, 0)
    lp = s5.comp("LB Legend Parameters", 0, 0)
    p_cm = s5.compact_panel("1", width=38)

    s5.stack_inputs_aligned(lpr, [
        ("_probe_result", res_cap),
        ("_field_", fld_vl),
        ("legend_par_", lp, "leg_par"),
        ("color_mode_", p_cm),
    ], gap_x=64.0, min_gap_y=12.0)

    bne._move_obj(lp, -120.0, 0.0)
    _refresh_layout(lp)

    cr = s5.comp("LB Color Range", 0, 0)
    s5.align_left_of_port(cr, lp, "colors_", src_out="colors", gap_x=54.0)
    s5.wire(cr, lp, "colors_", "colors")
    p_idx = s5.compact_panel("0", width=38)
    s5.align_left_of_port(p_idx, cr, "_index_", gap_x=42.0)
    s5.wire(p_idx, cr, "_index_")

    pvs = s5.comp("LB Preview VisualizationSet", 0, 0)
    s5.align_right_of_port(pvs, lpr, src_out="vis_set", dst_port="_vis_set", gap_x=66.0)
    s5.wire(lpr, pvs, "_vis_set", "vis_set")

    _clear_band_below(s5, (lpr, res_cap, fld_vl, lp, p_cm, cr, p_idx, pvs), pad_x=24.0, pad_y=36.0)

    _assert_snippet_no_overlap(s5, "gh_snippet_05_post_and_preview.png")
    outputs["gh_snippet_05_post_and_preview.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_post_and_preview.png", zoom=1.32, solve=False
    )

    return outputs
