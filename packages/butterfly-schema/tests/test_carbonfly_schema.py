"""Tests for Carbonfly indoor CO2 / radiation / IAQ Pydantic v2 schemas and OpenAPI export."""
import pytest
from pydantic import ValidationError

import butterfly_schema
from butterfly_schema.boundarycondition import HumanRespirationBC, RecirculationBC, WallBC
from butterfly_schema.carbonfly import (
    CarbonflyModelProperties,
    CarbonflyRadiationModel,
    CarbonflyRadiationSettings,
    CarbonflySimulationMode,
    CarbonflySolverMode,
    CarbonflySurfaceProperties,
    CarbonflySurfaceRole,
    CarbonflyTurbulenceModel,
    CarbonflyZoneProperties,
    IAQStandard,
    ManikinActivity,
    ManikinSpec,
    OccupantPosition,
)
from butterfly_schema.geometry import BoundingBox3D, Face3D, Point3D
from butterfly_schema.model import (
    BoundarySurface,
    BoundarySurfaceProperties,
    Model,
    ModelProperties,
    StudyType,
    Zone,
    ZoneProperties,
)
from butterfly_schema.openapi import get_json_schema, get_openapi_schema


def _sample_face(z: float = 0.0) -> Face3D:
    return Face3D(
        boundary=[[0.0, 0.0, z], [4.0, 0.0, z], [4.0, 4.0, z], [0.0, 4.0, z]]
    )


def test_carbonfly_enums_and_top_level_exports():
    assert [e.value for e in CarbonflySimulationMode] == ['steady', 'transient']
    assert [e.value for e in CarbonflySolverMode] == ['multicomponent', 'passive_scalar']
    assert [e.value for e in CarbonflyTurbulenceModel] == [
        'RNGkEpsilon', 'kEpsilon', 'kOmegaSST', 'laminar'
    ]
    assert [e.value for e in CarbonflyRadiationModel] == ['P1', 'none']
    assert [e.value for e in CarbonflySurfaceRole] == [
        'wall',
        'body',
        'mouth',
        'inlet',
        'outlet',
        'dynamic_window',
        'recirc_supply',
        'recirc_return',
        'fan_supply',
        'fan_return',
    ]
    assert [e.value for e in IAQStandard] == [
        'EN', 'LEHB', 'SS', 'HK', 'UBA', 'DOSH', 'NBR'
    ]
    assert [e.value for e in ManikinActivity] == ['light', 'medium', 'heavy']
    assert [e.value for e in OccupantPosition] == ['sitting', 'standing', 'sleeping']

    for symbol in (
        'CarbonflySimulationMode',
        'CarbonflySolverMode',
        'CarbonflyTurbulenceModel',
        'CarbonflyRadiationModel',
        'CarbonflySurfaceRole',
        'IAQStandard',
        'ManikinActivity',
        'OccupantPosition',
        'CarbonflyRadiationSettings',
        'ManikinSpec',
        'CarbonflyModelProperties',
        'CarbonflySurfaceProperties',
        'CarbonflyZoneProperties',
    ):
        assert hasattr(butterfly_schema, symbol)
        assert symbol in butterfly_schema.__all__


def test_carbonfly_radiation_settings_defaults_and_validation():
    rad = CarbonflyRadiationSettings()
    assert rad.type == 'CarbonflyRadiationSettings'
    assert rad.enabled is True
    assert rad.model == CarbonflyRadiationModel.p1
    assert rad.emissivity == pytest.approx(0.98)
    assert rad.absorptivity == pytest.approx(0.98)
    assert rad.solver_freq == 1

    custom = CarbonflyRadiationSettings(
        enabled=False,
        model='none',
        emissivity=0.0,
        absorptivity=1.0,
        solver_freq=5,
    )
    assert custom.model == CarbonflyRadiationModel.none
    assert custom.solver_freq == 5

    with pytest.raises(ValidationError):
        CarbonflyRadiationSettings(emissivity=1.2)
    with pytest.raises(ValidationError):
        CarbonflyRadiationSettings(absorptivity=-0.1)
    with pytest.raises(ValidationError):
        CarbonflyRadiationSettings(solver_freq=0)
    with pytest.raises(ValidationError):
        CarbonflyRadiationSettings(model='fvDOM')
    with pytest.raises(ValidationError):
        CarbonflyRadiationSettings(unknown_key=True)


