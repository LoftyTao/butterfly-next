"""Unit tests for properties schema parity, OpenFOAM v13 writer modes, and Click CLI."""
from __future__ import annotations

import json
from pathlib import Path
import re
from click.testing import CliRunner
import pytest

import butterfly
import butterfly_carbonfly
from butterfly.boundarycondition import (
    EmptyBC,
    HumanRespirationBC,
    OpeningBC,
    PressureOutletBC,
    RecirculationBC,
    SymmetryBC,
    VelocityInletBC,
    WallBC,
)
from butterfly.geometry import BoundingBox3D
from butterfly.mesh import BlockMeshSettings, MeshSettings
from butterfly.model import Model
from butterfly.result import ProbeResult
from butterfly.surface import BoundarySurface
from butterfly.zone import Zone
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from butterfly_carbonfly.cli import carbonfly as carbonfly_cli
from butterfly_carbonfly.properties import (
    CarbonflyRadiationSettings,
    ManikinSpec,
    ModelCarbonflyProperties,
    SurfaceCarbonflyProperties,
    ZoneCarbonflyProperties,
)
from butterfly_carbonfly.writer import write_carbonfly_case


def _make_box_room(
    identifier: str = "room",
    lx: float = 4.0,
    ly: float = 3.0,
    lz: float = 2.8,
) -> Model:
    """Create a 6-surface rectangular room model aligned with blockMesh."""
    surfaces = [
        BoundarySurface(
            "inlet",
            Face3D([Point3D(0, 0, 0), Point3D(0, 0, lz), Point3D(0, ly, lz), Point3D(0, ly, 0)]),
            VelocityInletBC(velocity=(0.5, 0.0, 0.0), temperature_k=295.15, co2_ppm=400.0),
            surface_type="Inlet",
        ),
        BoundarySurface(
            "outlet",
            Face3D([Point3D(lx, 0, 0), Point3D(lx, ly, 0), Point3D(lx, ly, lz), Point3D(lx, 0, lz)]),
            PressureOutletBC(gauge_pressure=0.0, temperature_k=295.15),
            surface_type="Outlet",
        ),
        BoundarySurface(
            "south_wall",
            Face3D([Point3D(0, 0, 0), Point3D(lx, 0, 0), Point3D(lx, 0, lz), Point3D(0, 0, lz)]),
            WallBC(temperature_k=296.15),
            surface_type="Wall",
        ),
        BoundarySurface(
            "north_wall",
            Face3D([Point3D(0, ly, 0), Point3D(0, ly, lz), Point3D(lx, ly, lz), Point3D(lx, ly, 0)]),
            WallBC(temperature_k=296.15),
            surface_type="Wall",
        ),
        BoundarySurface(
            "floor",
            Face3D([Point3D(0, 0, 0), Point3D(0, ly, 0), Point3D(lx, ly, 0), Point3D(lx, 0, 0)]),
            WallBC(temperature_k=295.15),
            surface_type="Floor",
        ),
        BoundarySurface(
            "ceiling",
            Face3D([Point3D(0, 0, lz), Point3D(lx, 0, lz), Point3D(lx, ly, lz), Point3D(0, ly, lz)]),
            WallBC(temperature_k=295.15),
            surface_type="Roof",
        ),
    ]
    zone = Zone(
        "living_zone",
        bounding_box=BoundingBox3D(Point3D(0, 0, 0), Point3D(lx, ly, lz)),
    )
    model = Model(
        identifier,
        surfaces=surfaces,
        zones=[zone],
        mesh_settings=MeshSettings(
            backend="blockMesh",
            block_mesh=BlockMeshSettings((0, 0, 0), (lx, ly, lz), cell_size=0.5),
        ),
    )
    return model


