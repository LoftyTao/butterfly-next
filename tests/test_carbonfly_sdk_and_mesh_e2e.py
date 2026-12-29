# coding: utf-8
"""Cross-package E2E tests for Butterfly-Next Carbonfly SDK and OpenFOAM Mesh Inspection.

Verifies the complete integration chain across ALL monorepo packages:
    honeybee.room.Room
    -> butterfly-honeybee (hb_model_to_butterfly)
    -> butterfly-core (Model, BoundarySurface, MeshSettings)
    -> butterfly-carbonfly (create_lod0_manikin, physiology, model.properties.carbonfly,
                            model.to_carbonfly_case, run_carbonfly_case,
                            postprocess_carbonfly_case, 7-standard IAQ, Gagge awake & sleep,
                            to_ladybug_data_collection)
    -> butterfly-schema (strict Pydantic v2 butterfly_schema.model.Model validation)
    -> butterfly-openfoam (FoamFile, blockMesh, run_check_mesh(write_sets=True),
                           read_poly_mesh, PolyMesh.slice_mesh, PolyMesh.compute_cell_centers)
    -> live WSL2 OpenFOAM Foundation v13 (`foamRun -solver multicomponentFluid` + `foamPostProcess`)
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
from honeybee.model import Model as HBModel
from honeybee.room import Room as HBRoom
from ladybug.datacollection import BaseCollection
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

import butterfly_carbonfly  # noqa: F401 - triggers LBT auto-extension
import butterfly_honeybee  # noqa: F401 - triggers LBT auto-extension
import butterfly_openfoam  # noqa: F401 - triggers LBT auto-extension
from butterfly.boundarycondition import PressureOutletBC, VelocityInletBC, WallBC
from butterfly.mesh import BlockMeshSettings, MeshSettings, SnappyHexMeshSettings
from butterfly.model import Model as CoreModel
from butterfly_carbonfly import (
    ManikinSpec,
    air_exchange_rate_maas1995,
    bsa_du_bois,
    check_carbonfly_solver,
    co2_generation_rate,
    create_lod0_manikin,
    evaluate_co2_iaq,
    evaluate_probe_result_iaq,
    evaluate_spatial_gagge,
    postprocess_carbonfly_case,
    run_carbonfly_case,
    to_ladybug_data_collection,
    wind_pressure_en1991,
)
from butterfly_honeybee import hb_model_to_butterfly
from butterfly_openfoam.foamfile import FoamFile
from butterfly_openfoam.meshing import run_check_mesh, run_meshing
from butterfly_openfoam.polymesh import read_poly_mesh
from butterfly_openfoam.wsl import WSLConfig
from butterfly_schema.model import Model as SchemaModel


def _require_wsl_multicomponent() -> None:
    status = check_carbonfly_solver()
    if not status["wsl_available"] or not status["multicomponent_available"]:
        pytest.skip(f"WSL2 OpenFOAM v13 multicomponentFluid unavailable: {status}")


def _assign_box_face_bcs(bf_model: CoreModel, lx: float, ly: float, lz: float) -> None:
    """Assign inlet (xmin), outlet (xmax), warm body wall (ymin), and room walls onto HB faces."""
    tol = 1e-3
    assigned = set()
    for surf in bf_model.surfaces:
        c = surf.geometry.center
        if abs(c.x - 0.0) < tol:
            surf.boundary_condition = VelocityInletBC(
                velocity=Vector3D(0.4, 0.0, 0.0),
                temperature_k=294.15,
                co2_ppm=450.0,
            )
            surf.surface_type = "Inlet"
            surf.properties.carbonfly.role = "inlet"
            assigned.add("xmin")
        elif abs(c.x - lx) < tol:
            surf.boundary_condition = PressureOutletBC(
                gauge_pressure=0.0,
                temperature_k=295.15,
                co2_ppm=450.0,
            )
            surf.surface_type = "Outlet"
            surf.properties.carbonfly.role = "outlet"
            assigned.add("xmax")
        elif abs(c.y - 0.0) < tol:
            surf.boundary_condition = WallBC(temperature_k=305.15, emissivity=0.98)
            surf.surface_type = "Wall"
            surf.properties.carbonfly.role = "body"
            assigned.add("ymin")
        elif abs(c.y - ly) < tol:
            surf.boundary_condition = WallBC(temperature_k=295.15, emissivity=0.9)
            surf.surface_type = "Wall"
            assigned.add("ymax")
        elif abs(c.z - 0.0) < tol:
            surf.boundary_condition = WallBC(temperature_k=295.15, emissivity=0.9)
            surf.surface_type = "Floor"
            assigned.add("zmin")
        elif abs(c.z - lz) < tol:
            surf.boundary_condition = WallBC(temperature_k=295.15, emissivity=0.9)
            surf.surface_type = "Roof"
            assigned.add("zmax")
    assert assigned == {"xmin", "xmax", "ymin", "ymax", "zmin", "zmax"}, (
        f"Expected all 6 room faces assigned, got {sorted(assigned)}"
    )


def test_honeybee_to_carbonfly_schema_and_of13_case_pure_python(tmp_path: Path) -> None:
    """Pure-Python E2E: Honeybee Room -> butterfly-honeybee -> LOD0 manikin -> Carbonfly -> Schema -> OF13 case."""
    # 1. Verify Carbonfly physiology & natural ventilation utilities
    bsa = bsa_du_bois(height_cm=175.0, weight_kg=70.0)
    assert 1.7 < bsa < 2.0

    co2_info = co2_generation_rate(age=30, met=1.2, gender="average")
    assert co2_info["co2_l_s"] > 0.003
    assert 25000.0 < co2_info["exhale_co2_ppm"] < 60000.0

    q_win = air_exchange_rate_maas1995(
        window_area_eff_m2=1.2,
        wind_speed_m_s=2.0,
        window_height_m=1.2,
        delta_temp_k=5.0,
    )
    assert q_win > 0.0

    wind_p = wind_pressure_en1991(
        terrain_category=2,
        height_m=10.0,
        wind_speed_vb0_m_s=4.0,
        zone="D",
        h_to_d=1.0,
    )
    assert wind_p["we_pa"] > 0.0

    # 2. Build a Honeybee Room and convert via butterfly-honeybee
    hb_room = HBRoom.from_box("office_room", width=5.0, depth=4.0, height=3.0)
    hb_model = HBModel("office_hb_model", rooms=[hb_room])

    bf_model = hb_model_to_butterfly(hb_model, study_type="indoor")
    assert bf_model.study_type == "indoor"
    assert len(bf_model.surfaces) == 6
    assert bf_model.properties.honeybee.hb_model_identifier == "office_hb_model"

    _assign_box_face_bcs(bf_model, 5.0, 4.0, 3.0)

    # 3. Generate a CAD-agnostic LOD0 manikin and attach to the Butterfly Model
    manikin_spec = ManikinSpec(
        identifier="occupant_1",
        base_point=(2.5, 2.0, 0.0),
        height=1.75,
        width=0.42,
        activity="light",
        angle_deg=90.0,
        exhale_co2_ppm=38000.0,
    )
    manikin = create_lod0_manikin(manikin_spec)
    assert len(manikin.body_surfaces) == 9
    assert manikin.mouth_surface.identifier == "occupant_1_mouth"
    assert manikin.mouth_area_m2 > 0.0
    assert manikin.breathing_velocity_m_s > 0.0

    for surf in manikin.surfaces:
        bf_model.add_surface(surf)
    assert len(bf_model.surfaces) == 6 + len(manikin.surfaces)

    # 4. Configure model.properties.carbonfly & mesh settings
    bf_model.mesh_settings = MeshSettings(
        backend="snappyHexMesh",
        block_mesh=BlockMeshSettings(
            min_point=Point3D(-0.2, -0.2, -0.2),
            max_point=Point3D(5.2, 4.2, 3.2),
            cell_size=0.25,
        ),
        snappy_hex_mesh=SnappyHexMeshSettings(location_in_mesh=Point3D(1.0, 1.0, 1.5)),
    )

    cf = bf_model.properties.carbonfly
    cf.simulation_mode = "steady"
    cf.solver_mode = "multicomponent"
    cf.ambient_co2_ppm = 420.0
    cf.ambient_temperature_k = 295.15
    cf.turbulence_model = "RNGkEpsilon"
    cf.radiation.enabled = True
    cf.radiation.model = "P1"
    cf.end_time = 200.0
    cf.delta_t = 1.0
    cf.write_interval = 200.0
    cf.manikins = [manikin.spec]

    # 5. Serialize to .bfjson and strictly validate against butterfly_schema.model.Model
    bfjson_path = Path(bf_model.to_bfjson(tmp_path / "serialized"))
    assert bfjson_path.is_file()

    raw_payload = json.loads(bfjson_path.read_text(encoding="utf-8"))
    schema_model = SchemaModel.model_validate(raw_payload)
    assert schema_model.identifier == bf_model.identifier
    assert schema_model.properties.carbonfly is not None
    assert schema_model.properties.carbonfly.solver_mode == "multicomponent"
    assert schema_model.properties.carbonfly.radiation.enabled is True
    assert schema_model.properties.carbonfly.radiation.model == "P1"
    assert len(schema_model.properties.carbonfly.manikins) == 1
    assert schema_model.properties.carbonfly.manikins[0].identifier == "occupant_1"

    roundtripped = CoreModel.from_bfjson(str(bfjson_path))
    assert len(roundtripped.surfaces) == len(bf_model.surfaces)
    assert roundtripped.properties.carbonfly.ambient_co2_ppm == pytest.approx(420.0)
    assert len(roundtripped.properties.carbonfly.manikins) == 1

    # 6. Write OpenFOAM Foundation v13 multicomponentFluid case via model.to_carbonfly_case()
    case_dir = Path(roundtripped.to_carbonfly_case(tmp_path / "of13_carbonfly_case"))

    # Verify controlDict
    ctrl_path = case_dir / "system" / "controlDict"
    assert ctrl_path.is_file()
    ctrl_file = FoamFile.from_file(ctrl_path)
    assert ctrl_file.data["solver"] == "multicomponentFluid"

    # Verify constant/physicalProperties (multicomponentMixture + species (air CO2))
    phys_path = case_dir / "constant" / "physicalProperties"
    assert phys_path.is_file()
    phys_text = phys_path.read_text(encoding="utf-8")
    assert "multicomponentMixture" in phys_text
    assert "species" in phys_text
    assert "air" in phys_text and "CO2" in phys_text
    phys_file = FoamFile.from_file(phys_path)
    assert phys_file.data["thermoType"]["mixture"] == "multicomponentMixture"
    species_list = list(phys_file.data["species"])
    assert species_list == ["air", "CO2"]

    # Verify 0/ fields & P1 radiation files
    for rel in (
        "0/CO2",
        "0/air",
        "0/G",
        "0/T",
        "0/U",
        "constant/radiationProperties",
        "constant/fvModels",
    ):
        assert (case_dir / rel).is_file(), f"Missing expected OF13 Carbonfly file: {rel}"

    rad_file = FoamFile.from_file(case_dir / "constant" / "radiationProperties")
    assert rad_file.data["radiationModel"] == "P1"

    co2_file = FoamFile.from_file(case_dir / "0" / "CO2")
    assert "occupant_1_mouth" in co2_file.data["boundaryField"]
    assert "occupant_1_body_top" in co2_file.data["boundaryField"]

    air_file = FoamFile.from_file(case_dir / "0" / "air")
    assert "occupant_1_mouth" in air_file.data["boundaryField"]

    g_file = FoamFile.from_file(case_dir / "0" / "G")
    assert "occupant_1_mouth" in g_file.data["boundaryField"]


@pytest.mark.wsl_live
def test_carbonfly_live_wsl2_mesh_inspection_multicomponent_iaq_comfort_e2e(
    tmp_path: Path,
) -> None:
    """Live WSL2 OF13 E2E: HB Room -> blockMesh -> checkMesh -> PolyMesh slice/centers -> multicomponentFluid -> IAQ/Gagge/LB DataCollection."""
    _require_wsl_multicomponent()

    # 1. Build a clean ventilated indoor room via Honeybee -> butterfly-honeybee
    lx, ly, lz = 3.0, 2.0, 2.0
    nx, ny, nz = 6, 4, 4
    expected_cells = nx * ny * nz

    hb_room = HBRoom.from_box("vent_office", width=lx, depth=ly, height=lz)
    bf_model = hb_model_to_butterfly(
        HBModel("vent_office_hb", rooms=[hb_room]),
        study_type="indoor",
    )
    _assign_box_face_bcs(bf_model, lx, ly, lz)

    bf_model.mesh_settings = MeshSettings(
        backend="blockMesh",
        block_mesh=BlockMeshSettings(
            min_point=Point3D(0.0, 0.0, 0.0),
            max_point=Point3D(lx, ly, lz),
            n_cells=(nx, ny, nz),
        ),
    )

    cf = bf_model.properties.carbonfly
    cf.simulation_mode = "steady"
    cf.solver_mode = "multicomponent"
    cf.ambient_co2_ppm = 480.0
    cf.ambient_temperature_k = 295.15
    cf.turbulence_model = "RNGkEpsilon"
    cf.radiation.enabled = True
    cf.radiation.model = "P1"
    cf.end_time = 100.0
    cf.delta_t = 1.0
    cf.write_interval = 100.0

    # Strict schema check before running live WSL2
    SchemaModel.model_validate(bf_model.to_dict())

    # 2. Write OpenFOAM v13 multicomponentFluid case
    case_dir = Path(bf_model.to_carbonfly_case(tmp_path / "live_cf_mesh_case"))
    cfg = WSLConfig(stage_to_linux=True)

    # 3. Run live blockMesh + live checkMesh(write_sets=True)
    run_meshing(
        case_dir,
        backend="blockMesh",
        run_check_mesh=False,
        config=cfg,
        cleanup_staged=True,
        timeout=120.0,
    )
    cm_report = run_check_mesh(
        case_dir,
        dialect="foundation_v13",
        config=cfg,
        write_sets=True,
        cleanup_staged=True,
        timeout=120.0,
    )
    assert cm_report["type"] == "CheckMeshResult"
    assert cm_report["quality"]["passed"] is True
    assert cm_report["quality"]["n_cells"] == expected_cells
    assert cm_report["log_file"] is not None and Path(cm_report["log_file"]).is_file()

    # 4. Pure-Python polyMesh inspection: read_poly_mesh + slice_mesh + compute_cell_centers
    pm = read_poly_mesh(case_dir)
    assert pm.n_cells == expected_cells
    assert len(pm.patches) == 6
    assert pm.n_internal_faces > 0

    sliced = pm.slice_mesh(origin=(1.5, 1.0, 1.0), normal=(0.0, 0.0, 1.0))
    assert sliced["n_cut_faces"] > 0
    assert sliced["n_edges"] > 0
    assert len(sliced["vertices"]) > 0
    assert len(sliced["faces"]) > 0
    assert len(sliced["edges"]) == sliced["n_edges"]

    centers, truncated = pm.compute_cell_centers()
    assert truncated is False
    assert len(centers) == expected_cells
    for cx, cy, cz in centers:
        assert 0.0 < cx < lx
        assert 0.0 < cy < ly
        assert 0.0 < cz < lz

    # 5. Run live WSL2 OpenFOAM v13 `foamRun -solver multicomponentFluid`
    solver_res, residuals = run_carbonfly_case(
        case_dir,
        run_mesh=False,
        config=cfg,
        cleanup_staged=True,
        timeout=180.0,
        check=False,
    )
    assert solver_res.ok, (
        f"foamRun -solver multicomponentFluid failed (rc={solver_res.returncode}):\n"
        f"{solver_res.stdout[-2000:]}\n{solver_res.stderr[-1000:]}"
    )
    assert (case_dir / "100" / "CO2").is_file()
    assert (case_dir / "100" / "air").is_file()
    assert (case_dir / "100" / "T").is_file()
    assert (case_dir / "100" / "U").is_file()
    assert (case_dir / "100" / "G").is_file()
    assert len(residuals) >= 1

    # 6. Decoupled live WSL2 post-processing (`foamPostProcess`) + IAQ + Gagge + Ladybug DataCollection
    probe_pts = [
        (0.5, 1.0, 1.0),
        (1.5, 1.0, 1.0),
        (2.5, 1.0, 1.0),
        (50.0, 50.0, 50.0),  # out-of-domain point -> must remain None / NaN at index 3
    ]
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
        position="sitting",
        config=cfg,
    )

    co2_ppm = pp["co2_ppm"]
    assert co2_ppm is not None and len(co2_ppm) == 4
    for idx in (0, 1, 2):
        assert co2_ppm[idx] is not None and math.isfinite(co2_ppm[idx])
        assert 380.0 < co2_ppm[idx] < 650.0
    assert co2_ppm[3] is None

    # Assert EN, UBA, and SS IAQ standards (with 1:1 None preservation)
    iaq_en = pp["iaq"]
    iaq_uba = evaluate_probe_result_iaq(
        pp["probe_result"],
        standard="UBA",
        outdoor_co2_ppm=400.0,
        field="CO2",
        mass_fraction_input=True,
    )
    iaq_ss = evaluate_co2_iaq(co2_ppm, standard="SS", outdoor_co2_ppm=400.0)

    for iaq_res, expected_std in ((iaq_en, "EN"), (iaq_uba, "UBA"), (iaq_ss, "SS")):
        assert iaq_res is not None
        assert iaq_res.standard == expected_std
        assert iaq_res.n_valid == 3 and iaq_res.n_missing == 1
        assert iaq_res.category_codes[3] is None
        assert iaq_res.category_labels[3] is None
        assert all(iaq_res.category_codes[i] is not None for i in (0, 1, 2))
        assert sum(iaq_res.category_fractions.values()) == pytest.approx(100.0, abs=1e-2)

    # Assert Gagge two-node comfort: awake (sitting) AND sleep (Yan et al. 2022)
    comfort_awake = pp["comfort"]
    assert comfort_awake is not None
    assert comfort_awake["mode"] == "awake"
    assert comfort_awake["n_valid"] == 3 and comfort_awake["n_missing"] == 1
    assert comfort_awake["set_c"][3] is None
    assert comfort_awake["pmv_gagge"][3] is None
    for idx in (0, 1, 2):
        assert 15.0 < comfort_awake["set_c"][idx] < 35.0
        assert 35.0 < comfort_awake["t_core_c"][idx] < 39.0
        assert 28.0 < comfort_awake["t_skin_c"][idx] < 38.0
        assert comfort_awake["pmv_gagge"][idx] is not None

    comfort_sleep = evaluate_spatial_gagge(
        pp["probe_result"],
        rh=50.0,
        clo=0.5,
        position="sleeping",
        quilt_thickness_cm=1.76,
    )
    assert comfort_sleep["mode"] == "sleep"
    assert comfort_sleep["n_valid"] == 3 and comfort_sleep["n_missing"] == 1
    assert comfort_sleep["set_c"][3] is None
    for idx in (0, 1, 2):
        assert 15.0 < comfort_sleep["set_c"][idx] < 40.0
        assert 35.0 < comfort_sleep["t_core_c"][idx] < 39.0
        assert 28.0 < comfort_sleep["t_skin_c"][idx] < 38.0

    # Assert Ladybug DataCollection creation with 1:1 NaN index alignment
    co2_dc = to_ladybug_data_collection(
        co2_ppm,
        "CO2 Concentration",
        "ppm",
        metadata={"source": "butterfly-carbonfly", "standard": "EN"},
    )
    set_dc = to_ladybug_data_collection(
        comfort_awake["set_c"],
        "Standard Effective Temperature",
        "C",
        metadata={"mode": "awake"},
    )
    assert isinstance(co2_dc, BaseCollection)
    assert isinstance(set_dc, BaseCollection)
    assert len(co2_dc.values) == 4 and len(set_dc.values) == 4
    assert co2_dc.header.unit == "ppm"
    assert set_dc.header.unit == "C"
    assert all(math.isfinite(co2_dc.values[i]) for i in (0, 1, 2))
    assert math.isnan(co2_dc.values[3])
    assert all(math.isfinite(set_dc.values[i]) for i in (0, 1, 2))
    assert math.isnan(set_dc.values[3])
