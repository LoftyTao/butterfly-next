# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create a Butterfly CFD Room from a closed Rhino solid OR a list of Butterfly Face objects.
_
Unifies top-down solid room creation (auto-exploding closed Breps/Boxes/Meshes into
normal-classified Wall/Floor/Roof faces) and bottom-up face assembly (wrapping pre-built
BF Face objects with custom HVAC/CO2/Opening BCs) into a validated CFD Room carrying an
interior location_in_mesh point for snappyHexMesh.
-

    Args:
        _geo: Closed Rhino Brep, Box, Extrusion, or Mesh solid(s), or a list of
            Butterfly Face (BoundarySurface) objects enclosing a room volume.
        _name_: Optional text base name for the Room. If omitted, a unique name
            (such as "Room_1") is auto-generated.
        _bc_: Optional Butterfly BoundaryCondition object or shorthand text
            (such as "Wall" or "Coupled") applied to solid-derived faces.
            Ignored when _geo already contains Butterfly Face objects.
            (Default: WallBC(no_slip=True)).
        _roof_angle_: Number for the angle from horizontal in degrees [0-90]
            below which upward or downward solid faces are classified as Roof or
            Floor instead of Wall. (Default: 60.0 deg).
        heat_source_w_: Optional number for room total sensible heat gain
            metadata in W. Note that the standard OpenFOAM writer does not
            create a volumetric source from this value.
        heat_source_w_m3_: Optional number for room sensible heat density
            metadata in W/m3. Note that the standard OpenFOAM writer does not
            turn this into a heat source.
        porosity_: Optional number for room void fraction metadata in (0, 1].
            Does not create a porous resistance model in the standard OpenFOAM
            writer.
        loc_in_mesh_: Optional Rhino Point3d overriding the auto-computed
            interior location_point for snappyHexMesh and cellZone selection.
        _refine_min_: Optional non-negative integer for minimum snappyHexMesh
            refinement level on solid-derived faces. (Default: 0).
        _refine_max_: Optional non-negative integer for maximum snappyHexMesh
            refinement level on solid-derived faces. (Default: 0).
        _n_layers_: Optional non-negative integer for prismatic boundary layer
            count on solid-derived faces. (Default: 0).

    Returns:
        report: Reports, errors, warnings, etc.
        room: A Butterfly Room object (or list of Rooms when multiple solids are
            supplied).
        faces: Enclosing Butterfly Face (BoundarySurface) objects for the
            room(s).
        loc_in_mesh: Interior Rhino Point3d (or list) ready for
            "BF SnappyHexMesh Settings".