def test_manikin_spec_defaults_constraints_and_extra_forbid():
    m = ManikinSpec(identifier='occupant_01.a-1')
    assert m.type == 'ManikinSpec'
    assert m.base_point == [0.0, 0.0, 0.0]
    assert m.width == pytest.approx(0.4)
    assert m.height == pytest.approx(1.7)
    assert m.stv_height == pytest.approx(0.17)
    assert m.activity == ManikinActivity.light
    assert m.breathing_flow_rate_l_min == pytest.approx(7.2)
    assert m.mouth_scaling == pytest.approx(4.0)
    assert m.angle_deg == pytest.approx(0.0)
    assert m.body_temperature_k == pytest.approx(307.15)
    assert m.exhale_temperature_k == pytest.approx(309.15)
    assert m.exhale_co2_ppm == pytest.approx(38000.0)
    assert m.transient_sinusoidal is False
    assert m.breathing_freq_bpm == pytest.approx(15.0)

    m_tuple = ManikinSpec(
        identifier='manikin_2',
        base_point=(1.5, 2.0, 0.0),
        activity='heavy',
        mouth_scaling=10.0,
        angle_deg=-90.0,
        transient_sinusoidal=True,
        breathing_freq_bpm=24.0,
    )
    assert m_tuple.base_point == [1.5, 2.0, 0.0]
    assert m_tuple.activity == ManikinActivity.heavy
    assert m_tuple.transient_sinusoidal is True

    # Invalid identifier patterns
    for bad_id in ('', '1manikin', 'bad space', 'bad/slash', 'a' * 101):
        with pytest.raises(ValidationError):
            ManikinSpec(identifier=bad_id)

    # Invalid numeric bounds / base_point length / extra fields
    with pytest.raises(ValidationError):
        ManikinSpec(identifier='m1', base_point=[0.0, 0.0])
    with pytest.raises(ValidationError):
        ManikinSpec(identifier='m1', mouth_scaling=0.5)
    with pytest.raises(ValidationError):
        ManikinSpec(identifier='m1', mouth_scaling=10.5)
    with pytest.raises(ValidationError):
        ManikinSpec(identifier='m1', width=0.0)
    with pytest.raises(ValidationError):
        ManikinSpec(identifier='m1', exhale_co2_ppm=-100.0)
    with pytest.raises(ValidationError):
        ManikinSpec(identifier='m1', unexpected_field=123)


