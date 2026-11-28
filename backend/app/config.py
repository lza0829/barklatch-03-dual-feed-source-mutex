from __future__ import annotations
import os
from pathlib import Path

PROJECT_NAME = "喂狗闩"
DB_PATH = Path(os.environ.get("BARKLATCH_DB", Path(__file__).resolve().parents[2] / "data" / "barklatch.db"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
