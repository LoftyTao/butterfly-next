# coding: utf-8
"""Capture Grasshopper canvas segment screenshots from a .gh file inside Rhino 8.

Runs inside Rhino 8 CPython (via ScriptEditor or Rhino MCP run_python).
Opens the target .gh definition read-only, renders each GH_Group stage card
directly via ``GH_Canvas.GenerateHiResImage`` (stitching multi-tile outputs
losslessly via System.Drawing), and cleans up AutoSave files via
``doc.DestroyAutoSaveFiles()`` before closing.
"""
from __future__ import print_function

import math
import os
from pathlib import Path
import shutil

import Grasshopper as gh
from Grasshopper.GUI.Canvas import GH_Canvas
from System.Drawing import Bitmap, Color, Graphics, Rectangle, Size
from System.Drawing.Imaging import ImageFormat, PixelFormat


def _slugify(text, index):
    return "gh_stage_{:02d}.png".format(index)


def _rect_from_bounds(bounds, pad_canvas=24.0):
    x = int(math.floor(float(bounds.Left) - float(pad_canvas)))
    y = int(math.floor(float(bounds.Top) - float(pad_canvas)))
    r = int(math.ceil(float(bounds.Right) + float(pad_canvas)))
    b = int(math.ceil(float(bounds.Bottom) + float(pad_canvas)))
    return Rectangle(x, y, max(16, r - x), max(16, b - y))


def _stitch_tiles(files_out, out_size, target_path):
    tile_paths = [Path(str(f)) for f in files_out]
    if len(tile_paths) == 1:
        bmp = Bitmap(str(tile_paths[0]))
        try:
            bw, bh = int(bmp.Width), int(bmp.Height)
            tw = min(bw, int(out_size.Width)) if int(out_size.Width) > 0 else bw
            th = min(bh, int(out_size.Height)) if int(out_size.Height) > 0 else bh
            if tw < bw or th < bh:
                cropped = bmp.Clone(Rectangle(0, 0, tw, th), bmp.PixelFormat)
                try:
                    cropped.Save(str(target_path), ImageFormat.Png)
                finally:
                    cropped.Dispose()
            else:
                bmp.Save(str(target_path), ImageFormat.Png)
            final_dims = (tw, th)
        finally:
            bmp.Dispose()
        if tile_paths[0].resolve() != target_path.resolve():
            try:
                tile_paths[0].unlink()
            except OSError:
                pass
        return final_dims

    # Parse Grasshopper tile grid naming "<col>;<row>.png"
    tiles = []
    col_widths = {}
    row_heights = {}
    for tp in tile_paths:
        stem = tp.stem
        if ";" in stem:
            c_str, r_str = stem.split(";", 1)
            col, row = int(c_str), int(r_str)
        else:
            col, row = 0, 0
        tb = Bitmap(str(tp))
        try:
            w, h = int(tb.Width), int(tb.Height)
        finally:
            tb.Dispose()
        tiles.append((col, row, tp, w, h))
        col_widths[col] = max(col_widths.get(col, 0), w)
        row_heights[row] = max(row_heights.get(row, 0), h)

    cols = sorted(col_widths)
    rows = sorted(row_heights)
    col_x = {}
    acc = 0
    for c in cols:
        col_x[c] = acc
        acc += col_widths[c]
    total_w = acc

    row_y = {}
    acc = 0
    for r in rows:
        row_y[r] = acc
        acc += row_heights[r]
    total_h = acc

    final_w = min(total_w, int(out_size.Width)) if int(out_size.Width) > 0 else total_w
    final_h = min(total_h, int(out_size.Height)) if int(out_size.Height) > 0 else total_h

    canvas_bmp = Bitmap(final_w, final_h, PixelFormat.Format32bppArgb)
    try:
        g = Graphics.FromImage(canvas_bmp)
        try:
            g.Clear(Color.FromArgb(255, 248, 249, 250))
            for col, row, tp, _, _ in tiles:
                tb = Bitmap(str(tp))
                try:
                    g.DrawImageUnscaled(tb, col_x[col], row_y[row])
                finally:
                    tb.Dispose()
        finally:
            g.Dispose()
        canvas_bmp.Save(str(target_path), ImageFormat.Png)
    finally:
        canvas_bmp.Dispose()

    # Clean up Grasshopper temporary tile folder
    parent_dirs = set()
    for tp in tile_paths:
        parent_dirs.add(tp.parent)
        try:
            if tp.exists() and tp.resolve() != target_path.resolve():
                tp.unlink()
        except OSError:
            pass
    for pdir in parent_dirs:
        if pdir.resolve() != target_path.parent.resolve():
            try:
                pdir.rmdir()
            except OSError:
                pass

    return final_w, final_h


