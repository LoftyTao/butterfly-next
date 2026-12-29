# coding: utf-8
"""Tests for core typing, lockable, config, properties, and extension discovery."""
import json
import sys
import pytest

from butterfly._base import _Base, IDdBase
from butterfly._lockable import lockable
from butterfly.config import Folders, folders
from butterfly.extensionutil import discover_extensions, model_extension_dicts
from butterfly.properties import (
    BoundarySurfaceProperties,
    ModelProperties,
    ZoneProperties,
    add_extension_property,
)
from butterfly.typing import (
    clean_and_id_identifier,
    clean_identifier,
    float_in_range,
    float_positive,
    int_in_range,
    valid_identifier,
)
from butterfly.units import conversion_factor_to_meters


def test_openfoam_safe_identifiers():
    assert valid_identifier('Building_01') == 'Building_01'
    assert valid_identifier('_patch_a') == '_patch_a'

    for bad in ('', '123leading', 'has space', 'bad-hyphen', 'dot.name', 'a' * 65):
        with pytest.raises(ValueError):
            valid_identifier(bad)

    with pytest.raises(TypeError):
        valid_identifier(123)

    assert clean_identifier('South Wall #1!') == 'South_Wall_1_'
    assert clean_identifier('123Room').startswith('bf_123')
    assert valid_identifier(clean_identifier('   '))
    uid = clean_and_id_identifier('Office Room')
    assert valid_identifier(uid)


def test_numeric_validators_and_units():
    assert float_in_range(0.5, 0.0, 1.0) == 0.5
    assert float_positive(0.0) == 0.0
    assert int_in_range(3, 1, 10) == 3
    with pytest.raises(ValueError):
        float_in_range(1.5, 0.0, 1.0)
    with pytest.raises(ValueError):
        float_positive(-0.1)
    with pytest.raises(TypeError):
        float_positive(True)

    assert conversion_factor_to_meters('Meters') == 1.0
    assert conversion_factor_to_meters('Millimeters') == 0.001
    assert conversion_factor_to_meters('Feet') == pytest.approx(0.3048)
    with pytest.raises(ValueError):
        conversion_factor_to_meters('Parsecs')


def test_lockable_and_base():
    @lockable
    class Sample(object):
        __slots__ = ('_locked', 'x')

        def __init__(self, x):
            self._locked = False
            self.x = x

    s = Sample(1)
    s.x = 2
    s.lock()
    with pytest.raises(AttributeError):
        s.x = 3
    s.unlock()
    s.x = 4
    assert s.x == 4

    assert IDdBase is _Base
    b = _Base('Wall_1', display_name='South Wall', user_data={'a': 1})
    assert b.full_id == 'South Wall[Wall_1]'
    b2 = b.duplicate()
    assert b2.identifier == 'Wall_1'
    assert b2.user_data == {'a': 1}
    assert b2.ToString() == repr(b2)


def test_config_folders(tmp_path):
    assert folders.wsl_distro == 'Ubuntu-24.04'
    assert folders.openfoam_dialect == 'foundation_v13'
    cfg_path = tmp_path / 'custom_config.json'
    cfg_path.write_text(
        json.dumps({
            'default_simulation_folder': str(tmp_path / 'sims'),
            'wsl_distro': 'Ubuntu-24.04',
            'openfoam_dialect': 'esi_v2412',
            'openfoam_version': 'v2412',
            'openfoam_bashrc': '/usr/lib/openfoam/openfoam2412/etc/bashrc',
        }),
        encoding='utf-8',
    )
    custom = Folders(config_file=str(cfg_path))
    assert custom.openfoam_dialect == 'esi_v2412'
    assert custom.openfoam_version == 'v2412'
    assert custom.to_dict()['wsl_distro'] == 'Ubuntu-24.04'


