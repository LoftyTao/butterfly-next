"""Live WSL2 OpenFOAM Foundation v13 integration tests for butterfly-carbonfly.

Executes real ``blockMesh``, ``foamRun -solver multicomponentFluid``, and
``foamPostProcess`` inside WSL2 on indoor CO2 dispersion rooms including:
1. Steady-state Split-AC recirculation (``outletMappedUniformInlet``) + P1 radiation + IAQ/Gagge.
2. Transient sinusoidal human respiration (``flowRateInletVelocity`` sine) + dynamic window.
"""
from __future__ import annotations

import math
from pathlib import Path
import pytest

import butterfly_carbonfly
from butterfly.boundarycondition import (
    HumanRespirationBC,
    OpeningBC,
    RecirculationBC,
    WallBC,
)
from butterfly.mesh import BlockMeshSettings, MeshSettings
from butterfly.model import Model
from butterfly.surface import BoundarySurface
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from butterfly_carbonfly.writer import (
    check_carbonfly_solver,
    postprocess_carbonfly_case,
    run_carbonfly_case,
    write_carbonfly_case,
)


pytestmark = pytest.mark.wsl_live


def _require_multicomponent_solver() -> None:
    status = check_carbonfly_solver()
    if not status["wsl_available"] or not status["multicomponent_available"]:
        pytest.skip(f"OpenFOAM v13 multicomponentFluid unavailable in WSL2: {status}")


def _box_faces(lx: float = 2.0, ly: float = 2.0, lz: float = 2.0) -> dict[str, Face3D]:
    return {
        "xmin": Face3D([Point3D(0, 0, 0), Point3D(0, 0, lz), Point3D(0, ly, lz), Point3D(0, ly, 0)]),
        "xmax": Face3D([Point3D(lx, 0, 0), Point3D(lx, ly, 0), Point3D(lx, ly, lz), Point3D(lx, 0, lz)]),
        "ymin": Face3D([Point3D(0, 0, 0), Point3D(lx, 0, 0), Point3D(lx, 0, lz), Point3D(0, 0, lz)]),
        "ymax": Face3D([Point3D(0, ly, 0), Point3D(0, ly, lz), Point3D(lx, ly, lz), Point3D(lx, ly, 0)]),
        "zmin": Face3D([Point3D(0, 0, 0), Point3D(0, ly, 0), Point3D(lx, ly, 0), Point3D(lx, 0, 0)]),
        "zmax": Face3D([Point3D(0, 0, lz), Point3D(lx, 0, lz), Point3D(lx, ly, lz), Point3D(0, ly, lz)]),
    }


def test_wsl_live_check_solver():
    status = check_carbonfly_solver()
    assert status["wsl_available"] is True
    assert status["multicomponent_available"] is True
    assert "libmulticomponentFluid.so" in status["lib_multicomponent_fluid"]


def test_wsl_live_steady_ventilated_room_with_p1_radiation(tmp_path: Path):
    """Run steady multicomponentFluid with inlet/outlet + warm body wall + P1 radiation."""
    _require_multicomponent_solver()
    from butterfly.boundarycondition import PressureOutletBC, VelocityInletBC

    faces = _box_faces(2.0, 2.0, 2.0)
    inlet = BoundarySurface(
        "fresh_inlet",
        faces["xmin"],
        VelocityInletBC(velocity=(0.5, 0.0, 0.0), temperature_k=294.15, co2_ppm=500.0),
        surface_type="Inlet",
    )
    outlet = BoundarySurface(
        "exhaust_outlet",
        faces["xmax"],
        PressureOutletBC(gauge_pressure=0.0, temperature_k=295.15, co2_ppm=500.0),
        surface_type="Outlet",
    )
    body_wall = BoundarySurface("body_wall", faces["ymin"], WallBC(temperature_k=305.15), surface_type="Wall")
    body_wall.properties.carbonfly.role = "body"
    north = BoundarySurface("north_wall", faces["ymax"], WallBC(temperature_k=295.15), surface_type="Wall")
    floor = BoundarySurface("floor", faces["zmin"], WallBC(temperature_k=295.15), surface_type="Floor")
    ceiling = BoundarySurface("ceiling", faces["zmax"], WallBC(temperature_k=295.15), surface_type="Roof")

    model = Model(
        "steady_vent_room",
        surfaces=[inlet, outlet, body_wall, north, floor, ceiling],
        mesh_settings=MeshSettings(
            backend="blockMesh",
            block_mesh=BlockMeshSettings((0, 0, 0), (2.0, 2.0, 2.0), cell_size=0.5),
        ),
    )
    cf = model.properties.carbonfly
    cf.simulation_mode = "steady"
    cf.ambient_co2_ppm = 500.0
    cf.ambient_temperature_k = 295.15
    cf.turbulence_model = "RNGkEpsilon"
    cf.radiation.enabled = True
    cf.end_time = 200.0
    cf.delta_t = 1.0
    cf.write_interval = 200.0

    case_dir = write_carbonfly_case(model, tmp_path / "steady_vent_case")
    res, _ = run_carbonfly_case(case_dir, run_mesh=True, check=False, timeout=180.0)
    assert res.ok, f"Steady multicomponentFluid failed (rc={res.returncode}):\n{res.stdout[-2000:]}\n{res.stderr[-1000:]}"

    pp = postprocess_carbonfly_case(
        case_dir,
        [(0.5, 1.0, 1.0), (1.0, 1.0, 1.0), (1.5, 1.0, 1.0), (50.0, 50.0, 50.0)],
        fields=("CO2", "T", "U"),
        mass_fraction_to_ppm=True,
        iaq_standard="EN",
        outdoor_co2_ppm=400.0,
        evaluate_comfort=True,
    )
    for idx in (0, 1, 2):
        assert pp["co2_ppm"][idx] is not None and math.isfinite(pp["co2_ppm"][idx])
        assert 400.0 < pp["co2_ppm"][idx] < 650.0
    assert pp["co2_ppm"][3] is None
    assert pp["iaq"].n_valid == 3 and pp["iaq"].n_missing == 1
    assert pp["comfort"]["n_valid"] == 3 and pp["comfort"]["set_c"][3] is None


