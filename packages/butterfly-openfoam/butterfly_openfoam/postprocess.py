"""Decoupled OpenFOAM post-processing pipeline (``foamPostProcess`` / ``postProcess``).

Eliminates legacy Butterfly pre-run ``probes`` failures by executing spatial sampling
strictly *after* solver convergence via ``foamPostProcess -func <name> -latestTime``
(or ``postProcess`` on ESI) and parsing ASCII/raw/CSV/VTK outputs in pure Python
with **index-preserving NaN handling** for any out-of-domain points.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence, Union

from .dialect import OpenFOAMDialect, get_dialect, resolve_model_dialect
from .meshing import unit_scale_to_meters
from .postprocess_parser import (
    AlignedProbeData,
    ParsedVTKPolyData,
    SampledSetData,
    align_samples_to_query_points,
    parse_ascii_vtk_file,
    parse_sets_directory,
)
from .wsl import WSLConfig, run_command, staged_case


def _pt_tuple(pt: Any, scale: float = 1.0) -> tuple[float, float, float]:
    if hasattr(pt, "x"):
        return (float(pt.x) * scale, float(pt.y) * scale, float(pt.z) * scale)
    return (float(pt[0]) * scale, float(pt[1]) * scale, float(pt[2]) * scale)


def _vec_tuple(vec: Any) -> tuple[float, float, float]:
    if hasattr(vec, "x"):
        return (float(vec.x), float(vec.y), float(vec.z))
    return (float(vec[0]), float(vec[1]), float(vec[2]))


def _system_dict_path(case_path: Path, func_name: str, region: str | None = None) -> Path:
    if region:
        return case_path / "system" / str(region) / func_name
    return case_path / "system" / func_name


def _resolve_postproc_func_dir(
    case_path: Path, func_name: str, region: str | None = None
) -> Path:
    """Resolve postProcessing output folder for single-region or multi-region cases."""
    if region:
        regional = case_path / "postProcessing" / str(region) / func_name
        if regional.is_dir():
            return regional
    return case_path / "postProcessing" / func_name


_SUPPORTED_SPATIAL_FORMATS = ("vtk",)
_SENTINEL_LIMIT = 1e100


def _validate_spatial_format(fmt: str | None, *, kind: str) -> str:
    norm = str(fmt or "vtk").strip().lower()
    if norm not in _SUPPORTED_SPATIAL_FORMATS:
        raise ValueError(
            f"Unsupported {kind} format {fmt!r}: spatial mesh/streamline post-processing "
            f"requires legacy ASCII 'vtk' (POLYDATA). Set PostProcessSettings.surface_format='vtk'."
        )
    return norm


def _parse_time_step(value: float | str | None) -> float | None:
    if value is None:
        return None
    try:
        t_val = float(value)
    except (TypeError, ValueError):
        return None
    return None if (math.isnan(t_val) or math.isinf(t_val)) else t_val


def _sanitize_field_item(val: Any) -> Any:
    """Convert non-finite numbers or sentinel magnitudes into NaN for MeshResult."""
    if val is None:
        return float("nan")
    if isinstance(val, (int, float)):
        fv = float(val)
        return float("nan") if (math.isnan(fv) or math.isinf(fv) or abs(fv) >= _SENTINEL_LIMIT) else fv
    if isinstance(val, (list, tuple)) and len(val) == 3:
        comps = [float(c) if c is not None else float("nan") for c in val]
        if any(math.isnan(c) or math.isinf(c) or abs(c) >= _SENTINEL_LIMIT for c in comps):
            return (float("nan"), float("nan"), float("nan"))
        return (comps[0], comps[1], comps[2])
    return val


def _sanitize_json_payload(obj: Any) -> Any:
    """Recursively replace non-finite floats with None for strict RFC 8259 JSON."""
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {k: _sanitize_json_payload(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json_payload(v) for v in obj]
    return obj


def _discover_vtk_files(time_dir: Path, *, kind: str) -> list[Path]:
    """Find ``*.vtk`` files in ``time_dir`` and diagnose unsupported non-VTK outputs."""
    vtk_files = sorted(time_dir.rglob("*.vtk"))
    if vtk_files:
        return vtk_files
    other_files = sorted(p for p in time_dir.rglob("*") if p.is_file())
    if other_files:
        names = [str(p.relative_to(time_dir)) for p in other_files[:10]]
        raise ValueError(
            f"Unsupported {kind} output format in {time_dir}: found {names} but no legacy "
            f"ASCII '.vtk' files. Configure surfaceFormat/setFormat to legacy ASCII 'vtk'."
        )
    return []


def _merge_vtk_polydatas(parsed_list: Sequence[ParsedVTKPolyData]) -> ParsedVTKPolyData:
    """Merge one or more VTK polydata objects (either per-field splits or multi-track files)."""
    if not parsed_list:
        return ParsedVTKPolyData()
    if len(parsed_list) == 1:
        return parsed_list[0]

    base = ParsedVTKPolyData(
        points=list(parsed_list[0].points),
        faces=list(parsed_list[0].faces),
        lines=list(parsed_list[0].lines),
        point_data={k: list(v) for k, v in parsed_list[0].point_data.items()},
        cell_data={k: list(v) for k, v in parsed_list[0].cell_data.items()},
        vertices=list(parsed_list[0].vertices),
        time_step=parsed_list[0].time_step,
    )
    for other in parsed_list[1:]:
        same_geom = (
            len(other.points) == len(base.points)
            and len(other.faces) == len(base.faces)
            and len(other.lines) == len(base.lines)
            and (not other.points or (other.points[0] == base.points[0] and other.points[-1] == base.points[-1]))
        )
        if same_geom:
            base.point_data.update({k: list(v) for k, v in other.point_data.items()})
            base.cell_data.update({k: list(v) for k, v in other.cell_data.items()})
        else:
            pt_offset = len(base.points)
            prev_n_pts = len(base.points)
            prev_n_cells = len(base.vertices) + len(base.lines) + len(base.faces)
            other_n_pts = len(other.points)
            other_n_cells = len(other.vertices) + len(other.lines) + len(other.faces)
            base.points.extend(other.points)
            base.faces.extend(tuple(vi + pt_offset for vi in f) for f in other.faces)
            base.lines.extend(tuple(vi + pt_offset for vi in ln) for ln in other.lines)
            base.vertices.extend(tuple(vi + pt_offset for vi in vt) for vt in other.vertices)

            all_pt_keys = set(base.point_data.keys()) | set(other.point_data.keys())
            for k in all_pt_keys:
                if k in base.point_data and k in other.point_data:
                    base.point_data[k].extend(other.point_data[k])
                elif k in base.point_data:
                    is_vec = bool(base.point_data[k] and isinstance(base.point_data[k][0], tuple))
                    fill = (float("nan"), float("nan"), float("nan")) if is_vec else float("nan")
                    base.point_data[k].extend([fill] * other_n_pts)
                else:
                    is_vec = bool(other.point_data[k] and isinstance(other.point_data[k][0], tuple))
                    fill = (float("nan"), float("nan"), float("nan")) if is_vec else float("nan")
                    base.point_data[k] = [fill] * prev_n_pts + list(other.point_data[k])

            all_cell_keys = set(base.cell_data.keys()) | set(other.cell_data.keys())
            for k in all_cell_keys:
                if k in base.cell_data and k in other.cell_data:
                    base.cell_data[k].extend(other.cell_data[k])
                elif k in base.cell_data:
                    is_vec = bool(base.cell_data[k] and isinstance(base.cell_data[k][0], tuple))
                    fill = (float("nan"), float("nan"), float("nan")) if is_vec else float("nan")
                    base.cell_data[k].extend([fill] * other_n_cells)
                else:
                    is_vec = bool(other.cell_data[k] and isinstance(other.cell_data[k][0], tuple))
                    fill = (float("nan"), float("nan"), float("nan")) if is_vec else float("nan")
                    base.cell_data[k] = [fill] * prev_n_cells + list(other.cell_data[k])
    return base


def _match_surface_vtk_files(
    vtk_files: Sequence[Path],
    expected_names: Sequence[str] | None = None,
) -> dict[str, list[Path]]:
    """Group discovered surface ``.vtk`` files by canonical surface identifier."""
    grouped: dict[str, list[Path]] = {}
    if not expected_names:
        for vf in vtk_files:
            grouped.setdefault(vf.stem, []).append(vf)
        return grouped

    expected_set = set(expected_names)
    # Longest expected name first to avoid suffix ambiguity (e.g. 'slice' vs 'slice_0')
    ordered_expected = sorted(expected_names, key=len, reverse=True)
    for vf in vtk_files:
        stem = vf.stem
        if stem in expected_set:
            grouped.setdefault(stem, []).append(vf)
            continue
        # ESI per-field naming: <field>_<surfaceName>.vtk
        matched_name: str | None = None
        for ename in ordered_expected:
            if stem.endswith(f"_{ename}"):
                matched_name = ename
                break
        if matched_name is not None:
            grouped.setdefault(matched_name, []).append(vf)
    return grouped


def _find_latest_time_dir(base_dir: Path, requested_time: str | None = None) -> Path:
    if not base_dir.is_dir():
        raise FileNotFoundError(f"Post-processing folder does not exist: {base_dir}")
    if requested_time is not None:
        req_str = str(requested_time).strip()
        exact = base_dir / req_str
        if exact.is_dir():
            return exact
        # Allow float-equivalent match (e.g. "60.0" -> "60")
        try:
            req_float = float(req_str)
        except ValueError:
            req_float = None
        if req_float is not None:
            for child in sorted(base_dir.iterdir()):
                if not child.is_dir():
                    continue
                try:
                    if math.isclose(float(child.name), req_float, rel_tol=1e-9, abs_tol=1e-12):
                        return child
                except ValueError:
                    continue
        raise FileNotFoundError(
            f"Requested time directory {req_str!r} not found in {base_dir}"
        )

    numeric_dirs: list[tuple[float, Path]] = []
    for child in base_dir.iterdir():
        if not child.is_dir():
            continue
        try:
            numeric_dirs.append((float(child.name), child))
        except ValueError:
            continue
    if not numeric_dirs:
        raise FileNotFoundError(f"No time subdirectories found in {base_dir}")
    numeric_dirs.sort(key=lambda pair: pair[0])
    return numeric_dirs[-1][1]


def _aligned_to_probe_result(
    aligned: AlignedProbeData,
    *,
    identifier: str,
    time_step: float | str | None = None,
    mesh: Any = None,
) -> Any:
    """Convert :class:`AlignedProbeData` into ``butterfly.result.ProbeResult`` if available."""
    try:
        from butterfly.result import ProbeResult
        from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
    except ImportError:
        return aligned

    import inspect

    sig = inspect.signature(ProbeResult.__init__)
    params = set(sig.parameters.keys()) - {"self"}

    pts_lbg = [Point3D(p[0], p[1], p[2]) for p in aligned.points]
    scalar_fields: dict[str, list[float]] = {}
    vector_fields: dict[str, list[Any]] = {}
    combined_fields: dict[str, list[Any]] = {}

    for fname, vals in aligned.fields.items():
        if vals and isinstance(vals[0], tuple):
            vec_list = [
                (
                    (float("nan"), float("nan"), float("nan"))
                    if any(math.isnan(c) for c in v)  # type: ignore[union-attr]
                    else (float(v[0]), float(v[1]), float(v[2]))  # type: ignore[index]
                )
                for v in vals
            ]
            vector_fields[fname] = vec_list
            combined_fields[fname] = vec_list
        else:
            sc_list = [float(v) for v in vals]  # type: ignore[arg-type]
            scalar_fields[fname] = sc_list
            combined_fields[fname] = sc_list

    candidates: dict[str, Any] = {
        "identifier": identifier,
        "probe_id": identifier,
        "points": pts_lbg,
        "scalar_fields": scalar_fields,
        "vector_fields": vector_fields,
        "fields": combined_fields,
        "mesh": mesh,
        "time_step": time_step,
        "out_of_domain_indices": list(aligned.out_of_domain_indices),
    }
    kwargs = {k: v for k, v in candidates.items() if k in params}
    return ProbeResult(**kwargs)


def _vtk_to_mesh_result(
    vtk: ParsedVTKPolyData,
    *,
    identifier: str,
    time_step: float | str | None = None,
) -> Any:
    """Convert :class:`ParsedVTKPolyData` into ``butterfly.result.MeshResult`` if available.

    Returns ``None`` when the parsed surface has zero valid faces (empty sample),
    because ``ladybug_geometry.Mesh3D`` requires at least one face. Guarantees:
    - Strictly finite vertex coordinates with exact ``point_data`` index remapping.
    - Clean deduplication of repeated polygon vertices and fan triangulation of
      n-gons (> 4 vertices) while preserving 1:1 ``cell_data`` counts on every
      resulting triangle/quad.
    - Non-finite field values (``NaN``/``Inf``/sentinels) normalized to ``NaN``
      so ``MeshResult.to_dict()`` emits valid RFC 8259 JSON ``null``.
    """
    try:
        from butterfly.result import MeshResult
        from butterfly.typing import clean_identifier
        from ladybug_geometry.geometry3d.mesh import Mesh3D
        from ladybug_geometry.geometry3d.pointvector import Point3D
    except ImportError:
        return vtk

    import inspect

    # 1. Filter to strictly finite vertices and build old -> new vertex index map
    old_to_new: dict[int, int] = {}
    valid_point_indices: list[int] = []
    verts: list[Point3D] = []
    for p_idx, pt in enumerate(vtk.points):
        if len(pt) == 3 and all(
            isinstance(c, (int, float))
            and not (math.isnan(float(c)) or math.isinf(float(c)) or abs(float(c)) >= _SENTINEL_LIMIT)
            for c in pt
        ):
            old_to_new[p_idx] = len(verts)
            valid_point_indices.append(p_idx)
            verts.append(Point3D(float(pt[0]), float(pt[1]), float(pt[2])))

    # 2. Validate, clean, and triangulate polygons (>4 vertices) while tracking parent face indices
    tri_faces: list[tuple[int, ...]] = []
    face_source_indices: list[int] = []
    if verts and vtk.faces:
        for orig_idx, raw_face in enumerate(vtk.faces):
            if len(raw_face) < 3:
                continue
            mapped: list[int] = []
            valid_face = True
            for vi in raw_face:
                new_vi = old_to_new.get(vi)
                if new_vi is None:
                    valid_face = False
                    break
                if not mapped or mapped[-1] != new_vi:
                    mapped.append(new_vi)
            if not valid_face:
                continue
            if len(mapped) > 1 and mapped[-1] == mapped[0]:
                mapped.pop()
            if len(mapped) < 3:
                continue
            if len(mapped) == 3:
                tri_faces.append((mapped[0], mapped[1], mapped[2]))
                face_source_indices.append(orig_idx)
            elif len(mapped) == 4 and len(set(mapped)) == 4:
                tri_faces.append((mapped[0], mapped[1], mapped[2], mapped[3]))
                face_source_indices.append(orig_idx)
            else:
                # Fan-triangulate n-gons (e.g., snappyHexMesh polyhedral cutPlane faces)
                # because ladybug_geometry Mesh3D supports only triangles and quads.
                v0 = mapped[0]
                for k in range(1, len(mapped) - 1):
                    v1, v2 = mapped[k], mapped[k + 1]
                    if v0 != v1 and v1 != v2 and v0 != v2:
                        tri_faces.append((v0, v1, v2))
                        face_source_indices.append(orig_idx)

    if not tri_faces:
        return None

    mesh3d = Mesh3D(verts, tri_faces)

    # 3. Map both POINT_DATA (vertex-aligned) and CELL_DATA (expanded 1:1 to tri_faces)
    scalar_fields: dict[str, list[float]] = {}
    vector_fields: dict[str, list[Any]] = {}
    combined_fields: dict[str, list[Any]] = {}

    def _store_field(fname: str, values: list[Any]) -> None:
        sanitized = [_sanitize_field_item(v) for v in values]
        if sanitized and isinstance(sanitized[0], tuple):
            vector_fields[fname] = sanitized
            combined_fields[fname] = sanitized
        else:
            scalar_fields[fname] = sanitized
            combined_fields[fname] = sanitized

    n_orig_pts = len(vtk.points)
    for fname, vals in vtk.point_data.items():
        if len(vals) == n_orig_pts:
            mapped_vals = [vals[idx] for idx in valid_point_indices]
        elif len(vals) == len(verts):
            mapped_vals = list(vals)
        else:
            raise ValueError(
                f"VTK POINT_DATA field {fname!r} length ({len(vals)}) does not match "
                f"POINTS count ({n_orig_pts})."
            )
        _store_field(str(fname), mapped_vals)

    n_orig_faces = len(vtk.faces)
    cell_offset = len(vtk.vertices) + len(vtk.lines)
    for fname, vals in vtk.cell_data.items():
        if len(vals) == n_orig_faces:
            face_vals = vals
        elif cell_offset > 0 and len(vals) == cell_offset + n_orig_faces:
            face_vals = vals[cell_offset:]
        else:
            raise ValueError(
                f"VTK CELL_DATA field {fname!r} length ({len(vals)}) does not match "
                f"POLYGONS count ({n_orig_faces})."
            )
        expanded = [face_vals[orig_idx] for orig_idx in face_source_indices]
        if str(fname) not in combined_fields:
            _store_field(str(fname), expanded)

    safe_id = clean_identifier(str(identifier))
    parsed_time = _parse_time_step(time_step)

    sig = inspect.signature(MeshResult.__init__)
    params = set(sig.parameters.keys()) - {"self"}
    candidates: dict[str, Any] = {
        "identifier": safe_id,
        "mesh": mesh3d,
        "scalar_fields": scalar_fields,
        "vector_fields": vector_fields,
        "fields": combined_fields,
        "time_step": parsed_time,
    }
    kwargs = {k: v for k, v in candidates.items() if k in params}
    return MeshResult(**kwargs)


def _collect_surfaces_spec(
    pp: Any, scale: float
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Collect canonical OpenFOAM ``surfaces`` specs and field names from ``PostProcessSettings``."""
    surfaces_spec: dict[str, dict[str, Any]] = {}
    surf_fields: list[str] = []

    for cp in getattr(pp, "cutting_planes", []) or []:
        origin = _pt_tuple(cp.origin, scale)
        normal = _vec_tuple(cp.normal)
        offsets = list(getattr(cp, "offsets", []) or [])
        for f in getattr(cp, "fields", ["U", "p"]):
            if f not in surf_fields:
                surf_fields.append(f)
        if not offsets:
            surfaces_spec[str(cp.identifier)] = {
                "kind": "cuttingPlane",
                "point": origin,
                "normal": normal,
                "interpolate": bool(getattr(cp, "interpolate", True)),
            }
        else:
            nmag = math.sqrt(sum(c * c for c in normal)) or 1.0
            nx, ny, nz = normal[0] / nmag, normal[1] / nmag, normal[2] / nmag
            for k, off in enumerate(offsets):
                off_m = float(off) * scale
                surfaces_spec[f"{cp.identifier}_{k}"] = {
                    "kind": "cuttingPlane",
                    "point": (origin[0] + nx * off_m, origin[1] + ny * off_m, origin[2] + nz * off_m),
                    "normal": normal,
                    "interpolate": bool(getattr(cp, "interpolate", True)),
                }

    for iso in getattr(pp, "iso_surfaces", []) or []:
        for f in getattr(iso, "fields", ["U", "p"]):
            if f not in surf_fields:
                surf_fields.append(f)
        surfaces_spec[str(iso.identifier)] = {
            "kind": "isoSurface",
            "isoField": str(iso.iso_field),
            "isoValue": float(iso.iso_value),
            "interpolate": bool(getattr(iso, "interpolate", True)),
        }

    for ps in getattr(pp, "patch_samples", []) or []:
        for f in getattr(ps, "fields", ["U", "p"]):
            if f not in surf_fields:
                surf_fields.append(f)
        surfaces_spec[str(ps.identifier)] = {
            "kind": "patch",
            "patches": list(ps.patches),
            "interpolate": bool(getattr(ps, "interpolate", False)),
        }

    return surfaces_spec, surf_fields


