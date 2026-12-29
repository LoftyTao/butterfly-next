"""Conformal polygonal wind tunnels with one patch per perimeter sector."""
from __future__ import annotations

import math
from typing import Any

from .foamfile import FoamList, FoamRaw


def sector_shell(model: Any) -> dict[str, Any]:
    """Recognize Butterfly's complete sector shell, not arbitrary named obstacles."""
    surfaces = getattr(model, "surfaces", ())
    ring = {s.identifier: s for s in surfaces
            if s.identifier.startswith("sector_") and s.identifier[7:].isdigit()
            and s.surface_type in ("Inlet", "Outlet")}
    if len(ring) < 4:
        return {}
    caps = {s.identifier: s for s in surfaces if s.identifier in ("ground", "top")}
    if len(caps) != 2 or any(len(s.geometry.vertices) != len(ring) for s in caps.values()):
        return {}
    return {**ring, **caps}


def sector_block_data(shell: dict[str, Any], scale: float, bm: Any,
                      patch_types: dict[str, str]) -> dict[str, Any]:
    """Make a square core and a conformal ring of outward-facing hexahedra.

    All blocks reference the same nodes at interfaces. SST/ABL boundaries can
    therefore switch between inlet and outlet without rebuilding polyMesh.
    Sector names in the two SDK builders use different conventions, so we
    associate them by edge geometry instead of interpreting the name as an angle.
    """
    bottom = shell["ground"].geometry
    top = shell["top"].geometry
    z0, z1 = bottom.min.z * scale, top.max.z * scale
    if z1 <= z0:
        raise ValueError("Invalid wind tunnel height.")
    corners = [(p.x * scale, p.y * scale) for p in bottom.vertices]
    n = len(corners)
    cx, cy = (sum(p[k] for p in corners) / n for k in (0, 1))
    corners.sort(key=lambda p: math.atan2(p[1] - cy, p[0] - cx))
    # Begin near the SW corner so the core grid is axis-aligned for octagons.
    start = min(range(n), key=lambda i: abs(math.atan2(
        corners[i][1] - cy, corners[i][0] - cx) + 3 * math.pi / 4))
    corners = corners[start:] + corners[:start]
    radius = math.hypot(corners[0][0] - cx, corners[0][1] - cy)
    tol = max(radius, 1) * 1e-7
    if radius < tol:
        raise ValueError("The sector shell has zero radius.")

    def corner_id(p: Any) -> int:
        for i, (x, y) in enumerate(corners):
            if math.hypot(x - p.x * scale, y - p.y * scale) <= tol:
                return i
        raise ValueError("Mismatched nodes in the wind tunnel sector shell.")

    if {corner_id(p) for p in top.vertices} != set(range(n)):
        raise ValueError("Mismatched cap on the wind tunnel sector shell.")
    by_edge: dict[frozenset[int], str] = {}
    for name, surf in shell.items():
        if name not in ("ground", "top"):
            by_edge[frozenset(corner_id(p) for p in surf.geometry.vertices)] = name

    # Split straight sides when needed to fit four sides of the square core.
    repeat = 4 // math.gcd(4, n)
    m = n * repeat // 4
    cell = float(bm.cell_size) * scale
    if bm.n_cells:
        cell = 2.0 * radius / max(bm.n_cells[:2])
    nz = bm.n_cells[2] if bm.n_cells else max(1, round((z1 - z0) / cell))
    half = 0.47 * radius
    nt = max(1, round(2 * half / (cell * m)))
    nr = max(1, round((radius - half) / cell))
    rotation = math.atan2(corners[0][1] - cy, corners[0][0] - cx) + 3 * math.pi / 4
    cs, sn = math.cos(rotation), math.sin(rotation)
    xy = []
    for j in range(m + 1):
        for i in range(m + 1):
            x, y = (2 * i / m - 1) * half, (2 * j / m - 1) * half
            xy.append((cx + x * cs - y * sn, cy + x * sn + y * cs))

    stride = m + 1
    quads = []
    for j in range(m):
        for i in range(m):
            v = j * stride + i
            quads.append(((v, v + 1, v + 1 + stride, v + stride), nt, nt))

    inner = (list(range(m)) + [m + j * stride for j in range(m)]
             + [m * stride + m - i for i in range(m)]
             + [(m - j) * stride for j in range(m)])
    outer = len(xy)
    names = []
    for i, (x, y) in enumerate(corners):
        j = (i + 1) % n
        name = by_edge.get(frozenset((i, j)))
        if not name:
            raise ValueError("A sector is missing from the wind tunnel boundary.")
        for k in range(repeat):
            xy.append((x + (corners[j][0] - x) * k / repeat,
                       y + (corners[j][1] - y) * k / repeat))
            names.append(name)

    layer = len(xy)
    faces = {name: [] for name in shell}
    for i, name in enumerate(names):
        j = (i + 1) % len(names)
        a, b = outer + i, outer + j
        quads.append(((inner[i], a, b, inner[j]), nr, nt))
        faces[name].append((a, b, b + layer, a + layer))

    def ids(values):
        return "(" + " ".join(map(str, values)) + ")"

    blocks = []
    for bottom_ids, nx, ny in quads:
        upper_ids = tuple(k + layer for k in bottom_ids)
        faces["ground"].append(tuple(reversed(bottom_ids)))
        faces["top"].append(upper_ids)
        blocks.append(f"    hex {ids(bottom_ids + upper_ids)} ({nx} {ny} {nz}) "
                      f"simpleGrading (1 1 {bm.grading[2]:g})")
    boundary = []
    for name, group in faces.items():
        entries = " ".join(ids(face) for face in group)
        boundary.append(f"    {name} {{ type {patch_types[name]}; faces ({entries}); }}")
    return {
        "scale": 1,
        "vertices": FoamList([(x, y, z) for z in (z0, z1) for x, y in xy], multiline=True),
        "blocks": FoamRaw("(\n" + "\n".join(blocks) + "\n)"),
        "edges": FoamList([]),
        "boundary": FoamRaw("(\n" + "\n".join(boundary) + "\n)"),
        "mergePatchPairs": FoamList([]),
    }
