"""Build replaceable BFJSON and probe inputs for the channel studies.

Only the example owns the layout and physical parameters. This file writes
inputs. The same openfoam solve-model and probe-series commands work with
unrelated models created by the SDK or exported from Grasshopper.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from ladybug_geometry.geometry3d import Mesh3D, Point3D

from butterfly.boundarycondition import PressureOutletBC, VelocityInletBC, VelocityProfile, WallBC
from butterfly.extrusion import ExtrudedLayout
from butterfly.forces import ForceCoefficients
from butterfly.mesh import MeshSettings
from butterfly.model import Model
from butterfly.probe import ProbeCloud
from butterfly.solver import incompressible_settings

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools' / 'example_builder'))
from channel import channel, resolution


def build_model(shape='circle', mean=.2, nu=.001, step=None, end=None,
                divisions=(28, 18, 168), width=.1, length=2.2, height=.41, depth=.01):
    cx, cy = .2, .2
    points, faces, boundaries, strips = channel(length, height, cx, cy, width, shape)
    quads = Mesh3D([Point3D(*pt) for pt in points], faces)
    inlet = VelocityInletBC((mean, 0, 0))
    inlet.profile = VelocityProfile((0, 1, 0), [0., 6./height, -6./height**2])
    conditions = dict(inlet=inlet, outlet=PressureOutletBC(), walls=WallBC())
    force = None
    if shape == 'open':
        edge_size = .02
        rules = dict(stream=(110, 1.), span=(41, 1.))
    else:
        conditions['body'] = WallBC()
        force = ForceCoefficients('body', (mean, 0, 0), width, width*depth,
                                  origin=(cx, cy, depth/2))
        edge_size, rules = resolution(width, divisions)
    grading = [(strips[k], n, ratio) for k, (n, ratio) in rules.items()]
    layout = ExtrudedLayout.from_curves(quads, depth, edge_size, boundaries, grading)
    steady = step is None
    if end is None:
        end = 2500 if steady else 30.
    interval = min(end, 250 if steady else .04)
    settings = incompressible_settings(nu, end, step, interval, 2 if steady else 12, force)
    return Model('channel', layout.surfaces(conditions), study_type='indoor',
                 mesh_settings=MeshSettings(backend='blockMesh', extrusion=layout),
                 solver_settings=settings)


def duct_model(mean=.4, nu=.005, step=None, end=None, length=3., height=1.,
               contraction=.3, depth=.04, stream=96, span=32):
    """Single XZ quad with a circular roof and an asymmetric inlet table."""
    if not 0 < contraction < min(height, length/2):
        raise ValueError('The curved roof must remain above the floor')
    a,b,c,d = (0,0,0),(length,0,0),(length,0,height),(0,0,height)
    throat = (length/2,0,height-contraction)
    quads = Mesh3D([Point3D(*pt) for pt in (a,b,c,d)], [(0,1,2,3)])
    sides = dict(inlet=[(d,a)], outlet=[(b,c)], walls=[(a,b),(c,d,throat)])
    grading = [([(a,b)], stream, 1.), ([(b,c)], span, 1.)]
    layout = ExtrudedLayout.from_curves(quads, depth, .03, sides, grading)
    inlet = VelocityInletBC((mean,0,0))
    inlet.profile = VelocityProfile((0,0,1), (0,1,1.5,1.2,0),
                                    tuple(height*v for v in (0,.2,.5,.8,1.)))
    conditions = dict(inlet=inlet, outlet=PressureOutletBC(), walls=WallBC())
    if end is None:
        end = 2500 if step is None else 30.
    settings = incompressible_settings(nu, end, step, min(end,250 if step is None else .04),
                                       2 if step is None else 12)
    return Model('channel_duct', layout.surfaces(conditions), study_type='indoor',
                 mesh_settings=MeshSettings(backend='blockMesh', extrusion=layout),
                 solver_settings=settings)


def section(model, nx=None, ny=None):
    """Independent regular grid. It deliberately includes the obstacle footprint."""
    layout = model.mesh_settings.extrusion
    end = layout.mesh.max
    vertical = layout.translation.y < 0
    if nx is None:
        nx = 151 if vertical else 220
    if ny is None:
        ny = 100 if vertical else 41
    points = [Point3D(end.x*i/nx, -layout.depth/2, end.z*j/ny) if vertical else
              Point3D(end.x*i/nx, end.y*j/ny, layout.depth/2)
              for j in range(ny+1) for i in range(nx+1)]
    faces = []
    for j in range(ny):
        for i in range(nx):
            a = j*(nx+1)+i
            faces.append((a, a+1, a+nx+2, a+nx+1))
    fields = ('U', 'p', 'omegaY' if vertical else 'omegaZ')
    return ProbeCloud.from_mesh3d('section', Mesh3D(points, faces), fields=fields)


def write_inputs(folder, model):
    root = Path(folder).resolve()
    root.mkdir(parents=True, exist_ok=False)
    data = dict(case_dir=str(root/'case'), probe_cloud=section(model).to_dict(),
                times='latest' if model.solver_settings.steady else 'all')
    for path, obj in (('model.bfjson', model.to_dict()), ('probe.json', data)):
        (root/path).write_text(json.dumps(obj, allow_nan=False), encoding='utf-8')
    print(root, model.mesh_settings.extrusion.cell_count, 'cells')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    p.add_argument('--shape', choices=('circle', 'square', 'open', 'duct'), default='circle')
    p.add_argument('--mean', type=float, help='Mean inlet speed in m/s')
    p.add_argument('--nu', type=float, help='Kinematic viscosity in m2/s')
    p.add_argument('--contraction', type=float, help='Reduction in duct height in m')
    p.add_argument('--step', type=float, help='Transient time step in s. Omit for steady flow.')
    p.add_argument('--end', type=float, help='Number of iterations or physical end time')
    p.add_argument('--divisions', type=int, nargs=3,
                   metavar=('AROUND', 'RADIAL', 'WAKE'))
    args = p.parse_args()
    data = {k:v for k,v in vars(args).items() if v is not None and k not in ('shape','folder')}
    if 'contraction' in data and args.shape != 'duct':
        p.error('--contraction is a height control for the duct')
    if 'divisions' in data and args.shape not in ('circle','square'):
        p.error('--divisions specifies the three strips around a post')
    model = duct_model(**data) if args.shape == 'duct' else build_model(args.shape, **data)
    write_inputs(args.folder, model)
