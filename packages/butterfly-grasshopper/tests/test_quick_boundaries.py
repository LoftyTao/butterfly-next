# coding: utf-8
"""Run the quick BC scripts and both GH wiring paths without Rhino or WSL."""
import sys
from pathlib import Path
from runpy import run_path
from types import ModuleType, SimpleNamespace

import pytest
from ladybug_geometry.geometry3d.pointvector import Vector3D

from butterfly.boundarycondition import PressureOutletBC, VelocityInletBC, WallBC
from butterfly.model import Model
from butterfly.room import Room
from butterfly.solver import IndoorAirflowRecipe, IndoorBuoyancyRecipe
from butterfly_grasshopper.ghuser_builder import PURE_GEOM_INPUTS, build_user_object_plan
from butterfly_grasshopper.manifest import parse_component_file
from butterfly_openfoam.foamfile import DIM_KINEMATIC_PRESSURE, DIM_PRESSURE, FoamFile
from butterfly_openfoam.writer import write_openfoam_case
from butterfly_schema.model import Model as SchemaModel


SRC = Path(__file__).parents[1] / 'butterfly_grasshopper' / 'butterfly' / 'src'


@pytest.fixture
def run_gh(monkeypatch, capsys):
    """Only stub the GH host. Execute real components with their declared ports."""
    gh = ModuleType('ladybug_rhino.grasshopper')
    gh.turn_off_old_tag = lambda comp: None
    gh.give_warning = lambda comp, msg: comp.warnings.append(msg)
    gh.give_remark = lambda comp, msg: None
    gh.longest_list = lambda values, i: values[min(i, len(values) - 1)]
    gh.document_counter = lambda name: 1
    gh.wrap_output = list
    geom = ModuleType('ladybug_rhino.togeometry')
    geom.to_vector3d = lambda value: value
    geom.to_face3d = geom.to_mesh3d = geom.to_polyface3d = geom.to_point3d = (
        lambda obj: pytest.fail('Expected Ladybug geometry'))
    output = ModuleType('ladybug_rhino.fromgeometry')
    output.from_point3d = lambda point: point
    config = ModuleType('ladybug_rhino.config')
    config.current_tolerance = lambda: 0.01
    config.angle_tolerance = 1.0
    config.units_system = lambda: 'Meters'
    for module in (ModuleType('ladybug_rhino'), gh, geom, output, config):
        monkeypatch.setitem(sys.modules, module.__name__, module)

    def run(name, **inputs):
        source = SRC / ('BF_' + name + '.py')
        ports = parse_component_file(str(source))['Inputs']
        values = {p['name']: None for p in ports}
        assert inputs.keys() <= values.keys()
        values.update(inputs)
        gh.all_required_inputs = lambda comp: all(
            values[p['name']] is not None for p in ports if p['required'])
        component = SimpleNamespace(warnings=[])
        values['ghenv'] = SimpleNamespace(Component=component)
        result = run_path(str(source), init_globals=values)
        result['report'] = capsys.readouterr().out
        result['warnings'] = component.warnings
        return result

    return run


@pytest.mark.parametrize('label, planar', [
    ('SymmetryBC', True), (5, True), ('symmetryPlane', True), ('symmetry', False),
])
def test_symmetry_choice_preserves_planar_default(run_gh, label, planar):
    bc = run_gh('Boundary_Condition', _bc_type_=label)['bc']
    assert bc.planar is planar
    assert bc.to_dict() == {'type': 'SymmetryBC', 'planar': planar}


def test_quick_ports_and_hints(tmp_path):
    plan = {c['name']: c for c in build_user_object_plan(output_root=str(tmp_path))}
    for name, ports in (
        ('BF Wall', ['temperature_c_', 'heat_flux_']),
        ('BF Inlet', ['_velocity', '_temperature_c_']),
        ('BF Outlet', ['_pressure_', '_temperature_c_']),
    ):
        item = plan[name]
        assert (item['category'], item['subcategory']) == ('Butterfly', '0 :: Create')
        assert [p['name'] for p in item['inputs']] == ports
        assert all(p['access'] == 'item' for p in item['inputs'])
        assert all((name, port) not in PURE_GEOM_INPUTS for port in ports)
        assert [p['name'] for p in item['outputs']] == ['report', 'bc']
        assert item['icon_path'] is None or Path(item['icon_path']).is_file()


