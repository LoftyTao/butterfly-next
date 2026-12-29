# coding: utf-8
"""VisualizationSet builders and Rhino preview geometry helpers (IronPython 2.7 & CPython 3).

Keeps ``butterfly-core`` strictly free of ``ladybug_display`` dependencies (matching
``honeybee-core`` / ``honeybee-display`` architecture) while providing clean
``VisualizationSet`` and Rhino viewport preview builders for all Butterfly visualization
and post-processing components.
"""
from __future__ import absolute_import, print_function

import math

from ladybug.color import Color
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.line import LineSegment3D
from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.plane import Plane
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from butterfly.model import Model
from butterfly.room import Room
from butterfly.surface import BoundarySurface
from butterfly.zone import Zone

# Canonical BC visualization groups and colors (matching BoundarySurface.BC_COLORS)
BC_GROUP_SPECS = (
    ('walls', 'Walls', ('WallBC',), BoundarySurface.BC_COLORS['WallBC']),
    ('inlets', 'Inlets', ('VelocityInletBC', 'ABLInletBC'), BoundarySurface.BC_COLORS['VelocityInletBC']),
    ('outlets', 'Outlets', ('PressureOutletBC',), BoundarySurface.BC_COLORS['PressureOutletBC']),
    ('openings', 'Openings', ('OpeningBC',), BoundarySurface.BC_COLORS['OpeningBC']),
    ('symmetry', 'Symmetry', ('SymmetryBC', 'EmptyBC'), BoundarySurface.BC_COLORS['SymmetryBC']),
    ('coupled', 'Coupled', ('CoupledThermalBC',), BoundarySurface.BC_COLORS['CoupledThermalBC']),
    ('respiration', 'Respiration', ('HumanRespirationBC',), BoundarySurface.BC_COLORS['HumanRespirationBC']),
    ('recirculation', 'Recirculation', ('RecirculationBC',), BoundarySurface.BC_COLORS['RecirculationBC']),
)

OTHER_BC_COLOR = Color(165, 165, 165)
WIREFRAME_COLOR = Color(40, 40, 40)
LABEL_COLOR = Color(20, 20, 20)

# Canonical OpenFOAM boundary patch type colors
PATCH_TYPE_COLORS = {
    'wall': Color(180, 180, 180),
    'patch': Color(59, 130, 246),
    'symmetry': Color(168, 85, 247),
    'symmetryPlane': Color(168, 85, 247),
    'empty': Color(148, 163, 184),
    'cyclic': Color(20, 184, 166),
    'processor': Color(245, 158, 11),
}

# Canonical checkMesh failed-set highlight colors (bright red / orange palette)
FAILED_SET_COLORS = {
    'nonOrthoFaces': Color(239, 68, 68),
    'skewFaces': Color(249, 115, 22),
    'zeroVolumeCells': Color(220, 38, 38),
    'wrongOrientedFaces': Color(234, 88, 12),
    'concaveCells': Color(244, 63, 94),
    'highAspectRatioCells': Color(245, 158, 11),
    'unusedPoints': Color(251, 146, 60),
}

SLICE_EDGE_COLOR = Color(234, 88, 12)
INNER_MESH_COLOR = Color(100, 116, 139)
MESH_POINT_COLOR = Color(37, 99, 235)

# Canonical semantic surface_type visualization groups and colors (BoundarySurface.TYPE_COLORS)
TYPE_GROUP_SPECS = (
    ('walls', 'Walls', ('Wall',), BoundarySurface.TYPE_COLORS['Wall']),
    ('floors', 'Floors', ('Floor',), BoundarySurface.TYPE_COLORS['Floor']),
    ('roofs', 'Roofs', ('Roof',), BoundarySurface.TYPE_COLORS['Roof']),
    ('ground', 'Ground', ('Ground', 'Terrain'), BoundarySurface.TYPE_COLORS['Ground']),
    ('windows', 'Windows', ('Window', 'Door'), BoundarySurface.TYPE_COLORS['Window']),
    ('inlets_outlets', 'Inlets_Outlets', ('Inlet', 'Outlet', 'Opening', 'Symmetry'), BoundarySurface.TYPE_COLORS['Inlet']),
    ('buildings', 'Buildings', ('Building',), BoundarySurface.TYPE_COLORS['Building']),
    ('context', 'Context', ('Context', 'CoupledInterface'), BoundarySurface.TYPE_COLORS['Context']),
)


def extract_faces(bf_objs):
    """Flatten polymorphic Butterfly Model, Room, Zone, and/or Face objects into Face list.

    Deduplicates identical object instances while preserving deterministic order.
    """
    if bf_objs is None:
        return []
    if not isinstance(bf_objs, (list, tuple)):
        items = [bf_objs]
    else:
        items = bf_objs

    faces = []
    seen = set()

    def _add(surf):
        if surf is None:
            return
        sid = id(surf)
        if sid not in seen:
            seen.add(sid)
            faces.append(surf)

    for obj in items:
        if obj is None:
            continue
        if isinstance(obj, (list, tuple)):
            for sub in extract_faces(obj):
                _add(sub)
        elif isinstance(obj, Model):
            for surf in obj.surfaces:
                _add(surf)
        elif isinstance(obj, Room):
            if obj.boundary_surfaces:
                for surf in obj.boundary_surfaces:
                    _add(surf)
            elif obj.faces:
                for idx, f3d in enumerate(obj.faces):
                    _add(BoundarySurface('{}_{}'.format(obj.identifier, idx), f3d))
        elif isinstance(obj, BoundarySurface):
            _add(obj)
        elif isinstance(obj, Zone):
            if getattr(obj, 'boundary_surfaces', None):
                for surf in obj.boundary_surfaces:
                    _add(surf)
            elif obj.faces:
                for idx, f3d in enumerate(obj.faces):
                    _add(BoundarySurface('{}_{}'.format(obj.identifier, idx), f3d))
    return faces


