"""Unit tests for butterfly_carbonfly.physiology and butterfly_carbonfly.manikin."""
from __future__ import annotations

import math
import pytest

import butterfly_carbonfly
from butterfly.boundarycondition import HumanRespirationBC, WallBC
from butterfly_carbonfly.manikin import ACTIVITY_MOUTH_AREA_M2, create_lod0_manikin
from butterfly_carbonfly.physiology import (
    air_exchange_rate_maas1995,
    bsa_du_bois,
    co2_generation_rate,
    co2_mass_fraction_to_ppm,
    co2_ppm_to_mass_fraction,
    co2_ppm_to_volume_fraction,
    co2_volume_fraction_to_ppm,
    wind_pressure_en1991,
)
from butterfly_carbonfly.properties import ManikinSpec


def test_bsa_du_bois_reference():
    bsa = bsa_du_bois(175.0, 70.0)
    assert math.isclose(bsa, 0.007184 * (175.0 ** 0.725) * (70.0 ** 0.425), rel_tol=1e-9)
    assert 1.80 < bsa < 1.90
    assert bsa_du_bois(0.0, 70.0) == 0.0
    with pytest.raises(ValueError):
        bsa_du_bois(-170.0, 70.0)


def test_co2_generation_rate_persily_table():
    res_m = co2_generation_rate(age=25, met=1.2, gender="male", breathing_flow_rate_l_min=7.2)
    assert res_m["mass_kg"] == pytest.approx(84.9)
    assert res_m["bmr_mj_day"] == pytest.approx(8.24)
    assert res_m["co2_l_s"] == pytest.approx(0.0048)
    assert res_m["exhale_co2_vol_fraction"] == pytest.approx(0.0048 / (7.2 / 60.0))
    assert res_m["exhale_co2_ppm"] == pytest.approx(40000.0)

    res_f = co2_generation_rate(age=25, met=1.2, gender="female", breathing_flow_rate_l_min=7.2)
    assert res_f["co2_l_s"] == pytest.approx(0.0038)

    res_avg = co2_generation_rate(age=25, met=1.2, gender=None, breathing_flow_rate_l_min=7.2)
    assert res_avg["co2_l_s"] == pytest.approx(0.5 * (0.0048 + 0.0038))

    with pytest.raises(ValueError):
        co2_generation_rate(age=120, met=1.2)
    with pytest.raises(ValueError):
        co2_generation_rate(age=30, met=1.5)


def test_air_exchange_rate_maas1995():
    q = air_exchange_rate_maas1995(
        window_area_eff_m2=1.0,
        wind_speed_m_s=2.0,
        window_height_m=1.2,
        delta_temp_k=10.0,
    )
    expected = 1800.0 * math.sqrt(0.0056 * 4.0 + 0.0037 * 1.2 * 10.0 + 0.012)
    assert q == pytest.approx(expected, rel=1e-9)
    # Negative delta_T that makes radicand negative clamps cleanly to 0
    assert air_exchange_rate_maas1995(1.0, 0.0, 2.0, -50.0) == 0.0


def test_wind_pressure_en1991_zones_and_terrain():
    # Windward face D (positive pressure)
    res_d = wind_pressure_en1991(
        terrain_category=2,
        height_m=10.0,
        wind_speed_vb0_m_s=22.5,
        zone="D",
        h_to_d=1.0,
        window_area_m2=10.0,
    )
    assert res_d["cpe"] == pytest.approx(0.8)
    assert res_d["we_pa"] > 0.0
    assert res_d["qp"] > 0.0
    assert res_d["vb"] == pytest.approx(22.5)
    assert res_d["kr"] == pytest.approx(0.19)

    # Leeward face E (negative suction) with Roman numeral terrain
    res_e = wind_pressure_en1991(
        terrain_category="IV",
        height_m=8.0,  # <= zmin=10.0 so z_eff clamps to 10.0
        wind_speed_vb0_m_s=20.0,
        zone="E",
        h_to_d=1.0,
        window_area_m2=2.0,
    )
    assert res_e["cpe"] == pytest.approx(-0.5)
    assert res_e["we_pa"] < 0.0

    # Log interpolation between A=1 m2 and A=10 m2 for Zone A
    res_a1 = wind_pressure_en1991(3, 10.0, 20.0, "A", 1.0, window_area_m2=1.0)
    res_a10 = wind_pressure_en1991(3, 10.0, 20.0, "A", 1.0, window_area_m2=10.0)
    res_a_mid = wind_pressure_en1991(3, 10.0, 20.0, "A", 1.0, window_area_m2=math.sqrt(10.0))
    assert res_a1["cpe"] == pytest.approx(-1.4)
    assert res_a10["cpe"] == pytest.approx(-1.2)
    assert res_a_mid["cpe"] == pytest.approx(-1.3, rel=1e-6)


