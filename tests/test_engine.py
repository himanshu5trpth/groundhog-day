"""Unit tests for Groundhog Day's 4R neurosymbolic engine."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from groundhog_day.engine import (  # noqa: E402
    adapt_remedy,
    backtest_rule,
    build_demo_archive,
    evaluate_lesson_court,
    match_cases,
    replay_and_track_relapse,
    retire_rule,
    run_demo,
    satisfies_semver_range,
    segment_failure_trace,
    synthesize_prevention_rule,
    verify_remedy,
)
from groundhog_day.models import (  # noqa: E402
    ApplicabilityCondition,
    EnvironmentSpec,
    PreventionRule,
    RemedyAttempt,
)


class EngineTests(unittest.TestCase):
    def test_semver_range_evaluation(self) -> None:
        self.assertTrue(satisfies_semver_range("3.11.8", ">=3.10,<3.12"))
        self.assertFalse(satisfies_semver_range("3.12.4", ">=3.10,<3.12"))
        self.assertTrue(satisfies_semver_range("2.1.0", "^2.0.0"))
        self.assertFalse(satisfies_semver_range("1.9.0", "^2.0.0"))
        self.assertTrue(satisfies_semver_range("1.2.5", "~1.2.0"))
        self.assertFalse(satisfies_semver_range("1.3.0", "~1.2.0"))

    def test_oops_archive_segmentation(self) -> None:
        trace = (
            "Traceback (most recent call last):\n"
            "  File 'main.py', line 10\n"
            "PydanticImportError: BaseSettings moved to pydantic-settings\n"
            "pydantic==2.6.1"
        )
        case = segment_failure_trace(trace)
        self.assertEqual(case.error_class, "PydanticImportError")
        self.assertEqual(case.component, "pydantic")
        self.assertEqual(case.component_version, "2.6.1")
        self.assertIn("basesettings", case.hyperedge.symptom_tokens)

    def test_lesson_court_rejects_incompatible_and_accepts_compatible(self) -> None:
        archive, _, _ = build_demo_archive()
        env = EnvironmentSpec(
            os_name="linux",
            python_version="3.12.4",
            schema_version="2.1.0",
            component_versions={"pydantic": "2.7.1"},
        )
        inc = segment_failure_trace(
            "PydanticImportError: BaseSettings has been moved to pydantic-settings pydantic==2.7.1",
            environment=env,
            component="pydantic",
            component_version="2.7.1",
        )
        matches = match_cases(inc, archive)
        by_id = {m.case.case_id: m for m in matches}
        self.assertFalse(by_id["GH-001"].verdict.accepted)
        self.assertTrue(
            any("Python version conflict" in r for r in by_id["GH-001"].verdict.reasons)
        )
        self.assertTrue(by_id["GH-002"].verdict.accepted)
        self.assertTrue(any("3.12.4" in s for s in by_id["GH-002"].adapted_steps))

    def test_verification_receipt_gate_and_rule_backtest(self) -> None:
        case = segment_failure_trace("PydanticImportError: BaseSettings moved")
        remedy = RemedyAttempt(
            remedy_id="REM-X",
            title="Migrate BaseSettings",
            steps=["Install pydantic-settings"],
            applicability=ApplicabilityCondition(python_range=">=3.11", schema_range="^2.0.0"),
        )
        failed_rc = verify_remedy(
            case,
            remedy,
            pre_exit_code=1,
            post_exit_code=1,
            pre_signature="err",
            post_signature="err",
        )
        self.assertFalse(failed_rc.passed)
        self.assertFalse(remedy.verified)

        passed_rc = verify_remedy(
            case,
            remedy,
            pre_exit_code=1,
            post_exit_code=0,
            pre_signature="PydanticImportError: BaseSettings moved",
            post_signature="OK: all tests passed",
        )
        self.assertTrue(passed_rc.passed)
        self.assertTrue(remedy.verified)
        self.assertEqual(case.root_cause_status, "resolved")

        _, positives, negatives = build_demo_archive()
        rule = synthesize_prevention_rule(case, remedy, [case, *positives], negatives)
        self.assertIsNotNone(rule.backtest)
        assert rule.backtest is not None
        self.assertTrue(rule.backtest.gate_passed)
        self.assertEqual(rule.status, "active")

    def test_backtest_blocks_noisy_rule(self) -> None:
        _, positives, negatives = build_demo_archive()
        noisy = PreventionRule(
            rule_id="RULE-NOISY",
            source_case_id="GH-002",
            title="Overbroad rule",
            pattern_tokens=["error", "failed", "missing"],
            error_class="ZeroDivisionError",
            applicability=ApplicabilityCondition(python_range=">=3.8", schema_range=">=1.0.0"),
            advice="Check everything",
            status="draft",
        )
        report = backtest_rule(noisy, positives, negatives, min_precision=0.9, max_fpr=0.0)
        self.assertFalse(report.gate_passed)
        self.assertEqual(noisy.status, "draft")

    def test_relapse_tracker_auto_retires_stale_rule(self) -> None:
        dossier = run_demo()
        rule = dossier.synthesized_rule
        assert rule is not None
        self.assertEqual(rule.status, "active")
        rec1 = replay_and_track_relapse(rule, dossier.incident_case, recurred=True)
        self.assertEqual(rec1.action_taken, "auto_retired")
        self.assertEqual(rule.status, "retired")

        rule2 = PreventionRule(
            rule_id="RULE-2",
            source_case_id="GH-002",
            title="Manual retire test",
            pattern_tokens=["basesettings"],
            error_class="PydanticImportError",
            applicability=ApplicabilityCondition(),
            advice="Use pydantic-settings",
            status="active",
        )
        retire_rule(rule2, "Superseded by v3")
        self.assertEqual(rule2.status, "retired")
        self.assertIn("Superseded", rule2.retired_reason)

    def test_run_demo_end_to_end(self) -> None:
        dossier = run_demo()
        self.assertEqual(dossier.incident_case.case_id, "GH-NEW-001")
        self.assertIsNotNone(dossier.winning_candidate)
        assert dossier.winning_candidate is not None
        self.assertEqual(dossier.winning_candidate.case.case_id, "GH-002")
        self.assertIsNotNone(dossier.verification_receipt)
        assert dossier.verification_receipt is not None
        self.assertTrue(dossier.verification_receipt.passed)
        self.assertIsNotNone(dossier.synthesized_rule)
        assert dossier.synthesized_rule is not None
        self.assertEqual(dossier.synthesized_rule.status, "active")


if __name__ == "__main__":
    unittest.main()
