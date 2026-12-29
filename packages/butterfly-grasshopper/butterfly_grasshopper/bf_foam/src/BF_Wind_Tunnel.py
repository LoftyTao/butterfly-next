# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Build an automated COST 732 / AIJ / Franke outdoor wind tunnel or cylindrical
wind-rose domain.
_
Computes aerodynamic clearances around target building faces or rooms (5H
upwind, 15H downwind, 5H lateral auto-expanded for < 3% blockage ratio, 6H
total height) and outputs combined Butterfly Faces, BlockMeshSettings, and an
interior location_in_mesh point.
-

    Args:
        _faces: List of target Butterfly Face (BoundarySurface) and/or Room
            objects representing buildings and context.
        _wind_speed_: Number for reference ABL wind speed Uref in m/s at
            _ref_height_. (Default: 5.0 m/s).
        _wind_dir_: Number for meteorological wind-from direction in degrees
            clockwise from North (0 = North, 90 = East, 180 = South,
            270 = West). (Default: 270.0 deg).
        _ref_height_: Number for reference height Zref in metres for the ABL
            profile. (Default: 10.0 m).
        _z0_: Number for terrain aerodynamic roughness length z0 in metres.
            (Default: 0.1 m).
        _cylindrical_: Boolean to generate a polygonal cylindrical domain with
            _n_sectors_ perimeter patches for zero-remesh multi-direction wind
            roses. (Default: False).
        _n_sectors_: Integer number of perimeter sectors when _cylindrical_ is
            True. (Default: 12).
        _cell_size_: Optional positive number for background blockMesh cell
            size in metres.
        _max_blockage_: Number for the maximum allowed blockage ratio fraction
            (COST 732 guideline: 0.03). (Default: 0.03).
        wind_: Optional shared wind-environment source: an OutdoorWindRecipe
            (from "BF Outdoor Wind Recipe" recipe) or an ABLInletBC (from
            "BF ABL Inlet" bc). Drives domain orientation/sizing, ABL inlet
            boundary conditions (including temperature_k, c1, c2, ground_z,
            humidity_ratio, and co2_ppm), and ground roughness z0. Do not
            connect solver_settings here; conflicting values on _wind_speed_,
            _wind_dir_, _ref_height_, or _z0_ raise an explicit error.

    Returns:
        report: Reports, errors, warnings, etc.
        faces: Combined list of target faces and wind-tunnel outer boundary
            faces.
        block_mesh: Configured Butterfly BlockMeshSettings for the wind tunnel.
        loc_in_mesh: Rhino Point3d guaranteed inside the fluid domain for
            snappyHexMesh.
        blockage: Computed blockage ratio fraction (None for cylindrical
            domains).
