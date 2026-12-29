# coding: utf-8
"""IronPython 2.7 & CPython 3 parity helpers for Carbonfly indoor CFD properties & manikins.

Inside Rhino 8 GhPython (IronPython 2.7), ``butterfly-carbonfly`` (CPython 3.12+) is
not loaded on ``sys.path``, so Grasshopper components serialize Carbonfly metadata into
``properties._raw_extensions['carbonfly']`` for hand-off via ``.bfjson`` to the CPython 3
CLI bridge, and build CAD-agnostic LOD0 manikin ``BoundarySurface`` panels directly
using ``ladybug_geometry``.

Every emitted dictionary matches ``butterfly_schema.carbonfly`` (strict Pydantic v2
``NoExtraBaseModel``) 100% with zero silent data loss.
"""
from __future__ import absolute_import, print_function

import math

from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from butterfly.boundarycondition import HumanRespirationBC, WallBC
from butterfly.surface import BoundarySurface
from butterfly.typing import clean_identifier, is_text


CARBONFLY_SIMULATION_MODES = ('steady', 'transient')
CARBONFLY_SOLVER_MODES = ('multicomponent', 'passive_scalar')
CARBONFLY_TURBULENCE_MODELS = ('RNGkEpsilon', 'kEpsilon', 'kOmegaSST', 'laminar')
CARBONFLY_SURFACE_ROLES = (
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
)
IAQ_STANDARDS = ('EN', 'LEHB', 'SS', 'HK', 'UBA', 'DOSH', 'NBR')

# Unscaled mouth opening area [m^2] by activity level (Gupta et al. 2010 / Carbonfly)
ACTIVITY_MOUTH_AREA_M2 = {
    'light': 0.00012,
    'medium': 0.00018,
    'heavy': 0.00025,
}

ACTIVITY_MET_DEFAULTS = {
    'light': 1.2,
    'medium': 2.0,
    'heavy': 3.0,
}

MOLAR_MASS_CO2 = 44.01
MOLAR_MASS_AIR = 28.9647


def bsa_du_bois(height_cm, weight_kg):
    """Compute human Body Surface Area [m^2] using the Du Bois (1916) formula."""
    h = float(height_cm)
    w = float(weight_kg)
    if h < 0.0 or w < 0.0:
        raise ValueError('height_cm and weight_kg must be >= 0.')
    if h == 0.0 or w == 0.0:
        return 0.0
    return 0.007184 * (h ** 0.725) * (w ** 0.425)


def co2_ppm_to_mass_fraction(ppm):
    """Convert CO2 concentration [ppmv] to mass fraction Y_CO2 [kg_CO2 / kg_mix]."""
    val = float(ppm)
    if val < 0.0:
        raise ValueError('CO2 ppm must be >= 0, got {}.'.format(val))
    x = val * 1.0e-6
    if x > 1.0:
        raise ValueError('CO2 ppm cannot exceed 1e6, got {}.'.format(val))
    denom = x * MOLAR_MASS_CO2 + (1.0 - x) * MOLAR_MASS_AIR
    if denom <= 0.0:
        return 0.0
    return (x * MOLAR_MASS_CO2) / denom


def co2_mass_fraction_to_ppm(y_co2):
    """Convert CO2 mass fraction Y_CO2 [kg_CO2 / kg_mix] to concentration [ppmv]."""
    y = float(y_co2)
    if y < 0.0 or y > 1.0:
        raise ValueError('CO2 mass fraction must be in [0, 1], got {}.'.format(y))
    n_co2 = y / MOLAR_MASS_CO2
    n_air = (1.0 - y) / MOLAR_MASS_AIR
    total = n_co2 + n_air
    if total <= 0.0:
        return 0.0
    return (n_co2 / total) * 1.0e6


