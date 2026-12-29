# coding: utf-8
"""Cross-package end-to-end indoor buoyancy thermal CFD integration test.

Exercises the full multi-package pipeline:
    Honeybee Room (in Feet!) with operable Aperture + HB-Radiance SensorGrid (with Mesh3D)
    -> hb_model_to_butterfly(study_type='indoor') [verifies Feet -> SI Meters conversion]
    -> synthetic EnergyPlus .sql (Surface Inside Face Temp, Zone Mean Air Temp,
       Zone Ventilation Mass Flow Rate, RH%)
    -> apply_energy_sql()
    -> IndoorBuoyancyRecipe (OpenFOAM Foundation v13 `foamRun -solver fluid`)
    -> strict butterfly_schema.Model validation + core round-trip
    -> write OpenFOAM v13 buoyant case
    -> LIVE WSL2: blockMesh + checkMesh + foamRun -solver fluid + decoupled
       foamPostProcess -func post-probes (U, T) with out-of-domain point
    -> compute_spatial_pmv() (PMV, PPD, Draught Rate)
    -> clean WSL2 staging directory cleanup verification.
"""
from __future__ import annotations

import json
import math
import sqlite3
from pathlib import Path

import pytest
from honeybee.aperture import Aperture
from honeybee.model import Model as HBModel
from honeybee.room import Room
from honeybee_radiance.sensorgrid import SensorGrid
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

import butterfly
import butterfly_honeybee  # noqa: F401
import butterfly_openfoam  # noqa: F401
from butterfly.boundarycondition import OpeningBC, VelocityInletBC, WallBC
from butterfly.mesh import BlockMeshSettings, MeshSettings
from butterfly.model import Model as CoreModel
from butterfly.probe import PostProcessSettings, ProbeCloud
from butterfly.result import ProbeResult
from butterfly.solver import IndoorBuoyancyRecipe
from butterfly_honeybee.convert import hb_model_to_butterfly
from butterfly_honeybee.energy import (
    EP_SURF_INSIDE_HC,
    EP_SURF_INSIDE_TEMP,
    EP_ZONE_MEAN_AIR_TEMP,
    EP_ZONE_RH,
    EP_ZONE_VENT_MASS_FLOW,
    apply_energy_sql,
)
from butterfly_honeybee.radiance import compute_spatial_pmv
from butterfly_openfoam.foamfile import FoamFile
from butterfly_openfoam.meshing import run_meshing
from butterfly_openfoam.postprocess import run_post_process, run_probe_cloud
from butterfly_openfoam.writer import run_solver, write_openfoam_case
from butterfly_openfoam.wsl import WSLConfig
from butterfly_schema.model import Model as SchemaModel


FT_TO_M = 0.3048


