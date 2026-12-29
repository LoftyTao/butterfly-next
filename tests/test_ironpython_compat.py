# coding: utf-8
"""AST, static, and runtime guard enforcing IronPython 2.7 + CPython 3.12 compatibility
and zero Pydantic / Rhino / Grasshopper dependency leakage in ``butterfly-core``.

Every ``.py`` file under ``packages/butterfly-core/butterfly/`` MUST remain natively
importable inside Rhino 8 GhPython (IronPython 2.7) as well as CPython 3.12.
"""
from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
CORE_PKG_DIR = REPO_ROOT / "packages" / "butterfly-core" / "butterfly"

FORBIDDEN_IMPORT_ROOTS = frozenset(
    {
        # Schema / heavy CPython-3-only dependencies
        "pydantic",
        "pydantic_core",
        "butterfly_schema",
        "numpy",
        "scipy",
        "vtk",
        # Rhino / Grasshopper / Display / .NET CAD runtime dependencies
        "Rhino",
        "Grasshopper",
        "rhinoscriptsyntax",
        "ghpythonlib",
        "ladybug_rhino",
        "ladybug_display",
        "clr",
        "System",
        # Python 3-only standard library modules unavailable in IronPython 2.7
        "pathlib",
        "dataclasses",
        "enum",
        "typing",
        "asyncio",
        "statistics",
        "secrets",
        "zoneinfo",
        "tomllib",
        "graphlib",
    }
)

PY3_ONLY_MATH_ATTRS = frozenset({"inf", "nan", "isfinite", "isclose", "tau", "prod", "dist"})


def _iter_core_py_files() -> list[Path]:
    files = sorted(CORE_PKG_DIR.rglob("*.py"))
    assert files, f"Expected Python files under {CORE_PKG_DIR}"
    return files


def _rel(path: Path) -> str:
    return str(path.relative_to(REPO_ROOT)).replace("\\", "/")


@pytest.mark.parametrize("py_file", _iter_core_py_files(), ids=_rel)
def test_core_file_is_ironpython_27_ast_compatible(py_file: Path) -> None:
    """Reject Python 3-only AST syntax, stdlib calls, and forbidden imports."""
    source = py_file.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(py_file))
    rel = _rel(py_file)
    violations: list[str] = []

    # Check if file uses __future__ annotations (forbidden in Py2.7)
    for node in ast.walk(tree):
        lineno = getattr(node, "lineno", 0)

        # 1. No f-strings
        if isinstance(node, (ast.JoinedStr, ast.FormattedValue)):
            violations.append(f"{rel}:{lineno}: f-string syntax is forbidden in IronPython 2.7")

        # 2. No PEP 526 variable annotations
        elif isinstance(node, ast.AnnAssign):
            violations.append(f"{rel}:{lineno}: variable type annotation (AnnAssign) is forbidden")

        # 3. No PEP 572 walrus operator (:=)
        elif isinstance(node, ast.NamedExpr):
            violations.append(f"{rel}:{lineno}: walrus operator (:=) is forbidden")

        # 4. No yield from (Py3.3+)
        elif isinstance(node, ast.YieldFrom):
            violations.append(f"{rel}:{lineno}: 'yield from' is forbidden")

        # 5. No async / await (Py3.5+)
        elif isinstance(node, (ast.AsyncFunctionDef, ast.AsyncFor, ast.AsyncWith, ast.Await)):
            violations.append(f"{rel}:{lineno}: async/await syntax is forbidden")

        # 6. No match/case structural pattern matching (Py3.10+)
        elif hasattr(ast, "Match") and isinstance(node, ast.Match):
            violations.append(f"{rel}:{lineno}: match/case statement is forbidden")

        # 7. No `raise X from Y` (Py3+)
        elif isinstance(node, ast.Raise) and node.cause is not None:
            violations.append(f"{rel}:{lineno}: 'raise ... from ...' is forbidden")

        # 8. No PEP 3132 starred assignment unpacking (`a, *b = seq`) or PEP 448
        #    literal unpacking (`[*a]`, `(*a,)`, `{*a}`, `{**d}`) or multiple `*args` in calls
        elif isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            if any(isinstance(elt, ast.Starred) for elt in node.elts):
                violations.append(
                    f"{rel}:{lineno}: PEP 3132/448 starred unpacking in sequence literal is forbidden"
                )
        elif isinstance(node, ast.Dict) and any(k is None for k in node.keys):
            violations.append(f"{rel}:{lineno}: PEP 448 dict literal unpacking (**d) is forbidden")

        # 9. No function annotations, keyword-only args, or positional-only args
        elif isinstance(node, ast.FunctionDef):
            if node.returns is not None:
                violations.append(f"{rel}:{lineno}: return type annotation on '{node.name}' is forbidden")
            all_args = list(node.args.args) + list(node.args.kwonlyargs) + list(node.args.posonlyargs)
            if node.args.vararg:
                all_args.append(node.args.vararg)
            if node.args.kwarg:
                all_args.append(node.args.kwarg)
            for arg in all_args:
                if arg.annotation is not None:
                    violations.append(
                        f"{rel}:{lineno}: argument type annotation on '{arg.arg}' is forbidden"
                    )
            if node.args.kwonlyargs:
                violations.append(f"{rel}:{lineno}: keyword-only args on '{node.name}' are forbidden")
            if node.args.posonlyargs:
                violations.append(f"{rel}:{lineno}: positional-only args on '{node.name}' are forbidden")

        # 10. No Python 3 metaclass keyword (`class Foo(metaclass=...)`) and require new-style classes
        elif isinstance(node, ast.ClassDef):
            if node.keywords:
                violations.append(f"{rel}:{lineno}: Python 3 class keywords (e.g. metaclass=) are forbidden")
            if not node.bases:
                violations.append(
                    f"{rel}:{lineno}: class '{node.name}' must inherit from 'object' (old-style class in Py2.7)"
                )

        # 11. Forbidden imports & `from __future__ import annotations`
        elif isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in FORBIDDEN_IMPORT_ROOTS:
                    violations.append(f"{rel}:{lineno}: forbidden import '{alias.name}'")

        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            root = mod.split(".")[0]
            if node.level == 0:
                if mod == "__future__":
                    for alias in node.names:
                        if alias.name == "annotations":
                            violations.append(
                                f"{rel}:{lineno}: 'from __future__ import annotations' is forbidden"
                            )
                elif root in FORBIDDEN_IMPORT_ROOTS:
                    violations.append(f"{rel}:{lineno}: forbidden import from '{mod}'")

        # 12. Call checks: zero-arg super(), open(..., encoding=), os.makedirs(..., exist_ok=)
        elif isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name) and fn.id == "super" and len(node.args) == 0:
                violations.append(f"{rel}:{lineno}: zero-argument super() is forbidden in IronPython 2.7")
            if isinstance(fn, ast.Name) and fn.id == "open":
                if any(kw.arg in ("encoding", "errors", "newline") for kw in node.keywords):
                    violations.append(
                        f"{rel}:{lineno}: built-in open(encoding=...) is Py3-only; use io.open()"
                    )
            if isinstance(fn, ast.Attribute) and fn.attr == "makedirs":
                if any(kw.arg == "exist_ok" for kw in node.keywords):
                    violations.append(
                        f"{rel}:{lineno}: os.makedirs(..., exist_ok=True) is Py3-only"
                    )

        # 13. Python 3-only `math` attributes (math.inf, math.isfinite, etc.)
        elif isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name) and node.value.id == "math":
                if node.attr in PY3_ONLY_MATH_ATTRS:
                    violations.append(f"{rel}:{lineno}: math.{node.attr} does not exist in IronPython 2.7")

    assert not violations, "IronPython 2.7 compatibility violations:\n  " + "\n  ".join(violations)


