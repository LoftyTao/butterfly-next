# coding: utf-8
"""Build clean, 100% native Grasshopper + Butterfly-Next + Ladybug Tools examples.

Zero custom Python modeling/parsing scripts, zero raw JSON dictionary blobs,
zero embedded pre-computed results. Every example uses native Grasshopper
components, latest Butterfly-Next components, Ladybug Tools visualization,
clear GH_Scribble annotations, and a strict horizontal-swimlane layout with
mathematically verified zero overlaps (including Sunglasses header clearance).

Run inside Rhino 8 CPython (via Rhino MCP run_python or ScriptEditor).
"""
from __future__ import print_function

from pathlib import Path
import struct
import System
from System.Drawing import Color, Font, FontStyle, PointF, RectangleF

import Grasshopper as gh
import Rhino.Geometry as rg

REPO = Path(__file__).resolve().parents[2]
EXAMPLES = REPO / "examples" / "grasshopper"
UMCF_STLS = REPO / "examples" / "openfoam" / "umcf" / "inputs"

# Soft pastel stage-card colors matching the core horizontal-swimlane examples
STAGE_COLORS = {
    "geo": (145, 212, 234, 250),       # sky blue
    "mesh": (145, 210, 242, 228),      # mint green
    "solve": (145, 250, 236, 210),     # warm sand
    "post": (145, 220, 226, 250),      # soft lavender
    "preview": (145, 250, 220, 226),   # soft rose
}

SUNGLASSES_PAD_TOP = 28.0
OBJ_MARGIN_X = 12.0
OBJ_MARGIN_Y = 12.0
STAGE_GUTTER_X = 140.0

# Verified native Grasshopper component GUIDs (Rhino 8)
GUIDS = {
    "Domain Box": "79aa7f47-397c-4d3f-9761-aaf421bb7f5f",
    "Construct Domain": "d1a28e95-cf96-4936-bf34-8bf142d731bf",
    "Construct Point": "3581f42a-9592-4549-bd6b-1c0fc39d067b",
    "Rectangle": "d93100b6-d50b-40b2-831a-814659dc38e3",
    "Boundary Surfaces": "d51e9b65-aa4e-4fd6-976c-cef35d421d05",
    "Deconstruct Brep": "8d372bdc-9800-45e9-8a26-6e33c5253e21",
    "List Item": "59daf374-bc21-4a5e-8282-5504fb7ae9ae",
    "Move": "e9eb1dcf-92f6-4d4d-84ae-96222d60f56b",
    "Extrude": "962034e9-cc27-4394-afc4-5c16e3447cf9",
    "Unit X": "79f9fbb3-8f1d-4d9a-88a9-f7961b1012cd",
    "Unit Y": "d3d195ea-2d59-4ffa-90b1-8b7ff3369f69",
    "Unit Z": "9103c240-a6a9-4223-9b42-dbd19bf38e2b",
    "XY Plane": "17b7152b-d30d-4d50-b9ef-c9fe25576fc2",
    "XZ Plane": "8cc3a196-f6a0-49ea-9ed9-0cb343a3ae64",
    "YZ Plane": "fad344bc-09b1-4855-a2e6-437ef5715fe3",
    "Line": "4c4e56eb-2f04-43f9-95a3-cc46a14f495a",
    "Arc 3Pt": "9fa1b081-b1c7-4a12-a163-0aa8da9ff6c4",
    "Edge Surface": "36132830-e2ef-4476-8ea1-6a43922344f0",
    "Mesh Surface": "58cf422f-19f7-42f7-9619-fc198c51c657",
    "Merge": "3cadddef-1e2b-4c09-9390-0e8f78f7609f",
    "Addition": "a0d62394-a118-422d-abb3-6af115c75b25",
    "Subtraction": "9c007a04-d0d9-48e4-9da3-9ba142bc4d46",
    "Multiplication": "ce46b74e-00c9-43c4-805a-193b69ea4a11",
    "Division": "9c85271f-89fa-4e9f-9f4a-d75802120ccc",
    "Negative": "a3371040-e552-4bc8-b0ff-10a840258e88",
    "Vector XYZ": "56b92eab-d121-43f7-94d3-6cd8f0ddead8",
    "Cylinder": "0373008a-80ee-45be-887d-ab5a244afc29",
    "Solid Union": "10434a15-da85-4281-bb64-a2b3a995b9c6",
    "Rotate": "b7798b74-037e-4f0c-8ac7-dc1043d093e0",
    "Sweep1": "bb6666e7-d0f4-41ec-a257-df2371619f13",
    "Cap Holes": "b648d933-ddea-4e75-834c-8f6f3793e311",
    "Join Curves": "8073a420-6bec-49e3-9b18-367f6fd76ac3",
    "Plane Surface": "439a55a5-2f9e-4f66-9de2-32f24fec2ef5",
    "Solid Difference": "fab11c30-2d9c-4d15-ab3c-2289f1ae5c21",
    "Region Difference": "f72c480b-7ee6-42ef-9821-c371e9203b44",
    "Rotate 3D": "3dfb9a77-6e05-4016-9f20-94f78607d672",
    "Stream Filter": "eeafc956-268e-461d-8e73-ee05c6f72c01",
    "Text Tag 3D": "5a41528b-12b9-40dc-a3f2-842034d267c4",
    "Format": "758d91a0-4aec-47f8-9671-16739a8a2c5d",
    "Colour Swatch": "9c53bac0-ba66-40bd-8154-ce9829b9db1a",
}


def _needs_sunglasses_pad(obj):
    return isinstance(obj, (gh.Kernel.GH_Component, gh.Kernel.Special.GH_ValueList))


def _layout_bounds(obj):
    if obj.Attributes is None:
        obj.CreateAttributes()
    obj.Attributes.ExpireLayout()
    obj.Attributes.PerformLayout()
    return obj.Attributes.Bounds


def _expanded_box(obj, margin_x=OBJ_MARGIN_X, margin_y=OBJ_MARGIN_Y):
    b = _layout_bounds(obj)
    top_pad = SUNGLASSES_PAD_TOP if _needs_sunglasses_pad(obj) else margin_y
    return (
        float(b.Left) - margin_x * 0.5,
        float(b.Top) - top_pad,
        float(b.Right) + margin_x * 0.5,
        float(b.Bottom) + margin_y * 0.5,
    )


def _move_obj(obj, dx, dy):
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return
    if isinstance(obj, gh.Kernel.Special.GH_Panel):
        b = obj.Attributes.Bounds
        nx, ny = float(b.X + dx), float(b.Y + dy)
        obj.Attributes.Pivot = PointF(nx, ny)
        obj.Attributes.Bounds = RectangleF(nx, ny, float(b.Width), float(b.Height))
    else:
        p = obj.Attributes.Pivot
        obj.Attributes.Pivot = PointF(float(p.X + dx), float(p.Y + dy))
    obj.Attributes.ExpireLayout()
    obj.Attributes.PerformLayout()


def _place_top_left(obj, left_x, top_y):
    b = _layout_bounds(obj)
    _move_obj(obj, float(left_x) - float(b.Left), float(top_y) - float(b.Top))
    return _layout_bounds(obj)


def _panel_auto_size(text, width=None, height=None, multiline=False):
    lines = str(text).splitlines() or [""]
    max_chars = max(len(ln) for ln in lines)
    is_list_panel = ("\n" in str(text)) and (not multiline)
    min_w = max(84, min(280, int(max_chars * 8.5 + 48))) if is_list_panel else max(56, min(260, int(max_chars * 8.5 + 26)))
    if is_list_panel:
        min_h = max(56, int(len(lines) * 18 + 30))
    elif len(lines) <= 1 and not multiline:
        min_h = 24
    else:
        min_h = max(28, int(len(lines) * 18 + 14))
    w = min_w if width is None else max(float(width), float(min_w)) if is_list_panel else float(width)
    h = min_h if height is None else max(float(height), float(min_h)) if is_list_panel else float(height)
    return float(w), float(h)


class CanvasBuilder(object):
    """Construct horizontal-swimlane Grasshopper documents with verified zero overlaps."""

    def __init__(self, title, description=""):
        self.doc = gh.Kernel.GH_Document()
        self.doc.Properties.Description = description or title
        self._server = gh.Instances.ComponentServer
        self._proxy_cache = {}
        self._stages = []
        self._current_stage = None
        self._banner = None
        self.set_banner(title, description)

    def _find_proxy(self, name):
        if not self._proxy_cache:
            for p in self._server.ObjectProxies:
                if p.Obsolete:
                    continue
                self._proxy_cache[str(p.Guid).lower()] = p
                if p.Desc.Name not in self._proxy_cache:
                    self._proxy_cache[p.Desc.Name] = p
        if name in GUIDS:
            p = self._proxy_cache.get(GUIDS[name].lower())
            if p is not None:
                return p
        p = self._proxy_cache.get(name)
        if p is not None:
            return p
        raise KeyError("Grasshopper component not found: " + name)

    def _track(self, obj, x, y, add_to_stage=True):
        obj.CreateAttributes()
        obj.Attributes.Pivot = PointF(float(x), float(y))
        self.doc.AddObject(obj, False)
        obj.Attributes.ExpireLayout()
        obj.Attributes.PerformLayout()
        if add_to_stage and self._current_stage is not None:
            self._current_stage["objs"].append(obj)
        return obj

    def set_banner(self, title, summary=""):
        text = title if not summary else (title + "\n" + summary)
        s = gh.Kernel.Special.GH_Scribble()
        s.Text = text
        s.Font = Font("Microsoft YaHei UI", 13.0, FontStyle.Bold)
        self._banner = self._track(s, 80, 20, add_to_stage=False)
        return self._banner

    def begin_stage(self, title, note="", color_key="geo"):
        rgba = STAGE_COLORS.get(color_key, (145, 212, 234, 250))
        stg = {
            "title": title,
            "note": note,
            "rgba": rgba,
            "objs": [],
            "note_obj": None,
        }
        self._stages.append(stg)
        self._current_stage = stg
        return stg

    def end_stage(self):
        self._current_stage = None

    def scribble(self, text, x, y, size=10, bold=False, add_to_stage=True):
        s = gh.Kernel.Special.GH_Scribble()
        s.Text = text
        style = FontStyle.Bold if bold else FontStyle.Regular
        s.Font = Font("Microsoft YaHei UI", float(size), style)
        return self._track(s, x, y, add_to_stage=add_to_stage)

    def comp(self, name, x, y, nick=None, preview=None):
        p = self._find_proxy(name)
        obj = p.CreateInstance()
        # Clear default GhPython bitmap ONLY on Butterfly components; never strip
        # IconOverride on Ladybug / Honeybee / HB-Energy / HB-Radiance components
        # whose custom icons live in IconOverride.
        cat = str(getattr(p.Desc, "Category", "") or "")
        if cat == "Butterfly" and hasattr(obj, "SetIconOverride"):
            obj.SetIconOverride(None)
        if nick:
            obj.NickName = nick
        if preview is not None and hasattr(obj, "Hidden"):
            obj.Hidden = not preview
        return self._track(obj, x, y)

    def panel(self, text, x, y, nick="", width=None, height=None, multiline=False):
        p = gh.Kernel.Special.GH_Panel()
        p.UserText = str(text)
        p.NickName = nick
        is_list_panel = ("\n" in str(text)) and (not multiline)
        p.Properties.Multiline = bool(multiline)
        p.Properties.DrawIndices = bool(is_list_panel)
        p.Properties.DrawPaths = bool(is_list_panel)
        w, h = _panel_auto_size(text, width=width, height=height, multiline=multiline)
        self._track(p, x, y)
        p.Attributes.Bounds = RectangleF(float(x), float(y), w, h)
        p.Attributes.ExpireLayout()
        p.Attributes.PerformLayout()
        return p

    def slider(self, nick, value, lo, hi, decimals=1, x=0, y=0):
        s = gh.Kernel.Special.GH_NumberSlider()
        s.NickName = nick
        s.Slider.Minimum = System.Decimal(float(lo))
        s.Slider.Maximum = System.Decimal(float(hi))
        s.Slider.DecimalPlaces = int(decimals)
        s.Slider.Type = (
            gh.GUI.Base.GH_SliderAccuracy.Integer
            if decimals == 0
            else gh.GUI.Base.GH_SliderAccuracy.Float
        )
        s.SetSliderValue(System.Decimal(float(value)))
        return self._track(s, x, y)

    def toggle(self, nick, value=False, x=0, y=0):
        t = gh.Kernel.Special.GH_BooleanToggle()
        t.NickName = nick
        t.Value = bool(value)
        return self._track(t, x, y)

    def value_list(self, nick, items, selected_idx=0, x=0, y=0):
        vl = gh.Kernel.Special.GH_ValueList()
        vl.NickName = nick
        vl.ListItems.Clear()
        for label, expr in items:
            vl.ListItems.Add(gh.Kernel.Special.GH_ValueListItem(label, str(expr)))
        vl.SelectItem(int(selected_idx))
        return self._track(vl, x, y)

    def mesh_param(self, nick, rhino_mesh, x, y, preview=True):
        pm = gh.Kernel.Parameters.Param_Mesh()
        pm.NickName = nick
        pm.SetPersistentData(gh.Kernel.Types.GH_Mesh(rhino_mesh))
        pm.Hidden = not preview
        return self._track(pm, x, y)

    def curve_param(self, nick, rhino_curves, x, y, preview=True):
        pc = gh.Kernel.Parameters.Param_Curve()
        pc.NickName = nick
        for crv in rhino_curves:
            pc.PersistentData.Append(gh.Kernel.Types.GH_Curve(crv))
        pc.Hidden = not preview
        return self._track(pc, x, y)

    def merge_comp(self, x, y, n_inputs, nick=None):
        m = self.comp("Merge", x, y, nick=nick)
        for idx in range(m.Params.Input.Count, int(n_inputs)):
            pn = gh.Kernel.Parameters.Param_GenericObject()
            pn.Name = "Data {}".format(idx + 1)
            pn.NickName = "D{}".format(idx + 1)
            m.Params.RegisterInputParam(pn)
        _layout_bounds(m)
        return m

    def stream_filter(self, x, y, n_streams=3, nick="Preview Layer"):
        sf = self.comp("Stream Filter", x, y, nick=nick)
        while sf.Params.Input.Count < int(n_streams) + 1:
            param = sf.CreateParameter(gh.Kernel.GH_ParameterSide.Input, sf.Params.Input.Count)
            sf.Params.RegisterInputParam(param)
        sf.VariableParameterMaintenance()
        _layout_bounds(sf)
        return sf

    def planar_rect_curve(self, plane_name, origin_xyz, u_dom, v_dom, x, y, nick="Rect"):
        """Create a native GH planar Rectangle curve without creating a surface yet."""
        pln = self.comp(plane_name, x - 180, y, preview=False)
        ox, oy, oz = origin_xyz
        self.attach_inputs(pln, [("O", self.panel("{},{},{}".format(ox, oy, oz), x - 310, y))], gap_x=38.0)
        rect = self.comp("Rectangle", x, y, nick=nick, preview=False)
        self.wire(pln, rect, "P")
        self.attach_inputs(
            rect,
            [("X", self.panel(u_dom, x - 120, y + 25)), ("Y", self.panel(v_dom, x - 120, y + 55))],
            gap_x=40.0,
        )
        return pln, rect

    def cutout_planar_surface(
        self, plane_name, origin_xyz, outer_u, outer_v, holes_uv, x, y,
        nick="Cutout Wall", edge_touching=False, preview=True, create_hole_surfaces=True,
    ):
        """Create a planar Brep face with rectangular cutouts and return (wall_srf, [hole_srfs]).

        Uses native Boundary Surfaces for strictly interior holes, or Region Difference +
        Boundary Surfaces when a cutout touches the outer boundary edge (e.g. door gap).
        """
        pln, r_out = self.planar_rect_curve(plane_name, origin_xyz, outer_u, outer_v, x - 440, y, nick="Outer Rect")
        hole_rects = []
        hole_srfs = []
        for idx, (h_nick, hu, hv) in enumerate(holes_uv):
            hy = y + (idx + 1) * 140
            r_h = self.comp("Rectangle", x - 440, hy, nick=h_nick + " Rect", preview=False)
            self.wire(pln, r_h, "P", faint=True)
            self.attach_inputs(
                r_h,
                [("X", self.panel(hu, x - 560, hy + 20)), ("Y", self.panel(hv, x - 560, hy + 50))],
                gap_x=40.0,
            )
            hole_rects.append(r_h)
            if create_hole_surfaces:
                s_h = self.comp("Boundary Surfaces", x - 180, hy, nick=h_nick, preview=preview)
                self.wire(r_h, s_h, "E", "R")
                hole_srfs.append(s_h)

        if edge_touching:
            if len(hole_rects) == 1:
                b_src, b_port = hole_rects[0], "R"
            else:
                hm = self.merge_comp(x - 280, y + 90, len(hole_rects), nick="Holes")
                for idx, rh in enumerate(hole_rects):
                    self.wire(rh, hm, idx, "R")
                b_src, b_port = hm, "R"
            rd = self.comp("Region Difference", x - 180, y, nick="Cutout Curves", preview=False)
            self.wire(r_out, rd, "A", "R")
            self.wire(b_src, rd, "B", b_port)
            self.wire(pln, rd, "P", faint=True)
            wall_srf = self.comp("Boundary Surfaces", x, y, nick=nick, preview=preview)
            self.wire(rd, wall_srf, "E", "R")
        else:
            cm = self.merge_comp(x - 200, y, 1 + len(hole_rects), nick="Outer+Holes")
            self.wire(r_out, cm, 0, "R")
            for idx, rh in enumerate(hole_rects):
                self.wire(rh, cm, idx + 1, "R")
            wall_srf = self.comp("Boundary Surfaces", x, y, nick=nick, preview=preview)
            self.wire(cm, wall_srf, "E", "R")
        return wall_srf, hole_srfs

    def _get_param(self, obj, key, is_input=True):
        if not hasattr(obj, "Params"):
            return obj
        coll = obj.Params.Input if is_input else obj.Params.Output
        if isinstance(key, int):
            return coll[key]
        for p in coll:
            if p.Name == key or p.NickName == key:
                return p
        avail = ["{}:{}".format(p.NickName, p.Name) for p in coll]
        raise KeyError("Port '{}' not found on {}. Available: {}".format(key, obj.Name, avail))

    def wire(self, src, dst, dst_port=0, src_port=0, faint=False):
        sp = self._get_param(src, src_port, is_input=False)
        dp = self._get_param(dst, dst_port, is_input=True)
        dp.AddSource(sp)
        if faint:
            dp.WireDisplay = gh.Kernel.GH_ParamWireDisplay.faint
        return dp

    def flatten(self, obj, port, is_input=True):
        p = self._get_param(obj, port, is_input=is_input)
        p.DataMapping = gh.Kernel.GH_DataMapping.Flatten

    def attach_inputs(self, comp, specs, gap_x=58.0, row_gap=10.0):
        """Place dedicated input controls cleanly to the LEFT of comp, aligned to its ports.

        specs: list of tuples (port_key, control_obj) OR (port_key, control_obj, src_port).
        All controls are right-aligned to (comp.Left - gap_x) in top-to-bottom port order.
        """
        cb = _layout_bounds(comp)
        right_edge = float(cb.Left) - float(gap_x)
        # Resolve exact port Y order
        resolved = []
        for item in specs:
            if len(item) == 2:
                port_key, ctrl = item
                src_port = 0
            else:
                port_key, ctrl, src_port = item
            dp = self._get_param(comp, port_key, is_input=True)
            py = float(dp.Attributes.Pivot.Y) if dp.Attributes is not None else float(cb.Top)
            resolved.append((py, port_key, ctrl, src_port))
        resolved.sort(key=lambda t: t[0])

        cursor_y = None
        for py, port_key, ctrl, src_port in resolved:
            b = _layout_bounds(ctrl)
            top_pad = SUNGLASSES_PAD_TOP if _needs_sunglasses_pad(ctrl) else 4.0
            desired_top = py - float(b.Height) * 0.5
            if cursor_y is not None:
                min_top = cursor_y + top_pad + row_gap
                if desired_top < min_top:
                    desired_top = min_top
            left_x = right_edge - float(b.Width)
            nb = _place_top_left(ctrl, left_x, desired_top)
            cursor_y = float(nb.Bottom)
            self.wire(ctrl, comp, port_key, src_port)
        return comp

    def attach_report(self, comp, nick="Report", width=260, height=110, gap_x=56.0, port="report"):
        cb = _layout_bounds(comp)
        rep = self.panel("", float(cb.Right) + gap_x, float(cb.Top), nick=nick, width=width, height=height, multiline=True)
        self.wire(comp, rep, 0, port)
        return rep

    def domain_box(self, x0, x1, y0, y1, z0, z1, x, y, nick="Box", preview=True, z0_src=None, z1_src=None):
        """Create a compact native GH Domain Box using clean 'a To b' domain panels."""
        box = self.comp("Domain Box", x, y, nick=nick, preview=preview)
        px = self.panel("{} To {}".format(x0, x1), x - 180, y - 30)
        py = self.panel("{} To {}".format(y0, y1), x - 180, y)
        if z0_src is None and z1_src is None:
            pz = self.panel("{} To {}".format(z0, z1), x - 180, y + 30)
            self.attach_inputs(box, [("X", px), ("Y", py), ("Z", pz)])
        else:
            dz = self.comp("Construct Domain", x - 150, y + 48, nick="Z Dom")
            z_specs = []
            if z0_src is None:
                z_specs.append((0, self.panel(str(z0), x - 280, y + 36)))
            else:
                self.wire(z0_src, dz, 0)
            if z1_src is None:
                z_specs.append((1, self.panel(str(z1), x - 280, y + 66)))
            else:
                self.wire(z1_src, dz, 1)
            if z_specs:
                self.attach_inputs(dz, z_specs, gap_x=44.0)
            self.attach_inputs(box, [("X", px), ("Y", py), ("Z", dz)])
        return box

    def point_3d(self, x_s, y_s, z_s, x, y, nick="Point", preview=False):
        """Create a native GH Construct Point with three clean left-aligned panels."""
        pt = self.comp("Construct Point", x, y, nick=nick, preview=preview)
        self.attach_inputs(pt, [
            ("X", self.panel(str(x_s), x - 120, y - 30)),
            ("Y", self.panel(str(y_s), x - 120, y)),
            ("Z", self.panel(str(z_s), x - 120, y + 30)),
        ], gap_x=40.0)
        return pt

    def planar_rect_surface(self, plane_name, origin_xyz, u_dom, v_dom, x, y, nick="Patch", preview=True):
        """Create a clean native GH planar rectangular Brep face (Plane -> Rectangle -> Boundary Surfaces)."""
        pln = self.comp(plane_name, x - 310, y, preview=False)
        ox, oy, oz = origin_xyz
        self.attach_inputs(pln, [("O", self.panel("{},{},{}".format(ox, oy, oz), x - 440, y))], gap_x=38.0)
        rect = self.comp("Rectangle", x - 160, y, preview=False)
        self.wire(pln, rect, "P")
        self.attach_inputs(
            rect,
            [("X", self.panel(u_dom, x - 280, y + 25)), ("Y", self.panel(v_dom, x - 280, y + 55))],
            gap_x=40.0,
        )
        srf = self.comp("Boundary Surfaces", x, y, nick=nick, preview=preview)
        self.wire(rect, srf, "E", "R")
        return srf

    def _resolve_stage_overlaps(self, objs):
        """Deterministically resolve any raw or Sunglasses-header overlap inside a stage."""
        if len(objs) <= 1:
            return
        for _ in range(80):
            # Sort left-to-right, top-to-bottom so downstream/lower items move cleanly
            ordered = sorted(
                objs,
                key=lambda o: (round(float(_layout_bounds(o).Top), 1), round(float(_layout_bounds(o).Left), 1)),
            )
            moved = False
            n = len(ordered)
            for i in range(n):
                o1 = ordered[i]
                l1, t1, r1, b1 = _expanded_box(o1)
                for j in range(i + 1, n):
                    o2 = ordered[j]
                    l2, t2, r2, b2 = _expanded_box(o2)
                    if l1 < r2 and r1 > l2 and t1 < b2 and b1 > t2:
                        # Prefer pushing o2 down to preserve horizontal swimlane columns;
                        # if horizontal overlap is small (< 32 px), push o2 right instead.
                        overlap_x = min(r1, r2) - max(l1, l2)
                        overlap_y = min(b1, b2) - max(t1, t2)
                        if overlap_x < 36.0 and overlap_x < overlap_y:
                            _move_obj(o2, (r1 - l2) + 8.0, 0.0)
                        else:
                            _move_obj(o2, 0.0, (b1 - t2) + 6.0)
                        moved = True
            if not moved:
                break

    def _finalize_layout_and_groups(self):
        # 1. Position banner cleanly at (80, 20)
        stage_top_y = 135.0
        if self._banner is not None:
            bb = _place_top_left(self._banner, 80.0, 20.0)
            stage_top_y = max(135.0, float(bb.Bottom) + 46.0)

        # 2. For each stage: resolve internal overlaps, place stage note above components,
        #    then shift stage left-to-right with clean horizontal gutters.
        cursor_x = 80.0
        for stg in self._stages:
            objs = stg["objs"]
            if not objs:
                continue
            self._resolve_stage_overlaps(objs)

            # Compute stage component bounds
            min_x = min(float(_layout_bounds(o).Left) for o in objs)
            min_y = min(
                float(_layout_bounds(o).Top) - (SUNGLASSES_PAD_TOP if _needs_sunglasses_pad(o) else 0.0)
                for o in objs
            )

            # Create stage note scribble above the stage components (inside the group card)
            note_obj = None
            note_h = 0.0
            if stg["note"]:
                note_obj = self.scribble(stg["note"], min_x, min_y - 120.0, size=9.5, add_to_stage=False)
                nb = _layout_bounds(note_obj)
                note_h = float(nb.Height) + 28.0
                _place_top_left(note_obj, min_x, min_y - note_h)
                stg["note_obj"] = note_obj

            all_stage_objs = ([note_obj] if note_obj is not None else []) + list(objs)

            # Shift entire stage so its top-left aligns cleanly at (cursor_x, stage_top_y)
            s_min_x = min(float(_layout_bounds(o).Left) for o in all_stage_objs)
            s_min_y = min(
                float(_layout_bounds(o).Top) - (SUNGLASSES_PAD_TOP if _needs_sunglasses_pad(o) else 0.0)
                for o in all_stage_objs
            )
            dx = cursor_x - s_min_x
            dy = stage_top_y - s_min_y
            for o in all_stage_objs:
                _move_obj(o, dx, dy)

            s_max_x = max(float(_layout_bounds(o).Right) for o in all_stage_objs)
            cursor_x = s_max_x + STAGE_GUTTER_X

            # Create pastel Box group around all_stage_objs
            grp = gh.Kernel.Special.GH_Group()
            grp.NickName = stg["title"]
            a, r, g, bl = stg["rgba"]
            grp.Colour = Color.FromArgb(a, r, g, bl)
            grp.Border = gh.Kernel.Special.GH_GroupBorder.Box
            self.doc.AddObject(grp, False)
            for o in all_stage_objs:
                grp.AddObject(o.InstanceGuid)
            grp.ExpireCaches()

    def _assert_zero_overlaps(self, label):
        items = []
        groups = []
        for obj in self.doc.Objects:
            if isinstance(obj, gh.Kernel.Special.GH_Group):
                groups.append(obj)
                continue
            b = _layout_bounds(obj)
            top_pad = 22.0 if _needs_sunglasses_pad(obj) else 4.0
            items.append((
                obj.NickName or obj.Name,
                float(b.Left), float(b.Top) - top_pad, float(b.Right), float(b.Bottom),
                float(b.Left), float(b.Top), float(b.Right), float(b.Bottom),
            ))
        raw_hits = []
        sg_hits = []
        for i in range(len(items)):
            k1, l1, t1, r1, b1, rl1, rt1, rr1, rb1 = items[i]
            for j in range(i + 1, len(items)):
                k2, l2, t2, r2, b2, rl2, rt2, rr2, rb2 = items[j]
                if rl1 < rr2 and rr1 > rl2 and rt1 < rb2 and rb1 > rt2:
                    raw_hits.append("{} <-> {}".format(k1, k2))
                elif l1 < r2 and r1 > l2 and t1 < b2 and b1 > t2:
                    sg_hits.append("{} <-> {}".format(k1, k2))
        grp_hits = []
        gb = []
        for g in groups:
            g.Attributes.ExpireLayout()
            g.Attributes.PerformLayout()
            gb.append((g.NickName, g.Attributes.Bounds))
        for i in range(len(gb)):
            for j in range(i + 1, len(gb)):
                if gb[i][1].IntersectsWith(gb[j][1]):
                    grp_hits.append("{} <-> {}".format(gb[i][0], gb[j][0]))
        if raw_hits or sg_hits or grp_hits:
            raise AssertionError(
                "{} overlap check failed: raw={} sg={} grp={}".format(
                    label, raw_hits[:5], sg_hits[:5], grp_hits[:5]
                )
            )

    def save(self, path):
        self._finalize_layout_and_groups()
        path = Path(path)
        self._assert_zero_overlaps(path.name)
        path.parent.mkdir(parents=True, exist_ok=True)
        io = gh.Kernel.GH_DocumentIO(self.doc)
        ok = io.SaveQuiet(str(path))
        self.doc.DestroyAutoSaveFiles()
        self.doc.Dispose()
        if not ok:
            raise RuntimeError("Failed to save " + str(path))
        return path


