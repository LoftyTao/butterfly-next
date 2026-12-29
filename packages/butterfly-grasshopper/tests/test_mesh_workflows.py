"""GH settings, BFJSON and the actual meshing dictionaries must agree."""
import json
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from butterfly.geometry import BoundingBox3D
from butterfly.mesh import BlockMeshSettings, MeshSettings, WindTunnelBuilder, auto_mesh_settings
from butterfly.model import Model
from butterfly.refinement import RefinementRegion
from butterfly.room import Room
from butterfly_grasshopper.manifest import parse_component_file
from butterfly_grasshopper.meshutil import graded_block
from butterfly_openfoam.meshing import build_block_mesh_dict, run_meshing, write_meshing_files
from butterfly_openfoam.multiregion import build_multiregion_block_mesh_dict
from butterfly_openfoam.writer import write_openfoam_case
from butterfly_schema.mesh import BlockMeshSettings as BlockSchema
from butterfly_schema.model import Model as ModelSchema
from test_mesh_and_carbonfly_components import _exec_gh


def _component(monkeypatch, name, **values):
    relative = 'bf_foam/src/BF_{}.py'.format(name)
    path = Path(__file__).parents[1] / 'butterfly_grasshopper' / relative
    inputs = {entry['name']: None for entry in parse_component_file(str(path))['Inputs']}
    assert values.keys() <= inputs.keys()
    inputs.update(values)
    return _exec_gh(relative, inputs, monkeypatch)


def _wind_model(monkeypatch):
    tower = Room.from_box('tower', width=4, depth=4, height=4)
    tunnel = WindTunnelBuilder(tower.boundary_surfaces).build_rectangular_domain()
    original = tunnel['block_mesh'].to_dict()
    auto = _component(monkeypatch, 'Auto_Mesh', _domain=tunnel['block_mesh'],
                      focus_=list(tower.boundary_surfaces), _resolution_=4,
                      _refine_level_=1, loc_in_mesh_=tunnel['location_in_mesh'])
    assert not auto['_warnings'], auto['_report']
    assert auto['loc_in_mesh'] == tunnel['location_in_mesh']
    assert auto['cell_size'] == 1
    assert auto['n_cells'] == [35, 28, 16]
    assert tunnel['block_mesh'].to_dict() == original
    return Model('wind', surfaces=tunnel['surfaces'] + list(tower.boundary_surfaces),
                 refinement_regions=[auto['refinement']], mesh_settings=auto['mesh_settings'])


@pytest.mark.parametrize('dialect', ['foundation_v13', 'esi_v2412'])
def test_tunnel_auto_focus_roundtrip_and_writer(monkeypatch, tmp_path, dialect):
    model = _wind_model(monkeypatch)
    data = json.loads(json.dumps(model.to_dict()))
    ModelSchema.model_validate(data)
    clone = Model.from_dict(data)
    block = clone.mesh_settings.block_mesh
    assert clone.duplicate().mesh_settings.to_dict() == model.mesh_settings.to_dict()
    assert block.grading[0][0][2] < 1 < block.grading[0][-1][2]
    assert block.grading[2][0] == (6, 6, 1)
    for i in range(3):
        edges = block.axis_edges(i)
        assert len(edges) == block.resolved_n_cells[i] + 1
        assert edges[0] == block.min_point[i] and edges[-1] == block.max_point[i]
        widths = [b - a for a, b in zip(edges, edges[1:])]
        assert min(widths) == pytest.approx(1)
        assert max(max(a / b, b / a) for a, b in zip(widths, widths[1:])) <= 1.150001
    uniform, _ = auto_mesh_settings(block, clone.refinement_regions[0].bounding_box,
                                    cell_size=1, growth=1)
    assert uniform.block_mesh.grading == (1, 1, 1)
    assert uniform.block_mesh.resolved_n_cells == (84, 44, 24)
    files = write_meshing_files(clone, tmp_path, dialect=dialect)
    bm = files['blockMeshDict'].read_text()
    snappy = ' '.join(files['snappyHexMeshDict'].read_text().split())
    assert '(35 28 16) simpleGrading (((18 10 ' in bm
    assert 'auto_focus' in snappy and 'min (-2 -2 0); max (6 6 6);' in snappy
    assert ('mode inside; level 1;' if dialect == 'foundation_v13'
            else 'mode inside; levels ((1e+15 1));') in snappy


