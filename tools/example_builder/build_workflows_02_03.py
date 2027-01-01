# coding: utf-8
"""Build Workflow 02 (HB-Energy + Carbonfly) and Workflow 03 (HB-Radiance + UMCF) .gh cases.

100% native Grasshopper + Ladybug Tools (LB / HB / HB-Energy / HB-Radiance) +
Butterfly-Next components with closed-loop coupling, horizontal-swimlane layout,
mathematically verified zero overlaps (including Sunglasses header clearance),
and safe default saved state (all heavy simulation / post-processing toggles False).

Run inside Rhino 8 CPython (via Rhino MCP ``run_python`` or ScriptEditor):

    from build_workflows_02_03 import build_workflow_02, build_workflow_03
    build_workflow_02()
    build_workflow_03()
"""
from __future__ import print_function

from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[2]
BUILDER_DIR = REPO / "tools" / "example_builder"
if str(BUILDER_DIR) not in sys.path:
    sys.path.insert(0, str(BUILDER_DIR))

import build_native_examples as bne
from build_native_examples import CanvasBuilder, EXAMPLES, _plane_probe_mesh

DEFAULT_BEIJING_EPW = (
    r"C:\Program Files\ladybug_tools\resources\weather"
    r"\CHN_BJ_Beijing-Capital.Intl.AP.545110_TMYx.2004-2018"
    r"\CHN_BJ_Beijing-Capital.Intl.AP.545110_TMYx.2004-2018.epw"
)

_IAQ_STD_ITEMS = [
    ("EN 16798-1 (EU)", '"EN"'),
    ("LEHB (JP)", '"LEHB"'),
    ("SS 554 (SG)", '"SS"'),
    ("HK EPD (HK)", '"HK"'),
    ("UBA (DE)", '"UBA"'),
    ("DOSH (MY)", '"DOSH"'),
    ("NBR 16401 (BR)", '"NBR"'),
]


