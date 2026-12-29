# coding: utf-8
"""Tests for LBT-aligned components, visutil, umcfutil IronPython parity, and perf fixes."""
import os
import sys
import time
import types

import pytest
from ladybug_display.visualization import VisualizationSet
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.plane import Plane
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
from ladybug_geometry.geometry3d.polyface import Polyface3D

from butterfly.boundarycondition import (
    ABLInletBC,
    CoupledThermalBC,
    HumanRespirationBC,
    OpeningBC,
    PressureOutletBC,
    RecirculationBC,
    SymmetryBC,
    VelocityInletBC,
    WallBC,
)
from butterfly.comfort import compute_pmv_ppd, compute_utci
from butterfly.face import Face
from butterfly.mesh import MeshSettings, SnappyHexMeshSettings
from butterfly.model import Model
from butterfly.result import ProbeResult
from butterfly.room import Room
from butterfly.zone import Zone

from butterfly_grasshopper.bridge import write_json_utf8
from butterfly_grasshopper.umcfutil import (
    UMCFFeature,
    with_umcf_features,
    apply_umcf_solar_loads,
    apply_umcf_surface_feature,
    apply_umcf_vegetation,
    set_umcf_model_properties,
    set_umcf_wind_rose,
)
from butterfly_grasshopper.visutil import (
    extract_faces,
    face_labels_to_vis_set,
    faces_by_bc_to_vis_set,
    faces_by_type_to_vis_set,
    group_faces_by_bc,
    group_faces_by_type,
    probe_result_to_vis_set,
)


def _exec_gh_component(rel_path, inputs, monkeypatch):
    """Execute a GH component script under mocked ghenv and ladybug_rhino."""
    pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    full_path = os.path.join(pkg_root, 'butterfly_grasshopper', rel_path)

    warnings_recorded = []
    remarks_recorded = []

    lbr_pkg = types.ModuleType('ladybug_rhino')
    lbr_gh = types.ModuleType('ladybug_rhino.grasshopper')
    lbr_gh.all_required_inputs = lambda comp: True
    lbr_gh.turn_off_old_tag = lambda comp: None
    lbr_gh.give_warning = lambda comp, msg: warnings_recorded.append(msg)
    lbr_gh.give_remark = lambda comp, msg: remarks_recorded.append(msg)
    lbr_gh.hide_output = lambda comp, idx: None
    lbr_gh.wrap_output = lambda out: list(out)
    lbr_gh.longest_list = lambda vals, idx: vals[idx] if idx < len(vals) else vals[-1]
    _counters = {}

    def _doc_counter(name):
        _counters[name] = _counters.get(name, 0) + 1
        return _counters[name]

    lbr_gh.document_counter = _doc_counter

    lbr_cfg = types.ModuleType('ladybug_rhino.config')
    lbr_cfg.units_system = lambda: 'Meters'
    lbr_cfg.current_tolerance = lambda: 0.01
    lbr_cfg.conversion_to_meters = lambda: 1.0
    lbr_cfg.angle_tolerance = 1.0

    lbr_to = types.ModuleType('ladybug_rhino.togeometry')
    lbr_to.to_face3d = lambda g: list(g.faces) if isinstance(g, Polyface3D) else [g]
    lbr_to.to_polyface3d = lambda g: g
    lbr_to.to_mesh3d = lambda g: g
    lbr_to.to_point3d = lambda p: p
    lbr_to.to_vector3d = lambda v: v
    lbr_to.to_plane = lambda pl: pl

    lbr_from = types.ModuleType('ladybug_rhino.fromgeometry')
    lbr_from.from_face3d = lambda f: f
    lbr_from.from_mesh3d = lambda m: m
    lbr_from.from_point3d = lambda p: p
    lbr_from.from_vector3d = lambda v: v
    lbr_from.from_plane = lambda pl: pl
    lbr_from.from_face3ds_to_colored_mesh = lambda fs, col: {'faces': list(fs), 'color': col}
    lbr_from.from_mesh3ds_to_colored_mesh = lambda ms, col: {'meshes': list(ms), 'color': col}
    lbr_from.from_face3d_to_wireframe = lambda f: list(f.boundary_segments)
    lbr_from.from_mesh3d_to_wireframe = lambda m: list(m.faces)

    lbr_text = types.ModuleType('ladybug_rhino.text')
    lbr_text.text_objects = (
        lambda text, plane, height, font='Arial', horizontal_alignment=0, vertical_alignment=5: {
            'text': text,
            'plane': plane,
            'height': height,
            'font': font,
        }
    )

    monkeypatch.setitem(sys.modules, 'ladybug_rhino', lbr_pkg)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.grasshopper', lbr_gh)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.config', lbr_cfg)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.togeometry', lbr_to)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.fromgeometry', lbr_from)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.text', lbr_text)

    class _DummyComp(object):
        pass

    class _DummyEnv(object):
        Component = _DummyComp()

    ns = {'ghenv': _DummyEnv()}
    ns.update(inputs)
    with open(full_path, 'r', encoding='utf-8') as fp:
        code = compile(fp.read(), full_path, 'exec')
    exec(code, ns)
    ns['_warnings'] = warnings_recorded
    ns['_remarks'] = remarks_recorded
    return ns


def _sample_box_polyface(origin=(0.0, 0.0, 0.0), w=6.0, d=5.0, h=3.0):
    base_plane = Plane(Vector3D(0.0, 0.0, 1.0), Point3D(*origin), Vector3D(1.0, 0.0, 0.0))
    return Polyface3D.from_box(w, d, h, base_plane)


def _run_foam(monkeypatch, component, **values):
    """Use actual GH port defaults even for optional, unconnected inputs."""
    from butterfly_grasshopper.manifest import parse_component_file
    import butterfly_grasshopper
    path = os.path.join('bf_foam', 'src', 'BF_' + component + '.py')
    meta = parse_component_file(os.path.join(os.path.dirname(butterfly_grasshopper.__file__), path))
    inputs = {port['name']: None for port in meta['Inputs']}
    assert not (set(values) - set(inputs))
    inputs.update(values)
    return _exec_gh_component(path, inputs, monkeypatch)


