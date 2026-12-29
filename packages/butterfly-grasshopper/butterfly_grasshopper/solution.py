# coding: utf-8
"""In-memory Grasshopper Solution handoff object and PostProcess input resolver.

Restores the single-wire ``solution -> _case_dir`` workflow from legacy Butterfly
while preserving full backward compatibility with ``case_dir (str) + model_`` and
strict IronPython 2.7 / CPython 3 dual compatibility with zero extra disk files
or third-party dependencies.
"""
from __future__ import absolute_import

import os

from butterfly.probe import (
    CuttingPlane,
    IsoSurface,
    PatchSample,
    PostProcessSettings,
    ProbeCloud,
    StreamLines,
)
from butterfly.typing import is_text


class ButterflySolution(object):
    """Lightweight in-memory handle for a completed solver run.

    Carries a frozen duplicate of the Model snapshot from that solver execution
    along with ``case_dir``, ``distro``, and ``stage`` so ``BF Run PostProcess``
    can run from a single wire into ``_case_dir``.

    Note:
        Presence of a ``ButterflySolution`` means the solver executed and exited
        with code 0 (including clean ``[W] Write Now`` early stops); it does NOT
        claim numerical convergence.
    """

    __slots__ = (
        '_case_dir',
        '_model',
        '_distro',
        '_stage',
        '_solver',
        '_dialect',
        '_early_stopped',
        '_early_stop_time',
        '_regions',
        '_final_residuals',
        '_result_time',
    )

    def __init__(
        self,
        case_dir,
        model,
        distro='Ubuntu-24.04',
        stage=True,
        solver=None,
        dialect=None,
        early_stopped=False,
        early_stop_time=None,
        regions=None,
        final_residuals=None,
        result_time=None,
    ):
        if not is_text(case_dir) or not case_dir.strip():
            raise ValueError('ButterflySolution requires a non-empty case_dir path string.')
        if model is None:
            raise ValueError('ButterflySolution requires a Butterfly Model snapshot.')

        self._case_dir = case_dir.strip()
        self._result_time = str(result_time).strip() if result_time is not None else None
        self._model = model.duplicate() if hasattr(model, 'duplicate') else model
        self._distro = (
            str(distro).strip()
            if (distro is not None and str(distro).strip())
            else 'Ubuntu-24.04'
        )
        self._stage = True if stage is None else bool(stage)
        self._solver = str(solver).strip() if (solver is not None and str(solver).strip()) else None
        inferred_dialect = getattr(getattr(self._model, 'solver_settings', None), 'dialect', None)
        self._dialect = (
            str(dialect).strip()
            if (dialect is not None and str(dialect).strip())
            else (str(inferred_dialect).strip() if inferred_dialect else None)
        )
        self._early_stopped = bool(early_stopped)
        self._early_stop_time = None if early_stop_time is None else float(early_stop_time)
        self._regions = tuple(str(r) for r in regions if r) if regions else ()
        if isinstance(final_residuals, dict):
            self._final_residuals = dict(final_residuals)
        else:
            self._final_residuals = {}

    @property
    def type(self):
        """Get the object type name ('ButterflySolution')."""
        return 'ButterflySolution'

    @property
    def case_dir(self):
        """Get the OpenFOAM case directory path."""
        return self._case_dir

    @property
    def model(self):
        """Get the frozen Butterfly Model snapshot for this run."""
        return self._model

    @property
    def distro(self):
        """Get the WSL2 Linux distribution name used for the run."""
        return self._distro

    @property
    def stage(self):
        """Get a boolean indicating whether WSL2 ext4 staging was used."""
        return self._stage

    @property
    def solver(self):
        """Get the OpenFOAM solver name used for the run."""
        return self._solver

    @property
    def dialect(self):
        """Get the OpenFOAM syntax dialect used for the run."""
        return self._dialect

    @property
    def early_stopped(self):
        """Get a boolean indicating whether the run stopped via Write Now."""
        return self._early_stopped

    @property
    def early_stop_time(self):
        """Get the simulation time or iteration when early stop occurred."""
        return self._early_stop_time

    @property
    def regions(self):
        """Get a tuple of region names for multi-region runs."""
        return self._regions

    @property
    def final_residuals(self):
        """Get a copy of the final field residuals dictionary."""
        return dict(self._final_residuals)

    @property
    def result_time(self):
        """Directory selected from this solve, independent of older time folders."""
        return self._result_time

    def duplicate(self):
        """Return a shallow-metadata copy with an independent Model snapshot."""
        return ButterflySolution(
            case_dir=self._case_dir,
            model=self._model,
            distro=self._distro,
            stage=self._stage,
            solver=self._solver,
            dialect=self._dialect,
            early_stopped=self._early_stopped,
            early_stop_time=self._early_stop_time,
            regions=self._regions,
            final_residuals=self._final_residuals,
            result_time=self._result_time,
        )

    def ToString(self):
        """Overwrite .NET ToString."""
        return self.__repr__()

    def __repr__(self):
        model_id = getattr(self._model, 'identifier', 'unnamed')
        parts = ['model={!r}'.format(model_id)]
        if self._solver:
            parts.append('solver={!r}'.format(self._solver))
        if self._regions:
            parts.append('regions={}'.format(list(self._regions)))
        if self._early_stopped:
            parts.append('early_stopped=True')
        if self._result_time:
            parts.append('result_time={!r}'.format(self._result_time))
        parts.append('distro={!r}'.format(self._distro))
        parts.append('stage={}'.format(self._stage))
        parts.append('case_dir={!r}'.format(self._case_dir))
        return 'ButterflySolution({})'.format(', '.join(parts))


