"""A clean exit or the last pressure correction alone cannot prove convergence."""
from __future__ import annotations

import json

import pytest
from click.testing import CliRunner

from butterfly_carbonfly.cli import carbonfly
from butterfly_carbonfly.convergence import audit_steady, audit_transient


@pytest.mark.parametrize("installed", [False, True])
def test_optional_library_detection_is_independent_of_base_solver(monkeypatch, installed):
    from butterfly_openfoam.wsl import CommandResult, EnvironmentInfo
    from butterfly_carbonfly import writer

    env = EnvironmentInfo(wsl_available=True, foam_run="/opt/openfoam13/bin/foamRun")
    monkeypatch.setattr(writer, "detect_environment", lambda cfg: env)
    lib = "/home/test/.local/share/butterfly-solvers/carbonfly13/libbfCarbonflySteady.so"
    stdout = "Profile loaded\nbase=/lib/libmulticomponentFluid.so\n"
    if installed:
        stdout += f"optional={lib}\n"
    monkeypatch.setattr(writer, "run_command", lambda *a, **kw: CommandResult("probe", 0, stdout, "", 0.1))
    status = writer.check_carbonfly_solver()
    assert status["multicomponent_available"]
    assert status["lib_multicomponent_fluid"] == "/lib/libmulticomponentFluid.so"
    assert status["bf_carbonfly_steady_installed"] is installed
    assert status["lib_bf_carbonfly_steady"] == (lib if installed else "")


def _steady_step(tracer="CO2", pressure="9.9e-6"):
    values = dict.fromkeys(("Ux", "Uy", "Uz", "k", "epsilon", "G", "h", tracer), "1e-7")
    return [
        "Time = 1250s",
        *(f"Solving for {f}, Initial residual = {v}, Final residual = 1e-10, No Iterations 1"
          for f, v in [*values.items(), ("p_rgh", pressure), ("p_rgh", "1e-8")]),
        "ExecutionTime = 100 s  ClockTime = 101 s",
        "PIMPLE solution converged in 1250 iterations",
        "End",
    ]


def test_steady_checks_first_solve_and_requires_actual_stop():
    good = _steady_step()
    assert audit_steady(good)["ok"]
    assert not audit_steady(_steady_step(pressure="1e-5"))["ok"]
    assert not audit_steady(_steady_step(pressure="nan"))["ok"]
    assert not audit_steady(good[:-1])["ok"]
    assert not audit_steady(good[:-2] + ["End"])["ok"]
    assert not audit_steady([line for line in good if "for G," not in line])["ok"]
    assert not audit_steady(good + ["Time = 1251s", "End"])["ok"]


def _iteration(n, pressure):
    return "\n".join(_steady_step(pressure=pressure)).replace("1250", str(n))


def test_reject_missing_or_repeated_stage_and_discontinuous_iterations():
    from butterfly_carbonfly.convergence import _REFINE, _WARM

    first = _iteration(1, "1e-6").splitlines()
    second = _iteration(2, "1e-6").splitlines()
    complete = [_WARM, *first, _REFINE, *second]
    assert audit_steady(complete)["phase"] == "refinement"
    assert audit_steady(complete)["ok"]
    for lines in (
        [_WARM, *first], [_REFINE, *second], [_WARM, *complete],
        [*complete, _REFINE, *second], ["FOAM FATAL IO ERROR", *complete],
        [_WARM, *first, _REFINE, *second[:-2], *_iteration(4, "1e-6").splitlines()],
    ):
        assert not audit_steady(lines)["ok"]