@pytest.mark.parametrize('raw', [False, True])
def test_parallel_umcf_assignments_are_reusable_and_lossless(monkeypatch, raw):
    from butterfly.properties import ModelProperties, BoundarySurfaceProperties, ZoneProperties
    from butterfly_schema.model import Model as SchemaModel
    if raw:
        for cls in (ModelProperties, BoundarySurfaceProperties, ZoneProperties):
            monkeypatch.delattr(cls, 'umcf', raising=False)
    walls = list(_sample_box_polyface().faces)
    initial = Model('site', surfaces=[Face(name, walls[i], WallBC())
                                      for i, name in enumerate(('east', 'west', 'pond', 'trees'))])
    source = initial.to_dict()
    def surface(patches, **kwargs):
        ns = _run_foam(monkeypatch, 'UMCF_Surface_Props', _patches=patches, **kwargs)
        assert ns['model'] is None
        return ns['feature']

    east = surface([initial.surfaces[0]], _lai_=2)
    west = surface(['west'], _lai_=3)
    water = surface(['pond'], _land_cover_='water', _temp_c_=21)
    solar = surface(['west', 'east'], _land_cover_='solar_load', _solar_flux_=[650, 350])
    vegetation = _run_foam(monkeypatch, 'UMCF_Vegetation', _patches_=['trees'],
                           _height_=5, _lai_=2, _solar_flux_=600, canopy_geo_=walls[3])
    opts = [east, west, water, solar, vegetation['feature']]
    result = _run_foam(monkeypatch, 'UMCF_Properties', _model=initial, features_=opts)['model']
    data = result.to_dict()
    SchemaModel.model_validate(data)
    assert initial.to_dict() == source
    props = data['properties']['umcf']
    assert {v['patches'][0]: v['leaf_area_index'] for v in
            props['grass']['features'].values()} == {'east': 2, 'west': 3}
    assert len(props['water_surface']['surfaces']) == 1
    assert props['vegetation']['features']['trees']['height'] == 5
    assert len(data['zones']) == 1
    assert [f['properties']['umcf']['solar_flux_w_m2'] for f in data['surfaces'][:2]] == [350, 650]
    assert all(s['properties']['umcf']['land_cover'] == 'grass' for s in data['surfaces'][:2])
    chained = initial
    for feature in opts:
        chained = with_umcf_features(chained, [feature])
    assert chained.to_dict()['properties']['umcf']['grass'] == props['grass']
    assert initial.to_dict() == source
    assert result.to_dict() == data


def test_umcf_rejects_conflicts_and_distinguishes_interface_patches():
    initial = Model('site', surfaces=[Face(s, f, WallBC())
                                      for s, f in zip(('a', 'b'), _sample_box_polyface().faces)])
    source = initial.to_dict()
    grass = UMCFFeature('grass', ['a'], 'lawn')
    with pytest.raises(ValueError, match='Duplicate.*lawn'):
        with_umcf_features(initial, [grass, UMCFFeature('grass', ['b'], 'lawn')])
    with pytest.raises(ValueError, match='Conflicting.*land_cover'):
        with_umcf_features(initial, [grass, UMCFFeature('water', ['a'])])
    with pytest.raises(ValueError, match='misspelled'):
        with_umcf_features(initial, [grass, UMCFFeature('soil', ['misspelled'])])
    with pytest.raises(ValueError, match='one per patch'):
        UMCFFeature('solar', ['a', 'b'], solar_flux=[20, 30, 40])
    with pytest.raises(ValueError, match='Unsupported'):
        UMCFFeature('oops', ['a'])
    interface = 'air_to_ground_solid'
    output = with_umcf_features(initial, [UMCFFeature('grass', [interface]),
                                         UMCFFeature('solar', [interface], solar_flux=[500])])
    assert output.to_dict()['properties']['umcf']['solar_load']['loads']
    assert initial.to_dict() == source


def test_bf_face_longest_list_normal_inference_and_shorthand_bc(monkeypatch):
    # Roof (+Z), Floor (-Z), South Wall (-Y)
    roof_f = Face3D([Point3D(0, 0, 3), Point3D(4, 0, 3), Point3D(4, 4, 3), Point3D(0, 4, 3)])
    floor_f = Face3D([Point3D(0, 0, 0), Point3D(0, 4, 0), Point3D(4, 4, 0), Point3D(4, 0, 0)])
    south_f = Face3D([Point3D(0, 0, 0), Point3D(4, 0, 0), Point3D(4, 0, 3), Point3D(0, 0, 3)])

    ns = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Face.py'),
        {
            '_geo': [roof_f, floor_f, south_f],
            '_name_': ['roof_patch', 'floor_patch', 'south_inlet'],
            '_type_': [],  # auto-inferred from face normals
            '_bc_': ['Wall', 'Wall', 'Inlet'],
            '_refine_min_': 1,
            '_refine_max_': 2,
            '_n_layers_': 3,
            '_as_mesh_': False,
        },
        monkeypatch,
    )
    faces = ns['faces']
    assert len(faces) == 3
    assert [f.identifier for f in faces] == ['roof_patch', 'floor_patch', 'south_inlet']
    assert [f.surface_type for f in faces] == ['Roof', 'Floor', 'Wall']
    assert isinstance(faces[0].boundary_condition, WallBC)
    assert isinstance(faces[2].boundary_condition, VelocityInletBC)
    assert faces[0].refinement_level == (1, 2)
    assert faces[0].n_surface_layers == 3

    # Omitting _name_ across two BF Face calls generates collision-free unique IDs
    ns_a = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Face.py'),
        {
            '_geo': [roof_f],
            '_name_': [],
            '_type_': [],
            '_bc_': ['Opening'],
            '_refine_min_': None,
            '_refine_max_': None,
            '_n_layers_': None,
            '_as_mesh_': False,
        },
        monkeypatch,
    )
    ns_b = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Face.py'),
        {
            '_geo': [floor_f],
            '_name_': [],
            '_type_': [],
            '_bc_': ['Outlet'],
            '_refine_min_': None,
            '_refine_max_': None,
            '_n_layers_': None,
            '_as_mesh_': False,
        },
        monkeypatch,
    )
    assert ns_a['faces'][0].identifier != ns_b['faces'][0].identifier
    assert isinstance(ns_a['faces'][0].boundary_condition, OpeningBC)
    assert isinstance(ns_b['faces'][0].boundary_condition, PressureOutletBC)


