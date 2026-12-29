# coding: utf-8
"""IronPython 2.7 & Rhino 8 CPython 3 subprocess CLI bridge for Butterfly-Next.

Grasshopper components in Rhino 8 often run inside classic GhPython (IronPython 2.7)
so they can share live ``HB Model``, ``HB SensorGrid``, and ``LB DataCollection``
objects over Grasshopper wires. Heavy operations (Pydantic v2 schema validation,
WSL2 OpenFOAM v13 meshing/solving/postProcess, UMCF execution, EnergyPlus SQLite
extraction) run in CPython 3 via ``<python_exe> -m butterfly ...``.

This module is strictly dual-compatible with IronPython 2.7 and CPython 3.9+.
"""
from __future__ import absolute_import, print_function

import io
import json
import os
import subprocess
import sys
import tempfile
import uuid

ENV_PYTHON_VAR = 'BUTTERFLY_PYTHON_EXE'


def _workspace_python(module_file):
    folder = os.path.dirname(os.path.realpath(module_file))
    # IronPython may retain the junction path and does not load .pth files.
    # Read only the installer's path list, never execute it.
    links = os.path.join(os.path.dirname(folder), 'butterfly_next_dev.pth')
    if os.path.isfile(links):
        try:
            with io.open(links, 'r', encoding='utf-8-sig') as stream:
                for line in stream:
                    path = line.strip()
                    if os.path.isabs(path) and os.path.basename(path) == 'butterfly-grasshopper':
                        folder = os.path.join(path, 'butterfly_grasshopper')
                        break
        except (IOError, UnicodeError):
            pass  # The environment variable and PATH fallbacks remain available.
    return os.path.abspath(os.path.join(folder, '..', '..', '..', '.venv', 'Scripts', 'python.exe'))


DEFAULT_VENV_PYTHON = _workspace_python(__file__)


class ButterflyCLIError(RuntimeError):
    """Raised when a bridged Butterfly CLI invocation exits with a non-zero code."""

    def __init__(self, command, returncode, stdout='', stderr=''):
        self.command = list(command)
        self.returncode = int(returncode)
        self.stdout = stdout or ''
        self.stderr = stderr or ''
        msg = 'Butterfly CLI exited with code {}: {}\n{}'.format(
            self.returncode,
            ' '.join(self.command),
            self.stderr.strip() or self.stdout.strip(),
        )
        super(ButterflyCLIError, self).__init__(msg)


def resolve_python_exe(python_exe=None):
    """Resolve the CPython 3 executable used to invoke ``-m butterfly``.

    Resolution order:
        1. Explicit ``python_exe`` argument (if provided).
        2. Environment variable ``BUTTERFLY_PYTHON_EXE`` (if set and exists).
        3. ``butterfly.config.folders.python_exe_path`` (if attribute set and exists).
        4. Current ``sys.executable`` when already running in CPython 3 (not IronPython).
        5. Workspace ``.venv`` next to the packages directory.
        6. Ladybug Tools bundled Python (``C:\\Program Files\\ladybug_tools\\python\\python.exe``).
        7. Fallback ``'python'`` on PATH.

    Returns:
        Path string to a CPython 3 executable.
    """
    if python_exe:
        return str(python_exe)

    env_py = os.environ.get(ENV_PYTHON_VAR)
    if env_py and os.path.isfile(env_py):
        return env_py

    try:
        from butterfly.config import folders as bf_folders
        cfg_py = getattr(bf_folders, 'python_exe_path', None)
        if cfg_py and os.path.isfile(cfg_py):
            return cfg_py
    except Exception:
        pass

    # If we are already in CPython 3 (not IronPython / Rhino.exe)
    if sys.version_info >= (3, 0):
        exe = sys.executable or ''
        exe_base = os.path.basename(exe).lower()
        if exe and 'python' in exe_base and os.path.isfile(exe):
            return exe

    if os.path.isfile(DEFAULT_VENV_PYTHON):
        return DEFAULT_VENV_PYTHON

    lbt_py = r'C:\Program Files\ladybug_tools\python\python.exe'
    if os.path.isfile(lbt_py):
        return lbt_py

    return 'python'


