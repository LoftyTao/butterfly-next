# coding: utf-8
"""Unified UMCF-HAM material, solid region, and weather helpers (IronPython 2.7 + CPython 3).

Follows the canonical Ladybug Tools architecture:
- In Grasshopper / Rhino, native Rhino geometry (Box, Brep, Surface, Mesh) or
  Butterfly Face objects are converted to CAD-agnostic ``ladybug_geometry``
  objects via ``ladybug_rhino.togeometry``.
- In pure Python (CLI, SDK, tests, headless servers), ``ladybug_geometry``
  objects (``Polyface3D``, ``Mesh3D``, ``Face3D``) and ``BoundarySurface`` are
  accepted directly with zero Rhino or Grasshopper dependency.
- All serialized dictionaries strictly conform to ``butterfly_schema.umcf``
  (``HAMMaterialLayer``, ``HAMRegionConfig``, ``UMCFWeatherConfig``).
"""
from __future__ import absolute_import

from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.polyface import Polyface3D

from butterfly.room import Room
from butterfly.surface import BoundarySurface
from butterfly.typing import float_in_range, is_text, valid_identifier
from butterfly.zone import Zone
from butterfly_grasshopper.rhinoutil import coerce_geometry

try:
    from ladybug_rhino.togeometry import to_face3d, to_mesh3d, to_polyface3d
except Exception:
    to_face3d = to_mesh3d = to_polyface3d = None

# Default porous material properties matching UMCF buildingMaterialModel presets.
MATERIAL_PRESETS = {
    'Hamstad5Brick': (1600.0, 1000.0, 0.682, 0.0),
    'Soil': (1150.0, 650.0, 1.5, 0.0),
    'Hamstad5Insulation': (73.9, 1000.0, 0.034, 0.0),
    'HamstadConcrete': (1980.0, 820.0, 1.35, 0.0),
    'Concrete': (2300.0, 880.0, 1.6, 0.0),
    'Asphalt': (2100.0, 920.0, 0.75, 0.0),
    'Wood': (550.0, 1600.0, 0.14, 0.0),
    'Plaster': (1400.0, 1000.0, 0.5, 0.0),
}

_PRESET_INDEX = (
    'Hamstad5Brick',
    'Soil',
    'Hamstad5Insulation',
    'HamstadConcrete',
    'Concrete',
    'Asphalt',
    'Wood',
    'Plaster',
)


class _HAMObject(object):
    """Lightweight Ladybug-style wrapper so Grasshopper never flattens dicts into keys."""

    def __init__(self, data, summary=''):
        self._data = dict(data)
        self._summary = summary or self._data.get('type', 'HAMObject')

    def to_dict(self):
        out = {}
        for k, v in self._data.items():
            if isinstance(v, _HAMObject):
                out[k] = v.to_dict()
            elif isinstance(v, list):
                out[k] = [x.to_dict() if isinstance(x, _HAMObject) else x for x in v]
            else:
                out[k] = v
        return out

    def get(self, key, default=None):
        return self._data.get(key, default)

    def __getitem__(self, key):
        return self._data[key]

    def __setitem__(self, key, value):
        self._data[key] = value

    def __contains__(self, key):
        return key in self._data

    def keys(self):
        return self._data.keys()

    def ToString(self):
        return self._summary

    def __repr__(self):
        return self._summary


class HAMMaterial(_HAMObject):
    """Porous HAM building or soil material layer (schema: HAMMaterialLayer)."""


class HAMConstruction(_HAMObject):
    """Geometry-free porous multi-layer HAM assembly (schema: HAMConstruction)."""


class HAMSet(_HAMObject):
    """Reusable set of default HAM constructions for walls, roofs, and ground (schema: HAMSet)."""


class HAMRegion(_HAMObject):
    """Coupled porous solid HAM region (schema: HAMRegionConfig)."""


class UMCFWeather(_HAMObject):
    """Hourly meteorological forcing for UMCF simulations (schema: UMCFWeatherConfig)."""


# Backward-compatible alias
HAMWeather = UMCFWeather


def _unwrap_data(obj):
    """Return the underlying dict from a _HAMObject or plain dict."""
    if isinstance(obj, _HAMObject):
        return obj.to_dict()
    return obj


