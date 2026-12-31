# coding: utf-8
"""Unit and runtime tests for OpenFOAM Mesh Inspection & Carbonfly GH components."""
import io
import json
import os
import sys
import types
from contextlib import redirect_stdout

import pytest
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.line import LineSegment3D
from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.plane import Plane
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from butterfly.boundarycondition import HumanRespirationBC, RecirculationBC, WallBC
from butterfly.model import Model
from butterfly.probe import CuttingPlane
from butterfly.result import ProbeResult
from butterfly.surface import BoundarySurface
from butterfly_schema.carbonfly import CarbonflyModelProperties, CarbonflySurfaceProperties

import butterfly_grasshopper.bridge as bridge_mod
from butterfly_grasshopper.carbonflyutil import (
    bsa_du_bois,
    build_lod0_manikin_faces,
    co2_mass_fraction_to_ppm,
    co2_ppm_to_mass_fraction,
    set_carbonfly_model_properties,
    set_carbonfly_surface_properties,
)
from butterfly_grasshopper.rhinoutil import coerce_plane
from butterfly_grasshopper.visutil import (
    FAILED_SET_COLORS,
    PATCH_TYPE_COLORS,
    checkmesh_sets_to_vis_set,
    compact_mesh_to_mesh3d,
    polymesh_payload_to_vis_set,
)


def _exec_gh(rel_path, inputs, monkeypatch, required_ok=True, conv_to_meters=1.0):
    """Execute a GH component script under mocked ghenv and ladybug_rhino."""
    pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    full_path = os.path.join(pkg_root, 'butterfly_grasshopper', rel_path)

    warnings_recorded = []

    lbr_pkg = types.ModuleType('ladybug_rhino')
    lbr_gh = types.ModuleType('ladybug_rhino.grasshopper')
    lbr_gh.all_required_inputs = lambda comp: required_ok
    lbr_gh.turn_off_old_tag = lambda comp: None
    lbr_gh.give_warning = lambda comp, msg: warnings_recorded.append(msg)
    lbr_gh.give_remark = lambda comp, msg: None
    lbr_gh.hide_output = lambda comp, idx: None
    lbr_gh.wrap_output = lambda out: list(out)
    lbr_gh.longest_list = lambda vals, idx: vals[idx] if idx < len(vals) else vals[-1]
    lbr_gh.document_counter = lambda name: 1

    lbr_cfg = types.ModuleType('ladybug_rhino.config')
    lbr_cfg.units_system = lambda: 'Meters' if conv_to_meters == 1.0 else 'Millimeters'
    lbr_cfg.current_tolerance = lambda: 0.01
    lbr_cfg.conversion_to_meters = lambda: conv_to_meters
    lbr_cfg.angle_tolerance = 1.0

    lbr_to = types.ModuleType('ladybug_rhino.togeometry')
    lbr_to.to_face3d = lambda g: [g]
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
    lbr_from.from_linesegment3d = lambda seg: seg

    monkeypatch.setitem(sys.modules, 'ladybug_rhino', lbr_pkg)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.grasshopper', lbr_gh)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.config', lbr_cfg)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.togeometry', lbr_to)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.fromgeometry', lbr_from)

    class _DummyComp(object):
        pass

    class _DummyEnv(object):
        Component = _DummyComp()

    ns = {'ghenv': _DummyEnv()}
    ns.update(inputs)
    buf = io.StringIO()
    with open(full_path, 'r', encoding='utf-8') as fp:
        code = compile(fp.read(), full_path, 'exec')
    with redirect_stdout(buf):
        exec(code, ns)
    ns['_report'] = buf.getvalue()
    ns['_warnings'] = warnings_recorded
    return ns


# ---------------------------------------------------------------------------
# 1. rhinoutil.coerce_plane
# ---------------------------------------------------------------------------


def test_rhinoutil_coerce_plane_all_forms():
    assert coerce_plane(None) is None

    # Butterfly CuttingPlane
    cp = CuttingPlane('z_slice', Point3D(1.0, 2.0, 1.5), Vector3D(0.0, 0.0, 1.0))
    assert coerce_plane(cp) == ((1.0, 2.0, 1.5), (0.0, 0.0, 1.0))

    # LBT Plane
    pl = Plane(Vector3D(0.0, 1.0, 0.0), Point3D(0.0, 3.0, 0.0))
    assert coerce_plane(pl) == ((0.0, 3.0, 0.0), (0.0, 1.0, 0.0))

    # 2-tuple (origin, normal)
    assert coerce_plane(((1, 2, 3), (0, 0, 1))) == ((1.0, 2.0, 3.0), (0.0, 0.0, 1.0))

    # Duck-typed Rhino.Geometry.Plane
    class _Pt3d(object):
        def __init__(self, x, y, z):
            self.X, self.Y, self.Z = x, y, z

    class _RhPlane(object):
        Origin = _Pt3d(2.0, 4.0, 1.2)
        ZAxis = _Pt3d(1.0, 0.0, 0.0)

    assert coerce_plane(_RhPlane()) == ((2.0, 4.0, 1.2), (1.0, 0.0, 0.0))

    # Planar Surface duck-type with TryGetPlane
    class _RhSurface(object):
        def TryGetPlane(self):
            return (True, _RhPlane())

    assert coerce_plane(_RhSurface()) == ((2.0, 4.0, 1.2), (1.0, 0.0, 0.0))