def is_solution(obj):
    """Return True if *obj* is a ButterflySolution (safe across IronPython reloads)."""
    if isinstance(obj, ButterflySolution):
        return True
    return (
        getattr(obj, 'type', None) == 'ButterflySolution'
        and is_text(getattr(obj, 'case_dir', None))
        and getattr(obj, 'model', None) is not None
    )


def solver_completed_for_solution(returncode, payload):
    """Return True ONLY when a solver executed and completed cleanly (exit code 0).

    Returns False for non-zero exits, ``payload['ok'] == False``, aborted runs,
    and any pre-solver stage stop (meshing, potentialFoam, decomposePar, calcLAI,
    solarRayTracingGen). Does NOT equate exit code 0 with numerical convergence.
    """
    if returncode != 0:
        return False
    data = payload if isinstance(payload, dict) else {}
    if not bool(data.get('ok', True)):
        return False
    if bool(data.get('stage_stopped', False)) or bool(data.get('stopped_after_stage')):
        return False
    if bool(data.get('aborted', False)):
        return False
    if data.get('solver_executed') is False or data.get('solver_ran') is False:
        return False
    return True


def build_solution(
    case_dir,
    model,
    distro,
    stage=True,
    solver=None,
    dialect=None,
    payload=None,
    regions=None,
):
    """Construct a :class:`ButterflySolution` from a completed solver run."""
    data = payload if isinstance(payload, dict) else {}
    final_res = data.get('final_residuals')
    if not isinstance(final_res, dict):
        final_res = {}
    eff_regions = regions if regions is not None else data.get('regions')
    return ButterflySolution(
        case_dir=case_dir,
        model=model,
        distro=distro,
        stage=stage,
        solver=solver,
        dialect=dialect,
        early_stopped=bool(data.get('early_stopped', False)),
        early_stop_time=data.get('early_stop_time'),
        regions=eff_regions,
        final_residuals=final_res,
        result_time=data.get('result_time'),
    )


def _make_error(headline, cause, next_steps):
    return {
        'headline': headline,
        'cause': cause,
        'next_steps': list(next_steps),
    }


def format_conflict_report(component_name, err_info):
    """Format a structured ``(short_warning, multiline_report)`` for input conflicts."""
    headline = err_info['headline']
    cause = err_info['cause']
    next_steps = err_info.get('next_steps') or []
    short_warn = '{}: {}'.format(component_name, headline)
    lines = [
        '[ERROR] {}: {}'.format(component_name, headline),
        'Cause: {}'.format(cause),
    ]
    if next_steps:
        lines.append('Next Steps:')
        for idx, step in enumerate(next_steps, 1):
            lines.append('  {}. {}'.format(idx, step))
    return short_warn, '\n'.join(lines)


def _saved_case_model(path):
    """Read one unambiguous solver snapshot, excluding generated post-process copies."""
    from butterfly.model import Model
    if not os.path.isdir(path):
        return None
    files = sorted(n for n in os.listdir(path) if n.lower().endswith('.bfjson')
                   and not n.lower().endswith('_post.bfjson') and os.path.isfile(os.path.join(path, n)))
    if len(files) > 1:
        raise ValueError('Multiple BFJSON files in case: {}.'.format(', '.join(files)))
    return Model.from_bfjson(os.path.join(path, files[0])) if files else None


