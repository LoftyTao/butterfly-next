# coding: utf-8
"""Non-destructive user-space installer for Rhino 8 / Grasshopper.

Installs Butterfly-Next for Rhino 8 / Grasshopper in a single CLI command
(``butterfly-grasshopper-install --apply``):
    1. Creates live-synced NTFS directory junctions for IronPython-compatible
       packages (``butterfly`` and ``butterfly_grasshopper``) and writes
       ``butterfly_next_dev.pth`` for CPython 3 environments.
    2. Installs the bundled pre-built ``.ghuser`` user objects into
       ``%APPDATA%\\Grasshopper\\UserObjects\\butterfly_next\\butterfly\\`` with
       SHA-256 receipt tracking (``butterfly_next_objects.json``) and full
       transactional rollback so users never have to run build scripts inside
       Rhino just to get started.
    3. Ensures Rhino 8's IronPython SearchPaths can locate the installed site
       directory without hijacking a system-wide Ladybug Tools runtime.

``install_user_dev()`` defaults to ``dry_run=True`` so it never mutates the host
filesystem unless explicitly invoked with ``dry_run=False``.
"""
from __future__ import absolute_import, print_function

import os
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as _xml_escape

from butterfly_grasshopper import BUTTERFLY_FOLDER_MAP, TAB_PACKAGES
from butterfly_grasshopper.ghuser_builder import (
    discover_packaged_user_objects,
    plan_packaged_user_object_updates,
)
from butterfly_grasshopper.install_files import (
    FileChanges,
    check_directory,
    digest,
    is_link,
    read_file,
)
from butterfly_grasshopper.manifest import build_catalog

IRONPYTHON_PLUGIN_ID = '814d908a-e25c-493d-97e9-ee3861957f49'

DEFAULT_USER_LBT_SITE_PACKAGES = os.path.join(
    os.path.expanduser('~'),
    'ladybug_tools',
    'python',
    'Lib',
    'site-packages',
)

DEFAULT_RHINO8_SCRIPTS_DIR = os.path.join(
    os.environ.get('APPDATA', os.path.expanduser('~')),
    'McNeel',
    'Rhinoceros',
    '8.0',
    'scripts',
)


def _default_rhino8_scripts_dir(appdata=None, home_dir=None):
    home = home_dir or os.path.expanduser('~')
    app = appdata or os.environ.get('APPDATA', home)
    return os.path.join(app, 'McNeel', 'Rhinoceros', '8.0', 'scripts')


def _default_rhino8_ironpython_settings(appdata=None, home_dir=None):
    home = home_dir or os.path.expanduser('~')
    app = appdata or os.environ.get('APPDATA', home)
    return os.path.join(
        app,
        'McNeel',
        'Rhinoceros',
        '8.0',
        'Plug-ins',
        'IronPython ({})'.format(IRONPYTHON_PLUGIN_ID),
        'settings',
        'settings-Scheme__Default.xml',
    )


def _default_user_site_packages(
    home_dir=None,
    program_files=None,
    appdata=None,
    is_windows=None,
):
    """Choose a user-writable IronPython SearchPath without hijacking system LBT.

    On Windows, prefer Rhino 8's native ``%APPDATA%\\McNeel\\Rhinoceros\\8.0\\scripts``
    directory (which IronPython searches automatically and which never masks a
    system-wide Ladybug Tools installation) unless the user has a full
    user-space Ladybug Tools Python runtime under ``~\\ladybug_tools\\python``.
    """
    win = (os.name == 'nt') if is_windows is None else bool(is_windows)
    home = home_dir or os.path.expanduser('~')
    user_lbt_root = os.path.join(home, 'ladybug_tools')
    user_lbt_site = os.path.join(user_lbt_root, 'python', 'Lib', 'site-packages')
    if not win:
        return user_lbt_site
    user_lbt_python = os.path.join(user_lbt_root, 'python', 'python.exe')
    if os.path.isfile(user_lbt_python):
        return user_lbt_site
    return _default_rhino8_scripts_dir(appdata=appdata, home_dir=home)

