# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for classic-02.

Targets ``examples/grasshopper/classics/02_annex20_slot.gh`` (IEA Annex 20
2D/3D isothermal ceiling-slot room with k-omega SST turbulence). Reuses
``capture_gh_snippets.SnippetBuilder`` so every snippet has straight horizontal
port-aligned wires, zero bounding-box or Sunglasses overlaps, named parameter
capsules, and zero spurious orange warning badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_classic_02 import build_classic_02_snippets
    build_classic_02_snippets("wiki/assets/classic-02-annex20-slot")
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


def _shift_below_group(lower_objs, upper_objs, clearance=34.0):
    """Push ``lower_objs`` downward as a unit if they encroach on ``upper_objs``."""
    upper_bottom = max(float(_refresh_layout(o).Bottom) for o in upper_objs)
    lower_top = min(
        float(_refresh_layout(o).Top) - (26.0 if bne._needs_sunglasses_pad(o) else 4.0)
        for o in lower_objs
    )
    delta = (upper_bottom + float(clearance)) - lower_top
    if delta > 0.0:
        for obj in lower_objs:
            bne._move_obj(obj, 0.0, delta)
            _refresh_layout(obj)


def build_classic_02_snippets(output_dir):
    """Generate 5 port-aligned, zero-warning Grasshopper snippets for 02_annex20_slot."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    # ------------------------------------------------------------------
    # Snippet 1: Domain Envelope (BF Room) & Four Opaque Walls (BF Face)
    # Demonstrates native Domain Box -> BF Room alongside parametric Floor
    # surface creation (XY Plane -> Rectangle -> Boundary Surfaces) merged
    # with Ceiling, West Lower, and East Upper into BF Face (wall).
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()

    # Upper lane: Domain Box -> BF Room (Mesh Envelope)
    rm = s1.comp("BF Room", 980, 100, nick="Mesh Envelope")
    dbox = s1.comp("Domain Box", 0, 0, nick="Domain Envelope")
    p_rm_name = s1.compact_panel("annex20_env", width=96)
    s1.align_left_of_port(p_rm_name, rm, "_name_", gap_x=52.0)
    s1.wire(p_rm_name, rm, "_name_")
    s1.align_left_of_port(dbox, rm, "_geo", src_out="B", gap_x=175.0)
    s1.wire(dbox, rm, "_geo", "B")
    p_dx = s1.compact_panel("0 To 9.0", width=70)
    p_dy = s1.compact_panel("0 To 0.2", width=70)
    p_dz = s1.compact_panel("0 To 3.0", width=70)
    s1.stack_inputs_aligned(dbox, [
        ("X", p_dx),
        ("Y", p_dy),
        ("Z", p_dz),
    ], gap_x=44.0, min_gap_y=2.0)
    upper_s1 = [rm, dbox, p_rm_name, p_dx, p_dy, p_dz]

    # Lower lane: Parametric Floor + 3 sibling walls -> Merge -> BF Face (walls)
    f_walls = s1.comp("BF Face", 1240, 340, nick="walls")
    p_wall_name = s1.compact_panel("wall", width=52)
    s1.align_left_of_port(p_wall_name, f_walls, "_name_", gap_x=52.0)
    s1.wire(p_wall_name, f_walls, "_name_")

    walls_m = s1.merge_comp(0, 0, 4, nick="Wall Geos")
    s1.align_left_of_port(walls_m, f_walls, "_geo", src_out="R", gap_x=135.0)
    s1.wire(walls_m, f_walls, "_geo", "R")

    def _rect_brep(plane, u_len, v_len):
        rec = rg.Rectangle3d(plane, float(u_len), float(v_len))
        breps = rg.Brep.CreatePlanarBreps(rec.ToNurbsCurve(), 1e-4)
        return breps[0] if breps else None

    b_clg = _rect_brep(rg.Plane(rg.Point3d(0.0, 0.0, 3.0), rg.Vector3d.XAxis, rg.Vector3d.YAxis), 9.0, 0.2)
    b_wlw = _rect_brep(rg.Plane(rg.Point3d(0.0, 0.0, 0.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis), 0.2, 2.832)
    b_eup = _rect_brep(rg.Plane(rg.Point3d(9.0, 0.0, 0.48), rg.Vector3d.YAxis, rg.Vector3d.ZAxis), 0.2, 2.52)
    b_sym = _rect_brep(rg.Plane(rg.Point3d(0.0, 0.0, 0.0), rg.Vector3d.XAxis, rg.Vector3d.ZAxis), 9.0, 3.0)
    b_in = _rect_brep(rg.Plane(rg.Point3d(0.0, 0.0, 2.832), rg.Vector3d.YAxis, rg.Vector3d.ZAxis), 0.2, 0.168)
    b_out = _rect_brep(rg.Plane(rg.Point3d(9.0, 0.0, 0.0), rg.Vector3d.YAxis, rg.Vector3d.ZAxis), 0.2, 0.48)

    s_flr = s1.comp("Boundary Surfaces", 0, 0, nick="Floor")
    cap_clg = s1.named_data("Ceiling (z=3.0)", b_clg)
    cap_wlw = s1.named_data("West Lower (z=0..2.832)", b_wlw)
    cap_eup = s1.named_data("East Upper (z=0.48..3.0)", b_eup)

    # Place Ceiling/West Lower/East Upper tightly on D2..D4, and Floor chain higher on D1
    s1.align_left_of_port(s_flr, walls_m, 0, src_out="S", gap_x=195.0, y_offset=-36.0)
    s1.wire(s_flr, walls_m, 0, "S")
    s1.stack_inputs_aligned(walls_m, [
        (1, cap_clg),
        (2, cap_wlw),
        (3, cap_eup),
    ], gap_x=54.0, min_gap_y=4.0)

    rect_flr = s1.comp("Rectangle", 0, 0, nick="Floor Rect")
    s1.align_left_of_port(rect_flr, s_flr, "E", src_out="R", gap_x=52.0)
    s1.wire(rect_flr, s_flr, "E", "R")

    xy_flr = s1.comp("XY Plane", 0, 0, nick="XY")
    p_rx = s1.compact_panel("0 To 9.0", width=70)
    p_ry = s1.compact_panel("0 To 0.2", width=70)
    s1.stack_inputs_aligned(rect_flr, [
        ("P", xy_flr, "P"),
        ("X", p_rx),
        ("Y", p_ry),
    ], gap_x=48.0, min_gap_y=4.0)
    bne._move_obj(xy_flr, -42.0, 0.0)
    _refresh_layout(xy_flr)

    p_orig = s1.compact_panel("0,0,0", width=56)
    s1.align_left_of_port(p_orig, xy_flr, "O", gap_x=42.0)
    s1.wire(p_orig, xy_flr, "O")

    lower_s1 = [o for o in s1.doc.Objects if o not in upper_s1]
    _shift_below_group(lower_s1, upper_s1, clearance=38.0)

    _assert_snippet_no_overlap(s1, "gh_snippet_01_room_walls.png")
    outputs["gh_snippet_01_room_walls.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_room_walls.png", zoom=1.32, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 2: Front/Back Symmetry Planes & Refined Inlet/Outlet Slots
    # Four clean parallel lanes converging into Merge (All Faces).
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()

    # Lane 1: Upstream Wall Faces capsule
    cap_walls = s2.named_data("Wall Faces (wall_0..3)", "wall_faces", x=760, y=60)
    lane1 = [cap_walls]

    # Lane 2: Symmetry planes (Y=0, Y=0.2) + SymmetryBC -> BF Face (symmetry)
    f_sym = s2.comp("BF Face", 960, 190, nick="symmetry")
    cap_sym = s2.named_data("Symmetry Geos (Y=0, 0.2)", b_sym)
    p_sym_name = s2.compact_panel("symmetry", width=74)
    s2.stack_inputs_aligned(f_sym, [
        ("_geo", cap_sym),
        ("_name_", p_sym_name),
    ], gap_x=52.0, min_gap_y=4.0)

    bc_sym = s2.comp("BF Boundary Condition", 0, 0, nick="Symmetry BC")
    s2.align_left_of_port(bc_sym, f_sym, "_bc_", src_out="bc", gap_x=230.0)
    s2.wire(bc_sym, f_sym, "_bc_", "bc")
    p_sym_type = s2.compact_panel("SymmetryBC", width=92)
    s2.align_left_of_port(p_sym_type, bc_sym, "_bc_type_", gap_x=44.0)
    s2.wire(p_sym_type, bc_sym, "_bc_type_")
    lane2 = [f_sym, cap_sym, p_sym_name, bc_sym, p_sym_type]
    _shift_below_group(lane2, lane1, clearance=32.0)

    # Lane 3: Ceiling Inlet Slot (0.455 m/s, refine 2..2) -> BF Face (inlet)
    f_in = s2.comp("BF Face", 960, 440, nick="inlet")
    cap_in = s2.named_data("Inlet Slot (x=0, z=2.832..3.0)", b_in)
    p_in_name = s2.compact_panel("inlet", width=52)
    p_in_rmin = s2.compact_panel("2", width=36)
    p_in_rmax = s2.compact_panel("2", width=36)
    s2.stack_inputs_aligned(f_in, [
        ("_geo", cap_in),
        ("_name_", p_in_name),
        ("_refine_min_", p_in_rmin),
        ("_refine_max_", p_in_rmax),
    ], gap_x=52.0, min_gap_y=2.0)

    bc_in = s2.comp("BF Inlet", 0, 0)
    s2.align_left_of_port(bc_in, f_in, "_bc_", src_out="bc", gap_x=230.0)
    s2.wire(bc_in, f_in, "_bc_", "bc")
    vec_in = s2.comp("Unit X", 0, 0, nick="U_in")
    s2.align_left_of_port(vec_in, bc_in, "_velocity", src_out="V", gap_x=48.0)
    s2.wire(vec_in, bc_in, "_velocity", "V")
    p_u0 = s2.compact_panel("0.455", width=52)
    s2.align_left_of_port(p_u0, vec_in, "F", gap_x=42.0)
    s2.wire(p_u0, vec_in, "F")
    lane3 = [f_in, cap_in, p_in_name, p_in_rmin, p_in_rmax, bc_in, vec_in, p_u0]
    _shift_below_group(lane3, lane1 + lane2, clearance=36.0)

    # Lane 4: Floor Outlet Slot (p=0, refine 2..2) -> BF Face (outlet)
    f_out = s2.comp("BF Face", 960, 700, nick="outlet")
    cap_out = s2.named_data("Outlet Slot (x=9.0, z=0..0.48)", b_out)
    p_out_name = s2.compact_panel("outlet", width=56)
    p_out_rmin = s2.compact_panel("2", width=36)
    p_out_rmax = s2.compact_panel("2", width=36)
    s2.stack_inputs_aligned(f_out, [
        ("_geo", cap_out),
        ("_name_", p_out_name),
        ("_refine_min_", p_out_rmin),
        ("_refine_max_", p_out_rmax),
    ], gap_x=52.0, min_gap_y=2.0)

    bc_out = s2.comp("BF Outlet", 0, 0)
    s2.align_left_of_port(bc_out, f_out, "_bc_", src_out="bc", gap_x=230.0)
    s2.wire(bc_out, f_out, "_bc_", "bc")
    lane4 = [f_out, cap_out, p_out_name, p_out_rmin, p_out_rmax, bc_out]
    _shift_below_group(lane4, lane1 + lane2 + lane3, clearance=36.0)

    # Align cap_walls right edge cleanly with f_sym right edge, then merge all 4
    f_sym_b = _refresh_layout(f_sym)
    cap_w_b = _refresh_layout(cap_walls)
    bne._move_obj(cap_walls, float(f_sym_b.Right) - float(cap_w_b.Right), 0.0)
    _refresh_layout(cap_walls)

    mid_y = 0.5 * (float(_refresh_layout(cap_walls).Top) + float(_refresh_layout(f_out).Bottom))
    all_faces = s2.merge_comp(float(f_sym_b.Right) + 120.0, mid_y - 40.0, 4, nick="All Faces")
    s2.wire(cap_walls, all_faces, 0)
    s2.wire(f_sym, all_faces, 1, "faces")
    s2.wire(f_in, all_faces, 2, "faces")
    s2.wire(f_out, all_faces, 3, "faces")

    _assert_snippet_no_overlap(s2, "gh_snippet_02_slots_and_symmetry.png")
    outputs["gh_snippet_02_slots_and_symmetry.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_slots_and_symmetry.png", zoom=1.32, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 3: BF Auto Mesh (0.12 m + Fluid Point) & BF Model Assembly
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()
    am = s3.comp("BF Auto Mesh", 680, 180)
    cap_room = s3.named_data("Mesh Envelope (BF Room)", "room_env")
    p_csz = s3.compact_panel("0.12", width=48)
    pt_loc = s3.comp("Construct Point", 0, 0, nick="Fluid Point")

    s3.stack_inputs_aligned(am, [
        ("_domain", cap_room),
        ("cell_size_", p_csz),
    ], gap_x=52.0, min_gap_y=6.0)

    s3.align_left_of_port(pt_loc, am, "loc_in_mesh_", src_out="Pt", gap_x=135.0)
    s3.wire(pt_loc, am, "loc_in_mesh_", "Pt")
    s3.stack_inputs_aligned(pt_loc, [
        ("X", s3.compact_panel("4.5", width=44)),
        ("Y", s3.compact_panel("0.1", width=44)),
        ("Z", s3.compact_panel("1.5", width=44)),
    ], gap_x=42.0, min_gap_y=2.0)

    mdl = s3.comp("BF Model", 0, 0)
    s3.align_right_of_port(mdl, am, src_out="mesh_settings", dst_port="mesh_settings_", gap_x=235.0)
    s3.wire(am, mdl, "mesh_settings_", "mesh_settings")
    s3.flatten(mdl, "faces_")
    s3.stack_inputs_aligned(mdl, [
        ("faces_", s3.named_data("All Faces", "all_faces")),
        ("_study_type_", s3.compact_panel("indoor", width=62)),
        ("_name_", s3.compact_panel("02_annex20_slot", width=124)),
    ], gap_x=48.0, min_gap_y=4.0)

    _assert_snippet_no_overlap(s3, "gh_snippet_03_mesh_and_model.png")
    outputs["gh_snippet_03_mesh_and_model.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_mesh_and_model.png", zoom=1.42, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: KOmegaSST Turbulence & BF Indoor Airflow Recipe
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()
    rec = s4.comp("BF Indoor Airflow Recipe", 820, 140)

    t_buoy = s4.toggle("Buoyant", False, 0, 0)
    sl_iter = s4.slider("Iterations", 1000, 50, 2000, 0, 0, 0)
    cap_mdl = s4.named_data("BF Model", "bf_model")
    t_write = s4.toggle("Write Only", False, 0, 0)
    t_run = s4.toggle("Run CFD", False, 0, 0)

    s4.stack_inputs_aligned(rec, [
        ("_buoyant_", t_buoy),
        ("_end_time_", sl_iter),
        ("model_", cap_mdl),
        ("_write_", t_write),
        ("run_", t_run),
    ], gap_x=54.0, min_gap_y=4.0)

    # Place BF Turbulence Model clearly to the left of Iterations so its wire
    # enters turbulence_ horizontally without touching adjacent controls.
    turb = s4.comp("BF Turbulence Model", 0, 0)
    s4.align_left_of_port(turb, rec, "turbulence_", src_out="turbulence", gap_x=290.0)
    s4.wire(turb, rec, "turbulence_", "turbulence")
    p_turb = s4.compact_panel("KOmegaSST", width=88)
    s4.align_left_of_port(p_turb, turb, "_model_", gap_x=44.0)
    s4.wire(p_turb, turb, "_model_")

    _assert_snippet_no_overlap(s4, "gh_snippet_04_sst_solve.png")
    outputs["gh_snippet_04_sst_solve.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_sst_solve.png", zoom=1.42, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: Decoupled Post-Processing & Ladybug Tools Visualization
    # Matches 02_annex20_slot.gh (use_series=False):
    # Probe Mesh (90x30 XZ) -> BF Post Probe Grid -> BF Run PostProcess ->
    # BF Load Probe Result -> LB Preview VisualizationSet, with bottom
    # LB Color Range (0) -> LB Legend Parameters lane.
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()
    lpr = s5.comp("BF Load Probe Result", 1360, 120)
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

    # Give BF Run PostProcess and LB Legend Parameters clean horizontal breathing room
    bne._move_obj(rpp, -120.0, 0.0)
    _refresh_layout(rpp)
    bne._move_obj(lp, -120.0, 56.0)
    _refresh_layout(lp)

    cr = s5.comp("LB Color Range", 0, 0)
    s5.align_left_of_port(cr, lp, "colors_", src_out="colors", gap_x=54.0)
    s5.wire(cr, lp, "colors_", "colors")
    p_idx = s5.compact_panel("0", width=38)
    s5.align_left_of_port(p_idx, cr, "_index_", gap_x=42.0)
    s5.wire(p_idx, cr, "_index_")

    # Upstream decoupled sampling chain aligned to BF Run PostProcess
    ppg = s5.comp("BF Post Probe Grid", 0, 0)
    run_post = s5.toggle("Run Post", False, 0, 0)
    s5.stack_inputs_aligned(rpp, [
        ("_case_dir", s5.named_data("solution", "bf_solution")),
        ("samplers_", ppg, "probe_cloud"),
        ("_run", run_post),
    ], gap_x=54.0, min_gap_y=10.0)
    bne._move_obj(ppg, -90.0, 0.0)
    _refresh_layout(ppg)

    fields_p = s5.panel("U\np", 0, 0, width=54, height=44)
    s5.stack_inputs_aligned(ppg, [
        ("_geo", s5.named_data("Probe Mesh (90x30 XZ)", "probe_mesh")),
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
