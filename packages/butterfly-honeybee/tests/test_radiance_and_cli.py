# coding: utf-8
"""Tests for HB-Radiance coupling, spatial UTCI/PMV comfort, and Click CLI."""
from __future__ import annotations

import json
import math
from types import SimpleNamespace

import pytest
from click.testing import CliRunner
from honeybee.model import Model as HBModel
from honeybee.room import Room
from honeybee_radiance.sensorgrid import SensorGrid
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from butterfly.boundarycondition import WallBC
from butterfly.cli import main as butterfly_cli_main
from butterfly.model import Model
from butterfly.result import ProbeResult
from butterfly.surface import BoundarySurface
from butterfly_honeybee.cli import honeybee as honeybee_cli
from butterfly_honeybee.radiance import (
    apply_radiance_solar_flux,
    calc_draught_rate,
    calc_pmv_ppd,
    calc_utci,
    compute_spatial_pmv,
    compute_spatial_utci,
    probe_cloud_from_pts,
    probe_cloud_from_sensor_grid,
    read_radiance_results,
    specific_humidity_to_rh_pct,
)


def test_probe_cloud_from_sensor_grid_and_pts(tmp_path):
    face = Face3D.from_rectangle(4.0, 2.0)
    sg = SensorGrid.from_face3d("Pedestrian_Grid", [face], x_dim=2.0, y_dim=1.0)
    cloud = probe_cloud_from_sensor_grid(sg, fields=("U", "T", "w"))
    assert len(cloud.points) == sg.count
    assert cloud.mesh is not None
    assert cloud.user_data["hb_sensor_grid_identifier"] == "Pedestrian_Grid"
    assert len(cloud.user_data["hb_sensor_directions"]) == sg.count

    # Write a real .pts file and verify 1:1 indexing
    pts_file = tmp_path / "pedestrian.pts"
    pts_file.write_text(
        "# Radiance sensor grid\n"
        "1.0 2.0 1.5 0 0 1\n"
        "\n"
        "3.0 2.0 1.5 0 0 1\n"
        "5.0 4.0 1.5 0 1 0\n",
        encoding="utf-8",
    )
    pts_cloud = probe_cloud_from_pts(pts_file, identifier="rad_ped", fields=("U", "T"))
    assert pts_cloud.identifier == "rad_ped"
    assert len(pts_cloud.points) == 3
    assert pts_cloud.points[0] == Point3D(1.0, 2.0, 1.5)
    assert pts_cloud.points[2] == Point3D(5.0, 4.0, 1.5)
    assert pts_cloud.user_data["hb_sensor_directions"][2] == [0.0, 1.0, 0.0]


def test_read_radiance_results_single_and_matrix(tmp_path):
    # Single-column .res file with Radiance header
    res_file = tmp_path / "irradiance.res"
    res_file.write_text(
        "#?RADIANCE\n"
        "FORMAT=ascii\n"
        "\n"
        "450.5\n"
        "620.0\n"
        "125.25\n",
        encoding="utf-8",
    )
    vals = read_radiance_results(res_file)
    assert vals == pytest.approx([450.5, 620.0, 125.25])

    # Multi-column annual .ill matrix (3 sensors x 4 hours)
    ill_file = tmp_path / "annual.ill"
    ill_file.write_text(
        "100.0 200.0 800.0 400.0\n"
        "50.0  150.0 500.0 300.0\n"
        "0.0   100.0 300.0 200.0\n",
        encoding="utf-8",
    )
    assert read_radiance_results(ill_file, hoy=2) == pytest.approx([800.0, 500.0, 300.0])
    assert read_radiance_results(ill_file, aggregation="mean") == pytest.approx([375.0, 250.0, 150.0])
    assert read_radiance_results(ill_file, aggregation="max") == pytest.approx([800.0, 500.0, 300.0])
    assert read_radiance_results(ill_file, aggregation="sum") == pytest.approx([1500.0, 1000.0, 600.0])