def positive(value, label='parameter'):
    """Validate a strictly positive finite float."""
    val = float_in_range(value, 0.0)
    if val <= 0.0:
        raise ValueError('Expected a positive value for {}.'.format(label))
    return val


def to_lbt_geometry(geo):
    """Convert Rhino geometry, Butterfly Face/Room, or ladybug_geometry into a canonical LBT object."""
    if geo is None:
        return None
    if isinstance(geo, Room):
        if geo.polyface is not None:
            return geo.polyface
        if geo.boundary_surfaces:
            return to_lbt_mesh3d(list(geo.boundary_surfaces))
        if geo.faces:
            return Polyface3D.from_faces(geo.faces, 0.01)
        return None
    if isinstance(geo, Zone):
        if geo.faces:
            return Polyface3D.from_faces(geo.faces, 0.01)
        return None
    if isinstance(geo, BoundarySurface):
        return geo.geometry
    if isinstance(geo, (Mesh3D, Polyface3D, Face3D)):
        return geo
    if isinstance(geo, dict):
        gtype = geo.get('type')
        if gtype == 'Mesh3D':
            return Mesh3D.from_dict(geo)
        if gtype == 'Polyface3D':
            return Polyface3D.from_dict(geo)
        if gtype == 'Face3D':
            return Face3D.from_dict(geo)

    obj = coerce_geometry(geo)
    if isinstance(obj, BoundarySurface):
        return obj.geometry
    if isinstance(obj, (Mesh3D, Polyface3D, Face3D)):
        return obj

    if to_mesh3d is None:
        raise ValueError(
            'Expected a Butterfly Face, ladybug_geometry Mesh3D/Polyface3D/Face3D, '
            'or Rhino geometry with ladybug_rhino installed, got {}.'.format(type(obj).__name__)
        )

    tname = type(obj).__name__
    if tname == 'Mesh':
        return to_mesh3d(obj)
    if tname in ('Brep', 'Extrusion', 'Box'):
        try:
            pf = to_polyface3d(obj)
            if pf is not None:
                return pf
        except Exception:
            pass
        faces = to_face3d(obj)
        if faces:
            if len(faces) == 1:
                return faces[0]
            return Polyface3D.from_faces(faces, 0.01)
    if tname in ('Surface', 'NurbsSurface', 'PlaneSurface'):
        faces = to_face3d(obj)
        if faces:
            return faces[0] if len(faces) == 1 else Polyface3D.from_faces(faces, 0.01)

    try:
        return to_mesh3d(obj)
    except Exception:
        faces = to_face3d(obj)
        if faces:
            return faces[0] if len(faces) == 1 else Polyface3D.from_faces(faces, 0.01)
    raise ValueError('Unsupported geometry input: {}'.format(tname))


def to_lbt_mesh3d(geos):
    """Convert one or more Rhino, Butterfly Face, or ladybug_geometry objects into a single Mesh3D."""
    items = geos if isinstance(geos, (list, tuple)) else [geos]
    meshes = []
    for item in items:
        if item is None:
            continue
        lg = to_lbt_geometry(item)
        if isinstance(lg, Mesh3D):
            meshes.append(lg)
        elif isinstance(lg, Polyface3D):
            meshes.append(Mesh3D.join_meshes([f.triangulated_mesh3d for f in lg.faces]))
        elif isinstance(lg, Face3D):
            meshes.append(lg.triangulated_mesh3d)
    if not meshes:
        return None
    return meshes[0] if len(meshes) == 1 else Mesh3D.join_meshes(meshes)


def _extract_bbox(geo):
    """Extract ([xmin, ymin, zmin], [xmax, ymax, zmax]) via ladybug_geometry."""
    if geo is None:
        return None
    if isinstance(geo, Zone):
        bb = getattr(geo, 'bounding_box', None)
        if bb is not None:
            return (
                [float(bb.min_point.x), float(bb.min_point.y), float(bb.min_point.z)],
                [float(bb.max_point.x), float(bb.max_point.y), float(bb.max_point.z)],
            )
    if isinstance(geo, (list, tuple)):
        if (
            len(geo) == 2
            and isinstance(geo[0], (list, tuple)) and len(geo[0]) == 3
            and isinstance(geo[1], (list, tuple)) and len(geo[1]) == 3
        ):
            return (
                [float(geo[0][0]), float(geo[0][1]), float(geo[0][2])],
                [float(geo[1][0]), float(geo[1][1]), float(geo[1][2])],
            )
        # List of geometries / BF Faces
        sub_boxes = [_extract_bbox(g) for g in geo if g is not None]
        if not sub_boxes:
            return None
        return (
            [min(b[0][k] for b in sub_boxes) for k in range(3)],
            [max(b[1][k] for b in sub_boxes) for k in range(3)],
        )
    lg = to_lbt_geometry(geo)
    mn, mx = lg.min, lg.max
    return ([float(mn.x), float(mn.y), float(mn.z)], [float(mx.x), float(mx.y), float(mx.z)])


