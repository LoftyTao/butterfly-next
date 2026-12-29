# coding=utf-8
"""Display-only reconstruction of continuous face fields and arrow spacing."""
from __future__ import absolute_import, division

import math

from ladybug_geometry.geometry3d.mesh import Mesh3D


def color_mode(value):
    """Use raw cells, shared corners, exact centres or a filtered preview."""
    if value is None:
        return 0
    try:
        number = float(value)
    except (ValueError, TypeError):
        number = -1
    if number not in (0, 1, 2, 3):
        raise ValueError('color_mode_ expects 0 (cells), 1 (continuous), '
                         '2 (centres) or 3 (smooth neighbours).')
    return int(number)


def _filter_faces(values, centers, pairs):
    """Four half-steps of weighted neighbour averaging, for display only.

    On a regular square lattice this has a standard deviation of one grid
    spacing along each axis. A missing neighbour contributes no weight.
    The convex update cannot introduce new extrema.
    """
    graph = [[] for v in values]
    for a, b in pairs:
        w = 1. / max(centers[a].distance_to_point(centers[b]) ** 2, 1.e-24)
        graph[a].append((b, w))
        graph[b].append((a, w))
    rows = []
    for i, links in enumerate(graph):
        if links:
            denom = sum(w for _, w in links)
            rows.append((i, [(j, w / denom) for j, w in links]))
    for _ in range(4):
        updated = list(values)
        for i, links in rows:
            updated[i] = 0.5 * (values[i] + sum(w * values[j] for j, w in links))
        values = updated
    return values


def continuous_mesh(mesh, values, keep_centers=False, smooth=False):
    """Reconstruct corner values using only an edge-connected fan of valid faces.

    The caller has removed invalid faces. Merely touching the other side of a
    masked opening at a vertex must never cause the two values to mix. Keep
    unwelded seams, non-manifold edges and folds separate. Weighting by inverse
    distance also works on graded grids without overshooting the data range.
    """
    if keep_centers and smooth:
        raise ValueError('Preserving centres and filtering are separate display modes.')
    parents, corners, edges, pairs = [], [], {}, []
    for fi, face in enumerate(mesh.faces):
        ids = tuple(range(len(parents), len(parents) + len(face)))
        parents.extend(ids)
        corners.append(ids)
        for j, b in enumerate(face):
            a = face[j - 1]
            key = (a, b) if a < b else (b, a)
            edge = (fi, ids[j - 1], ids[j]) if a < b else (fi, ids[j], ids[j - 1])
            edges.setdefault(key, []).append(edge)

    def root(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    normals = mesh.face_normals
    for uses in edges.values():
        if len(uses) == 2:
            (a, a0, a1), (b, b0, b1) = uses
            if normals[a].dot(normals[b]) >= 0.999:
                parents[root(b0)] = root(a0)
                parents[root(b1)] = root(a1)
                if smooth:
                    pairs.append((a, b))
    del edges
    if smooth:
        values = _filter_faces(values, mesh.face_centroids, pairs)

    index, vertices, faces, sums, weights = {}, [], [], [], []
    for face, ids, center, val in zip(mesh.faces, corners, mesh.face_centroids, values):
        new = []
        for v, corner in zip(face, ids):
            pt = mesh.vertices[v]
            key = root(corner)
            if key not in index:
                index[key] = len(vertices)
                vertices.append(pt)
                weights.append(0.0)
                sums.append(0.0)
            k = index[key]
            w = 1.0 / max(pt.distance_to_point(center), 1.e-12)
            sums[k] += w * val
            weights[k] += w
            new.append(k)
        faces.append(tuple(new))
    samples = [total / w for total, w in zip(sums, weights)]
    if keep_centers:
        fans = []
        for face, center, val in zip(faces, mesh.face_centroids, values):
            k = len(vertices)
            vertices.append(center)
            samples.append(val)
            fans.extend((face[j - 1], v, k) for j, v in enumerate(face))
        faces = fans
    if len(faces) == len(vertices):
        # Ladybug resolves equal counts to per-face colours first. Split a
        # corner with the same value to make the vertex binding unambiguous.
        first = faces[0][0]
        faces[0] = (len(vertices),) + faces[0][1:]
        vertices.append(vertices[first])
        samples.append(samples[first])
    return Mesh3D(vertices, faces), samples


def spaced_vectors(points, vectors, colors, spacing):
    """Filter only the arrow glyphs, in model metres, independently of the raster."""
    from .resultutil import _finite

    distance = 0.0 if spacing is None else float(spacing)
    if not _finite(distance) or distance < 0:
        raise ValueError('vector_spacing_ must be finite and non-negative.')
    bins = {}
    if distance:
        # Most sections are horizontal planes or upright cuts. Skip lookups
        # outside a constant axis and test the current bucket first.
        offsets = (0, -1, 1)
        axes = [offsets] * 3
        if isinstance(points, (list, tuple)) and points:
            for i, name in enumerate(('x', 'y', 'z')):
                origin = getattr(points[0], name)
                if all(getattr(p, name) == origin for p in points):
                    axes[i] = (0,)
        nearby = [(x, y, z) for x in axes[0] for y in axes[1] for z in axes[2]]
        threshold = distance * (1 - 1.e-7)
    for point, vec, color in zip(points, vectors, colors):
        if vec is None or vec.magnitude == 0:
            continue
        if distance:
            i, j, k = [int(math.floor(x / distance)) for x in (point.x, point.y, point.z)]
            if any(point.distance_to_point(p) < threshold for a, b, c in nearby
                   for p in bins.get((i + a, j + b, k + c), ())):
                continue
            bins.setdefault((i, j, k), []).append(point)
        yield point, vec, color
