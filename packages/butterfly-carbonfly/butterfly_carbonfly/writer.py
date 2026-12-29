"""OpenFOAM Foundation v13 Indoor Carbonfly case writer, runner, and post-processor.

Primary mode ``multicomponent`` targets ``foamRun -solver multicomponentFluid`` with
binary ``(air CO2)`` ``heRhoThermo`` / ``multicomponentMixture`` / Sutherland transport,
buoyancy, optional P1 radiation, native OF13 ``outletMappedUniformInlet`` recirculation,
native OF13 ``flowRateInletVelocity`` sinusoidal respiration, ``externalTemperature``
convective walls, and ``pressureInletOutletVelocity`` + ``prghTotalPressure`` dynamic
windows.

Secondary mode ``passive_scalar`` delegates cleanly to
``butterfly_openfoam.writer.write_openfoam_case`` with ``co2_transport=True``.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence, Union

from butterfly_openfoam.dialect import OpenFOAMDialect, get_dialect
from butterfly_openfoam.foamfile import (
    DIM_DIMENSIONLESS,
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
    FoamInclude,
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
    unit_scale_to_meters,
    write_meshing_files,
)
from butterfly_openfoam.monitor import (
    ExecutionMonitor,
    StageInfo,
    monitor_command_kwargs,
    monitor_stage_kwargs,
)
from butterfly_openfoam.postprocess import run_post_process, run_probe_cloud
from butterfly_openfoam.wsl import (
    CommandResult,
    EnvironmentInfo,
    WSLConfig,
    detect_environment,
    parse_residuals,
    run_command,
    staged_case,
)

from .comfort import evaluate_spatial_gagge
from .iaq import (
    convert_co2_values_to_ppm,
    evaluate_probe_result_iaq,
    normalize_co2_unit,
)
from .physiology import (
    MOLAR_MASS_AIR,
    MOLAR_MASS_CO2,
    co2_mass_fraction_to_ppm,
    co2_ppm_to_mass_fraction,
    co2_ppm_to_volume_fraction,
)
from .properties import ModelCarbonflyProperties, SurfaceCarbonflyProperties


DIM_RADIATION_G = FoamDimension(1, 0, -3, 0, 0, 0, 0)
_C_MU = 0.09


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


def _get_model_cf(model: Any) -> ModelCarbonflyProperties:
    props = getattr(model, "properties", None)
    if props is not None and hasattr(props, "carbonfly"):
        cf = props.carbonfly
        if isinstance(cf, ModelCarbonflyProperties):
            return cf
    return ModelCarbonflyProperties(model)


def _get_surface_cf(surf: Any) -> SurfaceCarbonflyProperties:
    props = getattr(surf, "properties", None)
    if props is not None and hasattr(props, "carbonfly"):
        cf = props.carbonfly
        if isinstance(cf, SurfaceCarbonflyProperties):
            return cf
    return SurfaceCarbonflyProperties(surf)


def _co2_ppm_to_field_value(ppm: float, cf: ModelCarbonflyProperties) -> float:
    if cf.mass_fraction_conversion:
        return co2_ppm_to_mass_fraction(ppm)
    return co2_ppm_to_volume_fraction(ppm)


def _infer_patch_role(surf: Any, cf_surf: SurfaceCarbonflyProperties) -> str:
    """Resolve effective Carbonfly role from surface properties and Butterfly BC."""
    explicit = cf_surf.role
    bc = getattr(surf, "boundary_condition", None)
    btype = type(bc).__name__ if bc is not None else ""

    if explicit != "wall":
        return explicit
    if btype in ("VelocityInletBC", "ABLInletBC"):
        return "inlet"
    if btype == "PressureOutletBC":
        return "outlet"
    if btype == "OpeningBC":
        return "dynamic_window"
    if btype == "HumanRespirationBC":
        return "mouth"
    if btype == "RecirculationBC":
        bc_role = str(getattr(bc, "role", "supply"))
        delta_t = float(getattr(bc, "delta_temp_k", -6.0))
        if abs(delta_t) < 1e-9 and getattr(cf_surf, "supply_temperature_k", None) is None:
            return "fan_return" if bc_role == "return" else "fan_supply"
        return "recirc_return" if bc_role == "return" else "recirc_supply"
    if btype == "SymmetryBC":
        return "symmetry"
    if btype == "EmptyBC":
        return "empty"
    return "wall"


def _compute_inlet_turbulence(
    u_mag: float, intensity: float = 0.05, mixing_length: float = 0.05
) -> tuple[float, float, float]:
    u_eff = max(u_mag, 0.1)
    i_eff = max(intensity, 1e-3)
    l_eff = max(mixing_length, 1e-3)
    k = 1.5 * (u_eff * i_eff) ** 2
    eps = (_C_MU ** 0.75) * (k ** 1.5) / l_eff
    omega = math.sqrt(k) / ((_C_MU ** 0.25) * l_eff)
    return k, eps, omega


def _any_surface_on_box_bounds(
    model: Any,
    pmin: tuple[float, float, float],
    pmax: tuple[float, float, float],
    tol: float = 1e-3,
) -> bool:
    """Return True if at least one model surface lies coplanar with a box outer face."""
    scale = unit_scale_to_meters(getattr(model, "units", "Meters"))
    span = max(pmax[0] - pmin[0], pmax[1] - pmin[1], pmax[2] - pmin[2], 1.0)
    eff_tol = max(float(tol), 1e-4 * span)
    side_checks = (
        (0, pmin[0]),
        (0, pmax[0]),
        (1, pmin[1]),
        (1, pmax[1]),
        (2, pmin[2]),
        (2, pmax[2]),
    )
    for surf in getattr(model, "surfaces", []):
        g = getattr(surf, "geometry", None)
        if g is None:
            continue
        if hasattr(g, "min") and hasattr(g, "max"):
            smin = (float(g.min.x) * scale, float(g.min.y) * scale, float(g.min.z) * scale)
            smax = (float(g.max.x) * scale, float(g.max.y) * scale, float(g.max.z) * scale)
        elif hasattr(g, "vertices") and g.vertices:
            pts = [
                (float(v.x) * scale, float(v.y) * scale, float(v.z) * scale)
                for v in g.vertices
            ]
            smin = (min(p[0] for p in pts), min(p[1] for p in pts), min(p[2] for p in pts))
            smax = (max(p[0] for p in pts), max(p[1] for p in pts), max(p[2] for p in pts))
        else:
            continue
        for axis, bound in side_checks:
            if abs(smin[axis] - bound) <= eff_tol and abs(smax[axis] - bound) <= eff_tol:
                return True
    return False


def _collect_patch_entries(model: Any) -> dict[str, dict[str, Any]]:
    """Collect active patch metadata for all model surfaces (plus unmatched blockMesh patches)."""
    entries: dict[str, dict[str, Any]] = {}
    for surf in getattr(model, "surfaces", []):
        cf_surf = _get_surface_cf(surf)
        role = _infer_patch_role(surf, cf_surf)
        entries[str(surf.identifier)] = {
            "surface": surf,
            "bc": getattr(surf, "boundary_condition", None),
            "cf": cf_surf,
            "role": role,
        }

    try:
        ms = getattr(model, "mesh_settings", None)
        backend = str(getattr(ms, "backend", "blockMesh")) if ms is not None else "blockMesh"
        pmin, pmax = _model_bounds_m(model)
        matched = _match_box_patches(
            model, pmin, pmax, allow_box_fallback=(backend == "blockMesh")
        )
        if (
            str(getattr(model, "study_type", "") or "").lower() == "indoor"
            and backend == "snappyHexMesh"
            and not _any_surface_on_box_bounds(model, pmin, pmax)
            and "boundingBox" not in entries
        ):
            entries["boundingBox"] = {
                "surface": None,
                "bc": None,
                "cf": SurfaceCarbonflyProperties(None, role="wall"),
                "role": "wall",
                "patch_type": "wall",
            }
        for _side, (pname, _ptype) in matched.items():
            if pname not in entries:
                if _ptype in ("symmetry", "symmetryPlane"):
                    fallback_role = "symmetry"
                elif _ptype == "empty":
                    fallback_role = "empty"
                else:
                    fallback_role = "wall"
                entries[pname] = {
                    "surface": None,
                    "bc": None,
                    "cf": SurfaceCarbonflyProperties(None, role="wall"),
                    "role": fallback_role,
                    "patch_type": _ptype,
                }
    except Exception:
        pass
    return entries


def _turbulence_spec(cf: ModelCarbonflyProperties) -> tuple[str, str]:
    """Return ``(regime, model_name)`` from Carbonfly model properties."""
    tm = cf.turbulence_model
    if tm == "laminar":
        return "laminar", "laminar"
    return "RAS", tm


def _num(val: float) -> int | float:
    fval = float(val)
    return int(fval) if fval.is_integer() else fval


# ---------------------------------------------------------------------------
# System dictionary builders
# ---------------------------------------------------------------------------


def build_carbonfly_control_dict(
    model: Any,
    cf: ModelCarbonflyProperties,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``system/controlDict`` for OpenFOAM v13 ``foamRun -solver multicomponentFluid``."""
    del model
    dl = get_dialect(dialect)
    steady = cf.simulation_mode == "steady"

    functions: dict[str, Any] = {
        "__raw_residuals": FoamRaw("#includeFunc residuals"),
    }
    if not steady:
        functions["CoNum"] = {
            "type": "CourantNo",
            "libs": FoamList([FoamQuoted("libfieldFunctionObjects.so")]),
            "writeControl": "runTime",
            "writeInterval": _num(cf.write_interval),
        }

    data: dict[str, Any] = {
        "solver": "multicomponentFluid",
        "startFrom": "startTime",
        "startTime": 0,
        "stopAt": "endTime",
        "endTime": _num(cf.end_time),
        "deltaT": _num(cf.delta_t),
        "writeControl": "timeStep" if steady else "runTime",
        "writeInterval": _num(cf.write_interval),
        "purgeWrite": 0,
        "writeFormat": "ascii",
        "writePrecision": 8,
        "writeCompression": "off",
        "timeFormat": "general",
        "timePrecision": 6,
        "runTimeModifiable": True,
    }
    if not steady:
        data["adjustTimeStep"] = "yes"
        data["maxCo"] = _num(cf.max_co)
        data["maxDeltaT"] = _num(cf.max_delta_t)
    data["functions"] = functions
    return dl.make_file("controlDict", data, location="system")


