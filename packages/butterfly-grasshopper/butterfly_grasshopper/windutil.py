# coding: utf-8
"""Shared wind-environment resolution helpers for Grasshopper outdoor wind components.

Provides IronPython 2.7 and CPython 3 dual-compatible utilities allowing
``BF Outdoor Wind Recipe.recipe`` (``OutdoorWindRecipe``) and ``BF ABL Inlet.bc``
(``ABLInletBC``) to serve as a single shared wind-environment source for
``BF Wind Tunnel`` and ``BF Wind Rose`` without silent conflict resolution or
silent loss of extended ABL inlet parameters.
"""
from __future__ import absolute_import, print_function

import math

from butterfly.boundarycondition import ABLInletBC, PressureOutletBC, WallBC
from butterfly.mesh import SnappyHexMeshSettings, WindTunnelBuilder
from butterfly.solver import OutdoorWindRecipe, SolverSettings
from butterfly.typing import float_strictly_positive


DEFAULT_WIND_SPEED = 5.0
DEFAULT_WIND_DIR = 270.0
DEFAULT_REF_HEIGHT = 10.0
DEFAULT_Z0 = 0.1

_FLOAT_TOL = 1e-6
_ANGLE_TOL_DEG = 1e-4
_HORIZ_TOL = 1e-6


def _coerce_finite_float(value, name):
    """Convert value to a finite float, rejecting booleans and NaN/Inf."""
    if isinstance(value, bool):
        raise TypeError('{} must be a number, got bool ({!r}).'.format(name, value))
    try:
        num = float(value)
    except (TypeError, ValueError):
        raise TypeError('{} must be a number, got {!r}.'.format(name, value))
    if math.isnan(num) or math.isinf(num):
        raise ValueError('{} must be a finite number, got {!r}.'.format(name, value))
    return num


def _coerce_positive_float(value, name):
    """Convert value to a strictly positive finite float, rejecting booleans."""
    num = _coerce_finite_float(value, name)
    return float_strictly_positive(num, name)


def _floats_match(val_a, val_b, tol=_FLOAT_TOL):
    """Return True if two finite floats agree within absolute/relative tolerance."""
    diff = abs(float(val_a) - float(val_b))
    scale = max(1.0, abs(float(val_a)), abs(float(val_b)))
    return diff <= tol * scale


def normalize_wind_direction_deg(angle_deg):
    """Normalize a meteorological wind-from azimuth angle to [0.0, 360.0)."""
    deg = _coerce_finite_float(angle_deg, 'wind_direction_deg') % 360.0
    if abs(deg) < 1e-12 or abs(deg - 360.0) < 1e-12:
        return 0.0
    return deg


def angles_match(deg_a, deg_b, tol=_ANGLE_TOL_DEG):
    """Return True if two azimuth angles [deg] match modulo 360 degrees."""
    a = _coerce_finite_float(deg_a, 'deg_a')
    b = _coerce_finite_float(deg_b, 'deg_b')
    diff = abs((a - b + 180.0) % 360.0 - 180.0)
    return diff <= tol


