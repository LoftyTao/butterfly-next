# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Separate Butterfly Face objects by semantic surface type.
_
Matches Ladybug Tools "HB Faces by Type": extracts Face (BoundarySurface) objects from
Models, Rooms, Zones, or Face lists and partitions them cleanly by semantic surface_type.
-

    Args:
        _bf_objs: Butterfly Model, Room, Zone, and/or Face (BoundarySurface) objects.

    Returns:
        report: Reports, errors, warnings, etc.
        walls: Faces with surface_type "Wall".
        floors: Faces with surface_type "Floor".
        roofs: Faces with surface_type "Roof".
        ground: Faces with surface_type "Ground" or "Terrain".
        windows: Faces with surface_type "Window" or "Door".
        inlets_outlets: Faces with surface_type "Inlet", "Outlet", "Opening",
            or "Symmetry".
        buildings: Faces with surface_type "Building".
        context: Faces with surface_type "Context" or "CoupledInterface".
"""

ghenv.Component.Name = 'BF Faces by Type'
ghenv.Component.NickName = 'FacesByType'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '2 :: Organize'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly_grasshopper.visutil import group_faces_by_type
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


if all_required_inputs(ghenv.Component):
    groups = group_faces_by_type(_bf_objs)

    walls = groups['walls']
    floors = groups['floors']
    roofs = groups['roofs']
    ground = groups['ground']
    windows = groups['windows']
    inlets_outlets = groups['inlets_outlets']
    buildings = groups['buildings']
    context = groups['context']

    counts = {k: len(v) for k, v in groups.items() if v}
    total = sum(counts.values())
    print('Partitioned {} face(s) by Type: {}'.format(total, counts))