def test_extension_auto_discovery_and_property_hook(tmp_path, monkeypatch):
    # Create three mock packages:
    # 1. butterfly_mockext (single underscore -> MUST be discovered + _extend_butterfly loaded)
    # 2. butterfly_schema (explicitly skipped -> MUST NOT be discovered)
    # 3. butterfly_grasshopper_mock (2 underscores -> MUST NOT be discovered)
    ext_dir = tmp_path / 'butterfly_mockext'
    ext_dir.mkdir()
    (ext_dir / '__init__.py').write_text('LOADED = True\n', encoding='utf-8')
    (ext_dir / '_extend_butterfly.py').write_text(
        'EXTENDED = True\n'
        'from butterfly.properties import ModelProperties, add_extension_property\n'
        'class MockModelExt:\n'
        '    def __init__(self, host):\n'
        '        self.host = host\n'
        '        self.tag = "mock_ok"\n'
        '    def to_dict(self):\n'
        '        return {"mockext": {"type": "MockModelExt", "tag": self.tag}}\n'
        '    def duplicate(self, new_host=None):\n'
        '        c = MockModelExt(new_host)\n'
        '        c.tag = self.tag\n'
        '        return c\n'
        'add_extension_property(ModelProperties, "mockext", MockModelExt)\n',
        encoding='utf-8',
    )

    schema_dir = tmp_path / 'butterfly_schema'
    schema_dir.mkdir()
    (schema_dir / '__init__.py').write_text('SHOULD_NOT_LOAD = True\n', encoding='utf-8')

    gh_dir = tmp_path / 'butterfly_grasshopper_mock'
    gh_dir.mkdir()
    (gh_dir / '__init__.py').write_text('SHOULD_NOT_LOAD = True\n', encoding='utf-8')

    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        found = discover_extensions(search_paths=[str(tmp_path)])
        assert 'butterfly_mockext' in found
        assert 'butterfly_schema' not in found
        assert 'butterfly_grasshopper_mock' not in found
        assert 'butterfly_mockext._extend_butterfly' in sys.modules

        host = _Base('TestModel')
        props = ModelProperties(host)
        assert props.mockext.tag == 'mock_ok'
        d = props.to_dict()
        assert d['mockext']['tag'] == 'mock_ok'
    finally:
        # Clean up dynamic extension attribute and sys.modules entries
        for mod_name in ('butterfly_mockext._extend_butterfly', 'butterfly_mockext'):
            sys.modules.pop(mod_name, None)
        if hasattr(ModelProperties, 'mockext'):
            delattr(ModelProperties, 'mockext')
        if hasattr(ModelProperties, '_mockext'):
            delattr(ModelProperties, '_mockext')


def test_extensionutil_model_extension_dicts():
    data = {
        'type': 'Model',
        'surfaces': [
            {'identifier': 'S1', 'properties': {'umcf': {'albedo': 0.3}}},
            {'identifier': 'S2', 'properties': {}},
        ],
        'zones': [
            {'identifier': 'Z1', 'properties': {'umcf': {'lad': 1.5}}},
        ],
    }
    s_exts, z_exts = model_extension_dicts(data, 'umcf', [], [])
    assert s_exts == [{'albedo': 0.3}, None]
    assert z_exts == [{'lad': 1.5}]


def test_raw_extension_property_preservation():
    host = _Base('S1')
    sp = BoundarySurfaceProperties(host)
    sp._load_extension_attr_from_dict({
        'type': 'BoundarySurfaceProperties',
        'unloaded_ext': {'type': 'UnloadedSurfaceProperties', 'albedo': 0.25},
    })
    out = sp.to_dict()
    assert out['unloaded_ext']['albedo'] == 0.25

    zp = ZoneProperties(host)
    zp._load_extension_attr_from_dict({
        'type': 'ZoneProperties',
        'unloaded_ext': {'type': 'UnloadedZoneProperties', 'lad': 2.0},
    })
    assert zp.to_dict()['unloaded_ext']['lad'] == 2.0


def test_pep660_metadata_fallback_discovery(tmp_path, monkeypatch):
    """Verify importlib.metadata fallback discovers PEP 660 editable extensions
    invisible to pkgutil.iter_modules(), while still skipping butterfly_schema
    and multi-underscore packages.
    """
    import importlib.metadata

    ext_dir = tmp_path / 'butterfly_pep660ext'
    ext_dir.mkdir()
    (ext_dir / '__init__.py').write_text('PEP660_LOADED = True\n', encoding='utf-8')
    (ext_dir / '_extend_butterfly.py').write_text('HOOK_RAN = True\n', encoding='utf-8')

    class _FakeDist(object):
        def __init__(self, dist_name, top_level_text=None):
            self.metadata = {'Name': dist_name}
            self._top_level = top_level_text

        def read_text(self, filename):
            if filename == 'top_level.txt':
                return self._top_level
            return None

    fake_dists = [
        _FakeDist('butterfly-pep660ext', None),  # PEP 660 without top_level.txt
        _FakeDist('butterfly-schema', 'butterfly_schema\n'),  # must be skipped
        _FakeDist('butterfly-grasshopper-core', 'butterfly_grasshopper_core\n'),  # multi-underscore
        _FakeDist('butterfly-grasshopper', 'butterfly_grasshopper\n'),  # must be skipped
    ]

    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(importlib.metadata, 'distributions', lambda: fake_dists)
    try:
        # Pass empty search_paths so pkgutil finds nothing, forcing metadata fallback
        found = discover_extensions(search_paths=[], use_metadata_fallback=True)
        assert 'butterfly_pep660ext' in found
        assert found['butterfly_pep660ext'].PEP660_LOADED is True
        assert 'butterfly_pep660ext._extend_butterfly' in sys.modules
        assert 'butterfly_schema' not in found
        assert 'butterfly_grasshopper_core' not in found
        assert 'butterfly_grasshopper' not in found
    finally:
        for mod_name in ('butterfly_pep660ext._extend_butterfly', 'butterfly_pep660ext'):
            sys.modules.pop(mod_name, None)

