"""UMCF domain property models and Butterfly extension property containers.

All serialized dictionaries (``to_dict()`` / ``from_dict()``) match
``butterfly_schema.umcf`` 100% (strict Pydantic v2 ``NoExtraBaseModel``) while
exposing rich Python-side microclimate physics helpers for OpenFOAM v13
``foamRun -solver urbanMicroclimate``, ``calcLAI``, ``solarRayTracingGen``,
multi-region HAM scaffolding, and wind-rose pedestrian comfort.
"""
from __future__ import annotations

from copy import deepcopy
from enum import Enum
import math
from typing import Any, Mapping, Sequence


# Valid enum values matching local liburbanMicroclimate.so & butterfly_schema.umcf
WATER_SURFACE_MODELS = ("none", "fixedTemperature", "mixedLayer")
GRASS_MODELS = ("none", "simpleGrass")
SOIL_MATERIAL_MODELS = ("none", "metadata")
SOLAR_LOAD_MODELS = ("none", "metadata")
VEGETATION_MODELS = ("none", "simplifiedVegetation")

HAM_MATERIAL_MODELS = (
    "AsphaltConcrete",
    "CalciumSilicate",
    "Hamstad1Brick",
    "Hamstad2Concrete",
    "Hamstad3Insulation",
    "Hamstad4Mortar",
    "Hamstad4Plaster",
    "Impermeable",
    "OSB",
    "PorousAsphalt",
    "SabaBrick",
    "Savonnieres",
    "Soil",
    "VanGenuchten",
    "VanGenuchtenVapDiff",
)

LAND_COVER_TYPES = ("building", "pavement", "soil", "grass", "water", "vegetation")
UMCF_ZONE_KINDS = ("air", "solid", "vegetation", "water")
UMCF_SOLVER_MODULES = ("urbanMicroclimate", "bfUrbanHAM")
HAM_MESH_MODES = ("auto", "block_mesh", "snappy_hex_mesh")
COMFORT_CRITERIA_MAP = {
    "lawson_lddc": "lawson_lddc",
    "lawson": "lawson_lddc",
    "nen_8100": "nen_8100",
    "nen8100": "nen_8100",
    "davenport": "davenport",
}


def _unwrap_str(value: Any) -> str:
    if isinstance(value, Enum):
        return str(value.value)
    return str(value)


def _validate_choice(value: Any, valid: Sequence[str], label: str) -> str:
    text = _unwrap_str(value)
    if text not in valid:
        raise ValueError(f"Invalid {label} {text!r}. Expected one of: {', '.join(valid)}")
    return text


def _normalize_comfort_criteria(value: Any) -> str:
    key = _unwrap_str(value).strip().lower().replace("-", "_").replace(" ", "_")
    if key in COMFORT_CRITERIA_MAP:
        return COMFORT_CRITERIA_MAP[key]
    raise ValueError(
        f"Invalid comfort_criteria {value!r}. Expected one of: "
        "lawson_lddc (Lawson_LDDC), nen_8100 (NEN8100), davenport."
    )


def _check_range(
    value: float,
    label: str,
    *,
    gt: float | None = None,
    ge: float | None = None,
    le: float | None = None,
) -> float:
    fval = float(value)
    if gt is not None and not (fval > gt):
        raise ValueError(f"{label} must be > {gt}, got {fval}.")
    if ge is not None and fval < ge:
        raise ValueError(f"{label} must be >= {ge}, got {fval}.")
    if le is not None and fval > le:
        raise ValueError(f"{label} must be <= {le}, got {fval}.")
    return fval


# ---------------------------------------------------------------------------
# 1. Water Surface Properties (`constant/waterSurfaceProperties`)
# ---------------------------------------------------------------------------


class WaterSurfaceFeature:
    """Single water body entry in ``constant/waterSurfaceProperties``."""

    __slots__ = ("patches", "temperature", "depth", "humidity_ratio", "albedo", "emissivity")

    def __init__(
        self,
        patches: Sequence[str],
        temperature: float = 293.15,
        depth: float = 1.0,
        humidity_ratio: float = 0.014,
        *,
        albedo: float = 0.08,
        emissivity: float = 0.96,
    ) -> None:
        patch_list = [str(p) for p in patches]
        if not patch_list:
            raise ValueError("WaterSurfaceFeature requires at least one patch name.")
        self.patches = patch_list
        self.temperature = _check_range(temperature, "temperature", gt=0.0)
        self.depth = _check_range(depth, "depth", gt=0.0)
        self.humidity_ratio = _check_range(humidity_ratio, "humidity_ratio", ge=0.0, le=1.0)
        self.albedo = _check_range(albedo, "albedo", ge=0.0, le=1.0)
        self.emissivity = _check_range(emissivity, "emissivity", ge=0.0, le=1.0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "WaterSurfaceFeature",
            "patches": list(self.patches),
            "temperature": self.temperature,
            "depth": self.depth,
            "humidity_ratio": self.humidity_ratio,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "WaterSurfaceFeature":
        return cls(
            patches=data["patches"],
            temperature=data.get("temperature", 293.15),
            depth=data.get("depth", 1.0),
            humidity_ratio=data.get("humidity_ratio", 0.014),
        )

    def duplicate(self) -> "WaterSurfaceFeature":
        return WaterSurfaceFeature(
            patches=list(self.patches),
            temperature=self.temperature,
            depth=self.depth,
            humidity_ratio=self.humidity_ratio,
            albedo=self.albedo,
            emissivity=self.emissivity,
        )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, WaterSurfaceFeature) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"WaterSurfaceFeature(patches={self.patches!r}, "
            f"T={self.temperature}K, depth={self.depth}m)"
        )


class WaterSurfaceProperties:
    """Model-level configuration for ``constant/waterSurfaceProperties``."""

    __slots__ = (
        "water_surface_model",
        "surfaces",
        "temperature",
        "depth",
        "albedo",
        "emissivity",
    )

    def __init__(
        self,
        water_surface_model: str = "none",
        surfaces: Mapping[str, WaterSurfaceFeature | Mapping[str, Any]] | None = None,
        *,
        temperature: float = 293.15,
        depth: float = 1.0,
        albedo: float = 0.08,
        emissivity: float = 0.96,
    ) -> None:
        self.water_surface_model = _validate_choice(
            water_surface_model, WATER_SURFACE_MODELS, "water_surface_model"
        )
        self.temperature = _check_range(temperature, "temperature", gt=0.0)
        self.depth = _check_range(depth, "depth", gt=0.0)
        self.albedo = _check_range(albedo, "albedo", ge=0.0, le=1.0)
        self.emissivity = _check_range(emissivity, "emissivity", ge=0.0, le=1.0)
        self.surfaces: dict[str, WaterSurfaceFeature] = {}
        if surfaces:
            for name, entry in surfaces.items():
                if isinstance(entry, WaterSurfaceFeature):
                    self.surfaces[str(name)] = entry.duplicate()
                else:
                    self.surfaces[str(name)] = WaterSurfaceFeature.from_dict(entry)

    def add_surface(
        self,
        name: str,
        patches: Sequence[str],
        temperature: float | None = None,
        depth: float | None = None,
        humidity_ratio: float = 0.014,
    ) -> WaterSurfaceFeature:
        """Register a named water surface feature and return it."""
        feat = WaterSurfaceFeature(
            patches=patches,
            temperature=self.temperature if temperature is None else temperature,
            depth=self.depth if depth is None else depth,
            humidity_ratio=humidity_ratio,
            albedo=self.albedo,
            emissivity=self.emissivity,
        )
        self.surfaces[str(name)] = feat
        if self.water_surface_model == "none":
            self.water_surface_model = "fixedTemperature"
        return feat

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "WaterSurfaceProperties",
            "water_surface_model": self.water_surface_model,
            "surfaces": {k: v.to_dict() for k, v in self.surfaces.items()},
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "WaterSurfaceProperties":
        return cls(
            water_surface_model=data.get("water_surface_model", "none"),
            surfaces=data.get("surfaces") or {},
        )

    def duplicate(self) -> "WaterSurfaceProperties":
        return WaterSurfaceProperties(
            water_surface_model=self.water_surface_model,
            surfaces={k: v.duplicate() for k, v in self.surfaces.items()},
            temperature=self.temperature,
            depth=self.depth,
            albedo=self.albedo,
            emissivity=self.emissivity,
        )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, WaterSurfaceProperties) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"WaterSurfaceProperties(model={self.water_surface_model!r}, "
            f"surfaces={list(self.surfaces.keys())})"
        )


# ---------------------------------------------------------------------------
# 2. Grass Properties (`constant/grassProperties`)
# ---------------------------------------------------------------------------


class GrassFeature:
    """Single grass cover entry in ``constant/grassProperties``."""

    __slots__ = (
        "patches",
        "height",
        "leaf_area_index",
        "soil_moisture",
        "stomatal_resistance",
        "roughness",
        "albedo",
    )

    def __init__(
        self,
        patches: Sequence[str],
        height: float = 0.1,
        leaf_area_index: float = 2.0,
        soil_moisture: float = 0.5,
        *,
        stomatal_resistance: float = 100.0,
        roughness: float = 0.03,
        albedo: float = 0.23,
    ) -> None:
        patch_list = [str(p) for p in patches]
        if not patch_list:
            raise ValueError("GrassFeature requires at least one patch name.")
        self.patches = patch_list
        self.height = _check_range(height, "height", ge=0.0)
        self.leaf_area_index = _check_range(leaf_area_index, "leaf_area_index", ge=0.0)
        self.soil_moisture = _check_range(soil_moisture, "soil_moisture", ge=0.0, le=1.0)
        self.stomatal_resistance = _check_range(stomatal_resistance, "stomatal_resistance", ge=0.0)
        self.roughness = _check_range(roughness, "roughness", ge=0.0)
        self.albedo = _check_range(albedo, "albedo", ge=0.0, le=1.0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "GrassFeature",
            "patches": list(self.patches),
            "height": self.height,
            "leaf_area_index": self.leaf_area_index,
            "soil_moisture": self.soil_moisture,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "GrassFeature":
        return cls(
            patches=data["patches"],
            height=data.get("height", 0.1),
            leaf_area_index=data.get("leaf_area_index", 2.0),
            soil_moisture=data.get("soil_moisture", 0.5),
        )

    def duplicate(self) -> "GrassFeature":
        return GrassFeature(
            patches=list(self.patches),
            height=self.height,
            leaf_area_index=self.leaf_area_index,
            soil_moisture=self.soil_moisture,
            stomatal_resistance=self.stomatal_resistance,
            roughness=self.roughness,
            albedo=self.albedo,
        )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, GrassFeature) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"GrassFeature(patches={self.patches!r}, "
            f"LAI={self.leaf_area_index}, h={self.height}m)"
        )


