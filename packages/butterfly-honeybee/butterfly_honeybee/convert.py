# coding: utf-8
"""High-fidelity conversion from ``honeybee.model.Model`` to ``butterfly.model.Model``."""
from __future__ import annotations

import os
from typing import Any, Sequence

from butterfly.boundarycondition import CoupledThermalBC, WallBC
from butterfly.model import Model
from butterfly.probe import PostProcessSettings
from butterfly.units import conversion_factor_to_meters

from .radiance import probe_cloud_from_sensor_grid


def _extract_optical_properties(
    hb_obj: Any,
    study_type: str,
) -> tuple[float | None, float | None, str | None]:
    """Extract ``(emissivity, solar_absorptance, construction_id)`` from an HB object.

    Supports ``honeybee-energy`` ``OpaqueConstruction`` (using inside properties for
    indoor studies and outside properties for outdoor/umcf studies), as well as
    ``WindowConstruction`` and ``ShadeConstruction`` when present.
    """
    props = getattr(hb_obj, "properties", None)
    if props is None or not hasattr(props, "energy"):
        return None, None, None

    try:
        energy_props = props.energy
        construction = getattr(energy_props, "construction", None)
    except Exception:
        return None, None, None

    if construction is None:
        return None, None, None

    construction_id = getattr(construction, "identifier", None)
    is_indoor = study_type == "indoor"

    emissivity: float | None = None
    solar_absorptance: float | None = None

    # 1. OpaqueConstruction (has inside/outside_emissivity, inside/outside_solar_reflectance, inside/outside_material)
    if is_indoor:
        if hasattr(construction, "inside_emissivity"):
            try:
                emissivity = float(construction.inside_emissivity)
            except Exception:
                pass
        if hasattr(construction, "inside_material"):
            mat = construction.inside_material
            if hasattr(mat, "solar_absorptance"):
                try:
                    solar_absorptance = float(mat.solar_absorptance)
                except Exception:
                    pass
            if emissivity is None and hasattr(mat, "thermal_absorptance"):
                try:
                    emissivity = float(mat.thermal_absorptance)
                except Exception:
                    pass
        if solar_absorptance is None and hasattr(construction, "inside_solar_reflectance"):
            try:
                solar_absorptance = 1.0 - float(construction.inside_solar_reflectance)
            except Exception:
                pass
    else:
        if hasattr(construction, "outside_emissivity"):
            try:
                emissivity = float(construction.outside_emissivity)
            except Exception:
                pass
        if hasattr(construction, "outside_material"):
            mat = construction.outside_material
            if hasattr(mat, "solar_absorptance"):
                try:
                    solar_absorptance = float(mat.solar_absorptance)
                except Exception:
                    pass
            if emissivity is None and hasattr(mat, "thermal_absorptance"):
                try:
                    emissivity = float(mat.thermal_absorptance)
                except Exception:
                    pass
        if solar_absorptance is None and hasattr(construction, "outside_solar_reflectance"):
            try:
                solar_absorptance = 1.0 - float(construction.outside_solar_reflectance)
            except Exception:
                pass

    # 2. ShadeConstruction (solar_reflectance, visible_reflectance)
    if solar_absorptance is None and hasattr(construction, "solar_reflectance"):
        try:
            solar_absorptance = 1.0 - float(construction.solar_reflectance)
        except Exception:
            pass

    # 3. Clamp valid ranges [0, 1]
    if emissivity is not None:
        emissivity = max(0.0, min(1.0, emissivity))
    if solar_absorptance is not None:
        solar_absorptance = max(0.0, min(1.0, solar_absorptance))

    return emissivity, solar_absorptance, construction_id