def test_single_steady_sdk_and_cli_fail_on_clean_exit_without_convergence(tmp_path, monkeypatch):
    from contextlib import nullcontext
    from butterfly_openfoam.wsl import CommandResult
    from butterfly_carbonfly import writer

    (tmp_path / "system").mkdir()
    ctrl = tmp_path / "system/controlDict"
    ctrl.write_text("/* cfSteadyStages 2; */\ncfSteadyStages 1; // strict\nendTime 1;\n")
    assert writer._case_checks(tmp_path) == (1, None)
    monkeypatch.setattr(writer, "staged_case", lambda *a, **kw: nullcontext("/case"))
    monkeypatch.setattr(writer, "run_command", lambda *a, **kw: CommandResult(
        "foamRun", 0, _iteration(1, "2e-5"), "", 0.1,
    ))
    result, _ = writer.run_carbonfly_case(tmp_path, check=False)
    assert not result.ok and "1e-5" in result.stderr
    with pytest.raises(RuntimeError, match="1e-5"):
        writer.run_carbonfly_case(tmp_path)
    run = CliRunner().invoke(carbonfly, ["run", str(tmp_path), "--ui", "silent"])
    assert run.exit_code == 1
    data = json.loads(run.output)
    assert not data["ok"] and not data["steady_convergence"]["ok"]
    assert data["returncode"] != 0
    ctrl.write_text("// cfSteadyStages 2;\n")
    assert writer.run_carbonfly_case(tmp_path)[0].ok
    ctrl.write_text("cfSteadyStages 3;")
    with pytest.raises(ValueError, match="cfSteadyStages"):
        writer.run_carbonfly_case(tmp_path)


@pytest.mark.parametrize(
    "warm,final,cap,ok,calls",
    [
        (_iteration(1, "8e-5"), _iteration(2, "8e-6"), 3, True, 2),
        (_iteration(1, "8e-6"), "", 1, False, 1),
        (_iteration(1, "1e-4"), "", 4, False, 1),
        (_iteration(1, "8e-5").removesuffix("End"), "", 3, False, 1),
        (_iteration(1, "8e-5"), _iteration(3, "8e-6"), 4, False, 2),
        (_iteration(1, "8e-5"), _iteration(2, "1e-5"), 4, False, 2),
        (_iteration(1, "8e-6"), "", 3, False, 2),
    ],
)
def test_staged_run_requires_verified_switch_and_final_stop(
    tmp_path, monkeypatch, warm, final, cap, ok, calls
):
    from butterfly_openfoam.wsl import CommandResult, WSLConfig
    from butterfly_carbonfly import writer

    (tmp_path / "system").mkdir()
    (tmp_path / "system/controlDict").write_text(f"endTime {cap};\n")
    seen = []

    def execute(command, **kwargs):
        seen.append(kwargs)
        assert kwargs["env"]["MONITOR"] == "preserved"
        return CommandResult("foamRun", 0, warm if len(seen) == 1 else final, "", 1.0)

    monkeypatch.setattr(writer, "run_command", execute)
    log = tmp_path / "log.multicomponentFluid"
    result = writer._run_staged_steady(
        ["foamRun"], case=tmp_path, cwd="/case", config=WSLConfig(),
        log_file=log, timeout=10, check=False, monitor=None, env={"MONITOR": "preserved"},
    )
    assert result.ok is ok and len(seen) == calls
    assert seen[0]["env"]["BF_CARBONFLY_STAGE"] == "warm"
    if calls == 2:
        assert seen[1]["env"]["BF_CARBONFLY_STAGE"] == "refine"
        assert seen[1]["env"]["BF_CARBONFLY_START"] == "1"
        assert seen[1]["timeout"] == 9 and result.duration_seconds == 2
    audit = audit_steady(log.read_text().splitlines())
    assert audit["ok"] is ok
    if ok:
        assert audit["warmup_iteration"] == 1 and audit["iteration"] == 2


def test_steady_excess_requires_independent_balance_and_reports_tracer():
    lines = _steady_step("CO2Excess")
    assert not audit_steady(lines)["ok"]
    lines.insert(1, "CO2 physical L1 defect / supply = 0.0001")
    assert not audit_steady(lines)["ok"]
    lines[1] = "CO2 physical L1 defect / supply = 6e-8"
    report = audit_steady(lines)
    assert report["ok"] and report["co2_l1_defect_over_supply"] == 6e-8
    assert "CO2" not in report["initial"] and report["tracer"] == "CO2Excess"
    result = CliRunner().invoke(carbonfly, ["check-convergence", "--steady", "-"],
                                input="\n".join(lines))
    assert result.exit_code == 0 and json.loads(result.output) == report


