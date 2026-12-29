"""Check packaging and isolated build behavior without requiring OpenFOAM."""
import argparse
from pathlib import Path
import subprocess

import pytest

from butterfly_solvers import build


def test_source_trees_and_solver_targets():
    for folder, target in (
        ("modules/urbanMicroclimate", "liburbanMicroclimate"),
        ("bfUrbanHAM", "bfUrbanHAM"),
        ("bfUrbanHAM/_APP/calcLAI", "calcLAI"),
        ("bfUrbanHAM/_APP/solarRayTracingGen", "solarRayTracingGen"),
    ):
        root = build.SOURCE / folder
        files = (root / "Make/files").read_text(encoding="utf-8")
        assert target in files
        assert (root / "Make/options").is_file()
        for line in files.splitlines():
            if line.strip().endswith(".C"):
                assert (root / line.strip()).is_file()


def test_failed_build_leaves_no_partial_install(tmp_path, monkeypatch):
    prefix = tmp_path / "test"
    commands = []

    def interrupt(command, cwd, env, check):
        commands.append(command)
        assert check and (cwd / "Make/files").is_file()
        assert Path(env["FOAM_USER_LIBBIN"]).is_relative_to(tmp_path)
        assert Path(env["FOAM_USER_APPBIN"]).is_relative_to(tmp_path)
        assert env["WM_NCOMPPROCS"] == "3"
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setenv("LD_LIBRARY_PATH", "/opt/openfoam13/lib")
    monkeypatch.setattr(build.subprocess, "run", interrupt)
    with pytest.raises(subprocess.CalledProcessError):
        build.build(prefix, 3)
    assert commands == [["wmake", "libso"]]
    assert not list(tmp_path.iterdir())
    prefix.mkdir()
    with pytest.raises(FileExistsError):
        build.build(prefix, 3)
    assert prefix.is_dir()


def test_windows_check_forwards_to_login_shell(monkeypatch):
    calls = []
    monkeypatch.setattr(build.subprocess, "run", lambda cmd, check: calls.append((cmd, check)))
    args = argparse.Namespace(jobs=2, prefix="/opt/of13-test", check=True, distro="Ubuntu-24.04")
    build.run_wsl(args)
    (cmd, check), = calls
    assert check and cmd[:-1] == ["wsl", "-d", "Ubuntu-24.04", "--exec", "bash", "-lc"]
    assert "wslpath -u" in cmd[-1] and cmd[-1].endswith("--prefix /opt/of13-test --check")
