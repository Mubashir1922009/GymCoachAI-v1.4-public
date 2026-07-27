from __future__ import annotations

import copy
import json
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5

from core.workout_plan import WorkoutPlan
from storage.database import (
    DATABASE_SCHEMA_VERSION,
    database_connection,
    initialize_database,
    load_profile,
    save_profile,
)
from storage.workout_plans import (
    deactivate_existing_plans,
    delete_workout_plan,
    list_workout_plans,
    load_active_workout_plan,
    save_workout_plan,
    workout_plan_exists,
)


def _contains_private_marker(
    value: object,
    marker: str,
    seen: set[int] | None = None,
) -> bool:
    """Return whether a supported traceback-local value contains a marker."""

    if seen is None:
        seen = set()

    value_id = id(value)

    if value_id in seen:
        return False

    seen.add(value_id)

    if isinstance(value, str):
        return marker in value

    if isinstance(value, sqlite3.Row):
        return any(
            _contains_private_marker(item, marker, seen)
            for item in value
        )

    if isinstance(value, dict):
        return any(
            _contains_private_marker(item, marker, seen)
            for pair in value.items()
            for item in pair
        )

    if isinstance(value, (list, tuple, set, frozenset)):
        return any(
            _contains_private_marker(item, marker, seen)
            for item in value
        )

    if isinstance(value, BaseException):
        return _contains_private_marker(
            value.args,
            marker,
            seen,
        )

    return False


def _profile() -> dict[str, object]:
    return {
        "name": "Storage Test User",
        "age": 30,
        "goal": "general_fitness",
        "experience_level": "beginner",
        "training_days_per_week": 2,
        "session_minutes": 45,
        "equipment": [
            "Dumbbells",
            "Bench",
        ],
        "limitations": [],
        "notes": "",
    }


def _exercise(
    order: int,
    name: str,
    movement_pattern: str,
    equipment: list[str],
) -> dict[str, object]:
    return {
        "order": order,
        "name": name,
        "movement_pattern": movement_pattern,
        "primary_muscles": [
            "legs",
        ],
        "secondary_muscles": [
            "core",
        ],
        "equipment": equipment,
        "sets": 2,
        "rep_min": 8,
        "rep_max": 12,
        "rest_seconds": 90,
        "target_rir": 3,
        "tempo": "Controlled",
        "instructions": (
            "Move smoothly while maintaining a stable position."
        ),
        "safety_notes": (
            "Use a comfortable range of motion and controlled technique."
        ),
        "substitutions": [
            "Supported bodyweight variation",
        ],
    }


def _plan(
    user_id: str,
    suffix: str = "one",
    hour: int = 0,
) -> WorkoutPlan:
    timestamp = (
        f"2026-01-01T{hour:02d}:00:00+00:00"
    )

    return {
        "plan_id": str(
            uuid5(
                NAMESPACE_URL,
                f"gymcoach-storage:{user_id}:{suffix}",
            )
        ),
        "user_id": user_id,
        "title": f"Two-Day Plan {suffix.title()}",
        "goal": "general_fitness",
        "experience_level": "beginner",
        "days_per_week": 2,
        "session_minutes": 45,
        "split_name": "Two-day full body",
        "summary": (
            "A conservative full-body routine for consistent practice."
        ),
        "progression_strategy": (
            "Add a repetition after all sets are completed with "
            "repeatable technique."
        ),
        "recovery_guidance": (
            "Leave a rest day between sessions and prioritize sleep."
        ),
        "safety_notes": (
            "Use controlled technique and seek qualified guidance "
            "when needed."
        ),
        "created_at": timestamp,
        "updated_at": timestamp,
        "generation_source": "ai",
        "days": [
            {
                "day_number": 1,
                "name": "Full Body A",
                "focus": "Squat and push fundamentals",
                "estimated_duration_minutes": 40,
                "warmup": [
                    "Five minutes of easy movement",
                    "One light practice set",
                ],
                "exercises": [
                    _exercise(
                        1,
                        "Goblet Squat",
                        "squat",
                        ["Dumbbells"],
                    ),
                    _exercise(
                        2,
                        "Dumbbell Bench Press",
                        "horizontal push",
                        [
                            "Dumbbells",
                            "Bench",
                        ],
                    ),
                ],
                "cooldown": [
                    "Three minutes of relaxed walking",
                ],
                "notes": (
                    "Keep every repetition smooth and repeatable."
                ),
            },
            {
                "day_number": 2,
                "name": "Full Body B",
                "focus": "Hinge and pull fundamentals",
                "estimated_duration_minutes": 40,
                "warmup": [
                    "Five minutes of easy movement",
                    "One light practice set",
                ],
                "exercises": [
                    _exercise(
                        1,
                        "Dumbbell Romanian Deadlift",
                        "hinge",
                        ["Dumbbells"],
                    ),
                    _exercise(
                        2,
                        "One-Arm Dumbbell Row",
                        "horizontal pull",
                        [
                            "Dumbbells",
                            "Bench",
                        ],
                    ),
                ],
                "cooldown": [
                    "Three minutes of relaxed breathing",
                ],
                "notes": (
                    "Finish with energy available for recovery."
                ),
            },
        ],
    }


class WorkoutPlanStorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.database_path = (
            Path(self.temporary_directory.name)
            / "gymcoach-storage-test.db"
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_schema_v3_migration_preserves_profile_table(self) -> None:
        initialize_database(self.database_path)
        saved_profile = save_profile(
            "profile-user",
            _profile(),
            database_path=self.database_path,
        )

        with database_connection(self.database_path) as connection:
            profile_sql_before = connection.execute(
                """
                SELECT sql
                FROM sqlite_master
                WHERE type = 'table'
                  AND name = 'profiles'
                """
            ).fetchone()[0]
            connection.execute(
                "DROP TABLE workout_plans"
            )
            connection.execute(
                "PRAGMA user_version = 2"
            )

        initialize_database(self.database_path)

        with database_connection(self.database_path) as connection:
            version = connection.execute(
                "PRAGMA user_version"
            ).fetchone()[0]
            columns = {
                row[1]
                for row in connection.execute(
                    "PRAGMA table_info(workout_plans)"
                )
            }
            indexes = {
                row[1]
                for row in connection.execute(
                    "PRAGMA index_list(workout_plans)"
                )
            }
            profile_sql_after = connection.execute(
                """
                SELECT sql
                FROM sqlite_master
                WHERE type = 'table'
                  AND name = 'profiles'
                """
            ).fetchone()[0]

        self.assertEqual(
            version,
            DATABASE_SCHEMA_VERSION,
        )
        self.assertEqual(
            columns,
            {
                "plan_id",
                "user_id",
                "title",
                "goal",
                "experience_level",
                "days_per_week",
                "session_minutes",
                "split_name",
                "summary",
                "progression_strategy",
                "recovery_guidance",
                "safety_notes",
                "plan_json",
                "created_at",
                "updated_at",
                "is_active",
            },
        )
        self.assertIn(
            "idx_workout_plans_user_id",
            indexes,
        )
        self.assertIn(
            "idx_workout_plans_one_active_per_user",
            indexes,
        )
        self.assertEqual(
            profile_sql_after,
            profile_sql_before,
        )
        self.assertEqual(
            load_profile(
                "profile-user",
                database_path=self.database_path,
            ),
            saved_profile,
        )

    def test_save_load_and_existence_checks(self) -> None:
        plan = _plan("user-one")

        saved = save_workout_plan(
            "user-one",
            plan,
            profile=_profile(),  # type: ignore[arg-type]
            database_path=self.database_path,
        )

        self.assertEqual(
            load_active_workout_plan(
                "user-one",
                database_path=self.database_path,
            ),
            saved,
        )
        self.assertTrue(
            workout_plan_exists(
                "user-one",
                database_path=self.database_path,
            )
        )
        self.assertTrue(
            workout_plan_exists(
                "user-one",
                saved["plan_id"],
                database_path=self.database_path,
            )
        )

        with database_connection(self.database_path) as connection:
            row = connection.execute(
                """
                SELECT user_id, title, plan_json, is_active
                FROM workout_plans
                WHERE plan_id = ?
                """,
                (saved["plan_id"],),
            ).fetchone()

        self.assertEqual(row[0], "user-one")
        self.assertEqual(row[1], saved["title"])
        self.assertEqual(row[3], 1)
        self.assertEqual(
            json.loads(row[2])["plan_id"],
            saved["plan_id"],
        )

    def test_replacement_retains_inactive_history(self) -> None:
        first = save_workout_plan(
            "user-one",
            _plan("user-one", "first", 0),
            database_path=self.database_path,
        )
        second = save_workout_plan(
            "user-one",
            _plan("user-one", "second", 1),
            database_path=self.database_path,
        )

        self.assertEqual(
            load_active_workout_plan(
                "user-one",
                database_path=self.database_path,
            ),
            second,
        )
        self.assertEqual(
            [
                plan["plan_id"]
                for plan in list_workout_plans(
                    "user-one",
                    database_path=self.database_path,
                )
            ],
            [
                second["plan_id"],
                first["plan_id"],
            ],
        )

        with database_connection(self.database_path) as connection:
            states = dict(
                connection.execute(
                    """
                    SELECT plan_id, is_active
                    FROM workout_plans
                    WHERE user_id = ?
                    """,
                    ("user-one",),
                )
            )

        self.assertEqual(states[first["plan_id"]], 0)
        self.assertEqual(states[second["plan_id"]], 1)
        self.assertEqual(
            deactivate_existing_plans(
                "user-one",
                database_path=self.database_path,
            ),
            1,
        )
        self.assertIsNone(
            load_active_workout_plan(
                "user-one",
                database_path=self.database_path,
            )
        )
        self.assertEqual(
            len(
                list_workout_plans(
                    "user-one",
                    database_path=self.database_path,
                )
            ),
            2,
        )

    def test_delete_is_scoped_and_does_not_delete_profile(self) -> None:
        saved_profile = save_profile(
            "user-one",
            _profile(),
            database_path=self.database_path,
        )
        plan = save_workout_plan(
            "user-one",
            _plan("user-one"),
            profile=_profile(),  # type: ignore[arg-type]
            database_path=self.database_path,
        )

        self.assertFalse(
            delete_workout_plan(
                "user-two",
                plan["plan_id"],
                database_path=self.database_path,
            )
        )
        self.assertTrue(
            delete_workout_plan(
                "user-one",
                plan["plan_id"],
                database_path=self.database_path,
            )
        )
        self.assertFalse(
            workout_plan_exists(
                "user-one",
                plan["plan_id"],
                database_path=self.database_path,
            )
        )
        self.assertEqual(
            load_profile(
                "user-one",
                database_path=self.database_path,
            ),
            saved_profile,
        )

    def test_plans_are_isolated_by_user(self) -> None:
        first_user_plan = save_workout_plan(
            "user-one",
            _plan("user-one"),
            database_path=self.database_path,
        )
        second_user_plan = save_workout_plan(
            "user-two",
            _plan("user-two"),
            database_path=self.database_path,
        )

        self.assertEqual(
            load_active_workout_plan(
                "user-one",
                database_path=self.database_path,
            ),
            first_user_plan,
        )
        self.assertEqual(
            load_active_workout_plan(
                "user-two",
                database_path=self.database_path,
            ),
            second_user_plan,
        )
        self.assertFalse(
            workout_plan_exists(
                "user-one",
                second_user_plan["plan_id"],
                database_path=self.database_path,
            )
        )
        self.assertEqual(
            len(
                list_workout_plans(
                    "user-one",
                    database_path=self.database_path,
                )
            ),
            1,
        )

    def test_plan_persists_across_fresh_connections(self) -> None:
        saved = save_workout_plan(
            "restart-user",
            _plan("restart-user"),
            database_path=self.database_path,
        )

        initialize_database(self.database_path)

        reloaded = load_active_workout_plan(
            "restart-user",
            database_path=Path(
                str(self.database_path)
            ),
        )

        self.assertEqual(reloaded, saved)

    def test_invalid_or_wrongly_owned_plan_is_not_saved(self) -> None:
        invalid_plan = copy.deepcopy(
            _plan("user-one")
        )
        invalid_plan["days"][0]["exercises"][0]["sets"] = 0

        with self.assertRaises(ValueError):
            save_workout_plan(
                "user-one",
                invalid_plan,  # type: ignore[arg-type]
                database_path=self.database_path,
            )

        with self.assertRaisesRegex(
            ValueError,
            "does not belong",
        ):
            save_workout_plan(
                "different-user",
                _plan("user-one"),
                database_path=self.database_path,
            )

        self.assertFalse(
            workout_plan_exists(
                "user-one",
                database_path=self.database_path,
            )
        )

    def test_corrupted_json_is_rejected_safely(self) -> None:
        private_marker = "fake-private-content"
        plan = save_workout_plan(
            "user-one",
            _plan("user-one"),
            database_path=self.database_path,
        )

        with database_connection(self.database_path) as connection:
            connection.execute(
                """
                UPDATE workout_plans
                SET plan_json = ?
                WHERE plan_id = ?
                """,
                (
                    f"not-json {private_marker}",
                    plan["plan_id"],
                ),
            )

        captured_error: ValueError | None = None

        try:
            load_active_workout_plan(
                "user-one",
                database_path=self.database_path,
            )

        except ValueError as error:
            captured_error = error

        if captured_error is None:
            self.fail("Corrupt workout plan JSON was not rejected.")

        self.assertEqual(
            str(captured_error),
            "Stored workout plan data is invalid.",
        )
        self.assertNotIn(
            private_marker,
            str(captured_error),
        )
        self.assertIsNone(
            captured_error.__cause__
        )
        self.assertIsNone(
            captured_error.__context__
        )

        storage_path = (
            Path(__file__).resolve().parents[1]
            / "storage"
            / "workout_plans.py"
        ).resolve()
        traceback = captured_error.__traceback__

        while traceback is not None:
            frame = traceback.tb_frame

            if Path(frame.f_code.co_filename).resolve() == storage_path:
                for value in frame.f_locals.values():
                    self.assertFalse(
                        _contains_private_marker(
                            value,
                            private_marker,
                        ),
                        "Private plan JSON remained reachable through "
                        "a storage traceback local.",
                    )

            traceback = traceback.tb_next


if __name__ == "__main__":
    unittest.main()