def test_wsl_live_split_ac_recirculation_and_postprocess(tmp_path: Path):
    """Run transient multicomponentFluid with Split-AC outletMappedUniformInlet + P1 radiation."""
    _require_multicomponent_solver()
    faces = _box_faces(2.0, 2.0, 2.0)

    ac_supply = BoundarySurface(
        "ac_supply",
        faces["xmin"],
        RecirculationBC(
            pair_patch="ac_return",
            role="supply",
            flow_rate_m3_s=2.0,
            area_m2=4.0,
            direction=(1.0, 0.0, 0.0),
            delta_temp_k=-3.0,
            filtration_efficiency=0.0,
        ),
        surface_type="Inlet",
    )
    ac_supply.properties.carbonfly.role = "recirc_supply"
    ac_supply.properties.carbonfly.pair_return_patch = "ac_return"
    ac_supply.properties.carbonfly.supply_temperature_k = 293.15

    ac_return = BoundarySurface(
        "ac_return",
        faces["xmax"],
        RecirculationBC(pair_patch="ac_supply", role="return"),
        surface_type="Outlet",
    )
    ac_return.properties.carbonfly.role = "recirc_return"

    warm_body_wall = BoundarySurface("body_wall", faces["ymin"], WallBC(temperature_k=305.15), surface_type="Wall")
    warm_body_wall.properties.carbonfly.role = "body"

    north_wall = BoundarySurface("north_wall", faces["ymax"], WallBC(temperature_k=295.15), surface_type="Wall")
    floor = BoundarySurface("floor", faces["zmin"], WallBC(temperature_k=295.15), surface_type="Floor")
    ceiling = BoundarySurface("ceiling", faces["zmax"], WallBC(temperature_k=295.15), surface_type="Roof")

    model = Model(
        "split_ac_room",
        surfaces=[ac_supply, ac_return, warm_body_wall, north_wall, floor, ceiling],
        mesh_settings=MeshSettings(
            backend="blockMesh",
            block_mesh=BlockMeshSettings((0, 0, 0), (2.0, 2.0, 2.0), cell_size=0.5),
        ),
    )
    cf = model.properties.carbonfly
    cf.simulation_mode = "transient"
    cf.ambient_co2_ppm = 800.0
    cf.ambient_temperature_k = 296.15
    cf.turbulence_model = "RNGkEpsilon"
    cf.use_native_mapped_bcs = True
    cf.radiation.enabled = True
    cf.end_time = 0.5
    cf.delta_t = 0.05
    cf.max_delta_t = 0.1
    cf.write_interval = 0.5

    case_dir = write_carbonfly_case(model, tmp_path / "split_ac_case")
    assert "outletMappedUniformInlet" in (case_dir / "0" / "CO2").read_text(encoding="utf-8")

    res, residuals = run_carbonfly_case(case_dir, run_mesh=True, check=False, timeout=180.0)
    assert res.ok, f"multicomponentFluid failed (rc={res.returncode}):\n{res.stdout[-2000:]}\n{res.stderr[-1000:]}"

    # Decoupled foamPostProcess probing + IAQ + Gagge comfort (including an out-of-domain point!)
    probe_pts = [(0.5, 1.0, 1.0), (1.0, 1.0, 1.0), (1.5, 1.0, 1.0), (50.0, 50.0, 50.0)]
    pp = postprocess_carbonfly_case(
        case_dir,
        probe_pts,
        fields=("CO2", "T", "U"),
        mass_fraction_to_ppm=True,
        iaq_standard="EN",
        outdoor_co2_ppm=400.0,
        evaluate_comfort=True,
        rh=50.0,
        met=1.2,
        clo=0.5,
    )
    assert pp["co2_ppm"] is not None
    assert len(pp["co2_ppm"]) == 4
    # In-domain points are valid finite CO2 (~800 ppm conserved by Split-AC recirculation!)
    for idx in (0, 1, 2):
        assert pp["co2_ppm"][idx] is not None and math.isfinite(pp["co2_ppm"][idx])
        assert 700.0 < pp["co2_ppm"][idx] < 900.0
    # Out-of-domain point strictly preserved as None
    assert pp["co2_ppm"][3] is None

    iaq = pp["iaq"]
    assert iaq is not None
    assert iaq.n_valid == 3 and iaq.n_missing == 1
    assert iaq.category_codes[3] is None

    comfort = pp["comfort"]
    assert comfort is not None
    assert comfort["n_valid"] == 3 and comfort["n_missing"] == 1
    assert comfort["set_c"][3] is None
    for idx in (0, 1, 2):
        assert 15.0 < comfort["set_c"][idx] < 35.0


