"""OpenFOAM Foundation v13 ``foamMultiRun`` multi-region case writer and runner.

Supports coupled multi-region simulations combining:
- ``fluid`` (compressible buoyant fluid) + ``solid`` (conjugate heat transfer)
- ``urbanMicroclimate`` (UMCF + solar/grass/water/vegetation/soil) + ``solid``
- ``multicomponentFluid`` (Carbonfly CO2/air multicomponent) + ``solid``

All model / region / material accessors are duck-typed (accepting either
``butterfly-core`` objects or plain Python ``dict`` structures).
"""
from __future__ import annotations

import math
from pathlib import Path
import re
from typing import Any, Callable, Mapping, Sequence, Union

from .checkmesh_parser import parse_check_mesh
from .dialect import OpenFOAMDialect, apply_linear_tolerance, get_dialect, resolve_model_dialect
from .foamfile import (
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
    FoamInclude,
    FoamList,
    FoamQuoted,
    FoamRaw,
    FoamUniform,
)
from .meshing import (
    _axis_grading_text,
    _match_box_patches,
    _surface_patch_type,
    _surfaces_bounds_m,
    build_decompose_par_dict,
    unit_scale_to_meters,
)
from .writer import (
    _compute_abl_turbulence,
    _compute_inlet_turbulence,
    _infer_turbulence_fields,
    _normalize,
    _patch_bc_for_field,
    _vec_mag,
    _vec_tuple,
)
from .monitor import (
    ExecutionMonitor,
    StageInfo,
    monitor_command_kwargs,
    monitor_stage_kwargs,
)
from .wsl import CommandResult, WSLConfig, parse_residuals, run_command, staged_case, written_time_directory


SUPPORTED_MULTIREGION_SOLVERS = (
    "solid",
    "fluid",
    "urbanMicroclimate",
    "multicomponentFluid",
)

_SOLVER_ALIASES: dict[str, str] = {
    "solid": "solid",
    "fluid": "fluid",
    "urbanmicroclimate": "urbanMicroclimate",
    "urbanmicroclimatefoam": "urbanMicroclimate",
    "umcf": "urbanMicroclimate",
    "multicomponentfluid": "multicomponentFluid",
    "multicomponent": "multicomponentFluid",
}

_DEFAULT_SPECIES_PROPS: dict[str, dict[str, Any]] = {
    "air": {
        "specie": {"molWeight": 28.97},
        "thermodynamics": {"Cp": 1005.0, "hf": 0},
        "transport": {"mu": 1.82e-5, "Pr": 0.71},
    },
    "CO2": {
        "specie": {"molWeight": 44.01},
        "thermodynamics": {"Cp": 846.0, "hf": 0},
        "transport": {"mu": 1.47e-5, "Pr": 0.77},
    },
    "N2": {
        "specie": {"molWeight": 28.013},
        "thermodynamics": {"Cp": 1040.0, "hf": 0},
        "transport": {"mu": 1.76e-5, "Pr": 0.71},
    },
    "O2": {
        "specie": {"molWeight": 31.999},
        "thermodynamics": {"Cp": 918.0, "hf": 0},
        "transport": {"mu": 2.04e-5, "Pr": 0.71},
    },
    "H2O": {
        "specie": {"molWeight": 18.015},
        "thermodynamics": {"Cp": 1864.0, "hf": 0},
        "transport": {"mu": 9.8e-6, "Pr": 0.99},
    },
}

_CO2_MOLAR_RATIO = 44.01 / 28.97


# ---------------------------------------------------------------------------
# Duck-typed accessors (supporting both objects and dicts)
# ---------------------------------------------------------------------------


def _get(obj: Any, *names: str, default: Any = None) -> Any:
    """Read the first present non-None field from a dict or object."""
    if obj is None:
        return default
    if isinstance(obj, Mapping):
        for name in names:
            if name in obj and obj[name] is not None:
                return obj[name]
        return default
    for name in names:
        val = getattr(obj, name, None)
        if val is not None:
            return val
    return default


def _get_raw(obj: Any, *names: str, default: Any = None) -> Any:
    """Read the first present field (even if False/0) from a dict or object."""
    if obj is None:
        return default
    if isinstance(obj, Mapping):
        for name in names:
            if name in obj:
                return obj[name]
        return default
    for name in names:
        if hasattr(obj, name):
            return getattr(obj, name)
    return default


def _pt3(pt: Any, scale: float = 1.0) -> tuple[float, float, float]:
    if isinstance(pt, Mapping):
        return (
            float(pt["x"]) * scale,
            float(pt["y"]) * scale,
            float(pt["z"]) * scale,
        )
    if hasattr(pt, "x"):
        return (float(pt.x) * scale, float(pt.y) * scale, float(pt.z) * scale)
    return (float(pt[0]) * scale, float(pt[1]) * scale, float(pt[2]) * scale)


def _box_bounds(
    box: Any, scale: float = 1.0
) -> tuple[tuple[float, float, float], tuple[float, float, float]] | None:
    if box is None:
        return None
    if isinstance(box, Mapping):
        lo = box.get("min", box.get("min_point"))
        hi = box.get("max", box.get("max_point"))
        if lo is None or hi is None:
            return None
        return _pt3(lo, scale), _pt3(hi, scale)
    if hasattr(box, "min_point") and hasattr(box, "max_point"):
        return _pt3(box.min_point, scale), _pt3(box.max_point, scale)
    if hasattr(box, "min") and hasattr(box, "max"):
        return _pt3(box.min, scale), _pt3(box.max, scale)
    if isinstance(box, Sequence) and len(box) == 2:
        return _pt3(box[0], scale), _pt3(box[1], scale)
    return None


def _fmt_num(val: float) -> str:
    if float(val) == 0.0:
        return "0"
    return f"{float(val):.12g}"


def _clean_time(val: float) -> Union[int, float]:
    f = float(val)
    return int(f) if f.is_integer() else f


def _normalize_region_solver(solver: Any) -> str:
    if solver is None:
        raise ValueError("RegionSpec is missing a solver name.")
    raw = str(solver).strip()
    mapped = _SOLVER_ALIASES.get(raw.lower())
    if mapped is None:
        raise ValueError(
            f"Unsupported multi-region solver {raw!r}. "
            f"Supported: {', '.join(SUPPORTED_MULTIREGION_SOLVERS)}"
        )
    return mapped


def _extract_multi_region(model: Any) -> tuple[Any, list[Any]]:
    """Extract ``(multi_region_settings, regions_list)`` from a model or dict."""
    ss = _get(model, "solver_settings")
    mr = _get(ss, "multi_region") if ss is not None else None
    if mr is None:
        mr = _get(model, "multi_region")
    if mr is None:
        raise ValueError(
            "Model does not define multi-region settings (expected "
            "model.solver_settings.multi_region with at least 2 regions)."
        )
    raw_regions = _get(mr, "regions", default=[])
    regions = list(raw_regions) if raw_regions is not None else []
    if len(regions) < 2:
        raise ValueError(
            f"Multi-region case requires at least 2 regions, got {len(regions)}."
        )
    seen: set[str] = set()
    for reg in regions:
        name = str(_get(reg, "name", "identifier", default="") or "").strip()
        if not name:
            raise ValueError("Every RegionSpec must define a non-empty 'name'.")
        if name in seen:
            raise ValueError(f"Duplicate multi-region name: {name!r}.")
        seen.add(name)
        _normalize_region_solver(_get(reg, "solver", "region_solver", "region_type"))
    return mr, regions


def _ppm_to_mass_fraction(ppm: float) -> float:
    return min(0.99, max(0.0, float(ppm) * 1e-6 * _CO2_MOLAR_RATIO))


# ---------------------------------------------------------------------------
# Combined bounding box, blockMeshDict, and createZonesDict
# ---------------------------------------------------------------------------


def _multiregion_bounds_m(
    model: Any, regions: Sequence[Any]
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """Compute combined SI-meter bounding box across block_mesh, regions, or surfaces."""
    scale = unit_scale_to_meters(_get(model, "units", default="Meters"))
    ms = _get(model, "mesh_settings")
    bm = _get(ms, "block_mesh") if ms is not None else None
    bm_min = _get(bm, "min_point", "min") if bm is not None else None
    bm_max = _get(bm, "max_point", "max") if bm is not None else None
    if bm_min is not None and bm_max is not None:
        return _pt3(bm_min, scale), _pt3(bm_max, scale)

    xs: list[float] = []
    ys: list[float] = []
    zs: list[float] = []
    for reg in regions:
        box = _box_bounds(_get(reg, "cell_zone_box", "bounding_box", "box"), scale)
        if box is not None:
            bmin, bmax = box
            xs.extend([bmin[0], bmax[0]])
            ys.extend([bmin[1], bmax[1]])
            zs.extend([bmin[2], bmax[2]])

    surf_bounds = _surfaces_bounds_m(model) if not isinstance(model, Mapping) else None
    if surf_bounds is not None:
        smin, smax = surf_bounds
        xs.extend([smin[0], smax[0]])
        ys.extend([smin[1], smax[1]])
        zs.extend([smin[2], smax[2]])

    if xs:
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))
    return (0.0, 0.0, 0.0), (10.0, 10.0, 10.0)