def test_non_room_zones_split_rebuild_and_legacy_ports(monkeypatch, capsys):
    path = os.path.join('butterfly', 'src', 'BF_Model.py')
    room = Room.from_box('office')
    trees = Zone('trees', role='vegetation_canopy', faces=room.faces)
    args = {
        'rooms_': [room], 'faces_': [], 'non_room_zones_': [trees],
        'refinements_': [], 'mesh_settings_': None, 'solver_settings_': None,
        'post_process_': [], '_study_type_': None, '_name_': 'Study',
    }
    model = _exec_gh_component(path, args, monkeypatch)['model']
    assert '1 room(s), 1 non-room zone(s)' in capsys.readouterr().out
    assert model.zones[1] is not trees
    parts = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Deconstruct_Model.py'),
        {'_model': model}, monkeypatch,
    )
    assert [r.identifier for r in parts['rooms']] == ['office']
    assert [z.identifier for z in parts['non_room_zones']] == ['trees']
    assert parts['zones'] == parts['non_room_zones']
    args.update(rooms_=parts['rooms'], faces_=parts['faces'],
                non_room_zones_=parts['non_room_zones'])
    rebuilt = _exec_gh_component(path, args, monkeypatch)['model']
    assert rebuilt.to_dict() == model.to_dict()
    args['zones_'] = args.pop('non_room_zones_')
    assert _exec_gh_component(path, args, monkeypatch)['model'].to_dict() == model.to_dict()
    for invalid in (room, Zone('office', role='solid_building')):
        args['non_room_zones_'] = [invalid]
        bad = _exec_gh_component(path, args, monkeypatch)
        assert bad['model'] is None and bad['_warnings']


def test_closed_cavity_with_opposing_temperatures_is_a_valid_model(monkeypatch, capsys):
    room = Room.from_box('cavity')
    room.boundary_surfaces[0].boundary_condition = WallBC(temperature_k=288.15)
    room.boundary_surfaces[1].boundary_condition = WallBC(temperature_k=298.15)
    args = {
        'rooms_': [room], 'faces_': [], 'non_room_zones_': [],
        'refinements_': [], 'mesh_settings_': None, 'solver_settings_': None,
        'post_process_': [], '_study_type_': None, '_name_': 'Study',
    }
    path = os.path.join('butterfly', 'src', 'BF_Model.py')
    result = _exec_gh_component(path, args, monkeypatch)
    assert not result['_warnings']
    assert 'Closed cavity' in capsys.readouterr().out
    room.boundary_surfaces[1].boundary_condition = WallBC(temperature_k=288.15)
    assert _exec_gh_component(path, args, monkeypatch)['_warnings']
    room.boundary_surfaces[1].boundary_condition = WallBC(heat_flux_w_m2=5)
    assert not _exec_gh_component(path, args, monkeypatch)['_warnings']
    room.boundary_surfaces[1].boundary_condition = WallBC(heat_flux_w_m2=0)
    assert _exec_gh_component(path, args, monkeypatch)['_warnings']


def test_bf_room_solid_and_face_list_and_bf_model_override_merge(monkeypatch):
    # 1. Mode B: BF Room from closed Polyface3D solid
    pf = _sample_box_polyface((0.0, 0.0, 0.0), 6.0, 5.0, 3.0)
    ns_room = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Room.py'),
        {
            '_geo': [pf],
            '_name_': 'classroom_01',
            '_bc_': 'Wall',
            '_roof_angle_': 60.0,
            'heat_source_w_': 800.0,
            'heat_source_w_m3_': None,
            'porosity_': None,
            'loc_in_mesh_': None,
            '_refine_min_': 0,
            '_refine_max_': 1,
            '_n_layers_': 2,
        },
        monkeypatch,
    )
    rm = ns_room['room']
    assert isinstance(rm, Room)
    assert rm.role == 'room'
    assert rm.check_solid() is True
    assert pytest.approx(rm.volume, rel=1e-5) == 90.0
    assert pytest.approx(rm.floor_area, rel=1e-5) == 30.0
    assert len(ns_room['faces']) == 6
    assert ns_room['loc_in_mesh'] is not None
    assert rm.heat_source_w == 800.0

    # 2. Mode A: BF Room from BF Face list
    ns_room_faces = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Room.py'),
        {
            '_geo': ns_room['faces'],
            '_name_': 'classroom_from_faces',
            '_bc_': None,
            '_roof_angle_': 60.0,
            'heat_source_w_': None,
            'heat_source_w_m3_': None,
            'porosity_': 0.85,
            'loc_in_mesh_': None,
            '_refine_min_': None,
            '_refine_max_': None,
            '_n_layers_': None,
        },
        monkeypatch,
    )
    assert isinstance(ns_room_faces['room'], Room)
    assert ns_room_faces['room'].porosity == 0.85
    assert len(ns_room_faces['faces']) == 6

    # 3. Split-modify-rejoin workflow: BF Filter Faces -> BF Set BC -> BF Model(rooms_, faces_)
    ns_filt = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Filter_Faces.py'),
        {
            '_bf_objs': [rm],
            'name_pattern_': [],
            'bc_type_': ['wall'],
            'surface_type_': ['Roof'],
            'normal_dir_': '+Z',
            '_angle_tol_': 30.0,
            'attribute_': None,
            'attr_value_': None,
        },
        monkeypatch,
    )
    assert len(ns_filt['matched']) == 1
    assert len(ns_filt['unmatched']) == 5
    roof_id = ns_filt['patch_names'][0]

    ns_set = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Set_Boundary_Condition.py'),
        {
            '_bf_objs': ns_filt['matched'],
            '_bc': VelocityInletBC((0.0, 0.0, -1.5), temperature_k=291.15),
            'patch_names_': [],
            'surface_type_': 'Inlet',
            'refine_min_': 1,
            'refine_max_': 2,
            'n_layers_': 3,
        },
        monkeypatch,
    )
    edited_faces = ns_set['bf_objs']
    assert len(edited_faces) == 1
    assert isinstance(edited_faces[0].boundary_condition, VelocityInletBC)
    # Original room face must NOT be mutated
    assert isinstance(rm.boundary_surfaces[0].boundary_condition, WallBC)
    assert all(isinstance(s.boundary_condition, WallBC) for s in rm.boundary_surfaces)

    # Wire BOTH rooms_=[rm] and faces_=edited_faces into BF Model -> overrides roof without duplicate ID!
    ns_model = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Model.py'),
        {
            'rooms_': [rm],
            'faces_': edited_faces,
            'non_room_zones_': [],
            'refinements_': [],
            'mesh_settings_': MeshSettings(backend='snappyHexMesh'),
            'solver_settings_': None,
            'post_process_': [],
            '_study_type_': None,  # smart auto-default to 'indoor'
            '_name_': 'classroom_cfd',
        },
        monkeypatch,
    )
    model = ns_model['model']
    assert isinstance(model, Model)
    assert model.study_type == 'indoor'
    assert len(model.surfaces) == 6
    assert len(model.rooms) == 1
    assert isinstance(model.face_by_identifier(roof_id).boundary_condition, VelocityInletBC)
    # Auto-injected location_in_mesh from room
    assert model.mesh_settings.snappy_hex_mesh.location_in_mesh is not None
    assert model.check_all() == []

    # Empty BF Model triggers check_all_geo_none() warning
    ns_empty = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Model.py'),
        {
            'rooms_': [],
            'faces_': [],
            'zones_': [],
            'refinements_': [],
            'mesh_settings_': None,
            'solver_settings_': None,
            'post_process_': [],
            '_study_type_': None,
            '_name_': None,
        },
        monkeypatch,
    )
    assert ns_empty['model'] is None
    assert len(ns_empty['_warnings']) == 1


