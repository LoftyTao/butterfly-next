"""Unit tests for OpenFOAM v13 ``foamRun -solver urbanMicroclimate`` case writer."""
from __future__ import annotations

from contextlib import contextmanager
import logging
from pathlib import Path
import types
import pytest
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from butterfly.boundarycondition import PressureOutletBC, VelocityInletBC, WallBC
from butterfly.geometry import BoundingBox3D
from butterfly.mesh import BlockMeshSettings, MeshSettings
from butterfly.model import Model
from butterfly.solver import KEpsilon, KOmegaSST, SolverSettings
from butterfly.surface import BoundarySurface
from butterfly.zone import Zone
from butterfly_openfoam.foamfile import FoamFile
from butterfly_openfoam.wsl import CommandResult

from butterfly_umcf.properties import HAMMaterialProperties, VegetationProperties
import butterfly_umcf.writer as umcf_writer
from butterfly_umcf.writer import run_umcf_case, write_umcf_case


def _make_box_umcf_model(turbulence=None, multi_region: bool = False) -> Model:
    x0, x1 = 0.0, 10.0
    y0, y1 = 0.0, 4.0
    z0, z1 = 0.0, 4.0

    surfaces = [
        BoundarySurface(
            "inlet",
            Face3D([Point3D(x0, y0, z0), Point3D(x0, y1, z0), Point3D(x0, y1, z1), Point3D(x0, y0, z1)]),
            VelocityInletBC(velocity=Vector3D(4.0, 0.0, 0.0), temperature_k=300.0, humidity_ratio=0.0075),
            surface_type="Inlet",
        ),
        BoundarySurface(
            "outlet",
            Face3D([Point3D(x1, y0, z0), Point3D(x1, y1, z0), Point3D(x1, y1, z1), Point3D(x1, y0, z1)]),
            PressureOutletBC(gauge_pressure=0.0, temperature_k=300.0, humidity_ratio=0.0075),
            surface_type="Outlet",
        ),
        BoundarySurface(
            "water",
            Face3D([Point3D(x0, y0, z0), Point3D(x1, y0, z0), Point3D(x1, y1, z0), Point3D(x0, y1, z0)]),
            WallBC(no_slip=True, temperature_k=295.0),
            surface_type="Ground",
        ),
        BoundarySurface(
            "top",
            Face3D([Point3D(x0, y0, z1), Point3D(x1, y0, z1), Point3D(x1, y1, z1), Point3D(x0, y1, z1)]),
            WallBC(no_slip=False),
            surface_type="Wall",
        ),
        BoundarySurface(
            "side1",
            Face3D([Point3D(x0, y0, z0), Point3D(x1, y0, z0), Point3D(x1, y0, z1), Point3D(x0, y0, z1)]),
            WallBC(no_slip=False),
            surface_type="Wall",
        ),
        BoundarySurface(
            "side2",
            Face3D([Point3D(x0, y1, z0), Point3D(x1, y1, z0), Point3D(x1, y1, z1), Point3D(x0, y1, z1)]),
            WallBC(no_slip=False),
            surface_type="Wall",
        ),
    ]
    mesh = MeshSettings(
        backend="blockMesh",
        block_mesh=BlockMeshSettings(
            min_point=Point3D(x0, y0, z0),
            max_point=Point3D(x1, y1, z1),
            n_cells=(10, 4, 4),
        ),
    )
    solver = SolverSettings(
        solver="urbanMicroclimate",
        dialect="foundation_v13",
        steady=True,
        end_time=5,
        delta_t=1,
        write_interval=5,
        turbulence_model=turbulence or KEpsilon(),
    )
    model = Model(
        "umcf_box_case",
        surfaces=surfaces,
        mesh_settings=mesh,
        solver_settings=solver,
        study_type="umcf",
    )
    model.properties.umcf.multi_region = multi_region
    model.properties.umcf.initial_humidity_ratio = 0.0075
    model.properties.umcf.water_surface.add_surface(
        "pond", ["water"], temperature=295.0, depth=0.5, humidity_ratio=0.008
    )
    model.properties.umcf.grass.add_feature("lawn", ["water"], height=0.1, leaf_area_index=2.0, soil_moisture=0.4)
    model.properties.umcf.soil_material.add_feature("soil", ["water"], soil_type="loam", moisture=0.3)
    model.properties.umcf.solar_load.add_load("noon", ["water"], [500.0])
    model.properties.umcf.solar_load.use_ray_tracing = True
    model.properties.umcf.vegetation.add_feature("trees", ["canopy"], height=4.0, leaf_area_index=2.5, leaf_area_density=0.8)
    model.properties.umcf.ambient_temperature_schedule = [(0.0, 300.0), (5.0, 300.0)]
    model.properties.umcf.ambient_humidity_schedule = [(0.0, 0.0075), (5.0, 0.0075)]
    return model


