# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create a coupled porous solid HAM region (building wall, facade, or ground)
for UMCF heat-air-moisture microclimate simulations.
_
Connect a Rhino Box, Brep, Mesh, or Butterfly Face and one or two ordered
"BF HAM Material" layers (exterior surface inward). Wire the resulting
ham_region into "BF UMCF Properties" ham_regions_ (or features_). Grass
evapotranspiration and tree canopies are configured cooperatively using
"BF UMCF Surface Props" and "BF UMCF Vegetation".
-

    Args:
        _name: Text identifier for this porous solid region (for example,
            "street", "leeward", "windward", "buildings", or "ground").
        _geo: A Rhino Box, Brep, triangulated Mesh, Butterfly Face, or
            Butterfly Room representing the solid volume or surface to extrude
            in metres.
        _materials: A list of one or two "BF HAM Material" layers ordered from
            the exterior air interface inward.
        init_temp_: Optional initial solid temperature in Celsius (or Kelvin if
            >= 150). (Default: 26.85 C / 300 K).
        init_pc_: Optional initial capillary pressure in Pa (<= 0).
            (Default: -1e7 Pa).
        albedo_: Optional shortwave surface solar albedo between 0 and 1.
            (Default: 0.3).
        emissivity_: Optional longwave surface thermal emissivity between 0
            and 1. (Default: 0.9).
        indoor_temp_: Optional interior room temperature in Celsius for
            building wall back-side boundary conditions. (Default: 20.0 C).

    Returns:
        report: Reports, errors, warnings, etc.
        ham_region: A Butterfly HAMRegion object to connect to
            "BF UMCF Properties" ham_regions_ (or features_).
"""

ghenv.Component.Name = 'BF HAM Region'
ghenv.Component.NickName = 'HAMRegion'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '6 :: UMCF Microclimate'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    import butterfly_grasshopper.hamutil as hamutil
    from butterfly_grasshopper.diagnostics import emit_error
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


ham_region = None
if all_required_inputs(ghenv.Component):
    try:
        ham_region = hamutil.region(
            _name, _geo, _materials,
            init_temp_, init_pc_, albedo_, emissivity_, indoor_temp_
        )
        print(
            'HAMRegion | {} | {} layer(s) | albedo={} | emissivity={}'.format(
                ham_region['name'],
                len(ham_region['materials']),
                ham_region['albedo'],
                ham_region['emissivity'],
            )
        )
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, ghenv.Component.Name, exc)