def test_visualize_organize_and_validate_components(monkeypatch, tmp_path):
    pf = _sample_box_polyface((0.0, 0.0, 0.0), 5.0, 4.0, 3.0)
    rm = Room.from_polyface3d('office_1', pf)
    # Also mix in a Mesh3D obstacle face to verify mixed Face3D + Mesh3D visualization
    m3d = Mesh3D(
        [Point3D(1, 1, 0), Point3D(2, 1, 0), Point3D(2, 2, 0), Point3D(1, 2, 0)],
        [(0, 1, 2, 3)],
    )
    desk = Face('desk_mesh', m3d, CoupledThermalBC(), surface_type='Building')
    inlet_f = rm.boundary_surfaces[1].duplicate()
    inlet_f.boundary_condition = VelocityInletBC((1.0, 0.0, 0.0))
    inlet_f.surface_type = 'Inlet'
    outlet_f = rm.boundary_surfaces[3].duplicate()
    outlet_f.boundary_condition = PressureOutletBC()
    outlet_f.surface_type = 'Outlet'
    resp_f = Face(
        'occupant_mouth',
        Face3D([Point3D(2, 2, 1.2), Point3D(2.05, 2, 1.2), Point3D(2.05, 2, 1.25), Point3D(2, 2, 1.25)]),
        HumanRespirationBC(),
        surface_type='Opening',
    )
    veg_zone = Zone('canopy_box', role='vegetation_canopy', faces=list(pf.faces))

    model = Model.from_rooms_and_faces(
        identifier='viz_org_demo',
        rooms=[rm],
        faces=[inlet_f, outlet_f, desk, resp_f],
        zones=[veg_zone],
        mesh_settings=MeshSettings(
            backend='snappyHexMesh',
            snappy_hex_mesh=SnappyHexMeshSettings(location_in_mesh=Point3D(2.5, 2.0, 1.5)),
        ),
        study_type='indoor',
    )

    # 1. BF Visualize by BC
    ns_vbc = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Visualize_by_BC.py'),
        {'_bf_objs': [model]},
        monkeypatch,
    )
    assert ns_vbc['walls'] is not None
    assert ns_vbc['inlets'] is not None
    assert ns_vbc['outlets'] is not None
    assert ns_vbc['coupled'] is not None
    assert ns_vbc['respiration'] is not None
    assert ns_vbc['symmetry'] is None
    assert len(ns_vbc['wire_frame']) > 0
    assert isinstance(ns_vbc['vis_set'], VisualizationSet)
    assert len(ns_vbc['vis_set'].geometry) >= 5

    # 2. BF Visualize by Type
    ns_vtype = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Visualize_by_Type.py'),
        {'_bf_objs': [model]},
        monkeypatch,
    )
    assert ns_vtype['walls'] is not None
    assert ns_vtype['floors'] is not None
    assert ns_vtype['roofs'] is not None
    assert ns_vtype['inlets_outlets'] is not None
    assert ns_vtype['buildings'] is not None
    assert isinstance(ns_vtype['vis_set'], VisualizationSet)

    # 3. BF Label Faces
    ns_lbl = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Label_Faces.py'),
        {
            '_bf_objs': [model],
            '_attribute_': 'bc_type',
            '_txt_height_': None,
            '_font_': 'Arial',
        },
        monkeypatch,
    )
    assert len(ns_lbl['label_text']) == len(model.surfaces)
    assert 'VelocityInletBC' in ns_lbl['label_text']
    assert 'CoupledThermalBC' in ns_lbl['label_text']
    assert len(ns_lbl['labels']) == len(ns_lbl['label_text'])
    assert len(ns_lbl['base_pts']) == len(ns_lbl['label_text'])
    assert isinstance(ns_lbl['vis_set'], VisualizationSet)

    # 4. BF Deconstruct Model
    ns_dec = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Deconstruct_Model.py'),
        {'_model': model},
        monkeypatch,
    )
    assert len(ns_dec['faces']) == len(model.surfaces)
    assert len(ns_dec['rooms']) == 1
    assert len(ns_dec['zones']) == 1
    assert ns_dec['zones'][0].identifier == 'canopy_box'

    # 5. BF Faces by BC
    ns_fbc = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Faces_by_BC.py'),
        {'_bf_objs': [model]},
        monkeypatch,
    )
    assert len(ns_fbc['inlets']) == 1
    assert len(ns_fbc['outlets']) == 1
    assert len(ns_fbc['coupled']) == 1
    assert len(ns_fbc['respiration']) == 1
    assert len(ns_fbc['walls']) == 4

    # 6. BF Faces by Type
    ns_ft = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Faces_by_Type.py'),
        {'_bf_objs': [model]},
        monkeypatch,
    )
    assert len(ns_ft['floors']) == 1
    assert len(ns_ft['roofs']) == 1
    assert len(ns_ft['buildings']) == 1
    assert len(ns_ft['inlets_outlets']) == 3

    # 7. BF Set Boundary Condition directly on Model via patch_names_ glob (immutable!)
    ns_set_m = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Set_Boundary_Condition.py'),
        {
            '_bf_objs': [model],
            '_bc': 'Opening',
            'patch_names_': ['*desk*'],
            'surface_type_': 'Opening',
            'refine_min_': None,
            'refine_max_': None,
            'n_layers_': None,
        },
        monkeypatch,
    )
    updated_model = ns_set_m['bf_objs']
    assert isinstance(updated_model, Model)
    assert isinstance(updated_model.face_by_identifier('desk_mesh').boundary_condition, OpeningBC)
    # Original model untouched
    assert isinstance(model.face_by_identifier('desk_mesh').boundary_condition, CoupledThermalBC)

    # 8. BF Validate Model — valid model passes full core + CFD readiness + live Pydantic v2 schema
    ns_val_ok = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Validate_Model.py'),
        {
            '_model': model,
            '_check_watertight_': True,
            '_check_schema_': True,
            '_validate': True,
        },
        monkeypatch,
    )
    assert ns_val_ok['valid'] is True
    assert ns_val_ok['errors'] == []

    # 9. BF Validate Model — catches unpaired RecirculationBC & missing location_in_mesh
    bad_face = Face(
        'recirc_only',
        Face3D([Point3D(0, 0, 0), Point3D(1, 0, 0), Point3D(1, 1, 0), Point3D(0, 1, 0)]),
        RecirculationBC(pair_patch='missing_return_patch'),
    )
    bad_model = Model(
        'bad_cfd_model',
        surfaces=[bad_face],
        mesh_settings=MeshSettings(backend='snappyHexMesh'),
    )
    ns_val_bad = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Validate_Model.py'),
        {
            '_model': bad_model,
            '_check_watertight_': False,
            '_check_schema_': False,
            '_validate': True,
        },
        monkeypatch,
    )
    assert ns_val_bad['valid'] is False
    assert any('missing_return_patch' in e for e in ns_val_bad['errors'])
    assert any('location_in_mesh' in e for e in ns_val_bad['errors'])

    # 10. BF Validate Model from .bfjson path + BF Load BFJSON round-trip
    bfjson_path = model.to_bfjson(str(tmp_path))
    ns_val_file = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Validate_Model.py'),
        {
            '_model': bfjson_path,
            '_check_watertight_': False,
            '_check_schema_': True,
            '_validate': True,
        },
        monkeypatch,
    )
    assert ns_val_file['valid'] is True

    ns_load_bf = _exec_gh_component(
        os.path.join('butterfly', 'src', 'BF_Load_BFJSON.py'),
        {'_bfjson_file': bfjson_path, '_load_': True},
        monkeypatch,
    )
    assert ns_load_bf['model'].identifier == 'viz_org_demo'


