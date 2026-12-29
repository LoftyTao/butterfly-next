"""Saved cases, spatial samples and Ladybug display integration."""
import json

import pytest
from ladybug.legend import LegendParameters
from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from butterfly.result import MeshResult, ProbeResult
from butterfly_grasshopper.resultutil import (
    field_data, result_catalog, select_result, streamline_paths,
)
from butterfly_grasshopper.visutil import probe_result_to_vis_set


@pytest.fixture
def quad():
    return Mesh3D(
        [Point3D(0, 0, 0), Point3D(1, 0, 0), Point3D(1, 1, 0), Point3D(0, 1, 0)],
        [(0, 1, 2), (0, 2, 3)],
    )


def test_case_selection_is_explicit_and_lazy(quad, tmp_path):
    pr = ProbeResult('walk', quad.vertices, {'T': [290, 291, None, 293]}, time_step=12)
    mr = MeshResult('cut', quad, {'T': [295, 297]}, time_step=13)
    path = tmp_path / 'bf_postprocess_air.json'
    path.write_text(json.dumps({
        'probe_results': {'walk': pr.to_dict()},
        'mesh_results': {'cut': mr.to_dict()},
    }), encoding='utf-8')
    cat = result_catalog(str(tmp_path))
    assert sorted(cat) == ['cut', 'walk']
    assert isinstance(cat['cut'], dict)
    for name in (None, 'other'):
        with pytest.raises(ValueError, match='cut, walk'):
            select_result(cat, name)
    assert select_result(cat, 'walk').to_dict() == pr.to_dict()
    assert select_result(cat, 'cut').to_dict() == mr.to_dict()
    assert select_result(result_catalog(pr)) is pr
    assert select_result(result_catalog(mr.to_dict())).time_step == 13
    (tmp_path / 'bf_postprocess_solid.json').write_text('{}', encoding='utf-8')
    with pytest.raises(ValueError, match='region file'):
        result_catalog(str(tmp_path))
    assert select_result(result_catalog(str(path)), 'cut').identifier == 'cut'


def test_derived_fields_and_missing_vector_indices(quad):
    pr = ProbeResult('wind', quad.vertices, {
        'U': [[3, 4, 12], None, [0, 0, 0], [0, float('inf'), 1]],
        'T': [290.15, None, 293.15, float('nan')],
    })
    assert field_data(pr, 'U')[1] == [13.0, None, 0.0, None]
    points, values, vectors = field_data(pr, 'Uxy')
    assert tuple(points) == quad.vertices
    assert values == [5.0, None, 0.0, None]
    assert vectors[0].z == 0 and vectors[1] is None
    assert pr.fields['U'][0][-1] == 12
    assert field_data(pr, 'T_C')[1] == [17.0, None, 20.0, None]
    assert field_data(pr, 'VAF', 10)[1] == [1.3, None, 0.0, None]
    for speed in (None, 0, float('nan'), -1, float('inf')):
        with pytest.raises(ValueError, match='ref_speed_'):
            field_data(pr, 'VAF', speed)
    empty = ProbeResult('empty', quad.vertices, {'U': [None] * 4})
    assert field_data(empty, 'U')[2] == [None] * 4
    assert probe_result_to_vis_set(empty) is None


def test_signed_velocity_components_preserve_backflow_and_holes(quad):
    pr = ProbeResult('section', quad.vertices, {
        'U': [(-2, 3, -1), None, (0, -2, 4), (1, float('nan'), 2)]})
    for key, values in (('Ux', [-2, None, 0, None]), ('Uy', [3, None, -2, None]),
                        ('Uz', [-1, None, 4, None])):
        points, scalars, vectors = field_data(pr, key)
        assert points == pr.points and scalars == values and vectors == []
        layer = probe_result_to_vis_set(pr, key).geometry[0].data_sets[0]
        assert layer.values == (values[0], values[2])
        assert layer.unit == 'm/s'
        assert layer.legend_parameters.title == key + ' (m/s)'
    cut = MeshResult('plane', quad, {'U': [(-5, 1, 0), None], 'Ux': [4, 8]})
    assert field_data(cut, 'Ux')[1] == [4, 8]  # Explicit data wins.
    assert field_data(cut, 'Uy')[1] == [1, None]
    assert field_data(ProbeResult('outside', quad.vertices, {'U': [None] * 4}), 'Ux')[1:] == (
        [None] * 4, [])


