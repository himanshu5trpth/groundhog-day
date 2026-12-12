"""Reusable helper script for quick 4R incident triage."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from groundhog_day.engine import build_demo_archive, match_cases, segment_failure_trace  # noqa: E402
from groundhog_day.models import EnvironmentSpec  # noqa: E402


def triage(trace: str, python_version: str = "3.12.4", schema_version: str = "2.1.0") -> dict:
    archive, _, _ = build_demo_archive()
    env = EnvironmentSpec(python_version=python_version, schema_version=schema_version)
    incident = segment_failure_trace(trace, environment=env)
    matches = match_cases(incident, archive, top_k=3)
    return {
        "incident": incident.to_dict(),
        "matches": [m.to_dict() for m in matches],
    }


if __name__ == "__main__":
    sample = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "PydanticImportError: `BaseSettings` has been moved to `pydantic-settings`."
    )
    print(json.dumps(triage(sample), indent=2))
