"""Live WSL2 OpenFOAM Foundation v13 integration tests for butterfly-carbonfly.

Executes real ``blockMesh``, ``foamRun -solver multicomponentFluid``, and
``foamPostProcess`` inside WSL2 on indoor CO2 dispersion rooms including:
1. Transient Split-AC recirculation (``outletMappedUniformInlet``) + P1 radiation + IAQ/Gagge.
2. Transient sinusoidal human respiration (``flowRateInletVelocity`` sine) + dynamic window.
"""
from __future__ import annotations

import math
import re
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


def _require_multicomponent_solver(*, optional_library: bool = False) -> None:
    status = check_carbonfly_solver()
    if not status["wsl_available"] or not status["multicomponent_available"]:
        pytest.skip(f"OpenFOAM v13 multicomponentFluid unavailable in WSL2: {status}")
    if optional_library and not status["bf_carbonfly_steady_installed"]:
        pytest.skip("Build the optional library with python -m butterfly_solvers.carbonfly")


def _box_faces(lx: float = 2.0, ly: float = 2.0, lz: float = 2.0) -> dict[str, Face3D]:
    return {
        "xmin": Face3D([Point3D(0, 0, 0), Point3D(0, 0, lz), Point3D(0, ly, lz), Point3D(0, ly, 0)]),
        "xmax": Face3D([Point3D(lx, 0, 0), Point3D(lx, ly, 0), Point3D(lx, ly, lz), Point3D(lx, 0, lz)]),
        "ymin": Face3D([Point3D(0, 0, 0), Point3D(lx, 0, 0), Point3D(lx, 0, lz), Point3D(0, 0, lz)]),
        "ymax": Face3D([Point3D(0, ly, 0), Point3D(0, ly, lz), Point3D(lx, ly, lz), Point3D(lx, ly, 0)]),
        "zmin": Face3D([Point3D(0, 0, 0), Point3D(0, ly, 0), Point3D(lx, ly, 0), Point3D(lx, 0, 0)]),
        "zmax": Face3D([Point3D(0, 0, lz), Point3D(lx, 0, lz), Point3D(lx, ly, lz), Point3D(0, ly, lz)]),
    }


@pytest.mark.parametrize("numerics", [
    "default", "transient-damped", "hydrostatic-independent", "transient-robust",
])
def test_wsl_live_hydrostatic_window_strict_residuals(tmp_path: Path, numerics: str):
    """Check a cold opening, P1 and all final outer residuals using the actual runner."""
    from butterfly_carbonfly.convergence import audit_transient

    _require_multicomponent_solver(optional_library=numerics == "transient-robust")
    faces = _box_faces()
    window = BoundarySurface(
        "window", faces.pop("xmax"),
        OpeningBC(total_pressure=0, ambient_temperature_k=285.15, co2_ppm=400),
        surface_type="Opening",
    )
    window.properties.carbonfly.role = "dynamic_window"
    walls = [BoundarySurface(name, face, WallBC(temperature_k=295.15), surface_type="Wall")
             for name, face in faces.items()]
    model = Model(
        "cold_window", surfaces=[window, *walls],
        mesh_settings=MeshSettings(
            backend="blockMesh",
            block_mesh=BlockMeshSettings((0, 0, 0), (2, 2, 2), cell_size=0.25),
        ),
    )
    cf = model.properties.carbonfly
    cf.simulation_mode = "transient"
    cf.ambient_co2_ppm = 1000
    cf.ambient_temperature_k = 300
    cf.end_time = cf.write_interval = 0.025
    cf.delta_t = cf.max_delta_t = 0.005
    case = model.to_carbonfly_case(tmp_path / "window", numerics=numerics)
    res, _ = run_carbonfly_case(case, run_mesh=True, check=False, timeout=180.0)
    assert res.ok, res.stderr[-2000:]
    with (case / "log.multicomponentFluid").open(encoding="utf-8") as log:
        report = audit_transient(log, cf.end_time)
    assert report["ok"] and report["steps"] == 5, report


