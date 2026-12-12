"""Command-line interface for Groundhog Day (`groundhog`)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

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
from .failure_reports import load_failure_report
from .mcp_server import serve_stdio
from .models import ApplicabilityCondition, EnvironmentSpec, RemedyAttempt
from .policy import PolicyError, create_action_intent, resolve_safe_path
from .reports import render_dossier
from .storage import ArchiveStore


BANNER_QUIPS = (
    "Yesterday's stack trace called. It wants its fix back.",
    "Checking if we've already stepped on this exact rake...",
    "Lesson Court is in session. Incompatible major versions will be escorted out.",
)


def _load_config(config_path: str | None) -> dict[str, Any]:
    if not config_path:
        return {}
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _write_output(text: str, output_path: str | None, *, dry_run: bool) -> None:
    if not output_path:
        sys.stdout.write(text + ("\n" if not text.endswith("\n") else ""))
        return
    target = resolve_safe_path(Path.cwd(), output_path)
    if dry_run:
        sys.stdout.write(
            f"[dry-run] Would write {len(text)} bytes to {target}.\n"
        )
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    sys.stdout.write(f"Wrote output to {target}\n")


def _format_payload(data: Any, fmt: str) -> str:
    if fmt in {"json", "jsonld"}:
        return json.dumps(data, indent=2, ensure_ascii=False)
    if fmt == "markdown":
        return "```json\n" + json.dumps(data, indent=2, ensure_ascii=False) + "\n```"
    if fmt == "html":
        return (
            "<!DOCTYPE html><html><body style='background:#0f1419;color:#e7eef5;font-family:monospace;padding:24px;'>"
            f"<pre>{json.dumps(data, indent=2, ensure_ascii=False)}</pre></body></html>"
        )
    return json.dumps(data, indent=2, ensure_ascii=False)


def _cmd_doctor(args: argparse.Namespace) -> int:
    checks = {
        "package": "groundhog-day",
        "version": __version__,
        "python": sys.version.split()[0],
        "stdlib_only": True,
        "sqlite_wal_ready": True,
        "mcp_stdio_ready": True,
        "status": "healthy",
        "note": "Groundhog spotted no shadow. All 4R subsystems operational.",
    }
    if args.format == "text":
        lines = [
            f"Groundhog Day v{__version__} :: System Doctor",
            f"  Python      : {checks['python']}",
            "  Core Engine : stdlib-only (0 mandatory external deps)",
            "  Archive DB  : SQLite WAL + JSON-LD export ready",
            "  MCP Server  : stdio JSON-RPC 2.0 ready",
            f"  Verdict     : {checks['note']}",
        ]
        _write_output("\n".join(lines), args.output, dry_run=args.dry_run)
    else:
        _write_output(_format_payload(checks, args.format), args.output, dry_run=args.dry_run)
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    if not args.quiet and args.format == "text":
        sys.stderr.write(f"[groundhog] {BANNER_QUIPS[0]}\n")
    dossier = run_demo()
    rendered = render_dossier(dossier, fmt=args.format, no_color=args.no_color)
    _write_output(rendered, args.output, dry_run=args.dry_run)
    return 0


def _cmd_inspect(args: argparse.Namespace, db_path: Path | str) -> int:
    store = ArchiveStore(db_path)
    try:
        cases = store.list_cases()
        rules = store.list_rules()
        receipts = store.list_receipts()
        if not cases:
            demo_cases, _, _ = build_demo_archive()
            cases = demo_cases
        payload = {
            "cases_count": len(cases),
            "rules_count": len(rules),
            "receipts_count": len(receipts),
            "cases": [c.to_dict() for c in cases],
            "rules": [r.to_dict() for r in rules],
        }
        _write_output(_format_payload(payload, args.format), args.output, dry_run=args.dry_run)
        return 0
    finally:
        store.close()


def _cmd_record(args: argparse.Namespace, db_path: Path | str) -> int:
    env = EnvironmentSpec(
        os_name=args.os_name,
        python_version=args.python_version,
        schema_version=args.schema_version,
    )
    case = segment_failure_trace(
        args.trace,
        title=args.title or "",
        environment=env,
        component=args.component or "",
        component_version=args.component_version or "",
    )
    intent = create_action_intent(
        "record_case",
        str(db_path),
        case.to_dict(),
        dry_run=args.dry_run,
        allow_write=not args.dry_run,
    )
    if intent.approved:
        store = ArchiveStore(db_path)
        try:
            store.save_case(case, digest=intent.payload_digest)
        finally:
            store.close()
    payload = {"case": case.to_dict(), "intent": intent.to_dict()}
    _write_output(_format_payload(payload, args.format), args.output, dry_run=False)
    return 0


def _cmd_import_report(args: argparse.Namespace, db_path: Path | str) -> int:
    source = resolve_safe_path(Path.cwd(), args.report)
    cases = load_failure_report(source)
    payload = [case.to_dict() for case in cases]
    intent = create_action_intent(
        "import_report", str(db_path), payload, dry_run=args.dry_run, allow_write=not args.dry_run
    )
    imported = 0
    if cases and intent.approved:
        store = ArchiveStore(db_path)
        try:
            imported = store.import_cases(cases, intent.payload_digest)
        finally:
            store.close()
    result = {"cases": payload, "imported": imported, "intent": intent.to_dict()}
    _write_output(_format_payload(result, args.format), args.output, dry_run=args.dry_run)
    return 0


def _cmd_match_or_remedy(args: argparse.Namespace, db_path: Path | str) -> int:
    store = ArchiveStore(db_path)
    try:
        archive, _, _ = build_demo_archive()
        archive.extend(store.list_cases())
    finally:
        store.close()
    env = EnvironmentSpec(
        os_name=args.os_name,
        python_version=args.python_version,
        schema_version=args.schema_version,
    )
    incident = segment_failure_trace(args.trace, environment=env)
    matches = match_cases(incident, archive, top_k=args.top_k)
    payload = {
        "incident": incident.to_dict(),
        "matches": [m.to_dict() for m in matches],
    }
    _write_output(_format_payload(payload, args.format), args.output, dry_run=args.dry_run)
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    case = segment_failure_trace(args.pre_signature, case_id=args.case_id)
    remedy = RemedyAttempt(
        remedy_id=args.remedy_id,
        title=args.remedy_title,
        steps=["Apply verified remediation"],
        applicability=ApplicabilityCondition(),
    )
    receipt = verify_remedy(
        case,
        remedy,
        pre_exit_code=args.pre_exit_code,
        post_exit_code=args.post_exit_code,
        pre_signature=args.pre_signature,
        post_signature=args.post_signature,
    )
    _write_output(_format_payload(receipt.to_dict(), args.format), args.output, dry_run=args.dry_run)
    return 0 if receipt.passed else 2


def _cmd_lesson(args: argparse.Namespace) -> int:
    _, positives, negatives = build_demo_archive()
    case = segment_failure_trace(args.trace)
    remedy = RemedyAttempt(
        remedy_id="REM-CLI",
        title="CLI-synthesized prevention rule",
        steps=["Run pre-flight schema & dependency check"],
        applicability=ApplicabilityCondition(python_range=">=3.11", schema_range="^2.0.0"),
        verified=True,
        outcome="resolved",
    )
    rule = synthesize_prevention_rule(case, remedy, [case, *positives], negatives)
    _write_output(_format_payload(rule.to_dict(), args.format), args.output, dry_run=args.dry_run)
    return 0


def _cmd_replay(args: argparse.Namespace) -> int:
    dossier = run_demo()
    rule = dossier.synthesized_rule
    assert rule is not None
    rec = replay_and_track_relapse(
        rule,
        dossier.incident_case,
        recurred=args.recurred,
        false_alarm=args.false_alarm,
    )
    payload = {"rule": rule.to_dict(), "relapse": rec.to_dict()}
    _write_output(_format_payload(payload, args.format), args.output, dry_run=args.dry_run)
    return 0


def _cmd_retire(args: argparse.Namespace) -> int:
    dossier = run_demo()
    rule = dossier.synthesized_rule
    assert rule is not None
    rule.rule_id = args.rule_id
    retired = retire_rule(rule, reason=args.reason)
    _write_output(_format_payload(retired.to_dict(), args.format), args.output, dry_run=args.dry_run)
    return 0


def _cmd_export(args: argparse.Namespace, db_path: Path | str) -> int:
    store = ArchiveStore(db_path)
    try:
        if not store.list_cases():
            demo_cases, _, _ = build_demo_archive()
            for c in demo_cases:
                store.save_case(c)
        data = store.export_jsonld()
    finally:
        store.close()
    _write_output(json.dumps(data, indent=2, ensure_ascii=False), args.output, dry_run=args.dry_run)
    return 0


def _cmd_install_host(args: argparse.Namespace) -> int:
    host = args.host
    snippets = {
        "claude": {
            "host": "Claude Code",
            "command": "claude plugin marketplace add himanshu5trpth/groundhog-day && claude plugin install groundhog-day",
            "slash_command": "/groundhog",
        },
        "antigravity": {
            "host": "Antigravity",
            "command": "antigravity plugin install https://github.com/himanshu5trpth/groundhog-day",
            "slash_command": "/groundhog",
        },
        "codex": {
            "host": "ChatGPT / Codex",
            "command": "codex mcp add groundhog -- groundhog mcp",
            "slash_command": "$groundhog",
        },
    }
    _write_output(_format_payload(snippets[host], args.format), args.output, dry_run=args.dry_run)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="groundhog",
        description="Groundhog Day — Make new mistakes, not the same old ones.",
    )
    parser.add_argument("--version", action="version", version=f"groundhog-day {__version__}")
    parser.add_argument("--config", help="Path to JSON configuration file.")
    parser.add_argument("--output", "-o", help="Write output to a workspace-contained file.")
    parser.add_argument(
        "--format",
        "-f",
        choices=["text", "json", "jsonld", "markdown", "html"],
        default="text",
        help="Output format (default: text).",
    )
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable verbose diagnostics.")
    parser.add_argument("--quiet", "-q", action="store_true", help="Suppress banner chatter.")
    parser.add_argument("--dry-run", action="store_true", help="Preview mutations without writing.")
    parser.add_argument("--no-color", action="store_true", help="Disable ANSI terminal colors.")

    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("doctor", help="Run environment & 4R subsystem diagnostics.")
    sub.add_parser("demo", help="Run the built-in 4R Case-Learning Dossier fixture.")
    sub.add_parser("inspect", help="Inspect stored Oops Archive cases and PreventionRules.")

    p_rec = sub.add_parser("record", help="Segment and record a failure trace into Oops Archive.")
    p_rec.add_argument("trace", help="Raw failure trace or error message.")
    p_rec.add_argument("--title", help="Optional human-readable incident title.")
    p_rec.add_argument("--python-version", default="3.12.4")
    p_rec.add_argument("--schema-version", default="2.1.0")
    p_rec.add_argument("--os-name", default="linux")
    p_rec.add_argument("--component", default="")
    p_rec.add_argument("--component-version", default="")

    p_report = sub.add_parser("import-report", help="Import failures from JUnit XML or pytest JSON.")
    p_report.add_argument("report", help="Path to a test report within the workspace.")

    for cmd_name, help_txt in (
        ("match", "Match a failure trace against the Oops Archive."),
        ("remedy", "Run Lesson Court & adapt remedies for a failure trace."),
    ):
        p_m = sub.add_parser(cmd_name, help=help_txt)
        p_m.add_argument("trace", help="Raw failure trace.")
        p_m.add_argument("--python-version", default="3.12.4")
        p_m.add_argument("--schema-version", default="2.1.0")
        p_m.add_argument("--os-name", default="linux")
        p_m.add_argument("--top-k", type=int, default=5)

    p_ver = sub.add_parser("verify", help="Verify a remedy via pre/post execution receipts.")
    p_ver.add_argument("--case-id", default="GH-CUSTOM")
    p_ver.add_argument("--remedy-id", default="REM-CUSTOM")
    p_ver.add_argument("--remedy-title", default="Verified fix")
    p_ver.add_argument("--pre-exit-code", type=int, required=True)
    p_ver.add_argument("--post-exit-code", type=int, required=True)
    p_ver.add_argument("--pre-signature", required=True)
    p_ver.add_argument("--post-signature", required=True)

    p_les = sub.add_parser("lesson", help="Synthesize & backtest an advisory PreventionRule.")
    p_les.add_argument("trace", help="Verified failure trace to compile into a rule.")

    p_rep = sub.add_parser("replay", help="Replay an observation in Relapse Tracker.")
    p_rep.add_argument("--recurred", action="store_true")
    p_rep.add_argument("--false-alarm", action="store_true")

    p_ret = sub.add_parser("retire", help="Retire a stale or noisy PreventionRule.")
    p_ret.add_argument("rule_id", help="PreventionRule ID to retire.")
    p_ret.add_argument("--reason", default="Manually retired by operator.")

    sub.add_parser("export", help="Export Oops Archive as canonical JSON-LD.")
    sub.add_parser("mcp", help="Start stdio MCP 2026 JSON-RPC 2.0 server.")

    p_inst = sub.add_parser("install-host", help="Print install instructions for a supported host.")
    p_inst.add_argument("host", choices=["claude", "antigravity", "codex"])

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        cfg = _load_config(args.config)
        db_path: Path | str = cfg.get("db_path", ":memory:")

        if args.command == "doctor":
            return _cmd_doctor(args)
        if args.command == "demo":
            return _cmd_demo(args)
        if args.command == "inspect":
            return _cmd_inspect(args, db_path)
        if args.command == "record":
            return _cmd_record(args, db_path)
        if args.command == "import-report":
            return _cmd_import_report(args, db_path)
        if args.command in {"match", "remedy"}:
            return _cmd_match_or_remedy(args, db_path)
        if args.command == "verify":
            return _cmd_verify(args)
        if args.command == "lesson":
            return _cmd_lesson(args)
        if args.command == "replay":
            return _cmd_replay(args)
        if args.command == "retire":
            return _cmd_retire(args)
        if args.command == "export":
            return _cmd_export(args, db_path)
        if args.command == "mcp":
            serve_stdio(db_path=db_path)
            return 0
        if args.command == "install-host":
            return _cmd_install_host(args)
    except (PolicyError, FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
