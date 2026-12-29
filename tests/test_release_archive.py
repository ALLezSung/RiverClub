"""Exercise Git's own ZIP and tar exporters, also in a clean source installation."""

import subprocess
from zipfile import ZipFile

import pytest

from scripts.check_archive import build, verify
from scripts.release_files import GROUPS, ROOT
from scripts.release_version import SCREENSHOTS


def test_git_export_keeps_runtime_inputs_and_omits_production_sources(tmp_path):
    work = tmp_path / "repo"
    work.mkdir()

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=work)

    git("init", "--quiet", "--initial-branch=main")
    excluded = {
        *(f"assets/masters/original-{i}.wav" for i in range(4)),
        "docs/River-Club-v9.8.7.html",
        ".archive/notes.txt",
        *SCREENSHOTS,
    }
    included = {
        ".gitattributes",
        ".github/workflows/release.yml",
        "VERSION",
        "LICENSE",
        "NOTICE",
        "docs/RELEASE.md",
        "docs/CONTRIBUTING.md",
        "docs/测试.md",
        "docs/发行.md",
        "docs/measurements/audit.json",
        "docs/STRATEGY.md",
        "frontend/public/other.wav",
        *GROUPS["media"],
        *GROUPS["policies"],
        "scripts/player.command",
        "frontend/package-lock.json",
    }
    for key in included | excluded:
        path = work / key
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(
            (ROOT / key).read_bytes() if key == ".gitattributes" else b"tracked\n"
        )
    git("add", "-f", "--", ".")
    tracked = git("ls-files", "-z").decode().strip("\0").split("\0")
    assert set(tracked) == included | excluded
    tree = git("write-tree").decode().strip()
    expected = {key: work / key for key in included}
    exported = list(build(work, tree, tmp_path / "archives"))
    assert [file.name for file in exported] == ["git-source.zip", "git-source.tar.gz"]
    for path in exported:
        verify(path, expected)


@pytest.mark.parametrize(
    ("contents", "error"),
    [
        ({"rc/data/river.db": b"data"}, "Unexpected"),
        ({"rc/asset": b"other"}, "mismatch"),
        ({"rc/asset": b"sound", "other/next": b"sound"}, "Unexpected"),
        ({"rc/asset": b"sound"}, "Missing"),
        ({"rc/../asset": b"sound"}, "Invalid package name"),
    ],
)
def test_downloaded_archive_rejects_drift(tmp_path, contents, error):
    original = tmp_path / "expected"
    original.write_bytes(b"sound")
    zip_path = tmp_path / "release.zip"
    with ZipFile(zip_path, "w") as z:
        for key, data in contents.items():
            z.writestr(key, data)
    with pytest.raises(ValueError, match=error):
        verify(zip_path, {"asset": original, "next": original})