def load_binary_stl_as_rhino_mesh(stl_path):
    """Read a binary STL file into a valid Rhino.Geometry.Mesh (used at build time only)."""
    raw = Path(stl_path).read_bytes()
    mesh = rg.Mesh()
    vmap = {}
    for row in struct.iter_unpack("<12fH", raw[84:]):
        idxs = []
        for j in (3, 6, 9):
            xyz = (row[j], row[j + 1], row[j + 2])
            vi = vmap.get(xyz)
            if vi is None:
                vi = mesh.Vertices.Add(*xyz)
                vmap[xyz] = vi
            idxs.append(vi)
        mesh.Faces.AddFace(idxs[0], idxs[1], idxs[2])
    mesh.Normals.ComputeNormals()
    mesh.Compact()
    return mesh


def _plane_probe_mesh(b, x_org, y_org, z_org, sx, sy, u_cnt, v_cnt, plane_type, px, py,
                      slider_axis=None, slider_cfg=None):
    """Create a clean horizontal-swimlane planar quad mesh for BF Post Probe Grid."""
    if slider_axis is None:
        pln = b.comp(plane_type, px, py, preview=False)
        b.attach_inputs(pln, [("O", b.panel("{},{},{}".format(x_org, y_org, z_org), px - 140, py))])
        rx = px + 180
    else:
        pt = b.comp("Construct Point", px, py, nick="Slice Origin", preview=False)
        specs = []
        for ax, val in (("X", x_org), ("Y", y_org), ("Z", z_org)):
            if ax == slider_axis:
                snick, sval, slo, shi, sdec = slider_cfg
                specs.append((ax, b.slider(snick, sval, slo, shi, sdec, px - 220, py)))
            else:
                specs.append((ax, b.panel(str(val), px - 140, py)))
        b.attach_inputs(pt, specs)
        pln = b.comp(plane_type, px + 160, py, preview=False)
        b.wire(pt, pln, "O")
        rx = px + 340

    rect = b.comp("Rectangle", rx, py, preview=False)
    b.wire(pln, rect, "P")
    b.attach_inputs(rect, [
        ("X", b.panel("0 To {}".format(sx), rx - 140, py + 24)),
        ("Y", b.panel("0 To {}".format(sy), rx - 140, py + 54)),
    ], gap_x=42.0)

    srf = b.comp("Boundary Surfaces", rx + 160, py, preview=False)
    b.wire(rect, srf, "E", "R")

    msh = b.comp("Mesh Surface", rx + 360, py, nick="Probe Mesh", preview=False)
    b.wire(srf, msh, "S", "S")
    b.attach_inputs(msh, [
        ("U", b.panel(str(u_cnt), rx + 240, py + 20)),
        ("V", b.panel(str(v_cnt), rx + 240, py + 50)),
    ], gap_x=42.0)
    return msh


def _add_umcf_postprocess(b, solver_comp, is_district=False):
    """Attach decoupled BF Post Probe Grid -> BF Probe Series -> BF Load Probe Result -> LB Preview."""
    b.begin_stage(
        "4 :: 解耦后处理与 Ladybug 可视化",
        "求解完成后将 Run Probe 设为 True，独立采样切面（无需重算流体）；\n"
        "可在 Field 下拉列表切换 U（风速）、T（气温）或 w（比湿），另可运行 Check Mesh 检查网格。",
        color_key="post",
    )
    if not is_district:
        msh = _plane_probe_mesh(
            b, "30", "125", "0", "70", "25", "70", "25", "XZ Plane", 240, 200,
            slider_axis="Y", slider_cfg=("Slice Y (m)", 125.0, 100.0, 150.0, 1),
        )
    else:
        msh = _plane_probe_mesh(
            b, "0", "0", "1.5", "250", "180", "100", "72", "XY Plane", 240, 200,
            slider_axis="Z", slider_cfg=("Slice Z (m)", 1.5, 0.5, 20.0, 1),
        )

    probe_grid = b.comp("BF Post Probe Grid", 1220, 200)
    b.wire(msh, probe_grid, "_geo", "M")
    b.attach_inputs(probe_grid, [
        ("_name_", b.panel("section", 1060, 220)),
        ("_fields_", b.panel("U\nT\nw", 1060, 260, width=72, height=68)),
    ])

    series = b.comp("BF Probe Series", 1560, 200)
    b.wire(solver_comp, series, "_case_dir", "case_dir", faint=True)
    b.wire(probe_grid, series, "_probe_cloud", "probe_cloud")
    b.attach_inputs(series, [
        ("region_", b.panel("air", 1400, 230)),
        ("run_", b.toggle("Run Probe", False, 1400, 280)),
    ])

    pick = b.comp("List Item", 1900, 200)
    b.wire(series, pick, "L", "results")
    b.attach_inputs(pick, [("i", b.slider("Hour Index", 0, 0, 23, 0, 1700, 230))])

    # Color legend lane below main lane
    col_range = b.comp("LB Color Range", 1840, 420)
    b.attach_inputs(col_range, [("_index_", b.panel("0", 1740, 420))])
    leg_par = b.comp("LB Legend Parameters", 2060, 420)
    b.wire(col_range, leg_par, "colors_", "colors")

    loader = b.comp("BF Load Probe Result", 2340, 200)
    b.wire(pick, loader, "_probe_result", "i")
    b.wire(leg_par, loader, "legend_par_", "leg_par")
    field_vl = b.value_list("Field", [("Velocity (U)", '"U"'), ("Air Temp (T)", '"T"'), ("Humidity (w)", '"w"')], 0, 2140, 220)
    b.attach_inputs(loader, [
        ("_field_", field_vl),
        ("color_mode_", b.panel("1", 2140, 280)),
    ])

    vis = b.comp("LB Preview VisualizationSet", 2680, 200)
    b.wire(loader, vis, "_vis_set", "vis_set")

    # Mesh QA lane cleanly separated below probe lane
    chk = b.comp("BF Check Mesh", 1220, 460)
    b.wire(solver_comp, chk, "_case_dir", "case_dir", faint=True)
    b.attach_inputs(chk, [
        ("region_", b.panel("air", 1060, 460)),
        ("_run", b.toggle("Check Mesh", False, 1060, 505)),
    ])
    b.attach_report(chk, nick="Mesh Quality", width=260, height=110)
    b.end_stage()


def _add_cfd_postprocess(
    b, case_src, case_port, probe_spec, fields_text, use_series=True,
    frame_max=10, frame_default=0, legend_bounds=None,
):
    """Attach decoupled post-processing + Ladybug Tools visualization on a clean horizontal stage."""
    b.begin_stage(
        "4 :: 解耦后处理与 Ladybug 可视化",
        "求解完成后启用 Run Post，按需采样任意平面并输出 Ladybug VisualizationSet；\n"
        "修改采样平面或色标参数无需重新求解流场。",
        color_key="post",
    )
    x_org, y_org, z_org, sx, sy, u_cnt, v_cnt, plane_type = probe_spec
    probe_mesh = _plane_probe_mesh(b, x_org, y_org, z_org, sx, sy, u_cnt, v_cnt, plane_type, 220, 200)

    pg = b.comp("BF Post Probe Grid", 1040, 200)
    b.wire(probe_mesh, pg, "_geo", "M")
    b.attach_inputs(pg, [
        ("_name_", b.panel("probe_grid", 880, 220)),
        ("_fields_", b.panel(fields_text, 880, 260, width=82, height=68)),
    ])

    if use_series:
        runner = b.comp("BF Probe Series", 1380, 200)
        b.wire(case_src, runner, "_case_dir", case_port, faint=True)
        b.wire(pg, runner, "_probe_cloud", "probe_cloud")
        b.attach_inputs(runner, [("run_", b.toggle("Run Post", False, 1220, 260))])

        pick = b.comp("List Item", 1720, 200)
        b.wire(runner, pick, "L", "results")
        b.attach_inputs(pick, [("i", b.slider("Frame", frame_default, 0, frame_max, 0, 1520, 230))])
        res_src, res_port = pick, "i"
        lx = 2160
    else:
        runner = b.comp("BF Run PostProcess", 1380, 200)
        b.wire(case_src, runner, "_case_dir", case_port, faint=True)
        b.wire(pg, runner, "samplers_", "probe_cloud")
        b.attach_inputs(runner, [("_run", b.toggle("Run Post", False, 1220, 260))])
        res_src, res_port = runner, "result_json"
        lx = 1860

    cr = b.comp("LB Color Range", lx - 540, 440)
    b.attach_inputs(cr, [("_index_", b.panel("0", lx - 640, 440))])
    lp = b.comp("LB Legend Parameters", lx - 260, 440)
    b.wire(cr, lp, "colors_", "colors")
    if legend_bounds is not None:
        lo_str, hi_str = legend_bounds
        b.attach_inputs(lp, [
            ("min_", b.panel(str(lo_str), lx - 400, 390)),
            ("max_", b.panel(str(hi_str), lx - 400, 425)),
        ])

    field_items = [(f.strip(), '"{}"'.format(f.strip())) for f in fields_text.splitlines() if f.strip()]
    fvl = b.value_list("Field", field_items, 0, lx - 220, 220)

    loader = b.comp("BF Load Probe Result", lx, 200)
    b.wire(res_src, loader, "_probe_result", res_port)
    b.wire(lp, loader, "legend_par_", "leg_par")
    b.attach_inputs(loader, [
        ("_field_", fvl),
        ("color_mode_", b.panel("1", lx - 180, 280)),
    ])

    vis = b.comp("LB Preview VisualizationSet", lx + 340, 200)
    b.wire(loader, vis, "_vis_set", "vis_set")
    b.end_stage()


# ---------------------------------------------------------------------------
# 1. UMCF Official Tutorial Replicas (01..06) — Unified UMCF + HAM Workflow
# ---------------------------------------------------------------------------

def _attach_ham_air(b, props, has_ham, district=False):
    """Expose the tutorial air equation controls separately from the hour count."""
    turb = b.comp("BF Turbulence Model", 190, 735)
    b.attach_inputs(turb, [
        ("_model_", b.panel("RealizableKE" if district else "KEpsilon", 10, 660)),
        ("_wall_treatment_", b.panel("atm_rough_wall", 10, 710, width=146)),
        ("nut_max_coeff_", b.panel("1e7" if district else "1e6", 10, 760)),
    ])
    b.wire(turb, props, "turbulence_", "turbulence")
    if has_ham:
        b.wire(b.panel("auto", 152, 850, nick="Humidity inlet", width=166, height=38),
               props, "humidity_reference_")
    scheme = "robust_first_order" if district else "standard_second_order"
    b.wire(b.panel(scheme, 152, 908, nick="Air scheme", width=206, height=38),
           props, "air_scheme_")
    if district:
        b.wire(b.toggle("Pressure outlets", True, 152, 970), props, "pressure_outlets_")


def build_umcf_street_canyon(variant):
    """Build UMCF official tutorial replicas 01..04 using BF Room + BF HAM Set + BF UMCF."""
    titles = {
        "01_streetCanyon_CFD": (
            "UMCF 官方教程复刻 01 · 街谷纯空气 CFD（streetCanyon_CFD）",
            "使用原生 Grasshopper Domain Box 与 BF Room / BF BlockMesh Settings 组建标准 BF Model，\n"
            "接入 BF UMCF Weather → BF UMCF Properties → BF Run UMCF，自动生成 28 块共形街谷网格并运行 bfUrbanHAM。",
            False, False, False,
        ),
        "02_streetCanyon_CFDHAM": (
            "UMCF 官方教程复刻 02 · 街谷流固热湿耦合（BF HAM Set 一键配置）",
            "仅需 1 个 BF HAM Set（StreetCanyon 预设）直连 BF UMCF Properties.ham_set_，自动推导街谷路面与两侧砖墙多孔固体，\n"
            "零重复几何连线、零手画薄壳固体盒，同步驱动长短波辐射（viewFactorsGen + solarRayTracingGen）与热湿耦合。",
            True, False, False,
        ),
        "03_streetCanyon_CFDHAM_grass": (
            "UMCF 官方教程复刻 03 · 街谷草地蒸散与土壤 HAM 协同（BF HAM Set + Surface Props）",
            "使用 BF HAM Set（GrassCanyon 预设：2.0 m 土壤路面 + 砖墙）协同 BF UMCF Surface Props（land_cover=grass, Grass LAI），\n"
            "零重复几何连线，一键同步激活 UMCF simpleGrass 蒸散降温与多孔土壤热湿耦合。",
            True, True, False,
        ),
        "04_streetCanyon_CFDHAM_veg": (
            "UMCF 官方教程复刻 04 · 街谷树冠植被与 BF Room HAM 属性融合（streetCanyon_CFDHAM_veg）",
            "展示 HAM 直接融合进 BF Room 属性：将街谷建筑 BF Room 接入 BF HAM Set.objs_ 赋予多孔墙体与室内温度，\n"
            "并与 BF UMCF Vegetation（树冠 Box + Tree LAD）协同汇总至 BF UMCF Properties，自动划分 vegetation 辐射域并执行 calcLAI。",
            True, False, True,
        ),
    }
    heading, summary, has_ham, has_grass, has_veg = titles[variant]
    use_room_apply = has_veg  # Tutorial 04 showcases embedding HAMSet directly onto BF Room properties
    b = CanvasBuilder(heading, summary)

    # Stage 1: Native Street Canyon Geometry (BF Room), Standard BF Model & UMCF Weather
    b.begin_stage(
        "1 :: 原生街谷建筑（BF Room）、BF Model 与气象（BF UMCF Weather）",
        "调节 Roof (m) 滑块可联动更新两栋建筑高度与耦合墙面高度；\n"
        + (
            "建筑经 BF Room 创建后直接通过 BF HAM Set.objs_ 将多孔墙体与室内温度融合进 Room 属性，再组装为 BF Model。"
            if use_room_apply
            else "建筑经 BF Room + BF BlockMesh Settings 组装为标准 BF Model，并配 BF UMCF Weather 逐时气象强迫。"
        ),
        color_key="geo",
    )
    roof_sl = b.slider("Roof (m)", 10.0, 6.0, 20.0, 1, 80, 250)
    bldg_w = b.domain_box(50, 60, 100, 150, 0, 10, 440, 120, nick="Building West", preview=True, z1_src=roof_sl)
    bldg_e = b.domain_box(70, 80, 100, 150, 0, 10, 440, 310, nick="Building East", preview=True, z1_src=roof_sl)

    r_bw = b.comp("BF Room", 740, 120, nick="bldg_west")
    b.wire(bldg_w, r_bw, "_geo")
    b.attach_inputs(r_bw, [("_name_", b.panel("bldg_west", 600, 145))])

    r_be = b.comp("BF Room", 740, 310, nick="bldg_east")
    b.wire(bldg_e, r_be, "_geo")
    b.attach_inputs(r_be, [("_name_", b.panel("bldg_east", 600, 335))])

    rooms_m = b.merge_comp(940, 210, 2, nick="Canyon Rooms")
    b.wire(r_bw, rooms_m, 0, "room")
    b.wire(r_be, rooms_m, 1, "room")

    ham_set_comp = None
    rooms_src_comp, rooms_src_port = rooms_m, "R"
    if use_room_apply:
        ham_set_comp = b.comp("BF HAM Set", 1180, 210, nick="Room HAM Set")
        b.wire(rooms_m, ham_set_comp, "objs_", "R")
        b.attach_inputs(ham_set_comp, [
            ("_preset_", b.panel("StreetCanyon", 1010, 155)),
            ("indoor_temp_", b.slider("Indoor T (C)", 20.0, 16.0, 28.0, 1, 920, 275)),
        ])
        rooms_src_comp, rooms_src_port = ham_set_comp, "objs"

    p_min = b.point_3d("0", "0", "0", 660, 520, nick="Domain Min")
    p_max = b.point_3d("230", "250", "60", 660, 650, nick="Domain Max")
    bm = b.comp("BF BlockMesh Settings", 980, 560, nick="Air Domain Mesh")
    b.wire(p_min, bm, "_min_pt")
    b.wire(p_max, bm, "_max_pt")
    b.attach_inputs(bm, [("_cell_size_", b.panel("5.0", 840, 610))])

    mdl_x = 1480 if use_room_apply else 1280
    mdl = b.comp("BF Model", mdl_x, 260)
    b.wire(rooms_src_comp, mdl, "rooms_", rooms_src_port)
    b.flatten(mdl, "rooms_")
    b.wire(bm, mdl, "mesh_settings_", "block_mesh")
    b.attach_inputs(mdl, [
        ("_study_type_", b.panel("umcf", mdl_x - 180, 320)),
        ("_name_", b.panel(variant, mdl_x - 220, 360)),
    ])

    umcf_wx = b.comp("BF UMCF Weather", mdl_x, 600)
    b.attach_inputs(umcf_wx, [
        ("_wind_speed_", b.slider("Wind (m/s)", 5.0, 1.0, 12.0, 1, mdl_x - 300, 560)),
        ("_wind_dir_", b.slider("Wind Dir (deg)", 270, 0, 360, 0, mdl_x - 300, 610)),
        ("temp_offset_", b.slider("Temp Offset (K)", 0.0, -5.0, 5.0, 1, mdl_x - 300, 660)),
    ])
    b.end_stage()

    # Stage 2: Cooperative HAMSet + UMCF Grass / Tree Canopy Features (zero duplicate geometry!)
    feat_comps = []
    if has_ham or has_grass or has_veg:
        stage_title = "2 :: HAM 构造集"
        if has_grass:
            stage_title += " + UMCF 草地特征协同"
        elif has_veg:
            stage_title = "2 :: UMCF 树冠植被协同（Room HAM 已在阶段 1 融合）"
        b.begin_stage(
            stage_title,
            (
                "建筑多孔墙体与室内温度已直接融合在 BF Room.properties.umcf 中；\n"
                "此处仅需配置树冠植被（BF UMCF Vegetation），与阶段 1 的 HAM Set 路面构造协同送入 BF UMCF Properties。"
                if use_room_apply
                else "BF HAM Set 一键提供建筑墙体与路面多孔热湿构造（免画薄壳固体盒与重复连线）；\n"
                + (
                    "草地蒸散由 BF UMCF Surface Props（land_cover=grass）协同定义并自动耦合至多孔土壤路面。"
                    if has_grass
                    else "可选覆盖 wall_mats_ / ground_mats_、反照率或室内温度，自动推导街谷 street / leeward / windward 固体区。"
                )
            ),
            color_key="mesh",
        )
        if not use_room_apply:
            preset_name = "GrassCanyon" if has_grass else "StreetCanyon"
            ham_set_comp = b.comp("BF HAM Set", 620, 180, nick=preset_name)
            b.attach_inputs(ham_set_comp, [
                ("_preset_", b.panel(preset_name, 420, 130)),
                ("wall_albedo_", b.panel("0.4", 440, 175)),
                ("ground_albedo_", b.panel("0.15" if has_grass else "0.4", 440, 210)),
                ("indoor_temp_", b.slider("Indoor T (C)", 20.0, 16.0, 28.0, 1, 340, 255)),
            ])

        if has_grass:
            grass_sp = b.comp("BF UMCF Surface Props", 620, 480, nick="Street Grass")
            b.attach_inputs(grass_sp, [
                ("_patches", b.panel("street", 440, 420)),
                ("_land_cover_", b.panel("grass", 440, 455)),
                ("_name_", b.panel("street_grass", 420, 490)),
                ("_lai_", b.slider("Grass LAI", 2.0, 0.5, 5.0, 1, 310, 535)),
            ])
            feat_comps.append((grass_sp, "feature"))

        if has_veg:
            canopy_box = b.domain_box(64, 66, 120, 130, 4, 8, 260, 200, nick="Tree Canopy", preview=True)
            veg_comp = b.comp("BF UMCF Vegetation", 780, 200, nick="Street Trees")
            b.wire(canopy_box, veg_comp, "canopy_geo_", faint=True)
            b.attach_inputs(veg_comp, [
                ("_name_", b.panel("trees", 610, 140)),
                ("_lad_", b.slider("Tree LAD (m2/m3)", 1.0, 0.2, 3.0, 1, 480, 185)),
                ("_kc_", b.panel("0.5", 610, 235)),
            ])
            feat_comps.append((veg_comp, "feature"))
        b.end_stage()

    # Stage 3: Unified UMCF Properties Assembly + BF Run UMCF Execution
    b.begin_stage(
        "3 :: UMCF-HAM 总装与求解（BF UMCF Properties → BF Run UMCF）",
        "BF UMCF Properties 统一汇总 BF Model、气象、ham_set_ 与 UMCF 草地/植被特征并自动路由至 bfUrbanHAM；\n"
        "将 Write Case 与 Run UMCF 均设为 True（或 run_=2 静默后台）启动 OF13 求解。",
        color_key="solve",
    )
    umcf_props = b.comp("BF UMCF Properties", 440, 240)
    b.wire(mdl, umcf_props, "_model", "model", faint=True)
    b.wire(umcf_wx, umcf_props, "weather_", "weather", faint=True)
    if ham_set_comp is not None:
        b.wire(ham_set_comp, umcf_props, "ham_set_", "ham_set", faint=True)
    if feat_comps:
        if len(feat_comps) == 1:
            fc, fp = feat_comps[0]
            b.wire(fc, umcf_props, "features_", fp, faint=True)
        else:
            fm = b.merge_comp(120, 360, len(feat_comps), nick="UMCF Features")
            for idx, (fc, fp) in enumerate(feat_comps):
                b.wire(fc, fm, idx, fp, faint=True)
            b.wire(fm, umcf_props, "features_", "R")

    b.attach_inputs(umcf_props, [
        ("_end_time_", b.slider("Air Iterations", 1000, 10, 2000, 0, 160, 260)),
        ("_solver_", b.panel("bfUrbanHAM", 220, 305)),
        ("_hours_", b.slider("Hours (1-24)", 1, 1, 24, 0, 160, 345)),
        ("_max_step_", b.slider("Solid Step (s)", 30, 5, 120, 0, 160, 390)),
        ("fine_grid_", b.toggle("Fine Grid", False, 240, 435)),
    ])
    _attach_ham_air(b, umcf_props, has_ham)

    runner = b.comp("BF Run UMCF", 940, 240)
    b.wire(umcf_props, runner, "_model", "model")
    b.attach_inputs(runner, [
        ("_write", b.toggle("Write Case", False, 740, 280)),
        ("run_", b.toggle("Run UMCF", False, 740, 330)),
    ])
    b.attach_report(runner, nick="Solver Report", width=260, height=130)
    b.end_stage()

    _add_umcf_postprocess(b, runner, is_district=False)
    return b.save(EXAMPLES / "umcf_tutorials" / "{}.gh".format(variant))


def build_umcf_district(variant):
    """Build UMCF official tutorial replicas 05..06 using BF HAM Set (+ explicit BF HAM Region override in 06)."""
    has_veg = variant.endswith("_veg")
    heading = (
        "UMCF 官方教程复刻 06 · 建筑群 HAM Set + 局部显式覆盖与树群植被协同（windAroundBuildings_CFDHAM_veg）"
        if has_veg
        else "UMCF 官方教程复刻 05 · 建筑群风环境与双层 HAM Set 耦合（windAroundBuildings_CFDHAM）"
    )
    summary = (
        "原生建筑群与地面 Mesh 经 BF Face + BF SnappyHexMesh Settings 组建标准 BF Model，"
        + (
            "以 BF HAM Set 驱动建筑双层墙体（零重复几何），并演示用 BF HAM Region 显式覆写地面双层构造，协同 BF UMCF Vegetation 树群与气象求解。"
            if has_veg
            else "通过 BF HAM Set（UrbanDistrict 预设 + 自定义双层墙体 BF HAM Material）零重复几何连线自动推导建筑与地面双层挤出固体，协同气象求解。"
        )
    )
    b = CanvasBuilder(heading, summary)

    bldg_mesh = load_binary_stl_as_rhino_mesh(UMCF_STLS / "buildings_refined.stl")
    ground_mesh = load_binary_stl_as_rhino_mesh(UMCF_STLS / "ground_refined.stl")
    tree_mesh = load_binary_stl_as_rhino_mesh(UMCF_STLS / "trees.stl") if has_veg else None

    # Stage 1: Native Meshes, Standard BF Model (SnappyHexMesh) & UMCF Weather
    b.begin_stage(
        "1 :: 建筑群原生几何、BF Model 与气象（BF Face / SnappyHexMesh / Model / UMCF Weather）",
        "建筑群与地面为原生 Rhino Mesh，经 BF Face + BF BlockMesh/SnappyHexMesh Settings 组建标准 BF Model；\n"
        "配 BF UMCF Weather 逐时气象，全流程使用统一 Butterfly 模型对象。",
        color_key="geo",
    )
    pm_bldg = b.mesh_param("Buildings Mesh", bldg_mesh, 160, 120, preview=True)
    pm_gnd = b.mesh_param("Ground Mesh", ground_mesh, 160, 320, preview=True)

    f_bldg = b.comp("BF Face", 520, 120, nick="buildings")
    b.wire(pm_bldg, f_bldg, "_geo")
    b.attach_inputs(f_bldg, [
        ("_name_", b.panel("buildings", 360, 95)),
        ("_type_", b.panel("Building", 360, 130)),
        ("_refine_min_", b.slider("Refinement", 2, 1, 3, 0, 260, 165)),
        ("_as_mesh_", b.toggle("Keep Mesh", True, 350, 205)),
    ])

    f_gnd = b.comp("BF Face", 520, 320, nick="ground")
    b.wire(pm_gnd, f_gnd, "_geo")
    b.attach_inputs(f_gnd, [
        ("_name_", b.panel("ground", 360, 305)),
        ("_type_", b.panel("Ground", 360, 340)),
        ("_as_mesh_", b.toggle("Keep Ground Mesh", True, 340, 375)),
    ])

    faces_m = b.merge_comp(760, 220, 2, nick="District Faces")
    b.wire(f_bldg, faces_m, 0, "faces")
    b.wire(f_gnd, faces_m, 1, "faces")

    p_min = b.point_3d("-115", "-120", "0", 260, 520, nick="Domain Min")
    p_max = b.point_3d("365", "300", "150", 260, 650, nick="Domain Max")
    bm = b.comp("BF BlockMesh Settings", 560, 560, nick="Background Mesh")
    b.wire(p_min, bm, "_min_pt")
    b.wire(p_max, bm, "_max_pt")
    b.attach_inputs(bm, [
        ("_cell_size_", b.slider("Cell Size (m)", 15.0, 8.0, 25.0, 1, 320, 590)),
    ])

    loc_pt = b.point_3d("1", "1", "1", 560, 740, nick="LocationInMesh")
    snappy = b.comp("BF SnappyHexMesh Settings", 880, 560)
    b.wire(bm, snappy, "block_mesh_", "block_mesh")
    b.wire(loc_pt, snappy, "loc_in_mesh_")

    mdl = b.comp("BF Model", 1220, 280)
    b.wire(faces_m, mdl, "faces_", "R")
    b.flatten(mdl, "faces_")
    b.wire(snappy, mdl, "mesh_settings_", "mesh_settings")
    b.attach_inputs(mdl, [
        ("_study_type_", b.panel("umcf", 1040, 330)),
        ("_name_", b.panel(variant, 980, 370)),
    ])

    umcf_wx = b.comp("BF UMCF Weather", 1220, 620)
    b.attach_inputs(umcf_wx, [
        ("_wind_speed_", b.slider("Wind (m/s)", 5.0, 1.0, 12.0, 1, 940, 580)),
        ("_wind_dir_", b.slider("Wind Dir (deg)", 270, 0, 360, 0, 940, 630)),
        ("temp_offset_", b.slider("Temp Offset (K)", 0.0, -5.0, 5.0, 1, 940, 680)),
    ])
    b.end_stage()

    # Stage 2: HAM Set (zero duplicate geometry) + optional explicit HAM Region override & Tree Canopy
    ham_set_comp = None
    explicit_ham_reg = None
    veg_comp = None
    if not has_veg:
        b.begin_stage(
            "2 :: 建筑与地面双层 HAM 构造集（BF HAM Material + BF HAM Set，零重复几何）",
            "BF HAM Set（UrbanDistrict 预设）自动从 BF Model 建筑与地面补丁推导双层挤出网格，无需再次连线几何；\n"
            "此处顺带演示如何用 BF HAM Material 自定义覆写建筑外墙双层构造（0.10 m 砖 + 0.08 m 保温）。",
            color_key="mesh",
        )
        mb1 = b.comp("BF HAM Material", 340, 120, nick="Bldg Layer1 (Brick)")
        b.attach_inputs(mb1, [
            ("_name", b.panel("buildings_layer1", 120, 80)),
            ("_model_", b.panel("Hamstad5Brick", 120, 110)),
            ("_thickness_", b.panel("0.10", 160, 140)),
            ("n_layers_", b.panel("10", 160, 170)),
        ])
        mb2 = b.comp("BF HAM Material", 340, 320, nick="Bldg Layer2 (Insul)")
        b.attach_inputs(mb2, [
            ("_name", b.panel("buildings_layer2", 120, 270)),
            ("_model_", b.panel("Hamstad5Insulation", 100, 300)),
            ("_thickness_", b.panel("0.08", 160, 330)),
            ("n_layers_", b.panel("4", 160, 360)),
            ("exp_ratio_", b.panel("1.0", 160, 390)),
        ])
        bm_merge = b.merge_comp(560, 220, 2, nick="Wall Layers")
        b.wire(mb1, bm_merge, 0, "material")
        b.wire(mb2, bm_merge, 1, "material")

        ham_set_comp = b.comp("BF HAM Set", 900, 220, nick="District HAM Set")
        b.wire(bm_merge, ham_set_comp, "wall_mats_", "R")
        b.attach_inputs(ham_set_comp, [
            ("_preset_", b.panel("UrbanDistrict", 700, 160)),
            ("indoor_temp_", b.slider("Indoor T (C)", 22.0, 16.0, 28.0, 1, 630, 275)),
        ])
        b.end_stage()
    else:
        b.begin_stage(
            "2 :: HAM Set + 局部显式 HAM Region 覆写 + UMCF 树群植被协同",
            "建筑群直接复用 BF HAM Set（UrbanDistrict 预设，零重复几何）；\n"
            "同时演示使用 BF HAM Region 直接引用地面 BF Face 显式覆写双层地基，并协同 BF UMCF Vegetation 树群。",
            color_key="mesh",
        )
        # Lane 1: District default HAMSet (buildings automatically derived from BF Model)
        ham_set_comp = b.comp("BF HAM Set", 860, 140, nick="District HAM Set")
        b.attach_inputs(ham_set_comp, [
            ("_preset_", b.panel("UrbanDistrict", 660, 100)),
            ("indoor_temp_", b.slider("Indoor T (C)", 22.0, 16.0, 28.0, 1, 590, 165)),
        ])

        # Lane 2: Advanced explicit ground override via BF HAM Region wired directly from BF Face
        mg1 = b.comp("BF HAM Material", 340, 420, nick="Gnd Layer1 (Conc)")
        b.attach_inputs(mg1, [
            ("_name", b.panel("ground_layer1", 120, 380)),
            ("_model_", b.panel("HamstadConcrete", 120, 410)),
            ("_thickness_", b.panel("0.10", 160, 440)),
            ("n_layers_", b.panel("6", 160, 470)),
        ])
        mg2 = b.comp("BF HAM Material", 340, 620, nick="Gnd Layer2 (Soil)")
        b.attach_inputs(mg2, [
            ("_name", b.panel("ground_layer2", 120, 580)),
            ("_model_", b.panel("Soil", 160, 610)),
            ("_thickness_", b.panel("1.90", 160, 640)),
            ("n_layers_", b.panel("14", 160, 670)),
        ])
        gm_merge = b.merge_comp(560, 520, 2, nick="Gnd Layers")
        b.wire(mg1, gm_merge, 0, "material")
        b.wire(mg2, gm_merge, 1, "material")
        explicit_ham_reg = b.comp("BF HAM Region", 860, 520, nick="ground override")
        b.wire(f_gnd, explicit_ham_reg, "_geo", "faces", faint=True)
        b.wire(gm_merge, explicit_ham_reg, "_materials", "R")
        b.attach_inputs(explicit_ham_reg, [("_name", b.panel("ground", 700, 480))])

        # Lane 3: Cooperative UMCF Tree Canopy
        pm_trees = b.mesh_param("Trees Mesh", tree_mesh, 340, 860, preview=True)
        veg_comp = b.comp("BF UMCF Vegetation", 860, 860, nick="District Trees")
        b.wire(pm_trees, veg_comp, "canopy_geo_")
        b.attach_inputs(veg_comp, [
            ("_name_", b.panel("trees", 680, 800)),
            ("_lad_", b.slider("Tree LAD (m2/m3)", 1.0, 0.2, 3.0, 1, 560, 845)),
            ("_kc_", b.panel("0.5", 680, 895)),
        ])
        b.end_stage()

    # Stage 3: Unified UMCF Properties Assembly + BF Run UMCF Execution
    b.begin_stage(
        "3 :: UMCF-HAM 总装与求解（BF UMCF Properties → BF Run UMCF）",
        "自动执行 blockMesh → surfaceFeatures → snappyHexMesh → 双层 extrudeMesh → 辐射预计算 → bfUrbanHAM。",
        color_key="solve",
    )
    umcf_props = b.comp("BF UMCF Properties", 460, 240)
    b.wire(mdl, umcf_props, "_model", "model", faint=True)
    b.wire(umcf_wx, umcf_props, "weather_", "weather", faint=True)
    if ham_set_comp is not None:
        b.wire(ham_set_comp, umcf_props, "ham_set_", "ham_set", faint=True)
    if explicit_ham_reg is not None:
        b.wire(explicit_ham_reg, umcf_props, "ham_regions_", "ham_region", faint=True)
    if veg_comp is not None:
        b.wire(veg_comp, umcf_props, "features_", "feature", faint=True)
    b.attach_inputs(umcf_props, [
        ("_end_time_", b.slider("Air Iterations", 2000, 5, 4000, 0, 160, 260)),
        ("_solver_", b.panel("bfUrbanHAM", 220, 305)),
        ("_hours_", b.slider("Hours (1-24)", 1, 1, 24, 0, 160, 345)),
        ("_max_step_", b.slider("Solid Step (s)", 100, 10, 300, 0, 160, 390)),
        ("fine_grid_", b.toggle("Fine Grid", False, 240, 435)),
    ])
    _attach_ham_air(b, umcf_props, True, district=True)

    runner = b.comp("BF Run UMCF", 960, 240)
    b.wire(umcf_props, runner, "_model", "model")
    b.attach_inputs(runner, [
        ("_write", b.toggle("Write Case", False, 760, 280)),
        ("run_", b.toggle("Run UMCF", False, 760, 330)),
    ])
    b.attach_report(runner, nick="Solver Report", width=260, height=130)
    b.end_stage()

    _add_umcf_postprocess(b, runner, is_district=True)
    return b.save(EXAMPLES / "umcf_tutorials" / "{}.gh".format(variant))


