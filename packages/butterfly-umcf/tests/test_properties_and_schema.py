"""Unit tests for UMCF domain properties, butterfly-core hooks, and butterfly-schema parity."""
from __future__ import annotations

import json
import pytest
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D

import butterfly
from butterfly.boundarycondition import ABLInletBC, PressureOutletBC, WallBC
from butterfly.geometry import BoundingBox3D
from butterfly.model import Model
from butterfly.surface import BoundarySurface
from butterfly.zone import Zone
from butterfly_schema.model import Model as SchemaModel
from butterfly_schema.umcf import (
    HAMMaterialProperties as SchemaHAM,
    UMCFModelProperties as SchemaUMCFModel,
    UMCFSurfaceProperties as SchemaUMCFSurface,
    UMCFZoneProperties as SchemaUMCFZone,
)

from butterfly_umcf.properties import (
    GrassFeature,
    GrassProperties,
    HAMCouplingSettings,
    HAMMaterialLayer,
    HAMMaterialProperties,
    HAMRegionConfig,
    ModelUMCFProperties,
    SoilMaterialFeature,
    SoilMaterialProperties,
    SolarLoadEntry,
    SolarLoadProperties,
    SurfaceUMCFProperties,
    UMCFWeatherConfig,
    VegetationFeature,
    VegetationProperties,
    WaterSurfaceFeature,
    WaterSurfaceProperties,
    WindRoseSettings,
    ZoneUMCFProperties,
)


def _sample_face(z: float = 0.0) -> Face3D:
    return Face3D([Point3D(0, 0, z), Point3D(10, 0, z), Point3D(10, 10, z), Point3D(0, 10, z)])


def test_butterfly_auto_discovers_umcf_extension():
    assert "butterfly_umcf" in butterfly.extensions
    m = Model("umcf_discovery_test", study_type="umcf")
    assert isinstance(m.properties.umcf, ModelUMCFProperties)
    assert hasattr(m, "to_umcf_case")

    s = BoundarySurface("ground", _sample_face(0.0), WallBC())
    assert isinstance(s.properties.umcf, SurfaceUMCFProperties)

    z = Zone("canopy", role="vegetation_canopy")
    assert isinstance(z.properties.umcf, ZoneUMCFProperties)


def test_all_umcf_property_classes_validation_and_roundtrip():
    ws = WaterSurfaceProperties(water_surface_model="fixedTemperature", albedo=0.06, emissivity=0.97)
    ws.add_surface("pond", ["water_patch"], temperature=294.0, depth=1.2, humidity_ratio=0.015)
    assert WaterSurfaceProperties.from_dict(ws.to_dict()) == ws
    with pytest.raises(ValueError):
        WaterSurfaceProperties(water_surface_model="invalid")

    gr = GrassProperties(grass_model="simpleGrass", stomatal_resistance=110.0, roughness=0.04, albedo=0.22)
    gr.add_feature("lawn", ["grass_patch"], height=0.08, leaf_area_index=2.5, soil_moisture=0.6)
    assert GrassProperties.from_dict(gr.to_dict()) == gr
    with pytest.raises(ValueError):
        GrassProperties(grass_model="badGrass")

    sm = SoilMaterialProperties(soil_material_model="metadata", thermal_conductivity=1.5, density=1700.0)
    sm.add_feature("park_soil", ["soil_patch"], soil_type="sandy_loam", moisture=0.35)
    assert SoilMaterialProperties.from_dict(sm.to_dict()) == sm

    sl = SolarLoadProperties(
        solar_load_model="metadata",
        direct_irradiance=700.0,
        diffuse_irradiance=130.0,
        solar_direction=(0.0, -0.5, -0.866),
        sky_temperature=278.0,
        use_ray_tracing=True,
    )
    sl.add_load("facade_solar", ["wall_south"], [620.0, 580.0])
    assert SolarLoadProperties.from_dict(sl.to_dict()) == sl

    vg = VegetationProperties(
        vegetation_model="simplifiedVegetation",
        kc=0.65,
        min_cell_size_factor=0.5,
        drag_coefficient=0.22,
        leaf_area_density=1.3,
        leaf_width=0.04,
        stomatal_resistance=140.0,
    )
    vg.add_feature("trees", ["canopy_zone"], height=7.5, leaf_area_index=3.4, moisture_availability=0.75)
    assert VegetationProperties.from_dict(vg.to_dict()) == vg

    ham = HAMMaterialProperties(
        material_model="Hamstad1Brick",
        density=1900.0,
        specific_heat=840.0,
        thermal_conductivity=0.9,
        porosity=0.24,
        thickness_m=0.25,
        n_solid_layers=8,
    )
    assert HAMMaterialProperties.from_dict(ham.to_dict()) == ham
    assert SchemaHAM.model_validate(ham.to_dict()).material_model == "Hamstad1Brick"

    wr = WindRoseSettings.from_n_directions(12, comfort_criteria="Lawson_LDDC")
    assert wr.n_directions == 12
    assert wr.comfort_criteria == "lawson_lddc"
    wr_nen = WindRoseSettings.from_n_directions(16, comfort_criteria="NEN8100")
    assert wr_nen.n_directions == 16
    assert wr_nen.comfort_criteria == "nen_8100"
    assert WindRoseSettings.from_dict(wr_nen.to_dict()) == wr_nen


