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
    if width is None:
        width = max(56, min(260, int(max_chars * 8.5 + 26)))
    if height is None:
        if len(lines) <= 1 and not multiline:
            height = 24
        else:
            height = max(28, int(len(lines) * 18 + 14))
    return float(width), float(height)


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
        # GH_UserObject also copies its default bitmap to new GhPython instances.
        # Clear the instance only, leaving the installed user object untouched.
        if hasattr(obj, "SetIconOverride"):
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
        p.Properties.Multiline = bool(multiline)
        p.Properties.DrawIndices = False
        p.Properties.DrawPaths = False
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
        ("_end_time_", b.slider("Air Iterations", 120, 10, 1000, 0, 160, 260)),
        ("_solver_", b.panel("bfUrbanHAM", 220, 305)),
        ("_hours_", b.slider("Hours (1-24)", 1, 1, 24, 0, 160, 345)),
        ("_max_step_", b.slider("Solid Step (s)", 30, 5, 120, 0, 160, 390)),
        ("fine_grid_", b.toggle("Fine Grid", False, 240, 435)),
    ])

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
        ("_end_time_", b.slider("Air Iterations", 30 if has_veg else 60, 5, 1000, 0, 160, 260)),
        ("_solver_", b.panel("bfUrbanHAM", 220, 305)),
        ("_hours_", b.slider("Hours (1-24)", 1, 1, 24, 0, 160, 345)),
        ("_max_step_", b.slider("Solid Step (s)", 100, 10, 300, 0, 160, 390)),
        ("damping_", b.slider("Damping (m)", 60, 20, 100, 0, 160, 435)),
        ("fine_grid_", b.toggle("Fine Grid", False, 240, 480)),
    ])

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
    ])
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
            "经典流场 04 · 侧壁温差自然对流方腔（Heated Cavity）",
            "全原生 GH Domain Box 方腔（1×0.1×1 m）+ 左右冷热壁面（30°C / 20°C），\n"
            "开启热压浮力求解自然对流环流与温度分层。",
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
        b.attach_inputs(bc_sym, [("_bc_type_", b.panel("SymmetryBC", 680, 1160))])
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
        b.attach_inputs(bc_sym, [("_bc_type_", b.panel("SymmetryBC", 680, 920))])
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
        cell_sz, buoyant, turb_name, end_iters = "0.12", False, "KOmegaSST", 1000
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

        # Set Front (-Y) and Back (+Y) faces to Symmetry for true 2D natural convection
        bc_sym = b.comp("BF Boundary Condition", 1120, 820, nick="Symmetry BC")
        b.attach_inputs(bc_sym, [("_bc_type_", b.panel("SymmetryBC", 980, 820))])
        f_sym1 = b.comp("BF Filter Faces", 1080, 680, nick="Front (-Y)")
        b.wire(f_cold, f_sym1, "_bf_objs", "unmatched", faint=True)
        b.attach_inputs(f_sym1, [("normal_dir_", b.panel("-Y", 960, 710))])
        s_sym1 = b.comp("BF Set Boundary Condition", 1420, 680, nick="Set Front Sym")
        b.wire(f_sym1, s_sym1, "_bf_objs", "matched")
        b.wire(bc_sym, s_sym1, "_bc", "bc")

        f_sym2 = b.comp("BF Filter Faces", 1080, 960, nick="Back (+Y)")
        b.wire(f_sym1, f_sym2, "_bf_objs", "unmatched", faint=True)
        b.attach_inputs(f_sym2, [("normal_dir_", b.panel("+Y", 960, 990))])
        s_sym2 = b.comp("BF Set Boundary Condition", 1420, 960, nick="Set Back Sym")
        b.wire(f_sym2, s_sym2, "_bf_objs", "matched")
        b.wire(bc_sym, s_sym2, "_bc", "bc")

        faces_m = b.merge_comp(1760, 480, 5, nick="All Faces")
        b.wire(s_hot, faces_m, 0, "bf_objs")
        b.wire(s_cold, faces_m, 1, "bf_objs")
        b.wire(s_sym1, faces_m, 2, "bf_objs")
        b.wire(s_sym2, faces_m, 3, "bf_objs")
        b.wire(f_sym2, faces_m, 4, "unmatched")
        domain_geo_for_mesh = room
        loc_in_mesh_str = "0.5,0.05,0.5"
        cell_sz, buoyant, turb_name, end_iters = "0.05", True, "Laminar", 800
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
        cell_sz, buoyant, turb_name, end_iters = "6.0", False, "RealizableKE", 400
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
        b.attach_inputs(bc_sym, [("_bc_type_", b.panel("SymmetryBC", 700, 1760))])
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
        cell_sz, buoyant, turb_name, end_iters = "0.25", True, "RealizableKE", 800
        probe_spec = ("0", "0.2", "0", "12.0", "6.5", "60", "32", "XZ Plane")
        fields_txt = "U\nT\np_rgh"
    b.end_stage()

    # Stage 2: Mesh & Model
    b.begin_stage(
        "2 :: 网格设置与 BF Model",
        "自动配置背景块网格与 SnappyHexMesh 贴体参数，组装标准 BF Model。",
        color_key="mesh",
    )
    if is_outdoor:
        snappy = b.comp("BF SnappyHexMesh Settings", 260, 200)
        b.wire(domain_geo_for_mesh, snappy, "block_mesh_", "block_mesh", faint=True)
        b.wire(domain_geo_for_mesh, snappy, "loc_in_mesh_", "loc_in_mesh", faint=True)
        mesh_src, mesh_port = snappy, "mesh_settings"
    else:
        am = b.comp("BF Auto Mesh", 460, 200)
        b.wire(domain_geo_for_mesh, am, "_domain", "room", faint=True)
        b.attach_inputs(am, [("cell_size_", b.panel(cell_sz, 300, 200))])
        if loc_in_mesh_str:
            lx, ly, lz = loc_in_mesh_str.split(",")
            loc_pt = b.point_3d(lx, ly, lz, 240, 340, nick="Fluid Point")
            b.wire(loc_pt, am, "loc_in_mesh_")
        mesh_src, mesh_port = am, "mesh_settings"

    mdl = b.comp("BF Model", 840, 220)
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
    b.attach_inputs(turb, [("_model_", b.panel(turb_name, 100, 140))])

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
        rec = b.comp("BF Indoor Airflow Recipe", 620, 240)
        b.wire(turb, rec, "turbulence_", "turbulence")
        b.wire(mdl, rec, "model_", "model", faint=True)
        b.attach_inputs(rec, [
            ("_buoyant_", b.toggle("Buoyant", buoyant, 420, 170)),
            ("_end_time_", b.slider("Iterations", end_iters, 50, 2000, 0, 340, 230)),
            ("_write_", b.toggle("Write Only", False, 420, 285)),
            ("run_", b.toggle("Run CFD", False, 420, 330)),
        ])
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


def build_all():
    return build_all_umcf_tutorials() + build_all_benchmarks() + build_all_classics()
