# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets for umcf-04.

Targets ``examples/grasshopper/umcf/UMCF_04_multiRegion_foamMultiRun_CHT.gh``
(OpenFOAM Foundation v13 ``foamMultiRun`` conjugate heat transfer between an
outdoor ``urbanMicroclimate`` air region ``[0, 20] x [0, 8] x [0, 8] m`` and an
underground ``solid`` soil slab ``[0, 20] x [0, 8] x [-1, 0] m``, combined in a
``20 x 8 x 9 = 1,440``-cell parent ``blockMesh`` split conformally into ``air``
and ``ground_solid``, coupled along ``air_to_ground_solid`` with grass
evapotranspiration and 500 W/m2 solar forcing, audited per region with dual
``BF Check Mesh`` and ``BF Load Mesh``, and post-processed at ``Z = 1.5 m`` for
``U``, ``T``, ``w`` and spatial ``UTCI`` with ``MRT = 42.0 C`` and the
``Nuanced`` palette).

Reuses ``capture_gh_snippets.SnippetBuilder`` so every snippet has straight
horizontal port-aligned wires, zero bounding-box or Sunglasses overlaps, real
Rhino Brep/Mesh/SDK geometry on typed inputs, and zero spurious warning or error
badges.

Run inside Rhino 8 CPython (via ScriptEditor or Rhino MCP ``run_python``):

    from snippets_umcf_04 import build_umcf_04_snippets
    build_umcf_04_snippets("wiki/assets/umcf-04-multiregion-cht")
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
from Grasshopper.Kernel.Types import GH_Brep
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


def _named_brep(builder, nick, breps, x=0.0, y=0.0):
    """Create a named Brep parameter capsule holding real Rhino Brep geometry."""
    p = gh.Kernel.Parameters.Param_Brep()
    p.NickName = nick
    p.Name = nick
    p.IconDisplayMode = GH_IconDisplayMode.name
    p.Hidden = True
    items = breps if isinstance(breps, (list, tuple)) else [breps]
    for item in items:
        if item is not None:
            p.PersistentData.Append(GH_Brep(item))
    builder.doc.AddObject(p, False)
    bne._place_top_left(p, x, y)
    _refresh_layout(p)
    return p


def _make_rhino_box_brep(x0, x1, y0, y1, z0, z1):
    """Create a real closed Rhino Brep box for the air domain or soil slab."""
    box = rg.Box(
        rg.Plane.WorldXY,
        rg.Interval(float(x0), float(x1)),
        rg.Interval(float(y0), float(y1)),
        rg.Interval(float(z0), float(z1)),
    )
    return box.ToBrep()


def _make_rhino_quad_brep(pts):
    """Create a planar 4-corner Rhino Brep surface matching an air boundary face."""
    p0, p1, p2, p3 = (rg.Point3d(float(c[0]), float(c[1]), float(c[2])) for c in pts)
    return rg.Brep.CreateFromCornerPoints(p0, p1, p2, p3, 1e-4)


def _make_probe_grid_rhino_mesh(
    x0=2.0, x1=18.0, y0=1.5, y1=6.5, z=1.5, nx=32, ny=10
):
    """Build a real 32x10 Rhino Mesh at z = 1.50 m matching Air Slice z=1.5."""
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


def _make_sdk_quad_face3d(pts):
    from ladybug_geometry.geometry3d.face import Face3D
    from ladybug_geometry.geometry3d.pointvector import Point3D

    return Face3D([Point3D(float(c[0]), float(c[1]), float(c[2])) for c in pts])


