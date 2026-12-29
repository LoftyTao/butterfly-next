"""General-purpose block, profile, solver and integrated force regression tests."""
import json
import math

import pytest
from ladybug_geometry.geometry3d import Mesh3D, Point3D, Vector3D

from butterfly.boundarycondition import VelocityInletBC, VelocityProfile, WallBC, PressureOutletBC
from butterfly.extrusion import ExtrudedLayout
from butterfly.forces import ForceCoefficients, read_coefficients, shedding_frequency
from butterfly.mesh import MeshSettings
from butterfly.model import Model
from butterfly.solver import incompressible_settings
from butterfly_schema.model import Model as Schema
from butterfly_openfoam.writer import write_openfoam_case
from butterfly_openfoam.meshing import build_block_mesh_dict
from butterfly_grasshopper.extrudeutil import EdgeBoundary, EdgeGrading, extrude, profile_inlet


def blocks(bend=False, flip=False):
    pts = [Point3D(x, 0, z) for z in (0, 1) for x in (0, 1, 3)]
    # Test a different plane from the XY channel examples.
    mesh = Mesh3D(pts, [(0, 1, 4, 3), (1, 2, 5, 4)])
    inlet = profile_inlet(VelocityInletBC((2, 0, 0)), (0, 0, 1), [0, 1, 0], [0, .5, 1], 0)
    crest = (pts[4], pts[5], Point3D(2, 0, 1.2)) if bend else (pts[4], pts[5])
    groups = [EdgeBoundary([(pts[0], pts[3])], 'feed', inlet),
              EdgeBoundary([(pts[2], pts[5])], 'drain', PressureOutletBC()),
              EdgeBoundary([(pts[0], pts[1]), (pts[1], pts[2]), (pts[3], pts[4]), crest],
                           'shell', WallBC())]
    divisions = [EdgeGrading([(pts[3], pts[0]) if flip else (pts[0], pts[3])], 7, 2)]
    return mesh, groups, divisions


@pytest.mark.parametrize('flip', [False, True])
def test_shared_grading_direction_and_watertight_roundtrip(tmp_path, flip):
    settings, faces = extrude(*blocks(True, flip), depth=.04, cell_size=.5, tolerance=None)
    layout = settings.extrusion
    assert layout.cell_count == 7 * (2 + 5)  # the curved edge is longer than its 2 m chord
    assert all(v == (7, .5 if flip else 2.) for _, u, v in layout.blocks)
    force = ForceCoefficients('shell', (2, 0, 0), 1, .04, lift=(0, 0, 1))
    ss = incompressible_settings(.001, 4., .01, .2, 7, force)
    model = Model('flume', faces, study_type='indoor', solver_settings=ss, mesh_settings=settings)
    data = json.loads(json.dumps(model.to_dict()))
    Schema.model_validate(data)
    other = Model.from_dict(data)
    assert other.check_watertightness()['is_watertight']
    assert json.loads(json.dumps(other.to_dict()['mesh_settings'])) == data['mesh_settings']
    assert not other.check_cfd_readiness()[0]
    write_openfoam_case(other, tmp_path)
    system = tmp_path / 'system'
    bm = (system / 'blockMeshDict').read_text()
    assert bm.count('arc ') == 2 and bm.count('hex ') == 2
    assert 'frontAndBack { type empty' in bm
    control = (system / 'controlDict').read_text()
    assert 'forceCoeffs' in control and '(shell)' in control
    assert 'probes' not in control and 'probeLocations' not in control
    assert 'backward' in (system / 'fvSchemes').read_text()
    assert 'nOuterCorrectors' in (system / 'fvSolution').read_text()
    u = (tmp_path / '0/U').read_text()
    assert 'fixedProfile' in u and 'profile table' in u
    assert '0.5 (2 0 0)' in u
    other.mesh_settings.scale(2)
    assert other.mesh_settings.extrusion.depth == pytest.approx(.08)
    assert other.mesh_settings.extrusion.cell_count == layout.cell_count
    assert model.mesh_settings.extrusion.depth == .04


def test_layout_conflicts_and_missing_boundaries():
    mesh, groups, seeds = blocks()
    with pytest.raises(ValueError, match='exterior edge'):
        extrude(mesh, groups[:-1], seeds, .04, .5, None)
    with pytest.raises(ValueError, match='Merge edges'):
        extrude(mesh, groups + [groups[0]], seeds, .04, .5, None)
    with pytest.raises(ValueError, match='Conflicting'):
        opposite = EdgeGrading([(mesh.vertices[2], mesh.vertices[5])], 8, 1)
        extrude(mesh, groups, seeds + [opposite], .04, .5, None)
    with pytest.raises(ValueError, match='whole'):
        EdgeGrading([(mesh.vertices[0], mesh.vertices[1])], 2.5, 1)
    settings, _ = extrude(mesh, groups, seeds, .04, .5, None)
    with pytest.raises(ValueError):
        settings.backend = 'snappyHexMesh'
    with pytest.raises(ValueError):
        MeshSettings(extrusion=settings.extrusion)
    with pytest.raises(ValueError, match='face identifiers'):
        build_block_mesh_dict(Model('no_patches', mesh_settings=settings))
    with pytest.raises(ValueError):
        ExtrudedLayout(Mesh3D(mesh.vertices, [(0, 1, 4)]), .04, .5, [])


