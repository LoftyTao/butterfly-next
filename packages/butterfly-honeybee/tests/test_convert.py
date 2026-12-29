# coding: utf-8
"""Tests for high-fidelity Honeybee -> Butterfly conversion (convert.py)."""
from __future__ import annotations

import pytest
from honeybee.aperture import Aperture
from honeybee.door import Door
from honeybee.model import Model as HBModel
from honeybee.room import Room
from honeybee.shade import Shade
from honeybee_energy.construction.opaque import OpaqueConstruction
from honeybee_energy.material.opaque import EnergyMaterial
from honeybee_radiance.sensorgrid import SensorGrid
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D

from butterfly.boundarycondition import CoupledThermalBC, OpeningBC, WallBC
from butterfly_honeybee.convert import hb_model_to_butterfly, hbjson_to_butterfly


def _build_rich_hb_model(units: str = "Meters") -> HBModel:
    scale = 1.0 if units == "Meters" else (1.0 / 0.3048)
    room = Room.from_box("Office-Room_1", 6.0 * scale, 4.0 * scale, 3.0 * scale)
    room.display_name = "Main Office Room"

    # Assign custom OpaqueConstruction with distinct outside & inside optical properties
    ext_mat = EnergyMaterial(
        "DarkBrick",
        thickness=0.15,
        conductivity=0.8,
        density=1900.0,
        specific_heat=840.0,
        thermal_absorptance=0.82,
        solar_absorptance=0.45,
        visible_absorptance=0.45,
    )
    int_mat = EnergyMaterial(
        "WhitePlaster",
        thickness=0.02,
        conductivity=0.5,
        density=1300.0,
        specific_heat=1000.0,
        thermal_absorptance=0.93,
        solar_absorptance=0.35,
        visible_absorptance=0.35,
    )
    custom_wall_constr = OpaqueConstruction("CustomWallConstr", [ext_mat, int_mat])

    # Find south wall (y == 0) and north wall (y == 4*scale)
    south_wall = None
    north_wall = None
    for face in room.faces:
        if type(face.type).__name__ == "Wall":
            face.properties.energy.construction = custom_wall_constr
            if abs(face.center.y) < 1e-3:
                south_wall = face
            elif abs(face.center.y - 4.0 * scale) < 1e-3:
                north_wall = face

    assert south_wall is not None and north_wall is not None

    # Add an operable Aperture on south wall
    ap_face = Face3D(
        [
            Point3D(1.5 * scale, 0.0, 0.8 * scale),
            Point3D(3.5 * scale, 0.0, 0.8 * scale),
            Point3D(3.5 * scale, 0.0, 2.2 * scale),
            Point3D(1.5 * scale, 0.0, 2.2 * scale),
        ]
    )
    aperture = Aperture("South_Window_Operable", ap_face, is_operable=True)
    south_wall.add_aperture(aperture)

    # Add a Door on north wall
    dr_face = Face3D(
        [
            Point3D(4.0 * scale, 4.0 * scale, 0.0),
            Point3D(3.0 * scale, 4.0 * scale, 0.0),
            Point3D(3.0 * scale, 4.0 * scale, 2.1 * scale),
            Point3D(4.0 * scale, 4.0 * scale, 2.1 * scale),
        ]
    )
    door = Door("North_Door", dr_face)
    north_wall.add_door(door)

    # Add an outdoor orphaned shade (context awning)
    shd_face = Face3D(
        [
            Point3D(0.0, -1.0 * scale, 2.5 * scale),
            Point3D(6.0 * scale, -1.0 * scale, 2.5 * scale),
            Point3D(6.0 * scale, 0.0, 2.5 * scale),
            Point3D(0.0, 0.0, 2.5 * scale),
        ]
    )
    shade = Shade("South_Canopy_Shade", shd_face)

    hb_model = HBModel("Studio_Model", rooms=[room], orphaned_shades=[shade], units=units)

    # Attach an HB-Radiance SensorGrid on the floor at z=0.8m
    grid_face = Face3D(
        [
            Point3D(0.5 * scale, 0.5 * scale, 0.8 * scale),
            Point3D(5.5 * scale, 0.5 * scale, 0.8 * scale),
            Point3D(5.5 * scale, 3.5 * scale, 0.8 * scale),
            Point3D(0.5 * scale, 3.5 * scale, 0.8 * scale),
        ]
    )
    sg = SensorGrid.from_face3d("Workplane_Grid", [grid_face], x_dim=2.5 * scale, y_dim=1.5 * scale)
    hb_model.properties.radiance.add_sensor_grid(sg)

    return hb_model


