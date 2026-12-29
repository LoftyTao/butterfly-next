"""Targeted tests for Carbonfly CO2 unit handling across SDK, writer postprocess, and CLI."""
from __future__ import annotations

import json
from pathlib import Path
import warnings

from click.testing import CliRunner
import pytest

from butterfly.result import ProbeResult
from butterfly_carbonfly.cli import carbonfly as carbonfly_cli
from butterfly_carbonfly.iaq import (
    CO2_UNITS,
    CarbonflyIAQResult,
    convert_co2_values_to_ppm,
    evaluate_co2_iaq,
    evaluate_probe_result_iaq,
    normalize_co2_unit,
)
from butterfly_carbonfly.physiology import co2_ppm_to_mass_fraction
import butterfly_carbonfly.writer as writer_mod


def test_normalize_co2_unit_defaults_legacy_and_explicit():
    assert CO2_UNITS == ("mass_fraction", "volume_fraction", "ppm")
    assert normalize_co2_unit() == "mass_fraction"
    assert normalize_co2_unit(None, mass_fraction_input=True) == "mass_fraction"
    assert normalize_co2_unit(None, mass_fraction_input=False) == "ppm"
    assert normalize_co2_unit("mass_fraction", mass_fraction_input=False) == "mass_fraction"
    assert normalize_co2_unit("VOLUME_FRACTION", mass_fraction_input=True) == "volume_fraction"
    assert normalize_co2_unit(" ppm ", mass_fraction_input=True) == "ppm"

    for bad in ("", "   ", "mol", 123):
        with pytest.raises(ValueError, match="Unsupported co2_unit"):
            normalize_co2_unit(bad)  # type: ignore[arg-type]


def test_distinguish_volume_fraction_0004_vs_400_ppm_and_mass_fraction():
    pr_frac = ProbeResult(
        identifier="vol_vs_ppm",
        points=[(0, 0, 1), (1, 0, 1)],
        fields={"CO2": [0.0004, 0.0012]},
    )

    res_vol = evaluate_probe_result_iaq(pr_frac, standard="EN", co2_unit="volume_fraction")
    assert res_vol.warnings == []
    assert res_vol.co2_ppm_values == pytest.approx([400.0, 1200.0], rel=1e-9)
    assert res_vol.category_codes == [1, 2]

    # Legacy mass_fraction_input=False preserves ppm semantics (0.0004 stays 0.0004 ppm)
    res_legacy_ppm = evaluate_probe_result_iaq(pr_frac, standard="EN", mass_fraction_input=False)
    assert res_legacy_ppm.warnings == []
    assert res_legacy_ppm.co2_ppm_values == pytest.approx([0.0004, 0.0012], rel=1e-9)

    res_explicit_ppm = evaluate_probe_result_iaq(
        ProbeResult(
            identifier="ppm_grid",
            points=[(0, 0, 1), (1, 0, 1)],
            fields={"CO2": [400.0, 1200.0]},
        ),
        standard="EN",
        co2_unit="ppm",
    )
    assert res_explicit_ppm.warnings == []
    assert res_explicit_ppm.co2_ppm_values == pytest.approx([400.0, 1200.0], rel=1e-9)
    assert res_explicit_ppm.category_codes == [1, 2]

    # Mass fraction conversion differs from volume fraction by molar mass ratio (~1.5194x)
    res_mass = evaluate_probe_result_iaq(pr_frac, standard="EN", co2_unit="mass_fraction")
    assert res_mass.warnings == []
    assert res_mass.co2_ppm_values[0] == pytest.approx(263.29, rel=1e-3)
    assert res_mass.co2_ppm_values[0] != pytest.approx(400.0, rel=1e-2)


