# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for umcf-tut-05.

Targets ``examples/grasshopper/umcf_tutorials/05_windAroundBuildings_CFDHAM.gh``
(UMCF official tutorial replica 05: 3D urban district wind environment with
``snappyHexMesh`` and dual-layer extruded porous solid HAM coupling via
``BF HAM Material`` + ``BF HAM Set`` ``UrbanDistrict`` preset, zero duplicate
geometry wiring, ``buildings_refined.stl`` + ``ground_refined.stl`` native
Rhino meshes via ``BF Face`` + ``BF BlockMesh Settings`` (480 x 420 x 150 m,
15.0 m cells) + ``BF SnappyHexMesh Settings`` (LocationInMesh = (1, 1, 1)),
``BF UMCF Weather`` (5.0 m/s, 270 deg), ``BF UMCF Properties`` routing to
``bfUrbanHAM`` (60 air iterations, 1 h, 100 s solid step, 60 m high-altitude
damping, coarse grid), ``BF Run UMCF`` + ``BF Check Mesh`` on region ``air``,
and decoupled Z = 1.5 m pedestrian-height 100 x 72 XY-plane sampling over
X in [0, 250] m, Y in [0, 180] m via ``BF Post Probe Grid`` ->
``BF Probe Series`` -> ``List Item`` -> ``BF Load Probe Result`` ->
``LB Preview VisualizationSet``).

Reuses ``capture_gh_snippets.SnippetBuilder`` so every snippet has straight
horizontal port-aligned wires, zero bounding-box or Sunglasses overlaps, real
Rhino/SDK geometry on typed inputs, and zero spurious warning or error badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_umcf_tut_05 import build_umcf_tut_05_snippets
    build_umcf_tut_05_snippets("wiki/assets/umcf-tutorial-05-windaroundbuildings-cfdham")