def _is_mesh_geometry(geo):
    """Return True if the input is a Mesh3D, Mesh-backed BF Face, Room, or native Rhino Mesh."""
    if isinstance(geo, (list, tuple)):
        return any(_is_mesh_geometry(g) for g in geo if g is not None)
    if isinstance(geo, Room):
        return any(_is_mesh_geometry(s) for s in geo.boundary_surfaces)
    if isinstance(geo, BoundarySurface):
        return isinstance(geo.geometry, Mesh3D)
    if isinstance(geo, Mesh3D):
        return True
    if isinstance(geo, dict) and geo.get('type') == 'Mesh3D':
        return True
    obj = coerce_geometry(geo)
    return type(obj).__name__ == 'Mesh'


def _unwrap_series(val):
    """Accept a scalar, numeric list, or Ladybug HourlyContinuousCollection."""
    if val is None:
        return None
    if hasattr(val, 'values'):
        return [float(x) for x in val.values[:25]]
    if isinstance(val, (list, tuple)):
        clean = [float(x) for x in val if x is not None]
        return clean if clean else None
    return [float(val)]


def material(zone, model=None, thickness=None, n_layers=None, expansion_ratio=None,
             density=None, capacity=None, conductivity=None, moisture=None):
    """Create a schema-aligned HAM porous material layer (``HAMMaterialLayer``)."""
    if model is None:
        model_name = 'Hamstad5Brick'
    elif isinstance(model, (int, float)) and int(model) == model:
        idx = int(model)
        if not 0 <= idx < len(_PRESET_INDEX):
            raise ValueError(
                'Material preset index must be between 0 and {}.'.format(len(_PRESET_INDEX) - 1)
            )
        model_name = _PRESET_INDEX[idx]
    else:
        model_name = valid_identifier(str(model).strip())

    defaults = MATERIAL_PRESETS.get(model_name, (1600.0, 1000.0, 0.682, 0.0))
    data = {
        'type': 'HAMMaterialLayer',
        'zone': valid_identifier(zone),
        'model': model_name,
        'thickness': positive(0.1 if thickness is None else thickness, 'thickness'),
        'n_layers': int(positive(6 if n_layers is None else n_layers, 'n_layers')),
        'expansion_ratio': positive(1.2 if expansion_ratio is None else expansion_ratio, 'expansion_ratio'),
        'density': positive(defaults[0] if density is None else density, 'density'),
        'capacity': positive(defaults[1] if capacity is None else capacity, 'capacity'),
        'conductivity': positive(defaults[2] if conductivity is None else conductivity, 'conductivity'),
        'moisture': float_in_range(defaults[3] if moisture is None else moisture, 0.0),
    }
    summary = 'HAMMaterial [{} | {} | {} m]'.format(data['zone'], data['model'], data['thickness'])
    return HAMMaterial(data, summary)


def _temp_c_or_k(val, default_k):
    if val is None:
        return float(default_k)
    v = float(val)
    return v + 273.15 if v < 150.0 else v


