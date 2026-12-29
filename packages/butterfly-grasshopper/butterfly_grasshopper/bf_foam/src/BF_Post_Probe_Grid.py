# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create a decoupled post-processing ProbeCloud from a Rhino Mesh, Point3d list,
Honeybee Radiance SensorGrid, or .pts file.
_
ProbeCloud executes strictly on demand after solver convergence via
"foamPostProcess -func" (never injected into controlDict), preserving 1:1
Mesh3D topology and indexing even for out-of-domain points.
-

    Args:
        _geo: A Rhino Mesh, list of Rhino Point3d objects, Honeybee Radiance
            SensorGrid, or file path to a Radiance .pts file.
        _name_: Optional text identifier for the ProbeCloud.
            (Default: "probe_grid").
        _fields_: Optional list of OpenFOAM field names to sample (for example,
            ["U", "p", "T", "w", "k", "CO2"]). (Default: ["U", "p"]).
        _offset_: Optional offset distance in metres along mesh face normals
            (or +Z for points), such as 1.5 m for pedestrian height.
            (Default: 0.0 m).
        _interp_: Optional text selecting the OpenFOAM sets interpolation
            scheme. Choose from:
            * cellPoint (default)
            * cell
            * cellPointFace
            * pointMVC
        _use_centroids_: Boolean to sample at mesh face centroids (True) or
            mesh vertices (False) when _geo is a Mesh. (Default: True).
        subdivide_: Optional positive integer subdivisions per sampling mesh
            edge. Re-run post-processing to sample subdivided points.
            (Default: 1).

    Returns:
        report: Reports, errors, warnings, etc.
        probe_cloud: A Butterfly ProbeCloud object ready for "BF Model" or
            "BF Run PostProcess".
        points: Preview list of Rhino Point3d sampling locations.
"""

ghenv.Component.Name = 'BF Post Probe Grid'
ghenv.Component.NickName = 'PostProbeGrid'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '8 :: Post-Process'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

import os

try:
    from ladybug_geometry.geometry3d.mesh import Mesh3D
    from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_geometry:\n\t{}'.format(e))

try:
    from butterfly.probe import ProbeCloud
    from butterfly.typing import clean_identifier, is_text
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import all_required_inputs
    from ladybug_rhino.togeometry import to_mesh3d, to_point3d
    from ladybug_rhino.fromgeometry import from_point3d
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))


try:
    from butterfly_grasshopper.rhinoutil import coerce_geometry, coerce_point
except ImportError:
    def coerce_geometry(x):
        return x
    def coerce_point(x):
        return x

if all_required_inputs(ghenv.Component):
    raw_name = _name_ if _name_ else 'probe_grid'
    ident = clean_identifier(raw_name)
    fields = tuple(str(f) for f in _fields_) if _fields_ else ('U', 'p')
    offset = float(_offset_) if _offset_ is not None else 0.0
    interp = str(_interp_) if _interp_ else 'cellPoint'
    use_centroids = True if _use_centroids_ is None else bool(_use_centroids_)
    divisions = globals().get('subdivide_')
    if divisions is None:
        divisions = 1

    # Unwrap 1-element list when Grasshopper list-access delivers a single path/SensorGrid/Mesh
    geo_in = _geo
    if isinstance(geo_in, (list, tuple)) and len(geo_in) == 1:
        first = coerce_geometry(geo_in[0])
        if (
            is_text(first)
            or isinstance(first, Mesh3D)
            or hasattr(first, 'sensors')
            or hasattr(first, 'Faces')
        ):
            geo_in = first
        else:
            geo_in = [first]
    elif not isinstance(geo_in, (list, tuple)):
        geo_in = coerce_geometry(geo_in)
    if float(divisions) != 1 and not (isinstance(geo_in, Mesh3D) or hasattr(geo_in, 'Faces')):
        raise ValueError('subdivide_ requires a sampling mesh. Sensor points stay fixed.')

    # Case 1: Radiance .pts file path
    if is_text(geo_in) and os.path.isfile(geo_in):
        probe_cloud = ProbeCloud.from_radiance_pts(
            identifier=ident,
            pts_file_path=geo_in,
            fields=fields,
            interpolation_scheme=interp,
        )
    # Case 2: Honeybee Radiance SensorGrid (duck-typed for IronPython/CPython)
    elif hasattr(geo_in, 'sensors') and hasattr(geo_in, 'identifier'):
        pts = [s.pos for s in geo_in.sensors]
        if offset != 0.0:
            vec = Vector3D(0.0, 0.0, offset)
            pts = [p.move(vec) for p in pts]
        probe_cloud = ProbeCloud(
            identifier=ident,
            points=pts,
            fields=fields,
            mesh=getattr(geo_in, 'mesh', None),
            interpolation_scheme=interp,
            display_name=raw_name,
            user_data={'hb_sensor_grid': geo_in.identifier},
        )
    # Case 3: List of points
    elif isinstance(geo_in, (list, tuple)):
        pts = []
        for item in geo_in:
            if item is None:
                continue
            item = coerce_point(item)
            pt = item if isinstance(item, Point3D) else to_point3d(item)
            if offset != 0.0:
                pt = pt.move(Vector3D(0.0, 0.0, offset))
            pts.append(pt)
        probe_cloud = ProbeCloud.from_points(
            identifier=ident,
            points=pts,
            fields=fields,
            interpolation_scheme=interp,
        )
        probe_cloud.display_name = raw_name
    # Case 4: Ladybug Mesh3D or Rhino Mesh
    else:
        mesh3d = geo_in if isinstance(geo_in, Mesh3D) else to_mesh3d(geo_in)
        probe_cloud = ProbeCloud.from_mesh3d(
            identifier=ident,
            mesh=mesh3d,
            fields=fields,
            offset=offset,
            use_face_centroids=use_centroids,
            interpolation_scheme=interp,
            subdivide=divisions,
        )
        probe_cloud.display_name = raw_name

    points = [from_point3d(p) for p in probe_cloud.points]
    print('ProbeCloud "{}" ({} points, fields={})'.format(
        probe_cloud.identifier, len(probe_cloud.points), list(probe_cloud.fields)
    ))
