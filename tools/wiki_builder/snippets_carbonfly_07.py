# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for carbonfly-07.

Targets ``examples/grasshopper/carbonfly/07_postprocessing_points.gh``
(standalone decoupled multi-point time-series post-processing workflow paired
with the upstream transient case ``03a_simple_nat_vent_human_lod0_transient``:
3.5x3.5x3.0 m reference room context via ``BF Room`` + ``BF Visualize by BC``,
3 explicit 3D monitoring points ``P1(1.000, 0.821, 1.000)``,
``P2(2.546, 2.425, 1.000)``, and ``P3(1.522, 1.611, 2.496)`` bound to
``BF Post Probe Grid`` for ``T``, ``CO2``, and ``U``, decoupled multi-time
extraction via ``BF Probe Series`` + ``List Item`` frame selection, parallel
field readout via ``BF Load Probe Result`` and 7-standard IAQ + Gagge two-node
thermal comfort via ``BF Carbonfly IAQ Comfort``, plus Rhino ``Text Tag 3D``
annotations and ``LB Preview VisualizationSet`` layer switching).

Reuses ``capture_gh_snippets.SnippetBuilder`` so every snippet has straight
horizontal port-aligned wires, zero bounding-box or Sunglasses overlaps, real
Rhino Point3d / Butterfly SDK objects on typed ports, and zero spurious warning
badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_carbonfly_07 import build_carbonfly_07_snippets
    build_carbonfly_07_snippets("wiki/assets/carbonfly-07-postprocessing-points")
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
from Grasshopper.Kernel.Types import GH_Point
import Rhino.Geometry as rg

import build_native_examples as bne
from capture_gh_snippets import SnippetBuilder, _find_output_param, _port_y, _refresh_layout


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


def _shift_below_group(lower_objs, upper_objs, clearance=40.0):
    """Push ``lower_objs`` downward as a unit if they encroach on ``upper_objs``."""
    _, _, _, upper_bottom = _group_bounds(upper_objs)
    _, lower_top, _, _ = _group_bounds(lower_objs)
    delta = (upper_bottom + float(clearance)) - lower_top
    if delta > 0.0:
        _shift_group(lower_objs, 0.0, delta)


def _align_param_right_of_port(dst_param, src_comp, src_out, gap_x=78.0, y_offset=0.0):
    """Place a Grasshopper parameter/panel directly right of ``src_comp.src_out``."""
    src_b = _refresh_layout(src_comp)
    dst_b = _refresh_layout(dst_param)
    src_p = _find_output_param(src_comp, src_out)
    target_left = float(src_b.Right) + float(gap_x)
    dx = target_left - float(dst_b.Left)
    dy = (_port_y(src_p) + float(y_offset)) - _port_y(dst_param)
    bne._move_obj(dst_param, dx, dy)
    _refresh_layout(dst_param)
    return dst_param


def _named_points(builder, nick, pts, x=0.0, y=0.0):
    """Create a named Point parameter capsule populated with real Rhino Point3d objects."""
    p = gh.Kernel.Parameters.Param_Point()
    p.NickName = nick
    p.Name = nick
    p.IconDisplayMode = GH_IconDisplayMode.name
    p.Hidden = True
    for pt in pts:
        if pt is not None:
            p.PersistentData.Append(GH_Point(pt))
    builder.doc.AddObject(p, False)
    bne._place_top_left(p, x, y)
    _refresh_layout(p)
    return p