def test_extension_registration_and_pydantic_schema_parity():
    from butterfly_schema.carbonfly import (
        CarbonflyModelProperties as SchemaModelCF,
        CarbonflySurfaceProperties as SchemaSurfaceCF,
        CarbonflyZoneProperties as SchemaZoneCF,
    )

    model = _make_box_room()
    assert hasattr(model, "to_carbonfly_case")
    assert hasattr(butterfly.writer.model, "carbonfly_case")

    cf_m = model.properties.carbonfly
    cf_m.simulation_mode = "transient"
    cf_m.turbulence_model = "kOmegaSST"
    cf_m.radiation.emissivity = 0.95
    cf_m.manikins.append(ManikinSpec(identifier="occ_a", base_point=(1.0, 1.5, 0.0)))

    cf_s = model.surfaces[2].properties.carbonfly
    cf_s.role = "body"
    cf_s.convective_h = 8.0
    cf_s.ambient_temperature_k = 285.0

    cf_z = model.zones[0].properties.carbonfly
    cf_z.iaq_standard = "UBA"
    cf_z.occupant_count = 3
    cf_z.position = "sleeping"
    cf_z.quilt_thickness_cm = 2.0

    # Strict Pydantic v2 validation (extra='forbid')
    sm = SchemaModelCF.model_validate(cf_m.to_dict()["carbonfly"])
    assert sm.simulation_mode.value == "transient"
    assert len(sm.manikins) == 1

    ss = SchemaSurfaceCF.model_validate(cf_s.to_dict()["carbonfly"])
    assert ss.role.value == "body"
    assert ss.convective_h == pytest.approx(8.0)

    sz = SchemaZoneCF.model_validate(cf_z.to_dict()["carbonfly"])
    assert sz.iaq_standard.value == "UBA"
    assert sz.quilt_thickness_cm == pytest.approx(2.0)

    # Extra key rejected strictly
    bad = dict(cf_m.to_dict()["carbonfly"])
    bad["unknown_key"] = 123
    with pytest.raises(ValueError, match="Unexpected extra"):
        ModelCarbonflyProperties.from_dict(bad)

    # Full Butterfly Model dict roundtrip
    reloaded = Model.from_dict(model.to_dict())
    assert reloaded.properties.carbonfly.simulation_mode == "transient"
    assert reloaded.properties.carbonfly.turbulence_model == "kOmegaSST"
    assert len(reloaded.properties.carbonfly.manikins) == 1
    assert reloaded.surfaces[2].properties.carbonfly.role == "body"
    assert reloaded.surfaces[2].properties.carbonfly.convective_h == pytest.approx(8.0)
    assert reloaded.zones[0].properties.carbonfly.iaq_standard == "UBA"


def test_writer_steady_multicomponent_and_p1_radiation(tmp_path: Path):
    model = _make_box_room("steady_room")
    model.surfaces[2].properties.carbonfly.convective_h = 6.5
    model.surfaces[2].properties.carbonfly.ambient_temperature_k = 280.0
    model.properties.carbonfly.radiation.enabled = True

    case_dir = model.to_carbonfly_case(tmp_path / "steady_case")

    ctrl = (case_dir / "system" / "controlDict").read_text(encoding="utf-8")
    assert re.search(r"solver\s+multicomponentFluid;", ctrl)
    assert "#includeFunc residuals" in ctrl
    assert (case_dir / "system" / "residuals").is_file()
    assert "caseDicts/functions/numerical/residuals.cfg" in (case_dir / "system" / "residuals").read_text(encoding="utf-8")

    phys = (case_dir / "constant" / "physicalProperties").read_text(encoding="utf-8")
    assert "multicomponentMixture" in phys
    assert "multiComponentMixture" not in phys
    assert "hf" in phys
    assert "species" in phys and "CO2" in phys

    fv_sch = (case_dir / "system" / "fvSchemes").read_text(encoding="utf-8")
    assert "div(phi,Yi_h)" in fv_sch
    assert "multivariateSelection" in fv_sch
    assert "limitedLinear01" in fv_sch
    assert "meshWave" in fv_sch

    fv_sol = (case_dir / "system" / "fvSolution").read_text(encoding="utf-8")
    assert "PIMPLE" in fv_sol
    assert "PCG" in fv_sol and "DIC" in fv_sol

    t_field = (case_dir / "0" / "T").read_text(encoding="utf-8")
    assert "externalTemperature" in t_field
    assert "Ta" in t_field

    alphat = (case_dir / "0" / "alphat").read_text(encoding="utf-8")
    assert "compressible::alphatWallFunction" in alphat

    assert (case_dir / "constant" / "radiationProperties").is_file()
    assert (case_dir / "constant" / "fvModels").is_file()
    assert (case_dir / "0" / "G").is_file()
    assert "MarshakRadiation" in (case_dir / "0" / "G").read_text(encoding="utf-8")


