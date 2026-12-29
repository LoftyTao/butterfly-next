"""Tests for UMCF schemas, top-level Model (.bfjson), and SimulationResult schemas."""
import pytest
from pydantic import ValidationError

from butterfly_schema.boundarycondition import ABLInletBC, PressureOutletBC, WallBC
from butterfly_schema.geometry import BoundingBox3D, Face3D, Mesh3D, Point3D, Vector3D
from butterfly_schema.mesh import MeshQualityReport
from butterfly_schema.model import (
    BoundarySurface,
    BoundarySurfaceProperties,
    Model,
    ModelProperties,
    StudyType,
    Units,
    Zone,
    ZoneProperties,
)
from butterfly_schema.probe import PostProcessSettings, ProbeCloud
from butterfly_schema.result import (
    MeshResult,
    ProbeResult,
    SimulationResult,
    WindComfortResult,
)
from butterfly_schema.umcf import (
    GrassFeature,
    GrassProperties,
    HAMMaterialProperties,
    SoilMaterialFeature,
    SoilMaterialProperties,
    SolarLoadEntry,
    SolarLoadProperties,
    UMCFModelProperties,
    UMCFSurfaceProperties,
    UMCFZoneProperties,
    VegetationFeature,
    VegetationProperties,
    WaterSurfaceFeature,
    WaterSurfaceProperties,
    WindRoseSettings,
)


def _sample_face(z: float = 0.0) -> Face3D:
    return Face3D(
        boundary=[[0.0, 0.0, z], [10.0, 0.0, z], [10.0, 10.0, z], [0.0, 10.0, z]]
    )


def test_umcf_schemas_aligned_with_local_v13_spec():
    umcf_model = UMCFModelProperties(
        water_surface=WaterSurfaceProperties(
            water_surface_model='fixedTemperature',
            surfaces={
                'pond': WaterSurfaceFeature(
                    patches=['water_patch'],
                    temperature=292.0,
                    depth=1.5,
                    humidity_ratio=0.015,
                )
            },
        ),
        grass=GrassProperties(
            grass_model='simpleGrass',
            features={
                'lawn': GrassFeature(
                    patches=['grass_patch'],
                    height=0.08,
                    leaf_area_index=2.5,
                    soil_moisture=0.6,
                )
            },
        ),
        soil_material=SoilMaterialProperties(
            soil_material_model='metadata',
            features={
                'park_soil': SoilMaterialFeature(
                    patches=['ground_patch'],
                    soil_type='sandy_loam',
                    moisture=0.35,
                )
            },
        ),
        solar_load=SolarLoadProperties(
            solar_load_model='metadata',
            loads={
                'noon_flux': SolarLoadEntry(
                    patches=['building_south'],
                    values=[650.0, 620.0],
                    units='W/m2',
                )
            },
        ),
        vegetation=VegetationProperties(
            vegetation_model='simplifiedVegetation',
            kc=0.6,
            min_cell_size_factor=0.5,
            features={
                'street_trees': VegetationFeature(
                    patches=['tree_canopy'],
                    height=8.0,
                    leaf_area_index=3.5,
                    moisture_availability=0.75,
                    leaf_area_density=1.2,
                )
            },
        ),
        wind_rose=WindRoseSettings(directions_deg=[0, 90, 180, 270]),
        ambient_temperature_schedule=[(0.0, 300.0), (3600.0, 303.0)],
    )
    reloaded = UMCFModelProperties.model_validate(umcf_model.model_dump())
    assert reloaded.solver_module == 'urbanMicroclimate'
    assert reloaded.water_surface.water_surface_model == 'fixedTemperature'
    assert reloaded.vegetation.vegetation_model == 'simplifiedVegetation'

    with pytest.raises(ValidationError):
        WaterSurfaceProperties(water_surface_model='invalidModel')

    ham = HAMMaterialProperties(material_model='Hamstad1Brick', porosity=0.25)
    surf_umcf = UMCFSurfaceProperties(land_cover='building', ham_material=ham)
    zone_umcf = UMCFZoneProperties(zone_kind='vegetation', leaf_area_density=1.4)
    assert surf_umcf.ham_material.material_model == 'Hamstad1Brick'
    assert zone_umcf.leaf_area_density == pytest.approx(1.4)


