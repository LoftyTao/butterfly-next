"""Pure-Python execution state machine, log parser, and graceful controller for OpenFOAM runs.

Shared by ``butterfly-openfoam``, ``butterfly-umcf``, and ``butterfly-carbonfly``
with zero external dependencies (Python 3.10+ standard library only).
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import math
from pathlib import Path
import re
import subprocess
import threading
import time
import uuid
from typing import Any, Callable, Sequence

from .wsl import (
    CommandResult,
    WSLConfig,
    _CONT_RE,
    _SOLVE_RE,
    _TIME_RE,
    kill_wsl_run_processes,
    trigger_write_now,
)


# ---------------------------------------------------------------------------
# Sparklines & formatting helpers
# ---------------------------------------------------------------------------

_BLOCK_CHARS = "▁▂▃▄▅▆▇█"
_BRAILLE_CHARS = "⠀⢀⣠⣴⣾"


def render_sparkline(
    values: Sequence[float],
    width: int = 16,
    *,
    log_scale: bool = True,
    style: str = "block",
) -> str:
    """Render a compact Unicode sparkline for a sequence of numeric values.

    For residuals (``log_scale=True``), plots ``log10(max(abs(v), 1e-16))`` so
    exponential multi-decade convergence trends render smoothly.
    """
    if width <= 0 or not values:
        return ""

    chars = _BRAILLE_CHARS if style == "braille" else _BLOCK_CHARS
    n_levels = len(chars)

    # Convert to finite floats
    cleaned: list[float] = []
    for v in values:
        try:
            fv = float(v)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(fv):
            continue
        if log_scale:
            cleaned.append(math.log10(max(abs(fv), 1e-16)))
        else:
            cleaned.append(fv)

    if not cleaned:
        return ""

    # Downsample by bucket average if longer than target width
    if len(cleaned) > width:
        sampled: list[float] = []
        step = len(cleaned) / float(width)
        for i in range(width):
            lo = int(i * step)
            hi = max(lo + 1, int((i + 1) * step))
            bucket = cleaned[lo:hi]
            sampled.append(sum(bucket) / float(len(bucket)))
    else:
        sampled = cleaned

    vmin = min(sampled)
    vmax = max(sampled)
    span = vmax - vmin
    if span <= 1e-12:
        mid = chars[n_levels // 2]
        return mid * len(sampled)

    out: list[str] = []
    for val in sampled:
        norm = (val - vmin) / span
        idx = int(round(norm * (n_levels - 1)))
        idx = max(0, min(n_levels - 1, idx))
        out.append(chars[idx])
    return "".join(out)


def format_duration(seconds: float) -> str:
    """Format elapsed/ETA seconds as ``MM:SS`` or ``HH:MM:SS``."""
    secs = max(0, int(round(seconds)))
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


# ---------------------------------------------------------------------------
# controlDict metadata reader (for progress bar endTime / deltaT)
# ---------------------------------------------------------------------------

_CTRL_NUM_RE = re.compile(
    r"(?m)^\s*(startTime|endTime|deltaT|writeInterval)\s+([0-9eE.+-]+)\s*;"
)
_CTRL_WORD_RE = re.compile(
    r"(?m)^\s*(solver|application|stopAt|writeControl)\s+([A-Za-z0-9_.-]+)\s*;"
)


def read_control_dict_metadata(case_dir: Path | str) -> dict[str, Any]:
    """Parse ``startTime``, ``endTime``, ``deltaT``, ``writeInterval``, and ``solver``."""
    ctrl_path = Path(case_dir) / "system" / "controlDict"
    meta: dict[str, Any] = {}
    if not ctrl_path.is_file():
        return meta
    try:
        raw = ctrl_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return meta
    cleaned = re.sub(r"/\*.*?\*/", "", raw, flags=re.DOTALL)
    cleaned = re.sub(r"//[^\n]*", "", cleaned)
    for m in _CTRL_NUM_RE.finditer(cleaned):
        try:
            meta[m.group(1)] = float(m.group(2))
        except ValueError:
            pass
    for m in _CTRL_WORD_RE.finditer(cleaned):
        meta[m.group(1)] = m.group(2)
    return meta


# ---------------------------------------------------------------------------
# Data models: StageInfo, FieldResidualState, MeshProgressState, SolverProgressState
# ---------------------------------------------------------------------------


@dataclass
class StageInfo:
    """Represents one logical pipeline stage shown in the TUI stepper."""

    name: str
    label: str
    status: str = "pending"  # pending | running | done | skipped | stopped | failed
    started_at: float | None = None
    finished_at: float | None = None
    is_solver: bool = False
    detail: str = ""

    @property
    def elapsed(self) -> float | None:
        if self.started_at is None:
            return None
        end = self.finished_at if self.finished_at is not None else time.monotonic()
        return max(0.0, end - self.started_at)


@dataclass
class FieldResidualState:
    """Live convergence tracking for a single OpenFOAM solved field."""

    field: str
    first_initial: float
    latest_initial: float
    latest_final: float
    iterations: int = 0
    step_count: int = 1
    history: deque[float] = field(default_factory=lambda: deque(maxlen=256))

    @property
    def log10_drop(self) -> float:
        """Return ``log10(latest / first)`` (negative means residual dropped)."""
        a = max(abs(self.first_initial), 1e-16)
        b = max(abs(self.latest_initial), 1e-16)
        return math.log10(b / a)

    def sparkline(self, width: int = 16, style: str = "block") -> str:
        """Render a compact Unicode/ASCII sparkline of recent residual history."""
        return render_sparkline(list(self.history), width=width, log_scale=True, style=style)


@dataclass
class MeshProgressState:
    """Live meshing sub-phase & checkMesh quality metrics."""

    subphase: str = ""
    cells: int | None = None
    faces: int | None = None
    points: int | None = None
    max_non_ortho: float | None = None
    avg_non_ortho: float | None = None
    max_skewness: float | None = None
    passed: bool | None = None
    n_failed_checks: int = 0
    refinement_iter: int | None = None
    snap_iter: int | None = None
    layer_iter: int | None = None


@dataclass
class SolverProgressState:
    """Live solver iteration/time progress, continuity, and residual series."""

    start_time: float = 0.0
    end_time: float | None = None
    delta_t: float | None = None
    write_interval: float | None = None
    current_time: float | None = None
    step_count: int = 0
    step_times: deque[tuple[float, float]] = field(default_factory=lambda: deque(maxlen=40))
    continuity_local: float | None = None
    continuity_global: float | None = None
    continuity_cumulative: float | None = None
    execution_time: float | None = None
    clock_time: float | None = None
    current_region: str | None = None
    residuals: dict[str, FieldResidualState] = field(default_factory=dict)
    _seen_in_step: set[str] = field(default_factory=set)

    @property
    def progress_fraction(self) -> float | None:
        if self.current_time is None or self.end_time is None:
            return None
        span = self.end_time - self.start_time
        if span <= 1e-12:
            return None
        frac = (self.current_time - self.start_time) / span
        return max(0.0, min(1.0, frac))

    @property
    def steps_per_second(self) -> float | None:
        if len(self.step_times) < 2:
            return None
        t0, _ = self.step_times[0]
        t1, _ = self.step_times[-1]
        dt_wall = t1 - t0
        if dt_wall <= 1e-6:
            return None
        return (len(self.step_times) - 1) / dt_wall

    @property
    def eta_seconds(self) -> float | None:
        if self.current_time is None or self.end_time is None:
            return None
        if len(self.step_times) < 2:
            return None
        rem_sim = self.end_time - self.current_time
        if rem_sim <= 0.0:
            return 0.0
        t0, sim0 = self.step_times[0]
        t1, sim1 = self.step_times[-1]
        dt_wall = t1 - t0
        d_sim = sim1 - sim0
        if dt_wall <= 1e-6 or d_sim <= 1e-12:
            return None
        sim_rate = d_sim / dt_wall
        return rem_sim / sim_rate


# ---------------------------------------------------------------------------
# Log Ring Buffer with Scroll & Level Classification
# ---------------------------------------------------------------------------


@dataclass
class LogLine:
    """Single line stored in :class:`LogBuffer`."""

    text: str
    level: str = "info"  # info | warn | error | stage | action | time


def classify_log_line(text: str) -> str:
    """Classify an OpenFOAM output line for color highlighting."""
    low = text.lower()
    if "foam fatal" in low or "fatalerror" in low or "sigfpe" in low or "sigsegv" in low:
        return "error"
    if low.startswith("error:") or "--> foam fatal" in low or "failed " in low and "mesh check" in low:
        return "error"
    if "warning" in low or "foam warning" in low or "severely non-orthogonal" in low:
        return "warn"
    if _TIME_RE.match(text):
        return "time"
    return "info"


class LogBuffer:
    """Thread-safe bounded ring buffer with scroll offset & follow-tail state."""

    def __init__(self, maxlen: int = 4000) -> None:
        self._lines: deque[LogLine] = deque(maxlen=max(100, int(maxlen)))
        self.follow: bool = True
        self.scroll_offset: int = 0  # Lines up from bottom when follow=False

    def __len__(self) -> int:
        return len(self._lines)

    def append(self, text: str, level: str | None = None) -> None:
        """Append a single log line with optional severity classification."""
        eff_level = level or classify_log_line(text)
        self._lines.append(LogLine(text=text, level=eff_level))
        if self.follow:
            self.scroll_offset = 0
        else:
            # Keep user's viewport anchored when scrolled up (clamped to buffer size)
            max_off = max(0, len(self._lines) - 1)
            self.scroll_offset = min(max_off, self.scroll_offset + 1)

    def scroll_up(self, lines: int = 1, viewport_height: int = 10) -> None:
        """Scroll the log viewport upward by lines."""
        max_off = max(0, len(self._lines) - max(1, viewport_height))
        if max_off <= 0:
            self.scroll_offset = 0
            self.follow = True
            return
        self.follow = False
        self.scroll_offset = min(max_off, self.scroll_offset + max(1, lines))

    def scroll_down(self, lines: int = 1) -> None:
        """Scroll the log viewport downward by lines."""
        if self.scroll_offset <= lines:
            self.scroll_offset = 0
            self.follow = True
        else:
            self.scroll_offset -= max(1, lines)

    def page_up(self, viewport_height: int) -> None:
        """Scroll the log viewport upward by one full page."""
        self.scroll_up(max(1, viewport_height - 1), viewport_height=viewport_height)

    def page_down(self, viewport_height: int) -> None:
        """Scroll the log viewport downward by one full page."""
        self.scroll_down(max(1, viewport_height - 1))

    def jump_bottom(self) -> None:
        """Reset scroll offset to follow the latest log output."""
        self.scroll_offset = 0
        self.follow = True

    def visible_lines(self, height: int) -> list[LogLine]:
        """Return up to ``height`` lines for the current scroll position."""
        if height <= 0 or not self._lines:
            return []
        all_lines = list(self._lines)
        total = len(all_lines)
        if self.follow or self.scroll_offset <= 0:
            return all_lines[-height:]
        max_off = max(0, total - height)
        eff_off = min(self.scroll_offset, max_off)
        end_idx = total - eff_off
        start_idx = max(0, end_idx - height)
        return all_lines[start_idx:end_idx]


# ---------------------------------------------------------------------------
# OpenFOAM stdout line parsers for meshing & solver progress
# ---------------------------------------------------------------------------

_EXEC_TIME_RE = re.compile(
    r"ExecutionTime\s*=\s*([0-9eE.+-]+)\s*s\s+ClockTime\s*=\s*([0-9eE.+-]+)\s*s"
)
_REGION_RE = re.compile(
    r"^\s*(?:Solving\s+(?:for\s+)?region|Region)\s+([A-Za-z0-9_.-]+)"
)
_MESH_CELLS_RE = re.compile(r"(?:^\s*cells:\s*(\d+)|nCells:\s*(\d+)|Mesh has\s+(\d+)\s+cells)", re.I)
_MESH_FACES_RE = re.compile(r"(?:^\s*faces:\s*(\d+)|nFaces:\s*(\d+))", re.I)
_MESH_POINTS_RE = re.compile(r"(?:^\s*points:\s*(\d+)|nPoints:\s*(\d+))", re.I)
_MESH_NONORTHO_RE = re.compile(
    r"Mesh non-orthogonality\s+Max:\s*([0-9eE.+-]+)\s+average:\s*([0-9eE.+-]+)", re.I
)
_MESH_SKEW_RE = re.compile(r"Max skewness\s*=\s*([0-9eE.+-]+)", re.I)
_MESH_FAILED_RE = re.compile(r"Failed\s+(\d+)\s+mesh\s+checks", re.I)
_SHM_REF_ITER_RE = re.compile(r"Refinement iteration\s*:\s*(\d+)", re.I)
_SHM_MORPH_ITER_RE = re.compile(r"Morph iteration\s+(\d+)", re.I)
_SHM_LAYER_ITER_RE = re.compile(r"Layer addition iteration\s+(\d+)", re.I)
_SHM_LAYER_CELLS_RE = re.compile(r"Layer mesh\s*:\s*cells:\s*(\d+)\s+faces:\s*(\d+)\s+points:\s*(\d+)", re.I)


# ---------------------------------------------------------------------------
# Central ExecutionMonitor & Controller
# ---------------------------------------------------------------------------


class ExecutionMonitor:
    """Thread-safe OpenFOAM pipeline monitor & graceful execution controller.

    Shared between runner functions (``run_meshing``, ``run_solver``,
    ``run_multiregion_case``, ``run_umcf_case``, ``run_carbonfly_case``)
    and interactive TUI / plain-CLI frontends.
    """

    def __init__(
        self,
        *,
        case_dir: Path | str,
        solver_label: str = "OpenFOAM",
        dialect: str = "foundation_v13",
        distro: str = "Ubuntu-24.04",
        stage_to_linux: bool = True,
        n_processors: int = 1,
        stages: Sequence[StageInfo] = (),
        log_maxlen: int = 4000,
    ) -> None:
        self._lock = threading.RLock()
        self.case_dir = Path(case_dir).resolve()
        self.case_name = self.case_dir.name
        self.solver_label = str(solver_label)
        self.dialect = str(dialect)
        self.distro = str(distro)
        self.stage_to_linux = bool(stage_to_linux)
        self.n_processors = max(1, int(n_processors))
        self.started_at = time.monotonic()
        self.finished_at: float | None = None

        self.stages: list[StageInfo] = list(stages)
        self.current_stage_idx: int | None = None

        self.mesh = MeshProgressState()
        self.solver = SolverProgressState()
        self.logs = LogBuffer(maxlen=log_maxlen)

        # Runtime handles for WSL2 control
        self.active_run_dir: str | None = None
        self.active_run_id: str = f"{re.sub(r'[^A-Za-z0-9_.-]+', '_', self.case_name)}_{uuid.uuid4().hex[:8]}"
        self.active_config: WSLConfig | None = None
        self.active_proc: subprocess.Popen[bytes] | None = None

        # Graceful / Stage / Abort control flags
        self.write_now_requested: bool = False
        self.write_now_applied: bool = False
        self.early_stopped: bool = False
        self.early_stop_time: float | None = None

        self.stop_after_stage: bool = False
        self.stage_stopped: bool = False
        self.stopped_after_stage: str | None = None

        self.abort_requested: bool = False
        self.abort_event = threading.Event()

        # UI status / lifecycle
        self.status_banner: str = ""
        self.status_level: str = "info"  # info | warn | error | ok
        self.error_message: str | None = None
        self.finished: bool = False
        self.success: bool = False
        self.dirty: bool = True

        # Optional hook for tests or custom writeNow handler
        self._write_now_fn: Callable[[str, WSLConfig | None], bool] | None = None
        self._kill_wsl_fn: Callable[[str | None, str | None, WSLConfig | None], int] | None = None

        # Pre-populate controlDict metadata if present
        self.load_control_dict_metadata()

    def load_control_dict_metadata(self) -> None:
        """Read endTime and deltaT metadata from system/controlDict."""
        meta = read_control_dict_metadata(self.case_dir)
        with self._lock:
            if "startTime" in meta:
                self.solver.start_time = float(meta["startTime"])
            if "endTime" in meta:
                self.solver.end_time = float(meta["endTime"])
            if "deltaT" in meta:
                self.solver.delta_t = float(meta["deltaT"])
            if "writeInterval" in meta:
                self.solver.write_interval = float(meta["writeInterval"])

    @property
    def elapsed_seconds(self) -> float:
        end = self.finished_at if self.finished_at is not None else time.monotonic()
        return max(0.0, end - self.started_at)

    @property
    def current_stage(self) -> StageInfo | None:
        with self._lock:
            if self.current_stage_idx is None:
                return None
            if 0 <= self.current_stage_idx < len(self.stages):
                return self.stages[self.current_stage_idx]
            return None

    @property
    def is_in_solver_stage(self) -> bool:
        st = self.current_stage
        return bool(st is not None and st.is_solver and st.status == "running")

    # -- Stage management ---------------------------------------------------

    def configure_stages(self, stages: Sequence[StageInfo]) -> None:
        """Register the ordered list of pipeline stages for progress tracking."""
        with self._lock:
            if not self.stages:
                self.stages = list(stages)
                self.dirty = True

    def begin_case(self, path: Path | str, label: str) -> None:
        """Switch stages between directions without resetting stop requests or the log."""
        with self._lock:
            self.case_dir = Path(path).resolve()
            self.case_name = label
            self.current_stage_idx = None
            self.stages = []
            self.solver = SolverProgressState()
            self.mesh = MeshProgressState()
            self.active_run_dir = None
            self.active_run_id = "wind_" + uuid.uuid4().hex[:12]
            self.active_proc = None
            self.load_control_dict_metadata()
            self.set_status(label)
            self.logs.append(label)
            self.dirty = True

    def _find_stage_idx(self, name: str) -> int | None:
        for idx, st in enumerate(self.stages):
            if st.name == name:
                return idx
        return None

    def mark_stage_start(self, name: str, label: str | None = None, *, is_solver: bool = False) -> None:
        """Mark a pipeline stage as running and optionally active solver."""
        with self._lock:
            idx = self._find_stage_idx(name)
            if idx is None:
                self.stages.append(
                    StageInfo(name=name, label=label or name, is_solver=is_solver)
                )
                idx = len(self.stages) - 1
            st = self.stages[idx]
            st.status = "running"
            st.started_at = time.monotonic()
            st.finished_at = None
            if is_solver:
                st.is_solver = True
            self.current_stage_idx = idx
            if name in ("blockMesh", "surfaceFeatures", "snappyHexMesh", "checkMesh", "cartesianMesh"):
                self.mesh.subphase = name
            self.logs.append(f"=== Stage started: {st.label} ===", level="stage")
            self.dirty = True

    def mark_stage_done(self, name: str, detail: str = "") -> None:
        """Mark a pipeline stage as completed successfully."""
        with self._lock:
            idx = self._find_stage_idx(name)
            if idx is not None:
                st = self.stages[idx]
                st.status = "done"
                st.finished_at = time.monotonic()
                if detail:
                    st.detail = detail
            self.dirty = True

    def mark_stage_failed(self, name: str, detail: str = "") -> None:
        """Mark a pipeline stage as failed with optional detail text."""
        with self._lock:
            idx = self._find_stage_idx(name)
            if idx is not None:
                st = self.stages[idx]
                st.status = "failed"
                st.finished_at = time.monotonic()
                if detail:
                    st.detail = detail
            self.dirty = True

    def mark_stage_skipped(self, name: str) -> None:
        """Mark a single pipeline stage as skipped."""
        with self._lock:
            idx = self._find_stage_idx(name)
            if idx is not None and self.stages[idx].status == "pending":
                self.stages[idx].status = "skipped"
            self.dirty = True

    def mark_remaining_skipped(self, after_stage: str | None = None) -> None:
        """Mark all subsequent pending stages as skipped."""
        with self._lock:
            for st in self.stages:
                if st.status == "pending" and st.name != "sync":
                    st.status = "skipped"
            if after_stage:
                self.stage_stopped = True
                self.stopped_after_stage = after_stage
            self.dirty = True

    # -- WSL2 runtime hooks -------------------------------------------------

    def set_stage_context(self, run_dir: str, config: WSLConfig | None = None) -> None:
        """Store the active WSL2 run directory and config for interactive control."""
        with self._lock:
            self.active_run_dir = run_dir
            if config is not None:
                self.active_config = config
            self.dirty = True

    def set_active_process(self, proc: subprocess.Popen[bytes] | None) -> None:
        """Register or clear the currently executing subprocess handle."""
        with self._lock:
            self.active_proc = proc

    def should_sync_on_exit(self) -> bool:
        """Return True if staged results should be synced back on exit."""
        with self._lock:
            return not self.abort_requested

    def on_sync_start(self) -> None:
        """Record the start of result synchronization from WSL2 ext4."""
        if self.stage_to_linux:
            self.mark_stage_start("sync", label="WSL2 Sync")
            self.set_status("Syncing results from WSL2 ext4 to Windows case directory...", "info")

    def on_sync_done(self) -> None:
        """Record completion of result synchronization from WSL2 ext4."""
        if self.stage_to_linux:
            self.mark_stage_done("sync", detail="synced")

    def run_env(self) -> dict[str, str]:
        """Return environment variables carrying interactive monitor settings."""
        return {"BUTTERFLY_RUN_ID": self.active_run_id}

    # -- Interactive user actions -------------------------------------------

    def set_status(self, message: str, level: str = "info") -> None:
        """Update the monitor status banner message and severity level."""
        with self._lock:
            self.status_banner = message
            self.status_level = level
            self.dirty = True

    def request_write_now(self, *, background: bool = True) -> bool:
        """Trigger graceful ``stopAt writeNow;`` in active OpenFOAM ``controlDict``."""
        with self._lock:
            if self.abort_requested:
                return False
            if not self.is_in_solver_stage:
                self.status_banner = (
                    "Write Now applies during solver execution; press [S] to stop after current stage."
                )
                self.status_level = "warn"
                self.logs.append(f"[ACTION] {self.status_banner}", level="action")
                self.dirty = True
                return False
            if self.write_now_requested:
                self.status_banner = (
                    "Write Now already sent — waiting for current iteration to finish & write..."
                )
                self.status_level = "warn"
                self.dirty = True
                return True

            self.write_now_requested = True
            run_dir = self.active_run_dir or str(self.case_dir)
            cfg = self.active_config
            fn = self._write_now_fn
            self.status_banner = (
                "Write Now requested -> updating controlDict & waiting for current iteration..."
            )
            self.status_level = "warn"
            self.logs.append(
                f"[ACTION] Graceful stop requested ([W] Write Now) on {run_dir}",
                level="action",
            )
            self.dirty = True

        def _apply() -> bool:
            try:
                ok = (
                    fn(run_dir, cfg)
                    if fn is not None
                    else trigger_write_now(run_dir, config=cfg, stop_at="writeNow")
                )
            except Exception as exc:
                ok = False
                with self._lock:
                    self.status_banner = f"Failed to write stopAt writeNow: {exc}"
                    self.status_level = "error"
                    self.logs.append(f"[ACTION] {self.status_banner}", level="error")
                    self.dirty = True
                return False
            with self._lock:
                self.write_now_applied = bool(ok)
                if ok:
                    self.status_banner = (
                        "stopAt writeNow; written -> finishing current iteration, reconstructing & syncing..."
                    )
                    self.status_level = "ok"
                    self.logs.append(
                        "[ACTION] controlDict updated: stopAt writeNow; (awaiting clean solver exit)",
                        level="action",
                    )
                else:
                    self.status_banner = "controlDict not found yet; retry [W] or press [S]/[K]."
                    self.status_level = "warn"
                self.dirty = True
            return bool(ok)

        if background:
            threading.Thread(target=_apply, daemon=True).start()
            return True
        return _apply()

    def toggle_stop_after_stage(self) -> bool:
        """Toggle stopping cleanly right after the current logical stage completes."""
        with self._lock:
            self.stop_after_stage = not self.stop_after_stage
            state = self.stop_after_stage
            if state:
                self.status_banner = (
                    "Stop After Stage ARMED — will finish current stage, sync to Windows, and skip remaining stages."
                )
                self.status_level = "warn"
            else:
                self.status_banner = "Stop After Stage cancelled — full pipeline will continue."
                self.status_level = "info"
            self.logs.append(f"[ACTION] {self.status_banner}", level="action")
            self.dirty = True
            return state

    def should_stop_after(self, stage_name: str) -> bool:
        """Check at a stage boundary whether execution should stop cleanly."""
        with self._lock:
            if self.abort_requested:
                return True
            if self.stop_after_stage:
                self.stage_stopped = True
                self.stopped_after_stage = stage_name
                for st in self.stages:
                    if st.status == "pending" and st.name != "sync":
                        st.status = "skipped"
                self.status_banner = (
                    f"Stopped cleanly after stage '{stage_name}' per user request; syncing to Windows."
                )
                self.status_level = "ok"
                self.logs.append(f"[ACTION] {self.status_banner}", level="action")
                self.dirty = True
                return True
            return False

    def request_abort(self, *, background_wsl_cleanup: bool = True) -> None:
        """Force-terminate active subprocess and kill any matching WSL2 processes."""
        with self._lock:
            if self.abort_requested:
                return
            self.abort_requested = True
            self.abort_event.set()
            proc = self.active_proc
            run_id = self.active_run_id
            run_dir = self.active_run_dir
            cfg = self.active_config
            kill_fn = self._kill_wsl_fn
            self.status_banner = "ABORTING — terminating active WSL2 command & cleaning staged directory..."
            self.status_level = "error"
            self.logs.append("[ACTION] Force abort requested ([K] Abort Now).", level="error")
            self.dirty = True

        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass

        def _cleanup_wsl() -> None:
            try:
                if kill_fn is not None:
                    kill_fn(run_id, run_dir, cfg)
                else:
                    kill_wsl_run_processes(run_id, run_dir=run_dir, config=cfg)
            except Exception:
                pass

        if background_wsl_cleanup:
            threading.Thread(target=_cleanup_wsl, daemon=True).start()
        else:
            _cleanup_wsl()

    def finalize_solver_result(self, res: CommandResult) -> CommandResult:
        """Attach early-stop metadata onto ``res`` when ``writeNow`` caused clean exit."""
        with self._lock:
            if self.write_now_requested and res.ok:
                self.early_stopped = True
                self.early_stop_time = self.solver.current_time
                res.early_stopped = True
                t_txt = (
                    f" at Time = {self.early_stop_time:g}"
                    if self.early_stop_time is not None
                    else ""
                )
                self.status_banner = (
                    f"Gracefully stopped{t_txt} ([W] Write Now); fields written and synced."
                )
                self.status_level = "ok"
                self.logs.append(f"[ACTION] {self.status_banner}", level="action")
                self.dirty = True
            return res

    def mark_finished(self, *, success: bool, error: str | None = None) -> None:
        """Finalize monitor state when the execution completes or fails."""
        with self._lock:
            self.finished = True
            self.success = bool(success)
            self.finished_at = time.monotonic()
            if error:
                self.error_message = error
                self.status_banner = error.splitlines()[0][:120]
                self.status_level = "error"
            elif self.abort_requested:
                self.status_banner = "Aborted by user; WSL2 processes terminated and staged folder cleaned."
                self.status_level = "error"
            elif self.stage_stopped:
                self.status_banner = (
                    f"Completed through '{self.stopped_after_stage}' and synced back to Windows."
                )
                self.status_level = "ok"
            elif self.early_stopped:
                t_txt = (
                    f" at Time = {self.early_stop_time:g}"
                    if self.early_stop_time is not None
                    else ""
                )
                self.status_banner = f"Early stopped cleanly{t_txt}; all fields written and synced."
                self.status_level = "ok"
            elif success:
                self.status_banner = "Pipeline completed successfully."
                self.status_level = "ok"
            self.dirty = True

    # -- Live line ingestion ------------------------------------------------

    def on_line(self, line: str) -> None:
        """Ingest one line of raw OpenFOAM output and update live metrics."""
        with self._lock:
            self.logs.append(line)
            self._parse_line_locked(line)
            self.dirty = True

    def _parse_line_locked(self, line: str) -> None:
        # 1. Time = <t>
        tm = _TIME_RE.match(line)
        if tm:
            try:
                t_val = float(tm.group(1))
                now = time.monotonic()
                self.solver.current_time = t_val
                self.solver.step_count += 1
                self.solver.step_times.append((now, t_val))
                self.solver._seen_in_step.clear()
            except ValueError:
                pass
            return

        # 2. Region marker (foamMultiRun)
        rm = _REGION_RE.match(line)
        if rm:
            self.solver.current_region = rm.group(1)
            return

        # 3. Solver residual line
        sm = _SOLVE_RE.search(line)
        if sm:
            raw_field = sm.group(1)
            field_name = (
                f"{self.solver.current_region}:{raw_field}"
                if (self.solver.current_region and self.solver.current_region != "region0")
                else raw_field
            )
            try:
                init_r = float(sm.group(2))
                final_r = float(sm.group(3))
                n_iter = int(sm.group(4))
            except ValueError:
                return
            existing = self.solver.residuals.get(field_name)
            if existing is None:
                st = FieldResidualState(
                    field=field_name,
                    first_initial=init_r,
                    latest_initial=init_r,
                    latest_final=final_r,
                    iterations=n_iter,
                    step_count=1,
                )
                st.history.append(init_r)
                self.solver.residuals[field_name] = st
                self.solver._seen_in_step.add(field_name)
            else:
                existing.latest_final = final_r
                existing.iterations = n_iter
                if field_name not in self.solver._seen_in_step:
                    existing.latest_initial = init_r
                    existing.step_count += 1
                    existing.history.append(init_r)
                    self.solver._seen_in_step.add(field_name)
            return

        # 4. Continuity error
        cm = _CONT_RE.search(line)
        if cm:
            try:
                self.solver.continuity_local = float(cm.group(1))
                self.solver.continuity_global = float(cm.group(2))
                self.solver.continuity_cumulative = float(cm.group(3))
            except ValueError:
                pass
            return

        # 5. ExecutionTime / ClockTime
        em = _EXEC_TIME_RE.search(line)
        if em:
            try:
                self.solver.execution_time = float(em.group(1))
                self.solver.clock_time = float(em.group(2))
            except ValueError:
                pass
            return

        # 6. snappyHexMesh sub-phases
        low = line.lower()
        if "refinement phase" in low or "castellated mesh" in low:
            self.mesh.subphase = "castellated"
        elif "morphing phase" in low or "snapping to features" in low:
            self.mesh.subphase = "snap"
        elif "shrinking and layer addition" in low or "adding layers" in low:
            self.mesh.subphase = "layers"

        ref_m = _SHM_REF_ITER_RE.search(line)
        if ref_m:
            self.mesh.subphase = "castellated"
            self.mesh.refinement_iter = int(ref_m.group(1))
        morph_m = _SHM_MORPH_ITER_RE.search(line)
        if morph_m:
            self.mesh.subphase = "snap"
            self.mesh.snap_iter = int(morph_m.group(1))
        layer_m = _SHM_LAYER_ITER_RE.search(line)
        if layer_m:
            self.mesh.subphase = "layers"
            self.mesh.layer_iter = int(layer_m.group(1))
        lcells = _SHM_LAYER_CELLS_RE.search(line)
        if lcells:
            self.mesh.cells = int(lcells.group(1))
            self.mesh.faces = int(lcells.group(2))
            self.mesh.points = int(lcells.group(3))
            return

        # 7. checkMesh / blockMesh counts & quality
        mc = _MESH_CELLS_RE.search(line)
        if mc:
            val_s = mc.group(1) or mc.group(2) or mc.group(3)
            if val_s:
                self.mesh.cells = int(val_s)
        mf = _MESH_FACES_RE.search(line)
        if mf:
            val_s = mf.group(1) or mf.group(2)
            if val_s:
                self.mesh.faces = int(val_s)
        mp = _MESH_POINTS_RE.search(line)
        if mp:
            val_s = mp.group(1) or mp.group(2)
            if val_s:
                self.mesh.points = int(val_s)
        no = _MESH_NONORTHO_RE.search(line)
        if no:
            try:
                self.mesh.max_non_ortho = float(no.group(1))
                self.mesh.avg_non_ortho = float(no.group(2))
            except ValueError:
                pass
        sk = _MESH_SKEW_RE.search(line)
        if sk:
            try:
                self.mesh.max_skewness = float(sk.group(1))
            except ValueError:
                pass
        if "mesh ok." in low:
            self.mesh.passed = True
            self.mesh.n_failed_checks = 0
        else:
            fm = _MESH_FAILED_RE.search(line)
            if fm:
                self.mesh.passed = False
                self.mesh.n_failed_checks = int(fm.group(1))


def make_combined_stream_callback(
    user_callback: Callable[[str], None] | None,
    monitor: ExecutionMonitor | None,
) -> Callable[[str], None] | None:
    """Combine an optional user ``stream_callback`` with ``monitor.on_line``."""
    if user_callback is None and monitor is None:
        return None
    if user_callback is None:
        return monitor.on_line  # type: ignore[union-attr]
    if monitor is None:
        return user_callback

    def _combined(line: str) -> None:
        monitor.on_line(line)
        user_callback(line)

    return _combined


def monitor_command_kwargs(
    monitor: ExecutionMonitor | None,
    stream_callback: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Build keyword arguments for :func:`butterfly_openfoam.wsl.run_command`."""
    if monitor is None:
        return {"stream_callback": stream_callback}
    return {
        "stream_callback": make_combined_stream_callback(stream_callback, monitor),
        "env": monitor.run_env(),
        "abort_event": monitor.abort_event,
        "process_callback": monitor.set_active_process,
    }


def monitor_stage_kwargs(
    monitor: ExecutionMonitor | None,
    config: WSLConfig,
) -> dict[str, Any]:
    """Build keyword arguments for :func:`butterfly_openfoam.wsl.staged_case`."""
    if monitor is None:
        return {}
    return {
        "run_id": monitor.active_run_id,
        "on_stage_ready": lambda run_dir: monitor.set_stage_context(run_dir, config),
        "on_sync_start": monitor.on_sync_start,
        "on_sync_done": monitor.on_sync_done,
        "should_sync": monitor.should_sync_on_exit,
    }


__all__ = [
    "ExecutionMonitor",
    "FieldResidualState",
    "LogBuffer",
    "LogLine",
    "MeshProgressState",
    "SolverProgressState",
    "StageInfo",
    "classify_log_line",
    "format_duration",
    "make_combined_stream_callback",
    "monitor_command_kwargs",
    "monitor_stage_kwargs",
    "read_control_dict_metadata",
    "render_sparkline",
]
