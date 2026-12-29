"""Unit tests for wind-rose case generation, EPW binning, Lawson/NEN8100, and spatial UTCI."""
from __future__ import annotations

import math
from pathlib import Path
import pytest
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from butterfly.boundarycondition import WallBC
from butterfly.model import Model
from butterfly.result import ProbeResult, WindComfortResult
from butterfly.surface import BoundarySurface
from butterfly_openfoam.foamfile import FoamFile

from butterfly_umcf.properties import WindRoseSettings
from butterfly_umcf.windrose import (
    adjust_met_wind_speed,
    bin_epw_wind_rose,
    bin_wind_data,
    compute_spatial_utci,
    compute_wind_comfort,
    generate_wind_rose_cases,
    humidity_ratio_to_rh,
    rh_to_humidity_ratio,
    scale_wind_to_10m,
    universal_thermal_climate_index,
    utci_thermal_stress_category,
    wind_direction_to_flow_vector,
)


def _simple_building_model() -> Model:
    bldg = BoundarySurface(
        "building_roof",
        Face3D([Point3D(-5, -5, 10), Point3D(5, -5, 10), Point3D(5, 5, 10), Point3D(-5, 5, 10)]),
        WallBC(),
        surface_type="Roof",
    )
    return Model("urban_block", surfaces=[bldg], study_type="umcf")


def test_wind_direction_vectors_and_scaling():
    # 0 deg = wind from North -> flows South (0, -1, 0)
    v_n = wind_direction_to_flow_vector(0.0)
    assert v_n.x == pytest.approx(0.0, abs=1e-9)
    assert v_n.y == pytest.approx(-1.0, abs=1e-9)

    # 90 deg = wind from East -> flows West (-1, 0, 0)
    v_e = wind_direction_to_flow_vector(90.0)
    assert v_e.x == pytest.approx(-1.0, abs=1e-9)
    assert v_e.y == pytest.approx(0.0, abs=1e-9)

    # 270 deg = wind from West -> flows East (+1, 0, 0)
    v_w = wind_direction_to_flow_vector(270.0)
    assert v_w.x == pytest.approx(1.0, abs=1e-9)
    assert v_w.y == pytest.approx(0.0, abs=1e-9)

    assert adjust_met_wind_speed(5.0, z_target=10.0, z0_target=0.03) == pytest.approx(5.0)
    # Higher terrain roughness slows 10m wind relative to open flat met station
    assert adjust_met_wind_speed(5.0, z_target=10.0, z0_target=0.5) < 5.0
    # 10m wind > 1.1m pedestrian wind
    assert scale_wind_to_10m(2.0, z_ped=1.1, z0=0.1) > 2.0


def test_generate_wind_rose_cylindrical_zero_remesh_and_per_direction(tmp_path: Path):
    model = _simple_building_model()

    # 1. Cylindrical zero-remesh (4 directions for fast test)
    settings_cyl = WindRoseSettings.from_n_directions(4, use_cylindrical_domain=True)
    plan_cyl = generate_wind_rose_cases(
        model, tmp_path / "rose_cyl", settings=settings_cyl, domain_radius=80.0, domain_height=40.0
    )
    assert plan_cyl.mode == "cylindrical_zero_remesh"
    assert len(plan_cyl.case_dirs) == 4
    assert plan_cyl.manifest_path and plan_cyl.manifest_path.is_file()

    # Only first direction writes blockMeshDict (zero-remesh!)
    assert (plan_cyl.case_dirs[0.0] / "system" / "blockMeshDict").is_file()
    assert not (plan_cyl.case_dirs[90.0] / "system" / "blockMeshDict").exists()

    # Inlet/outlet sector assignment rotates between 0 deg and 180 deg!
    assert set(plan_cyl.inlet_patches_by_dir[0.0]) != set(plan_cyl.inlet_patches_by_dir[180.0])
    assert set(plan_cyl.inlet_patches_by_dir[0.0]) == set(plan_cyl.outlet_patches_by_dir[180.0])

    u0 = FoamFile.from_file(plan_cyl.case_dirs[0.0] / "0" / "U")
    first_inlet = plan_cyl.inlet_patches_by_dir[0.0][0]
    first_outlet = plan_cyl.outlet_patches_by_dir[0.0][0]
    assert u0.data["boundaryField"][first_inlet]["type"] == "atmBoundaryLayerInletVelocity"
    assert u0.data["boundaryField"][first_outlet]["type"] == "inletOutlet"

    # 2. Per-direction rotated tunnels
    settings_rot = WindRoseSettings.from_n_directions(4, use_cylindrical_domain=False)
    plan_rot = generate_wind_rose_cases(model, tmp_path / "rose_rot", settings=settings_rot)
    assert plan_rot.mode == "per_direction_tunnel"
    for deg in settings_rot.directions_deg:
        assert (plan_rot.case_dirs[deg] / "system" / "blockMeshDict").is_file()
        assert (plan_rot.case_dirs[deg] / "0" / "w").is_file()


