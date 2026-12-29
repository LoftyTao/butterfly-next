"""OpenFOAM meshing writers and WSL2 meshing runner.

Supports:
- Grouped multi-solid ASCII STL export (``constant/triSurface/<model>.stl`` plus
  ``constant/geometry/<model>.stl`` for OpenFOAM Foundation v13).
- ``system/blockMeshDict`` (auto-aligned boundary patches or wind-tunnel box).
- ``system/surfaceFeaturesDict`` (OF13) / ``system/surfaceFeatureExtractDict`` (ESI).
- ``system/snappyHexMeshDict`` (castellatedMesh, snap, addLayers, refinementSurfaces,
  refinementRegions, explicit/implicit feature snapping, meshQualityControls).
- Optional ``system/meshDict`` (cfMesh / ``cartesianMesh``).
- Serial and parallel (``decomposePar`` / ``mpirun`` / ``reconstructPar``) execution
  via WSL2 + automated ``checkMesh`` parsing into ``butterfly.mesh.MeshQualityReport``.
"""
from __future__ import annotations

import math
from pathlib import Path
import shlex
from typing import Any, Callable, Mapping, Sequence, Union

from .checkmesh_parser import ParsedCheckMesh, parse_check_mesh
from .dialect import OpenFOAMDialect, get_dialect
from .foamfile import FoamFile, FoamList, FoamQuoted, FoamRaw
from .monitor import (
    ExecutionMonitor,
    StageInfo,
    monitor_command_kwargs,
    monitor_stage_kwargs,
)
from .planar import planar_block_data, planar_caps
from .polymesh import _load_mesh_sets, read_poly_mesh, resolve_polymesh_dir
from .sector_mesh import sector_block_data, sector_shell
from .wsl import WSLConfig, run_command, staged_case


UNIT_SCALE_TO_METERS: dict[str, float] = {
    "Meters": 1.0,
    "Millimeters": 0.001,
    "Centimeters": 0.01,
    "Feet": 0.3048,
    "Inches": 0.0254,
}


def unit_scale_to_meters(units: str | None) -> float:
    """Return multiplier converting ``units`` to SI meters."""
    if not units:
        return 1.0
    return UNIT_SCALE_TO_METERS.get(str(units), 1.0)


def _pt_tuple(pt: Any, scale: float = 1.0) -> tuple[float, float, float]:
    if hasattr(pt, "x"):
        return (float(pt.x) * scale, float(pt.y) * scale, float(pt.z) * scale)
    return (float(pt[0]) * scale, float(pt[1]) * scale, float(pt[2]) * scale)


def _bc_patch_type(bc: Any) -> str:
    """Map a Butterfly BoundaryCondition to an OpenFOAM polyMesh patch type."""
    if bc is None:
        return "wall"
    btype = type(bc).__name__
    if btype == "WallBC":
        return "wall"
    if btype == "SymmetryBC":
        return "symmetryPlane" if getattr(bc, "planar", True) else "symmetry"
    if btype == "EmptyBC":
        return "empty"
    if btype == "CoupledThermalBC":
        return "wall"
    return "patch"


def _surface_patch_type(surface: Any) -> str:
    """Resolve OpenFOAM polyMesh patch type, honoring patch_type_override when set."""
    s_props = getattr(surface, "properties", None)
    s_of = getattr(s_props, "_openfoam", None) if s_props is not None else None
    if s_of is not None:
        override = getattr(s_of, "patch_type_override", None)
        if override:
            return str(override)
    return _bc_patch_type(getattr(surface, "boundary_condition", None))


# ---------------------------------------------------------------------------
# STL writer
# ---------------------------------------------------------------------------

def _triangulate_surface(surface: Any, scale: float = 1.0) -> list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]]:
    """Return list of scaled triangles ``((p0, p1, p2), ...)`` for a BoundarySurface."""
    geom = surface.geometry
    # ladybug_geometry Face3D -> triangulated_mesh3d; Mesh3D -> vertices + faces
    if hasattr(geom, "triangulated_mesh3d"):
        mesh = geom.triangulated_mesh3d
    else:
        mesh = geom

    verts = [_pt_tuple(v, scale=scale) for v in mesh.vertices]
    tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]] = []
    for face in mesh.faces:
        if len(face) == 3:
            tris.append((verts[face[0]], verts[face[1]], verts[face[2]]))
        elif len(face) > 3:
            v0 = verts[face[0]]
            for k in range(1, len(face) - 1):
                tris.append((v0, verts[face[k]], verts[face[k + 1]]))
    return tris


def _triangle_normal(
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    p2: tuple[float, float, float],
) -> tuple[float, float, float]:
    ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    mag = math.sqrt(nx * nx + ny * ny + nz * nz)
    if mag <= 1e-18:
        return (0.0, 0.0, 0.0)
    return (nx / mag, ny / mag, nz / mag)


def surface_to_stl_string(surface: Any, scale: float = 1.0) -> str:
    """Serialize a single ``BoundarySurface`` into an ASCII STL solid block in SI meters."""
    if scale == 1.0 and hasattr(surface, "to_stl_string"):
        return str(surface.to_stl_string())

    name = str(surface.identifier)
    lines = [f"solid {name}"]
    for p0, p1, p2 in _triangulate_surface(surface, scale=scale):
        nx, ny, nz = _triangle_normal(p0, p1, p2)
        lines.append(f"  facet normal {nx:.12g} {ny:.12g} {nz:.12g}")
        lines.append("    outer loop")
        lines.append(f"      vertex {p0[0]:.12g} {p0[1]:.12g} {p0[2]:.12g}")
        lines.append(f"      vertex {p1[0]:.12g} {p1[1]:.12g} {p1[2]:.12g}")
        lines.append(f"      vertex {p2[0]:.12g} {p2[1]:.12g} {p2[2]:.12g}")
        lines.append("    endloop")
        lines.append("  endfacet")
    lines.append(f"endsolid {name}")
    return "\n".join(lines) + "\n"


