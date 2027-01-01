"""OpenFOAM Foundation v13 ``foamRun -solver urbanMicroclimate`` case writer & runner.

Reuses ``butterfly_openfoam.foamfile``, ``butterfly_openfoam.dialect``,
``butterfly_openfoam.meshing``, and ``butterfly_openfoam.wsl`` to emit and execute
cases matching the verified local ``liburbanMicroclimate.so`` C++ specification.
"""
from __future__ import annotations

import importlib
import inspect
import logging
import math
from pathlib import Path
import re
from typing import Any, Callable, Mapping, Sequence, Union

from butterfly_openfoam.dialect import OpenFOAMDialect, apply_linear_tolerance, get_dialect
from butterfly_openfoam.foamfile import (
    DIM_DIMENSIONLESS,
    DIM_GRAVITY,
    DIM_KINEMATIC_VISCOSITY,
    DIM_PRESSURE,
    DIM_TEMPERATURE,
    DIM_THERMAL_DIFFUSIVITY_COMP,
    DIM_TURBULENCE_EPSILON,
    DIM_TURBULENCE_K,
    DIM_TURBULENCE_OMEGA,
    DIM_VELOCITY,
    FoamDimension,
    FoamFile,
    FoamList,
    FoamQuoted,
    FoamRaw,
    FoamUniform,
)
from butterfly_openfoam.meshing import (
    _match_box_patches,
    _model_bounds_m,
    build_block_mesh_dict,
    build_decompose_par_dict,
    write_meshing_files,
)
from butterfly_openfoam.sector_mesh import sector_shell
from butterfly_openfoam.monitor import (
    ExecutionMonitor,
    StageInfo,
    monitor_command_kwargs,
    monitor_stage_kwargs,
)
from butterfly_openfoam.wsl import (
    CommandResult,
    EnvironmentInfo,
    WSLConfig,
    detect_environment,
    parse_residuals,
    run_command,
    staged_case,
)

from .properties import (
    ModelUMCFProperties,
    SolarLoadEntry,
    VegetationFeature,
    WaterSurfaceFeature,
)

logger = logging.getLogger(__name__)

_C_MU = 0.09
_KAPPA = 0.41


def _vec_tuple(
    vec: Any, default: tuple[float, float, float] = (0.0, 0.0, 0.0)
) -> tuple[float, float, float]:
    if vec is None:
        return default
    if hasattr(vec, "x"):
        return (float(vec.x), float(vec.y), float(vec.z))
    return (float(vec[0]), float(vec[1]), float(vec[2]))


def _vec_mag(v: tuple[float, float, float]) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _normalize(
    v: tuple[float, float, float],
    fallback: tuple[float, float, float] = (1.0, 0.0, 0.0),
) -> tuple[float, float, float]:
    m = _vec_mag(v)
    if m <= 1e-12:
        return fallback
    return (v[0] / m, v[1] / m, v[2] / m)


def _get_umcf_props(model: Any) -> ModelUMCFProperties:
    props = getattr(model, "properties", None)
    if props is not None and hasattr(props, "umcf"):
        umcf = props.umcf
        if isinstance(umcf, ModelUMCFProperties):
            return umcf
    return ModelUMCFProperties(model)


def _infer_turbulence(model: Any) -> tuple[str, str]:
    """Return ``(regime, model_name)`` defaulting to ``('RAS', 'kEpsilon')`` for UMCF."""
    ss = getattr(model, "solver_settings", None)
    turb = getattr(ss, "turbulence_model", None) if ss is not None else None
    if turb is None:
        return "RAS", "kEpsilon"
    regime = str(getattr(turb, "regime", "RAS"))
    model_name = str(getattr(turb, "model_name", "kEpsilon"))
    tclass = type(turb).__name__
    if regime.lower() == "laminar" or tclass == "Laminar":
        return "laminar", "laminar"
    if regime.upper() == "LES" or tclass == "WALE":
        return "LES", model_name or "WALE"
    if model_name in ("kOmegaSST", "kOmega") or tclass == "KOmegaSST":
        return "RAS", "kOmegaSST"
    return "RAS", model_name or "kEpsilon"


def _compute_inlet_turbulence(
    u_mag: float, intensity: float = 0.05, mixing_length: float = 0.5
) -> tuple[float, float, float]:
    u_eff = max(u_mag, 0.1)
    i_eff = max(intensity, 1e-3)
    l_eff = max(mixing_length, 1e-3)
    k = 1.5 * (u_eff * i_eff) ** 2
    eps = (_C_MU ** 0.75) * (k ** 1.5) / l_eff
    omega = math.sqrt(k) / ((_C_MU ** 0.25) * l_eff)
    return k, eps, omega


def _compute_abl_turbulence(
    u_ref: float, z_ref: float, z0: float
) -> tuple[float, float, float]:
    z0_eff = max(z0, 1e-4)
    z_eff = max(z_ref, z0_eff * 2.0)
    u_star = _KAPPA * max(u_ref, 0.1) / math.log((z_eff + z0_eff) / z0_eff)
    k = (u_star ** 2) / math.sqrt(_C_MU)
    eps = (u_star ** 3) / (_KAPPA * (z_eff + z0_eff))
    omega = u_star / (math.sqrt(_C_MU) * _KAPPA * (z_eff + z0_eff))
    return k, eps, omega


def _infer_reference_conditions(
    model: Any, umcf: ModelUMCFProperties
) -> dict[str, Any]:
    ss = getattr(model, "solver_settings", None)
    fp = getattr(ss, "fluid_properties", None) if ss is not None else None
    t_ref = float(getattr(fp, "reference_temperature_k", 300.0)) if fp else 300.0
    p_ref = float(getattr(fp, "reference_pressure", 100000.0)) if fp else 100000.0
    w_init = float(umcf.initial_humidity_ratio)
    u_init: tuple[float, float, float] = (1.0, 0.0, 0.0)
    k_init, eps_init, omega_init = 0.1, 0.1, 1.0

    for surf in getattr(model, "surfaces", []):
        bc = getattr(surf, "boundary_condition", None)
        btype = type(bc).__name__
        if btype == "VelocityInletBC":
            v = _vec_tuple(getattr(bc, "velocity", (1.0, 0.0, 0.0)))
            u_init = v
            k_init, eps_init, omega_init = _compute_inlet_turbulence(
                _vec_mag(v),
                float(getattr(bc, "turbulence_intensity", 0.05)),
                float(getattr(bc, "mixing_length", 0.5)),
            )
            t_ref = float(getattr(bc, "temperature_k", t_ref))
            if getattr(bc, "humidity_ratio", None) is not None:
                w_init = float(bc.humidity_ratio)
            break
        if btype == "ABLInletBC":
            u_ref = float(getattr(bc, "reference_velocity", 5.0))
            fdir = _normalize(_vec_tuple(getattr(bc, "flow_direction", (1.0, 0.0, 0.0))))
            u_init = (fdir[0] * u_ref, fdir[1] * u_ref, fdir[2] * u_ref)
            k_init, eps_init, omega_init = _compute_abl_turbulence(
                u_ref,
                float(getattr(bc, "reference_height", 10.0)),
                float(getattr(bc, "roughness_z0", 0.1)),
            )
            t_ref = float(getattr(bc, "temperature_k", t_ref))
            if getattr(bc, "humidity_ratio", None) is not None:
                w_init = float(bc.humidity_ratio)
            break

    return {
        "u_init": u_init,
        "p_ref": p_ref,
        "t_ref": t_ref,
        "w_init": w_init,
        "k_init": k_init,
        "eps_init": eps_init,
        "omega_init": omega_init,
    }


def _collect_patch_specs(model: Any) -> dict[str, Any]:
    """Build patch_name -> BoundaryCondition mapping including blockMesh defaults."""
    specs: dict[str, Any] = {}
    for surf in getattr(model, "surfaces", []):
        specs[str(surf.identifier)] = getattr(surf, "boundary_condition", None)

    if sector_shell(model):
        return specs

    pmin, pmax = _model_bounds_m(model)
    matched = _match_box_patches(model, pmin, pmax)
    for side, (pname, ptype) in matched.items():
        if pname not in specs:
            specs[pname] = ("_default_box", side, ptype)
    return specs


# ---------------------------------------------------------------------------
# System dictionary builders (`controlDict`, `fvSchemes`, `fvSolution`, `fvConstraints`)
# ---------------------------------------------------------------------------


def build_umcf_control_dict(
    model: Any,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    end_time: float | None = None,
    delta_t: float | None = None,
    write_interval: float | None = None,
    include_libs: bool = False,
) -> FoamFile:
    """Build ``system/controlDict`` for OpenFOAM v13 ``foamRun -solver urbanMicroclimate``."""
    dl = get_dialect(dialect)
    ss = getattr(model, "solver_settings", None)
    steady = bool(getattr(ss, "steady", True)) if ss is not None else True
    eff_end = float(end_time if end_time is not None else (getattr(ss, "end_time", 100) if ss else 100))
    eff_dt = float(delta_t if delta_t is not None else (getattr(ss, "delta_t", 1) if ss else 1))
    eff_wi = float(
        write_interval
        if write_interval is not None
        else (getattr(ss, "write_interval", max(1, int(eff_end))) if ss else 100)
    )

    data: dict[str, Any] = {
        "solver": "urbanMicroclimate",
        "startFrom": "startTime",
        "startTime": 0,
        "stopAt": "endTime",
        "endTime": int(eff_end) if eff_end.is_integer() else eff_end,
        "deltaT": int(eff_dt) if eff_dt.is_integer() else eff_dt,
        "writeControl": "timeStep" if steady else "adjustableRunTime",
        "writeInterval": int(eff_wi) if eff_wi.is_integer() else eff_wi,
        "purgeWrite": 0,
        "writeFormat": "ascii",
        "writePrecision": 6,
        "writeCompression": "off",
        "timeFormat": "general",
        "timePrecision": 12,
        "runTimeModifiable": True,
        "functions": {},
        "initialSolidTimestepFactor": 0.00166667,
        "minDeltaT": 1e-6,
        "maxDeltaT": int(eff_dt) if eff_dt.is_integer() else eff_dt,
        "minFluidIteration": 0,
        "maxFluidIteration": max(1, int(round(eff_end / max(eff_dt, 1e-9)))),
    }
    humidity_patch = _get_umcf_props(model).humidity_reference_patch
    if humidity_patch:
        if not steady or dl.name != "foundation_v13":
            raise ValueError("humidity_reference_patch requires a steady Foundation v13 solve.")
        data["humidityReferencePatch"] = humidity_patch

    libs: list[str] = []
    if include_libs:
        libs.append('"liburbanMicroclimate.so"')
    needs_atm_lib = any(
        type(getattr(s, "boundary_condition", None)).__name__ == "ABLInletBC"
        or (
            type(getattr(s, "boundary_condition", None)).__name__ == "WallBC"
            and (getattr(getattr(s, "boundary_condition", None), "roughness_z0", None) or 0.0) > 0.0
        )
        for s in getattr(model, "surfaces", [])
    )
    if needs_atm_lib:
        libs.append('"libatmosphericModels.so"')
    if libs:
        data["libs"] = FoamList(libs)

    return dl.make_file("controlDict", data, location="system")


