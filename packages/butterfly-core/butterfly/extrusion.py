# coding: utf-8
"""Conformal one-cell extrusion of a planar quad mesh with named boundary edges."""
from __future__ import division

import math
from collections import OrderedDict
from copy import deepcopy

from ladybug_geometry.geometry3d.arc import Arc3D
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.mesh import Mesh3D

from .boundarycondition import EmptyBC
from .geometry import coerce_point3d
from .surface import BoundarySurface
from .typing import float_in_range, float_strictly_positive, int_in_range, valid_identifier


def _index(value, limit):
    i = int_in_range(value, 0, limit - 1, 'edge index')
    if i != value:
        raise ValueError('Expected an integer edge index.')
    return i


def _edge(a, b):
    return (a, b) if a < b else (b, a)


def _reverse(rule):
    return (rule[0], 1.0 / rule[1])


class ExtrudedLayout(object):
    """Quad blocks in any plane, extruded along their common face normal.

    Each edge specification uses start/end vertex indices and optional patch,
    through point (circular arc), n_cells and end/start ratio. Opposite edges
    share a grading in the same physical direction. Cell size is a fallback.
    """
    __slots__ = ('mesh', 'depth', 'cell_size', '_edges', '_outer', '_rules',
                 '_patches', '_arcs', 'translation')

    def __init__(self, mesh, depth, cell_size, edges):
        if not isinstance(mesh, Mesh3D) or not mesh.faces or any(len(f) != 4 for f in mesh.faces):
            raise ValueError('Provide a planar mesh of quadrilaterals.')
        self.mesh = mesh
        self.depth = float_strictly_positive(depth, 'depth')
        self.cell_size = float_strictly_positive(cell_size, 'cell_size')
        normal = mesh.face_normals[0]
        if normal.magnitude < 0.99:
            raise ValueError('The first block is degenerate.')
        self.translation = normal * self.depth
        pts = mesh.vertices
        tol = max(1.e-10, mesh.min.distance_to_point(mesh.max) * 1.e-7)
        for p in pts:
            for c in p:
                float_in_range(c, input_name='mesh coordinates')
            if abs(normal.dot(p - pts[0])) > tol:
                raise ValueError('All block corners must lie in the same plane.')
        if len(set(tuple(p) for p in pts)) != len(pts):
            raise ValueError('Weld coincident vertices before extruding the mesh.')
        sides, opposite = {}, {}
        for face in mesh.faces:
            for i, a in enumerate(face):
                b, c, d = face[(i+1) % 4], face[(i+2) % 4], face[i-1]
                if (pts[b] - pts[a]).cross(pts[d] - pts[a]).dot(normal) <= 0:
                    raise ValueError('Use convex quads with consistent winding.')
                sides.setdefault(_edge(a, b), []).append((a, b))
                opposite.setdefault((a, b), []).append((d, c))
                opposite.setdefault((b, a), []).append((c, d))
        self._outer = {}
        for key, uses in sides.items():
            if len(uses) == 1:
                self._outer[key] = uses[0]
            elif len(uses) != 2 or uses[0] == uses[1]:
                raise ValueError('Non-manifold or inconsistent block edge {}.'.format(key))
        if not self._outer:
            raise ValueError('No outside block edges.')
        self._edges, self._arcs, self._rules, self._patches = [], {}, {}, OrderedDict()
        named = set()
        for row in edges:
            a = _index(row['start'], len(pts))
            b = _index(row['end'], len(pts))
            key = _edge(a, b)
            if key not in sides:
                raise ValueError('Unknown block edge {}.'.format(key))
            item = dict(start=a, end=b)
            if row.get('patch') is not None:
                name = valid_identifier(row['patch'], 'patch')
                if name == 'frontAndBack' or key not in self._outer or key in named:
                    raise ValueError('Name each exterior edge once. Invalid {} on {}.'.format(name, key))
                named.add(key)
                self._patches.setdefault(name, []).append(self._outer[key])
                item['patch'] = name
            if row.get('through') is not None:
                mid = coerce_point3d(row['through'])
                if key in self._arcs or abs((mid - pts[0]).dot(normal)) > tol:
                    raise ValueError('An arc must be unique and in the mesh plane.')
                for coord in mid:
                    float_in_range(coord, input_name='arc point')
                if (mid - pts[a]).cross(pts[b] - pts[a]).magnitude <= tol * tol:
                    raise ValueError('The arc through point must be off its chord.')
                self._arcs[key] = mid
                item['through'] = list(mid)
            if row.get('n_cells') is not None:
                n = int_in_range(row['n_cells'], 1, 10000000, 'edge divisions')
                if float(row['n_cells']) != n:
                    raise ValueError('Use whole cell counts.')
                ratio = float_strictly_positive(row.get('ratio', 1.0), 'edge ratio')
                item.update(n_cells=n, ratio=ratio)
                self._assign((a, b), (n, ratio), opposite)
            elif row.get('ratio') is not None:
                raise ValueError('An edge ratio needs n_cells.')
            self._edges.append(item)
        missing = sorted(set(self._outer) - named)
        if missing:
            raise ValueError('Assign a boundary to each exterior edge. Missing {}.'.format(missing[:5]))
        # Longest edge in each connected strip controls automatic sizing.
        lengths = {}
        for a, b in sides:
            mid = self._arcs.get((a, b))
            lengths[(a, b)] = (Arc3D.from_start_mid_end(pts[a], mid, pts[b]).length
                               if mid else pts[a].distance_to_point(pts[b]))
        for key in sorted(lengths, key=lengths.get, reverse=True):
            if key not in self._rules:
                n = max(1, int(math.ceil(lengths[key] / self.cell_size - 1.e-9)))
                self._assign(key, (n, 1.0), opposite)

    def _assign(self, edge, rule, opposite):
        pending = [edge]
        while pending:
            pair = pending.pop()
            old = self._rules.get(pair)
            if old is not None:
                if old[0] != rule[0] or abs(math.log(old[1]) - math.log(rule[1])) > 1.e-8:
                    raise ValueError('Conflicting counts or grading directions on {}.'.format(pair))
                continue
            self._rules[pair] = rule
            self._rules[(pair[1], pair[0])] = _reverse(rule)
            pending.extend(opposite[pair])

    @classmethod
    def from_curves(cls, mesh, depth, cell_size, boundaries, divisions=(), tolerance=1.e-6):
        """Assign a boundary or a division rule by the endpoints of each edge.

        Curve records are two points with an optional third point on an arc.
        Mesh vertices are matched within the specified model-space tolerance.
        """
        tol = float_strictly_positive(tolerance, 'edge tolerance')

        def vertex(point):
            pt = coerce_point3d(point)
            found = [i for i, p in enumerate(mesh.vertices) if p.distance_to_point(pt) <= tol]
            if len(found) != 1:
                raise ValueError('Edge endpoint {} must match one block vertex.'.format(pt))
            return found[0]

        edges = []
        for name, curves in boundaries.items():
            for curve in curves:
                row = dict(start=vertex(curve[0]), end=vertex(curve[1]), patch=name)
                if len(curve) == 3:
                    row['through'] = curve[2]
                edges.append(row)
        for curves, count, ratio in divisions:
            for curve in curves:
                edges.append(dict(start=vertex(curve[0]), end=vertex(curve[1]),
                                  n_cells=count, ratio=ratio))
        return cls(mesh, depth, cell_size, edges)

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'ExtrudedLayout':
            raise ValueError('Expected ExtrudedLayout.')
        return cls(Mesh3D.from_dict(data['mesh']), data['depth'], data['cell_size'], data['edges'])

    def to_dict(self):
        return dict(type='ExtrudedLayout', mesh=self.mesh.to_dict(), depth=self.depth,
                    cell_size=self.cell_size, edges=deepcopy(self._edges))

    def scaled(self, factor, origin=None):
        """Return a scaled copy of this ExtrudedLayout around an origin."""
        items = deepcopy(self._edges)
        for row in items:
            if 'through' in row:
                row['through'] = list(coerce_point3d(row['through']).scale(factor, origin))
        return ExtrudedLayout(self.mesh.scale(factor, origin), self.depth * factor,
                              self.cell_size * factor, items)

    @property
    def blocks(self):
        return [(face, self._rules[(face[0], face[1])], self._rules[(face[0], face[3])])
                for face in self.mesh.faces]

    @property
    def cell_count(self):
        return sum(u[0] * v[0] for face, u, v in self.blocks)

    @property
    def patches(self):
        return OrderedDict((name, tuple(pairs)) for name, pairs in self._patches.items())

    @property
    def arcs(self):
        return dict(self._arcs)

    def surfaces(self, conditions):
        """Build standard BF faces for the model, BC preview and field writer."""
        pts, move = self.mesh.vertices, self.translation
        roles = {'VelocityInletBC': 'Inlet', 'ABLInletBC': 'Inlet', 'PressureOutletBC': 'Outlet',
                 'SymmetryBC': 'Symmetry', 'OpeningBC': 'Opening'}
        result, curves = [], {}
        for (a, b), mid in self._arcs.items():
            path = list(Arc3D.from_start_mid_end(pts[a], mid, pts[b]).subdivide_evenly(16))
            path[0], path[-1] = pts[a], pts[b]
            curves[(a, b)], curves[(b, a)] = path, path[::-1]
        if set(conditions) != set(self._patches):
            raise ValueError('Boundary conditions must match the exterior patch names.')
        for name, pairs in self._patches.items():
            vertices, quads = [], []
            for a, b in pairs:
                path = curves.get((a, b), (pts[a], pts[b]))
                for p, q in zip(path, path[1:]):
                    k = len(vertices)
                    vertices.extend((p, q, q + move, p + move))
                    quads.append((k, k+1, k+2, k+3))
            bc = conditions[name]
            result.append(BoundarySurface(name, Mesh3D(vertices, quads), bc,
                                          roles.get(type(bc).__name__, 'Wall')))
        # Match the exact same preview polyline on the caps and side walls.
        # A chord across an arc would leave a gap in BF Validate Model.
        cap_pts, cap_faces = [], []
        for face in self.mesh.faces:
            loop = []
            for i, a in enumerate(face):
                b = face[(i+1) % 4]
                loop.extend(curves.get((a, b), (pts[a], pts[b]))[:-1])
            start = len(cap_pts)
            if len(loop) == 4:
                cap_pts.extend(loop)
                cap_faces.append(tuple(range(start, start+4)))
            else:
                mesh = Face3D(tuple(loop)).triangulated_mesh3d
                cap_pts.extend(mesh.vertices)
                cap_faces.extend(tuple(k+start for k in tri) for tri in mesh.faces)
        n = len(cap_pts)
        caps = [tuple(reversed(face)) for face in cap_faces]
        caps.extend(tuple(k + n for k in face) for face in cap_faces)
        result.append(BoundarySurface('frontAndBack', Mesh3D(
            tuple(cap_pts) + tuple(p + move for p in cap_pts), caps), EmptyBC(), 'Context'))
        return result
