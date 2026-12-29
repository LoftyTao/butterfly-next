"""butterfly-openfoam: OpenFOAM Foundation v13 & ESI extension for Butterfly."""
from __future__ import annotations

__version__ = "0.1.0"

from .meshing import run_check_mesh
from .monitor import ExecutionMonitor, StageInfo, render_sparkline
from .multiregion import (
    run_multiregion_case,
    run_multiregion_mesh,
    write_multiregion_case,
)
from .polymesh import MeshSet, PatchInfo, PolyMesh, read_poly_mesh
from .postprocess import postprocess_case
from .tui import render_frame, resolve_ui_mode, run_with_ui
from .wsl import mutate_control_dict_stop_at, trigger_write_now

__all__ = [
    "__version__",
    "ExecutionMonitor",
    "MeshSet",
    "PatchInfo",
    "PolyMesh",
    "StageInfo",
    "mutate_control_dict_stop_at",
    "postprocess_case",
    "read_poly_mesh",
    "render_frame",
    "render_sparkline",
    "resolve_ui_mode",
    "run_check_mesh",
    "run_multiregion_case",
    "run_multiregion_mesh",
    "run_with_ui",
    "trigger_write_now",
    "write_multiregion_case",
]

# Auto-extend butterfly-core when butterfly is installed
try:
    import butterfly_openfoam._extend_butterfly  # noqa: F401
except ImportError:
    pass
