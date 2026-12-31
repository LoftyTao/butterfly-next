# coding: utf-8
"""Rhino 8 ``run_python`` Grasshopper ``.ghuser`` builder & clean proxy registrar.

Builds compiled ``GH_UserObject`` (``.ghuser``) files for all 70 Butterfly-Next
components on the ``Butterfly`` tab in ``%APPDATA%\\Grasshopper\\UserObjects\\butterfly_next\\butterfly\\``.

Design guarantees:
    1. **Exact ``LIST_INPUTS`` access mapping** for all 70 components (including
       ``BF Face``, ``BF Room``, ``BF Model``, ``BF Visualize/Organize``,
       ``BF Run OpenFOAM``, and ``BF Load Mesh``) so Grasshopper list vs. item
       inputs never trigger unintended iteration or 1-element wrapping bugs.
    2. Use the host default when no custom component artwork is present.
    3. **Clean proxy registration via ``ComponentServer``**: removes stale Butterfly
       proxies (including retired categories), registers ONLY our newly saved
       ``GH_UserObjectProxy`` instances via ``ComponentServer.AddProxy()``, and
       updates the ribbon via ``ComponentServer.UpdateRibbonUI()``.
       NEVER calls ``ComponentServer.LoadExternalFiles(...)``.
    4. **Dual IronPython 2.7 / CPython 3 compatibility**: pure-Python metadata and
       ``build_user_object_plan()`` can be imported and tested outside Rhino without
       requiring .NET / Grasshopper assemblies.

Usage inside Rhino 8 (``run_python`` / ScriptEditor / GhPython):
    >>> from butterfly_grasshopper.ghuser_builder import build_all_user_objects
    >>> summary = build_all_user_objects()
"""
from __future__ import absolute_import, print_function

import io
import json
import os
import re
import tempfile

from butterfly_grasshopper import TAB_PACKAGES
from butterfly_grasshopper.install_files import FileChanges, digest, read_file
from butterfly_grasshopper.manifest import discover_component_files, parse_component_file

# Classic GhPython ZuiPythonComponent GUID (shared with Ladybug Tools .ghuser objects
# so live HB Model / HB SensorGrid / LB VisualizationSet wires work natively in Rhino 8).
GHPYTHON_COMPONENT_GUID = '410755b1-224a-4c1e-a407-bf32fb45ea7e'
GRASSHOPPER_PLUGIN_GUID = 'b45a29b1-4343-4035-989e-044e8580d9cf'

DEFAULT_USER_OBJECTS_ROOT = os.path.join(
    os.environ.get('APPDATA', os.path.expanduser('~')),
    'Grasshopper',
    'UserObjects',
    'butterfly_next',
)

# Retired installation folders under UserObjects/butterfly_next.
LEGACY_TAB_FOLDERS = (
    'bf_foam',
    'bf_mesh',
    'bf_indoor',
    'bf_outdoor',
    'bf_umcf',
    'bf_post',
)

# Current and retired category labels. A shared label does not establish ownership.
ALL_BUTTERFLY_CATEGORIES = (
    'Butterfly',
    'BF-FOAM',
    'BF-Mesh',
    'BF-Indoor',
    'BF-Outdoor',
    'BF-UMCF',
    'BF-Post',
)

EXPOSURE_ATTR_MAP = {
    0: 'dropdown',
    1: 'primary',
    2: 'secondary',
    3: 'tertiary',
    4: 'quarternary',
    5: 'quinary',
    6: 'senary',
    7: 'septenary',
}

