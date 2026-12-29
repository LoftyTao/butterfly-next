"""Local module selection must not modify the user's OpenFOAM installation."""
import pytest

from butterfly_openfoam import wsl


def test_solver_prefix_is_scoped_to_foundation_13(monkeypatch):
    monkeypatch.setenv("BUTTERFLY_UMCF_LIBDIR", "")
    monkeypatch.setenv("BUTTERFLY_SOLVERS_ROOT", "/opt/test builds/of13")
    script = wsl._build_bash_script("foamRun")
    assert "bf_root='/opt/test builds/of13'" in script
    assert 'WM_PROJECT_VERSION' in script
    assert '$bf_root/bin:$PATH' in script and '$bf_root/lib' in script
    assert 'export FOAM_USER_' not in script
    assert 'bf_root' not in wsl._build_bash_script('pwd', source_openfoam=False)
    monkeypatch.setenv("BUTTERFLY_SOLVERS_ROOT", "relative")
    with pytest.raises(ValueError, match="BUTTERFLY_SOLVERS_ROOT"):
        wsl._build_bash_script("foamRun")


def test_module_selection_precedence_and_safe_shell_quoting(tmp_path, monkeypatch):
    monkeypatch.delenv("BUTTERFLY_UMCF_LIBDIR", raising=False)
    monkeypatch.setattr(wsl.sys, "prefix", str(tmp_path))
    assert wsl._umcf_libdir() == ""
    config = tmp_path / "etc" / "butterfly" / "umcf-libdir"
    config.parent.mkdir(parents=True)
    config.write_text("/home/test/umcf build\n", encoding="utf-8-sig")
    assert wsl._umcf_libdir() == "/home/test/umcf build"
    script = wsl._build_bash_script("foamRun")
    assert "BUTTERFLY_UMCF_LIBDIR='/home/test/umcf build'" in script
    assert "LD_LIBRARY_PATH" in script and "export FOAM_USER_LIBBIN" not in script
    assert "LD_LIBRARY_PATH" not in wsl._build_bash_script("pwd", source_openfoam=False)
    monkeypatch.setenv("BUTTERFLY_UMCF_LIBDIR", "/opt/local")
    assert wsl._umcf_libdir() == "/opt/local"
    for bad in ("relative", "/opt/one:/other", "/tmp/a\nb"):
        monkeypatch.setenv("BUTTERFLY_UMCF_LIBDIR", bad)
        with pytest.raises(ValueError, match="absolute WSL"):
            wsl._build_bash_script("foamRun")


def test_failed_potential_initialization_never_launches_solver(tmp_path, monkeypatch):
    from contextlib import nullcontext
    from butterfly_openfoam import writer

    commands = []

    def fail_initialization(command, **options):
        commands.append(command)
        assert options["check"] is True
        raise RuntimeError("failed to initialize Phi")

    monkeypatch.setattr(writer, "staged_case", lambda *a, **k: nullcontext("/test"))
    monkeypatch.setattr(writer, "run_command", fail_initialization)
    with pytest.raises(RuntimeError, match="initialize Phi"):
        writer.run_solver(tmp_path, init_with_potential_foam=True)
    assert commands == ["potentialFoam -initialiseUBCs -writePhi"]