def build_carbonfly_07_snippets(output_dir):
    """Generate 4 crisp, port-aligned, zero-warning Grasshopper snippets for carbonfly-07."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    from ladybug_geometry.geometry3d.pointvector import Point3D
    from butterfly.probe import ProbeCloud
    from butterfly.result import ProbeResult

    rhino_pts = [
        rg.Point3d(1.000, 0.821, 1.000),
        rg.Point3d(2.546, 2.425, 1.000),
        rg.Point3d(1.522, 1.611, 2.496),
    ]
    lbg_pts = [
        Point3D(1.000, 0.821, 1.000),
        Point3D(2.546, 2.425, 1.000),
        Point3D(1.522, 1.611, 2.496),
    ]
    sample_cloud = ProbeCloud.from_points(
        identifier="monitoring_points",
        points=lbg_pts,
        fields=["T", "CO2", "U"],
        interpolation_scheme="cellPoint",
    )
    sample_res = ProbeResult(
        "monitoring_points",
        lbg_pts,
        {
            "T": [293.85, 294.65, 295.35],
            "CO2": [0.00112, 0.00121, 0.00142],
            "U": [[0.01, 0.04, -0.02], [-0.01, 0.03, 0.01], [0.00, -0.02, 0.01]],
        },
        time_step=300.0,
    )

    # ------------------------------------------------------------------
    # Snippet 1: Reference Room Context & 3 Explicit 3D Monitoring Points
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()

    # Top lane: Domain Box (Ref Room 03a) -> BF Room (Room Context) -> BF Visualize by BC (Room Preview)
    ref_box = s1.comp("Domain Box", 260.0, 60.0, nick="Ref Room 03a", preview=False)
    s1.stack_inputs_aligned(ref_box, [
        ("X", s1.compact_panel("0 To 3.5", width=70, height=17)),
        ("Y", s1.compact_panel("0 To 3.5", width=70, height=17)),
        ("Z", s1.compact_panel("0 To 3.0", width=70, height=17)),
    ], gap_x=44.0, min_gap_y=2.0)

    ref_rm = s1.comp("BF Room", 0, 0, nick="Room Context")
    s1.align_right_of_port(ref_rm, ref_box, src_out="B", dst_port="_geo", gap_x=195.0)
    s1.wire(ref_box, ref_rm, "_geo", "B")
    p_rname = s1.compact_panel("room_03a_ref", width=96, height=17)
    s1.align_left_of_port(p_rname, ref_rm, "_name_", gap_x=46.0)
    s1.wire(p_rname, ref_rm, "_name_")

    viz_ctx = s1.comp("BF Visualize by BC", 0, 0, nick="Room Preview")
    s1.align_right_of_port(viz_ctx, ref_rm, src_out="room", dst_port="_bf_objs", gap_x=96.0)
    s1.wire(ref_rm, viz_ctx, "_bf_objs", "room")

    lane0_s1 = list(s1.doc.Objects)

    # Bottom lane: Probe P1, P2, P3 -> Merge (Probe Points) -> BF Post Probe Grid (Point Probes)
    pt_x = 260.0
    p1 = s1.comp("Construct Point", pt_x, 260.0, nick="Probe P1", preview=True)
    p1_in = s1.stack_inputs_aligned(p1, [
        ("X", s1.compact_panel("1.000", width=52, height=17)),
        ("Y", s1.compact_panel("0.821", width=52, height=17)),
        ("Z", s1.compact_panel("1.000", width=52, height=17)),
    ], gap_x=42.0, min_gap_y=2.0)
    p1_grp = [p1] + p1_in

    p2 = s1.comp("Construct Point", pt_x, 420.0, nick="Probe P2", preview=True)
    p2_in = s1.stack_inputs_aligned(p2, [
        ("X", s1.compact_panel("2.546", width=52, height=17)),
        ("Y", s1.compact_panel("2.425", width=52, height=17)),
        ("Z", s1.compact_panel("1.000", width=52, height=17)),
    ], gap_x=42.0, min_gap_y=2.0)
    p2_grp = [p2] + p2_in
    _shift_below_group(p2_grp, p1_grp, clearance=32.0)

    p3 = s1.comp("Construct Point", pt_x, 580.0, nick="Probe P3", preview=True)
    p3_in = s1.stack_inputs_aligned(p3, [
        ("X", s1.compact_panel("1.522", width=52, height=17)),
        ("Y", s1.compact_panel("1.611", width=52, height=17)),
        ("Z", s1.compact_panel("2.496", width=52, height=17)),
    ], gap_x=42.0, min_gap_y=2.0)
    p3_grp = [p3] + p3_in
    _shift_below_group(p3_grp, p2_grp, clearance=32.0)

    pts_right = max(float(_refresh_layout(o).Right) for o in (p1, p2, p3))
    p2_b = _refresh_layout(p2)
    pts_m = s1.merge_comp(pts_right + 115.0, float(p2_b.Top), 3, nick="Probe Points")
    s1.wire(p1, pts_m, 0, "Pt")
    s1.wire(p2, pts_m, 1, "Pt")
    s1.wire(p3, pts_m, 2, "Pt")

    pg = s1.comp("BF Post Probe Grid", 0, 0, nick="Point Probes")
    s1.align_right_of_port(pg, pts_m, src_out="R", dst_port="_geo", gap_x=220.0)
    s1.wire(pts_m, pg, "_geo", "R")

    p_pg_name = s1.compact_panel("monitoring_points", width=118, height=17)
    p_pg_flds = s1.panel("T\nCO2\nU", 0, 0, width=64, height=58)
    s1.stack_inputs_aligned(pg, [
        ("_name_", p_pg_name),
        ("_fields_", p_pg_flds),
    ], gap_x=46.0, min_gap_y=6.0)

    pts_m_right = float(_refresh_layout(pts_m).Right)
    pg_in_left = min(
        float(_refresh_layout(p_pg_name).Left),
        float(_refresh_layout(p_pg_flds).Left),
    )
    if pg_in_left < pts_m_right + 44.0:
        _shift_group([pg, p_pg_name, p_pg_flds], (pts_m_right + 44.0) - pg_in_left, 0.0)

    lane1_s1 = [o for o in s1.doc.Objects if o not in lane0_s1]
    _shift_below_group(lane1_s1, lane0_s1, clearance=46.0)

    _assert_snippet_no_overlap(s1, "gh_snippet_01_ref_room_and_points.png")
    outputs["gh_snippet_01_ref_room_and_points.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_ref_room_and_points.png", zoom=1.22, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 2: Decoupled Time-Series Probing (BF Probe Series) & Frame Selection
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()

    series = s2.comp("BF Probe Series", 460.0, 120.0)
    p_cdir = s2.panel("03a_simple_nat_vent_human_lod0_transient", 0, 0, nick="Solved Case Dir", width=258, height=18)
    cap_cloud = s2.named_data("Point Probes", sample_cloud)
    t_run = s2.toggle("Run Probes", False, 0, 0)

    s2.stack_inputs_aligned(series, [
        ("_case_dir", p_cdir),
        ("_probe_cloud", cap_cloud),
        ("run_", t_run),
    ], gap_x=54.0, min_gap_y=12.0)

    pick = s2.comp("List Item", 0, 0, nick="Select Time")
    s2.align_right_of_port(pick, series, src_out="results", dst_port="L", gap_x=235.0)
    s2.wire(series, pick, "L", "results")

    sl_tf = s2.slider("Time Frame", 59, 0, 60, 0, 0, 0)
    s2.align_left_of_port(sl_tf, pick, "i", gap_x=48.0, y_offset=26.0)
    s2.wire(sl_tf, pick, "i")

    ser_right = float(_refresh_layout(series).Right)
    sl_left = float(_refresh_layout(sl_tf).Left)
    if sl_left < ser_right + 46.0:
        _shift_group([pick, sl_tf], (ser_right + 46.0) - sl_left, 0.0)

    _assert_snippet_no_overlap(s2, "gh_snippet_02_probe_series_time.png")
    outputs["gh_snippet_02_probe_series_time.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_probe_series_time.png", zoom=1.35, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: Physical Fields, 7-Standard IAQ & Gagge Two-Node Comfort
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()
    comp_x = 520.0

    # Branch A (top): BF Load Probe Result -> Point Values panel
    ld_res = s3.comp("BF Load Probe Result", comp_x, 80.0)
    cap_fr_a = s3.named_data("Select Time", sample_res)
    vl_fld = s3.value_list(
        "Field",
        [("CO2 (mass frac)", '"CO2"'), ("Air Temp (C)", '"T_C"'), ("Velocity (U)", '"U"')],
        selected_idx=0,
    )
    s3.stack_inputs_aligned(ld_res, [
        ("_probe_result", cap_fr_a),
        ("_field_", vl_fld),
    ], gap_x=54.0, min_gap_y=12.0)

    p_vals = s3.panel("", 0, 0, nick="Point Values", width=165, height=78, multiline=True)
    _align_param_right_of_port(p_vals, ld_res, "values", gap_x=78.0)
    s3.wire(ld_res, p_vals, 0, "values")
    branch_a = [ld_res, cap_fr_a, vl_fld, p_vals]

    # Branch B (bottom): BF Carbonfly IAQ Comfort (Point IAQ & Gagge) -> CO2 (ppm) & IAQ Categories
    iaq_c = s3.comp("BF Carbonfly IAQ Comfort", comp_x, 420.0, nick="Point IAQ & Gagge")
    cap_fr_b = s3.named_data("Select Time", sample_res)
    vl_iaq = s3.value_list("IAQ Standard", _IAQ_STD_ITEMS, selected_idx=0)
    p_out_co2 = s3.compact_panel("400", width=48, height=17)
    p_rh = s3.compact_panel("50.0", width=50, height=17)
    p_met = s3.compact_panel("1.2", width=46, height=17)
    p_clo = s3.compact_panel("0.5", width=46, height=17)
    p_unit = s3.compact_panel("mass_fraction", width=98, height=17)

    s3.stack_inputs_aligned(iaq_c, [
        ("_probe_result", cap_fr_b),
        ("_iaq_std_", vl_iaq),
        ("_outdoor_co2_", p_out_co2),
        ("_rh_", p_rh),
        ("_met_", p_met),
        ("_clo_", p_clo),
        ("co2_unit_", p_unit),
    ], gap_x=54.0, min_gap_y=4.0)

    p_co2 = s3.panel("", 0, 0, nick="CO2 (ppm)", width=165, height=74, multiline=True)
    p_cat = s3.panel("", 0, 0, nick="IAQ Categories", width=165, height=74, multiline=True)
    _align_param_right_of_port(p_cat, iaq_c, "iaq_categories", gap_x=78.0)
    s3.wire(iaq_c, p_cat, 0, "iaq_categories")
    _align_param_right_of_port(p_co2, iaq_c, "co2_ppm", gap_x=78.0)
    s3.wire(iaq_c, p_co2, 0, "co2_ppm")
    _shift_below_group([p_co2], [p_cat], clearance=26.0)

    branch_b = [
        iaq_c, cap_fr_b, vl_iaq, p_out_co2, p_rh, p_met, p_clo, p_unit, p_cat, p_co2,
    ]
    _shift_below_group(branch_b, branch_a, clearance=48.0)

    _assert_snippet_no_overlap(s3, "gh_snippet_03_fields_and_iaq_comfort.png")
    outputs["gh_snippet_03_fields_and_iaq_comfort.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_fields_and_iaq_comfort.png", zoom=1.18, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Rhino 3D Text Tags, Shared Legend & Ladybug Visualization Preview
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()

    # Band 1 (top): Format (Point Label) -> Text Tag 3D (3D Labels)
    fmt = s4.comp("Format", 360.0, 90.0, nick="Point Label")
    p_fmt = s4.compact_panel("CO2: {0:0} ppm | {1}", width=162, height=17)
    cap_co2 = s4.named_data("co2_ppm", [740.0, 810.0, 920.0])
    cap_cat = s4.named_data("iaq_categories", ["Category I", "Category I", "Category I"])
    s4.stack_inputs_aligned(fmt, [
        ("F", p_fmt),
        ("0", cap_co2),
        ("1", cap_cat),
    ], gap_x=50.0, min_gap_y=8.0)

    tag = s4.comp("Text Tag 3D", 0, 0, nick="3D Labels")
    s4.align_right_of_port(tag, fmt, src_out="T", dst_port="T", gap_x=200.0)
    s4.wire(fmt, tag, "T", "T")

    cap_pts = _named_points(s4, "Probe Points", rhino_pts)
    p_size = s4.compact_panel("0.18", width=48, height=17)
    s4.align_left_of_port(cap_pts, tag, "L", gap_x=50.0, y_offset=-14.0)
    s4.wire(cap_pts, tag, "L")
    s4.align_left_of_port(p_size, tag, "S", gap_x=50.0, y_offset=14.0)
    s4.wire(p_size, tag, "S")

    fmt_right = float(_refresh_layout(fmt).Right)
    tag_in_left = min(
        float(_refresh_layout(cap_pts).Left),
        float(_refresh_layout(p_size).Left),
    )
    if tag_in_left < fmt_right + 48.0:
        _shift_group([tag, cap_pts, p_size], (fmt_right + 48.0) - tag_in_left, 0.0)

    band1_s4 = list(s4.doc.Objects)

    # Band 2 (middle): Stream Filter (Layer) -> LB Preview VisualizationSet
    sf = s4.stream_filter(480.0, 320.0, n_streams=3, nick="Layer")
    vl_layer = s4.value_list(
        "Preview Layer",
        [("0: Room Context", "0"), ("1: Point CFD Field", "1"), ("2: Point IAQ / SET", "2")],
        selected_idx=2,
    )
    cap_ctx = s4.named_data("Room Preview", "room_vis_set")
    cap_fld = s4.named_data("Point CFD Field", "field_vis_set")
    cap_iaq = s4.named_data("Point IAQ & Gagge", "iaq_vis_set")
    s4.stack_inputs_aligned(sf, [
        ("G", vl_layer),
        ("0", cap_ctx),
        ("1", cap_fld),
        ("2", cap_iaq),
    ], gap_x=52.0, min_gap_y=8.0)

    pvs = s4.comp("LB Preview VisualizationSet", 0, 0)
    s4.align_right_of_port(pvs, sf, src_out="S", dst_port="_vis_set", gap_x=88.0)
    s4.wire(sf, pvs, "_vis_set", "S")

    band2_s4 = [o for o in s4.doc.Objects if o not in band1_s4]
    _shift_below_group(band2_s4, band1_s4, clearance=48.0)

    # Band 3 (bottom): Shared Color Range -> LB Legend Parameters
    lp = s4.comp("LB Legend Parameters", 480.0, 560.0)
    cr = s4.comp("LB Color Range", 0, 0)
    s4.align_left_of_port(cr, lp, "colors_", src_out="colors", gap_x=56.0)
    s4.wire(cr, lp, "colors_", "colors")
    p_cidx = s4.compact_panel("0", width=38, height=17)
    s4.align_left_of_port(p_cidx, cr, "_index_", gap_x=44.0)
    s4.wire(p_cidx, cr, "_index_")

    band3_s4 = [o for o in s4.doc.Objects if o not in band1_s4 and o not in band2_s4]
    _shift_below_group(band3_s4, band1_s4 + band2_s4, clearance=46.0)

    _assert_snippet_no_overlap(s4, "gh_snippet_04_3d_tags_and_preview.png")
    outputs["gh_snippet_04_3d_tags_and_preview.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_3d_tags_and_preview.png", zoom=1.22, solve=False
    )

    return outputs
