"""Base Pydantic v2 schema classes for Butterfly."""
from typing import Any, Dict, Union
from pydantic import BaseModel, ConfigDict, Field


OPENFOAM_ID_PATTERN = r'^[A-Za-z_][A-Za-z0-9_]{0,63}$'


class NoExtraBaseModel(BaseModel):
    """Base class for all non-extensible Butterfly schema objects.

    Forbids unknown keys so typos or invalid fields fail validation immediately.
    """

    model_config = ConfigDict(extra='forbid')


class IDdBaseModel(NoExtraBaseModel):
    """Base class for all identifiable Butterfly domain objects.

    Enforces OpenFOAM-safe identifiers (ASCII letters, digits, underscores;
    must start with a letter or underscore; 1..64 chars; no spaces, slashes,
    or hyphens).
    """

    identifier: str = Field(
        ...,
        pattern=OPENFOAM_ID_PATTERN,
        min_length=1,
        max_length=64,
        description='Unique OpenFOAM-safe object identifier (1-64 chars, starts '
        'with a letter or underscore, contains only ASCII letters, digits, and '
        'underscores).'
    )

    display_name: Union[str, None] = Field(
        default=None,
        description='Display name of the object with no character restrictions.'
    )

    user_data: Union[Dict[str, Any], None] = Field(
        default=None,
        description='Optional dictionary of user metadata associated with the '
        'object. All keys and values should be JSON-serializable.'
    )


class ExtensiblePropertiesBase(BaseModel):
    """Base class for extensible Properties containers.

    Allows additional extension keys (e.g. openfoam, umcf, honeybee, or
    third-party plugins) without failing core schema validation.
    """

    model_config = ConfigDict(extra='allow')
