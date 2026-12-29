# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create a porous building or soil material layer for UMCF heat-air-moisture (HAM)
coupled urban microclimate simulations.
_
Connect one or two material layers (ordered from exterior surface inward) to a
"BF HAM Region" component. Standard UMCF porous models automatically populate
reference dry density, heat capacity, and thermal conductivity when left blank.
-

    Args:
        _name: Text identifier for this material cellZone (for example, "brick",
            "soil", "buildings_layer1", or "ground_layer2").
        _model_: Text or integer selecting a UMCF buildingMaterialModel preset.
            Choose from the following options:
            * 0 - Hamstad5Brick (default; rho=1600, cp=1000, k=0.682)
            * 1 - Soil (rho=1150, cp=650, k=1.5)
            * 2 - Hamstad5Insulation (rho=73.9, cp=1000, k=0.034)
            * 3 - HamstadConcrete (rho=1980, cp=820, k=1.35)
            * 4 - Concrete (rho=2300, cp=880, k=1.6)
            * 5 - Asphalt (rho=2100, cp=920, k=0.75)
            * 6 - Wood (rho=550, cp=1600, k=0.14)
            * 7 - Plaster (rho=1400, cp=1000, k=0.5)
        _thickness_: Number for the thickness of this material layer in metres.
            (Default: 0.1 m).
        n_layers_: Optional positive integer for the number of mesh layers across
            the material thickness. (Default: 6).
        exp_ratio_: Optional positive number for the layer thickness expansion ratio
            away from the air-solid interface. (Default: 1.2).
        density_: Optional dry bulk density in kg/m3. Overrides the model preset.
        capacity_: Optional dry specific heat capacity in J/(kg*K). Overrides the
            model preset.
        conductivity_: Optional dry thermal conductivity in W/(m*K). Overrides the
            model preset.
        moisture_: Optional linear moisture-dependent thermal conductivity slope
            lambda2 in W/(m*K). (Default: 0.0).

    Returns:
        report: Reports, errors, warnings, etc.
        material: A Butterfly HAM material layer (HAMMaterialLayer) ready to be
            connected to the "BF HAM Region" _materials input.
"""

ghenv.Component.Name = 'BF HAM Material'
ghenv.Component.NickName = 'HAMMaterial'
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
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


material = None
if all_required_inputs(ghenv.Component):
    try:
        material = hamutil.material(
            _name, _model_, _thickness_, n_layers_, exp_ratio_,
            density_, capacity_, conductivity_, moisture_
        )
        print(
            'HAMMaterial | {} ({}) | t={} m | rho={} kg/m3 | k={} W/(m*K)'.format(
                material['zone'], material['model'], material['thickness'],
                material['density'], material['conductivity']
            )
        )
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, ghenv.Component.Name, exc)
