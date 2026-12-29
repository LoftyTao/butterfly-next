# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create Butterfly Face (BoundarySurface) objects from Rhino Brep, Surface, or
Mesh geometry.
_
Matches Ladybug Tools "HB Face" conventions: accepts list inputs paired via
longest_list, automatically infers Wall/Floor/Roof from face normals when
_type_ is omitted, accepts typed BoundaryCondition objects or string shorthands
on _bc_, and guarantees unique OpenFOAM-safe patch identifiers.
-

    Args:
        _geo: A Rhino Brep, Surface, Extrusion, Box, or Mesh (or a list of them)
            to convert into Butterfly Face (BoundarySurface) objects.
        _name_: Optional text name (or list paired via longest_list) for the
            OpenFOAM patch identifier(s). If omitted, unique identifiers are
            auto-generated so multiple "BF Face" components never collide.
        _type_: Optional text (or list paired via longest_list) for the semantic
            face type. Auto-inferred from each face's outward normal (Roof,
            Floor, or Wall) when omitted. Choose from:
            * Wall
            * Floor
            * Roof
            * Ground
            * Window
            * Door
            * Inlet
            * Outlet
            * Opening
            * Symmetry
            * Terrain
            * Building
            * Context
            * CoupledInterface
        _bc_: Optional Butterfly BoundaryCondition object or shorthand text (or
            list paired via longest_list). Common shorthands include:
            * Wall (default; no-slip WallBC)
            * Inlet
            * ABL
            * Outlet
            * Opening
            * Symmetry
            * Empty
            * Coupled
        _refine_min_: Optional non-negative integer for minimum snappyHexMesh
            surface refinement level. (Default: 0).
        _refine_max_: Optional non-negative integer for maximum snappyHexMesh
            surface refinement level. (Default: 0).
        _n_layers_: Optional non-negative integer for the number of prismatic
            boundary layers grown on these faces. (Default: 0).
        _as_mesh_: Boolean to preserve Rhino Mesh inputs as a single Mesh3D Face
            instead of splitting them into individual planar Face3Ds.
            (Default: False).

    Returns:
        report: Reports, errors, warnings, etc.
        faces: List of Butterfly Face (BoundarySurface) objects.
