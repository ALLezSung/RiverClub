"""Keep local test artifacts together, outside the game and release trees."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / ".review"
QA = Path(os.environ.get("RIVER_QA", SCRATCH / "qa"))
QA.mkdir(parents=True, exist_ok=True)
SIZES = [
    (1280, 720),
    (1366, 768),
    (1600, 900),
    (1920, 1080),
    (2560, 1440),
    (3840, 2160),
]


def temporary_directory():
    SCRATCH.mkdir(exist_ok=True)
    return TemporaryDirectory(dir=SCRATCH)
