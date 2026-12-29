# coding: utf-8
"""Adapters for boundary curves, local grading and extruded block meshes."""
from __future__ import absolute_import

from collections import OrderedDict

from ladybug_geometry.geometry3d.mesh import Mesh3D
from butterfly.boundarycondition import BoundaryCondition, VelocityInletBC, VelocityProfile
from butterfly.extrusion import ExtrudedLayout
from butterfly.mesh import MeshSettings
from butterfly.typing import clean_identifier, float_strictly_positive, int_in_range

from .boundaryutil import inlet_velocity
from .meshutil import mesh_point
from .rhinoutil import coerce_geometry


def profile_inlet(inlet, axis, factors, positions, origin):
    """Return a duplicated VelocityInletBC with a spatial VelocityProfile attached."""
    if not isinstance(inlet, VelocityInletBC):
        raise TypeError('Connect a velocity inlet from BF Inlet or BF HVAC Inlet.')
    result = inlet.duplicate()
    result.profile = VelocityProfile(inlet_velocity(axis), factors,
                                     positions or None, 0.0 if origin is None else origin)
    return result


def _curves(objects):
    unpacked = []
    for value in objects or ():
        curve = coerce_geometry(value)
        if hasattr(curve, 'From') and hasattr(curve, 'To'):
            unpacked.append((mesh_point(curve.From), mesh_point(curve.To)))
        elif hasattr(curve, 'PointAtStart'):
            a, b = mesh_point(curve.PointAtStart), mesh_point(curve.PointAtEnd)
            if curve.IsLinear(1.e-8):
                unpacked.append((a, b))
            elif curve.TryGetArc()[0]:
                unpacked.append((a, b, mesh_point(curve.PointAtNormalizedLength(0.5))))
            else:
                raise ValueError('Explode polycurves into one line or circular arc per edge.')
        elif hasattr(curve, 'MidPoint') and hasattr(curve, 'StartPoint'):
            unpacked.append((mesh_point(curve.StartPoint), mesh_point(curve.EndPoint),
                             mesh_point(curve.MidPoint)))
        elif isinstance(curve, (list, tuple)) and len(curve) in (2, 3):
            unpacked.append(tuple(mesh_point(p) for p in curve))
        else:
            raise TypeError('Connect lines or circular arcs along the block edges.')
    if not unpacked:
        raise ValueError('Provide at least one edge.')
    return tuple(unpacked)


class EdgeBoundary(object):
    """Named group of planar boundary edges paired with a Butterfly BoundaryCondition."""

    def __init__(self, curves, identifier, condition):
        if not isinstance(condition, BoundaryCondition):
            raise TypeError('Connect a Butterfly boundary condition.')
        self.edges = _curves(curves)
        self.identifier = clean_identifier(identifier)
        self.condition = condition

    def ToString(self):
        """Overwrite .NET ToString."""
        return 'EdgeBoundary({}, {} edges)'.format(self.identifier, len(self.edges))


class EdgeGrading(object):
    """Structured strip cell count and expansion ratio applied along directed edges."""

    def __init__(self, curves, count, ratio):
        self.edges = _curves(curves)
        self.count = int_in_range(count, 1, 10000000, 'cell count')
        if self.count != float(count):
            raise ValueError('The cell count must be a whole number.')
        self.ratio = float_strictly_positive(1 if ratio is None else ratio, 'ratio')

    def ToString(self):
        """Overwrite .NET ToString."""
        return 'EdgeGrading({} cells, ratio {:g})'.format(self.count, self.ratio)


def extrude(quads, boundaries, grading, depth, cell_size, tolerance):
    """Build a 2D extruded MeshSettings and patch Face list from planar quads."""
    mesh = coerce_geometry(quads)
    if not isinstance(mesh, Mesh3D):
        from ladybug_rhino.togeometry import to_mesh3d
        # Rhino's mesh indexer returns Point3f even on meshes that store
        # Point3d vertices. Use the latter to match precise boundary curves.
        vertices = getattr(mesh, 'Vertices', None)
        mesh = to_mesh3d(mesh)
        if getattr(vertices, 'UseDoublePrecisionVertices', False):
            points = tuple(mesh_point(p) for p in vertices.ToPoint3dArray())
            mesh = Mesh3D(points, mesh.faces)
    patches, conditions = OrderedDict(), {}
    for item in boundaries:
        if not isinstance(item, EdgeBoundary):
            raise TypeError('Connect BF Edge Boundary objects.')
        key = item.identifier
        if key in patches:
            raise ValueError('Merge edges with the same name into one BF Edge Boundary.')
        patches[key], conditions[key] = item.edges, item.condition
    divisions = []
    for item in grading or ():
        if not isinstance(item, EdgeGrading):
            raise TypeError('Connect BF Edge Grading objects.')
        divisions.append((item.edges, item.count, item.ratio))
    layout = ExtrudedLayout.from_curves(mesh, depth, cell_size, patches, divisions,
                                        1.e-6 if tolerance is None else tolerance)
    return MeshSettings(backend='blockMesh', extrusion=layout), layout.surfaces(conditions)
