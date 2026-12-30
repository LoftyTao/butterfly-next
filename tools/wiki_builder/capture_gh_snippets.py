# coding: utf-8
"""Build and capture publication-grade Grasshopper canvas snippets.

Runs inside Rhino 8 CPython (via ScriptEditor or Rhino MCP run_python).
Aligns every connected upstream component/parameter horizontally to its target
input port Y coordinate (straight horizontal wires, zero overlaps, zero wire
crossings over panels), renders named parameter capsules via
``GH_IconDisplayMode.name``, populates real upstream data so zero orange
warning badges appear, and cleans up AutoSave files via
``doc.DestroyAutoSaveFiles()``.
"""
from __future__ import print_function

from pathlib import Path
import sys

import Grasshopper as gh
from Grasshopper.Kernel import GH_IconDisplayMode
from Grasshopper.Kernel.Types import GH_ObjectWrapper, GH_String
from System.Drawing import PointF, RectangleF

REPO = Path(__file__).resolve().parents[2]
for _p in (
    REPO / "tools" / "example_builder",
    REPO / "tools" / "wiki_builder",
    REPO / "packages" / "butterfly-core",
    REPO / "packages" / "butterfly-grasshopper",
    Path.home() / "ladybug_tools" / "python" / "Lib" / "site-packages",
):
    _ps = str(_p)
    if _p.is_dir() and _ps not in sys.path:
        sys.path.insert(0, _ps)

import build_native_examples as bne
import capture_gh_segments as cap


def _find_input_param(comp, port_ref):
    if isinstance(port_ref, int):
        return comp.Params.Input[port_ref]
    for p in comp.Params.Input:
        if p.Name == port_ref or p.NickName == port_ref:
            return p
    raise KeyError("Input port '{}' not found on {}".format(port_ref, comp.Name))


def _find_output_param(obj, port_ref=None):
    if isinstance(obj, gh.Kernel.GH_Component):
        if port_ref is None:
            return obj.Params.Output[0]
        if isinstance(port_ref, int):
            return obj.Params.Output[port_ref]
        for p in obj.Params.Output:
            if p.Name == port_ref or p.NickName == port_ref:
                return p
        raise KeyError("Output port '{}' not found on {}".format(port_ref, obj.Name))
    return obj


def _port_y(param):
    if param.Attributes is None:
        param.CreateAttributes()
    return float(param.Attributes.Pivot.Y)


def _refresh_layout(obj):
    if obj.Attributes is None:
        obj.CreateAttributes()
    obj.Attributes.ExpireLayout()
    obj.Attributes.PerformLayout()
    return obj.Attributes.Bounds