# ---------------------------------------------------------------------------
# 2. CFD Benchmarks (01..05)
# ---------------------------------------------------------------------------

def _make_ogrid_rhino_geometry(shape):
    """Build exact 15-block O-grid Rhino Mesh (double-precision) and boundary/grading Curves."""
    from channel import channel as _channel_geom, resolution as _channel_res

    pts, faces, sides, guides = _channel_geom(2.2, 0.41, 0.2, 0.2, 0.1, shape)
    mesh = rg.Mesh()
    mesh.Vertices.UseDoublePrecisionVertices = True
    for x, y, z in pts:
        mesh.Vertices.Add(float(x), float(y), float(z))
    for a, b, c, d in faces:
        mesh.Faces.AddFace(a, b, c, d)
    mesh.Normals.ComputeNormals()

    def _to_curves(edges):
        out = []
        for edge in edges:
            p0 = rg.Point3d(*edge[0])
            p1 = rg.Point3d(*edge[1])
            if len(edge) == 3:
                pm = rg.Point3d(*edge[2])
                out.append(rg.ArcCurve(rg.Arc(p0, pm, p1)))
            else:
                out.append(rg.LineCurve(p0, p1))
        return out

    edge_size, rules = _channel_res(0.1, (28, 18, 168))
    return (
        mesh,
        {k: _to_curves(v) for k, v in sides.items()},
        {k: _to_curves(v) for k, v in guides.items()},
        edge_size,
        rules,
    )


def build_benchmark_obstacle(variant):
    """Build pure-native 2D O-grid benchmarks 01_cylinder_steady, 02_cylinder_shedding, 03_square_post."""
    specs = {
        "01_cylinder_steady": (
            "CFD 基准验证 01 · 圆柱稳态层流绕流（Re = 20，2D O-Grid）",
            "全原生 GH 15 块 O-grid 四边形网格 + 圆弧边，经 BF Extruded Mesh 生成 14,000 单元二维贴体结构化网格（自动 empty 前后盖板），\n"
            "配合精确抛物线入口与 BF Force Coefficients 验证 Schäfer & Turek 2D-1 稳态升阻力基准。",
            "circle", 0.2, None, 2500, 250, 2, "U\np\nomegaZ", 1, 1, None,
        ),
        "02_cylinder_shedding": (
            "CFD 基准验证 02 · 圆柱瞬态卡门涡街（Re = 100，2D O-Grid）",
            "全原生 GH 15 块 O-grid 二维贴体网格（自动 empty 前后盖板、14,000 单元）+ 精确抛物线入口，\n"
            "以 dt=0.002 s 计算至 10 s 并保留末段 16 帧（约 2 个完整脱涡周期），默认显示截断色标 omegaZ（[-20, 20]）清晰呈现交替卡门涡街。",
            "circle", 1.0, 0.002, 10.0, 0.04, 16, "omegaZ\nU\np", 15, 15, ("-20", "20"),
        ),
        "03_square_post": (
            "CFD 基准验证 03 · 方柱稳态层流绕流（Re = 20，2D O-Grid）",
            "复用完全相同的 15 块二维 O-grid + BF Extruded Mesh 工作流，仅将圆柱弧替换为 0.1×0.1 m 方柱边界，\n"
            "对比钝体流动分离与稳态升阻力特性。",
            "square", 0.2, None, 2500, 250, 2, "U\np\nomegaZ", 1, 1, None,
        ),
    }
    (
        heading, summary, shape, u_mean, dt, end_t, interval, keep_n,
        fields_txt, frame_max, frame_def, leg_bounds,
    ) = specs[variant]
    b = CanvasBuilder(heading, summary)

    quad_mesh, side_crvs, guide_crvs, edge_size, rules = _make_ogrid_rhino_geometry(shape)
    body_label = "Cylinder Arcs" if shape == "circle" else "Square Edges"

    # Stage 1: Native 2D O-Grid Geometry & Edge Boundaries
    b.begin_stage(
        "1 :: 原生二维 O-Grid 几何与边边界条件",
        "15 块 O-grid 四边形与边界曲线均为原生 Grasshopper 几何（零 Python / 零 JSON）；\n"
        "入口采用精确二次多项式抛物线剖面（c0=0, c1=6/H, c2=-6/H²），前后盖板由 BF Extruded Mesh 自动设为 empty。",
        color_key="geo",
    )
    pm_quads = b.mesh_param("O-Grid Quads", quad_mesh, 180, 100, preview=True)
    pc_walls = b.curve_param("Wall Edges", side_crvs["walls"], 180, 210, preview=False)
    pc_out = b.curve_param("Outlet Edges", side_crvs["outlet"], 180, 310, preview=False)
    pc_in = b.curve_param("Inlet Edges", side_crvs["inlet"], 180, 440, preview=False)
    pc_body = b.curve_param(body_label, side_crvs["body"], 180, 620, preview=True)

    bc_wall = b.comp("BF Wall", 520, 210)
    bc_out = b.comp("BF Outlet", 520, 310)

    vec_in = b.comp("Unit X", 440, 440, nick="U_in")
    b.attach_inputs(vec_in, [("F", b.panel(str(u_mean), 320, 440))], gap_x=38.0)
    bc_in0 = b.comp("BF Inlet", 620, 440)
    b.wire(vec_in, bc_in0, "_velocity", "V")

    vec_y = b.comp("Unit Y", 640, 530, nick="Y Axis")
    bc_prof = b.comp("BF Velocity Profile", 920, 440)
    b.wire(bc_in0, bc_prof, "_inlet", "bc")
    b.wire(vec_y, bc_prof, "_axis", "V")
    b.attach_inputs(bc_prof, [
        ("_factors", b.panel("0\n14.6341463415\n-35.6930398572", 740, 470, nick="Parabola Poly", width=128, height=68)),
    ])

    eb_walls = b.comp("BF Edge Boundary", 1220, 180, nick="walls")
    b.wire(pc_walls, eb_walls, "_edges")
    b.wire(bc_wall, eb_walls, "_bc", "bc")
    b.attach_inputs(eb_walls, [("_name", b.panel("walls", 1080, 200))])

    eb_out = b.comp("BF Edge Boundary", 1220, 310, nick="outlet")
    b.wire(pc_out, eb_out, "_edges")
    b.wire(bc_out, eb_out, "_bc", "bc")
    b.attach_inputs(eb_out, [("_name", b.panel("outlet", 1080, 330))])

    eb_in = b.comp("BF Edge Boundary", 1220, 440, nick="inlet")
    b.wire(pc_in, eb_in, "_edges")
    b.wire(bc_prof, eb_in, "_bc", "bc")
    b.attach_inputs(eb_in, [("_name", b.panel("inlet", 1080, 460))])

    eb_body = b.comp("BF Edge Boundary", 1220, 620, nick="body")
    b.wire(pc_body, eb_body, "_edges")
    b.wire(bc_wall, eb_body, "_bc", "bc", faint=True)
    b.attach_inputs(eb_body, [("_name", b.panel("body", 1080, 640))])

    eb_all = b.merge_comp(1520, 360, 4, nick="Boundaries")
    b.wire(eb_walls, eb_all, 0, "boundary")
    b.wire(eb_out, eb_all, 1, "boundary")
    b.wire(eb_in, eb_all, 2, "boundary")
    b.wire(eb_body, eb_all, 3, "boundary")
    b.end_stage()

    # Stage 2: 2D Structured O-Grid Extruded Mesh & Model
    b.begin_stage(
        "2 :: 二维结构化 O-Grid 网格与 BF Model",
        "BF Edge Grading 分别控制周向(28)、径向(18, 增长比 5.0)与尾流(168, 增长比 2.6)分段；\n"
        "BF Extruded Mesh 自动生成 15 块 14,000 单元单层二维 blockMesh（前后盖板为 empty）。",
        color_key="mesh",
    )
    pc_around = b.curve_param("Around Strip", guide_crvs["around"], 120, 120, preview=False)
    pc_radial = b.curve_param("Radial Strip", guide_crvs["radial"], 120, 280, preview=False)
    pc_wake = b.curve_param("Wake Strip", guide_crvs["wake"], 120, 440, preview=False)

    eg_around = b.comp("BF Edge Grading", 440, 120, nick="Around Grade")
    b.wire(pc_around, eg_around, "_edges")
    b.attach_inputs(eg_around, [
        ("_count", b.slider("Around Cells", rules["around"][0], 12, 48, 0, 200, 110)),
        ("ratio_", b.panel(str(rules["around"][1]), 320, 155)),
    ])

    eg_radial = b.comp("BF Edge Grading", 440, 280, nick="Radial Grade")
    b.wire(pc_radial, eg_radial, "_edges")
    b.attach_inputs(eg_radial, [
        ("_count", b.slider("Radial Cells", rules["radial"][0], 8, 36, 0, 200, 270)),
        ("ratio_", b.panel(str(rules["radial"][1]), 320, 315)),
    ])

    eg_wake = b.comp("BF Edge Grading", 440, 440, nick="Wake Grade")
    b.wire(pc_wake, eg_wake, "_edges")
    b.attach_inputs(eg_wake, [
        ("_count", b.slider("Wake Cells", rules["wake"][0], 60, 240, 0, 200, 430)),
        ("ratio_", b.panel(str(rules["wake"][1]), 320, 475)),
    ])

    eg_all = b.merge_comp(700, 280, 3, nick="Gradings")
    b.wire(eg_around, eg_all, 0, "grading")
    b.wire(eg_radial, eg_all, 1, "grading")
    b.wire(eg_wake, eg_all, 2, "grading")

    em = b.comp("BF Extruded Mesh", 1020, 240)
    b.wire(pm_quads, em, "_quads", faint=True)
    b.wire(eb_all, em, "_boundaries", "R", faint=True)
    b.wire(eg_all, em, "grading_", "R")
    b.attach_inputs(em, [
        ("_cell_size", b.panel("{:.6f}".format(edge_size), 840, 240)),
        ("_depth", b.panel("0.01", 860, 280)),
    ])

    mdl = b.comp("BF Model", 1380, 240)
    b.wire(em, mdl, "faces_", "faces")
    b.wire(em, mdl, "mesh_settings_", "mesh_settings")
    b.attach_inputs(mdl, [
        ("_study_type_", b.panel("indoor", 1220, 270)),
        ("_name_", b.panel(variant, 1180, 310)),
    ])
    b.end_stage()

    # Stage 3: Force Coefficients + Incompressible Recipe
    b.begin_stage(
        "3 :: 气动力积分与不可压缩求解（BF Incompressible Recipe）",
        "BF Force Coefficients 直接关联 body 边界积分 Cd/Cl（Aref = D × depth = 0.001 m²）；\n"
        "求解完成后经 BF Read Forces 读取升阻力时程与 Strouhal 脱涡频率。",
        color_key="solve",
    )
    center_pt = b.point_3d("0.2", "0.2", "0.005", 160, 260, nick="Moment Center")
    fc = b.comp("BF Force Coefficients", 420, 140)
    b.wire(eb_body, fc, "_patches", "boundary", faint=True)
    b.wire(vec_in, fc, "_velocity", "V", faint=True)
    b.wire(center_pt, fc, "center_")
    b.attach_inputs(fc, [
        ("_length", b.panel("0.1", 260, 130)),
        ("_area", b.panel("0.001", 260, 165)),
    ])

    rec = b.comp("BF Incompressible Recipe", 820, 240)
    b.wire(mdl, rec, "model_", "model", faint=True)
    b.wire(fc, rec, "forces_", "forces")
    rec_inputs = [
        ("_nu_", b.panel("0.001", 640, 150)),
        ("_end_time_", b.panel(str(end_t), 640, 185)),
    ]
    if dt is not None:
        rec_inputs.append(("time_step_", b.panel(str(dt), 640, 220)))
    if interval is not None:
        rec_inputs.append(("interval_", b.panel(str(interval), 640, 255)))
    if keep_n is not None:
        rec_inputs.append(("keep_", b.panel(str(keep_n), 640, 290)))
    rec_inputs.extend([
        ("_write_", b.toggle("Write Only", False, 640, 335)),
        ("run_", b.toggle("Run CFD", False, 640, 375)),
    ])
    b.attach_inputs(rec, rec_inputs)
    b.attach_report(rec, nick="Solver Report", width=250, height=110)

    rf = b.comp("BF Read Forces", 1180, 420)
    b.wire(rec, rf, "_source", "case_dir")
    b.attach_report(rf, nick="Forces Report", width=240, height=100)
    b.end_stage()

    _add_cfd_postprocess(
        b, rec, "case_dir",
        ("0", "0", "0.005", "2.2", "0.41", "220", "41", "XY Plane"),
        fields_txt, use_series=True,
        frame_max=frame_max, frame_default=frame_def, legend_bounds=leg_bounds,
    )
    return b.save(EXAMPLES / "benchmarks" / "{}.gh".format(variant))


def build_benchmark_channel(variant):
    """Build pure-native GH benchmarks 04_plane_poiseuille and 05_constricted_duct."""
    is_duct = variant == "05_constricted_duct"
    heading = (
        "CFD 基准验证 05 · 弧壁收缩扩张通道（Constricted Duct）"
        if is_duct
        else "CFD 基准验证 04 · 二维平行板泊肃叶流（Plane Poiseuille）"
    )
    summary = (
        "全原生 Grasshopper 曲线（Line + Arc 3Pt + Edge Surface）构建弧壁收缩通道，\n"
        "经 BF Edge Boundary + BF Edge Grading + BF Extruded Mesh 生成单层结构化网格并由 BF Incompressible Recipe 求解。"
        if is_duct
        else "全原生 Grasshopper Rectangle → Boundary Surfaces → Deconstruct Brep 构建二维平行板通道，\n"
        "经 BF Velocity Profile（抛物线速度剖面）+ BF Extruded Mesh + BF Incompressible Recipe 验证解析解。"
    )
    b = CanvasBuilder(heading, summary)

    b.begin_stage(
        "1 :: 原生 Grasshopper 通道几何与边边界定义",
        "调节尺寸滑块可实时更新通道几何与网格边；所有边界条件通过原生向量与 BF Edge Boundary 指定。",
        color_key="geo",
    )
    if not is_duct:
        rect = b.comp("Rectangle", 320, 180, nick="Channel Rect", preview=True)
        b.attach_inputs(rect, [
            ("X", b.slider("Length (m)", 4.0, 2.0, 8.0, 1, 80, 150)),
            ("Y", b.slider("Height (m)", 0.4, 0.2, 1.0, 2, 80, 200)),
        ])
        srf = b.comp("Boundary Surfaces", 520, 180, nick="Channel Quad")
        b.wire(rect, srf, "E", "R")
        dec = b.comp("Deconstruct Brep", 720, 180, preview=False)
        b.wire(srf, dec, "B", "S")

        e_bot = b.comp("List Item", 960, 80, nick="Bottom")
        b.wire(dec, e_bot, "L", "E")
        b.attach_inputs(e_bot, [("i", b.panel("0", 850, 95))], gap_x=36.0)

        e_out = b.comp("List Item", 960, 180, nick="Outlet")
        b.wire(dec, e_out, "L", "E")
        b.attach_inputs(e_out, [("i", b.panel("1", 850, 195))], gap_x=36.0)

        e_top = b.comp("List Item", 960, 280, nick="Top")
        b.wire(dec, e_top, "L", "E")
        b.attach_inputs(e_top, [("i", b.panel("2", 850, 295))], gap_x=36.0)

        e_in = b.comp("List Item", 960, 380, nick="Inlet")
        b.wire(dec, e_in, "L", "E")
        b.attach_inputs(e_in, [("i", b.panel("3", 850, 395))], gap_x=36.0)

        walls_m = b.merge_comp(1180, 120, 2, nick="Wall Edges")
        b.wire(e_bot, walls_m, 0, "i")
        b.wire(e_top, walls_m, 1, "i")
        quad_src, stream_edge, span_edge = srf, e_bot, e_in
        probe_spec = ("0", "0", "0.005", "4.0", "0.4", "80", "20", "XY Plane")
        nu_val, u_mean, end_t = "0.001", "0.2", 800
    else:
        half = b.comp("Division", 340, 200, nick="Pinch/2")
        b.attach_inputs(half, [
            ("A", b.slider("Pinch (m)", 0.30, 0.05, 0.45, 2, 80, 180)),
            ("B", b.panel("2", 220, 220)),
        ])
        top_mid_z = b.comp("Subtraction", 540, 260, nick="1-Pinch/2")
        b.attach_inputs(top_mid_z, [("A", b.panel("1.0", 420, 240))], gap_x=40.0)
        b.wire(half, top_mid_z, "B", "R")

        p00 = b.panel("0,0,0", 520, 80, nick="P00")
        p10 = b.comp("Construct Point", 760, 150, nick="P10", preview=False)
        b.attach_inputs(p10, [("X", b.panel("1.5", 640, 120)), ("Y", b.panel("0", 640, 150))], gap_x=38.0)
        b.wire(half, p10, "Z", "R")
        p20 = b.panel("3.0,0,0", 520, 200, nick="P20")

        p01 = b.panel("0,0,1.0", 520, 360, nick="P01")
        p11 = b.comp("Construct Point", 760, 420, nick="P11", preview=False)
        b.attach_inputs(p11, [("X", b.panel("1.5", 640, 390)), ("Y", b.panel("0", 640, 420))], gap_x=38.0)
        b.wire(top_mid_z, p11, "Z", "R")
        p21 = b.panel("3.0,0,1.0", 520, 490, nick="P21")

        arc_bot = b.comp("Arc 3Pt", 980, 140, nick="Bottom Arc")
        b.wire(p00, arc_bot, "A")
        b.wire(p10, arc_bot, "B")
        b.wire(p20, arc_bot, "C")

        arc_top = b.comp("Arc 3Pt", 980, 380, nick="Top Arc")
        b.wire(p01, arc_top, "A")
        b.wire(p11, arc_top, "B")
        b.wire(p21, arc_top, "C")

        e_in = b.comp("Line", 980, 260, nick="Inlet Edge")
        b.wire(p00, e_in, "A")
        b.wire(p01, e_in, "B")

        e_out = b.comp("Line", 980, 500, nick="Outlet Edge")
        b.wire(p20, e_out, "A")
        b.wire(p21, e_out, "B")

        srf = b.comp("Edge Surface", 1200, 260, nick="Duct Quad")
        b.wire(arc_bot, srf, "A", "A")
        b.wire(e_out, srf, "B", "L")
        b.wire(arc_top, srf, "C", "A")
        b.wire(e_in, srf, "D", "L")

        walls_m = b.merge_comp(1200, 120, 2, nick="Wall Arcs")
        b.wire(arc_bot, walls_m, 0, "A")
        b.wire(arc_top, walls_m, 1, "A")
        quad_src, stream_edge, span_edge = srf, arc_bot, e_in
        probe_spec = ("0", "0.005", "0", "3.0", "1.0", "90", "30", "XZ Plane")
        nu_val, u_mean, end_t = "0.005", "0.4", 600

    # Boundary Conditions
    bc_wall = b.comp("BF Wall", 1480, 100)
    bc_out = b.comp("BF Outlet", 1480, 220)

    vec_in = b.comp("Unit X", 1360, 420, nick="U_in")
    b.attach_inputs(vec_in, [("F", b.panel(u_mean, 1240, 420))], gap_x=38.0)
    bc_in0 = b.comp("BF Inlet", 1540, 420)
    b.wire(vec_in, bc_in0, "_velocity", "V")

    vec_ax = b.comp("Unit Z" if is_duct else "Unit Y", 1560, 520, nick="Profile Axis")
    bc_prof = b.comp("BF Velocity Profile", 1840, 420)
    b.wire(bc_in0, bc_prof, "_inlet", "bc")
    b.wire(vec_ax, bc_prof, "_axis", "V")
    poly_str = "0\n6.0\n-6.0" if is_duct else "0\n15.0\n-37.5"
    b.attach_inputs(bc_prof, [
        ("_factors", b.panel(poly_str, 1690, 450, nick="Parabola Poly", width=88, height=68)),
    ])

    eb_wall = b.comp("BF Edge Boundary", 2160, 100, nick="walls")
    b.wire(walls_m, eb_wall, "_edges", "R")
    b.wire(bc_wall, eb_wall, "_bc", "bc")
    b.attach_inputs(eb_wall, [("_name", b.panel("walls", 2020, 120))])

    eb_out = b.comp("BF Edge Boundary", 2160, 240, nick="outlet")
    b.wire(e_out, eb_out, "_edges", 0)
    b.wire(bc_out, eb_out, "_bc", "bc")
    b.attach_inputs(eb_out, [("_name", b.panel("outlet", 2020, 260))])

    eb_in = b.comp("BF Edge Boundary", 2160, 420, nick="inlet")
    b.wire(e_in, eb_in, "_edges", 0)
    b.wire(bc_prof, eb_in, "_bc", "bc")
    b.attach_inputs(eb_in, [("_name", b.panel("inlet", 2020, 440))])

    eb_all = b.merge_comp(2440, 240, 3, nick="Boundaries")
    b.wire(eb_wall, eb_all, 0, "boundary")
    b.wire(eb_out, eb_all, 1, "boundary")
    b.wire(eb_in, eb_all, 2, "boundary")
    b.end_stage()

    # Stage 2: Extruded Mesh & Model
    b.begin_stage(
        "2 :: 二维结构化拉伸网格与 BF Model",
        "BF Edge Grading 控制流向与展向分段数；BF Extruded Mesh 自动生成单层共形 blockMesh。",
        color_key="mesh",
    )
    quad_msh = b.comp("Mesh Surface", 320, 100, nick="Quad Mesh", preview=False)
    b.wire(quad_src, quad_msh, "S", 0, faint=True)
    b.attach_inputs(quad_msh, [
        ("U", b.panel("1", 200, 90)),
        ("V", b.panel("1", 200, 125)),
    ], gap_x=40.0)

    eg_s = b.comp("BF Edge Grading", 320, 260, nick="Stream Grade")
    b.wire(stream_edge, eg_s, "_edges", 0, faint=True)
    b.attach_inputs(eg_s, [("_count", b.slider("Stream Cells", 96 if is_duct else 110, 20, 200, 0, 80, 260))])

    eg_n = b.comp("BF Edge Grading", 320, 400, nick="Span Grade")
    b.wire(span_edge, eg_n, "_edges", 0, faint=True)
    b.attach_inputs(eg_n, [("_count", b.slider("Span Cells", 32 if is_duct else 41, 10, 100, 0, 80, 400))])

    eg_all = b.merge_comp(560, 320, 2, nick="Gradings")
    b.wire(eg_s, eg_all, 0, "grading")
    b.wire(eg_n, eg_all, 1, "grading")

    em = b.comp("BF Extruded Mesh", 860, 220)
    b.wire(quad_msh, em, "_quads", "M")
    b.wire(eb_all, em, "_boundaries", "R", faint=True)
    b.wire(eg_all, em, "grading_", "R")
    b.attach_inputs(em, [
        ("_cell_size", b.panel("0.05", 700, 240)),
        ("_depth", b.panel("0.01", 700, 280)),
    ])

    mdl = b.comp("BF Model", 1220, 220)
    b.wire(em, mdl, "faces_", "faces")
    b.wire(em, mdl, "mesh_settings_", "mesh_settings")
    b.attach_inputs(mdl, [
        ("_study_type_", b.panel("indoor", 1060, 260)),
        ("_name_", b.panel(variant, 1020, 300)),
    ])
    b.end_stage()

    # Stage 3: Solve
    b.begin_stage(
        "3 :: 不可压缩层流直接求解（BF Incompressible Recipe）",
        "切换 Run CFD 为 1（TUI 监控）或 2（静默求解）即可自动建网并完成计算。",
        color_key="solve",
    )
    rec = b.comp("BF Incompressible Recipe", 340, 220)
    b.wire(mdl, rec, "model_", "model", faint=True)
    b.attach_inputs(rec, [
        ("_nu_", b.panel(nu_val, 160, 160)),
        ("_end_time_", b.slider("Iterations", end_t, 50, 2000, 0, 80, 210)),
        ("_write_", b.toggle("Write Only", False, 160, 265)),
        ("run_", b.toggle("Run CFD", False, 160, 310)),
    ] + ([] if is_duct else [("linear_tolerance_", b.panel("1e-10", 160, 365))]))
    b.attach_report(rec, nick="Solver Report", width=250, height=110)
    b.end_stage()

    fields_txt = "U\np\nomegaY" if is_duct else "U\np\nomegaZ"
    _add_cfd_postprocess(b, rec, "case_dir", probe_spec, fields_txt, use_series=True)
    return b.save(EXAMPLES / "benchmarks" / "{}.gh".format(variant))


# ---------------------------------------------------------------------------
# 3. Classic CFD Cases (01..06)
# ---------------------------------------------------------------------------

