"""Auto-discovery hook extending ``butterfly-core`` with Carbonfly properties, writer, and CLI."""
from __future__ import annotations

from butterfly.model import Model
from butterfly.properties import (
    BoundarySurfaceProperties,
    ModelProperties,
    ZoneProperties,
)

from .properties import (
    ModelCarbonflyProperties,
    SurfaceCarbonflyProperties,
    ZoneCarbonflyProperties,
)
from .writer import write_carbonfly_case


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


_register_property(ModelProperties, "carbonfly", ModelCarbonflyProperties)
_register_property(BoundarySurfaceProperties, "carbonfly", SurfaceCarbonflyProperties)
_register_property(ZoneProperties, "carbonfly", ZoneCarbonflyProperties)


def _model_to_carbonfly_case(
    self: Model,
    case_dir,
    *,
    dialect: str = "foundation_v13",
    write_mesh_files: bool = True,
    numerics: str = "default",
    manikin_mesh: str = "model",
):
    return write_carbonfly_case(
        self,
        case_dir,
        dialect=dialect,
        write_mesh_files=write_mesh_files,
        numerics=numerics,
        manikin_mesh=manikin_mesh,
    )


Model.to_carbonfly_case = _model_to_carbonfly_case  # type: ignore[attr-defined]

try:
    import butterfly.writer.model as _bf_writer_model

    _bf_writer_model.carbonfly_case = write_carbonfly_case  # type: ignore[attr-defined]
except Exception:
    pass

# Register `butterfly carbonfly` CLI subgroup when butterfly.cli is available
try:
    from butterfly.cli import main as _butterfly_cli_main
    from .cli import carbonfly as _carbonfly_cli_group

    if "carbonfly" not in getattr(_butterfly_cli_main, "commands", {}):
        _butterfly_cli_main.add_command(_carbonfly_cli_group)
except Exception:
    pass
