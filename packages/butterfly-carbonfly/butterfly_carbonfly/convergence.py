"""Streaming checks for OF13 Carbonfly simulations with RNGkEpsilon and P1."""
from __future__ import annotations

import math
import re
from typing import Any, Iterable


_REQUIRED = frozenset(("Ux", "Uy", "Uz", "h", "CO2", "p_rgh", "k", "epsilon", "G"))
_SHIFTED_REQUIRED = _REQUIRED.difference({"CO2"}).union({"CO2Excess"})
_SOLVE = re.compile(r"Solving for (\w+), Initial residual = ([^,]+), Final residual = ([^,]+)")
_TIME = re.compile(r"Time = ([-+.\deE]+)s?")
_CONVERGED = re.compile(r"PIMPLE: Converged in (\d+) iterations?")
_STEADY_STOP = re.compile(r"PIMPLE solution converged in (\d+) iterations?")
_DEFECT = "CO2 physical L1 defect / supply = "
_WARM = "Butterfly Carbonfly: steady warm-up"
_REFINE = "Butterfly Carbonfly: steady refinement"


def _read_time(line: str) -> float | None:
    match = _TIME.fullmatch(line)
    if not match:
        return None
    try:
        value = float(match[1])
    except ValueError:
        return None
    return value if 0 < value < math.inf else None


def audit_steady(lines: Iterable[str]) -> dict[str, Any]:
    """Require a solver stop and all first initial residuals in that iteration.

    With a shifted scalar the original equation must also pass a separate L1
    balance check. Never label that quantity as a CO2 initial residual.
    """
    return _steady_report(lines, 1e-5)


def _steady_report(lines: Iterable[str], tolerance: float) -> dict[str, Any]:
    """The relaxed threshold is reserved for the intermediate restart check."""
    initial: dict[str, float] = {}
    time = stop = defect = None
    invalid = completed = ended = False
    phase = "single"
    first_time = warm_step = None
    for raw in lines:
        line = raw.strip()
        if "FOAM FATAL" in line:
            invalid = True
        elif line in (_WARM, _REFINE):
            if line == _REFINE:
                invalid |= not (
                    phase == "warmup" and first_time == 1 and completed and ended
                    and stop is not None and stop == time
                    and _REQUIRED.issubset(initial) and max(initial.values()) < 1e-4
                )
                warm_step = stop
                phase = "refinement"
            else:
                invalid |= phase != "single" or time is not None
                phase = "warmup"
            time = stop = defect = first_time = None
            initial.clear()
            completed = ended = False
        elif line.startswith("Time = "):
            current = _read_time(line)
            if current is None:
                invalid = True
                continue
            if time is not None:
                invalid |= current <= time or ended
                if phase != "single":
                    invalid |= current != time + 1 or not completed
            time = current
            if first_time is None:
                first_time = time
                if warm_step is not None and first_time != warm_step + 1:
                    invalid = True
            initial.clear()
            completed = ended = False
            stop = defect = None
        elif time is not None:
            try:
                if match := _SOLVE.search(line):
                    field, start, final = match.groups()
                    value = float(start)
                    if not (0 <= value < math.inf and 0 <= float(final) < math.inf):
                        invalid = True
                    elif field in _REQUIRED or field == "CO2Excess":
                        initial.setdefault(field, value)
                elif line.startswith(_DEFECT):
                    value = float(line[len(_DEFECT):])
                    if 0 <= value < math.inf:
                        defect = value
                    else:
                        invalid = True
                elif line.startswith("ExecutionTime ="):
                    completed = True
                elif match := _STEADY_STOP.fullmatch(line):
                    stop = int(match[1])
                elif line == "End":
                    ended = True
                elif line.startswith("PIMPLE: Iteration "):
                    invalid = True
            except ValueError:
                invalid = True

    shifted = "CO2Excess" in initial
    required = _SHIFTED_REQUIRED if shifted else _REQUIRED
    missing = sorted(required.difference(initial))
    ok = (
        phase != "warmup" and not invalid and completed and ended and stop is not None and stop == time
        and not missing and max(initial.values()) < tolerance
        and (not shifted or (defect is not None and defect < 1e-5))
    )
    return {
        "ok": ok, "iteration": time, "converged_in": stop, "ended": ended,
        "initial": initial, "missing": missing, "invalid": invalid, "tolerance": tolerance,
        "first_iteration": first_time, "warmup_iteration": warm_step, "phase": phase,
        "tracer": "CO2Excess" if shifted else "CO2", "co2_l1_defect_over_supply": defect,
    }