"""

ghenv.Component.Name = 'BF Face'
ghenv.Component.NickName = 'Face'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '0 :: Create'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from ladybug_geometry.geometry3d.face import Face3D
    from ladybug_geometry.geometry3d.mesh import Mesh3D
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_geometry:\n\t{}'.format(e))

try:
    from butterfly.boundarycondition import BoundaryCondition, WallBC, bc_from_name
    from butterfly.face import FACE_TYPES, Face, infer_surface_type_from_normal
    from butterfly.typing import clean_and_id_string, clean_identifier, is_text
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import (
        all_required_inputs,
        document_counter,
        give_warning,
        longest_list,
        wrap_output,
    )
    from ladybug_rhino.togeometry import to_face3d, to_mesh3d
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
    from butterfly_grasshopper.rhinoutil import coerce_geometry, coerce_mesh
except ImportError:
    def coerce_geometry(x):
        return x

    def coerce_mesh(x):
        return x


_FACE_TYPE_LOOKUP = {t.lower(): t for t in FACE_TYPES}
_FACE_TYPE_LOOKUP['roofceiling'] = 'Roof'


def _normalize_list(val):
    if val is None:
        return []
    if isinstance(val, (list, tuple)):
        return [v for v in val if v is not None]
    return [val]


def _resolve_surface_type(raw_type, lb_geo):
    if raw_type is not None and str(raw_type).strip():
        key = str(raw_type).strip().lower()
        if key in _FACE_TYPE_LOOKUP:
            return _FACE_TYPE_LOOKUP[key]
        return str(raw_type).strip()
    if isinstance(lb_geo, Face3D):
        return infer_surface_type_from_normal(lb_geo.normal)
    return 'Building'


def _resolve_bc(raw_bc):
    if raw_bc is None:
        return WallBC(no_slip=True)
    if isinstance(raw_bc, BoundaryCondition):
        return raw_bc.duplicate()
    if is_text(raw_bc):
        return bc_from_name(raw_bc)
    raise TypeError(
        '_bc_ entries must be BoundaryCondition objects or BC shorthand strings. '
        'Got {}.'.format(type(raw_bc))
    )


def _next_default_base_name():
    try:
        cnt = document_counter('bf_face_count')
        return clean_and_id_string('Face_{}'.format(cnt))
    except Exception:
        return clean_and_id_string('Face')


def _reserve_unique_id(candidate, used_ids):
    ident = clean_identifier(candidate)
    if ident not in used_ids:
        used_ids.add(ident)
        return ident
    idx = 1
    while True:
        suffix = '_{}'.format(idx)
        trimmed = ident[: 64 - len(suffix)] + suffix
        if trimmed not in used_ids:
            used_ids.add(trimmed)
            return trimmed
        idx += 1


faces = []

if not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Face',
        '_geo',
        'Connect Rhino Brep, Surface, Box, Extrusion, or Mesh geometry to _geo.',
    ))
else:
    try:
        geo_inputs = [g for g in (_geo if isinstance(_geo, (list, tuple)) else [_geo]) if g is not None]
        names_in = _normalize_list(_name_)
        types_in = _normalize_list(_type_)
        bcs_in = _normalize_list(_bc_)

        rmin = int(_refine_min_) if _refine_min_ is not None else 0
        rmax = int(_refine_max_) if _refine_max_ is not None else max(rmin, 0)
        if rmax < rmin:
            give_warning(
                ghenv.Component,
                'BF Face: _refine_max_ ({}) < _refine_min_ ({}); clamped _refine_max_ to {}.'.format(
                    rmax, rmin, rmin
                ),
            )
            rmax = rmin
        n_layers = int(_n_layers_) if _n_layers_ is not None else 0
        as_mesh = bool(_as_mesh_) if _as_mesh_ is not None else False

        used_ids = set()
        type_counts = {}
        bc_counts = {}

        for j, raw_item in enumerate(geo_inputs):
            item = coerce_geometry(raw_item)
            if item is None:
                continue

            if isinstance(item, (Face3D, Mesh3D)):
                lb_geos = [item]
            elif as_mesh:
                lb_geos = [to_mesh3d(coerce_mesh(item))]
            else:
                lb_geos = list(to_face3d(item))

            if not lb_geos:
                continue

            if not names_in:
                base_display = _next_default_base_name()
                base_id = base_display
            else:
                chosen_name = str(longest_list(names_in, j)).strip()
                if len(names_in) != len(geo_inputs) and len(geo_inputs) > 1:
                    base_display = '{}_{}'.format(chosen_name, j)
                else:
                    base_display = chosen_name
                base_id = clean_identifier(base_display)

            raw_type = longest_list(types_in, j) if types_in else None
            raw_bc = longest_list(bcs_in, j) if bcs_in else None

            for sub_idx, lb_geo in enumerate(lb_geos):
                if len(lb_geos) == 1:
                    cand_id = base_id
                    disp_name = base_display
                else:
                    cand_id = '{}_{}'.format(base_id, sub_idx)
                    disp_name = '{}_{}'.format(base_display, sub_idx)

                ident = _reserve_unique_id(cand_id, used_ids)
                surf_type = _resolve_surface_type(raw_type, lb_geo)
                bc_obj = _resolve_bc(raw_bc)

                bf_face = Face(
                    identifier=ident,
                    geometry=lb_geo,
                    boundary_condition=bc_obj,
                    surface_type=surf_type,
                    refinement_level=(rmin, rmax),
                    n_surface_layers=n_layers,
                    display_name=disp_name,
                )
                faces.append(bf_face)
                type_counts[surf_type] = type_counts.get(surf_type, 0) + 1
                bc_name = bc_obj.__class__.__name__
                bc_counts[bc_name] = bc_counts.get(bc_name, 0) + 1

        if not faces:
            short_w, rep_w = format_warning_report(
                'BF Face',
                'No valid Butterfly Faces were created from _geo.',
                cause='Input _geo contained only empty/null items or unsupported geometry.',
                next_steps=[
                    'Connect valid Rhino Brep, Surface, Box, Extrusion, or Mesh geometry to _geo.',
                ],
            )
            give_warning(ghenv.Component, short_w)
            print(rep_w)
        else:
            print(format_success_report(
                'BF Face',
                [
                    'Created {} Butterfly Face object(s) | types: {} | BCs: {}'.format(
                        len(faces), type_counts, bc_counts
                    ),
                    'Patch IDs: {}'.format(
                        ', '.join(f.identifier for f in faces[:12]) + (' ...' if len(faces) > 12 else '')
                    ),
                ],
                next_step='Connect faces to BF Model.faces_, BF Room._geo, or BF Wind Tunnel._faces.',
            ))

        if len(faces) > 100:
            try:
                faces = wrap_output(faces)
            except Exception:
                pass
    except Exception as exc:
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Face',
            exc,
            context='face creation',
        )
