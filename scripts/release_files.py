"""Explicit inputs for the source archive and the installed game.

Application files are reviewed by name. Vite owns hashed paths, so follow
its entry graph instead of copying the entire build or guessing chunk names.
"""

import json
import re
from pathlib import Path, PurePosixPath, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]
GROUPS = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf8"))
SHARED = ("backend", "policies", "licenses")
SOURCE = (
    *SHARED,
    "media",
    "frontend",
    "development",
    "tests",
    "training",
    "evaluation",
    "documentation",
    "measurements",
)
TARGETS = {
    "Windows-x64": ("Start.bat", "scripts/player.bat"),
    "macOS-arm64": ("Start.command", "scripts/player.command"),
    "macOS-x64": ("Start.command", "scripts/player.command"),
}
ASSET = re.compile(r"assets/[\w-]+-[\w-]{8}\.(?:js|css|woff2?)", re.ASCII)
DIST = "frontend/dist/"


def safe_name(key):
    # Archives must also be safe to unpack on a case-insensitive Windows drive.
    path = PurePosixPath(key)
    if (
        not path.parts
        or path.is_absolute()
        or path.as_posix() != key
        or PureWindowsPath(key).anchor
        or ":" in key
        or "\\" in key
        or any(p.rstrip(" .") != p or not p for p in path.parts)
    ):
        raise ValueError(f"Invalid package name: {key}")


def required(root, key):
    safe_name(key)
    path = root / key
    if not path.is_file() or path.resolve() != path:
        raise ValueError(f"Missing or linked package input: {key}")
    return path


def read_version(root=ROOT):
    value = required(root, "VERSION").read_text(encoding="ascii").strip()
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", value):
        raise ValueError("Expected a numeric major.minor.patch version in VERSION")
    return value


def version(root=ROOT):
    value = read_version(root)

    def manifest(name):
        path = required(root, "frontend/" + name)
        return json.loads(path.read_text(encoding="utf8"))

    package = manifest("package.json")
    lock = manifest("package-lock.json")
    app = lock.get("packages", {}).get("", {})
    if any(p.get("version") != value for p in (package, lock, app)):
        raise ValueError(
            "Inconsistent River Club version. Run python -m scripts.release_version --sync"
        )
    return value


def select(root, groups):
    files = {}
    for group in groups:
        for key in GROUPS[group]:
            if key in files:
                raise ValueError(f"Repeated package input: {key}")
            files[key] = required(root, key)
    return files


def source(root=ROOT):
    """A clean source tree can be packaged before its first build."""
    return select(root.resolve(), SOURCE)


def frontend(root):
    entry = required(root, DIST + "index.html")
    manifest = json.loads(
        required(root, DIST + ".vite/manifest.json").read_text(encoding="utf8")
    )
    assets = set()
    pending = ["index.html"]
    visited = set()
    while pending:
        key = pending.pop()
        if key in visited:
            continue
        visited.add(key)
        if key not in manifest:
            raise ValueError(f"Unresolved Vite import: {key}")
        chunk = manifest[key]
        assets.add(chunk["file"])
        assets.update(chunk.get("css", []))
        assets.update(chunk.get("assets", []))
        for field in ("imports", "dynamicImports"):
            pending.extend(chunk.get(field, []))

    index = entry.read_text(encoding="utf8")
    first = manifest["index.html"]
    if (
        not first.get("isEntry")
        or not first.get("css")
        or any(f'"/{name}"' not in index for name in [first["file"], *first["css"]])
    ):
        raise ValueError("Rebuild the frontend: entry point and manifest disagree")
    bundle = first["file"]
    if not ASSET.fullmatch(bundle) or not bundle.endswith(".js"):
        raise ValueError("Unexpected Vite entry")
    entry_script = required(root, DIST + bundle).read_bytes()
    current = version(root).encode("ascii")
    if not any(q + current + q in entry_script for q in (b'"', b"'", b"`")):
        raise ValueError("Rebuild the frontend: application version is stale")
    files = {DIST + "index.html": entry}
    for name in sorted(assets):
        if not ASSET.fullmatch(name):
            raise ValueError(f"Unexpected Vite asset: {name}")
        files[DIST + name] = required(root, DIST + name)
    media = select(root, ["media"])
    for key, original in media.items():
        name = key.removeprefix("frontend/public/")
        copy = required(root, DIST + name)
        if original.read_bytes() != copy.read_bytes():
            raise ValueError(f"Rebuild the frontend for {name}")
        files[DIST + name] = copy
    return files


def player(root, target, runtime):
    root = root.resolve()
    name, launcher = TARGETS[target]
    interpreter = (
        "runtime/python.exe" if name == "Start.bat" else "runtime/bin/python3.14"
    )
    if interpreter not in runtime or any(not k.startswith("runtime/") for k in runtime):
        raise ValueError(f"Invalid runtime for {target}")
    game = select(root, SHARED) | frontend(root) | runtime
    return {
        name: required(root, launcher),
        "玩家说明.txt": required(root, "docs/玩家说明.txt"),
        "game/launch.py": required(root, "scripts/play.py"),
        **{"game/" + k: path for k, path in game.items()},
    }