# Inputs not listed here use GH_ParamAccess.item.
LIST_INPUTS = {
    # --- Butterfly :: 0 :: Create ---
    'BF Edge Boundary': ('_edges',),
    'BF Velocity Profile': ('_factors', 'positions_'),
    'BF Face': ('_geo', '_name_', '_type_', '_bc_'),
    'BF Room': ('_geo',),
    'BF Model': ('rooms_', 'faces_', 'non_room_zones_', 'refinements_', 'post_process_'),
    'BF Wall': (),
    'BF Inlet': (),
    'BF Outlet': (),
    'BF Boundary Condition': (),
    'BF ABL Inlet': (),
    'BF HVAC Inlet': (),
    'BF From HB Model': (),
    'BF Carbonfly Manikin': (),
    # --- Butterfly :: 1 :: Visualize (3) ---
    'BF Visualize by BC': ('_bf_objs',),
    'BF Visualize by Type': ('_bf_objs',),
    'BF Label Faces': ('_bf_objs',),
    # --- Butterfly :: 2 :: Organize (5) ---
    'BF Deconstruct Model': (),
    'BF Faces by BC': ('_bf_objs',),
    'BF Faces by Type': ('_bf_objs',),
    'BF Filter Faces': ('_bf_objs', 'name_pattern_', 'bc_type_', 'surface_type_'),
    'BF Set Boundary Condition': ('_bf_objs', 'patch_names_'),
    # --- Butterfly :: 3 :: Serialize (4) ---
    'BF Validate Model': (),
    'BF Dump BFJSON': (),
    'BF Load BFJSON': (),
    'BF Check WSL Env': (),
    # --- Butterfly :: 4 :: Domain & Mesh ---
    'BF Extruded Mesh': ('_boundaries', 'grading_'),
    'BF Edge Grading': ('_edges',),
    'BF Wind Tunnel': ('_faces',),
    'BF Auto Mesh': ('focus_',),
    'BF Mesh Grading': ('x_', 'y_', 'z_', 'n_cells_'),
    'BF BlockMesh Settings': ('n_cells_', '_grading_'),
    'BF SnappyHexMesh Settings': (),
    'BF Refinement Region': ('_level', 'distances_'),
    # --- Butterfly :: 5 :: Recipes (10) ---
    'BF Case Recipe': ('steps_', 'settings_'),
    'BF Incompressible Recipe': (),
    'BF Force Coefficients': ('_patches',),
    'BF Outdoor Wind Recipe': (),
    'BF Indoor Airflow Recipe': (),
    'BF Turbulence Model': (),
    'BF Wind Rose': ('directions_',),
    'BF Carbonfly Properties': (),
    'BF Solid Region': (),
    'BF MultiRegion Recipe': ('_solid_regions',),
    # --- Butterfly :: 6 :: UMCF Microclimate (7) ---
    'BF HAM Material': (),
    'BF HAM Region': ('_materials',),
    'BF HAM Set': ('objs_', 'wall_mats_', 'roof_mats_', 'ground_mats_'),
    'BF UMCF Weather': ('air_temp_', 'rel_humid_', 'direct_rad_', 'diffuse_rad_'),
    'BF UMCF Properties': ('features_', 'ham_regions_'),
    'BF UMCF Surface Props': ('_patches', '_solar_flux_'),
    'BF UMCF Vegetation': ('_patches_',),
    # --- Butterfly :: 7 :: Simulate (8) ---
    'BF Case Value': (),
    'BF Case Steps': ('_commands', 'regions_'),
    'BF Run Mesh': (),
    'BF Check Mesh': (),
    'BF Run OpenFOAM': (),
    'BF Run UMCF': (),
    'BF Run Carbonfly': (),
    'BF Run PostProcess': ('samplers_',),
    # --- Butterfly :: 8 :: Post-Process (6) ---
    'BF Read Forces': (),
    'BF Probe Series': ('times_',),
    'BF Post Probe Grid': ('_geo', '_fields_'),
    'BF Cutting Plane': ('offsets_', 'seed_points_', '_fields_'),
    'BF Load Probe Result': (),
    'BF Load Mesh': ('patches_', 'exclude_patches_'),
    # --- Butterfly :: 9 :: Coupling & Comfort (6) ---
    'BF Apply HB Energy SQL': (),
    'BF Apply HB Radiance': ('_res_file', '_patches_'),
    'BF Indoor Comfort': ('_mrt_c_', '_rh_'),
    'BF Lawson Wind Comfort': ('_probe_results', '_directions'),
    'BF Spatial UTCI': ('_mrt_c_',),
    'BF Carbonfly IAQ Comfort': ('_mrt_c_', '_rh_'),
}

