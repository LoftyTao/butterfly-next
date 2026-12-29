"""Carbonfly domain property models and Butterfly extension property containers.

All serialized dictionaries (``to_dict()`` / ``from_dict()``) match
``butterfly_schema.carbonfly`` 100% (strict Pydantic v2 ``NoExtraBaseModel``)
so models roundtrip cleanly through ``.bfjson`` and Pydantic validation.
"""
from __future__ import annotations

from enum import Enum
import re
from typing import Any, Mapping, Sequence


CARBONFLY_SIMULATION_MODES = ("steady", "transient")
CARBONFLY_SOLVER_MODES = ("multicomponent", "passive_scalar")
CARBONFLY_TURBULENCE_MODELS = ("RNGkEpsilon", "kEpsilon", "kOmegaSST", "laminar")
CARBONFLY_RADIATION_MODELS = ("P1", "none")
CARBONFLY_SURFACE_ROLES = (
    "wall",
    "body",
    "mouth",
    "inlet",
    "outlet",
    "dynamic_window",
    "recirc_supply",
    "recirc_return",
    "fan_supply",
    "fan_return",
)
IAQ_STANDARDS = ("EN", "LEHB", "SS", "HK", "UBA", "DOSH", "NBR")
MANIKIN_ACTIVITIES = ("light", "medium", "heavy")
OCCUPANT_POSITIONS = ("sitting", "standing", "sleeping")

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]*$")


def _unwrap_str(value: Any) -> str:
    if isinstance(value, Enum):
        return str(value.value)
    return str(value)


def _validate_choice(value: Any, valid: Sequence[str], label: str) -> str:
    text = _unwrap_str(value)
    if text not in valid:
        raise ValueError(f"Invalid {label} {text!r}. Expected one of: {', '.join(valid)}")
    return text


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


def _check_identifier(value: str, label: str = "identifier") -> str:
    text = str(value).strip()
    if not text or len(text) > 100 or not _IDENT_RE.match(text):
        raise ValueError(
            f"Invalid {label} {value!r}. Must match ^[A-Za-z_][A-Za-z0-9_.-]*$ (1-100 chars)."
        )
    return text


def _coerce_point3(value: Any, label: str = "base_point") -> tuple[float, float, float]:
    if hasattr(value, "x") and hasattr(value, "y") and hasattr(value, "z"):
        return (float(value.x), float(value.y), float(value.z))
    if isinstance(value, Mapping) and {"x", "y", "z"} <= set(value.keys()):
        return (float(value["x"]), float(value["y"]), float(value["z"]))
    seq = list(value)
    if len(seq) != 3:
        raise ValueError(f"{label} must have 3 coordinates (x, y, z), got {len(seq)}.")
    return (float(seq[0]), float(seq[1]), float(seq[2]))


def _check_no_extra_keys(
    data: Mapping[str, Any], allowed: set[str], cls_name: str
) -> None:
    extra = set(data.keys()) - allowed
    if extra:
        raise ValueError(
            f"Unexpected extra field(s) for {cls_name}: {', '.join(sorted(extra))}"
        )


# ---------------------------------------------------------------------------
# 1. CarbonflyRadiationSettings
# ---------------------------------------------------------------------------


class CarbonflyRadiationSettings:
    """Thermal radiation settings for Carbonfly simulations."""

    __slots__ = ("_enabled", "_model", "_emissivity", "_absorptivity", "_solver_freq")

    _ALLOWED_KEYS = frozenset(
        {"type", "enabled", "model", "emissivity", "absorptivity", "solver_freq"}
    )

    def __init__(
        self,
        *,
        enabled: bool = True,
        model: str = "P1",
        emissivity: float = 0.98,
        absorptivity: float = 0.98,
        solver_freq: int = 1,
    ) -> None:
        self.enabled = enabled
        self.model = model
        self.emissivity = emissivity
        self.absorptivity = absorptivity
        self.solver_freq = solver_freq

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self._enabled = bool(value)

    @property
    def model(self) -> str:
        return self._model

    @model.setter
    def model(self, value: str) -> None:
        self._model = _validate_choice(value, CARBONFLY_RADIATION_MODELS, "model")

    @property
    def emissivity(self) -> float:
        return self._emissivity

    @emissivity.setter
    def emissivity(self, value: float) -> None:
        self._emissivity = _check_range(value, "emissivity", ge=0.0, le=1.0)

    @property
    def absorptivity(self) -> float:
        return self._absorptivity

    @absorptivity.setter
    def absorptivity(self, value: float) -> None:
        self._absorptivity = _check_range(value, "absorptivity", ge=0.0, le=1.0)

    @property
    def solver_freq(self) -> int:
        return self._solver_freq

    @solver_freq.setter
    def solver_freq(self, value: int) -> None:
        ival = int(value)
        if ival < 1:
            raise ValueError(f"solver_freq must be >= 1, got {ival}.")
        self._solver_freq = ival

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "CarbonflyRadiationSettings",
            "enabled": self._enabled,
            "model": self._model,
            "emissivity": self._emissivity,
            "absorptivity": self._absorptivity,
            "solver_freq": self._solver_freq,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CarbonflyRadiationSettings":
        _check_no_extra_keys(data, set(cls._ALLOWED_KEYS), "CarbonflyRadiationSettings")
        if "type" in data and data["type"] != "CarbonflyRadiationSettings":
            raise ValueError(
                f"Expected type 'CarbonflyRadiationSettings', got {data['type']!r}."
            )
        return cls(
            enabled=bool(data.get("enabled", True)),
            model=_unwrap_str(data.get("model", "P1")),
            emissivity=float(data.get("emissivity", 0.98)),
            absorptivity=float(data.get("absorptivity", 0.98)),
            solver_freq=int(data.get("solver_freq", 1)),
        )

    def duplicate(self) -> "CarbonflyRadiationSettings":
        return CarbonflyRadiationSettings(
            enabled=self._enabled,
            model=self._model,
            emissivity=self._emissivity,
            absorptivity=self._absorptivity,
            solver_freq=self._solver_freq,
        )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, CarbonflyRadiationSettings) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"CarbonflyRadiationSettings(enabled={self._enabled}, "
            f"model={self._model!r}, eps={self._emissivity})"
        )


