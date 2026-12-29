"""Tests for boundary conditions, turbulence, mesh, probes, and solver schemas."""
import pytest
from pydantic import TypeAdapter, ValidationError

from butterfly_schema.boundarycondition import (
    ABLInletBC,
    BoundaryConditionUnion,
    CoupledThermalBC,
    EmptyBC,
    HumanRespirationBC,
    OpeningBC,
    PressureOutletBC,
    RecirculationBC,
    SymmetryBC,
    VelocityInletBC,
    WallBC,
)
from butterfly_schema.geometry import BoundingBox3D, Point3D, Vector3D
from butterfly_schema.mesh import (
    BlockMeshSettings,
    CFMeshSettings,
    LayerSettings,
    MeshQualityReport,
    MeshQualityThresholds,
    MeshSettings,
    RefinementRegion,
    SnappyHexMeshSettings,
)
from butterfly_schema.probe import (
    CuttingPlane,
    IsoSurface,
    PatchSample,
    PostProcessSettings,
    ProbeCloud,
    StreamLines,
)
from butterfly_schema.result import IAQResult
from butterfly_schema.solver import (
    IndoorAirflowRecipe,
    IndoorBuoyancyRecipe,
    IndoorCO2Recipe,
    OutdoorWindRecipe,
    RecipeUnion,
    SolverSettings,
)
from butterfly_schema.turbulence import (
    FluidProperties,
    KEpsilon,
    KOmegaSST,
    Laminar,
    RNGKEpsilon,
    RealizableKE,
    SpalartAllmaras,
    TurbulenceModelUnion,
    WALE,
)


def test_all_boundary_condition_union_members():
    adapter = TypeAdapter(BoundaryConditionUnion)
    bcs = [
        WallBC(roughness_z0=0.03, temperature_k=300.0),
        VelocityInletBC(velocity=Vector3D(x=2.0, y=0.0, z=0.0), co2_ppm=420.0),
        ABLInletBC(reference_velocity=6.5, roughness_z0=0.25, co2_ppm=415.0),
        PressureOutletBC(gauge_pressure=0.0, co2_ppm=420.0),
        OpeningBC(total_pressure=1.5, discharge_coefficient=0.62, co2_ppm=425.0),
        SymmetryBC(planar=True),
        EmptyBC(),
        CoupledThermalBC(neighbor_region='solid', moisture_coupled=True),
        HumanRespirationBC(co2_ppm=38000.0, breathing_rate_l_min=8.0, transient_sinusoidal=True),
        RecirculationBC(pair_patch='ac_return', role='supply', filtration_efficiency=0.2),
    ]
    for bc in bcs:
        parsed = adapter.validate_python(bc.model_dump())
        assert type(parsed) is type(bc)
        assert parsed.type == bc.type

    with pytest.raises(ValidationError):
        adapter.validate_python({'type': 'UnknownBC'})

    with pytest.raises(ValidationError):
        WallBC(no_slip=True, bogus_field=1)


def test_all_turbulence_models_and_fluid_properties():
    adapter = TypeAdapter(TurbulenceModelUnion)
    models = [
        Laminar(),
        KEpsilon(),
        RNGKEpsilon(),
        RealizableKE(),
        KOmegaSST(),
        SpalartAllmaras(),
        WALE(delta='vanDriest'),
    ]
    for tm in models:
        parsed = adapter.validate_python(tm.model_dump())
        assert type(parsed) is type(tm)
        assert parsed.type == tm.type

    fluid = FluidProperties(buoyancy_model='boussinesq')
    assert fluid.density == pytest.approx(1.205)
    with pytest.raises(ValidationError):
        FluidProperties(density=-1.0)


