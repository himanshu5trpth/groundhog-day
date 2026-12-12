"""Reusable helper script for quick 4R incident triage."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from groundhog_day.engine import build_demo_archive, match_cases, segment_failure_trace  # noqa: E402
from groundhog_day.models import EnvironmentSpec  # noqa: E402


if __name__ == "__main__":
    sample = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "PydanticImportError: `BaseSettings` has been moved to `pydantic-settings`."
    )
    archive, _, _ = build_demo_archive()
    inc = segment_failure_trace(sample, environment=EnvironmentSpec())
    print(json.dumps([m.to_dict() for m in match_cases(inc, archive)], indent=2))