def build_classic_case(variant):
    """Build all 6 classic CFD cases using 100% native GH geometry + Butterfly + LBT + Scribble."""
    meta = {
        "01_backward_step": (
            "经典流场 01 · 后向台阶流动（Backward-Facing Step）",
            "全原生 GH Domain Box + Solid Union 构建入口段与扩张段台阶通道，\n"
            "通过 BF Indoor Airflow Recipe 直接求解台阶后回流区与再附着长度。",
        ),
        "02_annex20_slot": (
            "经典流场 02 · IEA Annex 20 槽口贴顶射流房间",
            "全原生 GH 平面闭合墙体（9×0.2×3 m）+ 无重叠贴顶送风口与下侧回风口，\n"
            "采用 k-omega SST 湍流模型演示贴顶射流与室内回流组织。",
        ),
        "03_square_elbow": (
            "经典流场 03 · 90° 方形弯管二次流（Square Duct Bend）",
            "全原生 GH Line + Arc 3Pt + Sweep1 + Cap Holes 构建 90° 方形弯管，\n"
            "通过 BF Auto Mesh + BF Indoor Airflow Recipe 分析弯道内外侧压差与二次流。",
        ),
        "04_heated_cavity": (
            "封闭热方腔自然对流（Heated Cavity）",
            "左右壁面分别保持 30°C 与 20°C，上下壁绝热。\n"
            "单层结构化网格沿冷热壁和顶底面加密，采用 k-ω SST 稳态模型。",
        ),
        "05_tower_district": (
            "经典流场 05 · 高层塔楼与街区行人风环境（Tower District）",
            "全原生 GH Domain Box 构建 1 栋可旋转主塔与 4 栋周边街区建筑，\n"
            "经 BF Wind Tunnel + BF ABL Inlet + BF Outdoor Wind Recipe 分析 1.5 m 行人高度风环境。",
        ),
        "06_roof_lantern": (
            "经典流场 06 · 屋顶天窗热压通风中庭（Roof Lantern Atrium）",
            "全原生 GH 水密平面围护构建主中庭与屋顶天窗（无重叠面），\n"
            "设置低位进风、高位天窗排风与热地面，模拟热压浮力拔风效应。",
        ),
    }
    heading, summary = meta[variant]
    b = CanvasBuilder(heading, summary)

    b.begin_stage(
        "1 :: 原生 Grasshopper 几何建模与边界分配",
        "零自定义 Python 建模脚本，所有体量与边界面均由原生 GH 几何组件参数化构建。",
        color_key="geo",
    )

    is_outdoor = variant == "05_tower_district"
    loc_in_mesh_str = None

    if variant == "01_backward_step":
        # Watertight 2D-slice backward-facing step (exact 1 inlet at x=0, Symmetry on ±Y, step wall as noSlip)
        env_box = b.domain_box(0, 24.0, 0, 0.2, 0.0, 2.0, 460, 100, nick="Domain Envelope", preview=False)
        room = b.comp("BF Room", 740, 100, nick="Mesh Envelope")
        b.wire(env_box, room, "_geo")
        b.attach_inputs(room, [("_name_", b.panel("step_duct_env", 590, 140))])

        # Opaque no-slip walls: ceiling, inlet floor (z=1), vertical step wall (x=4), expansion floor (z=0)
        s_clg = b.planar_rect_surface("XY Plane", (0, 0, 2.0), "0 To 24.0", "0 To 0.2", 520, 240, nick="Ceiling", preview=True)
        s_ifl = b.planar_rect_surface("XY Plane", (0, 0, 1.0), "0 To 4.0", "0 To 0.2", 520, 360, nick="Inlet Floor", preview=True)
        s_stp = b.planar_rect_surface("YZ Plane", (4.0, 0, 0.0), "0 To 0.2", "0 To 1.0", 520, 480, nick="Step Wall", preview=True)
        s_efl = b.planar_rect_surface("XY Plane", (4.0, 0, 0.0), "0 To 20.0", "0 To 0.2", 520, 600, nick="Expansion Floor", preview=True)
        walls_geo = b.merge_comp(780, 420, 4, nick="Wall Geos")
        for idx, sw in enumerate((s_clg, s_ifl, s_stp, s_efl)):
            b.wire(sw, walls_geo, idx, "S")
        f_walls = b.comp("BF Face", 1060, 420, nick="walls")
        b.wire(walls_geo, f_walls, "_geo", "R")
        b.attach_inputs(f_walls, [("_name_", b.panel("step_wall", 920, 450))])

        # Front/Back Symmetry planes (Y=0 and Y=0.2)
        s_f1 = b.planar_rect_surface("XZ Plane", (0, 0, 1.0), "0 To 4.0", "0 To 1.0", 520, 740, nick="Front Inlet", preview=False)
        s_f2 = b.planar_rect_surface("XZ Plane", (4.0, 0, 0.0), "0 To 20.0", "0 To 2.0", 520, 860, nick="Front Exp", preview=False)
        s_b1 = b.planar_rect_surface("XZ Plane", (0, 0.2, 1.0), "0 To 4.0", "0 To 1.0", 520, 980, nick="Back Inlet", preview=False)
        s_b2 = b.planar_rect_surface("XZ Plane", (4.0, 0.2, 0.0), "0 To 20.0", "0 To 2.0", 520, 1100, nick="Back Exp", preview=False)
        sym_geo = b.merge_comp(780, 920, 4, nick="Symmetry Geos")
        for idx, ss in enumerate((s_f1, s_f2, s_b1, s_b2)):
            b.wire(ss, sym_geo, idx, "S")
        bc_sym = b.comp("BF Boundary Condition", 820, 1160, nick="Symmetry BC")
        b.attach_inputs(bc_sym, [("_bc_type_", b.panel("symmetry", 680, 1160))])
        f_sym = b.comp("BF Face", 1120, 920, nick="symmetry")
        b.wire(sym_geo, f_sym, "_geo", "R")
        b.wire(bc_sym, f_sym, "_bc_", "bc")
        b.attach_inputs(f_sym, [("_name_", b.panel("symmetry", 980, 950))])

        # Inlet (x=0, z in [1,2]) and Outlet (x=24, z in [0,2])
        in_srf = b.planar_rect_surface("YZ Plane", (0, 0, 1.0), "0 To 0.2", "0 To 1.0", 520, 1280, nick="Inlet Face", preview=True)
        vec_in = b.comp("Unit X", 740, 1340, nick="U_in")
        b.attach_inputs(vec_in, [("F", b.panel("2.0", 620, 1340))], gap_x=38.0)
        bc_in = b.comp("BF Inlet", 920, 1340)
        b.wire(vec_in, bc_in, "_velocity", "V")
        f_in = b.comp("BF Face", 1220, 1280, nick="inlet")
        b.wire(in_srf, f_in, "_geo", "S")
        b.wire(bc_in, f_in, "_bc_", "bc")
        b.attach_inputs(f_in, [("_name_", b.panel("inlet", 1080, 1310))])

        out_srf = b.planar_rect_surface("YZ Plane", (24.0, 0, 0.0), "0 To 0.2", "0 To 2.0", 520, 1460, nick="Outlet Face", preview=True)
        bc_out = b.comp("BF Outlet", 920, 1500)
        f_out = b.comp("BF Face", 1220, 1460, nick="outlet")
        b.wire(out_srf, f_out, "_geo", "S")
        b.wire(bc_out, f_out, "_bc_", "bc")
        b.attach_inputs(f_out, [("_name_", b.panel("outlet", 1080, 1490))])

        faces_m = b.merge_comp(1520, 820, 4, nick="All Faces")
        b.wire(f_walls, faces_m, 0, "faces")
        b.wire(f_sym, faces_m, 1, "faces")
        b.wire(f_in, faces_m, 2, "faces")
        b.wire(f_out, faces_m, 3, "faces")
        domain_geo_for_mesh = room
        loc_in_mesh_str = "10.0,0.1,1.0"
        cell_sz, buoyant, turb_name, end_iters = "0.15", False, "KEpsilon", 800
        probe_spec = ("0", "0.1", "0", "24", "2", "120", "20", "XZ Plane")
        fields_txt = "U\np"

    elif variant == "02_annex20_slot":
        # Watertight 8-patch room: walls + Symmetry on ±Y + refined inlet/outlet slots
        rm_box = b.domain_box(0, 9.0, 0, 0.2, 0, 3.0, 460, 100, nick="Domain Envelope", preview=False)
        room = b.comp("BF Room", 740, 100, nick="Mesh Envelope")
        b.wire(rm_box, room, "_geo")
        b.attach_inputs(room, [("_name_", b.panel("annex20_env", 590, 140))])

        # 4 opaque no-slip walls
        s_flr = b.planar_rect_surface("XY Plane", (0, 0, 0), "0 To 9.0", "0 To 0.2", 520, 240, nick="Floor", preview=True)
        s_clg = b.planar_rect_surface("XY Plane", (0, 0, 3.0), "0 To 9.0", "0 To 0.2", 520, 360, nick="Ceiling", preview=True)
        s_wlw = b.planar_rect_surface("YZ Plane", (0, 0, 0), "0 To 0.2", "0 To 2.832", 520, 480, nick="West Lower", preview=True)
        s_eup = b.planar_rect_surface("YZ Plane", (9.0, 0, 0.48), "0 To 0.2", "0 To 2.52", 520, 600, nick="East Upper", preview=True)

        walls_geo = b.merge_comp(760, 420, 4, nick="Wall Geos")
        for idx, sw in enumerate((s_flr, s_clg, s_wlw, s_eup)):
            b.wire(sw, walls_geo, idx, "S")

        f_walls = b.comp("BF Face", 1060, 420, nick="walls")
        b.wire(walls_geo, f_walls, "_geo", "R")
        b.attach_inputs(f_walls, [("_name_", b.panel("wall", 920, 450))])

        # Front & Back Symmetry planes (Y=0 and Y=0.2)
        s_frt = b.planar_rect_surface("XZ Plane", (0, 0, 0), "0 To 9.0", "0 To 3.0", 520, 740, nick="Front", preview=False)
        s_bck = b.planar_rect_surface("XZ Plane", (0, 0.2, 0), "0 To 9.0", "0 To 3.0", 520, 860, nick="Back", preview=False)
        sym_geo = b.merge_comp(760, 800, 2, nick="Symmetry Geos")
        b.wire(s_frt, sym_geo, 0, "S")
        b.wire(s_bck, sym_geo, 1, "S")
        bc_sym = b.comp("BF Boundary Condition", 820, 920, nick="Symmetry BC")
        b.attach_inputs(bc_sym, [("_bc_type_", b.panel("symmetry", 680, 920))])
        f_sym = b.comp("BF Face", 1120, 800, nick="symmetry")
        b.wire(sym_geo, f_sym, "_geo", "R")
        b.wire(bc_sym, f_sym, "_bc_", "bc")
        b.attach_inputs(f_sym, [("_name_", b.panel("symmetry", 980, 830))])

        # Refined Inlet slot (x=0, z in [2.832, 3.0]) and Outlet slot (x=9, z in [0, 0.48])
        in_srf = b.planar_rect_surface("YZ Plane", (0, 0, 2.832), "0 To 0.2", "0 To 0.168", 520, 1060, nick="Inlet Slot", preview=True)
        vec_in = b.comp("Unit X", 740, 1120, nick="U_in")
        b.attach_inputs(vec_in, [("F", b.panel("0.455", 620, 1120))], gap_x=38.0)
        bc_in = b.comp("BF Inlet", 920, 1120)
        b.wire(vec_in, bc_in, "_velocity", "V")
        f_in = b.comp("BF Face", 1220, 1060, nick="inlet")
        b.wire(in_srf, f_in, "_geo", "S")
        b.wire(bc_in, f_in, "_bc_", "bc")
        b.attach_inputs(f_in, [
            ("_name_", b.panel("inlet", 1080, 1060)),
            ("_refine_min_", b.panel("2", 1080, 1095)),
            ("_refine_max_", b.panel("2", 1080, 1130)),
        ])

        out_srf = b.planar_rect_surface("YZ Plane", (9.0, 0, 0), "0 To 0.2", "0 To 0.48", 520, 1280, nick="Outlet Slot", preview=True)
        bc_out = b.comp("BF Outlet", 920, 1320)
        f_out = b.comp("BF Face", 1220, 1280, nick="outlet")
        b.wire(out_srf, f_out, "_geo", "S")
        b.wire(bc_out, f_out, "_bc_", "bc")
        b.attach_inputs(f_out, [
            ("_name_", b.panel("outlet", 1080, 1280)),
            ("_refine_min_", b.panel("2", 1080, 1315)),
            ("_refine_max_", b.panel("2", 1080, 1350)),
        ])

        faces_m = b.merge_comp(1520, 740, 4, nick="All Faces")
        b.wire(f_walls, faces_m, 0, "faces")
        b.wire(f_sym, faces_m, 1, "faces")
        b.wire(f_in, faces_m, 2, "faces")
        b.wire(f_out, faces_m, 3, "faces")
        domain_geo_for_mesh = room
        loc_in_mesh_str = "4.5,0.1,1.5"
        cell_sz, buoyant, turb_name, end_iters = "0.12", False, "KOmegaSST", 2000
        probe_spec = ("0", "0.1", "0", "9.0", "3.0", "90", "30", "XZ Plane")
        fields_txt = "U\np"

    elif variant == "03_square_elbow":
        # Open Sweep1 curved wall + explicit planar Inlet (x=0) & Outlet (y=4.3) caps -> exact 1 inlet / 1 outlet / 1 wall
        p0 = b.panel("0,0,0", 80, 100, nick="P0")
        p1 = b.panel("2.0,0,0", 80, 160, nick="P1")
        pm = b.panel("3.626,0.674,0", 80, 220, nick="Pmid")
        p2 = b.panel("4.3,2.3,0", 80, 280, nick="P2")
        p3 = b.panel("4.3,4.3,0", 80, 340, nick="P3")

        l1 = b.comp("Line", 320, 120, nick="Inlet Leg", preview=False)
        b.wire(p0, l1, "A"); b.wire(p1, l1, "B")
        arc = b.comp("Arc 3Pt", 320, 230, nick="90° Bend", preview=False)
        b.wire(p1, arc, "A"); b.wire(pm, arc, "B"); b.wire(p2, arc, "C")
        l2 = b.comp("Line", 320, 340, nick="Outlet Leg", preview=False)
        b.wire(p2, l2, "A"); b.wire(p3, l2, "B")

        jm = b.merge_comp(520, 230, 3, nick="Rail Parts")
        b.wire(l1, jm, 0, "L"); b.wire(arc, jm, 1, "A"); b.wire(l2, jm, 2, "L")
        rail = b.comp("Join Curves", 700, 230, nick="Centerline", preview=False)
        b.wire(jm, rail, "C", "R")

        sec_pln = b.comp("YZ Plane", 320, 470, preview=False)
        b.wire(p0, sec_pln, "O", faint=True)
        sec_rect = b.comp("Rectangle", 580, 470, nick="Section 1×1 m", preview=False)
        b.wire(sec_pln, sec_rect, "P")
        b.attach_inputs(sec_rect, [
            ("X", b.panel("-0.5 To 0.5", 420, 495)),
            ("Y", b.panel("-0.5 To 0.5", 420, 530)),
        ], gap_x=40.0)

        swp = b.comp("Sweep1", 900, 280, nick="Elbow Tube", preview=True)
        b.wire(rail, swp, "R", "C")
        b.wire(sec_rect, swp, "S", "R")

        cap = b.comp("Cap Holes", 1120, 140, nick="Elbow Envelope", preview=False)
        b.wire(swp, cap, "B", "S")
        room = b.comp("BF Room", 1380, 140, nick="Mesh Envelope")
        b.wire(cap, room, "_geo", "B")
        b.attach_inputs(room, [("_name_", b.panel("square_elbow_env", 1220, 180))])

        # Single smooth wall patch for the curved 90-deg duct walls
        f_wall = b.comp("BF Face", 1380, 300, nick="elbow_wall")
        b.wire(swp, f_wall, "_geo", "S")
        b.attach_inputs(f_wall, [
            ("_name_", b.panel("elbow_wall", 1220, 290)),
            ("_as_mesh_", b.toggle("Single Patch", True, 1200, 340)),
        ])

        # Exact planar Inlet cap (x=0, y in [-0.5, 0.5], z in [-0.5, 0.5])
        in_cap = b.comp("Boundary Surfaces", 900, 470, nick="Inlet Cap", preview=True)
        b.wire(sec_rect, in_cap, "E", "R")
        vec_in = b.comp("Unit X", 1040, 550, nick="U_in")
        b.attach_inputs(vec_in, [("F", b.panel("1.2", 920, 550))], gap_x=38.0)
        bc_in = b.comp("BF Inlet", 1220, 550)
        b.wire(vec_in, bc_in, "_velocity", "V")
        f_in = b.comp("BF Face", 1500, 470, nick="inlet")
        b.wire(in_cap, f_in, "_geo", "S")
        b.wire(bc_in, f_in, "_bc_", "bc")
        b.attach_inputs(f_in, [("_name_", b.panel("inlet", 1360, 500))])

        # Exact planar Outlet cap (y=4.3, x in [3.8, 4.8], z in [-0.5, 0.5])
        out_cap = b.planar_rect_surface("XZ Plane", (4.3, 4.3, 0), "-0.5 To 0.5", "-0.5 To 0.5", 900, 680, nick="Outlet Cap", preview=True)
        bc_out = b.comp("BF Outlet", 1220, 720)
        f_out = b.comp("BF Face", 1500, 680, nick="outlet")
        b.wire(out_cap, f_out, "_geo", "S")
        b.wire(bc_out, f_out, "_bc_", "bc")
        b.attach_inputs(f_out, [("_name_", b.panel("outlet", 1360, 710))])

        faces_m = b.merge_comp(1820, 440, 3, nick="All Faces")
        b.wire(f_wall, faces_m, 0, "faces")
        b.wire(f_in, faces_m, 1, "faces")
        b.wire(f_out, faces_m, 2, "faces")
        domain_geo_for_mesh = room
        loc_in_mesh_str = "1.0,0.0,0.0"
        cell_sz, buoyant, turb_name, end_iters = "0.12", False, "KEpsilon", 700
        probe_spec = ("0", "-0.6", "0", "5.0", "5.0", "60", "60", "XY Plane")
        fields_txt = "U\np"

    elif variant == "04_heated_cavity":
        sz_sl = b.slider("Cavity Height (m)", 1.0, 0.5, 2.0, 2, 60, 220)
        cav = b.domain_box(0, 1.0, 0, 0.1, 0, 1.0, 480, 180, nick="Heated Cavity", preview=True, z1_src=sz_sl)
        room = b.comp("BF Room", 760, 180)
        b.wire(cav, room, "_geo")
        b.attach_inputs(room, [("_name_", b.panel("heated_cavity", 600, 230))])

        f_hot = b.comp("BF Filter Faces", 1080, 100, nick="Hot Wall (-X)")
        b.wire(room, f_hot, "_bf_objs", "faces")
        b.attach_inputs(f_hot, [("normal_dir_", b.panel("-X", 960, 130))])
        bc_hot = b.comp("BF Wall", 1120, 240, nick="Hot 30C")
        b.attach_inputs(bc_hot, [("temperature_c_", b.slider("Hot Wall (C)", 30.0, 22.0, 50.0, 1, 860, 240))])
        s_hot = b.comp("BF Set Boundary Condition", 1420, 120, nick="Set Hot")
        b.wire(f_hot, s_hot, "_bf_objs", "matched")
        b.wire(bc_hot, s_hot, "_bc", "bc")

        f_cold = b.comp("BF Filter Faces", 1080, 400, nick="Cold Wall (+X)")
        b.wire(f_hot, f_cold, "_bf_objs", "unmatched", faint=True)
        b.attach_inputs(f_cold, [("normal_dir_", b.panel("+X", 960, 430))])
        bc_cold = b.comp("BF Wall", 1120, 540, nick="Cold 20C")
        b.attach_inputs(bc_cold, [("temperature_c_", b.slider("Cold Wall (C)", 20.0, 10.0, 28.0, 1, 860, 540))])
        s_cold = b.comp("BF Set Boundary Condition", 1420, 420, nick="Set Cold")
        b.wire(f_cold, s_cold, "_bf_objs", "matched")
        b.wire(bc_cold, s_cold, "_bc", "bc")

        # The transverse direction has exactly one cell.
        bc_sym = b.comp("BF Boundary Condition", 1120, 820, nick="2D Empty")
        b.attach_inputs(bc_sym, [("_bc_type_", b.panel("EmptyBC", 980, 820))])
        f_sym1 = b.comp("BF Filter Faces", 1080, 680, nick="Front (-Y)")
        b.wire(f_cold, f_sym1, "_bf_objs", "unmatched", faint=True)
        b.attach_inputs(f_sym1, [("normal_dir_", b.panel("-Y", 960, 710))])
        s_sym1 = b.comp("BF Set Boundary Condition", 1420, 680, nick="Set Front Empty")
        b.wire(f_sym1, s_sym1, "_bf_objs", "matched")
        b.wire(bc_sym, s_sym1, "_bc", "bc")

        f_sym2 = b.comp("BF Filter Faces", 1080, 960, nick="Back (+Y)")
        b.wire(f_sym1, f_sym2, "_bf_objs", "unmatched", faint=True)
        b.attach_inputs(f_sym2, [("normal_dir_", b.panel("+Y", 960, 990))])
        s_sym2 = b.comp("BF Set Boundary Condition", 1420, 960, nick="Set Back Empty")
        b.wire(f_sym2, s_sym2, "_bf_objs", "matched")
        b.wire(bc_sym, s_sym2, "_bc", "bc")

        faces_m = b.merge_comp(1760, 480, 5, nick="All Faces")
        b.wire(s_hot, faces_m, 0, "bf_objs")
        b.wire(s_cold, faces_m, 1, "bf_objs")
        b.wire(s_sym1, faces_m, 2, "bf_objs")
        b.wire(s_sym2, faces_m, 3, "bf_objs")
        b.wire(f_sym2, faces_m, 4, "unmatched")
        buoyant, turb_name, end_iters = True, "KOmegaSST", 6000
        probe_spec = ("0", "0.05", "0", "1.0", "1.0", "40", "40", "XZ Plane")
        fields_txt = "U\nT\np_rgh"

    elif variant == "05_tower_district":
        rad_mul = b.comp("Multiplication", 340, 220, nick="Deg→Rad")
        b.attach_inputs(rad_mul, [
            ("A", b.slider("Tower Angle (deg)", 0.0, -90.0, 90.0, 0, 60, 200)),
            ("B", b.panel("0.01745329", 180, 240)),
        ])
        tower0 = b.domain_box(-8, 8, -5, 5, 0, 48, 420, 100, nick="Main Tower", preview=False)
        tower = b.comp("Rotate", 640, 140, nick="Rotated Tower", preview=True)
        b.wire(tower0, tower, "G")
        b.wire(rad_mul, tower, "A", "R")

        blk1 = b.domain_box(-32, -16, -24, -10, 0, 18, 420, 340, nick="Block SW", preview=True)
        blk2 = b.domain_box(16, 34, -24, -10, 0, 22, 420, 500, nick="Block SE", preview=True)
        blk3 = b.domain_box(-32, -16, 12, 26, 0, 16, 420, 660, nick="Block NW", preview=True)
        blk4 = b.domain_box(16, 34, 12, 26, 0, 20, 420, 820, nick="Block NE", preview=True)

        bm = b.merge_comp(860, 440, 5, nick="District Massing")
        b.wire(tower, bm, 0, "G")
        b.wire(blk1, bm, 1)
        b.wire(blk2, bm, 2)
        b.wire(blk3, bm, 3)
        b.wire(blk4, bm, 4)

        bf_bldgs = b.comp("BF Face", 1160, 440, nick="Buildings")
        b.wire(bm, bf_bldgs, "_geo", "R")
        b.attach_inputs(bf_bldgs, [
            ("_name_", b.panel("building", 1020, 470)),
            ("_refine_min_", b.panel("2", 1020, 510)),
            ("_refine_max_", b.panel("3", 1020, 545)),
        ])

        abl = b.comp("BF ABL Inlet", 1160, 140)
        b.attach_inputs(abl, [
            ("_wind_speed_", b.slider("Wind (m/s)", 5.0, 1.0, 15.0, 1, 900, 120)),
            ("_wind_dir_", b.slider("Wind Dir (deg)", 270, 0, 360, 0, 900, 170)),
        ])

        wt = b.comp("BF Wind Tunnel", 1500, 280)
        b.wire(bf_bldgs, wt, "_faces", "faces")
        b.wire(abl, wt, "wind_", "bc")
        b.attach_inputs(wt, [("_cell_size_", b.panel("6.0", 1360, 330))])

        faces_m = wt
        domain_geo_for_mesh = wt
        cell_sz, buoyant, turb_name, end_iters = "6.0", False, "RealizableKE", 1000
        probe_spec = ("-44", "-39", "1.5", "104", "78", "80", "60", "XY Plane")
        fields_txt = "U\np"

    else:  # 06_roof_lantern (watertight non-overlapping faces)
        env_box = b.domain_box(0, 12.0, 0, 0.4, 0, 6.5, 420, 100, nick="Domain Envelope", preview=False)
        room = b.comp("BF Room", 700, 100, nick="Mesh Envelope")
        b.wire(env_box, room, "_geo")
        b.attach_inputs(room, [("_name_", b.panel("atrium_env", 560, 140))])

        # Heated floor
        s_flr = b.planar_rect_surface("XY Plane", (0, 0, 0), "0 To 12.0", "0 To 0.4", 480, 240, nick="Warm Floor", preview=True)
        bc_flr = b.comp("BF Wall", 760, 280, nick="Warm Floor BC")
        b.attach_inputs(bc_flr, [("temperature_c_", b.slider("Floor Temp (C)", 30.0, 22.0, 45.0, 1, 520, 300))])
        f_flr = b.comp("BF Face", 1040, 240, nick="floor")
        b.wire(s_flr, f_flr, "_geo", "S")
        b.wire(bc_flr, f_flr, "_bc_", "bc")
        b.attach_inputs(f_flr, [("_name_", b.panel("floor", 900, 215))])

        # Watertight opaque enclosure walls (main atrium + roof lantern, leaving inlet, outlet, and ±Y symmetry open)
        wall_srfs = [
            b.planar_rect_surface("XY Plane", (0, 0, 4.0), "0 To 4.0", "0 To 0.4", 480, 400, nick="Roof West", preview=True),
            b.planar_rect_surface("XY Plane", (8.0, 0, 4.0), "0 To 4.0", "0 To 0.4", 480, 520, nick="Roof East", preview=True),
            b.planar_rect_surface("XY Plane", (4.0, 0, 6.5), "0 To 4.0", "0 To 0.4", 480, 640, nick="Lantern Roof", preview=True),
            b.planar_rect_surface("YZ Plane", (0, 0, 0.6), "0 To 0.4", "0 To 3.4", 480, 760, nick="West Upper", preview=True),
            b.planar_rect_surface("YZ Plane", (12.0, 0, 0), "0 To 0.4", "0 To 4.0", 480, 880, nick="East Wall", preview=True),
            b.planar_rect_surface("YZ Plane", (4.0, 0, 4.0), "0 To 0.4", "0 To 2.5", 480, 1000, nick="Lantern West", preview=True),
            b.planar_rect_surface("YZ Plane", (8.0, 0, 4.0), "0 To 0.4", "0 To 1.2", 480, 1120, nick="Lantern East Low", preview=True),
            b.planar_rect_surface("YZ Plane", (8.0, 0, 6.0), "0 To 0.4", "0 To 0.5", 480, 1240, nick="Lantern East Top", preview=True),
        ]
        walls_m = b.merge_comp(780, 800, len(wall_srfs), nick="Atrium Walls")
        for idx, ws in enumerate(wall_srfs):
            b.wire(ws, walls_m, idx, "S")
        f_walls = b.comp("BF Face", 1060, 800, nick="walls")
        b.wire(walls_m, f_walls, "_geo", "R")
        b.attach_inputs(f_walls, [("_name_", b.panel("atrium_wall", 910, 830))])

        # Front & Back Symmetry planes (Y=0 and Y=0.4)
        sym_srfs = [
            b.planar_rect_surface("XZ Plane", (0, 0, 0), "0 To 12.0", "0 To 4.0", 480, 1380, nick="Main Front", preview=False),
            b.planar_rect_surface("XZ Plane", (0, 0.4, 0), "0 To 12.0", "0 To 4.0", 480, 1500, nick="Main Back", preview=False),
            b.planar_rect_surface("XZ Plane", (4.0, 0, 4.0), "0 To 4.0", "0 To 2.5", 480, 1620, nick="Lantern Front", preview=False),
            b.planar_rect_surface("XZ Plane", (4.0, 0.4, 4.0), "0 To 4.0", "0 To 2.5", 480, 1740, nick="Lantern Back", preview=False),
        ]
        sym_m = b.merge_comp(780, 1560, len(sym_srfs), nick="Symmetry Geos")
        for idx, ss in enumerate(sym_srfs):
            b.wire(ss, sym_m, idx, "S")
        bc_sym = b.comp("BF Boundary Condition", 840, 1760, nick="Symmetry BC")
        b.attach_inputs(bc_sym, [("_bc_type_", b.panel("symmetry", 700, 1760))])
        f_sym = b.comp("BF Face", 1140, 1560, nick="symmetry")
        b.wire(sym_m, f_sym, "_geo", "R")
        b.wire(bc_sym, f_sym, "_bc_", "bc")
        b.attach_inputs(f_sym, [("_name_", b.panel("symmetry", 1000, 1590))])

        # Refined Low inlet (x=0, z in [0, 0.6]) & Lantern outlet (x=8, z in [5.2, 6.0])
        in_geo = b.planar_rect_surface("YZ Plane", (0, 0, 0), "0 To 0.4", "0 To 0.6", 480, 1920, nick="Low Inlet", preview=True)
        vec_in = b.comp("Unit X", 700, 1960, nick="U_in")
        b.attach_inputs(vec_in, [("F", b.panel("0.5", 580, 1960))], gap_x=38.0)
        bc_in = b.comp("BF Inlet", 880, 1960)
        b.wire(vec_in, bc_in, "_velocity", "V")
        b.attach_inputs(bc_in, [("_temperature_c_", b.panel("20.0", 740, 2005))])
        f_in = b.comp("BF Face", 1200, 1920, nick="inlet")
        b.wire(in_geo, f_in, "_geo", "S")
        b.wire(bc_in, f_in, "_bc_", "bc")
        b.attach_inputs(f_in, [
            ("_name_", b.panel("inlet", 1060, 1920)),
            ("_refine_min_", b.panel("1", 1060, 1955)),
            ("_refine_max_", b.panel("2", 1060, 1990)),
        ])

        out_geo = b.planar_rect_surface("YZ Plane", (8.0, 0, 5.2), "0 To 0.4", "0 To 0.8", 480, 2160, nick="Lantern Outlet", preview=True)
        bc_out = b.comp("BF Outlet", 880, 2200)
        f_out = b.comp("BF Face", 1200, 2160, nick="outlet")
        b.wire(out_geo, f_out, "_geo", "S")
        b.wire(bc_out, f_out, "_bc_", "bc")
        b.attach_inputs(f_out, [
            ("_name_", b.panel("outlet", 1060, 2160)),
            ("_refine_min_", b.panel("1", 1060, 2195)),
            ("_refine_max_", b.panel("2", 1060, 2230)),
        ])

        faces_m = b.merge_comp(1520, 1180, 5, nick="All Faces")
        b.wire(f_flr, faces_m, 0, "faces")
        b.wire(f_walls, faces_m, 1, "faces")
        b.wire(f_sym, faces_m, 2, "faces")
        b.wire(f_in, faces_m, 3, "faces")
        b.wire(f_out, faces_m, 4, "faces")
        domain_geo_for_mesh = room
        loc_in_mesh_str = "6.0,0.2,2.0"
        cell_sz, buoyant, turb_name, end_iters = "0.25", True, "RealizableKE", 3500
        probe_spec = ("0", "0.2", "0", "12.0", "6.5", "60", "32", "XZ Plane")
        fields_txt = "U\nT\np_rgh"
    b.end_stage()

    # Stage 2: Mesh & Model
    cavity = variant == "04_heated_cavity"
    b.begin_stage(
        "2 :: 网格设置与 BF Model",
        ("Box Corners 读取方腔角点。X 和 Z 各用两段对称分级，Y 方向为一层 empty。"
         if cavity else "自动配置背景块网格与 SnappyHexMesh 贴体参数，组装标准 BF Model。"),
        color_key="mesh",
    )
    if is_outdoor:
        snappy = b.comp("BF SnappyHexMesh Settings", 260, 200)
        b.wire(domain_geo_for_mesh, snappy, "block_mesh_", "block_mesh", faint=True)
        b.wire(domain_geo_for_mesh, snappy, "loc_in_mesh_", "loc_in_mesh", faint=True)
        mesh_src, mesh_port = snappy, "mesh_settings"
    elif cavity:
        corners = b.comp("Box Corners", 100, 210)
        b.wire(cav, corners, 0, "B", faint=True)
        block = b.comp("BF BlockMesh Settings", 270, 210)
        b.wire(corners, block, "_min_pt", "A")
        b.wire(corners, block, "_max_pt", "G")
        grading = b.comp("BF Mesh Grading", 560, 210)
        b.wire(block, grading, "_block_mesh", "block_mesh")
        ratio = b.panel("0.5 0.5 22\n0.5 0.5 0.045454545454545456", 140, 420,
                        nick="X / Z grading", width=268, height=66)
        b.wire(ratio, grading, "x_")
        b.wire(ratio, grading, "z_")
        b.wire(b.panel("56\n1\n56", 253, 510, nick="Cells X / Y / Z", width=155, height=80),
               grading, "n_cells_")
        mesh_src, mesh_port = grading, "block_mesh"
    else:
        am = b.comp("BF Auto Mesh", 460, 200)
        b.wire(domain_geo_for_mesh, am, "_domain", "room", faint=True)
        b.attach_inputs(am, [("cell_size_", b.panel(cell_sz, 300, 200))])
        if loc_in_mesh_str:
            lx, ly, lz = loc_in_mesh_str.split(",")
            loc_pt = b.point_3d(lx, ly, lz, 240, 340, nick="Fluid Point")
            b.wire(loc_pt, am, "loc_in_mesh_")
        mesh_src, mesh_port = am, "mesh_settings"

    mdl = b.comp("BF Model", 1020 if cavity else 840, 220)
    if cavity:
        b.wire(room, mdl, "rooms_", "room", faint=True)
    b.wire(faces_m, mdl, "faces_", "faces" if is_outdoor else "R", faint=True)
    b.flatten(mdl, "faces_")
    b.wire(mesh_src, mdl, "mesh_settings_", mesh_port)
    b.attach_inputs(mdl, [
        ("_study_type_", b.panel("outdoor" if is_outdoor else "indoor", 520, 260)),
        ("_name_", b.panel(variant, 480, 300)),
    ])
    b.end_stage()

    # Stage 3: Solve
    b.begin_stage(
        "3 :: 物理配方与直接求解",
        "切换 Run CFD 为 1（TUI 监控）或 2（后台静默运行）开始计算，默认待机。",
        color_key="solve",
    )
    turb = b.comp("BF Turbulence Model", 240, 140)
    turb_inputs = [("_model_", b.panel(turb_name, 100, 140))]
    if is_outdoor:
        turb_inputs.append(("nut_max_coeff_", b.panel("1e7", 100, 190)))
    b.attach_inputs(turb, turb_inputs)

    if is_outdoor:
        rec = b.comp("BF Outdoor Wind Recipe", 620, 240)
        b.wire(turb, rec, "turbulence_", "turbulence")
        b.wire(mdl, rec, "model_", "model", faint=True)
        b.attach_inputs(rec, [
            ("_end_time_", b.slider("Iterations", end_iters, 50, 1500, 0, 340, 230)),
            ("_write_", b.toggle("Write Only", False, 420, 285)),
            ("run_", b.toggle("Run CFD", False, 420, 330)),
        ])
    else:
        rec = b.comp("BF Indoor Airflow Recipe", 740 if cavity else 620, 240)
        b.wire(turb, rec, "turbulence_", "turbulence")
        b.wire(mdl, rec, "model_", "model", faint=True)
        params = [
            ("_buoyant_", b.toggle("Buoyant", buoyant, 420, 170)),
            ("_end_time_", b.slider("Iterations", end_iters, 50, max(2000, end_iters), 0, 340, 230)),
            ("_write_", b.toggle("Write Only", False, 420, 285)),
            ("run_", b.toggle("Run CFD", False, 420, 330)),
        ]
        if cavity:
            params.extend([
                ("_ref_temp_c_", b.panel("25", 420, 220, nick="Initial T (C)", width=127, height=38)),
                ("_non_ortho_", b.panel("0", 420, 350, nick="Non-orthogonal", width=145, height=38)),
                ("robust_buoyancy_", b.toggle("Robust buoyancy", True, 420, 430)),
            ])
        b.attach_inputs(rec, params)
    b.attach_report(rec, nick="Solver Report", width=250, height=110)
    b.end_stage()

    _add_cfd_postprocess(b, rec, "solution", probe_spec, fields_txt, use_series=False)
    return b.save(EXAMPLES / "classics" / "{}.gh".format(variant))


