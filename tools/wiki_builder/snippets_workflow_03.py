# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for workflow-03.

Targets ``examples/grasshopper/03_outdoor_umcf_microclimate_and_radiance.gh``:
closed-loop Honeybee Radiance (``HB Annual Irradiance`` on 6 site/pavilion
sensor grids) -> ``BF Apply HB Radiance`` -> COST 732 summer ABL wind tunnel +
UMCF ``simpleGrass`` / ``simplifiedVegetation`` + ``urbanMicroclimate`` solver +
``LB Outdoor Solar MRT`` -> ``BF Spatial UTCI`` + Ladybug visualization.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_workflow_03 import build_workflow_03_snippets
    build_workflow_03_snippets("wiki/assets/workflow-03-outdoor-umcf-hb-radiance")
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


def _shift_below(lower_objs, upper_objs, clearance=34.0):
    _, _, _, u_bot = _group_bounds(upper_objs)
    _, l_top, _, _ = _group_bounds(lower_objs)
    if l_top < u_bot + clearance:
        _shift_group(lower_objs, 0.0, (u_bot + clearance) - l_top)


def _shift_right_of(right_objs, left_objs, clearance=52.0):
    _, _, l_right, _ = _group_bounds(left_objs)
    r_left, _, _, _ = _group_bounds(right_objs)
    if r_left < l_right + clearance:
        _shift_group(right_objs, (l_right + clearance) - r_left, 0.0)


def _make_pedestrian_mesh(nx=48, ny=32):
    mesh = rg.Mesh()
    for j in range(ny + 1):
        y = -10.0 + 20.0 * float(j) / float(ny)
        for i in range(nx + 1):
            x = -10.0 + 30.0 * float(i) / float(nx)
            mesh.Vertices.Add(x, y, 0.0)
    stride = nx + 1
    for j in range(ny):
        for i in range(nx):
            a = j * stride + i
            mesh.Faces.AddFace(a, a + 1, a + stride + 1, a + stride)
    mesh.Normals.ComputeNormals()
    mesh.Compact()
    return mesh


def _named_brep(builder, nick, brep):
    p = bne.gh.Kernel.Parameters.Param_Brep()
    p.NickName = nick
    p.IconDisplayMode = bne.gh.Kernel.GH_IconDisplayMode.name
    p.SetPersistentData(bne.gh.Kernel.Types.GH_Brep(brep))
    p.Hidden = True
    return builder._track(p, 0, 0)


