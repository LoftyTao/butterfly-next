# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Deconstruct a Butterfly Model into its constituent faces, rooms, non-room zones,
refinements, and simulation settings.
_
Matches Ladybug Tools "HB Deconstruct Model": unpacks a Butterfly Model so
individual patches can be filtered, inspected, reassigned boundary conditions,
or reassembled.
-

    Args:
        _model: A Butterfly Model object to deconstruct.

    Returns:
        report: Reports, errors, warnings, etc.
        faces: List of all Butterfly Face (BoundarySurface) patches in the
            model.
        rooms: List of indoor Butterfly Room objects (role == "room").
        non_room_zones: List of extra CFD Zone volumes such as vegetation
            canopies and solid regions. Connect to "BF Model" non_room_zones_
            when reassembling the model.
        refinements: List of Butterfly RefinementRegion objects.
        mesh_settings: The model's MeshSettings object.
        solver_settings: The model's SolverSettings object.
        post_process: The model's PostProcessSettings object.
"""

ghenv.Component.Name = 'BF Deconstruct Model'
ghenv.Component.NickName = 'DeconstructModel'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '2 :: Organize'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly.model import Model
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


if all_required_inputs(ghenv.Component):
    if not isinstance(_model, Model):
        raise TypeError('Expected Butterfly Model. Got {}.'.format(type(_model)))

    faces = list(_model.surfaces)
    rooms = list(_model.rooms)
    non_room_zones = [z for z in _model.zones if z.role != 'room']
    zones = non_room_zones  # Output name on older Grasshopper definitions.
    refinements = list(_model.refinement_regions)
    mesh_settings = _model.mesh_settings
    solver_settings = _model.solver_settings
    post_process = _model.post_process

    n_probes = (
        len(post_process.probe_clouds)
        + len(post_process.cutting_planes)
        + len(post_process.iso_surfaces)
        + len(post_process.patch_samples)
        + len(post_process.stream_lines)
    )
    print(
        'Model "{}" [study={}, units={}]: {} face(s), {} room(s), {} non-room zone(s), '
        '{} refinement(s), {} post-sampler(s).'.format(
            _model.identifier,
            _model.study_type,
            _model.units,
            len(faces),
            len(rooms),
            len(non_room_zones),
            len(refinements),
            n_probes,
        )
    )