def _write_synthetic_epw(path: Path) -> Path:
    """Write a minimal valid 8760-hour EPW file readable by ``ladybug.epw.EPW``."""
    header = [
        "LOCATION,TestCity,TS,USA,TMY3,999999,40.00,-74.00,-5.0,10.0",
        "DESIGN CONDITIONS,0",
        "TYPICAL/EXTREME PERIODS,0",
        "GROUND TEMPERATURES,0",
        "HOLIDAYS/DAYLIGHT SAVINGS,No,0,0,0",
        "COMMENTS 1,Synthetic EPW for butterfly-umcf tests",
        "COMMENTS 2,Generated",
        "DATA PERIODS,1,1,Data,Sunday,1/1,12/31",
    ]
    rows = []
    days_per_month = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    hour_idx = 0
    for m_idx, ndays in enumerate(days_per_month, start=1):
        for day in range(1, ndays + 1):
            for hr in range(1, 25):
                # Dominant West (270 deg) winds at 6 m/s, occasional North (0 deg) at 2 m/s
                wdir = 270 if (hour_idx % 4 != 0) else 0
                wspd = 6.0 if wdir == 270 else 2.0
                # Standard 35-column EPW data line
                cols = [
                    "2026", str(m_idx), str(day), str(hr), "0", "?",
                    "22.0", "12.0", "50", "101325",
                    "0", "0", "300", "500", "400", "100",
                    "0", "0", "0", "0",
                    str(wdir), f"{wspd:.1f}",
                    "5", "5", "10", "77777", "9", "999999999",
                    "0", "0.1", "0", "88", "0", "0", "0",
                ]
                rows.append(",".join(cols))
                hour_idx += 1
    path.write_text("\n".join(header + rows) + "\n", encoding="utf-8")
    return path


def test_epw_binning_and_lawson_nen8100_wind_comfort(tmp_path: Path):
    epw_path = _write_synthetic_epw(tmp_path / "test_site.epw")
    binned = bin_epw_wind_rose(epw_path, directions_deg=[0.0, 90.0, 180.0, 270.0])
    assert binned.total_hours == 8760
    assert binned.counts[3] == 6570  # 75% West (270 deg)
    assert binned.counts[0] == 2190  # 25% North (0 deg)
    assert binned.frequencies[3] == pytest.approx(0.75)

    # 3 pedestrian probe points: sheltered (gamma=0.3), breezy (gamma=1.1), windy corner (gamma=2.0)
    pts = [Point3D(0, 0, 1.5), Point3D(5, 0, 1.5), Point3D(10, 0, 1.5)]
    probe_by_dir = {}
    for ang in (0.0, 90.0, 180.0, 270.0):
        probe_by_dir[ang] = ProbeResult(
            f"dir_{int(ang)}",
            points=pts,
            fields={"U": [(1.5, 0.0, 0.0), (5.5, 0.0, 0.0), (10.0, 0.0, 0.0)]},
        )

    wc_lawson = compute_wind_comfort(
        "site_lawson",
        probe_by_dir,
        reference_velocity=5.0,
        epw_or_path=epw_path,
        standard="lawson_lddc",
    )
    assert isinstance(wc_lawson, WindComfortResult)
    assert wc_lawson.standard == "lawson_lddc"
    assert wc_lawson.categories == ["Sitting", "Strolling", "Uncomfortable"]

    wc_nen = compute_wind_comfort(
        "site_nen",
        probe_by_dir,
        reference_velocity=5.0,
        epw_or_path=epw_path,
        standard="nen_8100",
    )
    assert wc_nen.standard == "nen8100"
    assert wc_nen.categories[0] == "A"
    assert wc_nen.categories[2] == "E"


