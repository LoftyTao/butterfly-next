"""CAD-agnostic LOD0 parametric human manikin generator using ``ladybug_geometry``.

Constructs a watertight simplified human body prism (non-overlapping planar
``Face3D`` panels) with a scaled mouth opening patch at ``z = base_z + height - stv_height``
rotated around Z by ``angle_deg`` around ``base_point``, emitting Butterfly
``BoundarySurface`` objects ready for ``snappyHexMesh`` or ``cfMesh``.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

from butterfly.boundarycondition import HumanRespirationBC, WallBC
from butterfly.surface import BoundarySurface
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from .properties import ManikinSpec


# Unscaled mouth opening area [m^2] by activity level (Gupta et al. 2010 / Carbonfly)
ACTIVITY_MOUTH_AREA_M2: dict[str, float] = {
    "light": 0.00012,
    "medium": 0.00018,
    "heavy": 0.00025,
}

ACTIVITY_MET_DEFAULTS: dict[str, float] = {
    "light": 1.2,
    "medium": 2.0,
    "heavy": 3.0,
}


@dataclass(frozen=True)
class ManikinResult:
    """Generated CAD-agnostic LOD0 manikin surfaces and respiratory metrics."""

    spec: ManikinSpec
    body_surfaces: tuple[BoundarySurface, ...]
    mouth_surface: BoundarySurface
    surfaces: tuple[BoundarySurface, ...]
    body_surface_area_m2: float
    mouth_area_m2: float
    breathing_velocity_m_s: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "ManikinResult",
            "spec": self.spec.to_dict(),
            "body_surface_ids": [s.identifier for s in self.body_surfaces],
            "mouth_surface_id": self.mouth_surface.identifier,
            "n_surfaces": len(self.surfaces),
            "body_surface_area_m2": round(self.body_surface_area_m2, 6),
            "mouth_area_m2": round(self.mouth_area_m2, 8),
            "breathing_velocity_m_s": round(self.breathing_velocity_m_s, 6),
        }


def _transform_point(
    lx: float,
    ly: float,
    lz: float,
    base: tuple[float, float, float],
    cos_a: float,
    sin_a: float,
) -> Point3D:
    wx = base[0] + lx * cos_a - ly * sin_a
    wy = base[1] + lx * sin_a + ly * cos_a
    wz = base[2] + lz
    return Point3D(wx, wy, wz)


def _make_quad(
    pts_local: list[tuple[float, float, float]],
    base: tuple[float, float, float],
    cos_a: float,
    sin_a: float,
) -> Face3D:
    world_pts = [_transform_point(x, y, z, base, cos_a, sin_a) for x, y, z in pts_local]
    return Face3D(world_pts)


def create_lod0_manikin(
    spec: ManikinSpec | None = None,
    *,
    body_refinement: tuple[int, int] = (2, 3),
    mouth_refinement: tuple[int, int] = (4, 5),
    **kwargs: Any,
) -> ManikinResult:
    """Create a watertight CAD-agnostic LOD0 human manikin as Butterfly surfaces.

    Args:
        spec: Optional :class:`ManikinSpec`. If omitted, constructed from ``kwargs``
            with default ``identifier='manikin_1'``.
        body_refinement: Default ``snappyHexMesh`` ``(min, max)`` refinement level
            assigned to body wall panels (default ``(2, 3)``).
        mouth_refinement: Default ``snappyHexMesh`` ``(min, max)`` refinement level
            assigned to the mouth patch so small mouth openings resolve reliably
            (default ``(4, 5)``).
        **kwargs: Optional overrides for :class:`ManikinSpec` fields.

    Returns:
        :class:`ManikinResult` containing body ``BoundarySurface`` panels
        (``WallBC`` with ``temperature_k=body_temperature_k``, ``role='body'``),
        the mouth ``BoundarySurface`` (``HumanRespirationBC``, ``role='mouth'``),
        exact areas, and mass-conserving ``breathing_velocity_m_s``.
    """
    if spec is None:
        ident = kwargs.pop("identifier", "manikin_1")
        active_spec = ManikinSpec(identifier=ident, **kwargs)
    elif kwargs:
        merged = spec.to_dict()
        merged.update(kwargs)
        active_spec = ManikinSpec.from_dict(merged)
    else:
        active_spec = spec.duplicate()

    w = active_spec.width
    d = max(0.05, 0.5 * w)  # realistic chest depth = 0.5 * shoulder width
    h = active_spec.height
    hw = 0.5 * w
    hd = 0.5 * d

    # Mouth opening area scaled by mouth_scaling; volumetric flow rate kept constant
    base_mouth_area = ACTIVITY_MOUTH_AREA_M2[active_spec.activity]
    mouth_area_target = base_mouth_area * active_spec.mouth_scaling

    # Mouth rectangle dimensions (aspect ratio 1.5 wide x 1.0 tall) clamped inside front face
    mouth_h = math.sqrt(mouth_area_target / 1.5)
    mouth_w = 1.5 * mouth_h
    max_mouth_w = 0.85 * w
    max_mouth_h = 0.85 * min(h * 0.5, active_spec.stv_height * 1.5, h - 0.02)
    if mouth_w > max_mouth_w:
        mouth_w = max_mouth_w
        mouth_h = min(mouth_area_target / mouth_w, max_mouth_h)
    if mouth_h > max_mouth_h:
        mouth_h = max_mouth_h
        mouth_w = min(mouth_area_target / mouth_h, max_mouth_w)

    mouth_hw = 0.5 * mouth_w
    mouth_hh = 0.5 * mouth_h

    # Mouth center z = base_z + height - stv_height, safely inside [mouth_hh + eps, h - mouth_hh - eps]
    eps = 0.005
    z_m_raw = h - active_spec.stv_height
    z_m = max(mouth_hh + eps, min(h - mouth_hh - eps, z_m_raw))
    z_m0 = z_m - mouth_hh
    z_m1 = z_m + mouth_hh

    rad = math.radians(active_spec.angle_deg)
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)
    base = active_spec.base_point

    # Local front normal is (0, +1, 0); rotated around Z by angle_deg: (-sin_a, cos_a, 0)
    mouth_dir = Vector3D(-sin_a, cos_a, 0.0).normalize()

    # Build watertight prism panels (all outward normals!)
    # Front face at y = +hd split cleanly around mouth opening into 4 non-overlapping quads:
    # Outward normal +Y requires CCW order looking from +Y -> (-x -> +x at bottom? wait:
    # For y=+hd, normal = (0, +1, 0): (p1-p0) x (p2-p0) = (+x, 0, 0) x (0, 0, +z) = (0, -1, 0)!
    # So to get (0, +1, 0), traverse (+x -> -x) on bottom, then up:
    # p0=(+x1, hd, z0), p1=(-x1, hd, z0), p2=(-x1, hd, z1), p3=(+x1, hd, z1) -> (-dx,0,0)x(0,0,+dz)=(0,+1,0)
    body_quads: list[tuple[str, list[tuple[float, float, float]]]] = [
        # Front face around mouth (4 non-overlapping quads, outward normal +Y)
        (
            "body_front_bottom",
            [(hw, hd, 0.0), (-hw, hd, 0.0), (-hw, hd, z_m0), (hw, hd, z_m0)],
        ),
        (
            "body_front_top",
            [(hw, hd, z_m1), (-hw, hd, z_m1), (-hw, hd, h), (hw, hd, h)],
        ),
        (
            "body_front_left",
            [(-mouth_hw, hd, z_m0), (-hw, hd, z_m0), (-hw, hd, z_m1), (-mouth_hw, hd, z_m1)],
        ),
        (
            "body_front_right",
            [(hw, hd, z_m0), (mouth_hw, hd, z_m0), (mouth_hw, hd, z_m1), (hw, hd, z_m1)],
        ),
        # Back face at y = -hd (outward normal -Y)
        (
            "body_back",
            [(-hw, -hd, 0.0), (hw, -hd, 0.0), (hw, -hd, h), (-hw, -hd, h)],
        ),
        # Left face at x = -hw (outward normal -X)
        (
            "body_left",
            [(-hw, hd, 0.0), (-hw, -hd, 0.0), (-hw, -hd, h), (-hw, hd, h)],
        ),
        # Right face at x = +hw (outward normal +X)
        (
            "body_right",
            [(hw, -hd, 0.0), (hw, hd, 0.0), (hw, hd, h), (hw, -hd, h)],
        ),
        # Top face at z = h (outward normal +Z)
        (
            "body_top",
            [(-hw, -hd, h), (hw, -hd, h), (hw, hd, h), (-hw, hd, h)],
        ),
        # Bottom face at z = 0 (outward normal -Z)
        (
            "body_bottom",
            [(-hw, hd, 0.0), (hw, hd, 0.0), (hw, -hd, 0.0), (-hw, -hd, 0.0)],
        ),
    ]

    mouth_face = _make_quad(
        [
            (mouth_hw, hd, z_m0),
            (-mouth_hw, hd, z_m0),
            (-mouth_hw, hd, z_m1),
            (mouth_hw, hd, z_m1),
        ],
        base,
        cos_a,
        sin_a,
    )
    mouth_area_m2 = float(mouth_face.area)
    breathing_velocity_m_s = (active_spec.breathing_flow_rate_l_min / 60000.0) / mouth_area_m2

    body_surfaces: list[BoundarySurface] = []
    body_area_total = 0.0
    for suffix, local_pts in body_quads:
        face = _make_quad(local_pts, base, cos_a, sin_a)
        body_area_total += float(face.area)
        surf = BoundarySurface(
            identifier=f"{active_spec.identifier}_{suffix}",
            geometry=face,
            boundary_condition=WallBC(
                no_slip=True,
                temperature_k=active_spec.body_temperature_k,
                emissivity=0.98,
            ),
            surface_type="Wall",
            refinement_level=tuple(body_refinement),
            display_name=f"{active_spec.identifier} ({suffix})",
        )
        if hasattr(surf.properties, "carbonfly"):
            surf.properties.carbonfly.role = "body"
            surf.properties.carbonfly.emissivity = 0.98
        body_surfaces.append(surf)

    mouth_bc = HumanRespirationBC(
        co2_ppm=active_spec.exhale_co2_ppm,
        breathing_rate_l_min=active_spec.breathing_flow_rate_l_min,
        exhale_temp_k=active_spec.exhale_temperature_k,
        mouth_area_m2=mouth_area_m2,
        direction=mouth_dir,
        breathing_frequency_hz=active_spec.breathing_freq_bpm / 60.0,
        transient_sinusoidal=active_spec.transient_sinusoidal,
        activity_met=ACTIVITY_MET_DEFAULTS[active_spec.activity],
    )
    mouth_surface = BoundarySurface(
        identifier=f"{active_spec.identifier}_mouth",
        geometry=mouth_face,
        boundary_condition=mouth_bc,
        surface_type="Inlet",
        refinement_level=tuple(mouth_refinement),
        display_name=f"{active_spec.identifier} (mouth)",
    )
    if hasattr(mouth_surface.properties, "carbonfly"):
        cf_mouth = mouth_surface.properties.carbonfly
        cf_mouth.role = "mouth"
        cf_mouth.emissivity = 0.98
        cf_mouth.breathing_freq_bpm = active_spec.breathing_freq_bpm
        cf_mouth.minute_ventilation_l_min = active_spec.breathing_flow_rate_l_min
        cf_mouth.mouth_scaling = active_spec.mouth_scaling

    all_surfaces = tuple(body_surfaces) + (mouth_surface,)
    return ManikinResult(
        spec=active_spec,
        body_surfaces=tuple(body_surfaces),
        mouth_surface=mouth_surface,
        surfaces=all_surfaces,
        body_surface_area_m2=body_area_total,
        mouth_area_m2=mouth_area_m2,
        breathing_velocity_m_s=breathing_velocity_m_s,
    )


__all__ = [
    "ACTIVITY_MOUTH_AREA_M2",
    "ACTIVITY_MET_DEFAULTS",
    "ManikinResult",
    "create_lod0_manikin",
]
