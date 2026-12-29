# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Configure UMCF porous tree and canopy vegetation properties (LAD, Cd,
simplifiedVegetation, and calcLAI).
_
Attaches a named VegetationFeature entry to constant/vegetationProperties on a
Butterfly Model and optionally creates a porous vegetation Zone with LAD/Cd
metadata. Works cooperatively with both single-region OpenFOAM v13
urbanMicroclimate and coupled multi-region bfUrbanHAM (automatically generating
the trees cellZone, 0/air/LAD, vegetation radiation region, and calcLAI step).
-

    Args:
        model_: Optional Butterfly Model to apply the canopy to immediately.
            Leave empty when wiring feature into "BF UMCF Properties"
            features_.
        _name_: Optional text identifier for the vegetation canopy feature.
            (Default: "trees").
        _patches_: Optional list of patch or cellZone names, Butterfly Faces,
            or Rooms associated with this vegetation feature.
            (Default: ["trees"]).
        _height_: Optional positive number for canopy height in metres.
            (Default: 6.0 m).
        _lai_: Optional number for dimensionless Leaf Area Index (LAI).
            (Default: 3.0).
        _lad_: Optional number for volumetric Leaf Area Density (LAD) in m2/m3
            used by calcLAI and porous drag modeling. Defaults to
            _lai_ / _height_.
        _cd_: Optional number for aerodynamic canopy drag coefficient Cd.
            (Default: 0.2).
        _moisture_: Optional number between 0 and 1 for canopy moisture
            availability in evapotranspiration. (Default: 0.8).
        _kc_: Optional number for Beer-Lambert shortwave extinction coefficient
            kc used by calcLAI. (Default: 0.6).
        canopy_geo_: Optional Rhino Box, Brep, or Mesh defining the porous
            vegetation canopy Zone volume (and trees.stl for coupled district
            simulations).
        _solar_flux_: Optional number for incident shortwave solar irradiance
            in W/m2 on the vegetation patches. When > 0, registers a
            SolarLoadEntry so vegetationSourceModel transpiration activates.

    Returns:
        report: Reports, errors, warnings, etc.
        model: Updated duplicate Butterfly Model when model_ is connected,
            otherwise None.
        veg_zone: Created Butterfly Zone (None if canopy_geo_ was not
            supplied).
        feature: A UMCFFeature object ready for "BF UMCF Properties" features_.
"""

ghenv.Component.Name = 'BF UMCF Vegetation'
ghenv.Component.NickName = 'UMCFVeg'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '6 :: UMCF Microclimate'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from ladybug_geometry.geometry3d.mesh import Mesh3D
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_geometry:\n\t{}'.format(e))

try:
    from butterfly.geometry import BoundingBox3D
    from butterfly.typing import clean_identifier
    from butterfly.zone import Zone
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.umcfutil import UMCFFeature, patch_identifiers, with_umcf_features
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import turn_off_old_tag
    from ladybug_rhino.togeometry import to_face3d, to_mesh3d
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.rhinoutil import coerce_geometry
except ImportError:
    def coerce_geometry(x):
        return x


turn_off_old_tag(ghenv.Component)

source_model = globals().get('model_', globals().get('_model'))
feat_name = clean_identifier(_name_ or 'trees')
patches = patch_identifiers(_patches_) or (feat_name,)
height = float(_height_) if _height_ is not None else 6.0
lai = float(_lai_) if _lai_ is not None else 3.0
lad = float(_lad_) if _lad_ is not None else (lai / max(height, 1e-3))
cd = float(_cd_) if _cd_ is not None else 0.2
moisture = float(_moisture_) if _moisture_ is not None else 0.8
kc = float(_kc_) if _kc_ is not None else 0.6
_sf_in = globals().get('_solar_flux_')
solar_flux = float(_sf_in) if _sf_in is not None else None

veg_zone = None
if canopy_geo_ is not None:
    canopy_geo = coerce_geometry(canopy_geo_)
    faces = None
    user_data = {}
    if isinstance(canopy_geo, Mesh3D):
        bbox = BoundingBox3D(canopy_geo.min, canopy_geo.max)
        user_data['canopy_mesh'] = canopy_geo.to_dict()
    elif type(canopy_geo).__name__ == 'Mesh':
        m3d = to_mesh3d(canopy_geo)
        bbox = BoundingBox3D(m3d.min, m3d.max)
        user_data['canopy_mesh'] = m3d.to_dict()
    else:
        if hasattr(canopy_geo, 'vertices') and hasattr(canopy_geo, 'normal'):
            faces = [canopy_geo]
        else:
            faces = to_face3d(canopy_geo)
        pts = [pt for f in faces for pt in f.vertices]
        bbox = BoundingBox3D.from_points(pts)
    veg_zone = Zone(
        identifier=feat_name,
        role='vegetation_canopy',
        faces=faces,
        bounding_box=bbox,
        porosity=max(0.05, min(0.99, 1.0 - 0.1 * lad)),
        darcy_coeff=(cd * lad, cd * lad, cd * lad),
        display_name=_name_ or feat_name,
        user_data=user_data or None,
    )

feature = UMCFFeature(
    'canopy', patches, _name_, height=height, lai=lai, lad=lad, cd=cd,
    moisture=moisture, kc=kc, veg_zone=veg_zone, solar_flux=solar_flux,
)
model = None
if source_model is not None:
    model = with_umcf_features(source_model, [feature])
    if veg_zone is not None:
        veg_zone = model.zones[-1].duplicate()
print(feature)