def build_all_benchmarks():
    return [
        build_benchmark_obstacle("01_cylinder_steady"),
        build_benchmark_obstacle("02_cylinder_shedding"),
        build_benchmark_obstacle("03_square_post"),
        build_benchmark_channel("04_plane_poiseuille"),
        build_benchmark_channel("05_constricted_duct"),
    ]


def build_all_classics():
    return [
        build_classic_case("01_backward_step"),
        build_classic_case("02_annex20_slot"),
        build_classic_case("03_square_elbow"),
        build_classic_case("04_heated_cavity"),
        build_classic_case("05_tower_district"),
        build_classic_case("06_roof_lantern"),
    ]


def build_all_umcf_tutorials():
    paths = []
    for name in (
        "01_streetCanyon_CFD",
        "02_streetCanyon_CFDHAM",
        "03_streetCanyon_CFDHAM_grass",
        "04_streetCanyon_CFDHAM_veg",
    ):
        paths.append(build_umcf_street_canyon(name))
    for name in (
        "05_windAroundBuildings_CFDHAM",
        "06_windAroundBuildings_CFDHAM_veg",
    ):
        paths.append(build_umcf_district(name))
    return paths


# ---------------------------------------------------------------------------
# 4. Carbonfly Official 13 Examples Alignment (01a..09)
# ---------------------------------------------------------------------------

_IAQ_STD_ITEMS = [
    ("EN 16798-1 (EU)", '"EN"'),
    ("LEHB (DE)", '"LEHB"'),
    ("SS 554 (SG)", '"SS"'),
    ("HK EPD", '"HK"'),
    ("UBA (DE)", '"UBA"'),
    ("DOSH (MY)", '"DOSH"'),
    ("NBR (BR)", '"NBR"'),
]


def _cf_room_walls_with_cutouts(
    b, lx, ly, lz, cutout_face, holes_uv, x0=520, y0=120, edge_touching=False, create_hole_surfaces=True,
):
    """Build a watertight 6-face room [0..lx]x[0..ly]x[0..lz] with non-overlapping cutouts.

    cutout_face: 'ceiling' (z=lz) or 'south' (y=0).
    Returns (walls_merge, hole_srfs, room_env_box).
    """
    env_box = b.domain_box(0, lx, 0, ly, 0, lz, x0 - 40, y0, nick="Room Envelope", preview=False)
    xs = "0 To {}".format(lx)
    ys = "0 To {}".format(ly)
    zs = "0 To {}".format(lz)

    # 5 intact walls + 1 wall with clean cutout(s)
    srfs = []
    srfs.append(b.planar_rect_surface("XY Plane", (0, 0, 0), xs, ys, x0, y0 + 130, nick="Floor", preview=True))
    srfs.append(b.planar_rect_surface("YZ Plane", (0, 0, 0), ys, zs, x0, y0 + 250, nick="West Wall", preview=True))
    srfs.append(b.planar_rect_surface("YZ Plane", (lx, 0, 0), ys, zs, x0, y0 + 370, nick="East Wall", preview=True))
    srfs.append(b.planar_rect_surface("XZ Plane", (0, ly, 0), xs, zs, x0, y0 + 490, nick="North Wall", preview=True))

    if cutout_face == "ceiling":
        srfs.append(b.planar_rect_surface("XZ Plane", (0, 0, 0), xs, zs, x0, y0 + 610, nick="South Wall", preview=True))
        cut_wall, hole_srfs = b.cutout_planar_surface(
            "XY Plane", (0, 0, lz), xs, ys, holes_uv, x0 + 220, y0 + 760,
            nick="Ceiling (Cutout)", edge_touching=edge_touching, preview=True,
            create_hole_surfaces=create_hole_surfaces,
        )
    elif cutout_face == "south":
        srfs.append(b.planar_rect_surface("XY Plane", (0, 0, lz), xs, ys, x0, y0 + 610, nick="Ceiling", preview=True))
        cut_wall, hole_srfs = b.cutout_planar_surface(
            "XZ Plane", (0, 0, 0), xs, zs, holes_uv, x0 + 220, y0 + 760,
            nick="South Wall (Cutout)", edge_touching=edge_touching, preview=True,
            create_hole_surfaces=create_hole_surfaces,
        )
    else:
        raise ValueError("Unsupported cutout_face: " + str(cutout_face))

    srfs.append(cut_wall)
    walls_m = b.merge_comp(x0 + 480, y0 + 420, len(srfs), nick="Room Walls")
    for idx, s in enumerate(srfs):
        b.wire(s, walls_m, idx, "S")
    return walls_m, hole_srfs, env_box


def _cf_attach_mesh_solve_post(
    b,
    *,
    case_id,
    faces_src,
    faces_port,
    domain_room,
    cell_size,
    loc_in_mesh_xyz,
    sim_mode,
    amb_co2_ppm,
    amb_temp_c,
    end_time,
    delta_t,
    write_int,
    probe_spec,
    block_mesh_override=None,
    refinement_src=None,
    gagge_cfg=None,
    sleep_gagge_cfg=None,
    slice_slider_axis=None,
    slice_slider_cfg=None,
):
    """Attach Stages 2..5 (Mesh/Model/CFProps -> Validate/Run/CheckMesh -> Post/IAQ/Gagge -> LB Preview)."""
    is_transient = (sim_mode == "transient")

    # Stage 2: Mesh, Model & Carbonfly Properties
    b.begin_stage(
        "2 :: 网格设置、BF Model 与 Carbonfly 物理配置",
        "构建贴体 snappyHexMesh 背景网格，组装 BF Model 并挂载 Carbonfly 多组分（air+CO2）与 P1 辐射属性；\n"
        "左侧 BF Visualize by BC 可在未运行求解前直接预览全部边界类型。",
        color_key="mesh",
    )
    lx, ly, lz = loc_in_mesh_xyz
    loc_pt = b.point_3d(lx, ly, lz, 200, 340, nick="Inside Point")

    if block_mesh_override is not None:
        bmin_s, bmax_s, bcs_s = block_mesh_override
        bm_min = b.point_3d(*bmin_s, 200, 120, nick="Box Min")
        bm_max = b.point_3d(*bmax_s, 200, 230, nick="Box Max")
        bm = b.comp("BF BlockMesh Settings", 480, 170)
        b.wire(bm_min, bm, "_min_pt")
        b.wire(bm_max, bm, "_max_pt")
        b.attach_inputs(bm, [("_cell_size_", b.panel(str(bcs_s), 360, 205))])

        snappy = b.comp("BF SnappyHexMesh Settings", 820, 220)
        b.wire(bm, snappy, "block_mesh_", "block_mesh")
        b.wire(loc_pt, snappy, "loc_in_mesh_")
        b.attach_inputs(snappy, [("_n_procs_", b.panel("4", 660, 310))])
        mesh_src, mesh_port = snappy, "mesh_settings"
    else:
        am = b.comp("BF Auto Mesh", 480, 200)
        b.wire(domain_room, am, "_domain", "room", faint=True)
        b.wire(loc_pt, am, "loc_in_mesh_")
        b.attach_inputs(am, [("cell_size_", b.panel(str(cell_size), 340, 200))])

        snappy = b.comp("BF SnappyHexMesh Settings", 820, 200)
        b.wire(am, snappy, "block_mesh_", "block_mesh")
        b.wire(am, snappy, "loc_in_mesh_", "loc_in_mesh")
        b.attach_inputs(snappy, [("_n_procs_", b.panel("4", 660, 300))])
        mesh_src, mesh_port = snappy, "mesh_settings"

    mdl = b.comp("BF Model", 1180, 220)
    b.wire(faces_src, mdl, "faces_", faces_port, faint=True)
    b.flatten(mdl, "faces_")
    b.wire(mesh_src, mdl, "mesh_settings_", mesh_port)
    if refinement_src is not None:
        b.wire(refinement_src, mdl, "refinements_", "refinement", faint=True)
    b.attach_inputs(mdl, [
        ("_study_type_", b.panel("indoor", 1020, 270)),
        ("_name_", b.panel(case_id, 980, 310)),
    ])

    cf_props = b.comp("BF Carbonfly Properties", 1560, 220)
    b.wire(mdl, cf_props, "_model", "model")
    b.attach_inputs(cf_props, [
        ("_sim_mode_", b.panel(sim_mode, 1380, 120)),
        ("_amb_co2_ppm_", b.panel(str(amb_co2_ppm), 1380, 155)),
        ("_amb_temp_c_", b.panel(str(amb_temp_c), 1380, 190)),
        ("_radiation_", b.toggle("P1 Radiation", True, 1380, 225)),
        ("_turbulence_", b.panel("RNGkEpsilon", 1360, 260)),
        ("_end_time_", b.slider("End Time", end_time, 10, max(5000, int(end_time * 2)), 0, 1300, 300)),
        ("_delta_t_", b.panel(str(delta_t), 1380, 345)),
        ("_write_int_", b.panel(str(write_int), 1380, 380)),
    ])

    viz_bc = b.comp("BF Visualize by BC", 1560, 480)
    b.wire(mdl, viz_bc, "_bf_objs", "model", faint=True)
    b.end_stage()

    # Stage 3: Validate, Run Carbonfly & Mesh QA
    b.begin_stage(
        "3 :: 模型校验、WSL2 Carbonfly 求解与网格检查",
        "打开文件时默认仅启用 Validate Model；实算时先确认 WSL2 OF13 就绪，再将 Write Case 与 Run Solver 设为 True（或 2 静默运行）。",
        color_key="solve",
    )
    val = b.comp("BF Validate Model", 280, 120)
    b.wire(cf_props, val, "_model", "model", faint=True)
    b.attach_inputs(val, [("_validate", b.toggle("Validate", True, 120, 155))])
    b.attach_report(val, nick="Validation", width=250, height=96)

    run_cf = b.comp("BF Run Carbonfly", 280, 320)
    b.wire(cf_props, run_cf, "_model", "model", faint=True)
    b.attach_inputs(run_cf, [
        ("_run_mesh_", b.toggle("Run Mesh", True, 110, 305)),
        ("_stage_", b.toggle("Stage ext4", True, 110, 340)),
        ("_write", b.toggle("Write Case", False, 110, 375)),
        ("run_", b.toggle("Run Solver", False, 110, 410)),
    ])
    b.attach_report(run_cf, nick="Solver Report", width=260, height=110)

    chk = b.comp("BF Check Mesh", 280, 560)
    b.wire(run_cf, chk, "_case_dir", "case_dir", faint=True)
    b.attach_inputs(chk, [("_run", b.toggle("Check Mesh", False, 110, 600))])
    b.attach_report(chk, nick="Mesh Quality", width=250, height=96)

    ld_msh = b.comp("BF Load Mesh", 820, 560)
    b.wire(run_cf, ld_msh, "_case_dir", "case_dir", faint=True)
    b.attach_inputs(ld_msh, [("_load", b.toggle("Load Mesh", False, 660, 600))])
    b.end_stage()

    # Stage 4: Decoupled Post-Process, 7-Standard IAQ & Gagge Two-Node Comfort
    b.begin_stage(
        "4 :: 解耦后处理、7 国 IAQ 分级与 Gagge 双节点舒适度",
        "求解完成后启用 Run Post，按需采样空间切片（修改切片位置或 IAQ 标准无需重算 CFD）；\n"
        "CO2 场为 OpenFOAM multicomponentFluid 组分质量分数，由 BF Carbonfly IAQ Comfort 统一换算为 ppmv。",
        color_key="post",
    )
    x_org, y_org, z_org, sx, sy, u_cnt, v_cnt, plane_type = probe_spec
    probe_mesh = _plane_probe_mesh(
        b, x_org, y_org, z_org, sx, sy, u_cnt, v_cnt, plane_type, 220, 200,
        slider_axis=slice_slider_axis, slider_cfg=slice_slider_cfg,
    )

    pg = b.comp("BF Post Probe Grid", 1120, 200)
    b.wire(probe_mesh, pg, "_geo", "M")
    b.attach_inputs(pg, [
        ("_name_", b.panel("cf_slice", 960, 215)),
        ("_fields_", b.panel("CO2\nT\nU", 960, 260, width=82, height=74)),
    ])

    if is_transient:
        runner = b.comp("BF Probe Series", 1480, 200)
        b.wire(run_cf, runner, "_case_dir", "solution", faint=True)
        b.wire(pg, runner, "_probe_cloud", "probe_cloud")
        b.attach_inputs(runner, [("run_", b.toggle("Run Post", False, 1320, 260))])

        pick = b.comp("List Item", 1820, 200, nick="Time Frame")
        b.wire(runner, pick, "L", "results")
        b.attach_inputs(pick, [("i", b.slider("Frame Index", 0, 0, 60, 0, 1620, 235))])
        res_src, res_port = pick, "i"
        lx_post = 2220
    else:
        runner = b.comp("BF Run PostProcess", 1480, 200)
        b.wire(run_cf, runner, "_case_dir", "solution", faint=True)
        b.wire(pg, runner, "samplers_", "probe_cloud")
        b.attach_inputs(runner, [("_run", b.toggle("Run Post", False, 1320, 260))])
        res_src, res_port = runner, "result_json"
        lx_post = 1920

    # Branch A: Physical CFD field loader (CO2 / T_C / U + velocity arrows)
    field_vl = b.value_list(
        "CFD Field",
        [("CO2 (mass frac)", '"CO2"'), ("Air Temp (C)", '"T_C"'), ("Velocity (U)", '"U"')],
        0, lx_post - 240, 150,
    )
    ld_res = b.comp("BF Load Probe Result", lx_post, 150)
    b.wire(res_src, ld_res, "_probe_result", res_port)
    b.attach_inputs(ld_res, [
        ("_field_", field_vl),
        ("vector_scale_", b.slider("Arrow Scale", 0.0, 0.0, 1.0, 2, lx_post - 240, 215)),
        ("color_mode_", b.panel("1", lx_post - 190, 260)),
    ])

    # Branch B: Carbonfly IAQ (7 standards) + Gagge two-node comfort (awake)
    g = gagge_cfg or {"met": 1.2, "clo": 0.5, "rh": 50.0, "position": "sitting"}
    iaq_vl = b.value_list("IAQ Standard", _IAQ_STD_ITEMS, 0, lx_post - 240, 420)
    iaq_comp = b.comp("BF Carbonfly IAQ Comfort", lx_post, 460, nick="IAQ & Gagge")
    b.wire(res_src, iaq_comp, "_probe_result", res_port, faint=True)
    b.attach_inputs(iaq_comp, [
        ("_iaq_std_", iaq_vl),
        ("_outdoor_co2_", b.panel("400", lx_post - 190, 465)),
        ("_rh_", b.panel(str(g.get("rh", 50.0)), lx_post - 190, 500)),
        ("_met_", b.panel(str(g.get("met", 1.2)), lx_post - 190, 535)),
        ("_clo_", b.panel(str(g.get("clo", 0.5)), lx_post - 190, 570)),
        ("_position_", b.panel(str(g.get("position", "sitting")), lx_post - 190, 605)),
        ("co2_unit_", b.panel("mass_fraction", lx_post - 220, 640)),
    ])
    b.attach_report(iaq_comp, nick="IAQ / Gagge Summary", width=270, height=110)

    sleep_comp = None
    if sleep_gagge_cfg is not None:
        sg = sleep_gagge_cfg
        sleep_comp = b.comp("BF Carbonfly IAQ Comfort", lx_post, 780, nick="Gagge Sleep")
        b.wire(res_src, sleep_comp, "_probe_result", res_port, faint=True)
        b.attach_inputs(sleep_comp, [
            ("_iaq_std_", b.panel("EN", lx_post - 190, 745)),
            ("_outdoor_co2_", b.panel("400", lx_post - 190, 780)),
            ("_rh_", b.panel(str(sg.get("rh", 50.0)), lx_post - 190, 815)),
            ("_clo_", b.panel(str(sg.get("clo", 0.5)), lx_post - 190, 850)),
            ("_position_", b.panel("sleeping", lx_post - 190, 885)),
            ("_quilt_cm_", b.slider("Quilt (cm)", sg.get("quilt_cm", 3.0), 0.5, 8.0, 1, lx_post - 240, 920)),
            ("co2_unit_", b.panel("mass_fraction", lx_post - 220, 965)),
        ])
        b.attach_report(sleep_comp, nick="Gagge Sleep Summary", width=270, height=110)
    b.end_stage()

    # Stage 5: Ladybug Tools Visualization
    b.begin_stage(
        "5 :: Ladybug Tools 空间可视化",
        "默认显示 0（Model BCs 边界条件着色）；求解并后处理完成后可切换至 1（物理场切片）或 2（CO₂ ppm / Gagge 热舒适）"
        + (" 或 3（睡眠 Gagge 热舒适）。" if sleep_comp is not None else "。"),
        color_key="preview",
    )
    cr = b.comp("LB Color Range", 240, 380)
    b.attach_inputs(cr, [("_index_", b.panel("0", 140, 380))])
    lp = b.comp("LB Legend Parameters", 480, 380)
    b.wire(cr, lp, "colors_", "colors")
    b.wire(lp, ld_res, "legend_par_", "leg_par", faint=True)
    b.wire(lp, iaq_comp, "legend_par_", "leg_par", faint=True)
    if sleep_comp is not None:
        b.wire(lp, sleep_comp, "legend_par_", "leg_par", faint=True)

    layer_items = [
        ("0: Model BCs", "0"),
        ("1: CFD Slice (CO2/T/U)", "1"),
        ("2: Carbonfly IAQ / Gagge", "2"),
    ]
    if sleep_comp is not None:
        layer_items.append(("3: Gagge Sleep (Yan 2022)", "3"))
    layer_vl = b.value_list("Preview Layer", layer_items, 0, 200, 170)

    sf = b.stream_filter(520, 200, n_streams=len(layer_items), nick="Layer")
    b.wire(layer_vl, sf, "G")
    b.wire(viz_bc, sf, "0", "vis_set", faint=True)
    b.wire(ld_res, sf, "1", "vis_set", faint=True)
    b.wire(iaq_comp, sf, "2", "vis_set", faint=True)
    if sleep_comp is not None:
        b.wire(sleep_comp, sf, "3", "vis_set", faint=True)

    ds_vl = b.value_list(
        "IAQ / Comfort Metric",
        [("CO2 (ppm)", "0"), ("SET (C)", "1"), ("PMV (Gagge)", "2"), ("T_skin (C)", "3"), ("T_core (C)", "4")],
        0, 620, 380,
    )
    vis = b.comp("LB Preview VisualizationSet", 880, 220)
    b.wire(sf, vis, "_vis_set", "S")
    b.wire(ds_vl, vis, "data_set_")
    b.end_stage()


def build_carbonfly_01(variant):
    """01a (transient) and 01b (steady-state): Simple mechanically ventilated mixing room + heated cube."""
    is_transient = (variant == "01a_simple_mech_vent_transient")
    heading = (
        "Carbonfly 官方案例对齐 01a · 机械通风混合室（瞬态 0–300 s）"
        if is_transient
        else "Carbonfly 官方案例对齐 01b · 机械通风混合室（稳态 2000 步）"
    )
    summary = (
        "对齐 RWTH-E3D/carbonfly 官方示例 {}：3×3×3 m 房间、顶部送风（0.5 m/s, 10 °C, 400 ppm）与回风口、"
        "中央 0.9 m 高温热体（31.85 °C），初始场 26.85 °C / 1000 ppm，全程采用原生 GH + Butterfly-Next + Ladybug Tools 组件。"
    ).format(variant)
    b = CanvasBuilder(heading, summary)

    b.begin_stage(
        "1 :: 原生参数化房间、顶部送回风与中央热体",
        "天花板经原生 Boundary Surfaces 精确开洞，与送回风口 0 重叠；中央高温体（31.85 °C）驱动浮力羽流。",
        color_key="geo",
    )
    walls_m, [in_srf, out_srf], env_box = _cf_room_walls_with_cutouts(
        b, 3.0, 3.0, 3.0, "ceiling",
        [("Inlet Patch", "1.5 To 2.1", "0.3 To 0.9"), ("Outlet Patch", "1.5 To 2.1", "1.8 To 2.4")],
    )
    rm_env = b.comp("BF Room", 1040, 120, nick="Mesh Envelope")
    b.wire(env_box, rm_env, "_geo")
    b.attach_inputs(rm_env, [("_name_", b.panel("room_env", 890, 155))])

    bc_wall = b.comp("BF Wall", 1060, 380, nick="Wall 22C")
    b.attach_inputs(bc_wall, [("temperature_c_", b.slider("Wall T (C)", 22.0, 15.0, 30.0, 1, 840, 380))])
    f_wall = b.comp("BF Face", 1360, 380, nick="wall")
    b.wire(walls_m, f_wall, "_geo", "R")
    b.wire(bc_wall, f_wall, "_bc_", "bc")
    b.attach_inputs(f_wall, [
        ("_name_", b.panel("wall", 1220, 355)),
        ("_refine_min_", b.panel("1", 1220, 410)),
        ("_refine_max_", b.panel("2", 1220, 445)),
    ])

    # Ceiling supply inlet (0, 0, -0.5) m/s, 10 C, 400 ppm
    vec_in = b.comp("Unit Z", 1000, 620, nick="Supply U")
    b.attach_inputs(vec_in, [("F", b.slider("U_in (m/s)", -0.5, -2.0, -0.05, 2, 760, 620))], gap_x=38.0)
    bc_in = b.comp("BF HVAC Inlet", 1220, 620, nick="Supply BC")
    b.wire(vec_in, bc_in, "_velocity_", "V")
    b.attach_inputs(bc_in, [
        ("_role_", b.panel("supply", 1080, 560)),
        ("_supply_temp_c_", b.slider("Supply T (C)", 10.0, 5.0, 26.0, 1, 880, 670)),
        ("co2_ppm_", b.panel("400", 1080, 720)),
    ])
    f_in = b.comp("BF Face", 1540, 620, nick="inlet")
    b.wire(in_srf, f_in, "_geo", "S", faint=True)
    b.wire(bc_in, f_in, "_bc_", "bc")
    b.attach_inputs(f_in, [
        ("_name_", b.panel("inlet", 1400, 595)),
        ("_type_", b.panel("Inlet", 1400, 630)),
        ("_refine_min_", b.panel("2", 1400, 665)),
        ("_refine_max_", b.panel("3", 1400, 700)),
    ])

    # Ceiling exhaust outlet
    bc_out = b.comp("BF HVAC Inlet", 1220, 880, nick="Return BC")
    b.attach_inputs(bc_out, [("_role_", b.panel("return", 1080, 880))])
    f_out = b.comp("BF Face", 1540, 880, nick="outlet")
    b.wire(out_srf, f_out, "_geo", "S", faint=True)
    b.wire(bc_out, f_out, "_bc_", "bc")
    b.attach_inputs(f_out, [
        ("_name_", b.panel("outlet", 1400, 855)),
        ("_type_", b.panel("Outlet", 1400, 890)),
        ("_refine_min_", b.panel("2", 1400, 925)),
        ("_refine_max_", b.panel("3", 1400, 960)),
    ])

    # Central heated solid cube [1.05..1.95]^3, T = 31.85 C (305 K)
    body_box = b.domain_box(1.05, 1.95, 1.05, 1.95, 1.05, 1.95, 1020, 1120, nick="Heated Cube", preview=True)
    bc_body = b.comp("BF Wall", 1260, 1180, nick="Body 31.85C")
    b.attach_inputs(bc_body, [("temperature_c_", b.slider("Body T (C)", 31.85, 25.0, 45.0, 2, 1000, 1220))])
    f_body = b.comp("BF Face", 1540, 1120, nick="body")
    b.wire(body_box, f_body, "_geo")
    b.wire(bc_body, f_body, "_bc_", "bc")
    b.attach_inputs(f_body, [
        ("_name_", b.panel("body", 1400, 1095)),
        ("_refine_min_", b.panel("2", 1400, 1140)),
        ("_refine_max_", b.panel("3", 1400, 1175)),
        ("_as_mesh_", b.toggle("Single Patch", True, 1380, 1215)),
    ])

    faces_m = b.merge_comp(1820, 700, 4, nick="All Faces")
    b.wire(f_wall, faces_m, 0, "faces")
    b.wire(f_in, faces_m, 1, "faces")
    b.wire(f_out, faces_m, 2, "faces")
    b.wire(f_body, faces_m, 3, "faces")
    b.end_stage()

    _cf_attach_mesh_solve_post(
        b,
        case_id=variant,
        faces_src=faces_m,
        faces_port="R",
        domain_room=rm_env,
        cell_size=0.25,
        loc_in_mesh_xyz=("0.597", "1.5", "1.5"),
        sim_mode="transient" if is_transient else "steady",
        amb_co2_ppm=1000.0,
        amb_temp_c=26.85,
        end_time=300 if is_transient else 2000,
        delta_t=0.05 if is_transient else 1.0,
        write_int=5 if is_transient else 100,
        probe_spec=("1.5", "0.0", "0.0", "3.0", "3.0", "24", "24", "YZ Plane"),
        slice_slider_axis="X",
        slice_slider_cfg=("Slice X (m)", 1.5, 0.2, 2.8, 2),
    )
    return b.save(EXAMPLES / "carbonfly" / "{}.gh".format(variant))