def test_apply_radiance_solar_flux_and_umcf_hook():
    f1 = Face3D.from_rectangle(4.0, 3.0)
    f2 = Face3D.from_rectangle(4.0, 3.0)
    bc1 = WallBC(no_slip=True, solar_absorptance=0.6)
    bc1.lock()
    s1 = BoundarySurface("south_facade", f1, bc1, user_data={"hb_identifier": "Bldg_South_Face"})
    s2 = BoundarySurface("north_facade", f2, WallBC(no_slip=True, solar_absorptance=0.8))
    model = Model("solar_test", surfaces=[s1, s2], study_type="outdoor")

    # Test real butterfly_umcf integration when loaded (or mock fallback if absent)
    if not hasattr(model.properties, "umcf"):
        mock_solar_load = SimpleNamespace(solar_load_model="none", loads={})
        model.properties._umcf = SimpleNamespace(solar_load=mock_solar_load)
        model.properties.umcf = model.properties._umcf

    report = apply_radiance_solar_flux(
        model,
        {
            "BLDG_SOUTH_FACE": [700.0, 900.0],  # mean = 800 W/m2 -> q = 0.6 * 800 = 480 W/m2
        },
        source="south.ill",
        hoy=4380,
    )
    assert report.matched_surfaces["south_facade"] == pytest.approx(480.0)
    assert report.incident_irradiance_w_m2["south_facade"] == pytest.approx(800.0)
    assert "north_facade" in report.unmatched_surfaces
    assert s1.boundary_condition.heat_flux_w_m2 == pytest.approx(480.0)
    assert s1.properties.honeybee.radiance_irradiance_w_m2 == pytest.approx(800.0)
    assert model.properties.honeybee.radiance_irradiance_source == "south.ill"
    assert model.properties.honeybee.radiance_hoy == 4380

    # Verify UMCF solar_load updated cleanly (works with real SolarLoadEntry or dict)
    assert report.umcf_updated is True
    solar_load = model.properties.umcf.solar_load
    assert solar_load.solar_load_model == "metadata"
    assert "rad_south_facade" in solar_load.loads
    entry = solar_load.loads["rad_south_facade"]
    entry_vals = entry["values"] if isinstance(entry, dict) else entry.values
    assert list(entry_vals) == [pytest.approx(480.0)]


def test_spatial_utci_benchmark_and_nan_safety():
    # Official Bröde (2012) UTCI reference checks:
    # Neutral: Ta=20 C, Tr=20 C, v10m=0.5 m/s, RH=50% -> UTCI ~ 19.6 C
    u_neutral = calc_utci(20.0, 20.0, 0.5, 50.0)
    assert 19.0 <= u_neutral <= 20.5

    # Hot sunny: Ta=35 C, Tr=55 C, v10m=1.0 m/s, RH=50% -> Strong/Very Strong Heat Stress (>38 C)
    u_hot = calc_utci(35.0, 55.0, 1.0, 50.0)
    assert u_hot > 38.0

    # Cold windy: Ta=-5 C, Tr=-5 C, v10m=10.0 m/s, RH=50% -> Strong Cold Stress (<-15 C)
    u_cold = calc_utci(-5.0, -5.0, 10.0, 50.0)
    assert u_cold < -15.0

    # Psychrometric w -> RH% at 25 C: w ~ 0.010 kg/kg -> RH ~ 50%
    rh_est = specific_humidity_to_rh_pct(0.010, 25.0)
    assert 48.0 <= rh_est <= 53.0

    pts = [Point3D(0, 0, 1.1), Point3D(1, 0, 1.1), Point3D(2, 0, 1.1)]
    probe_res = ProbeResult(
        identifier="outdoor_grid",
        points=pts,
        fields={
            "U": [[1.0, 0.0, 0.0], [float("nan"), float("nan"), float("nan")], [3.0, 0.0, 0.0]],
            "T": [308.15, float("nan"), 293.15],  # 35 C, NaN, 20 C
            "w": [0.018, float("nan"), 0.0073],
        },
    )
    utci_res = compute_spatial_utci(probe_res, mrt_c=[52.0, 40.0, 22.0])
    assert len(utci_res.utci_c) == 3
    assert utci_res.utci_c[0] is not None and utci_res.utci_c[0] > 36.0
    assert utci_res.utci_c[1] is None
    assert utci_res.thermal_stress_categories[1] == "Unknown"
    assert utci_res.utci_c[2] is not None and 12.0 <= utci_res.utci_c[2] <= 24.0
    assert utci_res.to_dict()["utci_c"][1] is None


