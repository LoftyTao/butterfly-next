"""JSON Schema and OpenAPI 3.0.2 export utilities for butterfly-schema."""
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Type, Union
from pydantic import BaseModel
from pydantic_openapi_helper.core import get_openapi

from .carbonfly import CarbonflyModelProperties
from .model import Model
from .result import IAQResult, SimulationResult
from .solver import (
    IndoorAirflowRecipe,
    IndoorBuoyancyRecipe,
    IndoorCO2Recipe,
    MultiRegionSettings,
    OutdoorWindRecipe,
    RegionSpec,
    SolidMaterial,
)
from .umcf import UMCFModelProperties


SCHEMA_VERSION = '0.1.0'

DEFAULT_OPENAPI_MODELS: List[Type[BaseModel]] = [
    Model,
    SimulationResult,
    IAQResult,
    OutdoorWindRecipe,
    IndoorAirflowRecipe,
    IndoorBuoyancyRecipe,
    IndoorCO2Recipe,
    SolidMaterial,
    RegionSpec,
    MultiRegionSettings,
    UMCFModelProperties,
    CarbonflyModelProperties,
]


def get_json_schema(model_cls: Type[BaseModel] = Model) -> Dict[str, Any]:
    """Return a Pydantic v2 JSON Schema dictionary for the given schema model."""
    schema = model_cls.model_json_schema()
    schema.setdefault('$schema', 'https://json-schema.org/draft/2020-12/schema')
    return schema


def get_openapi_schema(
    version: str = SCHEMA_VERSION,
    title: str = 'Butterfly Model Schema',
    description: str = 'OpenAPI 3.0.2 schema definitions for Butterfly CFD (.bfjson) models.',
    openapi_version: str = '3.0.2',
    inheritance: bool = False,
    add_discriminator: bool = True,
    base_objects: Optional[List[Type[BaseModel]]] = None,
) -> Dict[str, Any]:
    """Return an OpenAPI 3.0.2 schema dictionary via pydantic-openapi-helper."""
    objs = base_objects if base_objects is not None else DEFAULT_OPENAPI_MODELS
    return get_openapi(
        base_object=objs,
        title=title,
        version=version,
        openapi_version=openapi_version,
        description=description,
        inheritance=inheritance,
        add_discriminator=add_discriminator,
    )


def export_json_schema(
    output_path: Union[str, Path],
    model_cls: Type[BaseModel] = Model,
    indent: int = 2,
) -> Path:
    """Write the JSON Schema of a Butterfly model to disk."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(get_json_schema(model_cls), indent=indent), encoding='utf-8')
    return out


def export_openapi_schema(
    output_path: Union[str, Path],
    version: str = SCHEMA_VERSION,
    inheritance: bool = False,
    add_discriminator: bool = True,
    indent: int = 2,
) -> Path:
    """Write the OpenAPI 3.0.2 schema of Butterfly models to disk."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    schema = get_openapi_schema(
        version=version,
        inheritance=inheritance,
        add_discriminator=add_discriminator,
    )
    out.write_text(json.dumps(schema, indent=indent), encoding='utf-8')
    return out