def test_writer_transient_dynamic_window_respiration_and_recirculation(tmp_path: Path):
    model = _make_box_room("complex_room")
    # Replace inlet with dynamic window, outlet with recirc_return, south with recirc_supply,
    # north with fan_supply, floor with fan_return, ceiling with sinusoidal mouth
    model.surfaces[0].boundary_condition = OpeningBC(total_pressure=3.5, ambient_temperature_k=288.15)
    model.surfaces[0].properties.carbonfly.role = "dynamic_window"
    model.surfaces[0].properties.carbonfly.wind_pressure_pa = 4.2

    model.surfaces[1].boundary_condition = RecirculationBC(pair_patch="south_wall", role="return")
    model.surfaces[1].properties.carbonfly.role = "recirc_return"

    model.surfaces[2].boundary_condition = RecirculationBC(
        pair_patch="outlet", role="supply", delta_temp_k=-5.0, filtration_efficiency=0.0
    )
    model.surfaces[2].properties.carbonfly.role = "recirc_supply"
    model.surfaces[2].properties.carbonfly.pair_return_patch = "outlet"
    model.surfaces[2].properties.carbonfly.supply_temperature_k = 290.15

    model.surfaces[3].boundary_condition = RecirculationBC(
        pair_patch="floor", role="supply", delta_temp_k=0.0
    )
    model.surfaces[3].properties.carbonfly.role = "fan_supply"
    model.surfaces[3].properties.carbonfly.pair_return_patch = "floor"

    model.surfaces[4].boundary_condition = RecirculationBC(pair_patch="north_wall", role="return")
    model.surfaces[4].properties.carbonfly.role = "fan_return"

    model.surfaces[5].boundary_condition = HumanRespirationBC(
        co2_ppm=38000.0,
        breathing_rate_l_min=7.2,
        exhale_temp_k=309.15,
        transient_sinusoidal=True,
        breathing_frequency_hz=0.25,
    )
    model.surfaces[5].properties.carbonfly.role = "mouth"

    cf = model.properties.carbonfly
    cf.simulation_mode = "transient"
    cf.end_time = 2.0
    cf.delta_t = 0.05
    cf.write_interval = 1.0
    cf.radiation.enabled = False

    # 1. Native mapped BCs mode
    case_native = write_carbonfly_case(model, tmp_path / "native_case")
    assert not (case_native / "0" / "G").exists()
    ctrl_t = (case_native / "system" / "controlDict").read_text(encoding="utf-8")
    assert "adjustTimeStep" in ctrl_t and "CourantNo" in ctrl_t

    u_text = (case_native / "0" / "U").read_text(encoding="utf-8")
    assert "pressureInletOutletVelocity" in u_text
    assert "flowRateInletVelocity" in u_text
    assert "sine" in u_text

    prgh_text = (case_native / "0" / "p_rgh").read_text(encoding="utf-8")
    assert "totalPressure" in prgh_text
    assert "4.2" in prgh_text

    co2_text = (case_native / "0" / "CO2").read_text(encoding="utf-8")
    assert "outletMappedUniformInlet" in co2_text
    assert "outletPatch" in co2_text

    t_text = (case_native / "0" / "T").read_text(encoding="utf-8")
    assert "outletMappedUniformInlet" in t_text  # fan_supply maps T!
    assert "290.15" in t_text  # recirc_supply fixed supply T!

    # 2. Coded fallback mode (use_native_mapped_bcs=False) -> MUST use findIndex, NEVER findPatchID!
    cf.use_native_mapped_bcs = False
    case_coded = write_carbonfly_case(model, tmp_path / "coded_case")
    co2_coded = (case_coded / "0" / "CO2").read_text(encoding="utf-8")
    t_coded = (case_coded / "0" / "T").read_text(encoding="utf-8")
    u_coded = (case_coded / "0" / "U").read_text(encoding="utf-8")
    assert "codedFixedValue" in co2_coded
    assert "findIndex" in co2_coded
    assert "findPatchID" not in co2_coded
    assert "findIndex" in t_coded
    assert "findPatchID" not in t_coded
    assert "codedFixedValue" in u_coded