DEFAULT_GH_USER_OBJECTS_DIR = os.path.join(
    os.environ.get('APPDATA', os.path.expanduser('~')),
    'Grasshopper',
    'UserObjects',
    'butterfly_next',
)

MONOREPO_PACKAGES = (
    'butterfly-core',
    'butterfly-schema',
    'butterfly-openfoam',
    'butterfly-solvers',
    'butterfly-umcf',
    'butterfly-carbonfly',
    'butterfly-honeybee',
    'butterfly-grasshopper',
)

# Only IronPython 2.7 + CPython 3 dual-compatible packages get NTFS junctions into
# Rhino 8's IronPython site-packages; CPython 3-only extensions (openfoam, umcf,
# honeybee, schema) are invoked via butterfly_grasshopper.bridge subprocess CLI.
IRONPYTHON_JUNCTION_PACKAGES = (
    ('butterfly', os.path.join('packages', 'butterfly-core', 'butterfly')),
    (
        'butterfly_grasshopper',
        os.path.join('packages', 'butterfly-grasshopper', 'butterfly_grasshopper'),
    ),
)


def _resolve_repo_root(repo_root=None):
    if repo_root:
        return os.path.abspath(repo_root)
    return os.path.abspath(
        os.path.join(os.path.dirname(__file__), '..', '..', '..')
    )


def _is_junction(path):
    """Return True if ``path`` is an NTFS directory junction or symlink."""
    return is_link(path)


def _norm_win_path(path):
    if path.startswith('\\\\?\\'):
        path = path[4:]
    return os.path.normcase(os.path.abspath(path))


def discover_monorepo_package_paths(repo_root=None):
    """Return existing package directories under ``<repo_root>/packages/``."""
    root = _resolve_repo_root(repo_root)
    packages_dir = os.path.join(root, 'packages')
    paths = []
    for pkg in MONOREPO_PACKAGES:
        candidate = os.path.join(packages_dir, pkg)
        if os.path.isdir(candidate):
            paths.append(candidate)
    return paths


def discover_ironpython_junction_targets(repo_root=None):
    """Return existing ``(import_name, target_dir)`` pairs for IronPython junctions."""
    root = _resolve_repo_root(repo_root)
    targets = []
    for import_name, rel_path in IRONPYTHON_JUNCTION_PACKAGES:
        candidate = os.path.join(root, rel_path)
        if os.path.isdir(candidate):
            targets.append((import_name, os.path.abspath(candidate)))
    return targets


def _junction_status(link, target):
    check_directory(os.path.dirname(link))
    if not os.path.isdir(target):
        return 'missing_source'
    if os.path.lexists(link):
        if _is_junction(link) and not os.path.islink(link):
            try:
                if _norm_win_path(os.readlink(link)) == _norm_win_path(target):
                    return 'existing'
            except OSError:
                pass
        return 'conflict'
    return 'planned' if os.name == 'nt' else 'skipped_non_windows'


def create_windows_junction(link_path, target_path, dry_run=True):
    """Create only absent links. Never remove or redirect a pre-existing entry."""
    link = os.path.abspath(link_path)
    target = os.path.abspath(target_path)
    status = _junction_status(link, target)
    if dry_run or status in ('existing', 'skipped_non_windows'):
        return status
    if status != 'planned':
        raise IOError('Junction {}: {}'.format(status, link))
    # Use CPython's Windows API so paths are never interpreted by cmd.exe.
    import _winapi
    if not os.path.isdir(os.path.dirname(link)):
        os.makedirs(os.path.dirname(link))
    _winapi.CreateJunction(target, link)
    return 'created'


