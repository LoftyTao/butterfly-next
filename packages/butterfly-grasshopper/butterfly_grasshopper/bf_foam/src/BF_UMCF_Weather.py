# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Define hourly meteorological boundary forcing for UMCF microclimate simulations
from an EPW file, Ladybug data collections, or the built-in Zurich summer
reference day.
_
Connect the weather output to "BF UMCF Properties" weather_. When no external
EPW file or hourly data is connected, the component provides the 24-hour Zurich
summer reference dataset matching the official UMCF tutorials. Connect an EPW
file path (e.g. from "LB Download Weather") or hourly series from "LB Import
EPW" to simulate any location and climate.
-

    Args:
        epw_file_: Optional file path to an EnergyPlus Weather (.epw) file. When
            connected, 24-hour temperature, humidity, solar radiation, and solar
            position vectors are extracted automatically for start_day_.
        _wind_speed_: Reference wind speed Uref in m/s for the ABL inlet profile.
            (Default: 5.0 m/s).
        _wind_dir_: Meteorological wind direction in degrees clockwise from North
            (0 = North, 90 = East, 180 = South, 270 = West). (Default: 270 deg).
        temp_offset_: Optional uniform air temperature offset in K (or delta C)
            applied to the hourly ambient temperature series. (Default: 0.0 K).
        start_day_: Optional text date as "M/D" (for example, "7/21") selecting
            the 24-hour window extracted from epw_file_. (Default: "7/21").
        air_temp_: Optional scalar or 24-hour list (or Ladybug DataCollection)
            of dry-bulb air temperatures in Celsius.
        rel_humid_: Optional scalar or 24-hour list (or Ladybug DataCollection)
            of relative humidity values in percent (0-100).
        direct_rad_: Optional scalar or 24-hour list (or Ladybug DataCollection)
            of direct normal solar radiation in W/m2.
        diffuse_rad_: Optional scalar or 24-hour list (or Ladybug DataCollection)
            of diffuse horizontal solar radiation in W/m2.

    Returns:
        report: Reports, errors, warnings, etc.
        weather: A Butterfly UMCFWeather object to connect to
            "BF UMCF Properties" weather_.
"""

ghenv.Component.Name = 'BF UMCF Weather'
ghenv.Component.NickName = 'UMCFWeather'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '6 :: UMCF Microclimate'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    import butterfly_grasshopper.hamutil as hamutil
    from butterfly_grasshopper.diagnostics import emit_error
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import give_warning, turn_off_old_tag
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


turn_off_old_tag(ghenv.Component)
weather = None
try:
    weather = hamutil.weather(
        epw_file_, _wind_speed_, _wind_dir_, temp_offset_,
        start_day_, air_temp_, rel_humid_, direct_rad_, diffuse_rad_
    )
    src = weather['epw_file'] if weather['epw_file'] else 'ZurichSummer24h preset'
    print(
        'UMCFWeather | {} | Uref={} m/s @ {} deg | dT={:+.1f} K'.format(
            src, weather['wind_speed'], weather['wind_dir'], weather['temp_offset']
        )
    )
except Exception as exc:
    emit_error(ghenv.Component, give_warning, ghenv.Component.Name, exc)