def _step(t, pressure="4e-6"):
    def solve(field, value):
        return f"GAMG: Solving for {field}, Initial residual = {value}, Final residual = 1e-10, No Iterations 3"

    return [
        f"Time = {t}s", "PIMPLE: Iteration 1", solve("Ux", 0.1),
        "PIMPLE: Converged ", "PIMPLE: Iteration 2",
        *(solve(field, "1e-7") for field in ("Ux", "Uy", "Uz", "h", "CO2", "G", "k", "epsilon")),
        solve("p_rgh", pressure), solve("p_rgh", "1e-9"),
        "PIMPLE: Converged in 2 iterations", "ExecutionTime = 10 s  ClockTime = 11 s",
    ]


def test_all_steps_and_first_pressure_solve():
    lines = _step(0.005, "1e-5") + _step(0.01) + ["End"]
    report = audit_transient(iter(lines), 0.01)
    assert not report["ok"] and report["passed"] == 1 and report["steps"] == 2
    assert report["worst"] == {"field": "p_rgh", "time": 0.005, "initial": 1e-5}
    assert report["first_failure"]["time"] == 0.005
    assert report["criterion_applicable"]


def test_single_corrector_piso_is_not_a_failed_pimple_iteration():
    lines = [
        "PIMPLE: Operating solver in transient mode with 1 outer corrector",
        "PIMPLE: Operating solver in PISO mode",
        "deltaT = 0.005", "Time = 0.005s",
        "DICPCG: Solving for p_rgh, Initial residual = 0.83, Final residual = 1e-7, No Iterations 31",
        "ExecutionTime = 1 s  ClockTime = 1 s", "End",
    ]
    report = audit_transient(lines, 0.005)
    assert not report["ok"] and not report["criterion_applicable"]
    assert report["reached_end_time"] and report["ended"] and report["steps"] == 1
    assert "PISO" in report["first_failure"]["reason"]


def test_transient_audit_tracks_adaptive_steps_and_restarts():
    start = ["Create mesh for time = 4.35"]
    first = ["deltaT = 5e-3", *_step(4.355)]
    second = ["deltaT = 0.0025", *_step(4.3575)]
    end = ["End"]
    report = audit_transient(start + first + second + end, 4.3575)
    assert report["ok"] and report["passed"] == 2
    for fragment in (
        start + second, start + first + second[1:],
        start + first + ["deltaT = 0.001"] + second,
        start + first + ["deltaT = inf"] + second[1:],
        start + first + second + ["deltaT = 0.005"],
        ["FOAM FATAL ERROR"] + start + first + second,
    ):
        report = audit_transient(fragment + end, 4.3575)
        assert not report["ok"] and report["first_failure"]["invalid"]
        json.dumps(report, allow_nan=False)


def test_transient_shift_requires_original_balance_in_every_final_sweep():
    def shifted(t, value):
        step = [s.replace("for CO2,", "for CO2Excess,") for s in _step(t)]
        if value is not None:
            step.insert(-4, "CO2 physical L1 defect / supply = " + value)
        return step

    tail = shifted(0.01, "2e-8") + ["End"]
    report = audit_transient(shifted(0.005, "5.2e-7") + tail, 0.01)
    assert report["ok"] and report["tracer"] == "CO2Excess"
    assert report["max_co2_l1_defect_over_supply"] == 5.2e-7
    for value in ("1e-5", "nan", "-0.5", "bad", None):
        first = shifted(0.005, value)
        first.insert(2, "CO2 physical L1 defect / supply = 1e-8")
        report = audit_transient(first + tail, 0.01)
        assert not report["ok"] and report["first_failure"]["time"] == 0.005
        json.dumps(report, allow_nan=False)
    assert not audit_transient(_step(0.005) + tail, 0.01)["ok"]


