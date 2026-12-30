# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for classic-03.

Targets ``examples/grasshopper/classics/03_square_elbow.gh`` (3D steady RANS
secondary flow in a 90-degree square duct bend). Reuses
``capture_gh_snippets.SnippetBuilder`` so every snippet has straight horizontal
port-aligned wires, zero bounding-box or Sunglasses overlaps, named parameter
capsules, and zero spurious orange warning badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_classic_03 import build_classic_03_snippets
    build_classic_03_snippets("wiki/assets/classic-03-square-elbow")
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


def build_classic_03_snippets(output_dir):
    """Generate 6 crisp, port-aligned, zero-warning Grasshopper snippets for 03_square_elbow."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    # ------------------------------------------------------------------
    # Snippet 1: Centerline Rail (Line + Arc 3Pt + Line -> Join Curves)
    #            + 1x1 m YZ Section -> Sweep1 Elbow Tube
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()
    swp = s1.comp("Sweep1", 1180, 260, nick="Elbow Tube", preview=False)
    rail = s1.comp("Join Curves", 0, 0, nick="Centerline", preview=False)
    sec_rect = s1.comp("Rectangle", 0, 0, nick="Section 1x1 m", preview=False)

    s1.stack_inputs_aligned(swp, [
        ("R", rail, "C"),
        ("S", sec_rect, "R"),
    ], gap_x=64.0, min_gap_y=28.0)

    # Push section lane comfortably below the centerline branch
    bne._move_obj(sec_rect, -120.0, 140.0)
    _refresh_layout(sec_rect)

    # Upper branch: Rail Parts Merge -> Join Curves
    jm = s1.merge_comp(0, 0, 3, nick="Rail Parts")
    s1.align_left_of_port(jm, rail, "C", src_out="R", gap_x=56.0)
    s1.wire(jm, rail, "C", "R")

    jm_b = _refresh_layout(jm)
    cx = float(jm_b.Left) - 185.0
    cy_mid = float(jm_b.Top) + float(jm_b.Height) * 0.5
    l1 = s1.comp("Line", cx, cy_mid - 125.0, nick="Inlet Leg", preview=False)
    arc = s1.comp("Arc 3Pt", cx, cy_mid, nick="90 deg Bend", preview=False)
    l2 = s1.comp("Line", cx, cy_mid + 135.0, nick="Outlet Leg", preview=False)

    s1.wire(l1, jm, 0, "L")
    s1.wire(arc, jm, 1, "A")
    s1.wire(l2, jm, 2, "L")

    s1.stack_inputs_aligned(l1, [
        ("A", s1.compact_panel("0,0,0", width=62)),
        ("B", s1.compact_panel("2.0,0,0", width=68)),
    ], gap_x=44.0, min_gap_y=4.0)

    s1.stack_inputs_aligned(arc, [
        ("A", s1.compact_panel("2.0,0,0", width=68)),
        ("B", s1.compact_panel("3.626,0.674,0", width=98)),
        ("C", s1.compact_panel("4.3,2.3,0", width=76)),
    ], gap_x=44.0, min_gap_y=4.0)

    s1.stack_inputs_aligned(l2, [
        ("A", s1.compact_panel("4.3,2.3,0", width=76)),
        ("B", s1.compact_panel("4.3,4.3,0", width=76)),
    ], gap_x=44.0, min_gap_y=4.0)

    # Lower branch: YZ Plane -> Rectangle (-0.5 To 0.5, -0.5 To 0.5)
    sec_pln = s1.comp("YZ Plane", 0, 0, nick="YZ Plane", preview=False)
    p_xdom = s1.compact_panel("-0.5 To 0.5", width=86)
    p_ydom = s1.compact_panel("-0.5 To 0.5", width=86)
    s1.stack_inputs_aligned(sec_rect, [
        ("P", sec_pln, "P"),
        ("X", p_xdom),
        ("Y", p_ydom),
    ], gap_x=50.0, min_gap_y=8.0)

    p_sec_o = s1.compact_panel("0,0,0", width=62)
    s1.align_left_of_port(p_sec_o, sec_pln, "O", gap_x=44.0)
    s1.wire(p_sec_o, sec_pln, "O")

    _clear_band_below(s1, (sec_rect, sec_pln, p_xdom, p_ydom, p_sec_o), excluded_objs=(swp,))

    _assert_snippet_no_overlap(s1, "gh_snippet_01_centerline_sweep.png")
    outputs["gh_snippet_01_centerline_sweep.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_centerline_sweep.png", zoom=1.40, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 2: Single-Patch Curved Wall + Planar Inlet & Outlet Caps -> All Faces
    # ------------------------------------------------------------------
    p0 = rg.Point3d(0.0, 0.0, 0.0)
    p1 = rg.Point3d(2.0, 0.0, 0.0)
    pm = rg.Point3d(3.626, 0.674, 0.0)
    p2 = rg.Point3d(4.3, 2.3, 0.0)
    p3 = rg.Point3d(4.3, 4.3, 0.0)
    rail_parts = [rg.LineCurve(p0, p1), rg.ArcCurve(rg.Arc(p1, pm, p2)), rg.LineCurve(p2, p3)]
    rail_crv = rg.Curve.JoinCurves(rail_parts, 1e-3)[0]
    sec_pln = rg.Plane(p0, rg.Vector3d.YAxis, rg.Vector3d.ZAxis)
    sec_crv = rg.Rectangle3d(sec_pln, rg.Interval(-0.5, 0.5), rg.Interval(-0.5, 0.5)).ToNurbsCurve()
    sweeps = rg.Brep.CreateFromSweep(rail_crv, sec_crv, True, 1e-3)
    elbow_tube_brep = sweeps[0] if sweeps else None

    s2 = SnippetBuilder()
    lane_ys = (100.0, 340.0, 600.0)
    f_wall = s2.comp("BF Face", 1040, lane_ys[0], nick="elbow_wall")
    f_in = s2.comp("BF Face", 1040, lane_ys[1], nick="inlet")
    f_out = s2.comp("BF Face", 1040, lane_ys[2], nick="outlet")

    # Lane 1: Elbow Tube -> BF Face (elbow_wall, _as_mesh_ = True)
    t_single = s2.toggle("Single Patch", True, 0, 0)
    s2.stack_inputs_aligned(f_wall, [
        ("_geo", s2.named_data("Elbow Tube", elbow_tube_brep)),
        ("_name_", s2.compact_panel("elbow_wall", width=84)),
        ("_as_mesh_", t_single),
    ], gap_x=56.0, min_gap_y=8.0)

    # Lane 2: Section 1x1 m -> Boundary Surfaces (Inlet Cap) + 1.2 -> Unit X -> BF Inlet -> BF Face (inlet)
    in_cap = s2.comp("Boundary Surfaces", 0, 0, nick="Inlet Cap", preview=False)
    p_in_name = s2.compact_panel("inlet", width=56)
    bc_in = s2.comp("BF Inlet", 0, 0)
    s2.stack_inputs_aligned(f_in, [
        ("_geo", in_cap, "S"),
        ("_name_", p_in_name),
        ("_bc_", bc_in, "bc"),
    ], gap_x=56.0, min_gap_y=12.0)

    bne._move_obj(in_cap, -105.0, 0.0)
    _refresh_layout(in_cap)
    bne._move_obj(bc_in, -105.0, 0.0)
    _refresh_layout(bc_in)

    sec_ref = s2.named_data("Section 1x1 m", sec_crv)
    s2.align_left_of_port(sec_ref, in_cap, "E", gap_x=48.0)
    s2.wire(sec_ref, in_cap, "E")

    vec_in = s2.comp("Unit X", 0, 0, nick="U_in")
    s2.align_left_of_port(vec_in, bc_in, "_velocity", src_out="V", gap_x=48.0)
    s2.wire(vec_in, bc_in, "_velocity", "V")
    p_u = s2.compact_panel("1.2", width=48)
    s2.align_left_of_port(p_u, vec_in, "F", gap_x=42.0)
    s2.wire(p_u, vec_in, "F")

    lane2_objs = (f_in, in_cap, p_in_name, bc_in, sec_ref, vec_in, p_u)
    _clear_band_below(s2, lane2_objs, excluded_objs=(f_out,), pad_x=20.0, pad_y=28.0)

    # Lane 3: XZ Plane (4.3,4.3,0) -> Rectangle -> Boundary Surfaces (Outlet Cap) + BF Outlet -> BF Face (outlet)
    out_cap = s2.comp("Boundary Surfaces", 0, 0, nick="Outlet Cap", preview=False)
    p_out_name = s2.compact_panel("outlet", width=58)
    bc_out = s2.comp("BF Outlet", 0, 0)
    s2.stack_inputs_aligned(f_out, [
        ("_geo", out_cap, "S"),
        ("_name_", p_out_name),
        ("_bc_", bc_out, "bc"),
    ], gap_x=56.0, min_gap_y=12.0)

    bne._move_obj(out_cap, -105.0, 0.0)
    _refresh_layout(out_cap)
    bne._move_obj(bc_out, -105.0, 0.0)
    _refresh_layout(bc_out)

    out_rect = s2.comp("Rectangle", 0, 0, nick="Outlet Rect", preview=False)
    s2.align_left_of_port(out_rect, out_cap, "E", src_out="R", gap_x=48.0)
    s2.wire(out_rect, out_cap, "E", "R")

    out_pln = s2.comp("XZ Plane", 0, 0, nick="XZ Plane", preview=False)
    p_out_x = s2.compact_panel("-0.5 To 0.5", width=84)
    p_out_y = s2.compact_panel("-0.5 To 0.5", width=84)
    s2.stack_inputs_aligned(out_rect, [
        ("P", out_pln, "P"),
        ("X", p_out_x),
        ("Y", p_out_y),
    ], gap_x=46.0, min_gap_y=6.0)

    p_out_o = s2.compact_panel("4.3,4.3,0", width=76)
    s2.align_left_of_port(p_out_o, out_pln, "O", gap_x=42.0)
    s2.wire(p_out_o, out_pln, "O")

    lane3_objs = (f_out, out_cap, p_out_name, bc_out, out_rect, out_pln, p_out_x, p_out_y, p_out_o)
    _clear_band_below(s2, lane3_objs, pad_x=20.0, pad_y=28.0)

    faces_m = s2.merge_comp(1310, 340, 3, nick="All Faces")
    s2.wire(f_wall, faces_m, 0, "faces")
    s2.wire(f_in, faces_m, 1, "faces")
    s2.wire(f_out, faces_m, 2, "faces")

    _assert_snippet_no_overlap(s2, "gh_snippet_02_caps_and_bcs.png")
    outputs["gh_snippet_02_caps_and_bcs.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_caps_and_bcs.png", zoom=1.30, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 3: Cap Holes -> BF Room -> BF Auto Mesh (0.12, Fluid Point) -> BF Model
    # Strict BF Model port order: faces_ (1), mesh_settings_ (4), _study_type_ (7), _name_ (8)
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()
    mdl = s3.comp("BF Model", 1560, 220)

    # Direct column left of BF Model (All Faces, indoor, 03_square_elbow)
    p_faces = s3.named_data("All Faces", "all_faces")
    p_stype = s3.compact_panel("indoor", width=64)
    p_mname = s3.compact_panel("03_square_elbow", width=116)
    s3.stack_inputs_aligned(mdl, [
        ("faces_", p_faces),
        ("_study_type_", p_stype),
        ("_name_", p_mname),
    ], gap_x=52.0, min_gap_y=8.0)

    # Place BF Auto Mesh strictly to the left of the panel column on mesh_settings_
    am = s3.comp("BF Auto Mesh", 0, 0)
    s3.align_left_of_port(am, mdl, "mesh_settings_", src_out="mesh_settings", gap_x=225.0)
    s3.wire(am, mdl, "mesh_settings_", "mesh_settings")

    # Direct inputs left of BF Auto Mesh: cell_size_ (2) and loc_in_mesh_ (7)
    p_cs = s3.compact_panel("0.12", width=52)
    s3.align_left_of_port(p_cs, am, "cell_size_", gap_x=48.0)
    s3.wire(p_cs, am, "cell_size_")

    loc_pt = s3.comp("Construct Point", 0, 0, nick="Fluid Point", preview=False)
    s3.align_left_of_port(loc_pt, am, "loc_in_mesh_", src_out="Pt", gap_x=64.0)
    s3.wire(loc_pt, am, "loc_in_mesh_", "Pt")

    p_lx = s3.compact_panel("1.0", width=46)
    p_ly = s3.compact_panel("0.0", width=46)
    p_lz = s3.compact_panel("0.0", width=46)
    s3.stack_inputs_aligned(loc_pt, [
        ("X", p_lx),
        ("Y", p_ly),
        ("Z", p_lz),
    ], gap_x=42.0, min_gap_y=4.0)

    # Place BF Room strictly left of BF Auto Mesh's cell_size_ column on _domain (0)
    room = s3.comp("BF Room", 0, 0, nick="Mesh Envelope")
    s3.align_left_of_port(room, am, "_domain", src_out="room", gap_x=235.0)
    s3.wire(room, am, "_domain", "room")

    # Inputs left of BF Room: _geo (0) via Cap Holes and _name_ (1)
    p_rname = s3.compact_panel("square_elbow_env", width=124)
    s3.align_left_of_port(p_rname, room, "_name_", gap_x=48.0)
    s3.wire(p_rname, room, "_name_")

    cap = s3.comp("Cap Holes", 0, 0, nick="Elbow Envelope", preview=False)
    s3.align_left_of_port(cap, room, "_geo", src_out="B", gap_x=205.0)
    s3.wire(cap, room, "_geo", "B")

    tube_ref = s3.named_data("Elbow Tube", elbow_tube_brep)
    s3.align_left_of_port(tube_ref, cap, "B", gap_x=48.0)
    s3.wire(tube_ref, cap, "B")

    # Guarantee Fluid Point sub-chain sits cleanly below BF Room if they overlap horizontally
    _clear_band_below(s3, (loc_pt, p_lx, p_ly, p_lz), excluded_objs=(am, mdl, p_faces, p_stype, p_mname))

    _assert_snippet_no_overlap(s3, "gh_snippet_03_mesh_and_model.png")
    outputs["gh_snippet_03_mesh_and_model.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_mesh_and_model.png", zoom=1.30, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: BF Turbulence Model (KEpsilon) -> BF Indoor Airflow Recipe
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()
    rec = s4.comp("BF Indoor Airflow Recipe", 1040, 140)

    t_buoy = s4.toggle("Buoyant", False, 0, 0)
    sl_iter = s4.slider("Iterations", 700, 50, 2000, 0, 0, 0)
    mdl_ref = s4.named_data("BF Model", "model")
    t_write = s4.toggle("Write Only", False, 0, 0)
    t_run = s4.toggle("Run CFD", False, 0, 0)

    s4.stack_inputs_aligned(rec, [
        ("_buoyant_", t_buoy),
        ("_end_time_", sl_iter),
        ("model_", mdl_ref),
        ("_write_", t_write),
        ("run_", t_run),
    ], gap_x=54.0, min_gap_y=8.0)

    # Place BF Turbulence Model strictly left of the Iterations slider so wire runs cleanly into turbulence_
    sl_b = _refresh_layout(sl_iter)
    rec_b = _refresh_layout(rec)
    turb_gap = (float(rec_b.Left) - float(sl_b.Left)) + 48.0
    turb = s4.comp("BF Turbulence Model", 0, 0)
    s4.align_left_of_port(turb, rec, "turbulence_", src_out="turbulence", gap_x=turb_gap)
    s4.wire(turb, rec, "turbulence_", "turbulence")

    p_turb = s4.compact_panel("KEpsilon", width=72)
    s4.align_left_of_port(p_turb, turb, "_model_", gap_x=44.0)
    s4.wire(p_turb, turb, "_model_")

    _assert_snippet_no_overlap(s4, "gh_snippet_04_rans_solve.png")
    outputs["gh_snippet_04_rans_solve.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_rans_solve.png", zoom=1.38, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: XY Probe Grid (60x60 on 5x5 m at z=0) -> BF Run PostProcess
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()
    rp = s5.comp("BF Run PostProcess", 1480, 140)
    ppg = s5.comp("BF Post Probe Grid", 0, 0)

    p_sol = s5.named_data("solution", "solution")
    t_post = s5.toggle("Run Post", False, 0, 0)
    s5.stack_inputs_aligned(rp, [
        ("_case_dir", p_sol),
        ("_run", t_post),
    ], gap_x=54.0, min_gap_y=12.0)

    # Place BF Post Probe Grid cleanly left of the solution/Run Post column on samplers_
    col_left = min(float(_refresh_layout(p_sol).Left), float(_refresh_layout(t_post).Left))
    ppg_gap = (float(_refresh_layout(rp).Left) - col_left) + 52.0
    s5.align_left_of_port(ppg, rp, "samplers_", src_out="probe_cloud", gap_x=ppg_gap)
    s5.wire(ppg, rp, "samplers_", "probe_cloud")

    msrf = s5.comp("Mesh Surface", 0, 0, nick="Probe Mesh", preview=False)
    p_pname = s5.compact_panel("probe_grid", width=84)
    p_flds = s5.panel("U\np", 0, 0, width=60, height=48)
    s5.stack_inputs_aligned(ppg, [
        ("_geo", msrf, "M"),
        ("_name_", p_pname),
        ("_fields_", p_flds),
    ], gap_x=50.0, min_gap_y=10.0)

    bne._move_obj(msrf, -95.0, 0.0)
    _refresh_layout(msrf)

    bsrf = s5.comp("Boundary Surfaces", 0, 0, preview=False)
    s5.stack_inputs_aligned(msrf, [
        ("S", bsrf, "S"),
        ("U", s5.compact_panel("60", width=44)),
        ("V", s5.compact_panel("60", width=44)),
    ], gap_x=48.0, min_gap_y=8.0)

    rect = s5.comp("Rectangle", 0, 0, preview=False)
    s5.align_left_of_port(rect, bsrf, "E", src_out="R", gap_x=52.0)
    s5.wire(rect, bsrf, "E", "R")

    xy = s5.comp("XY Plane", 0, 0, nick="XY", preview=False)
    s5.stack_inputs_aligned(rect, [
        ("P", xy, "P"),
        ("X", s5.compact_panel("0 To 5.0", width=72)),
        ("Y", s5.compact_panel("0 To 5.0", width=72)),
    ], gap_x=48.0, min_gap_y=8.0)

    p_orig = s5.compact_panel("0,-0.6,0", width=76)
    s5.align_left_of_port(p_orig, xy, "O", gap_x=42.0)
    s5.wire(p_orig, xy, "O")

    _assert_snippet_no_overlap(s5, "gh_snippet_05_probe_sampling.png")
    outputs["gh_snippet_05_probe_sampling.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_probe_sampling.png", zoom=1.35, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 6: BF Load Probe Result + LB Color Range / Legend -> LB Preview
    # ------------------------------------------------------------------
    s6 = SnippetBuilder()
    lpr = s6.comp("BF Load Probe Result", 960, 120)
    p_res = s6.named_data("result_json", "bf_postprocess_result.json")
    fld_vl = s6.value_list("Field", [("U", '"U"'), ("p", '"p"')], 0, 0, 0)
    lp = s6.comp("LB Legend Parameters", 0, 0)
    p_cm = s6.compact_panel("1", width=38)

    s6.stack_inputs_aligned(lpr, [
        ("_probe_result", p_res),
        ("_field_", fld_vl),
        ("legend_par_", lp, "leg_par"),
        ("color_mode_", p_cm),
    ], gap_x=64.0, min_gap_y=12.0)

    bne._move_obj(lp, -120.0, 26.0)
    _refresh_layout(lp)

    cr = s6.comp("LB Color Range", 0, 0)
    s6.align_left_of_port(cr, lp, "colors_", src_out="colors", gap_x=54.0)
    s6.wire(cr, lp, "colors_", "colors")
    p_idx = s6.compact_panel("0", width=38)
    s6.align_left_of_port(p_idx, cr, "_index_", gap_x=42.0)
    s6.wire(p_idx, cr, "_index_")

    _clear_band_below(s6, (lp, cr, p_idx), excluded_objs=(lpr, p_cm))

    pvs = s6.comp("LB Preview VisualizationSet", 0, 0)
    s6.align_right_of_port(pvs, lpr, src_out="vis_set", dst_port="_vis_set", gap_x=66.0)
    s6.wire(lpr, pvs, "_vis_set", "vis_set")

    _assert_snippet_no_overlap(s6, "gh_snippet_06_ladybug_preview.png")
    outputs["gh_snippet_06_ladybug_preview.png"] = s6.render_to_png(
        out_dir / "gh_snippet_06_ladybug_preview.png", zoom=1.45, solve=False
    )

    return outputs
