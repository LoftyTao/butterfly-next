# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Assign a CFD boundary condition (and optional surface or mesh properties) to
duplicated Butterfly objects without mutating upstream inputs.
_
Accepts typed BoundaryCondition objects or case-insensitive shorthand text on
_bc, and optionally targets specific patch_names_ or glob patterns inside a
Model or Room.
-

    Args:
        _bf_objs: Butterfly Face(s), Room(s), or Model object(s) to update. All
            input objects are duplicated before modification.
        _bc: A Butterfly BoundaryCondition object or shorthand text (such as
            "WallBC", "PressureOutletBC", "OpeningBC", "SymmetryBC", "Coupled",
            "Inlet", or "ABL").
        patch_names_: Optional list of patch identifiers, glob patterns (such as
            "*north*"), or Face objects selecting which faces to update. If
            omitted, all faces in _bf_objs are updated.
        surface_type_: Optional text for an updated semantic surface_type (such
            as "Inlet", "Outlet", "Opening", or "Wall").
        refine_min_: Optional non-negative integer for updated minimum
            snappyHexMesh surface refinement level.
        refine_max_: Optional integer (>= refine_min_) for updated maximum
            snappyHexMesh surface refinement level.
        n_layers_: Optional non-negative integer for updated prismatic boundary
            layer count.

    Returns:
        report: Reports, errors, warnings, etc.
        bf_objs: Updated duplicate Butterfly object(s) (unwrapped to a single
            Model or Room when a single Model/Room was supplied; list of Faces
            otherwise).
