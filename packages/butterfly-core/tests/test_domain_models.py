# coding: utf-8
"""Tests for BoundaryConditions, Surfaces, Zones, Refinements, Mesh, Solver, Probes, Results."""
import math
import pytest
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from butterfly.boundarycondition import (
    ABLInletBC,
    BoundaryCondition,
    CoupledThermalBC,
    EmptyBC,
    HumanRespirationBC,
    OpeningBC,
    PressureOutletBC,
    RecirculationBC,
    SymmetryBC,
    VelocityInletBC,
    WallBC,
    boundary_condition_from_dict,
)
from butterfly.geometry import BoundingBox3D
from butterfly.mesh import (
    BlockMeshSettings,
    CFMeshSettings,
    LayerSettings,
    MeshQualityReport,
    MeshQualityThresholds,
    MeshSettings,
    SnappyHexMeshSettings,
    WindTunnelBuilder,
)
from butterfly.probe import (
    CuttingPlane,
    IsoSurface,
    PatchSample,
    PostProcessSettings,
    ProbeCloud,
    StreamLines,
)
from butterfly.refinement import RefinementRegion
from butterfly.result import (
    IAQResult,
    MeshResult,
    ProbeResult,
    SimulationResult,
    WindComfortResult,
    classify_en16798_co2,
)
from butterfly.solver import (
    FluidProperties,
    IndoorAirflowRecipe,
    IndoorBuoyancyRecipe,
    IndoorCO2Recipe,
    KEpsilon,
    KOmegaSST,
    Laminar,
    OutdoorWindRecipe,
    RNGKEpsilon,
    RealizableKE,
    SolverSettings,
    SpalartAllmaras,
    TurbulenceModel,
    WALE,
)
from butterfly.surface import BoundarySurface
from butterfly.zone import Zone


def _make_box_surfaces(w=10.0, d=10.0, h=20.0):
    """Create 6 closed box BoundarySurfaces representing a building."""
    p000 = Point3D(0, 0, 0)
    p100 = Point3D(w, 0, 0)
    p110 = Point3D(w, d, 0)
    p010 = Point3D(0, d, 0)
    p001 = Point3D(0, 0, h)
    p101 = Point3D(w, 0, h)
    p111 = Point3D(w, d, h)
    p011 = Point3D(0, d, h)
    faces = {
        'bldg_bottom': Face3D([p000, p010, p110, p100]),
        'bldg_top': Face3D([p001, p101, p111, p011]),
        'bldg_south': Face3D([p000, p100, p101, p001]),
        'bldg_north': Face3D([p110, p010, p011, p111]),
        'bldg_west': Face3D([p010, p000, p001, p011]),
        'bldg_east': Face3D([p100, p110, p111, p101]),
    }
    return [BoundarySurface(k, f, WallBC(), surface_type='Building') for k, f in faces.items()]


def test_boundary_conditions_roundtrip():
    bcs = [
        WallBC(no_slip=True, roughness_z0=0.1, temperature_k=298.15),
        WallBC(no_slip=False, heat_flux_w_m2=50.0),
        VelocityInletBC(velocity=(2.5, 0.0, 0.0), temperature_k=291.15, turbulence_intensity=0.08),
        ABLInletBC(reference_velocity=8.0, reference_height=10.0, roughness_z0=0.5, flow_direction=(1, 1, 0)),
        PressureOutletBC(gauge_pressure=0.0, backflow_prevention=True),
        OpeningBC(total_pressure=5.0, ambient_temperature_k=295.0, discharge_coefficient=0.65),
        SymmetryBC(planar=True),
        EmptyBC(),
        CoupledThermalBC(neighbor_region='solid_wall', thermal_resistance=0.15, moisture_coupled=True),
    ]
    for bc in bcs:
        d = bc.to_dict()
        restored = BoundaryCondition.from_dict(d)
        assert restored == bc
        assert restored.to_dict() == d
        bc.lock()
        with pytest.raises(AttributeError):
            bc.dummy = 1


