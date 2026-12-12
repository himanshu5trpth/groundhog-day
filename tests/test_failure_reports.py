"""Regression tests for report parsing and replay-safe imports."""

from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from groundhog_day.cli import main
from groundhog_day.failure_reports import load_failure_report
from groundhog_day.storage import ArchiveStore

JUNIT = """<testsuites xmlns="urn:sample:junit">
  <testsuite name="tests">
    <properties>
      <property name="Python" value="3.12.6"/>
      <property name="Platform" value="Darwin-24.1"/>
    </properties>
    <testcase classname="test_math" name="test_mean">
      <failure type="AssertionError" message="expected 3">AssertionError: expected 3</failure>
    </testcase>
    <testcase classname="test_math" name="test_median">
      <failure message="expected 3">AssertionError: expected 3</failure>
    </testcase>
    <testcase classname="test_math" name="test_setup">
      <error message="fixture unavailable">RuntimeError: fixture unavailable</error>
    </testcase>
    <testcase classname="test_math" name="test_pass"/>
    <testcase classname="test_math" name="test_skip"><skipped/></testcase>
  </testsuite>
</testsuites>"""


class ReportImportTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = self.enterContext(TemporaryDirectory())
        self.root = Path(directory)
        self.report = self.root / "test-report.xml"
        self.report.write_text(JUNIT, encoding="utf-8")

    def test_junit_makes_distinct_cases_and_captures_environment(self) -> None:
        cases = load_failure_report(self.report)
        self.assertEqual(len(cases), 3)
        self.assertEqual(len({case.case_id for case in cases}), 3)
        self.assertEqual(cases[0].error_class, "AssertionError")
        self.assertEqual(cases[2].error_class, "RuntimeError")
        self.assertEqual(cases[0].environment.os_name, "macos")
        self.assertIn("py:3.12.6", cases[0].hyperedge.env_keys)

    def test_pytest_report_records_failed_stages_and_skips_xfails(self) -> None:
        report = self.root / "test-report.json"
        report.write_text(
            json.dumps(
                {
                    "environment": {"Platform": "Linux-6.1", "Python": "3.11.9"},
                    "tests": [
                        {
                            "nodeid": "test_a.py::test_ok",
                            "outcome": "xfailed",
                            "call": {"outcome": "skipped", "longrepr": "AssertionError"},
                        },
                        {
                            "nodeid": "test_a.py::test_bad",
                            "outcome": "error",
                            "call": {"outcome": "failed", "longrepr": "ValueError: bad value"},
                            "teardown": {"outcome": "failed", "crash": {"message": "RuntimeError: cleanup"}},
                        },
                    ],
                }
            ),
            encoding="utf-8",
        )
        cases = load_failure_report(report)
        self.assertEqual([case.title for case in cases], ["test_a.py::test_bad (call)", "test_a.py::test_bad (teardown)"])
        self.assertEqual([case.error_class for case in cases], ["ValueError", "RuntimeError"])
        self.assertEqual(cases[0].environment.os_name, "linux")

    def test_cli_preview_and_idempotent_import(self) -> None:
        db = self.root / "archive.db"
        config = self.root / "config.json"
        config.write_text(json.dumps({"db_path": str(db)}), encoding="utf-8")
        self.enterContext(patch("groundhog_day.cli.Path.cwd", return_value=self.root))
        options = ["--config", str(config), "--format", "json"]
        command = ["import-report", self.report.name]

        preview = io.StringIO()
        with redirect_stdout(preview):
            self.assertEqual(main([*options, "--dry-run", *command]), 0)
        self.assertFalse(db.exists())
        self.assertEqual(len(json.loads(preview.getvalue())["cases"]), 3)

        first = io.StringIO()
        with redirect_stdout(first):
            self.assertEqual(main([*options, *command]), 0)
        self.assertEqual(json.loads(first.getvalue())["imported"], 3)

        store = ArchiveStore(db)
        try:
            case = store.list_cases()[0]
            case.root_cause_status = "reviewed"
            store.save_case(case)
        finally:
            store.close()
        again = io.StringIO()
        with redirect_stdout(again):
            self.assertEqual(main([*options, *command]), 0)
        self.assertEqual(json.loads(again.getvalue())["imported"], 0)
        store = ArchiveStore(db)
        try:
            self.assertEqual(len(store.list_cases()), 3)
            self.assertEqual(store.get_case(case.case_id).root_cause_status, "reviewed")
        finally:
            store.close()

    def test_invalid_report_is_rejected_before_opening_archive(self) -> None:
        self.report.write_text("<testsuites><testsuite></testsuites>", encoding="utf-8")
        err = io.StringIO()
        with patch("groundhog_day.cli.Path.cwd", return_value=self.root), redirect_stderr(err):
            self.assertEqual(main(["import-report", self.report.name]), 1)
        self.assertIn("Invalid JUnit XML", err.getvalue())


if __name__ == "__main__":
    unittest.main()