def test_defaults_and_zero_values(run_gh):
    assert run_gh('Wall')['bc'] == WallBC()
    assert run_gh('Wall', temperature_c_=0)['bc'] == WallBC(temperature_k=273.15)
    assert run_gh('Wall', heat_flux_=0)['bc'] == WallBC(heat_flux_w_m2=0)
    assert run_gh('Outlet')['bc'] == PressureOutletBC()
    assert run_gh('Outlet', _pressure_='-5', _temperature_c_=0)['bc'] == PressureOutletBC(-5, 273.15)
    waiting = run_gh('Inlet')
    assert waiting['bc'] is None and '[WAITING]' in waiting['report']


@pytest.mark.parametrize('vector', [
    (0, -2, 0.5), Vector3D(0, -2, 0.5), SimpleNamespace(X=0, Y=-2, Z=0.5),
])
def test_inlet_preserves_speed_and_direction(run_gh, vector):
    inlet = run_gh('Inlet', _velocity=vector)
    assert not inlet['warnings']
    assert inlet['bc'] == VelocityInletBC((0, -2, 0.5), temperature_k=293.15)


@pytest.mark.parametrize('name, inputs, port', [
    ('Wall', {'temperature_c_': 0, 'heat_flux_': 0}, 'heat_flux_'),
    ('Wall', {'temperature_c_': -273.15}, 'temperature_c_'),
    ('Wall', {'heat_flux_': float('nan')}, 'heat_flux_'),
    ('Inlet', {'_velocity': (0, 0, 0)}, '_velocity'),
    ('Inlet', {'_velocity': (0, float('inf'), 1)}, '_velocity'),
    ('Inlet', {'_velocity': 3}, '_velocity'),
    ('Inlet', {'_velocity': (1, 0, 0), '_temperature_c_': False}, '_temperature_c_'),
    ('Outlet', {'_pressure_': '-inf'}, '_pressure_'),
    ('Outlet', {'_temperature_c_': -274}, '_temperature_c_'),
])
def test_invalid_input_warns_without_emitting_a_boundary(run_gh, name, inputs, port):
    result = run_gh(name, **inputs)
    assert result['bc'] is None
    assert port in result['warnings'][0] and port in result['report']


def test_face_and_set_boundary_condition_duplicate_each_bc(run_gh):
    box = Room.from_box('duct')
    conditions = [run_gh('Wall', temperature_c_=30)['bc'],
                  run_gh('Inlet', _velocity=(1, 0, 0))['bc'], run_gh('Outlet')['bc']]
    faces = run_gh('Face', _geo=[f.geometry for f in box.boundary_surfaces[:3]],
                   _name_=['a', 'b', 'c'], _bc_=conditions)['faces']
    assert [f.boundary_condition for f in faces] == conditions
    for face, bc in zip(faces, conditions):
        assert face.boundary_condition is not bc
        updated = run_gh('Set_Boundary_Condition', _bf_objs=faces, _bc=bc,
                         patch_names_=['b'])['bf_objs']
        assert [f.boundary_condition for f in updated] == [conditions[0], bc, conditions[2]]
        assert updated[1].boundary_condition is not bc
        assert faces[1].boundary_condition == conditions[1]