def build_workflow_03_snippets(output_dir):
    """Generate 5 port-aligned, zero-warning Grasshopper snippets for workflow-03."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    ped_mesh = _make_pedestrian_mesh()
    pav_brep = rg.Brep.CreateFromCornerPoints(rg.Point3d(-2, -2, 3), rg.Point3d(2, -2, 3), rg.Point3d(2, 2, 3), rg.Point3d(-2, 2, 3), 0.001)

    # ------------------------------------------------------------------
    # Snippet 1: HB-Radiance Site Model, Sensor Grids & HB Annual Irradiance
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()

    hb_mdl = s1.comp("HB Model", 320.0, 90.0, nick="HB Site Model", preview=False)
    cap_hbf = s1.named_data("6 HB Faces (ground + pavilion)", "hb_faces")
    p_hnm = s1.compact_panel("outdoor_umcf_rad", width=116, height=17)
    s1.stack_inputs_aligned(hb_mdl, [
        ("faces_", cap_hbf),
        ("_name_", p_hnm),
    ], gap_x=44.0, min_gap_y=8.0)
    g_hm = [hb_mdl, cap_hbf, p_hnm]

    sg_g = s1.comp("HB Sensor Grid from Faces", 320.0, 290.0, nick="Ground / Pavilion Grids", preview=False)
    cap_sg = s1.named_data("HB Faces (grafted)", "hb_faces_g")
    p_gs = s1.compact_panel("2.0 / 1.0", width=66, height=17)
    p_off = s1.compact_panel("0.1 / 0.05", width=70, height=17)
    p_ft = s1.compact_panel("All", width=40, height=17)
    s1.stack_inputs_aligned(sg_g, [
        ("_hb_objs", cap_sg),
        ("_grid_size", p_gs),
        ("_offset_", p_off),
        ("_face_type_", p_ft),
    ], gap_x=44.0, min_gap_y=5.0)
    g_sg = [sg_g, cap_sg, p_gs, p_off, p_ft]
    _shift_below(g_sg, g_hm, clearance=32.0)

    assign_g = s1.comp("HB Assign Grids and Views", 0, 0, nick="Assign Grids", preview=False)
    s1.align_right_of_port(assign_g, hb_mdl, src_out="model", dst_port="_model", gap_x=90.0)
    s1.wire(hb_mdl, assign_g, "_model", "model")
    s1.wire(sg_g, assign_g, "grids_", "grid")

    # Lower lane: LB Analysis Period (Jul 21, 12-14) -> HB Wea From EPW
    ap_rad = s1.comp("LB Analysis Period", 320.0, 560.0, nick="Jul 21 Noon")
    p_m1 = s1.compact_panel("7", width=34, height=17)
    p_d1 = s1.compact_panel("21", width=34, height=17)
    p_h1 = s1.compact_panel("12", width=34, height=17)
    p_h2 = s1.compact_panel("14", width=34, height=17)
    s1.stack_inputs_aligned(ap_rad, [
        ("_start_month_", p_m1),
        ("_start_day_", p_d1),
        ("_start_hour_", p_h1),
        ("_end_hour_", p_h2),
    ], gap_x=40.0, min_gap_y=4.0)
    g_ap = [ap_rad, p_m1, p_d1, p_h1, p_h2]
    _shift_below(g_ap, g_sg, clearance=32.0)

    wea_c = s1.comp("HB Wea From EPW", 0, 0, nick="Summer Wea")
    s1.align_right_of_port(wea_c, ap_rad, src_out="hoys", dst_port="hoys_", gap_x=140.0)
    s1.wire(ap_rad, wea_c, "hoys_", "hoys")
    p_epw = s1.compact_panel("Beijing_TMYx.epw", width=116, height=17)
    s1.align_left_of_port(p_epw, wea_c, "_epw_file", gap_x=40.0)
    s1.wire(p_epw, wea_c, "_epw_file")
    _shift_right_of([wea_c, p_epw], g_ap, clearance=44.0)

    rad = s1.comp("HB Annual Irradiance", 0, 0, nick="Run Radiance")
    s1.align_right_of_port(rad, assign_g, src_out="model", dst_port="_model", gap_x=250.0)
    s1.wire(assign_g, rad, "_model", "model")
    s1.wire(wea_c, rad, "_wea", "wea")
    t_vis = s1.toggle("Solar (False)", False, 0, 0)
    p_rpar = s1.compact_panel("-ab 2 -ad 1024 -lw 0.001", width=184, height=17)
    t_rrad = s1.toggle("Run Radiance", False, 0, 0)
    s1.stack_inputs_aligned(rad, [
        ("visible_", t_vis),
        ("radiance_par_", p_rpar),
        ("_run", t_rrad),
    ], gap_x=44.0, min_gap_y=8.0)
    _shift_right_of([rad, t_vis, p_rpar, t_rrad], [assign_g, wea_c], clearance=60.0)

    _assert_snippet_no_overlap(s1, "gh_snippet_01_hb_radiance_sim.png")
    outputs["gh_snippet_01_hb_radiance_sim.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_hb_radiance_sim.png", zoom=1.15, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 2: 5 Pavilion BF Faces + Summer BF ABL Inlet -> BF Wind Tunnel -> BF Model
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()

    bf_f = s2.comp("BF Face", 320.0, 90.0, nick="Pavilion Faces (5)")
    cap_ps = _named_brep(s2, "5 Pavilion Surfaces", pav_brep)
    p_pnm = s2.panel("pavilion_roof\npavilion_south\npavilion_north\npavilion_west\npavilion_east", 0, 0, width=148, height=122)
    p_rmin = s2.compact_panel("1", width=34, height=17)
    p_rmax = s2.compact_panel("2", width=34, height=17)
    s2.stack_inputs_aligned(bf_f, [
        ("_geo", cap_ps),
        ("_name_", p_pnm),
        ("_refine_min_", p_rmin),
        ("_refine_max_", p_rmax),
    ], gap_x=42.0, min_gap_y=6.0)
    g_bf = [bf_f, cap_ps, p_pnm, p_rmin, p_rmax]

    abl = s2.comp("BF ABL Inlet", 320.0, 380.0, nick="Summer ABL")
    sl_u = s2.slider("Uref (m/s)", 4.0, 1.0, 10.0, 1, 0, 0)
    p_dir = s2.compact_panel("270", width=44, height=17)
    p_z0 = s2.compact_panel("0.1", width=40, height=17)
    p_tc = s2.compact_panel("30.0", width=44, height=17)
    p_hum = s2.compact_panel("0.015", width=50, height=17)
    s2.stack_inputs_aligned(abl, [
        ("_wind_speed_", sl_u),
        ("_wind_dir_", p_dir),
        ("_z0_", p_z0),
        ("_temp_c_", p_tc),
        ("_humidity_", p_hum),
    ], gap_x=44.0, min_gap_y=5.0)
    g_abl = [abl, sl_u, p_dir, p_z0, p_tc, p_hum]
    _shift_below(g_abl, g_bf, clearance=32.0)

    wt = s2.comp("BF Wind Tunnel", 0, 0, nick="Wind Tunnel")
    s2.align_right_of_port(wt, bf_f, src_out="faces", dst_port="_faces", gap_x=175.0)
    s2.wire(bf_f, wt, "_faces", "faces")
    s2.wire(abl, wt, "wind_", "bc")
    sl_cs = s2.slider("CellSize (m)", 1.5, 0.8, 3.0, 1, 0, 0)
    s2.align_left_of_port(sl_cs, wt, "_cell_size_", gap_x=44.0)
    s2.wire(sl_cs, wt, "_cell_size_")
    _shift_right_of([wt, sl_cs], g_bf + g_abl, clearance=48.0)

    shm = s2.comp("BF SnappyHexMesh Settings", 0, 0, nick="SnappyHexMesh")
    s2.align_right_of_port(shm, wt, src_out="block_mesh", dst_port="block_mesh_", gap_x=86.0)
    s2.wire(wt, shm, "block_mesh_", "block_mesh")
    s2.wire(wt, shm, "loc_in_mesh_", "loc_in_mesh")

    mdl = s2.comp("BF Model", 0, 0, nick="UMCF Base Model")
    s2.align_right_of_port(mdl, shm, src_out="mesh_settings", dst_port="mesh_settings_", gap_x=185.0)
    s2.wire(wt, mdl, "faces_", "faces")
    s2.wire(shm, mdl, "mesh_settings_", "mesh_settings")
    p_st = s2.compact_panel("umcf", width=48, height=17)
    p_mn = s2.compact_panel("outdoor_umcf_hb_radiance", width=164, height=17)
    s2.stack_inputs_aligned(mdl, [
        ("_study_type_", p_st),
        ("_name_", p_mn),
    ], gap_x=42.0, min_gap_y=6.0)
    _shift_right_of([mdl, p_st, p_mn], [shm], clearance=44.0)

    _assert_snippet_no_overlap(s2, "gh_snippet_02_abl_wind_tunnel.png")
    outputs["gh_snippet_02_abl_wind_tunnel.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_abl_wind_tunnel.png", zoom=1.14, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: UMCF Grass + Vegetation -> BF UMCF Properties -> BF Apply HB Radiance
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()

    sp_g = s3.comp("BF UMCF Surface Props", 300.0, 90.0, nick="Grass Ground")
    p_gp = s3.compact_panel("ground", width=58, height=17)
    p_glc = s3.compact_panel("grass", width=52, height=17)
    p_gh = s3.compact_panel("0.1", width=40, height=17)
    p_glai = s3.compact_panel("2.0", width=40, height=17)
    p_gm = s3.compact_panel("0.5", width=40, height=17)
    s3.stack_inputs_aligned(sp_g, [
        ("_patches", p_gp),
        ("_land_cover_", p_glc),
        ("_grass_height_", p_gh),
        ("_lai_", p_glai),
        ("_moisture_", p_gm),
    ], gap_x=42.0, min_gap_y=4.0)
    g_sp = [sp_g, p_gp, p_glc, p_gh, p_glai, p_gm]

    veg = s3.comp("BF UMCF Vegetation", 300.0, 380.0, nick="Canopy Veg")
    p_vp = s3.compact_panel("ground", width=58, height=17)
    p_vh = s3.compact_panel("6.0", width=40, height=17)
    p_vlai = s3.compact_panel("3.0", width=40, height=17)
    p_vcd = s3.compact_panel("0.2", width=40, height=17)
    p_vm = s3.compact_panel("0.8", width=40, height=17)
    s3.stack_inputs_aligned(veg, [
        ("_patches_", p_vp),
        ("_height_", p_vh),
        ("_lai_", p_vlai),
        ("_cd_", p_vcd),
        ("_moisture_", p_vm),
    ], gap_x=42.0, min_gap_y=4.0)
    g_vg = [veg, p_vp, p_vh, p_vlai, p_vcd, p_vm]
    _shift_below(g_vg, g_sp, clearance=32.0)

    m_f = s3.merge_comp(0, 0, 2, nick="UMCF Features")
    s3.align_right_of_port(m_f, sp_g, src_out="feature", dst_port="D1", gap_x=78.0, y_offset=90.0)
    s3.wire(sp_g, m_f, 0, "feature")
    s3.wire(veg, m_f, 1, "feature")

    umcf_p = s3.comp("BF UMCF Properties", 0, 0, nick="UMCF Props")
    s3.align_right_of_port(umcf_p, m_f, src_out="R", dst_port="features_", gap_x=185.0)
    s3.wire(m_f, umcf_p, "features_", "R")
    cap_bm = s3.named_data("UMCF Base Model", "base_mdl")
    p_ih = s3.compact_panel("0.015", width=50, height=17)
    p_rt = s3.compact_panel("30.0", width=44, height=17)
    sl_et = s3.slider("EndTime", 150, 20, 500, 0, 0, 0)
    p_np = s3.compact_panel("1", width=36, height=17)
    s3.stack_inputs_aligned(umcf_p, [
        ("_model", cap_bm),
        ("_init_humidity_", p_ih),
        ("_ref_temp_c_", p_rt),
        ("_end_time_", sl_et),
        ("_n_procs_", p_np),
    ], gap_x=44.0, min_gap_y=6.0)
    _shift_right_of([umcf_p, cap_bm, p_ih, p_rt, sl_et, p_np], [m_f], clearance=46.0)

    rad_c = s3.comp("BF Apply HB Radiance", 0, 0, nick="Apply Radiance")
    s3.align_right_of_port(rad_c, umcf_p, src_out="model", dst_port="_model", gap_x=195.0)
    s3.wire(umcf_p, rad_c, "_model", "model")
    cap_ill = s3.named_data("Radiance .ill (6)", "ill_files")
    p_ptc = s3.panel("ground\npavilion_roof\npavilion_south\npavilion_north\npavilion_west\npavilion_east", 0, 0, width=148, height=140)
    p_hidx = s3.compact_panel("1", width=36, height=17)
    t_au = s3.toggle("Apply UMCF Solar", True, 0, 0)
    s3.stack_inputs_aligned(rad_c, [
        ("_res_file", cap_ill),
        ("_patches_", p_ptc),
        ("_hoy_", p_hidx),
        ("_apply_umcf_", t_au),
    ], gap_x=44.0, min_gap_y=6.0)
    _shift_right_of([rad_c, cap_ill, p_ptc, p_hidx, t_au], [umcf_p], clearance=48.0)

    _assert_snippet_no_overlap(s3, "gh_snippet_03_umcf_and_radiance.png")
    outputs["gh_snippet_03_umcf_and_radiance.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_umcf_and_radiance.png", zoom=1.12, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Validate, Run UMCF, Check Mesh & Pedestrian Probe Grid
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()

    cap_um = s4.named_data("Coupled UMCF Model", "umcf_mdl", 100.0, 180.0)
    val = s4.comp("BF Validate Model", 360.0, 70.0, nick="Validate")
    s4.wire(cap_um, val, "_model")
    t_val = s4.toggle("Validate", True, 0, 0)
    s4.align_left_of_port(t_val, val, "_validate", gap_x=42.0)
    s4.wire(t_val, val, "_validate")
    g_val = [val, t_val]

    run_u = s4.comp("BF Run UMCF", 360.0, 250.0, nick="Run UMCF")
    s4.wire(cap_um, run_u, "_model")
    t_wr = s4.toggle("Write Case", False, 0, 0)
    t_rn = s4.toggle("Run UMCF", False, 0, 0)
    s4.stack_inputs_aligned(run_u, [
        ("_write", t_wr),
        ("run_", t_rn),
    ], gap_x=42.0, min_gap_y=6.0)
    g_ru = [run_u, t_wr, t_rn]
    _shift_below(g_ru, g_val, clearance=32.0)
    _shift_right_of(g_val + g_ru, [cap_um], clearance=52.0)

    chk = s4.comp("BF Check Mesh", 0, 0, nick="Check Mesh")
    s4.align_right_of_port(chk, run_u, src_out="case_dir", dst_port="_case_dir", gap_x=150.0, y_offset=-120.0)
    s4.wire(run_u, chk, "_case_dir", "case_dir")
    t_chk = s4.toggle("Check Mesh", False, 0, 0)
    s4.align_left_of_port(t_chk, chk, "_run", gap_x=40.0)
    s4.wire(t_chk, chk, "_run")
    g_chk = [chk, t_chk]
    _shift_right_of(g_chk, g_val + g_ru, clearance=48.0)

    ppg = s4.comp("BF Post Probe Grid", 0, 0, nick="Pedestrian Grid")
    m_ped = s4.named_mesh("Pedestrian Mesh (48x32)", ped_mesh)
    p_pn = s4.compact_panel("pedestrian_xy", width=96, height=17)
    p_pf = s4.panel("U\nT\nw", 0, 0, width=84, height=84)
    sl_h = s4.slider("Height (m)", 1.5, 0.5, 6.0, 1, 0, 0)
    s4.stack_inputs_aligned(ppg, [
        ("_geo", m_ped),
        ("_name_", p_pn),
        ("_fields_", p_pf),
        ("_offset_", sl_h),
    ], gap_x=42.0, min_gap_y=6.0)
    g_ppg = [ppg, m_ped, p_pn, p_pf, sl_h]
    _shift_right_of(g_ppg, g_ru, clearance=60.0)
    _shift_below(g_ppg, g_chk, clearance=40.0)

    rpp = s4.comp("BF Run PostProcess", 0, 0, nick="Run PostProcess")
    s4.align_right_of_port(rpp, ppg, src_out="probe_cloud", dst_port="samplers_", gap_x=140.0)
    s4.wire(run_u, rpp, "_case_dir", "solution")
    s4.wire(ppg, rpp, "samplers_", "probe_cloud")
    t_pp = s4.toggle("Run Post", False, 0, 0)
    s4.align_left_of_port(t_pp, rpp, "_run", gap_x=42.0)
    s4.wire(t_pp, rpp, "_run")
    _shift_right_of([rpp, t_pp], g_ppg + g_chk, clearance=46.0)

    _assert_snippet_no_overlap(s4, "gh_snippet_04_validate_solve_probe.png")
    outputs["gh_snippet_04_validate_solve_probe.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_validate_solve_probe.png", zoom=1.18, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: LB Outdoor Solar MRT -> BF Spatial UTCI + Load Probe -> LB Preview
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    # Upper lane: BF Load Probe Result
    lpr = s5.comp("BF Load Probe Result", 540.0, 80.0, nick="Load Probe")
    cap_rj = s5.named_data("result_json", "probe_json")
    vl_f = s5.value_list("UMCF Field", [("Horizontal Wind (Uxy)", '"Uxy"'), ("Air Temp (C)", '"T_C"'), ("Humidity (w)", '"w"')], 0)
    p_vs = s5.compact_panel("0.14", width=44, height=17)
    s5.stack_inputs_aligned(lpr, [
        ("_probe_result", cap_rj),
        ("_field_", vl_f),
        ("vector_scale_", p_vs),
    ], gap_x=48.0, min_gap_y=6.0)
    top_s5 = [lpr, cap_rj, vl_f, p_vs]

    # Lower lane: LB Import EPW -> LB Outdoor Solar MRT -> LB Deconstruct Data -> List Item -> BF Spatial UTCI
    imp_e = s5.comp("LB Import EPW", 120.0, 360.0, nick="Import EPW")
    p_e5 = s5.compact_panel("Beijing_TMYx.epw", width=116, height=17)
    s5.align_left_of_port(p_e5, imp_e, "_epw_file", gap_x=38.0)
    s5.wire(p_e5, imp_e, "_epw_file")

    smrt = s5.comp("LB Outdoor Solar MRT", 0, 0, nick="Outdoor Solar MRT")
    s5.align_right_of_port(smrt, imp_e, src_out="location", dst_port="_location", gap_x=96.0)
    s5.wire(imp_e, smrt, "_location", "location")
    s5.wire(imp_e, smrt, "_surface_temp", "dry_bulb_temperature")
    s5.wire(imp_e, smrt, "_dir_norm_rad", "direct_normal_rad")
    s5.wire(imp_e, smrt, "_diff_horiz_rad", "diffuse_horizontal_rad")
    s5.wire(imp_e, smrt, "_horiz_infrared", "horizontal_infrared_rad")
    t_mrt = s5.toggle("Calc MRT", True, 0, 0)
    s5.align_left_of_port(t_mrt, smrt, "_run", gap_x=40.0)
    s5.wire(t_mrt, smrt, "_run")
    _shift_right_of([smrt, t_mrt], [imp_e, p_e5], clearance=48.0)

    dec_m = s5.comp("LB Deconstruct Data", 0, 0, nick="MRT Values")
    s5.align_right_of_port(dec_m, smrt, src_out="mrt", dst_port="_data", gap_x=64.0)
    s5.wire(smrt, dec_m, "_data", "mrt")

    utci = s5.comp("BF Spatial UTCI", 0, 0, nick="Spatial UTCI")
    s5.align_right_of_port(utci, dec_m, src_out="values", dst_port="_mrt_c_", gap_x=120.0)
    s5.wire(lpr, utci, "_probe_result", "result")
    s5.wire(dec_m, utci, "_mrt_c_", "values")
    p_wf = s5.compact_panel("1.5", width=40, height=17)
    s5.align_left_of_port(p_wf, utci, "_wind_factor_", gap_x=40.0)
    s5.wire(p_wf, utci, "_wind_factor_")
    _shift_right_of([utci, p_wf], [dec_m], clearance=46.0)

    bot_s5 = [imp_e, p_e5, smrt, t_mrt, dec_m, utci, p_wf]
    _shift_below(bot_s5, top_s5, clearance=40.0)

    sf = s5.stream_filter(0, 0, n_streams=3, nick="Layer")
    s5.align_right_of_port(sf, lpr, src_out="vis_set", dst_port="1", gap_x=220.0)
    vl_l = s5.value_list("Preview Layer", [("0: Model BCs", "0"), ("1: UMCF Field", "1"), ("2: Spatial UTCI", "2")], 2)
    cap_bc = s5.named_data("Model BCs", "viz_bc")
    s5.stack_inputs_aligned(sf, [
        ("G", vl_l),
        ("0", cap_bc),
    ], gap_x=42.0, min_gap_y=6.0)
    s5.wire(lpr, sf, "1", "vis_set")
    s5.wire(utci, sf, "2", "vis_set")
    _shift_right_of([sf, vl_l, cap_bc], top_s5 + bot_s5, clearance=52.0)

    pvs = s5.comp("LB Preview VisualizationSet", 0, 0)
    s5.align_right_of_port(pvs, sf, src_out="S", dst_port="_vis_set", gap_x=150.0)
    s5.wire(sf, pvs, "_vis_set", "S")
    vl_m = s5.value_list("UTCI Metric", [("UTCI (C)", '"Universal Thermal Climate Index"'), ("RH (%)", '"Relative Humidity"')], 0)
    s5.align_left_of_port(vl_m, pvs, "data_set_", gap_x=42.0)
    s5.wire(vl_m, pvs, "data_set_")
    _shift_right_of([pvs, vl_m], [sf, vl_l, cap_bc], clearance=46.0)

    _assert_snippet_no_overlap(s5, "gh_snippet_05_solar_mrt_utci_preview.png")
    outputs["gh_snippet_05_solar_mrt_utci_preview.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_solar_mrt_utci_preview.png", zoom=1.14, solve=False
    )

    return outputs
