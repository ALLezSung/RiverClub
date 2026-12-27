"""Composition root for the desktop launcher and uvicorn."""

import os
from pathlib import Path

from ..api import ROOT, create_app
from ..session import Session
from ..storage import Store

db = Store(Path(os.environ.get("RIVER_DATA", ROOT / "data")) / "river.db")
session = Session(db)
app = create_app(session)
