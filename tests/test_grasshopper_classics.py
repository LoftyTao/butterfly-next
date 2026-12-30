"""Static verification of all 38 Grasshopper example deliverables without Rhino or WSL."""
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

EXPECTED_CARBONFLY_EXAMPLES = (
    '01a_simple_mech_vent_transient.gh',
    '01b_simple_mech_vent_steadystate.gh',
    '02a_simple_mech_vent_human_lod0_transient.gh',
    '02b_simple_mech_vent_human_lod0_steadystate.gh',
    '03a_simple_nat_vent_human_lod0_transient.gh',
    '03b_simple_nat_vent_human_lod0_steadystate.gh',
    '03c_simple_nat_vent_human_lod0_boundingbox.gh',
    '04_thermal_comfort_Gagge_two_node_model.gh',
    '05_dynamic_respiration.gh',
    '06_split_ac_recirc_transient.gh',
    '07_postprocessing_points.gh',
    '08_postprocessing_heatmap.gh',
    '09_fan_recirc_transient.gh',
)


def archive(path):
    return zlib.decompress(path.read_bytes(), -15).replace(b'\r\n', b'\n')


def test_example_inventory_count():
    assert len(ALL_GH_FILES) == 38
    cf_files = tuple(sorted(p.name for p in (EXAMPLES / 'carbonfly').glob('*.gh')))
    assert cf_files == EXPECTED_CARBONFLY_EXAMPLES


@pytest.mark.parametrize('path', ALL_GH_FILES, ids=lambda p: str(p.relative_to(EXAMPLES)))
def test_example_is_clean_native_and_free_of_saved_results(path):
    data = archive(path)
    # Ladybug / Honeybee .ghuser components store their custom 24x24 icons in
    # Grasshopper's IconOverride field; preserve them instead of stripping.
    assert b'IconOverride' in data, f'{path.name} stripped Ladybug/Honeybee icons'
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
        if path.name.startswith('02_indoor_'):
            assert 'BF Run OpenFOAM' not in names
            assert names['BF Run Carbonfly'] == 1
            assert names['BF Carbonfly Properties'] == 1
            assert names['BF Apply HB Energy SQL'] == 1
            assert b'HB Model to OSM' in data
        if path.name.startswith('03_outdoor_'):
            assert names['BF Run UMCF'] == 1
            assert names['BF Apply HB Radiance'] == 1
            assert b'HB Annual Irradiance' in data
        if path.name.startswith('UMCF_04_'):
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
