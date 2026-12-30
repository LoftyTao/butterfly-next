# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for umcf-01.

Targets ``examples/grasshopper/umcf/UMCF_01_streetCanyon_CFD_grass.gh``
(H/W = 1.0 street canyon with 10 m tall upwind/downwind buildings, 0.65 m
canyon_grass pad at level 2..3 refinement, ABL inlet Uref=5.0 m/s at 270 deg /
30 C / w=0.0085 kg/kg, automated COST 732 wind tunnel, parallel UMCF simpleGrass
and 600 W/m2 solar_load properties, urbanMicroclimate 60-iteration solve, mesh
audit and XZ slice inspection, decoupled Z=1.5 m probe sampling, and spatial
UTCI / RH visualization with Nuanced palette).

Reuses ``capture_gh_snippets.SnippetBuilder`` so every snippet has straight
horizontal port-aligned wires, zero bounding-box or Sunglasses overlaps, real
Rhino/SDK geometry on typed inputs, and zero spurious warning or error badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_umcf_01 import build_umcf_01_snippets
    build_umcf_01_snippets("wiki/assets/umcf-01-streetcanyon-grass")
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
from Grasshopper.Kernel.Types import GH_Mesh
import Rhino.Geometry as rg
import build_native_examples as bne
from capture_gh_snippets import SnippetBuilder, _refresh_layout


def _named_meshes(builder, nick, meshes, x=0.0, y=0.0):
    """Create a named Mesh parameter capsule populated with multiple Rhino Meshes."""
    p = gh.Kernel.Parameters.Param_Mesh()
    p.NickName = nick
    p.Name = nick
    p.IconDisplayMode = GH_IconDisplayMode.name
    p.Hidden = True
    seq = meshes if isinstance(meshes, (list, tuple)) else [meshes]
    for m in seq:
        if m is not None:
            p.PersistentData.Append(GH_Mesh(m))
    builder.doc.AddObject(p, False)
    bne._place_top_left(p, x, y)
    _refresh_layout(p)
    return p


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


def _make_rhino_box_mesh(x0, x1, y0, y1, z0, z1):
    """Create a real closed Rhino Mesh box matching the .gh canyon volumes."""
    box = rg.Box(
        rg.Plane.WorldXY,
        rg.Interval(float(x0), float(x1)),
        rg.Interval(float(y0), float(y1)),
        rg.Interval(float(z0), float(z1)),
    )
    mesh = rg.Mesh.CreateFromBox(box, 1, 1, 1)
    mesh.Normals.ComputeNormals()
    mesh.Compact()
    return mesh


def _make_probe_grid_rhino_mesh(
    x0=-5.0, x1=50.0, y0=2.0, y1=28.0, z=1.5, nx=55, ny=26
):
    """Build a real 55x26 Rhino Mesh at z = 1.50 m matching probe_z1.5m."""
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


def _make_sdk_box_mesh3d(x0, x1, y0, y1, z0, z1):
    from ladybug_geometry.geometry3d.mesh import Mesh3D
    from ladybug_geometry.geometry3d.pointvector import Vector3D
    from ladybug_geometry.geometry3d.polyface import Polyface3D

    pf = Polyface3D.from_box(x1 - x0, y1 - y0, z1 - z0).move(Vector3D(x0, y0, z0))
    verts, vmap, f_idx = [], {}, []
    for face in pf.faces:
        ring = []
        for pt in face.vertices:
            key = (round(pt.x, 6), round(pt.y, 6), round(pt.z, 6))
            if key not in vmap:
                vmap[key] = len(verts)
                verts.append(pt)
            ring.append(vmap[key])
        f_idx.append(tuple(ring))
    return Mesh3D(verts, f_idx)


