# Butterfly: A Plugin for CFD & Environmental Analysis (GPL)
# This file is part of Butterfly.
#
# Copyright (c) 2026, Ladybug Tools.
# You should have received a copy of the GNU Affero General Public License
# along with Butterfly; If not, see <http://www.gnu.org/licenses/>.
#
# @license AGPL-3.0-or-later <https://spdx.org/licenses/AGPL-3.0-or-later>

"""
Create a post-processing CuttingPlane, IsoSurface, or StreamLines sampling
query.
_
Defines on-demand OpenFOAM foamPostProcess surface or streamline sampling
objects that execute against converged results without re-running the CFD
solver.
-

    Args:
        _kind_: Optional text selecting the sampling query type. Choose from:
            * cutting_plane (default)
            * iso_surface
            * stream_lines
            * plane_and_streamlines (samples both from one component)
        _name_: Optional text identifier for the sampling object. Defaults to
            the selected kind (combined mode appends "_lines" for streamlines).
        _origin_: Rhino Point3d or Plane specifying the origin for
            "cutting_plane". (Default: (0, 0, 1.5)).
        _normal_: Rhino Vector3d specifying the plane normal for
            "cutting_plane". (Default: (0, 0, 1)).
        offsets_: Optional list of parallel plane offset distances in metres
            for "cutting_plane".
        _iso_field_: Optional text field name for "iso_surface" (for example,
            "U", "T", or "p"). (Default: "U").
        _iso_value_: Optional number for the scalar contour value of
            "iso_surface". (Default: 2.0).
        seed_points_: Optional list of Rhino Point3d seed coordinates for
            "stream_lines".
        _direction_: Optional text selecting streamline integration direction.
            Choose from:
            * both (default)
            * forward
            * backward
        _life_time_: Optional positive integer for maximum streamline
            integration steps. (Default: 1000).
        _fields_: Optional list of OpenFOAM field names to sample on the
            surface or streamlines. (Default: ["U", "p"]).

    Returns:
        report: Reports, errors, warnings, etc.
        sampler: A Butterfly CuttingPlane, IsoSurface, or StreamLines object
            (or PostProcessSettings in combined mode) ready for
            "BF Run PostProcess" samplers_.
"""

ghenv.Component.Name = 'BF Cutting Plane'
ghenv.Component.NickName = 'CuttingPlane'
ghenv.Component.Message = '0.1.0'
ghenv.Component.Category = 'Butterfly'
ghenv.Component.SubCategory = '8 :: Post-Process'
ghenv.Component.AdditionalHelpFromDocStrings = '1'

try:
    from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_geometry:\n\t{}'.format(e))

try:
    from butterfly.probe import CuttingPlane, IsoSurface, PostProcessSettings, StreamLines
    from butterfly.typing import clean_identifier
except ImportError as e:
    raise ImportError('\nFailed to import butterfly:\n\t{}'.format(e))

try:
    from ladybug_rhino.grasshopper import turn_off_old_tag
    from ladybug_rhino.togeometry import to_plane, to_point3d, to_vector3d
except ImportError as e:
    raise ImportError('\nFailed to import ladybug_rhino:\n\t{}'.format(e))

try:
    from butterfly_grasshopper.rhinoutil import coerce_geometry, coerce_point, coerce_vector
except ImportError:
    def coerce_geometry(x):
        return x
    def coerce_point(x):
        return x
    def coerce_vector(x):
        return x

turn_off_old_tag(ghenv.Component)


def _to_pt(val, default):
    val = coerce_point(val)
    if val is None:
        return default
    if isinstance(val, Point3D):
        return val
    if isinstance(val, (list, tuple)) and len(val) == 3:
        return Point3D(float(val[0]), float(val[1]), float(val[2]))
    return to_point3d(val)


def _to_vec(val, default):
    val = coerce_vector(val)
    if val is None:
        return default
    if isinstance(val, Vector3D):
        return val
    if isinstance(val, (list, tuple)) and len(val) == 3:
        return Vector3D(float(val[0]), float(val[1]), float(val[2]))
    return to_vector3d(val)


kind = str(_kind_).strip().lower() if _kind_ else 'cutting_plane'
combined = kind == 'plane_and_streamlines'
raw_name = _name_ if _name_ else ('cutting_plane' if combined else kind)
ident = clean_identifier(raw_name)
fields = tuple(str(f) for f in _fields_) if _fields_ else ('U', 'p')

def _stream_query(identifier):
    seeds = [_to_pt(p, Point3D(0.0, 0.0, 1.5)) for p in (seed_points_ or []) if p is not None]
    if not seeds:
        raise ValueError('Connect seed_points_ to sample streamlines.')
    return StreamLines(
        identifier=identifier, seed_points=seeds, velocity_field='U', fields=fields,
        direction=str(_direction_) if _direction_ else 'both',
        life_time=int(_life_time_) if _life_time_ is not None else 1000,
        display_name=raw_name,
    )


if combined or kind in ('cutting_plane', 'plane', 'slice'):
    origin = Point3D(0.0, 0.0, 1.5)
    normal = Vector3D(0.0, 0.0, 1.0)
    origin_raw = coerce_geometry(_origin_) if _origin_ is not None else None
    if origin_raw is not None and hasattr(origin_raw, 'ZAxis') and hasattr(origin_raw, 'Origin'):
        pl = to_plane(origin_raw)
        origin = pl.o
        normal = pl.n
    else:
        origin = _to_pt(origin_raw, origin)
        normal = _to_vec(_normal_, normal)
    offsets = tuple(float(o) for o in (offsets_ or []))
    sampler = CuttingPlane(
        identifier=ident,
        origin=origin,
        normal=normal,
        fields=fields,
        interpolate=True,
        offsets=offsets,
        display_name=raw_name,
    )
    if combined:
        lines = _stream_query(ident[:58] + '_lines')
        sampler = PostProcessSettings(cutting_planes=[sampler], stream_lines=[lines])
elif kind in ('iso_surface', 'isosurface', 'iso'):
    sampler = IsoSurface(
        identifier=ident,
        iso_field=str(_iso_field_) if _iso_field_ else 'U',
        iso_value=float(_iso_value_) if _iso_value_ is not None else 2.0,
        fields=fields,
        interpolate=True,
        display_name=raw_name,
    )
elif kind in ('stream_lines', 'streamlines', 'stream'):
    sampler = _stream_query(ident)
else:
    raise ValueError('Choose cutting_plane, iso_surface, stream_lines or plane_and_streamlines.')

print(sampler)