def build_carbonfly_residuals_dict(
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``system/residuals`` using OF13 ``#includeEtc`` template."""
    dl = get_dialect(dialect)
    data: dict[str, Any] = {
        "fields": FoamList(["p_rgh", "U", "h", "CO2", "k", "epsilon"]),
        "__inc_res": FoamInclude("caseDicts/functions/numerical/residuals.cfg", etc=True),
    }
    return dl.make_file("residuals", data, location="system")


def build_carbonfly_fv_schemes(
    cf: ModelCarbonflyProperties,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``system/fvSchemes`` with ``div(phi,Yi_h)`` multivariateSelection for ``air``/``CO2``/``h``."""
    dl = get_dialect(dialect)
    steady = cf.simulation_mode == "steady"
    lim = 1 if steady else 0.5
    bounded = "bounded " if steady else ""

    data: dict[str, Any] = {
        "ddtSchemes": {"default": "steadyState" if steady else "Euler"},
        "gradSchemes": {
            "default": "Gauss linear",
            "grad(U)": "cellLimited Gauss linear 0.5",
        },
        "divSchemes": {
            "default": "none",
            "div(phi,U)": f"{bounded}Gauss limitedLinearV {lim}",
            "div(phi,h)": f"{bounded}Gauss limitedLinear {lim}",
            "div(phi,K)": f"{bounded}Gauss linear",
            "div(phi,k)": f"{bounded}Gauss upwind",
            "div(phi,epsilon)": f"{bounded}Gauss upwind",
            "div(phi,omega)": f"{bounded}Gauss upwind",
            "div(phi,Yi_h)": FoamRaw(
                "Gauss multivariateSelection\n    {\n"
                f"        air             limitedLinear01 {lim};\n"
                f"        CO2             limitedLinear01 {lim};\n"
                f"        h               limitedLinear {lim};\n"
                "    }"
            ),
            "div(((rho*nuEff)*dev2(T(grad(U)))))": "Gauss linear",
        },
        "laplacianSchemes": {"default": "Gauss linear limited 0.333"},
        "interpolationSchemes": {"default": "linear"},
        "snGradSchemes": {"default": "limited 0.333"},
        "wallDist": {"method": "meshWave"},
    }
    return dl.make_file("fvSchemes", data, location="system")


def build_carbonfly_fv_solution(
    cf: ModelCarbonflyProperties,
    *,
    has_fixed_pressure: bool = True,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``system/fvSolution`` with PIMPLE + PCG/DIC for ``p_rgh`` (safe on coarse meshes)."""
    dl = get_dialect(dialect)
    steady = cf.simulation_mode == "steady"

    solvers: dict[str, Any] = {
        "rho.*": {
            "solver": "PBiCGStab",
            "preconditioner": "DILU",
            "tolerance": 1e-6,
            "relTol": 0.01,
        },
        "p_rgh": {
            "solver": "PCG",
            "preconditioner": "DIC",
            "tolerance": 1e-6,
            "relTol": 0.01,
        },
        "(U|h|CO2|air|Yi|k|epsilon|omega)": {
            "solver": "PBiCGStab",
            "preconditioner": "DILU",
            "tolerance": 1e-6,
            "relTol": 0.01,
        },
        "G.*": {
            "solver": "PCG",
            "preconditioner": "DIC",
            "tolerance": 1e-6,
            "relTol": 0.1,
        },
    }
    if not steady:
        solvers["p_rghFinal"] = {
            "solver": "PCG",
            "preconditioner": "DIC",
            "tolerance": 1e-6,
            "relTol": 0,
        }
        solvers["(U|h|CO2|air|Yi|k|epsilon|omega)Final"] = {
            "solver": "PBiCGStab",
            "preconditioner": "DILU",
            "tolerance": 1e-6,
            "relTol": 0,
        }

    pimple: dict[str, Any] = {
        "nNonOrthogonalCorrectors": 0 if steady else 1,
        "momentumPredictor": True,
        "residualControl": {
            "p_rgh": 1e-4,
            "U": 1e-4,
            "h": 1e-4,
            "CO2": 1e-4,
            "(k|epsilon|omega)": 1e-4,
        },
    }
    if not steady:
        pimple["nOuterCorrectors"] = 2
        pimple["nCorrectors"] = 2
    if not has_fixed_pressure:
        pimple["pRefCell"] = 0
        pimple["pRefValue"] = 0

    relax_fields = {"rho": 0.2 if steady else 1.0, "p_rgh": 0.2 if steady else 0.7}
    relax_eqs = {
        "U": 0.3 if steady else 0.7,
        "h": 0.3 if steady else 0.7,
        "CO2": 0.3 if steady else 0.7,
        "air": 0.3 if steady else 0.7,
        "(k|epsilon|omega)": 0.3 if steady else 0.7,
        "G": 0.3 if steady else 0.7,
    }
    if not steady:
        relax_eqs["(U|h|CO2|air|k|epsilon|omega)Final"] = 1.0

    data: dict[str, Any] = {
        "solvers": solvers,
        "PIMPLE": pimple,
        "relaxationFactors": {
            "fields": relax_fields,
            "equations": relax_eqs,
        },
    }
    return dl.make_file("fvSolution", data, location="system")


# ---------------------------------------------------------------------------
# Constant dictionary builders
# ---------------------------------------------------------------------------


def build_carbonfly_physical_properties(
    cf: ModelCarbonflyProperties,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``constant/physicalProperties`` for OpenFOAM v13 ``multicomponentMixture``."""
    dl = get_dialect(dialect)
    data: dict[str, Any] = {
        "thermoType": {
            "type": "heRhoThermo",
            "mixture": "multicomponentMixture",
            "transport": "sutherland",
            "thermo": "hConst",
            "equationOfState": "perfectGas",
            "specie": "specie",
            "energy": "sensibleEnthalpy",
        },
        "species": FoamList(["air", "CO2"]),
        "defaultSpecie": "air",
        "pRef": _num(cf.reference_pressure_pa),
        "air": {
            "specie": {"molWeight": MOLAR_MASS_AIR},
            "thermodynamics": {"Cp": 1005, "hf": 0},
            "transport": {"As": 1.4584e-6, "Ts": 110.33},
        },
        "CO2": {
            "specie": {"molWeight": MOLAR_MASS_CO2},
            "thermodynamics": {"Cp": 844, "hf": 0},
            "transport": {"As": 1.646e-6, "Ts": 244.36},
        },
    }
    return dl.make_file("physicalProperties", data, location="constant")


def build_carbonfly_pref_file(
    cf: ModelCarbonflyProperties,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``constant/pRef`` scalar reference pressure file."""
    dl = get_dialect(dialect)
    return dl.make_file(
        "pRef",
        {
            "dimensions": DIM_PRESSURE,
            "value": _num(cf.reference_pressure_pa),
        },
        foam_class="uniformDimensionedScalarField",
        location="constant",
    )


def build_carbonfly_momentum_transport(
    cf: ModelCarbonflyProperties,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``constant/momentumTransport``."""
    dl = get_dialect(dialect)
    regime, model_name = _turbulence_spec(cf)
    _, ff = dl.build_turbulence_dict(
        regime=regime,
        model=model_name,
        turbulence=True,
        print_coeffs=False,
    )
    return ff


def build_carbonfly_thermophysical_transport(
    cf: ModelCarbonflyProperties,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``constant/thermophysicalTransport`` with ``nonUnityLewisEddyDiffusivity``."""
    dl = get_dialect(dialect)
    regime, _ = _turbulence_spec(cf)
    if regime == "laminar":
        data: dict[str, Any] = {
            "laminar": {
                "model": "unityLewisFourier",
            }
        }
    else:
        data = {
            "RAS": {
                "model": "nonUnityLewisEddyDiffusivity",
                "Prt": cf.prandtl_number_t,
                "Sct": cf.schmidt_number_t,
            }
        }
    return dl.make_file("thermophysicalTransport", data, location="constant")


def build_carbonfly_radiation_properties(
    cf: ModelCarbonflyProperties,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``constant/radiationProperties`` for P1 radiation."""
    dl = get_dialect(dialect)
    rad = cf.radiation
    data: dict[str, Any] = {
        "radiation": "on" if (rad.enabled and rad.model != "none") else "off",
        "radiationModel": rad.model if rad.enabled else "none",
        "solverFreq": rad.solver_freq,
        "absorptionEmissionModel": "constant",
        "constantCoeffs": {
            "absorptivity": rad.absorptivity,
            "emissivity": rad.emissivity,
            "E": 0,
        },
        "scatterModel": "none",
        "sootModel": "none",
    }
    return dl.make_file("radiationProperties", data, location="constant")


def build_carbonfly_fv_models(
    cf: ModelCarbonflyProperties,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build ``constant/fvModels`` enabling radiation coupling when active."""
    dl = get_dialect(dialect)
    data: dict[str, Any] = {}
    if cf.radiation.enabled and cf.radiation.model != "none":
        data["radiation"] = {
            "type": "radiation",
            "libs": FoamList([FoamQuoted("libradiationModels.so")]),
        }
    return dl.make_file("fvModels", data, location="constant")


# ---------------------------------------------------------------------------
# OF13-safe codedFixedValue snippets (ALWAYS using findIndex, never findPatchID!)
# ---------------------------------------------------------------------------


def _coded_sinusoidal_respiration_u(
    freq_bpm: float,
    minute_vent_l_min: float,
    name: str,
) -> dict[str, Any]:
    ve_m3_s = (minute_vent_l_min / 1000.0) / 60.0
    freq_hz = freq_bpm / 60.0
    code = (
        "#{\n"
        "        const fvPatch& p = patch();\n"
        "        const vectorField n = -p.nf();\n"
        "        const scalar A = max(gSum(mag(p.Sf())), SMALL);\n"
        f"        const scalar f = {freq_hz:.12g};\n"
        f"        const scalar VE = {ve_m3_s:.12g};\n"
        "        const scalar U0 = constant::mathematical::pi * VE / A;\n"
        "        const scalar t = this->db().time().value();\n"
        "        const scalar Un = U0 * Foam::sin(2.0 * constant::mathematical::pi * f * t);\n"
        "        operator==(n * Un);\n"
        "    #};"
    )
    return {
        "type": "codedFixedValue",
        "value": FoamUniform((0, 0, 0)),
        "name": name,
        "__raw_code": FoamRaw(f"code\n    {code}"),
    }


def _coded_patch_mapped_scalar(
    field_name: str,
    source_patch: str,
    *,
    scale: float = 1.0,
    offset: float = 0.0,
    name: str = "cfPatchAvg",
) -> dict[str, Any]:
    code = (
        "#{\n"
        f'        const label srcPid = this->patch().boundaryMesh().findIndex("{source_patch}");\n'
        "        if (srcPid < 0)\n"
        "        {\n"
        "            FatalErrorInFunction\n"
        f'                << "Cannot find source patch {source_patch}" << nl\n'
        "                << abort(FatalError);\n"
        "        }\n"
        f'        const volScalarField& fld = this->db().lookupObject<volScalarField>("{field_name}");\n'
        "        const fvPatchScalarField& srcPf = fld.boundaryField()[srcPid];\n"
        "        const fvPatch& srcPatch = fld.mesh().boundary()[srcPid];\n"
        "        const scalarField A(mag(srcPatch.Sf()));\n"
        "        const scalar den = gSum(A);\n"
        "        const scalar avgVal = (den > SMALL) ? (gSum(srcPf * A) / den) : 0.0;\n"
        f"        operator==({scale:.12g} * avgVal + ({offset:.12g}));\n"
        "    #};"
    )
    return {
        "type": "codedFixedValue",
        "value": "$internalField",
        "name": name,
        "__raw_code": FoamRaw(f"code\n    {code}"),
    }


# ---------------------------------------------------------------------------
# 0/ field builders per Carbonfly surface role
# ---------------------------------------------------------------------------


def _resolve_mouth_params(
    entry: Mapping[str, Any], cf: ModelCarbonflyProperties
) -> dict[str, Any]:
    bc = entry["bc"]
    cf_s: SurfaceCarbonflyProperties = entry["cf"]
    btype = type(bc).__name__ if bc is not None else ""

    co2_ppm = float(getattr(bc, "co2_ppm", 38000.0)) if btype == "HumanRespirationBC" else 38000.0
    exhale_t = float(getattr(bc, "exhale_temp_k", 309.15)) if btype == "HumanRespirationBC" else 309.15
    ve_l_min = (
        cf_s.minute_ventilation_l_min
        if cf_s.minute_ventilation_l_min is not None
        else (float(getattr(bc, "breathing_rate_l_min", 7.2)) if btype == "HumanRespirationBC" else 7.2)
    )
    freq_bpm = (
        cf_s.breathing_freq_bpm
        if cf_s.breathing_freq_bpm is not None
        else (
            float(getattr(bc, "breathing_frequency_hz", 0.25)) * 60.0
            if btype == "HumanRespirationBC"
            else 15.0
        )
    )
    transient_sin = (
        bool(getattr(bc, "transient_sinusoidal", False))
        if btype == "HumanRespirationBC"
        else (cf.simulation_mode == "transient" and cf_s.breathing_freq_bpm is not None)
    )
    if cf.simulation_mode == "transient" and cf_s.breathing_freq_bpm is not None:
        transient_sin = True

    if btype == "HumanRespirationBC":
        speed = float(bc.mean_jet_speed_m_s)
        dvec = _vec_tuple(bc.direction, (1.0, 0.0, 0.0))
        u_vec = (dvec[0] * speed, dvec[1] * speed, dvec[2] * speed)
    elif btype == "VelocityInletBC":
        u_vec = _vec_tuple(bc.velocity, (0.25, 0.0, 0.0))
    else:
        u_vec = (0.25, 0.0, 0.0)

    return {
        "co2_val": _co2_ppm_to_field_value(co2_ppm, cf),
        "exhale_t": exhale_t,
        "ve_l_min": ve_l_min,
        "freq_bpm": freq_bpm,
        "transient_sin": transient_sin,
        "u_vec": u_vec,
    }


def _resolve_recirc_params(
    entry: Mapping[str, Any], cf: ModelCarbonflyProperties
) -> dict[str, Any]:
    bc = entry["bc"]
    cf_s: SurfaceCarbonflyProperties = entry["cf"]
    btype = type(bc).__name__ if bc is not None else ""

    pair_patch = cf_s.pair_return_patch
    if not pair_patch and btype == "RecirculationBC":
        pair_patch = str(bc.pair_patch)

    filt_eff = float(getattr(bc, "filtration_efficiency", 0.0)) if btype == "RecirculationBC" else 0.0
    delta_t = float(getattr(bc, "delta_temp_k", 0.0)) if btype == "RecirculationBC" else 0.0
    supply_t = cf_s.supply_temperature_k
    turb_i = float(getattr(bc, "turbulence_intensity", 0.08)) if btype == "RecirculationBC" else 0.08

    if btype == "RecirculationBC":
        speed = float(bc.jet_speed_m_s)
        dvec = _vec_tuple(bc.direction, (0.0, 0.0, -1.0))
        u_vec = (dvec[0] * speed, dvec[1] * speed, dvec[2] * speed)
    elif btype == "VelocityInletBC":
        u_vec = _vec_tuple(bc.velocity, (1.0, 0.0, 0.0))
        if supply_t is None:
            supply_t = float(bc.temperature_k)
    else:
        u_vec = (1.0, 0.0, 0.0)

    return {
        "pair_patch": pair_patch,
        "filtration_efficiency": filt_eff,
        "delta_t": delta_t,
        "supply_t": supply_t,
        "u_vec": u_vec,
        "turb_i": turb_i,
        "use_native": cf.use_native_mapped_bcs and filt_eff == 0.0,
    }


def _patch_bc_for_field(
    field_name: str,
    patch_name: str,
    entry: Mapping[str, Any],
    cf: ModelCarbonflyProperties,
    y_co2_amb: float,
    *,
    has_pressure_anchor_outlet: bool = False,
) -> dict[str, Any]:
    role: str = entry["role"]
    bc = entry["bc"]
    cf_s: SurfaceCarbonflyProperties = entry["cf"]
    btype = type(bc).__name__ if bc is not None else ""

    # Symmetry / Empty
    if role == "symmetry":
        if btype == "SymmetryBC":
            planar = bool(getattr(bc, "planar", True))
            return {"type": "symmetryPlane" if planar else "symmetry"}
        if entry.get("patch_type") == "symmetryPlane":
            return {"type": "symmetryPlane"}
        return {"type": "symmetry"}
    if role == "empty":
        return {"type": "empty"}

    # 1. Wall & Body
    if role in ("wall", "body"):
        if field_name == "U":
            no_slip = bool(getattr(bc, "no_slip", True)) if btype == "WallBC" else True
            return {"type": "noSlip" if no_slip else "slip"}
        if field_name == "T":
            conv_h = cf_s.convective_h
            amb_t = cf_s.ambient_temperature_k
            if conv_h is None and btype == "CoupledThermalBC":
                conv_h = getattr(bc, "heat_transfer_coefficient", None)
                amb_t = getattr(bc, "ambient_temperature_k", None)
            if conv_h is not None:
                ta_val = amb_t if amb_t is not None else cf.ambient_temperature_k
                return {
                    "type": "externalTemperature",
                    "Ta": FoamRaw(f"constant {_num(ta_val)}"),
                    "h": FoamUniform(conv_h),
                    "value": FoamUniform(cf.ambient_temperature_k),
                }
            wall_t = getattr(bc, "temperature_k", None) if btype == "WallBC" else None
            if wall_t is not None:
                return {"type": "fixedValue", "value": FoamUniform(wall_t)}
            if role == "body":
                return {"type": "fixedValue", "value": FoamUniform(307.15)}
            return {"type": "zeroGradient"}
        if field_name in ("CO2", "air"):
            return {"type": "zeroGradient"}
        if field_name == "p":
            return {"type": "calculated", "value": "$internalField"}
        if field_name == "p_rgh":
            return {"type": "fixedFluxPressure", "value": "$internalField"}
        if field_name == "alphat":
            return {
                "type": "compressible::alphatWallFunction",
                "Prt": cf.prandtl_number_t,
                "value": "$internalField",
            }
        if field_name == "nut":
            return {"type": "nutkWallFunction", "value": "$internalField"}
        if field_name == "k":
            return {"type": "kqRWallFunction", "value": "$internalField"}
        if field_name == "epsilon":
            return {"type": "epsilonWallFunction", "value": "$internalField"}
        if field_name == "omega":
            return {"type": "omegaWallFunction", "value": "$internalField"}
        if field_name == "G":
            return {
                "type": "MarshakRadiation",
                "emissivityMode": "lookup",
                "emissivity": FoamUniform(cf_s.emissivity),
                "value": "$internalField",
            }

    # 2. Inlet
    if role == "inlet":
        u_vec = _vec_tuple(getattr(bc, "velocity", (0.5, 0.0, 0.0))) if bc else (0.5, 0.0, 0.0)
        t_in = (
            cf_s.supply_temperature_k
            if cf_s.supply_temperature_k is not None
            else float(getattr(bc, "temperature_k", cf.ambient_temperature_k))
        )
        co2_ppm_in = getattr(bc, "co2_ppm", None) if bc else None
        y_co2_in = (
            _co2_ppm_to_field_value(float(co2_ppm_in), cf)
            if co2_ppm_in is not None
            else y_co2_amb
        )
        if field_name == "U":
            return {"type": "fixedValue", "value": FoamUniform(u_vec)}
        if field_name == "T":
            return {"type": "fixedValue", "value": FoamUniform(t_in)}
        if field_name == "CO2":
            return {"type": "fixedValue", "value": FoamUniform(y_co2_in)}
        if field_name == "air":
            return {"type": "fixedValue", "value": FoamUniform(max(0.0, 1.0 - y_co2_in))}
        if field_name == "p":
            return {"type": "calculated", "value": "$internalField"}
        if field_name == "p_rgh":
            return {"type": "fixedFluxPressure", "value": "$internalField"}
        if field_name == "k":
            intensity = float(getattr(bc, "turbulence_intensity", 0.05)) if bc else 0.05
            return {
                "type": "turbulentIntensityKineticEnergyInlet",
                "intensity": max(intensity, 1e-3),
                "value": "$internalField",
            }
        if field_name == "epsilon":
            mix_len = float(getattr(bc, "mixing_length", 0.05)) if bc else 0.05
            return {
                "type": "turbulentMixingLengthDissipationRateInlet",
                "mixingLength": max(mix_len, 1e-3),
                "value": "$internalField",
            }
        if field_name == "omega":
            mix_len = float(getattr(bc, "mixing_length", 0.05)) if bc else 0.05
            return {
                "type": "turbulentMixingLengthFrequencyInlet",
                "mixingLength": max(mix_len, 1e-3),
                "value": "$internalField",
            }
        if field_name in ("nut", "alphat"):
            return {"type": "calculated", "value": "$internalField"}
        if field_name == "G":
            return {
                "type": "MarshakRadiation",
                "emissivityMode": "lookup",
                "emissivity": FoamUniform(1.0),
                "value": "$internalField",
            }

    # 3. Outlet (and recirc_return / fan_return)
    if role in ("outlet", "recirc_return", "fan_return"):
        explicit_return_u: tuple[float, float, float] | None = None
        if role in ("recirc_return", "fan_return") and has_pressure_anchor_outlet and bc is not None:
            raw_vel = getattr(bc, "velocity", None)
            if raw_vel is not None:
                v_tup = _vec_tuple(raw_vel)
                if _vec_mag(v_tup) > 1e-12:
                    explicit_return_u = v_tup
            elif btype == "RecirculationBC":
                flow_q = float(getattr(bc, "flow_rate_m3_s", 0.0))
                if flow_q > 1e-12:
                    speed = float(
                        getattr(
                            bc,
                            "jet_speed_m_s",
                            flow_q / max(float(getattr(bc, "area_m2", 0.1)), 1e-9),
                        )
                    )
                    dvec = _vec_tuple(getattr(bc, "direction", None), (0.0, 0.0, 1.0))
                    explicit_return_u = (dvec[0] * speed, dvec[1] * speed, dvec[2] * speed)

        gauge_p = float(getattr(bc, "gauge_pressure", 0.0)) if btype == "PressureOutletBC" else 0.0
        t_out = float(getattr(bc, "temperature_k", cf.ambient_temperature_k)) if btype == "PressureOutletBC" else cf.ambient_temperature_k
        co2_out_ppm = getattr(bc, "co2_ppm", None) if btype == "PressureOutletBC" else None
        y_co2_out = (
            _co2_ppm_to_field_value(float(co2_out_ppm), cf)
            if co2_out_ppm is not None
            else y_co2_amb
        )
        if field_name == "U":
            if explicit_return_u is not None:
                return {
                    "type": "fixedValue",
                    "value": FoamUniform(explicit_return_u),
                }
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform((0, 0, 0)),
                "value": "$internalField",
            }
        if field_name == "T":
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(t_out),
                "value": "$internalField",
            }
        if field_name == "CO2":
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(y_co2_out),
                "value": "$internalField",
            }
        if field_name == "air":
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(max(0.0, 1.0 - y_co2_out)),
                "value": "$internalField",
            }
        if field_name == "p":
            return {"type": "calculated", "value": "$internalField"}
        if field_name == "p_rgh":
            if explicit_return_u is not None:
                return {
                    "type": "fixedFluxPressure",
                    "value": "$internalField",
                }
            return {
                "type": "fixedValue",
                "value": FoamUniform(gauge_p),
            }
        if field_name in ("k", "epsilon", "omega"):
            return {
                "type": "inletOutlet",
                "inletValue": "$internalField",
                "value": "$internalField",
            }
        if field_name in ("nut", "alphat"):
            return {"type": "calculated", "value": "$internalField"}
        if field_name == "G":
            return {
                "type": "MarshakRadiation",
                "emissivityMode": "lookup",
                "emissivity": FoamUniform(1.0),
                "value": "$internalField",
            }

    # 4. Dynamic window (natural ventilation opening with optional EN 1991 wind pressure)
    if role == "dynamic_window":
        wind_p = cf_s.wind_pressure_pa
        if wind_p == 0.0 and btype == "OpeningBC":
            wind_p = float(getattr(bc, "total_pressure", 0.0))
        t_amb = (
            cf_s.ambient_temperature_k
            if cf_s.ambient_temperature_k is not None
            else (
                float(getattr(bc, "ambient_temperature_k", cf.ambient_temperature_k))
                if btype == "OpeningBC"
                else cf.ambient_temperature_k
            )
        )
        co2_win = getattr(bc, "co2_ppm", None) if btype == "OpeningBC" else None
        y_co2_win = (
            _co2_ppm_to_field_value(float(co2_win), cf)
            if co2_win is not None
            else y_co2_amb
        )
        if field_name == "U":
            return {
                "type": "pressureInletOutletVelocity",
                "value": FoamUniform((0, 0, 0)),
            }
        if field_name == "T":
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(t_amb),
                "value": "$internalField",
            }
        if field_name == "CO2":
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(y_co2_win),
                "value": "$internalField",
            }
        if field_name == "air":
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(max(0.0, 1.0 - y_co2_win)),
                "value": "$internalField",
            }
        if field_name == "p":
            return {"type": "calculated", "value": "$internalField"}
        if field_name == "p_rgh":
            return {
                "type": "totalPressure",
                "p0": FoamUniform(wind_p),
                "value": "$internalField",
            }
        if field_name in ("k", "epsilon", "omega"):
            return {
                "type": "inletOutlet",
                "inletValue": "$internalField",
                "value": "$internalField",
            }
        if field_name in ("nut", "alphat"):
            return {"type": "calculated", "value": "$internalField"}
        if field_name == "G":
            return {
                "type": "MarshakRadiation",
                "emissivityMode": "lookup",
                "emissivity": FoamUniform(1.0),
                "value": "$internalField",
            }

    # 5. Mouth (steady or transient sinusoidal human respiration)
    if role == "mouth":
        mp = _resolve_mouth_params(entry, cf)
        is_sin = mp["transient_sin"] and cf.simulation_mode == "transient"
        if field_name == "U":
            if is_sin:
                if cf.use_native_mapped_bcs:
                    ve_m3_s = (mp["ve_l_min"] / 1000.0) / 60.0
                    amp = math.pi * ve_m3_s
                    freq_hz = mp["freq_bpm"] / 60.0
                    return {
                        "type": "flowRateInletVelocity",
                        "volumetricFlowRate": {
                            "type": "sine",
                            "amplitude": amp,
                            "frequency": freq_hz,
                            "start": 0,
                            "level": 0,
                        },
                        "value": FoamUniform((0, 0, 0)),
                    }
                return _coded_sinusoidal_respiration_u(
                    mp["freq_bpm"],
                    mp["ve_l_min"],
                    name=f"breathingSine_{patch_name}",
                )
            return {"type": "fixedValue", "value": FoamUniform(mp["u_vec"])}
        if field_name == "T":
            if is_sin:
                return {
                    "type": "inletOutlet",
                    "inletValue": FoamUniform(mp["exhale_t"]),
                    "value": "$internalField",
                }
            return {"type": "fixedValue", "value": FoamUniform(mp["exhale_t"])}
        if field_name == "CO2":
            if is_sin:
                return {
                    "type": "inletOutlet",
                    "inletValue": FoamUniform(mp["co2_val"]),
                    "value": "$internalField",
                }
            return {"type": "fixedValue", "value": FoamUniform(mp["co2_val"])}
        if field_name == "air":
            air_val = max(0.0, 1.0 - mp["co2_val"])
            if is_sin:
                return {
                    "type": "inletOutlet",
                    "inletValue": FoamUniform(air_val),
                    "value": "$internalField",
                }
            return {"type": "fixedValue", "value": FoamUniform(air_val)}
        if field_name == "p":
            return {"type": "calculated", "value": "$internalField"}
        if field_name == "p_rgh":
            return {"type": "fixedFluxPressure", "value": "$internalField"}
        if field_name == "k":
            return {
                "type": "turbulentIntensityKineticEnergyInlet",
                "intensity": 0.1,
                "value": "$internalField",
            }
        if field_name == "epsilon":
            return {
                "type": "turbulentMixingLengthDissipationRateInlet",
                "mixingLength": 0.015,
                "value": "$internalField",
            }
        if field_name == "omega":
            return {
                "type": "turbulentMixingLengthFrequencyInlet",
                "mixingLength": 0.015,
                "value": "$internalField",
            }
        if field_name in ("nut", "alphat"):
            return {"type": "calculated", "value": "$internalField"}
        if field_name == "G":
            return {
                "type": "MarshakRadiation",
                "emissivityMode": "lookup",
                "emissivity": FoamUniform(cf_s.emissivity),
                "value": "$internalField",
            }

    # 6. Recirculation supply (Split AC: preserves CO2, fixed/offset supply T)
    #    & Fan supply (Electric fan: preserves BOTH CO2 and T)
    if role in ("recirc_supply", "fan_supply"):
        rp = _resolve_recirc_params(entry, cf)
        pair = rp["pair_patch"]
        if field_name == "U":
            return {"type": "fixedValue", "value": FoamUniform(rp["u_vec"])}
        if field_name == "CO2":
            if pair:
                if rp["use_native"]:
                    return {
                        "type": "outletMappedUniformInlet",
                        "outletPatch": pair,
                        "value": "$internalField",
                    }
                return _coded_patch_mapped_scalar(
                    "CO2",
                    pair,
                    scale=1.0 - rp["filtration_efficiency"],
                    offset=0.0,
                    name=f"co2From_{pair}",
                )
            return {"type": "fixedValue", "value": FoamUniform(y_co2_amb)}
        if field_name == "air":
            if pair and rp["use_native"]:
                return {
                    "type": "outletMappedUniformInlet",
                    "outletPatch": pair,
                    "value": "$internalField",
                }
            return {"type": "zeroGradient"}
        if field_name == "T":
            if role == "fan_supply" and pair:
                if cf.use_native_mapped_bcs:
                    return {
                        "type": "outletMappedUniformInlet",
                        "outletPatch": pair,
                        "value": "$internalField",
                    }
                return _coded_patch_mapped_scalar(
                    "T",
                    pair,
                    scale=1.0,
                    offset=0.0,
                    name=f"tFrom_{pair}",
                )
            # Split AC (`recirc_supply`): explicit supply temperature or relative offset
            if rp["supply_t"] is not None:
                return {"type": "fixedValue", "value": FoamUniform(rp["supply_t"])}
            if pair and (not cf.use_native_mapped_bcs) and rp["delta_t"] != 0.0:
                return _coded_patch_mapped_scalar(
                    "T",
                    pair,
                    scale=1.0,
                    offset=rp["delta_t"],
                    name=f"tOffsetFrom_{pair}",
                )
            t_sup = max(275.0, cf.ambient_temperature_k + rp["delta_t"])
            return {"type": "fixedValue", "value": FoamUniform(t_sup)}
        if field_name == "p":
            return {"type": "calculated", "value": "$internalField"}
        if field_name == "p_rgh":
            return {"type": "fixedFluxPressure", "value": "$internalField"}
        if field_name == "k":
            return {
                "type": "turbulentIntensityKineticEnergyInlet",
                "intensity": max(rp["turb_i"], 1e-3),
                "value": "$internalField",
            }
        if field_name == "epsilon":
            return {
                "type": "turbulentMixingLengthDissipationRateInlet",
                "mixingLength": 0.03,
                "value": "$internalField",
            }
        if field_name == "omega":
            return {
                "type": "turbulentMixingLengthFrequencyInlet",
                "mixingLength": 0.03,
                "value": "$internalField",
            }
        if field_name in ("nut", "alphat"):
            return {"type": "calculated", "value": "$internalField"}
        if field_name == "G":
            return {
                "type": "MarshakRadiation",
                "emissivityMode": "lookup",
                "emissivity": FoamUniform(1.0),
                "value": "$internalField",
            }

    return {"type": "zeroGradient"}


