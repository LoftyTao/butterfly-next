# coding: utf-8
"""Unit tests for LBT SDK alignment: Face, Room, comfort, Model.from_rooms_and_faces, search, dictutil."""
import math
import sys
import types

import pytest
from honeybee.model import Model as HBModel
from honeybee.room import Room as HBRoom
from ladybug.color import Color
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.plane import Plane
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
from ladybug_geometry.geometry3d.polyface import Polyface3D

import butterfly
from butterfly import Face, Room
from butterfly.boundarycondition import (
    ABLInletBC,
    CoupledThermalBC,
    EmptyBC,
    HumanRespirationBC,
    OpeningBC,
    PressureOutletBC,
    RecirculationBC,
    SymmetryBC,
    VelocityInletBC,
    WallBC,
    bc_from_name,
)
from butterfly.comfort import (
    SpatialPMVResult,
    SpatialUTCIResult,
    compute_draught_rate,
    compute_pmv_ppd,
    compute_spatial_pmv,
    compute_spatial_utci,
    compute_utci,
    humidity_ratio_to_rh,
    pmv_comfort_category,
    rh_to_humidity_ratio,
    saturated_vapor_pressure_hpa,
    scale_wind_to_10m,
    specific_humidity_to_rh_pct,
    utci_stress_category,
    utci_thermal_stress_category,
)
from butterfly.dictutil import dict_to_object
from butterfly.face import (
    FACE_TYPES,
    Face as FaceFromModule,
    get_surface_type_from_normal,
    infer_surface_type_from_normal,
)
from butterfly.mesh import MeshSettings
from butterfly.model import Model
from butterfly.result import ProbeResult
from butterfly.search import filter_array_by_keywords, get_attr_nested
from butterfly.solver import RealizableKE
from butterfly.surface import BoundarySurface, SURFACE_TYPES
from butterfly.typing import clean_and_id_string, valid_identifier
from butterfly.zone import Zone


def _make_l_shaped_room_polyface():
    """Construct a closed non-convex L-shaped solid whose bbox center lies OUTSIDE the solid."""
    # L-shape footprint in XY: [0,10]x[0,10] minus [4,10]x[4,10], extruded to z=3
    # Bbox center is (5, 5, 1.5), which is inside the cut-out quadrant (outside the room!).
    pts_bot = [
        Point3D(0.0, 0.0, 0.0),
        Point3D(10.0, 0.0, 0.0),
        Point3D(10.0, 4.0, 0.0),
        Point3D(4.0, 4.0, 0.0),
        Point3D(4.0, 10.0, 0.0),
        Point3D(0.0, 10.0, 0.0),
    ]
    floor_face = Face3D(pts_bot)
    return Polyface3D.from_offset_face(floor_face, 3.0)


# ---------------------------------------------------------------------------
# 1. Face alias, normal inference, BoundarySurface properties & bc_from_name
# ---------------------------------------------------------------------------


def test_face_alias_exports_and_surface_helpers():
    assert Face is BoundarySurface
    assert FaceFromModule is BoundarySurface
    assert butterfly.Face is BoundarySurface
    assert FACE_TYPES == SURFACE_TYPES
    assert valid_identifier(clean_and_id_string('Room Wall #1'))

    f3d = Face3D.from_rectangle(4.0, 3.0)
    face = Face('south_wall', f3d, boundary_condition=WallBC(temperature_k=298.15), surface_type='Wall')
    assert face.bc_type == 'WallBC'
    assert face.normal == f3d.normal
    assert face.center == f3d.center
    assert isinstance(Face.BC_COLORS['WallBC'], Color)
    assert isinstance(Face.TYPE_COLORS['Roof'], Color)

    # Mesh3D-backed Face also computes normal and center
    m3d = f3d.triangulated_mesh3d
    mesh_face = Face('mesh_patch', m3d, boundary_condition=OpeningBC(), surface_type='Opening')
    assert mesh_face.bc_type == 'OpeningBC'
    assert abs(mesh_face.normal.z) == pytest.approx(1.0)
    assert mesh_face.center == Point3D(2.0, 1.5, 0.0)