def test_checked_transient_sdk_and_cli_reject_rebound_in_earlier_step(tmp_path, monkeypatch):
    from contextlib import nullcontext
    from butterfly_openfoam.wsl import CommandResult
    from butterfly_carbonfly import writer

    (tmp_path / "system").mkdir()
    ctrl = tmp_path / "system/controlDict"
    ctrl.write_text("cfTransientAudit yes;\nendTime 0.01;\n")
    assert writer._case_checks(tmp_path) == (0, 0.01)
    monkeypatch.setattr(writer, "staged_case", lambda *a, **kw: nullcontext("/case"))
    lines = _step(0.005, "1.01e-5") + _step(0.01) + ["End"]

    def solve(*args, **kwargs):
        log = kwargs["log_file"]
        log.write_text("\n".join(lines))
        return CommandResult("foamRun", 0, "\n".join(lines), "", 0.1, log_file=log)

    monkeypatch.setattr(writer, "run_command", solve)
    with pytest.raises(RuntimeError, match="every step"):
        writer.run_carbonfly_case(tmp_path)
    run = CliRunner().invoke(carbonfly, ["run", str(tmp_path), "--ui", "silent"])
    assert run.exit_code == 1
    data = json.loads(run.output)
    assert not data["ok"] and data["transient_convergence"]["passed"] == 1
    assert data["transient_convergence"]["first_failure"]["time"] == 0.005
    ctrl.write_text("cfTransientAudit report;\nendTime 0.01;\n")
    assert writer._case_checks(tmp_path) == (0, None)
    assert writer._case_checks(tmp_path, include_reports=True) == (0, 0.01)
    report_run = CliRunner().invoke(carbonfly, ["run", str(tmp_path), "--ui", "silent"])
    assert report_run.exit_code == 0, report_run.output
    report_data = json.loads(report_run.output)
    assert report_data["ok"] and "warning" in report_data
    assert report_data["transient_convergence"] == data["transient_convergence"]
    ctrl.write_text("cfTransientAudit yes;\nendTime 0.01;\n")
    lines[:] = _step(0.005) + _step(0.01) + ["End"]
    assert writer.run_carbonfly_case(tmp_path)[0].ok


@pytest.mark.parametrize("token", ["for G,", "for Ux,", "for CO2,", "Converged in", "ExecutionTime", "End"])
def test_incomplete_log_rejected(token):
    lines = [s for s in _step(0.005) + ["End"] if token not in s]
    assert not audit_transient(lines, 0.005)["ok"]


@pytest.mark.parametrize("value", ["nan", "inf", "-1", "broken"])
def test_bad_residual_rejected(value):
    report = audit_transient(_step(0.005, value) + ["End"], 0.005)
    assert not report["ok"] and report["first_failure"]["invalid"]
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize("stamp", ["nan", "1e999", "1.2.3", "-1", "0"])
def test_invalid_time_never_passes_or_produces_nonfinite_json(stamp):
    bad = [f"Time = {stamp}s"]
    for report in (audit_steady(bad + _steady_step()),
                   audit_transient(bad + _step(0.005) + ["End"], 0.005)):
        assert not report["ok"]
        json.dumps(report, allow_nan=False)


def test_cli_rejects_early_end(tmp_path):
    log = tmp_path / "log.multicomponentFluid"
    log.write_text("\n".join(_step(0.005) + ["End"]))
    args = ["check-convergence", str(log), "--end-time"]
    runner = CliRunner()
    good = runner.invoke(carbonfly, [*args, "0.005"])
    assert good.exit_code == 0 and json.loads(good.output)["ok"]
    early = runner.invoke(carbonfly, [*args, "0.01"])
    assert early.exit_code == 1 and not json.loads(early.output)["reached_end_time"]