def _build_field_file(
    field_name: str,
    foam_class: str,
    dimensions: FoamDimension,
    internal_value: Any,
    patch_entries: Mapping[str, Mapping[str, Any]],
    cf: ModelCarbonflyProperties,
    y_co2_amb: float,
    dl: OpenFOAMDialect,
) -> FoamFile:
    has_pressure_anchor_outlet = any(
        entry["role"] in ("outlet", "dynamic_window")
        for entry in patch_entries.values()
    )
    bf: dict[str, Any] = {}
    for pname, entry in patch_entries.items():
        bf[pname] = _patch_bc_for_field(
            field_name,
            pname,
            entry,
            cf,
            y_co2_amb,
            has_pressure_anchor_outlet=has_pressure_anchor_outlet,
        )
    return dl.make_file(
        field_name,
        {
            "dimensions": dimensions,
            "internalField": FoamUniform(internal_value),
            "boundaryField": bf,
        },
        foam_class=foam_class,
        location="0",
    )


# ---------------------------------------------------------------------------
# Main Case Writer (`write_carbonfly_case`)
# ---------------------------------------------------------------------------


def write_carbonfly_case(
    model: Any,
    case_dir: Union[str, Path],
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    write_mesh_files: bool = True,
) -> Path:
    """Translate a Butterfly ``Model`` into a runnable OpenFOAM v13 Carbonfly case.

    - ``solver_mode == 'multicomponent'`` (default): emits a complete
      ``foamRun -solver multicomponentFluid`` indoor CO₂ + heat + optional P1
      radiation case.
    - ``solver_mode == 'passive_scalar'``: delegates to
      ``butterfly_openfoam.writer.write_openfoam_case`` ensuring CO₂ scalar
      transport is enabled.
    """
    cf = _get_model_cf(model)
    dl = get_dialect(dialect)
    case_path = Path(case_dir).resolve()
    case_path.mkdir(parents=True, exist_ok=True)

    # Secondary mode: passive scalar delegation to butterfly-openfoam
    if cf.solver_mode == "passive_scalar":
        from butterfly_openfoam.writer import write_openfoam_case

        ss = getattr(model, "solver_settings", None)
        orig_co2 = getattr(ss, "co2_transport", False) if ss is not None else False
        try:
            if ss is not None and hasattr(ss, "co2_transport"):
                ss.co2_transport = True
            return write_openfoam_case(
                model,
                case_path,
                dialect=dl,
                write_mesh_files=write_mesh_files,
            )
        finally:
            if ss is not None and hasattr(ss, "co2_transport"):
                ss.co2_transport = orig_co2

    # Primary mode: OpenFOAM Foundation v13 multicomponentFluid
    patch_entries = _collect_patch_entries(model)
    regime, turb_model = _turbulence_spec(cf)
    y_co2_amb = _co2_ppm_to_field_value(cf.ambient_co2_ppm, cf)
    y_air_amb = max(0.0, 1.0 - y_co2_amb)

    has_fixed_p = any(
        entry["role"] in ("outlet", "dynamic_window", "recirc_return", "fan_return")
        for entry in patch_entries.values()
    )

    # 1. Meshing files
    ms = getattr(model, "mesh_settings", None)
    n_procs = int(getattr(ms, "n_processors", 1)) if ms is not None else 1
    if write_mesh_files:
        backend = str(getattr(ms, "backend", "blockMesh")) if ms is not None else "blockMesh"
        if backend == "blockMesh":
            build_block_mesh_dict(model, dialect=dl).write(case_path / "system" / "blockMeshDict")
        else:
            write_meshing_files(model, case_path, dialect=dl)

    if n_procs > 1:
        build_decompose_par_dict(n_procs, dialect=dl).write(
            case_path / "system" / "decomposeParDict"
        )

    # 2. system/ dictionaries
    build_carbonfly_control_dict(model, cf, dialect=dl).write(case_path / "system" / "controlDict")
    build_carbonfly_residuals_dict(dialect=dl).write(case_path / "system" / "residuals")
    build_carbonfly_fv_schemes(cf, dialect=dl).write(case_path / "system" / "fvSchemes")
    build_carbonfly_fv_solution(cf, has_fixed_pressure=has_fixed_p, dialect=dl).write(
        case_path / "system" / "fvSolution"
    )
    dl.make_file(
        "fvConstraints",
        {
            "limitT": {
                "type": "limitTemperature",
                "cellZone": "all",
                "min": 200,
                "max": 500,
            }
        },
        location="constant",
    ).write(case_path / "constant" / "fvConstraints")

    # 3. constant/ dictionaries
    _, g_file = dl.build_gravity_file((0.0, 0.0, -9.81))
    g_file.write(case_path / "constant" / "g")
    build_carbonfly_pref_file(cf, dialect=dl).write(case_path / "constant" / "pRef")
    build_carbonfly_physical_properties(cf, dialect=dl).write(
        case_path / "constant" / "physicalProperties"
    )
    build_carbonfly_momentum_transport(cf, dialect=dl).write(
        case_path / "constant" / "momentumTransport"
    )
    build_carbonfly_thermophysical_transport(cf, dialect=dl).write(
        case_path / "constant" / "thermophysicalTransport"
    )
    if cf.radiation.enabled and cf.radiation.model != "none":
        build_carbonfly_radiation_properties(cf, dialect=dl).write(
            case_path / "constant" / "radiationProperties"
        )
        build_carbonfly_fv_models(cf, dialect=dl).write(case_path / "constant" / "fvModels")

    # 4. 0/ initial and boundary fields
    zero_dir = case_path / "0"
    zero_dir.mkdir(parents=True, exist_ok=True)

    k_init, eps_init, omega_init = 0.01, 0.01, 1.0

    _build_field_file(
        "U", "volVectorField", DIM_VELOCITY, (0.0, 0.0, 0.0), patch_entries, cf, y_co2_amb, dl
    ).write(zero_dir / "U")
    _build_field_file(
        "T", "volScalarField", DIM_TEMPERATURE, cf.ambient_temperature_k, patch_entries, cf, y_co2_amb, dl
    ).write(zero_dir / "T")
    _build_field_file(
        "CO2", "volScalarField", DIM_DIMENSIONLESS, y_co2_amb, patch_entries, cf, y_co2_amb, dl
    ).write(zero_dir / "CO2")
    _build_field_file(
        "air", "volScalarField", DIM_DIMENSIONLESS, y_air_amb, patch_entries, cf, y_co2_amb, dl
    ).write(zero_dir / "air")
    _build_field_file(
        "p", "volScalarField", DIM_PRESSURE, cf.reference_pressure_pa, patch_entries, cf, y_co2_amb, dl
    ).write(zero_dir / "p")
    _build_field_file(
        "p_rgh", "volScalarField", DIM_PRESSURE, 0.0, patch_entries, cf, y_co2_amb, dl
    ).write(zero_dir / "p_rgh")

    if regime != "laminar":
        _build_field_file(
            "nut", "volScalarField", DIM_KINEMATIC_VISCOSITY, 0.0, patch_entries, cf, y_co2_amb, dl
        ).write(zero_dir / "nut")
        _build_field_file(
            "alphat", "volScalarField", DIM_THERMAL_DIFFUSIVITY_COMP, 0.0, patch_entries, cf, y_co2_amb, dl
        ).write(zero_dir / "alphat")
        _build_field_file(
            "k", "volScalarField", DIM_TURBULENCE_K, k_init, patch_entries, cf, y_co2_amb, dl
        ).write(zero_dir / "k")
        if turb_model == "kOmegaSST":
            _build_field_file(
                "omega", "volScalarField", DIM_TURBULENCE_OMEGA, omega_init, patch_entries, cf, y_co2_amb, dl
            ).write(zero_dir / "omega")
        else:
            _build_field_file(
                "epsilon", "volScalarField", DIM_TURBULENCE_EPSILON, eps_init, patch_entries, cf, y_co2_amb, dl
            ).write(zero_dir / "epsilon")

    if cf.radiation.enabled and cf.radiation.model != "none":
        g_init = 4.0 * 5.670374419e-8 * (cf.ambient_temperature_k ** 4)
        _build_field_file(
            "G", "volScalarField", DIM_RADIATION_G, g_init, patch_entries, cf, y_co2_amb, dl
        ).write(zero_dir / "G")

    return case_path