def group_faces_by_bc(bf_objs):
    """Partition Butterfly Face objects into canonical BC groups.

    Returns:
        Dict mapping group key (``walls``, ``inlets``, ``outlets``, ``openings``,
        ``symmetry``, ``coupled``, ``respiration``, ``recirculation``, ``other``)
        to lists of ``BoundarySurface`` objects.
    """
    faces = extract_faces(bf_objs)
    groups = {spec[0]: [] for spec in BC_GROUP_SPECS}
    groups['other'] = []
    lookup = {}
    for key, _, bc_names, _ in BC_GROUP_SPECS:
        for bname in bc_names:
            lookup[bname] = key

    for face in faces:
        bucket = lookup.get(face.bc_type, 'other')
        groups[bucket].append(face)
    return groups


def group_faces_by_type(bf_objs):
    """Partition Butterfly Face objects into canonical semantic surface_type groups.

    Returns:
        Dict mapping group key (``walls``, ``floors``, ``roofs``, ``ground``,
        ``windows``, ``inlets_outlets``, ``buildings``, ``context``)
        to lists of ``BoundarySurface`` objects.
    """
    faces = extract_faces(bf_objs)
    groups = {spec[0]: [] for spec in TYPE_GROUP_SPECS}
    lookup = {}
    for key, _, type_names, _ in TYPE_GROUP_SPECS:
        for tname in type_names:
            lookup[tname] = key

    for face in faces:
        bucket = lookup.get(face.surface_type, 'context')
        groups[bucket].append(face)
    return groups


def face_wireframe_segments(face):
    """Extract pure ladybug_geometry LineSegment3D edges from a Face (Face3D or Mesh3D)."""
    geo = face.geometry
    segs = []
    if isinstance(geo, Face3D):
        segs.extend(geo.boundary_segments)
        if geo.has_holes:
            for hole_segs in geo.hole_segments:
                segs.extend(hole_segs)
    elif isinstance(geo, Mesh3D):
        verts = geo.vertices
        seen_edges = set()
        for f_idx in geo.faces:
            n_v = len(f_idx)
            for i in range(n_v):
                a = f_idx[i]
                b = f_idx[(i + 1) % n_v]
                edge_key = (a, b) if a < b else (b, a)
                if edge_key in seen_edges:
                    continue
                seen_edges.add(edge_key)
                p1, p2 = verts[a], verts[b]
                if p1.distance_to_point(p2) > 1e-9:
                    segs.append(LineSegment3D.from_end_points(p1, p2))
    return segs


def _build_wireframe_context(faces, identifier='Wireframe'):
    """Build a ladybug_display ContextGeometry layer of face boundary wireframes."""
    from ladybug_display.geometry3d import DisplayLineSegment3D
    from ladybug_display.visualization import ContextGeometry

    disp_lines = []
    for face in faces:
        for seg in face_wireframe_segments(face):
            disp_lines.append(DisplayLineSegment3D(seg, color=WIREFRAME_COLOR))
    if not disp_lines:
        return None
    ctx = ContextGeometry(identifier, disp_lines)
    ctx.display_name = 'Wireframe'
    return ctx


def _faces_to_display_geos(faces, color):
    """Convert BoundarySurface list into ladybug_display DisplayFace3D/DisplayMesh3D list."""
    from ladybug_display.geometry3d import DisplayFace3D, DisplayMesh3D

    disp = []
    for face in faces:
        geo = face.geometry
        if isinstance(geo, Face3D):
            disp.append(DisplayFace3D(geo, color=color, display_mode='Surface'))
        elif isinstance(geo, Mesh3D):
            disp.append(DisplayMesh3D(geo, color=color, display_mode='Surface'))
    return disp


def faces_by_bc_to_vis_set(bf_objs, identifier='BF_Model_By_BC', include_wireframe=True):
    """Build a ``ladybug_display.visualization.VisualizationSet`` colored by CFD BC.

    Returns ``None`` if ``ladybug_display`` is not installed or no faces are present.
    """
    faces = extract_faces(bf_objs)
    if not faces:
        return None
    try:
        from ladybug_display.visualization import ContextGeometry, VisualizationSet
    except ImportError:
        return None

    groups = group_faces_by_bc(faces)
    ctx_layers = []
    for key, label, _, color in BC_GROUP_SPECS:
        grp_faces = groups.get(key, [])
        if not grp_faces:
            continue
        disp = _faces_to_display_geos(grp_faces, color)
        if disp:
            ctx = ContextGeometry('BC_{}'.format(label), disp)
            ctx.display_name = label
            ctx_layers.append(ctx)

    other_faces = groups.get('other', [])
    if other_faces:
        disp = _faces_to_display_geos(other_faces, OTHER_BC_COLOR)
        if disp:
            ctx = ContextGeometry('BC_Other', disp)
            ctx.display_name = 'Other'
            ctx_layers.append(ctx)

    if include_wireframe:
        wf_ctx = _build_wireframe_context(faces, identifier='Wireframe')
        if wf_ctx is not None:
            ctx_layers.append(wf_ctx)

    if not ctx_layers:
        return None
    return VisualizationSet(identifier, ctx_layers)


