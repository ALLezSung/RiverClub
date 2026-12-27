"""Exercise the player runtime allowlist without needing a developer's Python tree."""

import json
from pathlib import Path
from struct import pack

import pytest

from scripts import release_runtime as portable


@pytest.fixture
def target(tmp_path, monkeypatch):
    home = tmp_path / "runtime"
    site = tmp_path / "installed"
    manifest = tmp_path / "runtime.json"
    binary = b"MZ" + bytes(58) + pack("<I", 64) + b"PE\0\0\x64\x86"

    def place(folder, name, data):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    metadata = "demo-1.dist-info/"
    place(tmp_path, "requirements-runtime.lock", b"demo==1\n")
    place(tmp_path, "licenses/third-party/python/demo/LICENSE", b"copyright\r\n")
    place(site, metadata + "licenses/LICENSE", b"copyright\n")
    place(site, metadata + "METADATA", b"Name: demo\nVersion: 1\n")
    place(site, metadata + "RECORD", (metadata + "licenses/LICENSE,,\n").encode())
    place(home, "python.exe", binary)
    place(home, "Lib/encodings/gbk.py", b"pass")
    place(site, "demo/api.py", b"pass")
    manifest.write_text(
        json.dumps(
            {
                "interpreter": ["python.exe", "Lib/encodings/gbk.py"],
                "site": ["demo/api.py"],
            }
        ),
        encoding="utf8",
    )
    monkeypatch.setattr(portable, "ROOT", tmp_path)
    monkeypatch.setattr(portable, "INVENTORY", manifest)
    return home, site


def test_runtime_is_exact_even_for_other_executables_and_python_sources(target):
    home, site = target
    (home / "Lib/encodings/local.py").write_text("private")
    (home / "debug.exe").write_bytes(b"debug")
    (site / "demo/instruction.py").write_text("private")
    (site / "demo/config.json").write_text("{}")
    assert set(portable.runtime(home, site)) == {
        "runtime/python.exe",
        "runtime/Lib/encodings/gbk.py",
        "runtime/Lib/site-packages/demo/api.py",
    }


@pytest.mark.parametrize(
    "bad", ["wheel", "license", "missing", "arch", "outside", "duplicate"]
)
def test_runtime_rejects_incomplete_or_invalid_distribution(target, bad):
    home, site = target
    if bad == "wheel":
        (site / "demo-1.dist-info/METADATA").write_text("Name: demo\nVersion: 2\n")
    elif bad == "license":
        (site / "demo-1.dist-info/licenses/LICENSE").write_bytes(b"changed")
    elif bad == "missing":
        (site / "demo/api.py").unlink()
    elif bad == "arch":
        binary = home / "python.exe"
        binary.write_bytes(binary.read_bytes()[:-2] + b"\x4c\x01")
    else:
        inventory = json.loads(portable.INVENTORY.read_text())
        inventory["site"].append(
            "../requirements-runtime.lock" if bad == "outside" else "demo/api.py"
        )
        portable.INVENTORY.write_text(json.dumps(inventory))
    with pytest.raises(ValueError):
        portable.runtime(home, site)


def test_reviewed_manifest_preserves_dynamic_imports_and_excludes_tooling():
    data = json.loads(portable.INVENTORY.read_text(encoding="utf8"))
    native = set(data["interpreter"])
    wheels = set(data["site"])
    assert {
        "python.exe",
        "python314.dll",
        "LICENSE.txt",
        "DLLs/_sqlite3.pyd",
        "DLLs/sqlite3.dll",
        "DLLs/_ssl.pyd",
        "DLLs/libssl-3-x64.dll",
        "DLLs/libcrypto-3-x64.dll",
        "DLLs/_ctypes.pyd",
        "DLLs/libffi-8.dll",
        "DLLs/_overlapped.pyd",
        "Lib/ctypes/wintypes.py",
        "Lib/encodings/gbk.py",
        "Lib/encodings/mbcs.py",
        "Lib/concurrent/futures/thread.py",
        "Lib/webbrowser.py",
    } <= native
    assert {
        "uvicorn/lifespan/on.py",
        "uvicorn/protocols/http/h11_impl.py",
        "uvicorn/protocols/websockets/websockets_sansio_impl.py",
        "websockets/server.py",
        "websockets/extensions/permessage_deflate.py",
        "anyio/_backends/_asyncio.py",
        "httpcore/_backends/anyio.py",
        "certifi/cacert.pem",
        "pokerkit/hands.py",
        "opentelemetry/context/contextvars_context.py",
    } <= wheels
    assert any(
        n.startswith("opentelemetry_api-") and n.endswith(".dist-info/entry_points.txt")
        for n in wheels
    )
    for paths, names in ((data["interpreter"], native), (data["site"], wheels)):
        assert paths == sorted(names)
        for name in paths:
            assert not name.endswith(
                (".pyi", ".typed", ".pyc", ".bat", ".c", "/RECORD", "/INSTALLER")
            )
            assert not {
                "tests",
                "test",
                "_pyrepl",
                "__pycache__",
                "unittest",
            }.intersection(Path(name).parts)
            assert not Path(name).name.startswith(
                ("test_", "_remote_debugging", "mypy.")
            )
