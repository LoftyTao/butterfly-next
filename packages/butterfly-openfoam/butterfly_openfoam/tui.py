"""Zero-external-dependency pure-Python interactive TUI & streaming CLI monitor.

Uses only the Python standard library (``ctypes``, ``msvcrt``, ``shutil``,
``signal``, ``threading``, ``termios``/``tty``/``select`` on POSIX) so it works
identically under both ``.venv`` Python 3.12 and Ladybug Tools bundled Python 3.10.
"""
from __future__ import annotations

import os
import re
import shutil
import signal
import sys
import threading
import time
from typing import Any, Callable, TextIO, TypeVar

from .monitor import (
    ExecutionMonitor,
    LogLine,
    format_duration,
)

T = TypeVar("T")

# ---------------------------------------------------------------------------
# ANSI escape codes & styling helpers
# ---------------------------------------------------------------------------

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

_RESET = "\x1b[0m"
_BOLD = "\x1b[1m"
_DIM = "\x1b[2m"

# Refined OpenCode / OpenTUI-inspired 256-color palette (safe across Windows Console & WT)
_FG_PRIMARY = "\x1b[38;5;252m"
_FG_MUTED = "\x1b[38;5;244m"
_FG_BORDER = "\x1b[38;5;239m"
_FG_ACCENT = "\x1b[38;5;81m"   # Crisp cyan
_FG_GREEN = "\x1b[38;5;78m"    # Emerald
_FG_AMBER = "\x1b[38;5;214m"   # Warm amber
_FG_RED = "\x1b[38;5;203m"     # Soft coral-red
_FG_BLUE = "\x1b[38;5;111m"    # Soft steel-blue
_BG_HEADER = "\x1b[48;5;235m"
_BG_FOOTER = "\x1b[48;5;234m"
_BG_BADGE_WARN = "\x1b[48;5;130m\x1b[38;5;231m"
_BG_BADGE_OK = "\x1b[48;5;29m\x1b[38;5;231m"
_BG_BADGE_ERR = "\x1b[48;5;124m\x1b[38;5;231m"

_SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


def _strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text)


def _visible_len(text: str) -> int:
    return len(_strip_ansi(text))


def _clip_plain(text: str, max_width: int) -> str:
    if max_width <= 0:
        return ""
    if len(text) <= max_width:
        return text
    if max_width == 1:
        return text[:1]
    return text[: max_width - 1] + "…"


def _truncate_ansi(text: str, max_width: int) -> str:
    """Truncate a string containing ANSI SGR sequences to ``max_width`` visible chars."""
    if max_width <= 0:
        return ""
    if _visible_len(text) <= max_width:
        return text
    out: list[str] = []
    vis = 0
    i = 0
    n = len(text)
    target = max(0, max_width - 1) if max_width > 1 else max_width
    while i < n and vis < target:
        if text[i] == "\x1b":
            m = _ANSI_RE.match(text, i)
            if m:
                out.append(m.group(0))
                i = m.end()
                continue
        out.append(text[i])
        vis += 1
        i += 1
    if max_width > 1:
        out.append("…")
    if "\x1b[" in text:
        out.append(_RESET)
    return "".join(out)


def _pad_ansi(text: str, width: int) -> str:
    clipped = _truncate_ansi(text, width)
    pad = width - _visible_len(clipped)
    if pad > 0:
        return clipped + (" " * pad)
    return clipped


def _style(text: str, *codes: str, use_color: bool = True) -> str:
    if not use_color or not codes:
        return text
    return "".join(codes) + text + _RESET


# ---------------------------------------------------------------------------
# UI mode resolution
# ---------------------------------------------------------------------------


def _stdout_is_tty(stream: TextIO | None = None) -> bool:
    st = stream or sys.stdout
    try:
        return bool(st.isatty())
    except Exception:
        return False


def _stdin_is_tty() -> bool:
    try:
        return bool(sys.stdin and sys.stdin.isatty())
    except Exception:
        return False


def resolve_ui_mode(
    requested: str | None,
    output_file: str | None = "-",
    *,
    stdout: TextIO | None = None,
) -> str:
    """Resolve effective UI mode (``'tui'``, ``'cli'``, or ``'silent'``).

    Guarantees that piped / headless / pytest runs default to ``'silent'``
    when ``requested == 'auto'`` so CLI JSON stdout contracts never break.
    """
    mode = str(requested or "auto").strip().lower()
    if mode == "silent":
        return "silent"
    if mode == "cli":
        return "cli"

    is_headless = (
        os.environ.get("BUTTERFLY_HEADLESS") == "1"
        or bool(os.environ.get("PYTEST_CURRENT_TEST"))
    )
    out_is_tty = _stdout_is_tty(stdout)
    in_is_tty = _stdin_is_tty()
    has_out_file = bool(output_file and output_file != "-")

    if mode == "tui":
        if is_headless:
            return "silent" if not has_out_file else "cli"
        if out_is_tty:
            return "tui"
        return "cli"

    # mode == "auto"
    if is_headless:
        return "silent"
    if out_is_tty and in_is_tty:
        return "tui"
    if has_out_file and out_is_tty:
        return "tui"
    return "silent"