def write_grouped_stl(
    model: Any,
    case_dir: Union[str, Path],
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    surfaces: Sequence[Any] | None = None,
    filename: str | None = None,
) -> Path:
    """Write a grouped multi-solid ASCII STL for all model surfaces (SI meters).

    Writes ``constant/triSurface/<model>.stl`` AND, when the dialect uses
    ``constant/geometry`` (OpenFOAM Foundation v13), also writes a copy at
    ``constant/geometry/<model>.stl`` so ``surfaceFeatures`` and ``snappyHexMesh``
    find it natively.
    """
    dl = get_dialect(dialect)
    case_path = Path(case_dir)
    scale = unit_scale_to_meters(getattr(model, "units", "Meters"))
    stl_name = filename or f"{model.identifier}.stl"
    target_surfaces = list(surfaces) if surfaces is not None else list(model.surfaces)

    blocks = [surface_to_stl_string(s, scale=scale).rstrip("\n") for s in target_surfaces]
    content = "\n".join(blocks) + "\n"

    tri_path = case_path / "constant" / "triSurface" / stl_name
    tri_path.parent.mkdir(parents=True, exist_ok=True)
    tri_path.write_text(content, encoding="utf-8", newline="\n")

    if dl.geometry_subdir != "constant/triSurface":
        geom_path = case_path / dl.geometry_subdir / stl_name
        geom_path.parent.mkdir(parents=True, exist_ok=True)
        geom_path.write_text(content, encoding="utf-8", newline="\n")
        return geom_path
    return tri_path


# ---------------------------------------------------------------------------
# Bounding box & face matching helpers for blockMeshDict
# ---------------------------------------------------------------------------

def _surfaces_bounds_m(
    model: Any,
) -> tuple[tuple[float, float, float], tuple[float, float, float]] | None:
    """Compute SI-meter bounding box from ``model.surfaces`` geometries only."""
    scale = unit_scale_to_meters(getattr(model, "units", "Meters"))
    xs: list[float] = []
    ys: list[float] = []
    zs: list[float] = []
    for surf in getattr(model, "surfaces", []):
        info = _surface_bounds_and_area(surf, scale)
        if info is None:
            continue
        smin, smax, _ = info
        xs.extend([smin[0], smax[0]])
        ys.extend([smin[1], smax[1]])
        zs.extend([smin[2], smax[2]])
    if not xs:
        return None
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


def _model_bounds_m(model: Any) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """Compute SI-meter bounding box from block_mesh settings or surface geometries."""
    scale = unit_scale_to_meters(getattr(model, "units", "Meters"))
    ms = getattr(model, "mesh_settings", None)
    bm = getattr(ms, "block_mesh", None) if ms is not None else None
    if bm is not None and getattr(bm, "min_point", None) is not None and getattr(bm, "max_point", None) is not None:
        return _pt_tuple(bm.min_point, scale), _pt_tuple(bm.max_point, scale)

    surf_bounds = _surfaces_bounds_m(model)
    if surf_bounds is None:
        return (0.0, 0.0, 0.0), (10.0, 10.0, 10.0)
    return surf_bounds


def _surface_bounds_and_area(
    surf: Any, scale: float = 1.0
) -> tuple[tuple[float, float, float], tuple[float, float, float], float] | None:
    """Return ``(smin, smax, area_m2)`` for a BoundarySurface geometry."""
    g = getattr(surf, "geometry", None)
    if g is None:
        return None
    if hasattr(g, "min") and hasattr(g, "max"):
        smin = _pt_tuple(g.min, scale)
        smax = _pt_tuple(g.max, scale)
    elif hasattr(g, "vertices") and g.vertices:
        pts = [_pt_tuple(v, scale) for v in g.vertices]
        smin = (
            min(p[0] for p in pts),
            min(p[1] for p in pts),
            min(p[2] for p in pts),
        )
        smax = (
            max(p[0] for p in pts),
            max(p[1] for p in pts),
            max(p[2] for p in pts),
        )
    else:
        return None

    raw_area = getattr(surf, "area", None)
    if raw_area is not None:
        try:
            area = float(raw_area) * (scale * scale)
        except (TypeError, ValueError):
            area = 0.0
    else:
        dx = max(0.0, smax[0] - smin[0])
        dy = max(0.0, smax[1] - smin[1])
        dz = max(0.0, smax[2] - smin[2])
        spans = sorted((dx, dy, dz))
        area = spans[1] * spans[2]
    return smin, smax, area


def _match_box_patches(
    model: Any,
    pmin: tuple[float, float, float],
    pmax: tuple[float, float, float],
    tol: float = 1e-3,
    *,
    allow_box_fallback: bool = False,
) -> dict[str, tuple[str, str]]:
    """Match axis-aligned model surfaces to the 6 faces of a blockMesh box.

    Returns mapping ``side_key -> (patch_name, patch_type)`` for keys
    ``minX``, ``maxX``, ``minY``, ``maxY``, ``minZ``, ``maxZ``.

    When multiple coplanar surfaces lie on the same box side (e.g. a building base
    and outer ground patch at ``z=0``), selects the largest-area surface so outer
    domain faces always win over smaller obstacles or sub-faces.

    When ``allow_box_fallback=True`` (used for pure ``blockMesh`` models), if a
    6-surface axis-aligned box model has arbitrary identifiers (e.g. ``surface_0..5``
    or Honeybee face names) whose bounding box is slightly inset/offset from
    ``(pmin, pmax)``, geometrically aligns those 6 box faces to ``minX..maxZ``.
    """
    defaults: dict[str, tuple[str, str]] = {
        "minX": ("inlet", "patch"),
        "maxX": ("outlet", "patch"),
        "minY": ("front", "symmetry"),
        "maxY": ("back", "symmetry"),
        "minZ": ("ground", "wall"),
        "maxZ": ("top", "patch"),
    }
    scale = unit_scale_to_meters(getattr(model, "units", "Meters"))
    surfaces = list(getattr(model, "surfaces", []))

    span = max(pmax[0] - pmin[0], pmax[1] - pmin[1], pmax[2] - pmin[2], 1.0)
    eff_tol = max(float(tol), 1e-4 * span)

    def _match_against_bounds(
        bmin: tuple[float, float, float],
        bmax: tuple[float, float, float],
        match_tol: float,
    ) -> dict[str, tuple[str, str]]:
        # side -> (area, sid, ptype)
        best: dict[str, tuple[float, str, str]] = {}
        side_checks = (
            ("minX", 0, bmin[0]),
            ("maxX", 0, bmax[0]),
            ("minY", 1, bmin[1]),
            ("maxY", 1, bmax[1]),
            ("minZ", 2, bmin[2]),
            ("maxZ", 2, bmax[2]),
        )
        for surf in surfaces:
            info = _surface_bounds_and_area(surf, scale)
            if info is None:
                continue
            smin, smax, area = info
            ptype = _surface_patch_type(surf)
            sid = str(surf.identifier)
            for side, axis, bound in side_checks:
                if abs(smin[axis] - bound) <= match_tol and abs(smax[axis] - bound) <= match_tol:
                    prev = best.get(side)
                    if prev is None or area > prev[0] + 1e-9:
                        best[side] = (area, sid, ptype)
                    break
        return {side: (sid, ptype) for side, (_, sid, ptype) in best.items()}

    matched = _match_against_bounds(pmin, pmax, eff_tol)

    if allow_box_fallback and len(matched) < 6 and len(surfaces) == 6:
        # Check if the 6 surfaces form a clean axis-aligned outer box of their own
        bounds_list = [_surface_bounds_and_area(s, scale) for s in surfaces]
        if all(b is not None for b in bounds_list):
            s_pmin = (
                min(b[0][0] for b in bounds_list if b is not None),
                min(b[0][1] for b in bounds_list if b is not None),
                min(b[0][2] for b in bounds_list if b is not None),
            )
            s_pmax = (
                max(b[1][0] for b in bounds_list if b is not None),
                max(b[1][1] for b in bounds_list if b is not None),
                max(b[1][2] for b in bounds_list if b is not None),
            )
            s_span = max(s_pmax[0] - s_pmin[0], s_pmax[1] - s_pmin[1], s_pmax[2] - s_pmin[2], 1.0)
            s_tol = max(float(tol), 1e-4 * s_span)
            alt = _match_against_bounds(s_pmin, s_pmax, s_tol)
            if len(alt) == 6:
                matched = alt

    ms = getattr(model, "mesh_settings", None)
    backend = str(getattr(ms, "backend", "blockMesh")) if ms is not None else "blockMesh"
    if (
        not matched
        and getattr(model, "study_type", None) == "indoor"
        and backend == "snappyHexMesh"
    ):
        return {side: ("boundingBox", "wall") for side in defaults}

    result = dict(defaults)
    result.update(matched)
    return result