def test_infer_and_get_surface_type_from_normal():
    # Exact axes
    assert infer_surface_type_from_normal(Vector3D(0, 0, 1)) == 'Roof'
    assert infer_surface_type_from_normal((0, 0, -1)) == 'Floor'
    assert infer_surface_type_from_normal((1, 0, 0)) == 'Wall'
    assert infer_surface_type_from_normal((0, -1, 0)) == 'Wall'
    assert infer_surface_type_from_normal((0, 0, 0)) == 'Wall'

    # 30 deg from +Z (pitched roof): Roof at tol=45, Wall at tol=20
    pitched_up = Vector3D(0.0, math.sin(math.radians(30.0)), math.cos(math.radians(30.0)))
    assert infer_surface_type_from_normal(pitched_up, angle_tolerance=45.0) == 'Roof'
    assert infer_surface_type_from_normal(pitched_up, angle_tolerance=20.0) == 'Wall'

    # 30 deg from -Z (sloped soffit/floor)
    pitched_down = Vector3D(0.0, math.sin(math.radians(30.0)), -math.cos(math.radians(30.0)))
    assert infer_surface_type_from_normal(pitched_down, angle_tolerance=45.0) == 'Floor'
    assert infer_surface_type_from_normal(pitched_down, angle_tolerance=20.0) == 'Wall'

    # Non-unit normal works identically
    assert infer_surface_type_from_normal((0.0, 0.0, 5.0)) == 'Roof'
    assert infer_surface_type_from_normal((0.0, 0.0, -3.0)) == 'Floor'

    # Honeybee-style get_surface_type_from_normal
    assert get_surface_type_from_normal((0, 0, 1), roof_angle=60.0, floor_angle=120.0) == 'Roof'
    assert get_surface_type_from_normal((1, 0, 0), roof_angle=60.0, floor_angle=120.0) == 'Wall'
    assert get_surface_type_from_normal((0, 0, -1), roof_angle=60.0, floor_angle=120.0) == 'Floor'

    with pytest.raises(ValueError):
        infer_surface_type_from_normal((0, 0, 1), angle_tolerance=120.0)


def test_bc_from_name_shorthands():
    assert isinstance(bc_from_name('Wall'), WallBC)
    assert bc_from_name('Wall').no_slip is True
    assert bc_from_name('slip_wall').no_slip is False
    assert isinstance(bc_from_name('Inlet'), VelocityInletBC)
    assert isinstance(bc_from_name('ABL'), ABLInletBC)
    assert isinstance(bc_from_name('Outlet'), PressureOutletBC)
    assert isinstance(bc_from_name('OpeningBC'), OpeningBC)
    assert isinstance(bc_from_name('symmetry'), SymmetryBC)
    assert isinstance(bc_from_name('Empty'), EmptyBC)
    assert isinstance(bc_from_name('Coupled'), CoupledThermalBC)
    assert isinstance(bc_from_name('Respiration'), HumanRespirationBC)
    assert isinstance(bc_from_name('Recirculation'), RecirculationBC)

    # Fresh instances (no shared state)
    w1 = bc_from_name('Wall')
    w2 = bc_from_name('Wall')
    assert w1 is not w2

    with pytest.raises(ValueError):
        bc_from_name('NotABoundaryCondition')
    with pytest.raises(TypeError):
        bc_from_name(123)


# ---------------------------------------------------------------------------
# 2. Room (subclass of Zone with canonical role='room')
# ---------------------------------------------------------------------------


