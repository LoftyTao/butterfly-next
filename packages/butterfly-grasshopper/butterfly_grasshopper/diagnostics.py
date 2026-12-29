# coding: utf-8
"""Actionable, human-readable Grasshopper report & error diagnostics for Butterfly-Next.

Provides IronPython 2.7 and CPython 3 dual-compatible formatters that turn idle
states, missing inputs, modeling issues, and WSL2 / OpenFOAM / Schema CLI errors
into concise Grasshopper orange-bubble warnings plus structured multi-line guides
for the ``report`` output panel.
"""
from __future__ import absolute_import, print_function

import re

from butterfly.typing import is_text
from butterfly_grasshopper.bridge import ButterflyCLIError, decode_subprocess_output


_PATCH_RE = re.compile(r'Cannot find patchField entry for\s+([^\s\'"`]+)', re.IGNORECASE)
_UMCF_PATCH_RE = re.compile(r'references missing patch\s+([^\s\'"`]+)', re.IGNORECASE)
_MISSING_FILE_RE = re.compile(r'Cannot find file\s+"([^"]+)"', re.IGNORECASE)
_CMD_NOT_FOUND_RE = re.compile(r'([A-Za-z0-9_./-]+):\s*command not found', re.IGNORECASE)


def _safe_text(val):
    """Convert any text, bytes, or exception into a clean Unicode string safely."""
    if val is None:
        return u''
    if isinstance(val, bytes):
        return decode_subprocess_output(val)
    if is_text(val):
        return val.replace(u'\x00', u'').lstrip(u'\ufeff')
    try:
        return u'{}'.format(val)
    except Exception:
        try:
            return decode_subprocess_output(str(val))
        except Exception:
            return repr(val)


def _extract_error_parts(exc_or_msg):
    """Extract ``(returncode, raw_text, command_str)`` from Exception, CLI dict, or text."""
    if isinstance(exc_or_msg, ButterflyCLIError):
        cmd_str = u' '.join(_safe_text(c) for c in exc_or_msg.command)
        body = _safe_text(exc_or_msg.stderr).strip() or _safe_text(exc_or_msg.stdout).strip()
        if not body:
            body = _safe_text(exc_or_msg)
        return exc_or_msg.returncode, body, cmd_str

    if isinstance(exc_or_msg, dict):
        rc = exc_or_msg.get('returncode')
        cmd_val = exc_or_msg.get('command') or []
        if isinstance(cmd_val, (list, tuple)):
            cmd_str = u' '.join(_safe_text(c) for c in cmd_val)
        else:
            cmd_str = _safe_text(cmd_val)
        stderr_txt = _safe_text(exc_or_msg.get('stderr')).strip()
        stdout_txt = _safe_text(exc_or_msg.get('stdout')).strip()
        body = stderr_txt if stderr_txt else stdout_txt
        return rc, body, cmd_str

    if isinstance(exc_or_msg, BaseException):
        return None, _safe_text(exc_or_msg), u''

    return None, _safe_text(exc_or_msg), u''


def _clean_detail_lines(raw_text, max_lines=8):
    """Strip noisy Python tracebacks and mojibake lines to surface the root error."""
    if not raw_text:
        return []
    lines = []
    skip_next_code_line = False
    for raw_ln in raw_text.splitlines():
        ln = raw_ln.replace(u'\x00', u'').strip()
        if not ln:
            continue
        # Drop pure replacement-char mojibake lines
        bad_count = ln.count(u'\ufffd')
        if bad_count > 0 and (float(bad_count) / float(len(ln))) > 0.25:
            continue
        # Strip noisy Python stack frames & readerthread crashes
        if ln.startswith(u'Traceback (most recent call last):'):
            continue
        if ln.startswith(u'Exception in thread ') and u'_readerthread' in ln:
            continue
        if ln.startswith(u'File "') and u', line ' in ln:
            skip_next_code_line = True
            continue
        if skip_next_code_line:
            skip_next_code_line = False
            # Keep actual Error: / FOAM FATAL lines if not an indented source snippet
            if not (u'Error:' in ln or u'FOAM FATAL' in ln or u'[' in ln):
                continue
        if ln.startswith(u'Butterfly CLI exited with code '):
            continue
        if ln == u'--- output tail ---':
            continue
        lines.append(ln)

    if not lines:
        return []

    # Prefer FOAM FATAL / Error lines if present
    for idx, ln in enumerate(lines):
        if u'FOAM FATAL' in ln:
            return lines[idx : idx + max_lines]

    return lines[-max_lines:]


