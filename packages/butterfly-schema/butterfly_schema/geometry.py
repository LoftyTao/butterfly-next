"""3D geometry schema objects compatible with ladybug-geometry."""
from typing import Annotated, List, Literal, Union
from pydantic import Field, model_validator

from ._base import NoExtraBaseModel


FloatTuple3 = Annotated[List[float], Field(min_length=3, max_length=3)]


class Point3D(NoExtraBaseModel):
    """A point in 3D Cartesian space matching ladybug_geometry Point3D.to_dict()."""

    type: Literal['Point3D'] = 'Point3D'

    x: float = Field(..., description='X coordinate.')
    y: float = Field(..., description='Y coordinate.')
    z: float = Field(..., description='Z coordinate.')


class Vector3D(NoExtraBaseModel):
    """A 3D vector matching ladybug_geometry Vector3D.to_dict()."""

    type: Literal['Vector3D'] = 'Vector3D'

    x: float = Field(..., description='X component of the vector.')
    y: float = Field(..., description='Y component of the vector.')
    z: float = Field(..., description='Z component of the vector.')


class Plane(NoExtraBaseModel):
    """A plane in 3D space matching ladybug_geometry Plane.to_dict()."""

    type: Literal['Plane'] = 'Plane'

    n: FloatTuple3 = Field(
        ...,
        description='Plane normal vector as 3 (x, y, z) values.'
    )

    o: FloatTuple3 = Field(
        ...,
        description='Plane origin point as 3 (x, y, z) values.'
    )

    x: Union[FloatTuple3, None] = Field(
        default=None,
        description='Optional plane x-axis vector as 3 (x, y, z) values.'
    )


class Color(NoExtraBaseModel):
    """An RGBA color matching ladybug-core / honeybee-schema Color."""

    type: Literal['Color'] = 'Color'

    r: int = Field(..., ge=0, le=255, description='Red channel (0-255).')
    g: int = Field(..., ge=0, le=255, description='Green channel (0-255).')
    b: int = Field(..., ge=0, le=255, description='Blue channel (0-255).')
    a: int = Field(default=255, ge=0, le=255, description='Alpha channel (0-255).')


class Face3D(NoExtraBaseModel):
    """A single planar face in 3D space matching ladybug_geometry Face3D.to_dict()."""

    type: Literal['Face3D'] = 'Face3D'

    boundary: List[FloatTuple3] = Field(
        ...,
        min_length=3,
        description='Outer boundary vertices as a list of at least 3 [x, y, z] points.'
    )

    holes: Union[List[Annotated[List[FloatTuple3], Field(min_length=3)]], None] = Field(
        default=None,
        description='Optional list of holes; each hole is a list of at least 3 '
        '[x, y, z] points.'
    )

    plane: Union[Plane, None] = Field(
        default=None,
        description='Optional Plane in which the face lies.'
    )


class Mesh3D(NoExtraBaseModel):
    """A 3D triangulated or quad mesh matching ladybug_geometry Mesh3D.to_dict()."""

    type: Literal['Mesh3D'] = 'Mesh3D'

    vertices: List[FloatTuple3] = Field(
        ...,
        min_length=3,
        description='Mesh vertices as a list of at least 3 [x, y, z] points.'
    )

    faces: List[Annotated[List[Annotated[int, Field(ge=0)]], Field(min_length=3, max_length=4)]] = Field(
        ...,
        min_length=1,
        description='Mesh faces as index tuples of 3 or 4 vertex indices.'
    )

    colors: Union[List[Color], None] = Field(
        default=None,
        description='Optional list of per-face or per-vertex RGBA colors.'
    )


class BoundingBox3D(NoExtraBaseModel):
    """An axis-aligned 3D bounding box defined by min_point and max_point."""

    type: Literal['BoundingBox3D'] = 'BoundingBox3D'

    min_point: Point3D = Field(
        ...,
        description='Minimum corner point (xmin, ymin, zmin).'
    )

    max_point: Point3D = Field(
        ...,
        description='Maximum corner point (xmax, ymax, zmax).'
    )

    @model_validator(mode='after')
    def check_min_le_max(self) -> 'BoundingBox3D':
        for axis in ('x', 'y', 'z'):
            lo = getattr(self.min_point, axis)
            hi = getattr(self.max_point, axis)
            if lo > hi:
                raise ValueError(
                    f'BoundingBox3D min_point.{axis} ({lo}) must be <= '
                    f'max_point.{axis} ({hi}).'
                )
        return self