def resolve_postprocess_inputs(
    case_or_solution, model_input=None, distro_input=None, stage_input=None,
    region_input=None, default_distro='Ubuntu-24.04',
):
    """Resolve one case, validate explicit overrides and isolate the sampling model."""
    sol = case_or_solution if is_solution(case_or_solution) else None
    region = str(region_input).strip() if region_input is not None else ''
    distro = str(distro_input).strip() if distro_input is not None else ''
    case = sol.case_dir if sol else case_or_solution
    result = {
        'ok': False, 'source': 'solution' if sol else 'case_dir',
        'case_dir': case.strip() if is_text(case) else None,
        'model': None, 'solution': sol, 'dialect': None, 'region': region or None,
        'distro': sol.distro if sol else (distro or default_distro),
        'stage': sol.stage if sol else (True if stage_input is None else bool(stage_input)),
        'missing_model': False, 'error': None,
    }

    def fail(headline, cause, action):
        result['error'] = _make_error(headline, cause, [action])
        return result

    if not result['case_dir']:
        return fail('Invalid _case_dir input.', 'A solved case is required.',
                    'Connect a solution or an existing case directory.')
    if region and (region in ('.', '..') or any(ch in region for ch in ('/', '\\', ':'))):
        return fail('Invalid region_ name.', 'Region must be a single mesh name.',
                    'Specify the region name, for example air.')
    if sol:
        if model_input is not None:
            return fail('Conflicting model inputs.', 'The solution already carries its model.',
                        'Disconnect model_ or use a directory path instead of solution.')
        if distro and distro != sol.distro:
            return fail('Conflicting _distro_ input.', 'The solution uses {}.'.format(sol.distro),
                        'Leave _distro_ empty to inherit the solved environment.')
        if stage_input is not None and bool(stage_input) != sol.stage:
            return fail('Conflicting _stage_ input.', 'The solution uses stage={}.'.format(sol.stage),
                        'Leave _stage_ empty to inherit the solved environment.')
        regions = getattr(sol, 'regions', ())
        if region and regions and region not in regions:
            return fail('Unknown region_: {}.'.format(region), 'This region is absent.',
                        'Choose one of: {}.'.format(', '.join(regions)))
        model_input = sol.model
    elif model_input is None:
        try:
            model_input = _saved_case_model(result['case_dir'])
        except Exception as exc:
            return fail('Cannot load the saved model.', str(exc),
                        'Connect model_ explicitly to select the correct model.')
        if model_input is None:
            result['missing_model'] = True
            return fail('Missing model_.', 'The directory contains no original BFJSON model.',
                        'Connect a solution or pass the matching model_.')

    if not hasattr(model_input, 'duplicate') or not hasattr(model_input, 'post_process'):
        return fail('Invalid model_ input.', 'A Butterfly Model is required.',
                    'Connect a model from BF Model or a recipe.')
    result['model'] = model_input.duplicate()
    result['dialect'] = (getattr(sol, 'dialect', None) or
                         getattr(model_input.solver_settings, 'dialect', None) or
                         'foundation_v13')
    result['ok'] = True
    return result


def _find_duplicate_ids(items):
    seen = set()
    dups = []
    for item in items:
        ident = str(item.identifier)
        if ident in seen and ident not in dups:
            dups.append(ident)
        seen.add(ident)
    return dups


