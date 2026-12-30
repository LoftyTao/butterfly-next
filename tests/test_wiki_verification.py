"""Automated integrity, prose-style, and headless-asset guards for wiki/."""
from __future__ import annotations

import json
from pathlib import Path
import re
import runpy
import shlex

import click
import pytest

from butterfly.cli import main as butterfly_cli
from butterfly_grasshopper.manifest import build_catalog
from butterfly_schema.cli import main as schema_cli

ROOT = Path(__file__).resolve().parents[1]
WIKI_DIR = ROOT / "wiki"
EXAMPLES_GH_DIR = ROOT / "examples" / "grasshopper"
REGISTRY_PATH = WIKI_DIR / "case_registry.json"

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
MD_LINK_VISIBLE_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
BF_COMP_RE = re.compile(r"`(BF [A-Z][A-Za-z0-9 ]+)`")
WIKI_CLI_RE = re.compile(r"<!-- wiki-cli:([\w-]+) -->\r?\n```powershell\r?\n(.*?)\r?\n```", re.S)
PYTHON_PREFIX = r".\.venv\Scripts\python.exe "

FORBIDDEN_META_TERMS = (
    "形式化验证",
    "V&V",
    "证明义务",
    "1:1",
    "1：1",
    "实机",
    "满配",
    "10 段式",
)


def _load_registry() -> dict:
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def _wiki_md_files() -> list[Path]:
    return sorted(WIKI_DIR.glob("*.md"))


def _strip_code_and_math(text: str) -> str:
    cleaned = re.sub(r"```[\s\S]*?```", "", text)
    cleaned = re.sub(r"\$\$[\s\S]*?\$\$", "", cleaned)
    cleaned = re.sub(r"\$[^$\n]+\$", "", cleaned)
    return cleaned


def test_wiki_core_files_exist():
    for name in ("Home.md", "_Sidebar.md", "_Footer.md", "Guide-Methodology.md", "Case-Index.md"):
        path = WIKI_DIR / name
        assert path.is_file(), f"Missing core wiki page: {name}"
        assert path.read_text(encoding="utf-8").strip(), f"Empty core wiki page: {name}"


def test_case_registry_covers_all_gh_examples():
    registry = _load_registry()
    cases = registry["cases"]
    actual_gh = {
        p.relative_to(ROOT).as_posix()
        for p in EXAMPLES_GH_DIR.rglob("*.gh")
    }
    registered_gh = [c["gh_path"] for c in cases]
    assert len(registered_gh) == len(set(registered_gh)), "Duplicate gh_path in case_registry.json"
    assert set(registered_gh) == actual_gh, (
        f"case_registry.json mismatch with examples/grasshopper/**/*.gh: "
        f"missing={sorted(actual_gh - set(registered_gh))}, "
        f"extra={sorted(set(registered_gh) - actual_gh)}"
    )

    ids = [c["id"] for c in cases]
    pages = [c["wiki_page"] for c in cases]
    assets = [c["assets_dir"] for c in cases]
    assert len(ids) == len(set(ids)), "Duplicate case id"
    assert len(pages) == len(set(pages)), "Duplicate wiki_page"
    assert len(assets) == len(set(assets)), "Duplicate assets_dir"

    for page in pages:
        assert "/" not in page and "\\" not in page and page.endswith(".md"), (
            f"Wiki page must use flat GitHub Wiki naming: {page}"
        )


def test_case_index_lists_all_registered_cases():
    registry = _load_registry()
    index_text = (WIKI_DIR / "Case-Index.md").read_text(encoding="utf-8")
    for case in registry["cases"]:
        assert f"`{case['id']}`" in index_text, f"Missing case id {case['id']} in Case-Index.md"
        assert case["wiki_page"] in index_text, f"Missing wiki page {case['wiki_page']} in Case-Index.md"


def test_wiki_local_links_and_images_exist():
    missing: list[str] = []
    for md_file in _wiki_md_files():
        text = md_file.read_text(encoding="utf-8")
        cleaned = re.sub(r"```[\s\S]*?```", "", text)
        for target in LINK_RE.findall(cleaned):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            rel_path = target.split("#", 1)[0]
            if not rel_path:
                continue
            resolved = (md_file.parent / rel_path).resolve()
            if not resolved.exists():
                missing.append(f"{md_file.name} -> {target}")
    assert not missing, "Broken local links/images in wiki:\n" + "\n".join(missing)


