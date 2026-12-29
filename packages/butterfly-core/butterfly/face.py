# coding: utf-8
"""Face alias for BoundarySurface and normal-based surface type inference (LBT parity)."""
import math

from .geometry import coerce_vector3d
from .surface import BoundarySurface, SURFACE_TYPES
from .typing import float_in_range

Face = BoundarySurface
FACE_TYPES = SURFACE_TYPES


def infer_surface_type_from_normal(normal, angle_tolerance=45.0):
    """Infer semantic CFD surface type (``'Roof'``, ``'Floor'``, or ``'Wall'``) from normal.

    Follows the Ladybug Tools / Honeybee convention based on the Z-component of the
    unit surface normal vector:

    - Within ``angle_tolerance`` degrees of ``+Z`` (upward normal): ``'Roof'``
    - Within ``angle_tolerance`` degrees of ``-Z`` (downward normal): ``'Floor'``
    - Otherwise: ``'Wall'``

    Args:
        normal: A ``Vector3D``, dict, or 3-tuple ``(nx, ny, nz)`` surface normal.
        angle_tolerance: Maximum angular deviation from vertical ``+Z`` / ``-Z`` in
            degrees within ``[0.0, 90.0]`` (default: ``45.0``).

    Returns:
        One of ``'Roof'``, ``'Floor'``, or ``'Wall'``.
    """
    vec = coerce_vector3d(normal, 'normal')
    mag = vec.magnitude
    if mag <= 0.0:
        return 'Wall'
    tol = float_in_range(angle_tolerance, 0.0, 90.0, 'angle_tolerance')
    nz = max(-1.0, min(1.0, vec.z / mag))
    angle_from_z = math.degrees(math.acos(nz))
    if nz > 0.0 and angle_from_z <= tol:
        return 'Roof'
    if nz < 0.0 and (180.0 - angle_from_z) <= tol:
        return 'Floor'
    return 'Wall'


def get_surface_type_from_normal(normal, roof_angle=60.0, floor_angle=120.0):
    """Infer surface type from angle between ``+Z`` axis and normal (Honeybee convention).

    Angles in ``[0, roof_angle)`` map to ``'Roof'``, angles in
    ``[roof_angle, floor_angle)`` map to ``'Wall'``, and angles ``>= floor_angle``
    map to ``'Floor'``.

    Args:
        normal: A ``Vector3D``, dict, or 3-tuple ``(nx, ny, nz)`` surface normal.
        roof_angle: Angle from ``+Z`` in ``[0.0, 90.0]`` below which faces are
            classified as ``'Roof'`` (default: ``60.0``).
        floor_angle: Angle from ``+Z`` in ``[90.0, 180.0]`` at or above which faces
            are classified as ``'Floor'`` (default: ``120.0``).

    Returns:
        One of ``'Roof'``, ``'Floor'``, or ``'Wall'``.
    """
    vec = coerce_vector3d(normal, 'normal')
    mag = vec.magnitude
    if mag <= 0.0:
        return 'Wall'
    r_ang = float_in_range(roof_angle, 0.0, 90.0, 'roof_angle')
    f_ang = float_in_range(floor_angle, 90.0, 180.0, 'floor_angle')
    nz = max(-1.0, min(1.0, vec.z / mag))
    angle = math.degrees(math.acos(nz))
    if angle < r_ang:
        return 'Roof'
    if angle >= f_ang:
        return 'Floor'
    return 'Wall'


__all__ = [
    'Face',
    'FACE_TYPES',
    'infer_surface_type_from_normal',
    'get_surface_type_from_normal',
]