def apply_independent_samplers(model, samplers_input):
    """Apply independent ``samplers_`` to a duplicated Model, replacing model.post_process.

    When ``samplers_input`` contains one or more non-None samplers, ``model.post_process``
    is replaced cleanly with ONLY those samplers (preserving ``set_format`` and
    ``surface_format``) so post-processing can switch to independent samplers without
    mutating the solver's model snapshot or re-running the solver.

    Returns:
        Tuple ``(model, used_independent_samplers, err_info_or_None)``.
    """
    if samplers_input is None:
        raw_items = []
    elif isinstance(samplers_input, (list, tuple)):
        raw_items = [item for item in samplers_input if item is not None]
    else:
        raw_items = [samplers_input]

    if not raw_items:
        return model, False, None

    clouds = []
    planes = []
    isos = []
    patches = []
    streams = []
    invalid_types = []

    for item in raw_items:
        if isinstance(item, ProbeCloud):
            clouds.append(item.duplicate())
        elif isinstance(item, CuttingPlane):
            planes.append(item.duplicate())
        elif isinstance(item, IsoSurface):
            isos.append(item.duplicate())
        elif isinstance(item, PatchSample):
            patches.append(item.duplicate())
        elif isinstance(item, StreamLines):
            streams.append(item.duplicate())
        elif isinstance(item, PostProcessSettings):
            clouds.extend(c.duplicate() for c in item.probe_clouds)
            planes.extend(p.duplicate() for p in item.cutting_planes)
            isos.extend(i.duplicate() for i in item.iso_surfaces)
            patches.extend(p.duplicate() for p in item.patch_samples)
            streams.extend(s.duplicate() for s in item.stream_lines)
        else:
            tname = type(item).__name__
            if tname not in invalid_types:
                invalid_types.append(tname)

    if invalid_types:
        return model, True, _make_error(
            'Unsupported object type(s) in samplers_: {}.'.format(', '.join(invalid_types)),
            'samplers_ accepts ProbeCloud, CuttingPlane, IsoSurface, PatchSample, StreamLines, or PostProcessSettings.',
            [
                'Connect outputs from BF Post Probe Grid or BF Cutting Plane to samplers_.',
            ],
        )

    dup_clouds = _find_duplicate_ids(clouds)
    if dup_clouds:
        return model, True, _make_error(
            'Conflicting duplicate ProbeCloud identifier(s) in samplers_: {}.'.format(', '.join(dup_clouds)),
            'Multiple ProbeCloud samplers share the same identifier and would overwrite each other during foamPostProcess.',
            [
                'Assign distinct _name_ values on each BF Post Probe Grid connected to samplers_.',
            ],
        )

    dup_surfs = _find_duplicate_ids(planes + isos + patches)
    if dup_surfs:
        return model, True, _make_error(
            'Conflicting duplicate surface sampler identifier(s) in samplers_: {}.'.format(', '.join(dup_surfs)),
            'CuttingPlane, IsoSurface, and PatchSample share the same OpenFOAM surface namespace and require unique identifiers.',
            [
                'Assign distinct _name_ values on each BF Cutting Plane / surface sampler connected to samplers_.',
            ],
        )

    dup_streams = _find_duplicate_ids(streams)
    if dup_streams:
        return model, True, _make_error(
            'Conflicting duplicate StreamLines identifier(s) in samplers_: {}.'.format(', '.join(dup_streams)),
            'Multiple StreamLines samplers share the same identifier and would overwrite each other during foamPostProcess.',
            [
                'Assign distinct _name_ values on each StreamLines sampler connected to samplers_.',
            ],
        )

    old_pp = getattr(model, 'post_process', None)
    set_fmt = getattr(old_pp, 'set_format', 'csv') if old_pp is not None else 'csv'
    surf_fmt = getattr(old_pp, 'surface_format', 'vtk') if old_pp is not None else 'vtk'
    model.post_process = PostProcessSettings(
        probe_clouds=clouds,
        cutting_planes=planes,
        iso_surfaces=isos,
        patch_samples=patches,
        stream_lines=streams,
        set_format=set_fmt,
        surface_format=surf_fmt,
    )
    return model, True, None


def count_probe_valid_points(probe_result):
    """Accurately count valid (in-domain, non-NaN/non-None) points on a ProbeResult.

    Uses ``ProbeResult.valid_mask(field_name)`` instead of the nonexistent
    ``out_of_domain_indices`` attribute so out-of-domain points are never
    misreported as valid.

    Returns:
        Tuple ``(n_valid, n_total, per_field_counts)`` where ``per_field_counts``
        is a sorted list of ``(field_name, valid_count)`` pairs.
    """
    n_total = len(probe_result.points)
    field_names = sorted(probe_result.fields.keys())
    if n_total == 0 or not field_names:
        return 0, n_total, [(fn, 0) for fn in field_names]

    masks = []
    per_field = []
    for fname in field_names:
        mask = probe_result.valid_mask(fname)
        masks.append(mask)
        per_field.append((fname, sum(1 for flag in mask if flag)))

    n_valid = sum(1 for idx in range(n_total) if any(m[idx] for m in masks))
    return n_valid, n_total, per_field


def format_probe_summary_line(cloud_name, probe_result):
    """Format a concise per-ProbeCloud valid-point report line."""
    n_valid, n_total, per_field = count_probe_valid_points(probe_result)
    if not per_field:
        flds = ''
    elif len(set(cnt for _, cnt in per_field)) > 1:
        flds = ', '.join('{}({}/{})'.format(fn, cnt, n_total) for fn, cnt in per_field)
    else:
        flds = ', '.join(fn for fn, _ in per_field)
    return 'ProbeCloud "{}": {}/{} valid pts | fields=[{}]'.format(
        cloud_name, n_valid, n_total, flds
    )


__all__ = [
    'ButterflySolution',
    'is_solution',
    'solver_completed_for_solution',
    'build_solution',
    'format_conflict_report',
    'resolve_postprocess_inputs',
    'apply_independent_samplers',
    'count_probe_valid_points',
    'format_probe_summary_line',
]