def faces_by_type_to_vis_set(bf_objs, identifier='BF_Model_By_Type', include_wireframe=True):
    """Build a ``ladybug_display.visualization.VisualizationSet`` colored by surface type.

    Returns ``None`` if ``ladybug_display`` is not installed or no faces are present.
    """
    faces = extract_faces(bf_objs)
    if not faces:
        return None
    try:
        from ladybug_display.visualization import ContextGeometry, VisualizationSet
    except ImportError:
        return None

    groups = group_faces_by_type(faces)
    ctx_layers = []
    for key, label, _, color in TYPE_GROUP_SPECS:
        grp_faces = groups.get(key, [])
        if not grp_faces:
            continue
        disp = _faces_to_display_geos(grp_faces, color)
        if disp:
            ctx = ContextGeometry('Type_{}'.format(label), disp)
            ctx.display_name = label.replace('_', ' / ')
            ctx_layers.append(ctx)

    if include_wireframe:
        wf_ctx = _build_wireframe_context(faces, identifier='Wireframe')
        if wf_ctx is not None:
            ctx_layers.append(wf_ctx)

    if not ctx_layers:
        return None
    return VisualizationSet(identifier, ctx_layers)


def face_label_plane_and_height(
    face,
    label_text,
    txt_height=None,
    max_txt_height=0.25,
    tolerance=0.001,
    pole_tolerance=0.01,
):
    """Compute a readable 3D Plane and text height for labeling a Butterfly Face.

    Mirrors ``HB Label Faces`` placement logic for both ``Face3D`` and ``Mesh3D`` faces.
    Returns ``(plane, height)`` or ``(None, 0.0)`` when the face is too small to label.
    """
    geo = face.geometry
    if isinstance(geo, Face3D):
        try:
            cent_pt = geo.center if geo.is_convex else geo.pole_of_inaccessibility(pole_tolerance)
        except Exception:
            cent_pt = geo.center
        normal = geo.normal
    else:
        cent_pt = face.center
        normal = face.normal

    base_plane = Plane(normal, cent_pt)
    if base_plane.y.z < 0.0:
        base_plane = base_plane.rotate(base_plane.n, math.pi, base_plane.o)

    if txt_height is None:
        txt_len = len(label_text) if len(label_text) > 10 else 10
        dims = sorted([
            geo.max.x - geo.min.x,
            geo.max.y - geo.min.y,
            geo.max.z - geo.min.z,
        ])
        if dims[2] <= 1e-9:
            return None, 0.0
        txt_h = dims[1] / float(txt_len)
        if txt_h < tolerance:
            txt_h = dims[2] / float(txt_len)
        if txt_h <= 1e-6:
            txt_h = max(dims[2] * 0.1, 1e-4)
        if max_txt_height is not None and txt_h > max_txt_height:
            txt_h = float(max_txt_height)
    else:
        txt_h = float(txt_height)
        if txt_h <= 0.0:
            return None, 0.0

    # Slight plane offset along plane Y to reduce overlap on adjacent faces
    if abs(base_plane.n.x) > 1e-6:
        m_vec = base_plane.y if base_plane.n.x < 0.0 else -base_plane.y
    else:
        m_vec = base_plane.y if base_plane.n.z < 0.0 else -base_plane.y
    base_plane = base_plane.move(m_vec * (txt_h * 0.5))
    return base_plane, txt_h


def face_labels_to_vis_set(
    bf_objs,
    label_texts,
    label_planes,
    label_heights,
    font='Arial',
    identifier='BF_Face_Labels',
    include_wireframe=True,
):
    """Build a ``VisualizationSet`` containing ``DisplayText3D`` labels + wireframe."""
    try:
        from ladybug_display.geometry3d import DisplayText3D
        from ladybug_display.visualization import ContextGeometry, VisualizationSet
    except ImportError:
        return None

    disp_texts = []
    for txt, pl, h in zip(label_texts, label_planes, label_heights):
        if pl is None or h is None or h <= 0.0:
            continue
        disp_texts.append(
            DisplayText3D(
                str(txt),
                pl,
                float(h),
                color=LABEL_COLOR,
                font=str(font) if font else 'Arial',
                horizontal_alignment='Center',
                vertical_alignment='Middle',
            )
        )

    layers = []
    if disp_texts:
        txt_ctx = ContextGeometry('Face_Labels', disp_texts)
        txt_ctx.display_name = 'Face Labels'
        layers.append(txt_ctx)

    if include_wireframe:
        faces = extract_faces(bf_objs)
        wf_ctx = _build_wireframe_context(faces, identifier='Wireframe')
        if wf_ctx is not None:
            layers.append(wf_ctx)

    if not layers:
        return None
    return VisualizationSet(identifier, layers)


def streamline_vis_set(result, values, lines, field_name, legend_parameters=None,
                       direction=None):
    """Color each connected VTK segment by its mean endpoint value."""
    try:
        from ladybug_display.visualization import AnalysisGeometry, VisualizationSet
    except ImportError:
        return None
    from .resultutil import _finite
    points = result.points
    segments, samples = [], []
    for line in lines:
        if any(i < 0 or i >= len(points) for i in line):
            raise ValueError('Invalid streamline connectivity in {}.'.format(result.identifier))
        for a, b in zip(line, line[1:]):
            if not _finite(values[a]) or not _finite(values[b]) or points[a] == points[b]:
                continue
            segments.append(LineSegment3D.from_end_points(points[a], points[b]))
            samples.append(0.5 * (values[a] + values[b]))
    if not segments:
        return None
    lp = _field_legend(field_name, legend_parameters, direction)
    layer = AnalysisGeometry(field_name, segments, [_display_data(field_name, samples, lp)])
    return VisualizationSet(result.identifier, [layer])


