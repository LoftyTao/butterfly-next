# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Visualize Butterfly Model, Room, or Face geometry colored by CFD boundary
condition.
_
Matches Ladybug Tools "HB Visualize by BC": outputs color-coded Rhino preview
meshes grouped by CFD boundary condition (using BoundarySurface.BC_COLORS),
wireframe outline curves, and a ladybug_display VisualizationSet for
"LB Preview VisualizationSet".
-

    Args:
        _bf_objs: A Butterfly Model, Room, Zone, or Face (BoundarySurface)
            object (or a list of them) to preview colored by boundary condition.

    Returns:
        report: Reports, errors, warnings, etc.
        walls: Colored Rhino mesh(es) for WallBC faces.
        inlets: Colored Rhino mesh(es) for VelocityInletBC and ABLInletBC faces.
        outlets: Colored Rhino mesh(es) for PressureOutletBC faces.
        openings: Colored Rhino mesh(es) for OpeningBC faces.
        symmetry: Colored Rhino mesh(es) for SymmetryBC and EmptyBC faces.
        coupled: Colored Rhino mesh(es) for CoupledThermalBC faces.
        respiration: Colored Rhino mesh(es) for HumanRespirationBC faces.
        recirculation: Colored Rhino mesh(es) for RecirculationBC faces.
        wire_frame: List of Rhino wireframe curves outlining all previewed
            faces.
        vis_set: A ladybug_display VisualizationSet grouped by CFD boundary
            condition.
"""

ghenv.Component.Name = 'BF Visualize by BC'
ghenv.Component.NickName = 'VizByBC'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '1 :: Visualize'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly_grasshopper.visutil import (
        BC_GROUP_SPECS,
        extract_faces,
        faces_by_bc_to_vis_set,
        faces_to_colored_rhino_mesh,
        faces_to_rhino_wireframe,
        group_faces_by_bc,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


if all_required_inputs(ghenv.Component):
    all_faces = extract_faces(_bf_objs)
    groups = group_faces_by_bc(all_faces)

    color_map = {spec[0]: spec[3] for spec in BC_GROUP_SPECS}

    walls = faces_to_colored_rhino_mesh(groups['walls'], color_map['walls'])
    inlets = faces_to_colored_rhino_mesh(groups['inlets'], color_map['inlets'])
    outlets = faces_to_colored_rhino_mesh(groups['outlets'], color_map['outlets'])
    openings = faces_to_colored_rhino_mesh(groups['openings'], color_map['openings'])
    symmetry = faces_to_colored_rhino_mesh(groups['symmetry'], color_map['symmetry'])
    coupled = faces_to_colored_rhino_mesh(groups['coupled'], color_map['coupled'])
    respiration = faces_to_colored_rhino_mesh(groups['respiration'], color_map['respiration'])
    recirculation = faces_to_colored_rhino_mesh(groups['recirculation'], color_map['recirculation'])

    wire_frame = faces_to_rhino_wireframe(all_faces)
    vis_set = faces_by_bc_to_vis_set(all_faces, identifier='BF_Visualize_By_BC')

    summary_parts = []
    for key, label, _, _ in BC_GROUP_SPECS:
        grp = groups.get(key, [])
        if grp:
            area_sum = sum(f.area for f in grp)
            summary_parts.append('{}={} ({:.1f} m2)'.format(label, len(grp), area_sum))
    if groups.get('other'):
        summary_parts.append('Other={}'.format(len(groups['other'])))
    print('Visualized {} face(s) by BC: {}'.format(
        len(all_faces), ', '.join(summary_parts) if summary_parts else 'none'
    ))
