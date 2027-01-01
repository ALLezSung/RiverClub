"""Exercise each edition against a checkout containing private and stale files."""

import errno
import hashlib
import json
import socket
from zipfile import ZipFile

import pytest

from scripts import play
from scripts.package_release import MANIFEST, PREFIX, archive, publish
from scripts.release_files import (
    GROUPS,
    ROOT,
    TARGETS,
    frontend,
    player,
    safe_name,
    source,
    version,
)
from tests import offline_qa


def put(tree, name, content=b"fixture"):
    path = tree / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


@pytest.fixture
def tree(tmp_path):
    for group in GROUPS.values():
        for key in group:
            put(tmp_path, key)
    put(tmp_path, "VERSION", version().encode())
    for name in ("package.json", "package-lock.json"):
        put(tmp_path, "frontend/" + name, (ROOT / "frontend" / name).read_bytes())
    return tmp_path


@pytest.fixture
def built(tree):
    dist = tree / "frontend/dist"
    put(
        dist,
        "index.html",
        b'<script src="/assets/a-12345678.js"></script><link href="/assets/a-12345678.css">',
    )
    data = {
        "index.html": {
            "isEntry": True,
            "file": "assets/a-12345678.js",
            "css": ["assets/a-12345678.css"],
            "assets": ["assets/b-12345678.woff2"],
            "dynamicImports": ["renderer"],
        },
        "renderer": {"file": "assets/gl-12345678.js", "imports": ["index.html"]},
    }
    put(dist, ".vite/manifest.json", json.dumps(data).encode())
    put(
        dist,
        "assets/a-12345678.js",
        json.dumps(version()).encode() + b';import("./gl-12345678.js")',
    )
    put(dist, "assets/gl-12345678.js")
    put(dist, "assets/a-12345678.css", b"url(/assets/b-12345678.woff2)")
    put(dist, "assets/b-12345678.woff2")
    for key in GROUPS["media"]:
        put(dist, key.removeprefix("frontend/public/"))
    return tree


def runtime(root, target="Windows-x64"):
    return {
        (
            "runtime/python.exe"
            if target == "Windows-x64"
            else "runtime/bin/python3.14"
        ): root / "README.md"
    }


def test_source_checkout_has_complete_lists_without_dev_install(tree):
    expected = source(tree)
    assert set(expected) == {key for group in GROUPS.values() for key in group}
    assert not any(
        k.startswith(("frontend/dist/", "runtime/", "assets/")) for k in expected
    )
    assert not any(
        k.startswith("docs/River-Club-v") and k.endswith(".html") for k in expected
    )
    assert {"LICENSE", "NOTICE"} <= expected.keys()
    assert "frontend/public/audio/foley.wav" in expected
    assert {
        "frontend/src/ui/Slider.tsx",
        "frontend/src/ui/slider.css",
        "frontend/src/ui/Standings.tsx",
    } <= expected.keys()
    assert "tests/fixtures/v01.json" in expected
    assert "training/reports/arena.json" in expected
    assert "scripts/release_runtime.json" in expected
    assert ".github/workflows/release.yml" in expected
    assert set(source()) == set(expected)


@pytest.mark.parametrize("target", TARGETS)
def test_player_contains_original_license_and_notices(built, target):
    files = player(built, target, runtime(built, target))
    for key in ("LICENSE", "NOTICE", "licenses/third-party/README.md"):
        assert files["game/" + key] == built / key


def test_reviewed_tree_covers_all_live_code():
    approved = set(source())
    for folder in ("backend", "frontend/src", "scripts", "training", "tests"):
        for path in (ROOT / folder).rglob("*"):
            if (
                path.suffix
                in {".py", ".tsx", ".css", ".ts", ".ps1", ".bat", ".command"}
                and path.is_file()
            ):
                assert path.relative_to(ROOT).as_posix() in approved
    assert {
        p.relative_to(ROOT).as_posix()
        for p in (ROOT / "frontend/public/audio").glob("*")
        if p.is_file()
    } == set(GROUPS["media"])