def result_context_to_vis_set(context):
    """A neutral building layer, separate from the analysis legend and values."""
    if not context:
        return None
    try:
        from ladybug_display.geometry3d import DisplayFace3D, DisplayLineSegment3D, DisplayMesh3D
        from ladybug_display.visualization import ContextGeometry, VisualizationSet
    except ImportError:
        return None

    def shade(normal):
        if abs(normal.z) > 0.7:
            return 0
        return 1 if abs(normal.x) > abs(normal.y) else 2

    colors = (Color(228, 234, 239), Color(151, 168, 184), Color(187, 200, 212))
    geometry = []
    for entry in context:
        if entry['type'] == 'LineSegment3D':
            geometry.append(DisplayLineSegment3D(LineSegment3D.from_dict(entry),
                                                  color=Color(63, 77, 92)))
        elif entry['type'] == 'Mesh3D':
            mesh = Mesh3D.from_dict(entry)
            tones = [shade(n) for n in mesh.face_normals]
            # Small architectural blocks benefit from clear edges. Keep
            # dense triangulated façades free of distracting triangle outlines.
            mode = 'SurfaceWithEdges' if len(mesh.faces) <= 12 else 'Surface'
            for i, color in enumerate(colors):
                if i in tones:
                    part = mesh.remove_faces([t == i for t in tones])[0]
                    geometry.append(DisplayMesh3D(part, color=color, display_mode=mode))
        elif entry['type'] == 'Face3D':
            face = Face3D.from_dict(entry)
            geometry.append(DisplayFace3D(face, color=colors[shade(face.normal)],
                                          display_mode='SurfaceWithEdges'))
    if geometry:
        return VisualizationSet('BF_Site', [ContextGeometry('Buildings', geometry)])
    return None


def sample_mesh(result):
    """Move an offset probe grid into its sampled plane, keeping the input untouched.

    ProbeCloud stores the source mesh alongside the offset sample locations.
    Preserve the original topology for uniform offsets. On a folded grid each
    face needs its own vertices to follow its normal without bending neighbours.
    """
    mesh = result.mesh
    points = getattr(result, 'points', None)
    if mesh is None or not points:
        return mesh
    if len(points) == len(mesh.faces):
        centers = mesh.face_centroids
    elif len(points) == len(mesh.vertices):
        centers = mesh.vertices
    else:
        return mesh
    # Direct ProbeCloud samples already reference the exact mesh centres.
    # Avoid allocating two temporary vectors per sample on large planes.
    if all(p is q for p, q in zip(points, centers)):
        return mesh
    delta = points[0] - centers[0]
    shifts = [point - center for point, center in zip(points, centers)]
    if all((shift - delta).magnitude < 1e-7 for shift in shifts):
        return mesh.move(delta) if delta.magnitude > 1e-7 else mesh
    if len(points) != len(mesh.faces) or not all(
            abs(shift.magnitude - delta.magnitude) < 1e-7 and shift.cross(normal).magnitude < 1e-7
            for shift, normal in zip(shifts, mesh.face_normals)):
        return mesh
    vertices, faces = [], []
    for face, shift in zip(mesh.faces, shifts):
        a = len(vertices)
        vertices.extend(mesh.vertices[i].move(shift) for i in face)
        faces.append(tuple(range(a, a + len(face))))
    return Mesh3D(vertices, faces)


def _vector_context(points, vectors, colors, scale, field_name='U', spacing=None,
                    color_range=None):
    """Build arrows in world coordinates. Choose a stable side for vertical vectors."""
    from ladybug_display.geometry3d import DisplayLineSegment3D
    from ladybug_display.visualization import ContextGeometry
    arrows = []
    normal = {'Uyz': Vector3D(1, 0, 0), 'Uxz': Vector3D(0, 1, 0)}.get(
        field_name, Vector3D(0, 0, 1))
    from .displaymesh import spaced_vectors
    for point, vec, color in spaced_vectors(points, vectors, colors, spacing):
        if color_range is not None:
            color = color_range.color(color)
        # Keep arrows legible against both ends of a Ladybug colour range.
        luminance = 0.213 * color.r + 0.715 * color.g + 0.072 * color.b
        color = Color(24, 40, 56) if luminance >= 130 else Color(249, 252, 255)
        shaft = vec * scale
        tip = point + shaft
        side = normal.cross(shaft)
        if side.magnitude < 1e-9:
            side = Vector3D(1, 0, 0)
        side = side.normalize() * (shaft.magnitude * 0.085)
        base = point + shaft * 0.78
        for start, end in ((point, tip), (tip, base + side), (tip, base - side)):
            arrows.append(DisplayLineSegment3D(LineSegment3D.from_end_points(start, end), color))
    return ContextGeometry('VelocityVectors', arrows) if arrows else None