def _norm_dir_key(path):
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def _plan_ironpython_search_path_update(site_dir, settings_file):
    """Plan a non-destructive append of ``site_dir`` to Rhino 8 IronPython SearchPaths.

    Returns ``(settings_file, expected_digest, new_bytes)`` if an update is needed,
    or ``None`` if ``site_dir`` is already configured or settings are absent.
    """
    settings_path = os.path.abspath(settings_file)
    previous = read_file(settings_path)
    target_key = _norm_dir_key(site_dir)

    if previous is None:
        settings_dir = os.path.dirname(settings_path)
        rhino_root = os.path.dirname(os.path.dirname(os.path.dirname(settings_dir)))
        if not os.path.isdir(settings_dir) and not os.path.isdir(rhino_root):
            return None
        xml_text = (
            u'<?xml version="1.0" encoding="utf-8"?>\n'
            u'<settings id="2.0">\n'
            u'  <settings>\n'
            u'    <entry key="SearchPaths">{}</entry>\n'
            u'  </settings>\n'
            u'</settings>\n'
        ).format(_xml_escape(site_dir))
        return (settings_path, None, xml_text.encode('utf-8'))

    text = previous.decode('utf-8-sig')
    root = ET.fromstring(text.encode('utf-8'))
    settings_node = root.find('settings')
    existing_raw = None
    if settings_node is not None:
        for entry in settings_node.findall('entry'):
            if entry.attrib.get('key') == 'SearchPaths':
                existing_raw = entry.text or ''
                break

    existing_parts = [p.strip() for p in (existing_raw or '').split(';') if p.strip()]
    if any(_norm_dir_key(p) == target_key for p in existing_parts):
        return None

    new_value = ';'.join(existing_parts + [site_dir])
    escaped = _xml_escape(new_value)
    lines = text.splitlines(True)
    newline = '\r\n' if '\r\n' in text else '\n'

    if settings_node is not None:
        entry_line = '    <entry key="SearchPaths">{}</entry>{}'.format(escaped, newline)
        replaced = False
        for idx, line in enumerate(lines):
            if 'key="SearchPaths"' in line:
                lines[idx] = entry_line
                replaced = True
                break
        if not replaced:
            for idx, line in enumerate(lines):
                if '</settings>' in line:
                    lines.insert(idx, entry_line)
                    replaced = True
                    break
        if not replaced:
            raise ValueError('Unrecognized Rhino IronPython settings XML: {}'.format(settings_path))
    else:
        block = (
            '  <settings>{nl}'
            '    <entry key="SearchPaths">{val}</entry>{nl}'
            '  </settings>{nl}'
        ).format(nl=newline, val=escaped)
        inserted = False
        for idx, line in enumerate(lines):
            if '</settings>' in line:
                lines.insert(idx, block)
                inserted = True
                break
        if not inserted:
            raise ValueError('Unrecognized Rhino IronPython settings XML: {}'.format(settings_path))

    updated_bytes = ''.join(lines).encode('utf-8')
    return (settings_path, digest(previous), updated_bytes)


def _apply_links(
    site_dir,
    uo_dir,
    junctions,
    pth_file,
    previous,
    content,
    uo_updates=None,
    search_path_update=None,
):
    with FileChanges(site_dir) as site_changes:
        created = []
        try:
            for entry in junctions:
                status = create_windows_junction(entry['link'], entry['target'], dry_run=False)
                entry['status'] = status
                if status == 'created':
                    created.append(entry)
            site_changes.replace(pth_file, digest(previous), content)

            with FileChanges(uo_dir) as uo_changes:
                for path, expected, data in (uo_updates or ()):
                    uo_changes.replace(path, expected, data)
                if search_path_update is not None:
                    sp_path, sp_expected, sp_data = search_path_update
                    with FileChanges(os.path.dirname(sp_path)) as sp_changes:
                        sp_changes.replace(sp_path, sp_expected, sp_data)
        except BaseException:
            for entry in reversed(created):
                if _junction_status(entry['link'], entry['target']) == 'existing':
                    os.rmdir(entry['link'])  # Remove this junction, never its contents.
            raise


