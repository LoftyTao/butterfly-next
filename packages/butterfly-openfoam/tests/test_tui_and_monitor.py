"""Unit tests for pure-Python OpenFOAM TUI, ExecutionMonitor, hotkeys, sparklines, and controlDict mutation."""
from __future__ import annotations

import io
from pathlib import Path
from unittest import mock

from click.testing import CliRunner
import pytest

from butterfly_openfoam.cli import openfoam as openfoam_cli
from butterfly_openfoam.foamfile import FoamFile
from butterfly_openfoam.meshing import run_meshing
from butterfly_openfoam.monitor import (
    ExecutionMonitor,
    LogBuffer,
    StageInfo,
    classify_log_line,
    render_sparkline,
)
from butterfly_openfoam.multiregion import run_multiregion_case
from butterfly_openfoam.tui import (
    _strip_ansi,
    _visible_len,
    handle_ctrl_c,
    handle_key_event,
    render_frame,
    resolve_ui_mode,
    run_with_ui,
)
from butterfly_openfoam.writer import run_solver
from butterfly_openfoam.wsl import (
    CommandResult,
    WSLConfig,
    mutate_control_dict_stop_at,
    trigger_write_now,
)


# ---------------------------------------------------------------------------
# 1. controlDict runtime mutation (`stopAt writeNow;`)
# ---------------------------------------------------------------------------


def test_mutate_control_dict_preserves_validity_and_comments(tmp_path: Path) -> None:
    sample = """/*--------------------------------*- C++ -*----------------------------------*\\
  stopAt          doNotTouchInsideBlockComment;
\\*---------------------------------------------------------------------------*/
FoamFile
{
    format      ascii;
    class       dictionary;
    location    "system";
    object      controlDict;
}
// stopAt          nextWrite;
solver          incompressibleFluid;
startFrom       startTime;
startTime       0;
stopAt          endTime; // stop at end
endTime         500;
deltaT          1;
writeControl    timeStep;
writeInterval   100;
runTimeModifiable false;
"""
    mutated = mutate_control_dict_stop_at(sample, stop_at="writeNow")
    # Comments untouched
    assert "stopAt          doNotTouchInsideBlockComment;" in mutated
    assert "// stopAt          nextWrite;" in mutated
    # Active stopAt & runTimeModifiable updated
    assert "stopAt          writeNow; // stop at end" in mutated
    assert "runTimeModifiable true;" in mutated

    # Verify OpenFOAM FoamFile parser round-trip validity
    ctrl_path = tmp_path / "system" / "controlDict"
    ctrl_path.parent.mkdir(parents=True)
    ctrl_path.write_text(mutated, encoding="utf-8", newline="\n")
    parsed = FoamFile.from_file(ctrl_path)
    assert parsed.data["stopAt"] == "writeNow"
    assert parsed.data["endTime"] == 500
    assert parsed.data["runTimeModifiable"] is True


def test_trigger_write_now_local_path_updates_file_and_mtime(tmp_path: Path) -> None:
    ctrl = tmp_path / "system" / "controlDict"
    ctrl.parent.mkdir(parents=True)
    ctrl.write_text("stopAt endTime;\nendTime 100;\nrunTimeModifiable true;\n", encoding="utf-8")
    before_mtime = ctrl.stat().st_mtime

    ok = trigger_write_now(tmp_path)
    assert ok is True
    assert "stopAt writeNow;" in ctrl.read_text(encoding="utf-8")
    assert ctrl.stat().st_mtime >= before_mtime + 1.0


# ---------------------------------------------------------------------------
# 2. Sparklines & LogBuffer
# ---------------------------------------------------------------------------


def test_render_sparkline_scales_and_styles() -> None:
    assert render_sparkline([], width=10) == ""
    assert len(render_sparkline([1.0], width=10)) == 1
    # Constant series produces uniform mid-level bars
    const = render_sparkline([1e-3, 1e-3, 1e-3, 1e-3], width=10)
    assert len(const) == 4 and len(set(const)) == 1

    # Exponential residual decay renders monotonically descending heights
    decay = [1.0, 1e-1, 1e-2, 1e-3, 1e-4, 1e-5]
    sp_block = render_sparkline(decay, width=6, log_scale=True, style="block")
    assert len(sp_block) == 6
    assert sp_block[0] == "█"
    assert sp_block[-1] == "▁"

    sp_braille = render_sparkline(decay, width=6, log_scale=True, style="braille")
    assert len(sp_braille) == 6
    assert sp_braille[0] == "⣾"
    assert sp_braille[-1] == "⠀"

    # Downsampling clamps to width
    long_series = [10.0 ** (-i / 20.0) for i in range(100)]
    sp_down = render_sparkline(long_series, width=16)
    assert len(sp_down) == 16


