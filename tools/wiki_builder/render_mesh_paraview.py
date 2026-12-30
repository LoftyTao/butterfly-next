"""Headless OpenFOAM mesh visualization via ParaView (pvpython offscreen).

Invokes ParaView in strict offscreen/headless mode (Windows ``pvpython.exe
--force-offscreen-rendering`` or WSL2 ``xvfb-run -a pvpython``) to read a real
OpenFOAM case directly via ``OpenFOAMReader``, optionally apply a plane slice,
and export clean ``Surface With Edges`` mesh PNG images.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any, Sequence


_PV_WORKER_SCRIPT = r"""
import json
import sys
from pathlib import Path
import paraview.simple as pvs

cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
foam_file = cfg["foam_file"]
output_png = cfg["output_png"]

pvs._DisableFirstRenderCameraReset()

reader = pvs.OpenFOAMReader(FileName=foam_file)
reader.MeshRegions = cfg.get("mesh_regions", ["internalMesh"])
reader.CaseType = cfg.get("case_type", "Reconstructed Case")
reader.UpdatePipeline()

source = reader
if cfg.get("use_slice", False):
    sl = pvs.Slice(Input=reader)
    sl.SliceType = "Plane"
    sl.SliceType.Origin = cfg["slice_origin"]
    sl.SliceType.Normal = cfg["slice_normal"]
    sl.Triangulatetheslice = 0
    sl.UpdatePipeline()
    source = sl

view = pvs.CreateRenderView()
view.ViewSize = [int(cfg["width"]), int(cfg["height"])]
view.UseColorPaletteForBackground = 0
view.Background = [1.0, 1.0, 1.0]
view.OrientationAxesVisibility = 0

display = pvs.Show(source, view)
display.Representation = cfg.get("representation", "Surface With Edges")
display.ColorArrayName = [None, ""]
display.DiffuseColor = cfg.get("surface_color", [0.94, 0.96, 0.98])
display.AmbientColor = cfg.get("surface_color", [0.94, 0.96, 0.98])
display.EdgeColor = cfg.get("edge_color", [0.10, 0.22, 0.38])
display.LineWidth = float(cfg.get("line_width", 1.0))
display.Specular = 0.0
display.Ambient = 0.35
display.Diffuse = 0.65

if cfg.get("show_axes_grid", True):
    view.AxesGrid.Visibility = 1
    view.AxesGrid.XTitle = cfg.get("x_title", "x (m)")
    view.AxesGrid.YTitle = cfg.get("y_title", "y (m)")
    view.AxesGrid.ZTitle = cfg.get("z_title", "z (m)")
    view.AxesGrid.GridColor = [0.75, 0.78, 0.82]
    view.AxesGrid.XLabelColor = [0.15, 0.18, 0.22]
    view.AxesGrid.YLabelColor = [0.15, 0.18, 0.22]
    view.AxesGrid.ZLabelColor = [0.15, 0.18, 0.22]
    view.AxesGrid.XTitleColor = [0.12, 0.15, 0.20]
    view.AxesGrid.YTitleColor = [0.12, 0.15, 0.20]
    view.AxesGrid.ZTitleColor = [0.12, 0.15, 0.20]

plane = cfg.get("plane", "XY").upper()
view.CameraParallelProjection = 1

bounds = source.GetDataInformation().GetBounds()
xmin, xmax, ymin, ymax, zmin, zmax = bounds
xlim = cfg.get("xlim")
ylim = cfg.get("ylim")
zlim = cfg.get("zlim")

x0, x1 = (float(xlim[0]), float(xlim[1])) if xlim else (xmin, xmax)
y0, y1 = (float(ylim[0]), float(ylim[1])) if ylim else (ymin, ymax)
z0, z1 = (float(zlim[0]), float(zlim[1])) if zlim else (zmin, zmax)

cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
dx, dy, dz = max(1e-6, x1 - x0), max(1e-6, y1 - y0), max(1e-6, z1 - z0)
aspect = float(cfg["width"]) / max(1.0, float(cfg["height"]))
pad = float(cfg.get("pad_factor", 1.12))

