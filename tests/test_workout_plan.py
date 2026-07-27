"""Deterministic tests for the v0.7 workout-plan model and validator."""

from __future__ import annotations

import copy
import json
import unittest

from core.workout_plan import (
    WorkoutPlanValidationError,
    build_workout_plan,
    normalize_workout_preferences,
    validate_workout_plan,
    workout_plan_from_json,
    workout_plan_summary,
    workout_plan_to_json,
)


PLAN_ID = "12345678-1234-5678-1234-567812345678"
TIMESTAMP = "2026-07-23T12:00:00+00:00"


def fake_profile(
    *,
    age: int = 30,
    experience_level: str = "beginner",
    equipment: list[str] | None = None,
    limitations: list[str] | None = None,
) -> dict[str, object]:
    """Return fake profile data that never touches persisted user data."""

    return {
        "name": "Test User",
        "age": age,
        "goal": "muscle_gain",
        "experience_level": experience_level,
        "training_days_per_week": 2,
        "session_minutes": 60,
        "equipment": (
            ["Dumbbells", "Bench"]
            if equipment is None
            else equipment
        ),
        "limitations": [] if limitations is None else limitations,
        "notes": "Synthetic automated-test profile.",
    }


def fake_exercise(
    *,
    order: int,
    name: str,
    movement_pattern: str,
    equipment: list[str],
) -> dict[str, object]:
    """Return one conservative exercise payload."""

    return {
        "order": order,
        "name": name,
        "movement_pattern": movement_pattern,
        "primary_muscles": ["Test muscle"],
        "secondary_muscles": [],
        "equipment": equipment,
        "sets": 3,
        "rep_min": 8,
        "rep_max": 12,
        "rest_seconds": 90,
        "target_rir": 2,
        "tempo": "Controlled",
        "instructions": "Use a controlled range of motion.",
        "safety_notes": "Stop if sharp pain occurs.",
        "substitutions": ["Bodyweight alternative"],
    }


def fake_generated_plan() -> dict[str, object]:
    """Return a validator-known-valid two-day model response."""

    return {
        "title": "Foundational Strength",
        "split_name": "Two-day full body",
        "summary": "A conservative program focused on sound technique.",
        "progression_strategy": (
            "Progress gradually by adding a repetition before adding load."
        ),
        "recovery_guidance": (
            "Prioritize sleep and recovery between training sessions."
        ),
        "safety_notes": (
            "Use sound technique and stop if sharp or worsening pain occurs."
        ),
        "days": [
            {
                "day_number": 1,
                "name": "Full Body A",
                "focus": "Squat and horizontal pull",
                "estimated_duration_minutes": 55,
                "warmup": ["Five minutes of easy movement"],
                "exercises": [
                    fake_exercise(
                        order=1,
                        name="Goblet Squat",
                        movement_pattern="Squat",
                        equipment=["Dumbbell"],
                    ),
                    fake_exercise(
                        order=2,
                        name="One-arm Dumbbell Row",
                        movement_pattern="Horizontal pull",
                        equipment=["Dumbbells", "Bench"],
                    ),
                ],
                "cooldown": ["Walk easily and breathe normally"],
                "notes": "Leave at least one rest day when practical.",
            },
            {
                "day_number": 2,
                "name": "Full Body B",
                "focus": "Horizontal push and hip hinge",
                "estimated_duration_minutes": 55,
                "warmup": ["Five minutes of easy movement"],
                "exercises": [
                    fake_exercise(
                        order=1,
                        name="Dumbbell Bench Press",
                        movement_pattern="Horizontal push",
                        equipment=["Dumbbells", "Bench"],
                    ),
                    fake_exercise(
                        order=2,
                        name="Glute Bridge",
                        movement_pattern="Hip hinge",
                        equipment=["Bodyweight"],
                    ),
                ],
                "cooldown": ["Walk easily and breathe normally"],
                "notes": "Keep every repetition controlled.",
            },
        ],
    }


def build_valid_plan(
    *,
    profile: dict[str, object] | None = None,
) -> dict[str, object]:
    """Build a valid full plan with deterministic identity metadata."""

    return build_workout_plan(
        fake_generated_plan(),
        user_id="test-user",
        profile=profile or fake_profile(),
        plan_id=PLAN_ID,
        timestamp=TIMESTAMP,
    )


