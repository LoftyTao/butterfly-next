# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for workflow-02.

Targets ``examples/grasshopper/02_indoor_carbonfly_co2_and_hb_energy.gh``:
closed-loop Honeybee Energy (OpenStudio/EnergyPlus) summer thermal coupling +
ceiling mechanical supply/return diffusers + ``BF Carbonfly Manikin`` seated
occupant + OpenFOAM v13 ``multicomponentFluid`` with P1 radiation + decoupled
vertical/breathing-zone sampling + EN 16798-1 IAQ and Gagge two-node comfort.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_workflow_02 import build_workflow_02_snippets
    build_workflow_02_snippets("wiki/assets/workflow-02-indoor-carbonfly-hb-energy")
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


def _shift_right_of(right_objs, left_objs, clearance=54.0):
    _, _, l_right, _ = _group_bounds(left_objs)
    r_left, _, _, _ = _group_bounds(right_objs)
    if r_left < l_right + clearance:
        _shift_group(right_objs, (l_right + clearance) - r_left, 0.0)


def _make_slice_mesh(nu=40, nv=30):
    mesh = rg.Mesh()
    for k in range(nv + 1):
        z = 0.05 + 2.90 * float(k) / float(nv)
        for j in range(nu + 1):
            y = 0.05 + 3.90 * float(j) / float(nu)
            mesh.Vertices.Add(2.0, y, z)
    stride = nu + 1
    for k in range(nv):
        for j in range(nu):
            a = k * stride + j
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


