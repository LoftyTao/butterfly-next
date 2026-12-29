# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Run OpenFOAM checkMesh (or parse an existing log.checkMesh) and highlight
failed mesh sets in Rhino.
_
Audits mesh quality thresholds (non-orthogonality, skewness, aspect ratio, and
topology) via WSL2 or pure-Python log parsing, scales failed faceSet, cellSet,
and pointSet geometry from SI metres to Rhino document units, and builds a
color-coded ladybug_display VisualizationSet for visual debugging.
-

    Args:
        _case_dir: Directory path to an existing OpenFOAM case folder.
        _max_non_ortho_: Optional number for maximum allowed face
            non-orthogonality in degrees. (Default: 70.0 deg).
        _max_skew_: Optional number for maximum allowed face skewness.
            (Default: 4.0).
        _all_checks_: Boolean to run extended OpenFOAM -allGeometry and
            -allTopology checks. (Default: False).
        _write_sets_: Boolean to write failed mesh sets to
            constant/polyMesh/sets for Rhino viewport highlighting.
            (Default: True).
        _parse_log_only_: Boolean to skip WSL2 and parse an existing
            log.checkMesh and polyMesh/sets purely in Python. (Default: False).
        _distro_: Optional text name of the WSL2 Linux distribution.
            (Default: "Ubuntu-24.04").
        _stage_: Boolean to stage the case to native WSL2 Linux ext4.
            (Default: True).
        region_: Optional text name of a region in a multi-region foamMultiRun
            case (for example, "air" or "ground_solid").
        _run: Boolean. Set to True to execute checkMesh or parse the existing
            log.checkMesh file.

    Returns:
        report: Check here to see a report of the checkMesh quality audit.
        quality: A Butterfly MeshQualityReport object.
        passed: Boolean indicating whether checkMesh passed all quality gates.
        failed_geo: List of Rhino Mesh or Point3d objects highlighting failed
            mesh sets.
        failed_names: List of failed checkMesh set names (for example,
            "nonOrthoFaces" or "skewFaces").
        vis_set: A ladybug_display VisualizationSet highlighting failed mesh
            sets in red/orange.