def flow_vector_to_wind_direction_deg(flow_direction):
    """Convert a horizontal flow Vector3D (or 3-sequence) to meteorological wind-from degrees.

    Exact inverse of ``butterfly.mesh.wind_direction_to_flow_vector``:
    ``flow = (-sin(theta), -cos(theta), 0)`` where ``theta`` is clockwise from North
    (0=N, 90=E, 180=S, 270=W).
    """
    if hasattr(flow_direction, 'x') and hasattr(flow_direction, 'y') and hasattr(flow_direction, 'z'):
        fx = float(flow_direction.x)
        fy = float(flow_direction.y)
        fz = float(flow_direction.z)
    elif isinstance(flow_direction, (list, tuple)) and len(flow_direction) == 3:
        fx = float(flow_direction[0])
        fy = float(flow_direction[1])
        fz = float(flow_direction[2])
    else:
        raise TypeError(
            'flow_direction must be a Vector3D or 3-tuple, got {}.'.format(
                type(flow_direction).__name__
            )
        )

    mag = math.sqrt(fx * fx + fy * fy + fz * fz)
    if mag <= 1e-12:
        raise ValueError('ABLInletBC.flow_direction cannot be the zero vector.')
    fx /= mag
    fy /= mag
    fz /= mag

    horiz = math.hypot(fx, fy)
    if horiz <= 1e-9:
        raise ValueError(
            'ABLInletBC.flow_direction must have a horizontal (XY) component for '
            'horizontal wind-tunnel generation.'
        )
    if abs(fz) > _HORIZ_TOL:
        raise ValueError(
            'ABLInletBC.flow_direction ({:.4f}, {:.4f}, {:.4f}) has a non-zero vertical Z '
            'component and cannot be mapped without loss to a horizontal wind tunnel.'.format(
                fx, fy, fz
            )
        )

    deg = math.degrees(math.atan2(-fx, -fy)) % 360.0
    if abs(deg) < 1e-12 or abs(deg - 360.0) < 1e-12:
        deg = 0.0
    return deg


def _validate_vertical_z_direction(z_direction):
    """Ensure ABLInletBC.z_direction aligns with +Z (0, 0, 1) for wind tunnels."""
    zx = float(z_direction.x)
    zy = float(z_direction.y)
    zz = float(z_direction.z)
    if abs(zx) > _HORIZ_TOL or abs(zy) > _HORIZ_TOL or abs(zz - 1.0) > _HORIZ_TOL:
        raise ValueError(
            'ABLInletBC.z_direction ({:.4f}, {:.4f}, {:.4f}) must align with +Z (0, 0, 1) '
            'for BF Wind Tunnel generation.'.format(zx, zy, zz)
        )


def abl_extended_fields_summary(abl_bc):
    """Return a list of non-default extended ABLInletBC field descriptions."""
    if abl_bc is None:
        return []
    notes = []
    if not _floats_match(abl_bc.temperature_k, 293.15, tol=1e-4):
        notes.append('temperature_k={:.2f} K'.format(abl_bc.temperature_k))
    if not _floats_match(abl_bc.c1, 0.0, tol=1e-6):
        notes.append('c1={:g}'.format(abl_bc.c1))
    if not _floats_match(abl_bc.c2, 1.0, tol=1e-6):
        notes.append('c2={:g}'.format(abl_bc.c2))
    if not _floats_match(abl_bc.ground_z, 0.0, tol=1e-6):
        notes.append('ground_z={:g} m'.format(abl_bc.ground_z))
    if abl_bc.humidity_ratio is not None:
        notes.append('humidity_ratio={:g}'.format(abl_bc.humidity_ratio))
    if abl_bc.co2_ppm is not None:
        notes.append('co2_ppm={:g}'.format(abl_bc.co2_ppm))
    return notes


