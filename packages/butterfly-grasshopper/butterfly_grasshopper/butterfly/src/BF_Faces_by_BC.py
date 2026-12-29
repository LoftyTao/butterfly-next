# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Separate Butterfly Face objects by CFD boundary condition category.
_
Matches Ladybug Tools "HB Faces by BC": extracts Face (BoundarySurface) objects from
Models, Rooms, Zones, or Face lists and partitions them cleanly by BoundaryCondition type.
-

    Args:
        _bf_objs: Butterfly Model, Room, Zone, and/or Face (BoundarySurface) objects.

    Returns:
        report: Reports, errors, warnings, etc.
        walls: Faces assigned a WallBC.
        inlets: Faces assigned a VelocityInletBC or ABLInletBC.
        outlets: Faces assigned a PressureOutletBC.
        openings: Faces assigned an OpeningBC.
        symmetry: Faces assigned a SymmetryBC or EmptyBC.
        coupled: Faces assigned a CoupledThermalBC.
        respiration: Faces assigned a HumanRespirationBC.
        recirculation: Faces assigned a RecirculationBC.
        other: Faces assigned any other BoundaryCondition type.
"""

ghenv.Component.Name = 'BF Faces by BC'
ghenv.Component.NickName = 'FacesByBC'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '2 :: Organize'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly_grasshopper.visutil import group_faces_by_bc
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


if all_required_inputs(ghenv.Component):
    groups = group_faces_by_bc(_bf_objs)

    walls = groups['walls']
    inlets = groups['inlets']
    outlets = groups['outlets']
    openings = groups['openings']
    symmetry = groups['symmetry']
    coupled = groups['coupled']
    respiration = groups['respiration']
    recirculation = groups['recirculation']
    other = groups['other']

    counts = {k: len(v) for k, v in groups.items() if v}
    total = sum(counts.values())
    print('Partitioned {} face(s) by BC: {}'.format(total, counts))