def build_multiregion_block_mesh_dict(
    model: Any,
    regions: Sequence[Any],
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> tuple[FoamFile, dict[str, tuple[str, str]]]:
    """Build root ``system/blockMeshDict`` spanning the union of all regions."""
    dl = get_dialect(dialect)
    scale = unit_scale_to_meters(_get(model, "units", default="Meters"))
    pmin, pmax = _multiregion_bounds_m(model, regions)
    x0, y0, z0 = pmin
    x1, y1, z1 = pmax

    ms = _get(model, "mesh_settings")
    bm = _get(ms, "block_mesh") if ms is not None else None
    n_cells = _get(bm, "resolved_n_cells", "n_cells")
    if n_cells is not None:
        nx, ny, nz = int(n_cells[0]), int(n_cells[1]), int(n_cells[2])
    else:
        cell_size = float(_get(bm, "cell_size", default=1.0)) * scale
        cell_size = max(cell_size, 1e-6)
        size_to_count = math.ceil if bm is not None else round
        nx = max(1, size_to_count((x1 - x0) / cell_size))
        ny = max(1, size_to_count((y1 - y0) / cell_size))
        nz = max(1, size_to_count((z1 - z0) / cell_size))

    grading = _get(bm, "grading", default=(1, 1, 1)) if bm is not None else (1, 1, 1)
    gx, gy, gz = map(_axis_grading_text, grading)

    default_patches: dict[str, tuple[str, str]] = {
        "minX": ("inlet", "patch"),
        "maxX": ("outlet", "patch"),
        "minY": ("front", "symmetry"),
        "maxY": ("back", "symmetry"),
        "minZ": ("ground", "wall"),
        "maxZ": ("top", "patch"),
    }
    if not isinstance(model, Mapping) and getattr(model, "surfaces", None):
        patches = dict(_match_box_patches(model, pmin, pmax, allow_box_fallback=False))
        # Also honor patch types of surfaces matched by identifier when geometry is absent
        by_name = {str(_get(s, "identifier", "name")): s for s in model.surfaces}
        for side, (pname, ptype) in list(patches.items()):
            if pname in by_name:
                surf = by_name[pname]
                if getattr(surf, "geometry", None) is None:
                    bc = _get(surf, "boundary_condition")
                    # WallBC(no_slip=False) is a slip boundary (valid on patch or wall); keep 'wall'
                    # only when no_slip=True or wall functions are needed, else use _surface_patch_type
                    patches[side] = (pname, _surface_patch_type(surf))
    else:
        patches = dict(default_patches)

    # Also honor explicit patch_map on mesh_settings.block_mesh if provided
    custom_map = _get(bm, "patch_map") if bm is not None else None
    if isinstance(custom_map, Mapping):
        for side, spec in custom_map.items():
            if side in patches and isinstance(spec, (tuple, list)) and len(spec) == 2:
                patches[side] = (str(spec[0]), str(spec[1]))

    vertices = [
        (x0, y0, z0),  # 0
        (x1, y0, z0),  # 1
        (x1, y1, z0),  # 2
        (x0, y1, z0),  # 3
        (x0, y0, z1),  # 4
        (x1, y0, z1),  # 5
        (x1, y1, z1),  # 6
        (x0, y1, z1),  # 7
    ]
    side_faces: dict[str, tuple[int, int, int, int]] = {
        "minX": (0, 4, 7, 3),
        "maxX": (1, 2, 6, 5),
        "minY": (0, 1, 5, 4),
        "maxY": (3, 7, 6, 2),
        "minZ": (0, 3, 2, 1),
        "maxZ": (4, 5, 6, 7),
    }

    grouped: dict[str, dict[str, Any]] = {}
    for side, face in side_faces.items():
        pname, ptype = patches[side]
        if pname not in grouped:
            grouped[pname] = {"type": ptype, "faces": []}
        grouped[pname]["faces"].append(face)

    boundary_entries: list[str] = []
    for pname, info in grouped.items():
        faces_str = "\n            ".join(
            f"({f[0]} {f[1]} {f[2]} {f[3]})" for f in info["faces"]
        )
        boundary_entries.append(
            f"    {pname}\n"
            f"    {{\n"
            f"        type {info['type']};\n"
            f"        faces\n"
            f"        (\n"
            f"            {faces_str}\n"
            f"        );\n"
            f"    }}"
        )

    blocks_raw = (
        f"(\n"
        f"    hex (0 1 2 3 4 5 6 7) ({nx} {ny} {nz}) "
        f"simpleGrading ({gx} {gy} {gz})\n"
        f")"
    )
    data: dict[str, Any] = {
        "scale": 1,
        "vertices": FoamList(vertices, multiline=True),
        "blocks": FoamRaw(blocks_raw),
        "edges": FoamList([]),
        "boundary": FoamRaw("(\n" + "\n".join(boundary_entries) + "\n)"),
        "mergePatchPairs": FoamList([]),
    }
    return dl.make_file("blockMeshDict", data, location="system"), patches


def build_create_zones_dict(
    regions: Sequence[Any],
    *,
    units: str = "Meters",
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile | None:
    """Build OpenFOAM v13 ``system/createZonesDict`` from regions with ``cell_zone_box``."""
    dl = get_dialect(dialect)
    scale = unit_scale_to_meters(units)
    data: dict[str, Any] = {}
    for reg in regions:
        name = str(_get(reg, "name", "identifier"))
        box = _box_bounds(_get(reg, "cell_zone_box", "bounding_box", "box"), scale)
        if box is None:
            continue
        bmin, bmax = box
        box_raw = (
            f"({_fmt_num(bmin[0])} {_fmt_num(bmin[1])} {_fmt_num(bmin[2])}) "
            f"({_fmt_num(bmax[0])} {_fmt_num(bmax[1])} {_fmt_num(bmax[2])})"
        )
        data[name] = {
            "type": "box",
            "zoneType": "cell",
            "box": FoamRaw(box_raw),
        }
    if not data:
        return None
    return dl.make_file("createZonesDict", data, location="system")


# ---------------------------------------------------------------------------
# Root system/ dictionaries
# ---------------------------------------------------------------------------


def build_multiregion_control_dict(
    model: Any,
    regions: Sequence[Any],
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build root ``system/controlDict`` with OF13 ``regionSolvers`` (no single ``solver`` key)."""
    dl = get_dialect(dialect)
    ss = _get(model, "solver_settings")
    steady = bool(_get_raw(ss, "steady", default=True))
    end_time = float(_get(ss, "end_time", default=20 if steady else 1.0))
    delta_t = float(_get(ss, "delta_t", default=1.0 if steady else 0.2))
    write_interval = float(_get(ss, "write_interval", default=end_time))
    adjust_ts = bool(_get_raw(ss, "adjust_time_step", default=False))

    region_solvers: dict[str, str] = {}
    for reg in regions:
        rname = str(_get(reg, "name", "identifier"))
        rsolver = _normalize_region_solver(
            _get(reg, "solver", "region_solver", "region_type")
        )
        region_solvers[rname] = rsolver

    if steady:
        write_control = "timeStep"
        eff_write_interval: Union[int, float] = max(1, int(round(write_interval)))
    else:
        write_control = "adjustableRunTime" if adjust_ts else "runTime"
        eff_write_interval = _clean_time(write_interval)

    data: dict[str, Any] = {
        "regionSolvers": region_solvers,
        "startFrom": "startTime",
        "startTime": 0,
        "stopAt": "endTime",
        "endTime": _clean_time(end_time),
        "deltaT": _clean_time(delta_t),
        "writeControl": write_control,
        "writeInterval": eff_write_interval,
        "purgeWrite": 0,
        "writeFormat": "ascii",
        "writePrecision": 6,
        "writeCompression": "off",
        "timeFormat": "general",
        "timePrecision": 6,
        "runTimeModifiable": True,
    }
    if not steady:
        data["adjustTimeStep"] = adjust_ts
        data["maxCo"] = float(_get(ss, "max_co", default=1.0))
        data["maxDi"] = float(_get(ss, "max_di", default=10.0))

    # Only add libatmosphericModels.so if ABL / rough-wall BCs are present;
    # urbanMicroclimate loads $FOAM_USER_LIBBIN/liburbanMicroclimate.so automatically.
    surfaces = list(_get(model, "surfaces", default=[]) or [])
    needs_atm = any(
        type(_get(s, "boundary_condition")).__name__ == "ABLInletBC"
        or (
            type(_get(s, "boundary_condition")).__name__ == "WallBC"
            and float(_get(_get(s, "boundary_condition"), "roughness_z0", default=0.0) or 0.0) > 0.0
        )
        for s in surfaces
    )
    if needs_atm:
        data["libs"] = FoamList([FoamQuoted("libatmosphericModels.so")])

    props = _get(model, "properties")
    of_props = _get(props, "_openfoam", "openfoam") if props is not None else None
    extra = _get(of_props, "extra_control_dict") if of_props is not None else None
    if isinstance(extra, Mapping):
        for k, v in extra.items():
            if k != "solver":
                data[k] = v

    return dl.make_file("controlDict", data, location="system")


def build_multiregion_root_fv_solution(
    mr: Any,
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build root ``system/fvSolution`` with outer PIMPLE coupling controls."""
    dl = get_dialect(dialect)
    n_outer = int(_get(mr, "n_outer_correctors", default=2))
    n_energy = int(_get(mr, "n_energy_correctors", default=1))
    data: dict[str, Any] = {
        "PIMPLE": {
            "nOuterCorrectors": max(1, n_outer),
            "nEnergyCorrectors": max(1, n_energy),
        }
    }
    return dl.make_file("fvSolution", data, location="system")


def build_multiregion_root_fv_schemes(
    *,
    steady: bool = True,
    dialect: OpenFOAMDialect | str = "foundation_v13",
) -> FoamFile:
    """Build minimal valid root ``system/fvSchemes`` for meshing/zoning utilities."""
    dl = get_dialect(dialect)
    data: dict[str, Any] = {
        "ddtSchemes": {"default": "steadyState" if steady else "Euler"},
        "gradSchemes": {"default": "Gauss linear"},
        "divSchemes": {"default": "none"},
        "laplacianSchemes": {"default": "Gauss linear corrected"},
        "interpolationSchemes": {"default": "linear"},
        "snGradSchemes": {"default": "corrected"},
    }
    return dl.make_file("fvSchemes", data, location="system")


# ---------------------------------------------------------------------------
# Solid region dictionaries & 0/<r>/T
# ---------------------------------------------------------------------------


def _build_coupled_temp_entry(
    reg: Any,
    *,
    dialect: OpenFOAMDialect,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "type": dialect.coupled_temp_bc,
        "value": FoamRaw("$internalField"),
    }
    qs = _get(reg, "interface_heat_flux_w_m2", "heat_flux_w_m2", "qs")
    if qs is not None:
        entry["qs"] = FoamUniform(float(qs))
    thickness_layers = _get(reg, "thickness_layers", "thicknessLayers")
    kappa_layers = _get(reg, "kappa_layers", "kappaLayers")
    if thickness_layers:
        entry["thicknessLayers"] = FoamList([float(v) for v in thickness_layers])
    if kappa_layers:
        entry["kappaLayers"] = FoamList([float(v) for v in kappa_layers])
    return entry


def _apply_region_controls(data: dict[str, Any], region: Any, settings: Any, steady: bool) -> None:
    """Keep stopping conditions local to the equations solved in each region."""
    apply_linear_tolerance(data["solvers"], _get(settings, "linear_tolerance"))
    targets = _get(region, "residual_controls")
    if steady and targets:
        from butterfly.typing import float_strictly_positive, valid_identifier
        data["PIMPLE"]["residualControl"] = {
            valid_identifier(name): float_strictly_positive(value, "residual_controls")
            for name, value in targets.items()
        }


def _write_solid_region(
    case_path: Path,
    reg: Any,
    *,
    steady: bool,
    default_t: float,
    dialect: OpenFOAMDialect,
    settings: Any = None,
) -> None:
    rname = str(_get(reg, "name", "identifier"))
    mat = _get(reg, "solid_material", "material")

    mw = float(_get(mat, "mol_weight", "molecular_weight", default=100.0))
    rho = float(_get(mat, "density", "rho", default=2200.0))
    cv = float(
        _get(mat, "specific_heat_cv", "specific_heat", "cv", "Cv", "cp", "Cp", default=880.0)
    )
    kappa = float(_get(mat, "thermal_conductivity", "kappa", "k", default=1.4))
    hf = float(_get(mat, "hf", default=0.0))

    # 1. constant/<r>/physicalProperties (exact OF13 heSolidThermo keys)
    phys_data: dict[str, Any] = {
        "thermoType": {
            "type": dialect.solid_thermo_type,
            "mixture": "pureMixture",
            "transport": "constIsoSolid",
            "thermo": "eConst",
            "equationOfState": "rhoConst",
            "specie": "specie",
            "energy": "sensibleInternalEnergy",
        },
        "mixture": {
            "specie": {"molWeight": mw},
            "equationOfState": {"rho": rho},
            "thermodynamics": {"hf": hf, "Cv": cv},
            "transport": {"kappa": kappa},
        },
    }
    dialect.make_file(
        "physicalProperties", phys_data, location=f"constant/{rname}"
    ).write(case_path / "constant" / rname / "physicalProperties")

    # 2. system/<r>/fvSchemes
    schemes_data: dict[str, Any] = {
        "ddtSchemes": {"default": "steadyState" if steady else "Euler"},
        "gradSchemes": {"default": "Gauss linear"},
        "divSchemes": {"default": "none"},
        "laplacianSchemes": {"default": "Gauss linear corrected"},
        "interpolationSchemes": {"default": "linear"},
        "snGradSchemes": {"default": "corrected"},
    }
    dialect.make_file(
        "fvSchemes", schemes_data, location=f"system/{rname}"
    ).write(case_path / "system" / rname / "fvSchemes")

    # 3. system/<r>/fvSolution (ALWAYS PCG + DIC, NEVER GAMG on thin solid slabs!)
    n_non_ortho = int(_get(reg, "n_non_orthogonal_correctors", default=0))
    relax_e = float(_get(reg, "relaxation_e", default=0.7))
    sol_data: dict[str, Any] = {
        "solvers": {
            "e": {
                "solver": "PCG",
                "preconditioner": "DIC",
                "tolerance": 1e-7,
                "relTol": 0.1,
            },
            "eFinal": {
                "solver": "PCG",
                "preconditioner": "DIC",
                "tolerance": 1e-7,
                "relTol": 0,
            },
        },
        "PIMPLE": {
            "nNonOrthogonalCorrectors": n_non_ortho,
        },
        "relaxationFactors": {
            "equations": {
                "e": relax_e,
                "eFinal": relax_e if steady else 1.0,
            }
        },
    }
    _apply_region_controls(sol_data, reg, settings, steady)
    dialect.make_file(
        "fvSolution", sol_data, location=f"system/{rname}"
    ).write(case_path / "system" / rname / "fvSolution")

    # 4. 0/<r>/T
    t0 = float(
        _get(reg, "initial_temperature_k", "temperature_k", "t_init", "T0", default=default_t)
    )
    outer_t = _get(
        reg,
        "outer_temperature_k",
        "fixed_outer_temperature_k",
        "boundary_temperature_k",
    )
    outer_bc: dict[str, Any] = (
        {"type": "fixedValue", "value": FoamUniform(float(outer_t))}
        if outer_t is not None
        else {"type": "zeroGradient"}
    )

    # Order matters in OpenFOAM dictionary regex matching (reverse search -> last wins):
    # put general ".*" FIRST, then specific ".*_to_.*" AFTER so coupled interfaces win!
    boundary_field: dict[str, Any] = {
        "__include_constraints": FoamInclude("caseDicts/setConstraintTypes", etc=True),
        ".*": outer_bc,
        ".*_to_.*": _build_coupled_temp_entry(reg, dialect=dialect),
    }
    t_data: dict[str, Any] = {
        "dimensions": DIM_TEMPERATURE,
        "internalField": FoamUniform(t0),
        "boundaryField": boundary_field,
    }
    dialect.make_file(
        "T", t_data, foam_class="volScalarField", location=f"0/{rname}"
    ).write(case_path / "0" / rname / "T")


# ---------------------------------------------------------------------------
# UMCF per-region dictionaries helper (duck-typed, no hard dep on butterfly-umcf)
# ---------------------------------------------------------------------------


def _extract_umcf_container(model: Any, reg: Any) -> Any:
    """Locate UMCF properties container on region or model.properties."""
    reg_umcf = _get(reg, "umcf")
    if reg_umcf is not None:
        return reg_umcf
    props = _get(model, "properties")
    if props is not None:
        umcf = _get(props, "umcf", "_umcf")
        if umcf is not None:
            return umcf
        # Also allow features placed directly on model.properties
        for key in ("solar_load", "grass", "water", "water_surface", "vegetation", "soil", "soil_material"):
            if _get(props, key) is not None:
                return props
    return None


def _write_umcf_region_dicts(
    case_path: Path,
    rname: str,
    model: Any,
    reg: Any,
    *,
    dialect: OpenFOAMDialect,
) -> None:
    """Write ``constant/<r>/{solarLoad,grass,waterSurface,vegetation,soilMaterial}Properties``."""
    loc = f"constant/{rname}"
    umcf = _extract_umcf_container(model, reg)

    # 1. solarLoadProperties (ALWAYS quote "W/m2" via FoamQuoted!)
    sl = _get(umcf, "solar_load") if umcf is not None else None
    loads_block: dict[str, Any] = {}
    if sl is not None:
        raw_loads = _get(sl, "loads", default={}) or {}
        if isinstance(raw_loads, Mapping):
            for name, entry in raw_loads.items():
                patches = list(_get(entry, "patches", default=[]) or [])
                values = [float(v) for v in (_get(entry, "values", default=[]) or [])]
                units = str(_get(entry, "units", default="W/m2"))
                loads_block[str(name)] = {
                    "patches": FoamList(patches),
                    "values": FoamList(values),
                    "units": FoamQuoted(units),
                }
    sl_model = str(_get(sl, "solar_load_model", "model", default="none")) if sl is not None else "none"
    if sl_model == "none" and loads_block:
        sl_model = "metadata"
    dialect.make_file(
        "solarLoadProperties",
        {"solarLoadModel": sl_model, "loads": loads_block},
        location=loc,
    ).write(case_path / "constant" / rname / "solarLoadProperties")

    # 2. grassProperties
    gr = _get(umcf, "grass") if umcf is not None else None
    grass_features: dict[str, Any] = {}
    if gr is not None:
        raw_feats = _get(gr, "features", default={}) or {}
        if isinstance(raw_feats, Mapping):
            for name, feat in raw_feats.items():
                grass_features[str(name)] = {
                    "patches": FoamList(list(_get(feat, "patches", default=[]) or [])),
                    "height": float(_get(feat, "height", default=0.1)),
                    "leafAreaIndex": float(_get(feat, "leaf_area_index", "leafAreaIndex", default=2.0)),
                    "soilMoisture": float(_get(feat, "soil_moisture", "soilMoisture", default=0.5)),
                }
    gr_model = str(_get(gr, "grass_model", "model", default="none")) if gr is not None else "none"
    if gr_model == "none" and grass_features:
        gr_model = "simpleGrass"
    dialect.make_file(
        "grassProperties",
        {"grassModel": gr_model, "features": grass_features},
        location=loc,
    ).write(case_path / "constant" / rname / "grassProperties")

    # 3. waterSurfaceProperties
    ws = _get(umcf, "water_surface", "water") if umcf is not None else None
    water_surfaces: dict[str, Any] = {}
    if ws is not None:
        raw_surfs = _get(ws, "surfaces", default={}) or {}
        if isinstance(raw_surfs, Mapping):
            for name, feat in raw_surfs.items():
                water_surfaces[str(name)] = {
                    "patches": FoamList(list(_get(feat, "patches", default=[]) or [])),
                    "temperature": float(_get(feat, "temperature", default=293.15)),
                    "depth": float(_get(feat, "depth", default=1.0)),
                    "humidityRatio": float(_get(feat, "humidity_ratio", "humidityRatio", default=0.014)),
                }
    ws_model = str(_get(ws, "water_surface_model", "model", default="none")) if ws is not None else "none"
    if ws_model == "none" and water_surfaces:
        ws_model = "fixedTemperature"
    dialect.make_file(
        "waterSurfaceProperties",
        {"waterSurfaceModel": ws_model, "surfaces": water_surfaces},
        location=loc,
    ).write(case_path / "constant" / rname / "waterSurfaceProperties")

    # 4. vegetationProperties
    vg = _get(umcf, "vegetation") if umcf is not None else None
    veg_features: dict[str, Any] = {}
    if vg is not None:
        raw_vfeats = _get(vg, "features", default={}) or {}
        if isinstance(raw_vfeats, Mapping):
            for name, feat in raw_vfeats.items():
                entry: dict[str, Any] = {
                    "height": float(_get(feat, "height", default=6.0)),
                    "leafAreaIndex": float(_get(feat, "leaf_area_index", "leafAreaIndex", default=3.0)),
                    "moistureAvailability": float(
                        _get(feat, "moisture_availability", "moistureAvailability", default=0.8)
                    ),
                }
                patches = list(_get(feat, "patches", default=[]) or [])
                if patches:
                    entry["patches"] = FoamList(patches)
                veg_features[str(name)] = entry
    vg_model = str(_get(vg, "vegetation_model", "model", default="none")) if vg is not None else "none"
    if vg_model == "none" and veg_features:
        vg_model = "simplifiedVegetation"
    dialect.make_file(
        "vegetationProperties",
        {
            "vegetationModel": vg_model,
            "kc": float(_get(vg, "kc", default=0.6)) if vg is not None else 0.6,
            "minCellSizeFactor": float(_get(vg, "min_cell_size_factor", default=0.5)) if vg is not None else 0.5,
            "features": veg_features,
        },
        location=loc,
    ).write(case_path / "constant" / rname / "vegetationProperties")

    # 5. soilMaterialProperties
    sm = _get(umcf, "soil_material", "soil") if umcf is not None else None
    soil_features: dict[str, Any] = {}
    if sm is not None:
        raw_sfeats = _get(sm, "features", default={}) or {}
        if isinstance(raw_sfeats, Mapping):
            for name, feat in raw_sfeats.items():
                soil_features[str(name)] = {
                    "patches": FoamList(list(_get(feat, "patches", default=[]) or [])),
                    "soilType": str(_get(feat, "soil_type", "soilType", default="loam")),
                    "moisture": float(_get(feat, "moisture", default=0.3)),
                }
    sm_model = str(_get(sm, "soil_material_model", "model", default="none")) if sm is not None else "none"
    if sm_model == "none" and soil_features:
        sm_model = "metadata"
    dialect.make_file(
        "soilMaterialProperties",
        {"soilMaterialModel": sm_model, "features": soil_features},
        location=loc,
    ).write(case_path / "constant" / rname / "soilMaterialProperties")


# ---------------------------------------------------------------------------
# Fluid / UMCF / MulticomponentFluid region writer
# ---------------------------------------------------------------------------


def _infer_fluid_refs(
    model: Any,
    reg: Any,
    rsolver: str,
) -> dict[str, Any]:
    ss = _get(model, "solver_settings")
    fp = _get(reg, "fluid_properties") or _get(ss, "fluid_properties")

    t_ref = float(
        _get(
            reg,
            "initial_temperature_k",
            "temperature_k",
            "t_init",
            "T0",
            default=_get(fp, "reference_temperature_k", default=293.15),
        )
    )
    p_ref = float(_get(fp, "reference_pressure", default=1e5))
    umcf = _extract_umcf_container(model, reg)
    w_init = float(
        _get(
            reg,
            "initial_humidity_ratio",
            "w_init",
            default=_get(umcf, "initial_humidity_ratio", default=0.008),
        )
    )
    co2_mass_frac = _get(reg, "initial_co2_mass_fraction")
    if co2_mass_frac is None:
        co2_ppm = float(
            _get(
                reg,
                "initial_co2_ppm",
                "ambient_co2_ppm",
                default=_get(ss, "ambient_co2_ppm", default=420.0),
            )
        )
        co2_mass_frac = _ppm_to_mass_fraction(co2_ppm)
    else:
        co2_mass_frac = float(co2_mass_frac)

    u_init: tuple[float, float, float] = (0.0, 0.0, 0.0)
    k_init, eps_init, omega_init = 0.01, 0.001, 1.0

    for surf in list(_get(model, "surfaces", default=[]) or []):
        bc = _get(surf, "boundary_condition")
        btype = type(bc).__name__ if bc is not None else ""
        if btype == "VelocityInletBC":
            v = _vec_tuple(_get(bc, "velocity", default=(1.0, 0.0, 0.0)))
            u_init = v
            k_init, eps_init, omega_init = _compute_inlet_turbulence(
                _vec_mag(v),
                float(_get(bc, "turbulence_intensity", default=0.05)),
                float(_get(bc, "mixing_length", default=0.1)),
            )
            if _get(reg, "initial_temperature_k", "temperature_k") is None:
                t_ref = float(_get(bc, "temperature_k", default=t_ref))
            if _get(bc, "humidity_ratio") is not None:
                w_init = float(_get(bc, "humidity_ratio"))
            break
        if btype == "ABLInletBC":
            u_ref = float(_get(bc, "reference_velocity", default=5.0))
            fdir = _normalize(_vec_tuple(_get(bc, "flow_direction", default=(1.0, 0.0, 0.0))))
            u_init = (fdir[0] * u_ref, fdir[1] * u_ref, fdir[2] * u_ref)
            k_init, eps_init, omega_init = _compute_abl_turbulence(
                u_ref,
                float(_get(bc, "reference_height", default=10.0)),
                float(_get(bc, "roughness_z0", default=0.1)),
            )
            if _get(reg, "initial_temperature_k", "temperature_k") is None:
                t_ref = float(_get(bc, "temperature_k", default=t_ref))
            if _get(bc, "humidity_ratio") is not None:
                w_init = float(_get(bc, "humidity_ratio"))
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
        "CO2": co2_mass_frac,
        "air": max(0.0, 1.0 - co2_mass_frac),
    }


def _specie_patch_bc(
    specie_name: str,
    bc: Any,
    *,
    refs: Mapping[str, Any],
    default_specie: str,
) -> dict[str, Any]:
    """Compute mass-fraction boundary condition for a species in ``multicomponentFluid``."""
    btype = type(bc).__name__ if bc is not None else "WallBC"
    if btype == "SymmetryBC":
        return {"type": "symmetryPlane" if _get(bc, "planar", default=True) else "symmetry"}
    if btype == "EmptyBC":
        return {"type": "empty"}

    amb_co2 = float(refs.get("CO2", _ppm_to_mass_fraction(420.0)))
    is_co2 = specie_name.upper() == "CO2"
    is_default = specie_name == default_specie

    def _bc_val_from_co2_ppm(ppm_val: Any) -> float:
        y_co2 = amb_co2 if ppm_val is None else _ppm_to_mass_fraction(float(ppm_val))
        if is_co2:
            return y_co2
        if is_default:
            return max(0.0, 1.0 - y_co2)
        return float(refs.get(specie_name, 0.0))

    if btype == "HumanRespirationBC":
        val = _bc_val_from_co2_ppm(_get(bc, "co2_ppm", default=38000.0))
        return {"type": "fixedValue", "value": FoamUniform(val)}
    if btype in ("VelocityInletBC", "ABLInletBC"):
        val = _bc_val_from_co2_ppm(_get(bc, "co2_ppm"))
        return {"type": "fixedValue", "value": FoamUniform(val)}
    if btype in ("PressureOutletBC", "OpeningBC"):
        val = _bc_val_from_co2_ppm(_get(bc, "co2_ppm"))
        return {
            "type": "inletOutlet",
            "inletValue": FoamUniform(val),
            "value": FoamUniform(val),
        }
    return {"type": "zeroGradient"}


def _coupled_fluid_bc(
    field_name: str,
    reg: Any,
    *,
    dialect: OpenFOAMDialect,
) -> dict[str, Any]:
    """Boundary entry for ``".*_to_.*"`` coupled interface patches on the fluid side."""
    if field_name == "T":
        return _build_coupled_temp_entry(reg, dialect=dialect)
    if field_name == "U":
        return {"type": "noSlip"}
    if field_name == "p":
        return {"type": "calculated", "value": FoamRaw("$internalField")}
    if field_name == "p_rgh":
        return {"type": "fixedFluxPressure", "value": FoamRaw("$internalField")}
    if field_name == "k":
        return {"type": "kqRWallFunction", "value": FoamRaw("$internalField")}
    if field_name == "epsilon":
        return {"type": "epsilonWallFunction", "value": FoamRaw("$internalField")}
    if field_name == "omega":
        return {"type": "omegaWallFunction", "value": FoamRaw("$internalField")}
    if field_name == "nuTilda":
        return {"type": "fixedValue", "value": FoamUniform(0.0)}
    if field_name == "nut":
        return {"type": "nutkWallFunction", "value": FoamUniform(0.0)}
    if field_name == "alphat":
        wf = (
            "compressible::alphatWallFunction"
            if dialect.is_foundation
            else "compressible::alphatJayatillekeWallFunction"
        )
        return {"type": wf, "Prt": 0.85, "value": FoamUniform(0.0)}
    return {"type": "zeroGradient"}


def _wall_fallback_fluid_bc(
    field_name: str,
    *,
    dialect: OpenFOAMDialect,
) -> dict[str, Any]:
    """Safe wall fallback entry for ``".*"`` in fluid ``0/<r>/<field>``."""
    if field_name == "U":
        return {"type": "noSlip"}
    if field_name == "p":
        return {"type": "calculated", "value": FoamRaw("$internalField")}
    if field_name == "p_rgh":
        return {"type": "fixedFluxPressure", "value": FoamRaw("$internalField")}
    if field_name == "T":
        return {"type": "zeroGradient"}
    if field_name == "k":
        return {"type": "kqRWallFunction", "value": FoamRaw("$internalField")}
    if field_name == "epsilon":
        return {"type": "epsilonWallFunction", "value": FoamRaw("$internalField")}
    if field_name == "omega":
        return {"type": "omegaWallFunction", "value": FoamRaw("$internalField")}
    if field_name == "nuTilda":
        return {"type": "fixedValue", "value": FoamUniform(0.0)}
    if field_name == "nut":
        return {"type": "nutkWallFunction", "value": FoamUniform(0.0)}
    if field_name == "alphat":
        wf = (
            "compressible::alphatWallFunction"
            if dialect.is_foundation
            else "compressible::alphatJayatillekeWallFunction"
        )
        return {"type": wf, "Prt": 0.85, "value": FoamUniform(0.0)}
    return {"type": "zeroGradient"}


def _default_box_bc_for_fluid(
    field_name: str,
    patch_name: str,
    patch_type: str,
    *,
    refs: Mapping[str, Any],
    dialect: OpenFOAMDialect,
    is_multicomponent: bool,
    default_specie: str,
) -> dict[str, Any]:
    if patch_type in ("symmetry", "symmetryPlane", "empty"):
        return {"type": patch_type}
    if patch_name == "inlet":
        if field_name == "U":
            u_val = refs["U"] if _vec_mag(refs["U"]) > 1e-9 else (1.0, 0.0, 0.0)
            return {"type": "fixedValue", "value": FoamUniform(u_val)}
        if field_name == "p":
            return {"type": "calculated", "value": FoamUniform(refs["p_abs"])}
        if field_name == "p_rgh":
            return {"type": "fixedFluxPressure", "value": FoamUniform(0.0)}
        if field_name == "T":
            return {"type": "fixedValue", "value": FoamUniform(refs["T"])}
        if field_name == "w":
            return {"type": "fixedValue", "value": FoamUniform(refs["w"])}
        if field_name in ("k", "epsilon", "omega", "nuTilda"):
            return {"type": "fixedValue", "value": FoamUniform(refs[field_name])}
        if field_name in ("nut", "alphat"):
            return {"type": "calculated", "value": FoamUniform(0.0)}
        if is_multicomponent:
            val = float(refs.get(field_name, 1.0 if field_name == default_specie else 0.0))
            return {"type": "fixedValue", "value": FoamUniform(val)}
    if patch_name == "outlet":
        if field_name == "U":
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform((0.0, 0.0, 0.0)),
                "value": FoamUniform(refs["U"]),
            }
        if field_name == "p":
            return {"type": "calculated", "value": FoamUniform(refs["p_abs"])}
        if field_name == "p_rgh":
            return {"type": "fixedValue", "value": FoamUniform(0.0)}
        if field_name == "T":
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(refs["T"]),
                "value": FoamUniform(refs["T"]),
            }
        if field_name == "w":
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(refs["w"]),
                "value": FoamUniform(refs["w"]),
            }
        if field_name in ("k", "epsilon", "omega", "nuTilda"):
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(refs[field_name]),
                "value": FoamUniform(refs[field_name]),
            }
        if field_name in ("nut", "alphat"):
            return {"type": "calculated", "value": FoamUniform(0.0)}
        if is_multicomponent:
            val = float(refs.get(field_name, 1.0 if field_name == default_specie else 0.0))
            return {
                "type": "inletOutlet",
                "inletValue": FoamUniform(val),
                "value": FoamUniform(val),
            }
    if patch_name == "top" and patch_type == "patch":
        if field_name == "U":
            return {"type": "slip"}
        if field_name == "p":
            return {"type": "calculated", "value": FoamUniform(refs["p_abs"])}
        if field_name == "p_rgh":
            return {"type": "fixedFluxPressure", "value": FoamUniform(0.0)}
        if field_name in ("nut", "alphat"):
            return {"type": "calculated", "value": FoamUniform(0.0)}
        return {"type": "zeroGradient"}
    return _wall_fallback_fluid_bc(field_name, dialect=dialect)