def test_write_umcf_case_creates_exact_v13_layout(tmp_path: Path):
    model = _make_box_umcf_model()
    case_dir = write_umcf_case(model, tmp_path / "umcf_case")

    # 1. system/ files
    ctrl = FoamFile.from_file(case_dir / "system" / "controlDict")
    assert ctrl.data["solver"] == "urbanMicroclimate"
    assert ctrl.data["endTime"] == 5
    assert ctrl.data["functions"] == {}  # Never inject pre-run probes!

    schemes = FoamFile.from_file(case_dir / "system" / "fvSchemes")
    assert "div(phi,w)" in schemes.data["divSchemes"]
    assert "div(phi,h)" in schemes.data["divSchemes"]
    assert schemes.data["ddtSchemes"]["default"] == "steadyState"

    sol = FoamFile.from_file(case_dir / "system" / "fvSolution")
    assert "p_rgh" in sol.data["solvers"]
    assert "w" in sol.data["SIMPLE"]["residualControl"]
    assert "w" in sol.data["relaxationFactors"]["equations"]

    fvc = FoamFile.from_file(case_dir / "system" / "fvConstraints")
    assert fvc.data["limitp"]["type"] == "limitPressure"

    assert (case_dir / "system" / "blockMeshDict").is_file()
    assert (case_dir / "system" / "viewFactorsDict").is_file()
    assert (case_dir / "system" / "faceAgglomerateDict").is_file()
    vfd = FoamFile.from_file(case_dir / "system" / "viewFactorsDict")
    assert vfd.data["vegetation"] is True

    # 2. Core constant/ files
    thermo = FoamFile.from_file(case_dir / "constant" / "thermophysicalProperties")
    assert thermo.data["thermoType"]["type"] == "heRhoThermo"
    assert thermo.data["thermoType"]["equationOfState"] == "incompressiblePerfectGas"

    mt = FoamFile.from_file(case_dir / "constant" / "momentumTransport")
    assert mt.data["simulationType"] == "RAS"
    assert mt.data["RAS"]["model"] == "kEpsilon"

    assert (case_dir / "constant" / "g").is_file()

    # 3. 5 custom UMCF constant/*Properties dicts matching C++ schemas
    ws = FoamFile.from_file(case_dir / "constant" / "waterSurfaceProperties")
    assert ws.data["waterSurfaceModel"] == "fixedTemperature"
    assert ws.data["surfaces"]["pond"]["patches"] == ["water"]
    assert ws.data["surfaces"]["pond"]["temperature"] == 295

    gr = FoamFile.from_file(case_dir / "constant" / "grassProperties")
    assert gr.data["grassModel"] == "simpleGrass"
    assert gr.data["features"]["lawn"]["leafAreaIndex"] == 2

    sm = FoamFile.from_file(case_dir / "constant" / "soilMaterialProperties")
    assert sm.data["soilMaterialModel"] == "metadata"
    assert sm.data["features"]["soil"]["soilType"] == "loam"

    sl = FoamFile.from_file(case_dir / "constant" / "solarLoadProperties")
    assert sl.data["solarLoadModel"] == "metadata"
    assert sl.data["loads"]["noon"]["values"] == [500]
    assert sl.data["loads"]["noon"]["units"] == "W/m2"
    assert '"W/m2"' in (case_dir / "constant" / "solarLoadProperties").read_text(encoding="utf-8")

    vg = FoamFile.from_file(case_dir / "constant" / "vegetationProperties")
    assert vg.data["vegetationModel"] == "simplifiedVegetation"
    assert vg.data["kc"] == 0.6
    assert vg.data["features"]["trees"]["leafAreaIndex"] == 2.5

    # 4. Mandatory 0/ fields including w MUST_READ & LAD
    for fname in ("U", "p", "p_rgh", "T", "w", "k", "epsilon", "nut", "alphat", "LAD", "Tambient", "wambient"):
        assert (case_dir / "0" / fname).is_file(), f"Missing 0/{fname}"

    w_file = FoamFile.from_file(case_dir / "0" / "w")
    assert w_file.data["dimensions"].as_tuple() == (0, 0, 0, 0, 0, 0, 0)
    assert w_file.data["boundaryField"]["water"]["type"] == "fixedValue"
    assert w_file.data["boundaryField"]["inlet"]["type"] == "fixedValue"
    assert w_file.data["boundaryField"]["outlet"]["type"] == "inletOutlet"

    # Single-region V1 should NOT emit regionProperties unless multi_region=True or HAM assigned
    assert not (case_dir / "constant" / "regionProperties").exists()


