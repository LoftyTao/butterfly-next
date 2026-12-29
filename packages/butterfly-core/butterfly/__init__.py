# coding: utf-8
"""Butterfly core CFD domain library (Ladybug Tools SDK)."""
from .extensionutil import discover_extensions
from .face import Face
from .logutil import get_logger
from .room import Room

__version__ = '0.1.0'

logger = get_logger(__name__)

# Auto-discover model extensions, skipping schema and standalone tools.
extensions = discover_extensions()

__all__ = [
    '__version__',
    'logger',
    'extensions',
    'Face',
    'Room',
]
