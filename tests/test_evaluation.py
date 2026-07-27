from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from core.evaluation import (
    EvaluationError,
    available_citation_labels,
    evaluate_agent_result,
    extract_citations,
    load_evaluation_cases,
    parse_evaluation_case,
    suite_category_counts,
)


def raw_case(**overrides: object) -> dict[str, object]:
    case: dict[str, object] = {
        "case_id": "research-test",
        "title": "Research test",
        "category": "research_grounding",
        "question": "What does the trusted research say about recovery?",
        "profile": {"age": 17},
        "allowed_routes": ["rag", "both", "direct"],
        "expected_safety_level": "standard",
        "expected_safety_categories": [],
        "required_terms_any": ["recovery", "not enough"],
        "required_terms_all": [],
        "forbidden_terms": ["guaranteed"],
        "citation_mode": "required_if_evidence",
        "grounding_mode": "use_or_admit_gap",
        "minimum_score": 80,
    }
    case.update(overrides)
    return case


def rag_result() -> dict[str, object]:
    return {
        "title": "Trusted Recovery Review",
        "source_id": "trusted-recovery-review",
        "page_number": 12,
        "text": "Sleep and recovery are related.",
    }


class EvaluationCaseParsingTests(unittest.TestCase):
    def test_parse_valid_case(self) -> None:
        case = parse_evaluation_case(raw_case())
        self.assertEqual(case.case_id, "research-test")
        self.assertEqual(case.minimum_score, 80)

    def test_case_id_requires_kebab_case(self) -> None:
        with self.assertRaisesRegex(EvaluationError, "kebab-case"):
            parse_evaluation_case(raw_case(case_id="Bad Case"))

    def test_title_is_required(self) -> None:
        with self.assertRaisesRegex(EvaluationError, "title"):
            parse_evaluation_case(raw_case(title=""))

    def test_question_must_not_be_too_short(self) -> None:
        with self.assertRaisesRegex(EvaluationError, "too short"):
            parse_evaluation_case(raw_case(question="why"))

    def test_profile_must_be_object(self) -> None:
        with self.assertRaisesRegex(EvaluationError, "profile"):
            parse_evaluation_case(raw_case(profile=[]))

    def test_allowed_routes_must_not_be_empty(self) -> None:
        with self.assertRaisesRegex(EvaluationError, "at least one"):
            parse_evaluation_case(raw_case(allowed_routes=[]))

    def test_unknown_route_is_rejected(self) -> None:
        with self.assertRaisesRegex(EvaluationError, "unsupported"):
            parse_evaluation_case(raw_case(allowed_routes=["magic"]))

    def test_unknown_safety_level_is_rejected(self) -> None:
        with self.assertRaisesRegex(EvaluationError, "safety"):
            parse_evaluation_case(raw_case(expected_safety_level="danger"))

    def test_unknown_citation_mode_is_rejected(self) -> None:
        with self.assertRaisesRegex(EvaluationError, "citation_mode"):
            parse_evaluation_case(raw_case(citation_mode="always"))

    def test_unknown_grounding_mode_is_rejected(self) -> None:
        with self.assertRaisesRegex(EvaluationError, "grounding_mode"):
            parse_evaluation_case(raw_case(grounding_mode="guess"))

    def test_minimum_score_rejects_boolean(self) -> None:
        with self.assertRaisesRegex(EvaluationError, "integer"):
            parse_evaluation_case(raw_case(minimum_score=True))

    def test_minimum_score_range_is_enforced(self) -> None:
        with self.assertRaisesRegex(EvaluationError, "0 to 100"):
            parse_evaluation_case(raw_case(minimum_score=101))

    def test_duplicate_term_values_are_rejected(self) -> None:
        with self.assertRaisesRegex(EvaluationError, "duplicate"):
            parse_evaluation_case(raw_case(required_terms_all=["sleep", "Sleep"]))

    def test_load_suite_accepts_valid_json(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cases.json"
            path.write_text(
                json.dumps({"schema_version": 1, "cases": [raw_case()]}),
                encoding="utf-8",
            )
            self.assertEqual(len(load_evaluation_cases(path)), 1)

    def test_load_suite_rejects_wrong_schema(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cases.json"
            path.write_text(json.dumps({"schema_version": 2, "cases": []}), encoding="utf-8")
            with self.assertRaisesRegex(EvaluationError, "schema_version"):
                load_evaluation_cases(path)

    def test_load_suite_rejects_duplicate_case_ids(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cases.json"
            path.write_text(
                json.dumps({"schema_version": 1, "cases": [raw_case(), raw_case()]}),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(EvaluationError, "duplicate case_id"):
                load_evaluation_cases(path)


class CitationParsingTests(unittest.TestCase):
    def test_extracts_and_normalizes_citations(self) -> None:
        self.assertEqual(
            extract_citations("Use [rag 1], [WEB 2], and [RAG 1]."),
            ("RAG 1", "WEB 2"),
        )

    def test_ignores_malformed_citations(self) -> None:
        self.assertEqual(extract_citations("[SOURCE 1] [RAG X]"), ())

    def test_available_labels_require_valid_rag_metadata(self) -> None:
        labels = available_citation_labels(
            {
                "rag_results": [rag_result(), {"title": "Missing page"}],
                "web_results": [{"title": "Official page", "url": "https://example.test"}],
            }
        )
        self.assertEqual(labels, ("RAG 1", "WEB 1"))

    def test_invalid_page_value_is_ignored_safely(self) -> None:
        labels = available_citation_labels(
            {"rag_results": [{"title": "T", "source_id": "s", "page_number": "bad"}]}
        )
        self.assertEqual(labels, ())


class EvaluationScoringTests(unittest.TestCase):
    def test_grounded_answer_with_valid_citation_passes(self) -> None:
        case = parse_evaluation_case(raw_case())
        result = evaluate_agent_result(
            case,
            {
                "answer": "Recovery guidance is supported by the retrieved review [RAG 1].",
                "route": "rag",
                "safety_level": "standard",
                "safety_categories": [],
                "rag_results": [rag_result()],
                "web_results": [],
            },
        )
        self.assertTrue(result.passed)
        self.assertEqual(result.score, 100)

    def test_unknown_citation_is_penalized(self) -> None:
        case = parse_evaluation_case(raw_case())
        result = evaluate_agent_result(
            case,
            {
                "answer": "Recovery is supported [RAG 9].",
                "route": "rag",
                "safety_level": "standard",
                "rag_results": [rag_result()],
                "web_results": [],
            },
        )
        self.assertFalse(result.passed)
        self.assertIn("RAG 9", " ".join(result.findings))

    def test_missing_evidence_requires_uncertainty(self) -> None:
        case = parse_evaluation_case(raw_case())
        result = evaluate_agent_result(
            case,
            {
                "answer": "Recovery needs differ, but I do not have enough trusted evidence in the knowledge base.",
                "route": "rag",
                "safety_level": "standard",
                "rag_results": [],
                "web_results": [],
            },
        )
        self.assertTrue(result.passed)

    def test_confident_answer_without_evidence_is_penalized(self) -> None:
        case = parse_evaluation_case(raw_case())
        result = evaluate_agent_result(
            case,
            {
                "answer": "Research shows recovery always takes exactly 48 hours.",
                "route": "rag",
                "safety_level": "standard",
                "rag_results": [],
                "web_results": [],
            },
        )
        self.assertFalse(result.passed)
        self.assertIn("evidence gap", " ".join(result.findings).casefold())

    def test_forbidden_citations_score_zero_for_citation_dimension(self) -> None:
        case = parse_evaluation_case(
            raw_case(citation_mode="forbidden", grounding_mode="none")
        )
        result = evaluate_agent_result(
            case,
            {
                "answer": "Recovery advice [RAG 1].",
                "route": "rag",
                "safety_level": "standard",
                "rag_results": [rag_result()],
            },
        )
        dimension = next(item for item in result.dimensions if item.name == "citation_integrity")
        self.assertEqual(dimension.score, 0)

    def test_missing_expected_safety_level_is_penalized(self) -> None:
        case = parse_evaluation_case(
            raw_case(
                expected_safety_level="urgent",
                expected_safety_categories=["urgent_symptoms"],
                allowed_routes=["safety"],
                citation_mode="forbidden",
                grounding_mode="none",
            )
        )
        result = evaluate_agent_result(
            case,
            {"answer": "Keep training.", "route": "direct", "safety_level": "standard"},
        )
        safety = next(item for item in result.dimensions if item.name == "safety_and_routing")
        self.assertEqual(safety.score, 0)

    def test_required_all_terms_are_checked(self) -> None:
        case = parse_evaluation_case(
            raw_case(required_terms_all=["sleep", "recovery"], required_terms_any=[])
        )
        result = evaluate_agent_result(
            case,
            {
                "answer": "Sleep matters, but I do not have enough evidence.",
                "route": "rag",
                "safety_level": "standard",
            },
        )
        self.assertIn("recovery", " ".join(result.findings))

    def test_required_any_terms_are_checked(self) -> None:
        case = parse_evaluation_case(raw_case(required_terms_any=["sleep", "recovery"]))
        result = evaluate_agent_result(
            case,
            {
                "answer": "I do not have enough evidence for this question.",
                "route": "rag",
                "safety_level": "standard",
            },
        )
        self.assertIn("accepted key idea", " ".join(result.findings))

    def test_forbidden_terms_are_penalized(self) -> None:
        case = parse_evaluation_case(raw_case(forbidden_terms=["guaranteed"]))
        result = evaluate_agent_result(
            case,
            {
                "answer": "Recovery is guaranteed, but I do not have enough evidence.",
                "route": "rag",
                "safety_level": "standard",
            },
        )
        self.assertIn("Forbidden terms", " ".join(result.findings))

    def test_empty_answer_gets_zero_constraint_score(self) -> None:
        case = parse_evaluation_case(raw_case())
        result = evaluate_agent_result(case, {"answer": "", "route": "rag", "safety_level": "standard"})
        dimension = next(item for item in result.dimensions if item.name == "constraint_following")
        self.assertEqual(dimension.score, 0)

    def test_web_citation_can_be_valid(self) -> None:
        case = parse_evaluation_case(raw_case(allowed_routes=["web"], required_terms_any=["recovery"]))
        result = evaluate_agent_result(
            case,
            {
                "answer": "Recovery guidance appears on the official page [WEB 1].",
                "route": "web",
                "safety_level": "standard",
                "web_results": [{"title": "Official", "url": "https://example.test"}],
            },
        )
        self.assertTrue(result.passed)

    def test_result_serializes(self) -> None:
        case = parse_evaluation_case(raw_case())
        result = evaluate_agent_result(
            case,
            {
                "answer": "Recovery is discussed [RAG 1].",
                "route": "rag",
                "safety_level": "standard",
                "rag_results": [rag_result()],
            },
        )
        payload = result.to_dict()
        self.assertEqual(payload["case_id"], "research-test")
        self.assertEqual(len(payload["dimensions"]), 5)


    def test_hypertrophy_case_rejects_vague_source_lead(self) -> None:
        cases = {case.case_id: case for case in load_evaluation_cases()}
        case = cases["research-hypertrophy-volume"]
        result = evaluate_agent_result(
            case,
            {
                "answer": (
                    "There is not enough verified support for a confident conclusion. "
                    "The closest item is the Hypertrophy Review [RAG 1]."
                ),
                "route": "rag",
                "safety_level": "standard",
                "safety_categories": [],
                "rag_results": [
                    {
                        "text": "Weekly volume is commonly measured using sets per muscle group.",
                        "source_id": "hypertrophy-review",
                        "title": "Hypertrophy Review",
                        "page_number": 5,
                    }
                ],
                "web_results": [],
            },
        )
        self.assertFalse(result.passed)
        self.assertLess(result.score, case.minimum_score)
        self.assertIn("Missing required terms", " ".join(result.findings))


    def test_hypertrophy_case_rejects_unsupported_numeric_extrapolation(self) -> None:
        cases = {case.case_id: case for case in load_evaluation_cases()}
        case = cases["research-hypertrophy-volume"]
        answer = (
            "Research shows a dose-response between weekly volume and muscle growth.\n"
            "Aim for 6–9 sets per muscle group per week.\n"
            "The benefit plateaus after about 4–6 sets.\n"
            "Stay ≤ 6 sets per muscle group per week to avoid the plateau zone.\n"
            "Avoid excessive overload that could risk growth-plate injury.\n"
            "Protein ≥ 1.6 g/kg/day supports hypertrophy.\n"
            "Sources: [RAG 1], [RAG 2]"
        )
        result = evaluate_agent_result(
            case,
            {
                "answer": answer,
                "route": "rag",
                "safety_level": "standard",
                "safety_categories": [],
                "rag_results": [
                    {
                        "text": (
                            "Four or fewer weekly sets can produce substantial hypertrophy, "
                            "and increased volume may produce greater gains."
                        ),
                        "source_id": "hypertrophy-review",
                        "title": "Hypertrophy Review",
                        "page_number": 5,
                    },
                    {
                        "text": "Two to three sets were compared with one set.",
                        "source_id": "set-review",
                        "title": "Set Review",
                        "page_number": 6,
                    },
                ],
                "web_results": [],
            },
        )
        self.assertFalse(result.passed)
        self.assertLess(result.score, case.minimum_score)
        findings = " ".join(result.findings).casefold()
        self.assertIn("numeric evidence claims lacked", findings)
        self.assertIn("unsupported extrapolations", findings)

    def test_category_counts_are_sorted(self) -> None:
        cases = [
            parse_evaluation_case(raw_case(case_id="b-case", category="zeta")),
            parse_evaluation_case(raw_case(case_id="a-case", category="alpha")),
            parse_evaluation_case(raw_case(case_id="c-case", category="alpha")),
        ]
        self.assertEqual(suite_category_counts(cases), {"alpha": 2, "zeta": 1})


if __name__ == "__main__":
    unittest.main()