def test_display_does_not_paint_holes_or_mutate_legend(quad):
    cut = MeshResult('plane', quad, {'U': [[0, 0, 2], None]})
    legend = LegendParameters(min=0, max=5)
    vis = probe_result_to_vis_set(cut, legend_parameters=legend, vector_scale=1)
    layer, arrows = vis.geometry
    assert len(layer.geometry[0].faces) == 1 and len(quad.faces) == 2
    assert layer.data_sets[0].values == (2.0,)
    assert len(arrows.geometry) == 3
    assert legend.is_title_default
    assert layer.data_sets[0].legend_parameters.max == 5
    assert layer.graphic_container().value_colors[0] != arrows.geometry[0].color
    assert len(vis.to_dict()['geometry']) == 2
    pr = ProbeResult('verts', quad.vertices, {'T': [300, None, 302, 303]}, mesh=quad)
    layer = probe_result_to_vis_set(pr, 'T').geometry[0]
    assert len(layer.geometry[0].faces) == 1
    assert layer.data_sets[0].values == (300, 302, 303)
    pr.fields['T'][0] = None
    layer = probe_result_to_vis_set(pr, 'T').geometry[0]
    assert list(layer.geometry) == list(quad.vertices[2:])
    assert layer.data_sets[0].values == (302, 303)


def test_streamline_connectivity_is_not_flattened():
    pts = [[0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0]]
    line_set = {'points': pts, 'lines': [[0, 2], [3, 1]]}
    data = {'streamline_results': {'path': line_set}}
    assert list(streamline_paths(data)) == [[pts[0], pts[2]], [pts[3], pts[1]]]
    line_set['lines'][1][0] = -1
    with pytest.raises(ValueError, match='connectivity'):
        list(streamline_paths(data))
    assert list(streamline_paths({'streamlines': ['old']})) == []


def test_resume_snapshot_ignores_post_copies_and_rejects_ambiguity(tmp_path):
    from butterfly.model import Model
    from butterfly_grasshopper.solution import resolve_postprocess_inputs
    model = Model('case1')
    raw = json.dumps(model.to_dict())
    (tmp_path / 'case1_post.bfjson').write_text('{}', encoding='utf-8')
    assert resolve_postprocess_inputs(str(tmp_path))['missing_model']
    (tmp_path / 'case1.bfjson').write_text(raw, encoding='utf-8')
    resumed = resolve_postprocess_inputs(str(tmp_path))
    assert resumed['ok'] and resumed['model'].identifier == 'case1'
    (tmp_path / 'other.bfjson').write_text(raw, encoding='utf-8')
    conflict = resolve_postprocess_inputs(str(tmp_path))
    assert not conflict['ok'] and 'Multiple BFJSON' in conflict['error']['cause']
    assert resolve_postprocess_inputs(str(tmp_path), model_input=model)['ok']
    assert not resolve_postprocess_inputs(str(tmp_path), model_input=model, region_input='../air')['ok']


def test_derived_comfort_preserves_mesh_time_and_positions(quad):
    from butterfly_grasshopper.resultutil import comfort_result
    pr = ProbeResult('site', quad.face_centroids, {'T': [299, None]}, mesh=quad, time_step=65)
    result, vis = comfort_result(pr, {'UTCI': [30, None], 'RH': [57, None]}, 'UTCI')
    assert result.mesh is quad and result.points == pr.points and result.time_step == 65
    assert result.fields['RH'] == [57, None]
    assert vis.geometry[0].data_sets[0].values == (30,)


