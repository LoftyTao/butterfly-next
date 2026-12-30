# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for classic-01.

Targets ``examples/grasshopper/classics/01_backward_step.gh`` (2D steady RANS
turbulent backward-facing step flow with standard k-epsilon closure). Reuses
``capture_gh_snippets.SnippetBuilder`` so every snippet has straight horizontal
port-aligned wires, zero bounding-box or Sunglasses overlaps, named parameter
capsules, and zero spurious orange warning badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_classic_01 import build_classic_01_snippets
    build_classic_01_snippets("wiki/assets/classic-01-backward-step")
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

    # Give Plane breathing room left of the X/Y panels so its wire runs cleanly above them
    bne._move_obj(pln, -86.0, 0.0)
    _refresh_layout(pln)

    p_org = builder.compact_panel(origin_text, width=78)
    builder.align_left_of_port(p_org, pln, "O", gap_x=40.0)
    builder.wire(p_org, pln, "O")

    row_objs = [srf, rect, pln, px, py, p_org]
    return srf, row_objs


def build_classic_01_snippets(output_dir):
    """Generate 5 port-aligned, zero-warning Grasshopper snippets for 01_backward_step."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    # ------------------------------------------------------------------
    # Snippet 1: Parametric Step-Duct No-Slip Walls (4 planar faces -> BF Face)
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()
    rows = []
    specs = (
        ("XY Plane", "0,0,2.0", "0 To 24.0", "0 To 0.2", "Ceiling"),
        ("XY Plane", "0,0,1.0", "0 To 4.0", "0 To 0.2", "Inlet Floor"),
        ("YZ Plane", "4.0,0,0.0", "0 To 0.2", "0 To 1.0", "Step Wall"),
        ("XY Plane", "4.0,0,0.0", "0 To 20.0", "0 To 0.2", "Expansion Floor"),
    )
    cursor_y = 60.0
    srf_comps = []
    for plane_name, org_txt, u_txt, v_txt, nick in specs:
        srf, row_objs = _build_planar_rect_row(
            s1, plane_name, org_txt, u_txt, v_txt, nick, 680.0, cursor_y
        )
        _, r_top, _, r_bot = _group_bounds(row_objs)
        if r_top < cursor_y:
            _shift_group(row_objs, 0.0, cursor_y - r_top)
            _, r_top, _, r_bot = _group_bounds(row_objs)
        cursor_y = r_bot + 26.0
        srf_comps.append(srf)
        rows.append(row_objs)

    mid_y = 0.5 * (
        float(_refresh_layout(srf_comps[0]).Top) + float(_refresh_layout(srf_comps[-1]).Bottom)
    )
    walls_m = s1.merge_comp(890.0, mid_y - 36.0, 4, nick="Wall Geos")
    for idx, sw in enumerate(srf_comps):
        s1.wire(sw, walls_m, idx, "S")

    f_walls = s1.comp("BF Face", 0, 0, nick="walls")
    s1.align_right_of_port(f_walls, walls_m, src_out="R", dst_port="_geo", gap_x=150.0)
    s1.wire(walls_m, f_walls, "_geo", "R")

    p_wname = s1.compact_panel("step_wall", width=76)
    s1.align_left_of_port(p_wname, f_walls, "_name_", gap_x=48.0)
    s1.wire(p_wname, f_walls, "_name_")

    _assert_snippet_no_overlap(s1, "gh_snippet_01_step_geometry.png")
    outputs["gh_snippet_01_step_geometry.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_step_geometry.png", zoom=1.35, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 2: Inlet, Outlet & Symmetry Boundary Binding + Merge All Faces
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()
    face_x = 840.0

    def _rect_brep(plane, u_len, v_len):
        rec = rg.Rectangle3d(plane, float(u_len), float(v_len))
        breps = rg.Brep.CreatePlanarBreps(rec.ToNurbsCurve(), 1e-4)
        return breps[0] if breps else None

    in_brep = _rect_brep(rg.Plane(rg.Point3d(0.0, 0.0, 1.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis), 0.2, 1.0)
    out_brep = _rect_brep(rg.Plane(rg.Point3d(24.0, 0.0, 0.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis), 0.2, 2.0)
    sym_brep = _rect_brep(rg.Plane(rg.Point3d(4.0, 0.0, 0.0), rg.Vector3d.XAxis, rg.Vector3d.ZAxis), 20.0, 2.0)

    # Lane 0 (top): Inlet face (x=0, z in [1,2], U=(2,0,0) m/s)
    f_in = s2.comp("BF Face", face_x, 90.0, nick="inlet")
    in_geo = s2.named_data("Inlet Face", in_brep)
    in_name = s2.compact_panel("inlet", width=54)
    bc_in = s2.comp("BF Inlet", 0, 0)
    s2.align_left_of_port(in_geo, f_in, "_geo", gap_x=54.0)
    s2.wire(in_geo, f_in, "_geo")
    s2.align_left_of_port(in_name, f_in, "_name_", gap_x=54.0)
    s2.wire(in_name, f_in, "_name_")
    s2.align_left_of_port(bc_in, f_in, "_bc_", src_out="bc", gap_x=155.0)
    s2.wire(bc_in, f_in, "_bc_", "bc")

    vec_in = s2.comp("Unit X", 0, 0, nick="U_in")
    s2.align_left_of_port(vec_in, bc_in, "_velocity", src_out="V", gap_x=48.0)
    s2.wire(vec_in, bc_in, "_velocity", "V")
    p_u = s2.compact_panel("2.0", width=44)
    s2.align_left_of_port(p_u, vec_in, "F", gap_x=40.0)
    s2.wire(p_u, vec_in, "F")
    lane0_objs = [f_in, in_geo, in_name, bc_in, vec_in, p_u]
    _, _, _, l0_bot = _group_bounds(lane0_objs)

    # Lane 1 (middle): Outlet face (x=24, z in [0,2], p=0)
    f_out = s2.comp("BF Face", face_x, l0_bot + 54.0, nick="outlet")
    out_geo = s2.named_data("Outlet Face", out_brep)
    out_name = s2.compact_panel("outlet", width=58)
    bc_out = s2.comp("BF Outlet", 0, 0)
    s2.align_left_of_port(out_geo, f_out, "_geo", gap_x=54.0)
    s2.wire(out_geo, f_out, "_geo")
    s2.align_left_of_port(out_name, f_out, "_name_", gap_x=54.0)
    s2.wire(out_name, f_out, "_name_")
    s2.align_left_of_port(bc_out, f_out, "_bc_", src_out="bc", gap_x=155.0)
    s2.wire(bc_out, f_out, "_bc_", "bc")
    lane1_objs = [f_out, out_geo, out_name, bc_out]
    _, l1_top, _, l1_bot = _group_bounds(lane1_objs)
    if l1_top < l0_bot + 30.0:
        _shift_group(lane1_objs, 0.0, (l0_bot + 30.0) - l1_top)
        _, l1_top, _, l1_bot = _group_bounds(lane1_objs)

    # Lane 2 (bottom): Symmetry faces (Y=0 and Y=0.2, SymmetryBC)
    f_sym = s2.comp("BF Face", face_x, l1_bot + 135.0, nick="symmetry")
    sym_geo = s2.named_data("Symmetry Geos", sym_brep)
    sym_name = s2.compact_panel("symmetry", width=72)
    bc_sym = s2.comp("BF Boundary Condition", 0, 0, nick="Symmetry BC")
    s2.align_left_of_port(sym_geo, f_sym, "_geo", gap_x=54.0)
    s2.wire(sym_geo, f_sym, "_geo")
    s2.align_left_of_port(sym_name, f_sym, "_name_", gap_x=54.0)
    s2.wire(sym_name, f_sym, "_name_")
    s2.align_left_of_port(bc_sym, f_sym, "_bc_", src_out="bc", gap_x=185.0)
    s2.wire(bc_sym, f_sym, "_bc_", "bc")
    p_sym_type = s2.compact_panel("SymmetryBC", width=92)
    s2.align_left_of_port(p_sym_type, bc_sym, "_bc_type_", gap_x=44.0)
    s2.wire(p_sym_type, bc_sym, "_bc_type_")
    lane2_objs = [f_sym, sym_geo, sym_name, bc_sym, p_sym_type]
    _, l2_top, _, _ = _group_bounds(lane2_objs)
    if l2_top < l1_bot + 30.0:
        _shift_group(lane2_objs, 0.0, (l1_bot + 30.0) - l2_top)

    # Merge all 4 face groups in clean top-to-bottom crossing-free order
    all_m = s2.merge_comp(face_x + 280.0, float(_refresh_layout(f_out).Top), 4, nick="All Faces")
    w_cap = s2.named_data("Wall Faces", "step_wall")
    s2.align_left_of_port(w_cap, all_m, 0, gap_x=48.0)
    w_b = _refresh_layout(w_cap)
    fin_b = _refresh_layout(f_in)
    if float(w_b.Left) < float(fin_b.Right) + 40.0:
        bne._move_obj(all_m, (float(fin_b.Right) + 40.0) - float(w_b.Left), 0.0)
        _refresh_layout(all_m)
        s2.align_left_of_port(w_cap, all_m, 0, gap_x=48.0)
    bne._move_obj(w_cap, 0.0, -34.0)
    _refresh_layout(w_cap)
    s2.wire(w_cap, all_m, 0)
    s2.wire(f_in, all_m, 1, "faces")
    s2.wire(f_out, all_m, 2, "faces")
    s2.wire(f_sym, all_m, 3, "faces")

    _assert_snippet_no_overlap(s2, "gh_snippet_02_boundaries.png")
    outputs["gh_snippet_02_boundaries.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_boundaries.png", zoom=1.3, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 3: Domain Envelope, BF Auto Mesh & BF Model Assembly
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()
    am = s3.comp("BF Auto Mesh", 980.0, 140.0)

    p_cs = s3.compact_panel("0.15", width=48)
    s3.align_left_of_port(p_cs, am, "cell_size_", gap_x=52.0)
    s3.wire(p_cs, am, "cell_size_")

    loc_pt = s3.comp("Construct Point", 0, 0, nick="Fluid Point")
    s3.align_left_of_port(loc_pt, am, "loc_in_mesh_", src_out="Pt", gap_x=52.0)
    s3.wire(loc_pt, am, "loc_in_mesh_", "Pt")
    s3.stack_inputs_aligned(loc_pt, [
        ("X", s3.compact_panel("10.0", width=48)),
        ("Y", s3.compact_panel("0.1", width=44)),
        ("Z", s3.compact_panel("1.0", width=44)),
    ], gap_x=40.0, min_gap_y=2.0)

    # Place BF Room strictly left of Fluid Point panels, aligned horizontally with _domain
    room = s3.comp("BF Room", 0, 0, nick="Mesh Envelope")
    s3.align_left_of_port(room, am, "_domain", src_out="room", gap_x=320.0)
    s3.wire(room, am, "_domain", "room")

    p_rname = s3.compact_panel("step_duct_env", width=98)
    s3.align_left_of_port(p_rname, room, "_name_", gap_x=48.0)
    s3.wire(p_rname, room, "_name_")

    env_box = s3.comp("Domain Box", 0, 0, nick="Domain Envelope")
    s3.align_left_of_port(env_box, room, "_geo", src_out="B", gap_x=175.0)
    s3.wire(env_box, room, "_geo", "B")
    s3.stack_inputs_aligned(env_box, [
        ("X", s3.compact_panel("0 To 24.0", width=76)),
        ("Y", s3.compact_panel("0 To 0.2", width=70)),
        ("Z", s3.compact_panel("0.0 To 2.0", width=76)),
    ], gap_x=42.0, min_gap_y=2.0)

    # Place BF Model right of BF Auto Mesh, aligned on mesh_settings_
    mdl = s3.comp("BF Model", 0, 0)
    s3.align_right_of_port(mdl, am, src_out="mesh_settings", dst_port="mesh_settings_", gap_x=190.0)
    s3.wire(am, mdl, "mesh_settings_", "mesh_settings")

    all_cap = s3.named_data("All Faces", "faces")
    s3.align_left_of_port(all_cap, mdl, "faces_", gap_x=52.0)
    s3.wire(all_cap, mdl, "faces_")
    s3.flatten(mdl, "faces_")

    s3.stack_inputs_aligned(mdl, [
        ("_study_type_", s3.compact_panel("indoor", width=62)),
        ("_name_", s3.compact_panel("01_backward_step", width=118)),
    ], gap_x=52.0, min_gap_y=4.0)

    _assert_snippet_no_overlap(s3, "gh_snippet_03_mesh_and_model.png")
    outputs["gh_snippet_03_mesh_and_model.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_mesh_and_model.png", zoom=1.25, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Standard k-epsilon Closure & BF Indoor Airflow Recipe
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()
    rec = s4.comp("BF Indoor Airflow Recipe", 880.0, 120.0)

    t_buoy = s4.toggle("Buoyant", False, 0, 0)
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

    # Place BF Turbulence Model strictly left of Iterations slider, aligned to turbulence_
    sl_left = float(_refresh_layout(sl_iter).Left)
    rec_left = float(_refresh_layout(rec).Left)
    turb_gap = (rec_left - sl_left) + 54.0
    turb = s4.comp("BF Turbulence Model", 0, 0)
    s4.align_left_of_port(turb, rec, "turbulence_", src_out="turbulence", gap_x=turb_gap)
    s4.wire(turb, rec, "turbulence_", "turbulence")

    p_turb = s4.compact_panel("KEpsilon", width=72)
    s4.align_left_of_port(p_turb, turb, "_model_", gap_x=44.0)
    s4.wire(p_turb, turb, "_model_")

    _assert_snippet_no_overlap(s4, "gh_snippet_04_rans_solve.png")
    outputs["gh_snippet_04_rans_solve.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_rans_solve.png", zoom=1.4, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: Decoupled Post-Processing & Ladybug Tools Visualization
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()
    lpr = s5.comp("BF Load Probe Result", 1420.0, 120.0)
    rpp = s5.comp("BF Run PostProcess", 0, 0)
    fld_vl = s5.value_list("Field", [("U", '"U"'), ("p", '"p"')], 0, 0, 0)
    lp = s5.comp("LB Legend Parameters", 0, 0)
    p_cm = s5.compact_panel("1", width=38)

    s5.stack_inputs_aligned(lpr, [
        ("_probe_result", rpp, "result_json"),
        ("_field_", fld_vl),
        ("legend_par_", lp, "leg_par"),
        ("color_mode_", p_cm),
    ], gap_x=64.0, min_gap_y=12.0)

    # Give BF Run PostProcess and LB Legend Parameters generous horizontal & vertical breathing room
    bne._move_obj(rpp, -125.0, 0.0)
    _refresh_layout(rpp)
    bne._move_obj(lp, -125.0, 62.0)
    _refresh_layout(lp)

    cr = s5.comp("LB Color Range", 0, 0)
    s5.align_left_of_port(cr, lp, "colors_", src_out="colors", gap_x=54.0)
    s5.wire(cr, lp, "colors_", "colors")
    p_idx = s5.compact_panel("0", width=38)
    s5.align_left_of_port(p_idx, cr, "_index_", gap_x=42.0)
    s5.wire(p_idx, cr, "_index_")

    # Upstream decoupled sampling chain aligned to BF Run PostProcess
    ppg = s5.comp("BF Post Probe Grid", 0, 0)
    sol_cap = s5.named_data("solution", "solution")
    run_post = s5.toggle("Run Post", False, 0, 0)
    s5.stack_inputs_aligned(rpp, [
        ("_case_dir", sol_cap),
        ("samplers_", ppg, "probe_cloud"),
        ("_run", run_post),
    ], gap_x=54.0, min_gap_y=10.0)
    bne._move_obj(ppg, -78.0, 0.0)
    _refresh_layout(ppg)

    fields_p = s5.panel("U\np", 0, 0, width=54, height=46)
    s5.stack_inputs_aligned(ppg, [
        ("_geo", s5.named_data("Probe Mesh (120x20)", "probe_mesh")),
        ("_name_", s5.compact_panel("probe_grid", width=82)),
        ("_fields_", fields_p),
    ], gap_x=48.0, min_gap_y=8.0)

    pvs = s5.comp("LB Preview VisualizationSet", 0, 0)
    s5.align_right_of_port(pvs, lpr, src_out="vis_set", dst_port="_vis_set", gap_x=66.0)
    s5.wire(lpr, pvs, "_vis_set", "vis_set")

    # Guarantee the lower legend chain never collides with any upper-lane object
    low_objs = (lp, cr, p_idx)
    low_top = min(float(_refresh_layout(o).Top) - 24.0 for o in low_objs)
    low_left = min(float(_refresh_layout(o).Left) for o in low_objs)
    low_right = max(float(_refresh_layout(o).Right) for o in low_objs)
    need_shift = 0.0
    for obj in s5.doc.Objects:
        if obj in low_objs or obj in (lpr, pvs, p_cm):
            continue
        ob = _refresh_layout(obj)
        if float(ob.Right) + 18.0 > low_left and float(ob.Left) - 18.0 < low_right:
            overlap = (float(ob.Bottom) + 28.0) - low_top
            if overlap > need_shift:
                need_shift = overlap
    if need_shift > 0.0:
        for low in low_objs:
            bne._move_obj(low, 0.0, need_shift)
            _refresh_layout(low)

    _assert_snippet_no_overlap(s5, "gh_snippet_05_post_and_preview.png")
    outputs["gh_snippet_05_post_and_preview.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_post_and_preview.png", zoom=1.32, solve=False
    )

    return outputs
