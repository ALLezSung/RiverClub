"""Check the artifact contract without GitHub access or a local portable runtime."""

import hashlib
import re
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

import pytest

from scripts import check_project, ci_release, release_files, verify_portable
from scripts.package_release import MANIFEST, PREFIX, VERSION, archive
from scripts.release_files import ROOT, TARGETS


def test_recompression_preserves_source_but_changed_files_and_modes_fail(tmp_path):
    original = tmp_path / "input.zip"
    other = tmp_path / "rebuilt.zip"
    archive({"scripts/player.command": Path(__file__)}, original)

    def rebuild(*, mode=0o100755, change=b""):
        with ZipFile(original) as src, ZipFile(other, "w") as dest:
            [info] = src.infolist()
            info.external_attr = mode << 16
            dest.writestr(info, src.read(info) + change, compress_type=ZIP_STORED)

    rebuild()
    assert original.read_bytes() != other.read_bytes()
    assert ci_release.same_source(original, other)
    rebuild(mode=0o100644)
    assert not ci_release.same_source(original, other)
    rebuild(change=b"changed")
    assert not ci_release.same_source(original, other)


def test_native_l3_checks_the_extracted_tree_against_the_input_zip(
    tmp_path, monkeypatch
):
    path = tmp_path / f"{PREFIX}-source.zip"
    copied = tmp_path / "script.py"
    copied.write_bytes(b"expected")
    files = {"VERSION": ROOT / "VERSION", "script.py": copied}
    archive(files, path)
    monkeypatch.setattr(verify_portable, "source", lambda: files)
    monkeypatch.setattr(release_files, "source", lambda: files)
    check_project.verify_source(path)
    copied.write_bytes(b"modified")
    with pytest.raises(ValueError, match="content mismatch"):
        check_project.verify_source(path)


def test_ref_gate_keeps_branch_builds_private():
    ref = ci_release.validate_ref
    ref("branch", "main", "artifacts")
    for delivery in ("artifacts", "draft", "publish"):
        ref("tag", "v" + VERSION, delivery)
    with pytest.raises(ValueError):
        ref("branch", "main", "publish")
    with pytest.raises(ValueError):
        ref("tag", "v0.0.0", "draft")


@pytest.mark.parametrize(
    ("os_name", "arch", "expected"),
    [
        ("Darwin", "x86_64", "macOS-x64"),
        ("Darwin", "arm64", "macOS-arm64"),
        ("Windows", "AMD64", "Windows-x64"),
    ],
)
def test_native_architecture(monkeypatch, os_name, arch, expected):
    monkeypatch.setattr(ci_release.platform, "system", lambda: os_name)
    monkeypatch.setattr(ci_release.platform, "machine", lambda: arch)
    assert ci_release.native_target() == expected
    monkeypatch.setattr(ci_release.platform, "machine", lambda: "unknown")
    with pytest.raises(ValueError):
        ci_release.native_target()


def test_release_workflow_is_pinned_and_write_is_scoped():
    data = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf8")
    pre, post = data.split("\n  release:\n")
    assert (
        "workflow_dispatch:" in pre and "tags:" in pre and "default: artifacts" in pre
    )
    assert "contents: read" in pre and "contents: write" not in pre
    assert "contents: write" in post and "actions/checkout@" not in post
    assert "github.ref_type == 'tag'" in post
    assert "--verify-tag" in post and "--draft" in post and "== publish" in post
    assert not re.search(r"(?m)^\s*-\s*uses:\s*(?!\S+@[a-f0-9]{40}\b)\S", data)
    assert "scripts.check_archive" in pre
    assert "--notes-file" in post and "docs/RELEASE.md" in post
    assert (
        "--prerelease=false --latest" in post
        and "Published releases cannot be replaced" in post
    )
    assert "$id/assets" in post and post.index("$id/assets") < post.index(
        "--draft=false"
    )
    assert set(re.findall(r"- target: ([\w-]+)", data)) == set(TARGETS)


def test_aggregate_accepts_only_all_four_checked_archives(tmp_path, monkeypatch):
    called = []
    monkeypatch.setattr(
        ci_release, "inspect_archive", lambda path, kind: called.append(kind)
    )
    incoming = tmp_path / "jobs"
    for name in TARGETS:
        d = incoming / ("native-" + name)
        d.mkdir(parents=True)
        hashes = []
        for target in [name, "source"] if name == "Windows-x64" else [name]:
            z = d / f"{PREFIX}-{target}.zip"
            body = target.encode("ascii")
            z.write_bytes(body)
            hashes.append(hashlib.sha256(body).hexdigest() + "  " + z.name)
        (d / MANIFEST).write_text("\n".join(hashes) + "\n")
    out = tmp_path / "combined"
    ci_release.collect(incoming, out)
    assert set(called) == set(TARGETS) | {"source"}
    assert len(list(out.glob("*.zip"))) == 4
    assert len((out / MANIFEST).read_text().splitlines()) == 4
    with pytest.raises(ValueError, match="empty"):
        ci_release.collect(incoming, out)
    (d / f"{PREFIX}-{name}.zip").write_bytes(b"modified")
    with pytest.raises(ValueError, match="Checksum mismatch"):
        ci_release.collect(incoming, tmp_path / "bad")
    (d / "secret.txt").touch()
    with pytest.raises(ValueError, match="Unexpected"):
        ci_release.collect(incoming, tmp_path / "bad")


def test_inspector_rejects_missing_and_extra_frontend_dependencies(tmp_path):
    root = "River-Club/game/frontend/dist/"
    path = tmp_path / "test.zip"
    with ZipFile(path, "w") as z:
        z.writestr(root + "index.html", '<script src="/assets/a-12345678.js"></script>')
        z.writestr(root + "assets/a-12345678.js", 'import("./gl-12345678.js")')
        z.writestr(root + "assets/gl-12345678.js", "")
    files = {"game/frontend/dist/assets/a-12345678.js"}
    with ZipFile(path) as z:
        with pytest.raises(ValueError, match="Missing asset"):
            verify_portable.verify_assets(z, files)
        files.add("game/frontend/dist/assets/gl-12345678.js")
        verify_portable.verify_assets(z, files)
        with pytest.raises(ValueError, match="Unreachable"):
            verify_portable.verify_assets(
                z, files | {"game/frontend/dist/assets/x-12345678.css"}
            )


def test_player_zip_rejects_unreviewed_files(tmp_path):
    path = tmp_path / f"{PREFIX}-Windows-x64.zip"
    archive({"game/local.json": Path(__file__)}, path)
    with pytest.raises(ValueError, match="Unexpected ZIP"):
        verify_portable.inspect_archive(path, "Windows-x64")


def test_full_licenses_and_media_cross_check():
    notice = ROOT / "licenses/third-party/README.md"
    pool = set(verify_portable.expected_game("Windows-x64"))
    for path in re.findall(r"\]\(([^)]+)\)", notice.read_text(encoding="utf8")):
        key = (notice.parent / path).resolve().relative_to(ROOT).as_posix()
        assert "game/" + key in pool
    assert "game/runtime/LICENSE.txt" in pool
    for target in ("macOS-arm64", "macOS-x64"):
        assert (
            "game/runtime/lib/python3.14/LICENSE.txt"
            in verify_portable.expected_game(target)
        )
