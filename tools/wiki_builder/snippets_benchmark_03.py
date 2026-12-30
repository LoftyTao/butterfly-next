# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for benchmark-03.

Targets ``examples/grasshopper/benchmarks/03_square_post.gh`` (2D steady laminar
flow past a 0.1 x 0.1 m square post at Re = 20). Reuses
``capture_gh_snippets.SnippetBuilder`` so every snippet has straight horizontal
port-aligned wires, zero bounding-box or Sunglasses overlaps, named parameter
capsules, and zero spurious orange warning badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_benchmark_03 import build_benchmark_03_snippets
    build_benchmark_03_snippets("wiki/assets/benchmark-03-square-post")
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


def build_benchmark_03_snippets(output_dir):
    """Generate 5 port-aligned, zero-warning Grasshopper snippets for 03_square_post."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    quad_mesh, side_crvs, guide_crvs, edge_size, _ = bne._make_ogrid_rhino_geometry("square")

    # Prepare real Butterfly SDK objects for clean, zero-warning downstream snippets
    from ladybug_geometry.geometry3d.pointvector import Vector3D
    from butterfly.boundarycondition import VelocityInletBC, WallBC, PressureOutletBC
    from butterfly_grasshopper.extrudeutil import EdgeBoundary, profile_inlet

    sys.path.insert(0, str(REPO / "examples" / "openfoam"))
    import channel_inputs as ci

    real_inlet_bc = profile_inlet(
        VelocityInletBC((0.2, 0.0, 0.0)),
        Vector3D(0, 1, 0),
        [0.0, 6.0 / 0.41, -6.0 / (0.41 ** 2)],
        None,
        0.0,
    )

    _, _, bcs_raw, _ = ci.channel(2.2, 0.41, 0.2, 0.2, 0.1, "square")
    real_boundaries = [
        EdgeBoundary(bcs_raw["walls"], "walls", WallBC()),
        EdgeBoundary(bcs_raw["outlet"], "outlet", PressureOutletBC()),
        EdgeBoundary(bcs_raw["inlet"], "inlet", real_inlet_bc),
        EdgeBoundary(bcs_raw["body"], "body", WallBC()),
    ]

    # ------------------------------------------------------------------
    # Snippet 1: Parametric Native GH Square-Post O-Grid Sector
    # (4 straight Line segments -> Edge Surface -> Mesh Surface, 1x1 quad)
    # Bottom sector vertices: (0.15,0.15,0)-(0.25,0.15,0) on square body,
    # outer box edge (0.1,0.1,0)-(0.3,0.1,0).
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()
    ms1 = s1.comp("Mesh Surface", 980, 150, nick="Quad Block")
    es1 = s1.comp("Edge Surface", 0, 0)
    s1.stack_inputs_aligned(ms1, [
        ("S", es1, "S"),
        ("U", s1.compact_panel("1", width=36)),
        ("V", s1.compact_panel("1", width=36)),
    ], gap_x=52.0, min_gap_y=8.0)

    ln_sq = s1.comp("Line", 0, 0, nick="Square Edge")
    ln_r1 = s1.comp("Line", 0, 0, nick="Radial A")
    ln_out = s1.comp("Line", 0, 0, nick="Outer Edge")
    ln_r2 = s1.comp("Line", 0, 0, nick="Radial B")
    s1.stack_inputs_aligned(es1, [
        ("A", ln_sq, "L"),
        ("B", ln_r1, "L"),
        ("C", ln_out, "L"),
        ("D", ln_r2, "L"),
    ], gap_x=64.0, min_gap_y=16.0)

    s1.stack_inputs_aligned(ln_sq, [
        ("A", s1.compact_panel("0.15,0.15,0", width=88)),
        ("B", s1.compact_panel("0.25,0.15,0", width=88)),
    ], gap_x=44.0, min_gap_y=4.0)

    s1.stack_inputs_aligned(ln_r1, [
        ("A", s1.compact_panel("0.15,0.15,0", width=88)),
        ("B", s1.compact_panel("0.1,0.1,0", width=78)),
    ], gap_x=44.0, min_gap_y=4.0)

    s1.stack_inputs_aligned(ln_out, [
        ("A", s1.compact_panel("0.1,0.1,0", width=78)),
        ("B", s1.compact_panel("0.3,0.1,0", width=78)),
    ], gap_x=44.0, min_gap_y=4.0)

    s1.stack_inputs_aligned(ln_r2, [
        ("A", s1.compact_panel("0.25,0.15,0", width=88)),
        ("B", s1.compact_panel("0.3,0.1,0", width=78)),
    ], gap_x=44.0, min_gap_y=4.0)

    _assert_snippet_no_overlap(s1, "gh_snippet_01_square_sector.png")
    outputs["gh_snippet_01_square_sector.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_square_sector.png", zoom=1.45, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 2: Four Boundary Curve Groups & Edge Boundary Binding
    # (Wall Edges, Outlet Edges, Inlet Edges + Parabolic Inlet, Square Edges)
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()
    lane_ys = (80, 235, 390, 545)
    eb_walls = s2.comp("BF Edge Boundary", 640, lane_ys[0], nick="walls")
    eb_out = s2.comp("BF Edge Boundary", 640, lane_ys[1], nick="outlet")
    eb_in = s2.comp("BF Edge Boundary", 640, lane_ys[2], nick="inlet")
    eb_body = s2.comp("BF Edge Boundary", 640, lane_ys[3], nick="body")

    s2.stack_inputs_aligned(eb_walls, [
        ("_edges", s2.named_curve("Wall Edges", side_crvs["walls"])),
        ("_name", s2.compact_panel("walls", width=58)),
        ("_bc", s2.comp("BF Wall", 0, 0), "bc"),
    ], gap_x=54.0, min_gap_y=8.0)

    s2.stack_inputs_aligned(eb_out, [
        ("_edges", s2.named_curve("Outlet Edges", side_crvs["outlet"])),
        ("_name", s2.compact_panel("outlet", width=58)),
        ("_bc", s2.comp("BF Outlet", 0, 0), "bc"),
    ], gap_x=54.0, min_gap_y=8.0)

    s2.stack_inputs_aligned(eb_in, [
        ("_edges", s2.named_curve("Inlet Edges", side_crvs["inlet"])),
        ("_name", s2.compact_panel("inlet", width=58)),
        ("_bc", s2.named_data("Parabolic Inlet", real_inlet_bc)),
    ], gap_x=54.0, min_gap_y=8.0)

    s2.stack_inputs_aligned(eb_body, [
        ("_edges", s2.named_curve("Square Edges", side_crvs["body"])),
        ("_name", s2.compact_panel("body", width=58)),
        ("_bc", s2.comp("BF Wall", 0, 0), "bc"),
    ], gap_x=54.0, min_gap_y=8.0)

    eb_all = s2.merge_comp(930, 295, 4, nick="Boundaries")
    s2.wire(eb_walls, eb_all, 0, "boundary")
    s2.wire(eb_out, eb_all, 1, "boundary")
    s2.wire(eb_in, eb_all, 2, "boundary")
    s2.wire(eb_body, eb_all, 3, "boundary")

    _assert_snippet_no_overlap(s2, "gh_snippet_02_edge_boundaries.png")
    outputs["gh_snippet_02_edge_boundaries.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_edge_boundaries.png", zoom=1.45, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: Three-Way Edge Grading, BF Extruded Mesh & BF Model
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()
    em = s3.comp("BF Extruded Mesh", 1040, 220)

    eg_all = s3.merge_comp(0, 0, 3, nick="Gradings")
    s3.stack_inputs_aligned(em, [
        ("_quads", s3.named_mesh("O-Grid Quads", quad_mesh)),
        ("_boundaries", s3.named_data("Boundaries", real_boundaries)),
        ("_cell_size", s3.compact_panel("{:.6f}".format(edge_size), width=82)),
        ("_depth", s3.compact_panel("0.01", width=54)),
        ("grading_", eg_all, "R"),
    ], gap_x=56.0, min_gap_y=10.0)

    merge_b = _refresh_layout(eg_all)
    gx = float(merge_b.Left) - 270.0
    gy_mid = float(merge_b.Top)
    eg_around = s3.comp("BF Edge Grading", gx, gy_mid - 165, nick="Around Grade")
    eg_radial = s3.comp("BF Edge Grading", gx, gy_mid - 5, nick="Radial Grade")
    eg_wake = s3.comp("BF Edge Grading", gx, gy_mid + 155, nick="Wake Grade")

    s3.stack_inputs_aligned(eg_around, [
        ("_edges", s3.named_curve("Around Strip", guide_crvs["around"])),
        ("_count", s3.slider("Around Cells", 28, 12, 48, 0, 0, 0)),
        ("ratio_", s3.compact_panel("1.0", width=48)),
    ], gap_x=48.0, min_gap_y=8.0)

    s3.stack_inputs_aligned(eg_radial, [
        ("_edges", s3.named_curve("Radial Strip", guide_crvs["radial"])),
        ("_count", s3.slider("Radial Cells", 18, 8, 36, 0, 0, 0)),
        ("ratio_", s3.compact_panel("5.0", width=48)),
    ], gap_x=48.0, min_gap_y=8.0)

    s3.stack_inputs_aligned(eg_wake, [
        ("_edges", s3.named_curve("Wake Strip", guide_crvs["wake"])),
        ("_count", s3.slider("Wake Cells", 168, 60, 240, 0, 0, 0)),
        ("ratio_", s3.compact_panel("2.6", width=48)),
    ], gap_x=48.0, min_gap_y=8.0)

    s3.wire(eg_around, eg_all, 0, "grading")
    s3.wire(eg_radial, eg_all, 1, "grading")
    s3.wire(eg_wake, eg_all, 2, "grading")

    mdl = s3.comp("BF Model", 0, 0)
    s3.align_right_of_port(mdl, em, src_out="faces", dst_port="faces_", gap_x=175.0)
    s3.wire(em, mdl, "faces_", "faces")
    s3.wire(em, mdl, "mesh_settings_", "mesh_settings")
    s3.stack_inputs_aligned(mdl, [
        ("_study_type_", s3.compact_panel("indoor", width=64)),
        ("_name_", s3.compact_panel("03_square_post", width=116)),
    ], gap_x=42.0, min_gap_y=10.0)

    _assert_snippet_no_overlap(s3, "gh_snippet_03_mesh_and_model.png")
    outputs["gh_snippet_03_mesh_and_model.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_mesh_and_model.png", zoom=1.35, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Force Coefficients, Steady Solver & Read Forces
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()
    rec = s4.comp("BF Incompressible Recipe", 940, 140)
    fc = s4.comp("BF Force Coefficients", 0, 0)

    s4.stack_inputs_aligned(rec, [
        ("model_", s4.named_data("BF Model", "model")),
        ("_nu_", s4.compact_panel("0.001", width=56)),
        ("_end_time_", s4.compact_panel("2500", width=54)),
        ("interval_", s4.compact_panel("250", width=48)),
        ("keep_", s4.compact_panel("2", width=38)),
    ], gap_x=52.0, min_gap_y=2.0)

    s4.align_left_of_port(fc, rec, "forces_", src_out="forces", gap_x=175.0)
    s4.wire(fc, rec, "forces_", "forces")

    t_write = s4.toggle("Write Only", False, 0, 0)
    t_run = s4.toggle("Run CFD", False, 0, 0)
    s4.stack_inputs_aligned(rec, [
        ("_write_", t_write),
        ("run_", t_run),
    ], gap_x=52.0, min_gap_y=6.0)

    c_pt = s4.comp("Construct Point", 0, 0, nick="Moment Center")
    s4.stack_inputs_aligned(fc, [
        ("_patches", s4.named_data("body", "body")),
        ("_velocity", s4.named_data("U_in", "(0.2, 0, 0)")),
        ("_length", s4.compact_panel("0.1", width=46)),
        ("_area", s4.compact_panel("0.001", width=56)),
        ("center_", c_pt, "Pt"),
    ], gap_x=52.0, min_gap_y=4.0)

    s4.stack_inputs_aligned(c_pt, [
        ("X", s4.compact_panel("0.2", width=44)),
        ("Y", s4.compact_panel("0.2", width=44)),
        ("Z", s4.compact_panel("0.005", width=52)),
    ], gap_x=42.0, min_gap_y=4.0)

    rf = s4.comp("BF Read Forces", 0, 0)
    s4.align_right_of_port(rf, rec, src_out="case_dir", dst_port="_source", gap_x=66.0)
    s4.wire(rec, rf, "_source", "case_dir")

    _assert_snippet_no_overlap(s4, "gh_snippet_04_forces_and_solve.png")
    outputs["gh_snippet_04_forces_and_solve.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_forces_and_solve.png", zoom=1.4, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: Decoupled Probe Series & Ladybug Tools Visualization
    # Clean two-tier layout: top horizontal chain (Probe Grid -> Probe Series
    # -> List Item -> Load Probe Result -> LB Preview VisualizationSet),
    # bottom legend chain (0 -> LB Color Range -> LB Legend Parameters)
    # strictly clear of upstream probe components.
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()
    lpr = s5.comp("BF Load Probe Result", 1560, 120)
    li = s5.comp("List Item", 0, 0)
    fld_vl = s5.value_list("Field", [("U", "U"), ("p", "p"), ("omegaZ", "omegaZ")], 0, 0, 0)
    lp = s5.comp("LB Legend Parameters", 0, 0)
    p_cm = s5.compact_panel("1", width=38)

    s5.stack_inputs_aligned(lpr, [
        ("_probe_result", li, "i"),
        ("_field_", fld_vl),
        ("legend_par_", lp, "leg_par"),
        ("color_mode_", p_cm),
    ], gap_x=64.0, min_gap_y=12.0)

    # Shift List Item left for generous breathing room, and push LB Legend Parameters
    # lower so the color legend chain sits cleanly in its own bottom lane.
    bne._move_obj(li, -120.0, 0.0)
    _refresh_layout(li)
    bne._move_obj(lp, -120.0, 48.0)
    _refresh_layout(lp)

    cr = s5.comp("LB Color Range", 0, 0)
    s5.align_left_of_port(cr, lp, "colors_", src_out="colors", gap_x=54.0)
    s5.wire(cr, lp, "colors_", "colors")
    p_idx = s5.compact_panel("0", width=38)
    s5.align_left_of_port(p_idx, cr, "_index_", gap_x=42.0)
    s5.wire(p_idx, cr, "_index_")

    # Upstream decoupled sampling chain aligned horizontally on List Item's L port
    ps = s5.comp("BF Probe Series", 0, 0)
    frame_sl = s5.slider("Frame", 1, 0, 1, 0, 0, 0)
    s5.stack_inputs_aligned(li, [
        ("L", ps, "results"),
        ("i", frame_sl),
    ], gap_x=56.0, min_gap_y=12.0)
    bne._move_obj(ps, -110.0, 0.0)
    _refresh_layout(ps)

    ppg = s5.comp("BF Post Probe Grid", 0, 0)
    run_post = s5.toggle("Run Post", False, 0, 0)
    s5.stack_inputs_aligned(ps, [
        ("_case_dir", s5.named_data("case_dir", "C:/runs/03_square_post")),
        ("_probe_cloud", ppg, "probe_cloud"),
        ("run_", run_post),
    ], gap_x=54.0, min_gap_y=12.0)
    bne._move_obj(ppg, -75.0, 0.0)
    _refresh_layout(ppg)

    fields_p = s5.panel("U\np\nomegaZ", 0, 0, width=74, height=62)
    s5.stack_inputs_aligned(ppg, [
        ("_geo", s5.named_data("Probe Mesh (220x41)", "probe_mesh")),
        ("_name_", s5.compact_panel("probe_grid", width=82)),
        ("_fields_", fields_p),
    ], gap_x=48.0, min_gap_y=10.0)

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

    _assert_snippet_no_overlap(s5, "gh_snippet_05_postprocess_vis.png")
    outputs["gh_snippet_05_postprocess_vis.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_postprocess_vis.png", zoom=1.32, solve=False
    )

    return outputs
