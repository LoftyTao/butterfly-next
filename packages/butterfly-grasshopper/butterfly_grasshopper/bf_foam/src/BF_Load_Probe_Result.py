# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Read a sampled probe grid, surface, streamline set, or directional wind study
result.
_
Connect a saved JSON file or case folder to switch fields and redraw previews
without re-running OpenFOAM. Missing samples retain their original indices and
are excluded from statistics and display colors.
-

    Args:
        _probe_result: A Butterfly ProbeResult or MeshResult, a saved JSON file
            path, a case folder containing one bf_postprocess_*.json, a wind
            study directory / wind_results.json, or an embedded example result.
        _field_: Optional text selecting the field to display (for example,
            "U", "Ux", "Uy", "Uz", "Uxy", "Uyz", "Uxz", "T_C" for Celsius, or
            "VAF" for velocity amplification factor). (Default: "U").
        _nan_value_: Optional numeric placeholder substituted for missing
            values in the values output only. (Default: None).
        _build_vis_: Boolean to construct a ladybug_display VisualizationSet.
            (Default: True).
        result_name_: Optional text selecting the grid, surface, or streamline
            result name (required when multiple results exist).
        legend_par_: Optional Ladybug LegendParameters to share color ranges
            across studies.
        vector_scale_: Optional positive number for arrow length per vector
            unit. Zero or blank hides arrows.
        ref_speed_: Optional positive reference wind speed in m/s for VAF
            normalization (read automatically for wind studies).
        direction_: Optional wind-from azimuth angle in degrees, or a
            directional summary keyword ("mean", "max", "min", or
            "max_direction") for aligned wind study probe grids.
        shared_scale_: Boolean to share one color scale across all wind
            directions (explicit legend min/max take priority).
            (Default: True).
        color_mode_: Optional integer controlling face-sample preview shading.
            Choose from:
            * 0 - Original flat cells (default)
            * 1 - Continuous vertex interpolation
            * 2 - Preserve measured face centers
            * 3 - Smooth edge-connected neighbors (display colors only)
        vector_spacing_: Optional minimum spacing between displayed arrows in
            metres. Zero or blank displays all non-zero arrows (vectors output
            remains complete).

    Returns:
        report: Reports, errors, warnings, etc.
        points: Native Rhino Point3d coordinates, including missing samples.
        values: Scalar values or vector magnitudes aligned 1:1 with points.
        vectors: Rhino Vector3d values (zero placeholders at invalid indices).
        mesh: Rhino analysis Mesh at the sample plane, when present.
        vis_set: A ladybug_display VisualizationSet for
            "LB Preview VisualizationSet".
        valid: List of booleans aligned 1:1 with points (False for missing or
            non-finite samples).
        result_names: List of available grid, surface, and streamline names.
        fields: List of sampled field names in the selected result.
        time_step: Sampled OpenFOAM time or iteration, when available.
        result: Selected ProbeResult or MeshResult (or scalar summary
            ProbeResult for directional statistics).
        directions: List of available wind directions in simulation order.
        selected: Selected wind azimuth angle or directional statistic name.
        governing: At each point, the first wind direction producing a maximum
            or minimum.
        wind_results: Complete WindResults index ready for
            "BF Lawson Wind Comfort".
        context: Building geometry VisualizationSet from the saved run.
        streamlines: List of ordered Rhino PolylineCurve objects for the
            selected streamline result.
