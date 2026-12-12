"""Reusable helper script for quick 4R incident triage."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from groundhog_day.engine import run_demo  # noqa: E402

if __name__ == "__main__":
    print(json.dumps(run_demo().to_dict(), indent=2))