def build_carbonfly_02(variant):
    """02a (transient) and 02b (steady-state): Mechanically ventilated room + LOD0 Manikin."""
    is_transient = (variant == "02a_simple_mech_vent_human_lod0_transient")
    heading = (
        "Carbonfly 官方案例对齐 02a · 机械通风 + LOD0 人体模型（瞬态 0–300 s）"
        if is_transient
        else "Carbonfly 官方案例对齐 02b · 机械通风 + LOD0 人体模型（稳态 2000 步）"
    )
    summary = (
        "对齐 RWTH-E3D/carbonfly 官方示例 {}：3.5×3.5×3 m 房间、顶部送风（0.2 m/s, 20 °C, 400 ppm）与回风口、"
        "BF Carbonfly Manikin 参数化 LOD0 人体（34.7 °C 体表、7.2 L/min 呼气、36 °C、46000 ppm CO₂）。"
    ).format(variant)
    b = CanvasBuilder(heading, summary)

    b.begin_stage(
        "1 :: 原生房间、顶部送回风与 LOD0 人体（BF Carbonfly Manikin）",
        "使用 BF Carbonfly Manikin 自动生成 9 面水密躯干 + 嘴部呼吸补丁并计算 Du Bois BSA 与质量守恒呼气风速。",
        color_key="geo",
    )
    walls_m, [in_srf, out_srf], env_box = _cf_room_walls_with_cutouts(
        b, 3.5, 3.5, 3.0, "ceiling",
        [("Inlet Patch", "1.75 To 2.45", "0.35 To 1.05"), ("Outlet Patch", "1.75 To 2.45", "2.10 To 2.80")],
    )
    rm_env = b.comp("BF Room", 1040, 120, nick="Mesh Envelope")
    b.wire(env_box, rm_env, "_geo")
    b.attach_inputs(rm_env, [("_name_", b.panel("room_env", 890, 155))])

    bc_wall = b.comp("BF Wall", 1060, 380, nick="Wall 22C")
    b.attach_inputs(bc_wall, [("temperature_c_", b.panel("22.0", 940, 380))])
    f_wall = b.comp("BF Face", 1360, 380, nick="wall")
    b.wire(walls_m, f_wall, "_geo", "R")
    b.wire(bc_wall, f_wall, "_bc_", "bc")
    b.attach_inputs(f_wall, [
        ("_name_", b.panel("wall", 1220, 355)),
        ("_refine_min_", b.panel("1", 1220, 410)),
        ("_refine_max_", b.panel("2", 1220, 445)),
    ])

    vec_in = b.comp("Unit Z", 1000, 620, nick="Supply U")
    b.attach_inputs(vec_in, [("F", b.slider("U_in (m/s)", -0.2, -1.5, -0.05, 2, 760, 620))], gap_x=38.0)
    bc_in = b.comp("BF HVAC Inlet", 1220, 620, nick="Supply BC")
    b.wire(vec_in, bc_in, "_velocity_", "V")
    b.attach_inputs(bc_in, [
        ("_role_", b.panel("supply", 1080, 560)),
        ("_supply_temp_c_", b.panel("20.0", 1080, 650)),
        ("co2_ppm_", b.panel("400", 1080, 690)),
    ])
    f_in = b.comp("BF Face", 1540, 620, nick="inlet")
    b.wire(in_srf, f_in, "_geo", "S", faint=True)
    b.wire(bc_in, f_in, "_bc_", "bc")
    b.attach_inputs(f_in, [
        ("_name_", b.panel("inlet", 1400, 595)),
        ("_type_", b.panel("Inlet", 1400, 630)),
        ("_refine_min_", b.panel("2", 1400, 665)),
        ("_refine_max_", b.panel("3", 1400, 700)),
    ])

    bc_out = b.comp("BF HVAC Inlet", 1220, 860, nick="Return BC")
    b.attach_inputs(bc_out, [("_role_", b.panel("return", 1080, 860))])
    f_out = b.comp("BF Face", 1540, 860, nick="outlet")
    b.wire(out_srf, f_out, "_geo", "S", faint=True)
    b.wire(bc_out, f_out, "_bc_", "bc")
    b.attach_inputs(f_out, [
        ("_name_", b.panel("outlet", 1400, 835)),
        ("_type_", b.panel("Outlet", 1400, 870)),
        ("_refine_min_", b.panel("2", 1400, 905)),
        ("_refine_max_", b.panel("3", 1400, 940)),
    ])

    # LOD0 Manikin centered at (2.0, 2.2, 0.2), facing -Y (180 deg)
    mk_pt = b.point_3d("2.0", "2.2", "0.2", 1120, 1120, nick="Occupant Base")
    mk = b.comp("BF Carbonfly Manikin", 1520, 1180, nick="LOD0 Manikin")
    b.wire(mk_pt, mk, "_base_pt_")
    b.attach_inputs(mk, [
        ("_name_", b.panel("occupant_1", 1320, 1080)),
        ("_width_", b.panel("0.34", 1320, 1115)),
        ("_height_", b.panel("1.08", 1320, 1150)),
        ("_stv_height_", b.panel("0.17", 1320, 1185)),
        ("_activity_", b.panel("heavy", 1320, 1220)),
        ("_breath_rate_", b.panel("7.2", 1320, 1255)),
        ("_mouth_scale_", b.panel("10.0", 1320, 1290)),
        ("_angle_", b.panel("180.0", 1320, 1325)),
        ("_body_temp_c_", b.panel("34.7", 1320, 1360)),
        ("_exhale_temp_c_", b.panel("36.0", 1320, 1395)),
        ("_exhale_co2_", b.panel("46000", 1320, 1430)),
        ("_transient_", b.toggle("Sinusoidal Breath", False, 1300, 1465)),
        ("_weight_kg_", b.panel("60.0", 1320, 1500)),
    ])

    faces_m = b.merge_comp(1860, 760, 4, nick="All Faces")
    b.wire(f_wall, faces_m, 0, "faces")
    b.wire(f_in, faces_m, 1, "faces")
    b.wire(f_out, faces_m, 2, "faces")
    b.wire(mk, faces_m, 3, "faces")
    b.end_stage()

    _cf_attach_mesh_solve_post(
        b,
        case_id=variant,
        faces_src=faces_m,
        faces_port="R",
        domain_room=rm_env,
        cell_size=0.28,
        loc_in_mesh_xyz=("0.597", "1.5", "1.5"),
        sim_mode="transient" if is_transient else "steady",
        amb_co2_ppm=1000.0,
        amb_temp_c=26.85,
        end_time=300 if is_transient else 2000,
        delta_t=0.05 if is_transient else 1.0,
        write_int=5 if is_transient else 100,
        probe_spec=("2.0", "0.0", "0.0", "3.5", "3.0", "24", "24", "YZ Plane"),
        slice_slider_axis="X",
        slice_slider_cfg=("Slice X (m)", 2.0, 0.2, 3.3, 2),
    )
    return b.save(EXAMPLES / "carbonfly" / "{}.gh".format(variant))


def build_carbonfly_03a():
    """03a: Naturally ventilated room + Dynamic Window (OpeningBC) + LOD0 Manikin (transient)."""
    variant = "03a_simple_nat_vent_human_lod0_transient"
    b = CanvasBuilder(
        "Carbonfly 官方案例对齐 03a · 自然通风动态开窗 + LOD0 人体（瞬态 0–300 s）",
        "对齐 RWTH-E3D/carbonfly 官方示例 03a：3.5×3.5×3 m 房间、南向双向动态开窗（OpeningBC: pressureInletOutletVelocity, "
        "室外 12 °C / 400 ppm）与室内 LOD0 人体，模拟浮力驱动单侧自然通风与 CO₂ 稀释。",
    )

    b.begin_stage(
        "1 :: 原生房间、动态开窗（OpeningBC）与 LOD0 人体",
        "南墙经 Boundary Surfaces 精确扣除 1.4×1.2 m 窗洞并赋予 OpeningBC（室外 12 °C / 400 ppm / 0 Pa 表压）。",
        color_key="geo",
    )
    walls_m, [win_srf], env_box = _cf_room_walls_with_cutouts(
        b, 3.5, 3.5, 3.0, "south",
        [("Dynamic Window", "1.2 To 2.6", "1.1 To 2.3")],
    )
    rm_env = b.comp("BF Room", 1040, 120, nick="Mesh Envelope")
    b.wire(env_box, rm_env, "_geo")
    b.attach_inputs(rm_env, [("_name_", b.panel("room_env", 890, 155))])

    bc_wall = b.comp("BF Wall", 1060, 380, nick="Wall 22C")
    b.attach_inputs(bc_wall, [("temperature_c_", b.panel("22.0", 940, 380))])
    f_wall = b.comp("BF Face", 1360, 380, nick="wall")
    b.wire(walls_m, f_wall, "_geo", "R")
    b.wire(bc_wall, f_wall, "_bc_", "bc")
    b.attach_inputs(f_wall, [
        ("_name_", b.panel("wall", 1220, 355)),
        ("_refine_min_", b.panel("1", 1220, 410)),
        ("_refine_max_", b.panel("2", 1220, 445)),
    ])

    # Dynamic Window (OpeningBC)
    bc_win = b.comp("BF Boundary Condition", 1220, 660, nick="Dynamic Window BC")
    b.attach_inputs(bc_win, [
        ("_bc_type_", b.panel("OpeningBC", 1040, 600)),
        ("temperature_c_", b.slider("Outdoor T (C)", 12.0, 0.0, 26.0, 1, 860, 645)),
        ("pressure_", b.panel("0.0", 1060, 695)),
        ("co2_ppm_", b.panel("400", 1060, 730)),
    ])
    f_win = b.comp("BF Face", 1540, 660, nick="window")
    b.wire(win_srf, f_win, "_geo", "S", faint=True)
    b.wire(bc_win, f_win, "_bc_", "bc")
    b.attach_inputs(f_win, [
        ("_name_", b.panel("window", 1400, 635)),
        ("_type_", b.panel("Opening", 1400, 670)),
        ("_refine_min_", b.panel("2", 1400, 705)),
        ("_refine_max_", b.panel("3", 1400, 740)),
    ])

    # LOD0 Manikin
    mk_pt = b.point_3d("2.0", "2.2", "0.2", 1120, 960, nick="Occupant Base")
    mk = b.comp("BF Carbonfly Manikin", 1520, 1020, nick="LOD0 Manikin")
    b.wire(mk_pt, mk, "_base_pt_")
    b.attach_inputs(mk, [
        ("_name_", b.panel("occupant_1", 1320, 920)),
        ("_width_", b.panel("0.34", 1320, 955)),
        ("_height_", b.panel("1.08", 1320, 990)),
        ("_stv_height_", b.panel("0.17", 1320, 1025)),
        ("_activity_", b.panel("heavy", 1320, 1060)),
        ("_breath_rate_", b.panel("7.2", 1320, 1095)),
        ("_mouth_scale_", b.panel("10.0", 1320, 1130)),
        ("_angle_", b.panel("180.0", 1320, 1165)),
        ("_body_temp_c_", b.panel("34.7", 1320, 1200)),
        ("_exhale_temp_c_", b.panel("36.0", 1320, 1235)),
        ("_exhale_co2_", b.panel("46000", 1320, 1270)),
        ("_transient_", b.toggle("Sinusoidal Breath", False, 1300, 1305)),
        ("_weight_kg_", b.panel("60.0", 1320, 1340)),
    ])

    faces_m = b.merge_comp(1860, 680, 3, nick="All Faces")
    b.wire(f_wall, faces_m, 0, "faces")
    b.wire(f_win, faces_m, 1, "faces")
    b.wire(mk, faces_m, 2, "faces")
    b.end_stage()

    _cf_attach_mesh_solve_post(
        b,
        case_id=variant,
        faces_src=faces_m,
        faces_port="R",
        domain_room=rm_env,
        cell_size=0.28,
        loc_in_mesh_xyz=("0.6", "2.1", "1.5"),
        sim_mode="transient",
        amb_co2_ppm=1000.0,
        amb_temp_c=26.85,
        end_time=300,
        delta_t=0.05,
        write_int=5,
        probe_spec=("2.0", "0.0", "0.0", "3.5", "3.0", "24", "24", "YZ Plane"),
        slice_slider_axis="X",
        slice_slider_cfg=("Slice X (m)", 2.0, 0.2, 3.3, 2),
    )
    return b.save(EXAMPLES / "carbonfly" / "{}.gh".format(variant))


def build_carbonfly_03b():
    """03b: Naturally ventilated room + simplified two-patch split window + LOD0 Manikin (steady)."""
    variant = "03b_simple_nat_vent_human_lod0_steadystate"
    b = CanvasBuilder(
        "Carbonfly 官方案例对齐 03b · 自然通风双分区简化窗 + LOD0 人体（稳态 5000 步）",
        "对齐 RWTH-E3D/carbonfly 官方示例 03b：将南向窗户划分为下部进风（window_bottom, 0.01 m/s, 12 °C, 400 ppm）"
        "与上部排风（window_top, PressureOutlet），在稳态下高效估算冷空气下沉、热羽流上排的单侧自然通风分布。",
    )

    b.begin_stage(
        "1 :: 原生房间、上下双分区窗口与 LOD0 人体",
        "南墙扣除完整窗洞 [1.2..2.6]×[1.1..2.3]，独立构造 window_bottom [1.1..1.94]（进风）与 window_top [1.94..2.3]（排风）。",
        color_key="geo",
    )
    walls_m, _, env_box = _cf_room_walls_with_cutouts(
        b, 3.5, 3.5, 3.0, "south",
        [("Window Hole", "1.2 To 2.6", "1.1 To 2.3")],
        create_hole_surfaces=False,
    )
    rm_env = b.comp("BF Room", 1040, 120, nick="Mesh Envelope")
    b.wire(env_box, rm_env, "_geo")
    b.attach_inputs(rm_env, [("_name_", b.panel("room_env", 890, 155))])

    bc_wall = b.comp("BF Wall", 1060, 380, nick="Wall 22C")
    b.attach_inputs(bc_wall, [("temperature_c_", b.panel("22.0", 940, 380))])
    f_wall = b.comp("BF Face", 1360, 380, nick="wall")
    b.wire(walls_m, f_wall, "_geo", "R")
    b.wire(bc_wall, f_wall, "_bc_", "bc")
    b.attach_inputs(f_wall, [
        ("_name_", b.panel("wall", 1220, 355)),
        ("_refine_min_", b.panel("1", 1220, 410)),
        ("_refine_max_", b.panel("2", 1220, 445)),
    ])

    # Two split window patches on y=0: bottom inlet (z 1.1..1.94) + top outlet (z 1.94..2.3)
    win_bot_srf = b.planar_rect_surface("XZ Plane", (0, 0, 0), "1.2 To 2.6", "1.1 To 1.94", 1180, 600, nick="Window Bottom", preview=True)
    vec_wb = b.comp("Unit Y", 1000, 720, nick="Inflow U")
    b.attach_inputs(vec_wb, [("F", b.slider("U_win (m/s)", 0.01, 0.005, 0.5, 3, 760, 720))], gap_x=38.0)
    bc_wb = b.comp("BF HVAC Inlet", 1240, 720, nick="Win Bottom BC")
    b.wire(vec_wb, bc_wb, "_velocity_", "V")
    b.attach_inputs(bc_wb, [
        ("_role_", b.panel("supply", 1100, 670)),
        ("_supply_temp_c_", b.slider("Outdoor T (C)", 12.0, 0.0, 26.0, 1, 880, 770)),
        ("co2_ppm_", b.panel("400", 1100, 815)),
    ])
    f_wb = b.comp("BF Face", 1560, 640, nick="window_bottom")
    b.wire(win_bot_srf, f_wb, "_geo", "S")
    b.wire(bc_wb, f_wb, "_bc_", "bc")
    b.attach_inputs(f_wb, [
        ("_name_", b.panel("window_bottom", 1400, 610)),
        ("_type_", b.panel("Inlet", 1420, 645)),
        ("_refine_min_", b.panel("2", 1420, 680)),
        ("_refine_max_", b.panel("3", 1420, 715)),
    ])

    win_top_srf = b.planar_rect_surface("XZ Plane", (0, 0, 0), "1.2 To 2.6", "1.94 To 2.3", 1180, 920, nick="Window Top", preview=True)
    bc_wt = b.comp("BF Outlet", 1260, 1020, nick="Win Top BC")
    f_wt = b.comp("BF Face", 1560, 940, nick="window_top")
    b.wire(win_top_srf, f_wt, "_geo", "S")
    b.wire(bc_wt, f_wt, "_bc_", "bc")
    b.attach_inputs(f_wt, [
        ("_name_", b.panel("window_top", 1400, 910)),
        ("_type_", b.panel("Outlet", 1420, 945)),
        ("_refine_min_", b.panel("2", 1420, 980)),
        ("_refine_max_", b.panel("3", 1420, 1015)),
    ])

    # LOD0 Manikin
    mk_pt = b.point_3d("2.0", "2.2", "0.2", 1120, 1180, nick="Occupant Base")
    mk = b.comp("BF Carbonfly Manikin", 1540, 1240, nick="LOD0 Manikin")
    b.wire(mk_pt, mk, "_base_pt_")
    b.attach_inputs(mk, [
        ("_name_", b.panel("occupant_1", 1340, 1140)),
        ("_width_", b.panel("0.34", 1340, 1175)),
        ("_height_", b.panel("1.08", 1340, 1210)),
        ("_stv_height_", b.panel("0.17", 1340, 1245)),
        ("_activity_", b.panel("heavy", 1340, 1280)),
        ("_breath_rate_", b.panel("7.2", 1340, 1315)),
        ("_mouth_scale_", b.panel("10.0", 1340, 1350)),
        ("_angle_", b.panel("180.0", 1340, 1385)),
        ("_body_temp_c_", b.panel("34.7", 1340, 1420)),
        ("_exhale_temp_c_", b.panel("36.0", 1340, 1455)),
        ("_exhale_co2_", b.panel("46000", 1340, 1490)),
        ("_transient_", b.toggle("Sinusoidal Breath", False, 1320, 1525)),
        ("_weight_kg_", b.panel("60.0", 1340, 1560)),
    ])

    faces_m = b.merge_comp(1880, 780, 4, nick="All Faces")
    b.wire(f_wall, faces_m, 0, "faces")
    b.wire(f_wb, faces_m, 1, "faces")
    b.wire(f_wt, faces_m, 2, "faces")
    b.wire(mk, faces_m, 3, "faces")
    b.end_stage()

    _cf_attach_mesh_solve_post(
        b,
        case_id=variant,
        faces_src=faces_m,
        faces_port="R",
        domain_room=rm_env,
        cell_size=0.28,
        loc_in_mesh_xyz=("0.6", "2.1", "1.5"),
        sim_mode="steady",
        amb_co2_ppm=1000.0,
        amb_temp_c=26.85,
        end_time=5000,
        delta_t=1.0,
        write_int=100,
        probe_spec=("2.0", "0.0", "0.0", "3.5", "3.0", "24", "24", "YZ Plane"),
        slice_slider_axis="X",
        slice_slider_cfg=("Slice X (m)", 2.0, 0.2, 3.3, 2),
    )
    return b.save(EXAMPLES / "carbonfly" / "{}.gh".format(variant))


def build_carbonfly_03c():
    """03c: Single-side casement window + external outdoor bounding box + LOD0 Manikin."""
    variant = "03c_simple_nat_vent_human_lod0_boundingbox"
    b = CanvasBuilder(
        "Carbonfly 官方案例对齐 03c · 单侧平开窗 + 室外包围盒自然通风 + LOD0 人体",
        "对齐 RWTH-E3D/carbonfly 官方示例 03c（Wang et al. 2017）：7×14×7.5 m 室外流场包围盒（0.1 m/s 来流、12 °C、400 ppm）"
        "包裹 3.5×3.5×3 m 实体厚墙房间（带南窗洞口）、36° 开启单侧平开窗扇与室内 LOD0 人体，支持稳态或瞬态耦合分析。",
    )

    b.begin_stage(
        "1 :: 室外流场包围盒、厚墙开窗房间、36° 平开窗扇与 LOD0 人体",
        "外盒 6 面与 blockMesh 精确对齐（_select_snappy_surfaces 仅导出室内实体墙壳、平开窗扇与人体至 STL），\n"
        "并通过 BF Refinement Region 对房间与窗口区域局部 2 级加密，实现室内外空气经窗洞无缝连通。",
        color_key="geo",
    )
    # 1A. Outer bounding box faces: [-1.75..5.25] x [-7.0..7.0] x [0.0..7.5]
    bb_in_srf = b.planar_rect_surface("XZ Plane", (0, -7.0, 0), "-1.75 To 5.25", "0 To 7.5", 480, 120, nick="BBox Inlet", preview=False)
    vec_bb = b.comp("Unit Y", 700, 180, nick="Wind U")
    b.attach_inputs(vec_bb, [("F", b.slider("Wind (m/s)", 0.1, 0.02, 2.0, 2, 480, 190))], gap_x=38.0)
    bc_bb_in = b.comp("BF HVAC Inlet", 920, 160, nick="BBox In BC")
    b.wire(vec_bb, bc_bb_in, "_velocity_", "V")
    b.attach_inputs(bc_bb_in, [
        ("_role_", b.panel("supply", 780, 115)),
        ("_supply_temp_c_", b.panel("12.0", 780, 210)),
        ("co2_ppm_", b.panel("400", 780, 245)),
    ])
    f_bb_in = b.comp("BF Face", 1220, 140, nick="boundingBoxIn")
    b.wire(bb_in_srf, f_bb_in, "_geo", "S")
    b.wire(bc_bb_in, f_bb_in, "_bc_", "bc")
    b.attach_inputs(f_bb_in, [
        ("_name_", b.panel("boundingBoxIn", 1070, 120)),
        ("_type_", b.panel("Inlet", 1080, 155)),
    ])

    bb_out_srf = b.planar_rect_surface("XZ Plane", (0, 7.0, 0), "-1.75 To 5.25", "0 To 7.5", 480, 320, nick="BBox Outlet", preview=False)
    bc_bb_out = b.comp("BF Outlet", 920, 350, nick="BBox Out BC")
    f_bb_out = b.comp("BF Face", 1220, 320, nick="boundingBoxOut")
    b.wire(bb_out_srf, f_bb_out, "_geo", "S")
    b.wire(bc_bb_out, f_bb_out, "_bc_", "bc")
    b.attach_inputs(f_bb_out, [
        ("_name_", b.panel("boundingBoxOut", 1070, 300)),
        ("_type_", b.panel("Outlet", 1080, 335)),
    ])

    bb_w = b.planar_rect_surface("YZ Plane", (-1.75, 0, 0), "-7.0 To 7.0", "0 To 7.5", 480, 480, nick="BBox West", preview=False)
    bb_e = b.planar_rect_surface("YZ Plane", (5.25, 0, 0), "-7.0 To 7.0", "0 To 7.5", 480, 600, nick="BBox East", preview=False)
    bb_g = b.planar_rect_surface("XY Plane", (0, 0, 0.0), "-1.75 To 5.25", "-7.0 To 7.0", 480, 720, nick="BBox Ground", preview=False)
    bb_t = b.planar_rect_surface("XY Plane", (0, 0, 7.5), "-1.75 To 5.25", "-7.0 To 7.0", 480, 840, nick="BBox Top", preview=False)
    bb_walls_m = b.merge_comp(760, 660, 4, nick="BBox Sides")
    for idx, s in enumerate((bb_w, bb_e, bb_g, bb_t)):
        b.wire(s, bb_walls_m, idx, "S")
    bc_bb_wall = b.comp("BF Wall", 940, 720, nick="Outdoor 12C")
    b.attach_inputs(bc_bb_wall, [("temperature_c_", b.panel("12.0", 820, 720))])
    f_bb_walls = b.comp("BF Face", 1220, 660, nick="boundingBox")
    b.wire(bb_walls_m, f_bb_walls, "_geo", "R")
    b.wire(bc_bb_wall, f_bb_walls, "_bc_", "bc")
    b.attach_inputs(f_bb_walls, [("_name_", b.panel("boundingBox", 1070, 640))])

    # 1B. Thick architectural room shell (0.20 m walls) with punched south window opening (watertight solid)
    rm_outer = b.domain_box(-0.20, 3.70, -0.20, 3.70, 0.0, 3.20, 480, 1020, nick="Room Outer", preview=False)
    rm_inner = b.domain_box(0.0, 3.5, 0.0, 3.5, 0.20, 3.0, 480, 1180, nick="Room Interior", preview=False)
    win_cut = b.domain_box(1.2, 2.6, -0.35, 0.35, 1.1, 2.3, 480, 1340, nick="Window Opening", preview=False)
    cav_m = b.merge_comp(700, 1260, 2, nick="Cavity Pair")
    b.wire(rm_inner, cav_m, 0)
    b.wire(win_cut, cav_m, 1)
    cav_u = b.comp("Solid Union", 880, 1260, nick="Room+Win Cavity", preview=False)
    b.wire(cav_m, cav_u, "B", "R")
    rm_shell = b.comp("Solid Difference", 1080, 1120, nick="Hollow Room Shell", preview=True)
    b.wire(rm_outer, rm_shell, "A")
    b.wire(cav_u, rm_shell, "B", "R")

    bc_rm = b.comp("BF Wall", 1100, 1300, nick="Room Wall 22C")
    b.attach_inputs(bc_rm, [("temperature_c_", b.panel("22.0", 980, 1300))])
    f_rm_shell = b.comp("BF Face", 1420, 1120, nick="wall")
    b.wire(rm_shell, f_rm_shell, "_geo", "R")
    b.wire(bc_rm, f_rm_shell, "_bc_", "bc")
    b.attach_inputs(f_rm_shell, [
        ("_name_", b.panel("wall", 1280, 1090)),
        ("_refine_min_", b.panel("1", 1280, 1135)),
        ("_refine_max_", b.panel("2", 1280, 1170)),
        ("_as_mesh_", b.toggle("Single Patch", True, 1260, 1210)),
    ])

    # 1C. Single-side casement window leaf (0.08 m thick, clean 8 cm clearance around jamb/lintel to prevent skewed cells)
    leaf0 = b.domain_box(1.28, 2.52, 0.10, 0.18, 1.18, 2.22, 480, 1540, nick="Casement Leaf", preview=False)
    hinge_pt = b.point_3d("1.28", "0.14", "1.18", 480, 1690, nick="Hinge Point")
    hinge_ax = b.comp("Unit Z", 700, 1730, nick="Hinge Axis")
    ang_rad = b.comp("Multiplication", 740, 1600, nick="Deg->Rad")
    b.attach_inputs(ang_rad, [
        ("A", b.slider("Casement Angle (deg)", 36.0, 5.0, 90.0, 0, 480, 1595)),
        ("B", b.panel("0.01745329", 580, 1635)),
    ])
    leaf_rot = b.comp("Rotate 3D", 1040, 1580, nick="Open Casement", preview=True)
    b.wire(leaf0, leaf_rot, "G")
    b.wire(ang_rad, leaf_rot, "A", "R")
    b.wire(hinge_pt, leaf_rot, "C")
    b.wire(hinge_ax, leaf_rot, "X", "V")

    f_leaf = b.comp("BF Face", 1420, 1580, nick="window")
    b.wire(leaf_rot, f_leaf, "_geo", "G")
    b.wire(bc_rm, f_leaf, "_bc_", "bc", faint=True)
    b.attach_inputs(f_leaf, [
        ("_name_", b.panel("window", 1280, 1550)),
        ("_refine_min_", b.panel("2", 1280, 1595)),
        ("_refine_max_", b.panel("3", 1280, 1630)),
        ("_as_mesh_", b.toggle("Single Patch", True, 1260, 1670)),
    ])

    # 1D. Local Refinement Region covering room + window wake (level 1 brings 0.40 m -> 0.20 m inside room)
    ref_box = b.domain_box(-0.6, 4.2, -1.6, 4.2, 0.0, 3.8, 1020, 1840, nick="Room Refine Box", preview=False)
    ref_reg = b.comp("BF Refinement Region", 1420, 1840, nick="Room Zone Refine")
    b.wire(ref_box, ref_reg, "_geo")
    b.attach_inputs(ref_reg, [
        ("_name_", b.panel("room_zone", 1260, 1810)),
        ("_level", b.panel("1", 1260, 1860)),
    ])

    # 1E. LOD0 Manikin inside room (z base 0.25 m above 0.20 m floor)
    mk_pt = b.point_3d("2.0", "2.2", "0.25", 1120, 2040, nick="Occupant Base")
    mk = b.comp("BF Carbonfly Manikin", 1480, 2100, nick="LOD0 Manikin")
    b.wire(mk_pt, mk, "_base_pt_")
    b.attach_inputs(mk, [
        ("_name_", b.panel("occupant_1", 1280, 2000)),
        ("_width_", b.panel("0.34", 1280, 2035)),
        ("_height_", b.panel("1.08", 1280, 2070)),
        ("_stv_height_", b.panel("0.17", 1280, 2105)),
        ("_activity_", b.panel("heavy", 1280, 2140)),
        ("_breath_rate_", b.panel("7.2", 1280, 2175)),
        ("_mouth_scale_", b.panel("10.0", 1280, 2210)),
        ("_angle_", b.panel("180.0", 1280, 2245)),
        ("_body_temp_c_", b.panel("34.7", 1280, 2280)),
        ("_exhale_temp_c_", b.panel("36.0", 1280, 2315)),
        ("_exhale_co2_", b.panel("46000", 1280, 2350)),
        ("_transient_", b.toggle("Sinusoidal Breath", False, 1260, 2385)),
        ("_weight_kg_", b.panel("60.0", 1280, 2420)),
    ])

    faces_m = b.merge_comp(1820, 1080, 6, nick="All Faces")
    b.wire(f_bb_in, faces_m, 0, "faces")
    b.wire(f_bb_out, faces_m, 1, "faces")
    b.wire(f_bb_walls, faces_m, 2, "faces")
    b.wire(f_rm_shell, faces_m, 3, "faces")
    b.wire(f_leaf, faces_m, 4, "faces")
    b.wire(mk, faces_m, 5, "faces")
    b.end_stage()

    _cf_attach_mesh_solve_post(
        b,
        case_id=variant,
        faces_src=faces_m,
        faces_port="R",
        domain_room=None,
        cell_size=0.40,
        loc_in_mesh_xyz=("0.6", "2.1", "1.5"),
        sim_mode="transient",
        amb_co2_ppm=1000.0,
        amb_temp_c=26.85,
        end_time=600,
        delta_t=0.05,
        write_int=10,
        probe_spec=("2.0", "-3.0", "0.0", "7.5", "4.0", "30", "16", "YZ Plane"),
        block_mesh_override=(("-1.75", "-7.0", "0.0"), ("5.25", "7.0", "7.5"), 0.40),
        refinement_src=ref_reg,
        slice_slider_axis="X",
        slice_slider_cfg=("Slice X (m)", 2.0, 0.2, 3.3, 2),
    )
    return b.save(EXAMPLES / "carbonfly" / "{}.gh".format(variant))


