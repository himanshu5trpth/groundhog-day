"""Convert local test reports into structured Oops Archive cases."""

from __future__ import annotations

import hashlib
import json
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from .engine import segment_failure_trace
from .models import EnvironmentSpec, FailureCase
from .policy import canonical_json


def _environment(metadata: dict[str, Any]) -> EnvironmentSpec:
    fields = {key.casefold(): value for key, value in metadata.items() if isinstance(value, str)}
    platform = fields.get("os_name", fields.get("platform", "unknown")).casefold()
    if platform.startswith("darwin"):
        platform = "macos"
    return EnvironmentSpec(
        os_name=platform.split("-", 1)[0] or "unknown",
        python_version=fields.get("python_version", fields.get("python", "unknown")),
        schema_version=fields.get("schema_version", "unknown"),
    )


def _case(node_id: str, phase: str, trace: str, environment: EnvironmentSpec) -> FailureCase:
    payload = [node_id, phase, trace, environment.to_dict()]
    digest = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
    return segment_failure_trace(
        trace,
        title=f"{node_id} ({phase})",
        environment=environment,
        case_id=f"GH-REPORT-{digest}",
        tags=["test-report", phase],
    )


class _ReportTreeBuilder(ET.TreeBuilder):
    def doctype(self, name: str, pubid: str | None, system: str | None) -> None:
        raise ValueError("JUnit XML must not contain a document type declaration.")


def _xml_cases(
    suite: ET.Element, inherited: dict[str, Any] | None = None
) -> Iterator[FailureCase]:
    metadata = dict(inherited or {})
    metadata.update(
        (prop.get("name", ""), prop.get("value", prop.text or ""))
        for prop in suite.findall("./properties/property")
    )
    environment = _environment(metadata)
    for testcase in suite.findall("testcase"):
        name = testcase.get("name", "unnamed test")
        classname = testcase.get("classname")
        node_id = f"{classname}::{name}" if classname else name
        for result in testcase:
            if result.tag in {"failure", "error"}:
                message = result.get("message", "").strip()
                error_type = result.get("type", "").strip()
                summary = ": ".join(part for part in (error_type, message) if part)
                trace = "".join(result.itertext()).strip()
                text = "\n".join(dict.fromkeys(part for part in (summary, trace) if part))
                yield _case(node_id, result.tag, text or "Test failed without a traceback", environment)
    for child in suite.findall("testsuite"):
        yield from _xml_cases(child, metadata)


def _pytest_cases(payload: Any) -> Iterator[FailureCase]:
    if not isinstance(payload, dict) or not isinstance(payload.get("tests"), list):
        raise ValueError("A pytest JSON report must contain a tests list.")
    metadata = payload.get("environment")
    environment = _environment(metadata if isinstance(metadata, dict) else {})
    for test in payload["tests"]:
        if not isinstance(test, dict):
            raise ValueError("A pytest JSON test record must be an object.")
        outcome = test.get("outcome")
        if outcome not in ("failed", "error"):
            continue
        node_id = test.get("nodeid")
        if not isinstance(node_id, str) or not node_id:
            raise ValueError("A failed pytest test record must have a nodeid.")
        failures = []
        for phase in ("setup", "call", "teardown"):
            stage = test.get(phase)
            if isinstance(stage, dict) and stage.get("outcome") == "failed":
                failures.append((phase, stage))
        for phase, stage in failures or [("failure", test)]:
            trace = stage.get("longrepr")
            if not isinstance(trace, str) or not trace.strip():
                crash = stage.get("crash")
                trace = crash.get("message") if isinstance(crash, dict) else None
            text = trace.strip() if isinstance(trace, str) else ""
            yield _case(node_id, phase, text or "Test failed without a traceback", environment)


def load_failure_report(path: Path) -> list[FailureCase]:
    """Read JUnit XML or pytest-json-report JSON without invoking the tests."""
    suffix = path.suffix.lower()
    if suffix == ".json":
        return list(_pytest_cases(json.loads(path.read_text(encoding="utf-8-sig"))))
    if suffix != ".xml":
        raise ValueError("Select a JUnit .xml or pytest .json report.")
    try:
        parser = ET.XMLParser(target=_ReportTreeBuilder())
        root = ET.parse(path, parser=parser).getroot()
    except ET.ParseError as exc:
        raise ValueError(f"Invalid JUnit XML: {exc}") from exc
    for element in root.iter():
        element.tag = element.tag.rsplit("}", 1)[-1]
    if root.tag not in {"testsuite", "testsuites"}:
        raise ValueError("A JUnit report must contain a testsuite or testsuites root.")
    return list(_xml_cases(root))