def test_carbonfly_model_surface_zone_properties_validation():
    mp = CarbonflyModelProperties()
    assert mp.type == 'CarbonflyModelProperties'
    assert mp.simulation_mode == CarbonflySimulationMode.steady
    assert mp.solver_mode == CarbonflySolverMode.multicomponent
    assert mp.ambient_co2_ppm == pytest.approx(400.0)
    assert mp.ambient_temperature_k == pytest.approx(295.15)
    assert mp.reference_pressure_pa == pytest.approx(100000.0)
    assert mp.mass_fraction_conversion is True
    assert mp.turbulence_model == CarbonflyTurbulenceModel.rng_k_epsilon
    assert mp.prandtl_number_t == pytest.approx(0.85)
    assert mp.schmidt_number_t == pytest.approx(0.7)
    assert mp.use_native_mapped_bcs is True
    assert mp.end_time == pytest.approx(1000.0)
    assert mp.delta_t == pytest.approx(1.0)
    assert mp.write_interval == pytest.approx(100.0)
    assert mp.max_co == pytest.approx(1.0)
    assert mp.max_delta_t == pytest.approx(0.2)
    assert mp.radiation.model == CarbonflyRadiationModel.p1
    assert mp.manikins == []

    with pytest.raises(ValidationError):
        CarbonflyModelProperties(ambient_co2_ppm=0.0)
    with pytest.raises(ValidationError):
        CarbonflyModelProperties(turbulence_model='invalidTurb')
    with pytest.raises(ValidationError):
        CarbonflyModelProperties(extra_key='forbidden')

    sp = CarbonflySurfaceProperties(
        role='recirc_supply',
        emissivity=0.9,
        convective_h=8.0,
        ambient_temperature_k=285.15,
        supply_temperature_k=293.15,
        pair_return_patch='return_grille',
        wind_pressure_pa=-2.5,
        breathing_freq_bpm=16.0,
        minute_ventilation_l_min=8.5,
        mouth_scaling=3.0,
    )
    assert sp.role == CarbonflySurfaceRole.recirc_supply
    assert sp.pair_return_patch == 'return_grille'
    assert sp.wind_pressure_pa == pytest.approx(-2.5)

    with pytest.raises(ValidationError):
        CarbonflySurfaceProperties(role='invalid_role')
    with pytest.raises(ValidationError):
        CarbonflySurfaceProperties(mouth_scaling=0.9)
    with pytest.raises(ValidationError):
        CarbonflySurfaceProperties(convective_h=-1.0)
    with pytest.raises(ValidationError):
        CarbonflySurfaceProperties(extra_surface_key=1)

    zp = CarbonflyZoneProperties(
        iaq_standard='UBA',
        outdoor_co2_ppm=420.0,
        occupant_count=2,
        met=1.0,
        clo=0.8,
        position='sleeping',
        quilt_thickness_cm=4.5,
    )
    assert zp.iaq_standard == IAQStandard.uba
    assert zp.position == OccupantPosition.sleeping
    assert zp.quilt_thickness_cm == pytest.approx(4.5)

    with pytest.raises(ValidationError):
        CarbonflyZoneProperties(iaq_standard='ASHRAE')
    with pytest.raises(ValidationError):
        CarbonflyZoneProperties(occupant_count=-1)
    with pytest.raises(ValidationError):
        CarbonflyZoneProperties(quilt_thickness_cm=-0.5)
    with pytest.raises(ValidationError):
        CarbonflyZoneProperties(extra_zone_key=1)