def test_wsl_live_signed_fan_volume_rates_with_pressure_opening(tmp_path: Path):
    """Integrate actual patch fluxes on a mesh with non-nominal grille areas."""
    from butterfly_carbonfly.convergence import audit_transient

    _require_multicomponent_solver(optional_library=True)
    faces = _box_faces()
    rate = 0.72
    ports = []
    for face, role, pair in (("xmin", "supply", "return"), ("xmax", "return", "supply")):
        bc = RecirculationBC(
            pair_patch="fan_" + pair, role=role, direction=(1, 0, 0),
            flow_rate_m3_s=rate, area_m2=3.6, delta_temp_k=0,
        )
        port = BoundarySurface("fan_" + role, faces.pop(face), bc,
                               surface_type="Inlet" if role == "supply" else "Outlet")
        port.properties.carbonfly.role = "fan_" + role
        ports.append(port)
    window = BoundarySurface(
        "window", faces.pop("ymin"),
        OpeningBC(total_pressure=0, ambient_temperature_k=285.15, co2_ppm=400),
        surface_type="Opening",
    )
    window.properties.carbonfly.role = "dynamic_window"
    walls = [BoundarySurface(k, f, WallBC(temperature_k=295.15), surface_type="Wall")
             for k, f in faces.items()]
    model = Model(
        "fan_room", surfaces=[*ports, window, *walls],
        mesh_settings=MeshSettings(
            backend="blockMesh",
            block_mesh=BlockMeshSettings((0, 0, 0), (2, 2, 2), cell_size=0.5),
        ),
    )
    cf = model.properties.carbonfly
    cf.simulation_mode = "transient"
    cf.ambient_co2_ppm = 1000
    cf.ambient_temperature_k = 300
    cf.end_time = cf.write_interval = 0.005
    cf.delta_t = cf.max_delta_t = 0.001
    case = model.to_carbonfly_case(tmp_path / "fan", numerics="transient-robust")
    res, _ = run_carbonfly_case(case, run_mesh=True, check=False, timeout=180)
    assert res.ok, res.stderr[-2000:]
    with res.log_file.open(encoding="utf-8") as log:
        audit = audit_transient(log, cf.end_time)
    assert audit["ok"] and audit["passed"] == 5, audit

    def face_values(field, patch):
        text = (case / "0.005" / field).read_text(encoding="utf-8")
        values = re.search(rf"\b{patch}\s*\{{[^}}]*?\bvalue\s+([^;]+);", text)
        assert values, (field, patch)
        data = values[1]
        if data.startswith("uniform "):
            return [float(data.split()[1])] * 16
        numbers = data.split("(", 1)[1].split(")", 1)[0].split()
        assert len(numbers) == 16
        return [float(n) for n in numbers]

    for patch, expected in (("fan_supply", -rate), ("fan_return", rate)):
        phi, rho = face_values("phi", patch), face_values("rho", patch)
        rates = [f / r for f, r in zip(phi, rho, strict=True)]
        assert all(q * expected > 0 for q in rates)
        assert sum(rates) == pytest.approx(expected, rel=1e-7)


def test_wsl_live_check_solver():
    status = check_carbonfly_solver()
    assert status["wsl_available"] is True
    assert status["multicomponent_available"] is True
    assert "libmulticomponentFluid.so" in status["lib_multicomponent_fluid"]


@pytest.mark.parametrize("ranks,numerics", [(1, "steady-staged"), (2, "steady-staged"), (1, "steady-staged-co2")])
def test_wsl_live_staged_steady_restarts_and_writes_final_fields(tmp_path: Path, ranks: int, numerics: str):
    """Exercise the real OF13 stage switch, including a decomposed small mesh."""
    from butterfly.boundarycondition import PressureOutletBC, VelocityInletBC
    from butterfly_carbonfly.convergence import audit_steady

    _require_multicomponent_solver(optional_library=True)
    faces = _box_faces()
    surfaces = [
        BoundarySurface("inlet", faces.pop("xmin"), VelocityInletBC(
            velocity=(0.5, 0, 0), temperature_k=295.15, co2_ppm=400,
        ), surface_type="Inlet"),
        BoundarySurface("outlet", faces.pop("xmax"), PressureOutletBC(
            temperature_k=295.15,
        ), surface_type="Outlet"),
        BoundarySurface("mouth", faces.pop("ymin"), HumanRespirationBC(
            breathing_rate_l_min=7.2, co2_ppm=46000, exhale_temp_k=309.15,
            mouth_area_m2=4, direction=(0, 1, 0), transient_sinusoidal=False,
        ), surface_type="Inlet"),
    ]
    surfaces.extend(
        BoundarySurface(name, face, WallBC(temperature_k=296.15 if name == "ymax" else 295.15))
        for name, face in faces.items()
    )
    model = Model("two_stage", study_type="indoor", surfaces=surfaces, mesh_settings=MeshSettings(
        backend="blockMesh", n_processors=ranks,
        block_mesh=BlockMeshSettings((0, 0, 0), (2, 2, 2), cell_size=0.5),
    ))
    cf = model.properties.carbonfly
    cf.ambient_co2_ppm, cf.ambient_temperature_k = 1000, 298.15
    cf.end_time = 1000
    case = model.to_carbonfly_case(tmp_path / "case", numerics=numerics)
    result, series = run_carbonfly_case(
        case, run_mesh=True, n_processors=ranks, check=False, timeout=240,
    )
    assert result.ok, result.stdout[-1000:] + result.stderr[-500:]
    assert "expected either } or EOF" not in result.stdout + result.stderr
    report = audit_steady((case / "log.multicomponentFluid").read_text().splitlines())
    assert report["ok"] and report["warmup_iteration"] < report["iteration"]
    assert report["first_iteration"] == report["warmup_iteration"] + 1
    assert len(series["CO2"]) == report["converged_in"]
    assert (case / str(report["converged_in"]) / "CO2").is_file()