def test_spatial_pmv_benchmark_draught_and_nan_safety():
    # ISO 7730 benchmark: Ta=22 C, Tr=22 C, v=0.1 m/s, RH=50%, met=1.2, clo=1.0 -> PMV ~ 0.04, PPD ~ 5%
    pmv_neut, ppd_neut = calc_pmv_ppd(22.0, 22.0, 0.1, 50.0, met=1.2, clo=1.0)
    assert abs(pmv_neut) < 0.15
    assert 5.0 <= ppd_neut <= 6.0

    # Cool condition: Ta=18 C, Tr=18 C, v=0.15 m/s, RH=50%, met=1.1, clo=0.7 -> PMV < -1.0
    pmv_cool, ppd_cool = calc_pmv_ppd(18.0, 18.0, 0.15, 50.0, met=1.1, clo=0.7)
    assert pmv_cool < -1.0
    assert ppd_cool > 25.0

    # Draught rate: v <= 0.05 -> 0%; v=0.3 m/s at 21 C, Tu=40% -> noticeable draught (>15%)
    assert calc_draught_rate(21.0, 0.04, 40.0) == 0.0
    assert calc_draught_rate(21.0, 0.30, 40.0) > 15.0

    pts = [Point3D(1, 1, 1.1), Point3D(2, 1, 1.1), Point3D(3, 1, 1.1)]
    probe_res = ProbeResult(
        identifier="indoor_grid",
        points=pts,
        fields={
            "U": [[0.08, 0.0, 0.0], [None, None, None], [0.45, 0.0, 0.0]],
            "T": [296.15, None, 293.15],  # 23 C, None, 20 C
            "k": [0.001, None, 0.02],
        },
    )
    pmv_res = compute_spatial_pmv(probe_res, mrt_c=23.0, rh_pct=50.0, met=1.1, clo=0.7)
    assert len(pmv_res.pmv) == 3
    assert pmv_res.pmv[0] is not None and abs(pmv_res.pmv[0]) < 0.5
    assert pmv_res.pmv[1] is None
    assert pmv_res.ppd[1] is None
    assert pmv_res.draught_rate[1] is None
    assert pmv_res.comfort_categories[1] == "Unknown"
    assert pmv_res.draught_rate[2] is not None and pmv_res.draught_rate[2] > 15.0
    assert pmv_res.to_dict()["type"] == "SpatialPMVResult"


