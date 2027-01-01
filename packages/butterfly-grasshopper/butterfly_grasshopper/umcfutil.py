# coding: utf-8
"""IronPython 2.7 & CPython 3 parity helpers for UMCF extension properties.

Inside Rhino 8 GhPython (IronPython 2.7), ``butterfly-umcf`` (CPython 3.12+) is
not loaded on ``sys.path``, so Grasshopper components serialize UMCF metadata into
``properties._raw_extensions['umcf']`` for hand-off via ``.bfjson`` to the CPython 3
CLI bridge.

This module centralizes EVERY UMCF extension mutation across Model, BoundarySurface
(Face), and Zone so both the CPython 3 ``properties.umcf`` path and the IronPython
``properties._raw_extensions['umcf']`` fallback emit strictly valid
``butterfly_schema.umcf`` dictionaries with zero silent data loss.
"""
from __future__ import absolute_import, print_function

from butterfly.model import Model
from butterfly.room import Room
from butterfly.surface import BoundarySurface
from butterfly.typing import clean_identifier, float_in_range, is_text
from butterfly.zone import Zone

VALID_SURFACE_LAND_COVERS = (
    'building', 'pavement', 'soil', 'grass', 'water', 'vegetation',
)


def patch_identifiers(items):
    """Resolve a GH list of Faces, Rooms or explicit OpenFOAM patch names."""
    if items is None:
        return ()
    if is_text(items) or isinstance(items, (Room, BoundarySurface)):
        items = [items]
    names = []
    for item in items:
        if isinstance(item, Room):
            names.extend(face.identifier for face in item.boundary_surfaces)
        elif isinstance(item, BoundarySurface):
            names.append(item.identifier)
        elif item is not None and str(item).strip():
            names.append(str(item).strip())
    if len(names) != len(set(names)):
        raise ValueError('Duplicate patch in a UMCF feature: {}'.format(', '.join(names)))
    return tuple(names)


class UMCFFeature(object):
    """A reusable assignment, independent of a Model and of the CPython extension."""

    __slots__ = ('kind', 'patches', 'name', 'options')

    def __init__(self, kind, patches, name=None, **options):
        kind = str(kind).strip().lower()
        self.kind = 'solar_load' if kind == 'solar' else kind
        if self.kind not in VALID_SURFACE_LAND_COVERS + ('solar_load', 'canopy'):
            raise ValueError('Unsupported UMCF surface type: {}'.format(kind))
        self.patches = patch_identifiers(patches)
        if not self.patches:
            raise ValueError('Provide a patch name, Face or Room for the UMCF feature.')
        self.name = clean_identifier(name) if name else None
        flux = options.get('solar_flux')
        if isinstance(flux, (list, tuple)):
            flux = tuple(float_in_range(v, input_name='solar_flux') for v in flux)
            if flux and len(flux) not in (1, len(self.patches)):
                raise ValueError('Provide one solar flux or one per patch.')
            options['solar_flux'] = flux or None
        self.options = options

    def __repr__(self):
        return 'UMCF {}: {} ({})'.format(
            self.kind, self.name or 'auto', ', '.join(self.patches))

    def ToString(self):
        return self.__repr__()


_FEATURE_TABLES = {
    'water': ('water_surface', 'surfaces'),
    'grass': ('grass', 'features'),
    'soil': ('soil_material', 'features'),
    'solar_load': ('solar_load', 'loads'),
    'canopy': ('vegetation', 'features'),
}


def _assignment_group(kind):
    return kind if kind in ('solar_load', 'canopy') else 'land_cover'