def result_context(model: Any) -> list[dict[str, Any]]:
    """Carry the solved building geometry with outdoor maps, omitting domain caps.

    Geometry comes from the solver snapshot. An edited canvas therefore cannot
    move a building over a result that still describes the previous design.
    """
    study_type = getattr(model, "study_type", None)
    if study_type == "indoor":
        # Give discrete sensors a spatial reference. A closed shaded room
        # would hide the sensors. Meshed maps already have their own outline.
        grids = getattr(getattr(model, "post_process", None), "probe_clouds", ())
        if not grids or any(g.mesh is not None for g in grids):
            return []
        edges = {}
        for face in model.surfaces:
            for edge in getattr(face.geometry, "boundary_segments", ()):
                key = tuple(sorted((tuple(edge.p1), tuple(edge.p2))))
                edges[key] = edge.to_dict()
        return list(edges.values())
    if study_type not in ("outdoor", "umcf"):
        return []
    kinds = ("Building", "Wall", "Roof") if study_type == "outdoor" else ("Building",)
    return [s.geometry.to_dict() for s in model.surfaces
            if s.surface_type in kinds and s.identifier not in ("top", "ground")]


def serialize_post_process_results(results: Mapping[str, Any]) -> dict[str, Any]:
    """Serialize ``run_post_process`` results to the CLI JSON contract.

    Preserves ``probe_results``, ``surface_results`` (list of names), and
    ``streamlines`` (list of names), and adds full structured ``mesh_results``
    (``name -> MeshResult.to_dict()``) and ``streamline_results``
    (``name -> StreamlineResult dict``) with strict finite/null JSON values.
    """
    probe_payload: dict[str, Any] = {}
    for k, v in (results.get("probe_results") or {}).items():
        if hasattr(v, "to_dict"):
            probe_payload[str(k)] = _sanitize_json_payload(v.to_dict())
        elif isinstance(v, dict):
            probe_payload[str(k)] = _sanitize_json_payload(v)
        else:
            probe_payload[str(k)] = {"n_points": getattr(v, "n_points", 0)}

    mesh_payload: dict[str, Any] = {}
    surface_names: list[str] = []
    for k, v in (results.get("surface_results") or {}).items():
        name = str(k)
        if v is None:
            continue
        if hasattr(v, "to_dict"):
            mesh_payload[name] = _sanitize_json_payload(v.to_dict())
            surface_names.append(name)
        elif isinstance(v, dict) and v.get("type") == "MeshResult":
            mesh_payload[name] = _sanitize_json_payload(v)
            surface_names.append(name)
        elif isinstance(v, ParsedVTKPolyData):
            mr = _vtk_to_mesh_result(v, identifier=name, time_step=v.time_step)
            if mr is not None and hasattr(mr, "to_dict"):
                mesh_payload[name] = _sanitize_json_payload(mr.to_dict())
                surface_names.append(name)

    streamline_payload: dict[str, Any] = {}
    streamline_names: list[str] = []
    for k, v in (results.get("streamlines") or {}).items():
        name = str(k)
        if v is None:
            continue
        if hasattr(v, "to_streamline_dict"):
            streamline_payload[name] = _sanitize_json_payload(
                v.to_streamline_dict(identifier=name)
            )
            streamline_names.append(name)
        elif isinstance(v, dict):
            streamline_payload[name] = _sanitize_json_payload(v)
            streamline_names.append(name)

    return {
        "probe_results": probe_payload,
        "surface_results": surface_names,
        "mesh_results": mesh_payload,
        "streamlines": streamline_names,
        "streamline_results": streamline_payload,
    }