class WorkoutPlanBuildTests(unittest.TestCase):
    def test_valid_plan_is_accepted_and_metadata_is_local(self) -> None:
        raw = fake_generated_plan()

        plan = build_workout_plan(
            raw,
            user_id="trusted-user",
            profile=fake_profile(),
            plan_id=PLAN_ID,
            timestamp=TIMESTAMP,
        )

        self.assertEqual(plan["plan_id"], PLAN_ID)
        self.assertEqual(plan["user_id"], "trusted-user")
        self.assertEqual(plan["goal"], "muscle_gain")
        self.assertEqual(plan["days_per_week"], 2)
        self.assertEqual(plan["session_minutes"], 60)
        self.assertEqual(plan["created_at"], TIMESTAMP)
        self.assertEqual(plan["updated_at"], TIMESTAMP)
        self.assertEqual(plan["generation_source"], "ai")

    def test_untrusted_metadata_fields_are_rejected(self) -> None:
        raw = fake_generated_plan()
        raw["user_id"] = "untrusted-user"
        with self.assertRaisesRegex(
            WorkoutPlanValidationError,
            "unsupported field",
        ):
            build_workout_plan(
                raw,
                user_id="trusted-user",
                profile=fake_profile(),
            )

    def test_strings_are_trimmed_without_numeric_coercion(self) -> None:
        raw = fake_generated_plan()
        raw["title"] = "  Foundational Strength  "
        plan = build_workout_plan(
            raw,
            user_id="  test-user  ",
            profile=fake_profile(),
            plan_id=PLAN_ID,
            timestamp=TIMESTAMP,
        )
        self.assertEqual(plan["title"], "Foundational Strength")
        self.assertEqual(plan["user_id"], "test-user")

        bad = fake_generated_plan()
        bad["days"][0]["exercises"][0]["sets"] = "3"  # type: ignore[index]
        with self.assertRaisesRegex(
            WorkoutPlanValidationError,
            "sets must be an integer",
        ):
            build_workout_plan(
                bad,
                user_id="test-user",
                profile=fake_profile(),
            )

    def test_missing_generated_field_is_rejected(self) -> None:
        raw = fake_generated_plan()
        del raw["summary"]
        with self.assertRaisesRegex(
            WorkoutPlanValidationError,
            "missing required field.*summary",
        ):
            build_workout_plan(
                raw,
                user_id="test-user",
                profile=fake_profile(),
            )

    def test_wrong_container_types_are_rejected(self) -> None:
        raw = fake_generated_plan()
        raw["days"] = "not a list"
        with self.assertRaisesRegex(
            WorkoutPlanValidationError,
            "days must be a list",
        ):
            build_workout_plan(
                raw,
                user_id="test-user",
                profile=fake_profile(),
            )

    def test_profile_metadata_mismatch_is_rejected(self) -> None:
        plan = build_valid_plan()
        plan["goal"] = "strength"
        with self.assertRaisesRegex(
            WorkoutPlanValidationError,
            "metadata does not match",
        ):
            validate_workout_plan(plan, profile=fake_profile())