def test_unreviewed_and_sensitive_files_never_enter_either_build(built):
    for name in [
        "data/river.db",
        "data/profile.json",
        "backend/.local/prefs.json",
        "backend/.env",
        "backend/poker/state.db",
        "backend/poker/credentials.json",
        "backend/poker/__pycache__/test.py",
        "backend/poker/private.py",
        ".review/qa/career.json",
        ".backup/previous.json",
        ".git/config",
        "assets/masters/original.wav",
        "frontend/node_modules/secret.json",
        "frontend/dist/audio/throwaway.wav",
        "frontend/dist/assets/leak-12345678.js",
        "frontend/public/keys.json",
        "frontend/src/local.ts",
        "scripts/test_token.py",
        "docs/local-notes.md",
        "training/reports/personal.json",
    ]:
        put(built, name, b"excluded")
    for files in (source(built), player(built, "Windows-x64", runtime(built))):
        assert all(p.read_bytes() != b"excluded" for p in files.values())


@pytest.mark.parametrize(
    "name",
    [
        "backend/poker/agents/policy.json",
        "backend/poker/agents/v2/policy_v2.json",
        "LICENSE",
        "NOTICE",
        "licenses/third-party/python/uvicorn/LICENSE.md",
        "scripts/play.py",
        "frontend/dist/assets/gl-12345678.js",
        "frontend/dist/assets/b-12345678.woff2",
        "frontend/dist/.vite/manifest.json",
        "frontend/public/audio/clips.json",
        "frontend/dist/audio/clips.json",
    ],
)
def test_missing_required_inputs_abort_the_player_build(built, name):
    (built / name).unlink()
    with pytest.raises(ValueError, match="Missing or linked"):
        player(built, "Windows-x64", runtime(built))


def test_stale_audio_and_mismatched_vite_index(built):
    put(built, "frontend/dist/audio/clips.json", b"outdated")
    with pytest.raises(ValueError, match="Rebuild the frontend for audio/clips"):
        frontend(built)
    put(built, "frontend/dist/index.html", b"wrong entry")
    with pytest.raises(ValueError, match="manifest disagree"):
        frontend(built)


def test_player_rejects_an_outdated_build(built):
    # A longer patch number can contain the entire requested version.
    stale = json.dumps(version() + "0").encode()
    put(built, "frontend/dist/assets/a-12345678.js", stale)
    with pytest.raises(ValueError, match="version is stale"):
        frontend(built)


def test_manifest_does_not_allow_unresolved_or_private_inputs(built):
    p = built / "frontend/dist/.vite/manifest.json"
    data = json.loads(p.read_bytes())
    data["renderer"]["file"] = "../.env"
    p.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Unexpected Vite asset"):
        frontend(built)
    del data["renderer"]
    p.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Unresolved Vite import"):
        frontend(built)


@pytest.mark.parametrize("target", TARGETS)
def test_each_player_edition_has_only_one_launcher_and_runtime(built, target):
    files = player(built, target, runtime(built, target))
    assert {k for k in files if "/" not in k} == {TARGETS[target][0], "玩家说明.txt"}
    assert (
        "game/launch.py" in files
        and "game/frontend/dist/assets/gl-12345678.js" in files
    )
    assert "game/backend/poker/agents/v2/policy_v2.json" in files
    assert not any(
        any(
            token in k
            for token in (
                "scripts/",
                "frontend/public/",
                ".vite/",
                ".git",
                "tests/",
                "training/",
                ".tsx",
                "package-lock",
                "requirements",
            )
        )
        for k in files
    )
    assert sum(k.endswith(".wav") for k in files) == 4
    out = built / f"{target}.zip"
    archive(files, out)
    with ZipFile(out) as z:
        if target.startswith("macOS"):
            for key in ("Start.command", "game/runtime/bin/python3.14"):
                assert (z.getinfo("River-Club/" + key).external_attr >> 16) & 0o111


def test_version_and_release_metadata(tree):
    assert version(tree) == version()
    put(tree, "frontend/package.json", b'{"version":"99.88.77"}')
    with pytest.raises(ValueError, match="version"):
        version(tree)


@pytest.mark.parametrize(
    "name", ["", "/abs", "./x", "a//b", "a/../b", "C:/data", "a\\b", "file:ads", "x."]
)
def test_unsafe_names(name):
    with pytest.raises(ValueError):
        safe_name(name)


def test_archive_reproducible_and_case_safe(tree):
    first = tree / "1.zip"
    second = tree / "2.zip"
    items = source(tree)
    archive(items, first)
    archive(dict(reversed(items.items())), second)
    assert first.read_bytes() == second.read_bytes()
    with pytest.raises(ValueError, match="colliding"):
        archive({"A": first, "a": first}, second)


