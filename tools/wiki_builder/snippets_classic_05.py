# coding: utf-8
"""Build and capture Grasshopper canvas snippets for classic-05 (05_tower_district).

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


def _compact_domain_box(builder, x0, x1, y0, y1, z0, z1, x, y, nick):
    """Create a port-aligned Domain Box using compact single-line domain panels."""
    box = builder.comp("Domain Box", x, y, nick=nick, preview=False)
    builder.stack_inputs_aligned(
        box,
        [
            ("X", builder.compact_panel("{} To {}".format(x0, x1), width=86)),
            ("Y", builder.compact_panel("{} To {}".format(y0, y1), width=86)),
            ("Z", builder.compact_panel("{} To {}".format(z0, z1), width=76)),
        ],
        gap_x=42.0,
        min_gap_y=2.0,
    )
    return box


def build_classic_05_snippets(output_dir):
    """Generate 5 crisp, port-aligned Grasshopper snippets for 05_tower_district."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    from ladybug_geometry.geometry3d.pointvector import Point3D
    from butterfly.result import ProbeResult

    sample_pts = [Point3D(x, y, 1.5) for y in (-20.0, 20.0) for x in (-20.0, 0.0, 20.0)]
    sample_res = ProbeResult(
        "probe_grid",
        sample_pts,
        {
            "U": [[3.2, 0.1, 0.0]] * len(sample_pts),
            "p": [1.5, -2.0, -0.8, 1.2, -1.8, -0.6],
        },
    )

    # ------------------------------------------------------------------
    # Snippet 1: Parametric Tower Rotation + 4 District Blocks -> BF Face
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()

    # Main Tower + Rotate in the upper lane
    rot = s1.comp("Rotate", 560, 120, nick="Rotated Tower", preview=False)
    tower0 = _compact_domain_box(s1, -8, 8, -5, 5, 0, 48, 300, 95, "Main Tower")
    rad_mul = s1.comp("Multiplication", 300, 245, nick="Deg->Rad")
    s1.stack_inputs_aligned(
        rad_mul,
        [
            ("A", s1.slider("Tower Angle (deg)", 0.0, -90.0, 90.0, 0, 0, 0)),
            ("B", s1.compact_panel("0.01745329", width=86)),
        ],
        gap_x=44.0,
        min_gap_y=4.0,
    )
    s1.wire(tower0, rot, "G", 0)
    s1.wire(rad_mul, rot, "A", "R")

    # Four surrounding district massing blocks spaced cleanly below
    blk_sw = _compact_domain_box(s1, -32, -16, -24, -10, 0, 18, 560, 355, "Block SW")
    blk_se = _compact_domain_box(s1, 16, 34, -24, -10, 0, 22, 560, 495, "Block SE")
    blk_nw = _compact_domain_box(s1, -32, -16, 12, 26, 0, 16, 560, 635, "Block NW")
    blk_ne = _compact_domain_box(s1, 16, 34, 12, 26, 0, 20, 560, 775, "Block NE")

    bm = s1.merge_comp(820, 430, 5, nick="District Massing")
    s1.wire(rot, bm, 0, "G")
    s1.wire(blk_sw, bm, 1, 0)
    s1.wire(blk_se, bm, 2, 0)
    s1.wire(blk_nw, bm, 3, 0)
    s1.wire(blk_ne, bm, 4, 0)

    bf_bldgs = s1.comp("BF Face", 1090, 440, nick="Buildings")
    s1.align_right_of_port(bf_bldgs, bm, src_out="R", dst_port="_geo", gap_x=165.0)
    s1.wire(bm, bf_bldgs, "_geo", "R")
    s1.stack_inputs_aligned(
        bf_bldgs,
        [
            ("_name_", s1.compact_panel("building", width=66)),
            ("_refine_min_", s1.compact_panel("2", width=36)),
            ("_refine_max_", s1.compact_panel("3", width=36)),
        ],
        gap_x=44.0,
        min_gap_y=4.0,
    )

    outputs["gh_snippet_01_tower_district_geo.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_tower_district_geo.png", zoom=1.25, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 2: BF ABL Inlet (5.0 m/s, 270 deg) -> BF Wind Tunnel (6.0 m)
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()
    wt = s2.comp("BF Wind Tunnel", 820, 160)
    abl = s2.comp("BF ABL Inlet", 0, 0)

    s2.stack_inputs_aligned(
        wt,
        [
            ("_faces", s2.named_data("Buildings", "faces")),
            ("_cell_size_", s2.compact_panel("6.0", width=48)),
            ("wind_", abl, "bc"),
        ],
        gap_x=64.0,
        min_gap_y=12.0,
    )

    # Shift BF ABL Inlet slightly left so its sliders sit cleanly outside inner panels
    bne._move_obj(abl, -55.0, 0.0)
    _refresh_layout(abl)

    s2.stack_inputs_aligned(
        abl,
        [
            ("_wind_speed_", s2.slider("Wind (m/s)", 5.0, 1.0, 15.0, 1, 0, 0)),
            ("_wind_dir_", s2.slider("Wind Dir (deg)", 270.0, 0.0, 360.0, 0, 0, 0)),
        ],
        gap_x=48.0,
        min_gap_y=10.0,
    )

    outputs["gh_snippet_02_abl_wind_tunnel.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_abl_wind_tunnel.png", zoom=1.45, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: BF SnappyHexMesh Settings & BF Model (outdoor)
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()
    snappy = s3.comp("BF SnappyHexMesh Settings", 420, 160)
    s3.stack_inputs_aligned(
        snappy,
        [
            ("block_mesh_", s3.named_data("block_mesh", "block_mesh")),
            ("loc_in_mesh_", s3.named_data("loc_in_mesh", "loc_in_mesh")),
        ],
        gap_x=52.0,
        min_gap_y=10.0,
    )

    mdl = s3.comp("BF Model", 0, 0)
    s3.align_right_of_port(mdl, snappy, src_out="mesh_settings", dst_port="mesh_settings_", gap_x=225.0)
    s3.wire(snappy, mdl, "mesh_settings_", "mesh_settings")
    s3.flatten(mdl, "faces_")

    s3.stack_inputs_aligned(
        mdl,
        [
            ("faces_", s3.named_data("Wind Tunnel Faces", "faces")),
        ],
        gap_x=48.0,
        min_gap_y=10.0,
    )
    s3.stack_inputs_aligned(
        mdl,
        [
            ("_study_type_", s3.compact_panel("outdoor", width=66)),
            ("_name_", s3.compact_panel("05_tower_district", width=128)),
        ],
        gap_x=48.0,
        min_gap_y=6.0,
    )

    outputs["gh_snippet_03_snappy_and_model.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_snappy_and_model.png", zoom=1.4, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: BF Turbulence Model (RealizableKE) & BF Outdoor Wind Recipe
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()
    rec = s4.comp("BF Outdoor Wind Recipe", 780, 140)
    turb = s4.comp("BF Turbulence Model", 0, 0)

    s4.align_left_of_port(turb, rec, "turbulence_", src_out="turbulence", gap_x=295.0)
    s4.wire(turb, rec, "turbulence_", "turbulence")

    p_turb = s4.compact_panel("RealizableKE", width=96)
    s4.align_left_of_port(p_turb, turb, "_model_", gap_x=44.0)
    s4.wire(p_turb, turb, "_model_")

    s4.stack_inputs_aligned(
        rec,
        [
            ("_end_time_", s4.slider("Iterations", 400.0, 50.0, 1500.0, 0, 0, 0)),
            ("model_", s4.named_data("BF Model", "model")),
            ("_write_", s4.toggle("Write Only", False, 0, 0)),
            ("run_", s4.toggle("Run CFD", False, 0, 0)),
        ],
        gap_x=52.0,
        min_gap_y=8.0,
    )

    outputs["gh_snippet_04_outdoor_wind_solve.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_outdoor_wind_solve.png", zoom=1.4, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: Decoupled Pedestrian Sampling (z = 1.5 m) & Ladybug Preview
    #            Two horizontal swimlanes with generous vertical clearance (y=120 / y=560)
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    # Upper swimlane (y=120): XY Plane -> Rectangle -> Boundary Surfaces -> Mesh Surface
    #                         -> BF Post Probe Grid -> BF Run PostProcess
    rp = s5.comp("BF Run PostProcess", 1480, 120)
    ppg = s5.comp("BF Post Probe Grid", 0, 0)
    s5.stack_inputs_aligned(
        rp,
        [
            ("_case_dir", s5.named_data("solution", "solution")),
            ("samplers_", ppg, "probe_cloud"),
            ("_run", s5.toggle("Run Post", False, 0, 0)),
        ],
        gap_x=58.0,
        min_gap_y=12.0,
    )
    bne._move_obj(ppg, -75.0, 0.0)
    _refresh_layout(ppg)

    msrf = s5.comp("Mesh Surface", 0, 0, nick="Probe Mesh")
    s5.stack_inputs_aligned(
        ppg,
        [
            ("_geo", msrf, "M"),
            ("_name_", s5.compact_panel("probe_grid", width=84)),
            ("_fields_", s5.panel("U\np", 0, 0, width=48, height=44)),
        ],
        gap_x=50.0,
        min_gap_y=10.0,
    )
    bne._move_obj(msrf, -55.0, 0.0)
    _refresh_layout(msrf)

    bsrf = s5.comp("Boundary Surfaces", 0, 0)
    s5.stack_inputs_aligned(
        msrf,
        [
            ("S", bsrf, "S"),
            ("U", s5.compact_panel("80", width=42)),
            ("V", s5.compact_panel("60", width=42)),
        ],
        gap_x=48.0,
        min_gap_y=8.0,
    )

    rect = s5.comp("Rectangle", 0, 0)
    s5.align_left_of_port(rect, bsrf, "E", src_out="R", gap_x=50.0)
    s5.wire(rect, bsrf, "E", "R")

    xy = s5.comp("XY Plane", 0, 0, nick="XY")
    s5.stack_inputs_aligned(
        rect,
        [
            ("P", xy, "P"),
            ("X", s5.compact_panel("0 To 104", width=72)),
            ("Y", s5.compact_panel("0 To 78", width=68)),
        ],
        gap_x=48.0,
        min_gap_y=8.0,
    )

    p_orig = s5.compact_panel("-44,-39,1.5", width=86)
    s5.align_left_of_port(p_orig, xy, "O", gap_x=42.0)
    s5.wire(p_orig, xy, "O")

    # Lower swimlane (y=560): LB Color Range -> LB Legend Parameters -> BF Load Probe Result -> LB Preview
    lpr = s5.comp("BF Load Probe Result", 1040, 560)
    fld_vl = s5.value_list("Field", [("U", '"U"'), ("p", '"p"')], 0, 0, 0)
    lp = s5.comp("LB Legend Parameters", 0, 0)

    s5.stack_inputs_aligned(
        lpr,
        [
            ("_probe_result", s5.named_data("result_json", sample_res)),
            ("_field_", fld_vl),
            ("legend_par_", lp, "leg_par"),
            ("color_mode_", s5.compact_panel("1", width=38)),
        ],
        gap_x=64.0,
        min_gap_y=12.0,
    )
    bne._move_obj(lp, -120.0, 0.0)
    _refresh_layout(lp)

    cr = s5.comp("LB Color Range", 0, 0)
    s5.align_left_of_port(cr, lp, "colors_", src_out="colors", gap_x=54.0)
    s5.wire(cr, lp, "colors_", "colors")
    p_idx = s5.compact_panel("0", width=36)
    s5.align_left_of_port(p_idx, cr, "_index_", gap_x=42.0)
    s5.wire(p_idx, cr, "_index_")

    pvs = s5.comp("LB Preview VisualizationSet", 0, 0)
    s5.align_right_of_port(pvs, lpr, src_out="vis_set", dst_port="_vis_set", gap_x=66.0)
    s5.wire(lpr, pvs, "_vis_set", "vis_set")

    outputs["gh_snippet_05_pedestrian_vis.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_pedestrian_vis.png", zoom=1.25, solve=False
    )

    return outputs
