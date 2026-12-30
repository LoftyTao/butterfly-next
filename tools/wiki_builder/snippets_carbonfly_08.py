# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for carbonfly-08.

Targets ``examples/grasshopper/carbonfly/08_postprocessing_heatmap.gh``
(standalone decoupled YZ-slice heatmap & EN 16798-1 IAQ Category I-IV
post-processing workflow paired with solved transient case
``01a_simple_mech_vent_transient``: 3x3x3 m reference room context via
``BF Room`` + ``BF Visualize by BC``, parametric YZ analysis plane at
``Slice X (m) = 1.5`` with 30x30 ``Mesh Surface`` bound to
``BF Post Probe Grid`` for ``CO2``, ``T``, and ``U``, decoupled multi-time
extraction via ``BF Probe Series`` + ``List Item`` frame selector, three
parallel analysis branches via ``BF Load Probe Result``,
``BF Carbonfly IAQ Comfort`` (7 IAQ standards + Gagge two-node comfort), and
banded EN 16798-1 ``CO2_ppm`` heatmap (400-1600 ppm, 4 segments, 0 decimals),
plus a 4-channel ``Stream Filter`` into ``LB Preview VisualizationSet``).

Reuses ``capture_gh_snippets.SnippetBuilder`` so every snippet has straight
horizontal port-aligned wires, zero bounding-box or Sunglasses overlaps, real
Rhino geometry / Butterfly SDK objects on typed ports, no error-printing report
panels, and zero spurious warning badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_carbonfly_08 import build_carbonfly_08_snippets
    build_carbonfly_08_snippets("wiki/assets/carbonfly-08-postprocessing-heatmap")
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

import Grasshopper as gh
from Grasshopper.Kernel import GH_IconDisplayMode
import Rhino.Geometry as rg

import build_native_examples as bne
from capture_gh_snippets import (
    SnippetBuilder,
    _find_input_param,
    _port_y,
    _refresh_layout,
)


_IAQ_STD_ITEMS = [
    ("EN 16798-1 (EU)", '"EN"'),
    ("LEHB (DE)", '"LEHB"'),
    ("SS 554 (SG)", '"SS"'),
    ("HK EPD", '"HK"'),
    ("UBA (DE)", '"UBA"'),
    ("DOSH (MY)", '"DOSH"'),
    ("NBR (BR)", '"NBR"'),
]


def _assert_snippet_no_overlap(builder, label):
    """Fail fast if any two objects (with Sunglasses header pad) overlap."""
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
        top_pad = 24.0 if bne._needs_sunglasses_pad(obj) else 2.0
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


def _shift_below_group(lower_objs, upper_objs, clearance=44.0):
    """Push ``lower_objs`` downward as a unit if they encroach on ``upper_objs``."""
    _, _, _, upper_bottom = _group_bounds(upper_objs)
    _, lower_top, _, _ = _group_bounds(lower_objs)
    delta = (upper_bottom + float(clearance)) - lower_top
    if delta > 0.0:
        _shift_group(lower_objs, 0.0, delta)


def _sort_specs_by_port_y(dst_comp, specs):
    """Order input specs strictly top-to-bottom by target port Pivot.Y."""
    _refresh_layout(dst_comp)
    return sorted(specs, key=lambda sp: _port_y(_find_input_param(dst_comp, sp[0])))


def _make_yz_slice_mesh3d(x_val=1.5, nu=30, nv=30):
    """Build a pure ladybug_geometry Mesh3D & center points for a 30x30 YZ slice."""
    from ladybug_geometry.geometry3d.mesh import Mesh3D
    from ladybug_geometry.geometry3d.pointvector import Point3D

    verts = []
    for j in range(nv + 1):
        z = 3.0 * float(j) / float(nv)
        for i in range(nu + 1):
            y = 3.0 * float(i) / float(nu)
            verts.append(Point3D(float(x_val), y, z))
    faces = []
    pts = []
    stride = nu + 1
    for j in range(nv):
        zc = 3.0 * (float(j) + 0.5) / float(nv)
        for i in range(nu):
            yc = 3.0 * (float(i) + 0.5) / float(nu)
            a = j * stride + i
            faces.append((a, a + 1, a + stride + 1, a + stride))
            pts.append(Point3D(float(x_val), yc, zc))
    return pts, Mesh3D(verts, faces)