def test_writer_passive_scalar_delegation(tmp_path: Path):
    model = _make_box_room("passive_room")
    model.properties.carbonfly.solver_mode = "passive_scalar"
    case_dir = write_carbonfly_case(model, tmp_path / "passive_case")
    assert (case_dir / "system" / "controlDict").is_file()
    assert (case_dir / "0" / "CO2").is_file()


def test_cli_commands(tmp_path: Path):
    runner = CliRunner()

    r_iaq = runner.invoke(carbonfly_cli, ["iaq", "--co2", "500,1100,null", "--standard", "EN"])
    assert r_iaq.exit_code == 0, r_iaq.output
    iaq_data = json.loads(r_iaq.output)
    assert iaq_data["category_codes"] == [1, 2, None]

    r_comf = runner.invoke(carbonfly_cli, ["comfort", "--tdb", "24", "--rh", "50", "--met", "1.2"])
    assert r_comf.exit_code == 0, r_comf.output
    comf_data = json.loads(r_comf.output)
    assert comf_data["mode"] == "awake"
    assert "set" in comf_data["result"]

    r_sleep = runner.invoke(carbonfly_cli, ["comfort", "--tdb", "23", "--position", "sleeping", "--quilt-cm", "2.0"])
    assert r_sleep.exit_code == 0, r_sleep.output
    assert json.loads(r_sleep.output)["mode"] == "sleep"

    r_phys = runner.invoke(carbonfly_cli, ["physiology", "--age", "25", "--met", "1.2", "--gender", "male"])
    assert r_phys.exit_code == 0, r_phys.output
    phys_data = json.loads(r_phys.output)
    assert phys_data["co2"]["co2_l_s"] == pytest.approx(0.0048)

    r_man = runner.invoke(carbonfly_cli, ["manikin", "--identifier", "m1", "--mouth-scaling", "4.0"])
    assert r_man.exit_code == 0, r_man.output
    man_data = json.loads(r_man.output)
    assert man_data["mouth_surface_id"] == "m1_mouth"

    model = _make_box_room("cli_room")
    bfjson = tmp_path / "cli_room.bfjson"
    bfjson.write_text(json.dumps(model.to_dict()), encoding="utf-8")
    r_write = runner.invoke(
        carbonfly_cli,
        ["write", str(bfjson), "-o", str(tmp_path / "cli_case")],
    )
    assert r_write.exit_code == 0, r_write.output
    assert (tmp_path / "cli_case" / "constant" / "physicalProperties").is_file()


def _extract_patch_block(foam_text: str, patch_name: str) -> str:
    pattern = re.compile(rf"\b{re.escape(patch_name)}\s*\{{([^}}]*)\}}", re.MULTILINE | re.DOTALL)
    m = pattern.search(foam_text)
    assert m is not None, f"Patch {patch_name!r} not found in:\n{foam_text}"
    return m.group(1)


