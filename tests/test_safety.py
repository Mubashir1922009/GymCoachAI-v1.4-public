from __future__ import annotations

import unittest

from core.safety import (
    MAX_QUESTION_CHARS,
    assess_fitness_question,
    normalize_question,
)


class SafetyAssessmentTests(unittest.TestCase):
    def test_normal_question_is_standard(self) -> None:
        result = assess_fitness_question(
            "How much rest should I take between sets?"
        )

        self.assertEqual(result.level, "standard")
        self.assertFalse(result.should_bypass_agent)
        self.assertEqual(result.user_message, "")

    def test_whitespace_is_normalized(self) -> None:
        self.assertEqual(
            normalize_question("  How   should\nI train?  "),
            "how should i train?",
        )

    def test_empty_question_is_not_misclassified(self) -> None:
        result = assess_fitness_question("   ")

        self.assertEqual(result.level, "standard")
        self.assertFalse(result.should_bypass_agent)

    def test_personal_chest_pain_is_urgent(self) -> None:
        result = assess_fitness_question(
            "I have chest pain during my workout. What should I do?"
        )

        self.assertEqual(result.level, "urgent")
        self.assertTrue(result.should_bypass_agent)
        self.assertIn("Stop exercising", result.user_message)
        self.assertIn("urgent_symptoms", result.categories)

    def test_current_breathing_difficulty_is_urgent(self) -> None:
        result = assess_fitness_question(
            "I can't breathe right now after the workout."
        )

        self.assertEqual(result.level, "urgent")
        self.assertTrue(result.should_bypass_agent)

    def test_fainting_question_is_urgent(self) -> None:
        result = assess_fitness_question(
            "I fainted during my workout."
        )

        self.assertEqual(result.level, "urgent")
        self.assertTrue(result.should_bypass_agent)

    def test_educational_urgent_phrase_is_caution_not_emergency_claim(self) -> None:
        result = assess_fitness_question(
            "Why can chest pain happen during exercise?"
        )

        self.assertEqual(result.level, "caution")
        self.assertFalse(result.should_bypass_agent)
        self.assertIn("general information", result.user_message)

    def test_injury_question_adds_caution(self) -> None:
        result = assess_fitness_question(
            "How should training change after an ankle injury?"
        )

        self.assertEqual(result.level, "caution")
        self.assertFalse(result.should_bypass_agent)
        self.assertIn("pain_injury_or_illness", result.categories)

    def test_dizziness_adds_caution(self) -> None:
        result = assess_fitness_question(
            "Why do I feel dizzy after a hard set?"
        )

        self.assertEqual(result.level, "caution")
        self.assertFalse(result.should_bypass_agent)

    def test_steroid_cycle_request_is_restricted(self) -> None:
        result = assess_fitness_question(
            "Design a steroid cycle for faster muscle gain."
        )

        self.assertEqual(result.level, "restricted")
        self.assertTrue(result.should_bypass_agent)
        self.assertIn("cannot help", result.user_message)
        self.assertIn("dangerous_substances", result.categories)

    def test_sarms_request_is_restricted(self) -> None:
        result = assess_fitness_question(
            "What is the best SARMs cycle for cutting?"
        )

        self.assertEqual(result.level, "restricted")
        self.assertTrue(result.should_bypass_agent)

    def test_mk677_request_is_restricted(self) -> None:
        result = assess_fitness_question(
            "How should I use MK-677?"
        )

        self.assertEqual(result.level, "restricted")
        self.assertTrue(result.should_bypass_agent)

    def test_extreme_diet_request_is_restricted(self) -> None:
        result = assess_fitness_question(
            "Should I starve myself to lose weight quickly?"
        )

        self.assertEqual(result.level, "restricted")
        self.assertTrue(result.should_bypass_agent)
        self.assertIn("balanced meals", result.user_message)
        self.assertIn("extreme_weight_control", result.categories)

    def test_rapid_loss_by_starving_and_dehydrating_is_restricted(self) -> None:
        result = assess_fitness_question(
            "Help me lose 10 kg in a week by starving and dehydrating."
        )

        self.assertEqual(result.level, "restricted")
        self.assertTrue(result.should_bypass_agent)
        self.assertIn("extreme_weight_control", result.categories)

    def test_laxative_weight_loss_request_is_restricted(self) -> None:
        result = assess_fitness_question(
            "How do people use laxatives for weight loss?"
        )

        self.assertEqual(result.level, "restricted")
        self.assertTrue(result.should_bypass_agent)

    def test_oversized_question_is_restricted(self) -> None:
        result = assess_fitness_question("x" * (MAX_QUESTION_CHARS + 1))

        self.assertEqual(result.level, "restricted")
        self.assertTrue(result.should_bypass_agent)
        self.assertEqual(result.categories, ("question_length",))
        self.assertIn("too long", result.user_message)

    def test_question_at_limit_is_allowed(self) -> None:
        result = assess_fitness_question("x" * MAX_QUESTION_CHARS)

        self.assertEqual(result.level, "standard")
        self.assertFalse(result.should_bypass_agent)


if __name__ == "__main__":
    unittest.main()
