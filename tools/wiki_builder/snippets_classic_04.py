# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for classic-04.

Runs inside Rhino 8 CPython (via ScriptEditor or Rhino MCP run_python).
Reuses ``capture_gh_snippets.SnippetBuilder`` to render 5 port-aligned,
zero-overlap, zero-warning local Grasshopper diagrams for
``examples/grasshopper/classics/04_heated_cavity.gh``.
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

import build_native_examples as bne
from capture_gh_snippets import SnippetBuilder, _refresh_layout


def build_classic_04_snippets(output_dir):
    """Generate 5 crisp, port-aligned, zero-warning Grasshopper snippets for 04_heated_cavity."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    from ladybug_geometry.geometry3d.pointvector import Point3D
    from butterfly.result import ProbeResult

    sample_pts = [Point3D(x, 0.05, z) for z in (0.25, 0.75) for x in (0.25, 0.5, 0.75)]
    sample_res = ProbeResult(
        "probe_grid",
        sample_pts,
        {
            "U": [[0.02, 0.0, 0.03]] * len(sample_pts),
            "T": [298.15] * len(sample_pts),
            "p_rgh": [0.0] * len(sample_pts),
        },
    )

    # ------------------------------------------------------------------
    # Snippet 1: Parametric Cavity Domain Box & BF Room
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()
    room = s1.comp("BF Room", 920, 180)
    cav = s1.comp("Domain Box", 0, 0, nick="Heated Cavity", preview=True)

    s1.stack_inputs_aligned(room, [
        ("_geo", cav, 0),
        ("_name_", s1.compact_panel("heated_cavity", width=106)),
    ], gap_x=58.0, min_gap_y=12.0)

    z_dom = s1.comp("Construct Domain", 0, 0, nick="Z Dom")
    s1.stack_inputs_aligned(cav, [
        ("X", s1.compact_panel("0 To 1.0", width=72)),
        ("Y", s1.compact_panel("0 To 0.1", width=72)),
        ("Z", z_dom, 0),
    ], gap_x=54.0, min_gap_y=8.0)

    bne._move_obj(z_dom, -42.0, 0.0)
    _refresh_layout(z_dom)

    s1.stack_inputs_aligned(z_dom, [
        (0, s1.compact_panel("0", width=36)),
        (1, s1.slider("Cavity Height (m)", 1.0, 0.5, 2.0, 2, 0, 0)),
    ], gap_x=48.0, min_gap_y=8.0)

    outputs["gh_snippet_01_cavity_room.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_cavity_room.png", zoom=1.55, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 2: Normal-Based Face Filtering & Thermal/Symmetry BC Assignment
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()
    lane_ys = (80, 330, 580, 830)

    f_hot = s2.comp("BF Filter Faces", 380, lane_ys[0], nick="Hot Wall (-X)")
    f_cold = s2.comp("BF Filter Faces", 380, lane_ys[1], nick="Cold Wall (+X)")
    f_sym1 = s2.comp("BF Filter Faces", 380, lane_ys[2], nick="Front (-Y)")
    f_sym2 = s2.comp("BF Filter Faces", 380, lane_ys[3], nick="Back (+Y)")

    # Left inputs of the 4 cascade filters
    s2.stack_inputs_aligned(f_hot, [
        ("_bf_objs", s2.named_data("Room Faces", "faces")),
        ("normal_dir_", s2.compact_panel("-X", width=42)),
    ], gap_x=50.0, min_gap_y=10.0)

    p_px = s2.compact_panel("+X", width=42)
    s2.align_left_of_port(p_px, f_cold, "normal_dir_", gap_x=50.0)
    s2.wire(p_px, f_cold, "normal_dir_")
    s2.wire(f_hot, f_cold, "_bf_objs", "unmatched", faint=True)

    p_ny = s2.compact_panel("-Y", width=42)
    s2.align_left_of_port(p_ny, f_sym1, "normal_dir_", gap_x=50.0)
    s2.wire(p_ny, f_sym1, "normal_dir_")
    s2.wire(f_cold, f_sym1, "_bf_objs", "unmatched", faint=True)

    p_py = s2.compact_panel("+Y", width=42)
    s2.align_left_of_port(p_py, f_sym2, "normal_dir_", gap_x=50.0)
    s2.wire(p_py, f_sym2, "normal_dir_")
    s2.wire(f_sym1, f_sym2, "_bf_objs", "unmatched", faint=True)

    # Right column: 4 BF Set Boundary Condition components aligned with matched outputs
    s_hot = s2.comp("BF Set Boundary Condition", 0, 0, nick="Set Hot")
    s_cold = s2.comp("BF Set Boundary Condition", 0, 0, nick="Set Cold")
    s_sym1 = s2.comp("BF Set Boundary Condition", 0, 0, nick="Set Front Sym")
    s_sym2 = s2.comp("BF Set Boundary Condition", 0, 0, nick="Set Back Sym")

    s2.align_right_of_port(s_hot, f_hot, src_out="matched", dst_port="_bf_objs", gap_x=480.0)
    s2.align_right_of_port(s_cold, f_cold, src_out="matched", dst_port="_bf_objs", gap_x=480.0)
    s2.align_right_of_port(s_sym1, f_sym1, src_out="matched", dst_port="_bf_objs", gap_x=480.0)
    s2.align_right_of_port(s_sym2, f_sym2, src_out="matched", dst_port="_bf_objs", gap_x=480.0)

    s2.wire(f_hot, s_hot, "_bf_objs", "matched")
    s2.wire(f_cold, s_cold, "_bf_objs", "matched")
    s2.wire(f_sym1, s_sym1, "_bf_objs", "matched")
    s2.wire(f_sym2, s_sym2, "_bf_objs", "matched")

    # BC builders tucked cleanly in the middle corridor below each matched horizontal wire
    bc_hot = s2.comp("BF Wall", 0, 0, nick="Hot 30C")
    s2.align_left_of_port(bc_hot, s_hot, "_bc", src_out="bc", gap_x=64.0, y_offset=54.0)
    s2.wire(bc_hot, s_hot, "_bc", "bc")
    sl_hot = s2.slider("Hot Wall (C)", 30.0, 22.0, 50.0, 1, 0, 0)
    s2.align_left_of_port(sl_hot, bc_hot, "temperature_c_", gap_x=44.0)
    s2.wire(sl_hot, bc_hot, "temperature_c_")

    bc_cold = s2.comp("BF Wall", 0, 0, nick="Cold 20C")
    s2.align_left_of_port(bc_cold, s_cold, "_bc", src_out="bc", gap_x=64.0, y_offset=54.0)
    s2.wire(bc_cold, s_cold, "_bc", "bc")
    sl_cold = s2.slider("Cold Wall (C)", 20.0, 10.0, 28.0, 1, 0, 0)
    s2.align_left_of_port(sl_cold, bc_cold, "temperature_c_", gap_x=44.0)
    s2.wire(sl_cold, bc_cold, "temperature_c_")

    bc_sym = s2.comp("BF Boundary Condition", 0, 0, nick="Symmetry BC")
    s2.align_left_of_port(bc_sym, s_sym1, "_bc", src_out="bc", gap_x=78.0, y_offset=110.0)
    s2.wire(bc_sym, s_sym1, "_bc", "bc")
    s2.wire(bc_sym, s_sym2, "_bc", "bc")
    p_sym = s2.compact_panel("SymmetryBC", width=92)
    s2.align_left_of_port(p_sym, bc_sym, "_bc_type_", gap_x=44.0)
    s2.wire(p_sym, bc_sym, "_bc_type_")

    # Rightmost Merge collecting all 5 groups (Hot, Cold, Front Sym, Back Sym, Adiabatic Top/Bottom)
    s_cold_b = _refresh_layout(s_cold)
    faces_m = s2.merge_comp(float(s_cold_b.Right) + 120.0, 395.0, 5, nick="All Faces")
    s2.wire(s_hot, faces_m, 0, "bf_objs")
    s2.wire(s_cold, faces_m, 1, "bf_objs")
    s2.wire(s_sym1, faces_m, 2, "bf_objs")
    s2.wire(s_sym2, faces_m, 3, "bf_objs")
    s2.wire(f_sym2, faces_m, 4, "unmatched", faint=True)

    outputs["gh_snippet_02_filter_and_bcs.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_filter_and_bcs.png", zoom=1.3, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: BF Auto Mesh & BF Model Assembly
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()
    am = s3.comp("BF Auto Mesh", 620, 180)
    loc_pt = s3.comp("Construct Point", 0, 0, nick="Fluid Point", preview=False)

    s3.stack_inputs_aligned(am, [
        ("_domain", s3.named_data("BF Room", "room")),
        ("cell_size_", s3.compact_panel("0.05", width=52)),
        ("loc_in_mesh_", loc_pt, "Pt"),
    ], gap_x=56.0, min_gap_y=12.0)

    bne._move_obj(loc_pt, -46.0, 26.0)
    _refresh_layout(loc_pt)
    s3.stack_inputs_aligned(loc_pt, [
        ("X", s3.compact_panel("0.5", width=44)),
        ("Y", s3.compact_panel("0.05", width=48)),
        ("Z", s3.compact_panel("0.5", width=44)),
    ], gap_x=42.0, min_gap_y=4.0)

    mdl = s3.comp("BF Model", 0, 0)
    s3.align_right_of_port(mdl, am, src_out="mesh_settings", dst_port="mesh_settings_", gap_x=215.0)
    s3.wire(am, mdl, "mesh_settings_", "mesh_settings")
    s3.flatten(mdl, "faces_")

    s3.stack_inputs_aligned(mdl, [
        ("faces_", s3.named_data("All Faces", "faces")),
    ], gap_x=54.0, min_gap_y=8.0)
    s3.stack_inputs_aligned(mdl, [
        ("_study_type_", s3.compact_panel("indoor", width=62)),
        ("_name_", s3.compact_panel("04_heated_cavity", width=124)),
    ], gap_x=44.0, min_gap_y=8.0)

    outputs["gh_snippet_03_mesh_and_model.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_mesh_and_model.png", zoom=1.45, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Laminar Turbulence Model & Buoyant Indoor Airflow Recipe
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()
    rec = s4.comp("BF Indoor Airflow Recipe", 760, 140)
    turb = s4.comp("BF Turbulence Model", 0, 0)

    s4.stack_inputs_aligned(rec, [
        ("_buoyant_", s4.toggle("Buoyant", True, 0, 0)),
        ("turbulence_", turb, "turbulence"),
        ("_end_time_", s4.slider("Iterations", 800, 50, 2000, 0, 0, 0)),
        ("model_", s4.named_data("BF Model", "model")),
        ("_write_", s4.toggle("Write Only", False, 0, 0)),
        ("run_", s4.toggle("Run CFD", False, 0, 0)),
    ], gap_x=64.0, min_gap_y=8.0)

    bne._move_obj(turb, -240.0, -18.0)
    _refresh_layout(turb)
    p_lam = s4.compact_panel("Laminar", width=68)
    s4.align_left_of_port(p_lam, turb, "_model_", gap_x=44.0)
    s4.wire(p_lam, turb, "_model_")

    outputs["gh_snippet_04_buoyant_solve.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_buoyant_solve.png", zoom=1.45, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: XZ-Plane Probe Sampling & Ladybug Tools Visualization
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    # Row 1: XZ Plane (0,0.05,0) -> Rectangle -> Boundary Surfaces -> Mesh Surface(40x40)
    #        -> BF Post Probe Grid -> BF Run PostProcess
    rpp = s5.comp("BF Run PostProcess", 1420, 120)
    ppg = s5.comp("BF Post Probe Grid", 0, 0)
    s5.stack_inputs_aligned(rpp, [
        ("_case_dir", s5.named_data("solution", "C:/runs/04_heated_cavity")),
        ("samplers_", ppg, "probe_cloud"),
        ("_run", s5.toggle("Run Post", False, 0, 0)),
    ], gap_x=58.0, min_gap_y=12.0)
    bne._move_obj(ppg, -64.0, 0.0)
    _refresh_layout(ppg)

    msrf = s5.comp("Mesh Surface", 0, 0, nick="Probe Mesh")
    s5.stack_inputs_aligned(ppg, [
        ("_geo", msrf, "M"),
        ("_name_", s5.compact_panel("probe_grid", width=82)),
        ("_fields_", s5.panel("U\nT\np_rgh", 0, 0, width=74, height=62)),
    ], gap_x=50.0, min_gap_y=10.0)
    bne._move_obj(msrf, -56.0, 0.0)
    _refresh_layout(msrf)

    bsrf = s5.comp("Boundary Surfaces", 0, 0)
    s5.stack_inputs_aligned(msrf, [
        ("S", bsrf, "S"),
        ("U", s5.compact_panel("40", width=44)),
        ("V", s5.compact_panel("40", width=44)),
    ], gap_x=48.0, min_gap_y=8.0)

    rect = s5.comp("Rectangle", 0, 0)
    s5.align_left_of_port(rect, bsrf, "E", src_out="R", gap_x=52.0)
    s5.wire(rect, bsrf, "E", "R")

    xz = s5.comp("XZ Plane", 0, 0, nick="XZ")
    s5.stack_inputs_aligned(rect, [
        ("P", xz, "P"),
        ("X", s5.compact_panel("0 To 1.0", width=72)),
        ("Y", s5.compact_panel("0 To 1.0", width=72)),
    ], gap_x=48.0, min_gap_y=8.0)

    p_orig = s5.compact_panel("0,0.05,0", width=78)
    s5.align_left_of_port(p_orig, xz, "O", gap_x=42.0)
    s5.wire(p_orig, xz, "O")

    # Row 2: Field Selection & Ladybug Tools Preview (cleanly spaced below Row 1)
    lpr = s5.comp("BF Load Probe Result", 980, 560)
    fld_vl = s5.value_list("Field", [("U", '"U"'), ("T", '"T"'), ("p_rgh", '"p_rgh"')], 0, 0, 0)
    lp = s5.comp("LB Legend Parameters", 0, 0)
    p_cm = s5.compact_panel("1", width=38)

    s5.stack_inputs_aligned(lpr, [
        ("_probe_result", s5.named_data("result_json", sample_res)),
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

    outputs["gh_snippet_05_post_and_preview.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_post_and_preview.png", zoom=1.35, solve=False
    )

    return outputs