def _build_structured_report(tag, component_name, headline, cause, next_steps, details=None):
    """Assemble a crisp, multi-line report block for Grasshopper's ``report`` output."""
    out = [
        u'[{}] {}: {}'.format(tag, component_name, headline),
        u'Cause: {}'.format(cause),
    ]
    if next_steps:
        out.append(u'Next Steps:')
        for i, step in enumerate(next_steps, 1):
            out.append(u'  {}. {}'.format(i, step))
    if details:
        detail_list = details if isinstance(details, (list, tuple)) else [details]
        cleaned = [_safe_text(d).strip() for d in detail_list if _safe_text(d).strip()]
        if cleaned:
            out.append(u'Details:')
            for d in cleaned[:8]:
                out.append(u'  {}'.format(d))
    return u'\n'.join(out)


def format_idle_report(component_name, action_hint, ready_summary=None):
    """Format a clear ``[READY / IDLE]`` report explaining which toggle to flip.

    Args:
        component_name: Display name of the Grasshopper component (e.g. ``'BF Run Mesh'``).
        action_hint: Explicit toggle instruction (e.g. ``'Set _write = True to export ...'``).
        ready_summary: Optional summary of connected/configured inputs ready to run.

    Returns:
        Multi-line string suitable for printing to the ``report`` output.
    """
    lines = [u'[READY / IDLE] {}'.format(_safe_text(component_name))]
    if ready_summary:
        if isinstance(ready_summary, (list, tuple)):
            for item in ready_summary:
                txt = _safe_text(item).strip()
                if txt:
                    lines.append(u'  - {}'.format(txt))
        else:
            lines.append(u'Status: {}'.format(_safe_text(ready_summary)))
    lines.append(u'Action: {}'.format(_safe_text(action_hint)))
    return u'\n'.join(lines)


def format_waiting_report(component_name, missing_inputs, upstream_hint):
    """Format a clear ``[WAITING]`` report naming missing inputs and upstream sources.

    Args:
        component_name: Display name of the Grasshopper component.
        missing_inputs: Sequence (or single name) of missing input port/file names.
        upstream_hint: Clear explanation of which upstream component/output to connect.

    Returns:
        Multi-line string suitable for printing to the ``report`` output.
    """
    if is_text(missing_inputs) or isinstance(missing_inputs, bytes):
        missing_str = _safe_text(missing_inputs)
    else:
        missing_str = u', '.join(_safe_text(m) for m in (missing_inputs or []) if m)
    if not missing_str:
        missing_str = u'required inputs'
    lines = [
        u'[WAITING] {}: Missing {}.'.format(_safe_text(component_name), missing_str),
        u'Next Step: {}'.format(_safe_text(upstream_hint)),
    ]
    return u'\n'.join(lines)


def format_success_report(component_name, summary_lines, next_step=None):
    """Format a clear ``[OK]`` completion summary with an optional next-step pointer."""
    lines = [u'[OK] {}'.format(_safe_text(component_name))]
    if is_text(summary_lines) or isinstance(summary_lines, bytes):
        lines.append(u'  {}'.format(_safe_text(summary_lines)))
    else:
        for item in (summary_lines or []):
            txt = _safe_text(item).strip()
            if txt:
                lines.append(u'  {}'.format(txt))
    if next_step:
        lines.append(u'Next Step: {}'.format(_safe_text(next_step)))
    return u'\n'.join(lines)


