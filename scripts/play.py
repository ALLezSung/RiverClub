"""Local server and browser entry point, shared by both editions."""

import json
import os
import re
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
            info = json.load(result)
            if info.get("name") == "river-club":
                version = info.get("version")
                if isinstance(version, str) and re.fullmatch(
                    r"[0-9]+(?:\.[0-9]+){2}", version
                ):
                    return version
                return "unknown"
    except Exception:
        pass
    return None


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
    active = running()
    if active:
        current = (root / "VERSION").read_text(encoding="ascii").strip()
        if active != current:
            print(f"River Club {active} is already running. This copy is {current}.")
            print("Save your game and stop the other server before switching versions.")
            if not open_browser or not sys.stdin.isatty():
                return
            if input("Open the running version instead? [y/N] ").strip().lower() != "y":
                return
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