# ---------------------------------------------------------------------------
# 2. ManikinSpec
# ---------------------------------------------------------------------------


class ManikinSpec:
    """Parametric thermal and respiratory specification for a human manikin."""

    __slots__ = (
        "_identifier",
        "_base_point",
        "_width",
        "_height",
        "_stv_height",
        "_activity",
        "_breathing_flow_rate_l_min",
        "_mouth_scaling",
        "_angle_deg",
        "_body_temperature_k",
        "_exhale_temperature_k",
        "_exhale_co2_ppm",
        "_transient_sinusoidal",
        "_breathing_freq_bpm",
    )

    _ALLOWED_KEYS = frozenset(
        {
            "type",
            "identifier",
            "base_point",
            "width",
            "height",
            "stv_height",
            "activity",
            "breathing_flow_rate_l_min",
            "mouth_scaling",
            "angle_deg",
            "body_temperature_k",
            "exhale_temperature_k",
            "exhale_co2_ppm",
            "transient_sinusoidal",
            "breathing_freq_bpm",
        }
    )

    def __init__(
        self,
        identifier: str,
        base_point: Sequence[float] = (0.0, 0.0, 0.0),
        *,
        width: float = 0.4,
        height: float = 1.7,
        stv_height: float = 0.17,
        activity: str = "light",
        breathing_flow_rate_l_min: float = 7.2,
        mouth_scaling: float = 4.0,
        angle_deg: float = 0.0,
        body_temperature_k: float = 307.15,
        exhale_temperature_k: float = 309.15,
        exhale_co2_ppm: float = 38000.0,
        transient_sinusoidal: bool = False,
        breathing_freq_bpm: float = 15.0,
    ) -> None:
        self.identifier = identifier
        self.base_point = base_point  # type: ignore[assignment]
        self.width = width
        self.height = height
        self.stv_height = stv_height
        self.activity = activity
        self.breathing_flow_rate_l_min = breathing_flow_rate_l_min
        self.mouth_scaling = mouth_scaling
        self.angle_deg = angle_deg
        self.body_temperature_k = body_temperature_k
        self.exhale_temperature_k = exhale_temperature_k
        self.exhale_co2_ppm = exhale_co2_ppm
        self.transient_sinusoidal = transient_sinusoidal
        self.breathing_freq_bpm = breathing_freq_bpm

    @property
    def identifier(self) -> str:
        return self._identifier

    @identifier.setter
    def identifier(self, value: str) -> None:
        self._identifier = _check_identifier(value, "identifier")

    @property
    def base_point(self) -> tuple[float, float, float]:
        return self._base_point

    @base_point.setter
    def base_point(self, value: Sequence[float]) -> None:
        self._base_point = _coerce_point3(value, "base_point")

    @property
    def width(self) -> float:
        return self._width

    @width.setter
    def width(self, value: float) -> None:
        self._width = _check_range(value, "width", gt=0.0)

    @property
    def height(self) -> float:
        return self._height

    @height.setter
    def height(self, value: float) -> None:
        self._height = _check_range(value, "height", gt=0.0)

    @property
    def stv_height(self) -> float:
        return self._stv_height

    @stv_height.setter
    def stv_height(self, value: float) -> None:
        self._stv_height = _check_range(value, "stv_height", gt=0.0)

    @property
    def activity(self) -> str:
        return self._activity

    @activity.setter
    def activity(self, value: str) -> None:
        self._activity = _validate_choice(value, MANIKIN_ACTIVITIES, "activity")

    @property
    def breathing_flow_rate_l_min(self) -> float:
        return self._breathing_flow_rate_l_min

    @breathing_flow_rate_l_min.setter
    def breathing_flow_rate_l_min(self, value: float) -> None:
        self._breathing_flow_rate_l_min = _check_range(
            value, "breathing_flow_rate_l_min", gt=0.0
        )

    @property
    def mouth_scaling(self) -> float:
        return self._mouth_scaling

    @mouth_scaling.setter
    def mouth_scaling(self, value: float) -> None:
        self._mouth_scaling = _check_range(value, "mouth_scaling", ge=1.0, le=10.0)

    @property
    def angle_deg(self) -> float:
        return self._angle_deg

    @angle_deg.setter
    def angle_deg(self, value: float) -> None:
        self._angle_deg = float(value)

    @property
    def body_temperature_k(self) -> float:
        return self._body_temperature_k

    @body_temperature_k.setter
    def body_temperature_k(self, value: float) -> None:
        self._body_temperature_k = _check_range(value, "body_temperature_k", gt=0.0)

    @property
    def exhale_temperature_k(self) -> float:
        return self._exhale_temperature_k

    @exhale_temperature_k.setter
    def exhale_temperature_k(self, value: float) -> None:
        self._exhale_temperature_k = _check_range(value, "exhale_temperature_k", gt=0.0)

    @property
    def exhale_co2_ppm(self) -> float:
        return self._exhale_co2_ppm

    @exhale_co2_ppm.setter
    def exhale_co2_ppm(self, value: float) -> None:
        self._exhale_co2_ppm = _check_range(value, "exhale_co2_ppm", gt=0.0)

    @property
    def transient_sinusoidal(self) -> bool:
        return self._transient_sinusoidal

    @transient_sinusoidal.setter
    def transient_sinusoidal(self, value: bool) -> None:
        self._transient_sinusoidal = bool(value)

    @property
    def breathing_freq_bpm(self) -> float:
        return self._breathing_freq_bpm

    @breathing_freq_bpm.setter
    def breathing_freq_bpm(self, value: float) -> None:
        self._breathing_freq_bpm = _check_range(value, "breathing_freq_bpm", gt=0.0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "ManikinSpec",
            "identifier": self._identifier,
            "base_point": list(self._base_point),
            "width": self._width,
            "height": self._height,
            "stv_height": self._stv_height,
            "activity": self._activity,
            "breathing_flow_rate_l_min": self._breathing_flow_rate_l_min,
            "mouth_scaling": self._mouth_scaling,
            "angle_deg": self._angle_deg,
            "body_temperature_k": self._body_temperature_k,
            "exhale_temperature_k": self._exhale_temperature_k,
            "exhale_co2_ppm": self._exhale_co2_ppm,
            "transient_sinusoidal": self._transient_sinusoidal,
            "breathing_freq_bpm": self._breathing_freq_bpm,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ManikinSpec":
        _check_no_extra_keys(data, set(cls._ALLOWED_KEYS), "ManikinSpec")
        if "type" in data and data["type"] != "ManikinSpec":
            raise ValueError(f"Expected type 'ManikinSpec', got {data['type']!r}.")
        return cls(
            identifier=data["identifier"],
            base_point=data.get("base_point", (0.0, 0.0, 0.0)),
            width=float(data.get("width", 0.4)),
            height=float(data.get("height", 1.7)),
            stv_height=float(data.get("stv_height", 0.17)),
            activity=_unwrap_str(data.get("activity", "light")),
            breathing_flow_rate_l_min=float(data.get("breathing_flow_rate_l_min", 7.2)),
            mouth_scaling=float(data.get("mouth_scaling", 4.0)),
            angle_deg=float(data.get("angle_deg", 0.0)),
            body_temperature_k=float(data.get("body_temperature_k", 307.15)),
            exhale_temperature_k=float(data.get("exhale_temperature_k", 309.15)),
            exhale_co2_ppm=float(data.get("exhale_co2_ppm", 38000.0)),
            transient_sinusoidal=bool(data.get("transient_sinusoidal", False)),
            breathing_freq_bpm=float(data.get("breathing_freq_bpm", 15.0)),
        )

    def duplicate(self) -> "ManikinSpec":
        return ManikinSpec.from_dict(self.to_dict())

    def __eq__(self, other: object) -> bool:
        return isinstance(other, ManikinSpec) and self.to_dict() == other.to_dict()

    def __repr__(self) -> str:
        return (
            f"ManikinSpec(id={self._identifier!r}, base={self._base_point}, "
            f"h={self._height}m, activity={self._activity!r})"
        )


# ---------------------------------------------------------------------------
# 3. ModelCarbonflyProperties (model.properties.carbonfly)
# ---------------------------------------------------------------------------


class ModelCarbonflyProperties:
    """Model-level Carbonfly extension properties attached as ``model.properties.carbonfly``."""

    __slots__ = (
        "_host",
        "_simulation_mode",
        "_solver_mode",
        "_ambient_co2_ppm",
        "_ambient_temperature_k",
        "_reference_pressure_pa",
        "_mass_fraction_conversion",
        "_turbulence_model",
        "_prandtl_number_t",
        "_schmidt_number_t",
        "_use_native_mapped_bcs",
        "_end_time",
        "_delta_t",
        "_write_interval",
        "_max_co",
        "_max_delta_t",
        "_radiation",
        "_manikins",
    )

    _ALLOWED_KEYS = frozenset(
        {
            "type",
            "simulation_mode",
            "solver_mode",
            "ambient_co2_ppm",
            "ambient_temperature_k",
            "reference_pressure_pa",
            "mass_fraction_conversion",
            "turbulence_model",
            "prandtl_number_t",
            "schmidt_number_t",
            "use_native_mapped_bcs",
            "end_time",
            "delta_t",
            "write_interval",
            "max_co",
            "max_delta_t",
            "radiation",
            "manikins",
        }
    )

    def __init__(
        self,
        host: Any = None,
        *,
        simulation_mode: str = "steady",
        solver_mode: str = "multicomponent",
        ambient_co2_ppm: float = 400.0,
        ambient_temperature_k: float = 295.15,
        reference_pressure_pa: float = 100000.0,
        mass_fraction_conversion: bool = True,
        turbulence_model: str = "RNGkEpsilon",
        prandtl_number_t: float = 0.85,
        schmidt_number_t: float = 0.7,
        use_native_mapped_bcs: bool = True,
        end_time: float = 1000.0,
        delta_t: float = 1.0,
        write_interval: float = 100.0,
        max_co: float = 1.0,
        max_delta_t: float = 0.2,
        radiation: CarbonflyRadiationSettings | Mapping[str, Any] | None = None,
        manikins: Sequence[ManikinSpec | Mapping[str, Any]] | None = None,
    ) -> None:
        self._host = host
        self.simulation_mode = simulation_mode
        self.solver_mode = solver_mode
        self.ambient_co2_ppm = ambient_co2_ppm
        self.ambient_temperature_k = ambient_temperature_k
        self.reference_pressure_pa = reference_pressure_pa
        self.mass_fraction_conversion = mass_fraction_conversion
        self.turbulence_model = turbulence_model
        self.prandtl_number_t = prandtl_number_t
        self.schmidt_number_t = schmidt_number_t
        self.use_native_mapped_bcs = use_native_mapped_bcs
        self.end_time = end_time
        self.delta_t = delta_t
        self.write_interval = write_interval
        self.max_co = max_co
        self.max_delta_t = max_delta_t
        if radiation is None:
            self._radiation = CarbonflyRadiationSettings()
        elif isinstance(radiation, CarbonflyRadiationSettings):
            self._radiation = radiation.duplicate()
        elif isinstance(radiation, Mapping):
            self._radiation = CarbonflyRadiationSettings.from_dict(radiation)
        else:
            raise TypeError(
                f"Expected CarbonflyRadiationSettings or dict, got {type(radiation).__name__}"
            )
        self._manikins: list[ManikinSpec] = []
        if manikins:
            for item in manikins:
                if isinstance(item, ManikinSpec):
                    self._manikins.append(item.duplicate())
                elif isinstance(item, Mapping):
                    self._manikins.append(ManikinSpec.from_dict(item))
                else:
                    raise TypeError(
                        f"Expected ManikinSpec or dict, got {type(item).__name__}"
                    )

    @property
    def host(self) -> Any:
        return self._host

    @property
    def simulation_mode(self) -> str:
        return self._simulation_mode

    @simulation_mode.setter
    def simulation_mode(self, value: str) -> None:
        self._simulation_mode = _validate_choice(
            value, CARBONFLY_SIMULATION_MODES, "simulation_mode"
        )

    @property
    def solver_mode(self) -> str:
        return self._solver_mode

    @solver_mode.setter
    def solver_mode(self, value: str) -> None:
        self._solver_mode = _validate_choice(
            value, CARBONFLY_SOLVER_MODES, "solver_mode"
        )

    @property
    def ambient_co2_ppm(self) -> float:
        return self._ambient_co2_ppm

    @ambient_co2_ppm.setter
    def ambient_co2_ppm(self, value: float) -> None:
        self._ambient_co2_ppm = _check_range(value, "ambient_co2_ppm", gt=0.0)

    @property
    def ambient_temperature_k(self) -> float:
        return self._ambient_temperature_k

    @ambient_temperature_k.setter
    def ambient_temperature_k(self, value: float) -> None:
        self._ambient_temperature_k = _check_range(value, "ambient_temperature_k", gt=0.0)

    @property
    def reference_pressure_pa(self) -> float:
        return self._reference_pressure_pa

    @reference_pressure_pa.setter
    def reference_pressure_pa(self, value: float) -> None:
        self._reference_pressure_pa = _check_range(value, "reference_pressure_pa", gt=0.0)

    @property
    def mass_fraction_conversion(self) -> bool:
        return self._mass_fraction_conversion

    @mass_fraction_conversion.setter
    def mass_fraction_conversion(self, value: bool) -> None:
        self._mass_fraction_conversion = bool(value)

    @property
    def turbulence_model(self) -> str:
        return self._turbulence_model

    @turbulence_model.setter
    def turbulence_model(self, value: str) -> None:
        self._turbulence_model = _validate_choice(
            value, CARBONFLY_TURBULENCE_MODELS, "turbulence_model"
        )

    @property
    def prandtl_number_t(self) -> float:
        return self._prandtl_number_t

    @prandtl_number_t.setter
    def prandtl_number_t(self, value: float) -> None:
        self._prandtl_number_t = _check_range(value, "prandtl_number_t", gt=0.0)

    @property
    def schmidt_number_t(self) -> float:
        return self._schmidt_number_t

    @schmidt_number_t.setter
    def schmidt_number_t(self, value: float) -> None:
        self._schmidt_number_t = _check_range(value, "schmidt_number_t", gt=0.0)

    @property
    def use_native_mapped_bcs(self) -> bool:
        return self._use_native_mapped_bcs

    @use_native_mapped_bcs.setter
    def use_native_mapped_bcs(self, value: bool) -> None:
        self._use_native_mapped_bcs = bool(value)

    @property
    def end_time(self) -> float:
        return self._end_time

    @end_time.setter
    def end_time(self, value: float) -> None:
        self._end_time = _check_range(value, "end_time", gt=0.0)

    @property
    def delta_t(self) -> float:
        return self._delta_t

    @delta_t.setter
    def delta_t(self, value: float) -> None:
        self._delta_t = _check_range(value, "delta_t", gt=0.0)

    @property
    def write_interval(self) -> float:
        return self._write_interval

    @write_interval.setter
    def write_interval(self, value: float) -> None:
        self._write_interval = _check_range(value, "write_interval", gt=0.0)

    @property
    def max_co(self) -> float:
        return self._max_co

    @max_co.setter
    def max_co(self, value: float) -> None:
        self._max_co = _check_range(value, "max_co", gt=0.0)

    @property
    def max_delta_t(self) -> float:
        return self._max_delta_t

    @max_delta_t.setter
    def max_delta_t(self, value: float) -> None:
        self._max_delta_t = _check_range(value, "max_delta_t", gt=0.0)

    @property
    def radiation(self) -> CarbonflyRadiationSettings:
        return self._radiation

    @radiation.setter
    def radiation(self, value: CarbonflyRadiationSettings) -> None:
        if not isinstance(value, CarbonflyRadiationSettings):
            raise TypeError(
                f"Expected CarbonflyRadiationSettings, got {type(value).__name__}"
            )
        self._radiation = value

    @property
    def manikins(self) -> list[ManikinSpec]:
        return self._manikins

    @manikins.setter
    def manikins(self, value: Sequence[ManikinSpec | Mapping[str, Any]]) -> None:
        parsed: list[ManikinSpec] = []
        for item in value:
            if isinstance(item, ManikinSpec):
                parsed.append(item)
            elif isinstance(item, Mapping):
                parsed.append(ManikinSpec.from_dict(item))
            else:
                raise TypeError(f"Expected ManikinSpec or dict, got {type(item).__name__}")
        self._manikins = parsed

    def to_dict(self, abridged: bool = False) -> dict[str, Any]:
        del abridged
        return {
            "carbonfly": {
                "type": "CarbonflyModelProperties",
                "simulation_mode": self._simulation_mode,
                "solver_mode": self._solver_mode,
                "ambient_co2_ppm": self._ambient_co2_ppm,
                "ambient_temperature_k": self._ambient_temperature_k,
                "reference_pressure_pa": self._reference_pressure_pa,
                "mass_fraction_conversion": self._mass_fraction_conversion,
                "turbulence_model": self._turbulence_model,
                "prandtl_number_t": self._prandtl_number_t,
                "schmidt_number_t": self._schmidt_number_t,
                "use_native_mapped_bcs": self._use_native_mapped_bcs,
                "end_time": self._end_time,
                "delta_t": self._delta_t,
                "write_interval": self._write_interval,
                "max_co": self._max_co,
                "max_delta_t": self._max_delta_t,
                "radiation": self._radiation.to_dict(),
                "manikins": [m.to_dict() for m in self._manikins],
            }
        }

    @classmethod
    def from_dict(
        cls, data: Mapping[str, Any], host: Any = None
    ) -> "ModelCarbonflyProperties":
        payload = data.get("carbonfly", data)
        if not isinstance(payload, Mapping):
            return cls(host)
        _check_no_extra_keys(payload, set(cls._ALLOWED_KEYS), "CarbonflyModelProperties")
        if "type" in payload and payload["type"] != "CarbonflyModelProperties":
            raise ValueError(
                f"Expected type 'CarbonflyModelProperties', got {payload['type']!r}."
            )
        rad_raw = payload.get("radiation")
        rad = (
            CarbonflyRadiationSettings.from_dict(rad_raw)
            if isinstance(rad_raw, Mapping)
            else CarbonflyRadiationSettings()
        )
        manikins_raw = payload.get("manikins") or []
        manikins = [
            m if isinstance(m, ManikinSpec) else ManikinSpec.from_dict(m)
            for m in manikins_raw
        ]
        return cls(
            host,
            simulation_mode=_unwrap_str(payload.get("simulation_mode", "steady")),
            solver_mode=_unwrap_str(payload.get("solver_mode", "multicomponent")),
            ambient_co2_ppm=float(payload.get("ambient_co2_ppm", 400.0)),
            ambient_temperature_k=float(payload.get("ambient_temperature_k", 295.15)),
            reference_pressure_pa=float(payload.get("reference_pressure_pa", 100000.0)),
            mass_fraction_conversion=bool(payload.get("mass_fraction_conversion", True)),
            turbulence_model=_unwrap_str(payload.get("turbulence_model", "RNGkEpsilon")),
            prandtl_number_t=float(payload.get("prandtl_number_t", 0.85)),
            schmidt_number_t=float(payload.get("schmidt_number_t", 0.7)),
            use_native_mapped_bcs=bool(payload.get("use_native_mapped_bcs", True)),
            end_time=float(payload.get("end_time", 1000.0)),
            delta_t=float(payload.get("delta_t", 1.0)),
            write_interval=float(payload.get("write_interval", 100.0)),
            max_co=float(payload.get("max_co", 1.0)),
            max_delta_t=float(payload.get("max_delta_t", 0.2)),
            radiation=rad,
            manikins=manikins,
        )

    def apply_properties_from_dict(self, data: Mapping[str, Any]) -> None:
        """Apply serialized Carbonfly extension properties to this object."""
        if isinstance(data.get("properties"), Mapping) and "carbonfly" in data["properties"]:
            payload = data["properties"]["carbonfly"]
        else:
            payload = data.get("carbonfly", data)
        if not isinstance(payload, Mapping):
            return
        loaded = ModelCarbonflyProperties.from_dict(payload, host=self._host)
        self._simulation_mode = loaded._simulation_mode
        self._solver_mode = loaded._solver_mode
        self._ambient_co2_ppm = loaded._ambient_co2_ppm
        self._ambient_temperature_k = loaded._ambient_temperature_k
        self._reference_pressure_pa = loaded._reference_pressure_pa
        self._mass_fraction_conversion = loaded._mass_fraction_conversion
        self._turbulence_model = loaded._turbulence_model
        self._prandtl_number_t = loaded._prandtl_number_t
        self._schmidt_number_t = loaded._schmidt_number_t
        self._use_native_mapped_bcs = loaded._use_native_mapped_bcs
        self._end_time = loaded._end_time
        self._delta_t = loaded._delta_t
        self._write_interval = loaded._write_interval
        self._max_co = loaded._max_co
        self._max_delta_t = loaded._max_delta_t
        self._radiation = loaded._radiation
        self._manikins = loaded._manikins

    def duplicate(self, new_host: Any = None) -> "ModelCarbonflyProperties":
        return ModelCarbonflyProperties(
            new_host or self._host,
            simulation_mode=self._simulation_mode,
            solver_mode=self._solver_mode,
            ambient_co2_ppm=self._ambient_co2_ppm,
            ambient_temperature_k=self._ambient_temperature_k,
            reference_pressure_pa=self._reference_pressure_pa,
            mass_fraction_conversion=self._mass_fraction_conversion,
            turbulence_model=self._turbulence_model,
            prandtl_number_t=self._prandtl_number_t,
            schmidt_number_t=self._schmidt_number_t,
            use_native_mapped_bcs=self._use_native_mapped_bcs,
            end_time=self._end_time,
            delta_t=self._delta_t,
            write_interval=self._write_interval,
            max_co=self._max_co,
            max_delta_t=self._max_delta_t,
            radiation=self._radiation.duplicate(),
            manikins=[m.duplicate() for m in self._manikins],
        )

    def is_equivalent(self, other: Any) -> bool:
        """Return True if other has equivalent Carbonfly extension properties."""
        return isinstance(other, ModelCarbonflyProperties) and self.to_dict() == other.to_dict()

    def reset_to_default(self) -> None:
        """Reset all Carbonfly extension properties to their default values."""
        fresh = ModelCarbonflyProperties(self._host)
        self.apply_properties_from_dict(fresh.to_dict())

    def ToString(self) -> str:
        return self.__repr__()

    def __repr__(self) -> str:
        return (
            f"ModelCarbonflyProperties(mode={self._simulation_mode!r}, "
            f"solver={self._solver_mode!r}, turb={self._turbulence_model!r}, "
            f"rad={self._radiation.model if self._radiation.enabled else 'off'!r})"
        )


# ---------------------------------------------------------------------------
# 4. SurfaceCarbonflyProperties (surface.properties.carbonfly)
# ---------------------------------------------------------------------------


class SurfaceCarbonflyProperties:
    """Surface-level Carbonfly extension properties attached as ``surface.properties.carbonfly``."""

    __slots__ = (
        "_host",
        "_role",
        "_emissivity",
        "_convective_h",
        "_ambient_temperature_k",
        "_supply_temperature_k",
        "_pair_return_patch",
        "_wind_pressure_pa",
        "_breathing_freq_bpm",
        "_minute_ventilation_l_min",
        "_mouth_scaling",
    )

    _ALLOWED_KEYS = frozenset(
        {
            "type",
            "role",
            "emissivity",
            "convective_h",
            "ambient_temperature_k",
            "supply_temperature_k",
            "pair_return_patch",
            "wind_pressure_pa",
            "breathing_freq_bpm",
            "minute_ventilation_l_min",
            "mouth_scaling",
        }
    )

    def __init__(
        self,
        host: Any = None,
        *,
        role: str = "wall",
        emissivity: float = 0.98,
        convective_h: float | None = None,
        ambient_temperature_k: float | None = None,
        supply_temperature_k: float | None = None,
        pair_return_patch: str | None = None,
        wind_pressure_pa: float = 0.0,
        breathing_freq_bpm: float | None = None,
        minute_ventilation_l_min: float | None = None,
        mouth_scaling: float | None = None,
    ) -> None:
        self._host = host
        self.role = role
        self.emissivity = emissivity
        self.convective_h = convective_h
        self.ambient_temperature_k = ambient_temperature_k
        self.supply_temperature_k = supply_temperature_k
        self.pair_return_patch = pair_return_patch
        self.wind_pressure_pa = wind_pressure_pa
        self.breathing_freq_bpm = breathing_freq_bpm
        self.minute_ventilation_l_min = minute_ventilation_l_min
        self.mouth_scaling = mouth_scaling

    @property
    def host(self) -> Any:
        return self._host

    @property
    def role(self) -> str:
        return self._role

    @role.setter
    def role(self, value: str) -> None:
        self._role = _validate_choice(value, CARBONFLY_SURFACE_ROLES, "role")

    @property
    def emissivity(self) -> float:
        return self._emissivity

    @emissivity.setter
    def emissivity(self, value: float) -> None:
        self._emissivity = _check_range(value, "emissivity", ge=0.0, le=1.0)

    @property
    def convective_h(self) -> float | None:
        return self._convective_h

    @convective_h.setter
    def convective_h(self, value: float | None) -> None:
        self._convective_h = (
            None if value is None else _check_range(value, "convective_h", ge=0.0)
        )

    @property
    def ambient_temperature_k(self) -> float | None:
        return self._ambient_temperature_k

    @ambient_temperature_k.setter
    def ambient_temperature_k(self, value: float | None) -> None:
        self._ambient_temperature_k = (
            None if value is None else _check_range(value, "ambient_temperature_k", gt=0.0)
        )

    @property
    def supply_temperature_k(self) -> float | None:
        return self._supply_temperature_k

    @supply_temperature_k.setter
    def supply_temperature_k(self, value: float | None) -> None:
        self._supply_temperature_k = (
            None if value is None else _check_range(value, "supply_temperature_k", gt=0.0)
        )

    @property
    def pair_return_patch(self) -> str | None:
        return self._pair_return_patch

    @pair_return_patch.setter
    def pair_return_patch(self, value: str | None) -> None:
        self._pair_return_patch = None if value is None else str(value).strip()

    @property
    def wind_pressure_pa(self) -> float:
        return self._wind_pressure_pa

    @wind_pressure_pa.setter
    def wind_pressure_pa(self, value: float) -> None:
        self._wind_pressure_pa = float(value)

    @property
    def breathing_freq_bpm(self) -> float | None:
        return self._breathing_freq_bpm

    @breathing_freq_bpm.setter
    def breathing_freq_bpm(self, value: float | None) -> None:
        self._breathing_freq_bpm = (
            None if value is None else _check_range(value, "breathing_freq_bpm", gt=0.0)
        )

    @property
    def minute_ventilation_l_min(self) -> float | None:
        return self._minute_ventilation_l_min

    @minute_ventilation_l_min.setter
    def minute_ventilation_l_min(self, value: float | None) -> None:
        self._minute_ventilation_l_min = (
            None
            if value is None
            else _check_range(value, "minute_ventilation_l_min", gt=0.0)
        )

    @property
    def mouth_scaling(self) -> float | None:
        return self._mouth_scaling

    @mouth_scaling.setter
    def mouth_scaling(self, value: float | None) -> None:
        self._mouth_scaling = (
            None
            if value is None
            else _check_range(value, "mouth_scaling", ge=1.0, le=10.0)
        )

    def to_dict(self, abridged: bool = False) -> dict[str, Any]:
        del abridged
        return {
            "carbonfly": {
                "type": "CarbonflySurfaceProperties",
                "role": self._role,
                "emissivity": self._emissivity,
                "convective_h": self._convective_h,
                "ambient_temperature_k": self._ambient_temperature_k,
                "supply_temperature_k": self._supply_temperature_k,
                "pair_return_patch": self._pair_return_patch,
                "wind_pressure_pa": self._wind_pressure_pa,
                "breathing_freq_bpm": self._breathing_freq_bpm,
                "minute_ventilation_l_min": self._minute_ventilation_l_min,
                "mouth_scaling": self._mouth_scaling,
            }
        }

    @classmethod
    def from_dict(
        cls, data: Mapping[str, Any], host: Any = None
    ) -> "SurfaceCarbonflyProperties":
        payload = data.get("carbonfly", data)
        if not isinstance(payload, Mapping):
            return cls(host)
        _check_no_extra_keys(payload, set(cls._ALLOWED_KEYS), "CarbonflySurfaceProperties")
        if "type" in payload and payload["type"] != "CarbonflySurfaceProperties":
            raise ValueError(
                f"Expected type 'CarbonflySurfaceProperties', got {payload['type']!r}."
            )
        return cls(
            host,
            role=_unwrap_str(payload.get("role", "wall")),
            emissivity=float(payload.get("emissivity", 0.98)),
            convective_h=payload.get("convective_h"),
            ambient_temperature_k=payload.get("ambient_temperature_k"),
            supply_temperature_k=payload.get("supply_temperature_k"),
            pair_return_patch=payload.get("pair_return_patch"),
            wind_pressure_pa=float(payload.get("wind_pressure_pa", 0.0)),
            breathing_freq_bpm=payload.get("breathing_freq_bpm"),
            minute_ventilation_l_min=payload.get("minute_ventilation_l_min"),
            mouth_scaling=payload.get("mouth_scaling"),
        )

    def apply_properties_from_dict(self, abridged_data: Mapping[str, Any]) -> None:
        """Apply serialized abridged Carbonfly properties to this object."""
        payload = abridged_data.get("carbonfly", abridged_data)
        if not isinstance(payload, Mapping):
            return
        loaded = SurfaceCarbonflyProperties.from_dict(payload, host=self._host)
        self._role = loaded._role
        self._emissivity = loaded._emissivity
        self._convective_h = loaded._convective_h
        self._ambient_temperature_k = loaded._ambient_temperature_k
        self._supply_temperature_k = loaded._supply_temperature_k
        self._pair_return_patch = loaded._pair_return_patch
        self._wind_pressure_pa = loaded._wind_pressure_pa
        self._breathing_freq_bpm = loaded._breathing_freq_bpm
        self._minute_ventilation_l_min = loaded._minute_ventilation_l_min
        self._mouth_scaling = loaded._mouth_scaling

    def duplicate(self, new_host: Any = None) -> "SurfaceCarbonflyProperties":
        return SurfaceCarbonflyProperties(
            new_host or self._host,
            role=self._role,
            emissivity=self._emissivity,
            convective_h=self._convective_h,
            ambient_temperature_k=self._ambient_temperature_k,
            supply_temperature_k=self._supply_temperature_k,
            pair_return_patch=self._pair_return_patch,
            wind_pressure_pa=self._wind_pressure_pa,
            breathing_freq_bpm=self._breathing_freq_bpm,
            minute_ventilation_l_min=self._minute_ventilation_l_min,
            mouth_scaling=self._mouth_scaling,
        )

    def is_equivalent(self, other: Any) -> bool:
        """Return True if other has equivalent Carbonfly extension properties."""
        return isinstance(other, SurfaceCarbonflyProperties) and self.to_dict() == other.to_dict()

    def reset_to_default(self) -> None:
        """Reset all Carbonfly extension properties to their default values."""
        fresh = SurfaceCarbonflyProperties(self._host)
        self.apply_properties_from_dict(fresh.to_dict())

    def ToString(self) -> str:
        return self.__repr__()

    def __repr__(self) -> str:
        return (
            f"SurfaceCarbonflyProperties(role={self._role!r}, "
            f"emissivity={self._emissivity})"
        )


# ---------------------------------------------------------------------------
# 5. ZoneCarbonflyProperties (zone.properties.carbonfly)
# ---------------------------------------------------------------------------


class ZoneCarbonflyProperties:
    """Zone-level Carbonfly extension properties attached as ``zone.properties.carbonfly``."""

    __slots__ = (
        "_host",
        "_iaq_standard",
        "_outdoor_co2_ppm",
        "_occupant_count",
        "_met",
        "_clo",
        "_position",
        "_quilt_thickness_cm",
    )

    _ALLOWED_KEYS = frozenset(
        {
            "type",
            "iaq_standard",
            "outdoor_co2_ppm",
            "occupant_count",
            "met",
            "clo",
            "position",
            "quilt_thickness_cm",
        }
    )

    def __init__(
        self,
        host: Any = None,
        *,
        iaq_standard: str = "EN",
        outdoor_co2_ppm: float = 400.0,
        occupant_count: int = 1,
        met: float = 1.2,
        clo: float = 0.5,
        position: str = "sitting",
        quilt_thickness_cm: float | None = None,
    ) -> None:
        self._host = host
        self.iaq_standard = iaq_standard
        self.outdoor_co2_ppm = outdoor_co2_ppm
        self.occupant_count = occupant_count
        self.met = met
        self.clo = clo
        self.position = position
        self.quilt_thickness_cm = quilt_thickness_cm

    @property
    def host(self) -> Any:
        return self._host

    @property
    def iaq_standard(self) -> str:
        return self._iaq_standard

    @iaq_standard.setter
    def iaq_standard(self, value: str) -> None:
        self._iaq_standard = _validate_choice(value, IAQ_STANDARDS, "iaq_standard")

    @property
    def outdoor_co2_ppm(self) -> float:
        return self._outdoor_co2_ppm

    @outdoor_co2_ppm.setter
    def outdoor_co2_ppm(self, value: float) -> None:
        self._outdoor_co2_ppm = _check_range(value, "outdoor_co2_ppm", gt=0.0)

    @property
    def occupant_count(self) -> int:
        return self._occupant_count

    @occupant_count.setter
    def occupant_count(self, value: int) -> None:
        ival = int(value)
        if ival < 0:
            raise ValueError(f"occupant_count must be >= 0, got {ival}.")
        self._occupant_count = ival

    @property
    def met(self) -> float:
        return self._met

    @met.setter
    def met(self, value: float) -> None:
        self._met = _check_range(value, "met", gt=0.0)

    @property
    def clo(self) -> float:
        return self._clo

    @clo.setter
    def clo(self, value: float) -> None:
        self._clo = _check_range(value, "clo", ge=0.0)

    @property
    def position(self) -> str:
        return self._position

    @position.setter
    def position(self, value: str) -> None:
        self._position = _validate_choice(value, OCCUPANT_POSITIONS, "position")

    @property
    def quilt_thickness_cm(self) -> float | None:
        return self._quilt_thickness_cm

    @quilt_thickness_cm.setter
    def quilt_thickness_cm(self, value: float | None) -> None:
        self._quilt_thickness_cm = (
            None if value is None else _check_range(value, "quilt_thickness_cm", ge=0.0)
        )

    def to_dict(self, abridged: bool = False) -> dict[str, Any]:
        del abridged
        return {
            "carbonfly": {
                "type": "CarbonflyZoneProperties",
                "iaq_standard": self._iaq_standard,
                "outdoor_co2_ppm": self._outdoor_co2_ppm,
                "occupant_count": self._occupant_count,
                "met": self._met,
                "clo": self._clo,
                "position": self._position,
                "quilt_thickness_cm": self._quilt_thickness_cm,
            }
        }

    @classmethod
    def from_dict(
        cls, data: Mapping[str, Any], host: Any = None
    ) -> "ZoneCarbonflyProperties":
        payload = data.get("carbonfly", data)
        if not isinstance(payload, Mapping):
            return cls(host)
        _check_no_extra_keys(payload, set(cls._ALLOWED_KEYS), "CarbonflyZoneProperties")
        if "type" in payload and payload["type"] != "CarbonflyZoneProperties":
            raise ValueError(
                f"Expected type 'CarbonflyZoneProperties', got {payload['type']!r}."
            )
        return cls(
            host,
            iaq_standard=_unwrap_str(payload.get("iaq_standard", "EN")),
            outdoor_co2_ppm=float(payload.get("outdoor_co2_ppm", 400.0)),
            occupant_count=int(payload.get("occupant_count", 1)),
            met=float(payload.get("met", 1.2)),
            clo=float(payload.get("clo", 0.5)),
            position=_unwrap_str(payload.get("position", "sitting")),
            quilt_thickness_cm=payload.get("quilt_thickness_cm"),
        )

    def apply_properties_from_dict(self, abridged_data: Mapping[str, Any]) -> None:
        """Apply serialized abridged Carbonfly properties to this object."""
        payload = abridged_data.get("carbonfly", abridged_data)
        if not isinstance(payload, Mapping):
            return
        loaded = ZoneCarbonflyProperties.from_dict(payload, host=self._host)
        self._iaq_standard = loaded._iaq_standard
        self._outdoor_co2_ppm = loaded._outdoor_co2_ppm
        self._occupant_count = loaded._occupant_count
        self._met = loaded._met
        self._clo = loaded._clo
        self._position = loaded._position
        self._quilt_thickness_cm = loaded._quilt_thickness_cm

    def duplicate(self, new_host: Any = None) -> "ZoneCarbonflyProperties":
        return ZoneCarbonflyProperties(
            new_host or self._host,
            iaq_standard=self._iaq_standard,
            outdoor_co2_ppm=self._outdoor_co2_ppm,
            occupant_count=self._occupant_count,
            met=self._met,
            clo=self._clo,
            position=self._position,
            quilt_thickness_cm=self._quilt_thickness_cm,
        )

    def is_equivalent(self, other: Any) -> bool:
        """Return True if other has equivalent Carbonfly extension properties."""
        return isinstance(other, ZoneCarbonflyProperties) and self.to_dict() == other.to_dict()

    def reset_to_default(self) -> None:
        """Reset all Carbonfly extension properties to their default values."""
        fresh = ZoneCarbonflyProperties(self._host)
        self.apply_properties_from_dict(fresh.to_dict())

    def ToString(self) -> str:
        return self.__repr__()

    def __repr__(self) -> str:
        return (
            f"ZoneCarbonflyProperties(iaq={self._iaq_standard!r}, "
            f"occ={self._occupant_count}, met={self._met}, clo={self._clo})"
        )


# Schema-aligned aliases
CarbonflyModelProperties = ModelCarbonflyProperties
CarbonflySurfaceProperties = SurfaceCarbonflyProperties
CarbonflyZoneProperties = ZoneCarbonflyProperties
