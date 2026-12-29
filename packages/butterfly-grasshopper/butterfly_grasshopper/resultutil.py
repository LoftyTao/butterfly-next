# coding: utf-8
"""Read saved samples and prepare aligned scalar/vector data without starting CFD."""
from __future__ import absolute_import

from butterfly.result import ProbeResult
from butterfly.resultio import (
    WindResults, _finite, field_data, read_result_source, result_catalog,
    result_points, select_result,
)


def comfort_result(source, fields, primary, legend_parameters=None):
    """Package derived fields together with their exact sample geometry and time."""
    from .visutil import add_comfort_data_sets, probe_result_to_vis_set
    available = {name: data for name, data in fields.items() if data}
    if not available:
        return None, None
    result = ProbeResult(source.identifier, source.points, available,
                         mesh=source.mesh, time_step=source.time_step)
    vis = None
    if primary in available:
        vis = probe_result_to_vis_set(result, primary, available[primary], legend_parameters)
        add_comfort_data_sets(vis, available, primary, legend_parameters)
    return result, vis


def streamline_paths(summary):
    """Yield ordered XYZ lines from saved VTK connectivity, preserving separate tracks."""
    sets = summary.get('streamline_results') or {}
    for name in sorted(sets):
        data = sets[name]
        points = data['points']
        for line in data['lines']:
            if any(i < 0 or i >= len(points) for i in line):
                raise ValueError('Invalid streamline connectivity in {}.'.format(name))
            if len(line) >= 2:
                yield [points[i] for i in line]


def wind_weather(index, epw_file, hour=None):
    """Return site-reference speeds and directions or a packed annual histogram.

    Legacy individual probes assume that EPW speed is already at their reference.
    Study indices supply site roughness and height for the log-law transformation.
    """
    import os
    from butterfly.comfort import adjust_met_wind_speed
    from butterfly.typing import is_text
    from ladybug.epw import EPW

    settings = index.settings if index is not None else {}
    epw_file = epw_file or settings.get('epw_file')
    if epw_file:
        if not is_text(epw_file) or not os.path.isfile(os.path.expandvars(epw_file)):
            raise ValueError('EPW file not found: {}'.format(epw_file))
        epw = EPW(os.path.expandvars(epw_file))
        speeds = list(epw.wind_speed.values)
        directions = list(epw.wind_direction.values)
        if settings:
            speeds = [adjust_met_wind_speed(
                float(s), settings['reference_height'], settings['roughness_z0'])
                if _finite(s) and 0 <= float(s) < 999 else None for s in speeds]
        return speeds, directions, os.path.basename(epw_file)
    if index is None or not index.weather:
        return None
    if hour is not None:
        raise ValueError('Hourly previews need _epw_file. This sample contains annual counts only.')
    weather = index.weather
    speeds, directions = [], []
    for angle, speed, count in weather['bins']:
        if (angle not in index.directions or not _finite(speed) or not 0 <= speed < 999
                or count != int(count) or count < 1 or len(speeds) + count > 8784):
            raise ValueError('Invalid sector weather statistics.')
        speeds.extend([float(speed)] * int(count))
        directions.extend([angle] * int(count))
    if not speeds or len(speeds) != weather['valid_hours']:
        raise ValueError('Incomplete sector weather statistics.')
    return speeds, directions, 'Saved wind statistics from ' + weather['source']


def wind_comfort_layer(comfort, source, metric=None, hourly=None, legend=None):
    """Create a numeric, reusable probe result and a labelled Ladybug preview."""
    from ladybug.color import Color
    from ladybug.legend import LegendParameters
    from .visutil import probe_result_to_vis_set
    lawson = comfort.standard == 'lawson_lddc'
    labels = ['Sitting', 'Standing', 'Strolling', 'BusinessWalking', 'Uncomfortable'] if lawson else list('ABCDE')
    grades = [labels.index(c) if c in labels else None for c in comfort.categories]
    fields = {'category': grades}
    for threshold, ratios in comfort.exceedance_probabilities.items():
        fields['exceed_' + str(int(float(threshold)))] = [
            None if grade is None else 100.0 * r for grade, r in zip(grades, ratios)]
    key = str(metric).strip().lower() if metric else 'category'
    if key == 'exceedance':
        key = 'exceed_4' if lawson else 'exceed_5'
    if hourly:
        key = 'hourly_speed'
        fields[key] = hourly
    if key not in fields:
        raise ValueError('Select a comfort metric from {}.'.format(', '.join(sorted(fields))))
    lp = legend.duplicate() if legend is not None else LegendParameters()
    if key == 'category':
        if lp.are_colors_default:
            lp.colors = (Color(44, 111, 173), Color(52, 174, 152), Color(240, 215, 106),
                         Color(233, 139, 74), Color(187, 52, 65))
        lp.min, lp.max, lp.segment_count = 0, 4, 5
        lp.continuous_legend = False
        lp.ordinal_dictionary = dict(enumerate(labels))
        title = 'Lawson LDDC' if lawson else 'NEN 8100'
    elif key == 'hourly_speed':
        title = 'Wind (m/s)'
    else:
        title = 'U > {} m/s (%)'.format(key.split('_')[-1])
    if lp.is_title_default:
        lp.title = title
    result = ProbeResult(comfort.identifier, source.points, fields, mesh=source.mesh)
    return result, probe_result_to_vis_set(result, key, fields[key], lp)