def _create_indoor_ep_sql(
    sql_path: Path,
    room_id: str,
    surface_temps_c: dict[str, float],
    surface_hc: dict[str, float],
    zone_air_temp_c: float = 23.5,
    zone_rh_pct: float = 48.0,
    vent_mass_flow_kg_s: float = 0.18,
) -> None:
    """Create a synthetic EnergyPlus SQLite database readable natively by ladybug.sql."""
    conn = sqlite3.connect(str(sql_path))
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE EnvironmentPeriods (
            EnvironmentPeriodIndex INTEGER PRIMARY KEY,
            SimulationIndex INTEGER,
            EnvironmentName TEXT,
            EnvironmentType INTEGER
        );
        CREATE TABLE Time (
            TimeIndex INTEGER PRIMARY KEY,
            Year INTEGER,
            Month INTEGER,
            Day INTEGER,
            Hour INTEGER,
            Minute INTEGER,
            Dst INTEGER,
            Interval INTEGER,
            IntervalType INTEGER,
            SimulationDays INTEGER,
            DayType TEXT,
            EnvironmentPeriodIndex INTEGER,
            WarmupFlag INTEGER
        );
        CREATE TABLE ReportDataDictionary (
            ReportDataDictionaryIndex INTEGER PRIMARY KEY,
            IsMeter INTEGER,
            Type TEXT,
            IndexGroup TEXT,
            TimestepType TEXT,
            KeyValue TEXT,
            Name TEXT,
            ReportingFrequency TEXT,
            ScheduleName TEXT,
            Units TEXT
        );
        CREATE TABLE ReportData (
            ReportDataIndex INTEGER PRIMARY KEY,
            TimeIndex INTEGER,
            ReportDataDictionaryIndex INTEGER,
            Value REAL
        );
        """
    )
    cur.execute("INSERT INTO EnvironmentPeriods VALUES (1, 1, 'SUMMER DESIGN', 3)")

    # 24 hours on July 15 (2023 non-leap year): HOY 4680..4703 (14:00 is HOY 4694)
    for hour in range(1, 25):
        cur.execute(
            "INSERT INTO Time VALUES (?, 2023, 7, 15, ?, 0, 0, 60, 1, 1, 'SummerDesignDay', 1, 0)",
            (hour, hour),
        )

    dict_entries: list[tuple[int, str, str, str, float]] = []
    idx = 1
    for sid, t_c in surface_temps_c.items():
        dict_entries.append((idx, sid.upper(), EP_SURF_INSIDE_TEMP, "C", t_c))
        idx += 1
    for sid, h_val in surface_hc.items():
        dict_entries.append((idx, sid.upper(), EP_SURF_INSIDE_HC, "W/m2-K", h_val))
        idx += 1
    dict_entries.append((idx, room_id.upper(), EP_ZONE_MEAN_AIR_TEMP, "C", zone_air_temp_c))
    idx += 1
    dict_entries.append((idx, room_id.upper(), EP_ZONE_RH, "%", zone_rh_pct))
    idx += 1
    dict_entries.append((idx, room_id.upper(), EP_ZONE_VENT_MASS_FLOW, "kg/s", vent_mass_flow_kg_s))

    for d_idx, key, name, units, _ in dict_entries:
        cur.execute(
            "INSERT INTO ReportDataDictionary VALUES (?, 0, 'Avg', 'Zone', 'Zone', ?, ?, 'Hourly', NULL, ?)",
            (d_idx, key, name, units),
        )

    rd_idx = 1
    for t_idx in range(1, 25):
        # Mild diurnal swing; exact base values at hour 15 (14:00 -> HOY 4694)
        delta = 0.25 * (t_idx - 15)
        for d_idx, _key, name, _units, base_val in dict_entries:
            val = base_val + (delta if "Temperature" in name else 0.0)
            cur.execute("INSERT INTO ReportData VALUES (?, ?, ?, ?)", (rd_idx, t_idx, d_idx, val))
            rd_idx += 1

    conn.commit()
    conn.close()


def _build_feet_hb_room_model() -> tuple[HBModel, Room, Aperture]:
    """Create a 5 m x 4 m x 3 m Honeybee Room modeled in Feet with operable Aperture + SensorGrid."""
    w_ft = 5.0 / FT_TO_M  # ~16.4042 ft
    d_ft = 4.0 / FT_TO_M  # ~13.1234 ft
    h_ft = 3.0 / FT_TO_M  # ~9.8425 ft

    room = Room.from_box("Office_Room_FT", width=w_ft, depth=d_ft, height=h_ft)
    # Add an operable Aperture on the south-facing wall (y = 0)
    south_wall = next(
        f for f in room.faces
        if f.type.name == "Wall" and abs(f.min.y) < 1e-3 and abs(f.max.y) < 1e-3
    )
    ap_geo = Face3D(
        [
            Point3D(1.5 / FT_TO_M, 0.0, 1.0 / FT_TO_M),
            Point3D(3.5 / FT_TO_M, 0.0, 1.0 / FT_TO_M),
            Point3D(3.5 / FT_TO_M, 0.0, 2.2 / FT_TO_M),
            Point3D(1.5 / FT_TO_M, 0.0, 2.2 / FT_TO_M),
        ]
    )
    aperture = Aperture("South_Operable_Win", ap_geo, is_operable=True)
    south_wall.add_aperture(aperture)

    hb_model = HBModel("Feet_Office_Model", rooms=[room], units="Feet")

    # Attach an HB-Radiance SensorGrid at desk height (1.1 m = 3.6089 ft) with Mesh3D
    z_ft = 1.1 / FT_TO_M
    mesh_ft = Mesh3D(
        vertices=[
            Point3D(1.0 / FT_TO_M, 1.0 / FT_TO_M, z_ft),
            Point3D(2.5 / FT_TO_M, 1.0 / FT_TO_M, z_ft),
            Point3D(4.0 / FT_TO_M, 1.0 / FT_TO_M, z_ft),
            Point3D(1.0 / FT_TO_M, 3.0 / FT_TO_M, z_ft),
            Point3D(2.5 / FT_TO_M, 3.0 / FT_TO_M, z_ft),
            Point3D(4.0 / FT_TO_M, 3.0 / FT_TO_M, z_ft),
        ],
        faces=[(0, 1, 4, 3), (1, 2, 5, 4)],
    )
    sg = SensorGrid.from_mesh3d("Desk_Sensor_Grid", mesh_ft)
    hb_model.properties.radiance.add_sensor_grid(sg)
    return hb_model, room, aperture


@pytest.mark.wsl_live
def test_indoor_buoyancy_feet_hb_energy_to_live_of13_fluid_and_pmv(tmp_path: Path) -> None:
    """Full live WSL2 indoor buoyancy E2E workflow from Honeybee Feet model to spatial PMV."""
    hb_model, room, aperture = _build_feet_hb_room_model()

    # 1. Convert Honeybee (Feet) -> Butterfly (SI Meters)
    bf_model = hb_model_to_butterfly(
        hb_model,
        study_type="indoor",
        operable_as_opening=True,
        extract_sensor_grids=True,
        sensor_grid_fields=("U", "T"),
    )
    assert bf_model.units == "Meters"
    assert bf_model.properties.honeybee.hb_source_units == "Feet"

    # Verify Feet -> Meters geometric conversion accuracy (5m x 4m x 3m)
    bb = bf_model.bounding_box
    assert bb.dx == pytest.approx(5.0, abs=1e-3)
    assert bb.dy == pytest.approx(4.0, abs=1e-3)
    assert bb.dz == pytest.approx(3.0, abs=1e-3)

    # Operable aperture converted to OpeningBC
    ap_surfs = [s for s in bf_model.surfaces if isinstance(s.boundary_condition, OpeningBC)]
    assert len(ap_surfs) == 1
    assert ap_surfs[0].properties.honeybee.hb_identifier == aperture.identifier

    # SensorGrid extracted & scaled from Feet to SI Meters (with aligned Mesh3D!)
    assert len(bf_model.post_process.probe_clouds) == 1
    cloud = bf_model.post_process.probe_clouds[0]
    assert len(cloud.points) == 2
    assert cloud.mesh is not None
    for pt in cloud.points:
        assert pt.z == pytest.approx(1.1, abs=1e-3)
        assert 0.5 < pt.x < 4.5
        assert 0.5 < pt.y < 3.5

    # 2. Apply synthetic EnergyPlus .sql (surface temperatures + zone air T + ventilation mass flow)
    surf_temps_c: dict[str, float] = {}
    surf_hc: dict[str, float] = {}
    for face in room.faces:
        if face.type.name == "Floor":
            surf_temps_c[face.identifier] = 26.5  # warm sunlit floor
            surf_hc[face.identifier] = 4.0
        elif face.type.name == "RoofCeiling":
            surf_temps_c[face.identifier] = 20.5  # cool chilled ceiling
            surf_hc[face.identifier] = 3.5
        else:
            surf_temps_c[face.identifier] = 22.5
            surf_hc[face.identifier] = 3.0
    surf_temps_c[aperture.identifier] = 24.0

    sql_path = tmp_path / "office_eplus.sql"
    _create_indoor_ep_sql(
        sql_path,
        room_id=room.identifier,
        surface_temps_c=surf_temps_c,
        surface_hc=surf_hc,
        zone_air_temp_c=23.5,
        zone_rh_pct=48.0,
        vent_mass_flow_kg_s=0.18,
    )

    # Lock FluidProperties first to verify energy.py handles locked FluidProperties gracefully
    bf_model.solver_settings.fluid_properties.lock()
    report = apply_energy_sql(
        bf_model,
        sql_path,
        hoy=4694,  # July 15, 14:00
        side="inside",
        apply_convection_h=True,
        apply_airflows=True,
        convert_openings_to_inlet=True,
    )
    assert len(report.matched_surfaces) == 7
    assert len(report.matched_zones) == 1
    assert len(report.applied_airflows) == 1
    assert bf_model.solver_settings.fluid_properties.reference_temperature_k == pytest.approx(
        23.5 + 273.15, abs=0.05
    )

    # Verify operable aperture was converted into VelocityInletBC with physically correct speed v = m_dot / (rho * A)
    inlet_surfs = [s for s in bf_model.surfaces if isinstance(s.boundary_condition, VelocityInletBC)]
    assert len(inlet_surfs) == 1
    expected_v = 0.18 / (bf_model.solver_settings.fluid_properties.density * inlet_surfs[0].area)
    assert inlet_surfs[0].boundary_condition.velocity.magnitude == pytest.approx(expected_v, rel=1e-2)

    # 3. Assign IndoorBuoyancyRecipe (Foundation v13 `foamRun -solver fluid`, precompiled perfectGas)
    recipe = IndoorBuoyancyRecipe(
        reference_temperature_k=23.5 + 273.15,
        buoyancy_model="perfectGas",
        end_time=8,
        n_non_orthogonal_correctors=0,
        dialect="foundation_v13",
    )
    ss = recipe.to_solver_settings()
    ss.write_interval = 8
    bf_model.solver_settings = ss
    bf_model.mesh_settings = MeshSettings(
        backend="blockMesh",
        block_mesh=BlockMeshSettings(
            min_point=Point3D(bb.min_point.x, bb.min_point.y, bb.min_point.z),
            max_point=Point3D(bb.max_point.x, bb.max_point.y, bb.max_point.z),
            n_cells=(6, 5, 4),
        ),
    )

    # Add a second probe cloud combining desk points + one out-of-domain point for index-preservation check
    mixed_pts = list(cloud.points) + [Point3D(50.0, 50.0, 50.0)]
    bf_model.post_process = PostProcessSettings(
        probe_clouds=list(bf_model.post_process.probe_clouds)
        + [ProbeCloud("desk_with_ood", points=mixed_pts, fields=["U", "T"])]
    )

    # 4. Strict butterfly_schema.Model validation + round-trip
    raw_dict = bf_model.to_dict()
    schema_model = SchemaModel.model_validate(raw_dict)
    assert schema_model.identifier == bf_model.identifier
    assert schema_model.units.value == "Meters"
    assert schema_model.solver_settings.solver == "fluid"
    assert len(schema_model.surfaces) == 7
    rebuilt = CoreModel.from_dict(schema_model.model_dump())
    assert len(rebuilt.surfaces) == 7

    # 5. Write OpenFOAM Foundation v13 buoyant case and inspect dictionaries
    case_dir = write_openfoam_case(bf_model, tmp_path / "of13_indoor_buoyant")
    ctrl = FoamFile.from_file(case_dir / "system" / "controlDict")
    assert ctrl.data["solver"] == "fluid"
    assert "functions" not in ctrl.data  # Strictly NO pre-run probes in controlDict!

    fvc = FoamFile.from_file(case_dir / "system" / "fvConstraints")
    assert fvc.data["limitT"]["cellZone"] == "all"

    fvs = FoamFile.from_file(case_dir / "system" / "fvSolution")
    assert "PIMPLE" in fvs.data
    # Because blockMesh only emits the 6 room walls (all WallBC), pRefCell/pRefValue MUST be set!
    assert fvs.data["PIMPLE"]["pRefCell"] == 0

    p_field = FoamFile.from_file(case_dir / "0" / "p")
    for pname, bspec in p_field.data["boundaryField"].items():
        assert bspec["type"] == "calculated", f"Expected calculated on buoyant 0/p patch {pname}"

    assert (case_dir / "constant" / "g").is_file()
    assert (case_dir / "constant" / "physicalProperties").is_file()
    assert (case_dir / "0" / "p_rgh").is_file()
    assert (case_dir / "0" / "T").is_file()
    assert (case_dir / "0" / "alphat").is_file()

    # 6. LIVE WSL2 execution: blockMesh -> checkMesh -> foamRun -solver fluid
    cfg = WSLConfig(stage_to_linux=True)
    quality = run_meshing(case_dir, backend="blockMesh", config=cfg, cleanup_staged=True)
    assert quality.passed is True
    assert quality.n_cells == 6 * 5 * 4

    solver_res, residuals = run_solver(
        case_dir,
        solver="fluid",
        steady=True,
        buoyant=True,
        compressible=True,
        config=cfg,
        cleanup_staged=True,
        timeout=180.0,
    )
    assert solver_res.ok, f"foamRun -solver fluid failed:\n{solver_res.stdout}\n{solver_res.stderr}"
    assert "h" in residuals and len(residuals["h"]) == 8
    assert "p_rgh" in residuals and len(residuals["p_rgh"]) == 8
    assert (case_dir / "8" / "U").is_file()
    assert (case_dir / "8" / "T").is_file()

    # 7. Decoupled live WSL2 post-processing (`foamPostProcess -func`)
    pp_out = run_post_process(bf_model, case_dir, config=cfg, cleanup_staged=True)
    desk_probe: ProbeResult = pp_out["probe_results"][cloud.identifier]
    assert len(desk_probe.points) == 2
    assert desk_probe.mesh is not None
    assert "U" in desk_probe.fields and "T" in desk_probe.fields
    for t_val in desk_probe.fields["T"]:
        assert not math.isnan(t_val)
        assert 290.0 <= t_val <= 305.0, f"Unexpected indoor air temperature {t_val} K"

    mixed_probe: ProbeResult = pp_out["probe_results"]["desk_with_ood"]
    assert len(mixed_probe.points) == 3
    assert mixed_probe.valid_mask("T") == [True, True, False]
    assert math.isnan(mixed_probe.fields["T"][2])

    # 8. Compute spatial indoor PMV / PPD / Draught Rate from live CFD ProbeResult
    pmv_res = compute_spatial_pmv(
        mixed_probe,
        mrt_c=23.5,
        rh_pct=48.0,
        met=1.1,
        clo=0.7,
    )
    assert len(pmv_res.pmv) == 3
    assert pmv_res.pmv[0] is not None and -3.0 <= pmv_res.pmv[0] <= 3.0
    assert pmv_res.ppd[0] is not None and 5.0 <= pmv_res.ppd[0] <= 100.0
    assert pmv_res.draught_rate[0] is not None and 0.0 <= pmv_res.draught_rate[0] <= 100.0
    assert pmv_res.pmv[2] is None  # Out-of-domain point preserved cleanly as None
    assert pmv_res.comfort_categories[2] == "Unknown"

    # JSON serialization of ProbeResult & SpatialPMVResult must be RFC 8259 compliant (no raw NaN)
    json_str = json.dumps(mixed_probe.to_dict(), allow_nan=False)
    assert "null" in json_str
    pmv_json = json.dumps(pmv_res.to_dict(), allow_nan=False)
    assert "pmv" in pmv_json