def test_fan_recirculation_role_inference_and_multi_outlet_return(tmp_path: Path):
    """RecirculationBC(delta_temp_k=0.0) infers fan_supply/fan_return and maps both CO2 and T."""
    # Case 1: Fan-only room (no other pressure-anchoring outlet) -> return stays inletOutlet + p_rgh fixedValue 0
    model_fan_only = _make_box_room("fan_only_room")
    model_fan_only.surfaces[0].boundary_condition = RecirculationBC(
        pair_patch="outlet",
        role="supply",
        flow_rate_m3_s=0.2,
        area_m2=0.1,
        direction=(1.0, 0.0, 0.0),
        delta_temp_k=0.0,
    )
    model_fan_only.surfaces[1].boundary_condition = RecirculationBC(
        pair_patch="inlet",
        role="return",
        flow_rate_m3_s=0.2,
        area_m2=0.1,
        direction=(1.0, 0.0, 0.0),
        delta_temp_k=0.0,
    )
    # Deliberately leave surface.properties.carbonfly.role at default "wall" to verify inference!
    case_only = write_carbonfly_case(model_fan_only, tmp_path / "fan_only_case")

    co2_only = (case_only / "0" / "CO2").read_text(encoding="utf-8")
    t_only = (case_only / "0" / "T").read_text(encoding="utf-8")
    u_only = (case_only / "0" / "U").read_text(encoding="utf-8")
    prgh_only = (case_only / "0" / "p_rgh").read_text(encoding="utf-8")

    inlet_co2 = _extract_patch_block(co2_only, "inlet")
    inlet_t = _extract_patch_block(t_only, "inlet")
    assert "outletMappedUniformInlet" in inlet_co2
    assert "outletPatch" in inlet_co2 and "outlet" in inlet_co2
    assert "outletMappedUniformInlet" in inlet_t
    assert "outletPatch" in inlet_t and "outlet" in inlet_t

    ret_u_only = _extract_patch_block(u_only, "outlet")
    ret_prgh_only = _extract_patch_block(prgh_only, "outlet")
    assert "inletOutlet" in ret_u_only
    assert "fixedValue" in ret_prgh_only

    # Case 2: Room WITH a pressure-anchoring dynamic_window + fan_return -> explicit extraction U + fixedFluxPressure
    model_multi = _make_box_room("fan_multi_outlet_room")
    model_multi.surfaces[0].boundary_condition = RecirculationBC(
        pair_patch="south_wall",
        role="supply",
        flow_rate_m3_s=0.2,
        area_m2=0.1,
        direction=(1.0, 0.0, 0.0),
        delta_temp_k=0.0,
    )
    model_multi.surfaces[1].boundary_condition = OpeningBC(total_pressure=0.0, ambient_temperature_k=295.15)
    model_multi.surfaces[2].boundary_condition = RecirculationBC(
        pair_patch="inlet",
        role="return",
        flow_rate_m3_s=0.2,
        area_m2=0.1,
        direction=(0.0, -1.0, 0.0),
        delta_temp_k=0.0,
    )
    case_multi = write_carbonfly_case(model_multi, tmp_path / "fan_multi_case")

    u_multi = (case_multi / "0" / "U").read_text(encoding="utf-8")
    prgh_multi = (case_multi / "0" / "p_rgh").read_text(encoding="utf-8")
    ret_u_multi = _extract_patch_block(u_multi, "south_wall")
    ret_prgh_multi = _extract_patch_block(prgh_multi, "south_wall")
    assert "fixedValue" in ret_u_multi
    assert "(0 -2 0)" in ret_u_multi
    assert "fixedFluxPressure" in ret_prgh_multi