def with_umcf_features(source, features, extra_targets=None):
    """Preflight all assignments, then apply on a single private Model copy.

    Ground cover, a canopy and solar forcing can coexist on the same patch.
    Repeated assignments within a group are ambiguous and must be resolved
    before writing the OpenFOAM dictionaries.
    """
    if isinstance(features, UMCFFeature):
        features = [features]
    if not features:
        return source.duplicate()
    existing = source.properties.to_dict(include=('umcf',)).get('umcf', {})
    names, owners, plan = {}, {}, []
    for kind, (section, table) in _FEATURE_TABLES.items():
        entries = (existing.get(section) or {}).get(table) or {}
        names[kind] = set(entries)
        for key, entry in entries.items():
            for patch in entry.get('patches', ()):
                owners[(_assignment_group(kind), patch)] = key
    kc = (existing.get('vegetation') or {}).get('kc') if names['canopy'] else None
    targets = set(s.identifier for s in source.surfaces)
    targets.update(z.identifier for z in source.zones)
    if extra_targets:
        for t in extra_targets:
            if t:
                targets.add(str(t))
                targets.add('air_to_{}'.format(t))
    for feature in features:
        if not isinstance(feature, UMCFFeature):
            raise TypeError('features_ expects feature outputs from BF UMCF Surface Props '
                            'or BF UMCF Vegetation. Got {}.'.format(type(feature)))
        kind = feature.kind
        used = names.setdefault(kind, set())
        name = feature.name
        if not name:
            base = 'trees' if kind == 'canopy' else kind + '_feature'
            name, number = base, 1
            while name in used:
                number += 1
                name = '{}_{}'.format(base, number)
        if name in used:
            raise ValueError('Duplicate UMCF {} name "{}". Use a different _name_.'.format(
                kind, name))
        used.add(name)
        groups = [_assignment_group(kind)]
        if kind == 'canopy':
            if kc is not None and kc != feature.options['kc']:
                raise ValueError('UMCF uses one extinction coefficient _kc_ for all canopies.')
            kc = feature.options['kc']
            if (feature.options.get('solar_flux') or 0) > 0:
                solar_key = name + '_solar'
                if solar_key in names['solar_load']:
                    raise ValueError('Duplicate canopy solar load: {}'.format(solar_key))
                names['solar_load'].add(solar_key)
                groups.append('solar_load')
        for patch in feature.patches:
            # CHT interfaces and canopy cellZones can be created later by meshing.
            if kind != 'canopy' and patch not in targets and '_to_' not in patch:
                raise ValueError('UMCF {}: patch "{}" is not part of this model.'.format(
                    name, patch))
            for group in groups:
                key = (group, patch)
                if key in owners:
                    raise ValueError('Conflicting {} assignments "{}" and "{}" on "{}".'.format(
                        group, owners[key], name, patch))
                owners[key] = name
        plan.append((feature, name))

    model = source.duplicate()
    for feature, name in plan:
        opts = dict(feature.options)
        if feature.kind == 'canopy':
            zone = opts.get('veg_zone')
            if zone is not None:
                zone = zone.duplicate()
                zone.identifier = name
                opts['veg_zone'] = zone
            apply_umcf_vegetation(model, name, feature.patches, **opts)
            if zone is not None:
                model.add_zone(zone)
        else:
            apply_umcf_surface_feature(model, feature.patches, feature.kind, name, **opts)
    return model


def _ensure_raw_model_umcf(model):
    raw = dict(model.properties._raw_extensions.get('umcf') or {})
    raw.setdefault('type', 'UMCFModelProperties')
    raw.setdefault('solver_module', 'urbanMicroclimate')
    return raw


def _ensure_raw_surface_umcf(surf):
    raw = dict(surf.properties._raw_extensions.get('umcf') or {})
    raw.setdefault('type', 'UMCFSurfaceProperties')
    raw.setdefault('land_cover', 'building')
    bc = getattr(surf, 'boundary_condition', None)
    if 'albedo' not in raw:
        if hasattr(bc, 'solar_absorptance'):
            raw['albedo'] = 1.0 - float(bc.solar_absorptance)
        else:
            raw['albedo'] = 0.3
    if 'emissivity' not in raw:
        raw['emissivity'] = float(getattr(bc, 'emissivity', 0.9))
    return raw


def _ensure_raw_zone_umcf(zone):
    raw = dict(zone.properties._raw_extensions.get('umcf') or {})
    raw.setdefault('type', 'UMCFZoneProperties')
    raw.setdefault('zone_kind', 'vegetation')
    raw.setdefault('drag_coefficient', 0.2)
    return raw