def test_profiles_and_legacy_round_trip():
    base = VelocityInletBC((3, 0, 0), co2_ppm=480)
    profiled = profile_inlet(base, Vector3D(0, 0, 3), [1, .5], [], .2)
    assert 'profile' not in base.to_dict()
    assert profiled.duplicate().to_dict() == profiled.to_dict()
    assert profiled.profile.direction == Vector3D(0, 0, 1)
    assert profiled.co2_ppm == base.co2_ppm
    for direction, factors, positions in [
            ((0, 0, 0), [1], None), ((1, 0, 0), [1, 2], [0, 0]),
            ((1, 0, 0), [1, 2], [1]), ((1, 0, 0), [float('nan')], None)]:
        with pytest.raises(ValueError):
            VelocityProfile(direction, factors, positions)
    with pytest.raises(ValueError, match='perpendicular'):
        ForceCoefficients(['roof'], (0, 1, 0), 2, .5)
    with pytest.raises(ValueError, match='whole'):
        incompressible_settings(.001, 1, .03, .5)
    with pytest.raises(ValueError):
        incompressible_settings(.001, 1, .02, .5, keep=-1)


def test_force_reader_uses_named_columns_and_developed_time_window(tmp_path):
    history = tmp_path / 'forceCoeffs.dat'
    rows = ['# lRef : 0.2', '# magUInf : 2', '# Time Cl Cm Cd', '0 -15 0 22']
    for i in range(1, 1101):
        t = i / 100.0
        rows.append(f'{t} {3 + math.sin(4 * math.pi * t)} 0 1.7')
    history.write_text('\n'.join(rows))
    t, cd, cl, headers = read_coefficients(str(history), 2, 10)
    assert read_coefficients(history.read_text(), 2, 10) == (t, cd, cl, headers)
    from butterfly_grasshopper.workflowutil import force_values
    assert force_values(history.read_text(), 2, 10) == (t, cd, cl, headers)
    assert t[0] == 2 and t[-1] == 10 and max(cd) == 1.7
    frequency, st, cycles = shedding_frequency(t, cl, headers['lRef'], headers['magUInf'])
    assert cycles >= 14 and frequency == pytest.approx(2) and st == pytest.approx(.2)
    assert shedding_frequency(t, cd, .2, 2) == (None, None, 0)
    with pytest.raises(ValueError):
        read_coefficients(str(history), 20)
    history.write_text('# Time Cd Cl\n1 2 .3\n1 3 .4')
    with pytest.raises(ValueError, match='increasing'):
        read_coefficients(str(history))


def test_double_precision_rhino_block_vertices_are_retained(monkeypatch):
    import sys
    from types import ModuleType, SimpleNamespace

    source, groups, seeds = blocks()
    low = Mesh3D([Point3D(p.x+1.e-5, p.y, p.z) for p in source.vertices], source.faces)
    item = SimpleNamespace(Vertices=SimpleNamespace(
        UseDoublePrecisionVertices=True, ToPoint3dArray=lambda: source.vertices))
    adapter = ModuleType('ladybug_rhino.togeometry')
    adapter.to_mesh3d = lambda mesh: low
    monkeypatch.setitem(sys.modules, 'ladybug_rhino', ModuleType('ladybug_rhino'))
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.togeometry', adapter)
    settings, _ = extrude(item, groups, seeds, .04, .5, 1.e-8)
    assert settings.extrusion.mesh.vertices == source.vertices


@pytest.mark.wsl_live
def test_tabulated_profile_and_curved_roof_in_a_different_plane(tmp_path):
    from butterfly_openfoam.wsl import detect_environment, WSLConfig
    from butterfly_openfoam.workflow import solve_model, sample_series
    from butterfly.probe import ProbeCloud
    cfg = WSLConfig()
    env = detect_environment(cfg)
    if not (env.wsl_available and env.openfoam_available and env.openfoam_version == '13'):
        pytest.skip('Foundation 13 unavailable')
    mesh, faces = extrude(*blocks(bend=True, flip=True), depth=.04, cell_size=.12, tolerance=None)
    forces = ForceCoefficients('shell', (2, 0, 0), 1., .04, lift=(0,0,1))
    settings = incompressible_settings(.02, .1, .005, .02, 3, forces)
    model = Model('duct', faces, study_type='indoor', mesh_settings=mesh, solver_settings=settings)
    case = tmp_path/'duct'
    report = solve_model(case, model.to_dict(), config=cfg)
    assert report['mesh']['passed'] and report['mesh']['n_cells'] == 189
    assert report['times'] == ['0.06', '0.08', '0.1']
    cloud = ProbeCloud('line', [(.15,-.02,z) for z in (.1,.25,.5,.75,.9,5.)],
                       fields=('U','p','omegaY'))
    result = sample_series(tmp_path/'sample', dict(case_dir=str(case), probe_cloud=cloud.to_dict()),
                           config=cfg)
    assert [f['valid'] for f in result['frames']] == [5, 5, 5]
    assert read_coefficients(next(case.rglob('forceCoeffs.dat')))[3] == {'lRef':1.,'magUInf':2.}