def test_write_umcf_case_komegasst_and_multiregion_ham(tmp_path: Path):
    model = _make_box_umcf_model(turbulence=KOmegaSST(), multi_region=True)
    model.surfaces[2].properties.umcf.ham_material = HAMMaterialProperties(
        material_model="Hamstad1Brick", thickness_m=0.25
    )
    z = Zone("solid_wall", role="solid_building", bounding_box=BoundingBox3D(Point3D(1, 1, 0), Point3D(2, 2, 2)))
    z.properties.umcf.zone_kind = "solid"
    z.properties.umcf.ham_material = HAMMaterialProperties(material_model="Soil")
    model.add_zone(z)

    case_dir = model.to_umcf_case(tmp_path / "umcf_ham", include_libs=True)
    assert (case_dir / "0" / "omega").is_file()
    assert not (case_dir / "0" / "epsilon").exists()
    assert (case_dir / "constant" / "regionProperties").is_file()
    assert (case_dir / "constant" / "solid" / "transportProperties").is_file()

    ctrl_text = (case_dir / "system" / "controlDict").read_text(encoding="utf-8")
    assert "liburbanMicroclimate.so" in ctrl_text
    ham_dict = FoamFile.from_file(case_dir / "constant" / "solid" / "transportProperties")
    assert ham_dict.data["materials"]["water"]["buildingMaterialModel"] == "Hamstad1Brick"
    assert ham_dict.data["materials"]["solid_wall"]["buildingMaterialModel"] == "Soil"


def test_vegetation_properties_zone_guard_skips_missing_patch(tmp_path: Path, caplog):
    model = _make_box_umcf_model()
    # Clear explicit vegetation features so we test pure zone auto-registration
    model.properties.umcf.vegetation = VegetationProperties()

    # Non-existent patch zone must be skipped (otherwise liburbanMicroclimate.so aborts)
    orphan_zone = Zone(
        "floating_canopy_zone",
        role="vegetation_canopy",
        bounding_box=BoundingBox3D(Point3D(2, 1, 0), Point3D(4, 3, 3)),
    )
    orphan_zone.properties.umcf.zone_kind = "vegetation"
    orphan_zone.properties.umcf.leaf_area_density = 1.2
    model.add_zone(orphan_zone)

    with caplog.at_level(logging.WARNING, logger="butterfly_umcf.writer"):
        case_dir = write_umcf_case(model, tmp_path / "umcf_orphan_veg")

    vg = FoamFile.from_file(case_dir / "constant" / "vegetationProperties")
    assert vg.data["vegetationModel"] == "none"
    assert "floating_canopy_zone" not in vg.data["features"]
    assert any("floating_canopy_zone" in rec.message for rec in caplog.records)

    # A vegetation zone whose identifier matches a real boundary patch IS auto-registered
    matched_zone = Zone(
        "water",
        role="vegetation_canopy",
        bounding_box=BoundingBox3D(Point3D(0, 0, 0), Point3D(10, 4, 2)),
    )
    matched_zone.properties.umcf.leaf_area_density = 1.5
    model.add_zone(matched_zone)

    case_dir2 = write_umcf_case(model, tmp_path / "umcf_matched_veg")
    vg2 = FoamFile.from_file(case_dir2 / "constant" / "vegetationProperties")
    assert vg2.data["vegetationModel"] == "simplifiedVegetation"
    assert "water" in vg2.data["features"]
    assert vg2.data["features"]["water"]["patches"] == ["water"]
    assert "floating_canopy_zone" not in vg2.data["features"]


def test_write_umcf_case_decompose_par_dict_for_blockmesh(tmp_path: Path):
    # Serial default (n_processors=1) should not emit decomposeParDict
    m_serial = _make_box_umcf_model()
    case_serial = write_umcf_case(m_serial, tmp_path / "serial")
    assert not (case_serial / "system" / "decomposeParDict").exists()

    # Parallel via solver_settings.n_processors > 1 on blockMesh
    m_solver_par = _make_box_umcf_model()
    m_solver_par.solver_settings.n_processors = 4
    case_solver_par = write_umcf_case(m_solver_par, tmp_path / "solver_par")
    dp_solver = FoamFile.from_file(case_solver_par / "system" / "decomposeParDict")
    assert dp_solver.data["numberOfSubdomains"] == 4
    assert dp_solver.data["method"] == "scotch"

    # Parallel via mesh_settings.n_processors > 1 on blockMesh
    m_mesh_par = _make_box_umcf_model()
    m_mesh_par.mesh_settings.n_processors = 6
    case_mesh_par = write_umcf_case(m_mesh_par, tmp_path / "mesh_par")
    dp_mesh = FoamFile.from_file(case_mesh_par / "system" / "decomposeParDict")
    assert dp_mesh.data["numberOfSubdomains"] == 6


