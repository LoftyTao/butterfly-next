# coding: utf-8
"""Auto-discovery hook extending ``butterfly-core`` with Honeybee properties and CLI."""
from __future__ import annotations

from butterfly.model import Model
from butterfly.properties import (
    BoundarySurfaceProperties,
    ModelProperties,
    ZoneProperties,
)

from .energy import apply_energy_sql
from .properties import (
    BoundarySurfaceHoneybeeProperties,
    ModelHoneybeeProperties,
    ZoneHoneybeeProperties,
)
from .radiance import apply_radiance_solar_flux


def _register_property(target_cls: type, attr_name: str, prop_cls: type) -> None:
    if hasattr(target_cls, "add_extension_property"):
        try:
            target_cls.add_extension_property(attr_name, prop_cls)
            return
        except Exception:
            pass

    private_name = f"_{attr_name}"
    setattr(target_cls, private_name, None)

    def _getter(self):  # type: ignore[no-untyped-def]
        val = getattr(self, private_name, None)
        if val is None:
            val = prop_cls(self.host)
            setattr(self, private_name, val)
        return val

    setattr(target_cls, attr_name, property(_getter))


_register_property(ModelProperties, "honeybee", ModelHoneybeeProperties)
_register_property(BoundarySurfaceProperties, "honeybee", BoundarySurfaceHoneybeeProperties)
_register_property(ZoneProperties, "honeybee", ZoneHoneybeeProperties)


def _model_apply_energy_sql(self: Model, sql_path, **kwargs):
    return apply_energy_sql(self, sql_path, **kwargs)


def _model_apply_radiance_solar_flux(self: Model, surface_irradiance_w_m2, **kwargs):
    return apply_radiance_solar_flux(self, surface_irradiance_w_m2, **kwargs)


Model.apply_energy_sql = _model_apply_energy_sql  # type: ignore[attr-defined]
Model.apply_radiance_solar_flux = _model_apply_radiance_solar_flux  # type: ignore[attr-defined]

# Register `butterfly honeybee` CLI subgroup when butterfly.cli is available
try:
    from butterfly.cli import main as _butterfly_cli_main
    from .cli import honeybee as _honeybee_cli_group

    if "honeybee" not in getattr(_butterfly_cli_main, "commands", {}):
        _butterfly_cli_main.add_command(_honeybee_cli_group)
except Exception:
    pass
