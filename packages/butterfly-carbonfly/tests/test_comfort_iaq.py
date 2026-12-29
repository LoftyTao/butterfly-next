"""Unit tests for butterfly_carbonfly.comfort and butterfly_carbonfly.iaq."""
from __future__ import annotations

import math
import pytest

from butterfly.result import ProbeResult
from butterfly_carbonfly.comfort import (
    evaluate_spatial_gagge,
    gagge_two_node,
    gagge_two_node_sleep,
    to_ladybug_data_collection,
)
from butterfly_carbonfly.iaq import (
    CarbonflyIAQResult,
    evaluate_co2_iaq,
    evaluate_probe_result_iaq,
)
from butterfly_carbonfly.physiology import co2_ppm_to_mass_fraction


def test_gagge_two_node_awake_conditions():
    neutral = gagge_two_node(tdb=24.0, tr=24.0, v=0.1, rh=50.0, met=1.2, clo=0.5, position="sitting")
    assert 20.0 < neutral["set"] < 28.0
    assert 36.0 < neutral["t_core"] < 37.5
    assert 31.0 < neutral["t_skin"] < 35.5
    assert -1.0 < neutral["pmv_gagge"] < 1.0

    hot = gagge_two_node(tdb=35.0, tr=35.0, v=0.1, rh=60.0, met=1.2, clo=0.5, position="standing")
    cold = gagge_two_node(tdb=12.0, tr=12.0, v=0.5, rh=50.0, met=1.2, clo=0.5, position="sitting")
    assert hot["set"] > neutral["set"] > cold["set"]
    assert hot["pmv_gagge"] > neutral["pmv_gagge"] > cold["pmv_gagge"]


def test_gagge_two_node_sleep_meters_and_cm():
    s_m = gagge_two_node_sleep(
        tdb=23.0, tr=23.0, v=0.1, rh=50.0, thickness_quilt=1.76, height=1.7, weight=65.0
    )
    s_cm = gagge_two_node_sleep(
        tdb=23.0, tr=23.0, v=0.1, rh=50.0, thickness_quilt=1.76, height=170.0, weight=65.0
    )
    assert s_m == s_cm
    assert 15.0 < s_m["set"] < 35.0
    assert 35.0 < s_m["t_core"] < 38.0
    assert 30.0 < s_m["t_skin"] < 36.0


def test_evaluate_spatial_gagge_nan_preservation_and_ladybug_export():
    pr = ProbeResult(
        identifier="room_probes",
        points=[(1.0, 1.0, 1.1), (2.0, 1.0, 1.1), (99.0, 99.0, 99.0), (3.0, 1.0, 1.1)],
        fields={
            "T": [297.15, 301.15, float("nan"), None],
            "U": [(0.1, 0.0, 0.0), (0.2, 0.0, 0.0), (float("nan"), float("nan"), float("nan")), (0.1, 0.0, 0.0)],
        },
    )
    awake = evaluate_spatial_gagge(pr, rh=50.0, met=1.2, clo=0.5, position="sitting")
    assert awake["type"] == "GaggeComfortResult"
    assert awake["mode"] == "awake"
    assert awake["n_valid"] == 2
    assert awake["n_missing"] == 2
    assert len(awake["set_c"]) == 4
    assert awake["set_c"][0] is not None and awake["set_c"][1] is not None
    assert awake["set_c"][2] is None and awake["set_c"][3] is None
    assert awake["set_c"][1] > awake["set_c"][0]
    assert awake["summary"]["mean_set_c"] == pytest.approx(
        0.5 * (awake["set_c"][0] + awake["set_c"][1]), abs=1e-3
    )

    sleep = evaluate_spatial_gagge(pr, rh=50.0, position="sleeping", quilt_thickness_cm=2.0)
    assert sleep["mode"] == "sleep"
    assert sleep["n_valid"] == 2
    assert sleep["set_c"][2] is None and sleep["set_c"][3] is None

    dc = to_ladybug_data_collection(awake["set_c"], "Standard Effective Temperature", "C")
    assert len(dc.values) == 4
    assert math.isnan(dc.values[2])
    assert dc.header.unit == "C"


@pytest.mark.parametrize(
    "standard,values,outdoor,expected_codes",
    [
        ("EN", [800.0, 950.0, 1200.0, 1750.0, 2000.0], 400.0, [1, 1, 2, 3, 4]),
        ("LEHB", [800.0, 1000.0, 1001.0], 400.0, [1, 1, 2]),
        ("SS", [1000.0, 1100.0, 1101.0], 400.0, [1, 1, 2]),
        ("HK", [800.0, 900.0, 1000.0, 1001.0], 400.0, [1, 2, 2, 3]),
        ("UBA", [999.0, 1000.0, 2000.0, 2001.0], 400.0, [1, 2, 2, 3]),
        ("DOSH", [950.0, 1000.0, 1200.0], 400.0, [1, 1, 2]),
        ("NBR", [1050.0, 1100.0, 1150.0], 400.0, [1, 1, 2]),
    ],
)
def test_iaq_all_seven_standards(standard, values, outdoor, expected_codes):
    res = evaluate_co2_iaq(values, standard=standard, outdoor_co2_ppm=outdoor)
    assert res.standard == standard
    assert res.category_codes == expected_codes
    assert res.n_valid == len(values)
    assert res.n_missing == 0
    assert sum(res.category_fractions.values()) == pytest.approx(100.0, abs=1e-2)
    # Roundtrip serialization
    restored = CarbonflyIAQResult.from_dict(res.to_dict())
    assert restored == res


def test_iaq_nan_alignment_and_probe_result_conversion():
    y_vals = [
        co2_ppm_to_mass_fraction(500.0),
        float("nan"),
        co2_ppm_to_mass_fraction(1500.0),
        None,
    ]
    pr = ProbeResult(
        identifier="co2_grid",
        points=[(0, 0, 1), (1, 0, 1), (2, 0, 1), (3, 0, 1)],
        fields={"CO2": y_vals},
    )
    iaq = evaluate_probe_result_iaq(
        pr, standard="EN", outdoor_co2_ppm=400.0, field="CO2", mass_fraction_input=True
    )
    assert iaq.n_valid == 2
    assert iaq.n_missing == 2
    assert iaq.category_codes == [1, None, 3, None]
    assert iaq.category_labels == ["Category I", None, "Category III", None]
    assert iaq.co2_ppm_values[0] == pytest.approx(500.0, rel=1e-5)
    assert iaq.co2_ppm_values[1] is None
    assert iaq.co2_ppm_values[2] == pytest.approx(1500.0, rel=1e-5)
    assert iaq.co2_ppm_values[3] is None
    assert iaq.mean_ppm == pytest.approx(1000.0, rel=1e-5)