def test_full_model_roundtrip_and_butterfly_schema_validation():
    ham = HAMMaterialProperties(material_model="Hamstad2Concrete", thickness_m=0.35)
    s_ground = BoundarySurface("ground", _sample_face(0.0), WallBC(roughness_z0=0.05), surface_type="Ground")
    s_ground.properties.umcf.land_cover = "grass"
    s_ground.properties.umcf.albedo = 0.25
    s_ground.properties.umcf.emissivity = 0.94
    s_ground.properties.umcf.solar_flux_w_m2 = 520.0
    s_ground.properties.umcf.ham_material = ham

    s_inlet = BoundarySurface("inlet", _sample_face(5.0), ABLInletBC(reference_velocity=4.5), surface_type="Inlet")
    s_outlet = BoundarySurface("outlet", _sample_face(10.0), PressureOutletBC(), surface_type="Outlet")

    z_veg = Zone(
        "street_trees",
        role="vegetation_canopy",
        bounding_box=BoundingBox3D(Point3D(2, 2, 1), Point3D(6, 6, 7)),
    )
    z_veg.properties.umcf.zone_kind = "vegetation"
    z_veg.properties.umcf.leaf_area_density = 1.4
    z_veg.properties.umcf.drag_coefficient = 0.2
    z_veg.properties.umcf.stomatal_resistance = 160.0

    model = Model(
        "urban_microclimate_01",
        surfaces=[s_ground, s_inlet, s_outlet],
        zones=[z_veg],
        study_type="umcf",
    )
    model.properties.umcf.water_surface.add_surface("canal", ["ground"], temperature=292.5, depth=1.0)
    model.properties.umcf.grass.add_feature("lawn", ["ground"], height=0.1, leaf_area_index=2.2)
    model.properties.umcf.soil_material.add_feature("loam", ["ground"], soil_type="loam", moisture=0.35)
    model.properties.umcf.solar_load.add_load("noon", ["ground"], [520.0])
    model.properties.umcf.vegetation.add_feature("trees", ["street_trees"], height=6.0, leaf_area_index=3.2)
    model.properties.umcf.wind_rose = WindRoseSettings.from_n_directions(8, comfort_criteria="NEN8100")
    model.properties.umcf.initial_humidity_ratio = 0.009
    model.properties.umcf.ambient_temperature_schedule = [(0.0, 298.15), (3600.0, 301.15)]
    model.properties.umcf.ambient_humidity_schedule = [(0.0, 0.009), (3600.0, 0.010)]

    # 1. Validate sub-dicts directly against butterfly_schema.umcf (strict extra='forbid')
    model_dict = model.to_dict()
    SchemaUMCFModel.model_validate(model_dict["properties"]["umcf"])
    SchemaUMCFSurface.model_validate(model_dict["surfaces"][0]["properties"]["umcf"])
    SchemaUMCFZone.model_validate(model_dict["zones"][0]["properties"]["umcf"])

    # 2. Validate entire .bfjson Model against butterfly_schema.model.Model
    validated = SchemaModel.model_validate_json(json.dumps(model_dict))
    assert validated.properties.umcf is not None
    assert validated.properties.umcf.solver_module == "urbanMicroclimate"
    assert validated.properties.umcf.water_surface.water_surface_model == "fixedTemperature"
    assert validated.surfaces[0].properties.umcf.ham_material.material_model == "Hamstad2Concrete"
    assert validated.zones[0].properties.umcf.leaf_area_density == pytest.approx(1.4)

    # 3. Round-trip back through butterfly-core Model.from_dict (both dict & Pydantic Enum model_dump)
    restored = Model.from_dict(model_dict)
    assert restored.properties.umcf.is_equivalent(model.properties.umcf)
    assert restored.surfaces[0].properties.umcf.is_equivalent(s_ground.properties.umcf)
    assert restored.zones[0].properties.umcf.is_equivalent(z_veg.properties.umcf)

    restored_from_pydantic_dump = Model.from_dict(validated.model_dump())
    assert restored_from_pydantic_dump.properties.umcf.is_equivalent(model.properties.umcf)
    assert restored_from_pydantic_dump.surfaces[0].properties.umcf.is_equivalent(s_ground.properties.umcf)
    assert restored_from_pydantic_dump.zones[0].properties.umcf.is_equivalent(z_veg.properties.umcf)

    # 4. Duplicate & reset_to_default
    dup = model.duplicate()
    assert dup.properties.umcf.is_equivalent(model.properties.umcf)
    dup.properties.umcf.reset_to_default()
    assert dup.properties.umcf.water_surface.water_surface_model == "none"
    assert not dup.properties.umcf.is_equivalent(model.properties.umcf)


