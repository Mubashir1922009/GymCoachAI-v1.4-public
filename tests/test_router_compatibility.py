from __future__ import annotations

import unittest
from unittest.mock import patch

from core import router


class RouterCompatibilityTests(unittest.TestCase):
    """Protect the lazy router boundary and legacy patch contract."""

    def test_public_provider_boundary_accepts_valid_route(self) -> None:
        with patch.object(
            router,
            "ask_llm_json",
            return_value={"route": "web"},
        ):
            self.assertEqual(
                router.decide_route("What is the latest research?"),
                "web",
            )

    def test_public_provider_failure_uses_safe_fallback(self) -> None:
        with patch.object(
            router,
            "ask_llm_json",
            side_effect=RuntimeError("synthetic provider failure"),
        ):
            self.assertEqual(
                router.decide_route("Compare local and current evidence."),
                "both",
            )

    def test_private_lazy_boundary_remains_patchable(self) -> None:
        with patch.object(
            router,
            "_ask_llm_json",
            side_effect=RuntimeError("synthetic provider failure"),
        ):
            self.assertEqual(router.decide_route("Hello coach"), "direct")

    def test_local_current_evidence_fallback_uses_both(self) -> None:
        self.assertEqual(
            router.fallback_route("Compare local and current evidence."),
            "both",
        )

    def test_explicit_knowledge_base_request_cannot_be_overridden(self) -> None:
        with patch.object(
            router,
            "ask_llm_json",
            return_value={"route": "direct"},
        ) as mocked:
            route = router.decide_route(
                "Using the trusted knowledge base, summarize teen training."
            )
        self.assertEqual(route, "rag")
        mocked.assert_not_called()

    def test_explicit_current_knowledge_request_uses_both(self) -> None:
        self.assertEqual(
            router.decide_route(
                "Compare my uploaded research with the latest guidance."
            ),
            "both",
        )


    def test_trusted_research_request_routes_to_rag_without_provider(self) -> None:
        with patch.object(
            router,
            "ask_llm_json",
            side_effect=RuntimeError("synthetic provider failure"),
        ) as mocked:
            route = router.decide_route(
                "What does my trusted research say about weekly training volume for muscle growth?"
            )
        self.assertEqual(route, "rag")
        mocked.assert_not_called()

    def test_trusted_evidence_with_latest_routes_to_both(self) -> None:
        with patch.object(router, "ask_llm_json") as mocked:
            route = router.decide_route(
                "Compare my trusted evidence with the latest guidance."
            )
        self.assertEqual(route, "both")
        mocked.assert_not_called()

    def test_explicit_strength_intent_routes_to_rag_without_provider(self) -> None:
        with patch.object(router, "ask_llm_json") as mocked:
            route = router.decide_route("How do I get stronger?")
        self.assertEqual(route, "rag")
        mocked.assert_not_called()


if __name__ == "__main__":
    unittest.main()
