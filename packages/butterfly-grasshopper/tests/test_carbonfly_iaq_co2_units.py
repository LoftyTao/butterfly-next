# coding: utf-8
"""Targeted tests for BF_Carbonfly_IAQ_Comfort CO2 unit handling (CPython vs IronPython CLI parity)."""
import io
import json
import os
import sys
import types
from contextlib import redirect_stdout

from click.testing import CliRunner
import pytest
from ladybug_geometry.geometry3d.pointvector import Point3D

from butterfly.result import ProbeResult
from butterfly_carbonfly.cli import carbonfly as carbonfly_cli
from butterfly_carbonfly.physiology import co2_ppm_to_mass_fraction
import butterfly_grasshopper.bridge as bridge_mod
from butterfly_grasshopper.manifest import parse_component_file


_COMPONENT_REL = os.path.join('bf_foam', 'src', 'BF_Carbonfly_IAQ_Comfort.py')


def _component_abs_path():
    pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(pkg_root, 'butterfly_grasshopper', _COMPONENT_REL)


def _exec_gh(inputs, monkeypatch, required_ok=True):
    full_path = _component_abs_path()
    warnings_recorded = []

    lbr_pkg = types.ModuleType('ladybug_rhino')
    lbr_gh = types.ModuleType('ladybug_rhino.grasshopper')
    lbr_gh.all_required_inputs = lambda comp: required_ok
    lbr_gh.turn_off_old_tag = lambda comp: None
    lbr_gh.give_warning = lambda comp, msg: warnings_recorded.append(msg)

    monkeypatch.setitem(sys.modules, 'ladybug_rhino', lbr_pkg)
    monkeypatch.setitem(sys.modules, 'ladybug_rhino.grasshopper', lbr_gh)

    class _DummyComp(object):
        pass

    class _DummyEnv(object):
        Component = _DummyComp()

    ns = {'ghenv': _DummyEnv()}
    ns.update(inputs)
    buf = io.StringIO()
    with open(full_path, 'r', encoding='utf-8') as fp:
        code = compile(fp.read(), full_path, 'exec')
    with redirect_stdout(buf):
        exec(code, ns)
    ns['_report'] = buf.getvalue()
    ns['_warnings'] = warnings_recorded
    return ns


def _install_real_cli_bridge(monkeypatch):
    """Route run_butterfly_cli directly to the real Click carbonfly CLI (no subprocess/WSL)."""
    runner = CliRunner()
    recorded_args = []

    def _run_cli(cli_args, parse_json=False, check=True, **kwargs):
        recorded_args.append(list(cli_args))
        assert cli_args[0] == 'carbonfly'
        res = runner.invoke(carbonfly_cli, cli_args[1:])
        if check and res.exit_code != 0:
            raise RuntimeError(res.output)
        data = json.loads(res.output) if parse_json else None
        return {
            'returncode': res.exit_code,
            'stdout': res.output,
            'stderr': '',
            'data': data,
        }

    monkeypatch.setattr(bridge_mod, 'run_butterfly_cli', _run_cli)
    return recorded_args


def _base_inputs(probe_result, **overrides):
    data = {
        '_probe_result': probe_result,
        '_iaq_std_': 'EN',
        '_outdoor_co2_': 400.0,
        '_mass_frac_': True,
        '_mrt_c_': None,
        '_rh_': 50.0,
        '_met_': 1.2,
        '_clo_': 0.5,
        '_position_': 'sitting',
        '_quilt_cm_': None,
        'co2_unit_': None,
    }
    data.update(overrides)
    return data


def test_component_appends_optional_co2_unit_at_end_and_keeps_mass_frac():
    meta = parse_component_file(_component_abs_path())
    input_names = [inp['name'] for inp in meta['Inputs']]
    assert input_names[-2:] == ['co2_unit_', 'legend_par_']
    assert not any(item['required'] for item in meta['Inputs'][-2:])
    assert '_mass_frac_' in input_names
    assert input_names.index('_mass_frac_') == 3