def test_cooperative_umcf_ham_model_schema_and_writer_routing(tmp_path):
    """Verify UMCF Surface Props (grass), UMCF Vegetation (canopy), UMCF Weather, and HAM Regions cooperate on one Model."""
    from ladybug_geometry.geometry3d.plane import Plane
    from ladybug_geometry.geometry3d.pointvector import Vector3D
    from ladybug_geometry.geometry3d.polyface import Polyface3D
    from butterfly.face import Face
    from butterfly.mesh import BlockMeshSettings, MeshSettings
    from butterfly.solver import SolverSettings
    from butterfly_umcf.ham import is_coupled_ham_model, model_to_ham_request
    from butterfly_umcf.writer import write_umcf_case

    def _box_faces(prefix, x0, y0, z0, x1, y1, z1):
        pl = Plane(n=Vector3D(0, 0, 1), o=Point3D(x0, y0, z0), x=Vector3D(1, 0, 0))
        pf = Polyface3D.from_box(x1 - x0, y1 - y0, z1 - z0, base_plane=pl)
        return [Face(f"{prefix}_{i}", f3d, WallBC(), surface_type="Building") for i, f3d in enumerate(pf.faces)]

    model = Model(
        "coop_canyon_test",
        surfaces=_box_faces("bw", 50, 100, 0, 60, 150, 10) + _box_faces("be", 70, 100, 0, 80, 150, 10),
        mesh_settings=MeshSettings(
            backend="blockMesh",
            block_mesh=BlockMeshSettings(Point3D(0, 0, 0), Point3D(230, 250, 60), cell_size=5.0),
        ),
        solver_settings=SolverSettings(solver="bfUrbanHAM", dialect="foundation_v13", end_time=60.0),
        study_type="umcf",
    )
    umcf = model.properties.umcf
    umcf.solver_module = "bfUrbanHAM"
    umcf.multi_region = True
    umcf.weather = UMCFWeatherConfig(wind_speed=4.5, wind_dir=270.0, temp_offset=1.5)
    soil = HAMMaterialLayer(zone="soil", model="Soil", thickness=2.0, n_layers=12, density=1150.0, capacity=650.0, conductivity=1.5)
    brick = HAMMaterialLayer(zone="brick", model="Hamstad5Brick", thickness=0.09, n_layers=8)
    umcf.ham = HAMCouplingSettings(
        hours=2,
        iterations=60,
        max_solid_step=30.0,
        mesh_mode="block_mesh",
        roughness_z0=0.03,
        regions=[
            HAMRegionConfig(name="street", materials=[soil], bbox=((60, 100, -2), (70, 150, 0)), albedo=0.15),
            HAMRegionConfig(name="leeward", materials=[brick], bbox=((59.91, 100, 0), (60, 150, 10))),
            HAMRegionConfig(name="windward", materials=[brick], bbox=((70, 100, 0), (70.09, 150, 10))),
        ],
    )
    # Grass via UMCF GrassProperties + Tree canopy via UMCF VegetationProperties & Zone
    umcf.grass.add_feature("street_grass", ["street"], leaf_area_index=2.4)
    vz = Zone("trees", role="vegetation_canopy", bounding_box=BoundingBox3D(Point3D(64, 120, 4), Point3D(66, 130, 8)))
    vz.properties.umcf.leaf_area_density = 1.2
    model.add_zone(vz)
    umcf.vegetation.kc = 0.55
    umcf.vegetation.add_feature("trees", ["trees"], height=4.0, leaf_area_index=4.8, leaf_area_density=1.2)

    # Strict Pydantic v2 schema validation & roundtrip
    payload = model.to_dict()
    SchemaUMCFModel.model_validate(payload["properties"]["umcf"])
    validated = SchemaModel.model_validate(payload)
    assert validated.properties.umcf.solver_module == "bfUrbanHAM"
    assert len(validated.properties.umcf.ham.regions) == 3

    restored = Model.from_dict(payload)
    assert restored.properties.umcf.is_equivalent(model.properties.umcf)
    assert is_coupled_ham_model(restored)

    # Verify cooperative translation & unified write_umcf_case routing
    req = model_to_ham_request(restored)
    assert req["mesh"]["mode"] == "block_mesh"
    assert len(req["mesh"]["building_bboxes"]) == 2
    street_reg = next(r for r in req["regions"] if r["name"] == "street")
    veg_reg = next(r for r in req["regions"] if r["role"] == "vegetation")
    assert street_reg["grass_lai"] == pytest.approx(2.4)
    assert veg_reg["lad"] == pytest.approx(1.2)
    assert veg_reg["kc"] == pytest.approx(0.55)

    out_dir = write_umcf_case(restored, tmp_path / "coop_case")
    assert "application bfUrbanHAM;" in (out_dir / "system/controlDict").read_text()
    assert "endTime 7200;" in (out_dir / "system/controlDict").read_text()
    assert "LAI 2.4;" in (out_dir / "constant/air/grassProperties").read_text()
    assert "LAD 1.2);" in (out_dir / "system/air/setFieldsDict").read_text()
    assert "0.55;" in (out_dir / "constant/air/vegetationProperties").read_text()