def test_independent_archives_share_checksums_only_for_the_current_platforms(built):
    dest = built / "release"
    packages = {
        "Windows-x64": player(built, "Windows-x64", runtime(built)),
        "source": source(built),
    }
    publish(dest, packages)
    hashes = dict(
        line.split()[::-1] for line in (dest / MANIFEST).read_text().splitlines()
    )
    assert set(hashes) == {f"{PREFIX}-{kind}.zip" for kind in packages}
    for target, files in packages.items():
        filename = f"{PREFIX}-{target}.zip"
        artifact = dest / filename
        assert hashlib.sha256(artifact.read_bytes()).hexdigest() == hashes[filename]
        with ZipFile(artifact) as z:
            assert set(z.namelist()) == {"River-Club/" + key for key in files}
            for key, path in files.items():
                assert z.read("River-Club/" + key) == path.read_bytes()
    with pytest.raises(ValueError, match="empty output"):
        publish(dest, {"source": source(built)})


def test_failed_build_or_rename_preserves_existing_packages(tree, monkeypatch):
    dest = tree / "release"
    packages = {"source": source(tree), "Windows-x64": runtime(tree)}
    publish(dest, packages)
    previous = {f.name: f.read_bytes() for f in dest.iterdir()}
    put(tree, "README.md", b"updated")
    with pytest.raises(FileNotFoundError):
        publish(
            dest, packages | {"Windows-x64": {"runtime/python.exe": tree / "missing"}}
        )
    assert {f.name: f.read_bytes() for f in dest.iterdir()} == previous

    from scripts import package_release

    rename = package_release.os.replace

    def fail_late(src, dst):
        if dst == dest / MANIFEST and src.name == MANIFEST:
            raise PermissionError("locked")
        rename(src, dst)

    monkeypatch.setattr(package_release.os, "replace", fail_late)
    with pytest.raises(PermissionError, match="locked"):
        publish(dest, packages)
    assert {f.name: f.read_bytes() for f in dest.iterdir()} == previous


def test_launcher_does_not_silently_open_another_version(monkeypatch, capsys):
    opened = []
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(play.sys, "path", list(play.sys.path))
    monkeypatch.setattr(play.sys, "argv", ["launch.py"])
    monkeypatch.setattr(play.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(play.webbrowser, "open", opened.append)
    monkeypatch.setattr(play, "running", lambda: "0.0.0")
    monkeypatch.setattr("builtins.input", lambda prompt: "")
    play.serve(ROOT)
    output = capsys.readouterr().out
    assert "0.0.0" in output and version() in output and not opened
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    play.serve(ROOT)
    assert opened == [play.URL]


def test_probe_rejects_a_live_listener_then_accepts_restart(monkeypatch):
    # Close the server side first to leave a connection in TIME_WAIT on macOS.
    with socket.create_server(("127.0.0.1", 0)) as listener:
        address = listener.getsockname()
        monkeypatch.setattr(offline_qa, "ADDRESS", address)
        with pytest.raises(OSError):
            offline_qa.check_available()
        with socket.create_connection(address, timeout=3) as client:
            conn, _ = listener.accept()
            with conn:
                conn.shutdown(socket.SHUT_WR)
                assert client.recv(1) == b""
    offline_qa.wait_until_stopped()
    offline_qa.check_available()


def test_probe_never_swallows_unrelated_errors(monkeypatch):
    def denied():
        raise PermissionError(errno.EACCES, "access denied")

    monkeypatch.setattr(offline_qa, "check_available", denied)
    with pytest.raises(PermissionError):
        offline_qa.wait_until_stopped()


def test_wait_for_own_listener_to_stop(monkeypatch):
    attempts = []

    def delayed_shutdown():
        attempts.append(1)
        if len(attempts) == 1:
            raise OSError(errno.EADDRINUSE, "worker still closing")

    monkeypatch.setattr(offline_qa, "check_available", delayed_shutdown)
    offline_qa.wait_until_stopped()
    assert len(attempts) == 2


def test_initially_occupied_game_port_is_never_reused(monkeypatch, tmp_path):
    def already_running():
        raise OSError(errno.EADDRINUSE, "another game")

    monkeypatch.setattr(offline_qa, "check_available", already_running)
    with pytest.raises(OSError, match="another game"):
        with offline_qa.server(tmp_path, tmp_path):
            pytest.fail("should not touch the running game")