def _install_wsl_mocks(monkeypatch):
    recorded_cmds: list[list[str]] = []

    @contextmanager
    def _fake_staged_case(win_case, **kwargs):
        yield str(win_case)

    def _fake_run_command(cmd, **kwargs):
        recorded_cmds.append(list(cmd))
        return CommandResult(
            command=" ".join(cmd),
            returncode=0,
            stdout="",
            stderr="",
            duration_seconds=0.01,
        )

    monkeypatch.setattr(umcf_writer, "staged_case", _fake_staged_case)
    monkeypatch.setattr(umcf_writer, "run_command", _fake_run_command)
    return recorded_cmds


def test_run_umcf_case_mesh_backend_auto_detects_snappy(tmp_path: Path, monkeypatch):
    case_dir = tmp_path / "snappy_case"
    (case_dir / "system").mkdir(parents=True)
    (case_dir / "system" / "blockMeshDict").write_text("// blockMesh\n", encoding="utf-8")
    (case_dir / "system" / "surfaceFeaturesDict").write_text("// sf\n", encoding="utf-8")
    (case_dir / "system" / "snappyHexMeshDict").write_text("// snappy\n", encoding="utf-8")

    cmds = _install_wsl_mocks(monkeypatch)
    res, _ = run_umcf_case(case_dir, mesh_backend="auto")
    assert res.ok
    assert cmds == [
        ["blockMesh"],
        ["surfaceFeatures"],
        ["snappyHexMesh", "-overwrite"],
        ["foamRun", "-solver", "urbanMicroclimate"],
    ]

    # Without surfaceFeaturesDict, surfaceFeatures is skipped
    (case_dir / "system" / "surfaceFeaturesDict").unlink()
    cmds.clear()
    run_umcf_case(case_dir, mesh_backend="auto")
    assert cmds == [
        ["blockMesh"],
        ["snappyHexMesh", "-overwrite"],
        ["foamRun", "-solver", "urbanMicroclimate"],
    ]

    # Explicit blockMesh ignores snappyHexMeshDict
    cmds.clear()
    run_umcf_case(case_dir, mesh_backend="blockMesh")
    assert cmds == [
        ["blockMesh"],
        ["foamRun", "-solver", "urbanMicroclimate"],
    ]


def test_run_umcf_case_mesh_backend_auto_blockmesh_only_and_none(tmp_path: Path, monkeypatch):
    case_dir = tmp_path / "bm_case"
    (case_dir / "system").mkdir(parents=True)
    (case_dir / "system" / "blockMeshDict").write_text("// blockMesh\n", encoding="utf-8")
    (case_dir / "constant" / "polyMesh").mkdir(parents=True)
    (case_dir / "constant" / "polyMesh" / "boundary").write_text("// existing mesh\n", encoding="utf-8")

    cmds = _install_wsl_mocks(monkeypatch)

    # auto without snappyHexMeshDict -> blockMesh only
    run_umcf_case(case_dir, mesh_backend="auto")
    assert cmds == [
        ["blockMesh"],
        ["foamRun", "-solver", "urbanMicroclimate"],
    ]

    # mesh_backend="none" skips meshing completely
    cmds.clear()
    run_umcf_case(case_dir, mesh_backend="none")
    assert cmds == [
        ["foamRun", "-solver", "urbanMicroclimate"],
    ]
    assert (case_dir / "constant" / "polyMesh" / "boundary").is_file()

    # Legacy run_block_mesh=False with default mesh_backend="auto" maps to "none"
    cmds.clear()
    run_umcf_case(case_dir, run_block_mesh=False)
    assert cmds == [
        ["foamRun", "-solver", "urbanMicroclimate"],
    ]

    # Invalid mesh_backend raises ValueError
    with pytest.raises(ValueError, match="mesh_backend"):
        run_umcf_case(case_dir, mesh_backend="invalidBackend")


def test_is_multiregion_case_detection(tmp_path: Path):
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    assert umcf_writer.is_multiregion_case(empty_dir) is False

    single_dir = tmp_path / "single"
    (single_dir / "system").mkdir(parents=True)
    (single_dir / "system" / "controlDict").write_text(
        "solver urbanMicroclimate;\n// regionSolvers commented out\n/* regionSolvers */\n",
        encoding="utf-8",
    )
    assert umcf_writer.is_multiregion_case(single_dir) is False

    multi_dir = tmp_path / "multi"
    (multi_dir / "system").mkdir(parents=True)
    (multi_dir / "system" / "controlDict").write_text(
        "regionSolvers\n{\n    air urbanMicroclimate;\n    building solid;\n}\n",
        encoding="utf-8",
    )
    assert umcf_writer.is_multiregion_case(multi_dir) is True


