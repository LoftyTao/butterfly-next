# coding: utf-8
"""Non-destructive user-space development installer & Rhino 8 .ghuser export guide.

Based on the verified local Rhino 8 + Ladybug Tools layout:
    - Rhino 8 IronPython 2.7 SearchPaths include:
        ``%APPDATA%\\McNeel\\Rhinoceros\\8.0\\scripts`` (user-writable, native)
        ``C:\\Program Files\\ladybug_tools\\python\\Lib\\site-packages`` (system)
        ``~\\ladybug_tools\\python\\Lib\\site-packages`` (user-writable LBT install)
    - **Critical Ladybug Tools fallback rule**: ``ladybug.config`` checks
      ``~\\ladybug_tools`` first and only falls back to ``%PROGRAMFILES%\\ladybug_tools``
      when ``~\\ladybug_tools`` does not exist or is empty. Creating dev links
      under ``~\\ladybug_tools`` when LBT is actually installed under
      ``%PROGRAMFILES%\\ladybug_tools`` hijacks ``ladybug_tools_folder`` and makes
      ``python_exe_path`` resolve to ``None`` (breaking ``HB Model to OSM`` and
      ``HB Annual Irradiance``). Therefore, on Windows we default to
      ``%APPDATA%\\McNeel\\Rhinoceros\\8.0\\scripts`` whenever a system LBT
      runtime exists under ``%PROGRAMFILES%\\ladybug_tools`` and no full runtime
      exists under ``~\\ladybug_tools``.
    - **Critical IronPython 2.7 behavior**: Rhino 8's embedded IronPython 2.7 adds
      these SearchPaths directly to ``sys.path`` **without processing ``.pth`` files**.
    - Therefore, on Windows ``install_user_dev(dry_run=False)`` creates zero-admin,
      live-synced NTFS directory junctions for the IronPython-safe
      packages ONLY (``butterfly`` and ``butterfly_grasshopper``) while skipping
      CPython 3-only packages (``butterfly-schema``, ``butterfly-openfoam``,
      ``butterfly-umcf``, ``butterfly-honeybee``) so IronPython 2.7 never crashes
      during ``butterfly`` auto-discovery.
    - In addition, it writes ``butterfly_next_dev.pth`` containing all monorepo
      packages for CPython 3 environments.

``install_user_dev()`` defaults to ``dry_run=True`` so it never mutates the host
filesystem unless explicitly invoked with ``dry_run=False``.
"""
from __future__ import absolute_import, print_function

import os

from butterfly_grasshopper import BUTTERFLY_FOLDER_MAP, TAB_PACKAGES
from butterfly_grasshopper.install_files import FileChanges, check_directory, digest, is_link, read_file
from butterfly_grasshopper.manifest import build_catalog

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


def _default_user_site_packages(
    home_dir=None,
    program_files=None,
    appdata=None,
    is_windows=None,
):
    """Choose a user-writable IronPython SearchPath without hijacking system LBT."""
    win = (os.name == 'nt') if is_windows is None else bool(is_windows)
    home = home_dir or os.path.expanduser('~')
    user_lbt_root = os.path.join(home, 'ladybug_tools')
    user_lbt_site = os.path.join(user_lbt_root, 'python', 'Lib', 'site-packages')
    if not win:
        return user_lbt_site
    user_lbt_python = os.path.join(user_lbt_root, 'python', 'python.exe')
    prog = program_files or os.environ.get('PROGRAMFILES', r'C:\Program Files')
    sys_lbt_python = os.path.join(prog, 'ladybug_tools', 'python', 'python.exe')
    if os.path.isfile(sys_lbt_python) and not os.path.isfile(user_lbt_python):
        app = appdata or os.environ.get('APPDATA', home)
        return os.path.join(app, 'McNeel', 'Rhinoceros', '8.0', 'scripts')
    return user_lbt_site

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


def _apply_links(site_dir, uo_dir, junctions, pth_file, previous, content):
    with FileChanges(site_dir) as changes:
        created = []
        try:
            changes.mkdir(uo_dir)
            for entry in junctions:
                status = create_windows_junction(entry['link'], entry['target'], dry_run=False)
                entry['status'] = status
                if status == 'created':
                    created.append(entry)
            changes.replace(pth_file, digest(previous), content)
        except BaseException:
            for entry in reversed(created):
                if _junction_status(entry['link'], entry['target']) == 'existing':
                    os.rmdir(entry['link'])  # Remove this junction, never its contents.
            raise


