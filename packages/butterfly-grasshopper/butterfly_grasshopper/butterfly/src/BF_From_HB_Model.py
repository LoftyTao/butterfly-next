# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Convert a Honeybee Model into a CFD-ready Butterfly Model in SI metres.
_
Uses face.punched_geometry so Apertures and Doors never overlap opaque host
walls, preserves Room/Face/Aperture/Shade identifier provenance for HB-Energy
and HB-Radiance coupling, and automatically converts attached Radiance
SensorGrids into decoupled post-processing ProbeCloud objects.
-

    Args:
        _hb_model: A Honeybee Model object or a file path to a .hbjson file.
        _mode_: Text selecting the target CFD study mode. Choose from:
            * indoor (default)
            * outdoor
            * umcf
        _include_shades_: Boolean to include indoor shades (indoor mode) or
            outdoor/orphaned context shades (outdoor and umcf modes).
            (Default: True).
        _operable_open_: Boolean indicating whether operable Honeybee Apertures
            are converted to bidirectional OpeningBC patches instead of WallBC
            in indoor mode. (Default: True).
        _extract_grids_: Boolean to convert Honeybee Radiance SensorGrids on the
            model into Butterfly ProbeClouds for 1:1 post-processing.
            (Default: True).

    Returns:
        report: Reports, errors, warnings, etc.
        model: A Butterfly Model normalized to SI metres.
        probe_clouds: List of ProbeCloud objects converted from Radiance
            SensorGrids.
"""

ghenv.Component.Name = 'BF From HB Model'
ghenv.Component.NickName = 'FromHBModel'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '0 :: Create'
ghenv.Component.AdditionalHelpFromDocStrings = '3'

import os

try:
    from butterfly.model import Model
    from butterfly.probe import PostProcessSettings, ProbeCloud
    from butterfly.typing import clean_identifier, is_text
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_honeybee.convert import hb_model_to_butterfly
    _HAS_BF_HB = True
except ImportError:
    _HAS_BF_HB = False

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_remark
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


def _extract_sensor_grids(hb_model):
    clouds = []
    rad_props = getattr(getattr(hb_model, 'properties', None), 'radiance', None)
    if rad_props is None:
        return clouds
    for sg in getattr(rad_props, 'sensor_grids', ()) or ():
        pts = [s.pos for s in getattr(sg, 'sensors', ()) or ()]
        if not pts:
            continue
        clouds.append(
            ProbeCloud(
                identifier=clean_identifier(sg.identifier),
                points=pts,
                fields=('U', 'p', 'T'),
                mesh=getattr(sg, 'mesh', None),
                display_name=getattr(sg, 'display_name', sg.identifier),
                user_data={'hb_sensor_grid': sg.identifier},
            )
        )
    return clouds


if all_required_inputs(ghenv.Component):
    mode = str(_mode_).strip().lower() if _mode_ else 'indoor'
    include_shades = True if _include_shades_ is None else bool(_include_shades_)
    operable_open = True if _operable_open_ is None else bool(_operable_open_)
    extract_grids = True if _extract_grids_ is None else bool(_extract_grids_)

    hb_obj = _hb_model
    if is_text(hb_obj) and os.path.isfile(hb_obj):
        from honeybee.model import Model as HBModel
        hb_obj = HBModel.from_hbjson(hb_obj)

    if _HAS_BF_HB:
        model = hb_model_to_butterfly(
            hb_obj,
            study_type=mode,
            include_shades=include_shades,
            operable_as_opening=operable_open,
            extract_sensor_grids=extract_grids,
        )
        probe_clouds = list(model.post_process.probe_clouds)
    else:
        model = Model.from_honeybee(
            hb_obj,
            mode=mode,
            include_shades=include_shades,
            operable_as_opening=operable_open,
        )
        probe_clouds = _extract_sensor_grids(hb_obj) if extract_grids else []
        if probe_clouds:
            model.post_process = PostProcessSettings(
                probe_clouds=list(model.post_process.probe_clouds) + probe_clouds,
                cutting_planes=model.post_process.cutting_planes,
                iso_surfaces=model.post_process.iso_surfaces,
                patch_samples=model.post_process.patch_samples,
                stream_lines=model.post_process.stream_lines,
            )

    msg = 'Converted HB Model "{}" -> {} ({} probe clouds).'.format(
        getattr(hb_obj, 'identifier', 'model'), model, len(probe_clouds)
    )
    give_remark(ghenv.Component, msg)
    print(msg)
