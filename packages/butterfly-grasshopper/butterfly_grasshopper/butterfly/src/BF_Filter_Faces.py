# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Filter Butterfly Faces by name/glob pattern, boundary condition type, surface
type, normal direction, or attribute value.
_
Supports split-modify-rejoin CFD workflows by returning both matched and
unmatched face lists plus matched patch_names ready for "BF Set Boundary
Condition", "BF UMCF Surface Props", or "BF Apply HB Radiance". Multiple
entries inside a single filter combine with OR; distinct filter criteria combine
with AND.
-

    Args:
        _bf_objs: Butterfly Model, Room, Zone, and/or Face (BoundarySurface)
            objects to filter.
        name_pattern_: Optional list of case-insensitive substrings or glob
            patterns (for example, "*south*" or "window_*") matched against
            identifier, display_name, and user_data["hb_identifier"].
        bc_type_: Optional list of BoundaryCondition class names or shorthands
            (for example, "WallBC", "OpeningBC", "inlet", "outlet", "abl", or
            "symmetry").
        surface_type_: Optional list of semantic surface types (for example,
            "Wall", "Window", "Ground", or "Roof").
        normal_dir_: Optional target outward normal as a Rhino Vector3d,
            (x, y, z) tuple, or directional text such as "N"/"North",
            "S"/"South", "E"/"East", "W"/"West", "Up"/"Down", "+X", "-X",
            "+Y", "-Y", "+Z", or "-Z".
        _angle_tol_: Number for maximum angular deviation in degrees when
            matching normal_dir_. (Default: 30.0 deg).
        attribute_: Optional text for a nested attribute dot-path (for example,
            "n_surface_layers", "properties.umcf.land_cover", or
            "boundary_condition.temperature_k").
        attr_value_: Optional text for a case-insensitive target value or
            substring matched against attribute_.

    Returns:
        report: Reports, errors, warnings, etc.
        matched: List of matching Butterfly Face (BoundarySurface) objects.
        unmatched: Complementary list of non-matching Face objects.
        patch_names: List of OpenFOAM patch identifier strings for matched
            faces.