# ---------------------------------------------------------------------------
# Dictionary writers for post-processing function objects
# ---------------------------------------------------------------------------

def write_probe_cloud_dict(
    case_dir: Union[str, Path],
    points: Sequence[Sequence[float]],
    fields: Sequence[str] = ("U", "p"),
    *,
    func_name: str = "bfPostProbes",
    set_name: str = "cloud",
    interpolation_scheme: str = "cellPoint",
    set_format: str = "raw",
    dialect: OpenFOAMDialect | str = "foundation_v13",
    region: str | None = None,
) -> Path:
    """Write ``system/<func_name>`` (or ``system/<region>/<func_name>``) for decoupled probing."""
    dl = get_dialect(dialect)
    ff = dl.build_sets_function_object(
        name=func_name,
        fields=fields,
        points=points,
        set_name=set_name,
        interpolation_scheme=interpolation_scheme,
        set_format=set_format,
    )
    if region:
        ff.header.location = f"system/{region}"
        # Also write to root system/<func_name> as fallback for foamPostProcess dict lookup
        root_ff = dl.build_sets_function_object(
            name=func_name,
            fields=fields,
            points=points,
            set_name=set_name,
            interpolation_scheme=interpolation_scheme,
            set_format=set_format,
        )
        root_ff.write(Path(case_dir) / "system" / func_name)
    return ff.write(_system_dict_path(Path(case_dir), func_name, region=region))