def _build_sample_sdk_objects():
    """Construct real Butterfly SDK objects so typed capsules carry valid data."""
    from ladybug_geometry.geometry3d.pointvector import Point3D
    from butterfly.boundarycondition import PressureOutletBC, SymmetryBC, VelocityInletBC
    from butterfly.face import Face
    from butterfly.mesh import BlockMeshSettings, MeshSettings
    from butterfly.model import Model
    from butterfly.result import ProbeResult
    from butterfly.solver import (
        FluidProperties,
        KEpsilon,
        MultiRegionSettings,
        RegionSpec,
        SolidMaterial,
        SolverSettings,
    )
    from butterfly_grasshopper.umcfutil import (
        UMCFFeature,
        set_umcf_model_properties,
        with_umcf_features,
    )

    inlet_bc = VelocityInletBC(velocity=(2.5, 0.0, 0.0), temperature_k=303.15)
    outlet_bc = PressureOutletBC(gauge_pressure=0.0, temperature_k=303.15, backflow_prevention=True)
    sym_bc = SymmetryBC(planar=True)

    f_inlet = Face(
        "inlet",
        _make_sdk_quad_face3d([(0, 0, 0), (0, 8, 0), (0, 8, 8), (0, 0, 8)]),
        boundary_condition=inlet_bc,
        surface_type="Inlet",
    )
    f_outlet = Face(
        "outlet",
        _make_sdk_quad_face3d([(20, 0, 0), (20, 8, 0), (20, 8, 8), (20, 0, 8)]),
        boundary_condition=outlet_bc,
        surface_type="Outlet",
    )
    f_top = Face(
        "top",
        _make_sdk_quad_face3d([(0, 0, 8), (20, 0, 8), (20, 8, 8), (0, 8, 8)]),
        boundary_condition=sym_bc.duplicate(),
        surface_type="Symmetry",
    )
    f_front = Face(
        "front",
        _make_sdk_quad_face3d([(0, 0, 0), (20, 0, 0), (20, 0, 8), (0, 0, 8)]),
        boundary_condition=sym_bc.duplicate(),
        surface_type="Symmetry",
    )
    f_back = Face(
        "back",
        _make_sdk_quad_face3d([(0, 8, 0), (20, 8, 0), (20, 8, 8), (0, 8, 8)]),
        boundary_condition=sym_bc.duplicate(),
        surface_type="Symmetry",
    )
    air_faces = [f_inlet, f_outlet, f_top, f_front, f_back]

    bm = BlockMeshSettings(min_point=(0.0, 0.0, -1.0), max_point=(20.0, 8.0, 8.0), cell_size=1.0)
    ms = MeshSettings(backend="blockMesh", block_mesh=bm)
    base_model = Model("umcf_04_cht", surfaces=air_faces, mesh_settings=ms, study_type="umcf")

    umcf_model = with_umcf_features(
        base_model,
        [
            UMCFFeature("grass", ["air_to_ground_solid"], grass_height=0.1, lai=2.0, moisture=0.5),
            UMCFFeature("solar_load", ["air_to_ground_solid"], solar_flux=500.0),
        ],
        extra_targets=["air_to_ground_solid"],
    )
    umcf_model.solver_settings = SolverSettings(
        solver="urbanMicroclimate",
        dialect="foundation_v13",
        steady=True,
        end_time=20.0,
        delta_t=1.0,
        write_interval=4.0,
        turbulence_model=KEpsilon(wall_treatment="atm_rough_wall"),
        fluid_properties=FluidProperties(
            reference_temperature_k=303.15,
            buoyancy_model="incompressiblePerfectGas",
        ),
    )
    set_umcf_model_properties(
        umcf_model,
        multi_region=False,
        initial_humidity_ratio=0.010,
        solver_module="urbanMicroclimate",
    )

    solid_reg = RegionSpec(
        name="ground_solid",
        solver="solid",
        solid_material=SolidMaterial.soil(),
        initial_temperature_k=24.0 + 273.15,
        cell_zone_box=((0.0, 0.0, -1.0), (20.0, 8.0, 0.0)),
        outer_temperature_k=20.0 + 273.15,
        surface_heat_flux_w_m2=350.0,
    )
    fluid_reg = RegionSpec(
        name="air",
        solver="urbanMicroclimate",
        steady=True,
        initial_temperature_k=30.0 + 273.15,
        cell_zone_box=((0.0, 0.0, 0.0), (20.0, 8.0, 8.0)),
    )
    mr_model = umcf_model.duplicate()
    mr_model.solver_settings.solver = "foamMultiRun"
    mr_model.solver_settings.multi_region = MultiRegionSettings(
        regions=[fluid_reg, solid_reg],
        n_outer_correctors=1,
        n_energy_correctors=1,
    )

    sample_pts = [Point3D(x, 4.0, 1.5) for x in (2.25, 10.0, 17.75)]
    sample_res = ProbeResult(
        "air_z15",
        sample_pts,
        {
            "U": [[2.50, 0.0, 0.0], [2.46, 0.0, 0.0], [2.44, 0.0, 0.0]],
            "T": [303.10, 302.95, 302.85],
            "w": [0.0100, 0.0101, 0.0102],
        },
    )
    return air_faces, solid_reg, base_model, umcf_model, mr_model, sample_res


