"""Conformal, one-cell-thick blockMesh for orthogonal extrusions with two empty caps."""
from __future__ import annotations

import math
from typing import Any, Iterator

from .foamfile import FoamList, FoamRaw, format_foam_value


# Bound the Cartesian product *before* walking the grid, including unoccupied space.
_MAX_BLOCKS = 10_000
_CORNERS = ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
            (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))
# Outward quads in min/max order along X, Y, Z.
_FACES = (((0, 4, 7, 3), (1, 2, 6, 5)),
          ((0, 1, 5, 4), (3, 7, 6, 2)),
          ((0, 3, 2, 1), (4, 5, 6, 7)))

Point = tuple[float, float]
Edge = tuple[int, int, int]  # grid indices at the lower end and axis along the edge


def planar_caps(model: Any) -> tuple[str, ...]:
    """Only explicit EmptyBC pairs opt a pure blockMesh case into planar meshing."""
    if getattr(getattr(model, "mesh_settings", None), "backend", "blockMesh") != "blockMesh":
        return ()
    caps = tuple(s.identifier for s in getattr(model, "surfaces", ())
                 if type(getattr(s, "boundary_condition", None)).__name__ == "EmptyBC")
    if len(caps) < 2:
        return ()
    if len(caps) != 2:
        raise ValueError("Planar blockMesh needs exactly two EmptyBC caps.")
    return caps


def _coordinates(model, scale, bounds):
    """Snap round-off only. The model's general geometry tolerance can erase slots."""
    polygons = {}
    for surface in model.surfaces:
        name, geom = surface.identifier, surface.geometry
        if name in polygons:
            raise ValueError(f"Duplicate planar patch name: {name}.")
        if not hasattr(geom, "boundary") or getattr(geom, "holes", None):
            raise ValueError(f"{name}: planar blockMesh requires Face3D without holes.")
        polygons[name] = [tuple(c * scale for c in p) for p in geom.boundary]

    maps = []
    for k in range(3):
        coords = sorted({p[k] for ring in polygons.values() for p in ring})
        if not all(math.isfinite(c) for c in coords):
            raise ValueError("Non-finite planar blockMesh coordinate.")
        tol = (coords[-1] - coords[0]) * 1e-10
        if any(abs(c - bound[k]) > tol for c, bound in zip((coords[0], coords[-1]), bounds)):
            raise ValueError("Planar blockMesh bounds must match the extrusion.")
        snapped = {}
        anchor = coords[0]
        for c in coords:
            if c - anchor > tol:
                if format_foam_value(c) == format_foam_value(anchor):
                    raise ValueError("Planar coordinates collapse at dictionary precision. "
                                     "Move the model closer to the origin.")
                anchor = c
            snapped[c] = anchor
        maps.append(snapped)
    return {name: [tuple(m[c] for m, c in zip(maps, p)) for p in ring]
            for name, ring in polygons.items()}


def _profile(ring: list[Point]) -> list[Point]:
    """Remove only monotone collinear subdivisions, retaining every actual turn."""
    turns = []
    for k, p in enumerate(ring):
        a, b = ring[k - 1], ring[(k + 1) % len(ring)]
        if sum(x != y for x, y in zip(p, b)) != 1:
            raise ValueError("EmptyBC edges must be nonzero and axis-aligned.")
        if a[0] == p[0] == b[0] or a[1] == p[1] == b[1]:
            if not (a < p < b or b < p < a):
                raise ValueError("An EmptyBC edge doubles back on itself.")
        else:
            turns.append(p)
    if len(turns) < 4:
        raise ValueError("Degenerate EmptyBC polygon.")
    # Canonical start and winding allow either cap to be flipped or re-indexed.
    start = turns.index(min(turns))
    turns = turns[start:] + turns[:start]
    return min(turns, turns[:1] + turns[:0:-1])


