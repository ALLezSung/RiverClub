"""Local server and browser entry point, shared by both editions."""

import json
import os
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

import uvicorn

URL = "http://127.0.0.1:8765"
# The local readiness probes must never use a configured HTTP proxy.
local = build_opener(ProxyHandler({}))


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


def serve(root, url=URL, **options):
    os.chdir(root)
    sys.path.insert(0, str(root))
    open_browser = "--no-browser" not in sys.argv
    if running():
        print("River Club is already running at", URL)
        if open_browser:
            webbrowser.open(URL)
        return
    from backend.poker.api import SERVER_LOOP

    if open_browser:
        threading.Thread(target=show, args=(url,), daemon=True).start()
    print("River Club:", url, "  Press Ctrl+C to stop.")
    uvicorn.run(
        "backend.poker.web:app",
        host="127.0.0.1",
        port=8765,
        loop=SERVER_LOOP,
        access_log=False,
        **options,
    )


if __name__ == "__main__":
    # Player packages place this entry in game/ and save beside that directory.
    game = Path(__file__).resolve().parent
    os.environ.setdefault("RIVER_DATA", str(game.parent / "data"))
    serve(game)
