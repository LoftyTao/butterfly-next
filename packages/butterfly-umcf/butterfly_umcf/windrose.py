"""Multi-direction outdoor wind-rose generator, EPW binning, Lawson/NEN8100 comfort, & spatial UTCI.

Supports:
- Zero-remesh cylindrical/polygonal wind-tunnel sector case generation (mesh once,
  rotate upwind/downwind ABL inlet vs pressure outlet sector assignments per azimuth).
- Per-direction rotated rectangular wind-tunnel case generation.
- EPW meteorological wind-rose frequency binning (``ladybug.epw.EPW``) with terrain
  roughness/height ABL profile conversion.
- Directional velocity-ratio aggregation into ``butterfly.result.WindComfortResult``
  (Lawson LDDC 2001 & Dutch NEN 8100).
- Specific humidity ``w -> RH%`` psychrometrics and spatial outdoor UTCI calculation
  (Bröde et al. 2009/2012 polynomial, delegating to ``ladybug_comfort`` when installed).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence, Union

from butterfly.boundarycondition import ABLInletBC, PressureOutletBC, WallBC
from butterfly.comfort import (
    adjust_met_wind_speed,
    compute_spatial_utci as _core_compute_spatial_utci,
    compute_utci as _core_compute_utci,
    humidity_ratio_to_rh,
    rh_to_humidity_ratio,
    saturated_vapor_pressure_hpa,
    scale_wind_to_10m,
    utci_thermal_stress_category,
)
from butterfly.mesh import BlockMeshSettings, MeshSettings, WindTunnelBuilder
from butterfly_openfoam.sector_mesh import sector_shell
from butterfly.model import Model
from butterfly.result import ProbeResult, WindComfortResult
from butterfly.surface import BoundarySurface
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D

from .properties import WindRoseSettings
from .writer import write_umcf_case


# ---------------------------------------------------------------------------
# Meteorological angle & ABL velocity scaling helpers
# ---------------------------------------------------------------------------


def wind_direction_to_flow_vector(azimuth_deg: float) -> Vector3D:
    """Convert meteorological wind-from azimuth [deg clockwise from North] to airflow Vector3D.

    Convention (North = +Y, East = +X):
    - ``0°`` (wind from North) -> air flows South ``(0, -1, 0)``
    - ``90°`` (wind from East) -> air flows West ``(-1, 0, 0)``
    - ``180°`` (wind from South) -> air flows North ``(0, 1, 0)``
    - ``270°`` (wind from West) -> air flows East ``(1, 0, 0)``
    """
    rad = math.radians(float(azimuth_deg) % 360.0)
    return Vector3D(-math.sin(rad), -math.cos(rad), 0.0)


# ---------------------------------------------------------------------------
# Cylindrical & Per-Direction Wind-Rose Domain / Case Generator
# ---------------------------------------------------------------------------


def build_cylindrical_sector_surfaces(
    center: tuple[float, float, float],
    radius: float,
    height: float,
    n_sectors: int = 8,
    *,
    flow_direction: Vector3D = Vector3D(1.0, 0.0, 0.0),
    reference_velocity: float = 5.0,
    reference_height: float = 10.0,
    roughness_z0: float = 0.1,
    ground_z: float = 0.0,
    temperature_k: float = 293.15,
    humidity_ratio: float | None = 0.008,
) -> tuple[list[BoundarySurface], list[str], list[str]]:
    """Build a polygonal cylindrical wind-tunnel shell split into ``n_sectors`` perimeter patches.

    Sectors whose outward normal opposes ``flow_direction`` (upwind hemisphere)
    receive :class:`ABLInletBC`; downwind sectors receive :class:`PressureOutletBC`.
    Returns ``(surfaces, inlet_sector_names, outlet_sector_names)``.
    """
    n = max(4, int(n_sectors))
    cx, cy, z0 = float(center[0]), float(center[1]), float(ground_z)
    z1 = z0 + float(height)
    r = float(radius)

    bottom_ring: list[Point3D] = []
    top_ring: list[Point3D] = []
    for i in range(n):
        # Start at North (0 deg) and step clockwise to match meteorological azimuths
        ang = math.radians(i * (360.0 / n))
        x = cx + r * math.sin(ang)
        y = cy + r * math.cos(ang)
        bottom_ring.append(Point3D(x, y, z0))
        top_ring.append(Point3D(x, y, z1))

    surfaces: list[BoundarySurface] = []
    inlet_names: list[str] = []
    outlet_names: list[str] = []

    fmag = math.sqrt(flow_direction.x ** 2 + flow_direction.y ** 2 + flow_direction.z ** 2) or 1.0
    fx, fy = flow_direction.x / fmag, flow_direction.y / fmag

    for i in range(n):
        j = (i + 1) % n
        sector_deg = int(round((i + 0.5) * (360.0 / n))) % 360
        mid_ang = math.radians((i + 0.5) * (360.0 / n))
        # Outward normal of this perimeter face
        nx, ny = math.sin(mid_ang), math.cos(mid_ang)
        dot = nx * fx + ny * fy
        patch_name = f"sector_{sector_deg:03d}"

        face = Face3D([bottom_ring[i], bottom_ring[j], top_ring[j], top_ring[i]])
        if dot < -1e-6:
            bc: Any = ABLInletBC(
                reference_velocity=reference_velocity,
                reference_height=reference_height,
                roughness_z0=roughness_z0,
                ground_z=z0,
                flow_direction=Vector3D(fx, fy, 0.0),
                temperature_k=temperature_k,
                humidity_ratio=humidity_ratio,
            )
            stype = "Inlet"
            inlet_names.append(patch_name)
        else:
            bc = PressureOutletBC(
                gauge_pressure=0.0,
                temperature_k=temperature_k,
                humidity_ratio=humidity_ratio,
            )
            stype = "Outlet"
            outlet_names.append(patch_name)

        surfaces.append(
            BoundarySurface(
                identifier=patch_name,
                geometry=face,
                boundary_condition=bc,
                surface_type=stype,
            )
        )

    # Ground and top cap polygons
    surfaces.append(
        BoundarySurface(
            identifier="ground",
            geometry=Face3D(list(reversed(bottom_ring))),
            boundary_condition=WallBC(no_slip=True, roughness_z0=roughness_z0),
            surface_type="Ground",
        )
    )
    surfaces.append(
        BoundarySurface(
            identifier="top",
            geometry=Face3D(top_ring),
            boundary_condition=WallBC(no_slip=False),
            surface_type="Wall",
        )
    )
    return surfaces, inlet_names, outlet_names


def direction_label(angle: float) -> str:
    """Deterministic directory key, including fractional azimuths such as 22.5°."""
    normalized = float(angle) % 360.0
    if not math.isfinite(normalized):
        raise ValueError("Expected a finite azimuth.")
    # The shortest round-trip representation avoids collisions for fractional sectors.
    whole, _, fraction = repr(normalized).partition(".")
    return "dir_" + whole.zfill(3) + ("." + fraction if fraction and fraction != "0" else "")


def _outer_ids(model: Model) -> set[str]:
    """Identify the generated domain without treating a terrace as the whole ground."""
    shell = sector_shell(model)
    if shell:
        return set(shell)
    ids = {s.identifier for s in model.surfaces}
    if {"ground", "top"} <= ids:
        sides = {f"{kind}_{side}" for kind in ("inlet", "outlet", "side")
                 for side in ("xmin", "xmax", "ymin", "ymax")} & ids
        if len(sides) == 4 and len({name.split("_")[-1] for name in sides}) == 4:
            return sides | {"ground", "top"}
        for side_pair in ({"front", "back"}, {"side1", "side2"}):
            box = {"inlet", "outlet", "ground", "top"} | side_pair
            if box <= ids:
                return box
    return set()


def _directional_inlet(template: ABLInletBC | None, wr: WindRoseSettings, flow: Vector3D,
                       z: float, temperature: float, humidity: float | None) -> ABLInletBC:
    inlet = template.duplicate() if template is not None else ABLInletBC(
        ground_z=z, temperature_k=temperature, humidity_ratio=humidity)
    inlet.reference_velocity = wr.reference_velocity
    inlet.reference_height = wr.reference_height
    inlet.roughness_z0 = wr.roughness_z0
    inlet.flow_direction = flow
    return inlet


def directional_model(model: Model, settings: WindRoseSettings, angle: float, *,
                      radius: float | None = None, height: float | None = None,
                      n_sectors: int | None = None) -> Model:
    """Build one solved-world frame; never rotate obstacles, samplers or field vectors.

    Reuse the actual perimeter of a supplied polygonal tunnel. Otherwise size the
    new domain from the obstacles alone. In rectangular mode each direction gets
    its own asymmetric clearances and matching inlet/outlet patches.
    """
    direction = float(angle) % 360.0
    result = model.duplicate()
    outer = _outer_ids(result)
    targets = [s for s in result.surfaces if s.identifier not in outer]
    abl = next((s.boundary_condition for s in result.surfaces
                if s.identifier in outer and isinstance(s.boundary_condition, ABLInletBC)), None)
    ms = result.mesh_settings
    bm = ms.block_mesh
    shell = sector_shell(result)
    if not targets and not (shell and settings.use_cylindrical_domain):
        raise ValueError("Provide at least one obstacle or a complete polygonal wind tunnel.")
    if ms.backend == "cfMesh":
        raise ValueError("Use blockMesh or snappyHexMesh for a directional wind study.")
    flow = wind_direction_to_flow_vector(direction)
    keep_shell = (settings.use_cylindrical_domain and shell
                  and radius is None and height is None and n_sectors is None)
    if keep_shell:
        domain = list(shell.values())
        ground_z = shell["ground"].min.z
        for side in domain:
            if side.identifier in ("top", "ground"):
                continue
            # Determine outward normal from the sector midpoint; independent of winding.
            center = shell["ground"].geometry.center
            outward = side.geometry.center - center
            if outward.x * flow.x + outward.y * flow.y < -1e-7:
                side.surface_type = "Inlet"
                side.boundary_condition = ABLInletBC()
            else:
                side.surface_type = "Outlet"
                side.boundary_condition = PressureOutletBC()
    else:
        tunnel = WindTunnelBuilder(
            targets, wind_speed=settings.reference_velocity, wind_direction_deg=direction,
            reference_height=settings.reference_height, roughness_z0=settings.roughness_z0,
            cell_size=bm.cell_size if bm is not None else None)
        ground_z = tunnel.ground_z
        if settings.use_cylindrical_domain:
            # Wind sectors need not coincide with mesh patches. Keep topology
            # independent of the number and ordering of simulated directions.
            count = int(n_sectors) if n_sectors is not None else 16
            if not 4 <= count <= 72:
                raise ValueError("n_sectors must be between 4 and 72.")
            if radius is not None or height is not None:
                bb = tunnel.target_bbox
                extent = 0.5 * math.hypot(bb.dx, bb.dy)
                r = float(radius) if radius is not None else extent + 15.0 * tunnel.h_max
                h = float(height) if height is not None else 6.0 * tunnel.h_max
                if not (math.isfinite(r) and math.isfinite(h) and r > extent and h > bb.dz):
                    raise ValueError("The cylinder must enclose the obstacles.")
                tunnel.downwind_factor = (r - extent) / tunnel.h_max
                tunnel.top_factor = h / tunnel.h_max - 1
            # Keep the historical meteorological sector names for generated cases.
            built = tunnel.build_cylindrical_domain(count)
            domain, _, _ = build_cylindrical_sector_surfaces(
                tuple(built["center"]), built["radius"], built["height"], count,
                flow_direction=flow, roughness_z0=settings.roughness_z0, ground_z=ground_z)
        else:
            built = tunnel.build_rectangular_domain()
            domain = built["surfaces"]
        ms.block_mesh = built["block_mesh"]
        if bm:
            ms.block_mesh.n_cells = bm.n_cells
            ms.block_mesh.grading = bm.grading
        if ms.snappy_hex_mesh:
            ms.snappy_hex_mesh.location_in_mesh = built["location_in_mesh"]

    # A legacy flat-site model can consist solely of a named ground patch.
    # Keep its material/metadata while extending the cap to the new footprint.
    ground = next((s for s in targets if s.identifier == "ground" and s.surface_type == "Ground"), None)
    if ground is not None:
        index = next(i for i, s in enumerate(domain) if s.identifier == "ground")
        ground.geometry = domain[index].geometry
        domain[index] = ground
        targets.remove(ground)
    if not targets:
        ms.backend = "blockMesh"
    if {s.identifier for s in targets} & {s.identifier for s in domain}:
        raise ValueError("Obstacle identifiers conflict with generated wind tunnel patch names.")
    temperature = result.solver_settings.fluid_properties.reference_temperature_k
    humidity = result.properties.umcf.initial_humidity_ratio if result.study_type == "umcf" else None
    inlet = _directional_inlet(abl, settings, flow, ground_z, temperature, humidity)
    for face in domain:
        if face.surface_type == "Inlet":
            face.boundary_condition = inlet.duplicate()
        elif face.surface_type == "Outlet":
            face.boundary_condition = PressureOutletBC(
                temperature_k=inlet.temperature_k, humidity_ratio=inlet.humidity_ratio,
                co2_ppm=inlet.co2_ppm, backflow_prevention=True)
        elif face.identifier == "ground" and isinstance(face.boundary_condition, WallBC):
            face.boundary_condition.roughness_z0 = settings.roughness_z0
    result._surfaces = targets + domain
    suffix = direction_label(direction).replace(".", "_").replace("-", "_")
    result._identifier = f"{model.identifier[:63 - len(suffix)]}_{suffix}"
    result.properties.umcf.wind_rose = None
    return result


def _study_bounds(model: Model) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    xs, ys, zs = [], [], []
    for surf in model.surfaces:
        g = surf.geometry
        if hasattr(g, "min") and hasattr(g, "max"):
            xs.extend([g.min.x, g.max.x])
            ys.extend([g.min.y, g.max.y])
            zs.extend([g.min.z, g.max.z])
    if not xs:
        return (0.0, 0.0, 0.0), (10.0, 10.0, 10.0)
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


@dataclass
class WindRoseCasePlan:
    """Generated multi-direction wind-rose OpenFOAM/UMCF case matrix."""

    root_dir: Path
    mode: str  # "cylindrical_zero_remesh" or "per_direction_tunnel"
    directions_deg: list[float]
    case_dirs: dict[float, Path]
    inlet_patches_by_dir: dict[float, list[str]] = field(default_factory=dict)
    outlet_patches_by_dir: dict[float, list[str]] = field(default_factory=dict)
    manifest_path: Path | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "root_dir": str(self.root_dir),
            "mode": self.mode,
            "directions_deg": list(self.directions_deg),
            "cases": {
                str(int(deg)) if float(deg).is_integer() else str(deg): {
                    "case_dir": str(path),
                    "inlet_patches": self.inlet_patches_by_dir.get(deg, []),
                    "outlet_patches": self.outlet_patches_by_dir.get(deg, []),
                }
                for deg, path in self.case_dirs.items()
            },
        }


def generate_wind_rose_cases(
    model: Model,
    output_root: Union[str, Path],
    *,
    settings: WindRoseSettings | None = None,
    use_umcf_writer: bool = True,
    domain_radius: float | None = None,
    domain_height: float | None = None,
    n_cylinder_sectors: int | None = None,
    dialect: str = "foundation_v13",
) -> WindRoseCasePlan:
    """Generate a multi-direction outdoor wind-rose OpenFOAM/UMCF case directory tree.

    When ``settings.use_cylindrical_domain`` is True (default), constructs a single
    cylindrical polygonal domain whose outer perimeter is split into angular sectors:
    mesh files are generated once for the shared cylinder topology and each directional
    sub-case rotates only the upwind ``ABLInletBC`` vs downwind ``PressureOutletBC``
    sector boundary conditions (zero remeshing!).

    When ``settings.use_cylindrical_domain`` is False, generates an independent
    per-direction wind tunnel rotated to each azimuth angle.
    """
    from butterfly_openfoam.writer import write_openfoam_case

    wr = settings or getattr(getattr(model, "properties", None), "umcf", None)
    if not isinstance(wr, WindRoseSettings):
        wr = getattr(wr, "wind_rose", None) if wr is not None else None
    if wr is None:
        wr = WindRoseSettings()

    root = Path(output_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    pmin, pmax = _study_bounds(model)
    cx = 0.5 * (pmin[0] + pmax[0])
    cy = 0.5 * (pmin[1] + pmax[1])
    z_ground = pmin[2]
    h_max = max(5.0, pmax[2] - pmin[2])
    eff_height = float(domain_height) if domain_height is not None else (6.0 * h_max)

    case_dirs: dict[float, Path] = {}
    inlets_by_dir: dict[float, list[str]] = {}
    outlets_by_dir: dict[float, list[str]] = {}
    mode = "cylindrical_zero_remesh" if wr.use_cylindrical_domain else "per_direction_tunnel"

    umcf_props = getattr(getattr(model, "properties", None), "umcf", None)
    w_init = getattr(umcf_props, "initial_humidity_ratio", 0.008) if umcf_props else 0.008
    ss = getattr(model, "solver_settings", None)
    fp = getattr(ss, "fluid_properties", None) if ss else None
    t_ref = float(getattr(fp, "reference_temperature_k", 293.15)) if fp else 293.15

    # Keep interior obstacle surfaces (excluding pre-existing generic tunnel outer faces if cylindrical)
    reserved_outer = _outer_ids(model)

    for idx, deg in enumerate(wr.directions_deg):
        angle = float(deg) % 360.0
        dir_label = direction_label(angle)
        case_dir = root / dir_label
        flow_vec = wind_direction_to_flow_vector(angle)

        dir_model = model.duplicate()
        dir_model._identifier = f"{model.identifier}_{dir_label}".replace(".", "_")

        if wr.use_cylindrical_domain:
            dir_model = directional_model(
                model, wr, angle, radius=domain_radius, height=domain_height, n_sectors=n_cylinder_sectors)
            write_mesh = idx == 0
            inlets_by_dir[angle] = [s.identifier for s in dir_model.surfaces if s.surface_type == "Inlet"]
            outlets_by_dir[angle] = [s.identifier for s in dir_model.surfaces if s.surface_type == "Outlet"]
        else:
            # Per-direction rotated rectangular wind tunnel around obstacle center.
            # Wind from `angle` deg CW from North flows along (-sin(angle), -cos(angle));
            # rotating obstacles CCW by (angle + 90) deg aligns flow with fixed +X tunnel.
            rot_deg = ((float(angle) + 90.0 + 180.0) % 360.0) - 180.0
            # Align tunnel X-axis with wind flow direction
            x0, x1 = cx - 5.0 * h_max, cx + 15.0 * h_max
            y0, y1 = cy - 5.0 * h_max, cy + 5.0 * h_max
            z0, z1 = z_ground, z_ground + eff_height
            obstacles = [s for s in dir_model.surfaces if s.identifier not in reserved_outer]
            if abs(rot_deg) > 1e-9:
                for obs in obstacles:
                    obs.rotate_xy(rot_deg, Point3D(cx, cy, z_ground))

            box_surfs = [
                BoundarySurface(
                    "inlet",
                    Face3D([Point3D(x0, y0, z0), Point3D(x0, y1, z0), Point3D(x0, y1, z1), Point3D(x0, y0, z1)]),
                    ABLInletBC(
                        reference_velocity=wr.reference_velocity,
                        reference_height=wr.reference_height,
                        roughness_z0=wr.roughness_z0,
                        ground_z=z0,
                        flow_direction=Vector3D(1.0, 0.0, 0.0),
                        temperature_k=t_ref,
                        humidity_ratio=w_init,
                    ),
                    surface_type="Inlet",
                ),
                BoundarySurface(
                    "outlet",
                    Face3D([Point3D(x1, y0, z0), Point3D(x1, y1, z0), Point3D(x1, y1, z1), Point3D(x1, y0, z1)]),
                    PressureOutletBC(gauge_pressure=0.0, temperature_k=t_ref, humidity_ratio=w_init),
                    surface_type="Outlet",
                ),
                BoundarySurface(
                    "ground",
                    Face3D([Point3D(x0, y0, z0), Point3D(x1, y0, z0), Point3D(x1, y1, z0), Point3D(x0, y1, z0)]),
                    WallBC(no_slip=True, roughness_z0=wr.roughness_z0),
                    surface_type="Ground",
                ),
                BoundarySurface(
                    "top",
                    Face3D([Point3D(x0, y0, z1), Point3D(x1, y0, z1), Point3D(x1, y1, z1), Point3D(x0, y1, z1)]),
                    WallBC(no_slip=False),
                    surface_type="Wall",
                ),
                BoundarySurface(
                    "front",
                    Face3D([Point3D(x0, y0, z0), Point3D(x1, y0, z0), Point3D(x1, y0, z1), Point3D(x0, y0, z1)]),
                    WallBC(no_slip=False),
                    surface_type="Symmetry",
                ),
                BoundarySurface(
                    "back",
                    Face3D([Point3D(x0, y1, z0), Point3D(x1, y1, z0), Point3D(x1, y1, z1), Point3D(x0, y1, z1)]),
                    WallBC(no_slip=False),
                    surface_type="Symmetry",
                ),
            ]
            dir_model._surfaces = list(obstacles) + box_surfs
            bm = dir_model.mesh_settings.block_mesh
            dir_model.mesh_settings = MeshSettings(
                backend=dir_model.mesh_settings.backend,
                block_mesh=BlockMeshSettings(
                    min_point=Point3D(x0, y0, z0),
                    max_point=Point3D(x1, y1, z1),
                    cell_size=bm.cell_size if bm is not None else 1.0,
                    n_cells=bm.n_cells if bm is not None else None,
                ),
                snappy_hex_mesh=dir_model.mesh_settings.snappy_hex_mesh,
                n_processors=dir_model.mesh_settings.n_processors,
            )
            write_mesh = True
            inlets_by_dir[angle] = ["inlet"]
            outlets_by_dir[angle] = ["outlet"]

        if use_umcf_writer:
            write_umcf_case(dir_model, case_dir, dialect=dialect, write_mesh_files=write_mesh)
        else:
            write_openfoam_case(dir_model, case_dir, dialect=dialect, write_mesh_files=write_mesh)

        case_dirs[angle] = case_dir

    plan = WindRoseCasePlan(
        root_dir=root,
        mode=mode,
        directions_deg=[float(d) % 360.0 for d in wr.directions_deg],
        case_dirs=case_dirs,
        inlet_patches_by_dir=inlets_by_dir,
        outlet_patches_by_dir=outlets_by_dir,
    )
    manifest = root / "wind_rose_manifest.json"
    manifest.write_text(json.dumps(plan.to_dict(), indent=2) + "\n", encoding="utf-8")
    plan.manifest_path = manifest
    return plan


# ---------------------------------------------------------------------------
# EPW Wind-Rose Frequency Binning & Pedestrian Wind Comfort (Lawson LDDC / NEN 8100)
# ---------------------------------------------------------------------------


@dataclass
class WindRoseBinning:
    """Binned directional meteorological wind statistics."""

    sector_angles_deg: list[float]
    counts: list[int]
    frequencies: list[float]
    mean_speeds: list[float]
    max_speeds: list[float]
    calm_count: int
    total_hours: int
    hourly_speeds: list[float | None]
    hourly_directions: list[float | None]

    def to_dict(self) -> dict[str, Any]:
        return {
            "sector_angles_deg": list(self.sector_angles_deg),
            "counts": list(self.counts),
            "frequencies": list(self.frequencies),
            "mean_speeds": list(self.mean_speeds),
            "max_speeds": list(self.max_speeds),
            "calm_count": self.calm_count,
            "total_hours": self.total_hours,
        }


def _nearest_sector_index(direction_deg: float, sectors: Sequence[float]) -> int:
    ang = float(direction_deg) % 360.0
    best_i = 0
    best_diff = 360.0
    for i, s_ang in enumerate(sectors):
        diff = abs((ang - s_ang + 180.0) % 360.0 - 180.0)
        if diff < best_diff:
            best_diff = diff
            best_i = i
    return best_i


def bin_wind_data(
    speeds: Sequence[float],
    directions: Sequence[float],
    directions_deg: Sequence[float] = (0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0),
    *,
    calm_threshold: float = 0.1,
    z_ref: float = 10.0,
    z0_site: float = 0.03,
    z_met: float = 10.0,
    z0_met: float = 0.03,
) -> WindRoseBinning:
    """Bin hourly meteorological wind speeds & directions into directional wind-rose sectors."""
    if len(speeds) != len(directions):
        raise ValueError("speeds and directions must have identical lengths.")
    sectors = [float(a) % 360.0 for a in directions_deg]
    if not sectors:
        raise ValueError("directions_deg must contain at least one sector angle.")

    n_sec = len(sectors)
    counts = [0] * n_sec
    speed_sums = [0.0] * n_sec
    max_speeds = [0.0] * n_sec
    calm_count = 0

    adj_speeds: list[float | None] = []
    clean_dirs: list[float | None] = []

    for spd, wdir in zip(speeds, directions):
        # Preserve EPW hour indices. Test missing codes before height conversion
        # or modulo arithmetic could turn them into genuine-looking wind data.
        if (spd is None or wdir is None or not 0 <= float(spd) < 999
                or not 0 <= float(wdir) <= 360):
            adj_speeds.append(None)
            clean_dirs.append(None)
            continue
        s_adj = adjust_met_wind_speed(
            float(spd),
            z_target=z_ref,
            z0_target=z0_site,
            z_met=z_met,
            z0_met=z0_met,
        )
        d_norm = float(wdir) % 360.0
        adj_speeds.append(s_adj)
        clean_dirs.append(d_norm)
        if s_adj < calm_threshold:
            calm_count += 1
            continue
        idx = _nearest_sector_index(d_norm, sectors)
        counts[idx] += 1
        speed_sums[idx] += s_adj
        if s_adj > max_speeds[idx]:
            max_speeds[idx] = s_adj

    total = len(adj_speeds)
    valid_hours = sum(counts) + calm_count
    freqs = [c / float(valid_hours) if valid_hours else 0.0 for c in counts]
    means = [speed_sums[i] / counts[i] if counts[i] > 0 else 0.0 for i in range(n_sec)]
    return WindRoseBinning(
        sector_angles_deg=sectors,
        counts=counts,
        frequencies=freqs,
        mean_speeds=means,
        max_speeds=max_speeds,
        calm_count=calm_count,
        total_hours=total,
        hourly_speeds=adj_speeds,
        hourly_directions=clean_dirs,
    )


def bin_epw_wind_rose(
    epw_or_path: Union[str, Path, Any],
    directions_deg: Sequence[float] = (0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0),
    *,
    calm_threshold: float = 0.1,
    z_ref: float = 10.0,
    z0_site: float = 0.03,
    z_met: float = 10.0,
    z0_met: float = 0.03,
) -> WindRoseBinning:
    """Read an EPW weather file via ``ladybug.epw.EPW`` and bin its annual wind rose."""
    from ladybug.epw import EPW

    epw = epw_or_path if isinstance(epw_or_path, EPW) else EPW(str(epw_or_path))
    return bin_wind_data(
        epw.wind_speed.values,
        epw.wind_direction.values,
        directions_deg=directions_deg,
        calm_threshold=calm_threshold,
        z_ref=z_ref,
        z0_site=z0_site,
        z_met=z_met,
        z0_met=z0_met,
    )


def compute_wind_comfort(
    identifier: str,
    probe_results_by_direction: Mapping[float, ProbeResult],
    *,
    reference_velocity: float = 5.0,
    epw_or_path: Union[str, Path, Any, None] = None,
    hourly_speeds: Sequence[float] | None = None,
    hourly_directions: Sequence[float] | None = None,
    standard: str = "lawson_lddc",
    z_ref: float = 10.0,
    z0_site: float = 0.03,
    velocity_field: str = "U",
) -> WindComfortResult:
    """Aggregate directional CFD ``ProbeResult`` velocity ratios into ``WindComfortResult``.

    Computes amplification factor ``gamma_i(theta_k) = |U_i(theta_k)| / U_ref`` at
    each probe point and combines it with hourly meteorological wind records using
    **Lawson LDDC (2001)** or **Dutch NEN 8100**.
    """
    if not probe_results_by_direction:
        raise ValueError("probe_results_by_direction cannot be empty.")
    if reference_velocity <= 0.0:
        raise ValueError("reference_velocity must be > 0.")

    # Normalize standard name to butterfly.result.WindComfortResult expectations
    std_key = standard.strip().lower().replace("-", "_").replace(" ", "_")
    if std_key in ("lawson_lddc", "lawson"):
        core_std = "lawson_lddc"
    elif std_key in ("nen_8100", "nen8100"):
        core_std = "nen8100"
    else:
        raise ValueError(
            f"Unsupported wind comfort standard {standard!r}. Use 'lawson_lddc' or 'nen_8100'."
        )

    sorted_angles = sorted(float(a) % 360.0 for a in probe_results_by_direction.keys())
    angle_map = {float(a) % 360.0: pr for a, pr in probe_results_by_direction.items()}
    if len(angle_map) != len(sorted_angles):
        raise ValueError("Duplicate wind directions after normalization.")

    first_pr = angle_map[sorted_angles[0]]
    points = first_pr.points
    mesh = first_pr.mesh

    amplification_by_sector: list[list[float]] = []
    for ang in sorted_angles:
        pr = angle_map[ang]
        if pr.points != points:
            raise ValueError("Wind sectors must have the same probe coordinates in the same order.")
        mags = pr.velocity_magnitudes(field_name=velocity_field, nan_for_missing=True)
        amplification_by_sector.append([m / float(reference_velocity) for m in mags])

    if epw_or_path is not None:
        binned = bin_epw_wind_rose(
            epw_or_path,
            directions_deg=sorted_angles,
            z_ref=z_ref,
            z0_site=z0_site,
        )
        epw_speeds = binned.hourly_speeds
        epw_dirs = binned.hourly_directions
    elif hourly_speeds is not None and hourly_directions is not None:
        binned = bin_wind_data(
            hourly_speeds,
            hourly_directions,
            directions_deg=sorted_angles,
            z_ref=z_ref,
            z0_site=z0_site,
        )
        epw_speeds = binned.hourly_speeds
        epw_dirs = binned.hourly_directions
    else:
        raise ValueError("Provide either epw_or_path or (hourly_speeds, hourly_directions).")

    return WindComfortResult.from_amplification_factors(
        identifier=identifier,
        points=points,
        sector_angles_deg=sorted_angles,
        amplification_by_sector=amplification_by_sector,
        epw_speeds=epw_speeds,
        epw_directions=epw_dirs,
        standard=core_std,
        mesh=mesh,
    )


# ---------------------------------------------------------------------------
# Psychrometrics (`w -> RH%`) & Spatial Outdoor UTCI (delegated to butterfly.comfort)
# ---------------------------------------------------------------------------


def universal_thermal_climate_index(
    ta_c: float,
    tr_c: float,
    vel_10m: float,
    rh_pct: float,
) -> float:
    """Compute Universal Thermal Climate Index (UTCI) [°C].

    Delegates to ``butterfly.comfort.compute_utci`` (which uses ``ladybug_comfort``
    when available, otherwise the exact Bröde et al. 2009 6th-order polynomial).
    """
    return _core_compute_utci(ta_c, tr_c, vel_10m, rh_pct)


@dataclass
class SpatialUTCIResult:
    """Per-point spatial outdoor UTCI result linked 1-to-1 with a ProbeResult."""

    identifier: str
    points: tuple[Point3D, ...]
    utci_c: list[float]
    categories: list[str]
    air_temp_c: list[float]
    mrt_c: list[float]
    rh_pct: list[float]
    wind_speed_ped: list[float]
    wind_speed_10m: list[float]
    mesh: Any = None

    def to_dict(self) -> dict[str, Any]:
        def _clean(vals: Sequence[float]) -> list[float | None]:
            return [None if (v is None or math.isnan(v)) else float(v) for v in vals]

        return {
            "type": "SpatialUTCIResult",
            "identifier": self.identifier,
            "points": [p.to_dict() for p in self.points],
            "utci_c": _clean(self.utci_c),
            "categories": list(self.categories),
            "air_temp_c": _clean(self.air_temp_c),
            "mrt_c": _clean(self.mrt_c),
            "rh_pct": _clean(self.rh_pct),
            "wind_speed_ped": _clean(self.wind_speed_ped),
            "wind_speed_10m": _clean(self.wind_speed_10m),
            "mesh": self.mesh.to_dict() if self.mesh is not None else None,
        }


def compute_spatial_utci(
    probe_result: ProbeResult,
    mrt_c: Union[float, Sequence[float]],
    *,
    velocity_field: str = "U",
    temperature_field: str = "T",
    humidity_field: str = "w",
    pressure_pa: float = 101325.0,
    pedestrian_height_m: float = 1.1,
    roughness_z0: float = 0.1,
    fallback_temp_c: float | None = None,
    fallback_rh_pct: float = 50.0,
    identifier: str | None = None,
) -> SpatialUTCIResult:
    """Compute spatial outdoor UTCI across a post-processed UMCF ``ProbeResult``.

    Delegates core psychrometrics and UTCI evaluation to ``butterfly.comfort``.
    Returns a :class:`SpatialUTCIResult` preserving 1-to-1 point indexing
    (with ``NaN`` / ``'Unknown'`` for out-of-domain probes).
    """
    core_res = _core_compute_spatial_utci(
        probe_result,
        mrt_c=mrt_c,
        relative_humidity_pct=fallback_rh_pct,
        default_air_temp_c=fallback_temp_c,
        pedestrian_height_m=pedestrian_height_m,
        roughness_z0=roughness_z0,
        velocity_field=velocity_field,
        temperature_field=temperature_field,
        humidity_field=humidity_field,
        pressure_pa=pressure_pa,
        identifier=identifier or f"{probe_result.identifier}_utci",
        nan_for_missing=True,
        title_case_categories=False,
    )
    return SpatialUTCIResult(
        identifier=core_res.identifier,
        points=core_res.points,
        utci_c=core_res.utci_c,
        categories=core_res.categories,
        air_temp_c=core_res.air_temp_c,
        mrt_c=core_res.mrt_c,
        rh_pct=core_res.rh_pct,
        wind_speed_ped=core_res.wind_speed_ped,
        wind_speed_10m=core_res.wind_speed_10m,
        mesh=core_res.mesh,
    )