def test_surface_stl_and_roundtrip():
    f = Face3D.from_rectangle(4.0, 3.0)
    surf = BoundarySurface(
        'South_Wall',
        f,
        boundary_condition=WallBC(temperature_k=300.0),
        surface_type='Wall',
        refinement_level=(1, 2),
        n_surface_layers=3,
        display_name='South Wall',
        user_data={'hb_identifier': 'Room_1_Face_0'},
    )
    stl = surf.to_stl_string()
    assert stl.startswith('solid South_Wall')
    assert 'facet normal' in stl
    assert stl.endswith('endsolid South_Wall')

    d = surf.to_dict()
    restored = BoundarySurface.from_dict(d)
    assert restored.identifier == 'South_Wall'
    assert restored.refinement_level == (1, 2)
    assert restored.n_surface_layers == 3
    assert restored.area == pytest.approx(12.0)

    # Mesh3D geometry also supported
    mesh_surf = BoundarySurface('Terrain_Patch', f.triangulated_mesh3d, WallBC(roughness_z0=0.3), surface_type='Terrain')
    restored_m = BoundarySurface.from_dict(mesh_surf.to_dict())
    assert isinstance(restored_m.geometry, Mesh3D)
    assert restored_m.area == pytest.approx(12.0)


def test_zone_and_refinement_roundtrip():
    box_faces = [s.geometry for s in _make_box_surfaces(5, 4, 3)]
    zone = Zone(
        'Office_Zone',
        role='porous_media',
        faces=box_faces,
        porosity=0.85,
        darcy_coeff=(100.0, 100.0, 100.0),
        forchheimer_coeff=(1.5, 1.5, 1.5),
        heat_source_w=500.0,
        location_point=(2.5, 2.0, 1.5),
    )
    assert zone.bounding_box.volume == pytest.approx(60.0)
    z2 = Zone.from_dict(zone.to_dict())
    assert z2.identifier == 'Office_Zone'
    assert z2.porosity == 0.85
    assert z2.location_point == Point3D(2.5, 2.0, 1.5)

    ref = RefinementRegion.from_box('Pedestrian_Box', (0, 0, 0), (50, 50, 3), level=2)
    ref2 = RefinementRegion.from_dict(ref.to_dict())
    assert ref2.mode == 'inside'
    assert ref2.levels == ((1e15, 2),)
    assert ref2.bounding_box == BoundingBox3D((0, 0, 0), (50, 50, 3))


def test_probes_and_sanitization(tmp_path):
    mesh = Face3D.from_rectangle(4.0, 4.0).triangulated_mesh3d
    cloud = ProbeCloud.from_mesh3d('Ped_Grid', mesh, fields=('U', 'p', 'T'), offset=1.5)
    assert len(cloud.points) == len(mesh.face_centroids)
    assert all(p.z == pytest.approx(1.5) for p in cloud.points)

    # Index-preserving point sanitization with out-of-domain point
    mixed = ProbeCloud.from_points(
        'Mixed_Probes',
        [(1, 1, 1), (50, 50, 1), (2, 2, 1), (-5, 0, 1)],
        fields=('U',),
    )
    valid_idx, valid_pts, oob_idx = mixed.sanitize_points((0, 0, 0), (10, 10, 10))
    assert valid_idx == [0, 2]
    assert oob_idx == [1, 3]
    assert len(valid_pts) == 2

    # Radiance .pts loading
    pts_file = tmp_path / 'grid.pts'
    pts_file.write_text('# header\n1.0 2.0 1.5 0 0 1\n3.0 4.0 1.5 0 0 1\n', encoding='utf-8')
    rad_cloud = ProbeCloud.from_radiance_pts('Rad_Grid', str(pts_file))
    assert len(rad_cloud.points) == 2
    assert rad_cloud.points[0] == Point3D(1.0, 2.0, 1.5)

    pp = PostProcessSettings(
        probe_clouds=[cloud],
        cutting_planes=[CuttingPlane('Slice_Z15', (0, 0, 1.5), (0, 0, 1))],
        iso_surfaces=[IsoSurface('Plume_300K', iso_field='T', iso_value=300.0)],
        patch_samples=[PatchSample('Facade_Cp', patches=('bldg_south',), fields=('p',))],
        stream_lines=[StreamLines('Flow_Lines', seed_points=[(0, 5, 1.5), (0, 5, 3.0)])],
    )
    pp2 = PostProcessSettings.from_dict(pp.to_dict())
    assert len(pp2.probe_clouds) == 1
    assert len(pp2.cutting_planes) == 1
    assert len(pp2.iso_surfaces) == 1
    assert len(pp2.patch_samples) == 1
    assert len(pp2.stream_lines) == 1