@pytest.mark.parametrize("numerics", ["default", "steady-excess"])
def test_wsl_live_steady_ventilated_room_with_p1_radiation(tmp_path: Path, numerics: str):
    """Run steady multicomponentFluid with inlet/outlet + warm body wall + P1 radiation."""
    from butterfly.boundarycondition import PressureOutletBC, VelocityInletBC
    from butterfly_carbonfly.convergence import audit_steady

    shifted = numerics == "steady-excess"
    _require_multicomponent_solver(optional_library=shifted)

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
    cf.ambient_co2_ppm = 1000.0 if shifted else 500.0
    cf.ambient_temperature_k = 295.15
    cf.turbulence_model = "RNGkEpsilon"
    cf.radiation.enabled = True
    cf.end_time = 1000.0 if shifted else 200.0
    cf.delta_t = 1.0
    cf.write_interval = 200.0

    case_dir = write_carbonfly_case(model, tmp_path / "steady_vent_case", numerics=numerics)
    res, _ = run_carbonfly_case(case_dir, run_mesh=True, check=False, timeout=180.0)
    assert res.ok, f"Steady multicomponentFluid failed (rc={res.returncode}):\n{res.stdout[-2000:]}\n{res.stderr[-1000:]}"
    assert 'Creating fvConstraints from "system/fvConstraints"' in res.stdout
    assert "Selecting finite volume constraint type limitTemperature" in res.stdout
    if shifted:
        report = audit_steady(res.stdout.splitlines())
        assert report["ok"] and report["tracer"] == "CO2Excess"
        assert report["co2_l1_defect_over_supply"] < 1e-5
        final = case_dir / str(report["converged_in"])
        assert (final / "CO2").is_file() and (final / "CO2Excess").is_file()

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
        if shifted:
            assert pp["co2_ppm"][idx] == pytest.approx(500.0, abs=0.05)
    assert pp["co2_ppm"][3] is None
    assert pp["iaq"].n_valid == 3 and pp["iaq"].n_missing == 1
    assert pp["comfort"]["n_valid"] == 3 and pp["comfort"]["set_c"][3] is None


@pytest.mark.parametrize("numerics", ["default", "transient-excess"])
def test_wsl_live_split_ac_recirculation_and_postprocess(tmp_path: Path, numerics: str):
    """Run transient multicomponentFluid with Split-AC outletMappedUniformInlet + P1 radiation."""
    shifted = numerics == "transient-excess"
    _require_multicomponent_solver(optional_library=shifted)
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

    case_dir = write_carbonfly_case(model, tmp_path / "split_ac_case", numerics=numerics)
    assert "outletMappedUniformInlet" in (case_dir / "0" / "CO2").read_text(encoding="utf-8")

    res, residuals = run_carbonfly_case(case_dir, run_mesh=True, check=False, timeout=180.0)
    assert res.ok, f"multicomponentFluid failed (rc={res.returncode}):\n{res.stdout[-2000:]}\n{res.stderr[-1000:]}"
    if shifted:
        from butterfly_carbonfly.convergence import audit_transient

        with res.log_file.open(encoding="utf-8") as log:
            result = audit_transient(log, cf.end_time)
        assert result["ok"] and result["steps"] == result["passed"] == 500
        assert result["tracer"] == "CO2Excess"
        assert result["max_co2_l1_defect_over_supply"] < 1e-5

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
        if shifted:
            assert pp["co2_ppm"][idx] == pytest.approx(800.0, abs=0.01)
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
