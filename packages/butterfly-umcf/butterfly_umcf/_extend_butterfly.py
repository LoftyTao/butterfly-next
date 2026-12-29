"""Auto-discovery hook extending ``butterfly-core`` with UMCF properties, writer, and CLI."""
from __future__ import annotations

from butterfly.model import Model
from butterfly.properties import (
    BoundarySurfaceProperties,
    ModelProperties,
    ZoneProperties,
)

from .properties import (
    ModelUMCFProperties,
    SurfaceUMCFProperties,
    ZoneUMCFProperties,
)
from .writer import write_umcf_case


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


_register_property(ModelProperties, "umcf", ModelUMCFProperties)
_register_property(BoundarySurfaceProperties, "umcf", SurfaceUMCFProperties)
_register_property(ZoneProperties, "umcf", ZoneUMCFProperties)


def _model_to_umcf_case(
    self: Model,
    case_dir,
    *,
    dialect: str = "foundation_v13",
    write_mesh_files: bool = True,
    include_libs: bool = False,
):
    return write_umcf_case(
        self,
        case_dir,
        dialect=dialect,
        write_mesh_files=write_mesh_files,
        include_libs=include_libs,
    )


Model.to_umcf_case = _model_to_umcf_case  # type: ignore[attr-defined]

try:
    import butterfly.writer.model as _bf_writer_model

    _bf_writer_model.umcf_case = write_umcf_case  # type: ignore[attr-defined]
except Exception:
    pass

# Register `butterfly umcf` CLI subgroup when butterfly.cli is available
try:
    from butterfly.cli import main as _butterfly_cli_main
    from .cli import umcf as _umcf_cli_group

    if "umcf" not in getattr(_butterfly_cli_main, "commands", {}):
        _butterfly_cli_main.add_command(_umcf_cli_group)
except Exception:
    pass
