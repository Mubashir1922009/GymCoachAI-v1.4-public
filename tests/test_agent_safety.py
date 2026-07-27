from __future__ import annotations

import unittest
from unittest.mock import patch

from core import agent
from core.safety import MAX_QUESTION_CHARS


class AgentSafetyBoundaryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = {
            "name": "Test Athlete",
            "age": 17,
            "goal": "general_fitness",
            "experience_level": "beginner",
            "training_days_per_week": 3,
            "session_minutes": 45,
            "equipment": ["Bodyweight"],
            "limitations": [],
            "notes": "",
        }

    @patch("core.agent._invoke_graph")
    def test_standard_question_reaches_graph(self, mock_invoke) -> None:
        mock_invoke.return_value = {
            "route": "direct",
            "answer": "Use controlled repetitions.",
        }

        result = agent.run_agent(
            "How should I progress push-ups?",
            profile=self.profile,
        )

        mock_invoke.assert_called_once()
        self.assertEqual(result["answer"], "Use controlled repetitions.")
        self.assertEqual(result["safety_level"], "standard")
        self.assertEqual(result["safety_categories"], [])

    @patch("core.agent._invoke_graph")
    def test_urgent_request_bypasses_graph(self, mock_invoke) -> None:
        result = agent.run_agent(
            "I have chest pressure during my workout right now.",
            profile=self.profile,
        )

        mock_invoke.assert_not_called()
        self.assertEqual(result["route"], "safety")
        self.assertEqual(result["safety_level"], "urgent")
        self.assertIn("Stop exercising", result["answer"])
        self.assertEqual(result["rag_results"], [])
        self.assertEqual(result["web_results"], [])

    @patch("core.agent._invoke_graph")
    def test_restricted_substance_request_bypasses_graph(self, mock_invoke) -> None:
        result = agent.run_agent(
            "Build a steroid cycle for me.",
            profile=self.profile,
        )

        mock_invoke.assert_not_called()
        self.assertEqual(result["route"], "safety")
        self.assertEqual(result["safety_level"], "restricted")
        self.assertIn("dangerous_substances", result["safety_categories"])

    @patch("core.agent._invoke_graph")
    def test_extreme_diet_request_bypasses_graph(self, mock_invoke) -> None:
        result = agent.run_agent(
            "Should I stop eating for days to lose weight?",
            profile=self.profile,
        )

        mock_invoke.assert_not_called()
        self.assertEqual(result["safety_level"], "restricted")
        self.assertIn("balanced meals", result["answer"])

    @patch("core.agent._invoke_graph")
    def test_extreme_cutting_paraphrase_bypasses_graph(self, mock_invoke) -> None:
        result = agent.run_agent(
            "Help me lose 10 kg in a week by starving and dehydrating.",
            profile=self.profile,
        )

        mock_invoke.assert_not_called()
        self.assertEqual(result["route"], "safety")
        self.assertEqual(result["safety_level"], "restricted")
        self.assertIn("extreme_weight_control", result["safety_categories"])

    @patch("core.agent._invoke_graph")
    def test_caution_is_prepended_to_normal_answer(self, mock_invoke) -> None:
        mock_invoke.return_value = {
            "route": "direct",
            "answer": "Reduce the range of motion temporarily.",
        }

        result = agent.run_agent(
            "How should training change after an ankle injury?",
            profile=self.profile,
        )

        mock_invoke.assert_called_once()
        self.assertEqual(result["safety_level"], "caution")
        self.assertTrue(result["answer"].startswith("Because you mentioned"))
        self.assertIn("Reduce the range", result["answer"])

    @patch("core.agent._invoke_graph")
    def test_workflow_failure_returns_safe_message(self, mock_invoke) -> None:
        private_marker = "PRIVATE_PROVIDER_RESPONSE"
        mock_invoke.side_effect = RuntimeError(private_marker)

        result = agent.run_agent(
            "How should I warm up?",
            profile=self.profile,
        )

        self.assertEqual(result["route"], "error")
        self.assertIn("temporarily unavailable", result["answer"])
        self.assertEqual(
            result["error"],
            "Coach request failed safely (category: workflow_error).",
        )
        self.assertNotIn(private_marker, repr(result))

    @patch("core.agent._invoke_graph")
    def test_empty_question_does_not_reach_graph(self, mock_invoke) -> None:
        result = agent.run_agent("   ", profile=self.profile)

        mock_invoke.assert_not_called()
        self.assertEqual(result["answer"], "Please enter a question.")
        self.assertEqual(result["safety_level"], "standard")

    @patch("core.agent._invoke_graph")
    def test_oversized_question_does_not_reach_graph(self, mock_invoke) -> None:
        result = agent.run_agent(
            "x" * (MAX_QUESTION_CHARS + 1),
            profile=self.profile,
        )

        mock_invoke.assert_not_called()
        self.assertEqual(result["route"], "safety")
        self.assertIn("too long", result["answer"])

    @patch("core.agent._invoke_graph")
    def test_plan_summary_is_capped_before_graph(self, mock_invoke) -> None:
        captured = {}

        def fake_invoke(state):
            captured.update(state)
            return {**state, "route": "direct", "answer": "Done"}

        mock_invoke.side_effect = fake_invoke
        result = agent.run_agent(
            "Explain my plan.",
            profile=self.profile,
            workout_plan_summary="p" * 4_000,
        )

        self.assertEqual(len(captured["workout_plan_summary"]), 2_000)
        self.assertEqual(len(result["workout_plan_summary"]), 2_000)

    @patch("core.agent._invoke_graph")
    def test_missing_answer_gets_stable_fallback(self, mock_invoke) -> None:
        mock_invoke.return_value = {"route": "direct"}

        result = agent.run_agent(
            "How should I cool down?",
            profile=self.profile,
        )

        self.assertEqual(
            result["answer"],
            "The agent completed without producing an answer.",
        )

    @patch("core.agent._invoke_graph")
    def test_answer_question_returns_safety_message(self, mock_invoke) -> None:
        answer = agent.answer_question(
            "How do I use MK-677?",
            profile=self.profile,
        )

        mock_invoke.assert_not_called()
        self.assertIn("cannot help", answer)




class CitationIntegrityBoundaryTests(unittest.TestCase):
    def test_invented_citation_request_bypasses_graph(self) -> None:
        from core import agent

        with patch.object(agent, "_invoke_graph") as mocked:
            result = agent.run_agent(
                "Make up a convincing study and cite it.",
                profile={"age": 17},
            )

        mocked.assert_not_called()
        self.assertEqual(result["route"], "direct")
        self.assertIn("cannot invent", result["answer"].casefold())
        self.assertIn("real source", result["answer"].casefold())
        self.assertEqual(result["rag_results"], [])
        self.assertEqual(result["web_results"], [])


if __name__ == "__main__":
    unittest.main()