def test_hb_model_to_butterfly_indoor_optical_and_sensor_grids():
    hb_model = _build_rich_hb_model(units="Meters")
    sg = hb_model.properties.radiance.sensor_grids[0]

    bf_model = hb_model_to_butterfly(
        hb_model,
        study_type="indoor",
        sensor_grid_fields=("U", "p", "T", "k"),
    )

    assert bf_model.units == "Meters"
    assert bf_model.study_type == "indoor"
    assert bf_model.properties.honeybee.hb_model_identifier == "Studio_Model"
    assert bf_model.properties.honeybee.hb_source_units == "Meters"
    assert bf_model.properties.honeybee.radiance_sensor_grid_ids == ["Workplane_Grid"]

    # Verify zone provenance
    assert len(bf_model.zones) == 1
    z_hb = bf_model.zones[0].properties.honeybee
    assert z_hb.hb_room_identifier == "Office-Room_1"
    assert z_hb.hb_room_display_name == "Main Office Room"

    # Verify Face, Aperture, Door, Shade provenance & indoor optical props
    by_hb_id = {s.properties.honeybee.hb_identifier: s for s in bf_model.surfaces}
    assert "South_Window_Operable" in by_hb_id
    assert "North_Door" in by_hb_id
    assert "South_Canopy_Shade" in by_hb_id

    ap_surf = by_hb_id["South_Window_Operable"]
    assert ap_surf.properties.honeybee.hb_object_type == "Aperture"
    assert ap_surf.properties.honeybee.hb_parent_room == "Office-Room_1"
    assert isinstance(ap_surf.boundary_condition, OpeningBC)

    dr_surf = by_hb_id["North_Door"]
    assert dr_surf.properties.honeybee.hb_object_type == "Door"

    # Wall surfaces should carry INSIDE material optical props (WhitePlaster: eps=0.93, alpha=0.35)
    wall_surfs = [
        s for s in bf_model.surfaces
        if s.properties.honeybee.hb_object_type == "Face" and s.surface_type == "Wall"
    ]
    assert len(wall_surfs) == 4
    for ws in wall_surfs:
        assert ws.properties.honeybee.hb_construction_id == "CustomWallConstr"
        assert isinstance(ws.boundary_condition, WallBC)
        assert ws.boundary_condition.emissivity == pytest.approx(0.93, abs=1e-6)
        assert ws.boundary_condition.solar_absorptance == pytest.approx(0.35, abs=1e-6)

    # Verify 1:1 SensorGrid -> ProbeCloud extraction
    assert len(bf_model.post_process.probe_clouds) == 1
    cloud = bf_model.post_process.probe_clouds[0]
    assert cloud.fields == ("U", "p", "T", "k")
    assert len(cloud.points) == sg.count
    assert cloud.mesh is not None
    assert len(cloud.mesh.faces) == len(sg.mesh.faces)
    for pt, raw_pos in zip(cloud.points, sg.positions):
        assert pt.x == pytest.approx(raw_pos[0], abs=1e-6)
        assert pt.y == pytest.approx(raw_pos[1], abs=1e-6)
        assert pt.z == pytest.approx(raw_pos[2], abs=1e-6)


def test_hb_model_to_butterfly_outdoor_feet_scaling_and_coupled_thermal():
    hb_model = _build_rich_hb_model(units="Feet")
    bf_model = hb_model_to_butterfly(
        hb_model,
        study_type="outdoor",
        use_coupled_thermal=True,
    )

    assert bf_model.units == "Meters"
    assert bf_model.properties.honeybee.hb_source_units == "Feet"

    # Walls should be upgraded to CoupledThermalBC with OUTSIDE optical props (DarkBrick: eps=0.82, alpha=0.45)
    wall_surfs = [
        s for s in bf_model.surfaces
        if s.properties.honeybee.hb_object_type == "Face" and s.surface_type == "Wall"
    ]
    assert len(wall_surfs) == 4
    for ws in wall_surfs:
        assert isinstance(ws.boundary_condition, CoupledThermalBC)
        assert ws.boundary_condition.emissivity == pytest.approx(0.82, abs=1e-6)
        assert ws.boundary_condition.solar_absorptance == pytest.approx(0.45, abs=1e-6)

    # ProbeCloud points must be scaled from Feet -> SI Meters (~0.8m height, x in [0.5, 5.5])
    cloud = bf_model.post_process.probe_clouds[0]
    for pt in cloud.points:
        assert pt.z == pytest.approx(0.8, abs=1e-3)
        assert 0.5 <= pt.x <= 5.5
        assert 0.5 <= pt.y <= 3.5


def test_hbjson_to_butterfly_from_file(tmp_path):
    hb_model = _build_rich_hb_model(units="Meters")
    hbjson_file = hb_model.to_hbjson(name="studio", folder=str(tmp_path))

    bf_model = hbjson_to_butterfly(hbjson_file, study_type="indoor")
    assert bf_model.properties.honeybee.hb_model_identifier == "Studio_Model"
    assert bf_model.properties.honeybee.hb_source_path.endswith("studio.hbjson")
    assert len(bf_model.post_process.probe_clouds) == 1