def _ensure_raw_model_carbonfly(model):
    raw = dict(model.properties._raw_extensions.get('carbonfly') or {})
    raw['type'] = 'CarbonflyModelProperties'
    raw.setdefault('simulation_mode', 'steady')
    raw.setdefault('solver_mode', 'multicomponent')
    raw.setdefault('ambient_co2_ppm', 400.0)
    raw.setdefault('ambient_temperature_k', 295.15)
    raw.setdefault('reference_pressure_pa', 100000.0)
    raw.setdefault('mass_fraction_conversion', True)
    raw.setdefault('turbulence_model', 'RNGkEpsilon')
    raw.setdefault('prandtl_number_t', 0.85)
    raw.setdefault('schmidt_number_t', 0.7)
    raw.setdefault('use_native_mapped_bcs', True)
    raw.setdefault('end_time', 1000.0)
    raw.setdefault('delta_t', 1.0)
    raw.setdefault('write_interval', 100.0)
    raw.setdefault('max_co', 1.0)
    raw.setdefault('max_delta_t', 0.2)
    raw.setdefault('radiation', {
        'type': 'CarbonflyRadiationSettings',
        'enabled': True,
        'model': 'P1',
        'emissivity': 0.98,
        'absorptivity': 0.98,
        'solver_freq': 1,
    })
    raw.setdefault('manikins', [])
    return raw


def _ensure_raw_surface_carbonfly(surf):
    raw = dict(surf.properties._raw_extensions.get('carbonfly') or {})
    raw['type'] = 'CarbonflySurfaceProperties'
    raw.setdefault('role', 'wall')
    raw.setdefault('emissivity', 0.98)
    raw.setdefault('convective_h', None)
    raw.setdefault('ambient_temperature_k', None)
    raw.setdefault('supply_temperature_k', None)
    raw.setdefault('pair_return_patch', None)
    raw.setdefault('wind_pressure_pa', 0.0)
    raw.setdefault('breathing_freq_bpm', None)
    raw.setdefault('minute_ventilation_l_min', None)
    raw.setdefault('mouth_scaling', None)
    return raw


def _validate_choice(value, valid, label):
    text = str(value).strip()
    if text not in valid:
        raise ValueError(
            'Invalid {} {!r}. Expected one of: {}'.format(label, text, ', '.join(valid))
        )
    return text


def set_carbonfly_model_properties(
    model,
    simulation_mode='steady',
    solver_mode='multicomponent',
    ambient_co2_ppm=400.0,
    ambient_temperature_k=295.15,
    reference_pressure_pa=100000.0,
    mass_fraction_conversion=True,
    turbulence_model='RNGkEpsilon',
    radiation_enabled=True,
    radiation_emissivity=0.98,
    use_native_mapped_bcs=True,
    end_time=1000.0,
    delta_t=1.0,
    write_interval=100.0,
):
    """Set model-level Carbonfly solver properties in both CPython 3 and IronPython 2.7."""
    sim_mode = _validate_choice(simulation_mode, CARBONFLY_SIMULATION_MODES, 'simulation_mode')
    slv_mode = _validate_choice(solver_mode, CARBONFLY_SOLVER_MODES, 'solver_mode')
    turb = _validate_choice(turbulence_model, CARBONFLY_TURBULENCE_MODELS, 'turbulence_model')
    amb_co2 = float(ambient_co2_ppm)
    amb_t = float(ambient_temperature_k)
    ref_p = float(reference_pressure_pa)
    mfc = bool(mass_fraction_conversion)
    rad_on = bool(radiation_enabled)
    rad_eps = float(radiation_emissivity)
    rad_model = 'P1' if rad_on else 'none'
    native_bcs = bool(use_native_mapped_bcs)
    t_end = float(end_time)
    dt = float(delta_t)
    w_int = float(write_interval)

    if hasattr(model.properties, 'carbonfly'):
        cf = model.properties.carbonfly
        cf.simulation_mode = sim_mode
        cf.solver_mode = slv_mode
        cf.ambient_co2_ppm = amb_co2
        cf.ambient_temperature_k = amb_t
        cf.reference_pressure_pa = ref_p
        cf.mass_fraction_conversion = mfc
        cf.turbulence_model = turb
        cf.use_native_mapped_bcs = native_bcs
        cf.end_time = t_end
        cf.delta_t = dt
        cf.write_interval = w_int
        cf.radiation.enabled = rad_on
        cf.radiation.model = rad_model
        cf.radiation.emissivity = rad_eps
        cf.radiation.absorptivity = rad_eps
        if hasattr(model.properties, '_raw_extensions'):
            model.properties._raw_extensions['carbonfly'] = cf.to_dict()
    else:
        raw = _ensure_raw_model_carbonfly(model)
        raw['simulation_mode'] = sim_mode
        raw['solver_mode'] = slv_mode
        raw['ambient_co2_ppm'] = amb_co2
        raw['ambient_temperature_k'] = amb_t
        raw['reference_pressure_pa'] = ref_p
        raw['mass_fraction_conversion'] = mfc
        raw['turbulence_model'] = turb
        raw['use_native_mapped_bcs'] = native_bcs
        raw['end_time'] = t_end
        raw['delta_t'] = dt
        raw['write_interval'] = w_int
        rad_raw = dict(raw.get('radiation') or {})
        rad_raw['type'] = 'CarbonflyRadiationSettings'
        rad_raw['enabled'] = rad_on
        rad_raw['model'] = rad_model
        rad_raw['emissivity'] = rad_eps
        rad_raw['absorptivity'] = rad_eps
        rad_raw.setdefault('solver_freq', 1)
        raw['radiation'] = rad_raw
        model.properties._raw_extensions['carbonfly'] = raw