# ---------------------------------------------------------------------------
# Dictionary writers
# ---------------------------------------------------------------------------

def _axis_grading_text(axis: Any) -> str:
    """Serialize a numeric ratio or OpenFOAM multi-grading without raw user text."""
    if isinstance(axis, (tuple, list)):
        rows = ["(" + " ".join(f"{float(v):.17g}" for v in row) + ")" for row in axis]
        return "(" + " ".join(rows) + ")"
    return f"{float(axis):.15g}"


def _extruded_block_data(model, layout, scale):
    """Convert a conformal quad layout to curved, one-cell-thick hexahedra."""
    vertices = layout.mesh.vertices
    n = len(vertices)
    move = layout.translation
    mapping = {s.identifier: _surface_patch_type(s) for s in model.surfaces}
    if set(mapping) != set(layout.patches) | {"frontAndBack"}:
        raise ValueError("Model face identifiers must match every named extrusion boundary.")
    if mapping["frontAndBack"] != "empty":
        raise ValueError("The two extrusion caps must use EmptyBC.")

    def coords(items):
        return "(" + " ".join(map(str, items)) + ")"

    def group(rows):
        return FoamRaw("(\n    " + "\n    ".join(rows) + "\n)")

    blocks, arcs, patches, caps = [], [], [], []
    for f, (nx, rx), (ny, ry) in layout.blocks:
        upper = tuple(i + n for i in f)
        caps.extend((tuple(reversed(f)), upper))
        blocks.append(f"hex {coords(f + upper)} ({nx} {ny} 1) simpleGrading ({rx:.15g} {ry:.15g} 1)")
    for (a, b), pt in layout.arcs.items():
        for shift, point in ((0, pt), (n, pt + move)):
            arcs.append(f"arc {a+shift} {b+shift} {coords(_pt_tuple(point, scale))}")
    for name, pairs in layout.patches.items():
        faces = " ".join(coords((a, b, b+n, a+n)) for a, b in pairs)
        patches.append(f"{name} {{ type {mapping[name]}; faces ({faces}); }}")
    patches.append("frontAndBack { type empty; faces (" + " ".join(map(coords, caps)) + "); }")
    points = [_pt_tuple(p, scale) for p in vertices] + [_pt_tuple(p + move, scale) for p in vertices]
    return dict(scale=1, vertices=FoamList(points, multiline=True), blocks=group(blocks),
                edges=group(arcs), boundary=group(patches), mergePatchPairs=FoamList([]))


def build_block_mesh_dict(
    model: Any,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    patch_map: Mapping[str, tuple[str, str]] | None = None,
) -> FoamFile:
    """Build ``system/blockMeshDict`` for a Butterfly Model."""
    dl = get_dialect(dialect)
    scale = unit_scale_to_meters(getattr(model, "units", "Meters"))
    layout = getattr(getattr(model, "mesh_settings", None), "extrusion", None)
    if layout is not None:
        if patch_map:
            raise ValueError("The extrusion already defines all patch faces.")
        return dl.make_file("blockMeshDict", _extruded_block_data(model, layout, scale),
                            location="system")
    pmin, pmax = _model_bounds_m(model)
    x0, y0, z0 = pmin
    x1, y1, z1 = pmax

    ms = getattr(model, "mesh_settings", None)
    bm = getattr(ms, "block_mesh", None) if ms is not None else None
    shell = sector_shell(model)
    if shell:
        if patch_map or bm is None:
            raise ValueError("A sector tunnel needs BlockMeshSettings and its own perimeter patches.")
        if any(isinstance(axis, (tuple, list)) for axis in bm.grading):
            raise ValueError("Multi-grading requires a rectangular block, not a sector tunnel.")
        patch_types = {name: _surface_patch_type(surf) for name, surf in shell.items()}
        return dl.make_file("blockMeshDict", sector_block_data(shell, scale, bm, patch_types),
                            location="system")
    n_cells = getattr(bm, "resolved_n_cells", None) or getattr(bm, "n_cells", None)
    if n_cells is not None:
        nx, ny, nz = int(n_cells[0]), int(n_cells[1]), int(n_cells[2])
    else:
        cell_size = float(getattr(bm, "cell_size", 1.0) if bm is not None else 1.0) * scale
        cell_size = max(cell_size, 1e-6)
        nx = max(1, int(round((x1 - x0) / cell_size)))
        ny = max(1, int(round((y1 - y0) / cell_size)))
        nz = max(1, int(round((z1 - z0) / cell_size)))

    caps = planar_caps(model)
    if caps:
        patch_types = {s.identifier: _surface_patch_type(s) for s in model.surfaces}
        data, box = planar_block_data(model, caps, scale, (pmin, pmax), (nx, ny, nz), patch_types)
        if data is not None:
            if patch_map:
                raise ValueError("A planar multi-block mesh uses its own perimeter patches.")
            return dl.make_file("blockMeshDict", data, location="system")
        patch_map = {**box, **(patch_map or {})}

    grading = getattr(bm, "grading", (1, 1, 1)) if bm is not None else (1, 1, 1)
    gx, gy, gz = map(_axis_grading_text, grading)

    backend = str(getattr(ms, "backend", "blockMesh")) if ms is not None else "blockMesh"
    patches = dict(
        _match_box_patches(model, pmin, pmax, allow_box_fallback=(backend == "blockMesh"))
    )
    if patch_map:
        patches.update(patch_map)

    # Standard OpenFOAM right-handed hex vertex ordering (0..7)
    vertices = [
        (x0, y0, z0),  # 0
        (x1, y0, z0),  # 1
        (x1, y1, z0),  # 2
        (x0, y1, z0),  # 3
        (x0, y0, z1),  # 4
        (x1, y0, z1),  # 5
        (x1, y1, z1),  # 6
        (x0, y1, z1),  # 7
    ]

    # Outward-pointing face vertex quads matching OpenFOAM blockMesh convention
    side_faces: dict[str, tuple[int, int, int, int]] = {
        "minX": (0, 4, 7, 3),
        "maxX": (1, 2, 6, 5),
        "minY": (0, 1, 5, 4),
        "maxY": (3, 7, 6, 2),
        "minZ": (0, 3, 2, 1),
        "maxZ": (4, 5, 6, 7),
    }

    grouped_patches: dict[str, tuple[str, list[tuple[int, int, int, int]]]] = {}
    for side in ("minX", "maxX", "minY", "maxY", "minZ", "maxZ"):
        pname, ptype = patches[side]
        f = side_faces[side]
        if pname not in grouped_patches:
            grouped_patches[pname] = (ptype, [f])
        else:
            grouped_patches[pname][1].append(f)

    boundary_blocks: list[str] = []
    for pname, (ptype, faces_list) in grouped_patches.items():
        faces_str = "\n".join(
            f"            ({f[0]} {f[1]} {f[2]} {f[3]})" for f in faces_list
        )
        boundary_blocks.append(
            f"    {pname}\n"
            f"    {{\n"
            f"        type {ptype};\n"
            f"        faces\n"
            f"        (\n"
            f"{faces_str}\n"
            f"        );\n"
            f"    }}"
        )

    blocks_raw = FoamRaw(
        f"(\n    hex (0 1 2 3 4 5 6 7) ({nx} {ny} {nz}) simpleGrading ({gx} {gy} {gz})\n)"
    )
    boundary_raw = FoamRaw("(\n" + "\n".join(boundary_blocks) + "\n)")

    data: dict[str, Any] = {
        "scale": 1,
        "vertices": FoamList(vertices, multiline=True),
        "blocks": blocks_raw,
        "edges": FoamList([]),
        "boundary": boundary_raw,
        "mergePatchPairs": FoamList([]),
    }
    return dl.make_file("blockMeshDict", data, location="system")