def construction(
    identifier,
    materials,
    init_temp=None,
    init_pc=None,
    albedo=None,
    emissivity=None,
    indoor_temp=None,
):
    """Create a schema-aligned geometry-free HAM construction (``HAMConstruction``)."""
    cid = valid_identifier(identifier)
    raw_mats = materials if isinstance(materials, (list, tuple)) else [materials]
    layers = [_unwrap_data(m) for m in raw_mats if m is not None]
    if not layers or len(layers) > 2:
        raise ValueError(
            'HAMConstruction "{}" requires 1 or 2 BF HAM Material layers.'.format(cid)
        )
    data = {
        'type': 'HAMConstruction',
        'identifier': cid,
        'materials': layers,
        'init_temp_k': _temp_c_or_k(init_temp, 300.0),
        'init_pc': -1e7 if init_pc is None else float(init_pc),
        'init_ws': 2.5,
        'albedo': float_in_range(0.3 if albedo is None else albedo, 0.0, 1.0),
        'emissivity': float_in_range(0.9 if emissivity is None else emissivity, 0.0, 1.0),
        'indoor_temp_k': _temp_c_or_k(indoor_temp, 293.15),
    }
    summary = 'HAMConstruction [{} | {} layer(s) | alb={}]'.format(
        cid, len(layers), data['albedo']
    )
    return HAMConstruction(data, summary)


_HAM_SET_PRESET_INDEX = (
    'UrbanDistrict',
    'StreetCanyon',
    'GrassCanyon',
    'InsulatedConcrete',
    'TimberDistrict',
)


def _preset_ham_set_dict(preset_key):
    """Return canonical HAMSet payload matching butterfly_umcf.properties.HAM_SET_PRESETS."""
    if preset_key == 'StreetCanyon':
        wall_c = construction(
            'canyon_brick_wall',
            [material('brick', 'Hamstad5Brick', 0.09, 10, 1.2)],
            albedo=0.4, emissivity=0.9, indoor_temp=20.0,
        ).to_dict()
        gnd_c = construction(
            'canyon_brick_soil',
            [
                material('brick', 'Hamstad5Brick', 0.10, 10, 1.2),
                material('soil', 'Soil', 1.90, 12, 1.2),
            ],
            albedo=0.4, emissivity=0.9, indoor_temp=20.0,
        ).to_dict()
        ti = 293.15
    elif preset_key == 'GrassCanyon':
        wall_c = construction(
            'canyon_brick_wall',
            [material('brick', 'Hamstad5Brick', 0.09, 10, 1.2)],
            albedo=0.4, emissivity=0.9, indoor_temp=20.0,
        ).to_dict()
        gnd_c = construction(
            'grass_soil_ground',
            [material('soil', 'Soil', 2.0, 16, 1.2)],
            albedo=0.15, emissivity=0.9, indoor_temp=20.0,
        ).to_dict()
        ti = 293.15
    elif preset_key == 'InsulatedConcrete':
        wall_c = construction(
            'concrete_insul_wall',
            [
                material('wall_layer1', 'Concrete', 0.15, 8, 1.2),
                material('wall_layer2', 'Hamstad5Insulation', 0.10, 4, 1.0),
            ],
            albedo=0.35, emissivity=0.9, indoor_temp=22.0,
        ).to_dict()
        gnd_c = construction(
            'asphalt_soil_ground',
            [
                material('ground_layer1', 'Asphalt', 0.10, 6, 1.2),
                material('ground_layer2', 'Soil', 1.90, 14, 1.2),
            ],
            albedo=0.15, emissivity=0.92, indoor_temp=20.0,
        ).to_dict()
        ti = 295.15
    elif preset_key == 'TimberDistrict':
        wall_c = construction(
            'timber_insul_wall',
            [
                material('wall_layer1', 'Wood', 0.12, 8, 1.2),
                material('wall_layer2', 'Hamstad5Insulation', 0.08, 4, 1.0),
            ],
            albedo=0.35, emissivity=0.9, indoor_temp=22.0,
        ).to_dict()
        gnd_c = construction(
            'concrete_soil_ground',
            [
                material('ground_layer1', 'HamstadConcrete', 0.10, 6, 1.2),
                material('ground_layer2', 'Soil', 1.90, 14, 1.2),
            ],
            albedo=0.3, emissivity=0.9, indoor_temp=20.0,
        ).to_dict()
        ti = 295.15
    else:
        # UrbanDistrict (default)
        wall_c = construction(
            'brick_insul_wall',
            [
                material('wall_layer1', 'Hamstad5Brick', 0.10, 10, 1.2),
                material('wall_layer2', 'Hamstad5Insulation', 0.08, 4, 1.0),
            ],
            albedo=0.3, emissivity=0.9, indoor_temp=22.0,
        ).to_dict()
        gnd_c = construction(
            'concrete_soil_ground',
            [
                material('ground_layer1', 'HamstadConcrete', 0.10, 6, 1.2),
                material('ground_layer2', 'Soil', 1.90, 14, 1.2),
            ],
            albedo=0.3, emissivity=0.9, indoor_temp=20.0,
        ).to_dict()
        ti = 295.15

    return {
        'type': 'HAMSet',
        'identifier': preset_key,
        'wall_construction': wall_c,
        'roof_construction': None,
        'ground_construction': gnd_c,
        'indoor_temp_k': ti,
    }


