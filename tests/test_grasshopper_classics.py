"""Static verification of all 31 Grasshopper example deliverables without Rhino or WSL."""
from collections import Counter
from pathlib import Path
import re
import zlib

import pytest

from butterfly_grasshopper.manifest import build_catalog

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples' / 'grasshopper'
GH = ROOT / 'packages' / 'butterfly-grasshopper' / 'butterfly_grasshopper'

ALL_GH_FILES = sorted(EXAMPLES.rglob('*.gh'))


def archive(path):
    return zlib.decompress(path.read_bytes(), -15).replace(b'\r\n', b'\n')


def test_example_inventory_count():
    assert len(ALL_GH_FILES) == 31


@pytest.mark.parametrize('path', ALL_GH_FILES, ids=lambda p: str(p.relative_to(EXAMPLES)))
def test_example_is_clean_native_and_free_of_saved_results(path):
    data = archive(path)
    assert b'IconOverride' not in data, path.name
    # 1. No machine-specific absolute paths
    assert not re.search(rb'[A-Za-z]:\\Users\\|/mnt/[a-z]/|/home/[^/]+/OpenFOAM/', data)
    # 2. No embedded pre-computed saved sample blobs or legacy JSON dictionary dumps
    for forbidden in (
        b'Saved sample',
        b'Saved A',
        b'Saved B',
        b'Block topology',
        b'Hourly tables',
        b'Quad layout',
        b'Select frame',
        b'Smooth neighbours',
    ):
        assert forbidden not in data, f'{path.name} still contains legacy artifact {forbidden!r}'
    # 3. Uses Ladybug Tools visualization and GH_Scribble notes
    assert b'LB Preview VisualizationSet' in data
    assert b'Scribble' in data


def test_all_embedded_butterfly_components_match_their_sources():
    components = build_catalog()['components']
    sources = {
        c['Name']: (GH / c['source_path']).read_bytes().replace(b'\r\n', b'\n').strip()
        for c in components
    }
    seen = set()
    for path in ALL_GH_FILES:
        data = archive(path)
        names = Counter(
            n.decode()
            for n in re.findall(rb"ghenv\.Component\.Name = '(BF [^'\r\n]+)'", data)
        )
        assert names, f'{path.name} contains no Butterfly components'
        for name, count in names.items():
            assert data.count(sources[name]) == count, (path.name, name)
        seen.update(names)
        if path.name.startswith(('02_indoor_', 'UMCF_04_')):
            assert 'BF Run OpenFOAM' not in names
            assert any(name.endswith('Recipe') for name in names)
        if path.name.startswith(('01_outdoor_', '04_wind_')):
            assert names['BF Run OpenFOAM'] == names['BF Outdoor Wind Recipe'] == 1
    assert {
        'BF HAM Material',
        'BF HAM Region',
        'BF HAM Set',
        'BF UMCF Weather',
        'BF UMCF Properties',
        'BF UMCF Surface Props',
        'BF UMCF Vegetation',
        'BF Run UMCF',
    } <= seen


def test_port_guide_includes_every_component_and_its_public_ports():
    guide = (ROOT / 'docs' / 'grasshopper-ports.md').read_text(encoding='utf8')
    components = build_catalog()['components']
    for c in components:
        row, = [line for line in guide.splitlines() if '](' in line and c['source_path'] in line]
        assert c['Outputs'][0]['name'] == 'report'
        for port in c['Inputs'] + c['Outputs'][1:]:
            assert f"`{port['name']}`" in row, (c['Name'], port['name'])