# Pure Rhino geometry inputs using GH_GeometryBaseHint.
# CRITICAL: ('BF Room', '_geo'), ('BF HAM Region', '_geo'), and
# ('BF HAM Set', 'objs_') are intentionally omitted so they stay on
# NoChangeHint and accept Python BF Room / BF Face / BF Model objects!
PURE_GEOM_INPUTS = (
    ('BF Face', '_geo'),
    ('BF Refinement Region', '_geo'),
    ('BF UMCF Vegetation', 'canopy_geo_'),
)

def build_user_object_plan(output_root=None, package_root=None):
    """Build a pure-Python dry-run plan of all ``.ghuser`` targets and port access modes.

    Safe to call outside Rhino/Grasshopper (e.g. from CPython 3 tests or CLI).

    Returns:
        List of dicts with keys: ``name``, ``nickname``, ``category``, ``subcategory``,
        ``tab_folder``, ``exposure``, ``source_path``, ``ghuser_path``, ``inputs``,
        ``outputs``, ``list_inputs``, ``icon_path`` (optional).
    """
    pkg_root = package_root or os.path.dirname(os.path.abspath(__file__))
    out_root = output_root or DEFAULT_USER_OBJECTS_ROOT
    plan = []
    sources = discover_component_files(pkg_root)
    for folder in ('butterfly', 'bf_foam'):
        source_dir = os.path.join(pkg_root, folder, 'src')
        if not any(os.path.dirname(path) == source_dir for _, _, path in sources):
            raise ValueError('Missing component sources: {}'.format(source_dir))

    for tab_name, folder_name, file_path in sources:
        meta = parse_component_file(file_path, root_dir=pkg_root)
        comp_name = meta['Name']
        list_inps = tuple(LIST_INPUTS.get(comp_name, ()))
        ghuser_path = os.path.join(out_root, folder_name, '{}.ghuser'.format(comp_name))
        inputs_spec = []
        for inp in meta['Inputs']:
            inputs_spec.append({
                'name': inp['name'],
                'description': inp['description'],
                'access': 'list' if inp['name'] in list_inps else 'item',
            })
        plan.append({
            'name': comp_name,
            'nickname': meta['NickName'],
            'summary': meta['Summary'],
            'message': meta['Message'],
            'category': meta['Category'] or tab_name,
            'subcategory': meta['SubCategory'],
            'tab_folder': folder_name,
            'exposure': meta['Exposure'],
            'source_path': file_path,
            'icon_path': (os.path.normpath(os.path.join(pkg_root, meta['icon_path']))
                          if meta['icon_path'] else None),
            'ghuser_path': ghuser_path,
            'inputs': inputs_spec,
            'outputs': list(meta['Outputs']),
            'list_inputs': list_inps,
        })
    return plan


def _load_rhino_gh_runtime():
    """Import Grasshopper assemblies inside Rhino 8, loading Grasshopper if needed."""
    import clr
    import System
    import System.Reflection  # noqa: F401
    try:
        import Rhino
        gh_guid = System.Guid(GRASSHOPPER_PLUGIN_GUID)
        Rhino.PlugIns.PlugIn.LoadPlugIn(gh_guid)
        gh_plugin = Rhino.RhinoApp.GetPlugInObject(gh_guid)
        if gh_plugin is not None and hasattr(gh_plugin, 'LoadEditor'):
            gh_plugin.LoadEditor()
    except Exception:
        pass
    try:
        clr.AddReference('Grasshopper')
        clr.AddReference('GH_IO')
    except Exception as exc:
        raise RuntimeError(
            'Could not load Grasshopper assemblies. Run inside Rhino 8 after '
            'launching Grasshopper: {}'.format(exc)
        )
    import Grasshopper
    import Grasshopper.Kernel as gh
    return clr, System, Grasshopper, gh


