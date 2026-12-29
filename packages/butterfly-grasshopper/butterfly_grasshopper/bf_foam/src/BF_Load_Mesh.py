# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Load an OpenFOAM polyMesh into Rhino Mesh geometry, optional cross-section
slices, and a ladybug_display VisualizationSet.
_
Reads constant/polyMesh (or any specified time step) purely in Python through
the Butterfly CLI bridge with no WSL2 overhead, automatically scaling SI metres
to the active Rhino document units.
-

    Args:
        _case_dir: Directory path to an existing OpenFOAM case folder (or a
            direct polyMesh folder).
        patches_: Optional list of glob patterns specifying boundary patches to
            include (for example, ["building*", "ground"]). Loads all patches
            when omitted.
        exclude_patches_: Optional list of glob patterns specifying boundary
            patches to exclude (for example, ["sky", "sides"]).
        slice_plane_: Optional Rhino Plane, surface, Butterfly CuttingPlane, or
            (origin, normal) tuple used to slice the 3D volume mesh.
        _inner_mesh_: Boolean to also extract internal volume faces (capped by
            _max_elements_). (Default: False).
        _points_mode_: Optional text selecting point cloud extraction mode.
            Choose from:
            * none (default)
            * cell_centers
            * vertices
        _max_elements_: Optional positive integer limiting extracted face or
            point counts to keep the Rhino viewport responsive.
            (Default: 50000).
        _time_: Optional text selecting an OpenFOAM time directory (for
            example, "0" or "latestTime"). Defaults to constant/polyMesh.
        region_: Optional text name of a region in a multi-region foamMultiRun
            case (for example, "air" or "ground_solid").
        _load: Boolean. Set to True to load the OpenFOAM polyMesh into Rhino.

    Returns:
        report: Reports, errors, warnings, etc.
        meshes: List of Rhino Mesh objects (one per non-empty boundary patch).
        patch_names: List of OpenFOAM boundary patch names aligned 1:1 with
            meshes.
        slice_geo: List of Rhino Line or Mesh geometries from slice_plane_
            and/or _inner_mesh_.
        points: List of Rhino Point3d objects extracted when _points_mode_ is
            "cell_centers" or "vertices".
        vis_set: A ladybug_display VisualizationSet colored by patch type with
            optional wireframe and slice edges.
