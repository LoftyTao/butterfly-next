"""WSL2 OpenFOAM execution bridge, environment detection, native-ext4 staging, and residual parser.

CRITICAL WSL2 contract (verified on Ubuntu-24.04 + OpenFOAM Foundation v13):
All commands execute via ``wsl -d <distro> -- bash -lc "..."`` so that
``/opt/openfoam13/etc/bashrc`` (plus ``$FOAM_USER_LIBBIN`` and ``$FOAM_USER_APPBIN``)
are properly sourced before invoking ``foamRun``, ``blockMesh``, ``snappyHexMesh``,
``foamPostProcess``, ``mpirun``, etc.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
import sys
import threading
import time
from typing import Callable, Iterator, Mapping, Sequence, Union


def _wsl_subprocess_env(extra: Mapping[str, str] | None = None) -> dict[str, str]:
    """Build a UTF-8 clean environment for invoking ``wsl.exe`` on Windows."""
    env = os.environ.copy()
    env["WSL_UTF8"] = "1"
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    if extra:
        for k, v in extra.items():
            env[str(k)] = str(v)
    return env


def _looks_like_utf16le(raw: bytes) -> bool:
    """Detect BOM-less UTF-16LE bytes emitted by ``wsl.exe`` on English/Chinese Windows."""
    n = len(raw)
    if n < 2:
        return False
    null_count = raw.count(0)
    if null_count == 0:
        return False
    odd_nulls = sum(1 for i in range(1, n, 2) if raw[i] == 0)
    even_nulls = null_count - odd_nulls
    # Strong heuristic: >= 20% NUL bytes with odd-position dominance
    if (null_count / float(n)) >= 0.20 and odd_nulls >= even_nulls:
        return True
    # Chinese/CJK UTF-16LE with ASCII punctuation / CRLF / error codes:
    # every odd-position NUL byte pairs with an ASCII printable/whitespace even byte
    if odd_nulls > 0 and even_nulls == 0:
        ascii_paired = sum(
            1
            for i in range(1, n, 2)
            if raw[i] == 0 and (raw[i - 1] in (9, 10, 13) or 32 <= raw[i - 1] <= 126)
        )
        if ascii_paired == odd_nulls:
            return True
    return False


def _decode_wsl_bytes(data: Union[bytes, bytearray, memoryview, str, None]) -> str:
    """Safely decode bytes returned by ``wsl.exe`` / Linux commands without locale crashes.

    Supports UTF-16LE with BOM, BOM-less UTF-16LE (English and Chinese Windows
    ``wsl.exe`` launcher/service errors), UTF-16BE with BOM, UTF-8, GBK/CP936,
    and crash-proof replacement decoding.
    """
    if data is None:
        return ""
    if isinstance(data, str):
        return data.replace("\x00", "").lstrip("\ufeff")
    raw = bytes(data)
    if not raw:
        return ""

    # 1. Explicit BOMs
    if raw.startswith(b"\xff\xfe"):
        return raw[2:].decode("utf-16-le", errors="replace").replace("\ufeff", "").replace("\x00", "")
    if raw.startswith(b"\xfe\xff"):
        return raw[2:].decode("utf-16-be", errors="replace").replace("\ufeff", "").replace("\x00", "")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace").replace("\x00", "")

    # 2. BOM-less UTF-16LE heuristic (English & Chinese Windows wsl.exe)
    if _looks_like_utf16le(raw):
        trimmed = raw[:-1] if (len(raw) % 2 == 1) else raw
        return trimmed.decode("utf-16-le", errors="replace").replace("\ufeff", "").replace("\x00", "")

    # 3. Standard UTF-8 strict (Linux/OpenFOAM and WSL_UTF8=1)
    try:
        return raw.decode("utf-8").replace("\x00", "")
    except UnicodeDecodeError:
        pass

    # 4. Chinese Windows GBK / CP936 strict
    try:
        return raw.decode("gbk").replace("\x00", "")
    except UnicodeDecodeError:
        pass

    # 5. Pure-CJK BOM-less UTF-16LE fallback with zero ASCII/NUL bytes
    if len(raw) >= 2 and len(raw) % 2 == 0:
        try:
            cand = raw.decode("utf-16-le")
            if cand and all(ch in "\t\r\n" or ch.isprintable() for ch in cand):
                return cand.replace("\ufeff", "").replace("\x00", "")
        except UnicodeDecodeError:
            pass

    # 6. Final crash-proof fallback
    return raw.decode("utf-8", errors="replace").replace("\x00", "")


@dataclass
class WSLConfig:
    """Configuration for executing OpenFOAM commands inside WSL2."""

    distro: str = "Ubuntu-24.04"
    openfoam_bashrc: str = "/opt/openfoam13/etc/bashrc"
    stage_to_linux: bool = True
    linux_work_root: str = "~/OpenFOAM/butterfly_runs"
    default_timeout: float | None = 3600.0

    def to_dict(self) -> dict[str, object]:
        return {
            "type": "WSLConfig",
            "distro": self.distro,
            "openfoam_bashrc": self.openfoam_bashrc,
            "stage_to_linux": self.stage_to_linux,
            "linux_work_root": self.linux_work_root,
            "default_timeout": self.default_timeout,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "WSLConfig":
        timeout = data.get("default_timeout", 3600.0)
        return cls(
            distro=str(data.get("distro", "Ubuntu-24.04")),
            openfoam_bashrc=str(data.get("openfoam_bashrc", "/opt/openfoam13/etc/bashrc")),
            stage_to_linux=bool(data.get("stage_to_linux", True)),
            linux_work_root=str(data.get("linux_work_root", "~/OpenFOAM/butterfly_runs")),
            default_timeout=None if timeout is None else float(timeout),  # type: ignore[arg-type]
        )


@dataclass
class CommandResult:
    """Result returned by a WSL2 command execution."""

    command: str
    returncode: int
    stdout: str
    stderr: str
    duration_seconds: float
    timed_out: bool = False
    log_file: Path | None = None
    distro: str = "Ubuntu-24.04"
    openfoam_bashrc: str = "/opt/openfoam13/etc/bashrc"
    aborted: bool = False
    early_stopped: bool = False
    stage_stopped: bool = False
    stopped_after_stage: str | None = None

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out and not self.aborted

    def raise_for_status(
        self,
        *,
        distro: str | None = None,
        bashrc: str | None = None,
    ) -> None:
        """Raise an actionable RuntimeError if the command exited non-zero."""
        if not self.ok:
            raise RuntimeError(
                diagnose_wsl_failure(
                    self,
                    distro=distro or self.distro,
                    bashrc=bashrc or self.openfoam_bashrc,
                )
            )


# Public alias matching WSL diagnostics naming convention
WSLCommandResult = CommandResult


def _sanitize_output_snippet(text: str, max_chars: int = 800) -> str:
    """Return a clean, mojibake-resistant tail snippet from command output."""
    if not text:
        return ""
    cleaned_lines: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.replace("\x00", "").strip()
        if not line:
            continue
        # Drop lines that are predominantly U+FFFD replacement mojibake
        bad = line.count("\ufffd")
        if bad > 0 and (bad / float(len(line))) > 0.25:
            continue
        cleaned_lines.append(line)
    joined = "\n".join(cleaned_lines)
    if len(joined) > max_chars:
        joined = "..." + joined[-max_chars:]
    return joined


def _extract_foam_fatal_excerpt(text: str) -> str:
    """Extract the most informative OpenFOAM FOAM FATAL block from command output."""
    lines = [ln.replace("\x00", "").rstrip() for ln in text.splitlines()]
    for idx, line in enumerate(lines):
        if "FOAM FATAL" in line:
            excerpt = [ln.strip() for ln in lines[idx : idx + 12] if ln.strip()]
            return "\n".join(excerpt)
    return _sanitize_output_snippet(text, max_chars=700)


def diagnose_wsl_failure(
    result: CommandResult,
    distro: str = "Ubuntu-24.04",
    bashrc: str = "/opt/openfoam13/etc/bashrc",
) -> str:
    """Classify a failed :class:`CommandResult` into an actionable diagnostic message."""
    eff_distro = distro or getattr(result, "distro", "Ubuntu-24.04") or "Ubuntu-24.04"
    eff_bashrc = bashrc or getattr(result, "openfoam_bashrc", "/opt/openfoam13/etc/bashrc") or "/opt/openfoam13/etc/bashrc"

    combined = "\n".join(
        part for part in ((result.stderr or "").strip(), (result.stdout or "").strip()) if part
    ).strip()
    low = combined.lower()
    snippet = _sanitize_output_snippet(combined)
    log_hint = f"\nLog file: {result.log_file}" if result.log_file else ""
    short_cmd = (
        result.command[:97] + "..."
        if len(result.command) > 100
        else result.command
    )

    # 1. Timeout
    if result.timed_out:
        return (
            f"[WSL2 TIMEOUT] OpenFOAM command timed out after {result.duration_seconds:.1f}s: {short_cmd}\n"
            f"Cause: Execution exceeded the configured timeout or WSL2 became unresponsive.{log_hint}\n"
            f"Next Steps:\n"
            f"  1. Check WSL2 responsiveness in PowerShell: wsl --list --verbose\n"
            f"  2. Test distro health: wsl -d {eff_distro} -- echo ok\n"
            f"  3. If WSL2 is hung, restart it from PowerShell: wsl --shutdown\n"
            f"  4. Reduce cell count / endTime or increase n_processors / timeout."
            + (f"\nDetails:\n{snippet}" if snippet else "")
        )

    # 2. Missing WSL2 distro (English & Chinese wsl.exe messages)
    missing_distro_markers = (
        "there is no distribution with the supplied name",
        "wsl_e_distro_not_found",
        "distribution not found",
        "has no installed distributions",
        "不存在具有所提供名称的分发",
        "没有具有所提供名称的分发",
        "没有已安装的分发",
        "找不到指定的分发",
    )
    if any(m in low or m in combined for m in missing_distro_markers):
        return (
            f"[WSL2 DISTRO NOT FOUND] WSL2 distribution '{eff_distro}' was not found (exit code {result.returncode}).\n"
            f"Cause: The configured WSL2 distro '{eff_distro}' is not installed or its name differs.\n"
            f"Next Steps:\n"
            f"  1. Run in PowerShell: wsl --list --verbose\n"
            f"  2. Update _distro_ (or --distro) to match an installed Ubuntu/OpenFOAM distribution name.\n"
            f"  3. Verify access: wsl -d <your-distro> -- echo ok"
            + (f"\nWSL Message:\n{snippet}" if snippet else "")
        )

    # 2b. WSL2 insufficient host RAM / system resources (HCS/ERROR_NO_SYSTEM_RESOURCES)
    wsl_oom_markers = (
        "error_no_system_resources",
        "e_outofmemory",
        "insufficient system resources",
        "系统资源不足",
        "内存不足",
    )
    if any(m in low or m in combined for m in wsl_oom_markers):
        return (
            f"[WSL2 INSUFFICIENT RESOURCES] Windows cannot allocate memory/resources to start WSL2 '{eff_distro}' (exit code {result.returncode}).\n"
            f"Cause: Host Windows RAM/system resources are currently too low to boot the WSL2 VM (HCS/ERROR_NO_SYSTEM_RESOURCES).\n"
            f"Next Steps:\n"
            f"  1. Close unused memory-heavy Windows applications and reset WSL2: wsl --shutdown\n"
            f"  2. Cap WSL2 VM RAM by creating/editing %USERPROFILE%\\.wslconfig with:\n"
            f"       [wsl2]\n"
            f"       memory=4GB\n"
            f"     then run: wsl --shutdown\n"
            f"  3. Test distro startup in PowerShell: wsl -d {eff_distro} -- echo ok\n"
            f"  4. Verify distro state: wsl --list --verbose"
            + (f"\nWSL Message:\n{snippet}" if snippet else "")
        )

    # 3. WSL2 launcher / VM / service error (0xFFFFFFFF / 4294967295 / -1)
    wsl_service_markers = (
        "wsl/service",
        "wsl/callmsi",
        "hcs_e_",
        "e_unexpected",
        "0x8007",
        "0x8000ffff",
        "catastrophic failure",
        "virtual machine platform",
        "灾难性故障",
        "无法启动",
        "虚拟磁盘",
        "服务尚未启动",
    )
    if result.returncode in (4294967295, -1) or any(
        m in low or m in combined for m in wsl_service_markers
    ):
        return (
            f"[WSL2 LAUNCHER ERROR] WSL2 command failed (exit code {result.returncode}): {short_cmd}\n"
            f"Cause: Windows WSL2 launcher/service failed to start or communicate with distro '{eff_distro}'.\n"
            f"Next Steps:\n"
            f"  1. Check installed distros and state in PowerShell: wsl --list --verbose\n"
            f"  2. Test launching WSL2 directly: wsl -d {eff_distro} -- echo ok\n"
            f"  3. Restart a stuck WSL2 VM: wsl --shutdown  (then re-run step 2)\n"
            f"  4. Verify _distro_ matches your installed OpenFOAM distro (default: Ubuntu-24.04).\n"
            f"  5. If Linux $HOME staging fails, try setting _stage_=False (--no-stage)."
            + (f"\nWSL Message:\n{snippet}" if snippet else "")
        )

    # 4. Command not found / OpenFOAM bashrc not sourced (rc=127)
    if result.returncode == 127 or "command not found" in low:
        cmd_match = re.search(r"([A-Za-z0-9_./-]+):\s*command not found", combined)
        missing_bin = cmd_match.group(1) if cmd_match else result.command.split()[0] if result.command else "OpenFOAM binary"
        return (
            f"[OPENFOAM ENV ERROR] Command not found in WSL2 '{eff_distro}' (exit code {result.returncode}): {missing_bin}\n"
            f"Cause: OpenFOAM environment '{eff_bashrc}' was not sourced or '{missing_bin}' is not installed.\n"
            f"Next Steps:\n"
            f"  1. Check OpenFOAM bashrc in WSL2: wsl -d {eff_distro} -- ls -l {eff_bashrc}\n"
            f"  2. Verify binaries: wsl -d {eff_distro} -- bash -lc \"source {eff_bashrc} && which foamRun blockMesh snappyHexMesh\"\n"
            f"  3. Run BF Check WSL Env (or 'butterfly openfoam check-env --distro {eff_distro} --bashrc {eff_bashrc}')."
            + (f"\nDetails:\n{snippet}" if snippet else "")
        )

    # 5. OpenFOAM FOAM FATAL / IO errors (classified by root cause)
    if "foam fatal" in low:
        fatal_excerpt = _extract_foam_fatal_excerpt(combined)

        # 5a. Missing patchField entry in 0/<field>
        patch_match = re.search(r"Cannot find patchField entry for\s+([^\s'\"`]+)", combined)
        if patch_match or "cannot find patchfield entry" in low:
            patch_name = patch_match.group(1) if patch_match else "<unknown>"
            return (
                f"[OPENFOAM PATCH MISMATCH] FOAM FATAL IO ERROR: Missing boundaryField entry for patch '{patch_name}'.\n"
                f"Cause: Mesh patch '{patch_name}' in constant/polyMesh/boundary has no matching entry in 0/<field>.{log_hint}\n"
                f"Next Steps:\n"
                f"  1. Inspect patch identifiers with BF Label Faces or BF Validate Model.\n"
                f"  2. Assign a valid BoundaryCondition to every surface via BF Set Boundary Condition.\n"
                f"  3. Re-write the case (_write=True) before re-running mesh and solver.\n"
                f"OpenFOAM Details:\n{fatal_excerpt}"
            )

        # 5b. UMCF vegetationProperties / grassProperties missing patch
        if "references missing patch" in low or "vegetationproperties" in low or "grassproperties" in low:
            return (
                f"[UMCF PATCH MISMATCH] FOAM FATAL ERROR: UMCF properties reference a patch missing from the mesh.\n"
                f"Cause: Patch names in vegetationProperties / grassProperties do not exist in constant/polyMesh/boundary.{log_hint}\n"
                f"Next Steps:\n"
                f"  1. Inspect exact patch identifiers using BF Label Faces or BF Filter Faces.\n"
                f"  2. Update _patches_ in BF UMCF Vegetation / BF UMCF Surface Props to match existing mesh patches.\n"
                f"OpenFOAM Details:\n{fatal_excerpt}"
            )

        # 5c. snappyHexMesh locationInMesh outside fluid domain
        if (
            "locationinmesh" in low
            or "is not inside" in low
            or "outside of domain" in low
            or "cannot find cell containing" in low
            or "point is not inside" in low
        ):
            return (
                f"[MESHING LOCATION ERROR] FOAM FATAL ERROR: locationInMesh lies outside the fluid domain.\n"
                f"Cause: snappyHexMesh keep-point locationInMesh is outside blockMesh bounds or inside a solid obstacle.{log_hint}\n"
                f"Next Steps:\n"
                f"  1. Connect loc_in_mesh from BF Wind Tunnel (outdoor) or BF Room (indoor) to BF SnappyHexMesh Settings.\n"
                f"  2. Verify the point sits strictly in open air (not on a wall or inside a building solid).\n"
                f"  3. Run BF Validate Model (_check_watertight_=True) to check for geometry gaps.\n"
                f"OpenFOAM Details:\n{fatal_excerpt}"
            )

        # 5d. Missing case file (e.g. polyMesh, STL, time directory)
        file_match = re.search(r'Cannot find file\s+"([^"]+)"', combined)
        if file_match or "cannot find file" in low:
            missing_file = file_match.group(1) if file_match else "required OpenFOAM file"
            return (
                f"[OPENFOAM MISSING FILE] FOAM FATAL IO ERROR: Cannot find '{missing_file}'.\n"
                f"Cause: Required OpenFOAM dictionary, STL geometry, mesh, or solved time-step file is missing.{log_hint}\n"
                f"Next Steps:\n"
                f"  1. Follow the pipeline order: Write (_write=True) -> Mesh (BF Run Mesh) -> Solve (BF Run OpenFOAM/UMCF) -> PostProcess.\n"
                f"  2. Verify constant/polyMesh exists before running a solver, and a solved time folder (>0) exists before PostProcess.\n"
                f"OpenFOAM Details:\n{fatal_excerpt}"
            )

        # 5e. Generic FOAM FATAL
        return (
            f"[OPENFOAM FATAL ERROR] Command '{result.command}' failed (exit code {result.returncode}).\n"
            f"Cause: OpenFOAM aborted with a fatal dictionary, mesh, or solver error.{log_hint}\n"
            f"Next Steps:\n"
            f"  1. Review the OpenFOAM error block below and check the log.* file in the case directory.\n"
            f"  2. Run BF Validate Model to check boundary conditions, patch names, and geometry.\n"
            f"OpenFOAM Details:\n{fatal_excerpt}"
        )

    # 6. Numerical blow-up / SIGFPE / divergence
    divergence_markers = (
        "sigfpe",
        "floating point exception",
        "maximum number of iterations exceeded",
        "nan",
        "continuity errors",
        "foam sig",
    )
    if any(m in low for m in divergence_markers):
        return (
            f"[SOLVER DIVERGENCE] OpenFOAM solver aborted numerically (exit code {result.returncode}): {result.command}\n"
            f"Cause: Numerical instability (floating-point overflow / NaN / divergence).{log_hint}\n"
            f"Next Steps:\n"
            f"  1. Audit mesh quality with BF Run Mesh (keep max non-orthogonality < 70 deg, max skewness < 4).\n"
            f"  2. Verify inlets and pressure outlets using BF Visualize by BC and BF Validate Model.\n"
            f"  3. Try robust_first_order schemes, lower relaxation factors, or enable potentialFoam initialization."
            + (f"\nDetails:\n{snippet}" if snippet else "")
        )

    # 7. checkMesh quality failure
    if "failed" in low and "mesh check" in low:
        return (
            f"[CHECKMESH FAILED] OpenFOAM checkMesh detected mesh quality errors (exit code {result.returncode}).\n"
            f"Cause: Generated mesh failed one or more OpenFOAM topology/geometry checks.{log_hint}\n"
            f"Next Steps:\n"
            f"  1. Inspect log.checkMesh in the case directory for non-orthogonality, skewness, or negative volumes.\n"
            f"  2. Adjust _cell_size_, surface refinement levels, or check geometry watertightness with BF Validate Model."
            + (f"\nDetails:\n{snippet}" if snippet else "")
        )

    # 8. Generic non-zero exit fallback
    return (
        f"[WSL2 COMMAND ERROR] WSL2 OpenFOAM command exited with code {result.returncode}: {result.command}\n"
        f"Cause: Command returned a non-zero exit status inside WSL2 distro '{eff_distro}'.{log_hint}\n"
        f"Next Steps:\n"
        f"  1. Verify WSL2 and OpenFOAM environment: wsl -d {eff_distro} -- echo ok\n"
        f"  2. Run BF Check WSL Env to confirm OpenFOAM binaries are available.\n"
        f"  3. Inspect the log file and output details below."
        + (f"\nDetails:\n{snippet}" if snippet else "")
    )


@dataclass
class EnvironmentInfo:
    """Detected WSL2 OpenFOAM / UMCF runtime capabilities."""

    wsl_available: bool = False
    distro: str = "Ubuntu-24.04"
    openfoam_project: str = ""
    openfoam_version: str = ""
    dialect: str = "foundation_v13"
    cpu_count: int = 1
    foam_run: str | None = None
    block_mesh: str | None = None
    snappy_hex_mesh: str | None = None
    surface_features: str | None = None
    surface_feature_extract: str | None = None
    check_mesh: str | None = None
    foam_post_process: str | None = None
    post_process: str | None = None
    decompose_par: str | None = None
    reconstruct_par: str | None = None
    mpirun: str | None = None
    cartesian_mesh: str | None = None
    lib_urban_microclimate: str | None = None
    calc_lai: str | None = None
    solar_ray_tracing_gen: str | None = None
    foam_user_libbin: str | None = None
    foam_user_appbin: str | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def openfoam_available(self) -> bool:
        return bool(self.openfoam_version and (self.foam_run or self.block_mesh))

    @property
    def umcf_available(self) -> bool:
        return bool(self.lib_urban_microclimate)

    def to_dict(self) -> dict[str, object]:
        return {
            "wsl_available": self.wsl_available,
            "distro": self.distro,
            "openfoam_project": self.openfoam_project,
            "openfoam_version": self.openfoam_version,
            "dialect": self.dialect,
            "cpu_count": self.cpu_count,
            "openfoam_available": self.openfoam_available,
            "umcf_available": self.umcf_available,
            "executables": {
                "foamRun": self.foam_run,
                "blockMesh": self.block_mesh,
                "snappyHexMesh": self.snappy_hex_mesh,
                "surfaceFeatures": self.surface_features,
                "surfaceFeatureExtract": self.surface_feature_extract,
                "checkMesh": self.check_mesh,
                "foamPostProcess": self.foam_post_process,
                "postProcess": self.post_process,
                "decomposePar": self.decompose_par,
                "reconstructPar": self.reconstruct_par,
                "mpirun": self.mpirun,
                "cartesianMesh": self.cartesian_mesh,
                "calcLAI": self.calc_lai,
                "solarRayTracingGen": self.solar_ray_tracing_gen,
            },
            "libraries": {
                "liburbanMicroclimate.so": self.lib_urban_microclimate,
            },
            "foam_user_libbin": self.foam_user_libbin,
            "foam_user_appbin": self.foam_user_appbin,
            "warnings": list(self.warnings),
        }


# ---------------------------------------------------------------------------
# Path translation helpers (`wslpath`)
# ---------------------------------------------------------------------------

_WIN_DRIVE_RE = re.compile(r"^([A-Za-z]):[\\/](.*)$")
_WSL_MNT_RE = re.compile(r"^/mnt/([a-zA-Z])(?:/(.*))?$")


def _fallback_win_to_wsl(path: str) -> str:
    m = _WIN_DRIVE_RE.match(path.strip())
    if m:
        drive = m.group(1).lower()
        rest = m.group(2).replace("\\", "/")
        return f"/mnt/{drive}/{rest}" if rest else f"/mnt/{drive}"
    return path.replace("\\", "/")


def _fallback_wsl_to_win(path: str, distro: str = "Ubuntu-24.04") -> str:
    cleaned = path.strip()
    m = _WSL_MNT_RE.match(cleaned)
    if m:
        drive = m.group(1).upper()
        rest = (m.group(2) or "").replace("/", "\\")
        return f"{drive}:\\{rest}" if rest else f"{drive}:\\"
    if cleaned.startswith("/"):
        return f"\\\\wsl.localhost\\{distro}" + cleaned.replace("/", "\\")
    return cleaned.replace("/", "\\")


def win_to_wsl_path(
    path: Union[str, Path],
    distro: str = "Ubuntu-24.04",
    *,
    use_wslpath: bool = True,
) -> str:
    """Translate a Windows path to a WSL2 POSIX path via ``wslpath -u``."""
    raw = str(path)
    if raw.startswith("/") or raw.startswith("~"):
        return raw
    if not use_wslpath:
        return _fallback_win_to_wsl(raw)
    try:
        proc = subprocess.run(
            ["wsl", "-d", distro, "--exec", "wslpath", "-u", raw],
            capture_output=True,
            text=False,
            env=_wsl_subprocess_env(),
            timeout=15,
            check=False,
        )
        out_text = _decode_wsl_bytes(proc.stdout).strip()
        if proc.returncode == 0 and out_text:
            return out_text
    except (OSError, subprocess.SubprocessError):
        pass
    return _fallback_win_to_wsl(raw)


def wsl_to_win_path(
    path: Union[str, PurePosixPath],
    distro: str = "Ubuntu-24.04",
    *,
    use_wslpath: bool = True,
) -> str:
    """Translate a WSL2 POSIX path to a Windows path via ``wslpath -w``."""
    raw = str(path)
    if _WIN_DRIVE_RE.match(raw) or raw.startswith("\\\\"):
        return raw
    if not use_wslpath:
        return _fallback_wsl_to_win(raw, distro=distro)
    try:
        # Handle ~ expansion in bash if present
        if raw.startswith("~"):
            proc = subprocess.run(
                [
                    "wsl",
                    "-d",
                    distro,
                    "--exec",
                    "bash",
                    "-lc",
                    f"wslpath -w {raw}",
                ],
                capture_output=True,
                text=False,
                env=_wsl_subprocess_env(),
                timeout=15,
                check=False,
            )
        else:
            proc = subprocess.run(
                ["wsl", "-d", distro, "--exec", "wslpath", "-w", raw],
                capture_output=True,
                text=False,
                env=_wsl_subprocess_env(),
                timeout=15,
                check=False,
            )
        out_text = _decode_wsl_bytes(proc.stdout).strip()
        if proc.returncode == 0 and out_text:
            return out_text
    except (OSError, subprocess.SubprocessError):
        pass
    return _fallback_wsl_to_win(raw, distro=distro)


# ---------------------------------------------------------------------------
# Command runner (`wsl -d <distro> -- bash -lc "..."`)
# ---------------------------------------------------------------------------

SOLVERS_PREFIX = ".local/share/butterfly-solvers/of13"


def _solver_path(variable: str, filename: str) -> str:
    """An explicit value, including an empty override, wins over a venv selection."""
    if variable in os.environ:
        return os.environ[variable].strip()
    if sys.prefix != sys.base_prefix:
        selected = Path(sys.prefix) / "etc" / "butterfly" / filename
        if selected.is_file():
            return selected.read_text(encoding="utf-8-sig").strip()
    return ""


def _umcf_libdir() -> str:
    return _solver_path("BUTTERFLY_UMCF_LIBDIR", "umcf-libdir")


def _build_bash_script(
    command: Union[str, Sequence[str]],
    *,
    cwd_posix: str | None = None,
    openfoam_bashrc: str | None = None,
    env: Mapping[str, str] | None = None,
    source_openfoam: bool = True,
) -> str:
    parts: list[str] = ["set -o pipefail"]
    if source_openfoam and openfoam_bashrc:
        # Only source explicitly if WM_PROJECT is not already loaded by login profile
        q_rc = shlex.quote(openfoam_bashrc)
        parts.append(
            f'if [ -z "${{WM_PROJECT:-}}" ] && [ -f {q_rc} ]; then source {q_rc} || true; fi'
        )
    if env:
        for k, v in env.items():
            parts.append(f"export {k}={shlex.quote(str(v))}")
    # Activate the bundled OF13 tools only inside this process. An explicit
    # single-region library selection still takes precedence over the bundle.
    if source_openfoam:
        root = _solver_path("BUTTERFLY_SOLVERS_ROOT", "solvers-root")
        if root and (not root.startswith("/") or any(c in root for c in (":", "\n", "\r"))):
            raise ValueError("BUTTERFLY_SOLVERS_ROOT must be one absolute WSL directory.")
        location = shlex.quote(root) if root else f'"$HOME/{SOLVERS_PREFIX}"'
        parts.append(f'bf_root={location}')
        if root:
            parts.append(
                'test -r "$bf_root/lib/liburbanMicroclimate.so" || '
                '{ echo "Invalid BUTTERFLY_SOLVERS_ROOT: $bf_root" >&2; exit 1; }'
            )
        parts.append(
            'if [ "${WM_PROJECT_VERSION:-}" = 13 ] && [ -r "$bf_root/lib/liburbanMicroclimate.so" ]; then '
            'export BUTTERFLY_SOLVERS_ROOT="$bf_root" BUTTERFLY_UMCF_LIBDIR="$bf_root/lib"; '
            'export PATH="$bf_root/bin:$PATH" LD_LIBRARY_PATH="$bf_root/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"; fi'
        )
        parts.append(
            'bf_cf="$HOME/.local/share/butterfly-solvers/carbonfly13"; '
            'if [ "${WM_PROJECT_VERSION:-}" = 13 ] && [ -r "$bf_cf/libbfCarbonflySteady.so" ]; then '
            'export LD_LIBRARY_PATH="$bf_cf${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"; fi'
        )
    umcf_libdir = _umcf_libdir() if source_openfoam else ""
    if source_openfoam and umcf_libdir:
        if not umcf_libdir.startswith("/") or any(c in umcf_libdir for c in (":", "\n", "\r")):
            raise ValueError("BUTTERFLY_UMCF_LIBDIR must be one absolute WSL directory.")
        parts.extend([
            f"export BUTTERFLY_UMCF_LIBDIR={shlex.quote(umcf_libdir)}",
            'if [ ! -r "$BUTTERFLY_UMCF_LIBDIR/liburbanMicroclimate.so" ]; then '
            'echo "Missing liburbanMicroclimate.so in $BUTTERFLY_UMCF_LIBDIR" >&2; exit 1; fi',
            'export LD_LIBRARY_PATH="$BUTTERFLY_UMCF_LIBDIR${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"',
        ])
    if cwd_posix:
        if cwd_posix.startswith("~/"):
            parts.append(f'cd "$HOME"/{shlex.quote(cwd_posix[2:])}')
        elif cwd_posix == "~":
            parts.append('cd "$HOME"')
        else:
            parts.append(f"cd {shlex.quote(cwd_posix)}")

    if isinstance(command, str):
        cmd_str = command
    else:
        cmd_str = " ".join(shlex.quote(str(arg)) for arg in command)
    parts.append(cmd_str)
    return " && ".join(parts)


def run_command(
    command: Union[str, Sequence[str]],
    *,
    cwd: Union[str, Path, None] = None,
    config: WSLConfig | None = None,
    timeout: float | None = None,
    log_file: Union[str, Path, None] = None,
    stream_callback: Callable[[str], None] | None = None,
    env: Mapping[str, str] | None = None,
    source_openfoam: bool = True,
    check: bool = False,
    abort_event: threading.Event | None = None,
    process_callback: Callable[[subprocess.Popen[bytes] | None], None] | None = None,
) -> CommandResult:
    """Execute a command inside WSL2 via ``wsl -d <distro> -- bash -lc``.

    Parameters
    ----------
    command:
        Shell string or argv sequence to execute inside WSL2.
    cwd:
        Working directory (Windows path or WSL POSIX path).
    config:
        :class:`WSLConfig` controlling distro and OpenFOAM bashrc sourcing.
    timeout:
        Optional timeout in seconds (defaults to ``config.default_timeout``).
    log_file:
        Optional path on Windows to write combined stdout/stderr logs.
    stream_callback:
        Optional callable invoked for each stdout line as it arrives.
    env:
        Optional extra environment variables to export inside WSL2.
    source_openfoam:
        Ensure ``config.openfoam_bashrc`` is sourced if ``WM_PROJECT`` is unset.
    check:
        If True, raises ``RuntimeError`` when command fails or times out.
    abort_event:
        Optional ``threading.Event``; when set, terminates the active subprocess
        immediately and marks ``CommandResult.aborted = True``.
    process_callback:
        Optional callback notified with the live ``Popen`` instance while running
        (and ``None`` once the process exits).
    """
    cfg = config or WSLConfig()
    eff_timeout = cfg.default_timeout if timeout is None else timeout

    cwd_posix: str | None = None
    if cwd is not None:
        cwd_str = str(cwd)
        if cwd_str.startswith("/") or cwd_str.startswith("~"):
            cwd_posix = cwd_str
        else:
            cwd_posix = win_to_wsl_path(cwd_str, distro=cfg.distro)

    script = _build_bash_script(
        command,
        cwd_posix=cwd_posix,
        openfoam_bashrc=cfg.openfoam_bashrc,
        env=env,
        source_openfoam=source_openfoam,
    )
    argv = ["wsl", "-d", cfg.distro, "--exec", "bash", "-lc", script]
    cmd_display = command if isinstance(command, str) else " ".join(str(a) for a in command)

    log_path = Path(log_file) if log_file is not None else None
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)

    t0 = time.monotonic()
    timed_out = False
    aborted = False
    stderr_text = ""
    sub_env = _wsl_subprocess_env()

    if stream_callback is None and abort_event is None and process_callback is None:
        try:
            proc = subprocess.run(
                argv,
                capture_output=True,
                text=False,
                env=sub_env,
                timeout=eff_timeout,
                check=False,
            )
            returncode = proc.returncode
            stdout_text = _decode_wsl_bytes(proc.stdout)
            stderr_text = _decode_wsl_bytes(proc.stderr)
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            returncode = -1
            stdout_text = _decode_wsl_bytes(exc.stdout)
            stderr_text = _decode_wsl_bytes(exc.stderr)
    else:
        proc_p = subprocess.Popen(
            argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=False,
            env=sub_env,
        )
        if process_callback is not None:
            try:
                process_callback(proc_p)
            except Exception:
                pass
        raw_chunks: list[bytes] = []
        chunks_lock = threading.Lock()

        def _reader() -> None:
            stream = proc_p.stdout
            if stream is None:
                return
            try:
                for raw_line in iter(stream.readline, b""):
                    with chunks_lock:
                        raw_chunks.append(raw_line)
                    if stream_callback is not None:
                        line_for_cb = (
                            raw_line[1:]
                            if (len(raw_line) > 1 and raw_line[0] == 0 and raw_line[1] != 0)
                            else raw_line
                        )
                        decoded_line = _decode_wsl_bytes(line_for_cb).rstrip("\r\n")
                        try:
                            stream_callback(decoded_line)
                        except Exception:
                            pass
            except (OSError, ValueError):
                pass

        reader_thread = threading.Thread(target=_reader, daemon=True)
        reader_thread.start()
        try:
            while True:
                rc_poll = proc_p.poll()
                if rc_poll is not None:
                    returncode = rc_poll
                    break
                if abort_event is not None and abort_event.is_set():
                    aborted = True
                    try:
                        proc_p.terminate()
                        proc_p.wait(timeout=1.5)
                    except Exception:
                        try:
                            proc_p.kill()
                        except Exception:
                            pass
                    returncode = 130
                    break
                if eff_timeout is not None and (time.monotonic() - t0) > eff_timeout:
                    timed_out = True
                    try:
                        proc_p.kill()
                    except Exception:
                        pass
                    returncode = -1
                    break
                time.sleep(0.05)
        finally:
            if process_callback is not None:
                try:
                    process_callback(None)
                except Exception:
                    pass
            try:
                if proc_p.stdout is not None and (aborted or timed_out):
                    proc_p.stdout.close()
            except Exception:
                pass
            reader_thread.join(timeout=2.0)
            if proc_p.poll() is None:
                try:
                    proc_p.kill()
                    proc_p.wait(timeout=2.0)
                except Exception:
                    pass
            try:
                if proc_p.stdout is not None:
                    proc_p.stdout.close()
            except Exception:
                pass

        with chunks_lock:
            stdout_text = _decode_wsl_bytes(b"".join(raw_chunks))

    duration = time.monotonic() - t0
    if log_path is not None:
        combined = stdout_text
        if stderr_text:
            combined = f"{stdout_text}\n--- STDERR ---\n{stderr_text}" if stdout_text else stderr_text
        log_path.write_text(combined, encoding="utf-8", newline="\n")

    result = CommandResult(
        command=cmd_display,
        returncode=returncode,
        stdout=stdout_text,
        stderr=stderr_text,
        duration_seconds=duration,
        timed_out=timed_out,
        log_file=log_path,
        distro=cfg.distro,
        openfoam_bashrc=cfg.openfoam_bashrc,
        aborted=aborted,
    )
    if check:
        result.raise_for_status()
    return result


# ---------------------------------------------------------------------------
# Environment detection
# ---------------------------------------------------------------------------

def detect_environment(config: WSLConfig | None = None) -> EnvironmentInfo:
    """Probe WSL2 for OpenFOAM version, dialect, CPU count, binaries, and UMCF libs."""
    cfg = config or WSLConfig()
    info = EnvironmentInfo(distro=cfg.distro)

    probe_script = "; ".join(
        [
            'echo "WM_PROJECT=${WM_PROJECT:-}"',
            'echo "WM_PROJECT_VERSION=${WM_PROJECT_VERSION:-}"',
            'echo "FOAM_USER_LIBBIN=${FOAM_USER_LIBBIN:-}"',
            'echo "FOAM_USER_APPBIN=${FOAM_USER_APPBIN:-}"',
            'echo "NPROC=$(nproc 2>/dev/null || echo 1)"',
            'for cmd in foamRun blockMesh snappyHexMesh surfaceFeatures surfaceFeatureExtract checkMesh foamPostProcess postProcess decomposePar reconstructPar mpirun cartesianMesh calcLAI solarRayTracingGen; do echo "CMD_${cmd}=$(command -v "$cmd" 2>/dev/null || true)"; done',
            'libdir="${BUTTERFLY_UMCF_LIBDIR:-${FOAM_USER_LIBBIN:-}}"',
            'if [ -n "$libdir" ] && [ -f "$libdir/liburbanMicroclimate.so" ]; then '
            'echo "LIB_UMCF=$libdir/liburbanMicroclimate.so"; '
            'echo "UMCF_SHA=$(sha256sum "$libdir/liburbanMicroclimate.so" | cut -d " " -f 1)"; '
            'else echo "LIB_UMCF="; fi',
        ]
    )

    try:
        res = run_command(probe_script, config=cfg, timeout=30.0)
    except OSError as exc:
        info.warnings.append(f"Failed to invoke wsl.exe: {exc}")
        return info

    if not res.ok:
        info.warnings.append(
            diagnose_wsl_failure(res, distro=cfg.distro, bashrc=cfg.openfoam_bashrc)
        )
        return info

    info.wsl_available = True
    kv: dict[str, str] = {}
    for line in res.stdout.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            kv[k.strip()] = v.strip()

    info.openfoam_project = kv.get("WM_PROJECT", "")
    info.openfoam_version = kv.get("WM_PROJECT_VERSION", "")
    info.foam_user_libbin = kv.get("FOAM_USER_LIBBIN") or None
    info.foam_user_appbin = kv.get("FOAM_USER_APPBIN") or None
    try:
        info.cpu_count = max(1, int(kv.get("NPROC", "1")))
    except ValueError:
        info.cpu_count = 1

    def _opt(key: str) -> str | None:
        val = kv.get(key, "")
        return val or None

    info.foam_run = _opt("CMD_foamRun")
    info.block_mesh = _opt("CMD_blockMesh")
    info.snappy_hex_mesh = _opt("CMD_snappyHexMesh")
    info.surface_features = _opt("CMD_surfaceFeatures")
    info.surface_feature_extract = _opt("CMD_surfaceFeatureExtract")
    info.check_mesh = _opt("CMD_checkMesh")
    info.foam_post_process = _opt("CMD_foamPostProcess")
    info.post_process = _opt("CMD_postProcess")
    info.decompose_par = _opt("CMD_decomposePar")
    info.reconstruct_par = _opt("CMD_reconstructPar")
    info.mpirun = _opt("CMD_mpirun")
    info.cartesian_mesh = _opt("CMD_cartesianMesh")
    info.calc_lai = _opt("CMD_calcLAI")
    info.solar_ray_tracing_gen = _opt("CMD_solarRayTracingGen")
    info.lib_urban_microclimate = _opt("LIB_UMCF")
    if kv.get("UMCF_SHA") == "5ef7eafa7c799cf76ebf5c84697c01b31a532d6100a08890e9af80f161e1006a":
        info.warnings.append(
            "Known urbanMicroclimate build with reversed solar, moisture and drag signs. "
            "Use the isolated module built via packages/butterfly-solvers/README.md "
            "before interpreting microclimate results."
        )

    ver = info.openfoam_version.lower()
    if ver.startswith("v2412") or ver.startswith("2412"):
        info.dialect = "esi_v2412"
    elif ver.startswith("v2406") or ver.startswith("2406") or ver.startswith("v23"):
        info.dialect = "esi_v2406"
    elif ver.startswith("12"):
        info.dialect = "foundation_v12"
    else:
        info.dialect = "foundation_v13"

    if not info.openfoam_version:
        info.warnings.append(
            f"OpenFOAM environment not detected in WSL2 distro '{cfg.distro}' "
            f"(checked {cfg.openfoam_bashrc})."
        )
    if not info.cartesian_mesh:
        info.warnings.append("cfMesh (cartesianMesh) not installed; snappyHexMesh is available.")

    return info


# ---------------------------------------------------------------------------
# Fast Linux-native ext4 case staging & sync
# ---------------------------------------------------------------------------

def _expand_linux_path(path: str, config: WSLConfig) -> str:
    if not path.startswith("~"):
        return path
    res = run_command(
        f'printf "%s" "{path.replace("~", "$HOME", 1)}"',
        config=config,
        source_openfoam=False,
        timeout=15.0,
        check=True,
    )
    return res.stdout.strip()


def stage_case_to_linux(
    win_case_dir: Union[str, Path],
    *,
    config: WSLConfig | None = None,
    run_id: str | None = None,
) -> str:
    """Copy a Windows case folder to native Linux ext4 under ``config.linux_work_root``.

    Returns the POSIX path of the staged Linux case directory.
    """
    cfg = config or WSLConfig()
    src_win = Path(win_case_dir).resolve()
    if not src_win.is_dir():
        raise FileNotFoundError(f"Case directory does not exist: {src_win}")

    src_posix = win_to_wsl_path(src_win, distro=cfg.distro)
    root_posix = _expand_linux_path(cfg.linux_work_root, cfg)
    folder_name = run_id or f"{src_win.name}_{int(time.time())}"
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", folder_name)
    dst_posix = f"{root_posix.rstrip('/')}/{safe_name}"

    cmd = (
        f"mkdir -p {shlex.quote(root_posix)} && "
        f"rm -rf {shlex.quote(dst_posix)} && "
        f"cp -a {shlex.quote(src_posix)} {shlex.quote(dst_posix)}"
    )
    run_command(cmd, config=cfg, source_openfoam=False, check=True)
    return dst_posix


def sync_case_from_linux(
    linux_case_dir: str,
    win_case_dir: Union[str, Path],
    *,
    config: WSLConfig | None = None,
    include_poly_mesh: bool = True,
    include_time_dirs: bool = True,
    include_post_processing: bool = True,
    include_logs: bool = True,
) -> Path:
    """Sync simulation results from a staged Linux ext4 case directory back to Windows."""
    cfg = config or WSLConfig()
    dst_win = Path(win_case_dir).resolve()
    dst_win.mkdir(parents=True, exist_ok=True)
    dst_posix = win_to_wsl_path(dst_win, distro=cfg.distro)

    copy_cmds: list[str] = []
    q_src = shlex.quote(linux_case_dir)
    q_dst = shlex.quote(dst_posix)

    if include_post_processing:
        copy_cmds.append(
            f'if [ -d {q_src}/postProcessing ]; then rm -rf {q_dst}/postProcessing && cp -r {q_src}/postProcessing {q_dst}/; fi'
        )
    if include_poly_mesh:
        copy_cmds.append(
            f'if [ -d {q_src}/constant/polyMesh ]; then mkdir -p {q_dst}/constant && rm -rf {q_dst}/constant/polyMesh && cp -r {q_src}/constant/polyMesh {q_dst}/constant/; fi'
        )
        # Also sync multi-region constant/<region>/polyMesh and constant/regionProperties
        copy_cmds.append(
            f'if [ -f {q_src}/constant/regionProperties ]; then mkdir -p {q_dst}/constant && cp {q_src}/constant/regionProperties {q_dst}/constant/; fi'
        )
        copy_cmds.append(
            f'for rdir in {q_src}/constant/*; do '
            f'if [ -d "$rdir/polyMesh" ]; then rname=$(basename "$rdir"); '
            f'mkdir -p {q_dst}/constant/"$rname" && rm -rf {q_dst}/constant/"$rname"/polyMesh && cp -r "$rdir/polyMesh" {q_dst}/constant/"$rname"/; fi; done; true'
        )
    if include_logs:
        # The runner streams logs straight to Windows. The staged copy can still
        # contain a previous run's log, copied into ext4 with cp -a at launch.
        copy_cmds.append(
            f'for f in {q_src}/log.*; do [ -f "$f" ] && cp -u "$f" {q_dst}/; done; true'
        )
    if include_time_dirs:
        # Copy numeric time directories (>0) skipping processor* and dynamicCode
        copy_cmds.append(
            f'for d in {q_src}/*; do b=$(basename "$d"); '
            f'if [ -d "$d" ] && echo "$b" | grep -Eq "^[0-9]+(\\.[0-9]+)?([eE][+-]?[0-9]+)?$" && [ "$b" != "0" ]; then '
            f'rm -rf {q_dst}/"$b" && cp -r "$d" {q_dst}/; fi; done'
        )

    if copy_cmds:
        run_command(" ; ".join(copy_cmds), config=cfg, source_openfoam=False, check=True)
    return dst_win


def cleanup_staged_case(
    linux_case_dir: str,
    *,
    config: WSLConfig | None = None,
) -> None:
    """Safely remove a staged Linux ext4 case directory under ``linux_work_root``."""
    cfg = config or WSLConfig()
    root_posix = _expand_linux_path(cfg.linux_work_root, cfg).rstrip("/")
    target = linux_case_dir.rstrip("/")
    # Safety guard: only delete subdirectories strictly inside linux_work_root
    if not target.startswith(root_posix + "/") or target == root_posix:
        raise ValueError(
            f"Refusing to delete path outside linux_work_root ({root_posix}): {target}"
        )
    run_command(
        f"rm -rf {shlex.quote(target)}",
        config=cfg,
        source_openfoam=False,
        check=True,
    )


@contextmanager
def staged_case(
    win_case_dir: Union[str, Path],
    *,
    config: WSLConfig | None = None,
    run_id: str | None = None,
    sync_back: bool = True,
    cleanup: bool = False,
    on_stage_ready: Callable[[str], None] | None = None,
    on_sync_start: Callable[[], None] | None = None,
    on_sync_done: Callable[[], None] | None = None,
    should_sync: Callable[[], bool] | None = None,
) -> Iterator[str]:
    """Context manager that optionally stages a case to Linux ext4 and syncs results back."""
    cfg = config or WSLConfig()
    if not cfg.stage_to_linux:
        posix_dir = win_to_wsl_path(win_case_dir, distro=cfg.distro)
        if on_stage_ready is not None:
            on_stage_ready(posix_dir)
        yield posix_dir
        return

    linux_dir = stage_case_to_linux(win_case_dir, config=cfg, run_id=run_id)
    if on_stage_ready is not None:
        on_stage_ready(linux_dir)
    try:
        yield linux_dir
    finally:
        do_sync = sync_back and (should_sync() if should_sync is not None else True)
        if do_sync:
            if on_sync_start is not None:
                try:
                    on_sync_start()
                except Exception:
                    pass
            try:
                sync_case_from_linux(linux_dir, win_case_dir, config=cfg)
            except Exception:
                pass
            if on_sync_done is not None:
                try:
                    on_sync_done()
                except Exception:
                    pass
        if cleanup:
            try:
                cleanup_staged_case(linux_dir, config=cfg)
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Runtime controlDict mutation (`stopAt writeNow;`) & WSL2 process cleanup
# ---------------------------------------------------------------------------

_STOP_AT_LINE_RE = re.compile(
    r"(?m)^([ \t]*stopAt[ \t]+)([^;\r\n]+)(;)"
)
_RUNTIME_MOD_LINE_RE = re.compile(
    r"(?m)^([ \t]*runTimeModifiable[ \t]+)([^;\r\n]+)(;)"
)


def mutate_control_dict_stop_at(
    text: str,
    stop_at: str = "writeNow",
    *,
    ensure_modifiable: bool = True,
) -> str:
    """Return ``controlDict`` text updated with ``stopAt <stop_at>;``.

    Preserves OpenFOAM dictionary header, comments, indentation, and all other
    entries. Ignores ``//`` line comments and ``/* ... */`` block comments.
    """
    stop_val = str(stop_at).strip().rstrip(";")
    if not stop_val:
        raise ValueError("stop_at must be a non-empty OpenFOAM stopAt token (e.g. 'writeNow').")

    out_lines: list[str] = []
    in_block_comment = False
    replaced_stop = False
    replaced_mod = False

    for line in text.splitlines(keepends=True):
        raw_line = line
        # Track block comments /* ... */
        if in_block_comment:
            out_lines.append(raw_line)
            if "*/" in raw_line:
                in_block_comment = False
            continue
        stripped = raw_line.lstrip()
        if stripped.startswith("/*"):
            out_lines.append(raw_line)
            if "*/" not in stripped[2:]:
                in_block_comment = True
            continue
        if stripped.startswith("//"):
            out_lines.append(raw_line)
            continue

        # Split trailing // comment so we never corrupt comments
        code_part, sep, comment_part = raw_line.partition("//")
        new_code = code_part

        if not replaced_stop and _STOP_AT_LINE_RE.match(new_code):
            new_code = _STOP_AT_LINE_RE.sub(rf"\g<1>{stop_val}\g<3>", new_code, count=1)
            replaced_stop = True
        elif ensure_modifiable and not replaced_mod and _RUNTIME_MOD_LINE_RE.match(new_code):
            new_code = _RUNTIME_MOD_LINE_RE.sub(r"\g<1>true\g<3>", new_code, count=1)
            replaced_mod = True

        out_lines.append(new_code + sep + comment_part)

    result = "".join(out_lines)
    if not replaced_stop:
        if result and not result.endswith("\n"):
            result += "\n"
        result += f"stopAt          {stop_val};\n"
    if ensure_modifiable and not replaced_mod and not re.search(
        r"(?m)^[ \t]*runTimeModifiable[ \t]+", result
    ):
        if result and not result.endswith("\n"):
            result += "\n"
        result += "runTimeModifiable true;\n"
    return result


def trigger_write_now(
    case_dir: Union[str, Path],
    *,
    config: WSLConfig | None = None,
    stop_at: str = "writeNow",
) -> bool:
    """Trigger graceful OpenFOAM early stop by setting ``stopAt writeNow;`` in ``system/controlDict``.

    Works seamlessly for BOTH staged Linux ext4 directories (``~/OpenFOAM/butterfly_runs/...``
    or ``/home/...``) and Windows paths (``stage_to_linux=False``). Advances mtime by at
    least +2s so OpenFOAM's ``runTimeModifiable`` file monitor detects the edit on the
    very next iteration even under 1-second timestamp granularity.
    """
    raw = str(case_dir)
    # 1. Local Windows / direct filesystem path
    if not raw.startswith("/") and not raw.startswith("~"):
        ctrl_path = Path(raw) / "system" / "controlDict"
        if not ctrl_path.is_file():
            return False
        original = ctrl_path.read_text(encoding="utf-8", errors="replace")
        updated = mutate_control_dict_stop_at(original, stop_at=stop_at)
        old_mtime = ctrl_path.stat().st_mtime
        ctrl_path.write_text(updated, encoding="utf-8", newline="\n")
        new_mtime = max(time.time() + 1.0, old_mtime + 2.0)
        os.utime(ctrl_path, (new_mtime, new_mtime))
        return True

    # 2. WSL2 POSIX path (staged ext4 or /mnt/<drive>/...)
    cfg = config or WSLConfig()

    # Fast path on Windows: edit via \\wsl.localhost\<distro>\<path> directly (~5ms vs ~1-2s wsl.exe spawn!)
    if os.name == "nt" and raw.startswith("/"):
        unc_ctrl = Path(_fallback_wsl_to_win(raw.rstrip("/") + "/system/controlDict", distro=cfg.distro))
        try:
            if unc_ctrl.is_file():
                original = unc_ctrl.read_text(encoding="utf-8", errors="replace")
                updated = mutate_control_dict_stop_at(original, stop_at=stop_at)
                old_mtime = unc_ctrl.stat().st_mtime
                unc_ctrl.write_text(updated, encoding="utf-8", newline="\n")
                new_mtime = max(time.time() + 1.0, old_mtime + 2.0)
                os.utime(unc_ctrl, (new_mtime, new_mtime))
                return True
        except OSError:
            pass

    stop_val = str(stop_at).strip().rstrip(";")
    py_snippet = (
        "import os, re, sys, time; "
        "d = os.path.expanduser(sys.argv[1]); "
        "val = sys.argv[2]; "
        "p = os.path.join(d, 'system', 'controlDict'); "
        "assert os.path.isfile(p), 'missing controlDict'; "
        "txt = open(p, 'r', encoding='utf-8', errors='replace').read(); "
        "old_m = os.stat(p).st_mtime; "
        "out = []; in_bc = False; rep = False; "
        "rx = re.compile(r'^([ \\t]*stopAt[ \\t]+)([^;\\r\\n]+)(;)'); "
        "rm = re.compile(r'^([ \\t]*runTimeModifiable[ \\t]+)([^;\\r\\n]+)(;)'); "
        "rep_m = False\n"
        "for ln in txt.splitlines(True):\n"
        "    if in_bc:\n"
        "        out.append(ln)\n"
        "        if '*/' in ln: in_bc = False\n"
        "        continue\n"
        "    st = ln.lstrip()\n"
        "    if st.startswith('/*'):\n"
        "        out.append(ln)\n"
        "        if '*/' not in st[2:]: in_bc = True\n"
        "        continue\n"
        "    if st.startswith('//'):\n"
        "        out.append(ln); continue\n"
        "    c, s, cm = ln.partition('//')\n"
        "    if not rep and rx.match(c):\n"
        "        c = rx.sub(r'\\g<1>' + val + r'\\g<3>', c, count=1); rep = True\n"
        "    elif not rep_m and rm.match(c):\n"
        "        c = rm.sub(r'\\g<1>true\\g<3>', c, count=1); rep_m = True\n"
        "    out.append(c + s + cm)\n"
        "res = ''.join(out)\n"
        "if not rep: res = res.rstrip('\\n') + f'\\nstopAt          {val};\\n'\n"
        "open(p, 'w', encoding='utf-8', newline='\\n').write(res)\n"
        "nm = max(time.time() + 1.0, old_m + 2.0)\n"
        "os.utime(p, (nm, nm))\n"
        "print('OK')\n"
    )
    cmd = f"python3 -c {shlex.quote(py_snippet)} {shlex.quote(raw)} {shlex.quote(stop_val)}"
    res = run_command(cmd, config=cfg, source_openfoam=False, timeout=15.0, check=False)
    return res.ok and "OK" in res.stdout


def kill_wsl_run_processes(
    run_id: str | None = None,
    *,
    run_dir: str | None = None,
    config: WSLConfig | None = None,
) -> int:
    """Terminate orphaned OpenFOAM / mpirun processes in WSL2 matching ``run_id`` or ``run_dir``."""
    if not run_id and not run_dir:
        return 0
    cfg = config or WSLConfig()
    py_snippet = (
        "import os, signal, sys, time\n"
        "rid = sys.argv[1]; rdir = os.path.expanduser(sys.argv[2]) if sys.argv[2] else ''\n"
        "me = os.getpid(); ppid = os.getppid(); victims = []\n"
        "marker = ('BUTTERFLY_RUN_ID=' + rid).encode() if rid else b''\n"
        "for name in os.listdir('/proc'):\n"
        "    if not name.isdigit(): continue\n"
        "    pid = int(name)\n"
        "    if pid in (me, ppid): continue\n"
        "    matched = False\n"
        "    if marker:\n"
        "        try:\n"
        "            envb = open(f'/proc/{pid}/environ', 'rb').read()\n"
        "            if marker in envb.split(b'\\x00'): matched = True\n"
        "        except OSError: pass\n"
        "    if not matched and rdir:\n"
        "        try:\n"
        "            cwd = os.readlink(f'/proc/{pid}/cwd')\n"
        "            if cwd == rdir or cwd.startswith(rdir.rstrip('/') + '/'): matched = True\n"
        "        except OSError: pass\n"
        "    if matched: victims.append(pid)\n"
        "for pid in victims:\n"
        "    try: os.kill(pid, signal.SIGTERM)\n"
        "    except OSError: pass\n"
        "if victims:\n"
        "    time.sleep(0.25)\n"
        "    for pid in victims:\n"
        "        try: os.kill(pid, signal.SIGKILL)\n"
        "        except OSError: pass\n"
        "print(len(victims))\n"
    )
    cmd = f"python3 -c {shlex.quote(py_snippet)} {shlex.quote(run_id or '')} {shlex.quote(run_dir or '')}"
    try:
        res = run_command(cmd, config=cfg, source_openfoam=False, timeout=15.0, check=False)
        if res.ok and res.stdout.strip().isdigit():
            return int(res.stdout.strip())
    except Exception:
        pass
    return 0


# ---------------------------------------------------------------------------
# Solver residual log parser
# ---------------------------------------------------------------------------

_TIME_RE = re.compile(r"^\s*Time\s*=\s*([0-9eE.+-]+)(?:\s*[A-Za-z]+)?\s*$")
_SOLVE_RE = re.compile(
    r"Solving for\s+([A-Za-z0-9_]+),\s*"
    r"Initial residual\s*=\s*([0-9eE.+-]+),\s*"
    r"Final residual\s*=\s*([0-9eE.+-]+),\s*"
    r"No Iterations\s+(\d+)"
)
_CONT_RE = re.compile(
    r"time step continuity errors\s*:\s*"
    r"sum local\s*=\s*([0-9eE.+-]+),\s*"
    r"global\s*=\s*([0-9eE.+-]+),\s*"
    r"cumulative\s*=\s*([0-9eE.+-]+)"
)


@dataclass
class ResidualEntry:
    """Single solver iteration residual record for one field."""

    time: float
    field: str
    initial: float
    final: float
    iterations: int


def written_time_directory(case_dir: Union[str, Path], log_text: str) -> str | None:
    """Match the last solver time to a synced directory, never a later old run.

    The name on disk is needed verbatim by foamPostProcess. The log may append
    a unit or use a different decimal format. Older/custom runs without a
    matching final checkpoint keep the existing latestTime behaviour.
    """
    root = Path(case_dir)
    if not log_text or not root.is_dir():
        return None
    for line in reversed(log_text.splitlines()):
        match = _TIME_RE.match(line)
        if not match:
            continue
        label = match[1]
        number = r"[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?"
        if not re.fullmatch(number, label) or float(label) <= 0:
            return None
        if (root / label).is_dir():
            return label
        return next((p.name for p in root.iterdir() if re.fullmatch(number, p.name)
                     and float(p.name) == float(label) and p.is_dir()), None)
    return None


def convergence_iterations(log_text: str) -> int | None:
    """Read the steady solver's explicit stop message for the last run only.

    A successful exit, a small linear residual, or reaching endTime is
    insufficient evidence. Per-time-step PIMPLE correctors are not steady stops.
    """
    for line in reversed(log_text.splitlines()):
        if _TIME_RE.match(line):
            break
        match = re.fullmatch(
            r"\s*(?:SIMPLE|PIMPLE)\s+solution converged in\s+(\d+)\s+iterations?\s*",
            line,
        )
        if match:
            return int(match.group(1))
    return None


def parse_residuals(log_text: str) -> dict[str, list[float]]:
    """Parse initial residual time series per field from an OpenFOAM solver log.

    Covers ``Ux``, ``Uy``, ``Uz``, ``p``, ``p_rgh``, ``T``, ``h``, ``e``,
    ``k``, ``epsilon``, ``omega``, ``nuTilda``, ``w``, and any other solved fields.
    When a field is solved multiple times inside a single time step (e.g. PISO /
    non-orthogonal correctors), keeps the **first** initial residual of that time step
    (matching standard OpenFOAM residual monitoring).
    """
    series: dict[str, list[float]] = {}
    seen_in_step: set[str] = set()

    for line in log_text.splitlines():
        if _TIME_RE.match(line):
            seen_in_step.clear()
            continue
        m = _SOLVE_RE.search(line)
        if not m:
            continue
        field_name = m.group(1)
        if field_name in seen_in_step:
            continue
        seen_in_step.add(field_name)
        initial_res = float(m.group(2))
        series.setdefault(field_name, []).append(initial_res)
    return series


def parse_residuals_detailed(log_text: str) -> list[ResidualEntry]:
    """Parse every solver residual line with timestamp, initial/final residual, and iterations."""
    entries: list[ResidualEntry] = []
    current_time = 0.0
    for line in log_text.splitlines():
        tm = _TIME_RE.match(line)
        if tm:
            try:
                current_time = float(tm.group(1))
            except ValueError:
                pass
            continue
        sm = _SOLVE_RE.search(line)
        if sm:
            entries.append(
                ResidualEntry(
                    time=current_time,
                    field=sm.group(1),
                    initial=float(sm.group(2)),
                    final=float(sm.group(3)),
                    iterations=int(sm.group(4)),
                )
            )
    return entries


def parse_continuity_errors(log_text: str) -> list[dict[str, float]]:
    """Parse continuity error records (local, global, cumulative) from solver log."""
    records: list[dict[str, float]] = []
    for line in log_text.splitlines():
        m = _CONT_RE.search(line)
        if m:
            records.append(
                {
                    "sum_local": float(m.group(1)),
                    "global": float(m.group(2)),
                    "cumulative": float(m.group(3)),
                }
            )
    return records
