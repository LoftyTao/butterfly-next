# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Run decoupled OpenFOAM foamPostProcess -func sampling on a solved CFD case in
WSL2.
_
Modify samplers after solving or resume a saved case without re-running CFD.
Missing or out-of-domain probe samples retain their original point indices.
-

    Args:
        _case_dir: A ButterflySolution from a direct Recipe, "BF Run OpenFOAM",
            "BF Run Carbonfly", or "BF Run UMCF". A solved case directory with
            an original BFJSON snapshot is also accepted.
        model_: Optional Butterfly Model for a case directory with no snapshot
            or multiple models. Leave empty when passing a ButterflySolution.
        samplers_: Optional independent ProbeCloud, CuttingPlane, IsoSurface,
            PatchSample, StreamLines, or PostProcessSettings objects. Overrides
            model.post_process for this sampling run without mutating the
            solver snapshot.
        _time_: Optional text selecting the OpenFOAM time directory (for
            example, "500"). Defaults to the solution's final checkpoint, or
            "latestTime" for a folder path.
        _distro_: Optional text name of the WSL2 Linux distribution. Inherited
            from ButterflySolution when connected (conflicting values raise an
            error); defaults to "Ubuntu-24.04" for folder paths.
        _stage_: Optional boolean to use native WSL2 Linux ext4 staging.
            Inherited from ButterflySolution when connected (conflicting values
            raise an error); defaults to True for folder paths.
        region_: Optional text name of a region in a multi-region foamMultiRun
            case (for example, "air" or "ground_solid").
        _run: Boolean. Set to True to execute foamPostProcess in WSL2.

    Returns:
        report: Check here to see a report of the foamPostProcess run.
        probe_results: List of Butterfly ProbeResult objects (1:1 index
            aligned).
        result_json: Path to the summary JSON file (or wind_results_<id>.json
            index for a wind study), ready for "BF Load Probe Result".
        mesh_results: List of Butterfly MeshResult objects for cutting planes,
            iso-surfaces, and sampled patches.
        streamlines: List of ordered Rhino PolylineCurve objects, one per
            streamline.
        directions: List of wind study azimuth angles in calculation order.