def test_room_from_box_properties_and_schema_roundtrip():
    room = Room.from_box(
        'Office_01',
        origin=(1.0, 2.0, 0.0),
        width=6.0,
        depth=4.0,
        height=3.0,
        boundary_condition=WallBC(no_slip=True, temperature_k=295.15),
        heat_source_w=400.0,
        heat_source_w_m3=5.5,
        porosity=0.95,
        display_name='Main Office',
        user_data={'department': 'R&D'},
    )
    assert isinstance(room, Zone)
    assert isinstance(room, Room)
    assert butterfly.Room is Room
    assert room.role == 'room'
    assert len(room.boundary_surfaces) == 6
    assert len(room.faces) == 6
    assert room.check_solid() is True
    assert room.location_point == Point3D(4.0, 4.0, 1.5)
    assert room.location_in_mesh == Point3D(4.0, 4.0, 1.5)
    assert room.volume_estimate == pytest.approx(72.0)
    assert room.volume == pytest.approx(72.0)
    assert room.floor_area_estimate == pytest.approx(24.0)
    assert room.floor_area == pytest.approx(24.0)
    assert room.heat_source_w == pytest.approx(400.0)
    assert room.heat_source_w_m3 == pytest.approx(5.5)
    assert room.porosity == pytest.approx(0.95)

    # Verify surface types inferred cleanly (1 Floor, 1 Roof, 4 Walls)
    types_list = [s.surface_type for s in room.boundary_surfaces]
    assert types_list.count('Floor') == 1
    assert types_list.count('Roof') == 1
    assert types_list.count('Wall') == 4

    # Verify per-face BC duplication (no shared mutable reference)
    assert room.boundary_surfaces[0].boundary_condition is not room.boundary_surfaces[1].boundary_condition

    # Serialization MUST emit canonical Zone dict (type='Zone', role='room')
    d = room.to_dict()
    assert d['type'] == 'Zone'
    assert d['role'] == 'room'
    assert d['identifier'] == 'Office_01'
    assert d['heat_source_w'] == pytest.approx(400.0)

    # Validate strictly against butterfly-schema Zone
    from butterfly_schema.model import Zone as SchemaZone

    validated = SchemaZone.model_validate(d)
    assert validated.type == 'Zone'
    assert validated.role == 'room'
    assert len(validated.faces) == 6

    # Reload via Zone.from_dict and Room.from_dict
    z_reloaded = Zone.from_dict(d)
    assert z_reloaded.role == 'room'
    assert z_reloaded.to_dict() == d
    r_reloaded = Room.from_dict(d)
    assert isinstance(r_reloaded, Room)
    assert r_reloaded.to_dict() == d

    # Duplicate, move, scale
    dup = room.duplicate()
    assert isinstance(dup, Room)
    assert dup is not room
    dup.move(Vector3D(10.0, 0.0, 0.0))
    assert dup.location_point == Point3D(14.0, 4.0, 1.5)
    assert room.location_point == Point3D(4.0, 4.0, 1.5)