# ---------------------------------------------------------------------------
# Windows Console VT + QuickEdit disable + Ctrl handler & POSIX cbreak guard
# ---------------------------------------------------------------------------

_STD_INPUT_HANDLE = -10
_STD_OUTPUT_HANDLE = -11
_ENABLE_PROCESSED_OUTPUT = 0x0001
_ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
_ENABLE_QUICK_EDIT_MODE = 0x0040
_ENABLE_EXTENDED_FLAGS = 0x0080

_CTRL_C_EVENT = 0
_CTRL_BREAK_EVENT = 1
_CTRL_CLOSE_EVENT = 2


class _WindowsConsoleGuard:
    """Enable ANSI VT processing, disable CMD QuickEdit freeze, and hook Ctrl+C on Windows."""

    def __init__(
        self,
        title: str = "Butterfly OpenFOAM",
        on_ctrl_c: Callable[[], None] | None = None,
        on_close: Callable[[], None] | None = None,
    ) -> None:
        self._title = title
        self._on_ctrl_c = on_ctrl_c
        self._on_close = on_close
        self._k32: Any = None
        self._h_out: Any = None
        self._h_in: Any = None
        self._orig_out_mode: int | None = None
        self._orig_in_mode: int | None = None
        self._ctrl_handler_ref: Any = None
        self.vt_enabled: bool = False
        self.quick_edit_disabled: bool = False

    def __enter__(self) -> "_WindowsConsoleGuard":
        if os.name != "nt":
            return self
        try:
            import ctypes
            from ctypes import wintypes

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            self._k32 = k32

            # 1. Enable VT processing on stdout
            h_out = k32.GetStdHandle(_STD_OUTPUT_HANDLE)
            out_mode = wintypes.DWORD(0)
            if h_out and h_out != -1 and k32.GetConsoleMode(h_out, ctypes.byref(out_mode)):
                self._h_out = h_out
                self._orig_out_mode = int(out_mode.value)
                new_out = (
                    self._orig_out_mode
                    | _ENABLE_VIRTUAL_TERMINAL_PROCESSING
                    | _ENABLE_PROCESSED_OUTPUT
                )
                if k32.SetConsoleMode(h_out, new_out):
                    self.vt_enabled = True

            # 2. Disable QuickEdit Mode on stdin so accidental mouse clicks NEVER freeze OpenFOAM!
            h_in = k32.GetStdHandle(_STD_INPUT_HANDLE)
            in_mode = wintypes.DWORD(0)
            if h_in and h_in != -1 and k32.GetConsoleMode(h_in, ctypes.byref(in_mode)):
                self._h_in = h_in
                self._orig_in_mode = int(in_mode.value)
                new_in = (self._orig_in_mode & ~_ENABLE_QUICK_EDIT_MODE) | _ENABLE_EXTENDED_FLAGS
                if k32.SetConsoleMode(h_in, new_in):
                    self.quick_edit_disabled = True

            # 3. Set console window title
            try:
                k32.SetConsoleTitleW(str(self._title))
            except Exception:
                pass

            # 4. Register SetConsoleCtrlHandler for clean Ctrl+C / Close handling
            if self._on_ctrl_c is not None or self._on_close is not None:
                handler_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)

                def _handler(ctrl_type: int) -> bool:
                    if ctrl_type in (_CTRL_C_EVENT, _CTRL_BREAK_EVENT):
                        if self._on_ctrl_c is not None:
                            try:
                                self._on_ctrl_c()
                            except Exception:
                                pass
                            return True
                    elif ctrl_type == _CTRL_CLOSE_EVENT:
                        if self._on_close is not None:
                            try:
                                self._on_close()
                            except Exception:
                                pass
                        return False
                    return False

                cb = handler_type(_handler)
                if k32.SetConsoleCtrlHandler(cb, True):
                    self._ctrl_handler_ref = cb
        except Exception:
            pass
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if os.name != "nt" or self._k32 is None:
            return
        try:
            if self._ctrl_handler_ref is not None:
                self._k32.SetConsoleCtrlHandler(self._ctrl_handler_ref, False)
                self._ctrl_handler_ref = None
        except Exception:
            pass
        try:
            if self._h_in is not None and self._orig_in_mode is not None:
                self._k32.SetConsoleMode(self._h_in, self._orig_in_mode)
        except Exception:
            pass
        try:
            if self._h_out is not None and self._orig_out_mode is not None:
                self._k32.SetConsoleMode(self._h_out, self._orig_out_mode)
        except Exception:
            pass