def test_psychrometrics_and_spatial_utci():
    # Round-trip humidity ratio <-> RH% at 25 C (298.15 K)
    w_50 = rh_to_humidity_ratio(50.0, 298.15)
    assert 0.009 < w_50 < 0.011
    assert humidity_ratio_to_rh(w_50, 298.15) == pytest.approx(50.0, abs=0.05)

    # Benchmark UTCI (Bröde 2009): Ta=20 C, MRT=20 C, v10m=0.5 m/s, RH=50% -> ~20.0 C (No thermal stress)
    u_neutral = universal_thermal_climate_index(20.0, 20.0, 0.5, 50.0)
    assert 19.0 < u_neutral < 21.0
    assert utci_thermal_stress_category(u_neutral) == "No thermal stress"

    # Hot sunny outdoor condition -> Strong/Very strong heat stress
    u_hot = universal_thermal_climate_index(32.0, 55.0, 1.0, 60.0)
    assert u_hot > 38.0
    assert "heat stress" in utci_thermal_stress_category(u_hot).lower()

    # Spatial UTCI with out-of-domain NaN preservation
    pts = [Point3D(1, 1, 1.5), Point3D(2, 2, 1.5), Point3D(999, 999, 1.5)]
    pr = ProbeResult(
        "ped_umcf",
        points=pts,
        fields={
            "U": [(1.0, 0.0, 0.0), (4.0, 0.0, 0.0), (float("nan"), float("nan"), float("nan"))],
            "T": [303.15, 293.15, float("nan")],  # 30 C, 20 C, NaN
            "w": [rh_to_humidity_ratio(60.0, 303.15), rh_to_humidity_ratio(50.0, 293.15), float("nan")],
        },
    )
    utci_res = compute_spatial_utci(pr, mrt_c=[50.0, 20.0, 20.0])
    assert utci_res.utci_c[0] > utci_res.utci_c[1]
    assert math.isnan(utci_res.utci_c[2])
    assert utci_res.categories[2] == "Unknown"
    d = utci_res.to_dict()
    assert d["utci_c"][2] is None  # JSON-safe None for NaN


def test_missing_weather_hours_and_directional_grid_alignment():
    binned = bin_wind_data([1.0, 999.0, 2.0, 0], [360, 180, 999, 180],
                           directions_deg=[0, 180])
    assert binned.hourly_directions == [0, None, None, 180]
    assert binned.hourly_speeds == [1, None, None, 0]
    assert binned.frequencies == [0.5, 0.0]
    a = ProbeResult("a", [(0, 0, 1.5)], {"U": [[1, 0, 0]]})
    b = ProbeResult("b", [(1, 0, 1.5)], {"U": [[1, 0, 0]]})
    with pytest.raises(ValueError, match="coordinates"):
        compute_wind_comfort("test", {0: a, 180: b}, hourly_speeds=[5], hourly_directions=[0])
    with pytest.raises(ValueError, match="Duplicate"):
        compute_wind_comfort("test", {0: a, 360: a}, hourly_speeds=[5], hourly_directions=[0])