# ---------------------------------------------------------------------------
# 2. visutil: compact_mesh_to_mesh3d, polymesh_payload_to_vis_set, checkmesh_sets_to_vis_set
# ---------------------------------------------------------------------------


def test_visutil_polymesh_and_checkmesh_vis_sets():
    for key in ('wall', 'patch', 'symmetry', 'symmetryPlane', 'empty', 'cyclic', 'processor'):
        assert key in PATCH_TYPE_COLORS
    for key in (
        'nonOrthoFaces', 'skewFaces', 'zeroVolumeCells', 'wrongOrientedFaces',
        'concaveCells', 'highAspectRatioCells', 'unusedPoints',
    ):
        assert key in FAILED_SET_COLORS

    assert compact_mesh_to_mesh3d([], []) is None
    m3d = compact_mesh_to_mesh3d(
        [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]],
        [[0, 1, 2, 3]],
    )
    assert isinstance(m3d, Mesh3D)
    assert len(m3d.vertices) == 4
    assert len(m3d.faces) == 1

    # Fan-triangulates pentagons cleanly
    pent = compact_mesh_to_mesh3d(
        [[0, 0, 0], [1, 0, 0], [2, 1, 0], [1, 2, 0], [0, 1, 0]],
        [[0, 1, 2, 3, 4]],
    )
    assert len(pent.faces) == 3

    payload = {
        'patches': [
            {
                'name': 'ground',
                'patch_type': 'wall',
                'vertices': [[0, 0, 0], [2, 0, 0], [2, 2, 0], [0, 2, 0]],
                'faces': [[0, 1, 2, 3]],
            },
            {
                'name': 'inlet',
                'patch_type': 'patch',
                'vertices': [[0, 0, 0], [0, 2, 0], [0, 2, 2], [0, 0, 2]],
                'faces': [[0, 1, 2, 3]],
            },
        ],
        'slice': {
            'edges': [[[0, 0, 1], [2, 0, 1]], [[2, 0, 1], [2, 2, 1]]],
            'vertices': [],
            'faces': [],
        },
        'points': [[1.0, 1.0, 1.0]],
    }
    vs = polymesh_payload_to_vis_set(payload, identifier='MeshVisTest', include_wireframe=True)
    assert vs is not None
    layer_ids = [g.identifier for g in vs.geometry]
    assert 'Patch_ground' in layer_ids
    assert 'Patch_inlet' in layer_ids
    assert 'Slice_Edges' in layer_ids
    assert 'Wireframe' in layer_ids
    assert 'Mesh_Points' in layer_ids

    failed_sets = {
        'nonOrthoFaces': {
            'name': 'nonOrthoFaces',
            'class': 'faceSet',
            'count': 1,
            'vertices': [[0, 0, 0], [1, 0, 0], [1, 1, 0]],
            'faces': [[0, 1, 2]],
        },
        'unusedPoints': {
            'name': 'unusedPoints',
            'class': 'pointSet',
            'count': 2,
            'points': [[0.5, 0.5, 0.5], [1.5, 0.5, 0.5]],
        },
    }
    vs_cm = checkmesh_sets_to_vis_set(failed_sets, identifier='CheckIssues')
    assert vs_cm is not None
    cm_ids = [g.identifier for g in vs_cm.geometry]
    assert cm_ids == ['Failed_nonOrthoFaces', 'Failed_unusedPoints']
    assert checkmesh_sets_to_vis_set({}) is None


# ---------------------------------------------------------------------------
# 3. carbonflyutil: Py3 & IronPython 2.7 parity + schema validation
# ---------------------------------------------------------------------------