def test_mesh_settings_and_wind_tunnel_cost732():
    bldg = _make_box_surfaces(w=10.0, d=10.0, h=20.0)
    builder = WindTunnelBuilder(
        bldg,
        wind_speed=6.0,
        wind_direction_deg=270.0,  # West wind -> +X flow
        roughness_z0=0.25,
    )
    assert builder.h_max == pytest.approx(20.0)
    assert builder.flow_direction.x == pytest.approx(1.0)

    rect = builder.build_rectangular_domain()
    bb = rect['bounding_box']
    # COST 732: 5H upwind (100m), 15H downwind (300m), >=5H top (120m total), BR <= 3%
    assert bb.min_point.x == pytest.approx(-100.0)
    assert bb.max_point.x == pytest.approx(10.0 + 300.0)
    assert bb.max_point.z == pytest.approx(120.0)
    assert rect['blockage_ratio'] <= 0.03 + 1e-9
    assert len(rect['surfaces']) == 6

    # Cylindrical 12-sector wind-rose domain
    cyl = builder.build_cylindrical_domain(n_sectors=12)
    assert len(cyl['surfaces']) == 14  # 12 sectors + ground + top
    assert cyl['height'] == pytest.approx(120.0)

    ms = MeshSettings(
        backend='snappyHexMesh',
        block_mesh=rect['block_mesh'],
        snappy_hex_mesh=SnappyHexMeshSettings(
            add_layers=True,
            location_in_mesh=rect['location_in_mesh'],
            layers=LayerSettings(enabled=True, n_surface_layers=4),
        ),
        cf_mesh=CFMeshSettings(max_cell_size=2.0),
        quality_thresholds=MeshQualityThresholds(max_non_orthogonality=65.0),
        n_processors=4,
    )
    ms2 = MeshSettings.from_dict(ms.to_dict())
    assert ms2.n_processors == 4
    assert ms2.snappy_hex_mesh.layers.n_surface_layers == 4

    report = MeshQualityReport(
        passed=True,
        n_cells=50000,
        n_faces=155000,
        n_points=54000,
        max_non_orthogonality=42.5,
        avg_non_orthogonality=8.1,
        max_skewness=1.2,
        max_aspect_ratio=12.0,
        min_volume=1e-4,
    )
    assert report.evaluate_thresholds() == []
    rep2 = MeshQualityReport.from_dict(report.to_dict())
    assert rep2.n_cells == 50000


def test_turbulence_solver_and_recipes():
    models = [
        Laminar(),
        KEpsilon(),
        RNGKEpsilon(),
        RealizableKE(),
        KOmegaSST(),
        SpalartAllmaras(),
        WALE(delta='cubeRootVol'),
    ]
    for tm in models:
        tm2 = TurbulenceModel.from_dict(tm.to_dict())
        assert tm2 == tm

    fp = FluidProperties(buoyancy_model='boussinesq')
    assert FluidProperties.from_dict(fp.to_dict()) == fp

    outdoor = OutdoorWindRecipe(wind_speed=7.5, wind_direction_deg=180.0)
    assert OutdoorWindRecipe.from_dict(outdoor.to_dict()).wind_speed == 7.5
    s_out = outdoor.to_solver_settings()
    assert s_out.solver == 'incompressibleFluid'
    assert SolverSettings.from_dict(s_out.to_dict()).solver == 'incompressibleFluid'

    indoor = IndoorAirflowRecipe()
    assert IndoorAirflowRecipe.from_dict(indoor.to_dict()).to_solver_settings().turbulence_model.model_name == 'RNGkEpsilon'

    buoy = IndoorBuoyancyRecipe(reference_temperature_k=295.15)
    buoy_solver = IndoorBuoyancyRecipe.from_dict(buoy.to_dict()).to_solver_settings()
    assert buoy_solver.solver == 'fluid'
    assert buoy_solver.fluid_properties.buoyancy_model == 'incompressiblePerfectGas'


