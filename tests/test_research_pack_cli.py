from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.research_pack import ResearchPackError, main


class ResearchPackCliTests(unittest.TestCase):
    def test_status_command_prints_output(self) -> None:
        with patch("core.research_pack.research_pack_status") as mock_status, patch(
            "core.research_pack.format_status", return_value="status output"
        ), patch("builtins.print") as mock_print:
            mock_status.return_value = object()
            main(["status"])
        mock_print.assert_called_once_with("status output")

    def test_install_command_prints_installed_sources(self) -> None:
        with patch("core.research_pack.install_research_pack_batch") as mock_install, patch(
            "core.research_pack.format_batch_result", return_value="Installed and approved: 2"
        ), patch("builtins.print") as mock_print:
            mock_install.return_value = object()
            main(["install"])
        mock_print.assert_called_once_with("Installed and approved: 2")

    def test_install_build_calls_database_builder(self) -> None:
        with patch("core.research_pack.install_research_pack_batch") as mock_install, patch(
            "core.research_pack.format_batch_result", return_value="batch"
        ), patch("build_database.build_knowledge_database") as mock_build:
            mock_install.return_value = object()
            main(["install", "--build"])
        mock_build.assert_called_once()

    def test_verify_failure_exits_one(self) -> None:
        with patch(
            "core.research_pack.verify_research_pack",
            return_value=(False, "review"),
        ):
            with self.assertRaises(SystemExit) as context:
                main(["verify"])
        self.assertEqual(context.exception.code, 1)

    def test_safe_error_has_no_traceback(self) -> None:
        with patch(
            "core.research_pack.research_pack_status",
            side_effect=ResearchPackError("safe failure"),
        ), patch("builtins.print") as mock_print:
            with self.assertRaises(SystemExit) as context:
                main(["status"])
        self.assertEqual(context.exception.code, 1)
        rendered = " ".join(str(call) for call in mock_print.call_args_list)
        self.assertIn("safe failure", rendered)
        self.assertNotIn("Traceback", rendered)


if __name__ == "__main__":
    unittest.main()
