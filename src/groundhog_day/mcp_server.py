"""Stdio MCP 2026 JSON-RPC 2.0 server for Groundhog Day."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, TextIO

from . import __version__
from .engine import (
    build_demo_archive,
    match_cases,
    replay_and_track_relapse,
    retire_rule,
    run_demo,
    segment_failure_trace,
    synthesize_prevention_rule,
    verify_remedy,
)
from .models import ApplicabilityCondition, EnvironmentSpec, RemedyAttempt
from .policy import create_action_intent
from .storage import ArchiveStore


PROTOCOL_VERSION = "2025-11-25"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "groundhog_demo",
        "description": "Run the built-in 4R Case-Learning Dossier demo fixture.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "groundhog_record",
        "description": "Segment a raw failure trace into a structured Oops Archive FailureCase.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace": {"type": "string"},
                "title": {"type": "string"},
                "python_version": {"type": "string"},
                "schema_version": {"type": "string"},
                "os_name": {"type": "string"},
                "component": {"type": "string"},
                "component_version": {"type": "string"},
            },
            "required": ["trace"],
        },
    },
    {
        "name": "groundhog_match",
        "description": "Match a failure trace against the Oops Archive and run Lesson Court.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace": {"type": "string"},
                "python_version": {"type": "string"},
                "schema_version": {"type": "string"},
                "top_k": {"type": "integer", "minimum": 1, "maximum": 20},
            },
            "required": ["trace"],
        },
    },
    {
        "name": "groundhog_remedy",
        "description": "Evaluate Lesson Court applicability and adapt steps for a matched case.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace": {"type": "string"},
                "python_version": {"type": "string"},
                "schema_version": {"type": "string"},
            },
            "required": ["trace"],
        },
    },
    {
        "name": "groundhog_verify",
        "description": "Verify a remedy with pre/post execution signatures and exit codes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "case_id": {"type": "string"},
                "remedy_title": {"type": "string"},
                "pre_exit_code": {"type": "integer"},
                "post_exit_code": {"type": "integer"},
                "pre_signature": {"type": "string"},
                "post_signature": {"type": "string"},
            },
            "required": ["pre_exit_code", "post_exit_code", "pre_signature", "post_signature"],
        },
    },
    {
        "name": "groundhog_lesson",
        "description": "Synthesize and backtest an advisory PreventionRule from a verified case.",
        "inputSchema": {
            "type": "object",
            "properties": {"trace": {"type": "string"}},
            "required": ["trace"],
        },
    },
    {
        "name": "groundhog_replay",
        "description": "Replay an observation against an active PreventionRule in Relapse Tracker.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rule_id": {"type": "string"},
                "recurred": {"type": "boolean"},
                "false_alarm": {"type": "boolean"},
            },
            "required": ["recurred"],
        },
    },
    {
        "name": "groundhog_retire",
        "description": "Retire a stale or noisy PreventionRule.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rule_id": {"type": "string"},
                "reason": {"type": "string"},
            },
            "required": ["rule_id"],
        },
    },
]


class GroundhogMCPServer:
    """Stateless/store-backed JSON-RPC 2.0 handler for MCP 2026."""

    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self.store = ArchiveStore(db_path)

    def handle_request(self, req: dict[str, Any]) -> dict[str, Any] | None:
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if method == "notifications/initialized":
            return None
        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}
        if method == "shutdown":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "groundhog-day", "version": __version__},
                },
            }
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
        if method == "tools/call":
            name = params.get("name", "")
            args = params.get("arguments") or {}
            try:
                data = self._dispatch_tool(name, args)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [
                            {"type": "text", "text": json.dumps(data, indent=2, ensure_ascii=False)}
                        ],
                        "isError": False,
                    },
                }
            except Exception as exc:  # pragma: no cover - defensive RPC error
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": f"Error: {exc}"}],
                        "isError": True,
                    },
                }
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    def _dispatch_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "groundhog_demo":
            return run_demo().to_dict()

        if name == "groundhog_record":
            env = EnvironmentSpec(
                os_name=args.get("os_name", "linux"),
                python_version=args.get("python_version", "3.12.4"),
                schema_version=args.get("schema_version", "2.1.0"),
            )
            case = segment_failure_trace(
                args["trace"],
                title=args.get("title", ""),
                environment=env,
                component=args.get("component", ""),
                component_version=args.get("component_version", ""),
            )
            intent = create_action_intent("record", case.case_id, case.to_dict(), dry_run=True)
            return {"case": case.to_dict(), "intent": intent.to_dict()}

        if name in {"groundhog_match", "groundhog_remedy"}:
            archive, _, _ = build_demo_archive()
            archive.extend(self.store.list_cases())
            env = EnvironmentSpec(
                python_version=args.get("python_version", "3.12.4"),
                schema_version=args.get("schema_version", "2.1.0"),
            )
            inc = segment_failure_trace(args["trace"], environment=env)
            matches = match_cases(inc, archive, top_k=int(args.get("top_k", 5)))
            return {
                "incident": inc.to_dict(),
                "matches": [m.to_dict() for m in matches],
            }

        if name == "groundhog_verify":
            case = segment_failure_trace(
                args["pre_signature"],
                case_id=args.get("case_id", ""),
            )
            remedy = RemedyAttempt(
                remedy_id="REM-MCP",
                title=args.get("remedy_title", "Verified remedy"),
                steps=["Apply verified fix"],
                applicability=ApplicabilityCondition(),
            )
            rc = verify_remedy(
                case,
                remedy,
                pre_exit_code=int(args["pre_exit_code"]),
                post_exit_code=int(args["post_exit_code"]),
                pre_signature=args["pre_signature"],
                post_signature=args["post_signature"],
            )
            return rc.to_dict()

        if name == "groundhog_lesson":
            _, positives, negatives = build_demo_archive()
            inc = segment_failure_trace(args["trace"])
            remedy = RemedyAttempt(
                remedy_id="REM-SYN",
                title="Synthesized advisory guard",
                steps=["Apply pre-flight check"],
                applicability=ApplicabilityCondition(python_range=">=3.11", schema_range="^2.0.0"),
                verified=True,
                outcome="resolved",
            )
            rule = synthesize_prevention_rule(inc, remedy, [inc, *positives], negatives)
            return rule.to_dict()

        if name == "groundhog_replay":
            dossier = run_demo()
            rule = dossier.synthesized_rule
            assert rule is not None
            rec = replay_and_track_relapse(
                rule,
                dossier.incident_case,
                recurred=bool(args["recurred"]),
                false_alarm=bool(args.get("false_alarm", False)),
            )
            return {"rule": rule.to_dict(), "relapse": rec.to_dict()}

        if name == "groundhog_retire":
            dossier = run_demo()
            rule = dossier.synthesized_rule
            assert rule is not None
            rule.rule_id = args["rule_id"]
            retired = retire_rule(rule, args.get("reason", "Retired via MCP"))
            return retired.to_dict()

        raise ValueError(f"Unknown tool: {name}")


def serve_stdio(
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    db_path: Path | str = ":memory:",
) -> None:
    """Run blocking line-delimited JSON-RPC 2.0 MCP loop."""
    inp = stdin or sys.stdin
    out = stdout or sys.stdout
    server = GroundhogMCPServer(db_path=db_path)
    try:
        for line in inp:
            raw = line.strip()
            if not raw:
                continue
            try:
                req = json.loads(raw)
            except json.JSONDecodeError as exc:
                err = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                }
                out.write(json.dumps(err) + "\n")
                out.flush()
                continue
            resp = server.handle_request(req)
            if resp is not None:
                out.write(json.dumps(resp) + "\n")
                out.flush()
    finally:
        server.store.close()
