# coding: utf-8
"""Static AST metadata extractor for Butterfly Grasshopper components.

Parses every ``butterfly_grasshopper/<group>/src/*.py`` component source file without
importing Rhino or Grasshopper, extracting:
    - ``Name``, ``NickName``, ``Message`` (version), ``Category``, ``SubCategory``,
      ``AdditionalHelpFromDocStrings`` (``Exposure``)
    - Top-level docstring description, ``Args:`` (inputs + required/optional kind),
      and ``Returns:`` (outputs)
    - Imported top-level modules & symbols for static verification
    - Writes a JSON catalog (``catalog.json``).
"""
from __future__ import absolute_import, print_function

import ast
import io
import json
import os
import re

from butterfly_grasshopper import TAB_PACKAGES, __version__

VALID_CATEGORIES = tuple(tab for tab, _ in TAB_PACKAGES)

EXPOSURE_LABELS = {
    0: 'dropdown',
    1: 'primary',
    2: 'secondary',
    3: 'tertiary',
    4: 'quarternary',
    5: 'quinary',
    6: 'senary',
    7: 'septenary',
}

_PARAM_LINE_RE = re.compile(r'^\s{4,10}([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*)$')


def _classify_input(name):
    """Classify a Ladybug Tools Grasshopper input parameter by underscore convention."""
    if name.startswith('_') and not name.endswith('_'):
        return 'required'
    if name.startswith('_') and name.endswith('_'):
        return 'optional_default'
    if name.endswith('_'):
        return 'optional'
    return 'standard'


def parse_docstring_ports(docstring):
    """Extract summary, Inputs (Args:), and Outputs (Returns:) from an LBT docstring.

    Returns:
        Dict with keys ``summary``, ``inputs``, ``outputs``.
    """
    if not docstring:
        return {'summary': '', 'inputs': [], 'outputs': []}

    lines = docstring.splitlines()
    section = 'summary'
    summary_lines = []
    inputs = []
    outputs = []
    current_item = None

    for raw_line in lines:
        stripped = raw_line.strip()
        if stripped == 'Args:':
            section = 'args'
            current_item = None
            continue
        if stripped == 'Returns:':
            section = 'returns'
            current_item = None
            continue

        if section == 'summary':
            if stripped not in ('-', '_'):
                summary_lines.append(stripped)
            continue

        match = _PARAM_LINE_RE.match(raw_line)
        if match:
            param_name = match.group(1)
            param_desc = match.group(2).strip()
            if section == 'args':
                entry = {
                    'name': param_name,
                    'kind': _classify_input(param_name),
                    'required': _classify_input(param_name) == 'required',
                    'description': param_desc,
                }
                inputs.append(entry)
                current_item = entry
            elif section == 'returns':
                entry = {
                    'name': param_name,
                    'description': param_desc,
                }
                outputs.append(entry)
                current_item = entry
        elif current_item is not None and stripped and stripped not in ('-', '_'):
            if current_item['description']:
                current_item['description'] += ' ' + stripped
            else:
                current_item['description'] = stripped

    summary = ' '.join(s for s in summary_lines if s).strip()
    return {'summary': summary, 'inputs': inputs, 'outputs': outputs}


def _extract_ghenv_metadata(tree):
    """Extract ``ghenv.Component.<Attr> = <literal>`` assignments via AST."""
    meta = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if (
            isinstance(target, ast.Attribute)
            and isinstance(target.value, ast.Attribute)
            and isinstance(target.value.value, ast.Name)
            and target.value.value.id == 'ghenv'
            and target.value.attr == 'Component'
        ):
            val = None
            if hasattr(ast, 'Constant') and isinstance(node.value, ast.Constant):
                val = node.value.value
            elif hasattr(ast, 'Str') and isinstance(node.value, ast.Str):
                val = node.value.s
            elif hasattr(ast, 'Num') and isinstance(node.value, ast.Num):
                val = node.value.n
            if val is not None:
                meta[target.attr] = val
    return meta


def _extract_imports(tree):
    """Extract imported module names and symbol lists via AST."""
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append({'module': alias.name, 'names': []})
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append({
                    'module': node.module,
                    'names': [a.name for a in node.names],
                })
    return imports