"""

ghenv.Component.Name = 'BF Wind Tunnel'
ghenv.Component.NickName = 'WindTunnel'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '4 :: Domain & Mesh'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly.mesh import WindTunnelBuilder
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.diagnostics import (
        emit_error,
        format_success_report,
        format_waiting_report,
        format_warning_report,
    )
    from butterfly_grasshopper.visutil import extract_faces
    from butterfly_grasshopper.windutil import (
        abl_extended_fields_summary,
        apply_wind_source_to_domain_surfaces,
        resolve_wind_tunnel_inputs,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.fromgeometry import from_point3d
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


faces = []
surfaces = []
block_mesh = None
loc_in_mesh = None
blockage = None

if not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Wind Tunnel',
        '_faces',
        'Connect target building/context BF Face or BF Room objects to _faces.',
    ))
else:
    try:
        raw_targets = globals().get('_faces')
        if raw_targets is None:
            raw_targets = globals().get('_surfaces')
        target_faces = [s.duplicate() for s in extract_faces(raw_targets)]
        if not target_faces:
            short_w, rep_w = format_warning_report(
                'BF Wind Tunnel',
                'No Butterfly Face or Room objects found in _faces.',
                cause='_faces did not contain any valid Butterfly Face/Room geometry.',
                next_steps=['Connect building geometry through BF Face or BF Room before wiring into BF Wind Tunnel.'],
            )
            give_warning(ghenv.Component, short_w)
            print(rep_w)
        else:
            resolved_wind = resolve_wind_tunnel_inputs(
                wind=globals().get('wind_'),
                wind_speed=globals().get('_wind_speed_'),
                wind_dir=globals().get('_wind_dir_'),
                ref_height=globals().get('_ref_height_'),
                z0=globals().get('_z0_'),
            )
            max_blk = float(_max_blockage_) if _max_blockage_ is not None else 0.03
            builder = WindTunnelBuilder(
                surfaces=target_faces,
                wind_speed=resolved_wind['wind_speed'],
                wind_direction_deg=resolved_wind['wind_direction_deg'],
                reference_height=resolved_wind['reference_height'],
                roughness_z0=resolved_wind['roughness_z0'],
                max_blockage_ratio=max_blk,
                cell_size=float(_cell_size_) if _cell_size_ is not None else None,
            )

            wind_src_label = resolved_wind['source_type'] or 'manual inputs'
            wind_line = 'Wind ({}): Uref={:.2f} m/s @ Zref={:.2f} m, dir={:.1f} deg, z0={:.3f} m'.format(
                wind_src_label,
                resolved_wind['wind_speed'],
                resolved_wind['reference_height'],
                resolved_wind['wind_direction_deg'],
                resolved_wind['roughness_z0'],
            )
            ext_notes = abl_extended_fields_summary(resolved_wind['abl_bc'])
            if ext_notes:
                wind_line = '{} [{}]'.format(wind_line, ', '.join(ext_notes))

            if _cylindrical_:
                n_sec = int(_n_sectors_) if _n_sectors_ is not None else 12
                dom = builder.build_cylindrical_domain(n_sectors=n_sec)
                apply_wind_source_to_domain_surfaces(dom['surfaces'], resolved_wind)
                blockage = None
                summary_lines = [
                    'Domain: Cylindrical wind tunnel (R={:.1f} m, H={:.1f} m, sectors={})'.format(
                        dom['radius'], dom['height'], n_sec
                    ),
                    wind_line,
                    'Target faces: {} | Outer boundary faces: {}'.format(len(target_faces), len(dom['surfaces'])),
                    'locationInMesh: {}'.format(dom['location_in_mesh']),
                ]
            else:
                dom = builder.build_rectangular_domain()
                apply_wind_source_to_domain_surfaces(dom['surfaces'], resolved_wind)
                blockage = dom['blockage_ratio']
                summary_lines = [
                    'Domain: Rectangular COST 732 wind tunnel (H_max={:.1f} m, blockage={:.2%})'.format(
                        builder.h_max, blockage
                    ),
                    wind_line,
                    'Target faces: {} | Outer boundary faces: {}'.format(len(target_faces), len(dom['surfaces'])),
                    'locationInMesh: {}'.format(dom['location_in_mesh']),
                ]
                if blockage > 0.03:
                    short_w, rep_w = format_warning_report(
                        'BF Wind Tunnel',
                        'Wind tunnel blockage ratio ({:.2%}) exceeds COST 732 3% guideline.'.format(blockage),
                        cause='Target buildings occupy more than 3% of the cross-sectional wind-tunnel area.',
                        next_steps=[
                            'Verify Rhino document units are Meters and remove oversized distant context geometry.',
                            'Adjust _max_blockage_ or expand lateral/vertical domain clearances if needed.',
                        ],
                    )
                    give_warning(ghenv.Component, short_w)
                    print(rep_w)

            faces = target_faces + dom['surfaces']
            surfaces = faces
            block_mesh = dom['block_mesh']
            loc_in_mesh = from_point3d(dom['location_in_mesh'])
            print(format_success_report(
                'BF Wind Tunnel',
                summary_lines,
                next_step='Connect faces to BF Model.faces_ and wire block_mesh + loc_in_mesh into BF SnappyHexMesh Settings.',
            ))
    except Exception as exc:
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Wind Tunnel',
            exc,
            context='wind tunnel generation',
        )
