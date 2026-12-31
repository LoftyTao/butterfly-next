"""Installer safety checks use only disposable directories and an isolated component server."""
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from butterfly_grasshopper import ghuser_builder as builder
from butterfly_grasshopper import install
from butterfly_grasshopper.install_files import FileChanges, digest


WINDOWS = pytest.mark.skipif(os.name != "nt", reason="NTFS junction behavior")


@pytest.fixture
def destination(tmp_path):
    return dict(user_site_packages=str(tmp_path / "site"), user_objects_dir=str(tmp_path / "objects"))


def _blocked(destination):
    preview = install.install_user_dev(**destination)
    assert not preview["can_apply"] and preview["conflicts"] and not preview["actions"]
    with pytest.raises(IOError, match="Installation blocked"):
        install.install_user_dev(**destination, dry_run=False)
    assert not Path(destination["user_objects_dir"]).exists()
    return preview


def test_wheel_or_partial_checkout_cannot_empty_existing_pth(destination, tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    pth = site / "butterfly_next_dev.pth"
    pth.write_bytes(b"my own paths\n")
    preview = _blocked(dict(destination, repo_root=str(tmp_path / "wheel")))
    assert "Incomplete source checkout" in preview["conflicts"][0]
    assert pth.read_bytes() == b"my own paths\n"


def test_second_junction_conflict_prevents_all_writes(destination, tmp_path, monkeypatch, capsys):
    site = tmp_path / "site"
    occupied = site / "butterfly_grasshopper"
    occupied.mkdir(parents=True)
    personal = occupied / "personal.py"
    personal.write_bytes(b"keep")
    preview = _blocked(destination)
    assert preview["junctions"][1]["status"] == "conflict"
    assert list(site.iterdir()) == [occupied]
    assert personal.read_bytes() == b"keep"
    monkeypatch.setattr(sys, "argv", ["install", "--site-packages", str(site),
                                      "--user-objects-dir", destination["user_objects_dir"]])
    with pytest.raises(SystemExit) as exc:
        install.main()
    assert exc.value.code == 1
    assert json.loads(capsys.readouterr().out)["conflicts"] == preview["conflicts"]


@pytest.mark.parametrize("data", [b"", b"import custom\n", b"\xffinvalid", b"D:\\former-repo\n"])
def test_foreign_pth_stays_intact(destination, tmp_path, data):
    site = tmp_path / "site"
    site.mkdir()
    pth = site / "butterfly_next_dev.pth"
    pth.write_bytes(data)
    _blocked(destination)
    assert list(site.iterdir()) == [pth]
    assert pth.read_bytes() == data


@WINDOWS
def test_different_junction_is_never_retargeted(destination, tmp_path):
    target = tmp_path / "my library"
    target.mkdir()
    link = tmp_path / "site/butterfly"
    install.create_windows_junction(str(link), str(target), dry_run=False)
    try:
        _blocked(destination)
        assert link.samefile(target)
        assert not (link.parent / "butterfly_next_dev.pth").exists()
    finally:
        link.rmdir()


@WINDOWS
def test_failure_after_link_creation_restores_seven_package_layout(destination, tmp_path, monkeypatch):
    site = tmp_path / "site"
    site.mkdir()
    pth = site / "butterfly_next_dev.pth"
    paths = install.discover_monorepo_package_paths()
    old = [p for p in paths if Path(p).name != "butterfly-solvers"]
    pth.write_bytes(("\r\n".join(old) + "\r\n").encode("utf-8"))
    original = pth.read_bytes()
    real_replace = FileChanges.replace

    def fail_after_write(*args):
        real_replace(*args)
        raise IOError("simulated write failure")

    with monkeypatch.context() as patch:
        patch.setattr(FileChanges, "replace", fail_after_write)
        with pytest.raises(IOError, match="simulated"):
            install.install_user_dev(**destination, dry_run=False)
    assert list(site.iterdir()) == [pth] and pth.read_bytes() == original
    assert not (tmp_path / "objects").exists()
    try:
        install.install_user_dev(**destination, dry_run=False)
        assert pth.read_text(encoding="utf-8").splitlines() == paths
    finally:
        for name, _ in install.IRONPYTHON_JUNCTION_PACKAGES:
            link = site / name
            if install._is_junction(str(link)):
                link.rmdir()


def test_rollback_keeps_concurrent_edits_and_recovers_other_files(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.write_bytes(b"original")
    second.write_bytes(b"original")
    with pytest.raises(IOError, match="Backups"):
        with FileChanges(str(tmp_path)) as changes:
            for path in (first, second):
                changes.replace(str(path), digest(b"original"), b"installed")
            second.write_bytes(b"personal")
            raise RuntimeError("trigger rollback")
    assert first.read_bytes() == b"original"
    assert second.read_bytes() == b"personal"
    assert [p.read_bytes() for p in Path(changes.scratch).iterdir()] == [b"original"]


def test_pth_symlink_is_never_followed(destination, tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    custom = tmp_path / "my_paths"
    custom.write_bytes(b"personal")
    link = site / "butterfly_next_dev.pth"
    try:
        link.symlink_to(custom)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Creating symlinks requires Developer Mode on this Windows host")
        raise
    assert "linked file" in _blocked(destination)["conflicts"][0]
    assert link.is_symlink() and custom.read_bytes() == b"personal"


class Server:
    def __init__(self):
        self.ObjectProxies = []
        self.fail = None

    def AddProxy(self, proxy):
        self.ObjectProxies.append(proxy)
        return True

    def RemoveCachedObject(self, location):
        proxy, = [p for p in self.ObjectProxies if p.Location == location]
        self.ObjectProxies.remove(proxy)
        return True

    def register(self, *args):
        path = Path(args[-1])
        if path.name == self.fail:
            return False
        desc = SimpleNamespace(Name=path.stem, Category="Butterfly")
        return self.AddProxy(SimpleNamespace(Location=str(path), Desc=desc))


@pytest.fixture
def host(tmp_path, monkeypatch):
    server = Server()
    state = SimpleNamespace(root=tmp_path / "objects", server=server, names=["BF A", "BF B"],
                            version=b"v1", fail=None)

    def plan(output_root, package_root):
        return [dict(name=name, category="Butterfly", tab_folder="butterfly",
                     ghuser_path=str(Path(output_root) / "butterfly" / (name + ".ghuser")))
                for name in state.names]

    def render(system, gh, server, item):
        if state.fail == item["name"]:
            raise IOError("simulated export failure")
        Path(item["ghuser_path"]).write_bytes(state.version + item["name"].encode())

    runtime = SimpleNamespace(Instances=SimpleNamespace(ComponentServer=server))
    monkeypatch.setattr(builder, "_load_rhino_gh_runtime", lambda: (None, None, runtime, None))
    monkeypatch.setattr(builder, "_register_user_object_proxy", server.register)
    monkeypatch.setattr(builder, "_build_single_user_object", render)
    monkeypatch.setattr(builder, "build_user_object_plan", plan)
    state.build = lambda **kwargs: builder.build_all_user_objects(output_root=str(state.root), **kwargs)
    state.tab = state.root / "butterfly"
    state.receipt = state.root / builder.RECEIPT_NAME
    return state


def _snapshot(host):
    return ({p: p.read_bytes() for p in host.root.rglob("*") if p.is_file()},
            {p.Location: id(p) for p in host.server.ObjectProxies})


def test_cleanup_requires_recorded_unchanged_file_and_exact_proxy_path(host):
    host.names.append("BF Edited")
    host.build()
    legacy = host.root / "bf_foam"
    legacy.mkdir()
    old = legacy / "BF Legacy.ghuser"
    old.write_bytes(b"old")
    receipt = json.loads(host.receipt.read_bytes())
    receipt["files"]["bf_foam/BF Legacy.ghuser"] = digest(b"old")
    host.receipt.write_text(json.dumps(receipt), encoding="utf-8")
    personal = [host.tab / "BF Custom.ghuser", legacy / "BF Custom.ghuser",
                legacy / "Personal.ghuser", host.tab / "BF Edited.ghuser"]
    for path in personal:
        path.write_bytes(b"personal")
    sibling = host.root.with_name("objects-other") / "BF Sibling.ghuser"
    host.server.register(sibling)
    host.server.register(personal[0])
    host.names = ["BF A"]
    assert not host.build(clean_legacy=False)["cleaned_legacy"]
    result = host.build()
    retired = host.tab / "BF B.ghuser"
    assert set(result["cleaned_legacy"]) == {str(retired), str(old)}
    assert result["preserved_legacy"] == [str(personal[-1])]
    assert not retired.exists() and not old.exists()
    assert all(path.read_bytes() == b"personal" for path in personal)
    assert {p.Location for p in host.server.ObjectProxies} == {
        str(host.tab / "BF A.ghuser"), str(sibling), str(personal[0]), str(personal[-1])}


@pytest.mark.parametrize("failure", ["edited", "export", "register", "foreign", "corrupt", "escape"])
def test_failure_preserves_files_receipt_and_registered_proxies(host, failure):
    host.build()
    host.version = b"v2"
    if failure == "edited":
        (host.tab / "BF B.ghuser").write_bytes(b"custom")
    elif failure == "export":
        host.fail = "BF B"
    elif failure == "register":
        host.server.fail = "BF B.ghuser"
    elif failure == "foreign":
        host.names.append("BF Other")
        host.server.register(host.root.with_name("objects-other") / "BF Other.ghuser")
    elif failure == "corrupt":
        host.receipt.write_bytes(b"invalid json")
    elif failure == "escape":
        data = json.loads(host.receipt.read_bytes())
        data["files"]["butterfly/../../BF Outside.ghuser"] = digest(b"custom")
        host.receipt.write_text(json.dumps(data))
    before = _snapshot(host)
    with pytest.raises((ValueError, IOError, RuntimeError)):
        host.build()
    assert _snapshot(host) == before


def test_legacy_names_are_insufficient_for_adoption(host, monkeypatch):
    host.tab.mkdir(parents=True)
    target = host.tab / "BF B.ghuser"
    target.write_bytes(b"personal")
    with pytest.raises(IOError, match="Unmanaged"):
        host.build()
    assert not host.receipt.exists() and not host.server.ObjectProxies
    assert list(host.tab.iterdir()) == [target] and target.read_bytes() == b"personal"
    monkeypatch.setattr(builder, "_archive_content", lambda path: Path(path).read_bytes())
    target.write_bytes(b"v1BF B")
    assert host.build()["registered_proxies"] == 2
    assert json.loads(host.receipt.read_bytes())["files"]["butterfly/BF B.ghuser"] == digest(b"v1BF B")


@pytest.mark.parametrize("names", [[], ["BF A", "BF a"], ["BF ../Escape"]])
def test_invalid_or_empty_plan_never_retires_objects(host, names):
    host.build()
    before = _snapshot(host)
    host.names = names
    with pytest.raises(ValueError):
        host.build()
    assert _snapshot(host) == before


@WINDOWS
def test_redirected_tab_is_never_written_or_cleaned(host, tmp_path):
    outside = tmp_path / "private"
    outside.mkdir()
    personal = outside / "BF Personal.ghuser"
    personal.write_bytes(b"keep")
    install.create_windows_junction(str(host.tab), str(outside), dry_run=False)
    try:
        with pytest.raises(IOError, match="ordinary directory"):
            host.build()
        assert not host.receipt.exists() and not host.server.ObjectProxies
        assert list(outside.iterdir()) == [personal] and personal.read_bytes() == b"keep"
    finally:
        host.tab.rmdir()


def test_default_site_packages_avoids_hijacking_program_files_lbt(tmp_path):
    home = tmp_path / "home"
    prog = tmp_path / "Program Files"
    appdata = tmp_path / "AppData" / "Roaming"
    sys_py = prog / "ladybug_tools" / "python" / "python.exe"
    sys_py.parent.mkdir(parents=True)
    sys_py.write_bytes(b"")

    chosen = install._default_user_site_packages(
        home_dir=str(home),
        program_files=str(prog),
        appdata=str(appdata),
        is_windows=True,
    )
    assert Path(chosen) == appdata / "McNeel" / "Rhinoceros" / "8.0" / "scripts"

    # If the user actually has a full user-space LBT Python runtime, keep using it.
    user_py = home / "ladybug_tools" / "python" / "python.exe"
    user_py.parent.mkdir(parents=True)
    user_py.write_bytes(b"")
    chosen_user = install._default_user_site_packages(
        home_dir=str(home),
        program_files=str(prog),
        appdata=str(appdata),
        is_windows=True,
    )
    assert Path(chosen_user) == home / "ladybug_tools" / "python" / "Lib" / "site-packages"


def test_default_site_packages_prefers_rhino_scripts_when_no_user_lbt(tmp_path):
    home = tmp_path / "home"
    prog = tmp_path / "Program Files"
    appdata = tmp_path / "AppData" / "Roaming"
    chosen = install._default_user_site_packages(
        home_dir=str(home),
        program_files=str(prog),
        appdata=str(appdata),
        is_windows=True,
    )
    assert Path(chosen) == appdata / "McNeel" / "Rhinoceros" / "8.0" / "scripts"


def test_bundled_user_objects_match_component_plan():
    plan = builder.build_user_object_plan()
    present, missing = builder.discover_packaged_user_objects()
    assert missing == []
    assert len(present) == len(plan) == 70
    assert set(present.keys()) == {item["name"] for item in plan}
    for path in present.values():
        assert Path(path).stat().st_size > 100


def test_install_copies_bundled_ghuser_and_guards_edited_files(destination, tmp_path):
    site = Path(destination["user_site_packages"])
    objects = Path(destination["user_objects_dir"])
    preview = install.install_user_dev(**destination)
    assert preview["can_apply"] is True
    assert preview["user_objects_mode"] == "packaged"
    assert preview["user_objects_count"] == 70
    assert preview["user_objects_installed"] is False
    assert not objects.exists()

    try:
        applied = install.install_user_dev(**destination, dry_run=False)
        assert applied["user_objects_installed"] is True
        assert applied["user_objects_count"] == 70
        tab_dir = objects / "butterfly"
        receipt_path = objects / builder.RECEIPT_NAME
        assert len(list(tab_dir.glob("*.ghuser"))) == 70
        assert receipt_path.is_file()
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        assert len(receipt["files"]) == 70

        # Idempotent re-apply succeeds cleanly.
        reapplied = install.install_user_dev(**destination, dry_run=False)
        assert reapplied["can_apply"] is True
        assert reapplied["user_objects_installed"] is True

        # Add a retired legacy entry and verify clean_legacy removes unchanged files only.
        retired = tab_dir / "BF Retired.ghuser"
        retired.write_bytes(b"retired-v1")
        edited_retired = tab_dir / "BF Edited Retired.ghuser"
        edited_retired.write_bytes(b"user-edited")
        receipt["files"]["butterfly/BF Retired.ghuser"] = digest(b"retired-v1")
        receipt["files"]["butterfly/BF Edited Retired.ghuser"] = digest(b"original-v1")
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")

        cleaned = install.install_user_dev(**destination, dry_run=False)
        assert cleaned["cleaned_legacy"] == [str(retired)]
        assert cleaned["preserved_legacy"] == [str(edited_retired)]
        assert not retired.exists()
        assert edited_retired.read_bytes() == b"user-edited"

        # Editing a managed active component blocks installation without overwriting it.
        bf_face = tab_dir / "BF Face.ghuser"
        bf_face.write_bytes(b"custom-edit")
        blocked = install.install_user_dev(**destination)
        assert blocked["can_apply"] is False
        assert any("Unmanaged or edited" in c for c in blocked["conflicts"])
        with pytest.raises(IOError, match="Installation blocked"):
            install.install_user_dev(**destination, dry_run=False)
        assert bf_face.read_bytes() == b"custom-edit"
    finally:
        for name in ("butterfly", "butterfly_grasshopper"):
            link = site / name
            if os.path.lexists(str(link)) and install._is_junction(str(link)):
                os.rmdir(str(link))


@WINDOWS
def test_install_updates_rhino_ironpython_search_paths_idempotently(destination, tmp_path):
    site = Path(destination["user_site_packages"])
    settings_xml = tmp_path / "IronPython" / "settings" / "settings-Scheme__Default.xml"
    settings_xml.parent.mkdir(parents=True)
    settings_xml.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<settings id="2.0">\n'
        '  <settings>\n'
        '    <entry key="SearchPaths">C:\\existing\\path</entry>\n'
        '  </settings>\n'
        '</settings>\n',
        encoding="utf-8",
    )

    try:
        preview = install.install_user_dev(
            **destination,
            rhino_settings_file=str(settings_xml),
        )
        assert preview["can_apply"] is True
        assert preview["rhino_search_path_file"] == str(settings_xml)
        assert preview["rhino_search_path_updated"] is False

        applied = install.install_user_dev(
            **destination,
            dry_run=False,
            rhino_settings_file=str(settings_xml),
        )
        assert applied["rhino_search_path_updated"] is True
        updated_text = settings_xml.read_text(encoding="utf-8")
        assert "C:\\existing\\path;" + str(site) in updated_text

        # Second run sees the path already present and leaves XML untouched.
        reapplied = install.install_user_dev(
            **destination,
            dry_run=False,
            rhino_settings_file=str(settings_xml),
        )
        assert reapplied["rhino_search_path_file"] is None
        assert reapplied["rhino_search_path_updated"] is False
    finally:
        for name in ("butterfly", "butterfly_grasshopper"):
            link = site / name
            if os.path.lexists(str(link)) and install._is_junction(str(link)):
                os.rmdir(str(link))


def test_build_all_user_objects_sync_package_dir(host, tmp_path):
    pkg_root = tmp_path / "pkg_root"
    result = host.build(package_root=str(pkg_root), sync_package_dir=True)
    assert len(result["synced_package_files"]) == 2
    for name in ("BF A", "BF B"):
        bundled = pkg_root / "butterfly" / "user_objects" / (name + ".ghuser")
        assert bundled.read_bytes() == b"v1" + name.encode()


def test_rhino_export_script_injects_sys_path():
    script = install.generate_rhino_ghuser_export_script()
    assert "sys.path.insert(0" in script
    assert "butterfly-core" in script
    assert "butterfly-grasshopper" in script
    assert "build_all_user_objects" in script
