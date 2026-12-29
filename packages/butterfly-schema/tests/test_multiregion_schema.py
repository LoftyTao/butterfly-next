"""Unit tests for OpenFOAM v13 foamMultiRun multi-region schemas and core round-trips."""
import pytest
from ladybug_geometry.geometry3d import Face3D, Point3D
from pydantic import ValidationError

from butterfly.model import Model as CoreModel
from butterfly.solver import (
    MultiRegionSettings as CoreMultiRegionSettings,
    RegionSpec as CoreRegionSpec,
    SolidMaterial as CoreSolidMaterial,
    SolverSettings as CoreSolverSettings,
)
from butterfly.surface import BoundarySurface

import butterfly_schema
from butterfly_schema import (
    MultiRegionMeshingStrategy,
    MultiRegionSettings,
    RegionSolver,
    RegionSpec,
    SolidMaterial,
    SolverSettings,
    get_openapi_schema,
)
from butterfly_schema.model import Model as SchemaModel


def _rect_face(z: float = 0.0) -> Face3D:
    return Face3D([
        Point3D(0, 0, z),
        Point3D(10, 0, z),
        Point3D(10, 10, z),
        Point3D(0, 10, z),
    ])


def test_top_level_schema_exports():
    for name in (
        'SolidMaterial',
        'RegionSpec',
        'MultiRegionSettings',
        'RegionSolver',
        'MultiRegionMeshingStrategy',
    ):
        assert hasattr(butterfly_schema, name)
        assert name in butterfly_schema.__all__


def test_solid_material_schema_validation_and_extra_forbid():
    mat = SolidMaterial(identifier='concrete_slab')
    assert mat.type == 'SolidMaterial'
    assert mat.density == 2200.0
    assert mat.specific_heat == 900.0
    assert mat.thermal_conductivity == 1.5
    assert mat.mol_weight == 50.0
    assert mat.emissivity == 0.9

    with pytest.raises(ValidationError):
        SolidMaterial(identifier='concrete_slab', unknown_key=123)
    with pytest.raises(ValidationError):
        SolidMaterial(identifier='1invalid-id')
    with pytest.raises(ValidationError):
        SolidMaterial(identifier='bad_rho', density=0.0)
    with pytest.raises(ValidationError):
        SolidMaterial(identifier='bad_cv', specific_heat=-1.0)
    with pytest.raises(ValidationError):
        SolidMaterial(identifier='bad_k', thermal_conductivity=0.0)
    with pytest.raises(ValidationError):
        SolidMaterial(identifier='bad_mw', mol_weight=0.0)
    with pytest.raises(ValidationError):
        SolidMaterial(identifier='bad_eps', emissivity=1.5)


def test_region_spec_and_multi_region_schema_validation():
    air = RegionSpec(name='air', solver=RegionSolver.fluid, steady=True)
    solid = RegionSpec(
        name='ground_solid',
        solver='solid',
        steady=False,
        solid_material=SolidMaterial(identifier='soil', density=1600.0, specific_heat=1100.0),
        initial_temperature_k=288.15,
        cell_zone_box=[[0.0, 0.0, -2.0], [10.0, 10.0, 0.0]],
        outer_temperature_k=285.15,
        surface_heat_flux_w_m2=150.0,
        thickness_layers=[0.01, 0.03],
        kappa_layers=[0.04, 1.2],
    )
    mr = MultiRegionSettings(
        regions=[air, solid],
        n_outer_correctors=2,
        n_energy_correctors=2,
        meshing_strategy=MultiRegionMeshingStrategy.extrude_solid,
    )
    assert mr.type == 'MultiRegionSettings'
    assert mr.regions[0].steady is True
    assert mr.regions[1].steady is False

    # extra='forbid' checks
    with pytest.raises(ValidationError):
        RegionSpec(name='air', solver='fluid', bogus=1)
    with pytest.raises(ValidationError):
        MultiRegionSettings(regions=[air, solid], bogus=True)
    with pytest.raises(ValidationError):
        SolverSettings(solver='foamMultiRun', multi_region=mr, bogus=True)

    # Validation edge cases
    with pytest.raises(ValidationError):
        RegionSpec(name='air', solver='unknownModule')
    with pytest.raises(ValidationError):
        RegionSpec(name='wall', solver='solid', cell_zone_box=[[5, 0, 0], [1, 1, 1]])
    with pytest.raises(ValidationError):
        RegionSpec(name='wall', solver='solid', cell_zone_box=[[0, 0, 0]])
    with pytest.raises(ValidationError):
        RegionSpec(name='wall', solver='solid', thickness_layers=[0.01], kappa_layers=[])
    with pytest.raises(ValidationError):
        RegionSpec(name='wall', solver='solid', thickness_layers=[0.0], kappa_layers=[1.0])
    with pytest.raises(ValidationError):
        RegionSpec(name='wall', solver='solid', outer_temperature_k=0.0)
    with pytest.raises(ValidationError):
        MultiRegionSettings(regions=[air])
    with pytest.raises(ValidationError):
        MultiRegionSettings(regions=[air, RegionSpec(name='air', solver='solid')])
    with pytest.raises(ValidationError):
        MultiRegionSettings(regions=[air, solid], n_outer_correctors=0)
    with pytest.raises(ValidationError):
        MultiRegionSettings(regions=[air, solid], n_energy_correctors=0)
    with pytest.raises(ValidationError):
        MultiRegionSettings(regions=[air, solid], meshing_strategy='invalidStrategy')