def test_model_surface_zone_carbonfly_integration_and_roundtrip():
    model = Model(
        identifier='bedroom_co2_case',
        study_type=StudyType.indoor,
        surfaces=[
            BoundarySurface(
                identifier='north_wall',
                geometry=_sample_face(0.0),
                boundary_condition=WallBC(temperature_k=294.15),
                surface_type='Wall',
                properties=BoundarySurfaceProperties(
                    carbonfly=CarbonflySurfaceProperties(
                        role=CarbonflySurfaceRole.wall,
                        emissivity=0.92,
                        convective_h=5.0,
                        ambient_temperature_k=280.15,
                    )
                ),
            ),
            BoundarySurface(
                identifier='occ1_mouth',
                geometry=_sample_face(1.2),
                boundary_condition=HumanRespirationBC(),
                surface_type='Inlet',
                properties=BoundarySurfaceProperties(
                    carbonfly=CarbonflySurfaceProperties(
                        role=CarbonflySurfaceRole.mouth,
                        breathing_freq_bpm=15.0,
                        minute_ventilation_l_min=7.2,
                        mouth_scaling=4.0,
                    )
                ),
            ),
            BoundarySurface(
                identifier='ac_supply',
                geometry=_sample_face(2.6),
                boundary_condition=RecirculationBC(pair_patch='ac_return'),
                surface_type='Inlet',
                properties=BoundarySurfaceProperties(
                    carbonfly=CarbonflySurfaceProperties(
                        role=CarbonflySurfaceRole.recirc_supply,
                        supply_temperature_k=291.15,
                        pair_return_patch='ac_return',
                    )
                ),
            ),
        ],
        zones=[
            Zone(
                identifier='bedroom_zone',
                role='room',
                bounding_box=BoundingBox3D(
                    min_point=Point3D(x=0.0, y=0.0, z=0.0),
                    max_point=Point3D(x=4.0, y=4.0, z=2.8),
                ),
                properties=ZoneProperties(
                    carbonfly=CarbonflyZoneProperties(
                        iaq_standard=IAQStandard.en,
                        outdoor_co2_ppm=410.0,
                        occupant_count=1,
                        met=0.8,
                        clo=0.6,
                        position=OccupantPosition.sleeping,
                        quilt_thickness_cm=3.0,
                    )
                ),
            )
        ],
        properties=ModelProperties(
            carbonfly=CarbonflyModelProperties(
                simulation_mode=CarbonflySimulationMode.transient,
                solver_mode=CarbonflySolverMode.passive_scalar,
                turbulence_model=CarbonflyTurbulenceModel.k_omega_sst,
                end_time=3600.0,
                delta_t=0.5,
                write_interval=60.0,
                radiation=CarbonflyRadiationSettings(
                    enabled=True,
                    model=CarbonflyRadiationModel.p1,
                    solver_freq=2,
                ),
                manikins=[
                    ManikinSpec(
                        identifier='sleeper_1',
                        base_point=(2.0, 2.0, 0.5),
                        activity=ManikinActivity.light,
                        transient_sinusoidal=True,
                    )
                ],
            )
        ),
    )

    payload = model.model_dump_json()
    restored = Model.model_validate_json(payload)

    assert restored.properties.carbonfly is not None
    assert restored.properties.carbonfly.simulation_mode == CarbonflySimulationMode.transient
    assert restored.properties.carbonfly.solver_mode == CarbonflySolverMode.passive_scalar
    assert restored.properties.carbonfly.turbulence_model == CarbonflyTurbulenceModel.k_omega_sst
    assert restored.properties.carbonfly.radiation.solver_freq == 2
    assert len(restored.properties.carbonfly.manikins) == 1
    assert restored.properties.carbonfly.manikins[0].identifier == 'sleeper_1'
    assert restored.properties.carbonfly.manikins[0].base_point == [2.0, 2.0, 0.5]

    assert restored.surfaces[0].properties.carbonfly.role == CarbonflySurfaceRole.wall
    assert restored.surfaces[1].properties.carbonfly.role == CarbonflySurfaceRole.mouth
    assert restored.surfaces[2].properties.carbonfly.pair_return_patch == 'ac_return'
    assert restored.zones[0].properties.carbonfly.iaq_standard == IAQStandard.en
    assert restored.zones[0].properties.carbonfly.quilt_thickness_cm == pytest.approx(3.0)

    # Strict extra='forbid' still enforced inside Model.properties.carbonfly
    bad_dict = model.model_dump()
    bad_dict['properties']['carbonfly']['unknown_flag'] = True
    with pytest.raises(ValidationError):
        Model.model_validate(bad_dict)


def test_carbonfly_json_schema_and_openapi_export():
    js = get_json_schema(CarbonflyModelProperties)
    assert js['title'] == 'CarbonflyModelProperties'
    assert 'manikins' in js['properties']
    assert 'radiation' in js['properties']

    oa_flat = get_openapi_schema(inheritance=False)
    assert oa_flat['openapi'] == '3.0.2'
    schemas = oa_flat['components']['schemas']
    assert '$defs' not in schemas
    for name in (
        'CarbonflyModelProperties',
        'CarbonflySurfaceProperties',
        'CarbonflyZoneProperties',
        'CarbonflyRadiationSettings',
        'ManikinSpec',
        'CarbonflySimulationMode',
        'CarbonflySolverMode',
        'CarbonflyTurbulenceModel',
        'CarbonflyRadiationModel',
        'CarbonflySurfaceRole',
        'IAQStandard',
        'ManikinActivity',
        'OccupantPosition',
    ):
        assert name in schemas

    assert 'carbonfly' in schemas['ModelProperties']['properties']
    assert 'carbonfly' in schemas['BoundarySurfaceProperties']['properties']
    assert 'carbonfly' in schemas['ZoneProperties']['properties']

    oa_inh = get_openapi_schema(inheritance=True, add_discriminator=True)
    assert oa_inh['openapi'] == '3.0.2'
    assert 'CarbonflyModelProperties' in oa_inh['components']['schemas']
