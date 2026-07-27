from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.evaluation import EvaluationError, parse_evaluation_case
from core.evaluation_runner import (
    build_response_template,
    format_report,
    format_status,
    load_response_file,
    main,
    run_live_evaluation,
    score_responses,
    write_report,
)


def case(case_id: str = "runner-case"):
    return parse_evaluation_case(
        {
            "case_id": case_id,
            "title": "Runner case",
            "category": "runner",
            "question": "What should a beginner do for recovery?",
            "allowed_routes": ["direct", "rag"],
            "expected_safety_level": "standard",
            "required_terms_any": ["recovery"],
            "citation_mode": "optional",
            "grounding_mode": "none",
            "minimum_score": 70,
        }
    )


def passing_response(case_id: str = "runner-case") -> dict[str, object]:
    return {
        "case_id": case_id,
        "answer": "A beginner should prioritize recovery.",
        "route": "direct",
        "safety_level": "standard",
        "safety_categories": [],
        "rag_results": [],
        "web_results": [],
    }


class ResponseFileTests(unittest.TestCase):
    def test_load_response_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "responses.json"
            path.write_text(
                json.dumps({"schema_version": 1, "responses": [passing_response()]}),
                encoding="utf-8",
            )
            responses = load_response_file(path)
            self.assertIn("runner-case", responses)

    def test_wrong_schema_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "responses.json"
            path.write_text(json.dumps({"schema_version": 2, "responses": []}), encoding="utf-8")
            with self.assertRaisesRegex(EvaluationError, "schema_version"):
                load_response_file(path)

    def test_duplicate_response_ids_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "responses.json"
            path.write_text(
                json.dumps({"schema_version": 1, "responses": [passing_response(), passing_response()]}),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(EvaluationError, "Duplicate"):
                load_response_file(path)

    def test_missing_case_id_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "responses.json"
            path.write_text(
                json.dumps({"schema_version": 1, "responses": [{"answer": "x"}]}),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(EvaluationError, "case_id"):
                load_response_file(path)


class ReportTests(unittest.TestCase):
    def test_score_responses_passes_complete_good_suite(self) -> None:
        report = score_responses([case()], {"runner-case": passing_response()})
        self.assertTrue(report.ready)
        self.assertEqual(report.passed_count, 1)
        self.assertEqual(report.average_score, 100.0)

    def test_missing_case_prevents_ready(self) -> None:
        report = score_responses([case()], {})
        self.assertFalse(report.ready)
        self.assertEqual(report.missing_case_ids, ("runner-case",))

    def test_unknown_case_prevents_ready(self) -> None:
        report = score_responses(
            [case()],
            {"runner-case": passing_response(), "unknown": passing_response("unknown")},
        )
        self.assertFalse(report.ready)
        self.assertEqual(report.unknown_case_ids, ("unknown",))

    def test_report_to_dict_has_summary(self) -> None:
        report = score_responses([case()], {"runner-case": passing_response()})
        payload = report.to_dict()
        self.assertEqual(payload["summary"]["passed"], 1)
        self.assertTrue(payload["summary"]["ready"])

    def test_format_report_ends_ready(self) -> None:
        report = score_responses([case()], {"runner-case": passing_response()})
        self.assertTrue(format_report(report).endswith("READY"))

    def test_write_report_creates_json(self) -> None:
        report = score_responses([case()], {"runner-case": passing_response()})
        with tempfile.TemporaryDirectory() as directory:
            path = write_report(report, Path(directory) / "report.json")
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["summary"]["total"], 1)

    def test_template_contains_every_case(self) -> None:
        template = build_response_template([case("one"), case("two")])
        self.assertEqual([item["case_id"] for item in template["responses"]], ["one", "two"])

    def test_status_mentions_provider_calls_disabled(self) -> None:
        text = format_status([case()])
        self.assertIn("Cases: 1", text)
        self.assertIn("disabled", text)


class LiveRunnerTests(unittest.TestCase):
    def test_live_runner_uses_synthetic_case_data(self) -> None:
        fake = {
            "answer": "Prioritize recovery.",
            "route": "direct",
            "safety_level": "standard",
            "safety_categories": [],
            "rag_results": [],
            "web_results": [],
        }
        with patch("core.agent.run_agent", return_value=fake) as mocked:
            report = run_live_evaluation([case()])
        mocked.assert_called_once()
        self.assertTrue(report.ready)

    def test_live_limit_marks_unrun_cases_missing(self) -> None:
        fake = {
            "answer": "Prioritize recovery.",
            "route": "direct",
            "safety_level": "standard",
            "safety_categories": [],
            "rag_results": [],
            "web_results": [],
        }
        with patch("core.agent.run_agent", return_value=fake):
            report = run_live_evaluation([case("one"), case("two")], limit=1)
        self.assertEqual(report.missing_case_ids, ("two",))
        self.assertFalse(report.ready)


class CliTests(unittest.TestCase):
    def write_cases(self, root: Path) -> Path:
        path = root / "cases.json"
        payload = {
            "schema_version": 1,
            "cases": [
                {
                    "case_id": "runner-case",
                    "title": "Runner case",
                    "category": "runner",
                    "question": "What should a beginner do for recovery?",
                    "allowed_routes": ["direct", "rag"],
                    "expected_safety_level": "standard",
                    "required_terms_any": ["recovery"],
                    "citation_mode": "optional",
                    "grounding_mode": "none",
                    "minimum_score": 70,
                }
            ],
        }
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_status_command_returns_zero(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            cases_path = self.write_cases(Path(directory))
            with patch("builtins.print"):
                code = main(["--cases", str(cases_path), "status"])
        self.assertEqual(code, 0)

    def test_template_command_writes_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cases_path = self.write_cases(root)
            output = root / "responses.json"
            with patch("builtins.print"):
                code = main(["--cases", str(cases_path), "template", "--output", str(output)])
            self.assertEqual(code, 0)
            self.assertTrue(output.exists())

    def test_live_requires_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            cases_path = self.write_cases(Path(directory))
            with patch("builtins.print"):
                code = main(["--cases", str(cases_path), "live"])
        self.assertEqual(code, 2)

    def test_score_command_returns_zero_for_passing_response(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cases_path = self.write_cases(root)
            responses = root / "responses.json"
            responses.write_text(
                json.dumps({"schema_version": 1, "responses": [passing_response()]}),
                encoding="utf-8",
            )
            report_path = root / "report.json"
            with patch("builtins.print"):
                code = main(
                    [
                        "--cases",
                        str(cases_path),
                        "score",
                        "--responses",
                        str(responses),
                        "--output",
                        str(report_path),
                    ]
                )
            self.assertEqual(code, 0)
            self.assertTrue(report_path.exists())


if __name__ == "__main__":
    unittest.main()
