# coding: utf-8
"""Editable example geometry shared by the native Grasshopper and SDK examples.

All coordinates are metres. Only this drawing knows the dimensions of the
benchmark. The mesh and solver components receive ordinary points and curves.
"""
from __future__ import division

import math


def channel(length, height, cx, cy, diameter, shape):
    """Return quad corners, boundary curves and directed edges for grading."""
    if shape == 'open':
        pts = [(0., 0., 0.), (length, 0., 0.), (length, height, 0.), (0., height, 0.)]
        return pts, [(0, 1, 2, 3)], {
            'inlet': [(pts[0], pts[3])], 'outlet': [(pts[1], pts[2])],
            'walls': [(pts[0], pts[1]), (pts[2], pts[3])]}, {
                'stream': [(pts[0], pts[1])], 'span': [(pts[0], pts[3])]}
    if shape not in ('circle', 'square'):
        raise ValueError('Choose an open, circular or square section.')
    d = diameter
    if not (0 < d < cx and d < cy < height-d and cx+2*d < length):
        raise ValueError('The obstacle and its mesh transition must fit in the channel.')
    xs = (0., cx-d, cx+d, cx+2*d, length)
    ys = (0., cy-d, cy+d, height)
    pts = [(x, y, 0.) for y in ys for x in xs]
    r = d/2
    half = r/math.sqrt(2) if shape == 'circle' else r
    pts.extend((cx+u*half, cy+v*half, 0.) for u, v in ((-1,-1),(1,-1),(1,1),(-1,1)))
    quads, walls, inlet, outlet, body = [], [], [], [], []
    for j in range(3):
        for i in range(4):
            if i == j == 1:
                continue
            a = 5*j+i
            quads.append((a, a+1, a+6, a+5))
            if i == 0:
                inlet.append((pts[a], pts[a+5]))
            if i == 3:
                outlet.append((pts[a+1], pts[a+6]))
            if j == 0:
                walls.append((pts[a], pts[a+1]))
            if j == 2:
                walls.append((pts[a+6], pts[a+5]))
    outer = (6, 7, 12, 11)
    for i, (u, v) in enumerate(((0,-1),(1,0),(0,1),(-1,0))):
        j = (i+1) % 4
        quads.append((20+i, outer[i], outer[j], 20+j))
        edge = (pts[20+i], pts[20+j])
        if shape == 'circle':
            edge += ((cx+u*r, cy+v*r, 0.),)
        body.append(edge)
    sides = dict(inlet=inlet, outlet=outlet, walls=walls, body=body)
    # Each directed edge sets the count on its whole connected strip.
    guides = dict(around=[(pts[a], pts[b]) for a, b in ((1,2),(5,10),(9,14),(16,17))],
                  radial=[(pts[20], pts[6])], wake=[(pts[3], pts[4])])
    return pts, quads, sides, guides


def resolution(diameter, divisions):
    arc, radial, wake = divisions
    return 2.08*diameter/arc, dict(around=(arc,1.), radial=(radial,5.), wake=(wake,2.6))