def render_component_icon(icon_path, size=24):
    """Return None to keep the native icon unless an SVG is supplied."""
    if not icon_path:
        return None
    from Rhino.UI import DrawingUtilities
    with io.open(icon_path, 'r', encoding='utf-8') as fp:
        svg = fp.read()
    icon = DrawingUtilities.BitmapFromSvg(svg, size, size, False)
    if icon is None:
        raise ValueError('Could not render component icon: {}'.format(icon_path))
    return icon


def _resolve_exposure(gh, exposure_int):
    attr_name = EXPOSURE_ATTR_MAP.get(int(exposure_int), 'primary')
    return getattr(gh.GH_Exposure, attr_name, gh.GH_Exposure.primary)


def _path_key(path):
    return os.path.normcase(os.path.abspath(path))


def _proxies_to_replace(server, plan, owned_paths):
    """Match a verified file exactly, never a category or a directory prefix."""
    owned = set(_path_key(p) for p in owned_paths)
    targets = set(_path_key(item['ghuser_path']) for item in plan)
    names = set((item['category'], item['name']) for item in plan)
    found = []
    for proxy in list(server.ObjectProxies):
        location = getattr(proxy, 'Location', None)
        key = _path_key(location) if location else None
        if key in owned:
            found.append(proxy)
            continue
        desc = getattr(proxy, 'Desc', None)
        if key in targets or (desc and (desc.Category, getattr(desc, 'Name', None)) in names):
            raise IOError('Grasshopper component already registered: {}'.format(location))
    return found


def _register_user_object_proxy(clr, System, gh, server, ghuser_path):
    """Register a single saved ``.ghuser`` file as a ``GH_UserObjectProxy``."""
    uo_loaded = gh.GH_UserObject(ghuser_path)
    gh_asm = clr.GetClrType(gh.GH_UserObject).Assembly
    proxy_type = gh_asm.GetType('Grasshopper.Kernel.GH_UserObjectProxy')
    if proxy_type is None:
        raise RuntimeError('Could not locate Grasshopper.Kernel.GH_UserObjectProxy type.')
    flags = System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic
    args = System.Array[System.Object]([uo_loaded])
    proxy = System.Activator.CreateInstance(proxy_type, flags, None, args, None)
    return bool(server.AddProxy(proxy))


RECEIPT_NAME = 'butterfly_next_objects.json'


def _object_path(root, key):
    """Only direct BF user objects inside a known tab can appear in a receipt."""
    folder, _, name = key.partition('/')
    if (folder not in LEGACY_TAB_FOLDERS + tuple(f for _, f in TAB_PACKAGES) or
            not re.match(r'^BF [A-Za-z0-9 _()-]+\.ghuser\Z', name)):
        raise ValueError('Invalid Butterfly object path: {}'.format(key))
    return os.path.join(root, folder, name)


def _read_receipt(root, data):
    if data is None:
        return {}
    receipt = json.loads(data.decode('utf-8'))
    if (not isinstance(receipt, dict) or receipt.get('format') != 'butterfly-next/1' or
            not isinstance(receipt.get('files'), dict)):
        raise ValueError('Invalid Butterfly installation receipt: {}'.format(root))
    files = receipt['files']
    seen = set()
    for key, checksum in files.items():
        path = _path_key(_object_path(root, key))
        if path in seen or not re.match(r'^[0-9a-f]{64}\Z', checksum):
            raise ValueError('Invalid Butterfly installation entry: {}'.format(key))
        seen.add(path)
    return files