def test_carbonflyutil_py3_and_ironpython_parity():
    # Du Bois BSA & CO2 mass-fraction round-trip
    assert pytest.approx(bsa_du_bois(170.0, 70.0), rel=1e-4) == 1.8096
    y_co2 = co2_ppm_to_mass_fraction(400.0)
    assert pytest.approx(co2_mass_fraction_to_ppm(y_co2), rel=1e-6) == 400.0

    # CPython 3 extension path
    face = Face3D([Point3D(0, 0, 0), Point3D(4, 0, 0), Point3D(4, 3, 0), Point3D(0, 3, 0)])
    model = Model('cf_util_test', surfaces=[BoundarySurface('wall_1', face, WallBC())])
    set_carbonfly_model_properties(
        model,
        simulation_mode='transient',
        solver_mode='multicomponent',
        ambient_co2_ppm=420.0,
        ambient_temperature_k=296.15,
        radiation_enabled=False,
        turbulence_model='kOmegaSST',
        end_time=120.0,
        delta_t=0.01,
        write_interval=10.0,
    )
    matched = set_carbonfly_surface_properties(
        model, ['wall_1'], role='wall', emissivity=0.92, convective_h=8.0, ambient_temperature_k=285.15
    )
    assert matched == 1
    md = model.to_dict()
    assert CarbonflyModelProperties.model_validate(md['properties']['carbonfly']).simulation_mode.value == 'transient'
    assert CarbonflySurfaceProperties.model_validate(md['surfaces'][0]['properties']['carbonfly']).convective_h == 8.0

    # Simulated IronPython 2.7 fallback (no .carbonfly attribute on .properties)
    class _FakeProps(object):
        def __init__(self):
            self._raw_extensions = {}

    class _FakeSurf(object):
        def __init__(self, identifier):
            self.identifier = identifier
            self.properties = _FakeProps()

    class _FakeModel(object):
        def __init__(self):
            self.properties = _FakeProps()
            self.surfaces = [_FakeSurf('wall_1')]

    fm = _FakeModel()
    set_carbonfly_model_properties(
        fm,
        simulation_mode='transient',
        solver_mode='multicomponent',
        ambient_co2_ppm=420.0,
        ambient_temperature_k=296.15,
        radiation_enabled=False,
        turbulence_model='kOmegaSST',
        end_time=120.0,
        delta_t=0.01,
        write_interval=10.0,
    )
    set_carbonfly_surface_properties(
        fm, ['wall_1'], role='wall', emissivity=0.92, convective_h=8.0, ambient_temperature_k=285.15
    )
    raw_m = fm.properties._raw_extensions['carbonfly']
    raw_s = fm.surfaces[0].properties._raw_extensions['carbonfly']
    # Must validate against strict Pydantic v2 NoExtraBaseModel schemas!
    val_m = CarbonflyModelProperties.model_validate(raw_m)
    val_s = CarbonflySurfaceProperties.model_validate(raw_s)
    assert val_m.radiation.enabled is False
    assert val_m.radiation.model.value == 'none'
    assert val_s.emissivity == 0.92

    # LOD0 Manikin parity: CPython 3 backend vs pure IronPython 2.7 fallback + default refinement levels
    py3_res = build_lod0_manikin_faces(
        identifier='occ_a', base_point=(1.0, 2.0, 0.0), angle_deg=45.0, use_python3_backend=True
    )
    ipy_res = build_lod0_manikin_faces(
        identifier='occ_a', base_point=(1.0, 2.0, 0.0), angle_deg=45.0, use_python3_backend=False
    )
    assert len(py3_res['faces']) == len(ipy_res['faces']) == 10
    assert len(py3_res['body_faces']) == len(ipy_res['body_faces']) == 9
    assert all(f.refinement_level == (2, 3) for f in py3_res['body_faces'])
    assert all(f.refinement_level == (2, 3) for f in ipy_res['body_faces'])
    assert py3_res['mouth_face'].refinement_level == (4, 5)
    assert ipy_res['mouth_face'].refinement_level == (4, 5)
    custom_ref = build_lod0_manikin_faces(
        identifier='occ_b',
        use_python3_backend=False,
        body_refinement=(1, 2),
        mouth_refinement=(3, 4),
    )
    assert all(f.refinement_level == (1, 2) for f in custom_ref['body_faces'])
    assert custom_ref['mouth_face'].refinement_level == (3, 4)
    assert pytest.approx(py3_res['mouth_area_m2'], rel=1e-6) == ipy_res['mouth_area_m2']
    assert pytest.approx(py3_res['body_surface_area_m2'], rel=1e-6) == ipy_res['body_surface_area_m2']
    assert pytest.approx(py3_res['breathing_velocity_m_s'], rel=1e-6) == ipy_res['breathing_velocity_m_s']
    assert pytest.approx(py3_res['bsa'], rel=1e-6) == ipy_res['bsa']
    assert [f.identifier for f in py3_res['faces']] == [f.identifier for f in ipy_res['faces']]


