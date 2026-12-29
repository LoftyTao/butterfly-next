"""Parser for OpenFOAM ``checkMesh`` output (Foundation v13 & ESI v2406/v2412)."""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any


@dataclass
class ParsedCheckMesh:
    """Structured mesh statistics and quality diagnostics from ``checkMesh``."""

    cells: int = 0
    points: int = 0
    faces: int = 0
    internal_faces: int = 0
    faces_per_cell: float = 0.0
    boundary_patches: int = 0
    cell_types: dict[str, int] = field(default_factory=dict)
    bounding_box_min: tuple[float, float, float] | None = None
    bounding_box_max: tuple[float, float, float] | None = None
    max_non_orthogonality: float = 0.0
    avg_non_orthogonality: float = 0.0
    n_severely_non_orthogonal: int = 0
    max_skewness: float = 0.0
    max_aspect_ratio: float = 1.0
    min_volume: float = 0.0
    max_volume: float = 0.0
    total_volume: float = 0.0
    min_face_area: float = 0.0
    max_face_area: float = 0.0
    n_failed_checks: int = 0
    passed: bool = False
    warnings: list[str] = field(default_factory=list)
    remediation_hints: list[str] = field(default_factory=list)
    failed_sets: dict[str, int] = field(default_factory=dict)

    @property
    def recommended_non_orthogonal_correctors(self) -> int:
        if self.max_non_orthogonality < 60.0:
            return 0
        if self.max_non_orthogonality < 65.0:
            return 1
        if self.max_non_orthogonality < 75.0:
            return 2
        return 3

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "MeshQualityReport",
            "passed": self.passed,
            "n_cells": self.cells,
            "n_faces": self.faces,
            "n_points": self.points,
            "max_non_orthogonality": self.max_non_orthogonality,
            "avg_non_orthogonality": self.avg_non_orthogonality,
            "max_skewness": self.max_skewness,
            "max_aspect_ratio": self.max_aspect_ratio,
            "min_volume": self.min_volume,
            "n_failed_checks": self.n_failed_checks,
            "cell_types": dict(self.cell_types),
            "warnings": list(self.warnings),
            "remediation_hints": list(self.remediation_hints),
        }

    def to_mesh_quality_report(self) -> Any:
        """Convert to ``butterfly.mesh.MeshQualityReport`` when ``butterfly-core`` is installed."""
        try:
            from butterfly.mesh import MeshQualityReport
        except ImportError:
            return self

        import inspect

        sig = inspect.signature(MeshQualityReport.__init__)
        params = set(sig.parameters.keys()) - {"self"}
        candidates = {
            "cells": self.cells,
            "n_cells": self.cells,
            "points": self.points,
            "n_points": self.points,
            "faces": self.faces,
            "n_faces": self.faces,
            "internal_faces": self.internal_faces,
            "max_non_orthogonality": self.max_non_orthogonality,
            "avg_non_orthogonality": self.avg_non_orthogonality,
            "max_skewness": self.max_skewness,
            "max_aspect_ratio": self.max_aspect_ratio,
            "min_volume": self.min_volume,
            "min_face_area": self.min_face_area,
            "n_severely_non_orthogonal": self.n_severely_non_orthogonal,
            "n_failed_checks": self.n_failed_checks,
            "passed": self.passed,
            "warnings": list(self.warnings),
            "remediation_hints": list(self.remediation_hints),
            "cell_types": dict(self.cell_types),
        }
        kwargs = {k: v for k, v in candidates.items() if k in params}
        return MeshQualityReport(**kwargs)


_INT_PATTERNS = {
    "points": re.compile(r"^\s*points:\s+(\d+)"),
    "faces": re.compile(r"^\s*faces:\s+(\d+)"),
    "internal_faces": re.compile(r"^\s*internal faces:\s+(\d+)"),
    "cells": re.compile(r"^\s*cells:\s+(\d+)"),
    "boundary_patches": re.compile(r"^\s*boundary patches:\s+(\d+)"),
}

_CELL_TYPE_PATTERNS = {
    "hexahedra": re.compile(r"^\s*hexahedra:\s+(\d+)"),
    "prisms": re.compile(r"^\s*prisms:\s+(\d+)"),
    "wedges": re.compile(r"^\s*wedges:\s+(\d+)"),
    "pyramids": re.compile(r"^\s*pyramids:\s+(\d+)"),
    "tet_wedges": re.compile(r"^\s*tet wedges:\s+(\d+)"),
    "tetrahedra": re.compile(r"^\s*tetrahedra:\s+(\d+)"),
    "polyhedra": re.compile(r"^\s*polyhedra:\s+(\d+)"),
}

_NUM = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
_FACES_PER_CELL_RE = re.compile(rf"^\s*faces per cell:\s+({_NUM})")
_BBOX_RE = re.compile(
    r"Overall domain bounding box\s+\(([^)]+)\)\s+\(([^)]+)\)"
)
_NON_ORTHO_RE = re.compile(
    rf"Mesh non-orthogonality Max:\s*({_NUM})\s+average:\s*({_NUM})"
)
_SEVERE_NON_ORTHO_RE = re.compile(
    r"Number of severely non-orthogonal(?:\s*\([^)]*\))?\s+faces:\s*(\d+)"
)
_WRITING_SET_RE = re.compile(r"<<\s*Writing\s+(\d+)\s+.*?\bto\s+set\s+(\S+)")
_SKEWNESS_RE = re.compile(rf"Max skewness\s*=\s*({_NUM})")
_ASPECT_RE = re.compile(rf"Max aspect ratio\s*=\s*({_NUM})")
_VOLUME_RE = re.compile(
    rf"Min volume\s*=\s*({_NUM})\.\s*Max volume\s*=\s*({_NUM})\.\s*Total volume\s*=\s*({_NUM})"
)
_FACE_AREA_RE = re.compile(
    rf"Minimum face area\s*=\s*({_NUM})\.\s*Maximum face area\s*=\s*({_NUM})"
)
_FAILED_RE = re.compile(r"Failed\s+(\d+)\s+mesh checks")