def generate_rhino_ghuser_export_script(
    output_root=None,
    package_root=None,
    repo_root=None,
):
    """Generate a self-contained Rhino 8 Python snippet to rebuild & register ``.ghuser`` files.

    Injects ``butterfly-core`` and ``butterfly-grasshopper`` into ``sys.path`` so
    it works identically in Rhino 8 ScriptEditor (Python 3), EditPythonScript,
    and GhPython without manual SearchPath edits.
    """
    pkg_root = os.path.abspath(package_root or os.path.dirname(os.path.abspath(__file__)))
    root = _resolve_repo_root(repo_root)
    sys_paths = [
        os.path.join(root, 'packages', 'butterfly-core'),
        os.path.join(root, 'packages', 'butterfly-grasshopper'),
    ]
    out = output_root or DEFAULT_GH_USER_OBJECTS_DIR
    lines = [
        '# Run inside Rhino 8 (ScriptEditor / EditPythonScript / GhPython) to rebuild & register',
        '# Butterfly-Next .ghuser components on the Butterfly tab.',
        'import sys',
        'for _p in ({!r}, {!r}):'.format(sys_paths[0], sys_paths[1]),
        '    if _p not in sys.path:',
        '        sys.path.insert(0, _p)',
        '',
        'from butterfly_grasshopper import BUTTERFLY_FOLDER_MAP',
        'from butterfly_grasshopper.ghuser_builder import build_all_user_objects',
        '',
        'result = build_all_user_objects(',
        '    output_root={!r},'.format(out),
        '    package_root={!r},'.format(pkg_root),
        '    register_proxies=True,',
        '    clean_legacy=True,',
        ')',
        'print("Butterfly tabs:", sorted(BUTTERFLY_FOLDER_MAP.keys()))',
        'print("Built .ghuser count:", result["built_count"], "Registered:", result["registered_proxies"])',
    ]
    return '\n'.join(lines) + '\n'


