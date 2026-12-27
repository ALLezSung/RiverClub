"""Keep the checkout, deployed assets and release archives consistent."""

import errno
import hashlib
from zipfile import ZipFile

import pytest

from scripts.package_release import REQUIRED, VERSION, project, publish
from tests import offline_qa


@pytest.fixture
def tree(tmp_path):
    public = "frontend/public/audio/clips.json"
    files = [
        *REQUIRED,
        "frontend/dist/index.html",
        public,
        public.replace("public", "dist"),
        "training/reports/arena.json",
        "licenses/third-party/README.md",
        "backend/poker/game.py",
    ]
    for name in files:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fixture")
    return tmp_path, set(files)


def test_package_excludes_private_data_and_temporary_files(tree):
    root, expected = tree
    for name in (
        "data/river.db",
        "data/profile.json",
        "backend/.local/prefs.json",
        "backend/.env",
        "backend/poker/state.db",
        "backend/poker/__pycache__/test.py",
        ".review/qa/career.json",
        ".backup/previous.json",
        "assets/masters/original.wav",
        "frontend/node_modules/secret.json",
    ):
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"excluded")
    assert set(project(root)) == expected


@pytest.mark.parametrize("problem", ["stale", "removed", "missing"])
def test_public_assets_match_in_both_directions(tree, problem):
    root, _ = tree
    deployed = root / "frontend/dist/audio/clips.json"
    if problem == "stale":
        deployed.write_bytes(b"incorrect")
    elif problem == "removed":
        (root / "frontend/public/audio/clips.json").unlink()
    else:
        deployed.unlink()
    with pytest.raises(ValueError, match=r"Rebuild the frontend for audio/clips"):
        project(root)


def test_both_archives_share_source_and_match_their_checksums(tree):
    root, _ = tree
    dest = root / "release"
    source = project(root)
    runtime = {"runtime/python.exe": root / "README.md"}
    publish(dest, source, runtime)
    manifest = dest / f"River-Club-v{VERSION}-SHA256.txt"
    hashes = dict(line.split()[::-1] for line in manifest.read_text().splitlines())
    assert len(hashes) == 2
    for filename, expected in hashes.items():
        artifact = dest / filename
        assert hashlib.sha256(artifact.read_bytes()).hexdigest() == expected
        members = source if filename.endswith("-source.zip") else source | runtime
        with ZipFile(artifact) as z:
            assert set(z.namelist()) == {"River-Club/" + key for key in members}
            for name, path in members.items():
                assert z.read("River-Club/" + name) == path.read_bytes()


def test_failed_portable_build_keeps_previous_source_and_manifest(tree):
    root, _ = tree
    dest = root / "release"
    source = project(root)
    publish(dest, source, {"runtime/python.exe": root / "README.md"})
    previous = {f.name: f.read_bytes() for f in dest.iterdir()}
    (root / "README.md").write_text("new source")
    with pytest.raises(FileNotFoundError):
        publish(dest, source, {"runtime/python.exe": root / "missing"})
    assert {f.name: f.read_bytes() for f in dest.iterdir()} == previous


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