def test_log_buffer_ring_classification_and_scrolling() -> None:
    assert classify_log_line("--> FOAM FATAL IO ERROR: missing patch") == "error"
    assert classify_log_line("--> FOAM Warning : high non-orthogonality") == "warn"
    assert classify_log_line("Time = 12") == "time"
    assert classify_log_line("Solving for Ux, Initial residual = 0.1") == "info"

    buf = LogBuffer(maxlen=120)
    for i in range(150):
        buf.append(f"line {i}")
    assert len(buf) == 120
    assert buf.follow is True
    vis = buf.visible_lines(5)
    assert [ln.text for ln in vis] == [f"line {i}" for i in range(145, 150)]

    buf.scroll_up(10, viewport_height=5)
    assert buf.follow is False
    assert buf.scroll_offset == 10
    vis_up = buf.visible_lines(5)
    assert [ln.text for ln in vis_up] == [f"line {i}" for i in range(135, 140)]

    # Appending while scrolled up keeps viewport anchored
    buf.append("line 150")
    assert buf.follow is False
    vis_anchored = buf.visible_lines(5)
    assert [ln.text for ln in vis_anchored] == [f"line {i}" for i in range(135, 140)]

    buf.page_down(5)
    assert buf.scroll_offset == 7
    buf.jump_bottom()
    assert buf.follow is True
    assert buf.scroll_offset == 0
    assert buf.visible_lines(2)[-1].text == "line 150"


# ---------------------------------------------------------------------------
# 3. ExecutionMonitor parsing, hotkeys, and ANSI frame rendering
# ---------------------------------------------------------------------------


def test_monitor_meshing_and_solver_parsing_and_hotkeys(tmp_path: Path) -> None:
    (tmp_path / "system").mkdir()
    (tmp_path / "system" / "controlDict").write_text(
        "startTime 0;\nendTime 100;\ndeltaT 1;\nwriteInterval 50;\n",
        encoding="utf-8",
    )
    mon = ExecutionMonitor(
        case_dir=tmp_path,
        solver_label="incompressibleFluid",
        dialect="foundation_v13",
        distro="Ubuntu-24.04",
        stage_to_linux=True,
        n_processors=4,
        stages=[
            StageInfo("blockMesh", "blockMesh"),
            StageInfo("snappyHexMesh", "snappyHexMesh"),
            StageInfo("checkMesh", "checkMesh"),
            StageInfo("solver", "foamRun", is_solver=True),
            StageInfo("sync", "WSL2 Sync"),
        ],
    )
    assert mon.solver.end_time == 100.0

    # Feed meshing & checkMesh output
    mon.mark_stage_start("snappyHexMesh")
    for ln in [
        "Refinement phase",
        "Refinement iteration : 2",
        "Morphing phase",
        "Morph iteration 3",
        "Adding layers",
        "Layer addition iteration 1",
        "Layer mesh : cells:12450 faces:38000 points:14200",
    ]:
        mon.on_line(ln)
    assert mon.mesh.subphase == "layers"
    assert mon.mesh.cells == 12450
    assert mon.mesh.refinement_iter == 2
    assert mon.mesh.snap_iter == 3
    assert mon.mesh.layer_iter == 1

    # Pressing [W] during meshing warns instead of sending writeNow
    write_calls: list[str] = []
    mon._write_now_fn = lambda d, _cfg: (write_calls.append(d) or True)
    assert handle_key_event(mon, "w") == "write_now"
    assert mon.write_now_requested is False
    assert not write_calls

    # Pressing [S] arms stop_after_stage
    assert handle_key_event(mon, "s") == "stop_after_stage"
    assert mon.stop_after_stage is True
    assert handle_key_event(mon, "S") == "stop_after_stage"
    assert mon.stop_after_stage is False

    mon.mark_stage_done("snappyHexMesh")
    mon.mark_stage_start("checkMesh")
    mon.on_line("    cells:            12450")
    mon.on_line("    Mesh non-orthogonality Max: 42.5 average: 8.1")
    mon.on_line("    Max skewness = 1.25 OK.")
    mon.on_line("Mesh OK.")
    assert mon.mesh.max_non_ortho == pytest.approx(42.5)
    assert mon.mesh.max_skewness == pytest.approx(1.25)
    assert mon.mesh.passed is True
    mon.mark_stage_done("checkMesh")

    # Render meshing frame across terminal sizes
    for w, h in ((60, 16), (80, 24), (120, 35)):
        frame = render_frame(mon, w, h, tick=3, use_color=True)
        rows = frame.split("\n")
        assert len(rows) == h
        for row in rows:
            assert _visible_len(row) <= w
        plain = _strip_ansi(frame)
        assert "12,450" in plain
        assert "42.5" in plain

    # Transition to solver stage & feed multi-step residuals
    mon.set_stage_context("/home/u/OpenFOAM/butterfly_runs/demo_123", WSLConfig())
    mon.mark_stage_start("solver", is_solver=True)
    for t in range(1, 8):
        mon.on_line(f"Time = {t}")
        mon.on_line(f"smoothSolver:  Solving for Ux, Initial residual = {1.0 / (2 ** t):.6e}, Final residual = {1e-7:.6e}, No Iterations 4")
        mon.on_line(f"GAMG:  Solving for p, Initial residual = {0.5 / (1.8 ** t):.6e}, Final residual = {1e-7:.6e}, No Iterations 6")
        mon.on_line(f"time step continuity errors : sum local = 1.2e-08, global = -3.4e-10, cumulative = 5.6e-09")
        mon.on_line(f"ExecutionTime = {t * 0.5:.2f} s  ClockTime = {t} s")

    assert mon.solver.current_time == 7.0
    assert mon.solver.progress_fraction == pytest.approx(0.07)
    assert "Ux" in mon.solver.residuals and "p" in mon.solver.residuals
    assert len(mon.solver.residuals["Ux"].history) == 7
    assert mon.solver.residuals["Ux"].log10_drop < -1.5

    # First Ctrl+C in solver triggers graceful writeNow (NOT abort!)
    assert handle_ctrl_c(mon) == "ctrl_c_graceful"
    assert mon.write_now_requested is True
    assert mon.abort_requested is False

    # Render solver frames across 4 terminal sizes
    for w, h in ((60, 16), (80, 24), (120, 35), (160, 45)):
        frame = render_frame(mon, w, h, tick=5, use_color=True)
        rows = frame.split("\n")
        assert len(rows) == h
        for row in rows:
            assert _visible_len(row) <= w
        plain = _strip_ansi(frame)
        assert "SOLVER" in plain
        assert "Ux" in plain
        assert "WRITE NOW" in plain

    # Scroll keys & follow
    assert handle_key_event(mon, "UP", log_height=6) == "scroll_up"
    assert mon.logs.follow is False
    assert handle_key_event(mon, "f", log_height=6) == "follow"
    assert mon.logs.follow is True

    # Second Ctrl+C triggers abort & invokes WSL cleanup hook
    kill_calls: list[tuple[str | None, str | None]] = []
    mon._kill_wsl_fn = lambda rid, rdir, _cfg: (kill_calls.append((rid, rdir)) or 1)
    assert handle_ctrl_c(mon) == "ctrl_c_abort"
    assert mon.abort_requested is True
    assert mon.abort_event.is_set()