def _write_fluid_region(
    case_path: Path,
    model: Any,
    reg: Any,
    rsolver: str,
    *,
    steady: bool,
    box_patches: Mapping[str, tuple[str, str]],
    dialect: OpenFOAMDialect,
) -> None:
    rname = str(_get(reg, "name", "identifier"))
    ss = _get(model, "solver_settings")
    fp = _get(reg, "fluid_properties") or _get(ss, "fluid_properties")
    refs = _infer_fluid_refs(model, reg, rsolver)

    is_umcf = rsolver == "urbanMicroclimate"
    is_mc = rsolver == "multicomponentFluid"

    # Turbulence configuration
    turb = _get(reg, "turbulence_model") or _get(ss, "turbulence_model")
    if turb is None and is_umcf:
        regime, turb_model_name, turb_fields = "RAS", "kEpsilon", ["k", "epsilon", "nut"]
    else:
        regime, turb_model_name, turb_fields = _infer_turbulence_fields(turb)

    # 1. constant/<r>/g
    g_vec = _vec_tuple(_get(fp, "gravity", default=(0.0, 0.0, -9.81)), (0.0, 0.0, -9.81))
    dialect.make_file(
        "g",
        {"dimensions": DIM_GRAVITY, "value": tuple(g_vec)},
        foam_class="uniformDimensionedVectorField",
        location=f"constant/{rname}",
    ).write(case_path / "constant" / rname / "g")

    # 2. constant/<r>/pRef
    p_ref = float(refs["p_abs"])
    dialect.make_file(
        "pRef",
        {"dimensions": DIM_PRESSURE, "value": p_ref},
        foam_class="uniformDimensionedScalarField",
        location=f"constant/{rname}",
    ).write(case_path / "constant" / rname / "pRef")

    # 3. constant/<r>/momentumTransport
    _, turb_ff = dialect.build_turbulence_dict(
        regime=regime,
        model=turb_model_name,
        turbulence=True,
        print_coeffs=True,
        delta=str(_get(turb, "delta", default="cubeRootVol")),
        nut_max_coeff=_get(turb, "nut_max_coeff"),
    )
    turb_ff.header.location = f"constant/{rname}"
    turb_ff.write(case_path / "constant" / rname / dialect.turbulence_dict)

    # 4. constant/<r>/physicalProperties (+ UMCF thermophysicalProperties & feature dicts)
    mol_weight = float(_get(fp, "molecular_weight", default=28.96))
    cp = float(_get(fp, "specific_heat_cp", default=1005.0))
    mu = float(_get(fp, "dynamic_viscosity", default=1.82e-5))
    prandtl = float(_get(fp, "prandtl", default=0.71))

    species_list: list[str] = []
    default_specie = "air"
    if is_mc:
        raw_species = _get(reg, "species", default=("air", "CO2"))
        species_list = [str(s) for s in raw_species]
        default_specie = str(_get(reg, "default_specie", default=species_list[0]))
        if default_specie not in species_list:
            species_list.insert(0, default_specie)
        mc_data: dict[str, Any] = {
            "thermoType": {
                "type": "heRhoThermo",
                "mixture": "multicomponentMixture",
                "transport": "const",
                "thermo": "hConst",
                "equationOfState": "perfectGas",
                "specie": "specie",
                "energy": "sensibleEnthalpy",
            },
            "species": FoamList(species_list),
            "defaultSpecie": default_specie,
        }
        custom_species_props = _get(reg, "species_properties", default={}) or {}
        for sp in species_list:
            if isinstance(custom_species_props, Mapping) and sp in custom_species_props:
                mc_data[sp] = dict(custom_species_props[sp])
            elif sp in _DEFAULT_SPECIES_PROPS:
                mc_data[sp] = _DEFAULT_SPECIES_PROPS[sp]
            else:
                mc_data[sp] = {
                    "specie": {"molWeight": 28.97},
                    "thermodynamics": {"Cp": 1005.0, "hf": 0},
                    "transport": {"mu": 1.82e-5, "Pr": 0.71},
                }
        dialect.make_file(
            "physicalProperties", mc_data, location=f"constant/{rname}"
        ).write(case_path / "constant" / rname / "physicalProperties")
    elif is_umcf:
        umcf_thermo: dict[str, Any] = {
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
                "thermodynamics": {"Cp": cp, "hf": 0},
                "transport": {"mu": mu, "Pr": prandtl},
                "equationOfState": {"pRef": p_ref},
            },
        }
        dialect.make_file(
            "physicalProperties", umcf_thermo, location=f"constant/{rname}"
        ).write(case_path / "constant" / rname / "physicalProperties")
        # Also write constant/<r>/thermophysicalProperties matching liburbanMicroclimate.so
        umcf_legacy_thermo = {
            "thermoType": dict(umcf_thermo["thermoType"]),
            "mixture": {
                "specie": {"molWeight": mol_weight},
                "thermodynamics": {"Cp": cp, "Hf": 0},
                "transport": {"mu": mu, "Pr": prandtl},
                "equationOfState": {"pRef": p_ref},
            },
        }
        dialect.make_file(
            "thermophysicalProperties", umcf_legacy_thermo, location=f"constant/{rname}"
        ).write(case_path / "constant" / rname / "thermophysicalProperties")
        _write_umcf_region_dicts(case_path, rname, model, reg, dialect=dialect)
    else:
        # Standard OF13 fluid region (perfectGas by default)
        eos = str(_get(fp, "buoyancy_model", default="perfectGas"))
        if eos.lower() in ("none", "", "boussinesq"):
            eos = "perfectGas"
        elif eos.lower() == "incompressibleperfectgas":
            eos = "incompressiblePerfectGas"
        else:
            eos = "perfectGas"
        fluid_mixture: dict[str, Any] = {
            "specie": {"molWeight": mol_weight},
            "thermodynamics": {"Cp": cp, "hf": 0},
            "transport": {"mu": mu, "Pr": prandtl},
        }
        if eos == "incompressiblePerfectGas":
            fluid_mixture["equationOfState"] = {"pRef": p_ref}
        fluid_phys: dict[str, Any] = {
            "thermoType": {
                "type": "heRhoThermo",
                "mixture": "pureMixture",
                "transport": "const",
                "thermo": "hConst",
                "equationOfState": eos,
                "specie": "specie",
                "energy": "sensibleEnthalpy",
            },
            "mixture": fluid_mixture,
        }
        dialect.make_file(
            "physicalProperties", fluid_phys, location=f"constant/{rname}"
        ).write(case_path / "constant" / rname / "physicalProperties")

    # 5. system/<r>/fvSchemes
    preset = str(_get(ss, "schemes_preset", default="robust_first_order"))
    bounded = "bounded " if steady else ""
    if preset == "robust_first_order":
        div_u = f"{bounded}Gauss upwind"
        div_s = f"{bounded}Gauss upwind"
    else:
        div_u = f"{bounded}Gauss linearUpwind grad(U)"
        div_s = f"{bounded}Gauss upwind" if steady else "Gauss limitedLinear 1"

    div_schemes: dict[str, Any] = {
        "default": "none",
        "div(phi,U)": div_u,
        "div(phi,h)": div_s,
        "div(phi,e)": f"{bounded}Gauss upwind",
        "div(phi,K)": f"{bounded}Gauss upwind" if steady else "Gauss linear",
        "div(phi,k)": f"{bounded}Gauss upwind",
        "div(phi,epsilon)": f"{bounded}Gauss upwind",
        "div(phi,omega)": f"{bounded}Gauss upwind",
        "div(phi,nuTilda)": f"{bounded}Gauss upwind",
        "div(((rho*nuEff)*dev2(T(grad(U)))))": "Gauss linear",
    }
    if is_umcf:
        div_schemes["div(phi,w)"] = f"{bounded}Gauss upwind"
    if is_mc:
        mv_entries = " ".join(
            f"{sp} upwind;" for sp in species_list if sp != default_specie
        )
        div_schemes["div(phi,Yi_h)"] = FoamRaw(
            f"Gauss multivariateIndependent {{ {mv_entries} \".*\" upwind; }}"
        )
        div_schemes["div(phid,p)"] = "Gauss upwind"

    fv_schemes_data: dict[str, Any] = {
        "ddtSchemes": {"default": "steadyState" if steady else "Euler"},
        "gradSchemes": {
            "default": "Gauss linear",
            "grad(U)": "cellLimited Gauss linear 1",
        },
        "divSchemes": div_schemes,
        "laplacianSchemes": {"default": "Gauss linear corrected"},
        "interpolationSchemes": {"default": "linear"},
        "snGradSchemes": {"default": "corrected"},
        "wallDist": {"method": "meshWave"},
    }
    dialect.make_file(
        "fvSchemes", fv_schemes_data, location=f"system/{rname}"
    ).write(case_path / "system" / rname / "fvSchemes")

    # 6. system/<r>/fvSolution
    n_non_ortho = int(
        _get(reg, "n_non_orthogonal_correctors", default=_get(ss, "n_non_orthogonal_correctors", default=0))
    )
    species_pat = "|".join(species_list) if species_list else "CO2|air"
    var_regex = f"(U|h|e|k|epsilon|omega|nuTilda|w|Yi|{species_pat}).*"
    var_final_regex = f"(U|h|e|k|epsilon|omega|nuTilda|w|Yi|{species_pat}).*Final"
    solvers_block: dict[str, Any] = {
        "rho.*": {"solver": "diagonal"},
        "p_rgh": {
            "solver": "PCG",
            "preconditioner": "DIC",
            "tolerance": 1e-7,
            "relTol": 0.01,
        },
        "p_rghFinal": {
            "solver": "PCG",
            "preconditioner": "DIC",
            "tolerance": 1e-7,
            "relTol": 0,
        },
        var_regex: {
            "solver": "smoothSolver",
            "smoother": "symGaussSeidel",
            "tolerance": 1e-7,
            "relTol": 0.01 if steady else 0.1,
        },
        var_final_regex: {
            "solver": "smoothSolver",
            "smoother": "symGaussSeidel",
            "tolerance": 1e-7,
            "relTol": 0,
        },
    }
    pimple_block: dict[str, Any] = {
        "momentumPredictor": True,
        "nCorrectors": 1 if steady else 2,
        "nNonOrthogonalCorrectors": n_non_ortho,
        "pRefCell": 0,
        "pRefValue": 0,
    }
    fv_solution_data: dict[str, Any] = {
        "solvers": solvers_block,
        "PIMPLE": pimple_block,
        "relaxationFactors": {
            "fields": {
                "p_rgh": 0.3 if steady else 0.7,
                "p_rghFinal": 0.3 if steady else 1.0,
                "rho": 0.5 if steady else 1,
                "rhoFinal": 0.5 if steady else 1,
            },
            "equations": {
                "U": 0.5 if steady else 0.7,
                "UFinal": 0.5 if steady else 1.0,
                "h": 0.5 if steady else 0.7,
                "hFinal": 0.5 if steady else 1.0,
                f"(k|epsilon|omega|nuTilda|w|Yi|{species_pat}).*": 0.5 if steady else 0.7,
            },
        },
    }
    _apply_region_controls(fv_solution_data, reg, ss, steady)
    # UMCF steady mode may also inspect SIMPLE if used standalone, but foamMultiRun uses PIMPLE
    dialect.make_file(
        "fvSolution", fv_solution_data, location=f"system/{rname}"
    ).write(case_path / "system" / rname / "fvSolution")

    # 6b. system/<r>/fvConstraints (prevent negative temperature overshoot on coarse meshes)
    _, fvc_ff = dialect.build_fv_constraints(limit_temperature=(200.0, 450.0))
    fvc_ff.header.location = f"system/{rname}"
    fvc_ff.write(case_path / "system" / rname / dialect.fv_options_dict)

    # 7. 0/<r>/* initial & boundary fields
    # Note: In OpenFOAM v13 with constant/<r>/pRef, p = p_rgh + rho*g*h + pRef,
    # so 0/<r>/p_rgh is GAUGE pressure (uniform 0), while 0/<r>/p is absolute (p_ref)!
    dim_map: dict[str, tuple[str, FoamDimension, Any]] = {
        "U": ("volVectorField", DIM_VELOCITY, FoamUniform(refs["U"])),
        "p": ("volScalarField", DIM_PRESSURE, FoamUniform(refs["p_abs"])),
        "p_rgh": ("volScalarField", DIM_PRESSURE, FoamUniform(0.0)),
        "T": ("volScalarField", DIM_TEMPERATURE, FoamUniform(refs["T"])),
        "w": ("volScalarField", DIM_DIMENSIONLESS, FoamUniform(refs["w"])),
        "k": ("volScalarField", DIM_TURBULENCE_K, FoamUniform(refs["k"])),
        "epsilon": ("volScalarField", DIM_TURBULENCE_EPSILON, FoamUniform(refs["epsilon"])),
        "omega": ("volScalarField", DIM_TURBULENCE_OMEGA, FoamUniform(refs["omega"])),
        "nuTilda": ("volScalarField", DIM_KINEMATIC_VISCOSITY, FoamUniform(refs["nuTilda"])),
        "nut": ("volScalarField", DIM_KINEMATIC_VISCOSITY, FoamUniform(0.0)),
        "alphat": ("volScalarField", DIM_THERMAL_DIFFUSIVITY_COMP, FoamUniform(0.0)),
    }
    for sp in species_list:
        val = float(refs.get(sp, 1.0 if sp == default_specie else 0.0))
        dim_map[sp] = ("volScalarField", DIM_DIMENSIONLESS, FoamUniform(val))

    fields_to_write: list[str] = ["U", "p", "p_rgh", "T", "alphat"]
    fields_to_write.extend(turb_fields)
    if is_umcf:
        fields_to_write.append("w")
    if is_mc:
        fields_to_write.extend(species_list)

    surfaces = list(_get(model, "surfaces", default=[]) or [])
    patch_types_by_name: dict[str, str] = {
        pname: ptype for pname, ptype in box_patches.values()
    }
    p_rgh_refs = dict(refs)
    p_rgh_refs["p_abs"] = 0.0

    for fname in fields_to_write:
        foam_class, dims, internal = dim_map[fname]
        boundary_field: dict[str, Any] = {
            "__include_constraints": FoamInclude("caseDicts/setConstraintTypes", etc=True),
        }
        field_refs = p_rgh_refs if fname == "p_rgh" else refs

        # Explicit model.surfaces BCs
        seen_patches: set[str] = set()
        for surf in surfaces:
            sid = str(_get(surf, "identifier", "name"))
            bc = _get(surf, "boundary_condition")
            if is_mc and fname in species_list:
                entry = _specie_patch_bc(
                    fname, bc, refs=refs, default_specie=default_specie
                )
            else:
                entry = _patch_bc_for_field(
                    fname,
                    bc,
                    dialect=dialect,
                    compressible=True,
                    buoyant=True,
                    refs=field_refs,
                    patch_name=sid,
                )
            # Never assign a wallFunction BC to a non-wall patch (OpenFOAM aborts checkType())
            if patch_types_by_name.get(sid) == "patch":
                etype = str(entry.get("type", ""))
                if "WallFunction" in etype:
                    if fname in ("nut", "alphat"):
                        entry = {"type": "calculated", "value": FoamUniform(0.0)}
                    else:
                        entry = {"type": "zeroGradient"}
            boundary_field[sid] = entry
            seen_patches.add(sid)

        # Fallback blockMesh outer patches (inlet, outlet, top, front, back, ground)
        for pname, ptype in box_patches.values():
            if pname in seen_patches:
                continue
            boundary_field[pname] = _default_box_bc_for_fluid(
                fname,
                pname,
                ptype,
                refs=refs,
                dialect=dialect,
                is_multicomponent=is_mc,
                default_specie=default_specie,
            )
            seen_patches.add(pname)

        # General wall fallback FIRST, then coupled interface regex AFTER (last regex wins!)
        boundary_field[".*"] = _wall_fallback_fluid_bc(fname, dialect=dialect)
        boundary_field[".*_to_.*"] = _coupled_fluid_bc(fname, reg, dialect=dialect)

        field_data: dict[str, Any] = {
            "dimensions": dims,
            "internalField": internal,
            "boundaryField": boundary_field,
        }
        dialect.make_file(
            fname, field_data, foam_class=foam_class, location=f"0/{rname}"
        ).write(case_path / "0" / rname / fname)