def parse_check_mesh(
    log_text: str,
    *,
    max_non_ortho_limit: float = 70.0,
    max_skewness_limit: float = 4.0,
    max_aspect_ratio_limit: float = 100.0,
) -> ParsedCheckMesh:
    """Parse ``checkMesh`` stdout into a :class:`ParsedCheckMesh` report."""
    report = ParsedCheckMesh()
    mesh_ok_seen = False

    for line in log_text.splitlines():
        stripped = line.strip()
        for attr, pat in _INT_PATTERNS.items():
            m = pat.match(line)
            if m:
                setattr(report, attr, int(m.group(1)))
                break

        for ctype, pat in _CELL_TYPE_PATTERNS.items():
            m = pat.match(line)
            if m:
                report.cell_types[ctype] = int(m.group(1))
                break

        m = _FACES_PER_CELL_RE.match(line)
        if m:
            report.faces_per_cell = float(m.group(1))
            continue

        m = _BBOX_RE.search(line)
        if m:
            pmin = tuple(float(x) for x in m.group(1).split())
            pmax = tuple(float(x) for x in m.group(2).split())
            if len(pmin) == 3 and len(pmax) == 3:
                report.bounding_box_min = pmin  # type: ignore[assignment]
                report.bounding_box_max = pmax  # type: ignore[assignment]
            continue

        m = _NON_ORTHO_RE.search(line)
        if m:
            report.max_non_orthogonality = float(m.group(1))
            report.avg_non_orthogonality = float(m.group(2))
            continue

        m = _SEVERE_NON_ORTHO_RE.search(line)
        if m:
            report.n_severely_non_orthogonal = int(m.group(1))
            continue

        m = _WRITING_SET_RE.search(line)
        if m:
            set_count = int(m.group(1))
            set_name = m.group(2).rstrip(".,;:")
            if set_name:
                report.failed_sets[set_name] = set_count
            continue

        m = _SKEWNESS_RE.search(line)
        if m:
            report.max_skewness = float(m.group(1))
            if "not ok" in stripped.lower():
                report.warnings.append(stripped)
            continue

        m = _ASPECT_RE.search(line)
        if m:
            report.max_aspect_ratio = float(m.group(1))
            continue

        m = _VOLUME_RE.search(line)
        if m:
            report.min_volume = float(m.group(1))
            report.max_volume = float(m.group(2))
            report.total_volume = float(m.group(3))
            continue

        m = _FACE_AREA_RE.search(line)
        if m:
            report.min_face_area = float(m.group(1))
            report.max_face_area = float(m.group(2))
            continue

        m = _FAILED_RE.search(line)
        if m:
            report.n_failed_checks = int(m.group(1))
            report.warnings.append(stripped)
            continue

        if stripped == "Mesh OK.":
            mesh_ok_seen = True
            continue

        if stripped.startswith("***") or "Error" in stripped or "not OK" in stripped:
            if stripped not in report.warnings:
                report.warnings.append(stripped)

    # Evaluate quality gates & actionable hints
    if report.max_non_orthogonality >= max_non_ortho_limit:
        msg = (
            f"High non-orthogonality ({report.max_non_orthogonality:.1f} deg "
            f">= {max_non_ortho_limit:.1f} deg)."
        )
        if msg not in report.warnings:
            report.warnings.append(msg)
        report.remediation_hints.append(
            "Increase nNonOrthogonalCorrectors to 2 and use limited snGradSchemes (0.5), "
            "or reduce boundary layer count around acute corners."
        )
    elif report.max_non_orthogonality >= 65.0:
        report.remediation_hints.append(
            "Use nNonOrthogonalCorrectors 2 in fvSolution for stability."
        )

    if report.max_skewness > max_skewness_limit:
        msg = f"High skewness ({report.max_skewness:.2f} > {max_skewness_limit:.2f})."
        if msg not in report.warnings:
            report.warnings.append(msg)
        report.remediation_hints.append(
            "Increase nCellsBetweenLevels to 3 or refine background blockMesh near complex edges."
        )

    if report.max_aspect_ratio > max_aspect_ratio_limit:
        msg = f"High aspect ratio ({report.max_aspect_ratio:.1f} > {max_aspect_ratio_limit:.1f})."
        if msg not in report.warnings:
            report.warnings.append(msg)
        report.remediation_hints.append(
            "Ensure background blockMesh cells are nearly cubic inside the refinement zone."
        )

    if report.min_volume < 0.0:
        report.warnings.append(f"Negative cell volume detected ({report.min_volume:.3e}).")
        report.remediation_hints.append(
            "Check STL surface orientation/watertightness and relax snappyHexMesh layer settings."
        )

    report.passed = (
        mesh_ok_seen
        and report.n_failed_checks == 0
        and report.cells > 0
        and report.min_volume >= 0.0
    )
    return report
