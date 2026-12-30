# coding: utf-8
"""Build and capture Grasshopper canvas snippets for benchmark-02 (02_cylinder_shedding).

Runs inside Rhino 8 CPython (via ScriptEditor or Rhino MCP run_python).
Reuses ``SnippetBuilder`` from ``capture_gh_snippets.py`` to export 5 compact,
port-aligned, zero-overlap, zero-warning local Grasshopper canvas diagrams.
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


def build_benchmark_02_snippets(output_dir):
    """Generate 5 crisp, port-aligned Grasshopper snippets for 02_cylinder_shedding."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    quad_mesh, side_crvs, guide_crvs, edge_size, _ = bne._make_ogrid_rhino_geometry("circle")

    # Prepare real Butterfly SDK objects for clean, zero-warning downstream snippets
    from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
    from butterfly.boundarycondition import VelocityInletBC, WallBC, PressureOutletBC
    from butterfly.result import ProbeResult
    from butterfly_grasshopper.extrudeutil import EdgeBoundary, profile_inlet

    examples_of = str(REPO / "examples" / "openfoam")
    if examples_of not in sys.path:
        sys.path.insert(0, examples_of)
    import channel_inputs as ci

    real_inlet_bc = profile_inlet(
        VelocityInletBC((1.0, 0.0, 0.0)),
        Vector3D(0, 1, 0),
        [0.0, 6.0 / 0.41, -6.0 / (0.41 ** 2)],
        None,
        0.0,
    )

    _, _, bcs_raw, _ = ci.channel(2.2, 0.41, 0.2, 0.2, 0.1, "circle")
    real_boundaries = [
        EdgeBoundary(bcs_raw["walls"], "walls", WallBC()),
        EdgeBoundary(bcs_raw["outlet"], "outlet", PressureOutletBC()),
        EdgeBoundary(bcs_raw["inlet"], "inlet", real_inlet_bc),
        EdgeBoundary(bcs_raw["body"], "body", WallBC()),
    ]

    sample_pts = [Point3D(x, y, 0.005) for y in (0.1, 0.3) for x in (0.2, 0.6, 1.0)]
    sample_res = ProbeResult(
        "probe_grid",
        sample_pts,
        {
            "omegaZ": [12.0, -14.0, 8.0, -10.0, 11.0, -9.0],
            "U": [[1.0, 0.0, 0.0]] * len(sample_pts),
            "p": [0.1] * len(sample_pts),
        },
    )

    # ------------------------------------------------------------------
    # Snippet 1: Transient Re = 100 Parabolic Velocity Inlet (U_in = 1.0 m/s)
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()
    bc_prof = s1.comp("BF Velocity Profile", 760, 180)
    bc_in = s1.comp("BF Inlet", 0, 0)
    vec_y = s1.comp("Unit Y", 0, 0, nick="Y Axis")
    p_poly = s1.panel(
        "0\n14.6341463415\n-35.6930398572",
        0, 0, nick="Parabola Poly", width=136, height=68,
    )

    s1.stack_inputs_aligned(bc_prof, [
        ("_inlet", bc_in, "bc"),
        ("_axis", vec_y, "V"),
        ("_factors", p_poly),
    ], gap_x=58.0, min_gap_y=14.0)

    vec_x = s1.comp("Unit X", 0, 0, nick="U_in")
    s1.align_left_of_port(vec_x, bc_in, "_velocity", src_out="V", gap_x=48.0)
    s1.wire(vec_x, bc_in, "_velocity", "V")

    p_u = s1.compact_panel("1.0", width=48)
    s1.align_left_of_port(p_u, vec_x, "F", gap_x=42.0)
    s1.wire(p_u, vec_x, "F")

    outputs["gh_snippet_01_transient_inlet.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_transient_inlet.png", zoom=1.65, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 2: O-Grid Edge Grading, Extruded Mesh & BF Model
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()
    em = s2.comp("BF Extruded Mesh", 1040, 220)

    eg_all = s2.merge_comp(0, 0, 3, nick="Gradings")
    s2.stack_inputs_aligned(em, [
        ("_quads", s2.named_mesh("O-Grid Quads", quad_mesh)),
        ("_boundaries", s2.named_data("Boundaries", real_boundaries)),
        ("_cell_size", s2.compact_panel("{:.6f}".format(edge_size), width=82)),
        ("_depth", s2.compact_panel("0.01", width=54)),
        ("grading_", eg_all, "R"),
    ], gap_x=56.0, min_gap_y=10.0)

    merge_b = _refresh_layout(eg_all)
    gx = float(merge_b.Left) - 270.0
    gy_mid = float(merge_b.Top)
    eg_around = s2.comp("BF Edge Grading", gx, gy_mid - 165, nick="Around Grade")
    eg_radial = s2.comp("BF Edge Grading", gx, gy_mid - 5, nick="Radial Grade")
    eg_wake = s2.comp("BF Edge Grading", gx, gy_mid + 155, nick="Wake Grade")

    s2.stack_inputs_aligned(eg_around, [
        ("_edges", s2.named_curve("Around Strip", guide_crvs["around"])),
        ("_count", s2.slider("Around Cells", 28, 12, 48, 0, 0, 0)),
        ("ratio_", s2.compact_panel("1.0", width=48)),
    ], gap_x=48.0, min_gap_y=8.0)

    s2.stack_inputs_aligned(eg_radial, [
        ("_edges", s2.named_curve("Radial Strip", guide_crvs["radial"])),
        ("_count", s2.slider("Radial Cells", 18, 8, 36, 0, 0, 0)),
        ("ratio_", s2.compact_panel("5.0", width=48)),
    ], gap_x=48.0, min_gap_y=8.0)

    s2.stack_inputs_aligned(eg_wake, [
        ("_edges", s2.named_curve("Wake Strip", guide_crvs["wake"])),
        ("_count", s2.slider("Wake Cells", 168, 60, 240, 0, 0, 0)),
        ("ratio_", s2.compact_panel("2.6", width=48)),
    ], gap_x=48.0, min_gap_y=8.0)

    s2.wire(eg_around, eg_all, 0, "grading")
    s2.wire(eg_radial, eg_all, 1, "grading")
    s2.wire(eg_wake, eg_all, 2, "grading")

    mdl = s2.comp("BF Model", 0, 0)
    s2.align_right_of_port(mdl, em, src_out="faces", dst_port="faces_", gap_x=185.0)
    s2.wire(em, mdl, "faces_", "faces")
    s2.wire(em, mdl, "mesh_settings_", "mesh_settings")
    s2.stack_inputs_aligned(mdl, [
        ("_study_type_", s2.compact_panel("indoor", width=64)),
        ("_name_", s2.compact_panel("02_cylinder_shedding", width=148)),
    ], gap_x=42.0, min_gap_y=10.0)

    outputs["gh_snippet_02_ogrid_extrude.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_ogrid_extrude.png", zoom=1.35, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: Transient Solver (dt=0.002, end=10.0, interval=0.04, keep=16)
    #            + Force Coefficients + Periodic Shedding Analysis
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()
    rec = s3.comp("BF Incompressible Recipe", 960, 140)
    fc = s3.comp("BF Force Coefficients", 0, 0)

    # Stack the 6 top inputs tightly above turbulence_ (left empty), leaving forces_ clear
    s3.stack_inputs_aligned(rec, [
        ("model_", s3.named_data("BF Model", "model")),
        ("_nu_", s3.compact_panel("0.001", width=56)),
        ("_end_time_", s3.compact_panel("10.0", width=50)),
        ("time_step_", s3.compact_panel("0.002", width=56)),
        ("interval_", s3.compact_panel("0.04", width=48)),
        ("keep_", s3.compact_panel("16", width=40)),
    ], gap_x=52.0, min_gap_y=1.0)

    # Place BF Force Coefficients directly horizontal with forces_ in a separate left column
    s3.align_left_of_port(fc, rec, "forces_", src_out="forces", gap_x=175.0)
    s3.wire(fc, rec, "forces_", "forces")

    # Place Write Only and Run CFD toggles cleanly below forces_
    s3.stack_inputs_aligned(rec, [
        ("_write_", s3.toggle("Write Only", False, 0, 0)),
        ("run_", s3.toggle("Run CFD", False, 0, 0)),
    ], gap_x=52.0, min_gap_y=6.0)

    c_pt = s3.comp("Construct Point", 0, 0, nick="Moment Center")
    s3.stack_inputs_aligned(fc, [
        ("_patches", s3.named_data("body", "body")),
        ("_velocity", s3.named_data("U_in", "(1.0, 0, 0)")),
        ("_length", s3.compact_panel("0.1", width=46)),
        ("_area", s3.compact_panel("0.001", width=56)),
        ("center_", c_pt, "Pt"),
    ], gap_x=52.0, min_gap_y=4.0)

    s3.stack_inputs_aligned(c_pt, [
        ("X", s3.compact_panel("0.2", width=44)),
        ("Y", s3.compact_panel("0.2", width=44)),
        ("Z", s3.compact_panel("0.005", width=52)),
    ], gap_x=42.0, min_gap_y=4.0)

    # Place BF Read Forces right of case_dir with clean room for start_=5.0 and periodic_=True
    rf = s3.comp("BF Read Forces", 0, 0)
    s3.align_right_of_port(rf, rec, src_out="case_dir", dst_port="_source", gap_x=185.0)
    s3.wire(rec, rf, "_source", "case_dir")
    s3.stack_inputs_aligned(rf, [
        ("start_", s3.compact_panel("5.0", width=46)),
        ("periodic_", s3.toggle("Periodic", True, 0, 0)),
    ], gap_x=44.0, min_gap_y=6.0)

    outputs["gh_snippet_03_transient_solve_forces.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_transient_solve_forces.png", zoom=1.35, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Probe Grid Construction & Multi-Frame Series Sampling
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()
    ps = s4.comp("BF Probe Series", 1480, 140)
    ppg = s4.comp("BF Post Probe Grid", 0, 0)
    s4.stack_inputs_aligned(ps, [
        ("_case_dir", s4.named_data("case_dir", "C:/runs/02_cylinder_shedding")),
        ("_probe_cloud", ppg, "probe_cloud"),
        ("run_", s4.toggle("Run Post", False, 0, 0)),
    ], gap_x=58.0, min_gap_y=12.0)

    bne._move_obj(ppg, -65.0, 0.0)
    _refresh_layout(ppg)

    msrf = s4.comp("Mesh Surface", 0, 0, nick="Probe Mesh")
    s4.stack_inputs_aligned(ppg, [
        ("_geo", msrf, "M"),
        ("_name_", s4.compact_panel("probe_grid", width=84)),
        ("_fields_", s4.panel("omegaZ\nU\np", 0, 0, width=74, height=62)),
    ], gap_x=50.0, min_gap_y=10.0)

    bne._move_obj(msrf, -55.0, 0.0)
    _refresh_layout(msrf)

    bsrf = s4.comp("Boundary Surfaces", 0, 0)
    s4.stack_inputs_aligned(msrf, [
        ("S", bsrf, "S"),
        ("U", s4.compact_panel("220", width=48)),
        ("V", s4.compact_panel("41", width=44)),
    ], gap_x=48.0, min_gap_y=10.0)

    rect = s4.comp("Rectangle", 0, 0)
    s4.align_left_of_port(rect, bsrf, "E", src_out="R", gap_x=52.0)
    s4.wire(rect, bsrf, "E", "R")

    xy = s4.comp("XY Plane", 0, 0, nick="XY")
    s4.stack_inputs_aligned(rect, [
        ("P", xy, "P"),
        ("X", s4.compact_panel("0 To 2.2", width=74)),
        ("Y", s4.compact_panel("0 To 0.41", width=74)),
    ], gap_x=48.0, min_gap_y=10.0)

    p_orig = s4.compact_panel("0,0,0.005", width=82)
    s4.align_left_of_port(p_orig, xy, "O", gap_x=42.0)
    s4.wire(p_orig, xy, "O")

    outputs["gh_snippet_04_probe_series_sampling.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_probe_series_sampling.png", zoom=1.4, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 5: Frame 15 Selection & Clamped [-20, 20] Vorticity Visualization
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()
    lpr = s5.comp("BF Load Probe Result", 960, 120)
    li = s5.comp("List Item", 0, 0)
    fld_vl = s5.value_list(
        "Field", [("omegaZ", "omegaZ"), ("U", "U"), ("p", "p")], 0, 0, 0
    )
    lp = s5.comp("LB Legend Parameters", 0, 0)

    s5.stack_inputs_aligned(lpr, [
        ("_probe_result", li, "i"),
        ("_field_", fld_vl),
        ("legend_par_", lp, "leg_par"),
    ], gap_x=64.0, min_gap_y=12.0)

    # Shift List Item and LB Legend Parameters left into a dedicated column
    bne._move_obj(li, -145.0, 0.0)
    _refresh_layout(li)
    bne._move_obj(lp, -145.0, 0.0)
    _refresh_layout(lp)

    # Align color_mode_ = 1 directly left of its exact port in the inner column
    p_cm = s5.compact_panel("1", width=38)
    s5.align_left_of_port(p_cm, lpr, "color_mode_", gap_x=54.0)
    s5.wire(p_cm, lpr, "color_mode_")

    s5.stack_inputs_aligned(li, [
        ("L", s5.named_data("results", [sample_res])),
        ("i", s5.slider("Frame", 15, 0, 15, 0, 0, 0)),
    ], gap_x=48.0, min_gap_y=10.0)

    cr = s5.comp("LB Color Range", 0, 0)
    s5.stack_inputs_aligned(lp, [
        ("min_", s5.compact_panel("-20", width=44)),
        ("max_", s5.compact_panel("20", width=44)),
        ("colors_", cr, "colors"),
    ], gap_x=52.0, min_gap_y=4.0)

    p_idx = s5.compact_panel("0", width=36)
    s5.align_left_of_port(p_idx, cr, "_index_", gap_x=42.0)
    s5.wire(p_idx, cr, "_index_")

    pvs = s5.comp("LB Preview VisualizationSet", 0, 0)
    s5.align_right_of_port(pvs, lpr, src_out="vis_set", dst_port="_vis_set", gap_x=66.0)
    s5.wire(lpr, pvs, "_vis_set", "vis_set")

    outputs["gh_snippet_05_series_vorticity_vis.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_series_vorticity_vis.png", zoom=1.4, solve=False
    )

    return outputs
