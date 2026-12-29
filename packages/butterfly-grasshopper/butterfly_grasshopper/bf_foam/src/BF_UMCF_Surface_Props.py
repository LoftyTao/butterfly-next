# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create a reusable UMCF surface property assignment for "BF UMCF Properties"
features_.
_
Populates local OpenFOAM v13 urbanMicroclimate constant/*Properties entries
(waterSurfaceProperties, grassProperties, soilMaterialProperties, and
solarLoadProperties) and optional multi-region HAM material metadata on
Butterfly Faces or Models.
-

    Args:
        model_: Optional Butterfly Model to apply the feature to immediately.
            Leave empty to assemble multiple feature outputs in parallel.
        _patches: List of Butterfly Face (BoundarySurface) objects or patch
            identifier strings receiving these UMCF land-cover properties.
        _land_cover_: Optional text selecting the land-cover class. Choose
            from:
            * grass (default)
            * water
            * soil
            * solar_load
            * building
            * pavement
        _name_: Optional unique text identifier for the feature. Auto-generated
            names never overwrite existing entries.
        _temp_c_: Optional number for water surface temperature in degrees
            Celsius (for "water"). (Default: 20.0 C).
        _depth_: Optional positive number for water depth in metres ("water")
            or HAM layer thickness ("building" / "pavement"). (Default: 1.0 m
            for water, 0.3 m for HAM).
        _humidity_: Optional number for equilibrium water specific humidity
            ratio w in kg_v/kg_a (for "water"). (Default: 0.014).
        _grass_height_: Optional positive number for grass blade height in
            metres (for "grass"). (Default: 0.1 m).
        _lai_: Optional number for grass Leaf Area Index (for "grass").
            (Default: 2.0).
        _moisture_: Optional number between 0 and 1 for soil moisture
            availability (for "grass" or "soil"). (Default: 0.5).
        _soil_type_: Optional text soil classification label (for "soil").
            (Default: "loam").
        _solar_flux_: Optional number (or list matching _patches) for mapped
            shortwave irradiance in W/m2 (for "solar_load").
            (Default: 400.0 W/m2).
        _ham_model_: Optional text name for a HAM buildingMaterialModel preset
            (for example, "AsphaltConcrete", "Hamstad2Concrete", or "Soil").

    Returns:
        report: Reports, errors, warnings, etc.
        model: Updated duplicate Butterfly Model when model_ is connected,
            otherwise None.
        feature: A UMCFFeature object ready for "BF UMCF Properties" features_.
"""

ghenv.Component.Name = 'BF UMCF Surface Props'
ghenv.Component.NickName = 'UMCFSurfProps'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '6 :: UMCF Microclimate'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly_grasshopper.umcfutil import UMCFFeature, with_umcf_features
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


model = None
feature = None
if all_required_inputs(ghenv.Component):
    feature = UMCFFeature(
        _land_cover_ or 'grass', _patches, _name_,
        temp_k=(float(_temp_c_) + 273.15) if _temp_c_ is not None else 293.15,
        depth=float(_depth_) if _depth_ is not None else None,
        humidity_ratio=float(_humidity_) if _humidity_ is not None else 0.014,
        grass_height=float(_grass_height_) if _grass_height_ is not None else 0.1,
        lai=float(_lai_) if _lai_ is not None else 2.0,
        moisture=float(_moisture_) if _moisture_ is not None else None,
        soil_type=str(_soil_type_) if _soil_type_ else 'loam',
        solar_flux=_solar_flux_,
        ham_model=str(_ham_model_) if _ham_model_ else None,
    )

    source_model = globals().get('model_', globals().get('_model'))
    if source_model is not None:
        model = with_umcf_features(source_model, [feature])
    print(feature)