def extract_wind_source(wind, require_direction=True):
    """Extract normalized wind-environment parameters from ``wind_``.

    Supported inputs:
        - ``None``: returns ``None`` (caller falls back to legacy scalar inputs/defaults).
        - ``OutdoorWindRecipe`` (from ``BF Outdoor Wind Recipe.recipe``): primary source.
        - ``ABLInletBC`` (from ``BF ABL Inlet.bc``): also preserves full duplicated BC
          so extended ABL fields (``temperature_k``, ``c1``, ``c2``, ``ground_z``,
          ``humidity_ratio``, ``co2_ppm``) are retained on wind-tunnel inlets.

    Raises:
        TypeError: If ``SolverSettings`` or any unsupported object is passed.
        ValueError: If an ``ABLInletBC`` has a non-horizontal ``flow_direction`` or
            non-``+Z`` ``z_direction`` when ``require_direction`` is True.
    """
    if wind is None:
        return None

    if isinstance(wind, OutdoorWindRecipe):
        return {
            'source_type': 'OutdoorWindRecipe',
            'wind_speed': _coerce_positive_float(wind.wind_speed, 'wind_.wind_speed'),
            'wind_direction_deg': normalize_wind_direction_deg(wind.wind_direction_deg),
            'reference_height': _coerce_positive_float(
                wind.reference_height, 'wind_.reference_height'
            ),
            'roughness_z0': _coerce_positive_float(wind.roughness_z0, 'wind_.roughness_z0'),
            'abl_bc': None,
        }

    if isinstance(wind, ABLInletBC):
        wind_dir_deg = None
        if require_direction:
            _validate_vertical_z_direction(wind.z_direction)
            wind_dir_deg = flow_vector_to_wind_direction_deg(wind.flow_direction)
        return {
            'source_type': 'ABLInletBC',
            'wind_speed': _coerce_positive_float(
                wind.reference_velocity, 'wind_.reference_velocity'
            ),
            'wind_direction_deg': wind_dir_deg,
            'reference_height': _coerce_positive_float(
                wind.reference_height, 'wind_.reference_height'
            ),
            'roughness_z0': _coerce_positive_float(wind.roughness_z0, 'wind_.roughness_z0'),
            'abl_bc': wind.duplicate(),
        }

    if isinstance(wind, SolverSettings):
        raise TypeError(
            'wind_ expects OutdoorWindRecipe (recipe) or ABLInletBC (bc), '
            'not SolverSettings (solver controls only).'
        )

    raise TypeError(
        'wind_ must be OutdoorWindRecipe (from BF Outdoor Wind Recipe.recipe) or '
        'ABLInletBC (from BF ABL Inlet.bc). Got {}.'.format(type(wind).__name__)
    )


def _raise_wind_conflict_error(source_type, conflict_ports, conflict_details):
    """Raise a structured ValueError describing all conflicting wind inputs."""
    detail_lines = ['  - {}'.format(item) for item in conflict_details]
    summary = (
        'Conflicting wind inputs ({}) with wind_ ({}); '
        'disconnect conflicting scalar input(s) or disconnect wind_.'.format(
            ', '.join(conflict_ports), source_type
        )
    )
    raise ValueError('\n'.join(detail_lines + [summary]))


def resolve_wind_tunnel_inputs(
    wind=None,
    wind_speed=None,
    wind_dir=None,
    ref_height=None,
    z0=None,
):
    """Resolve effective wind parameters for ``BF Wind Tunnel`` with strict conflict detection.

    When ``wind`` is ``None``, legacy scalar ports and standard defaults apply.
    When ``wind`` is provided, any connected legacy scalar port whose value disagrees
    with ``wind`` raises ``ValueError`` (never silently overridden).
    """
    src = extract_wind_source(wind, require_direction=True)
    if src is None:
        return {
            'source_type': None,
            'wind_speed': (
                _coerce_positive_float(wind_speed, '_wind_speed_')
                if wind_speed is not None else DEFAULT_WIND_SPEED
            ),
            'wind_direction_deg': (
                normalize_wind_direction_deg(wind_dir)
                if wind_dir is not None else DEFAULT_WIND_DIR
            ),
            'reference_height': (
                _coerce_positive_float(ref_height, '_ref_height_')
                if ref_height is not None else DEFAULT_REF_HEIGHT
            ),
            'roughness_z0': (
                _coerce_positive_float(z0, '_z0_')
                if z0 is not None else DEFAULT_Z0
            ),
            'abl_bc': None,
        }

    conflict_ports = []
    conflict_details = []

    if wind_speed is not None:
        val = _coerce_positive_float(wind_speed, '_wind_speed_')
        if not _floats_match(val, src['wind_speed']):
            conflict_ports.append('_wind_speed_')
            conflict_details.append(
                '_wind_speed_={:g} m/s differs from wind_ ({}) Uref={:g} m/s'.format(
                    val, src['source_type'], src['wind_speed']
                )
            )

    if wind_dir is not None:
        val = normalize_wind_direction_deg(wind_dir)
        if not angles_match(val, src['wind_direction_deg']):
            conflict_ports.append('_wind_dir_')
            conflict_details.append(
                '_wind_dir_={:g} deg differs from wind_ ({}) wind_dir={:g} deg'.format(
                    val, src['source_type'], src['wind_direction_deg']
                )
            )

    if ref_height is not None:
        val = _coerce_positive_float(ref_height, '_ref_height_')
        if not _floats_match(val, src['reference_height']):
            conflict_ports.append('_ref_height_')
            conflict_details.append(
                '_ref_height_={:g} m differs from wind_ ({}) Zref={:g} m'.format(
                    val, src['source_type'], src['reference_height']
                )
            )

    if z0 is not None:
        val = _coerce_positive_float(z0, '_z0_')
        if not _floats_match(val, src['roughness_z0']):
            conflict_ports.append('_z0_')
            conflict_details.append(
                '_z0_={:g} m differs from wind_ ({}) z0={:g} m'.format(
                    val, src['source_type'], src['roughness_z0']
                )
            )

    if conflict_ports:
        _raise_wind_conflict_error(src['source_type'], conflict_ports, conflict_details)

    return src


