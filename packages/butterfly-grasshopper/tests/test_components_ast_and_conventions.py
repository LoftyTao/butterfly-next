# coding: utf-8
"""Static AST, IronPython 2.7 compatibility, LBT convention, and import tests for the Butterfly tab."""
import ast
import importlib
import os
import re

import pytest

import butterfly_grasshopper
from butterfly_grasshopper import BUTTERFLY_FOLDER_MAP, TAB_PACKAGES
from butterfly_grasshopper.manifest import (
    VALID_CATEGORIES,
    build_catalog,
    discover_component_files,
    parse_component_file,
)

EXPECTED_COMPONENTS_BY_TAB_SUBCAT = {
    'Butterfly': {
        '0 :: Create': {
            'BF_Edge_Boundary.py',
            'BF_Velocity_Profile.py',
            'BF_Face.py',
            'BF_Room.py',
            'BF_Model.py',
            'BF_Wall.py',
            'BF_Inlet.py',
            'BF_Outlet.py',
            'BF_Boundary_Condition.py',
            'BF_ABL_Inlet.py',
            'BF_HVAC_Inlet.py',
            'BF_From_HB_Model.py',
            'BF_Carbonfly_Manikin.py',
        },
        '1 :: Visualize': {
            'BF_Visualize_by_BC.py',
            'BF_Visualize_by_Type.py',
            'BF_Label_Faces.py',
        },
        '2 :: Organize': {
            'BF_Deconstruct_Model.py',
            'BF_Faces_by_BC.py',
            'BF_Faces_by_Type.py',
            'BF_Filter_Faces.py',
            'BF_Set_Boundary_Condition.py',
        },
        '3 :: Serialize': {
            'BF_Validate_Model.py',
            'BF_Dump_BFJSON.py',
            'BF_Load_BFJSON.py',
            'BF_Check_WSL_Env.py',
        },
        '4 :: Domain & Mesh': {
            'BF_Extruded_Mesh.py',
            'BF_Edge_Grading.py',
            'BF_Wind_Tunnel.py',
            'BF_Auto_Mesh.py',
            'BF_Mesh_Grading.py',
            'BF_BlockMesh_Settings.py',
            'BF_SnappyHexMesh_Settings.py',
            'BF_Refinement_Region.py',
        },
        '5 :: Recipes': {
            'BF_Case_Recipe.py',
            'BF_Incompressible_Recipe.py',
            'BF_Force_Coefficients.py',
            'BF_Outdoor_Wind_Recipe.py',
            'BF_Indoor_Airflow_Recipe.py',
            'BF_Turbulence_Model.py',
            'BF_Wind_Rose.py',
            'BF_Carbonfly_Properties.py',
            'BF_Solid_Region.py',
            'BF_MultiRegion_Recipe.py',
        },
        '6 :: UMCF Microclimate': {
            'BF_UMCF_Properties.py',
            'BF_UMCF_Surface_Props.py',
            'BF_UMCF_Vegetation.py',
            'BF_UMCF_Weather.py',
            'BF_HAM_Material.py',
            'BF_HAM_Region.py',
            'BF_HAM_Set.py',
        },
        '7 :: Simulate': {
            'BF_Case_Value.py',
            'BF_Case_Steps.py',
            'BF_Run_Mesh.py',
            'BF_Check_Mesh.py',
            'BF_Run_OpenFOAM.py',
            'BF_Run_UMCF.py',
            'BF_Run_Carbonfly.py',
            'BF_Run_PostProcess.py',
        },
        '8 :: Post-Process': {
            'BF_Read_Forces.py',
            'BF_Probe_Series.py',
            'BF_Post_Probe_Grid.py',
            'BF_Cutting_Plane.py',
            'BF_Load_Probe_Result.py',
            'BF_Load_Mesh.py',
        },
        '9 :: Coupling & Comfort': {
            'BF_Apply_HB_Energy_SQL.py',
            'BF_Apply_HB_Radiance.py',
            'BF_Indoor_Comfort.py',
            'BF_Lawson_Wind_Comfort.py',
            'BF_Spatial_UTCI.py',
            'BF_Carbonfly_IAQ_Comfort.py',
        },
    },
}

EXPECTED_COMPONENTS_BY_TAB = {
    tab: set().union(*subcats.values())
    for tab, subcats in EXPECTED_COMPONENTS_BY_TAB_SUBCAT.items()
}

RETIRED_TAB_FOLDERS = ('bf_mesh', 'bf_indoor', 'bf_outdoor', 'bf_umcf', 'bf_post')

ALL_COMPONENT_FILES = discover_component_files()