class GrassProperties:
    """Model-level configuration for ``constant/grassProperties``."""

    __slots__ = (
        "grass_model",
        "features",
        "stomatal_resistance",
        "leaf_area_index",
        "roughness",
        "albedo",
    )

    def __init__(
        self,
        grass_model: str = "none",
        features: Mapping[str, GrassFeature | Mapping[str, Any]] | None = None,
        *,
        stomatal_resistance: float = 100.0,
        leaf_area_index: float = 2.0,
        roughness: float = 0.03,
        albedo: float = 0.23,
    ) -> None:
        self.grass_model = _validate_choice(grass_model, GRASS_MODELS, "grass_model")
        self.stomatal_resistance = _check_range(stomatal_resistance, "stomatal_resistance", ge=0.0)
        self.leaf_area_index = _check_range(leaf_area_index, "leaf_area_index", ge=0.0)
        self.roughness = _check_range(roughness, "roughness", ge=0.0)
        self.albedo = _check_range(albedo, "albedo", ge=0.0, le=1.0)
        self.features: dict[str, GrassFeature] = {}
        if features:
            for name, entry in features.items():
                if isinstance(entry, GrassFeature):
                    self.features[str(name)] = entry.duplicate()
                else:
                    self.features[str(name)] = GrassFeature.from_dict(entry)

    def add_feature(
        self,
        name: str,
        patches: Sequence[str],
        height: float = 0.1,
        leaf_area_index: float | None = None,
        soil_moisture: float = 0.5,
    ) -> GrassFeature:
        """Register a named grass evapotranspiration feature and return it."""
        feat = GrassFeature(
            patches=patches,
            height=height,
            leaf_area_index=self.leaf_area_index if leaf_area_index is None else leaf_area_index,
            soil_moisture=soil_moisture,
            stomatal_resistance=self.stomatal_resistance,
            roughness=self.roughness,
            albedo=self.albedo,
        )
        self.features[str(name)] = feat
        if self.grass_model == "none":
            self.grass_model = "simpleGrass"
        return feat

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "GrassProperties",
            "grass_model": self.grass_model,
            "features": {k: v.to_dict() for k, v in self.features.items()},
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "GrassProperties":
        return cls(
            grass_model=data.get("grass_model", "none"),
            features=data.get("features") or {},
        )

    def duplicate(self) -> "GrassProperties":
        return GrassProperties(
            grass_model=self.grass_model,
            features={k: v.duplicate() for k, v in self.features.items()},
            stomatal_resistance=self.stomatal_resistance,
            leaf_area_index=self.leaf_area_index,
            roughness=self.roughness,
            albedo=self.albedo,
        )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, GrassProperties) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"GrassProperties(model={self.grass_model!r}, "
            f"features={list(self.features.keys())})"
        )


# ---------------------------------------------------------------------------
# 3. Soil Material Properties (`constant/soilMaterialProperties`)
# ---------------------------------------------------------------------------


class SoilMaterialFeature:
    """Single soil material entry in ``constant/soilMaterialProperties``."""

    __slots__ = (
        "patches",
        "soil_type",
        "moisture",
        "thermal_conductivity",
        "heat_capacity",
        "density",
        "depth",
        "initial_temperature",
    )

    def __init__(
        self,
        patches: Sequence[str],
        soil_type: str = "loam",
        moisture: float = 0.3,
        *,
        thermal_conductivity: float = 1.2,
        heat_capacity: float = 1200.0,
        density: float = 1600.0,
        depth: float = 1.0,
        initial_temperature: float = 293.15,
    ) -> None:
        patch_list = [str(p) for p in patches]
        if not patch_list:
            raise ValueError("SoilMaterialFeature requires at least one patch name.")
        if not str(soil_type).strip():
            raise ValueError("soil_type must be a non-empty string.")
        self.patches = patch_list
        self.soil_type = str(soil_type)
        self.moisture = _check_range(moisture, "moisture", ge=0.0, le=1.0)
        self.thermal_conductivity = _check_range(thermal_conductivity, "thermal_conductivity", gt=0.0)
        self.heat_capacity = _check_range(heat_capacity, "heat_capacity", gt=0.0)
        self.density = _check_range(density, "density", gt=0.0)
        self.depth = _check_range(depth, "depth", gt=0.0)
        self.initial_temperature = _check_range(initial_temperature, "initial_temperature", gt=0.0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "SoilMaterialFeature",
            "patches": list(self.patches),
            "soil_type": self.soil_type,
            "moisture": self.moisture,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SoilMaterialFeature":
        return cls(
            patches=data["patches"],
            soil_type=data.get("soil_type", "loam"),
            moisture=data.get("moisture", 0.3),
        )

    def duplicate(self) -> "SoilMaterialFeature":
        return SoilMaterialFeature(
            patches=list(self.patches),
            soil_type=self.soil_type,
            moisture=self.moisture,
            thermal_conductivity=self.thermal_conductivity,
            heat_capacity=self.heat_capacity,
            density=self.density,
            depth=self.depth,
            initial_temperature=self.initial_temperature,
        )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, SoilMaterialFeature) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"SoilMaterialFeature(patches={self.patches!r}, "
            f"soil_type={self.soil_type!r}, moisture={self.moisture})"
        )


class SoilMaterialProperties:
    """Model-level configuration for ``constant/soilMaterialProperties``."""

    __slots__ = (
        "soil_material_model",
        "features",
        "thermal_conductivity",
        "heat_capacity",
        "density",
        "depth",
        "initial_temperature",
    )

    def __init__(
        self,
        soil_material_model: str = "none",
        features: Mapping[str, SoilMaterialFeature | Mapping[str, Any]] | None = None,
        *,
        thermal_conductivity: float = 1.2,
        heat_capacity: float = 1200.0,
        density: float = 1600.0,
        depth: float = 1.0,
        initial_temperature: float = 293.15,
    ) -> None:
        self.soil_material_model = _validate_choice(
            soil_material_model, SOIL_MATERIAL_MODELS, "soil_material_model"
        )
        self.thermal_conductivity = _check_range(thermal_conductivity, "thermal_conductivity", gt=0.0)
        self.heat_capacity = _check_range(heat_capacity, "heat_capacity", gt=0.0)
        self.density = _check_range(density, "density", gt=0.0)
        self.depth = _check_range(depth, "depth", gt=0.0)
        self.initial_temperature = _check_range(initial_temperature, "initial_temperature", gt=0.0)
        self.features: dict[str, SoilMaterialFeature] = {}
        if features:
            for name, entry in features.items():
                if isinstance(entry, SoilMaterialFeature):
                    self.features[str(name)] = entry.duplicate()
                else:
                    self.features[str(name)] = SoilMaterialFeature.from_dict(entry)

    def add_feature(
        self,
        name: str,
        patches: Sequence[str],
        soil_type: str = "loam",
        moisture: float = 0.3,
    ) -> SoilMaterialFeature:
        """Register a named soil material feature and return it."""
        feat = SoilMaterialFeature(
            patches=patches,
            soil_type=soil_type,
            moisture=moisture,
            thermal_conductivity=self.thermal_conductivity,
            heat_capacity=self.heat_capacity,
            density=self.density,
            depth=self.depth,
            initial_temperature=self.initial_temperature,
        )
        self.features[str(name)] = feat
        if self.soil_material_model == "none":
            self.soil_material_model = "metadata"
        return feat

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "SoilMaterialProperties",
            "soil_material_model": self.soil_material_model,
            "features": {k: v.to_dict() for k, v in self.features.items()},
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SoilMaterialProperties":
        return cls(
            soil_material_model=data.get("soil_material_model", "none"),
            features=data.get("features") or {},
        )

    def duplicate(self) -> "SoilMaterialProperties":
        return SoilMaterialProperties(
            soil_material_model=self.soil_material_model,
            features={k: v.duplicate() for k, v in self.features.items()},
            thermal_conductivity=self.thermal_conductivity,
            heat_capacity=self.heat_capacity,
            density=self.density,
            depth=self.depth,
            initial_temperature=self.initial_temperature,
        )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, SoilMaterialProperties) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"SoilMaterialProperties(model={self.soil_material_model!r}, "
            f"features={list(self.features.keys())})"
        )


# ---------------------------------------------------------------------------
# 4. Solar Load Properties (`constant/solarLoadProperties`)
# ---------------------------------------------------------------------------


class SolarLoadEntry:
    """Mapped shortwave solar load entry in ``constant/solarLoadProperties``."""

    __slots__ = ("patches", "values", "units")

    def __init__(
        self,
        patches: Sequence[str],
        values: Sequence[float],
        units: str = "W/m2",
    ) -> None:
        patch_list = [str(p) for p in patches]
        if not patch_list:
            raise ValueError("SolarLoadEntry requires at least one patch name.")
        val_list = [float(v) for v in values]
        if not val_list:
            raise ValueError("SolarLoadEntry requires at least one flux value.")
        self.patches = patch_list
        self.values = val_list
        self.units = str(units)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "SolarLoadEntry",
            "patches": list(self.patches),
            "values": list(self.values),
            "units": self.units,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SolarLoadEntry":
        return cls(
            patches=data["patches"],
            values=data["values"],
            units=data.get("units", "W/m2"),
        )

    def duplicate(self) -> "SolarLoadEntry":
        return SolarLoadEntry(
            patches=list(self.patches),
            values=list(self.values),
            units=self.units,
        )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, SolarLoadEntry) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return f"SolarLoadEntry(patches={self.patches!r}, values={self.values!r} {self.units})"


class SolarLoadProperties:
    """Model-level configuration for ``constant/solarLoadProperties`` and ray-tracing."""

    __slots__ = (
        "solar_load_model",
        "loads",
        "direct_irradiance",
        "diffuse_irradiance",
        "solar_direction",
        "sky_temperature",
        "use_ray_tracing",
    )

    def __init__(
        self,
        solar_load_model: str = "none",
        loads: Mapping[str, SolarLoadEntry | Mapping[str, Any]] | None = None,
        *,
        direct_irradiance: float = 600.0,
        diffuse_irradiance: float = 120.0,
        solar_direction: Sequence[float] = (0.0, -0.5, -0.8660254),
        sky_temperature: float = 280.0,
        use_ray_tracing: bool = False,
    ) -> None:
        self.solar_load_model = _validate_choice(
            solar_load_model, SOLAR_LOAD_MODELS, "solar_load_model"
        )
        self.direct_irradiance = _check_range(direct_irradiance, "direct_irradiance", ge=0.0)
        self.diffuse_irradiance = _check_range(diffuse_irradiance, "diffuse_irradiance", ge=0.0)
        if len(solar_direction) != 3:
            raise ValueError("solar_direction must be a 3-element vector (x, y, z).")
        self.solar_direction = (
            float(solar_direction[0]),
            float(solar_direction[1]),
            float(solar_direction[2]),
        )
        self.sky_temperature = _check_range(sky_temperature, "sky_temperature", gt=0.0)
        self.use_ray_tracing = bool(use_ray_tracing)
        self.loads: dict[str, SolarLoadEntry] = {}
        if loads:
            for name, entry in loads.items():
                if isinstance(entry, SolarLoadEntry):
                    self.loads[str(name)] = entry.duplicate()
                else:
                    self.loads[str(name)] = SolarLoadEntry.from_dict(entry)

    def add_load(
        self,
        name: str,
        patches: Sequence[str],
        values: Sequence[float] | float,
        units: str = "W/m2",
    ) -> SolarLoadEntry:
        """Register a named shortwave solar load entry and return it."""
        val_seq = [float(values)] if isinstance(values, (int, float)) else list(values)
        entry = SolarLoadEntry(patches=patches, values=val_seq, units=units)
        self.loads[str(name)] = entry
        if self.solar_load_model == "none":
            self.solar_load_model = "metadata"
        return entry

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "SolarLoadProperties",
            "solar_load_model": self.solar_load_model,
            "loads": {k: v.to_dict() for k, v in self.loads.items()},
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SolarLoadProperties":
        return cls(
            solar_load_model=data.get("solar_load_model", "none"),
            loads=data.get("loads") or {},
        )

    def duplicate(self) -> "SolarLoadProperties":
        return SolarLoadProperties(
            solar_load_model=self.solar_load_model,
            loads={k: v.duplicate() for k, v in self.loads.items()},
            direct_irradiance=self.direct_irradiance,
            diffuse_irradiance=self.diffuse_irradiance,
            solar_direction=self.solar_direction,
            sky_temperature=self.sky_temperature,
            use_ray_tracing=self.use_ray_tracing,
        )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, SolarLoadProperties) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"SolarLoadProperties(model={self.solar_load_model!r}, "
            f"loads={list(self.loads.keys())})"
        )


# ---------------------------------------------------------------------------
# 5. Vegetation Properties (`constant/vegetationProperties` + `calcLAI`)
# ---------------------------------------------------------------------------


