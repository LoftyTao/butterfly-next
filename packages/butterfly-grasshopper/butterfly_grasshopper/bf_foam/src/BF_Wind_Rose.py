# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Configure a multi-direction pedestrian wind rose study and bin EPW wind
frequencies.
_
Connect the output model to "BF Run OpenFOAM" or "BF Run UMCF" to run a full
directional study. Unset wind inputs inherit from the input model's common ABL
speed, height, and roughness while keeping geometry and sensors in world
coordinates.
-

    Args:
        model_: Optional Butterfly Model onto which wind rose settings will be
            attached (duplicated without mutating the input).
        epw_file_: Optional file path to an EnergyPlus Weather (.epw) file for
            directional frequency binning and pedestrian wind comfort weighting.
        _n_directions_: Optional positive integer for equally spaced wind
            directions around 360 degrees (for example, 8, 12, or 16). Ignored
            when directions_ is provided. (Default: 12).
        directions_: Optional explicit list of meteorological wind-from azimuth
            angles in degrees clockwise from North [0, 360).
        _ref_speed_: Optional number for reference ABL wind speed Uref in m/s.
            (Default: 5.0 m/s).
        _ref_height_: Optional number for reference ABL height Zref in metres.
            (Default: 10.0 m).
        _z0_: Optional number for terrain aerodynamic roughness length z0 in
            metres. (Default: 0.1 m).
        _cylindrical_: Boolean to use a single cylindrical/polygonal mesh
            across all wind directions without remeshing. (Default: True).
        _criteria_: Optional text selecting the pedestrian wind comfort
            criterion. Choose from:
            * lawson_lddc (default)
            * nen_8100
            * davenport
        wind_: Optional shared wind-environment source: an OutdoorWindRecipe
            (from "BF Outdoor Wind Recipe" recipe) or an ABLInletBC (from
            "BF ABL Inlet" bc). Inherits Uref, Zref, and z0; conflicting
            values on _ref_speed_, _ref_height_, or _z0_ raise an error.

    Returns:
        report: Reports, errors, warnings, etc.
        model: Updated duplicate Butterfly Model (None if model_ was not
            connected).
        directions: List of wind azimuth angles in degrees.
        frequencies: List of EPW directional frequency fractions [0-1] per
            sector (empty if epw_file_ is not connected).
        wind_rose: A WindRoseSettings dictionary wrapped for Grasshopper.
"""

ghenv.Component.Name = 'BF Wind Rose'
ghenv.Component.NickName = 'WindRose'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '5 :: Recipes'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

import os

try:
    from ladybug.epw import EPW
except ImportError as e:
    raise ImportError('\nFailed to import ladybug:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.diagnostics import emit_error, format_warning_report
    from butterfly_grasshopper.umcfutil import set_umcf_wind_rose
    from butterfly_grasshopper.windutil import model_wind_reference, resolve_wind_rose_inputs
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import turn_off_old_tag, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

turn_off_old_tag(ghenv.Component)

model = None
directions = []
frequencies = []
wind_rose = None

try:
    supplied_wind = globals().get('wind_')
    refs = model_wind_reference(
        model_ if supplied_wind is None else None,
        globals().get('_ref_speed_'), globals().get('_ref_height_'), globals().get('_z0_'))
    resolved_wind = resolve_wind_rose_inputs(
        wind=supplied_wind, ref_speed=refs[0], ref_height=refs[1], z0=refs[2])

    if directions_:
        directions = [float(a) % 360.0 for a in directions_]
    else:
        n_dir = int(_n_directions_) if _n_directions_ is not None else 12
        if n_dir <= 0 or (_n_directions_ is not None and n_dir != float(_n_directions_)):
            raise ValueError('_n_directions_ must be a positive integer.')
        step = 360.0 / float(n_dir)
        directions = [round(i * step, 6) for i in range(n_dir)]
    if len(set(directions)) != len(directions) or any(not 0 <= a < 360 for a in directions):
        raise ValueError('Use distinct finite directions. 0 and 360 describe the same sector.')

    ref_speed = resolved_wind['reference_velocity']
    ref_height = resolved_wind['reference_height']
    z0 = resolved_wind['roughness_z0']
    use_cyl = True if _cylindrical_ is None else bool(_cylindrical_)
    criteria = str(_criteria_).strip().lower() if _criteria_ else 'lawson_lddc'
    if criteria == 'nen8100':
        criteria = 'nen_8100'

    if epw_file_:
        epw_file_ = os.path.expandvars(epw_file_)
        if not os.path.isfile(epw_file_):
            give_warning(ghenv.Component, 'EPW file not found: {}'.format(epw_file_))
        else:
            epw = EPW(epw_file_)
            w_dirs = list(epw.wind_direction.values)
            counts = [0] * len(directions)
            valid_hours = 0
            for wd, speed in zip(w_dirs, epw.wind_speed.values):
                if (wd is None or speed is None or not 0 <= float(wd) <= 360
                        or not 0 <= float(speed) < 999):
                    continue
                valid_hours += 1
                if float(speed) < 0.1:
                    continue
                ang = float(wd) % 360.0
                best_i = 0
                best_diff = 360.0
                for idx, s_ang in enumerate(directions):
                    diff = abs((ang - s_ang + 180.0) % 360.0 - 180.0)
                    if diff < best_diff:
                        best_diff = diff
                        best_i = idx
                counts[best_i] += 1
            total = float(max(1, valid_hours))
            frequencies = [round(c / total, 5) for c in counts]

    unrep = resolved_wind['unrepresented_abl_fields']
    if unrep:
        short_w, rep_w = format_warning_report(
            'BF Wind Rose',
            'WindRoseSettings inherits Uref/Zref/z0 only; extended ABLInletBC fields are not stored in wind_rose.',
            cause='ABLInletBC supplied extended parameters ({}) beyond WindRoseSettings schema fields.'.format(
                ', '.join(unrep)
            ),
            next_steps=[
                'Connect the same ABLInletBC to BF Wind Tunnel.wind_ so inlet patches preserve all extended ABL fields.',
                'Or connect BF Outdoor Wind Recipe.recipe to wind_ when only (Uref, Zref, z0) are needed.',
            ],
        )
        give_warning(ghenv.Component, short_w)
        print(rep_w)

    wind_rose = {
        'type': 'WindRoseSettings',
        'directions_deg': directions,
        'reference_velocity': ref_speed,
        'reference_height': ref_height,
        'roughness_z0': z0,
        'use_cylindrical_domain': use_cyl,
        'epw_file': str(epw_file_) if epw_file_ else None,
        'comfort_criteria': criteria,
    }

    if model_ is not None:
        model = model_.duplicate()
        set_umcf_wind_rose(model, wind_rose)

    # GH would otherwise enumerate a Python dictionary as a list of its keys.
    try:
        from Grasshopper.Kernel.Types import GH_ObjectWrapper
    except ImportError:
        pass
    else:
        wind_rose = GH_ObjectWrapper(wind_rose)

    src_label = resolved_wind['source_type'] or 'model / defaults / inputs'
    print(
        'WindRose: {} directions, Uref={:.2f} m/s @ Zref={:.2f} m, z0={:.3f} m ({}), '
        'cylindrical={}, criteria={}'.format(
            len(directions), ref_speed, ref_height, z0, src_label, use_cyl, criteria
        )
    )
except Exception as exc:
    model = None
    directions = []
    frequencies = []
    wind_rose = None
    emit_error(
        ghenv.Component,
        give_warning,
        'BF Wind Rose',
        exc,
        context='wind rose configuration',
    )
