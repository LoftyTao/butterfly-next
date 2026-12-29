# coding: utf-8
"""Grasshopper input adapters and reports for rectangular mesh workflows."""
from __future__ import absolute_import

from butterfly.geometry import BoundingBox3D, coerce_point3d
from butterfly.mesh import BlockMeshSettings
from butterfly.typing import is_text
from butterfly_grasshopper.rhinoutil import coerce_geometry, coerce_point


def mesh_point(value):
    """Unwrap Rhino/GhDoc points while leaving SDK points and tuples usable."""
    point = coerce_point(value)
    if point is None:
        return None
    if hasattr(point, 'X'):
        from ladybug_rhino.togeometry import to_point3d
        return to_point3d(point)
    return coerce_point3d(point)


def focus_bounds(items):
    """Union BF objects and Rhino geometry in the same coordinate system."""
    points = []
    for item in items or ():
        obj = coerce_geometry(item)
        bounds = getattr(obj, 'bounding_box', None)
        if isinstance(obj, BoundingBox3D):
            bounds = obj
        if bounds is not None:
            points.extend((bounds.min_point, bounds.max_point))
        elif hasattr(obj, 'GetBoundingBox'):
            box = obj.GetBoundingBox(True)
            points.extend((mesh_point(box.Min), mesh_point(box.Max)))
        else:
            geo = getattr(obj, 'geometry', obj)
            if not hasattr(geo, 'min') or not hasattr(geo, 'max'):
                raise TypeError('Connect BF Face, Room, Refinement Region or geometry to focus_.')
            points.extend((geo.min, geo.max))
    return BoundingBox3D.from_points(points) if points else None


def _axis(values, fallback):
    """Read a ratio or consecutive triples from sliders or a multiline panel."""
    numbers = []
    for value in values or ():
        if is_text(value):
            numbers.extend(float(v) for v in value.replace(',', ' ').split())
        else:
            numbers.append(value)
    if not numbers:
        return fallback
    if len(numbers) == 1:
        return numbers[0]
    if len(numbers) % 3:
        raise ValueError('Use a ratio or triples of length weight, cell weight, end/start ratio.')
    return [numbers[i:i + 3] for i in range(0, len(numbers), 3)]


def graded_block(block, x=None, y=None, z=None, counts=None):
    """Return a new block with selective overrides, preserving untouched axes."""
    if not isinstance(block, BlockMeshSettings):
        raise TypeError('Connect a rectangular block_mesh to _block_mesh.')
    grading = [_axis(v, g) for v, g in zip((x, y, z), block.grading)]
    return BlockMeshSettings(block.min_point, block.max_point, block.cell_size,
                             counts or block.n_cells, grading)


def block_summary(block):
    """Compact report of background resolution, including multi-grading."""
    nx, ny, nz = block.resolved_n_cells
    lines = ['Background: {} x {} x {} = {} cells (before snappyHexMesh).'.format(
        nx, ny, nz, nx * ny * nz)]
    for axis, grading in zip('XYZ', block.grading):
        if isinstance(grading, tuple):
            text = ' '.join('({:.5g} {:.5g} {:.5g})'.format(a, b, r)
                            for a, b, r in grading)
        else:
            text = '{:.5g}'.format(grading)
        lines.append('{} grading: {}'.format(axis, text))
    return lines
