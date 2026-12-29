"""Sampling density is independent from the geometry, solver grid and field values."""
import json
import math

import pytest
from ladybug_geometry.geometry3d import Mesh3D, Point3D

from butterfly.probe import ProbeCloud, subdivide_probe_mesh


def sample_mesh():
    # An inclined quad and triangle with a shared vertical edge.
    return Mesh3D([Point3D(x, y, x * .5) for x, y in [(0,0),(1,0),(1,1),(0,1),(2,0)]],
                  [(0,1,2,3), (1,4,2)])


@pytest.mark.parametrize('n', [1, 2, 3, 5])
def test_uniform_subdivision_has_no_cracks_and_conserves_area(n):
    mesh = sample_mesh()
    study = ProbeCloud.from_mesh3d('plane', mesh, subdivide=n, interpolation_scheme='cell')
    new = study.mesh
    assert len(new.faces) == 2 * n ** 2 == len(study.points)
    assert sum(len(f) == 3 for f in new.faces) == n ** 2
    assert len(new.vertices) == (n+1)**2 + (n+1)*n//2
    assert len(new.naked_edges) == 5*n
    assert new.area == pytest.approx(mesh.area)
    assert all(v.dot(mesh.face_normals[0]) > .99999 for v in new.face_normals)
    assert len(mesh.faces) == 2 and len(mesh.vertices) == 5
    assert (new is mesh) == (n == 1)
    assert study.interpolation_scheme == 'cell'
    archive = json.loads(json.dumps(study.to_dict()))
    assert ProbeCloud.from_dict(archive).mesh == new
    if n % 2:
        assert new.face_centroids[n*n//2].distance_to_point(mesh.face_centroids[0]) < 1.e-10


def test_vertex_sampling_keeps_unwelded_sides_and_does_not_invent_a_cell():
    pts = [(0,0),(1,0),(1,1),(0,1),(1,0),(2,0),(2,1),(1,1)]
    mesh = Mesh3D([Point3D(x,y,1) for x,y in pts], [(0,1,2,3),(4,5,6,7)])
    study = ProbeCloud.from_mesh3d('points', mesh, use_face_centroids=False, offset=.2,
                                   subdivide=2)
    assert len(study.points) == 18
    assert len(study.mesh.faces) == 8
    assert all(p.z == 1.2 for p in study.points)
    assert len(study.mesh.naked_edges) == 16


@pytest.mark.parametrize('bad', [0, -1, 1.25, True, 'bad', math.nan])
def test_only_positive_integral_counts_are_allowed(bad):
    with pytest.raises((ValueError, TypeError)):
        subdivide_probe_mesh(sample_mesh(), bad)