class VegetationFeature:
    """Single vegetation canopy feature in ``constant/vegetationProperties``."""

    __slots__ = (
        "patches",
        "height",
        "leaf_area_index",
        "moisture_availability",
        "leaf_area_density",
        "drag_coefficient",
        "leaf_width",
        "stomatal_resistance",
    )

    def __init__(
        self,
        patches: Sequence[str] = (),
        height: float = 6.0,
        leaf_area_index: float = 3.0,
        moisture_availability: float = 0.8,
        leaf_area_density: float | None = None,
        drag_coefficient: float = 0.2,
        *,
        leaf_width: float = 0.05,
        stomatal_resistance: float = 150.0,
    ) -> None:
        self.patches = [str(p) for p in patches]
        self.height = _check_range(height, "height", gt=0.0)
        self.leaf_area_index = _check_range(leaf_area_index, "leaf_area_index", ge=0.0)
        self.moisture_availability = _check_range(
            moisture_availability, "moisture_availability", ge=0.0, le=1.0
        )
        self.leaf_area_density = (
            None
            if leaf_area_density is None
            else _check_range(leaf_area_density, "leaf_area_density", ge=0.0)
        )
        self.drag_coefficient = _check_range(drag_coefficient, "drag_coefficient", ge=0.0)
        self.leaf_width = _check_range(leaf_width, "leaf_width", gt=0.0)
        self.stomatal_resistance = _check_range(stomatal_resistance, "stomatal_resistance", ge=0.0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "VegetationFeature",
            "patches": list(self.patches),
            "height": self.height,
            "leaf_area_index": self.leaf_area_index,
            "moisture_availability": self.moisture_availability,
            "leaf_area_density": self.leaf_area_density,
            "drag_coefficient": self.drag_coefficient,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "VegetationFeature":
        return cls(
            patches=data.get("patches") or [],
            height=data.get("height", 6.0),
            leaf_area_index=data.get("leaf_area_index", 3.0),
            moisture_availability=data.get("moisture_availability", 0.8),
            leaf_area_density=data.get("leaf_area_density"),
            drag_coefficient=data.get("drag_coefficient", 0.2),
        )

    def duplicate(self) -> "VegetationFeature":
        return VegetationFeature(
            patches=list(self.patches),
            height=self.height,
            leaf_area_index=self.leaf_area_index,
            moisture_availability=self.moisture_availability,
            leaf_area_density=self.leaf_area_density,
            drag_coefficient=self.drag_coefficient,
            leaf_width=self.leaf_width,
            stomatal_resistance=self.stomatal_resistance,
        )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, VegetationFeature) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"VegetationFeature(patches={self.patches!r}, "
            f"LAI={self.leaf_area_index}, Cd={self.drag_coefficient})"
        )


class VegetationProperties:
    """Model-level configuration for ``constant/vegetationProperties`` and ``calcLAI``."""

    __slots__ = (
        "vegetation_model",
        "kc",
        "min_cell_size_factor",
        "features",
        "drag_coefficient",
        "leaf_area_density",
        "leaf_width",
        "stomatal_resistance",
        "transpiration_cooling",
    )

    def __init__(
        self,
        vegetation_model: str = "none",
        kc: float = 0.6,
        min_cell_size_factor: float = 0.5,
        features: Mapping[str, VegetationFeature | Mapping[str, Any]] | None = None,
        *,
        drag_coefficient: float = 0.2,
        leaf_area_density: float = 1.0,
        leaf_width: float = 0.05,
        stomatal_resistance: float = 150.0,
        transpiration_cooling: bool = True,
    ) -> None:
        self.vegetation_model = _validate_choice(
            vegetation_model, VEGETATION_MODELS, "vegetation_model"
        )
        self.kc = _check_range(kc, "kc", gt=0.0)
        self.min_cell_size_factor = _check_range(
            min_cell_size_factor, "min_cell_size_factor", gt=0.0
        )
        self.drag_coefficient = _check_range(drag_coefficient, "drag_coefficient", ge=0.0)
        self.leaf_area_density = _check_range(leaf_area_density, "leaf_area_density", ge=0.0)
        self.leaf_width = _check_range(leaf_width, "leaf_width", gt=0.0)
        self.stomatal_resistance = _check_range(stomatal_resistance, "stomatal_resistance", ge=0.0)
        self.transpiration_cooling = bool(transpiration_cooling)
        self.features: dict[str, VegetationFeature] = {}
        if features:
            for name, entry in features.items():
                if isinstance(entry, VegetationFeature):
                    self.features[str(name)] = entry.duplicate()
                else:
                    self.features[str(name)] = VegetationFeature.from_dict(entry)

    def add_feature(
        self,
        name: str,
        patches: Sequence[str] = (),
        height: float = 6.0,
        leaf_area_index: float = 3.0,
        moisture_availability: float = 0.8,
        leaf_area_density: float | None = None,
        drag_coefficient: float | None = None,
    ) -> VegetationFeature:
        """Register a named porous tree canopy vegetation feature and return it."""
        feat = VegetationFeature(
            patches=patches,
            height=height,
            leaf_area_index=leaf_area_index,
            moisture_availability=moisture_availability,
            leaf_area_density=(
                self.leaf_area_density if leaf_area_density is None else leaf_area_density
            ),
            drag_coefficient=(
                self.drag_coefficient if drag_coefficient is None else drag_coefficient
            ),
            leaf_width=self.leaf_width,
            stomatal_resistance=self.stomatal_resistance,
        )
        self.features[str(name)] = feat
        if self.vegetation_model == "none":
            self.vegetation_model = "simplifiedVegetation"
        return feat

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "VegetationProperties",
            "vegetation_model": self.vegetation_model,
            "kc": self.kc,
            "min_cell_size_factor": self.min_cell_size_factor,
            "features": {k: v.to_dict() for k, v in self.features.items()},
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "VegetationProperties":
        return cls(
            vegetation_model=data.get("vegetation_model", "none"),
            kc=data.get("kc", 0.6),
            min_cell_size_factor=data.get("min_cell_size_factor", 0.5),
            features=data.get("features") or {},
        )

    def duplicate(self) -> "VegetationProperties":
        return VegetationProperties(
            vegetation_model=self.vegetation_model,
            kc=self.kc,
            min_cell_size_factor=self.min_cell_size_factor,
            features={k: v.duplicate() for k, v in self.features.items()},
            drag_coefficient=self.drag_coefficient,
            leaf_area_density=self.leaf_area_density,
            leaf_width=self.leaf_width,
            stomatal_resistance=self.stomatal_resistance,
            transpiration_cooling=self.transpiration_cooling,
        )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, VegetationProperties) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"VegetationProperties(model={self.vegetation_model!r}, "
            f"kc={self.kc}, features={list(self.features.keys())})"
        )


# ---------------------------------------------------------------------------
# 6. HAM Material Properties (Forward-compatible multi-region solid envelope)
# ---------------------------------------------------------------------------


class HAMMaterialProperties:
    """Heat, Air, and Moisture (HAM) solid building/ground material specification."""

    __slots__ = (
        "material_model",
        "density",
        "specific_heat",
        "thermal_conductivity",
        "porosity",
        "thickness_m",
        "n_solid_layers",
        "initial_temperature_k",
        "initial_capillary_pressure",
    )

    def __init__(
        self,
        material_model: str = "AsphaltConcrete",
        density: float = 2200.0,
        specific_heat: float = 920.0,
        thermal_conductivity: float = 1.4,
        porosity: float = 0.15,
        thickness_m: float = 0.3,
        n_solid_layers: int = 10,
        initial_temperature_k: float = 293.15,
        initial_capillary_pressure: float = -1.0e7,
    ) -> None:
        self.material_model = _validate_choice(
            material_model, HAM_MATERIAL_MODELS, "material_model"
        )
        self.density = _check_range(density, "density", gt=0.0)
        self.specific_heat = _check_range(specific_heat, "specific_heat", gt=0.0)
        self.thermal_conductivity = _check_range(
            thermal_conductivity, "thermal_conductivity", gt=0.0
        )
        self.porosity = _check_range(porosity, "porosity", ge=0.0, le=1.0)
        self.thickness_m = _check_range(thickness_m, "thickness_m", gt=0.0)
        n_layers = int(n_solid_layers)
        if n_layers < 1:
            raise ValueError(f"n_solid_layers must be >= 1, got {n_layers}.")
        self.n_solid_layers = n_layers
        self.initial_temperature_k = _check_range(
            initial_temperature_k, "initial_temperature_k", gt=0.0
        )
        self.initial_capillary_pressure = _check_range(
            initial_capillary_pressure, "initial_capillary_pressure", le=0.0
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "HAMMaterialProperties",
            "material_model": self.material_model,
            "density": self.density,
            "specific_heat": self.specific_heat,
            "thermal_conductivity": self.thermal_conductivity,
            "porosity": self.porosity,
            "thickness_m": self.thickness_m,
            "n_solid_layers": self.n_solid_layers,
            "initial_temperature_k": self.initial_temperature_k,
            "initial_capillary_pressure": self.initial_capillary_pressure,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "HAMMaterialProperties":
        return cls(
            material_model=data.get("material_model", "AsphaltConcrete"),
            density=data.get("density", 2200.0),
            specific_heat=data.get("specific_heat", 920.0),
            thermal_conductivity=data.get("thermal_conductivity", 1.4),
            porosity=data.get("porosity", 0.15),
            thickness_m=data.get("thickness_m", 0.3),
            n_solid_layers=data.get("n_solid_layers", 10),
            initial_temperature_k=data.get("initial_temperature_k", 293.15),
            initial_capillary_pressure=data.get("initial_capillary_pressure", -1.0e7),
        )

    def duplicate(self) -> "HAMMaterialProperties":
        return HAMMaterialProperties.from_dict(self.to_dict())

    def __eq__(self, other: object) -> bool:
        return isinstance(other, HAMMaterialProperties) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"HAMMaterialProperties(model={self.material_model!r}, "
            f"thickness={self.thickness_m}m, k={self.thermal_conductivity}W/mK)"
        )