# ---------------------------------------------------------------------------
# 4. BF_Check_Mesh runtime tests
# ---------------------------------------------------------------------------


def test_bf_check_mesh_component(monkeypatch, tmp_path):
    # Idle state
    ns_idle = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Check_Mesh.py'),
        {
            '_case_dir': str(tmp_path),
            '_max_non_ortho_': 70.0,
            '_max_skew_': 4.0,
            '_all_checks_': False,
            '_write_sets_': True,
            '_parse_log_only_': True,
            '_distro_': 'Ubuntu-24.04',
            '_stage_': True,
            '_run': False,
        },
        monkeypatch,
    )
    assert '[READY / IDLE]' in ns_idle['_report']
    assert ns_idle['passed'] is False

    # Failed checkMesh with failed_sets + mm unit scaling (conv_to_meters=0.001 -> scale=1000)
    recorded = []

    def _fake_cm_cli(cli_args, **kw):
        recorded.append(list(cli_args))
        out_idx = cli_args.index('--output-file') + 1
        out_path = cli_args[out_idx]
        payload = {
            'type': 'CheckMeshResult',
            'quality': {
                'type': 'MeshQualityReport',
                'passed': False,
                'n_cells': 1000,
                'n_faces': 3200,
                'n_points': 1331,
                'max_non_orthogonality': 78.4,
                'avg_non_orthogonality': 15.2,
                'max_skewness': 4.6,
                'max_aspect_ratio': 12.0,
                'min_volume': 1e-4,
                'n_failed_checks': 2,
                'warnings': ['High non-orthogonality'],
                'remediation_hints': ['Refine corner'],
            },
            'recommended_non_ortho_correctors': 2,
            'failed_sets': {
                'nonOrthoFaces': {
                    'name': 'nonOrthoFaces',
                    'class': 'faceSet',
                    'count': 1,
                    'vertices': [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 1.0, 0.0]],
                    'faces': [[0, 1, 2]],
                },
                'unusedPoints': {
                    'name': 'unusedPoints',
                    'class': 'pointSet',
                    'count': 1,
                    'points': [[0.5, 0.5, 0.5]],
                },
            },
        }
        with open(out_path, 'w', encoding='utf-8') as fp:
            json.dump(payload, fp)
        return {'returncode': 0, 'stdout': '{}', 'stderr': '', 'data': {'passed': False}}

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _fake_cm_cli)
    ns_fail = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Check_Mesh.py'),
        {
            '_case_dir': str(tmp_path),
            '_max_non_ortho_': 70.0,
            '_max_skew_': 4.0,
            '_all_checks_': True,
            '_write_sets_': True,
            '_parse_log_only_': True,
            '_distro_': 'Ubuntu-24.04',
            '_stage_': True,
            '_run': True,
        },
        monkeypatch,
        conv_to_meters=0.001,
    )
    assert ns_fail['passed'] is False
    assert ns_fail['quality'].n_cells == 1000
    assert ns_fail['failed_names'] == ['nonOrthoFaces', 'unusedPoints']
    assert len(ns_fail['failed_geo']) == 2
    assert isinstance(ns_fail['failed_geo'][0], Mesh3D)
    # Verify SI meters -> mm scaling (1.0 m -> 1000.0 mm)
    assert pytest.approx(ns_fail['failed_geo'][0].vertices[1].x, rel=1e-6) == 1000.0
    assert isinstance(ns_fail['failed_geo'][1], Point3D)
    assert pytest.approx(ns_fail['failed_geo'][1].x, rel=1e-6) == 500.0
    assert ns_fail['vis_set'] is not None
    assert '--all-geometry' in recorded[0]
    assert '--parse-log-only' in recorded[0]
    assert len(ns_fail['_warnings']) == 1


# ---------------------------------------------------------------------------
# 5. BF_Load_Mesh runtime tests
# ---------------------------------------------------------------------------