def _display_data(field_name, values, legend):
    """Use native Ladybug data types so other LBT components can query units."""
    from ladybug.datatype.fraction import HumidityRatio, PercentagePeopleDissatisfied, RelativeHumidity
    from ladybug.datatype.generic import GenericType
    from ladybug.datatype.pressure import Pressure
    from ladybug.datatype.speed import AirSpeed, WindSpeed
    from ladybug.datatype.temperature import (
        AirTemperature, CoreBodyTemperature, SkinTemperature,
        StandardEffectiveTemperature, UniversalThermalClimateIndex,
    )
    from ladybug.datatype.thermalcondition import PredictedMeanVote
    from ladybug_display.visualization import VisualizationData

    native = {
        'U': (AirSpeed, 'm/s'), 'Uxy': (WindSpeed, 'm/s'), 'hourly_speed': (WindSpeed, 'm/s'),
        'Uxz': (AirSpeed, 'm/s'), 'Uyz': (AirSpeed, 'm/s'),
        'T': (AirTemperature, 'K'), 'T_C': (AirTemperature, 'C'),
        'T_skin_C': (SkinTemperature, 'C'), 'T_core_C': (CoreBodyTemperature, 'C'),
        'UTCI': (UniversalThermalClimateIndex, 'C'), 'SET': (StandardEffectiveTemperature, 'C'),
        'PMV': (PredictedMeanVote, 'PMV'), 'PMV_Gagge': (PredictedMeanVote, 'PMV'),
        'PPD': (PercentagePeopleDissatisfied, '%'), 'RH': (RelativeHumidity, '%'),
        'w': (HumidityRatio, 'fraction'), 'p_rgh': (Pressure, 'Pa'),
    }
    if field_name in native:
        factory, unit = native[field_name]
        return VisualizationData(values, legend, factory(), unit)
    if field_name in ('Ux', 'Uy', 'Uz'):
        return VisualizationData(values, legend, GenericType(field_name, 'm/s'), 'm/s')
    if field_name in ('omegaX', 'omegaY', 'omegaZ'):
        kind = GenericType('Vorticity ' + field_name[-1], '1/s')
        return VisualizationData(values, legend, kind, '1/s')
    if field_name in ('CO2_ppm', 'DR', 'VAF') or field_name.startswith('exceed_'):
        unit = {'CO2_ppm': 'ppm', 'VAF': '-'}.get(field_name, '%')
        return VisualizationData(values, legend, GenericType(field_name, unit), unit)
    return VisualizationData(values, legend)


def add_comfort_data_sets(vis_set, fields, primary, legend_parameters=None):
    """Share geometry only between scalar layers with exactly matching valid cells."""
    if vis_set is None:
        return
    from .resultutil import _finite
    layer = vis_set.geometry[0]
    mask = [_finite(v) for v in fields[primary]]
    order = ('UTCI', 'RH', 'PMV', 'PPD', 'DR', 'CO2_ppm', 'SET', 'PMV_Gagge', 'T_skin_C', 'T_core_C')
    for key in order:
        if key == primary or key not in fields:
            continue
        values = fields[key]
        if [_finite(v) for v in values] != mask:
            continue
        lp = _field_legend(key, legend_parameters, None)
        if legend_parameters is not None:
            # The primary layer's explicit limits do not apply to other physical units.
            lp.min, lp.max = None, None
        layer.add_data_set(_display_data(key, [v for v, ok in zip(values, mask) if ok], lp))
    if len(layer.data_sets) > 1:
        # LB switches analysis data without rebuilding context geometry.
        # Fixed value labels would keep displaying the previous measurement.
        for i in reversed(range(1, len(vis_set.geometry))):
            if vis_set.geometry[i].identifier == 'ProbeLabels':
                vis_set.remove_geometry(i)


def _field_legend(field_name, legend_parameters, direction):
    """Make a distinct legend so shared LB parameters are never modified."""
    from ladybug.legend import LegendParameters
    lp = legend_parameters.duplicate() if legend_parameters is not None else LegendParameters()
    if lp.is_title_default:
        lp.title = {'U': '|U| (m/s)', 'Uxy': 'Uxy (m/s)', 'VAF': 'VAF (-)',
                    'Ux': 'Ux (m/s)', 'Uy': 'Uy (m/s)', 'Uz': 'Uz (m/s)',
                    'Uyz': 'Uyz (m/s)', 'Uxz': 'Uxz (m/s)',
                    'T': 'T (K)', 'T_C': 'T (C)', 'w': 'w (kg/kg)', 'CO2_ppm': 'CO2 (ppm)',
                    'CO2': 'CO2 (raw)', 'p_rgh': 'p_rgh (Pa)',
                    'omegaX': 'Vorticity X (1/s)', 'omegaY': 'Vorticity Y (1/s)',
                    'omegaZ': 'Vorticity Z (1/s)',
                    'UTCI': 'UTCI (C)', 'SET': 'SET (C)', 'PPD': 'PPD (%)',
                    'T_skin_C': 'Skin (C)', 'T_core_C': 'Core (C)', 'PMV_Gagge': 'PMV (Gagge)',
                    'RH': 'RH (%)', 'DR': 'DR (%)'}.get(field_name, field_name)
        if direction is not None:
            tag = direction if direction in ('mean', 'min', 'max') else '{:g} deg'.format(direction)
            lp.title = '{} | {}'.format(tag, lp.title)
    return lp


def peak_direction_vis_set(result, field, angles, directions, legend_parameters=None):
    """Map discrete azimuths by category so irregular sectors get one swatch each."""
    from ladybug.legend import LegendParameters
    ordered = sorted(directions)
    lookup = {az: i for i, az in enumerate(ordered)}
    lp = legend_parameters.duplicate() if legend_parameters is not None else LegendParameters()
    lp.min, lp.max = None, None
    lp.min, lp.max, lp.segment_count = 0, len(ordered) - 1, len(ordered)
    lp.continuous_legend = False
    lp.ordinal_dictionary = {i: '{:g} deg'.format(az) for i, az in enumerate(ordered)}
    if lp.is_title_default:
        lp.title = 'Wind at max {}'.format(field)
    codes = [lookup[a] if a is not None else None for a in angles]
    return probe_result_to_vis_set(result, 'max_direction', codes, lp)