def _archive_content(path):
    """Compare pre-receipt exports without instantiating or executing their code."""
    from GH_IO.Serialization import GH_Archive

    def strip_instance_ids(chunk):
        chunk.RemoveItem('InstanceGuid')
        for child in chunk.Chunks:
            strip_instance_ids(child)

    outer, inner = GH_Archive(), GH_Archive()
    if not outer.ReadFromFile(path):
        raise ValueError('Unreadable Grasshopper archive')
    node = outer.GetRootNode
    if not inner.Deserialize_Binary(node.GetByteArray('Object')):
        raise ValueError('Unreadable Grasshopper object')
    node.RemoveItem('Object')
    strip_instance_ids(node)
    strip_instance_ids(inner.GetRootNode)
    return bytearray(outer.Serialize_Binary()), bytearray(inner.Serialize_Binary())


def _same_legacy_object(path, staged):
    try:
        return _archive_content(path) == _archive_content(staged)
    except Exception:
        return False  # Unknown format or corrupt file. Never assume ownership.


def packaged_user_object_path(package_root, tab_folder, name):
    """Return the pre-built ``.ghuser`` file path bundled inside ``butterfly_grasshopper``."""
    return os.path.join(package_root, tab_folder, 'user_objects', '{}.ghuser'.format(name))


def discover_packaged_user_objects(package_root=None):
    """Return ``(present_map, missing_names)`` for bundled ``.ghuser`` files.

    ``present_map`` maps component name to its bundled ``.ghuser`` file path.
    """
    pkg_root = package_root or os.path.dirname(os.path.abspath(__file__))
    plan = build_user_object_plan(package_root=pkg_root)
    present = {}
    missing = []
    for item in plan:
        src = packaged_user_object_path(pkg_root, item['tab_folder'], item['name'])
        if os.path.isfile(src):
            present[item['name']] = src
        else:
            missing.append(item['name'])
    return present, missing


def plan_packaged_user_object_updates(output_root, package_root=None, clean_legacy=True):
    """Plan transactional installation of bundled ``.ghuser`` files without Rhino.

    Uses the exact same ``butterfly_next_objects.json`` receipt format and safety
    guarantees as ``build_all_user_objects()`` so CLI installs and in-Rhino rebuilds
    interoperate cleanly.

    Returns:
        Tuple ``(updates, target_files, cleaned, preserved)``.
    """
    pkg_root = package_root or os.path.dirname(os.path.abspath(__file__))
    out_root = os.path.abspath(output_root or DEFAULT_USER_OBJECTS_ROOT)
    plan = build_user_object_plan(output_root=out_root, package_root=pkg_root)
    if not plan:
        raise ValueError('No components found. Check the Butterfly source installation.')

    receipt = os.path.join(out_root, RECEIPT_NAME)
    previous = read_file(receipt)
    tracked = _read_receipt(out_root, previous)
    updates = []
    target_files = []
    active = set()

    for item in plan:
        key = '{}/{}.ghuser'.format(item['tab_folder'], item['name'])
        path = _object_path(out_root, key)
        if _path_key(path) != _path_key(item['ghuser_path']) or key.lower() in active:
            raise ValueError('Duplicate or mismatched target: {}'.format(path))
        active.add(key.lower())

        src = packaged_user_object_path(pkg_root, item['tab_folder'], item['name'])
        data = read_file(src)
        if not data:
            raise IOError('Missing or empty bundled Grasshopper UserObject: {}'.format(src))

        current = read_file(path)
        expected = digest(current)
        new_digest = digest(data)
        if current is not None and tracked.get(key) != expected:
            if expected == new_digest:
                data = current  # Adopt identical existing export cleanly.
            else:
                raise IOError('Unmanaged or edited Grasshopper file: {}'.format(path))
        updates.append((path, expected, data))
        target_files.append(path)
        tracked[key] = new_digest

    cleaned, preserved = [], []
    if clean_legacy:
        for key in sorted(tracked):
            if key.lower() in active:
                continue
            path = _object_path(out_root, key)
            current = read_file(path)
            if current is not None:
                if digest(current) != tracked[key]:
                    preserved.append(path)
                    continue
                updates.append((path, tracked[key], None))
                cleaned.append(path)
            del tracked[key]

    contents = json.dumps({'format': 'butterfly-next/1', 'files': tracked},
                          sort_keys=True, indent=2).encode('utf-8')
    updates.append((receipt, digest(previous), contents))
    return updates, target_files, cleaned, preserved