def test_bf_load_mesh_component(monkeypatch, tmp_path):
    recorded = []

    def _fake_load_cli(cli_args, **kw):
        recorded.append(list(cli_args))
        out_idx = cli_args.index('--output-file') + 1
        out_path = cli_args[out_idx]
        payload = {
            'type': 'PolyMeshData',
            'polymesh_dir': str(tmp_path / 'constant' / 'polyMesh'),
            'unit_scale': 1.0,
            'n_points': 8,
            'n_faces': 6,
            'n_internal_faces': 0,
            'n_cells': 1,
            'patches': [
                {
                    'name': 'ground',
                    'patch_type': 'wall',
                    'vertices': [[0, 0, 0], [2, 0, 0], [2, 2, 0], [0, 2, 0]],
                    'faces': [[0, 1, 2, 3]],
                },
                {
                    'name': 'inlet',
                    'patch_type': 'patch',
                    'vertices': [[0, 0, 0], [0, 2, 0], [0, 2, 2], [0, 0, 2]],
                    'faces': [[0, 1, 2, 3]],
                },
            ],
            'inner_mesh': None,
            'slice': {
                'edges': [[[0, 0, 1], [2, 0, 1]], [[2, 0, 1], [2, 2, 1]]],
                'vertices': [],
                'faces': [],
            },
            'points_mode': 'cell_centers',
            'points': [[1.0, 1.0, 1.0]],
        }
        with open(out_path, 'w', encoding='utf-8') as fp:
            json.dump(payload, fp)
        return {'returncode': 0, 'stdout': '{}', 'stderr': '', 'data': {}}

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _fake_load_cli)
    cp = CuttingPlane('mid', Point3D(1.0, 1.0, 1.0), Vector3D(0.0, 0.0, 1.0))
    ns = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Load_Mesh.py'),
        {
            '_case_dir': str(tmp_path),
            'patches_': ['ground', 'inlet'],
            'exclude_patches_': ['sky'],
            'slice_plane_': cp,
            '_inner_mesh_': False,
            '_points_mode_': 'cell_centers',
            '_max_elements_': 25000,
            '_time_': None,
            '_load': True,
        },
        monkeypatch,
    )
    assert ns['patch_names'] == ['ground', 'inlet']
    assert len(ns['meshes']) == 2
    assert all(isinstance(m, Mesh3D) for m in ns['meshes'])
    assert len(ns['slice_geo']) == 2
    assert all(isinstance(s, LineSegment3D) for s in ns['slice_geo'])
    assert len(ns['points']) == 1
    assert ns['points'][0] == Point3D(1.0, 1.0, 1.0)
    assert ns['vis_set'] is not None
    assert '--patches' in recorded[0]
    assert '--exclude-patches' in recorded[0]
    assert '--slice-origin' in recorded[0]
    assert '--slice-normal' in recorded[0]
    assert '[OK]' in ns['_report']


# ---------------------------------------------------------------------------
# 6. BF_Carbonfly_Manikin, BF_Carbonfly_Properties, BF_Run_Carbonfly, BF_Carbonfly_IAQ_Comfort
# ---------------------------------------------------------------------------