def write_post_process_dicts(
    model: Any,
    case_dir: Union[str, Path],
    *,
    dialect: OpenFOAMDialect | str | None = None,
    region: str | None = None,
) -> dict[str, Path]:
    """Write all post-processing function object dictionaries defined in ``model.post_process``."""
    dl = resolve_model_dialect(model, dialect)
    pp = getattr(model, "post_process", None)
    if pp is None:
        return {}

    scale = unit_scale_to_meters(getattr(model, "units", "Meters"))
    case_path = Path(case_dir)
    written: dict[str, Path] = {}
    set_fmt = str(getattr(pp, "set_format", "raw") or "raw")
    surf_fmt = str(getattr(pp, "surface_format", "vtk") or "vtk")

    # 1. ProbeClouds -> system/bfPostProbes (first) or system/bfPostProbes_<id>
    probe_clouds = list(getattr(pp, "probe_clouds", []) or [])
    for idx, cloud in enumerate(probe_clouds):
        func_name = "bfPostProbes" if (len(probe_clouds) == 1 and idx == 0) else f"bfPostProbes_{cloud.identifier}"
        pts = [_pt_tuple(p, scale) for p in cloud.points]
        fields = list(getattr(cloud, "fields", ["U", "p"]))
        interp = str(getattr(cloud, "interpolation_scheme", "cellPoint"))
        written[func_name] = write_probe_cloud_dict(
            case_path,
            pts,
            fields,
            func_name=func_name,
            set_name=str(cloud.identifier),
            interpolation_scheme=interp,
            set_format=set_fmt,
            dialect=dl,
            region=region,
        )

    # 2. CuttingPlanes, IsoSurfaces, PatchSamples -> system/bfPostSurfaces
    surfaces_spec, surf_fields = _collect_surfaces_spec(pp, scale)

    if surfaces_spec:
        sf_file = dl.build_surfaces_function_object(
            name="bfPostSurfaces",
            fields=surf_fields or ["U", "p"],
            surfaces_spec=surfaces_spec,
            surface_format=surf_fmt,
        )
        if region:
            sf_file.write(case_path / "system" / "bfPostSurfaces")
            sf_file.header.location = f"system/{region}"
        written["bfPostSurfaces"] = sf_file.write(
            _system_dict_path(case_path, "bfPostSurfaces", region=region)
        )

    # 3. StreamLines
    for sl in getattr(pp, "stream_lines", []) or []:
        func_name = f"bfPostStreamlines_{sl.identifier}"
        seeds = [_pt_tuple(p, scale) for p in sl.seed_points]
        sl_file = dl.build_streamlines_function_object(
            name=func_name,
            seed_points=seeds,
            fields=list(getattr(sl, "fields", ["U", "p"])),
            velocity_field=str(getattr(sl, "velocity_field", "U")),
            direction=str(getattr(sl, "direction", "both")),
            life_time=int(getattr(sl, "life_time", 1000)),
            set_format=surf_fmt,
        )
        if region:
            sl_file.write(case_path / "system" / func_name)
            sl_file.header.location = f"system/{region}"
        written[func_name] = sl_file.write(
            _system_dict_path(case_path, func_name, region=region)
        )

    return written