def set_umcf_model_properties(
    model,
    multi_region=False,
    initial_humidity_ratio=0.008,
    epw_file=None,
    solver_module=None,
    humidity_reference_patch=None,
):
    """Set model-level UMCF solver properties in both CPython 3 and IronPython 2.7."""
    if humidity_reference_patch is not None:
        from butterfly.typing import valid_identifier
        humidity_reference_patch = valid_identifier(
            str(humidity_reference_patch).strip(), 'humidity_reference_patch')
    if hasattr(model.properties, 'umcf'):
        umcf_props = model.properties.umcf
        umcf_props.multi_region = bool(multi_region)
        umcf_props.initial_humidity_ratio = float(initial_humidity_ratio)
        if humidity_reference_patch is not None:
            umcf_props.humidity_reference_patch = humidity_reference_patch
        if solver_module:
            umcf_props.solver_module = str(solver_module)
        if epw_file:
            umcf_props.epw_file = str(epw_file)
    else:
        raw = _ensure_raw_model_umcf(model)
        raw['multi_region'] = bool(multi_region)
        raw['initial_humidity_ratio'] = float(initial_humidity_ratio)
        if humidity_reference_patch is not None:
            raw['humidity_reference_patch'] = humidity_reference_patch
        if solver_module:
            raw['solver_module'] = str(solver_module)
        if epw_file:
            raw['epw_file'] = str(epw_file)
        model.properties._raw_extensions['umcf'] = raw


def set_umcf_weather(model, weather_obj):
    """Attach ``UMCFWeatherConfig`` onto ``model.properties.umcf.weather``."""
    if weather_obj is None:
        return
    wx_payload = weather_obj.to_dict() if hasattr(weather_obj, 'to_dict') else dict(weather_obj)
    wx_payload['type'] = 'UMCFWeatherConfig'
    if hasattr(model.properties, 'umcf'):
        from butterfly_umcf.properties import UMCFWeatherConfig
        model.properties.umcf.weather = UMCFWeatherConfig.from_dict(wx_payload)
        if wx_payload.get('epw_file') and not model.properties.umcf.epw_file:
            model.properties.umcf.epw_file = wx_payload['epw_file']
    else:
        raw = _ensure_raw_model_umcf(model)
        raw['weather'] = wx_payload
        if wx_payload.get('epw_file') and not raw.get('epw_file'):
            raw['epw_file'] = wx_payload['epw_file']
        model.properties._raw_extensions['umcf'] = raw


def set_umcf_ham_coupling(
    model,
    ham_regions=(),
    hours=1,
    iterations=120,
    max_solid_step=30.0,
    damping=None,
    mesh_mode='auto',
    fine_grid=False,
    roughness_z0=None,
    pressure_outlets=False,
):
    """Attach ``HAMCouplingSettings`` (solid HAM regions + bfUrbanHAM controls) to a Model."""
    reg_dicts = []
    seen = set()
    for reg in (ham_regions or ()):
        if reg is None:
            continue
        rd = reg.to_dict() if hasattr(reg, 'to_dict') else dict(reg)
        rd['type'] = 'HAMRegionConfig'
        rname = rd.get('name')
        if rname in seen:
            raise ValueError('Duplicate HAM solid region name: {}'.format(rname))
        seen.add(rname)
        reg_dicts.append(rd)

    ham_payload = {
        'type': 'HAMCouplingSettings',
        'hours': int(hours),
        'iterations': int(iterations),
        'max_solid_step': float(max_solid_step),
        'damping': None if damping is None else float(damping),
        'mesh_mode': str(mesh_mode or 'auto'),
        'fine_grid': bool(fine_grid),
        'roughness_z0': None if roughness_z0 is None else float(roughness_z0),
        'regions': reg_dicts,
    }
    if pressure_outlets:
        ham_payload['pressure_outlets'] = True
    if hasattr(model.properties, 'umcf'):
        from butterfly_umcf.properties import HAMCouplingSettings
        model.properties.umcf.ham = HAMCouplingSettings.from_dict(ham_payload)
        model.properties.umcf.solver_module = 'bfUrbanHAM'
    else:
        raw = _ensure_raw_model_umcf(model)
        raw['ham'] = ham_payload
        raw['solver_module'] = 'bfUrbanHAM'
        model.properties._raw_extensions['umcf'] = raw


def set_umcf_ham_set(model, ham_set_obj):
    """Attach ``HAMSet`` onto ``model.properties.umcf.ham_set``."""
    if ham_set_obj is None:
        return
    hs_payload = ham_set_obj.to_dict() if hasattr(ham_set_obj, 'to_dict') else dict(ham_set_obj)
    hs_payload['type'] = 'HAMSet'
    if hasattr(model.properties, 'umcf'):
        from butterfly_umcf.properties import HAMSet
        model.properties.umcf.ham_set = HAMSet.from_dict(hs_payload)
        model.properties.umcf.multi_region = True
    else:
        raw = _ensure_raw_model_umcf(model)
        raw['ham_set'] = hs_payload
        raw['multi_region'] = True
        model.properties._raw_extensions['umcf'] = raw


