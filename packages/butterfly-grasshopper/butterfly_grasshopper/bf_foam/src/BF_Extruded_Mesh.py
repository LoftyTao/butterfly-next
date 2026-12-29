# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Build a two-dimensional structured blockMesh from a planar quadrilateral
layout.
_
Each quad face becomes one hexahedral block. Openings may use straight or
circular arc edges. The two extruded caps are created as Empty patches, and
all remaining exterior boundary edges must be named via "BF Edge Boundary".
-

    Args:
        _quads: Welded Rhino Mesh consisting of consistently wound, convex
            planar quadrilateral faces.
        _boundaries: List of named EdgeBoundary groups from "BF Edge Boundary",
            including edges around any interior holes.
        _cell_size: Positive number for target cell width along strips without
            an explicit count, in model units.
        _depth: Positive number for extrusion distance along the mesh normal in
            model units. Use the same depth when computing 2D reference areas.
        grading_: Optional list of EdgeGrading controls from "BF Edge Grading".
        tolerance_: Optional positive number for vertex-matching tolerance in
            model units. (Default: 1e-6).

    Returns:
        report: Reports, errors, warnings, etc.
        faces: List of Butterfly patch Face objects for "BF Model" faces_ and
            boundary-condition preview.
        mesh_settings: Structured MeshSettings object for "BF Model"
            mesh_settings_.
        n_cells: Total hexahedral cell count before writing the case.
"""

ghenv.Component.Name = 'BF Extruded Mesh'
ghenv.Component.NickName = 'ExtrudeMesh'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '4 :: Domain & Mesh'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly_grasshopper.diagnostics import emit_error
    from butterfly_grasshopper.extrudeutil import extrude
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

faces = []
mesh_settings = n_cells = None
if all_required_inputs(ghenv.Component):
    try:
        mesh_settings, faces = extrude(_quads, _boundaries, grading_, _depth, _cell_size, tolerance_)
        n_cells = mesh_settings.extrusion.cell_count
        print('{} blocks | {} cells | {} patches'.format(
            len(mesh_settings.extrusion.blocks), n_cells, len(faces)))
    except Exception as exc:
        emit_error(ghenv.Component, give_warning, ghenv.Component.Name, exc)
