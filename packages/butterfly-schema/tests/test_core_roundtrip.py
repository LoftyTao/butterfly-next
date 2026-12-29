"""Cross-package round-trip validation tests: butterfly-core <-> butterfly-schema."""
import json
import math
import pytest
from click.testing import CliRunner
from ladybug_geometry.geometry3d import Face3D, Mesh3D, Point3D, Vector3D
from honeybee.model import Model as HBModel
from honeybee.room import Room as HBRoom

import butterfly
from butterfly.boundarycondition import (
    ABLInletBC,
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
from butterfly.geometry import BoundingBox3D
from butterfly.mesh import (
    BlockMeshSettings,
    CFMeshSettings,
    LayerSettings,
    MeshQualityReport,
    MeshSettings,
    SnappyHexMeshSettings,
)
from butterfly.model import Model as CoreModel
from butterfly.probe import (
    CuttingPlane,
    IsoSurface,
    PatchSample,
    PostProcessSettings,
    ProbeCloud,
    StreamLines,
)
from butterfly.refinement import RefinementRegion
from butterfly.result import (
    IAQResult,
    MeshResult,
    ProbeResult,
    SimulationResult,
    WindComfortResult,
    classify_en16798_co2,
)
from butterfly.solver import (
    FluidProperties,
    IndoorAirflowRecipe,
    IndoorBuoyancyRecipe,
    IndoorCO2Recipe,
    KEpsilon,
    KOmegaSST,
    Laminar,
    OutdoorWindRecipe,
    RNGKEpsilon,
    RealizableKE,
    SolverSettings,
    SpalartAllmaras,
    WALE,
)
from butterfly.surface import BoundarySurface
from butterfly.zone import Zone

from butterfly_schema.cli import main as schema_cli
from butterfly_schema.mesh import MeshQualityReport as SchemaMeshQualityReport
from butterfly_schema.model import Model as SchemaModel
from butterfly_schema.result import (
    IAQResult as SchemaIAQResult,
    SimulationResult as SchemaSimulationResult,
)
from butterfly_schema.solver import (
    IndoorAirflowRecipe as SchemaIndoorAirflowRecipe,
    IndoorBuoyancyRecipe as SchemaIndoorBuoyancyRecipe,
    IndoorCO2Recipe as SchemaIndoorCO2Recipe,
    OutdoorWindRecipe as SchemaOutdoorWindRecipe,
)


def _rect_face(z: float = 0.0) -> Face3D:
    return Face3D([
        Point3D(0, 0, z),
        Point3D(10, 0, z),
        Point3D(10, 10, z),
        Point3D(0, 10, z),
    ])


def test_core_model_full_roundtrip_validation(tmp_path):
    """Validate a comprehensive butterfly.Model.to_dict() through butterfly_schema.Model."""
    surfaces = [
        BoundarySurface('ground', _rect_face(0.0), WallBC(roughness_z0=0.05), 'Ground', (1, 2), 3),
        BoundarySurface('inlet_abl', _rect_face(1.0), ABLInletBC(reference_velocity=6.0), 'Inlet'),
        BoundarySurface('inlet_vel', _rect_face(2.0), VelocityInletBC(Vector3D(2, 0, 0)), 'Inlet'),
        BoundarySurface('outlet', _rect_face(3.0), PressureOutletBC(gauge_pressure=0.0), 'Outlet'),
        BoundarySurface('opening', _rect_face(4.0), OpeningBC(total_pressure=1.0), 'Opening'),
        BoundarySurface('sym', _rect_face(5.0), SymmetryBC(planar=True), 'Symmetry'),
        BoundarySurface('empty_side', _rect_face(6.0), EmptyBC(), 'Symmetry'),
        BoundarySurface('coupled', _rect_face(7.0), CoupledThermalBC(neighbor_region='solid'), 'CoupledInterface'),
    ]

    zones = [
        Zone(
            'canopy_01',
            role='vegetation_canopy',
            bounding_box=BoundingBox3D(Point3D(1, 1, 1), Point3D(4, 4, 6)),
            porosity=0.85,
            darcy_coeff=(10.0, 10.0, 10.0),
            forchheimer_coeff=(0.5, 0.5, 0.5),
            location_point=Point3D(2.5, 2.5, 3.5),
        )
    ]

    refinements = [
        RefinementRegion(
            'wake_box',
            bounding_box=BoundingBox3D(Point3D(-5, -5, 0), Point3D(25, 15, 10)),
            mode='inside',
            levels=[(1.0, 2)],
        )
    ]

    mesh_settings = MeshSettings(
        backend='snappyHexMesh',
        block_mesh=BlockMeshSettings(Point3D(-50, -50, 0), Point3D(150, 50, 60), cell_size=2.0),
        snappy_hex_mesh=SnappyHexMeshSettings(
            add_layers=True,
            location_in_mesh=Point3D(0, 0, 30),
            layers=LayerSettings(enabled=True, n_surface_layers=3),
        ),
        cf_mesh=CFMeshSettings(max_cell_size=1.5),
        n_processors=4,
    )

    post = PostProcessSettings(
        probe_clouds=[
            ProbeCloud('ped_cloud', [Point3D(2, 2, 1.5), Point3D(4, 2, 1.5)], fields=['U', 'p'])
        ],
        cutting_planes=[
            CuttingPlane('slice_z15', Point3D(0, 0, 1.5), Vector3D(0, 0, 1), fields=['U', 'p'])
        ],
        iso_surfaces=[IsoSurface('iso_u5', iso_field='U', iso_value=5.0)],
        patch_samples=[PatchSample('ground_p', patches=['ground'], fields=['p'])],
        stream_lines=[StreamLines('sl_01', [Point3D(-2, 0, 2)])],
    )

    core_model = CoreModel(
        identifier='roundtrip_canyon',
        surfaces=surfaces,
        zones=zones,
        refinement_regions=refinements,
        study_type='outdoor',
        mesh_settings=mesh_settings,
        solver_settings=SolverSettings(turbulence_model=RealizableKE()),
        post_process=post,
    )

    raw_dict = core_model.to_dict()
    validated = SchemaModel.model_validate(raw_dict)
    assert validated.identifier == 'roundtrip_canyon'
    assert len(validated.surfaces) == 8
    assert validated.solver_settings.turbulence_model.type == 'RealizableKE'

    # Re-load validated schema dump back into butterfly-core
    rebuilt = CoreModel.from_dict(validated.model_dump())
    assert rebuilt.identifier == core_model.identifier
    assert len(rebuilt.surfaces) == len(core_model.surfaces)

    # Also test CLI validation on .bfjson emitted by core_model.to_bfjson
    bf_path = core_model.to_bfjson(str(tmp_path), 'roundtrip.bfjson')
    runner = CliRunner()
    res = runner.invoke(schema_cli, ['validate', bf_path, '--json-output'])
    assert res.exit_code == 0, res.output
    assert json.loads(res.output)['valid'] is True


@pytest.mark.parametrize(
    'turb_model',
    [Laminar(), KEpsilon(), RNGKEpsilon(), RealizableKE(), KOmegaSST(), SpalartAllmaras(), WALE()],
)
def test_all_core_turbulence_models_validate(turb_model):
    m = CoreModel(
        identifier='turb_test',
        surfaces=[BoundarySurface('floor', _rect_face())],
        solver_settings=SolverSettings(turbulence_model=turb_model, fluid_properties=FluidProperties()),
    )
    validated = SchemaModel.model_validate(m.to_dict())
    assert validated.solver_settings.turbulence_model.type == turb_model.__class__.__name__


def test_core_recipes_validate():
    r1 = OutdoorWindRecipe()
    r2 = IndoorAirflowRecipe()
    r3 = IndoorBuoyancyRecipe()
    r4 = IndoorCO2Recipe(buoyant=True, steady=True, ambient_co2_ppm=420.0)
    assert SchemaOutdoorWindRecipe.model_validate(r1.to_dict()).type == 'OutdoorWindRecipe'
    assert SchemaIndoorAirflowRecipe.model_validate(r2.to_dict()).type == 'IndoorAirflowRecipe'
    assert SchemaIndoorBuoyancyRecipe.model_validate(r3.to_dict()).type == 'IndoorBuoyancyRecipe'
    assert SchemaIndoorCO2Recipe.model_validate(r4.to_dict()).type == 'IndoorCO2Recipe'


def test_core_carbonfly_model_and_iaq_roundtrip():
    m = CoreModel(
        identifier='carbonfly_roundtrip',
        surfaces=[
            BoundarySurface('supply', _rect_face(0.0), VelocityInletBC(co2_ppm=420.0), 'Inlet'),
            BoundarySurface('mouth', _rect_face(1.0), HumanRespirationBC.from_persily_de_jonge(), 'Inlet'),
            BoundarySurface('ac_sup', _rect_face(2.0), RecirculationBC(pair_patch='ac_ret', role='supply'), 'Inlet'),
            BoundarySurface('ac_ret', _rect_face(3.0), RecirculationBC(pair_patch='ac_sup', role='return'), 'Outlet'),
        ],
        solver_settings=IndoorCO2Recipe().to_solver_settings(),
        study_type='indoor',
    )
    validated = SchemaModel.model_validate(m.to_dict())
    assert validated.solver_settings.co2_transport is True
    rebuilt = CoreModel.from_dict(validated.model_dump())
    assert isinstance(rebuilt.surfaces[1].boundary_condition, HumanRespirationBC)
    assert isinstance(rebuilt.surfaces[2].boundary_condition, RecirculationBC)

    iaq = classify_en16798_co2([500.0, 1000.0, float('nan')], outdoor_co2_ppm=420.0, identifier='rt_iaq')
    val_iaq = SchemaIAQResult.model_validate(iaq.to_dict())
    assert IAQResult.from_dict(val_iaq.model_dump()) == iaq


def test_from_honeybee_indoor_and_outdoor_validate():
    room = HBRoom.from_box('OfficeRoom', width=5.0, depth=4.0, height=3.0)
    hb_model = HBModel('TestBuilding', rooms=[room])

    bf_indoor = CoreModel.from_honeybee(hb_model, mode='indoor')
    val_in = SchemaModel.model_validate(bf_indoor.to_dict())
    assert val_in.study_type == 'indoor'
    assert len(val_in.surfaces) >= 6

    bf_outdoor = CoreModel.from_honeybee(hb_model, mode='outdoor')
    val_out = SchemaModel.model_validate(bf_outdoor.to_dict())
    assert val_out.study_type == 'outdoor'
    assert len(val_out.surfaces) >= 5


def test_core_simulation_result_validates():
    mesh = Mesh3D([Point3D(0, 0, 0), Point3D(1, 0, 0), Point3D(0, 1, 0)], [(0, 1, 2)])
    mq = MeshQualityReport(
        passed=True,
        n_cells=4000,
        n_faces=12500,
        n_points=4500,
        max_non_orthogonality=35.0,
        max_skewness=1.1,
    )
    assert SchemaMeshQualityReport.model_validate(mq.to_dict()).passed is True

    probe_res = ProbeResult(
        identifier='ped_grid',
        points=[Point3D(1, 1, 1.5), Point3D(999, 999, 1.5)],
        fields={
            'U': [[2.5, 0.1, 0.0], None],
            'p': [0.25, float('nan')],
        },
        time_step=100,
        mesh=mesh,
    )
    mesh_res = MeshResult(
        identifier='slice_z15',
        mesh=mesh,
        fields={'p': [0.1, 0.2, 0.3]},
        time_step=100,
    )
    comfort = WindComfortResult.classify_lawson_lddc(
        identifier='lawson_ped',
        points=[Point3D(1, 1, 1.5)],
        hourly_wind_speeds=[[2.0, 2.5, 3.0, 3.5]],
    )
    sim_res = SimulationResult(
        case_id='run_01',
        time_step=100.0,
        converged=True,
        mesh_quality=mq,
        residuals={'Ux': [1.0, 1e-4]},
        probe_results={'ped_grid': probe_res},
        mesh_results={'slice_z15': mesh_res},
        wind_comfort=comfort,
    )
    validated = SchemaSimulationResult.model_validate(sim_res.to_dict())
    assert validated.probe_results['ped_grid'].fields['p'][1] is None
    assert validated.converged is True
    assert validated.wind_comfort.categories == ['Sitting']