def _resolve_ham_cons_dict_from_set(hs_payload, surface_type, indoor_temp_k=None):
    st = str(surface_type or 'Wall').strip().lower()
    if st in ('ground', 'terrain'):
        cons = hs_payload.get('ground_construction')
    elif st in ('roof', 'roofceiling'):
        cons = hs_payload.get('roof_construction') or hs_payload.get('wall_construction')
    else:
        cons = hs_payload.get('wall_construction')
    if not cons:
        return None
    out = dict(cons)
    eff_ti = indoor_temp_k if indoor_temp_k is not None else hs_payload.get('indoor_temp_k')
    if eff_ti is not None:
        out['indoor_temp_k'] = float(eff_ti)
    return out


def apply_ham_to_objects(objs, ham_obj, indoor_temp_c=None):
    """Apply a ``HAMSet`` or ``HAMConstruction`` onto duplicate Butterfly Rooms, Faces, or Models.

    Follows Ladybug Tools immutability conventions: never mutates upstream Grasshopper
    objects in place; returns a list of updated duplicate objects.
    """
    if ham_obj is None:
        raise ValueError('ham_obj must be a HAMSet or HAMConstruction.')
    payload = ham_obj.to_dict() if hasattr(ham_obj, 'to_dict') else dict(ham_obj)
    ptype = payload.get('type')
    if ptype not in ('HAMSet', 'HAMConstruction'):
        raise TypeError('Expected HAMSet or HAMConstruction, got {!r}.'.format(ptype))

    ti_k = None
    if indoor_temp_c is not None:
        ti_v = float(indoor_temp_c)
        ti_k = ti_v + 273.15 if ti_v < 150.0 else ti_v

    items = objs if isinstance(objs, (list, tuple)) else [objs]
    updated = []
    for item in items:
        if item is None:
            continue
        if isinstance(item, Model):
            dup = item.duplicate()
            if ptype == 'HAMSet':
                set_umcf_ham_set(dup, payload)
            else:
                # Wrap standalone HAMConstruction into a HAMSet for Model-level application
                hs = {
                    'type': 'HAMSet',
                    'identifier': payload.get('identifier', 'CustomHAMSet'),
                    'wall_construction': payload,
                    'roof_construction': None,
                    'ground_construction': None,
                    'indoor_temp_k': ti_k if ti_k is not None else payload.get('indoor_temp_k'),
                }
                set_umcf_ham_set(dup, hs)
            updated.append(dup)
        elif isinstance(item, Zone):
            dup = item.duplicate()
            if ptype == 'HAMSet':
                hs_dict = dict(payload)
                if ti_k is not None:
                    hs_dict['indoor_temp_k'] = ti_k
            else:
                hs_dict = {
                    'type': 'HAMSet',
                    'identifier': payload.get('identifier', 'CustomHAMSet'),
                    'wall_construction': payload,
                    'roof_construction': None,
                    'ground_construction': None,
                    'indoor_temp_k': ti_k if ti_k is not None else payload.get('indoor_temp_k'),
                }
            eff_ti = ti_k if ti_k is not None else hs_dict.get('indoor_temp_k')
            if hasattr(dup.properties, 'umcf'):
                from butterfly_umcf.properties import HAMSet
                dup.properties.umcf.zone_kind = 'solid'
                dup.properties.umcf.ham_set = HAMSet.from_dict(hs_dict)
                if eff_ti is not None:
                    dup.properties.umcf.indoor_temp_k = float(eff_ti)
            else:
                z_raw = _ensure_raw_zone_umcf(dup)
                z_raw['zone_kind'] = 'solid'
                z_raw['ham_set'] = hs_dict
                if eff_ti is not None:
                    z_raw['indoor_temp_k'] = float(eff_ti)
                dup.properties._raw_extensions['umcf'] = z_raw
            updated.append(dup)
        elif isinstance(item, BoundarySurface):
            dup = item.duplicate()
            if ptype == 'HAMConstruction':
                cons_dict = dict(payload)
                if ti_k is not None:
                    cons_dict['indoor_temp_k'] = float(ti_k)
            else:
                cons_dict = _resolve_ham_cons_dict_from_set(
                    payload, getattr(dup, 'surface_type', 'Wall'), indoor_temp_k=ti_k
                )
            if cons_dict is not None:
                if hasattr(dup.properties, 'umcf'):
                    from butterfly_umcf.properties import HAMConstruction
                    dup.properties.umcf.ham_construction = HAMConstruction.from_dict(cons_dict)
                    dup.properties.umcf.albedo = float(cons_dict.get('albedo', 0.3))
                    dup.properties.umcf.emissivity = float(cons_dict.get('emissivity', 0.9))
                else:
                    s_raw = _ensure_raw_surface_umcf(dup)
                    s_raw['ham_construction'] = cons_dict
                    s_raw['albedo'] = float(cons_dict.get('albedo', 0.3))
                    s_raw['emissivity'] = float(cons_dict.get('emissivity', 0.9))
                    dup.properties._raw_extensions['umcf'] = s_raw
            updated.append(dup)
        else:
            raise TypeError(
                'BF HAM Set objs_ expects Butterfly Room, Face, or Model objects. Got {}.'.format(
                    type(item).__name__
                )
            )
    return updated