def test_padded_indoor_snappy_bounding_box_and_symmetry_empty_parity(tmp_path: Path):
    """Padded indoor snappyHexMesh emits boundingBox in 0/* and preserves symmetry/empty patch types."""
    # 1. Padded indoor snappyHexMesh: room [0,4]x[0,3]x[0,2.8] inside padded blockMesh [-0.5,4.5]x[-0.5,3.5]x[-0.5,3.3]
    model = _make_box_room("padded_indoor_room")
    model.study_type = "indoor"
    model.mesh_settings = MeshSettings(
        backend="snappyHexMesh",
        block_mesh=BlockMeshSettings((-0.5, -0.5, -0.5), (4.5, 3.5, 3.3), cell_size=0.5),
    )
    model.properties.carbonfly.radiation.enabled = True
    case_dir = write_carbonfly_case(model, tmp_path / "padded_indoor_case")

    all_fields = ["U", "T", "CO2", "air", "p", "p_rgh", "k", "epsilon", "nut", "alphat", "G"]
    for fld in all_fields:
        txt = (case_dir / "0" / fld).read_text(encoding="utf-8")
        assert "boundingBox" in txt, f"boundingBox missing from 0/{fld}"
        # Unmatched default blockMesh symmetry faces (front/back) must emit `type symmetry;` when present
        if "front" in txt:
            assert re.search(r"type\s+symmetry;", _extract_patch_block(txt, "front"))
        if "back" in txt:
            assert re.search(r"type\s+symmetry;", _extract_patch_block(txt, "back"))

    # 2. Explicit SymmetryBC (planar=False) and EmptyBC surfaces + unmatched blockMesh `back` (`symmetry`) patch
    base_model = _make_box_room("sym_empty_room")
    base_model.surfaces[2].boundary_condition = SymmetryBC(planar=False)
    base_model.surfaces[4].boundary_condition = EmptyBC()
    # Omit north_wall (index 3) so maxY becomes an unmatched default blockMesh `back` (`symmetry`) patch!
    kept_surfs = [s for i, s in enumerate(base_model.surfaces) if i != 3]
    sym_model = Model(
        "sym_empty_room",
        surfaces=kept_surfs,
        mesh_settings=MeshSettings(
            backend="blockMesh",
            block_mesh=BlockMeshSettings((0, 0, 0), (4.0, 3.0, 2.8), cell_size=0.5),
        ),
    )
    sym_model.properties.carbonfly.turbulence_model = "kOmegaSST"
    sym_model.properties.carbonfly.radiation.enabled = True

    sym_case = write_carbonfly_case(sym_model, tmp_path / "sym_empty_case")
    for fld in ["U", "T", "CO2", "air", "p", "p_rgh", "k", "omega", "nut", "alphat", "G"]:
        txt = (sym_case / "0" / fld).read_text(encoding="utf-8")
        assert re.search(r"type\s+symmetry;", _extract_patch_block(txt, "south_wall")), fld
        assert re.search(r"type\s+symmetry;", _extract_patch_block(txt, "back")), fld
        assert re.search(r"type\s+empty;", _extract_patch_block(txt, "floor")), fld


def test_writer_blockmesh_decompose_par_dict(tmp_path: Path):
    """system/decomposeParDict is written for blockMesh whenever n_processors > 1."""
    model_serial = _make_box_room("serial_bm")
    model_serial.mesh_settings.n_processors = 1
    case_serial = write_carbonfly_case(model_serial, tmp_path / "serial_bm_case")
    assert not (case_serial / "system" / "decomposeParDict").exists()

    model_par = _make_box_room("parallel_bm")
    model_par.mesh_settings.n_processors = 4
    case_par = write_carbonfly_case(model_par, tmp_path / "parallel_bm_case")
    dp = case_par / "system" / "decomposeParDict"
    assert dp.is_file()
    dp_text = dp.read_text(encoding="utf-8")
    assert "numberOfSubdomains" in dp_text
    assert "4" in dp_text