def _ladybug_rhino_defined_names(submodule):
    """Parse ladybug_rhino/<submodule>.py via AST (no Rhino runtime needed)."""
    import ladybug_rhino
    lbr_dir = os.path.dirname(ladybug_rhino.__file__)
    target = os.path.join(lbr_dir, submodule + '.py')
    assert os.path.isfile(target), 'ladybug_rhino submodule missing: {}'.format(target)
    with open(target, 'r', encoding='utf-8') as fp:
        tree = ast.parse(fp.read(), filename=target)
    names = set()

    def _collect(stmts):
        for node in stmts:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        names.add(t.id)
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    names.add(alias.asname or alias.name)
            elif isinstance(node, ast.Try):
                _collect(node.body)
                for h in node.handlers:
                    _collect(h.body)
                _collect(node.orelse)
                _collect(node.finalbody)
            elif isinstance(node, ast.If):
                _collect(node.body)
                _collect(node.orelse)

    _collect(tree.body)
    return names


def _references_bare_str_type(node):
    """Return True if AST type-check node is bare ``str`` or a tuple containing ``str``."""
    if isinstance(node, ast.Name) and node.id == 'str':
        return True
    if isinstance(node, ast.Tuple):
        return any(isinstance(elt, ast.Name) and elt.id == 'str' for elt in node.elts)
    return False


def assert_ironpython27_dual_compatible(
    file_path,
    source,
    allow_py3_guarded_open=False,
    forbid_bare_isinstance_str=True,
    forbid_bare_open=False,
):
    """Strictly verify a Python source file is IronPython 2.7 + CPython 3 dual-compatible."""
    lines = source.splitlines()
    has_coding_cookie = any(
        re.search(r'coding[:=]\s*([-\w.]+)', ln) for ln in lines[:2]
    )
    if not has_coding_cookie:
        for lineno, ln in enumerate(lines, 1):
            non_ascii = [ch for ch in ln if ord(ch) > 127]
            assert not non_ascii, (
                '{}:{} has non-ASCII character(s) {!r} without a PEP 263 coding cookie '
                '(breaks IronPython 2.7)'.format(file_path, lineno, non_ascii)
            )

    tree = ast.parse(source, filename=file_path)
    for node in ast.walk(tree):
        assert not isinstance(node, ast.JoinedStr), (
            '{} uses f-string which breaks IronPython 2.7'.format(file_path)
        )
        assert not isinstance(node, ast.NamedExpr), (
            '{} uses walrus operator which breaks IronPython 2.7'.format(file_path)
        )
        assert not isinstance(node, ast.AnnAssign), (
            '{} uses variable type annotation which breaks IronPython 2.7'.format(file_path)
        )
        assert not isinstance(node, (ast.AsyncFunctionDef, ast.AsyncFor, ast.AsyncWith, ast.Await)), (
            '{} uses async/await which breaks IronPython 2.7'.format(file_path)
        )
        assert not isinstance(node, ast.YieldFrom), (
            '{} uses yield from which breaks IronPython 2.7'.format(file_path)
        )
        assert not isinstance(node, ast.Nonlocal), (
            '{} uses nonlocal which breaks IronPython 2.7'.format(file_path)
        )
        assert not isinstance(node, ast.Starred), (
            '{} uses starred unpacking which breaks IronPython 2.7'.format(file_path)
        )
        if isinstance(node, ast.Raise):
            assert node.cause is None, (
                '{} uses "raise ... from ..." which breaks IronPython 2.7'.format(file_path)
            )
        if isinstance(node, ast.FunctionDef):
            assert node.returns is None, (
                '{} function {} has return type annotation (breaks IronPython 2.7)'.format(
                    file_path, node.name
                )
            )
            assert not node.args.kwonlyargs, (
                '{} function {} uses keyword-only args (breaks IronPython 2.7)'.format(
                    file_path, node.name
                )
            )
            all_args = list(node.args.args) + list(getattr(node.args, 'posonlyargs', []))
            if node.args.vararg:
                all_args.append(node.args.vararg)
            if node.args.kwarg:
                all_args.append(node.args.kwarg)
            for arg in all_args:
                assert arg.annotation is None, (
                    '{} arg {} has type annotation (breaks IronPython 2.7)'.format(
                        file_path, arg.arg
                    )
                )
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == 'super':
                assert len(node.args) >= 2, (
                    '{} uses zero-arg super() which breaks IronPython 2.7'.format(file_path)
                )
            if (
                forbid_bare_isinstance_str
                and isinstance(node.func, ast.Name)
                and node.func.id == 'isinstance'
                and len(node.args) >= 2
            ):
                assert not _references_bare_str_type(node.args[1]), (
                    '{}:{} uses bare isinstance(..., str) which fails on IronPython 2.7 '
                    'unicode strings; use butterfly.typing.is_text() instead'.format(
                        file_path, getattr(node, 'lineno', '?')
                    )
                )
            if isinstance(node.func, ast.Name) and node.func.id == 'open':
                if forbid_bare_open:
                    raise AssertionError(
                        '{}:{} calls bare open(); use butterfly_grasshopper.bridge '
                        'read_json_utf8 / write_json_utf8 / read_text_utf8 instead'.format(
                            file_path, getattr(node, 'lineno', '?')
                        )
                    )
                if not allow_py3_guarded_open:
                    bad_kw = [
                        kw.arg for kw in node.keywords
                        if kw.arg in ('encoding', 'errors', 'newline')
                    ]
                    assert not bad_kw, (
                        '{} calls open(..., {}=...) which breaks IronPython 2.7'.format(
                            file_path, bad_kw[0]
                        )
                    )
            if (
                isinstance(node.func, ast.Attribute)
                and node.func.attr == 'makedirs'
            ):
                bad_kw = [kw.arg for kw in node.keywords if kw.arg == 'exist_ok']
                assert not bad_kw, (
                    '{} calls makedirs(..., exist_ok=...) which breaks IronPython 2.7'.format(
                        file_path
                    )
                )