def set_carbonfly_surface_properties(
    model,
    patch_names,
    role='wall',
    emissivity=0.98,
    convective_h=None,
    ambient_temperature_k=None,
    supply_temperature_k=None,
    pair_return_patch=None,
    wind_pressure_pa=0.0,
):
    """Set surface-level Carbonfly properties on matching Model patches (Py3 & IPy2.7)."""
    role_val = _validate_choice(role, CARBONFLY_SURFACE_ROLES, 'role')
    eps_val = float(emissivity)
    h_val = float(convective_h) if convective_h is not None else None
    amb_t = float(ambient_temperature_k) if ambient_temperature_k is not None else None
    sup_t = float(supply_temperature_k) if supply_temperature_k is not None else None
    pair_val = str(pair_return_patch).strip() if pair_return_patch is not None else None
    wp_val = float(wind_pressure_pa)

    if is_text(patch_names):
        patch_set = set([str(patch_names)])
    else:
        patch_set = set(str(p) for p in (patch_names or []))

    matched = 0
    for surf in getattr(model, 'surfaces', ()):
        if surf.identifier not in patch_set:
            continue
        matched += 1
        if hasattr(surf.properties, 'carbonfly'):
            cf_s = surf.properties.carbonfly
            cf_s.role = role_val
            cf_s.emissivity = eps_val
            cf_s.convective_h = h_val
            cf_s.ambient_temperature_k = amb_t
            cf_s.supply_temperature_k = sup_t
            cf_s.pair_return_patch = pair_val
            cf_s.wind_pressure_pa = wp_val
        else:
            s_raw = _ensure_raw_surface_carbonfly(surf)
            s_raw['role'] = role_val
            s_raw['emissivity'] = eps_val
            s_raw['convective_h'] = h_val
            s_raw['ambient_temperature_k'] = amb_t
            s_raw['supply_temperature_k'] = sup_t
            s_raw['pair_return_patch'] = pair_val
            s_raw['wind_pressure_pa'] = wp_val
            surf.properties._raw_extensions['carbonfly'] = s_raw
    return matched


def _transform_point(lx, ly, lz, base, cos_a, sin_a):
    wx = base[0] + lx * cos_a - ly * sin_a
    wy = base[1] + lx * sin_a + ly * cos_a
    wz = base[2] + lz
    return Point3D(wx, wy, wz)


def _make_quad(pts_local, base, cos_a, sin_a):
    world_pts = [_transform_point(x, y, z, base, cos_a, sin_a) for x, y, z in pts_local]
    return Face3D(world_pts)


