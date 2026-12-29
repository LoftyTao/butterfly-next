# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create a watertight CAD-agnostic Carbonfly LOD0 thermal and respiratory human
manikin.
_
Generates a 9-panel body prism with WallBC skin temperature (snappyHexMesh
refinement_level=(2, 3)) and a scaled mouth opening patch with HumanRespirationBC
(CO2 exhalation, mass-conserving breathing velocity, optional sinusoidal transient
cycle, refinement_level=(4, 5)), plus Du Bois Body Surface Area (BSA) and a
ladybug_display VisualizationSet preview. Connect faces directly to
"BF Model" faces_.
-

    Args:
        _base_pt_: Rhino Point3d or (x, y, z) tuple locating the center of the
            manikin's feet. (Default: (0, 0, 0)).
        _name_: Text identifier used as the OpenFOAM patch name prefix for this
            occupant. (Default: "occupant_1").
        _width_: Number for manikin shoulder width in metres. (Default: 0.4 m).
        _height_: Number for manikin total height in metres. (Default: 1.7 m).
        _stv_height_: Number for vertical distance from top of head to mouth
            center in metres. (Default: 0.17 m).
        _activity_: Text selecting the occupant activity level. Choose from:
            * light (default)
            * medium
            * heavy
        _breath_rate_: Number for minute ventilation / breathing flow rate in
            L/min. (Default: 7.2 L/min).
        _mouth_scale_: Number between 1.0 and 10.0 scaling the mouth patch area
            for mesh resolution control while preserving volumetric breathing
            flow rate. (Default: 4.0).
        _angle_: Number for facing azimuth rotation around the Z-axis in degrees
            (0 = facing +Y). (Default: 0.0 deg).
        _body_temp_c_: Number for body surface skin/clothing temperature in
            degrees Celsius. (Default: 34.0 C).
        _exhale_temp_c_: Number for exhaled air temperature in degrees Celsius.
            (Default: 36.0 C).
        _exhale_co2_: Number for exhaled air CO2 concentration in ppm.
            (Default: 38000.0 ppm).
        _transient_: Boolean to enable a transient sinusoidal breathing cycle.
            (Default: False).
        _breath_bpm_: Number for breathing frequency in breaths per minute.
            (Default: 15.0 bpm).
        _weight_kg_: Number for occupant body mass in kg used for the Du Bois
            BSA calculation. (Default: 70.0 kg).

    Returns:
        report: Reports, errors, warnings, etc.
        faces: All 10 Butterfly BoundarySurface objects (9 body panels + 1 mouth
            patch), ready to wire into "BF Model" faces_.
        body_faces: List of the 9 body WallBC BoundarySurface panels.
        mouth_face: The mouth HumanRespirationBC BoundarySurface patch.
        bsa: Du Bois Body Surface Area in m2.
        breathing_u: Mass-conserving exhaled air velocity at the mouth patch in
            m/s.
        vis_set: A ladybug_display VisualizationSet colored by boundary
            condition.