def test_bf_carbonfly_manikin_and_properties_and_run(monkeypatch, tmp_path):
    # 1. BF_Carbonfly_Manikin
    ns_man = _exec_gh(
        os.path.join('butterfly', 'src', 'BF_Carbonfly_Manikin.py'),
        {
            '_base_pt_': (1.0, 1.5, 0.0),
            '_name_': 'student_1',
            '_width_': 0.4,
            '_height_': 1.7,
            '_stv_height_': 0.17,
            '_activity_': 'light',
            '_breath_rate_': 7.2,
            '_mouth_scale_': 4.0,
            '_angle_': 90.0,
            '_body_temp_c_': 34.0,
            '_exhale_temp_c_': 36.0,
            '_exhale_co2_': 38000.0,
            '_transient_': True,
            '_breath_bpm_': 16.0,
            '_weight_kg_': 70.0,
        },
        monkeypatch,
    )
    assert len(ns_man['faces']) == 10
    assert len(ns_man['body_faces']) == 9
    assert all(f.refinement_level == (2, 3) for f in ns_man['body_faces'])
    assert isinstance(ns_man['mouth_face'], BoundarySurface)
    assert ns_man['mouth_face'].refinement_level == (4, 5)
    assert isinstance(ns_man['mouth_face'].boundary_condition, HumanRespirationBC)
    assert ns_man['mouth_face'].boundary_condition.transient_sinusoidal is True
    assert ns_man['bsa'] == pytest.approx(1.8096, rel=1e-3)
    assert ns_man['breathing_u'] > 0.0
    assert ns_man['vis_set'] is not None

    # 2. BF_Carbonfly_Properties (immutability + steady & transient defaults)
    base_model = Model('classroom', surfaces=ns_man['faces'])
    ns_prop_s = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Carbonfly_Properties.py'),
        {
            '_model': base_model,
            '_sim_mode_': 'steady',
            '_solver_mode_': 'multicomponent',
            '_amb_co2_ppm_': 420.0,
            '_amb_temp_c_': 22.0,
            '_radiation_': True,
            '_turbulence_': 'RNGkEpsilon',
            '_mass_frac_': True,
            '_native_bcs_': True,
            '_end_time_': None,
            '_delta_t_': None,
            '_write_int_': None,
        },
        monkeypatch,
    )
    cf_m = ns_prop_s['model']
    assert cf_m is not base_model
    assert cf_m.study_type == 'indoor'
    cf_dict = cf_m.to_dict()['properties']['carbonfly']
    assert cf_dict['simulation_mode'] == 'steady'
    assert cf_dict['end_time'] == 1000.0
    assert cf_dict['delta_t'] == 1.0
    assert cf_dict['write_interval'] == 100.0
    assert cf_dict['ambient_co2_ppm'] == 420.0

    ns_prop_t = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Carbonfly_Properties.py'),
        {
            '_model': base_model,
            '_sim_mode_': 'transient',
            '_solver_mode_': 'passive_scalar',
            '_amb_co2_ppm_': 400.0,
            '_amb_temp_c_': 21.0,
            '_radiation_': False,
            '_turbulence_': 'kOmegaSST',
            '_mass_frac_': False,
            '_native_bcs_': True,
            '_end_time_': None,
            '_delta_t_': None,
            '_write_int_': None,
        },
        monkeypatch,
    )
    cf_t_dict = ns_prop_t['model'].to_dict()['properties']['carbonfly']
    assert cf_t_dict['simulation_mode'] == 'transient'
    assert cf_t_dict['end_time'] == 120.0
    assert cf_t_dict['delta_t'] == 0.01
    assert cf_t_dict['write_interval'] == 10.0
    assert cf_t_dict['radiation']['enabled'] is False

    # 3. BF_Run_Carbonfly (write + run)
    recorded_cf = []

    def _fake_cf_cli(cli_args, **kw):
        recorded_cf.append(list(cli_args))
        if cli_args[:2] == ['carbonfly', 'write']:
            return {
                'returncode': 0,
                'stdout': '{}',
                'stderr': '',
                'data': {'case_dir': str(tmp_path), 'solver_mode': 'multicomponent', 'simulation_mode': 'steady'},
            }
        return {
            'returncode': 0,
            'stdout': '{}',
            'stderr': '',
            'data': {'ok': True, 'final_residuals': {'U': 5e-5, 'CO2': 1e-6}},
        }

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _fake_cf_cli)
    ns_run = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_Carbonfly.py'),
        {
            '_model': cf_m,
            '_folder_': str(tmp_path),
            '_distro_': 'Ubuntu-24.04',
            '_run_mesh_': True,
            '_stage_': True,
            '_write': True,
            'run_': True,
        },
        monkeypatch,
    )
    assert ns_run['ok'] is True
    assert ns_run['case_dir'] == str(tmp_path)
    assert json.loads(ns_run['residuals_json']) == {'U': 5e-5, 'CO2': 1e-6}
    assert [c[:2] for c in recorded_cf] == [['carbonfly', 'write'], ['carbonfly', 'run']]
    assert '--numerics' not in recorded_cf[0]
    assert '--manikin-mesh' not in recorded_cf[0]
    assert '--mesh' in recorded_cf[1]
    _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Run_Carbonfly.py'),
        {
            '_model': cf_m, '_folder_': str(tmp_path), '_distro_': 'Ubuntu-24.04',
            '_run_mesh_': True, '_stage_': True, '_write': True, 'run_': False,
            '_numerics_': ' steady-staged ', '_manikin_mesh_': ' Fine ',
        },
        monkeypatch,
    )
    assert len(recorded_cf) == 3
    assert recorded_cf[-1][-4:] == ['--numerics', 'steady-staged', '--manikin-mesh', 'fine']

    def checked_report(profile, audit):
        def checked_cli(args, **kw):
            response = _fake_cf_cli(args, **kw)
            if args[1] == 'run':
                response['data'].update(audit)
            return response

        monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', checked_cli)
        return _exec_gh(
            os.path.join('bf_foam', 'src', 'BF_Run_Carbonfly.py'),
            {
                '_model': cf_m, '_folder_': str(tmp_path), '_distro_': 'Ubuntu-24.04',
                '_run_mesh_': True, '_stage_': True, '_write': True, 'run_': True,
                '_numerics_': profile,
            },
            monkeypatch,
        )['_report']

    report = checked_report('steady-excess', {'steady_convergence': {
        'ok': True, 'converged_in': 1493, 'initial': {'p_rgh': 9.943805e-6, 'CO2Excess': 9e-12},
        'co2_l1_defect_over_supply': 6.67e-8,
    }})
    assert 'Iteration 1493 passed 1e-5' in report and 'p_rgh = 9.943805e-06' in report
    assert 'CO2 physical L1 defect / supply = 6.67e-08' in report
    report = checked_report('transient-robust', {'transient_convergence': {
        'ok': True, 'passed': 2, 'steps': 2,
        'worst': {'time': 0.005, 'field': 'Uy', 'initial': 4e-6},
    }})
    assert '2/2 time steps passed 1e-5' in report and 'Uy = 4e-06 at 0.005 s' in report
    report = checked_report('transient-v13', {'transient_convergence': {
        'ok': False, 'passed': 1, 'steps': 2,
        'worst': {'time': 0.005, 'field': 'p_rgh', 'initial': 1.4e-5},
    }})
    assert '1 of 2 steps passed 1e-5' in report


