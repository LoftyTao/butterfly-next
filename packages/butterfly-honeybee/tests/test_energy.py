# coding: utf-8
"""Tests for HB-Energy EnergyPlus .sql coupling (energy.py)."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

import pytest
from honeybee.aperture import Aperture
from honeybee.model import Model as HBModel
from honeybee.room import Room
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from butterfly.boundarycondition import CoupledThermalBC, OpeningBC, VelocityInletBC, WallBC
from butterfly.surface import BoundarySurface
from butterfly_honeybee.convert import hb_model_to_butterfly
from butterfly_honeybee.energy import (
    EP_SURF_INSIDE_HC,
    EP_SURF_INSIDE_TEMP,
    EP_SURF_OUTSIDE_HC,
    EP_SURF_OUTSIDE_TEMP,
    EP_ZONE_INFIL_VOL_FLOW,
    EP_ZONE_MEAN_AIR_TEMP,
    EP_ZONE_MECH_VENT_MASS_FLOW,
    EP_ZONE_RH,
    EP_ZONE_VENT_MASS_FLOW,
    EnergyCouplingReport,
    apply_energy_sql,
)


def _create_synthetic_ep_sql(sql_path: Path, room_id: str, face_ids: list[str]) -> None:
    """Create a realistic EnergyPlus SQLite database readable natively by ladybug.sql.SQLiteResult."""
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

    cur.execute(
        "INSERT INTO EnvironmentPeriods VALUES (1, 1, 'RUN PERIOD 1', 3)"
    )

    # 48 hours: July 15 and July 16 (2023 non-leap year)
    # Note: July 15 00:00 is HOY = (31+28+31+30+31+30+14)*24 = 195*24 = 4680
    time_index = 1
    for day in (15, 16):
        for ep_hour in range(1, 25):
            cur.execute(
                "INSERT INTO Time VALUES (?, 2023, 7, ?, ?, 0, 0, 60, 1, ?, 'Monday', 1, 0)",
                (time_index, day, ep_hour, day - 14),
            )
            time_index += 1

    # Register output variables with EnergyPlus UPPERCASE identifiers
    rdd_entries = []
    rdd_idx = 1

    for fid in face_ids:
        ep_fid = fid.upper()
        rdd_entries.append((rdd_idx, 0, "Avg", "Surface", "Zone", ep_fid, EP_SURF_INSIDE_TEMP, "Hourly", "", "C"))
        rdd_idx += 1
        rdd_entries.append((rdd_idx, 0, "Avg", "Surface", "Zone", ep_fid, EP_SURF_OUTSIDE_TEMP, "Hourly", "", "C"))
        rdd_idx += 1
        rdd_entries.append((rdd_idx, 0, "Avg", "Surface", "Zone", ep_fid, EP_SURF_INSIDE_HC, "Hourly", "", "W/m2-K"))
        rdd_idx += 1
        rdd_entries.append((rdd_idx, 0, "Avg", "Surface", "Zone", ep_fid, EP_SURF_OUTSIDE_HC, "Hourly", "", "W/m2-K"))
        rdd_idx += 1

    ep_zone = room_id.upper()
    rdd_entries.append((rdd_idx, 0, "Avg", "Zone", "Zone", ep_zone, EP_ZONE_MEAN_AIR_TEMP, "Hourly", "", "C"))
    zone_t_rdd = rdd_idx
    rdd_idx += 1
    rdd_entries.append((rdd_idx, 0, "Avg", "Zone", "Zone", ep_zone, EP_ZONE_RH, "Hourly", "", "%"))
    zone_rh_rdd = rdd_idx
    rdd_idx += 1
    rdd_entries.append((rdd_idx, 0, "Avg", "Zone", "Zone", ep_zone, EP_ZONE_MECH_VENT_MASS_FLOW, "Hourly", "", "kg/s"))
    zone_mech_rdd = rdd_idx
    rdd_idx += 1
    rdd_entries.append((rdd_idx, 0, "Avg", "Zone", "Zone", ep_zone, EP_ZONE_VENT_MASS_FLOW, "Hourly", "", "kg/s"))
    zone_vent_rdd = rdd_idx
    rdd_idx += 1
    rdd_entries.append((rdd_idx, 0, "Avg", "Zone", "Zone", ep_zone, EP_ZONE_INFIL_VOL_FLOW, "Hourly", "", "m3/s"))
    zone_infil_rdd = rdd_idx
    rdd_idx += 1

    cur.executemany(
        "INSERT INTO ReportDataDictionary VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        rdd_entries,
    )

    # Populate ReportData for all 48 hours
    rd_rows = []
    rd_id = 1
    for t_idx in range(1, 49):
        hour_offset = t_idx - 1  # 0..47; hour 14 on July 15 is offset=14 (t_idx=15)
        diurnal = 5.0 if hour_offset == 14 else (2.0 if 10 <= hour_offset <= 18 else 0.0)

        for f_i, _fid in enumerate(face_ids):
            base_rdd = f_i * 4 + 1
            t_in = 22.0 + 0.5 * f_i + diurnal  # Inside face temp [C]
            t_out = 30.0 + 1.0 * f_i + 2.0 * diurnal  # Outside face temp [C]
            h_in = 3.2 + 0.1 * f_i
            h_out = 12.5 + 0.5 * f_i
            rd_rows.append((rd_id, t_idx, base_rdd, t_in))
            rd_id += 1
            rd_rows.append((rd_id, t_idx, base_rdd + 1, t_out))
            rd_id += 1
            rd_rows.append((rd_id, t_idx, base_rdd + 2, h_in))
            rd_id += 1
            rd_rows.append((rd_id, t_idx, base_rdd + 3, h_out))
            rd_id += 1

        rd_rows.append((rd_id, t_idx, zone_t_rdd, 23.0 + 0.5 * diurnal))
        rd_id += 1
        rd_rows.append((rd_id, t_idx, zone_rh_rdd, 45.0))
        rd_id += 1
        # Mech vent = 0.245 kg/s (at rho=1.225 -> 0.20 m3/s)
        # Nat vent  = 0.1225 kg/s (at rho=1.225 -> 0.10 m3/s)
        # Infil     = 0.05 m3/s
        # Total Q   = 0.35 m3/s
        rd_rows.append((rd_id, t_idx, zone_mech_rdd, 0.245))
        rd_id += 1
        rd_rows.append((rd_id, t_idx, zone_vent_rdd, 0.1225))
        rd_id += 1
        rd_rows.append((rd_id, t_idx, zone_infil_rdd, 0.05))
        rd_id += 1

    cur.executemany("INSERT INTO ReportData VALUES (?, ?, ?, ?)", rd_rows)
    conn.commit()
    conn.close()


def _make_hb_room_and_sql(tmp_path: Path):
    room = Room.from_box("Office_Zone_A", 5.0, 4.0, 3.0)
    # Add an operable 2m x 1m aperture (area = 2.0 m2) on south wall
    south_wall = [f for f in room.faces if abs(f.center.y) < 1e-3][0]
    ap_face = Face3D(
        [
            Point3D(1.5, 0.0, 1.0),
            Point3D(3.5, 0.0, 1.0),
            Point3D(3.5, 0.0, 2.0),
            Point3D(1.5, 0.0, 2.0),
        ]
    )
    south_wall.add_aperture(Aperture("South_Opening_1", ap_face, is_operable=True))
    hb_model = HBModel("Thermal_Test_Model", rooms=[room])

    face_ids = [f.identifier for f in room.faces]
    sql_path = tmp_path / "eplusout.sql"
    _create_synthetic_ep_sql(sql_path, room.identifier, face_ids)
    return hb_model, face_ids, sql_path


def test_apply_energy_sql_indoor_hoy_and_airflow(tmp_path):
    hb_model, face_ids, sql_path = _make_hb_room_and_sql(tmp_path)
    bf_model = hb_model_to_butterfly(hb_model, study_type="indoor")

    # Also add an HVAC supply diffuser VelocityInletBC (area = 0.5 m2) belonging to the room
    diffuser_face = Face3D(
        [
            Point3D(2.0, 2.0, 3.0),
            Point3D(2.5, 2.0, 3.0),
            Point3D(2.5, 3.0, 3.0),
            Point3D(2.0, 3.0, 3.0),
        ]
    )
    diffuser_bc = VelocityInletBC(velocity=Vector3D(0.0, 0.0, -1.0), temperature_k=290.0)
    diffuser_bc.lock()  # Verify locked BC is handled safely!
    diffuser = BoundarySurface(
        "hvac_supply_1",
        diffuser_face,
        boundary_condition=diffuser_bc,
        surface_type="Inlet",
        user_data={"hb_parent_room": "Office_Zone_A"},
    )
    bf_model.add_surface(diffuser)

    # July 15 14:00 is HOY = 4680 + 14 = 4694 (diurnal = 5.0 -> T_in[0] = 27.0 C = 300.15 K, T_zone = 25.5 C = 298.65 K)
    report = apply_energy_sql(bf_model, sql_path, hoy=4694, side="auto")

    assert isinstance(report, EnergyCouplingReport)
    assert report.side == "inside"
    assert report.selection_mode == "hoy"
    assert len(report.matched_surfaces) == len(face_ids)
    assert report.temperature_min_k == pytest.approx(27.0 + 273.15, abs=1e-4)
    assert report.temperature_max_k == pytest.approx(27.0 + 0.5 * (len(face_ids) - 1) + 273.15, abs=1e-4)

    # Verify surface temperature mapped onto WallBC & provenance
    by_hb_id = {s.properties.honeybee.hb_identifier: s for s in bf_model.surfaces}
    s0 = by_hb_id[face_ids[0]]
    assert isinstance(s0.boundary_condition, WallBC)
    assert s0.boundary_condition.temperature_k == pytest.approx(300.15, abs=1e-4)
    assert s0.properties.honeybee.energy_surface_key == face_ids[0].upper()
    assert s0.properties.honeybee.energy_convection_h == pytest.approx(3.2, abs=1e-4)

    # Verify Zone Mean Air Temp -> zone props, diffuser inlet temp, opening ambient temp, fluid ref temp
    assert len(report.matched_zones) == 1
    assert bf_model.zones[0].properties.honeybee.energy_mean_air_temp_k == pytest.approx(298.65, abs=1e-4)
    assert bf_model.zones[0].properties.honeybee.energy_relative_humidity_pct == pytest.approx(45.0, abs=1e-4)
    assert bf_model.solver_settings.fluid_properties.reference_temperature_k == pytest.approx(298.65, abs=1e-4)

    # Total Q = 0.245/1.225 + 0.1225/1.225 + 0.05 = 0.35 m3/s
    # Candidate apertures: South_Opening_1 (2.0 m2) + hvac_supply_1 (0.5 m2) = 2.5 m2
    # Expected inlet velocity: v = 0.35 / 2.5 = 0.14 m/s
    assert "hvac_supply_1" in report.applied_airflows
    assert report.applied_airflows["hvac_supply_1"]["velocity_m_s"] == pytest.approx(0.14, abs=1e-4)
    assert diffuser.boundary_condition.velocity.magnitude == pytest.approx(0.14, abs=1e-4)
    assert diffuser.boundary_condition.velocity.z == pytest.approx(-0.14, abs=1e-4)
    assert diffuser.boundary_condition.temperature_k == pytest.approx(298.65, abs=1e-4)

    opening_surf = by_hb_id["South_Opening_1"]
    assert isinstance(opening_surf.boundary_condition, OpeningBC)
    assert opening_surf.boundary_condition.ambient_temperature_k == pytest.approx(298.65, abs=1e-4)
    assert opening_surf.properties.honeybee.energy_inlet_velocity_m_s == pytest.approx(0.14, abs=1e-4)

    # Verify model provenance
    assert bf_model.properties.honeybee.energy_hoy == 4694
    assert bf_model.properties.honeybee.energy_sql_path.endswith("eplusout.sql")
    assert report.to_dict()["type"] == "EnergyCouplingReport"


def test_apply_energy_sql_outdoor_coupled_thermal_timestamp_and_window(tmp_path):
    hb_model, face_ids, sql_path = _make_hb_room_and_sql(tmp_path)
    bf_model = hb_model_to_butterfly(
        hb_model,
        study_type="outdoor",
        use_coupled_thermal=True,
    )

    # Test timestamp selection matching July 15 14:00 (diurnal=5.0 -> T_out[0] = 40.0 C = 313.15 K)
    report_ts = apply_energy_sql(
        bf_model,
        sql_path,
        timestamp=datetime(2023, 7, 15, 14, 0),
        side="auto",
    )
    assert report_ts.side == "outside"
    assert report_ts.selection_mode == "timestamp"
    assert len(report_ts.matched_surfaces) > 0

    by_hb_id = {s.properties.honeybee.hb_identifier: s for s in bf_model.surfaces}
    first_ext_id = [fid for fid in face_ids if fid in by_hb_id][0]
    first_ext_idx = face_ids.index(first_ext_id)
    surf = by_hb_id[first_ext_id]
    assert isinstance(surf.boundary_condition, CoupledThermalBC)
    assert surf.boundary_condition.ambient_temperature_k == pytest.approx(
        30.0 + first_ext_idx + 10.0 + 273.15, abs=1e-4
    )
    assert surf.boundary_condition.heat_transfer_coefficient == pytest.approx(
        12.5 + 0.5 * first_ext_idx, abs=1e-4
    )

    # Test window peak aggregation vs direct sqlite fallback parity
    bf_fb = bf_model.duplicate()
    rep_lb = apply_energy_sql(bf_model, sql_path, window=(4680, 4703), aggregation="peak")
    rep_fb = apply_energy_sql(
        bf_fb,
        sql_path,
        window=(4680, 4703),
        aggregation="peak",
        use_sqlite_fallback=True,
    )
    assert rep_lb.matched_surfaces == pytest.approx(rep_fb.matched_surfaces)
    assert rep_lb.matched_convection_surfaces == pytest.approx(rep_fb.matched_convection_surfaces)


def test_apply_energy_sql_convert_openings_to_inlet(tmp_path):
    hb_model, _face_ids, sql_path = _make_hb_room_and_sql(tmp_path)
    bf_model = hb_model_to_butterfly(hb_model, study_type="indoor")

    report = apply_energy_sql(
        bf_model,
        sql_path,
        hoy=4694,
        convert_openings_to_inlet=True,
    )
    by_hb_id = {s.properties.honeybee.hb_identifier: s for s in bf_model.surfaces}
    ap_surf = by_hb_id["South_Opening_1"]
    # Q = 0.35 m3/s, single aperture area = 2.0 m2 -> v = 0.175 m/s
    assert isinstance(ap_surf.boundary_condition, VelocityInletBC)
    assert ap_surf.boundary_condition.velocity.magnitude == pytest.approx(0.175, abs=1e-4)
    assert report.applied_airflows[ap_surf.identifier]["bc_type"] == "VelocityInletBC"
