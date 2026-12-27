"""Select the relocatable macOS PBS interpreter and CPython 3.14 wheels.

The official 3.14.10 Darwin builds link the interpreter, SQLite, TLS and
other required native modules into bin/python3.14. Inspect the selected
Mach-O slices without executing them, also when staging from Windows.
"""

import struct
from pathlib import Path

if __package__:
    from . import release_runtime as common
else:
    import release_runtime as common


CPU = {"arm64": 0x0100000C, "x64": 0x01000007}
STDLIB = "lib/python3.14/"
EXECUTABLE = "bin/python3.14"
EXTENSIONS = (
    "pydantic_core/_pydantic_core.cpython-314-darwin.so",
    "websockets/speedups.cpython-314-darwin.so",
)
WINDOWS_ONLY = {
    "asyncio/proactor_events.py",
    "asyncio/windows_events.py",
    "asyncio/windows_utils.py",
    "ctypes/wintypes.py",
    "encodings/_win_cp_codecs.py",
    "encodings/mbcs.py",
    "encodings/oem.py",
    "nturl2path.py",
}
DARWIN = (
    "LICENSE.txt",
    # Keep the PBS marker: CPython looks for this directory to locate exec_prefix.
    "lib-dynload/.empty",
    "_apple_support.py",
    "_osx_support.py",
    "_sysconfigdata__darwin_darwin.py",
    "asyncio/unix_events.py",
    "tty.py",
    "getpass.py",
    "ctypes/macholib/__init__.py",
    "ctypes/macholib/dyld.py",
    "ctypes/macholib/dylib.py",
    "ctypes/macholib/framework.py",
    # platform.mac_ver reads SystemVersion.plist via the builtin pyexpat.
    "plistlib.py",
    "xml/__init__.py",
    "xml/parsers/__init__.py",
    "xml/parsers/expat.py",
)


def macos_inventory():
    """Share exact Python paths and package resources with the Windows build."""
    shared = common.inventory()
    modules = [
        name.removeprefix("Lib/")
        for name in shared["interpreter"]
        if name.startswith("Lib/") and name.endswith(".py")
    ]
    stdlib = [name for name in modules if name not in WINDOWS_ONLY]
    packages = [
        name
        for name in shared["site"]
        if not name.endswith(".pyd") and name != "click/_winconsole.py"
    ]
    return {
        "interpreter": [EXECUTABLE, *(STDLIB + name for name in (*stdlib, *DARWIN))],
        "site": [*packages, *EXTENSIONS],
    }


# LC_LOAD_DYLIB, LC_LOAD_WEAK_DYLIB, LC_REEXPORT_DYLIB, LC_LAZY_LOAD_DYLIB,
# LC_LOAD_UPWARD_DYLIB. A library's own LC_ID_DYLIB is not a dependency.
LOAD = {0x0C, 0x80000018, 0x8000001F, 0x20, 0x80000023}
RPATH = 0x8000001C


def native_links(path: Path, arch: str):
    """Accept a thin 64-bit Mach-O or the matching slice of a universal2 wheel."""
    raw = path.read_bytes()
    cpu = CPU[arch]
    try:
        if raw[:4] == b"\xca\xfe\xba\xbe":
            count = struct.unpack_from(">I", raw, 4)[0]
            for i in range(count):
                kind, _, offset, size, _ = struct.unpack_from(">5I", raw, 8 + i * 20)
                if kind == cpu:
                    if offset < 8 + 20 * count or offset + size > len(raw):
                        raise ValueError
                    raw = raw[offset : offset + size]
                    break
        magic, kind, _, filetype, ncmds, size = struct.unpack_from("<6I", raw)
        if (
            magic != 0xFEEDFACF
            or kind != cpu
            or filetype not in ((2,) if path.name == "python3.14" else (6, 8))
        ):
            raise ValueError
        links, rpaths = set(), set()
        pos, end = 32, 32 + size
        if end > len(raw):
            raise ValueError
        for _ in range(ncmds):
            cmd, length = struct.unpack_from("<II", raw, pos)
            if length < 8 or pos + length > end:
                raise ValueError
            if cmd in LOAD or cmd == RPATH:
                start = pos + struct.unpack_from("<I", raw, pos + 8)[0]
                value = raw[start : raw.index(0, start, pos + length)].decode()
                (rpaths if cmd == RPATH else links).add(value)
            pos += length
        if pos != end or not links:
            raise ValueError
    except (ValueError, struct.error) as exc:
        raise ValueError(f"Invalid macOS {arch} binary: {path.name}") from exc
    return links, rpaths


def macos_runtime(home: Path, site: Path, arch: str) -> dict[str, Path]:
    if arch not in CPU:
        raise ValueError(f"Unsupported macOS architecture: {arch}")
    target = STDLIB + "site-packages/"
    files = common.select(home, site, macos_inventory(), target)
    # None of the three pinned binaries needs a third-party shared library.
    # A new load command must trigger a review instead of shipping a broken ZIP.
    for name in [EXECUTABLE, *(target + k for k in EXTENSIONS)]:
        links, rpaths = native_links(files["runtime/" + name], arch)
        external = {
            n for n in links if not n.startswith(("/usr/lib/", "/System/Library/"))
        }
        if external:
            raise ValueError(
                f"Unbundled dylib in {name}: {sorted(external)}, rpaths={sorted(rpaths)}"
            )
    return files