def test_bf_carbonfly_iaq_comfort_direct_and_cli_bridge(monkeypatch):
    y_low = co2_ppm_to_mass_fraction(700.0)
    y_high = co2_ppm_to_mass_fraction(1800.0)
    pr = ProbeResult(
        identifier='breath_zone',
        points=[Point3D(1, 1, 1.2), Point3D(2, 1, 1.2), Point3D(9, 9, 9)],
        fields={
            'CO2': [y_low, y_high, float('nan')],
            'T': [296.15, 298.15, float('nan')],
            'U': [[0.15, 0.0, 0.0], [0.25, 0.0, 0.0], [float('nan'), float('nan'), float('nan')]],
        },
    )

    # 1. Direct CPython 3 path (awake, EN standard)
    ns_direct = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Carbonfly_IAQ_Comfort.py'),
        {
            '_probe_result': pr,
            '_iaq_std_': 'EN',
            '_outdoor_co2_': 400.0,
            '_mass_frac_': True,
            '_mrt_c_': None,
            '_rh_': 50.0,
            '_met_': 1.2,
            '_clo_': 0.5,
            '_position_': 'sitting',
            '_quilt_cm_': None,
        },
        monkeypatch,
    )
    assert len(ns_direct['co2_ppm']) == 3
    assert ns_direct['co2_ppm'][0] == pytest.approx(700.0, rel=1e-4)
    assert ns_direct['co2_ppm'][1] == pytest.approx(1800.0, rel=1e-4)
    assert ns_direct['co2_ppm'][2] is None
    assert ns_direct['iaq_categories'] == ['Category I', 'Category IV', None]
    assert ns_direct['iaq_codes'] == [1, 4, None]
    fracs = json.loads(ns_direct['iaq_fractions'])
    assert fracs['Category I'] == 50.0
    assert fracs['Category IV'] == 50.0
    assert ns_direct['set_c'][2] is None
    assert isinstance(ns_direct['set_c'][0], float)
    assert isinstance(ns_direct['t_skin_c'][0], float)
    assert isinstance(ns_direct['t_core_c'][0], float)
    assert isinstance(ns_direct['pmv_gagge'][0], float)

    # 1b. Direct CPython 3 path with GH list-access _mrt_c_ and _rh_ (empty, 1-element, per-point)
    ns_list = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Carbonfly_IAQ_Comfort.py'),
        {
            '_probe_result': pr,
            '_iaq_std_': 'EN',
            '_outdoor_co2_': 400.0,
            '_mass_frac_': True,
            '_mrt_c_': [23.0, 26.0, 24.0],
            '_rh_': [45.0],
            '_met_': 1.2,
            '_clo_': 0.5,
            '_position_': 'sitting',
            '_quilt_cm_': None,
        },
        monkeypatch,
    )
    assert ns_list['iaq_codes'] == [1, 4, None]
    assert isinstance(ns_list['set_c'][0], float)
    assert ns_list['set_c'][2] is None

    # 2. Sleeping mode (Yan 2022) + UBA standard
    ns_sleep = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Carbonfly_IAQ_Comfort.py'),
        {
            '_probe_result': pr,
            '_iaq_std_': 'UBA',
            '_outdoor_co2_': 400.0,
            '_mass_frac_': True,
            '_mrt_c_': 22.0,
            '_rh_': [],
            '_met_': 1.0,
            '_clo_': 0.5,
            '_position_': 'sleeping',
            '_quilt_cm_': 2.0,
        },
        monkeypatch,
    )
    assert ns_sleep['iaq_categories'][0] == 'Hygienically safe'
    assert ns_sleep['iaq_categories'][1] == 'Hygienically conspicuous'
    assert ns_sleep['iaq_codes'] == [1, 2, None]
    assert ns_sleep['pmv_gagge'] == [None, None, None]
    assert isinstance(ns_sleep['set_c'][0], float)

    # 3. IronPython 2.7 single-shot batch CLI bridge path (_force_cli_bridge=True)
    recorded_cli = []

    def _fake_eval_probe_cli(cli_args, **kw):
        recorded_cli.append(list(cli_args))
        out_idx = cli_args.index('--output-file') + 1
        payload = {
            'iaq': {
                'co2_ppm_values': [700.0, 1800.0, None],
                'category_codes': [1, 4, None],
                'category_labels': ['Category I', 'Category IV', None],
                'category_fractions': {'Category I': 50.0, 'Category IV': 50.0},
                'mean_ppm': 1250.0,
                'p95_ppm': 1745.0,
                'max_ppm': 1800.0,
                'n_valid': 2,
            },
            'comfort': {
                'mode': 'awake',
                'set_c': [24.1, 25.3, None],
                't_skin_c': [33.4, 33.7, None],
                't_core_c': [36.8, 36.9, None],
                'pmv_gagge': [0.1, 0.4, None],
                'n_valid': 2,
                'summary': {'mean_set_c': 24.7, 'mean_t_skin_c': 33.55, 'mean_t_core_c': 36.85},
            },
        }
        with open(cli_args[out_idx], 'w', encoding='utf-8') as fp:
            json.dump(payload, fp)
        return {'returncode': 0, 'stdout': '{}', 'stderr': '', 'data': payload}

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _fake_eval_probe_cli)
    ns_bridge = _exec_gh(
        os.path.join('bf_foam', 'src', 'BF_Carbonfly_IAQ_Comfort.py'),
        {
            '_probe_result': pr,
            '_iaq_std_': 'EN',
            '_outdoor_co2_': 400.0,
            '_mass_frac_': True,
            '_mrt_c_': [23.0, 25.0, 24.0],
            '_rh_': [50.0],
            '_met_': 1.2,
            '_clo_': 0.5,
            '_position_': 'sitting',
            '_quilt_cm_': None,
            '_force_cli_bridge': True,
        },
        monkeypatch,
    )
    assert ns_bridge['iaq_categories'] == ['Category I', 'Category IV', None]
    assert ns_bridge['iaq_codes'] == [1, 4, None]
    assert ns_bridge['set_c'] == [24.1, 25.3, None]
    assert ns_bridge['t_skin_c'] == [33.4, 33.7, None]
    assert ns_bridge['t_core_c'] == [36.8, 36.9, None]
    assert ns_bridge['pmv_gagge'] == [0.1, 0.4, None]
    assert len(recorded_cli) == 1
    assert recorded_cli[0][:2] == ['carbonfly', 'evaluate-probe']
    assert '--standard' in recorded_cli[0]
    assert '--outdoor-co2' in recorded_cli[0]
    assert '--output-file' in recorded_cli[0]
    # List _mrt_c_ passed via JSON file path (avoiding 32 KB Windows CLI limit)
    mrt_arg = recorded_cli[0][recorded_cli[0].index('--mrt') + 1]
    assert os.path.isfile(mrt_arg)
    with open(mrt_arg, 'r', encoding='utf-8') as mfp:
        assert json.load(mfp) == [23.0, 25.0, 24.0]