def _edges(a: Point, b: Point, indices: list[dict[float, int]]) -> Iterator[Edge]:
    """Split a projected segment at every grid line, independent of winding."""
    x, y = indices
    if a[0] == b[0]:
        lo, hi = sorted((y[a[1]], y[b[1]]))
        for j in range(lo, hi):
            yield x[a[0]], j, 1
    else:
        lo, hi = sorted((x[a[0]], x[b[0]]))
        for i in range(lo, hi):
            yield i, y[a[1]], 0


def _partition(polygons, caps, depth):
    """Prove the two cap loops and the union of side slices coincide exactly."""
    u, v = (k for k in range(3) if k != depth)
    levels = [polygons[name][0][depth] for name in caps]
    if levels[0] == levels[1]:
        raise ValueError("EmptyBC caps must have nonzero separation.")
    profiles, sides = [], {}
    for name, ring in polygons.items():
        projected = [(p[u], p[v]) for p in ring]
        if name in caps:
            profiles.append(_profile(projected))
            continue
        if (len(ring) != 4 or len(set(ring)) != 4 or len(set(projected)) != 2
                or any(p[depth] not in levels for p in ring)
                or any(sum(x != y for x, y in zip(a, b)) != 1
                       for a, b in zip(ring, ring[1:] + ring[:1]))):
            raise ValueError(f"{name}: expected a full-thickness axis-aligned rectangle.")
        sides[name] = sorted(set(projected))
    profile = profiles[0]
    if profiles[1] != profile:
        raise ValueError("EmptyBC cap outlines do not match.")

    points = profile + [p for pair in sides.values() for p in pair]
    cuts = [sorted({p[k] for p in points}) for k in (0, 1)]
    if (len(cuts[0]) - 1) * (len(cuts[1]) - 1) > _MAX_BLOCKS:
        raise ValueError(f"Planar blockMesh grid exceeds the {_MAX_BLOCKS} block limit.")
    indices = [{c: i for i, c in enumerate(axis)} for axis in cuts]
    perimeter = set()
    degree = {}
    for a, b in zip(profile, profile[1:] + profile[:1]):
        for edge in _edges(a, b, indices):
            i, j, axis = edge
            # Every possible orthogonal crossing is a grid node.
            end = (i + 1, j) if axis == 0 else (i, j + 1)
            for node in ((i, j), end):
                degree[node] = degree.get(node, 0) + 1
                if degree[node] > 2 or edge in perimeter:
                    raise ValueError("Self-intersecting EmptyBC outline.")
            perimeter.add(edge)
    patches = {}
    for name, (a, b) in sides.items():
        for edge in _edges(a, b, indices):
            if edge in patches:
                raise ValueError(f"Overlapping planar patches: {name} and {patches[edge]}.")
            if edge not in perimeter:
                raise ValueError(f"{name}: side patch is not on the EmptyBC perimeter.")
            patches[edge] = name
    if perimeter != patches.keys():
        raise ValueError("Missing side patch or gap on the EmptyBC perimeter.")
    return cuts, patches


def _span_counts(cuts: list[float], total: int) -> list[int]:
    """Length-weighted largest remainders, reserving at least one cell per span."""
    lengths = [b - a for a, b in zip(cuts, cuts[1:])]
    if total < len(lengths):
        raise ValueError(f"Increase n_cells: {len(lengths)} spans need at least one cell each.")
    remaining, length = total, math.fsum(lengths)
    counts = [1] * len(lengths)
    if total == len(lengths):
        return counts
    order = sorted(range(len(lengths)), key=lengths.__getitem__)
    for k, i in enumerate(order):
        if lengths[i] * remaining >= length:
            break
        remaining -= 1
        length -= lengths[i]
    active = order[k:]
    length = math.fsum(lengths[i] for i in active)
    quotas = {i: lengths[i] / length * remaining for i in active}
    for i in active:
        counts[i] = int(quotas[i])
    by_remainder = sorted(active, key=lambda i: counts[i] - quotas[i])
    for i in by_remainder[:total - sum(counts)]:
        counts[i] += 1
    if min(counts) < 1 or sum(counts) != total:
        raise ValueError("Cannot distribute n_cells across the planar spans.")
    return counts