def _select_snappy_surfaces(model: Any) -> list[Any]:
    """Select surfaces to emit into STL/snappyHexMeshDict.

    When a model combines outer blockMesh domain patches (coplanar with the 6
    blockMesh box faces) AND internal obstacle/building surfaces, only the
    internal obstacle surfaces are exported to STL so snappyHexMesh carves
    them out cleanly without coplanar boundary conflicts.
    """
    all_surfs = list(getattr(model, "surfaces", []))
    if not all_surfs:
        return []
    shell = sector_shell(model)
    if shell:
        return [s for s in all_surfs if s.identifier not in shell]
    pmin, pmax = _model_bounds_m(model)
    matched = _match_box_patches(model, pmin, pmax)
    matched_ids = {name for name, _ in matched.values()}
    internal = [s for s in all_surfs if str(s.identifier) not in matched_ids]
    return internal if internal else all_surfs


def build_snappy_hex_mesh_dict(
    model: Any,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    stl_filename: str | None = None,
    surfaces: Sequence[Any] | None = None,
) -> FoamFile:
    """Build ``system/snappyHexMeshDict`` aligned with Foundation v13 or ESI syntax."""
    dl = get_dialect(dialect)
    scale = unit_scale_to_meters(getattr(model, "units", "Meters"))
    ms = getattr(model, "mesh_settings", None)
    shm = getattr(ms, "snappy_hex_mesh", None) if ms is not None else None
    layers_cfg = getattr(shm, "layers", None) if shm is not None else None
    target_surfaces = list(surfaces) if surfaces is not None else _select_snappy_surfaces(model)

    stl_file = stl_filename or f"{model.identifier}.stl"
    stl_stem = Path(stl_file).stem
    emesh_file = f"{stl_stem}.eMesh"

    castellated = bool(getattr(shm, "castellated_mesh", True))
    snap = bool(getattr(shm, "snap", True))
    add_layers = bool(
        getattr(shm, "add_layers", False)
        or (layers_cfg is not None and getattr(layers_cfg, "enabled", False))
    )

    # Geometry block
    regions_dict: dict[str, Any] = {}
    for surf in target_surfaces:
        sid = str(surf.identifier)
        regions_dict[sid] = {"name": sid}

    if dl.is_foundation:
        stl_geom: dict[str, Any] = {
            "type": dl.snappy_trisurface_type,  # "triSurface"
            "file": FoamQuoted(stl_file),
            "name": stl_stem,
        }
        if regions_dict:
            stl_geom["regions"] = regions_dict
        geometry_block: dict[str, Any] = {stl_stem: stl_geom}
    else:
        stl_geom = {
            "type": dl.snappy_trisurface_type,  # "triSurfaceMesh"
            "name": stl_stem,
        }
        if regions_dict:
            stl_geom["regions"] = regions_dict
        geometry_block = {stl_file: stl_geom}

    # Add refinement region geometries
    refinement_regions_block: dict[str, Any] = {}
    used_names = {stl_stem.lower()}
    for reg in getattr(model, "refinement_regions", []):
        rid = str(reg.identifier)
        if rid.lower() in used_names:
            raise ValueError(f"Use unique model and refinement region names. Duplicate: {rid}")
        used_names.add(rid.lower())
        bbox = getattr(reg, "bounding_box", None)
        if getattr(reg, "geometry", None) is not None:
            if dl.is_foundation:
                geometry_block[rid] = {
                    "type": dl.snappy_trisurface_type, "file": FoamQuoted(f"{rid}.stl"),
                    "name": rid,
                }
            else:
                geometry_block[f"{rid}.stl"] = {"type": dl.snappy_trisurface_type, "name": rid}
        elif bbox is not None:
            rmin = _pt_tuple(bbox.min_point, scale)
            rmax = _pt_tuple(bbox.max_point, scale)
            geometry_block[rid] = {
                "type": dl.snappy_box_type,
                "min": rmin,
                "max": rmax,
            }
        else:
            raise ValueError(f"Missing refinement geometry for {rid}.")
        mode = str(getattr(reg, "mode", "inside"))
        raw_levels = getattr(reg, "levels", [(1e15, 2)])
        if mode == "distance" and any(
            b[0] <= a[0] or b[1] > a[1] for a, b in zip(raw_levels, raw_levels[1:])
        ):
            raise ValueError(f"{rid}: distances must increase and refinement levels cannot increase.")
        if dl.is_foundation and mode in ("inside", "outside") and raw_levels:
            refinement_regions_block[rid] = {
                "mode": mode,
                "level": int(raw_levels[0][1]),
            }
        else:
            lvl_pairs = [(float(d) * scale if mode == "distance" else float(d), int(lv))
                         for d, lv in raw_levels]
            refinement_regions_block[rid] = {
                "mode": mode,
                "levels": FoamList(lvl_pairs),
            }

    # Surface refinement levels
    surf_regions: dict[str, Any] = {}
    min_global_lvl = 1
    max_global_lvl = 2
    for surf in target_surfaces:
        sid = str(surf.identifier)
        rl = getattr(surf, "refinement_level", (1, 2))
        l0, l1 = int(rl[0]), int(rl[1])
        min_global_lvl = min(min_global_lvl, l0)
        max_global_lvl = max(max_global_lvl, l1)
        surf_regions[sid] = {
            "level": (l0, l1),
            "patchInfo": {"type": _surface_patch_type(surf)},
        }

    refinement_surfaces_block: dict[str, Any] = {
        stl_stem: {
            "level": (min_global_lvl, max_global_lvl),
            "regions": surf_regions,
        }
    }

    # locationInMesh
    loc_pt = getattr(shm, "location_in_mesh", None)
    if loc_pt is not None:
        loc_tuple = _pt_tuple(loc_pt, scale)
    else:
        surf_bounds = (
            _surfaces_bounds_m(model)
            if getattr(model, "study_type", None) == "indoor"
            else None
        )
        if surf_bounds is not None:
            smin, smax = surf_bounds
            loc_tuple = (
                0.5 * (smin[0] + smax[0]),
                0.5 * (smin[1] + smax[1]),
                0.5 * (smin[2] + smax[2]),
            )
        else:
            pmin, pmax = _model_bounds_m(model)
            loc_tuple = (
                pmin[0] + 0.1 * (pmax[0] - pmin[0]),
                pmin[1] + 0.1 * (pmax[1] - pmin[1]),
                pmin[2] + 0.85 * (pmax[2] - pmin[2]),
            )

    explicit_snap = bool(getattr(shm, "explicit_feature_snap", True))
    features_list: list[Any] = []
    if explicit_snap:
        features_list.append({"file": FoamQuoted(emesh_file), "level": max(1, min_global_lvl)})

    castellated_controls: dict[str, Any] = {
        "maxLocalCells": int(getattr(shm, "max_local_cells", 100000)),
        "maxGlobalCells": int(getattr(shm, "max_global_cells", 2000000)),
        "minRefinementCells": int(getattr(shm, "min_refinement_cells", 10)),
        "maxLoadUnbalance": 0.10,
        "nCellsBetweenLevels": int(getattr(shm, "n_cells_between_levels", 3)),
        "features": FoamList(features_list, multiline=bool(features_list)),
        "refinementSurfaces": refinement_surfaces_block,
        "resolveFeatureAngle": float(getattr(shm, "resolve_feature_angle", 30.0)),
        "refinementRegions": refinement_regions_block,
        "locationInMesh": loc_tuple,
        "allowFreeStandingZoneFaces": True,
    }

    snap_controls: dict[str, Any] = {
        "nSmoothPatch": int(getattr(shm, "n_smooth_patch", 3)),
        "tolerance": float(getattr(shm, "snap_tolerance", 2.0)),
        "nSolveIter": int(getattr(shm, "n_solve_iter", 30)),
        "nRelaxIter": int(getattr(shm, "n_relax_iter", 5)),
        "nFeatureSnapIter": int(getattr(shm, "n_feature_snap_iter", 10)),
        "implicitFeatureSnap": not explicit_snap,
        "explicitFeatureSnap": explicit_snap,
        "multiRegionFeatureSnap": True,
    }

    # AddLayers controls
    default_n_layers = int(getattr(layers_cfg, "n_surface_layers", 3)) if layers_cfg else 3
    layer_patches: dict[str, Any] = {}
    for surf in getattr(model, "surfaces", []):
        n_surf_l = int(getattr(surf, "n_surface_layers", 0))
        if n_surf_l > 0:
            layer_patches[str(surf.identifier)] = {"nSurfaceLayers": n_surf_l}
    if add_layers and not layer_patches:
        for surf in getattr(model, "surfaces", []):
            if _bc_patch_type(getattr(surf, "boundary_condition", None)) == "wall":
                layer_patches[str(surf.identifier)] = {"nSurfaceLayers": default_n_layers}

    first_lt = getattr(layers_cfg, "first_layer_thickness", None) if layers_cfg else None
    rel_sizes = bool(getattr(layers_cfg, "relative_sizes", True)) if layers_cfg else True
    add_layers_controls: dict[str, Any] = {
        "relativeSizes": rel_sizes,
        "layers": layer_patches,
        "expansionRatio": float(getattr(layers_cfg, "expansion_ratio", 1.2)) if layers_cfg else 1.2,
    }
    if first_lt is not None:
        add_layers_controls["firstLayerThickness"] = float(first_lt) * (1.0 if rel_sizes else scale)
    else:
        add_layers_controls["finalLayerThickness"] = (
            float(getattr(layers_cfg, "final_layer_thickness", 0.5)) if layers_cfg else 0.5
        )
    add_layers_controls.update(
        {
            "minThickness": float(getattr(layers_cfg, "min_thickness", 0.1)) if layers_cfg else 0.1,
            "nGrow": 0,
            "featureAngle": float(getattr(layers_cfg, "feature_angle", 60.0)) if layers_cfg else 60.0,
            "nRelaxIter": 3,
            "nSmoothSurfaceNormals": 1,
            "nSmoothNormals": 3,
            "nSmoothThickness": 10,
            "maxFaceThicknessRatio": 0.5,
            "maxThicknessToMedialRatio": 0.3,
            "minMedianAxisAngle": 90,
            "nBufferCellsNoExtrude": 0,
            "nLayerIter": int(getattr(layers_cfg, "n_layer_iter", 50)) if layers_cfg else 50,
        }
    )

    qt = getattr(ms, "quality_thresholds", None) if ms is not None else None
    quality_controls: dict[str, Any] = {
        "maxNonOrtho": float(getattr(qt, "max_non_orthogonality", 65.0)) if qt else 65.0,
        "maxBoundarySkewness": 20,
        "maxInternalSkewness": float(getattr(qt, "max_skewness", 4.0)) if qt else 4.0,
        "maxConcave": 80,
        "minVol": float(getattr(qt, "min_volume", 1e-13)) if qt else 1e-13,
        "minTetQuality": 1e-30,
        "minArea": -1,
        "minTwist": 0.02,
        "minDeterminant": 0.001,
        "minFaceWeight": 0.02,
        "minVolRatio": 0.01,
        "minTriangleTwist": -1,
        "nSmoothScale": 4,
        "errorReduction": 0.75,
    }

    data: dict[str, Any] = {
        "castellatedMesh": castellated,
        "snap": snap,
        "addLayers": add_layers,
        "geometry": geometry_block,
        "castellatedMeshControls": castellated_controls,
        "snapControls": snap_controls,
        "addLayersControls": add_layers_controls,
        "meshQualityControls": quality_controls,
        "mergeTolerance": 1e-6,
    }
    return dl.make_file("snappyHexMeshDict", data, location="system")


