"""Unit tests for WSL2 UTF-16LE/UTF-8/GBK byte decoding and failure diagnostics."""
from __future__ import annotations

from pathlib import Path
import subprocess
from unittest import mock

import pytest

from butterfly_openfoam.wsl import (
    CommandResult,
    WSLCommandResult,
    WSLConfig,
    _decode_wsl_bytes,
    detect_environment,
    diagnose_wsl_failure,
    run_command,
    win_to_wsl_path,
    wsl_to_win_path,
)


# ---------------------------------------------------------------------------
# _decode_wsl_bytes tests
# ---------------------------------------------------------------------------


def test_decode_wsl_bytes_empty_and_str() -> None:
    assert _decode_wsl_bytes(None) == ""
    assert _decode_wsl_bytes(b"") == ""
    assert _decode_wsl_bytes("") == ""
    assert _decode_wsl_bytes("\ufeffok\x00") == "ok"


def test_decode_wsl_bytes_utf16le_with_bom_english_and_chinese() -> None:
    en_text = "Catastrophic failure\r\nError code: Wsl/Service/E_UNEXPECTED\r\n"
    raw_en = b"\xff\xfe" + en_text.encode("utf-16-le")
    assert _decode_wsl_bytes(raw_en) == en_text

    zh_text = "灾难性故障\r\n错误代码: Wsl/Service/E_UNEXPECTED\r\n"
    raw_zh = b"\xff\xfe" + zh_text.encode("utf-16-le")
    decoded = _decode_wsl_bytes(raw_zh)
    assert decoded == zh_text
    assert "\ufffd" not in decoded
    assert "\x00" not in decoded


def test_decode_wsl_bytes_utf16le_without_bom_english_and_chinese() -> None:
    # 1. Pure English UTF-16LE without BOM (>= 20% NUL bytes)
    en_text = "There is no distribution with the supplied name.\r\n"
    assert _decode_wsl_bytes(en_text.encode("utf-16-le")) == en_text

    # 2. Chinese Windows error with CRLF (only 6.7% NUL bytes, odd-index ASCII+NUL pattern!)
    zh_crlf = "没有具有所提供名称的分发。\r\n"
    decoded_crlf = _decode_wsl_bytes(zh_crlf.encode("utf-16-le"))
    assert decoded_crlf == zh_crlf
    assert "\ufffd" not in decoded_crlf

    # 3. Chinese + ASCII mixed without BOM
    zh_mixed = "适用于 Linux 的 Windows 子系统没有已安装的分发。"
    decoded_mixed = _decode_wsl_bytes(zh_mixed.encode("utf-16-le"))
    assert decoded_mixed == zh_mixed

    # 4. Pure Chinese UTF-16LE with zero NUL bytes and zero BOM
    zh_pure = "没有已安装的分发。"
    decoded_pure = _decode_wsl_bytes(zh_pure.encode("utf-16-le"))
    assert decoded_pure == zh_pure


def test_decode_wsl_bytes_utf8_gbk_and_fallback() -> None:
    # UTF-8 strict (OpenFOAM logs + Unicode)
    u8_text = "Time = 100 | 温度 25.3°C\n"
    assert _decode_wsl_bytes(u8_text.encode("utf-8")) == u8_text
    assert _decode_wsl_bytes(b"\xef\xbb\xbf" + u8_text.encode("utf-8")) == u8_text

    # GBK / CP936 (Chinese Windows console output)
    gbk_text = "错误：系统找不到指定的路径。"
    assert _decode_wsl_bytes(gbk_text.encode("gbk")) == gbk_text

    # UTF-16BE with BOM
    be_text = "WSL error"
    assert _decode_wsl_bytes(b"\xfe\xff" + be_text.encode("utf-16-be")) == be_text

    # Arbitrary corrupted bytes must never raise UnicodeDecodeError
    corrupted = b"\x80\x81\xff\xfe\x82"
    out = _decode_wsl_bytes(corrupted)
    assert isinstance(out, str)


# ---------------------------------------------------------------------------
# subprocess invocation contract (text=False + WSL_UTF8=1 + PYTHONUTF8=1)
# ---------------------------------------------------------------------------


def test_wsl_subprocess_calls_use_binary_mode_and_utf8_env() -> None:
    zh_err = "灾难性故障\r\n错误代码: Wsl/Service/E_UNEXPECTED\r\n"
    fake_proc = subprocess.CompletedProcess(
        args=["wsl"],
        returncode=4294967295,
        stdout=b"",
        stderr=b"\xff\xfe" + zh_err.encode("utf-16-le"),
    )

    with mock.patch("butterfly_openfoam.wsl.subprocess.run", return_value=fake_proc) as m_run:
        res = run_command('printf "%s" "$HOME/OpenFOAM/butterfly_runs"', source_openfoam=False)
        assert not res.ok
        assert res.returncode == 4294967295
        assert "灾难性故障" in res.stderr
        assert "Wsl/Service/E_UNEXPECTED" in res.stderr
        assert "\ufffd" not in res.stderr

        _, kwargs = m_run.call_args
        assert kwargs["text"] is False
        assert kwargs["env"]["WSL_UTF8"] == "1"
        assert kwargs["env"]["PYTHONUTF8"] == "1"

        with pytest.raises(RuntimeError) as exc_info:
            res.raise_for_status()
        err_msg = str(exc_info.value)
        assert "WSL2 LAUNCHER ERROR" in err_msg
        assert "wsl --list --verbose" in err_msg
        assert "wsl --shutdown" in err_msg
        assert "灾难性故障" in err_msg
        assert "\ufffd" not in err_msg


