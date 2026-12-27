"""Start a developer checkout, optionally with Vite and FastAPI hot reload."""

import subprocess
import sys
from pathlib import Path

if __package__:
    from .play import running, serve
else:
    from play import running, serve

ROOT = Path(__file__).resolve().parents[1]


if __name__ == "__main__":
    if "--dev" not in sys.argv or running():
        serve(ROOT)
    else:
        vite = subprocess.Popen(
            ["node", "node_modules/vite/bin/vite.js"], cwd=ROOT / "frontend"
        )
        try:
            serve(ROOT, "http://127.0.0.1:5173", reload=True, reload_dirs=["backend"])
        finally:
            vite.terminate()
            vite.wait()