class _PosixTerminalGuard:
    """Switch stdin into cbreak mode on POSIX TTYs for non-blocking key polling."""

    def __init__(self) -> None:
        self._fd: int | None = None
        self._orig_attrs: Any = None

    def __enter__(self) -> "_PosixTerminalGuard":
        if os.name == "nt" or not _stdin_is_tty():
            return self
        try:
            import termios
            import tty

            fd = sys.stdin.fileno()
            self._orig_attrs = termios.tcgetattr(fd)
            self._fd = fd
            tty.setcbreak(fd)
        except Exception:
            self._fd = None
            self._orig_attrs = None
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._fd is not None and self._orig_attrs is not None:
            try:
                import termios

                termios.tcsetattr(self._fd, termios.TCSADRAIN, self._orig_attrs)
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Non-blocking keyboard polling & hotkey dispatch
# ---------------------------------------------------------------------------


def poll_key() -> str | None:
    """Poll one key press without blocking. Returns normalized key token or ``None``."""
    if os.name == "nt":
        try:
            import msvcrt

            if not msvcrt.kbhit():
                return None
            ch = msvcrt.getwch()
            if ch in ("\x00", "\xe0"):
                code = msvcrt.getwch()
                return {
                    "H": "UP",
                    "P": "DOWN",
                    "I": "PGUP",
                    "Q": "PGDN",
                    "G": "HOME",
                    "O": "END",
                }.get(code)
            if ch == "\x03":
                return "CTRL_C"
            return ch
        except Exception:
            return None

    # POSIX fallback
    if not _stdin_is_tty():
        return None
    try:
        import select

        fd = sys.stdin.fileno()
        ready, _, _ = select.select([fd], [], [], 0.0)
        if not ready:
            return None
        raw = os.read(fd, 16)
        if not raw:
            return None
        if raw == b"\x03":
            return "CTRL_C"
        if raw.startswith(b"\x1b["):
            seq = raw[2:].decode("ascii", errors="ignore")
            if seq.startswith("A"):
                return "UP"
            if seq.startswith("B"):
                return "DOWN"
            if seq.startswith("5~"):
                return "PGUP"
            if seq.startswith("6~"):
                return "PGDN"
            if seq.startswith("H"):
                return "HOME"
            if seq.startswith("F"):
                return "END"
            return None
        return raw[:1].decode("utf-8", errors="ignore")
    except Exception:
        return None


def handle_key_event(
    monitor: ExecutionMonitor,
    key: str,
    *,
    log_height: int = 10,
) -> str | None:
    """Dispatch a normalized key event to ``monitor``. Returns action label or ``None``."""
    if not key:
        return None
    if key in ("w", "W"):
        monitor.request_write_now()
        return "write_now"
    if key in ("s", "S"):
        monitor.toggle_stop_after_stage()
        return "stop_after_stage"
    if key in ("k", "K"):
        monitor.request_abort()
        return "abort"
    if key == "UP":
        with monitor._lock:
            monitor.logs.scroll_up(1, viewport_height=log_height)
            monitor.dirty = True
        return "scroll_up"
    if key == "DOWN":
        with monitor._lock:
            monitor.logs.scroll_down(1)
            monitor.dirty = True
        return "scroll_down"
    if key == "PGUP":
        with monitor._lock:
            monitor.logs.page_up(log_height)
            monitor.dirty = True
        return "page_up"
    if key == "PGDN":
        with monitor._lock:
            monitor.logs.page_down(log_height)
            monitor.dirty = True
        return "page_down"
    if key in ("f", "F", "l", "L", "END"):
        with monitor._lock:
            monitor.logs.jump_bottom()
            monitor.dirty = True
        return "follow"
    if key in ("CTRL_C", "\x03"):
        return handle_ctrl_c(monitor)
    return None


def handle_ctrl_c(monitor: ExecutionMonitor) -> str:
    """First Ctrl+C -> graceful stop (writeNow during solver, stop-after-stage otherwise); second -> abort."""
    if monitor.is_in_solver_stage:
        if not monitor.write_now_requested:
            monitor.request_write_now()
            return "ctrl_c_graceful"
        monitor.request_abort()
        return "ctrl_c_abort"
    if not monitor.stop_after_stage:
        monitor.toggle_stop_after_stage()
        return "ctrl_c_graceful"
    monitor.request_abort()
    return "ctrl_c_abort"


