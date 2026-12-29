"""Pure-Python parsers for OpenFOAM ``foamPostProcess`` / ``postProcess`` outputs.

Supports:
- ``sets`` point clouds in ``raw``, ``csv``, and ``xy`` formats (both Foundation v13 and ESI).
- Index-preserving point alignment with explicit ``NaN`` fill for out-of-domain points
  (eliminating legacy Butterfly pre-run probe index shifts and crashes).
- Legacy ASCII VTK ``POLYDATA`` meshes (``cutPlane``/``cuttingPlane``, ``isoSurface``,
  ``patch`` surfaces, and ``streamlines`` polylines) with zero binary VTK dependency.
- OpenFOAM ``raw`` surface outputs and ``surfaceFieldValue`` balance ``.dat`` files.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
import re
from typing import Any, Mapping, Sequence, Union


Point3 = tuple[float, float, float]
Vector3 = tuple[float, float, float]
FieldValue = Union[float, Vector3]

_SENTINEL_LIMIT = 1e100
_NAN_SCALAR = float("nan")
_NAN_VECTOR: Vector3 = (float("nan"), float("nan"), float("nan"))


def _is_invalid_number(val: float) -> bool:
    return math.isnan(val) or math.isinf(val) or abs(val) >= _SENTINEL_LIMIT


def _is_finite_point(pt: Sequence[float]) -> bool:
    return len(pt) == 3 and all(
        isinstance(c, (int, float)) and not _is_invalid_number(float(c)) for c in pt
    )


def _sanitize_scalar(val: float) -> float:
    return _NAN_SCALAR if _is_invalid_number(val) else float(val)


def _sanitize_vector(vec: Sequence[float]) -> Vector3:
    if len(vec) != 3 or any(_is_invalid_number(v) for v in vec):
        return _NAN_VECTOR
    return (float(vec[0]), float(vec[1]), float(vec[2]))


def _json_scalar_or_vector(val: Any) -> Any:
    """Convert a scalar or 3-vector field value to RFC 8259 JSON-safe value (non-finite -> None)."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        fval = float(val)
        return None if _is_invalid_number(fval) else fval
    if isinstance(val, (list, tuple)):
        if len(val) == 0:
            return None
        out: list[float] = []
        for comp in val:
            if comp is None or not isinstance(comp, (int, float)):
                return None
            fc = float(comp)
            if _is_invalid_number(fc):
                return None
            out.append(fc)
        return out
    return val


def _coerce_finite_time_step(time_step: float | str | None) -> float | None:
    if time_step is None:
        return None
    try:
        val = float(time_step)
    except (TypeError, ValueError):
        return None
    return None if _is_invalid_number(val) else val


@dataclass
class SampledSetData:
    """Raw parsed point coordinates and field arrays from a ``sets`` output file."""

    points: list[Point3] = field(default_factory=list)
    fields: dict[str, list[FieldValue]] = field(default_factory=dict)


@dataclass
class AlignedProbeData:
    """Index-preserving probe result aligned 1-to-1 with requested query points."""

    points: list[Point3]
    fields: dict[str, list[FieldValue]]
    out_of_domain_indices: list[int] = field(default_factory=list)

    @property
    def n_points(self) -> int:
        return len(self.points)

    @property
    def n_valid(self) -> int:
        return len(self.points) - len(self.out_of_domain_indices)