def install_user_dev(
    repo_root=None,
    user_site_packages=None,
    user_objects_dir=None,
    dry_run=True,
    install_user_objects=True,
    clean_legacy=True,
    update_search_paths=True,
    rhino_settings_file=None,
):
    """Install ``butterfly-*`` Python links and bundled ``.ghuser`` components for Rhino 8.

    On Windows, creates live-synced NTFS directory junctions for ``butterfly`` and
    ``butterfly_grasshopper`` (required because Rhino 8 IronPython 2.7 ignores
    ``.pth`` files), writes ``butterfly_next_dev.pth`` for CPython 3 environments,
    installs the bundled pre-built ``.ghuser`` files into Grasshopper's
    ``UserObjects`` folder with SHA-256 receipt tracking, and ensures Rhino 8
    IronPython's ``SearchPaths`` includes ``user_site_packages`` when needed.

    Args:
        repo_root: Path to the ``butterfly-next`` repository root.
        user_site_packages: Target user-writable ``site-packages`` directory
            (default: ``%APPDATA%\\McNeel\\Rhinoceros\\8.0\\scripts`` on Windows
            unless a full user-space Ladybug Tools Python runtime exists).
        user_objects_dir: Target Grasshopper ``UserObjects`` directory for ``.ghuser``
            installation.
        dry_run: When True (default), compute and return the planned actions without
            creating directories, junctions, or files.
        install_user_objects: When True (default), install bundled ``.ghuser`` files
            directly into ``user_objects_dir``.
        clean_legacy: When True (default), retire unchanged obsolete ``.ghuser`` files
            listed in ``butterfly_next_objects.json``.
        update_search_paths: When True (default), append ``user_site_packages`` to
            Rhino 8 IronPython's ``SearchPaths`` XML when it is not Rhino's native
            ``scripts`` directory.
        rhino_settings_file: Optional explicit path to Rhino IronPython's
            ``settings-Scheme__Default.xml`` (used mainly for testing or custom
            Rhino installations).

    Returns:
        Dict describing ``can_apply``, ``conflicts``, ``dry_run``, ``pth_file``,
        ``package_paths``, ``pth_content``, ``junctions``, ``tabs``, ``folder_map``,
        ``component_count``, ``user_objects_dir``, ``user_objects_mode``,
        ``user_objects_count``, ``user_objects_installed``, ``cleaned_legacy``,
        ``preserved_legacy``, ``rhino_search_path_file``,
        ``rhino_search_path_updated``, ``rhino_export_script``, and ``actions``.
    """
    root = _resolve_repo_root(repo_root)
    site_dir = os.path.abspath(user_site_packages or _default_user_site_packages())
    uo_dir = os.path.abspath(user_objects_dir or DEFAULT_GH_USER_OBJECTS_DIR)
    pkg_root = os.path.join(root, 'packages', 'butterfly-grasshopper', 'butterfly_grasshopper')
    pkg_paths = discover_monorepo_package_paths(root)
    junction_targets = discover_ironpython_junction_targets(root)
    pth_file = os.path.join(site_dir, 'butterfly_next_dev.pth')
    pth_content = '\n'.join(pkg_paths) + ('\n' if pkg_paths else '')
    catalog = build_catalog()
    conflicts = []
    if (len(pkg_paths) != len(MONOREPO_PACKAGES) or
            len(junction_targets) != len(IRONPYTHON_JUNCTION_PACKAGES) or
            not all(os.path.isfile(os.path.join(p, 'pyproject.toml')) for p in pkg_paths) or
            not all(os.path.isfile(os.path.join(p, '__init__.py')) for _, p in junction_targets)):
        conflicts.append('Incomplete source checkout at {}. Install from the repository '
                         'with pip install -r requirements.txt.'.format(root))

    junctions = []
    previous = None
    uo_updates = []
    uo_targets = []
    cleaned_legacy = []
    preserved_legacy = []
    uo_mode = 'skipped'
    search_path_update = None
    search_path_file = None

    try:
        check_directory(site_dir)
        check_directory(uo_dir)
        for name, target in junction_targets:
            link = os.path.join(site_dir, name)
            status = create_windows_junction(link, target, dry_run=True)
            if status == 'conflict':
                conflicts.append('Occupied path or different junction: {}'.format(link))
            junctions.append(dict(name=name, link=link, target=target, status=status))
        previous = read_file(pth_file)
        if previous is not None:
            # Accept the previous seven-package layout only for this same checkout.
            old_paths = [p for p in pkg_paths if os.path.basename(p) != 'butterfly-solvers']
            lines = previous.decode('utf-8-sig').splitlines()
            if lines != pkg_paths and lines != old_paths:
                conflicts.append('Unrecognized or edited path list: {}'.format(pth_file))

        if install_user_objects and not conflicts:
            present_uo, missing_uo = discover_packaged_user_objects(package_root=pkg_root)
            if missing_uo:
                uo_mode = 'missing_packaged'
            elif present_uo:
                uo_mode = 'packaged'
                uo_updates, uo_targets, cleaned_legacy, preserved_legacy = (
                    plan_packaged_user_object_updates(
                        output_root=uo_dir,
                        package_root=pkg_root,
                        clean_legacy=clean_legacy,
                    )
                )

        if update_search_paths and not conflicts and os.name == 'nt':
            should_check_xml = (rhino_settings_file is not None) or (user_site_packages is None)
            native_scripts = _norm_dir_key(_default_rhino8_scripts_dir())
            if should_check_xml and (_norm_dir_key(site_dir) != native_scripts or
                                     rhino_settings_file is not None):
                xml_path = rhino_settings_file or _default_rhino8_ironpython_settings()
                search_path_update = _plan_ironpython_search_path_update(site_dir, xml_path)
                if search_path_update is not None:
                    search_path_file = search_path_update[0]
    except (OSError, IOError, UnicodeError, ValueError, ET.ParseError) as error:
        conflicts.append(str(error))

    actions = []
    uo_installed = False
    search_path_updated = False
    if conflicts:
        if not dry_run:
            raise IOError('Installation blocked. No changes made. ' + ' | '.join(conflicts))
    else:
        actions = ['{} junction: {} -> {}'.format(j['status'], j['link'], j['target'])
                   for j in junctions]
        if uo_mode == 'packaged':
            actions.append('Install {} .ghuser components: {}'.format(len(uo_targets), uo_dir))
            if cleaned_legacy:
                actions.append('Clean {} retired .ghuser files'.format(len(cleaned_legacy)))
        else:
            actions.append('Prepare user objects: {}'.format(uo_dir))
        content = pth_content.encode('utf-8')
        if previous != content:
            actions.append('Write .pth ({} packages): {}'.format(len(pkg_paths), pth_file))
        if search_path_update is not None:
            actions.append('Add SearchPath in Rhino 8 IronPython settings: {}'.format(search_path_file))
        if not dry_run:
            _apply_links(
                site_dir,
                uo_dir,
                junctions,
                pth_file,
                previous,
                content,
                uo_updates=uo_updates,
                search_path_update=search_path_update,
            )
            uo_installed = (uo_mode == 'packaged' and bool(uo_targets))
            search_path_updated = (search_path_update is not None)

    return {
        'conflicts': conflicts,
        'can_apply': not conflicts,
        'dry_run': bool(dry_run),
        'repo_root': root,
        'user_site_packages': site_dir,
        'pth_file': pth_file,
        'package_paths': pkg_paths,
        'pth_content': pth_content,
        'junctions': junctions,
        'tabs': [t for t, _ in TAB_PACKAGES],
        'folder_map': dict(BUTTERFLY_FOLDER_MAP),
        'component_count': catalog['component_count'],
        'user_objects_dir': uo_dir,
        'user_objects_mode': uo_mode,
        'user_objects_count': len(uo_targets),
        'user_objects_installed': uo_installed,
        'cleaned_legacy': cleaned_legacy,
        'preserved_legacy': preserved_legacy,
        'rhino_search_path_file': search_path_file,
        'rhino_search_path_updated': search_path_updated,
        'rhino_export_script': generate_rhino_ghuser_export_script(
            output_root=uo_dir,
            package_root=pkg_root if os.path.isdir(pkg_root) else None,
            repo_root=root,
        ),
        'actions': actions,
    }