def test_umcfutil_ironpython_fallback_strict_schema_validation(monkeypatch):
    """Verify IronPython _raw_extensions['umcf'] fallback validates 100% against butterfly_schema!"""
    from butterfly_schema.model import Model as SchemaModel
    from butterfly_schema.umcf import (
        UMCFModelProperties,
        UMCFSurfaceProperties,
        UMCFZoneProperties,
    )

    face = Face3D([Point3D(0, 0, 0), Point3D(10, 0, 0), Point3D(10, 10, 0), Point3D(0, 10, 0)])
    model = Model('ironpython_umcf_test', surfaces=[Face('lawn_patch', face, WallBC())])
    veg_zone = Zone('canopy_1', role='vegetation_canopy', faces=[face])

    # Simulate Rhino 8 IronPython 2.7 where butterfly_umcf is NOT loaded:
    # strip .umcf attribute from model, surface, and zone property containers.
    class _RawOnlyProps(object):
        def __init__(self, real_props):
            self._real = real_props
            self._raw_extensions = real_props._raw_extensions

    # Temporarily mask hasattr(..., 'umcf') by deleting the lazy descriptor on instances via monkeypatch
    from butterfly.properties import (
        BoundarySurfaceProperties,
        ModelProperties,
        ZoneProperties,
    )
    monkeypatch.delattr(ModelProperties, 'umcf', raising=False)
    monkeypatch.delattr(BoundarySurfaceProperties, 'umcf', raising=False)
    monkeypatch.delattr(ZoneProperties, 'umcf', raising=False)
    assert not hasattr(model.properties, 'umcf')
    assert not hasattr(model.surfaces[0].properties, 'umcf')
    assert not hasattr(veg_zone.properties, 'umcf')

    # Apply all 5 UMCF operations through umcfutil (covering ALL 3 previously broken GH components!)
    set_umcf_model_properties(model, multi_region=False, initial_humidity_ratio=0.011, epw_file='site.epw')
    set_umcf_wind_rose(
        model,
        {
            'type': 'WindRoseSettings',
            'directions_deg': [0.0, 90.0, 180.0, 270.0],
            'reference_velocity': 5.0,
            'reference_height': 10.0,
            'roughness_z0': 0.1,
            'use_cylindrical_domain': True,
            'epw_file': None,
            'comfort_criteria': 'lawson_lddc',
        },
    )
    apply_umcf_surface_feature(
        model,
        patch_names=['lawn_patch'],
        land_cover='grass',
        feat_name='courtyard_lawn',
        grass_height=0.12,
        lai=2.2,
        moisture=0.65,
        ham_model='Soil',
    )
    apply_umcf_vegetation(
        model,
        feat_name='canopy_1',
        patches=['canopy_1'],
        height=7.0,
        lai=3.5,
        lad=0.5,
        cd=0.22,
        moisture=0.8,
        kc=0.6,
        veg_zone=veg_zone,
    )
    model.add_zone(veg_zone)
    apply_umcf_solar_loads(model, {'lawn_patch': 550.0}, load_name='radiance_solar')

    # Inspect serialized dict
    d = model.to_dict()
    assert 'wind_rose' not in (d.get('user_data') or {})
    assert d['properties']['umcf']['wind_rose']['directions_deg'] == [0.0, 90.0, 180.0, 270.0]
    assert d['surfaces'][0]['properties']['umcf']['land_cover'] == 'grass'
    assert d['surfaces'][0]['properties']['umcf']['solar_flux_w_m2'] == 550.0
    assert d['zones'][0]['properties']['umcf']['zone_kind'] == 'vegetation'
    assert d['zones'][0]['properties']['umcf']['leaf_area_density'] == 0.5
    assert d['zones'][0]['properties']['umcf']['drag_coefficient'] == 0.22

    # Strict Pydantic v2 validation against butterfly-schema (NoExtraBaseModel!)
    UMCFModelProperties.model_validate(d['properties']['umcf'])
    UMCFSurfaceProperties.model_validate(d['surfaces'][0]['properties']['umcf'])
    UMCFZoneProperties.model_validate(d['zones'][0]['properties']['umcf'])
    SchemaModel.model_validate(d)

    # Also verify the 3 previously buggy GH component scripts end-to-end under IronPython fallback
    model2 = Model('ironpython_gh_scripts', surfaces=[Face('lawn_patch', face, WallBC())])
    ns_wr = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Rose.py'),
        {
            'model_': model2,
            'epw_file_': None,
            '_n_directions_': 8,
            'directions_': [],
            '_ref_speed_': 5.0,
            '_ref_height_': 10.0,
            '_z0_': 0.1,
            '_cylindrical_': True,
            '_criteria_': 'lawson_lddc',
        },
        monkeypatch,
    )
    ns_vg = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_UMCF_Vegetation.py'),
        {
            '_model': ns_wr['model'],
            '_name_': 'trees_1',
            '_patches_': ['trees_1'],
            '_height_': 6.0,
            '_lai_': 3.0,
            '_lad_': 0.5,
            '_cd_': 0.2,
            '_moisture_': 0.8,
            '_kc_': 0.6,
            'canopy_geo_': face,
        },
        monkeypatch,
    )
    ns_rd = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Apply_HB_Radiance.py'),
        {
            '_model': ns_vg['model'],
            '_res_file': {'lawn_patch': 620.0},
            '_patches_': [],
            '_hoy_': 0,
            '_apply_umcf_': True,
        },
        monkeypatch,
    )
    d_gh = ns_rd['model'].to_dict()
    assert 'wind_rose' not in (d_gh.get('user_data') or {})
    assert len(d_gh['properties']['umcf']['wind_rose']['directions_deg']) == 8
    assert d_gh['zones'][0]['properties']['umcf']['leaf_area_density'] == 0.5
    assert d_gh['surfaces'][0]['properties']['umcf']['solar_flux_w_m2'] == 620.0
    SchemaModel.model_validate(d_gh)