def test_write_umcf_case_multiregion_delegates_and_writes_fluid_umcf_files(
    tmp_path: Path, monkeypatch
):
    model = _make_box_umcf_model(multi_region=False)
    air_spec = types.SimpleNamespace(name="air", region_type="fluid", solver="fluid")
    solid_spec = types.SimpleNamespace(name="building", region_type="solid", solver="solid")
    mr_settings = types.SimpleNamespace(regions=[air_spec, solid_spec])
    # Attach multi_region onto a lightweight solver_settings proxy (works whether or not
    # SolverSettings.__slots__ already includes multi_region)
    ss_proxy = types.SimpleNamespace(
        solver=model.solver_settings.solver,
        steady=model.solver_settings.steady,
        end_time=model.solver_settings.end_time,
        delta_t=model.solver_settings.delta_t,
        write_interval=model.solver_settings.write_interval,
        turbulence_model=model.solver_settings.turbulence_model,
        fluid_properties=model.solver_settings.fluid_properties,
        relaxation_factors=model.solver_settings.relaxation_factors,
        n_processors=model.solver_settings.n_processors,
        multi_region=mr_settings,
    )
    monkeypatch.setattr(model, "_solver_settings", ss_proxy)

    assert umcf_writer.is_multiregion_umcf_model(model) is True

    recorded_calls: list[dict] = []

    def _fake_write_multiregion_case(m, case_dir, *, dialect="foundation_v13", write_mesh_files=True):
        recorded_calls.append(
            {
                "model": m,
                "case_dir": Path(case_dir),
                "dialect": dialect,
                "write_mesh_files": write_mesh_files,
                "air_solver_during_call": air_spec.solver,
            }
        )
        out = Path(case_dir)
        (out / "system" / "air").mkdir(parents=True, exist_ok=True)
        (out / "0" / "air").mkdir(parents=True, exist_ok=True)
        (out / "constant" / "air").mkdir(parents=True, exist_ok=True)
        (out / "constant" / "building").mkdir(parents=True, exist_ok=True)

        dl = umcf_writer.get_dialect(dialect)
        dl.make_file(
            "controlDict",
            {
                "startFrom": "startTime",
                "startTime": 0,
                "stopAt": "endTime",
                "endTime": 5,
                "deltaT": 1,
                "regionSolvers": {"air": "fluid", "building": "solid"},
            },
            location="system",
        ).write(out / "system" / "controlDict")
        dl.make_file(
            "fvSchemes",
            {"divSchemes": {"default": "none", "div(phi,U)": "bounded Gauss upwind"}},
            location="system/air",
        ).write(out / "system" / "air" / "fvSchemes")
        dl.make_file(
            "fvSolution",
            {
                "solvers": {"p_rgh": {"solver": "GAMG"}},
                "relaxationFactors": {"equations": {"U": 0.7}},
            },
            location="system/air",
        ).write(out / "system" / "air" / "fvSolution")
        dl.make_file(
            "T",
            {
                "dimensions": umcf_writer.DIM_TEMPERATURE,
                "internalField": umcf_writer.FoamUniform(300.0),
                "boundaryField": {
                    "air_to_building": {"type": "coupledTemperature"},
                },
            },
            foam_class="volScalarField",
            location="0/air",
        ).write(out / "0" / "air" / "T")
        return out

    import butterfly_openfoam.multiregion as bf_mr

    monkeypatch.setattr(bf_mr, "write_multiregion_case", _fake_write_multiregion_case)

    case_dir = write_umcf_case(
        model, tmp_path / "umcf_mr_case", dialect="foundation_v13", write_mesh_files=True, include_libs=True
    )

    assert len(recorded_calls) == 1
    assert recorded_calls[0]["air_solver_during_call"] == "urbanMicroclimate"
    assert recorded_calls[0]["write_mesh_files"] is True
    # Original solver attribute on RegionSpec was restored after write
    assert air_spec.solver == "fluid"

    # system/controlDict updated so fluid region uses urbanMicroclimate + include_libs
    ctrl = FoamFile.from_file(case_dir / "system" / "controlDict")
    assert ctrl.data["regionSolvers"]["air"] == "urbanMicroclimate"
    assert ctrl.data["regionSolvers"]["building"] == "solid"
    assert "liburbanMicroclimate.so" in (case_dir / "system" / "controlDict").read_text(encoding="utf-8")

    # All 5 custom UMCF dicts emitted under constant/air/ with FoamQuoted("W/m2")
    for fname in (
        "solarLoadProperties",
        "grassProperties",
        "waterSurfaceProperties",
        "vegetationProperties",
        "soilMaterialProperties",
    ):
        fpath = case_dir / "constant" / "air" / fname
        assert fpath.is_file(), f"Missing constant/air/{fname}"
        ff = FoamFile.from_file(fpath)
        assert ff.header.location == "constant/air"
    solar_text = (case_dir / "constant" / "air" / "solarLoadProperties").read_text(encoding="utf-8")
    assert '"W/m2"' in solar_text

    # 0/air/w written with coupled interface + wildcard fallback
    w_path = case_dir / "0" / "air" / "w"
    assert w_path.is_file()
    w_ff = FoamFile.from_file(w_path)
    assert w_ff.header.location == "0/air"
    assert w_ff.data["dimensions"].as_tuple() == (0, 0, 0, 0, 0, 0, 0)
    assert w_ff.data["boundaryField"]["water"]["type"] == "fixedValue"
    assert w_ff.data["boundaryField"]["air_to_building"]["type"] == "zeroGradient"
    assert w_ff.data["boundaryField"][".*"]["type"] == "zeroGradient"

    # Optional schedules & LAD placed inside 0/air/
    assert (case_dir / "0" / "air" / "Tambient").is_file()
    assert (case_dir / "0" / "air" / "wambient").is_file()
    assert (case_dir / "0" / "air" / "LAD").is_file()

    # system/air/{fvSchemes, fvSolution} patched with humidity transport entries
    schemes = FoamFile.from_file(case_dir / "system" / "air" / "fvSchemes")
    assert "div(phi,w)" in schemes.data["divSchemes"]
    sol = FoamFile.from_file(case_dir / "system" / "air" / "fvSolution")
    assert "w" in sol.data["solvers"]
    assert "w" in sol.data["relaxationFactors"]["equations"]