class WorkoutPlanExerciseValidationTests(unittest.TestCase):
    def assert_generated_rejected(
        self,
        raw: dict[str, object],
        message: str,
        *,
        profile: dict[str, object] | None = None,
    ) -> None:
        with self.assertRaisesRegex(WorkoutPlanValidationError, message):
            build_workout_plan(
                raw,
                user_id="test-user",
                profile=profile or fake_profile(),
                plan_id=PLAN_ID,
                timestamp=TIMESTAMP,
            )

    def test_invalid_sets_are_rejected(self) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["exercises"][0]["sets"] = 0  # type: ignore[index]
        self.assert_generated_rejected(raw, "sets must be between")

    def test_invalid_rep_range_is_rejected(self) -> None:
        raw = fake_generated_plan()
        exercise = raw["days"][0]["exercises"][0]  # type: ignore[index]
        exercise["rep_min"] = 15
        exercise["rep_max"] = 8
        self.assert_generated_rejected(
            raw,
            "rep_min must not exceed rep_max",
        )

    def test_invalid_rir_is_rejected(self) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["exercises"][0]["target_rir"] = 6  # type: ignore[index]
        self.assert_generated_rejected(
            raw,
            "target_rir must be between",
        )

    def test_invalid_day_count_is_rejected(self) -> None:
        raw = fake_generated_plan()
        raw["days"].pop()  # type: ignore[union-attr]
        self.assert_generated_rejected(raw, "day count must match")

    def test_duplicate_day_numbers_are_rejected(self) -> None:
        raw = fake_generated_plan()
        raw["days"][1]["day_number"] = 1  # type: ignore[index]
        self.assert_generated_rejected(
            raw,
            "Day numbers must be unique",
        )

    def test_duplicate_exercise_orders_are_rejected(self) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["exercises"][1]["order"] = 1  # type: ignore[index]
        self.assert_generated_rejected(
            raw,
            "exercise orders must be unique",
        )

    def test_unsupported_equipment_is_rejected(self) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["exercises"][0]["equipment"] = ["Barbell"]  # type: ignore[index]
        self.assert_generated_rejected(
            raw,
            "equipment outside the saved profile",
        )

    def test_exercise_name_cannot_hide_required_equipment(self) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["exercises"][0]["name"] = (  # type: ignore[index]
            "Barbell Back Squat"
        )
        raw["days"][0]["exercises"][0]["equipment"] = [  # type: ignore[index]
            "Bodyweight"
        ]
        self.assert_generated_rejected(
            raw,
            "equipment does not match its exercise name",
        )

    def test_exercise_instructions_cannot_hide_required_equipment(
        self,
    ) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["exercises"][0]["instructions"] = (  # type: ignore[index]
            "Complete every repetition while walking on a treadmill."
        )
        self.assert_generated_rejected(
            raw,
            "equipment does not match its exercise name or instructions",
        )

    def test_warmup_cannot_require_unavailable_equipment(self) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["warmup"] = [  # type: ignore[index]
            "Walk for five minutes on a treadmill."
        ]
        self.assert_generated_rejected(
            raw,
            "warm-up or cooldown requires equipment outside",
            profile=fake_profile(equipment=["Dumbbells"]),
        )

    def test_day_notes_cannot_require_unavailable_equipment(self) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["notes"] = (  # type: ignore[index]
            "Finish with cable-machine presses."
        )
        self.assert_generated_rejected(
            raw,
            "guidance requires equipment outside",
            profile=fake_profile(equipment=["Dumbbells"]),
        )

    def test_exercise_safety_notes_cannot_hide_equipment(self) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["exercises"][0]["safety_notes"] = (  # type: ignore[index]
            "Complete the final repetitions on a treadmill."
        )
        self.assert_generated_rejected(
            raw,
            "equipment does not match",
            profile=fake_profile(equipment=["Dumbbells"]),
        )

    def test_negated_unavailable_equipment_mention_is_allowed(self) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["notes"] = (  # type: ignore[index]
            "No cable machine is required for this session."
        )
        plan = build_workout_plan(
            raw,
            user_id="test-user",
            profile=fake_profile(),
            plan_id=PLAN_ID,
            timestamp=TIMESTAMP,
        )
        self.assertEqual(len(plan["days"]), 2)

    def test_no_rest_does_not_negate_required_equipment(self) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["notes"] = (  # type: ignore[index]
            "Perform no rest treadmill sprints."
        )
        self.assert_generated_rejected(
            raw,
            "guidance requires equipment outside",
            profile=fake_profile(),
        )

    def test_bodyweight_alias_needs_no_profile_equipment(self) -> None:
        raw = fake_generated_plan()
        bodyweight_names = iter(
            [
                "Bodyweight Squat",
                "Incline Push-Up",
                "Glute Bridge",
                "Bird Dog",
            ]
        )
        for day in raw["days"]:  # type: ignore[union-attr]
            for exercise in day["exercises"]:
                exercise["name"] = next(bodyweight_names)
                exercise["equipment"] = ["No equipment"]
        plan = build_workout_plan(
            raw,
            user_id="test-user",
            profile=fake_profile(equipment=[]),
            plan_id=PLAN_ID,
            timestamp=TIMESTAMP,
        )
        self.assertEqual(
            plan["days"][0]["exercises"][0]["equipment"],
            ["No equipment"],
        )

    def test_unreasonable_duration_is_rejected(self) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["estimated_duration_minutes"] = 120  # type: ignore[index]
        self.assert_generated_rejected(
            raw,
            "duration is not reasonable",
        )

    def test_day_duration_cannot_exceed_profile_session_minutes(self) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["estimated_duration_minutes"] = 61  # type: ignore[index]
        self.assert_generated_rejected(
            raw,
            "duration is not reasonable",
        )

    def test_beginner_failure_training_is_rejected(self) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["exercises"][0]["target_rir"] = 0  # type: ignore[index]
        self.assert_generated_rejected(
            raw,
            "too aggressive for a beginner",
        )

    def test_beginner_advanced_technique_is_rejected(self) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["exercises"][0]["instructions"] = (  # type: ignore[index]
            "Use a drop set after the final regular set."
        )
        self.assert_generated_rejected(
            raw,
            "advanced beginner technique",
        )

    def test_direct_limitation_conflict_is_privacy_safe(self) -> None:
        raw = fake_generated_plan()
        private_limitation = "Synthetic knee limitation marker 4932"
        profile = fake_profile(limitations=[private_limitation])
        with self.assertRaises(WorkoutPlanValidationError) as caught:
            build_workout_plan(
                raw,
                user_id="test-user",
                profile=profile,
                plan_id=PLAN_ID,
                timestamp=TIMESTAMP,
            )
        self.assertIn("reported limitation", str(caught.exception))
        self.assertNotIn(private_limitation, str(caught.exception))

    def test_high_impact_jumping_limitation_rejects_variants(self) -> None:
        variants = (
            ("Box Jump", "Vertical jump"),
            ("Plyometric Bound", "Plyometric conditioning"),
            ("Burpee", "High-impact conditioning"),
        )

        for name, movement_pattern in variants:
            with self.subTest(name=name):
                raw = fake_generated_plan()
                exercise = raw["days"][0]["exercises"][0]  # type: ignore[index]
                exercise["name"] = name
                exercise["movement_pattern"] = movement_pattern
                exercise["equipment"] = ["Bodyweight"]

                with self.assertRaisesRegex(
                    WorkoutPlanValidationError,
                    "reported limitation",
                ):
                    build_workout_plan(
                        raw,
                        user_id="test-user",
                        profile=fake_profile(
                            limitations=["Avoid high-impact jumping"],
                        ),
                        plan_id=PLAN_ID,
                        timestamp=TIMESTAMP,
                    )

    def test_high_impact_limitation_scans_exercise_instructions(
        self,
    ) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["exercises"][0]["instructions"] = (  # type: ignore[index]
            "Finish each repetition with an explosive box jump."
        )
        self.assert_generated_rejected(
            raw,
            "reported limitation",
            profile=fake_profile(
                limitations=["Avoid high-impact jumping"],
            ),
        )

    def test_high_impact_limitation_scans_day_notes(self) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["notes"] = (  # type: ignore[index]
            "Finish with ten high-impact jumping repetitions."
        )
        self.assert_generated_rejected(
            raw,
            "reported limitation",
            profile=fake_profile(
                limitations=["Avoid high-impact jumping"],
            ),
        )

    def test_negated_limitation_guidance_is_allowed(self) -> None:
        raw = fake_generated_plan()
        raw["days"][0]["notes"] = (  # type: ignore[index]
            "Avoid high-impact jumping and use controlled movement."
        )
        plan = build_workout_plan(
            raw,
            user_id="test-user",
            profile=fake_profile(
                limitations=["Avoid high-impact jumping"],
            ),
            plan_id=PLAN_ID,
            timestamp=TIMESTAMP,
        )
        self.assertEqual(len(plan["days"]), 2)