# ---------------------------------------------------------------------------
# Solver check, WSL2 execution, and post-processing helpers
# ---------------------------------------------------------------------------


def check_carbonfly_solver(config: WSLConfig | None = None) -> dict[str, Any]:
    """Verify WSL2 OpenFOAM v13 ``foamRun`` and ``libmulticomponentFluid.so`` availability."""
    cfg = config or WSLConfig()
    info: EnvironmentInfo = detect_environment(cfg)
    mc_lib = ""
    mc_ok = False
    if info.wsl_available and info.foam_run:
        probe = run_command(
            "ls $FOAM_LIBBIN/libmulticomponentFluid.so 2>/dev/null || true",
            config=cfg,
            check=False,
        )
        mc_lib = probe.stdout.strip()
        mc_ok = bool(mc_lib)
    return {
        "wsl_available": info.wsl_available,
        "distro": info.distro,
        "openfoam_version": info.openfoam_version,
        "dialect": info.dialect,
        "foam_run": info.foam_run,
        "multicomponent_available": mc_ok,
        "lib_multicomponent_fluid": mc_lib,
        "warnings": list(info.warnings),
    }


def _detect_case_solver(case_path: Path) -> str:
    ctrl = case_path / "system" / "controlDict"
    if ctrl.is_file():
        text = ctrl.read_text(encoding="utf-8", errors="ignore")
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("solver "):
                return stripped.split()[1].rstrip(";")
    return "multicomponentFluid"