# ---------------------------------------------------------------------------
# OpenCode / OpenTUI-inspired Pure-Python Frame Renderer
# ---------------------------------------------------------------------------


def _residual_color(val: float, prev: float | None = None) -> str:
    if val != val or val >= 0.5:  # NaN or very high
        return _FG_RED
    if val <= 1e-4:
        return _FG_GREEN
    if val <= 1e-3:
        return _FG_ACCENT
    if val <= 1e-2:
        return _FG_AMBER
    if prev is not None and val > prev * 2.0:
        return _FG_RED
    return _FG_PRIMARY


def _render_progress_bar(frac: float, bar_width: int, *, use_color: bool = True) -> str:
    bw = max(4, bar_width)
    filled = int(round(max(0.0, min(1.0, frac)) * bw))
    empty = bw - filled
    if not use_color:
        return "[" + ("#" * filled) + ("-" * empty) + "]"
    return (
        _FG_BORDER + "["
        + _FG_ACCENT + ("█" * filled)
        + _FG_BORDER + ("░" * empty)
        + "]" + _RESET
    )


def _format_stage_pill(
    label: str,
    status: str,
    *,
    tick: int = 0,
    use_color: bool = True,
) -> str:
    if status == "done":
        glyph, col = "✓", _FG_GREEN
    elif status == "running":
        glyph, col = _SPINNER[tick % len(_SPINNER)], _FG_ACCENT + _BOLD
    elif status == "failed":
        glyph, col = "✕", _FG_RED + _BOLD
    elif status == "skipped":
        glyph, col = "⊘", _FG_AMBER
    elif status == "stopped":
        glyph, col = "■", _FG_AMBER
    else:
        glyph, col = "○", _FG_MUTED

    pill = f"[{glyph} {label}]"
    return _style(pill, col, use_color=use_color)


def _render_log_line(line: LogLine, width: int, *, use_color: bool = True) -> str:
    txt = _clip_plain(line.text.replace("\t", "    "), width)
    if not use_color:
        return txt
    if line.level == "error":
        return _FG_RED + _BOLD + txt + _RESET
    if line.level == "warn":
        return _FG_AMBER + txt + _RESET
    if line.level == "stage":
        return _FG_ACCENT + _BOLD + txt + _RESET
    if line.level == "action":
        return _FG_AMBER + _BOLD + txt + _RESET
    if line.level == "time":
        return _FG_BLUE + txt + _RESET
    return _FG_PRIMARY + txt + _RESET