def is_coupled_ham_model_gh(model):
    """Return True if ``model`` is configured for coupled OF13 ``bfUrbanHAM`` execution."""
    if model is None:
        return False
    ss = getattr(model, 'solver_settings', None)
    if ss is not None and getattr(ss, 'solver', None) == 'bfUrbanHAM':
        return True
    props = getattr(model, 'properties', None)
    if props is not None:
        if hasattr(props, 'umcf'):
            umcf = props.umcf
            if getattr(umcf, 'solver_module', None) == 'bfUrbanHAM':
                return True
            if getattr(umcf, 'ham_set', None) is not None:
                return True
            ham = getattr(umcf, 'ham', None)
            if ham is not None and getattr(ham, 'regions', None):
                return True
        raw = getattr(props, '_raw_extensions', {}).get('umcf')
        if isinstance(raw, dict):
            if raw.get('solver_module') == 'bfUrbanHAM':
                return True
            if raw.get('ham_set'):
                return True
            raw_ham = raw.get('ham')
            if isinstance(raw_ham, dict) and raw_ham.get('regions'):
                return True
    for z in getattr(model, 'zones', ()) or ():
        zp = getattr(z, 'properties', None)
        if zp is None:
            continue
        if hasattr(zp, 'umcf') and getattr(zp.umcf, 'ham_set', None) is not None:
            return True
        zraw = getattr(zp, '_raw_extensions', {}).get('umcf')
        if isinstance(zraw, dict) and zraw.get('ham_set'):
            return True
    for s in getattr(model, 'surfaces', ()) or ():
        sp = getattr(s, 'properties', None)
        if sp is None:
            continue
        if hasattr(sp, 'umcf') and getattr(sp.umcf, 'ham_construction', None) is not None:
            return True
        sraw = getattr(sp, '_raw_extensions', {}).get('umcf')
        if isinstance(sraw, dict) and sraw.get('ham_construction'):
            return True
    return False


def set_umcf_wind_rose(model, wind_rose_dict):
    """Attach ``WindRoseSettings`` onto ``model.properties.umcf.wind_rose``.

    Fixes the IronPython fallback bug where wind_rose was dropped into ``user_data``
    instead of ``model.properties._raw_extensions['umcf']['wind_rose']``.
    """
    wr_payload = dict(wind_rose_dict)
    wr_payload['type'] = 'WindRoseSettings'
    if hasattr(model.properties, 'umcf'):
        from butterfly_umcf.properties import WindRoseSettings
        model.properties.umcf.wind_rose = WindRoseSettings.from_dict(wr_payload)
    else:
        raw = _ensure_raw_model_umcf(model)
        raw['wind_rose'] = wr_payload
        model.properties._raw_extensions['umcf'] = raw