def test_win_and_wsl_path_helpers_never_use_text_true() -> None:
    ok_proc = subprocess.CompletedProcess(
        args=["wsl"],
        returncode=0,
        stdout="/mnt/c/Users/demo/sim\n".encode("utf-8"),
        stderr=b"",
    )
    with mock.patch("butterfly_openfoam.wsl.subprocess.run", return_value=ok_proc) as m_run:
        assert win_to_wsl_path(r"C:\Users\demo\sim") == "/mnt/c/Users/demo/sim"
        _, kwargs = m_run.call_args
        assert kwargs["text"] is False
        assert kwargs["env"]["WSL_UTF8"] == "1"

    win_proc = subprocess.CompletedProcess(
        args=["wsl"],
        returncode=0,
        stdout=r"C:\Users\demo\sim".encode("utf-16-le"),
        stderr=b"",
    )
    with mock.patch("butterfly_openfoam.wsl.subprocess.run", return_value=win_proc) as m_run:
        assert wsl_to_win_path("/mnt/c/Users/demo/sim") == r"C:\Users\demo\sim"
        _, kwargs = m_run.call_args
        assert kwargs["text"] is False
        assert kwargs["env"]["WSL_UTF8"] == "1"


# ---------------------------------------------------------------------------
# diagnose_wsl_failure & WSLCommandResult.raise_for_status tests
# ---------------------------------------------------------------------------


def test_diagnose_wsl_failure_4294967295_and_missing_distro() -> None:
    assert WSLCommandResult is CommandResult

    # 1. Launcher / VM error 4294967295 (with mojibake noise filtered out)
    r_launcher = WSLCommandResult(
        command='printf "%s" "$HOME/OpenFOAM/butterfly_runs"',
        returncode=4294967295,
        stdout="",
        stderr="\ufffd|\ufffd~D\ufffd\ufffdn\nWsl/Service/E_UNEXPECTED",
        duration_seconds=0.3,
    )
    msg = diagnose_wsl_failure(r_launcher, distro="Ubuntu-24.04", bashrc="/opt/openfoam13/etc/bashrc")
    assert "WSL2 LAUNCHER ERROR" in msg
    assert "4294967295" in msg
    assert "wsl --list --verbose" in msg
    assert "wsl -d Ubuntu-24.04 -- echo ok" in msg
    assert "wsl --shutdown" in msg
    assert "--no-stage" in msg
    assert "\ufffd|" not in msg

    # 2. Missing distro (Chinese Windows message)
    r_missing = WSLCommandResult(
        command="blockMesh",
        returncode=4294967295,
        stdout="",
        stderr="不存在具有所提供名称的分发。\n错误代码： Wsl/Service/WSL_E_DISTRO_NOT_FOUND",
        duration_seconds=0.1,
    )
    msg_missing = diagnose_wsl_failure(r_missing, distro="Ubuntu-99.04", bashrc="/opt/openfoam13/etc/bashrc")
    assert "WSL2 DISTRO NOT FOUND" in msg_missing
    assert "Ubuntu-99.04" in msg_missing
    assert "wsl --list --verbose" in msg_missing

    # 3. Real-world Chinese Windows HCS/ERROR_NO_SYSTEM_RESOURCES
    r_oom = WSLCommandResult(
        command='printf "%s" "$HOME/OpenFOAM/butterfly_runs"',
        returncode=4294967295,
        stdout="",
        stderr="系统资源不足，无法完成请求的服务。\n错误代码： Wsl/Service/CreateInstance/CreateVm/HCS/ERROR_NO_SYSTEM_RESOURCES",
        duration_seconds=0.4,
    )
    msg_oom = diagnose_wsl_failure(r_oom, distro="Ubuntu-24.04", bashrc="/opt/openfoam13/etc/bashrc")
    assert "WSL2 INSUFFICIENT RESOURCES" in msg_oom
    assert ".wslconfig" in msg_oom
    assert "wsl --shutdown" in msg_oom


def test_diagnose_wsl_failure_127_command_not_found() -> None:
    r_127 = WSLCommandResult(
        command="foamRun -solver incompressibleFluid",
        returncode=127,
        stdout="",
        stderr="bash: line 1: foamRun: command not found",
        duration_seconds=0.2,
    )
    msg = diagnose_wsl_failure(r_127, distro="Ubuntu-24.04", bashrc="/opt/openfoam13/etc/bashrc")
    assert "OPENFOAM ENV ERROR" in msg
    assert "foamRun" in msg
    assert "/opt/openfoam13/etc/bashrc" in msg
    assert "BF Check WSL Env" in msg


