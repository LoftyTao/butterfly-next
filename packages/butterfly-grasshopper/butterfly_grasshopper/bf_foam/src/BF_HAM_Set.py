# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create or apply a reusable UMCF Heat-Air-Moisture (HAM) construction set
(LBT ConstructionSet pattern) to Butterfly Rooms, Faces, or Models.
_
Eliminates duplicate geometry wiring for coupled bfUrbanHAM simulations:
- Leave objs_ empty to emit a reusable HAMSet ready for "BF UMCF Properties"
  ham_set_ (or features_), automatically deriving coupled building and ground
  solid regions from the Butterfly Model geometry.
- Connect Butterfly Room(s), Face(s), or a Model to objs_ to embed the HAMSet
  (or surface HAMConstruction) directly onto their properties.umcf with
  hierarchical override precedence (Face > Room > Model).
-

    Args:
        objs_: Optional list of Butterfly Room, Face, or Model objects to apply
            this HAMSet onto (returns duplicated copies without mutating
            upstream objects). Leave empty to emit a standalone HAMSet.
        _preset_: Optional text or integer selecting a built-in UMCF-HAM
            construction set preset. Choose from:
            * 0 - UrbanDistrict (default; brick+insulation wall, concrete+soil ground)
            * 1 - StreetCanyon (0.09 m brick wall, brick+soil street)
            * 2 - GrassCanyon (0.09 m brick wall, 2.0 m porous soil street)
            * 3 - InsulatedConcrete (concrete+insulation wall, asphalt+soil ground)
            * 4 - TimberDistrict (wood+insulation wall, concrete+soil ground)
        wall_mats_: Optional list of 1 or 2 "BF HAM Material" layers (exterior
            inward) overriding the building wall/facade HAM construction.
        roof_mats_: Optional list of 1 or 2 "BF HAM Material" layers overriding
            the building roof HAM construction (inherits wall when empty).
        ground_mats_: Optional list of 1 or 2 "BF HAM Material" layers
            overriding the urban ground/street HAM construction.
        wall_albedo_: Optional shortwave solar albedo (0-1) for building walls
            and roofs.
        ground_albedo_: Optional shortwave solar albedo (0-1) for ground and
            street surfaces.
        emissivity_: Optional longwave thermal emissivity (0-1) applied to the
            constructions in this set.
        init_temp_: Optional initial solid temperature in Celsius (or Kelvin if
            >= 150). (Default: 26.85 C / 300 K).
        indoor_temp_: Optional interior room air temperature in Celsius for
            building wall back-side boundary conditions. (Default: preset).
        _name_: Optional OpenFOAM-safe identifier for this HAMSet.

    Returns:
        report: Reports, errors, warnings, etc.
        ham_set: A Butterfly HAMSet object ready for "BF UMCF Properties"
            ham_set_ (or features_).
        objs: Updated duplicate Butterfly Room, Face, or Model object(s) when
            objs_ is connected, otherwise None.
"""

ghenv.Component.Name = 'BF HAM Set'
ghenv.Component.NickName = 'HAMSet'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '6 :: UMCF Microclimate'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    import butterfly_grasshopper.hamutil as hamutil
    from butterfly_grasshopper.diagnostics import emit_error
    from butterfly_grasshopper.umcfutil import apply_ham_to_objects
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import give_warning, turn_off_old_tag
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


turn_off_old_tag(ghenv.Component)

ham_set = None
objs = None

try:
    ham_set = hamutil.ham_set(
        preset=globals().get('_preset_'),
        wall_mats=globals().get('wall_mats_'),
        roof_mats=globals().get('roof_mats_'),
        ground_mats=globals().get('ground_mats_'),
        wall_albedo=globals().get('wall_albedo_'),
        ground_albedo=globals().get('ground_albedo_'),
        emissivity=globals().get('emissivity_'),
        init_temp=globals().get('init_temp_'),
        indoor_temp=globals().get('indoor_temp_'),
        name=globals().get('_name_'),
    )

    raw_objs = globals().get('objs_')
    clean_objs = []
    if raw_objs is not None:
        if isinstance(raw_objs, (list, tuple)):
            clean_objs = [o for o in raw_objs if o is not None]
        else:
            clean_objs = [raw_objs]

    if clean_objs:
        updated = apply_ham_to_objects(
            clean_objs,
            ham_set,
            indoor_temp_c=globals().get('indoor_temp_'),
        )
        objs = updated[0] if len(updated) == 1 else updated
        print('{} -> applied to {} object(s).'.format(ham_set, len(updated)))
    else:
        print(str(ham_set))
except Exception as exc:
    emit_error(ghenv.Component, give_warning, ghenv.Component.Name, exc)