def probe_result_to_vis_set(probe_result, field_name='U', values=None,
                            legend_parameters=None, vectors=None, vector_scale=None, direction=None,
                            color_mode=None, vector_spacing=None):
    """Build an LBT analysis layer without filling unmeasured cells with zero.

    Values are raw, with missing samples still marked. Only the preview is
    filtered. The original mesh and the output data keep their full indexing.
    """
    try:
        from ladybug_display.visualization import AnalysisGeometry, VisualizationSet
    except ImportError:
        return None
    from ladybug.legend import Legend
    from .resultutil import field_data, result_points, _finite
    from .displaymesh import color_mode as parse_mode, continuous_mesh

    if values is None:
        points, values, vectors = field_data(probe_result, field_name)
    else:
        points = result_points(probe_result, len(values))
    if len(values) != len(points):
        raise ValueError('Expected one value per sample.')
    keep = [_finite(v) for v in values]
    if not any(keep):
        return None
    clean = [v for v, ok in zip(values, keep) if ok]
    positions = [pt for pt, ok in zip(points, keep) if ok]
    geometry = positions
    mesh = sample_mesh(probe_result)
    if mesh is not None:
        if len(values) == len(mesh.faces):
            geometry = [mesh] if all(keep) else [mesh.remove_faces(keep)[0]]
        elif len(values) == len(mesh.vertices):
            if all(keep):
                geometry = [mesh]
            elif any(all(keep[i] for i in face) for face in mesh.faces):
                geometry = [mesh.remove_vertices(keep)[0]]

    lp = _field_legend(field_name, legend_parameters, direction)
    # A single point has no bounding-box extent for auto-sizing the legend.
    if lp.is_segment_height_default and all(p == positions[0] for p in positions):
        lp.segment_height = 0.1
    # Small mass fractions should not all read 0.00 on the legend.
    if field_name in ('CO2', 'w') and max(abs(v) for v in clean) < 0.1 and lp.decimal_count == 2:
        lp.decimal_count = 6
    if field_name in ('U', 'Uxy', 'Uyz', 'Uxz') and max(clean) < 0.1 and lp.decimal_count == 2:
        lp.decimal_count = 4
    display = clean
    mode = parse_mode(color_mode)
    if (mode and mesh is not None and len(values) == len(mesh.faces)
            and not lp.ordinal_dictionary and not hasattr(lp, 'domain')):
        geometry[0], display = continuous_mesh(geometry[0], clean, mode == 2, mode == 3)
        # Compare display modes against the same raw range, including extremes.
        low, high = min(clean), max(clean)
        if low < high:
            if lp.min is None and (lp.max is None or low < lp.max):
                lp.min = low
            if lp.max is None and (lp.min is None or high > lp.min):
                lp.max = high
    layer = AnalysisGeometry(field_name, geometry, [_display_data(field_name, display, lp)])
    layers = [layer]
    if mesh is None and len(positions) <= 12:
        from ladybug_display.geometry3d import DisplayPoint3D, DisplayText3D
        from ladybug_display.visualization import ContextGeometry
        dx = max(pt.x for pt in positions) - min(pt.x for pt in positions)
        dy = max(pt.y for pt in positions) - min(pt.y for pt in positions)
        height = max(dx, dy, 1.0) * 0.035
        markers = []
        for pt, value, color in zip(positions, clean, Legend(clean, lp).value_colors):
            markers.append(DisplayPoint3D(pt, color, 8))
            origin = pt.move(Vector3D(height * 0.65, height * 0.5, 0))
            text = (lp.ordinal_dictionary or {}).get(value, '{:.4g}'.format(value))
            markers.append(DisplayText3D(text, Plane(o=origin), height, color=LABEL_COLOR))
        layers.append(ContextGeometry('ProbeLabels', markers))
    if vector_scale is not None and vectors:
        scale = float(vector_scale)
        if not _finite(scale) or scale < 0:
            raise ValueError('vector_scale_ must be finite and non-negative.')
        if scale > 0:
            valid_vectors = [v for v, ok in zip(vectors, keep) if ok]
            arrows = _vector_context(positions, valid_vectors, clean, scale, field_name,
                                     vector_spacing, Legend(clean, lp).color_range)
            if arrows is not None:
                layers.append(arrows)
    return VisualizationSet(probe_result.identifier, layers)


def faces_to_colored_rhino_mesh(faces, color):
    """Build a colored Rhino Mesh (or list of Meshes) from mixed Face3D/Mesh3D Faces.

    Returns ``None`` when ``faces`` is empty. Falls back to the ``BoundarySurface``
    triangulated ``Mesh3D`` geometries when running outside Rhino (headless tests).
    """
    if not faces:
        return None

    face3ds = []
    mesh3ds = []
    for face in faces:
        geo = face.geometry
        if isinstance(geo, Face3D):
            face3ds.append(geo)
        elif isinstance(geo, Mesh3D):
            mesh3ds.append(geo)

    try:
        from ladybug_rhino.fromgeometry import (
            from_face3ds_to_colored_mesh,
            from_mesh3ds_to_colored_mesh,
        )
    except Exception:
        # Headless fallback outside Rhino
        return [f.triangulated_mesh3d for f in faces]

    rh_meshes = []
    if face3ds:
        rh_meshes.append(from_face3ds_to_colored_mesh(face3ds, color))
    if mesh3ds:
        rh_meshes.append(from_mesh3ds_to_colored_mesh(mesh3ds, color))

    if not rh_meshes:
        return None
    if len(rh_meshes) == 1:
        return rh_meshes[0]
    # Join face-derived mesh and mesh3d-derived mesh into a single Rhino Mesh when possible
    if hasattr(rh_meshes[0], 'Append'):
        joined = rh_meshes[0]
        for extra in rh_meshes[1:]:
            try:
                joined.Append(extra)
            except Exception:
                return rh_meshes
        return joined
    return rh_meshes


