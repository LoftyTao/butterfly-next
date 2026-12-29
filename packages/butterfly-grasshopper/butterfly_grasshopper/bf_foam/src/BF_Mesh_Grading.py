# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Adjust the cell count and per-axis grading of a rectangular background block.
_
Leave an axis input empty to keep its existing grading. Supply either a single
end/start cell width ratio or a list of positive segment triples
(length_weight, cell_weight, end_start_ratio) ordered from minimum to maximum
coordinate. Each set of weights is normalized separately. For example, two
panel lines "1 2 4" and "2 3 1" expand from the minimum side over one third of
the length, then remain uniform over the remaining two thirds.
-

    Args:
        _block_mesh: A rectangular BlockMeshSettings object from
            "BF Auto Mesh", "BF BlockMesh Settings", or "BF Wind Tunnel". The
            upstream object is not mutated.
        x_: Optional X-axis grading ratio or list of positive segment triples
            (as numbers or panel text lines).
        y_: Optional Y-axis grading ratio or list of positive segment triples.
            A ratio below 1 produces smaller cells near the maximum end.
        z_: Optional Z-axis grading ratio or list of positive segment triples.
            A ratio above 1 produces smaller cells near the ground.
        n_cells_: Optional list of three positive integers [nx, ny, nz]. Each
            segment must receive at least one cell after rounding.

    Returns:
        report: Reports, errors, warnings, etc.
        block_mesh: Edited BlockMeshSettings object for
            "BF SnappyHexMesh Settings" or standalone blockMesh.
        n_cells: Resolved cell counts [nx, ny, nz].
        x_edges: Cell boundary coordinates along X in model units before
            snapping (omitted if nx > 100000).
        y_edges: Cell boundary coordinates along Y in model units before
            snapping (omitted if ny > 100000).
        z_edges: Cell boundary coordinates along Z in model units before
            snapping (omitted if nz > 100000).
"""

ghenv.Component.Name = 'BF Mesh Grading'
ghenv.Component.NickName = 'MeshGrading'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '4 :: Domain & Mesh'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly_grasshopper.diagnostics import emit_error, format_success_report
    from butterfly_grasshopper.meshutil import block_summary, graded_block
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


block_mesh = n_cells = x_edges = y_edges = z_edges = None
if all_required_inputs(ghenv.Component):
    try:
        block = graded_block(_block_mesh, x_, y_, z_, n_cells_)
        lines = block_summary(block)
        coordinates = []
        for i, count in enumerate(block.resolved_n_cells):
            if count > 100000:
                lines.append('{} exceeds 100000 cells. Axis preview omitted.'.format('XYZ'[i]))
                coordinates.append(None)
                continue
            edges = block.axis_edges(i)
            widths = [b - a for a, b in zip(edges, edges[1:])]
            lines.append('{} cell widths: {:.5g} to {:.5g}'.format(
                'XYZ'[i], min(widths), max(widths)))
            coordinates.append(edges)
        block_mesh = block
        n_cells = list(block_mesh.resolved_n_cells)
        x_edges, y_edges, z_edges = coordinates
        print(format_success_report('BF Mesh Grading', lines))
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, 'BF Mesh Grading', exc, context='block grading')