# ---------------------------------------------------------------------------
# Main multi-region case writer
# ---------------------------------------------------------------------------


def write_multiregion_case(
    model: Any,
    case_dir: Union[str, Path],
    *,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    write_mesh_files: bool = True,
) -> Path:
    """Write a complete OpenFOAM Foundation v13 ``foamMultiRun`` multi-region case.

    Parameters
    ----------
    model:
        Butterfly ``Model`` (or duck-typed dict/object) defining
        ``solver_settings.multi_region`` with at least 2 regions.
    case_dir:
        Destination OpenFOAM case directory.
    dialect:
        OpenFOAM dialect (defaults to ``"foundation_v13"``).
    write_mesh_files:
        Whether to write ``system/blockMeshDict`` and ``system/createZonesDict``.

    Returns
    -------
    Path
        Resolved path to the written OpenFOAM case directory.
    """
    mr, regions = _extract_multi_region(model)
    dl = resolve_model_dialect(model, dialect) if not isinstance(model, Mapping) else get_dialect(dialect)

    ss = _get(model, "solver_settings")
    ms = _get(model, "mesh_settings")
    steady = bool(_get_raw(ss, "steady", default=True))
    fp = _get(ss, "fluid_properties")
    default_t = float(_get(fp, "reference_temperature_k", default=293.15))
    units = str(_get(model, "units", default="Meters"))

    case_path = Path(case_dir)
    (case_path / "0").mkdir(parents=True, exist_ok=True)
    (case_path / "constant").mkdir(parents=True, exist_ok=True)
    (case_path / "system").mkdir(parents=True, exist_ok=True)

    # 1. Root system/controlDict, system/fvSolution, system/fvSchemes
    build_multiregion_control_dict(model, regions, dialect=dl).write(
        case_path / "system" / "controlDict"
    )
    build_multiregion_root_fv_solution(mr, dialect=dl).write(
        case_path / "system" / "fvSolution"
    )
    build_multiregion_root_fv_schemes(steady=steady, dialect=dl).write(
        case_path / "system" / "fvSchemes"
    )

    # 2. Root system/blockMeshDict & system/createZonesDict
    bm_file, box_patches = build_multiregion_block_mesh_dict(model, regions, dialect=dl)
    if write_mesh_files:
        bm_file.write(case_path / "system" / "blockMeshDict")
        cz_file = build_create_zones_dict(regions, units=units, dialect=dl)
        if cz_file is not None:
            cz_file.write(case_path / "system" / "createZonesDict")

    # 3. Optional system/decomposeParDict
    n_procs = max(
        int(_get(ss, "n_processors", default=1) or 1),
        int(_get(ms, "n_processors", default=1) or 1),
    )
    if n_procs > 1:
        build_decompose_par_dict(n_procs, dialect=dl).write(
            case_path / "system" / "decomposeParDict"
        )

    # 4. Per-region constant/<r>/, system/<r>/, 0/<r>/
    for reg in regions:
        rname = str(_get(reg, "name", "identifier"))
        rsolver = _normalize_region_solver(
            _get(reg, "solver", "region_solver", "region_type")
        )
        (case_path / "0" / rname).mkdir(parents=True, exist_ok=True)
        (case_path / "constant" / rname).mkdir(parents=True, exist_ok=True)
        (case_path / "system" / rname).mkdir(parents=True, exist_ok=True)

        if rsolver == "solid":
            _write_solid_region(
                case_path,
                reg,
                steady=steady,
                default_t=default_t,
                dialect=dl,
                settings=ss,
            )
        else:
            _write_fluid_region(
                case_path,
                model,
                reg,
                rsolver,
                steady=steady,
                box_patches=box_patches,
                dialect=dl,
            )

    return case_path