def _build_sample_sdk_objects():
    """Construct real Butterfly SDK objects so typed capsules carry valid data."""
    from ladybug_geometry.geometry3d.pointvector import Point3D
    from butterfly.boundarycondition import ABLInletBC, WallBC
    from butterfly.face import Face
    from butterfly.mesh import (
        LayerSettings,
        MeshSettings,
        SnappyHexMeshSettings,
        WindTunnelBuilder,
        wind_direction_to_flow_vector,
    )
    from butterfly.model import Model
    from butterfly.result import ProbeResult
    from butterfly_grasshopper.umcfutil import UMCFFeature, with_umcf_features
    from butterfly_grasshopper.windutil import (
        apply_wind_source_to_domain_surfaces,
        resolve_wind_tunnel_inputs,
    )

    wall_bc = WallBC(no_slip=True)
    bldg_up = Face(
        identifier="bldg_upwind",
        geometry=_make_sdk_box_mesh3d(0.0, 10.0, 0.0, 30.0, 0.0, 10.0),
        boundary_condition=wall_bc.duplicate(),
        surface_type="Building",
        refinement_level=(1, 2),
        display_name="bldg_upwind",
    )
    bldg_dn = Face(
        identifier="bldg_downwind",
        geometry=_make_sdk_box_mesh3d(20.0, 30.0, 0.0, 30.0, 0.0, 10.0),
        boundary_condition=wall_bc.duplicate(),
        surface_type="Building",
        refinement_level=(1, 2),
        display_name="bldg_downwind",
    )
    grass_pad = Face(
        identifier="canyon_grass",
        geometry=_make_sdk_box_mesh3d(10.5, 19.5, 1.0, 29.0, 0.0, 0.65),
        boundary_condition=wall_bc.duplicate(),
        surface_type="Ground",
        refinement_level=(2, 3),
        display_name="canyon_grass",
    )
    target_faces = [bldg_up, bldg_dn, grass_pad]

    abl_bc = ABLInletBC(
        reference_velocity=5.0,
        reference_height=10.0,
        roughness_z0=0.03,
        ground_z=0.0,
        flow_direction=wind_direction_to_flow_vector(270.0),
        temperature_k=303.15,
        humidity_ratio=0.0085,
    )
    resolved_wind = resolve_wind_tunnel_inputs(wind=abl_bc)
    wt = WindTunnelBuilder(
        surfaces=target_faces,
        wind_speed=resolved_wind["wind_speed"],
        wind_direction_deg=resolved_wind["wind_direction_deg"],
        reference_height=resolved_wind["reference_height"],
        roughness_z0=resolved_wind["roughness_z0"],
        max_blockage_ratio=0.03,
        cell_size=4.0,
    )
    dom = wt.build_rectangular_domain()
    apply_wind_source_to_domain_surfaces(dom["surfaces"], resolved_wind)

    snappy = SnappyHexMeshSettings(
        castellated_mesh=True,
        snap=True,
        add_layers=False,
        location_in_mesh=dom["location_in_mesh"],
        n_cells_between_levels=2,
        layers=LayerSettings(enabled=False),
    )
    ms = MeshSettings(
        backend="snappyHexMesh",
        block_mesh=dom["block_mesh"].duplicate(),
        snappy_hex_mesh=snappy,
    )
    all_faces = target_faces + dom["surfaces"]
    base_mdl = Model(
        "umcf_street_canyon_grass",
        surfaces=all_faces,
        mesh_settings=ms,
        study_type="umcf",
    )
    umcf_mdl = with_umcf_features(
        base_mdl,
        [
            UMCFFeature(
                "grass", ["canyon_grass"],
                grass_height=0.1, lai=2.0, moisture=0.5,
            ),
            UMCFFeature(
                "solar_load",
                ["canyon_grass", "bldg_upwind", "bldg_downwind"],
                solar_flux=600.0,
            ),
        ],
    )
    sample_pts = [Point3D(x, 15.0, 1.5) for x in (-2.0, 15.0, 35.0)]
    sample_res = ProbeResult(
        "probe_z1_5m",
        sample_pts,
        {
            "U": [[3.2, 0.0, 0.0], [0.8, 0.0, 0.0], [1.4, 0.0, 0.0]],
            "T": [303.15, 304.5, 303.8],
            "w": [0.0085, 0.0092, 0.0087],
            "p_rgh": [100000.0, 99998.0, 99999.0],
        },
    )
    return target_faces, abl_bc, base_mdl, umcf_mdl, sample_res