def test_results_nan_handling_and_wind_comfort():
    pts = [Point3D(0, 0, 1.5), Point3D(1, 0, 1.5), Point3D(2, 0, 1.5)]
    pr = ProbeResult(
        'Ped_Results',
        points=pts,
        fields={
            'U': [[3.0, 4.0, 0.0], [float('nan'), float('nan'), float('nan')], [0.0, 2.0, 0.0]],
            'p': [1.2, float('nan'), -0.5],
        },
        time_step=500.0,
    )
    assert pr.n_valid('U') == 2
    assert pr.n_out_of_domain('U') == 1
    mags = pr.velocity_magnitudes('U')
    assert mags[0] == pytest.approx(5.0)
    assert math.isnan(mags[1])
    assert mags[2] == pytest.approx(2.0)

    # RFC 8259 JSON serialization converts NaN -> None
    d = pr.to_dict()
    assert d['fields']['U'][1] is None
    assert d['fields']['p'][1] is None
    pr2 = ProbeResult.from_dict(d)
    assert pr2.n_out_of_domain('p') == 1

    # Lawson LDDC classification
    # Pt0: calm (2 m/s) -> Sitting
    # Pt1: moderate (5 m/s) -> Standing (P>4=100%, P>6=0%)
    # Pt2: breezy (7 m/s) -> Strolling
    # Pt3: windy (9 m/s) -> BusinessWalking
    # Pt4: very windy (16 m/s) -> Uncomfortable + safety_exceeded=True
    wc_pts = [Point3D(i, 0, 1.5) for i in range(5)]
    speeds = [
        [2.0] * 100,
        [5.0] * 100,
        [7.0] * 100,
        [9.0] * 100,
        [16.0] * 100,
    ]
    lawson = WindComfortResult.classify_lawson_lddc('Plaza_Lawson', wc_pts, speeds)
    assert lawson.categories == ['Sitting', 'Standing', 'Strolling', 'BusinessWalking', 'Uncomfortable']
    assert lawson.safety_exceeded == [False, False, False, False, True]
    assert WindComfortResult.from_dict(lawson.to_dict()).categories == lawson.categories

    # NEN 8100 classification
    nen = WindComfortResult.classify_nen8100(
        'Plaza_NEN',
        [Point3D(0, 0, 1.5), Point3D(1, 0, 1.5)],
        [[3.0] * 100, [6.0] * 15 + [3.0] * 85],  # 0% -> A, 15% -> D
    )
    assert nen.categories == ['A', 'D']

    # Amplification factor combination
    wc_amp = WindComfortResult.from_amplification_factors(
        'Site_Comfort',
        [Point3D(0, 0, 1.5)],
        sector_angles_deg=[0.0, 180.0],
        amplification_by_sector=[[0.5], [1.2]],
        epw_speeds=[6.0, 6.0, 6.0, 6.0],
        epw_directions=[10.0, 350.0, 175.0, 185.0],
        standard='lawson_lddc',
    )
    assert wc_amp.categories == ['Strolling']  # 50% at 3.0 m/s, 50% at 7.2 m/s -> P>6=50%, P>8=0%

    mesh = Face3D.from_rectangle(2, 2).triangulated_mesh3d
    mr = MeshResult('Slice_Res', mesh, {'p': [0.1, 0.2]}, time_step=500)
    sim = SimulationResult(
        case_id='Urban_Wind_01',
        time_step=500.0,
        converged=True,
        residuals={'U': [1.0, 1e-2, 5e-5]},
        probe_results={'Ped_Results': pr},
        mesh_results={'Slice_Res': mr},
        wind_comfort=lawson,
    )
    sim2 = SimulationResult.from_dict(sim.to_dict())
    assert sim2.converged is True
    assert sim2.wind_comfort.standard == 'lawson_lddc'


