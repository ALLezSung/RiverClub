"""The app version is independent from saved-game and policy schema versions."""

import json
import re
from shutil import copyfile

import pytest

from backend.poker.api import APP_VERSION
from scripts.release_files import ROOT, version
from scripts.release_version import SCREENSHOTS, check, sync


@pytest.fixture
def mirrors(tmp_path):
    for key in (
        "VERSION",
        "frontend/package.json",
        "frontend/package-lock.json",
        "docs/玩家说明.txt",
        "README.md",
        "docs/CHANGELOG.md",
        "docs/RELEASE.md",
        "docs/发行.md",
    ):
        (tmp_path / key).parent.mkdir(exist_ok=True, parents=True)
        copyfile(ROOT / key, tmp_path / key)
    return tmp_path


def test_application_and_publication_agree():
    assert check() == "v" + APP_VERSION


@pytest.mark.parametrize("bad", ["1.1", "1.0.0-beta", "01.2.3", "1.2.3.4", "v1.2.3"])
def test_version_rejects_invalid_numbers(mirrors, bad):
    (mirrors / "VERSION").write_text(bad, encoding="ascii")
    with pytest.raises(ValueError, match="version"):
        version(mirrors)


def test_nested_npm_lock_mismatch_stops_build(mirrors):
    lock = mirrors / "frontend/package-lock.json"
    data = json.loads(lock.read_bytes())
    data["packages"][""]["version"] = "99.9.8"
    lock.write_text(json.dumps(data), encoding="utf8")
    with pytest.raises(ValueError, match="version"):
        version(mirrors)


def test_sync_does_not_bump_dependencies_or_history(mirrors):
    (mirrors / "VERSION").write_text("9.8.7\n", encoding="ascii")
    lock = mirrors / "frontend/package-lock.json"
    before = json.loads(lock.read_bytes())["packages"]
    sync(mirrors)
    assert version(mirrors) == "9.8.7"
    assert (
        (mirrors / "docs/玩家说明.txt")
        .read_text(encoding="utf8")
        .startswith("River Club 9.8.7 ")
    )
    after = json.loads(lock.read_bytes())["packages"]
    before.pop("")
    after.pop("")
    assert before and before == after
    assert (mirrors / "docs/CHANGELOG.md").read_bytes() == (
        ROOT / "docs/CHANGELOG.md"
    ).read_bytes()
    with pytest.raises(ValueError, match="README"):
        check(mirrors)


def test_wrong_changelog_version_fails(mirrors):
    (mirrors / "docs/CHANGELOG.md").write_text("## v1.2.3", encoding="utf8")
    with pytest.raises(ValueError, match="changelog"):
        check(mirrors)


def test_wrong_release_links_fail(mirrors):
    path = mirrors / "docs/RELEASE.md"
    path.write_text(
        path.read_text(encoding="utf8").replace("macOS-arm64.zip", "macOS-x64.zip"),
        encoding="utf8",
    )
    with pytest.raises(ValueError, match="download link"):
        check(mirrors)


def test_public_document_links_and_source_boundaries():
    from scripts.release_files import source

    contents = source()
    for name, path in contents.items():
        if path.suffix != ".md" or name.startswith("licenses/"):
            continue
        body = path.read_text(encoding="utf8")
        for url in re.findall(r"\]\(([^)]+)\)", body):
            if url.startswith(("https://", "http://", "#")):
                continue
            target = (path.parent / url.partition("#")[0]).resolve().relative_to(ROOT)
            if target.as_posix() in SCREENSHOTS:
                continue  # Published via Git, omitted in developer archives.
            assert target.as_posix() in contents or any(
                k.startswith(target.as_posix() + "/") for k in contents
            ), (name, url)
    assert {
        "AGENTS.md",
        "docs/CONTRIBUTING.md",
        "docs/测试.md",
        "docs/发行.md",
    } <= contents.keys()
    for key in contents:
        assert not key.startswith(
            (".archive/", ".backup/", ".review/", "assets/masters/", "data/")
        )
        assert key != "docs/plan.md" and not key.startswith("docs/验收")