class HAMMaterialLayer:
    """Single porous building or soil material layer for coupled UMCF HAM solid regions."""

    __slots__ = (
        "zone",
        "model",
        "thickness",
        "n_layers",
        "expansion_ratio",
        "density",
        "capacity",
        "conductivity",
        "moisture",
    )

    def __init__(
        self,
        zone: str,
        model: str = "Hamstad5Brick",
        thickness: float = 0.1,
        n_layers: int = 6,
        expansion_ratio: float = 1.2,
        density: float = 1600.0,
        capacity: float = 1000.0,
        conductivity: float = 0.682,
        moisture: float = 0.0,
    ) -> None:
        if not str(zone).strip():
            raise ValueError("HAMMaterialLayer zone must be non-empty.")
        if not str(model).strip():
            raise ValueError("HAMMaterialLayer model must be non-empty.")
        self.zone = str(zone).strip()
        self.model = str(model).strip()
        self.thickness = _check_range(thickness, "thickness", gt=0.0)
        nl = int(n_layers)
        if nl < 1:
            raise ValueError(f"n_layers must be >= 1, got {nl}.")
        self.n_layers = nl
        self.expansion_ratio = _check_range(expansion_ratio, "expansion_ratio", gt=0.0)
        self.density = _check_range(density, "density", gt=0.0)
        self.capacity = _check_range(capacity, "capacity", gt=0.0)
        self.conductivity = _check_range(conductivity, "conductivity", gt=0.0)
        self.moisture = _check_range(moisture, "moisture", ge=0.0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "HAMMaterialLayer",
            "zone": self.zone,
            "model": self.model,
            "thickness": self.thickness,
            "n_layers": self.n_layers,
            "expansion_ratio": self.expansion_ratio,
            "density": self.density,
            "capacity": self.capacity,
            "conductivity": self.conductivity,
            "moisture": self.moisture,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "HAMMaterialLayer":
        return cls(
            zone=data["zone"],
            model=data.get("model", "Hamstad5Brick"),
            thickness=data.get("thickness", 0.1),
            n_layers=data.get("n_layers", 6),
            expansion_ratio=data.get("expansion_ratio", 1.2),
            density=data.get("density", 1600.0),
            capacity=data.get("capacity", 1000.0),
            conductivity=data.get("conductivity", 0.682),
            moisture=data.get("moisture", 0.0),
        )

    def duplicate(self) -> "HAMMaterialLayer":
        return HAMMaterialLayer.from_dict(self.to_dict())

    def __eq__(self, other: object) -> bool:
        return isinstance(other, HAMMaterialLayer) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return f"HAMMaterialLayer(zone={self.zone!r}, model={self.model!r}, t={self.thickness}m)"


class HAMRegionConfig:
    """Coupled porous solid HAM region (building walls/facades or street/ground).

    Grass evapotranspiration and tree canopies are configured via UMCF
    ``GrassProperties`` and ``VegetationProperties`` and coupled automatically.
    """

    __slots__ = (
        "name",
        "materials",
        "bbox",
        "mesh",
        "init_temp_k",
        "init_pc",
        "init_ws",
        "albedo",
        "emissivity",
        "indoor_temp_k",
    )

    def __init__(
        self,
        name: str,
        materials: Sequence[HAMMaterialLayer | Mapping[str, Any]],
        bbox: Sequence[Sequence[float]] | None = None,
        mesh: Mapping[str, Any] | None = None,
        init_temp_k: float = 300.0,
        init_pc: float = -1.0e7,
        init_ws: float = 2.5,
        albedo: float = 0.3,
        emissivity: float = 0.9,
        indoor_temp_k: float = 293.15,
    ) -> None:
        if not str(name).strip():
            raise ValueError("HAMRegionConfig name must be non-empty.")
        self.name = str(name).strip()
        mats: list[HAMMaterialLayer] = []
        for m in materials:
            if isinstance(m, HAMMaterialLayer):
                mats.append(m.duplicate())
            else:
                mats.append(HAMMaterialLayer.from_dict(m))
        if not mats:
            raise ValueError(f"HAMRegionConfig '{self.name}' requires at least one material layer.")
        self.materials = mats
        if bbox is not None:
            self.bbox: tuple[tuple[float, float, float], tuple[float, float, float]] | None = (
                (float(bbox[0][0]), float(bbox[0][1]), float(bbox[0][2])),
                (float(bbox[1][0]), float(bbox[1][1]), float(bbox[1][2])),
            )
        else:
            self.bbox = None
        self.mesh = deepcopy(dict(mesh)) if mesh is not None else None
        self.init_temp_k = _check_range(init_temp_k, "init_temp_k", gt=0.0)
        self.init_pc = _check_range(init_pc, "init_pc", le=0.0)
        self.init_ws = _check_range(init_ws, "init_ws", ge=0.0)
        self.albedo = _check_range(albedo, "albedo", ge=0.0, le=1.0)
        self.emissivity = _check_range(emissivity, "emissivity", ge=0.0, le=1.0)
        self.indoor_temp_k = _check_range(indoor_temp_k, "indoor_temp_k", gt=0.0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "HAMRegionConfig",
            "name": self.name,
            "materials": [m.to_dict() for m in self.materials],
            "bbox": (
                [list(self.bbox[0]), list(self.bbox[1])] if self.bbox is not None else None
            ),
            "mesh": deepcopy(self.mesh) if self.mesh is not None else None,
            "init_temp_k": self.init_temp_k,
            "init_pc": self.init_pc,
            "init_ws": self.init_ws,
            "albedo": self.albedo,
            "emissivity": self.emissivity,
            "indoor_temp_k": self.indoor_temp_k,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "HAMRegionConfig":
        return cls(
            name=data["name"],
            materials=data["materials"],
            bbox=data.get("bbox"),
            mesh=data.get("mesh"),
            init_temp_k=data.get("init_temp_k", 300.0),
            init_pc=data.get("init_pc", -1.0e7),
            init_ws=data.get("init_ws", 2.5),
            albedo=data.get("albedo", 0.3),
            emissivity=data.get("emissivity", 0.9),
            indoor_temp_k=data.get("indoor_temp_k", 293.15),
        )

    def duplicate(self) -> "HAMRegionConfig":
        return HAMRegionConfig.from_dict(self.to_dict())

    def __eq__(self, other: object) -> bool:
        return isinstance(other, HAMRegionConfig) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return f"HAMRegionConfig(name={self.name!r}, layers={len(self.materials)})"


class HAMConstruction:
    """Geometry-free porous multi-layer HAM envelope assembly (wall, roof, or ground)."""

    __slots__ = (
        "identifier",
        "materials",
        "init_temp_k",
        "init_pc",
        "init_ws",
        "albedo",
        "emissivity",
        "indoor_temp_k",
    )

    def __init__(
        self,
        identifier: str = "ham_construction",
        materials: Sequence[HAMMaterialLayer | Mapping[str, Any]] = (),
        init_temp_k: float = 300.0,
        init_pc: float = -1.0e7,
        init_ws: float = 2.5,
        albedo: float = 0.3,
        emissivity: float = 0.9,
        indoor_temp_k: float = 293.15,
    ) -> None:
        if not str(identifier).strip():
            raise ValueError("HAMConstruction identifier must be non-empty.")
        self.identifier = str(identifier).strip()
        mats: list[HAMMaterialLayer] = []
        for m in materials:
            if isinstance(m, HAMMaterialLayer):
                mats.append(m.duplicate())
            else:
                mats.append(HAMMaterialLayer.from_dict(m))
        if not mats or len(mats) > 2:
            raise ValueError(
                f"HAMConstruction '{self.identifier}' requires 1 or 2 material layers, got {len(mats)}."
            )
        self.materials = mats
        self.init_temp_k = _check_range(init_temp_k, "init_temp_k", gt=0.0)
        self.init_pc = _check_range(init_pc, "init_pc", le=0.0)
        self.init_ws = _check_range(init_ws, "init_ws", ge=0.0)
        self.albedo = _check_range(albedo, "albedo", ge=0.0, le=1.0)
        self.emissivity = _check_range(emissivity, "emissivity", ge=0.0, le=1.0)
        self.indoor_temp_k = _check_range(indoor_temp_k, "indoor_temp_k", gt=0.0)

    def with_indoor_temp(self, indoor_temp_k: float | None) -> "HAMConstruction":
        """Return a copy with ``indoor_temp_k`` overridden when provided."""
        dup = self.duplicate()
        if indoor_temp_k is not None:
            dup.indoor_temp_k = _check_range(indoor_temp_k, "indoor_temp_k", gt=0.0)
        return dup

    def signature(self) -> tuple[Any, ...]:
        """Return a canonical value signature for grouping identical HAM regions."""
        mat_sig = tuple(
            (
                m.model,
                round(m.thickness, 6),
                m.n_layers,
                round(m.expansion_ratio, 6),
                round(m.density, 6),
                round(m.capacity, 6),
                round(m.conductivity, 6),
                round(m.moisture, 6),
            )
            for m in self.materials
        )
        return (
            mat_sig,
            round(self.init_temp_k, 4),
            round(self.init_pc, 2),
            round(self.init_ws, 4),
            round(self.albedo, 4),
            round(self.emissivity, 4),
            round(self.indoor_temp_k, 4),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "HAMConstruction",
            "identifier": self.identifier,
            "materials": [m.to_dict() for m in self.materials],
            "init_temp_k": self.init_temp_k,
            "init_pc": self.init_pc,
            "init_ws": self.init_ws,
            "albedo": self.albedo,
            "emissivity": self.emissivity,
            "indoor_temp_k": self.indoor_temp_k,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "HAMConstruction":
        return cls(
            identifier=data.get("identifier", "ham_construction"),
            materials=data["materials"],
            init_temp_k=data.get("init_temp_k", 300.0),
            init_pc=data.get("init_pc", -1.0e7),
            init_ws=data.get("init_ws", 2.5),
            albedo=data.get("albedo", 0.3),
            emissivity=data.get("emissivity", 0.9),
            indoor_temp_k=data.get("indoor_temp_k", 293.15),
        )

    def duplicate(self) -> "HAMConstruction":
        return HAMConstruction.from_dict(self.to_dict())

    def __eq__(self, other: object) -> bool:
        return isinstance(other, HAMConstruction) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return f"HAMConstruction(id={self.identifier!r}, layers={len(self.materials)})"


def _build_ham_set_presets() -> dict[str, dict[str, Any]]:
    """Canonical UMCF-HAM construction set presets aligned with official UMCF tutorials."""
    brick_10 = HAMMaterialLayer(
        zone="wall_layer1", model="Hamstad5Brick", thickness=0.10, n_layers=10,
        expansion_ratio=1.2, density=1600.0, capacity=1000.0, conductivity=0.682,
    )
    insul_08 = HAMMaterialLayer(
        zone="wall_layer2", model="Hamstad5Insulation", thickness=0.08, n_layers=4,
        expansion_ratio=1.0, density=73.9, capacity=1000.0, conductivity=0.034,
    )
    brick_09 = HAMMaterialLayer(
        zone="brick", model="Hamstad5Brick", thickness=0.09, n_layers=10,
        expansion_ratio=1.2, density=1600.0, capacity=1000.0, conductivity=0.682,
    )
    brick_street = HAMMaterialLayer(
        zone="brick", model="Hamstad5Brick", thickness=0.10, n_layers=10,
        expansion_ratio=1.2, density=1600.0, capacity=1000.0, conductivity=0.682,
    )
    conc_10 = HAMMaterialLayer(
        zone="ground_layer1", model="HamstadConcrete", thickness=0.10, n_layers=6,
        expansion_ratio=1.2, density=1980.0, capacity=820.0, conductivity=1.35,
    )
    soil_190 = HAMMaterialLayer(
        zone="ground_layer2", model="Soil", thickness=1.90, n_layers=14,
        expansion_ratio=1.2, density=1150.0, capacity=650.0, conductivity=1.5,
    )
    soil_canyon_190 = HAMMaterialLayer(
        zone="soil", model="Soil", thickness=1.90, n_layers=12,
        expansion_ratio=1.2, density=1150.0, capacity=650.0, conductivity=1.5,
    )
    soil_grass_200 = HAMMaterialLayer(
        zone="soil", model="Soil", thickness=2.0, n_layers=16,
        expansion_ratio=1.2, density=1150.0, capacity=650.0, conductivity=1.5,
    )
    conc_wall = HAMMaterialLayer(
        zone="wall_layer1", model="Concrete", thickness=0.15, n_layers=8,
        expansion_ratio=1.2, density=2300.0, capacity=880.0, conductivity=1.6,
    )
    insul_10 = HAMMaterialLayer(
        zone="wall_layer2", model="Hamstad5Insulation", thickness=0.10, n_layers=4,
        expansion_ratio=1.0, density=73.9, capacity=1000.0, conductivity=0.034,
    )
    asphalt_10 = HAMMaterialLayer(
        zone="ground_layer1", model="Asphalt", thickness=0.10, n_layers=6,
        expansion_ratio=1.2, density=2100.0, capacity=920.0, conductivity=0.75,
    )
    wood_12 = HAMMaterialLayer(
        zone="wall_layer1", model="Wood", thickness=0.12, n_layers=8,
        expansion_ratio=1.2, density=550.0, capacity=1600.0, conductivity=0.14,
    )
    return {
        "UrbanDistrict": {
            "identifier": "UrbanDistrict",
            "wall_construction": HAMConstruction(
                identifier="brick_insul_wall",
                materials=[brick_10, insul_08],
                albedo=0.3, emissivity=0.9, indoor_temp_k=295.15,
            ).to_dict(),
            "roof_construction": None,
            "ground_construction": HAMConstruction(
                identifier="concrete_soil_ground",
                materials=[conc_10, soil_190],
                albedo=0.3, emissivity=0.9, indoor_temp_k=293.15,
            ).to_dict(),
            "indoor_temp_k": 295.15,
        },
        "StreetCanyon": {
            "identifier": "StreetCanyon",
            "wall_construction": HAMConstruction(
                identifier="canyon_brick_wall",
                materials=[brick_09],
                albedo=0.4, emissivity=0.9, indoor_temp_k=293.15,
            ).to_dict(),
            "roof_construction": None,
            "ground_construction": HAMConstruction(
                identifier="canyon_brick_soil",
                materials=[brick_street, soil_canyon_190],
                albedo=0.4, emissivity=0.9, indoor_temp_k=293.15,
            ).to_dict(),
            "indoor_temp_k": 293.15,
        },
        "GrassCanyon": {
            "identifier": "GrassCanyon",
            "wall_construction": HAMConstruction(
                identifier="canyon_brick_wall",
                materials=[brick_09],
                albedo=0.4, emissivity=0.9, indoor_temp_k=293.15,
            ).to_dict(),
            "roof_construction": None,
            "ground_construction": HAMConstruction(
                identifier="grass_soil_ground",
                materials=[soil_grass_200],
                albedo=0.15, emissivity=0.9, indoor_temp_k=293.15,
            ).to_dict(),
            "indoor_temp_k": 293.15,
        },
        "InsulatedConcrete": {
            "identifier": "InsulatedConcrete",
            "wall_construction": HAMConstruction(
                identifier="concrete_insul_wall",
                materials=[conc_wall, insul_10],
                albedo=0.35, emissivity=0.9, indoor_temp_k=295.15,
            ).to_dict(),
            "roof_construction": None,
            "ground_construction": HAMConstruction(
                identifier="asphalt_soil_ground",
                materials=[asphalt_10, soil_190],
                albedo=0.15, emissivity=0.92, indoor_temp_k=293.15,
            ).to_dict(),
            "indoor_temp_k": 295.15,
        },
        "TimberDistrict": {
            "identifier": "TimberDistrict",
            "wall_construction": HAMConstruction(
                identifier="timber_insul_wall",
                materials=[wood_12, insul_08],
                albedo=0.35, emissivity=0.9, indoor_temp_k=295.15,
            ).to_dict(),
            "roof_construction": None,
            "ground_construction": HAMConstruction(
                identifier="concrete_soil_ground",
                materials=[conc_10, soil_190],
                albedo=0.3, emissivity=0.9, indoor_temp_k=293.15,
            ).to_dict(),
            "indoor_temp_k": 295.15,
        },
    }


HAM_SET_PRESETS: dict[str, dict[str, Any]] = _build_ham_set_presets()
HAM_SET_PRESET_INDEX: tuple[str, ...] = tuple(HAM_SET_PRESETS.keys())


class HAMSet:
    """Reusable default HAM construction set for walls, roofs, and ground (LBT ConstructionSet pattern)."""

    __slots__ = (
        "identifier",
        "wall_construction",
        "roof_construction",
        "ground_construction",
        "indoor_temp_k",
    )

    def __init__(
        self,
        identifier: str = "UrbanDistrict",
        wall_construction: HAMConstruction | Mapping[str, Any] | None = None,
        roof_construction: HAMConstruction | Mapping[str, Any] | None = None,
        ground_construction: HAMConstruction | Mapping[str, Any] | None = None,
        indoor_temp_k: float | None = None,
    ) -> None:
        if not str(identifier).strip():
            raise ValueError("HAMSet identifier must be non-empty.")
        self.identifier = str(identifier).strip()

        def _coerce_cons(val: HAMConstruction | Mapping[str, Any] | None) -> HAMConstruction | None:
            if val is None:
                return None
            if isinstance(val, HAMConstruction):
                return val.duplicate()
            return HAMConstruction.from_dict(val)

        self.wall_construction = _coerce_cons(wall_construction)
        self.roof_construction = _coerce_cons(roof_construction)
        self.ground_construction = _coerce_cons(ground_construction)
        self.indoor_temp_k = (
            None if indoor_temp_k is None else _check_range(indoor_temp_k, "indoor_temp_k", gt=0.0)
        )

    @classmethod
    def from_preset(cls, preset: str | int = "UrbanDistrict") -> "HAMSet":
        """Create a ``HAMSet`` from a built-in UMCF-HAM preset name or index (0..4)."""
        if isinstance(preset, (int, float)) and int(preset) == preset:
            idx = int(preset)
            if not 0 <= idx < len(HAM_SET_PRESET_INDEX):
                raise ValueError(
                    f"HAMSet preset index must be between 0 and {len(HAM_SET_PRESET_INDEX) - 1}."
                )
            key = HAM_SET_PRESET_INDEX[idx]
        else:
            raw = str(preset).strip()
            lookup = {k.lower(): k for k in HAM_SET_PRESETS}
            key = lookup.get(raw.lower())
            if key is None:
                raise ValueError(
                    f"Unknown HAMSet preset {preset!r}. Choose from: {', '.join(HAM_SET_PRESET_INDEX)}"
                )
        return cls.from_dict(HAM_SET_PRESETS[key])

    def construction_for_surface_type(
        self, surface_type: str, *, indoor_temp_k: float | None = None
    ) -> HAMConstruction | None:
        """Resolve the applicable ``HAMConstruction`` for a Butterfly surface type."""
        st = str(surface_type or "Wall").strip().lower()
        if st in ("ground", "terrain"):
            cons = self.ground_construction
        elif st in ("roof", "roofceiling"):
            cons = self.roof_construction or self.wall_construction
        else:
            cons = self.wall_construction
        if cons is None:
            return None
        eff_ti = indoor_temp_k if indoor_temp_k is not None else self.indoor_temp_k
        return cons.with_indoor_temp(eff_ti)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "HAMSet",
            "identifier": self.identifier,
            "wall_construction": (
                self.wall_construction.to_dict() if self.wall_construction is not None else None
            ),
            "roof_construction": (
                self.roof_construction.to_dict() if self.roof_construction is not None else None
            ),
            "ground_construction": (
                self.ground_construction.to_dict() if self.ground_construction is not None else None
            ),
            "indoor_temp_k": self.indoor_temp_k,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "HAMSet":
        return cls(
            identifier=data.get("identifier", "UrbanDistrict"),
            wall_construction=data.get("wall_construction"),
            roof_construction=data.get("roof_construction"),
            ground_construction=data.get("ground_construction"),
            indoor_temp_k=data.get("indoor_temp_k"),
        )

    def duplicate(self) -> "HAMSet":
        return HAMSet.from_dict(self.to_dict())

    def __eq__(self, other: object) -> bool:
        return isinstance(other, HAMSet) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        parts = []
        if self.wall_construction is not None:
            parts.append(f"wall={self.wall_construction.identifier}")
        if self.roof_construction is not None:
            parts.append(f"roof={self.roof_construction.identifier}")
        if self.ground_construction is not None:
            parts.append(f"ground={self.ground_construction.identifier}")
        return f"HAMSet({self.identifier!r}: {', '.join(parts) or 'empty'})"


class UMCFWeatherConfig:
    """Hourly meteorological boundary forcing for UMCF simulations."""

    __slots__ = (
        "epw_file",
        "start_month",
        "start_day",
        "wind_speed",
        "wind_dir",
        "temp_offset",
        "air_temp",
        "rel_humid",
        "direct_rad",
        "diffuse_rad",
    )

    def __init__(
        self,
        epw_file: str | None = None,
        start_month: int = 7,
        start_day: int = 21,
        wind_speed: float = 5.0,
        wind_dir: float = 270.0,
        temp_offset: float = 0.0,
        air_temp: Sequence[float] | float | None = None,
        rel_humid: Sequence[float] | float | None = None,
        direct_rad: Sequence[float] | float | None = None,
        diffuse_rad: Sequence[float] | float | None = None,
    ) -> None:
        self.epw_file = None if not epw_file else str(epw_file)
        m = int(start_month)
        d = int(start_day)
        if not 1 <= m <= 12:
            raise ValueError(f"start_month must be 1..12, got {m}.")
        if not 1 <= d <= 31:
            raise ValueError(f"start_day must be 1..31, got {d}.")
        self.start_month = m
        self.start_day = d
        self.wind_speed = _check_range(wind_speed, "wind_speed", gt=0.0)
        self.wind_dir = float(wind_dir) % 360.0
        self.temp_offset = float(temp_offset)

        def _norm_series(val: Sequence[float] | float | None) -> list[float] | None:
            if val is None:
                return None
            if isinstance(val, (int, float)):
                return [float(val)]
            return [float(x) for x in val]

        self.air_temp = _norm_series(air_temp)
        self.rel_humid = _norm_series(rel_humid)
        self.direct_rad = _norm_series(direct_rad)
        self.diffuse_rad = _norm_series(diffuse_rad)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "UMCFWeatherConfig",
            "epw_file": self.epw_file,
            "start_month": self.start_month,
            "start_day": self.start_day,
            "wind_speed": self.wind_speed,
            "wind_dir": self.wind_dir,
            "temp_offset": self.temp_offset,
            "air_temp": list(self.air_temp) if self.air_temp is not None else None,
            "rel_humid": list(self.rel_humid) if self.rel_humid is not None else None,
            "direct_rad": list(self.direct_rad) if self.direct_rad is not None else None,
            "diffuse_rad": list(self.diffuse_rad) if self.diffuse_rad is not None else None,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "UMCFWeatherConfig":
        return cls(
            epw_file=data.get("epw_file"),
            start_month=data.get("start_month", 7),
            start_day=data.get("start_day", 21),
            wind_speed=data.get("wind_speed", data.get("speed", 5.0)),
            wind_dir=data.get("wind_dir", 270.0),
            temp_offset=data.get("temp_offset", data.get("offset", 0.0)),
            air_temp=data.get("air_temp"),
            rel_humid=data.get("rel_humid"),
            direct_rad=data.get("direct_rad"),
            diffuse_rad=data.get("diffuse_rad"),
        )

    def duplicate(self) -> "UMCFWeatherConfig":
        return UMCFWeatherConfig.from_dict(self.to_dict())

    def __eq__(self, other: object) -> bool:
        return isinstance(other, UMCFWeatherConfig) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"UMCFWeatherConfig(Uref={self.wind_speed}m/s @ {self.wind_dir}deg, "
            f"epw={self.epw_file!r})"
        )


class HAMCouplingSettings:
    """Coupled multi-region UMCF-HAM solver controls (OpenFOAM v13 bfUrbanHAM)."""

    __slots__ = (
        "hours",
        "iterations",
        "max_solid_step",
        "damping",
        "mesh_mode",
        "fine_grid",
        "pressure_outlets",
        "roughness_z0",
        "regions",
    )

    def __init__(
        self,
        hours: int = 1,
        iterations: int = 120,
        max_solid_step: float = 30.0,
        damping: float | None = None,
        mesh_mode: str = "auto",
        fine_grid: bool = False,
        roughness_z0: float | None = None,
        regions: Sequence[HAMRegionConfig | Mapping[str, Any]] = (),
        pressure_outlets: bool = False,
    ) -> None:
        h = int(hours)
        if not 1 <= h <= 24:
            raise ValueError(f"hours must be 1..24, got {h}.")
        it = int(iterations)
        if it < 1:
            raise ValueError(f"iterations must be >= 1, got {it}.")
        self.hours = h
        self.iterations = it
        self.max_solid_step = _check_range(max_solid_step, "max_solid_step", gt=0.0)
        self.damping = None if damping is None else _check_range(damping, "damping", gt=0.0)
        self.mesh_mode = _validate_choice(mesh_mode, HAM_MESH_MODES, "mesh_mode")
        self.fine_grid = bool(fine_grid)
        if not isinstance(pressure_outlets, bool):
            raise TypeError("pressure_outlets must be a boolean.")
        self.pressure_outlets = pressure_outlets
        self.roughness_z0 = (
            None if roughness_z0 is None else _check_range(roughness_z0, "roughness_z0", gt=0.0)
        )
        self.regions: list[HAMRegionConfig] = []
        seen: set[str] = set()
        for r in regions:
            reg = r.duplicate() if isinstance(r, HAMRegionConfig) else HAMRegionConfig.from_dict(r)
            if reg.name in seen:
                raise ValueError(f"Duplicate HAM solid region name: {reg.name!r}")
            seen.add(reg.name)
            self.regions.append(reg)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "HAMCouplingSettings",
            "hours": self.hours,
            "iterations": self.iterations,
            "max_solid_step": self.max_solid_step,
            "damping": self.damping,
            "mesh_mode": self.mesh_mode,
            "fine_grid": self.fine_grid,
            **({"pressure_outlets": True} if self.pressure_outlets else {}),
            "roughness_z0": self.roughness_z0,
            "regions": [r.to_dict() for r in self.regions],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "HAMCouplingSettings":
        return cls(
            hours=data.get("hours", 1),
            iterations=data.get("iterations", 120),
            max_solid_step=data.get("max_solid_step", 30.0),
            damping=data.get("damping"),
            mesh_mode=data.get("mesh_mode", "auto"),
            fine_grid=data.get("fine_grid", False),
            pressure_outlets=data.get("pressure_outlets", False),
            roughness_z0=data.get("roughness_z0"),
            regions=data.get("regions") or (),
        )

    def duplicate(self) -> "HAMCouplingSettings":
        return HAMCouplingSettings.from_dict(self.to_dict())

    def __eq__(self, other: object) -> bool:
        return isinstance(other, HAMCouplingSettings) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"HAMCouplingSettings(hours={self.hours}, mode={self.mesh_mode!r}, "
            f"regions={[r.name for r in self.regions]})"
        )


# ---------------------------------------------------------------------------
# 7. Wind Rose Settings
# ---------------------------------------------------------------------------


class WindRoseSettings:
    """Multi-direction outdoor wind-rose and pedestrian comfort configuration."""

    __slots__ = (
        "directions_deg",
        "reference_velocity",
        "reference_height",
        "roughness_z0",
        "use_cylindrical_domain",
        "epw_file",
        "comfort_criteria",
    )

    def __init__(
        self,
        directions_deg: Sequence[float] | None = None,
        reference_velocity: float = 5.0,
        reference_height: float = 10.0,
        roughness_z0: float = 0.1,
        use_cylindrical_domain: bool = True,
        epw_file: str | None = None,
        comfort_criteria: str = "lawson_lddc",
        *,
        n_directions: int | None = None,
    ) -> None:
        if directions_deg is not None:
            dirs = [float(d) % 360.0 for d in directions_deg]
        elif n_directions is not None:
            n = int(n_directions)
            if n < 1:
                raise ValueError(f"n_directions must be >= 1, got {n}.")
            step = 360.0 / n
            dirs = [round(i * step, 6) for i in range(n)]
        else:
            dirs = [0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0]
        if not dirs:
            raise ValueError("WindRoseSettings requires at least one wind direction.")
        if any(not math.isfinite(a) for a in dirs) or len(set(dirs)) != len(dirs):
            raise ValueError("Wind directions must be finite and distinct after normalization.")
        if not all(math.isfinite(float(x)) for x in (reference_velocity, reference_height, roughness_z0)):
            raise ValueError("Wind reference speed, height and roughness must be finite.")
        self.directions_deg = dirs
        self.reference_velocity = _check_range(reference_velocity, "reference_velocity", gt=0.0)
        self.reference_height = _check_range(reference_height, "reference_height", gt=0.0)
        self.roughness_z0 = _check_range(roughness_z0, "roughness_z0", gt=0.0)
        self.use_cylindrical_domain = bool(use_cylindrical_domain)
        self.epw_file = None if epw_file is None else str(epw_file)
        self.comfort_criteria = _normalize_comfort_criteria(comfort_criteria)

    @classmethod
    def from_n_directions(
        cls,
        n_directions: int = 8,
        *,
        reference_velocity: float = 5.0,
        reference_height: float = 10.0,
        roughness_z0: float = 0.1,
        use_cylindrical_domain: bool = True,
        epw_file: str | None = None,
        comfort_criteria: str = "lawson_lddc",
    ) -> "WindRoseSettings":
        """Create evenly spaced WindRoseSettings around 360 degrees."""
        return cls(
            n_directions=n_directions,
            reference_velocity=reference_velocity,
            reference_height=reference_height,
            roughness_z0=roughness_z0,
            use_cylindrical_domain=use_cylindrical_domain,
            epw_file=epw_file,
            comfort_criteria=comfort_criteria,
        )

    @property
    def n_directions(self) -> int:
        return len(self.directions_deg)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "WindRoseSettings",
            "directions_deg": list(self.directions_deg),
            "reference_velocity": self.reference_velocity,
            "reference_height": self.reference_height,
            "roughness_z0": self.roughness_z0,
            "use_cylindrical_domain": self.use_cylindrical_domain,
            "epw_file": self.epw_file,
            "comfort_criteria": self.comfort_criteria,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "WindRoseSettings":
        return cls(
            directions_deg=data.get("directions_deg"),
            reference_velocity=data.get("reference_velocity", 5.0),
            reference_height=data.get("reference_height", 10.0),
            roughness_z0=data.get("roughness_z0", 0.1),
            use_cylindrical_domain=data.get("use_cylindrical_domain", True),
            epw_file=data.get("epw_file"),
            comfort_criteria=data.get("comfort_criteria", "lawson_lddc"),
        )

    def duplicate(self) -> "WindRoseSettings":
        return WindRoseSettings.from_dict(self.to_dict())

    def __eq__(self, other: object) -> bool:
        return isinstance(other, WindRoseSettings) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"WindRoseSettings(n_directions={self.n_directions}, "
            f"Uref={self.reference_velocity}m/s, criteria={self.comfort_criteria!r})"
        )


