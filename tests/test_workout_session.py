"""Deterministic tests for v0.8 workout-session domain models."""

from __future__ import annotations

import copy
import json
import unittest

from core.workout_session import (
    WorkoutSessionValidationError,
    build_workout_session_from_plan,
    validate_workout_session,
    workout_session_from_json,
    workout_session_summary,
    workout_session_to_json,
)
from tests.test_workout_plan import PLAN_ID, TIMESTAMP, build_valid_plan


SESSION_ID = "87654321-4321-6789-4321-678987654321"
LATER_TIMESTAMP = "2026-07-23T12:10:00+00:00"


def build_valid_session() -> dict[str, object]:
    return build_workout_session_from_plan(
        build_valid_plan(),
        1,
        session_id=SESSION_ID,
        timestamp=TIMESTAMP,
    )


def mark_set_completed(
    session: dict[str, object],
    *,
    exercise_index: int = 0,
    set_index: int = 0,
) -> None:
    set_log = session["exercises"][exercise_index]["sets"][set_index]  # type: ignore[index]
    set_log["status"] = "completed"
    set_log["weight_kg"] = 12.5
    set_log["completed_reps"] = 10
    set_log["actual_rir"] = 2
    set_log["completed_at"] = LATER_TIMESTAMP
    set_log["updated_at"] = LATER_TIMESTAMP
    session["updated_at"] = LATER_TIMESTAMP


def mark_set_skipped(
    session: dict[str, object],
    *,
    exercise_index: int = 0,
    set_index: int = 0,
) -> None:
    set_log = session["exercises"][exercise_index]["sets"][set_index]  # type: ignore[index]
    set_log["status"] = "skipped"
    set_log["weight_kg"] = None
    set_log["completed_reps"] = None
    set_log["actual_rir"] = None
    set_log["completed_at"] = LATER_TIMESTAMP
    set_log["updated_at"] = LATER_TIMESTAMP
    session["updated_at"] = LATER_TIMESTAMP


class WorkoutSessionBuildTests(unittest.TestCase):
    def test_builds_session_from_valid_plan_day(self) -> None:
        session = build_valid_session()

        self.assertEqual(session["session_id"], SESSION_ID)
        self.assertEqual(session["user_id"], "test-user")
        self.assertEqual(session["plan_id"], PLAN_ID)
        self.assertEqual(session["workout_day_number"], 1)
        self.assertEqual(session["workout_day_name"], "Full Body A")
        self.assertEqual(session["status"], "in_progress")
        self.assertEqual(session["started_at"], TIMESTAMP)
        self.assertIsNone(session["completed_at"])

    def test_original_plan_remains_unchanged(self) -> None:
        plan = build_valid_plan()
        original = copy.deepcopy(plan)

        session = build_workout_session_from_plan(
            plan,
            1,
            session_id=SESSION_ID,
            timestamp=TIMESTAMP,
        )
        session["exercises"][0]["exercise_name"] = "Changed snapshot"
        session["exercises"][0]["equipment"].append("Changed equipment")

        self.assertEqual(plan, original)

    def test_exercises_and_sets_are_snapshotted(self) -> None:
        plan = build_valid_plan()
        session = build_workout_session_from_plan(
            plan,
            1,
            session_id=SESSION_ID,
            timestamp=TIMESTAMP,
        )

        source = plan["days"][0]["exercises"][0]
        exercise = session["exercises"][0]
        self.assertEqual(exercise["exercise_name"], source["name"])
        self.assertEqual(exercise["planned_sets"], source["sets"])
        self.assertEqual(len(exercise["sets"]), source["sets"])
        self.assertEqual(
            [item["set_number"] for item in exercise["sets"]],
            [1, 2, 3],
        )
        self.assertTrue(
            all(item["status"] == "pending" for item in exercise["sets"])
        )

    def test_requested_day_must_exist(self) -> None:
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "requested workout day does not exist",
        ):
            build_workout_session_from_plan(build_valid_plan(), 99)

    def test_boolean_day_number_is_rejected(self) -> None:
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "must be an integer",
        ):
            build_workout_session_from_plan(build_valid_plan(), True)  # type: ignore[arg-type]


