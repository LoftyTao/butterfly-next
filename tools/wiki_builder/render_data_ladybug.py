"""Headless Ladybug Tools vis-to-svg renderer for geometry, topology, and field data.

Builds ``ladybug_display.visualization.VisualizationSet`` objects via
``butterfly_grasshopper.visutil`` and ``ladybug_display.geometry3d``, then
exports clean static SVG graphics via ``VisualizationSet.to_svg`` without
launching Rhino or any GUI.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
from typing import Any, Sequence

from ladybug.color import Color, Colorset
from ladybug.legend import LegendParameters
from ladybug_display.geometry3d import (
    DisplayFace3D,
    DisplayLineSegment3D,
    DisplayPolyline3D,
    DisplayText3D,
)
from ladybug_display.visualization import ContextGeometry, VisualizationSet
from ladybug_geometry.geometry3d.arc import Arc3D
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.line import LineSegment3D
from ladybug_geometry.geometry3d.mesh import Mesh3D
from ladybug_geometry.geometry3d.plane import Plane
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
from ladybug_geometry.geometry3d.polyline import Polyline3D

from butterfly.model import Model
from butterfly.result import ProbeResult
from butterfly_grasshopper.visutil import faces_by_bc_to_vis_set, probe_result_to_vis_set

REPO = Path(__file__).resolve().parents[2]


def _ensure_white_background(svg_text: str) -> str:
    insert_at = svg_text.find(">")
    if insert_at != -1 and "<rect " not in svg_text[:insert_at + 120]:
        return (
            svg_text[:insert_at + 1]
            + '<rect width="100%" height="100%" fill="#ffffff"/>'
            + svg_text[insert_at + 1:]
        )
    return svg_text


def _load_probe_result(
    probe_json: str | Path,
    *,
    sampler_name: str | None = None,
    probe_def_json: str | Path | None = None,
) -> ProbeResult:
    payload = json.loads(Path(probe_json).read_text(encoding="utf-8"))
    if "probe_results" in payload:
        results = payload["probe_results"]
        key = sampler_name or next(iter(results))
        res_dict = results[key]
    else:
        res_dict = payload

    probe_result = ProbeResult.from_dict(res_dict)

    if getattr(probe_result, "mesh", None) is None and probe_def_json is not None:
        pdef = json.loads(Path(probe_def_json).read_text(encoding="utf-8"))
        cloud = pdef.get("probe_cloud", pdef)
        if isinstance(cloud, dict) and cloud.get("mesh"):
            probe_result._mesh = Mesh3D.from_dict(cloud["mesh"])

    if getattr(probe_result, "mesh", None) is None:
        mesh = _infer_regular_mesh(probe_result.points)
        if mesh is not None:
            probe_result._mesh = mesh

    return probe_result


def _infer_regular_mesh(points: Sequence[Point3D]) -> Mesh3D | None:
    if not points:
        return None
    xs = sorted({round(p.x, 7) for p in points})
    ys = sorted({round(p.y, 7) for p in points})
    zs = sorted({round(p.z, 7) for p in points})

    if len(zs) == 1 and len(xs) * len(ys) == len(points) and len(xs) > 1 and len(ys) > 1:
        return _build_cell_centered_quad_mesh(xs, ys, zs[0], "XY")
    if len(ys) == 1 and len(xs) * len(zs) == len(points) and len(xs) > 1 and len(zs) > 1:
        return _build_cell_centered_quad_mesh(xs, zs, ys[0], "XZ")
    if len(xs) == 1 and len(ys) * len(zs) == len(points) and len(ys) > 1 and len(zs) > 1:
        return _build_cell_centered_quad_mesh(ys, zs, xs[0], "YZ")
    return None


def _axis_edges(centers: Sequence[float]) -> list[float]:
    n = len(centers)
    edges = [centers[0] - 0.5 * (centers[1] - centers[0])]
    for i in range(n - 1):
        edges.append(0.5 * (centers[i] + centers[i + 1]))
    edges.append(centers[-1] + 0.5 * (centers[-1] - centers[-2]))
    return edges


def _build_cell_centered_quad_mesh(
    u_centers: Sequence[float],
    v_centers: Sequence[float],
    const_val: float,
    plane: str,
) -> Mesh3D:
    ue = _axis_edges(u_centers)
    ve = _axis_edges(v_centers)
    nu = len(u_centers)
    nv = len(v_centers)
    verts: list[Point3D] = []
    for v in ve:
        for u in ue:
            if plane == "XY":
                verts.append(Point3D(u, v, const_val))
            elif plane == "XZ":
                verts.append(Point3D(u, const_val, v))
            else:
                verts.append(Point3D(const_val, u, v))
    faces: list[tuple[int, int, int, int]] = []
    stride = nu + 1
    for j in range(nv):
        for i in range(nu):
            a = j * stride + i
            faces.append((a, a + 1, a + stride + 1, a + stride))
    return Mesh3D(verts, faces)


def _resolve_colorset(name: str):
    if name.isdigit():
        return Colorset()[int(name)]
    key = name.lower().replace("-", "_")
    fn = getattr(Colorset, key, None)
    if fn is None or not callable(fn):
        available = sorted(
            attr for attr in dir(Colorset)
            if not attr.startswith("_") and attr != "ToString" and callable(getattr(Colorset, attr))
        )
        raise ValueError(f"Unknown Ladybug Colorset '{name}'. Available: {available}")
    return fn()


def _configure_non_overlapping_3d_legend(
    lp: LegendParameters,
    points: Sequence[Point3D],
    view: str,
) -> None:
    """Place the 3D Ladybug legend cleanly outside the field graphic with breathing space."""
    xs = [p.x for p in points]
    ys = [p.y for p in points]
    zs = [p.z for p in points]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    zmin, zmax = min(zs), max(zs)

    seg_count = lp.segment_count if not lp.is_segment_count_default else 11
    n_intervals = max(1, seg_count - 1)
    v_upper = view.upper()

    if v_upper == "TOP":
        dx = max(1e-6, xmax - xmin)
        dy = max(1e-6, ymax - ymin)
        gap = max(dy * 0.28, dx * 0.055)
        bar_h = dy * 0.90
        seg_h = bar_h / n_intervals
        seg_w = max(dy * 0.11, dx * 0.022)
        origin = Point3D(xmax + gap, ymin, zmax + 0.001)
        lp.base_plane = Plane(n=Vector3D(0, 0, 1), o=origin, x=Vector3D(1, 0, 0))
        lp.segment_height = seg_h
        lp.segment_width = seg_w
        lp.text_height = max(seg_h * 0.56, dy * 0.055)
    elif v_upper == "FRONT":
        dx = max(1e-6, xmax - xmin)
        dz = max(1e-6, zmax - zmin)
        gap = max(dz * 0.28, dx * 0.055)
        bar_h = dz * 0.90
        seg_h = bar_h / n_intervals
        seg_w = max(dz * 0.11, dx * 0.022)
        origin = Point3D(xmax + gap, ymin - 0.001, zmin)
        lp.base_plane = Plane(n=Vector3D(0, -1, 0), o=origin, x=Vector3D(1, 0, 0))
        lp.segment_height = seg_h
        lp.segment_width = seg_w
        lp.text_height = max(seg_h * 0.56, dz * 0.055)
    elif v_upper == "RIGHT":
        dy = max(1e-6, ymax - ymin)
        dz = max(1e-6, zmax - zmin)
        gap = max(dz * 0.28, dy * 0.055)
        bar_h = dz * 0.90
        seg_h = bar_h / n_intervals
        seg_w = max(dz * 0.11, dy * 0.022)
        origin = Point3D(xmax + 0.001, ymax + gap, zmin)
        lp.base_plane = Plane(n=Vector3D(1, 0, 0), o=origin, x=Vector3D(0, 1, 0))
        lp.segment_height = seg_h
        lp.segment_width = seg_w
        lp.text_height = max(seg_h * 0.56, dz * 0.055)


def render_model_bc_svg(
    bfjson_path: str | Path,
    output_svg: str | Path,
    *,
    view: str = "SE",
    width: int = 1200,
    height: int = 520,
    include_wireframe: bool = True,
    exclude_empty: bool = False,
) -> dict[str, Any]:
    """Render a Butterfly Model colored by boundary condition to an axonometric SVG."""
    data = json.loads(Path(bfjson_path).read_text(encoding="utf-8"))
    model = Model.from_dict(data)
    surfaces = list(model.surfaces)
    if exclude_empty:
        surfaces = [
            s for s in surfaces
            if type(s.boundary_condition).__name__ != "EmptyBC"
        ]
    vis_set = faces_by_bc_to_vis_set(
        surfaces, identifier=f"{model.identifier}_by_BC", include_wireframe=include_wireframe
    )
    if vis_set is None:
        raise RuntimeError(f"Could not build BC VisualizationSet for {bfjson_path}")

    svg_text = _ensure_white_background(
        str(vis_set.to_svg(width=width, height=height, interactive=False, view=view))
    )
    out = Path(output_svg)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg_text, encoding="utf-8")
    return {
        "output": str(out),
        "model": model.identifier,
        "surfaces": len(surfaces),
        "view": view,
        "width": width,
        "height": height,
        "bytes": len(svg_text.encode("utf-8")),
    }


def _display_edge(edge: tuple, color: Color, line_width: float):
    if len(edge) == 3:
        p0, p1, pm = (Point3D(*c) for c in edge)
        # Subdivide arc into a crisp polyline to avoid SVG arc sweep-flag flips
        arc = Arc3D.from_start_mid_end(p0, pm, p1)
        pts = arc.subdivide_evenly(24)
        return DisplayPolyline3D(Polyline3D(pts), color=color, line_width=line_width)
    p0, p1 = Point3D(*edge[0]), Point3D(*edge[1])
    return DisplayLineSegment3D(LineSegment3D.from_end_points(p0, p1), color=color, line_width=line_width)


def render_channel_topology_svgs(
    output_dir: str | Path,
    *,
    shape: str = "circle",
    width: int = 1280,
    height: int = 380,
) -> dict[str, Any]:
    """Export two Ladybug Tools vis-to-svg diagrams explaining 15-block O-Grid & grading strips.

    1. ``geom_edges_top.svg``: 15 quad blocks + color-coded boundary curves
       (Wall Edges, Inlet Edges, Outlet Edges, Cylinder Arcs) with direct labels.
    2. ``geom_grading_strips.svg``: 15 quad blocks + color-coded grading guide
       edges (Around Strip, Radial Strip, Wake Strip) with division & ratio labels.
    """
    builder_dir = str(REPO / "tools" / "example_builder")
    if builder_dir not in sys.path:
        sys.path.insert(0, builder_dir)
    from channel import channel

    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    pts, quads, sides, guides = channel(2.2, 0.41, 0.2, 0.2, 0.1, shape)

    # Base 15-block geometry (soft neutral fill + crisp grey block boundaries)
    block_faces = []
    block_edges = []
    seen_edges = set()
    for q in quads:
        f3d = Face3D([Point3D(*pts[i]) for i in q])
        block_faces.append(DisplayFace3D(f3d, color=Color(241, 245, 249, 255), display_mode="Surface"))
        for k in range(4):
            a, b = q[k], q[(k + 1) % 4]
            key = (min(a, b), max(a, b))
            if key not in seen_edges:
                seen_edges.add(key)
                seg = LineSegment3D.from_end_points(Point3D(*pts[a]), Point3D(*pts[b]))
                block_edges.append(DisplayLineSegment3D(seg, color=Color(148, 163, 184), line_width=1.2))

    # --- Diagram 1: Boundary edge groups (geom_edges_top.svg) ---
    bc_colors = {
        "inlet": Color(37, 99, 235),     # blue
        "outlet": Color(220, 38, 38),    # red
        "walls": Color(30, 41, 59),      # slate dark
        "body": Color(234, 88, 12),      # orange
    }
    edge_layers = [
        ContextGeometry("O_Grid_Quads", block_faces),
        ContextGeometry("Block_Wireframe", block_edges),
    ]
    for name, color in bc_colors.items():
        disp = [_display_edge(e, color, 4.2 if name != "walls" else 3.2) for e in sides[name]]
        edge_layers.append(ContextGeometry(f"Boundary_{name}", disp))

    txt_h = 0.036
    bc_labels = [
        DisplayText3D("Inlet Edges (inlet)", Plane(o=Point3D(0.015, 0.445, 0.01)), txt_h, color=bc_colors["inlet"]),
        DisplayText3D("Wall Edges (walls, top and bottom)", Plane(o=Point3D(0.84, 0.445, 0.01)), txt_h, color=bc_colors["walls"]),
        DisplayText3D("Outlet Edges (outlet)", Plane(o=Point3D(1.82, 0.445, 0.01)), txt_h, color=bc_colors["outlet"]),
        DisplayText3D("Cylinder Arcs (body)", Plane(o=Point3D(0.06, -0.055, 0.01)), txt_h, color=bc_colors["body"]),
        DisplayText3D("O-Grid Quads (15 blocks)", Plane(o=Point3D(0.95, -0.055, 0.01)), txt_h, color=Color(71, 85, 105)),
    ]
    edge_layers.append(ContextGeometry("Labels", bc_labels))

    vs_edges = VisualizationSet("OGrid_Boundary_Edges", edge_layers)
    edges_svg = _ensure_white_background(
        str(vs_edges.to_svg(width=width, height=height, margin=0.05, interactive=False, view="Top"))
    )
    edges_path = out_dir / "geom_edges_top.svg"
    edges_path.write_text(edges_svg, encoding="utf-8")

    # --- Diagram 2: Grading guide strips (geom_grading_strips.svg) ---
    strip_colors = {
        "around": Color(37, 99, 235),    # blue
        "radial": Color(220, 38, 38),    # red
        "wake": Color(22, 163, 74),      # green
    }
    grade_layers = [
        ContextGeometry("O_Grid_Quads", block_faces),
        ContextGeometry("Block_Wireframe", block_edges),
        ContextGeometry("Cylinder_Contour", [_display_edge(e, Color(51, 65, 85), 2.2) for e in sides["body"]]),
    ]
    for name, color in strip_colors.items():
        disp = [_display_edge(e, color, 4.6) for e in guides[name]]
        grade_layers.append(ContextGeometry(f"Strip_{name}", disp))

    grade_labels = [
        DisplayText3D("Around Strip (28 cells, ratio 1.0)", Plane(o=Point3D(0.02, 0.445, 0.01)), txt_h, color=strip_colors["around"]),
        DisplayText3D("Radial Strip (18 cells, ratio 5.0)", Plane(o=Point3D(0.02, -0.055, 0.01)), txt_h, color=strip_colors["radial"]),
        DisplayText3D("Wake Strip (168 cells, ratio 2.6)", Plane(o=Point3D(0.92, -0.055, 0.01)), txt_h, color=strip_colors["wake"]),
    ]
    grade_layers.append(ContextGeometry("Labels", grade_labels))

    vs_grade = VisualizationSet("OGrid_Grading_Strips", grade_layers)
    grade_svg = _ensure_white_background(
        str(vs_grade.to_svg(width=width, height=height, margin=0.05, interactive=False, view="Top"))
    )
    grade_path = out_dir / "geom_grading_strips.svg"
    grade_path.write_text(grade_svg, encoding="utf-8")

    return {
        "geom_edges_top.svg": {"output": str(edges_path), "bytes": len(edges_svg.encode("utf-8"))},
        "geom_grading_strips.svg": {"output": str(grade_path), "bytes": len(grade_svg.encode("utf-8"))},
    }


def render_field_svg(
    probe_json: str | Path,
    output_svg: str | Path,
    *,
    field: str,
    title: str | None = None,
    colorset: str = "original",
    vmin: float | None = None,
    vmax: float | None = None,
    decimal_count: int = 2,
    width: int = 1280,
    height: int = 320,
    view: str = "Top",
    vector_scale: float | None = None,
    vector_spacing: float | None = None,
    color_mode: int | str | None = 1,
    sampler_name: str | None = None,
    probe_def_json: str | Path | None = None,
) -> dict[str, Any]:
    """Render a ProbeResult field to SVG with a non-overlapping 3D Ladybug legend."""
    probe_result = _load_probe_result(
        probe_json, sampler_name=sampler_name, probe_def_json=probe_def_json
    )

    lp = LegendParameters(
        min=vmin,
        max=vmax,
        colors=_resolve_colorset(colorset),
        title=title,
    )
    lp.decimal_count = decimal_count
    lp.continuous_legend = True
    _configure_non_overlapping_3d_legend(lp, probe_result.points, view)

    vis_set = probe_result_to_vis_set(
        probe_result,
        field_name=field,
        legend_parameters=lp,
        vector_scale=vector_scale,
        vector_spacing=vector_spacing,
        color_mode=color_mode,
    )
    if vis_set is None:
        raise RuntimeError(f"Ladybug VisualizationSet could not be constructed for field '{field}'.")

    svg_obj = vis_set.to_svg(
        width=width,
        height=height,
        margin=0.04,
        interactive=False,
        render_3d_legend=True,
        render_2d_legend=False,
        view=view,
    )
    svg_text = _ensure_white_background(str(svg_obj))
    out = Path(output_svg)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg_text, encoding="utf-8")

    return {
        "output": str(out),
        "field": field,
        "title": lp.title,
        "colorset": colorset,
        "color_mode": color_mode,
        "legend_mode": "3d_right_separated",
        "view": view,
        "width": width,
        "height": height,
        "bytes": len(svg_text.encode("utf-8")),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    pg = sub.add_parser("geometry", help="Export Butterfly Model BC VisualizationSet as axonometric SVG")
    pg.add_argument("bfjson", type=Path, help="Input .bfjson model file")
    pg.add_argument("output_svg", type=Path, help="Output SVG file path")
    pg.add_argument("--view", default="SE", help="Axonometric view (SE, SW, NE, NW, Top, Front, ...)")
    pg.add_argument("--width", type=int, default=1200)
    pg.add_argument("--height", type=int, default=520)
    pg.add_argument("--exclude-empty", action="store_true")

    pt = sub.add_parser("channel-topology", help="Export O-Grid boundary edge & grading strip Ladybug SVGs")
    pt.add_argument("output_dir", type=Path, help="Destination asset folder")
    pt.add_argument("--shape", default="circle", choices=("circle", "square"))
    pt.add_argument("--width", type=int, default=1280)
    pt.add_argument("--height", type=int, default=380)

    pf = sub.add_parser("field", help="Export ProbeResult field SVG matching Grasshopper LB Preview")
    pf.add_argument("probe_json", type=Path, help="ProbeResult or probe-series frame JSON")
    pf.add_argument("output_svg", type=Path, help="Output SVG file path")
    pf.add_argument("--field", required=True)
    pf.add_argument("--title", default=None)
    pf.add_argument("--colorset", default="original")
    pf.add_argument("--vmin", type=float, default=None)
    pf.add_argument("--vmax", type=float, default=None)
    pf.add_argument("--decimals", type=int, default=2)
    pf.add_argument("--width", type=int, default=1280)
    pf.add_argument("--height", type=int, default=320)
    pf.add_argument("--view", default="Top")
    pf.add_argument("--vector-scale", type=float, default=None)
    pf.add_argument("--vector-spacing", type=float, default=None)
    pf.add_argument("--color-mode", default="1")
    pf.add_argument("--sampler", default=None)
    pf.add_argument("--probe-def", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.cmd == "geometry":
        info = render_model_bc_svg(
            args.bfjson,
            args.output_svg,
            view=args.view,
            width=args.width,
            height=args.height,
            exclude_empty=args.exclude_empty,
        )
    elif args.cmd == "channel-topology":
        info = render_channel_topology_svgs(
            args.output_dir,
            shape=args.shape,
            width=args.width,
            height=args.height,
        )
    else:
        info = render_field_svg(
            args.probe_json,
            args.output_svg,
            field=args.field,
            title=args.title,
            colorset=args.colorset,
            vmin=args.vmin,
            vmax=args.vmax,
            decimal_count=args.decimals,
            width=args.width,
            height=args.height,
            view=args.view,
            vector_scale=args.vector_scale,
            vector_spacing=args.vector_spacing,
            color_mode=args.color_mode,
            sampler_name=args.sampler,
            probe_def_json=args.probe_def,
        )
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