def test_diagnose_wsl_failure_foam_fatal_errors() -> None:
    # 1. Missing patchField entry
    r_patch = WSLCommandResult(
        command="foamRun -solver incompressibleFluid",
        returncode=1,
        stdout="",
        stderr=(
            "--> FOAM FATAL IO ERROR:\n"
            "Cannot find patchField entry for building_0\n"
            'file: 0/U.boundaryField from line 22 to line 40.'
        ),
        duration_seconds=1.2,
    )
    msg_patch = diagnose_wsl_failure(r_patch, distro="Ubuntu-24.04", bashrc="/opt/openfoam13/etc/bashrc")
    assert "OPENFOAM PATCH MISMATCH" in msg_patch
    assert "building_0" in msg_patch
    assert "BF Label Faces" in msg_patch

    # 2. locationInMesh outside mesh
    r_loc = WSLCommandResult(
        command="snappyHexMesh -overwrite",
        returncode=1,
        stdout="",
        stderr=(
            "--> FOAM FATAL ERROR:\n"
            "Point (1000 1000 1000) is not inside the mesh (locationInMesh).\n"
        ),
        duration_seconds=3.4,
    )
    msg_loc = diagnose_wsl_failure(r_loc, distro="Ubuntu-24.04", bashrc="/opt/openfoam13/etc/bashrc")
    assert "MESHING LOCATION ERROR" in msg_loc
    assert "locationInMesh" in msg_loc
    assert "BF Wind Tunnel" in msg_loc

    # 3. Missing file
    r_file = WSLCommandResult(
        command="blockMesh",
        returncode=1,
        stdout="",
        stderr='--> FOAM FATAL IO ERROR:\nCannot find file "system/blockMeshDict"\n',
        duration_seconds=0.4,
    )
    msg_file = diagnose_wsl_failure(r_file, distro="Ubuntu-24.04", bashrc="/opt/openfoam13/etc/bashrc")
    assert "OPENFOAM MISSING FILE" in msg_file
    assert "system/blockMeshDict" in msg_file

    # 4. UMCF vegetationProperties missing patch
    r_umcf = WSLCommandResult(
        command="foamRun -solver urbanMicroclimate",
        returncode=1,
        stdout="",
        stderr=(
            "--> FOAM FATAL ERROR:\n"
            "vegetationProperties references missing patch park_trees\n"
        ),
        duration_seconds=1.1,
    )
    msg_umcf = diagnose_wsl_failure(r_umcf, distro="Ubuntu-24.04", bashrc="/opt/openfoam13/etc/bashrc")
    assert "UMCF PATCH MISMATCH" in msg_umcf
    assert "BF UMCF Vegetation" in msg_umcf


def test_diagnose_wsl_failure_divergence_checkmesh_and_timeout() -> None:
    r_div = WSLCommandResult(
        command="foamRun -solver fluid",
        returncode=136,
        stdout="Floating point exception (SIGFPE)",
        stderr="",
        duration_seconds=5.0,
    )
    msg_div = diagnose_wsl_failure(r_div)
    assert "SOLVER DIVERGENCE" in msg_div
    assert "BF Visualize by BC" in msg_div

    r_cm = WSLCommandResult(
        command="checkMesh",
        returncode=1,
        stdout="Failed 2 mesh checks.",
        stderr="",
        duration_seconds=0.8,
    )
    msg_cm = diagnose_wsl_failure(r_cm)
    assert "CHECKMESH FAILED" in msg_cm

    r_to = WSLCommandResult(
        command="snappyHexMesh -overwrite",
        returncode=-1,
        stdout="",
        stderr="",
        duration_seconds=60.0,
        timed_out=True,
        log_file=Path("C:/tmp/log.snappyHexMesh"),
    )
    msg_to = diagnose_wsl_failure(r_to)
    assert "WSL2 TIMEOUT" in msg_to
    assert "wsl --shutdown" in msg_to


def test_detect_environment_surfaces_clean_diagnostic_warning() -> None:
    fake_proc = subprocess.CompletedProcess(
        args=["wsl"],
        returncode=4294967295,
        stdout=b"",
        stderr="没有具有所提供名称的分发。\r\n".encode("utf-16-le"),
    )
    with mock.patch("butterfly_openfoam.wsl.subprocess.run", return_value=fake_proc):
        info = detect_environment(WSLConfig(distro="MissingDistro"))
        assert info.wsl_available is False
        assert len(info.warnings) == 1
        assert "WSL2 DISTRO NOT FOUND" in info.warnings[0]
        assert "MissingDistro" in info.warnings[0]
        assert "\ufffd" not in info.warnings[0]