class WorkoutSessionValidationTests(unittest.TestCase):
    def test_uuid_validation(self) -> None:
        session = build_valid_session()
        session["session_id"] = "not-a-uuid"
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "session_id must be a valid UUID",
        ):
            validate_workout_session(session)

    def test_utc_timestamp_validation(self) -> None:
        session = build_valid_session()
        session["started_at"] = "2026-07-23T12:00:00"
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "timezone offset",
        ):
            validate_workout_session(session)

        session = build_valid_session()
        session["updated_at"] = "2026-07-23T13:00:00+01:00"
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "UTC timezone",
        ):
            validate_workout_session(session)

    def test_unknown_fields_are_rejected_at_every_level(self) -> None:
        session = build_valid_session()
        session["unexpected"] = "no"
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "unsupported field",
        ):
            validate_workout_session(session)

        session = build_valid_session()
        session["exercises"][0]["unexpected"] = "no"  # type: ignore[index]
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "unsupported field",
        ):
            validate_workout_session(session)

        session = build_valid_session()
        session["exercises"][0]["sets"][0]["unexpected"] = "no"  # type: ignore[index]
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "unsupported field",
        ):
            validate_workout_session(session)

    def test_exercise_order_must_be_consecutive(self) -> None:
        session = build_valid_session()
        session["exercises"][0]["exercise_order"] = 2  # type: ignore[index]
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "Exercise order must start at 1",
        ):
            validate_workout_session(session)

    def test_set_numbers_must_be_consecutive(self) -> None:
        session = build_valid_session()
        session["exercises"][0]["sets"][0]["set_number"] = 2  # type: ignore[index]
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "set numbers must start at 1",
        ):
            validate_workout_session(session)

    def test_planned_set_count_must_match(self) -> None:
        session = build_valid_session()
        session["exercises"][0]["planned_sets"] = 4  # type: ignore[index]
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "planned_sets must match",
        ):
            validate_workout_session(session)

    def test_set_targets_must_match_exercise_snapshot(self) -> None:
        session = build_valid_session()
        session["exercises"][0]["sets"][0]["target_rep_max"] = 15  # type: ignore[index]
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "set targets do not match",
        ):
            validate_workout_session(session)

    def test_completed_set_requirements(self) -> None:
        session = build_valid_session()
        set_log = session["exercises"][0]["sets"][0]  # type: ignore[index]
        set_log["status"] = "completed"
        set_log["completed_at"] = LATER_TIMESTAMP
        set_log["updated_at"] = LATER_TIMESTAMP
        session["updated_at"] = LATER_TIMESTAMP
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "must contain completed_reps",
        ):
            validate_workout_session(session)

        session = build_valid_session()
        set_log = session["exercises"][0]["sets"][0]  # type: ignore[index]
        set_log["status"] = "completed"
        set_log["completed_reps"] = 10
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "must contain completed_at",
        ):
            validate_workout_session(session)

    def test_skipped_set_cannot_contain_performance(self) -> None:
        session = build_valid_session()
        mark_set_skipped(session)
        set_log = session["exercises"][0]["sets"][0]  # type: ignore[index]
        set_log["completed_reps"] = 1
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "must not contain performance data",
        ):
            validate_workout_session(session)

    def test_skipped_set_requires_timestamp(self) -> None:
        session = build_valid_session()
        set_log = session["exercises"][0]["sets"][0]  # type: ignore[index]
        set_log["status"] = "skipped"
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "must contain completed_at",
        ):
            validate_workout_session(session)

    def test_pending_set_cannot_contain_completed_performance(self) -> None:
        session = build_valid_session()
        session["exercises"][0]["sets"][0]["actual_rir"] = 2  # type: ignore[index]
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "must not contain completed performance",
        ):
            validate_workout_session(session)

    def test_weight_must_be_finite_nonnegative_and_not_boolean(self) -> None:
        for bad_value in (-1, float("inf"), True):
            with self.subTest(value=bad_value):
                session = build_valid_session()
                session["exercises"][0]["sets"][0]["weight_kg"] = bad_value  # type: ignore[index]
                with self.assertRaises(WorkoutSessionValidationError):
                    validate_workout_session(session)

        session = build_valid_session()
        session["exercises"][0]["sets"][0]["weight_kg"] = 0  # type: ignore[index]
        validated = validate_workout_session(session)
        self.assertEqual(
            validated["exercises"][0]["sets"][0]["weight_kg"],
            0.0,
        )

    def test_completed_repetitions_must_be_valid_integer(self) -> None:
        for bad_value in (0, 1001, 10.5, True):
            with self.subTest(value=bad_value):
                session = build_valid_session()
                set_log = session["exercises"][0]["sets"][0]  # type: ignore[index]
                set_log["status"] = "completed"
                set_log["completed_reps"] = bad_value
                set_log["completed_at"] = LATER_TIMESTAMP
                set_log["updated_at"] = LATER_TIMESTAMP
                session["updated_at"] = LATER_TIMESTAMP
                with self.assertRaises(WorkoutSessionValidationError):
                    validate_workout_session(session)

    def test_actual_rir_must_be_between_zero_and_ten(self) -> None:
        for bad_value in (-1, 11, 2.5, True):
            with self.subTest(value=bad_value):
                session = build_valid_session()
                mark_set_completed(session)
                session["exercises"][0]["sets"][0]["actual_rir"] = bad_value  # type: ignore[index]
                with self.assertRaises(WorkoutSessionValidationError):
                    validate_workout_session(session)

    def test_in_progress_session_cannot_have_completed_at(self) -> None:
        session = build_valid_session()
        session["completed_at"] = LATER_TIMESTAMP
        session["updated_at"] = LATER_TIMESTAMP
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "in-progress.*must not contain completed_at",
        ):
            validate_workout_session(session)

    def test_completed_session_cannot_have_pending_sets(self) -> None:
        session = build_valid_session()
        session["status"] = "completed"
        session["completed_at"] = LATER_TIMESTAMP
        session["updated_at"] = LATER_TIMESTAMP
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "cannot contain pending sets",
        ):
            validate_workout_session(session)

    def test_completed_session_accepts_completed_and_skipped_sets(self) -> None:
        session = build_valid_session()
        for exercise_index, exercise in enumerate(session["exercises"]):  # type: ignore[assignment]
            for set_index, _ in enumerate(exercise["sets"]):
                if set_index == len(exercise["sets"]) - 1:
                    mark_set_skipped(
                        session,
                        exercise_index=exercise_index,
                        set_index=set_index,
                    )
                else:
                    mark_set_completed(
                        session,
                        exercise_index=exercise_index,
                        set_index=set_index,
                    )
        session["status"] = "completed"
        session["completed_at"] = LATER_TIMESTAMP
        session["updated_at"] = LATER_TIMESTAMP

        validated = validate_workout_session(session)
        self.assertEqual(validated["status"], "completed")

    def test_cancelled_session_may_keep_pending_and_completed_sets(self) -> None:
        session = build_valid_session()
        mark_set_completed(session)
        session["status"] = "cancelled"
        session["completed_at"] = LATER_TIMESTAMP
        session["updated_at"] = LATER_TIMESTAMP

        validated = validate_workout_session(session)
        self.assertEqual(validated["status"], "cancelled")
        self.assertEqual(
            validated["exercises"][0]["sets"][0]["completed_reps"],
            10,
        )
        self.assertTrue(
            any(
                item["status"] == "pending"
                for exercise in validated["exercises"]
                for item in exercise["sets"]
            )
        )

    def test_session_and_set_timestamp_order_is_validated(self) -> None:
        session = build_valid_session()
        session["updated_at"] = "2026-07-23T11:59:00+00:00"
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "updated_at must not be earlier",
        ):
            validate_workout_session(session)

        session = build_valid_session()
        session["exercises"][0]["sets"][0]["updated_at"] = LATER_TIMESTAMP  # type: ignore[index]
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "Session updated_at must not be earlier",
        ):
            validate_workout_session(session)


