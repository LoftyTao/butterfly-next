# coding: utf-8
"""Input conversion shared by the quick Grasshopper boundary components."""
from __future__ import absolute_import, print_function

from ladybug_geometry.geometry3d.pointvector import Vector3D

from butterfly.typing import float_in_range
from butterfly_grasshopper.rhinoutil import coerce_vector


def temperature_k(value, port='_temperature_c_'):
    """Convert a supplied Celsius value without treating zero as an empty port."""
    celsius = float_in_range(value, input_name=port)
    if celsius <= -273.15:
        raise ValueError('{} must be above -273.15 C.'.format(port))
    return celsius + 273.15


def inlet_velocity(value):
    """Keep the direction and speed of one Rhino, Ladybug or XYZ vector."""
    vec = coerce_vector(value)
    if isinstance(vec, Vector3D):
        xyz = (vec.x, vec.y, vec.z)
    elif isinstance(vec, (list, tuple)) and len(vec) == 3:
        xyz = vec
    elif all(hasattr(vec, a) for a in ('X', 'Y', 'Z')) and getattr(vec, 'IsValid', True):
        xyz = (vec.X, vec.Y, vec.Z)
    else:
        raise TypeError('Connect one XYZ vector in m/s to _velocity.')
    xyz = tuple(float_in_range(v, input_name='_velocity') for v in xyz)
    if not any(xyz):
        raise ValueError('_velocity must be a non-zero vector pointing into the domain.')
    return Vector3D(xyz[0], xyz[1], xyz[2])


def warn_invalid_bc(component, give_warning, error):
    """Report invalid local inputs before the downstream face can use its default."""
    msg = u'{}: {}'.format(component.Name, error)
    give_warning(component, msg)
    print(u'[ERROR] {} No bc produced. Check the inputs before solving.'.format(msg))