def faces_to_rhino_wireframe(faces):
    """Build Rhino wireframe curves from mixed Face3D/Mesh3D Butterfly Faces."""
    if not faces:
        return []
    try:
        from ladybug_rhino.fromgeometry import (
            from_face3d_to_wireframe,
            from_mesh3d_to_wireframe,
        )
    except Exception:
        segs = []
        for face in faces:
            segs.extend(face_wireframe_segments(face))
        return segs

    curves = []
    for face in faces:
        geo = face.geometry
        if isinstance(geo, Face3D):
            curves.extend(from_face3d_to_wireframe(geo))
        elif isinstance(geo, Mesh3D):
            curves.extend(from_mesh3d_to_wireframe(geo))
    return curves


def compact_mesh_to_mesh3d(vertices, faces):
    """Build a ``ladybug_geometry.geometry3d.mesh.Mesh3D`` from compact vertices & faces.

    Preserves triangles and quads directly and fan-triangulates any ``k > 4`` polygons.
    Returns ``None`` if ``vertices`` or ``faces`` is empty.
    """
    if not vertices or not faces:
        return None
    pts = [Point3D(float(v[0]), float(v[1]), float(v[2])) for v in vertices]
    n_pts = len(pts)
    clean_faces = []
    for f in faces:
        if not f or len(f) < 3:
            continue
        idxs = [int(i) for i in f]
        if any(i < 0 or i >= n_pts for i in idxs):
            continue
        k = len(idxs)
        if k <= 4:
            clean_faces.append(tuple(idxs))
        else:
            v0 = idxs[0]
            for j in range(1, k - 1):
                clean_faces.append((v0, idxs[j], idxs[j + 1]))
    if not clean_faces:
        return None
    return Mesh3D(pts, clean_faces)


def _mesh3d_wireframe_segments(mesh3d, max_edges=50000):
    """Extract deduplicated ``LineSegment3D`` edges from a ``Mesh3D``."""
    verts = mesh3d.vertices
    segs = []
    seen = set()
    for f_idx in mesh3d.faces:
        n_v = len(f_idx)
        for i in range(n_v):
            a = f_idx[i]
            b = f_idx[(i + 1) % n_v]
            key = (a, b) if a < b else (b, a)
            if key in seen:
                continue
            seen.add(key)
            p1, p2 = verts[a], verts[b]
            if p1.distance_to_point(p2) > 1e-9:
                segs.append(LineSegment3D.from_end_points(p1, p2))
                if max_edges and len(segs) >= max_edges:
                    return segs
    return segs


def polymesh_payload_to_vis_set(
    payload,
    identifier='BF_OpenFOAM_Mesh',
    include_wireframe=True,
):
    """Build a ``VisualizationSet`` from a ``butterfly openfoam load-mesh`` JSON payload.

    Creates per-patch ``DisplayMesh3D`` ``ContextGeometry`` layers colored by
    ``PATCH_TYPE_COLORS``, plus optional slice/wireframe ``DisplayLineSegment3D``
    layers, inner mesh wireframe, and sampled mesh points.

    Returns ``None`` if ``ladybug_display`` is not installed or no geometry is present.
    """
    if not isinstance(payload, dict):
        return None
    try:
        from ladybug_display.geometry3d import (
            DisplayLineSegment3D,
            DisplayMesh3D,
            DisplayPoint3D,
        )
        from ladybug_display.visualization import ContextGeometry, VisualizationSet
    except ImportError:
        return None

    layers = []
    wire_lines = []

    patches = payload.get('patches') or []
    for p in patches:
        if not isinstance(p, dict):
            continue
        m3d = compact_mesh_to_mesh3d(p.get('vertices'), p.get('faces'))
        if m3d is None:
            continue
        pname = str(p.get('name', 'patch'))
        ptype = str(p.get('patch_type', 'patch'))
        col = PATCH_TYPE_COLORS.get(ptype, PATCH_TYPE_COLORS['patch'])
        disp_mesh = DisplayMesh3D(m3d, color=col, display_mode='Surface')
        ctx = ContextGeometry('Patch_{}'.format(pname), [disp_mesh])
        ctx.display_name = '{} ({})'.format(pname, ptype)
        layers.append(ctx)

        if include_wireframe and len(wire_lines) < 50000:
            rem = 50000 - len(wire_lines)
            for seg in _mesh3d_wireframe_segments(m3d, max_edges=rem):
                wire_lines.append(DisplayLineSegment3D(seg, color=WIREFRAME_COLOR))

    inner_data = payload.get('inner_mesh')
    if isinstance(inner_data, dict):
        inner_m3d = compact_mesh_to_mesh3d(inner_data.get('vertices'), inner_data.get('faces'))
        if inner_m3d is not None:
            inner_ctx = ContextGeometry(
                'Inner_Mesh',
                [DisplayMesh3D(inner_m3d, color=INNER_MESH_COLOR, display_mode='Wireframe')],
            )
            inner_ctx.display_name = 'Inner Mesh'
            layers.append(inner_ctx)

    slice_data = payload.get('slice')
    if isinstance(slice_data, dict):
        slice_disp_lines = []
        for edge in (slice_data.get('edges') or []):
            if not edge or len(edge) != 2:
                continue
            p0 = Point3D(float(edge[0][0]), float(edge[0][1]), float(edge[0][2]))
            p1 = Point3D(float(edge[1][0]), float(edge[1][1]), float(edge[1][2]))
            if p0.distance_to_point(p1) > 1e-9:
                slice_disp_lines.append(
                    DisplayLineSegment3D(
                        LineSegment3D.from_end_points(p0, p1),
                        color=SLICE_EDGE_COLOR,
                    )
                )
        if slice_disp_lines:
            s_ctx = ContextGeometry('Slice_Edges', slice_disp_lines)
            s_ctx.display_name = 'Slice Edges'
            layers.append(s_ctx)
        elif slice_data.get('vertices') and slice_data.get('faces'):
            s_m3d = compact_mesh_to_mesh3d(slice_data.get('vertices'), slice_data.get('faces'))
            if s_m3d is not None:
                s_ctx = ContextGeometry(
                    'Slice_Mesh',
                    [DisplayMesh3D(s_m3d, color=SLICE_EDGE_COLOR, display_mode='Wireframe')],
                )
                s_ctx.display_name = 'Slice Mesh'
                layers.append(s_ctx)

    if include_wireframe and wire_lines:
        wf_ctx = ContextGeometry('Wireframe', wire_lines)
        wf_ctx.display_name = 'Wireframe'
        layers.append(wf_ctx)

    pts_raw = payload.get('points')
    if pts_raw:
        disp_pts = [
            DisplayPoint3D(Point3D(float(pt[0]), float(pt[1]), float(pt[2])), color=MESH_POINT_COLOR)
            for pt in pts_raw
            if pt is not None and len(pt) == 3
        ]
        if disp_pts:
            p_ctx = ContextGeometry('Mesh_Points', disp_pts)
            p_ctx.display_name = 'Mesh Points'
            layers.append(p_ctx)

    if not layers:
        return None
    return VisualizationSet(identifier, layers)