class WorkoutSessionSerializationTests(unittest.TestCase):
    def test_json_round_trip(self) -> None:
        session = build_valid_session()
        payload = workout_session_to_json(session)
        restored = workout_session_from_json(payload)
        self.assertEqual(restored, session)

    def test_invalid_json_does_not_echo_private_payload(self) -> None:
        private_marker = "PRIVATE-WORKOUT-NOTE"
        payload = '{"notes":"' + private_marker
        with self.assertRaises(WorkoutSessionValidationError) as context:
            workout_session_from_json(payload)
        self.assertNotIn(private_marker, str(context.exception))

    def test_json_must_decode_to_an_object(self) -> None:
        with self.assertRaisesRegex(
            WorkoutSessionValidationError,
            "must be an object",
        ):
            workout_session_from_json(json.dumps(["not", "an", "object"]))

    def test_summary_is_compact_and_excludes_internal_ids(self) -> None:
        session = build_valid_session()
        mark_set_completed(session)
        summary = workout_session_summary(session)

        self.assertIn("Foundational Strength", summary)
        self.assertIn("Day 1: Full Body A", summary)
        self.assertIn("1 completed", summary)
        self.assertIn("Goblet Squat", summary)
        self.assertNotIn(SESSION_ID, summary)
        self.assertNotIn(PLAN_ID, summary)
        self.assertNotIn("test-user", summary)
        self.assertLessEqual(len(summary), 2_000)

    def test_none_summary_is_empty(self) -> None:
        self.assertEqual(workout_session_summary(None), "")


if __name__ == "__main__":
    unittest.main()
