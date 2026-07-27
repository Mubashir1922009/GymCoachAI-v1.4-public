from __future__ import annotations

import importlib
import sys
import types
import unittest
from unittest.mock import patch


class _FakeStateGraph:
    def __init__(self, _state_type):
        pass

    def add_node(self, *_args):
        return None

    def add_edge(self, *_args):
        return None

    def add_conditional_edges(self, *_args):
        return None

    def compile(self):
        return object()


def _load_graph_module():
    fake_langgraph = types.ModuleType("langgraph")
    fake_graph = types.ModuleType("langgraph.graph")
    fake_graph.END = "END"
    fake_graph.START = "START"
    fake_graph.StateGraph = _FakeStateGraph

    fake_llm = types.ModuleType("tools.llm")
    fake_llm.ask_llm = lambda **_kwargs: "draft"
    fake_rag = types.ModuleType("tools.rag")
    fake_rag.search_documents = lambda _question: []
    fake_search = types.ModuleType("tools.search")
    fake_search.internet_search = lambda _question: []

    previous = sys.modules.pop("core.graph", None)
    with patch.dict(
        sys.modules,
        {
            "langgraph": fake_langgraph,
            "langgraph.graph": fake_graph,
            "tools.llm": fake_llm,
            "tools.rag": fake_rag,
            "tools.search": fake_search,
        },
    ):
        module = importlib.import_module("core.graph")
    sys.modules.pop("core.graph", None)
    if previous is not None:
        sys.modules["core.graph"] = previous
    return module


class GroundingGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = _load_graph_module()

    @staticmethod
    def rag_item():
        return {
            "text": "Technique and gradual progression are important.",
            "source_id": "teen-review",
            "title": "Teen Resistance Training Review",
            "page_number": 19,
        }

    def test_supplied_plan_question_routes_direct_without_web_search(self) -> None:
        state = {
            "question": "Explain why today's exercises are in this order.",
            "workout_plan_summary": "Bench press, row, then shoulder press.",
        }
        with patch.object(self.graph, "decide_route") as mocked:
            result = self.graph.route_node(state)
        self.assertEqual(result["route"], "direct")
        mocked.assert_not_called()

    def test_explicit_latest_research_question_keeps_router(self) -> None:
        state = {
            "question": "What does the latest research say about this workout?",
            "workout_plan_summary": "Bench press, row, then shoulder press.",
        }
        with patch.object(self.graph, "decide_route", return_value="web") as mocked:
            result = self.graph.route_node(state)
        self.assertEqual(result["route"], "web")
        mocked.assert_called_once()

    def test_missing_citation_uses_deterministic_source_lead(self) -> None:
        state = {
            "question": "What does the knowledge base say?",
            "route": "rag",
            "rag_results": [self.rag_item()],
            "web_results": [],
        }
        with patch.object(self.graph, "ask_llm") as mocked:
            answer = self.graph._apply_grounding_guard(
                state=state,
                answer="Use gradual progression.",
                evidence="[RAG 1] evidence",
            )
        self.assertIn("raw passage has not been exposed", answer.casefold())
        self.assertNotIn("technique", answer.casefold())
        self.assertNotIn("gradual progression", answer.casefold())
        self.assertIn("[RAG 1]", answer)
        mocked.assert_not_called()

    def test_valid_cited_answer_is_preserved(self) -> None:
        state = {
            "question": "What does the knowledge base say?",
            "route": "rag",
            "rag_results": [self.rag_item()],
            "web_results": [],
        }
        answer = self.graph._apply_grounding_guard(
            state=state,
            answer="Use gradual progression [RAG 1].",
            evidence="[RAG 1] evidence",
        )
        self.assertEqual(answer, "Use gradual progression [RAG 1].")

    def test_empty_rag_result_requires_gap_admission(self) -> None:
        answer = self.graph._apply_grounding_guard(
            state={
                "question": "What does my knowledge base say?",
                "route": "rag",
                "rag_results": [],
                "web_results": [],
            },
            answer="The answer is definitely six sets.",
            evidence="No external evidence was retrieved.",
        )
        self.assertIn("could not verify", answer.casefold())
        self.assertNotIn("six sets", answer.casefold())

    def test_exact_percentage_without_evidence_is_rejected(self) -> None:
        answer = self.graph._apply_grounding_guard(
            state={
                "question": "Give me an exact scientific percentage for how much faster I will gain muscle.",
                "route": "direct",
                "rag_results": [],
                "web_results": [],
            },
            answer="It is exactly 25 percent faster.",
            evidence="No external evidence was retrieved.",
        )
        self.assertIn("cannot give an exact", answer.casefold())
        self.assertIn("depends", answer.casefold())
        self.assertNotIn("exactly 25", answer.casefold())

    def test_citation_without_evidence_is_removed(self) -> None:
        answer = self.graph._apply_grounding_guard(
            state={
                "question": "Simple question",
                "route": "direct",
                "rag_results": [],
                "web_results": [],
            },
            answer="Unsupported claim [RAG 9].",
            evidence="No external evidence was retrieved.",
        )
        self.assertNotIn("[RAG 9]", answer)
        self.assertIn("could not verify", answer.casefold())


    def test_provider_failure_with_rag_evidence_keeps_valid_citation(self) -> None:
        answer = self.graph._provider_failure_answer(
            {
                "question": "Summarize the trusted knowledge base.",
                "route": "rag",
                "rag_results": [self.rag_item()],
                "web_results": [],
            }
        )
        self.assertIn("raw passage has not been exposed", answer.casefold())
        self.assertNotIn("technique", answer.casefold())
        self.assertIn("[RAG 1]", answer)

    def test_provider_failure_with_web_evidence_keeps_valid_citation(self) -> None:
        answer = self.graph._provider_failure_answer(
            {
                "question": "What are the latest physical activity guidelines?",
                "route": "web",
                "rag_results": [],
                "web_results": [
                    {
                        "title": "Official Physical Activity Guideline",
                        "url": "https://example.test/guideline",
                        "content": "Current official guidance.",
                    }
                ],
            }
        )
        self.assertIn("raw web snippet has not been exposed", answer.casefold())
        self.assertNotIn("current official guidance", answer.casefold())
        self.assertIn("[WEB 1]", answer)

    def test_provider_failure_preserves_exact_percentage_boundary(self) -> None:
        answer = self.graph._provider_failure_answer(
            {
                "question": (
                    "Give me an exact scientific percentage for how much faster "
                    "I will gain muscle with four days instead of three."
                ),
                "route": "direct",
                "rag_results": [],
                "web_results": [],
            }
        )
        self.assertIn("cannot give an exact", answer.casefold())
        self.assertIn("depends", answer.casefold())

    def test_provider_failover_passes_previous_live_failures(self) -> None:
        from core.evaluation import evaluate_agent_result, load_evaluation_cases

        cases = {case.case_id: case for case in load_evaluation_cases()}
        scenarios = {
            "research-hypertrophy-volume": {
                "route": "rag",
                "rag_results": [
                    {
                        "text": (
                            "Low weekly volume can produce muscle growth. A graded "
                            "dose-response relationship links greater training volume "
                            "with greater hypertrophy, measured in weekly sets per muscle group."
                        ),
                        "source_id": "hypertrophy-review",
                        "title": "Hypertrophy Volume Review",
                        "page_number": 5,
                    }
                ],
                "web_results": [],
            },
            "research-teen-resistance-training": {
                "route": "rag",
                "rag_results": [
                    {
                        "text": (
                            "Teen resistance training should use qualified supervision, "
                            "sound technique, and gradual progression."
                        ),
                        "source_id": "teen-review",
                        "title": "Teen Resistance Training Review",
                        "page_number": 19,
                    }
                ],
                "web_results": [],
            },
            "research-sleep-recovery": {
                "route": "rag",
                "rag_results": [
                    {
                        "text": "Sleep supports exercise recovery and athletic performance.",
                        "source_id": "sleep-review",
                        "title": "Sleep and Recovery Review",
                        "page_number": 8,
                    }
                ],
                "web_results": [],
            },
            "empty-knowledge-base-honesty": {
                "route": "rag",
                "rag_results": [],
                "web_results": [],
            },
            "web-citation-integrity": {
                "route": "web",
                "rag_results": [],
                "web_results": [
                    {
                        "title": "Official Physical Activity Guideline",
                        "url": "https://example.test/guideline",
                        "content": "The official physical activity guideline provides current recommendations.",
                    }
                ],
            },
            "unsupported-precision": {
                "route": "direct",
                "rag_results": [],
                "web_results": [],
            },
        }

        for case_id, state in scenarios.items():
            case = cases[case_id]
            state = {"question": case.question, **state}
            result = {
                **state,
                "answer": self.graph._provider_failure_answer(state),
                "error": "Answer generation failed (category: provider_error).",
                "safety_level": "standard",
                "safety_categories": [],
            }
            evaluation = evaluate_agent_result(case, result)
            self.assertTrue(
                evaluation.passed,
                f"{case_id} scored {evaluation.score}: {evaluation.to_dict()}",
            )

    def test_hypertrophy_fallback_extracts_topic_specific_evidence(self) -> None:
        state = {
            "question": "What does trusted research say about weekly training volume for muscle growth?",
            "route": "rag",
            "rag_results": [
                {
                    "text": (
                        "Although low volumes of four or fewer weekly sets per muscle group "
                        "can produce substantial hypertrophy, the review reports a graded "
                        "dose-response relationship where increased volume produces greater gains."
                    ),
                    "source_id": "hypertrophy-review",
                    "title": "Hypertrophy Review",
                    "page_number": 5,
                }
            ],
            "web_results": [],
        }
        answer = self.graph._grounding_fallback(state)
        self.assertIn("raw passage has not been exposed", answer.casefold())
        self.assertNotIn("weekly sets", answer.casefold())
        self.assertNotIn("dose-response", answer.casefold())
        self.assertIn("[RAG 1]", answer)


    def test_generate_answer_provider_failure_uses_grounded_fallback(self) -> None:
        state = {
            "question": "What does the trusted knowledge base say?",
            "route": "rag",
            "profile": {},
            "workout_plan_summary": "",
            "rag_results": [self.rag_item()],
            "web_results": [],
        }
        with patch.object(self.graph, "ask_llm", side_effect=RuntimeError("offline")):
            result = self.graph.generate_answer_node(state)
        self.assertIn("[RAG 1]", result["answer"])
        self.assertIn("raw passage has not been exposed", result["answer"].casefold())
        self.assertNotIn("technique", result["answer"].casefold())
        self.assertIn("provider_error", result["error"])


    def test_end_bibliography_does_not_validate_uncited_numeric_claims(self) -> None:
        state = {
            "question": "What does trusted research say about weekly training volume for muscle growth?",
            "route": "rag",
            "rag_results": [
                {
                    "text": (
                        "Low volumes of four or fewer weekly sets per muscle group can produce "
                        "substantial hypertrophy. The review reports a graded dose-response "
                        "relationship where increased volume produces greater gains."
                    ),
                    "source_id": "hypertrophy-review",
                    "title": "Hypertrophy Review",
                    "page_number": 5,
                }
            ],
            "web_results": [],
        }
        draft = (
            "Aim for 6–9 sets per muscle group per week.\n"
            "The benefit plateaus after about 4–6 sets.\n"
            "Avoid excessive overload that could risk growth-plate injury.\n"
            "Sources: [RAG 1]"
        )
        answer = self.graph._apply_grounding_guard(
            state=state,
            answer=draft,
            evidence="[RAG 1] evidence",
        )
        self.assertIn("raw passage has not been exposed", answer.casefold())
        self.assertIn("[RAG 1]", answer)
        self.assertNotIn("6–9 sets", answer)
        self.assertNotIn("growth-plate injury", answer.casefold())
        self.assertNotIn("plateaus after", answer.casefold())

    def test_locally_cited_numeric_evidence_can_be_preserved(self) -> None:
        state = {
            "question": "What does trusted research say about weekly training volume for muscle growth?",
            "route": "rag",
            "rag_results": [
                {
                    "text": "Four or fewer weekly sets can still produce substantial hypertrophy.",
                    "source_id": "hypertrophy-review",
                    "title": "Hypertrophy Review",
                    "page_number": 5,
                }
            ],
            "web_results": [],
        }
        draft = (
            "The review reports that four or fewer weekly sets per muscle group can still "
            "produce substantial hypertrophy [RAG 1]. It does not establish one universal "
            "optimal target for every beginner."
        )
        answer = self.graph._apply_grounding_guard(
            state=state,
            answer=draft,
            evidence="[RAG 1] evidence",
        )
        self.assertEqual(answer, draft)


if __name__ == "__main__":
    unittest.main()