def apply_umcf_surface_feature(
    model,
    patch_names,
    land_cover,
    feat_name,
    temp_k=293.15,
    depth=None,
    humidity_ratio=0.014,
    grass_height=0.1,
    lai=2.0,
    moisture=None,
    soil_type='loam',
    solar_flux=None,
    ham_model=None,
):
    """Apply UMCF land-cover feature (water/grass/soil/solar_load/HAM) to Model & Faces."""
    patches = [str(p) for p in patch_names]
    patch_set = set(patches)
    lc = str(land_cover).strip().lower()
    surf_cover = lc if lc in VALID_SURFACE_LAND_COVERS else 'building'

    if solar_flux is None:
        flux_vals = [400.0]
    elif isinstance(solar_flux, (list, tuple)):
        flux_vals = [float(v) for v in solar_flux if v is not None] or [400.0]
    else:
        flux_vals = [float(solar_flux)]

    by_patch = dict(zip(patches, flux_vals)) if len(flux_vals) == len(patches) else {}
    if hasattr(model.properties, 'umcf'):
        from butterfly_umcf.properties import (
            GrassFeature,
            HAMMaterialProperties,
            SoilMaterialFeature,
            SolarLoadEntry,
            WaterSurfaceFeature,
        )
        umcf_m = model.properties.umcf
        if lc == 'water':
            umcf_m.water_surface.water_surface_model = 'fixedTemperature'
            umcf_m.water_surface.surfaces[feat_name] = WaterSurfaceFeature(
                patches=patches,
                temperature=float(temp_k),
                depth=float(depth) if depth is not None else 1.0,
                humidity_ratio=float(humidity_ratio),
            )
        elif lc == 'grass':
            umcf_m.grass.grass_model = 'simpleGrass'
            umcf_m.grass.features[feat_name] = GrassFeature(
                patches=patches,
                height=float(grass_height),
                leaf_area_index=float(lai),
                soil_moisture=float(moisture) if moisture is not None else 0.5,
            )
        elif lc == 'soil':
            umcf_m.soil_material.soil_material_model = 'metadata'
            umcf_m.soil_material.features[feat_name] = SoilMaterialFeature(
                patches=patches,
                soil_type=str(soil_type) if soil_type else 'loam',
                moisture=float(moisture) if moisture is not None else 0.3,
            )
        elif lc in ('solar_load', 'solar'):
            umcf_m.solar_load.solar_load_model = 'metadata'
            umcf_m.solar_load.loads[feat_name] = SolarLoadEntry(
                patches=patches,
                values=flux_vals,
                units='W/m2',
            )

        is_solar_load = lc in ('solar_load', 'solar')
        for surf in model.surfaces:
            if surf.identifier in patch_set and hasattr(surf.properties, 'umcf'):
                s_props = surf.properties.umcf
                if is_solar_load:
                    s_props.solar_flux_w_m2 = by_patch.get(surf.identifier, flux_vals[0])
                else:
                    s_props.land_cover = surf_cover
                if hasattr(surf.boundary_condition, 'solar_absorptance'):
                    s_props.albedo = 1.0 - float(surf.boundary_condition.solar_absorptance)
                if hasattr(surf.boundary_condition, 'emissivity'):
                    s_props.emissivity = float(surf.boundary_condition.emissivity)
                if ham_model:
                    s_props.ham_material = HAMMaterialProperties(
                        material_model=str(ham_model),
                        thickness_m=float(depth) if depth is not None else 0.3,
                    )
    else:
        raw = _ensure_raw_model_umcf(model)
        if lc == 'water':
            ws = dict(raw.get('water_surface') or {'type': 'WaterSurfaceProperties', 'surfaces': {}})
            ws['type'] = 'WaterSurfaceProperties'
            ws['water_surface_model'] = 'fixedTemperature'
            surfaces_map = dict(ws.get('surfaces') or {})
            surfaces_map[feat_name] = {
                'type': 'WaterSurfaceFeature',
                'patches': patches,
                'temperature': float(temp_k),
                'depth': float(depth) if depth is not None else 1.0,
                'humidity_ratio': float(humidity_ratio),
            }
            ws['surfaces'] = surfaces_map
            raw['water_surface'] = ws
        elif lc == 'grass':
            gr = dict(raw.get('grass') or {'type': 'GrassProperties', 'features': {}})
            gr['type'] = 'GrassProperties'
            gr['grass_model'] = 'simpleGrass'
            feats = dict(gr.get('features') or {})
            feats[feat_name] = {
                'type': 'GrassFeature',
                'patches': patches,
                'height': float(grass_height),
                'leaf_area_index': float(lai),
                'soil_moisture': float(moisture) if moisture is not None else 0.5,
            }
            gr['features'] = feats
            raw['grass'] = gr
        elif lc == 'soil':
            sm = dict(raw.get('soil_material') or {'type': 'SoilMaterialProperties', 'features': {}})
            sm['type'] = 'SoilMaterialProperties'
            sm['soil_material_model'] = 'metadata'
            feats = dict(sm.get('features') or {})
            feats[feat_name] = {
                'type': 'SoilMaterialFeature',
                'patches': patches,
                'soil_type': str(soil_type) if soil_type else 'loam',
                'moisture': float(moisture) if moisture is not None else 0.3,
            }
            sm['features'] = feats
            raw['soil_material'] = sm
        elif lc in ('solar_load', 'solar'):
            sl = dict(raw.get('solar_load') or {'type': 'SolarLoadProperties', 'loads': {}})
            sl['type'] = 'SolarLoadProperties'
            sl['solar_load_model'] = 'metadata'
            loads = dict(sl.get('loads') or {})
            loads[feat_name] = {
                'type': 'SolarLoadEntry',
                'patches': patches,
                'values': flux_vals,
                'units': 'W/m2',
            }
            sl['loads'] = loads
            raw['solar_load'] = sl

        model.properties._raw_extensions['umcf'] = raw

        is_solar_load = lc in ('solar_load', 'solar')
        for surf in model.surfaces:
            if surf.identifier in patch_set:
                s_umcf = _ensure_raw_surface_umcf(surf)
                if is_solar_load:
                    s_umcf['solar_flux_w_m2'] = by_patch.get(surf.identifier, flux_vals[0])
                else:
                    s_umcf['land_cover'] = surf_cover
                if hasattr(surf.boundary_condition, 'solar_absorptance'):
                    s_umcf['albedo'] = 1.0 - float(surf.boundary_condition.solar_absorptance)
                if hasattr(surf.boundary_condition, 'emissivity'):
                    s_umcf['emissivity'] = float(surf.boundary_condition.emissivity)
                if ham_model:
                    s_umcf['ham_material'] = {
                        'type': 'HAMMaterialProperties',
                        'material_model': str(ham_model),
                        'thickness_m': float(depth) if depth is not None else 0.3,
                    }
                surf.properties._raw_extensions['umcf'] = s_umcf