def test_carbonfly_indoor_bcs_co2_recipe_and_en16798_iaq():
    # Optional co2_ppm on existing inlet/outlet BCs (default None preserved)
    v_default = VelocityInletBC()
    assert v_default.co2_ppm is None
    assert 'co2_ppm' not in v_default.to_dict()
    for bc in (
        VelocityInletBC(velocity=(1.0, 0.0, 0.0), co2_ppm=420.0),
        ABLInletBC(reference_velocity=5.0, co2_ppm=415.0),
        PressureOutletBC(gauge_pressure=0.0, co2_ppm=420.0),
        OpeningBC(total_pressure=0.0, co2_ppm=430.0),
    ):
        d = bc.to_dict()
        assert d['co2_ppm'] == bc.co2_ppm
        restored = boundary_condition_from_dict(d)
        assert restored == bc
        assert restored.co2_ppm == bc.co2_ppm

    # HumanRespirationBC direct & Persily & De Jonge (2017) factory
    resp_default = HumanRespirationBC()
    assert resp_default.mean_jet_speed_m_s == pytest.approx((8.0 / 60000.0) / 0.0002)
    resp_pdj = HumanRespirationBC.from_persily_de_jonge(
        activity_met=1.2,
        body_mass_kg=75.0,
        height_m=1.75,
        age=30,
        sex='average',
        direction=Vector3D(0.0, 2.0, 0.0),
        transient_sinusoidal=True,
    )
    assert resp_pdj.direction == Vector3D(0.0, 1.0, 0.0)
    assert 5.0 < resp_pdj.breathing_rate_l_min < 12.0
    assert 30000.0 < resp_pdj.co2_ppm < 45000.0
    assert resp_pdj.body_heat_flux_w_m2 > 20.0
    assert resp_pdj.transient_sinusoidal is True
    assert boundary_condition_from_dict(resp_pdj.to_dict()) == resp_pdj

    resp_active = HumanRespirationBC.from_persily_de_jonge(activity_met=2.5, sex='male')
    assert resp_active.breathing_rate_l_min > resp_pdj.breathing_rate_l_min

    # RecirculationBC supply & return
    recirc_sup = RecirculationBC(
        pair_patch='ac_return',
        role='supply',
        flow_rate_m3_s=0.2,
        area_m2=0.1,
        direction=(0.0, 0.0, -2.0),
        delta_temp_k=-7.0,
        filtration_efficiency=0.25,
    )
    assert recirc_sup.jet_speed_m_s == pytest.approx(2.0)
    assert recirc_sup.direction == Vector3D(0.0, 0.0, -1.0)
    assert boundary_condition_from_dict(recirc_sup.to_dict()) == recirc_sup
    recirc_ret = RecirculationBC(pair_patch='ac_supply', role='return')
    assert boundary_condition_from_dict(recirc_ret.to_dict()) == recirc_ret

    # SolverSettings CO2 transport defaults & roundtrip
    ss_default = SolverSettings()
    assert ss_default.co2_transport is False
    assert ss_default.ambient_co2_ppm == 420.0
    assert ss_default.co2_diffusivity == pytest.approx(1.6e-5)

    # IndoorCO2Recipe variants: buoyant, isothermal, transient, multicomponent
    r_buoy = IndoorCO2Recipe(buoyant=True, steady=True, ambient_co2_ppm=430.0)
    ss_buoy = r_buoy.to_solver_settings()
    assert ss_buoy.solver == 'fluid'
    assert ss_buoy.co2_transport is True
    assert ss_buoy.ambient_co2_ppm == 430.0
    assert SolverSettings.from_dict(ss_buoy.to_dict()).co2_transport is True
    assert IndoorCO2Recipe.from_dict(r_buoy.to_dict()) == r_buoy

    r_iso = IndoorCO2Recipe(buoyant=False, steady=False)
    ss_iso = r_iso.to_solver_settings()
    assert ss_iso.solver == 'incompressibleFluid'
    assert ss_iso.steady is False
    assert ss_iso.fluid_properties.buoyancy_model == 'none'

    r_mc = IndoorCO2Recipe(multicomponent=True)
    assert r_mc.to_solver_settings().solver == 'multicomponentFluid'

    # EN 16798-1:2019 CO2 IAQ classification with NaN/None preservation
    iaq = classify_en16798_co2(
        [600.0, 1100.0, 1600.0, 2200.0, float('nan'), None],
        outdoor_co2_ppm=420.0,
        identifier='office_iaq',
    )
    assert iaq.categories == ['Category_I', 'Category_II', 'Category_III', 'Category_IV', None, None]
    assert iaq.co2_ppm_values[4] is None and iaq.co2_ppm_values[5] is None
    assert iaq.n_valid == 4 and iaq.n_missing == 2
    assert iaq.category_fractions == {
        'Category_I': 25.0,
        'Category_II': 25.0,
        'Category_III': 25.0,
        'Category_IV': 25.0,
    }
    assert iaq.mean_ppm == pytest.approx(1375.0)
    assert iaq.max_ppm == pytest.approx(2200.0)
    assert iaq.p95_ppm > 2000.0
    assert IAQResult.from_dict(iaq.to_dict()) == iaq
