# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create an Atmospheric Boundary Layer (ABL) logarithmic wind profile inlet
boundary condition.
_
Follows Richards & Hoxey (1993) and Yang et al. (2009) ABL profiles, translating
cleanly to OpenFOAM atmBoundaryLayerInletVelocity, atmBoundaryLayerInletK, and
atmBoundaryLayerInletEpsilon / atmBoundaryLayerInletOmega.
-

    Args:
        _wind_speed_: Number for the reference wind speed Uref in m/s at
            _ref_height_. (Default: 5.0 m/s).
        _wind_dir_: Number for the meteorological wind-from direction in degrees
            clockwise from North (0 = North, 90 = East, 180 = South, 270 = West),
            or a Rhino Vector3d representing the flow direction.
            (Default: 270.0 deg, wind from West flowing along +X).
        _ref_height_: Number for the reference measurement height Zref in metres.
            (Default: 10.0 m).
        _z0_: Number for the terrain aerodynamic roughness length z0 in metres.
            Typical values:
            * 0.03 - Open flat terrain
            * 0.10 - Rough open terrain (default)
            * 0.50 - Suburban / low-density urban
            * 1.00 - Dense urban center
        _ground_z_: Number for the ground plane Z elevation in metres.
            (Default: 0.0 m).
        _temp_c_: Number for the ambient outdoor air temperature in degrees
            Celsius. (Default: 20.0 C).
        _humidity_: Optional number for the ambient specific humidity ratio w
            in kg_v/kg_a.
        _c1_: Number for the Yang et al. turbulent kinetic energy (TKE) profile
            constant C1. (Default: 0.0).
        _c2_: Number for the Yang et al. turbulent kinetic energy (TKE) profile
            constant C2. (Default: 1.0).

    Returns:
        report: Reports, errors, warnings, etc.
        bc: A Butterfly ABLInletBC object ready for "BF Face" or
            "BF Set Boundary Condition".
        flow_vector: A unit Rhino Vector3d indicating the wind flow direction.
"""

ghenv.Component.Name = 'BF ABL Inlet'
ghenv.Component.NickName = 'ABLInlet'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '0 :: Create'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from ladybug_geometry.geometry3d.pointvector import Vector3D
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_geometry:\n\t{}'.format(e))

try:
    from butterfly.boundarycondition import ABLInletBC
    from butterfly.mesh import wind_direction_to_flow_vector
    from butterfly.typing import is_text
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import turn_off_old_tag
    from ladybug_rhino.togeometry import to_vector3d
    from ladybug_rhino.fromgeometry import from_vector3d
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.rhinoutil import coerce_vector
except ImportError:
    def coerce_vector(x):
        return x

turn_off_old_tag(ghenv.Component)

if _wind_dir_ is None:
    fvec = wind_direction_to_flow_vector(270.0)
elif isinstance(_wind_dir_, (int, float)) or is_text(_wind_dir_):
    fvec = wind_direction_to_flow_vector(float(_wind_dir_))
else:
    wd = coerce_vector(_wind_dir_)
    if isinstance(wd, Vector3D):
        fvec = wd.normalize()
    elif isinstance(wd, (list, tuple)) and len(wd) == 3:
        fvec = Vector3D(float(wd[0]), float(wd[1]), float(wd[2])).normalize()
    else:
        fvec = to_vector3d(wd).normalize()

temp_k = (float(_temp_c_) + 273.15) if _temp_c_ is not None else 293.15

bc = ABLInletBC(
    reference_velocity=float(_wind_speed_) if _wind_speed_ is not None else 5.0,
    reference_height=float(_ref_height_) if _ref_height_ is not None else 10.0,
    roughness_z0=float(_z0_) if _z0_ is not None else 0.1,
    ground_z=float(_ground_z_) if _ground_z_ is not None else 0.0,
    flow_direction=fvec,
    temperature_k=temp_k,
    c1=float(_c1_) if _c1_ is not None else 0.0,
    c2=float(_c2_) if _c2_ is not None else 1.0,
    humidity_ratio=float(_humidity_) if _humidity_ is not None else None,
)

flow_vector = from_vector3d(bc.flow_direction)
print(bc)