def generate_rhino_ghuser_export_script(
    output_root=None,
    package_root=None,
):
    """Generate a Rhino 8 ``run_python`` snippet to build & register ``.ghuser`` files.

    Builds all Butterfly components into ``%APPDATA%\\Grasshopper\\UserObjects\\butterfly_next\\butterfly\\``
    and registers ONLY Butterfly's proxies cleanly via ``ComponentServer``.
    """
    root = package_root or os.path.dirname(os.path.abspath(__file__))
    out = output_root or DEFAULT_GH_USER_OBJECTS_DIR
    lines = [
        '# Run inside Rhino 8 (run_python / ScriptEditor / GhPython) to build & register',
        '# Butterfly-Next .ghuser components on the Butterfly tab.',
        'from butterfly_grasshopper import BUTTERFLY_FOLDER_MAP',
        'from butterfly_grasshopper.ghuser_builder import build_all_user_objects',
        '',
        'result = build_all_user_objects(',
        '    output_root={!r},'.format(out),
        '    package_root={!r},'.format(root),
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
):
    """Link ``butterfly-*`` packages into user-writable Ladybug Tools ``site-packages``.

    On Windows, creates live-synced NTFS directory junctions (``mklink /J``) for
    ``butterfly`` and ``butterfly_grasshopper`` (required because Rhino 8 IronPython
    2.7 does not process ``.pth`` files) in addition to writing ``butterfly_next_dev.pth``
    for CPython 3 environments.

    Args:
        repo_root: Path to the ``butterfly-next`` repository root.
        user_site_packages: Target user-writable ``site-packages`` directory
            (default: ``~/ladybug_tools/python/Lib/site-packages``).
        user_objects_dir: Target Grasshopper ``UserObjects`` directory for ``.ghuser``
            export instructions.
        dry_run: When True (default), compute and return the planned actions without
            creating directories, junctions, or files.

    Returns:
        Dict describing ``can_apply``, ``conflicts``, ``dry_run``, ``pth_file``, ``package_paths``, ``pth_content``,
        ``junctions``, ``tabs``, ``folder_map``, ``component_count``,
        ``user_objects_dir``, ``rhino_export_script``, and ``actions``.
    """
    root = _resolve_repo_root(repo_root)
    site_dir = os.path.abspath(user_site_packages or _default_user_site_packages())
    uo_dir = os.path.abspath(user_objects_dir or DEFAULT_GH_USER_OBJECTS_DIR)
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
    except (OSError, IOError, UnicodeError) as error:
        conflicts.append(str(error))

    actions = []
    if conflicts:
        if not dry_run:
            raise IOError('Installation blocked. No changes made. ' + ' | '.join(conflicts))
    else:
        actions = ['{} junction: {} -> {}'.format(j['status'], j['link'], j['target'])
                   for j in junctions]
        actions.append('Prepare user objects: {}'.format(uo_dir))
        content = pth_content.encode('utf-8')
        if previous != content:
            actions.append('Write .pth ({} packages): {}'.format(len(pkg_paths), pth_file))
        if not dry_run:
            _apply_links(site_dir, uo_dir, junctions, pth_file, previous, content)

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
        'rhino_export_script': generate_rhino_ghuser_export_script(output_root=uo_dir),
        'actions': actions,
    }


def main():
    """CLI entry point for ``butterfly-grasshopper-install`` (dry-run by default)."""
    import argparse
    import json

    parser = argparse.ArgumentParser(
        description=(
            'Install butterfly-next dev junctions (IronPython 2.7) and .pth link '
            '(CPython 3) for Rhino 8 Ladybug Tools (dry-run by default).'
        )
    )
    parser.add_argument(
        '--apply',
        action='store_true',
        default=False,
        help='Actually create NTFS junctions and write butterfly_next_dev.pth.',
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
    args = parser.parse_args()
    try:
        result = install_user_dev(
            user_site_packages=args.site_packages,
            user_objects_dir=args.user_objects_dir,
            dry_run=not args.apply,
        )
    except (IOError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    if not result['can_apply']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