def main():
    """CLI entry point for ``butterfly-grasshopper-install`` (dry-run by default)."""
    import argparse
    import json

    parser = argparse.ArgumentParser(
        description=(
            'Install butterfly-next Python links (NTFS junctions + .pth) and '
            'pre-built Grasshopper .ghuser components for Rhino 8 (dry-run by default).'
        )
    )
    parser.add_argument(
        '--apply',
        action='store_true',
        default=False,
        help='Apply planned links, install bundled .ghuser files, and update SearchPaths if needed.',
    )
    parser.add_argument(
        '--site-packages',
        default=None,
        help='Override target user site-packages directory.',
    )
    parser.add_argument(
        '--user-objects-dir',
        default=None,
        help='Override target Grasshopper UserObjects directory.',
    )
    parser.add_argument(
        '--skip-user-objects',
        action='store_true',
        default=False,
        help='Only configure Python links without copying bundled .ghuser files.',
    )
    parser.add_argument(
        '--skip-search-paths',
        action='store_true',
        default=False,
        help='Do not update Rhino 8 IronPython SearchPaths XML.',
    )
    args = parser.parse_args()
    try:
        result = install_user_dev(
            user_site_packages=args.site_packages,
            user_objects_dir=args.user_objects_dir,
            dry_run=not args.apply,
            install_user_objects=not args.skip_user_objects,
            update_search_paths=not args.skip_search_paths,
        )
    except (IOError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    if not result['can_apply']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