def build_cfmesh_dict(
    model: Any,
    *,
    dialect: OpenFOAMDialect | str = "esi_v2412",
    surface_file: str | None = None,
) -> FoamFile:
    """Build optional ``system/meshDict`` for cfMesh (``cartesianMesh``)."""
    dl = get_dialect(dialect)
    scale = unit_scale_to_meters(getattr(model, "units", "Meters"))
    ms = getattr(model, "mesh_settings", None)
    cf = getattr(ms, "cf_mesh", None) if ms is not None else None
    layers_cfg = getattr(cf, "layers", None) if cf is not None else None

    sfile = surface_file or f"{dl.geometry_subdir}/{model.identifier}.fms"
    raw_max = getattr(cf, "max_cell_size", None) if cf else None
    raw_min = getattr(cf, "min_cell_size", None) if cf else None
    raw_bnd = getattr(cf, "boundary_cell_size", None) if cf else None
    max_cs = float(raw_max) * scale if raw_max is not None else 1.0 * scale
    min_cs = float(raw_min) * scale if raw_min is not None else 0.25 * max_cs
    bnd_cs = float(raw_bnd) * scale if raw_bnd is not None else 0.5 * max_cs

    local_ref: dict[str, Any] = {}
    for surf in getattr(model, "surfaces", []):
        rl = getattr(surf, "refinement_level", (0, 0))
        lvl = max(int(rl[0]), int(rl[1]))
        if lvl > 0:
            local_ref[str(surf.identifier)] = {"additionalRefinementLevels": lvl}

    obj_ref: dict[str, Any] = {}
    for reg in getattr(model, "refinement_regions", []):
        bbox = getattr(reg, "bounding_box", None)
        if bbox is not None:
            rmin = _pt_tuple(bbox.min_point, scale)
            rmax = _pt_tuple(bbox.max_point, scale)
            center = tuple((a + b) * 0.5 for a, b in zip(rmin, rmax))
            lvl = int(reg.levels[0][1]) if getattr(reg, "levels", None) else 1
            obj_ref[str(reg.identifier)] = {
                "type": "box",
                "cellSize": max_cs / (2 ** max(lvl, 0)),
                "centre": center,
                "lengthX": abs(rmax[0] - rmin[0]),
                "lengthY": abs(rmax[1] - rmin[1]),
                "lengthZ": abs(rmax[2] - rmin[2]),
            }

    data: dict[str, Any] = {
        "surfaceFile": FoamQuoted(sfile),
        "maxCellSize": max_cs,
        "minCellSize": min_cs,
        "boundaryCellSize": bnd_cs,
        "keepCellsIntersectingBoundary": int(
            bool(getattr(cf, "keep_cells_intersecting_boundary", True)) if cf else True
        ),
    }
    if local_ref:
        data["localRefinement"] = local_ref
    if obj_ref:
        data["objectRefinements"] = obj_ref
    if layers_cfg is not None and getattr(layers_cfg, "enabled", False):
        data["boundaryLayers"] = {
            "nLayers": int(getattr(layers_cfg, "n_surface_layers", 3)),
            "thicknessRatio": float(getattr(layers_cfg, "expansion_ratio", 1.2)),
            "maxFirstLayerThickness": float(getattr(layers_cfg, "first_layer_thickness", 0.1) or 0.1) * scale,
        }

    return dl.make_file("meshDict", data, location="system")