"""

ghenv.Component.Name = 'BF Filter Faces'
ghenv.Component.NickName = 'FilterFaces'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '2 :: Organize'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

import fnmatch
import math

try:
    from ladybug_geometry.geometry3d.pointvector import Vector3D
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_geometry:\n\t{}'.format(e))

try:
    from butterfly.search import get_attr_nested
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
    from butterfly_grasshopper.visutil import extract_faces
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs, give_warning
    from ladybug_rhino.togeometry import to_vector3d
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.rhinoutil import coerce_vector
except ImportError:
    def coerce_vector(x):
        return x


_CARDINAL_VECTORS = {
    'n': Vector3D(0.0, 1.0, 0.0),
    'north': Vector3D(0.0, 1.0, 0.0),
    '+y': Vector3D(0.0, 1.0, 0.0),
    'y': Vector3D(0.0, 1.0, 0.0),
    's': Vector3D(0.0, -1.0, 0.0),
    'south': Vector3D(0.0, -1.0, 0.0),
    '-y': Vector3D(0.0, -1.0, 0.0),
    'e': Vector3D(1.0, 0.0, 0.0),
    'east': Vector3D(1.0, 0.0, 0.0),
    '+x': Vector3D(1.0, 0.0, 0.0),
    'x': Vector3D(1.0, 0.0, 0.0),
    'w': Vector3D(-1.0, 0.0, 0.0),
    'west': Vector3D(-1.0, 0.0, 0.0),
    '-x': Vector3D(-1.0, 0.0, 0.0),
    'up': Vector3D(0.0, 0.0, 1.0),
    'top': Vector3D(0.0, 0.0, 1.0),
    '+z': Vector3D(0.0, 0.0, 1.0),
    'z': Vector3D(0.0, 0.0, 1.0),
    'down': Vector3D(0.0, 0.0, -1.0),
    'bottom': Vector3D(0.0, 0.0, -1.0),
    '-z': Vector3D(0.0, 0.0, -1.0),
}

_BC_ALIASES = {
    'wall': ('wallbc',),
    'wallbc': ('wallbc',),
    'inlet': ('velocityinletbc', 'ablinletbc'),
    'velocityinlet': ('velocityinletbc',),
    'velocityinletbc': ('velocityinletbc',),
    'abl': ('ablinletbc',),
    'ablinlet': ('ablinletbc',),
    'ablinletbc': ('ablinletbc',),
    'outlet': ('pressureoutletbc',),
    'pressureoutlet': ('pressureoutletbc',),
    'pressureoutletbc': ('pressureoutletbc',),
    'opening': ('openingbc',),
    'openingbc': ('openingbc',),
    'symmetry': ('symmetrybc', 'emptybc'),
    'symmetrybc': ('symmetrybc',),
    'empty': ('emptybc',),
    'emptybc': ('emptybc',),
    'coupled': ('coupledthermalbc',),
    'coupledthermal': ('coupledthermalbc',),
    'coupledthermalbc': ('coupledthermalbc',),
    'respiration': ('humanrespirationbc',),
    'humanrespiration': ('humanrespirationbc',),
    'humanrespirationbc': ('humanrespirationbc',),
    'recirculation': ('recirculationbc',),
    'recirculationbc': ('recirculationbc',),
}


def _clean_str_list(val):
    if not val:
        return []
    seq = val if isinstance(val, (list, tuple)) else [val]
    return [str(v).strip() for v in seq if v is not None and str(v).strip()]


def _parse_normal_dir(val):
    if val is None:
        return None
    if is_text(val):
        key = val.strip().lower().replace(' ', '')
        if key in _CARDINAL_VECTORS:
            return _CARDINAL_VECTORS[key]
        raise ValueError(
            'Unrecognized normal_dir_ string {!r}. Use N/S/E/W/Up/Down or +X/-X/+Y/-Y/+Z/-Z.'.format(val)
        )
    vec_raw = coerce_vector(val)
    if isinstance(vec_raw, Vector3D):
        vec = vec_raw
    elif isinstance(vec_raw, (list, tuple)) and len(vec_raw) == 3:
        vec = Vector3D(float(vec_raw[0]), float(vec_raw[1]), float(vec_raw[2]))
    else:
        vec = to_vector3d(vec_raw)
    if vec.magnitude <= 0.0:
        raise ValueError('normal_dir_ vector cannot have zero length.')
    return vec.normalize()


def _matches_name(face, patterns):
    candidates = [face.identifier.lower()]
    if face.display_name:
        candidates.append(str(face.display_name).lower())
    hb_id = (face.user_data or {}).get('hb_identifier')
    if hb_id:
        candidates.append(str(hb_id).lower())
    for pat in patterns:
        p = pat.lower()
        has_glob = ('*' in p) or ('?' in p) or ('[' in p)
        for text in candidates:
            if has_glob:
                if fnmatch.fnmatch(text, p):
                    return True
            elif p in text:
                return True
    return False


matched = []
unmatched = []
patch_names = []

if not all_required_inputs(ghenv.Component):
    print(format_waiting_report(
        'BF Filter Faces',
        '_bf_objs',
        'Connect a BF Model, BF Room, or BF Face list to _bf_objs.',
    ))
else:
    try:
        all_faces = extract_faces(_bf_objs)
        name_pats = _clean_str_list(globals().get('name_pattern_'))
        bc_filters_raw = _clean_str_list(globals().get('bc_type_'))
        stype_filters = set(s.lower() for s in _clean_str_list(globals().get('surface_type_')))

        bc_allowed = set()
        for raw_bc in bc_filters_raw:
            norm = raw_bc.lower().replace(' ', '').replace('_', '').replace('-', '')
            if norm in _BC_ALIASES:
                bc_allowed.update(_BC_ALIASES[norm])
            else:
                bc_allowed.add(norm)

        target_normal = _parse_normal_dir(globals().get('normal_dir_'))
        ang_tol_in = globals().get('_angle_tol_')
        angle_tol = float(ang_tol_in) if ang_tol_in is not None else 30.0
        cos_thresh = math.cos(math.radians(max(0.0, min(180.0, angle_tol))))

        attr_path_raw = globals().get('attribute_')
        attr_path = str(attr_path_raw).strip() if (attr_path_raw is not None and str(attr_path_raw).strip()) else None
        attr_val_raw = globals().get('attr_value_')
        attr_val_str = str(attr_val_raw).strip().lower() if (attr_val_raw is not None and str(attr_val_raw).strip()) else None

        for face in all_faces:
            ok = True
            if ok and name_pats:
                ok = _matches_name(face, name_pats)
            if ok and bc_allowed:
                ok = face.bc_type.lower() in bc_allowed
            if ok and stype_filters:
                ok = face.surface_type.lower() in stype_filters
            if ok and target_normal is not None:
                fn = face.normal
                if fn.magnitude > 0.0:
                    fn_unit = fn.normalize()
                    dot = fn_unit.x * target_normal.x + fn_unit.y * target_normal.y + fn_unit.z * target_normal.z
                    ok = (dot >= cos_thresh - 1e-9)
                else:
                    ok = False
            if ok and attr_path is not None:
                got = str(get_attr_nested(face, attr_path)).strip().lower()
                if attr_val_str is not None:
                    ok = (attr_val_str == got) or (attr_val_str in got)
                else:
                    ok = got not in ('none', 'n/a', '')

            if ok:
                matched.append(face)
            else:
                unmatched.append(face)

        patch_names = [f.identifier for f in matched]
        if not matched:
            avail_names = [f.identifier for f in all_faces]
            avail_bcs = sorted(set(f.bc_type for f in all_faces))
            avail_types = sorted(set(f.surface_type for f in all_faces))
            short_w, rep_w = format_warning_report(
                'BF Filter Faces',
                '0 of {} face(s) matched the active filter criteria.'.format(len(all_faces)),
                cause='No input faces simultaneously satisfied all active filter criteria (filters combine with AND).',
                next_steps=[
                    'Compare your filter inputs against the available patch names, BC types, and surface types listed below.',
                    'Use "BF Label Faces" to inspect patch identifiers and normals visually in Rhino.',
                ],
                details=[
                    'Available patch names ({}): {}'.format(
                        len(avail_names),
                        ', '.join(avail_names[:12]) + (' ...' if len(avail_names) > 12 else ''),
                    ),
                    'Available BC types: {}'.format(', '.join(avail_bcs) if avail_bcs else '(none)'),
                    'Available surface types: {}'.format(', '.join(avail_types) if avail_types else '(none)'),
                ],
            )
            give_warning(ghenv.Component, short_w)
            print(rep_w)
        else:
            print(format_success_report(
                'BF Filter Faces',
                [
                    'Matched {} / {} face(s) ({} unmatched).'.format(len(matched), len(all_faces), len(unmatched)),
                    'Matched patch IDs: {}'.format(
                        ', '.join(patch_names[:12]) + (' ...' if len(patch_names) > 12 else '')
                    ),
                ],
                next_step='Connect matched (or patch_names) to BF Set Boundary Condition or BF UMCF Surface Props.',
            ))
    except Exception as exc:
        emit_error(
            ghenv.Component,
            give_warning,
            'BF Filter Faces',
            exc,
            context='face filtering',
        )
