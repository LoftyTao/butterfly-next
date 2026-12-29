# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Size a rectangular background mesh for a Butterfly Room or wind tunnel,
optionally refined around a geometric focus.
_
Use mesh_settings directly or edit the generated block with "BF Mesh Grading"
and "BF SnappyHexMesh Settings". Connect refinement separately to "BF Model"
refinements_. This component computes settings only; all lengths use the input
geometry units.
-

    Args:
        _domain: A Butterfly Room (adds two background cells of clearance on
            each side) or the block_mesh output of a rectangular
            "BF Wind Tunnel" or "BF BlockMesh Settings" component.
        focus_: Optional list of target Butterfly Faces, Rooms,
            RefinementRegions, or Rhino geometry (use buildings without the
            outer tunnel). The padded union of their bounding boxes receives
            uniform cells growing outward on each axis.
        cell_size_: Optional positive number for target cell width inside the
            focus region in model units. Overrides _resolution_.
        _resolution_: Optional positive integer for cell divisions across the
            shortest room side (Default: 12) or outdoor focus height
            (Default: 6). Without a focus, an existing block retains its target
            size unless a resolution is specified.
        _growth_: Optional number between 1.0 (uniform) and 2.0 for maximum
            geometric cell growth ratio per cell in outer segments (used with
            focus_). (Default: 1.15).
        _padding_: Optional non-negative number of extra target cell widths
            padding around focus_, clipped to the block bounds. (Default: 2).
        _refine_level_: Optional non-negative integer for the local
            snappyHexMesh refinement level applied to the padded focus box.
            (Default: 0, off). Connect refinement output to "BF Model"
            refinements_.
        loc_in_mesh_: Optional Rhino Point3d located inside the fluid region
            to keep. Defaults to the room interior or a point above the outdoor
            focus.

    Returns:
        report: Reports, errors, warnings, etc.
        mesh_settings: A complete snappyHexMesh MeshSettings object for
            "BF Model" mesh_settings_.
        block_mesh: The background BlockMeshSettings object for further editing
            in "BF Mesh Grading".
        loc_in_mesh: A Rhino Point3d inside the fluid domain for
            "BF SnappyHexMesh Settings" loc_in_mesh_.
        cell_size: Target cell width before local refinement in model units.
        n_cells: Resolved background cell counts [nx, ny, nz].
        refinement: Optional local RefinementRegion box for "BF Model"
            refinements_ when _refine_level_ > 0.
"""

ghenv.Component.Name = 'BF Auto Mesh'
ghenv.Component.NickName = 'AutoMesh'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '4 :: Domain & Mesh'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly.mesh import auto_mesh_settings
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.diagnostics import emit_error, format_success_report
    from butterfly_grasshopper.meshutil import block_summary, focus_bounds, mesh_point
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.fromgeometry import from_point3d
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


mesh_settings = block_mesh = loc_in_mesh = cell_size = n_cells = refinement = None
if all_required_inputs(ghenv.Component):
    try:
        settings, region = auto_mesh_settings(
            _domain, focus_bounds(focus_), cell_size_, _resolution_,
            growth=1.15 if _growth_ is None else _growth_,
            padding=2 if _padding_ is None else _padding_,
            refine_level=0 if _refine_level_ is None else _refine_level_,
            location_in_mesh=mesh_point(loc_in_mesh_),
        )
        loc_in_mesh = from_point3d(settings.snappy_hex_mesh.location_in_mesh)
        mesh_settings, refinement = settings, region
        block_mesh = settings.block_mesh
        cell_size = block_mesh.cell_size
        n_cells = list(block_mesh.resolved_n_cells)
        lines = ['Target cell width: {:.6g} model units.'.format(cell_size)]
        lines.extend(block_summary(block_mesh))
        if refinement is not None:
            lines.append('Connect auto_focus (level {}) to BF Model.refinements_.'.format(
                refinement.levels[0][1]))
        if n_cells[0] * n_cells[1] * n_cells[2] >= settings.snappy_hex_mesh.max_global_cells:
            give_warning(ghenv.Component, 'Background reaches maxGlobalCells. Increase cell_size_.')
        print(format_success_report('BF Auto Mesh', lines))
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, 'BF Auto Mesh', exc, context='mesh sizing')
