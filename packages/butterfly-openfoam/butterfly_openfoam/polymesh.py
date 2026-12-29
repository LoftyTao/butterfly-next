"""Pure-Python OpenFOAM ``polyMesh`` parser, geometry extractor, and plane slicer.

Supports OpenFOAM Foundation v12/v13 and OpenFOAM ESI v2406/v2412 ASCII meshes
(uncompressed or ``.gz`` compressed) with zero external dependencies beyond the
Python standard library (plus optional ``ladybug_geometry`` for ``Mesh3D`` export).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from fnmatch import fnmatchcase
import gzip
import math
from pathlib import Path
import re
from typing import Any, Sequence, Union


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PatchInfo:
    """Metadata for a single OpenFOAM ``constant/polyMesh/boundary`` patch."""

    name: str
    patch_type: str
    n_faces: int
    start_face: int
    in_groups: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "patch_type": self.patch_type,
            "n_faces": self.n_faces,
            "start_face": self.start_face,
            "in_groups": list(self.in_groups),
        }


@dataclass
class MeshSet:
    """An OpenFOAM ``faceSet``, ``cellSet``, or ``pointSet`` under ``polyMesh/sets``."""

    name: str
    set_class: str  # "faceSet" | "cellSet" | "pointSet"
    indices: list[int] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Low-level ASCII / .gz helpers & binary guard (zero eval())
# ---------------------------------------------------------------------------

_COMMENT_OR_STRING_RE = re.compile(
    r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*[\s\S]*?\*/'
)
_NOTE_KV_RE = re.compile(r"([A-Za-z_]\w*)\s*:\s*(\d+)")
_FACE_ENTRY_RE = re.compile(r"(\d+)?\s*\(([^()]*)\)")
_UNIFORM_LIST_RE = re.compile(r"^\s*(\d+)\s*\{\s*([+-]?\d+)\s*\}")
_UNIFORM_POINT_RE = re.compile(
    r"^\s*(\d+)\s*\{\s*\(\s*([^\s()]+)\s+([^\s()]+)\s+([^\s()]+)\s*\)\s*\}"
)


def _strip_comments(text: str) -> str:
    """Strip C/C++ line and block comments while preserving double-quoted strings."""
    if "//" not in text and "/*" not in text:
        return text
    return _COMMENT_OR_STRING_RE.sub(lambda m: m.group(1) or " ", text)


def _resolve_foam_file(path: Union[str, Path]) -> Path:
    """Resolve an OpenFOAM file path, transparently falling back to ``<path>.gz``."""
    p = Path(path)
    if p.is_file():
        return p
    if not str(p).endswith(".gz"):
        gz = Path(f"{p}.gz")
        if gz.is_file():
            return gz
    raise FileNotFoundError(f"OpenFOAM polyMesh file not found: {p} (also checked .gz)")


def _read_raw_bytes(path: Path) -> bytes:
    """Read raw file bytes, transparently decompressing gzip files."""
    if path.suffix == ".gz":
        with gzip.open(path, "rb") as fh:
            return fh.read()
    raw = path.read_bytes()
    if len(raw) >= 2 and raw[0] == 0x1F and raw[1] == 0x8B:
        return gzip.decompress(raw)
    return raw


def _find_foam_header_block(text: str) -> tuple[str | None, int]:
    """Locate the ``FoamFile { ... }`` block outside comments/strings.

    Returns ``(block_inner_text, end_index)`` or ``(None, 0)`` if absent.
    """
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        # Skip single-line comment
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            nl = text.find("\n", i + 2)
            i = n if nl == -1 else nl + 1
            continue
        # Skip block comment
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
            continue
        # Skip quoted string
        if ch == '"':
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == '"':
                    i += 1
                    break
                i += 1
            continue
        # Check for FoamFile keyword
        if text.startswith("FoamFile", i):
            before_ok = i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")
            after_idx = i + 8
            after_ok = after_idx >= n or not (text[after_idx].isalnum() or text[after_idx] == "_")
            if before_ok and after_ok:
                # Advance past whitespace/comments to opening '{'
                j = after_idx
                while j < n:
                    cj = text[j]
                    if cj.isspace():
                        j += 1
                    elif cj == "/" and j + 1 < n and text[j + 1] == "/":
                        nl = text.find("\n", j + 2)
                        j = n if nl == -1 else nl + 1
                    elif cj == "/" and j + 1 < n and text[j + 1] == "*":
                        end = text.find("*/", j + 2)
                        j = n if end == -1 else end + 2
                    else:
                        break
                if j < n and text[j] == "{":
                    depth = 1
                    k = j + 1
                    while k < n and depth > 0:
                        ck = text[k]
                        if ck == "/" and k + 1 < n and text[k + 1] == "/":
                            nl = text.find("\n", k + 2)
                            k = n if nl == -1 else nl + 1
                            continue
                        if ck == "/" and k + 1 < n and text[k + 1] == "*":
                            end = text.find("*/", k + 2)
                            k = n if end == -1 else end + 2
                            continue
                        if ck == '"':
                            k += 1
                            while k < n:
                                if text[k] == "\\":
                                    k += 2
                                    continue
                                if text[k] == '"':
                                    k += 1
                                    break
                                k += 1
                            continue
                        if ck == "{":
                            depth += 1
                        elif ck == "}":
                            depth -= 1
                        k += 1
                    if depth == 0:
                        return text[j + 1 : k - 1], k
                    return None, 0
        i += 1
    return None, 0


def _parse_header_entries(inner: str) -> dict[str, str]:
    """Parse ``key value;`` statements from inside a ``FoamFile { ... }`` block."""
    cleaned = _strip_comments(inner)
    header: dict[str, str] = {}
    # Split on ';' while respecting quotes
    buf: list[str] = []
    in_quotes = False
    escape = False
    statements: list[str] = []
    for ch in cleaned:
        if escape:
            buf.append(ch)
            escape = False
            continue
        if ch == "\\" and in_quotes:
            buf.append(ch)
            escape = True
            continue
        if ch == '"':
            in_quotes = not in_quotes
            buf.append(ch)
            continue
        if ch == ";" and not in_quotes:
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
        else:
            buf.append(ch)

    for stmt in statements:
        parts = stmt.split(None, 1)
        if len(parts) == 2:
            key = parts[0].strip()
            val = parts[1].strip()
            if len(val) >= 2 and val[0] == '"' and val[-1] == '"':
                val = val[1:-1]
            header[key] = val
    return header


def _guard_ascii_format(header: dict[str, str], path: Path) -> None:
    """Raise a descriptive ``ValueError`` if ``format`` is not ``ascii``."""
    fmt = header.get("format")
    if fmt is not None and fmt.strip().lower() != "ascii":
        raise ValueError(
            f"Unsupported OpenFOAM format {fmt!r} in '{path}'. "
            "Only ASCII polyMesh files are supported. Set 'writeFormat ascii;' in "
            "system/controlDict or convert the mesh with 'foamFormatConvert -constant'."
        )


def read_foam_header(path: Union[str, Path]) -> dict[str, str]:
    """Read and validate the ``FoamFile { ... }`` header of an OpenFOAM file.

    Supports uncompressed and ``.gz`` files. Raises :class:`ValueError` when
    ``format`` is not ``ascii`` (e.g. ``binary``).
    """
    resolved = _resolve_foam_file(path)
    raw = _read_raw_bytes(resolved)
    # Inspect the ASCII header prefix first so binary payloads never trigger UnicodeDecodeError
    probe_len = min(len(raw), 16384)
    head_text = raw[:probe_len].decode("latin-1")
    inner, _ = _find_foam_header_block(head_text)
    if inner is None and len(raw) > probe_len:
        head_text = raw[: min(len(raw), 65536)].decode("latin-1")
        inner, _ = _find_foam_header_block(head_text)
    if inner is None:
        return {}
    header = _parse_header_entries(inner)
    _guard_ascii_format(header, resolved)
    return header


def _read_foam_header_and_body(path: Union[str, Path]) -> tuple[dict[str, str], str]:
    """Read an ASCII OpenFOAM file (or ``.gz``) once, returning ``(header, body)``."""
    resolved = _resolve_foam_file(path)
    raw = _read_raw_bytes(resolved)
    probe_len = min(len(raw), 16384)
    head_text = raw[:probe_len].decode("latin-1")
    inner, end_idx = _find_foam_header_block(head_text)
    if inner is None and len(raw) > probe_len:
        head_text = raw[: min(len(raw), 65536)].decode("latin-1")
        inner, end_idx = _find_foam_header_block(head_text)
    header: dict[str, str] = {}
    if inner is not None:
        header = _parse_header_entries(inner)
        _guard_ascii_format(header, resolved)
    full_text = raw.decode("utf-8", errors="replace")
    if inner is not None:
        # Re-locate exact end index in UTF-8 decoded text if multibyte chars preceded header
        _, utf_end = _find_foam_header_block(full_text[: max(end_idx + 256, 16384)])
        body = full_text[utf_end if utf_end > 0 else end_idx :]
    else:
        body = full_text
    return header, body


# ---------------------------------------------------------------------------
# Path resolution
# ---------------------------------------------------------------------------

def _has_polymesh_files(directory: Path) -> bool:
    if not directory.is_dir():
        return False
    has_pts = (directory / "points").is_file() or (directory / "points.gz").is_file()
    has_faces = (directory / "faces").is_file() or (directory / "faces.gz").is_file()
    return has_pts and has_faces


def _numeric_time_dirs(case_path: Path) -> list[tuple[float, Path]]:
    found: list[tuple[float, Path]] = []
    if not case_path.is_dir():
        return found
    for entry in case_path.iterdir():
        if not entry.is_dir():
            continue
        try:
            t_val = float(entry.name)
        except ValueError:
            continue
        found.append((t_val, entry))
    found.sort(key=lambda item: item[0])
    return found


def resolve_polymesh_dir(
    case_dir: Union[str, Path],
    time: str | None = None,
    region: str | None = None,
) -> Path:
    """Resolve the ``polyMesh`` directory for an OpenFOAM case.

    Handles:
    - Direct ``polyMesh`` directory passed as ``case_dir`` (when ``time`` and
      ``region`` are ``None``).
    - Standard ``<case>/constant/polyMesh`` and ``<case>/constant/<region>/polyMesh``.
    - Explicit ``time`` (e.g. ``"0"``, ``"1"``, ``"constant"``, or ``"latestTime"``).
    """
    case_path = Path(case_dir)
    if not case_path.exists():
        raise FileNotFoundError(f"Case directory does not exist: {case_path}")

    if time is None and region is None and _has_polymesh_files(case_path):
        return case_path

    def _subdir(base: Path) -> Path:
        return (base / region / "polyMesh") if region else (base / "polyMesh")

    if time is not None:
        t_str = str(time).strip()
        if t_str == "latestTime":
            for _, t_dir in reversed(_numeric_time_dirs(case_path)):
                cand = _subdir(t_dir)
                if _has_polymesh_files(cand):
                    return cand
            const_cand = _subdir(case_path / "constant")
            if _has_polymesh_files(const_cand):
                return const_cand
            raise FileNotFoundError(
                f"No polyMesh directory found for latestTime in {case_path}"
                + (f" (region={region!r})" if region else "")
            )
        cand = _subdir(case_path / t_str)
        if cand.is_dir():
            return cand
        raise FileNotFoundError(f"polyMesh directory not found at {cand}")

    # Default (time is None): prefer constant/polyMesh, then latest numeric time dir
    const_cand = _subdir(case_path / "constant")
    if _has_polymesh_files(const_cand):
        return const_cand

    for _, t_dir in reversed(_numeric_time_dirs(case_path)):
        cand = _subdir(t_dir)
        if _has_polymesh_files(cand):
            return cand

    if const_cand.is_dir():
        return const_cand

    raise FileNotFoundError(
        f"Could not find polyMesh directory under {case_path}"
        + (f" (region={region!r})" if region else "")
    )


# ---------------------------------------------------------------------------
# File parsers (boundary, points, faces, owner/neighbour/sets)
# ---------------------------------------------------------------------------

def _extract_outer_paren_slice(body: str) -> str:
    """Return the substring inside the outermost ``( ... )`` of an OpenFOAM list."""
    open_idx = body.find("(")
    if open_idx == -1:
        return ""
    close_idx = body.rfind(")")
    if close_idx <= open_idx:
        raise ValueError("Unbalanced parentheses in OpenFOAM list file.")
    return body[open_idx + 1 : close_idx]


def _parse_in_groups(value: str) -> tuple[str, ...]:
    """Parse OpenFOAM ``inGroups`` value (both OF13 ``List<word> 1(wall)`` & ESI ``1(wall)``)."""
    open_idx = value.find("(")
    close_idx = value.rfind(")")
    if open_idx == -1 or close_idx <= open_idx:
        return ()
    inner = value[open_idx + 1 : close_idx].strip()
    if not inner:
        return ()
    tokens: list[str] = []
    for tok in inner.split():
        cleaned = tok.strip().strip('"')
        if cleaned:
            tokens.append(cleaned)
    return tuple(tokens)


def _parse_dict_entries_top_level(block: str) -> dict[str, str]:
    """Parse top-level ``key value;`` statements from a dictionary block, skipping nested ``{...}``."""
    entries: dict[str, str] = {}
    n = len(block)
    i = 0
    buf: list[str] = []
    in_quotes = False
    escape = False
    while i < n:
        ch = block[i]
        if escape:
            buf.append(ch)
            escape = False
            i += 1
            continue
        if ch == "\\" and in_quotes:
            buf.append(ch)
            escape = True
            i += 1
            continue
        if ch == '"':
            in_quotes = not in_quotes
            buf.append(ch)
            i += 1
            continue
        if not in_quotes:
            if ch == "{":
                # Skip nested sub-dictionary block completely
                depth = 1
                i += 1
                while i < n and depth > 0:
                    c2 = block[i]
                    if c2 == '"':
                        i += 1
                        while i < n:
                            if block[i] == "\\":
                                i += 2
                                continue
                            if block[i] == '"':
                                i += 1
                                break
                            i += 1
                        continue
                    if c2 == "{":
                        depth += 1
                    elif c2 == "}":
                        depth -= 1
                    i += 1
                buf = []
                continue
            if ch == ";":
                stmt = "".join(buf).strip()
                buf = []
                if stmt:
                    parts = stmt.split(None, 1)
                    if len(parts) == 2:
                        k = parts[0].strip()
                        v = parts[1].strip()
                        if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
                            v = v[1:-1]
                        entries[k] = v
                i += 1
                continue
        buf.append(ch)
        i += 1
    return entries


def parse_boundary(path: Union[str, Path]) -> list[PatchInfo]:
    """Parse an OpenFOAM ``constant/polyMesh/boundary`` file into :class:`PatchInfo` items.

    Handles Foundation v13 ``inGroups List<word> 1(wall);``, ESI ``inGroups 1(wall);``,
    arbitrary key ordering, blank lines, comments, and ``.gz`` compression.
    """
    _, body = _read_foam_header_and_body(path)
    cleaned = _strip_comments(body)
    inner = _extract_outer_paren_slice(cleaned)
    if not inner.strip():
        return []

    patches: list[PatchInfo] = []
    n = len(inner)
    i = 0
    while i < n:
        # Skip whitespace
        while i < n and inner[i].isspace():
            i += 1
        if i >= n:
            break

        # Read patch name (quoted or bare identifier)
        if inner[i] == '"':
            i += 1
            start = i
            while i < n:
                if inner[i] == "\\":
                    i += 2
                    continue
                if inner[i] == '"':
                    break
                i += 1
            patch_name = inner[start:i]
            i += 1  # consume closing quote
        else:
            start = i
            while i < n and not inner[i].isspace() and inner[i] != "{":
                i += 1
            patch_name = inner[start:i].strip()

        # Advance to '{'
        while i < n and inner[i] != "{":
            i += 1
        if i >= n or inner[i] != "{":
            break

        # Extract balanced '{ ... }' block
        depth = 1
        block_start = i + 1
        i += 1
        while i < n and depth > 0:
            ch = inner[i]
            if ch == '"':
                i += 1
                while i < n:
                    if inner[i] == "\\":
                        i += 2
                        continue
                    if inner[i] == '"':
                        i += 1
                        break
                    i += 1
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            i += 1
        block = inner[block_start : i - 1]
        kv = _parse_dict_entries_top_level(block)
        patch_type = kv.get("type", "patch")
        n_faces = int(kv.get("nFaces", "0"))
        start_face = int(kv.get("startFace", "0"))
        in_groups = _parse_in_groups(kv["inGroups"]) if "inGroups" in kv else ()
        patches.append(
            PatchInfo(
                name=patch_name,
                patch_type=patch_type,
                n_faces=n_faces,
                start_face=start_face,
                in_groups=in_groups,
            )
        )
    return patches


def parse_points(
    path: Union[str, Path],
    scale: float = 1.0,
) -> list[tuple[float, float, float]]:
    """Parse OpenFOAM ``polyMesh/points`` (ASCII or ``.gz``) into ``(x, y, z)`` tuples."""
    _, body = _read_foam_header_and_body(path)
    cleaned = _strip_comments(body)

    # Check rare uniform point list N{(x y z)}
    u_match = _UNIFORM_POINT_RE.match(cleaned)
    if u_match:
        count = int(u_match.group(1))
        pt = (
            float(u_match.group(2)) * scale,
            float(u_match.group(3)) * scale,
            float(u_match.group(4)) * scale,
        )
        return [pt] * count

    inner = _extract_outer_paren_slice(cleaned)
    if not inner.strip():
        return []

    tokens = inner.replace("(", " ").replace(")", " ").split()
    if len(tokens) % 3 != 0:
        raise ValueError(
            f"Malformed OpenFOAM points file '{path}': expected multiple of 3 coordinates, "
            f"got {len(tokens)}."
        )
    vals = [float(t) for t in tokens]
    if scale == 1.0:
        return [
            (vals[i], vals[i + 1], vals[i + 2])
            for i in range(0, len(vals), 3)
        ]
    s = float(scale)
    return [
        (vals[i] * s, vals[i + 1] * s, vals[i + 2] * s)
        for i in range(0, len(vals), 3)
    ]


def parse_faces(path: Union[str, Path]) -> list[tuple[int, ...]]:
    """Parse OpenFOAM ``polyMesh/faces`` (ASCII or ``.gz``) supporting arbitrary ``k >= 3`` polygons."""
    _, body = _read_foam_header_and_body(path)
    cleaned = _strip_comments(body)
    inner = _extract_outer_paren_slice(cleaned)
    if not inner.strip():
        return []

    faces: list[tuple[int, ...]] = []
    for match in _FACE_ENTRY_RE.finditer(inner):
        count_str = match.group(1)
        verts_str = match.group(2).strip()
        if not verts_str:
            continue
        verts = tuple(int(tok) for tok in verts_str.split())
        if count_str is not None and len(verts) != int(count_str):
            raise ValueError(
                f"Malformed face entry in '{path}': declared {count_str} vertices, got {len(verts)}."
            )
        if len(verts) < 3:
            raise ValueError(
                f"Degenerate face with fewer than 3 vertices ({len(verts)}) in '{path}'."
            )
        faces.append(verts)
    return faces


def parse_label_list(path: Union[str, Path]) -> tuple[list[int], dict[str, int]]:
    """Parse OpenFOAM integer list files (``owner``, ``neighbour``, ``sets/*``).

    Handles multiline ``N(...)``, inline ``N(...)``, uniform ``N{v}``, empty ``0()``,
    and parses integer metadata from the header ``note`` string (``nPoints``,
    ``nCells``, ``nFaces``, ``nInternalFaces``).
    """
    header, body = _read_foam_header_and_body(path)
    meta: dict[str, int] = {}
    note = header.get("note", "")
    if note:
        for k, v in _NOTE_KV_RE.findall(note):
            meta[k] = int(v)

    cleaned = _strip_comments(body)
    u_match = _UNIFORM_LIST_RE.match(cleaned)
    if u_match:
        count = int(u_match.group(1))
        val = int(u_match.group(2))
        return ([val] * count, meta)

    inner = _extract_outer_paren_slice(cleaned).strip()
    if not inner:
        return ([], meta)
    values = [int(tok) for tok in inner.split()]
    return (values, meta)


# ---------------------------------------------------------------------------
# PolyMesh data model & geometry operations
# ---------------------------------------------------------------------------

def _downsample_indices(total: int, max_items: int) -> list[int]:
    """Return deterministic stride-sampled indices in ``[0, total)`` of length ``max_items``."""
    if max_items <= 0 or total <= 0:
        return []
    if total <= max_items:
        return list(range(total))
    step = total / float(max_items)
    return [int(i * step) for i in range(max_items)]


def _quantize_point(pt: tuple[float, float, float], digits: int = 6) -> tuple[float, float, float]:
    # Normalize -0.0 to 0.0 for deterministic deduplication keys
    x = round(pt[0], digits)
    y = round(pt[1], digits)
    z = round(pt[2], digits)
    return (0.0 if x == 0.0 else x, 0.0 if y == 0.0 else y, 0.0 if z == 0.0 else z)


@dataclass
class PolyMesh:
    """In-memory representation of an OpenFOAM ``polyMesh`` with geometry & slicing methods."""

    points: list[tuple[float, float, float]]
    faces: list[tuple[int, ...]]
    owner: list[int] = field(default_factory=list)
    neighbour: list[int] = field(default_factory=list)
    patches: list[PatchInfo] = field(default_factory=list)
    sets: dict[str, MeshSet] = field(default_factory=dict)
    n_cells: int = 0
    n_internal_faces: int = 0
    polymesh_dir: Path | None = None

    def bounding_box(
        self,
    ) -> tuple[tuple[float, float, float], tuple[float, float, float]] | None:
        """Return ``((xmin, ymin, zmin), (xmax, ymax, zmax))`` or ``None`` if empty."""
        if not self.points:
            return None
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        zs = [p[2] for p in self.points]
        return ((min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs)))

    def _get_patch(self, patch_name: str) -> PatchInfo:
        for p in self.patches:
            if p.name == patch_name:
                return p
        raise KeyError(f"Patch {patch_name!r} not found in polyMesh.")

    def _select_patches(
        self,
        patch_filter: Sequence[str] | None = None,
        exclude_patches: Sequence[str] | None = None,
    ) -> list[PatchInfo]:
        selected: list[PatchInfo] = []
        for p in self.patches:
            if patch_filter:
                if not any(fnmatchcase(p.name, pat) for pat in patch_filter):
                    continue
            if exclude_patches:
                if any(fnmatchcase(p.name, pat) for pat in exclude_patches):
                    continue
            selected.append(p)
        return selected

    def _compact_faces(
        self,
        face_indices: Sequence[int],
    ) -> tuple[list[list[float]], list[list[int]]]:
        """Compact referenced vertices and preserve 3/4-gons while fan-triangulating ``k > 4``."""
        vert_map: dict[int, int] = {}
        vertices: list[list[float]] = []
        out_faces: list[list[int]] = []
        all_points = self.points
        all_faces = self.faces
        n_faces_total = len(all_faces)

        for fi in face_indices:
            if fi < 0 or fi >= n_faces_total:
                continue
            raw_face = all_faces[fi]
            if len(raw_face) < 3:
                continue
            local: list[int] = []
            for gi in raw_face:
                li = vert_map.get(gi)
                if li is None:
                    li = len(vertices)
                    vert_map[gi] = li
                    px, py, pz = all_points[gi]
                    vertices.append([px, py, pz])
                local.append(li)
            k = len(local)
            if k <= 4:
                out_faces.append(local)
            else:
                v0 = local[0]
                for idx in range(1, k - 1):
                    out_faces.append([v0, local[idx], local[idx + 1]])
        return vertices, out_faces

    def patch_compact_mesh(self, patch_name: str) -> dict[str, Any]:
        """Extract a single boundary patch as a compacted vertex/face dict.

        3- and 4-vertex faces are preserved verbatim; ``k > 4`` polyhedral faces
        are fan-triangulated for universal CAD/Grasshopper compatibility.
        """
        patch = self._get_patch(patch_name)
        end_face = min(patch.start_face + patch.n_faces, len(self.faces))
        face_range = range(patch.start_face, end_face) if patch.n_faces > 0 else ()
        vertices, faces = self._compact_faces(face_range)
        return {
            "name": patch.name,
            "patch_type": patch.patch_type,
            "n_faces": patch.n_faces,
            "start_face": patch.start_face,
            "in_groups": list(patch.in_groups),
            "vertices": vertices,
            "faces": faces,
        }

    def patch_mesh3d(self, patch_name: str) -> Any:
        """Return a ``ladybug_geometry.geometry3d.mesh.Mesh3D`` for ``patch_name``."""
        from ladybug_geometry.geometry3d.mesh import Mesh3D
        from ladybug_geometry.geometry3d.pointvector import Point3D

        compact = self.patch_compact_mesh(patch_name)
        if not compact["faces"]:
            raise ValueError(f"Patch {patch_name!r} has no faces to construct a Mesh3D.")
        pts = [Point3D(v[0], v[1], v[2]) for v in compact["vertices"]]
        fcs = [tuple(f) for f in compact["faces"]]
        return Mesh3D(pts, fcs)

    def all_patch_compact_meshes(
        self,
        patch_filter: Sequence[str] | None = None,
        exclude_patches: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Extract compacted meshes for boundary patches matching optional ``fnmatch`` globs."""
        selected = self._select_patches(patch_filter=patch_filter, exclude_patches=exclude_patches)
        return [self.patch_compact_mesh(p.name) for p in selected]

    def all_patch_meshes(
        self,
        patch_filter: Sequence[str] | None = None,
        exclude_patches: Sequence[str] | None = None,
    ) -> dict[str, Any]:
        """Return ``{patch_name: Mesh3D}`` for non-empty patches matching optional globs."""
        selected = self._select_patches(patch_filter=patch_filter, exclude_patches=exclude_patches)
        return {
            p.name: self.patch_mesh3d(p.name)
            for p in selected
            if p.n_faces > 0
        }

    def extract_set_geometry(
        self,
        set_name: str,
        *,
        max_faces: int = 20000,
    ) -> dict[str, Any]:
        """Extract compacted geometry for a ``faceSet``, ``cellSet``, or ``pointSet``."""
        if set_name not in self.sets:
            raise KeyError(f"Mesh set {set_name!r} not found in polyMesh.sets.")
        mset = self.sets[set_name]
        sclass = mset.set_class

        if sclass == "faceSet":
            valid = [fi for fi in mset.indices if 0 <= fi < len(self.faces)]
            total_count = len(valid)
            truncated = False
            if max_faces is not None and len(valid) > max_faces:
                valid = valid[:max_faces]
                truncated = True
            vertices, faces = self._compact_faces(valid)
            return {
                "name": mset.name,
                "class": "faceSet",
                "count": total_count,
                "vertices": vertices,
                "faces": faces,
                "truncated": truncated,
            }

        if sclass == "cellSet":
            target_cells = {c for c in mset.indices if c >= 0}
            total_count = len(mset.indices)
            cell_faces: list[int] = []
            seen_faces: set[int] = set()
            # Accumulate face centroids per selected cell for clean cell centers
            acc_x: dict[int, float] = {c: 0.0 for c in target_cells}
            acc_y: dict[int, float] = {c: 0.0 for c in target_cells}
            acc_z: dict[int, float] = {c: 0.0 for c in target_cells}
            acc_n: dict[int, int] = {c: 0 for c in target_cells}

            all_pts = self.points
            all_faces = self.faces
            n_own = len(self.owner)
            n_nb = len(self.neighbour)

            for fi in range(min(len(all_faces), n_own)):
                o = self.owner[fi]
                nb = self.neighbour[fi] if fi < n_nb else -1
                o_hit = o in target_cells
                nb_hit = nb in target_cells
                if not (o_hit or nb_hit):
                    continue
                if fi not in seen_faces:
                    seen_faces.add(fi)
                    cell_faces.append(fi)
                face_verts = all_faces[fi]
                k = len(face_verts)
                if k > 0:
                    inv_k = 1.0 / k
                    fx = sum(all_pts[vi][0] for vi in face_verts) * inv_k
                    fy = sum(all_pts[vi][1] for vi in face_verts) * inv_k
                    fz = sum(all_pts[vi][2] for vi in face_verts) * inv_k
                    if o_hit:
                        acc_x[o] += fx
                        acc_y[o] += fy
                        acc_z[o] += fz
                        acc_n[o] += 1
                    if nb_hit:
                        acc_x[nb] += fx
                        acc_y[nb] += fy
                        acc_z[nb] += fz
                        acc_n[nb] += 1

            centers: list[list[float]] = []
            for c in mset.indices:
                cnt = acc_n.get(c, 0)
                if cnt > 0:
                    inv_c = 1.0 / cnt
                    centers.append([acc_x[c] * inv_c, acc_y[c] * inv_c, acc_z[c] * inv_c])

            truncated = False
            if max_faces is not None and len(cell_faces) > max_faces:
                cell_faces = cell_faces[:max_faces]
                truncated = True
            vertices, faces = self._compact_faces(cell_faces)
            return {
                "name": mset.name,
                "class": "cellSet",
                "count": total_count,
                "vertices": vertices,
                "faces": faces,
                "centers": centers,
                "truncated": truncated,
            }

        if sclass == "pointSet":
            n_pts = len(self.points)
            pts = [
                [self.points[pi][0], self.points[pi][1], self.points[pi][2]]
                for pi in mset.indices
                if 0 <= pi < n_pts
            ]
            return {
                "name": mset.name,
                "class": "pointSet",
                "count": len(mset.indices),
                "points": pts,
                "truncated": False,
            }

        raise ValueError(f"Unsupported OpenFOAM set class {sclass!r} for set {set_name!r}.")

    def slice_mesh(
        self,
        origin: Sequence[float],
        normal: Sequence[float],
        *,
        thickness: float | None = None,
        include_boundary: bool = True,
        max_faces: int = 50000,
    ) -> dict[str, Any]:
        """Slice the mesh with a plane ``dot(p - origin, normal) == 0``.

        Computes exact deduplicated 2D plane-face intersection wireframe segments
        (``edges``) AND a compacted cut-face mesh (``vertices``, ``faces``) for all
        faces intersecting the plane (or lying within ``|d| <= thickness / 2``).
        """
        ox, oy, oz = float(origin[0]), float(origin[1]), float(origin[2])
        nx, ny, nz = float(normal[0]), float(normal[1]), float(normal[2])
        mag = math.sqrt(nx * nx + ny * ny + nz * nz)
        if mag <= 1e-15:
            raise ValueError("Slice plane normal must be a non-zero vector.")
        nx, ny, nz = nx / mag, ny / mag, nz / mag

        all_pts = self.points
        all_faces = self.faces
        if not all_pts or not all_faces:
            return {
                "origin": [ox, oy, oz],
                "normal": [nx, ny, nz],
                "thickness": thickness,
                "n_cut_faces": 0,
                "n_edges": 0,
                "vertices": [],
                "faces": [],
                "edges": [],
                "truncated": False,
            }

        # Precompute signed distance to plane for all vertices in one pass
        dists = [
            (px - ox) * nx + (py - oy) * ny + (pz - oz) * nz
            for px, py, pz in all_pts
        ]

        bbox = self.bounding_box()
        if bbox is not None:
            dx = bbox[1][0] - bbox[0][0]
            dy = bbox[1][1] - bbox[0][1]
            dz = bbox[1][2] - bbox[0][2]
            diag = max(1.0, math.sqrt(dx * dx + dy * dy + dz * dz))
        else:
            diag = 1.0
        eps = 1e-9 * diag
        pt_tol_sq = (max(1e-7, eps * 10.0)) ** 2
        half_thick = abs(float(thickness)) * 0.5 if thickness is not None else 0.0

        face_limit = len(all_faces) if include_boundary else min(self.n_internal_faces, len(all_faces))

        selected_faces: list[int] = []
        edge_keys: set[tuple[tuple[float, float, float], tuple[float, float, float]]] = set()
        edges: list[list[list[float]]] = []

        def _add_edge(p0: tuple[float, float, float], p1: tuple[float, float, float]) -> None:
            k0 = _quantize_point(p0)
            k1 = _quantize_point(p1)
            if k0 == k1:
                return
            key = (k0, k1) if k0 < k1 else (k1, k0)
            if key not in edge_keys:
                edge_keys.add(key)
                edges.append([[p0[0], p0[1], p0[2]], [p1[0], p1[1], p1[2]]])

        for fi in range(face_limit):
            face = all_faces[fi]
            k = len(face)
            if k < 3:
                continue
            ds = [dists[vi] for vi in face]
            dmin = min(ds)
            dmax = max(ds)

            intersects_plane = dmin <= eps and dmax >= -eps
            if thickness is not None:
                in_band = dmin <= half_thick + eps and dmax >= -half_thick - eps
            else:
                in_band = intersects_plane

            if not in_band:
                continue

            selected_faces.append(fi)

            if not intersects_plane:
                continue

            # Coplanar face: all polygon edges lie directly on the slice plane
            if abs(dmin) <= eps and abs(dmax) <= eps:
                for j in range(k):
                    _add_edge(all_pts[face[j]], all_pts[face[(j + 1) % k]])
                continue

            # Transverse face-plane crossing
            crossings: list[tuple[float, float, float]] = []
            for j in range(k):
                da = ds[j]
                jn = (j + 1) % k
                db = ds[jn]
                if abs(da) <= eps:
                    crossings.append(all_pts[face[j]])
                elif (da < -eps and db > eps) or (da > eps and db < -eps):
                    t = da / (da - db)
                    pa = all_pts[face[j]]
                    pb = all_pts[face[jn]]
                    crossings.append(
                        (
                            pa[0] + t * (pb[0] - pa[0]),
                            pa[1] + t * (pb[1] - pa[1]),
                            pa[2] + t * (pb[2] - pa[2]),
                        )
                    )

            if len(crossings) < 2:
                continue

            # Deduplicate crossing points within tolerance
            unique_pts: list[tuple[float, float, float]] = []
            for pt in crossings:
                dup = False
                for ex in unique_pts:
                    ddx = pt[0] - ex[0]
                    ddy = pt[1] - ex[1]
                    ddz = pt[2] - ex[2]
                    if (ddx * ddx + ddy * ddy + ddz * ddz) <= pt_tol_sq:
                        dup = True
                        break
                if not dup:
                    unique_pts.append(pt)

            if len(unique_pts) == 2:
                _add_edge(unique_pts[0], unique_pts[1])
            elif len(unique_pts) > 2:
                # Sort points along principal line direction and emit pairs
                anchor = unique_pts[0]
                far = max(
                    unique_pts[1:],
                    key=lambda p: (
                        (p[0] - anchor[0]) ** 2
                        + (p[1] - anchor[1]) ** 2
                        + (p[2] - anchor[2]) ** 2
                    ),
                )
                ux = far[0] - anchor[0]
                uy = far[1] - anchor[1]
                uz = far[2] - anchor[2]
                ordered = sorted(
                    unique_pts,
                    key=lambda p: (p[0] - anchor[0]) * ux + (p[1] - anchor[1]) * uy + (p[2] - anchor[2]) * uz,
                )
                if len(ordered) == 3:
                    _add_edge(ordered[0], ordered[-1])
                else:
                    for idx in range(0, len(ordered) - 1, 2):
                        _add_edge(ordered[idx], ordered[idx + 1])

        total_cut = len(selected_faces)
        truncated = False
        if max_faces is not None and total_cut > max_faces:
            selected_faces = selected_faces[:max_faces]
            truncated = True

        vertices, faces = self._compact_faces(selected_faces)
        return {
            "origin": [ox, oy, oz],
            "normal": [nx, ny, nz],
            "thickness": thickness,
            "n_cut_faces": total_cut,
            "n_edges": len(edges),
            "vertices": vertices,
            "faces": faces,
            "edges": edges,
            "truncated": truncated,
        }

    def extract_inner_mesh(self, *, max_faces: int = 50000) -> dict[str, Any]:
        """Extract internal faces as a compacted mesh with deterministic downsampling."""
        n_total = min(self.n_internal_faces, len(self.faces))
        truncated = False
        if max_faces is not None and n_total > max_faces:
            indices = _downsample_indices(n_total, max_faces)
            truncated = True
        else:
            indices = list(range(n_total))
        vertices, faces = self._compact_faces(indices)
        return {
            "vertices": vertices,
            "faces": faces,
            "n_total_internal_faces": n_total,
            "truncated": truncated,
        }

    def compute_cell_centers(
        self,
        *,
        max_points: int | None = None,
    ) -> tuple[list[list[float]], bool]:
        """Compute cell centroids from ``owner``/``neighbour`` and face centroids.

        Applies deterministic stride downsampling when ``max_points`` is exceeded.
        """
        if not self.owner or not self.faces or not self.points:
            return ([], False)

        n_cells = self.n_cells
        if n_cells <= 0:
            max_own = max(self.owner)
            max_nb = max(self.neighbour) if self.neighbour else -1
            n_cells = max(max_own, max_nb) + 1
        if n_cells <= 0:
            return ([], False)

        cx = [0.0] * n_cells
        cy = [0.0] * n_cells
        cz = [0.0] * n_cells
        cnt = [0] * n_cells

        all_pts = self.points
        all_faces = self.faces
        owner = self.owner
        neighbour = self.neighbour
        n_nb = len(neighbour)
        n_loop = min(len(all_faces), len(owner))

        for fi in range(n_loop):
            face = all_faces[fi]
            k = len(face)
            if k == 0:
                continue
            inv_k = 1.0 / k
            fx = 0.0
            fy = 0.0
            fz = 0.0
            for vi in face:
                px, py, pz = all_pts[vi]
                fx += px
                fy += py
                fz += pz
            fx *= inv_k
            fy *= inv_k
            fz *= inv_k

            o = owner[fi]
            if 0 <= o < n_cells:
                cx[o] += fx
                cy[o] += fy
                cz[o] += fz
                cnt[o] += 1
            if fi < n_nb:
                nb = neighbour[fi]
                if 0 <= nb < n_cells:
                    cx[nb] += fx
                    cy[nb] += fy
                    cz[nb] += fz
                    cnt[nb] += 1

        centers: list[list[float]] = []
        for ci in range(n_cells):
            c = cnt[ci]
            if c > 0:
                inv_c = 1.0 / c
                centers.append([cx[ci] * inv_c, cy[ci] * inv_c, cz[ci] * inv_c])

        if max_points is not None and len(centers) > max_points:
            idxs = _downsample_indices(len(centers), max_points)
            return ([centers[i] for i in idxs], True)
        return (centers, False)

    def mesh_points(
        self,
        *,
        max_points: int | None = None,
    ) -> tuple[list[list[float]], bool]:
        """Return mesh vertices as ``[[x, y, z], ...]`` with optional deterministic downsampling."""
        total = len(self.points)
        if max_points is not None and total > max_points:
            idxs = _downsample_indices(total, max_points)
            return (
                [[self.points[i][0], self.points[i][1], self.points[i][2]] for i in idxs],
                True,
            )
        return ([[p[0], p[1], p[2]] for p in self.points], False)


# ---------------------------------------------------------------------------
# High-level loader
# ---------------------------------------------------------------------------

def _load_mesh_sets(polymesh_dir: Path) -> dict[str, MeshSet]:
    """Load all ``faceSet``, ``cellSet``, and ``pointSet`` files under ``polyMesh/sets``."""
    sets_dir = polymesh_dir / "sets"
    if not sets_dir.is_dir():
        return {}

    # Deduplicate foo vs foo.gz (prefer uncompressed if both exist)
    candidates: dict[str, Path] = {}
    for entry in sorted(sets_dir.iterdir(), key=lambda p: p.name):
        if not entry.is_file():
            continue
        name = entry.name
        if name.endswith(".gz"):
            base = name[:-3]
            candidates.setdefault(base, entry)
        else:
            candidates[name] = entry

    loaded: dict[str, MeshSet] = {}
    for set_name, set_path in sorted(candidates.items()):
        try:
            header = read_foam_header(set_path)
        except ValueError:
            # Propagate binary format guard clearly
            raise
        except Exception:
            continue
        set_class = header.get("class", "")
        if set_class not in ("faceSet", "cellSet", "pointSet"):
            continue
        indices, _ = parse_label_list(set_path)
        loaded[set_name] = MeshSet(name=set_name, set_class=set_class, indices=indices)
    return loaded


def read_poly_mesh(
    case_dir: Union[str, Path],
    *,
    time: str | None = None,
    region: str | None = None,
    load_owner_neighbour: bool = True,
    load_sets: bool = True,
    scale: float = 1.0,
) -> PolyMesh:
    """Read an OpenFOAM ``polyMesh`` directory into a :class:`PolyMesh` instance."""
    pm_dir = resolve_polymesh_dir(case_dir, time=time, region=region)
    points = parse_points(pm_dir / "points", scale=scale)
    faces = parse_faces(pm_dir / "faces")

    patches: list[PatchInfo] = []
    if (pm_dir / "boundary").is_file() or (pm_dir / "boundary.gz").is_file():
        patches = parse_boundary(pm_dir / "boundary")

    owner: list[int] = []
    neighbour: list[int] = []
    owner_meta: dict[str, int] = {}
    if load_owner_neighbour:
        if (pm_dir / "owner").is_file() or (pm_dir / "owner.gz").is_file():
            owner, owner_meta = parse_label_list(pm_dir / "owner")
        if (pm_dir / "neighbour").is_file() or (pm_dir / "neighbour.gz").is_file():
            neighbour, _ = parse_label_list(pm_dir / "neighbour")

    # Determine n_internal_faces
    if neighbour:
        n_internal_faces = len(neighbour)
    elif "nInternalFaces" in owner_meta:
        n_internal_faces = owner_meta["nInternalFaces"]
    elif patches:
        non_empty_starts = [p.start_face for p in patches if p.n_faces > 0]
        n_internal_faces = min(non_empty_starts) if non_empty_starts else len(faces)
    else:
        n_internal_faces = len(faces)

    # Determine n_cells
    if "nCells" in owner_meta:
        n_cells = owner_meta["nCells"]
    elif owner:
        max_nb = max(neighbour) if neighbour else -1
        n_cells = max(max(owner), max_nb) + 1
    else:
        n_cells = 0

    sets = _load_mesh_sets(pm_dir) if load_sets else {}

    return PolyMesh(
        points=points,
        faces=faces,
        owner=owner,
        neighbour=neighbour,
        patches=patches,
        sets=sets,
        n_cells=n_cells,
        n_internal_faces=n_internal_faces,
        polymesh_dir=pm_dir,
    )