def test_full_model_validation_and_json_roundtrip():
    model = Model(
        identifier='urban_canyon_01',
        display_name='Urban Canyon Study',
        study_type=StudyType.umcf,
        units=Units.meters,
        surfaces=[
            BoundarySurface(
                identifier='ground',
                geometry=_sample_face(0.0),
                boundary_condition=WallBC(roughness_z0=0.05),
                surface_type='Ground',
                refinement_level=[1, 2],
                n_surface_layers=3,
                properties=BoundarySurfaceProperties(
                    umcf=UMCFSurfaceProperties(land_cover='grass'),
                    custom_ext={'tag': 'ground_v1'},
                ),
            ),
            BoundarySurface(
                identifier='inlet',
                geometry=_sample_face(5.0),
                boundary_condition=ABLInletBC(reference_velocity=5.0),
                surface_type='Inlet',
            ),
            BoundarySurface(
                identifier='outlet',
                geometry=_sample_face(10.0),
                boundary_condition=PressureOutletBC(gauge_pressure=0.0),
                surface_type='Outlet',
            ),
        ],
        zones=[
            Zone(
                identifier='tree_canopy',
                role='vegetation_canopy',
                bounding_box=BoundingBox3D(
                    min_point=Point3D(x=2, y=2, z=2),
                    max_point=Point3D(x=6, y=6, z=8),
                ),
                properties=ZoneProperties(
                    umcf=UMCFZoneProperties(zone_kind='vegetation', leaf_area_density=1.5)
                ),
            )
        ],
        post_process=PostProcessSettings(
            probe_clouds=[
                ProbeCloud(
                    identifier='ped_probes',
                    points=[Point3D(x=5, y=5, z=1.5)],
                    fields=['U', 'p', 'T', 'w'],
                )
            ]
        ),
        properties=ModelProperties(
            openfoam={'dialect': 'foundation_v13'},
            umcf=UMCFModelProperties(),
            honeybee={'source_model': 'district.hbjson'},
            third_party={'experimental': True},
        ),
    )

    json_str = model.model_dump_json()
    restored = Model.model_validate_json(json_str)
    assert restored.identifier == 'urban_canyon_01'
    assert restored.properties.model_dump()['third_party'] == {'experimental': True}
    assert restored.surfaces[0].properties.model_dump()['custom_ext'] == {'tag': 'ground_v1'}


def test_model_rejects_duplicate_ids_and_bad_refinement_level():
    s = BoundarySurface(identifier='dup_wall', geometry=_sample_face())
    with pytest.raises(ValidationError):
        Model(identifier='bad_model', surfaces=[s, s])

    with pytest.raises(ValidationError):
        BoundarySurface(
            identifier='bad_ref',
            geometry=_sample_face(),
            refinement_level=[3, 1],
        )

    with pytest.raises(ValidationError):
        Model(identifier='extra_key_model', unexpected_root_field=123)


def test_simulation_result_schemas():
    mesh = Mesh3D(
        vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0]],
        faces=[[0, 1, 2]],
    )
    sim_res = SimulationResult(
        case_id='canyon_run_01',
        time_step=500.0,
        converged=True,
        mesh_quality=MeshQualityReport(passed=True, n_cells=5000),
        residuals={'Ux': [1.0, 1e-3, 5e-5], 'p': [1.0, 5e-3, 8e-5]},
        probe_results={
            'ped_grid': ProbeResult(
                identifier='ped_grid',
                time_step=500.0,
                points=[Point3D(x=1, y=1, z=1.5), Point3D(x=999, y=999, z=1.5)],
                fields={
                    'U': [Vector3D(x=3.1, y=0.2, z=0.0), None],
                    'p': [0.5, None],
                },
                mesh=mesh,
            )
        },
        mesh_results={
            'slice_z15': MeshResult(
                identifier='slice_z15',
                time_step=500.0,
                mesh=mesh,
                fields={'p': [0.1, 0.2, 0.3]},
            )
        },
        wind_comfort=WindComfortResult(
            identifier='ped_comfort',
            standard='lawson_lddc',
            points=[Point3D(x=1, y=1, z=1.5)],
            categories=['Sitting'],
            exceedance_probabilities={'4.0': [0.02]},
            safety_exceeded=[False],
        ),
    )
    restored = SimulationResult.model_validate_json(sim_res.model_dump_json())
    assert restored.probe_results['ped_grid'].fields['U'][1] is None
    assert restored.wind_comfort.categories == ['Sitting']