def test_ham_set_hierarchy_room_face_model_and_auto_grouping(tmp_path):
    """Verify HAMSet / HAMConstruction hierarchy (Face > Room > Model), schema parity, and auto-derivation."""
    from butterfly.face import Face
    from butterfly.mesh import BlockMeshSettings, MeshSettings, SnappyHexMeshSettings
    from butterfly.room import Room
    from butterfly_schema.umcf import (
        HAMConstruction as SchemaHAMConstruction,
        HAMSet as SchemaHAMSet,
    )
    from butterfly_umcf.ham import is_coupled_ham_model, model_to_ham_request
    from butterfly_umcf.properties import HAMConstruction, HAMSet
    from butterfly_umcf.writer import write_umcf_case

    # 1. Preset roundtrip and strict Pydantic v2 validation
    hs_default = HAMSet.from_preset("UrbanDistrict")
    hs_timber = HAMSet.from_preset("TimberDistrict")
    assert HAMSet.from_dict(hs_default.to_dict()) == hs_default
    assert SchemaHAMSet.model_validate(hs_default.to_dict()).identifier == "UrbanDistrict"
    assert SchemaHAMConstruction.model_validate(hs_timber.wall_construction.to_dict()).identifier == "timber_insul_wall"

    # 2. Urban district with 3 BF Rooms: 2 inherit Model HAMSet, 1 overrides with TimberDistrict + custom indoor_temp
    r1 = Room.from_box("bldg_a", origin=(0, 0, 0), width=10, depth=10, height=12)
    r2 = Room.from_box("bldg_b", origin=(20, 0, 0), width=10, depth=10, height=12)
    r3 = Room.from_box("bldg_timber", origin=(40, 0, 0), width=10, depth=10, height=12)
    r3.properties.umcf.zone_kind = "solid"
    r3.properties.umcf.ham_set = hs_timber
    r3.properties.umcf.indoor_temp_k = 297.15

    gnd_f3d = Face3D([Point3D(-30, -30, 0), Point3D(80, -30, 0), Point3D(80, 40, 0), Point3D(-30, 40, 0)])
    gnd_face = Face("ground", gnd_f3d, WallBC(), surface_type="Ground")

    model = Model.from_rooms_and_faces(
        identifier="district_ham_set_demo",
        rooms=[r1, r2, r3],
        faces=[gnd_face],
        mesh_settings=MeshSettings(
            backend="snappyHexMesh",
            block_mesh=BlockMeshSettings(Point3D(-30, -30, 0), Point3D(80, 40, 50), cell_size=10.0),
            snappy_hex_mesh=SnappyHexMeshSettings(location_in_mesh=Point3D(15, 5, 20)),
        ),
        study_type="umcf",
    )
    model.properties.umcf.ham_set = hs_default
    assert is_coupled_ham_model(model)

    # Validate complete .bfjson with strict Pydantic v2 schema + round-trip via Model.from_dict
    payload = model.to_dict()
    validated = SchemaModel.model_validate(payload)
    assert validated.properties.umcf.ham_set.identifier == "UrbanDistrict"
    restored = Model.from_dict(payload)
    assert is_coupled_ham_model(restored)

    # Auto-derive HAM regions from restored model (simulates GH -> CLI .bfjson handoff!)
    req = model_to_ham_request(restored)
    assert req["mesh"]["mode"] == "snappy_hex_mesh"
    solid_names = [r["name"] for r in req["regions"] if r["role"] == "solid"]
    # r1 + r2 share identical UrbanDistrict signature -> grouped into 1 'buildings' region!
    # r3 has distinct TimberDistrict + 297.15 K -> 2nd building region; plus 'ground'
    assert "buildings" in solid_names
    assert "ground" in solid_names
    assert len(solid_names) == 3
    timber_reg = next(r for r in req["regions"] if r["name"] not in ("buildings", "ground"))
    assert timber_reg["indoor_temp_k"] == pytest.approx(297.15)
    assert timber_reg["materials"][0]["model"] == "Wood"
    assert len(req["mesh"]["building_groups"]) == 2

    # Write full OF13 bfUrbanHAM case and verify both building STLs + coupled BCs exist
    case_dir = write_umcf_case(restored, tmp_path / "district_hamset_case")
    assert (case_dir / "constant/triSurface/buildings.stl").is_file()
    assert (case_dir / f"constant/triSurface/{timber_reg['name']}.stl").is_file()
    assert (case_dir / "constant/triSurface/ground.stl").is_file()
    assert f"buildings {timber_reg['name']} ground" in (case_dir / "system/controlDict").read_text()
    assert timber_reg["name"] in (case_dir / "system/snappyHexMeshDict").read_text()

    # 3. Street canyon (block_mesh) zero-duplicate-geometry HAMSet test
    cw = Room.from_box("bldg_w", origin=(50, 100, 0), width=10, depth=50, height=10)
    ce = Room.from_box("bldg_e", origin=(70, 100, 0), width=10, depth=50, height=10)
    ce.properties.umcf.indoor_temp_k = 296.15
    canyon = Model.from_rooms_and_faces(
        identifier="canyon_hamset_demo",
        rooms=[cw, ce],
        mesh_settings=MeshSettings(
            backend="blockMesh",
            block_mesh=BlockMeshSettings(Point3D(0, 0, 0), Point3D(230, 250, 60), cell_size=5.0),
        ),
        study_type="umcf",
    )
    canyon.properties.umcf.ham_set = HAMSet.from_preset("StreetCanyon")
    canyon_restored = Model.from_dict(canyon.to_dict())
    creq = model_to_ham_request(canyon_restored)
    assert creq["mesh"]["mode"] == "block_mesh"
    c_solids = {r["name"]: r for r in creq["regions"] if r["role"] == "solid"}
    assert set(c_solids.keys()) == {"street", "leeward", "windward"}
    assert c_solids["leeward"]["indoor_temp_k"] == pytest.approx(293.15)
    assert c_solids["windward"]["indoor_temp_k"] == pytest.approx(296.15)
    c_dir = write_umcf_case(canyon_restored, tmp_path / "canyon_hamset_case")
    assert "solid (street leeward windward);" in (c_dir / "system/controlDict").read_text()