"""

ghenv.Component.Name = 'BF Load Mesh'
ghenv.Component.NickName = 'LoadMesh'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '8 :: Post-Process'
ghenv.Component.AdditionalHelpFromDocStrings = '3'

import os

try:
    from ladybug_geometry.geometry3d.line import LineSegment3D
    from ladybug_geometry.geometry3d.pointvector import Point3D
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_geometry:\n\t{}'.format(e))

try:
    from butterfly.typing import is_text
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.bridge import read_json_utf8, run_butterfly_cli
    from butterfly_grasshopper.diagnostics import (
        emit_error,
        format_idle_report,
        format_success_report,
        format_waiting_report,
    )
    from butterfly_grasshopper.rhinoutil import coerce_plane
    from butterfly_grasshopper.visutil import (
        compact_mesh_to_mesh3d,
        polymesh_payload_to_vis_set,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.config import conversion_to_meters
    from ladybug_rhino.fromgeometry import (
        from_linesegment3d,
        from_mesh3d,
        from_point3d,
    )
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


def _safe_from_mesh3d(m3d):
    try:
        return from_mesh3d(m3d)
    except Exception:
        return m3d


def _safe_from_line3d(seg):
    try:
        return from_linesegment3d(seg)
    except Exception:
        return seg


def _safe_from_point3d(pt):
    try:
        return from_point3d(pt)
    except Exception:
        return pt


def _clean_patterns(vals):
    if not vals:
        return []
    if is_text(vals):
        items = [vals]
    else:
        items = list(vals)
    return [str(v).strip() for v in items if v is not None and str(v).strip()]


meshes = []
patch_names = []
slice_geo = []
points = []
vis_set = None

if _case_dir is None or not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Load Mesh',
        ['_case_dir', '_load'],
        'Connect case_dir from BF Run Mesh / BF Run OpenFOAM and a Boolean Toggle to _load.',
    ))
elif not _load:
    if not is_text(_case_dir) or not os.path.isdir(_case_dir):
        print(format_waiting_report(
            'BF Load Mesh',
            'valid _case_dir on disk',
            'Run BF Run Mesh first to build constant/polyMesh, then connect case_dir and set _load = True.',
        ))
    else:
        raw_region = globals().get('region_')
        region_name = str(raw_region).strip() if (raw_region is not None and str(raw_region).strip()) else None
        region_suffix = ' | region={}'.format(region_name) if region_name else ''
        print(format_idle_report(
            'BF Load Mesh',
            'Set _load = True to import OpenFOAM polyMesh patches and optional slice into Rhino (pure Python, no WSL2 needed).',
            ready_summary='Case dir: {} | inner_mesh={} | points_mode={}{}'.format(
                _case_dir,
                bool(_inner_mesh_),
                str(_points_mode_).strip().lower() if _points_mode_ else 'none',
                region_suffix,
            ),
        ))
else:
    if not is_text(_case_dir) or not os.path.isdir(_case_dir):
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Load Mesh',
            'OpenFOAM case directory not found: {}'.format(_case_dir),
            context='loading polyMesh',
        )
    else:
        try:
            conv = float(conversion_to_meters())
            unit_scale = (1.0 / conv) if conv > 0.0 else 1.0
            max_elems = int(_max_elements_) if _max_elements_ is not None else 50000
            inner_flag = bool(_inner_mesh_) if _inner_mesh_ is not None else False
            pts_mode = str(_points_mode_).strip().lower() if _points_mode_ else 'none'
            if pts_mode not in ('none', 'cell_centers', 'vertices'):
                pts_mode = 'none'

            raw_region = globals().get('region_')
            region_name = str(raw_region).strip() if (raw_region is not None and str(raw_region).strip()) else None

            if region_name:
                tmp_json = os.path.join(_case_dir, 'bf_load_mesh_{}.json'.format(region_name))
            else:
                tmp_json = os.path.join(_case_dir, 'bf_load_mesh_data.json')
            cli_args = [
                'openfoam', 'load-mesh', _case_dir,
                '--unit-scale', str(unit_scale),
                '--points-mode', pts_mode,
                '--max-elements', str(max_elems),
                '--output-file', tmp_json,
            ]
            if region_name:
                cli_args.extend(['--region', region_name])
            if _time_ is not None and str(_time_).strip():
                cli_args.extend(['--time', str(_time_).strip()])

            inc_pats = _clean_patterns(patches_)
            if inc_pats:
                cli_args.extend(['--patches', ','.join(inc_pats)])
            exc_pats = _clean_patterns(exclude_patches_)
            if exc_pats:
                cli_args.extend(['--exclude-patches', ','.join(exc_pats)])
            if inner_flag:
                cli_args.append('--inner-mesh')

            if slice_plane_ is not None:
                coerced = coerce_plane(slice_plane_)
                if coerced is not None:
                    orig, norm = coerced
                    cli_args.extend([
                        '--slice-origin', '{},{},{}'.format(orig[0], orig[1], orig[2]),
                        '--slice-normal', '{},{},{}'.format(norm[0], norm[1], norm[2]),
                    ])
                else:
                    give_warning(
                        ghenv.Component,
                        'BF Load Mesh: Could not coerce slice_plane_ ({}); skipping slice.'.format(
                            type(slice_plane_).__name__
                        ),
                    )

            res = run_butterfly_cli(cli_args, parse_json=True, check=False)
            if res['returncode'] != 0:
                emit_error(
                    ghenv.Component,
                    give_warning,
                    'BF Load Mesh',
                    res,
                    context='loading polyMesh',
                )
            else:
                if os.path.isfile(tmp_json):
                    payload = read_json_utf8(tmp_json)
                else:
                    payload = res['data'] or {}

                for p_entry in (payload.get('patches') or []):
                    if not isinstance(p_entry, dict):
                        continue
                    m3d = compact_mesh_to_mesh3d(
                        p_entry.get('vertices'),
                        p_entry.get('faces'),
                    )
                    if m3d is None:
                        continue
                    meshes.append(_safe_from_mesh3d(m3d))
                    patch_names.append(str(p_entry.get('name', 'patch')))

                slice_data = payload.get('slice')
                if isinstance(slice_data, dict):
                    edges = slice_data.get('edges') or []
                    for edge in edges:
                        if not edge or len(edge) != 2:
                            continue
                        p0 = Point3D(float(edge[0][0]), float(edge[0][1]), float(edge[0][2]))
                        p1 = Point3D(float(edge[1][0]), float(edge[1][1]), float(edge[1][2]))
                        if p0.distance_to_point(p1) > 1e-9:
                            slice_geo.append(_safe_from_line3d(LineSegment3D.from_end_points(p0, p1)))
                    if not slice_geo and slice_data.get('vertices') and slice_data.get('faces'):
                        s_m3d = compact_mesh_to_mesh3d(
                            slice_data.get('vertices'),
                            slice_data.get('faces'),
                        )
                        if s_m3d is not None:
                            slice_geo.append(_safe_from_mesh3d(s_m3d))

                inner_data = payload.get('inner_mesh')
                if isinstance(inner_data, dict):
                    inner_m3d = compact_mesh_to_mesh3d(
                        inner_data.get('vertices'),
                        inner_data.get('faces'),
                    )
                    if inner_m3d is not None:
                        slice_geo.append(_safe_from_mesh3d(inner_m3d))

                pts_raw = payload.get('points') or []
                for pt in pts_raw:
                    if pt is not None and len(pt) == 3:
                        points.append(_safe_from_point3d(Point3D(float(pt[0]), float(pt[1]), float(pt[2]))))

                vis_set = polymesh_payload_to_vis_set(
                    payload,
                    identifier='BF_OpenFOAM_Mesh',
                    include_wireframe=True,
                )

                summary_lines = [
                    'polyMesh: {}'.format(payload.get('polymesh_dir') or _case_dir),
                    'Topology: {} cells | {} faces ({} internal) | {} points'.format(
                        payload.get('n_cells', 0),
                        payload.get('n_faces', 0),
                        payload.get('n_internal_faces', 0),
                        payload.get('n_points', 0),
                    ),
                    'Loaded patches ({}): {}'.format(
                        len(patch_names),
                        ', '.join(patch_names) if patch_names else '(none)',
                    ),
                ]
                if slice_geo:
                    summary_lines.append('Slice / inner geometry items: {}'.format(len(slice_geo)))
                if points:
                    summary_lines.append('Extracted {} ({}) points'.format(len(points), pts_mode))
                print(format_success_report(
                    'BF Load Mesh',
                    summary_lines,
                    next_step='Preview vis_set with LB Preview VisualizationSet, or inspect meshes / slice_geo directly in Rhino.',
                ))
        except Exception as exc:
            emit_error(
                ghenv.Component,
                give_warning,
                'BF Load Mesh',
                exc,
                context='loading polyMesh',
            )