def format_warning_report(component_name, headline, cause, next_steps, details=None):
    """Format a non-fatal ``[WARNING]`` pair ``(short_bubble_warning, detailed_report)``."""
    short_warn = u'{}: {}'.format(_safe_text(component_name), _safe_text(headline))
    report = _build_structured_report(
        u'WARNING',
        _safe_text(component_name),
        _safe_text(headline),
        _safe_text(cause),
        next_steps,
        details=details,
    )
    return short_warn, report


def format_cli_error_report(component_name, exc_or_msg, distro='Ubuntu-24.04', context=None):
    """Classify a CLI/runtime failure into ``(short_warning, detailed_multiline_report)``.

    Covers 8 concrete user-facing scenarios:
        1. WSL2 Launcher / Service / Distro Failure (4294967295, Wsl/, 0x800, not running)
        2. OpenFOAM Not Found / Environment (rc=127, command not found, bashrc)
        3. OpenFOAM / UMCF Patch & Boundary Field Mismatch
        4. Meshing / Geometry Failure (snappyHexMesh, locationInMesh, blockMesh, checkMesh)
        5. Solver Divergence / Numerical Blow-up (SIGFPE, NaN, continuity errors)
        6. Missing File / Path Error (.bfjson, .sql, .ill/.res, .epw, postProcessing)
        7. Schema Validation Failure (ValidationError, extra_forbidden)
        8. Generic fallback (clean root error without raw Python stack trace)

    Args:
        component_name: Display name of the Grasshopper component.
        exc_or_msg: ``ButterflyCLIError``, any ``Exception``, CLI result dict, or string.
        distro: Configured WSL2 distribution name (default ``'Ubuntu-24.04'``).
        context: Optional short phase label (e.g. ``'meshing'``, ``'solver'``, ``'postprocess'``).

    Returns:
        Tuple ``(short_warning_for_bubble, detailed_multiline_report)``.
    """
    comp = _safe_text(component_name)
    eff_distro = _safe_text(distro) if distro else u'Ubuntu-24.04'
    ctx = _safe_text(context).strip() if context else u''

    rc, raw_text, cmd_str = _extract_error_parts(exc_or_msg)
    combined = u'{}\n{}'.format(raw_text, cmd_str).strip()
    low = combined.lower()
    details = _clean_detail_lines(raw_text)

    # ------------------------------------------------------------------
    # Scenario 1: WSL2 Launcher / Service / Missing Distro Failure
    # ------------------------------------------------------------------
    wsl_missing_markers = (
        u'wsl2 distro not found',
        u'there is no distribution with the supplied name',
        u'distribution not found',
        u'wsl_e_distro_not_found',
        u'has no installed distributions',
        u'\u4e0d\u5b58\u5728\u5177\u6709\u6240\u63d0\u4f9b\u540d\u79f0\u7684\u5206\u53d1',
        u'\u6ca1\u6709\u5177\u6709\u6240\u63d0\u4f9b\u540d\u79f0\u7684\u5206\u53d1',
        u'\u6ca1\u6709\u5df2\u5b89\u88c5\u7684\u5206\u53d1',
        u'\u627e\u4e0d\u5230\u6307\u5b9a\u7684\u5206\u53d1',
    )
    wsl_oom_markers = (
        u'wsl2 insufficient resources',
        u'error_no_system_resources',
        u'e_outofmemory',
        u'insufficient system resources',
        u'\u7cfb\u7edf\u8d44\u6e90\u4e0d\u8db3',
        u'\u5185\u5b58\u4e0d\u8db3',
    )
    wsl_launcher_markers = (
        u'wsl2 launcher error',
        u'wsl2 timeout',
        u'wslregisterdistribution',
        u'wsl failed',
        u'wsl2 failed',
        u'4294967295',
        u'wsl/service',
        u'wsl/callmsi',
        u'0x800',
        u'hcs_e_',
        u'e_unexpected',
        u'not running',
        u'catastrophic failure',
        u'failed to invoke wsl.exe',
        u'\u707e\u96be\u6027\u6545\u969c',
        u'\u65e0\u6cd5\u542f\u52a8',
        u'\u865a\u62df\u78c1\u76d8',
    )
    is_wsl_missing = any(m in low or m in combined for m in wsl_missing_markers)
    is_wsl_oom = any(m in low or m in combined for m in wsl_oom_markers)
    is_wsl_launcher = (
        is_wsl_missing
        or is_wsl_oom
        or rc in (4294967295, -1)
        or any(m in low or m in combined for m in wsl_launcher_markers)
    )
    if is_wsl_launcher:
        if is_wsl_missing:
            headline = u'WSL2 distro "{}" was not found.'.format(eff_distro)
            short_warn = u'{}: WSL2 distro "{}" not found. Check _distro_ and run "wsl --list --verbose".'.format(
                comp, eff_distro
            )
            cause = u'WSL2 cannot find distribution "{}". It may not be installed or uses a different name.'.format(
                eff_distro
            )
            steps = [
                u'In PowerShell, list installed distros and state: wsl --list --verbose',
                u'Update _distro_ to match an installed OpenFOAM distro name (e.g. Ubuntu-24.04).',
                u'Verify distro launch directly: wsl -d <your-distro> -- echo ok',
            ]
        elif is_wsl_oom:
            headline = u'Windows has insufficient RAM/resources to start WSL2 "{}".'.format(eff_distro)
            short_warn = u'{}: Insufficient Windows RAM to start WSL2 VM (free RAM / set .wslconfig memory=4GB / wsl --shutdown).'.format(comp)
            cause = u'Windows Hyper-V/HCS rejected starting the WSL2 VM due to low available RAM (ERROR_NO_SYSTEM_RESOURCES).'
            steps = [
                u'Close unused memory-heavy Windows apps and reset WSL2 in PowerShell: wsl --shutdown',
                u'Cap WSL2 memory in %USERPROFILE%\\.wslconfig ([wsl2] memory=4GB), then run: wsl --shutdown',
                u'Test launching WSL2 directly: wsl -d {} -- echo ok'.format(eff_distro),
                u'Verify installed distros and state: wsl --list --verbose',
            ]
        else:
            headline = u'WSL2 launcher/service failed while invoking "{}".'.format(eff_distro)
            short_warn = u'{}: WSL2 failed (check report for wsl --list / wsl --shutdown steps).'.format(comp)
            cause = u'Windows Subsystem for Linux (wsl.exe) failed to start or talk to WSL2 distro "{}".'.format(
                eff_distro
            )
            steps = [
                u'In PowerShell, list installed distros and state: wsl --list --verbose',
                u'Verify distro launch directly: wsl -d {} -- echo ok'.format(eff_distro),
                u'If WSL2 is stuck or crashed, reset the VM: wsl --shutdown (then retry step 2).',
                u'Check that _distro_ matches your installed OpenFOAM distro name (e.g. Ubuntu-24.04).',
                u'If Linux $HOME staging fails, try setting _stage_ = False (--no-stage).',
            ]
        return short_warn, _build_structured_report(u'ERROR', comp, headline, cause, steps, details=details)

    # ------------------------------------------------------------------
    # Scenario 2: OpenFOAM Not Found / Environment / bashrc
    # ------------------------------------------------------------------
    if (
        rc == 127
        or u'openfoam env error' in low
        or u'command not found' in low
        or (u'bashrc' in low and (u'not found' in low or u'no such file' in low or u'not detected' in low))
    ):
        cmd_m = _CMD_NOT_FOUND_RE.search(raw_text)
        missing_cmd = cmd_m.group(1) if cmd_m else u'OpenFOAM binary'
        headline = u'OpenFOAM environment/command not found ({}) in WSL2 "{}".'.format(missing_cmd, eff_distro)
        short_warn = u'{}: OpenFOAM command not found in "{}". Run BF Check WSL Env.'.format(comp, eff_distro)
        cause = u'OpenFOAM bashrc (e.g. /opt/openfoam13/etc/bashrc) was not sourced or the solver/tool is not installed.'
        steps = [
            u'Run "BF Check WSL Env" with _check = True to verify OpenFOAM & UMCF installation.',
            u'Verify bashrc in PowerShell: wsl -d {} -- ls -l /opt/openfoam13/etc/bashrc'.format(eff_distro),
            u'Check _bashrc_ and model dialect (foundation_v13 vs esi_v2412) match your installed OpenFOAM.',
        ]
        return short_warn, _build_structured_report(u'ERROR', comp, headline, cause, steps, details=details)

    # ------------------------------------------------------------------
    # Scenario 3: OpenFOAM / UMCF Patch & Boundary Field Mismatch
    # ------------------------------------------------------------------
    if (
        u'cannot find patchfield entry' in low
        or u'openfoam patch mismatch' in low
        or u'umcf patch mismatch' in low
        or u'vegetationproperties references missing patch' in low
        or u'references missing patch' in low
    ):
        pm = _PATCH_RE.search(raw_text)
        um = _UMCF_PATCH_RE.search(raw_text)
        missing_patch = pm.group(1) if pm else (um.group(1) if um else None)
        if missing_patch:
            headline = u'OpenFOAM patch/boundary mismatch: missing patch "{}".'.format(missing_patch)
            short_warn = u'{}: Missing boundary patch "{}". Inspect patch names with BF Label Faces.'.format(
                comp, missing_patch
            )
        else:
            headline = u'OpenFOAM patch/boundaryField mismatch between mesh and case dictionaries.'
            short_warn = u'{}: Patch mismatch detected. Run BF Label Faces and BF Validate Model.'.format(comp)
        cause = u'A mesh patch or UMCF surface/vegetation patch name does not match the model 0/ boundaryField entries.'
        steps = [
            u'Inspect exact patch names on the canvas with "BF Label Faces" (_attribute_ = "identifier").',
            u'Run "BF Validate Model" to check for unassigned, duplicate, or mismatched patch names.',
            u'Update patch names in "BF Set Boundary Condition" / "BF UMCF Vegetation" / "BF UMCF Surface Props", then re-write (_write = True).',
        ]
        return short_warn, _build_structured_report(u'ERROR', comp, headline, cause, steps, details=details)

    # ------------------------------------------------------------------
    # Scenario 4: Meshing / Geometry Failure
    # ------------------------------------------------------------------
    mesh_markers = (
        u'locationinmesh',
        u'meshing location error',
        u'snappyhexmesh',
        u'blockmesh',
        u'surfacecheck',
        u'checkmesh',
        u'is not inside',
        u'outside of domain',
        u'cannot find cell containing',
        u'failed 1 mesh check',
        u'mesh checks',
    )
    if any(m in low for m in mesh_markers) or ctx == u'meshing':
        is_loc_issue = (
            u'locationinmesh' in low
            or u'is not inside' in low
            or u'outside of domain' in low
            or u'cannot find cell containing' in low
        )
        if is_loc_issue:
            headline = u'Meshing failed: locationInMesh lies outside the fluid domain.'
            short_warn = u'{}: locationInMesh is outside the fluid mesh (check report).'.format(comp)
            cause = u'snappyHexMesh keep-point (loc_in_mesh_) is outside the blockMesh domain or inside a solid obstacle.'
        else:
            headline = u'OpenFOAM meshing or geometry check failed.'
            short_warn = u'{}: Meshing failed. Check locationInMesh, geometry watertightness, and _cell_size_.'.format(comp)
            cause = u'blockMesh, surfaceFeatures, snappyHexMesh, or checkMesh encountered a geometry or mesh-quality error.'
        steps = [
            u'Verify loc_in_mesh_ is strictly inside the open fluid region (wire loc_in_mesh from BF Wind Tunnel or BF Room).',
            u'Run "BF Validate Model" with _check_watertight_ = True to detect open edges or non-manifold geometry.',
            u'Adjust _cell_size_ on BF BlockMesh Settings / BF Wind Tunnel or reduce surface refinement / boundary layers.',
            u'Inspect log.blockMesh, log.snappyHexMesh, and log.checkMesh inside the case directory.',
        ]
        return short_warn, _build_structured_report(u'ERROR', comp, headline, cause, steps, details=details)

    # ------------------------------------------------------------------
    # Scenario 5: Solver Divergence / Numerical Blow-up
    # ------------------------------------------------------------------
    divergence_markers = (
        u'sigfpe',
        u'floating point',
        u'continuity errors',
        u'maximum number of iterations',
        u'solver divergence',
        u'foam sig',
        u'nan',
    )
    if any(m in low for m in divergence_markers):
        headline = u'OpenFOAM solver diverged (numerical instability / blow-up).'
        short_warn = u'{}: Solver diverged. Check BCs (BF Visualize by BC) and mesh quality (BF Run Mesh).'.format(comp)
        cause = u'Velocity, pressure, or temperature exploded (SIGFPE / NaN / excessive continuity error).'
        steps = [
            u'Inspect boundary conditions with "BF Visualize by BC" (confirm inlet velocity direction/magnitude and at least one PressureOutletBC or OpeningBC).',
            u'Audit mesh quality with "BF Run Mesh" (target max non-orthogonality < 70 deg, max skewness < 4).',
            u'Switch recipe schemes to "robust_first_order", lower relaxation factors, or enable potentialFoam initialization.',
            u'For buoyant/UMCF runs, verify realistic inlet/wall temperatures (deg C vs K) and avoid extreme heat flux spikes.',
        ]
        return short_warn, _build_structured_report(u'ERROR', comp, headline, cause, steps, details=details)

    # ------------------------------------------------------------------
    # Scenario 7 before 6: Schema Validation Failure (so schema errors never fall into generic file errors)
    # ------------------------------------------------------------------
    schema_markers = (
        u'validationerror',
        u'extra_forbidden',
        u'schema validation failed',
        u'schema error',
        u'butterfly_schema',
        u'pydantic',
    )
    if any(m in low for m in schema_markers):
        headline = u'Butterfly schema validation failed.'
        short_warn = u'{}: Schema validation error. Run BF Validate Model to inspect offending fields.'.format(comp)
        cause = u'One or more model/property fields failed strict butterfly-schema validation (invalid value or unexpected key).'
        steps = [
            u'Connect the model to "BF Validate Model" (_validate = True, _check_schema_ = True) to list every field error.',
            u'Inspect the Details lines below for the exact field path and fix the upstream component input.',
        ]
        return short_warn, _build_structured_report(u'ERROR', comp, headline, cause, steps, details=details)

    # ------------------------------------------------------------------
    # Scenario 6: Missing File / Path Error
    # ------------------------------------------------------------------
    file_markers = (
        u'openfoam missing file',
        u'cannot find file',
        u'no such file',
        u'file not found',
        u'directory not found',
        u'does not exist',
        u'postprocessing',
        u'no time directories',
        u'.bfjson',
        u'.sql',
        u'.ill',
        u'.res',
        u'.epw',
    )
    if any(m in low for m in file_markers):
        fm = _MISSING_FILE_RE.search(raw_text)
        missing_hint = fm.group(1) if fm else None
        if u'.sql' in low:
            headline = u'EnergyPlus .sql result file is missing or unreadable.'
            cause = u'The provided _sql_file path does not exist or is not a valid EnergyPlus eplusout.sql file.'
            steps = [
                u'Run an EnergyPlus simulation first (e.g. HB Model to OSM) to generate eplusout.sql.',
                u'Connect the valid eplusout.sql path to _sql_file and set _run = True.',
            ]
        elif u'.ill' in low or u'.res' in low:
            headline = u'Radiance .ill/.res irradiance file is missing or invalid.'
            cause = u'The provided _res_file path does not exist or cannot be parsed as a Radiance irradiance file.'
            steps = [
                u'Run a Honeybee-Radiance simulation to produce a .res/.ill file, OR pass a {patch_name: W/m2} dict.',
                u'Verify the file path exists on disk and contains numeric irradiance values.',
            ]
        elif u'.epw' in low:
            headline = u'Weather .epw file is missing or unreadable.'
            cause = u'The _epw_file path does not exist or is not a valid EnergyPlus Weather (.epw) file.'
            steps = [
                u'Download or locate a site .epw file (e.g. via LB Download Weather) and wire its path into _epw_file.',
            ]
        elif u'.bfjson' in low:
            headline = u'Butterfly .bfjson file is missing or unreadable.'
            cause = u'The .bfjson file path does not exist or is not valid Butterfly JSON.'
            steps = [
                u'Generate a .bfjson file first using "BF Dump BFJSON" (_dump = True).',
                u'Check that the file path is complete and readable.',
            ]
        elif u'postprocessing' in low or u'no time' in low or ctx == u'postprocess':
            headline = u'Solved OpenFOAM time step or postProcessing folder not found.'
            cause = u'The case directory has not been solved yet, or foamPostProcess produced no sampled output.'
            steps = [
                u'Run "BF Run OpenFOAM" or "BF Run UMCF" with _write = True and run_ = True first.',
                u'Connect the resulting case_dir into "BF Run PostProcess" and ensure probe points lie inside the fluid domain.',
            ]
        else:
            label = u' ({})'.format(missing_hint) if missing_hint else u''
            headline = u'Required file or case directory was not found{}.'.format(label)
            cause = u'An expected input file, OpenFOAM dictionary, or case folder is missing on disk.'
            steps = [
                u'Verify upstream components executed in order: Write (_write = True) -> Mesh -> Solve -> PostProcess.',
                u'Confirm the file or folder path exists and is accessible.',
            ]
        short_warn = u'{}: {}'.format(comp, headline)
        return short_warn, _build_structured_report(u'ERROR', comp, headline, cause, steps, details=details)

    # ------------------------------------------------------------------
    # Scenario 8: Generic fallback (clean root line, no stack noise)
    # ------------------------------------------------------------------
    root_line = details[-1] if details else (_safe_text(exc_or_msg).splitlines()[0] if _safe_text(exc_or_msg) else u'Unknown error')
    if len(root_line) > 140:
        root_line = root_line[:137] + u'...'
    headline = root_line
    short_warn = u'{}: {}'.format(comp, root_line)
    cause = u'An unexpected error occurred during {} execution.'.format(ctx if ctx else comp)
    steps = [
        u'Run "BF Check WSL Env" (_check = True) to verify WSL2 and OpenFOAM health.',
        u'Run "BF Validate Model" (_validate = True) to verify geometry, boundary conditions, and schema.',
        u'Inspect the Details below (and any log.* file inside the case folder) for the exact error.',
    ]
    return short_warn, _build_structured_report(u'ERROR', comp, headline, cause, steps, details=details)


def emit_error(component, give_warning_fn, component_name, exc_or_msg, distro='Ubuntu-24.04', context=None):
    """Format an error, display an orange GH bubble warning, and print the detailed report."""
    short_warn, report = format_cli_error_report(
        component_name,
        exc_or_msg,
        distro=distro,
        context=context,
    )
    give_warning_fn(component, short_warn)
    print(report)
    return short_warn, report


__all__ = [
    'format_idle_report',
    'format_waiting_report',
    'format_success_report',
    'format_warning_report',
    'format_cli_error_report',
    'emit_error',
]