def test_cli_evaluate_probe_batch_command(tmp_path: Path):
    """butterfly carbonfly evaluate-probe evaluates IAQ + Gagge comfort in one call."""
    from butterfly_carbonfly.physiology import co2_ppm_to_mass_fraction

    pr = ProbeResult(
        identifier="office_grid",
        points=[(1.0, 1.0, 1.1), (2.0, 1.0, 1.1), (99.0, 99.0, 99.0)],
        fields={
            "CO2": [
                co2_ppm_to_mass_fraction(550.0),
                co2_ppm_to_mass_fraction(1400.0),
                None,
            ],
            "T": [296.15, 299.15, None],
            "U": [(0.1, 0.0, 0.0), (0.25, 0.0, 0.0), None],
        },
    )
    probe_json = tmp_path / "probe.json"
    probe_json.write_text(json.dumps(pr.to_dict()), encoding="utf-8")
    out_json = tmp_path / "eval_out.json"

    runner = CliRunner()
    res = runner.invoke(
        carbonfly_cli,
        [
            "evaluate-probe",
            str(probe_json),
            "--standard",
            "EN",
            "--outdoor-co2",
            "400.0",
            "--field",
            "CO2",
            "--mass-fraction",
            "--mrt",
            "23.5,26.0,null",
            "--rh",
            "50.0",
            "--met",
            "1.2",
            "--clo",
            "0.5",
            "--position",
            "sitting",
            "--output-file",
            str(out_json),
        ],
    )
    assert res.exit_code == 0, res.output
    # Compact JSON echoed to stdout AND written to --output-file
    stdout_data = json.loads(res.output)
    assert out_json.is_file()
    file_data = json.loads(out_json.read_text(encoding="utf-8"))
    assert stdout_data == file_data

    iaq = stdout_data["iaq"]
    assert iaq["category_codes"] == [1, 3, None]
    assert iaq["category_labels"] == ["Category I", "Category III", None]
    assert iaq["co2_ppm_values"][0] == pytest.approx(550.0, rel=1e-4)
    assert iaq["co2_ppm_values"][1] == pytest.approx(1400.0, rel=1e-4)
    assert iaq["co2_ppm_values"][2] is None
    assert iaq["mean_ppm"] == pytest.approx(975.0, rel=1e-4)
    assert iaq["p95_ppm"] is not None
    assert iaq["max_ppm"] == pytest.approx(1400.0, rel=1e-4)
    assert sum(iaq["category_fractions"].values()) == pytest.approx(100.0, abs=1e-2)

    comf = stdout_data["comfort"]
    assert comf["mode"] == "awake"
    assert len(comf["set_c"]) == 3
    assert comf["set_c"][0] is not None and comf["set_c"][1] is not None
    assert comf["set_c"][2] is None
    assert comf["t_core_c"][2] is None
    assert comf["t_skin_c"][2] is None
    assert comf["pmv_gagge"][2] is None
    assert comf["t_sens"][2] is None
    assert comf["disc"][2] is None
    assert comf["summary"]["mean_set_c"] is not None

    # Sleep mode + --volume-fraction check
    pr_sleep = ProbeResult(
        identifier="bedroom_grid",
        points=[(1.0, 1.0, 0.8)],
        fields={"CO2": [850.0], "T": [295.15], "U": [(0.1, 0.0, 0.0)]},
    )
    sleep_json = tmp_path / "sleep_probe.json"
    sleep_json.write_text(json.dumps(pr_sleep.to_dict()), encoding="utf-8")
    r_sleep = runner.invoke(
        carbonfly_cli,
        [
            "evaluate-probe",
            str(sleep_json),
            "--volume-fraction",
            "--position",
            "sleeping",
            "--quilt-cm",
            "2.0",
        ],
    )
    assert r_sleep.exit_code == 0, r_sleep.output
    s_data = json.loads(r_sleep.output)
    assert s_data["iaq"]["co2_ppm_values"] == [850.0]
    assert s_data["comfort"]["mode"] == "sleep"
    assert s_data["comfort"]["set_c"][0] is not None
