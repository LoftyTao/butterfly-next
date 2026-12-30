# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for umcf-tut-06.

Targets ``examples/grasshopper/umcf_tutorials/06_windAroundBuildings_CFDHAM_veg.gh``
(UMCF official tutorial replica 06: 3D urban district wind environment with
``snappyHexMesh``, dual-layer extruded porous solid HAM coupling via
``BF HAM Set`` ``UrbanDistrict`` preset for buildings + explicit ``BF HAM Region``
override for ground (0.10 m HamstadConcrete + 1.90 m Soil), and cooperative
3D urban tree canopy ``BF UMCF Vegetation`` (``trees.stl``, LAD = 1.0 m2/m3,
kc = 0.5) driving ``calcLAI``, ``viewFactorsGen``, ``solarRayTracingGen``, and
``bfUrbanHAM`` (30 air iterations, 1 h, 100 s solid step, 60 m damping, coarse
grid), followed by decoupled Z = 1.5 m pedestrian-height 100 x 72 XY-plane
sampling over X in [0, 250] m, Y in [0, 180] m).

Reuses ``capture_gh_snippets.SnippetBuilder`` so every snippet has straight
horizontal port-aligned wires, zero bounding-box or Sunglasses overlaps, real
Rhino/SDK geometry on typed inputs, and zero spurious warning or error badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_umcf_tut_06 import build_umcf_tut_06_snippets
    build_umcf_tut_06_snippets("wiki/assets/umcf-tutorial-06-windaroundbuildings-cfdham-veg")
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

import butterfly_umcf._extend_butterfly  # noqa: F401  (register Model.properties.umcf)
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
    from butterfly_grasshopper.umcfutil import UMCFFeature

    umcf_plans_dir = str(REPO / "examples" / "openfoam" / "umcf")
    if umcf_plans_dir not in sys.path:
        sys.path.insert(0, umcf_plans_dir)
    import plans as umcf_plans

    umcf_model = umcf_plans.build_model(
        "windAroundBuildings_CFDHAM_veg", hours=1, fine=False, iterations=30
    )
    # Keep identifier letter-prefixed to satisfy strict Butterfly valid_identifier checks
    base_model = umcf_model.duplicate()
    base_model.identifier = "windAroundBuildings_CFDHAM_veg"

    ground_face = next(
        (s for s in base_model.surfaces if s.identifier == "ground"),
        base_model.surfaces[-1],
    )
    wx_obj = hamutil.weather(wind_speed=5.0, wind_dir=270.0, temp_offset=0.0)
    ham_set_obj = hamutil.ham_set(preset="UrbanDistrict", indoor_temp=22.0)

    mg1 = hamutil.material(
        "ground_layer1", "HamstadConcrete", thickness=0.10, n_layers=6, expansion_ratio=1.2
    )
    mg2 = hamutil.material(
        "ground_layer2", "Soil", thickness=1.90, n_layers=14, expansion_ratio=1.2
    )
    ground_ham_reg = hamutil.region("ground", ground_face, [mg1, mg2])

    veg_zone = next(
        (z for z in umcf_model.zones if getattr(z, "role", None) == "vegetation_canopy"),
        None,
    )
    veg_feat = UMCFFeature(
        "canopy",
        ["trees"],
        "trees",
        height=8.0,
        lai=8.0,
        lad=1.0,
        cd=0.2,
        moisture=0.8,
        kc=0.5,
        veg_zone=veg_zone,
    )

    sample_pts = [Point3D(x, 90.0, 1.5) for x in (20.0, 102.5, 230.0)]
    sample_res = ProbeResult(
        "section",
        sample_pts,
        {
            "U": [[3.1, 0.2, 0.0], [1.1, -0.2, 0.05], [2.2, 0.1, -0.1]],
            "T": [286.1, 286.5, 286.4],
            "w": [0.00745, 0.00752, 0.00746],
        },
        time_step=3600.0,
    )
    return (
        base_model,
        ground_face,
        wx_obj,
        ham_set_obj,
        ground_ham_reg,
        veg_feat,
        umcf_model,
        sample_res,
    )