"""

ghenv.Component.Name = 'BF Carbonfly Manikin'
ghenv.Component.NickName = 'CFManikin'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '0 :: Create'
ghenv.Component.AdditionalHelpFromDocStrings = '3'

try:
    from ladybug_geometry.geometry3d.pointvector import Point3D
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_geometry:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.carbonflyutil import build_lod0_manikin_faces
    from butterfly_grasshopper.diagnostics import emit_error, format_success_report
    from butterfly_grasshopper.rhinoutil import coerce_point
    from butterfly_grasshopper.visutil import faces_by_bc_to_vis_set
except ImportError as e:
    raise ImportError('\nFailed to import butterfly_grasshopper:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import give_warning, turn_off_old_tag
    from ladybug_rhino.togeometry import to_point3d
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

turn_off_old_tag(ghenv.Component)


def _to_base_xyz(val):
    pt = coerce_point(val)
    if pt is None:
        return (0.0, 0.0, 0.0)
    if isinstance(pt, Point3D):
        return (float(pt.x), float(pt.y), float(pt.z))
    if hasattr(pt, 'X') and hasattr(pt, 'Y') and hasattr(pt, 'Z'):
        return (float(pt.X), float(pt.Y), float(pt.Z))
    if isinstance(pt, (list, tuple)) and len(pt) == 3:
        return (float(pt[0]), float(pt[1]), float(pt[2]))
    lbt_pt = to_point3d(pt)
    return (float(lbt_pt.x), float(lbt_pt.y), float(lbt_pt.z))


faces = []
body_faces = []
mouth_face = None
bsa = None
breathing_u = None
vis_set = None

try:
    base_xyz = _to_base_xyz(_base_pt_)
    name = str(_name_).strip() if _name_ else 'occupant_1'
    width = float(_width_) if _width_ is not None else 0.4
    height = float(_height_) if _height_ is not None else 1.7
    stv_h = float(_stv_height_) if _stv_height_ is not None else 0.17
    activity = str(_activity_).strip().lower() if _activity_ else 'light'
    breath_rate = float(_breath_rate_) if _breath_rate_ is not None else 7.2
    mouth_scale = float(_mouth_scale_) if _mouth_scale_ is not None else 4.0
    angle = float(_angle_) if _angle_ is not None else 0.0
    body_temp_c = float(_body_temp_c_) if _body_temp_c_ is not None else 34.0
    exhale_temp_c = float(_exhale_temp_c_) if _exhale_temp_c_ is not None else 36.0
    exhale_co2 = float(_exhale_co2_) if _exhale_co2_ is not None else 38000.0
    transient = bool(_transient_) if _transient_ is not None else False
    breath_bpm = float(_breath_bpm_) if _breath_bpm_ is not None else 15.0
    weight_kg = float(_weight_kg_) if _weight_kg_ is not None else 70.0

    result = build_lod0_manikin_faces(
        identifier=name,
        base_point=base_xyz,
        width=width,
        height=height,
        stv_height=stv_h,
        activity=activity,
        breathing_flow_rate_l_min=breath_rate,
        mouth_scaling=mouth_scale,
        angle_deg=angle,
        body_temperature_k=body_temp_c + 273.15,
        exhale_temperature_k=exhale_temp_c + 273.15,
        exhale_co2_ppm=exhale_co2,
        transient_sinusoidal=transient,
        breathing_freq_bpm=breath_bpm,
        weight_kg=weight_kg,
    )

    faces = result['faces']
    body_faces = result['body_faces']
    mouth_face = result['mouth_face']
    bsa = round(float(result['bsa']), 4)
    breathing_u = round(float(result['breathing_velocity_m_s']), 4)
    vis_set = faces_by_bc_to_vis_set(
        faces,
        identifier='BF_Manikin_{}'.format(name),
        include_wireframe=True,
    )

    print(format_success_report(
        'BF Carbonfly Manikin',
        [
            'Occupant: "{}" | base=({:.2f}, {:.2f}, {:.2f}) | angle={:.1f} deg'.format(
                name, base_xyz[0], base_xyz[1], base_xyz[2], angle
            ),
            'Geometry: {} body panels ({:.3f} m2, refine={}) + 1 mouth patch ({:.5f} m2, scale={:.1f}x, refine={})'.format(
                len(body_faces),
                float(result['body_surface_area_m2']),
                body_faces[0].refinement_level if body_faces else (2, 3),
                float(result['mouth_area_m2']),
                mouth_scale,
                mouth_face.refinement_level if mouth_face is not None else (4, 5),
            ),
            'Physiology: Du Bois BSA={:.3f} m2 | activity={} | Q={:.2f} L/min | U_mouth={:.3f} m/s | CO2={:.0f} ppm'.format(
                bsa, activity, breath_rate, breathing_u, exhale_co2
            ),
            'Thermal: T_body={:.1f} C | T_exhale={:.1f} C | transient={} ({:.1f} bpm)'.format(
                body_temp_c, exhale_temp_c, transient, breath_bpm
            ),
        ],
        next_step='Wire faces into BF Model.faces_ alongside your indoor room envelope and HVAC inlets/outlets.',
    ))
except Exception as exc:
    emit_error(
        ghenv.Component,
        give_warning,
        'BF Carbonfly Manikin',
        exc,
        context='building LOD0 manikin',
    )