def build_cli_command(cli_args, module='butterfly', python_exe=None):
    """Build the subprocess argv list for a Butterfly CLI invocation.

    Args:
        cli_args: Sequence of string arguments (e.g. ``['openfoam', 'check-env']``).
        module: Python module to execute with ``-m`` (default ``'butterfly'``).
        python_exe: Optional override for CPython 3 executable path.

    Returns:
        List of command-line strings.
    """
    exe = resolve_python_exe(python_exe)
    return [exe, '-m', str(module)] + [str(a) for a in cli_args]


def _byte_at(raw, idx):
    val = raw[idx]
    return val if isinstance(val, int) else ord(val)


def _looks_like_utf16le(raw):
    """Detect BOM-less UTF-16LE bytes emitted by ``wsl.exe`` on Windows."""
    n = len(raw)
    if n < 2:
        return False
    null_count = raw.count(b'\x00')
    if null_count == 0:
        return False
    odd_nulls = 0
    for i in range(1, n, 2):
        if _byte_at(raw, i) == 0:
            odd_nulls += 1
    even_nulls = null_count - odd_nulls
    if (float(null_count) / float(n)) >= 0.20 and odd_nulls >= even_nulls:
        return True
    if odd_nulls > 0 and even_nulls == 0:
        ascii_paired = 0
        for i in range(1, n, 2):
            if _byte_at(raw, i) == 0:
                prev = _byte_at(raw, i - 1)
                if prev in (9, 10, 13) or (32 <= prev <= 126):
                    ascii_paired += 1
        if ascii_paired == odd_nulls:
            return True
    return False


def decode_subprocess_output(data):
    """Safely decode subprocess stdout/stderr bytes across UTF-16LE, UTF-8, and GBK.

    Dual-compatible with IronPython 2.7 and CPython 3.
    """
    if data is None:
        return u''
    if not isinstance(data, bytes):
        return data.replace(u'\x00', u'').lstrip(u'\ufeff')
    if not data:
        return u''

    # 1. Explicit BOMs
    if data.startswith(b'\xff\xfe'):
        return data[2:].decode('utf-16-le', 'replace').replace(u'\ufeff', u'').replace(u'\x00', u'')
    if data.startswith(b'\xfe\xff'):
        return data[2:].decode('utf-16-be', 'replace').replace(u'\ufeff', u'').replace(u'\x00', u'')
    if data.startswith(b'\xef\xbb\xbf'):
        return data[3:].decode('utf-8', 'replace').replace(u'\x00', u'')

    # 2. BOM-less UTF-16LE (English & Chinese Windows wsl.exe)
    if _looks_like_utf16le(data):
        trimmed = data[:-1] if (len(data) % 2 == 1) else data
        return trimmed.decode('utf-16-le', 'replace').replace(u'\ufeff', u'').replace(u'\x00', u'')

    # 3. Standard UTF-8 strict
    try:
        return data.decode('utf-8').replace(u'\x00', u'')
    except UnicodeDecodeError:
        pass

    # 4. Chinese Windows GBK / CP936 strict
    try:
        return data.decode('gbk').replace(u'\x00', u'')
    except UnicodeDecodeError:
        pass

    # 5. Pure-CJK BOM-less UTF-16LE fallback (even length, zero ASCII bytes)
    if len(data) >= 2 and len(data) % 2 == 0:
        try:
            cand = data.decode('utf-16-le')
            if cand and not any(ord(ch) < 32 and ch not in u'\t\r\n' for ch in cand):
                return cand.replace(u'\ufeff', u'').replace(u'\x00', u'')
        except UnicodeDecodeError:
            pass

    # 6. Crash-proof replacement fallback
    return data.decode('utf-8', 'replace').replace(u'\x00', u'')


