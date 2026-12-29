# coding: utf-8
"""Tests for butterfly-honeybee auto-discovery, extension properties, and schema round-trip."""
from __future__ import annotations

import butterfly
from butterfly.boundarycondition import WallBC
from butterfly.model import Model
from butterfly.surface import BoundarySurface
from butterfly.zone import Zone
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from butterfly_honeybee.properties import (
    BoundarySurfaceHoneybeeProperties,
    ModelHoneybeeProperties,
    ZoneHoneybeeProperties,
)


def _simple_model() -> Model:
    face = Face3D.from_rectangle(4.0, 3.0, base_plane=None)
    surf = BoundarySurface("wall_south", face, WallBC(no_slip=True))
    zone = Zone("room_1", role="room", faces=[face], location_point=Point3D(2.0, 1.5, 1.5))
    return Model("hb_ext_test", surfaces=[surf], zones=[zone], study_type="indoor")


def test_auto_discovery_and_property_registration():
    assert "butterfly_honeybee" in butterfly.extensions

    model = _simple_model()
    assert isinstance(model.properties.honeybee, ModelHoneybeeProperties)
    assert isinstance(model.surfaces[0].properties.honeybee, BoundarySurfaceHoneybeeProperties)
    assert isinstance(model.zones[0].properties.honeybee, ZoneHoneybeeProperties)

    assert model.properties.honeybee.host is model
    assert model.surfaces[0].properties.honeybee.host is model.surfaces[0]
    assert model.zones[0].properties.honeybee.host is model.zones[0]
    assert "ModelHoneybeeProperties" in model.properties.honeybee.ToString()
    assert "BoundarySurfaceHoneybeeProperties" in model.surfaces[0].properties.honeybee.ToString()
    assert "ZoneHoneybeeProperties" in model.zones[0].properties.honeybee.ToString()


def test_properties_roundtrip_duplicate_and_reset():
    model = _simple_model()

    m_hb = model.properties.honeybee
    m_hb.hb_model_identifier = "OfficeBuilding_01"
    m_hb.hb_model_display_name = "Office Building 01"
    m_hb.hb_source_units = "Feet"
    m_hb.energy_sql_path = "C:/sim/eplusout.sql"
    m_hb.energy_hoy = 4380
    m_hb.energy_timestamp = "2024-07-02T12:00:00"
    m_hb.energy_aggregation = "hoy"
    m_hb.radiance_sensor_grid_ids = ["grid_floor_1", "grid_pedestrian"]
    m_hb.radiance_irradiance_source = "C:/rad/annual.ill"
    m_hb.radiance_hoy = 4380

    s_hb = model.surfaces[0].properties.honeybee
    s_hb.hb_identifier = "Office_Room_Wall_South"
    s_hb.hb_object_type = "Face"
    s_hb.hb_parent_room = "Office_Room"
    s_hb.hb_boundary_condition = "Outdoors"
    s_hb.hb_construction_id = "Exterior_Brick_Wall"
    s_hb.energy_surface_key = "OFFICE_ROOM_WALL_SOUTH"
    s_hb.energy_temperature_k = 301.15
    s_hb.energy_convection_h = 8.5
    s_hb.radiance_irradiance_w_m2 = 650.0
    s_hb.radiance_source = "annual.ill"

    z_hb = model.zones[0].properties.honeybee
    z_hb.hb_room_identifier = "Office_Room"
    z_hb.hb_room_display_name = "Office Room"
    z_hb.hb_program_type = "Generic Office Program"
    z_hb.energy_zone_key = "OFFICE_ROOM"
    z_hb.energy_mean_air_temp_k = 297.15
    z_hb.energy_relative_humidity_pct = 48.0
    z_hb.energy_ventilation_mass_flow_kg_s = 0.12
    z_hb.energy_infiltration_vol_flow_m3_s = 0.02
    z_hb.energy_mech_vent_mass_flow_kg_s = 0.25

    # Dict round-trip
    data = model.to_dict()
    assert data["properties"]["honeybee"]["hb_model_identifier"] == "OfficeBuilding_01"
    assert data["surfaces"][0]["properties"]["honeybee"]["hb_identifier"] == "Office_Room_Wall_South"
    assert data["zones"][0]["properties"]["honeybee"]["hb_room_identifier"] == "Office_Room"

    restored = Model.from_dict(data)
    assert restored.properties.honeybee.is_equivalent(m_hb)
    assert restored.surfaces[0].properties.honeybee.is_equivalent(s_hb)
    assert restored.zones[0].properties.honeybee.is_equivalent(z_hb)

    # Duplicate preserves extension properties independently
    dup = model.duplicate()
    assert dup.properties.honeybee.is_equivalent(m_hb)
    dup.properties.honeybee.energy_hoy = 100
    assert model.properties.honeybee.energy_hoy == 4380

    # Reset to default clears values
    dup.properties.honeybee.reset_to_default()
    dup.surfaces[0].properties.honeybee.reset_to_default()
    dup.zones[0].properties.honeybee.reset_to_default()
    assert dup.properties.honeybee.hb_model_identifier is None
    assert dup.surfaces[0].properties.honeybee.hb_identifier is None
    assert dup.zones[0].properties.honeybee.hb_room_identifier is None

    # Validate against butterfly-schema if installed
    import butterfly_schema.model as bs_model

    validated = bs_model.Model.model_validate(data)
    assert validated.identifier == model.identifier
