"""Run the local build or start Vite alongside a reloading FastAPI process."""

import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8765"
DEV = "http://127.0.0.1:5173"
# The local readiness probes must never use a configured HTTP proxy.
local = build_opener(ProxyHandler({}))
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))


def running():
    try:
        with local.open(URL + "/api/health", timeout=0.5) as result:
            return json.load(result).get("name") == "river-club"
    except Exception:
        return False


def show(url):
    for _ in range(70):
        try:
            with local.open(url, timeout=0.5):
                webbrowser.open(url)
                return
        except OSError:
            time.sleep(0.2)


if __name__ == "__main__":
    from backend.poker.api import SERVER_LOOP

    dev = "--dev" in sys.argv
    url = DEV if dev else URL
    if running():
        print("River Club is already running at", URL)
        if "--no-browser" not in sys.argv:
            webbrowser.open(URL)
        sys.exit()
    vite = None
    try:
        if dev:
            vite = subprocess.Popen(
                ["node", "node_modules/vite/bin/vite.js"], cwd=ROOT / "frontend"
            )
        if "--no-browser" not in sys.argv:
            threading.Thread(target=show, args=(url,), daemon=True).start()
        print("River Club:", url, "  Press Ctrl+C to stop.")
        uvicorn.run(
            "backend.poker.web:app",
            host="127.0.0.1",
            port=8765,
            loop=SERVER_LOOP,
            reload=dev,
            reload_dirs=["backend"] if dev else None,
            access_log=False,
        )
    finally:
        if vite:
            vite.terminate()
            vite.wait()