def test_bf_wind_tunnel_with_faces_and_room_and_load_probe_perf(monkeypatch, tmp_path):
    # 1. BF Wind Tunnel accepts _faces containing a Room and outputs faces
    pf = _sample_box_polyface((0.0, 0.0, 0.0), 10.0, 10.0, 12.0)
    bldg_room = Room.from_polyface3d('tower_a', pf)
    ns_wt = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Wind_Tunnel.py'),
        {
            '_faces': [bldg_room],
            '_wind_speed_': 5.0,
            '_wind_dir_': 270.0,
            '_ref_height_': 10.0,
            '_z0_': 0.1,
            '_cylindrical_': False,
            '_n_sectors_': 12,
            '_cell_size_': None,
            '_max_blockage_': 0.03,
        },
        monkeypatch,
    )
    assert len(ns_wt['faces']) > 6
    assert ns_wt['block_mesh'] is not None
    assert ns_wt['loc_in_mesh'] is not None
    assert ns_wt['blockage'] <= 0.035

    # 2. BF Load Probe Result O(N) performance on 2,000 OOD vector points + UTF-8 JSON load + visutil
    n_pts = 2000
    pts = [Point3D(float(i), 0.0, 1.5) for i in range(n_pts)]
    u_vals = [[3.0, 4.0, 0.0] if i % 2 == 0 else [float('nan'), float('nan'), float('nan')] for i in range(n_pts)]
    pr = ProbeResult(identifier='large_probe', points=pts, fields={'U': u_vals})
    pr_path = str(tmp_path / 'probe_utf8.json')
    write_json_utf8(pr_path, pr.to_dict())

    t0 = time.perf_counter()
    ns_lp = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Load_Probe_Result.py'),
        {
            '_probe_result': pr_path,
            '_field_': 'U',
            '_nan_value_': None,
            '_build_vis_': True,
        },
        monkeypatch,
    )
    elapsed = time.perf_counter() - t0
    assert elapsed < 3.0, 'BF Load Probe Result took too long ({:.2f}s) — check O(N^2) regression'.format(elapsed)
    assert len(ns_lp['values']) == n_pts
    assert len(ns_lp['vectors']) == n_pts
    assert pytest.approx(ns_lp['values'][0], rel=1e-6) == 5.0
    assert ns_lp['values'][1] is None
    assert isinstance(ns_lp['vis_set'], VisualizationSet)