@dataclass
class ParsedVTKPolyData:
    """Parsed ASCII VTK POLYDATA (surface mesh or streamline polylines)."""

    points: list[Point3] = field(default_factory=list)
    faces: list[tuple[int, ...]] = field(default_factory=list)
    lines: list[tuple[int, ...]] = field(default_factory=list)
    point_data: dict[str, list[FieldValue]] = field(default_factory=dict)
    cell_data: dict[str, list[FieldValue]] = field(default_factory=dict)
    vertices: list[tuple[int, ...]] = field(default_factory=list)
    time_step: float | None = None

    def to_streamline_dict(
        self,
        *,
        identifier: str | None = None,
        time_step: float | str | None = None,
    ) -> dict[str, Any]:
        """Serialize streamline polylines and point/cell fields to RFC 8259 JSON dict.

        Guarantees:
        - Every coordinate in ``points`` is strictly finite ``[x, y, z]``.
        - Every polyline in ``lines`` has ``>= 2`` valid remapped point indices.
        - Polylines split cleanly around any non-finite or out-of-range vertices
          without bridging across gaps.
        - ``point_data`` arrays stay 1:1 aligned with ``points`` (non-finite -> ``None``).
        - ``cell_data`` arrays stay 1:1 aligned with ``lines`` (non-finite -> ``None``).
        """
        eff_time = _coerce_finite_time_step(
            self.time_step if time_step is None else time_step
        )

        # 1. Keep only finite 3D points and track old -> new index map
        old_to_new: dict[int, int] = {}
        valid_pt_indices: list[int] = []
        clean_points: list[list[float]] = []
        for idx, pt in enumerate(self.points):
            if _is_finite_point(pt):
                old_to_new[idx] = len(clean_points)
                valid_pt_indices.append(idx)
                clean_points.append([float(pt[0]), float(pt[1]), float(pt[2])])

        # 2. Remap lines, collapse consecutive duplicate indices, split around invalid vertices
        clean_lines: list[list[int]] = []
        line_source_indices: list[int] = []
        for orig_line_idx, raw_line in enumerate(self.lines):
            segment: list[int] = []
            for raw_vi in raw_line:
                new_vi = old_to_new.get(raw_vi)
                if new_vi is None:
                    if len(segment) >= 2:
                        clean_lines.append(segment)
                        line_source_indices.append(orig_line_idx)
                    segment = []
                    continue
                if not segment or segment[-1] != new_vi:
                    segment.append(new_vi)
            if len(segment) >= 2:
                clean_lines.append(segment)
                line_source_indices.append(orig_line_idx)

        # 3. Map point_data 1:1 to clean_points with RFC 8259 finite/None sanitization
        clean_point_data: dict[str, list[Any]] = {}
        n_orig_pts = len(self.points)
        for fname, vals in self.point_data.items():
            if len(vals) == n_orig_pts:
                mapped = [_json_scalar_or_vector(vals[idx]) for idx in valid_pt_indices]
            elif len(vals) == len(clean_points):
                mapped = [_json_scalar_or_vector(v) for v in vals]
            else:
                raise ValueError(
                    f"Streamline POINT_DATA field {fname!r} length ({len(vals)}) "
                    f"does not match POINTS count ({n_orig_pts})."
                )
            clean_point_data[str(fname)] = mapped

        # 4. Map cell_data 1:1 to clean_lines (accounting for optional leading VERTICES)
        clean_cell_data: dict[str, list[Any]] = {}
        n_orig_lines = len(self.lines)
        vert_offset = len(self.vertices)
        for fname, vals in self.cell_data.items():
            if n_orig_lines == 0:
                if len(vals) == 0:
                    clean_cell_data[str(fname)] = []
                continue
            if len(vals) == n_orig_lines:
                line_vals = vals
            elif vert_offset > 0 and len(vals) >= vert_offset + n_orig_lines:
                line_vals = vals[vert_offset : vert_offset + n_orig_lines]
            else:
                raise ValueError(
                    f"Streamline CELL_DATA field {fname!r} length ({len(vals)}) "
                    f"does not match LINES count ({n_orig_lines})."
                )
            clean_cell_data[str(fname)] = [
                _json_scalar_or_vector(line_vals[orig_idx])
                for orig_idx in line_source_indices
            ]

        payload: dict[str, Any] = {
            "type": "StreamlineResult",
            "identifier": str(identifier) if identifier is not None else "",
            "time_step": eff_time,
            "points": clean_points,
            "lines": clean_lines,
            "point_data": clean_point_data,
            "cell_data": clean_cell_data,
        }
        return payload


# ---------------------------------------------------------------------------
# OpenFOAM `sets` (`csv` / `raw` / `xy`) parsing
# ---------------------------------------------------------------------------

def _infer_field_names_from_filename(
    filename: str, set_name: str | None = None
) -> list[str]:
    """Infer field names from OpenFOAM ``sets`` filename like ``cloud_p_U.xy``."""
    stem = Path(filename).stem
    if set_name and stem.startswith(set_name + "_"):
        rest = stem[len(set_name) + 1 :]
    elif "_" in stem:
        rest = stem.split("_", 1)[1]
    else:
        return [stem]
    return [part for part in rest.split("_") if part]


def _group_columns_into_fields(
    col_names: list[str], rows: list[list[float]]
) -> tuple[list[Point3], dict[str, list[FieldValue]]]:
    """Group coordinate columns (x, y, z) and scalar/vector columns (U_x/U_y/U_z)."""
    # Find x, y, z indices
    lower_cols = [c.lower() for c in col_names]
    if len(col_names) >= 3 and lower_cols[0] == "x" and lower_cols[1] == "y" and lower_cols[2] == "z":
        coord_idx = (0, 1, 2)
        start_col = 3
    else:
        coord_idx = (0, 1, 2)
        start_col = 3

    points: list[Point3] = [
        (row[coord_idx[0]], row[coord_idx[1]], row[coord_idx[2]]) for row in rows
    ]

    fields: dict[str, list[FieldValue]] = {}
    i = start_col
    while i < len(col_names):
        name = col_names[i]
        # Check for vector triplet: `<F>_x`, `<F>_y`, `<F>_z` or `<F>x`, `<F>y`, `<F>z` or `<F>_0`, `<F>_1`, `<F>_2`
        if i + 2 < len(col_names):
            c0, c1, c2 = col_names[i], col_names[i + 1], col_names[i + 2]
            vec_base: str | None = None
            for sx, sy, sz in (("_x", "_y", "_z"), ("_0", "_1", "_2"), ("x", "y", "z")):
                if c0.endswith(sx) and c1.endswith(sy) and c2.endswith(sz):
                    b0 = c0[: -len(sx)]
                    b1 = c1[: -len(sy)]
                    b2 = c2[: -len(sz)]
                    if b0 and b0 == b1 == b2:
                        vec_base = b0
                        break
            if vec_base is not None:
                fields[vec_base] = [
                    _sanitize_vector((row[i], row[i + 1], row[i + 2])) for row in rows
                ]
                i += 3
                continue

        fields[name] = [_sanitize_scalar(row[i]) for row in rows]
        i += 1

    return points, fields