@pytest.mark.parametrize("unit", ["mass_fraction", "volume_fraction"])
def test_fraction_units_do_not_silently_clamp_inf_or_out_of_range(unit: str):
    valid_val = co2_ppm_to_mass_fraction(500.0) if unit == "mass_fraction" else 0.0005
    valid_hi = co2_ppm_to_mass_fraction(1500.0) if unit == "mass_fraction" else 0.0015
    pr = ProbeResult(
        identifier=f"mixed_{unit}",
        points=[(i, 0, 1) for i in range(7)],
        fields={
            "CO2": [
                valid_val,
                None,
                float("nan"),
                float("inf"),
                float("-inf"),
                400.0,  # ppm accidentally fed into fraction mode -> MUST NOT clamp to 1e6 ppm
                -0.01,  # negative -> MUST NOT clamp to 0 ppm
            ]
        },
    )
    # Also test a valid point at the tail to prove indices are never shifted or lost
    pr_tail = ProbeResult(
        identifier=f"tail_{unit}",
        points=[(i, 0, 1) for i in range(8)],
        fields={"CO2": pr.fields["CO2"] + [valid_hi]},
    )

    with pytest.warns(UserWarning) as rec:
        res = evaluate_probe_result_iaq(pr_tail, standard="EN", co2_unit=unit)

    assert len(res.co2_ppm_values) == 8
    assert res.co2_ppm_values[0] == pytest.approx(500.0, rel=1e-5)
    assert res.co2_ppm_values[1:7] == [None, None, None, None, None, None]
    assert res.co2_ppm_values[7] == pytest.approx(1500.0, rel=1e-5)
    assert res.category_codes == [1, None, None, None, None, None, None, 3]
    assert res.n_valid == 2
    assert res.n_missing == 6
    assert len(res.warnings) == 2
    assert any("non-finite" in w for w in res.warnings)
    assert any("out of valid range [0, 1]" in w and "co2_unit='ppm'" in w for w in res.warnings)
    assert len(rec) == 2

    # Round-trip preserves warnings
    restored = CarbonflyIAQResult.from_dict(res.to_dict())
    assert restored == res
    assert restored.warnings == res.warnings


def test_ppm_unit_rejects_negative_over_1e6_and_inf_without_losing_valid_points():
    pr = ProbeResult(
        identifier="ppm_edge",
        points=[(i, 0, 1) for i in range(6)],
        fields={"CO2": [400.0, -5.0, 1_200_000.0, float("inf"), None, 1000.0]},
    )
    with pytest.warns(UserWarning) as rec:
        res = evaluate_probe_result_iaq(pr, standard="EN", co2_unit="ppm")

    assert len(res.co2_ppm_values) == 6
    assert res.co2_ppm_values == [400.0, None, None, None, None, 1000.0]
    assert res.category_codes == [1, None, None, None, None, 2]
    assert res.n_valid == 2
    assert res.n_missing == 4
    assert len(res.warnings) == 2
    assert len(rec) == 2

    # Direct evaluate_co2_iaq also warns on non-finite and out-of-range ppm
    with pytest.warns(UserWarning):
        direct = evaluate_co2_iaq([400.0, -1.0, float("-inf"), 800.0], standard="EN")
    assert direct.co2_ppm_values == [400.0, None, None, 800.0]
    assert direct.n_valid == 2
    assert len(direct.warnings) == 2


def test_postprocess_carbonfly_case_co2_units_and_warnings(monkeypatch, tmp_path: Path):
    fake_probe = ProbeResult(
        identifier="cf_post",
        points=[(0, 0, 1), (1, 0, 1), (2, 0, 1), (3, 0, 1)],
        fields={"CO2": [0.0004, 400.0, float("inf"), None]},
    )

    monkeypatch.setattr(writer_mod, "run_probe_cloud", lambda *args, **kwargs: fake_probe)

    # 1. Explicit volume_fraction: 0.0004 -> 400 ppm; 400.0 and inf -> None with warnings
    with pytest.warns(UserWarning):
        out_vf = writer_mod.postprocess_carbonfly_case(
            tmp_path,
            [(0, 0, 1), (1, 0, 1), (2, 0, 1), (3, 0, 1)],
            co2_unit="volume_fraction",
        )
    assert out_vf["co2_unit"] == "volume_fraction"
    assert out_vf["co2_ppm"] == [pytest.approx(400.0), None, None, None]
    assert out_vf["iaq"].n_valid == 1
    assert out_vf["iaq"].n_missing == 3
    assert len(out_vf["warnings"]) == 2

    # 2. Legacy mass_fraction_to_ppm=False keeps ppm semantics (without silently keeping inf)
    with pytest.warns(UserWarning):
        out_ppm = writer_mod.postprocess_carbonfly_case(
            tmp_path,
            [(0, 0, 1), (1, 0, 1), (2, 0, 1), (3, 0, 1)],
            mass_fraction_to_ppm=False,
            iaq_standard=None,
        )
    assert out_ppm["co2_unit"] == "ppm"
    assert out_ppm["iaq"] is None
    assert out_ppm["co2_ppm"] == [pytest.approx(0.0004), pytest.approx(400.0), None, None]
    assert len(out_ppm["warnings"]) == 1

    # 3. Invalid co2_unit fails fast
    with pytest.raises(ValueError, match="Unsupported co2_unit"):
        writer_mod.postprocess_carbonfly_case(
            tmp_path,
            [(0, 0, 1)],
            co2_unit="bad_unit",
        )