def build_umcf_tut_06_snippets(output_dir):
    """Generate 4 port-aligned, zero-warning Grasshopper snippets for umcf-tut-06."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    bldg_mesh = bne.load_binary_stl_as_rhino_mesh(bne.UMCF_STLS / "buildings_refined.stl")
    ground_mesh = bne.load_binary_stl_as_rhino_mesh(bne.UMCF_STLS / "ground_refined.stl")
    tree_mesh = bne.load_binary_stl_as_rhino_mesh(bne.UMCF_STLS / "trees.stl")
    probe_srf = _make_xy_probe_surface()
    probe_mesh = _make_xy_probe_rhino_mesh()
    (
        base_model,
        ground_face,
        wx_obj,
        ham_set_obj,
        ground_ham_reg,
        veg_feat,
        umcf_model,
        sample_res,
    ) = _build_sample_sdk_objects()

    # ------------------------------------------------------------------
    # Snippet 1: Native District Meshes, BF Face, BlockMesh/SnappyHexMesh,
    #            BF Model & BF UMCF Weather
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

    # Lane C (Bottom): Domain Min / Max -> BF BlockMesh Settings + LocationInMesh -> BF SnappyHexMesh Settings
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

    s1.align_left_of_port(loc_pt, snappy, "loc_in_mesh_", src_out=0, gap_x=48.0)
    s1.stack_inputs_aligned(loc_pt, [("X", lx_p), ("Y", ly_p), ("Z", lz_p)], gap_x=36.0, min_gap_y=6.0)
    _shift_right_of_group(loc_grp, pmin_grp + pmax_grp, clearance=46.0)
    _shift_below_group(loc_grp, [bm, sl_cs], clearance=44.0)
    _shift_right_of_group([snappy], bm_part + loc_grp, clearance=52.0)
    s1.wire(loc_pt, snappy, "loc_in_mesh_")

    mesh_lane = bm_part + loc_grp + [snappy]
    _shift_below_group(mesh_lane, bldg_grp + gnd_grp + [faces_m], clearance=52.0)

    # Right column (Top): BF Model
    mdl = s1.comp("BF Model", 0, 0, nick="Model")
    s1.align_right_of_port(mdl, faces_m, src_out="R", dst_port="faces_", gap_x=290.0)
    s1.wire(faces_m, mdl, "faces_", "R")
    s1.flatten(mdl, "faces_")
    s1.wire(snappy, mdl, "mesh_settings_", "mesh_settings")

    p_st = s1.compact_panel("umcf", width=56, height=17)
    p_mname = s1.compact_panel("06_windAroundBuildings_CFDHAM_veg", width=232, height=17)
    s1.stack_inputs_aligned(mdl, [
        ("_study_type_", p_st),
        ("_name_", p_mname),
    ], gap_x=48.0, min_gap_y=10.0)
    mdl_grp = [mdl, p_st, p_mname]
    _shift_right_of_group(mdl_grp, [faces_m, snappy], clearance=56.0)

    # Right column (Bottom): BF UMCF Weather (5.0 m/s, 270 deg, Temp Offset 0.0 K)
    wx = s1.comp("BF UMCF Weather", 0, 0, nick="UMCFWeather")
    sl_wspd = s1.slider("Wind (m/s)", 5.0, 1.0, 12.0, 1, 0, 0)
    sl_wdir = s1.slider("Wind Dir (deg)", 270, 0, 360, 0, 0, 0)
    sl_toff = s1.slider("Temp Offset (K)", 0.0, -5.0, 5.0, 1, 0, 0)
    s1.stack_inputs_aligned(wx, [
        ("_wind_speed_", sl_wspd),
        ("_wind_dir_", sl_wdir),
        ("temp_offset_", sl_toff),
    ], gap_x=48.0, min_gap_y=12.0)
    wx_grp = [wx, sl_wspd, sl_wdir, sl_toff]
    dx_wx = float(_refresh_layout(mdl).Right) - float(_refresh_layout(wx).Right)
    _shift_group(wx_grp, dx_wx, 0.0)
    _shift_right_of_group(wx_grp, mesh_lane, clearance=190.0)
    _shift_below_group(wx_grp, mdl_grp, clearance=56.0)

    _assert_snippet_no_overlap(s1, "gh_snippet_01_district_meshes_and_model.png")
    outputs["gh_snippet_01_district_meshes_and_model.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_district_meshes_and_model.png", zoom=1.04, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 2: Three Parallel Advanced Config Lanes:
    #   Lane 1: BF HAM Set (UrbanDistrict, Indoor T = 22.0 C)
    #   Lane 2: Dual-layer BF HAM Material (Conc + Soil) -> Merge -> BF HAM Region (ground override)
    #   Lane 3: Trees Mesh -> BF UMCF Vegetation (trees, LAD = 1.0, kc = 0.5)
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()

    # Lane 2 first (widest lane) so right column X anchors cleanly:
    mg1 = s2.comp("BF HAM Material", 420.0, 320.0, nick="Gnd Layer1 (Conc)")
    p_g1n = s2.compact_panel("ground_layer1", width=102, height=17)
    p_g1m = s2.compact_panel("HamstadConcrete", width=124, height=17)
    p_g1t = s2.compact_panel("0.10", width=48, height=17)
    p_g1l = s2.compact_panel("6", width=40, height=17)
    s2.stack_inputs_aligned(mg1, [
        ("_name", p_g1n),
        ("_model_", p_g1m),
        ("_thickness_", p_g1t),
        ("n_layers_", p_g1l),
    ], gap_x=48.0, min_gap_y=8.0)
    mg1_grp = [mg1, p_g1n, p_g1m, p_g1t, p_g1l]

    mg2 = s2.comp("BF HAM Material", 420.0, 560.0, nick="Gnd Layer2 (Soil)")
    p_g2n = s2.compact_panel("ground_layer2", width=102, height=17)
    p_g2m = s2.compact_panel("Soil", width=52, height=17)
    p_g2t = s2.compact_panel("1.90", width=48, height=17)
    p_g2l = s2.compact_panel("14", width=42, height=17)
    s2.stack_inputs_aligned(mg2, [
        ("_name", p_g2n),
        ("_model_", p_g2m),
        ("_thickness_", p_g2t),
        ("n_layers_", p_g2l),
    ], gap_x=48.0, min_gap_y=8.0)
    mg2_grp = [mg2, p_g2n, p_g2m, p_g2t, p_g2l]
    _shift_below_group(mg2_grp, mg1_grp, clearance=44.0)

    m_right = max(float(_refresh_layout(mg1).Right), float(_refresh_layout(mg2).Right))
    mid_m_y = 0.5 * (float(_refresh_layout(mg1).Top) + float(_refresh_layout(mg2).Bottom))
    gm_merge = s2.merge_comp(m_right + 72.0, mid_m_y - 24.0, 2, nick="Gnd Layers")
    s2.wire(mg1, gm_merge, 0, "material")
    s2.wire(mg2, gm_merge, 1, "material")

    hreg = s2.comp("BF HAM Region", 0, 0, nick="ground override")
    s2.align_right_of_port(hreg, gm_merge, src_out="R", dst_port="_materials", gap_x=200.0)
    s2.wire(gm_merge, hreg, "_materials", "R")

    p_rname = s2.compact_panel("ground", width=66, height=17)
    cap_gface = s2.named_data("Ground BF Face", ground_face)
    s2.align_left_of_port(p_rname, hreg, "_name", gap_x=48.0)
    s2.wire(p_rname, hreg, "_name")
    s2.align_left_of_port(cap_gface, hreg, "_geo", gap_x=48.0)
    s2.wire(cap_gface, hreg, "_geo")
    # Ensure p_rname and cap_gface never overlap each other or gm_merge
    _shift_below_group([cap_gface], [p_rname], clearance=10.0)
    _shift_right_of_group([hreg, p_rname, cap_gface], [gm_merge], clearance=52.0)
    lane2_grp = mg1_grp + mg2_grp + [gm_merge, hreg, p_rname, cap_gface]

    # Lane 1 (Top): BF HAM Set (UrbanDistrict, Indoor T = 22.0 C), aligned with hreg right edge
    hs = s2.comp("BF HAM Set", 0, 0, nick="District HAM Set")
    p_preset = s2.compact_panel("UrbanDistrict", width=102, height=17)
    sl_tin = s2.slider("Indoor T (C)", 22.0, 16.0, 28.0, 1, 0, 0)
    s2.stack_inputs_aligned(hs, [
        ("_preset_", p_preset),
        ("indoor_temp_", sl_tin),
    ], gap_x=48.0, min_gap_y=12.0)
    lane1_grp = [hs, p_preset, sl_tin]
    dx_hs = float(_refresh_layout(hreg).Right) - float(_refresh_layout(hs).Right)
    _shift_group(lane1_grp, dx_hs, 0.0)
    # Place Lane 2 cleanly below Lane 1
    _shift_below_group(lane2_grp, lane1_grp, clearance=48.0)

    # Lane 3 (Bottom): Trees Mesh -> BF UMCF Vegetation (trees, LAD = 1.0, kc = 0.5)
    veg = s2.comp("BF UMCF Vegetation", 0, 0, nick="District Trees")
    p_vname = s2.compact_panel("trees", width=62, height=17)
    sl_lad = s2.slider("Tree LAD (m2/m3)", 1.0, 0.2, 3.0, 1, 0, 0)
    p_kc = s2.compact_panel("0.5", width=46, height=17)
    m_trees = s2.named_mesh("Trees Mesh", tree_mesh)
    # Exact top-to-bottom port order on BF UMCF Vegetation: _name_, _lad_, _kc_, canopy_geo_
    s2.stack_inputs_aligned(veg, [
        ("_name_", p_vname),
        ("_lad_", sl_lad),
        ("_kc_", p_kc),
        ("canopy_geo_", m_trees),
    ], gap_x=52.0, min_gap_y=10.0)
    lane3_grp = [veg, p_vname, sl_lad, p_kc, m_trees]
    dx_veg = float(_refresh_layout(hreg).Right) - float(_refresh_layout(veg).Right)
    _shift_group(lane3_grp, dx_veg, 0.0)
    _shift_below_group(lane3_grp, lane2_grp, clearance=52.0)

    _assert_snippet_no_overlap(s2, "gh_snippet_02_ham_override_and_trees.png")
    outputs["gh_snippet_02_ham_override_and_trees.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_ham_override_and_trees.png", zoom=1.06, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: 5-Way BF UMCF Properties Assembly -> BF Run UMCF & BF Check Mesh
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()

    up = s3.comp("BF UMCF Properties", 480.0, 100.0, nick="UMCFProps")
    cap_mdl = s3.named_data("BF Model", base_model)
    sl_iter = s3.slider("Air Iterations", 30, 5, 1000, 0, 0, 0)
    cap_feat = s3.named_data("District Trees", veg_feat)
    cap_wx = s3.named_data("UMCF Weather", wx_obj)
    cap_hreg = s3.named_data("ground override", ground_ham_reg)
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
        ("features_", cap_feat),
        ("weather_", cap_wx),
        ("ham_regions_", cap_hreg),
        ("ham_set_", cap_hs),
        ("_solver_", p_solv),
        ("_hours_", sl_hrs),
        ("_max_step_", sl_step),
        ("damping_", sl_damp),
        ("fine_grid_", t_fine),
    ], gap_x=54.0, min_gap_y=8.0)
    up_grp = [
        up, cap_mdl, sl_iter, cap_feat, cap_wx, cap_hreg, cap_hs,
        p_solv, sl_hrs, sl_step, sl_damp, t_fine,
    ]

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
        out_dir / "gh_snippet_03_umcf_props_and_run.png", zoom=1.08, solve=False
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
    cap_cdir = s4.named_data("case_dir", "06_windAroundBuildings_CFDHAM_veg")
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