def test_room_from_faces_preserves_boundary_surfaces_and_non_convex_interior():
    # Build 6 custom Faces with mixed BCs
    pf = Polyface3D.from_box(5.0, 4.0, 3.0, Plane(Vector3D(0, 0, 1), Point3D(0, 0, 0)))
    custom_faces = []
    for idx, f3d in enumerate(pf.faces):
        stype = infer_surface_type_from_normal(f3d.normal)
        bc = VelocityInletBC(velocity=(0.0, -1.5, 0.0)) if idx == 1 else (
            PressureOutletBC() if idx == 3 else WallBC()
        )
        custom_faces.append(Face('rm_face_{}'.format(idx), f3d, boundary_condition=bc, surface_type=stype))

    room = Room.from_faces('Classroom', custom_faces, heat_source_w=1200.0)
    assert room.boundary_surfaces == tuple(custom_faces)
    assert isinstance(room.boundary_surfaces[1].boundary_condition, VelocityInletBC)
    assert isinstance(room.boundary_surfaces[3].boundary_condition, PressureOutletBC)
    assert len(room.faces) == 6
    assert all(isinstance(f, Face3D) for f in room.faces)
    assert room.location_point == Point3D(2.5, 2.0, 1.5)
    assert room.volume_estimate == pytest.approx(60.0)
    assert room.floor_area_estimate == pytest.approx(20.0)

    # Raw Face3D construction + indoor_room role alias
    room_raw = Room('Raw_Room', faces=pf.faces, boundary_condition='Wall', role='indoor_room')
    assert room_raw.role == 'room'
    assert len(room_raw.boundary_surfaces) == 6
    assert room_raw.location_point == Point3D(2.5, 2.0, 1.5)

    # Non-convex L-shaped room: auto location_point MUST lie strictly inside the solid!
    l_pf = _make_l_shaped_room_polyface()
    assert not l_pf.is_point_inside(l_pf.center)  # bbox center (5, 5, 1.5) is outside!
    l_room = Room.from_polyface3d('L_Office', l_pf)
    assert l_room.check_solid() is True
    assert l_pf.is_point_inside(l_room.location_point) is True
    assert l_room.volume_estimate == pytest.approx((10 * 10 - 6 * 6) * 3.0, rel=1e-4)
    assert l_room.floor_area_estimate == pytest.approx(64.0, rel=1e-4)

    # Open room fails check_solid
    open_room = Room.from_faces('Open_Room', custom_faces[:-1])
    assert open_room.check_solid() is False
    with pytest.raises(ValueError):
        open_room.check_solid(raise_exception=True)

    with pytest.raises(ValueError):
        Room.from_faces('Empty_Room', [])


# ---------------------------------------------------------------------------
# 3. Model.faces, Model.rooms, Model.from_rooms_and_faces, check_cfd_readiness
# ---------------------------------------------------------------------------


def test_model_from_rooms_and_faces_override_dedup_and_schema():
    room = Room.from_box('Lab_Room', (0, 0, 0), 5.0, 4.0, 3.0)
    south_orig = [s for s in room.boundary_surfaces if s.identifier.endswith('wall_south')][0]
    north_orig = [s for s in room.boundary_surfaces if s.identifier.endswith('wall_north')][0]

    # Edit south wall -> VelocityInletBC and north wall -> PressureOutletBC
    south_inlet = south_orig.duplicate()
    south_inlet.boundary_condition = VelocityInletBC(velocity=(0.0, 1.2, 0.0), temperature_k=291.15)
    south_inlet.surface_type = 'Inlet'

    north_outlet = north_orig.duplicate()
    north_outlet.boundary_condition = PressureOutletBC(gauge_pressure=0.0)
    north_outlet.surface_type = 'Outlet'

    # Extra baffle face inside the room
    baffle = Face(
        'desk_baffle',
        Face3D([Point3D(1, 2, 0), Point3D(3, 2, 0), Point3D(3, 2, 1), Point3D(1, 2, 1)]),
        WallBC(),
        surface_type='Wall',
    )

    # Non-room heat-source Zone
    rack_zone = Zone('server_rack', role='heat_source', heat_source_w=800.0, location_point=(1.0, 1.0, 1.0))

    orig_mesh_settings = MeshSettings(backend='snappyHexMesh')
    model = Model.from_rooms_and_faces(
        'Lab_Indoor_CFD',
        rooms=[room],
        faces=[south_inlet, north_outlet, baffle],
        zones=[rack_zone],
        mesh_settings=orig_mesh_settings,
    )

    # Smart study_type auto-defaults to 'indoor'
    assert model.study_type == 'indoor'
    # Explicit faces overrode matching room faces without duplicates (6 room faces + 1 baffle = 7)
    assert len(model.faces) == 7
    assert model.faces == model.surfaces
    assert model.check_all() == []
    assert isinstance(model.face_by_identifier(south_orig.identifier).boundary_condition, VelocityInletBC)
    assert isinstance(model.face_by_identifier(north_orig.identifier).boundary_condition, PressureOutletBC)
    assert model.face_by_identifier('desk_baffle') is baffle

    # model.rooms returns ONLY role=='room' zones (not server_rack)
    assert len(model.zones) == 2
    assert len(model.rooms) == 1
    assert model.rooms[0].identifier == 'Lab_Room'

    # Auto-injected location_in_mesh without mutating caller's MeshSettings
    assert model.mesh_settings.snappy_hex_mesh.location_in_mesh == Point3D(2.5, 2.0, 1.5)
    assert orig_mesh_settings.snappy_hex_mesh is None

    # Pre-flight readiness check passes with zero errors!
    errs, warns = model.check_cfd_readiness()
    assert errs == []
    assert warns == []

    # Strict butterfly-schema validation + bfjson round-trip
    from butterfly_schema.model import Model as SchemaModel

    raw = model.to_dict()
    validated = SchemaModel.model_validate(raw)
    assert len(validated.surfaces) == 7
    assert len(validated.zones) == 2
    reloaded = Model.from_dict(validated.model_dump())
    assert len(reloaded.rooms) == 1
    assert len(reloaded.faces) == 7
    assert reloaded.to_dict() == raw

    # Unit conversion must NOT double-scale shared Room faces!
    m_mm = model.duplicate()
    m_mm.convert_to_units('Millimeters')
    assert m_mm.bounding_box.dx == pytest.approx(5000.0)
    assert m_mm.rooms[0].location_point == Point3D(2500.0, 2000.0, 1500.0)