def test_co2_ppm_mass_and_volume_fraction_roundtrip():
    for ppm in (0.0, 400.0, 1000.0, 38000.0, 100000.0):
        y = co2_ppm_to_mass_fraction(ppm)
        assert co2_mass_fraction_to_ppm(y) == pytest.approx(ppm, rel=1e-9, abs=1e-9)
        x = co2_ppm_to_volume_fraction(ppm)
        assert co2_volume_fraction_to_ppm(x) == pytest.approx(ppm, rel=1e-9, abs=1e-9)
    # 400 ppm CO2 is heavier than air (~44.01/28.9647 * 4e-4 ~= 6.077e-4)
    assert co2_ppm_to_mass_fraction(400.0) == pytest.approx(6.077e-4, rel=1e-3)


def test_create_lod0_manikin_geometry_and_bcs():
    spec = ManikinSpec(
        identifier="occ_1",
        base_point=(2.0, 1.5, 0.0),
        width=0.4,
        height=1.7,
        stv_height=0.17,
        activity="light",
        breathing_flow_rate_l_min=7.2,
        mouth_scaling=4.0,
        angle_deg=90.0,
        body_temperature_k=307.15,
        exhale_temperature_k=309.15,
        exhale_co2_ppm=38000.0,
    )
    res = create_lod0_manikin(spec)
    assert len(res.body_surfaces) == 9
    assert len(res.surfaces) == 10

    # Watertight total exterior surface area: 2*(W*D + W*H + D*H) where D = 0.5*W = 0.2
    expected_box_area = 2.0 * (0.4 * 0.2 + 0.4 * 1.7 + 0.2 * 1.7)
    assert res.body_surface_area_m2 + res.mouth_area_m2 == pytest.approx(
        expected_box_area, rel=1e-6
    )

    # Scaled mouth area & mass-conserving breathing velocity
    assert res.mouth_area_m2 == pytest.approx(
        ACTIVITY_MOUTH_AREA_M2["light"] * 4.0, rel=1e-4
    )
    assert res.breathing_velocity_m_s == pytest.approx(
        (7.2 / 60000.0) / res.mouth_area_m2, rel=1e-6
    )

    # Mouth center Z == base_z + height - stv_height
    assert res.mouth_surface.center.z == pytest.approx(1.7 - 0.17, abs=1e-6)
    # Rotated +90 deg around Z: local front (0, +1, 0) -> world (-1, 0, 0)
    assert isinstance(res.mouth_surface.boundary_condition, HumanRespirationBC)
    assert res.mouth_surface.boundary_condition.direction.x == pytest.approx(-1.0, abs=1e-6)
    assert res.mouth_surface.boundary_condition.direction.y == pytest.approx(0.0, abs=1e-6)
    assert res.mouth_surface.properties.carbonfly.role == "mouth"

    for bs in res.body_surfaces:
        assert isinstance(bs.boundary_condition, WallBC)
        assert bs.boundary_condition.temperature_k == pytest.approx(307.15)
        assert bs.properties.carbonfly.role == "body"
        assert bs.refinement_level == (2, 3)
        # Clean STL export
        assert "endsolid" in bs.to_stl_string()
    assert res.mouth_surface.refinement_level == (4, 5)


def test_create_lod0_manikin_custom_refinement_levels():
    res = create_lod0_manikin(
        identifier="occ_ref",
        body_refinement=(1, 2),
        mouth_refinement=(3, 4),
    )
    assert all(bs.refinement_level == (1, 2) for bs in res.body_surfaces)
    assert res.mouth_surface.refinement_level == (3, 4)