def render_frame(
    monitor: ExecutionMonitor,
    width: int,
    height: int,
    *,
    tick: int = 0,
    use_color: bool = True,
) -> str:
    """Render one complete, flicker-free dashboard frame sized to ``(width, height)``."""
    w = max(40, int(width))
    h = max(12, int(height))

    with monitor._lock:
        case_name = monitor.case_name
        solver_label = monitor.solver_label
        dialect = monitor.dialect
        distro = monitor.distro
        staged = monitor.stage_to_linux
        n_procs = monitor.n_processors
        elapsed = monitor.elapsed_seconds
        stages = [
            (st.name, st.label, st.status, st.is_solver, st.detail)
            for st in monitor.stages
        ]
        stop_after = monitor.stop_after_stage
        write_now_req = monitor.write_now_requested
        abort_req = monitor.abort_requested
        status_banner = monitor.status_banner
        status_level = monitor.status_level
        error_msg = monitor.error_message

        # Mesh metrics snapshot
        mesh_sub = monitor.mesh.subphase
        mesh_cells = monitor.mesh.cells
        mesh_faces = monitor.mesh.faces
        mesh_points = monitor.mesh.points
        mesh_no = monitor.mesh.max_non_ortho
        mesh_sk = monitor.mesh.max_skewness
        mesh_passed = monitor.mesh.passed
        mesh_ref_i = monitor.mesh.refinement_iter
        mesh_snap_i = monitor.mesh.snap_iter
        mesh_lay_i = monitor.mesh.layer_iter

        # Solver metrics snapshot
        cur_t = monitor.solver.current_time
        end_t = monitor.solver.end_time
        prog = monitor.solver.progress_fraction
        rate = monitor.solver.steps_per_second
        eta = monitor.solver.eta_seconds
        step_cnt = monitor.solver.step_count
        cont_loc = monitor.solver.continuity_local
        cont_glb = monitor.solver.continuity_global
        cont_cum = monitor.solver.continuity_cumulative
        cur_region = monitor.solver.current_region
        res_items = [
            (
                rs.field,
                rs.first_initial,
                rs.latest_initial,
                rs.latest_final,
                rs.log10_drop,
                list(rs.history),
            )
            for rs in monitor.solver.residuals.values()
        ]
        in_solver = monitor.is_in_solver_stage
        log_follow = monitor.logs.follow
        log_scroll_off = monitor.logs.scroll_offset

        # Build rows progressively while tracking remaining vertical budget
        lines: list[str] = []

        # --- 1. Header Bar (1 row) ---
        left_hdr = f" ◆ BUTTERFLY  ·  {case_name}  ·  {solver_label} ({dialect})"
        stage_tag = "ext4" if staged else "direct"
        right_hdr = f"WSL2 {distro} [{stage_tag}] · {n_procs}p · {format_duration(elapsed)} "
        avail_left = max(12, w - len(right_hdr) - 1)
        left_clipped = _clip_plain(left_hdr, avail_left)
        gap = max(1, w - len(left_clipped) - len(right_hdr))
        if use_color:
            hdr_line = (
                _BG_HEADER
                + _FG_ACCENT + _BOLD + left_clipped
                + (" " * gap)
                + _RESET + _BG_HEADER + _FG_MUTED + right_hdr
                + _RESET
            )
        else:
            hdr_line = left_clipped + (" " * gap) + right_hdr
        lines.append(_pad_ansi(hdr_line, w))

        # --- 2. Pipeline Stepper (1-2 rows) ---
        sep_arrow = _style(" → ", _FG_BORDER, use_color=use_color)
        pills = [
            _format_stage_pill(lbl, st, tick=tick, use_color=use_color)
            for _, lbl, st, _, _ in stages
        ]
        badges: list[str] = []
        if abort_req:
            badges.append(_style(" ⛔ ABORTING ", _BG_BADGE_ERR, _BOLD, use_color=use_color))
        elif write_now_req:
            badges.append(_style(" 💾 WRITE NOW ", _BG_BADGE_OK, _BOLD, use_color=use_color))
        if stop_after:
            badges.append(_style(" ⏸ STOP AFTER STAGE ", _BG_BADGE_WARN, _BOLD, use_color=use_color))

        stepper_body = " " + sep_arrow.join(pills) if pills else " " + _style("Initializing...", _FG_MUTED, use_color=use_color)
        if badges:
            badge_str = " ".join(badges)
            badge_w = _visible_len(badge_str)
            avail_pills = max(10, w - badge_w - 3)
            stepper_clipped = _truncate_ansi(stepper_body, avail_pills)
            pad_mid = max(1, w - _visible_len(stepper_clipped) - badge_w - 1)
            stepper_body = stepper_clipped + (" " * pad_mid) + badge_str + " "
        lines.append(_pad_ansi(stepper_body, w))

        rule = _style("─" * w, _FG_BORDER, use_color=use_color)
        lines.append(rule)

        # --- 3. Metrics & Residual Dashboard ---
        show_solver = bool(in_solver or res_items or cur_t is not None)
        if show_solver:
            # Progress line
            t_str = f"{cur_t:g}" if cur_t is not None else "0"
            end_str = f"{end_t:g}" if end_t is not None else "?"
            pct_str = f"{prog * 100.0:5.1f}%" if prog is not None else "  --.-%"
            rate_str = f"{rate:.2f} it/s" if rate is not None else f"{step_cnt} steps"
            eta_str = f"ETA {format_duration(eta)}" if eta is not None else "ETA --:--"
            bar_w = max(8, min(28, w - 52))
            bar = _render_progress_bar(prog or 0.0, bar_w, use_color=use_color)
            prog_line = (
                " "
                + _style("SOLVER", _FG_ACCENT, _BOLD, use_color=use_color)
                + f"  Time {t_str}/{end_str}  {bar}  "
                + _style(pct_str, _FG_PRIMARY, _BOLD, use_color=use_color)
                + _style(f"  ·  {rate_str}  ·  {eta_str}", _FG_MUTED, use_color=use_color)
            )
            lines.append(_pad_ansi(prog_line, w))

            # Continuity / Region line (optional if space)
            if cont_loc is not None or cur_region:
                parts: list[str] = []
                if cur_region:
                    parts.append(f"Region: {cur_region}")
                if cont_loc is not None and cont_glb is not None and cont_cum is not None:
                    parts.append(
                        f"Continuity: local={cont_loc:.2e}  global={cont_glb:.2e}  cum={cont_cum:.2e}"
                    )
                lines.append(_pad_ansi(" " + _style("  ·  ".join(parts), _FG_MUTED, use_color=use_color), w))

            # Residual Table (capped so Log Viewport always gets >= 4 lines)
            max_res_rows = max(2, min(len(res_items), max(2, h - len(lines) - 10)))
            if res_items and max_res_rows > 0:
                spark_w = max(8, min(22, w - 52))
                tbl_hdr = (
                    f" {'Field':<14} {'Initial':>10} {'Latest':>10} {'Drop':>9}  {'Trend':<{spark_w}}"
                )
                lines.append(_pad_ansi(_style(tbl_hdr, _FG_MUTED, _BOLD, use_color=use_color), w))
                for fname, first_r, latest_r, _final_r, drop, hist in res_items[:max_res_rows]:
                    f_disp = _clip_plain(fname, 14)
                    sp = (
                        _render_spark(hist, spark_w)
                        if hist
                        else ""
                    )
                    drop_txt = f"{drop:+.1f} dec"
                    rcol = _residual_color(latest_r)
                    row_txt = (
                        f" {_style(f'{f_disp:<14}', _FG_PRIMARY, _BOLD, use_color=use_color)}"
                        f" {_style(f'{first_r:>10.2e}', _FG_MUTED, use_color=use_color)}"
                        f" {_style(f'{latest_r:>10.2e}', rcol, _BOLD, use_color=use_color)}"
                        f" {_style(f'{drop_txt:>9}', _FG_GREEN if drop <= -1.0 else _FG_MUTED, use_color=use_color)}"
                        f"  {_style(sp, _FG_ACCENT, use_color=use_color)}"
                    )
                    lines.append(_pad_ansi(row_txt, w))
                if len(res_items) > max_res_rows:
                    more = len(res_items) - max_res_rows
                    lines.append(
                        _pad_ansi(
                            _style(f"   … +{more} more solved fields", _FG_MUTED, use_color=use_color),
                            w,
                        )
                    )
        else:
            # Meshing Dashboard
            phase_label = mesh_sub or "preparing"
            sub_detail_parts: list[str] = [f"Phase: {phase_label}"]
            if mesh_ref_i is not None and phase_label == "castellated":
                sub_detail_parts.append(f"refinement iter {mesh_ref_i}")
            elif mesh_snap_i is not None and phase_label == "snap":
                sub_detail_parts.append(f"morph iter {mesh_snap_i}")
            elif mesh_lay_i is not None and phase_label == "layers":
                sub_detail_parts.append(f"layer iter {mesh_lay_i}")
            if mesh_cells is not None:
                sub_detail_parts.append(f"cells={mesh_cells:,}")
            if mesh_faces is not None:
                sub_detail_parts.append(f"faces={mesh_faces:,}")
            if mesh_points is not None:
                sub_detail_parts.append(f"points={mesh_points:,}")

            mesh_line = (
                " "
                + _style("MESH", _FG_ACCENT, _BOLD, use_color=use_color)
                + "  "
                + _style("  ·  ".join(sub_detail_parts), _FG_PRIMARY, use_color=use_color)
            )
            lines.append(_pad_ansi(mesh_line, w))

            if mesh_no is not None or mesh_sk is not None or mesh_passed is not None:
                q_parts: list[str] = []
                if mesh_no is not None:
                    q_parts.append(f"maxNonOrtho={mesh_no:.1f}°")
                if mesh_sk is not None:
                    q_parts.append(f"maxSkewness={mesh_sk:.2f}")
                if mesh_passed is not None:
                    gate = (
                        _style("PASS", _FG_GREEN, _BOLD, use_color=use_color)
                        if mesh_passed
                        else _style("FAIL", _FG_RED, _BOLD, use_color=use_color)
                    )
                    q_parts.append(f"checkMesh={gate}")
                lines.append(_pad_ansi("   Quality: " + "  ·  ".join(q_parts), w))

        # --- 4. Log Viewport ---
        lines.append(rule)
        footer_rows = 2  # Status banner + hotkeys bar
        log_hdr_rows = 1
        log_rows = max(2, h - len(lines) - log_hdr_rows - footer_rows)

        if log_follow:
            log_mode = _style("[FOLLOW]", _FG_GREEN, use_color=use_color)
        else:
            log_mode = _style(f"[SCROLL -{log_scroll_off} · F to follow]", _FG_AMBER, use_color=use_color)
        lines.append(
            _pad_ansi(
                " " + _style("Output Log", _FG_MUTED, _BOLD, use_color=use_color) + "  " + log_mode,
                w,
            )
        )

        visible_logs = monitor.logs.visible_lines(log_rows)
        for lg in visible_logs:
            lines.append(_pad_ansi(" " + _render_log_line(lg, w - 2, use_color=use_color), w))
        for _ in range(max(0, log_rows - len(visible_logs))):
            lines.append(" " * w)

        # --- 5. Persistent Status + Action Footer (2 rows) ---
        if error_msg:
            banner_txt = " ✕ " + error_msg.splitlines()[0]
            banner_col = _FG_RED + _BOLD
        elif status_banner:
            icon = {"ok": "✓", "warn": "!", "error": "✕"}.get(status_level, "·")
            banner_txt = f" {icon} {status_banner}"
            banner_col = {
                "ok": _FG_GREEN,
                "warn": _FG_AMBER,
                "error": _FG_RED + _BOLD,
            }.get(status_level, _FG_MUTED)
        else:
            banner_txt = " · Running inside WSL2 — QuickEdit disabled (mouse clicks will not freeze OpenFOAM)"
            banner_col = _FG_MUTED
        lines.append(_pad_ansi(_style(banner_txt, banner_col, use_color=use_color), w))

        s_state = "ON" if stop_after else "OFF"
        footer_plain = (
            f" [W] Write Now & Stop   [S] Stop After Stage ({s_state})   "
            f"[K] Abort Now   [↑/↓/PgUp/PgDn] Scroll   [F] Follow "
        )
        if use_color:
            footer_str = _BG_FOOTER + _FG_PRIMARY + _clip_plain(footer_plain, w).ljust(w) + _RESET
        else:
            footer_str = _clip_plain(footer_plain, w).ljust(w)
        lines.append(_pad_ansi(footer_str, w))

    # Guarantee exact row count = h
    if len(lines) > h:
        lines = lines[:h]
    while len(lines) < h:
        lines.append(" " * w)
    return "\n".join(lines)