def build_carbonfly_04():
    """04: Mechanically ventilated room with TWO LOD0 manikins (sleeping + sitting) & Gagge two-node comfort."""
    variant = "04_thermal_comfort_Gagge_two_node_model"
    b = CanvasBuilder(
        "Carbonfly 官方案例对齐 04 · 双人体（睡眠 + 坐姿）与 Gagge 双节点热舒适模型",
        "对齐 RWTH-E3D/carbonfly 官方示例 04：4×4×3 m 机械通风房间（送风 0.05 m/s, 20 °C）内含卧姿睡眠人体（被厚 3 cm、"
        "体表 33.67 °C、核心 37.03 °C）与坐姿人体（体表 34.44 °C、核心 36.89 °C），瞬态 600 s 并行评估坐姿与睡眠双节点热舒适。",
    )

    b.begin_stage(
        "1 :: 原生房间、送回风与双人体（卧姿睡眠 + 坐姿 LOD0）",
        "卧姿睡眠人体由原生 GH 精确开洞构造（口部向上呼气），坐姿人体由 BF Carbonfly Manikin 生成，双方均保持 7.2 L/min、46000 ppm CO₂。",
        color_key="geo",
    )
    walls_m, [in_srf, out_srf], env_box = _cf_room_walls_with_cutouts(
        b, 4.0, 4.0, 3.0, "ceiling",
        [("Inlet Patch", "2.0 To 2.6", "0.667 To 1.267"), ("Outlet Patch", "2.0 To 2.6", "2.667 To 3.267")],
    )
    rm_env = b.comp("BF Room", 1040, 120, nick="Mesh Envelope")
    b.wire(env_box, rm_env, "_geo")
    b.attach_inputs(rm_env, [("_name_", b.panel("room_env", 890, 155))])

    bc_wall = b.comp("BF Wall", 1060, 380, nick="Wall 22C")
    b.attach_inputs(bc_wall, [("temperature_c_", b.panel("22.0", 940, 380))])
    f_wall = b.comp("BF Face", 1360, 380, nick="wall")
    b.wire(walls_m, f_wall, "_geo", "R")
    b.wire(bc_wall, f_wall, "_bc_", "bc")
    b.attach_inputs(f_wall, [
        ("_name_", b.panel("wall", 1220, 355)),
        ("_refine_min_", b.panel("1", 1220, 410)),
        ("_refine_max_", b.panel("2", 1220, 445)),
    ])

    vec_in = b.comp("Unit Z", 1000, 620, nick="Supply U")
    b.attach_inputs(vec_in, [("F", b.slider("U_in (m/s)", -0.05, -0.5, -0.01, 2, 760, 620))], gap_x=38.0)
    bc_in = b.comp("BF HVAC Inlet", 1220, 620, nick="Supply BC")
    b.wire(vec_in, bc_in, "_velocity_", "V")
    b.attach_inputs(bc_in, [
        ("_role_", b.panel("supply", 1080, 560)),
        ("_supply_temp_c_", b.panel("20.0", 1080, 650)),
        ("co2_ppm_", b.panel("400", 1080, 690)),
    ])
    f_in = b.comp("BF Face", 1540, 620, nick="inlet")
    b.wire(in_srf, f_in, "_geo", "S", faint=True)
    b.wire(bc_in, f_in, "_bc_", "bc")
    b.attach_inputs(f_in, [
        ("_name_", b.panel("inlet", 1400, 595)),
        ("_type_", b.panel("Inlet", 1400, 630)),
        ("_refine_min_", b.panel("2", 1400, 665)),
        ("_refine_max_", b.panel("3", 1400, 700)),
    ])

    bc_out = b.comp("BF HVAC Inlet", 1220, 860, nick="Return BC")
    b.attach_inputs(bc_out, [("_role_", b.panel("return", 1080, 860))])
    f_out = b.comp("BF Face", 1540, 860, nick="outlet")
    b.wire(out_srf, f_out, "_geo", "S", faint=True)
    b.wire(bc_out, f_out, "_bc_", "bc")
    b.attach_inputs(f_out, [
        ("_name_", b.panel("outlet", 1400, 835)),
        ("_type_", b.panel("Outlet", 1400, 870)),
        ("_refine_min_", b.panel("2", 1400, 905)),
        ("_refine_max_", b.panel("3", 1400, 940)),
    ])

    # Manikin 1: Sleeping (horizontal box [2.0765..3.10] x [0.35..0.75] x [0.30..0.70], mouth on top z=0.70)
    slp_bot = b.planar_rect_surface("XY Plane", (0, 0, 0.30), "2.0765 To 3.10", "0.35 To 0.75", 480, 1140, nick="Sleep Bot", preview=True)
    slp_s = b.planar_rect_surface("XZ Plane", (0, 0.35, 0), "2.0765 To 3.10", "0.30 To 0.70", 480, 1260, nick="Sleep South", preview=True)
    slp_n = b.planar_rect_surface("XZ Plane", (0, 0.75, 0), "2.0765 To 3.10", "0.30 To 0.70", 480, 1380, nick="Sleep North", preview=True)
    slp_w = b.planar_rect_surface("YZ Plane", (2.0765, 0, 0), "0.35 To 0.75", "0.30 To 0.70", 480, 1500, nick="Sleep Head", preview=True)
    slp_e = b.planar_rect_surface("YZ Plane", (3.10, 0, 0), "0.35 To 0.75", "0.30 To 0.70", 480, 1620, nick="Sleep Foot", preview=True)
    slp_top, [slp_mouth_srf] = b.cutout_planar_surface(
        "XY Plane", (0, 0, 0.70), "2.0765 To 3.10", "0.35 To 0.75",
        [("Sleep Mouth", "2.21 To 2.27", "0.51 To 0.59")],
        740, 1760, nick="Sleep Top", preview=True,
    )
    slp_body_m = b.merge_comp(1040, 1460, 6, nick="Sleeping Body")
    for idx, s in enumerate((slp_bot, slp_s, slp_n, slp_w, slp_e, slp_top)):
        b.wire(s, slp_body_m, idx, "S")

    bc_slp = b.comp("BF Wall", 1220, 1520, nick="Sleep Skin 33.67C")
    b.attach_inputs(bc_slp, [("temperature_c_", b.panel("33.67", 1080, 1520))])
    f_slp_body = b.comp("BF Face", 1540, 1460, nick="sleeping_body")
    b.wire(slp_body_m, f_slp_body, "_geo", "R")
    b.wire(bc_slp, f_slp_body, "_bc_", "bc")
    b.attach_inputs(f_slp_body, [
        ("_name_", b.panel("sleeping_body", 1380, 1430)),
        ("_refine_min_", b.panel("2", 1400, 1475)),
        ("_refine_max_", b.panel("3", 1400, 1510)),
        ("_as_mesh_", b.toggle("Single Patch", True, 1380, 1550)),
    ])

    vec_sm = b.comp("Unit Z", 1020, 1800, nick="Sleep Breath U")
    b.attach_inputs(vec_sm, [("F", b.panel("0.025", 900, 1800))], gap_x=38.0)
    bc_sm = b.comp("BF HVAC Inlet", 1260, 1800, nick="Sleep Mouth BC")
    b.wire(vec_sm, bc_sm, "_velocity_", "V")
    b.attach_inputs(bc_sm, [
        ("_role_", b.panel("supply", 1120, 1745)),
        ("_supply_temp_c_", b.panel("37.03", 1120, 1835)),
        ("co2_ppm_", b.panel("46000", 1120, 1875)),
    ])
    f_slp_mouth = b.comp("BF Face", 1560, 1800, nick="sleeping_mouth")
    b.wire(slp_mouth_srf, f_slp_mouth, "_geo", "S", faint=True)
    b.wire(bc_sm, f_slp_mouth, "_bc_", "bc")
    b.attach_inputs(f_slp_mouth, [
        ("_name_", b.panel("sleeping_mouth", 1400, 1770)),
        ("_type_", b.panel("Inlet", 1420, 1805)),
        ("_refine_min_", b.panel("4", 1420, 1840)),
        ("_refine_max_", b.panel("5", 1420, 1875)),
    ])

    # Manikin 2: Sitting LOD0 at (2.35, 2.80, 0.20), T_skin = 34.44 C, T_core = 36.89 C
    mk_pt = b.point_3d("2.35", "2.80", "0.20", 1120, 2080, nick="Sitting Base")
    mk = b.comp("BF Carbonfly Manikin", 1540, 2140, nick="Sitting Manikin")
    b.wire(mk_pt, mk, "_base_pt_")
    b.attach_inputs(mk, [
        ("_name_", b.panel("sitting_occupant", 1320, 2040)),
        ("_width_", b.panel("0.40", 1340, 2075)),
        ("_height_", b.panel("0.99", 1340, 2110)),
        ("_stv_height_", b.panel("0.17", 1340, 2145)),
        ("_activity_", b.panel("heavy", 1340, 2180)),
        ("_breath_rate_", b.panel("7.2", 1340, 2215)),
        ("_mouth_scale_", b.panel("10.0", 1340, 2250)),
        ("_angle_", b.panel("180.0", 1340, 2285)),
        ("_body_temp_c_", b.panel("34.44", 1340, 2320)),
        ("_exhale_temp_c_", b.panel("36.89", 1340, 2355)),
        ("_exhale_co2_", b.panel("46000", 1340, 2390)),
        ("_transient_", b.toggle("Sinusoidal Breath", False, 1320, 2425)),
        ("_weight_kg_", b.panel("75.0", 1340, 2460)),
    ])

    faces_m = b.merge_comp(1900, 1180, 6, nick="All Faces")
    b.wire(f_wall, faces_m, 0, "faces")
    b.wire(f_in, faces_m, 1, "faces")
    b.wire(f_out, faces_m, 2, "faces")
    b.wire(f_slp_body, faces_m, 3, "faces")
    b.wire(f_slp_mouth, faces_m, 4, "faces")
    b.wire(mk, faces_m, 5, "faces")
    b.end_stage()

    _cf_attach_mesh_solve_post(
        b,
        case_id=variant,
        faces_src=faces_m,
        faces_port="R",
        domain_room=rm_env,
        cell_size=0.28,
        loc_in_mesh_xyz=("0.597", "1.5", "1.5"),
        sim_mode="transient",
        amb_co2_ppm=1000.0,
        amb_temp_c=26.85,
        end_time=600,
        delta_t=0.05,
        write_int=5,
        probe_spec=("2.35", "0.0", "0.0", "4.0", "3.0", "24", "20", "YZ Plane"),
        gagge_cfg={"met": 1.2, "clo": 0.5, "rh": 50.0, "position": "sitting"},
        sleep_gagge_cfg={"clo": 0.5, "rh": 50.0, "quilt_cm": 3.0},
        slice_slider_axis="X",
        slice_slider_cfg=("Slice X (m)", 2.35, 0.2, 3.8, 2),
    )
    return b.save(EXAMPLES / "carbonfly" / "{}.gh".format(variant))


def build_carbonfly_05():
    """05: Mechanically ventilated room + LOD0 Manikin with Sinusoidal Dynamic Respiration (12 bpm)."""
    variant = "05_dynamic_respiration"
    b = CanvasBuilder(
        "Carbonfly 官方案例对齐 05 · 周期性正弦动态呼吸（12 bpm, 0–120 s）",
        "对齐 RWTH-E3D/carbonfly 官方示例 05：4×4×3 m 机械通风房间（送风 0.05 m/s, 20 °C）+ BF Carbonfly Manikin "
        "启用原生 OF13 flowRateInletVelocity 正弦呼吸（12 次/分、7.2 L/min、Persily & De Jonge 46667 ppm CO₂），瞬态 120 s。",
    )

    b.begin_stage(
        "1 :: 原生房间、顶部送回风与动态正弦呼吸人体",
        "BF Carbonfly Manikin 开启 _transient_=True 与 _breath_bpm_=12，自动写出零编译 OF13 正弦呼吸边界条件。",
        color_key="geo",
    )
    walls_m, [in_srf, out_srf], env_box = _cf_room_walls_with_cutouts(
        b, 4.0, 4.0, 3.0, "ceiling",
        [("Inlet Patch", "2.0 To 2.6", "0.667 To 1.267"), ("Outlet Patch", "2.0 To 2.6", "2.667 To 3.267")],
    )
    rm_env = b.comp("BF Room", 1040, 120, nick="Mesh Envelope")
    b.wire(env_box, rm_env, "_geo")
    b.attach_inputs(rm_env, [("_name_", b.panel("room_env", 890, 155))])

    bc_wall = b.comp("BF Wall", 1060, 380, nick="Wall 22C")
    b.attach_inputs(bc_wall, [("temperature_c_", b.panel("22.0", 940, 380))])
    f_wall = b.comp("BF Face", 1360, 380, nick="wall")
    b.wire(walls_m, f_wall, "_geo", "R")
    b.wire(bc_wall, f_wall, "_bc_", "bc")
    b.attach_inputs(f_wall, [
        ("_name_", b.panel("wall", 1220, 355)),
        ("_refine_min_", b.panel("1", 1220, 410)),
        ("_refine_max_", b.panel("2", 1220, 445)),
    ])

    vec_in = b.comp("Unit Z", 1000, 620, nick="Supply U")
    b.attach_inputs(vec_in, [("F", b.slider("U_in (m/s)", -0.05, -0.5, -0.01, 2, 760, 620))], gap_x=38.0)
    bc_in = b.comp("BF HVAC Inlet", 1220, 620, nick="Supply BC")
    b.wire(vec_in, bc_in, "_velocity_", "V")
    b.attach_inputs(bc_in, [
        ("_role_", b.panel("supply", 1080, 560)),
        ("_supply_temp_c_", b.panel("20.0", 1080, 650)),
        ("co2_ppm_", b.panel("400", 1080, 690)),
    ])
    f_in = b.comp("BF Face", 1540, 620, nick="inlet")
    b.wire(in_srf, f_in, "_geo", "S", faint=True)
    b.wire(bc_in, f_in, "_bc_", "bc")
    b.attach_inputs(f_in, [
        ("_name_", b.panel("inlet", 1400, 595)),
        ("_type_", b.panel("Inlet", 1400, 630)),
        ("_refine_min_", b.panel("2", 1400, 665)),
        ("_refine_max_", b.panel("3", 1400, 700)),
    ])

    bc_out = b.comp("BF HVAC Inlet", 1220, 860, nick="Return BC")
    b.attach_inputs(bc_out, [("_role_", b.panel("return", 1080, 860))])
    f_out = b.comp("BF Face", 1540, 860, nick="outlet")
    b.wire(out_srf, f_out, "_geo", "S", faint=True)
    b.wire(bc_out, f_out, "_bc_", "bc")
    b.attach_inputs(f_out, [
        ("_name_", b.panel("outlet", 1400, 835)),
        ("_type_", b.panel("Outlet", 1400, 870)),
        ("_refine_min_", b.panel("2", 1400, 905)),
        ("_refine_max_", b.panel("3", 1400, 940)),
    ])

    mk_pt = b.point_3d("2.35", "2.80", "0.20", 1120, 1120, nick="Occupant Base")
    mk = b.comp("BF Carbonfly Manikin", 1540, 1180, nick="Dynamic Respiration")
    b.wire(mk_pt, mk, "_base_pt_")
    b.attach_inputs(mk, [
        ("_name_", b.panel("occupant_1", 1340, 1060)),
        ("_width_", b.panel("0.40", 1340, 1095)),
        ("_height_", b.panel("1.055", 1340, 1130)),
        ("_stv_height_", b.panel("0.17", 1340, 1165)),
        ("_activity_", b.panel("heavy", 1340, 1200)),
        ("_breath_rate_", b.slider("Breath (L/min)", 7.2, 4.0, 20.0, 1, 1120, 1235)),
        ("_mouth_scale_", b.panel("10.0", 1340, 1275)),
        ("_angle_", b.panel("180.0", 1340, 1310)),
        ("_body_temp_c_", b.panel("34.4", 1340, 1345)),
        ("_exhale_temp_c_", b.panel("36.9", 1340, 1380)),
        ("_exhale_co2_", b.panel("46667", 1340, 1415)),
        ("_transient_", b.toggle("Sinusoidal Breath", True, 1320, 1450)),
        ("_breath_bpm_", b.slider("Freq (bpm)", 12.0, 6.0, 24.0, 1, 1120, 1490)),
        ("_weight_kg_", b.panel("75.0", 1340, 1530)),
    ])

    faces_m = b.merge_comp(1880, 760, 4, nick="All Faces")
    b.wire(f_wall, faces_m, 0, "faces")
    b.wire(f_in, faces_m, 1, "faces")
    b.wire(f_out, faces_m, 2, "faces")
    b.wire(mk, faces_m, 3, "faces")
    b.end_stage()

    _cf_attach_mesh_solve_post(
        b,
        case_id=variant,
        faces_src=faces_m,
        faces_port="R",
        domain_room=rm_env,
        cell_size=0.28,
        loc_in_mesh_xyz=("0.597", "1.5", "1.5"),
        sim_mode="transient",
        amb_co2_ppm=800.0,
        amb_temp_c=22.0,
        end_time=120,
        delta_t=0.02,
        write_int=1,
        probe_spec=("2.35", "0.0", "0.0", "4.0", "3.0", "24", "20", "YZ Plane"),
        gagge_cfg={"met": 1.4, "clo": 0.5, "rh": 50.0, "position": "sitting"},
        slice_slider_axis="X",
        slice_slider_cfg=("Slice X (m)", 2.35, 0.2, 3.8, 2),
    )
    return b.save(EXAMPLES / "carbonfly" / "{}.gh".format(variant))


def build_carbonfly_06():
    """06: Split AC indoor unit cabinet + RecircSupply/Return + door_bottom_gap + Dynamic Respiration."""
    variant = "06_split_ac_recirc_transient"
    b = CanvasBuilder(
        "Carbonfly 官方案例对齐 06 · 分体式空调室内机映射回流 + 动态呼吸（瞬态 0–180 s）",
        "对齐 RWTH-E3D/carbonfly 官方示例 06：4×4×3 m 房间内含分体空调柜机（ac_supply 18 °C 制冷且 CO₂ 等浓度映射自 ac_return）、"
        "南墙底部 door_bottom_gap 泄压缝（避免密闭腔压力发散）与 12 bpm 动态呼吸 LOD0 人体。",
    )

    b.begin_stage(
        "1 :: 原生房间、门底泄压缝、分体空调柜机与动态呼吸人体",
        "南墙经 Region Difference 精确扣除 door_bottom_gap；分体空调柜机前表面扣除 ac_supply/ac_return，"
        "自动生成 OF13 原生 outletMappedUniformInlet CO₂ 回流映射。",
        color_key="geo",
    )
    walls_m, [gap_srf], env_box = _cf_room_walls_with_cutouts(
        b, 4.0, 4.0, 3.0, "south",
        [("Door Bottom Gap", "0.1 To 1.3", "0.0 To 0.15")],
        edge_touching=True,
    )
    rm_env = b.comp("BF Room", 1040, 120, nick="Mesh Envelope")
    b.wire(env_box, rm_env, "_geo")
    b.attach_inputs(rm_env, [("_name_", b.panel("room_env", 890, 155))])

    bc_wall = b.comp("BF Wall", 1060, 380, nick="Wall 22C")
    b.attach_inputs(bc_wall, [("temperature_c_", b.panel("22.0", 940, 380))])
    f_wall = b.comp("BF Face", 1360, 380, nick="wall")
    b.wire(walls_m, f_wall, "_geo", "R")
    b.wire(bc_wall, f_wall, "_bc_", "bc")
    b.attach_inputs(f_wall, [
        ("_name_", b.panel("wall", 1220, 355)),
        ("_refine_min_", b.panel("1", 1220, 410)),
        ("_refine_max_", b.panel("2", 1220, 445)),
    ])

    # Door bottom leakage gap (pressure anchor)
    bc_gap = b.comp("BF Outlet", 1240, 620, nick="Door Gap BC")
    f_gap = b.comp("BF Face", 1540, 620, nick="door_bottom_gap")
    b.wire(gap_srf, f_gap, "_geo", "S", faint=True)
    b.wire(bc_gap, f_gap, "_bc_", "bc")
    b.attach_inputs(f_gap, [
        ("_name_", b.panel("door_bottom_gap", 1380, 590)),
        ("_type_", b.panel("Outlet", 1400, 625)),
        ("_refine_min_", b.panel("2", 1400, 660)),
        ("_refine_max_", b.panel("3", 1400, 695)),
    ])

    # Split AC cabinet [2.5..3.1] x [0.2..0.5] x [0.0..2.0] with front (y=0.5) cutouts for ac_supply & ac_return
    ac_b = b.planar_rect_surface("XZ Plane", (0, 0.2, 0), "2.5 To 3.1", "0.0 To 2.0", 480, 1080, nick="AC Back", preview=True)
    ac_w = b.planar_rect_surface("YZ Plane", (2.5, 0, 0), "0.2 To 0.5", "0.0 To 2.0", 480, 1200, nick="AC West", preview=True)
    ac_e = b.planar_rect_surface("YZ Plane", (3.1, 0, 0), "0.2 To 0.5", "0.0 To 2.0", 480, 1320, nick="AC East", preview=True)
    ac_t = b.planar_rect_surface("XY Plane", (0, 0, 2.0), "2.5 To 3.1", "0.2 To 0.5", 480, 1440, nick="AC Top", preview=True)
    ac_bot = b.planar_rect_surface("XY Plane", (0, 0, 0.0), "2.5 To 3.1", "0.2 To 0.5", 480, 1560, nick="AC Bot", preview=True)
    ac_f, [ac_sup_srf, ac_ret_srf] = b.cutout_planar_surface(
        "XZ Plane", (0, 0.5, 0), "2.5 To 3.1", "0.0 To 2.0",
        [("AC Supply", "2.56 To 3.04", "1.4 To 1.9"), ("AC Return", "2.56 To 3.04", "0.1 To 0.6")],
        740, 1700, nick="AC Front", preview=True,
    )
    ac_body_m = b.merge_comp(1040, 1340, 6, nick="AC Cabinet")
    for idx, s in enumerate((ac_b, ac_w, ac_e, ac_t, ac_bot, ac_f)):
        b.wire(s, ac_body_m, idx, "S")
    f_ac = b.comp("BF Face", 1540, 1340, nick="ac")
    b.wire(ac_body_m, f_ac, "_geo", "R")
    b.wire(bc_wall, f_ac, "_bc_", "bc", faint=True)
    b.attach_inputs(f_ac, [
        ("_name_", b.panel("ac", 1400, 1310)),
        ("_refine_min_", b.panel("2", 1400, 1355)),
        ("_refine_max_", b.panel("3", 1400, 1390)),
        ("_as_mesh_", b.toggle("Single Patch", True, 1380, 1430)),
    ])

    # AC Supply (recirc_supply: +Y 0.8 m/s, deltaT = -10 C -> 18 C from 28 C ambient, CO2 mapped from ac_return)
    vec_sup = b.comp("Unit Y", 1020, 1620, nick="AC Supply U")
    b.attach_inputs(vec_sup, [("F", b.slider("U_AC (m/s)", 0.8, 0.2, 2.5, 2, 780, 1620))], gap_x=38.0)
    bc_sup = b.comp("BF HVAC Inlet", 1260, 1620, nick="RecircSupply")
    b.wire(vec_sup, bc_sup, "_velocity_", "V")
    b.attach_inputs(bc_sup, [
        ("_role_", b.panel("recirc_supply", 1100, 1555)),
        ("area_", b.panel("0.24", 1120, 1655)),
        ("pair_patch_", b.panel("ac_return", 1100, 1690)),
        ("delta_temp_c_", b.slider("Cool dT (C)", -10.0, -14.0, -2.0, 1, 880, 1730)),
    ])
    f_sup = b.comp("BF Face", 1560, 1620, nick="ac_supply")
    b.wire(ac_sup_srf, f_sup, "_geo", "S", faint=True)
    b.wire(bc_sup, f_sup, "_bc_", "bc")
    b.attach_inputs(f_sup, [
        ("_name_", b.panel("ac_supply", 1400, 1590)),
        ("_type_", b.panel("Inlet", 1420, 1625)),
        ("_refine_min_", b.panel("2", 1420, 1660)),
        ("_refine_max_", b.panel("3", 1420, 1695)),
    ])

    # AC Return (recirc_return: -Y 0.8 m/s extracting air from room into cabinet)
    vec_ret = b.comp("Unit Y", 1020, 1900, nick="AC Return U")
    b.attach_inputs(vec_ret, [("F", b.panel("-0.8", 900, 1900))], gap_x=38.0)
    bc_ret = b.comp("BF HVAC Inlet", 1260, 1900, nick="RecircReturn")
    b.wire(vec_ret, bc_ret, "_velocity_", "V")
    b.attach_inputs(bc_ret, [
        ("_role_", b.panel("recirc_return", 1100, 1845)),
        ("area_", b.panel("0.24", 1120, 1935)),
        ("pair_patch_", b.panel("ac_supply", 1100, 1970)),
        ("delta_temp_c_", b.panel("-10.0", 1120, 2005)),
    ])
    f_ret = b.comp("BF Face", 1560, 1900, nick="ac_return")
    b.wire(ac_ret_srf, f_ret, "_geo", "S", faint=True)
    b.wire(bc_ret, f_ret, "_bc_", "bc")
    b.attach_inputs(f_ret, [
        ("_name_", b.panel("ac_return", 1400, 1870)),
        ("_type_", b.panel("Outlet", 1420, 1905)),
        ("_refine_min_", b.panel("2", 1420, 1940)),
        ("_refine_max_", b.panel("3", 1420, 1975)),
    ])

    # LOD0 Manikin with Dynamic Respiration at (2.80, 3.10, 0.20) facing AC (-Y)
    mk_pt = b.point_3d("2.80", "3.10", "0.20", 1120, 2180, nick="Occupant Base")
    mk = b.comp("BF Carbonfly Manikin", 1540, 2240, nick="Dynamic Manikin")
    b.wire(mk_pt, mk, "_base_pt_")
    b.attach_inputs(mk, [
        ("_name_", b.panel("occupant_1", 1340, 2120)),
        ("_width_", b.panel("0.40", 1340, 2155)),
        ("_height_", b.panel("1.055", 1340, 2190)),
        ("_stv_height_", b.panel("0.17", 1340, 2225)),
        ("_activity_", b.panel("heavy", 1340, 2260)),
        ("_breath_rate_", b.panel("7.2", 1340, 2295)),
        ("_mouth_scale_", b.panel("10.0", 1340, 2330)),
        ("_angle_", b.panel("180.0", 1340, 2365)),
        ("_body_temp_c_", b.panel("34.4", 1340, 2400)),
        ("_exhale_temp_c_", b.panel("36.9", 1340, 2435)),
        ("_exhale_co2_", b.panel("46667", 1340, 2470)),
        ("_transient_", b.toggle("Sinusoidal Breath", True, 1320, 2505)),
        ("_breath_bpm_", b.panel("12.0", 1340, 2540)),
        ("_weight_kg_", b.panel("75.0", 1340, 2575)),
    ])

    faces_m = b.merge_comp(1900, 1280, 6, nick="All Faces")
    b.wire(f_wall, faces_m, 0, "faces")
    b.wire(f_gap, faces_m, 1, "faces")
    b.wire(f_ac, faces_m, 2, "faces")
    b.wire(f_sup, faces_m, 3, "faces")
    b.wire(f_ret, faces_m, 4, "faces")
    b.wire(mk, faces_m, 5, "faces")
    b.end_stage()

    _cf_attach_mesh_solve_post(
        b,
        case_id=variant,
        faces_src=faces_m,
        faces_port="R",
        domain_room=rm_env,
        cell_size=0.28,
        loc_in_mesh_xyz=("0.597", "1.5", "1.5"),
        sim_mode="transient",
        amb_co2_ppm=800.0,
        amb_temp_c=28.0,
        end_time=180,
        delta_t=0.02,
        write_int=1,
        probe_spec=("2.80", "0.0", "0.0", "4.0", "3.0", "24", "20", "YZ Plane"),
        gagge_cfg={"met": 1.4, "clo": 0.5, "rh": 50.0, "position": "sitting"},
        slice_slider_axis="X",
        slice_slider_cfg=("Slice X (m)", 2.80, 0.2, 3.8, 2),
    )
    return b.save(EXAMPLES / "carbonfly" / "{}.gh".format(variant))