def audit_transient(lines: Iterable[str], end_time: float) -> dict[str, Any]:
    """Require completed steps and first initial residuals in the final outer sweep.

    Extra pressure corrections must not overwrite the first pressure solve.
    A PIMPLE message by itself does not cover a rebound in the final sweep.
    """
    if not math.isfinite(end_time) or end_time <= 0:
        raise ValueError("end_time must be positive and finite")
    time = None
    start_time = 0.0
    delta = None
    has_delta = False
    passed = steps = 0
    worst = None
    first_failure = None
    initial: dict[str, float] = {}
    tracer = None
    defect = max_defect = None
    iteration = converged = 0
    completed = ended = invalid = False
    piso = False

    def finish_step() -> None:
        nonlocal passed, steps, first_failure, worst, max_defect
        steps += 1
        shifted = tracer == "CO2Excess"
        required = _SHIFTED_REQUIRED if shifted else _REQUIRED
        missing = sorted(required.difference(initial))
        if defect is not None:
            max_defect = max(max_defect or 0.0, defect)
        if initial:
            field = max(initial, key=initial.get)
            if worst is None or initial[field] > worst["initial"]:
                worst = {"time": time, "field": field, "initial": initial[field]}
        if (completed and not invalid and iteration == converged > 0
                and not missing and max(initial.values()) < 1e-5
                and (not shifted or (defect is not None and defect < 1e-5))):
            passed += 1
        elif first_failure is None:
            first_failure = {"time": time, "missing": missing, "initial": initial.copy(),
                             "outer": iteration, "converged_in": converged,
                             "completed": completed, "invalid": invalid}
            if shifted:
                first_failure["co2_l1_defect_over_supply"] = defect

    for raw in lines:
        line = raw.strip()
        if line == "PIMPLE: Operating solver in PISO mode":
            # A single correction has no outer-loop convergence decision. In
            # particular, the upstream OF13 example is a PISO simulation.
            piso = True
            if first_failure is None:
                first_failure = {
                    "time": None,
                    "reason": "PISO has no outer corrector loop to audit for PIMPLE convergence.",
                }
        elif "FOAM FATAL" in line:
            invalid = True
            if first_failure is None:
                first_failure = {"time": time, "invalid": True, "reason": "solver fatal error"}
        elif line.startswith("Create mesh for time = "):
            try:
                start_time = float(line.partition(" = ")[2].removesuffix("s"))
            except ValueError:
                start_time = -1
            if (time is not None or not 0 <= start_time < math.inf) and first_failure is None:
                first_failure = {"time": None, "invalid": True, "reason": "invalid start time"}
        elif line.startswith("deltaT = "):
            # OF13 announces an adaptive step immediately before its Time line.
            # A missing intermediate block must not turn a partial log into a pass.
            if delta is not None and first_failure is None:
                first_failure = {"time": time, "invalid": True, "reason": "unconsumed deltaT"}
            has_delta = True
            delta = _read_time("Time = " + line.partition(" = ")[2])
            if delta is None and first_failure is None:
                first_failure = {"time": time, "invalid": True, "reason": "invalid deltaT"}
        elif line.startswith("Time = "):
            current = _read_time(line)
            if current is None:
                invalid = True
                if first_failure is None:
                    first_failure = {"time": None, "invalid": True, "reason": "invalid time"}
                continue
            if time is not None:
                finish_step()
            previous = start_time if time is None else time
            time = current
            invalid = time <= previous or ended
            if has_delta and (delta is None or not math.isclose(time, previous + delta, rel_tol=2e-10)):
                invalid = True
                if first_failure is None:
                    first_failure = {"time": time, "invalid": True, "reason": "time step gap",
                                     "previous_time": previous, "delta_t": delta}
            delta = None
            iteration = converged = 0
            completed = ended = False
            defect = None
            initial.clear()
        elif time is not None:
            if line.startswith("PIMPLE: Iteration "):
                iteration += 1
                invalid |= line != f"PIMPLE: Iteration {iteration}"
                defect = None
                initial.clear()
            elif line.startswith(_DEFECT):
                try:
                    value = float(line[len(_DEFECT):])
                    if 0 <= value < math.inf and defect is None:
                        defect = value
                    else:
                        invalid = True
                except ValueError:
                    invalid = True
            elif match := _SOLVE.search(line):
                field, start, final = match.groups()
                if field in ("CO2", "CO2Excess"):
                    invalid |= tracer is not None and field != tracer
                    tracer = field
                try:
                    value = float(start)
                    if not (0 <= value < math.inf and 0 <= float(final) < math.inf):
                        invalid = True
                    elif field in _REQUIRED or field == "CO2Excess":
                        initial.setdefault(field, value)
                except ValueError:
                    invalid = True
            elif match := _CONVERGED.fullmatch(line):
                converged = int(match[1])
            elif line.startswith("ExecutionTime ="):
                completed = True
            elif line == "End":
                ended = True
            elif "not converged" in line.lower():
                invalid = True
    if time is not None:
        finish_step()
    if delta is not None and first_failure is None:
        first_failure = {"time": time, "invalid": True, "reason": "incomplete time step"}
    reached = time is not None and math.isclose(time, end_time, rel_tol=1e-10)
    return {"ok": ended and reached and passed == steps and first_failure is None,
            "criterion_applicable": not piso,
            "steps": steps, "passed": passed,
            "ended": ended, "reached_end_time": reached, "last_time": time,
            "target_time": end_time, "tolerance": 1e-5, "worst": worst,
            "first_failure": first_failure, "tracer": tracer,
            "max_co2_l1_defect_over_supply": max_defect}