def build_carbonfly_08_snippets(output_dir):
    """Generate 5 crisp, port-aligned, zero-warning Grasshopper snippets for carbonfly-08."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    from butterfly.probe import ProbeCloud
    from butterfly.result import ProbeResult

    sample_pts, sample_mesh = _make_yz_slice_mesh3d(1.5, 4, 4)
    sample_cloud = ProbeCloud.from_points(
        identifier="heatmap_slice",
        points=sample_pts,
        fields=["CO2", "T", "U"],
        interpolation_scheme="cellPoint",
    )
    sample_res = ProbeResult(
        "heatmap_slice",
        sample_pts,
        {
            "CO2": [0.00115] * len(sample_pts),
            "T": [294.15] * len(sample_pts),
            "U": [[0.0, 0.08, -0.14]] * len(sample_pts),
        },
        mesh=sample_mesh,
        time_step=60.0,
    )
    sample_iaq_res = ProbeResult(
        "heatmap_slice",
        sample_pts,
        {
            "CO2_ppm": [760.0] * len(sample_pts),
            "SET": [18.5] * len(sample_pts),
            "PMV_Gagge": [-0.55] * len(sample_pts),
            "T_skin_C": [31.2] * len(sample_pts),
            "T_core_C": [36.84] * len(sample_pts),
        },
        mesh=sample_mesh,
        time_step=60.0,
    )

    # ------------------------------------------------------------------
    # Snippet 1: Reference Room Context & Parametric 30x30 YZ Slice Grid
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()

    # Lane 1 (top): Domain Box (Ref Room 01a) -> BF Room (Room Context) -> BF Visualize by BC (Room Preview)
    ref_box = s1.comp("Domain Box", 360.0, 70.0, nick="Ref Room 01a", preview=False)
    s1.stack_inputs_aligned(ref_box, [
        ("X", s1.compact_panel("0 To 3.0", width=70, height=17)),
        ("Y", s1.compact_panel("0 To 3.0", width=70, height=17)),
        ("Z", s1.compact_panel("0 To 3.0", width=70, height=17)),
    ], gap_x=46.0, min_gap_y=4.0)

    ref_rm = s1.comp("BF Room", 0, 0, nick="Room Context")
    s1.align_right_of_port(ref_rm, ref_box, src_out="B", dst_port="_geo", gap_x=200.0)
    s1.wire(ref_box, ref_rm, "_geo", "B")
    p_rname = s1.compact_panel("room_01a_ref", width=96, height=17)
    s1.align_left_of_port(p_rname, ref_rm, "_name_", gap_x=46.0)
    s1.wire(p_rname, ref_rm, "_name_")

    viz_ctx = s1.comp("BF Visualize by BC", 0, 0, nick="Room Preview")
    s1.align_right_of_port(viz_ctx, ref_rm, src_out="room", dst_port="_bf_objs", gap_x=96.0)
    s1.wire(ref_rm, viz_ctx, "_bf_objs", "room")

    lane1_s1 = list(s1.doc.Objects)

    # Lane 2 (bottom): Slice X (m) -> Construct Point -> YZ Plane -> Rectangle -> Boundary Surfaces
    #                  -> Mesh Surface (30x30) -> BF Post Probe Grid (heatmap_slice)
    pg = s1.comp("BF Post Probe Grid", 1820.0, 320.0, nick="Slice Grid")
    p_pg_name = s1.compact_panel("heatmap_slice", width=102, height=17)
    p_pg_flds = s1.panel("CO2\nT\nU", 0, 0, width=64, height=58)
    s1.stack_inputs_aligned(pg, [
        ("_name_", p_pg_name),
        ("_fields_", p_pg_flds),
    ], gap_x=48.0, min_gap_y=8.0)

    pg_close_left = min(
        float(_refresh_layout(p_pg_name).Left),
        float(_refresh_layout(p_pg_flds).Left),
    )
    msrf = s1.comp("Mesh Surface", 0, 0, nick="Slice Mesh", preview=False)
    msrf_gap = (float(_refresh_layout(pg).Left) - pg_close_left) + 52.0
    s1.align_left_of_port(msrf, pg, "_geo", src_out="M", gap_x=msrf_gap)
    s1.wire(msrf, pg, "_geo", "M")

    p_nu = s1.compact_panel("30", width=42, height=17)
    p_nv = s1.compact_panel("30", width=42, height=17)
    s1.stack_inputs_aligned(msrf, [
        ("U", p_nu),
        ("V", p_nv),
    ], gap_x=46.0, min_gap_y=4.0)

    msrf_close_left = min(float(_refresh_layout(p_nu).Left), float(_refresh_layout(p_nv).Left))
    bsrf = s1.comp("Boundary Surfaces", 0, 0, preview=False)
    bsrf_gap = (float(_refresh_layout(msrf).Left) - msrf_close_left) + 48.0
    s1.align_left_of_port(bsrf, msrf, "S", src_out="S", gap_x=bsrf_gap)
    s1.wire(bsrf, msrf, "S", "S")

    rect_sl = s1.comp("Rectangle", 0, 0, preview=False)
    s1.align_left_of_port(rect_sl, bsrf, "E", src_out="R", gap_x=52.0)
    s1.wire(rect_sl, bsrf, "E", "R")

    p_rx = s1.compact_panel("0 To 3.0", width=72, height=17)
    p_ry = s1.compact_panel("0 To 3.0", width=72, height=17)
    s1.stack_inputs_aligned(rect_sl, [
        ("X", p_rx),
        ("Y", p_ry),
    ], gap_x=46.0, min_gap_y=4.0)

    rect_close_left = min(float(_refresh_layout(p_rx).Left), float(_refresh_layout(p_ry).Left))
    yz_pln = s1.comp("YZ Plane", 0, 0, nick="YZ Plane", preview=False)
    yz_gap = (float(_refresh_layout(rect_sl).Left) - rect_close_left) + 48.0
    s1.align_left_of_port(yz_pln, rect_sl, "P", src_out="P", gap_x=yz_gap)
    s1.wire(yz_pln, rect_sl, "P", "P")

    pt_sl = s1.comp("Construct Point", 0, 0, nick="Slice Origin", preview=False)
    s1.align_left_of_port(pt_sl, yz_pln, "O", src_out="Pt", gap_x=48.0)
    s1.wire(pt_sl, yz_pln, "O", "Pt")

    sl_x = s1.slider("Slice X (m)", 1.5, 0.1, 2.9, 2, 0, 0)
    s1.stack_inputs_aligned(pt_sl, [
        ("X", sl_x),
        ("Y", s1.compact_panel("0.0", width=44, height=17)),
        ("Z", s1.compact_panel("0.0", width=44, height=17)),
    ], gap_x=46.0, min_gap_y=4.0)

    lane2_s1 = [o for o in s1.doc.Objects if o not in lane1_s1]
    _shift_below_group(lane2_s1, lane1_s1, clearance=48.0)

    # Align top lane left edge near bottom lane for a balanced compact framing
    l2_left, _, _, _ = _group_bounds(lane2_s1)
    l1_left, _, _, _ = _group_bounds(lane1_s1)
    _shift_group(lane1_s1, l2_left - l1_left, 0.0)

    _assert_snippet_no_overlap(s1, "gh_snippet_01_ref_room_and_slice_grid.png")
    outputs["gh_snippet_01_ref_room_and_slice_grid.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_ref_room_and_slice_grid.png", zoom=1.18, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 2: Decoupled Time-Series Slice Sampling (BF Probe Series) & Frame Selector
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()

    series = s2.comp("BF Probe Series", 460.0, 120.0)
    p_cdir = s2.panel(
        "01a_simple_mech_vent_transient",
        0, 0,
        nick="Solved Case Dir",
        width=222,
        height=18,
    )
    cap_cloud = s2.named_data("Slice Grid", sample_cloud)
    t_run = s2.toggle("Run Slice", False, 0, 0)

    s2.stack_inputs_aligned(series, [
        ("_case_dir", p_cdir),
        ("_probe_cloud", cap_cloud),
        ("run_", t_run),
    ], gap_x=54.0, min_gap_y=12.0)

    pick = s2.comp("List Item", 0, 0, nick="Select Time")
    s2.align_right_of_port(pick, series, src_out="results", dst_port="L", gap_x=230.0)
    s2.wire(series, pick, "L", "results")

    sl_tf = s2.slider("Time Frame", 12, 0, 60, 0, 0, 0)
    s2.align_left_of_port(sl_tf, pick, "i", gap_x=48.0, y_offset=26.0)
    s2.wire(sl_tf, pick, "i")

    ser_right = float(_refresh_layout(series).Right)
    sl_left = float(_refresh_layout(sl_tf).Left)
    if sl_left < ser_right + 46.0:
        _shift_group([pick, sl_tf], (ser_right + 46.0) - sl_left, 0.0)

    _assert_snippet_no_overlap(s2, "gh_snippet_02_probe_series_time_select.png")
    outputs["gh_snippet_02_probe_series_time_select.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_probe_series_time_select.png", zoom=1.35, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: Physical Fields Branch (BF Load Probe Result) +
    #            7-Standard IAQ & Gagge Two-Node Comfort Branch (BF Carbonfly IAQ Comfort)
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()
    comp_x = 680.0

    # Branch A (top): BF Load Probe Result (CO2 / T_C / U + vector arrows)
    ld_res = s3.comp("BF Load Probe Result", comp_x, 80.0)
    cap_fr_a = s3.named_data("Select Time", sample_res)
    vl_fld = s3.value_list(
        "Field",
        [("CO2 (mass frac)", '"CO2"'), ("Air Temp (C)", '"T_C"'), ("Velocity (U)", '"U"')],
        selected_idx=2,
    )
    sl_arr = s3.slider("Arrow Scale", 0.35, 0.0, 1.0, 2, 0, 0)
    p_cm = s3.compact_panel("1", width=38, height=17)

    s3.stack_inputs_aligned(ld_res, _sort_specs_by_port_y(ld_res, [
        ("_probe_result", cap_fr_a),
        ("_field_", vl_fld),
        ("vector_scale_", sl_arr),
        ("color_mode_", p_cm),
    ]), gap_x=54.0, min_gap_y=8.0)
    branch_a = [ld_res, cap_fr_a, vl_fld, sl_arr, p_cm]

    # Branch B (bottom): BF Carbonfly IAQ Comfort (Slice IAQ & Gagge)
    iaq_c = s3.comp("BF Carbonfly IAQ Comfort", comp_x, 440.0, nick="Slice IAQ & Gagge")
    cap_fr_b = s3.named_data("Select Time", sample_res)
    vl_iaq = s3.value_list("IAQ Standard", _IAQ_STD_ITEMS, selected_idx=0)
    p_out_co2 = s3.compact_panel("400", width=48, height=17)
    p_rh = s3.compact_panel("50.0", width=50, height=17)
    p_met = s3.compact_panel("1.2", width=46, height=17)
    p_clo = s3.compact_panel("0.5", width=46, height=17)
    p_unit = s3.compact_panel("mass_fraction", width=98, height=17)

    s3.stack_inputs_aligned(iaq_c, _sort_specs_by_port_y(iaq_c, [
        ("_probe_result", cap_fr_b),
        ("_iaq_std_", vl_iaq),
        ("_outdoor_co2_", p_out_co2),
        ("_rh_", p_rh),
        ("_met_", p_met),
        ("_clo_", p_clo),
        ("co2_unit_", p_unit),
    ]), gap_x=54.0, min_gap_y=4.0)
    branch_b = [iaq_c, cap_fr_b, vl_iaq, p_out_co2, p_rh, p_met, p_clo, p_unit]
    _shift_below_group(branch_b, branch_a, clearance=48.0)

    # Shared LB Color Range (index 0) -> LB Legend Parameters strictly left of both branches
    ab_left, ab_top, _, ab_bot = _group_bounds(branch_a + branch_b)
    lp = s3.comp("LB Legend Parameters", ab_left - 245.0, 0.5 * (ab_top + ab_bot) - 45.0)
    cr = s3.comp("LB Color Range", 0, 0)
    s3.align_left_of_port(cr, lp, "colors_", src_out="colors", gap_x=50.0)
    s3.wire(cr, lp, "colors_", "colors")
    p_cidx = s3.compact_panel("0", width=38, height=17)
    s3.align_left_of_port(p_cidx, cr, "_index_", gap_x=42.0)
    s3.wire(p_cidx, cr, "_index_")

    lp_right = float(_refresh_layout(lp).Right)
    if lp_right > ab_left - 58.0:
        _shift_group([lp, cr, p_cidx], (ab_left - 58.0) - lp_right, 0.0)

    s3.wire(lp, ld_res, "legend_par_", "leg_par", faint=True)
    s3.wire(lp, iaq_c, "legend_par_", "leg_par", faint=True)

    _assert_snippet_no_overlap(s3, "gh_snippet_03_cfd_and_iaq_branches.png")
    outputs["gh_snippet_03_cfd_and_iaq_branches.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_cfd_and_iaq_branches.png", zoom=1.18, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Banded EN 16798-1 CO2 Heatmap Branch
    #            LB Legend Parameters (400..1600, seg=4, dec=0) -> BF Load Probe Result (CO2_ppm)
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()

    hm_iaq = s4.comp("BF Load Probe Result", 820.0, 140.0, nick="CO2 IAQ Heatmap")
    cap_iaq_res = s4.named_data("IAQ Result", sample_iaq_res)
    p_fld_ppm = s4.compact_panel("CO2_ppm", width=76, height=17)
    lp_cat = s4.comp("LB Legend Parameters", 0, 0, nick="EN16798 Legend")
    p_cm_cat = s4.compact_panel("1", width=38, height=17)

    # Place close scalar inputs tightly on hm_iaq, leaving clear lane for EN16798 Legend
    s4.stack_inputs_aligned(hm_iaq, _sort_specs_by_port_y(hm_iaq, [
        ("_probe_result", cap_iaq_res),
        ("_field_", p_fld_ppm),
        ("color_mode_", p_cm_cat),
    ]), gap_x=52.0, min_gap_y=8.0)

    close_left = min(
        float(_refresh_layout(o).Left) for o in (cap_iaq_res, p_fld_ppm, p_cm_cat)
    )
    lp_gap = (float(_refresh_layout(hm_iaq).Left) - close_left) + 64.0
    s4.align_left_of_port(lp_cat, hm_iaq, "legend_par_", src_out="leg_par", gap_x=lp_gap)
    s4.wire(lp_cat, hm_iaq, "legend_par_", "leg_par")

    p_min = s4.compact_panel("400", width=48, height=17)
    p_max = s4.compact_panel("1600", width=52, height=17)
    p_seg = s4.compact_panel("4", width=38, height=17)
    p_dec = s4.compact_panel("0", width=38, height=17)
    s4.stack_inputs_aligned(lp_cat, _sort_specs_by_port_y(lp_cat, [
        ("min_", p_min),
        ("max_", p_max),
        ("seg_count_", p_seg),
        ("num_decimals_", p_dec),
    ]), gap_x=50.0, min_gap_y=4.0)

    _assert_snippet_no_overlap(s4, "gh_snippet_04_en16798_banded_heatmap.png")
    outputs["gh_snippet_04_en16798_banded_heatmap.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_en16798_banded_heatmap.png", zoom=1.32, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: 4-Channel Stream Filter & LB Preview VisualizationSet
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    sf = s5.stream_filter(480.0, 140.0, n_streams=4, nick="Layer")
    vl_layer = s5.value_list(
        "Preview Layer",
        [
            ("0: Room Context", "0"),
            ("1: CFD Slice (CO2/T/U)", "1"),
            ("2: CO2 ppm / Gagge SET", "2"),
            ("3: IAQ Category (I-IV) Heatmap", "3"),
        ],
        selected_idx=3,
    )
    cap_ctx = s5.named_data("Room Preview", "room_vis_set")
    cap_cfd = s5.named_data("CFD Slice", "cfd_vis_set")
    cap_iaq = s5.named_data("Slice IAQ & Gagge", "iaq_vis_set")
    cap_hm = s5.named_data("CO2 IAQ Heatmap", "en16798_vis_set")

    s5.stack_inputs_aligned(sf, [
        ("G", vl_layer),
        ("0", cap_ctx),
        ("1", cap_cfd),
        ("2", cap_iaq),
        ("3", cap_hm),
    ], gap_x=54.0, min_gap_y=8.0)

    pvs = s5.comp("LB Preview VisualizationSet", 0, 0)
    s5.align_right_of_port(pvs, sf, src_out="S", dst_port="_vis_set", gap_x=235.0)
    s5.wire(sf, pvs, "_vis_set", "S")

    vl_metric = s5.value_list(
        "Metric",
        [
            ("CO2 (ppm)", "0"),
            ("SET (C)", "1"),
            ("PMV (Gagge)", "2"),
            ("T_skin (C)", "3"),
            ("T_core (C)", "4"),
        ],
        selected_idx=0,
    )
    s5.align_left_of_port(vl_metric, pvs, "data_set_", gap_x=48.0, y_offset=28.0)
    s5.wire(vl_metric, pvs, "data_set_")

    sf_right = float(_refresh_layout(sf).Right)
    vlm_left = float(_refresh_layout(vl_metric).Left)
    if vlm_left < sf_right + 44.0:
        _shift_group([pvs, vl_metric], (sf_right + 44.0) - vlm_left, 0.0)

    _assert_snippet_no_overlap(s5, "gh_snippet_05_stream_filter_preview.png")
    outputs["gh_snippet_05_stream_filter_preview.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_stream_filter_preview.png", zoom=1.30, solve=False
    )

    return outputs