def model_wind_reference(model, ref_speed=None, ref_height=None, z0=None):
    """Fill unspecified wind-rose values from the model's common ABL reference."""
    inlets = [s.boundary_condition for s in getattr(model, 'surfaces', ())
              if isinstance(s.boundary_condition, ABLInletBC)]
    params = [ref_speed, ref_height, z0]
    if inlets:
        for i, name in enumerate(('reference_velocity', 'reference_height', 'roughness_z0')):
            if params[i] is not None:
                continue
            value = getattr(inlets[0], name)
            if not all(_floats_match(value, getattr(inlet, name)) for inlet in inlets[1:]):
                raise ValueError('Model inlets disagree on {}. Supply wind_ or an explicit value.'.format(name))
            params[i] = value
    return params


def recipe_wind_inputs(model, rose, wind_speed, wind_dir, ref_height, z0):
    """Infer unconnected recipe controls from the actual flow source.

    A wind study constructs its own directional boundaries from the rose.
    For a fixed tunnel, every ABL patch must describe the same background wind.
    """
    if rose:
        if wind_dir is not None:
            raise ValueError('Disconnect _wind_dir_. BF Wind Rose controls all study directions.')
        # The legacy recipe output describes one direction. The study always
        # retains the complete ordered set on the model.
        source = {
            'wind_speed': rose['reference_velocity'],
            'wind_direction_deg': rose['directions_deg'][0],
            'reference_height': rose['reference_height'],
            'roughness_z0': rose['roughness_z0'],
            'source_type': 'BF Wind Rose',
        }
    else:
        inlets = [s for s in getattr(model, 'surfaces', ())
                  if isinstance(s.boundary_condition, ABLInletBC)]
        if not inlets:
            return resolve_wind_tunnel_inputs(None, wind_speed, wind_dir, ref_height, z0)
        source = extract_wind_source(inlets[0].boundary_condition)
        for face in inlets[1:]:
            other = extract_wind_source(face.boundary_condition)
            for key in ('wind_speed', 'wind_direction_deg', 'reference_height', 'roughness_z0'):
                compare = angles_match if key == 'wind_direction_deg' else _floats_match
                if not compare(source[key], other[key]):
                    raise ValueError('Model ABL inlets {} and {} disagree on {}.'.format(
                        inlets[0].identifier, face.identifier, key))

    conflicts = []
    for port, value, key in (
            ('_wind_speed_', wind_speed, 'wind_speed'), ('_wind_dir_', wind_dir, 'wind_direction_deg'),
            ('_ref_height_', ref_height, 'reference_height'), ('_z0_', z0, 'roughness_z0')):
        if value is not None:
            compare = angles_match if key == 'wind_direction_deg' else _floats_match
            if not compare(_coerce_finite_float(value, port), source[key]):
                conflicts.append('{}={} (model {})'.format(port, value, source[key]))
    if conflicts:
        raise ValueError('Conflicting wind inputs with {}: {}. Edit the upstream wind or disconnect '
                         'the conflicting inputs.'.format(source['source_type'], ', '.join(conflicts)))
    return source