def build_umcf_fv_schemes(
    model: Any,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``system/fvSchemes`` including mandatory ``div(phi,w)`` humidity convection."""
    dl = get_dialect(dialect)
    ss = getattr(model, "solver_settings", None)
    steady = bool(getattr(ss, "steady", True)) if ss is not None else True
    preset = str(getattr(ss, "schemes_preset", "standard_second_order")) if ss else "standard_second_order"
    bounded = "bounded " if steady else ""

    if preset == "robust_first_order":
        div_u = f"{bounded}Gauss upwind"
        div_h = f"{bounded}Gauss upwind"
    else:
        div_u = f"{bounded}Gauss linearUpwind grad(U)"
        div_h = f"{bounded}Gauss limitedLinear 1"

    data: dict[str, Any] = {
        "ddtSchemes": {"default": "steadyState" if steady else "Euler"},
        "gradSchemes": {
            "default": "Gauss linear",
            "grad(U)": "cellLimited Gauss linear 0.5",
        },
        "divSchemes": {
            "default": "none",
            "div(phi,U)": div_u,
            "div(phi,h)": div_h,
            "div(phi,e)": f"{bounded}Gauss upwind",
            "div(phi,K)": f"{bounded}Gauss upwind",
            "div(phi,k)": f"{bounded}Gauss upwind",
            "div(phi,epsilon)": f"{bounded}Gauss upwind",
            "div(phi,omega)": f"{bounded}Gauss upwind",
            "div(phi,w)": f"{bounded}Gauss upwind",
            "div(((rho*nuEff)*dev2(T(grad(U)))))": "Gauss linear",
        },
        "laplacianSchemes": {"default": "Gauss linear limited 0.333"},
        "interpolationSchemes": {"default": "linear"},
        "snGradSchemes": {"default": "limited 0.333"},
        "wallDist": {"method": "meshWave"},
        "fluxRequired": {
            "default": "no",
            "__raw_p_rgh": FoamRaw("p_rgh           ;"),
        },
    }
    return dl.make_file("fvSchemes", data, location="system")


def build_umcf_fv_solution(
    model: Any,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``system/fvSolution`` covering ``p_rgh``, ``U``, ``h``, ``w``, and turbulence."""
    dl = get_dialect(dialect)
    ss = getattr(model, "solver_settings", None)
    steady = bool(getattr(ss, "steady", True)) if ss is not None else True
    n_non_ortho = int(getattr(ss, "n_non_orthogonal_correctors", 0)) if ss else 0

    res_ctrl = dict(getattr(ss, "residual_controls", {}) or {}) if ss else {}
    relax = dict(getattr(ss, "relaxation_factors", {}) or {}) if ss else {}

    solvers_block: dict[str, Any] = {
        "p_rgh": {
            "solver": "GAMG",
            "tolerance": 1e-9,
            "relTol": 0.01,
            "smoother": "DICGaussSeidel",
            "cacheAgglomeration": True,
            "nCellsInCoarsestLevel": 10,
            "agglomerator": "faceAreaPair",
            "mergeLevels": 1,
            "maxIter": 100,
        },
        "(U|k|epsilon|omega|w)": {
            "solver": "PBiCGStab",
            "preconditioner": "DILU",
            "tolerance": 1e-12,
            "relTol": 0.01,
        },
        "(h|e)": {
            "solver": "PBiCGStab",
            "preconditioner": "DILU",
            "tolerance": 1e-12,
            "relTol": 0.01,
            "minIter": 1,
            "maxIter": 100,
        },
    }

    apply_linear_tolerance(solvers_block, getattr(ss, "linear_tolerance", None))
    data: dict[str, Any] = {"solvers": solvers_block}
    if steady:
        data["SIMPLE"] = {
            "nNonOrthogonalCorrectors": n_non_ortho,
            "residualControl": {
                "p_rgh": float(res_ctrl.get("p_rgh", res_ctrl.get("p", 1e-3))),
                "U": float(res_ctrl.get("U", 1e-4)),
                "h": float(res_ctrl.get("h", res_ctrl.get("T", 1e-4))),
                "w": float(res_ctrl.get("w", 1e-4)),
                "(k|epsilon|omega)": float(res_ctrl.get("k", 1e-4)),
            },
        }
    else:
        data["PIMPLE"] = {
            "nOuterCorrectors": 2,
            "nCorrectors": 2,
            "nNonOrthogonalCorrectors": n_non_ortho,
            "pRefCell": 0,
            "pRefValue": 100000,
        }

    data["relaxationFactors"] = {
        "fields": {
            "rho": float(relax.get("rho", 1.0)),
            "p_rgh": float(relax.get("p_rgh", relax.get("p", 0.5))),
        },
        "equations": {
            "U": float(relax.get("U", 0.7)),
            "(h|e)": float(relax.get("h", relax.get("T", 0.9))),
            "k": float(relax.get("k", 0.5)),
            "epsilon": float(relax.get("epsilon", 0.5)),
            "omega": float(relax.get("omega", 0.5)),
            "w": float(relax.get("w", 0.9)),
        },
    }
    return dl.make_file("fvSolution", data, location="system")


def build_umcf_fv_constraints(
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    min_pressure_factor: float = 0.8,
    max_pressure_factor: float = 1.2,
    limit_temperature: tuple[float, float] | None = None,
) -> FoamFile:
    """Build ``system/fvConstraints`` (``limitPressure`` + optional ``limitTemperature``)."""
    dl = get_dialect(dialect)
    data: dict[str, Any] = {
        "limitp": {
            "type": "limitPressure",
            "minFactor": float(min_pressure_factor),
            "maxFactor": float(max_pressure_factor),
        }
    }
    if limit_temperature is not None:
        if dl.is_foundation:
            data["limitT"] = {
                "type": "limitTemperature",
                "cellZone": "all",
                "min": float(limit_temperature[0]),
                "max": float(limit_temperature[1]),
            }
        else:
            data["limitT"] = {
                "type": "limitTemperature",
                "active": True,
                "selectionMode": "all",
                "min": float(limit_temperature[0]),
                "max": float(limit_temperature[1]),
            }
    return dl.make_file("fvConstraints", data, location="system")


# ---------------------------------------------------------------------------
# Core `constant/` dictionaries (`g`, `momentumTransport`, `thermophysicalProperties`)
# ---------------------------------------------------------------------------


def build_umcf_thermophysical_properties(
    model: Any,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``constant/thermophysicalProperties`` matching UMCF v13 ``heRhoThermo``."""
    dl = get_dialect(dialect)
    ss = getattr(model, "solver_settings", None)
    fp = getattr(ss, "fluid_properties", None) if ss is not None else None
    mol_weight = float(getattr(fp, "molecular_weight", 28.9)) if fp else 28.9
    cp = float(getattr(fp, "specific_heat_cp", 1000.0)) if fp else 1000.0
    mu = float(getattr(fp, "dynamic_viscosity", 1.8e-5)) if fp else 1.8e-5
    prandtl = float(getattr(fp, "prandtl", 0.7)) if fp else 0.7
    p_ref = float(getattr(fp, "reference_pressure", 100000.0)) if fp else 100000.0

    data: dict[str, Any] = {
        "thermoType": {
            "type": "heRhoThermo",
            "mixture": "pureMixture",
            "transport": "const",
            "thermo": "hConst",
            "equationOfState": "incompressiblePerfectGas",
            "specie": "specie",
            "energy": "sensibleEnthalpy",
        },
        "mixture": {
            "specie": {"molWeight": mol_weight},
            "thermodynamics": {"Cp": cp, "Hf": 0},
            "transport": {"mu": mu, "Pr": prandtl},
            "equationOfState": {"pRef": p_ref},
        },
    }
    return dl.make_file("thermophysicalProperties", data, location="constant")


def build_umcf_momentum_transport(
    model: Any,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``constant/momentumTransport`` for OpenFOAM v13."""
    dl = get_dialect(dialect)
    regime, model_name = _infer_turbulence(model)
    turbulence = getattr(getattr(model, "solver_settings", None), "turbulence_model", None)
    _, ff = dl.build_turbulence_dict(
        regime=regime,
        model=model_name,
        turbulence=True,
        print_coeffs=False,
        nut_max_coeff=getattr(turbulence, "nut_max_coeff", None),
    )
    return ff


# ---------------------------------------------------------------------------
# 5 Custom UMCF `constant/*Properties` Dictionaries (exact C++ schemas!)
# ---------------------------------------------------------------------------


def build_water_surface_properties_dict(
    umcf: ModelUMCFProperties,
    *,
    model: Any = None,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    location: str = "constant",
) -> FoamFile:
    """Build ``constant/waterSurfaceProperties`` parsed by ``waterSurfaceModel.C``."""
    dl = get_dialect(dialect)
    ws = umcf.water_surface
    surfaces_block: dict[str, Any] = {}

    for name, feat in ws.surfaces.items():
        surfaces_block[name] = {
            "patches": FoamList(list(feat.patches)),
            "temperature": feat.temperature,
            "depth": feat.depth,
            "humidityRatio": feat.humidity_ratio,
        }

    # Auto-register surfaces tagged with land_cover == 'water' when not explicitly listed
    if model is not None:
        covered = {p for f in ws.surfaces.values() for p in f.patches}
        water_patches: list[str] = []
        for surf in getattr(model, "surfaces", []):
            sp = getattr(getattr(surf, "properties", None), "umcf", None)
            if sp is not None and getattr(sp, "land_cover", None) == "water":
                if surf.identifier not in covered:
                    water_patches.append(str(surf.identifier))
        if water_patches:
            surfaces_block["water_auto"] = {
                "patches": FoamList(water_patches),
                "temperature": ws.temperature,
                "depth": ws.depth,
                "humidityRatio": 0.014,
            }

    model_mode = ws.water_surface_model
    if model_mode == "none" and surfaces_block and not ws.surfaces:
        model_mode = "fixedTemperature"

    data: dict[str, Any] = {
        "waterSurfaceModel": model_mode,
        "surfaces": surfaces_block,
    }
    return dl.make_file("waterSurfaceProperties", data, location=location)


def build_grass_properties_dict(
    umcf: ModelUMCFProperties,
    *,
    model: Any = None,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    location: str = "constant",
) -> FoamFile:
    """Build ``constant/grassProperties`` parsed by ``grassCoverSourceModel.C``."""
    dl = get_dialect(dialect)
    gr = umcf.grass
    features_block: dict[str, Any] = {}

    for name, feat in gr.features.items():
        features_block[name] = {
            "patches": FoamList(list(feat.patches)),
            "height": feat.height,
            "leafAreaIndex": feat.leaf_area_index,
            "soilMoisture": feat.soil_moisture,
        }

    if model is not None:
        covered = {p for f in gr.features.values() for p in f.patches}
        grass_patches: list[str] = []
        for surf in getattr(model, "surfaces", []):
            sp = getattr(getattr(surf, "properties", None), "umcf", None)
            if sp is not None and getattr(sp, "land_cover", None) == "grass":
                if surf.identifier not in covered:
                    grass_patches.append(str(surf.identifier))
        if grass_patches:
            features_block["grass_auto"] = {
                "patches": FoamList(grass_patches),
                "height": 0.1,
                "leafAreaIndex": gr.leaf_area_index,
                "soilMoisture": 0.5,
            }

    model_mode = gr.grass_model
    if model_mode == "none" and features_block and not gr.features:
        model_mode = "simpleGrass"

    data: dict[str, Any] = {
        "grassModel": model_mode,
        "features": features_block,
    }
    return dl.make_file("grassProperties", data, location=location)


def build_soil_material_properties_dict(
    umcf: ModelUMCFProperties,
    *,
    model: Any = None,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    location: str = "constant",
) -> FoamFile:
    """Build ``constant/soilMaterialProperties`` parsed by ``landCoverModel.C``."""
    dl = get_dialect(dialect)
    sm = umcf.soil_material
    features_block: dict[str, Any] = {}

    for name, feat in sm.features.items():
        features_block[name] = {
            "patches": FoamList(list(feat.patches)),
            "soilType": feat.soil_type,
            "moisture": feat.moisture,
        }

    if model is not None:
        covered = {p for f in sm.features.values() for p in f.patches}
        soil_patches: list[str] = []
        for surf in getattr(model, "surfaces", []):
            sp = getattr(getattr(surf, "properties", None), "umcf", None)
            if sp is not None and getattr(sp, "land_cover", None) == "soil":
                if surf.identifier not in covered:
                    soil_patches.append(str(surf.identifier))
        if soil_patches:
            features_block["soil_auto"] = {
                "patches": FoamList(soil_patches),
                "soilType": "loam",
                "moisture": 0.3,
            }

    model_mode = sm.soil_material_model
    if model_mode == "none" and features_block and not sm.features:
        model_mode = "metadata"

    data: dict[str, Any] = {
        "soilMaterialModel": model_mode,
        "features": features_block,
    }
    return dl.make_file("soilMaterialProperties", data, location=location)


def build_solar_load_properties_dict(
    umcf: ModelUMCFProperties,
    *,
    model: Any = None,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    location: str = "constant",
) -> FoamFile:
    """Build ``constant/solarLoadProperties`` parsed by ``solarLoadMapModel.C``."""
    dl = get_dialect(dialect)
    sl = umcf.solar_load
    loads_block: dict[str, Any] = {}

    for name, entry in sl.loads.items():
        loads_block[name] = {
            "patches": FoamList(list(entry.patches)),
            "values": FoamList(list(entry.values)),
            "units": FoamQuoted(str(entry.units)),
        }

    # Auto-collect surface solar_flux_w_m2 overrides
    if model is not None:
        covered = {p for e in sl.loads.values() for p in e.patches}
        for surf in getattr(model, "surfaces", []):
            sp = getattr(getattr(surf, "properties", None), "umcf", None)
            flux = getattr(sp, "solar_flux_w_m2", None) if sp is not None else None
            if flux is not None and surf.identifier not in covered:
                loads_block[f"solar_{surf.identifier}"] = {
                    "patches": FoamList([str(surf.identifier)]),
                    "values": FoamList([float(flux)]),
                    "units": FoamQuoted("W/m2"),
                }

    model_mode = sl.solar_load_model
    if model_mode == "none" and loads_block and not sl.loads:
        model_mode = "metadata"

    data: dict[str, Any] = {
        "solarLoadModel": model_mode,
        "loads": loads_block,
    }
    return dl.make_file("solarLoadProperties", data, location=location)


def build_vegetation_properties_dict(
    umcf: ModelUMCFProperties,
    *,
    model: Any = None,
    patch_specs: Mapping[str, Any] | Sequence[str] | set[str] | None = None,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    include_calc_lai_keys: bool = True,
    location: str = "constant",
) -> FoamFile:
    """Build ``constant/vegetationProperties`` parsed by ``vegetationSourceModelIO.C`` & ``calcLAI``."""
    dl = get_dialect(dialect)
    vg = umcf.vegetation
    features_block: dict[str, Any] = {}

    for name, feat in vg.features.items():
        entry: dict[str, Any] = {
            "height": feat.height,
            "leafAreaIndex": feat.leaf_area_index,
            "moistureAvailability": feat.moisture_availability,
        }
        if feat.patches:
            entry["patches"] = FoamList(list(feat.patches))
        features_block[name] = entry

    # Auto-collect vegetation zones from model.zones only when zone.identifier
    # matches an actual boundary patch in patch_specs; liburbanMicroclimate.so
    # aborts with FOAM FATAL ERROR if any entry in features.<name>.patches is
    # missing from constant/polyMesh/boundary.
    if model is not None:
        if patch_specs is not None:
            known_patches = {str(p) for p in patch_specs}
        else:
            known_patches = {str(p) for p in _collect_patch_specs(model)}

        for zone in getattr(model, "zones", []):
            zp = getattr(getattr(zone, "properties", None), "umcf", None)
            role = str(getattr(zone, "role", ""))
            is_veg = role == "vegetation_canopy" or (
                zp is not None and getattr(zp, "zone_kind", None) == "vegetation"
            )
            zone_id = str(zone.identifier)
            if is_veg and zone_id not in features_block:
                if zone_id not in known_patches:
                    logger.warning(
                        "Skipping vegetationProperties auto-registration for zone %r: "
                        "no matching boundary patch in patch_specs.",
                        zone_id,
                    )
                    continue
                lad = getattr(zp, "leaf_area_density", None) if zp else None
                bbox = getattr(zone, "bounding_box", None)
                height = (
                    max(0.5, float(bbox.max_point.z - bbox.min_point.z))
                    if bbox is not None
                    else 6.0
                )
                lai = (float(lad) * height) if lad is not None else 3.0
                features_block[zone_id] = {
                    "patches": FoamList([zone_id]),
                    "height": height,
                    "leafAreaIndex": lai,
                    "moistureAvailability": 0.8,
                }

    model_mode = vg.vegetation_model
    if model_mode == "none" and features_block and not vg.features:
        model_mode = "simplifiedVegetation"

    data: dict[str, Any] = {
        "vegetationModel": model_mode,
    }
    if include_calc_lai_keys:
        data["kc"] = vg.kc
        data["minCellSizeFactor"] = vg.min_cell_size_factor
    data["features"] = features_block
    return dl.make_file("vegetationProperties", data, location=location)


# ---------------------------------------------------------------------------
# Pre-processing hooks (`calcLAI` LAD field, `solarRayTracingGen` dicts, HAM scaffolding)
# ---------------------------------------------------------------------------


def build_view_factors_dict(
    umcf: ModelUMCFProperties,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    debug: bool = False,
) -> FoamFile:
    """Build ``system/viewFactorsDict`` consumed by ``solarRayTracingGen``."""
    dl = get_dialect(dialect)
    sdir = umcf.solar_load.solar_direction
    # skyPosVector points toward the sky/sun (opposite downward ray direction)
    sky_vec = (-sdir[0], -sdir[1], abs(sdir[2]) if sdir[2] != 0.0 else 1.0)
    veg_enabled = umcf.vegetation.vegetation_model != "none" or bool(umcf.vegetation.features)
    data: dict[str, Any] = {
        "writeViewFactorMatrix": True,
        "writeFacesAgglomeration": False,
        "skyPosVector": sky_vec,
        "vegetation": veg_enabled,
        "debug": bool(debug),
    }
    return dl.make_file("viewFactorsDict", data, location="system")


def build_face_agglomerate_dict(
    patches: Sequence[str] = (),
    *,
    n_faces_in_coarsest_level: int = 10,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``system/faceAgglomerateDict`` used before ``solarRayTracingGen``."""
    dl = get_dialect(dialect)
    patch_regex = "(" + "|".join(patches) + ")" if patches else ".*"
    data: dict[str, Any] = {
        patch_regex: {
            "nFacesInCoarsestLevel": int(n_faces_in_coarsest_level),
            "featureAngle": 30,
        }
    }
    return dl.make_file("faceAgglomerateDict", data, location="system")


def build_region_properties_dict(
    *,
    fluid_regions: Sequence[str] = ("air",),
    solid_regions: Sequence[str] = ("solid",),
    vegetation_regions: Sequence[str] = (),
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``constant/regionProperties`` for forward-compatible multi-region HAM builds."""
    dl = get_dialect(dialect)
    f_str = " ".join(fluid_regions)
    s_str = " ".join(solid_regions)
    v_str = " ".join(vegetation_regions)
    data: dict[str, Any] = {
        "regions": FoamRaw(
            f"(\n    fluid ({f_str})\n    solid ({s_str})\n    vegetation ({v_str})\n)"
        )
    }
    return dl.make_file("regionProperties", data, location="constant")


def build_ham_solid_transport_properties(
    materials: Mapping[str, Any],
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build multi-region HAM ``constant/solid/transportProperties`` metadata dict."""
    dl = get_dialect(dialect)
    mat_entries: dict[str, Any] = {}
    for name, ham in materials.items():
        mat_entries[str(name)] = {
            "buildingMaterialModel": ham.material_model,
            "rho": ham.density,
            "cap": ham.specific_heat,
            "lambda": ham.thermal_conductivity,
            "porosity": ham.porosity,
            "thickness": ham.thickness_m,
            "nLayers": ham.n_solid_layers,
            "initialTemperature": ham.initial_temperature_k,
            "initialCapillaryPressure": ham.initial_capillary_pressure,
        }
    return dl.make_file("transportProperties", {"materials": mat_entries}, location="constant/solid")


# ---------------------------------------------------------------------------
# `0/` Initial & Boundary Field Builders (`U`, `p`, `p_rgh`, `T`, `w`, `k`, `epsilon`/`omega`, `nut`, `alphat`, `LAD`)
# ---------------------------------------------------------------------------


def _patch_bc_for_field(
    field_name: str,
    patch_name: str,
    bc: Any,
    ref: dict[str, Any],
    umcf: ModelUMCFProperties,
    dl: OpenFOAMDialect,
) -> dict[str, Any]:
    """Compute OpenFOAM v13 UMCF boundaryField dict for one patch and one field."""
    p_ref = ref["p_ref"]
    t_ref = ref["t_ref"]
    w_init = ref["w_init"]
    u_init = ref["u_init"]
    k_init = ref["k_init"]
    eps_init = ref["eps_init"]
    omega_init = ref["omega_init"]

    # Check if this patch is a configured water surface with fixed temperature/humidity
    water_feat: WaterSurfaceFeature | None = None
    for feat in umcf.water_surface.surfaces.values():
        if patch_name in feat.patches:
            water_feat = feat
            break

    # Fallback default box patch
    if isinstance(bc, tuple) and bc and bc[0] == "_default_box":
        _, side, ptype = bc
        if ptype in ("symmetry", "symmetryPlane"):
            return {"type": ptype}
        if side == "minX":  # inlet
            if field_name == "U":
                return {"type": "fixedValue", "value": FoamUniform(u_init)}
            if field_name == "p":
                return {"type": "calculated", "value": FoamUniform(p_ref)}
            if field_name == "p_rgh":
                return {"type": "fixedFluxPressure", "value": FoamUniform(p_ref), "gradient": FoamUniform(0)}
            if field_name == "T":
                return {"type": "fixedValue", "value": FoamUniform(t_ref)}
            if field_name == "w":
                return {"type": "fixedValue", "value": FoamUniform(w_init)}
            if field_name == "k":
                return {"type": "fixedValue", "value": FoamUniform(k_init)}
            if field_name == "epsilon":
                return {"type": "fixedValue", "value": FoamUniform(eps_init)}
            if field_name == "omega":
                return {"type": "fixedValue", "value": FoamUniform(omega_init)}
            if field_name in ("nut", "alphat"):
                return {"type": "calculated", "value": FoamUniform(0.1)}
            return {"type": "zeroGradient"}
        if side == "maxX":  # outlet
            if field_name == "U":
                return {"type": "inletOutlet", "inletValue": FoamUniform((0, 0, 0)), "value": FoamUniform(u_init)}
            if field_name == "p":
                return {"type": "calculated", "value": FoamUniform(p_ref)}
            if field_name == "p_rgh":
                return {"type": "fixedValue", "value": FoamUniform(p_ref)}
            if field_name == "T":
                return {"type": "inletOutlet", "inletValue": FoamUniform(t_ref), "value": FoamUniform(t_ref)}
            if field_name == "w":
                return {"type": "inletOutlet", "inletValue": FoamUniform(w_init), "value": FoamUniform(w_init)}
            if field_name in ("k", "epsilon", "omega", "LAD"):
                return {"type": "zeroGradient"}
            if field_name in ("nut", "alphat"):
                return {"type": "calculated", "value": FoamUniform(0.1)}
            return {"type": "zeroGradient"}
        if side == "maxZ":  # top
            return {"type": "slip"}
        # minZ (ground) -> wall
        bc = None

    btype = type(bc).__name__ if bc is not None else "WallBC"

    if btype == "SymmetryBC":
        return {"type": "symmetryPlane" if getattr(bc, "planar", True) else "symmetry"}
    if btype == "EmptyBC":
        return {"type": "empty"}

    if btype == "WallBC" or btype == "CoupledThermalBC" or bc is None:
        no_slip = bool(getattr(bc, "no_slip", True)) if bc is not None else True
        if not no_slip:
            return {"type": "slip"}
        if field_name == "U":
            return {"type": "noSlip"}
        if field_name == "p":
            return {"type": "calculated", "value": FoamUniform(p_ref)}
        if field_name == "p_rgh":
            return {
                "type": "fixedFluxPressure",
                "value": FoamUniform(p_ref),
                "gradient": FoamUniform(0),
            }
        if field_name == "T":
            temp_k = getattr(bc, "temperature_k", None) if bc is not None else None
            if temp_k is None and btype == "CoupledThermalBC":
                temp_k = getattr(bc, "ambient_temperature_k", None)
            if temp_k is None and water_feat is not None:
                temp_k = water_feat.temperature
            if temp_k is not None:
                return {"type": "fixedValue", "value": FoamUniform(float(temp_k))}
            return {"type": "zeroGradient"}
        if field_name == "w":
            if water_feat is not None:
                return {"type": "fixedValue", "value": FoamUniform(water_feat.humidity_ratio)}
            return {"type": "zeroGradient"}
        if field_name == "k":
            return {"type": "kqRWallFunction", "value": FoamUniform(k_init)}
        if field_name == "epsilon":
            return {"type": "epsilonWallFunction", "value": FoamUniform(eps_init)}
        if field_name == "omega":
            return {"type": "omegaWallFunction", "value": FoamUniform(omega_init)}
        if field_name == "nut":
            z0 = getattr(bc, "roughness_z0", None) if bc is not None else None
            if z0 is not None and float(z0) > 0.0:
                return {
                    "type": dl.atm_nut_wall_function,
                    "z0": FoamUniform(float(z0)),
                    "value": FoamUniform(0.0),
                }
            return {"type": "nutkWallFunction", "value": FoamUniform(0.1)}
        if field_name == "alphat":
            return {"type": "compressible::alphatWallFunction", "value": FoamUniform(0.1)}
        return {"type": "zeroGradient"}

    if btype == "VelocityInletBC":
        vel = _vec_tuple(getattr(bc, "velocity", u_init))
        k_v, eps_v, omg_v = _compute_inlet_turbulence(
            _vec_mag(vel),
            float(getattr(bc, "turbulence_intensity", 0.05)),
            float(getattr(bc, "mixing_length", 0.5)),
        )
        t_v = float(getattr(bc, "temperature_k", t_ref))
        w_v = float(bc.humidity_ratio) if getattr(bc, "humidity_ratio", None) is not None else w_init
        if field_name == "U":
            return {"type": "fixedValue", "value": FoamUniform(vel)}
        if field_name == "p":
            return {"type": "calculated", "value": FoamUniform(p_ref)}
        if field_name == "p_rgh":
            return {"type": "fixedFluxPressure", "value": FoamUniform(p_ref), "gradient": FoamUniform(0)}
        if field_name == "T":
            return {"type": "fixedValue", "value": FoamUniform(t_v)}
        if field_name == "w":
            return {"type": "fixedValue", "value": FoamUniform(w_v)}
        if field_name == "k":
            return {"type": "fixedValue", "value": FoamUniform(k_v)}
        if field_name == "epsilon":
            return {"type": "fixedValue", "value": FoamUniform(eps_v)}
        if field_name == "omega":
            return {"type": "fixedValue", "value": FoamUniform(omg_v)}
        if field_name in ("nut", "alphat"):
            return {"type": "calculated", "value": FoamUniform(0.1)}
        return {"type": "zeroGradient"}

    if btype == "ABLInletBC":
        u_ref = float(getattr(bc, "reference_velocity", 5.0))
        z_ref = float(getattr(bc, "reference_height", 10.0))
        z0 = float(getattr(bc, "roughness_z0", 0.1))
        z_ground = float(getattr(bc, "ground_z", 0.0))
        flow_dir = _normalize(_vec_tuple(getattr(bc, "flow_direction", (1.0, 0.0, 0.0))))
        z_dir = _normalize(_vec_tuple(getattr(bc, "z_direction", (0.0, 0.0, 1.0))))
        t_v = float(getattr(bc, "temperature_k", t_ref))
        w_v = float(bc.humidity_ratio) if getattr(bc, "humidity_ratio", None) is not None else w_init
        k_v, eps_v, omg_v = _compute_abl_turbulence(u_ref, z_ref, z0)

        if field_name == "U":
            return {
                "type": "atmBoundaryLayerInletVelocity",
                "Uref": u_ref,
                "Zref": z_ref,
                "zDir": z_dir,
                "flowDir": flow_dir,
                "z0": FoamUniform(z0),
                "zGround": FoamUniform(z_ground),
                "value": FoamUniform((flow_dir[0] * u_ref, flow_dir[1] * u_ref, flow_dir[2] * u_ref)),
            }
        if field_name == "p":
            return {"type": "calculated", "value": FoamUniform(p_ref)}
        if field_name == "p_rgh":
            return {"type": "fixedFluxPressure", "value": FoamUniform(p_ref), "gradient": FoamUniform(0)}
        if field_name == "T":
            return {"type": "fixedValue", "value": FoamUniform(t_v)}
        if field_name == "w":
            return {"type": "fixedValue", "value": FoamUniform(w_v)}
        if field_name == "k":
            return {
                "type": "atmBoundaryLayerInletK",
                "Uref": u_ref,
                "Zref": z_ref,
                "zDir": z_dir,
                "flowDir": flow_dir,
                "z0": FoamUniform(z0),
                "zGround": FoamUniform(z_ground),
                "value": FoamUniform(k_v),
            }
        if field_name == "epsilon":
            return {
                "type": "atmBoundaryLayerInletEpsilon",
                "Uref": u_ref,
                "Zref": z_ref,
                "zDir": z_dir,
                "flowDir": flow_dir,
                "z0": FoamUniform(z0),
                "zGround": FoamUniform(z_ground),
                "value": FoamUniform(eps_v),
            }
        if field_name == "omega":
            if dl.is_esi:
                return {
                    "type": "atmBoundaryLayerInletOmega",
                    "Uref": u_ref,
                    "Zref": z_ref,
                    "zDir": z_dir,
                    "flowDir": flow_dir,
                    "z0": FoamUniform(z0),
                    "zGround": FoamUniform(z_ground),
                    "value": FoamUniform(omg_v),
                }
            # OpenFOAM Foundation v13 does not ship atmBoundaryLayerInletOmega
            return {"type": "fixedValue", "value": FoamUniform(omg_v)}
        if field_name in ("nut", "alphat"):
            return {"type": "calculated", "value": FoamUniform(0.1)}
        return {"type": "zeroGradient"}

    if btype == "PressureOutletBC":
        p_out = p_ref + float(getattr(bc, "gauge_pressure", 0.0))
        t_out = float(getattr(bc, "temperature_k", t_ref))
        w_out = float(bc.humidity_ratio) if getattr(bc, "humidity_ratio", None) is not None else w_init
        if field_name == "U":
            if bool(getattr(bc, "backflow_prevention", True)):
                return {"type": "inletOutlet", "inletValue": FoamUniform((0, 0, 0)), "value": FoamUniform(u_init)}
            return {"type": "zeroGradient"}
        if field_name == "p":
            return {"type": "calculated", "value": FoamUniform(p_out)}
        if field_name == "p_rgh":
            return {"type": "fixedValue", "value": FoamUniform(p_out)}
        if field_name == "T":
            return {"type": "inletOutlet", "inletValue": FoamUniform(t_out), "value": FoamUniform(t_out)}
        if field_name == "w":
            return {"type": "inletOutlet", "inletValue": FoamUniform(w_out), "value": FoamUniform(w_out)}
        if field_name in ("k", "epsilon", "omega", "LAD"):
            return {"type": "zeroGradient"}
        if field_name in ("nut", "alphat"):
            return {"type": "calculated", "value": FoamUniform(0.1)}
        return {"type": "zeroGradient"}

    if btype == "OpeningBC":
        p_tot = p_ref + float(getattr(bc, "total_pressure", 0.0))
        t_amb = float(getattr(bc, "ambient_temperature_k", t_ref))
        w_amb = float(bc.humidity_ratio) if getattr(bc, "humidity_ratio", None) is not None else w_init
        if field_name == "U":
            return {"type": "pressureInletOutletVelocity", "value": FoamUniform((0, 0, 0))}
        if field_name == "p":
            return {"type": "calculated", "value": FoamUniform(p_tot)}
        if field_name == "p_rgh":
            return {"type": "totalPressure", "p0": FoamUniform(p_tot), "value": FoamUniform(p_tot)}
        if field_name == "T":
            return {"type": "inletOutlet", "inletValue": FoamUniform(t_amb), "value": FoamUniform(t_amb)}
        if field_name == "w":
            return {"type": "inletOutlet", "inletValue": FoamUniform(w_amb), "value": FoamUniform(w_amb)}
        if field_name in ("k", "epsilon", "omega"):
            return {"type": "zeroGradient"}
        if field_name in ("nut", "alphat"):
            return {"type": "calculated", "value": FoamUniform(0.1)}
        return {"type": "zeroGradient"}

    return {"type": "zeroGradient"}


def _build_field_file(
    field_name: str,
    foam_class: str,
    dimensions: FoamDimension,
    internal_value: Any,
    patch_specs: Mapping[str, Any],
    ref: dict[str, Any],
    umcf: ModelUMCFProperties,
    dl: OpenFOAMDialect,
    *,
    location: str = "0",
) -> FoamFile:
    boundary_field: dict[str, Any] = {}
    for pname, bc in patch_specs.items():
        boundary_field[pname] = _patch_bc_for_field(field_name, pname, bc, ref, umcf, dl)
    data: dict[str, Any] = {
        "dimensions": dimensions,
        "internalField": FoamUniform(internal_value),
        "boundaryField": boundary_field,
    }
    return dl.make_file(field_name, data, foam_class=foam_class, location=location)


def _format_time_table(schedule: Sequence[tuple[float, float]]) -> str:
    lines = ["("]
    for t, v in schedule:
        lines.append(f"({t:g} {v:g})")
    lines.append(")")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Multi-Region (`foamMultiRun`) Detection & Delegation Helpers
# ---------------------------------------------------------------------------


def _import_multiregion() -> Any:
    """Import ``butterfly_openfoam.multiregion`` lazily."""
    return importlib.import_module("butterfly_openfoam.multiregion")


def is_multiregion_case(case_dir: Union[str, Path]) -> bool:
    """Return True if ``system/controlDict`` defines OpenFOAM v13 ``regionSolvers``."""
    ctrl_path = Path(case_dir) / "system" / "controlDict"
    if not ctrl_path.is_file():
        return False
    try:
        text = ctrl_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    cleaned = re.sub(r"//[^\n]*", "", text)
    cleaned = re.sub(r"/\*.*?\*/", "", cleaned, flags=re.S)
    return bool(re.search(r"\bregionSolvers\b", cleaned))


def _region_field(reg: Any, *names: str) -> Any:
    if isinstance(reg, Mapping):
        for n in names:
            if n in reg and reg[n] is not None:
                return reg[n]
        return None
    for n in names:
        val = getattr(reg, n, None)
        if val is not None:
            return val
    return None


def _is_solid_region_spec(reg: Any) -> bool:
    rkind = str(_region_field(reg, "region_type", "kind", "region_kind") or "").lower()
    rsolver = str(_region_field(reg, "solver") or "").lower()
    return rkind == "solid" or rsolver == "solid"


def _is_fluid_region_spec(reg: Any) -> bool:
    rkind = str(_region_field(reg, "region_type", "kind", "region_kind") or "").lower()
    rsolver = str(_region_field(reg, "solver") or "").lower()
    if rkind == "fluid":
        return True
    if rkind == "solid" or rsolver == "solid":
        return False
    return bool(rsolver)


def _solid_zones(model: Any) -> list[Any]:
    zones: list[Any] = []
    for zone in getattr(model, "zones", ()) or ():
        role = str(getattr(zone, "role", ""))
        zp = getattr(getattr(zone, "properties", None), "umcf", None)
        zkind = getattr(zp, "zone_kind", None) if zp is not None else None
        if role in ("solid_building", "solid_ground") or zkind == "solid":
            zones.append(zone)
    return zones


def _collect_ham_materials(model: Any) -> dict[str, Any]:
    ham_materials: dict[str, Any] = {}
    for surf in getattr(model, "surfaces", ()) or ():
        sp = getattr(getattr(surf, "properties", None), "umcf", None)
        if sp is not None and getattr(sp, "ham_material", None) is not None:
            ham_materials[str(surf.identifier)] = sp.ham_material
    for zone in getattr(model, "zones", ()) or ():
        zp = getattr(getattr(zone, "properties", None), "umcf", None)
        if zp is not None and getattr(zp, "ham_material", None) is not None:
            ham_materials[str(zone.identifier)] = zp.ham_material
    return ham_materials


def is_multiregion_umcf_model(model: Any) -> bool:
    """Return True when ``model`` should be written as a ``foamMultiRun`` multi-region case.

    Active when ``model.solver_settings.multi_region`` is set, or when
    ``model.properties.umcf.multi_region`` is True with solid regions present
    (while preserving single-region HAM scaffolding when only legacy
    ``ham_material`` metadata is attached without ``SolverSettings.multi_region``).
    """
    ss = getattr(model, "solver_settings", None)
    mr = getattr(ss, "multi_region", None) if ss is not None else None
    if mr is not None and mr is not False:
        return True

    umcf = _get_umcf_props(model)
    if not umcf.multi_region:
        return False

    explicit_regions = getattr(model, "regions", None) or ()
    if any(_is_solid_region_spec(r) for r in explicit_regions):
        return True

    if _solid_zones(model) and not _collect_ham_materials(model):
        return True

    return False


def _resolve_fluid_region_names(model: Any, mr: Any | None = None) -> list[str]:
    names: list[str] = []
    regions = getattr(mr, "regions", None) if mr is not None else None
    if not regions:
        regions = getattr(model, "regions", None) or ()
    for reg in regions or ():
        if _is_fluid_region_spec(reg):
            rname = str(_region_field(reg, "name", "identifier") or "")
            if rname and rname not in names:
                names.append(rname)
    if not names and mr is not None:
        fr_attr = getattr(mr, "fluid_regions", None)
        if fr_attr:
            for item in fr_attr:
                rname = str(item if isinstance(item, str) else _region_field(item, "name", "identifier") or "")
                if rname and rname not in names:
                    names.append(rname)
        else:
            single_fr = getattr(mr, "fluid_region", None)
            if single_fr:
                rname = str(
                    single_fr
                    if isinstance(single_fr, str)
                    else _region_field(single_fr, "name", "identifier") or ""
                )
                if rname:
                    names.append(rname)
    return names or ["air"]


def _fvsolution_has_field(mapping: Mapping[str, Any], field_name: str) -> bool:
    for raw_key in mapping:
        key = str(raw_key).strip().strip('"').strip("'")
        if key == field_name:
            return True
        trimmed = key[:-2] if key.endswith(".*") else key
        if trimmed == field_name:
            return True
        if trimmed.startswith("(") and trimmed.endswith(")"):
            tokens = [t.strip() for t in trimmed[1:-1].split("|")]
            if field_name in tokens:
                return True
    return False


def _try_build_multiregion_settings_from_zones(model: Any) -> Any | None:
    """Attempt to synthesize ``MultiRegionSettings`` from solid zones when unset."""
    solid_zones = _solid_zones(model)
    if not solid_zones:
        return None
    mr_cls = None
    reg_cls = None
    for mod_name in ("butterfly.solver", "butterfly.multiregion"):
        try:
            mod = __import__(mod_name, fromlist=["MultiRegionSettings", "RegionSpec"])
            mr_cls = getattr(mod, "MultiRegionSettings", None)
            reg_cls = getattr(mod, "RegionSpec", None)
            if mr_cls is not None and reg_cls is not None:
                break
        except ImportError:
            continue
    if mr_cls is None or reg_cls is None:
        return None
    try:
        regions = [reg_cls(name="air", solver="urbanMicroclimate")]
        for z in solid_zones:
            bbox = getattr(z, "bounding_box", None)
            cz_box = (
                (bbox.min_point, bbox.max_point)
                if bbox is not None and hasattr(bbox, "min_point") and hasattr(bbox, "max_point")
                else None
            )
            regions.append(
                reg_cls(
                    name=str(z.identifier),
                    solver="solid",
                    cell_zone_box=cz_box,
                )
            )
        return mr_cls(regions=regions)
    except Exception:
        return None


def _write_umcf_multiregion_case(
    model: Any,
    case_path: Path,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    write_mesh_files: bool = True,
    include_libs: bool = False,
    write_calc_lai_inputs: bool | None = None,
    write_ray_tracing_inputs: bool | None = None,
) -> Path:
    """Delegate multi-region UMCF case writing to ``butterfly_openfoam.multiregion`` and add UMCF fluid files."""
    mr_mod = _import_multiregion()
    dl = get_dialect(dialect)
    umcf = _get_umcf_props(model)
    ref = _infer_reference_conditions(model, umcf)
    patch_specs = _collect_patch_specs(model)
    ss = getattr(model, "solver_settings", None)
    mr = getattr(ss, "multi_region", None) if ss is not None else None

    saved_attrs: list[tuple[Any, str, Any]] = []
    try:
        if ss is not None and (mr is None or mr is False):
            synth_mr = _try_build_multiregion_settings_from_zones(model)
            if synth_mr is not None:
                try:
                    saved_attrs.append((ss, "multi_region", mr))
                    setattr(ss, "multi_region", synth_mr)
                    mr = synth_mr
                except (AttributeError, TypeError):
                    saved_attrs.pop()

        if mr is not None:
            for reg in getattr(mr, "regions", ()) or ():
                if _is_fluid_region_spec(reg):
                    cur_solver = getattr(reg, "solver", None)
                    if cur_solver != "urbanMicroclimate":
                        try:
                            setattr(reg, "solver", "urbanMicroclimate")
                            saved_attrs.append((reg, "solver", cur_solver))
                        except (AttributeError, TypeError):
                            pass

        if ss is not None and getattr(ss, "solver", None) != "urbanMicroclimate":
            cur_ss_solver = getattr(ss, "solver", None)
            try:
                setattr(ss, "solver", "urbanMicroclimate")
                saved_attrs.append((ss, "solver", cur_ss_solver))
            except (AttributeError, TypeError):
                pass

        out_path = Path(
            mr_mod.write_multiregion_case(
                model,
                case_path,
                dialect=dialect,
                write_mesh_files=write_mesh_files,
            )
        ).resolve()
    finally:
        for obj, attr, orig in reversed(saved_attrs):
            try:
                setattr(obj, attr, orig)
            except (AttributeError, TypeError):
                pass

    fluid_regions = _resolve_fluid_region_names(model, mr)

    # Ensure system/controlDict maps fluid regions to `urbanMicroclimate` and honours `include_libs`
    ctrl_path = out_path / "system" / "controlDict"
    if ctrl_path.is_file():
        try:
            ctrl = FoamFile.from_file(ctrl_path)
            ctrl_dirty = False
            rsolvers = ctrl.data.get("regionSolvers")
            if isinstance(rsolvers, dict):
                for rname, rval in list(rsolvers.items()):
                    if str(rval) in ("fluid", "incompressibleFluid", "isothermalFluid", "urbanMicroclimate"):
                        if rname not in fluid_regions:
                            fluid_regions.append(rname)
                        if rval != "urbanMicroclimate":
                            rsolvers[rname] = "urbanMicroclimate"
                            ctrl_dirty = True
                for freg in fluid_regions:
                    if freg in rsolvers and rsolvers[freg] != "urbanMicroclimate":
                        rsolvers[freg] = "urbanMicroclimate"
                        ctrl_dirty = True
            if include_libs:
                lib_entry = '"liburbanMicroclimate.so"'
                existing_libs = ctrl.data.get("libs")
                if isinstance(existing_libs, FoamList):
                    items = list(existing_libs.items)
                elif isinstance(existing_libs, (list, tuple)):
                    items = list(existing_libs)
                else:
                    items = []
                if not any("liburbanMicroclimate.so" in str(x) for x in items):
                    items.insert(0, lib_entry)
                    ctrl.data["libs"] = FoamList(items)
                    ctrl_dirty = True
            if ctrl_dirty:
                ctrl.write(ctrl_path)
        except Exception:
            logger.debug("Skipping controlDict post-patch for %s", ctrl_path, exc_info=True)

    steady = bool(getattr(ss, "steady", True)) if ss is not None else True
    bounded = "bounded " if steady else ""
    relax = dict(getattr(ss, "relaxation_factors", {}) or {}) if ss else {}
    veg_active = umcf.vegetation.vegetation_model != "none" or bool(umcf.vegetation.features)
    emit_lai = veg_active if write_calc_lai_inputs is None else bool(write_calc_lai_inputs)

    for freg in fluid_regions:
        const_dir = out_path / "constant" / freg
        const_dir.mkdir(parents=True, exist_ok=True)
        const_loc = f"constant/{freg}"

        # 5 custom UMCF constant/<fluid_region>/*Properties dictionaries
        build_water_surface_properties_dict(
            umcf, model=model, dialect=dl, location=const_loc
        ).write(const_dir / "waterSurfaceProperties")
        build_grass_properties_dict(
            umcf, model=model, dialect=dl, location=const_loc
        ).write(const_dir / "grassProperties")
        build_soil_material_properties_dict(
            umcf, model=model, dialect=dl, location=const_loc
        ).write(const_dir / "soilMaterialProperties")
        build_solar_load_properties_dict(
            umcf, model=model, dialect=dl, location=const_loc
        ).write(const_dir / "solarLoadProperties")
        build_vegetation_properties_dict(
            umcf, model=model, patch_specs=patch_specs, dialect=dl, location=const_loc
        ).write(const_dir / "vegetationProperties")

        # Mandatory 0/<fluid_region>/w field (+ coupled-interface fallback)
        zero_reg_dir = out_path / "0" / freg
        zero_reg_dir.mkdir(parents=True, exist_ok=True)
        zero_loc = f"0/{freg}"
        extra_patches: list[str] = []
        t_path = zero_reg_dir / "T"
        if t_path.is_file():
            try:
                t_file = FoamFile.from_file(t_path)
                bf = t_file.data.get("boundaryField")
                if isinstance(bf, Mapping):
                    for pname in bf:
                        if pname not in patch_specs:
                            extra_patches.append(str(pname))
            except Exception:
                pass

        w_file = _build_field_file(
            "w",
            "volScalarField",
            DIM_DIMENSIONLESS,
            ref["w_init"],
            patch_specs,
            ref,
            umcf,
            dl,
            location=zero_loc,
        )
        w_bf = w_file.data["boundaryField"]
        # Ensure general ".*" comes BEFORE specific coupled interface entries (".*_to_.*")
        if ".*" not in w_bf:
            w_bf[".*"] = {"type": "zeroGradient"}
        for ep in extra_patches:
            if ep == ".*":
                continue
            if ep not in w_bf:
                w_bf[ep] = {"type": "zeroGradient"}
        if ".*_to_.*" not in w_bf:
            w_bf[".*_to_.*"] = {"type": "zeroGradient"}
        w_file.write(zero_reg_dir / "w")

        if umcf.ambient_temperature_schedule:
            (zero_reg_dir / "Tambient").write_text(
                _format_time_table(umcf.ambient_temperature_schedule),
                encoding="utf-8",
                newline="\n",
            )
        if umcf.ambient_humidity_schedule:
            (zero_reg_dir / "wambient").write_text(
                _format_time_table(umcf.ambient_humidity_schedule),
                encoding="utf-8",
                newline="\n",
            )
        if emit_lai:
            lad_dim = FoamDimension(0, -1, 0, 0, 0, 0, 0)
            lad_val = umcf.vegetation.leaf_area_density
            for feat in umcf.vegetation.features.values():
                if feat.leaf_area_density is not None:
                    lad_val = feat.leaf_area_density
                    break
            lad_file = _build_field_file(
                "LAD",
                "volScalarField",
                lad_dim,
                lad_val,
                patch_specs,
                ref,
                umcf,
                dl,
                location=zero_loc,
            )
            lad_bf = lad_file.data["boundaryField"]
            if ".*" not in lad_bf:
                lad_bf[".*"] = {"type": "zeroGradient"}
            for ep in extra_patches:
                if ep == ".*":
                    continue
                if ep not in lad_bf:
                    lad_bf[ep] = {"type": "zeroGradient"}
            if ".*_to_.*" not in lad_bf:
                lad_bf[".*_to_.*"] = {"type": "zeroGradient"}
            lad_file.write(zero_reg_dir / "LAD")

        # Ensure system/<fluid_region>/fvSchemes includes div(phi,w)
        schemes_path = out_path / "system" / freg / "fvSchemes"
        if schemes_path.is_file():
            try:
                sf = FoamFile.from_file(schemes_path)
                div_schemes = sf.data.get("divSchemes")
                if isinstance(div_schemes, dict) and "div(phi,w)" not in div_schemes:
                    div_schemes["div(phi,w)"] = f"{bounded}Gauss upwind"
                    sf.write(schemes_path)
            except Exception:
                pass

        # Ensure system/<fluid_region>/fvSolution includes `w` solver & relaxation
        sol_path = out_path / "system" / freg / "fvSolution"
        if sol_path.is_file():
            try:
                solf = FoamFile.from_file(sol_path)
                sol_dirty = False
                solvers_blk = solf.data.get("solvers")
                if isinstance(solvers_blk, dict) and not _fvsolution_has_field(solvers_blk, "w"):
                    solvers_blk["w"] = {
                        "solver": "PBiCGStab",
                        "preconditioner": "DILU",
                        "tolerance": 1e-12,
                        "relTol": 0.01,
                    }
                    sol_dirty = True
                rel_blk = solf.data.get("relaxationFactors")
                if isinstance(rel_blk, dict):
                    eq_blk = rel_blk.get("equations")
                    if isinstance(eq_blk, dict) and not _fvsolution_has_field(eq_blk, "w"):
                        eq_blk["w"] = float(relax.get("w", 0.9))
                        sol_dirty = True
                if sol_dirty:
                    solf.write(sol_path)
            except Exception:
                pass

    emit_rt = (
        umcf.solar_load.use_ray_tracing
        if write_ray_tracing_inputs is None
        else bool(write_ray_tracing_inputs)
    )
    if emit_rt:
        build_view_factors_dict(umcf, dialect=dl).write(out_path / "system" / "viewFactorsDict")
        wall_patches = [
            name
            for name, bc in patch_specs.items()
            if type(bc).__name__ in ("WallBC", "CoupledThermalBC")
        ]
        build_face_agglomerate_dict(wall_patches, dialect=dl).write(
            out_path / "system" / "faceAgglomerateDict"
        )

    return out_path


# ---------------------------------------------------------------------------
# Main UMCF Case Writer
# ---------------------------------------------------------------------------


def write_umcf_case(
    model: Any,
    case_dir: Union[str, Path],
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    write_mesh_files: bool = True,
    include_libs: bool = False,
    write_calc_lai_inputs: bool | None = None,
    write_ray_tracing_inputs: bool | None = None,
) -> Path:
    """Write a complete OpenFOAM Foundation v13 ``foamRun -solver urbanMicroclimate`` case.

    When multi-region mode is active (``model.solver_settings.multi_region`` is
    set, or ``model.properties.umcf.multi_region`` is True with solid regions
    present), delegates cleanly to ``butterfly_openfoam.multiregion.write_multiregion_case``
    and emits UMCF fluid-region dictionaries (``constant/<fluid_region>/*Properties``)
    and humidity field (``0/<fluid_region>/w``) for ``foamMultiRun``.

    Single-region mode writes:
    - ``system/{controlDict, fvSchemes, fvSolution, fvConstraints, blockMeshDict}``
      (plus optional ``snappyHexMeshDict``/``surfaceFeaturesDict``/``viewFactorsDict``)
    - ``constant/{g, momentumTransport, thermophysicalProperties,
      waterSurfaceProperties, grassProperties, soilMaterialProperties,
      solarLoadProperties, vegetationProperties}``
      (plus optional ``regionProperties`` & ``solid/transportProperties`` for multi-region HAM)
    - ``0/{U, p, p_rgh, T, w, k, epsilon|omega, nut, alphat}``
      (plus optional ``0/{Tambient, wambient, LAD}``)
    """
    case_path = Path(case_dir).resolve()
    from .ham import is_coupled_ham_model, write_ham_case

    if is_coupled_ham_model(model):
        write_ham_case(model, case_path, overwrite=True)
        return case_path
    if is_multiregion_umcf_model(model):
        return _write_umcf_multiregion_case(
            model,
            case_path,
            dialect=dialect,
            write_mesh_files=write_mesh_files,
            include_libs=include_libs,
            write_calc_lai_inputs=write_calc_lai_inputs,
            write_ray_tracing_inputs=write_ray_tracing_inputs,
        )

    dl = get_dialect(dialect)
    case_path.mkdir(parents=True, exist_ok=True)
    umcf = _get_umcf_props(model)
    ref = _infer_reference_conditions(model, umcf)
    regime, turb_model = _infer_turbulence(model)
    patch_specs = _collect_patch_specs(model)

    ss = getattr(model, "solver_settings", None)
    ms = getattr(model, "mesh_settings", None)
    n_procs_solver = int(getattr(ss, "n_processors", 1) or 1) if ss is not None else 1
    n_procs_mesh = int(getattr(ms, "n_processors", 1) or 1) if ms is not None else 1
    n_procs = max(n_procs_solver, n_procs_mesh)

    # 1. Meshing dictionaries (blockMeshDict + optional STL / snappyHexMeshDict)
    if write_mesh_files:
        backend = str(getattr(ms, "backend", "blockMesh")) if ms is not None else "blockMesh"
        if backend == "blockMesh":
            build_block_mesh_dict(model, dialect=dl).write(case_path / "system" / "blockMeshDict")
        else:
            write_meshing_files(model, case_path, dialect=dl)

    # 2. system/ dictionaries
    build_umcf_control_dict(model, dialect=dl, include_libs=include_libs).write(
        case_path / "system" / "controlDict"
    )
    build_umcf_fv_schemes(model, dialect=dl).write(case_path / "system" / "fvSchemes")
    build_umcf_fv_solution(model, dialect=dl).write(case_path / "system" / "fvSolution")
    build_umcf_fv_constraints(dialect=dl).write(case_path / "system" / "fvConstraints")
    if n_procs > 1:
        build_decompose_par_dict(n_procs, dialect=dl).write(
            case_path / "system" / "decomposeParDict"
        )

    # 3. Core constant/ dictionaries
    fp = getattr(ss, "fluid_properties", None) if ss is not None else None
    gravity = _vec_tuple(getattr(fp, "gravity", (0.0, 0.0, -9.81)) if fp else (0.0, 0.0, -9.81))
    _, g_file = dl.build_gravity_file(gravity)
    g_file.write(case_path / "constant" / "g")
    build_umcf_momentum_transport(model, dialect=dl).write(
        case_path / "constant" / "momentumTransport"
    )
    build_umcf_thermophysical_properties(model, dialect=dl).write(
        case_path / "constant" / "thermophysicalProperties"
    )

    # 4. Five custom UMCF constant/*Properties dictionaries
    build_water_surface_properties_dict(umcf, model=model, dialect=dl).write(
        case_path / "constant" / "waterSurfaceProperties"
    )
    build_grass_properties_dict(umcf, model=model, dialect=dl).write(
        case_path / "constant" / "grassProperties"
    )
    build_soil_material_properties_dict(umcf, model=model, dialect=dl).write(
        case_path / "constant" / "soilMaterialProperties"
    )
    build_solar_load_properties_dict(umcf, model=model, dialect=dl).write(
        case_path / "constant" / "solarLoadProperties"
    )
    build_vegetation_properties_dict(
        umcf, model=model, patch_specs=patch_specs, dialect=dl
    ).write(
        case_path / "constant" / "vegetationProperties"
    )

    # 5. Mandatory 0/ initial and boundary fields (including w MUST_READ!)
    zero_dir = case_path / "0"
    zero_dir.mkdir(parents=True, exist_ok=True)

    _build_field_file(
        "U", "volVectorField", DIM_VELOCITY, ref["u_init"], patch_specs, ref, umcf, dl
    ).write(zero_dir / "U")
    _build_field_file(
        "p", "volScalarField", DIM_PRESSURE, ref["p_ref"], patch_specs, ref, umcf, dl
    ).write(zero_dir / "p")
    _build_field_file(
        "p_rgh", "volScalarField", DIM_PRESSURE, ref["p_ref"], patch_specs, ref, umcf, dl
    ).write(zero_dir / "p_rgh")
    _build_field_file(
        "T", "volScalarField", DIM_TEMPERATURE, ref["t_ref"], patch_specs, ref, umcf, dl
    ).write(zero_dir / "T")
    _build_field_file(
        "w", "volScalarField", DIM_DIMENSIONLESS, ref["w_init"], patch_specs, ref, umcf, dl
    ).write(zero_dir / "w")
    _build_field_file(
        "alphat", "volScalarField", DIM_THERMAL_DIFFUSIVITY_COMP, 0.1, patch_specs, ref, umcf, dl
    ).write(zero_dir / "alphat")

    if regime != "laminar":
        _build_field_file(
            "nut", "volScalarField", DIM_KINEMATIC_VISCOSITY, 0.1, patch_specs, ref, umcf, dl
        ).write(zero_dir / "nut")
        _build_field_file(
            "k", "volScalarField", DIM_TURBULENCE_K, ref["k_init"], patch_specs, ref, umcf, dl
        ).write(zero_dir / "k")
        if turb_model in ("kOmegaSST", "kOmega"):
            _build_field_file(
                "omega",
                "volScalarField",
                DIM_TURBULENCE_OMEGA,
                ref["omega_init"],
                patch_specs,
                ref,
                umcf,
                dl,
            ).write(zero_dir / "omega")
        else:
            _build_field_file(
                "epsilon",
                "volScalarField",
                DIM_TURBULENCE_EPSILON,
                ref["eps_init"],
                patch_specs,
                ref,
                umcf,
                dl,
            ).write(zero_dir / "epsilon")

    # 6. Optional ambient schedules (`0/Tambient`, `0/wambient`)
    if umcf.ambient_temperature_schedule:
        (zero_dir / "Tambient").write_text(
            _format_time_table(umcf.ambient_temperature_schedule),
            encoding="utf-8",
            newline="\n",
        )
    if umcf.ambient_humidity_schedule:
        (zero_dir / "wambient").write_text(
            _format_time_table(umcf.ambient_humidity_schedule),
            encoding="utf-8",
            newline="\n",
        )

    # 7. Pre-processing hooks: `calcLAI` (`0/LAD`) and `solarRayTracingGen` (`viewFactorsDict`)
    veg_active = umcf.vegetation.vegetation_model != "none" or bool(umcf.vegetation.features)
    emit_lai = veg_active if write_calc_lai_inputs is None else bool(write_calc_lai_inputs)
    if emit_lai:
        lad_dim = FoamDimension(0, -1, 0, 0, 0, 0, 0)  # m2/m3 = 1/m
        lad_val = umcf.vegetation.leaf_area_density
        for feat in umcf.vegetation.features.values():
            if feat.leaf_area_density is not None:
                lad_val = feat.leaf_area_density
                break
        _build_field_file(
            "LAD", "volScalarField", lad_dim, lad_val, patch_specs, ref, umcf, dl
        ).write(zero_dir / "LAD")

    emit_rt = (
        umcf.solar_load.use_ray_tracing
        if write_ray_tracing_inputs is None
        else bool(write_ray_tracing_inputs)
    )
    if emit_rt:
        build_view_factors_dict(umcf, dialect=dl).write(case_path / "system" / "viewFactorsDict")
        wall_patches = [
            name
            for name, bc in patch_specs.items()
            if type(bc).__name__ in ("WallBC", "CoupledThermalBC")
        ]
        build_face_agglomerate_dict(wall_patches, dialect=dl).write(
            case_path / "system" / "faceAgglomerateDict"
        )

    # 8. Forward-compatible multi-region HAM scaffolding (`constant/regionProperties`)
    ham_materials: dict[str, Any] = {}
    for surf in getattr(model, "surfaces", []):
        sp = getattr(getattr(surf, "properties", None), "umcf", None)
        if sp is not None and getattr(sp, "ham_material", None) is not None:
            ham_materials[str(surf.identifier)] = sp.ham_material
    for zone in getattr(model, "zones", []):
        zp = getattr(getattr(zone, "properties", None), "umcf", None)
        if zp is not None and getattr(zp, "ham_material", None) is not None:
            ham_materials[str(zone.identifier)] = zp.ham_material

    if umcf.multi_region or ham_materials:
        solid_regions = ("solid",) if (umcf.multi_region or ham_materials) else ()
        veg_regions = ("vegetation",) if veg_active else ()
        build_region_properties_dict(
            fluid_regions=("air",),
            solid_regions=solid_regions,
            vegetation_regions=veg_regions,
            dialect=dl,
        ).write(case_path / "constant" / "regionProperties")
        if ham_materials:
            build_ham_solid_transport_properties(ham_materials, dialect=dl).write(
                case_path / "constant" / "solid" / "transportProperties"
            )

    return case_path


# ---------------------------------------------------------------------------
# Live WSL2 Execution Helpers (`check_umcf_solver`, `run_umcf_case`, `run_calc_lai`, `run_solar_ray_tracing`)
# ---------------------------------------------------------------------------


def check_umcf_solver(config: WSLConfig | None = None) -> dict[str, Any]:
    """Probe WSL2 OpenFOAM v13 for ``foamRun``, ``liburbanMicroclimate.so``, ``bfUrbanHAM``, ``calcLAI``, and ``solarRayTracingGen``."""
    from .ham import HAM_ROOT

    info: EnvironmentInfo = detect_environment(config)
    ham_bin = None
    if info.wsl_available:
        chk = run_command(
            f'ham="{HAM_ROOT}/bin/bfUrbanHAM" && test -x "$ham" && printf "%s" "$ham"',
            config=config,
            check=False,
            timeout=15.0,
        )
        if chk.ok and chk.stdout.strip():
            ham_bin = chk.stdout.strip()
    return {
        "wsl_available": info.wsl_available,
        "distro": info.distro,
        "openfoam_version": info.openfoam_version,
        "dialect": info.dialect,
        "foam_run": info.foam_run,
        "umcf_available": info.umcf_available,
        "lib_urban_microclimate": info.lib_urban_microclimate,
        "ham_solver_available": ham_bin is not None,
        "bf_urban_ham": ham_bin,
        "calc_lai": info.calc_lai,
        "solar_ray_tracing_gen": info.solar_ray_tracing_gen,
        "foam_user_libbin": info.foam_user_libbin,
        "foam_user_appbin": info.foam_user_appbin,
        "warnings": list(info.warnings),
    }


def run_umcf_case(
    case_dir: Union[str, Path],
    *,
    mesh_backend: str = "auto",
    run_block_mesh: bool | None = None,
    run_calc_lai_hook: bool = False,
    run_ray_tracing_hook: bool = False,
    multi_region: bool | None = None,
    n_processors: int = 1,
    config: WSLConfig | None = None,
    cleanup_staged: bool = True,
    stream_callback: Callable[[str], None] | None = None,
    timeout: float | None = None,
    check: bool = True,
    monitor: ExecutionMonitor | None = None,
) -> tuple[CommandResult, dict[str, list[float]]]:
    """Execute ``foamRun -solver urbanMicroclimate`` (or ``foamMultiRun``) in WSL2.

    Automatically detects OpenFOAM v13 multi-region cases when
    ``system/controlDict`` contains ``regionSolvers`` (or when
    ``multi_region=True``) and delegates to
    ``butterfly_openfoam.multiregion.run_multiregion_case``.

    Parameters
    ----------
    mesh_backend:
        Meshing strategy before the solver:
        - ``"auto"`` (default): if ``system/snappyHexMeshDict`` exists, runs
          ``blockMesh`` -> ``surfaceFeatures`` (if ``system/surfaceFeaturesDict``
          exists) -> ``snappyHexMesh -overwrite``; otherwise runs ``blockMesh``.
        - ``"blockMesh"``: runs ``blockMesh`` only.
        - ``"snappyHexMesh"``: runs ``blockMesh`` -> ``surfaceFeatures`` (if
          present) -> ``snappyHexMesh -overwrite``.
        - ``"none"``: skips meshing completely so an existing ``constant/polyMesh``
          is preserved.
    run_block_mesh:
        Deprecated legacy flag kept for backward compatibility. When ``False``
        and ``mesh_backend == "auto"``, treated as ``mesh_backend="none"``.
    multi_region:
        Optional override to force ``foamMultiRun`` (``True``) or single-region
        ``foamRun`` (``False``). When ``None`` (default), auto-detects from
        ``regionSolvers`` in ``system/controlDict``.
    """
    valid_backends = ("auto", "blockMesh", "snappyHexMesh", "none")
    if mesh_backend not in valid_backends:
        raise ValueError(
            f"Invalid mesh_backend {mesh_backend!r}. Expected one of {valid_backends}."
        )

    win_case = Path(case_dir).resolve()

    effective_backend = mesh_backend
    if run_block_mesh is False and effective_backend == "auto":
        effective_backend = "none"

    use_multi_region = (
        is_multiregion_case(win_case) if multi_region is None else bool(multi_region)
    )
    if use_multi_region:
        mr_mod = _import_multiregion()
        mr_kwargs: dict[str, Any] = {
            "run_mesh": (effective_backend != "none"),
            "n_processors": n_processors,
            "config": config,
            "cleanup_staged": cleanup_staged,
            "timeout": timeout,
        }
        try:
            sig_params = inspect.signature(mr_mod.run_multiregion_case).parameters
        except (TypeError, ValueError):
            sig_params = {}
        if stream_callback is not None and "stream_callback" in sig_params:
            mr_kwargs["stream_callback"] = stream_callback
        if "check" in sig_params:
            mr_kwargs["check"] = check
        if monitor is not None and "monitor" in sig_params:
            mr_kwargs["monitor"] = monitor
        mr_result = mr_mod.run_multiregion_case(win_case, **mr_kwargs)
        if isinstance(mr_result, tuple) and len(mr_result) == 2:
            return mr_result
        if isinstance(mr_result, Mapping):
            ok_flag = bool(mr_result.get("ok", True))
            exit_code = int(mr_result.get("exit_code", mr_result.get("returncode", 0 if ok_flag else 1)))
            stdout_txt = str(mr_result.get("stdout", ""))
            stderr_txt = str(mr_result.get("stderr", ""))
            dur = float(mr_result.get("duration_seconds", 0.0))
            cmd_res = CommandResult(
                command="foamMultiRun",
                returncode=exit_code,
                stdout=stdout_txt,
                stderr=stderr_txt,
                duration_seconds=dur,
                early_stopped=bool(mr_result.get("early_stopped", False)),
                stage_stopped=bool(mr_result.get("stage_stopped", False)),
                stopped_after_stage=(
                    str(mr_result["stopped_after_stage"])
                    if mr_result.get("stopped_after_stage")
                    else None
                ),
            )
            residuals_raw = mr_result.get("residuals")
            if isinstance(residuals_raw, Mapping):
                return cmd_res, {str(k): list(v) for k, v in residuals_raw.items()}
            return cmd_res, parse_residuals(stdout_txt)
        return mr_result, parse_residuals(getattr(mr_result, "stdout", ""))

    cfg = config or WSLConfig()

    if effective_backend == "auto":
        resolved_backend = (
            "snappyHexMesh"
            if (win_case / "system" / "snappyHexMeshDict").is_file()
            else "blockMesh"
        )
    else:
        resolved_backend = effective_backend

    if monitor is not None:
        stages: list[StageInfo] = []
        if resolved_backend == "snappyHexMesh":
            if (win_case / "system" / "blockMeshDict").is_file():
                stages.append(StageInfo("blockMesh", "blockMesh"))
            if (win_case / "system" / "surfaceFeaturesDict").is_file():
                stages.append(StageInfo("surfaceFeatures", "surfaceFeatures"))
            stages.append(StageInfo("snappyHexMesh", "snappyHexMesh"))
        elif resolved_backend == "blockMesh":
            if (win_case / "system" / "blockMeshDict").is_file():
                stages.append(StageInfo("blockMesh", "blockMesh"))
        if run_calc_lai_hook:
            stages.append(StageInfo("calcLAI", "calcLAI"))
        if run_ray_tracing_hook:
            stages.append(StageInfo("solarRayTracingGen", "solarRayTracingGen"))
        if n_processors > 1:
            stages.append(StageInfo("decomposePar", "decomposePar"))
        stages.append(StageInfo("solver", "urbanMicroclimate", is_solver=True))
        if n_processors > 1:
            stages.append(StageInfo("reconstructPar", "reconstructPar"))
        if cfg.stage_to_linux:
            stages.append(StageInfo("sync", "WSL2 Sync"))
        monitor.configure_stages(stages)

    cmd_kw = monitor_command_kwargs(monitor, stream_callback)
    stage_kw = monitor_stage_kwargs(monitor, cfg)

    res: CommandResult | None = None
    with staged_case(win_case, config=cfg, sync_back=True, cleanup=cleanup_staged, **stage_kw) as run_dir:
        did_mesh = False
        if resolved_backend == "snappyHexMesh":
            if (win_case / "system" / "blockMeshDict").is_file():
                if monitor is not None:
                    monitor.mark_stage_start("blockMesh")
                try:
                    run_command(
                        ["blockMesh"],
                        cwd=run_dir,
                        config=cfg,
                        log_file=win_case / "log.blockMesh",
                        timeout=timeout,
                        check=True,
                        **cmd_kw,
                    )
                    if monitor is not None:
                        monitor.mark_stage_done("blockMesh")
                except Exception:
                    if monitor is not None:
                        monitor.mark_stage_failed("blockMesh")
                    raise
                did_mesh = True
            if (win_case / "system" / "surfaceFeaturesDict").is_file():
                if monitor is not None:
                    monitor.mark_stage_start("surfaceFeatures")
                try:
                    run_command(
                        ["surfaceFeatures"],
                        cwd=run_dir,
                        config=cfg,
                        log_file=win_case / "log.surfaceFeatures",
                        timeout=timeout,
                        check=True,
                        **cmd_kw,
                    )
                    if monitor is not None:
                        monitor.mark_stage_done("surfaceFeatures")
                except Exception:
                    if monitor is not None:
                        monitor.mark_stage_failed("surfaceFeatures")
                    raise
            if monitor is not None:
                monitor.mark_stage_start("snappyHexMesh")
            try:
                run_command(
                    ["snappyHexMesh", "-overwrite"],
                    cwd=run_dir,
                    config=cfg,
                    log_file=win_case / "log.snappyHexMesh",
                    timeout=timeout,
                    check=True,
                    **cmd_kw,
                )
                if monitor is not None:
                    monitor.mark_stage_done("snappyHexMesh")
            except Exception:
                if monitor is not None:
                    monitor.mark_stage_failed("snappyHexMesh")
                raise
            did_mesh = True
        elif resolved_backend == "blockMesh":
            if (win_case / "system" / "blockMeshDict").is_file():
                if monitor is not None:
                    monitor.mark_stage_start("blockMesh")
                try:
                    run_command(
                        ["blockMesh"],
                        cwd=run_dir,
                        config=cfg,
                        log_file=win_case / "log.blockMesh",
                        timeout=timeout,
                        check=True,
                        **cmd_kw,
                    )
                    if monitor is not None:
                        monitor.mark_stage_done("blockMesh")
                except Exception:
                    if monitor is not None:
                        monitor.mark_stage_failed("blockMesh")
                    raise
                did_mesh = True

        if did_mesh and monitor is not None and monitor.should_stop_after("meshing"):
            res = CommandResult(
                command="meshing",
                returncode=0,
                stdout="",
                stderr="",
                duration_seconds=monitor.elapsed_seconds,
                stage_stopped=True,
                stopped_after_stage="meshing",
            )

        if res is None and run_calc_lai_hook:
            if monitor is not None:
                monitor.mark_stage_start("calcLAI")
            try:
                lai_res = run_command(
                    ["calcLAI", "-writeFields"],
                    cwd=run_dir,
                    config=cfg,
                    log_file=win_case / "log.calcLAI",
                    timeout=timeout,
                    check=True,
                    **cmd_kw,
                )
                if monitor is not None:
                    monitor.mark_stage_done("calcLAI")
            except Exception:
                if monitor is not None:
                    monitor.mark_stage_failed("calcLAI")
                raise
            if monitor is not None and monitor.should_stop_after("calcLAI"):
                res = CommandResult(
                    command="calcLAI -writeFields",
                    returncode=0,
                    stdout=lai_res.stdout,
                    stderr=lai_res.stderr,
                    duration_seconds=monitor.elapsed_seconds,
                    stage_stopped=True,
                    stopped_after_stage="calcLAI",
                )

        if res is None and run_ray_tracing_hook:
            if monitor is not None:
                monitor.mark_stage_start("solarRayTracingGen")
            try:
                rt_res = run_command(
                    ["solarRayTracingGen"],
                    cwd=run_dir,
                    config=cfg,
                    log_file=win_case / "log.solarRayTracingGen",
                    timeout=timeout,
                    check=True,
                    **cmd_kw,
                )
                if monitor is not None:
                    monitor.mark_stage_done("solarRayTracingGen")
            except Exception:
                if monitor is not None:
                    monitor.mark_stage_failed("solarRayTracingGen")
                raise
            if monitor is not None and monitor.should_stop_after("solarRayTracingGen"):
                res = CommandResult(
                    command="solarRayTracingGen",
                    returncode=0,
                    stdout=rt_res.stdout,
                    stderr=rt_res.stderr,
                    duration_seconds=monitor.elapsed_seconds,
                    stage_stopped=True,
                    stopped_after_stage="solarRayTracingGen",
                )

        if res is None:
            if n_processors > 1:
                if monitor is not None:
                    monitor.mark_stage_start("decomposePar")
                try:
                    run_command(
                        ["decomposePar", "-force"],
                        cwd=run_dir,
                        config=cfg,
                        log_file=win_case / "log.decomposePar",
                        timeout=timeout,
                        check=True,
                        **cmd_kw,
                    )
                    if monitor is not None:
                        monitor.mark_stage_done("decomposePar")
                except Exception:
                    if monitor is not None:
                        monitor.mark_stage_failed("decomposePar")
                    raise
                if monitor is not None and monitor.should_stop_after("decomposePar"):
                    res = CommandResult(
                        command="decomposePar -force",
                        returncode=0,
                        stdout="",
                        stderr="",
                        duration_seconds=monitor.elapsed_seconds,
                        stage_stopped=True,
                        stopped_after_stage="decomposePar",
                    )
                solver_cmd: list[str] = [
                    "mpirun",
                    "-np",
                    str(n_processors),
                    "foamRun",
                    "-solver",
                    "urbanMicroclimate",
                    "-parallel",
                ]
            else:
                solver_cmd = ["foamRun", "-solver", "urbanMicroclimate"]

        if res is None:
            if monitor is not None:
                monitor.mark_stage_start("solver", is_solver=True)
            try:
                res = run_command(
                    solver_cmd,
                    cwd=run_dir,
                    config=cfg,
                    log_file=win_case / "log.urbanMicroclimate",
                    timeout=timeout,
                    check=check,
                    **cmd_kw,
                )
                if monitor is not None:
                    monitor.finalize_solver_result(res)
                    if res.ok:
                        monitor.mark_stage_done("solver")
                    else:
                        monitor.mark_stage_failed("solver")
            except Exception:
                if monitor is not None:
                    monitor.mark_stage_failed("solver")
                raise

            if n_processors > 1 and res.ok:
                if monitor is not None:
                    monitor.mark_stage_start("reconstructPar")
                try:
                    run_command(
                        ["reconstructPar", "-latestTime"],
                        cwd=run_dir,
                        config=cfg,
                        log_file=win_case / "log.reconstructPar",
                        timeout=timeout,
                        check=True,
                        **cmd_kw,
                    )
                    if monitor is not None:
                        monitor.mark_stage_done("reconstructPar")
                except Exception:
                    if monitor is not None:
                        monitor.mark_stage_failed("reconstructPar")
                    raise

    assert res is not None
    residuals = parse_residuals(res.stdout) if not res.stage_stopped else {}
    return res, residuals


def run_calc_lai(
    case_dir: Union[str, Path],
    *,
    write_fields: bool = True,
    region: str | None = None,
    config: WSLConfig | None = None,
    cleanup_staged: bool = True,
    timeout: float | None = None,
    check: bool = True,
) -> CommandResult:
    """Run the compiled UMCF ``calcLAI`` pre-processing utility in WSL2."""
    cfg = config or WSLConfig()
    win_case = Path(case_dir).resolve()
    cmd = ["calcLAI"]
    if write_fields:
        cmd.append("-writeFields")
    if region:
        cmd.extend(["-region", region])
    with staged_case(win_case, config=cfg, sync_back=True, cleanup=cleanup_staged) as run_dir:
        return run_command(
            cmd,
            cwd=run_dir,
            config=cfg,
            log_file=win_case / "log.calcLAI",
            timeout=timeout,
            check=check,
        )


def run_solar_ray_tracing(
    case_dir: Union[str, Path],
    *,
    region: str | None = None,
    config: WSLConfig | None = None,
    cleanup_staged: bool = True,
    timeout: float | None = None,
    check: bool = True,
) -> CommandResult:
    """Run the compiled UMCF ``solarRayTracingGen`` ray-tracing generator in WSL2."""
    cfg = config or WSLConfig()
    win_case = Path(case_dir).resolve()
    cmd = ["solarRayTracingGen"]
    if region:
        cmd.extend(["-region", region])
    with staged_case(win_case, config=cfg, sync_back=True, cleanup=cleanup_staged) as run_dir:
        return run_command(
            cmd,
            cwd=run_dir,
            config=cfg,
            log_file=win_case / "log.solarRayTracingGen",
            timeout=timeout,
            check=check,
        )