# ---------------------------------------------------------------------------
# Discovery & WSL2 execution helpers
# ---------------------------------------------------------------------------


def parse_region_solvers(case_dir: Union[str, Path]) -> dict[str, str]:
    """Parse ``regionSolvers { <name> <solver>; ... }`` from ``system/controlDict``."""
    ctrl_path = Path(case_dir) / "system" / "controlDict"
    if not ctrl_path.is_file():
        raise FileNotFoundError(f"controlDict not found: {ctrl_path}")
    text = ctrl_path.read_text(encoding="utf-8", errors="replace")
    # Strip C/C++ comments
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"//[^\n]*", "", text)
    m = re.search(r"\bregionSolvers\s*\{([^}]*)\}", text, flags=re.DOTALL)
    if not m:
        raise ValueError(f"No 'regionSolvers {{ ... }}' block found in {ctrl_path}")
    body = m.group(1)
    result: dict[str, str] = {}
    for entry in re.finditer(r"([A-Za-z0-9_.-]+)\s+([A-Za-z0-9_.-]+)\s*;", body):
        result[entry.group(1)] = entry.group(2)
    if not result:
        raise ValueError(f"Empty 'regionSolvers' block in {ctrl_path}")
    return result


def _parse_create_zones_names(case_dir: Union[str, Path]) -> set[str]:
    cz_path = Path(case_dir) / "system" / "createZonesDict"
    if not cz_path.is_file():
        return set()
    text = cz_path.read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"//[^\n]*", "", text)
    # Remove FoamFile header block
    text = re.sub(r"FoamFile\s*\{[^}]*\}", "", text, flags=re.DOTALL)
    return set(re.findall(r"([A-Za-z_][A-Za-z0-9_.-]*)\s*\{", text))


