"""Build a source archive and, optionally, a portable Windows x64 game.

Use a clean, redistributable Python directory and uv's separate --target directory.
Never package the developer's venv, data, keys, caches or local game settings.
"""

import argparse
import hashlib
import re
from importlib.metadata import distributions
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.2"
REQUIRED = (
    ".gitignore",
    ".gitattributes",
    "README.md",
    "STRATEGY.md",
    "Start.bat",
    "requirements.txt",
    "requirements-dev.txt",
    "requirements-runtime.lock",
    "frontend/index.html",
    "frontend/package.json",
    "frontend/package-lock.json",
    "frontend/tsconfig.json",
    "frontend/vite.config.ts",
)
SOURCE = {
    "backend": {".py", ".json"},
    "training": {".py", ".json"},
    "tests": {".py", ".json"},
    "scripts": {".py", ".ps1", ".bat", ".html"},
    "docs": {".md", ".json", ".html", ".png"},
    "licenses": {"", ".txt", ".md"},
    "frontend/src": {".ts", ".tsx", ".css"},
    "frontend/public": {".wav", ".json"},
    "frontend/dist": {".js", ".css", ".html", ".woff", ".woff2", ".wav", ".json"},
}
PYTHON = (
    "BUILD",
    "LICENSE.txt",
    "python.exe",
    "python3.dll",
    "python314.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
)


def tree(root, excluded=()):
    for path in sorted(root.rglob("*")):
        parts = path.relative_to(root).parts
        if (
            not path.is_file()
            or parts[0] in excluded
            or any(p.startswith(".") or p == "__pycache__" for p in parts)
            or path.suffix in {".pyc", ".pyo", ".log", ".db", ".tmp", ".bak"}
        ):
            continue
        if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
            raise ValueError(f"Unexpected link {path}")
        yield path


def project(root=ROOT):
    files = {key: root / key for key in REQUIRED}
    for folder, valid in SOURCE.items():
        for path in tree(root / folder):
            if path.suffix.lower() in valid:
                files[path.relative_to(root).as_posix()] = path
    for name in [
        "frontend/dist/index.html",
        "training/reports/arena.json",
        "licenses/third-party/README.md",
    ]:
        if name not in files:
            raise ValueError(f"Missing build or reports: {name}")
    for key, path in files.items():
        if not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
            raise ValueError(f"Missing or unsafe source: {key}")
    # Vite copies public assets verbatim. A removed file left in dist is just
    # as stale as a missing or changed one, and must not enter the ZIP.
    assets = {
        name.removeprefix("frontend/public/")
        for name in files
        if name.startswith("frontend/public/")
    }
    assets.update(
        name.removeprefix("frontend/dist/")
        for name in files
        if name.startswith("frontend/dist/audio/")
    )
    for name in sorted(assets):
        source = files.get("frontend/public/" + name)
        target = files.get("frontend/dist/" + name)
        if not source or not target or source.read_bytes() != target.read_bytes():
            raise ValueError(f"Rebuild the frontend for {name}")
    return files


def runtime(home, site):
    def canonical(key):
        return re.sub("[-_.]+", "-", key).lower()

    pins = (ROOT / "requirements-runtime.lock").read_text().splitlines()
    expected = {
        canonical(x.split("==")[0]): x.split("==")[1] for x in pins if "==" in x
    }
    found = {canonical(d.name): d.version for d in distributions(path=[str(site)])}
    if found != expected:
        raise ValueError(
            "Only a clean target matching requirements-runtime.lock may be packaged"
        )
    files = {name: home / name for name in PYTHON}
    for path in tree(
        home / "Lib",
        {
            "site-packages",
            "idlelib",
            "tkinter",
            "turtledemo",
            "ensurepip",
            "venv",
            "test",
        },
    ):
        files[path.relative_to(home).as_posix()] = path
    for path in tree(home / "DLLs"):
        if not path.name.startswith(("_test", "_ctypes_test", "_tkinter", "tcl")):
            files[path.relative_to(home).as_posix()] = path
    for path in tree(site, {"bin", "Scripts"}):
        if path.name in {"direct_url.json", "uv_cache.json"} or path.suffix == ".exe":
            raise ValueError(f"Unexpected installer artifact {path}")
        files["Lib/site-packages/" + path.relative_to(site).as_posix()] = path
    return {"runtime/" + key: value for key, value in files.items()}


def archive(files, dest):
    entries = {"River-Club/" + name: files[name] for name in sorted(files)}
    with ZipFile(dest, "w", ZIP_DEFLATED, compresslevel=6) as output:
        for member, path in entries.items():
            output.write(path, member)
    with ZipFile(dest) as z:
        if z.namelist() != list(entries) or z.testzip() is not None:
            raise ValueError("Unexpected package corruption")
    with dest.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    print(dest.name, len(files), dest.stat().st_size, digest)
    return f"{digest}  {dest.name}\n"


def publish(output, source, portable=None):
    """Complete all builds and CRC checks before replacing any earlier file."""
    output.mkdir(parents=True, exist_ok=True)
    label = f"River-Club-v{VERSION}"
    with TemporaryDirectory(prefix=".building-", dir=output) as tmp:
        staging = Path(tmp)
        packages = {label + "-source.zip": source}
        if portable is not None:
            packages[label + "-Windows-x64.zip"] = source | portable
        hashes = "".join(
            archive(files, staging / name) for name, files in packages.items()
        )
        manifest = label + "-SHA256.txt"
        (staging / manifest).write_text(hashes, encoding="ascii")
        for name in [*packages, manifest]:
            (staging / name).replace(output / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "release")
    parser.add_argument("--python-home", type=Path)
    parser.add_argument("--site", type=Path)
    args = parser.parse_args()
    if bool(args.python_home) != bool(args.site):
        parser.error("Provide both --python-home and --site, or neither")
    source = project()
    portable = runtime(args.python_home, args.site) if args.python_home else None
    publish(args.output, source, portable)


if __name__ == "__main__":
    main()
