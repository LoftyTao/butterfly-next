# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Configure background Cartesian hexahedral blockMesh settings.
_
Defines the outer bounding box, target isotropic cell size (or explicit nx, ny,
nz cell counts), and simpleGrading factors for OpenFOAM blockMeshDict
generation.
-

    Args:
        _min_pt: Minimum corner Rhino Point3d or (x, y, z) tuple of the
            background block in model units.
        _max_pt: Maximum corner Rhino Point3d or (x, y, z) tuple of the
            background block in model units.
        _cell_size_: Optional positive number for target background cell size
            in model units. Ignored when n_cells_ is specified. (Default: 1.0).
        n_cells_: Optional 3-item list or tuple [nx, ny, nz] of explicit
            positive cell counts.
        _grading_: Optional 3-item list or tuple [gx, gy, gz] of OpenFOAM
            simpleGrading end/start cell width ratios. (Default: [1, 1, 1]).
            For multi-segment grading, connect block_mesh to "BF Mesh Grading".

    Returns:
        report: Reports, errors, warnings, etc.
        block_mesh: A Butterfly BlockMeshSettings object.
        n_cells: Resolved background cell counts [nx, ny, nz].
"""

ghenv.Component.Name = 'BF BlockMesh Settings'
ghenv.Component.NickName = 'BlockMesh'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '4 :: Domain & Mesh'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly.mesh import BlockMeshSettings
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.meshutil import block_summary, mesh_point
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


if all_required_inputs(ghenv.Component):
    block_mesh = BlockMeshSettings(
        min_point=mesh_point(_min_pt),
        max_point=mesh_point(_max_pt),
        cell_size=1.0 if _cell_size_ is None else _cell_size_,
        n_cells=n_cells_ or None,
        grading=_grading_ or (1.0, 1.0, 1.0),
    )
    n_cells = list(block_mesh.resolved_n_cells)
    print('\n'.join(block_summary(block_mesh)))
