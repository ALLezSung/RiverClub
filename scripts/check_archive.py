"""Verify actual Git exports against the independently maintained source list."""

import argparse
import re
import stat
import subprocess
import tarfile
from pathlib import Path
from zipfile import ZipFile

from scripts.release_files import ROOT, safe_name, source
from scripts.release_version import SCREENSHOTS

PREFIX = "River-Club/"
TEXT = {
    ".py",
    ".json",
    ".html",
    ".css",
    ".ts",
    ".tsx",
    ".txt",
    ".lock",
    ".bat",
    ".ps1",
    ".md",
    ".yml",
    ".command",
    ".gitattributes",
    ".gitignore",
}


def equivalent(name, actual, original):
    if actual == original:
        return True
    # Git may check text out using platform line endings. License copies are binary.
    path = Path(name)
    if name.startswith("licenses/") or (path.suffix or path.name) not in TEXT:
        return False
    return actual.replace(b"\r\n", b"\n") == original.replace(b"\r\n", b"\n")


def members(path):
    if path.name.endswith(".tar.gz"):
        with tarfile.open(path, "r:gz") as archive:
            for item in archive:
                if item.isdir():
                    continue
                if not item.isfile():
                    raise ValueError(f"Unexpected tar member: {item.name}")
                yield item.name, archive.extractfile(item).read()
    elif path.suffix == ".zip":
        with ZipFile(path) as archive:
            for entry in archive.infolist():
                if entry.is_dir():
                    continue
                if stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG):
                    raise ValueError(f"Unexpected ZIP member: {entry.filename}")
                yield entry.filename, archive.read(entry)
    else:
        raise ValueError(f"Unsupported Git archive: {path}")


def verify(path, expected):
    """GitHub replaces the directory prefix with the repository and tag."""
    missing = set(expected)
    prefix = None
    for name, data in members(path):
        safe_name(name)
        top, sep, key = name.partition("/")
        if prefix is None:
            prefix = top
        if not sep or prefix != top or key not in missing:
            raise ValueError(f"Unexpected or repeated Git archive member: {name}")
        if not equivalent(key, data, expected[key].read_bytes()):
            raise ValueError(f"Git archive content mismatch: {name}")
        missing.remove(key)
    if missing:
        raise ValueError(f"Missing Git archive members: {sorted(missing)}")
    print(f"{path.name}: {len(expected)} source files verified")


def build(root, ref, output):
    if ref != "HEAD" and not re.fullmatch("[0-9a-f]{40}", ref):
        raise ValueError("Use HEAD or a full Git object ID")
    output.mkdir(parents=True, exist_ok=True)
    for fmt in ("zip", "tar.gz"):
        path = output.resolve() / f"git-source.{fmt}"
        subprocess.run(
            [
                "git",
                "archive",
                f"--format={fmt}",
                f"--prefix={PREFIX}",
                "-o",
                path,
                ref,
            ],
            cwd=root,
            check=True,
        )
        yield path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default="HEAD", help="commit or staged tree to export")
    parser.add_argument("--output", type=Path, default=ROOT / ".review/git-archives")
    parser.add_argument(
        "--verify", type=Path, nargs="+", help="check downloaded GitHub source archives"
    )
    args = parser.parse_args()
    expected = source()
    if not args.verify and not all((ROOT / name).is_file() for name in SCREENSHOTS):
        raise ValueError("The release screenshot must be available in the Git checkout")
    for path in args.verify or build(ROOT, args.ref, args.output):
        verify(path, expected)


if __name__ == "__main__":
    main()