def build_workflow_02():
    """Workflow 02: Closed-loop HB-Energy + Carbonfly LOD0 Manikin + Ceiling HVAC."""
    b = CanvasBuilder(
        "Butterfly-Next 综合工作流 02 · 室内 Carbonfly CO2 输运与 HB-Energy 热边界耦合",
        "4.0×4.0×3.0 m 南向办公间（南窗 WWR 35%）：HB-Energy（OpenStudio/EnergyPlus）计算 7 月 21 日 15:00 围护内表面温度，"
        "经 BF Apply HB Energy SQL 耦合至贴体房间，与吊顶 0.4×0.4 m 送回风口及 BF Carbonfly Manikin 坐姿人体共同执行 OF13 multicomponentFluid + P1 辐射求解。",
    )

    # ------------------------------------------------------------------
    # Stage 1: Honeybee Energy Thermal Model & EnergyPlus Simulation
    # ------------------------------------------------------------------
    b.begin_stage(
        "1 :: Honeybee Energy 建筑热模型与能耗模拟",
        "构建含南向 2.8×1.5 m 外窗的单区办公间并赋予 MediumOffice::ClosedOffice 负荷与 IdealAir 空调；\n"
        "运行时先将 Write OSM 与 Run EnergyPlus 设为 True（或 2 静默运行）生成 eplusout.sql，再进入下游热边界耦合。",
        color_key="geo",
    )
    room_box = b.domain_box("0", "4", "0", "4", "0", "3", 320, 140, nick="Office Box", preview=False)
    hb_room = b.comp("HB Room from Solid", 640, 140, nick="HB Room", preview=False)
    b.wire(room_box, hb_room, "_geo", "B")
    b.attach_inputs(hb_room, [
        ("_name_", b.panel("office_room", 480, 110)),
        ("_program_", b.panel("2019::MediumOffice::ClosedOffice", 400, 160, width=230)),
        ("conditioned_", b.toggle("Conditioned", True, 480, 210)),
    ], gap_x=48.0)

    # South window aperture on y = 0: x in [0.6, 3.4], z in [0.9, 2.4] (2.8 x 1.5 m = 4.2 m2)
    win_srf = b.planar_rect_surface(
        "XZ Plane", ("0", "0", "0"), "0.6 To 3.4", "0.9 To 2.4", 460, 420,
        nick="South Window", preview=False,
    )
    hb_ap = b.comp("HB Aperture", 760, 420, nick="HB Window", preview=False)
    b.wire(win_srf, hb_ap, "_geo", "S")
    b.attach_inputs(hb_ap, [
        ("_name_", b.panel("south_window", 620, 420)),
        ("operable_", b.toggle("Operable", False, 620, 465)),
    ], gap_x=46.0)

    add_sf = b.comp("HB Add Subface", 1060, 200, nick="Add Window", preview=False)
    b.wire(hb_room, add_sf, "_hb_obj", "rooms")
    b.wire(hb_ap, add_sf, "_sub_faces", "apertures")

    hb_mdl = b.comp("HB Model", 1360, 200, nick="HB Office Model", preview=False)
    b.wire(add_sf, hb_mdl, "rooms_", "hb_obj")
    b.attach_inputs(hb_mdl, [("_name_", b.panel("office_hb_energy", 1200, 280))], gap_x=46.0)

    # EnergyPlus simulation output & summer design week (Jul 15-21)
    sim_out = b.comp("HB Simulation Output", 1040, 560, nick="Sim Output")
    b.attach_inputs(sim_out, [
        ("zone_energy_use_", b.toggle("Zone Energy", True, 860, 500)),
        ("comfort_metrics_", b.toggle("Comfort Out", True, 860, 550)),
        ("surface_temperature_", b.toggle("Surface Temp", True, 860, 600)),
    ], gap_x=48.0)

    ap_per = b.comp("LB Analysis Period", 1040, 820, nick="Summer Week")
    b.attach_inputs(ap_per, [
        ("_start_month_", b.panel("7", 900, 760)),
        ("_start_day_", b.panel("15", 900, 795)),
        ("_end_month_", b.panel("7", 900, 830)),
        ("_end_day_", b.panel("21", 900, 865)),
    ], gap_x=46.0)

    sim_par = b.comp("HB Simulation Parameter", 1380, 640, nick="Sim Param")
    b.wire(sim_out, sim_par, "_output_", "sim_output")
    b.wire(ap_per, sim_par, "_run_period_", "period")

    epw_panel = b.panel(DEFAULT_BEIJING_EPW, 1340, 380, nick="Beijing EPW", width=250, height=58, multiline=True)
    osm = b.comp("HB Model to OSM", 1800, 320, nick="Run EnergyPlus")
    b.wire(hb_mdl, osm, "_model", "model")
    b.wire(epw_panel, osm, "_epw_file")
    b.wire(sim_par, osm, "_sim_par_", "sim_par")
    b.attach_inputs(osm, [
        ("_write", b.toggle("Write OSM", False, 1620, 440)),
        ("run_", b.toggle("Run EnergyPlus", False, 1620, 490)),
    ], gap_x=50.0)
    b.attach_report(osm, nick="EnergyPlus Report", width=250, height=100)
    b.end_stage()

    # ------------------------------------------------------------------
    # Stage 2: HB -> BF Enclosure, Ceiling HVAC Diffusers & LOD0 Manikin
    # ------------------------------------------------------------------
    b.begin_stage(
        "2 :: HB 围护转换、吊顶送回风口与 LOD0 呼吸人体",
        "BF From HB Model 保留全部围护面及南窗标识；吊顶挖除 0.4×0.4 m 送风散流器（-0.35 m/s, 19 °C, 400 ppm）与回风口，"
        "并动态继承顶棚标识符以自动匹配 EnergyPlus 表面温度；室内中央放置 BF Carbonfly Manikin 坐姿人体。",
        color_key="mesh",
    )
    from_hb = b.comp("BF From HB Model", 240, 140, nick="HB to BF")
    b.wire(hb_mdl, from_hb, "_hb_model", "model", faint=True)
    b.attach_inputs(from_hb, [
        ("_mode_", b.panel("indoor", 100, 130)),
        ("_operable_open_", b.toggle("Operable Open", False, 80, 185)),
    ], gap_x=44.0)

    dec_hb = b.comp("BF Deconstruct Model", 540, 140, nick="HB Faces")
    b.wire(from_hb, dec_hb, "_model", "model")

    flt_ceil = b.comp("BF Filter Faces", 840, 140, nick="Split Ceiling (+Z)")
    b.wire(dec_hb, flt_ceil, "_bf_objs", "faces")
    b.attach_inputs(flt_ceil, [("normal_dir_", b.panel("+Z", 710, 185))], gap_x=44.0)

    lbl_ceil = b.comp("BF Label Faces", 1160, 120, nick="Ceiling ID", preview=False)
    b.wire(flt_ceil, lbl_ceil, "_bf_objs", "matched")
    b.attach_inputs(lbl_ceil, [("_attribute_", b.panel("identifier", 1020, 155))], gap_x=42.0)

    # Punched ceiling (z = 3.0 m) with 0.4x0.4 m supply [1.8..2.2]x[0.6..1.0] & return [1.8..2.2]x[3.0..3.4]
    ceil_srf, [sup_srf, ret_srf] = b.cutout_planar_surface(
        "XY Plane", ("0", "0", "3"),
        "0 To 4", "0 To 4",
        [
            ("Supply Patch", "1.8 To 2.2", "0.6 To 1.0"),
            ("Return Patch", "1.8 To 2.2", "3.0 To 3.4"),
        ],
        740, 460, nick="Punched Ceiling", preview=False,
    )

    f_ceil = b.comp("BF Face", 1460, 360, nick="Ceiling Face")
    b.wire(ceil_srf, f_ceil, "_geo", "S")
    b.wire(lbl_ceil, f_ceil, "_name_", "label_text")
    b.attach_inputs(f_ceil, [
        ("_type_", b.panel("Roof", 1320, 360)),
        ("_refine_min_", b.panel("1", 1320, 405)),
        ("_refine_max_", b.panel("2", 1320, 445)),
    ], gap_x=46.0)

    # Supply diffuser: 0.4x0.4 m -> 0.16 m2 * 0.35 m/s = 56 L/s = 4.2 ACH
    vec_sup = b.comp("Unit Z", 1060, 640, nick="Supply Vec")
    b.attach_inputs(vec_sup, [("F", b.slider("U_supply (m/s)", -0.35, -1.0, -0.1, 2, 820, 640))], gap_x=40.0)
    bc_sup = b.comp("BF HVAC Inlet", 1300, 640, nick="Supply BC")
    b.wire(vec_sup, bc_sup, "_velocity_", "V")
    b.attach_inputs(bc_sup, [
        ("_role_", b.panel("supply", 1160, 580)),
        ("_supply_temp_c_", b.panel("19.0", 1160, 665)),
        ("co2_ppm_", b.panel("400", 1160, 705)),
    ], gap_x=44.0)
    f_sup = b.comp("BF Face", 1620, 640, nick="hvac_supply")
    b.wire(sup_srf, f_sup, "_geo", "S", faint=True)
    b.wire(bc_sup, f_sup, "_bc_", "bc")
    b.attach_inputs(f_sup, [
        ("_name_", b.panel("hvac_supply", 1480, 600)),
        ("_type_", b.panel("Inlet", 1480, 640)),
        ("_refine_min_", b.panel("2", 1480, 680)),
        ("_refine_max_", b.panel("3", 1480, 720)),
    ], gap_x=44.0)

    # Return grille: 0.4x0.4 m PressureOutletBC
    bc_ret = b.comp("BF HVAC Inlet", 1300, 900, nick="Return BC")
    b.attach_inputs(bc_ret, [("_role_", b.panel("return", 1160, 900))], gap_x=44.0)
    f_ret = b.comp("BF Face", 1620, 900, nick="hvac_return")
    b.wire(ret_srf, f_ret, "_geo", "S", faint=True)
    b.wire(bc_ret, f_ret, "_bc_", "bc")
    b.attach_inputs(f_ret, [
        ("_name_", b.panel("hvac_return", 1480, 860)),
        ("_type_", b.panel("Outlet", 1480, 900)),
        ("_refine_min_", b.panel("2", 1480, 940)),
        ("_refine_max_", b.panel("3", 1480, 980)),
    ], gap_x=44.0)

    # Seated LOD0 Manikin at (2.0, 2.0, 0.0) facing -Y (180 deg) toward South window & supply jet
    mk_pt = b.point_3d("2.0", "2.0", "0.0", 1220, 1180, nick="Occupant Base")
    mk = b.comp("BF Carbonfly Manikin", 1620, 1220, nick="LOD0 Occupant")
    b.wire(mk_pt, mk, "_base_pt_")
    b.attach_inputs(mk, [
        ("_name_", b.panel("occupant_1", 1420, 1080)),
        ("_width_", b.panel("0.4", 1420, 1115)),
        ("_height_", b.panel("1.35", 1420, 1150)),
        ("_stv_height_", b.panel("0.17", 1420, 1185)),
        ("_activity_", b.panel("light", 1420, 1220)),
        ("_breath_rate_", b.panel("7.2", 1420, 1255)),
        ("_mouth_scale_", b.panel("8.0", 1420, 1290)),
        ("_angle_", b.panel("180.0", 1420, 1325)),
        ("_body_temp_c_", b.panel("34.0", 1420, 1360)),
        ("_exhale_temp_c_", b.panel("36.0", 1420, 1395)),
        ("_exhale_co2_", b.panel("38000", 1420, 1430)),
        ("_transient_", b.toggle("Sinusoidal Breath", False, 1400, 1465)),
        ("_weight_kg_", b.panel("70.0", 1420, 1500)),
    ], gap_x=46.0)

    all_faces = b.merge_comp(1960, 620, 5, nick="All Faces")
    b.wire(flt_ceil, all_faces, 0, "unmatched", faint=True)
    b.wire(f_ceil, all_faces, 1, "faces")
    b.wire(f_sup, all_faces, 2, "faces")
    b.wire(f_ret, all_faces, 3, "faces")
    b.wire(mk, all_faces, 4, "faces")

    # Mesh settings (padded blockMesh 0.25 m + snappyHexMesh with interior point (0.5, 2.0, 1.5))
    bm_min = b.point_3d("-0.25", "-0.25", "-0.25", 1960, 940, nick="Box Min")
    bm_max = b.point_3d("4.25", "4.25", "3.25", 1960, 1100, nick="Box Max")
    bm = b.comp("BF BlockMesh Settings", 2240, 1020, nick="BlockMesh")
    b.wire(bm_min, bm, "_min_pt")
    b.wire(bm_max, bm, "_max_pt")
    b.attach_inputs(bm, [("_cell_size_", b.panel("0.25", 2120, 1070))], gap_x=42.0)

    loc_pt = b.point_3d("0.5", "2.0", "1.5", 2240, 1240, nick="Inside Point")
    snappy = b.comp("BF SnappyHexMesh Settings", 2560, 1080, nick="SnappyHexMesh")
    b.wire(bm, snappy, "block_mesh_", "block_mesh")
    b.wire(loc_pt, snappy, "loc_in_mesh_")
    b.attach_inputs(snappy, [("_n_procs_", b.panel("4", 2420, 1160))], gap_x=42.0)

    mdl = b.comp("BF Model", 2880, 660, nick="BF Office Model")
    b.wire(all_faces, mdl, "faces_", "R")
    b.flatten(mdl, "faces_")
    b.wire(snappy, mdl, "mesh_settings_", "mesh_settings")
    b.attach_inputs(mdl, [
        ("_study_type_", b.panel("indoor", 2720, 720)),
        ("_name_", b.panel("indoor_carbonfly_hb_energy", 2650, 765, width=185)),
    ], gap_x=46.0)
    b.end_stage()

    # ------------------------------------------------------------------
    # Stage 3: HB-Energy SQL Coupling, Carbonfly Physics & WSL2 Solver
    # ------------------------------------------------------------------
    b.begin_stage(
        "3 :: HB-Energy 热边界耦合与 Carbonfly 多组分求解",
        "BF Apply HB Energy SQL 读取阶段 1 生成的 eplusout.sql（7 月 21 日 15:00，HOY=4839），将全部 7 面围护内表面温度自动写入 WallBC；\n"
        "待机状态（Apply SQL = False）下无损透传模型以供几何与边界预览；实算时依次开启 Apply SQL、Write Case 与 Run Solver。",
        color_key="solve",
    )
    apply_sql = b.comp("BF Apply HB Energy SQL", 340, 220, nick="Apply HB SQL")
    b.wire(mdl, apply_sql, "_model", "model", faint=True)
    b.wire(osm, apply_sql, "_sql_file", "sql", faint=True)
    b.attach_inputs(apply_sql, [
        ("_hoy_", b.panel("4839", 180, 210)),
        ("_side_", b.panel("inside", 180, 250)),
        ("_apply_airflow_", b.toggle("Apply Airflow", False, 150, 295)),
        ("_run", b.toggle("Apply SQL", False, 150, 345)),
    ], gap_x=48.0)
    b.attach_report(apply_sql, nick="SQL Coupling", width=250, height=96)

    cf_props = b.comp("BF Carbonfly Properties", 760, 220, nick="Carbonfly Props")
    b.wire(apply_sql, cf_props, "_model", "model")
    b.attach_inputs(cf_props, [
        ("_sim_mode_", b.panel("steady", 600, 120)),
        ("_solver_mode_", b.panel("multicomponent", 560, 160, width=116)),
        ("_amb_co2_ppm_", b.panel("400", 600, 200)),
        ("_amb_temp_c_", b.panel("24.0", 600, 240)),
        ("_radiation_", b.toggle("P1 Radiation", True, 580, 285)),
        ("_turbulence_", b.panel("RNGkEpsilon", 570, 330, width=106)),
        ("_end_time_", b.slider("End Time", 800, 100, 2000, 0, 500, 375)),
        ("_delta_t_", b.panel("1.0", 600, 420)),
        ("_write_int_", b.panel("200", 600, 460)),
    ], gap_x=46.0)

    viz_bc = b.comp("BF Visualize by BC", 1140, 120, nick="Viz by BC")
    b.wire(cf_props, viz_bc, "_bf_objs", "model")

    val = b.comp("BF Validate Model", 1140, 290, nick="Validate")
    b.wire(cf_props, val, "_model", "model")
    b.attach_inputs(val, [("_validate", b.toggle("Validate", True, 990, 315))], gap_x=44.0)
    b.attach_report(val, nick="Validation", width=250, height=92)

    run_cf = b.comp("BF Run Carbonfly", 1140, 500, nick="Run Carbonfly")
    b.wire(cf_props, run_cf, "_model", "model")
    b.attach_inputs(run_cf, [
        ("_run_mesh_", b.toggle("Run Mesh", True, 980, 495)),
        ("_stage_", b.toggle("Stage ext4", True, 980, 535)),
        ("_write", b.toggle("Write Case", False, 980, 575)),
        ("run_", b.toggle("Run Solver", False, 980, 615)),
    ], gap_x=44.0)
    b.attach_report(run_cf, nick="Solver Report", width=260, height=110)

    chk = b.comp("BF Check Mesh", 1140, 740, nick="Check Mesh")
    b.wire(run_cf, chk, "_case_dir", "case_dir", faint=True)
    b.attach_inputs(chk, [("_run", b.toggle("Check Mesh", False, 980, 775))], gap_x=44.0)
    b.attach_report(chk, nick="Mesh Quality", width=250, height=96)
    b.end_stage()

    # ------------------------------------------------------------------
    # Stage 4: Decoupled Post-Processing, EN 16798-1 IAQ & Gagge Comfort
    # ------------------------------------------------------------------
    b.begin_stage(
        "4 :: 解耦切片采样、EN 16798-1 IAQ 与 Gagge 热舒适",
        "求解完成后启用 Run Post，通过 Slice Plane 切换竖向中心剖面（x=2.0 m，贯穿南窗、送回风口与呼气羽流）\n"
        "或坐姿呼吸带水平切面（z=1.18 m），由 BF Carbonfly IAQ Comfort 统一换算 CO2 ppmv 与双节点 SET/PMV。",
        color_key="post",
    )
    msh_vert = _plane_probe_mesh(
        b, "2.0", "0.05", "0.05", "3.9", "2.9", "40", "30", "YZ Plane", 220, 140,
        slider_axis="X", slider_cfg=("Slice X (m)", 2.0, 0.2, 3.8, 2),
    )
    msh_horiz = _plane_probe_mesh(
        b, "0.05", "0.05", "1.18", "3.9", "3.9", "32", "32", "XY Plane", 220, 420,
        slider_axis="Z", slider_cfg=("Slice Z (m)", 1.18, 0.2, 2.8, 2),
    )
    sf_slice = b.stream_filter(1020, 260, n_streams=2, nick="Slice Plane")
    slice_vl = b.value_list("Plane", [("0: Vertical YZ (x=2.0)", "0"), ("1: Breathing XY (z=1.18)", "1")], 0, 800, 220)
    b.wire(slice_vl, sf_slice, "G")
    b.wire(msh_vert, sf_slice, "0", "M")
    b.wire(msh_horiz, sf_slice, "1", "M")

    pg = b.comp("BF Post Probe Grid", 1280, 260, nick="Probe Grid")
    b.wire(sf_slice, pg, "_geo", "S")
    b.attach_inputs(pg, [
        ("_name_", b.panel("office_slice", 1140, 280)),
        ("_fields_", b.panel("U\nT\nCO2", 1140, 325, width=84, height=84)),
    ], gap_x=44.0)

    rpp = b.comp("BF Run PostProcess", 1600, 260, nick="Run PostProcess")
    b.wire(run_cf, rpp, "_case_dir", "solution", faint=True)
    b.wire(pg, rpp, "samplers_", "probe_cloud")
    b.attach_inputs(rpp, [("_run", b.toggle("Run Post", False, 1450, 320))], gap_x=46.0)

    field_vl = b.value_list(
        "CFD Field",
        [("Velocity (U)", '"U"'), ("Air Temp (C)", '"T_C"'), ("CO2 (mass frac)", '"CO2"')],
        0, 1820, 150,
    )
    ld_res = b.comp("BF Load Probe Result", 2080, 180, nick="Load Probe")
    b.wire(rpp, ld_res, "_probe_result", "result_json")
    b.attach_inputs(ld_res, [
        ("_field_", field_vl),
        ("vector_scale_", b.slider("Arrow Scale", 0.25, 0.0, 1.0, 2, 1800, 220)),
        ("color_mode_", b.panel("1", 1860, 270)),
    ], gap_x=48.0)

    iaq_vl = b.value_list("IAQ Standard", _IAQ_STD_ITEMS, 0, 1820, 440)
    iaq = b.comp("BF Carbonfly IAQ Comfort", 2080, 490, nick="IAQ & Gagge")
    b.wire(rpp, iaq, "_probe_result", "result_json", faint=True)
    b.attach_inputs(iaq, [
        ("_iaq_std_", iaq_vl),
        ("_outdoor_co2_", b.panel("400", 1880, 480)),
        ("_rh_", b.panel("50", 1880, 515)),
        ("_met_", b.panel("1.2", 1880, 550)),
        ("_clo_", b.panel("0.5", 1880, 585)),
        ("_position_", b.panel("sitting", 1880, 620)),
        ("co2_unit_", b.panel("mass_fraction", 1840, 655, width=106)),
    ], gap_x=48.0)
    b.attach_report(iaq, nick="IAQ / Gagge Report", width=260, height=110)
    b.end_stage()

    # ------------------------------------------------------------------
    # Stage 5: Ladybug Tools Visualization
    # ------------------------------------------------------------------
    b.begin_stage(
        "5 :: Ladybug Tools 空间可视化",
        "默认显示 0（Model BCs，打开文件即可核验南窗、吊顶送回风口与 LOD0 人体）；\n"
        "后处理完成后切换至 1（速度/温度切片）或 2（CO2 ppm / Gagge SET / PMV）。",
        color_key="preview",
    )
    cr = b.comp("LB Color Range", 240, 400)
    b.attach_inputs(cr, [("_index_", b.panel("1", 140, 400))], gap_x=40.0)
    lp = b.comp("LB Legend Parameters", 480, 400)
    b.wire(cr, lp, "colors_", "colors")
    b.wire(lp, ld_res, "legend_par_", "leg_par", faint=True)
    b.wire(lp, iaq, "legend_par_", "leg_par", faint=True)

    layer_vl = b.value_list(
        "Preview Layer",
        [
            ("0: Model BCs", "0"),
            ("1: CFD Slice (U / T / CO2)", "1"),
            ("2: Carbonfly IAQ / Gagge", "2"),
        ],
        0, 200, 170,
    )
    sf_vis = b.stream_filter(520, 200, n_streams=3, nick="Layer")
    b.wire(layer_vl, sf_vis, "G")
    b.wire(viz_bc, sf_vis, "0", "vis_set", faint=True)
    b.wire(ld_res, sf_vis, "1", "vis_set", faint=True)
    b.wire(iaq, sf_vis, "2", "vis_set", faint=True)

    ds_vl = b.value_list(
        "IAQ / Comfort Metric",
        [("CO2 (ppm)", "0"), ("SET (C)", "1"), ("PMV (Gagge)", "2"), ("T_skin (C)", "3")],
        0, 600, 380,
    )
    vis = b.comp("LB Preview VisualizationSet", 880, 220)
    b.wire(sf_vis, vis, "_vis_set", "S")
    b.wire(ds_vl, vis, "data_set_")
    b.end_stage()

    return b.save(EXAMPLES / "02_indoor_carbonfly_co2_and_hb_energy.gh")