def test_model_check_cfd_readiness_and_from_honeybee_rooms():
    # Missing RecirculationBC pair_patch + missing snappy location_in_mesh -> errors
    f = Face3D.from_rectangle(2.0, 2.0)
    bad_model = Model(
        'bad_case',
        surfaces=[
            Face('ac_sup', f, RecirculationBC(pair_patch='missing_return', role='supply'), 'Inlet')
        ],
        study_type='umcf',
        units='Feet',
    )
    errs, warns = bad_model.check_cfd_readiness()
    assert any('missing_return' in e for e in errs)
    assert any('location_in_mesh' in e for e in errs)
    assert any('urbanMicroclimate' in w for w in warns)
    assert any('Meters' in w for w in warns)

    # Model.from_honeybee indoor mode constructs Room instances
    hb_room = HBRoom.from_box('HB_Studio', 5.0, 4.0, 3.0)
    hb_model = HBModel('HB_Indoor', rooms=[hb_room])
    bf_in = Model.from_honeybee(hb_model, mode='indoor')
    assert len(bf_in.rooms) == 1
    assert isinstance(bf_in.rooms[0], Room)
    assert bf_in.rooms[0].role == 'room'


# ---------------------------------------------------------------------------
# 4. Consolidated butterfly.comfort (UTCI, Psychrometrics, PMV/PPD, Draught Rate)
# ---------------------------------------------------------------------------


