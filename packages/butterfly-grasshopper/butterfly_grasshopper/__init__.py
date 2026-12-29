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

__version__ = '0.1.0'

TAB_PACKAGES = (
    ('Butterfly', 'butterfly'),
)

BUTTERFLY_FOLDER_MAP = {
    'Butterfly': 'butterfly_grasshopper_core',
}

__all__ = [
    '__version__',
    'TAB_PACKAGES',
    'BUTTERFLY_FOLDER_MAP',
]