def test_room_auto_to_manual_grading_and_snappy(monkeypatch, tmp_path):
    room = Room.from_box('office', width=6, depth=4, height=3)
    auto = _component(monkeypatch, 'Auto_Mesh', _domain=room, _refine_level_='0')
    assert not auto['_warnings'], auto['_report']
    assert auto['n_cells'] == [28, 20, 16]
    assert auto['cell_size'] == 0.25
    assert auto['loc_in_mesh'] == room.location_in_mesh
    assert auto['refinement'] is None
    assert tuple(auto['block_mesh'].min_point) == (-0.5, -0.5, -0.5)
    assert tuple(auto['block_mesh'].max_point) == (6.5, 4.5, 3.5)
    manual = _component(monkeypatch, 'Mesh_Grading', _block_mesh=auto['block_mesh'],
                        x_=['1 2 4\n2 3 1'], y_=[0.5], z_=[], n_cells_=[10, 8, 6])
    assert not manual['_warnings'], manual['_report']
    assert manual['x_edges'][4] == pytest.approx(-0.5 + 7 / 3)
    assert manual['n_cells'] == [10, 8, 6]
    assert len(manual['z_edges']) == 7
    x = manual['x_edges']
    assert (x[4] - x[3]) / (x[1] - x[0]) == pytest.approx(4)
    y = manual['y_edges']
    assert (y[-1] - y[-2]) / (y[1] - y[0]) == pytest.approx(0.5)
    assert auto['block_mesh'].grading == (1, 1, 1)
    assert auto['block_mesh'].n_cells is None
    snappy = _component(monkeypatch, 'SnappyHexMesh_Settings', block_mesh_=manual['block_mesh'],
                        loc_in_mesh_=auto['loc_in_mesh'], _cells_between_=4)
    settings = snappy['mesh_settings']
    assert settings.block_mesh is not manual['block_mesh']
    assert settings.snappy_hex_mesh.n_cells_between_levels == 4
    model = Model.from_rooms_and_faces('office_case', rooms=[room], mesh_settings=settings)
    files = write_meshing_files(model, tmp_path)
    bm = files['blockMeshDict'].read_text()
    assert '(10 8 6) simpleGrading (((1 2 4) (2 3 1)) 0.5 1)' in bm
    assert 'boundingBox' in bm
    multi, _ = build_multiregion_block_mesh_dict(model, [])
    assert '(10 8 6) simpleGrading (((1 2 4) (2 3 1)) 0.5 1)' in multi.to_string()


def test_sector_does_not_silently_discard_multi_grading():
    tower = Room.from_box('tower', width=4, depth=4, height=4)
    tunnel = WindTunnelBuilder(tower.boundary_surfaces).build_cylindrical_domain()
    settings, _ = auto_mesh_settings(tunnel['block_mesh'], tower.bounding_box)
    model = Model('wind', surfaces=tunnel['surfaces'], mesh_settings=settings)
    with pytest.raises(ValueError, match='rectangular'):
        build_block_mesh_dict(model)


def test_legacy_simple_grading_and_ceiling_counts(monkeypatch):
    block = _component(monkeypatch, 'BlockMesh_Settings', _min_pt=(0, 0, 0),
                       _max_pt=(3.1, 1.2, 2), _cell_size_=1, _grading_=[1, 1, 2])
    assert block['n_cells'] == [4, 2, 2]
    data = block['block_mesh'].to_dict()
    assert data['grading'] == [1, 1, 2]
    assert BlockSchema.model_validate(data).grading == [1, 1, 2]
    model = Model('simple', mesh_settings=MeshSettings('blockMesh', BlockMeshSettings.from_dict(data)))
    assert '(4 2 2) simpleGrading (1 1 2)' in build_block_mesh_dict(model).to_string()
    edited = graded_block(block['block_mesh'], [1, 1, 1, 1, 1, 1], counts=[5, 2, 2])
    # Half-up gives 3 + 3, the first equal maximum then loses one cell.
    assert edited.axis_edges(0)[2] == pytest.approx(1.55)
    assert edited.grading[2] == 2


@pytest.mark.parametrize('bad', [0, -2, float('inf'), float('nan'), [],
                                 [[1, 2]], [[1, 0, 1]], [[1, 1, 1], [1, 100, 1]]])
def test_invalid_grading_rejected_by_core_and_schema(bad):
    data = BlockMeshSettings((0, 0, 0), (2, 2, 2)).to_dict()
    data['grading'][1] = bad
    with pytest.raises((TypeError, ValueError)):
        BlockMeshSettings.from_dict(data)
    with pytest.raises(ValidationError):
        BlockSchema.model_validate(data)


def test_invalid_inputs_and_room_focus(monkeypatch):
    room = Room.from_box('lab', width=12, depth=4, height=3)
    region = RefinementRegion.from_box('desk', (1, 1, 0), (3, 3, 1.5))
    result = _component(monkeypatch, 'Auto_Mesh', _domain=room, focus_=[region],
                        cell_size_=0.3, _resolution_=99, _padding_=1, _refine_level_=2)
    assert result['cell_size'] == 0.3
    assert result['refinement'].levels[0][1] == 2
    assert result['block_mesh'].grading[0][-1][2] > 1
    for args in ({'_growth_': 0.9}, {'_padding_': -1}, {'_resolution_': 1.5},
                 {'_refine_level_': 1}, {'loc_in_mesh_': (900, 0, 0)},
                 {'loc_in_mesh_': (-0.1, 1.0, 1.0)},
                 {'focus_': [BoundingBox3D((90, 80, 70), (99, 89, 79))]}):
        failed = _component(monkeypatch, 'Auto_Mesh', _domain=room, **args)
        assert failed['_warnings'] and failed['mesh_settings'] is None
    for args in ({'x_': [1, 2]}, {'n_cells_': [2, 1.4, 1]}, {'z_': [0]}):
        failed = _component(monkeypatch, 'Mesh_Grading', _block_mesh=result['block_mesh'], **args)
        assert failed['_warnings'] and failed['block_mesh'] is None


