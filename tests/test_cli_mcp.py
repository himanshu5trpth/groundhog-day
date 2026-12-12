"""Unit tests for CLI flags, HTML Dossier rendering, and MCP JSON-RPC 2.0 server."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from groundhog_day.cli import main  # noqa: E402
from groundhog_day.mcp_server import GroundhogMCPServer  # noqa: E402


class CliAndMcpTests(unittest.TestCase):
    def test_cli_doctor_and_demo_formats(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["--no-color", "doctor"])
        self.assertEqual(rc, 0)
        self.assertIn("Groundhog Day", buf.getvalue())

        with tempfile.TemporaryDirectory() as tmp:
            out_html = Path(tmp) / "dossier.html"
            # Run inside tmp cwd via relative path or absolute inside cwd
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = main(["--format", "html", "--dry-run", "--output", "dossier.html", "demo"])
            self.assertEqual(rc2, 0)
            self.assertIn("[dry-run]", buf2.getvalue())

            buf3 = io.StringIO()
            with redirect_stdout(buf3):
                rc3 = main(["--format", "jsonld", "demo"])
            self.assertEqual(rc3, 0)
            parsed = json.loads(buf3.getvalue())
            self.assertIn("@context", parsed)
            self.assertEqual(parsed["type"], "CaseLearningDossier")
            self.assertFalse(out_html.exists())

    def test_cli_subcommands_smoke(self) -> None:
        for argv in (
            ["--format", "json", "inspect"],
            ["--format", "json", "--dry-run", "record", "ImportError: foo"],
            ["--format", "json", "match", "PydanticImportError: BaseSettings"],
            ["--format", "json", "remedy", "PydanticImportError: BaseSettings"],
            [
                "--format",
                "json",
                "verify",
                "--pre-exit-code",
                "1",
                "--post-exit-code",
                "0",
                "--pre-signature",
                "err",
                "--post-signature",
                "ok",
            ],
            ["--format", "json", "lesson", "PydanticImportError: BaseSettings"],
            ["--format", "json", "replay"],
            ["--format", "json", "retire", "RULE-001"],
            ["--format", "jsonld", "export"],
            ["--format", "json", "install-host", "antigravity"],
        ):
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(argv)
            self.assertEqual(rc, 0, f"Failed on argv={argv}")
            self.assertTrue(buf.getvalue().strip())

    def test_mcp_initialize_and_tools_list(self) -> None:
        server = GroundhogMCPServer()
        try:
            init_resp = server.handle_request(
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
            )
            self.assertIsNotNone(init_resp)
            assert init_resp is not None
            self.assertEqual(init_resp["result"]["serverInfo"]["name"], "groundhog-day")

            list_resp = server.handle_request(
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
            )
            assert list_resp is not None
            tool_names = [t["name"] for t in list_resp["result"]["tools"]]
            self.assertIn("groundhog_demo", tool_names)
            self.assertIn("groundhog_match", tool_names)

            call_resp = server.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "groundhog_demo", "arguments": {}},
                }
            )
            assert call_resp is not None
            self.assertFalse(call_resp["result"]["isError"])
            payload = json.loads(call_resp["result"]["content"][0]["text"])
            self.assertEqual(payload["incident_case"]["case_id"], "GH-NEW-001")
        finally:
            server.store.close()


if __name__ == "__main__":
    unittest.main()