def test_comfort_components_match_canonical_butterfly_comfort(monkeypatch):
    pr = ProbeResult(
        identifier='comfort_parity',
        points=[Point3D(1, 1, 1.2), Point3D(2, 1, 1.2)],
        fields={
            'U': [[0.15, 0.0, 0.0], [2.0, 0.0, 0.0]],
            'T': [296.15, 305.15],
            'w': [0.009, 0.015],
        },
    )

    ns_ic = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Indoor_Comfort.py'),
        {
            '_probe_result': pr,
            '_mrt_c_': [23.0],
            '_rh_': [50.0],
            '_default_temp_c_': 22.0,
            '_met_': 1.1,
            '_clo_': 0.7,
            '_outdoor_co2_': 420.0,
        },
        monkeypatch,
    )
    exp_pmv, exp_ppd = compute_pmv_ppd(23.0, 23.0, 0.15, 50.0, met=1.1, clo=0.7)
    assert pytest.approx(ns_ic['pmv'][0], abs=1e-2) == round(exp_pmv, 3)
    assert pytest.approx(ns_ic['ppd'][0], abs=1e-1) == round(exp_ppd, 2)

    ns_utci = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_Spatial_UTCI.py'),
        {
            '_probe_result': pr,
            '_mrt_c_': [45.0],
            '_rh_': 50.0,
            '_default_temp_c_': 25.0,
            '_wind_factor_': 1.5,
        },
        monkeypatch,
    )
    exp_utci = compute_utci(32.0, 45.0, 3.0, ns_utci['rh_values'][1])
    assert pytest.approx(ns_utci['utci'][1], abs=0.05) == round(exp_utci, 2)


def test_visutil_direct_builders():
    pf = _sample_box_polyface((0.0, 0.0, 0.0), 4.0, 4.0, 3.0)
    rm = Room.from_polyface3d('vis_room', pf)
    faces = extract_faces([rm])
    assert len(faces) == 6
    assert len(group_faces_by_bc(rm)['walls']) == 6
    assert len(group_faces_by_type(rm)['walls']) == 4
    assert len(group_faces_by_type(rm)['floors']) == 1
    assert len(group_faces_by_type(rm)['roofs']) == 1

    vs_bc = faces_by_bc_to_vis_set(rm)
    vs_ty = faces_by_type_to_vis_set(rm)
    assert isinstance(vs_bc, VisualizationSet)
    assert isinstance(vs_ty, VisualizationSet)

    planes = [Plane(f.normal, f.center) for f in faces]
    vs_lbl = face_labels_to_vis_set(rm, [f.identifier for f in faces], planes, [0.2] * len(faces))
    assert isinstance(vs_lbl, VisualizationSet)

    mesh = Mesh3D(
        [Point3D(0, 0, 1.5), Point3D(2, 0, 1.5), Point3D(2, 2, 1.5), Point3D(0, 2, 1.5)],
        [(0, 1, 2, 3)],
    )
    pr = ProbeResult('m_probe', [Point3D(1, 1, 1.5)], {'U': [[1.5, 0.0, 0.0]]}, mesh=mesh)
    vs_pr = probe_result_to_vis_set(pr, field_name='U')
    assert isinstance(vs_pr, VisualizationSet)