def _sanitized_env(extra_env=None):
    """Build a clean subprocess environment safe from IronPython PYTHONHOME leaks."""
    env = os.environ.copy()
    # Ladybug Tools pattern: clear PYTHONHOME so IronPython doesn't poison CPython 3
    env['PYTHONHOME'] = ''
    env.pop('IRONPYTHONPATH', None)
    # Force UTF-8 across CPython 3 CLI and Windows wsl.exe on GBK/CP936 systems
    env['PYTHONUTF8'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    env['WSL_UTF8'] = '1'
    if extra_env:
        for k, v in extra_env.items():
            env[str(k)] = str(v)
    return env


def resolve_run_mode(run_val):
    """Parse a Grasshopper ``run_`` input following the Ladybug Tools convention.

    Supported values:
        - ``False`` / ``0`` / ``None`` / ``""`` -> ``(False, 'silent')`` (do not run)
        - ``True`` / ``1`` / ``"tui"`` -> ``(True, 'tui')`` (interactive TUI console)
        - ``2`` / ``"2"`` / ``"silent"`` -> ``(True, 'silent')`` (silent background)

    Returns:
        Tuple ``(should_run, ui_mode)`` where ``ui_mode`` is ``'tui'`` or ``'silent'``.
    """
    if run_val is None:
        return (False, 'silent')
    if isinstance(run_val, bool):
        return (True, 'tui') if run_val else (False, 'silent')
    if isinstance(run_val, (int, float)):
        ival = int(round(run_val))
        if ival <= 0:
            return (False, 'silent')
        if ival == 2:
            return (True, 'silent')
        return (True, 'tui')

    txt = u'{}'.format(run_val).strip().lower()
    if txt in (u'', u'false', u'0', u'no', u'off', u'none'):
        return (False, 'silent')
    if txt in (u'2', u'silent', u'headless', u'background', u'quiet'):
        return (True, 'silent')
    if txt in (u'true', u'1', u'yes', u'on', u'tui', u'console', u'interactive'):
        return (True, 'tui')
    try:
        ival = int(round(float(txt)))
        if ival <= 0:
            return (False, 'silent')
        if ival == 2:
            return (True, 'silent')
        return (True, 'tui')
    except ValueError:
        pass
    return (True, 'tui') if bool(run_val) else (False, 'silent')


def _is_headless_runtime():
    """Return True when running in headless CI or pytest so no console windows pop up."""
    if os.environ.get('BUTTERFLY_HEADLESS') == '1':
        return True
    if os.environ.get('PYTEST_CURRENT_TEST') and os.environ.get('BUTTERFLY_ALLOW_TEST_CONSOLE') != '1':
        return True
    return False


def _has_ui_flag(args):
    for arg in args:
        s = str(arg)
        if s == '--ui' or s.startswith('--ui='):
            return True
    return False


def _extract_output_file_arg(args):
    n = len(args)
    for i, raw in enumerate(args):
        s = str(raw)
        if s in ('--output-file', '-f') and (i + 1) < n:
            val = str(args[i + 1])
            return None if val == '-' else val
        if s.startswith('--output-file='):
            val = s.split('=', 1)[1]
            return None if val == '-' else val
    return None


def run_butterfly_cli(
    cli_args,
    module='butterfly',
    python_exe=None,
    cwd=None,
    timeout=None,
    parse_json=True,
    dry_run=False,
    extra_env=None,
    check=True,
    ui_mode=None,
    new_console=False,
):
    """Execute a Butterfly CLI command in CPython 3 via subprocess.

    Args:
        cli_args: Sequence of CLI arguments (e.g. ``['info']`` or
            ``['openfoam', 'mesh', case_dir]``).
        module: Python module invoked via ``-m`` (default: ``'butterfly'``).
        python_exe: Optional path to CPython 3 executable.
        cwd: Optional working directory.
        timeout: Optional timeout in seconds (honored on CPython 3; ignored on IronPython 2.7).
        parse_json: If True, parse JSON from stdout (or temp ``--output-file``) into ``result['data']``.
        dry_run: If True, do not spawn a subprocess; return the planned command dict.
        extra_env: Optional dict of additional environment variables.
        check: If True, raise ``ButterflyCLIError`` on non-zero return code.
        ui_mode: Optional UI mode (``'tui'``, ``'cli'``, ``'silent'``, or ``None``).
            When ``'tui'`` (or ``new_console=True``) on Windows outside headless/pytest,
            spawns a dedicated ``CREATE_NEW_CONSOLE`` window with ``--ui tui`` and
            exchanges JSON via a temporary ``--output-file``.
        new_console: If True, open a new Windows console window for interactive TUI.

    Returns:
        Dict with keys: ``command``, ``returncode``, ``stdout``, ``stderr``,
        ``data`` (parsed JSON or None), ``dry_run``.
    """
    eff_args = [str(a) for a in cli_args]
    req_ui = str(ui_mode).strip().lower() if ui_mode is not None else None
    want_console = (req_ui == 'tui') or bool(new_console)
    use_console = bool(want_console and os.name == 'nt' and not _is_headless_runtime())

    if use_console:
        if not _has_ui_flag(eff_args):
            eff_args.extend(['--ui', 'tui'])
    elif req_ui is not None:
        fallback_ui = 'silent' if req_ui == 'tui' else req_ui
        if not _has_ui_flag(eff_args):
            eff_args.extend(['--ui', fallback_ui])

    if dry_run:
        cmd = build_cli_command(eff_args, module=module, python_exe=python_exe)
        return {
            'command': cmd,
            'returncode': 0,
            'stdout': '',
            'stderr': '',
            'data': None,
            'dry_run': True,
        }

    env = _sanitized_env(extra_env)

    # Interactive Windows TUI console window with temp --output-file JSON handoff
    if use_console:
        existing_out = _extract_output_file_arg(eff_args)
        owns_temp = False
        if existing_out:
            out_path = existing_out
        else:
            out_path = os.path.join(
                tempfile.gettempdir(),
                'bf_cli_out_{}_{}.json'.format(os.getpid(), uuid.uuid4().hex[:8]),
            )
            eff_args.extend(['--output-file', out_path])
            owns_temp = True

        cmd = build_cli_command(eff_args, module=module, python_exe=python_exe)
        popen_kwargs = {
            'env': env,
            'creationflags': getattr(subprocess, 'CREATE_NEW_CONSOLE', 0x00000010),
        }
        if cwd:
            popen_kwargs['cwd'] = str(cwd)

        stdout = u''
        stderr = u''
        parsed = None
        try:
            proc = subprocess.Popen(cmd, **popen_kwargs)
            if sys.version_info >= (3, 3) and timeout is not None:
                rc = proc.wait(timeout=timeout)
            else:
                rc = proc.wait()

            if os.path.isfile(out_path):
                try:
                    stdout = read_text_utf8(out_path)
                    if parse_json and stdout.strip():
                        parsed = json.loads(stdout)
                        if isinstance(parsed, dict) and not stderr:
                            err_msg = parsed.get('error') or parsed.get('output_tail')
                            if err_msg and not parsed.get('ok', True):
                                stderr = u'{}'.format(err_msg)
                except Exception:
                    parsed = None
        finally:
            if owns_temp and os.path.isfile(out_path):
                try:
                    os.remove(out_path)
                except OSError:
                    pass

        if check and rc != 0:
            raise ButterflyCLIError(cmd, rc, stdout=stdout, stderr=stderr)

        return {
            'command': cmd,
            'returncode': rc,
            'stdout': stdout,
            'stderr': stderr,
            'data': parsed,
            'dry_run': False,
        }

    cmd = build_cli_command(eff_args, module=module, python_exe=python_exe)
    popen_kwargs = {
        'stdout': subprocess.PIPE,
        'stderr': subprocess.PIPE,
        'env': env,
    }
    if cwd:
        popen_kwargs['cwd'] = str(cwd)

    # Hide console window on Windows when launched silently from Rhino/Grasshopper
    if os.name == 'nt' and hasattr(subprocess, 'STARTUPINFO'):
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        popen_kwargs['startupinfo'] = startupinfo

    proc = subprocess.Popen(cmd, **popen_kwargs)
    if sys.version_info >= (3, 3) and timeout is not None:
        raw_out, raw_err = proc.communicate(timeout=timeout)
    else:
        raw_out, raw_err = proc.communicate()

    stdout = decode_subprocess_output(raw_out)
    stderr = decode_subprocess_output(raw_err)
    rc = proc.returncode

    if check and rc != 0:
        raise ButterflyCLIError(cmd, rc, stdout=stdout, stderr=stderr)

    parsed = None
    if parse_json and stdout.strip():
        try:
            parsed = json.loads(stdout)
        except ValueError:
            parsed = None

    return {
        'command': cmd,
        'returncode': rc,
        'stdout': stdout,
        'stderr': stderr,
        'data': parsed,
        'dry_run': False,
    }


def read_text_utf8(file_path):
    """Read a UTF-8 text file safely in both IronPython 2.7 and CPython 3."""
    if sys.version_info < (3, 0):
        with open(file_path, 'rb') as fp:
            raw = fp.read()
        return raw.decode('utf-8')
    with open(file_path, 'r', encoding='utf-8') as fp:
        return fp.read()


def read_json_utf8(file_path):
    """Read and parse a UTF-8 JSON file safely in both IronPython 2.7 and CPython 3."""
    return json.loads(read_text_utf8(file_path))


def write_json_utf8(file_path, payload, indent=2):
    """Serialize a JSON payload as UTF-8 safely in both IronPython 2.7 and CPython 3."""
    parent_dir = os.path.dirname(os.path.abspath(file_path))
    if parent_dir and not os.path.isdir(parent_dir):
        os.makedirs(parent_dir)
    if sys.version_info < (3, 0):
        text = json.dumps(payload, indent=indent, ensure_ascii=False)
        if not isinstance(text, bytes):
            text = text.encode('utf-8')
        with open(file_path, 'wb') as fp:
            fp.write(text)
    else:
        with open(file_path, 'w', encoding='utf-8') as fp:
            json.dump(payload, fp, indent=indent, ensure_ascii=False)
    return file_path


read_json_file = read_json_utf8
write_json_file = write_json_utf8


def dump_temp_bfjson(model, folder, name=None):
    """Serialize a Butterfly Model to a ``.bfjson`` file for CLI hand-off.

    Works identically in IronPython 2.7 and CPython 3.
    """
    if not os.path.isdir(folder):
        os.makedirs(folder)
    fname = name or getattr(model, 'identifier', 'butterfly_model')
    if not fname.endswith('.bfjson'):
        fname = '{}.bfjson'.format(fname)
    file_path = os.path.join(folder, fname)
    payload = model.to_dict() if hasattr(model, 'to_dict') else model
    return write_json_utf8(file_path, payload, indent=2)


__all__ = [
    'ButterflyCLIError',
    'DEFAULT_VENV_PYTHON',
    'ENV_PYTHON_VAR',
    'decode_subprocess_output',
    'resolve_python_exe',
    'resolve_run_mode',
    'build_cli_command',
    'run_butterfly_cli',
    'read_text_utf8',
    'read_json_utf8',
    'write_json_utf8',
    'read_json_file',
    'write_json_file',
    'dump_temp_bfjson',
]
