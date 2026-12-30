# coding: utf-8
"""Build and capture Grasshopper canvas snippets for benchmark-04 (04_plane_poiseuille).

Runs inside Rhino 8 CPython (via ScriptEditor or Rhino MCP run_python).
Reuses ``capture_gh_snippets.SnippetBuilder`` to render 5 crisp, port-aligned,
zero-overlap, zero-warning Grasshopper snippets matching
``examples/grasshopper/benchmarks/04_plane_poiseuille.gh``.
"""
from __future__ import print_function

from pathlib import Path
import sys

import Rhino.Geometry as rg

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


def _make_channel_rhino_curves():
    """Return exact Rhino 8 curves for the 4.0 m x 0.4 m plane Poiseuille channel."""
    p0 = rg.Point3d(0.0, 0.0, 0.0)
    p1 = rg.Point3d(4.0, 0.0, 0.0)
    p2 = rg.Point3d(4.0, 0.4, 0.0)
    p3 = rg.Point3d(0.0, 0.4, 0.0)
    bottom = rg.LineCurve(p0, p1)
    outlet = rg.LineCurve(p1, p2)
    top = rg.LineCurve(p2, p3)
    inlet = rg.LineCurve(p3, p0)
    quad_srf = rg.NurbsSurface.CreateFromCorners(p0, p1, p2, p3)
    quad_brep = quad_srf.ToBrep() if quad_srf is not None else None
    return {
        "bottom": [bottom],
        "outlet": [outlet],
        "top": [top],
        "inlet": [inlet],
        "walls": [bottom, top],
        "quad_brep": quad_brep,
    }


