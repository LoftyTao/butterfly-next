# coding: utf-8
"""Butterfly extension property containers for ``butterfly-honeybee``.

Follows the Ladybug Tools Core SDK extension property contract:
- ``ModelHoneybeeProperties`` -> ``model.properties.honeybee``
- ``BoundarySurfaceHoneybeeProperties`` -> ``surface.properties.honeybee``
- ``ZoneHoneybeeProperties`` -> ``zone.properties.honeybee``
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping


class ModelHoneybeeProperties:
    """Honeybee, HB-Energy, and HB-Radiance provenance metadata on ``butterfly.Model``."""

    __slots__ = (
        "_host",
        "_hb_model_identifier",
        "_hb_model_display_name",
        "_hb_source_units",
        "_hb_source_path",
        "_energy_sql_path",
        "_energy_hoy",
        "_energy_timestamp",
        "_energy_aggregation",
        "_radiance_sensor_grid_ids",
        "_radiance_irradiance_source",
        "_radiance_hoy",
    )

    def __init__(
        self,
        host: Any,
        *,
        hb_model_identifier: str | None = None,
        hb_model_display_name: str | None = None,
        hb_source_units: str | None = None,
        hb_source_path: str | None = None,
        energy_sql_path: str | None = None,
        energy_hoy: int | None = None,
        energy_timestamp: str | None = None,
        energy_aggregation: str | None = None,
        radiance_sensor_grid_ids: list[str] | tuple[str, ...] | None = None,
        radiance_irradiance_source: str | None = None,
        radiance_hoy: int | None = None,
    ) -> None:
        self._host = host
        self._hb_model_identifier = hb_model_identifier
        self._hb_model_display_name = hb_model_display_name
        self._hb_source_units = hb_source_units
        self._hb_source_path = hb_source_path
        self._energy_sql_path = energy_sql_path
        self._energy_hoy = None if energy_hoy is None else int(energy_hoy)
        self._energy_timestamp = energy_timestamp
        self._energy_aggregation = energy_aggregation
        self._radiance_sensor_grid_ids = (
            [str(g) for g in radiance_sensor_grid_ids]
            if radiance_sensor_grid_ids is not None
            else []
        )
        self._radiance_irradiance_source = radiance_irradiance_source
        self._radiance_hoy = None if radiance_hoy is None else int(radiance_hoy)

    @property
    def host(self) -> Any:
        return self._host

    @property
    def hb_model_identifier(self) -> str | None:
        return self._hb_model_identifier

    @hb_model_identifier.setter
    def hb_model_identifier(self, value: str | None) -> None:
        self._hb_model_identifier = None if value is None else str(value)

    @property
    def hb_model_display_name(self) -> str | None:
        return self._hb_model_display_name

    @hb_model_display_name.setter
    def hb_model_display_name(self, value: str | None) -> None:
        self._hb_model_display_name = None if value is None else str(value)

    @property
    def hb_source_units(self) -> str | None:
        return self._hb_source_units

    @hb_source_units.setter
    def hb_source_units(self, value: str | None) -> None:
        self._hb_source_units = None if value is None else str(value)

    @property
    def hb_source_path(self) -> str | None:
        return self._hb_source_path

    @hb_source_path.setter
    def hb_source_path(self, value: str | None) -> None:
        self._hb_source_path = None if value is None else str(value)

    @property
    def energy_sql_path(self) -> str | None:
        return self._energy_sql_path

    @energy_sql_path.setter
    def energy_sql_path(self, value: str | None) -> None:
        self._energy_sql_path = None if value is None else str(value)

    @property
    def energy_hoy(self) -> int | None:
        return self._energy_hoy

    @energy_hoy.setter
    def energy_hoy(self, value: int | None) -> None:
        self._energy_hoy = None if value is None else int(value)

    @property
    def energy_timestamp(self) -> str | None:
        return self._energy_timestamp

    @energy_timestamp.setter
    def energy_timestamp(self, value: str | None) -> None:
        self._energy_timestamp = None if value is None else str(value)

    @property
    def energy_aggregation(self) -> str | None:
        return self._energy_aggregation

    @energy_aggregation.setter
    def energy_aggregation(self, value: str | None) -> None:
        self._energy_aggregation = None if value is None else str(value)

    @property
    def radiance_sensor_grid_ids(self) -> list[str]:
        return self._radiance_sensor_grid_ids

    @radiance_sensor_grid_ids.setter
    def radiance_sensor_grid_ids(self, value: list[str] | tuple[str, ...] | None) -> None:
        self._radiance_sensor_grid_ids = (
            [str(g) for g in value] if value is not None else []
        )

    @property
    def radiance_irradiance_source(self) -> str | None:
        return self._radiance_irradiance_source

    @radiance_irradiance_source.setter
    def radiance_irradiance_source(self, value: str | None) -> None:
        self._radiance_irradiance_source = None if value is None else str(value)

    @property
    def radiance_hoy(self) -> int | None:
        return self._radiance_hoy

    @radiance_hoy.setter
    def radiance_hoy(self, value: int | None) -> None:
        self._radiance_hoy = None if value is None else int(value)

    def to_dict(self) -> dict[str, Any]:
        return {
            "honeybee": {
                "type": "ModelHoneybeeProperties",
                "hb_model_identifier": self._hb_model_identifier,
                "hb_model_display_name": self._hb_model_display_name,
                "hb_source_units": self._hb_source_units,
                "hb_source_path": self._hb_source_path,
                "energy_sql_path": self._energy_sql_path,
                "energy_hoy": self._energy_hoy,
                "energy_timestamp": self._energy_timestamp,
                "energy_aggregation": self._energy_aggregation,
                "radiance_sensor_grid_ids": list(self._radiance_sensor_grid_ids),
                "radiance_irradiance_source": self._radiance_irradiance_source,
                "radiance_hoy": self._radiance_hoy,
            }
        }

    @classmethod
    def from_dict(
        cls, data: Mapping[str, Any], host: Any = None
    ) -> "ModelHoneybeeProperties":
        payload = data.get("honeybee", data)
        return cls(
            host,
            hb_model_identifier=payload.get("hb_model_identifier"),
            hb_model_display_name=payload.get("hb_model_display_name"),
            hb_source_units=payload.get("hb_source_units"),
            hb_source_path=payload.get("hb_source_path"),
            energy_sql_path=payload.get("energy_sql_path"),
            energy_hoy=payload.get("energy_hoy"),
            energy_timestamp=payload.get("energy_timestamp"),
            energy_aggregation=payload.get("energy_aggregation"),
            radiance_sensor_grid_ids=payload.get("radiance_sensor_grid_ids") or [],
            radiance_irradiance_source=payload.get("radiance_irradiance_source"),
            radiance_hoy=payload.get("radiance_hoy"),
        )

    def apply_properties_from_dict(self, data: Mapping[str, Any]) -> None:
        """Apply serialized Honeybee extension properties to this object."""
        if isinstance(data.get("properties"), Mapping) and "honeybee" in data["properties"]:
            payload = data["properties"]["honeybee"]
        else:
            payload = data.get("honeybee", data)
        if not isinstance(payload, Mapping):
            return
        self.hb_model_identifier = payload.get("hb_model_identifier")
        self.hb_model_display_name = payload.get("hb_model_display_name")
        self.hb_source_units = payload.get("hb_source_units")
        self.hb_source_path = payload.get("hb_source_path")
        self.energy_sql_path = payload.get("energy_sql_path")
        self.energy_hoy = payload.get("energy_hoy")
        self.energy_timestamp = payload.get("energy_timestamp")
        self.energy_aggregation = payload.get("energy_aggregation")
        self.radiance_sensor_grid_ids = payload.get("radiance_sensor_grid_ids") or []
        self.radiance_irradiance_source = payload.get("radiance_irradiance_source")
        self.radiance_hoy = payload.get("radiance_hoy")

    def duplicate(self, new_host: Any = None) -> "ModelHoneybeeProperties":
        return ModelHoneybeeProperties(
            new_host or self._host,
            hb_model_identifier=self._hb_model_identifier,
            hb_model_display_name=self._hb_model_display_name,
            hb_source_units=self._hb_source_units,
            hb_source_path=self._hb_source_path,
            energy_sql_path=self._energy_sql_path,
            energy_hoy=self._energy_hoy,
            energy_timestamp=self._energy_timestamp,
            energy_aggregation=self._energy_aggregation,
            radiance_sensor_grid_ids=deepcopy(self._radiance_sensor_grid_ids),
            radiance_irradiance_source=self._radiance_irradiance_source,
            radiance_hoy=self._radiance_hoy,
        )

    def is_equivalent(self, other: Any) -> bool:
        """Return True if other has equivalent Honeybee extension properties."""
        if not isinstance(other, ModelHoneybeeProperties):
            return False
        return self.to_dict() == other.to_dict()

    def reset_to_default(self) -> None:
        """Reset all Honeybee extension properties to their default values."""
        self._hb_model_identifier = None
        self._hb_model_display_name = None
        self._hb_source_units = None
        self._hb_source_path = None
        self._energy_sql_path = None
        self._energy_hoy = None
        self._energy_timestamp = None
        self._energy_aggregation = None
        self._radiance_sensor_grid_ids.clear()
        self._radiance_irradiance_source = None
        self._radiance_hoy = None

    def ToString(self) -> str:
        return self.__repr__()

    def __repr__(self) -> str:
        return (
            f"ModelHoneybeeProperties(hb_model={self._hb_model_identifier!r}, "
            f"sql={self._energy_sql_path!r}, grids={len(self._radiance_sensor_grid_ids)})"
        )


class BoundarySurfaceHoneybeeProperties:
    """Honeybee Face/Aperture/Door/Shade provenance & coupling metadata on ``BoundarySurface``."""

    __slots__ = (
        "_host",
        "_hb_identifier",
        "_hb_object_type",
        "_hb_parent_face",
        "_hb_parent_room",
        "_hb_boundary_condition",
        "_hb_construction_id",
        "_energy_surface_key",
        "_energy_temperature_k",
        "_energy_convection_h",
        "_energy_inlet_velocity_m_s",
        "_radiance_irradiance_w_m2",
        "_radiance_source",
    )

    def __init__(
        self,
        host: Any,
        *,
        hb_identifier: str | None = None,
        hb_object_type: str | None = None,
        hb_parent_face: str | None = None,
        hb_parent_room: str | None = None,
        hb_boundary_condition: str | None = None,
        hb_construction_id: str | None = None,
        energy_surface_key: str | None = None,
        energy_temperature_k: float | None = None,
        energy_convection_h: float | None = None,
        energy_inlet_velocity_m_s: float | None = None,
        radiance_irradiance_w_m2: float | None = None,
        radiance_source: str | None = None,
    ) -> None:
        self._host = host
        self._hb_identifier = hb_identifier
        self._hb_object_type = hb_object_type
        self._hb_parent_face = hb_parent_face
        self._hb_parent_room = hb_parent_room
        self._hb_boundary_condition = hb_boundary_condition
        self._hb_construction_id = hb_construction_id
        self._energy_surface_key = energy_surface_key
        self._energy_temperature_k = (
            None if energy_temperature_k is None else float(energy_temperature_k)
        )
        self._energy_convection_h = (
            None if energy_convection_h is None else float(energy_convection_h)
        )
        self._energy_inlet_velocity_m_s = (
            None if energy_inlet_velocity_m_s is None else float(energy_inlet_velocity_m_s)
        )
        self._radiance_irradiance_w_m2 = (
            None if radiance_irradiance_w_m2 is None else float(radiance_irradiance_w_m2)
        )
        self._radiance_source = radiance_source

    @property
    def host(self) -> Any:
        return self._host

    @property
    def hb_identifier(self) -> str | None:
        return self._hb_identifier

    @hb_identifier.setter
    def hb_identifier(self, value: str | None) -> None:
        self._hb_identifier = None if value is None else str(value)

    @property
    def hb_object_type(self) -> str | None:
        return self._hb_object_type

    @hb_object_type.setter
    def hb_object_type(self, value: str | None) -> None:
        self._hb_object_type = None if value is None else str(value)

    @property
    def hb_parent_face(self) -> str | None:
        return self._hb_parent_face

    @hb_parent_face.setter
    def hb_parent_face(self, value: str | None) -> None:
        self._hb_parent_face = None if value is None else str(value)

    @property
    def hb_parent_room(self) -> str | None:
        return self._hb_parent_room

    @hb_parent_room.setter
    def hb_parent_room(self, value: str | None) -> None:
        self._hb_parent_room = None if value is None else str(value)

    @property
    def hb_boundary_condition(self) -> str | None:
        return self._hb_boundary_condition

    @hb_boundary_condition.setter
    def hb_boundary_condition(self, value: str | None) -> None:
        self._hb_boundary_condition = None if value is None else str(value)

    @property
    def hb_construction_id(self) -> str | None:
        return self._hb_construction_id

    @hb_construction_id.setter
    def hb_construction_id(self, value: str | None) -> None:
        self._hb_construction_id = None if value is None else str(value)

    @property
    def energy_surface_key(self) -> str | None:
        return self._energy_surface_key

    @energy_surface_key.setter
    def energy_surface_key(self, value: str | None) -> None:
        self._energy_surface_key = None if value is None else str(value)

    @property
    def energy_temperature_k(self) -> float | None:
        return self._energy_temperature_k

    @energy_temperature_k.setter
    def energy_temperature_k(self, value: float | None) -> None:
        self._energy_temperature_k = None if value is None else float(value)

    @property
    def energy_convection_h(self) -> float | None:
        return self._energy_convection_h

    @energy_convection_h.setter
    def energy_convection_h(self, value: float | None) -> None:
        self._energy_convection_h = None if value is None else float(value)

    @property
    def energy_inlet_velocity_m_s(self) -> float | None:
        return self._energy_inlet_velocity_m_s

    @energy_inlet_velocity_m_s.setter
    def energy_inlet_velocity_m_s(self, value: float | None) -> None:
        self._energy_inlet_velocity_m_s = None if value is None else float(value)

    @property
    def radiance_irradiance_w_m2(self) -> float | None:
        return self._radiance_irradiance_w_m2

    @radiance_irradiance_w_m2.setter
    def radiance_irradiance_w_m2(self, value: float | None) -> None:
        self._radiance_irradiance_w_m2 = None if value is None else float(value)

    @property
    def radiance_source(self) -> str | None:
        return self._radiance_source

    @radiance_source.setter
    def radiance_source(self, value: str | None) -> None:
        self._radiance_source = None if value is None else str(value)

    def to_dict(self, abridged: bool = False) -> dict[str, Any]:
        return {
            "honeybee": {
                "type": (
                    "BoundarySurfaceHoneybeePropertiesAbridged"
                    if abridged
                    else "BoundarySurfaceHoneybeeProperties"
                ),
                "hb_identifier": self._hb_identifier,
                "hb_object_type": self._hb_object_type,
                "hb_parent_face": self._hb_parent_face,
                "hb_parent_room": self._hb_parent_room,
                "hb_boundary_condition": self._hb_boundary_condition,
                "hb_construction_id": self._hb_construction_id,
                "energy_surface_key": self._energy_surface_key,
                "energy_temperature_k": self._energy_temperature_k,
                "energy_convection_h": self._energy_convection_h,
                "energy_inlet_velocity_m_s": self._energy_inlet_velocity_m_s,
                "radiance_irradiance_w_m2": self._radiance_irradiance_w_m2,
                "radiance_source": self._radiance_source,
            }
        }

    @classmethod
    def from_dict(
        cls, data: Mapping[str, Any], host: Any = None
    ) -> "BoundarySurfaceHoneybeeProperties":
        payload = data.get("honeybee", data)
        return cls(
            host,
            hb_identifier=payload.get("hb_identifier"),
            hb_object_type=payload.get("hb_object_type"),
            hb_parent_face=payload.get("hb_parent_face"),
            hb_parent_room=payload.get("hb_parent_room"),
            hb_boundary_condition=payload.get("hb_boundary_condition"),
            hb_construction_id=payload.get("hb_construction_id"),
            energy_surface_key=payload.get("energy_surface_key"),
            energy_temperature_k=payload.get("energy_temperature_k"),
            energy_convection_h=payload.get("energy_convection_h"),
            energy_inlet_velocity_m_s=payload.get("energy_inlet_velocity_m_s"),
            radiance_irradiance_w_m2=payload.get("radiance_irradiance_w_m2"),
            radiance_source=payload.get("radiance_source"),
        )

    def apply_properties_from_dict(self, abridged_data: Mapping[str, Any]) -> None:
        """Apply serialized abridged Honeybee properties to this object."""
        payload = abridged_data.get("honeybee", abridged_data)
        if not isinstance(payload, Mapping):
            return
        self.hb_identifier = payload.get("hb_identifier")
        self.hb_object_type = payload.get("hb_object_type")
        self.hb_parent_face = payload.get("hb_parent_face")
        self.hb_parent_room = payload.get("hb_parent_room")
        self.hb_boundary_condition = payload.get("hb_boundary_condition")
        self.hb_construction_id = payload.get("hb_construction_id")
        self.energy_surface_key = payload.get("energy_surface_key")
        self.energy_temperature_k = payload.get("energy_temperature_k")
        self.energy_convection_h = payload.get("energy_convection_h")
        self.energy_inlet_velocity_m_s = payload.get("energy_inlet_velocity_m_s")
        self.radiance_irradiance_w_m2 = payload.get("radiance_irradiance_w_m2")
        self.radiance_source = payload.get("radiance_source")

    def duplicate(self, new_host: Any = None) -> "BoundarySurfaceHoneybeeProperties":
        return BoundarySurfaceHoneybeeProperties(
            new_host or self._host,
            hb_identifier=self._hb_identifier,
            hb_object_type=self._hb_object_type,
            hb_parent_face=self._hb_parent_face,
            hb_parent_room=self._hb_parent_room,
            hb_boundary_condition=self._hb_boundary_condition,
            hb_construction_id=self._hb_construction_id,
            energy_surface_key=self._energy_surface_key,
            energy_temperature_k=self._energy_temperature_k,
            energy_convection_h=self._energy_convection_h,
            energy_inlet_velocity_m_s=self._energy_inlet_velocity_m_s,
            radiance_irradiance_w_m2=self._radiance_irradiance_w_m2,
            radiance_source=self._radiance_source,
        )

    def is_equivalent(self, other: Any) -> bool:
        """Return True if other has equivalent Honeybee extension properties."""
        if not isinstance(other, BoundarySurfaceHoneybeeProperties):
            return False
        return self.to_dict(abridged=False) == other.to_dict(abridged=False)

    def reset_to_default(self) -> None:
        """Reset all Honeybee extension properties to their default values."""
        self._hb_identifier = None
        self._hb_object_type = None
        self._hb_parent_face = None
        self._hb_parent_room = None
        self._hb_boundary_condition = None
        self._hb_construction_id = None
        self._energy_surface_key = None
        self._energy_temperature_k = None
        self._energy_convection_h = None
        self._energy_inlet_velocity_m_s = None
        self._radiance_irradiance_w_m2 = None
        self._radiance_source = None

    def ToString(self) -> str:
        return self.__repr__()

    def __repr__(self) -> str:
        return (
            f"BoundarySurfaceHoneybeeProperties(hb_id={self._hb_identifier!r}, "
            f"type={self._hb_object_type!r}, room={self._hb_parent_room!r})"
        )


class ZoneHoneybeeProperties:
    """Honeybee Room provenance & EnergyPlus zone coupling metadata on ``butterfly.zone.Zone``."""

    __slots__ = (
        "_host",
        "_hb_room_identifier",
        "_hb_room_display_name",
        "_hb_program_type",
        "_energy_zone_key",
        "_energy_mean_air_temp_k",
        "_energy_relative_humidity_pct",
        "_energy_ventilation_mass_flow_kg_s",
        "_energy_infiltration_vol_flow_m3_s",
        "_energy_mech_vent_mass_flow_kg_s",
    )

    def __init__(
        self,
        host: Any,
        *,
        hb_room_identifier: str | None = None,
        hb_room_display_name: str | None = None,
        hb_program_type: str | None = None,
        energy_zone_key: str | None = None,
        energy_mean_air_temp_k: float | None = None,
        energy_relative_humidity_pct: float | None = None,
        energy_ventilation_mass_flow_kg_s: float | None = None,
        energy_infiltration_vol_flow_m3_s: float | None = None,
        energy_mech_vent_mass_flow_kg_s: float | None = None,
    ) -> None:
        self._host = host
        self._hb_room_identifier = hb_room_identifier
        self._hb_room_display_name = hb_room_display_name
        self._hb_program_type = hb_program_type
        self._energy_zone_key = energy_zone_key
        self._energy_mean_air_temp_k = (
            None if energy_mean_air_temp_k is None else float(energy_mean_air_temp_k)
        )
        self._energy_relative_humidity_pct = (
            None
            if energy_relative_humidity_pct is None
            else float(energy_relative_humidity_pct)
        )
        self._energy_ventilation_mass_flow_kg_s = (
            None
            if energy_ventilation_mass_flow_kg_s is None
            else float(energy_ventilation_mass_flow_kg_s)
        )
        self._energy_infiltration_vol_flow_m3_s = (
            None
            if energy_infiltration_vol_flow_m3_s is None
            else float(energy_infiltration_vol_flow_m3_s)
        )
        self._energy_mech_vent_mass_flow_kg_s = (
            None
            if energy_mech_vent_mass_flow_kg_s is None
            else float(energy_mech_vent_mass_flow_kg_s)
        )

    @property
    def host(self) -> Any:
        return self._host

    @property
    def hb_room_identifier(self) -> str | None:
        return self._hb_room_identifier

    @hb_room_identifier.setter
    def hb_room_identifier(self, value: str | None) -> None:
        self._hb_room_identifier = None if value is None else str(value)

    @property
    def hb_room_display_name(self) -> str | None:
        return self._hb_room_display_name

    @hb_room_display_name.setter
    def hb_room_display_name(self, value: str | None) -> None:
        self._hb_room_display_name = None if value is None else str(value)

    @property
    def hb_program_type(self) -> str | None:
        return self._hb_program_type

    @hb_program_type.setter
    def hb_program_type(self, value: str | None) -> None:
        self._hb_program_type = None if value is None else str(value)

    @property
    def energy_zone_key(self) -> str | None:
        return self._energy_zone_key

    @energy_zone_key.setter
    def energy_zone_key(self, value: str | None) -> None:
        self._energy_zone_key = None if value is None else str(value)

    @property
    def energy_mean_air_temp_k(self) -> float | None:
        return self._energy_mean_air_temp_k

    @energy_mean_air_temp_k.setter
    def energy_mean_air_temp_k(self, value: float | None) -> None:
        self._energy_mean_air_temp_k = None if value is None else float(value)

    @property
    def energy_relative_humidity_pct(self) -> float | None:
        return self._energy_relative_humidity_pct

    @energy_relative_humidity_pct.setter
    def energy_relative_humidity_pct(self, value: float | None) -> None:
        self._energy_relative_humidity_pct = None if value is None else float(value)

    @property
    def energy_ventilation_mass_flow_kg_s(self) -> float | None:
        return self._energy_ventilation_mass_flow_kg_s

    @energy_ventilation_mass_flow_kg_s.setter
    def energy_ventilation_mass_flow_kg_s(self, value: float | None) -> None:
        self._energy_ventilation_mass_flow_kg_s = None if value is None else float(value)

    @property
    def energy_infiltration_vol_flow_m3_s(self) -> float | None:
        return self._energy_infiltration_vol_flow_m3_s

    @energy_infiltration_vol_flow_m3_s.setter
    def energy_infiltration_vol_flow_m3_s(self, value: float | None) -> None:
        self._energy_infiltration_vol_flow_m3_s = None if value is None else float(value)

    @property
    def energy_mech_vent_mass_flow_kg_s(self) -> float | None:
        return self._energy_mech_vent_mass_flow_kg_s

    @energy_mech_vent_mass_flow_kg_s.setter
    def energy_mech_vent_mass_flow_kg_s(self, value: float | None) -> None:
        self._energy_mech_vent_mass_flow_kg_s = None if value is None else float(value)

    def to_dict(self, abridged: bool = False) -> dict[str, Any]:
        return {
            "honeybee": {
                "type": (
                    "ZoneHoneybeePropertiesAbridged"
                    if abridged
                    else "ZoneHoneybeeProperties"
                ),
                "hb_room_identifier": self._hb_room_identifier,
                "hb_room_display_name": self._hb_room_display_name,
                "hb_program_type": self._hb_program_type,
                "energy_zone_key": self._energy_zone_key,
                "energy_mean_air_temp_k": self._energy_mean_air_temp_k,
                "energy_relative_humidity_pct": self._energy_relative_humidity_pct,
                "energy_ventilation_mass_flow_kg_s": self._energy_ventilation_mass_flow_kg_s,
                "energy_infiltration_vol_flow_m3_s": self._energy_infiltration_vol_flow_m3_s,
                "energy_mech_vent_mass_flow_kg_s": self._energy_mech_vent_mass_flow_kg_s,
            }
        }

    @classmethod
    def from_dict(
        cls, data: Mapping[str, Any], host: Any = None
    ) -> "ZoneHoneybeeProperties":
        payload = data.get("honeybee", data)
        return cls(
            host,
            hb_room_identifier=payload.get("hb_room_identifier"),
            hb_room_display_name=payload.get("hb_room_display_name"),
            hb_program_type=payload.get("hb_program_type"),
            energy_zone_key=payload.get("energy_zone_key"),
            energy_mean_air_temp_k=payload.get("energy_mean_air_temp_k"),
            energy_relative_humidity_pct=payload.get("energy_relative_humidity_pct"),
            energy_ventilation_mass_flow_kg_s=payload.get("energy_ventilation_mass_flow_kg_s"),
            energy_infiltration_vol_flow_m3_s=payload.get("energy_infiltration_vol_flow_m3_s"),
            energy_mech_vent_mass_flow_kg_s=payload.get("energy_mech_vent_mass_flow_kg_s"),
        )

    def apply_properties_from_dict(self, abridged_data: Mapping[str, Any]) -> None:
        """Apply serialized abridged Honeybee properties to this object."""
        payload = abridged_data.get("honeybee", abridged_data)
        if not isinstance(payload, Mapping):
            return
        self.hb_room_identifier = payload.get("hb_room_identifier")
        self.hb_room_display_name = payload.get("hb_room_display_name")
        self.hb_program_type = payload.get("hb_program_type")
        self.energy_zone_key = payload.get("energy_zone_key")
        self.energy_mean_air_temp_k = payload.get("energy_mean_air_temp_k")
        self.energy_relative_humidity_pct = payload.get("energy_relative_humidity_pct")
        self.energy_ventilation_mass_flow_kg_s = payload.get("energy_ventilation_mass_flow_kg_s")
        self.energy_infiltration_vol_flow_m3_s = payload.get("energy_infiltration_vol_flow_m3_s")
        self.energy_mech_vent_mass_flow_kg_s = payload.get("energy_mech_vent_mass_flow_kg_s")

    def duplicate(self, new_host: Any = None) -> "ZoneHoneybeeProperties":
        return ZoneHoneybeeProperties(
            new_host or self._host,
            hb_room_identifier=self._hb_room_identifier,
            hb_room_display_name=self._hb_room_display_name,
            hb_program_type=self._hb_program_type,
            energy_zone_key=self._energy_zone_key,
            energy_mean_air_temp_k=self._energy_mean_air_temp_k,
            energy_relative_humidity_pct=self._energy_relative_humidity_pct,
            energy_ventilation_mass_flow_kg_s=self._energy_ventilation_mass_flow_kg_s,
            energy_infiltration_vol_flow_m3_s=self._energy_infiltration_vol_flow_m3_s,
            energy_mech_vent_mass_flow_kg_s=self._energy_mech_vent_mass_flow_kg_s,
        )

    def is_equivalent(self, other: Any) -> bool:
        """Return True if other has equivalent Honeybee extension properties."""
        if not isinstance(other, ZoneHoneybeeProperties):
            return False
        return self.to_dict(abridged=False) == other.to_dict(abridged=False)

    def reset_to_default(self) -> None:
        """Reset all Honeybee extension properties to their default values."""
        self._hb_room_identifier = None
        self._hb_room_display_name = None
        self._hb_program_type = None
        self._energy_zone_key = None
        self._energy_mean_air_temp_k = None
        self._energy_relative_humidity_pct = None
        self._energy_ventilation_mass_flow_kg_s = None
        self._energy_infiltration_vol_flow_m3_s = None
        self._energy_mech_vent_mass_flow_kg_s = None

    def ToString(self) -> str:
        return self.__repr__()

    def __repr__(self) -> str:
        return (
            f"ZoneHoneybeeProperties(hb_room={self._hb_room_identifier!r}, "
            f"T_air={self._energy_mean_air_temp_k!r}K)"
        )
