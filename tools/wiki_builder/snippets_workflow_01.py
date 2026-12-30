# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for workflow-01.

Targets ``examples/grasshopper/01_outdoor_wind_tunnel_and_lawson.gh`` (COST 732
outdoor wind tunnel around a 6x6x8 m urban building with level-2 snappyHexMesh
refinement, k-omega SST ABL flow, decoupled dual samplers, and Lawson LDDC
pedestrian wind comfort). Reuses ``capture_gh_snippets.SnippetBuilder`` so
every snippet has straight horizontal port-aligned wires, zero bounding-box or
Sunglasses overlaps, real geometry/data on typed inputs, and zero spurious
warning or error badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_workflow_01 import build_workflow_01_snippets
    build_workflow_01_snippets("wiki/assets/workflow-01-outdoor-wind-tunnel-lawson")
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


def _shift_below_group(lower_objs, upper_objs, clearance=36.0):
    """Push ``lower_objs`` downward as a unit if they encroach on ``upper_objs``."""
    _, _, _, upper_bottom = _group_bounds(upper_objs)
    _, lower_top, _, _ = _group_bounds(lower_objs)
    delta = (upper_bottom + float(clearance)) - lower_top
    if delta > 0.0:
        _shift_group(lower_objs, 0.0, delta)


def _make_pedestrian_rhino_mesh(x0=-12.0, x1=22.0, y0=-10.0, y1=10.0, nx=34, ny=20):
    """Create a real 34x20 Rhino Mesh at z=0 matching Pedestrian grid in the .gh."""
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


