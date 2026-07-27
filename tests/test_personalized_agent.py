import importlib
import sys
import types
import unittest
from unittest.mock import patch


class PersonalizedAgentPrivacyTests(
    unittest.TestCase,
):
    """Protect chat state and metadata from raw provider error details."""

    def _invoke_graph(
        self,
        *,
        route="direct",
        ask_llm=None,
        search_documents=None,
        internet_search=None,
    ):
        if ask_llm is None:
            ask_llm = lambda **_kwargs: "A safe answer."

        if search_documents is None:
            search_documents = lambda _question: []

        if internet_search is None:
            internet_search = lambda _question: []

        fake_settings = types.ModuleType("config.settings")
        fake_settings.MAX_CONTEXT_CHARS = 10_000
        fake_settings.RAG_DUPLICATE_SIMILARITY = 0.88
        fake_settings.RAG_MAX_RESULTS_PER_SOURCE = 2
        fake_settings.RAG_MIN_RELEVANCE_SCORE = 0.22

        fake_router = types.ModuleType("core.router")
        fake_router.decide_route = lambda _question: route

        fake_llm = types.ModuleType("tools.llm")
        fake_llm.ask_llm = ask_llm

        fake_rag = types.ModuleType("tools.rag")
        fake_rag.search_documents = search_documents

        fake_search = types.ModuleType("tools.search")
        fake_search.internet_search = internet_search

        previous_graph = sys.modules.pop("core.graph", None)

        try:
            with patch.dict(
                sys.modules,
                {
                    "config.settings": fake_settings,
                    "core.router": fake_router,
                    "tools.llm": fake_llm,
                    "tools.rag": fake_rag,
                    "tools.search": fake_search,
                },
            ):
                graph_module = importlib.import_module("core.graph")
                return graph_module.gym_coach_graph.invoke(
                    {
                        "question": (
                            "How should I progress my training?"
                        ),
                        "profile": None,
                        "workout_plan_summary": "",
                        "rag_results": [],
                        "web_results": [],
                    }
                )
        finally:
            sys.modules.pop("core.graph", None)

            if previous_graph is not None:
                sys.modules["core.graph"] = previous_graph

    def test_provider_failure_does_not_reach_chat_state(
        self,
    ) -> None:
        private_marker = "PRIVATE_PROVIDER_MARKER"

        def fail_safely(**_kwargs):
            raise RuntimeError(
                f"{private_marker} response body and request details"
            )

        result = self._invoke_graph(
            ask_llm=fail_safely,
        )

        ui_facing_message = {
            "content": result["answer"],
            "metadata": {
                "error": result["error"],
            },
        }

        self.assertEqual(
            result["error"],
            "Answer generation failed (category: provider_error).",
        )
        self.assertNotIn(private_marker, repr(result))
        self.assertNotIn(
            private_marker,
            repr(ui_facing_message),
        )

    def test_rag_failure_does_not_reach_chat_state(
        self,
    ) -> None:
        private_marker = "PRIVATE_RAG_MARKER"

        def fail_rag(_question):
            raise RuntimeError(
                f"{private_marker} local path and document details"
            )

        result = self._invoke_graph(
            route="rag",
            search_documents=fail_rag,
        )

        ui_facing_message = {
            "content": result["answer"],
            "metadata": {
                "route": result["route"],
                "error": result["error"],
            },
        }

        self.assertEqual(result["route"], "rag")
        self.assertEqual(result["rag_results"], [])
        self.assertEqual(
            result["error"],
            "RAG retrieval failed (category: retrieval_error).",
        )
        self.assertNotIn(private_marker, repr(result))
        self.assertNotIn(
            private_marker,
            repr(ui_facing_message),
        )

    def test_web_failure_does_not_reach_chat_state(
        self,
    ) -> None:
        private_marker = "PRIVATE_WEB_MARKER"

        def fail_web(_question):
            raise RuntimeError(
                f"{private_marker} response body and request details"
            )

        result = self._invoke_graph(
            route="web",
            internet_search=fail_web,
        )

        ui_facing_message = {
            "content": result["answer"],
            "metadata": {
                "route": result["route"],
                "error": result["error"],
            },
        }

        self.assertEqual(result["route"], "web")
        self.assertEqual(result["web_results"], [])
        self.assertEqual(
            result["error"],
            "Internet search failed (category: retrieval_error).",
        )
        self.assertNotIn(private_marker, repr(result))
        self.assertNotIn(
            private_marker,
            repr(ui_facing_message),
        )

    def test_combined_retrieval_failures_are_safe_in_ui_metadata(
        self,
    ) -> None:
        private_rag_marker = "PRIVATE_BOTH_RAG_MARKER"
        private_web_marker = "PRIVATE_BOTH_WEB_MARKER"

        def fail_rag(_question):
            raise RuntimeError(
                f"{private_rag_marker} local document details"
            )

        def fail_web(_question):
            raise RuntimeError(
                f"{private_web_marker} search response details"
            )

        result = self._invoke_graph(
            route="both",
            search_documents=fail_rag,
            internet_search=fail_web,
        )

        ui_facing_message = {
            "content": result["answer"],
            "metadata": {
                "route": result["route"],
                "error": result["error"],
            },
        }

        self.assertEqual(result["route"], "both")
        self.assertEqual(result["rag_results"], [])
        self.assertEqual(result["web_results"], [])
        self.assertEqual(
            result["error"],
            (
                "RAG retrieval failed (category: retrieval_error). | "
                "Internet search failed (category: retrieval_error)."
            ),
        )

        for private_marker in (
            private_rag_marker,
            private_web_marker,
        ):
            self.assertNotIn(private_marker, repr(result))
            self.assertNotIn(
                private_marker,
                repr(ui_facing_message),
            )


def main() -> None:
    """
    Test whether the validated profile reaches the final AI response.
    """

    from core.agent import run_agent

    profile = {
        "name": "Mubashir",
        "age": 18,
        "goal": "muscle_gain",
        "experience_level": "intermediate",
        "training_days_per_week": 5,
        "session_minutes": 75,
        "equipment": [
            "Barbell",
            "Dumbbells",
            "Bench",
        ],
        "limitations": [],
        "notes": "Prefers evidence-based training.",
    }

    question = (
        "Create a practical weekly training split for me. "
        "Explain why the split fits my profile."
    )

    print(
        "\nRunning personalized GymCoachAI test...\n"
    )

    result = run_agent(
        question=question,
        profile=profile,
    )

    result_profile = result.get(
        "profile",
        {},
    )

    print(
        "========== AGENT INFORMATION ==========\n"
    )

    print(
        f"Selected route: "
        f"{result.get('route', 'unknown')}"
    )

    print(
        f"Profile goal: "
        f"{result_profile.get('goal', 'unknown')}"
    )

    print(
        f"Training days: "
        f"{result_profile.get('training_days_per_week', 'unknown')}"
    )

    print(
        f"Session duration: "
        f"{result_profile.get('session_minutes', 'unknown')}"
    )

    print(
        f"Equipment: "
        f"{result_profile.get('equipment', [])}"
    )

    error = result.get("error")

    if error:
        print(
            f"Internal warning: {error}"
        )

    print(
        "\n========== PERSONALIZED ANSWER ==========\n"
    )

    print(
        result.get(
            "answer",
            "The agent returned no answer.",
        )
    )

    print(
        "\n=========================================\n"
    )


if __name__ == "__main__":
    main()