def prepare_recipe_domain(model, wind):
    """Prepare only the new, private outdoor model. Never resize a supplied tunnel."""
    if wind['source_type'] == 'BF Wind Rose':
        return 'BF Wind Rose controls directional boundaries'
    if wind['source_type'] == 'ABLInletBC':
        for face in model.surfaces:
            if face.identifier != 'ground' and face.surface_type != 'Ground':
                continue
            bc = face.boundary_condition
            if isinstance(bc, WallBC):
                if bc.roughness_z0 is None and bc.roughness_ks is None:
                    new_bc = bc.duplicate()
                    new_bc.roughness_z0 = wind['roughness_z0']
                    face.boundary_condition = new_bc
                elif bc.roughness_z0 is not None and not _floats_match(
                        bc.roughness_z0, wind['roughness_z0']):
                    raise ValueError('Conflicting ground roughness on {}. Match _z0_ to the ABL inlet.'.format(
                        face.identifier))
        return 'Existing tunnel and ABL inlet profiles retained'

    # Only a plain obstacle model has an unambiguous interpretation without
    # an ABL inlet. In particular do not wrap an existing CFD domain a second time.
    mesh = model.mesh_settings
    if (not model.surfaces or mesh.backend != 'snappyHexMesh' or mesh.block_mesh is not None
            or any(not isinstance(s.boundary_condition, WallBC)
                   or s.surface_type in ('Ground', 'Terrain', 'Inlet', 'Outlet', 'Opening', 'Symmetry')
                   for s in model.surfaces)):
        raise ValueError('Provide wall-only building geometry or an ABL domain from BF Wind Tunnel. '
                         'Check model_ and its mesh settings.')
    if model.units != 'Meters':
        raise ValueError('Use a model in Meters for automatic wind tunnel sizing.')
    tunnel = WindTunnelBuilder(
        model.surfaces, wind_speed=wind['wind_speed'], wind_direction_deg=wind['wind_direction_deg'],
        reference_height=wind['reference_height'], roughness_z0=wind['roughness_z0'])
    domain = tunnel.build_rectangular_domain()
    ids = set(s.identifier for s in model.surfaces)
    for surface in domain['surfaces']:
        if surface.identifier in ids:
            raise ValueError('Reserved wind tunnel patch name: {}. Rename the obstacle.'.format(
                surface.identifier))
        model.add_surface(surface)
    mesh.block_mesh = domain['block_mesh']
    if mesh.snappy_hex_mesh is None:
        mesh.snappy_hex_mesh = SnappyHexMeshSettings()
    # A BF Room may have supplied an interior seed, now inside a solid.
    mesh.snappy_hex_mesh.location_in_mesh = domain['location_in_mesh']
    return 'Generated a rectangular BF Wind Tunnel and exterior locationInMesh'