def test_write_umcf_case_umcf_multi_region_flag_with_solid_zone_and_single_region_compat(
    tmp_path: Path, monkeypatch
):
    # 1. Single-region (multi_region=False) must NEVER call write_multiregion_case
    called = {"count": 0}

    def _fake_write_mr(m, case_dir, *, dialect="foundation_v13", write_mesh_files=True):
        called["count"] += 1
        out = Path(case_dir)
        (out / "system").mkdir(parents=True, exist_ok=True)
        (out / "system" / "controlDict").write_text(
            "regionSolvers { air urbanMicroclimate; building solid; }\n", encoding="utf-8"
        )
        return out

    import butterfly_openfoam.multiregion as bf_mr

    monkeypatch.setattr(bf_mr, "write_multiregion_case", _fake_write_mr)

    single_model = _make_box_umcf_model(multi_region=False)
    assert umcf_writer.is_multiregion_umcf_model(single_model) is False
    single_out = write_umcf_case(single_model, tmp_path / "single_compat")
    assert called["count"] == 0
    assert (single_out / "0" / "w").is_file()
    assert (single_out / "constant" / "solarLoadProperties").is_file()
    assert not umcf_writer.is_multiregion_case(single_out)

    # 2. model.properties.umcf.multi_region=True with solid zone (no legacy HAM) delegates
    mr_model = _make_box_umcf_model(multi_region=True)
    mr_model.add_zone(
        Zone(
            "building",
            role="solid_building",
            bounding_box=BoundingBox3D(Point3D(2, 1, 0), Point3D(4, 3, 2)),
        )
    )
    assert umcf_writer.is_multiregion_umcf_model(mr_model) is True
    mr_out = write_umcf_case(mr_model, tmp_path / "mr_zone_flag")
    assert called["count"] == 1
    assert (mr_out / "0" / "air" / "w").is_file()
    assert (mr_out / "constant" / "air" / "solarLoadProperties").is_file()