# ---------------------------------------------------------------------------
# 8. Butterfly Core Extension Property Containers
# ---------------------------------------------------------------------------


class ModelUMCFProperties:
    """Model-level UMCF extension properties attached as ``model.properties.umcf``."""

    __slots__ = (
        "_host",
        "_solver_module",
        "_multi_region",
        "_water_surface",
        "_grass",
        "_soil_material",
        "_solar_load",
        "_vegetation",
        "_wind_rose",
        "_weather",
        "_ham",
        "_ham_set",
        "_initial_humidity_ratio",
        "_humidity_reference_patch",
        "_ambient_temperature_schedule",
        "_ambient_humidity_schedule",
        "_epw_file",
    )

    def __init__(
        self,
        host: Any = None,
        *,
        solver_module: str = "urbanMicroclimate",
        multi_region: bool = False,
        water_surface: WaterSurfaceProperties | None = None,
        grass: GrassProperties | None = None,
        soil_material: SoilMaterialProperties | None = None,
        solar_load: SolarLoadProperties | None = None,
        vegetation: VegetationProperties | None = None,
        wind_rose: WindRoseSettings | None = None,
        weather: UMCFWeatherConfig | None = None,
        ham: HAMCouplingSettings | None = None,
        ham_set: HAMSet | None = None,
        initial_humidity_ratio: float = 0.008,
        humidity_reference_patch: str | None = None,
        ambient_temperature_schedule: Sequence[tuple[float, float]] | None = None,
        ambient_humidity_schedule: Sequence[tuple[float, float]] | None = None,
        epw_file: str | None = None,
    ) -> None:
        self._host = host
        self._solver_module = _validate_choice(
            solver_module, UMCF_SOLVER_MODULES, "solver_module"
        )
        self._multi_region = bool(multi_region)
        self._water_surface = (
            water_surface.duplicate() if water_surface is not None else WaterSurfaceProperties()
        )
        self._grass = grass.duplicate() if grass is not None else GrassProperties()
        self._soil_material = (
            soil_material.duplicate() if soil_material is not None else SoilMaterialProperties()
        )
        self._solar_load = (
            solar_load.duplicate() if solar_load is not None else SolarLoadProperties()
        )
        self._vegetation = (
            vegetation.duplicate() if vegetation is not None else VegetationProperties()
        )
        self._wind_rose = wind_rose.duplicate() if wind_rose is not None else None
        self._weather = weather.duplicate() if weather is not None else None
        self._ham = ham.duplicate() if ham is not None else None
        self._ham_set = ham_set.duplicate() if ham_set is not None else None
        self._initial_humidity_ratio = _check_range(
            initial_humidity_ratio, "initial_humidity_ratio", ge=0.0, le=1.0
        )
        self.humidity_reference_patch = humidity_reference_patch
        self._ambient_temperature_schedule = (
            [(float(t), float(v)) for t, v in ambient_temperature_schedule]
            if ambient_temperature_schedule is not None
            else None
        )
        self._ambient_humidity_schedule = (
            [(float(t), float(v)) for t, v in ambient_humidity_schedule]
            if ambient_humidity_schedule is not None
            else None
        )
        self._epw_file = None if epw_file is None else str(epw_file)

    @property
    def host(self) -> Any:
        return self._host

    @property
    def solver_module(self) -> str:
        return self._solver_module

    @solver_module.setter
    def solver_module(self, value: str) -> None:
        self._solver_module = _validate_choice(value, UMCF_SOLVER_MODULES, "solver_module")

    @property
    def multi_region(self) -> bool:
        return self._multi_region

    @multi_region.setter
    def multi_region(self, value: bool) -> None:
        self._multi_region = bool(value)

    @property
    def water_surface(self) -> WaterSurfaceProperties:
        return self._water_surface

    @water_surface.setter
    def water_surface(self, value: WaterSurfaceProperties) -> None:
        if not isinstance(value, WaterSurfaceProperties):
            raise TypeError(f"Expected WaterSurfaceProperties, got {type(value).__name__}")
        self._water_surface = value

    @property
    def grass(self) -> GrassProperties:
        return self._grass

    @grass.setter
    def grass(self, value: GrassProperties) -> None:
        if not isinstance(value, GrassProperties):
            raise TypeError(f"Expected GrassProperties, got {type(value).__name__}")
        self._grass = value

    @property
    def soil_material(self) -> SoilMaterialProperties:
        return self._soil_material

    @soil_material.setter
    def soil_material(self, value: SoilMaterialProperties) -> None:
        if not isinstance(value, SoilMaterialProperties):
            raise TypeError(f"Expected SoilMaterialProperties, got {type(value).__name__}")
        self._soil_material = value

    @property
    def solar_load(self) -> SolarLoadProperties:
        return self._solar_load

    @solar_load.setter
    def solar_load(self, value: SolarLoadProperties) -> None:
        if not isinstance(value, SolarLoadProperties):
            raise TypeError(f"Expected SolarLoadProperties, got {type(value).__name__}")
        self._solar_load = value

    @property
    def vegetation(self) -> VegetationProperties:
        return self._vegetation

    @vegetation.setter
    def vegetation(self, value: VegetationProperties) -> None:
        if not isinstance(value, VegetationProperties):
            raise TypeError(f"Expected VegetationProperties, got {type(value).__name__}")
        self._vegetation = value

    @property
    def wind_rose(self) -> WindRoseSettings | None:
        return self._wind_rose

    @wind_rose.setter
    def wind_rose(self, value: WindRoseSettings | None) -> None:
        if value is not None and not isinstance(value, WindRoseSettings):
            raise TypeError(f"Expected WindRoseSettings or None, got {type(value).__name__}")
        self._wind_rose = value

    @property
    def weather(self) -> UMCFWeatherConfig | None:
        return self._weather

    @weather.setter
    def weather(self, value: UMCFWeatherConfig | None) -> None:
        if value is not None and not isinstance(value, UMCFWeatherConfig):
            raise TypeError(f"Expected UMCFWeatherConfig or None, got {type(value).__name__}")
        self._weather = value

    @property
    def ham(self) -> HAMCouplingSettings | None:
        return self._ham

    @ham.setter
    def ham(self, value: HAMCouplingSettings | None) -> None:
        if value is not None and not isinstance(value, HAMCouplingSettings):
            raise TypeError(f"Expected HAMCouplingSettings or None, got {type(value).__name__}")
        self._ham = value

    @property
    def ham_set(self) -> HAMSet | None:
        return self._ham_set

    @ham_set.setter
    def ham_set(self, value: HAMSet | None) -> None:
        if value is not None and not isinstance(value, HAMSet):
            raise TypeError(f"Expected HAMSet or None, got {type(value).__name__}")
        self._ham_set = value

    @property
    def humidity_reference_patch(self) -> str | None:
        """Fixed inlet providing the datum for steady humidity transport."""
        return self._humidity_reference_patch

    @humidity_reference_patch.setter
    def humidity_reference_patch(self, value: str | None) -> None:
        from butterfly.typing import valid_identifier
        self._humidity_reference_patch = (
            None if value is None else valid_identifier(value, "humidity_reference_patch")
        )

    @property
    def initial_humidity_ratio(self) -> float:
        return self._initial_humidity_ratio

    @initial_humidity_ratio.setter
    def initial_humidity_ratio(self, value: float) -> None:
        self._initial_humidity_ratio = _check_range(
            value, "initial_humidity_ratio", ge=0.0, le=1.0
        )

    @property
    def ambient_temperature_schedule(self) -> list[tuple[float, float]] | None:
        return (
            list(self._ambient_temperature_schedule)
            if self._ambient_temperature_schedule is not None
            else None
        )

    @ambient_temperature_schedule.setter
    def ambient_temperature_schedule(
        self, value: Sequence[tuple[float, float]] | None
    ) -> None:
        self._ambient_temperature_schedule = (
            [(float(t), float(v)) for t, v in value] if value is not None else None
        )

    @property
    def ambient_humidity_schedule(self) -> list[tuple[float, float]] | None:
        return (
            list(self._ambient_humidity_schedule)
            if self._ambient_humidity_schedule is not None
            else None
        )

    @ambient_humidity_schedule.setter
    def ambient_humidity_schedule(
        self, value: Sequence[tuple[float, float]] | None
    ) -> None:
        self._ambient_humidity_schedule = (
            [(float(t), float(v)) for t, v in value] if value is not None else None
        )

    @property
    def epw_file(self) -> str | None:
        return self._epw_file

    @epw_file.setter
    def epw_file(self, value: str | None) -> None:
        self._epw_file = None if value is None else str(value)

    def to_dict(self) -> dict[str, Any]:
        return {
            "umcf": {
                "type": "UMCFModelProperties",
                "solver_module": self._solver_module,
                "multi_region": self._multi_region,
                "water_surface": self._water_surface.to_dict(),
                "grass": self._grass.to_dict(),
                "soil_material": self._soil_material.to_dict(),
                "solar_load": self._solar_load.to_dict(),
                "vegetation": self._vegetation.to_dict(),
                "wind_rose": self._wind_rose.to_dict() if self._wind_rose is not None else None,
                "weather": self._weather.to_dict() if self._weather is not None else None,
                "ham": self._ham.to_dict() if self._ham is not None else None,
                "ham_set": self._ham_set.to_dict() if self._ham_set is not None else None,
                "initial_humidity_ratio": self._initial_humidity_ratio,
                **({"humidity_reference_patch": self._humidity_reference_patch}
                   if self._humidity_reference_patch is not None else {}),
                "ambient_temperature_schedule": (
                    [[t, v] for t, v in self._ambient_temperature_schedule]
                    if self._ambient_temperature_schedule is not None
                    else None
                ),
                "ambient_humidity_schedule": (
                    [[t, v] for t, v in self._ambient_humidity_schedule]
                    if self._ambient_humidity_schedule is not None
                    else None
                ),
                "epw_file": self._epw_file,
            }
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], host: Any = None) -> "ModelUMCFProperties":
        payload = data.get("umcf", data)
        if not isinstance(payload, Mapping):
            return cls(host)
        ws = (
            WaterSurfaceProperties.from_dict(payload["water_surface"])
            if isinstance(payload.get("water_surface"), Mapping)
            else WaterSurfaceProperties()
        )
        gr = (
            GrassProperties.from_dict(payload["grass"])
            if isinstance(payload.get("grass"), Mapping)
            else GrassProperties()
        )
        sm = (
            SoilMaterialProperties.from_dict(payload["soil_material"])
            if isinstance(payload.get("soil_material"), Mapping)
            else SoilMaterialProperties()
        )
        sl = (
            SolarLoadProperties.from_dict(payload["solar_load"])
            if isinstance(payload.get("solar_load"), Mapping)
            else SolarLoadProperties()
        )
        vg = (
            VegetationProperties.from_dict(payload["vegetation"])
            if isinstance(payload.get("vegetation"), Mapping)
            else VegetationProperties()
        )
        wr = (
            WindRoseSettings.from_dict(payload["wind_rose"])
            if isinstance(payload.get("wind_rose"), Mapping)
            else None
        )
        wx = (
            UMCFWeatherConfig.from_dict(payload["weather"])
            if isinstance(payload.get("weather"), Mapping)
            else None
        )
        hm = (
            HAMCouplingSettings.from_dict(payload["ham"])
            if isinstance(payload.get("ham"), Mapping)
            else None
        )
        hs = (
            HAMSet.from_dict(payload["ham_set"])
            if isinstance(payload.get("ham_set"), Mapping)
            else None
        )
        t_sched = payload.get("ambient_temperature_schedule")
        w_sched = payload.get("ambient_humidity_schedule")
        return cls(
            host,
            solver_module=_unwrap_str(payload.get("solver_module", "urbanMicroclimate")),
            multi_region=bool(payload.get("multi_region", False)),
            water_surface=ws,
            grass=gr,
            soil_material=sm,
            solar_load=sl,
            vegetation=vg,
            wind_rose=wr,
            weather=wx,
            ham=hm,
            ham_set=hs,
            initial_humidity_ratio=float(payload.get("initial_humidity_ratio", 0.008)),
            humidity_reference_patch=payload.get("humidity_reference_patch"),
            ambient_temperature_schedule=(
                [(float(pair[0]), float(pair[1])) for pair in t_sched]
                if t_sched is not None
                else None
            ),
            ambient_humidity_schedule=(
                [(float(pair[0]), float(pair[1])) for pair in w_sched]
                if w_sched is not None
                else None
            ),
            epw_file=payload.get("epw_file"),
        )

    def apply_properties_from_dict(self, data: Mapping[str, Any]) -> None:
        """Apply serialized UMCF extension properties to this object."""
        if isinstance(data.get("properties"), Mapping) and "umcf" in data["properties"]:
            payload = data["properties"]["umcf"]
        else:
            payload = data.get("umcf", data)
        if not isinstance(payload, Mapping):
            return
        loaded = ModelUMCFProperties.from_dict(payload, host=self._host)
        self._solver_module = loaded._solver_module
        self._multi_region = loaded._multi_region
        self._water_surface = loaded._water_surface
        self._grass = loaded._grass
        self._soil_material = loaded._soil_material
        self._solar_load = loaded._solar_load
        self._vegetation = loaded._vegetation
        self._wind_rose = loaded._wind_rose
        self._weather = loaded._weather
        self._ham = loaded._ham
        self._ham_set = loaded._ham_set
        self._initial_humidity_ratio = loaded._initial_humidity_ratio
        self._humidity_reference_patch = loaded._humidity_reference_patch
        self._ambient_temperature_schedule = loaded._ambient_temperature_schedule
        self._ambient_humidity_schedule = loaded._ambient_humidity_schedule
        self._epw_file = loaded._epw_file

    def duplicate(self, new_host: Any = None) -> "ModelUMCFProperties":
        return ModelUMCFProperties(
            new_host or self._host,
            solver_module=self._solver_module,
            multi_region=self._multi_region,
            water_surface=self._water_surface.duplicate(),
            grass=self._grass.duplicate(),
            soil_material=self._soil_material.duplicate(),
            solar_load=self._solar_load.duplicate(),
            vegetation=self._vegetation.duplicate(),
            wind_rose=self._wind_rose.duplicate() if self._wind_rose is not None else None,
            weather=self._weather.duplicate() if self._weather is not None else None,
            ham=self._ham.duplicate() if self._ham is not None else None,
            ham_set=self._ham_set.duplicate() if self._ham_set is not None else None,
            initial_humidity_ratio=self._initial_humidity_ratio,
            humidity_reference_patch=self._humidity_reference_patch,
            ambient_temperature_schedule=deepcopy(self._ambient_temperature_schedule),
            ambient_humidity_schedule=deepcopy(self._ambient_humidity_schedule),
            epw_file=self._epw_file,
        )

    def is_equivalent(self, other: Any) -> bool:
        """Return True if other has equivalent UMCF extension properties."""
        return isinstance(other, ModelUMCFProperties) and self.to_dict() == other.to_dict()

    def reset_to_default(self) -> None:
        """Reset all UMCF extension properties to their default values."""
        self._solver_module = "urbanMicroclimate"
        self._multi_region = False
        self._water_surface = WaterSurfaceProperties()
        self._grass = GrassProperties()
        self._soil_material = SoilMaterialProperties()
        self._solar_load = SolarLoadProperties()
        self._vegetation = VegetationProperties()
        self._wind_rose = None
        self._weather = None
        self._ham = None
        self._ham_set = None
        self._initial_humidity_ratio = 0.008
        self._humidity_reference_patch = None
        self._ambient_temperature_schedule = None
        self._ambient_humidity_schedule = None
        self._epw_file = None

    def ToString(self) -> str:
        return self.__repr__()

    def __repr__(self) -> str:
        return (
            f"ModelUMCFProperties(solver={self._solver_module!r}, "
            f"multi_region={self._multi_region}, "
            f"water={self._water_surface.water_surface_model!r}, "
            f"grass={self._grass.grass_model!r}, "
            f"veg={self._vegetation.vegetation_model!r})"
        )