def test_wiki_publication_links_and_managed_files(tmp_path):
    publisher = runpy.run_path(str(ROOT / "tools/wiki_builder/publish.py"))
    repo = "example/butterfly-next"
    sha = "a" * 40
    base = f"https://github.com/{repo}"
    raw = f"https://raw.githubusercontent.com/{repo}/{sha}"
    (tmp_path / "Notes.md").write_text("Unmanaged page", encoding="utf-8")
    (tmp_path / "Old.md").write_text(publisher["MARKER"], encoding="utf-8")
    publisher["publish"](ROOT, tmp_path, repo, sha)
    assert (tmp_path / "Notes.md").read_text(encoding="utf-8") == "Unmanaged page"
    assert not (tmp_path / "Old.md").exists()
    for page in _wiki_md_files():
        source = page.read_text(encoding="utf-8")
        output = (tmp_path / page.name).read_text(encoding="utf-8")
        before, after = (LINK_RE.findall(re.sub(r"```[\s\S]*?```", "", t)) for t in (source, output))
        for original, target in zip(before, after, strict=True):
            if original.startswith(("https://", "http://", "mailto:", "#")):
                assert target == original
            elif original.startswith("assets/"):
                assert target == f"{raw}/wiki/{original}"
            elif original.endswith(".gh"):
                assert target == f"{raw}/{original.removeprefix('../')}"
            elif original.startswith("../"):
                assert target == f"{base}/blob/{sha}/{original[3:]}"
            elif original.endswith(".md"):
                assert target == f"{base}/wiki/{original[:-3]}"
            elif original == "./":
                assert target == f"{base}/tree/{sha}/wiki"
            else:
                assert target == f"{base}/blob/{sha}/wiki/{original}"


def test_wiki_publication_keeps_examples_and_rejects_broken_links():
    render = runpy.run_path(str(ROOT / "tools/wiki_builder/publish.py"))["render"]
    code = "`[example](missing.md)`\n```markdown\n[example](missing.md)\n```\n"
    source = code + '[home](Home.md#section "intro") [next](#next)'
    expected = code + '[home](https://github.com/a/b/wiki/Home#section "intro") [next](#next)'
    assert render(source, ROOT, "a/b", "main") == expected
    with pytest.raises(FileNotFoundError):
        render("[broken](missing.md)", ROOT, "a/b", "main")
    with pytest.raises(ValueError):
        render("[outside](../../)", ROOT, "a/b", "main")


def test_wiki_bf_component_names_match_official_catalog():
    catalog = build_catalog()["components"]
    valid_names = {item["Name"] for item in catalog}
    unknown: list[str] = []
    for md_file in _wiki_md_files():
        text = md_file.read_text(encoding="utf-8")
        cleaned = re.sub(r"```[\s\S]*?```", "", text)
        for comp_name in BF_COMP_RE.findall(cleaned):
            if comp_name not in valid_names:
                unknown.append(f"{md_file.name}: `{comp_name}`")
    assert not unknown, "Unknown Grasshopper component references in wiki:\n" + "\n".join(unknown)


