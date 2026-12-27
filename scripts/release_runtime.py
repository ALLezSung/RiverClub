"""Validate the shared release inputs and select the Windows x64 runtime.

release_macos reuses the reviewed Python sources, wheels and lock checks.
Review it again on upgrades, including native imports, implicit codecs,
Windows key storage, async lazy imports, CA data and metadata entry points.
"""

import json
import re
import struct
from importlib.metadata import distributions
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = Path(__file__).with_suffix(".json")
SITE = "Lib/site-packages/"


def canonical(name):
    return re.sub("[-_.]+", "-", name).lower()


def check_packages(site):
    """Validate the clean wheel target before discarding installer metadata."""
    lock = (ROOT / "requirements-runtime.lock").read_text(encoding="utf8")
    pins = {}
    for line in lock.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, version = line.split("==")
        key = canonical(name)
        if key in pins:
            raise ValueError(f"Duplicate runtime pin: {name}")
        pins[key] = version

    installed = {}
    for dist in distributions(path=[str(site)]):
        key = canonical(dist.name)
        if key in installed or pins.get(key) != dist.version:
            raise ValueError(f"Unexpected runtime package: {dist.name} {dist.version}")
        installed[key] = dist.version
        # The player archive has one shared licenses/ tree. Do not ship
        # duplicate dist-info licenses. Check each original against that tree.
        notices = [
            entry
            for entry in dist.files or ()
            if entry.parts[0].endswith(".dist-info")
            and re.fullmatch(
                r"(licen[cs]e|notice|copying|copyright)([.-].+)?", entry.name, re.I
            )
        ]
        if not notices:
            raise ValueError(f"Missing wheel license: {dist.name}")
        for notice in notices:
            source = checked(site, notice.as_posix())
            path = ROOT / "licenses/third-party/python" / dist.name / notice.name
            # pydantic_core and websockets wheels differ by platform line endings.
            if not path.is_file() or source.read_bytes().replace(
                b"\r\n", b"\n"
            ) != path.read_bytes().replace(b"\r\n", b"\n"):
                raise ValueError(f"License mismatch: {dist.name}")
    if installed != pins:
        raise ValueError("Runtime dependencies do not match requirements-runtime.lock")


def checked(root: Path, name: str):
    path = root / name
    relative = Path(name)
    if (
        relative.anchor
        or ".." in relative.parts
        or relative.as_posix() != name
        or not path.is_file()
        or path.resolve() != path
    ):
        raise ValueError(f"Missing or unsafe runtime file: {name}")
    if path.suffix.lower() in {".pyd", ".exe", ".dll"}:
        with path.open("rb") as stream:
            header = stream.read(64)
            if len(header) != 64 or header[:2] != b"MZ":
                raise ValueError(f"Invalid Windows binary: {name}")
            stream.seek(struct.unpack_from("<I", header, 60)[0])
            if stream.read(6) != b"PE\0\0\x64\x86":
                raise ValueError(f"Expected a Windows x64 binary: {name}")
    return path


def inventory():
    return json.loads(INVENTORY.read_text(encoding="utf8"))


def select(home: Path, site: Path, manifest, target: str) -> dict[str, Path]:
    """Build one case-insensitive destination namespace for both input trees."""
    home, site = home.resolve(), site.resolve()
    check_packages(site)
    files = {}
    seen = set()
    for kind, folder, prefix in (("interpreter", home, ""), ("site", site, target)):
        for name in manifest[kind]:
            key = "runtime/" + prefix + name
            if key.casefold() in seen:
                raise ValueError(f"Duplicate runtime file: {key}")
            seen.add(key.casefold())
            files[key] = checked(folder, name)
    return files


def runtime(home: Path, site: Path) -> dict[str, Path]:
    """Only exact paths in the reviewed manifest may enter the portable build."""
    return select(home, site, inventory(), SITE)
