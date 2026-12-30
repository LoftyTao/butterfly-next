# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for workflow-04.

Targets ``examples/grasshopper/04_wind_rose_pedestrian_comfort.gh`` (three-building
plaza inside a single 16-sector cylindrical wind tunnel, 8-direction wind rose
study with shared snappyHexMesh reuse, decoupled pedestrian-height probe grid
sampling, interactive directional/envelope exploration, and annual Lawson LDDC /
NEN 8100 pedestrian wind comfort). Reuses ``capture_gh_snippets.SnippetBuilder``
so every snippet has straight horizontal port-aligned wires, zero bounding-box
or Sunglasses overlaps, real Rhino meshes on geometry inputs, and zero spurious
warning or error badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_workflow_04 import build_workflow_04_snippets
    build_workflow_04_snippets("wiki/assets/workflow-04-wind-rose-pedestrian-comfort")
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
from capture_gh_snippets import SnippetBuilder, _refresh_layout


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


def _shift_below_group(lower_objs, upper_objs, clearance=38.0):
    """Push ``lower_objs`` downward as a unit if they encroach on ``upper_objs``."""
    _, _, _, upper_bottom = _group_bounds(upper_objs)
    _, lower_top, _, _ = _group_bounds(lower_objs)
    delta = (upper_bottom + float(clearance)) - lower_top
    if delta > 0.0:
        _shift_group(lower_objs, 0.0, delta)


def _named_meshes(builder, nick, meshes, x=0, y=0):
    """Create a named Param_Mesh capsule holding one or more real Rhino Meshes."""
    pm = gh.Kernel.Parameters.Param_Mesh()
    pm.NickName = nick
    pm.Name = nick
    pm.IconDisplayMode = GH_IconDisplayMode.name
    for m in meshes:
        pm.PersistentData.Append(gh.Kernel.Types.GH_Mesh(m))
    pm.Hidden = True
    builder._track(pm, x, y)
    _refresh_layout(pm)
    return pm


def _make_box_mesh(x0, y0, z0, x1, y1, z1):
    """Construct a real closed Rhino Mesh box matching the .gh coordinates."""
    box = rg.BoundingBox(rg.Point3d(x0, y0, z0), rg.Point3d(x1, y1, z1))
    return rg.Mesh.CreateFromBox(box, 1, 1, 1)


def _make_plaza_rhino_mesh(x0=-18.0, x1=18.0, y0=-14.0, y1=18.0, nx=36, ny=32):
    """Construct a real 36x32 Rhino quad Mesh at z=0 matching Plaza grid in the .gh."""
    mesh = rg.Mesh()
    dx = (x1 - x0) / float(nx)
    dy = (y1 - y0) / float(ny)
    for j in range(ny + 1):
        y = y0 + j * dy
        for i in range(nx + 1):
            x = x0 + i * dx
            mesh.Vertices.Add(x, y, 0.0)
    stride = nx + 1
    for j in range(ny):
        for i in range(nx):
            a = j * stride + i
            mesh.Faces.AddFace(a, a + 1, a + stride + 1, a + stride)
    mesh.Normals.ComputeNormals()
    mesh.Compact()
    return mesh