def build_umcf_04_snippets(output_dir):
    """Generate 5 port-aligned, zero-warning Grasshopper snippets for umcf-04."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    brep_inlet = _make_rhino_quad_brep([(0, 0, 0), (0, 8, 0), (0, 8, 8), (0, 0, 8)])
    brep_outlet = _make_rhino_quad_brep([(20, 0, 0), (20, 8, 0), (20, 8, 8), (20, 0, 8)])
    brep_syms = [
        _make_rhino_quad_brep([(0, 0, 8), (20, 0, 8), (20, 8, 8), (0, 8, 8)]),
        _make_rhino_quad_brep([(0, 0, 0), (20, 0, 0), (20, 0, 8), (0, 0, 8)]),
        _make_rhino_quad_brep([(0, 8, 0), (20, 8, 0), (20, 8, 8), (0, 8, 8)]),
    ]
    brep_ground_slab = _make_rhino_box_brep(0.0, 20.0, 0.0, 8.0, -1.0, 0.0)
    brep_air_box = _make_rhino_box_brep(0.0, 20.0, 0.0, 8.0, 0.0, 8.0)
    probe_mesh = _make_probe_grid_rhino_mesh()

    air_faces, solid_reg, base_model, umcf_model, mr_model, sample_res = _build_sample_sdk_objects()

    # ------------------------------------------------------------------
    # Snippet 1: Air Region Boundaries (Inlet, Outlet, Symmetry) & Solid Soil Region
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()

    # Lane 1 (top-left): VelocityInletBC -> BF Face (inlet)
    bc_in = s1.comp("BF Boundary Condition", 420.0, 60.0, nick="InletBC")
    p_in_type = s1.compact_panel("VelocityInletBC", width=116, height=17)
    p_in_vel = s1.panel("2.50, 0.00, 0.00", 0, 0, nick="Wind U [m/s]", width=108, height=20)
    p_in_t = s1.panel("30.0", 0, 0, nick="Air T [C]", width=66, height=20)
    s1.stack_inputs_aligned(bc_in, [
        ("_bc_type_", p_in_type),
        ("velocity_", p_in_vel),
        ("temperature_c_", p_in_t),
    ], gap_x=48.0, min_gap_y=8.0)

    f_in = s1.comp("BF Face", 0, 0, nick="InletFace")
    s1.align_right_of_port(f_in, bc_in, src_out="bc", dst_port="_bc_", gap_x=170.0)
    s1.wire(bc_in, f_in, "_bc_", "bc")
    b_in_geo = _named_brep(s1, "Inlet Face", brep_inlet)
    p_in_name = s1.compact_panel("inlet", width=56, height=17)
    s1.stack_inputs_aligned(f_in, [
        ("_geo", b_in_geo),
        ("_name_", p_in_name),
    ], gap_x=46.0, min_gap_y=8.0)

    bc_in_right = float(_refresh_layout(bc_in).Right)
    f_in_in_left = min(float(_refresh_layout(b_in_geo).Left), float(_refresh_layout(p_in_name).Left))
    if f_in_in_left < bc_in_right + 44.0:
        _shift_group([f_in, b_in_geo, p_in_name], (bc_in_right + 44.0) - f_in_in_left, 0.0)
    lane1 = [bc_in, p_in_type, p_in_vel, p_in_t, f_in, b_in_geo, p_in_name]

    # Lane 2 (mid-left): PressureOutletBC -> BF Face (outlet)
    bc_out = s1.comp("BF Boundary Condition", 420.0, 340.0, nick="OutletBC")
    p_out_type = s1.compact_panel("PressureOutletBC", width=124, height=17)
    p_out_t = s1.panel("30.0", 0, 0, nick="Ref T [C]", width=66, height=20)
    s1.stack_inputs_aligned(bc_out, [
        ("_bc_type_", p_out_type),
        ("temperature_c_", p_out_t),
    ], gap_x=48.0, min_gap_y=8.0)

    f_out = s1.comp("BF Face", 0, 0, nick="OutletFace")
    s1.align_right_of_port(f_out, bc_out, src_out="bc", dst_port="_bc_", gap_x=170.0)
    s1.wire(bc_out, f_out, "_bc_", "bc")
    b_out_geo = _named_brep(s1, "Outlet Face", brep_outlet)
    p_out_name = s1.compact_panel("outlet", width=60, height=17)
    s1.stack_inputs_aligned(f_out, [
        ("_geo", b_out_geo),
        ("_name_", p_out_name),
    ], gap_x=46.0, min_gap_y=8.0)

    bc_out_right = float(_refresh_layout(bc_out).Right)
    f_out_in_left = min(float(_refresh_layout(b_out_geo).Left), float(_refresh_layout(p_out_name).Left))
    if f_out_in_left < bc_out_right + 44.0:
        _shift_group([f_out, b_out_geo, p_out_name], (bc_out_right + 44.0) - f_out_in_left, 0.0)
    lane2 = [bc_out, p_out_type, p_out_t, f_out, b_out_geo, p_out_name]
    _shift_below_group(lane2, lane1, clearance=44.0)

    # Lane 3 (bottom-left): SymmetryBC -> BF Face (top, front, back)
    bc_sym = s1.comp("BF Boundary Condition", 420.0, 620.0, nick="SymmetryBC")
    p_sym_type = s1.compact_panel("SymmetryBC", width=96, height=17)
    s1.stack_inputs_aligned(bc_sym, [("_bc_type_", p_sym_type)], gap_x=48.0, min_gap_y=8.0)

    f_sym = s1.comp("BF Face", 0, 0, nick="SymFaces")
    s1.align_right_of_port(f_sym, bc_sym, src_out="bc", dst_port="_bc_", gap_x=175.0)
    s1.wire(bc_sym, f_sym, "_bc_", "bc")
    b_sym_geo = _named_brep(s1, "Sym Faces", brep_syms)
    p_sym_names = s1.panel(
        "top\nfront\nback", 0, 0, nick="Sym Names", width=66, height=56, multiline=True
    )
    p_sym_ftype = s1.compact_panel("Symmetry", width=76, height=17)
    s1.stack_inputs_aligned(f_sym, [
        ("_geo", b_sym_geo),
        ("_name_", p_sym_names),
        ("_type_", p_sym_ftype),
    ], gap_x=46.0, min_gap_y=6.0)

    bc_sym_right = float(_refresh_layout(bc_sym).Right)
    f_sym_in_left = min(
        float(_refresh_layout(o).Left) for o in (b_sym_geo, p_sym_names, p_sym_ftype)
    )
    if f_sym_in_left < bc_sym_right + 44.0:
        _shift_group([f_sym, b_sym_geo, p_sym_names, p_sym_ftype], (bc_sym_right + 44.0) - f_sym_in_left, 0.0)
    lane3 = [bc_sym, p_sym_type, f_sym, b_sym_geo, p_sym_names, p_sym_ftype]
    _shift_below_group(lane3, lane1 + lane2, clearance=44.0)

    # Right column: BF Solid Region (ground_solid, soil, 24 C init, 20 C outer, 350 W/m2)
    sol_reg = s1.comp("BF Solid Region", 1220.0, 220.0, nick="SolidRegion")
    p_sname = s1.compact_panel("ground_solid", width=96, height=17)
    b_slab = _named_brep(s1, "Ground Slab (-1..0m)", brep_ground_slab)
    p_smat = s1.compact_panel("soil", width=54, height=17)
    p_sinit = s1.panel("24.0", 0, 0, nick="Init T [C]", width=66, height=20)
    p_souter = s1.panel("20.0", 0, 0, nick="Outer T [C]", width=74, height=20)
    p_sflux = s1.panel("350.0", 0, 0, nick="Flux [W/m2]", width=82, height=20)

    s1.stack_inputs_aligned(sol_reg, [
        ("_name", p_sname),
        ("_geo", b_slab),
        ("_material_", p_smat),
        ("_init_temp_c_", p_sinit),
        ("outer_temp_c_", p_souter),
        ("heat_flux_", p_sflux),
    ], gap_x=52.0, min_gap_y=8.0)

    left_max_x = max(
        float(_refresh_layout(f_in).Right),
        float(_refresh_layout(f_out).Right),
        float(_refresh_layout(f_sym).Right),
    )
    sol_grp = [sol_reg, p_sname, b_slab, p_smat, p_sinit, p_souter, p_sflux]
    sol_left, _, _, _ = _group_bounds(sol_grp)
    if sol_left < left_max_x + 76.0:
        _shift_group(sol_grp, (left_max_x + 76.0) - sol_left, 0.0)

    _assert_snippet_no_overlap(s1, "gh_snippet_01_air_faces_and_solid_region.png")
    outputs["gh_snippet_01_air_faces_and_solid_region.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_air_faces_and_solid_region.png", zoom=1.10, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 2: Combined Parent BlockMesh Settings (-1..8 m) & Base BF Model
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()

    bm_c = s2.comp("BF BlockMesh Settings", 460.0, 120.0, nick="BlockMesh")
    p_bmin = s2.panel("0, 0, -1", 0, 0, nick="Min Pt [m]", width=78, height=20)
    p_bmax = s2.panel("20, 8, 8", 0, 0, nick="Max Pt [m]", width=78, height=20)
    p_bcell = s2.panel("1.0", 0, 0, nick="Cell [m]", width=66, height=20)
    s2.stack_inputs_aligned(bm_c, [
        ("_min_pt", p_bmin),
        ("_max_pt", p_bmax),
        ("_cell_size_", p_bcell),
    ], gap_x=52.0, min_gap_y=12.0)

    mdl = s2.comp("BF Model", 0, 0, nick="Model")
    s2.align_right_of_port(mdl, bm_c, src_out="block_mesh", dst_port="mesh_settings_", gap_x=220.0)
    s2.wire(bm_c, mdl, "mesh_settings_", "block_mesh")

    cap_faces = s2.named_data("Air Boundary Faces", air_faces)
    p_st = s2.compact_panel("umcf", width=54, height=17)
    p_mname = s2.compact_panel("umcf_04_cht", width=98, height=17)
    s2.stack_inputs_aligned(mdl, [
        ("faces_", cap_faces),
        ("_study_type_", p_st),
        ("_name_", p_mname),
    ], gap_x=48.0, min_gap_y=10.0)

    bm_right = float(_refresh_layout(bm_c).Right)
    mdl_in_left = min(
        float(_refresh_layout(o).Left) for o in (cap_faces, p_st, p_mname)
    )
    if mdl_in_left < bm_right + 52.0:
        _shift_group([mdl, cap_faces, p_st, p_mname], (bm_right + 52.0) - mdl_in_left, 0.0)

    _assert_snippet_no_overlap(s2, "gh_snippet_02_blockmesh_and_model.png")
    outputs["gh_snippet_02_blockmesh_and_model.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_blockmesh_and_model.png", zoom=1.20, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: Dual UMCF Surface Props (Grass + Solar Load), UMCF Props & MultiRegion Recipe
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()

    # Lane 1 (top-left): BF UMCF Surface Props #1 (grass on air_to_ground_solid)
    sp_grass = s3.comp("BF UMCF Surface Props", 420.0, 60.0, nick="GrassProps")
    p_gp = s3.compact_panel("air_to_ground_solid", width=138, height=17)
    p_glc = s3.compact_panel("grass", width=58, height=17)
    p_glai = s3.panel("2.0", 0, 0, nick="LAI", width=56, height=20)
    p_gmoi = s3.panel("0.5", 0, 0, nick="Moisture", width=66, height=20)
    s3.stack_inputs_aligned(sp_grass, [
        ("_patches", p_gp),
        ("_land_cover_", p_glc),
        ("_lai_", p_glai),
        ("_moisture_", p_gmoi),
    ], gap_x=48.0, min_gap_y=8.0)
    grass_grp = [sp_grass, p_gp, p_glc, p_glai, p_gmoi]

    # Lane 2 (bottom-left): BF UMCF Surface Props #2 (solar_load = 500 W/m2 on air_to_ground_solid)
    sp_solar = s3.comp("BF UMCF Surface Props", 420.0, 400.0, nick="SolarProps")
    p_sp = s3.compact_panel("air_to_ground_solid", width=138, height=17)
    p_slc = s3.compact_panel("solar_load", width=80, height=17)
    p_sflux3 = s3.panel("500.0", 0, 0, nick="Solar [W/m2]", width=82, height=20)
    s3.stack_inputs_aligned(sp_solar, [
        ("_patches", p_sp),
        ("_land_cover_", p_slc),
        ("_solar_flux_", p_sflux3),
    ], gap_x=48.0, min_gap_y=8.0)
    solar_grp = [sp_solar, p_sp, p_slc, p_sflux3]
    _shift_below_group(solar_grp, grass_grp, clearance=46.0)

    # Merge both features
    gb = _refresh_layout(sp_grass)
    sb = _refresh_layout(sp_solar)
    mid_y = 0.5 * (float(gb.Top) + float(sb.Bottom))
    m_feat = s3.merge_comp(float(gb.Right) + 74.0, mid_y - 24.0, 2, nick="Features")
    s3.wire(sp_grass, m_feat, 0, "feature")
    s3.wire(sp_solar, m_feat, 1, "feature")

    # Middle stage: BF UMCF Properties
    umcf_p = s3.comp("BF UMCF Properties", 0, 0, nick="UMCFProps")
    s3.align_right_of_port(umcf_p, m_feat, src_out="R", dst_port="features_", gap_x=175.0)
    s3.wire(m_feat, umcf_p, "features_", "R")

    cap_base = s3.named_data("Base Model", base_model)
    p_w0 = s3.panel("0.010", 0, 0, nick="Init w [kg/kg]", width=86, height=20)
    p_reft = s3.panel("30.0", 0, 0, nick="Ref T [C]", width=66, height=20)
    p_uend = s3.panel("20.0", 0, 0, nick="EndTime", width=66, height=20)
    s3.stack_inputs_aligned(umcf_p, [
        ("_model", cap_base),
        ("_init_humidity_", p_w0),
        ("_ref_temp_c_", p_reft),
        ("_end_time_", p_uend),
    ], gap_x=48.0, min_gap_y=8.0)

    mf_right = float(_refresh_layout(m_feat).Right)
    umcf_in_left = min(
        float(_refresh_layout(o).Left) for o in (cap_base, p_w0, p_reft, p_uend)
    )
    if umcf_in_left < mf_right + 48.0:
        _shift_group(
            [umcf_p, cap_base, p_w0, p_reft, p_uend],
            (mf_right + 48.0) - umcf_in_left,
            0.0,
        )

    # Right stage: BF MultiRegion Recipe
    mr_c = s3.comp("BF MultiRegion Recipe", 0, 0, nick="MultiRegion")
    s3.align_right_of_port(mr_c, umcf_p, src_out="model", dst_port="_model", gap_x=235.0)
    s3.wire(umcf_p, mr_c, "_model", "model")

    cap_sreg = s3.named_data("ground_solid", solid_reg)
    p_fname = s3.compact_panel("air", width=48, height=17)
    p_fsolv = s3.compact_panel("urbanMicroclimate", width=128, height=17)
    b_air = _named_brep(s3, "Air Box (0..8m)", brep_air_box)
    p_finit = s3.panel("30.0", 0, 0, nick="Air T0 [C]", width=68, height=20)
    t_steady = s3.toggle("Steady", True, 0, 0)
    p_mend = s3.panel("20.0", 0, 0, nick="EndTime", width=66, height=20)
    t_run = s3.toggle("Run CHT", False, 0, 0)

    s3.stack_inputs_aligned(mr_c, [
        ("_solid_regions", cap_sreg),
        ("_fluid_name_", p_fname),
        ("_fluid_solver_", p_fsolv),
        ("_fluid_box_", b_air),
        ("_init_temp_c_", p_finit),
        ("_steady_", t_steady),
        ("_end_time_", p_mend),
        ("run_", t_run),
    ], gap_x=50.0, min_gap_y=6.0)

    umcf_right = float(_refresh_layout(umcf_p).Right)
    mr_in_left = min(
        float(_refresh_layout(o).Left)
        for o in (cap_sreg, p_fname, p_fsolv, b_air, p_finit, t_steady, p_mend, t_run)
    )
    if mr_in_left < umcf_right + 52.0:
        _shift_group(
            [mr_c, cap_sreg, p_fname, p_fsolv, b_air, p_finit, t_steady, p_mend, t_run],
            (umcf_right + 52.0) - mr_in_left,
            0.0,
        )

    _assert_snippet_no_overlap(s3, "gh_snippet_03_umcf_props_and_multiregion.png")
    outputs["gh_snippet_03_umcf_props_and_multiregion.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_umcf_props_and_multiregion.png", zoom=1.08, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Model Validation, BC Preview, Dual-Region CheckMesh & Air LoadMesh Slice
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()

    # Left lane: MultiRegion Model -> BF Visualize by BC + BF Validate Model
    cap_mrmdl = s4.named_data("MultiRegion Model", mr_model, 120.0, 180.0)
    left_col_x = float(_refresh_layout(cap_mrmdl).Right) + 190.0

    viz = s4.comp("BF Visualize by BC", left_col_x, 60.0, nick="VizByBC")
    s4.wire(cap_mrmdl, viz, "_bf_objs")
    row_viz = [viz]

    val = s4.comp("BF Validate Model", left_col_x, 220.0, nick="ValidateModel")
    t_val = s4.toggle("Validate", True, 0, 0)
    s4.wire(cap_mrmdl, val, "_model")
    s4.align_left_of_port(t_val, val, "_validate", gap_x=48.0)
    s4.wire(t_val, val, "_validate")
    row_val = [val, t_val]
    _shift_below_group(row_val, row_viz, clearance=46.0)

    mid_left_x, _, _, _ = _group_bounds(row_viz + row_val)
    cap_right = float(_refresh_layout(cap_mrmdl).Right)
    if mid_left_x < cap_right + 52.0:
        _shift_group(row_viz + row_val, (cap_right + 52.0) - mid_left_x, 0.0)

    # Right lane: case_dir -> BF Check Mesh (air), BF Check Mesh (ground_solid), BF Load Mesh (air, Slice Y=4)
    left_block_right = max(float(_refresh_layout(viz).Right), float(_refresh_layout(val).Right))
    cap_cdir = s4.named_data("case_dir", "case_umcf_04_cht", left_block_right + 96.0, 340.0)
    audit_x = float(_refresh_layout(cap_cdir).Right) + 285.0

    # CheckMesh #1 (air)
    chk_air = s4.comp("BF Check Mesh", audit_x, 50.0, nick="CheckMesh Air")
    p_rair = s4.compact_panel("air", width=50, height=17)
    t_cair = s4.toggle("Check Air", False, 0, 0)
    s4.wire(cap_cdir, chk_air, "_case_dir")
    s4.stack_inputs_aligned(chk_air, [
        ("region_", p_rair),
        ("_run", t_cair),
    ], gap_x=38.0, min_gap_y=8.0)
    grp_cair = [chk_air, p_rair, t_cair]

    # CheckMesh #2 (ground_solid)
    chk_sol = s4.comp("BF Check Mesh", audit_x, 260.0, nick="CheckMesh Soil")
    p_rsol = s4.compact_panel("ground_solid", width=96, height=17)
    t_csol = s4.toggle("Check Soil", False, 0, 0)
    s4.wire(cap_cdir, chk_sol, "_case_dir")
    s4.stack_inputs_aligned(chk_sol, [
        ("region_", p_rsol),
        ("_run", t_csol),
    ], gap_x=38.0, min_gap_y=8.0)
    grp_csol = [chk_sol, p_rsol, t_csol]
    _shift_below_group(grp_csol, grp_cair, clearance=46.0)

    # LoadMesh (air, Slice Y=4)
    ldm = s4.comp("BF Load Mesh", audit_x, 480.0, nick="LoadMesh Air")
    slice_plane = rg.Plane(rg.Point3d(10.0, 4.0, 4.0), rg.Vector3d(0.0, -1.0, 0.0))
    cap_slice = s4.named_data("Slice Y=4", slice_plane)
    p_lreg = s4.compact_panel("air", width=50, height=17)
    t_ldm = s4.toggle("LoadMesh", False, 0, 0)
    s4.wire(cap_cdir, ldm, "_case_dir")
    s4.stack_inputs_aligned(ldm, [
        ("slice_plane_", cap_slice),
        ("region_", p_lreg),
        ("_load", t_ldm),
    ], gap_x=38.0, min_gap_y=10.0)
    grp_ldm = [ldm, cap_slice, p_lreg, t_ldm]
    _shift_below_group(grp_ldm, grp_cair + grp_csol, clearance=46.0)

    audit_all = grp_cair + grp_csol + grp_ldm
    audit_left, _, _, _ = _group_bounds(audit_all)
    cdir_right = float(_refresh_layout(cap_cdir).Right)
    if audit_left < cdir_right + 115.0:
        _shift_group(audit_all, (cdir_right + 115.0) - audit_left, 0.0)

    _assert_snippet_no_overlap(s4, "gh_snippet_04_validate_and_dual_checkmesh.png")
    outputs["gh_snippet_04_validate_and_dual_checkmesh.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_validate_and_dual_checkmesh.png", zoom=1.12, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: Decoupled Z=1.5 m Air PostProcess, Spatial UTCI (MRT=42 C) & Preview
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()

    # --- Top row: Air Slice z=1.5 -> BF Post Probe Grid -> BF Run PostProcess (air) -> BF Load Probe Result ---
    ppg = s5.comp("BF Post Probe Grid", 400.0, 80.0, nick="PostProbeGrid")
    m_probe = s5.named_mesh("Air Slice z=1.5", probe_mesh)
    p_pname = s5.compact_panel("air_z15", width=72, height=17)
    p_pfields = s5.panel(
        "U\nT\nw", 0, 0, nick="Fields", width=56, height=58, multiline=True
    )
    s5.stack_inputs_aligned(ppg, [
        ("_geo", m_probe),
        ("_name_", p_pname),
        ("_fields_", p_pfields),
    ], gap_x=48.0, min_gap_y=8.0)
    ppg_grp = [ppg, m_probe, p_pname, p_pfields]

    rpp = s5.comp("BF Run PostProcess", 0, 0, nick="RunPostProcess")
    s5.align_right_of_port(rpp, ppg, src_out="probe_cloud", dst_port="samplers_", gap_x=180.0)
    s5.wire(ppg, rpp, "samplers_", "probe_cloud")
    cap_sol = s5.named_data("solution", "cht_solution")
    p_ppreg = s5.compact_panel("air", width=50, height=17)
    t_post = s5.toggle("PostProcess", False, 0, 0)
    s5.stack_inputs_aligned(rpp, [
        ("_case_dir", cap_sol),
        ("region_", p_ppreg),
        ("_run", t_post),
    ], gap_x=48.0, min_gap_y=12.0)

    ppg_right = float(_refresh_layout(ppg).Right)
    rpp_in_left = min(
        float(_refresh_layout(o).Left) for o in (cap_sol, p_ppreg, t_post)
    )
    if rpp_in_left < ppg_right + 48.0:
        _shift_group([rpp, cap_sol, p_ppreg, t_post], (ppg_right + 48.0) - rpp_in_left, 0.0)
    rpp_grp = [rpp, cap_sol, p_ppreg, t_post]

    lpr = s5.comp("BF Load Probe Result", 0, 0, nick="LoadProbeRes")
    s5.align_right_of_port(lpr, rpp, src_out="result_json", dst_port="_probe_result", gap_x=235.0)
    s5.wire(rpp, lpr, "_probe_result", "result_json")
    vl_field = s5.value_list(
        "Field",
        [
            ("Wind speed (m/s)", '"U"'),
            ("Air temp (C)", '"T_C"'),
            ("Air temp (K)", '"T"'),
            ("Humidity (kg/kg)", '"w"'),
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
    if lpr_in_left < rpp_right + 48.0:
        _shift_group([lpr, vl_field, p_arr], (rpp_right + 48.0) - lpr_in_left, 0.0)
    lpr_grp = [lpr, vl_field, p_arr]
    top_row_s5 = ppg_grp + rpp_grp + lpr_grp

    # --- Bottom row: Nuanced Palette -> Spatial UTCI (MRT=42.0 C) -> Stream Filter -> LB Preview ---
    utci = s5.comp("BF Spatial UTCI", 760.0, 520.0, nick="SpatialUTCI")
    cap_res = s5.named_data("ProbeResult", sample_res)
    p_mrt = s5.panel("42.0", 0, 0, nick="MRT [C]", width=66, height=20)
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

    cap_ctx = s5.named_data("Context VisSet", "cht_context")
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

    bot_row_s5 = [
        utci, cap_res, p_mrt, lp, cr, vl_col, sf, vl_show, cap_fvis,
        pvs, cap_ctx, lp2d, vl_met,
    ]
    _shift_below_group(bot_row_s5, top_row_s5, clearance=56.0)

    _assert_snippet_no_overlap(s5, "gh_snippet_05_post_utci_preview.png")
    outputs["gh_snippet_05_post_utci_preview.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_post_utci_preview.png", zoom=1.10, solve=False
    )

    return outputs