def apply_umcf_vegetation(
    model,
    feat_name,
    patches,
    height,
    lai,
    lad,
    cd,
    moisture,
    kc,
    veg_zone=None,
    solar_flux=None,
):
    """Apply UMCF vegetationProperties onto Model AND optional porous vegetation Zone.

    When ``solar_flux`` (> 0 W/m2) is supplied, also registers a matching
    ``SolarLoadEntry`` on ``solarLoadProperties`` so V1 ``vegetationSourceModel``
    energy/transpiration activates cleanly.

    Fixes the IronPython fallback bug where ``veg_zone.properties._raw_extensions['umcf']``
    was omitted when ``butterfly_umcf`` was not loaded.
    """
    patch_list = [str(p) for p in patches]
    feat_dict = {
        'type': 'VegetationFeature',
        'patches': patch_list,
        'height': float(height),
        'leaf_area_index': float(lai),
        'moisture_availability': float(moisture),
        'leaf_area_density': float(lad),
        'drag_coefficient': float(cd),
    }

    has_solar = solar_flux is not None and float(solar_flux) > 0.0
    solar_val = float(solar_flux) if has_solar else None
    solar_patches = patch_list if patch_list else [str(feat_name)]
    solar_patch_set = set(solar_patches)
    solar_load_key = '{}_solar'.format(feat_name)

    if hasattr(model.properties, 'umcf'):
        from butterfly_umcf.properties import SolarLoadEntry, VegetationFeature
        veg = model.properties.umcf.vegetation
        veg.vegetation_model = 'simplifiedVegetation'
        veg.kc = float(kc)
        veg.features[feat_name] = VegetationFeature.from_dict(feat_dict)
        if has_solar:
            sl = model.properties.umcf.solar_load
            sl.solar_load_model = 'metadata'
            sl.loads[solar_load_key] = SolarLoadEntry(
                patches=solar_patches,
                values=[solar_val],
                units='W/m2',
            )
            for surf in model.surfaces:
                if surf.identifier in solar_patch_set and hasattr(surf.properties, 'umcf'):
                    surf.properties.umcf.solar_flux_w_m2 = solar_val
    else:
        raw = _ensure_raw_model_umcf(model)
        veg_d = dict(raw.get('vegetation') or {'type': 'VegetationProperties', 'features': {}})
        veg_d['type'] = 'VegetationProperties'
        veg_d['vegetation_model'] = 'simplifiedVegetation'
        veg_d['kc'] = float(kc)
        feats = dict(veg_d.get('features') or {})
        feats[feat_name] = feat_dict
        veg_d['features'] = feats
        raw['vegetation'] = veg_d
        if has_solar:
            sl = dict(raw.get('solar_load') or {'type': 'SolarLoadProperties', 'loads': {}})
            sl['type'] = 'SolarLoadProperties'
            sl['solar_load_model'] = 'metadata'
            loads = dict(sl.get('loads') or {})
            loads[solar_load_key] = {
                'type': 'SolarLoadEntry',
                'patches': solar_patches,
                'values': [solar_val],
                'units': 'W/m2',
            }
            sl['loads'] = loads
            raw['solar_load'] = sl
        model.properties._raw_extensions['umcf'] = raw
        if has_solar:
            for surf in model.surfaces:
                if surf.identifier in solar_patch_set:
                    s_umcf = _ensure_raw_surface_umcf(surf)
                    s_umcf['solar_flux_w_m2'] = solar_val
                    surf.properties._raw_extensions['umcf'] = s_umcf

    if veg_zone is not None:
        if hasattr(veg_zone.properties, 'umcf'):
            veg_zone.properties.umcf.zone_kind = 'vegetation'
            veg_zone.properties.umcf.leaf_area_density = float(lad)
            veg_zone.properties.umcf.drag_coefficient = float(cd)
        else:
            z_raw = _ensure_raw_zone_umcf(veg_zone)
            z_raw['zone_kind'] = 'vegetation'
            z_raw['leaf_area_density'] = float(lad)
            z_raw['drag_coefficient'] = float(cd)
            veg_zone.properties._raw_extensions['umcf'] = z_raw


