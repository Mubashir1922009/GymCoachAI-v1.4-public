from __future__ import annotations

import unittest

from core.onboarding import build_onboarding_progress


class OnboardingProgressTests(unittest.TestCase):
    def test_new_user_starts_with_profile_step(self) -> None:
        progress = build_onboarding_progress(
            profile_is_saved=False,
            active_plan_is_saved=False,
            readiness_check_in_count=0,
            completed_workout_count=0,
        )

        self.assertEqual(progress["completed_steps"], 0)
        self.assertEqual(progress["completion_percent"], 0)
        self.assertFalse(progress["is_complete"])
        self.assertEqual(progress["next_step"]["step_id"], "profile")

    def test_saved_profile_advances_to_workout_plan(self) -> None:
        progress = build_onboarding_progress(
            profile_is_saved=True,
            active_plan_is_saved=False,
            readiness_check_in_count=0,
            completed_workout_count=0,
        )

        self.assertEqual(progress["completed_steps"], 1)
        self.assertEqual(progress["completion_percent"], 25)
        self.assertEqual(progress["next_step"]["step_id"], "workout_plan")
        self.assertTrue(progress["next_step"]["open_workout_builder"])

    def test_active_plan_advances_to_readiness(self) -> None:
        progress = build_onboarding_progress(
            profile_is_saved=True,
            active_plan_is_saved=True,
            readiness_check_in_count=0,
            completed_workout_count=0,
        )

        self.assertEqual(progress["completed_steps"], 2)
        self.assertEqual(progress["completion_percent"], 50)
        self.assertEqual(progress["next_step"]["step_id"], "readiness")

    def test_readiness_advances_to_first_workout(self) -> None:
        progress = build_onboarding_progress(
            profile_is_saved=True,
            active_plan_is_saved=True,
            readiness_check_in_count=2,
            completed_workout_count=0,
        )

        self.assertEqual(progress["completed_steps"], 3)
        self.assertEqual(progress["completion_percent"], 75)
        self.assertEqual(progress["next_step"]["step_id"], "first_workout")

    def test_all_steps_complete(self) -> None:
        progress = build_onboarding_progress(
            profile_is_saved=True,
            active_plan_is_saved=True,
            readiness_check_in_count=1,
            completed_workout_count=4,
        )

        self.assertEqual(progress["completed_steps"], 4)
        self.assertEqual(progress["completion_percent"], 100)
        self.assertTrue(progress["is_complete"])
        self.assertIsNone(progress["next_step"])

    def test_plan_does_not_count_without_profile(self) -> None:
        progress = build_onboarding_progress(
            profile_is_saved=False,
            active_plan_is_saved=True,
            readiness_check_in_count=1,
            completed_workout_count=1,
        )

        completed = {
            step["step_id"]: step["completed"]
            for step in progress["steps"]
        }
        self.assertFalse(completed["profile"])
        self.assertFalse(completed["workout_plan"])
        self.assertFalse(completed["readiness"])
        self.assertFalse(completed["first_workout"])

    def test_completed_workout_requires_active_plan(self) -> None:
        progress = build_onboarding_progress(
            profile_is_saved=True,
            active_plan_is_saved=False,
            readiness_check_in_count=1,
            completed_workout_count=2,
        )

        completed = {
            step["step_id"]: step["completed"]
            for step in progress["steps"]
        }
        self.assertTrue(completed["readiness"])
        self.assertFalse(completed["first_workout"])
        self.assertEqual(progress["next_step"]["step_id"], "workout_plan")

    def test_step_order_is_stable(self) -> None:
        progress = build_onboarding_progress(
            profile_is_saved=False,
            active_plan_is_saved=False,
            readiness_check_in_count=0,
            completed_workout_count=0,
        )

        self.assertEqual(
            [step["step_id"] for step in progress["steps"]],
            ["profile", "workout_plan", "readiness", "first_workout"],
        )

    def test_negative_readiness_count_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_onboarding_progress(
                profile_is_saved=True,
                active_plan_is_saved=True,
                readiness_check_in_count=-1,
                completed_workout_count=0,
            )

    def test_negative_workout_count_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_onboarding_progress(
                profile_is_saved=True,
                active_plan_is_saved=True,
                readiness_check_in_count=0,
                completed_workout_count=-1,
            )

    def test_boolean_count_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_onboarding_progress(
                profile_is_saved=True,
                active_plan_is_saved=True,
                readiness_check_in_count=True,
                completed_workout_count=0,
            )


if __name__ == "__main__":
    unittest.main()