def build_benchmark_04_snippets(output_dir):
    """Generate 5 port-aligned, zero-warning Grasshopper snippets for 04_plane_poiseuille.

    Returns a dict mapping PNG filename -> render metadata dict.
    """
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    geom = _make_channel_rhino_curves()

    from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
    from butterfly.boundarycondition import PressureOutletBC, VelocityInletBC, WallBC
    from butterfly.result import ProbeResult
    from butterfly_grasshopper.extrudeutil import EdgeBoundary, profile_inlet

    real_inlet_bc = profile_inlet(
        VelocityInletBC((0.2, 0.0, 0.0)),
        Vector3D(0, 1, 0),
        [0.0, 15.0, -37.5],
        None,
        0.0,
    )
    p0, p1, p2, p3 = (0.0, 0.0, 0.0), (4.0, 0.0, 0.0), (4.0, 0.4, 0.0), (0.0, 0.4, 0.0)
    real_boundaries = [
        EdgeBoundary([(p0, p1), (p2, p3)], "walls", WallBC()),
        EdgeBoundary([(p1, p2)], "outlet", PressureOutletBC()),
        EdgeBoundary([(p3, p0)], "inlet", real_inlet_bc),
    ]

    sample_pts = [Point3D(x, y, 0.005) for y in (0.1, 0.2, 0.3) for x in (0.5, 2.0, 3.5)]
    sample_res = ProbeResult(
        "probe_grid",
        sample_pts,
        {
            "U": [[0.25, 0.0, 0.0]] * len(sample_pts),
            "p": [0.03] * len(sample_pts),
            "omegaZ": [0.0] * len(sample_pts),
        },
    )

    # ------------------------------------------------------------------
    # Snippet 1: Native Parametric Channel Geometry & Edge Decomposition
    # Rectangle(Length=4.0, Height=0.4) -> Boundary Surfaces -> Deconstruct Brep
    # -> List Item 0/1/2/3 -> Merge(Wall Edges)
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()
    rect = s1.comp("Rectangle", 320, 180, nick="Channel Rect", preview=False)
    s1.stack_inputs_aligned(rect, [
        ("X", s1.slider("Length (m)", 4.0, 2.0, 8.0, 1, 0, 0)),
        ("Y", s1.slider("Height (m)", 0.4, 0.2, 1.0, 2, 0, 0)),
    ], gap_x=54.0, min_gap_y=12.0)

    bsrf = s1.comp("Boundary Surfaces", 0, 0, nick="Channel Quad", preview=False)
    s1.align_right_of_port(bsrf, rect, src_out="R", dst_port="E", gap_x=58.0)
    s1.wire(rect, bsrf, "E", "R")

    dec = s1.comp("Deconstruct Brep", 0, 0, preview=False)
    s1.align_right_of_port(dec, bsrf, src_out="S", dst_port="B", gap_x=58.0)
    s1.wire(bsrf, dec, "B", "S")

    dec_b = _refresh_layout(dec)
    li_x = float(dec_b.Right) + 145.0
    li_ys = (30.0, 145.0, 265.0, 380.0)
    li_specs = [
        ("Bottom", "0", li_ys[0]),
        ("Top", "2", li_ys[1]),
        ("Outlet", "1", li_ys[2]),
        ("Inlet", "3", li_ys[3]),
    ]
    li_comps = {}
    for nick, idx_str, ly in li_specs:
        li = s1.comp("List Item", li_x, ly, nick=nick, preview=False)
        s1.wire(dec, li, "L", "E")
        p_idx = s1.compact_panel(idx_str, width=36)
        s1.align_left_of_port(p_idx, li, "i", gap_x=40.0)
        s1.wire(p_idx, li, "i")
        li_comps[nick] = li

    walls_m = s1.merge_comp(0, 0, 2, nick="Wall Edges")
    s1.align_right_of_port(walls_m, li_comps["Bottom"], src_out="i", dst_port=0, gap_x=76.0, y_offset=50.0)
    s1.wire(li_comps["Bottom"], walls_m, 0, "i")
    s1.wire(li_comps["Top"], walls_m, 1, "i")

    outputs["gh_snippet_01_channel_geometry.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_channel_geometry.png", zoom=1.45, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 2: Parabolic Velocity Inlet & Three Edge Boundaries
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()
    lane_ys = (50.0, 195.0, 360.0)
    eb_walls = s2.comp("BF Edge Boundary", 820, lane_ys[0], nick="walls")
    eb_out = s2.comp("BF Edge Boundary", 820, lane_ys[1], nick="outlet")
    eb_in = s2.comp("BF Edge Boundary", 820, lane_ys[2], nick="inlet")

    s2.stack_inputs_aligned(eb_walls, [
        ("_edges", s2.named_curve("Wall Edges", geom["walls"])),
        ("_name", s2.compact_panel("walls", width=56)),
        ("_bc", s2.comp("BF Wall", 0, 0), "bc"),
    ], gap_x=54.0, min_gap_y=8.0)

    s2.stack_inputs_aligned(eb_out, [
        ("_edges", s2.named_curve("Outlet", geom["outlet"])),
        ("_name", s2.compact_panel("outlet", width=56)),
        ("_bc", s2.comp("BF Outlet", 0, 0), "bc"),
    ], gap_x=54.0, min_gap_y=8.0)

    bc_prof = s2.comp("BF Velocity Profile", 0, 0)
    s2.stack_inputs_aligned(eb_in, [
        ("_edges", s2.named_curve("Inlet", geom["inlet"])),
        ("_name", s2.compact_panel("inlet", width=56)),
        ("_bc", bc_prof, "bc"),
    ], gap_x=54.0, min_gap_y=8.0)
    bne._move_obj(bc_prof, -48.0, 0.0)
    _refresh_layout(bc_prof)

    bc_in = s2.comp("BF Inlet", 0, 0)
    vec_y = s2.comp("Unit Y", 0, 0, nick="Profile Axis")
    p_poly = s2.panel("0\n15.0\n-37.5", 0, 0, nick="Parabola Poly", width=96, height=64)
    s2.stack_inputs_aligned(bc_prof, [
        ("_inlet", bc_in, "bc"),
        ("_axis", vec_y, "V"),
        ("_factors", p_poly),
    ], gap_x=54.0, min_gap_y=12.0)

    vec_x = s2.comp("Unit X", 0, 0, nick="U_in")
    s2.align_left_of_port(vec_x, bc_in, "_velocity", src_out="V", gap_x=46.0)
    s2.wire(vec_x, bc_in, "_velocity", "V")

    p_u = s2.compact_panel("0.2", width=46)
    s2.align_left_of_port(p_u, vec_x, "F", gap_x=40.0)
    s2.wire(p_u, vec_x, "F")

    eb_all = s2.merge_comp(0, 0, 3, nick="Boundaries")
    s2.align_right_of_port(eb_all, eb_out, src_out="boundary", dst_port=1, gap_x=78.0)
    s2.wire(eb_walls, eb_all, 0, "boundary")
    s2.wire(eb_out, eb_all, 1, "boundary")
    s2.wire(eb_in, eb_all, 2, "boundary")

    outputs["gh_snippet_02_parabola_boundaries.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_parabola_boundaries.png", zoom=1.4, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: Stream/Span Grading, Extruded Mesh & BF Model
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()
    em = s3.comp("BF Extruded Mesh", 980, 190)

    quad_msh = s3.comp("Mesh Surface", 0, 0, nick="Quad Mesh", preview=False)
    eg_all = s3.merge_comp(0, 0, 2, nick="Gradings")
    s3.stack_inputs_aligned(em, [
        ("_quads", quad_msh, "M"),
        ("_boundaries", s3.named_data("Boundaries", real_boundaries)),
        ("_cell_size", s3.compact_panel("0.05", width=52)),
        ("_depth", s3.compact_panel("0.01", width=52)),
        ("grading_", eg_all, "R"),
    ], gap_x=58.0, min_gap_y=10.0)

    bne._move_obj(quad_msh, -70.0, -55.0)
    _refresh_layout(quad_msh)
    s3.stack_inputs_aligned(quad_msh, [
        ("S", s3.named_data("Channel Quad", geom["quad_brep"])),
        ("U", s3.compact_panel("1", width=36)),
        ("V", s3.compact_panel("1", width=36)),
    ], gap_x=44.0, min_gap_y=6.0)

    merge_b = _refresh_layout(eg_all)
    gx = float(merge_b.Left) - 245.0
    gy_mid = float(merge_b.Top)
    eg_stream = s3.comp("BF Edge Grading", gx, gy_mid + 5.0, nick="Stream Grade")
    eg_span = s3.comp("BF Edge Grading", gx, gy_mid + 140.0, nick="Span Grade")

    s3.stack_inputs_aligned(eg_stream, [
        ("_edges", s3.named_curve("Bottom", geom["bottom"])),
        ("_count", s3.slider("Stream Cells", 110, 20, 200, 0, 0, 0)),
    ], gap_x=48.0, min_gap_y=8.0)

    s3.stack_inputs_aligned(eg_span, [
        ("_edges", s3.named_curve("Inlet", geom["inlet"])),
        ("_count", s3.slider("Span Cells", 41, 10, 100, 0, 0, 0)),
    ], gap_x=48.0, min_gap_y=8.0)

    s3.wire(eg_stream, eg_all, 0, "grading")
    s3.wire(eg_span, eg_all, 1, "grading")

    mdl = s3.comp("BF Model", 0, 0)
    s3.align_right_of_port(mdl, em, src_out="faces", dst_port="faces_", gap_x=170.0)
    s3.wire(em, mdl, "faces_", "faces")
    s3.wire(em, mdl, "mesh_settings_", "mesh_settings")
    s3.stack_inputs_aligned(mdl, [
        ("_study_type_", s3.compact_panel("indoor", width=62)),
        ("_name_", s3.compact_panel("04_plane_poiseuille", width=136)),
    ], gap_x=42.0, min_gap_y=8.0)

    outputs["gh_snippet_03_grading_model.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_grading_model.png", zoom=1.35, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Steady Laminar Incompressible Solve
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()
    rec = s4.comp("BF Incompressible Recipe", 560, 140)
    s4.stack_inputs_aligned(rec, [
        ("model_", s4.named_data("BF Model", "04_plane_poiseuille")),
        ("_nu_", s4.compact_panel("0.001", width=58)),
        ("_end_time_", s4.slider("Iterations", 800, 50, 2000, 0, 0, 0)),
        ("_write_", s4.toggle("Write Only", False, 0, 0)),
        ("run_", s4.toggle("Run CFD", False, 0, 0)),
    ], gap_x=56.0, min_gap_y=8.0)

    outputs["gh_snippet_04_laminar_solve.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_laminar_solve.png", zoom=1.55, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: Decoupled 80x20 Probe Sampling & Ladybug Tools Preview
    # Two cleanly separated horizontal swimlanes (top: sampling, bottom: preview)
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    # Top lane: XY Plane -> Rectangle -> Boundary Surfaces -> Mesh Surface -> BF Post Probe Grid -> BF Probe Series
    ps = s5.comp("BF Probe Series", 1420, 100)
    ppg = s5.comp("BF Post Probe Grid", 0, 0)
    s5.stack_inputs_aligned(ps, [
        ("_case_dir", s5.named_data("case_dir", "C:/runs/04_plane_poiseuille")),
        ("_probe_cloud", ppg, "probe_cloud"),
        ("run_", s5.toggle("Run Post", False, 0, 0)),
    ], gap_x=56.0, min_gap_y=10.0)
    bne._move_obj(ppg, -60.0, 0.0)
    _refresh_layout(ppg)

    msrf = s5.comp("Mesh Surface", 0, 0, nick="Probe Mesh", preview=False)
    s5.stack_inputs_aligned(ppg, [
        ("_geo", msrf, "M"),
        ("_name_", s5.compact_panel("probe_grid", width=80)),
        ("_fields_", s5.panel("U\np\nomegaZ", 0, 0, width=74, height=62)),
    ], gap_x=50.0, min_gap_y=10.0)
    bne._move_obj(msrf, -50.0, 0.0)
    _refresh_layout(msrf)

    bsrf_p = s5.comp("Boundary Surfaces", 0, 0, preview=False)
    s5.stack_inputs_aligned(msrf, [
        ("S", bsrf_p, "S"),
        ("U", s5.compact_panel("80", width=44)),
        ("V", s5.compact_panel("20", width=44)),
    ], gap_x=46.0, min_gap_y=8.0)

    rect_p = s5.comp("Rectangle", 0, 0, preview=False)
    s5.align_left_of_port(rect_p, bsrf_p, "E", src_out="R", gap_x=50.0)
    s5.wire(rect_p, bsrf_p, "E", "R")

    xy = s5.comp("XY Plane", 0, 0, nick="XY", preview=False)
    s5.stack_inputs_aligned(rect_p, [
        ("P", xy, "P"),
        ("X", s5.compact_panel("0 To 4.0", width=72)),
        ("Y", s5.compact_panel("0 To 0.4", width=72)),
    ], gap_x=46.0, min_gap_y=8.0)

    p_orig = s5.compact_panel("0,0,0.005", width=78)
    s5.align_left_of_port(p_orig, xy, "O", gap_x=40.0)
    s5.wire(p_orig, xy, "O")

    # Bottom lane: List Item(results, Frame) + LB Color Range -> LB Legend Parameters
    #              -> BF Load Probe Result -> LB Preview VisualizationSet
    lpr = s5.comp("BF Load Probe Result", 1040, 560)
    li = s5.comp("List Item", 0, 0, preview=False)
    fld_vl = s5.value_list("Field", [("U", '"U"'), ("p", '"p"'), ("omegaZ", '"omegaZ"')], 0, 0, 0)
    lp = s5.comp("LB Legend Parameters", 0, 0)
    p_cm = s5.compact_panel("1", width=38)

    s5.stack_inputs_aligned(lpr, [
        ("_probe_result", li, "i"),
        ("_field_", fld_vl),
        ("legend_par_", lp, "leg_par"),
        ("color_mode_", p_cm),
    ], gap_x=62.0, min_gap_y=12.0)

    bne._move_obj(li, -115.0, 0.0)
    _refresh_layout(li)
    bne._move_obj(lp, -115.0, 0.0)
    _refresh_layout(lp)

    s5.stack_inputs_aligned(li, [
        ("L", s5.named_data("results", [sample_res])),
        ("i", s5.slider("Frame", 0, 0, 10, 0, 0, 0)),
    ], gap_x=46.0, min_gap_y=8.0)

    cr = s5.comp("LB Color Range", 0, 0)
    s5.align_left_of_port(cr, lp, "colors_", src_out="colors", gap_x=52.0)
    s5.wire(cr, lp, "colors_", "colors")
    p_idx = s5.compact_panel("0", width=38)
    s5.align_left_of_port(p_idx, cr, "_index_", gap_x=40.0)
    s5.wire(p_idx, cr, "_index_")

    pvs = s5.comp("LB Preview VisualizationSet", 0, 0)
    s5.align_right_of_port(pvs, lpr, src_out="vis_set", dst_port="_vis_set", gap_x=64.0)
    s5.wire(lpr, pvs, "_vis_set", "vis_set")

    outputs["gh_snippet_05_post_and_preview.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_post_and_preview.png", zoom=1.35, solve=False
    )

    return outputs
