# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Visualize Butterfly Model, Room, or Face geometry colored by semantic surface
type.
_
Matches Ladybug Tools "HB Visualize by Type": outputs color-coded Rhino preview
meshes grouped by semantic CFD surface_type (using BoundarySurface.TYPE_COLORS),
wireframe outline curves, and a ladybug_display VisualizationSet for
"LB Preview VisualizationSet".
-

    Args:
        _bf_objs: A Butterfly Model, Room, Zone, or Face (BoundarySurface)
            object (or a list of them) to preview colored by semantic surface
            type.

    Returns:
        report: Reports, errors, warnings, etc.
        walls: Colored Rhino mesh(es) for Wall faces.
        floors: Colored Rhino mesh(es) for Floor faces.
        roofs: Colored Rhino mesh(es) for Roof faces.
        ground: Colored Rhino mesh(es) for Ground and Terrain faces.
        windows: Colored Rhino mesh(es) for Window and Door faces.
        inlets_outlets: Colored Rhino mesh(es) for Inlet, Outlet, Opening, and
            Symmetry faces.
        buildings: Colored Rhino mesh(es) for Building faces.
        context: Colored Rhino mesh(es) for Context and CoupledInterface faces.
        wire_frame: List of Rhino wireframe curves outlining all previewed
            faces.
        vis_set: A ladybug_display VisualizationSet grouped by semantic surface
            type.
"""

ghenv.Component.Name = 'BF Visualize by Type'
ghenv.Component.NickName = 'VizByType'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '1 :: Visualize'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly_grasshopper.visutil import (
        TYPE_GROUP_SPECS,
        extract_faces,
        faces_by_type_to_vis_set,
        faces_to_colored_rhino_mesh,
        faces_to_rhino_wireframe,
        group_faces_by_type,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


if all_required_inputs(ghenv.Component):
    all_faces = extract_faces(_bf_objs)
    groups = group_faces_by_type(all_faces)

    color_map = {spec[0]: spec[3] for spec in TYPE_GROUP_SPECS}

    walls = faces_to_colored_rhino_mesh(groups['walls'], color_map['walls'])
    floors = faces_to_colored_rhino_mesh(groups['floors'], color_map['floors'])
    roofs = faces_to_colored_rhino_mesh(groups['roofs'], color_map['roofs'])
    ground = faces_to_colored_rhino_mesh(groups['ground'], color_map['ground'])
    windows = faces_to_colored_rhino_mesh(groups['windows'], color_map['windows'])
    inlets_outlets = faces_to_colored_rhino_mesh(groups['inlets_outlets'], color_map['inlets_outlets'])
    buildings = faces_to_colored_rhino_mesh(groups['buildings'], color_map['buildings'])
    context = faces_to_colored_rhino_mesh(groups['context'], color_map['context'])

    wire_frame = faces_to_rhino_wireframe(all_faces)
    vis_set = faces_by_type_to_vis_set(all_faces, identifier='BF_Visualize_By_Type')

    summary_parts = []
    for key, label, _, _ in TYPE_GROUP_SPECS:
        grp = groups.get(key, [])
        if grp:
            area_sum = sum(f.area for f in grp)
            summary_parts.append('{}={} ({:.1f} m2)'.format(label, len(grp), area_sum))
    print('Visualized {} face(s) by Type: {}'.format(
        len(all_faces), ', '.join(summary_parts) if summary_parts else 'none'
    ))
