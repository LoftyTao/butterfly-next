"""Preview changes must not alter the authoritative sample map."""
from copy import deepcopy

import pytest
from ladybug.legend import LegendParameters
from ladybug_geometry.geometry3d import Mesh3D, Point3D, Vector3D

from butterfly.result import ProbeResult
from butterfly_grasshopper.displaymesh import continuous_mesh, spaced_vectors
from butterfly_grasshopper.visutil import probe_result_to_vis_set


def sheet():
    grid = [Point3D(x, y, 0) for y in (0, 1, 2) for x in (0, 1, 2)]
    return Mesh3D(grid, [(0, 1, 4, 3), (1, 2, 5, 4), (3, 4, 7, 6), (4, 5, 8, 7)])


@pytest.mark.parametrize('mode', [0, 1, 2, 3])
def test_continuity_and_raw_values(mode):
    mesh = sheet()
    values = [1, 3, 7, 9]
    probe = ProbeResult('plane', list(mesh.face_centroids), {'T': values}, mesh)
    before = deepcopy(probe.to_dict())
    legend = LegendParameters()
    layer = probe_result_to_vis_set(probe, 'T', legend_parameters=legend,
                                    color_mode=mode).geometry[0]
    data = layer.data_sets[0].values
    surface = layer.geometry[0]
    assert probe.to_dict() == before
    assert legend.min is None and legend.max is None
    if mode == 0:
        assert layer.matching_method == 'faces'
        assert list(data) == values
    else:
        assert layer.matching_method == 'vertices'
        assert len(data) == len(surface.vertices)
        assert len(surface.faces) == (16 if mode == 2 else 4)
        assert data[surface.vertices.index(Point3D(1, 1, 0))] == pytest.approx(5.)
        assert list(data[-4:]) == values if mode == 2 else min(data) >= min(values)
        gc = layer.graphic_container()
        assert (gc.legend_parameters.min, gc.legend_parameters.max) == (1, 9)


@pytest.mark.parametrize('mode', [1, 3])
def test_missing_diagonals_and_right_angle_do_not_share_values(mode):
    mesh = sheet()
    probe = ProbeResult('corners', mesh.face_centroids, {'T': [1., None, None, 9.]}, mesh)
    layer = probe_result_to_vis_set(probe, 'T', color_mode=mode).geometry[0]
    m = layer.geometry[0]
    assert len(m.faces) == 2 and len(m.vertices) == 8
    assert set(m.faces[0]).isdisjoint(m.faces[1])
    assert layer.data_sets[0].values == pytest.approx((1.,)*4 + (9.,)*4)
    folded = Mesh3D([Point3D(*p) for p in [(0,0,0),(1,0,0),(1,1,0),(0,1,0),(1,1,1),(0,1,1)]],
                    [(0,1,2,3),(3,2,4,5)])
    out, cols = continuous_mesh(folded, [0., 30.], smooth=mode == 3)
    assert len(out.vertices) == 8 and max(cols[:4]) == 0.


def test_optional_filter_reduces_grid_noise_without_changing_original_samples():
    mesh = sheet()
    raw = [2., 8., 8., 2.]
    _, colors = continuous_mesh(mesh, raw, smooth=True)
    assert colors == pytest.approx([5.] * 9)
    assert raw == [2., 8., 8., 2.]
    with pytest.raises(ValueError):
        continuous_mesh(mesh, raw, keep_centers=True, smooth=True)


@pytest.mark.parametrize('axis', ['X', 'Y', 'Z'])
def test_signed_vorticity_units_do_not_depend_on_section_axis(axis):
    m = sheet()
    key = 'omega' + axis
    result = ProbeResult('sample', m.face_centroids, {key: [-4, -1, 2, 4]}, m)
    layer = probe_result_to_vis_set(result, key, color_mode=2).geometry[0]
    data = layer.data_sets[0]
    assert data.unit == '1/s'
    assert data.legend_parameters.title == 'Vorticity ' + axis + ' (1/s)'
    assert list(data.values[-4:]) == [-4, -1, 2, 4]


def test_existing_vertices_points_and_categories_keep_their_binding():
    m = sheet()
    values = list(range(len(m.vertices)))
    probe = ProbeResult('points', m.vertices, {'T': values}, m)
    layer = probe_result_to_vis_set(probe, 'T', color_mode=2).geometry[0]
    assert layer.matching_method == 'vertices'
    assert list(layer.data_sets[0].values) == values
    legend = LegendParameters()
    legend.ordinal_dictionary = {0: 'good', 1: 'bad'}
    grouped = ProbeResult('categories', m.face_centroids, {'category': [0, 0, 1, 1]}, m)
    layer = probe_result_to_vis_set(grouped, 'category', color_mode=1,
                                    legend_parameters=legend).geometry[0]
    assert layer.matching_method == 'faces'
    assert list(layer.data_sets[0].values) == [0, 0, 1, 1]
    point = ProbeResult('sample', [Point3D(1, 0, 0)], {'T': [270.]})
    assert probe_result_to_vis_set(point, 'T', color_mode=2).geometry[0].matching_method == 'geometries'


def test_vector_gap_is_three_dimensional_and_ignores_missing_or_zero_vectors():
    points = [Point3D(x, 0, z) for x, z in ((-1,0),(-.5,0),(0,0),(.09,0),(.1,0),(0,1))]
    vectors = [None, Vector3D(), Vector3D(0,0,1), Vector3D(0,1,0),
               Vector3D(1,0,0), Vector3D(0,0,1)]
    keep = list(spaced_vectors(points, vectors, list(range(6)), .1))
    assert [v[2] for v in keep] == [2, 4, 5]
    assert len(list(spaced_vectors(points, vectors, list(range(6)), 0))) == 4
    for bad in (-1, float('nan'), float('inf')):
        with pytest.raises(ValueError):
            list(spaced_vectors(points, vectors, list(range(6)), bad))
    p = ProbeResult('original', points, {'U': [(2.,0,0)]*6})
    with pytest.raises(ValueError):
        probe_result_to_vis_set(p, color_mode=1.5)