def _prepare_files(root, plan, clean_legacy, System, gh, server):
    """Render and check the entire plan before changing files or live proxies."""
    receipt = os.path.join(root, RECEIPT_NAME)
    previous = read_file(receipt)
    tracked = _read_receipt(root, previous)
    if not plan:
        raise ValueError('No components found. Check the Butterfly source installation.')
    updates = []
    active = set()
    stage = tempfile.mkdtemp(prefix='butterfly-ghuser-')
    staged_files = []
    try:
        for item in plan:
            key = '{}/{}.ghuser'.format(item['tab_folder'], item['name'])
            path = _object_path(root, key)
            if _path_key(path) != _path_key(item['ghuser_path']) or key.lower() in active:
                raise ValueError('Duplicate or mismatched target: {}'.format(path))
            active.add(key.lower())
            current = read_file(path)
            expected = digest(current)
            staged = os.path.join(stage, os.path.basename(path))
            staged_files.append(staged)
            _build_single_user_object(System, gh, server, dict(item, ghuser_path=staged))
            data = read_file(staged)
            if not data:
                raise IOError('Empty Grasshopper export: {}'.format(path))
            if current is not None and tracked.get(key) != expected:
                if previous is None and _same_legacy_object(path, staged):
                    data = current  # Adopt an identical legacy export without rewriting it.
                else:
                    raise IOError('Unmanaged or edited Grasshopper file: {}'.format(path))
            updates.append((path, expected, data))
            tracked[key] = digest(data)
    finally:
        for path in staged_files:
            if os.path.isfile(path):
                os.remove(path)
        os.rmdir(stage)

    cleaned, preserved = [], []
    if clean_legacy:
        for key in sorted(tracked):
            if key.lower() in active:
                continue
            path = _object_path(root, key)
            current = read_file(path)
            if current is not None:
                if digest(current) != tracked[key]:
                    preserved.append(path)
                    continue
                updates.append((path, tracked[key], None))
                cleaned.append(path)
            del tracked[key]
    contents = json.dumps({'format': 'butterfly-next/1', 'files': tracked},
                          sort_keys=True, indent=2).encode('utf-8')
    updates.append((receipt, digest(previous), contents))
    return updates, cleaned, preserved