def test_single_butterfly_tab_and_subcategories():
    assert TAB_PACKAGES == (('Butterfly', 'butterfly'),)
    assert BUTTERFLY_FOLDER_MAP == {
        'Butterfly': 'butterfly_grasshopper_core',
    }

    pkg_dir = os.path.dirname(os.path.abspath(butterfly_grasshopper.__file__))
    for retired in RETIRED_TAB_FOLDERS:
        assert not os.path.exists(os.path.join(pkg_dir, retired)), (
            'Retired sub-tab folder must be removed: {}'.format(retired)
        )
    # BF_Surface.py was retired in favor of BF_Face.py
    assert not os.path.exists(os.path.join(pkg_dir, 'butterfly', 'src', 'BF_Surface.py'))

    found_by_tab = {tab: set() for tab, _ in TAB_PACKAGES}
    found_by_tab_subcat = {tab: {} for tab, _ in TAB_PACKAGES}
    for tab, _, path in ALL_COMPONENT_FILES:
        fname = os.path.basename(path)
        found_by_tab[tab].add(fname)
        meta = parse_component_file(path)
        found_by_tab_subcat[tab].setdefault(meta['SubCategory'], set()).add(fname)

    for tab, expected in EXPECTED_COMPONENTS_BY_TAB.items():
        assert found_by_tab[tab] == expected, (
            'Mismatch for tab {}: expected {}, got {}'.format(tab, expected, found_by_tab[tab])
        )
    assert found_by_tab_subcat == EXPECTED_COMPONENTS_BY_TAB_SUBCAT
    assert len(ALL_COMPONENT_FILES) == 70
    assert len(found_by_tab['Butterfly']) == 70