def test_documented_duct_wiring_and_single_patch_edit(run_gh):
    box = Room.from_box('duct', width=6, depth=2, height=2)
    geo = {f.identifier: f.geometry for f in box.boundary_surfaces}
    supply = run_gh('Face', _geo=[geo['duct_wall_west']], _type_=['Inlet'],
                    _name_=['supply'], _bc_=[run_gh('Inlet', _velocity=(2, 0, 0))['bc']])
    exhaust = run_gh('Face', _geo=[geo['duct_wall_east']], _type_=['Outlet'],
                     _name_=['exhaust'], _bc_=[run_gh('Outlet')['bc']])
    walls = run_gh('Face', _geo=[geo['duct_floor'], geo['duct_roof'],
                                 geo['duct_wall_south'], geo['duct_wall_north']],
                   _name_=['floor', 'roof', 'side_a', 'side_b'], _bc_=[run_gh('Wall')['bc']])
    room = run_gh('Room', _geo=supply['faces'] + exhaust['faces'] + walls['faces'])
    assert not room['warnings']
    assert room['room'].volume == pytest.approx(24)
    edited = run_gh('Set_Boundary_Condition', _bf_objs=[room['room']], patch_names_=['floor'],
                    _bc=run_gh('Wall', heat_flux_=30)['bc'])
    model = run_gh('Model', rooms_=[edited['bf_objs']])
    assert not model['warnings']
    faces = {f.identifier: f for f in model['model'].surfaces}
    assert set(faces) == {'supply', 'exhaust', 'floor', 'roof', 'side_a', 'side_b'}
    assert faces['supply'].area * faces['supply'].boundary_condition.velocity.x == 8
    assert faces['exhaust'].boundary_condition == PressureOutletBC()
    assert faces['floor'].boundary_condition == WallBC(heat_flux_w_m2=30)
    assert all(faces[key].boundary_condition == WallBC() for key in ('roof', 'side_a', 'side_b'))


@pytest.mark.parametrize('thermal', [False, True])
def test_room_through_schema_and_real_v13_field_writer(run_gh, tmp_path, thermal):
    room = Room.from_box('duct', width=6, depth=2, height=2)
    for patch, bc in (
        ('duct_wall_west', run_gh('Inlet', _velocity=(2, 0, 0), _temperature_c_=18)['bc']),
        ('duct_wall_east', run_gh('Outlet', _pressure_=5, _temperature_c_=24)['bc']),
        ('duct_floor', run_gh('Wall', heat_flux_=-30)['bc']),
        ('duct_roof', run_gh('Wall', temperature_c_=28)['bc']),
    ):
        room = run_gh('Set_Boundary_Condition', _bf_objs=[room], _bc=bc,
                      patch_names_=[patch])['bf_objs']
    recipe = IndoorBuoyancyRecipe() if thermal else IndoorAirflowRecipe()
    model = Model('duct_flow', rooms=[room], study_type='indoor',
                  solver_settings=recipe.to_solver_settings())
    data = model.to_dict()
    SchemaModel.model_validate(data)
    root = write_openfoam_case(Model.from_dict(data), tmp_path, write_mesh_files=False) / '0'
    u = FoamFile.from_file(root / 'U').data['boundaryField']
    assert u['duct_floor']['type'] == 'noSlip'
    assert u['duct_wall_west']['value'].value == [2, 0, 0]
    assert u['duct_wall_east']['type'] == 'inletOutlet'
    assert u['duct_wall_east']['inletValue'].value == [0, 0, 0]
    pressure = FoamFile.from_file(root / ('p_rgh' if thermal else 'p')).data
    assert pressure['dimensions'] == (DIM_PRESSURE if thermal else DIM_KINEMATIC_PRESSURE)
    assert pressure['boundaryField']['duct_wall_east']['value'].value == (101330 if thermal else 5)
    assert (root / 'T').exists() == thermal
    if thermal:
        t = FoamFile.from_file(root / 'T').data['boundaryField']
        assert t['duct_floor']['type'] == 'externalTemperature'
        assert t['duct_floor']['q'] == 'constant -30'
        assert t['duct_roof']['value'].value == 301.15
        assert t['duct_wall_north']['type'] == 'zeroGradient'
        assert t['duct_wall_west']['value'].value == 291.15
        assert t['duct_wall_east']['type'] == 'inletOutlet'
        assert t['duct_wall_east']['inletValue'].value == 297.15