"""

ghenv.Component.Name = 'BF Check Mesh'
ghenv.Component.NickName = 'CheckMesh'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '7 :: Simulate'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

import os

try:
    from ladybug_geometry.geometry3d.pointvector import Point3D
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_geometry:\n\t{}'.format(e))

try:
    from butterfly.config import folders
    from butterfly.mesh import MeshQualityReport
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
        format_warning_report,
    )
    from butterfly_grasshopper.visutil import (
        checkmesh_sets_to_vis_set,
        compact_mesh_to_mesh3d,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.config import conversion_to_meters
    from ladybug_rhino.fromgeometry import from_mesh3d, from_point3d
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


def _scale_xyz_list(pts, scale):
    if not pts:
        return []
    if abs(scale - 1.0) <= 1e-12:
        return [[float(p[0]), float(p[1]), float(p[2])] for p in pts if p is not None and len(p) == 3]
    return [
        [float(p[0]) * scale, float(p[1]) * scale, float(p[2]) * scale]
        for p in pts
        if p is not None and len(p) == 3
    ]


def _safe_from_mesh3d(m3d):
    try:
        return from_mesh3d(m3d)
    except Exception:
        return m3d


def _safe_from_point3d(pt3d):
    try:
        return from_point3d(pt3d)
    except Exception:
        return pt3d


quality = None
passed = False
failed_geo = []
failed_names = []
vis_set = None

if _case_dir is None or not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Check Mesh',
        ['_case_dir', '_run'],
        'Connect case_dir from BF Run Mesh (or an existing OpenFOAM case folder) and a Boolean Toggle to _run.',
    ))
elif not _run:
    if not is_text(_case_dir) or not os.path.isdir(_case_dir):
        print(format_waiting_report(
            'BF Check Mesh',
            'valid _case_dir on disk',
            'Generate an OpenFOAM mesh first with BF Run Mesh, then connect case_dir and set _run = True.',
        ))
    else:
        raw_region = globals().get('region_')
        region_name = str(raw_region).strip() if (raw_region is not None and str(raw_region).strip()) else None
        region_suffix = ' | region={}'.format(region_name) if region_name else ''
        print(format_idle_report(
            'BF Check Mesh',
            'Set _run = True to run checkMesh (or parse existing log.checkMesh when _parse_log_only_ = True).',
            ready_summary='Case dir: {} | nonOrtho<={} | skew<={} | parse_log_only={}{}'.format(
                _case_dir,
                float(_max_non_ortho_) if _max_non_ortho_ is not None else 70.0,
                float(_max_skew_) if _max_skew_ is not None else 4.0,
                bool(_parse_log_only_),
                region_suffix,
            ),
        ))
else:
    distro = str(_distro_) if _distro_ else folders.wsl_distro
    if not is_text(_case_dir) or not os.path.isdir(_case_dir):
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Check Mesh',
            'OpenFOAM case directory not found: {}'.format(_case_dir),
            distro=distro,
            context='meshing',
        )
    else:
        try:
            max_no = float(_max_non_ortho_) if _max_non_ortho_ is not None else 70.0
            max_sk = float(_max_skew_) if _max_skew_ is not None else 4.0
            all_checks = bool(_all_checks_) if _all_checks_ is not None else False
            write_sets = True if _write_sets_ is None else bool(_write_sets_)
            parse_only = bool(_parse_log_only_) if _parse_log_only_ is not None else False
            stage_flag = '--stage' if (_stage_ is None or bool(_stage_)) else '--no-stage'
            raw_region = globals().get('region_')
            region_name = str(raw_region).strip() if (raw_region is not None and str(raw_region).strip()) else None

            if region_name:
                tmp_json = os.path.join(_case_dir, 'bf_check_mesh_{}.json'.format(region_name))
            else:
                tmp_json = os.path.join(_case_dir, 'bf_check_mesh_result.json')
            cli_args = [
                'openfoam', 'check-mesh', _case_dir,
                '--non-ortho-limit', str(max_no),
                '--skew-limit', str(max_sk),
                '--distro', distro,
                stage_flag,
                '--write-sets' if write_sets else '--no-write-sets',
                '--output-file', tmp_json,
            ]
            if region_name:
                cli_args.extend(['--region', region_name])
            if all_checks:
                cli_args.extend(['--all-geometry', '--all-topology'])
            if parse_only:
                cli_args.append('--parse-log-only')

            res = run_butterfly_cli(cli_args, parse_json=True, check=False)
            if res['returncode'] != 0:
                emit_error(
                    ghenv.Component,
                    give_warning,
                    'BF Check Mesh',
                    res,
                    distro=distro,
                    context='meshing',
                )
            else:
                if os.path.isfile(tmp_json):
                    payload = read_json_utf8(tmp_json)
                else:
                    payload = res['data'] or {}

                q_data = payload.get('quality') if isinstance(payload.get('quality'), dict) else payload
                if isinstance(q_data, dict) and q_data.get('type') == 'MeshQualityReport' and 'n_cells' in q_data:
                    quality = MeshQualityReport.from_dict(q_data)
                else:
                    q_map = q_data if isinstance(q_data, dict) else {}
                    quality = MeshQualityReport(
                        passed=bool(q_map.get('passed', False)),
                        n_cells=int(q_map.get('n_cells', q_map.get('cells', 0))),
                        n_faces=int(q_map.get('n_faces', q_map.get('faces', 0))),
                        n_points=int(q_map.get('n_points', q_map.get('points', 0))),
                        max_non_orthogonality=float(q_map.get('max_non_orthogonality', 0.0)),
                        avg_non_orthogonality=float(q_map.get('avg_non_orthogonality', 0.0)),
                        max_skewness=float(q_map.get('max_skewness', 0.0)),
                        max_aspect_ratio=float(q_map.get('max_aspect_ratio', 1.0)),
                        min_volume=float(q_map.get('min_volume', 0.0)),
                        n_failed_checks=int(q_map.get('n_failed_checks', 0)),
                        warnings=q_map.get('warnings', []),
                        remediation_hints=q_map.get('remediation_hints', []),
                    )
                passed = bool(quality.passed)

                conv = float(conversion_to_meters())
                unit_scale = (1.0 / conv) if conv > 0.0 else 1.0

                raw_sets = payload.get('failed_sets') or {}
                scaled_sets = {}
                if isinstance(raw_sets, dict):
                    for sname in sorted(raw_sets.keys()):
                        entry = raw_sets[sname]
                        if not isinstance(entry, dict):
                            continue
                        scaled_entry = dict(entry)
                        if entry.get('vertices'):
                            scaled_entry['vertices'] = _scale_xyz_list(entry['vertices'], unit_scale)
                        if entry.get('centers'):
                            scaled_entry['centers'] = _scale_xyz_list(entry['centers'], unit_scale)
                        if entry.get('points'):
                            scaled_entry['points'] = _scale_xyz_list(entry['points'], unit_scale)
                        scaled_sets[sname] = scaled_entry

                        m3d = compact_mesh_to_mesh3d(
                            scaled_entry.get('vertices'),
                            scaled_entry.get('faces'),
                        )
                        if m3d is not None:
                            failed_geo.append(_safe_from_mesh3d(m3d))
                            failed_names.append(str(sname))
                        elif scaled_entry.get('points'):
                            for pt in scaled_entry['points']:
                                failed_geo.append(_safe_from_point3d(Point3D(pt[0], pt[1], pt[2])))
                                failed_names.append(str(sname))
                        elif scaled_entry.get('centers'):
                            for pt in scaled_entry['centers']:
                                failed_geo.append(_safe_from_point3d(Point3D(pt[0], pt[1], pt[2])))
                                failed_names.append(str(sname))
                        elif int(scaled_entry.get('count', 0)) > 0:
                            failed_names.append(str(sname))

                vis_set = checkmesh_sets_to_vis_set(
                    scaled_sets,
                    identifier='BF_CheckMesh_Issues',
                )

                rec_no = payload.get('recommended_non_ortho_correctors')
                set_summary = ', '.join(
                    '{}={}'.format(k, v.get('count', 0))
                    for k, v in sorted(scaled_sets.items())
                )
                details = [
                    'Case dir: {}'.format(_case_dir),
                    'Quality: {}'.format(quality),
                ]
                if rec_no is not None:
                    details.append('Recommended nNonOrthogonalCorrectors: {}'.format(rec_no))
                if set_summary:
                    details.append('Failed sets: {}'.format(set_summary))

                if passed:
                    print(format_success_report(
                        'BF Check Mesh',
                        details,
                        next_step='Mesh passed all quality gates. Proceed to BF Run OpenFOAM, BF Run Carbonfly, or BF Run UMCF.',
                    ))
                else:
                    hints = list(quality.remediation_hints) if quality.remediation_hints else [
                        'Preview vis_set with LB Preview VisualizationSet to locate failed cells/faces in red/orange.',
                        'Refine local cell sizes or reduce snappyHexMesh boundary layers near flagged regions.',
                    ]
                    warn_cause = '; '.join(quality.warnings) if quality.warnings else 'One or more checkMesh quality thresholds failed.'
                    short_w, rep_w = format_warning_report(
                        'BF Check Mesh',
                        'checkMesh failed quality gate ({} cells, maxNonOrtho={:.1f}, maxSkew={:.2f}).'.format(
                            quality.n_cells,
                            quality.max_non_orthogonality,
                            quality.max_skewness,
                        ),
                        cause=warn_cause,
                        next_steps=hints,
                        details=details,
                    )
                    give_warning(ghenv.Component, short_w)
                    print(rep_w)
        except Exception as exc:
            emit_error(
                ghenv.Component,
                give_warning,
                'BF Check Mesh',
                exc,
                distro=distro,
                context='meshing',
            )