def planar_block_data(model, caps, scale, bounds, counts, patch_types) -> tuple[
        dict[str, Any] | None, dict[str, tuple[str, str]]]:
    """Return a multi-block dictionary or the exact patch map for a single box."""
    polygons = _coordinates(model, scale, bounds)
    if any((name in caps) != (kind == "empty") for name, kind in patch_types.items()):
        raise ValueError("Planar mesh patch type overrides must agree with EmptyBC.")
    normals = [k for k in range(3)
               if all(len({p[k] for p in polygons[name]}) == 1 for name in caps)]
    if len(normals) != 1:
        raise ValueError("Expected two parallel, axis-aligned EmptyBC caps.")
    depth = normals[0]
    if counts[depth] != 1:
        raise ValueError(f"EmptyBC requires exactly one cell along {'XYZ'[depth]}.")
    caps = sorted(caps, key=lambda name: polygons[name][0][depth])
    cuts, patches = _partition(polygons, caps, depth)
    u, v = (k for k in range(3) if k != depth)
    if 4 * counts[u] * counts[v] + counts[u] + counts[v] > 2**31 - 1:
        raise ValueError("Planar n_cells exceeds 32-bit mesh addressing capacity.")
    if len(cuts[0]) == len(cuts[1]) == 2:
        # A thin box can be narrower than the ordinary box matcher's tolerance.
        box = {}
        for side, prefix in enumerate(("min", "max")):
            for axis, name in ((depth, caps[side]), (u, patches[side, 0, 1]),
                               (v, patches[0, side, 0])):
                box[prefix + "XYZ"[axis]] = (name, patch_types[name])
        return None, box
    bm = getattr(getattr(model, "mesh_settings", None), "block_mesh", None)
    if any(g != 1 for g in getattr(bm, "grading", (1, 1, 1))):
        raise ValueError("Multi-block planar meshes require uniform grading (1 1 1).")
    spans = [_span_counts(cuts[0], counts[u]), _span_counts(cuts[1], counts[v])]
    axes = list(cuts)
    axes.insert(depth, [polygons[name][0][depth] for name in caps])
    vertices, blocks = {}, []
    faces = {name: [] for name in polygons}
    for j, nv in enumerate(spans[1]):
        inside = False
        for i, nu in enumerate(spans[0]):
            # Cross a vertical perimeter edge to enter or leave the polygon.
            if (i, j, 1) in patches:
                inside = not inside
            if not inside:
                continue
            start, cells = [i, j], [nu, nv]
            start.insert(depth, 0)
            cells.insert(depth, 1)
            ids = []
            for offsets in _CORNERS:
                point = tuple(axis[k + d] for axis, k, d in zip(axes, start, offsets))
                ids.append(vertices.setdefault(point, len(vertices)))
            blocks.append(FoamRaw(f"hex {format_foam_value(ids)} {format_foam_value(cells)} "
                                  "simpleGrading (1 1 1)"))
            for side in (0, 1):
                for axis, name in ((depth, caps[side]), (u, patches.get((i + side, j, 1))),
                                   (v, patches.get((i, j + side, 0)))):
                    if name is not None:
                        faces[name].append(tuple(ids[k] for k in _FACES[axis][side]))
    boundary = []
    for name, quads in faces.items():
        boundary.extend((name, {"type": patch_types[name], "faces": FoamList(quads, multiline=True)}))
    return {
        "scale": 1,
        "vertices": FoamList(list(vertices), multiline=True),
        "blocks": FoamList(blocks, multiline=True),
        "edges": FoamList([]),
        "boundary": FoamList(boundary, multiline=True),
        "mergePatchPairs": FoamList([]),
    }, {}