def _resolve_ham_set_preset(preset):
    if preset is None or (is_text(preset) and not str(preset).strip()):
        return 'UrbanDistrict'
    if isinstance(preset, (int, float)) and int(preset) == preset:
        idx = int(preset)
        if not 0 <= idx < len(_HAM_SET_PRESET_INDEX):
            raise ValueError(
                'HAMSet preset index must be between 0 and {}.'.format(
                    len(_HAM_SET_PRESET_INDEX) - 1
                )
            )
        return _HAM_SET_PRESET_INDEX[idx]
    raw = str(preset).strip()
    if raw.isdigit():
        idx = int(raw)
        if 0 <= idx < len(_HAM_SET_PRESET_INDEX):
            return _HAM_SET_PRESET_INDEX[idx]
    lookup = dict((k.lower(), k) for k in _HAM_SET_PRESET_INDEX)
    key = lookup.get(raw.lower())
    if key is None:
        raise ValueError(
            'Unknown HAMSet preset {!r}. Choose from: {}'.format(
                preset, ', '.join(_HAM_SET_PRESET_INDEX)
            )
        )
    return key


def _override_cons_layers(base_cons, raw_mats, fallback_id, init_temp, init_pc, albedo, emissivity, indoor_temp):
    clean = [m for m in (raw_mats if isinstance(raw_mats, (list, tuple)) else [raw_mats]) if m is not None]
    if clean:
        if len(clean) == 1 and (
            isinstance(clean[0], HAMConstruction)
            or (isinstance(clean[0], dict) and clean[0].get('type') == 'HAMConstruction')
        ):
            out = dict(_unwrap_data(clean[0]))
        else:
            out = construction(
                fallback_id, clean,
                init_temp=init_temp, init_pc=init_pc,
                albedo=albedo, emissivity=emissivity, indoor_temp=indoor_temp,
            ).to_dict()
    elif base_cons is not None:
        out = dict(base_cons)
    else:
        return None

    if init_temp is not None:
        out['init_temp_k'] = _temp_c_or_k(init_temp, out.get('init_temp_k', 300.0))
    if init_pc is not None:
        out['init_pc'] = float(init_pc)
    if albedo is not None:
        out['albedo'] = float_in_range(albedo, 0.0, 1.0)
    if emissivity is not None:
        out['emissivity'] = float_in_range(emissivity, 0.0, 1.0)
    if indoor_temp is not None:
        out['indoor_temp_k'] = _temp_c_or_k(indoor_temp, out.get('indoor_temp_k', 293.15))
    return out


def ham_set(
    preset=None,
    wall_mats=None,
    roof_mats=None,
    ground_mats=None,
    wall_albedo=None,
    ground_albedo=None,
    emissivity=None,
    init_temp=None,
    indoor_temp=None,
    name=None,
):
    """Create a schema-aligned ``HAMSet`` from a preset and optional layer/property overrides."""
    preset_key = _resolve_ham_set_preset(preset)
    base = _preset_ham_set_dict(preset_key)
    ident = valid_identifier(name) if (name is not None and str(name).strip()) else preset_key

    wall_c = _override_cons_layers(
        base['wall_construction'], wall_mats, '{}_wall'.format(ident),
        init_temp, None, wall_albedo, emissivity, indoor_temp,
    )
    roof_c = _override_cons_layers(
        base['roof_construction'], roof_mats, '{}_roof'.format(ident),
        init_temp, None, wall_albedo, emissivity, indoor_temp,
    )
    gnd_c = _override_cons_layers(
        base['ground_construction'], ground_mats, '{}_ground'.format(ident),
        init_temp, None, ground_albedo, emissivity, None,
    )
    ti_k = (
        _temp_c_or_k(indoor_temp, base['indoor_temp_k'])
        if indoor_temp is not None
        else base['indoor_temp_k']
    )

    data = {
        'type': 'HAMSet',
        'identifier': ident,
        'wall_construction': wall_c,
        'roof_construction': roof_c,
        'ground_construction': gnd_c,
        'indoor_temp_k': ti_k,
    }
    w_layers = len(wall_c['materials']) if wall_c else 0
    g_layers = len(gnd_c['materials']) if gnd_c else 0
    summary = 'HAMSet [{} | wall={}L | ground={}L | Tin={:.1f}C]'.format(
        ident, w_layers, g_layers, (ti_k - 273.15) if ti_k else 20.0
    )
    return HAMSet(data, summary)


