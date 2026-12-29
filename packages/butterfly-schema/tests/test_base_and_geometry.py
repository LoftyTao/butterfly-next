"""Tests for base classes and 3D geometry schemas."""
import pytest
from pydantic import ValidationError
from ladybug_geometry.geometry3d import Face3D as LGBFace3D
from ladybug_geometry.geometry3d import Mesh3D as LGBMesh3D
from ladybug_geometry.geometry3d import Plane as LGBPlane
from ladybug_geometry.geometry3d import Point3D as LGBPoint3D
from ladybug_geometry.geometry3d import Vector3D as LGBVector3D

from butterfly_schema._base import ExtensiblePropertiesBase, IDdBaseModel, NoExtraBaseModel
from butterfly_schema.geometry import (
    BoundingBox3D,
    Color,
    Face3D,
    Mesh3D,
    Plane,
    Point3D,
    Vector3D,
)


class _StrictSample(NoExtraBaseModel):
    a: int = 1


class _IDdSample(IDdBaseModel):
    pass


class _ExtPropsSample(ExtensiblePropertiesBase):
    known: str = 'ok'


def test_no_extra_forbids_unknown_keys():
    obj = _StrictSample(a=2)
    assert obj.a == 2
    with pytest.raises(ValidationError) as exc_info:
        _StrictSample(a=2, unknown_key=123)
    assert 'extra_forbidden' in str(exc_info.value)


@pytest.mark.parametrize('valid_id', ['wall_01', '_inlet', 'BuildingA', 'A', 'a' * 64])
def test_idd_valid_openfoam_identifiers(valid_id):
    obj = _IDdSample(identifier=valid_id, display_name='Wall #1 (South)', user_data={'k': [1, 2]})
    assert obj.identifier == valid_id
    assert obj.display_name == 'Wall #1 (South)'


@pytest.mark.parametrize('bad_id', ['', '1wall', 'wall-01', 'wall 01', 'wall.01', 'wall/01', 'a' * 65])
def test_idd_rejects_invalid_openfoam_identifiers(bad_id):
    with pytest.raises(ValidationError):
        _IDdSample(identifier=bad_id)


def test_extensible_properties_allows_extra_keys():
    obj = _ExtPropsSample(known='hi', custom_plugin={'alpha': 0.5})
    assert obj.known == 'hi'
    assert obj.model_dump()['custom_plugin'] == {'alpha': 0.5}


def test_ladybug_geometry_roundtrip():
    p = LGBPoint3D(1.5, -2.0, 3.25)
    v = LGBVector3D(0.0, 0.0, 1.0)
    pl = LGBPlane(v, p)
    f = LGBFace3D([
        LGBPoint3D(0, 0, 0),
        LGBPoint3D(4, 0, 0),
        LGBPoint3D(4, 3, 0),
        LGBPoint3D(0, 3, 0),
    ])
    m = LGBMesh3D(
        [LGBPoint3D(0, 0, 0), LGBPoint3D(1, 0, 0), LGBPoint3D(1, 1, 0)],
        [(0, 1, 2)],
    )

    assert Point3D.model_validate(p.to_dict()).x == 1.5
    assert Vector3D.model_validate(v.to_dict()).z == 1.0
    assert Plane.model_validate(pl.to_dict()).n == [0.0, 0.0, 1.0]
    assert len(Face3D.model_validate(f.to_dict()).boundary) == 4
    assert len(Mesh3D.model_validate(m.to_dict()).faces) == 1


def test_mesh3d_with_colors():
    m = Mesh3D(
        vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0]],
        faces=[[0, 1, 2]],
        colors=[Color(r=255, g=0, b=128)],
    )
    assert m.colors[0].a == 255


def test_bounding_box_validation():
    bbox = BoundingBox3D(
        min_point=Point3D(x=0, y=0, z=0),
        max_point=Point3D(x=10, y=10, z=5),
    )
    assert bbox.max_point.z == 5

    with pytest.raises(ValidationError):
        BoundingBox3D(
            min_point=Point3D(x=10, y=0, z=0),
            max_point=Point3D(x=5, y=10, z=5),
        )
