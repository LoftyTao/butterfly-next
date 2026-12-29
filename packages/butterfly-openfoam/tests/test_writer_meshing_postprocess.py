"""Unit tests for meshing, writer, postprocess, properties, and CLI modules."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any

from click.testing import CliRunner
from ladybug_geometry.geometry3d.face import Face3D
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
import pytest

from butterfly_openfoam.cli import openfoam as openfoam_cli
from butterfly_openfoam.meshing import (
    build_block_mesh_dict,
    build_cfmesh_dict,
    build_snappy_hex_mesh_dict,
    write_grouped_stl,
    write_meshing_files,
)
from butterfly_openfoam.postprocess import write_post_process_dicts
from butterfly_openfoam.properties import (
    BoundarySurfaceOpenFOAMProperties,
    ModelOpenFOAMProperties,
    ZoneOpenFOAMProperties,
)
from butterfly_openfoam.writer import write_openfoam_case
from butterfly_openfoam.wsl import WSLConfig


# ---------------------------------------------------------------------------
# Lightweight duck-typed Model fixtures matching butterfly-core #14 contract
# ---------------------------------------------------------------------------


class WallBC:
    def __init__(
        self,
        no_slip: bool = True,
        roughness_z0: float | None = None,
        roughness_ks: float | None = None,
        temperature_k: float | None = None,
        heat_flux_w_m2: float | None = None,
    ) -> None:
        self.no_slip = no_slip
        self.roughness_z0 = roughness_z0
        self.roughness_ks = roughness_ks
        self.roughness_cs = 0.5
        self.temperature_k = temperature_k
        self.heat_flux_w_m2 = heat_flux_w_m2


class VelocityInletBC:
    def __init__(
        self,
        velocity: Vector3D = Vector3D(2.0, 0.0, 0.0),
        temperature_k: float = 293.15,
        turbulence_intensity: float = 0.05,
        mixing_length: float = 0.1,
    ) -> None:
        self.velocity = velocity
        self.temperature_k = temperature_k
        self.turbulence_intensity = turbulence_intensity
        self.mixing_length = mixing_length
        self.humidity_ratio = None


class ABLInletBC:
    def __init__(self, reference_velocity: float = 5.0, roughness_z0: float = 0.2) -> None:
        self.reference_velocity = reference_velocity
        self.reference_height = 10.0
        self.roughness_z0 = roughness_z0
        self.ground_z = 0.0
        self.flow_direction = Vector3D(1.0, 0.0, 0.0)
        self.z_direction = Vector3D(0.0, 0.0, 1.0)
        self.temperature_k = 293.15
        self.humidity_ratio = None


class PressureOutletBC:
    def __init__(self, gauge_pressure: float = 0.0) -> None:
        self.gauge_pressure = gauge_pressure
        self.temperature_k = 293.15
        self.backflow_prevention = True
        self.humidity_ratio = None


class SymmetryBC:
    def __init__(self, planar: bool = True) -> None:
        self.planar = planar


@dataclass
class _StubSurface:
    identifier: str
    geometry: Any
    boundary_condition: Any
    refinement_level: tuple[int, int] = (1, 2)
    n_surface_layers: int = 0


@dataclass
class _StubBBox:
    min_point: Point3D
    max_point: Point3D


@dataclass
class _StubRefinement:
    identifier: str
    bounding_box: _StubBBox
    mode: str = "inside"
    levels: list[tuple[float, int]] = field(default_factory=lambda: [(1e15, 2)])


@dataclass
class _StubBlockMesh:
    min_point: Point3D
    max_point: Point3D
    cell_size: float = 1.0
    n_cells: tuple[int, int, int] | None = None
    grading: tuple[float, float, float] = (1.0, 1.0, 1.0)


@dataclass
class _StubLayers:
    enabled: bool = True
    n_surface_layers: int = 3
    expansion_ratio: float = 1.2
    final_layer_thickness: float = 0.5
    first_layer_thickness: float | None = 0.02
    min_thickness: float = 0.05
    relative_sizes: bool = False
    feature_angle: float = 60.0
    n_layer_iter: int = 50


@dataclass
class _StubSnappy:
    castellated_mesh: bool = True
    snap: bool = True
    add_layers: bool = True
    location_in_mesh: Point3D | None = field(default_factory=lambda: Point3D(0.5, 0.5, 2.5))
    max_local_cells: int = 100000
    max_global_cells: int = 2000000
    min_refinement_cells: int = 10
    n_cells_between_levels: int = 3
    resolve_feature_angle: float = 30.0
    feature_included_angle: float = 150.0
    explicit_feature_snap: bool = True
    n_smooth_patch: int = 3
    snap_tolerance: float = 2.0
    n_solve_iter: int = 30
    n_relax_iter: int = 5
    n_feature_snap_iter: int = 10
    layers: _StubLayers = field(default_factory=_StubLayers)


@dataclass
class _StubMeshSettings:
    backend: str = "snappyHexMesh"
    block_mesh: _StubBlockMesh = field(
        default_factory=lambda: _StubBlockMesh(Point3D(0, 0, 0), Point3D(10, 4, 4), n_cells=(10, 4, 4))
    )
    snappy_hex_mesh: _StubSnappy = field(default_factory=_StubSnappy)
    cf_mesh: Any = None
    quality_thresholds: Any = None
    n_processors: int = 1


class KOmegaSST:
    regime = "RAS"
    model_name = "kOmegaSST"
    wall_treatment = "standard"


class KEpsilon:
    regime = "RAS"
    model_name = "kEpsilon"
    wall_treatment = "standard"


class Laminar:
    regime = "laminar"
    model_name = "laminar"


@dataclass
class _StubFluid:
    kinematic_viscosity: float = 1.5e-5
    dynamic_viscosity: float = 1.82e-5
    thermal_expansion_beta: float = 3.33e-3
    reference_temperature_k: float = 293.15
    reference_pressure: float = 101325.0
    prandtl: float = 0.71
    turbulent_prandtl: float = 0.85
    specific_heat_cp: float = 1005.0
    molecular_weight: float = 28.96
    gravity: Vector3D = field(default_factory=lambda: Vector3D(0, 0, -9.81))
    buoyancy_model: str = "none"


@dataclass
class _StubSolverSettings:
    solver: str = "incompressibleFluid"
    dialect: str = "foundation_v13"
    steady: bool = True
    end_time: int = 100
    delta_t: int = 1
    write_interval: int = 50
    turbulence_model: Any = field(default_factory=KOmegaSST)
    fluid_properties: _StubFluid = field(default_factory=_StubFluid)
    residual_controls: dict[str, float] = field(default_factory=dict)
    relaxation_factors: dict[str, float] = field(default_factory=dict)
    n_non_orthogonal_correctors: int = 1
    init_with_potential_foam: bool = False
    schemes_preset: str = "standard_second_order"
    n_processors: int = 1


@dataclass
class _StubProbeCloud:
    identifier: str
    points: list[Point3D]
    fields: list[str] = field(default_factory=lambda: ["U", "p"])
    mesh: Any = None
    interpolation_scheme: str = "cellPoint"


@dataclass
class _StubCuttingPlane:
    identifier: str
    origin: Point3D
    normal: Vector3D
    fields: list[str] = field(default_factory=lambda: ["U", "p"])
    interpolate: bool = True
    offsets: list[float] = field(default_factory=list)


@dataclass
class _StubPostProcess:
    probe_clouds: list[_StubProbeCloud] = field(default_factory=list)
    cutting_planes: list[_StubCuttingPlane] = field(default_factory=list)
    iso_surfaces: list[Any] = field(default_factory=list)
    patch_samples: list[Any] = field(default_factory=list)
    stream_lines: list[Any] = field(default_factory=list)
    set_format: str = "raw"
    surface_format: str = "vtk"


@dataclass
class _StubModel:
    identifier: str
    surfaces: list[_StubSurface]
    mesh_settings: _StubMeshSettings = field(default_factory=_StubMeshSettings)
    solver_settings: _StubSolverSettings = field(default_factory=_StubSolverSettings)
    refinement_regions: list[_StubRefinement] = field(default_factory=list)
    post_process: _StubPostProcess = field(default_factory=_StubPostProcess)
    units: str = "Meters"
    study_type: str = "outdoor"


def _make_box_model(
    *,
    buoyant: bool = False,
    abl: bool = False,
    dialect: str = "foundation_v13",
    n_processors: int = 1,
) -> _StubModel:
    # 10x4x4 box surfaces
    inlet_face = Face3D([Point3D(0, 0, 0), Point3D(0, 4, 0), Point3D(0, 4, 4), Point3D(0, 0, 4)])
    outlet_face = Face3D([Point3D(10, 0, 0), Point3D(10, 4, 0), Point3D(10, 4, 4), Point3D(10, 0, 4)])
    front_face = Face3D([Point3D(0, 0, 0), Point3D(10, 0, 0), Point3D(10, 0, 4), Point3D(0, 0, 4)])
    back_face = Face3D([Point3D(0, 4, 0), Point3D(10, 4, 0), Point3D(10, 4, 4), Point3D(0, 4, 4)])
    ground_face = Face3D([Point3D(0, 0, 0), Point3D(10, 0, 0), Point3D(10, 4, 0), Point3D(0, 4, 0)])
    top_face = Face3D([Point3D(0, 0, 4), Point3D(10, 0, 4), Point3D(10, 4, 4), Point3D(0, 4, 4)])

    inlet_bc = ABLInletBC(5.0, 0.1) if abl else VelocityInletBC(Vector3D(2.0, 0.0, 0.0))
    ground_bc = WallBC(roughness_z0=0.1 if abl else None, temperature_k=305.0 if buoyant else None)

    surfaces = [
        _StubSurface("inlet", inlet_face, inlet_bc),
        _StubSurface("outlet", outlet_face, PressureOutletBC()),
        _StubSurface("front", front_face, SymmetryBC()),
        _StubSurface("back", back_face, SymmetryBC()),
        _StubSurface("ground", ground_face, ground_bc, n_surface_layers=3),
        _StubSurface("top", top_face, WallBC(no_slip=False)),
    ]

    fp = _StubFluid(buoyancy_model="incompressiblePerfectGas" if buoyant else "none")
    ss = _StubSolverSettings(
        solver="fluid" if buoyant else "incompressibleFluid",
        dialect=dialect,
        turbulence_model=KEpsilon() if abl else KOmegaSST(),
        fluid_properties=fp,
        n_processors=n_processors,
    )
    ms = _StubMeshSettings(n_processors=n_processors)
    pp = _StubPostProcess(
        probe_clouds=[
            _StubProbeCloud("pedestrian", [Point3D(2, 2, 1.5), Point3D(5, 2, 1.5), Point3D(99, 99, 99)])
        ],
        cutting_planes=[_StubCuttingPlane("z15", Point3D(5, 2, 1.5), Vector3D(0, 0, 1))],
    )
    refs = [_StubRefinement("focus_box", _StubBBox(Point3D(2, 1, 0), Point3D(8, 3, 2)))]
    return _StubModel("test_box", surfaces, ms, ss, refs, pp)


# ---------------------------------------------------------------------------
# Writer & Meshing tests
# ---------------------------------------------------------------------------


def test_write_openfoam_case_foundation_v13_abl(tmp_path: Path) -> None:
    model = _make_box_model(abl=True, dialect="foundation_v13", n_processors=4)
    case_dir = write_openfoam_case(model, tmp_path / "abl_case")

    # Verify OF13 files
    assert (case_dir / "constant" / "momentumTransport").is_file()
    assert (case_dir / "constant" / "physicalProperties").is_file()
    assert (case_dir / "constant" / "triSurface" / "test_box.stl").is_file()
    assert (case_dir / "constant" / "geometry" / "test_box.stl").is_file()
    assert (case_dir / "system" / "surfaceFeaturesDict").is_file()
    assert (case_dir / "system" / "snappyHexMeshDict").is_file()
    assert (case_dir / "system" / "blockMeshDict").is_file()
    assert (case_dir / "system" / "decomposeParDict").is_file()

    # Verify controlDict has OF13 `solver` and NO pre-run `probes`!
    cd = (case_dir / "system" / "controlDict").read_text(encoding="utf-8")
    assert "solver           incompressibleFluid;" in cd
    assert "probes" not in cd
    solution = (case_dir / "system" / "fvSolution").read_text(encoding="utf-8")
    assert "potentialFlow" in solution and "PhiRefCell" in solution
    assert "\n    Phi\n" in solution

    # Verify ABL BCs in 0/U, 0/k, 0/epsilon, 0/nut
    u_txt = (case_dir / "0" / "U").read_text(encoding="utf-8")
    assert "atmBoundaryLayerInletVelocity" in u_txt
    k_txt = (case_dir / "0" / "k").read_text(encoding="utf-8")
    assert "atmBoundaryLayerInletK" in k_txt
    eps_txt = (case_dir / "0" / "epsilon").read_text(encoding="utf-8")
    assert "atmBoundaryLayerInletEpsilon" in eps_txt
    nut_txt = (case_dir / "0" / "nut").read_text(encoding="utf-8")
    assert "nutkAtmRoughWallFunction" in nut_txt

    # Verify snappyHexMeshDict has layers & refinement box
    shm_txt = (case_dir / "system" / "snappyHexMeshDict").read_text(encoding="utf-8")
    assert "firstLayerThickness" in shm_txt
    assert "expansionRatio" in shm_txt
    assert "focus_box" in shm_txt


def test_write_openfoam_case_buoyant_and_esi(tmp_path: Path) -> None:
    # Buoyant OF13
    model_b = _make_box_model(buoyant=True, dialect="foundation_v13")
    c_b = write_openfoam_case(model_b, tmp_path / "buoyant_of13")
    assert (c_b / "constant" / "g").is_file()
    assert (c_b / "0" / "T").is_file()
    assert (c_b / "0" / "p_rgh").is_file()
    assert (c_b / "0" / "alphat").is_file()
    assert (c_b / "system" / "fvConstraints").is_file()
    assert "305" in (c_b / "0" / "T").read_text(encoding="utf-8")

    # ESI v2412
    model_e = _make_box_model(abl=True, dialect="esi_v2412")
    c_e = write_openfoam_case(model_e, tmp_path / "abl_esi")
    assert (c_e / "constant" / "turbulenceProperties").is_file()
    assert (c_e / "constant" / "transportProperties").is_file()
    assert (c_e / "system" / "surfaceFeatureExtractDict").is_file()
    assert "application      simpleFoam;" in (c_e / "system" / "controlDict").read_text(encoding="utf-8")
    assert "atmNutkWallFunction" in (c_e / "0" / "nut").read_text(encoding="utf-8")

    # cfMesh optional dict
    cf_dict = build_cfmesh_dict(model_e, dialect="esi_v2412")
    assert "maxCellSize" in cf_dict.to_string()


def test_write_post_process_dicts(tmp_path: Path) -> None:
    model = _make_box_model(dialect="foundation_v13")
    written = write_post_process_dicts(model, tmp_path)
    assert "bfPostProbes" in written
    assert "bfPostSurfaces" in written
    p_txt = written["bfPostProbes"].read_text(encoding="utf-8")
    assert "type             points;" in p_txt
    assert "(99 99 99)" in p_txt
    s_txt = written["bfPostSurfaces"].read_text(encoding="utf-8")
    assert "type             cutPlane;" in s_txt


def test_extension_properties_roundtrip() -> None:
    mp = ModelOpenFOAMProperties(None, dialect="esi_v2412", extra_control_dict={"writePrecision": 8})
    mp2 = ModelOpenFOAMProperties.from_dict(mp.to_dict())
    assert mp.is_equivalent(mp2)
    assert mp.duplicate().is_equivalent(mp)
    mp.reset_to_default()
    assert mp.dialect == "foundation_v13"

    sp = BoundarySurfaceOpenFOAMProperties(None, patch_type_override="wall", extra_field_bcs={"U": {"type": "slip"}})
    sp2 = BoundarySurfaceOpenFOAMProperties.from_dict(sp.to_dict())
    assert sp.is_equivalent(sp2)

    zp = ZoneOpenFOAMProperties(None, cell_zone_name="canopy_1")
    zp2 = ZoneOpenFOAMProperties.from_dict(zp.to_dict())
    assert zp.is_equivalent(zp2)


def test_cli_help_commands() -> None:
    runner = CliRunner()
    res = runner.invoke(openfoam_cli, ["--help"])
    assert res.exit_code == 0
    for cmd in ("check-env", "write", "mesh", "run", "postprocess"):
        assert cmd in res.output


def test_blockmesh_patch_alignment_and_fallback_field_entries(tmp_path: Path) -> None:
    """Verify pure blockMesh matches arbitrary 6-surface IDs AND always populates fallback patches."""
    # 1. Six outer box faces with arbitrary IDs (surface_0..5) and slightly padded blockMesh
    f_minx = Face3D([Point3D(0, 0, 0), Point3D(0, 4, 0), Point3D(0, 4, 3), Point3D(0, 0, 3)])
    f_maxx = Face3D([Point3D(5, 0, 0), Point3D(5, 4, 0), Point3D(5, 4, 3), Point3D(5, 0, 3)])
    f_miny = Face3D([Point3D(0, 0, 0), Point3D(5, 0, 0), Point3D(5, 0, 3), Point3D(0, 0, 3)])
    f_maxy = Face3D([Point3D(0, 4, 0), Point3D(5, 4, 0), Point3D(5, 4, 3), Point3D(0, 4, 3)])
    f_minz = Face3D([Point3D(0, 0, 0), Point3D(5, 0, 0), Point3D(5, 4, 0), Point3D(0, 4, 0)])
    f_maxz = Face3D([Point3D(0, 0, 3), Point3D(5, 0, 3), Point3D(5, 4, 3), Point3D(0, 4, 3)])

    surfaces = [
        _StubSurface("surface_0", f_minx, VelocityInletBC(Vector3D(1.0, 0.0, 0.0))),
        _StubSurface("surface_1", f_maxx, PressureOutletBC()),
        _StubSurface("surface_2", f_miny, WallBC()),
        _StubSurface("surface_3", f_maxy, WallBC()),
        _StubSurface("surface_4", f_minz, WallBC()),
        _StubSurface("surface_5", f_maxz, WallBC()),
    ]
    ms = _StubMeshSettings(
        backend="blockMesh",
        block_mesh=_StubBlockMesh(Point3D(-0.1, -0.1, -0.1), Point3D(5.1, 4.1, 3.1), n_cells=(5, 4, 3)),
    )
    model = _StubModel("arb_box", surfaces, ms, _StubSolverSettings())
    case_dir = write_openfoam_case(model, tmp_path / "arb_box_case")
    bm_txt = (case_dir / "system" / "blockMeshDict").read_text(encoding="utf-8")
    for idx in range(6):
        assert f"surface_{idx}" in bm_txt
    assert "ground" not in bm_txt

    # 2. Partial surfaces with backend='blockMesh' -> fallback patches (ground, top, front, back)
    #    MUST be written into 0/U, 0/p, 0/k, 0/omega so foamRun never fails with missing patchField!
    partial_model = _StubModel(
        "partial_box",
        [_StubSurface("my_inlet", f_minx, VelocityInletBC()), _StubSurface("my_outlet", f_maxx, PressureOutletBC())],
        _StubMeshSettings(
            backend="blockMesh",
            block_mesh=_StubBlockMesh(Point3D(0, 0, 0), Point3D(5, 4, 3), n_cells=(5, 4, 3)),
        ),
        _StubSolverSettings(),
    )
    p_dir = write_openfoam_case(partial_model, tmp_path / "partial_case")
    for field_name in ("U", "p", "k", "omega", "nut"):
        ftxt = (p_dir / "0" / field_name).read_text(encoding="utf-8")
        for fb in ("ground", "top", "front", "back", "my_inlet", "my_outlet"):
            assert fb in ftxt, f"Missing patchField entry {fb!r} in 0/{field_name}"

    # 3. Wind-tunnel ordering: smaller building base at z=0 before larger ground at z=0 -> ground wins minZ!
    small_bldg_base = Face3D([Point3D(2, 1, 0), Point3D(3, 1, 0), Point3D(3, 2, 0), Point3D(2, 2, 0)])
    wt_model = _StubModel(
        "wt_order",
        [_StubSurface("bldg_bottom", small_bldg_base, WallBC()), _StubSurface("ground", f_minz, WallBC())],
        _StubMeshSettings(
            backend="snappyHexMesh",
            block_mesh=_StubBlockMesh(Point3D(0, 0, 0), Point3D(5, 4, 3), n_cells=(5, 4, 3)),
        ),
        _StubSolverSettings(),
    )
    wt_bm = build_block_mesh_dict(wt_model).to_string()
    assert "ground" in wt_bm
    assert "bldg_bottom" not in wt_bm


def test_carbonfly_co2_breathing_recirculation_writers(tmp_path: Path) -> None:
    """Verify 0/CO2, codedFixedValue breathing, RecirculationBC, system/functions, and ESI/multicomponent."""
    from butterfly.boundarycondition import (
        HumanRespirationBC,
        PressureOutletBC as CoreOutletBC,
        RecirculationBC,
        VelocityInletBC as CoreInletBC,
        WallBC as CoreWallBC,
    )
    from butterfly.mesh import BlockMeshSettings, MeshSettings
    from butterfly.model import Model as CoreModel
    from butterfly.solver import IndoorCO2Recipe
    from butterfly.surface import BoundarySurface

    f_minx = Face3D([Point3D(0, 0, 0), Point3D(0, 4, 0), Point3D(0, 4, 3), Point3D(0, 0, 3)])
    f_maxx = Face3D([Point3D(5, 0, 0), Point3D(5, 4, 0), Point3D(5, 4, 3), Point3D(5, 0, 3)])
    f_miny = Face3D([Point3D(0, 0, 0), Point3D(5, 0, 0), Point3D(5, 0, 3), Point3D(0, 0, 3)])
    f_maxy = Face3D([Point3D(0, 4, 0), Point3D(5, 4, 0), Point3D(5, 4, 3), Point3D(0, 4, 3)])
    f_minz = Face3D([Point3D(0, 0, 0), Point3D(5, 0, 0), Point3D(5, 4, 0), Point3D(0, 4, 0)])
    f_maxz = Face3D([Point3D(0, 0, 3), Point3D(5, 0, 3), Point3D(5, 4, 3), Point3D(0, 4, 3)])

    resp_sin = HumanRespirationBC.from_persily_de_jonge(
        activity_met=1.2, direction=Vector3D(0, 1, 0), transient_sinusoidal=True
    )
    model = CoreModel(
        "carbonfly_writer_test",
        surfaces=[
            BoundarySurface("supply", f_minx, CoreInletBC(velocity=(0.5, 0, 0), co2_ppm=420.0)),
            BoundarySurface("exhaust", f_maxx, CoreOutletBC(co2_ppm=420.0)),
            BoundarySurface("mouth", f_miny, resp_sin),
            BoundarySurface(
                "ac_supply",
                f_maxy,
                RecirculationBC(pair_patch="ac_return", role="supply", filtration_efficiency=0.25),
            ),
            BoundarySurface("ac_return", f_minz, RecirculationBC(pair_patch="ac_supply", role="return")),
            BoundarySurface("ceiling", f_maxz, CoreWallBC()),
        ],
        mesh_settings=MeshSettings(
            backend="blockMesh",
            block_mesh=BlockMeshSettings(Point3D(0, 0, 0), Point3D(5, 4, 3), n_cells=(5, 4, 3)),
        ),
        solver_settings=IndoorCO2Recipe(
            buoyant=True, steady=False, ambient_co2_ppm=420.0, co2_diffusivity=1.6e-5
        ).to_solver_settings(),
        study_type="indoor",
    )

    c_of13 = write_openfoam_case(model, tmp_path / "co2_of13")
    co2_txt = (c_of13 / "0" / "CO2").read_text(encoding="utf-8")
    assert "dimensions       [0 0 0 0 0 0 0];" in co2_txt
    assert "internalField    uniform 420;" in co2_txt
    assert "filtration_efficiency=0.25" in co2_txt
    assert "uniform 315;" in co2_txt  # 420 * (1 - 0.25)

    u_txt = (c_of13 / "0" / "U").read_text(encoding="utf-8")
    assert "codedFixedValue" in u_txt
    assert "Foam::sin" in u_txt
    assert "pressureInletOutletVelocity" in u_txt

    fn_txt = (c_of13 / "system" / "functions").read_text(encoding="utf-8")
    assert "#includeFunc scalarTransport(CO2, diffusivity=constant, D=1.6e-05)" in fn_txt

    fvs_txt = (c_of13 / "system" / "fvSchemes").read_text(encoding="utf-8")
    assert "div(phi,CO2)" in fvs_txt
    assert "laplacian(DCO2,CO2)" in fvs_txt

    fvsol_txt = (c_of13 / "system" / "fvSolution").read_text(encoding="utf-8")
    assert "CO2" in fvsol_txt and "CO2Final" in fvsol_txt

    # ESI dialect check
    c_esi = write_openfoam_case(model, tmp_path / "co2_esi", dialect="esi_v2412")
    esi_fn = (c_esi / "system" / "functions").read_text(encoding="utf-8")
    assert "type             scalarTransport;" in esi_fn
    assert "field            CO2;" in esi_fn

    # MulticomponentFluid check (chemistry off)
    model_mc = model.duplicate()
    model_mc.solver_settings = IndoorCO2Recipe(multicomponent=True).to_solver_settings()
    c_mc = write_openfoam_case(model_mc, tmp_path / "co2_mc")
    assert "solver           multicomponentFluid;" in (c_mc / "system" / "controlDict").read_text(encoding="utf-8")
    chem_txt = (c_mc / "constant" / "chemistryProperties").read_text(encoding="utf-8")
    assert "chemistry        false;" in chem_txt


def test_padded_indoor_snappy_bounding_box_and_location_in_mesh(tmp_path: Path) -> None:
    """Verify padded indoor snappyHexMesh emits single boundingBox(wall) and room-center locationInMesh."""
    # Indoor room envelope at [1, 5] x [2, 5] x [0, 3] with diffusers named 'inlet' and 'outlet'
    room_inlet = Face3D([Point3D(1, 3, 2), Point3D(1, 4, 2), Point3D(1, 4, 2.5), Point3D(1, 3, 2.5)])
    room_outlet = Face3D([Point3D(5, 3, 0.5), Point3D(5, 4, 0.5), Point3D(5, 4, 1.0), Point3D(5, 3, 1.0)])
    room_floor = Face3D([Point3D(1, 2, 0), Point3D(5, 2, 0), Point3D(5, 5, 0), Point3D(1, 5, 0)])
    room_ceil = Face3D([Point3D(1, 2, 3), Point3D(5, 2, 3), Point3D(5, 5, 3), Point3D(1, 5, 3)])
    room_wall_y0 = Face3D([Point3D(1, 2, 0), Point3D(5, 2, 0), Point3D(5, 2, 3), Point3D(1, 2, 3)])
    room_wall_y1 = Face3D([Point3D(1, 5, 0), Point3D(5, 5, 0), Point3D(5, 5, 3), Point3D(1, 5, 3)])

    surfaces = [
        _StubSurface("inlet", room_inlet, VelocityInletBC(Vector3D(1.5, 0.0, 0.0))),
        _StubSurface("outlet", room_outlet, PressureOutletBC()),
        _StubSurface("floor", room_floor, WallBC()),
        _StubSurface("ceiling", room_ceil, WallBC()),
        _StubSurface("wall_south", room_wall_y0, WallBC()),
        _StubSurface("wall_north", room_wall_y1, WallBC()),
    ]
    # Heavily padded outer blockMesh shell [-2, 8] x [-2, 9] x [-2, 7] -> 0 outer box faces match room
    ms = _StubMeshSettings(
        backend="snappyHexMesh",
        block_mesh=_StubBlockMesh(Point3D(-2, -2, -2), Point3D(8, 9, 7), n_cells=(20, 22, 18)),
        snappy_hex_mesh=_StubSnappy(location_in_mesh=None),
    )
    indoor_model = _StubModel(
        "padded_indoor_room",
        surfaces,
        ms,
        _StubSolverSettings(),
        study_type="indoor",
    )

    case_dir = write_openfoam_case(indoor_model, tmp_path / "padded_indoor_case")

    # (a) blockMeshDict has a single 'boundingBox' wall patch with all 6 faces and ZERO collisions
    bm_txt = (case_dir / "system" / "blockMeshDict").read_text(encoding="utf-8")
    assert bm_txt.count("boundingBox") == 1
    assert "type wall;" in bm_txt
    for face_quad in (
        "(0 4 7 3)",
        "(1 2 6 5)",
        "(0 1 5 4)",
        "(3 7 6 2)",
        "(0 3 2 1)",
        "(4 5 6 7)",
    ):
        assert face_quad in bm_txt
    for forbidden in ("inlet", "outlet", "symmetry", "front", "back", "ground", "top"):
        assert forbidden not in bm_txt

    # Indoor diffusers 'inlet' and 'outlet' are NOT stripped from STL or snappyHexMeshDict
    stl_txt = (case_dir / "constant" / "triSurface" / "padded_indoor_room.stl").read_text(encoding="utf-8")
    assert "solid inlet" in stl_txt
    assert "solid outlet" in stl_txt

    # 0/U has 'boundingBox' (wall) and indoor 'inlet'/'outlet', with zero stray symmetry patches
    u_txt = (case_dir / "0" / "U").read_text(encoding="utf-8")
    assert "boundingBox" in u_txt
    assert "inlet" in u_txt
    assert "outlet" in u_txt
    assert "symmetry" not in u_txt
    assert "front" not in u_txt
    assert "back" not in u_txt

    # (b) Default locationInMesh is the surface bounding-box midpoint (3.0, 3.5, 1.5), strictly inside room
    shm_file = build_snappy_hex_mesh_dict(indoor_model)
    loc = shm_file.data["castellatedMeshControls"]["locationInMesh"]
    assert loc == pytest.approx((3.0, 3.5, 1.5))
    assert 1.0 < loc[0] < 5.0
    assert 2.0 < loc[1] < 5.0
    assert 0.0 < loc[2] < 3.0

    # (c) Outdoor model with identical geometry/padding keeps legacy defaults & outdoor locationInMesh
    outdoor_model = _StubModel(
        "padded_outdoor_box",
        surfaces,
        ms,
        _StubSolverSettings(),
        study_type="outdoor",
    )
    out_bm_txt = build_block_mesh_dict(outdoor_model).to_string()
    assert "boundingBox" not in out_bm_txt
    assert "inlet" in out_bm_txt
    assert "outlet" in out_bm_txt
    assert "type symmetry;" in out_bm_txt

    out_loc = build_snappy_hex_mesh_dict(outdoor_model).data["castellatedMeshControls"]["locationInMesh"]
    assert out_loc == pytest.approx((-2.0 + 0.1 * 10.0, -2.0 + 0.1 * 11.0, -2.0 + 0.85 * 9.0))

    # (d) Unpadded indoor snappyHexMesh (surface coincides with outer box) keeps matched patches
    unpadded_ms = _StubMeshSettings(
        backend="snappyHexMesh",
        block_mesh=_StubBlockMesh(Point3D(1, 2, 0), Point3D(5, 5, 3), n_cells=(8, 6, 6)),
        snappy_hex_mesh=_StubSnappy(location_in_mesh=None),
    )
    unpadded_indoor = _StubModel(
        "unpadded_indoor_room",
        surfaces,
        unpadded_ms,
        _StubSolverSettings(),
        study_type="indoor",
    )
    unpadded_bm_txt = build_block_mesh_dict(unpadded_indoor).to_string()
    assert "boundingBox" not in unpadded_bm_txt
    assert "floor" in unpadded_bm_txt
    assert "ceiling" in unpadded_bm_txt