def _build_single_user_object(System, gh, server, item):
    """Emit a configured GhPython component and write its ``.ghuser`` file."""
    with io.open(item['source_path'], 'r', encoding='utf-8') as fp:
        source_code = fp.read()

    comp = server.EmitObject(System.Guid(GHPYTHON_COMPONENT_GUID))
    if comp is None:
        raise RuntimeError(
            'Grasshopper ComponentServer could not emit GhPython component ({}). '
            'Open Grasshopper in Rhino 8 and verify the GhPython plugin is enabled.'.format(
                GHPYTHON_COMPONENT_GUID
            )
        )

    comp.Name = item['name']
    comp.NickName = item['nickname']
    comp.Description = item['summary']
    comp.Category = item['category']
    comp.SubCategory = item['subcategory']
    comp.Message = item['message']
    comp.Code = source_code

    # Replace default x/y inputs with exact component inputs + LIST_INPUTS access
    while comp.Params.Input.Count > 0:
        comp.Params.UnregisterInputParameter(comp.Params.Input[comp.Params.Input.Count - 1])

    ghpy_asm = comp.GetType().Assembly
    no_change_hint_type = ghpy_asm.GetType('GhPython.Component.NoChangeHint')
    geom_hint_cls = getattr(getattr(gh.Parameters, 'Hints', None), 'GH_GeometryBaseHint', None)
    pure_geom_inputs = set(PURE_GEOM_INPUTS)

    for idx, inp in enumerate(item['inputs']):
        param = comp.CreateParameter(gh.GH_ParameterSide.Input, idx)
        param.Name = inp['name']
        param.NickName = inp['name']
        param.Description = inp['description']
        param.Optional = True
        if inp['access'] == 'list':
            param.Access = gh.GH_ParamAccess.list
        else:
            param.Access = gh.GH_ParamAccess.item
        if (item['name'], inp['name']) in pure_geom_inputs and geom_hint_cls is not None:
            param.TypeHint = geom_hint_cls()
        elif no_change_hint_type is not None:
            param.TypeHint = System.Activator.CreateInstance(no_change_hint_type)
        comp.Params.RegisterInputParam(param)

    # Preserve Output[0] (GhPython stdout capture port) and rename to 'report'
    outputs = item['outputs']
    while comp.Params.Output.Count > 1:
        comp.Params.UnregisterOutputParameter(comp.Params.Output[comp.Params.Output.Count - 1])

    if outputs and comp.Params.Output.Count == 1:
        out0 = comp.Params.Output[0]
        out0.Name = outputs[0]['name']
        out0.NickName = outputs[0]['name']
        out0.Description = outputs[0]['description']

    for idx, out_spec in enumerate(outputs[1:], 1):
        param = comp.CreateParameter(gh.GH_ParameterSide.Output, idx)
        param.Name = out_spec['name']
        param.NickName = out_spec['name']
        param.Description = out_spec['description']
        comp.Params.RegisterOutputParam(param)

    if hasattr(comp, 'VariableParameterMaintenance'):
        comp.VariableParameterMaintenance()
    comp.Params.OnParametersChanged()

    icon = render_component_icon(item['icon_path'])
    if icon is not None and hasattr(comp, 'SetIconOverride'):
        comp.SetIconOverride(icon)

    target_path = item['ghuser_path']
    target_dir = os.path.dirname(target_path)
    if not os.path.isdir(target_dir):
        os.makedirs(target_dir)

    uo = gh.GH_UserObject()
    if icon is not None:
        uo.Icon = icon
    uo.Exposure = _resolve_exposure(gh, item['exposure'])
    uo.BaseGuid = comp.ComponentGuid
    uo.Description.Name = item['name']
    uo.Description.NickName = item['nickname']
    uo.Description.Description = item['summary']
    uo.Description.Category = item['category']
    uo.Description.SubCategory = item['subcategory']
    uo.SetDataFromObject(comp)
    uo.Path = target_path
    saved = uo.SaveToFile()
    if not saved or not os.path.isfile(target_path):
        raise IOError('Failed to save Grasshopper UserObject: {}'.format(target_path))
    return target_path


