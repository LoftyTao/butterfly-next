# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for benchmark-05.

Runs inside Rhino 8 CPython (via ScriptEditor or Rhino MCP run_python).
Reuses ``capture_gh_snippets.SnippetBuilder`` to render 5 port-aligned,
zero-overlap, zero-warning local Grasshopper diagrams for
``examples/grasshopper/benchmarks/05_constricted_duct.gh``.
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


def _make_duct_rhino_curves():
    """Construct exact symmetric double-arc XZ curves for 05_constricted_duct.gh."""
    p00 = rg.Point3d(0.0, 0.0, 0.0)
    p10 = rg.Point3d(1.5, 0.0, 0.15)
    p20 = rg.Point3d(3.0, 0.0, 0.0)
    p01 = rg.Point3d(0.0, 0.0, 1.0)
    p11 = rg.Point3d(1.5, 0.0, 0.85)
    p21 = rg.Point3d(3.0, 0.0, 1.0)

    arc_bot = rg.ArcCurve(rg.Arc(p00, p10, p20))
    arc_top = rg.ArcCurve(rg.Arc(p01, p11, p21))
    line_in = rg.LineCurve(p00, p01)
    line_out = rg.LineCurve(p20, p21)
    return arc_bot, arc_top, line_in, line_out


def build_benchmark_05_snippets(output_dir):
    """Generate 5 crisp, port-aligned, zero-warning Grasshopper snippets for 05_constricted_duct."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    arc_bot_crv, arc_top_crv, line_in_crv, line_out_crv = _make_duct_rhino_curves()

    from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
    from butterfly.boundarycondition import PressureOutletBC, VelocityInletBC, WallBC
    from butterfly.result import ProbeResult
    from butterfly_grasshopper.extrudeutil import EdgeBoundary, profile_inlet

    real_inlet_bc = profile_inlet(
        VelocityInletBC((0.4, 0.0, 0.0)),
        Vector3D(0, 0, 1),
        [0.0, 6.0, -6.0],
        None,
        0.0,
    )
    real_boundaries = [
        EdgeBoundary(
            [((0.0, 0.0, 0.0), (3.0, 0.0, 0.0), (1.5, 0.0, 0.15)),
             ((0.0, 0.0, 1.0), (3.0, 0.0, 1.0), (1.5, 0.0, 0.85))],
            "walls",
            WallBC(),
        ),
        EdgeBoundary([((3.0, 0.0, 0.0), (3.0, 0.0, 1.0))], "outlet", PressureOutletBC()),
        EdgeBoundary([((0.0, 0.0, 0.0), (0.0, 0.0, 1.0))], "inlet", real_inlet_bc),
    ]

    sample_pts = [Point3D(x, 0.005, z) for z in (0.3, 0.7) for x in (0.5, 1.5, 2.5)]
    sample_res = ProbeResult(
        "probe_grid",
        sample_pts,
        {
            "U": [[0.45, 0.0, 0.0]] * len(sample_pts),
            "p": [0.05] * len(sample_pts),
            "omegaY": [0.0] * len(sample_pts),
        },
    )

    # ------------------------------------------------------------------
    # Snippet 1: Parametric Symmetric Double-Arc Geometry & Edge Surface
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()
    lane_ys = (120, 275, 425, 580)
    arc_bot = s1.comp("Arc 3Pt", 980, lane_ys[0], nick="Bottom Arc")
    e_out = s1.comp("Line", 980, lane_ys[1], nick="Outlet Edge")
    arc_top = s1.comp("Arc 3Pt", 980, lane_ys[2], nick="Top Arc")
    e_in = s1.comp("Line", 980, lane_ys[3], nick="Inlet Edge")

    srf = s1.comp("Edge Surface", 1220, 325, nick="Duct Quad")
    s1.wire(arc_bot, srf, "A", "A")
    s1.wire(e_out, srf, "B", "L")
    s1.wire(arc_top, srf, "C", "A")
    s1.wire(e_in, srf, "D", "L")

    # Lane 1: Bottom Arc <- (0,0,0), P10, (3.0,0,0)
    p10 = s1.comp("Construct Point", 0, 0, nick="P10", preview=False)
    s1.stack_inputs_aligned(arc_bot, [
        ("A", s1.compact_panel("0,0,0", width=62)),
        ("B", p10, "Pt"),
        ("C", s1.compact_panel("3.0,0,0", width=66)),
    ], gap_x=54.0, min_gap_y=6.0)

    # Lane 2: Outlet Edge <- (3.0,0,0), (3.0,0,1.0)
    s1.stack_inputs_aligned(e_out, [
        ("A", s1.compact_panel("3.0,0,0", width=68)),
        ("B", s1.compact_panel("3.0,0,1.0", width=74)),
    ], gap_x=54.0, min_gap_y=6.0)

    # Lane 3: Top Arc <- (0,0,1.0), P11, (3.0,0,1.0)
    p11 = s1.comp("Construct Point", 0, 0, nick="P11", preview=False)
    s1.stack_inputs_aligned(arc_top, [
        ("A", s1.compact_panel("0,0,1.0", width=74)),
        ("B", p11, "Pt"),
        ("C", s1.compact_panel("3.0,0,1.0", width=74)),
    ], gap_x=54.0, min_gap_y=6.0)

    # Lane 4: Inlet Edge <- (0,0,0), (0,0,1.0)
    s1.stack_inputs_aligned(e_in, [
        ("A", s1.compact_panel("0,0,0", width=68)),
        ("B", s1.compact_panel("0,0,1.0", width=74)),
    ], gap_x=54.0, min_gap_y=6.0)

    # Upstream of P10: X=1.5, Y=0, Z=Division(Pinch/2)
    div = s1.comp("Division", 0, 0, nick="Pinch/2")
    s1.stack_inputs_aligned(p10, [
        ("X", s1.compact_panel("1.5", width=42)),
        ("Y", s1.compact_panel("0", width=36)),
        ("Z", div, "R"),
    ], gap_x=48.0, min_gap_y=4.0)
    # Shift Division left into its own clear vertical corridor for branching down to Subtraction
    bne._move_obj(div, -175.0, 0.0)
    _refresh_layout(div)

    s1.stack_inputs_aligned(div, [
        ("A", s1.slider("Pinch (m)", 0.30, 0.05, 0.45, 2, 0, 0)),
        ("B", s1.compact_panel("2", width=36)),
    ], gap_x=46.0, min_gap_y=8.0)

    # Upstream of P11: X=1.5, Y=0, Z=Subtraction(1-Pinch/2)
    sub = s1.comp("Subtraction", 0, 0, nick="1-Pinch/2")
    s1.stack_inputs_aligned(p11, [
        ("X", s1.compact_panel("1.5", width=42)),
        ("Y", s1.compact_panel("0", width=36)),
        ("Z", sub, "R"),
    ], gap_x=48.0, min_gap_y=4.0)
    bne._move_obj(sub, -78.0, 0.0)
    _refresh_layout(sub)

    p_one = s1.compact_panel("1.0", width=42)
    s1.align_left_of_port(p_one, sub, "A", gap_x=44.0)
    s1.wire(p_one, sub, "A")
    s1.wire(div, sub, "B", "R")

    outputs["gh_snippet_01_parametric_arcs.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_parametric_arcs.png", zoom=1.35, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 2: XZ-Plane Parabolic Velocity Inlet & 3 Edge Boundaries
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()
    eb_walls = s2.comp("BF Edge Boundary", 960, 80, nick="walls")
    eb_out = s2.comp("BF Edge Boundary", 960, 265, nick="outlet")
    eb_in = s2.comp("BF Edge Boundary", 960, 455, nick="inlet")

    # Lane 1: Wall Arcs (Bottom Arc + Top Arc -> Merge) + walls + BF Wall
    walls_m = s2.merge_comp(0, 0, 2, nick="Wall Arcs")
    s2.stack_inputs_aligned(eb_walls, [
        ("_edges", walls_m, "R"),
        ("_name", s2.compact_panel("walls", width=56)),
        ("_bc", s2.comp("BF Wall", 0, 0), "bc"),
    ], gap_x=54.0, min_gap_y=8.0)
    bne._move_obj(walls_m, -58.0, 0.0)
    _refresh_layout(walls_m)
    s2.stack_inputs_aligned(walls_m, [
        (0, s2.named_curve("Bottom Arc", [arc_bot_crv])),
        (1, s2.named_curve("Top Arc", [arc_top_crv])),
    ], gap_x=48.0, min_gap_y=6.0)

    # Lane 2: Outlet Edge + outlet + BF Outlet
    s2.stack_inputs_aligned(eb_out, [
        ("_edges", s2.named_curve("Outlet Edge", [line_out_crv])),
        ("_name", s2.compact_panel("outlet", width=56)),
        ("_bc", s2.comp("BF Outlet", 0, 0), "bc"),
    ], gap_x=54.0, min_gap_y=8.0)

    # Lane 3: Inlet Edge + inlet + BF Velocity Profile (along Unit Z)
    bc_prof = s2.comp("BF Velocity Profile", 0, 0)
    s2.stack_inputs_aligned(eb_in, [
        ("_edges", s2.named_curve("Inlet Edge", [line_in_crv])),
        ("_name", s2.compact_panel("inlet", width=56)),
        ("_bc", bc_prof, "bc"),
    ], gap_x=54.0, min_gap_y=8.0)
    bne._move_obj(bc_prof, -56.0, 0.0)
    _refresh_layout(bc_prof)

    bc_in = s2.comp("BF Inlet", 0, 0)
    vec_z = s2.comp("Unit Z", 0, 0, nick="Profile Axis")
    p_poly = s2.panel("0\n6.0\n-6.0", 0, 0, nick="Parabola Poly", width=86, height=64)
    s2.stack_inputs_aligned(bc_prof, [
        ("_inlet", bc_in, "bc"),
        ("_axis", vec_z, "V"),
        ("_factors", p_poly),
    ], gap_x=54.0, min_gap_y=10.0)

    vec_x = s2.comp("Unit X", 0, 0, nick="U_in")
    s2.align_left_of_port(vec_x, bc_in, "_velocity", src_out="V", gap_x=48.0)
    s2.wire(vec_x, bc_in, "_velocity", "V")

    p_u = s2.compact_panel("0.4", width=44)
    s2.align_left_of_port(p_u, vec_x, "F", gap_x=42.0)
    s2.wire(p_u, vec_x, "F")

    eb_all = s2.merge_comp(1220, 265, 3, nick="Boundaries")
    s2.wire(eb_walls, eb_all, 0, "boundary")
    s2.wire(eb_out, eb_all, 1, "boundary")
    s2.wire(eb_in, eb_all, 2, "boundary")

    outputs["gh_snippet_02_xz_boundaries.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_xz_boundaries.png", zoom=1.4, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: Quad Mesh, 2-Way Edge Grading, Extruded Mesh & BF Model
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()
    em = s3.comp("BF Extruded Mesh", 980, 220)

    quad_msh = s3.comp("Mesh Surface", 0, 0, nick="Quad Mesh", preview=False)
    eg_all = s3.merge_comp(0, 0, 2, nick="Gradings")
    s3.stack_inputs_aligned(em, [
        ("_quads", quad_msh, "M"),
        ("_boundaries", s3.named_data("Boundaries", real_boundaries)),
        ("_cell_size", s3.compact_panel("0.05", width=52)),
        ("_depth", s3.compact_panel("0.01", width=52)),
        ("grading_", eg_all, "R"),
    ], gap_x=58.0, min_gap_y=12.0)

    # Give Quad Mesh breathing space left of Boundaries/cell_size column
    bne._move_obj(quad_msh, -110.0, -30.0)
    _refresh_layout(quad_msh)
    duct_brep = rg.Brep.CreateEdgeSurface([arc_bot_crv, line_out_crv, arc_top_crv, line_in_crv])
    s3.stack_inputs_aligned(quad_msh, [
        ("S", s3.named_data("Duct Quad", duct_brep)),
        ("U", s3.compact_panel("1", width=36)),
        ("V", s3.compact_panel("1", width=36)),
    ], gap_x=48.0, min_gap_y=4.0)

    # Place 2 parallel BF Edge Grading lanes cleanly left of Merge(Gradings)
    merge_b = _refresh_layout(eg_all)
    gx = float(merge_b.Left) - 250.0
    gy_mid = float(merge_b.Top)
    eg_s = s3.comp("BF Edge Grading", gx, gy_mid - 55, nick="Stream Grade")
    eg_n = s3.comp("BF Edge Grading", gx, gy_mid + 85, nick="Span Grade")

    s3.stack_inputs_aligned(eg_s, [
        ("_edges", s3.named_curve("Bottom Arc", [arc_bot_crv])),
        ("_count", s3.slider("Stream Cells", 96, 20, 200, 0, 0, 0)),
    ], gap_x=48.0, min_gap_y=8.0)

    s3.stack_inputs_aligned(eg_n, [
        ("_edges", s3.named_curve("Inlet Edge", [line_in_crv])),
        ("_count", s3.slider("Span Cells", 32, 10, 100, 0, 0, 0)),
    ], gap_x=48.0, min_gap_y=8.0)

    s3.wire(eg_s, eg_all, 0, "grading")
    s3.wire(eg_n, eg_all, 1, "grading")

    # Place BF Model strictly right of BF Extruded Mesh, aligned horizontally on faces_
    mdl = s3.comp("BF Model", 0, 0)
    s3.align_right_of_port(mdl, em, src_out="faces", dst_port="faces_", gap_x=175.0)
    s3.wire(em, mdl, "faces_", "faces")
    s3.wire(em, mdl, "mesh_settings_", "mesh_settings")
    s3.stack_inputs_aligned(mdl, [
        ("_study_type_", s3.compact_panel("indoor", width=62)),
        ("_name_", s3.compact_panel("05_constricted_duct", width=136)),
    ], gap_x=44.0, min_gap_y=8.0)

    outputs["gh_snippet_03_grading_model.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_grading_model.png", zoom=1.35, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Steady Laminar Incompressible Solve
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()
    rec = s4.comp("BF Incompressible Recipe", 680, 140)
    s4.stack_inputs_aligned(rec, [
        ("model_", s4.named_data("BF Model", "model")),
        ("_nu_", s4.compact_panel("0.005", width=56)),
        ("_end_time_", s4.slider("Iterations", 600, 50, 2000, 0, 0, 0)),
        ("_write_", s4.toggle("Write Only", False, 0, 0)),
        ("run_", s4.toggle("Run CFD", False, 0, 0)),
    ], gap_x=56.0, min_gap_y=8.0)

    outputs["gh_snippet_04_solve_laminar.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_solve_laminar.png", zoom=1.55, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: XZ-Plane Probe Sampling & Ladybug Tools Preview
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    # Row 1: XZ Plane (0,0.005,0) -> Rectangle -> Boundary Surfaces -> Mesh Surface(90x30)
    #        -> BF Post Probe Grid -> BF Probe Series
    ps = s5.comp("BF Probe Series", 1420, 120)
    ppg = s5.comp("BF Post Probe Grid", 0, 0)
    s5.stack_inputs_aligned(ps, [
        ("_case_dir", s5.named_data("case_dir", "C:/runs/05_constricted_duct")),
        ("_probe_cloud", ppg, "probe_cloud"),
        ("run_", s5.toggle("Run Post", False, 0, 0)),
    ], gap_x=58.0, min_gap_y=12.0)
    bne._move_obj(ppg, -64.0, 0.0)
    _refresh_layout(ppg)

    msrf = s5.comp("Mesh Surface", 0, 0, nick="Probe Mesh")
    s5.stack_inputs_aligned(ppg, [
        ("_geo", msrf, "M"),
        ("_name_", s5.compact_panel("probe_grid", width=82)),
        ("_fields_", s5.panel("U\np\nomegaY", 0, 0, width=74, height=62)),
    ], gap_x=50.0, min_gap_y=10.0)
    bne._move_obj(msrf, -56.0, 0.0)
    _refresh_layout(msrf)

    bsrf = s5.comp("Boundary Surfaces", 0, 0)
    s5.stack_inputs_aligned(msrf, [
        ("S", bsrf, "S"),
        ("U", s5.compact_panel("90", width=44)),
        ("V", s5.compact_panel("30", width=44)),
    ], gap_x=48.0, min_gap_y=8.0)

    rect = s5.comp("Rectangle", 0, 0)
    s5.align_left_of_port(rect, bsrf, "E", src_out="R", gap_x=52.0)
    s5.wire(rect, bsrf, "E", "R")

    xz = s5.comp("XZ Plane", 0, 0, nick="XZ")
    s5.stack_inputs_aligned(rect, [
        ("P", xz, "P"),
        ("X", s5.compact_panel("0 To 3.0", width=72)),
        ("Y", s5.compact_panel("0 To 1.0", width=72)),
    ], gap_x=48.0, min_gap_y=8.0)

    p_orig = s5.compact_panel("0,0.005,0", width=78)
    s5.align_left_of_port(p_orig, xz, "O", gap_x=42.0)
    s5.wire(p_orig, xz, "O")

    # Row 2: Frame Selection & Ladybug Tools Preview (cleanly spaced below Row 1)
    lpr = s5.comp("BF Load Probe Result", 1040, 560)
    li = s5.comp("List Item", 0, 0)
    fld_vl = s5.value_list("Field", [("U", '"U"'), ("p", '"p"'), ("omegaY", '"omegaY"')], 0, 0, 0)
    lp = s5.comp("LB Legend Parameters", 0, 0)
    p_cm = s5.compact_panel("1", width=38)

    s5.stack_inputs_aligned(lpr, [
        ("_probe_result", li, "i"),
        ("_field_", fld_vl),
        ("legend_par_", lp, "leg_par"),
        ("color_mode_", p_cm),
    ], gap_x=64.0, min_gap_y=12.0)

    bne._move_obj(li, -120.0, 0.0)
    _refresh_layout(li)
    bne._move_obj(lp, -120.0, 0.0)
    _refresh_layout(lp)

    s5.stack_inputs_aligned(li, [
        ("L", s5.named_data("results", [sample_res])),
        ("i", s5.slider("Frame", 0, 0, 10, 0, 0, 0)),
    ], gap_x=48.0, min_gap_y=10.0)

    cr = s5.comp("LB Color Range", 0, 0)
    s5.align_left_of_port(cr, lp, "colors_", src_out="colors", gap_x=54.0)
    s5.wire(cr, lp, "colors_", "colors")
    p_idx = s5.compact_panel("0", width=38)
    s5.align_left_of_port(p_idx, cr, "_index_", gap_x=42.0)
    s5.wire(p_idx, cr, "_index_")

    pvs = s5.comp("LB Preview VisualizationSet", 0, 0)
    s5.align_right_of_port(pvs, lpr, src_out="vis_set", dst_port="_vis_set", gap_x=66.0)
    s5.wire(lpr, pvs, "_vis_set", "vis_set")

    outputs["gh_snippet_05_probe_and_preview.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_probe_and_preview.png", zoom=1.35, solve=False
    )

    return outputs