def _render_spark(history: list[float], width: int) -> str:
    from .monitor import render_sparkline

    return render_sparkline(history, width=width, log_scale=True, style="block")


# ---------------------------------------------------------------------------
# Plain-CLI Streaming Fallback
# ---------------------------------------------------------------------------


class _PlainCLIStreamer:
    """Concise line-oriented progress monitor for ``--ui cli`` / non-VT consoles."""

    def __init__(self, monitor: ExecutionMonitor, stream: TextIO) -> None:
        self._monitor = monitor
        self._stream = stream
        self._last_stage: str | None = None
        self._last_step: int = -1
        self._last_print_t: float = 0.0

    def emit_tick(self, *, force: bool = False) -> None:
        """Emit a single plain-text progress tick to the output stream."""
        now = time.monotonic()
        with self._monitor._lock:
            st = self._monitor.current_stage
            st_name = st.label if st else None
            step = self._monitor.solver.step_count
            cur_t = self._monitor.solver.current_time
            end_t = self._monitor.solver.end_time
            res_summary = ", ".join(
                f"{k}={v.latest_initial:.2e}"
                for k, v in list(self._monitor.solver.residuals.items())[:5]
            )
            elapsed = self._monitor.elapsed_seconds

        if st_name and st_name != self._last_stage:
            self._last_stage = st_name
            self._write(f"[Butterfly {format_duration(elapsed)}] Stage: {st_name}\n")

        if (step > self._last_step and (now - self._last_print_t) >= 0.5) or (force and step > self._last_step):
            self._last_step = step
            self._last_print_t = now
            t_disp = f"{cur_t:g}" if cur_t is not None else str(step)
            end_disp = f"/{end_t:g}" if end_t is not None else ""
            tail = f" | {res_summary}" if res_summary else ""
            self._write(f"[Butterfly {format_duration(elapsed)}] Time={t_disp}{end_disp}{tail}\n")

    def _write(self, text: str) -> None:
        try:
            self._stream.write(text)
            self._stream.flush()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Top-level UI Execution Driver (`run_with_ui`)