def test_core_to_schema_full_multiregion_model_roundtrip():
    """Strict round-trip: butterfly-core -> to_dict() -> SchemaModel.model_validate() -> CoreModel.from_dict()."""
    regions = [
        CoreRegionSpec(
            name='air',
            solver='fluid',
            steady=True,
            initial_temperature_k=295.15,
            cell_zone_box=((0.0, 0.0, 0.0), (20.0, 20.0, 10.0)),
        ),
        CoreRegionSpec(
            name='ground_solid',
            solver='solid',
            steady=False,
            solid_material=CoreSolidMaterial.asphalt(),
            initial_temperature_k=290.15,
            cell_zone_box=((0.0, 0.0, -2.0), (20.0, 20.0, 0.0)),
            outer_temperature_k=286.15,
            surface_heat_flux_w_m2=250.0,
            thickness_layers=[0.015, 0.04],
            kappa_layers=[0.035, 0.75],
        ),
        CoreRegionSpec(
            name='wall_solid',
            solver='solid',
            steady=None,
            solid_material=CoreSolidMaterial.concrete(),
            initial_temperature_k=293.15,
        ),
    ]
    mr = CoreMultiRegionSettings(
        regions=regions,
        n_outer_correctors=4,
        n_energy_correctors=2,
        meshing_strategy='createZones',
    )
    ss = CoreSolverSettings(
        solver='foamMultiRun',
        dialect='foundation_v13',
        steady=False,
        end_time=1800.0,
        delta_t=5.0,
        write_interval=300.0,
        multi_region=mr,
    )
    core_model = CoreModel(
        identifier='cht_urban_plaza',
        surfaces=[BoundarySurface('ground', _rect_face(0.0))],
        solver_settings=ss,
        study_type='outdoor',
    )

    raw_dict = core_model.to_dict()
    validated = SchemaModel.model_validate(raw_dict)
    assert validated.solver_settings.solver == 'foamMultiRun'
    assert validated.solver_settings.multi_region is not None
    assert len(validated.solver_settings.multi_region.regions) == 3
    assert validated.solver_settings.multi_region.regions[0].steady is True
    assert validated.solver_settings.multi_region.regions[1].steady is False
    assert validated.solver_settings.multi_region.regions[2].steady is None
    assert validated.solver_settings.multi_region.regions[1].solid_material.identifier == 'asphalt'
    assert validated.solver_settings.multi_region.regions[1].cell_zone_box == [
        [0.0, 0.0, -2.0],
        [20.0, 20.0, 0.0],
    ]

    rebuilt = CoreModel.from_dict(validated.model_dump())
    assert rebuilt.solver_settings == core_model.solver_settings
    assert rebuilt.solver_settings.multi_region == mr

    # Verify all 7 solid material presets validate cleanly through schema
    for preset_name in ('concrete', 'asphalt', 'brick', 'soil', 'insulation', 'wood', 'steel'):
        core_mat = getattr(CoreSolidMaterial, preset_name)()
        schema_mat = SolidMaterial.model_validate(core_mat.to_dict())
        assert CoreSolidMaterial.from_dict(schema_mat.model_dump()) == core_mat


def test_solver_settings_backward_compatibility_without_multiregion():
    core_ss = CoreSolverSettings()
    raw = core_ss.to_dict()
    assert 'multi_region' not in raw

    schema_ss = SolverSettings.model_validate(raw)
    assert schema_ss.multi_region is None

    rebuilt_ss = CoreSolverSettings.from_dict(schema_ss.model_dump())
    assert rebuilt_ss.multi_region is None
    assert rebuilt_ss == core_ss


def test_openapi_302_export_includes_multiregion_models():
    for inheritance in (False, True):
        oa = get_openapi_schema(inheritance=inheritance, add_discriminator=True)
        assert oa['openapi'] == '3.0.2'
        schemas = oa['components']['schemas']
        assert '$defs' not in schemas
        for name in (
            'SolidMaterial',
            'RegionSpec',
            'MultiRegionSettings',
            'RegionSolver',
            'MultiRegionMeshingStrategy',
            'SolverSettings',
        ):
            assert name in schemas, f'Missing {name} in OpenAPI schemas (inheritance={inheritance})'

        # Verify OpenAPI 3.0.2 compatibility: no JSON Schema 2020-12 prefixItems
        assert 'prefixItems' not in str(schemas['RegionSpec'])