@pytest.mark.parametrize(
    'co2_values,overrides,expected_ppm,expected_codes,expect_warning',
    [
        # 1. Default mass_fraction (co2_unit_=None, _mass_frac_=True)
        (
            [co2_ppm_to_mass_fraction(500.0), co2_ppm_to_mass_fraction(1500.0), float('nan')],
            {},
            [500.0, 1500.0, None],
            [1, 3, None],
            False,
        ),
        # 2. Legacy _mass_frac_=False without co2_unit_ preserves ppm semantics
        (
            [400.0, 1000.0, None],
            {'_mass_frac_': False},
            [400.0, 1000.0, None],
            [1, 2, None],
            False,
        ),
        # 3. Explicit volume_fraction distinguishes 0.0004 -> 400 ppm
        (
            [0.0004, 0.0012, None],
            {'_mass_frac_': True, 'co2_unit_': 'volume_fraction'},
            [400.0, 1200.0, None],
            [1, 2, None],
            False,
        ),
        # 4. Explicit ppm keeps 0.0004 as 0.0004 ppm and 400.0 as 400 ppm
        (
            [0.0004, 400.0, None],
            {'_mass_frac_': True, 'co2_unit_': 'ppm'},
            [0.0004, 400.0, None],
            [1, 1, None],
            False,
        ),
        # 5. Explicit mass_fraction overrides legacy _mass_frac_=False
        (
            [co2_ppm_to_mass_fraction(600.0), co2_ppm_to_mass_fraction(1800.0), None],
            {'_mass_frac_': False, 'co2_unit_': 'mass_fraction'},
            [600.0, 1800.0, None],
            [1, 4, None],
            False,
        ),
        # 6. Volume fraction with out-of-range (400 ppm) and inf -> warn, no clamp, keep indices
        (
            [0.0004, 400.0, float('inf')],
            {'co2_unit_': 'volume_fraction'},
            [400.0, None, None],
            [1, None, None],
            True,
        ),
        # 7. Mass fraction with out-of-range (400 ppm, -0.01) and -inf -> warn, no clamp, keep valid point
        (
            [co2_ppm_to_mass_fraction(700.0), 400.0, float('-inf')],
            {'_mass_frac_': True, 'co2_unit_': None},
            [700.0, None, None],
            [1, None, None],
            True,
        ),
    ],
)
def test_cpython_and_ironpython_cli_bridge_parity(
    monkeypatch,
    co2_values,
    overrides,
    expected_ppm,
    expected_codes,
    expect_warning,
):
    pts = [Point3D(i, 0.0, 1.1) for i in range(len(co2_values))]
    pr = ProbeResult(
        identifier='parity_grid',
        points=pts,
        fields={
            'CO2': co2_values,
            'T': [296.15] * len(co2_values),
            'U': [[0.1, 0.0, 0.0]] * len(co2_values),
        },
    )

    ns_direct = _exec_gh(_base_inputs(pr, **overrides), monkeypatch)

    recorded = _install_real_cli_bridge(monkeypatch)
    bridge_inputs = _base_inputs(pr, **overrides)
    bridge_inputs['_force_cli_bridge'] = True
    ns_bridge = _exec_gh(bridge_inputs, monkeypatch)

    assert len(recorded) == 1
    assert '--co2-unit' in recorded[0]

    assert len(ns_direct['co2_ppm']) == len(expected_ppm)
    assert len(ns_bridge['co2_ppm']) == len(expected_ppm)
    for got_d, got_b, exp in zip(ns_direct['co2_ppm'], ns_bridge['co2_ppm'], expected_ppm):
        if exp is None:
            assert got_d is None
            assert got_b is None
        else:
            assert got_d == pytest.approx(exp, rel=1e-4)
            assert got_b == pytest.approx(exp, rel=1e-4)

    assert ns_direct['iaq_codes'] == expected_codes
    assert ns_bridge['iaq_codes'] == expected_codes
    assert ns_direct['iaq_categories'] == ns_bridge['iaq_categories']
    assert json.loads(ns_direct['iaq_fractions']) == json.loads(ns_bridge['iaq_fractions'])
    assert ns_direct['_warnings'] == ns_bridge['_warnings']
    if expect_warning:
        assert len(ns_direct['_warnings']) >= 1
        assert 'Warning:' in ns_direct['_report']
        assert 'Warning:' in ns_bridge['_report']
    else:
        assert ns_direct['_warnings'] == []


def test_legacy_canvas_without_co2_unit_global_and_invalid_co2_unit(monkeypatch):
    pr = ProbeResult(
        identifier='legacy_canvas',
        points=[Point3D(0, 0, 1), Point3D(1, 0, 1)],
        fields={'CO2': [450.0, 1100.0]},
    )

    # Older saved GH canvas that lacks co2_unit_ in globals() at all
    legacy_inputs = _base_inputs(pr, _mass_frac_=False)
    legacy_inputs.pop('co2_unit_')
    ns_legacy = _exec_gh(legacy_inputs, monkeypatch)
    assert ns_legacy['co2_ppm'] == [450.0, 1100.0]
    assert ns_legacy['iaq_codes'] == [1, 2]
    assert ns_legacy['_warnings'] == []

    # Invalid co2_unit_ emits an explicit component error
    ns_bad = _exec_gh(_base_inputs(pr, co2_unit_='kg_per_m3'), monkeypatch)
    assert len(ns_bad['_warnings']) == 1
    assert 'Invalid co2_unit_' in ns_bad['_warnings'][0]