def build_carbonfly_07():
    """07: Standalone multi-point probe post-processing & 3D IAQ/comfort visualization (from Example 03a)."""
    variant = "07_postprocessing_points"
    b = CanvasBuilder(
        "Carbonfly 官方案例对齐 07 · 多监测点解耦后处理与 3D 标签可视化（对接 03a）",
        "对齐 RWTH-E3D/carbonfly 官方示例 07：针对已求解的 03a_simple_nat_vent_human_lod0_transient（或任意 Carbonfly 算例目录），\n"
        "在 3 个指定 3D 监测点独立提取瞬态 T / CO₂ / U，评估 7 国 IAQ 分级与 Gagge 双节点舒适度，并在 Rhino 视口叠加 3D 数值标签与 LBT 可视化。",
    )

    # Stage 1: Reference Room Context & 3 Explicit 3D Monitoring Points
    b.begin_stage(
        "1 :: 参考房间线框与 3 个 3D 监测点（对齐 Example 03a）",
        "3 个监测点坐标（米制）精确对应官方 Example 07：P1(1.000, 0.821, 1.000)、P2(2.546, 2.425, 1.000)、P3(1.522, 1.611, 2.496)。",
        color_key="geo",
    )
    ref_box = b.domain_box(0, 3.5, 0, 3.5, 0, 3.0, 440, 120, nick="Ref Room 03a", preview=False)
    ref_rm = b.comp("BF Room", 740, 120, nick="Room Context")
    b.wire(ref_box, ref_rm, "_geo")
    b.attach_inputs(ref_rm, [("_name_", b.panel("room_03a_ref", 590, 155))])
    viz_ctx = b.comp("BF Visualize by BC", 1040, 120, nick="Room Preview")
    b.wire(ref_rm, viz_ctx, "_bf_objs", "room")

    p1 = b.point_3d("1.000", "0.821", "1.000", 480, 320, nick="Probe P1", preview=True)
    p2 = b.point_3d("2.546", "2.425", "1.000", 480, 460, nick="Probe P2", preview=True)
    p3 = b.point_3d("1.522", "1.611", "2.496", 480, 600, nick="Probe P3", preview=True)
    pts_m = b.merge_comp(740, 460, 3, nick="Probe Points")
    b.wire(p1, pts_m, 0)
    b.wire(p2, pts_m, 1)
    b.wire(p3, pts_m, 2)

    pg = b.comp("BF Post Probe Grid", 1040, 460, nick="Point Probes")
    b.wire(pts_m, pg, "_geo", "R")
    b.attach_inputs(pg, [
        ("_name_", b.panel("monitoring_points", 880, 475)),
        ("_fields_", b.panel("T\nCO2\nU", 880, 520, width=80, height=74)),
    ])
    b.end_stage()

    # Stage 2: Decoupled Time-Series Point Probing
    b.begin_stage(
        "2 :: 瞬态时序采样（BF Probe Series）与时刻选择",
        "将 Solved Case Dir 改为已完成的 03a 算例目录并启用 Run Probes，通过 Time Frame 滑块浏览任意时刻。",
        color_key="post",
    )
    series = b.comp("BF Probe Series", 420, 220)
    b.wire(pg, series, "_probe_cloud", "probe_cloud", faint=True)
    b.attach_inputs(series, [
        ("_case_dir", b.panel("03a_simple_nat_vent_human_lod0_transient", 120, 175, nick="Solved Case Dir", width=250)),
        ("run_", b.toggle("Run Probes", False, 240, 275)),
    ])
    b.attach_report(series, nick="Series Report", width=240, height=96)

    pick = b.comp("List Item", 820, 220, nick="Select Time")
    b.wire(series, pick, "L", "results")
    b.attach_inputs(pick, [("i", b.slider("Time Frame", 0, 0, 60, 0, 620, 260))])
    b.end_stage()

    # Stage 3: Physical Fields, 7-Standard IAQ & Gagge Thermal Comfort
    b.begin_stage(
        "3 :: 多点物理量读取、7 国 IAQ 分级与 Gagge 热舒适",
        "分别读取选定时刻的温度/速度/CO₂ 原始场与 7 国标准 CO₂ IAQ 等级、Gagge 双节点 SET/PMV。",
        color_key="solve",
    )
    fld_vl = b.value_list("Field", [("CO2 (mass frac)", '"CO2"'), ("Air Temp (C)", '"T_C"'), ("Velocity (U)", '"U"')], 0, 180, 160)
    ld_res = b.comp("BF Load Probe Result", 460, 160)
    b.wire(pick, ld_res, "_probe_result", "i", faint=True)
    b.attach_inputs(ld_res, [("_field_", fld_vl)])
    val_panel = b.panel("", 760, 140, nick="Point Values", width=180, height=96, multiline=True)
    b.wire(ld_res, val_panel, 0, "values")

    iaq_vl = b.value_list("IAQ Standard", _IAQ_STD_ITEMS, 0, 160, 420)
    iaq_comp = b.comp("BF Carbonfly IAQ Comfort", 460, 460, nick="Point IAQ & Gagge")
    b.wire(pick, iaq_comp, "_probe_result", "i", faint=True)
    b.attach_inputs(iaq_comp, [
        ("_iaq_std_", iaq_vl),
        ("_outdoor_co2_", b.panel("400", 280, 465)),
        ("_rh_", b.panel("50.0", 280, 500)),
        ("_met_", b.panel("1.2", 280, 535)),
        ("_clo_", b.panel("0.5", 280, 570)),
        ("co2_unit_", b.panel("mass_fraction", 240, 605)),
    ])
    co2_panel = b.panel("", 760, 400, nick="CO2 (ppm)", width=180, height=96, multiline=True)
    cat_panel = b.panel("", 760, 520, nick="IAQ Categories", width=180, height=96, multiline=True)
    b.wire(iaq_comp, co2_panel, 0, "co2_ppm")
    b.wire(iaq_comp, cat_panel, 0, "iaq_categories")
    b.end_stage()

    # Stage 4: Rhino 3D Text Tags & Ladybug Tools Visualization
    b.begin_stage(
        "4 :: Rhino 3D 监测点标签与 Ladybug Tools 预览",
        "Text Tag 3D 在各监测点位置直接标注 CO₂ (ppm) 与 IAQ 等级；Layer 可在参考房间与监测点着色间切换。",
        color_key="preview",
    )
    fmt = b.comp("Format", 320, 140, nick="Point Label")
    b.attach_inputs(fmt, [("F", b.panel("CO2: {0:0} ppm | {1}", 100, 115, width=165))])
    b.wire(iaq_comp, fmt, "0", "co2_ppm", faint=True)
    b.wire(iaq_comp, fmt, "1", "iaq_categories", faint=True)

    tag = b.comp("Text Tag 3D", 620, 140, nick="3D Labels")
    b.wire(pts_m, tag, "L", "R", faint=True)
    b.wire(fmt, tag, "T", "T")
    b.attach_inputs(tag, [("S", b.panel("0.18", 490, 185))])

    cr = b.comp("LB Color Range", 240, 440)
    b.attach_inputs(cr, [("_index_", b.panel("0", 140, 440))])
    lp = b.comp("LB Legend Parameters", 480, 440)
    b.wire(cr, lp, "colors_", "colors")
    b.wire(lp, ld_res, "legend_par_", "leg_par", faint=True)
    b.wire(lp, iaq_comp, "legend_par_", "leg_par", faint=True)

    layer_vl = b.value_list(
        "Preview Layer",
        [("0: Room Context", "0"), ("1: Point CFD Field", "1"), ("2: Point IAQ / SET", "2")],
        0, 220, 300,
    )
    sf = b.stream_filter(560, 310, n_streams=3, nick="Layer")
    b.wire(layer_vl, sf, "G")
    b.wire(viz_ctx, sf, "0", "vis_set", faint=True)
    b.wire(ld_res, sf, "1", "vis_set", faint=True)
    b.wire(iaq_comp, sf, "2", "vis_set", faint=True)

    vis = b.comp("LB Preview VisualizationSet", 880, 310)
    b.wire(sf, vis, "_vis_set", "S")
    b.end_stage()
    return b.save(EXAMPLES / "carbonfly" / "{}.gh".format(variant))


def build_carbonfly_08():
    """08: Standalone slice heatmap & EN 16798-1 IAQ Category I-IV visualization (from Example 01a)."""
    variant = "08_postprocessing_heatmap"
    b = CanvasBuilder(
        "Carbonfly 官方案例对齐 08 · 切片热力图与 EN 16798-1 IAQ 分级可视化（对接 01a）",
        "对齐 RWTH-E3D/carbonfly 官方示例 08：针对已求解的 01a_simple_mech_vent_transient（或任意 Carbonfly 算例目录），\n"
        "在垂直 YZ 切面（X=1.5 m）提取瞬态 CO₂ / T / U，结合 LB Spatial Heatmap 与 LB Preview VisualizationSet 渲染浓度热图与 IAQ I–IV 分级图。",
    )

    # Stage 1: Reference Room Context & Parametric YZ Analysis Slice
    b.begin_stage(
        "1 :: 参考房间与参数化垂直切片网格（对齐 Example 01a）",
        "调节 Slice X 滑块可移动垂直切面位置，调节 Grid U/V 控制热力图采样密度，无需重算流体。",
        color_key="geo",
    )
    ref_box = b.domain_box(0, 3.0, 0, 3.0, 0, 3.0, 440, 120, nick="Ref Room 01a", preview=False)
    ref_rm = b.comp("BF Room", 740, 120, nick="Room Context")
    b.wire(ref_box, ref_rm, "_geo")
    b.attach_inputs(ref_rm, [("_name_", b.panel("room_01a_ref", 590, 155))])
    viz_ctx = b.comp("BF Visualize by BC", 1040, 120, nick="Room Preview")
    b.wire(ref_rm, viz_ctx, "_bf_objs", "room")

    slice_msh = _plane_probe_mesh(
        b, "1.5", "0.0", "0.0", "3.0", "3.0", "30", "30", "YZ Plane", 240, 380,
        slider_axis="X", slider_cfg=("Slice X (m)", 1.5, 0.1, 2.9, 2),
    )
    pg = b.comp("BF Post Probe Grid", 1180, 380, nick="Slice Grid")
    b.wire(slice_msh, pg, "_geo", "M")
    b.attach_inputs(pg, [
        ("_name_", b.panel("heatmap_slice", 1010, 395)),
        ("_fields_", b.panel("CO2\nT\nU", 1010, 440, width=80, height=74)),
    ])
    b.end_stage()

    # Stage 2: Decoupled Time-Series Slice Sampling
    b.begin_stage(
        "2 :: 瞬态切片时序采样（BF Probe Series）",
        "将 Solved Case Dir 指向已求解的 01a 算例目录并启用 Run Slice，通过 Time Frame 滑块回放全过程热力图。",
        color_key="post",
    )
    series = b.comp("BF Probe Series", 420, 220)
    b.wire(pg, series, "_probe_cloud", "probe_cloud", faint=True)
    b.attach_inputs(series, [
        ("_case_dir", b.panel("01a_simple_mech_vent_transient", 120, 175, nick="Solved Case Dir", width=240)),
        ("run_", b.toggle("Run Slice", False, 240, 275)),
    ])
    b.attach_report(series, nick="Series Report", width=240, height=96)

    pick = b.comp("List Item", 820, 220, nick="Select Time")
    b.wire(series, pick, "L", "results")
    b.attach_inputs(pick, [("i", b.slider("Time Frame", 0, 0, 60, 0, 620, 260))])
    b.end_stage()

    # Stage 3: CFD Physical Fields + CO2 ppm / Gagge Comfort + Banded CO2 IAQ Heatmap
    b.begin_stage(
        "3 :: 物理场切片、7 国 IAQ 分级与分段热力图",
        "上支路可视化 CO₂/T/U 原始场与速度矢量；中支路计算 ppmv、7 国 IAQ 比例与 Gagge 双节点舒适度；\n"
        "下支路按 EN 16798-1 浓度分段色标（400–1600 ppm）生成清晰分级热力图，默认待机零警告。",
        color_key="solve",
    )
    fld_vl = b.value_list("Field", [("CO2 (mass frac)", '"CO2"'), ("Air Temp (C)", '"T_C"'), ("Velocity (U)", '"U"')], 0, 180, 140)
    ld_res = b.comp("BF Load Probe Result", 480, 150)
    b.wire(pick, ld_res, "_probe_result", "i", faint=True)
    b.attach_inputs(ld_res, [
        ("_field_", fld_vl),
        ("vector_scale_", b.slider("Arrow Scale", 0.0, 0.0, 1.0, 2, 200, 205)),
        ("color_mode_", b.panel("1", 260, 250)),
    ])

    iaq_vl = b.value_list("IAQ Standard", _IAQ_STD_ITEMS, 0, 180, 420)
    iaq_comp = b.comp("BF Carbonfly IAQ Comfort", 480, 460, nick="Slice IAQ & Gagge")
    b.wire(pick, iaq_comp, "_probe_result", "i", faint=True)
    b.attach_inputs(iaq_comp, [
        ("_iaq_std_", iaq_vl),
        ("_outdoor_co2_", b.panel("400", 300, 465)),
        ("_rh_", b.panel("50.0", 300, 500)),
        ("_met_", b.panel("1.2", 300, 535)),
        ("_clo_", b.panel("0.5", 300, 570)),
        ("co2_unit_", b.panel("mass_fraction", 260, 605)),
    ])
    b.attach_report(iaq_comp, nick="IAQ Summary", width=250, height=105)

    # Banded EN 16798-1 CO2 Heatmap via BF Load Probe Result + LB Legend Parameters (0 warnings when idle)
    lp_cat = b.comp("LB Legend Parameters", 520, 760, nick="EN16798 Legend")
    b.attach_inputs(lp_cat, [
        ("min_", b.panel("400", 380, 710)),
        ("max_", b.panel("1600", 380, 745)),
        ("seg_count_", b.panel("4", 380, 780)),
        ("num_decimals_", b.panel("0", 380, 815)),
    ])
    hm_iaq = b.comp("BF Load Probe Result", 880, 720, nick="CO2 IAQ Heatmap")
    b.wire(iaq_comp, hm_iaq, "_probe_result", "result")
    b.wire(lp_cat, hm_iaq, "legend_par_", "leg_par")
    b.attach_inputs(hm_iaq, [
        ("_field_", b.panel("CO2_ppm", 720, 690)),
        ("color_mode_", b.panel("1", 720, 730)),
    ])
    b.end_stage()

    # Stage 4: Ladybug Tools Preview
    b.begin_stage(
        "4 :: Ladybug Tools 热力图与矢量场可视化",
        "可在 0（房间参考）、1（物理场与风速矢量）、2（CO₂ ppm / Gagge 热舒适）与 3（EN 16798-1 I–IV 分级热图）间自由切换。",
        color_key="preview",
    )
    cr = b.comp("LB Color Range", 240, 420)
    b.attach_inputs(cr, [("_index_", b.panel("0", 140, 420))])
    lp = b.comp("LB Legend Parameters", 480, 420)
    b.wire(cr, lp, "colors_", "colors")
    b.wire(lp, ld_res, "legend_par_", "leg_par", faint=True)
    b.wire(lp, iaq_comp, "legend_par_", "leg_par", faint=True)

    layer_vl = b.value_list(
        "Preview Layer",
        [
            ("0: Room Context", "0"),
            ("1: CFD Slice (CO2/T/U)", "1"),
            ("2: CO2 ppm / Gagge SET", "2"),
            ("3: IAQ Category (I-IV) Heatmap", "3"),
        ],
        0, 200, 170,
    )
    sf = b.stream_filter(560, 200, n_streams=4, nick="Layer")
    b.wire(layer_vl, sf, "G")
    b.wire(viz_ctx, sf, "0", "vis_set", faint=True)
    b.wire(ld_res, sf, "1", "vis_set", faint=True)
    b.wire(iaq_comp, sf, "2", "vis_set", faint=True)
    b.wire(hm_iaq, sf, "3", "vis_set", faint=True)

    ds_vl = b.value_list(
        "Metric",
        [("CO2 (ppm)", "0"), ("SET (C)", "1"), ("PMV (Gagge)", "2"), ("T_skin (C)", "3"), ("T_core (C)", "4")],
        0, 620, 420,
    )
    vis = b.comp("LB Preview VisualizationSet", 880, 220)
    b.wire(sf, vis, "_vis_set", "S")
    b.wire(ds_vl, vis, "data_set_")
    b.end_stage()
    return b.save(EXAMPLES / "carbonfly" / "{}.gh".format(variant))


def build_carbonfly_09():
    """09: Pedestal fan body + FanSupply/FanReturn (iso-T & iso-CO2) + door_bottom_gap + Dynamic Respiration."""
    variant = "09_fan_recirc_transient"
    b = CanvasBuilder(
        "Carbonfly 官方案例对齐 09 · 落地电风扇等温等浓度回流 + 动态呼吸（瞬态 0–180 s）",
        "对齐 RWTH-E3D/carbonfly 官方示例 09：4×4×3 m 房间内含落地风扇实体（fan_supply/fan_return 1.5 m/s 等温 ΔT=0 与等 CO₂ 映射）、"
        "南墙底部 door_bottom_gap 泄压缝与 12 bpm 动态呼吸 LOD0 人体，模拟风扇对呼出 CO₂ 羽流的卷吸与混合强化。",
    )

    b.begin_stage(
        "1 :: 原生房间、门底泄压缝、落地风扇实体与动态呼吸人体",
        "落地扇前/后表面分别精确扣除 fan_supply 与 fan_return（_role_=fan_supply/fan_return），\n"
        "自动生成 OF13 原生 outletMappedUniformInlet 实现 CO₂ 与温度 T 的双场守恒回流。",
        color_key="geo",
    )
    walls_m, [gap_srf], env_box = _cf_room_walls_with_cutouts(
        b, 4.0, 4.0, 3.0, "south",
        [("Door Bottom Gap", "0.1 To 1.3", "0.0 To 0.15")],
        edge_touching=True,
    )
    rm_env = b.comp("BF Room", 1040, 120, nick="Mesh Envelope")
    b.wire(env_box, rm_env, "_geo")
    b.attach_inputs(rm_env, [("_name_", b.panel("room_env", 890, 155))])

    bc_wall = b.comp("BF Wall", 1060, 380, nick="Wall 22C")
    b.attach_inputs(bc_wall, [("temperature_c_", b.panel("22.0", 940, 380))])
    f_wall = b.comp("BF Face", 1360, 380, nick="wall")
    b.wire(walls_m, f_wall, "_geo", "R")
    b.wire(bc_wall, f_wall, "_bc_", "bc")
    b.attach_inputs(f_wall, [
        ("_name_", b.panel("wall", 1220, 355)),
        ("_refine_min_", b.panel("1", 1220, 410)),
        ("_refine_max_", b.panel("2", 1220, 445)),
    ])

    bc_gap = b.comp("BF Outlet", 1240, 620, nick="Door Gap BC")
    f_gap = b.comp("BF Face", 1540, 620, nick="door_bottom_gap")
    b.wire(gap_srf, f_gap, "_geo", "S", faint=True)
    b.wire(bc_gap, f_gap, "_bc_", "bc")
    b.attach_inputs(f_gap, [
        ("_name_", b.panel("door_bottom_gap", 1380, 590)),
        ("_type_", b.panel("Outlet", 1400, 625)),
        ("_refine_min_", b.panel("2", 1400, 660)),
        ("_refine_max_", b.panel("3", 1400, 695)),
    ])

    # Pedestal fan housing [2.7..2.9] x [0.8..1.0] x [0.0..1.2]: front (y=1.0) has fan_supply, back (y=0.8) has fan_return
    fan_w = b.planar_rect_surface("YZ Plane", (2.7, 0, 0), "0.8 To 1.0", "0.0 To 1.2", 480, 1080, nick="Fan West", preview=True)
    fan_e = b.planar_rect_surface("YZ Plane", (2.9, 0, 0), "0.8 To 1.0", "0.0 To 1.2", 480, 1200, nick="Fan East", preview=True)
    fan_t = b.planar_rect_surface("XY Plane", (0, 0, 1.2), "2.7 To 2.9", "0.8 To 1.0", 480, 1320, nick="Fan Top", preview=True)
    fan_bot = b.planar_rect_surface("XY Plane", (0, 0, 0.0), "2.7 To 2.9", "0.8 To 1.0", 480, 1440, nick="Fan Bot", preview=True)
    fan_f, [fan_sup_srf] = b.cutout_planar_surface(
        "XZ Plane", (0, 1.0, 0), "2.7 To 2.9", "0.0 To 1.2",
        [("Fan Supply", "2.72 To 2.88", "0.2 To 1.1")],
        740, 1580, nick="Fan Front", preview=True,
    )
    fan_b, [fan_ret_srf] = b.cutout_planar_surface(
        "XZ Plane", (0, 0.8, 0), "2.7 To 2.9", "0.0 To 1.2",
        [("Fan Return", "2.72 To 2.88", "0.2 To 1.1")],
        740, 1840, nick="Fan Back", preview=True,
    )
    fan_body_m = b.merge_comp(1040, 1340, 6, nick="Fan Housing")
    for idx, s in enumerate((fan_w, fan_e, fan_t, fan_bot, fan_f, fan_b)):
        b.wire(s, fan_body_m, idx, "S")
    f_fan = b.comp("BF Face", 1540, 1340, nick="fan")
    b.wire(fan_body_m, f_fan, "_geo", "R")
    b.wire(bc_wall, f_fan, "_bc_", "bc", faint=True)
    b.attach_inputs(f_fan, [
        ("_name_", b.panel("fan", 1400, 1310)),
        ("_refine_min_", b.panel("2", 1400, 1355)),
        ("_refine_max_", b.panel("3", 1400, 1390)),
        ("_as_mesh_", b.toggle("Single Patch", True, 1380, 1430)),
    ])

    # Fan Supply (+Y 1.5 m/s, CO2 & T mapped from fan_return)
    vec_fs = b.comp("Unit Y", 1020, 1620, nick="Fan U")
    b.attach_inputs(vec_fs, [("F", b.slider("U_fan (m/s)", 1.5, 0.3, 4.0, 2, 780, 1620))], gap_x=38.0)
    bc_fs = b.comp("BF HVAC Inlet", 1260, 1620, nick="FanSupply")
    b.wire(vec_fs, bc_fs, "_velocity_", "V")
    b.attach_inputs(bc_fs, [
        ("_role_", b.panel("fan_supply", 1100, 1565)),
        ("area_", b.panel("0.144", 1120, 1660)),
        ("pair_patch_", b.panel("fan_return", 1100, 1695)),
    ])
    f_fs = b.comp("BF Face", 1560, 1620, nick="fan_supply")
    b.wire(fan_sup_srf, f_fs, "_geo", "S", faint=True)
    b.wire(bc_fs, f_fs, "_bc_", "bc")
    b.attach_inputs(f_fs, [
        ("_name_", b.panel("fan_supply", 1400, 1590)),
        ("_type_", b.panel("Inlet", 1420, 1625)),
        ("_refine_min_", b.panel("2", 1420, 1660)),
        ("_refine_max_", b.panel("3", 1420, 1695)),
    ])

    # Fan Return (+Y 1.5 m/s extracting into back of fan at y=0.8)
    bc_fr = b.comp("BF HVAC Inlet", 1260, 1900, nick="FanReturn")
    b.wire(vec_fs, bc_fr, "_velocity_", "V", faint=True)
    b.attach_inputs(bc_fr, [
        ("_role_", b.panel("fan_return", 1100, 1850)),
        ("area_", b.panel("0.144", 1120, 1935)),
        ("pair_patch_", b.panel("fan_supply", 1100, 1970)),
    ])
    f_fr = b.comp("BF Face", 1560, 1900, nick="fan_return")
    b.wire(fan_ret_srf, f_fr, "_geo", "S", faint=True)
    b.wire(bc_fr, f_fr, "_bc_", "bc")
    b.attach_inputs(f_fr, [
        ("_name_", b.panel("fan_return", 1400, 1870)),
        ("_type_", b.panel("Outlet", 1420, 1905)),
        ("_refine_min_", b.panel("2", 1420, 1940)),
        ("_refine_max_", b.panel("3", 1420, 1975)),
    ])

    # LOD0 Manikin with Dynamic Respiration at (2.80, 3.10, 0.20) facing fan (-Y)
    mk_pt = b.point_3d("2.80", "3.10", "0.20", 1120, 2180, nick="Occupant Base")
    mk = b.comp("BF Carbonfly Manikin", 1540, 2240, nick="Dynamic Manikin")
    b.wire(mk_pt, mk, "_base_pt_")
    b.attach_inputs(mk, [
        ("_name_", b.panel("occupant_1", 1340, 2120)),
        ("_width_", b.panel("0.40", 1340, 2155)),
        ("_height_", b.panel("1.055", 1340, 2190)),
        ("_stv_height_", b.panel("0.17", 1340, 2225)),
        ("_activity_", b.panel("heavy", 1340, 2260)),
        ("_breath_rate_", b.panel("7.2", 1340, 2295)),
        ("_mouth_scale_", b.panel("10.0", 1340, 2330)),
        ("_angle_", b.panel("180.0", 1340, 2365)),
        ("_body_temp_c_", b.panel("34.4", 1340, 2400)),
        ("_exhale_temp_c_", b.panel("36.9", 1340, 2435)),
        ("_exhale_co2_", b.panel("46667", 1340, 2470)),
        ("_transient_", b.toggle("Sinusoidal Breath", True, 1320, 2505)),
        ("_breath_bpm_", b.panel("12.0", 1340, 2540)),
        ("_weight_kg_", b.panel("75.0", 1340, 2575)),
    ])

    faces_m = b.merge_comp(1900, 1280, 6, nick="All Faces")
    b.wire(f_wall, faces_m, 0, "faces")
    b.wire(f_gap, faces_m, 1, "faces")
    b.wire(f_fan, faces_m, 2, "faces")
    b.wire(f_fs, faces_m, 3, "faces")
    b.wire(f_fr, faces_m, 4, "faces")
    b.wire(mk, faces_m, 5, "faces")
    b.end_stage()

    _cf_attach_mesh_solve_post(
        b,
        case_id=variant,
        faces_src=faces_m,
        faces_port="R",
        domain_room=rm_env,
        cell_size=0.28,
        loc_in_mesh_xyz=("0.597", "1.5", "1.5"),
        sim_mode="transient",
        amb_co2_ppm=800.0,
        amb_temp_c=28.0,
        end_time=180,
        delta_t=0.02,
        write_int=1,
        probe_spec=("2.80", "0.0", "0.0", "4.0", "3.0", "24", "20", "YZ Plane"),
        gagge_cfg={"met": 1.4, "clo": 0.5, "rh": 50.0, "position": "sitting"},
        slice_slider_axis="X",
        slice_slider_cfg=("Slice X (m)", 2.80, 0.2, 3.8, 2),
    )
    return b.save(EXAMPLES / "carbonfly" / "{}.gh".format(variant))


def build_all_carbonfly():
    return [
        build_carbonfly_01("01a_simple_mech_vent_transient"),
        build_carbonfly_01("01b_simple_mech_vent_steadystate"),
        build_carbonfly_02("02a_simple_mech_vent_human_lod0_transient"),
        build_carbonfly_02("02b_simple_mech_vent_human_lod0_steadystate"),
        build_carbonfly_03a(),
        build_carbonfly_03b(),
        build_carbonfly_03c(),
        build_carbonfly_04(),
        build_carbonfly_05(),
        build_carbonfly_06(),
        build_carbonfly_07(),
        build_carbonfly_08(),
        build_carbonfly_09(),
    ]


def build_all():
    return build_all_umcf_tutorials() + build_all_benchmarks() + build_all_classics() + build_all_carbonfly()