def test_umcf_solar_load_preservation_turbulence_and_vegetation_fixes(monkeypatch):
    """Verify UMCF alignment fixes across umcfutil, BF_UMCF_Properties, and BF_UMCF_Vegetation."""
    from butterfly.solver import KEpsilon, KOmegaSST, Laminar, OutdoorWindRecipe, SolverSettings
    from butterfly_schema.model import Model as SchemaModel
    from butterfly_schema.umcf import UMCFModelProperties, UMCFSurfaceProperties

    face = Face3D([Point3D(0, 0, 0), Point3D(10, 0, 0), Point3D(10, 10, 0), Point3D(0, 10, 0)])
    lawn_surf = Face('lawn_patch', face, WallBC())
    canopy_surf = Face('tree_canopy', face, WallBC())
    pf = _sample_box_polyface((0.0, 0.0, 0.0), 4.0, 4.0, 3.0)
    bldg_room = Room.from_polyface3d('pavilion', pf)

    # 1. CPython 3 path: solar_load preserves existing land_cover='grass' and sets solar_flux_w_m2
    m_py3 = Model('umcf_solar_py3', surfaces=[lawn_surf.duplicate(), canopy_surf.duplicate()])
    apply_umcf_surface_feature(m_py3, ['lawn_patch'], 'grass', 'lawn_cover')
    assert m_py3.surfaces[0].properties.umcf.land_cover == 'grass'
    apply_umcf_surface_feature(m_py3, ['lawn_patch'], 'solar_load', 'noon_solar', solar_flux=625.0)
    assert m_py3.surfaces[0].properties.umcf.land_cover == 'grass'
    assert m_py3.surfaces[0].properties.umcf.solar_flux_w_m2 == 625.0
    assert 'noon_solar' in m_py3.properties.umcf.solar_load.loads
    SchemaModel.model_validate(m_py3.to_dict())

    # 2. BF_UMCF_Properties: defaults to KEpsilon, preserves explicit KEpsilon/KOmegaSST/Laminar,
    #    and clamps write_interval <= end_time for small end_time
    ns_def = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_UMCF_Properties.py'),
        {
            '_model': m_py3,
            '_init_humidity_': 0.009,
            '_ref_temp_c_': 26.0,
            '_end_time_': 25,
            '_steady_': True,
            '_multi_region_': False,
            'epw_file_': None,
            '_n_procs_': 1,
        },
        monkeypatch,
    )
    assert isinstance(ns_def['model'].solver_settings.turbulence_model, KEpsilon)
    assert ns_def['model'].solver_settings.write_interval == 10.0
    assert 'epsilon' in ns_def['model'].solver_settings.residual_controls

    ns_tiny = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_UMCF_Properties.py'),
        {
            '_model': m_py3,
            '_init_humidity_': 0.009,
            '_ref_temp_c_': 26.0,
            '_end_time_': 5,
            '_steady_': True,
            '_multi_region_': False,
            'epw_file_': None,
            '_n_procs_': 1,
        },
        monkeypatch,
    )
    assert ns_tiny['model'].solver_settings.write_interval == 5.0

    # Preserves explicit KOmegaSST & Laminar
    m_sst = m_py3.duplicate()
    m_sst.solver_settings = OutdoorWindRecipe(turbulence_model=KOmegaSST()).to_solver_settings()
    ns_sst = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_UMCF_Properties.py'),
        {
            '_model': m_sst,
            '_init_humidity_': 0.008,
            '_ref_temp_c_': 25.0,
            '_end_time_': 100,
            '_steady_': True,
            '_multi_region_': False,
            'epw_file_': None,
            '_n_procs_': 1,
        },
        monkeypatch,
    )
    assert isinstance(ns_sst['model'].solver_settings.turbulence_model, KOmegaSST)
    assert 'omega' in ns_sst['model'].solver_settings.residual_controls

    m_lam = m_py3.duplicate()
    m_lam.solver_settings = SolverSettings(turbulence_model=Laminar())
    ns_lam = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_UMCF_Properties.py'),
        {
            '_model': m_lam,
            '_init_humidity_': 0.008,
            '_ref_temp_c_': 25.0,
            '_end_time_': 100,
            '_steady_': True,
            '_multi_region_': False,
            'epw_file_': None,
            '_n_procs_': 1,
        },
        monkeypatch,
    )
    assert isinstance(ns_lam['model'].solver_settings.turbulence_model, Laminar)

    # 3. BF_UMCF_Vegetation: unwraps BoundarySurface and Room objects in _patches_ + _solar_flux_
    ns_veg = _exec_gh_component(
        os.path.join('bf_foam', 'src', 'BF_UMCF_Vegetation.py'),
        {
            '_model': ns_def['model'],
            '_name_': 'street_trees',
            '_patches_': [canopy_surf, bldg_room],
            '_height_': 6.0,
            '_lai_': 3.0,
            '_lad_': 0.5,
            '_cd_': 0.2,
            '_moisture_': 0.8,
            '_kc_': 0.6,
            'canopy_geo_': None,
            '_solar_flux_': 520.0,
        },
        monkeypatch,
    )
    d_veg = ns_veg['model'].to_dict()
    veg_patches = d_veg['properties']['umcf']['vegetation']['features']['street_trees']['patches']
    assert veg_patches[0] == 'tree_canopy'
    assert len(veg_patches) == 1 + len(bldg_room.boundary_surfaces)
    assert all('BoundarySurface:' not in p and 'Room:' not in p for p in veg_patches)
    assert d_veg['properties']['umcf']['solar_load']['solar_load_model'] == 'metadata'
    assert 'street_trees_solar' in d_veg['properties']['umcf']['solar_load']['loads']
    assert d_veg['properties']['umcf']['solar_load']['loads']['street_trees_solar']['values'] == [520.0]
    assert d_veg['properties']['umcf']['solar_load']['loads']['street_trees_solar']['patches'] == veg_patches
    SchemaModel.model_validate(d_veg)

    # 4. IronPython 2.7 fallback: solar_load preserves 'grass' AND vegetation solar_flux validates strictly
    from butterfly.properties import (
        BoundarySurfaceProperties,
        ModelProperties,
        ZoneProperties,
    )
    monkeypatch.delattr(ModelProperties, 'umcf', raising=False)
    monkeypatch.delattr(BoundarySurfaceProperties, 'umcf', raising=False)
    monkeypatch.delattr(ZoneProperties, 'umcf', raising=False)

    m_ipy = Model('umcf_solar_ipy', surfaces=[lawn_surf.duplicate(), canopy_surf.duplicate()])
    apply_umcf_surface_feature(m_ipy, ['lawn_patch'], 'grass', 'lawn_cover')
    apply_umcf_surface_feature(m_ipy, ['lawn_patch'], 'solar_load', 'noon_solar', solar_flux=710.0)
    apply_umcf_vegetation(
        m_ipy,
        feat_name='trees_ipy',
        patches=['tree_canopy'],
        height=6.0,
        lai=3.0,
        lad=0.5,
        cd=0.2,
        moisture=0.8,
        kc=0.6,
        solar_flux=480.0,
    )
    d_ipy = m_ipy.to_dict()
    assert d_ipy['surfaces'][0]['properties']['umcf']['land_cover'] == 'grass'
    assert d_ipy['surfaces'][0]['properties']['umcf']['solar_flux_w_m2'] == 710.0
    assert d_ipy['surfaces'][1]['properties']['umcf']['solar_flux_w_m2'] == 480.0
    assert d_ipy['properties']['umcf']['solar_load']['loads']['trees_ipy_solar']['values'] == [480.0]
    UMCFModelProperties.model_validate(d_ipy['properties']['umcf'])
    UMCFSurfaceProperties.model_validate(d_ipy['surfaces'][0]['properties']['umcf'])
    SchemaModel.model_validate(d_ipy)

def test_independent_folder_components_still_compose_without_a_tutorial(monkeypatch):
    from butterfly_grasshopper import workflowutil

    steps = _run_foam(monkeypatch, 'Case_Steps', _commands=['blockMesh -region {region}'],
                      regions_=['gas', 'wall'])
    setting = _run_foam(monkeypatch, 'Case_Value', _file='system/controlDict',
                        _entry='endTime', _value=2)
    sent = []
    monkeypatch.setattr(workflowutil, 'run_workflow', lambda *args: sent.append(args))
    result = _run_foam(monkeypatch, 'Case_Recipe', _template='custom', _solver='foamMultiRun',
                       steps_=steps['steps'], settings_=[setting['setting']], run_=2)
    assert not (steps['_warnings'] or setting['_warnings'] or result['_warnings'])
    assert sent[0][1] == 'run-case'
    assert sent[0][2] == dict(template='custom', solver='foamMultiRun', runtime='foundation_v13',
                             steps=['blockMesh -region gas', 'blockMesh -region wall'],
                             settings=['set system/controlDict endTime 2'])