"""
from __future__ import print_function

from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[2]
for _p in (
    REPO / "tools" / "example_builder",
    REPO / "tools" / "wiki_builder",
    REPO / "packages" / "butterfly-core",
    REPO / "packages" / "butterfly-openfoam",
    REPO / "packages" / "butterfly-grasshopper",
    REPO / "packages" / "butterfly-umcf",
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


def _shift_below_group(lower_objs, upper_objs, clearance=44.0):
    """Push ``lower_objs`` downward as a unit if they encroach on ``upper_objs``."""
    _, _, _, upper_bottom = _group_bounds(upper_objs)
    _, lower_top, _, _ = _group_bounds(lower_objs)
    delta = (upper_bottom + float(clearance)) - lower_top
    if delta > 0.0:
        _shift_group(lower_objs, 0.0, delta)


def _shift_right_of_group(right_objs, left_objs, clearance=52.0):
    """Push ``right_objs`` rightward as a unit if they encroach on ``left_objs``."""
    _, _, left_right, _ = _group_bounds(left_objs)
    right_left, _, _, _ = _group_bounds(right_objs)
    delta = (left_right + float(clearance)) - right_left
    if delta > 0.0:
        _shift_group(right_objs, delta, 0.0)


def _make_xy_probe_rhino_mesh(
    x0=0.0, x1=250.0, y0=0.0, y1=180.0, z=1.5, nx=100, ny=72
):
    """Build a real 100 x 72 Rhino Mesh on Z = 1.5 m matching the pedestrian probe grid."""
    mesh = rg.Mesh()
    dx = (x1 - x0) / float(nx)
    dy = (y1 - y0) / float(ny)
    for j in range(ny + 1):
        y = y0 + j * dy
        for i in range(nx + 1):
            x = x0 + i * dx
            mesh.Vertices.Add(x, y, float(z))
    stride = nx + 1
    for j in range(ny):
        for i in range(nx):
            a = j * stride + i
            mesh.Faces.AddFace(a, a + 1, a + stride + 1, a + stride)
    mesh.Normals.ComputeNormals()
    mesh.Compact()
    return mesh


def _make_xy_probe_surface(x0=0.0, x1=250.0, y0=0.0, y1=180.0, z=1.5):
    """Build a real Rhino planar Brep surface on Z = 1.5 m for Mesh Surface.S."""
    pln = rg.Plane(
        rg.Point3d(float(x0), float(y0), float(z)),
        rg.Vector3d(1.0, 0.0, 0.0),
        rg.Vector3d(0.0, 1.0, 0.0),
    )
    rect = rg.Rectangle3d(
        pln,
        rg.Interval(0.0, float(x1 - x0)),
        rg.Interval(0.0, float(y1 - y0)),
    )
    breps = rg.Brep.CreatePlanarBreps(rect.ToNurbsCurve(), 1e-4)
    return breps[0] if breps and len(breps) > 0 else rg.NurbsSurface.CreateFromCorners(
        rg.Point3d(x0, y0, z),
        rg.Point3d(x1, y0, z),
        rg.Point3d(x1, y1, z),
        rg.Point3d(x0, y1, z),
    ).ToBrep()


def _build_sample_sdk_objects():
    """Construct real Butterfly SDK objects so typed capsules carry valid data."""
    from ladybug_geometry.geometry3d.pointvector import Point3D

    from butterfly.result import ProbeResult
    from butterfly_grasshopper import hamutil
    import butterfly_umcf._extend_butterfly  # noqa: F401

    umcf_plans_dir = str(REPO / "examples" / "openfoam" / "umcf")
    if umcf_plans_dir not in sys.path:
        sys.path.insert(0, umcf_plans_dir)
    import plans as umcf_plans

    umcf_model = umcf_plans.build_model(
        "windAroundBuildings_CFDHAM", hours=1, fine=False, iterations=60
    )
    base_model = umcf_model.duplicate()
    base_model.identifier = "windAroundBuildings_CFDHAM"

    wx_obj = hamutil.weather(wind_speed=5.0, wind_dir=270.0, temp_offset=0.0)
    mb1 = hamutil.material(
        "buildings_layer1", "Hamstad5Brick", thickness=0.10, n_layers=10, expansion_ratio=1.2
    )
    mb2 = hamutil.material(
        "buildings_layer2", "Hamstad5Insulation", thickness=0.08, n_layers=4, expansion_ratio=1.0
    )
    ham_set_obj = hamutil.ham_set(
        preset="UrbanDistrict",
        wall_mats=[mb1, mb2],
        indoor_temp=22.0,
    )

    sample_pts = [Point3D(x, 90.0, 1.5) for x in (20.0, 125.0, 230.0)]
    sample_res = ProbeResult(
        "section",
        sample_pts,
        {
            "U": [[3.1, 0.2, 0.0], [1.4, -0.3, 0.1], [2.2, 0.1, -0.1]],
            "T": [286.1, 286.9, 286.5],
            "w": [0.00745, 0.00746, 0.00745],
        },
        time_step=3600.0,
    )
    return base_model, wx_obj, ham_set_obj, umcf_model, sample_res


def build_umcf_tut_05_snippets(output_dir):
    """Generate 4 port-aligned, zero-warning Grasshopper snippets for umcf-tut-05."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    bldg_mesh = bne.load_binary_stl_as_rhino_mesh(bne.UMCF_STLS / "buildings_refined.stl")
    ground_mesh = bne.load_binary_stl_as_rhino_mesh(bne.UMCF_STLS / "ground_refined.stl")
    probe_srf = _make_xy_probe_surface()
    probe_mesh = _make_xy_probe_rhino_mesh()
    base_model, wx_obj, ham_set_obj, umcf_model, sample_res = _build_sample_sdk_objects()

    # ------------------------------------------------------------------
    # Snippet 1: Native District Meshes, BF Face, BlockMesh/SnappyHexMesh & BF Model
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()

    # Lane A (Top): Buildings Mesh -> BF Face (buildings, Building, Refinement=2, Keep Mesh=True)
    f_bldg = s1.comp("BF Face", 520.0, 90.0, nick="buildings")
    m_bldg = s1.named_mesh("Buildings Mesh", bldg_mesh)
    p_bn = s1.compact_panel("buildings", width=74, height=17)
    p_bt = s1.compact_panel("Building", width=68, height=17)
    sl_ref = s1.slider("Refinement", 2, 1, 3, 0, 0, 0)
    t_bm = s1.toggle("Keep Mesh", True, 0, 0)
    s1.stack_inputs_aligned(f_bldg, [
        ("_geo", m_bldg),
        ("_name_", p_bn),
        ("_type_", p_bt),
        ("_refine_min_", sl_ref),
        ("_as_mesh_", t_bm),
    ], gap_x=50.0, min_gap_y=8.0)
    bldg_grp = [f_bldg, m_bldg, p_bn, p_bt, sl_ref, t_bm]

    # Lane B (Middle): Ground Mesh -> BF Face (ground, Ground, Keep Ground Mesh=True)
    f_gnd = s1.comp("BF Face", 520.0, 320.0, nick="ground")
    m_gnd = s1.named_mesh("Ground Mesh", ground_mesh)
    p_gn = s1.compact_panel("ground", width=66, height=17)
    p_gt = s1.compact_panel("Ground", width=66, height=17)
    t_gm = s1.toggle("Keep Ground Mesh", True, 0, 0)
    s1.stack_inputs_aligned(f_gnd, [
        ("_geo", m_gnd),
        ("_name_", p_gn),
        ("_type_", p_gt),
        ("_as_mesh_", t_gm),
    ], gap_x=50.0, min_gap_y=8.0)
    gnd_grp = [f_gnd, m_gnd, p_gn, p_gt, t_gm]
    _shift_below_group(gnd_grp, bldg_grp, clearance=48.0)

    # Merge District Faces right of both BF Faces
    f_right = max(float(_refresh_layout(f_bldg).Right), float(_refresh_layout(f_gnd).Right))
    mid_f_y = 0.5 * (float(_refresh_layout(f_bldg).Top) + float(_refresh_layout(f_gnd).Bottom))
    faces_m = s1.merge_comp(f_right + 76.0, mid_f_y - 24.0, 2, nick="District Faces")
    s1.wire(f_bldg, faces_m, 0, "faces")
    s1.wire(f_gnd, faces_m, 1, "faces")

    # Lane C (Bottom): Domain Min / Domain Max -> BF BlockMesh Settings + LocationInMesh -> BF SnappyHexMesh Settings
    p_min = s1.comp("Construct Point", 240.0, 620.0, nick="Domain Min", preview=False)
    pm_x = s1.compact_panel("-115", width=48, height=17)
    pm_y = s1.compact_panel("-120", width=48, height=17)
    pm_z = s1.compact_panel("0", width=40, height=17)
    s1.stack_inputs_aligned(p_min, [("X", pm_x), ("Y", pm_y), ("Z", pm_z)], gap_x=38.0, min_gap_y=6.0)
    pmin_grp = [p_min, pm_x, pm_y, pm_z]

    p_max = s1.comp("Construct Point", 240.0, 760.0, nick="Domain Max", preview=False)
    px_x = s1.compact_panel("365", width=46, height=17)
    px_y = s1.compact_panel("300", width=46, height=17)
    px_z = s1.compact_panel("150", width=46, height=17)
    s1.stack_inputs_aligned(p_max, [("X", px_x), ("Y", px_y), ("Z", px_z)], gap_x=38.0, min_gap_y=6.0)
    pmax_grp = [p_max, px_x, px_y, px_z]
    _shift_below_group(pmax_grp, pmin_grp, clearance=44.0)

    bm = s1.comp("BF BlockMesh Settings", 0, 0, nick="Background Mesh")
    s1.align_right_of_port(bm, p_min, src_out=0, dst_port="_min_pt", gap_x=185.0)
    s1.wire(p_min, bm, "_min_pt")
    s1.wire(p_max, bm, "_max_pt")
    sl_cs = s1.slider("Cell Size (m)", 15.0, 8.0, 25.0, 1, 0, 0)
    s1.align_left_of_port(sl_cs, bm, "_cell_size_", gap_x=46.0)
    s1.wire(sl_cs, bm, "_cell_size_")
    _shift_right_of_group([bm, sl_cs], pmin_grp + pmax_grp, clearance=46.0)
    bm_part = pmin_grp + pmax_grp + [bm, sl_cs]

    loc_pt = s1.comp("Construct Point", 0, 0, nick="LocationInMesh", preview=False)
    lx_p = s1.compact_panel("1", width=38, height=17)
    ly_p = s1.compact_panel("1", width=38, height=17)
    lz_p = s1.compact_panel("1", width=38, height=17)
    s1.stack_inputs_aligned(loc_pt, [("X", lx_p), ("Y", ly_p), ("Z", lz_p)], gap_x=36.0, min_gap_y=6.0)
    loc_grp = [loc_pt, lx_p, ly_p, lz_p]

    snappy = s1.comp("BF SnappyHexMesh Settings", 0, 0, nick="SnappyHexMesh")
    s1.align_right_of_port(snappy, bm, src_out="block_mesh", dst_port="block_mesh_", gap_x=170.0)
    s1.wire(bm, snappy, "block_mesh_", "block_mesh")

    # Place LocationInMesh neatly left of snappy.loc_in_mesh_ and cleanly clear of bm_part
    s1.align_left_of_port(loc_pt, snappy, "loc_in_mesh_", src_out=0, gap_x=48.0)
    s1.stack_inputs_aligned(loc_pt, [("X", lx_p), ("Y", ly_p), ("Z", lz_p)], gap_x=36.0, min_gap_y=6.0)
    _shift_right_of_group(loc_grp, pmin_grp + pmax_grp, clearance=46.0)
    _shift_below_group(loc_grp, [bm, sl_cs], clearance=44.0)
    _shift_right_of_group([snappy], bm_part + loc_grp, clearance=52.0)
    s1.wire(loc_pt, snappy, "loc_in_mesh_")

    mesh_lane = bm_part + loc_grp + [snappy]
    _shift_below_group(mesh_lane, bldg_grp + gnd_grp + [faces_m], clearance=52.0)

    # Right column: BF Model
    mdl = s1.comp("BF Model", 0, 0, nick="Model")
    s1.align_right_of_port(mdl, faces_m, src_out="R", dst_port="faces_", gap_x=280.0)
    s1.wire(faces_m, mdl, "faces_", "R")
    s1.flatten(mdl, "faces_")
    s1.wire(snappy, mdl, "mesh_settings_", "mesh_settings")

    p_st = s1.compact_panel("umcf", width=56, height=17)
    p_mname = s1.compact_panel("05_windAroundBuildings_CFDHAM", width=212, height=17)
    s1.stack_inputs_aligned(mdl, [
        ("_study_type_", p_st),
        ("_name_", p_mname),
    ], gap_x=48.0, min_gap_y=10.0)
    _shift_right_of_group([mdl, p_st, p_mname], [faces_m, snappy], clearance=56.0)

    _assert_snippet_no_overlap(s1, "gh_snippet_01_district_meshes_and_model.png")
    outputs["gh_snippet_01_district_meshes_and_model.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_district_meshes_and_model.png", zoom=1.06, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 2: Dual-Layer BF HAM Material -> Merge -> BF HAM Set + BF UMCF Weather
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()

    # Lane A (Top): Bldg Layer1 (Hamstad5Brick, 0.10 m, 10 layers)
    mb1 = s2.comp("BF HAM Material", 440.0, 90.0, nick="Bldg Layer1 (Brick)")
    p_m1n = s2.compact_panel("buildings_layer1", width=116, height=17)
    p_m1m = s2.compact_panel("Hamstad5Brick", width=112, height=17)
    p_m1t = s2.compact_panel("0.10", width=48, height=17)
    p_m1l = s2.compact_panel("10", width=42, height=17)
    s2.stack_inputs_aligned(mb1, [
        ("_name", p_m1n),
        ("_model_", p_m1m),
        ("_thickness_", p_m1t),
        ("n_layers_", p_m1l),
    ], gap_x=48.0, min_gap_y=8.0)
    mb1_grp = [mb1, p_m1n, p_m1m, p_m1t, p_m1l]

    # Lane B (Middle): Bldg Layer2 (Hamstad5Insulation, 0.08 m, 4 layers, exp_ratio=1.0)
    mb2 = s2.comp("BF HAM Material", 440.0, 320.0, nick="Bldg Layer2 (Insul)")
    p_m2n = s2.compact_panel("buildings_layer2", width=116, height=17)
    p_m2m = s2.compact_panel("Hamstad5Insulation", width=138, height=17)
    p_m2t = s2.compact_panel("0.08", width=48, height=17)
    p_m2l = s2.compact_panel("4", width=40, height=17)
    p_m2e = s2.compact_panel("1.0", width=44, height=17)
    s2.stack_inputs_aligned(mb2, [
        ("_name", p_m2n),
        ("_model_", p_m2m),
        ("_thickness_", p_m2t),
        ("n_layers_", p_m2l),
        ("exp_ratio_", p_m2e),
    ], gap_x=48.0, min_gap_y=8.0)
    mb2_grp = [mb2, p_m2n, p_m2m, p_m2t, p_m2l, p_m2e]
    _shift_below_group(mb2_grp, mb1_grp, clearance=48.0)

    # Merge Wall Layers -> BF HAM Set (UrbanDistrict preset, Indoor T = 22.0 C)
    m_right = max(float(_refresh_layout(mb1).Right), float(_refresh_layout(mb2).Right))
    mid_m_y = 0.5 * (float(_refresh_layout(mb1).Top) + float(_refresh_layout(mb2).Bottom))
    bm_merge = s2.merge_comp(m_right + 76.0, mid_m_y - 24.0, 2, nick="Wall Layers")
    s2.wire(mb1, bm_merge, 0, "material")
    s2.wire(mb2, bm_merge, 1, "material")

    hs = s2.comp("BF HAM Set", 0, 0, nick="District HAM Set")
    s2.align_right_of_port(hs, bm_merge, src_out="R", dst_port="wall_mats_", gap_x=235.0)
    s2.wire(bm_merge, hs, "wall_mats_", "R")

    p_preset = s2.compact_panel("UrbanDistrict", width=102, height=17)
    sl_tin = s2.slider("Indoor T (C)", 22.0, 16.0, 28.0, 1, 0, 0)
    s2.align_left_of_port(p_preset, hs, "_preset_", gap_x=48.0)
    s2.wire(p_preset, hs, "_preset_")
    s2.align_left_of_port(sl_tin, hs, "indoor_temp_", gap_x=48.0)
    s2.wire(sl_tin, hs, "indoor_temp_")
    hs_grp = [hs, p_preset, sl_tin]
    _shift_right_of_group(hs_grp, [bm_merge], clearance=52.0)

    # Lane C (Bottom right, cleanly separated): BF UMCF Weather (5.0 m/s, 270 deg, offset 0.0 K)
    wx = s2.comp("BF UMCF Weather", 0, 0, nick="UMCFWeather")
    sl_wspd = s2.slider("Wind (m/s)", 5.0, 1.0, 12.0, 1, 0, 0)
    sl_wdir = s2.slider("Wind Dir (deg)", 270, 0, 360, 0, 0, 0)
    sl_toff = s2.slider("Temp Offset (K)", 0.0, -5.0, 5.0, 1, 0, 0)
    s2.stack_inputs_aligned(wx, [
        ("_wind_speed_", sl_wspd),
        ("_wind_dir_", sl_wdir),
        ("temp_offset_", sl_toff),
    ], gap_x=50.0, min_gap_y=12.0)
    wx_grp = [wx, sl_wspd, sl_wdir, sl_toff]
    dx_wx = float(_refresh_layout(hs).Right) - float(_refresh_layout(wx).Right)
    _shift_group(wx_grp, dx_wx, 0.0)
    _shift_below_group(wx_grp, mb1_grp + mb2_grp + [bm_merge] + hs_grp, clearance=52.0)

    _assert_snippet_no_overlap(s2, "gh_snippet_02_dual_layer_ham_set.png")
    outputs["gh_snippet_02_dual_layer_ham_set.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_dual_layer_ham_set.png", zoom=1.10, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: BF UMCF Properties (damping=60, max_step=100) -> BF Run UMCF & BF Check Mesh
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()

    up = s3.comp("BF UMCF Properties", 480.0, 100.0, nick="UMCFProps")
    cap_mdl = s3.named_data("BF Model", base_model)
    sl_iter = s3.slider("Air Iterations", 60, 5, 1000, 0, 0, 0)
    cap_wx = s3.named_data("UMCF Weather", wx_obj)
    cap_hs = s3.named_data("District HAM Set", ham_set_obj)
    p_solv = s3.compact_panel("bfUrbanHAM", width=88, height=17)
    sl_hrs = s3.slider("Hours (1-24)", 1, 1, 24, 0, 0, 0)
    sl_step = s3.slider("Solid Step (s)", 100, 10, 300, 0, 0, 0)
    sl_damp = s3.slider("Damping (m)", 60, 20, 100, 0, 0, 0)
    t_fine = s3.toggle("Fine Grid", False, 0, 0)

    # Strict top-to-bottom port order on BF UMCF Properties -> zero wire crossings
    s3.stack_inputs_aligned(up, [
        ("_model", cap_mdl),
        ("_end_time_", sl_iter),
        ("weather_", cap_wx),
        ("ham_set_", cap_hs),
        ("_solver_", p_solv),
        ("_hours_", sl_hrs),
        ("_max_step_", sl_step),
        ("damping_", sl_damp),
        ("fine_grid_", t_fine),
    ], gap_x=52.0, min_gap_y=8.0)
    up_grp = [up, cap_mdl, sl_iter, cap_wx, cap_hs, p_solv, sl_hrs, sl_step, sl_damp, t_fine]

    runner = s3.comp("BF Run UMCF", 0, 0, nick="RunUMCF")
    s3.align_right_of_port(runner, up, src_out="model", dst_port="_model", gap_x=180.0)
    s3.wire(up, runner, "_model", "model")
    t_write = s3.toggle("Write Case", False, 0, 0)
    t_run = s3.toggle("Run UMCF", False, 0, 0)
    s3.stack_inputs_aligned(runner, [
        ("_write", t_write),
        ("run_", t_run),
    ], gap_x=48.0, min_gap_y=12.0)
    run_grp = [runner, t_write, t_run]
    _shift_right_of_group(run_grp, up_grp, clearance=54.0)

    chk = s3.comp("BF Check Mesh", 0, 0, nick="CheckMesh")
    s3.align_right_of_port(chk, runner, src_out="case_dir", dst_port="_case_dir", gap_x=185.0)
    s3.wire(runner, chk, "_case_dir", "case_dir")
    p_reg = s3.compact_panel("air", width=48, height=17)
    t_chk = s3.toggle("Check Mesh", False, 0, 0)
    s3.stack_inputs_aligned(chk, [
        ("region_", p_reg),
        ("_run", t_chk),
    ], gap_x=48.0, min_gap_y=12.0)
    chk_grp = [chk, p_reg, t_chk]
    _shift_right_of_group(chk_grp, run_grp, clearance=52.0)

    _ = umcf_model

    _assert_snippet_no_overlap(s3, "gh_snippet_03_umcf_props_and_run.png")
    outputs["gh_snippet_03_umcf_props_and_run.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_umcf_props_and_run.png", zoom=1.10, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Decoupled Z = 1.5 m Pedestrian XY Probe Slice & Ladybug Preview
    #   Row 1: Slice Origin (0, 0, Slice Z = 1.5 m) -> XY Plane -> Rectangle (250 x 180)
    #          -> Boundary Surfaces -> Mesh Surface (100 x 72)
    #   Row 2: Probe Mesh -> BF Post Probe Grid (section, U/T/w) -> BF Probe Series (air)
    #          -> List Item (Hour Index) -> BF Load Probe Result (color_mode=1) -> LB Preview
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()

    # Row 1: Parametric Z = 1.5 m XY Slice Mesh Construction
    pt_org = s4.comp("Construct Point", 360.0, 90.0, nick="Slice Origin", preview=False)
    p_ox = s4.compact_panel("0", width=40, height=17)
    p_oy = s4.compact_panel("0", width=40, height=17)
    sl_sz = s4.slider("Slice Z (m)", 1.5, 0.5, 20.0, 1, 0, 0)
    s4.stack_inputs_aligned(pt_org, [
        ("X", p_ox),
        ("Y", p_oy),
        ("Z", sl_sz),
    ], gap_x=46.0, min_gap_y=10.0)
    org_grp = [pt_org, p_ox, p_oy, sl_sz]

    xyp = s4.comp("XY Plane", 0, 0, preview=False)
    s4.align_right_of_port(xyp, pt_org, src_out=0, dst_port="O", gap_x=64.0)
    s4.wire(pt_org, xyp, "O")

    rect = s4.comp("Rectangle", 0, 0, preview=False)
    s4.align_right_of_port(rect, xyp, src_out=0, dst_port="P", gap_x=135.0)
    s4.wire(xyp, rect, "P")
    p_rx = s4.compact_panel("0 To 250", width=72, height=17)
    p_ry = s4.compact_panel("0 To 180", width=72, height=17)
    s4.stack_inputs_aligned(rect, [("X", p_rx), ("Y", p_ry)], gap_x=42.0, min_gap_y=8.0)
    _shift_right_of_group([rect, p_rx, p_ry], [xyp], clearance=44.0)

    bsrf = s4.comp("Boundary Surfaces", 0, 0, preview=False)
    s4.align_right_of_port(bsrf, rect, src_out="R", dst_port="E", gap_x=64.0)
    s4.wire(rect, bsrf, "E", "R")

    msrf = s4.comp("Mesh Surface", 0, 0, nick="Probe Mesh", preview=False)
    s4.align_right_of_port(msrf, bsrf, src_out=0, dst_port="S", gap_x=115.0)
    s4.wire(bsrf, msrf, "S")
    p_u = s4.compact_panel("100", width=48, height=17)
    p_v = s4.compact_panel("72", width=44, height=17)
    s4.stack_inputs_aligned(msrf, [("U", p_u), ("V", p_v)], gap_x=40.0, min_gap_y=8.0)
    _shift_right_of_group([msrf, p_u, p_v], [bsrf], clearance=44.0)

    _ = probe_srf
    row1_s4 = org_grp + [xyp, rect, p_rx, p_ry, bsrf, msrf, p_u, p_v]

    # Row 2: Post Probe Grid -> Probe Series -> List Item -> Load Probe -> LB Preview
    ppg = s4.comp("BF Post Probe Grid", 320.0, 380.0, nick="PostProbeGrid")
    m_probe = s4.named_mesh("Probe Mesh", probe_mesh)
    p_pname = s4.compact_panel("section", width=66, height=17)
    p_pfields = s4.panel(
        "U\nT\nw", 0, 0, nick="Fields", width=56, height=58, multiline=True
    )
    s4.stack_inputs_aligned(ppg, [
        ("_geo", m_probe),
        ("_name_", p_pname),
        ("_fields_", p_pfields),
    ], gap_x=46.0, min_gap_y=8.0)
    ppg_grp = [ppg, m_probe, p_pname, p_pfields]

    ps = s4.comp("BF Probe Series", 0, 0, nick="ProbeSeries")
    s4.align_right_of_port(ps, ppg, src_out="probe_cloud", dst_port="_probe_cloud", gap_x=185.0)
    s4.wire(ppg, ps, "_probe_cloud", "probe_cloud")
    cap_cdir = s4.named_data("case_dir", "05_windAroundBuildings_CFDHAM")
    p_sreg = s4.compact_panel("air", width=46, height=17)
    t_srun = s4.toggle("Run Probe", False, 0, 0)
    s4.align_left_of_port(cap_cdir, ps, "_case_dir", gap_x=46.0)
    s4.wire(cap_cdir, ps, "_case_dir")
    s4.stack_inputs_aligned(ps, [
        ("region_", p_sreg),
        ("run_", t_srun),
    ], gap_x=46.0, min_gap_y=10.0)
    _shift_below_group([p_sreg, t_srun], [cap_cdir], clearance=24.0)
    ps_grp = [ps, cap_cdir, p_sreg, t_srun]
    _shift_right_of_group(ps_grp, ppg_grp, clearance=46.0)

    pick = s4.comp("List Item", 0, 0, nick="Pick Hour")
    s4.align_right_of_port(pick, ps, src_out="results", dst_port="L", gap_x=195.0)
    s4.wire(ps, pick, "L", "results")
    sl_hr = s4.slider("Hour Index", 0, 0, 23, 0, 0, 0)
    s4.align_left_of_port(sl_hr, pick, "i", gap_x=44.0)
    s4.wire(sl_hr, pick, "i")
    pick_grp = [pick, sl_hr]
    _shift_right_of_group(pick_grp, ps_grp, clearance=46.0)

    loader = s4.comp("BF Load Probe Result", 0, 0, nick="LoadProbe")
    s4.align_right_of_port(loader, pick, src_out="i", dst_port="_probe_result", gap_x=235.0)
    s4.wire(pick, loader, "_probe_result", "i")
    vl_field = s4.value_list(
        "Field",
        [("Velocity (U)", '"U"'), ("Air Temp (T)", '"T"'), ("Humidity (w)", '"w"')],
        selected_idx=0,
    )
    p_cm = s4.compact_panel("1", width=38, height=17)
    s4.stack_inputs_aligned(loader, [
        ("_field_", vl_field),
        ("color_mode_", p_cm),
    ], gap_x=46.0, min_gap_y=10.0)
    loader_grp = [loader, vl_field, p_cm]
    _shift_right_of_group(loader_grp, pick_grp, clearance=46.0)

    vis = s4.comp("LB Preview VisualizationSet", 0, 0, nick="LB Preview")
    s4.align_right_of_port(vis, loader, src_out="vis_set", dst_port="_vis_set", gap_x=86.0)
    s4.wire(loader, vis, "_vis_set", "vis_set")

    # Color legend lane below Row 2 feeding BF Load Probe Result.legend_par_
    lp = s4.comp("LB Legend Parameters", 0, 0, nick="LegendPar")
    cr = s4.comp("LB Color Range", 0, 0, nick="ColorRange")
    p_cidx = s4.compact_panel("0", width=38, height=17)
    s4.align_left_of_port(p_cidx, cr, "_index_", gap_x=42.0)
    s4.wire(p_cidx, cr, "_index_")
    s4.align_right_of_port(lp, cr, src_out="colors", dst_port="colors_", gap_x=56.0)
    s4.wire(cr, lp, "colors_", "colors")

    leg_grp = [p_cidx, cr, lp]
    dx_leg = float(_refresh_layout(loader).Left) - 56.0 - float(_refresh_layout(lp).Right)
    _shift_group(leg_grp, dx_leg, 0.0)
    row2_main = ppg_grp + ps_grp + pick_grp + loader_grp + [vis]
    _shift_below_group(leg_grp, row2_main, clearance=48.0)
    s4.wire(lp, loader, "legend_par_", "leg_par")

    row2_all = row2_main + leg_grp
    _shift_below_group(row2_all, row1_s4, clearance=52.0)

    _ = sample_res

    _assert_snippet_no_overlap(s4, "gh_snippet_04_post_probe_and_preview.png")
    outputs["gh_snippet_04_post_probe_and_preview.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_post_probe_and_preview.png", zoom=1.08, solve=False
    )

    return outputs
