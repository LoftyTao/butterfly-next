# coding: utf-8
"""Integrated patch forces and numerical measurements from OpenFOAM histories."""
from __future__ import division

import io
import math
import re

from .geometry import coerce_vector3d
from .typing import float_in_range, float_strictly_positive, is_text, valid_identifier


class ForceCoefficients(object):
    """Normalize integrated forces by 0.5 rho Uref² Aref and specify the axes."""
    __slots__ = ('patches', 'velocity', 'length', 'area', 'lift', 'origin')

    def __init__(self, patches, velocity, length, area, lift=None, origin=(0, 0, 0)):
        if is_text(patches):
            patches = [patches]
        self.patches = tuple(valid_identifier(p, 'force patch') for p in patches)
        if not self.patches or len(set(self.patches)) != len(self.patches):
            raise ValueError('Provide one or more distinct force patches.')
        self.velocity = coerce_vector3d(velocity, 'reference velocity')
        float_strictly_positive(self.velocity.magnitude, 'reference speed')
        self.length = float_strictly_positive(length, 'reference length')
        self.area = float_strictly_positive(area, 'reference area')
        self.origin = tuple(float_in_range(x, input_name='origin') for x in origin)
        if len(self.origin) != 3:
            raise ValueError('The moment origin needs three coordinates.')
        self.lift = coerce_vector3d(lift if lift is not None else (0, 1, 0), 'lift axis')
        float_strictly_positive(self.lift.magnitude, 'lift axis length')
        self.lift = self.lift.normalize()
        if abs(self.lift.dot(self.velocity.normalize())) > 1.e-6:
            raise ValueError('Lift direction must be perpendicular to the reference velocity.')

    def to_dict(self):
        return dict(type='ForceCoefficients', patches=list(self.patches), velocity=list(self.velocity),
                    length=self.length, area=self.area, lift=list(self.lift), origin=list(self.origin))

    @classmethod
    def from_dict(cls, data):
        if data.get('type') != 'ForceCoefficients':
            raise ValueError('Expected ForceCoefficients.')
        return cls(data['patches'], data['velocity'], data['length'], data['area'],
                   data.get('lift'), data.get('origin', (0, 0, 0)))

    def ToString(self):
        return 'ForceCoefficients({})'.format(', '.join(self.patches))


def read_coefficients(path, start=None, end=None):
    """Read a forceCoeffs file or its multiline text, with columns in any order."""
    if is_text(path) and '\n' in path:
        return _coefficient_rows(path.splitlines(), start, end)
    with io.open(path, encoding='utf-8') as stream:
        return _coefficient_rows(stream, start, end)


def _coefficient_rows(stream, start, end):
    times, drag, lift = [], [], []
    indices, metadata = None, {}
    for row in stream:
        cols = row.split()
        if not cols:
            continue
        if cols[0].startswith('#'):
            ref = re.match(r'#\s*(lRef|magUInf)\s*:\s*(\S+)', row.lstrip())
            if ref:
                metadata[ref.group(1)] = float_strictly_positive(ref.group(2))
            names = row.lstrip('# \t').lower().split()
            if names[:1] == ['time']:
                indices = [names.index(k) for k in ('time', 'cd', 'cl')]
            continue
        if indices is None or len(cols) <= max(indices):
            raise ValueError('Missing forceCoeffs header or incomplete row.')
        t, cd, cl = (float_in_range(cols[i], input_name='force history') for i in indices)
        if (start is not None and t < start) or (end is not None and t > end):
            continue
        if times and times[-1] >= t:
            raise ValueError('Expected strictly increasing times in one force history.')
        times.append(t)
        drag.append(cd)
        lift.append(cl)
    if not times:
        raise ValueError('No force samples in the selected interval.')
    return times, drag, lift, metadata


def shedding_frequency(times, lift, length, speed):
    """Frequency and St from rising crossings of mean lift over a chosen window."""
    if len(lift) != len(times) or not times:
        raise ValueError('Expected one lift measurement per time.')
    if any(t >= u for t, u in zip(times, times[1:])):
        raise ValueError('Times must be strictly increasing.')
    length = float_strictly_positive(length, 'reference length')
    speed = float_strictly_positive(speed, 'reference speed')
    if max(lift) - min(lift) < 1.e-8:
        return None, None, 0
    baseline = sum(lift) / len(lift)
    crossings = []
    for i, v in enumerate(lift[1:]):
        u = lift[i]
        if u <= baseline < v:
            crossings.append(times[i] + (times[i+1] - times[i]) * (baseline - u) / (v - u))
    cycles = max(0, len(crossings) - 1)
    if cycles < 2:
        return None, None, cycles
    f = cycles / (crossings[-1] - crossings[0])
    return f, f * length / speed, cycles