def build_lod0_manikin_faces(
    identifier='occupant_1',
    base_point=(0.0, 0.0, 0.0),
    width=0.4,
    height=1.7,
    stv_height=0.17,
    activity='light',
    breathing_flow_rate_l_min=7.2,
    mouth_scaling=4.0,
    angle_deg=0.0,
    body_temperature_k=307.15,
    exhale_temperature_k=309.15,
    exhale_co2_ppm=38000.0,
    transient_sinusoidal=False,
    breathing_freq_bpm=15.0,
    weight_kg=70.0,
    use_python3_backend=True,
    body_refinement=(2, 3),
    mouth_refinement=(4, 5),
):
    """Build a watertight CAD-agnostic LOD0 manikin (9 body panels + mouth patch).

    Delegates to ``butterfly_carbonfly.manikin.create_lod0_manikin`` in CPython 3
    when importable, or executes the identical pure-``ladybug_geometry`` builder in
    IronPython 2.7 with schema-valid ``_raw_extensions['carbonfly']`` metadata.

    Returns:
        Dict with keys: ``faces``, ``body_faces``, ``mouth_face``, ``bsa``,
        ``body_surface_area_m2``, ``mouth_area_m2``, ``breathing_velocity_m_s``,
        ``exhale_co2_ppm``, ``spec_dict``.
    """
    ident = clean_identifier(str(identifier)) if identifier else 'occupant_1'
    bx, by, bz = float(base_point[0]), float(base_point[1]), float(base_point[2])
    base = (bx, by, bz)
    w = float(width)
    h = float(height)
    stv = float(stv_height)
    act = _validate_choice(str(activity).strip().lower(), ('light', 'medium', 'heavy'), 'activity')
    breath_rate = float(breathing_flow_rate_l_min)
    m_scale = float(mouth_scaling)
    ang = float(angle_deg)
    body_tk = float(body_temperature_k)
    exh_tk = float(exhale_temperature_k)
    exh_co2 = float(exhale_co2_ppm)
    trans = bool(transient_sinusoidal)
    bpm = float(breathing_freq_bpm)
    wt = float(weight_kg)
    body_ref = (int(body_refinement[0]), int(body_refinement[1]))
    mouth_ref = (int(mouth_refinement[0]), int(mouth_refinement[1]))

    if w <= 0.0 or h <= 0.0 or stv <= 0.0:
        raise ValueError('width, height, and stv_height must be strictly positive.')
    if breath_rate <= 0.0 or bpm <= 0.0:
        raise ValueError('breathing_flow_rate_l_min and breathing_freq_bpm must be > 0.')
    if m_scale < 1.0 or m_scale > 10.0:
        raise ValueError('mouth_scaling must be between 1.0 and 10.0, got {}.'.format(m_scale))

    bsa = bsa_du_bois(h * 100.0, wt)

    if use_python3_backend:
        try:
            from butterfly_carbonfly.manikin import create_lod0_manikin
            from butterfly_carbonfly.properties import ManikinSpec

            spec = ManikinSpec(
                identifier=ident,
                base_point=base,
                width=w,
                height=h,
                stv_height=stv,
                activity=act,
                breathing_flow_rate_l_min=breath_rate,
                mouth_scaling=m_scale,
                angle_deg=ang,
                body_temperature_k=body_tk,
                exhale_temperature_k=exh_tk,
                exhale_co2_ppm=exh_co2,
                transient_sinusoidal=trans,
                breathing_freq_bpm=bpm,
            )
            res = create_lod0_manikin(spec)
            body_list = list(res.body_surfaces)
            for surf in body_list:
                surf.refinement_level = body_ref
            mouth_surf = res.mouth_surface
            mouth_surf.refinement_level = mouth_ref
            return {
                'faces': body_list + [mouth_surf],
                'body_faces': body_list,
                'mouth_face': mouth_surf,
                'bsa': bsa,
                'body_surface_area_m2': res.body_surface_area_m2,
                'mouth_area_m2': res.mouth_area_m2,
                'breathing_velocity_m_s': res.breathing_velocity_m_s,
                'exhale_co2_ppm': exh_co2,
                'spec_dict': res.spec.to_dict(),
            }
        except ImportError:
            pass

    # Pure IronPython 2.7 / CPython 3 fallback matching butterfly_carbonfly.manikin 1:1
    d = max(0.05, 0.5 * w)
    hw = 0.5 * w
    hd = 0.5 * d

    base_mouth_area = ACTIVITY_MOUTH_AREA_M2[act]
    mouth_area_target = base_mouth_area * m_scale

    mouth_h = math.sqrt(mouth_area_target / 1.5)
    mouth_w = 1.5 * mouth_h
    max_mouth_w = 0.85 * w
    max_mouth_h = 0.85 * min(h * 0.5, stv * 1.5, h - 0.02)
    if mouth_w > max_mouth_w:
        mouth_w = max_mouth_w
        mouth_h = min(mouth_area_target / mouth_w, max_mouth_h)
    if mouth_h > max_mouth_h:
        mouth_h = max_mouth_h
        mouth_w = min(mouth_area_target / mouth_h, max_mouth_w)

    mouth_hw = 0.5 * mouth_w
    mouth_hh = 0.5 * mouth_h

    eps = 0.005
    z_m_raw = h - stv
    z_m = max(mouth_hh + eps, min(h - mouth_hh - eps, z_m_raw))
    z_m0 = z_m - mouth_hh
    z_m1 = z_m + mouth_hh

    rad = math.radians(ang)
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)

    mouth_dir = Vector3D(-sin_a, cos_a, 0.0).normalize()

    body_quads = [
        (
            'body_front_bottom',
            [(hw, hd, 0.0), (-hw, hd, 0.0), (-hw, hd, z_m0), (hw, hd, z_m0)],
        ),
        (
            'body_front_top',
            [(hw, hd, z_m1), (-hw, hd, z_m1), (-hw, hd, h), (hw, hd, h)],
        ),
        (
            'body_front_left',
            [(-mouth_hw, hd, z_m0), (-hw, hd, z_m0), (-hw, hd, z_m1), (-mouth_hw, hd, z_m1)],
        ),
        (
            'body_front_right',
            [(hw, hd, z_m0), (mouth_hw, hd, z_m0), (mouth_hw, hd, z_m1), (hw, hd, z_m1)],
        ),
        (
            'body_back',
            [(-hw, -hd, 0.0), (hw, -hd, 0.0), (hw, -hd, h), (-hw, -hd, h)],
        ),
        (
            'body_left',
            [(-hw, hd, 0.0), (-hw, -hd, 0.0), (-hw, -hd, h), (-hw, hd, h)],
        ),
        (
            'body_right',
            [(hw, -hd, 0.0), (hw, hd, 0.0), (hw, hd, h), (hw, -hd, h)],
        ),
        (
            'body_top',
            [(-hw, -hd, h), (hw, -hd, h), (hw, hd, h), (-hw, hd, h)],
        ),
        (
            'body_bottom',
            [(-hw, hd, 0.0), (hw, hd, 0.0), (hw, -hd, 0.0), (-hw, -hd, 0.0)],
        ),
    ]

    mouth_geom = _make_quad(
        [
            (mouth_hw, hd, z_m0),
            (-mouth_hw, hd, z_m0),
            (-mouth_hw, hd, z_m1),
            (mouth_hw, hd, z_m1),
        ],
        base,
        cos_a,
        sin_a,
    )
    mouth_area_m2 = float(mouth_geom.area)
    breathing_velocity_m_s = (breath_rate / 60000.0) / mouth_area_m2

    body_surfaces = []
    body_area_total = 0.0
    for suffix, local_pts in body_quads:
        face = _make_quad(local_pts, base, cos_a, sin_a)
        body_area_total += float(face.area)
        surf = BoundarySurface(
            identifier='{}_{}'.format(ident, suffix),
            geometry=face,
            boundary_condition=WallBC(
                no_slip=True,
                temperature_k=body_tk,
                emissivity=0.98,
            ),
            surface_type='Wall',
            refinement_level=body_ref,
            display_name='{} ({})'.format(ident, suffix),
        )
        if hasattr(surf.properties, 'carbonfly'):
            surf.properties.carbonfly.role = 'body'
            surf.properties.carbonfly.emissivity = 0.98
        else:
            s_raw = _ensure_raw_surface_carbonfly(surf)
            s_raw['role'] = 'body'
            s_raw['emissivity'] = 0.98
            surf.properties._raw_extensions['carbonfly'] = s_raw
        body_surfaces.append(surf)

    mouth_bc = HumanRespirationBC(
        co2_ppm=exh_co2,
        breathing_rate_l_min=breath_rate,
        exhale_temp_k=exh_tk,
        mouth_area_m2=mouth_area_m2,
        direction=mouth_dir,
        breathing_frequency_hz=bpm / 60.0,
        transient_sinusoidal=trans,
        activity_met=ACTIVITY_MET_DEFAULTS[act],
    )
    mouth_surface = BoundarySurface(
        identifier='{}_mouth'.format(ident),
        geometry=mouth_geom,
        boundary_condition=mouth_bc,
        surface_type='Inlet',
        refinement_level=mouth_ref,
        display_name='{} (mouth)'.format(ident),
    )
    if hasattr(mouth_surface.properties, 'carbonfly'):
        cf_mouth = mouth_surface.properties.carbonfly
        cf_mouth.role = 'mouth'
        cf_mouth.emissivity = 0.98
        cf_mouth.breathing_freq_bpm = bpm
        cf_mouth.minute_ventilation_l_min = breath_rate
        cf_mouth.mouth_scaling = m_scale
    else:
        m_raw = _ensure_raw_surface_carbonfly(mouth_surface)
        m_raw['role'] = 'mouth'
        m_raw['emissivity'] = 0.98
        m_raw['breathing_freq_bpm'] = bpm
        m_raw['minute_ventilation_l_min'] = breath_rate
        m_raw['mouth_scaling'] = m_scale
        mouth_surface.properties._raw_extensions['carbonfly'] = m_raw

    spec_dict = {
        'type': 'ManikinSpec',
        'identifier': ident,
        'base_point': [bx, by, bz],
        'width': w,
        'height': h,
        'stv_height': stv,
        'activity': act,
        'breathing_flow_rate_l_min': breath_rate,
        'mouth_scaling': m_scale,
        'angle_deg': ang,
        'body_temperature_k': body_tk,
        'exhale_temperature_k': exh_tk,
        'exhale_co2_ppm': exh_co2,
        'transient_sinusoidal': trans,
        'breathing_freq_bpm': bpm,
    }

    return {
        'faces': list(body_surfaces) + [mouth_surface],
        'body_faces': list(body_surfaces),
        'mouth_face': mouth_surface,
        'bsa': bsa,
        'body_surface_area_m2': body_area_total,
        'mouth_area_m2': mouth_area_m2,
        'breathing_velocity_m_s': breathing_velocity_m_s,
        'exhale_co2_ppm': exh_co2,
        'spec_dict': spec_dict,
    }


__all__ = [
    'CARBONFLY_SIMULATION_MODES',
    'CARBONFLY_SOLVER_MODES',
    'CARBONFLY_TURBULENCE_MODELS',
    'CARBONFLY_SURFACE_ROLES',
    'IAQ_STANDARDS',
    'ACTIVITY_MOUTH_AREA_M2',
    'ACTIVITY_MET_DEFAULTS',
    'MOLAR_MASS_CO2',
    'MOLAR_MASS_AIR',
    'bsa_du_bois',
    'co2_ppm_to_mass_fraction',
    'co2_mass_fraction_to_ppm',
    'set_carbonfly_model_properties',
    'set_carbonfly_surface_properties',
    'build_lod0_manikin_faces',
]