"""

ghenv.Component.Name = 'BF Load Probe Result'
ghenv.Component.NickName = 'LoadProbeRes'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '8 :: Post-Process'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from ladybug_geometry.geometry3d.pointvector import Vector3D
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_geometry:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.diagnostics import (
        emit_error, format_success_report, format_waiting_report, format_warning_report,
    )
    from butterfly_grasshopper.resultutil import (
        WindResults, field_data, read_result_source, result_catalog, select_result, streamline_paths,
    )
    from butterfly_grasshopper.visutil import (
        peak_direction_vis_set, probe_result_to_vis_set, result_context_to_vis_set,
        sample_mesh, streamline_vis_set,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.fromgeometry import from_mesh3d, from_point3d, from_vector3d
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

points, values, vectors, valid = [], [], [], []
streamlines = []
tracks = None
result_names, fields = [], []
directions, governing = [], []
selected = wind_results = None
mesh = vis_set = time_step = result = context = None
label = 'BF Load Probe Result'
if _probe_result is None or not all_required_inputs(ghenv.Component):
    print(format_waiting_report(label, '_probe_result', 'Connect sampled results, JSON or a case folder.'))
else:
    try:
        source = read_result_source(_probe_result)
        ref = globals().get('ref_speed_')
        name = globals().get('result_name_')
        field_name = str(_field_).strip() if _field_ else 'U'
        if isinstance(source, WindResults):
            wind_results = source
            directions = list(source.directions)
            selected = source.select(globals().get('direction_'))
            if ref is None:
                ref = source.settings['reference_velocity']
            source = source.data(selected if selected in directions else directions[0])
        if selected in ('min', 'max', 'mean', 'max_direction'):
            result_names = sorted(source.get('probe_results') or {})
            result, raw, governing = wind_results.statistic(name, field_name, selected, ref)
            coords, vecs = result.points, []
        else:
            catalog = result_catalog(source)
            result_names = sorted(catalog)
            result = select_result(catalog, name)
            if isinstance(source, dict):
                tracks = (source.get('streamline_results') or {}).get(result.identifier)
            if tracks is not None:
                from Rhino.Geometry import Point3d, PolylineCurve
                subset = {'streamline_results': {result.identifier: tracks}}
                streamlines = [PolylineCurve([Point3d(pt[0], pt[1], pt[2]) for pt in path])
                               for path in streamline_paths(subset)]
            coords, raw, vecs = field_data(result, field_name, ref)
        fields = sorted(result.fields)
        time_step = result.time_step
        points = [from_point3d(p) for p in coords]
        valid = [v is not None for v in raw]
        clean = [v for v in raw if v is not None]
        values = [v if v is not None else _nan_value_ for v in raw]
        if vecs:
            zero = from_vector3d(Vector3D(0, 0, 0))
            vectors = [from_vector3d(v) if v is not None else zero for v in vecs]
        if result.mesh is not None:
            mesh = from_mesh3d(sample_mesh(result))
        if clean and (_build_vis_ is None or bool(_build_vis_)):
            if wind_results is not None:
                context = result_context_to_vis_set(wind_results.context)
            elif isinstance(source, dict):
                context = result_context_to_vis_set(source.get('context'))
            legend = globals().get('legend_par_')
            shared = globals().get('shared_scale_')
            if wind_results is not None and selected != 'max_direction' and (shared is None or shared):
                limits = wind_results.field_range(result.identifier, field_name, ref)
                if limits and limits[0] < limits[1]:
                    from ladybug.legend import LegendParameters
                    legend = legend.duplicate() if legend is not None else LegendParameters()
                    if legend.min is None and (legend.max is None or limits[0] < legend.max):
                        legend.min = limits[0]
                    if legend.max is None and limits[1] > legend.min:
                        legend.max = limits[1]
            if selected == 'max_direction':
                vis_set = peak_direction_vis_set(result, field_name, raw, directions, legend)
            elif tracks is not None:
                vis_set = streamline_vis_set(result, raw, tracks['lines'], field_name,
                                             legend, direction=selected)
            else:
                vis_set = probe_result_to_vis_set(
                    result, field_name, raw, legend,
                    vecs, globals().get('vector_scale_'), direction=selected,
                    color_mode=globals().get('color_mode_'),
                    vector_spacing=globals().get('vector_spacing_'))
        n_missing = len(raw) - len(clean)
        if not clean:
            give_warning(ghenv.Component, 'No valid {} samples. Check domain and units.'.format(field_name))
            print('0/{} valid samples. Missing points remain in the original order.'.format(len(raw)))
        else:
            if selected is not None:
                print('Wind: {} | directions: {}'.format(selected, directions))
            if selected == 'max_direction':
                display_stats = 'Wind from (deg) at maximum {}: {}'.format(
                    field_name, ', '.join('{:g} ({})'.format(a, clean.count(a)) for a in directions))
            else:
                display_stats = 'Range: min={:.4g}, mean={:.4g}, max={:.4g}'.format(
                    min(clean), sum(clean) / float(len(clean)), max(clean))
            print(format_success_report(label, [
                '{} | {}field {} | sampled: {}'.format(
                    result.identifier, 'time {:g} | '.format(time_step) if time_step is not None else '',
                    field_name, ', '.join(fields)),
                '{} valid, {} missing ({} total)'.format(len(clean), n_missing, len(raw)),
                display_stats,
            ], next_step='Connect vis_set to LB Preview VisualizationSet.'))
    except ValueError as exc:
        short_w, rep_w = format_warning_report(
            label, str(exc), cause='Check the selected file, result and field.',
            next_steps=['Use result_names and fields to select sampled data.'])
        give_warning(ghenv.Component, short_w)
        print(rep_w)
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, label, exc, context='loading probe result')
