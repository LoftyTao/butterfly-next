# coding: utf-8
"""RhinoCommon / GhPython geometry & Guid coercion helpers (IronPython 2.7 & CPython 3).

In Rhino 8 GhPython (``ZuiPythonComponent``), inputs with ``NoChangeHint`` may arrive
either as native ``Rhino.Geometry`` objects (``Brep``, ``Mesh``, ``Box``, ``Point3d``,
``Vector3d``) OR as ``System.Guid`` references inside ``ghdoc`` when wired from
Grasshopper geometry components such as ``Center Box`` or ``Construct Point``.

These helpers safely unwrap ``Guid`` references and convert ``Box`` / ``Surface`` /
``Extrusion`` / ``Point`` into the exact RhinoCommon objects expected by
``ladybug_rhino.togeometry``.
"""
from __future__ import absolute_import, print_function

try:
    import Rhino.Geometry as rg
except Exception:
    rg = None

try:
    import scriptcontext as sc
except Exception:
    sc = None

try:
    import rhinoscriptsyntax as rs
except Exception:
    rs = None


def _is_guid(item):
    tname = type(item).__name__
    return tname == 'Guid' or (
        hasattr(item, 'ToByteArray') and hasattr(item, 'ToString') and not hasattr(item, 'X')
    )


def unwrap_rhino_object(item):
    """Unwrap a GhPython ``System.Guid`` into its underlying RhinoCommon geometry."""
    if item is None or not _is_guid(item):
        return item

    # 1. Try ghdoc / active scriptcontext document lookup
    if sc is not None and getattr(sc, 'doc', None) is not None:
        try:
            rh_obj = sc.doc.Objects.Find(item)
            if rh_obj is not None and hasattr(rh_obj, 'Geometry'):
                return rh_obj.Geometry
        except Exception:
            pass

    # 2. Try rhinoscriptsyntax coercion
    if rs is not None:
        try:
            geo = rs.coercegeometry(item)
            if geo is not None:
                return geo
        except Exception:
            pass
        try:
            pt = rs.coerce3dpoint(item)
            if pt is not None:
                return pt
        except Exception:
            pass
    return item


def coerce_geometry(item):
    """Coerce a Rhino Guid, Box, Point, Brep, Surface, Extrusion, or Mesh.

    Converts ``Rhino.Geometry.Box`` into a closed ``Brep`` via ``Brep.CreateFromBox``
    and unwraps ``Rhino.Geometry.Point`` into ``Point3d`` so ``ladybug_rhino.togeometry``
    handles every Grasshopper primitive cleanly.
    """
    obj = unwrap_rhino_object(item)
    if obj is None:
        return None
    if rg is not None:
        if isinstance(obj, rg.Box):
            return rg.Brep.CreateFromBox(obj)
        if isinstance(obj, rg.Point):
            return obj.Location
    return obj


def coerce_point(item):
    """Coerce a Rhino Guid, ``Point``, ``Point3d``, or 3-tuple into a Point3d/tuple."""
    obj = coerce_geometry(item)
    if obj is None:
        return None
    if rg is not None and isinstance(obj, rg.Point):
        return obj.Location
    if _is_guid(obj) and rs is not None:
        pt = rs.coerce3dpoint(obj)
        if pt is not None:
            return pt
    return obj


def coerce_vector(item):
    """Coerce a Rhino Guid, ``Vector3d``, ``Point3d``, or 3-tuple into a Vector3d/tuple."""
    obj = coerce_geometry(item)
    if obj is None:
        return None
    if _is_guid(obj) and rs is not None:
        vec = rs.coerce3dvector(obj)
        if vec is not None:
            return vec
    return obj


def _as_xyz(val):
    """Extract a 3-float tuple ``(x, y, z)`` from Rhino, LBT, or sequence coordinates."""
    if val is None:
        return None
    if hasattr(val, 'X') and hasattr(val, 'Y') and hasattr(val, 'Z'):
        return (float(val.X), float(val.Y), float(val.Z))
    if hasattr(val, 'x') and hasattr(val, 'y') and hasattr(val, 'z'):
        return (float(val.x), float(val.y), float(val.z))
    if isinstance(val, (list, tuple)) and len(val) == 3:
        return (float(val[0]), float(val[1]), float(val[2]))
    return None


