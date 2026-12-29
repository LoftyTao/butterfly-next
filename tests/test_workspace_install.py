"""The documented environment includes each local project exactly once."""
from pathlib import Path

import butterfly
from butterfly_grasshopper.install import MONOREPO_PACKAGES
from butterfly_openfoam.wsl import SOLVERS_PREFIX
from butterfly_solvers.build import DEFAULT_PREFIX

ROOT = Path(__file__).resolve().parents[1]


def test_local_projects_have_a_single_requirements_entry():
    lines = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    projects = [line.split()[1].split("[")[0] for line in lines if line.startswith("-e ")]
    package_names = sorted(p.parent.name for p in (ROOT / "packages").glob("*/pyproject.toml"))
    assert sorted(projects) == ["./packages/" + name for name in package_names]
    assert sorted(MONOREPO_PACKAGES) == package_names


def test_solver_sources_are_not_a_model_extension():
    assert "butterfly_solvers" not in butterfly.extensions
    assert DEFAULT_PREFIX == Path.home() / SOLVERS_PREFIX
