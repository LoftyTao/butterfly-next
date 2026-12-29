# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create a unified Butterfly CFD Model ready for meshing, solving, and post-processing.
_
Matches Ladybug Tools "HB Model" UX: accepts optional rooms_ and/or faces_ (guarded by
check_all_geo_none). When both rooms_ and edited faces_ are supplied, any face in faces_
whose identifier matches a room face cleanly overrides that room face (split-modify-rejoin).
-

    Args:
        rooms_: Optional list of Butterfly Room objects (from "BF Room")
            representing enclosed indoor CFD volumes.
        faces_: Optional list of Butterfly Face (BoundarySurface) objects
            forming domain boundaries, solid obstacles, or edited room patches.
        non_room_zones_: Optional list of extra CFD Zone objects such as
            vegetation canopies or solid building and ground regions (for
            example, from "BF Deconstruct Model" non_room_zones). Indoor rooms
            belong in rooms_ only.
        refinements_: Optional list of Butterfly RefinementRegion objects for
            snappyHexMesh volumetric or distance refinement.
        mesh_settings_: Optional Butterfly MeshSettings, BlockMeshSettings, or
            SnappyHexMeshSettings object controlling meshing parameters.
        solver_settings_: Optional Butterfly SolverSettings object or simulation
            recipe (such as OutdoorWindRecipe, IndoorAirflowRecipe, or
            IndoorBuoyancyRecipe).
        post_process_: Optional Butterfly PostProcessSettings object or list of
            ProbeCloud, CuttingPlane, IsoSurface, PatchSample, or StreamLines
            objects.
        _study_type_: Optional text selecting the CFD study type. Auto-defaults
            to "indoor" when rooms_ are supplied without ABLInletBC patches,
            otherwise "outdoor". Choose from:
            * outdoor
            * indoor
            * umcf
        _name_: Optional text name for the Model. (Default: "unnamed_model").

    Returns:
        report: Reports, errors, warnings, etc.
        model: A Butterfly Model object possessing all input geometry and
            simulation settings.