def build_umcf_01_snippets(output_dir):
    """Generate 5 port-aligned, zero-warning Grasshopper snippets for umcf-01."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    bldg_meshes = [
        _make_rhino_box_mesh(0.0, 10.0, 0.0, 30.0, 0.0, 10.0),
        _make_rhino_box_mesh(20.0, 30.0, 0.0, 30.0, 0.0, 10.0),
    ]
    grass_mesh = _make_rhino_box_mesh(10.5, 19.5, 1.0, 29.0, 0.0, 0.65)
    probe_mesh = _make_probe_grid_rhino_mesh()
    target_faces, abl_bc, base_model, umcf_model, sample_res = _build_sample_sdk_objects()

    # ------------------------------------------------------------------
    # Snippet 1: Street Canyon Building/Grass BF Face Definitions & BF ABL Inlet
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()

    # Upper lane: bldg_boxes -> BF Face (bldg_upwind, bldg_downwind, Building, 1..2)
    f_bldg = s1.comp("BF Face", 660.0, 80.0, nick="Building Faces")
    m_bldg = _named_meshes(s1, "bldg_boxes", bldg_meshes)
    p_bnames = s1.panel(
        "bldg_upwind\nbldg_downwind", 0, 0, nick="Building Names",
        width=112, height=40, multiline=True,
    )
    p_btype = s1.compact_panel("Building", width=72, height=17)
    bc_wall = s1.comp("BF Boundary Condition", 0, 0, nick="WallBC")
    p_bmin = s1.compact_panel("1", width=36, height=17)
    p_bmax = s1.compact_panel("2", width=36, height=17)
    t_bmesh = s1.toggle("As mesh", True, 0, 0)

    s1.stack_inputs_aligned(f_bldg, [
        ("_geo", m_bldg),
        ("_name_", p_bnames),
        ("_type_", p_btype),
        ("_bc_", bc_wall, "bc"),
        ("_refine_min_", p_bmin),
        ("_refine_max_", p_bmax),
        ("_as_mesh_", t_bmesh),
    ], gap_x=52.0, min_gap_y=6.0)
    upper_s1 = [f_bldg, m_bldg, p_bnames, p_btype, bc_wall, p_bmin, p_bmax, t_bmesh]

    # Lower lane: canyon_grass -> BF Face (canyon_grass, Ground, 2..3)
    f_grass = s1.comp("BF Face", 660.0, 420.0, nick="Grass Face")
    m_grass = s1.named_mesh("canyon_grass", grass_mesh)
    p_gname = s1.compact_panel("canyon_grass", width=98, height=17)
    p_gtype = s1.compact_panel("Ground", width=66, height=17)
    p_gmin = s1.compact_panel("2", width=36, height=17)
    p_gmax = s1.compact_panel("3", width=36, height=17)
    t_gmesh = s1.toggle("As mesh", True, 0, 0)

    s1.stack_inputs_aligned(f_grass, [
        ("_geo", m_grass),
        ("_name_", p_gname),
        ("_type_", p_gtype),
        ("_refine_min_", p_gmin),
        ("_refine_max_", p_gmax),
        ("_as_mesh_", t_gmesh),
    ], gap_x=52.0, min_gap_y=6.0)
    lower_s1 = [f_grass, m_grass, p_gname, p_gtype, p_gmin, p_gmax, t_gmesh]
    _shift_below_group(lower_s1, upper_s1, clearance=48.0)
    s1.wire(bc_wall, f_grass, "_bc_", "bc")

    # Right column: BF ABL Inlet (5.0 m/s, 270 deg, z0=0.03 m, 30.0 C, w=0.0085)
    abl = s1.comp("BF ABL Inlet", 1180.0, 180.0, nick="ABLInlet")
    p_wspd = s1.panel("5.0", 0, 0, nick="Wind [m/s]", width=66, height=20)
    p_wdir = s1.panel("270.0", 0, 0, nick="Dir [deg]", width=66, height=20)
    p_z0 = s1.panel("0.03", 0, 0, nick="z0 [m]", width=66, height=20)
    p_tc = s1.panel("30.0", 0, 0, nick="Ref T [C]", width=66, height=20)
    p_w0 = s1.panel("0.0085", 0, 0, nick="Init w [kg/kg]", width=84, height=20)

    s1.stack_inputs_aligned(abl, [
        ("_wind_speed_", p_wspd),
        ("_wind_dir_", p_wdir),
        ("_z0_", p_z0),
        ("_temp_c_", p_tc),
        ("_humidity_", p_w0),
    ], gap_x=48.0, min_gap_y=8.0)

    left_right_edge = max(
        float(_refresh_layout(f_bldg).Right),
        float(_refresh_layout(f_grass).Right),
    )
    abl_grp = [abl, p_wspd, p_wdir, p_z0, p_tc, p_w0]
    abl_left, _, _, _ = _group_bounds(abl_grp)
    if abl_left < left_right_edge + 68.0:
        _shift_group(abl_grp, (left_right_edge + 68.0) - abl_left, 0.0)

    _assert_snippet_no_overlap(s1, "gh_snippet_01_canyon_faces_and_abl.png")
    outputs["gh_snippet_01_canyon_faces_and_abl.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_canyon_faces_and_abl.png", zoom=1.16, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 2: COST 732 Wind Tunnel, SnappyHexMesh Settings & BF Model
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()

    wt = s2.comp("BF Wind Tunnel", 520.0, 120.0, nick="WindTunnel")
    cap_faces = s2.named_data("Canyon Faces", target_faces)
    p_cs = s2.panel("4.0", 0, 0, nick="CellSize [m]", width=76, height=20)
    cap_abl = s2.named_data("ABL Inlet BC", abl_bc)

    s2.stack_inputs_aligned(wt, [
        ("_faces", cap_faces),
        ("_cell_size_", p_cs),
        ("wind_", cap_abl),
    ], gap_x=52.0, min_gap_y=12.0)

    shm = s2.comp("BF SnappyHexMesh Settings", 0, 0, nick="SnappyHexMesh")
    s2.align_right_of_port(shm, wt, src_out="block_mesh", dst_port="block_mesh_", gap_x=175.0, y_offset=68.0)
    s2.wire(wt, shm, "block_mesh_", "block_mesh")
    s2.wire(wt, shm, "loc_in_mesh_", "loc_in_mesh")

    p_cbl = s2.panel("2", 0, 0, nick="Cells Between", width=78, height=20)
    s2.align_left_of_port(p_cbl, shm, "_cells_between_", gap_x=48.0)
    s2.wire(p_cbl, shm, "_cells_between_")

    wt_right = float(_refresh_layout(wt).Right)
    cbl_left = float(_refresh_layout(p_cbl).Left)
    if cbl_left < wt_right + 44.0:
        _shift_group([shm, p_cbl], (wt_right + 44.0) - cbl_left, 0.0)

    mdl = s2.comp("BF Model", 0, 0, nick="Model")
    s2.align_right_of_port(mdl, shm, src_out="mesh_settings", dst_port="mesh_settings_", gap_x=205.0, y_offset=-68.0)
    s2.wire(wt, mdl, "faces_", "faces")
    s2.wire(shm, mdl, "mesh_settings_", "mesh_settings")

    p_st = s2.compact_panel("umcf", width=54, height=17)
    p_name = s2.compact_panel("umcf_street_canyon_grass", width=164, height=17)
    s2.stack_inputs_aligned(mdl, [
        ("_study_type_", p_st),
        ("_name_", p_name),
    ], gap_x=48.0, min_gap_y=8.0)

    shm_right = float(_refresh_layout(shm).Right)
    mdl_in_left = min(float(_refresh_layout(p_st).Left), float(_refresh_layout(p_name).Left))
    if mdl_in_left < shm_right + 44.0:
        _shift_group([mdl, p_st, p_name], (shm_right + 44.0) - mdl_in_left, 0.0)

    _assert_snippet_no_overlap(s2, "gh_snippet_02_wind_tunnel_and_model.png")
    outputs["gh_snippet_02_wind_tunnel_and_model.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_wind_tunnel_and_model.png", zoom=1.18, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: Parallel UMCF Grass + Solar Load Features & BF UMCF Properties
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()

    # Lane 1 (top-left): BF UMCF Surface Props (simpleGrass on canyon_grass)
    sp_grass = s3.comp("BF UMCF Surface Props", 520.0, 70.0, nick="Grass Props")
    p_gp = s3.panel("canyon_grass", 0, 0, nick="Grass Patches", width=102, height=20)
    p_glc = s3.compact_panel("grass", width=58, height=17)
    p_gh = s3.panel("0.1", 0, 0, nick="Grass H [m]", width=68, height=20)
    p_lai = s3.panel("2.0", 0, 0, nick="LAI", width=54, height=20)
    p_moi = s3.panel("0.5", 0, 0, nick="Moisture", width=62, height=20)

    s3.stack_inputs_aligned(sp_grass, [
        ("_patches", p_gp),
        ("_land_cover_", p_glc),
        ("_grass_height_", p_gh),
        ("_lai_", p_lai),
        ("_moisture_", p_moi),
    ], gap_x=50.0, min_gap_y=6.0)
    grass_grp = [sp_grass, p_gp, p_glc, p_gh, p_lai, p_moi]

    # Lane 2 (bottom-left): BF UMCF Surface Props (solar_load = 600 W/m2 on 3 patches)
    sp_solar = s3.comp("BF UMCF Surface Props", 520.0, 460.0, nick="Solar Load")
    p_sp = s3.panel(
        "canyon_grass\nbldg_upwind\nbldg_downwind",
        0, 0, nick="Solar Patches", width=116, height=58, multiline=True,
    )
    p_slc = s3.compact_panel("solar_load", width=78, height=17)
    p_flux = s3.panel("600.0", 0, 0, nick="Solar [W/m2]", width=78, height=20)

    s3.stack_inputs_aligned(sp_solar, [
        ("_patches", p_sp),
        ("_land_cover_", p_slc),
        ("_solar_flux_", p_flux),
    ], gap_x=50.0, min_gap_y=8.0)
    solar_grp = [sp_solar, p_sp, p_slc, p_flux]
    _shift_below_group(solar_grp, grass_grp, clearance=48.0)

    # Merge features cleanly between the two surface property lanes
    gb = _refresh_layout(sp_grass)
    sb = _refresh_layout(sp_solar)
    mid_y = 0.5 * (float(gb.Top) + float(sb.Bottom))
    m_feat = s3.merge_comp(float(gb.Right) + 86.0, mid_y - 24.0, 2, nick="Features")
    s3.wire(sp_grass, m_feat, 0, "feature")
    s3.wire(sp_solar, m_feat, 1, "feature")

    # Right stage: BF UMCF Properties
    umcf_p = s3.comp("BF UMCF Properties", 0, 0, nick="UMCFProps")
    s3.align_right_of_port(umcf_p, m_feat, src_out="R", dst_port="features_", gap_x=175.0)
    s3.wire(m_feat, umcf_p, "features_", "R")

    cap_mdl = s3.named_data("Base Model", base_model)
    p_initw = s3.panel("0.0085", 0, 0, nick="Init w [kg/kg]", width=84, height=20)
    p_reft = s3.panel("30.0", 0, 0, nick="Ref T [C]", width=66, height=20)
    p_end = s3.panel("60", 0, 0, nick="End Iter", width=58, height=20)

    s3.stack_inputs_aligned(umcf_p, [
        ("_model", cap_mdl),
        ("_init_humidity_", p_initw),
        ("_ref_temp_c_", p_reft),
        ("_end_time_", p_end),
    ], gap_x=52.0, min_gap_y=8.0)

    mf_right = float(_refresh_layout(m_feat).Right)
    umcf_in_left = min(
        float(_refresh_layout(o).Left) for o in (cap_mdl, p_initw, p_reft, p_end)
    )
    if umcf_in_left < mf_right + 48.0:
        _shift_group(
            [umcf_p, cap_mdl, p_initw, p_reft, p_end],
            (mf_right + 48.0) - umcf_in_left,
            0.0,
        )

    _assert_snippet_no_overlap(s3, "gh_snippet_03_umcf_grass_and_solar.png")
    outputs["gh_snippet_03_umcf_grass_and_solar.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_umcf_grass_and_solar.png", zoom=1.15, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Validate, Visualize, Run UMCF, Check Mesh & XZ Slice Load
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()

    cap_umdl = s4.named_data("UMCF Model", umcf_model, 140.0, 250.0)
    col_x = float(_refresh_layout(cap_umdl).Right) + 205.0

    # Row 1: BF Visualize by BC
    viz = s4.comp("BF Visualize by BC", col_x, 60.0, nick="VizByBC")
    s4.wire(cap_umdl, viz, "_bf_objs")
    row1 = [viz]

    # Row 2: BF Validate Model
    val = s4.comp("BF Validate Model", col_x, 200.0, nick="ValidateModel")
    t_val = s4.toggle("Validate", True, 0, 0)
    s4.wire(cap_umdl, val, "_model")
    s4.align_left_of_port(t_val, val, "_validate", gap_x=48.0)
    s4.wire(t_val, val, "_validate")
    row2 = [val, t_val]
    _shift_below_group(row2, row1, clearance=44.0)

    # Row 3: BF Run UMCF
    run_u = s4.comp("BF Run UMCF", col_x, 380.0, nick="RunUMCF")
    t_run = s4.toggle("Run study", False, 0, 0)
    s4.wire(cap_umdl, run_u, "_model")
    s4.align_left_of_port(t_run, run_u, "_write", gap_x=48.0)
    s4.wire(t_run, run_u, "_write")
    s4.wire(t_run, run_u, "run_")
    row3 = [run_u, t_run]
    _shift_below_group(row3, row1 + row2, clearance=44.0)

    mid_objs = row1 + row2 + row3
    mid_left, _, _, _ = _group_bounds(mid_objs)
    mdl_right = float(_refresh_layout(cap_umdl).Right)
    if mid_left < mdl_right + 52.0:
        _shift_group(mid_objs, (mdl_right + 52.0) - mid_left, 0.0)

    # Right column: BF Check Mesh (upper) and BF Load Mesh with XZ slice (lower)
    chk = s4.comp("BF Check Mesh", 0, 0, nick="CheckMesh")
    s4.align_right_of_port(chk, run_u, src_out="case_dir", dst_port="_case_dir", gap_x=230.0, y_offset=-225.0)
    s4.wire(run_u, chk, "_case_dir", "case_dir")
    t_chk = s4.toggle("CheckMesh", False, 0, 0)
    s4.align_left_of_port(t_chk, chk, "_run", gap_x=38.0)
    s4.wire(t_chk, chk, "_run")
    chk_grp = [chk, t_chk]

    ldm = s4.comp("BF Load Mesh", 0, 0, nick="LoadMesh")
    s4.align_right_of_port(ldm, run_u, src_out="case_dir", dst_port="_case_dir", gap_x=230.0, y_offset=160.0)
    s4.wire(run_u, ldm, "_case_dir", "case_dir")
    slice_plane = rg.Plane(rg.Point3d(15.0, 15.0, 5.0), rg.Vector3d(0.0, 1.0, 0.0))
    cap_slice = s4.named_data("Slice XZ", slice_plane)
    t_ldm = s4.toggle("LoadMesh", False, 0, 0)
    s4.stack_inputs_aligned(ldm, [
        ("slice_plane_", cap_slice),
        ("_load", t_ldm),
    ], gap_x=48.0, min_gap_y=12.0)
    ldm_grp = [ldm, cap_slice, t_ldm]
    _shift_below_group(ldm_grp, chk_grp, clearance=46.0)

    run_right = float(_refresh_layout(run_u).Right)
    audit_objs = chk_grp + ldm_grp
    audit_left, _, _, _ = _group_bounds(audit_objs)
    if audit_left < run_right + 52.0:
        _shift_group(audit_objs, (run_right + 52.0) - audit_left, 0.0)

    _assert_snippet_no_overlap(s4, "gh_snippet_04_validate_and_run_umcf.png")
    outputs["gh_snippet_04_validate_and_run_umcf.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_validate_and_run_umcf.png", zoom=1.14, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: Decoupled Z=1.5 m Post-Process, Spatial UTCI & Ladybug Preview
    # Two clean horizontal rows:
    #   Top row: Probe Grid -> BF Post Probe Grid -> BF Run PostProcess -> BF Load Probe Result
    #   Bottom row: Nuanced Colors -> LB Legend Par -> BF Spatial UTCI -> Stream Filter -> LB Preview
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    # --- Top row: Probe grid -> PostProcess -> Load Probe Result ---
    ppg = s5.comp("BF Post Probe Grid", 400.0, 80.0, nick="PostProbeGrid")
    m_probe = s5.named_mesh("probe_z1.5m", probe_mesh)
    p_pname = s5.compact_panel("probe_z1.5m", width=92, height=17)
    p_pfields = s5.panel(
        "U\nT\nw\np_rgh", 0, 0, nick="Probe Fields",
        width=68, height=72, multiline=True,
    )
    s5.stack_inputs_aligned(ppg, [
        ("_geo", m_probe),
        ("_name_", p_pname),
        ("_fields_", p_pfields),
    ], gap_x=48.0, min_gap_y=8.0)
    ppg_grp = [ppg, m_probe, p_pname, p_pfields]

    rpp = s5.comp("BF Run PostProcess", 0, 0, nick="RunPostProcess")
    s5.align_right_of_port(rpp, ppg, src_out="probe_cloud", dst_port="samplers_", gap_x=175.0)
    s5.wire(ppg, rpp, "samplers_", "probe_cloud")
    cap_sol = s5.named_data("solution", "umcf_solution")
    t_post = s5.toggle("Run study", False, 0, 0)
    s5.align_left_of_port(cap_sol, rpp, "_case_dir", gap_x=48.0)
    s5.wire(cap_sol, rpp, "_case_dir")
    s5.align_left_of_port(t_post, rpp, "_run", gap_x=48.0)
    s5.wire(t_post, rpp, "_run")
    _shift_below_group([t_post], [cap_sol], clearance=24.0)

    ppg_right = float(_refresh_layout(ppg).Right)
    rpp_in_left = min(float(_refresh_layout(cap_sol).Left), float(_refresh_layout(t_post).Left))
    if rpp_in_left < ppg_right + 46.0:
        _shift_group([rpp, cap_sol, t_post], (ppg_right + 46.0) - rpp_in_left, 0.0)
    rpp_grp = [rpp, cap_sol, t_post]

    lpr = s5.comp("BF Load Probe Result", 0, 0, nick="LoadProbeRes")
    s5.align_right_of_port(lpr, rpp, src_out="result_json", dst_port="_probe_result", gap_x=230.0)
    s5.wire(rpp, lpr, "_probe_result", "result_json")
    vl_field = s5.value_list(
        "Field",
        [
            ("Wind speed (m/s)", '"U"'),
            ("Horizontal (m/s)", '"Uxy"'),
            ("Air temp (C)", '"T_C"'),
            ("Air temp (K)", '"T"'),
            ("Humidity (kg/kg)", '"w"'),
            ("p_rgh (Pa)", '"p_rgh"'),
        ],
        selected_idx=1,
    )
    p_arr = s5.panel("0.33", 0, 0, nick="Arrows", width=56, height=20)
    s5.stack_inputs_aligned(lpr, [
        ("_field_", vl_field),
        ("vector_scale_", p_arr),
    ], gap_x=48.0, min_gap_y=10.0)

    rpp_right = float(_refresh_layout(rpp).Right)
    lpr_in_left = min(float(_refresh_layout(vl_field).Left), float(_refresh_layout(p_arr).Left))
    if lpr_in_left < rpp_right + 46.0:
        _shift_group([lpr, vl_field, p_arr], (rpp_right + 46.0) - lpr_in_left, 0.0)
    lpr_grp = [lpr, vl_field, p_arr]
    top_row_s5 = ppg_grp + rpp_grp + lpr_grp

    # --- Bottom row: Nuanced Palette -> Spatial UTCI -> Stream Filter -> LB Preview ---
    utci = s5.comp("BF Spatial UTCI", 760.0, 520.0, nick="SpatialUTCI")
    cap_res = s5.named_data("ProbeResult", sample_res)
    p_mrt = s5.panel("45.0", 0, 0, nick="MRT [C]", width=66, height=20)
    lp = s5.comp("LB Legend Parameters", 0, 0, nick="LegendPar")

    s5.stack_inputs_aligned(utci, [
        ("_probe_result", cap_res),
        ("_mrt_c_", p_mrt),
        ("legend_par_", lp, "leg_par"),
    ], gap_x=52.0, min_gap_y=12.0)

    cr = s5.comp("LB Color Range", 0, 0, nick="ColRange")
    s5.align_left_of_port(cr, lp, "colors_", src_out="colors", gap_x=52.0)
    s5.wire(cr, lp, "colors_", "colors")
    vl_col = s5.value_list(
        "Colors",
        [
            ("Ladybug", "0"),
            ("Nuanced", "1"),
            ("Thermal", "8"),
            ("Viridis", "28"),
        ],
        selected_idx=1,
    )
    s5.align_left_of_port(vl_col, cr, "_index_", gap_x=48.0)
    s5.wire(vl_col, cr, "_index_")

    sf = s5.stream_filter(float(_refresh_layout(utci).Right) + 205.0, 480.0, n_streams=2, nick="Layer")
    vl_show = s5.value_list(
        "Show",
        [("Sampled field", "0"), ("UTCI / RH", "1")],
        selected_idx=1,
    )
    cap_fvis = s5.named_data("Field VisSet", "sampled_vis_set")
    s5.stack_inputs_aligned(sf, [
        ("G", vl_show),
        ("0", cap_fvis),
    ], gap_x=48.0, min_gap_y=10.0)
    s5.wire(utci, sf, "1", "vis_set")

    utci_right = float(_refresh_layout(utci).Right)
    sf_in_left = min(float(_refresh_layout(vl_show).Left), float(_refresh_layout(cap_fvis).Left))
    if sf_in_left < utci_right + 44.0:
        _shift_group([sf, vl_show, cap_fvis], (utci_right + 44.0) - sf_in_left, 0.0)

    pvs = s5.comp("LB Preview VisualizationSet", 0, 0, nick="VisSet")
    s5.align_right_of_port(pvs, sf, src_out="S", dst_port="_vis_set", gap_x=225.0)
    s5.wire(sf, pvs, "_vis_set", "S")

    cap_ctx = s5.named_data("Context VisSet", "canyon_context")
    lp2d = s5.comp("LB Legend 2D Parameters", 0, 0, nick="Legend2D")
    vl_met = s5.value_list(
        "Metric",
        [
            ("UTCI (C)", '"Universal Thermal Climate Index"'),
            ("Humidity (%)", '"Relative Humidity"'),
        ],
        selected_idx=0,
    )
    s5.stack_inputs_aligned(pvs, [
        ("leg_par2d_", lp2d, "leg_par2d"),
        ("data_set_", vl_met),
    ], gap_x=50.0, min_gap_y=12.0)
    s5.align_left_of_port(cap_ctx, pvs, "_vis_set", gap_x=50.0, y_offset=-36.0)
    s5.wire(cap_ctx, pvs, "_vis_set")
    _shift_below_group([lp2d, vl_met], [cap_ctx], clearance=52.0)

    sf_right = float(_refresh_layout(sf).Right)
    pvs_in_left = min(float(_refresh_layout(o).Left) for o in (cap_ctx, lp2d, vl_met))
    if pvs_in_left < sf_right + 48.0:
        _shift_group([pvs, cap_ctx, lp2d, vl_met], (sf_right + 48.0) - pvs_in_left, 0.0)

    bot_row_s5 = [utci, cap_res, p_mrt, lp, cr, vl_col, sf, vl_show, cap_fvis, pvs, cap_ctx, lp2d, vl_met]
    _shift_below_group(bot_row_s5, top_row_s5, clearance=56.0)

    # Wire legend_par_ from bottom-row LegendPar to top-row LoadProbeRes? Keep separate
    # capsule or leave bottom row visually clean so no vertical wire crosses panels.
    _assert_snippet_no_overlap(s5, "gh_snippet_05_post_utci_preview.png")
    outputs["gh_snippet_05_post_utci_preview.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_post_utci_preview.png", zoom=1.10, solve=False
    )

    return outputs
