"""Unit and live WSL2 OpenFOAM Foundation v13 ``foamMultiRun`` tests.

Covers:
- OF13 dialect multi-region attributes
- Multi-region case writer (``regionSolvers``, ``heSolidThermo``, ``coupledTemperature``,
  ``createZonesDict``, per-region ``fvSchemes`` / ``fvSolution``, UMCF & Carbonfly dicts)
- Duck-typed dict and object inputs
- CLI commands (``write-multiregion``, ``run-multiregion``, ``postprocess --region``)
- 3 LIVE WSL2 OpenFOAM v13 ``foamMultiRun`` integration tests:
  1. ``air (fluid)`` + ``ground_solid (solid)`` steady & transient CHT + ``checkMesh -region`` + ``postprocess_case(..., region="air")``
  2. ``air (urbanMicroclimate)`` + ``ground_solid (solid)`` UMCF + solar + grass + coupled conduction
  3. ``air (multicomponentFluid)`` + ``wall_solid (solid)`` Carbonfly CO2 + conductive wall CHT
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import re
from typing import Any

from click.testing import CliRunner
import pytest

from butterfly_openfoam import (
    postprocess_case,
    run_multiregion_case,
    run_multiregion_mesh,
    write_multiregion_case,
)
from butterfly_openfoam.cli import openfoam as openfoam_cli
from butterfly_openfoam.dialect import ESI_V2412, FOUNDATION_V13, get_dialect
from butterfly_openfoam.multiregion import parse_region_solvers
from butterfly_openfoam.postprocess import write_probe_cloud_dict
from butterfly_openfoam.wsl import WSLConfig, detect_environment


# ---------------------------------------------------------------------------
# Lightweight duck-typed test fixtures (independent of butterfly-core)
# ---------------------------------------------------------------------------


@dataclass
class _StubSolidMaterial:
    name: str = "concrete"
    density: float = 2300.0
    specific_heat_cv: float = 880.0
    thermal_conductivity: float = 1.4
    mol_weight: float = 60.0


@dataclass
class _StubRegionSpec:
    name: str
    solver: str
    cell_zone_box: tuple[tuple[float, float, float], tuple[float, float, float]] | None = None
    solid_material: Any = None
    initial_temperature_k: float | None = None
    outer_temperature_k: float | None = None
    interface_heat_flux_w_m2: float | None = None
    thickness_layers: list[float] | None = None
    kappa_layers: list[float] | None = None
    initial_co2_ppm: float | None = None
    initial_humidity_ratio: float | None = None


@dataclass
class _StubMultiRegionSettings:
    regions: list[Any]
    n_outer_correctors: int = 2
    n_energy_correctors: int = 1


@dataclass
class _StubBlockMesh:
    min_point: tuple[float, float, float]
    max_point: tuple[float, float, float]
    n_cells: tuple[int, int, int] = (4, 2, 4)
    cell_size: float = 1.0
    grading: tuple[float, float, float] = (1.0, 1.0, 1.0)


@dataclass
class _StubMeshSettings:
    backend: str = "blockMesh"
    block_mesh: Any = None
    n_processors: int = 1


@dataclass
class _StubFluidProperties:
    reference_temperature_k: float = 293.15
    reference_pressure: float = 100000.0
    molecular_weight: float = 28.96
    specific_heat_cp: float = 1005.0
    dynamic_viscosity: float = 1.82e-5
    prandtl: float = 0.71
    gravity: tuple[float, float, float] = (0.0, 0.0, -9.81)
    buoyancy_model: str = "perfectGas"


class KEpsilon:
    regime = "RAS"
    model_name = "kEpsilon"


class KOmegaSST:
    regime = "RAS"
    model_name = "kOmegaSST"


class Laminar:
    regime = "laminar"
    model_name = "laminar"


class VelocityInletBC:
    def __init__(
        self,
        velocity=(1.0, 0.0, 0.0),
        temperature_k=300.0,
        co2_ppm=None,
        humidity_ratio=None,
    ):
        self.velocity = velocity
        self.temperature_k = temperature_k
        self.turbulence_intensity = 0.05
        self.mixing_length = 0.1
        self.co2_ppm = co2_ppm
        self.humidity_ratio = humidity_ratio


class PressureOutletBC:
    def __init__(self, gauge_pressure=0.0, temperature_k=295.0, co2_ppm=None, humidity_ratio=None):
        self.gauge_pressure = gauge_pressure
        self.temperature_k = temperature_k
        self.backflow_prevention = True
        self.co2_ppm = co2_ppm
        self.humidity_ratio = humidity_ratio


class WallBC:
    def __init__(self, no_slip=True, temperature_k=None):
        self.no_slip = no_slip
        self.temperature_k = temperature_k
        self.heat_flux_w_m2 = None
        self.roughness_z0 = None
        self.roughness_ks = None


class SymmetryBC:
    def __init__(self, planar=False):
        self.planar = planar


@dataclass
class _StubSurface:
    identifier: str
    boundary_condition: Any
    geometry: Any = None


@dataclass
class _StubSolverSettings:
    steady: bool = True
    end_time: float = 5
    delta_t: float = 1
    write_interval: float = 5
    turbulence_model: Any = field(default_factory=KEpsilon)
    fluid_properties: Any = field(default_factory=_StubFluidProperties)
    schemes_preset: str = "robust_first_order"
    n_non_orthogonal_correctors: int = 0
    n_processors: int = 1
    multi_region: Any = None
    ambient_co2_ppm: float = 420.0


@dataclass
class _StubProbeCloud:
    identifier: str
    points: list[tuple[float, float, float]]
    fields: list[str]
    interpolation_scheme: str = "cellPoint"
    mesh: Any = None


@dataclass
class _StubPostProcess:
    probe_clouds: list[Any] = field(default_factory=list)
    cutting_planes: list[Any] = field(default_factory=list)
    iso_surfaces: list[Any] = field(default_factory=list)
    patch_samples: list[Any] = field(default_factory=list)
    stream_lines: list[Any] = field(default_factory=list)
    set_format: str = "raw"
    surface_format: str = "vtk"


@dataclass
class _StubModel:
    identifier: str
    solver_settings: Any
    mesh_settings: Any = None
    surfaces: list[Any] = field(default_factory=list)
    properties: Any = None
    post_process: Any = None
    units: str = "Meters"


def _wsl_of13_available() -> bool:
    info = detect_environment(WSLConfig())
    return info.wsl_available and info.openfoam_available


def _wsl_umcf_available() -> bool:
    info = detect_environment(WSLConfig())
    return info.wsl_available and info.openfoam_available and info.umcf_available


# ---------------------------------------------------------------------------
# Unit tests (no WSL2 required)
# ---------------------------------------------------------------------------


def test_dialect_multiregion_attributes() -> None:
    dl = get_dialect("foundation_v13")
    assert dl is FOUNDATION_V13
    assert dl.multi_region_executable == "foamMultiRun"
    assert dl.solid_thermo_type == "heSolidThermo"
    assert dl.coupled_temp_bc == "coupledTemperature"
    assert dl.zone_tool == "createZones"

    esi = get_dialect("esi_v2412")
    assert esi is ESI_V2412
    assert esi.multi_region_executable == "chtMultiRegionFoam"
    assert esi.zone_tool == "topoSet"

    cmd = dl.post_process_command("bfPostProbes", latest_time=True, region="air")
    assert cmd == ["foamPostProcess", "-func", "bfPostProbes", "-latestTime", "-region", "air"]


def test_write_multiregion_requires_at_least_two_regions(tmp_path: Path) -> None:
    model = _StubModel(
        identifier="single_reg",
        solver_settings=_StubSolverSettings(
            multi_region=_StubMultiRegionSettings(
                regions=[_StubRegionSpec("air", "fluid")]
            )
        ),
    )
    with pytest.raises(ValueError, match="at least 2 regions"):
        write_multiregion_case(model, tmp_path / "bad_case")

    with pytest.raises(ValueError, match="multi-region"):
        write_multiregion_case(_StubModel("no_mr", _StubSolverSettings()), tmp_path / "no_mr")


def test_write_multiregion_cht_dictionaries_and_dict_duck_typing(tmp_path: Path) -> None:
    """Verify OF13 regionSolvers, heSolidThermo, coupledTemperature, createZonesDict, fvSolution."""
    dict_model = {
        "identifier": "dict_cht",
        "units": "Meters",
        "mesh_settings": {
            "block_mesh": {
                "min_point": (0, 0, -1),
                "max_point": (4, 2, 2),
                "n_cells": (4, 2, 6),
            }
        },
        "solver_settings": {
            "steady": True,
            "end_time": 10,
            "delta_t": 1,
            "write_interval": 5,
            "n_processors": 2,
            "multi_region": {
                "n_outer_correctors": 3,
                "n_energy_correctors": 2,
                "regions": [
                    {
                        "name": "air",
                        "solver": "fluid",
                        "cell_zone_box": ((0, 0, 0), (4, 2, 2)),
                        "initial_temperature_k": 300.0,
                        "interface_heat_flux_w_m2": 50.0,
                    },
                    {
                        "name": "ground_solid",
                        "solver": "solid",
                        "cell_zone_box": ((0, 0, -1), (4, 2, 0)),
                        "solid_material": {
                            "density": 2200.0,
                            "specific_heat": 850.0,
                            "thermal_conductivity": 1.6,
                            "mol_weight": 60.0,
                        },
                        "initial_temperature_k": 290.0,
                        "outer_temperature_k": 285.0,
                        "thickness_layers": [0.02, 0.05],
                        "kappa_layers": [0.5, 1.2],
                    },
                ],
            },
        },
    }

    case_dir = write_multiregion_case(dict_model, tmp_path / "dict_cht")

    # Root system/controlDict: regionSolvers present, NO single-region `solver` entry
    ctrl = (case_dir / "system" / "controlDict").read_text(encoding="utf-8")
    assert "regionSolvers" in ctrl
    assert "air" in ctrl and "fluid;" in ctrl
    assert "ground_solid" in ctrl and "solid;" in ctrl
    assert "\nsolver " not in ctrl
    assert parse_region_solvers(case_dir) == {"air": "fluid", "ground_solid": "solid"}

    # Root system/fvSolution & decomposeParDict
    root_fvsol = (case_dir / "system" / "fvSolution").read_text(encoding="utf-8")
    assert "nOuterCorrectors" in root_fvsol and "3;" in root_fvsol
    assert "nEnergyCorrectors" in root_fvsol and "2;" in root_fvsol
    assert (case_dir / "system" / "decomposeParDict").is_file()

    # system/createZonesDict
    cz = (case_dir / "system" / "createZonesDict").read_text(encoding="utf-8")
    assert re.search(r"type\s+box;", cz)
    assert re.search(r"zoneType\s+cell;", cz)
    assert re.search(r"box\s+\(0 0 0\) \(4 2 2\);", cz)
    assert re.search(r"box\s+\(0 0 -1\) \(4 2 0\);", cz)

    # Solid constant/ground_solid/physicalProperties (exact OF13 keys)
    solid_pp = (case_dir / "constant" / "ground_solid" / "physicalProperties").read_text(encoding="utf-8")
    assert "heSolidThermo" in solid_pp
    assert "constIsoSolid" in solid_pp
    assert "eConst" in solid_pp
    assert "rhoConst" in solid_pp
    assert "sensibleInternalEnergy" in solid_pp
    assert "Cv" in solid_pp and "850;" in solid_pp
    assert "kappa" in solid_pp and "1.6;" in solid_pp
    assert "rho" in solid_pp and "2200;" in solid_pp

    # Solid fvSolution: ALWAYS PCG + DIC, NEVER GAMG
    solid_sol = (case_dir / "system" / "ground_solid" / "fvSolution").read_text(encoding="utf-8")
    assert "PCG;" in solid_sol
    assert "DIC;" in solid_sol
    assert "GAMG" not in solid_sol
    assert "eFinal" in solid_sol

    # Solid 0/ground_solid/T: coupledTemperature + thicknessLayers + kappaLayers + outer fixedValue
    solid_t = (case_dir / "0" / "ground_solid" / "T").read_text(encoding="utf-8")
    assert "coupledTemperature;" in solid_t
    assert "thicknessLayers" in solid_t
    assert "kappaLayers" in solid_t
    assert "uniform 285;" in solid_t
    assert solid_t.index('".*"') < solid_t.index('".*_to_.*"')

    # Fluid 0/air/T: coupledTemperature + qs
    fluid_t = (case_dir / "0" / "air" / "T").read_text(encoding="utf-8")
    assert "coupledTemperature;" in fluid_t
    assert "qs" in fluid_t and "uniform 50;" in fluid_t
    assert (case_dir / "constant" / "air" / "g").is_file()
    assert (case_dir / "constant" / "air" / "pRef").is_file()
    assert (case_dir / "constant" / "air" / "momentumTransport").is_file()


def test_write_multiregion_umcf_and_multicomponent_dicts(tmp_path: Path) -> None:
    """Verify UMCF (thermophysicalProperties, solarLoadProperties "W/m2", w) and Carbonfly (Yi_h, CO2/air)."""
    # 1. UMCF + solid
    umcf_model = _StubModel(
        identifier="umcf_mr",
        mesh_settings=_StubMeshSettings(block_mesh=_StubBlockMesh((0, 0, -1), (4, 2, 2), (4, 2, 6))),
        solver_settings=_StubSolverSettings(
            steady=True,
            end_time=5,
            multi_region=_StubMultiRegionSettings(
                regions=[
                    _StubRegionSpec("air", "urbanMicroclimate", ((0, 0, 0), (4, 2, 2)), initial_temperature_k=300.0),
                    _StubRegionSpec("ground_solid", "solid", ((0, 0, -1), (4, 2, 0)), _StubSolidMaterial(), initial_temperature_k=295.0),
                ]
            ),
        ),
        properties={
            "umcf": {
                "solar_load": {
                    "solar_load_model": "metadata",
                    "loads": {
                        "noon_sun": {
                            "patches": ["air_to_ground_solid"],
                            "values": [450.0],
                            "units": "W/m2",
                        }
                    },
                },
                "grass": {
                    "grass_model": "simpleGrass",
                    "features": {
                        "lawn": {
                            "patches": ["air_to_ground_solid"],
                            "height": 0.12,
                            "leaf_area_index": 2.5,
                            "soil_moisture": 0.45,
                        }
                    },
                },
            }
        },
    )
    umcf_dir = write_multiregion_case(umcf_model, tmp_path / "umcf_mr")
    ctrl = (umcf_dir / "system" / "controlDict").read_text(encoding="utf-8")
    assert "urbanMicroclimate;" in ctrl
    assert "liburbanMicroclimate.so" not in ctrl  # auto-loaded in OF13!
    assert (umcf_dir / "constant" / "air" / "thermophysicalProperties").is_file()
    assert (umcf_dir / "0" / "air" / "w").is_file()
    solar = (umcf_dir / "constant" / "air" / "solarLoadProperties").read_text(encoding="utf-8")
    assert '"W/m2"' in solar
    grass = (umcf_dir / "constant" / "air" / "grassProperties").read_text(encoding="utf-8")
    assert "simpleGrass" in grass
    air_schemes = (umcf_dir / "system" / "air" / "fvSchemes").read_text(encoding="utf-8")
    assert "div(phi,w)" in air_schemes

    # 2. multicomponentFluid (Carbonfly CO2) + solid
    mc_model = _StubModel(
        identifier="carbonfly_mr",
        mesh_settings=_StubMeshSettings(block_mesh=_StubBlockMesh((0, 0, 0), (4, 2, 3), (4, 2, 6))),
        solver_settings=_StubSolverSettings(
            steady=True,
            end_time=5,
            multi_region=_StubMultiRegionSettings(
                regions=[
                    _StubRegionSpec("air", "multicomponentFluid", ((0, 0, 0), (4, 2, 2)), initial_co2_ppm=420.0),
                    _StubRegionSpec("wall_solid", "solid", ((0, 0, 2), (4, 2, 3)), _StubSolidMaterial(), outer_temperature_k=280.0),
                ]
            ),
        ),
    )
    mc_dir = write_multiregion_case(mc_model, tmp_path / "carbonfly_mr")
    mc_pp = (mc_dir / "constant" / "air" / "physicalProperties").read_text(encoding="utf-8")
    assert "multicomponentMixture" in mc_pp
    assert "species" in mc_pp and "air" in mc_pp and "CO2" in mc_pp
    assert "defaultSpecie" in mc_pp
    assert not (mc_dir / "constant" / "air" / "chemistryProperties").exists()
    mc_schemes = (mc_dir / "system" / "air" / "fvSchemes").read_text(encoding="utf-8")
    assert "div(phi,Yi_h)" in mc_schemes and "multivariateIndependent" in mc_schemes
    assert (mc_dir / "0" / "air" / "CO2").is_file()
    assert (mc_dir / "0" / "air" / "air").is_file()


def test_postprocess_region_dict_and_cli_commands(tmp_path: Path) -> None:
    """Verify region-aware probe dict writing and Click CLI commands."""
    case_dir = tmp_path / "cli_case"
    p_path = write_probe_cloud_dict(
        case_dir,
        [(1.0, 1.0, 1.0)],
        fields=("T", "U"),
        region="air",
    )
    assert p_path == case_dir / "system" / "air" / "bfPostProbes"
    assert p_path.is_file()
    assert (case_dir / "system" / "bfPostProbes").is_file()

    # CLI write-multiregion with plain JSON model file
    model_json = tmp_path / "mr_model.json"
    model_json.write_text(
        json.dumps(
            {
                "identifier": "cli_mr",
                "solver_settings": {
                    "steady": True,
                    "end_time": 5,
                    "multi_region": {
                        "regions": [
                            {"name": "air", "solver": "fluid", "cell_zone_box": [[0, 0, 0], [4, 2, 2]]},
                            {"name": "ground_solid", "solver": "solid", "cell_zone_box": [[0, 0, -1], [4, 2, 0]]},
                        ]
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    runner = CliRunner()
    out_case = tmp_path / "cli_mr_case"
    res = runner.invoke(
        openfoam_cli,
        ["write-multiregion", str(model_json), "--case-dir", str(out_case)],
    )
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)
    assert payload["regions"] == ["air", "ground_solid"]
    assert (out_case / "system" / "controlDict").is_file()

    # Verify CLI --help flags on postprocess and run-multiregion
    pp_help = runner.invoke(openfoam_cli, ["postprocess", "--help"])
    assert pp_help.exit_code == 0
    assert "--region" in pp_help.output

    rm_help = runner.invoke(openfoam_cli, ["run-multiregion", "--help"])
    assert rm_help.exit_code == 0
    assert "--run-mesh" in rm_help.output
    assert "--n-processors" in rm_help.output


# ---------------------------------------------------------------------------
# 3 LIVE WSL2 OpenFOAM Foundation v13 `foamMultiRun` integration tests
# ---------------------------------------------------------------------------


@pytest.mark.wsl_live
@pytest.mark.skipif("not _wsl_of13_available()", reason="WSL2 OpenFOAM v13 not available")
def test_wsl_live_multiregion_fluid_solid_cht_steady_and_transient(tmp_path: Path) -> None:
    """LIVE 1: air (fluid) + ground_solid (solid) steady & transient CHT + checkMesh -region + postprocess_case(region='air')."""
    cfg = WSLConfig(stage_to_linux=True)

    # --- 1A. Steady CHT ---
    steady_model = _StubModel(
        identifier="live_cht_steady",
        mesh_settings=_StubMeshSettings(
            block_mesh=_StubBlockMesh((0.0, 0.0, -1.0), (4.0, 2.0, 2.0), n_cells=(4, 2, 6))
        ),
        solver_settings=_StubSolverSettings(
            steady=True,
            end_time=4,
            delta_t=1,
            write_interval=4,
            turbulence_model=KEpsilon(),
            fluid_properties=_StubFluidProperties(reference_temperature_k=305.0, reference_pressure=100000.0),
            multi_region=_StubMultiRegionSettings(
                n_outer_correctors=2,
                n_energy_correctors=1,
                regions=[
                    _StubRegionSpec(
                        name="air",
                        solver="fluid",
                        cell_zone_box=((0.0, 0.0, 0.0), (4.0, 2.0, 2.0)),
                        initial_temperature_k=305.0,
                    ),
                    _StubRegionSpec(
                        name="ground_solid",
                        solver="solid",
                        cell_zone_box=((0.0, 0.0, -1.0), (4.0, 2.0, 0.0)),
                        solid_material=_StubSolidMaterial(
                            density=2300.0,
                            specific_heat_cv=880.0,
                            thermal_conductivity=2.0,
                            mol_weight=60.0,
                        ),
                        initial_temperature_k=285.0,
                        outer_temperature_k=285.0,
                    ),
                ],
            ),
        ),
        surfaces=[
            _StubSurface("inlet", VelocityInletBC((1.5, 0.0, 0.0), temperature_k=305.0)),
            _StubSurface("outlet", PressureOutletBC(0.0, temperature_k=305.0)),
            _StubSurface("front", SymmetryBC(planar=False)),
            _StubSurface("back", SymmetryBC(planar=False)),
            _StubSurface("ground", WallBC(no_slip=True, temperature_k=285.0)),
            _StubSurface("top", WallBC(no_slip=False)),
        ],
        post_process=_StubPostProcess(
            probe_clouds=[
                _StubProbeCloud(
                    identifier="air_probes",
                    points=[(1.0, 1.0, 0.5), (2.0, 1.0, 1.0), (3.0, 1.0, 1.5)],
                    fields=["T", "U"],
                )
            ]
        ),
    )

    steady_dir = write_multiregion_case(steady_model, tmp_path / "live_cht_steady")
    mesh_res = run_multiregion_mesh(
        steady_dir,
        regions=["air", "ground_solid"],
        config=cfg,
        cleanup_staged=True,
    )
    assert mesh_res["ok"] is True
    assert mesh_res["check_mesh_by_region"]["air"]["n_cells"] == 4 * 2 * 4
    assert mesh_res["check_mesh_by_region"]["ground_solid"]["n_cells"] == 4 * 2 * 2

    run_res = run_multiregion_case(
        steady_dir,
        run_mesh=False,
        config=cfg,
        cleanup_staged=True,
    )
    assert run_res["ok"] is True
    assert run_res["exit_code"] == 0
    assert run_res["regions"] == ["air", "ground_solid"]
    assert (steady_dir / "4" / "air" / "T").is_file()
    assert (steady_dir / "4" / "ground_solid" / "T").is_file()

    # Region-aware postprocess_case(..., region="air")
    pp = postprocess_case(
        steady_model,
        steady_dir,
        region="air",
        dialect="foundation_v13",
        config=cfg,
        cleanup_staged=True,
        return_core_result=False,
    )
    assert "air_probes" in pp["probe_results"]
    air_probes = pp["probe_results"]["air_probes"]
    assert air_probes.n_points == 3
    assert air_probes.out_of_domain_indices == []
    for t_val in air_probes.fields["T"]:
        assert not math.isnan(t_val)
        assert 280.0 <= t_val <= 315.0

    # --- 1B. Transient CHT ---
    transient_model = _StubModel(
        identifier="live_cht_transient",
        mesh_settings=_StubMeshSettings(
            block_mesh=_StubBlockMesh((0.0, 0.0, -1.0), (4.0, 2.0, 2.0), n_cells=(4, 2, 6))
        ),
        solver_settings=_StubSolverSettings(
            steady=False,
            end_time=0.4,
            delta_t=0.2,
            write_interval=0.4,
            turbulence_model=KEpsilon(),
            fluid_properties=_StubFluidProperties(reference_temperature_k=305.0, reference_pressure=100000.0),
            multi_region=_StubMultiRegionSettings(
                n_outer_correctors=2,
                n_energy_correctors=1,
                regions=[
                    _StubRegionSpec(
                        name="air",
                        solver="fluid",
                        cell_zone_box=((0.0, 0.0, 0.0), (4.0, 2.0, 2.0)),
                        initial_temperature_k=305.0,
                    ),
                    _StubRegionSpec(
                        name="ground_solid",
                        solver="solid",
                        cell_zone_box=((0.0, 0.0, -1.0), (4.0, 2.0, 0.0)),
                        solid_material=_StubSolidMaterial(),
                        initial_temperature_k=285.0,
                        outer_temperature_k=285.0,
                    ),
                ],
            ),
        ),
        surfaces=steady_model.surfaces,
    )
    trans_dir = write_multiregion_case(transient_model, tmp_path / "live_cht_transient")
    trans_res = run_multiregion_case(
        trans_dir,
        run_mesh=True,
        config=cfg,
        cleanup_staged=True,
    )
    assert trans_res["ok"] is True
    assert trans_res["exit_code"] == 0
    assert trans_res["check_mesh_by_region"]["air"]["passed"] is True
    assert trans_res["check_mesh_by_region"]["ground_solid"]["passed"] is True
    assert (trans_dir / "0.4" / "air" / "T").is_file()
    assert (trans_dir / "0.4" / "ground_solid" / "T").is_file()


@pytest.mark.wsl_live
@pytest.mark.skipif("not _wsl_umcf_available()", reason="WSL2 OpenFOAM v13 + liburbanMicroclimate.so not available")
def test_wsl_live_multiregion_umcf_and_solid(tmp_path: Path) -> None:
    """LIVE 2: air (urbanMicroclimate) + ground_solid (solid) UMCF + solar + grass + coupled conduction."""
    cfg = WSLConfig(stage_to_linux=True)

    model = _StubModel(
        identifier="live_umcf_solid",
        mesh_settings=_StubMeshSettings(
            block_mesh=_StubBlockMesh((0.0, 0.0, -1.0), (4.0, 2.0, 2.0), n_cells=(4, 2, 6))
        ),
        solver_settings=_StubSolverSettings(
            steady=True,
            end_time=4,
            delta_t=1,
            write_interval=4,
            turbulence_model=KEpsilon(),
            fluid_properties=_StubFluidProperties(
                reference_temperature_k=303.15,
                reference_pressure=100000.0,
                buoyancy_model="incompressiblePerfectGas",
            ),
            multi_region=_StubMultiRegionSettings(
                n_outer_correctors=2,
                n_energy_correctors=1,
                regions=[
                    _StubRegionSpec(
                        name="air",
                        solver="urbanMicroclimate",
                        cell_zone_box=((0.0, 0.0, 0.0), (4.0, 2.0, 2.0)),
                        initial_temperature_k=303.15,
                        initial_humidity_ratio=0.010,
                        interface_heat_flux_w_m2=150.0,
                    ),
                    _StubRegionSpec(
                        name="ground_solid",
                        solver="solid",
                        cell_zone_box=((0.0, 0.0, -1.0), (4.0, 2.0, 0.0)),
                        solid_material=_StubSolidMaterial(
                            name="soil_pavement",
                            density=1900.0,
                            specific_heat_cv=920.0,
                            thermal_conductivity=1.5,
                            mol_weight=60.0,
                        ),
                        initial_temperature_k=293.15,
                        outer_temperature_k=290.15,
                    ),
                ],
            ),
        ),
        surfaces=[
            _StubSurface("inlet", VelocityInletBC((2.0, 0.0, 0.0), temperature_k=303.15, humidity_ratio=0.010)),
            _StubSurface("outlet", PressureOutletBC(0.0, temperature_k=303.15, humidity_ratio=0.010)),
            _StubSurface("front", SymmetryBC(planar=False)),
            _StubSurface("back", SymmetryBC(planar=False)),
            _StubSurface("ground", WallBC(no_slip=True, temperature_k=290.15)),
            _StubSurface("top", WallBC(no_slip=False)),
        ],
        properties={
            "umcf": {
                "solar_load": {
                    "solar_load_model": "metadata",
                    "loads": {
                        "solar_ground": {
                            "patches": ["air_to_ground_solid"],
                            "values": [400.0],
                            "units": "W/m2",
                        }
                    },
                },
                "grass": {
                    "grass_model": "simpleGrass",
                    "features": {
                        "park_grass": {
                            "patches": ["air_to_ground_solid"],
                            "height": 0.1,
                            "leaf_area_index": 2.0,
                            "soil_moisture": 0.5,
                        }
                    },
                },
            }
        },
    )

    case_dir = write_multiregion_case(model, tmp_path / "live_umcf_solid")
    res = run_multiregion_case(
        case_dir,
        run_mesh=True,
        config=cfg,
        cleanup_staged=True,
    )
    assert res["ok"] is True
    assert res["exit_code"] == 0
    assert res["region_solvers"] == {"air": "urbanMicroclimate", "ground_solid": "solid"}
    assert res["check_mesh_by_region"]["air"]["passed"] is True
    assert res["check_mesh_by_region"]["ground_solid"]["passed"] is True
    assert (case_dir / "4" / "air" / "T").is_file()
    assert (case_dir / "4" / "air" / "w").is_file()
    assert (case_dir / "4" / "ground_solid" / "T").is_file()


@pytest.mark.wsl_live
@pytest.mark.skipif("not _wsl_of13_available()", reason="WSL2 OpenFOAM v13 not available")
def test_wsl_live_multiregion_carbonfly_co2_and_wall_solid(tmp_path: Path) -> None:
    """LIVE 3: air (multicomponentFluid) + wall_solid (solid) Carbonfly CO2 + conductive wall CHT."""
    cfg = WSLConfig(stage_to_linux=True)

    model = _StubModel(
        identifier="live_carbonfly_wall_cht",
        mesh_settings=_StubMeshSettings(
            block_mesh=_StubBlockMesh((0.0, 0.0, 0.0), (4.0, 2.0, 3.0), n_cells=(4, 2, 6))
        ),
        solver_settings=_StubSolverSettings(
            steady=True,
            end_time=4,
            delta_t=1,
            write_interval=4,
            turbulence_model=KEpsilon(),
            fluid_properties=_StubFluidProperties(
                reference_temperature_k=296.15,
                reference_pressure=101325.0,
                buoyancy_model="perfectGas",
            ),
            ambient_co2_ppm=420.0,
            multi_region=_StubMultiRegionSettings(
                n_outer_correctors=2,
                n_energy_correctors=1,
                regions=[
                    _StubRegionSpec(
                        name="air",
                        solver="multicomponentFluid",
                        cell_zone_box=((0.0, 0.0, 0.0), (4.0, 2.0, 2.0)),
                        initial_temperature_k=296.15,
                        initial_co2_ppm=420.0,
                    ),
                    _StubRegionSpec(
                        name="wall_solid",
                        solver="solid",
                        cell_zone_box=((0.0, 0.0, 2.0), (4.0, 2.0, 3.0)),
                        solid_material=_StubSolidMaterial(
                            name="insulated_roof_wall",
                            density=1800.0,
                            specific_heat_cv=840.0,
                            thermal_conductivity=0.9,
                            mol_weight=60.0,
                        ),
                        initial_temperature_k=283.15,
                        outer_temperature_k=278.15,
                    ),
                ],
            ),
        ),
        surfaces=[
            _StubSurface("inlet", VelocityInletBC((1.0, 0.0, 0.0), temperature_k=296.15, co2_ppm=1200.0)),
            _StubSurface("outlet", PressureOutletBC(0.0, temperature_k=296.15, co2_ppm=420.0)),
            _StubSurface("front", SymmetryBC(planar=False)),
            _StubSurface("back", SymmetryBC(planar=False)),
            _StubSurface("ground", WallBC(no_slip=True, temperature_k=296.15)),
            _StubSurface("top", WallBC(no_slip=True, temperature_k=278.15)),
        ],
    )

    case_dir = write_multiregion_case(model, tmp_path / "live_carbonfly_wall_cht")
    res = run_multiregion_case(
        case_dir,
        run_mesh=True,
        config=cfg,
        cleanup_staged=True,
    )
    assert res["ok"] is True
    assert res["exit_code"] == 0
    assert res["region_solvers"] == {"air": "multicomponentFluid", "wall_solid": "solid"}
    assert res["check_mesh_by_region"]["air"]["passed"] is True
    assert res["check_mesh_by_region"]["wall_solid"]["passed"] is True
    assert (case_dir / "4" / "air" / "CO2").is_file()
    assert (case_dir / "4" / "air" / "T").is_file()
    assert (case_dir / "4" / "wall_solid" / "T").is_file()