# ---------------------------------------------------------------------------
# 4. Stage gating & parallel reconstructPar after writeNow (mocked WSL)
# ---------------------------------------------------------------------------


@pytest.fixture
def local_case_path(monkeypatch):
    """Mock the WSL path translation alongside the stubbed solver commands."""
    monkeypatch.setattr("butterfly_openfoam.wsl.win_to_wsl_path", lambda path, distro: "/test/case")


@pytest.mark.usefixtures("local_case_path")
def test_run_solver_parallel_reconstructs_after_write_now(tmp_path: Path, monkeypatch) -> None:
    import butterfly_openfoam.writer as of_writer

    (tmp_path / "system").mkdir()
    (tmp_path / "system" / "controlDict").write_text("endTime 500;\n", encoding="utf-8")

    cmds: list[str] = []
    mon = ExecutionMonitor(case_dir=tmp_path, solver_label="incompressibleFluid", n_processors=2)
    mon._write_now_fn = lambda _d, _c: True

    def _fake_run(cmd, **kw):
        cstr = cmd if isinstance(cmd, str) else " ".join(cmd)
        cmds.append(cstr)
        if "foamRun" in cstr:
            cb = kw.get("stream_callback")
            if cb:
                cb("Time = 12")
                cb("smoothSolver:  Solving for Ux, Initial residual = 0.01, Final residual = 1e-6, No Iterations 3")
            # Simulate user pressing [W] mid-solver
            mon.request_write_now(background=False)
            return CommandResult(cstr, 0, "Time = 12\nsmoothSolver:  Solving for Ux, Initial residual = 0.01, Final residual = 1e-6, No Iterations 3\n", "", 0.5)
        return CommandResult(cstr, 0, "", "", 0.1)

    monkeypatch.setattr(of_writer, "run_command", _fake_run)
    res, residuals = run_solver(
        tmp_path,
        n_processors=2,
        config=WSLConfig(stage_to_linux=False),
        monitor=mon,
    )
    assert res.ok is True
    assert res.early_stopped is True
    assert mon.early_stopped is True
    assert mon.early_stop_time == 12.0
    assert "Ux" in residuals
    assert any("decomposePar" in c for c in cmds)
    assert any("mpirun -np 2" in c for c in cmds)
    # CRITICAL: reconstructPar -latestTime MUST still run after graceful writeNow!
    assert any("reconstructPar -latestTime" in c for c in cmds)


