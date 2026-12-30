# coding: utf-8
"""Butterfly-Next Grasshopper plugin package.

All components share the Butterfly tab. The butterfly and bf_foam source
directories group modeling and simulation code independently of the ribbon.

Also provides:
    - ``butterfly_grasshopper.bridge``: IronPython 2.7 & CPython 3 CLI bridge + UTF-8 JSON I/O.
    - ``butterfly_grasshopper.visutil``: VisualizationSet & Rhino preview geometry helpers.
    - ``butterfly_grasshopper.umcfutil``: IronPython-safe UMCF extension parity helpers.
    - ``butterfly_grasshopper.carbonflyutil``: IronPython-safe Carbonfly properties & manikin helpers.
    - ``butterfly_grasshopper.manifest``: Static AST component catalog extractor.
    - ``butterfly_grasshopper.install``: Non-destructive user dev-install (junctions + .pth).
    - ``butterfly_grasshopper.ghuser_builder``: Rhino 8 .ghuser builder & proxy registrar.
"""
from __future__ import absolute_import, print_function

import os
import sys

__version__ = '0.1.0'

TAB_PACKAGES = (
    ('Butterfly', 'butterfly'),
)

BUTTERFLY_FOLDER_MAP = {
    'Butterfly': 'butterfly_grasshopper_core',
}


def _heal_ladybug_tools_folder():
    """Heal ``ladybug.config`` when a stub ``~/ladybug_tools`` masks system LBT.

    On Windows, ``ladybug.config._find_default_ladybug_tools_folder()`` stops at
    ``~/ladybug_tools`` whenever that directory is non-empty, even if it has no
    ``python/python.exe`` while ``%PROGRAMFILES%\\ladybug_tools`` holds the real
    installation. Healing ``ladybug.config.folders.ladybug_tools_folder`` and
    reloading any already-imported Honeybee config singletons prevents
    ``HB Model to OSM`` and ``HB Annual Irradiance`` from resolving Python to
    ``None``.
    """
    if os.name != 'nt':
        return False
    prog = os.environ.get('PROGRAMFILES', r'C:\Program Files')
    sys_lbt = os.path.join(prog, 'ladybug_tools')
    if not os.path.isfile(os.path.join(sys_lbt, 'python', 'python.exe')):
        return False
    try:
        import ladybug.config as lb_config
    except Exception:
        return False
    try:
        folders = lb_config.folders
        py_exe = getattr(folders, 'python_exe_path', None)
        if py_exe and os.path.isfile(py_exe):
            return False
        folders.ladybug_tools_folder = sys_lbt
        for mod_name in (
            'honeybee.config',
            'honeybee_energy.config',
            'honeybee_radiance.config',
        ):
            mod = sys.modules.get(mod_name)
            mod_folders = getattr(mod, 'folders', None) if mod is not None else None
            if mod_folders is not None:
                mod_folders.config_file = None
        return True
    except Exception:
        return False


_heal_ladybug_tools_folder()

__all__ = [
    '__version__',
    'TAB_PACKAGES',
    'BUTTERFLY_FOLDER_MAP',
]