if plane == "XY":
    dist = max(dx, dy, dz, 1.0) * 4.0
    view.CameraPosition = [cx, cy, cz + dist]
    view.CameraFocalPoint = [cx, cy, cz]
    view.CameraViewUp = [0.0, 1.0, 0.0]
    half_h = max(0.5 * dy, 0.5 * dx / aspect) * pad
elif plane == "XZ":
    dist = max(dx, dy, dz, 1.0) * 4.0
    view.CameraPosition = [cx, cy - dist, cz]
    view.CameraFocalPoint = [cx, cy, cz]
    view.CameraViewUp = [0.0, 0.0, 1.0]
    half_h = max(0.5 * dz, 0.5 * dx / aspect) * pad
else:
    dist = max(dx, dy, dz, 1.0) * 4.0
    view.CameraPosition = [cx + dist, cy, cz]
    view.CameraFocalPoint = [cx, cy, cz]
    view.CameraViewUp = [0.0, 0.0, 1.0]
    half_h = max(0.5 * dz, 0.5 * dy / aspect) * pad

view.CameraParallelScale = half_h
pvs.Render(view)

out_path = Path(output_png)
out_path.parent.mkdir(parents=True, exist_ok=True)
pvs.SaveScreenshot(
    str(out_path),
    view,
    ImageResolution=[int(cfg["width"]), int(cfg["height"])],
    TransparentBackground=0,
)
print(json.dumps({
    "output": str(out_path),
    "bounds": list(bounds),
    "camera_center": [cx, cy, cz],
    "parallel_scale": half_h,
}))
"""


def _find_windows_pvpython() -> str | None:
    env_bin = os.environ.get("PARAVIEW_PVPYTHON")
    if env_bin and Path(env_bin).is_file():
        return env_bin
    in_path = shutil.which("pvpython")
    if in_path:
        return in_path
    for root in (Path("C:/Program Files"), Path("D:/"), Path("E:/")):
        if not root.is_dir():
            continue
        candidates = sorted(root.glob("ParaView*/bin/pvpython.exe"), reverse=True)
        if candidates:
            return str(candidates[0])
    return None


def _to_wsl_path(path: Path) -> str:
    p = path.resolve()
    drive = p.drive.rstrip(":").lower()
    rest = p.as_posix().split(":", 1)[1]
    return f"/mnt/{drive}{rest}"


def render_mesh_paraview(
    case_dir: str | Path,
    output_png: str | Path,
    *,
    plane: str = "XY",
    use_slice: bool = False,
    slice_origin: Sequence[float] | None = None,
    slice_normal: Sequence[float] | None = None,
    xlim: tuple[float, float] | None = None,
    ylim: tuple[float, float] | None = None,
    zlim: tuple[float, float] | None = None,
    width: int = 1600,
    height: int = 520,
    line_width: float = 1.0,
    pad_factor: float = 1.12,
    show_axes_grid: bool = True,
    backend: str = "auto",
    wsl_distro: str = "Ubuntu-24.04",
) -> dict[str, Any]:
    """Render an OpenFOAM mesh or plane slice headlessly via ParaView."""
    case_path = Path(case_dir).resolve()
    out_path = Path(output_png).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    foam_marker = case_path / "case.foam"
    created_marker = not foam_marker.exists()
    if created_marker:
        foam_marker.write_text("", encoding="utf-8")

    pv_win = _find_windows_pvpython() if backend in ("auto", "windows") else None
    use_wsl = (backend == "wsl") or (backend == "auto" and pv_win is None)

    with tempfile.TemporaryDirectory(prefix="bf_pv_") as tmp:
        tmp_dir = Path(tmp)
        worker_py = tmp_dir / "pv_render.py"
        cfg_json = tmp_dir / "pv_config.json"
        worker_py.write_text(_PV_WORKER_SCRIPT, encoding="utf-8")

        cfg = {
            "foam_file": _to_wsl_path(foam_marker) if use_wsl else str(foam_marker),
            "output_png": _to_wsl_path(out_path) if use_wsl else str(out_path),
            "plane": plane,
            "use_slice": bool(use_slice),
            "slice_origin": list(slice_origin) if slice_origin is not None else [0.0, 0.0, 0.0],
            "slice_normal": list(slice_normal) if slice_normal is not None else [0.0, 0.0, 1.0],
            "xlim": list(xlim) if xlim is not None else None,
            "ylim": list(ylim) if ylim is not None else None,
            "zlim": list(zlim) if zlim is not None else None,
            "width": int(width),
            "height": int(height),
            "line_width": float(line_width),
            "pad_factor": float(pad_factor),
            "show_axes_grid": bool(show_axes_grid),
        }
        cfg_json.write_text(json.dumps(cfg, indent=2), encoding="utf-8")

        try:
            if use_wsl:
                cmd = [
                    "wsl", "-d", wsl_distro, "--exec", "bash", "-lc",
                    f"xvfb-run -a pvpython '{_to_wsl_path(worker_py)}' '{_to_wsl_path(cfg_json)}'",
                ]
            else:
                assert pv_win is not None
                cmd = [pv_win, "--force-offscreen-rendering", str(worker_py), str(cfg_json)]

            proc = subprocess.run(
                cmd, text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=120
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"ParaView headless render failed (code {proc.returncode}).\n"
                    f"STDOUT:\n{proc.stdout[-1500:]}\nSTDERR:\n{proc.stderr[-1500:]}"
                )
        finally:
            if created_marker and foam_marker.exists():
                try:
                    foam_marker.unlink()
                except OSError:
                    pass

    if not out_path.is_file() or out_path.stat().st_size == 0:
        raise RuntimeError(f"ParaView completed without creating {out_path}")

    return {
        "output": str(out_path),
        "backend": "wsl-xvfb-pvpython" if use_wsl else "windows-pvpython-offscreen",
        "width": width,
        "height": height,
        "bytes": out_path.stat().st_size,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_dir", type=Path, help="OpenFOAM case directory containing constant/polyMesh")
    parser.add_argument("output_png", type=Path, help="Destination PNG file path")
    parser.add_argument("--plane", default="XY", choices=("XY", "XZ", "YZ"))
    parser.add_argument("--slice", dest="use_slice", action="store_true", help="Apply ParaView plane slice")
    parser.add_argument("--origin", type=float, nargs=3, default=None, help="Slice plane origin")
    parser.add_argument("--normal", type=float, nargs=3, default=None, help="Slice plane normal")
    parser.add_argument("--xlim", type=float, nargs=2, default=None, help="Camera X view bounds")
    parser.add_argument("--ylim", type=float, nargs=2, default=None, help="Camera Y view bounds")
    parser.add_argument("--zlim", type=float, nargs=2, default=None, help="Camera Z view bounds")
    parser.add_argument("--width", type=int, default=1600)
    parser.add_argument("--height", type=int, default=520)
    parser.add_argument("--line-width", type=float, default=1.0)
    parser.add_argument("--pad", type=float, default=1.12)
    parser.add_argument("--no-axes-grid", action="store_true")
    parser.add_argument("--backend", default="auto", choices=("auto", "windows", "wsl"))
    args = parser.parse_args(argv)

    info = render_mesh_paraview(
        args.case_dir,
        args.output_png,
        plane=args.plane,
        use_slice=args.use_slice,
        slice_origin=args.origin,
        slice_normal=args.normal,
        xlim=tuple(args.xlim) if args.xlim else None,
        ylim=tuple(args.ylim) if args.ylim else None,
        zlim=tuple(args.zlim) if args.zlim else None,
        width=args.width,
        height=args.height,
        line_width=args.line_width,
        pad_factor=args.pad,
        show_axes_grid=not args.no_axes_grid,
        backend=args.backend,
    )
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