def test_run_umcf_case_auto_detects_region_solvers_and_delegates_to_multiregion(
    tmp_path: Path, monkeypatch
):
    mr_case = tmp_path / "mr_run_case"
    (mr_case / "system").mkdir(parents=True)
    (mr_case / "system" / "controlDict").write_text(
        "regionSolvers\n{\n    air urbanMicroclimate;\n    building solid;\n}\n",
        encoding="utf-8",
    )

    single_cmds = _install_wsl_mocks(monkeypatch)
    mr_calls: list[dict] = []

    def _fake_run_multiregion_case(
        case_dir,
        *,
        run_mesh=True,
        n_processors=1,
        config=None,
        cleanup_staged=True,
        timeout=None,
    ):
        mr_calls.append(
            {
                "case_dir": Path(case_dir),
                "run_mesh": run_mesh,
                "n_processors": n_processors,
                "config": config,
                "cleanup_staged": cleanup_staged,
                "timeout": timeout,
            }
        )
        return (
            CommandResult(
                command="foamMultiRun",
                returncode=0,
                stdout="smoothSolver: Solving for h, Initial residual = 0.01, Final residual = 1e-5, No Iterations 2\n",
                stderr="",
                duration_seconds=0.25,
            ),
            {"h": [1e-5]},
        )

    import butterfly_openfoam.multiregion as bf_mr

    monkeypatch.setattr(bf_mr, "run_multiregion_case", _fake_run_multiregion_case)

    # Auto-detects regionSolvers -> delegates to run_multiregion_case (never calls single-region foamRun)
    res, residuals = run_umcf_case(mr_case)
    assert res.ok
    assert res.command == "foamMultiRun"
    assert residuals == {"h": [1e-5]}
    assert single_cmds == []
    assert len(mr_calls) == 1
    assert mr_calls[-1]["case_dir"] == mr_case.resolve()
    assert mr_calls[-1]["run_mesh"] is True
    assert mr_calls[-1]["n_processors"] == 1
    assert mr_calls[-1]["cleanup_staged"] is True
    assert mr_calls[-1]["timeout"] is None

    # mesh_backend="none" -> run_mesh=False, forwards parallel & timeout args
    run_umcf_case(
        mr_case,
        mesh_backend="none",
        n_processors=4,
        cleanup_staged=False,
        timeout=300.0,
    )
    assert mr_calls[-1]["run_mesh"] is False
    assert mr_calls[-1]["n_processors"] == 4
    assert mr_calls[-1]["cleanup_staged"] is False
    assert mr_calls[-1]["timeout"] == 300.0

    # Legacy run_block_mesh=False -> run_mesh=False
    run_umcf_case(mr_case, run_block_mesh=False)
    assert mr_calls[-1]["run_mesh"] is False

    # Explicit multi_region=True forces delegation even without regionSolvers in controlDict
    single_case = tmp_path / "single_run_case"
    (single_case / "system").mkdir(parents=True)
    (single_case / "system" / "controlDict").write_text("solver urbanMicroclimate;\n", encoding="utf-8")
    run_umcf_case(single_case, multi_region=True)
    assert mr_calls[-1]["case_dir"] == single_case.resolve()
    assert single_cmds == []

    # Explicit multi_region=False forces single-region foamRun path
    run_umcf_case(mr_case, mesh_backend="none", multi_region=False)
    assert single_cmds == [["foamRun", "-solver", "urbanMicroclimate"]]


def test_write_umcf_case_real_multiregion_settings_end_to_end(tmp_path: Path):
    """End-to-end test with real butterfly.solver.MultiRegionSettings & butterfly_openfoam.multiregion."""
    from butterfly.solver import MultiRegionSettings, RegionSpec, SolidMaterial

    model = _make_box_umcf_model(multi_region=False)
    model.solver_settings.multi_region = MultiRegionSettings(
        regions=[
            RegionSpec(name="air", solver="fluid", initial_temperature_k=300.0),
            RegionSpec(
                name="building",
                solver="solid",
                solid_material=SolidMaterial.concrete(),
                initial_temperature_k=295.0,
                cell_zone_box=((2.0, 1.0, 0.0), (4.0, 3.0, 2.0)),
            ),
        ]
    )

    assert umcf_writer.is_multiregion_umcf_model(model) is True
    case_dir = write_umcf_case(model, tmp_path / "real_umcf_mr")

    assert umcf_writer.is_multiregion_case(case_dir) is True
    ctrl = FoamFile.from_file(case_dir / "system" / "controlDict")
    assert ctrl.data["regionSolvers"]["air"] == "urbanMicroclimate"
    assert ctrl.data["regionSolvers"]["building"] == "solid"
    assert (case_dir / "system" / "createZonesDict").is_file()
    assert (case_dir / "constant" / "building" / "physicalProperties").is_file()
    assert (case_dir / "0" / "building" / "T").is_file()

    # All 5 UMCF constant/air/*Properties dicts + FoamQuoted("W/m2") + 0/air/w
    for fname in (
        "solarLoadProperties",
        "grassProperties",
        "waterSurfaceProperties",
        "vegetationProperties",
        "soilMaterialProperties",
    ):
        assert (case_dir / "constant" / "air" / fname).is_file(), f"Missing constant/air/{fname}"
    assert '"W/m2"' in (case_dir / "constant" / "air" / "solarLoadProperties").read_text(encoding="utf-8")

    w_file = FoamFile.from_file(case_dir / "0" / "air" / "w")
    assert w_file.data["dimensions"].as_tuple() == (0, 0, 0, 0, 0, 0, 0)
    assert w_file.data["boundaryField"]["water"]["type"] == "fixedValue"
    assert w_file.data["boundaryField"][".*_to_.*"]["type"] == "zeroGradient"
    assert (case_dir / "system" / "air" / "fvSchemes").is_file()
    assert (case_dir / "system" / "air" / "fvSolution").is_file()


