# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create a volumetric or distance-based Butterfly RefinementRegion for
snappyHexMesh.
_
Accepts Rhino Box, Brep, or Mesh geometry. Inside and outside modes use the
axis-aligned bounding box by default; distance mode uses the triangulated
surface (which may be open).
-

    Args:
        _geo: A Rhino Box, Brep, or Mesh defining the refinement volume or
            surface.
        _level: Non-negative integer refinement level (for "inside" / "outside"
            mode), or a list of non-increasing refinement levels paired with
            distances_ in "distance" mode.
        _name_: Optional unique text identifier, distinct from the model and
            other refinement regions. (Default: "refinement_box").
        _mode_: Optional text selecting the snappyHexMesh refinement mode.
            Choose from:
            * inside (default)
            * outside
            * distance
        distances_: Optional list of strictly increasing distances in model
            units for "distance" mode, one per refinement level. With a single
            level, defaults to 1.0 model unit.
        _use_mesh_: Boolean to use a closed triangulated volume for "inside" or
            "outside" mode instead of its axis-aligned bounding box.
            (Default: False).

    Returns:
        report: Reports, errors, warnings, etc.
        refinement: A Butterfly RefinementRegion object ready for "BF Model"
            refinements_.
"""

ghenv.Component.Name = 'BF Refinement Region'
ghenv.Component.NickName = 'RefineRegion'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '4 :: Domain & Mesh'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from ladybug_geometry.geometry3d.mesh import Mesh3D
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_geometry:\n\t{}'.format(e))

try:
    from butterfly.refinement import RefinementRegion
    from butterfly.typing import clean_identifier, float_strictly_positive, int_positive, is_text
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.meshutil import focus_bounds
    from butterfly_grasshopper.rhinoutil import coerce_geometry
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs
    from ladybug_rhino.togeometry import to_mesh3d, to_face3d
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


def _region_mesh(geo):
    if isinstance(geo, Mesh3D):
        return geo
    if hasattr(geo, 'Faces') and hasattr(geo, 'Vertices') and hasattr(geo, 'Normals'):
        return to_mesh3d(geo)
    return Mesh3D.join_meshes([face.triangulated_mesh3d for face in to_face3d(geo)])


if all_required_inputs(ghenv.Component):
    raw_name = _name_ if _name_ else 'refinement_box'
    ident = clean_identifier(raw_name)
    mode = str(_mode_).strip().lower() if _mode_ else 'inside'
    use_mesh = bool(_use_mesh_) if _use_mesh_ is not None else False

    geo_val = coerce_geometry(_geo)
    values = list(_level) if hasattr(_level, '__iter__') and not is_text(_level) else [_level]
    lvls = [int_positive(v, 'level') for v in values]
    if not lvls or any(float(v) != level for v, level in zip(values, lvls)):
        raise ValueError('Supply whole, nonnegative refinement levels.')

    if mode == 'distance':
        dists = [float_strictly_positive(d, 'distance') for d in distances_ or [1.0]]
        if len(dists) != len(lvls):
            raise ValueError('Provide one distance per refinement level.')
        pairs = list(zip(dists, lvls))
        if any(b[0] <= a[0] or b[1] > a[1] for a, b in zip(pairs, pairs[1:])):
            raise ValueError('Use increasing distances and non-increasing refinement levels.')
        refinement = RefinementRegion.from_distance(ident, _region_mesh(geo_val), pairs)
    elif len(lvls) != 1:
        raise ValueError('Inside/outside refinement requires a single level.')
    elif use_mesh:
        refinement = RefinementRegion(ident, geometry=_region_mesh(geo_val),
                                      mode=mode, levels=((1e15, lvls[0]),))
    else:
        bbox = focus_bounds([geo_val])
        if bbox.volume <= 0:
            raise ValueError('Use a volume for inside/outside or a surface for distance.')
        refinement = RefinementRegion.from_box(
            ident,
            bbox.min_point,
            bbox.max_point,
            level=lvls[0],
            mode=mode,
        )
    refinement.display_name = raw_name

    print(refinement)
