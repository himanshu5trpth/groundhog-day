"""SQLite WAL event log and canonical JSON-LD storage for Groundhog Day."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import (
    ApplicabilityCondition,
    BacktestReport,
    EnvironmentSpec,
    FailureCase,
    PreventionRule,
    RelapseRecord,
    RemedyAttempt,
    TriggerHyperedge,
    VerificationReceipt,
)
from .policy import canonical_json


JSONLD_CONTEXT: dict[str, Any] = {
    "@vocab": "https://groundhog-day.dev/vocab#",
    "schema": "https://schema.org/",
    "id": "@id",
    "type": "@type",
    "name": "schema:name",
    "dateCreated": "schema:dateCreated",
    "cases": "https://groundhog-day.dev/vocab#cases",
    "rules": "https://groundhog-day.dev/vocab#rules",
    "receipts": "https://groundhog-day.dev/vocab#receipts",
    "relapses": "https://groundhog-day.dev/vocab#relapses",
}


class ArchiveStore:
    """Persistent SQLite WAL store for Oops Archive, PreventionRules, Receipts, and Events."""

    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self.db_path = str(db_path)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        if self.db_path != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA foreign_keys=ON;")
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS cases (
                case_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                error_class TEXT NOT NULL,
                component TEXT NOT NULL,
                component_version TEXT NOT NULL,
                root_cause_status TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS rules (
                rule_id TEXT PRIMARY KEY,
                source_case_id TEXT NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS receipts (
                receipt_id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL,
                remedy_id TEXT NOT NULL,
                passed INTEGER NOT NULL,
                digest TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                verified_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS relapses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rule_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                recurred INTEGER NOT NULL,
                false_alarm INTEGER NOT NULL,
                relapse_rate REAL NOT NULL,
                staleness_score REAL NOT NULL,
                action_taken TEXT NOT NULL,
                recorded_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS event_log (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                digest TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def _now(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def log_event(self, event_type: str, entity_id: str, digest: str, payload: Any) -> None:
        self._append_event(event_type, entity_id, digest, payload)
        self._conn.commit()

    def _append_event(self, event_type: str, entity_id: str, digest: str, payload: Any) -> None:
        self._conn.execute(
            """
            INSERT INTO event_log (event_type, entity_id, digest, payload_json, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (event_type, entity_id, digest, canonical_json(payload), self._now()),
        )

    def _write_case(self, case: FailureCase, *, replace: bool) -> bool:
        conflict = "REPLACE" if replace else "IGNORE"
        cursor = self._conn.execute(
            f"""
            INSERT OR {conflict} INTO cases
            (case_id, title, error_class, component, component_version, root_cause_status, payload_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                case.case_id,
                case.title,
                case.error_class,
                case.component,
                case.component_version,
                case.root_cause_status,
                canonical_json(case.to_dict()),
                case.created_at or self._now(),
            ),
        )
        return bool(cursor.rowcount)

    def save_case(self, case: FailureCase, digest: str = "") -> None:
        with self._conn:
            self._write_case(case, replace=True)
            self._append_event("case_saved", case.case_id, digest, {"case_id": case.case_id})

    def import_cases(self, cases: list[FailureCase], digest: str) -> int:
        """Save new report cases atomically, preserving any existing archive entries."""
        count = 0
        with self._conn:
            for case in cases:
                if self._write_case(case, replace=False):
                    self._append_event("case_saved", case.case_id, digest, {"case_id": case.case_id})
                    count += 1
        return count

    def list_cases(self) -> list[FailureCase]:
        rows = self._conn.execute(
            "SELECT payload_json FROM cases ORDER BY created_at ASC, case_id ASC"
        ).fetchall()
        return [self._case_from_dict(json.loads(r["payload_json"])) for r in rows]

    def get_case(self, case_id: str) -> FailureCase | None:
        row = self._conn.execute(
            "SELECT payload_json FROM cases WHERE case_id = ?", (case_id,)
        ).fetchone()
        return self._case_from_dict(json.loads(row["payload_json"])) if row else None

    def save_rule(self, rule: PreventionRule, digest: str = "") -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO rules
            (rule_id, source_case_id, title, status, payload_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                rule.rule_id,
                rule.source_case_id,
                rule.title,
                rule.status,
                canonical_json(rule.to_dict()),
                self._now(),
            ),
        )
        self.log_event("rule_saved", rule.rule_id, digest, {"status": rule.status})

    def list_rules(self) -> list[PreventionRule]:
        rows = self._conn.execute(
            "SELECT payload_json FROM rules ORDER BY rule_id ASC"
        ).fetchall()
        return [self._rule_from_dict(json.loads(r["payload_json"])) for r in rows]

    def get_rule(self, rule_id: str) -> PreventionRule | None:
        row = self._conn.execute(
            "SELECT payload_json FROM rules WHERE rule_id = ?", (rule_id,)
        ).fetchone()
        return self._rule_from_dict(json.loads(row["payload_json"])) if row else None

    def save_receipt(self, receipt: VerificationReceipt) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO receipts
            (receipt_id, case_id, remedy_id, passed, digest, payload_json, verified_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                receipt.receipt_id,
                receipt.case_id,
                receipt.remedy_id,
                1 if receipt.passed else 0,
                receipt.digest,
                canonical_json(receipt.to_dict()),
                receipt.verified_at,
            ),
        )
        self.log_event(
            "receipt_saved",
            receipt.receipt_id,
            receipt.digest,
            {"passed": receipt.passed, "case_id": receipt.case_id},
        )

    def list_receipts(self) -> list[VerificationReceipt]:
        rows = self._conn.execute(
            "SELECT payload_json FROM receipts ORDER BY verified_at ASC, receipt_id ASC"
        ).fetchall()
        return [VerificationReceipt(**json.loads(r["payload_json"])) for r in rows]

    def save_relapse(self, record: RelapseRecord, digest: str = "") -> None:
        self._conn.execute(
            """
            INSERT INTO relapses
            (rule_id, case_id, recurred, false_alarm, relapse_rate, staleness_score, action_taken, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.rule_id,
                record.case_id,
                1 if record.recurred else 0,
                1 if record.false_alarm else 0,
                record.relapse_rate,
                record.staleness_score,
                record.action_taken,
                record.recorded_at,
            ),
        )
        self.log_event("relapse_recorded", record.rule_id, digest, record.to_dict())

    def list_relapses(self) -> list[RelapseRecord]:
        rows = self._conn.execute(
            "SELECT rule_id, case_id, recurred, false_alarm, relapse_rate, staleness_score, action_taken, recorded_at FROM relapses ORDER BY id ASC"
        ).fetchall()
        return [
            RelapseRecord(
                rule_id=r["rule_id"],
                case_id=r["case_id"],
                recurred=bool(r["recurred"]),
                false_alarm=bool(r["false_alarm"]),
                relapse_rate=float(r["relapse_rate"]),
                staleness_score=float(r["staleness_score"]),
                action_taken=r["action_taken"],
                recorded_at=r["recorded_at"],
            )
            for r in rows
        ]

    def list_events(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT event_id, event_type, entity_id, digest, payload_json, created_at FROM event_log ORDER BY event_id ASC"
        ).fetchall()
        return [
            {
                "event_id": r["event_id"],
                "event_type": r["event_type"],
                "entity_id": r["entity_id"],
                "digest": r["digest"],
                "payload": json.loads(r["payload_json"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def export_jsonld(self) -> dict[str, Any]:
        """Export the full archive as canonical JSON-LD."""
        cases = [
            {"id": f"urn:groundhog:case:{c.case_id}", "type": "FailureCase", **c.to_dict()}
            for c in self.list_cases()
        ]
        rules = [
            {"id": f"urn:groundhog:rule:{r.rule_id}", "type": "PreventionRule", **r.to_dict()}
            for r in self.list_rules()
        ]
        receipts = [
            {
                "id": f"urn:groundhog:receipt:{rc.receipt_id}",
                "type": "VerificationReceipt",
                **rc.to_dict(),
            }
            for rc in self.list_receipts()
        ]
        relapses = [
            {"type": "RelapseRecord", **rl.to_dict()} for rl in self.list_relapses()
        ]
        return {
            "@context": JSONLD_CONTEXT,
            "id": "urn:groundhog:archive:default",
            "type": "CaseLearningArchive",
            "name": "Groundhog Day 4R Archive",
            "cases": cases,
            "rules": rules,
            "receipts": receipts,
            "relapses": relapses,
        }

    @staticmethod
    def _remedy_from_dict(data: dict[str, Any]) -> RemedyAttempt:
        app_raw = data.get("applicability", {})
        app = ApplicabilityCondition(**app_raw)
        return RemedyAttempt(
            remedy_id=data["remedy_id"],
            title=data["title"],
            steps=list(data.get("steps", [])),
            applicability=app,
            parameters=dict(data.get("parameters", {})),
            verified=bool(data.get("verified", False)),
            outcome=data.get("outcome", "pending"),
        )

    @classmethod
    def _case_from_dict(cls, data: dict[str, Any]) -> FailureCase:
        env = EnvironmentSpec(**data["environment"])
        edge = TriggerHyperedge(**data["hyperedge"])
        attempts = [cls._remedy_from_dict(a) for a in data.get("attempts", [])]
        verified = (
            cls._remedy_from_dict(data["verified_remedy"])
            if data.get("verified_remedy")
            else None
        )
        return FailureCase(
            case_id=data["case_id"],
            title=data["title"],
            raw_trace=data["raw_trace"],
            symptom_signature=data["symptom_signature"],
            error_class=data["error_class"],
            environment=env,
            component=data["component"],
            component_version=data["component_version"],
            hyperedge=edge,
            root_cause_status=data["root_cause_status"],
            attempts=attempts,
            verified_remedy=verified,
            created_at=data.get("created_at", ""),
            tags=list(data.get("tags", [])),
        )

    @staticmethod
    def _rule_from_dict(data: dict[str, Any]) -> PreventionRule:
        app = ApplicabilityCondition(**data["applicability"])
        bt_raw = data.get("backtest")
        bt = BacktestReport(**bt_raw) if bt_raw else None
        return PreventionRule(
            rule_id=data["rule_id"],
            source_case_id=data["source_case_id"],
            title=data["title"],
            pattern_tokens=list(data.get("pattern_tokens", [])),
            error_class=data["error_class"],
            applicability=app,
            advice=data["advice"],
            status=data["status"],
            backtest=bt,
            recurrence_count=int(data.get("recurrence_count", 0)),
            total_checks=int(data.get("total_checks", 0)),
            staleness_score=float(data.get("staleness_score", 0.0)),
            retired_reason=data.get("retired_reason", ""),
        )