"""

ghenv.Component.Name = 'BF Set Boundary Condition'
ghenv.Component.NickName = 'SetBC'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '2 :: Organize'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

import fnmatch

try:
    from butterfly.boundarycondition import BoundaryCondition, bc_from_name
    from butterfly.face import FACE_TYPES
    from butterfly.model import Model
    from butterfly.room import Room
    from butterfly.surface import BoundarySurface
    from butterfly.typing import is_text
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
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


_TYPE_LOOKUP = {t.lower(): t for t in FACE_TYPES}
_TYPE_LOOKUP['roofceiling'] = 'Roof'


def _resolve_bc(raw_bc):
    if isinstance(raw_bc, BoundaryCondition):
        return raw_bc
    if is_text(raw_bc):
        return bc_from_name(raw_bc)
    raise TypeError(
        '_bc must be a Butterfly BoundaryCondition or shorthand string. Got {}.'.format(type(raw_bc))
    )


def _extract_patch_patterns(raw_names):
    if not raw_names:
        return []
    seq = raw_names if isinstance(raw_names, (list, tuple)) else [raw_names]
    pats = []
    for item in seq:
        if item is None:
            continue
        if isinstance(item, BoundarySurface):
            pats.append(item.identifier)
        else:
            text = str(item).strip()
            if text:
                pats.append(text)
    return pats


def _face_selected(face, patterns):
    if not patterns:
        return True
    ident_low = face.identifier.lower()
    disp_low = (face.display_name or '').lower()
    hb_low = str((face.user_data or {}).get('hb_identifier') or '').lower()
    for pat in patterns:
        p = pat.lower()
        has_glob = ('*' in p) or ('?' in p) or ('[' in p)
        if has_glob:
            if (
                fnmatch.fnmatch(ident_low, p)
                or (disp_low and fnmatch.fnmatch(disp_low, p))
                or (hb_low and fnmatch.fnmatch(hb_low, p))
            ):
                return True
        else:
            if p == ident_low or (disp_low and p == disp_low) or (hb_low and p == hb_low):
                return True
    return False


def _update_face(face, bc_template, surf_type, rmin, rmax, n_layers):
    face.boundary_condition = bc_template.duplicate()
    if surf_type is not None:
        face.surface_type = surf_type
    if rmin is not None or rmax is not None:
        cur_min, cur_max = face.refinement_level
        new_min = int(rmin) if rmin is not None else cur_min
        new_max = int(rmax) if rmax is not None else max(new_min, cur_max)
        face.refinement_level = (new_min, new_max)
    if n_layers is not None:
        face.n_surface_layers = int(n_layers)


bf_objs = []

if not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Set Boundary Condition',
        ['_bf_objs', '_bc'],
        'Connect BF Model, Room, or Face objects to _bf_objs and a BoundaryCondition (or shorthand like "Inlet", "Outlet", "Wall") to _bc.',
    ))
else:
    try:
        bc_template = _resolve_bc(_bc)
        patterns = _extract_patch_patterns(globals().get('patch_names_'))

        raw_stype = globals().get('surface_type_')
        surf_type = None
        if raw_stype is not None and str(raw_stype).strip():
            key = str(raw_stype).strip().lower()
            surf_type = _TYPE_LOOKUP.get(key, str(raw_stype).strip())

        rmin_in = globals().get('refine_min_')
        rmax_in = globals().get('refine_max_')
        nlay_in = globals().get('n_layers_')

        raw_objs = [o for o in (_bf_objs if isinstance(_bf_objs, (list, tuple)) else [_bf_objs]) if o is not None]
        updated_objs = []
        updated_ids = []
        available_ids = []

        for obj in raw_objs:
            dup = obj.duplicate()
            if isinstance(dup, Model):
                changed_set = set()
                for surf in dup.surfaces:
                    available_ids.append(surf.identifier)
                    if _face_selected(surf, patterns):
                        _update_face(surf, bc_template, surf_type, rmin_in, rmax_in, nlay_in)
                        updated_ids.append(surf.identifier)
                        changed_set.add(surf.identifier)
                # Keep duplicated Room.boundary_surfaces synchronized with model.surfaces
                if changed_set:
                    for rm in dup.rooms:
                        for rsurf in getattr(rm, 'boundary_surfaces', ()):
                            if rsurf.identifier in changed_set:
                                _update_face(rsurf, bc_template, surf_type, rmin_in, rmax_in, nlay_in)
                updated_objs.append(dup)
            elif isinstance(dup, Room):
                for surf in dup.boundary_surfaces:
                    available_ids.append(surf.identifier)
                    if _face_selected(surf, patterns):
                        _update_face(surf, bc_template, surf_type, rmin_in, rmax_in, nlay_in)
                        updated_ids.append(surf.identifier)
                updated_objs.append(dup)
            elif isinstance(dup, BoundarySurface):
                available_ids.append(dup.identifier)
                if _face_selected(dup, patterns):
                    _update_face(dup, bc_template, surf_type, rmin_in, rmax_in, nlay_in)
                    updated_ids.append(dup.identifier)
                updated_objs.append(dup)
            else:
                raise TypeError(
                    '_bf_objs entries must be Model, Room, or Face (BoundarySurface). Got {}.'.format(type(obj))
                )

        if len(updated_objs) == 1 and isinstance(updated_objs[0], (Model, Room)):
            bf_objs = updated_objs[0]
        else:
            bf_objs = updated_objs

        if not updated_ids:
            pat_str = ', '.join(patterns) if patterns else '(none)'
            short_w, rep_w = format_warning_report(
                'BF Set Boundary Condition',
                '0 faces matched patch_names_ [{}]; objects returned unchanged.'.format(pat_str),
                cause='Requested patch_names_ did not match any patch identifier, display_name, or hb_identifier in _bf_objs.',
                next_steps=[
                    'Check existing patch names listed below and update patch_names_ (exact match or glob like "*north*").',
                    'Use "BF Label Faces" or "BF Filter Faces" to discover exact patch identifiers.',
                ],
                details=[
                    'Existing patch names ({}): {}'.format(
                        len(available_ids),
                        ', '.join(available_ids[:15]) + (' ...' if len(available_ids) > 15 else ''),
                    )
                ],
            )
            give_warning(ghenv.Component, short_w)
            print(rep_w)
        else:
            print(format_success_report(
                'BF Set Boundary Condition',
                [
                    'Assigned {} to {} patch(es): {}'.format(
                        bc_template.__class__.__name__,
                        len(updated_ids),
                        ', '.join(updated_ids[:12]) + (' ...' if len(updated_ids) > 12 else ''),
                    ),
                ],
                next_step='Connect bf_objs to BF Model (to override room faces) or BF Visualize by BC / BF Validate Model.',
            ))
    except Exception as exc:
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Set Boundary Condition',
            exc,
            context='boundary condition assignment',
        )