def region(name, geo, materials, init_temp=None, init_pc=None,
           albedo=None, emissivity=None, indoor_temp=None):
    """Create a pure porous solid HAM region (``HAMRegionConfig``).

    Grass cover and tree canopy vegetation are intentionally excluded here and
    configured via ``BF UMCF Surface Props`` and ``BF UMCF Vegetation`` so UMCF
    and HAM cooperate cleanly on the same Butterfly Model.
    """
    rname = valid_identifier(name)
    raw_mats = materials if isinstance(materials, (list, tuple)) else [materials]
    layers = [_unwrap_data(m) for m in raw_mats if m is not None]
    if not layers:
        raise ValueError('Solid HAM region "{}" requires at least one BF HAM Material.'.format(rname))

    bbox = _extract_bbox(geo) if geo is not None else None
    mesh_dict = None
    if geo is not None and _is_mesh_geometry(geo):
        m3d = to_lbt_mesh3d(geo)
        if m3d is not None:
            mesh_dict = m3d.to_dict()

    t_c = 26.85 if init_temp is None else float(init_temp)
    t_k = t_c + 273.15 if t_c < 150.0 else t_c
    ti_c = 20.0 if indoor_temp is None else float(indoor_temp)
    ti_k = ti_c + 273.15 if ti_c < 150.0 else ti_c

    data = {
        'type': 'HAMRegionConfig',
        'name': rname,
        'materials': layers,
        'bbox': bbox,
        'mesh': mesh_dict,
        'init_temp_k': t_k,
        'init_pc': -1e7 if init_pc is None else float(init_pc),
        'init_ws': 2.5,
        'albedo': float_in_range(0.3 if albedo is None else albedo, 0.0, 1.0),
        'emissivity': float_in_range(0.9 if emissivity is None else emissivity, 0.0, 1.0),
        'indoor_temp_k': ti_k,
    }
    summary = 'HAMRegion [{} | {} layers]'.format(rname, len(layers))
    return HAMRegion(data, summary)


def weather(epw_file=None, wind_speed=None, wind_dir=None, temp_offset=None,
            start_day=None, air_temp=None, rel_humid=None, direct_rad=None, diffuse_rad=None):
    """Create a schema-aligned UMCF hourly meteorological forcing specification (``UMCFWeatherConfig``)."""
    month, day = 7, 21
    if start_day is not None and is_text(start_day):
        parts = str(start_day).strip().replace('-', '/').split('/')
        if len(parts) == 2:
            month, day = int(parts[0]), int(parts[1])
    data = {
        'type': 'UMCFWeatherConfig',
        'epw_file': str(epw_file) if epw_file else None,
        'start_month': month,
        'start_day': day,
        'wind_speed': positive(5.0 if wind_speed is None else wind_speed, 'wind_speed'),
        'wind_dir': float(270.0 if wind_dir is None else wind_dir) % 360.0,
        'temp_offset': float(0.0 if temp_offset is None else temp_offset),
        'air_temp': _unwrap_series(air_temp),
        'rel_humid': _unwrap_series(rel_humid),
        'direct_rad': _unwrap_series(direct_rad),
        'diffuse_rad': _unwrap_series(diffuse_rad),
    }
    summary = 'UMCFWeather [Uref={} m/s @ {} deg]'.format(data['wind_speed'], data['wind_dir'])
    return UMCFWeather(data, summary)


__all__ = [
    'MATERIAL_PRESETS',
    'HAMMaterial',
    'HAMConstruction',
    'HAMSet',
    'HAMRegion',
    'UMCFWeather',
    'HAMWeather',
    'positive',
    'to_lbt_geometry',
    'to_lbt_mesh3d',
    'material',
    'construction',
    'ham_set',
    'region',
    'weather',
]