# ---------------------------------------------------------------------------
# Live WSL2 execution + index-preserving parsing
# ---------------------------------------------------------------------------

def run_probe_cloud(
    case_dir: Union[str, Path],
    points: Sequence[Sequence[float]],
    fields: Sequence[str] = ("U", "p"),
    *,
    func_name: str = "bfPostProbes",
    set_name: str = "cloud",
    interpolation_scheme: str = "cellPoint",
    set_format: str = "raw",
    time: str | None = None,
    latest_time: bool = True,
    region: str | None = None,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    config: WSLConfig | None = None,
    mesh: Any = None,
    cleanup_staged: bool = True,
    stream_callback: Callable[[str], None] | None = None,
    timeout: float | None = None,
    return_core_result: bool = True,
) -> Any:
    """Run ``foamPostProcess -func <func_name>`` for an arbitrary point cloud and parse results.

    Guarantees 1-to-1 index preservation with ``points``: any point outside the fluid
    mesh (or inside a solid obstacle) receives ``NaN`` (or ``(NaN, NaN, NaN)`` for
    vector fields) at its exact original index!
    """
    dl = get_dialect(dialect)
    cfg = config or WSLConfig()
    win_case = Path(case_dir).resolve()

    # Accept either a butterfly.probe.ProbeCloud or a sequence of 3D points
    if hasattr(points, "points") and hasattr(points, "identifier"):
        cloud_obj = points
        pts = [_pt_tuple(p, 1.0) for p in cloud_obj.points]
        if fields == ("U", "p") and getattr(cloud_obj, "fields", None):
            fields = list(cloud_obj.fields)
        if set_name == "cloud":
            set_name = str(cloud_obj.identifier)
        if mesh is None:
            mesh = getattr(cloud_obj, "mesh", None)
    else:
        pts = [_pt_tuple(p, 1.0) for p in points]

    write_probe_cloud_dict(
        win_case,
        pts,
        fields,
        func_name=func_name,
        set_name=set_name,
        interpolation_scheme=interpolation_scheme,
        set_format=set_format,
        dialect=dl,
        region=region,
    )

    cmd = dl.post_process_command(func_name, latest_time=latest_time, time=time, region=region)
    log_suffix = f"{func_name}.{region}" if region else func_name
    with staged_case(win_case, config=cfg, sync_back=True, cleanup=cleanup_staged) as run_dir:
        run_command(
            cmd,
            cwd=run_dir,
            config=cfg,
            log_file=win_case / f"log.{log_suffix}",
            stream_callback=stream_callback,
            timeout=timeout,
            check=True,
        )

    pp_dir = _resolve_postproc_func_dir(win_case, func_name, region=region)
    time_label: str | None = time
    try:
        time_dir = _find_latest_time_dir(pp_dir, requested_time=time)
        sampled = parse_sets_directory(time_dir, set_name=set_name)
        time_label = time_dir.name
    except FileNotFoundError:
        # 100% out-of-domain point clouds may cause OpenFOAM to skip writing time files
        sampled = SampledSetData()

    expected_kinds = {
        f: ("vector" if f in ("U", "UMean", "vorticity", "wallShearStress") else "scalar")
        for f in fields
    }
    aligned = align_samples_to_query_points(pts, sampled, expected_fields=expected_kinds)
    if return_core_result:
        t_val: float | str | None = time_label
        if time_label is not None:
            try:
                t_val = float(time_label)
            except ValueError:
                t_val = time_label
        return _aligned_to_probe_result(aligned, identifier=set_name, time_step=t_val, mesh=mesh)
    return aligned