def apply_umcf_solar_loads(model, umcf_loads, load_name='radiance_solar'):
    """Apply Radiance shortwave solar flux onto Model solarLoadProperties AND each Face.

    Fixes the IronPython fallback bug where ``surf.properties._raw_extensions['umcf']['solar_flux_w_m2']``
    was omitted when ``butterfly_umcf`` was not loaded.
    """
    if not umcf_loads:
        return
    sorted_patches = sorted(umcf_loads.keys())
    sorted_vals = [float(umcf_loads[k]) for k in sorted_patches]

    if hasattr(model.properties, 'umcf'):
        from butterfly_umcf.properties import SolarLoadEntry
        model.properties.umcf.solar_load.solar_load_model = 'metadata'
        model.properties.umcf.solar_load.loads[load_name] = SolarLoadEntry(
            patches=sorted_patches,
            values=sorted_vals,
            units='W/m2',
        )
        for surf in model.surfaces:
            if surf.identifier in umcf_loads and hasattr(surf.properties, 'umcf'):
                surf.properties.umcf.solar_flux_w_m2 = float(umcf_loads[surf.identifier])
    else:
        raw_umcf = _ensure_raw_model_umcf(model)
        sl = dict(raw_umcf.get('solar_load') or {'type': 'SolarLoadProperties', 'loads': {}})
        sl['type'] = 'SolarLoadProperties'
        sl['solar_load_model'] = 'metadata'
        loads = dict(sl.get('loads') or {})
        loads[load_name] = {
            'type': 'SolarLoadEntry',
            'patches': sorted_patches,
            'values': sorted_vals,
            'units': 'W/m2',
        }
        sl['loads'] = loads
        raw_umcf['solar_load'] = sl
        model.properties._raw_extensions['umcf'] = raw_umcf

        for surf in model.surfaces:
            if surf.identifier in umcf_loads:
                s_umcf = _ensure_raw_surface_umcf(surf)
                s_umcf['solar_flux_w_m2'] = float(umcf_loads[surf.identifier])
                surf.properties._raw_extensions['umcf'] = s_umcf


__all__ = [
    'VALID_SURFACE_LAND_COVERS',
    'UMCFFeature',
    'patch_identifiers',
    'with_umcf_features',
    'set_umcf_model_properties',
    'set_umcf_weather',
    'set_umcf_ham_coupling',
    'set_umcf_ham_set',
    'apply_ham_to_objects',
    'is_coupled_ham_model_gh',
    'set_umcf_wind_rose',
    'apply_umcf_surface_feature',
    'apply_umcf_vegetation',
    'apply_umcf_solar_loads',
]