def test_wiki_prose_style_and_no_table_prose():
    issues: list[str] = []
    for md_file in _wiki_md_files():
        raw = md_file.read_text(encoding="utf-8")
        cleaned = _strip_code_and_math(raw)

        for term in FORBIDDEN_META_TERMS:
            if term in cleaned:
                issues.append(f"{md_file.name}: forbidden meta term '{term}'")

        if "·" in cleaned:
            issues.append(f"{md_file.name}: contains informal middle-dot '·'")

        for lineno, line in enumerate(cleaned.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("#") and (":" in stripped or "：" in stripped):
                issues.append(f"{md_file.name}:{lineno}: colon in heading -> {stripped}")
            if re.search(r"\*\*[^*]+\*\*\s*[：:]", stripped):
                issues.append(f"{md_file.name}:{lineno}: bold-label colon style -> {stripped}")
            if "：" in stripped:
                issues.append(f"{md_file.name}:{lineno}: full-width colon '：' -> {stripped}")

            if stripped.startswith("|") and stripped.endswith("|"):
                if r"\|" in stripped:
                    issues.append(f"{md_file.name}:{lineno}: vertical bar inside table cell -> {stripped}")
                # Skip markdown separator rows like | :--- | :---: |
                if re.match(r"^\|\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|$", stripped):
                    continue
                cells = [c.strip() for c in stripped.strip("|").split("|")]
                for cell in cells:
                    visible = MD_LINK_VISIBLE_RE.sub(r"\1", cell).replace("`", "").strip()
                    if "。" in visible:
                        issues.append(f"{md_file.name}:{lineno}: full prose sentence inside table cell -> {visible}")
                    elif len(visible) > 56:
                        issues.append(f"{md_file.name}:{lineno}: overly long table cell ({len(visible)} chars) -> {visible}")
            elif "|" in stripped:
                issues.append(f"{md_file.name}:{lineno}: informal vertical bar '|' -> {stripped}")

    assert not issues, "Wiki prose/table style violations:\n" + "\n".join(issues)


def _validate_click_command(root_cmd: click.Command, args: list[str]) -> None:
    cmd = root_cmd
    ctx = click.Context(cmd)
    remaining = list(args)
    while isinstance(cmd, click.Group) and remaining:
        sub_name = remaining.pop(0)
        sub_cmd = cmd.get_command(ctx, sub_name)
        assert sub_cmd is not None, f"Unknown CLI subcommand '{sub_name}' in {args}"
        ctx = click.Context(sub_cmd, parent=ctx, info_name=sub_name)
        cmd = sub_cmd
    options = {flag for p in cmd.params for flag in p.opts + p.secondary_opts}
    for token in remaining:
        if token.startswith("-"):
            flag = token.split("=", 1)[0]
            assert flag in options, f"Unknown CLI flag '{flag}' for command '{cmd.name}' in {args}"


def test_wiki_cli_blocks_match_click_definitions():
    for md_file in _wiki_md_files():
        text = md_file.read_text(encoding="utf-8")
        for _, body in WIKI_CLI_RE.findall(text):
            for raw_line in body.splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or not line.startswith(PYTHON_PREFIX):
                    continue
                tokens = shlex.split(line[len(PYTHON_PREFIX):], posix=False)
                tokens = [t.strip('"').strip("'") for t in tokens]
                if len(tokens) >= 2 and tokens[0] == "-m" and tokens[1] == "butterfly":
                    _validate_click_command(butterfly_cli, tokens[2:])
                elif len(tokens) >= 2 and tokens[0] == "-m" and tokens[1] == "butterfly_schema":
                    _validate_click_command(schema_cli, tokens[2:])


def test_verified_cases_have_prose_intro_and_full_visual_assets():
    registry = _load_registry()
    verified = [c for c in registry["cases"] if c["status"] == "verified"]
    assert verified, "At least one verified case must exist in wiki/case_registry.json"

    for case in verified:
        page_path = WIKI_DIR / case["wiki_page"]
        assert page_path.is_file(), f"Verified case missing page: {case['wiki_page']}"
        text = page_path.read_text(encoding="utf-8")

        # Intro before first H2 must be prose, not a metadata table
        intro = text.split("\n## ", 1)[0]
        assert "|" not in intro, f"{case['wiki_page']} must open with prose introduction rather than a table"
        intro_body = "\n".join(ln for ln in intro.splitlines() if not ln.startswith("#")).strip()
        assert len(intro_body) >= 80, f"{case['wiki_page']} needs a substantive prose introduction"

        assets_dir = ROOT / case["assets_dir"]
        assert assets_dir.is_dir(), f"Verified case missing assets dir: {case['assets_dir']}"

        geom_svgs = sorted(assets_dir.glob("geom_*.svg"))
        mesh_pngs = sorted(assets_dir.glob("mesh_*.png"))
        field_svgs = sorted(assets_dir.glob("field_*.svg"))
        gh_pngs = sorted(assets_dir.glob("gh_snippet_*.png"))
        assert geom_svgs, f"{case['id']} must include Ladybug axonometric geometry SVG(s)"
        assert mesh_pngs, f"{case['id']} must include ParaView headless mesh PNG(s)"
        assert field_svgs, f"{case['id']} must include Ladybug Tools headless field SVG(s)"
        assert gh_pngs, f"{case['id']} must include compact Grasshopper snippet PNG(s)"

        for img in (*geom_svgs, *mesh_pngs, *field_svgs, *gh_pngs):
            assert img.name in text, f"{case['wiki_page']} does not embed asset {img.name}"