@pytest.mark.parametrize('dialect', ['foundation_v13', 'esi_v2412'])
def test_exact_distance_geometry_is_staged_separately_in_si(monkeypatch, tmp_path, dialect):
    room = Room.from_box('sample', width=6000, depth=4000, height=3000)
    geo = room.faces[0].triangulated_mesh3d
    inputs = dict(_geo=geo, _name_='shell', _mode_='distance',
                  _level=[3, 1], distances_=[100, 500])
    region = _component(monkeypatch, 'Refinement_Region', **inputs)['refinement']
    settings, _ = auto_mesh_settings(room)
    model = Model.from_rooms_and_faces('office', rooms=[room], refinement_regions=[region],
                                       mesh_settings=settings, units='Millimeters')
    data = model.to_dict()
    ModelSchema.model_validate(data)
    files = write_meshing_files(Model.from_dict(data), tmp_path, dialect=dialect)
    stl = files['refinement:shell'].read_text()
    assert 'solid shell' in stl and 'vertex 6 ' in stl and '6000' not in stl
    assert 'solid shell' not in files['stl'].read_text()
    text = ' '.join(files['snappyHexMeshDict'].read_text().split())
    assert 'mode distance; levels ((0.1 3) (0.5 1));' in text
    if dialect == 'foundation_v13':
        assert 'shell { type triSurface; file "shell.stl"; name shell;' in text
    else:
        assert 'shell.stl { type triSurfaceMesh; name shell;' in text
    for distances, levels in (([1], [2, 1]), ([1, 1], [2, 1]), ([1, 2], [1, 2])):
        with pytest.raises(ValueError):
            _component(monkeypatch, 'Refinement_Region',
                       **dict(inputs, distances_=distances, _level=levels))
    model.add_refinement_region(region.duplicate())
    with pytest.raises(ValueError, match='Duplicate'):
        write_meshing_files(model, tmp_path, dialect=dialect)


@pytest.mark.wsl_live
def test_live_graded_tunnel_and_distance_refinement(monkeypatch, tmp_path):
    from butterfly_openfoam.wsl import detect_environment
    if not detect_environment().openfoam_available:
        pytest.skip('WSL2 OpenFOAM is unavailable')
    model = _wind_model(monkeypatch)
    roof = next(s for s in model.surfaces if s.identifier == 'tower_roof')
    model.add_refinement_region(RefinementRegion.from_distance(
        'roof_shell', roof.geometry.triangulated_mesh3d, [(0.75, 2), (1.5, 1)]))
    case = write_openfoam_case(model, tmp_path / ('bf_grading_' + uuid4().hex))
    check = run_meshing(case, backend='snappyHexMesh', n_processors=1,
                        cleanup_staged=True, timeout=120)
    assert check.passed and check.n_failed_checks == 0, check.to_dict()
    assert check.n_cells > 35 * 28 * 16
    assert 'roof_shell' in (case / 'log.snappyHexMesh').read_text()


@pytest.mark.wsl_live
def test_live_graded_room(monkeypatch, tmp_path):
    from butterfly_openfoam.wsl import detect_environment
    if not detect_environment().openfoam_available:
        pytest.skip('WSL2 OpenFOAM is unavailable')
    room = Room.from_box('office', width=6, depth=4, height=3)
    auto = _component(monkeypatch, 'Auto_Mesh', _domain=room)
    graded = _component(monkeypatch, 'Mesh_Grading', _block_mesh=auto['block_mesh'],
                        z_=['2 6 4', '6 8 1', '2 6 0.25'], n_cells_=[28, 20, 20])
    manual = _component(monkeypatch, 'SnappyHexMesh_Settings', block_mesh_=graded['block_mesh'],
                        loc_in_mesh_=auto['loc_in_mesh'])
    model = Model.from_rooms_and_faces('room_case', rooms=[room],
                                       mesh_settings=manual['mesh_settings'])
    case = write_openfoam_case(model, tmp_path / ('bf_room_' + uuid4().hex))
    check = run_meshing(case, backend='snappyHexMesh', n_processors=1,
                        cleanup_staged=True, timeout=120)
    assert check.passed and check.n_failed_checks == 0, check.to_dict()
    text = (case / 'log.checkMesh').read_text()
    assert 'office_roof' in text and 'office_floor' in text
    assert 'boundingBox' not in text