def _index_hb_objects(
    hb_model: Any,
) -> tuple[
    dict[str, tuple[Any, str, str | None, str | None]],
    dict[str, Any],
]:
    """Index all Honeybee geometry objects by exact identifier for fast enrichment.

    Returns:
        Tuple ``(surface_obj_map, room_map)`` where ``surface_obj_map[hb_id]`` is
        ``(hb_obj, object_type_name, parent_face_id, parent_room_id)``.
    """
    surface_map: dict[str, tuple[Any, str, str | None, str | None]] = {}
    room_map: dict[str, Any] = {}

    for room in getattr(hb_model, "rooms", ()) or ():
        room_map[room.identifier] = room
        for face in getattr(room, "faces", ()) or ():
            surface_map[face.identifier] = (face, "Face", None, room.identifier)
            for ap in getattr(face, "apertures", ()) or ():
                surface_map[ap.identifier] = (ap, "Aperture", face.identifier, room.identifier)
                for shd in (getattr(ap, "indoor_shades", ()) or ()) + (
                    getattr(ap, "outdoor_shades", ()) or ()
                ):
                    surface_map[shd.identifier] = (shd, "Shade", face.identifier, room.identifier)
            for dr in getattr(face, "doors", ()) or ():
                surface_map[dr.identifier] = (dr, "Door", face.identifier, room.identifier)
                for shd in (getattr(dr, "indoor_shades", ()) or ()) + (
                    getattr(dr, "outdoor_shades", ()) or ()
                ):
                    surface_map[shd.identifier] = (shd, "Shade", face.identifier, room.identifier)
            for shd in (getattr(face, "indoor_shades", ()) or ()) + (
                getattr(face, "outdoor_shades", ()) or ()
            ):
                surface_map[shd.identifier] = (shd, "Shade", face.identifier, room.identifier)
        for shd in (getattr(room, "indoor_shades", ()) or ()) + (
            getattr(room, "outdoor_shades", ()) or ()
        ):
            surface_map[shd.identifier] = (shd, "Shade", None, room.identifier)

    for face in getattr(hb_model, "orphaned_faces", ()) or ():
        surface_map[face.identifier] = (face, "Face", None, None)
    for ap in getattr(hb_model, "orphaned_apertures", ()) or ():
        surface_map[ap.identifier] = (ap, "Aperture", None, None)
    for dr in getattr(hb_model, "orphaned_doors", ()) or ():
        surface_map[dr.identifier] = (dr, "Door", None, None)
    for shd in getattr(hb_model, "orphaned_shades", ()) or ():
        surface_map[shd.identifier] = (shd, "Shade", None, None)

    return surface_map, room_map