def build_decompose_par_dict(
    n_processors: int,
    *,
    method: str = "scotch",
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``system/decomposeParDict``."""
    dl = get_dialect(dialect)
    data: dict[str, Any] = {
        "numberOfSubdomains": max(1, int(n_processors)),
        "method": method,
    }
    return dl.make_file("decomposeParDict", data, location="system")


def write_meshing_files(
    model: Any,
    case_dir: Union[str, Path],
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> dict[str, Path]:
    """Write all meshing dictionaries and STL files required by ``model.mesh_settings``."""
    dl = get_dialect(dialect)
    case_path = Path(case_dir)
    written: dict[str, Path] = {}

    ms = getattr(model, "mesh_settings", None)
    backend = str(getattr(ms, "backend", "blockMesh")) if ms is not None else "blockMesh"
    n_procs = int(getattr(ms, "n_processors", 1)) if ms is not None else 1

    # Always write blockMeshDict unless pure cfMesh
    if backend != "cfMesh":
        bm_file = build_block_mesh_dict(model, dialect=dl)
        written["blockMeshDict"] = bm_file.write(case_path / "system" / "blockMeshDict")

    if backend in ("snappyHexMesh", "cfMesh") and getattr(model, "surfaces", None):
        stl_name = f"{model.identifier}.stl"
        snappy_surfs = _select_snappy_surfaces(model) if backend == "snappyHexMesh" else None
        written["stl"] = write_grouped_stl(
            model, case_path, dialect=dl, surfaces=snappy_surfs, filename=stl_name
        )

    if backend == "snappyHexMesh":
        stl_name = f"{model.identifier}.stl"
        shm = getattr(ms, "snappy_hex_mesh", None)
        angle = float(getattr(shm, "feature_included_angle", 150.0)) if shm else 150.0
        rel_sf, sf_file = dl.build_surface_features_dict([stl_name], included_angle=angle)
        written[dl.surface_features_dict] = sf_file.write(case_path / rel_sf)

        shm_file = build_snappy_hex_mesh_dict(
            model, dialect=dl, stl_filename=stl_name, surfaces=_select_snappy_surfaces(model)
        )
        for reg in getattr(model, "refinement_regions", []):
            if getattr(reg, "geometry", None) is not None:
                from butterfly.typing import valid_identifier
                rid = valid_identifier(reg.identifier, "refinement region")
                written[f"refinement:{rid}"] = write_grouped_stl(
                    model, case_path, dialect=dl, surfaces=[reg], filename=f"{rid}.stl"
                )
        written["snappyHexMeshDict"] = shm_file.write(case_path / "system" / "snappyHexMeshDict")
    elif backend == "cfMesh":
        cf_file = build_cfmesh_dict(model, dialect=dl)
        written["meshDict"] = cf_file.write(case_path / "system" / "meshDict")

    if n_procs > 1:
        dp_file = build_decompose_par_dict(n_procs, dialect=dl)
        written["decomposeParDict"] = dp_file.write(case_path / "system" / "decomposeParDict")

    return written


# ---------------------------------------------------------------------------
# Live WSL2 meshing execution & checkMesh gating
# ---------------------------------------------------------------------------

def run_meshing(
    case_dir: Union[str, Path],
    *,
    backend: str = "snappyHexMesh",
    n_processors: int = 1,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    config: WSLConfig | None = None,
    run_surface_features: bool = True,
    run_check_mesh: bool = True,
    cleanup_staged: bool = True,
    stream_callback: Callable[[str], None] | None = None,
    timeout: float | None = None,
    quality_thresholds: Any | None = None,
    return_core_report: bool = True,
    monitor: ExecutionMonitor | None = None,
) -> Any:
    """Execute the OpenFOAM meshing pipeline inside WSL2 and parse ``checkMesh``.

    Runs:
    - ``blockMesh``
    - ``surfaceFeatures`` (or ESI ``surfaceFeatureExtract``) + ``snappyHexMesh -overwrite``
      (serial or parallel via ``decomposePar`` + ``mpirun`` + ``reconstructPar``)
    - OR ``cartesianMesh`` (when ``backend == "cfMesh"``)
    - ``checkMesh`` -> parsed into ``butterfly.mesh.MeshQualityReport`` (or :class:`ParsedCheckMesh`).
    """
    dl = get_dialect(dialect)
    cfg = config or WSLConfig()
    win_case = Path(case_dir).resolve()

    if monitor is not None:
        stages: list[StageInfo] = []
        if backend == "cfMesh":
            stages.append(StageInfo("cartesianMesh", "cartesianMesh"))
        else:
            stages.append(StageInfo("blockMesh", "blockMesh"))
            if backend == "snappyHexMesh":
                if run_surface_features:
                    stages.append(StageInfo("surfaceFeatures", dl.surface_features_cmd))
                stages.append(StageInfo("snappyHexMesh", "snappyHexMesh"))
        if run_check_mesh:
            stages.append(StageInfo("checkMesh", "checkMesh"))
        if cfg.stage_to_linux:
            stages.append(StageInfo("sync", "WSL2 Sync"))
        monitor.configure_stages(stages)

    cmd_kw = monitor_command_kwargs(monitor, stream_callback)
    stage_kw = monitor_stage_kwargs(monitor, cfg)

    def _run_stage(
        stage_name: str,
        cmd: str,
        *,
        run_dir: str,
        log_file: Path,
        check: bool = True,
    ) -> Any:
        if monitor is not None:
            monitor.mark_stage_start(stage_name)
        try:
            res = run_command(
                cmd,
                cwd=run_dir,
                config=cfg,
                log_file=log_file,
                timeout=timeout,
                check=check,
                **cmd_kw,
            )
            if monitor is not None:
                if res.ok or not check:
                    monitor.mark_stage_done(stage_name)
                else:
                    monitor.mark_stage_failed(stage_name)
            return res
        except Exception:
            if monitor is not None:
                monitor.mark_stage_failed(stage_name)
            raise

    with staged_case(win_case, config=cfg, sync_back=True, cleanup=cleanup_staged, **stage_kw) as run_dir:
        stopped_early = False
        if backend == "cfMesh":
            _run_stage(
                "cartesianMesh",
                "cartesianMesh",
                run_dir=run_dir,
                log_file=win_case / "log.cartesianMesh",
                check=True,
            )
        else:
            _run_stage(
                "blockMesh",
                "blockMesh",
                run_dir=run_dir,
                log_file=win_case / "log.blockMesh",
                check=True,
            )

            if backend == "snappyHexMesh":
                if monitor is not None and monitor.should_stop_after("blockMesh"):
                    stopped_early = True
                else:
                    if run_surface_features:
                        _run_stage(
                            "surfaceFeatures",
                            dl.surface_features_cmd,
                            run_dir=run_dir,
                            log_file=win_case / f"log.{dl.surface_features_cmd}",
                            check=True,
                        )
                        if monitor is not None and monitor.should_stop_after("surfaceFeatures"):
                            stopped_early = True

                    if not stopped_early:
                        if monitor is not None:
                            monitor.mark_stage_start("snappyHexMesh")
                        try:
                            if n_processors > 1:
                                run_command(
                                    "decomposePar -force",
                                    cwd=run_dir,
                                    config=cfg,
                                    log_file=win_case / "log.decomposePar.mesh",
                                    timeout=timeout,
                                    check=True,
                                    **cmd_kw,
                                )
                                run_command(
                                    f"mpirun -np {int(n_processors)} snappyHexMesh -parallel -overwrite",
                                    cwd=run_dir,
                                    config=cfg,
                                    log_file=win_case / "log.snappyHexMesh",
                                    timeout=timeout,
                                    check=True,
                                    **cmd_kw,
                                )
                                recon_cmd = "reconstructPar -constant" if dl.is_foundation else "reconstructParMesh -constant"
                                run_command(
                                    recon_cmd,
                                    cwd=run_dir,
                                    config=cfg,
                                    log_file=win_case / "log.reconstructPar.mesh",
                                    timeout=timeout,
                                    check=True,
                                    **cmd_kw,
                                )
                            else:
                                run_command(
                                    "snappyHexMesh -overwrite",
                                    cwd=run_dir,
                                    config=cfg,
                                    log_file=win_case / "log.snappyHexMesh",
                                    timeout=timeout,
                                    check=True,
                                    **cmd_kw,
                                )
                            if monitor is not None:
                                monitor.mark_stage_done("snappyHexMesh")
                        except Exception:
                            if monitor is not None:
                                monitor.mark_stage_failed("snappyHexMesh")
                            raise

        parsed = ParsedCheckMesh(passed=True)
        if run_check_mesh and not (monitor is not None and monitor.abort_requested):
            cm_res = _run_stage(
                "checkMesh",
                "checkMesh",
                run_dir=run_dir,
                log_file=win_case / "log.checkMesh",
                check=False,
            )
            max_no = float(getattr(quality_thresholds, "max_non_orthogonality", 70.0)) if quality_thresholds else 70.0
            max_sk = float(getattr(quality_thresholds, "max_skewness", 4.0)) if quality_thresholds else 4.0
            max_ar = float(getattr(quality_thresholds, "max_aspect_ratio", 1000.0)) if quality_thresholds else 1000.0
            parsed = parse_check_mesh(
                cm_res.stdout + "\n" + cm_res.stderr,
                max_non_ortho_limit=max_no,
                max_skewness_limit=max_sk,
                max_aspect_ratio_limit=max_ar,
            )

        # If user armed [S] Stop After Stage during meshing (including blockMesh-only
        # or during snappyHexMesh/checkMesh), record stage_stopped="meshing" so callers
        # such as BF Run OpenFOAM skip launching the solver!
        if monitor is not None and monitor.stop_after_stage and not monitor.stage_stopped:
            monitor.should_stop_after("meshing")

    return parsed.to_mesh_quality_report() if return_core_report else parsed


def build_check_mesh_command(
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    time: str | None = None,
    region: str | None = None,
    all_geometry: bool = False,
    all_topology: bool = False,
    write_sets: bool = True,
    non_ortho_threshold: float = 70.0,
    skew_threshold: float = 4.0,
) -> list[str]:
    """Build dialect-exact ``checkMesh`` CLI arguments for Foundation v13 or ESI."""
    dl = get_dialect(dialect)
    cmd: list[str] = ["checkMesh"]
    if all_geometry:
        cmd.append("-allGeometry")
    if all_topology:
        cmd.append("-allTopology")
    if dl.is_foundation:
        cmd.extend(["-nonOrthThreshold", f"{float(non_ortho_threshold):g}"])
        cmd.extend(["-skewThreshold", f"{float(skew_threshold):g}"])
        if write_sets:
            cmd.extend(["-writeSets", "-writeSurfaces"])
    else:
        if write_sets:
            cmd.extend(["-writeSets", "vtk"])
    if time is not None:
        cmd.extend(["-time", str(time)])
    if region:
        cmd.extend(["-region", str(region)])
    return cmd


def run_check_mesh(
    case_dir: Union[str, Path],
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    config: WSLConfig | None = None,
    time: str | None = None,
    region: str | None = None,
    all_geometry: bool = False,
    all_topology: bool = False,
    write_sets: bool = True,
    non_ortho_threshold: float = 70.0,
    skew_threshold: float = 4.0,
    max_aspect_ratio: float = 1000.0,
    parse_log_only: bool = False,
    include_set_geometry: bool = True,
    max_set_faces: int = 20000,
    cleanup_staged: bool = True,
    stream_callback: Callable[[str], None] | None = None,
    timeout: float | None = None,
) -> dict[str, Any]:
    """Run ``checkMesh`` (or parse an existing ``log.checkMesh``) and extract failed-set geometry.

    With ``parse_log_only=True``, read the existing log and failed sets locally.
    Named regions use the same log.checkMesh.<region> convention as foamMultiRun.
    """
    dl = get_dialect(dialect)
    win_case = Path(case_dir).resolve()
    if region:
        from butterfly.typing import valid_identifier
        region = valid_identifier(region, "region")
    log_path = win_case / (f"log.checkMesh.{region}" if region else "log.checkMesh")

    if parse_log_only:
        if not log_path.is_file():
            raise FileNotFoundError(
                f"Existing checkMesh log not found at '{log_path}'. "
                "Run checkMesh first or disable parse_log_only."
            )
        log_text = log_path.read_text(encoding="utf-8", errors="replace")
    else:
        cfg = config or WSLConfig()
        cmd_tokens = build_check_mesh_command(
            dialect=dl,
            time=time,
            region=region,
            all_geometry=all_geometry,
            all_topology=all_topology,
            write_sets=write_sets,
            non_ortho_threshold=non_ortho_threshold,
            skew_threshold=skew_threshold,
        )
        cmd_str = shlex.join(cmd_tokens)
        with staged_case(win_case, config=cfg, sync_back=True, cleanup=cleanup_staged) as run_dir:
            cm_res = run_command(
                cmd_str,
                cwd=run_dir,
                config=cfg,
                log_file=log_path,
                stream_callback=stream_callback,
                timeout=timeout,
                check=False,
            )
            log_text = cm_res.stdout + "\n" + cm_res.stderr

    parsed = parse_check_mesh(
        log_text,
        max_non_ortho_limit=float(non_ortho_threshold),
        max_skewness_limit=float(skew_threshold),
        max_aspect_ratio_limit=float(max_aspect_ratio),
    )

    # Extract failed-set metadata / geometry from polyMesh/sets (after sync-back)
    failed_sets: dict[str, Any] = {}
    pm_dir: Path | None = None
    try:
        pm_dir = resolve_polymesh_dir(win_case, time=time, region=region)
    except FileNotFoundError:
        pm_dir = None

    has_sets_dir = pm_dir is not None and (pm_dir / "sets").is_dir() and any((pm_dir / "sets").iterdir())
    if include_set_geometry and has_sets_dir:
        pm = read_poly_mesh(
            win_case,
            time=time,
            region=region,
            load_owner_neighbour=True,
            load_sets=True,
        )
        for set_name in pm.sets:
            failed_sets[set_name] = pm.extract_set_geometry(
                set_name, max_faces=max_set_faces
            )
    elif not include_set_geometry and has_sets_dir and pm_dir is not None:
        for set_name, mset in _load_mesh_sets(pm_dir).items():
            failed_sets[set_name] = {
                "name": mset.name,
                "class": mset.set_class,
                "count": len(mset.indices),
            }

    # Preserve any sets reported in checkMesh stdout even if not written to disk
    for set_name, count in parsed.failed_sets.items():
        if set_name not in failed_sets:
            failed_sets[set_name] = {
                "name": set_name,
                "class": "unknown",
                "count": count,
            }

    bbox = (
        {"min": list(parsed.bounding_box_min), "max": list(parsed.bounding_box_max)}
        if parsed.bounding_box_min is not None and parsed.bounding_box_max is not None
        else None
    )

    return {
        "type": "CheckMeshResult",
        "quality": parsed.to_dict(),
        "bounding_box": bbox,
        "internal_faces": parsed.internal_faces,
        "faces_per_cell": parsed.faces_per_cell,
        "boundary_patches": parsed.boundary_patches,
        "n_severely_non_orthogonal": parsed.n_severely_non_orthogonal,
        "min_face_area": parsed.min_face_area,
        "max_face_area": parsed.max_face_area,
        "max_volume": parsed.max_volume,
        "total_volume": parsed.total_volume,
        "recommended_non_ortho_correctors": parsed.recommended_non_orthogonal_correctors,
        "failed_sets": failed_sets,
        "log_file": str(log_path) if log_path.is_file() else None,
    }