# ---------------------------------------------------------------------------
# 7. BF_HVAC_Inlet fan_supply / fan_return backward-compatible upgrade
# ---------------------------------------------------------------------------


def test_bf_hvac_inlet_fan_roles(monkeypatch):
    base = {
        '_velocity_': (1.0, 0.0, 0.0),
        'flow_rate_': 0.25,
        'area_': 0.1,
        '_supply_temp_c_': 22.0,
        '_turb_intensity_': 0.08,
        '_mixing_length_': 0.05,
        '_humidity_': None,
        '_gauge_pressure_': 0.0,
        'co2_ppm_': None,
        'pair_patch_': 'fan_inlet',
        'delta_temp_c_': -6.0,
    }
    ns_fs = _exec_gh(
        os.path.join('butterfly', 'src', 'BF_HVAC_Inlet.py'),
        dict(base, _role_='fan_supply'),
        monkeypatch,
    )
    assert isinstance(ns_fs['bc'], RecirculationBC)
    assert ns_fs['bc'].role == 'supply'
    assert ns_fs['bc'].delta_temp_k == 0.0
    assert ns_fs['bc'].pair_patch == 'fan_inlet'

    ns_fr = _exec_gh(
        os.path.join('butterfly', 'src', 'BF_HVAC_Inlet.py'),
        dict(base, _role_='fan_return', pair_patch_='fan_outlet'),
        monkeypatch,
    )
    assert isinstance(ns_fr['bc'], RecirculationBC)
    assert ns_fr['bc'].role == 'return'
    assert ns_fr['bc'].delta_temp_k == 0.0
    assert ns_fr['bc'].pair_patch == 'fan_outlet'