def coerce_plane(item):
    """Coerce a Rhino Plane, Guid, Surface/Brep, CuttingPlane, LBT Plane, or 2-tuple.

    Returns:
        Tuple ``((ox, oy, oz), (nx, ny, nz))`` of 3-float tuples, or ``None`` if
        ``item`` is ``None`` or cannot be coerced into a plane.
    """
    if item is None:
        return None

    # 1. Butterfly CuttingPlane (or any object exposing .origin and .normal)
    if hasattr(item, 'origin') and hasattr(item, 'normal'):
        orig = _as_xyz(item.origin)
        norm = _as_xyz(item.normal)
        if orig is not None and norm is not None:
            return (orig, norm)

    # 2. Ladybug Geometry Plane (exposes .o and .n)
    if hasattr(item, 'o') and hasattr(item, 'n'):
        orig = _as_xyz(item.o)
        norm = _as_xyz(item.n)
        if orig is not None and norm is not None:
            return (orig, norm)

    # 3. 2-tuple / 2-list of (origin, normal)
    if isinstance(item, (list, tuple)) and len(item) == 2:
        orig = _as_xyz(coerce_point(item[0]))
        norm = _as_xyz(coerce_vector(item[1]))
        if orig is not None and norm is not None:
            return (orig, norm)

    # 4. Dict with origin / normal keys
    if isinstance(item, dict) and 'origin' in item and 'normal' in item:
        orig = _as_xyz(item['origin'])
        norm = _as_xyz(item['normal'])
        if orig is not None and norm is not None:
            return (orig, norm)

    # 5. Unwrap Guid / Rhino geometry
    obj = unwrap_rhino_object(item)
    if _is_guid(obj) and rs is not None:
        try:
            pl = rs.coerceplane(obj)
            if pl is not None:
                obj = pl
        except Exception:
            pass
        if _is_guid(obj):
            try:
                srf = rs.coercesurface(obj)
                if srf is not None:
                    obj = srf
            except Exception:
                pass

    if obj is None:
        return None

    # 6. Rhino.Geometry.Plane (or duck-typed Plane with Origin + ZAxis/Normal)
    if hasattr(obj, 'Origin') and (hasattr(obj, 'ZAxis') or hasattr(obj, 'Normal')):
        orig = _as_xyz(obj.Origin)
        norm = _as_xyz(getattr(obj, 'ZAxis', None) or getattr(obj, 'Normal', None))
        if orig is not None and norm is not None:
            return (orig, norm)

    # 7. Planar Rhino Surface / BrepFace / single-face Brep
    if hasattr(obj, 'Faces') and getattr(obj.Faces, 'Count', 0) >= 1:
        obj = obj.Faces[0]
    if hasattr(obj, 'TryGetPlane'):
        try:
            res = obj.TryGetPlane()
            if isinstance(res, tuple) and len(res) == 2 and res[0] and res[1] is not None:
                pl = res[1]
                orig = _as_xyz(pl.Origin)
                norm = _as_xyz(pl.ZAxis)
                if orig is not None and norm is not None:
                    return (orig, norm)
        except Exception:
            pass
    if hasattr(obj, 'FrameAt') and hasattr(obj, 'Domain'):
        try:
            u_dom = obj.Domain(0)
            v_dom = obj.Domain(1)
            res = obj.FrameAt(u_dom.Mid, v_dom.Mid)
            if isinstance(res, tuple) and len(res) == 2 and res[0] and res[1] is not None:
                pl = res[1]
                orig = _as_xyz(pl.Origin)
                norm = _as_xyz(pl.ZAxis)
                if orig is not None and norm is not None:
                    return (orig, norm)
        except Exception:
            pass

    return None


def coerce_mesh(item):
    """Coerce a Rhino Mesh, Brep, Surface, Extrusion, or Box into a single Rhino Mesh."""
    obj = coerce_geometry(item)
    if obj is None or rg is None:
        return obj
    if isinstance(obj, rg.Mesh):
        return obj
    brep = None
    if isinstance(obj, rg.Brep):
        brep = obj
    elif isinstance(obj, rg.Extrusion):
        brep = obj.ToBrep()
    elif isinstance(obj, rg.Surface):
        brep = obj.ToBrep()
    if brep is not None:
        parts = rg.Mesh.CreateFromBrep(brep, rg.MeshingParameters.Default)
        if parts:
            joined = rg.Mesh()
            for part in parts:
                if part is not None:
                    joined.Append(part)
            joined.Vertices.CombineIdentical(True, True)
            joined.Compact()
            return joined
    return obj


__all__ = [
    'unwrap_rhino_object',
    'coerce_geometry',
    'coerce_mesh',
    'coerce_point',
    'coerce_vector',
    'coerce_plane',
]