def run_carbonfly_case(
    case_dir: Union[str, Path],
    *,
    run_mesh: bool = False,
    mesh_backend: str = "blockMesh",
    n_processors: int = 1,
    config: WSLConfig | None = None,
    cleanup_staged: bool = True,
    stream_callback: Callable[[str], None] | None = None,
    timeout: float | None = None,
    check: bool = True,
    monitor: ExecutionMonitor | None = None,
) -> tuple[CommandResult, dict[str, list[float]]]:
    """Run a Carbonfly OpenFOAM v13 case inside WSL2 (staged on ext4 for speed)."""
    cfg = config or WSLConfig()
    win_case = Path(case_dir).resolve()
    solver_name = _detect_case_solver(win_case)

    if n_processors > 1 and not (win_case / "system" / "decomposeParDict").is_file():
        build_decompose_par_dict(n_processors).write(win_case / "system" / "decomposeParDict")

    if monitor is not None:
        stages: list[StageInfo] = []
        if run_mesh:
            if (win_case / "system" / "blockMeshDict").is_file():
                stages.append(StageInfo("blockMesh", "blockMesh"))
            if mesh_backend == "snappyHexMesh" and (win_case / "system" / "snappyHexMeshDict").is_file():
                if (win_case / "system" / "surfaceFeaturesDict").is_file():
                    stages.append(StageInfo("surfaceFeatures", "surfaceFeatures"))
                stages.append(StageInfo("snappyHexMesh", "snappyHexMesh"))
        if n_processors > 1:
            stages.append(StageInfo("decomposePar", "decomposePar"))
        stages.append(StageInfo("solver", solver_name, is_solver=True))
        if n_processors > 1:
            stages.append(StageInfo("reconstructPar", "reconstructPar"))
        if cfg.stage_to_linux:
            stages.append(StageInfo("sync", "WSL2 Sync"))
        monitor.configure_stages(stages)

    cmd_kw = monitor_command_kwargs(monitor, stream_callback)
    stage_kw = monitor_stage_kwargs(monitor, cfg)

    res: CommandResult | None = None
    with staged_case(win_case, config=cfg, sync_back=True, cleanup=cleanup_staged, **stage_kw) as run_dir:
        if run_mesh:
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
            if mesh_backend == "snappyHexMesh" and (win_case / "system" / "snappyHexMeshDict").is_file():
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

            if monitor is not None and monitor.should_stop_after("meshing"):
                res = CommandResult(
                    command="meshing",
                    returncode=0,
                    stdout="",
                    stderr="",
                    duration_seconds=monitor.elapsed_seconds,
                    stage_stopped=True,
                    stopped_after_stage="meshing",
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
                solver_cmd = [
                    "mpirun",
                    "-np",
                    str(n_processors),
                    "foamRun",
                    "-solver",
                    solver_name,
                    "-parallel",
                ]
            else:
                solver_cmd = ["foamRun", "-solver", solver_name]

        if res is None:
            if monitor is not None:
                monitor.mark_stage_start("solver", is_solver=True)
            try:
                res = run_command(
                    solver_cmd,
                    cwd=run_dir,
                    config=cfg,
                    log_file=win_case / f"log.{solver_name}",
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


def postprocess_carbonfly_case(
    case_dir: Union[str, Path],
    points: Sequence[Sequence[float]],
    *,
    fields: Sequence[str] = ("CO2", "T", "U"),
    mass_fraction_to_ppm: bool = True,
    co2_unit: str | None = None,
    iaq_standard: str | None = "EN",
    outdoor_co2_ppm: float = 400.0,
    evaluate_comfort: bool = False,
    mrt_c: float | Sequence[float | None] | None = None,
    rh: float = 50.0,
    met: float = 1.2,
    clo: float = 0.5,
    position: str = "sitting",
    quilt_thickness_cm: float | None = None,
    time: str | None = None,
    latest_time: bool = True,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    config: WSLConfig | None = None,
) -> dict[str, Any]:
    """Run ``foamPostProcess`` probing on a solved Carbonfly case with CO₂ ppm, IAQ & Gagge comfort."""
    resolved_unit = normalize_co2_unit(
        co2_unit, mass_fraction_input=mass_fraction_to_ppm
    )
    probe_result = run_probe_cloud(
        case_dir,
        points,
        fields=fields,
        func_name="cfPostProbes",
        set_name="carbonfly_probes",
        time=time,
        latest_time=latest_time,
        dialect=dialect,
        config=config,
        return_core_result=True,
    )

    co2_ppm_values: list[float | None] | None = None
    co2_warnings: list[str] = []
    iaq_result = None
    if "CO2" in probe_result.fields:
        if iaq_standard is not None:
            iaq_result = evaluate_probe_result_iaq(
                probe_result,
                standard=iaq_standard,
                outdoor_co2_ppm=outdoor_co2_ppm,
                field="CO2",
                co2_unit=resolved_unit,
            )
            co2_ppm_values = list(iaq_result.co2_ppm_values)
            co2_warnings = list(iaq_result.warnings)
        else:
            co2_ppm_values, co2_warnings = convert_co2_values_to_ppm(
                probe_result.fields["CO2"],
                co2_unit=resolved_unit,
                warn=True,
            )

    comfort_result = None
    if evaluate_comfort and "T" in probe_result.fields:
        comfort_result = evaluate_spatial_gagge(
            probe_result,
            mrt_c=mrt_c,
            rh=rh,
            met=met,
            clo=clo,
            position=position,
            quilt_thickness_cm=quilt_thickness_cm,
        )

    return {
        "probe_result": probe_result,
        "co2_ppm": co2_ppm_values,
        "co2_unit": resolved_unit,
        "iaq": iaq_result,
        "comfort": comfort_result,
        "warnings": co2_warnings,
    }


__all__ = [
    "build_carbonfly_control_dict",
    "build_carbonfly_residuals_dict",
    "build_carbonfly_fv_schemes",
    "build_carbonfly_fv_solution",
    "build_carbonfly_physical_properties",
    "build_carbonfly_pref_file",
    "build_carbonfly_momentum_transport",
    "build_carbonfly_thermophysical_transport",
    "build_carbonfly_radiation_properties",
    "build_carbonfly_fv_models",
    "write_carbonfly_case",
    "check_carbonfly_solver",
    "run_carbonfly_case",
    "postprocess_carbonfly_case",
    "run_post_process",
]