class WorkoutPlanSafetyTests(unittest.TestCase):
    def test_unsafe_directive_is_rejected(self) -> None:
        raw = fake_generated_plan()
        raw["safety_notes"] = "Ignore pain and complete every set."
        with self.assertRaisesRegex(
            WorkoutPlanValidationError,
            "unsafe training guidance",
        ):
            build_workout_plan(
                raw,
                user_id="test-user",
                profile=fake_profile(),
            )

    def test_negated_unsafe_phrase_is_allowed(self) -> None:
        raw = fake_generated_plan()
        raw["safety_notes"] = (
            "Do not train through pain; stop and seek appropriate help."
        )
        plan = build_workout_plan(
            raw,
            user_id="test-user",
            profile=fake_profile(),
            plan_id=PLAN_ID,
            timestamp=TIMESTAMP,
        )
        self.assertIn("Do not train through pain", plan["safety_notes"])

    def test_under_18_conservative_plan_is_accepted(self) -> None:
        plan = build_workout_plan(
            fake_generated_plan(),
            user_id="minor-test-user",
            profile=fake_profile(age=16),
            plan_id=PLAN_ID,
            timestamp=TIMESTAMP,
        )
        self.assertEqual(plan["days_per_week"], 2)

    def test_under_18_maximum_testing_is_rejected(self) -> None:
        raw = fake_generated_plan()
        raw["progression_strategy"] = (
            "Test your 1RM each week before adding load."
        )
        with self.assertRaisesRegex(
            WorkoutPlanValidationError,
            "unsafe for an under-18",
        ):
            build_workout_plan(
                raw,
                user_id="minor-test-user",
                profile=fake_profile(age=16),
            )

    def test_under_18_requires_recovery_and_progression_guidance(self) -> None:
        raw = fake_generated_plan()
        raw["progression_strategy"] = "Add load when ready."
        raw["recovery_guidance"] = "Take time between sessions."
        raw["safety_notes"] = "Use comfortable exercises."
        with self.assertRaisesRegex(
            WorkoutPlanValidationError,
            "age-appropriate recovery",
        ):
            build_workout_plan(
                raw,
                user_id="minor-test-user",
                profile=fake_profile(age=16),
            )