"""

ghenv.Component.Name = 'BF Run PostProcess'
ghenv.Component.NickName = 'RunPostProcess'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '7 :: Simulate'
ghenv.Component.AdditionalHelpFromDocStrings = '3'

import os

try:
    from butterfly.config import folders
    from butterfly.result import MeshResult, ProbeResult
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.bridge import (
        dump_temp_bfjson,
        read_json_utf8,
        run_butterfly_cli,
    )
    from butterfly_grasshopper.diagnostics import (
        emit_error,
        format_idle_report,
        format_success_report,
        format_waiting_report,
        format_warning_report,
    )
    from butterfly_grasshopper.resultutil import streamline_paths
    from butterfly_grasshopper.solution import (
        apply_independent_samplers,
        format_conflict_report,
        format_probe_summary_line,
        resolve_postprocess_inputs,
    )
    from butterfly_grasshopper.windstudy import begin_evaluation, sample_study, study_folder
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


probe_results = []
mesh_results = []
streamlines = []
directions = []
result_json = None
begin_evaluation(ghenv.Component)

# Backward compatibility: accept new port name `model_` or legacy script input `_model`
_raw_model = globals().get('model_')
if _raw_model is None:
    _raw_model = globals().get('_model')

_raw_samplers = globals().get('samplers_')
_raw_time = globals().get('_time_')
_raw_distro = globals().get('_distro_')
_raw_stage = globals().get('_stage_')
_raw_region = globals().get('region_')

if _case_dir is None or not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Run PostProcess',
        ['_case_dir', '_run'],
        'Connect solution from a Recipe or BF Run OpenFOAM / Carbonfly / UMCF to _case_dir '
        '(or wire case_dir + model_), and wire a Boolean Toggle to _run.',
    ))
elif study_folder(_case_dir):
    try:
        if not _run:
            print(format_idle_report(
                'BF Run PostProcess', 'Enable _run to sample all directions.',
                ready_summary='Wind study: {}'.format(study_folder(_case_dir))))
        else:
            batch = sample_study(ghenv.Component, _case_dir, _raw_samplers, _raw_time,
                                 _raw_model, _raw_distro, _raw_stage, _raw_region)
            if batch is None:
                print('Sampling wind directions. The results will update when complete.')
            else:
                result_json = batch['result_json']
                directions = batch['directions']
                print(format_success_report('BF Run PostProcess', [
                    'Wind study: {} directions | {} cached'.format(
                        len(directions), sum(1 for entry in batch['cases'] if entry['reused'])),
                    'Result index: {}'.format(result_json),
                ], next_step='Connect result_json to BF Load Probe Result and choose direction_.'))
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, 'BF Run PostProcess', exc, context='wind sampling')
else:
    resolved = resolve_postprocess_inputs(
        _case_dir,
        model_input=_raw_model,
        distro_input=_raw_distro,
        stage_input=_raw_stage,
        region_input=_raw_region,
        default_distro=folders.wsl_distro,
    )

    if not _run:
        if not resolved['ok']:
            if resolved['missing_model']:
                print(format_waiting_report(
                    'BF Run PostProcess',
                    'model_ (or ButterflySolution on _case_dir)',
                    'Connect solution from BF Run OpenFOAM / Carbonfly / UMCF to _case_dir, or wire a Butterfly Model to model_.',
                ))
            else:
                short_w, rep_w = format_conflict_report('BF Run PostProcess', resolved['error'])
                give_warning(ghenv.Component, short_w)
                print(rep_w)
        elif not os.path.isdir(resolved['case_dir']):
            print(format_waiting_report(
                'BF Run PostProcess',
                'solved _case_dir on disk',
                'Run BF Run OpenFOAM, BF Run Carbonfly, or BF Run UMCF with _write = True and run_ = True first, then set _run = True here.',
            ))
        else:
            _, used_indep, sampler_err = apply_independent_samplers(
                resolved['model'], _raw_samplers
            )
            if sampler_err is not None:
                short_w, rep_w = format_conflict_report('BF Run PostProcess', sampler_err)
                give_warning(ghenv.Component, short_w)
                print(rep_w)
            else:
                region_suffix = ' | region={}'.format(resolved['region']) if resolved['region'] else ''
                sampler_suffix = ' | independent samplers_' if used_indep else ''
                if resolved['source'] == 'solution':
                    sol = resolved['solution']
                    early_suffix = ' | early_stopped' if getattr(sol, 'early_stopped', False) else ''
                    ready_txt = 'Solution ready: {} | model={} | distro={} | stage={}{}{}{}'.format(
                        resolved['case_dir'],
                        getattr(resolved['model'], 'identifier', 'unnamed'),
                        resolved['distro'],
                        resolved['stage'],
                        early_suffix,
                        region_suffix,
                        sampler_suffix,
                    )
                else:
                    ready_txt = 'Case dir ready: {}{}{}'.format(
                        resolved['case_dir'], region_suffix, sampler_suffix
                    )
                print(format_idle_report(
                    'BF Run PostProcess',
                    'Set _run = True to sample probe clouds, cutting planes, and streamlines via foamPostProcess.',
                    ready_summary=ready_txt,
                ))
    else:
        if not resolved['ok']:
            short_w, rep_w = format_conflict_report('BF Run PostProcess', resolved['error'])
            give_warning(ghenv.Component, short_w)
            print(rep_w)
        elif not os.path.isdir(resolved['case_dir']):
            emit_error(
                ghenv.Component,
                give_warning,
                'BF Run PostProcess',
                'OpenFOAM case directory not found: {}'.format(resolved['case_dir']),
                distro=resolved['distro'],
                context='postprocess',
            )
        else:
            case_dir = resolved['case_dir']
            distro = resolved['distro']
            stage_enabled = resolved['stage']
            dialect = resolved['dialect']
            region_name = resolved['region']
            try:
                model, used_indep, sampler_err = apply_independent_samplers(
                    resolved['model'], _raw_samplers
                )
                if sampler_err is not None:
                    short_w, rep_w = format_conflict_report('BF Run PostProcess', sampler_err)
                    give_warning(ghenv.Component, short_w)
                    print(rep_w)
                else:
                    pp = model.post_process
                    n_queries = (
                        len(pp.probe_clouds)
                        + len(pp.cutting_planes)
                        + len(pp.iso_surfaces)
                        + len(pp.patch_samples)
                        + len(pp.stream_lines)
                    )
                    if n_queries == 0:
                        short_w, rep_w = format_warning_report(
                            'BF Run PostProcess',
                            'No probe clouds or cutting planes configured on model_ / samplers_.',
                            cause='Neither the active model post_process nor samplers_ contains any sampling geometry.',
                            next_steps=[
                                'Connect a BF Post Probe Grid or BF Cutting Plane to samplers_ (or BF Model.post_process_).',
                            ],
                        )
                        give_warning(ghenv.Component, short_w)
                        print(rep_w)
                    else:
                        bfjson_path = dump_temp_bfjson(
                            model, case_dir, name='{}_post'.format(model.identifier)
                        )
                        if region_name:
                            result_json = os.path.join(
                                case_dir, 'bf_postprocess_{}.json'.format(region_name)
                            )
                        else:
                            result_json = os.path.join(case_dir, 'bf_postprocess_result.json')
                        stage_flag = '--stage' if stage_enabled else '--no-stage'

                        cli_args = [
                            'openfoam', 'postprocess', case_dir,
                            '--model-file', bfjson_path,
                            '--dialect', dialect,
                            '--distro', distro,
                            stage_flag,
                            '--output-file', result_json,
                        ]
                        if region_name:
                            cli_args.extend(['--region', region_name])
                        selected_time = str(_raw_time).strip() if _raw_time is not None else ''
                        if not selected_time:
                            selected_time = getattr(resolved['solution'], 'result_time', None)
                        if selected_time:
                            cli_args.extend(['--time', selected_time])

                        res = run_butterfly_cli(cli_args, parse_json=False, check=False)
                        if res['returncode'] != 0:
                            result_json = None
                            emit_error(
                                ghenv.Component,
                                give_warning,
                                'BF Run PostProcess',
                                res,
                                distro=distro,
                                context='postprocess',
                            )
                        elif os.path.isfile(result_json):
                            summary = read_json_utf8(result_json)
                            cloud_lines = []
                            for cname, p_dict in sorted((summary.get('probe_results') or {}).items()):
                                if isinstance(p_dict, dict) and p_dict.get('type') == 'ProbeResult':
                                    pr_obj = ProbeResult.from_dict(p_dict)
                                    probe_results.append(pr_obj)
                                    cloud_lines.append(format_probe_summary_line(cname, pr_obj))
                            for name, data in sorted((summary.get('mesh_results') or {}).items()):
                                mesh_results.append(MeshResult.from_dict(data))
                            if summary.get('streamline_results'):
                                from Rhino.Geometry import Point3d, PolylineCurve
                                for line in streamline_paths(summary):
                                    streamlines.append(PolylineCurve([
                                        Point3d(p[0], p[1], p[2]) for p in line]))
                            summary_lines = [
                                'Sampled {} ProbeCloud(s), {} surface(s), {} streamline set(s).'.format(
                                    len(probe_results),
                                    len(summary.get('surface_results', [])),
                                    len(summary.get('streamlines', [])),
                                ),
                                'Result JSON: {}'.format(result_json),
                            ] + cloud_lines
                            print(format_success_report(
                                'BF Run PostProcess',
                                summary_lines,
                                next_step='Connect probe_results to BF Load Probe Result, BF Lawson Wind Comfort, BF Spatial UTCI, or BF Indoor Comfort.',
                            ))
                        else:
                            missing_file = result_json
                            result_json = None
                            emit_error(
                                ghenv.Component,
                                give_warning,
                                'BF Run PostProcess',
                                'PostProcess finished but summary JSON was not created: {}'.format(missing_file),
                                distro=distro,
                                context='postprocess',
                            )
            except Exception as exc:
                result_json = None
                emit_error(
                    ghenv.Component,
                    give_warning,
                    'BF Run PostProcess',
                    exc,
                    distro=distro,
                    context='postprocess',
                )