def test_wsl_live_transient_sinusoidal_respiration_and_dynamic_window(tmp_path: Path):
    """Run transient multicomponentFluid with native sinusoidal mouth respiration + dynamic window."""
    _require_multicomponent_solver()
    faces = _box_faces(2.0, 2.0, 2.0)

    mouth = BoundarySurface(
        "mouth_patch",
        faces["xmin"],
        HumanRespirationBC(
            co2_ppm=38000.0,
            breathing_rate_l_min=12.0,
            exhale_temp_k=309.15,
            mouth_area_m2=4.0,
            direction=(1.0, 0.0, 0.0),
            breathing_frequency_hz=0.25,
            transient_sinusoidal=True,
        ),
        surface_type="Inlet",
    )
    mouth.properties.carbonfly.role = "mouth"

    window = BoundarySurface(
        "window_patch",
        faces["xmax"],
        OpeningBC(total_pressure=0.0, ambient_temperature_k=295.15, co2_ppm=400.0),
        surface_type="Opening",
    )
    window.properties.carbonfly.role = "dynamic_window"

    south = BoundarySurface("south", faces["ymin"], WallBC(temperature_k=295.15), surface_type="Wall")
    north = BoundarySurface("north", faces["ymax"], WallBC(temperature_k=295.15), surface_type="Wall")
    floor = BoundarySurface("floor", faces["zmin"], WallBC(temperature_k=295.15), surface_type="Floor")
    ceiling = BoundarySurface("ceiling", faces["zmax"], WallBC(temperature_k=295.15), surface_type="Roof")

    model = Model(
        "sinusoidal_room",
        surfaces=[mouth, window, south, north, floor, ceiling],
        mesh_settings=MeshSettings(
            backend="blockMesh",
            block_mesh=BlockMeshSettings((0, 0, 0), (2.0, 2.0, 2.0), cell_size=0.5),
        ),
    )
    cf = model.properties.carbonfly
    cf.simulation_mode = "transient"
    cf.ambient_co2_ppm = 400.0
    cf.ambient_temperature_k = 295.15
    cf.turbulence_model = "laminar"
    cf.use_native_mapped_bcs = True
    cf.radiation.enabled = False
    cf.end_time = 0.5
    cf.delta_t = 0.05
    cf.max_delta_t = 0.1
    cf.write_interval = 0.5

    case_dir = write_carbonfly_case(model, tmp_path / "transient_resp_case")
    assert "flowRateInletVelocity" in (case_dir / "0" / "U").read_text(encoding="utf-8")
    assert "pressureInletOutletVelocity" in (case_dir / "0" / "U").read_text(encoding="utf-8")

    res, _ = run_carbonfly_case(case_dir, run_mesh=True, check=False, timeout=180.0)
    assert res.ok, f"Transient multicomponentFluid failed (rc={res.returncode}):\n{res.stdout[-2000:]}\n{res.stderr[-1000:]}"

    pp = postprocess_carbonfly_case(
        case_dir,
        [(0.25, 1.0, 1.0), (1.0, 1.0, 1.0), (-5.0, -5.0, -5.0)],
        fields=("CO2", "T", "U"),
        mass_fraction_to_ppm=True,
        iaq_standard="UBA",
        outdoor_co2_ppm=400.0,
        evaluate_comfort=True,
    )
    assert pp["co2_ppm"][0] is not None and pp["co2_ppm"][0] > 400.0
    assert pp["co2_ppm"][1] is not None and math.isfinite(pp["co2_ppm"][1])
    assert pp["co2_ppm"][2] is None
    assert pp["iaq"].n_valid == 2 and pp["iaq"].n_missing == 1
