"""Build independently selected Windows, macOS or developer ZIPs."""

import argparse
import hashlib
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.release_files import ROOT, TARGETS, player, safe_name, source, version

VERSION = version()
PREFIX = f"River-Club-v{VERSION}"
MANIFEST = PREFIX + "-SHA256.txt"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def archive(files, dest):
    """Normalize names, order, dates and executable bits across build hosts."""
    names = sorted(files)
    if not names or len({k.casefold() for k in names}) != len(names):
        raise ValueError("Empty archive or colliding filenames")
    with ZipFile(dest, "w") as output:
        for name in names:
            safe_name(name)
            path = files[name]
            if path.is_symlink():
                raise ValueError(f"Unexpected symbolic link: {name}")
            member = ZipInfo("River-Club/" + name)
            executable = (
                name.endswith(".command") or name == "game/runtime/bin/python3.14"
            )
            member.create_system = 3
            member.external_attr = (0o100755 if executable else 0o100644) << 16
            output.writestr(
                member, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9
            )
    with ZipFile(dest) as z:
        if (
            z.namelist() != ["River-Club/" + k for k in names]
            or z.testzip() is not None
        ):
            raise ValueError("Unexpected package corruption")
        total = sum(item.file_size for item in z.infolist())
    checksum = digest(dest)
    print(
        dest.name,
        len(files),
        "files,",
        dest.stat().st_size,
        "compressed,",
        total,
        "extracted,",
        checksum,
    )
    return f"{checksum}  {dest.name}\n"


def install(output, staging, names):
    """Rollback replaced files on a failed rename. Switch checksums last."""
    restored = []
    try:
        for name in names:
            path = output / name
            old = staging / (name + ".previous")
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError(f"Unsafe release destination: {name}")
            if path.exists():
                os.replace(path, old)
            restored.append((path, old))
            os.replace(staging / name, path)
    except BaseException:
        for path, old in reversed(restored):
            if old.exists():
                os.replace(old, path)
            else:
                path.unlink(missing_ok=True)
        raise


def publish(output, packages):
    if not packages or set(packages) - {*TARGETS, "source"}:
        raise ValueError("Select at least one known release target")
    output.mkdir(parents=True, exist_ok=True)
    selected = {f"{PREFIX}-{key}.zip": files for key, files in packages.items()}
    if any(p.name not in selected for p in output.glob(f"{PREFIX}-*.zip")):
        raise ValueError(
            "Use an empty output directory for a different set of platforms"
        )
    with TemporaryDirectory(prefix=".building-", dir=output) as tmp:
        staging = Path(tmp)
        lines = [archive(files, staging / name) for name, files in selected.items()]
        (staging / MANIFEST).write_text("".join(lines), encoding="ascii", newline="\n")
        install(output, staging, [*selected, MANIFEST])


def portable(target, home, site):
    if target == "Windows-x64":
        from scripts.release_runtime import runtime

        return runtime(home, site)
    from scripts.release_macos import macos_runtime

    return macos_runtime(home, site, target.split("-")[-1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "release")
    parser.add_argument("--python-home", type=Path)
    parser.add_argument("--site", type=Path)
    parser.add_argument(
        "--target", choices=TARGETS, help="default with --python-home: Windows-x64"
    )
    parser.add_argument(
        "--player-only",
        action="store_true",
        help="omit developer sources in platform jobs",
    )
    args = parser.parse_args()
    if bool(args.python_home) != bool(args.site):
        parser.error("Provide both --python-home and --site, or neither")
    if (args.target or args.player_only) and not args.python_home:
        parser.error("Player builds require --python-home and --site")
    packages = {}
    if args.python_home:
        target = args.target or "Windows-x64"
        runtime = portable(target, args.python_home, args.site)
        packages[target] = player(ROOT, target, runtime)
    if not args.player_only:
        packages["source"] = source()
    publish(args.output, packages)


if __name__ == "__main__":
    main()