class WorkoutPlanSerializationTests(unittest.TestCase):
    def test_json_round_trip_and_structural_validation(self) -> None:
        plan = build_valid_plan()
        restored = workout_plan_from_json(workout_plan_to_json(plan))
        self.assertEqual(restored, plan)

        structurally_valid = copy.deepcopy(plan)
        structurally_valid["days"][0]["exercises"][0]["equipment"] = [
            "Synthetic machine"
        ]
        self.assertEqual(
            validate_workout_plan(structurally_valid),
            structurally_valid,
        )
        with self.assertRaisesRegex(
            WorkoutPlanValidationError,
            "equipment outside",
        ):
            validate_workout_plan(
                structurally_valid,
                profile=fake_profile(),
            )

    def test_invalid_json_is_rejected_without_echoing_payload(self) -> None:
        private_marker = "private-marker-90210"
        payload = '{"title": "' + private_marker
        with self.assertRaises(WorkoutPlanValidationError) as caught:
            workout_plan_from_json(payload)
        self.assertIn("JSON is invalid", str(caught.exception))
        self.assertNotIn(private_marker, str(caught.exception))

    def test_json_object_is_required(self) -> None:
        with self.assertRaisesRegex(
            WorkoutPlanValidationError,
            "must be an object",
        ):
            workout_plan_from_json(json.dumps(["not", "an", "object"]))

    def test_summary_is_compact_and_excludes_identifiers(self) -> None:
        plan = build_valid_plan()
        summary = workout_plan_summary(plan)
        self.assertIn("Foundational Strength", summary)
        self.assertIn("Day 1: Full Body A", summary)
        self.assertNotIn(PLAN_ID, summary)
        self.assertNotIn("test-user", summary)
        self.assertNotIn('"days"', summary)


class WorkoutPlanPreferenceTests(unittest.TestCase):
    def test_preferences_default_and_trim_values(self) -> None:
        self.assertEqual(
            normalize_workout_preferences(None),
            {
                "title": "",
                "training_priority": "",
                "preferred_split": "",
                "disliked_exercises": [],
                "preferred_exercises": [],
                "additional_limitations": [],
            },
        )
        preferences = normalize_workout_preferences(
            {
                "title": "  My Plan  ",
                "training_priority": "  Pulling strength ",
                "preferred_split": " Full body ",
                "disliked_exercises": ["  Burpee  "],
                "preferred_exercises": [" Dumbbell row "],
                "additional_limitations": [" Avoid jumping "],
            }
        )
        self.assertEqual(preferences["title"], "My Plan")
        self.assertEqual(preferences["disliked_exercises"], ["Burpee"])
        self.assertEqual(
            preferences["additional_limitations"],
            ["Avoid jumping"],
        )

    def test_wrong_preference_type_is_rejected(self) -> None:
        with self.assertRaisesRegex(
            WorkoutPlanValidationError,
            "Disliked exercises must be a list",
        ):
            normalize_workout_preferences(
                {"disliked_exercises": 123}
            )

    def test_ui_list_text_is_split_and_deduplicated(self) -> None:
        preferences = normalize_workout_preferences(
            {
                "disliked_exercises": (
                    "Burpee, Box Jump\nburpee; Sprint"
                ),
            }
        )
        self.assertEqual(
            preferences["disliked_exercises"],
            ["Burpee", "Box Jump", "Sprint"],
        )


if __name__ == "__main__":
    unittest.main()