def test_run_umcf_case_adapts_dict_return_from_run_multiregion_case(tmp_path: Path, monkeypatch):
    """Verify run_umcf_case converts the real dict return of run_multiregion_case to (CommandResult, residuals)."""
    mr_case = tmp_path / "mr_dict_case"
    (mr_case / "system").mkdir(parents=True)
    (mr_case / "system" / "controlDict").write_text(
        "regionSolvers\n{\n    air urbanMicroclimate;\n    building solid;\n}\n",
        encoding="utf-8",
    )

    def _fake_run_mr_dict(
        case_dir,
        *,
        run_mesh=True,
        n_processors=1,
        config=None,
        cleanup_staged=True,
        stream_callback=None,
        timeout=None,
    ):
        return {
            "ok": True,
            "exit_code": 0,
            "duration_seconds": 1.25,
            "regions": ["air", "building"],
            "region_solvers": {"air": "urbanMicroclimate", "building": "solid"},
            "check_mesh_by_region": {},
            "residuals": {"h": [1e-2, 1e-5], "e": [1e-3, 1e-6]},
            "final_residuals": {"h": 1e-5, "e": 1e-6},
            "log_file": str(Path(case_dir) / "log.foamMultiRun"),
            "case_dir": str(case_dir),
        }

    import butterfly_openfoam.multiregion as bf_mr

    monkeypatch.setattr(bf_mr, "run_multiregion_case", _fake_run_mr_dict)

    res, residuals = run_umcf_case(mr_case)
    assert isinstance(res, CommandResult)
    assert res.ok is True
    assert res.returncode == 0
    assert res.command == "foamMultiRun"
    assert res.duration_seconds == pytest.approx(1.25)
    assert residuals == {"h": [1e-2, 1e-5], "e": [1e-3, 1e-6]}


@pytest.mark.wsl_live
def test_umcf_source_directions_in_insulated_channel(tmp_path):
    """Check the loaded module's heat, water and momentum signs against controls."""
    import re
    from statistics import mean
    from butterfly_openfoam.wsl import run_command, staged_case
    from butterfly_umcf.properties import (
        GrassProperties, SoilMaterialProperties, SolarLoadProperties, WaterSurfaceProperties,
    )

    cases = ("baseline", "sun", "grass", "dry_tree", "wet_tree")
    for name in cases:
        model = _make_box_umcf_model()
        # The existing fixture calls the bottom patch 'water'. Make it an
        # insulated, impermeable no-slip wall so it cannot heat or humidify the air.
        model.surfaces[2].boundary_condition = WallBC(no_slip=True)
        model.solver_settings.end_time = 120
        model.solver_settings.write_interval = 120
        props = model.properties.umcf
        props.water_surface = WaterSurfaceProperties()
        props.soil_material = SoilMaterialProperties()
        props.vegetation = VegetationProperties()
        props.solar_load = SolarLoadProperties()
        props.grass = GrassProperties()
        if name != "baseline":
            props.solar_load.add_load("sun", ["water"], [500.0])
        if name == "grass":
            props.grass.add_feature("lawn", ["water"], height=0.1,
                                    leaf_area_index=2.0, soil_moisture=0.4)
        if name.endswith("_tree"):
            props.vegetation.add_feature(
                "tree", ["water"], height=2.0, leaf_area_index=0.4,
                moisture_availability=0.0 if name == "dry_tree" else 0.8,
            )
        write_umcf_case(model, tmp_path / name)

    # One staging round-trip. Always use the same 10x4x4 mesh and initial state.
    with staged_case(tmp_path, cleanup=True) as folder:
        command = (
            "mkdir -p postProcessing && for c in " + " ".join(cases) + "; do "
            "(cd \"$c\" && blockMesh > log.mesh && "
            "foamRun -solver urbanMicroclimate > log.run) || exit 1; "
            'cp -r "$c/$(foamListTimes -case "$c" -latestTime)" "postProcessing/$c" || exit 1; done'
        )
        run = run_command(command, cwd=folder, timeout=240)
        assert run.ok, run.stderr[-1500:]

    def internal(folder, field):
        text = (folder / field).read_text(encoding="utf-8")
        raw = text.split("internalField", 1)[1].split(";", 1)[0].strip()
        if raw.startswith("uniform"):
            return [float(raw.split()[1])] * 160
        data = raw.split("(", 1)[1].rsplit(")", 1)[0]
        if field == "U":
            return [float(v.split()[0]) for v in re.findall(r"\(([^)]+)\)", data)]
        return [float(v) for v in data.split()]

    values = {}
    for name in cases:
        last = tmp_path / "postProcessing" / name
        # blockMesh numbers the bottom layer first (10 axial x 4 transverse).
        values[name] = (mean(internal(last, "T")), mean(internal(last, "w")),
                        mean(internal(last, "U")[:40]))
    print("Channel mean T [K], w [kg/kg], bottom Ux [m/s]:", values)
    base, sun, lawn, dry, wet = (values[k] for k in cases)
    assert sun[0] > base[0] + 0.01, values
    assert lawn[0] < sun[0] and lawn[1] > sun[1], values
    assert dry[2] < sun[2], values
    assert dry[0] > wet[0] and dry[1] < wet[1], values