def resolve_wind_rose_inputs(
    wind=None,
    ref_speed=None,
    ref_height=None,
    z0=None,
):
    """Resolve effective reference ABL parameters for ``BF Wind Rose`` with conflict detection.

    Inherits ``reference_velocity``, ``reference_height``, and ``roughness_z0`` from
    ``wind`` (``OutdoorWindRecipe`` or ``ABLInletBC``). Multi-direction azimuth angles
    remain controlled by ``_n_directions_`` / ``directions_``.
    """
    src = extract_wind_source(wind, require_direction=False)
    if src is None:
        return {
            'source_type': None,
            'reference_velocity': (
                _coerce_positive_float(ref_speed, '_ref_speed_')
                if ref_speed is not None else DEFAULT_WIND_SPEED
            ),
            'reference_height': (
                _coerce_positive_float(ref_height, '_ref_height_')
                if ref_height is not None else DEFAULT_REF_HEIGHT
            ),
            'roughness_z0': (
                _coerce_positive_float(z0, '_z0_')
                if z0 is not None else DEFAULT_Z0
            ),
            'abl_bc': None,
            'unrepresented_abl_fields': [],
        }

    conflict_ports = []
    conflict_details = []

    if ref_speed is not None:
        val = _coerce_positive_float(ref_speed, '_ref_speed_')
        if not _floats_match(val, src['wind_speed']):
            conflict_ports.append('_ref_speed_')
            conflict_details.append(
                '_ref_speed_={:g} m/s differs from wind_ ({}) Uref={:g} m/s'.format(
                    val, src['source_type'], src['wind_speed']
                )
            )

    if ref_height is not None:
        val = _coerce_positive_float(ref_height, '_ref_height_')
        if not _floats_match(val, src['reference_height']):
            conflict_ports.append('_ref_height_')
            conflict_details.append(
                '_ref_height_={:g} m differs from wind_ ({}) Zref={:g} m'.format(
                    val, src['source_type'], src['reference_height']
                )
            )

    if z0 is not None:
        val = _coerce_positive_float(z0, '_z0_')
        if not _floats_match(val, src['roughness_z0']):
            conflict_ports.append('_z0_')
            conflict_details.append(
                '_z0_={:g} m differs from wind_ ({}) z0={:g} m'.format(
                    val, src['source_type'], src['roughness_z0']
                )
            )

    if conflict_ports:
        _raise_wind_conflict_error(src['source_type'], conflict_ports, conflict_details)

    return {
        'source_type': src['source_type'],
        'reference_velocity': src['wind_speed'],
        'reference_height': src['reference_height'],
        'roughness_z0': src['roughness_z0'],
        'abl_bc': src['abl_bc'],
        'unrepresented_abl_fields': abl_extended_fields_summary(src['abl_bc']),
    }


def apply_wind_source_to_domain_surfaces(domain_surfaces, resolved_wind):
    """Apply extended ``ABLInletBC`` fields onto wind-tunnel outer boundary surfaces.

    When ``resolved_wind['abl_bc']`` is present:
        - Every outer ``ABLInletBC`` surface receives a fresh duplicate of ``abl_bc``
          so ``temperature_k``, ``c1``, ``c2``, ``ground_z``, ``humidity_ratio``,
          ``co2_ppm``, ``flow_direction``, and ``z_direction`` are preserved without loss.
        - Every outer ``PressureOutletBC`` surface inherits ambient ``temperature_k``,
          ``humidity_ratio``, and ``co2_ppm`` for physically consistent backflow conditions.
    """
    abl_bc = resolved_wind.get('abl_bc') if resolved_wind else None
    if abl_bc is None:
        return domain_surfaces

    for surf in domain_surfaces:
        bc = surf.boundary_condition
        if isinstance(bc, ABLInletBC):
            surf.boundary_condition = abl_bc.duplicate()
        elif isinstance(bc, PressureOutletBC):
            surf.boundary_condition = PressureOutletBC(
                gauge_pressure=bc.gauge_pressure,
                temperature_k=abl_bc.temperature_k,
                backflow_prevention=bc.backflow_prevention,
                humidity_ratio=abl_bc.humidity_ratio,
                co2_ppm=abl_bc.co2_ppm,
            )
    return domain_surfaces


__all__ = [
    'DEFAULT_WIND_SPEED',
    'DEFAULT_WIND_DIR',
    'DEFAULT_REF_HEIGHT',
    'DEFAULT_Z0',
    'normalize_wind_direction_deg',
    'angles_match',
    'flow_vector_to_wind_direction_deg',
    'abl_extended_fields_summary',
    'extract_wind_source',
    'resolve_wind_tunnel_inputs',
    'resolve_wind_rose_inputs',
    'model_wind_reference',
    'recipe_wind_inputs',
    'prepare_recipe_domain',
    'apply_wind_source_to_domain_surfaces',
]