def _execute_multiregion_mesh_steps(
    win_case: Path,
    run_dir: Union[str, Path],
    region_names: list[str],
    region_solvers: Mapping[str, str],
    *,
    config: WSLConfig,
    stream_callback: Callable[[str], None] | None = None,
    timeout: float | None = None,
    monitor: ExecutionMonitor | None = None,
) -> dict[str, dict[str, Any]]:
    """Run blockMesh -> createZones -> splitMeshRegions -> checkMesh -region <r> inside a staged dir."""
    cmd_kw = monitor_command_kwargs(monitor, stream_callback)

    if monitor is not None:
        monitor.mark_stage_start("blockMesh")
    try:
        run_command(
            "blockMesh",
            cwd=run_dir,
            config=config,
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

    cz_path = win_case / "system" / "createZonesDict"
    zone_names = _parse_create_zones_names(win_case)
    if cz_path.is_file():
        if monitor is not None:
            monitor.mark_stage_start("createZones")
        try:
            run_command(
                "createZones",
                cwd=run_dir,
                config=config,
                log_file=win_case / "log.createZones",
                timeout=timeout,
                check=True,
                **cmd_kw,
            )
            if monitor is not None:
                monitor.mark_stage_done("createZones")
        except Exception:
            if monitor is not None:
                monitor.mark_stage_failed("createZones")
            raise

    if zone_names and all(r in zone_names for r in region_names):
        split_cmd = "splitMeshRegions -cellZonesOnly -noFields"
    else:
        first_fluid = next(
            (r for r in region_names if region_solvers.get(r, "fluid") != "solid"),
            region_names[0],
        )
        split_cmd = f"splitMeshRegions -cellZones -defaultRegionName {first_fluid} -noFields"

    if monitor is not None:
        monitor.mark_stage_start("splitMeshRegions")
    try:
        run_command(
            split_cmd,
            cwd=run_dir,
            config=config,
            log_file=win_case / "log.splitMeshRegions",
            timeout=timeout,
            check=True,
            **cmd_kw,
        )
        if monitor is not None:
            monitor.mark_stage_done("splitMeshRegions")
    except Exception:
        if monitor is not None:
            monitor.mark_stage_failed("splitMeshRegions")
        raise

    if monitor is not None:
        monitor.mark_stage_start("checkMesh")
    check_mesh_by_region: dict[str, dict[str, Any]] = {}
    for rname in region_names:
        cm_res = run_command(
            f"checkMesh -region {rname}",
            cwd=run_dir,
            config=config,
            log_file=win_case / f"log.checkMesh.{rname}",
            timeout=timeout,
            check=False,
            **cmd_kw,
        )
        parsed = parse_check_mesh(cm_res.stdout + "\n" + cm_res.stderr)
        check_mesh_by_region[rname] = parsed.to_dict()
    if monitor is not None:
        monitor.mark_stage_done("checkMesh")

    return check_mesh_by_region


def run_multiregion_mesh(
    case_dir: Union[str, Path],
    *,
    regions: Sequence[str] | None = None,
    config: WSLConfig | None = None,
    cleanup_staged: bool = True,
    stream_callback: Callable[[str], None] | None = None,
    timeout: float | None = None,
    monitor: ExecutionMonitor | None = None,
) -> dict[str, Any]:
    """Run ``blockMesh`` -> ``createZones`` -> ``splitMeshRegions`` -> per-region ``checkMesh``.

    Returns a JSON-serializable summary dict including ``check_mesh_by_region``.
    """
    cfg = config or WSLConfig()
    win_case = Path(case_dir).resolve()

    region_solvers: dict[str, str] = {}
    if (win_case / "system" / "controlDict").is_file():
        try:
            region_solvers = parse_region_solvers(win_case)
        except ValueError:
            region_solvers = {}

    if regions is None:
        if not region_solvers:
            raise ValueError(
                "regions was not specified and system/controlDict has no regionSolvers block."
            )
        region_names = list(region_solvers.keys())
    else:
        region_names = [str(r) for r in regions]
        if not region_names:
            raise ValueError("regions must contain at least one region name.")

    stage_kw = monitor_stage_kwargs(monitor, cfg)
    with staged_case(win_case, config=cfg, sync_back=True, cleanup=cleanup_staged, **stage_kw) as run_dir:
        check_mesh_by_region = _execute_multiregion_mesh_steps(
            win_case,
            run_dir,
            region_names,
            region_solvers,
            config=cfg,
            stream_callback=stream_callback,
            timeout=timeout,
            monitor=monitor,
        )

    all_passed = all(
        bool(info.get("passed", False)) for info in check_mesh_by_region.values()
    )
    return {
        "ok": all_passed,
        "case_dir": str(win_case),
        "regions": region_names,
        "check_mesh_by_region": check_mesh_by_region,
    }


def run_multiregion_case(
    case_dir: Union[str, Path],
    *,
    regions: Sequence[str] | None = None,
    run_mesh: bool = True,
    n_processors: int = 1,
    dialect: OpenFOAMDialect | str = "foundation_v13",
    config: WSLConfig | None = None,
    cleanup_staged: bool = True,
    stream_callback: Callable[[str], None] | None = None,
    timeout: float | None = None,
    monitor: ExecutionMonitor | None = None,
) -> dict[str, Any]:
    """Run a multi-region OpenFOAM v13 case with ``foamMultiRun``.

    Auto-discovers region names from ``system/controlDict`` ``regionSolvers`` when
    ``regions is None``, optionally runs the full multi-region meshing pipeline,
    executes ``foamMultiRun`` (serial or parallel with ``-allRegions``), and
    returns a structured JSON-serializable result dict.
    """
    dl = get_dialect(dialect)
    cfg = config or WSLConfig()
    win_case = Path(case_dir).resolve()

    region_solvers = parse_region_solvers(win_case)
    region_names = (
        [str(r) for r in regions] if regions is not None else list(region_solvers.keys())
    )
    if not region_names:
        raise ValueError("No regions found to run.")

    exec_name = dl.multi_region_executable
    log_file = win_case / f"log.{exec_name}"
    check_mesh_by_region: dict[str, dict[str, Any]] = {}

    if n_processors > 1 and not (win_case / "system" / "decomposeParDict").is_file():
        build_decompose_par_dict(n_processors, dialect=dl).write(
            win_case / "system" / "decomposeParDict"
        )

    if monitor is not None:
        stages: list[StageInfo] = []
        if run_mesh:
            stages.append(StageInfo("blockMesh", "blockMesh"))
            if (win_case / "system" / "createZonesDict").is_file():
                stages.append(StageInfo("createZones", "createZones"))
            stages.append(StageInfo("splitMeshRegions", "splitMeshRegions"))
            stages.append(StageInfo("checkMesh", "checkMesh"))
        if n_processors > 1:
            stages.append(StageInfo("decomposePar", "decomposePar"))
        stages.append(StageInfo("solver", exec_name, is_solver=True))
        if n_processors > 1:
            stages.append(StageInfo("reconstructPar", "reconstructPar"))
        if cfg.stage_to_linux:
            stages.append(StageInfo("sync", "WSL2 Sync"))
        monitor.configure_stages(stages)

    cmd_kw = monitor_command_kwargs(monitor, stream_callback)
    stage_kw = monitor_stage_kwargs(monitor, cfg)

    res: CommandResult | None = None
    stage_stopped = False
    stopped_after_stage: str | None = None

    with staged_case(win_case, config=cfg, sync_back=True, cleanup=cleanup_staged, **stage_kw) as run_dir:
        if run_mesh:
            check_mesh_by_region = _execute_multiregion_mesh_steps(
                win_case,
                run_dir,
                region_names,
                region_solvers,
                config=cfg,
                stream_callback=stream_callback,
                timeout=timeout,
                monitor=monitor,
            )
            if monitor is not None and monitor.should_stop_after("meshing"):
                stage_stopped = True
                stopped_after_stage = "meshing"

        if not stage_stopped:
            if n_processors > 1:
                if monitor is not None:
                    monitor.mark_stage_start("decomposePar")
                try:
                    run_command(
                        "decomposePar -allRegions -force",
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
                    stage_stopped = True
                    stopped_after_stage = "decomposePar"
                else:
                    if monitor is not None:
                        monitor.mark_stage_start("solver", is_solver=True)
                    try:
                        res = run_command(
                            f"mpirun -np {int(n_processors)} {exec_name} -parallel",
                            cwd=run_dir,
                            config=cfg,
                            log_file=log_file,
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

                    if monitor is not None:
                        monitor.mark_stage_start("reconstructPar")
                    try:
                        recon_cmd = (
                            "reconstructPar -allRegions -latestTime"
                            if (res is not None and res.early_stopped)
                            else "reconstructPar -allRegions"
                        )
                        run_command(
                            recon_cmd,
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
                        exec_name,
                        cwd=run_dir,
                        config=cfg,
                        log_file=log_file,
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

    if stage_stopped:
        out: dict[str, Any] = {
            "ok": True,
            "exit_code": 0,
            "duration_seconds": round(float(monitor.elapsed_seconds if monitor else 0.0), 3),
            "regions": region_names,
            "region_solvers": region_solvers,
            "check_mesh_by_region": check_mesh_by_region,
            "residuals": {},
            "final_residuals": {},
            "log_file": str(log_file),
            "case_dir": str(win_case),
            "early_stopped": False,
            "stage_stopped": True,
            "stopped_after_stage": stopped_after_stage,
        }
        return out

    assert res is not None
    residuals = parse_residuals(res.stdout)
    payload: dict[str, Any] = {
        "ok": bool(res.ok),
        "exit_code": int(res.returncode),
        "duration_seconds": round(float(res.duration_seconds), 3),
        "regions": region_names,
        "region_solvers": region_solvers,
        "check_mesh_by_region": check_mesh_by_region,
        "residuals": residuals,
        "final_residuals": {k: v[-1] for k, v in residuals.items() if v},
        "result_time": written_time_directory(win_case, res.stdout) if res.ok else None,
        "log_file": str(log_file),
        "case_dir": str(win_case),
        "early_stopped": bool(res.early_stopped),
        "stage_stopped": False,
    }
    if res.early_stopped and monitor is not None and monitor.early_stop_time is not None:
        payload["early_stop_time"] = monitor.early_stop_time
    return payload


__all__ = [
    "SUPPORTED_MULTIREGION_SOLVERS",
    "build_create_zones_dict",
    "build_multiregion_block_mesh_dict",
    "build_multiregion_control_dict",
    "build_multiregion_root_fv_schemes",
    "build_multiregion_root_fv_solution",
    "parse_region_solvers",
    "run_multiregion_case",
    "run_multiregion_mesh",
    "write_multiregion_case",
]
