"""Unit tests for policy containment, ActionIntent digests, and SQLite WAL storage."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from groundhog_day.engine import run_demo  # noqa: E402
from groundhog_day.policy import (  # noqa: E402
    PolicyError,
    create_action_intent,
    resolve_safe_path,
    verify_action_intent,
)
from groundhog_day.storage import ArchiveStore  # noqa: E402


class PolicyAndStorageTests(unittest.TestCase):
    def test_path_containment_blocks_escape(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            safe = resolve_safe_path(base, "sub/out.json")
            self.assertTrue(str(safe).startswith(str(base.resolve())))
            with self.assertRaises(PolicyError):
                resolve_safe_path(base, "../../outside.txt")

    def test_action_intent_digest_and_readonly_default(self) -> None:
        payload = {"case_id": "GH-001"}
        dry_intent = create_action_intent("record", "archive.db", payload, dry_run=True)
        self.assertFalse(dry_intent.approved)
        self.assertFalse(verify_action_intent(dry_intent, payload))

        ro_intent = create_action_intent(
            "record", "archive.db", payload, dry_run=False, allow_write=False
        )
        self.assertFalse(ro_intent.approved)

        rw_intent = create_action_intent(
            "record", "archive.db", payload, dry_run=False, allow_write=True
        )
        self.assertTrue(rw_intent.approved)
        self.assertTrue(verify_action_intent(rw_intent, payload))
        self.assertFalse(verify_action_intent(rw_intent, {"case_id": "TAMPERED"}))

    def test_sqlite_wal_roundtrip_and_jsonld(self) -> None:
        dossier = run_demo()
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "archive.sqlite3"
            store = ArchiveStore(db_path)
            try:
                store.save_case(dossier.incident_case, digest="abc123")
                if dossier.synthesized_rule:
                    store.save_rule(dossier.synthesized_rule, digest="def456")
                if dossier.verification_receipt:
                    store.save_receipt(dossier.verification_receipt)
                for rl in dossier.relapse_records:
                    store.save_relapse(rl, digest="ghi789")

                self.assertEqual(len(store.list_cases()), 1)
                self.assertEqual(len(store.list_rules()), 1)
                self.assertEqual(len(store.list_receipts()), 1)
                self.assertGreaterEqual(len(store.list_events()), 4)

                jsonld = store.export_jsonld()
                self.assertIn("@context", jsonld)
                self.assertEqual(jsonld["type"], "CaseLearningArchive")
                self.assertEqual(len(jsonld["cases"]), 1)
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()