def test_mesh_settings_and_refinement_regions():
    bm = BlockMeshSettings(
        min_point=Point3D(x=-50, y=-50, z=0),
        max_point=Point3D(x=150, y=50, z=60),
        cell_size=2.0,
    )
    layers = LayerSettings(enabled=True, n_surface_layers=5, expansion_ratio=1.2)
    shm = SnappyHexMeshSettings(
        add_layers=True,
        location_in_mesh=Point3D(x=0.0, y=0.0, z=30.0),
        layers=layers,
    )
    cfm = CFMeshSettings(max_cell_size=1.5, min_cell_size=0.25)
    ms = MeshSettings(
        block_mesh=bm,
        snappy_hex_mesh=shm,
        cf_mesh=cfm,
        quality_thresholds=MeshQualityThresholds(),
        n_processors=4,
    )
    assert MeshSettings.model_validate(ms.model_dump()).n_processors == 4

    with pytest.raises(ValidationError):
        BlockMeshSettings(
            min_point=Point3D(x=10, y=0, z=0),
            max_point=Point3D(x=10, y=10, z=10),
        )

    reg = RefinementRegion(
        identifier='pedestrian_box',
        bounding_box=BoundingBox3D(
            min_point=Point3D(x=-10, y=-10, z=0),
            max_point=Point3D(x=30, y=10, z=3),
        ),
        mode='inside',
        levels=[(1.0, 3)],
    )
    assert reg.levels == [(1.0, 3)]

    with pytest.raises(ValidationError):
        RefinementRegion(identifier='empty_region', mode='inside', levels=[(1.0, 2)])

    with pytest.raises(ValidationError):
        RefinementRegion(
            identifier='bad_level',
            bounding_box=reg.bounding_box,
            levels=[(1.0, -1)],
        )

    report = MeshQualityReport(
        passed=True,
        n_cells=12000,
        n_faces=37000,
        n_points=13500,
        max_non_orthogonality=42.5,
        max_skewness=1.4,
        cell_types={'hexahedra': 11500, 'polyhedra': 500},
    )
    assert report.passed is True


def test_post_process_schemas():
    pp = PostProcessSettings(
        probe_clouds=[
            ProbeCloud(
                identifier='pedestrian_grid',
                points=[Point3D(x=0, y=0, z=1.5), Point3D(x=1, y=0, z=1.5)],
                fields=['U', 'p', 'T'],
            )
        ],
        cutting_planes=[
            CuttingPlane(
                identifier='z_1_5m',
                origin=Point3D(x=0, y=0, z=1.5),
                normal=Vector3D(x=0, y=0, z=1),
                offsets=[0.0, 2.0],
            )
        ],
        iso_surfaces=[
            IsoSurface(identifier='u_5ms', iso_field='U', iso_value=5.0)
        ],
        patch_samples=[
            PatchSample(identifier='facade_cp', patches=['building_north'])
        ],
        stream_lines=[
            StreamLines(
                identifier='wake_lines',
                seed_points=[Point3D(x=-5, y=0, z=2.0)],
            )
        ],
    )
    reloaded = PostProcessSettings.model_validate(pp.model_dump())
    assert reloaded.probe_clouds[0].identifier == 'pedestrian_grid'
    assert len(reloaded.stream_lines) == 1


def test_solver_and_recipes():
    solver = SolverSettings(
        solver='incompressibleFluid',
        dialect='foundation_v13',
        turbulence_model=RealizableKE(),
        fluid_properties=FluidProperties(),
    )
    assert solver.turbulence_model.type == 'RealizableKE'

    recipe_adapter = TypeAdapter(RecipeUnion)
    for recipe in [
        OutdoorWindRecipe(wind_speed=8.0, wind_direction_deg=225.0),
        IndoorAirflowRecipe(end_time=800.0),
        IndoorBuoyancyRecipe(reference_temperature_k=295.15, buoyancy_model='boussinesq'),
        IndoorCO2Recipe(buoyant=True, steady=True, ambient_co2_ppm=420.0),
    ]:
        parsed = recipe_adapter.validate_python(recipe.model_dump())
        assert type(parsed) is type(recipe)

    iaq = IAQResult(
        identifier='room_iaq',
        outdoor_co2_ppm=420.0,
        co2_ppm_values=[600.0, None],
        categories=['Category_I', None],
        category_fractions={'Category_I': 100.0, 'Category_II': 0.0, 'Category_III': 0.0, 'Category_IV': 0.0},
        mean_ppm=600.0,
        p95_ppm=600.0,
        max_ppm=600.0,
    )
    assert IAQResult.model_validate(iaq.model_dump()).identifier == 'room_iaq'
    with pytest.raises(ValidationError):
        IAQResult(identifier='bad_iaq', categories=['Category_V'])