@pytest.mark.parametrize(
    'tab_name,folder_name,file_path',
    ALL_COMPONENT_FILES,
    ids=[os.path.basename(p) for _, _, p in ALL_COMPONENT_FILES],
)
def test_component_lbt_conventions_and_ast(tab_name, folder_name, file_path):
    with open(file_path, 'r', encoding='utf-8') as fp:
        source = fp.read()

    # 1. Clean AST compilation + strict IronPython 2.7 / CPython 3 dual syntax compatibility
    #    + ZERO bare isinstance(..., str) + ZERO bare open() in GH components
    assert_ironpython27_dual_compatible(
        file_path,
        source,
        forbid_bare_isinstance_str=True,
        forbid_bare_open=True,
    )

    # 2. Metadata & LBT docstring checks
    meta = parse_component_file(file_path)
    assert meta['Name'] and meta['Name'].startswith('BF '), (
        '{} Name must start with "BF "'.format(file_path)
    )
    assert meta['NickName'] and ' ' not in meta['NickName'], (
        '{} NickName must be a single token without spaces'.format(file_path)
    )
    assert meta['Message'] == butterfly_grasshopper.__version__
    assert meta['Category'] == tab_name
    assert meta['Category'] in VALID_CATEGORIES
    assert re.match(r'^\d+ :: .+', meta['SubCategory'] or ''), (
        '{} SubCategory {!r} must follow "<n> :: <Panel>"'.format(file_path, meta['SubCategory'])
    )
    assert 0 <= meta['Exposure'] <= 7
    assert meta['Summary'], '{} missing docstring summary'.format(file_path)
    assert len(meta['Inputs']) >= 1, '{} missing docstring Args:'.format(file_path)
    assert len(meta['Outputs']) >= 1, '{} missing docstring Returns:'.format(file_path)
    assert meta['Outputs'][0]['name'] == 'report', (
        '{} first output should be "report" per LBT convention'.format(file_path)
    )

    # 3. Verify all required-input components call all_required_inputs, and no-required call turn_off_old_tag
    has_required = any(inp['required'] for inp in meta['Inputs'])
    if has_required:
        assert 'all_required_inputs(ghenv.Component)' in source, (
            '{} has required inputs but does not call all_required_inputs(ghenv.Component)'.format(file_path)
        )
    else:
        assert 'turn_off_old_tag(ghenv.Component)' in source, (
            '{} has no required inputs and must call turn_off_old_tag(ghenv.Component)'.format(file_path)
        )

    # 4. Verify all butterfly*, ladybug*, and ladybug_rhino* imports reference real APIs
    for imp in meta['Imports']:
        mod_name = imp['module']
        top_pkg = mod_name.split('.')[0]
        if top_pkg in ('butterfly', 'butterfly_grasshopper', 'ladybug', 'ladybug_geometry', 'ladybug_display'):
            mod = importlib.import_module(mod_name)
            for sym in imp['names']:
                assert hasattr(mod, sym), (
                    '{} imports missing symbol {}.{}'.format(file_path, mod_name, sym)
                )
        elif top_pkg == 'ladybug_rhino':
            sub = mod_name.split('.')[1]
            defined = _ladybug_rhino_defined_names(sub)
            for sym in imp['names']:
                assert sym in defined, (
                    '{} imports unknown ladybug_rhino symbol {}.{}'.format(file_path, mod_name, sym)
                )


def test_unique_component_names_and_nicknames():
    catalog = build_catalog()
    names = [c['Name'] for c in catalog['components']]
    nicks = [c['NickName'] for c in catalog['components']]
    assert len(names) == 70
    assert len(names) == len(set(names)), 'Duplicate component Name found'
    assert len(nicks) == len(set(nicks)), 'Duplicate component NickName found'


def test_runtime_support_modules_ironpython27_compatible():
    pkg_dir = os.path.dirname(os.path.abspath(butterfly_grasshopper.__file__))
    for mod_file, allow_guarded_open in (
        ('__init__.py', False),
        ('hamutil.py', False),
        ('bridge.py', True),
        ('boundaryutil.py', False),
        ('meshutil.py', False),
        ('openfoamrun.py', False),
        ('diagnostics.py', False),
        ('manifest.py', False),
        ('ghuser_builder.py', False),
        ('install.py', False),
        ('install_files.py', False),
        ('rhinoutil.py', False),
        ('visutil.py', False),
        ('resultutil.py', False),
        ('solution.py', False),
        ('windutil.py', False),
        ('windstudy.py', False),
        ('umcfutil.py', False),
        ('carbonflyutil.py', False),
    ):
        fpath = os.path.join(pkg_dir, mod_file)
        with open(fpath, 'r', encoding='utf-8') as fp:
            assert_ironpython27_dual_compatible(
                fpath,
                fp.read(),
                allow_py3_guarded_open=allow_guarded_open,
                forbid_bare_isinstance_str=True,
            )


def test_top_level_gh_modules_require_future_absolute_import():
    """Every top-level butterfly_grasshopper/*.py must import future absolute_import.

    Prevents the IronPython 2.7 implicit relative import trap where sibling folder
    ``butterfly_grasshopper/butterfly/`` shadows the top-level ``butterfly`` SDK!
    """
    pkg_dir = os.path.dirname(os.path.abspath(butterfly_grasshopper.__file__))
    top_py_files = sorted(
        fname for fname in os.listdir(pkg_dir) if fname.endswith('.py')
    )
    assert top_py_files, 'No top-level .py modules found in {}'.format(pkg_dir)

    missing = []
    for fname in top_py_files:
        fpath = os.path.join(pkg_dir, fname)
        with open(fpath, 'r', encoding='utf-8') as fp:
            tree = ast.parse(fp.read(), filename=fpath)
        has_abs_import = any(
            isinstance(node, ast.ImportFrom)
            and node.module == '__future__'
            and any(alias.name == 'absolute_import' for alias in node.names)
            for node in tree.body
        )
        if not has_abs_import:
            missing.append(fname)

    assert not missing, (
        'Top-level butterfly_grasshopper modules missing '
        '"from __future__ import absolute_import" (IronPython 2.7 shadowing trap '
        'with butterfly_grasshopper/butterfly/): {}'.format(', '.join(missing))
    )