def test_comfort_psychrometrics_utci_and_pmv_benchmarks():
    # Psychrometrics round-trip & NaN safety
    es_25 = saturated_vapor_pressure_hpa(25.0)
    assert 31.0 < es_25 < 32.5
    w50 = rh_to_humidity_ratio(50.0, 298.15)
    assert 0.009 < w50 < 0.011
    assert humidity_ratio_to_rh(w50, 298.15) == pytest.approx(50.0, abs=0.05)
    assert specific_humidity_to_rh_pct(w50, 25.0) == pytest.approx(50.0, abs=0.05)
    assert math.isnan(humidity_ratio_to_rh(float('nan'), 298.15))
    assert math.isnan(rh_to_humidity_ratio(50.0, None))

    # Wind scaling
    assert scale_wind_to_10m(2.0, z_ped=1.1, z0=0.1) > 2.0
    assert scale_wind_to_10m(5.0, z_ped=10.0, z0=0.1) == pytest.approx(5.0)
    assert math.isnan(scale_wind_to_10m(float('nan')))

    # UTCI benchmarks (Bröde 2009)
    u_neut = compute_utci(20.0, 20.0, 0.5, 50.0)
    assert 19.0 <= u_neut <= 20.5
    assert utci_stress_category(u_neut) == 'No Thermal Stress'
    assert utci_thermal_stress_category(u_neut) == 'No thermal stress'

    u_hot = compute_utci(35.0, 55.0, 1.0, 50.0)
    assert u_hot > 38.0
    assert utci_stress_category(u_hot) in ('Very Strong Heat Stress', 'Extreme Heat Stress')

    u_cold = compute_utci(-5.0, -5.0, 10.0, 50.0)
    assert u_cold < -15.0
    assert 'Cold Stress' in utci_stress_category(u_cold)

    # All 10 UTCI stress category thresholds + Unknown
    assert utci_stress_category(48.0) == 'Extreme Heat Stress'
    assert utci_stress_category(40.0) == 'Very Strong Heat Stress'
    assert utci_stress_category(34.0) == 'Strong Heat Stress'
    assert utci_stress_category(28.0) == 'Moderate Heat Stress'
    assert utci_stress_category(20.0) == 'No Thermal Stress'
    assert utci_stress_category(5.0) == 'Slight Cold Stress'
    assert utci_stress_category(-5.0) == 'Moderate Cold Stress'
    assert utci_stress_category(-20.0) == 'Strong Cold Stress'
    assert utci_stress_category(-35.0) == 'Very Strong Cold Stress'
    assert utci_stress_category(-45.0) == 'Extreme Cold Stress'
    assert utci_stress_category(None) == 'Unknown'
    assert utci_stress_category(float('nan')) == 'Unknown'
    assert math.isnan(compute_utci(float('nan'), 20.0, 1.0, 50.0))

    # ISO 7730 PMV / PPD & Draught Rate benchmarks
    pmv_n, ppd_n = compute_pmv_ppd(22.0, 22.0, 0.1, 50.0, met=1.2, clo=1.0)
    assert abs(pmv_n) < 0.15
    assert 5.0 <= ppd_n <= 6.0
    assert pmv_comfort_category(pmv_n) == 'Category A'
    assert pmv_comfort_category(0.4) == 'Category B'
    assert pmv_comfort_category(0.6) == 'Category C'
    assert pmv_comfort_category(1.2) == 'Outside'
    assert pmv_comfort_category(None) == 'Unknown'

    pmv_nan, ppd_nan = compute_pmv_ppd(None, 22.0, 0.1, 50.0)
    assert math.isnan(pmv_nan) and math.isnan(ppd_nan)

    assert compute_draught_rate(21.0, 0.04, 40.0) == 0.0
    assert compute_draught_rate(35.0, 0.50, 40.0) == 0.0
    assert compute_draught_rate(21.0, 0.30, 40.0) > 15.0
    assert math.isnan(compute_draught_rate(float('nan'), 0.2, 40.0))