def build_workflow_01_snippets(output_dir):
    """Generate 5 port-aligned, zero-warning Grasshopper snippets for workflow-01."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    ped_mesh = _make_pedestrian_rhino_mesh()

    # ------------------------------------------------------------------
    # Snippet 1: Parametric 6x6x8 m Building & Level-2 Refinement Box
    # Pure native Rhino boxes -> BF Face + BF Refinement Region (solve=True)
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()

    # Upper lane: Building Center Box -> BF Face (urban_building, WallBC)
    f_bldg = s1.comp("BF Face", 1180.0, 100.0, nick="Building Face")
    p_bname = s1.compact_panel("urban_building", width=106)
    bc_wall = s1.comp("BF Boundary Condition", 0, 0, nick="Wall BC")

    s1.align_left_of_port(p_bname, f_bldg, "_name_", gap_x=52.0)
    s1.wire(p_bname, f_bldg, "_name_")
    s1.align_left_of_port(bc_wall, f_bldg, "_bc_", src_out="bc", gap_x=52.0)
    s1.wire(bc_wall, f_bldg, "_bc_", "bc")
    _shift_below_group([bc_wall], [p_bname], clearance=18.0)

    # Place Building Center Box strictly left of p_bname / bc_wall, aligned on _geo
    close_left = min(
        float(_refresh_layout(p_bname).Left),
        float(_refresh_layout(bc_wall).Left),
    )
    box_bldg = s1.comp("Center Box", 0, 0, nick="Building Box", preview=False)
    box_gap = (float(_refresh_layout(f_bldg).Left) - close_left) + 56.0
    s1.align_left_of_port(box_bldg, f_bldg, "_geo", src_out="B", gap_x=box_gap)
    s1.wire(box_bldg, f_bldg, "_geo", "B")

    # Shared base plane at z = BldgHalfZ (4.0 m) + sliders left of Building Box
    sl_bxy = s1.slider("BldgHalfXY (m)", 3.0, 1.0, 20.0, 1, 0, 0)
    sl_bz = s1.slider("BldgHalfZ (m)", 4.0, 1.0, 30.0, 1, 0, 0)
    s1.align_left_of_port(sl_bxy, box_bldg, "X", gap_x=52.0)
    s1.wire(sl_bxy, box_bldg, "X")
    s1.wire(sl_bxy, box_bldg, "Y")
    s1.align_left_of_port(sl_bz, box_bldg, "Z", gap_x=52.0)
    s1.wire(sl_bz, box_bldg, "Z")
    _shift_below_group([sl_bz], [sl_bxy], clearance=12.0)

    sl_left = min(float(_refresh_layout(sl_bxy).Left), float(_refresh_layout(sl_bz).Left))
    xy_base = s1.comp("XY Plane", 0, 0, nick="Center Plane", preview=False)
    xy_gap = (float(_refresh_layout(box_bldg).Left) - sl_left) + 52.0
    s1.align_left_of_port(xy_base, box_bldg, "B", src_out="P", gap_x=xy_gap)
    s1.wire(xy_base, box_bldg, "B", "P")

    pt_z = s1.comp("Construct Point", 0, 0, nick="Center Pt", preview=False)
    s1.align_left_of_port(pt_z, xy_base, "O", src_out="Pt", gap_x=48.0)
    s1.wire(pt_z, xy_base, "O", "Pt")
    p_bz_pt = s1.compact_panel("4.0", width=44)
    s1.align_left_of_port(p_bz_pt, pt_z, "Z", gap_x=40.0)
    s1.wire(p_bz_pt, pt_z, "Z")

    upper_s1 = list(s1.doc.Objects)

    # Lower lane: Refinement Center Box -> BF Refinement Region (level=2)
    ref_reg = s1.comp("BF Refinement Region", 1180.0, 520.0, nick="RefineRegion")
    sl_rlvl = s1.slider("RefineLevel", 2, 1, 4, 0, 0, 0)
    s1.align_left_of_port(sl_rlvl, ref_reg, "_level", gap_x=52.0)
    s1.wire(sl_rlvl, ref_reg, "_level")

    box_ref = s1.comp("Center Box", 0, 0, nick="Refine Box", preview=False)
    ref_box_gap = (float(_refresh_layout(ref_reg).Left) - float(_refresh_layout(sl_rlvl).Left)) + 56.0
    s1.align_left_of_port(box_ref, ref_reg, "_geo", src_out="B", gap_x=ref_box_gap)
    s1.wire(box_ref, ref_reg, "_geo", "B")

    sl_rxy = s1.slider("RefineHalf (m)", 8.0, 2.0, 40.0, 1, 0, 0)
    s1.align_left_of_port(sl_rxy, box_ref, "X", gap_x=52.0)
    s1.wire(sl_rxy, box_ref, "X")
    s1.wire(sl_rxy, box_ref, "Y")

    lower_s1 = [o for o in s1.doc.Objects if o not in upper_s1]
    _shift_below_group(lower_s1, upper_s1, clearance=36.0)

    # Connect shared XY Plane & BldgHalfZ to Refine Box
    s1.wire(xy_base, box_ref, "B", "P")
    s1.wire(sl_bz, box_ref, "Z")

    _assert_snippet_no_overlap(s1, "gh_snippet_01_building_and_refine.png")
    outputs["gh_snippet_01_building_and_refine.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_building_and_refine.png", zoom=1.30, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 2: Shared Wind Recipe, COST 732 Wind Tunnel & SnappyHexMesh
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()

    # Left stage: BF Turbulence Model + Wind controls -> BF Outdoor Wind Recipe
    rec = s2.comp("BF Outdoor Wind Recipe", 620.0, 120.0)
    sl_ws = s2.slider("WindSpeed (m/s)", 6.0, 1.0, 20.0, 1, 0, 0)
    p_dir = s2.compact_panel("270", width=48)
    turb = s2.comp("BF Turbulence Model", 0, 0)
    sl_end = s2.slider("EndTime", 200, 10, 2000, 0, 0, 0)

    s2.stack_inputs_aligned(rec, [
        ("_wind_speed_", sl_ws),
        ("_wind_dir_", p_dir),
        ("turbulence_", turb, "turbulence"),
        ("_end_time_", sl_end),
    ], gap_x=56.0, min_gap_y=10.0)

    # Middle stage: BF Wind Tunnel aligned to recipe -> wind_
    wt = s2.comp("BF Wind Tunnel", 0, 0)
    s2.align_right_of_port(wt, rec, src_out="recipe", dst_port="wind_", gap_x=240.0)
    s2.wire(rec, wt, "wind_", "recipe")

    cap_bldg = s2.named_data("Building Faces", "urban_building_faces")
    sl_cs = s2.slider("CellSize (m)", 2.0, 0.5, 10.0, 1, 0, 0)
    s2.align_left_of_port(cap_bldg, wt, "_faces", gap_x=54.0)
    s2.wire(cap_bldg, wt, "_faces")
    s2.align_left_of_port(sl_cs, wt, "_cell_size_", gap_x=54.0)
    s2.wire(sl_cs, wt, "_cell_size_")
    _shift_below_group([sl_cs], [cap_bldg], clearance=12.0)

    # Guarantee cap_bldg and sl_cs sit cleanly right of BF Outdoor Wind Recipe
    rec_right = float(_refresh_layout(rec).Right)
    min_left = min(float(_refresh_layout(cap_bldg).Left), float(_refresh_layout(sl_cs).Left))
    if min_left < rec_right + 48.0:
        _shift_group([wt, cap_bldg, sl_cs], (rec_right + 48.0) - min_left, 0.0)

    # Right stage: BF SnappyHexMesh Settings aligned to block_mesh
    shm = s2.comp("BF SnappyHexMesh Settings", 0, 0)
    s2.align_right_of_port(shm, wt, src_out="block_mesh", dst_port="block_mesh_", gap_x=78.0)
    s2.wire(wt, shm, "block_mesh_", "block_mesh")
    s2.wire(wt, shm, "loc_in_mesh_", "loc_in_mesh")

    _assert_snippet_no_overlap(s2, "gh_snippet_02_wind_tunnel_mesh.png")
    outputs["gh_snippet_02_wind_tunnel_mesh.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_wind_tunnel_mesh.png", zoom=1.28, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: Model Assembly, Wind Rose, Validation & Solver Launch
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()

    mdl = s3.comp("BF Model", 520.0, 260.0)
    s3.stack_inputs_aligned(mdl, [
        ("faces_", s3.named_data("Wind Tunnel Faces", "wt_faces")),
        ("refinements_", s3.named_data("RefineRegion", "refinement_box")),
        ("mesh_settings_", s3.named_data("SnappyHexMesh", "mesh_settings")),
        ("solver_settings_", s3.named_data("Solver Settings", "solver_settings")),
        ("_name_", s3.compact_panel("outdoor_wind_demo", width=128)),
    ], gap_x=54.0, min_gap_y=6.0)

    mdl_right = float(_refresh_layout(mdl).Right)
    col_x = mdl_right + 280.0

    # Row 1 (top): BF Wind Rose (model_, directions_="270", wind_)
    wr = s3.comp("BF Wind Rose", col_x, 60.0)
    p_wdir = s3.compact_panel("270", width=48)
    cap_rec = s3.named_data("Outdoor Recipe", "recipe")
    s3.wire(mdl, wr, "model_", "model")
    s3.stack_inputs_aligned(wr, [
        ("directions_", p_wdir),
        ("wind_", cap_rec),
    ], gap_x=48.0, min_gap_y=8.0)
    row1 = [wr, p_wdir, cap_rec]

    # Row 2: BF Visualize by BC + BF Validate Model
    viz = s3.comp("BF Visualize by BC", col_x, 260.0)
    s3.wire(mdl, viz, "_bf_objs", "model")
    val = s3.comp("BF Validate Model", col_x + 240.0, 260.0)
    t_val = s3.toggle("Validate?", True, 0, 0)
    s3.wire(mdl, val, "_model", "model")
    s3.align_left_of_port(t_val, val, "_validate", gap_x=46.0)
    s3.wire(t_val, val, "_validate")
    viz_right = float(_refresh_layout(viz).Right)
    tval_left = float(_refresh_layout(t_val).Left)
    if tval_left < viz_right + 40.0:
        _shift_group([val, t_val], (viz_right + 40.0) - tval_left, 0.0)
    row2 = [viz, val, t_val]
    _shift_below_group(row2, row1, clearance=36.0)

    # Row 3: BF Run Mesh (optional mesh check)
    rmesh = s3.comp("BF Run Mesh", col_x, 440.0)
    t_mesh = s3.toggle("Run Mesh?", False, 0, 0)
    s3.wire(mdl, rmesh, "_model", "model")
    s3.align_left_of_port(t_mesh, rmesh, "_write", gap_x=48.0)
    s3.wire(t_mesh, rmesh, "_write")
    s3.wire(t_mesh, rmesh, "run_")
    row3 = [rmesh, t_mesh]
    _shift_below_group(row3, row1 + row2, clearance=36.0)

    # Row 4: BF Run OpenFOAM (steady solve)
    roam = s3.comp("BF Run OpenFOAM", col_x, 620.0)
    t_study = s3.toggle("Run study", False, 0, 0)
    s3.wire(mdl, roam, "_model", "model")
    s3.align_left_of_port(t_study, roam, "_write", gap_x=48.0)
    s3.wire(t_study, roam, "_write")
    s3.wire(t_study, roam, "run_")
    row4 = [roam, t_study]
    _shift_below_group(row4, row1 + row2 + row3, clearance=36.0)

    # Ensure every right-side object clears BF Model with generous gutter
    right_objs = row1 + row2 + row3 + row4
    r_left, _, _, _ = _group_bounds(right_objs)
    if r_left < mdl_right + 56.0:
        _shift_group(right_objs, (mdl_right + 56.0) - r_left, 0.0)

    _assert_snippet_no_overlap(s3, "gh_snippet_03_model_validate_solve.png")
    outputs["gh_snippet_03_model_validate_solve.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_model_validate_solve.png", zoom=1.22, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Dual Decoupled Samplers (Probe Grid + Plane & Streamlines)
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()

    # Upper lane: Pedestrian grid (real Mesh) + PedestrianZ -> BF Post Probe Grid
    ppg = s4.comp("BF Post Probe Grid", 820.0, 90.0)
    m_ped = s4.named_mesh("Pedestrian grid", ped_mesh)
    sl_pedz = s4.slider("PedestrianZ (m)", 1.5, 0.5, 10.0, 1, 0, 0)
    s4.stack_inputs_aligned(ppg, [
        ("_geo", m_ped),
        ("_offset_", sl_pedz),
    ], gap_x=52.0, min_gap_y=12.0)
    upper_s4 = [ppg, m_ped, sl_pedz]

    # Lower lane: BF Cutting Plane (plane_and_streamlines, z=1.5, 17 seeds)
    cp = s4.comp("BF Cutting Plane", 820.0, 340.0)
    p_kind = s4.compact_panel("plane_and_streamlines", width=150)
    p_cname = s4.compact_panel("cutting_plane", width=98)
    s4.stack_inputs_aligned(cp, [
        ("_kind_", p_kind),
        ("_name_", p_cname),
    ], gap_x=52.0, min_gap_y=4.0)

    cp_close_left = min(float(_refresh_layout(p_kind).Left), float(_refresh_layout(p_cname).Left))
    pt_gap = (float(_refresh_layout(cp).Left) - cp_close_left) + 52.0

    pt_orig = s4.comp("Construct Point", 0, 0, nick="Slice Origin", preview=False)
    pt_seeds = s4.comp("Construct Point", 0, 0, nick="Seeds", preview=False)
    s4.align_left_of_port(pt_orig, cp, "_origin_", src_out="Pt", gap_x=pt_gap)
    s4.wire(pt_orig, cp, "_origin_", "Pt")
    s4.align_left_of_port(pt_seeds, cp, "seed_points_", src_out="Pt", gap_x=pt_gap)
    s4.wire(pt_seeds, cp, "seed_points_", "Pt")

    p_oz = s4.compact_panel("1.5", width=42)
    s4.align_left_of_port(p_oz, pt_orig, "Z", gap_x=46.0)
    s4.wire(p_oz, pt_orig, "Z")

    p_sx = s4.compact_panel("-9", width=42)
    p_sy = s4.panel("\n".join(str(v) for v in range(-8, 9)), 0, 0, nick="Seed Y (17)", width=74, height=86, multiline=False)
    p_sz = s4.compact_panel("1.5", width=42)
    s4.stack_inputs_aligned(pt_seeds, [
        ("X", p_sx),
        ("Y", p_sy),
        ("Z", p_sz),
    ], gap_x=46.0, min_gap_y=4.0)

    # Guarantee Seeds sub-group never overlaps Slice Origin sub-group
    _shift_below_group([pt_seeds, p_sx, p_sy, p_sz], [pt_orig, p_oz], clearance=24.0)

    lower_s4 = [o for o in s4.doc.Objects if o not in upper_s4]
    _shift_below_group(lower_s4, upper_s4, clearance=42.0)

    # Merge + BF Run PostProcess on the right
    mid_y4 = 0.5 * (float(_refresh_layout(ppg).Top) + float(_refresh_layout(cp).Bottom))
    m_samp = s4.merge_comp(float(_refresh_layout(ppg).Right) + 95.0, mid_y4 - 30.0, 2, nick="Samplers")
    s4.wire(ppg, m_samp, 0, "probe_cloud")
    s4.wire(cp, m_samp, 1, "sampler")

    rpp = s4.comp("BF Run PostProcess", 0, 0)
    s4.align_right_of_port(rpp, m_samp, src_out="R", dst_port="samplers_", gap_x=185.0)
    s4.wire(m_samp, rpp, "samplers_", "R")

    cap_sol = s4.named_data("solution", "bf_solution")
    t_post = s4.toggle("Run study", False, 0, 0)
    s4.align_left_of_port(cap_sol, rpp, "_case_dir", gap_x=50.0)
    s4.wire(cap_sol, rpp, "_case_dir")
    s4.align_left_of_port(t_post, rpp, "_run", gap_x=50.0)
    s4.wire(t_post, rpp, "_run")
    _shift_below_group([t_post], [cap_sol], clearance=18.0)

    ms_right = float(_refresh_layout(m_samp).Right)
    rpp_in_left = min(float(_refresh_layout(cap_sol).Left), float(_refresh_layout(t_post).Left))
    if rpp_in_left < ms_right + 40.0:
        _shift_group([rpp, cap_sol, t_post], (ms_right + 40.0) - rpp_in_left, 0.0)

    _assert_snippet_no_overlap(s4, "gh_snippet_04_dual_samplers.png")
    outputs["gh_snippet_04_dual_samplers.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_dual_samplers.png", zoom=1.22, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: Interactive Exploration, Lawson Comfort & Ladybug Preview
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    # Upper stage: BF Load Probe Result -> LB Preview VisualizationSet
    lpr = s5.comp("BF Load Probe Result", 980.0, 120.0)
    cap_json = s5.named_data("result_json", "bf_postprocess_result.json")
    vl_field = s5.value_list(
        "Field",
        [
            ("Wind speed (m/s)", '"U"'),
            ("Horizontal (m/s)", '"Uxy"'),
            ("Kinematic pressure", '"p"'),
            ("Velocity factor", '"VAF"'),
        ],
        selected_idx=1,
    )
    vl_samp = s5.value_list(
        "Sample",
        [
            ("Probes", '"probe_grid"'),
            ("Section", '"cutting_plane"'),
            ("Streamlines", '"cutting_plane_lines"'),
        ],
        selected_idx=0,
    )
    p_arr = s5.compact_panel("0.2", width=44)
    sl_ref = s5.slider("WindSpeed (m/s)", 6.0, 1.0, 20.0, 1, 0, 0)

    # Stack compact close-column controls cleanly left of BF Load Probe Result
    s5.stack_inputs_aligned(lpr, [
        ("_probe_result", cap_json),
        ("_field_", vl_field),
        ("result_name_", vl_samp),
        ("vector_scale_", p_arr),
        ("ref_speed_", sl_ref),
    ], gap_x=56.0, min_gap_y=8.0)

    # Place tall LB Legend Parameters + LB Color Range + Colors strictly left of close column
    close_col_left = min(
        float(_refresh_layout(o).Left)
        for o in (cap_json, vl_field, vl_samp, p_arr, sl_ref)
    )
    lp = s5.comp("LB Legend Parameters", 0, 0)
    lp_gap = (float(_refresh_layout(lpr).Left) - close_col_left) + 56.0
    s5.align_left_of_port(lp, lpr, "legend_par_", src_out="leg_par", gap_x=lp_gap)
    s5.wire(lp, lpr, "legend_par_", "leg_par")

    cr = s5.comp("LB Color Range", 0, 0)
    s5.align_left_of_port(cr, lp, "colors_", src_out="colors", gap_x=52.0)
    s5.wire(cr, lp, "colors_", "colors")
    vl_col = s5.value_list(
        "Colors",
        [
            ("Ladybug", "0"),
            ("Nuanced", "1"),
            ("Thermal", "8"),
            ("Viridis", "28"),
            ("Cividis", "27"),
        ],
        selected_idx=1,
    )
    s5.align_left_of_port(vl_col, cr, "_index_", gap_x=46.0)
    s5.wire(vl_col, cr, "_index_")

    # LB Preview VisualizationSet + LB Legend 2D Parameters on the right
    pvs = s5.comp("LB Preview VisualizationSet", 0, 0)
    s5.align_right_of_port(pvs, lpr, src_out="vis_set", dst_port="_vis_set", gap_x=220.0)
    s5.wire(lpr, pvs, "_vis_set", "vis_set")
    s5.wire(lpr, pvs, "_vis_set", "context")

    lp2d = s5.comp("LB Legend 2D Parameters", 0, 0)
    s5.align_left_of_port(lp2d, pvs, "leg_par2d_", src_out="leg_par2d", gap_x=48.0)
    s5.wire(lp2d, pvs, "leg_par2d_", "leg_par2d")
    lpr_right = float(_refresh_layout(lpr).Right)
    lp2d_left = float(_refresh_layout(lp2d).Left)
    if lp2d_left < lpr_right + 44.0:
        _shift_group([pvs, lp2d], (lpr_right + 44.0) - lp2d_left, 0.0)

    upper_s5 = list(s5.doc.Objects)

    # Lower stage: BF Lawson Wind Comfort cleanly below upper_s5
    law = s5.comp("BF Lawson Wind Comfort", float(_refresh_layout(pvs).Left), 540.0)
    cap_dirs = s5.named_data("WindRose directions", "270")
    cap_epw = s5.named_data("Site EPW", "site_weather.epw")

    s5.wire(lpr, law, "_probe_results", "result")
    s5.stack_inputs_aligned(law, [
        ("_directions", cap_dirs),
        ("_epw_file", cap_epw),
    ], gap_x=54.0, min_gap_y=8.0)
    s5.wire(sl_ref, law, "_u_ref_")

    lower_s5 = [o for o in s5.doc.Objects if o not in upper_s5]
    _shift_below_group(lower_s5, upper_s5, clearance=44.0)

    _assert_snippet_no_overlap(s5, "gh_snippet_05_lawson_and_preview.png")
    outputs["gh_snippet_05_lawson_and_preview.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_lawson_and_preview.png", zoom=1.22, solve=False
    )

    return outputs
