"""Portable checks use synthetic Mach-O headers. No foreign binary is executed."""

from struct import pack

import pytest

from scripts import release_macos as mac


def binary(arch, kind=2, link="/usr/lib/libSystem.B.dylib"):
    def command(cmd, name, header):
        data = name.encode() + b"\0"
        size = (header + len(data) + 7) & ~7
        return (pack("<III", cmd, size, header).ljust(header, b"\0") + data).ljust(
            size, b"\0"
        )

    commands = command(0xC, link, 24) + command(
        mac.RPATH, "@executable_path/../lib", 12
    )
    return (
        pack("<8I", 0xFEEDFACF, mac.CPU[arch], 0, kind, 2, len(commands), 0, 0)
        + commands
    )


def test_macos_shares_reviewed_modules_without_windows_payload():
    data = mac.macos_inventory()
    lib = {k.removeprefix(mac.STDLIB) for k in data["interpreter"]}
    packages = set(data["site"])
    assert not (lib & mac.WINDOWS_ONLY)
    assert {
        "bin/python3.14",
        "LICENSE.txt",
        "asyncio/unix_events.py",
        "lib-dynload/.empty",
        "_sysconfigdata__darwin_darwin.py",
        "_osx_support.py",
        "plistlib.py",
        "xml/parsers/expat.py",
        "concurrent/futures/thread.py",
        "encodings/utf_8.py",
        "sqlite3/dbapi2.py",
        "ssl.py",
        "webbrowser.py",
    } <= lib
    assert {
        "certifi/cacert.pem",
        "uvicorn/loops/auto.py",
        "uvicorn/loops/asyncio.py",
        "pydantic_core/_pydantic_core.cpython-314-darwin.so",
        "websockets/speedups.cpython-314-darwin.so",
    } <= packages
    assert not any(
        name.endswith((".pyd", ".dll", ".exe", "_winconsole.py"))
        for name in lib | packages
    )


@pytest.fixture
def layout(tmp_path, monkeypatch):
    home, site = tmp_path / "home", tmp_path / "site"
    monkeypatch.setattr(
        mac.common, "inventory", lambda: {"interpreter": ["Lib/os.py"], "site": []}
    )
    monkeypatch.setattr(mac.common, "check_packages", lambda _: None)
    items = mac.macos_inventory()
    for key, base in (("interpreter", home), ("site", site)):
        for name in items[key]:
            p = base / name
            p.parent.mkdir(exist_ok=True, parents=True)
            if name == mac.EXECUTABLE:
                p.write_bytes(binary("arm64"))
            elif name in mac.EXTENSIONS:
                p.write_bytes(binary("arm64", kind=8))
            else:
                p.touch()
    return home, site


def test_macos_accepts_universal_wheel_and_skips_unlinked_library(layout):
    home, site = layout
    (home / "lib/libpython3.14.dylib").write_bytes(binary("arm64", kind=6))
    other = site / mac.EXTENSIONS[1]
    thin = binary("arm64", kind=8)
    foreign = binary("x64", kind=8)
    # A universal2 wheel can put the required slice second.
    other.write_bytes(
        pack(">II", 0xCAFEBABE, 2)
        + pack(">5I", mac.CPU["x64"], 0, 48, len(foreign), 0)
        + pack(">5I", mac.CPU["arm64"], 0, 48 + len(foreign), len(thin), 0)
        + foreign
        + thin
    )
    collected = mac.macos_runtime(home, site, "arm64")
    assert collected["runtime/bin/python3.14"] == home / mac.EXECUTABLE
    assert (
        collected["runtime/lib/python3.14/site-packages/" + mac.EXTENSIONS[1]] == other
    )
    assert "runtime/lib/libpython3.14.dylib" not in collected


def test_macos_x64_uses_intel_slices(layout):
    home, site = layout
    (home / mac.EXECUTABLE).write_bytes(binary("x64"))
    for name in mac.EXTENSIONS:
        (site / name).write_bytes(binary("x64", kind=6))
    files = mac.macos_runtime(home, site, "x64")
    assert files["runtime/bin/python3.14"] == home / mac.EXECUTABLE


@pytest.mark.parametrize(
    "bad", ["foreign", "damaged", "missing", "unresolved", "platform"]
)
def test_macos_rejects_mixed_or_incomplete_inputs(layout, bad):
    home, site = layout
    extension = site / mac.EXTENSIONS[0]
    if bad == "foreign":
        extension.write_bytes(binary("x64", kind=6))
    elif bad == "damaged":
        extension.write_bytes(binary("arm64", kind=6)[:-1])
    elif bad == "missing":
        extension.unlink()
    elif bad == "unresolved":
        extension.write_bytes(binary("arm64", kind=6, link="@rpath/unlisted.dylib"))
    with pytest.raises(ValueError):
        mac.macos_runtime(home, site, "arm64" if bad != "platform" else "other")
