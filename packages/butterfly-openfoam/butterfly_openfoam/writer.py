"""Unified ``butterfly.Model`` -> OpenFOAM case writer and solver runner.

Translates any indoor or outdoor, isothermal or buoyant/thermal, laminar or
RANS/LES ``butterfly.Model`` into a complete, runnable OpenFOAM case directory
(``0/``, ``constant/``, ``system/``) targeting OpenFOAM Foundation v13 (default)
or ESI v2406/v2412.

IMPORTANT: Never injects legacy pre-run ``probes`` into ``system/controlDict``.
All spatial probing runs post-convergence via ``butterfly_openfoam.postprocess``.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence, Union

from .dialect import (
    OpenFOAMDialect, SolverDispatch, apply_linear_tolerance, get_dialect, resolve_model_dialect,
)
from .foamfile import (
    DIM_DIMENSIONLESS,
    DIM_KINEMATIC_PRESSURE,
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
from .meshing import (
    _match_box_patches,
    _model_bounds_m,
    build_decompose_par_dict,
    unit_scale_to_meters,
    write_meshing_files,
)
from .planar import planar_caps
from .sector_mesh import sector_shell
from .monitor import (
    ExecutionMonitor,
    StageInfo,
    monitor_command_kwargs,
    monitor_stage_kwargs,
)
from .wsl import CommandResult, WSLConfig, parse_residuals, run_command, staged_case


_C_MU = 0.09
_KAPPA = 0.41


def _vec_tuple(vec: Any, default: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> tuple[float, float, float]:
    if vec is None:
        return default
    if hasattr(vec, "x"):
        return (float(vec.x), float(vec.y), float(vec.z))
    return (float(vec[0]), float(vec[1]), float(vec[2]))


def _vec_mag(v: tuple[float, float, float]) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _normalize(v: tuple[float, float, float], fallback: tuple[float, float, float] = (1.0, 0.0, 0.0)) -> tuple[float, float, float]:
    m = _vec_mag(v)
    if m <= 1e-12:
        return fallback
    return (v[0] / m, v[1] / m, v[2] / m)


def _compute_inlet_turbulence(
    u_mag: float, intensity: float = 0.05, mixing_length: float = 0.1
) -> tuple[float, float, float]:
    """Compute inlet ``(k, epsilon, omega)`` from velocity, intensity, and length scale."""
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
    """Compute representative ABL ``(k, epsilon, omega)`` at ``z_ref``."""
    z0_eff = max(z0, 1e-4)
    z_eff = max(z_ref, z0_eff * 2.0)
    u_star = _KAPPA * max(u_ref, 0.1) / math.log((z_eff + z0_eff) / z0_eff)
    k = (u_star ** 2) / math.sqrt(_C_MU)
    eps = (u_star ** 3) / (_KAPPA * (z_eff + z0_eff))
    omega = u_star / (math.sqrt(_C_MU) * _KAPPA * (z_eff + z0_eff))
    return k, eps, omega


def _infer_turbulence_fields(turb: Any) -> tuple[str, str, list[str]]:
    """Return ``(regime, model_name, field_names)`` for a Butterfly TurbulenceModel."""
    if turb is None:
        return "RAS", "kOmegaSST", ["k", "omega", "nut"]

    regime = str(getattr(turb, "regime", "RAS"))
    model_name = str(getattr(turb, "model_name", "kOmegaSST"))
    tclass = type(turb).__name__

    if regime.lower() == "laminar" or tclass == "Laminar":
        return "laminar", "laminar", []
    if regime.upper() == "LES" or tclass == "WALE":
        return "LES", model_name or "WALE", ["k", "nut"]
    if model_name in ("kOmegaSST", "kOmega") or tclass == "KOmegaSST":
        return "RAS", "kOmegaSST", ["k", "omega", "nut"]
    if model_name == "SpalartAllmaras" or tclass == "SpalartAllmaras":
        return "RAS", "SpalartAllmaras", ["nuTilda", "nut"]
    # kEpsilon, RNGkEpsilon, realizableKE
    return "RAS", model_name, ["k", "epsilon", "nut"]


def _active_mesh_surfaces(model: Any) -> list[Any]:
    """Return surfaces active in the generated polyMesh.

    Ordinary boxes have six matched patches. A planar extrusion has a patch
    for each perimeter slice, including inlets smaller than the adjoining wall.
    """
    all_surfs = list(getattr(model, "surfaces", []))
    ms = getattr(model, "mesh_settings", None)
    if all_surfs and (ms is None or str(getattr(ms, "backend", "blockMesh")) == "blockMesh"):
        if getattr(ms, "extrusion", None) is not None:
            return all_surfs
        shell = sector_shell(model)
        if shell:
            return list(shell.values())
        if planar_caps(model):
            return all_surfs
        try:
            pmin, pmax = _model_bounds_m(model)
            matched_ids = {
                name
                for name, _ in _match_box_patches(
                    model, pmin, pmax, allow_box_fallback=True
                ).values()
            }
            box_surfs = [s for s in all_surfs if str(s.identifier) in matched_ids]
            if box_surfs:
                return box_surfs
        except Exception:
            pass
    return all_surfs


def _has_co2_transport(model: Any) -> bool:
    """Return True if the model enables CO2 scalar transport or occupant respiration."""
    ss = getattr(model, "solver_settings", None)
    if ss is not None and bool(getattr(ss, "co2_transport", False)):
        return True
    for surf in getattr(model, "surfaces", []):
        bc = getattr(surf, "boundary_condition", None)
        if bc is None:
            continue
        if type(bc).__name__ == "HumanRespirationBC":
            return True
        if getattr(bc, "co2_ppm", None) is not None:
            return True
    return False


class _FallbackWallBC:
    """Minimal WallBC shim used when butterfly-core is unavailable."""
    def __init__(self, no_slip: bool = True) -> None:
        self.no_slip = no_slip
        self.roughness_z0 = None
        self.roughness_ks = None
        self.roughness_cs = 0.5
        self.temperature_k = None
        self.heat_flux_w_m2 = None


_FallbackWallBC.__name__ = "WallBC"


class _FallbackSymmetryBC:
    """Minimal SymmetryBC shim used when butterfly-core is unavailable."""
    def __init__(self, planar: bool = False) -> None:
        self.planar = planar


_FallbackSymmetryBC.__name__ = "SymmetryBC"


class _FallbackEmptyBC:
    """Minimal EmptyBC shim used when butterfly-core is unavailable."""
    pass


_FallbackEmptyBC.__name__ = "EmptyBC"


class _FallbackVelocityInletBC:
    """Minimal VelocityInletBC shim used when butterfly-core is unavailable."""
    def __init__(
        self,
        velocity: tuple[float, float, float],
        temperature_k: float,
        co2_ppm: float,
    ) -> None:
        self.velocity = velocity
        self.temperature_k = temperature_k
        self.turbulence_intensity = 0.05
        self.mixing_length = 0.1
        self.humidity_ratio = None
        self.co2_ppm = co2_ppm


_FallbackVelocityInletBC.__name__ = "VelocityInletBC"


class _FallbackPressureOutletBC:
    """Minimal PressureOutletBC shim used when butterfly-core is unavailable."""
    def __init__(self, temperature_k: float, co2_ppm: float) -> None:
        self.gauge_pressure = 0.0
        self.temperature_k = temperature_k
        self.backflow_prevention = True
        self.humidity_ratio = None
        self.co2_ppm = co2_ppm


_FallbackPressureOutletBC.__name__ = "PressureOutletBC"


class _FallbackOpeningBC:
    """Minimal OpeningBC shim used when butterfly-core is unavailable."""
    def __init__(self, ambient_temperature_k: float, co2_ppm: float) -> None:
        self.total_pressure = 0.0
        self.ambient_temperature_k = ambient_temperature_k
        self.discharge_coefficient = None
        self.humidity_ratio = None
        self.co2_ppm = co2_ppm


_FallbackOpeningBC.__name__ = "OpeningBC"


def _fallback_block_patches(model: Any, refs: Mapping[str, Any]) -> dict[str, Any]:
    """Return default physics BC objects for any fallback blockMesh patches absent from model.surfaces."""
    ms = getattr(model, "mesh_settings", None)
    backend = str(getattr(ms, "backend", "blockMesh")) if ms is not None else "blockMesh"
    if backend == "cfMesh" or getattr(ms, "extrusion", None) or sector_shell(model) or planar_caps(model):
        return {}
    existing = {str(s.identifier) for s in getattr(model, "surfaces", [])}
    pmin, pmax = _model_bounds_m(model)
    bm_patches = _match_box_patches(
        model, pmin, pmax, allow_box_fallback=(backend == "blockMesh")
    )
    t_ref = float(refs.get("T", 293.15))
    co2_ref = float(refs.get("CO2", 420.0))
    u_ref = refs.get("U", (0.0, 0.0, 0.0))
    if _vec_mag(u_ref) <= 1e-9:
        u_ref = (1.0, 0.0, 0.0)

    fallbacks: dict[str, Any] = {}
    for pname, ptype in bm_patches.values():
        if pname in existing or pname in fallbacks:
            continue
        if ptype == "symmetryPlane":
            fallbacks[pname] = _FallbackSymmetryBC(planar=True)
        elif ptype == "symmetry":
            fallbacks[pname] = _FallbackSymmetryBC(planar=False)
        elif ptype == "empty":
            fallbacks[pname] = _FallbackEmptyBC()
        elif ptype == "wall" or pname == "ground":
            fallbacks[pname] = _FallbackWallBC(no_slip=True)
        elif pname == "inlet":
            fallbacks[pname] = _FallbackVelocityInletBC(u_ref, t_ref, co2_ref)
        elif pname == "outlet":
            fallbacks[pname] = _FallbackPressureOutletBC(t_ref, co2_ref)
        elif pname in ("sides", "front", "back"):
            fallbacks[pname] = _FallbackSymmetryBC(planar=False)
        else:
            # Valid on OpenFOAM `type patch` (e.g. fallback `top` patch)
            fallbacks[pname] = _FallbackOpeningBC(t_ref, co2_ref)
    return fallbacks


def _infer_reference_conditions(model: Any) -> dict[str, Any]:
    """Inspect active model inlets/fluid to derive sensible internalField initial values."""
    ss = getattr(model, "solver_settings", None)
    fp = getattr(ss, "fluid_properties", None) if ss is not None else None
    t_ref = float(getattr(fp, "reference_temperature_k", 293.15)) if fp else 293.15
    p_ref = float(getattr(fp, "reference_pressure", 101325.0)) if fp else 101325.0
    co2_amb = float(getattr(ss, "ambient_co2_ppm", 420.0)) if ss is not None else 420.0

    u_init: tuple[float, float, float] = (0.0, 0.0, 0.0)
    k_init, eps_init, omega_init = 0.01, 0.001, 1.0
    w_init = 0.008

    for surf in _active_mesh_surfaces(model):
        bc = getattr(surf, "boundary_condition", None)
        btype = type(bc).__name__
        if btype == "VelocityInletBC":
            v = _vec_tuple(getattr(bc, "velocity", (1.0, 0.0, 0.0)))
            u_init = v
            k_init, eps_init, omega_init = _compute_inlet_turbulence(
                _vec_mag(v),
                float(getattr(bc, "turbulence_intensity", 0.05)),
                float(getattr(bc, "mixing_length", 0.1)),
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
        if btype == "RecirculationBC" and getattr(bc, "role", "supply") == "supply":
            spd = float(getattr(bc, "flow_rate_m3_s", 0.15)) / max(
                float(getattr(bc, "area_m2", 0.1)), 1e-9
            )
            k_init, eps_init, omega_init = _compute_inlet_turbulence(
                spd,
                float(getattr(bc, "turbulence_intensity", 0.08)),
                max(0.1 * math.sqrt(max(float(getattr(bc, "area_m2", 0.1)), 1e-6)), 0.02),
            )
            break

    return {
        "U": u_init,
        "T": t_ref,
        "p_abs": p_ref,
        "k": max(k_init, 1e-6),
        "epsilon": max(eps_init, 1e-6),
        "omega": max(omega_init, 1e-4),
        "nuTilda": 1e-4,
        "w": w_init,
        "CO2": co2_amb,
    }


# ---------------------------------------------------------------------------
# Per-field 0/ boundary condition builders
# ---------------------------------------------------------------------------

def _patch_bc_for_field(
    field_name: str,
    bc: Any,
    *,
    dialect: OpenFOAMDialect,
    compressible: bool,
    buoyant: bool,
    refs: Mapping[str, Any],
    patch_name: str = "patch",
) -> dict[str, Any]:
    btype = type(bc).__name__ if bc is not None else "WallBC"

    if btype == "SymmetryBC":
        return {"type": "symmetryPlane" if getattr(bc, "planar", True) else "symmetry"}
    if btype == "EmptyBC":
        return {"type": "empty"}

    # ---- Velocity U ----
    if field_name == "U":
        if btype == "WallBC" or btype == "CoupledThermalBC":
            if getattr(bc, "no_slip", True):
                return {"type": "noSlip"}
            return {"type": "slip"}
        if btype == "VelocityInletBC":
            v = _vec_tuple(getattr(bc, "velocity", (1.0, 0.0, 0.0)))
            profile = getattr(bc, "profile", None)
            if profile:
                values = [tuple(x * multiplier for x in v) for multiplier in profile.factors]
                if profile.positions is None:
                    # Polynomial1 reads a list of coefficients in ascending
                    # exponent order in Foundation 12/13.
                    terms = (values if dialect.is_foundation else
                             [(vec, (i, i, i)) for i, vec in enumerate(values)])
                    fn = FoamList(terms, multiline=True, prefix="polynomial")
                else:
                    fn = FoamList(list(zip(profile.positions, values)), multiline=True, prefix="table")
                return {"type": "fixedProfile", "direction": _vec_tuple(profile.direction),
                        "origin": profile.origin, "profile": fn}
            return {"type": "fixedValue", "value": FoamUniform(v)}
        if btype == "HumanRespirationBC":
            b_rate = float(getattr(bc, "breathing_rate_l_min", 8.0))
            m_area = max(float(getattr(bc, "mouth_area_m2", 0.0002)), 1e-9)
            speed = float(getattr(bc, "mean_jet_speed_m_s", (b_rate / 60000.0) / m_area))
            d = _normalize(_vec_tuple(getattr(bc, "direction", (1.0, 0.0, 0.0))))
            if bool(getattr(bc, "transient_sinusoidal", False)):
                freq = float(getattr(bc, "breathing_frequency_hz", 0.25))
                peak = speed * (math.pi * 0.5)
                code_body = (
                    "\n        #{\n"
                    "            const scalar t = this->db().time().value();\n"
                    f"            const scalar amp = {peak:.12g};\n"
                    f"            const scalar freq = {freq:.12g};\n"
                    f"            const vector dir({d[0]:.12g}, {d[1]:.12g}, {d[2]:.12g});\n"
                    "            const scalar uMag = amp * Foam::sin(2.0 * 3.141592653589793 * freq * t);\n"
                    "            operator==(dir * uMag);\n"
                    "        #}"
                )
                return {
                    "type": "codedFixedValue",
                    "name": f"breathing_{patch_name}",
                    "code": FoamRaw(code_body),
                    "value": FoamUniform((0.0, 0.0, 0.0)),
                }
            return {
                "type": "fixedValue",
                "value": FoamUniform((d[0] * speed, d[1] * speed, d[2] * speed)),
            }
        if btype == "RecirculationBC":
            role = str(getattr(bc, "role", "supply"))
            if role == "supply":
                q = float(getattr(bc, "flow_rate_m3_s", 0.15))
                area = max(float(getattr(bc, "area_m2", 0.1)), 1e-9)
                spd = q / area
                d = _normalize(
                    _vec_tuple(getattr(bc, "direction", (0.0, 0.0, -1.0))),
                    (0.0, 0.0, -1.0),
                )
                return {
                    "type": "fixedValue",
                    "value": FoamUniform((d[0] * spd, d[1] * spd, d[2] * spd)),
                }
            return {
                "type": "pressureInletOutletVelocity",
                "value": FoamUniform((0.0, 0.0, 0.0)),
            }
        if btype == "ABLInletBC":
            fdir = _normalize(_vec_tuple(getattr(bc, "flow_direction", (1.0, 0.0, 0.0))))
            zdir = _normalize(_vec_tuple(getattr(bc, "z_direction", (0.0, 0.0, 1.0))), (0.0, 0.0, 1.0))
            return {
                "type": "atmBoundaryLayerInletVelocity",
                "flowDir": fdir,
                "zDir": zdir,
                "Uref": float(getattr(bc, "reference_velocity", 5.0)),
                "Zref": float(getattr(bc, "reference_height", 10.0)),
                "z0": FoamUniform(float(getattr(bc, "roughness_z0", 0.1))),
                "zGround": FoamUniform(float(getattr(bc, "ground_z", 0.0))),
                "value": FoamUniform(refs["U"]),
            }
        if btype == "PressureOutletBC":
            if getattr(bc, "backflow_prevention", True):
                return {
                    "type": "inletOutlet",
                    "inletValue": FoamUniform((0.0, 0.0, 0.0)),
                    "value": FoamUniform(refs["U"]),
                }
            return {"type": "zeroGradient"}
        if btype == "OpeningBC":
            return {
                "type": "pressureInletOutletVelocity",
                "value": FoamUniform((0.0, 0.0, 0.0)),
            }
        return {"type": "noSlip"}

    # ---- Pressure p / p_rgh ----
    if field_name in ("p", "p_rgh"):
        p_base = refs["p_abs"] if compressible else 0.0
        if field_name == "p" and buoyant:
            # Buoyant solvers compute static pressure p from p_rgh + rho*(g & h)
            if btype == "PressureOutletBC":
                p_val = p_base + float(getattr(bc, "gauge_pressure", 0.0))
                return {"type": "calculated", "value": FoamUniform(p_val)}
            if btype == "OpeningBC":
                p0 = p_base + float(getattr(bc, "total_pressure", 0.0))
                return {"type": "calculated", "value": FoamUniform(p0)}
            return {"type": "calculated", "value": FoamUniform(p_base)}
        if btype in ("WallBC", "CoupledThermalBC"):
            if buoyant and field_name == "p_rgh":
                return {"type": "fixedFluxPressure", "value": FoamUniform(p_base)}
            return {"type": "zeroGradient"}
        if btype in ("VelocityInletBC", "ABLInletBC", "HumanRespirationBC"):
            if buoyant and field_name == "p_rgh":
                return {"type": "fixedFluxPressure", "value": FoamUniform(p_base)}
            return {"type": "zeroGradient"}
        if btype == "RecirculationBC":
            if str(getattr(bc, "role", "supply")) == "return":
                return {"type": "fixedValue", "value": FoamUniform(p_base)}
            if buoyant and field_name == "p_rgh":
                return {"type": "fixedFluxPressure", "value": FoamUniform(p_base)}
            return {"type": "zeroGradient"}
        if btype == "PressureOutletBC":
            p_val = p_base + float(getattr(bc, "gauge_pressure", 0.0))
            return {"type": "fixedValue", "value": FoamUniform(p_val)}
        if btype == "OpeningBC":
            p0 = p_base + float(getattr(bc, "total_pressure", 0.0))
            return {
                "type": "totalPressure",
                "p0": FoamUniform(p0),
                "value": FoamUniform(p0),
            }
        return {"type": "zeroGradient"}

    # ---- Temperature T ----
    if field_name == "T":
        t_amb = refs["T"]
        if btype == "WallBC":
            temp = getattr(bc, "temperature_k", None)
            q = getattr(bc, "heat_flux_w_m2", None)
            if temp is not None:
                return {"type": "fixedValue", "value": FoamUniform(float(temp))}
            if q is not None:
                if dialect.is_foundation:
                    return {
                        "type": "externalTemperature",
                        "q": FoamRaw(f"constant {float(q):g}"),
                        "value": FoamUniform(t_amb),
                    }
                return {
                    "type": "externalWallHeatFluxTemperature",
                    "mode": "flux",
                    "q": FoamUniform(float(q)),
                    "kappaMethod": "fluidThermo" if compressible else "lookup",
                    "value": FoamUniform(t_amb),
                }
            return {"type": "zeroGradient"}
        if btype == "CoupledThermalBC":
            htc = getattr(bc, "heat_transfer_coefficient", None)
            t_ext = getattr(bc, "ambient_temperature_k", None)
            if htc is not None and t_ext is not None:
                if dialect.is_foundation:
                    return {
                        "type": "externalTemperature",
                        "Ta": FoamRaw(f"constant {float(t_ext):g}"),
                        "h": FoamRaw(f"constant {float(htc):g}"),
                        "value": FoamUniform(float(t_ext)),
                    }
                return {
                    "type": "externalWallHeatFluxTemperature",
                    "mode": "coefficient",
                    "Ta": FoamUniform(float(t_ext)),
                    "h": FoamUniform(float(htc)),
                    "kappaMethod": "fluidThermo" if compressible else "lookup",
                    "value": FoamUniform(float(t_ext)),
                }
            if t_ext is not None:
                return {"type": "fixedValue", "value": FoamUniform(float(t_ext))}
            return {"type": "zeroGradient"}
        if btype in ("VelocityInletBC", "ABLInletBC"):
            t_in = float(getattr(bc, "temperature_k", t_amb))
            return {"type": "fixedValue", "value": FoamUniform(t_in)}
        if btype == "HumanRespirationBC":
            t_ex = float(getattr(bc, "exhale_temp_k", 307.15))
            return {"type": "fixedValue", "value": FoamUniform(t_ex)}
        if btype == "RecirculationBC":
            if str(getattr(bc, "role", "supply")) == "supply":
                dt = float(getattr(bc, "delta_temp_k", -6.0))
                return {"type": "fixedValue", "value": FoamUniform(max(200.0, t_amb + dt))}
            return {"type": "zeroGradient"}
        if btype == "PressureOutletBC":
            t_out = float(getattr(bc, "temperature_k", t_amb))
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(t_out),
                "value": FoamUniform(t_out),
            }
        if btype == "OpeningBC":
            t_open = float(getattr(bc, "ambient_temperature_k", t_amb))
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(t_open),
                "value": FoamUniform(t_open),
            }
        return {"type": "zeroGradient"}

    # ---- Specific humidity w (UMCF) ----
    if field_name == "w":
        w_amb = refs["w"]
        if btype in ("VelocityInletBC", "ABLInletBC"):
            w_val = float(getattr(bc, "humidity_ratio", None) or w_amb)
            return {"type": "fixedValue", "value": FoamUniform(w_val)}
        if btype in ("PressureOutletBC", "OpeningBC"):
            w_val = float(getattr(bc, "humidity_ratio", None) or w_amb)
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(w_val),
                "value": FoamUniform(w_val),
            }
        return {"type": "zeroGradient"}

    # ---- Passive scalar CO2 [ppm] (Carbonfly indoor IAQ) ----
    if field_name == "CO2":
        co2_amb = float(refs.get("CO2", 420.0))
        if btype == "HumanRespirationBC":
            co2_ex = float(getattr(bc, "co2_ppm", 38000.0))
            return {"type": "fixedValue", "value": FoamUniform(co2_ex)}
        if btype in ("VelocityInletBC", "ABLInletBC"):
            raw = getattr(bc, "co2_ppm", None)
            co2_in = co2_amb if raw is None else float(raw)
            return {"type": "fixedValue", "value": FoamUniform(co2_in)}
        if btype in ("PressureOutletBC", "OpeningBC"):
            raw = getattr(bc, "co2_ppm", None)
            co2_in = co2_amb if raw is None else float(raw)
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(co2_in),
                "value": FoamUniform(co2_amb),
            }
        if btype == "RecirculationBC":
            if str(getattr(bc, "role", "supply")) == "supply":
                filt = float(getattr(bc, "filtration_efficiency", 0.0))
                pair_patch = str(getattr(bc, "pair_patch", "recirc_pair"))
                co2_sup = max(0.0, co2_amb * (1.0 - filt))
                return {
                    "__raw_meta": FoamRaw(
                        f"// RecirculationBC pair_patch={pair_patch} filtration_efficiency={filt:g}"
                    ),
                    "type": "fixedValue",
                    "value": FoamUniform(co2_sup),
                }
            return {"type": "zeroGradient"}
        return {"type": "zeroGradient"}

    # ---- Turbulence k ----
    if field_name == "k":
        if btype in ("WallBC", "CoupledThermalBC"):
            return {"type": "kqRWallFunction", "value": FoamUniform(refs["k"])}
        if btype == "VelocityInletBC":
            v = _vec_tuple(getattr(bc, "velocity", (1.0, 0.0, 0.0)))
            k_in, _, _ = _compute_inlet_turbulence(
                _vec_mag(v),
                float(getattr(bc, "turbulence_intensity", 0.05)),
                float(getattr(bc, "mixing_length", 0.1)),
            )
            return {"type": "fixedValue", "value": FoamUniform(k_in)}
        if btype == "HumanRespirationBC":
            b_rate = float(getattr(bc, "breathing_rate_l_min", 8.0))
            m_area = max(float(getattr(bc, "mouth_area_m2", 0.0002)), 1e-9)
            speed = float(getattr(bc, "mean_jet_speed_m_s", (b_rate / 60000.0) / m_area))
            k_in, _, _ = _compute_inlet_turbulence(speed, 0.10, max(math.sqrt(m_area), 0.01))
            return {"type": "fixedValue", "value": FoamUniform(k_in)}
        if btype == "RecirculationBC":
            if str(getattr(bc, "role", "supply")) == "supply":
                area = max(float(getattr(bc, "area_m2", 0.1)), 1e-9)
                spd = float(getattr(bc, "flow_rate_m3_s", 0.15)) / area
                k_in, _, _ = _compute_inlet_turbulence(
                    spd,
                    float(getattr(bc, "turbulence_intensity", 0.08)),
                    max(0.1 * math.sqrt(area), 0.02),
                )
                return {"type": "fixedValue", "value": FoamUniform(k_in)}
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(refs["k"]),
                "value": FoamUniform(refs["k"]),
            }
        if btype == "ABLInletBC":
            fdir = _normalize(_vec_tuple(getattr(bc, "flow_direction", (1.0, 0.0, 0.0))))
            zdir = _normalize(_vec_tuple(getattr(bc, "z_direction", (0.0, 0.0, 1.0))), (0.0, 0.0, 1.0))
            return {
                "type": "atmBoundaryLayerInletK",
                "flowDir": fdir,
                "zDir": zdir,
                "Uref": float(getattr(bc, "reference_velocity", 5.0)),
                "Zref": float(getattr(bc, "reference_height", 10.0)),
                "z0": FoamUniform(float(getattr(bc, "roughness_z0", 0.1))),
                "zGround": FoamUniform(float(getattr(bc, "ground_z", 0.0))),
                "value": FoamUniform(refs["k"]),
            }
        if btype in ("PressureOutletBC", "OpeningBC"):
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(refs["k"]),
                "value": FoamUniform(refs["k"]),
            }
        return {"type": "zeroGradient"}

    # ---- Turbulence epsilon ----
    if field_name == "epsilon":
        if btype in ("WallBC", "CoupledThermalBC"):
            return {"type": "epsilonWallFunction", "value": FoamUniform(refs["epsilon"])}
        if btype == "VelocityInletBC":
            v = _vec_tuple(getattr(bc, "velocity", (1.0, 0.0, 0.0)))
            _, eps_in, _ = _compute_inlet_turbulence(
                _vec_mag(v),
                float(getattr(bc, "turbulence_intensity", 0.05)),
                float(getattr(bc, "mixing_length", 0.1)),
            )
            return {"type": "fixedValue", "value": FoamUniform(eps_in)}
        if btype == "HumanRespirationBC":
            b_rate = float(getattr(bc, "breathing_rate_l_min", 8.0))
            m_area = max(float(getattr(bc, "mouth_area_m2", 0.0002)), 1e-9)
            speed = float(getattr(bc, "mean_jet_speed_m_s", (b_rate / 60000.0) / m_area))
            _, eps_in, _ = _compute_inlet_turbulence(speed, 0.10, max(math.sqrt(m_area), 0.01))
            return {"type": "fixedValue", "value": FoamUniform(eps_in)}
        if btype == "RecirculationBC":
            if str(getattr(bc, "role", "supply")) == "supply":
                area = max(float(getattr(bc, "area_m2", 0.1)), 1e-9)
                spd = float(getattr(bc, "flow_rate_m3_s", 0.15)) / area
                _, eps_in, _ = _compute_inlet_turbulence(
                    spd,
                    float(getattr(bc, "turbulence_intensity", 0.08)),
                    max(0.1 * math.sqrt(area), 0.02),
                )
                return {"type": "fixedValue", "value": FoamUniform(eps_in)}
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(refs["epsilon"]),
                "value": FoamUniform(refs["epsilon"]),
            }
        if btype == "ABLInletBC":
            fdir = _normalize(_vec_tuple(getattr(bc, "flow_direction", (1.0, 0.0, 0.0))))
            zdir = _normalize(_vec_tuple(getattr(bc, "z_direction", (0.0, 0.0, 1.0))), (0.0, 0.0, 1.0))
            return {
                "type": "atmBoundaryLayerInletEpsilon",
                "flowDir": fdir,
                "zDir": zdir,
                "Uref": float(getattr(bc, "reference_velocity", 5.0)),
                "Zref": float(getattr(bc, "reference_height", 10.0)),
                "z0": FoamUniform(float(getattr(bc, "roughness_z0", 0.1))),
                "zGround": FoamUniform(float(getattr(bc, "ground_z", 0.0))),
                "value": FoamUniform(refs["epsilon"]),
            }
        if btype in ("PressureOutletBC", "OpeningBC"):
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(refs["epsilon"]),
                "value": FoamUniform(refs["epsilon"]),
            }
        return {"type": "zeroGradient"}

    # ---- Turbulence omega ----
    if field_name == "omega":
        if btype in ("WallBC", "CoupledThermalBC"):
            return {"type": "omegaWallFunction", "value": FoamUniform(refs["omega"])}
        if btype == "VelocityInletBC":
            v = _vec_tuple(getattr(bc, "velocity", (1.0, 0.0, 0.0)))
            _, _, om_in = _compute_inlet_turbulence(
                _vec_mag(v),
                float(getattr(bc, "turbulence_intensity", 0.05)),
                float(getattr(bc, "mixing_length", 0.1)),
            )
            return {"type": "fixedValue", "value": FoamUniform(om_in)}
        if btype == "HumanRespirationBC":
            b_rate = float(getattr(bc, "breathing_rate_l_min", 8.0))
            m_area = max(float(getattr(bc, "mouth_area_m2", 0.0002)), 1e-9)
            speed = float(getattr(bc, "mean_jet_speed_m_s", (b_rate / 60000.0) / m_area))
            _, _, om_in = _compute_inlet_turbulence(speed, 0.10, max(math.sqrt(m_area), 0.01))
            return {"type": "fixedValue", "value": FoamUniform(om_in)}
        if btype == "RecirculationBC":
            if str(getattr(bc, "role", "supply")) == "supply":
                area = max(float(getattr(bc, "area_m2", 0.1)), 1e-9)
                spd = float(getattr(bc, "flow_rate_m3_s", 0.15)) / area
                _, _, om_in = _compute_inlet_turbulence(
                    spd,
                    float(getattr(bc, "turbulence_intensity", 0.08)),
                    max(0.1 * math.sqrt(area), 0.02),
                )
                return {"type": "fixedValue", "value": FoamUniform(om_in)}
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(refs["omega"]),
                "value": FoamUniform(refs["omega"]),
            }
        if btype == "ABLInletBC":
            if dialect.is_esi:
                fdir = _normalize(_vec_tuple(getattr(bc, "flow_direction", (1.0, 0.0, 0.0))))
                zdir = _normalize(_vec_tuple(getattr(bc, "z_direction", (0.0, 0.0, 1.0))), (0.0, 0.0, 1.0))
                return {
                    "type": "atmBoundaryLayerInletOmega",
                    "flowDir": fdir,
                    "zDir": zdir,
                    "Uref": float(getattr(bc, "reference_velocity", 5.0)),
                    "Zref": float(getattr(bc, "reference_height", 10.0)),
                    "z0": FoamUniform(float(getattr(bc, "roughness_z0", 0.1))),
                    "zGround": FoamUniform(float(getattr(bc, "ground_z", 0.0))),
                    "value": FoamUniform(refs["omega"]),
                }
            # Foundation v13 does not ship atmBoundaryLayerInletOmega; use consistent fixedValue
            return {"type": "fixedValue", "value": FoamUniform(refs["omega"])}
        if btype in ("PressureOutletBC", "OpeningBC"):
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(refs["omega"]),
                "value": FoamUniform(refs["omega"]),
            }
        return {"type": "zeroGradient"}

    # ---- SpalartAllmaras nuTilda ----
    if field_name == "nuTilda":
        if btype in ("WallBC", "CoupledThermalBC"):
            return {"type": "fixedValue", "value": FoamUniform(0.0)}
        if btype in ("VelocityInletBC", "ABLInletBC", "HumanRespirationBC"):
            return {"type": "fixedValue", "value": FoamUniform(refs["nuTilda"])}
        if btype == "RecirculationBC" and str(getattr(bc, "role", "supply")) == "supply":
            return {"type": "fixedValue", "value": FoamUniform(refs["nuTilda"])}
        return {
            "type": "inletOutlet",
            "inletValue": FoamUniform(refs["nuTilda"]),
            "value": FoamUniform(refs["nuTilda"]),
        }

    # ---- Turbulent viscosity nut ----
    if field_name == "nut":
        if btype == "WallBC":
            z0 = getattr(bc, "roughness_z0", None)
            ks = getattr(bc, "roughness_ks", None)
            if z0 is not None and float(z0) > 0.0:
                return {
                    "type": dialect.atm_nut_wall_function,
                    "z0": FoamUniform(float(z0)),
                    "value": FoamUniform(0.0),
                }
            if ks is not None and float(ks) > 0.0:
                return {
                    "type": "nutkRoughWallFunction",
                    "Ks": FoamUniform(float(ks)),
                    "Cs": FoamUniform(float(getattr(bc, "roughness_cs", 0.5))),
                    "value": FoamUniform(0.0),
                }
            return {"type": "nutkWallFunction", "value": FoamUniform(0.0)}
        if btype == "CoupledThermalBC":
            return {"type": "nutkWallFunction", "value": FoamUniform(0.0)}
        return {"type": "calculated", "value": FoamUniform(0.0)}

    # ---- Turbulent thermal diffusivity alphat ----
    if field_name == "alphat":
        if btype in ("WallBC", "CoupledThermalBC"):
            if compressible:
                # Foundation v13 buoyant tutorials use compressible::alphatWallFunction
                # (avoids powf64 SIGFPE in Jayatilleke P-function on coarse initial meshes)
                wf = (
                    "compressible::alphatWallFunction"
                    if dialect.is_foundation
                    else "compressible::alphatJayatillekeWallFunction"
                )
            else:
                wf = "alphatJayatillekeWallFunction"
            return {"type": wf, "Prt": 0.85, "value": FoamUniform(0.0)}
        return {"type": "calculated", "value": FoamUniform(0.0)}

    return {"type": "zeroGradient"}


def _build_field_file(
    field_name: str,
    model: Any,
    *,
    dialect: OpenFOAMDialect,
    compressible: bool,
    buoyant: bool,
    refs: Mapping[str, Any],
) -> FoamFile:
    dim_map: dict[str, tuple[str, FoamDimension, Any]] = {
        "U": ("volVectorField", DIM_VELOCITY, FoamUniform(refs["U"])),
        "p": (
            "volScalarField",
            DIM_PRESSURE if compressible else DIM_KINEMATIC_PRESSURE,
            FoamUniform(refs["p_abs"] if compressible else 0.0),
        ),
        "p_rgh": (
            "volScalarField",
            DIM_PRESSURE if compressible else DIM_KINEMATIC_PRESSURE,
            FoamUniform(refs["p_abs"] if compressible else 0.0),
        ),
        "T": ("volScalarField", DIM_TEMPERATURE, FoamUniform(refs["T"])),
        "w": ("volScalarField", DIM_DIMENSIONLESS, FoamUniform(refs["w"])),
        "CO2": ("volScalarField", DIM_DIMENSIONLESS, FoamUniform(refs.get("CO2", 420.0))),
        "k": ("volScalarField", DIM_TURBULENCE_K, FoamUniform(refs["k"])),
        "epsilon": ("volScalarField", DIM_TURBULENCE_EPSILON, FoamUniform(refs["epsilon"])),
        "omega": ("volScalarField", DIM_TURBULENCE_OMEGA, FoamUniform(refs["omega"])),
        "nuTilda": ("volScalarField", DIM_KINEMATIC_VISCOSITY, FoamUniform(refs["nuTilda"])),
        "nut": ("volScalarField", DIM_KINEMATIC_VISCOSITY, FoamUniform(0.0)),
        "alphat": (
            "volScalarField",
            DIM_THERMAL_DIFFUSIVITY_COMP if compressible else DIM_KINEMATIC_VISCOSITY,
            FoamUniform(0.0),
        ),
    }

    foam_class, dims, internal = dim_map[field_name]
    boundary_field: dict[str, Any] = {}
    for surf in getattr(model, "surfaces", []):
        sid = str(surf.identifier)
        entry = _patch_bc_for_field(
            field_name,
            getattr(surf, "boundary_condition", None),
            dialect=dialect,
            compressible=compressible,
            buoyant=buoyant,
            refs=refs,
            patch_name=sid,
        )
        s_props = getattr(surf, "properties", None)
        s_of = getattr(s_props, "_openfoam", None) if s_props is not None else None
        if s_of is not None:
            extra_bcs = getattr(s_of, "extra_field_bcs", None)
            if isinstance(extra_bcs, Mapping) and field_name in extra_bcs:
                override = extra_bcs[field_name]
                if isinstance(override, Mapping):
                    entry = dict(override)
        boundary_field[sid] = entry

    # Ensure every fallback blockMeshDict patch (inlet/outlet/ground/top/front/back/sides)
    # has a valid 0/ boundaryField entry so foamRun never fails with missing patchField.
    for fb_name, fb_bc in _fallback_block_patches(model, refs).items():
        if fb_name not in boundary_field:
            boundary_field[fb_name] = _patch_bc_for_field(
                field_name,
                fb_bc,
                dialect=dialect,
                compressible=compressible,
                buoyant=buoyant,
                refs=refs,
                patch_name=fb_name,
            )

    data: dict[str, Any] = {
        "dimensions": dims,
        "internalField": internal,
        "boundaryField": boundary_field,
    }
    return dialect.make_file(field_name, data, foam_class=foam_class, location="0")


# ---------------------------------------------------------------------------
# system/ dictionaries (controlDict, fvSchemes, fvSolution)
# ---------------------------------------------------------------------------

def build_control_dict(
    model: Any,
    dispatch: SolverDispatch,
    *,
    dialect: OpenFOAMDialect,
    has_co2: bool = False,
) -> FoamFile:
    """Build ``system/controlDict`` (strictly WITHOUT pre-run ``probes``)."""
    ss = getattr(model, "solver_settings", None)
    end_time = float(getattr(ss, "end_time", 500)) if ss else 500
    delta_t = float(getattr(ss, "delta_t", 1)) if ss else 1
    write_interval = float(getattr(ss, "write_interval", 100)) if ss else 100

    # Format integer-like times cleanly
    def _clean_t(v: float) -> Union[int, float]:
        return int(v) if float(v).is_integer() else v

    data: dict[str, Any] = {
        dispatch.control_dict_key: dispatch.control_dict_value,
        "startFrom": "startTime",
        "startTime": 0,
        "stopAt": "endTime",
        "endTime": _clean_t(end_time),
        "deltaT": _clean_t(delta_t),
        "writeControl": "timeStep" if dispatch.steady else "adjustableRunTime",
        "writeInterval": _clean_t(write_interval),
        "purgeWrite": getattr(ss, "purge_write", 0),
        "writeFormat": "ascii",
        "writePrecision": 6,
        "writeCompression": "off",
        "timeFormat": "general",
        "timePrecision": 6,
        "runTimeModifiable": True,
    }
    if not dispatch.steady:
        data["adjustTimeStep"] = True
        data["maxCo"] = 1.0
    if getattr(ss, "schemes_preset", None) == "laminar_central":
        if (dispatch.compressible or dispatch.buoyant or has_co2 or
                type(ss.turbulence_model).__name__ != "Laminar"):
            raise ValueError("Central laminar schemes require isothermal incompressible flow.")
        data.update(writePrecision=10, timePrecision=10)
        if not dispatch.steady:
            steps = write_interval / delta_t
            if steps < 1 or not math.isclose(steps, round(steps), abs_tol=1.e-9):
                raise ValueError("A fixed-step write interval must be a multiple of delta_t.")
            data.pop("maxCo")
            data.update(adjustTimeStep=False, writeControl="timeStep", writeInterval=round(steps))

    forces = getattr(ss, "force_coefficients", None)
    if forces is not None:
        if dispatch.buoyant or dispatch.compressible:
            raise ValueError("Integrated forces currently support isothermal incompressible flow.")
        names = {s.identifier for s in _active_mesh_surfaces(model)}
        missing = set(forces.patches) - names
        if missing:
            raise ValueError("Missing force patches: " + ", ".join(sorted(missing)))
        drag = forces.velocity.normalize()
        data["functions"] = {"forceCoeffs": {
            "type": "forceCoeffs", "libs": FoamList([FoamQuoted("libforces.so")]),
            "patches": FoamList(forces.patches), "rho": "rhoInf",
            "rhoInf": ss.fluid_properties.density,
            "liftDir": tuple(forces.lift), "dragDir": tuple(drag),
            "pitchAxis": tuple(drag.cross(forces.lift)), "CofR": forces.origin,
            "lRef": forces.length, "magUInf": forces.velocity.magnitude,
            "Aref": forces.area, "writeControl": "timeStep", "writeInterval": 1,
        }}

    # OpenFOAM requires libatmosphericModels.so whenever ABL inlet or atm rough-wall BCs are used
    needs_atm_lib = any(
        type(getattr(s, "boundary_condition", None)).__name__ == "ABLInletBC"
        or (
            type(getattr(s, "boundary_condition", None)).__name__ == "WallBC"
            and (getattr(getattr(s, "boundary_condition", None), "roughness_z0", None) or 0.0) > 0.0
        )
        for s in getattr(model, "surfaces", [])
    )
    if needs_atm_lib:
        data["libs"] = FoamList([FoamQuoted("libatmosphericModels.so")])

    # Include any extra model.properties.openfoam controlDict overrides
    props = getattr(model, "properties", None)
    of_props = getattr(props, "_openfoam", None) if props is not None else None
    if of_props is not None:
        extra = getattr(of_props, "extra_control_dict", None)
        if isinstance(extra, Mapping):
            data.update(extra)

    if has_co2 and dialect.is_esi:
        data["__include_functions"] = FoamInclude("functions")

    return dialect.make_file("controlDict", data, location="system")


def build_fv_schemes(
    model: Any,
    dispatch: SolverDispatch,
    *,
    dialect: OpenFOAMDialect,
    has_humidity: bool = False,
    has_co2: bool = False,
) -> FoamFile:
    """Build ``system/fvSchemes`` for steady/transient, incompressible/compressible flows."""
    ss = getattr(model, "solver_settings", None)
    preset = str(getattr(ss, "schemes_preset", "standard_second_order")) if ss else "standard_second_order"
    steady = dispatch.steady

    if preset == "laminar_central":
        div_u = div_scalar = "Gauss linear"
        lap_scheme = "Gauss linear corrected"
        sn_grad = "corrected"
    elif preset == "robust_first_order":
        div_u = "bounded Gauss upwind" if steady else "Gauss upwind"
        div_scalar = "bounded Gauss upwind" if steady else "Gauss upwind"
        lap_scheme = "Gauss linear limited corrected 0.5"
        sn_grad = "limited corrected 0.5"
    elif preset == "high_accuracy_les":
        div_u = "Gauss LUST grad(U)"
        div_scalar = "Gauss limitedLinear 1"
        lap_scheme = "Gauss linear corrected"
        sn_grad = "corrected"
    else:
        div_u = "bounded Gauss linearUpwind grad(U)" if steady else "Gauss linearUpwind grad(U)"
        div_scalar = "bounded Gauss upwind" if steady else "Gauss limitedLinear 1"
        lap_scheme = "Gauss linear limited corrected 0.5"
        sn_grad = "limited corrected 0.5"

    div_schemes: dict[str, Any] = {
        "default": "none",
        "div(phi,U)": div_u,
        "div(phi,k)": div_scalar,
        "div(phi,epsilon)": div_scalar,
        "div(phi,omega)": div_scalar,
        "div(phi,nuTilda)": div_scalar,
    }

    if dispatch.compressible:
        div_schemes["div(phi,h)"] = div_scalar
        div_schemes["div(phi,e)"] = div_scalar
        div_schemes["div(phi,K)"] = "bounded Gauss upwind" if steady else "Gauss linear"
        div_schemes["div(phi,Ekp)"] = div_scalar
        div_schemes["div(((rho*nuEff)*dev2(T(grad(U)))))"] = "Gauss linear"
    else:
        div_schemes["div((nuEff*dev2(T(grad(U)))))"] = "Gauss linear"
        if dispatch.buoyant:
            div_schemes["div(phi,T)"] = div_scalar

    if has_humidity:
        div_schemes["div(phi,w)"] = div_scalar
    if has_co2:
        div_schemes["div(phi,CO2)"] = div_scalar

    laplacian_schemes: dict[str, Any] = {"default": lap_scheme}
    if has_co2:
        laplacian_schemes["laplacian(DCO2,CO2)"] = lap_scheme
        if dispatch.compressible:
            laplacian_schemes["laplacian((rho*DCO2),CO2)"] = lap_scheme

    data: dict[str, Any] = {
        "ddtSchemes": {"default": "steadyState" if steady else "Euler"},
        "gradSchemes": {
            "default": "Gauss linear",
            "grad(U)": "cellLimited Gauss linear 1",
        },
        "divSchemes": div_schemes,
        "laplacianSchemes": laplacian_schemes,
        "interpolationSchemes": {"default": "linear"},
        "snGradSchemes": {"default": sn_grad},
        "wallDist": {"method": "meshWave"},
    }
    if preset == "laminar_central":
        data["gradSchemes"].pop("grad(U)")
        if not steady:
            data["ddtSchemes"]["default"] = "backward"
    props = getattr(model, "properties", None)
    of_props = getattr(props, "_openfoam", None) if props is not None else None
    if of_props is not None:
        extra_schemes = getattr(of_props, "extra_fv_schemes", None)
        if isinstance(extra_schemes, Mapping):
            for k, v in extra_schemes.items():
                if isinstance(v, Mapping) and isinstance(data.get(k), dict):
                    data[k].update(v)
                else:
                    data[k] = v
    return dialect.make_file("fvSchemes", data, location="system")


def build_fv_solution(
    model: Any,
    dispatch: SolverDispatch,
    *,
    dialect: OpenFOAMDialect,
    has_humidity: bool = False,
    has_co2: bool = False,
) -> FoamFile:
    """Build ``system/fvSolution`` with SIMPLE or PIMPLE controls and residual targets."""
    ss = getattr(model, "solver_settings", None)
    n_non_ortho = int(getattr(ss, "n_non_orthogonal_correctors", 1)) if ss else 1
    res_ctrl_in = dict(getattr(ss, "residual_controls", {}) or {}) if ss else {}
    relax_in = dict(getattr(ss, "relaxation_factors", {}) or {}) if ss else {}

    p_field = "p_rgh" if dispatch.buoyant else "p"
    if dispatch.buoyant:
        p_solver_entry: dict[str, Any] = {
            "solver": "PCG",
            "preconditioner": "DIC",
            "tolerance": 1e-6,
            "relTol": 0.01,
        }
    else:
        p_solver_entry = {
            "solver": "GAMG",
            "tolerance": 1e-6,
            "relTol": 0.1 if dispatch.steady else 0.01,
            "smoother": "GaussSeidel",
        }
    solvers: dict[str, Any] = {
        p_field: p_solver_entry,
        "pcorr": {
            "solver": "GAMG",
            "tolerance": 1e-6,
            "relTol": 0,
            "smoother": "GaussSeidel",
        },
        "(U|k|epsilon|omega|nuTilda)": {
            "solver": "smoothSolver",
            "smoother": "symGaussSeidel",
            "tolerance": 1e-6,
            "relTol": 0.1,
        },
    }
    if dispatch.buoyant or dispatch.compressible:
        solvers["(h|e|T)"] = {
            "solver": "smoothSolver",
            "smoother": "symGaussSeidel",
            "tolerance": 1e-6,
            "relTol": 0.1,
        }
    if has_humidity:
        solvers["w"] = {
            "solver": "smoothSolver",
            "smoother": "symGaussSeidel",
            "tolerance": 1e-6,
            "relTol": 0.1,
        }
    if has_co2:
        solvers["CO2"] = {
            "solver": "PBiCGStab",
            "preconditioner": "DILU",
            "tolerance": 1e-6,
            "relTol": 0.01 if dispatch.steady else 0,
        }
    if not dispatch.steady:
        p_final = dict(p_solver_entry)
        p_final["relTol"] = 0
        solvers[f"{p_field}Final"] = p_final
        solvers["(U|k|epsilon|omega|nuTilda|h|e|T|w)Final"] = {
            "solver": "smoothSolver",
            "smoother": "symGaussSeidel",
            "tolerance": 1e-6,
            "relTol": 0,
        }
        if has_co2:
            solvers["CO2Final"] = {
                "solver": "PBiCGStab",
                "preconditioner": "DILU",
                "tolerance": 1e-6,
                "relTol": 0,
            }

    # Check if any active mesh patch (or fallback blockMesh patch) fixes pressure;
    # if not, set pRefCell/pRefValue.
    def _fixes_pressure(bc_obj: Any) -> bool:
        bt = type(bc_obj).__name__ if bc_obj is not None else ""
        if bt in ("PressureOutletBC", "OpeningBC"):
            return True
        if bt == "RecirculationBC" and str(getattr(bc_obj, "role", "supply")) == "return":
            return True
        return False

    has_fixed_p = any(
        _fixes_pressure(getattr(s, "boundary_condition", None))
        for s in _active_mesh_surfaces(model)
    ) or any(
        _fixes_pressure(fb_bc)
        for fb_bc in _fallback_block_patches(model, _infer_reference_conditions(model)).values()
    )

    # OpenFOAM Foundation v13 `fluid` / `isothermalFluid` / `multicomponentFluid` / `urbanMicroclimate`
    # always read the PIMPLE dictionary (operating in SIMPLE mode when steadyState).
    uses_pimple_dict = (not dispatch.steady) or (
        dialect.is_foundation
        and dispatch.control_dict_value
        in ("fluid", "isothermalFluid", "multicomponentFluid", "urbanMicroclimate")
    )
    algo_name = "PIMPLE" if uses_pimple_dict else "SIMPLE"
    residual_control: dict[str, Any] = {
        p_field: float(res_ctrl_in.get(p_field, res_ctrl_in.get("p", 1e-4))),
        "U": float(res_ctrl_in.get("U", 1e-4)),
        "(k|epsilon|omega|nuTilda)": float(res_ctrl_in.get("k", 1e-4)),
    }
    if dispatch.buoyant or dispatch.compressible:
        residual_control["(h|e|T)"] = float(res_ctrl_in.get("T", res_ctrl_in.get("h", 1e-4)))
    if has_humidity:
        residual_control["w"] = float(res_ctrl_in.get("w", 1e-4))
    if has_co2:
        residual_control["CO2"] = float(res_ctrl_in.get("CO2", 1e-4))

    algo_block: dict[str, Any] = {
        "nNonOrthogonalCorrectors": n_non_ortho,
        "residualControl": residual_control,
    }
    if dispatch.buoyant and uses_pimple_dict:
        algo_block["momentumPredictor"] = False
    else:
        algo_block["consistent"] = True
    if not dispatch.steady:
        algo_block["nOuterCorrectors"] = 2
        algo_block["nCorrectors"] = 2
    if not has_fixed_p:
        algo_block["pRefCell"] = 0
        algo_block["pRefValue"] = (
            float(getattr(getattr(ss, "fluid_properties", None), "reference_pressure", 101325.0))
            if dispatch.compressible
            else 0
        )

    fields_relax: dict[str, Any] = {
        p_field: float(relax_in.get(p_field, relax_in.get("p", 0.7 if dispatch.buoyant else 0.3))),
    }
    if dispatch.compressible:
        fields_relax["rho"] = float(relax_in.get("rho", 1.0 if dispatch.buoyant else 0.5))

    default_u_rel = 0.3 if dispatch.buoyant else 0.7
    default_h_rel = 0.3 if dispatch.buoyant else 0.7
    eq_relax: dict[str, Any] = {
        "U": float(relax_in.get("U", default_u_rel)),
        "(k|epsilon|omega|nuTilda)": float(relax_in.get("k", 0.7)),
    }
    if dispatch.buoyant or dispatch.compressible:
        eq_relax["(h|e|T)"] = float(relax_in.get("h", relax_in.get("T", default_h_rel)))
    if has_humidity:
        eq_relax["w"] = float(relax_in.get("w", 0.7))
    if has_co2:
        eq_relax["CO2"] = float(relax_in.get("CO2", 0.7))

    data: dict[str, Any] = {
        "solvers": solvers,
        algo_name: algo_block,
        "relaxationFactors": {
            "fields": fields_relax,
            "equations": eq_relax,
        },
    }
    if getattr(ss, "schemes_preset", None) == "laminar_central":
        p_cfg = dict(solver="GAMG", smoother="GaussSeidel", tolerance=1e-8, relTol=0.05)
        u_cfg = dict(solver="smoothSolver", smoother="symGaussSeidel", tolerance=1e-9,
                     relTol=0.05 if dispatch.steady else 0)
        solvers.clear()
        solvers.update(p=p_cfg, pFinal=dict(p_cfg, relTol=0), U=u_cfg, UFinal=dict(u_cfg, relTol=0))
        algo_block.pop("consistent", None)
        if dispatch.steady:
            residual_control.pop("(k|epsilon|omega|nuTilda)", None)
            eq_relax.pop("(k|epsilon|omega|nuTilda)", None)
        else:
            algo_block.pop("residualControl", None)
            data.pop("relaxationFactors")
    if getattr(ss, "init_with_potential_foam", False) or not (dispatch.buoyant or dispatch.compressible):
        # The CLI can also enable potential initialization on an existing
        # incompressible case. Phi is the scalar velocity potential, not phi.
        solvers["Phi"] = {"solver": "PCG", "preconditioner": "DIC", "tolerance": 1e-7, "relTol": 0}
        data["potentialFlow"] = {"nNonOrthogonalCorrectors": n_non_ortho,
                                 "PhiRefCell": 0, "PhiRefValue": 0}
    apply_linear_tolerance(solvers, getattr(ss, "linear_tolerance", None))
    props = getattr(model, "properties", None)
    of_props = getattr(props, "_openfoam", None) if props is not None else None
    if of_props is not None:
        extra_sol = getattr(of_props, "extra_fv_solution", None)
        if isinstance(extra_sol, Mapping):
            for k, v in extra_sol.items():
                if isinstance(v, Mapping) and isinstance(data.get(k), dict):
                    data[k].update(v)
                else:
                    data[k] = v
    return dialect.make_file("fvSolution", data, location="system")


# ---------------------------------------------------------------------------
# Main case writer & solver runner
# ---------------------------------------------------------------------------

def write_openfoam_case(
    model: Any,
    case_dir: Union[str, Path],
    *,
    dialect: OpenFOAMDialect | str | None = None,
    write_mesh_files: bool = True,
) -> Path:
    """Translate a ``butterfly.Model`` into a complete OpenFOAM case directory.

    Generates ``0/``, ``constant/``, and ``system/`` matching Foundation v13
    (default) or ESI v2406/v2412.
    """
    ss = getattr(model, "solver_settings", None)
    ms = getattr(model, "mesh_settings", None)

    # Resolve dialect (explicit arg > explicit model.properties.openfoam > solver_settings > OF13)
    dl = resolve_model_dialect(model, dialect)

    solver_name = str(getattr(ss, "solver", "incompressibleFluid")) if ss else "incompressibleFluid"
    steady = bool(getattr(ss, "steady", True)) if ss else True
    fp = getattr(ss, "fluid_properties", None) if ss else None
    buoyancy_model = str(getattr(fp, "buoyancy_model", "none")) if fp else "none"
    buoyant = buoyancy_model.lower() not in ("none", "") or "buoyant" in solver_name.lower() or solver_name.lower() in ("fluid", "urbanmicroclimate", "urbanmicroclimatefoam")
    compressible = buoyancy_model.lower() in ("perfectgas", "incompressibleperfectgas")

    dispatch = dl.resolve_solver(
        solver_name, steady=steady, buoyant=buoyant, compressible=compressible
    )
    has_humidity = (
        str(getattr(model, "study_type", "")).lower() == "umcf"
        or dispatch.control_dict_value.lower() in ("urbanmicroclimate", "urbanmicroclimatefoam")
    )
    has_co2 = _has_co2_transport(model)

    case_path = Path(case_dir)
    (case_path / "0").mkdir(parents=True, exist_ok=True)
    (case_path / "constant").mkdir(parents=True, exist_ok=True)
    (case_path / "system").mkdir(parents=True, exist_ok=True)

    # 1. Meshing dictionaries & STL
    if write_mesh_files:
        write_meshing_files(model, case_path, dialect=dl)

    # 2. Turbulence & fluid properties in constant/
    turb = getattr(ss, "turbulence_model", None) if ss else None
    regime, turb_model_name, turb_fields = _infer_turbulence_fields(turb)
    turb_rel, turb_file = dl.build_turbulence_dict(
        regime=regime,
        model=turb_model_name,
        delta=str(getattr(turb, "delta", "cubeRootVol")) if turb else "cubeRootVol",
        nut_max_coeff=getattr(turb, "nut_max_coeff", None),
    )
    turb_file.write(case_path / turb_rel)

    nu = float(getattr(fp, "kinematic_viscosity", 1.5e-5)) if fp else 1.5e-5
    if dispatch.compressible:
        bm_lower = buoyancy_model.lower()
        if bm_lower == "boussinesq":
            eos = "Boussinesq"
        elif bm_lower == "perfectgas":
            eos = "perfectGas"
        else:
            eos = "incompressiblePerfectGas"
        thermo_rel, thermo_file = dl.build_thermophysical_properties(
            mol_weight=float(getattr(fp, "molecular_weight", 28.96)) if fp else 28.96,
            cp=float(getattr(fp, "specific_heat_cp", 1005.0)) if fp else 1005.0,
            mu=float(getattr(fp, "dynamic_viscosity", 1.82e-5)) if fp else 1.82e-5,
            prandtl=float(getattr(fp, "prandtl", 0.71)) if fp else 0.71,
            p_ref=float(getattr(fp, "reference_pressure", 101325.0)) if fp else 101325.0,
            rho0=float(getattr(fp, "density", 1.225)) if fp else 1.225,
            t0=float(getattr(fp, "reference_temperature_k", 293.15)) if fp else 293.15,
            beta=float(getattr(fp, "thermal_expansion_beta", 3.3e-3)) if fp else 3.3e-3,
            equation_of_state=eos,
        )
        thermo_file.write(case_path / thermo_rel)
    else:
        props_rel, props_file = dl.build_incompressible_properties(
            kinematic_viscosity=nu,
            boussinesq=(dispatch.buoyant and not dispatch.compressible),
            beta=float(getattr(fp, "thermal_expansion_beta", 3.33e-3)) if fp else 3.33e-3,
            t_ref=float(getattr(fp, "reference_temperature_k", 293.15)) if fp else 293.15,
            prandtl=float(getattr(fp, "prandtl", 0.71)) if fp else 0.71,
            prandtl_t=float(getattr(fp, "turbulent_prandtl", 0.85)) if fp else 0.85,
        )
        props_file.write(case_path / props_rel)

    if dispatch.buoyant:
        g_vec = _vec_tuple(getattr(fp, "gravity", (0.0, 0.0, -9.81)) if fp else None, (0.0, 0.0, -9.81))
        g_rel, g_file = dl.build_gravity_file(g_vec)
        g_file.write(case_path / g_rel)

    if dispatch.control_dict_value == "multicomponentFluid":
        chem_rel, chem_file = dl.build_chemistry_properties(chemistry=False)
        chem_file.write(case_path / chem_rel)

    # 3. 0/ field files
    refs = _infer_reference_conditions(model)
    fields_to_write: list[str] = ["U", "p"]
    if dispatch.buoyant:
        fields_to_write.extend(["p_rgh", "T", "alphat"])
    if has_humidity:
        fields_to_write.append("w")
    if has_co2:
        fields_to_write.append("CO2")
    fields_to_write.extend(turb_fields)

    for fname in fields_to_write:
        ff = _build_field_file(
            fname,
            model,
            dialect=dl,
            compressible=dispatch.compressible,
            buoyant=dispatch.buoyant,
            refs=refs,
        )
        ff.write(case_path / "0" / fname)

    # 4. system/ dictionaries (controlDict, fvSchemes, fvSolution, functions, fvConstraints, decomposeParDict)
    build_control_dict(model, dispatch, dialect=dl, has_co2=has_co2).write(
        case_path / "system" / "controlDict"
    )
    build_fv_schemes(
        model, dispatch, dialect=dl, has_humidity=has_humidity, has_co2=has_co2
    ).write(case_path / "system" / "fvSchemes")
    build_fv_solution(
        model, dispatch, dialect=dl, has_humidity=has_humidity, has_co2=has_co2
    ).write(case_path / "system" / "fvSolution")

    if has_co2:
        co2_diff = float(getattr(ss, "co2_diffusivity", 1.6e-5)) if ss is not None else 1.6e-5
        fn_rel, fn_file = dl.build_scalar_transport_functions("CO2", diffusivity=co2_diff)
        fn_file.write(case_path / fn_rel)

    if dispatch.compressible:
        fvc_rel, fvc_file = dl.build_fv_constraints(limit_temperature=(200.0, 450.0))
        fvc_file.write(case_path / fvc_rel)

    n_procs = max(
        int(getattr(ss, "n_processors", 1)) if ss else 1,
        int(getattr(ms, "n_processors", 1)) if ms else 1,
    )
    if n_procs > 1:
        build_decompose_par_dict(n_procs, dialect=dl).write(
            case_path / "system" / "decomposeParDict"
        )

    return case_path


def run_solver(
    case_dir: Union[str, Path],
    *,
    solver: str = "incompressibleFluid",
    steady: bool = True,
    buoyant: bool = False,
    compressible: bool = False,
    n_processors: int = 1,
    init_with_potential_foam: bool = False,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    config: WSLConfig | None = None,
    cleanup_staged: bool = True,
    stream_callback: Callable[[str], None] | None = None,
    timeout: float | None = None,
    monitor: ExecutionMonitor | None = None,
) -> tuple[CommandResult, dict[str, list[float]]]:
    """Execute the OpenFOAM solver in WSL2 (staged to Linux ext4 if enabled).

    Returns ``(command_result, residuals_dict)``.
    """
    dl = get_dialect(dialect)
    cfg = config or WSLConfig()
    win_case = Path(case_dir).resolve()
    dispatch = dl.resolve_solver(
        solver, steady=steady, buoyant=buoyant, compressible=compressible
    )
    cmd_str = " ".join(dispatch.command)

    if monitor is not None:
        stages: list[StageInfo] = []
        if init_with_potential_foam:
            stages.append(StageInfo("potentialFoam", "potentialFoam"))
        if n_processors > 1:
            stages.append(StageInfo("decomposePar", "decomposePar"))
        stages.append(StageInfo("solver", dispatch.command[0], is_solver=True))
        if n_processors > 1:
            stages.append(StageInfo("reconstructPar", "reconstructPar"))
        if cfg.stage_to_linux:
            stages.append(StageInfo("sync", "WSL2 Sync"))
        monitor.configure_stages(stages)

    cmd_kw = monitor_command_kwargs(monitor, stream_callback)
    stage_kw = monitor_stage_kwargs(monitor, cfg)

    res: CommandResult | None = None
    with staged_case(win_case, config=cfg, sync_back=True, cleanup=cleanup_staged, **stage_kw) as run_dir:
        if init_with_potential_foam:
            if monitor is not None:
                monitor.mark_stage_start("potentialFoam")
            pf_cmd = "potentialFoam -initialiseUBCs -writePhi"
            try:
                pf_res = run_command(
                    pf_cmd,
                    cwd=run_dir,
                    config=cfg,
                    log_file=win_case / "log.potentialFoam",
                    timeout=timeout,
                    check=True,
                    **cmd_kw,
                )
            except Exception:
                if monitor is not None:
                    monitor.mark_stage_failed("potentialFoam")
                raise
            if monitor is not None:
                monitor.mark_stage_done("potentialFoam")
                if monitor.should_stop_after("potentialFoam"):
                    res = CommandResult(
                        command=pf_cmd,
                        returncode=0,
                        stdout=pf_res.stdout,
                        stderr=pf_res.stderr,
                        duration_seconds=pf_res.duration_seconds,
                        stage_stopped=True,
                        stopped_after_stage="potentialFoam",
                    )

        if res is None:
            if n_processors > 1:
                if monitor is not None:
                    monitor.mark_stage_start("decomposePar")
                try:
                    dp_res = run_command(
                        "decomposePar -force",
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
                        stdout=dp_res.stdout,
                        stderr=dp_res.stderr,
                        duration_seconds=dp_res.duration_seconds,
                        stage_stopped=True,
                        stopped_after_stage="decomposePar",
                    )
                else:
                    if monitor is not None:
                        monitor.mark_stage_start("solver", is_solver=True)
                    try:
                        res = run_command(
                            f"mpirun -np {int(n_processors)} {cmd_str} -parallel",
                            cwd=run_dir,
                            config=cfg,
                            log_file=win_case / f"log.{dispatch.command[0]}",
                            timeout=timeout,
                            check=True,
                            **cmd_kw,
                        )
                        if monitor is not None:
                            monitor.finalize_solver_result(res)
                            monitor.mark_stage_done("solver")
                    except Exception:
                        if monitor is not None:
                            monitor.mark_stage_failed("solver")
                        raise

                    # Always reconstructPar -latestTime after clean exit (including writeNow!)
                    if monitor is not None:
                        monitor.mark_stage_start("reconstructPar")
                    try:
                        run_command(
                            "reconstructPar -latestTime",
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
            else:
                if monitor is not None:
                    monitor.mark_stage_start("solver", is_solver=True)
                try:
                    res = run_command(
                        cmd_str,
                        cwd=run_dir,
                        config=cfg,
                        log_file=win_case / f"log.{dispatch.command[0]}",
                        timeout=timeout,
                        check=True,
                        **cmd_kw,
                    )
                    if monitor is not None:
                        monitor.finalize_solver_result(res)
                        monitor.mark_stage_done("solver")
                except Exception:
                    if monitor is not None:
                        monitor.mark_stage_failed("solver")
                    raise

    assert res is not None
    residuals = parse_residuals(res.stdout) if not res.stage_stopped else {}
    return res, residuals