def build_all_user_objects(
    output_root=None,
    package_root=None,
    register_proxies=True,
    clean_legacy=True,
    sync_package_dir=False,
):
    """Build all Butterfly ``.ghuser`` files inside Rhino 8.

    Writes ``.ghuser`` files into ``<output_root>/<tab_folder>/<Name>.ghuser`` and
    cleanly registers ONLY Butterfly-Next proxies via ``ComponentServer.AddProxy()``
    (never calling ``LoadExternalFiles``).

    Args:
        output_root: Target root directory (default:
            ``%APPDATA%\\Grasshopper\\UserObjects\\butterfly_next``).
        package_root: Root directory of ``butterfly_grasshopper`` package.
        register_proxies: When True, remove stale Butterfly proxies and register
            the newly built ``.ghuser`` proxies directly in ``ComponentServer``.
        clean_legacy: When True, retire only obsolete files that still match
            the checksums recorded by a previous successful build.
        sync_package_dir: When True, also copy the newly built ``.ghuser`` files
            into ``<package_root>/<tab_folder>/user_objects/`` for distribution.

    Returns:
        Summary dictionary of built files, per-tab counts, and proxy registration counts.
    """
    clr, System, Grasshopper, gh = _load_rhino_gh_runtime()
    pkg_root = os.path.abspath(package_root or os.path.dirname(os.path.abspath(__file__)))
    out_root = os.path.abspath(output_root or DEFAULT_USER_OBJECTS_ROOT)
    plan = build_user_object_plan(output_root=out_root, package_root=pkg_root)
    server = Grasshopper.Instances.ComponentServer
    updates, cleaned, preserved = _prepare_files(out_root, plan, clean_legacy, System, gh, server)
    built_files = [item['ghuser_path'] for item in plan]
    tab_counts = {tab: 0 for tab, _ in TAB_PACKAGES}
    for item in plan:
        tab_counts[item['category']] = tab_counts.get(item['category'], 0) + 1

    removed, added = [], []
    if register_proxies:
        owned = [path for path, old, _ in updates if old and path.endswith('.ghuser')]
        proxies = _proxies_to_replace(server, plan, owned)
    try:
        with FileChanges(out_root) as changes:
            for path, expected, data in updates:
                changes.replace(path, expected, data)
            if register_proxies:
                for proxy in proxies:
                    if not server.RemoveCachedObject(proxy.Location):
                        raise RuntimeError('Could not remove proxy: {}'.format(proxy.Location))
                    removed.append(proxy)
                for path in built_files:
                    if not _register_user_object_proxy(clr, System, gh, server, path):
                        raise RuntimeError('Could not register proxy: {}'.format(path))
                    added.append(path)
    except BaseException:
        # FileChanges has restored the original user objects before re-registration.
        for path in reversed(added):
            server.RemoveCachedObject(path)
        for proxy in removed:
            server.AddProxy(proxy)
        raise

    synced_package_files = []
    if sync_package_dir:
        by_target = {path: data for path, _, data in updates if data is not None}
        with FileChanges(pkg_root) as pkg_changes:
            for item in plan:
                dest = packaged_user_object_path(pkg_root, item['tab_folder'], item['name'])
                data = by_target[item['ghuser_path']]
                pkg_changes.replace(dest, digest(read_file(dest)), data)
                synced_package_files.append(dest)

    if register_proxies:
        try:
            server.AddCategoryShortName('Butterfly', 'BF')
            server.AddCategorySymbolName('Butterfly', System.Char.Parse('B'))
        except Exception:
            pass
        try:
            server.UpdateRibbonUI()
        except Exception:
            pass
        try:
            editor = Grasshopper.Instances.DocumentEditor
            if editor is not None and hasattr(editor, 'PopulateRibbon'):
                editor.PopulateRibbon()
        except Exception:
            pass

    return {
        'output_root': out_root,
        'built_count': len(built_files),
        'tab_counts': tab_counts,
        'removed_proxies': len(removed),
        'registered_proxies': len(added),
        'cleaned_legacy': cleaned,
        'preserved_legacy': preserved,
        'synced_package_files': synced_package_files,
        'files': built_files,
    }


__all__ = [
    'GHPYTHON_COMPONENT_GUID',
    'GRASSHOPPER_PLUGIN_GUID',
    'DEFAULT_USER_OBJECTS_ROOT',
    'LEGACY_TAB_FOLDERS',
    'ALL_BUTTERFLY_CATEGORIES',
    'EXPOSURE_ATTR_MAP',
    'LIST_INPUTS',
    'PURE_GEOM_INPUTS',
    'RECEIPT_NAME',
    'packaged_user_object_path',
    'discover_packaged_user_objects',
    'plan_packaged_user_object_updates',
    'build_user_object_plan',
    'render_component_icon',
    'build_all_user_objects',
]


if __name__ == '__main__':
    print(json.dumps(build_all_user_objects(), indent=2))
