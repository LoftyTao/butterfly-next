"""Dual OpenFOAM dialect adapter (Foundation v13 primary + ESI v2406/v2412 compatibility).

Encapsulates syntax, dictionary naming, solver command lines, turbulence/property
files, surface feature extraction, ABL wall functions, and post-processing function
object differences between OpenFOAM Foundation (v12/v13) and OpenFOAM ESI (v2406/v2412).
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Mapping, Sequence

from .foamfile import (
    DIM_GRAVITY,
    DIM_KINEMATIC_VISCOSITY,
    FoamDimension,
    FoamDimensionedValue,
    FoamFile,
    FoamHeader,
    FoamList,
    FoamQuoted,
    FoamUniform,
)


SUPPORTED_DIALECTS = (
    "foundation_v13",
    "foundation_v12",
    "esi_v2412",
    "esi_v2406",
)


def apply_linear_tolerance(solvers: Mapping[str, Any], tolerance: float | None) -> None:
    """Override absolute matrix tolerances without changing relTol or outer targets."""
    if tolerance is None:
        return
    if isinstance(tolerance, bool) or not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError("linear_tolerance must be a finite positive number.")
    for settings in solvers.values():
        if isinstance(settings, dict) and "tolerance" in settings:
            settings["tolerance"] = tolerance


@dataclass(frozen=True)
class SolverDispatch:
    """Resolved solver invocation and controlDict entry for a dialect."""

    control_dict_key: str  # "solver" (Foundation v12/13) or "application" (ESI)
    control_dict_value: str
    command: tuple[str, ...]
    compressible: bool = False
    buoyant: bool = False
    steady: bool = True


@dataclass(frozen=True)
class OpenFOAMDialect:
    """Adapter encapsulating OpenFOAM dialect syntax and CLI conventions."""

    name: str
    family: str  # "foundation" or "esi"
    version: str
    geometry_subdir: str
    turbulence_dict: str
    incompressible_props_dict: str
    compressible_props_dict: str
    fv_options_dict: str
    fv_models_dict: str | None
    surface_features_cmd: str
    surface_features_dict: str
    post_process_cmd: str
    sampled_set_cloud_type: str
    cutting_plane_type: str
    streamlines_type: str
    sampling_lib: str
    field_fo_lib: str
    atm_nut_wall_function: str
    snappy_trisurface_type: str
    snappy_box_type: str
    include_header_version: bool
    multi_region_executable: str = "foamMultiRun"
    solid_thermo_type: str = "heSolidThermo"
    coupled_temp_bc: str = "coupledTemperature"
    zone_tool: str = "createZones"

    @property
    def is_foundation(self) -> bool:
        return self.family == "foundation"

    @property
    def is_esi(self) -> bool:
        return self.family == "esi"

    def make_header(
        self,
        foam_object: str,
        foam_class: str = "dictionary",
        location: str | None = None,
    ) -> FoamHeader:
        """Build a dialect-appropriate OpenFOAM dictionary FoamHeader."""
        return FoamHeader(
            foam_class=foam_class,
            foam_object=foam_object,
            location=location,
            include_version=self.include_header_version,
        )

    def make_file(
        self,
        foam_object: str,
        data: dict[str, Any],
        foam_class: str = "dictionary",
        location: str | None = None,
    ) -> FoamFile:
        """Wrap dictionary data in a dialect-appropriate FoamFile."""
        return FoamFile(
            header=self.make_header(foam_object, foam_class=foam_class, location=location),
            data=data,
            dialect_family=self.family,
            dialect_version=self.version,
        )

    def resolve_solver(
        self,
        solver_name: str,
        *,
        steady: bool = True,
        buoyant: bool = False,
        compressible: bool = False,
    ) -> SolverDispatch:
        """Map a canonical solver name/intent to dialect-exact controlDict + CLI."""
        key = solver_name.strip()
        lower = key.lower()

        if lower == "potentialfoam":
            return SolverDispatch(
                control_dict_key="application",
                control_dict_value="potentialFoam",
                command=("potentialFoam",),
                compressible=False,
                buoyant=False,
                steady=True,
            )

        if lower in ("urbanmicroclimate", "urbanmicroclimatefoam", "umcf"):
            if self.is_foundation:
                return SolverDispatch(
                    control_dict_key="solver",
                    control_dict_value="urbanMicroclimate",
                    command=("foamRun", "-solver", "urbanMicroclimate"),
                    compressible=True,
                    buoyant=True,
                    steady=steady,
                )
            return SolverDispatch(
                control_dict_key="application",
                control_dict_value="urbanMicroclimateFoam",
                command=("urbanMicroclimateFoam",),
                compressible=True,
                buoyant=True,
                steady=steady,
            )

        if lower == "multicomponentfluid":
            if self.is_foundation:
                return SolverDispatch(
                    control_dict_key="solver",
                    control_dict_value="multicomponentFluid",
                    command=("foamRun", "-solver", "multicomponentFluid"),
                    compressible=True,
                    buoyant=True,
                    steady=steady,
                )
            app = "buoyantSimpleFoam" if steady else "buoyantPimpleFoam"
            return SolverDispatch(
                control_dict_key="application",
                control_dict_value=app,
                command=(app,),
                compressible=True,
                buoyant=True,
                steady=steady,
            )

        # Buoyant / compressible thermal solvers
        is_buoyant_name = lower in (
            "fluid",
            "buoyantsimplefoam",
            "buoyantpimplefoam",
            "buoyantboussinesqsimplefoam",
            "buoyantboussinesqpimplefoam",
        )
        is_boussinesq = "boussinesq" in lower
        eff_buoyant = buoyant or is_buoyant_name
        eff_compressible = compressible or (eff_buoyant and not is_boussinesq) or (
            self.is_foundation and eff_buoyant
        )

        if self.is_foundation:
            if eff_buoyant or lower == "fluid":
                module = "fluid"
            elif lower == "isothermalfluid":
                module = "isothermalFluid"
                eff_compressible = True
            else:
                module = "incompressibleFluid"
                eff_compressible = False
            return SolverDispatch(
                control_dict_key="solver",
                control_dict_value=module,
                command=("foamRun", "-solver", module),
                compressible=eff_compressible,
                buoyant=eff_buoyant,
                steady=steady,
            )

        # OpenFOAM ESI family
        if eff_buoyant:
            if is_boussinesq and not compressible:
                app = "buoyantBoussinesqSimpleFoam" if steady else "buoyantBoussinesqPimpleFoam"
            else:
                app = "buoyantSimpleFoam" if steady else "buoyantPimpleFoam"
            return SolverDispatch(
                control_dict_key="application",
                control_dict_value=app,
                command=(app,),
                compressible=not is_boussinesq,
                buoyant=True,
                steady=steady,
            )
        app = "simpleFoam" if steady else "pimpleFoam"
        return SolverDispatch(
            control_dict_key="application",
            control_dict_value=app,
            command=(app,),
            compressible=False,
            buoyant=False,
            steady=steady,
        )

    # ------------------------------------------------------------------
    # Standard dictionary builders
    # ------------------------------------------------------------------

    def build_incompressible_properties(
        self,
        kinematic_viscosity: float = 1.5e-5,
        *,
        boussinesq: bool = False,
        beta: float = 3.33e-3,
        t_ref: float = 293.15,
        prandtl: float = 0.71,
        prandtl_t: float = 0.85,
    ) -> tuple[str, FoamFile]:
        """Build `constant/physicalProperties` (OF13) or `constant/transportProperties` (ESI)."""
        if self.is_foundation:
            data: dict[str, Any] = {
                "viscosityModel": "constant",
                "nu": kinematic_viscosity,
            }
            return (
                f"constant/{self.incompressible_props_dict}",
                self.make_file(self.incompressible_props_dict, data, location="constant"),
            )

        data = {
            "transportModel": "Newtonian",
            "nu": FoamDimensionedValue("nu", DIM_KINEMATIC_VISCOSITY, kinematic_viscosity),
        }
        if boussinesq:
            data["beta"] = FoamDimensionedValue("beta", FoamDimension(0, 0, 0, -1, 0, 0, 0), beta)
            data["TRef"] = FoamDimensionedValue("TRef", FoamDimension(0, 0, 0, 1, 0, 0, 0), t_ref)
            data["Pr"] = FoamDimensionedValue("Pr", FoamDimension(0, 0, 0, 0, 0, 0, 0), prandtl)
            data["Prt"] = FoamDimensionedValue("Prt", FoamDimension(0, 0, 0, 0, 0, 0, 0), prandtl_t)
        return (
            f"constant/{self.incompressible_props_dict}",
            self.make_file(self.incompressible_props_dict, data, location="constant"),
        )

    def build_thermophysical_properties(
        self,
        *,
        mol_weight: float = 28.96,
        cp: float = 1005.0,
        mu: float = 1.82e-5,
        prandtl: float = 0.71,
        p_ref: float = 101325.0,
        rho0: float = 1.225,
        t0: float = 293.15,
        beta: float = 3.3e-3,
        equation_of_state: str = "incompressiblePerfectGas",
    ) -> tuple[str, FoamFile]:
        """Build `constant/physicalProperties` (OF13) or `constant/thermophysicalProperties` (ESI)."""
        thermo_type: dict[str, Any] = {
            "type": "heRhoThermo",
            "mixture": "pureMixture",
            "transport": "const",
            "thermo": "hConst",
            "equationOfState": equation_of_state,
            "specie": "specie",
            "energy": "sensibleEnthalpy",
        }
        hf_key = "hf" if self.is_foundation else "Hf"
        mixture: dict[str, Any] = {
            "specie": {"molWeight": mol_weight},
            "thermodynamics": {"Cp": cp, hf_key: 0},
            "transport": {"mu": mu, "Pr": prandtl},
        }
        if equation_of_state == "incompressiblePerfectGas":
            mixture["equationOfState"] = {"pRef": p_ref}
        elif equation_of_state == "Boussinesq":
            mixture["equationOfState"] = {
                "rho0": rho0,
                "T0": t0,
                "beta": beta,
            }
        data = {"thermoType": thermo_type, "mixture": mixture}
        return (
            f"constant/{self.compressible_props_dict}",
            self.make_file(self.compressible_props_dict, data, location="constant"),
        )

    def build_gravity_file(
        self, gravity: Sequence[float] = (0.0, 0.0, -9.81)
    ) -> tuple[str, FoamFile]:
        """Build the constant/g gravitational acceleration uniformDimensionedVectorField."""
        data = {
            "dimensions": DIM_GRAVITY,
            "value": tuple(gravity),
        }
        return (
            "constant/g",
            self.make_file(
                "g", data, foam_class="uniformDimensionedVectorField", location="constant"
            ),
        )

    def build_turbulence_dict(
        self,
        regime: str = "RAS",
        model: str = "kOmegaSST",
        *,
        turbulence: bool = True,
        print_coeffs: bool = True,
        delta: str = "cubeRootVol",
        extra_coeffs: Mapping[str, Any] | None = None,
        nut_max_coeff: float | None = None,
    ) -> tuple[str, FoamFile]:
        """Build `constant/momentumTransport` (Foundation) or `constant/turbulenceProperties` (ESI)."""
        norm_regime = regime.strip()
        if nut_max_coeff is not None:
            if (self.name != "foundation_v13" or norm_regime.upper() != "RAS"
                    or model not in ("kEpsilon", "RNGkEpsilon", "realizableKE", "kOmegaSST")):
                raise ValueError("nutMaxCoeff requires Foundation v13 k-epsilon or kOmegaSST.")
            if isinstance(nut_max_coeff, bool) or not math.isfinite(nut_max_coeff) or nut_max_coeff <= 0:
                raise ValueError("nutMaxCoeff must be a finite positive number.")
        if norm_regime.lower() == "laminar":
            data: dict[str, Any] = {"simulationType": "laminar"}
        elif norm_regime.upper() == "LES":
            les_block: dict[str, Any] = {
                "model" if self.is_foundation else "LESModel": model,
                "turbulence": turbulence,
                "printCoeffs": print_coeffs,
                "delta": delta,
                "cubeRootVolCoeffs": {"deltaCoeff": 1},
            }
            if extra_coeffs:
                les_block[f"{model}Coeffs"] = dict(extra_coeffs)
            data = {"simulationType": "LES", "LES": les_block}
        else:
            ras_block: dict[str, Any] = {
                "model" if self.is_foundation else "RASModel": model,
                "turbulence": turbulence,
                "printCoeffs": print_coeffs,
            }
            if nut_max_coeff is not None:
                ras_block["nutMaxCoeff"] = nut_max_coeff
            if extra_coeffs:
                ras_block[f"{model}Coeffs"] = dict(extra_coeffs)
            data = {"simulationType": "RAS", "RAS": ras_block}

        return (
            f"constant/{self.turbulence_dict}",
            self.make_file(self.turbulence_dict, data, location="constant"),
        )

    def build_surface_features_dict(
        self,
        surface_files: Sequence[str],
        included_angle: float = 150.0,
    ) -> tuple[str, FoamFile]:
        """Build `system/surfaceFeaturesDict` (OF13) or `system/surfaceFeatureExtractDict` (ESI)."""
        if self.is_foundation:
            data: dict[str, Any] = {
                "surfaces": FoamList([FoamQuoted(s) for s in surface_files], multiline=True),
                "includedAngle": included_angle,
                "subsetFeatures": {
                    "nonManifoldEdges": False,
                    "openEdges": True,
                },
            }
            return (
                f"system/{self.surface_features_dict}",
                self.make_file(self.surface_features_dict, data, location="system"),
            )

        data = {}
        for surf in surface_files:
            data[surf] = {
                "extractionMethod": "extractFromSurface",
                "extractFromSurfaceCoeffs": {"includedAngle": included_angle},
                "writeObj": True,
            }
        return (
            f"system/{self.surface_features_dict}",
            self.make_file(self.surface_features_dict, data, location="system"),
        )

    def build_scalar_transport_functions(
        self,
        field_name: str = "CO2",
        *,
        diffusivity: float = 1.6e-5,
    ) -> tuple[str, FoamFile]:
        """Build ``system/functions`` for passive scalar transport (e.g. indoor CO2).

        - Foundation v12/v13: emits ``#includeFunc scalarTransport(CO2, diffusivity=constant, D=...)``.
        - ESI v2406/v2412: emits ``functions { scalarTransport { type scalarTransport; ... } }``.
        """
        if self.is_foundation:
            ff = FoamFile(
                header=self.make_header("functions", location="system"),
                data={},
                preamble=[
                    f"#includeFunc scalarTransport({field_name}, diffusivity=constant, D={float(diffusivity):g})"
                ],
                dialect_family=self.family,
                dialect_version=self.version,
            )
            return ("system/functions", ff)

        data: dict[str, Any] = {
            "functions": {
                "scalarTransport": {
                    "type": "scalarTransport",
                    "libs": FoamList([FoamQuoted("libsolverFunctionObjects.so")]),
                    "field": field_name,
                    "D": float(diffusivity),
                    "writeControl": "writeTime",
                }
            }
        }
        return ("system/functions", self.make_file("functions", data, location="system"))

    def build_chemistry_properties(
        self,
        *,
        chemistry: bool = False,
    ) -> tuple[str, FoamFile]:
        """Build ``constant/chemistryProperties`` (e.g. chemistry off for multicomponentFluid)."""
        data: dict[str, Any] = {
            "chemistryType": {"solver": "none"},
            "chemistry": chemistry,
        }
        return (
            "constant/chemistryProperties",
            self.make_file("chemistryProperties", data, location="constant"),
        )

    def build_fv_constraints(
        self,
        *,
        limit_temperature: tuple[float, float] | None = None,
        limit_pressure_factors: tuple[float, float] | None = None,
    ) -> tuple[str, FoamFile]:
        """Build `system/fvConstraints` (OF13) or `system/fvOptions` (ESI)."""
        data: dict[str, Any] = {}
        if limit_temperature is not None:
            t_min, t_max = limit_temperature
            if self.is_foundation:
                data["limitT"] = {
                    "type": "limitTemperature",
                    "cellZone": "all",
                    "min": t_min,
                    "max": t_max,
                }
            else:
                data["limitT"] = {
                    "type": "limitTemperature",
                    "active": True,
                    "selectionMode": "all",
                    "min": t_min,
                    "max": t_max,
                }
        if limit_pressure_factors is not None and self.is_foundation:
            f_min, f_max = limit_pressure_factors
            data["limitp"] = {
                "type": "limitPressure",
                "minFactor": f_min,
                "maxFactor": f_max,
            }
        return (
            f"system/{self.fv_options_dict}",
            self.make_file(self.fv_options_dict, data, location="system"),
        )

    def build_sets_function_object(
        self,
        name: str,
        fields: Sequence[str],
        points: Sequence[Sequence[float]],
        *,
        set_name: str = "cloud",
        interpolation_scheme: str = "cellPoint",
        set_format: str = "raw",
        axis: str = "xyz",
    ) -> FoamFile:
        """Build a decoupled `sets` post-processing function object dictionary."""
        pts_list = FoamList([tuple(p) for p in points], multiline=True)
        if self.is_foundation:
            set_entry: dict[str, Any] = {
                "type": self.sampled_set_cloud_type,  # "points"
                "ordered": False,
                "axis": axis,
                "points": pts_list,
            }
        else:
            set_entry = {
                "type": self.sampled_set_cloud_type,  # "cloud"
                "axis": axis,
                "points": pts_list,
            }

        data: dict[str, Any] = {
            "type": "sets",
            "libs": FoamList([FoamQuoted(self.sampling_lib)]),
            "writeControl": "writeTime",
            "interpolationScheme": interpolation_scheme,
            "setFormat": set_format,
            "fields": FoamList(list(fields)),
            # Foundation 12 reads a list of named dictionaries. Version 13
            # reads a dictionary directly. Both use the points sampledSet.
            "sets": (FoamList([set_name, set_entry], multiline=True)
                     if self.name == "foundation_v12" else {set_name: set_entry}),
        }
        return self.make_file(name, data, location="system")

    def build_surfaces_function_object(
        self,
        name: str,
        fields: Sequence[str],
        surfaces_spec: Mapping[str, Mapping[str, Any]],
        *,
        surface_format: str = "vtk",
        interpolation_scheme: str = "cellPoint",
    ) -> FoamFile:
        """Build a `surfaces` post-processing function object (`cutPlane`/`isoSurface`/`patch`)."""
        formatted_surfaces: dict[str, Any] = {}
        for s_name, spec in surfaces_spec.items():
            kind = spec.get("kind", spec.get("type", "cuttingPlane"))
            if kind in ("cuttingPlane", "cutPlane"):
                pt = tuple(spec["point"])
                normal = tuple(spec["normal"])
                if self.is_foundation:
                    formatted_surfaces[s_name] = {
                        "type": self.cutting_plane_type,
                        "interpolate": bool(spec.get("interpolate", True)),
                        "planeType": "pointAndNormal",
                        "point": pt,
                        "normal": normal,
                    }
                else:
                    formatted_surfaces[s_name] = {
                        "type": self.cutting_plane_type,
                        "interpolate": bool(spec.get("interpolate", True)),
                        "planeType": "pointAndNormal",
                        "pointAndNormalDict": {"point": pt, "normal": normal},
                    }
            elif kind == "isoSurface":
                formatted_surfaces[s_name] = {
                    "type": "isoSurface",
                    "interpolate": bool(spec.get("interpolate", True)),
                    "isoField": spec["isoField"],
                    "isoValue": spec["isoValue"],
                }
            elif kind == "patch":
                patches = spec["patches"]
                formatted_surfaces[s_name] = {
                    "type": "patch",
                    "interpolate": bool(spec.get("interpolate", True)),
                    "patches": FoamList([FoamQuoted(p) for p in patches]),
                }
            else:
                formatted_surfaces[s_name] = dict(spec)

        data: dict[str, Any] = {
            "type": "surfaces",
            "libs": FoamList([FoamQuoted(self.sampling_lib)]),
            "writeControl": "writeTime",
            "surfaceFormat": surface_format,
            "interpolationScheme": interpolation_scheme,
            "fields": FoamList(list(fields)),
            "surfaces": formatted_surfaces,
        }
        return self.make_file(name, data, location="system")

    def build_streamlines_function_object(
        self,
        name: str,
        seed_points: Sequence[Sequence[float]],
        *,
        fields: Sequence[str] = ("U", "p"),
        velocity_field: str = "U",
        direction: str = "both",
        life_time: int = 10000,
        n_sub_cycle: int = 5,
        set_format: str = "vtk",
    ) -> FoamFile:
        """Build a `streamlines` (OF13) / `streamLines` (ESI) function object."""
        seed_block: dict[str, Any] = {
            "type": self.sampled_set_cloud_type,
            "axis": "xyz",
            "points": FoamList([tuple(p) for p in seed_points], multiline=True),
        }
        if self.is_foundation:
            seed_block["ordered"] = False
            data: dict[str, Any] = {
                "type": self.streamlines_type,
                "libs": FoamList([FoamQuoted(self.field_fo_lib)]),
                "writeControl": "writeTime",
                "setFormat": set_format,
                "U": velocity_field,
                "fields": FoamList(list(fields)),
                "direction": direction,
                "lifeTime": life_time,
                "nSubCycle": n_sub_cycle,
                "cloud": "particleTracks",
                "seedSampleSet": seed_block,
            }
        else:
            data = {
                "type": self.streamlines_type,
                "libs": FoamList([FoamQuoted(self.field_fo_lib)]),
                "writeControl": "writeTime",
                "setFormat": set_format,
                "U": velocity_field,
                "fields": FoamList(list(fields)),
                "direction": direction,
                "lifeTime": life_time,
                "nSubCycle": n_sub_cycle,
                "cloudName": "particleTracks",
                "seedSampleSet": seed_block,
            }
        return self.make_file(name, data, location="system")

    def build_field_average_function_object(
        self,
        name: str = "fieldAverage",
        fields: Sequence[str] = ("U", "p"),
        *,
        mean: bool = True,
        prime2_mean: bool = True,
        base: str = "time",
    ) -> FoamFile:
        """Build a `fieldAverage` function object for transient/LES statistics."""
        field_entries = {
            f: {"mean": mean, "prime2Mean": prime2_mean, "base": base}
            for f in fields
        }
        data: dict[str, Any] = {
            "type": "fieldAverage",
            "libs": FoamList([FoamQuoted(self.field_fo_lib)]),
            "writeControl": "writeTime",
            "fields": field_entries,
        }
        return self.make_file(name, data, location="system")

    def post_process_command(
        self,
        func_name: str,
        *,
        latest_time: bool = True,
        time: str | None = None,
        region: str | None = None,
    ) -> list[str]:
        """Return the OpenFOAM foamPostProcess command tokens for a functionObject."""
        cmd = [self.post_process_cmd, "-func", func_name]
        if time is not None:
            cmd.extend(["-time", str(time)])
        elif latest_time:
            cmd.append("-latestTime")
        if region:
            cmd.extend(["-region", region])
        return cmd


FOUNDATION_V13 = OpenFOAMDialect(
    name="foundation_v13",
    family="foundation",
    version="13",
    geometry_subdir="constant/geometry",
    turbulence_dict="momentumTransport",
    incompressible_props_dict="physicalProperties",
    compressible_props_dict="physicalProperties",
    fv_options_dict="fvConstraints",
    fv_models_dict="fvModels",
    surface_features_cmd="surfaceFeatures",
    surface_features_dict="surfaceFeaturesDict",
    post_process_cmd="foamPostProcess",
    sampled_set_cloud_type="points",
    cutting_plane_type="cutPlane",
    streamlines_type="streamlines",
    sampling_lib="libsampling.so",
    field_fo_lib="libfieldFunctionObjects.so",
    atm_nut_wall_function="nutkAtmRoughWallFunction",
    snappy_trisurface_type="triSurface",
    snappy_box_type="box",
    include_header_version=False,
    multi_region_executable="foamMultiRun",
    solid_thermo_type="heSolidThermo",
    coupled_temp_bc="coupledTemperature",
    zone_tool="createZones",
)

FOUNDATION_V12 = OpenFOAMDialect(
    name="foundation_v12",
    family="foundation",
    version="12",
    geometry_subdir="constant/triSurface",
    turbulence_dict="momentumTransport",
    incompressible_props_dict="physicalProperties",
    compressible_props_dict="physicalProperties",
    fv_options_dict="fvConstraints",
    fv_models_dict="fvModels",
    surface_features_cmd="surfaceFeatures",
    surface_features_dict="surfaceFeaturesDict",
    post_process_cmd="foamPostProcess",
    sampled_set_cloud_type="points",
    cutting_plane_type="cutPlane",
    streamlines_type="streamlines",
    sampling_lib="libsampling.so",
    field_fo_lib="libfieldFunctionObjects.so",
    atm_nut_wall_function="nutkAtmRoughWallFunction",
    snappy_trisurface_type="triSurface",
    snappy_box_type="box",
    include_header_version=False,
    multi_region_executable="foamMultiRun",
    solid_thermo_type="heSolidThermo",
    coupled_temp_bc="coupledTemperature",
    zone_tool="createZones",
)

ESI_V2412 = OpenFOAMDialect(
    name="esi_v2412",
    family="esi",
    version="v2412",
    geometry_subdir="constant/triSurface",
    turbulence_dict="turbulenceProperties",
    incompressible_props_dict="transportProperties",
    compressible_props_dict="thermophysicalProperties",
    fv_options_dict="fvOptions",
    fv_models_dict=None,
    surface_features_cmd="surfaceFeatureExtract",
    surface_features_dict="surfaceFeatureExtractDict",
    post_process_cmd="postProcess",
    sampled_set_cloud_type="cloud",
    cutting_plane_type="cuttingPlane",
    streamlines_type="streamLines",
    sampling_lib="libsampling.so",
    field_fo_lib="libfieldFunctionObjects.so",
    atm_nut_wall_function="atmNutkWallFunction",
    snappy_trisurface_type="triSurfaceMesh",
    snappy_box_type="searchableBox",
    include_header_version=True,
    multi_region_executable="chtMultiRegionFoam",
    solid_thermo_type="heSolidThermo",
    coupled_temp_bc="compressible::turbulentTemperatureCoupledBaffleMixed",
    zone_tool="topoSet",
)

ESI_V2406 = OpenFOAMDialect(
    name="esi_v2406",
    family="esi",
    version="v2406",
    geometry_subdir="constant/triSurface",
    turbulence_dict="turbulenceProperties",
    incompressible_props_dict="transportProperties",
    compressible_props_dict="thermophysicalProperties",
    fv_options_dict="fvOptions",
    fv_models_dict=None,
    surface_features_cmd="surfaceFeatureExtract",
    surface_features_dict="surfaceFeatureExtractDict",
    post_process_cmd="postProcess",
    sampled_set_cloud_type="cloud",
    cutting_plane_type="cuttingPlane",
    streamlines_type="streamLines",
    sampling_lib="libsampling.so",
    field_fo_lib="libfieldFunctionObjects.so",
    atm_nut_wall_function="atmNutkWallFunction",
    snappy_trisurface_type="triSurfaceMesh",
    snappy_box_type="searchableBox",
    include_header_version=True,
    multi_region_executable="chtMultiRegionFoam",
    solid_thermo_type="heSolidThermo",
    coupled_temp_bc="compressible::turbulentTemperatureCoupledBaffleMixed",
    zone_tool="topoSet",
)

_DIALECT_REGISTRY: dict[str, OpenFOAMDialect] = {
    "foundation_v13": FOUNDATION_V13,
    "foundation-v13": FOUNDATION_V13,
    "of13": FOUNDATION_V13,
    "13": FOUNDATION_V13,
    "foundation_v12": FOUNDATION_V12,
    "foundation-v12": FOUNDATION_V12,
    "of12": FOUNDATION_V12,
    "12": FOUNDATION_V12,
    "esi_v2412": ESI_V2412,
    "esi-v2412": ESI_V2412,
    "v2412": ESI_V2412,
    "esi_v2406": ESI_V2406,
    "esi-v2406": ESI_V2406,
    "v2406": ESI_V2406,
}


def get_dialect(name: str | OpenFOAMDialect = "foundation_v13") -> OpenFOAMDialect:
    """Resolve a dialect name (or existing dialect instance) to an :class:`OpenFOAMDialect`."""
    if isinstance(name, OpenFOAMDialect):
        return name
    key = name.strip().lower()
    if key in _DIALECT_REGISTRY:
        return _DIALECT_REGISTRY[key]
    raise ValueError(
        f"Unknown OpenFOAM dialect {name!r}. Supported: {', '.join(SUPPORTED_DIALECTS)}"
    )


def resolve_model_dialect(
    model: Any,
    dialect: OpenFOAMDialect | str | None = None,
) -> OpenFOAMDialect:
    """Resolve effective dialect with precedence: explicit arg > openfoam override > solver_settings > OF13."""
    if dialect is not None:
        return get_dialect(dialect)
    props = getattr(model, "properties", None)
    of_props = getattr(props, "_openfoam", None) if props is not None else None
    if of_props is not None:
        override = getattr(of_props, "dialect_override", None)
        if override:
            return get_dialect(override)
        # Fallback for custom mock openfoam properties objects without dialect_override
        if not hasattr(of_props, "dialect_override"):
            d = getattr(of_props, "dialect", None)
            if d:
                return get_dialect(d)
    ss = getattr(model, "solver_settings", None)
    ss_dialect = getattr(ss, "dialect", None) if ss is not None else None
    if ss_dialect:
        return get_dialect(ss_dialect)
    return FOUNDATION_V13