def build_workflow_04_snippets(output_dir):
    """Generate 5 port-aligned, zero-warning Grasshopper snippets for workflow-04."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    bldg_meshes = [
        _make_box_mesh(-10.0, -5.0, 0.0, -4.0, 5.0, 6.0),   # west (6x10x6 m)
        _make_box_mesh(4.0, -3.0, 0.0, 10.0, 7.0, 8.0),    # east (6x10x8 m)
        _make_box_mesh(-5.0, 9.0, 0.0, 2.0, 14.0, 5.0),    # north (7x5x5 m)
    ]
    study_box_mesh = _make_box_mesh(-20.0, -16.0, -0.4, 20.0, 20.0, 6.2)
    plaza_mesh = _make_plaza_rhino_mesh()

    # ------------------------------------------------------------------
    # Snippet 1: Three Plaza Buildings, Outdoor Wind Recipe & 16-Sector Tunnel
    # Real Rhino Mesh boxes -> BF Face + BF Outdoor Wind Recipe -> BF Wind Tunnel
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()

    # Upper-left lane: Buildings (3 real Mesh boxes) -> BF Face
    f_bldgs = s1.comp("BF Face", 620.0, 90.0, nick="Buildings Face")
    p_geo = _named_meshes(s1, "Buildings", bldg_meshes)
    p_names = s1.panel("west\neast\nnorth", 0, 0, width=72, height=62, multiline=False)
    p_type = s1.compact_panel("Building", width=72)
    p_rmin = s1.compact_panel("2", width=40)
    p_rmax = s1.compact_panel("3", width=40)
    t_mesh = s1.toggle("As Mesh", True, 0, 0)

    s1.stack_inputs_aligned(f_bldgs, [
        ("_geo", p_geo),
        ("_name_", p_names),
        ("_type_", p_type),
        ("_refine_min_", p_rmin),
        ("_refine_max_", p_rmax),
        ("_as_mesh_", t_mesh),
    ], gap_x=54.0, min_gap_y=6.0)
    upper_s1 = [f_bldgs, p_geo, p_names, p_type, p_rmin, p_rmax, t_mesh]

    # Lower-left lane: BF Outdoor Wind Recipe (Uref=5, Zref=10, z0=0.1, end=240)
    rec = s1.comp("BF Outdoor Wind Recipe", 620.0, 420.0)
    p_ws = s1.compact_panel("5", width=44)
    p_zh = s1.compact_panel("10", width=44)
    p_z0 = s1.compact_panel("0.1", width=48)
    p_end = s1.compact_panel("240", width=50)
    s1.stack_inputs_aligned(rec, [
        ("_wind_speed_", p_ws),
        ("_ref_height_", p_zh),
        ("_z0_", p_z0),
        ("_end_time_", p_end),
    ], gap_x=54.0, min_gap_y=6.0)
    lower_s1 = [rec, p_ws, p_zh, p_z0, p_end]
    _shift_below_group(lower_s1, upper_s1, clearance=46.0)

    # Right stage: BF Wind Tunnel (16-sector cylindrical perimeter, cell_size=4.0)
    left_right = max(float(_refresh_layout(f_bldgs).Right), float(_refresh_layout(rec).Right))
    mid_y1 = 0.5 * (float(_refresh_layout(f_bldgs).Top) + float(_refresh_layout(rec).Bottom))
    wt = s1.comp("BF Wind Tunnel", left_right + 250.0, mid_y1 - 90.0)

    t_cyl = s1.toggle("Cylindrical", True, 0, 0)
    p_nsec = s1.compact_panel("16", width=44)
    p_cs = s1.compact_panel("4.0", width=46)
    s1.stack_inputs_aligned(wt, [
        ("_cylindrical_", t_cyl),
        ("_n_sectors_", p_nsec),
        ("_cell_size_", p_cs),
    ], gap_x=54.0, min_gap_y=6.0)

    # Ensure BF Wind Tunnel's local controls sit cleanly right of left lanes
    wt_in_left = min(
        float(_refresh_layout(o).Left) for o in (t_cyl, p_nsec, p_cs)
    )
    if wt_in_left < left_right + 52.0:
        _shift_group([wt, t_cyl, p_nsec, p_cs], (left_right + 52.0) - wt_in_left, 0.0)

    s1.wire(f_bldgs, wt, "_faces", "faces")
    s1.wire(rec, wt, "wind_", "recipe")

    _assert_snippet_no_overlap(s1, "gh_snippet_01_buildings_and_tunnel.png")
    outputs["gh_snippet_01_buildings_and_tunnel.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_buildings_and_tunnel.png", zoom=1.22, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 2: Shared SnappyHexMesh Settings, Study Area Refinement & BF Model
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()

    # Upper-left lane: BF SnappyHexMesh Settings (cells_between=2)
    shm = s2.comp("BF SnappyHexMesh Settings", 560.0, 90.0)
    cap_bm = s2.named_data("BlockMesh", "block_mesh")
    cap_loc = s2.named_data("LocInMesh", "location_in_mesh")
    p_cbl = s2.compact_panel("2", width=40)
    s2.stack_inputs_aligned(shm, [
        ("block_mesh_", cap_bm),
        ("loc_in_mesh_", cap_loc),
        ("_cells_between_", p_cbl),
    ], gap_x=54.0, min_gap_y=8.0)
    upper_s2 = [shm, cap_bm, cap_loc, p_cbl]

    # Lower-left lane: Study area box (real Mesh) -> BF Refinement Region (level=2)
    ref_reg = s2.comp("BF Refinement Region", 560.0, 390.0, nick="Study Area")
    m_study = s2.named_mesh("Study area", study_box_mesh)
    p_rlvl = s2.compact_panel("2", width=40)
    p_rname = s2.compact_panel("study_area", width=84)
    s2.stack_inputs_aligned(ref_reg, [
        ("_geo", m_study),
        ("_level", p_rlvl),
        ("_name_", p_rname),
    ], gap_x=54.0, min_gap_y=8.0)
    lower_s2 = [ref_reg, m_study, p_rlvl, p_rname]
    _shift_below_group(lower_s2, upper_s2, clearance=46.0)

    # Right stage: BF Model ("wind_plaza")
    left_right2 = max(float(_refresh_layout(shm).Right), float(_refresh_layout(ref_reg).Right))
    mdl = s2.comp("BF Model", left_right2 + 280.0, 170.0)

    cap_faces = s2.named_data("Wind Tunnel Faces", "wt_faces")
    cap_ss = s2.named_data("Solver Settings", "solver_settings")
    p_mname = s2.compact_panel("wind_plaza", width=86)
    s2.stack_inputs_aligned(mdl, [
        ("faces_", cap_faces),
        ("solver_settings_", cap_ss),
        ("_name_", p_mname),
    ], gap_x=54.0, min_gap_y=12.0)

    mdl_in_left = min(
        float(_refresh_layout(o).Left) for o in (cap_faces, cap_ss, p_mname)
    )
    if mdl_in_left < left_right2 + 54.0:
        _shift_group([mdl, cap_faces, cap_ss, p_mname], (left_right2 + 54.0) - mdl_in_left, 0.0)

    s2.wire(ref_reg, mdl, "refinements_", "refinement")
    s2.wire(shm, mdl, "mesh_settings_", "mesh_settings")

    _assert_snippet_no_overlap(s2, "gh_snippet_02_mesh_and_model.png")
    outputs["gh_snippet_02_mesh_and_model.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_mesh_and_model.png", zoom=1.25, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: 8-Direction Wind Rose, Model Validation & OpenFOAM Study Launch
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()

    # Left stage: BF Wind Rose (8 azimuths, cylindrical=True)
    wr = s3.comp("BF Wind Rose", 520.0, 180.0)
    cap_mdl = s3.named_data("BF Model", "wind_plaza")
    p_dirs = s3.panel(
        "0\n45\n90\n135\n180\n225\n270\n315",
        0, 0, nick="8 Directions", width=66, height=150, multiline=False,
    )
    t_wrcyl = s3.toggle("Cylindrical", True, 0, 0)
    s3.stack_inputs_aligned(wr, [
        ("model_", cap_mdl),
        ("directions_", p_dirs),
        ("_cylindrical_", t_wrcyl),
    ], gap_x=54.0, min_gap_y=8.0)

    wr_right = float(_refresh_layout(wr).Right)

    # Right-upper lane: BF Validate Model
    val = s3.comp("BF Validate Model", wr_right + 240.0, 80.0)
    t_val = s3.toggle("Validate", True, 0, 0)
    s3.align_left_of_port(t_val, val, "_validate", gap_x=50.0)
    s3.wire(t_val, val, "_validate")
    s3.wire(wr, val, "_model", "model")
    row_val = [val, t_val]

    # Right-lower lane: BF Run OpenFOAM
    roam = s3.comp("BF Run OpenFOAM", wr_right + 240.0, 320.0)
    t_write = s3.toggle("Write", False, 0, 0)
    t_run = s3.toggle("Run Study", False, 0, 0)
    s3.stack_inputs_aligned(roam, [
        ("_write", t_write),
        ("run_", t_run),
    ], gap_x=50.0, min_gap_y=8.0)
    s3.wire(wr, roam, "_model", "model")
    row_run = [roam, t_write, t_run]

    _shift_below_group(row_run, row_val, clearance=44.0)

    # Guarantee generous horizontal gutter between BF Wind Rose and right toggles
    right_s3 = row_val + row_run
    r_left3, _, _, _ = _group_bounds(right_s3)
    if r_left3 < wr_right + 56.0:
        _shift_group(right_s3, (wr_right + 56.0) - r_left3, 0.0)

    _assert_snippet_no_overlap(s3, "gh_snippet_03_wind_rose_solve.png")
    outputs["gh_snippet_03_wind_rose_solve.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_wind_rose_solve.png", zoom=1.25, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Pedestrian Probe Grid, Decoupled PostProcess & Result Explorer
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()

    # Left stage: Plaza grid (real 36x32 Mesh) -> BF Post Probe Grid (z=1.5 m)
    ppg = s4.comp("BF Post Probe Grid", 460.0, 120.0)
    m_plaza = s4.named_mesh("Plaza grid", plaza_mesh)
    p_pname = s4.compact_panel("pedestrian", width=82)
    p_flds = s4.panel("U\np", 0, 0, width=48, height=42, multiline=False)
    p_off = s4.compact_panel("1.5", width=44)
    s4.stack_inputs_aligned(ppg, [
        ("_geo", m_plaza),
        ("_name_", p_pname),
        ("_fields_", p_flds),
        ("_offset_", p_off),
    ], gap_x=50.0, min_gap_y=6.0)

    # Middle stage: BF Run PostProcess
    rpp = s4.comp("BF Run PostProcess", 0, 0)
    s4.align_right_of_port(rpp, ppg, src_out="probe_cloud", dst_port="samplers_", gap_x=220.0)
    s4.wire(ppg, rpp, "samplers_", "probe_cloud")

    cap_sol = s4.named_data("Wind Study Solution", "wind_study_solution")
    t_post = s4.toggle("Run Post", False, 0, 0)
    s4.align_left_of_port(cap_sol, rpp, "_case_dir", gap_x=50.0)
    s4.wire(cap_sol, rpp, "_case_dir")
    s4.align_left_of_port(t_post, rpp, "_run", gap_x=50.0)
    s4.wire(t_post, rpp, "_run")
    _shift_below_group([t_post], [cap_sol], clearance=20.0)

    ppg_right = float(_refresh_layout(ppg).Right)
    rpp_in_left = min(float(_refresh_layout(cap_sol).Left), float(_refresh_layout(t_post).Left))
    if rpp_in_left < ppg_right + 48.0:
        _shift_group([rpp, cap_sol, t_post], (ppg_right + 48.0) - rpp_in_left, 0.0)

    # Right stage: BF Load Probe Result + Field/Direction Value Lists + Nuanced Palette
    lpr = s4.comp("BF Load Probe Result", 0, 0)
    s4.align_right_of_port(lpr, rpp, src_out="result_json", dst_port="_probe_result", gap_x=320.0)
    s4.wire(rpp, lpr, "_probe_result", "result_json")

    vl_fld = s4.value_list(
        "Field",
        [("Uxy", '"Uxy"'), ("U", '"U"'), ("VAF", '"VAF"'), ("p", '"p"')],
        selected_idx=0,
    )
    vl_dir = s4.value_list(
        "Direction",
        [
            ("0 deg", "0"),
            ("45 deg", "45"),
            ("90 deg", "90"),
            ("135 deg", "135"),
            ("180 deg", "180"),
            ("225 deg", "225"),
            ("270 deg", "270"),
            ("315 deg", "315"),
            ("max", '"max"'),
            ("mean", '"mean"'),
            ("min", '"min"'),
            ("max_direction", '"max_direction"'),
        ],
        selected_idx=8,
    )
    p_vscale = s4.compact_panel("0.23", width=48)
    s4.stack_inputs_aligned(lpr, [
        ("_field_", vl_fld),
        ("vector_scale_", p_vscale),
        ("direction_", vl_dir),
    ], gap_x=54.0, min_gap_y=8.0)

    # Palette chain placed cleanly below rpp and wired to lpr.legend_par_
    lp = s4.comp("LB Legend Parameters", 0, 0)
    cr = s4.comp("LB Color Range", 0, 0)
    p_cidx = s4.compact_panel("1", width=40)
    s4.align_left_of_port(lp, lpr, "legend_par_", src_out="leg_par", gap_x=230.0)
    s4.align_left_of_port(cr, lp, "colors_", src_out="colors", gap_x=52.0)
    s4.align_left_of_port(p_cidx, cr, "_index_", gap_x=44.0)
    s4.wire(p_cidx, cr, "_index_")
    s4.wire(cr, lp, "colors_", "colors")
    s4.wire(lp, lpr, "legend_par_", "leg_par")

    palette_objs = [lp, cr, p_cidx]
    upper_left_mid = [ppg, m_plaza, p_pname, p_flds, p_off, rpp, cap_sol, t_post]
    _shift_below_group(palette_objs, upper_left_mid, clearance=42.0)

    # Guarantee right-column controls clear rpp and palette_objs
    rpp_right = float(_refresh_layout(rpp).Right)
    lpr_ctrl = [vl_fld, p_vscale, vl_dir]
    lpr_ctrl_left = min(float(_refresh_layout(o).Left) for o in lpr_ctrl)
    min_req_left = max(rpp_right, float(_refresh_layout(lp).Right)) + 52.0
    if lpr_ctrl_left < min_req_left:
        _shift_group([lpr] + lpr_ctrl, min_req_left - lpr_ctrl_left, 0.0)

    _assert_snippet_no_overlap(s4, "gh_snippet_04_probe_and_explore.png")
    outputs["gh_snippet_04_probe_and_explore.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_probe_and_explore.png", zoom=1.15, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: Annual Lawson / NEN 8100 Comfort & Stream Filter Preview
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    # Left stage: BF Lawson Wind Comfort (lawson_lddc / nen8100 + category/exceedance/exceed_15)
    law = s5.comp("BF Lawson Wind Comfort", 540.0, 140.0)
    cap_res = s5.named_data("result_json", "wind_results.json")
    cap_epw = s5.named_data("Site EPW", "Shanghai_Hongqiao.epw")
    vl_std = s5.value_list(
        "Standard",
        [("Lawson LDDC", '"lawson_lddc"'), ("NEN 8100", '"nen8100"')],
        selected_idx=0,
    )
    vl_met = s5.value_list(
        "Metric",
        [
            ("Category", '"category"'),
            ("Exceedance", '"exceedance"'),
            ("Safety (>15 m/s)", '"exceed_15"'),
        ],
        selected_idx=0,
    )
    s5.stack_inputs_aligned(law, [
        ("_probe_results", cap_res),
        ("_epw_file", cap_epw),
        ("_standard_", vl_std),
        ("metric_", vl_met),
    ], gap_x=54.0, min_gap_y=8.0)

    # Middle stage: Stream Filter (0: Sampled field / 1: Annual wind)
    sf = s5.stream_filter(0, 0, n_streams=2, nick="Display Switch")
    s5.align_right_of_port(sf, law, src_out="vis_set", dst_port="1", gap_x=230.0)
    s5.wire(law, sf, "1", "vis_set")

    vl_mode = s5.value_list(
        "Preview Layer",
        [("Sampled field", "0"), ("Annual wind", "1")],
        selected_idx=1,
    )
    cap_field = s5.named_data("Sampled Field Vis", "field_vis_set")
    s5.stack_inputs_aligned(sf, [
        ("G", vl_mode),
        ("0", cap_field),
    ], gap_x=52.0, min_gap_y=10.0)

    law_right = float(_refresh_layout(law).Right)
    sf_in_left = min(float(_refresh_layout(vl_mode).Left), float(_refresh_layout(cap_field).Left))
    if sf_in_left < law_right + 52.0:
        _shift_group([sf, vl_mode, cap_field], (law_right + 52.0) - sf_in_left, 0.0)

    # Right stage: LB Preview VisualizationSet
    pvs = s5.comp("LB Preview VisualizationSet", 0, 0)
    s5.align_right_of_port(pvs, sf, src_out="S", dst_port="_vis_set", gap_x=76.0)
    s5.wire(sf, pvs, "_vis_set", "S")

    _assert_snippet_no_overlap(s5, "gh_snippet_05_annual_lawson_preview.png")
    outputs["gh_snippet_05_annual_lawson_preview.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_annual_lawson_preview.png", zoom=1.25, solve=False
    )

    return outputs
