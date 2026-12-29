# coding: utf-8
"""Extension auto-discovery and serialization helper utilities."""
import importlib
try:
    import importlib.metadata as _importlib_metadata
    import importlib.util as _importlib_util
except Exception:
    _importlib_metadata = None
    _importlib_util = None
import pkgutil
import sys

from .logutil import get_logger
from .typing import is_text

_logger = get_logger(__name__)

SKIP_AUTO_IMPORT = frozenset({'butterfly_schema', 'butterfly_grasshopper', 'butterfly_solvers'})


def _is_candidate_extension(name, prefix, skip_set):
    """Return True if ``name`` is a single-underscore extension not in ``skip_set``."""
    return (
        is_text(name)
        and name.startswith(prefix)
        and name.count('_') == 1
        and name not in skip_set
    )


def _iter_metadata_extension_names(prefix, skip_set):
    """Discover single-underscore extension module names via importlib.metadata.

    This fallback handles PEP 660 editable installs (``pip install -e``) whose
    finder hooks are not always enumerated by ``pkgutil.iter_modules()``.
    """
    seen = set()
    if _importlib_metadata is None or _importlib_util is None:
        return
    try:
        dists = _importlib_metadata.distributions()
    except Exception:
        return

    for dist in dists:
        candidates = []
        top_level = dist.read_text('top_level.txt')
        if top_level:
            candidates.extend(line.strip() for line in top_level.splitlines() if line.strip())

        dist_name = None
        try:
            dist_name = dist.metadata.get('Name')
        except Exception:
            dist_name = None
        if dist_name:
            norm_name = dist_name.strip().lower().replace('-', '_')
            if norm_name not in candidates:
                candidates.append(norm_name)

        for cand in candidates:
            if cand in seen or not _is_candidate_extension(cand, prefix, skip_set):
                continue
            try:
                if _importlib_util.find_spec(cand) is None:
                    continue
            except Exception:
                continue
            seen.add(cand)
            yield cand


def discover_extensions(
    prefix='butterfly_',
    skip=SKIP_AUTO_IMPORT,
    search_paths=None,
    use_metadata_fallback=None,
):
    """Auto-discover and import single-underscore ``butterfly_<ext>`` packages.

    Follows the LBT Core SDK convention:
        - Primary discovery uses ``pkgutil.iter_modules()`` for single-underscore
          top-level ``butterfly_<ext>`` packages (multi-underscore packages such as
          ``butterfly_grasshopper_core`` are skipped).
        - Secondary fallback (enabled automatically when ``search_paths is None``)
          scans ``importlib.metadata.distributions()`` so PEP 660 ``pip install -e``
          editable installs are also auto-discovered cleanly.
        - ``butterfly_schema`` (and ``butterfly_grasshopper``) are skipped to keep
          ``butterfly-core`` free of Pydantic and CAD runtime imports.
        - If an extension defines ``butterfly_<ext>._extend_butterfly``, it is
          ensured to be imported after the package itself.

    Args:
        prefix: Package name prefix (default ``'butterfly_'``).
        skip: Collection of package names to exclude from auto-discovery.
        search_paths: Optional iterable of filesystem paths passed to
            ``pkgutil.iter_modules(search_paths)`` (defaults to ``sys.path``).
        use_metadata_fallback: Optional bool controlling the ``importlib.metadata``
            fallback. Defaults to ``True`` when ``search_paths is None`` else ``False``.

    Returns:
        Dict mapping discovered package name to imported module object.
    """
    skip_set = set(skip) if skip is not None else set()
    if use_metadata_fallback is None:
        use_metadata_fallback = search_paths is None

    candidate_names = []
    seen = set()

    # 1. Primary LBT convention: pkgutil.iter_modules()
    for _finder, name, _ispkg in pkgutil.iter_modules(search_paths):
        if name not in seen and _is_candidate_extension(name, prefix, skip_set):
            seen.add(name)
            candidate_names.append(name)

    # 2. PEP 660 editable-install fallback: importlib.metadata.distributions()
    if use_metadata_fallback:
        for name in _iter_metadata_extension_names(prefix, skip_set):
            if name not in seen:
                seen.add(name)
                candidate_names.append(name)

    discovered = {}
    for name in candidate_names:
        try:
            mod = importlib.import_module(name)
            ext_hook = '{}._extend_butterfly'.format(name)
            if ext_hook not in sys.modules:
                try:
                    importlib.import_module(ext_hook)
                except ImportError as exc:
                    if getattr(exc, 'name', None) not in (ext_hook, None):
                        raise
            discovered[name] = mod
        except Exception:
            _logger.exception('Failed to import Butterfly extension "{}"!'.format(name))
        else:
            _logger.info('Successfully imported Butterfly extension: {}'.format(name))
    return discovered


def model_extension_dicts(data, extension_key, surface_ext_dicts, zone_ext_dicts):
    """Extract aligned extension property dicts from a serialized Model dictionary.

    Args:
        data: Serialized Model dict.
        extension_key: Extension property key (e.g. ``'openfoam'``, ``'umcf'``).
        surface_ext_dicts: Output list populated in order of ``data['surfaces']``.
        zone_ext_dicts: Output list populated in order of ``data['zones']``.

    Returns:
        Tuple ``(surface_ext_dicts, zone_ext_dicts)``.
    """
    if data.get('type') != 'Model':
        raise ValueError('Expected Model dictionary. Got {!r}.'.format(data.get('type')))
    if data.get('surfaces'):
        surface_extension_dicts(data['surfaces'], extension_key, surface_ext_dicts)
    if data.get('zones'):
        zone_extension_dicts(data['zones'], extension_key, zone_ext_dicts)
    return surface_ext_dicts, zone_ext_dicts


def surface_extension_dicts(surface_list, extension_key, surface_ext_dicts):
    """Extract extension dicts for a list of serialized BoundarySurface dicts."""
    for surf_dict in surface_list:
        props = surf_dict.get('properties') or {}
        surface_ext_dicts.append(props.get(extension_key))
    return surface_ext_dicts


def zone_extension_dicts(zone_list, extension_key, zone_ext_dicts):
    """Extract extension dicts for a list of serialized Zone dicts."""
    for zone_dict in zone_list:
        props = zone_dict.get('properties') or {}
        zone_ext_dicts.append(props.get(extension_key))
    return zone_ext_dicts