class SnippetBuilder(bne.CanvasBuilder):
    """Port-aligned horizontal-swimlane builder for crisp Wiki diagrams."""

    def __init__(self):
        super(SnippetBuilder, self).__init__("", "")
        for obj in list(self.doc.Objects):
            if isinstance(obj, gh.Kernel.Special.GH_Scribble):
                self.doc.RemoveObject(obj, False)
        self.doc.Enabled = False
        self._canvas = gh.Instances.ActiveCanvas
        if self._canvas is None:
            raise RuntimeError("Grasshopper ActiveCanvas is not initialized; start Grasshopper first.")

    def named_curve(self, nick, curves, x=0, y=0):
        p = self.curve_param(nick, curves, x, y, preview=False)
        p.IconDisplayMode = GH_IconDisplayMode.name
        _refresh_layout(p)
        return p

    def named_mesh(self, nick, mesh, x=0, y=0):
        p = self.mesh_param(nick, mesh, x, y, preview=False)
        p.IconDisplayMode = GH_IconDisplayMode.name
        _refresh_layout(p)
        return p

    def named_data(self, nick, value=None, x=0, y=0):
        """Create a cleanly labeled parameter capsule carrying real data (no orange warning)."""
        p = gh.Kernel.Parameters.Param_GenericObject()
        p.NickName = nick
        p.Name = nick
        p.IconDisplayMode = GH_IconDisplayMode.name
        if value is not None:
            if isinstance(value, (list, tuple)):
                for item in value:
                    p.PersistentData.Append(GH_ObjectWrapper(item))
            elif isinstance(value, str):
                p.PersistentData.Append(GH_String(value))
            else:
                p.PersistentData.Append(GH_ObjectWrapper(value))
        self.doc.AddObject(p, False)
        bne._place_top_left(p, x, y)
        _refresh_layout(p)
        return p

    def align_left_of_port(self, src_obj, dst_comp, dst_port, *, src_out=None, gap_x=52.0, y_offset=0.0):
        """Place ``src_obj`` directly left of ``dst_comp.dst_port`` with exact horizontal wire alignment."""
        dst_b = _refresh_layout(dst_comp)
        src_b = _refresh_layout(src_obj)
        dst_p = _find_input_param(dst_comp, dst_port)
        src_p = _find_output_param(src_obj, src_out)

        target_right = float(dst_b.Left) - float(gap_x)
        dx = target_right - float(src_b.Right)
        dy = (_port_y(dst_p) + float(y_offset)) - _port_y(src_p)
        bne._move_obj(src_obj, dx, dy)
        _refresh_layout(src_obj)
        return src_obj

    def align_right_of_port(self, dst_comp, src_obj, src_out=None, dst_port=0, *, gap_x=56.0, y_offset=0.0):
        """Place ``dst_comp`` directly right of ``src_obj.src_out`` with exact horizontal wire alignment."""
        src_b = _refresh_layout(src_obj)
        dst_b = _refresh_layout(dst_comp)
        src_p = _find_output_param(src_obj, src_out)
        dst_p = _find_input_param(dst_comp, dst_port)

        target_left = float(src_b.Right) + float(gap_x)
        dx = target_left - float(dst_b.Left)
        dy = (_port_y(src_p) + float(y_offset)) - _port_y(dst_p)
        bne._move_obj(dst_comp, dx, dy)
        _refresh_layout(dst_comp)
        return dst_comp

    def stack_inputs_aligned(self, dst_comp, specs, gap_x=52.0, min_gap_y=10.0):
        """Align a column of inputs cleanly left of their exact target ports with zero vertical overlap."""
        _refresh_layout(dst_comp)
        placed = []
        for spec in specs:
            port_name, obj = spec[0], spec[1]
            src_out = spec[2] if len(spec) > 2 else None
            self.align_left_of_port(obj, dst_comp, port_name, src_out=src_out, gap_x=gap_x)
            self.wire(obj, dst_comp, port_name, src_out)
            placed.append(obj)

        # Enforce non-overlapping vertical clearance top-to-bottom (including Sunglasses headers)
        for i in range(1, len(placed)):
            prev_box = bne._expanded_box(placed[i - 1], margin_x=0.0, margin_y=min_gap_y)
            cur_box = bne._expanded_box(placed[i], margin_x=0.0, margin_y=min_gap_y)
            overlap = prev_box[3] - cur_box[1]
            if overlap > 0:
                bne._move_obj(placed[i], 0.0, overlap)
                _refresh_layout(placed[i])
        return placed

    def compact_panel(self, text, width=56, height=18):
        """Single-line panel sized cleanly below the 20px GH port pitch for exact horizontal alignment."""
        return self.panel(text, 0, 0, width=width, height=height)

    def render_to_png(self, output_png, zoom=1.6, padding_canvas=28.0, solve=True):
        """Optionally run a clean solution and export crisp PNG with zero spurious warning tint."""
        out_path = Path(output_png).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        prev_doc = self._canvas.Document
        try:
            self._canvas.Document = self.doc
            if solve:
                self.doc.Enabled = True
                self.doc.NewSolution(False)
            else:
                self.doc.Enabled = False
                for obj in self.doc.Objects:
                    if hasattr(obj, "ClearRuntimeMessages"):
                        obj.ClearRuntimeMessages()
            self.doc.Enabled = False

            for obj in self.doc.Objects:
                _refresh_layout(obj)

            b = self.doc.BoundingBox(False)
            bounds = RectangleF(
                float(b.Left),
                float(b.Top) - bne.SUNGLASSES_PAD_TOP,
                float(b.Width),
                float(b.Height) + bne.SUNGLASSES_PAD_TOP,
            )
            rect = cap._rect_from_bounds(bounds, pad_canvas=padding_canvas)
            file_path, w, h = cap._render_region(
                self._canvas, rect, out_path.parent, out_path.name, zoom
            )
            return {"file": file_path, "width": w, "height": h}
        finally:
            self._canvas.Document = prev_doc
            try:
                self.doc.DestroyAutoSaveFiles()
            except Exception:
                pass
            try:
                self.doc.Dispose()
            except Exception:
                pass