def parse_component_file(file_path, root_dir=None):
    """Parse a single Grasshopper component ``.py`` file into structured metadata.

    Args:
        file_path: Absolute path to the component ``.py`` file.
        root_dir: Optional package root directory for computing relative ``source_path``.

    Returns:
        Dictionary containing component metadata, inputs, outputs, and imports.
    """
    with io.open(file_path, 'r', encoding='utf-8') as fp:
        source = fp.read()

    tree = ast.parse(source, filename=file_path)
    docstring = ast.get_docstring(tree) or ''
    ports = parse_docstring_ports(docstring)
    gh_meta = _extract_ghenv_metadata(tree)

    raw_exposure = gh_meta.get('AdditionalHelpFromDocStrings', '1')
    try:
        exposure_int = int(raw_exposure)
    except (TypeError, ValueError):
        exposure_int = 1

    rel_path = (
        os.path.relpath(file_path, root_dir).replace('\\', '/')
        if root_dir
        else os.path.basename(file_path)
    )
    icon_file = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(file_path))), 'icon',
        os.path.splitext(os.path.basename(file_path))[0] + '.svg',
    )
    icon_path = None
    if os.path.isfile(icon_file):
        icon_path = os.path.relpath(icon_file, root_dir or os.path.dirname(file_path)).replace('\\', '/')

    return {
        'file': os.path.basename(file_path),
        'source_path': rel_path,
        'icon_path': icon_path,
        'Name': gh_meta.get('Name'),
        'NickName': gh_meta.get('NickName'),
        'Message': gh_meta.get('Message'),
        'Category': gh_meta.get('Category'),
        'SubCategory': gh_meta.get('SubCategory'),
        'AdditionalHelpFromDocStrings': str(raw_exposure),
        'Exposure': exposure_int,
        'ExposureName': EXPOSURE_LABELS.get(exposure_int, 'primary'),
        'Summary': ports['summary'],
        'Inputs': ports['inputs'],
        'Outputs': ports['outputs'],
        'Imports': _extract_imports(tree),
    }


def discover_component_files(package_root=None):
    """Return sorted list of ``(tab_name, tab_folder, file_path)`` for all GH components."""
    root = package_root or os.path.dirname(os.path.abspath(__file__))
    discovered = []
    # Keep source and SVG paths stable. Both groups install into the same tab.
    tab_name, tab_folder = TAB_PACKAGES[0]
    for source_folder in ('butterfly', 'bf_foam'):
        src_dir = os.path.join(root, source_folder, 'src')
        if not os.path.isdir(src_dir):
            continue
        for fname in sorted(os.listdir(src_dir)):
            if fname.endswith('.py') and fname != '__init__.py':
                discovered.append((tab_name, tab_folder, os.path.join(src_dir, fname)))
    return discovered


def build_catalog(package_root=None):
    """Build the complete Butterfly Grasshopper component catalog dictionary."""
    root = package_root or os.path.dirname(os.path.abspath(__file__))
    components = []
    tab_counts = {tab: 0 for tab, _ in TAB_PACKAGES}

    for tab_name, folder_name, file_path in discover_component_files(root):
        entry = parse_component_file(file_path, root_dir=root)
        entry['tab_folder'] = folder_name
        components.append(entry)
        cat = entry.get('Category') or tab_name
        tab_counts[cat] = tab_counts.get(cat, 0) + 1

    return {
        'package': 'butterfly-grasshopper',
        'version': __version__,
        'tabs': [tab for tab, _ in TAB_PACKAGES],
        'component_count': len(components),
        'tab_counts': tab_counts,
        'components': components,
    }


def write_catalog(output_path, package_root=None):
    """Export component metadata to an explicit path."""
    catalog = build_catalog(package_root)
    text = json.dumps(catalog, indent=2)
    if isinstance(text, bytes):
        text = text.decode('utf-8')
    with io.open(output_path, 'w', encoding='utf-8') as fp:
        fp.write(text + u'\n')
    return output_path, catalog


def main():
    """CLI entry point for ``butterfly-grasshopper-catalog``."""
    import argparse
    parser = argparse.ArgumentParser(
        description='Inspect Butterfly Grasshopper components and optionally export JSON.'
    )
    parser.add_argument(
        '--output', '-o',
        default=None,
        help='Optional JSON output path. By default no files are written.',
    )
    args = parser.parse_args()
    if args.output:
        out_path, catalog = write_catalog(output_path=args.output)
        print('Wrote {}'.format(out_path))
    else:
        catalog = build_catalog()
    for tab, count in sorted(catalog['tab_counts'].items()):
        print('{} components on the {} tab.'.format(count, tab))


if __name__ == '__main__':
    main()