class SurfaceUMCFProperties:
    """Surface-level UMCF extension properties attached as ``surface.properties.umcf``."""

    __slots__ = (
        "_host",
        "_land_cover",
        "_albedo",
        "_emissivity",
        "_solar_flux_w_m2",
        "_ham_material",
        "_ham_construction",
    )

    def __init__(
        self,
        host: Any = None,
        *,
        land_cover: str = "building",
        albedo: float = 0.3,
        emissivity: float = 0.9,
        solar_flux_w_m2: float | None = None,
        ham_material: HAMMaterialProperties | None = None,
        ham_construction: HAMConstruction | None = None,
    ) -> None:
        self._host = host
        self._land_cover = _validate_choice(land_cover, LAND_COVER_TYPES, "land_cover")
        self._albedo = _check_range(albedo, "albedo", ge=0.0, le=1.0)
        self._emissivity = _check_range(emissivity, "emissivity", ge=0.0, le=1.0)
        self._solar_flux_w_m2 = (
            None
            if solar_flux_w_m2 is None
            else _check_range(solar_flux_w_m2, "solar_flux_w_m2", ge=0.0)
        )
        if ham_material is not None and not isinstance(ham_material, HAMMaterialProperties):
            raise TypeError(
                f"Expected HAMMaterialProperties or None, got {type(ham_material).__name__}"
            )
        self._ham_material = ham_material.duplicate() if ham_material is not None else None
        if ham_construction is not None and not isinstance(ham_construction, HAMConstruction):
            raise TypeError(
                f"Expected HAMConstruction or None, got {type(ham_construction).__name__}"
            )
        self._ham_construction = (
            ham_construction.duplicate() if ham_construction is not None else None
        )

    @property
    def host(self) -> Any:
        return self._host

    @property
    def land_cover(self) -> str:
        return self._land_cover

    @land_cover.setter
    def land_cover(self, value: str) -> None:
        self._land_cover = _validate_choice(value, LAND_COVER_TYPES, "land_cover")

    @property
    def albedo(self) -> float:
        return self._albedo

    @albedo.setter
    def albedo(self, value: float) -> None:
        self._albedo = _check_range(value, "albedo", ge=0.0, le=1.0)

    @property
    def emissivity(self) -> float:
        return self._emissivity

    @emissivity.setter
    def emissivity(self, value: float) -> None:
        self._emissivity = _check_range(value, "emissivity", ge=0.0, le=1.0)

    @property
    def solar_flux_w_m2(self) -> float | None:
        return self._solar_flux_w_m2

    @solar_flux_w_m2.setter
    def solar_flux_w_m2(self, value: float | None) -> None:
        self._solar_flux_w_m2 = (
            None if value is None else _check_range(value, "solar_flux_w_m2", ge=0.0)
        )

    @property
    def ham_material(self) -> HAMMaterialProperties | None:
        return self._ham_material

    @ham_material.setter
    def ham_material(self, value: HAMMaterialProperties | None) -> None:
        if value is not None and not isinstance(value, HAMMaterialProperties):
            raise TypeError(f"Expected HAMMaterialProperties or None, got {type(value).__name__}")
        self._ham_material = value

    @property
    def ham_construction(self) -> HAMConstruction | None:
        return self._ham_construction

    @ham_construction.setter
    def ham_construction(self, value: HAMConstruction | None) -> None:
        if value is not None and not isinstance(value, HAMConstruction):
            raise TypeError(f"Expected HAMConstruction or None, got {type(value).__name__}")
        self._ham_construction = value

    def to_dict(self, abridged: bool = False) -> dict[str, Any]:
        del abridged  # Schema uses UMCFSurfaceProperties directly for both standalone & Model
        return {
            "umcf": {
                "type": "UMCFSurfaceProperties",
                "land_cover": self._land_cover,
                "albedo": self._albedo,
                "emissivity": self._emissivity,
                "solar_flux_w_m2": self._solar_flux_w_m2,
                "ham_material": (
                    self._ham_material.to_dict() if self._ham_material is not None else None
                ),
                "ham_construction": (
                    self._ham_construction.to_dict()
                    if self._ham_construction is not None
                    else None
                ),
            }
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], host: Any = None) -> "SurfaceUMCFProperties":
        payload = data.get("umcf", data)
        if not isinstance(payload, Mapping):
            return cls(host)
        ham_raw = payload.get("ham_material")
        ham = HAMMaterialProperties.from_dict(ham_raw) if isinstance(ham_raw, Mapping) else None
        hc_raw = payload.get("ham_construction")
        hc = HAMConstruction.from_dict(hc_raw) if isinstance(hc_raw, Mapping) else None
        return cls(
            host,
            land_cover=_unwrap_str(payload.get("land_cover", "building")),
            albedo=float(payload.get("albedo", 0.3)),
            emissivity=float(payload.get("emissivity", 0.9)),
            solar_flux_w_m2=payload.get("solar_flux_w_m2"),
            ham_material=ham,
            ham_construction=hc,
        )

    def apply_properties_from_dict(self, abridged_data: Mapping[str, Any]) -> None:
        """Apply serialized abridged UMCF properties to this object."""
        payload = abridged_data.get("umcf", abridged_data)
        if not isinstance(payload, Mapping):
            return
        loaded = SurfaceUMCFProperties.from_dict(payload, host=self._host)
        self._land_cover = loaded._land_cover
        self._albedo = loaded._albedo
        self._emissivity = loaded._emissivity
        self._solar_flux_w_m2 = loaded._solar_flux_w_m2
        self._ham_material = loaded._ham_material
        self._ham_construction = loaded._ham_construction

    def duplicate(self, new_host: Any = None) -> "SurfaceUMCFProperties":
        return SurfaceUMCFProperties(
            new_host or self._host,
            land_cover=self._land_cover,
            albedo=self._albedo,
            emissivity=self._emissivity,
            solar_flux_w_m2=self._solar_flux_w_m2,
            ham_material=(
                self._ham_material.duplicate() if self._ham_material is not None else None
            ),
            ham_construction=(
                self._ham_construction.duplicate()
                if self._ham_construction is not None
                else None
            ),
        )

    def is_equivalent(self, other: Any) -> bool:
        """Return True if other has equivalent UMCF extension properties."""
        return isinstance(other, SurfaceUMCFProperties) and self.to_dict() == other.to_dict()

    def reset_to_default(self) -> None:
        """Reset all UMCF extension properties to their default values."""
        self._land_cover = "building"
        self._albedo = 0.3
        self._emissivity = 0.9
        self._solar_flux_w_m2 = None
        self._ham_material = None
        self._ham_construction = None

    def ToString(self) -> str:
        return self.__repr__()

    def __repr__(self) -> str:
        return (
            f"SurfaceUMCFProperties(land_cover={self._land_cover!r}, "
            f"albedo={self._albedo}, emissivity={self._emissivity})"
        )