def build_benchmark_01_snippets(output_dir):
    """Generate 6 crisp, port-aligned, zero-warning Grasshopper snippets for 01_cylinder_steady."""
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}

    quad_mesh, side_crvs, guide_crvs, edge_size, _ = bne._make_ogrid_rhino_geometry("circle")

    # Prepare real Butterfly SDK objects for clean, zero-warning downstream snippets
    from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
    from ladybug_geometry.geometry3d.mesh import Mesh3D
    from butterfly.boundarycondition import VelocityInletBC, VelocityProfile, WallBC, PressureOutletBC
    from butterfly.extrusion import ExtrudedLayout
    from butterfly.mesh import MeshSettings
    from butterfly.model import Model
    from butterfly.result import ProbeResult
    from butterfly_grasshopper.extrudeutil import EdgeBoundary, extrude, profile_inlet

    sys.path.insert(0, str(REPO / "examples" / "openfoam"))
    import channel_inputs as ci
    real_model = ci.build_model("circle", mean=0.2)
    real_inlet_bc = profile_inlet(
        VelocityInletBC((0.2, 0.0, 0.0)),
        Vector3D(0, 1, 0),
        [0.0, 6.0 / 0.41, -6.0 / (0.41 ** 2)],
        None,
        0.0,
    )

    # Real EdgeBoundary list matching the 4 boundaries
    pts, faces, bcs_raw, _ = ci.channel(2.2, 0.41, 0.2, 0.2, 0.1, "circle")
    real_eb_walls = EdgeBoundary(bcs_raw["walls"], "walls", WallBC())
    real_eb_outlet = EdgeBoundary(bcs_raw["outlet"], "outlet", PressureOutletBC())
    real_eb_inlet = EdgeBoundary(bcs_raw["inlet"], "inlet", real_inlet_bc)
    real_eb_body = EdgeBoundary(bcs_raw["body"], "body", WallBC())
    real_boundaries = [real_eb_walls, real_eb_outlet, real_eb_inlet, real_eb_body]

    # Minimal valid ProbeResult so Snippet 6 previews cleanly with zero orange warnings
    sample_pts = [Point3D(x, y, 0.005) for y in (0.1, 0.3) for x in (0.2, 0.6, 1.0)]
    sample_res = ProbeResult(
        "probe_grid",
        sample_pts,
        {"U": [[0.15, 0.0, 0.0]] * len(sample_pts), "p": [0.02] * len(sample_pts), "omegaZ": [0.0] * len(sample_pts)},
    )

    # ------------------------------------------------------------------
    # Snippet 0: Parametric Native GH O-Grid Sector (Arc 3Pt + Edge Surface + Mesh Surface)
    # ------------------------------------------------------------------
    s0 = SnippetBuilder()
    ms0 = s0.comp("Mesh Surface", 980, 150, nick="Quad Block")
    es0 = s0.comp("Edge Surface", 0, 0)
    s0.stack_inputs_aligned(ms0, [
        ("S", es0, "S"),
        ("U", s0.compact_panel("1", width=36)),
        ("V", s0.compact_panel("1", width=36)),
    ], gap_x=52.0, min_gap_y=8.0)

    arc0 = s0.comp("Arc 3Pt", 0, 0, nick="Cylinder Arc")
    ln_out = s0.comp("Line", 0, 0, nick="Outer Edge")
    ln_r1 = s0.comp("Line", 0, 0, nick="Radial A")
    ln_r2 = s0.comp("Line", 0, 0, nick="Radial B")
    s0.stack_inputs_aligned(es0, [
        ("A", arc0, "A"),
        ("B", ln_r1, "L"),
        ("C", ln_out, "L"),
        ("D", ln_r2, "L"),
    ], gap_x=64.0, min_gap_y=14.0)

    # Align points cleanly left of Arc 3Pt and Outer Edge
    s0.stack_inputs_aligned(arc0, [
        ("A", s0.compact_panel("0.165,0.165,0", width=96)),
        ("B", s0.compact_panel("0.2,0.15,0", width=86)),
        ("C", s0.compact_panel("0.235,0.165,0", width=96)),
    ], gap_x=44.0, min_gap_y=4.0)

    s0.stack_inputs_aligned(ln_r1, [
        ("A", s0.compact_panel("0.165,0.165,0", width=96)),
        ("B", s0.compact_panel("0.1,0.1,0", width=78)),
    ], gap_x=44.0, min_gap_y=4.0)

    s0.stack_inputs_aligned(ln_out, [
        ("A", s0.compact_panel("0.1,0.1,0", width=78)),
        ("B", s0.compact_panel("0.3,0.1,0", width=78)),
    ], gap_x=44.0, min_gap_y=4.0)

    s0.stack_inputs_aligned(ln_r2, [
        ("A", s0.compact_panel("0.235,0.165,0", width=96)),
        ("B", s0.compact_panel("0.3,0.1,0", width=78)),
    ], gap_x=44.0, min_gap_y=4.0)

    outputs["gh_snippet_00_parametric_ogrid.png"] = s0.render_to_png(
        out_dir / "gh_snippet_00_parametric_ogrid.png", zoom=1.45, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 1: Parabolic Velocity Inlet (horizontal straight flow)
    # ------------------------------------------------------------------
    s1 = SnippetBuilder()
    bc_prof = s1.comp("BF Velocity Profile", 760, 180)
    bc_in = s1.comp("BF Inlet", 0, 0)
    vec_y = s1.comp("Unit Y", 0, 0, nick="Y Axis")
    p_poly = s1.panel("0\n14.6341463415\n-35.6930398572", 0, 0, nick="Parabola Poly", width=136, height=68)

    s1.stack_inputs_aligned(bc_prof, [
        ("_inlet", bc_in, "bc"),
        ("_axis", vec_y, "V"),
        ("_factors", p_poly),
    ], gap_x=58.0, min_gap_y=14.0)

    vec_x = s1.comp("Unit X", 0, 0, nick="U_in")
    s1.align_left_of_port(vec_x, bc_in, "_velocity", src_out="V", gap_x=48.0)
    s1.wire(vec_x, bc_in, "_velocity", "V")

    p_u = s1.panel("0.2", 0, 0, width=48)
    s1.align_left_of_port(p_u, vec_x, "F", gap_x=42.0)
    s1.wire(p_u, vec_x, "F")

    outputs["gh_snippet_01_inlet_profile.png"] = s1.render_to_png(
        out_dir / "gh_snippet_01_inlet_profile.png", zoom=1.65, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 2: Binding Curves & Boundary Conditions (4 clean parallel lanes)
    # ------------------------------------------------------------------
    s2 = SnippetBuilder()
    lane_ys = (80, 235, 390, 545)
    eb_walls = s2.comp("BF Edge Boundary", 640, lane_ys[0], nick="walls")
    eb_out = s2.comp("BF Edge Boundary", 640, lane_ys[1], nick="outlet")
    eb_in = s2.comp("BF Edge Boundary", 640, lane_ys[2], nick="inlet")
    eb_body = s2.comp("BF Edge Boundary", 640, lane_ys[3], nick="body")

    s2.stack_inputs_aligned(eb_walls, [
        ("_edges", s2.named_curve("Wall Edges", side_crvs["walls"])),
        ("_name", s2.panel("walls", 0, 0, width=58)),
        ("_bc", s2.comp("BF Wall", 0, 0), "bc"),
    ], gap_x=54.0, min_gap_y=8.0)

    s2.stack_inputs_aligned(eb_out, [
        ("_edges", s2.named_curve("Outlet Edges", side_crvs["outlet"])),
        ("_name", s2.panel("outlet", 0, 0, width=58)),
        ("_bc", s2.comp("BF Outlet", 0, 0), "bc"),
    ], gap_x=54.0, min_gap_y=8.0)

    s2.stack_inputs_aligned(eb_in, [
        ("_edges", s2.named_curve("Inlet Edges", side_crvs["inlet"])),
        ("_name", s2.panel("inlet", 0, 0, width=58)),
        ("_bc", s2.named_data("Parabolic Inlet", real_inlet_bc)),
    ], gap_x=54.0, min_gap_y=8.0)

    s2.stack_inputs_aligned(eb_body, [
        ("_edges", s2.named_curve("Cylinder Arcs", side_crvs["body"])),
        ("_name", s2.panel("body", 0, 0, width=58)),
        ("_bc", s2.comp("BF Wall", 0, 0), "bc"),
    ], gap_x=54.0, min_gap_y=8.0)

    eb_all = s2.merge_comp(930, 295, 4, nick="Boundaries")
    s2.wire(eb_walls, eb_all, 0, "boundary")
    s2.wire(eb_out, eb_all, 1, "boundary")
    s2.wire(eb_in, eb_all, 2, "boundary")
    s2.wire(eb_body, eb_all, 3, "boundary")

    outputs["gh_snippet_02_edge_boundaries.png"] = s2.render_to_png(
        out_dir / "gh_snippet_02_edge_boundaries.png", zoom=1.45, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 3: Edge Grading, Extruded Mesh & BF Model (aligned cleanly)
    # ------------------------------------------------------------------
    s3 = SnippetBuilder()
    em = s3.comp("BF Extruded Mesh", 1040, 220)

    eg_all = s3.merge_comp(0, 0, 3, nick="Gradings")
    s3.stack_inputs_aligned(em, [
        ("_quads", s3.named_mesh("O-Grid Quads", quad_mesh)),
        ("_boundaries", s3.named_data("Boundaries", real_boundaries)),
        ("_cell_size", s3.panel("{:.6f}".format(edge_size), 0, 0, width=82)),
        ("_depth", s3.panel("0.01", 0, 0, width=54)),
        ("grading_", eg_all, "R"),
    ], gap_x=56.0, min_gap_y=10.0)

    # Place 3 parallel BF Edge Grading lanes strictly left of Merge(Gradings)
    merge_b = _refresh_layout(eg_all)
    gx = float(merge_b.Left) - 270.0
    gy_mid = float(merge_b.Top)
    eg_around = s3.comp("BF Edge Grading", gx, gy_mid - 165, nick="Around Grade")
    eg_radial = s3.comp("BF Edge Grading", gx, gy_mid - 5, nick="Radial Grade")
    eg_wake = s3.comp("BF Edge Grading", gx, gy_mid + 155, nick="Wake Grade")

    s3.stack_inputs_aligned(eg_around, [
        ("_edges", s3.named_curve("Around Strip", guide_crvs["around"])),
        ("_count", s3.slider("Around Cells", 28, 12, 48, 0, 0, 0)),
        ("ratio_", s3.panel("1.0", 0, 0, width=48)),
    ], gap_x=48.0, min_gap_y=8.0)

    s3.stack_inputs_aligned(eg_radial, [
        ("_edges", s3.named_curve("Radial Strip", guide_crvs["radial"])),
        ("_count", s3.slider("Radial Cells", 18, 8, 36, 0, 0, 0)),
        ("ratio_", s3.panel("5.0", 0, 0, width=48)),
    ], gap_x=48.0, min_gap_y=8.0)

    s3.stack_inputs_aligned(eg_wake, [
        ("_edges", s3.named_curve("Wake Strip", guide_crvs["wake"])),
        ("_count", s3.slider("Wake Cells", 168, 60, 240, 0, 0, 0)),
        ("ratio_", s3.panel("2.6", 0, 0, width=48)),
    ], gap_x=48.0, min_gap_y=8.0)

    s3.wire(eg_around, eg_all, 0, "grading")
    s3.wire(eg_radial, eg_all, 1, "grading")
    s3.wire(eg_wake, eg_all, 2, "grading")

    # Place BF Model strictly right of BF Extruded Mesh, aligned horizontally on faces_
    mdl = s3.comp("BF Model", 0, 0)
    s3.align_right_of_port(mdl, em, src_out="faces", dst_port="faces_", gap_x=175.0)
    s3.wire(em, mdl, "faces_", "faces")
    s3.wire(em, mdl, "mesh_settings_", "mesh_settings")
    s3.stack_inputs_aligned(mdl, [
        ("_study_type_", s3.panel("indoor", 0, 0, width=64)),
        ("_name_", s3.panel("01_cylinder_steady", 0, 0, width=136)),
    ], gap_x=42.0, min_gap_y=10.0)

    outputs["gh_snippet_03_mesh_and_model.png"] = s3.render_to_png(
        out_dir / "gh_snippet_03_mesh_and_model.png", zoom=1.35, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 4: Force Coefficients & Steady Solver (straight wire alignment)
    # ------------------------------------------------------------------
    s4 = SnippetBuilder()
    rec = s4.comp("BF Incompressible Recipe", 940, 140)
    fc = s4.comp("BF Force Coefficients", 0, 0)

    # Align top scalar inputs tightly left of BF Incompressible Recipe, leaving forces_ lane completely clear
    s4.stack_inputs_aligned(rec, [
        ("model_", s4.named_data("BF Model", "model")),
        ("_nu_", s4.compact_panel("0.001", width=56)),
        ("_end_time_", s4.compact_panel("2500", width=54)),
        ("interval_", s4.compact_panel("250", width=48)),
        ("keep_", s4.compact_panel("2", width=38)),
    ], gap_x=52.0, min_gap_y=2.0)

    # Place BF Force Coefficients directly horizontal with the forces_ port (zero crossing over panel 2)
    s4.align_left_of_port(fc, rec, "forces_", src_out="forces", gap_x=175.0)
    s4.wire(fc, rec, "forces_", "forces")

    # Place Write Only and Run CFD toggles cleanly below forces_ lane
    t_write = s4.toggle("Write Only", False, 0, 0)
    t_run = s4.toggle("Run CFD", False, 0, 0)
    s4.stack_inputs_aligned(rec, [
        ("_write_", t_write),
        ("run_", t_run),
    ], gap_x=52.0, min_gap_y=6.0)

    c_pt = s4.comp("Construct Point", 0, 0, nick="Moment Center")
    s4.stack_inputs_aligned(fc, [
        ("_patches", s4.named_data("body", "body")),
        ("_velocity", s4.named_data("U_in", "(0.2, 0, 0)")),
        ("_length", s4.compact_panel("0.1", width=46)),
        ("_area", s4.compact_panel("0.001", width=56)),
        ("center_", c_pt, "Pt"),
    ], gap_x=52.0, min_gap_y=4.0)

    s4.stack_inputs_aligned(c_pt, [
        ("X", s4.compact_panel("0.2", width=44)),
        ("Y", s4.compact_panel("0.2", width=44)),
        ("Z", s4.compact_panel("0.005", width=52)),
    ], gap_x=42.0, min_gap_y=4.0)

    rf = s4.comp("BF Read Forces", 0, 0)
    s4.align_right_of_port(rf, rec, src_out="case_dir", dst_port="_source", gap_x=66.0)
    s4.wire(rec, rf, "_source", "case_dir")

    outputs["gh_snippet_04_forces_and_solve.png"] = s4.render_to_png(
        out_dir / "gh_snippet_04_forces_and_solve.png", zoom=1.4, solve=False
    )

    # ------------------------------------------------------------------
    # Snippet 5: Probe Grid Construction & Decoupled Sampling (straight chain)
    # ------------------------------------------------------------------
    s5 = SnippetBuilder()
    ps = s5.comp("BF Probe Series", 1480, 140)
    ppg = s5.comp("BF Post Probe Grid", 0, 0)
    s5.stack_inputs_aligned(ps, [
        ("_case_dir", s5.named_data("case_dir", "C:/runs/01_cylinder_steady")),
        ("_probe_cloud", ppg, "probe_cloud"),
        ("run_", s5.toggle("Run Post", False, 0, 0)),
    ], gap_x=58.0, min_gap_y=12.0)

    bne._move_obj(ppg, -65.0, 0.0)
    _refresh_layout(ppg)

    msrf = s5.comp("Mesh Surface", 0, 0, nick="Probe Mesh")
    s5.stack_inputs_aligned(ppg, [
        ("_geo", msrf, "M"),
        ("_name_", s5.panel("probe_grid", 0, 0, width=84)),
        ("_fields_", s5.panel("U\np\nomegaZ", 0, 0, width=74, height=62)),
    ], gap_x=50.0, min_gap_y=10.0)

    bne._move_obj(msrf, -55.0, 0.0)
    _refresh_layout(msrf)

    bsrf = s5.comp("Boundary Surfaces", 0, 0)
    s5.stack_inputs_aligned(msrf, [
        ("S", bsrf, "S"),
        ("U", s5.panel("220", 0, 0, width=48)),
        ("V", s5.panel("41", 0, 0, width=44)),
    ], gap_x=48.0, min_gap_y=10.0)

    rect = s5.comp("Rectangle", 0, 0)
    s5.align_left_of_port(rect, bsrf, "E", src_out="R", gap_x=52.0)
    s5.wire(rect, bsrf, "E", "R")

    xy = s5.comp("XY Plane", 0, 0, nick="XY")
    s5.stack_inputs_aligned(rect, [
        ("P", xy, "P"),
        ("X", s5.panel("0 To 2.2", 0, 0, width=74)),
        ("Y", s5.panel("0 To 0.41", 0, 0, width=74)),
    ], gap_x=48.0, min_gap_y=10.0)

    p_orig = s5.panel("0,0,0.005", 0, 0, width=82)
    s5.align_left_of_port(p_orig, xy, "O", gap_x=42.0)
    s5.wire(p_orig, xy, "O")

    outputs["gh_snippet_05_probe_sampling.png"] = s5.render_to_png(
        out_dir / "gh_snippet_05_probe_sampling.png", zoom=1.4, solve=True
    )

    # ------------------------------------------------------------------
    # Snippet 6: Frame Selection & Ladybug Tools VisualizationSet (zero overlap)
    # ------------------------------------------------------------------
    s6 = SnippetBuilder()
    lpr = s6.comp("BF Load Probe Result", 920, 120)
    li = s6.comp("List Item", 0, 0)
    fld_vl = s6.value_list("Field", [("U", "U"), ("p", "p"), ("omegaZ", "omegaZ")], 0, 0, 0)
    lp = s6.comp("LB Legend Parameters", 0, 0)
    p_cm = s6.panel("1", 0, 0, width=40)

    s6.stack_inputs_aligned(lpr, [
        ("_probe_result", li, "i"),
        ("_field_", fld_vl),
        ("legend_par_", lp, "leg_par"),
        ("color_mode_", p_cm),
    ], gap_x=64.0, min_gap_y=12.0)

    # Give List Item and LB Legend Parameters horizontal breathing room from Field/color_mode panels
    bne._move_obj(li, -120.0, 0.0)
    _refresh_layout(li)
    bne._move_obj(lp, -120.0, 0.0)
    _refresh_layout(lp)

    s6.stack_inputs_aligned(li, [
        ("L", s6.named_data("results", [sample_res])),
        ("i", s6.slider("Frame", 0, 0, 1, 0, 0, 0)),
    ], gap_x=48.0, min_gap_y=10.0)

    cr = s6.comp("LB Color Range", 0, 0)
    s6.align_left_of_port(cr, lp, "colors_", src_out="colors", gap_x=54.0)
    s6.wire(cr, lp, "colors_", "colors")
    p_idx = s6.panel("0", 0, 0, width=38)
    s6.align_left_of_port(p_idx, cr, "_index_", gap_x=42.0)
    s6.wire(p_idx, cr, "_index_")

    pvs = s6.comp("LB Preview VisualizationSet", 0, 0)
    s6.align_right_of_port(pvs, lpr, src_out="vis_set", dst_port="_vis_set", gap_x=66.0)
    s6.wire(lpr, pvs, "_vis_set", "vis_set")

    outputs["gh_snippet_06_ladybug_preview.png"] = s6.render_to_png(
        out_dir / "gh_snippet_06_ladybug_preview.png", zoom=1.45, solve=False
    )

    return outputs