def build_workflow_03():
    """Workflow 03: Closed-loop HB-Radiance + UMCF Microclimate + Outdoor Solar MRT UTCI."""
    b = CanvasBuilder(
        "Butterfly-Next 综合工作流 03 · 室外 UMCF 微气候与 HB-Radiance 短波辐射耦合",
        "4.0×4.0×3.0 m 室外独立亭体与草地庭院：HB-Radiance（HB Annual Irradiance）计算 7 月 21 日午后 6 个外表面短波辐照度，"
        "直接经 BF Apply HB Radiance 注入 UMCF solarLoadProperties 驱动草地与植被冠层蒸散冷却，并结合 LB Outdoor Solar MRT 评估行人空间 UTCI。",
    )

    # ------------------------------------------------------------------
    # Stage 1: Honeybee Radiance Site & Solar Irradiance Simulation
    # ------------------------------------------------------------------
    b.begin_stage(
        "1 :: Honeybee Radiance 场地建模与太阳辐照度模拟",
        "将亭体 5 个受晒外立面/屋顶与周边 32×32 m 庭院地面构建为 6 张命名 HB Face 并生成表面传感器网格；\n"
        "运行时先开启 Run Radiance，HB Annual Irradiance 输出各面 .ill 文件并直接送入下游 BF Apply HB Radiance。",
        color_key="geo",
    )
    # 6 explicit surfaces matching both HB-Radiance and Butterfly patch identifiers
    g_srf = b.planar_rect_surface("XY Plane", ("0", "0", "0"), "-16 To 16", "-16 To 16", 290, 120, nick="Ground Srf", preview=False)
    r_srf = b.planar_rect_surface("XY Plane", ("0", "0", "3"), "-2 To 2", "-2 To 2", 290, 290, nick="Roof Srf", preview=False)
    s_srf = b.planar_rect_surface("XZ Plane", ("0", "-2", "0"), "-2 To 2", "0 To 3", 290, 460, nick="South Srf", preview=False)
    n_srf = b.planar_rect_surface("XZ Plane", ("0", "2", "0"), "-2 To 2", "0 To 3", 290, 630, nick="North Srf", preview=False)
    w_srf = b.planar_rect_surface("YZ Plane", ("-2", "0", "0"), "-2 To 2", "0 To 3", 290, 800, nick="West Srf", preview=False)
    e_srf = b.planar_rect_surface("YZ Plane", ("2", "0", "0"), "-2 To 2", "0 To 3", 290, 970, nick="East Srf", preview=False)

    # Honeybee Faces (exact identifiers match Butterfly patch names)
    hb_g = b.comp("HB Face", 740, 120, nick="HB ground", preview=False)
    b.wire(g_srf, hb_g, "_geo", "S")
    b.attach_inputs(hb_g, [
        ("_name_", b.panel("ground", 600, 110)),
        ("_type_", b.panel("RoofCeiling", 580, 145)),
        ("_bc_", b.panel("Outdoors", 600, 180)),
    ], gap_x=40.0)

    pav_specs = [
        (r_srf, "pavilion_roof", "RoofCeiling", 290),
        (s_srf, "pavilion_south", "Wall", 460),
        (n_srf, "pavilion_north", "Wall", 630),
        (w_srf, "pavilion_west", "Wall", 800),
        (e_srf, "pavilion_east", "Wall", 970),
    ]
    hb_pavs = []
    for srf_c, pname, ftype, py in pav_specs:
        # XZ and YZ construction planes face south and east. Offset the two
        # opposing sensor grids into the exterior without moving the CFD faces.
        if pname in ("pavilion_north", "pavilion_west"):
            outward = b.comp("Flip", 395, py, nick="Flip " + pname[9:].title(), preview=False)
            b.wire(srf_c, outward, "S", "S")
            srf_c = outward
        hf = b.comp("HB Face", 740, py, nick="HB " + pname, preview=False)
        b.wire(srf_c, hf, "_geo", "S")
        b.attach_inputs(hf, [
            ("_name_", b.panel(pname, 580, py + 15, width=116)),
            ("_type_", b.panel(ftype, 600, py + 50)),
        ], gap_x=40.0)
        hb_pavs.append(hf)

    m_hbf = b.merge_comp(1040, 480, 6, nick="All HB Faces")
    b.wire(hb_g, m_hbf, 0, "faces")
    for idx, hf in enumerate(hb_pavs):
        b.wire(hf, m_hbf, idx + 1, "faces")

    hb_mdl = b.comp("HB Model", 1300, 480, nick="HB Site Model", preview=False)
    b.wire(m_hbf, hb_mdl, "faces_", "R")
    b.attach_inputs(hb_mdl, [("_name_", b.panel("outdoor_umcf_rad", 1140, 540, width=130))], gap_x=42.0)

    # Sensor Grids: ground (2.0 m, offset 0.1) + 5 grafted pavilion faces (1.0 m, offset 0.05)
    sg_g = b.comp("HB Sensor Grid from Faces", 1040, 120, nick="Ground Grid", preview=False)
    b.wire(hb_g, sg_g, "_hb_objs", "faces")
    b.attach_inputs(sg_g, [
        ("_grid_size", b.panel("2.0", 900, 120)),
        ("_offset_", b.panel("0.1", 900, 155)),
        ("_face_type_", b.panel("All", 900, 190)),
    ], gap_x=40.0)

    m_pav_hb = b.merge_comp(1040, 760, 5, nick="Pavilion HB")
    for idx, hf in enumerate(hb_pavs):
        b.wire(hf, m_pav_hb, idx, "faces", faint=True)

    sg_p = b.comp("HB Sensor Grid from Faces", 1300, 760, nick="Pavilion Grids", preview=False)
    b.wire(m_pav_hb, sg_p, "_hb_objs", "R")
    sg_p.Params.Input[0].DataMapping = bne.gh.Kernel.GH_DataMapping.Graft
    b.attach_inputs(sg_p, [
        ("_grid_size", b.panel("1.0", 1160, 760)),
        ("_offset_", b.panel("0.05", 1160, 795)),
        ("_face_type_", b.panel("All", 1160, 830)),
    ], gap_x=40.0)

    m_grids = b.merge_comp(1580, 320, 2, nick="All Grids")
    b.wire(sg_g, m_grids, 0, "grid")
    b.wire(sg_p, m_grids, 1, "grid")
    b.flatten(m_grids, "R", is_input=False)

    assign_g = b.comp("HB Assign Grids and Views", 1840, 440, nick="Assign Grids", preview=False)
    b.wire(hb_mdl, assign_g, "_model", "model")
    b.wire(m_grids, assign_g, "grids_", "R")

    # Weather (Beijing Jul 21, 12:00-14:00) -> HB Wea From EPW -> HB Annual Irradiance
    epw_panel = b.panel(DEFAULT_BEIJING_EPW, 1360, 980, nick="Beijing EPW", width=250, height=58, multiline=True)
    ap_rad = b.comp("LB Analysis Period", 1560, 1140, nick="Jul 21 Noon")
    b.attach_inputs(ap_rad, [
        ("_start_month_", b.panel("7", 1420, 1080)),
        ("_start_day_", b.panel("21", 1420, 1110)),
        ("_start_hour_", b.panel("12", 1420, 1140)),
        ("_end_month_", b.panel("7", 1420, 1170)),
        ("_end_day_", b.panel("21", 1420, 1200)),
        ("_end_hour_", b.panel("14", 1420, 1230)),
    ], gap_x=42.0)

    wea_c = b.comp("HB Wea From EPW", 1860, 1020, nick="Summer Wea")
    b.wire(epw_panel, wea_c, "_epw_file")
    b.wire(ap_rad, wea_c, "hoys_", "hoys")

    rad_rec = b.comp("HB Annual Irradiance", 2200, 560, nick="Run Radiance")
    b.wire(assign_g, rad_rec, "_model", "model")
    b.wire(wea_c, rad_rec, "_wea", "wea")
    b.attach_inputs(rad_rec, [
        ("visible_", b.toggle("Solar (False)", False, 2000, 580)),
        ("radiance_par_", b.panel("-ab 2 -ad 1024 -lw 0.001", 1960, 630, width=185)),
        ("_run", b.toggle("Run Radiance", False, 2000, 680)),
    ], gap_x=48.0)
    b.attach_report(rad_rec, nick="Radiance Report", width=250, height=100)
    b.end_stage()

    # ------------------------------------------------------------------
    # Stage 2: Wind Tunnel, UMCF Grass/Vegetation & HB-Radiance Coupling
    # ------------------------------------------------------------------
    b.begin_stage(
        "2 :: 风洞域、UMCF 地表植被属性与 Radiance 辐射耦合",
        "以同源 5 张亭体表面建立 COST 732 风洞（西风 4.0 m/s、夏季 30.0 °C、比湿 0.015 kg/kg）及草地/冠层植被特性；\n"
        "BF Apply HB Radiance 直接接收 HB Annual Irradiance.results 的 6 份 .ill 文件（索引 1 = 13:30）并填充 solarLoadProperties。",
        color_key="mesh",
    )
    bf_pavs = []
    for idx, (srf_c, pname, ftype, _) in enumerate(pav_specs):
        py = 120 + idx * 145
        bf_type = "Roof" if ftype == "RoofCeiling" else "Building"
        bf_f = b.comp("BF Face", 280, py, nick="BF " + pname)
        b.wire(srf_c, bf_f, "_geo", "S", faint=True)
        b.attach_inputs(bf_f, [
            ("_name_", b.panel(pname, 120, py - 15, width=116)),
            ("_type_", b.panel(bf_type, 140, py + 20)),
            ("_refine_min_", b.panel("1", 140, py + 55)),
            ("_refine_max_", b.panel("2", 140, py + 90)),
        ], gap_x=40.0)
        bf_pavs.append(bf_f)

    m_bfp = b.merge_comp(560, 380, 5, nick="Pavilion Faces")
    for idx, bf_f in enumerate(bf_pavs):
        b.wire(bf_f, m_bfp, idx, "faces")

    # Summer ABL Inlet (Beijing Jul 21 afternoon: 4.0 m/s West wind, 30.0 C, w=0.015 kg/kg)
    abl = b.comp("BF ABL Inlet", 560, 740, nick="Summer ABL")
    b.attach_inputs(abl, [
        ("_wind_speed_", b.slider("Uref (m/s)", 4.0, 1.0, 10.0, 1, 340, 650)),
        ("_wind_dir_", b.panel("270", 420, 695)),
        ("_ref_height_", b.panel("10.0", 420, 730)),
        ("_z0_", b.panel("0.1", 420, 765)),
        ("_ground_z_", b.panel("0.0", 420, 800)),
        ("_temp_c_", b.panel("30.0", 420, 835)),
        ("_humidity_", b.panel("0.015", 420, 870)),
    ], gap_x=44.0)

    wt = b.comp("BF Wind Tunnel", 920, 460, nick="Wind Tunnel")
    b.wire(m_bfp, wt, "_faces", "R")
    b.wire(abl, wt, "wind_", "bc")
    b.attach_inputs(wt, [("_cell_size_", b.slider("CellSize (m)", 1.5, 0.8, 3.0, 1, 690, 540))], gap_x=46.0)

    shm = b.comp("BF SnappyHexMesh Settings", 1240, 560, nick="SnappyHexMesh")
    b.wire(wt, shm, "block_mesh_", "block_mesh")
    b.wire(wt, shm, "loc_in_mesh_", "loc_in_mesh")

    mdl = b.comp("BF Model", 1560, 460, nick="UMCF Base Model")
    b.wire(wt, mdl, "faces_", "faces")
    b.wire(shm, mdl, "mesh_settings_", "mesh_settings")
    b.attach_inputs(mdl, [
        ("_study_type_", b.panel("umcf", 1420, 520)),
        ("_name_", b.panel("outdoor_umcf_hb_radiance", 1360, 565, width=185)),
    ], gap_x=44.0)

    # UMCF Grass + Vegetation Canopy on ground
    sp_g = b.comp("BF UMCF Surface Props", 1240, 820, nick="Grass Ground")
    b.attach_inputs(sp_g, [
        ("_patches", b.panel("ground", 1100, 800)),
        ("_land_cover_", b.panel("grass", 1100, 840)),
        ("_grass_height_", b.panel("0.1", 1100, 880)),
        ("_lai_", b.panel("2.0", 1100, 920)),
        ("_moisture_", b.panel("0.5", 1100, 960)),
    ], gap_x=42.0)

    veg = b.comp("BF UMCF Vegetation", 1240, 1080, nick="Canopy Veg")
    b.attach_inputs(veg, [
        ("_patches_", b.panel("ground", 1100, 1040)),
        ("_height_", b.panel("6.0", 1100, 1080)),
        ("_lai_", b.panel("3.0", 1100, 1120)),
        ("_cd_", b.panel("0.2", 1100, 1160)),
        ("_moisture_", b.panel("0.8", 1100, 1200)),
    ], gap_x=42.0)

    m_feat = b.merge_comp(1560, 920, 2, nick="UMCF Features")
    b.wire(sp_g, m_feat, 0, "feature")
    b.wire(veg, m_feat, 1, "feature")

    umcf_p = b.comp("BF UMCF Properties", 1900, 520, nick="UMCF Props")
    b.wire(mdl, umcf_p, "_model", "model")
    b.wire(m_feat, umcf_p, "features_", "R")
    turbulence = b.comp("BF Turbulence Model", 1680, 1130)
    b.attach_inputs(turbulence, [
        ("_model_", b.panel("KEpsilon", 1440, 1060)),
        ("_wall_treatment_", b.panel("atm_rough_wall", 1440, 1110, width=146)),
        ("nut_max_coeff_", b.panel("1e6", 1440, 1160)),
    ])
    b.wire(turbulence, umcf_p, "turbulence_", "turbulence")
    b.attach_inputs(umcf_p, [
        ("_init_humidity_", b.panel("0.015", 1740, 480)),
        ("_ref_temp_c_", b.panel("30.0", 1740, 520)),
        ("_end_time_", b.slider("EndTime", 400, 20, 500, 0, 1680, 565)),
        ("_n_procs_", b.panel("1", 1740, 615)),
        ("humidity_reference_", b.panel("inlet_xmin", 1740, 800)),
    ], gap_x=46.0)

    apply_rad = b.comp("BF Apply HB Radiance", 2260, 520, nick="Apply Radiance")
    b.wire(umcf_p, apply_rad, "_model", "model")
    b.wire(rad_rec, apply_rad, "_res_file", "results", faint=True)
    b.attach_inputs(apply_rad, [
        ("_patches_", b.panel(
            "ground\npavilion_roof\npavilion_south\npavilion_north\npavilion_west\npavilion_east",
            2040, 440, nick="Target Patches", width=152, height=140,
        )),
        ("_hoy_", b.panel("1", 2120, 580)),
        ("_apply_umcf_", b.toggle("Apply UMCF Solar", True, 2080, 625)),
    ], gap_x=46.0)
    b.attach_report(apply_rad, nick="Radiance Coupling", width=250, height=96)
    b.end_stage()

    # ------------------------------------------------------------------
    # Stage 3: Validate, Run UMCF Solver & Check Mesh
    # ------------------------------------------------------------------
    b.begin_stage(
        "3 :: 模型检核、UMCF 微气候求解与网格检查",
        "BF Visualize by BC 与 BF Validate Model 在未求解时即可检验 6 面辐射边界与风洞拓扑；\n"
        "完成阶段 1 的 HB Annual Irradiance 后，开启 Write Case 与 Run UMCF 执行 urbanMicroclimate 求解。",
        color_key="solve",
    )
    viz_bc = b.comp("BF Visualize by BC", 280, 120, nick="Viz by BC")
    b.wire(apply_rad, viz_bc, "_bf_objs", "model", faint=True)

    lbl = b.comp("BF Label Faces", 280, 270, nick="Label Faces", preview=False)
    b.wire(apply_rad, lbl, "_bf_objs", "model", faint=True)

    val = b.comp("BF Validate Model", 280, 420, nick="Validate")
    b.wire(apply_rad, val, "_model", "model", faint=True)
    b.attach_inputs(val, [("_validate", b.toggle("Validate", True, 120, 450))], gap_x=44.0)
    b.attach_report(val, nick="Validation", width=250, height=92)

    run_u = b.comp("BF Run UMCF", 280, 620, nick="Run UMCF")
    b.wire(apply_rad, run_u, "_model", "model", faint=True)
    b.attach_inputs(run_u, [
        ("_write", b.toggle("Write Case", False, 120, 610)),
        ("run_", b.toggle("Run UMCF", False, 120, 660)),
    ], gap_x=44.0)
    b.attach_report(run_u, nick="UMCF Report", width=260, height=110)

    chk = b.comp("BF Check Mesh", 280, 860, nick="Check Mesh")
    b.wire(run_u, chk, "_case_dir", "case_dir", faint=True)
    b.attach_inputs(chk, [("_run", b.toggle("Check Mesh", False, 120, 890))], gap_x=44.0)
    b.attach_report(chk, nick="Mesh Quality", width=250, height=96)
    b.end_stage()

    # ------------------------------------------------------------------
    # Stage 4: Pedestrian Sampling, LB Outdoor Solar MRT & Spatial UTCI
    # ------------------------------------------------------------------
    b.begin_stage(
        "4 :: 行人高度采样、Ladybug 太阳 MRT 与空间 UTCI",
        "对距地 1.5 m 的 48×32 庭院网格解耦采样 U/T/w，并由同一份北京 EPW 经 LB Outdoor Solar MRT 计算 7 月 21 日 13:00\n"
        "太阳平均辐射温度（63.07 °C）直接驱动 BF Spatial UTCI，完整闭合室外热舒适链路。",
        color_key="post",
    )
    ped_mesh = _plane_probe_mesh(b, "-10", "-10", "0", "30", "20", "48", "32", "XY Plane", 220, 160)
    pg = b.comp("BF Post Probe Grid", 1040, 160, nick="Pedestrian Grid")
    b.wire(ped_mesh, pg, "_geo", "M")
    b.attach_inputs(pg, [
        ("_name_", b.panel("pedestrian_xy", 880, 150)),
        ("_fields_", b.panel("U\nT\nw", 880, 195, width=84, height=84)),
        ("_offset_", b.slider("Height (m)", 1.5, 0.5, 6.0, 1, 780, 275)),
    ], gap_x=46.0)

    rpp = b.comp("BF Run PostProcess", 1380, 160, nick="Run PostProcess")
    b.wire(run_u, rpp, "_case_dir", "solution", faint=True)
    b.wire(pg, rpp, "samplers_", "probe_cloud")
    b.attach_inputs(rpp, [("_run", b.toggle("Run Post", False, 1220, 220))], gap_x=46.0)

    fld_vl = b.value_list(
        "UMCF Field",
        [
            ("Horizontal Wind (Uxy)", '"Uxy"'),
            ("Wind Speed (U)", '"U"'),
            ("Air Temp (C)", '"T_C"'),
            ("Specific Humidity (w)", '"w"'),
        ],
        0, 1620, 140,
    )
    lpr = b.comp("BF Load Probe Result", 1900, 160, nick="Load Probe")
    b.wire(rpp, lpr, "_probe_result", "result_json")
    b.attach_inputs(lpr, [
        ("_field_", fld_vl),
        ("vector_scale_", b.panel("0.14", 1740, 220)),
        ("color_mode_", b.panel("1", 1740, 260)),
    ], gap_x=48.0)

    # LB Import EPW -> LB Apply Analysis Period -> LB Outdoor Solar MRT -> List Item (13:00) -> BF Spatial UTCI
    imp_epw = b.comp("LB Import EPW", 440, 560, nick="Import EPW")
    b.wire(epw_panel, imp_epw, "_epw_file", faint=True)

    ap_ta = b.comp("LB Apply Analysis Period", 820, 480, nick="Ta Period")
    b.wire(imp_epw, ap_ta, "_data", "dry_bulb_temperature")
    b.wire(ap_rad, ap_ta, "_period", "period", faint=True)

    ap_dnr = b.comp("LB Apply Analysis Period", 820, 610, nick="DNR Period")
    b.wire(imp_epw, ap_dnr, "_data", "direct_normal_rad")
    b.wire(ap_rad, ap_dnr, "_period", "period", faint=True)

    ap_dhr = b.comp("LB Apply Analysis Period", 820, 740, nick="DHR Period")
    b.wire(imp_epw, ap_dhr, "_data", "diffuse_horizontal_rad")
    b.wire(ap_rad, ap_dhr, "_period", "period", faint=True)

    ap_hir = b.comp("LB Apply Analysis Period", 820, 870, nick="HIR Period")
    b.wire(imp_epw, ap_hir, "_data", "horizontal_infrared_rad")
    b.wire(ap_rad, ap_hir, "_period", "period", faint=True)

    smrt = b.comp("LB Outdoor Solar MRT", 1220, 620, nick="Outdoor Solar MRT")
    b.wire(imp_epw, smrt, "_location", "location")
    b.wire(ap_ta, smrt, "_surface_temp", "data")
    b.wire(ap_dnr, smrt, "_dir_norm_rad", "data")
    b.wire(ap_dhr, smrt, "_diff_horiz_rad", "data")
    b.wire(ap_hir, smrt, "_horiz_infrared", "data")
    b.attach_inputs(smrt, [("_run", b.toggle("Calc MRT", True, 1060, 740))], gap_x=44.0)

    dec_mrt = b.comp("LB Deconstruct Data", 1500, 620, nick="MRT Values")
    b.wire(smrt, dec_mrt, "_data", "mrt")

    pick_mrt = b.comp("List Item", 1740, 620, nick="13:00 MRT")
    b.wire(dec_mrt, pick_mrt, "L", "values")
    b.attach_inputs(pick_mrt, [("i", b.panel("1", 1620, 665))], gap_x=40.0)

    utci = b.comp("BF Spatial UTCI", 2060, 560, nick="Spatial UTCI")
    b.wire(lpr, utci, "_probe_result", "result")
    b.wire(pick_mrt, utci, "_mrt_c_", "i")
    b.attach_inputs(utci, [("_wind_factor_", b.panel("1.5", 1900, 620))], gap_x=44.0)
    b.attach_report(utci, nick="UTCI Report", width=250, height=100)
    b.end_stage()

    # ------------------------------------------------------------------
    # Stage 5: Ladybug Tools Visualization
    # ------------------------------------------------------------------
    b.begin_stage(
        "5 :: Ladybug Tools 空间可视化",
        "默认显示 0（Model BCs，打开文件即可预览 6 面辐射亭体与风洞边界）；\n"
        "求解并后处理完成后切换至 1（风速/气温/比湿切片）或 2（空间 UTCI / 相对湿度）。",
        color_key="preview",
    )
    cr = b.comp("LB Color Range", 240, 400)
    b.attach_inputs(cr, [("_index_", b.panel("1", 140, 400))], gap_x=40.0)
    lp = b.comp("LB Legend Parameters", 480, 400)
    b.wire(cr, lp, "colors_", "colors")
    b.wire(lp, lpr, "legend_par_", "leg_par", faint=True)
    b.wire(lp, utci, "legend_par_", "leg_par", faint=True)

    layer_vl = b.value_list(
        "Preview Layer",
        [
            ("0: Model BCs", "0"),
            ("1: UMCF Field (Uxy / T / w)", "1"),
            ("2: Spatial UTCI / RH", "2"),
        ],
        0, 200, 170,
    )
    sf_vis = b.stream_filter(520, 200, n_streams=3, nick="Layer")
    b.wire(layer_vl, sf_vis, "G")
    b.wire(viz_bc, sf_vis, "0", "vis_set", faint=True)
    b.wire(lpr, sf_vis, "1", "vis_set", faint=True)
    b.wire(utci, sf_vis, "2", "vis_set", faint=True)

    met_vl = b.value_list(
        "UTCI Metric",
        [("UTCI (C)", '"Universal Thermal Climate Index"'), ("Relative Humidity (%)", '"Relative Humidity"')],
        0, 600, 380,
    )
    vis = b.comp("LB Preview VisualizationSet", 880, 220)
    b.wire(sf_vis, vis, "_vis_set", "S")
    b.wire(met_vl, vis, "data_set_")
    b.end_stage()

    return b.save(EXAMPLES / "03_outdoor_umcf_microclimate_and_radiance.gh")


if __name__ == "__main__":
    p2 = build_workflow_02()
    p3 = build_workflow_03()
    print("Built:", p2, p3)