def test_comfort_spatial_utci_pmv_nan_safety_and_optional_lbc_hook(monkeypatch):
    pts = [Point3D(0, 0, 1.1), Point3D(1, 0, 1.1), Point3D(2, 0, 1.1)]
    probe = ProbeResult(
        'comfort_grid',
        points=pts,
        fields={
            'U': [[1.0, 0.0, 0.0], [float('nan'), float('nan'), float('nan')], [0.4, 0.0, 0.0]],
            'T': [305.15, float('nan'), 294.15],  # 32 C, NaN, 21 C
            'w': [0.015, float('nan'), 0.008],
            'k': [0.01, float('nan'), 0.025],
        },
    )

    utci_res = compute_spatial_utci(probe, mrt_c=[50.0, 30.0, 21.0])
    assert isinstance(utci_res, SpatialUTCIResult)
    assert utci_res.utci_c[0] is not None and utci_res.utci_c[0] > 35.0
    assert utci_res.utci_c[1] is None
    assert utci_res.categories[1] == 'Unknown'
    assert utci_res.thermal_stress_categories == utci_res.categories
    assert utci_res.to_dict()['utci_c'][1] is None

    utci_nan = compute_spatial_utci(probe, mrt_c=25.0, nan_for_missing=True, title_case_categories=False)
    assert math.isnan(utci_nan.utci_c[1])
    assert utci_nan.to_dict()['utci_c'][1] is None

    pmv_res = compute_spatial_pmv(probe, mrt_c=22.0, rh_pct=50.0, met=1.1, clo=0.7)
    assert isinstance(pmv_res, SpatialPMVResult)
    assert pmv_res.pmv[0] is not None
    assert pmv_res.pmv[1] is None
    assert pmv_res.ppd[1] is None
    assert pmv_res.draught_rate[1] is None
    assert pmv_res.comfort_categories[1] == 'Unknown'
    assert pmv_res.draught_rate[2] > 15.0
    assert pmv_res.to_dict()['type'] == 'SpatialPMVResult'

    # Test optional ladybug_comfort delegation hooks
    fake_lbc = types.ModuleType('ladybug_comfort')
    fake_utci_mod = types.ModuleType('ladybug_comfort.utci')
    fake_pmv_mod = types.ModuleType('ladybug_comfort.pmv')
    fake_utci_mod.universal_thermal_climate_index = lambda ta, tr, v, rh: 42.125
    fake_pmv_mod.fanger_pmv = lambda ta, tr, v, rh, met, clo, wme: (0.123, 5.456, 0.0)
    monkeypatch.setitem(sys.modules, 'ladybug_comfort', fake_lbc)
    monkeypatch.setitem(sys.modules, 'ladybug_comfort.utci', fake_utci_mod)
    monkeypatch.setitem(sys.modules, 'ladybug_comfort.pmv', fake_pmv_mod)

    assert compute_utci(25.0, 30.0, 1.0, 50.0) == pytest.approx(42.125)
    assert compute_pmv_ppd(22.0, 22.0, 0.1, 50.0) == pytest.approx((0.123, 5.456))


# ---------------------------------------------------------------------------
# 5. Search & dictutil helpers
# ---------------------------------------------------------------------------


def test_search_get_attr_nested_and_dictutil():
    f = Face(
        'south_wall',
        Face3D.from_rectangle(4.0, 3.0),
        boundary_condition=WallBC(temperature_k=299.1234),
        surface_type='Wall',
        display_name='South Facade',
        user_data={'hb_identifier': 'Room_1_South'},
    )
    f.properties._raw_extensions['unloaded_ext'] = {'land_cover': 'building'}

    assert get_attr_nested(f, 'display_name') == 'South Facade'
    assert get_attr_nested(f, 'bc_type') == 'WallBC'
    assert get_attr_nested(f, 'boundary_condition.temperature_k', decimal_count=2) == 299.12
    assert get_attr_nested(f, 'user_data.hb_identifier') == 'Room_1_South'
    assert get_attr_nested(f, 'properties.unloaded_ext.land_cover') == 'building'
    assert get_attr_nested(f, 'nonexistent_attr') == 'N/A'
    assert filter_array_by_keywords(['South_Wall', 'North_Roof', 'East_Wall'], ['wall']) == [
        'South_Wall', 'East_Wall'
    ]

    # dict_to_object dispatches core objects cleanly
    assert isinstance(dict_to_object(f.to_dict()), BoundarySurface)
    assert isinstance(dict_to_object(WallBC().to_dict()), WallBC)
    assert isinstance(dict_to_object(RealizableKE().to_dict()), RealizableKE)
    room = Room.from_box('R1', (0, 0, 0), 3, 3, 3)
    assert isinstance(dict_to_object(room.to_dict()), Zone)
    m = Model.from_rooms_and_faces('M1', rooms=[room])
    assert isinstance(dict_to_object(m.to_dict()), Model)
    assert dict_to_object({'type': 'UnknownThing'}, raise_exception=False) is None