def parse_sets_csv(text: str, *, set_name: str | None = None, filename: str = "") -> SampledSetData:
    """Parse an OpenFOAM ``setFormat csv`` output file."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return SampledSetData()

    header_line = lines[0].lstrip("#").strip()
    sep = "," if "," in header_line else None
    header_tokens = [t.strip() for t in (header_line.split(",") if sep else header_line.split())]

    # Verify if first line is actually a header or already numeric data
    is_header = False
    try:
        float(header_tokens[0])
    except (ValueError, IndexError):
        is_header = True

    data_lines = lines[1:] if is_header else lines
    rows: list[list[float]] = []
    for ln in data_lines:
        if ln.startswith("#"):
            continue
        cleaned = ln.replace("(", " ").replace(")", " ")
        tokens = [t.strip() for t in (cleaned.split(",") if sep else cleaned.split()) if t.strip()]
        if len(tokens) < 4:
            continue
        rows.append([float(t) for t in tokens])

    if not rows:
        return SampledSetData()

    n_cols = len(rows[0])
    if is_header and len(header_tokens) == n_cols:
        col_names = header_tokens
    else:
        inferred = _infer_field_names_from_filename(filename, set_name=set_name)
        n_val_cols = n_cols - 3
        col_names = ["x", "y", "z"]
        if len(inferred) == 1 and n_val_cols == 3:
            f = inferred[0]
            col_names.extend([f"{f}_x", f"{f}_y", f"{f}_z"])
        elif len(inferred) == n_val_cols:
            col_names.extend(inferred)
        else:
            col_names.extend([f"col_{k}" for k in range(n_val_cols)])

    points, fields = _group_columns_into_fields(col_names, rows)
    return SampledSetData(points=points, fields=fields)


def parse_sets_raw(text: str, *, set_name: str | None = None, filename: str = "") -> SampledSetData:
    """Parse an OpenFOAM ``setFormat raw`` or ``.xy`` output file.

    Handles Foundation v13 ``raw`` format::

        # x y z U
        0.5 0.5 0.5 1.2 0.0 0.0

    as well as ``# x y z p`` and multi-field headers ``# x y z p k epsilon``.
    """
    header_tokens: list[str] | None = None
    rows: list[list[float]] = []

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            tokens = stripped.lstrip("#").strip().split()
            if tokens and tokens[0].lower() == "x":
                header_tokens = tokens
            continue
        cleaned = stripped.replace("(", " ").replace(")", " ")
        parts = cleaned.split()
        if len(parts) < 4:
            continue
        try:
            rows.append([float(p) for p in parts])
        except ValueError:
            continue

    if not rows:
        return SampledSetData()

    n_cols = len(rows[0])
    n_val_cols = n_cols - 3
    if header_tokens and len(header_tokens) == n_cols:
        col_names = header_tokens
    elif header_tokens and len(header_tokens) >= 4:
        # e.g. `# x y z U` with 6 numeric columns -> U is a 3-vector!
        field_names = header_tokens[3:]
        col_names = ["x", "y", "z"]
        if len(field_names) == 1 and n_val_cols == 3:
            f = field_names[0]
            col_names.extend([f"{f}_x", f"{f}_y", f"{f}_z"])
        else:
            # Assign 3 columns to known vector field names (U, UMean, gradU, etc.)
            remaining_cols = n_val_cols
            remaining_fields = len(field_names)
            for fname in field_names:
                remaining_fields -= 1
                is_vec = (
                    fname in ("U", "UMean", "vorticity", "wallShearStress", "gradP")
                    and remaining_cols - 3 >= remaining_fields
                )
                if is_vec:
                    col_names.extend([f"{fname}_x", f"{fname}_y", f"{fname}_z"])
                    remaining_cols -= 3
                else:
                    col_names.append(fname)
                    remaining_cols -= 1
    else:
        inferred = _infer_field_names_from_filename(filename, set_name=set_name)
        col_names = ["x", "y", "z"]
        if len(inferred) == 1 and n_val_cols == 3:
            f = inferred[0]
            col_names.extend([f"{f}_x", f"{f}_y", f"{f}_z"])
        elif len(inferred) == n_val_cols:
            col_names.extend(inferred)
        else:
            col_names.extend([f"col_{k}" for k in range(n_val_cols)])

    points, fields = _group_columns_into_fields(col_names, rows)
    return SampledSetData(points=points, fields=fields)


def parse_sets_file(
    path: Union[str, Path], *, set_name: str | None = None
) -> SampledSetData:
    """Auto-detect and parse a ``sets`` output file (``.csv``, ``.xy``, ``.raw``)."""
    p = Path(path)
    text = p.read_text(encoding="utf-8", errors="replace")
    if p.suffix.lower() == ".csv":
        return parse_sets_csv(text, set_name=set_name, filename=p.name)
    return parse_sets_raw(text, set_name=set_name, filename=p.name)


def parse_sets_directory(
    directory: Union[str, Path], *, set_name: str | None = None
) -> SampledSetData:
    """Parse and merge all field files for a sampled set in a postProcessing time folder.

    OpenFOAM frequently writes scalar fields into one file (``cloud_p_k.xy``) and
    vector fields into another (``cloud_U.xy``). This merges them cleanly by coordinates.
    """
    folder = Path(directory)
    if not folder.is_dir():
        raise FileNotFoundError(f"Post-processing output directory not found: {folder}")

    candidates = sorted(
        p
        for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in (".xy", ".csv", ".raw")
    )
    if set_name:
        filtered = [p for p in candidates if p.stem.startswith(set_name)]
        if filtered:
            candidates = filtered

    # Fallback: support legacy ASCII VTK point sets if user configured setFormat='vtk'
    if not candidates:
        vtk_candidates = sorted(
            p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".vtk"
        )
        if set_name:
            vtk_filtered = [p for p in vtk_candidates if p.stem.startswith(set_name)]
            if vtk_filtered:
                vtk_candidates = vtk_filtered
        if vtk_candidates:
            merged_vtk = SampledSetData()
            for vpath in vtk_candidates:
                parsed_vtk = parse_ascii_vtk_file(vpath)
                if not parsed_vtk.points:
                    continue
                vtk_sample = SampledSetData(
                    points=list(parsed_vtk.points),
                    fields=dict(parsed_vtk.point_data),
                )
                if not merged_vtk.points:
                    merged_vtk.points = vtk_sample.points
                    merged_vtk.fields.update(vtk_sample.fields)
                elif vtk_sample.points == merged_vtk.points:
                    merged_vtk.fields.update(vtk_sample.fields)
                else:
                    aligned = align_samples_to_query_points(merged_vtk.points, vtk_sample)
                    merged_vtk.fields.update(aligned.fields)
            return merged_vtk

        other_files = sorted(p.name for p in folder.iterdir() if p.is_file())
        if other_files:
            raise ValueError(
                f"Unsupported sampled sets format in {folder}: found {other_files[:10]} "
                f"(expected '.raw', '.xy', '.csv', or legacy ASCII '.vtk')."
            )

    merged = SampledSetData()
    for path in candidates:
        parsed = parse_sets_file(path, set_name=set_name)
        if not parsed.points:
            continue
        if not merged.points:
            merged.points = parsed.points
            merged.fields.update(parsed.fields)
        elif parsed.points == merged.points:
            merged.fields.update(parsed.fields)
        else:
            # Align secondary file onto merged points if counts differ
            aligned = align_samples_to_query_points(merged.points, parsed)
            merged.fields.update(aligned.fields)

    return merged


# ---------------------------------------------------------------------------
# Index-preserving query-point alignment with NaN fill for out-of-domain points
# ---------------------------------------------------------------------------

def align_samples_to_query_points(
    query_points: Sequence[Sequence[float]],
    sampled: SampledSetData,
    *,
    tolerance: float = 1e-3,
    expected_fields: Mapping[str, str] | None = None,
) -> AlignedProbeData:
    """Align OpenFOAM ``sets`` output back onto original query point indices [0..N-1].

    Any query point omitted by OpenFOAM (e.g. outside the mesh or inside a building
    solid) receives ``NaN`` (scalar) or ``(NaN, NaN, NaN)`` (vector) at its exact
    original index, and its index is recorded in ``out_of_domain_indices``.

    Parameters
    ----------
    query_points:
        Original ordered probe coordinates ``[(x, y, z), ...]``.
    sampled:
        Parsed OpenFOAM ``sets`` output.
    tolerance:
        Maximum Euclidean distance (m) to consider a sampled point a match.
    expected_fields:
        Optional mapping ``{field_name: "scalar" | "vector"}`` used when zero
        points were inside the domain so field keys are still preserved as NaNs.
    """
    q_pts: list[Point3] = [(float(p[0]), float(p[1]), float(p[2])) for p in query_points]
    n_q = len(q_pts)

    # Determine field names and whether each is scalar or vector
    field_kinds: dict[str, str] = {}
    if expected_fields:
        field_kinds.update(expected_fields)
    for fname, vals in sampled.fields.items():
        if vals and isinstance(vals[0], tuple):
            field_kinds[fname] = "vector"
        else:
            field_kinds.setdefault(fname, "scalar")

    aligned_fields: dict[str, list[FieldValue]] = {
        fname: [(_NAN_VECTOR if kind == "vector" else _NAN_SCALAR) for _ in range(n_q)]
        for fname, kind in field_kinds.items()
    }

    if not sampled.points:
        return AlignedProbeData(
            points=q_pts,
            fields=aligned_fields,
            out_of_domain_indices=list(range(n_q)),
        )

    # Spatial grid hash for fast O(N) lookup even for 100k+ probe points
    cell_size = max(tolerance * 2.0, 1e-6)
    inv_cell = 1.0 / cell_size
    grid: dict[tuple[int, int, int], list[int]] = {}
    for s_idx, (sx, sy, sz) in enumerate(sampled.points):
        key = (
            int(math.floor(sx * inv_cell)),
            int(math.floor(sy * inv_cell)),
            int(math.floor(sz * inv_cell)),
        )
        grid.setdefault(key, []).append(s_idx)

    tol_sq = tolerance * tolerance
    out_of_domain: list[int] = []
    matches = []
    owners = {}

    for q_idx, (qx, qy, qz) in enumerate(q_pts):
        gx = int(math.floor(qx * inv_cell))
        gy = int(math.floor(qy * inv_cell))
        gz = int(math.floor(qz * inv_cell))

        best_idx = -1
        best_d2 = tol_sq
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    bucket = grid.get((gx + dx, gy + dy, gz + dz))
                    if not bucket:
                        continue
                    for s_idx in bucket:
                        sx, sy, sz = sampled.points[s_idx]
                        d2 = (qx - sx) ** 2 + (qy - sy) ** 2 + (qz - sz) ** 2
                        if d2 <= best_d2:
                            best_d2 = d2
                            best_idx = s_idx

        matches.append(best_idx)
        if best_idx < 0:
            continue
        # A probe just inside a wall must not borrow the adjacent fluid
        # sample merely because both are within the coordinate tolerance.
        # True duplicate probes at the same location may share a reading.
        previous = owners.get(best_idx)
        if previous is None or best_d2 < previous[0]:
            owners[best_idx] = (best_d2, q_pts[q_idx])
        elif best_d2 == previous[0] and previous[1] != q_pts[q_idx]:
            # Rounding left two equally close, distinct locations.
            owners[best_idx] = (best_d2, None)

    for q_idx, best_idx in enumerate(matches):
        if best_idx < 0 or owners[best_idx][1] != q_pts[q_idx]:
            out_of_domain.append(q_idx)
            continue

        any_valid = False
        for fname, vals in sampled.fields.items():
            val = vals[best_idx]
            aligned_fields[fname][q_idx] = val
            if isinstance(val, tuple):
                if not any(math.isnan(c) for c in val):
                    any_valid = True
            elif not math.isnan(val):
                any_valid = True
        if sampled.fields and not any_valid:
            out_of_domain.append(q_idx)

    return AlignedProbeData(
        points=q_pts,
        fields=aligned_fields,
        out_of_domain_indices=out_of_domain,
    )


# ---------------------------------------------------------------------------
# Pure-Python Legacy ASCII VTK POLYDATA parser
# ---------------------------------------------------------------------------

_UNSUPPORTED_XML_VTK_SUFFIXES = (".vtp", ".vtu", ".vts", ".vtr", ".vti", ".pvd")


def _parse_vtk_cell_connectivity(
    lines: list[str],
    idx: int,
    n_cells: int,
    total_size: int,
    section_name: str,
) -> tuple[list[tuple[int, ...]], int]:
    """Parse VTK legacy (count + indices) OR VTK 5.1 (OFFSETS + CONNECTIVITY) cells."""
    n_lines = len(lines)

    def _next_non_empty(pos: int) -> int:
        while pos < n_lines and not lines[pos].strip():
            pos += 1
        return pos

    def _read_ints(pos: int, count: int, label: str) -> tuple[list[int], int]:
        vals: list[int] = []
        while pos < n_lines and len(vals) < count:
            ln = lines[pos].strip()
            pos += 1
            if not ln:
                continue
            try:
                vals.extend(int(t) for t in ln.split())
            except ValueError as exc:
                raise ValueError(
                    f"Invalid integer token in VTK {label} section: {ln!r}"
                ) from exc
        if len(vals) < count:
            raise ValueError(
                f"Truncated VTK {label} section: expected {count} integers, got {len(vals)}."
            )
        return vals[:count], pos

    if n_cells == 0 and total_size == 0:
        return [], idx

    probe = _next_non_empty(idx)
    if probe < n_lines and lines[probe].strip().upper().startswith("OFFSETS"):
        # VTK 5.1 legacy ASCII format:
        #   POLYGONS <n_offsets> <n_connectivity>
        #   OFFSETS <type>       (<n_offsets> ints, where num_cells = n_offsets - 1)
        #   CONNECTIVITY <type>  (<n_connectivity> ints)
        offsets, pos = _read_ints(probe + 1, n_cells, f"{section_name} OFFSETS")
        pos = _next_non_empty(pos)
        if pos >= n_lines or not lines[pos].strip().upper().startswith("CONNECTIVITY"):
            raise ValueError(
                f"Malformed VTK 5.1 {section_name} section: expected CONNECTIVITY after OFFSETS."
            )
        n_conn = offsets[-1] if offsets else total_size
        conn, pos = _read_ints(pos + 1, n_conn, f"{section_name} CONNECTIVITY")
        cells: list[tuple[int, ...]] = []
        for c_idx in range(max(0, len(offsets) - 1)):
            start = offsets[c_idx]
            end = offsets[c_idx + 1]
            if start < 0 or end < start or end > len(conn):
                raise ValueError(
                    f"Invalid VTK 5.1 {section_name} offset slice [{start}:{end}] for {len(conn)} entries."
                )
            cells.append(tuple(conn[start:end]))
        return cells, pos

    # Classic legacy VTK format: n_cells records totaling total_size ints
    nums, pos = _read_ints(idx, total_size, section_name)
    cells = []
    cursor = 0
    for _ in range(n_cells):
        if cursor >= len(nums):
            raise ValueError(
                f"Truncated VTK {section_name} section: expected {n_cells} entries, decoded {len(cells)}."
            )
        k = nums[cursor]
        cursor += 1
        if k < 0 or cursor + k > len(nums):
            raise ValueError(
                f"Malformed VTK {section_name} cell entry: vertex count {k} exceeds remaining data."
            )
        cells.append(tuple(nums[cursor : cursor + k]))
        cursor += k
    return cells, pos


def parse_ascii_vtk(text: str) -> ParsedVTKPolyData:
    """Parse an OpenFOAM legacy ASCII VTK ``POLYDATA`` file (surfaces & streamlines).

    Raises ``ValueError`` with actionable diagnostics for unsupported formats
    (binary VTK, XML VTK ``.vtp``/``.vtu``, non-``POLYDATA`` datasets, missing
    header, or truncated numeric sections) so callers never receive fake empty
    success.
    """
    if not text or not text.strip():
        raise ValueError("Empty VTK input: missing '# vtk DataFile' header.")

    lines = text.splitlines()
    n_lines = len(lines)

    def _next_non_empty(idx: int) -> int:
        while idx < n_lines and not lines[idx].strip():
            idx += 1
        return idx

    # --- Strict header validation (legacy ASCII POLYDATA only) ---
    first_idx = _next_non_empty(0)
    first_line = lines[first_idx].strip()
    if first_line.startswith("<?xml") or first_line.startswith("<VTKFile") or first_line.startswith("<"):
        raise ValueError(
            "Unsupported VTK XML format (.vtp/.vtu): expected legacy ASCII VTK POLYDATA (.vtk). "
            "Configure OpenFOAM surfaceFormat/setFormat to legacy ASCII 'vtk'."
        )
    if not first_line.lower().startswith("# vtk datafile"):
        raise ValueError(
            f"Unsupported or invalid VTK header ({first_line[:60]!r}): "
            "expected '# vtk DataFile Version ...' (legacy ASCII POLYDATA)."
        )

    # Line immediately after header is the title (may be blank in legacy VTK spec)
    i = first_idx + 1
    if i < n_lines:
        # Advance past title line unless the writer omitted title and jumped straight to ASCII/BINARY
        cand = lines[i].strip().upper()
        if cand not in ("ASCII", "BINARY"):
            i += 1

    i = _next_non_empty(i)
    if i >= n_lines:
        raise ValueError("Invalid VTK file: missing ASCII/BINARY format declaration.")
    fmt_token = lines[i].strip().upper()
    if fmt_token == "BINARY":
        raise ValueError(
            "Unsupported binary VTK file ('BINARY'): only legacy ASCII VTK POLYDATA is supported. "
            "Set 'writeFormat ascii;' in system/controlDict or the post-processing dictionary."
        )
    if fmt_token != "ASCII":
        raise ValueError(
            f"Unsupported VTK format declaration {lines[i].strip()!r}: expected 'ASCII'."
        )
    i += 1

    i = _next_non_empty(i)
    if i >= n_lines:
        raise ValueError("Invalid VTK file: missing 'DATASET POLYDATA' declaration.")
    ds_parts = lines[i].strip().split()
    if len(ds_parts) < 2 or ds_parts[0].upper() != "DATASET":
        raise ValueError(
            f"Invalid VTK header line {lines[i].strip()!r}: expected 'DATASET POLYDATA'."
        )
    ds_type = ds_parts[1].upper()
    if ds_type != "POLYDATA":
        raise ValueError(
            f"Unsupported VTK DATASET type {ds_type!r}: only 'POLYDATA' is supported."
        )
    i += 1

    result = ParsedVTKPolyData()

    def _read_floats(idx: int, count: int, label: str) -> tuple[list[float], int]:
        vals: list[float] = []
        while idx < n_lines and len(vals) < count:
            line = lines[idx].strip()
            idx += 1
            if not line:
                continue
            try:
                vals.extend(float(t) for t in line.split())
            except ValueError as exc:
                raise ValueError(
                    f"Invalid floating-point token in VTK {label} section: {line!r}"
                ) from exc
        if len(vals) < count:
            raise ValueError(
                f"Truncated VTK {label} section: expected {count} values, got {len(vals)}."
            )
        return vals[:count], idx

    def _skip_optional_metadata(idx: int) -> int:
        pos = _next_non_empty(idx)
        if pos < n_lines and lines[pos].strip().upper() == "METADATA":
            pos += 1
            # Consume INFORMATION blocks until a blank line
            while pos < n_lines and lines[pos].strip():
                pos += 1
            pos = _next_non_empty(pos)
        return pos

    active_section: str | None = None  # "POINT_DATA" or "CELL_DATA"
    active_count: int | None = None

    while i < n_lines:
        line = lines[i].strip()
        i += 1
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        keyword = parts[0].upper()

        if keyword == "POINTS" and len(parts) >= 2:
            n_pts = int(parts[1])
            nums, i = _read_floats(i, n_pts * 3, "POINTS")
            result.points = [
                (nums[k], nums[k + 1], nums[k + 2]) for k in range(0, n_pts * 3, 3)
            ]
        elif keyword == "VERTICES" and len(parts) >= 3:
            n_verts = int(parts[1])
            total_ints = int(parts[2])
            verts_cells, i = _parse_vtk_cell_connectivity(
                lines, i, n_verts, total_ints, "VERTICES"
            )
            result.vertices.extend(verts_cells)
        elif keyword == "POLYGONS" and len(parts) >= 3:
            n_polys = int(parts[1])
            total_ints = int(parts[2])
            poly_cells, i = _parse_vtk_cell_connectivity(
                lines, i, n_polys, total_ints, "POLYGONS"
            )
            result.faces.extend(poly_cells)
        elif keyword == "TRIANGLE_STRIPS" and len(parts) >= 3:
            n_strips = int(parts[1])
            total_ints = int(parts[2])
            strips, i = _parse_vtk_cell_connectivity(
                lines, i, n_strips, total_ints, "TRIANGLE_STRIPS"
            )
            for strip in strips:
                for k in range(len(strip) - 2):
                    if k % 2 == 0:
                        result.faces.append((strip[k], strip[k + 1], strip[k + 2]))
                    else:
                        result.faces.append((strip[k + 1], strip[k], strip[k + 2]))
        elif keyword == "LINES" and len(parts) >= 3:
            n_poly_lines = int(parts[1])
            total_ints = int(parts[2])
            line_cells, i = _parse_vtk_cell_connectivity(
                lines, i, n_poly_lines, total_ints, "LINES"
            )
            result.lines.extend(line_cells)
        elif keyword == "POINT_DATA" and len(parts) >= 2:
            active_section = "POINT_DATA"
            active_count = int(parts[1])
        elif keyword == "CELL_DATA" and len(parts) >= 2:
            active_section = "CELL_DATA"
            active_count = int(parts[1])
        elif keyword == "FIELD" and len(parts) >= 3:
            n_arrays = int(parts[2])
            target = (
                result.point_data if active_section == "POINT_DATA" else result.cell_data
            )
            for _ in range(n_arrays):
                i = _next_non_empty(i)
                if i >= n_lines:
                    raise ValueError(
                        f"Truncated VTK FIELD section: expected {n_arrays} arrays."
                    )
                arr_hdr = lines[i].strip().split()
                i += 1
                if len(arr_hdr) < 3:
                    raise ValueError(f"Malformed VTK FIELD array header: {arr_hdr!r}")
                arr_name = arr_hdr[0]
                n_comp = int(arr_hdr[1])
                n_tuples = int(arr_hdr[2])
                i = _skip_optional_metadata(i)
                nums, i = _read_floats(i, n_comp * n_tuples, f"FIELD {arr_name}")
                if n_comp == 1:
                    target[arr_name] = [_sanitize_scalar(v) for v in nums]
                elif n_comp == 3:
                    target[arr_name] = [
                        _sanitize_vector((nums[k], nums[k + 1], nums[k + 2]))
                        for k in range(0, n_tuples * 3, 3)
                    ]
        elif keyword == "SCALARS" and len(parts) >= 2:
            arr_name = parts[1]
            n_comp = int(parts[3]) if len(parts) >= 4 else 1
            # Skip optional LOOKUP_TABLE line
            i = _next_non_empty(i)
            if i < n_lines and lines[i].strip().upper().startswith("LOOKUP_TABLE"):
                i += 1
            if active_count is not None:
                count = active_count
            elif active_section == "POINT_DATA":
                count = len(result.points)
            else:
                count = len(result.faces) if result.faces else len(result.lines)
            nums, i = _read_floats(i, count * n_comp, f"SCALARS {arr_name}")
            target = (
                result.point_data if active_section == "POINT_DATA" else result.cell_data
            )
            if n_comp == 1:
                target[arr_name] = [_sanitize_scalar(v) for v in nums]
            elif n_comp == 3:
                target[arr_name] = [
                    _sanitize_vector((nums[k], nums[k + 1], nums[k + 2]))
                    for k in range(0, count * 3, 3)
                ]
        elif keyword == "VECTORS" and len(parts) >= 2:
            arr_name = parts[1]
            if active_count is not None:
                count = active_count
            elif active_section == "POINT_DATA":
                count = len(result.points)
            else:
                count = len(result.faces) if result.faces else len(result.lines)
            nums, i = _read_floats(i, count * 3, f"VECTORS {arr_name}")
            target = (
                result.point_data if active_section == "POINT_DATA" else result.cell_data
            )
            target[arr_name] = [
                _sanitize_vector((nums[k], nums[k + 1], nums[k + 2]))
                for k in range(0, count * 3, 3)
            ]
        elif keyword == "NORMALS" and len(parts) >= 2:
            count = (
                active_count
                if active_count is not None
                else (len(result.points) if active_section == "POINT_DATA" else len(result.faces))
            )
            _, i = _read_floats(i, count * 3, f"NORMALS {parts[1]}")
        elif keyword == "TENSORS" and len(parts) >= 2:
            count = (
                active_count
                if active_count is not None
                else (len(result.points) if active_section == "POINT_DATA" else len(result.faces))
            )
            _, i = _read_floats(i, count * 9, f"TENSORS {parts[1]}")

    return result


def parse_ascii_vtk_file(path: Union[str, Path]) -> ParsedVTKPolyData:
    """Read and parse a legacy ASCII VTK ``POLYDATA`` file from disk.

    Performs binary/XML pre-checks before decoding to provide clear diagnostics
    instead of silent decoding failures.
    """
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix in _UNSUPPORTED_XML_VTK_SUFFIXES:
        raise ValueError(
            f"Unsupported VTK XML file {p.name!r}: expected legacy ASCII VTK POLYDATA ('.vtk'). "
            "Configure OpenFOAM surfaceFormat/setFormat to legacy ASCII 'vtk'."
        )
    raw_bytes = p.read_bytes()
    if not raw_bytes or not raw_bytes.strip():
        raise ValueError(f"Empty VTK file: {p}")

    # Inspect the ASCII header preamble safely before full decode
    head_text = raw_bytes[:512].decode("ascii", errors="ignore")
    head_stripped = head_text.lstrip()
    if head_stripped.startswith("<?xml") or head_stripped.startswith("<VTKFile"):
        raise ValueError(
            f"Unsupported VTK XML format in {p.name!r}: expected legacy ASCII VTK POLYDATA ('.vtk')."
        )
    head_lines = [ln.strip() for ln in head_text.splitlines()[:8]]
    if any(ln.upper() == "BINARY" for ln in head_lines):
        raise ValueError(
            f"Unsupported binary VTK file {p.name!r}: only legacy ASCII VTK POLYDATA is supported. "
            "Set 'writeFormat ascii;' in system/controlDict or the post-processing dictionary."
        )
    if b"\x00" in raw_bytes:
        raise ValueError(
            f"Unsupported binary content (NUL bytes detected) in VTK file {p.name!r}: "
            "expected legacy ASCII VTK POLYDATA."
        )

    return parse_ascii_vtk(raw_bytes.decode("utf-8", errors="replace"))


def parse_surface_raw(text: str) -> SampledSetData:
    """Parse an OpenFOAM ``surfaceFormat raw`` ASCII file."""
    return parse_sets_raw(text)


def parse_surface_field_value(text: str) -> dict[str, list[float]]:
    """Parse a ``surfaceFieldValue`` ``.dat`` time series file."""
    headers: list[str] = []
    columns: dict[str, list[float]] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            tokens = stripped.lstrip("#").strip().split()
            if tokens and tokens[0].lower() == "time":
                headers = tokens
                columns = {h: [] for h in headers}
            continue
        cleaned = stripped.replace("(", " ").replace(")", " ")
        parts = cleaned.split()
        if not headers:
            headers = ["Time"] + [f"col_{k}" for k in range(len(parts) - 1)]
            columns = {h: [] for h in headers}
        if len(parts) >= len(headers):
            for h, val in zip(headers, parts):
                try:
                    columns[h].append(float(val))
                except ValueError:
                    pass
    return columns
