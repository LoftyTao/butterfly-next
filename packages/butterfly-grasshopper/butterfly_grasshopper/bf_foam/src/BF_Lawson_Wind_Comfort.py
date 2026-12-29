# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Evaluate pedestrian wind comfort using Lawson LDDC (2001) or Dutch NEN 8100
criteria.
_
Connect a saved or live wind study to inspect annual comfort categories,
threshold exceedance percentages, or a single hourly wind field. Lists of
directional ProbeResults on an identical grid are also supported.
-

    Args:
        _probe_results: A wind study from "BF Load Probe Result" wind_results,
            a result_json path, or a list of Butterfly ProbeResults sharing an
            identical grid.
        _directions: List of wind-from azimuth angles in degrees for a list of
            ProbeResults. Leave empty when passing a wind study.
        _epw_file: File path to a site EnergyPlus Weather (.epw) file. Optional
            if the wind study already embeds an EPW path or annual wind
            statistics.
        _u_ref_: Optional positive reference CFD inlet wind speed Uref in m/s
            used to normalize amplification factors gamma = |U_i| / Uref.
            Inherited automatically for wind studies. (Default: 5.0 m/s).
        _standard_: Optional text selecting the comfort classification
            standard. Choose from:
            * lawson_lddc (default; Sitting, Standing, Strolling,
              BusinessWalking, Uncomfortable)
            * nen8100 (Dutch NEN 8100 Grades A-E)
        _name_: Optional text identifier for the result object.
            (Default: "pedestrian_wind_comfort").
        hoy_: Optional zero-based integer EPW hour index for a single hourly
            spatial wind snapshot.
        legend_par_: Optional Ladybug LegendParameters for preview coloring.
        result_name_: Optional text grid identifier when multiple grids exist
            in the wind study.
        metric_: Optional text selecting the annual display layer (overridden
            by hoy_ when supplied). Choose from:
            * category (default)
            * exceedance (first threshold of the selected standard)
            * exceed_4 / exceed_6 / exceed_8 / exceed_10 (Lawson)
            * exceed_5 (NEN 8100)
            * exceed_15 (safety threshold exceedance for both standards)

    Returns:
        report: Reports, errors, warnings, etc.
        comfort: A Butterfly WindComfortResult object.
        categories: List of comfort category strings aligned 1:1 with probe
            points.
        safety_exceeded: List of booleans flagging points exceeding the 15 m/s
            safety threshold (None for Unknown points).
        hourly_speed: List of local wind speeds in m/s for hoy_ (preserving
            missing probe positions).
        vis_set: A ladybug_display VisualizationSet for annual or hourly
            preview.
        result: Reusable Butterfly ProbeResult containing all comfort metrics.
"""

ghenv.Component.Name = 'BF Lawson Wind Comfort'
ghenv.Component.NickName = 'LawsonComfort'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '9 :: Coupling & Comfort'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from butterfly.result import WindComfortResult
    from butterfly.typing import clean_identifier
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.diagnostics import (
        emit_error, format_success_report, format_waiting_report,
    )
    from butterfly_grasshopper.resultutil import (
        WindResults, _finite, read_result_source, wind_comfort_layer, wind_weather,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


def _items(values):
    if not isinstance(values, (list, tuple)):
        values = [values]
    return [v for v in values if v is not None]


def _evaluate():
    incoming = _items(_probe_results)
    if not incoming:
        print(format_waiting_report(label, '_probe_results', 'Connect a wind index or directional probes.'))
        return
    source = read_result_source(incoming[0])
    index = source if isinstance(source, WindResults) else None
    angles = [float(a) % 360 for a in _items(_directions)]
    ref = _u_ref_
    settings = {}
    if index is not None:
        if len(incoming) != 1:
            raise ValueError('Connect one wind study at a time.')
        if angles and angles != index.directions:
            raise ValueError('The wind study already supplies its ordered directions. Disconnect _directions.')
        angles = index.directions
        settings = index.settings
        if ref is not None and abs(float(ref) - settings['reference_velocity']) > 1e-8:
            raise ValueError('The study already supplies its reference velocity. Disconnect _u_ref_.')
        ref = settings['reference_velocity']
        probes = index.probes(globals().get('result_name_'))
    else:
        if not _epw_file or not angles or not all_required_inputs(ghenv.Component):
            print(format_waiting_report(label, ['_directions', '_epw_file'],
                                        'Supply the matching azimuths and a site EPW.'))
            return
        if len(incoming) != len(angles):
            raise ValueError('Each ProbeResult must have one matching _directions angle.')
        probes = incoming
    ref = float(ref) if ref is not None else 5.0
    if not _finite(ref) or ref <= 0:
        raise ValueError('_u_ref_ must be a positive wind speed in m/s.')
    hour = globals().get('hoy_')
    weather = wind_weather(index, _epw_file, hour)
    if weather is None:
        print(format_waiting_report(label, '_epw_file', 'Connect local EPW weather for annual comfort.'))
        return
    speeds, winds, weather_label = weather
    if len(angles) == 1:
        give_warning(ghenv.Component, 'Single direction: all hours use one CFD field.')
    standard = str(_standard_ or settings.get('comfort_criteria') or 'lawson_lddc').strip().lower()
    if standard == 'nen_8100':
        standard = 'nen8100'
    factors = []
    first = None
    for probe in probes:
        if not hasattr(probe, 'points') or 'U' not in probe.fields:
            raise ValueError('Sample velocity U on every directional probe grid.')
        if first is None:
            first = probe
        elif probe.points != first.points:
            raise ValueError('All wind sectors need the same probe coordinates in the same order.')
        factors.append([v / ref for v in probe.velocity_magnitudes('U')])
    identifier = clean_identifier(_name_ or 'pedestrian_wind_comfort')
    annual = WindComfortResult.from_amplification_factors(
        identifier, first.points, angles, factors, speeds, winds, standard, first.mesh)
    local = []
    if hour is not None:
        h = int(hour)
        if h != float(hour) or not 0 <= h < len(speeds):
            raise ValueError('hoy_ must be an integer from 0 to {}.'.format(len(speeds) - 1))
        local = WindComfortResult.wind_at_hour(angles, factors, speeds[h], winds[h])
    derived, preview = wind_comfort_layer(
        annual, first, globals().get('metric_'), local, globals().get('legend_par_'))
    counts = {}
    for grade in annual.categories:
        counts[grade] = counts.get(grade, 0) + 1
    print(format_success_report(label, [
        'Standard: {} | Sectors: {} | Uref: {:.2f} m/s'.format(standard, len(angles), ref),
        'Weather: {}'.format(weather_label),
        'Comfort distribution ({} pts): {}'.format(len(first.points), counts),
        'Safety threshold exceeded: {} valid points'.format(sum(annual.safety_exceeded)),
    ], next_step='Connect vis_set to LB Preview VisualizationSet.'))
    return annual, derived, preview, local


label = 'BF Lawson Wind Comfort'
comfort = result = vis_set = None
categories, safety_exceeded, hourly_speed = [], [], []
try:
    evaluated = _evaluate()
    if evaluated is not None:
        comfort, result, vis_set, hourly_speed = evaluated
        categories = comfort.categories
        safety_exceeded = [flag if grade != 'Unknown' else None
                           for flag, grade in zip(comfort.safety_exceeded, categories)]
except Exception as exc:
    emit_error(ghenv.Component, give_warning, label, exc, context='pedestrian wind comfort')
