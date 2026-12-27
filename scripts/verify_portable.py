"""Inspect an archive and smoke-test only a freshly extracted local build."""

import argparse
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from scripts import release_macos, release_runtime
from scripts.package_release import PREFIX, VERSION
from scripts.release_files import (
    ASSET,
    DIST,
    GROUPS,
    ROOT,
    SHARED,
    TARGETS,
    safe_name,
    source,
)


def expected_game(target):
    windows = target == "Windows-x64"
    runtime = (
        release_runtime.inventory() if windows else release_macos.macos_inventory()
    )
    site = release_runtime.SITE if windows else release_macos.STDLIB + "site-packages/"
    return {
        TARGETS[target][0],
        "玩家说明.txt",
        "game/launch.py",
        *("game/" + key for group in SHARED for key in GROUPS[group]),
        *(
            "game/" + DIST + name.removeprefix("frontend/public/")
            for name in GROUPS["media"]
        ),
        "game/" + DIST + "index.html",
        *("game/runtime/" + name for name in runtime["interpreter"]),
        *("game/runtime/" + site + name for name in runtime["site"]),
    }


# The built index, styles and runtime chunks must actually reference the
# selected filenames. This is independent of the build-time Vite manifest.
LINK = re.compile(r"(?<![\w-])([\w-]+-[\w-]{8}\.(?:js|css|woff2?))(?![\w.])", re.ASCII)


def verify_assets(z, assets):
    index = "game/" + DIST + "index.html"
    todo = [index]
    seen = set()
    while todo:
        key = todo.pop()
        if key in seen:
            continue
        seen.add(key)
        if not key.endswith((".js", ".css", ".html")):
            continue
        html = z.read("River-Club/" + key).decode("utf8")
        for filename in LINK.findall(html):
            link = "game/" + DIST + "assets/" + filename
            if link not in assets:
                raise ValueError(f"Missing asset: {link}")
            todo.append(link)
    if assets - seen:
        raise ValueError(f"Unreachable assets: {sorted(assets - seen)}")


def inspect_archive(path, target):
    """Check the final ZIP itself, including filename, content set, CRC and modes."""
    expected = set(source()) if target == "source" else expected_game(target)
    if path.name != f"{PREFIX}-{target}.zip":
        raise ValueError("Wrong release version or target")
    with ZipFile(path) as z:
        seen = set()
        assets = set()
        for member in z.infolist():
            name = member.filename
            safe_name(name)
            if (
                not name.startswith("River-Club/")
                or name.casefold() in seen
                or (member.external_attr >> 16) & 0o170000 != 0o100000
            ):
                raise ValueError(f"Unexpected ZIP member: {name}")
            seen.add(name.casefold())
            key = name.removeprefix("River-Club/")
            if (
                key in {"Start.command", "game/runtime/bin/python3.14"}
                and not (member.external_attr >> 16) & 0o111
            ):
                raise ValueError(f"Missing executable mode: {key}")
            if (
                target != "source"
                and key.startswith("game/" + DIST)
                and ASSET.fullmatch(key.removeprefix("game/" + DIST))
            ):
                assets.add(key)
            elif key in expected:
                expected.remove(key)
            else:
                raise ValueError(f"Unexpected ZIP member: {name}")
        if expected:
            raise ValueError(f"Missing ZIP members: {sorted(expected)}")
        version_file = "VERSION" if target == "source" else "game/VERSION"
        if z.read("River-Club/" + version_file).decode("ascii").strip() != VERSION:
            raise ValueError("Wrong version inside ZIP")
        if target != "source":
            verify_assets(z, assets)
            for extension in (".js", ".css", ".woff2"):
                if not any(k.endswith(extension) for k in assets):
                    raise ValueError(f"Missing frontend assets: {extension}")
        if z.testzip() is not None:
            raise ValueError("Corrupt ZIP member")


def verify(path, target, *, chromium=False):
    inspect_archive(path, target)
    if target == "source":
        return
    from tests.offline_qa import run

    scratch = ROOT / ".review"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch, prefix="离线 验收 ") as temp:
        with ZipFile(path) as z:
            z.extractall(temp)
        root = Path(temp) / "River-Club"
        if target.startswith("macOS"):
            for name in ("Start.command", "game/runtime/bin/python3.14"):
                os.chmod(root / name, 0o755)
        run(root, fresh=True, chromium=chromium)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("target", choices=[*TARGETS, "source"])
    ap.add_argument("--directory", type=Path, default=ROOT / "release")
    ap.add_argument(
        "--chromium",
        action="store_true",
        help="use managed Playwright Chromium instead of Edge",
    )
    ap.add_argument(
        "--check-only",
        action="store_true",
        help="inspect foreign targets without executing them",
    )
    args = ap.parse_args()
    zip_path = args.directory / f"{PREFIX}-{args.target}.zip"
    if args.check_only:
        inspect_archive(zip_path, args.target)
    else:
        verify(zip_path, args.target, chromium=args.chromium)
    print("Verified", zip_path.name)