class ZoneUMCFProperties:
    """Zone-level UMCF extension properties attached as ``zone.properties.umcf`` (including ``Room``)."""

    __slots__ = (
        "_host",
        "_zone_kind",
        "_leaf_area_density",
        "_drag_coefficient",
        "_stomatal_resistance",
        "_ham_material",
        "_ham_set",
        "_indoor_temp_k",
    )

    def __init__(
        self,
        host: Any = None,
        *,
        zone_kind: str | None = None,
        leaf_area_density: float | None = None,
        drag_coefficient: float = 0.2,
        stomatal_resistance: float | None = None,
        ham_material: HAMMaterialProperties | None = None,
        ham_set: HAMSet | None = None,
        indoor_temp_k: float | None = None,
    ) -> None:
        self._host = host
        if zone_kind is None:
            host_role = getattr(host, "role", None) if host is not None else None
            if host_role in ("room", "solid_building", "solid_ground"):
                zone_kind = "solid"
            elif host_role == "fluid_air":
                zone_kind = "air"
            else:
                zone_kind = "vegetation"
        self._zone_kind = _validate_choice(zone_kind, UMCF_ZONE_KINDS, "zone_kind")
        self._leaf_area_density = (
            None
            if leaf_area_density is None
            else _check_range(leaf_area_density, "leaf_area_density", ge=0.0)
        )
        self._drag_coefficient = _check_range(drag_coefficient, "drag_coefficient", ge=0.0)
        self._stomatal_resistance = (
            None
            if stomatal_resistance is None
            else _check_range(stomatal_resistance, "stomatal_resistance", ge=0.0)
        )
        if ham_material is not None and not isinstance(ham_material, HAMMaterialProperties):
            raise TypeError(
                f"Expected HAMMaterialProperties or None, got {type(ham_material).__name__}"
            )
        self._ham_material = ham_material.duplicate() if ham_material is not None else None
        if ham_set is not None and not isinstance(ham_set, HAMSet):
            raise TypeError(f"Expected HAMSet or None, got {type(ham_set).__name__}")
        self._ham_set = ham_set.duplicate() if ham_set is not None else None
        self._indoor_temp_k = (
            None
            if indoor_temp_k is None
            else _check_range(indoor_temp_k, "indoor_temp_k", gt=0.0)
        )

    @property
    def host(self) -> Any:
        return self._host

    @property
    def zone_kind(self) -> str:
        return self._zone_kind

    @zone_kind.setter
    def zone_kind(self, value: str) -> None:
        self._zone_kind = _validate_choice(value, UMCF_ZONE_KINDS, "zone_kind")

    @property
    def leaf_area_density(self) -> float | None:
        return self._leaf_area_density

    @leaf_area_density.setter
    def leaf_area_density(self, value: float | None) -> None:
        self._leaf_area_density = (
            None if value is None else _check_range(value, "leaf_area_density", ge=0.0)
        )

    @property
    def drag_coefficient(self) -> float:
        return self._drag_coefficient

    @drag_coefficient.setter
    def drag_coefficient(self, value: float) -> None:
        self._drag_coefficient = _check_range(value, "drag_coefficient", ge=0.0)

    @property
    def stomatal_resistance(self) -> float | None:
        return self._stomatal_resistance

    @stomatal_resistance.setter
    def stomatal_resistance(self, value: float | None) -> None:
        self._stomatal_resistance = (
            None if value is None else _check_range(value, "stomatal_resistance", ge=0.0)
        )

    @property
    def ham_material(self) -> HAMMaterialProperties | None:
        return self._ham_material

    @ham_material.setter
    def ham_material(self, value: HAMMaterialProperties | None) -> None:
        if value is not None and not isinstance(value, HAMMaterialProperties):
            raise TypeError(f"Expected HAMMaterialProperties or None, got {type(value).__name__}")
        self._ham_material = value

    @property
    def ham_set(self) -> HAMSet | None:
        return self._ham_set

    @ham_set.setter
    def ham_set(self, value: HAMSet | None) -> None:
        if value is not None and not isinstance(value, HAMSet):
            raise TypeError(f"Expected HAMSet or None, got {type(value).__name__}")
        self._ham_set = value

    @property
    def indoor_temp_k(self) -> float | None:
        return self._indoor_temp_k

    @indoor_temp_k.setter
    def indoor_temp_k(self, value: float | None) -> None:
        self._indoor_temp_k = (
            None if value is None else _check_range(value, "indoor_temp_k", gt=0.0)
        )

    def to_dict(self, abridged: bool = False) -> dict[str, Any]:
        del abridged
        return {
            "umcf": {
                "type": "UMCFZoneProperties",
                "zone_kind": self._zone_kind,
                "leaf_area_density": self._leaf_area_density,
                "drag_coefficient": self._drag_coefficient,
                "stomatal_resistance": self._stomatal_resistance,
                "ham_material": (
                    self._ham_material.to_dict() if self._ham_material is not None else None
                ),
                "ham_set": (
                    self._ham_set.to_dict() if self._ham_set is not None else None
                ),
                "indoor_temp_k": self._indoor_temp_k,
            }
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], host: Any = None) -> "ZoneUMCFProperties":
        payload = data.get("umcf", data)
        if not isinstance(payload, Mapping):
            return cls(host)
        ham_raw = payload.get("ham_material")
        ham = HAMMaterialProperties.from_dict(ham_raw) if isinstance(ham_raw, Mapping) else None
        hs_raw = payload.get("ham_set")
        hs = HAMSet.from_dict(hs_raw) if isinstance(hs_raw, Mapping) else None
        return cls(
            host,
            zone_kind=_unwrap_str(payload.get("zone_kind", "vegetation")),
            leaf_area_density=payload.get("leaf_area_density"),
            drag_coefficient=float(payload.get("drag_coefficient", 0.2)),
            stomatal_resistance=payload.get("stomatal_resistance"),
            ham_material=ham,
            ham_set=hs,
            indoor_temp_k=payload.get("indoor_temp_k"),
        )

    def apply_properties_from_dict(self, abridged_data: Mapping[str, Any]) -> None:
        """Apply serialized abridged UMCF properties to this object."""
        payload = abridged_data.get("umcf", abridged_data)
        if not isinstance(payload, Mapping):
            return
        loaded = ZoneUMCFProperties.from_dict(payload, host=self._host)
        self._zone_kind = loaded._zone_kind
        self._leaf_area_density = loaded._leaf_area_density
        self._drag_coefficient = loaded._drag_coefficient
        self._stomatal_resistance = loaded._stomatal_resistance
        self._ham_material = loaded._ham_material
        self._ham_set = loaded._ham_set
        self._indoor_temp_k = loaded._indoor_temp_k

    def duplicate(self, new_host: Any = None) -> "ZoneUMCFProperties":
        return ZoneUMCFProperties(
            new_host or self._host,
            zone_kind=self._zone_kind,
            leaf_area_density=self._leaf_area_density,
            drag_coefficient=self._drag_coefficient,
            stomatal_resistance=self._stomatal_resistance,
            ham_material=(
                self._ham_material.duplicate() if self._ham_material is not None else None
            ),
            ham_set=self._ham_set.duplicate() if self._ham_set is not None else None,
            indoor_temp_k=self._indoor_temp_k,
        )

    def is_equivalent(self, other: Any) -> bool:
        """Return True if other has equivalent UMCF extension properties."""
        return isinstance(other, ZoneUMCFProperties) and self.to_dict() == other.to_dict()

    def reset_to_default(self) -> None:
        """Reset all UMCF extension properties to their default values."""
        self._zone_kind = "vegetation"
        self._leaf_area_density = None
        self._drag_coefficient = 0.2
        self._stomatal_resistance = None
        self._ham_material = None
        self._ham_set = None
        self._indoor_temp_k = None

    def ToString(self) -> str:
        return self.__repr__()

    def __repr__(self) -> str:
        return (
            f"ZoneUMCFProperties(zone_kind={self._zone_kind!r}, "
            f"LAD={self._leaf_area_density}, Cd={self._drag_coefficient})"
        )


# Schema-aligned aliases
UMCFModelProperties = ModelUMCFProperties
UMCFSurfaceProperties = SurfaceUMCFProperties
UMCFZoneProperties = ZoneUMCFProperties