def _embedded_wind():
    def record(angle, data):
        result = ProbeResult('center', [(4, 3, 1.5), (3, 2, 1.5), (2, 1, 1.5)], {'U': data})
        return {'direction': angle, 'data': {'probe_results': {'center': result.to_dict()}}}

    return {
        'type': 'ButterflyWindResults', 'version': 1, 'status': 'complete',
        'settings': {'directions_deg': [270, 0], 'reference_velocity': 5.0,
                     'roughness_z0': 0.1, 'reference_height': 10.0},
        'wind_statistics': {'source': 'site.epw', 'valid_hours': 4,
                            'bins': [[270, 5, 2], [0, 5, 2]]},
        'ranges': {'center': {'U': [1.0, 6.0]}},
        'cases': [record(270, [[3, 4, 0], [1, 0, 0], None]),
                  record(0, [[0, 0, -6], None, None])],
    }


def test_packed_wind_and_statistics():
    from butterfly_grasshopper.resultutil import read_result_source, wind_weather
    idx = read_result_source(json.dumps(_embedded_wind()))
    assert idx.select() == idx.select(-90) == 270
    assert idx.select(360) == 0
    for choice in ('west', -30, 90, 'nan', 'inf'):
        with pytest.raises(ValueError):
            idx.select(choice)
    assert idx.field_range('center', 'VAF') == (0.2, 1.2)
    assert idx.field_range('center', 'U') == (1, 6)
    assert idx.statistic('center', 'U', 'max', 5)[1:] == ([6, None, None], [0, None, None])
    assert idx.statistic(None, 'Uxy', 'max', 5)[1:] == ([5, None, None], [270, None, None])
    assert idx.statistic(None, 'VAF', 'min', 5)[1:] == ([1, None, None], [270, None, None])
    assert idx.statistic(None, 'U', 'mean', None)[1:] == ([5.5, None, None], [])
    speeds, dirs, label = wind_weather(idx, None)
    assert speeds == [5, 5, 5, 5] and dirs == [270, 270, 0, 0] and 'site.epw' in label
    with pytest.raises(ValueError, match='Hourly'):
        wind_weather(idx, None, hour=0)


def test_index_rejects_mismatch_and_unsafe_paths(tmp_path):
    from butterfly_grasshopper.resultutil import read_result_source, WindResults
    bad = _embedded_wind()
    bad['cases'].reverse()
    with pytest.raises(ValueError, match='misordered'):
        WindResults(bad)
    bad = _embedded_wind()
    bad['cases'][1]['data']['probe_results']['center']['points'].reverse()
    with pytest.raises(ValueError, match='coordinates'):
        list(WindResults(bad).probes())
    bad['status'] = 'sampling'
    with pytest.raises(ValueError, match='Incomplete'):
        WindResults(bad)
    bad = _embedded_wind()
    bad['cases'][1] = {'direction': 0, 'file': '../out.json'}
    with pytest.raises(ValueError, match='inside'):
        WindResults(bad, str(tmp_path)).data(0)
    with pytest.raises(ValueError, match='portable'):
        read_result_source(json.dumps(bad)).data(0)


def test_offset_mesh_and_contrast(quad):
    from butterfly.probe import ProbeCloud
    from butterfly_grasshopper.visutil import sample_mesh
    grid = ProbeCloud.from_mesh3d('walk', quad, offset=1.5)
    probe = ProbeResult('walk', grid.points, {'U': [[1, 0, 0], [3, 1, 0]]}, mesh=quad)
    displayed = sample_mesh(probe)
    assert all(p.z == 1.5 for p in displayed.vertices)
    assert all(p.z == 0 for p in probe.mesh.vertices)
    vis = probe_result_to_vis_set(probe, vector_scale=1)
    layer, arrows = vis.geometry
    assert layer.geometry[0].face_centroids == grid.points
    assert all(line.geometry.p1.z == 1.5 for line in arrows.geometry)
    colors = layer.graphic_container().value_colors
    assert all(arrows.geometry[3 * i].color != color for i, color in enumerate(colors))
    solo = ProbeResult('point', [(1, 0, 2)], {'U': [[1, 0, 0]]})
    assert probe_result_to_vis_set(solo).geometry[1].identifier == 'ProbeLabels'


def test_neutral_context_uses_solved_geometry(quad):
    from butterfly_grasshopper.visutil import result_context_to_vis_set
    context = result_context_to_vis_set([quad.to_dict()])
    assert context.geometry[0].identifier == 'Buildings'
    assert context.geometry[0].geometry[0].geometry.faces == quad.faces
    assert result_context_to_vis_set(None) is None