"""

ghenv.Component.Name = 'BF Model'
ghenv.Component.NickName = 'Model'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '0 :: Create'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from butterfly.mesh import BlockMeshSettings, MeshSettings, SnappyHexMeshSettings
    from butterfly.model import Model
    from butterfly.probe import (
        CuttingPlane, IsoSurface, PatchSample, PostProcessSettings,
        ProbeCloud, StreamLines,
    )
    from butterfly.solver import SolverSettings
    from butterfly.typing import clean_identifier
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.diagnostics import (
        emit_error,
        format_success_report,
        format_waiting_report,
        format_warning_report,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.config import angle_tolerance, current_tolerance, units_system
    from ladybug_rhino.grasshopper import give_remark, give_warning, turn_off_old_tag
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

turn_off_old_tag(ghenv.Component)


def _clean_list(val):
    if not val:
        return []
    if not isinstance(val, (list, tuple)):
        return [val]
    return [item for item in val if item is not None]


def check_all_geo_none():
    """Return True if neither rooms_ nor faces_ contains any geometry."""
    return len(_clean_list(rooms_)) == 0 and len(_clean_list(faces_)) == 0


def _coerce_mesh_settings(item):
    if item is None:
        return None
    if isinstance(item, MeshSettings):
        return item.duplicate()
    if isinstance(item, BlockMeshSettings):
        return MeshSettings(backend='blockMesh', block_mesh=item.duplicate())
    if isinstance(item, SnappyHexMeshSettings):
        return MeshSettings(backend='snappyHexMesh', snappy_hex_mesh=item.duplicate())
    raise TypeError('Unsupported mesh_settings_ type: {}'.format(type(item)))


def _coerce_solver_settings(item):
    if item is None:
        return SolverSettings()
    if isinstance(item, SolverSettings):
        return item.duplicate()
    if hasattr(item, 'to_solver_settings'):
        return item.to_solver_settings()
    raise TypeError('Unsupported solver_settings_ type: {}'.format(type(item)))


def _coerce_post_process(items):
    if not items:
        return PostProcessSettings()
    if isinstance(items, PostProcessSettings):
        return items.duplicate()
    if not isinstance(items, (list, tuple)):
        items = [items]
    clouds, planes, isos, patches, streams = [], [], [], [], []
    for obj in items:
        if obj is None:
            continue
        if isinstance(obj, PostProcessSettings):
            clouds.extend([c.duplicate() for c in obj.probe_clouds])
            planes.extend([p.duplicate() for p in obj.cutting_planes])
            isos.extend([i.duplicate() for i in obj.iso_surfaces])
            patches.extend([p.duplicate() for p in obj.patch_samples])
            streams.extend([s.duplicate() for s in obj.stream_lines])
        elif isinstance(obj, ProbeCloud):
            clouds.append(obj.duplicate())
        elif isinstance(obj, CuttingPlane):
            planes.append(obj.duplicate())
        elif isinstance(obj, IsoSurface):
            isos.append(obj.duplicate())
        elif isinstance(obj, PatchSample):
            patches.append(obj.duplicate())
        elif isinstance(obj, StreamLines):
            streams.append(obj.duplicate())
    return PostProcessSettings(
        probe_clouds=clouds,
        cutting_planes=planes,
        iso_surfaces=isos,
        patch_samples=patches,
        stream_lines=streams,
    )


_INLET_BC_TYPES = (
    'VelocityInletBC',
    'ABLInletBC',
    'OpeningBC',
    'HumanRespirationBC',
    'RecirculationBC',
)
_OUTLET_BC_TYPES = (
    'PressureOutletBC',
    'OpeningBC',
    'RecirculationBC',
)

model = None
if check_all_geo_none():
    msg = 'Connect at least one Room (rooms_) or Face (faces_) to build a Butterfly Model.'
    give_warning(ghenv.Component, msg)
    print(format_waiting_report(
        'BF Model',
        ['rooms_', 'faces_'],
        'Connect at least one BF Room (rooms_) or BF Face / BF Wind Tunnel faces (faces_) to build a Butterfly Model.',
    ))
else:
    try:
        raw_name = str(_name_).strip() if (_name_ is not None and str(_name_).strip()) else 'unnamed_model'
        ident = clean_identifier(raw_name)
        study_type = str(_study_type_).strip().lower() if _study_type_ else None

        rooms = [r.duplicate() for r in _clean_list(rooms_)]
        faces = [f.duplicate() for f in _clean_list(faces_)]
        # Older canvases can still run this script with the original input name.
        extras = _clean_list(globals().get('non_room_zones_', globals().get('zones_')))
        room_ids = set(r.identifier for r in rooms)
        for extra in extras:
            if getattr(extra, 'role', None) == 'room':
                raise ValueError('Connect rooms to rooms_ instead of non_room_zones_.')
            if getattr(extra, 'identifier', None) in room_ids:
                raise ValueError('Room and non-room zone share identifier "{}". '
                                 'Give them distinct names.'.format(extra.identifier))
        zones = [z.duplicate() for z in extras]
        refinements = [r.duplicate() for r in _clean_list(refinements_)]

        mesh_cfg = _coerce_mesh_settings(mesh_settings_)
        had_loc = (
            mesh_cfg is not None
            and mesh_cfg.snappy_hex_mesh is not None
            and mesh_cfg.snappy_hex_mesh.location_in_mesh is not None
        )
        solver_cfg = _coerce_solver_settings(solver_settings_)
        post_cfg = _coerce_post_process(post_process_)

        model = Model.from_rooms_and_faces(
            identifier=ident,
            rooms=rooms,
            faces=faces,
            zones=zones,
            refinement_regions=refinements,
            mesh_settings=mesh_cfg,
            solver_settings=solver_cfg,
            post_process=post_cfg,
            study_type=study_type,
            units=units_system(),
            tolerance=max(current_tolerance(), 1e-6),
            angle_tolerance=angle_tolerance,
            display_name=raw_name,
        )

        notes = []
        if (
            not had_loc
            and model.mesh_settings.snappy_hex_mesh is not None
            and model.mesh_settings.snappy_hex_mesh.location_in_mesh is not None
            and rooms
        ):
            loc_note = 'Auto-injected snappyHexMesh location_in_mesh from Room: {}'.format(
                model.mesh_settings.snappy_hex_mesh.location_in_mesh
            )
            give_remark(ghenv.Component, loc_note)
            notes.append(loc_note)

        bc_counts = {}
        for surf in model.surfaces:
            bname = surf.bc_type
            bc_counts[bname] = bc_counts.get(bname, 0) + 1

        has_inlet = any(k in _INLET_BC_TYPES for k in bc_counts)
        has_outlet = any(k in _OUTLET_BC_TYPES for k in bc_counts)

        wall_temperatures = set(
            bc.temperature_k for bc in (s.boundary_condition for s in model.surfaces)
            if getattr(bc, 'temperature_k', None) is not None
        )
        has_wall_flux = any(getattr(s.boundary_condition, 'heat_flux_w_m2', None)
                            for s in model.surfaces)
        heated_cavity = (
            model.study_type == 'indoor' and rooms
            and set(bc_counts).issubset(('WallBC', 'EmptyBC'))
            and (len(wall_temperatures) >= 2 or (wall_temperatures and has_wall_flux))
            and all(hasattr(r, 'check_solid') and r.check_solid(model.tolerance) for r in rooms)
        )
        if heated_cavity:
            notes.append('Closed cavity with thermal wall conditions. Enable _buoyant_ '
                         'on BF Indoor Airflow Recipe for natural convection.')
        elif (model.study_type == 'outdoor' and model.surfaces
              and set(bc_counts) == {'WallBC'}
              and all(s.surface_type == 'Building' for s in model.surfaces)
              and model.mesh_settings.backend == 'snappyHexMesh'
              and model.mesh_settings.block_mesh is None):
            notes.append('Building geometry only. Connect model to BF Outdoor Wind Recipe.model_ '
                         'to add a wind tunnel before solving.')
        elif (model.study_type == 'umcf' and model.surfaces
              and set(bc_counts) == {'WallBC'}
              and model.mesh_settings.block_mesh is not None):
            notes.append('UMCF site geometry with domain blockMesh. Connect model to '
                         'BF UMCF Properties + BF UMCF Weather to set ABL flow and HAM coupling.')
        elif not has_inlet and not has_outlet:
            short_w, rep_w = format_warning_report(
                'BF Model',
                'No inlet or outlet boundary condition is assigned yet ({} face(s)).'.format(len(model.surfaces)),
                cause='All surfaces currently use passive/wall BCs ({}), so OpenFOAM has no driving flow boundaries.'.format(bc_counts),
                next_steps=[
                    'For outdoor wind, use "BF Outdoor Wind Recipe" on bare buildings or use "BF Wind Tunnel" to configure the domain.',
                    'For indoor airflow cases, use "BF Filter Faces" + "BF Set Boundary Condition" (with "BF HVAC Inlet" / "BF Boundary Condition") to assign inlets and outlets.',
                ],
            )
            give_warning(ghenv.Component, short_w)
            print(rep_w)
        elif not has_inlet or not has_outlet:
            missing_role = 'outlet/opening' if not has_outlet else 'inlet/opening'
            notes.append(
                '[ADVISORY] No {} BC assigned yet (BCs: {}). Add one via BF Set Boundary Condition or BF Wind Tunnel unless running closed-cavity buoyancy.'.format(
                    missing_role, bc_counts
                )
            )

        errors = model.check_all()
        if errors:
            for err in errors:
                give_warning(ghenv.Component, err)
                notes.append('[ERROR] {}'.format(err))

        summary_lines = [
            'Model: "{}" | study_type={} | units={}'.format(model.identifier, model.study_type, model.units),
            'Geometry: {} surface(s), {} room(s), {} non-room zone(s), {} refinement(s)'.format(
                len(model.surfaces), len(model.rooms), len(model.zones) - len(model.rooms),
                len(model.refinement_regions)
            ),
            'Boundary conditions: {}'.format(bc_counts),
            'Mesh: backend={} | Solver: {} ({})'.format(
                model.mesh_settings.backend, model.solver_settings.solver, model.solver_settings.dialect
            ),
        ] + notes
        print(format_success_report(
            'BF Model',
            summary_lines,
            next_step='Inspect BCs with BF Visualize by BC. Connect the model to a Recipe to solve directly, or use BF Run Mesh / BF Run OpenFOAM.',
        ))
    except Exception as exc:
        model = None
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Model',
            exc,
            context='model assembly',
        )