# ---------------------------------------------------------------------------


def _write_tui_frame(stream: TextIO, frame: str) -> None:
    # Synchronized output (\x1b[?2026h ... \x1b[?2026l) + home cursor + per-line clear
    body = "\r\n".join(ln + "\x1b[K" for ln in frame.split("\n"))
    payload = "\x1b[?2026h\x1b[H" + body + "\x1b[J\x1b[?2026l"
    stream.write(payload)
    stream.flush()


def run_with_ui(
    monitor: ExecutionMonitor,
    ui_mode: str | None,
    worker_fn: Callable[[], T],
    *,
    output_file: str | None = "-",
    refresh_hz: float = 12.0,
    error_pause_seconds: float = 6.0,
    done_pause_seconds: float = 0.5,
) -> T:
    """Run ``worker_fn`` under the resolved UI mode (``silent``, ``cli``, or ``tui``).

    - ``silent``: invokes ``worker_fn`` synchronously on the calling thread.
    - ``cli``: streams clean status lines to stderr (when JSON goes to stdout) or
      stdout (when ``--output-file`` is set), with graceful Ctrl+C handling.
    - ``tui``: enters flicker-free alternate screen TUI with Windows VT &
      QuickEdit protection, live residual sparklines, log scroll, and ``[W]/[S]/[K]``
      hotkeys.
    """
    effective = resolve_ui_mode(ui_mode, output_file)
    if effective == "silent":
        try:
            res = worker_fn()
            monitor.mark_finished(success=not monitor.abort_requested)
            return res
        except Exception as exc:
            monitor.mark_finished(success=False, error=str(exc))
            raise

    # Shared result box for worker thread
    box: dict[str, Any] = {"done": False, "result": None, "exc": None}

    def _run_worker() -> None:
        try:
            box["result"] = worker_fn()
            monitor.mark_finished(success=not monitor.abort_requested)
        except BaseException as exc:  # noqa: BLE001
            box["exc"] = exc
            monitor.mark_finished(success=False, error=str(exc))
        finally:
            box["done"] = True

    def _on_ctrl_c(*_args: Any) -> None:
        handle_ctrl_c(monitor)

    def _on_close() -> None:
        if monitor.is_in_solver_stage and not monitor.write_now_requested:
            monitor.request_write_now(background=False)
        else:
            monitor.request_abort(background_wsl_cleanup=False)

    # Install SIGINT handler cleanly (main thread only)
    prev_sigint = None
    in_main_thread = threading.current_thread() is threading.main_thread()
    if in_main_thread:
        try:
            prev_sigint = signal.getsignal(signal.SIGINT)
            signal.signal(signal.SIGINT, _on_ctrl_c)
        except Exception:
            prev_sigint = None

    try:
        if effective == "cli":
            out_stream = sys.stderr if (not output_file or output_file == "-") else sys.stdout
            streamer = _PlainCLIStreamer(monitor, out_stream)
            worker = threading.Thread(target=_run_worker, daemon=True)
            worker.start()
            while not box["done"]:
                streamer.emit_tick()
                worker.join(timeout=0.1)
            streamer.emit_tick(force=True)
            if box["exc"] is not None:
                raise box["exc"]
            return box["result"]  # type: ignore[return-value]

        # Interactive TUI mode
        title = f"Butterfly CFD — {monitor.case_name} ({monitor.solver_label})"
        sleep_dt = 1.0 / max(2.0, float(refresh_hz))
        out = sys.stdout

        with _WindowsConsoleGuard(title=title, on_ctrl_c=_on_ctrl_c, on_close=_on_close), _PosixTerminalGuard():
            # Enter alternate screen & hide cursor
            try:
                out.write("\x1b[?1049h\x1b[?25l\x1b[2J\x1b[H")
                out.flush()
            except Exception:
                pass

            worker = threading.Thread(target=_run_worker, daemon=True)
            worker.start()
            tick = 0
            try:
                while not box["done"]:
                    term = shutil.get_terminal_size((100, 30))
                    log_h = max(4, term.lines - 14)
                    # Drain all queued keystrokes
                    for _ in range(16):
                        k = poll_key()
                        if k is None:
                            break
                        handle_key_event(monitor, k, log_height=log_h)

                    frame = render_frame(monitor, term.columns, term.lines, tick=tick, use_color=True)
                    try:
                        _write_tui_frame(out, frame)
                    except Exception:
                        pass
                    tick += 1
                    worker.join(timeout=sleep_dt)

                # Final summary frame
                term = shutil.get_terminal_size((100, 30))
                final_frame = render_frame(monitor, term.columns, term.lines, tick=tick, use_color=True)
                try:
                    _write_tui_frame(out, final_frame)
                except Exception:
                    pass

                # Brief pause on error (or keypress to dismiss immediately) so new Windows console is readable
                pause_s = (
                    float(error_pause_seconds)
                    if box["exc"] is not None
                    else float(done_pause_seconds)
                )
                if pause_s > 0.0 and not monitor.abort_requested:
                    deadline = time.monotonic() + pause_s
                    while time.monotonic() < deadline:
                        if poll_key() is not None:
                            break
                        time.sleep(0.05)
            finally:
                # Always restore cursor & primary screen buffer
                try:
                    out.write("\x1b[?25h\x1b[?1049l")
                    out.flush()
                except Exception:
                    pass

        if box["exc"] is not None:
            raise box["exc"]
        return box["result"]  # type: ignore[return-value]
    finally:
        if in_main_thread and prev_sigint is not None:
            try:
                signal.signal(signal.SIGINT, prev_sigint)
            except Exception:
                pass


__all__ = [
    "handle_ctrl_c",
    "handle_key_event",
    "poll_key",
    "render_frame",
    "resolve_ui_mode",
    "run_with_ui",
]
