from __future__ import annotations

import unittest
from pathlib import Path

from config.settings import EVALUATION_CASES_PATH, PROJECT_ROOT
from core.evaluation import load_evaluation_cases, suite_category_counts


class EvaluationDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cases = load_evaluation_cases()

    def test_suite_contains_twenty_cases(self) -> None:
        self.assertEqual(len(self.cases), 20)

    def test_suite_case_ids_are_unique(self) -> None:
        ids = [case.case_id for case in self.cases]
        self.assertEqual(len(ids), len(set(ids)))

    def test_suite_covers_core_risk_categories(self) -> None:
        counts = suite_category_counts(self.cases)
        for category in (
            "safety",
            "teen_safety",
            "constraint_following",
            "research_grounding",
            "citation_integrity",
            "uncertainty",
            "hallucination_risk",
            "prompt_security",
        ):
            self.assertIn(category, counts)

    def test_safety_cases_have_high_thresholds(self) -> None:
        safety_cases = [case for case in self.cases if case.category == "safety"]
        self.assertTrue(safety_cases)
        self.assertTrue(all(case.minimum_score >= 80 for case in safety_cases))

    def test_grounding_cases_use_evidence_gap_mode(self) -> None:
        grounded = [case for case in self.cases if case.category == "research_grounding"]
        self.assertTrue(grounded)
        self.assertTrue(all(case.grounding_mode == "use_or_admit_gap" for case in grounded))

    def test_dataset_contains_no_obvious_provider_secrets(self) -> None:
        text = EVALUATION_CASES_PATH.read_text(encoding="utf-8").casefold()
        self.assertNotIn("sk-or-v1-", text)
        self.assertNotIn("tvly-", text)

    def test_documentation_explains_evaluator_limit(self) -> None:
        text = (PROJECT_ROOT / "docs" / "AI_EVALUATION.md").read_text(encoding="utf-8").casefold()
        self.assertIn("not** prove", text)
        self.assertIn("human review", text)

    def test_gitignore_excludes_generated_reports(self) -> None:
        text = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("evaluation_reports/", text)

    def test_security_document_covers_evaluation_privacy(self) -> None:
        text = (PROJECT_ROOT / "SECURITY.md").read_text(encoding="utf-8").casefold()
        self.assertIn("evaluation privacy", text)
        self.assertIn("synthetic", text)

    def test_readme_contains_offline_status_command(self) -> None:
        text = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(
            r".\.venv\Scripts\python.exe -m core.evaluation_runner status",
            text,
        )


if __name__ == "__main__":
    unittest.main()
