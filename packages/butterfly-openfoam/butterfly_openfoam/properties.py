"""Butterfly extension property containers for ``butterfly-openfoam``.

Follows Ladybug Tools Core SDK extension property contract:
- ``ModelOpenFOAMProperties`` -> ``model.properties.openfoam``
- ``BoundarySurfaceOpenFOAMProperties`` -> ``surface.properties.openfoam``
- ``ZoneOpenFOAMProperties`` -> ``zone.properties.openfoam``
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from .dialect import SUPPORTED_DIALECTS, get_dialect
from .wsl import WSLConfig


class ModelOpenFOAMProperties:
    """OpenFOAM-specific execution & dictionary overrides on ``butterfly.Model``."""

    __slots__ = (
        "_host",
        "_dialect",
        "_wsl_config",
        "_extra_control_dict",
        "_extra_fv_schemes",
        "_extra_fv_solution",
    )

    def __init__(
        self,
        host: Any,
        *,
        dialect: str | None = None,
        wsl_config: WSLConfig | None = None,
        extra_control_dict: Mapping[str, Any] | None = None,
        extra_fv_schemes: Mapping[str, Any] | None = None,
        extra_fv_solution: Mapping[str, Any] | None = None,
    ) -> None:
        self._host = host
        self._dialect: str | None = get_dialect(dialect).name if dialect is not None else None
        self._wsl_config = wsl_config or WSLConfig()
        self._extra_control_dict = dict(extra_control_dict or {})
        self._extra_fv_schemes = dict(extra_fv_schemes or {})
        self._extra_fv_solution = dict(extra_fv_solution or {})

    @property
    def host(self) -> Any:
        return self._host

    @property
    def dialect_override(self) -> str | None:
        """Explicitly set dialect override, or None if inheriting from solver_settings."""
        return self._dialect

    @property
    def dialect(self) -> str:
        if self._dialect is not None:
            return self._dialect
        ss = getattr(self._host, "solver_settings", None) if self._host is not None else None
        ss_dialect = getattr(ss, "dialect", None) if ss is not None else None
        if ss_dialect:
            return get_dialect(str(ss_dialect)).name
        return SUPPORTED_DIALECTS[0]

    @dialect.setter
    def dialect(self, value: str | None) -> None:
        self._dialect = None if value is None else get_dialect(value).name

    @property
    def wsl_config(self) -> WSLConfig:
        return self._wsl_config

    @wsl_config.setter
    def wsl_config(self, value: WSLConfig) -> None:
        if not isinstance(value, WSLConfig):
            raise TypeError(f"Expected WSLConfig, got {type(value).__name__}")
        self._wsl_config = value

    @property
    def extra_control_dict(self) -> dict[str, Any]:
        return self._extra_control_dict

    @property
    def extra_fv_schemes(self) -> dict[str, Any]:
        return self._extra_fv_schemes

    @property
    def extra_fv_solution(self) -> dict[str, Any]:
        return self._extra_fv_solution

    def to_dict(self) -> dict[str, Any]:
        return {
            "openfoam": {
                "type": "ModelOpenFOAMProperties",
                "dialect": self.dialect,
                "wsl_config": self._wsl_config.to_dict(),
                "extra_control_dict": deepcopy(self._extra_control_dict),
                "extra_fv_schemes": deepcopy(self._extra_fv_schemes),
                "extra_fv_solution": deepcopy(self._extra_fv_solution),
            }
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], host: Any = None) -> "ModelOpenFOAMProperties":
        payload = data.get("openfoam", data)
        wsl_raw = payload.get("wsl_config")
        wsl_cfg = WSLConfig.from_dict(wsl_raw) if isinstance(wsl_raw, Mapping) else WSLConfig()
        raw_dialect = payload.get("dialect")
        return cls(
            host,
            dialect=str(raw_dialect) if raw_dialect is not None else None,
            wsl_config=wsl_cfg,
            extra_control_dict=payload.get("extra_control_dict") or {},
            extra_fv_schemes=payload.get("extra_fv_schemes") or {},
            extra_fv_solution=payload.get("extra_fv_solution") or {},
        )

    def apply_properties_from_dict(self, data: Mapping[str, Any]) -> None:
        """Apply serialized OpenFOAM extension properties to this object."""
        if isinstance(data.get("properties"), Mapping) and "openfoam" in data["properties"]:
            payload = data["properties"]["openfoam"]
        else:
            payload = data.get("openfoam", data)
        if not isinstance(payload, Mapping):
            return
        if "dialect" in payload:
            self.dialect = str(payload["dialect"])
        if isinstance(payload.get("wsl_config"), Mapping):
            self._wsl_config = WSLConfig.from_dict(payload["wsl_config"])
        if isinstance(payload.get("extra_control_dict"), Mapping):
            self._extra_control_dict = dict(payload["extra_control_dict"])
        if isinstance(payload.get("extra_fv_schemes"), Mapping):
            self._extra_fv_schemes = dict(payload["extra_fv_schemes"])
        if isinstance(payload.get("extra_fv_solution"), Mapping):
            self._extra_fv_solution = dict(payload["extra_fv_solution"])

    def duplicate(self, new_host: Any = None) -> "ModelOpenFOAMProperties":
        return ModelOpenFOAMProperties(
            new_host or self._host,
            dialect=self._dialect,
            wsl_config=WSLConfig.from_dict(self._wsl_config.to_dict()),
            extra_control_dict=deepcopy(self._extra_control_dict),
            extra_fv_schemes=deepcopy(self._extra_fv_schemes),
            extra_fv_solution=deepcopy(self._extra_fv_solution),
        )

    def is_equivalent(self, other: Any) -> bool:
        """Return True if other has equivalent OpenFOAM extension properties."""
        if not isinstance(other, ModelOpenFOAMProperties):
            return False
        return (
            self.dialect == other.dialect
            and self._wsl_config == other._wsl_config
            and self._extra_control_dict == other._extra_control_dict
            and self._extra_fv_schemes == other._extra_fv_schemes
            and self._extra_fv_solution == other._extra_fv_solution
        )

    def reset_to_default(self) -> None:
        """Reset all OpenFOAM extension properties to their default values."""
        self._dialect = None
        self._wsl_config = WSLConfig()
        self._extra_control_dict.clear()
        self._extra_fv_schemes.clear()
        self._extra_fv_solution.clear()

    def ToString(self) -> str:
        return self.__repr__()

    def __repr__(self) -> str:
        return (
            f"ModelOpenFOAMProperties(dialect={self.dialect!r}, "
            f"distro={self._wsl_config.distro!r})"
        )


class BoundarySurfaceOpenFOAMProperties:
    """OpenFOAM-specific patch overrides on ``butterfly.surface.BoundarySurface``."""

    __slots__ = ("_host", "_patch_type_override", "_extra_field_bcs")

    def __init__(
        self,
        host: Any,
        *,
        patch_type_override: str | None = None,
        extra_field_bcs: Mapping[str, Mapping[str, Any]] | None = None,
    ) -> None:
        self._host = host
        self._patch_type_override = patch_type_override
        self._extra_field_bcs = {k: dict(v) for k, v in (extra_field_bcs or {}).items()}

    @property
    def host(self) -> Any:
        return self._host

    @property
    def patch_type_override(self) -> str | None:
        return self._patch_type_override

    @patch_type_override.setter
    def patch_type_override(self, value: str | None) -> None:
        self._patch_type_override = value

    @property
    def extra_field_bcs(self) -> dict[str, dict[str, Any]]:
        return self._extra_field_bcs

    def to_dict(self, abridged: bool = False) -> dict[str, Any]:
        return {
            "openfoam": {
                "type": (
                    "BoundarySurfaceOpenFOAMPropertiesAbridged"
                    if abridged
                    else "BoundarySurfaceOpenFOAMProperties"
                ),
                "patch_type_override": self._patch_type_override,
                "extra_field_bcs": deepcopy(self._extra_field_bcs),
            }
        }

    @classmethod
    def from_dict(
        cls, data: Mapping[str, Any], host: Any = None
    ) -> "BoundarySurfaceOpenFOAMProperties":
        payload = data.get("openfoam", data)
        return cls(
            host,
            patch_type_override=payload.get("patch_type_override"),
            extra_field_bcs=payload.get("extra_field_bcs") or {},
        )

    def apply_properties_from_dict(self, abridged_data: Mapping[str, Any]) -> None:
        """Apply serialized abridged OpenFOAM properties to this object."""
        payload = abridged_data.get("openfoam", abridged_data)
        if not isinstance(payload, Mapping):
            return
        self._patch_type_override = payload.get("patch_type_override")
        if isinstance(payload.get("extra_field_bcs"), Mapping):
            self._extra_field_bcs = {
                k: dict(v) for k, v in payload["extra_field_bcs"].items()
            }

    def duplicate(self, new_host: Any = None) -> "BoundarySurfaceOpenFOAMProperties":
        return BoundarySurfaceOpenFOAMProperties(
            new_host or self._host,
            patch_type_override=self._patch_type_override,
            extra_field_bcs=deepcopy(self._extra_field_bcs),
        )

    def is_equivalent(self, other: Any) -> bool:
        """Return True if other has equivalent OpenFOAM extension properties."""
        return (
            isinstance(other, BoundarySurfaceOpenFOAMProperties)
            and self._patch_type_override == other._patch_type_override
            and self._extra_field_bcs == other._extra_field_bcs
        )

    def reset_to_default(self) -> None:
        """Reset all OpenFOAM extension properties to their default values."""
        self._patch_type_override = None
        self._extra_field_bcs.clear()

    def ToString(self) -> str:
        return self.__repr__()

    def __repr__(self) -> str:
        return f"BoundarySurfaceOpenFOAMProperties(patch_type={self._patch_type_override!r})"


class ZoneOpenFOAMProperties:
    """OpenFOAM-specific cellZone/fvModels overrides on ``butterfly.zone.Zone``."""

    __slots__ = ("_host", "_cell_zone_name", "_extra_fv_models")

    def __init__(
        self,
        host: Any,
        *,
        cell_zone_name: str | None = None,
        extra_fv_models: Mapping[str, Any] | None = None,
    ) -> None:
        self._host = host
        self._cell_zone_name = cell_zone_name
        self._extra_fv_models = dict(extra_fv_models or {})

    @property
    def host(self) -> Any:
        return self._host

    @property
    def cell_zone_name(self) -> str | None:
        return self._cell_zone_name

    @cell_zone_name.setter
    def cell_zone_name(self, value: str | None) -> None:
        self._cell_zone_name = value

    @property
    def extra_fv_models(self) -> dict[str, Any]:
        return self._extra_fv_models

    def to_dict(self, abridged: bool = False) -> dict[str, Any]:
        return {
            "openfoam": {
                "type": (
                    "ZoneOpenFOAMPropertiesAbridged"
                    if abridged
                    else "ZoneOpenFOAMProperties"
                ),
                "cell_zone_name": self._cell_zone_name,
                "extra_fv_models": deepcopy(self._extra_fv_models),
            }
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], host: Any = None) -> "ZoneOpenFOAMProperties":
        payload = data.get("openfoam", data)
        return cls(
            host,
            cell_zone_name=payload.get("cell_zone_name"),
            extra_fv_models=payload.get("extra_fv_models") or {},
        )

    def apply_properties_from_dict(self, abridged_data: Mapping[str, Any]) -> None:
        """Apply serialized abridged OpenFOAM properties to this object."""
        payload = abridged_data.get("openfoam", abridged_data)
        if not isinstance(payload, Mapping):
            return
        self._cell_zone_name = payload.get("cell_zone_name")
        if isinstance(payload.get("extra_fv_models"), Mapping):
            self._extra_fv_models = dict(payload["extra_fv_models"])

    def duplicate(self, new_host: Any = None) -> "ZoneOpenFOAMProperties":
        return ZoneOpenFOAMProperties(
            new_host or self._host,
            cell_zone_name=self._cell_zone_name,
            extra_fv_models=deepcopy(self._extra_fv_models),
        )

    def is_equivalent(self, other: Any) -> bool:
        """Return True if other has equivalent OpenFOAM extension properties."""
        return (
            isinstance(other, ZoneOpenFOAMProperties)
            and self._cell_zone_name == other._cell_zone_name
            and self._extra_fv_models == other._extra_fv_models
        )

    def reset_to_default(self) -> None:
        """Reset all OpenFOAM extension properties to their default values."""
        self._cell_zone_name = None
        self._extra_fv_models.clear()

    def ToString(self) -> str:
        return self.__repr__()

    def __repr__(self) -> str:
        return f"ZoneOpenFOAMProperties(cell_zone={self._cell_zone_name!r})"