@pytest.mark.usefixtures("local_case_path")
def test_run_multiregion_stage_gate_skips_solver(tmp_path: Path, monkeypatch) -> None:
    import butterfly_openfoam.multiregion as mr_mod

    (tmp_path / "system").mkdir()
    (tmp_path / "system" / "controlDict").write_text(
        "regionSolvers { air fluid; wall solid; }\nendTime 50;\n",
        encoding="utf-8",
    )
    cmds: list[str] = []
    mon = ExecutionMonitor(case_dir=tmp_path, solver_label="foamMultiRun")
    mon.toggle_stop_after_stage()  # Arm [S] Stop After Stage

    def _fake_run(cmd, **kw):
        cstr = cmd if isinstance(cmd, str) else " ".join(cmd)
        cmds.append(cstr)
        if cstr.startswith("checkMesh"):
            return CommandResult(cstr, 0, "cells: 64\nMesh OK.\n", "", 0.1)
        return CommandResult(cstr, 0, "", "", 0.1)

    monkeypatch.setattr(mr_mod, "run_command", _fake_run)
    out = run_multiregion_case(
        tmp_path,
        run_mesh=True,
        config=WSLConfig(stage_to_linux=False),
        monitor=mon,
    )
    assert out["ok"] is True
    assert out["stage_stopped"] is True
    assert out["stopped_after_stage"] == "meshing"
    assert out["early_stopped"] is False
    assert any("blockMesh" in c for c in cmds)
    assert any("splitMeshRegions" in c for c in cmds)
    assert not any("foamMultiRun" in c for c in cmds)


@pytest.mark.usefixtures("local_case_path")
def test_run_meshing_stage_gate_records_meshing_stop(tmp_path: Path, monkeypatch) -> None:
    import butterfly_openfoam.meshing as mesh_mod

    cmds: list[str] = []
    mon = ExecutionMonitor(case_dir=tmp_path, solver_label="Mesh")
    mon.toggle_stop_after_stage()

    def _fake_run(cmd, **kw):
        cstr = cmd if isinstance(cmd, str) else " ".join(cmd)
        cmds.append(cstr)
        if cstr == "checkMesh":
            return CommandResult(cstr, 0, "cells: 100\nMesh OK.\n", "", 0.1)
        return CommandResult(cstr, 0, "", "", 0.1)

    monkeypatch.setattr(mesh_mod, "run_command", _fake_run)
    rep = run_meshing(
        tmp_path,
        backend="blockMesh",
        config=WSLConfig(stage_to_linux=False),
        return_core_report=False,
        monitor=mon,
    )
    assert rep.passed is True
    assert mon.stage_stopped is True
    assert mon.stopped_after_stage == "meshing"
    assert cmds == ["blockMesh", "checkMesh"]


# ---------------------------------------------------------------------------
# 5. UI mode resolution & CLI --ui option exposure
# ---------------------------------------------------------------------------


def test_ui_mode_resolution_and_cli_options(tmp_path: Path, monkeypatch) -> None:
    # Under pytest, auto resolves to silent so JSON stdout is untouched
    assert resolve_ui_mode("auto", "-") == "silent"
    assert resolve_ui_mode("silent", "-") == "silent"
    assert resolve_ui_mode("cli", "-") == "cli"

    # CLI mode streams to stderr when output_file == "-"
    mon = ExecutionMonitor(case_dir=tmp_path, solver_label="test")
    err_buf = io.StringIO()
    monkeypatch.setattr("sys.stderr", err_buf)

    def _work() -> str:
        mon.mark_stage_start("solver", is_solver=True)
        mon.on_line("Time = 1")
        mon.on_line("smoothSolver:  Solving for Ux, Initial residual = 0.02, Final residual = 1e-6, No Iterations 2")
        return "done"

    assert run_with_ui(mon, "cli", _work, output_file="-") == "done"
    assert "Time=1" in err_buf.getvalue()

    # Verify all 5 CLI commands expose --ui
    runner = CliRunner()
    for sub in ("mesh", "run", "run-multiregion"):
        r = runner.invoke(openfoam_cli, [sub, "--help"])
        assert r.exit_code == 0
        assert "--ui" in r.output

    from butterfly_umcf.cli import umcf as umcf_cli
    from butterfly_carbonfly.cli import carbonfly as cf_cli

    for grp in (umcf_cli, cf_cli):
        r = runner.invoke(grp, ["run", "--help"])
        assert r.exit_code == 0
        assert "--ui" in r.output