def hb_model_to_butterfly(
    hb_model: Any,
    study_type: str = "indoor",
    *,
    include_shades: bool = True,
    operable_as_opening: bool = True,
    extract_sensor_grids: bool = True,
    sensor_grid_fields: Sequence[str] = ("U", "p", "T"),
    use_coupled_thermal: bool = False,
    source_path: str | None = None,
) -> Model:
    """High-fidelity conversion from ``honeybee.model.Model`` to ``butterfly.model.Model``.

    Wraps and enriches ``butterfly.Model.from_honeybee()`` with:
    1. Exact Honeybee ``Room`` / ``Face`` / ``Aperture`` / ``Door`` / ``Shade`` provenance
       stored in ``model.properties.honeybee``, ``surface.properties.honeybee``, and
       ``zone.properties.honeybee``.
    2. Optical properties (``emissivity``, ``solar_absorptance``) extracted from
       ``honeybee-energy`` constructions onto ``WallBC`` / ``CoupledThermalBC``.
    3. Automatic extraction of ``honeybee_radiance.sensorgrid.SensorGrid`` objects from
       ``hb_model.properties.radiance.sensor_grids`` into SI-meter ``ProbeCloud``s with
       1:1 sensor index alignment.

    Args:
        hb_model: A ``honeybee.model.Model`` instance.
        study_type: ``'indoor'``, ``'outdoor'``, or ``'umcf'`` (default ``'indoor'``).
        include_shades: Include indoor shades (indoor) or outdoor/orphaned shades (outdoor/umcf).
        operable_as_opening: In indoor mode, map operable apertures to ``OpeningBC``.
        extract_sensor_grids: Convert ``hb_model.properties.radiance.sensor_grids`` into
            ``ProbeCloud``s attached to ``bf_model.post_process``. (Default: True).
        sensor_grid_fields: Default OpenFOAM fields for extracted ``ProbeCloud``s.
        use_coupled_thermal: If True, upgrade opaque ``WallBC`` surfaces to
            ``CoupledThermalBC`` carrying extracted emissivity and solar absorptance.
        source_path: Optional source ``.hbjson`` file path stored in model provenance.

    Returns:
        Enriched ``butterfly.model.Model`` normalized to SI ``Meters``.
    """
    bf_model = Model.from_honeybee(
        hb_model,
        mode=study_type,
        include_shades=include_shades,
        operable_as_opening=operable_as_opening,
    )

    hb_units = getattr(hb_model, "units", "Meters")
    scale_to_m = conversion_factor_to_meters(hb_units)
    surface_map, room_map = _index_hb_objects(hb_model)

    # 1. Populate model-level Honeybee provenance
    m_hb = bf_model.properties.honeybee
    m_hb.hb_model_identifier = getattr(hb_model, "identifier", None)
    m_hb.hb_model_display_name = getattr(hb_model, "display_name", None)
    m_hb.hb_source_units = hb_units
    if source_path is not None:
        m_hb.hb_source_path = os.path.abspath(source_path)

    # 2. Enrich every BoundarySurface with exact HB metadata & optical properties
    for surf in bf_model.surfaces:
        ud = surf.user_data or {}
        hb_id = ud.get("hb_identifier")
        s_hb = surf.properties.honeybee
        s_hb.hb_identifier = hb_id
        s_hb.hb_parent_face = ud.get("hb_parent_face")
        s_hb.hb_parent_room = ud.get("hb_parent_room")
        s_hb.hb_boundary_condition = ud.get("hb_boundary_condition")

        entry = surface_map.get(hb_id) if hb_id else None
        if entry is not None:
            hb_obj, obj_type, parent_face, parent_room = entry
            s_hb.hb_object_type = obj_type
            if s_hb.hb_parent_face is None and parent_face is not None:
                s_hb.hb_parent_face = parent_face
            if s_hb.hb_parent_room is None and parent_room is not None:
                s_hb.hb_parent_room = parent_room
            if s_hb.hb_boundary_condition is None and hasattr(hb_obj, "boundary_condition"):
                s_hb.hb_boundary_condition = type(hb_obj.boundary_condition).__name__

            emissivity, solar_abs, constr_id = _extract_optical_properties(hb_obj, study_type)
            s_hb.hb_construction_id = constr_id

            bc = surf.boundary_condition
            if use_coupled_thermal and isinstance(bc, WallBC):
                coupled = CoupledThermalBC(
                    neighbor_region="solid",
                    emissivity=emissivity if emissivity is not None else bc.emissivity,
                    solar_absorptance=(
                        solar_abs if solar_abs is not None else bc.solar_absorptance
                    ),
                )
                surf.boundary_condition = coupled
            elif isinstance(bc, (WallBC, CoupledThermalBC)):
                if emissivity is not None or solar_abs is not None:
                    new_bc = bc.duplicate() if getattr(bc, "_locked", False) else bc
                    if emissivity is not None:
                        new_bc.emissivity = emissivity
                    if solar_abs is not None:
                        new_bc.solar_absorptance = solar_abs
                    if new_bc is not bc:
                        surf.boundary_condition = new_bc

    # 3. Enrich every Zone with exact HB Room provenance
    for zone in bf_model.zones:
        ud = zone.user_data or {}
        hb_room_id = ud.get("hb_identifier")
        z_hb = zone.properties.honeybee
        z_hb.hb_room_identifier = hb_room_id
        hb_room = room_map.get(hb_room_id) if hb_room_id else None
        if hb_room is not None:
            z_hb.hb_room_display_name = getattr(hb_room, "display_name", None)
            if hasattr(hb_room, "properties") and hasattr(hb_room.properties, "energy"):
                try:
                    prog = getattr(hb_room.properties.energy, "program_type", None)
                    if prog is not None:
                        z_hb.hb_program_type = getattr(prog, "identifier", None)
                except Exception:
                    pass

    # 4. Automatically extract HB-Radiance SensorGrids -> ProbeClouds (1:1 aligned, SI meters)
    if extract_sensor_grids:
        hb_props = getattr(hb_model, "properties", None)
        rad_props = getattr(hb_props, "radiance", None) if hb_props is not None else None
        sensor_grids = getattr(rad_props, "sensor_grids", None) if rad_props is not None else None
        if sensor_grids:
            existing_clouds = list(bf_model.post_process.probe_clouds)
            used_cloud_ids = {c.identifier for c in existing_clouds}
            extracted_ids: list[str] = []

            for sg in sensor_grids:
                cloud = probe_cloud_from_sensor_grid(
                    sg,
                    fields=sensor_grid_fields,
                    scale_factor=scale_to_m,
                )
                # Ensure unique ProbeCloud identifier if multiple grids sanitize identically
                if cloud.identifier in used_cloud_ids:
                    idx = 1
                    base = cloud.identifier
                    while f"{base[:60]}_{idx}" in used_cloud_ids:
                        idx += 1
                    cloud = probe_cloud_from_sensor_grid(
                        sg,
                        fields=sensor_grid_fields,
                        identifier=f"{base[:60]}_{idx}",
                        scale_factor=scale_to_m,
                    )
                used_cloud_ids.add(cloud.identifier)
                existing_clouds.append(cloud)
                extracted_ids.append(getattr(sg, "identifier", cloud.identifier))

            bf_model.post_process = PostProcessSettings(
                probe_clouds=existing_clouds,
                cutting_planes=bf_model.post_process.cutting_planes,
                iso_surfaces=bf_model.post_process.iso_surfaces,
                patch_samples=bf_model.post_process.patch_samples,
                stream_lines=bf_model.post_process.stream_lines,
                set_format=bf_model.post_process.set_format,
                surface_format=bf_model.post_process.surface_format,
            )
            m_hb.radiance_sensor_grid_ids = extracted_ids

    return bf_model


def hbjson_to_butterfly(
    hbjson_path: str | os.PathLike[str],
    study_type: str = "indoor",
    **kwargs: Any,
) -> Model:
    """Load a Honeybee ``.hbjson`` file and convert it via :func:`hb_model_to_butterfly`."""
    from honeybee.model import Model as HBModel

    path_str = os.fspath(hbjson_path)
    hb_model = HBModel.from_hbjson(path_str)
    return hb_model_to_butterfly(
        hb_model,
        study_type=study_type,
        source_path=path_str,
        **kwargs,
    )