def run_surfaces(
    case_dir: Union[str, Path],
    surfaces_spec: Mapping[str, Mapping[str, Any]],
    fields: Sequence[str] = ("U", "p"),
    *,
    func_name: str = "bfPostSurfaces",
    surface_format: str = "vtk",
    time: str | None = None,
    latest_time: bool = True,
    region: str | None = None,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    config: WSLConfig | None = None,
    cleanup_staged: bool = True,
    stream_callback: Callable[[str], None] | None = None,
    timeout: float | None = None,
    return_core_result: bool = True,
) -> dict[str, Any]:
    """Run ``foamPostProcess -func <func_name>`` for cutting planes / iso-surfaces / patches."""
    dl = get_dialect(dialect)
    cfg = config or WSLConfig()
    win_case = Path(case_dir).resolve()
    eff_fmt = _validate_spatial_format(surface_format, kind="surface")

    sf_file = dl.build_surfaces_function_object(
        name=func_name,
        fields=fields,
        surfaces_spec=surfaces_spec,
        surface_format=eff_fmt,
    )
    if region:
        sf_file.write(win_case / "system" / func_name)
        sf_file.header.location = f"system/{region}"
    sf_file.write(_system_dict_path(win_case, func_name, region=region))

    cmd = dl.post_process_command(func_name, latest_time=latest_time, time=time, region=region)
    log_suffix = f"{func_name}.{region}" if region else func_name
    with staged_case(win_case, config=cfg, sync_back=True, cleanup=cleanup_staged) as run_dir:
        run_command(
            cmd,
            cwd=run_dir,
            config=cfg,
            log_file=win_case / f"log.{log_suffix}",
            stream_callback=stream_callback,
            timeout=timeout,
            check=True,
        )

    pp_dir = _resolve_postproc_func_dir(win_case, func_name, region=region)
    try:
        time_dir = _find_latest_time_dir(pp_dir, requested_time=time)
    except FileNotFoundError:
        return {}

    vtk_files = _discover_vtk_files(time_dir, kind=f"surface ({func_name})")
    grouped = _match_surface_vtk_files(vtk_files, expected_names=list(surfaces_spec.keys()))
    time_val = _parse_time_step(time_dir.name)
    results: dict[str, Any] = {}
    for name, files in grouped.items():
        parsed = _merge_vtk_polydatas([parse_ascii_vtk_file(vf) for vf in files])
        parsed.time_step = time_val
        if return_core_result:
            mr = _vtk_to_mesh_result(parsed, identifier=name, time_step=time_dir.name)
            if mr is not None:
                results[name] = mr
        else:
            results[name] = parsed
    return results