"""

ghenv.Component.Name = 'BF Room'
ghenv.Component.NickName = 'Room'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '0 :: Create'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from ladybug_geometry.geometry3d.face import Face3D
    from ladybug_geometry.geometry3d.pointvector import Point3D
    from ladybug_geometry.geometry3d.polyface import Polyface3D
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_geometry:\n\t{}'.format(e))

try:
    from butterfly.boundarycondition import BoundaryCondition, bc_from_name
    from butterfly.room import Room
    from butterfly.surface import BoundarySurface
    from butterfly.typing import clean_and_id_string, clean_identifier, is_text
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from ladybug_rhino.config import current_tolerance
    from ladybug_rhino.fromgeometry import from_point3d
    from ladybug_rhino.grasshopper import (
        all_required_inputs,
        document_counter,
        give_warning,
    )
    from ladybug_rhino.togeometry import to_face3d, to_point3d, to_polyface3d
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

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
    from butterfly_grasshopper.rhinoutil import coerce_geometry, coerce_point
except ImportError:
    def coerce_geometry(x):
        return x
    def coerce_point(x):
        return x


def _coerce_opt_pt(pt):
    pt = coerce_point(pt)
    if pt is None:
        return None
    if isinstance(pt, Point3D):
        return pt
    if isinstance(pt, (list, tuple)) and len(pt) == 3:
        return Point3D(float(pt[0]), float(pt[1]), float(pt[2]))
    return to_point3d(pt)


def _coerce_bc_spec(raw_bc):
    if raw_bc is None:
        return None
    if isinstance(raw_bc, BoundaryCondition):
        return raw_bc.duplicate()
    if is_text(raw_bc):
        return bc_from_name(raw_bc)
    raise TypeError(
        '_bc_ must be a BoundaryCondition or shorthand string. Got {}.'.format(type(raw_bc))
    )


def _default_room_name():
    try:
        return 'Room_{}'.format(document_counter('bf_room_count'))
    except Exception:
        return clean_and_id_string('Room')


room = None
faces = []
loc_in_mesh = None

if not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Room',
        '_geo',
        'Connect a closed Rhino Brep/Box/Mesh solid (or enclosing BF Face objects) to _geo.',
    ))
else:
    try:
        raw_items = [
            coerce_geometry(g)
            for g in (_geo if isinstance(_geo, (list, tuple)) else [_geo])
            if g is not None
        ]
        if not raw_items:
            short_w, rep_w = format_warning_report(
                'BF Room',
                '_geo contains no valid solid or Butterfly Face objects.',
                cause='Input _geo was empty or null.',
                next_steps=['Connect a closed Rhino Brep/Box/Mesh solid or >= 4 enclosing BF Faces to _geo.'],
            )
            give_warning(ghenv.Component, short_w)
            print(rep_w)
        else:
            tol = max(current_tolerance(), 1e-6)
            _roof_in = globals().get('_roof_angle_')
            roof_angle = float(_roof_in) if _roof_in is not None else 60.0
            floor_angle = 180.0 - roof_angle
            bc_spec = _coerce_bc_spec(globals().get('_bc_'))

            _hw_in = globals().get('heat_source_w_')
            _hwm3_in = globals().get('heat_source_w_m3_')
            _por_in = globals().get('porosity_')
            _loc_in = globals().get('loc_in_mesh_')
            _rmin_in = globals().get('_refine_min_')
            _rmax_in = globals().get('_refine_max_')
            _nlay_in = globals().get('_n_layers_')

            heat_w = float(_hw_in) if _hw_in is not None else None
            heat_w_m3 = float(_hwm3_in) if _hwm3_in is not None else None
            porosity = float(_por_in) if _por_in is not None else None
            loc_override = _coerce_opt_pt(_loc_in)
            rmin = int(_rmin_in) if _rmin_in is not None else 0
            rmax = int(_rmax_in) if _rmax_in is not None else max(rmin, 0)
            n_layers = int(_nlay_in) if _nlay_in is not None else 0

            base_name_raw = str(_name_).strip() if _name_ is not None and str(_name_).strip() else None

            rooms_built = []
            # Mode A: list of BF Face (BoundarySurface) or Face3D objects -> single Room.from_faces
            if all(isinstance(item, (BoundarySurface, Face3D)) for item in raw_items):
                disp = base_name_raw if base_name_raw else _default_room_name()
                ident = clean_identifier(disp)
                dup_items = [
                    item.duplicate() if isinstance(item, BoundarySurface) else item
                    for item in raw_items
                ]
                rm = Room.from_faces(
                    identifier=ident,
                    faces=dup_items,
                    boundary_condition=bc_spec,
                    heat_source_w=heat_w,
                    heat_source_w_m3=heat_w_m3,
                    porosity=porosity,
                    location_point=loc_override,
                    refinement_level=(rmin, rmax),
                    n_surface_layers=n_layers,
                    tolerance=tol,
                    display_name=disp,
                )
                rooms_built.append(rm)
            else:
                # Mode B: one or more closed Rhino Brep / Box / Mesh solids (or Polyface3D)
                for idx, solid_geo in enumerate(raw_items):
                    if base_name_raw:
                        disp = base_name_raw if len(raw_items) == 1 else '{}_{}'.format(base_name_raw, idx)
                    else:
                        disp = _default_room_name()
                    ident = clean_identifier(disp)

                    if isinstance(solid_geo, Polyface3D):
                        pf = solid_geo
                    else:
                        try:
                            pf = to_polyface3d(solid_geo)
                        except Exception:
                            f3ds = to_face3d(solid_geo)
                            pf = Polyface3D.from_faces(f3ds, tol)

                    rm = Room.from_polyface3d(
                        identifier=ident,
                        polyface=pf,
                        roof_angle=roof_angle,
                        floor_angle=floor_angle,
                        boundary_condition=bc_spec,
                        refinement_level=(rmin, rmax),
                        n_surface_layers=n_layers,
                        heat_source_w=heat_w,
                        heat_source_w_m3=heat_w_m3,
                        porosity=porosity,
                        location_point=loc_override,
                        display_name=disp,
                    )
                    rooms_built.append(rm)

            loc_pts = []
            summary_lines = []
            for rm in rooms_built:
                n_faces = len(rm.boundary_surfaces)
                is_closed = rm.check_solid(tolerance=tol, raise_exception=False)
                if n_faces < 4 or not is_closed:
                    reason = (
                        'Only {} face(s) supplied (a closed 3D room requires at least 4 enclosing faces).'.format(n_faces)
                        if n_faces < 4 else
                        'Room faces do not form a watertight closed solid within tolerance {}.'.format(tol)
                    )
                    short_w, rep_w = format_warning_report(
                        'BF Room',
                        'Room "{}" is not a closed watertight solid ({} face(s)).'.format(rm.display_name, n_faces),
                        cause=reason,
                        next_steps=[
                            'Verify the input Brep/Mesh is closed in Rhino (use ShowEdges / Cap / Join).',
                            'When assembling from BF Faces, wire all enclosing walls, floor, and ceiling (>= 4 faces).',
                            'Check interior loc_in_mesh_ and run BF Validate Model (_check_watertight_ = True) before meshing.',
                        ],
                    )
                    give_warning(ghenv.Component, short_w)
                    print(rep_w)

                faces.extend(rm.boundary_surfaces)
                loc_pts.append(from_point3d(rm.location_point) if rm.location_point is not None else None)
                loc_str = (
                    '({:.3f}, {:.3f}, {:.3f})'.format(
                        rm.location_point.x, rm.location_point.y, rm.location_point.z
                    )
                    if rm.location_point is not None else 'None'
                )
                summary_lines.append(
                    'Room "{}" | closed={} | {} faces | vol={:.5g} m3 | floor={:.5g} m2 | loc_in_mesh={}'.format(
                        rm.identifier, is_closed, n_faces, rm.volume, rm.floor_area, loc_str
                    )
                )

            if len(rooms_built) == 1:
                room = rooms_built[0]
                loc_in_mesh = loc_pts[0]
            else:
                room = rooms_built
                loc_in_mesh = loc_pts

            print(format_success_report(
                'BF Room',
                summary_lines,
                next_step='Connect room to BF Model.rooms_ (or use BF Filter Faces + BF Set Boundary Condition to assign inlets/outlets).',
            ))
    except Exception as exc:
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Room',
            exc,
            context='room creation',
        )
