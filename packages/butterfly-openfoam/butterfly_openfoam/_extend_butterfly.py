"""Auto-discovery hook extending ``butterfly-core`` with OpenFOAM properties, writers, and CLI."""
from __future__ import annotations

from butterfly.model import Model
from butterfly.properties import (
    BoundarySurfaceProperties,
    ModelProperties,
    ZoneProperties,
)

from .properties import (
    BoundarySurfaceOpenFOAMProperties,
    ModelOpenFOAMProperties,
    ZoneOpenFOAMProperties,
)
from .writer import write_openfoam_case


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


_register_property(ModelProperties, "openfoam", ModelOpenFOAMProperties)
_register_property(BoundarySurfaceProperties, "openfoam", BoundarySurfaceOpenFOAMProperties)
_register_property(ZoneProperties, "openfoam", ZoneOpenFOAMProperties)


def _model_to_openfoam_case(self: Model, case_dir, *, dialect=None, write_mesh_files: bool = True):
    return write_openfoam_case(
        self, case_dir, dialect=dialect, write_mesh_files=write_mesh_files
    )


Model.to_openfoam_case = _model_to_openfoam_case  # type: ignore[attr-defined]

try:
    import butterfly.writer.model as _bf_writer_model

    _bf_writer_model.openfoam_case = write_openfoam_case  # type: ignore[attr-defined]
except Exception:
    pass

# Register `butterfly openfoam` CLI subgroup when butterfly.cli is available
try:
    from butterfly.cli import main as _butterfly_cli_main
    from .cli import openfoam as _openfoam_cli_group

    if "openfoam" not in getattr(_butterfly_cli_main, "commands", {}):
        _butterfly_cli_main.add_command(_openfoam_cli_group)
except Exception:
    pass