def _render_region(canvas, rect, out_dir, filename, zoom):
    settings = GH_Canvas.GH_ImageSettings()
    settings.Folder = str(out_dir)
    settings.FileName = filename
    settings.BackColour = Color.FromArgb(255, 248, 249, 250)
    settings.Zoom = float(zoom)

    res = canvas.GenerateHiResImage(rect, settings)
    if isinstance(res, tuple):
        files_out, out_size = res
    else:
        files_out, out_size = res, Size(rect.Width, rect.Height)
    if not files_out or len(files_out) == 0:
        raise RuntimeError("GenerateHiResImage returned no files for {}".format(filename))

    target = out_dir / filename
    w, h = _stitch_tiles(files_out, out_size, target)
    return str(target), w, h


def capture_gh_segments(
    gh_path,
    output_dir,
    *,
    zoom=1.3,
    padding_canvas=32.0,
    save_full=False,
    group_indices=None,
    inspect_objects=False,
):
    """Render each GH_Group stage card in ``gh_path`` to separate PNG files."""
    gh_file = Path(gh_path).resolve()
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    io = gh.Kernel.GH_DocumentIO()
    if not io.Open(str(gh_file)):
        raise RuntimeError("Failed to open Grasshopper file: {}".format(gh_file))

    doc = io.Document
    if doc is None:
        raise RuntimeError("GH_DocumentIO returned empty document for {}".format(gh_file))

    canvas = gh.Instances.ActiveCanvas
    if canvas is None:
        raise RuntimeError("Grasshopper ActiveCanvas is not initialized; start Grasshopper first.")
    prev_doc = canvas.Document

    results = []
    full_info = None
    try:
        doc.Enabled = False
        canvas.Document = doc
        for obj in doc.Objects:
            if obj.Attributes is None:
                obj.CreateAttributes()
            obj.Attributes.ExpireLayout()
            obj.Attributes.PerformLayout()

        groups = [
            obj for obj in doc.Objects
            if isinstance(obj, gh.Kernel.Special.GH_Group)
        ]
        groups.sort(key=lambda g: (float(g.Attributes.Bounds.Left), float(g.Attributes.Bounds.Top)))

        if save_full:
            doc_rect = _rect_from_bounds(doc.BoundingBox(False), pad_canvas=padding_canvas)
            fpath, fw, fh = _render_region(canvas, doc_rect, out_dir, "gh_full.png", zoom)
            full_info = {"file": fpath, "width": fw, "height": fh}

        for idx, grp in enumerate(groups, start=1):
            if group_indices is not None and idx not in group_indices:
                continue
            rect = _rect_from_bounds(grp.Attributes.Bounds, pad_canvas=padding_canvas)
            fname = _slugify(grp.NickName, idx)
            out_file, w, h = _render_region(canvas, rect, out_dir, fname, zoom)

            entry = {
                "index": idx,
                "group_name": str(grp.NickName),
                "file": out_file,
                "width": w,
                "height": h,
            }
            if inspect_objects:
                items = []
                for member in grp.Objects():
                    item = {
                        "type": type(member).__name__,
                        "name": str(getattr(member, "Name", "")),
                        "nickname": str(getattr(member, "NickName", "")),
                    }
                    if isinstance(member, gh.Kernel.Special.GH_Panel):
                        item["text"] = str(member.UserText)
                    elif isinstance(member, gh.Kernel.Special.GH_NumberSlider):
                        item["value"] = float(str(member.CurrentValue))
                    elif isinstance(member, gh.Kernel.Special.GH_BooleanToggle):
                        item["value"] = bool(member.Value)
                    elif isinstance(member, gh.Kernel.Special.GH_Scribble):
                        item["text"] = str(member.Text)
                    items.append(item)
                entry["objects"] = items
            results.append(entry)
    finally:
        canvas.Document = prev_doc
        try:
            doc.DestroyAutoSaveFiles()
        except Exception:
            pass
        try:
            doc.Dispose()
        except Exception:
            pass

    return {
        "gh_path": str(gh_file),
        "full_image": full_info,
        "segments": results,
    }