def test_streamline_result_is_selectable_without_joining_tracks():
    from butterfly_grasshopper.visutil import streamline_vis_set
    raw = {'type': 'StreamlineResult', 'identifier': 'wake', 'time_step': 12,
           'points': [[0, 0, 0], [1, 0, 0], [2, 1, 0], [3, 1, 0]],
           'lines': [[1, 0], [2, 3]], 'point_data': {'U': [[v, 0, 0] for v in (1, 2, 3, 4)]}}
    catalog = result_catalog({'streamline_results': {'wake': raw}})
    result = select_result(catalog)
    values = field_data(result, 'U')[1]
    assert result.time_step == 12
    layer = streamline_vis_set(result, values, raw['lines'], 'U').geometry[0]
    assert len(layer.geometry) == 2
    assert layer.geometry[0].p1 == result.points[1]
    assert layer.geometry[0].p2 == result.points[0]
    assert layer.data_sets[0].values == (1.5, 3.5)
    with pytest.raises(ValueError, match='connectivity'):
        streamline_vis_set(result, values, [[0, -1]], 'U')
    raw['lines'] = []
    with pytest.raises(ValueError, match='No streamline'):
        select_result(catalog)


def test_display_layers_share_only_identically_aligned_cells(quad):
    from butterfly_grasshopper.resultutil import comfort_result
    probe = ProbeResult('walk', quad.face_centroids, {'T': [300, None]}, mesh=quad)
    _, vis = comfort_result(probe, {'UTCI': [26, None], 'RH': [68, None],
                                    'PMV': [0.2, 0.7]}, 'UTCI', LegendParameters(min=10, max=40))
    layer = vis.geometry[0]
    assert len(layer.geometry[0].faces) == 1 and len(layer.data_sets) == 2
    assert [str(s.data_type) for s in layer.data_sets] == [
        'Universal Thermal Climate Index', 'Relative Humidity']
    assert [s.unit for s in layer.data_sets] == ['C', '%']
    assert layer.data_sets[0].legend_parameters.max == 40
    assert layer.data_sets[1].legend_parameters.max != 40
    layer.active_data = 1
    assert layer.graphic_container().values == (68,)


def test_projected_arrows_stay_on_vertical_sampling_plane():
    pr = ProbeResult('plane', [(0, 0, 0)], {'U': [(3, 4, 12)]})
    for field, zero_axis, length in [('Uxy', 'z', 5), ('Uxz', 'y', 153**0.5),
                                     ('Uyz', 'x', 160**0.5)]:
        _, values, vectors = field_data(pr, field)
        assert values == pytest.approx([length])
        assert getattr(vectors[0], zero_axis) == 0
        layer = probe_result_to_vis_set(pr, field, vector_scale=1).geometry[-1]
        assert layer.identifier == 'VelocityVectors'
        assert len(layer.geometry) == 3
        assert all(getattr(obj.geometry.p2, zero_axis) == 0 for obj in layer.geometry)


def test_peak_direction_values_are_degrees_and_legend_is_discrete():
    from butterfly.resultio import WindResults
    from butterfly_grasshopper.visutil import peak_direction_vis_set
    wind = WindResults(_embedded_wind())
    result, angles, governing = wind.statistic(None, 'Uxy', 'max_direction', 5)
    assert angles == governing == [270, None, None]
    vis = peak_direction_vis_set(result, 'Uxy', angles, wind.directions)
    assert vis.geometry[0].graphic_container().legend.segment_text == ['0 deg', '270 deg']
    assert vis.geometry[0].data_sets[0].values == (1,)


def test_switchable_metrics_do_not_keep_static_point_labels():
    from butterfly_grasshopper.resultutil import comfort_result
    pr = ProbeResult('single', [(0, 0, 1)], {'U': [(1, 0, 0)]})
    _, vis = comfort_result(pr, {'UTCI': [20], 'RH': [45]}, 'UTCI')
    assert len(vis.geometry) == 1
    assert len(vis.geometry[0].data_sets) == 2