def checkmesh_sets_to_vis_set(failed_sets, identifier='BF_CheckMesh_Issues'):
    """Build a ``VisualizationSet`` highlighting failed ``checkMesh`` sets in red/orange.

    Creates ``DisplayMesh3D`` layers for ``faceSet`` / ``cellSet`` geometries and
    ``DisplayPoint3D`` layers for ``pointSet`` / ``cellSet`` centers.
    Returns ``None`` if ``ladybug_display`` is unavailable or no failed geometry exists.
    """
    if not failed_sets:
        return None
    try:
        from ladybug_display.geometry3d import DisplayMesh3D, DisplayPoint3D
        from ladybug_display.visualization import ContextGeometry, VisualizationSet
    except ImportError:
        return None

    if isinstance(failed_sets, dict):
        items = sorted(failed_sets.items())
    else:
        items = [
            (str(entry.get('name', 'failed_{}'.format(idx))), entry)
            for idx, entry in enumerate(failed_sets)
            if isinstance(entry, dict)
        ]

    default_col = Color(239, 68, 68)
    layers = []
    for set_name, entry in items:
        if not isinstance(entry, dict):
            continue
        col = FAILED_SET_COLORS.get(set_name, default_col)
        disp_geos = []

        m3d = compact_mesh_to_mesh3d(entry.get('vertices'), entry.get('faces'))
        if m3d is not None:
            disp_geos.append(DisplayMesh3D(m3d, color=col, display_mode='Surface'))

        for pt_key in ('points', 'centers'):
            pts_raw = entry.get(pt_key)
            if pts_raw:
                for pt in pts_raw:
                    if pt is not None and len(pt) == 3:
                        disp_geos.append(
                            DisplayPoint3D(
                                Point3D(float(pt[0]), float(pt[1]), float(pt[2])),
                                color=col,
                                radius=3,
                            )
                        )

        if disp_geos:
            count = entry.get('count', len(disp_geos))
            ctx = ContextGeometry('Failed_{}'.format(set_name), disp_geos)
            ctx.display_name = '{} ({})'.format(set_name, count)
            layers.append(ctx)

    if not layers:
        return None
    return VisualizationSet(identifier, layers)


__all__ = [
    'BC_GROUP_SPECS',
    'TYPE_GROUP_SPECS',
    'OTHER_BC_COLOR',
    'WIREFRAME_COLOR',
    'LABEL_COLOR',
    'PATCH_TYPE_COLORS',
    'FAILED_SET_COLORS',
    'SLICE_EDGE_COLOR',
    'INNER_MESH_COLOR',
    'MESH_POINT_COLOR',
    'extract_faces',
    'group_faces_by_bc',
    'group_faces_by_type',
    'face_wireframe_segments',
    'faces_by_bc_to_vis_set',
    'faces_by_type_to_vis_set',
    'face_label_plane_and_height',
    'face_labels_to_vis_set',
    'probe_result_to_vis_set',
    'sample_mesh',
    'streamline_vis_set',
    'peak_direction_vis_set',
    'result_context_to_vis_set',
    'faces_to_colored_rhino_mesh',
    'faces_to_rhino_wireframe',
    'compact_mesh_to_mesh3d',
    'polymesh_payload_to_vis_set',
    'checkmesh_sets_to_vis_set',
]