def build_workflow_02_snippets(output_dir):
    """Generate 5 port-aligned, zero-warning Grasshopper snippets for workflow-02."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    slice_mesh = _make_slice_mesh()
    box_brep = rg.Box(rg.Plane.WorldXY, rg.Interval(0, 4), rg.Interval(0, 4), rg.Interval(0, 3)).ToBrep()
    win_brep = rg.Brep.CreateFromCornerPoints(rg.Point3d(0.6, 0, 0.9), rg.Point3d(3.4, 0, 0.9), rg.Point3d(3.4, 0, 2.4), rg.Point3d(0.6, 0, 2.4), 0.001)
    ceil_brep = rg.Brep.CreateFromCornerPoints(rg.Point3d(0, 0, 3), rg.Point3d(4, 0, 3), rg.Point3d(4, 4, 3), rg.Point3d(0, 4, 3), 0.001)
    sup_brep = rg.Brep.CreateFromCornerPoints(rg.Point3d(1.8, 0.6, 3), rg.Point3d(2.2, 0.6, 3), rg.Point3d(2.2, 1.0, 3), rg.Point3d(1.8, 1.0, 3), 0.001)

    # ------------------------------------------------------------------
    # Snippet 1: HB-Energy Room + South Window -> HB Model -> HB Model to OSM
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()

    hb_room = s1.comp("HB Room from Solid", 340.0, 90.0, nick="HB Room", preview=False)
    cap_box = _named_brep(s1, "Office Box (4x4x3)", box_brep)
    p_rname = s1.compact_panel("office_room", width=86, height=17)
    p_prog = s1.compact_panel("2019::MediumOffice::ClosedOffice", width=215, height=17)
    t_cond = s1.toggle("Conditioned", True, 0, 0)
    s1.stack_inputs_aligned(hb_room, [
        ("_geo", cap_box),
        ("_name_", p_rname),
        ("_program_", p_prog),
        ("conditioned_", t_cond),
    ], gap_x=44.0, min_gap_y=6.0)
    g_room = [hb_room, cap_box, p_rname, p_prog, t_cond]

    hb_ap = s1.comp("HB Aperture", 340.0, 340.0, nick="HB Window", preview=False)
    cap_win = _named_brep(s1, "South Window (2.8x1.5)", win_brep)
    p_wname = s1.compact_panel("south_window", width=98, height=17)
    t_op = s1.toggle("Operable", False, 0, 0)
    s1.stack_inputs_aligned(hb_ap, [
        ("_geo", cap_win),
        ("_name_", p_wname),
        ("operable_", t_op),
    ], gap_x=44.0, min_gap_y=6.0)
    g_ap = [hb_ap, cap_win, p_wname, t_op]
    _shift_below(g_ap, g_room, clearance=32.0)

    add_sf = s1.comp("HB Add Subface", 0, 0, nick="Add Window", preview=False)
    s1.align_right_of_port(add_sf, hb_room, src_out="rooms", dst_port="_hb_obj", gap_x=78.0)
    s1.wire(hb_room, add_sf, "_hb_obj", "rooms")
    s1.wire(hb_ap, add_sf, "_sub_faces", "apertures")

    hb_mdl = s1.comp("HB Model", 0, 0, nick="HB Office Model", preview=False)
    s1.align_right_of_port(hb_mdl, add_sf, src_out="hb_obj", dst_port="rooms_", gap_x=110.0)
    s1.wire(add_sf, hb_mdl, "rooms_", "hb_obj")
    p_mname = s1.compact_panel("office_hb_energy", width=116, height=17)
    s1.align_left_of_port(p_mname, hb_mdl, "_name_", gap_x=40.0)
    s1.wire(p_mname, hb_mdl, "_name_")
    _shift_right_of([hb_mdl, p_mname], [add_sf], clearance=42.0)

    # Lower right: HB Simulation Output + LB Analysis Period -> HB Simulation Parameter
    sim_out = s1.comp("HB Simulation Output", 560.0, 480.0, nick="Sim Output")
    t_ze = s1.toggle("Zone Energy", True, 0, 0)
    t_cm = s1.toggle("Comfort Out", True, 0, 0)
    t_st = s1.toggle("Surface Temp", True, 0, 0)
    s1.stack_inputs_aligned(sim_out, [
        ("zone_energy_use_", t_ze),
        ("comfort_metrics_", t_cm),
        ("surface_temperature_", t_st),
    ], gap_x=44.0, min_gap_y=6.0)
    g_sout = [sim_out, t_ze, t_cm, t_st]
    _shift_below(g_sout, g_room + g_ap + [add_sf, hb_mdl, p_mname], clearance=36.0)

    ap_per = s1.comp("LB Analysis Period", 560.0, 720.0, nick="Summer Week")
    p_sm = s1.compact_panel("7", width=36, height=17)
    p_sd = s1.compact_panel("15", width=36, height=17)
    p_em = s1.compact_panel("7", width=36, height=17)
    p_ed = s1.compact_panel("21", width=36, height=17)
    s1.stack_inputs_aligned(ap_per, [
        ("_start_month_", p_sm),
        ("_start_day_", p_sd),
        ("_end_month_", p_em),
        ("_end_day_", p_ed),
    ], gap_x=40.0, min_gap_y=4.0)
    g_ap_per = [ap_per, p_sm, p_sd, p_em, p_ed]
    _shift_below(g_ap_per, g_sout, clearance=28.0)

    sim_par = s1.comp("HB Simulation Parameter", 0, 0, nick="Sim Param")
    s1.align_right_of_port(sim_par, sim_out, src_out="sim_output", dst_port="_output_", gap_x=78.0)
    s1.wire(sim_out, sim_par, "_output_", "sim_output")
    s1.wire(ap_per, sim_par, "_run_period_", "period")

    osm = s1.comp("HB Model to OSM", 0, 0, nick="Run EnergyPlus")
    s1.align_right_of_port(osm, hb_mdl, src_out="model", dst_port="_model", gap_x=230.0)
    s1.wire(hb_mdl, osm, "_model", "model")
    p_epw = s1.compact_panel("Beijing_TMYx.epw", width=116, height=17)
    t_wr = s1.toggle("Write OSM", False, 0, 0)
    t_rn = s1.toggle("Run EnergyPlus", False, 0, 0)
    s1.stack_inputs_aligned(osm, [
        ("_epw_file", p_epw),
        ("_write", t_wr),
        ("run_", t_rn),
    ], gap_x=44.0, min_gap_y=8.0)
    _shift_right_of([osm, p_epw, t_wr, t_rn], [hb_mdl, sim_par], clearance=52.0)
    s1.wire(sim_par, osm, "_sim_par_", "sim_par")

    _assert_snippet_no_overlap(s1, "gh_snippet_01_hb_energy_sim.png")
    outputs["gh_snippet_01_hb_energy_sim.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_hb_energy_sim.png", zoom=1.18, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 2: BF From HB Model + Split Ceiling + HVAC Diffusers + LOD0 Manikin
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()

    from_hb = s2.comp("BF From HB Model", 260.0, 80.0, nick="HB to BF")
    cap_hbm = s2.named_data("HB Office Model", "hb_office")
    p_md = s2.compact_panel("indoor", width=58, height=17)
    t_op2 = s2.toggle("Operable Open", False, 0, 0)
    s2.stack_inputs_aligned(from_hb, [
        ("_hb_model", cap_hbm),
        ("_mode_", p_md),
        ("_operable_open_", t_op2),
    ], gap_x=42.0, min_gap_y=6.0)

    dec_hb = s2.comp("BF Deconstruct Model", 0, 0, nick="HB Faces")
    s2.align_right_of_port(dec_hb, from_hb, src_out="model", dst_port="_model", gap_x=64.0)
    s2.wire(from_hb, dec_hb, "_model", "model")

    flt_c = s2.comp("BF Filter Faces", 0, 0, nick="Split Ceiling (+Z)")
    s2.align_right_of_port(flt_c, dec_hb, src_out="faces", dst_port="_bf_objs", gap_x=115.0)
    s2.wire(dec_hb, flt_c, "_bf_objs", "faces")
    p_pz = s2.compact_panel("+Z", width=38, height=17)
    s2.align_left_of_port(p_pz, flt_c, "normal_dir_", gap_x=38.0)
    s2.wire(p_pz, flt_c, "normal_dir_")
    _shift_right_of([flt_c, p_pz], [dec_hb], clearance=42.0)

    lbl_c = s2.comp("BF Label Faces", 0, 0, nick="Ceiling ID")
    s2.align_right_of_port(lbl_c, flt_c, src_out="matched", dst_port="_bf_objs", gap_x=125.0)
    s2.wire(flt_c, lbl_c, "_bf_objs", "matched")
    p_attr = s2.compact_panel("identifier", width=70, height=17)
    s2.align_left_of_port(p_attr, lbl_c, "_attribute_", gap_x=38.0)
    s2.wire(p_attr, lbl_c, "_attribute_")
    _shift_right_of([lbl_c, p_attr], [flt_c], clearance=42.0)

    f_ceil = s2.comp("BF Face", 0, 0, nick="Ceiling Face")
    s2.align_right_of_port(f_ceil, lbl_c, src_out="label_text", dst_port="_name_", gap_x=135.0)
    s2.wire(lbl_c, f_ceil, "_name_", "label_text")
    cap_cs = _named_brep(s2, "Punched Ceiling", ceil_brep)
    p_rt = s2.compact_panel("Roof", width=48, height=17)
    s2.align_left_of_port(cap_cs, f_ceil, "_geo", gap_x=42.0, y_offset=-12.0)
    s2.wire(cap_cs, f_ceil, "_geo")
    s2.align_left_of_port(p_rt, f_ceil, "_type_", gap_x=42.0, y_offset=12.0)
    s2.wire(p_rt, f_ceil, "_type_")
    _shift_right_of([f_ceil, cap_cs, p_rt], [lbl_c], clearance=44.0)

    top_lane = [from_hb, cap_hbm, p_md, t_op2, dec_hb, flt_c, p_pz, lbl_c, p_attr, f_ceil, cap_cs, p_rt]

    # Middle lane: Ceiling HVAC Supply (0.4x0.4, -0.35 m/s, 19 C, 400 ppm) & Return
    bc_sup = s2.comp("BF HVAC Inlet", 420.0, 360.0, nick="Supply BC")
    p_srole = s2.compact_panel("supply", width=58, height=17)
    p_svec = s2.compact_panel("0,0,-0.35", width=68, height=17)
    p_stmp = s2.compact_panel("19.0", width=46, height=17)
    p_sco2 = s2.compact_panel("400", width=44, height=17)
    s2.stack_inputs_aligned(bc_sup, [
        ("_role_", p_srole),
        ("_velocity_", p_svec),
        ("_supply_temp_c_", p_stmp),
        ("co2_ppm_", p_sco2),
    ], gap_x=42.0, min_gap_y=4.0)

    f_sup = s2.comp("BF Face", 0, 0, nick="hvac_supply")
    s2.align_right_of_port(f_sup, bc_sup, src_out="bc", dst_port="_bc_", gap_x=135.0)
    s2.wire(bc_sup, f_sup, "_bc_", "bc")
    cap_sup = _named_brep(s2, "Supply (0.4x0.4)", sup_brep)
    p_sn = s2.compact_panel("hvac_supply", width=88, height=17)
    p_st = s2.compact_panel("Inlet", width=48, height=17)
    s2.stack_inputs_aligned(f_sup, [
        ("_geo", cap_sup),
        ("_name_", p_sn),
        ("_type_", p_st),
    ], gap_x=40.0, min_gap_y=4.0)
    _shift_right_of([f_sup, cap_sup, p_sn, p_st], [bc_sup], clearance=42.0)

    mid_lane = [bc_sup, p_srole, p_svec, p_stmp, p_sco2, f_sup, cap_sup, p_sn, p_st]
    _shift_below(mid_lane, top_lane, clearance=36.0)

    # Bottom lane: BF Carbonfly Manikin (seated occupant_1)
    mk = s2.comp("BF Carbonfly Manikin", 920.0, 420.0, nick="LOD0 Occupant")
    p_mpt = s2.compact_panel("2.0,2.0,0.0", width=80, height=17)
    p_mnm = s2.compact_panel("occupant_1", width=82, height=17)
    p_mh = s2.compact_panel("1.35", width=46, height=17)
    p_mbr = s2.compact_panel("7.2", width=40, height=17)
    p_msc = s2.compact_panel("8.0", width=40, height=17)
    p_mang = s2.compact_panel("180.0", width=48, height=17)
    p_mbt = s2.compact_panel("34.0", width=44, height=17)
    p_mco = s2.compact_panel("38000", width=54, height=17)
    s2.stack_inputs_aligned(mk, [
        ("_base_pt_", p_mpt),
        ("_name_", p_mnm),
        ("_height_", p_mh),
        ("_breath_rate_", p_mbr),
        ("_mouth_scale_", p_msc),
        ("_angle_", p_mang),
        ("_body_temp_c_", p_mbt),
        ("_exhale_co2_", p_mco),
    ], gap_x=44.0, min_gap_y=4.0)
    mk_grp = [mk, p_mpt, p_mnm, p_mh, p_mbr, p_msc, p_mang, p_mbt, p_mco]
    _shift_right_of(mk_grp, mid_lane, clearance=72.0)
    _shift_below(mk_grp, top_lane, clearance=36.0)

    _assert_snippet_no_overlap(s2, "gh_snippet_02_ceiling_hvac_manikin.png")
    outputs["gh_snippet_02_ceiling_hvac_manikin.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_ceiling_hvac_manikin.png", zoom=1.12, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: SnappyHexMesh + BF Model -> BF Apply HB Energy SQL -> BF Carbonfly Properties
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()

    bm = s3.comp("BF BlockMesh Settings", 280.0, 120.0, nick="BlockMesh")
    p_bmin = s3.compact_panel("-0.25,-0.25,-0.25", width=116, height=17)
    p_bmax = s3.compact_panel("4.25,4.25,3.25", width=104, height=17)
    p_bcs = s3.compact_panel("0.25", width=46, height=17)
    s3.stack_inputs_aligned(bm, [
        ("_min_pt", p_bmin),
        ("_max_pt", p_bmax),
        ("_cell_size_", p_bcs),
    ], gap_x=42.0, min_gap_y=6.0)

    shm = s3.comp("BF SnappyHexMesh Settings", 0, 0, nick="SnappyHexMesh")
    s3.align_right_of_port(shm, bm, src_out="block_mesh", dst_port="block_mesh_", gap_x=135.0)
    s3.wire(bm, shm, "block_mesh_", "block_mesh")
    p_loc = s3.compact_panel("0.5,2.0,1.5", width=80, height=17)
    p_np = s3.compact_panel("4", width=36, height=17)
    s3.align_left_of_port(p_loc, shm, "loc_in_mesh_", gap_x=40.0)
    s3.wire(p_loc, shm, "loc_in_mesh_")
    s3.align_left_of_port(p_np, shm, "_n_procs_", gap_x=40.0)
    s3.wire(p_np, shm, "_n_procs_")
    _shift_right_of([shm, p_loc, p_np], [bm], clearance=42.0)

    mdl = s3.comp("BF Model", 0, 0, nick="BF Office Model")
    s3.align_right_of_port(mdl, shm, src_out="mesh_settings", dst_port="mesh_settings_", gap_x=190.0)
    s3.wire(shm, mdl, "mesh_settings_", "mesh_settings")
    cap_af = s3.named_data("All Faces", "all_faces")
    p_st3 = s3.compact_panel("indoor", width=58, height=17)
    p_mn3 = s3.compact_panel("indoor_carbonfly_hb_energy", width=176, height=17)
    s3.align_left_of_port(cap_af, mdl, "faces_", gap_x=42.0, y_offset=-14.0)
    s3.wire(cap_af, mdl, "faces_")
    s3.stack_inputs_aligned(mdl, [
        ("_study_type_", p_st3),
        ("_name_", p_mn3),
    ], gap_x=42.0, min_gap_y=6.0)
    _shift_right_of([mdl, cap_af, p_st3, p_mn3], [shm], clearance=44.0)

    sql_c = s3.comp("BF Apply HB Energy SQL", 0, 0, nick="Apply HB SQL")
    s3.align_right_of_port(sql_c, mdl, src_out="model", dst_port="_model", gap_x=175.0)
    s3.wire(mdl, sql_c, "_model", "model")
    cap_sql = s3.named_data("eplusout.sql", "sql_path")
    p_hoy = s3.compact_panel("4839", width=48, height=17)
    p_side = s3.compact_panel("inside", width=54, height=17)
    t_af = s3.toggle("Apply Airflow", False, 0, 0)
    t_rsql = s3.toggle("Apply SQL", False, 0, 0)
    s3.stack_inputs_aligned(sql_c, [
        ("_sql_file", cap_sql),
        ("_hoy_", p_hoy),
        ("_side_", p_side),
        ("_apply_airflow_", t_af),
        ("_run", t_rsql),
    ], gap_x=42.0, min_gap_y=6.0)
    _shift_right_of([sql_c, cap_sql, p_hoy, p_side, t_af, t_rsql], [mdl], clearance=44.0)

    cfp = s3.comp("BF Carbonfly Properties", 0, 0, nick="Carbonfly Props")
    s3.align_right_of_port(cfp, sql_c, src_out="model", dst_port="_model", gap_x=185.0)
    s3.wire(sql_c, cfp, "_model", "model")
    p_smode = s3.compact_panel("steady", width=58, height=17)
    p_solv = s3.compact_panel("multicomponent", width=112, height=17)
    p_aco2 = s3.compact_panel("400", width=44, height=17)
    p_atmp = s3.compact_panel("24.0", width=44, height=17)
    t_rad = s3.toggle("P1 Radiation", True, 0, 0)
    p_et = s3.compact_panel("800", width=44, height=17)
    s3.stack_inputs_aligned(cfp, [
        ("_sim_mode_", p_smode),
        ("_solver_mode_", p_solv),
        ("_amb_co2_ppm_", p_aco2),
        ("_amb_temp_c_", p_atmp),
        ("_radiation_", t_rad),
        ("_end_time_", p_et),
    ], gap_x=42.0, min_gap_y=4.0)
    _shift_right_of([cfp, p_smode, p_solv, p_aco2, p_atmp, t_rad, p_et], [sql_c], clearance=44.0)

    _assert_snippet_no_overlap(s3, "gh_snippet_03_model_sql_carbonfly.png")
    outputs["gh_snippet_03_model_sql_carbonfly.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_model_sql_carbonfly.png", zoom=1.10, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Validate, Run Carbonfly, Check Mesh & Decoupled Post-Process
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()

    cap_cf = s4.named_data("Carbonfly Model", "cf_model", 100.0, 160.0)
    val = s4.comp("BF Validate Model", 360.0, 70.0, nick="Validate")
    s4.wire(cap_cf, val, "_model")
    t_val = s4.toggle("Validate", True, 0, 0)
    s4.align_left_of_port(t_val, val, "_validate", gap_x=42.0)
    s4.wire(t_val, val, "_validate")
    g_val = [val, t_val]

    run_cf = s4.comp("BF Run Carbonfly", 360.0, 260.0, nick="Run Carbonfly")
    s4.wire(cap_cf, run_cf, "_model")
    t_rm = s4.toggle("Run Mesh", True, 0, 0)
    t_st = s4.toggle("Stage ext4", True, 0, 0)
    t_wr4 = s4.toggle("Write Case", False, 0, 0)
    t_rn4 = s4.toggle("Run Solver", False, 0, 0)
    s4.stack_inputs_aligned(run_cf, [
        ("_run_mesh_", t_rm),
        ("_stage_", t_st),
        ("_write", t_wr4),
        ("run_", t_rn4),
    ], gap_x=42.0, min_gap_y=6.0)
    g_rcf = [run_cf, t_rm, t_st, t_wr4, t_rn4]
    _shift_below(g_rcf, g_val, clearance=32.0)
    _shift_right_of(g_val + g_rcf, [cap_cf], clearance=52.0)

    chk = s4.comp("BF Check Mesh", 0, 0, nick="Check Mesh")
    s4.align_right_of_port(chk, run_cf, src_out="case_dir", dst_port="_case_dir", gap_x=150.0, y_offset=-120.0)
    s4.wire(run_cf, chk, "_case_dir", "case_dir")
    t_chk = s4.toggle("Check Mesh", False, 0, 0)
    s4.align_left_of_port(t_chk, chk, "_run", gap_x=40.0)
    s4.wire(t_chk, chk, "_run")
    g_chk = [chk, t_chk]
    _shift_right_of(g_chk, g_val + g_rcf, clearance=48.0)

    ppg = s4.comp("BF Post Probe Grid", 0, 0, nick="Probe Grid")
    m_sl = s4.named_mesh("Vertical YZ / Breathing XY", slice_mesh)
    p_pn = s4.compact_panel("office_slice", width=84, height=17)
    p_pf = s4.panel("U\nT\nCO2", 0, 0, width=84, height=84)
    s4.stack_inputs_aligned(ppg, [
        ("_geo", m_sl),
        ("_name_", p_pn),
        ("_fields_", p_pf),
    ], gap_x=42.0, min_gap_y=6.0)
    g_ppg = [ppg, m_sl, p_pn, p_pf]
    _shift_right_of(g_ppg, g_rcf, clearance=60.0)
    _shift_below(g_ppg, g_chk, clearance=40.0)

    rpp = s4.comp("BF Run PostProcess", 0, 0, nick="Run PostProcess")
    s4.align_right_of_port(rpp, ppg, src_out="probe_cloud", dst_port="samplers_", gap_x=140.0)
    s4.wire(run_cf, rpp, "_case_dir", "solution")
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
    # Snippet 5: BF Load Probe Result + BF Carbonfly IAQ Comfort + LB Preview
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    lpr = s5.comp("BF Load Probe Result", 460.0, 90.0, nick="Load Probe")
    cap_rj = s5.named_data("result_json", "probe_json")
    vl_f = s5.value_list("CFD Field", [("Velocity (U)", '"U"'), ("Air Temp (C)", '"T_C"'), ("CO2 (mass frac)", '"CO2"')], 0)
    lp = s5.comp("LB Legend Parameters", 0, 0)
    p_vs = s5.compact_panel("0.25", width=44, height=17)
    p_cm = s5.compact_panel("1", width=36, height=17)
    s5.stack_inputs_aligned(lpr, [
        ("_probe_result", cap_rj),
        ("_field_", vl_f),
        ("legend_par_", lp, "leg_par"),
        ("vector_scale_", p_vs),
        ("color_mode_", p_cm),
    ], gap_x=52.0, min_gap_y=6.0)

    cr = s5.comp("LB Color Range", 0, 0)
    s5.align_left_of_port(cr, lp, "colors_", src_out="colors", gap_x=48.0)
    s5.wire(cr, lp, "colors_", "colors")
    p_ci = s5.compact_panel("1", width=36, height=17)
    s5.align_left_of_port(p_ci, cr, "_index_", gap_x=36.0)
    s5.wire(p_ci, cr, "_index_")
    top_s5 = [lpr, cap_rj, vl_f, lp, p_vs, p_cm, cr, p_ci]

    iaq = s5.comp("BF Carbonfly IAQ Comfort", 460.0, 390.0, nick="IAQ & Gagge")
    cap_rj2 = s5.named_data("result_json", "probe_json")
    p_std = s5.compact_panel("EN", width=42, height=17)
    p_oco = s5.compact_panel("400", width=44, height=17)
    p_rh = s5.compact_panel("50", width=38, height=17)
    p_pos = s5.compact_panel("sitting", width=56, height=17)
    p_unit = s5.compact_panel("mass_fraction", width=98, height=17)
    s5.stack_inputs_aligned(iaq, [
        ("_probe_result", cap_rj2),
        ("_iaq_std_", p_std),
        ("_outdoor_co2_", p_oco),
        ("_rh_", p_rh),
        ("_position_", p_pos),
        ("co2_unit_", p_unit),
    ], gap_x=48.0, min_gap_y=4.0)
    bot_s5 = [iaq, cap_rj2, p_std, p_oco, p_rh, p_pos, p_unit]
    _shift_below(bot_s5, top_s5, clearance=34.0)
    s5.wire(lp, iaq, "legend_par_", "leg_par")

    sf = s5.stream_filter(0, 0, n_streams=3, nick="Layer")
    s5.align_right_of_port(sf, lpr, src_out="vis_set", dst_port="1", gap_x=175.0)
    vl_l = s5.value_list("Preview Layer", [("0: Model BCs", "0"), ("1: CFD Slice", "1"), ("2: IAQ / Gagge", "2")], 2)
    cap_bc = s5.named_data("Model BCs", "viz_bc")
    s5.stack_inputs_aligned(sf, [
        ("G", vl_l),
        ("0", cap_bc),
    ], gap_x=42.0, min_gap_y=6.0)
    s5.wire(lpr, sf, "1", "vis_set")
    s5.wire(iaq, sf, "2", "vis_set")
    _shift_right_of([sf, vl_l, cap_bc], top_s5 + bot_s5, clearance=52.0)

    pvs = s5.comp("LB Preview VisualizationSet", 0, 0)
    s5.align_right_of_port(pvs, sf, src_out="S", dst_port="_vis_set", gap_x=160.0)
    s5.wire(sf, pvs, "_vis_set", "S")
    vl_ds = s5.value_list("Metric", [("CO2 (ppm)", "0"), ("SET (C)", "1"), ("PMV (Gagge)", "2")], 0)
    s5.align_left_of_port(vl_ds, pvs, "data_set_", gap_x=42.0)
    s5.wire(vl_ds, pvs, "data_set_")
    _shift_right_of([pvs, vl_ds], [sf, vl_l, cap_bc], clearance=46.0)

    _assert_snippet_no_overlap(s5, "gh_snippet_05_iaq_comfort_preview.png")
    outputs["gh_snippet_05_iaq_comfort_preview.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_iaq_comfort_preview.png", zoom=1.16, solve=False
    )

    return outputs
