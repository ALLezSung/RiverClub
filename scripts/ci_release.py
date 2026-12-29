"""Native CI builds from the actual source ZIP, then one combined release."""

import argparse
import os
import platform
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from scripts.package_release import MANIFEST, PREFIX, VERSION, digest, publish
from scripts.release_files import ROOT, TARGETS, source
from scripts.release_version import check
from scripts.verify_portable import inspect_archive

PYTHON = "3.14.10"


def validate_ref(kind, name, delivery):
    if kind == "tag":
        if name != "v" + VERSION:
            raise ValueError(f"Expected tag v{VERSION}")
    elif delivery != "artifacts":
        raise ValueError("Select the matching version tag to create a GitHub release")


def native_target():
    system = platform.system()
    cpu = platform.machine().lower()
    if system == "Windows" and cpu in {"amd64", "x86_64"}:
        return "Windows-x64"
    if system == "Darwin" and cpu in {"arm64", "x86_64"}:
        return "macOS-arm64" if cpu == "arm64" else "macOS-x64"
    raise ValueError(f"Unsupported native runner: {system} {cpu}")


def same_source(before, after):
    """Compare payloads, not DEFLATE streams produced by different zlib builds."""
    with ZipFile(before) as a, ZipFile(after) as b:
        if sorted(a.namelist()) != sorted(b.namelist()):
            return False
        return all(
            a.getinfo(name).external_attr == b.getinfo(name).external_attr
            and a.read(name) == b.read(name)
            for name in a.namelist()
        )


def build(target, workspace, output):
    """Reinstall all development tools from the clean archive on each host."""
    if native_target() != target:
        raise ValueError(f"Wrong runner for {target}")
    windows = target == "Windows-x64"
    sources = workspace / "source"
    publish(sources, {"source": source()})
    archive = sources / f"{PREFIX}-source.zip"
    inspect_archive(archive, "source")
    with ZipFile(archive) as z:
        z.extractall(workspace)
    checkout = workspace / "River-Club"

    def run(*command):
        subprocess.run(command, cwd=checkout, check=True)

    install = workspace / "python"
    site = workspace / "site"
    run(
        "uv",
        "python",
        "install",
        PYTHON,
        "--install-dir",
        install,
        "--no-bin",
        *(["--no-registry"] if windows else []),
    )
    [home] = [p for p in install.glob(f"cpython-{PYTHON}-*") if p.is_dir()]
    interpreter = home / ("python.exe" if windows else "bin/python3.14")
    run("uv", "venv", "--python", interpreter, ".venv")
    dev = checkout / (".venv/Scripts/python.exe" if windows else ".venv/bin/python")
    run(
        "uv",
        "pip",
        "install",
        "--python",
        dev,
        "--link-mode",
        "copy",
        "-r",
        "requirements-dev.txt",
        "-c",
        "requirements-runtime.lock",
    )
    run("uv", "pip", "check", "--python", dev)
    run(
        "uv",
        "pip",
        "install",
        "--python",
        interpreter,
        "--target",
        site,
        "--link-mode",
        "copy",
        "--no-build",
        "--no-deps",
        "-r",
        "requirements-runtime.lock",
    )
    npm = "npm.cmd" if windows else "npm"
    run(
        npm, "--prefix", "frontend", "ci", "--ignore-scripts", "--no-audit", "--no-fund"
    )
    if windows:
        # Test the actual extracted payload, then independently rebuild it once
        # alongside the player ZIP and compare both contents and mode bits.
        l3 = ("scripts/check_project.py", "--level", "L3")
        run(dev, "-B", *l3, "--source-zip", archive)
    else:
        run(npm, "--prefix", "frontend", "run", "build")
        run(
            dev,
            "-B",
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "tests/test_release_files.py",
            "tests/test_release_macos.py",
            "tests/test_release_pipeline.py",
            "tests/test_release_archive.py",
            "tests/test_release_version.py",
        )
        run(dev, "-B", "-m", "playwright", "install", "--only-shell", "chromium")
    run(
        dev,
        "-B",
        "-m",
        "scripts.package_release",
        "--target",
        target,
        "--python-home",
        home,
        "--site",
        site,
        "--output",
        output,
        *([] if windows else ["--player-only"]),
    )
    if windows and not same_source(archive, output / archive.name):
        raise ValueError("Source changed during the independent Windows build")
    run(
        dev,
        "-B",
        "-m",
        "scripts.verify_portable",
        target,
        "--directory",
        output,
        *([] if windows else ["--chromium"]),
    )


def collect(artifacts, output):
    """Recheck every job's exact inputs before emitting one SHA-256 manifest."""
    packages = {}
    for target in TARGETS:
        folder = artifacts / ("native-" + target)
        contents = [target, "source"] if target == "Windows-x64" else [target]
        paths = {f"{PREFIX}-{k}.zip": k for k in contents}
        if {p.name for p in folder.iterdir()} != set(paths) | {MANIFEST}:
            raise ValueError(f"Unexpected artifact contents for {target}")
        expected = []
        for name, kind in paths.items():
            path = folder / name
            if path.is_symlink() or path.resolve().parent != folder.resolve():
                raise ValueError(f"Unexpected artifact link: {name}")
            inspect_archive(path, kind)
            line = f"{digest(path)}  {name}"
            expected.append(line)
            packages[path] = line
        if sorted(
            (folder / MANIFEST).read_text(encoding="ascii").splitlines()
        ) != sorted(expected):
            raise ValueError(f"Checksum mismatch: {target}")
    output.mkdir(exist_ok=True, parents=True)
    if any(output.iterdir()):
        raise ValueError("Collect into a new, empty folder")
    for path in packages:
        shutil.copyfile(path, output / path.name)
    (output / MANIFEST).write_text(
        "\n".join(packages.values()) + "\n", encoding="ascii", newline="\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=[*TARGETS, "collect"])
    parser.add_argument("--artifacts", default=ROOT / ".review/artifacts", type=Path)
    parser.add_argument("--output", default=ROOT / "release", type=Path)
    args = parser.parse_args()
    check()
    validate_ref(
        os.getenv("GITHUB_REF_TYPE"),
        os.getenv("GITHUB_REF_NAME"),
        os.getenv("DELIVERY", "artifacts"),
    )
    if args.target == "collect":
        collect(args.artifacts, args.output)
    else:
        scratch = ROOT / ".review"
        scratch.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=scratch) as work:
            build(args.target, Path(work), args.output.resolve())


if __name__ == "__main__":
    main()