def test_core_classes_with_eq_also_define_ne() -> None:
    """In Python 2.7, defining __eq__ does NOT auto-implement __ne__."""
    missing_ne: list[str] = []
    for py_file in _iter_core_py_files():
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                methods = {
                    item.name for item in node.body if isinstance(item, ast.FunctionDef)
                }
                if "__eq__" in methods and "__ne__" not in methods:
                    missing_ne.append(f"{_rel(py_file)}:{node.lineno} class {node.name}")
    assert not missing_ne, "Classes defining __eq__ without __ne__ (Py2.7 trap): " + ", ".join(missing_ne)


def test_core_uses_python27_safe_text_checks() -> None:
    """Ensure butterfly-core does not reject Py2 unicode via bare isinstance(x, str)."""
    bare_str_checks: list[str] = []
    for py_file in _iter_core_py_files():
        if py_file.name == "typing.py":
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "isinstance"
                and len(node.args) == 2
                and isinstance(node.args[1], ast.Name)
                and node.args[1].id == "str"
            ):
                bare_str_checks.append(f"{_rel(py_file)}:{node.lineno}")
    assert not bare_str_checks, (
        "Found bare isinstance(..., str) in butterfly-core (fails on IronPython 2.7 unicode); "
        "use butterfly.typing.is_text() instead: " + ", ".join(bare_str_checks)
    )


def test_importing_butterfly_core_never_loads_pydantic_or_rhino() -> None:
    """Verify clean subprocess import of ``butterfly`` does not pull in pydantic, butterfly_schema, or Rhino.

    Note: Zero direct imports of ``ladybug_display`` and ``ladybug_rhino`` in ``butterfly-core``
    are strictly enforced by ``FORBIDDEN_IMPORT_ROOTS`` in the AST test above (at runtime,
    ``import ladybug`` itself auto-discovers installed ``ladybug_*`` extensions just as in ``honeybee``).
    """
    code = (
        "import sys, butterfly\n"
        "loaded = set(sys.modules.keys())\n"
        "forbidden = sorted(m for m in ('pydantic', 'butterfly_schema', 'Rhino', 'Grasshopper') if m in loaded)\n"
        "assert not forbidden, f'Forbidden modules loaded by import butterfly: {forbidden}'\n"
        "print('OK', sorted(butterfly.extensions.keys()))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Subprocess failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
    assert "OK" in proc.stdout