def test_cli_evaluate_probe_and_postprocess_co2_units(monkeypatch, tmp_path: Path):
    runner = CliRunner()

    pr = ProbeResult(
        identifier="cli_units",
        points=[(0, 0, 1), (1, 0, 1), (2, 0, 1), (3, 0, 1)],
        fields={
            "CO2": [0.0004, 0.001, 400.0, float("inf")],
            "T": [296.15, 296.15, 296.15, 296.15],
        },
    )
    probe_json = tmp_path / "probe.json"
    # Legacy files may contain Infinity. New SDK exports correctly map it to null.
    legacy_payload = pr.to_dict()
    assert legacy_payload["fields"]["CO2"][-1] is None
    legacy_payload["fields"]["CO2"][-1] = float("inf")
    probe_json.write_text(json.dumps(legacy_payload), encoding="utf-8")

    # 1. evaluate-probe --co2-unit volume_fraction: pure JSON output + structured warnings
    r_vf = runner.invoke(
        carbonfly_cli,
        ["evaluate-probe", str(probe_json), "--co2-unit", "volume_fraction"],
    )
    assert r_vf.exit_code == 0, r_vf.output
    data_vf = json.loads(r_vf.output)
    assert data_vf["co2_unit"] == "volume_fraction"
    assert data_vf["iaq"]["co2_ppm_values"] == [400.0, 1000.0, None, None]
    assert data_vf["iaq"]["category_codes"] == [1, 2, None, None]
    assert len(data_vf["iaq"]["warnings"]) == 2

    # 2. evaluate-probe --co2-unit ppm: distinguishes 0.0004 ppm vs 400 ppm, warns on inf
    r_ppm = runner.invoke(
        carbonfly_cli,
        ["evaluate-probe", str(probe_json), "--co2-unit", "ppm"],
    )
    assert r_ppm.exit_code == 0, r_ppm.output
    data_ppm = json.loads(r_ppm.output)
    assert data_ppm["co2_unit"] == "ppm"
    assert data_ppm["iaq"]["co2_ppm_values"] == [0.0004, 0.001, 400.0, None]
    assert len(data_ppm["iaq"]["warnings"]) == 1

    # 3. evaluate-probe legacy --volume-fraction preserves ppm semantics for backward compat
    pr_legacy = ProbeResult(
        identifier="legacy_cli",
        points=[(0, 0, 1)],
        fields={"CO2": [850.0]},
    )
    legacy_json = tmp_path / "legacy.json"
    legacy_json.write_text(json.dumps(pr_legacy.to_dict()), encoding="utf-8")
    r_leg = runner.invoke(
        carbonfly_cli,
        ["evaluate-probe", str(legacy_json), "--volume-fraction"],
    )
    assert r_leg.exit_code == 0, r_leg.output
    data_leg = json.loads(r_leg.output)
    assert data_leg["co2_unit"] == "ppm"
    assert data_leg["iaq"]["co2_ppm_values"] == [850.0]

    # 4. --co2-unit overrides legacy --volume-fraction
    r_override = runner.invoke(
        carbonfly_cli,
        [
            "evaluate-probe",
            str(probe_json),
            "--volume-fraction",
            "--co2-unit",
            "volume_fraction",
        ],
    )
    assert r_override.exit_code == 0, r_override.output
    data_ov = json.loads(r_override.output)
    assert data_ov["co2_unit"] == "volume_fraction"
    assert data_ov["iaq"]["co2_ppm_values"][:2] == [400.0, 1000.0]

    # 5. postprocess CLI supports --co2-unit volume_fraction and preserves pure JSON output
    monkeypatch.setattr(writer_mod, "run_probe_cloud", lambda *args, **kwargs: pr)
    r_pp = runner.invoke(
        carbonfly_cli,
        [
            "postprocess",
            str(tmp_path),
            "--points-json",
            json.dumps([[0, 0, 1], [1, 0, 1], [2, 0, 1], [3, 0, 1]]),
            "--co2-unit",
            "volume_fraction",
        ],
    )
    assert r_pp.exit_code == 0, r_pp.output
    data_pp = json.loads(r_pp.output)
    assert data_pp["co2_unit"] == "volume_fraction"
    assert data_pp["co2_ppm"] == [400.0, 1000.0, None, None]
    assert len(data_pp["warnings"]) == 2


def test_convert_co2_values_warn_false_returns_messages_silently():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        ppm, msgs = convert_co2_values_to_ppm(
            [0.0004, 400.0, float("inf")],
            co2_unit="volume_fraction",
            warn=False,
        )
    assert caught == []
    assert ppm == [400.0, None, None]
    assert len(msgs) == 2
