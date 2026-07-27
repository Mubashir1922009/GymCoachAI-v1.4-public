"""Deterministic tests for conservative progressive-overload guidance."""

from __future__ import annotations

import copy
import unittest

from core.progressive_overload import (
    build_progressive_overload_suggestion,
    build_session_progression_suggestions,
)
from tests.test_workout_session import build_valid_session


TIMESTAMP = "2026-07-23T13:00:00+00:00"


def completed_session(
    *,
    reps: int = 10,
    rir: int = 2,
    weight_kg: float | None = 12.5,
    session_id: str = "11111111-2222-3333-4444-555555555555",
    skipped_first_exercise_sets: tuple[int, ...] = (),
) -> dict[str, object]:
    session = copy.deepcopy(build_valid_session())
    session["session_id"] = session_id
    for exercise_index, exercise in enumerate(session["exercises"]):  # type: ignore[index]
        for set_index, set_log in enumerate(exercise["sets"]):
            if exercise_index == 0 and set_index in skipped_first_exercise_sets:
                set_log["status"] = "skipped"
                set_log["weight_kg"] = None
                set_log["completed_reps"] = None
                set_log["actual_rir"] = None
            else:
                set_log["status"] = "completed"
                set_log["weight_kg"] = weight_kg
                set_log["completed_reps"] = reps
                set_log["actual_rir"] = rir
            set_log["completed_at"] = TIMESTAMP
            set_log["updated_at"] = TIMESTAMP
    session["status"] = "completed"
    session["completed_at"] = TIMESTAMP
    session["updated_at"] = TIMESTAMP
    return session


def first_exercise() -> dict[str, object]:
    return copy.deepcopy(build_valid_session()["exercises"][0])  # type: ignore[index]


class ProgressiveOverloadTests(unittest.TestCase):
    def test_no_history_establishes_baseline(self) -> None:
        suggestion = build_progressive_overload_suggestion([], first_exercise())
        self.assertEqual(suggestion["action"], "establish_baseline")
        self.assertEqual(suggestion["evidence_sessions"], 0)
        self.assertEqual(suggestion["confidence"], "low")

    def test_cancelled_session_is_ignored(self) -> None:
        session = completed_session()
        session["status"] = "cancelled"
        suggestion = build_progressive_overload_suggestion(
            [session],  # type: ignore[list-item]
            first_exercise(),
        )
        self.assertEqual(suggestion["action"], "establish_baseline")

    def test_exercise_name_matching_is_normalized(self) -> None:
        session = completed_session()
        session["exercises"][0]["exercise_name"] = "  GOBLET   SQUAT "  # type: ignore[index]
        exercise = first_exercise()
        exercise["exercise_name"] = "goblet squat"
        suggestion = build_progressive_overload_suggestion(
            [session],  # type: ignore[list-item]
            exercise,
        )
        self.assertEqual(suggestion["action"], "add_reps")

    def test_skipped_set_requires_repeat_before_progression(self) -> None:
        session = completed_session(skipped_first_exercise_sets=(1,))
        suggestion = build_progressive_overload_suggestion(
            [session],  # type: ignore[list-item]
            first_exercise(),
        )
        self.assertEqual(suggestion["action"], "repeat")
        self.assertIn("skipped", suggestion["rationale"])

    def test_reps_below_range_reduce_difficulty(self) -> None:
        session = completed_session(reps=6)
        suggestion = build_progressive_overload_suggestion(
            [session],  # type: ignore[list-item]
            first_exercise(),
        )
        self.assertEqual(suggestion["action"], "reduce_difficulty")

    def test_low_rir_reduce_difficulty(self) -> None:
        session = completed_session(reps=10, rir=0)
        suggestion = build_progressive_overload_suggestion(
            [session],  # type: ignore[list-item]
            first_exercise(),
        )
        self.assertEqual(suggestion["action"], "reduce_difficulty")
        self.assertIn("closer to failure", suggestion["rationale"])

    def test_middle_of_range_adds_one_rep(self) -> None:
        session = completed_session(reps=10, rir=2)
        suggestion = build_progressive_overload_suggestion(
            [session],  # type: ignore[list-item]
            first_exercise(),
        )
        self.assertEqual(suggestion["action"], "add_reps")
        self.assertIn("11 reps", suggestion["guidance"])

    def test_top_of_range_loaded_sets_increase_load(self) -> None:
        session = completed_session(reps=12, rir=2, weight_kg=12.5)
        suggestion = build_progressive_overload_suggestion(
            [session],  # type: ignore[list-item]
            first_exercise(),
        )
        self.assertEqual(suggestion["action"], "increase_load")
        self.assertIn("2.5–5%", suggestion["guidance"])

    def test_top_of_range_bodyweight_sets_progress_variation(self) -> None:
        session = completed_session(reps=12, rir=2, weight_kg=None)
        exercise = first_exercise()
        exercise["equipment"] = ["Bodyweight"]
        suggestion = build_progressive_overload_suggestion(
            [session],  # type: ignore[list-item]
            exercise,
        )
        self.assertEqual(suggestion["action"], "progress_bodyweight")
        self.assertIn("slightly harder", suggestion["guidance"])

    def test_current_session_can_be_excluded(self) -> None:
        current = completed_session()
        suggestion = build_progressive_overload_suggestion(
            [current],  # type: ignore[list-item]
            first_exercise(),
            exclude_session_id=str(current["session_id"]),
        )
        self.assertEqual(suggestion["action"], "establish_baseline")

    def test_confidence_increases_with_history(self) -> None:
        sessions = [
            completed_session(
                session_id=f"11111111-2222-3333-4444-55555555555{index}"
            )
            for index in range(3)
        ]
        suggestion = build_progressive_overload_suggestion(
            sessions,  # type: ignore[arg-type]
            first_exercise(),
        )
        self.assertEqual(suggestion["confidence"], "high")
        self.assertEqual(suggestion["evidence_sessions"], 3)

    def test_unrelated_exercise_does_not_count(self) -> None:
        session = completed_session()
        session["exercises"][0]["exercise_name"] = "Different Exercise"  # type: ignore[index]
        suggestion = build_progressive_overload_suggestion(
            [session],  # type: ignore[list-item]
            first_exercise(),
        )
        self.assertEqual(suggestion["action"], "establish_baseline")

    def test_invalid_exercise_targets_are_rejected(self) -> None:
        exercise = first_exercise()
        exercise["rep_min"] = True
        with self.assertRaisesRegex(ValueError, "rep_min must be an integer"):
            build_progressive_overload_suggestion([], exercise)

    def test_session_suggestions_cover_each_exercise(self) -> None:
        current = build_valid_session()
        suggestions = build_session_progression_suggestions(
            [completed_session()],  # type: ignore[list-item]
            current,  # type: ignore[arg-type]
        )
        self.assertEqual(len(suggestions), len(current["exercises"]))  # type: ignore[arg-type]
        self.assertNotIn("session_id", suggestions[0])
        self.assertNotIn("user_id", suggestions[0])

    def test_safety_note_preserves_rir_and_single_variable_rule(self) -> None:
        suggestion = build_progressive_overload_suggestion(
            [completed_session()],  # type: ignore[list-item]
            first_exercise(),
        )
        self.assertIn("one variable", suggestion["safety_note"])
        self.assertIn("RIR 2", suggestion["safety_note"])


if __name__ == "__main__":
    unittest.main()