def test_cli_end_to_end_subcommands(tmp_path):
    runner = CliRunner()

    # Verify `butterfly honeybee` is registered on core `butterfly` CLI
    assert "honeybee" in butterfly_cli_main.commands
    res_help = runner.invoke(butterfly_cli_main, ["honeybee", "--help"])
    assert res_help.exit_code == 0
    for sub in ("from-hbjson", "apply-energy-sql", "apply-radiance", "compute-utci", "compute-pmv"):
        assert sub in res_help.output

    # 1. Create HBJSON & run `butterfly honeybee from-hbjson`
    room = Room.from_box("CLI_Room", 4.0, 4.0, 3.0)
    hb_model = HBModel("CLI_Model", rooms=[room])
    hbjson_path = hb_model.to_hbjson(name="cli_model", folder=str(tmp_path))
    bfjson_path = tmp_path / "cli_model.bfjson"

    res_conv = runner.invoke(
        butterfly_cli_main,
        ["honeybee", "from-hbjson", hbjson_path, "-m", "indoor", "-f", str(bfjson_path)],
    )
    assert res_conv.exit_code == 0, res_conv.output
    bf_loaded = Model.from_bfjson(str(bfjson_path))
    assert bf_loaded.properties.honeybee.hb_model_identifier == "CLI_Model"

    # 2. Run `apply-energy-sql` using synthetic SQLite DB
    from tests.test_energy import _create_synthetic_ep_sql

    sql_path = tmp_path / "cli_eplus.sql"
    _create_synthetic_ep_sql(sql_path, room.identifier, [f.identifier for f in room.faces])
    coupled_bfjson = tmp_path / "coupled.bfjson"
    report_json = tmp_path / "energy_report.json"

    res_en = runner.invoke(
        honeybee_cli,
        [
            "apply-energy-sql",
            str(bfjson_path),
            str(sql_path),
            "--hoy",
            "4694",
            "--report-file",
            str(report_json),
            "-f",
            str(coupled_bfjson),
        ],
    )
    assert res_en.exit_code == 0, res_en.output
    rep_data = json.loads(report_json.read_text(encoding="utf-8"))
    assert len(rep_data["matched_surfaces"]) == len(room.faces)

    # 3. Run `apply-radiance` with JSON irradiance map
    irrad_json = tmp_path / "irrad.json"
    target_face_id = room.faces[0].identifier
    irrad_json.write_text(json.dumps({target_face_id: 500.0}), encoding="utf-8")
    solar_bfjson = tmp_path / "solar.bfjson"

    res_rad = runner.invoke(
        honeybee_cli,
        ["apply-radiance", str(coupled_bfjson), str(irrad_json), "-f", str(solar_bfjson)],
    )
    assert res_rad.exit_code == 0, res_rad.output
    solar_model = Model.from_bfjson(str(solar_bfjson))
    matched_s = [
        s for s in solar_model.surfaces
        if s.properties.honeybee.hb_identifier == target_face_id
    ][0]
    assert matched_s.boundary_condition.heat_flux_w_m2 is not None
    assert matched_s.boundary_condition.heat_flux_w_m2 > 0.0

    # 4. Run `compute-utci` and `compute-pmv` on ProbeResult JSON
    probe_json = tmp_path / "probe_res.json"
    probe_res = ProbeResult(
        identifier="cli_probe",
        points=[Point3D(1.0, 1.0, 1.1), Point3D(2.0, 2.0, 1.1)],
        fields={"U": [[1.2, 0.0, 0.0], [0.1, 0.0, 0.0]], "T": [298.15, 295.15]},
    )
    probe_json.write_text(json.dumps(probe_res.to_dict()), encoding="utf-8")

    utci_out = tmp_path / "utci.json"
    res_utci = runner.invoke(
        honeybee_cli,
        ["compute-utci", str(probe_json), "--mrt", "35.0", "--rh", "50.0", "-f", str(utci_out)],
    )
    assert res_utci.exit_code == 0, res_utci.output
    utci_data = json.loads(utci_out.read_text(encoding="utf-8"))
    assert utci_data["type"] == "SpatialUTCIResult"
    assert len(utci_data["utci_c"]) == 2

    pmv_out = tmp_path / "pmv.json"
    res_pmv = runner.invoke(
        honeybee_cli,
        ["compute-pmv", str(probe_json), "--mrt", "22.0", "--rh", "50.0", "-f", str(pmv_out)],
    )
    assert res_pmv.exit_code == 0, res_pmv.output
    pmv_data = json.loads(pmv_out.read_text(encoding="utf-8"))
    assert pmv_data["type"] == "SpatialPMVResult"
    assert len(pmv_data["pmv"]) == 2

    # 5. Run `apply-radiance` with an annual .ill matrix + --surface-id + --hoy
    ill_path = tmp_path / "facade_annual.ill"
    ill_path.write_text("100.0 900.0\n200.0 700.0\n", encoding="utf-8")
    solar_ill_bfjson = tmp_path / "solar_ill.bfjson"
    res_ill = runner.invoke(
        honeybee_cli,
        [
            "apply-radiance",
            str(coupled_bfjson),
            str(ill_path),
            "--surface-id",
            target_face_id,
            "--hoy",
            "1",
            "-f",
            str(solar_ill_bfjson),
        ],
    )
    assert res_ill.exit_code == 0, res_ill.output
    solar_ill_model = Model.from_bfjson(str(solar_ill_bfjson))
    matched_ill = [
        s for s in solar_ill_model.surfaces
        if s.properties.honeybee.hb_identifier == target_face_id
    ][0]
    # Mean at hoy=1 is (900 + 700)/2 = 800 W/m2
    assert matched_ill.properties.honeybee.radiance_irradiance_w_m2 == pytest.approx(800.0)

    # 6. Run `compute-utci` with per-sensor --mrt-file (.res)
    mrt_res_file = tmp_path / "mrt.res"
    mrt_res_file.write_text("42.0\n28.0\n", encoding="utf-8")
    utci_mrt_out = tmp_path / "utci_mrt.json"
    res_utci_mrt = runner.invoke(
        honeybee_cli,
        ["compute-utci", str(probe_json), "--mrt-file", str(mrt_res_file), "-f", str(utci_mrt_out)],
    )
    assert res_utci_mrt.exit_code == 0, res_utci_mrt.output
    utci_mrt_data = json.loads(utci_mrt_out.read_text(encoding="utf-8"))
    assert utci_mrt_data["mrt_c"] == pytest.approx([42.0, 28.0])
    assert utci_mrt_data["utci_c"][0] > utci_mrt_data["utci_c"][1]