def run_post_process(
    model: Any,
    case_dir: Union[str, Path],
    *,
    time: str | None = None,
    latest_time: bool = True,
    region: str | None = None,
    dialect: OpenFOAMDialect | str | None = None,
    config: WSLConfig | None = None,
    cleanup_staged: bool = True,
    stream_callback: Callable[[str], None] | None = None,
    timeout: float | None = None,
    return_core_result: bool = True,
) -> dict[str, Any]:
    """Execute all configured ``model.post_process`` queries against a solved case."""
    dl = resolve_model_dialect(model, dialect)
    cfg = config or WSLConfig()
    win_case = Path(case_dir).resolve()
    scale = unit_scale_to_meters(getattr(model, "units", "Meters"))

    pp_check = getattr(model, "post_process", None)
    if pp_check is not None:
        has_surfaces = bool(
            (getattr(pp_check, "cutting_planes", []) or [])
            or (getattr(pp_check, "iso_surfaces", []) or [])
            or (getattr(pp_check, "patch_samples", []) or [])
        )
        has_streamlines = bool(getattr(pp_check, "stream_lines", []) or [])
        if has_surfaces or has_streamlines:
            _validate_spatial_format(
                getattr(pp_check, "surface_format", "vtk"),
                kind="surface/streamline",
            )

    written = write_post_process_dicts(model, win_case, dialect=dl, region=region)
    if not written:
        return {"probe_results": {}, "surface_results": {}, "streamlines": {}}

    with staged_case(win_case, config=cfg, sync_back=True, cleanup=cleanup_staged) as run_dir:
        for func_name in written:
            cmd = dl.post_process_command(
                func_name, latest_time=latest_time, time=time, region=region
            )
            log_suffix = f"{func_name}.{region}" if region else func_name
            run_command(
                cmd,
                cwd=run_dir,
                config=cfg,
                log_file=win_case / f"log.{log_suffix}",
                stream_callback=stream_callback,
                timeout=timeout,
                check=True,
            )

    pp = model.post_process
    probe_results: dict[str, Any] = {}
    probe_clouds = list(getattr(pp, "probe_clouds", []) or [])
    for idx, cloud in enumerate(probe_clouds):
        func_name = "bfPostProbes" if (len(probe_clouds) == 1 and idx == 0) else f"bfPostProbes_{cloud.identifier}"
        time_label: str | None = time
        try:
            pp_dir = _resolve_postproc_func_dir(win_case, func_name, region=region)
            time_dir = _find_latest_time_dir(pp_dir, requested_time=time)
            sampled = parse_sets_directory(time_dir, set_name=str(cloud.identifier))
            time_label = time_dir.name
        except FileNotFoundError:
            sampled = SampledSetData()
        pts = [_pt_tuple(p, scale) for p in cloud.points]
        fields = list(getattr(cloud, "fields", ["U", "p"]))
        expected_kinds = {
            f: ("vector" if f in ("U", "UMean", "vorticity", "wallShearStress") else "scalar")
            for f in fields
        }
        aligned = align_samples_to_query_points(pts, sampled, expected_fields=expected_kinds)
        probe_results[str(cloud.identifier)] = (
            _aligned_to_probe_result(
                aligned,
                identifier=str(cloud.identifier),
                time_step=time_label,
                mesh=getattr(cloud, "mesh", None),
            )
            if return_core_result
            else aligned
        )

    surface_results: dict[str, Any] = {}
    if "bfPostSurfaces" in written:
        expected_surfaces, _ = _collect_surfaces_spec(pp, scale)
        pp_dir = _resolve_postproc_func_dir(win_case, "bfPostSurfaces", region=region)
        try:
            time_dir = _find_latest_time_dir(pp_dir, requested_time=time)
        except FileNotFoundError:
            time_dir = None
        if time_dir is not None:
            vtk_files = _discover_vtk_files(time_dir, kind="surface (bfPostSurfaces)")
            grouped = _match_surface_vtk_files(
                vtk_files, expected_names=list(expected_surfaces.keys())
            )
            time_val = _parse_time_step(time_dir.name)
            for sname, files in grouped.items():
                parsed = _merge_vtk_polydatas([parse_ascii_vtk_file(vf) for vf in files])
                parsed.time_step = time_val
                if return_core_result:
                    mr = _vtk_to_mesh_result(parsed, identifier=sname, time_step=time_dir.name)
                    if mr is not None:
                        surface_results[sname] = mr
                else:
                    surface_results[sname] = parsed

    streamlines: dict[str, Any] = {}
    for sl in getattr(pp, "stream_lines", []) or []:
        func_name = f"bfPostStreamlines_{sl.identifier}"
        if func_name in written:
            pp_dir = _resolve_postproc_func_dir(win_case, func_name, region=region)
            try:
                time_dir = _find_latest_time_dir(pp_dir, requested_time=time)
            except FileNotFoundError:
                # OF13 skips writing time directories when zero streamline tracks are generated
                streamlines[str(sl.identifier)] = ParsedVTKPolyData(
                    time_step=_parse_time_step(time)
                )
                continue
            vtk_files = _discover_vtk_files(time_dir, kind=f"streamlines ({sl.identifier})")
            time_val = _parse_time_step(time_dir.name)
            if vtk_files:
                parsed = _merge_vtk_polydatas([parse_ascii_vtk_file(vf) for vf in vtk_files])
                parsed.time_step = time_val
                streamlines[str(sl.identifier)] = parsed
            else:
                streamlines[str(sl.identifier)] = ParsedVTKPolyData(time_step=time_val)

    return {
        "probe_results": probe_results,
        "surface_results": surface_results,
        "streamlines": streamlines,
    }


def postprocess_case(
    model: Any,
    case_dir: Union[str, Path],
    *,
    time: str | None = None,
    latest_time: bool = True,
    region: str | None = None,
    dialect: OpenFOAMDialect | str | None = None,
    config: WSLConfig | None = None,
    cleanup_staged: bool = True,
    stream_callback: Callable[[str], None] | None = None,
    timeout: float | None = None,
    return_core_result: bool = True,
) -> dict[str, Any]:
    """Execute decoupled ``foamPostProcess`` queries for a single- or multi-region case.

    When ``region`` is set, passes ``-region <region>`` to ``foamPostProcess`` and
    reads results from ``postProcessing/<region>/...`` (with fallback to ``postProcessing/...``).
    """
    return run_post_process(
        model,
        case_dir,
        time=time,
        latest_time=latest_time,
        region=region,
        dialect=dialect,
        config=config,
        cleanup_staged=cleanup_staged,
        stream_callback=stream_callback,
        timeout=timeout,
        return_core_result=return_core_result,
    )
