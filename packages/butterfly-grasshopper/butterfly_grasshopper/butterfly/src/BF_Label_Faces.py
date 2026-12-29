# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Label Butterfly faces with their CFD attributes in the Rhino viewport.
_
Matches Ladybug Tools "HB Label Faces": inspects any core or nested extension
attribute via butterfly.search.get_attr_nested and outputs Rhino 3D text labels,
base planes, wireframe outlines, and a ladybug_display VisualizationSet.
-

    Args:
        _bf_objs: Butterfly Model, Room, Zone, or Face (BoundarySurface) objects
            to label in the Rhino viewport.
        _attribute_: Optional text for the face attribute or nested dot-path to
            label (for example, "display_name", "identifier", "surface_type",
            "bc_type", "refinement_level", "n_surface_layers", "area",
            "boundary_condition.temperature_k", "boundary_condition.co2_ppm",
            or "properties.umcf.land_cover"). (Default: "display_name").
        _txt_height_: Optional number for label text height in active Rhino
            model units. If omitted, height is auto-calculated from each face's
            dimensions (capped at 0.25 m).
        _font_: Optional text name of an installed font for label rendering.
            (Default: "Arial").

    Returns:
        report: Reports, errors, warnings, etc.
        label_text: List of formatted attribute text strings per face.
        base_pts: List of Rhino Planes locating each label (auto-hidden on
            canvas).
        labels: List of Rhino 3D text objects displayed in the viewport.
        wire_frame: List of Rhino wireframe outline curves for all labeled
            faces.
        vis_set: A ladybug_display VisualizationSet containing DisplayText3D
            labels and wireframe curves.
"""

ghenv.Component.Name = 'BF Label Faces'
ghenv.Component.NickName = 'LabelFaces'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '1 :: Visualize'
ghenv.Component.AdditionalHelpFromDocStrings = '2'

try:
    from butterfly.search import get_attr_nested
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.visutil import (
        extract_faces,
        face_label_plane_and_height,
        face_labels_to_vis_set,
        faces_to_rhino_wireframe,
    )
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.config import conversion_to_meters, current_tolerance
    from ladybug_rhino.fromgeometry import from_plane
    from ladybug_rhino.grasshopper import all_required_inputs, hide_output
    from ladybug_rhino.text import text_objects
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


# Hide base_pts (output index 2 after report [0] and label_text [1]) just like HB Label Faces
try:
    hide_output(ghenv.Component, 2)
except Exception:
    pass


if all_required_inputs(ghenv.Component):
    attr_name = str(_attribute_).strip() if (_attribute_ is not None and str(_attribute_).strip()) else 'display_name'
    font_name = str(_font_).strip() if (_font_ is not None and str(_font_).strip()) else 'Arial'
    txt_h_in = float(_txt_height_) if _txt_height_ is not None else None

    conv = conversion_to_meters()
    max_txt_h = 0.25 / conv if conv > 0.0 else 0.25
    tol = max(current_tolerance(), 1e-6)
    p_tol = 0.01 / conv if conv > 0.0 else 0.01

    all_faces = extract_faces(_bf_objs)
    label_text = []
    base_pts = []
    labels = []
    lb_planes = []
    lb_heights = []

    for face in all_faces:
        face_prop = str(get_attr_nested(face, attr_name, decimal_count=4))
        base_plane, txt_h = face_label_plane_and_height(
            face,
            face_prop,
            txt_height=txt_h_in,
            max_txt_height=max_txt_h,
            tolerance=tol,
            pole_tolerance=p_tol,
        )
        if base_plane is None:
            continue

        label_text.append(face_prop)
        lb_planes.append(base_plane)
        lb_heights.append(txt_h)
        base_pts.append(from_plane(base_plane))
        labels.append(
            text_objects(
                face_prop,
                base_plane,
                txt_h,
                font=font_name,
                horizontal_alignment=1,
                vertical_alignment=3,
            )
        )

    wire_frame = faces_to_rhino_wireframe(all_faces)
    vis_set = face_labels_to_vis_set(
        all_faces,
        label_text,
        lb_planes,
        lb_heights,
        font=font_name,
        identifier='BF_Label_Faces',
    )
    print('Labeled {} face(s) with attribute "{}".'.format(len(label_text), attr_name))
