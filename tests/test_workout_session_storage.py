"""Temporary-database tests for v0.8 workout-session persistence."""

from __future__ import annotations

import copy
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from core.workout_session import (
    build_workout_session_from_plan,
    validate_workout_session,
)
from storage.database import (
    DATABASE_SCHEMA_VERSION,
    database_connection,
    initialize_database,
)
from storage.workout_sessions import (
    cancel_workout_session,
    complete_workout_session,
    list_workout_sessions,
    load_in_progress_workout_session,
    load_workout_session,
    save_workout_session,
    update_workout_set,
    workout_session_exists,
)
from tests.test_workout_plan import build_valid_plan


START = "2026-07-20T10:00:00+00:00"
LATER = "2026-07-20T11:00:00+00:00"


def _session(
    user_id: str = "session-user",
    *,
    started_at: str = START,
    plan_id: str | None = None,
):
    plan = build_valid_plan()
    plan["user_id"] = user_id
    plan["plan_id"] = plan_id or str(uuid4())
    plan["created_at"] = started_at
    plan["updated_at"] = started_at
    return build_workout_session_from_plan(
        plan,
        1,
        session_id=str(uuid4()),
        timestamp=started_at,
    )


def _finished_snapshot(session, status: str = "completed"):
    candidate = copy.deepcopy(session)
    for exercise in candidate["exercises"]:
        for set_log in exercise["sets"]:
            if status == "completed":
                set_log["status"] = "completed"
                set_log["weight_kg"] = 10.0
                set_log["completed_reps"] = 10
                set_log["actual_rir"] = 2
            else:
                set_log["status"] = "skipped"
                set_log["weight_kg"] = None
                set_log["completed_reps"] = None
                set_log["actual_rir"] = None
            set_log["completed_at"] = LATER
            set_log["updated_at"] = LATER
    candidate["status"] = status
    candidate["completed_at"] = LATER
    candidate["updated_at"] = LATER
    return validate_workout_session(candidate)


class WorkoutSessionStorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = TemporaryDirectory()
        self.database_path = Path(self.temp.name) / "sessions.db"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_schema_version_and_tables(self) -> None:
        initialize_database(self.database_path)
        with database_connection(self.database_path) as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            tables = {
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
        self.assertEqual(version, DATABASE_SCHEMA_VERSION)
        self.assertEqual(DATABASE_SCHEMA_VERSION, 5)
        self.assertTrue(
            {"profiles", "workout_plans", "workout_sessions",
             "workout_exercise_logs", "workout_set_logs",
             "readiness_check_ins"}.issubset(tables)
        )

    def test_save_and_reload_complete_snapshot(self) -> None:
        session = _session()
        saved = save_workout_session(
            session["user_id"], session, database_path=self.database_path
        )
        loaded = load_workout_session(
            session["user_id"], session["session_id"],
            database_path=self.database_path,
        )
        self.assertEqual(saved, session)
        self.assertEqual(loaded, session)

    def test_duplicate_session_id_is_rejected(self) -> None:
        session = _session()
        save_workout_session(
            session["user_id"], session, database_path=self.database_path
        )
        with self.assertRaisesRegex(ValueError, "already exists"):
            save_workout_session(
                session["user_id"], session, database_path=self.database_path
            )

    def test_only_one_in_progress_session_per_user(self) -> None:
        first = _session("one-user")
        second = _session("one-user")
        save_workout_session("one-user", first, database_path=self.database_path)
        with self.assertRaisesRegex(ValueError, "already has"):
            save_workout_session(
                "one-user", second, database_path=self.database_path
            )

    def test_different_users_can_each_have_in_progress_session(self) -> None:
        first = _session("user-a")
        second = _session("user-b")
        save_workout_session("user-a", first, database_path=self.database_path)
        save_workout_session("user-b", second, database_path=self.database_path)
        self.assertIsNotNone(
            load_in_progress_workout_session(
                "user-a", database_path=self.database_path
            )
        )
        self.assertIsNotNone(
            load_in_progress_workout_session(
                "user-b", database_path=self.database_path
            )
        )

    def test_user_isolation(self) -> None:
        session = _session("owner")
        save_workout_session("owner", session, database_path=self.database_path)
        self.assertIsNone(
            load_workout_session(
                "other", session["session_id"], database_path=self.database_path
            )
        )
        self.assertFalse(
            workout_session_exists(
                "other", session["session_id"], database_path=self.database_path
            )
        )

    def test_load_in_progress_returns_none_when_absent(self) -> None:
        self.assertIsNone(
            load_in_progress_workout_session(
                "missing", database_path=self.database_path
            )
        )

    def test_set_update_persists(self) -> None:
        session = _session()
        save_workout_session(
            session["user_id"], session, database_path=self.database_path
        )
        exercise = session["exercises"][0]
        set_log = exercise["sets"][0]
        updated = update_workout_set(
            session["user_id"],
            session["session_id"],
            exercise["exercise_log_id"],
            set_log["set_log_id"],
            status="completed",
            weight_kg=12.5,
            completed_reps=10,
            actual_rir=2,
            notes="Controlled set",
            database_path=self.database_path,
        )
        reloaded = load_workout_session(
            session["user_id"], session["session_id"],
            database_path=self.database_path,
        )
        self.assertEqual(updated, reloaded)
        stored = reloaded["exercises"][0]["sets"][0]  # type: ignore[index]
        self.assertEqual(stored["status"], "completed")
        self.assertEqual(stored["weight_kg"], 12.5)
        self.assertEqual(stored["completed_reps"], 10)

    def test_set_update_requires_full_ownership(self) -> None:
        session = _session("owner")
        save_workout_session("owner", session, database_path=self.database_path)
        exercise = session["exercises"][0]
        set_log = exercise["sets"][0]
        with self.assertRaisesRegex(ValueError, "not found"):
            update_workout_set(
                "other", session["session_id"], exercise["exercise_log_id"],
                set_log["set_log_id"], status="skipped",
                database_path=self.database_path,
            )

    def test_set_must_belong_to_selected_exercise(self) -> None:
        session = _session()
        save_workout_session(
            session["user_id"], session, database_path=self.database_path
        )
        first_exercise = session["exercises"][0]
        second_set = session["exercises"][1]["sets"][0]
        with self.assertRaisesRegex(ValueError, "requested set"):
            update_workout_set(
                session["user_id"], session["session_id"],
                first_exercise["exercise_log_id"], second_set["set_log_id"],
                status="skipped", database_path=self.database_path,
            )

    def test_completed_session_cannot_be_updated(self) -> None:
        session = _finished_snapshot(_session())
        save_workout_session(
            session["user_id"], session, database_path=self.database_path
        )
        exercise = session["exercises"][0]
        set_log = exercise["sets"][0]
        with self.assertRaisesRegex(ValueError, "cannot be changed"):
            update_workout_set(
                session["user_id"], session["session_id"],
                exercise["exercise_log_id"], set_log["set_log_id"],
                status="skipped", database_path=self.database_path,
            )

    def test_completion_rejects_pending_sets(self) -> None:
        session = _session()
        save_workout_session(
            session["user_id"], session, database_path=self.database_path
        )
        with self.assertRaisesRegex(ValueError, "pending sets"):
            complete_workout_session(
                session["user_id"], session["session_id"],
                database_path=self.database_path,
            )
        still_active = load_in_progress_workout_session(
            session["user_id"], database_path=self.database_path
        )
        self.assertIsNotNone(still_active)

    def test_completion_accepts_completed_and_skipped_sets(self) -> None:
        session = _session()
        mixed = _finished_snapshot(session)
        mixed["status"] = "in_progress"
        mixed["completed_at"] = None
        mixed["updated_at"] = LATER
        mixed["exercises"][0]["sets"][0]["status"] = "skipped"
        mixed["exercises"][0]["sets"][0]["weight_kg"] = None
        mixed["exercises"][0]["sets"][0]["completed_reps"] = None
        mixed["exercises"][0]["sets"][0]["actual_rir"] = None
        mixed = validate_workout_session(mixed)
        save_workout_session(
            mixed["user_id"], mixed, database_path=self.database_path
        )
        completed = complete_workout_session(
            mixed["user_id"], mixed["session_id"], notes="Finished safely",
            database_path=self.database_path,
        )
        self.assertEqual(completed["status"], "completed")
        self.assertEqual(completed["notes"], "Finished safely")
        self.assertIsNone(
            load_in_progress_workout_session(
                mixed["user_id"], database_path=self.database_path
            )
        )

    def test_cancellation_preserves_completed_set_data(self) -> None:
        session = _session()
        save_workout_session(
            session["user_id"], session, database_path=self.database_path
        )
        exercise = session["exercises"][0]
        set_log = exercise["sets"][0]
        update_workout_set(
            session["user_id"], session["session_id"],
            exercise["exercise_log_id"], set_log["set_log_id"],
            status="completed", completed_reps=9, actual_rir=3,
            database_path=self.database_path,
        )
        cancelled = cancel_workout_session(
            session["user_id"], session["session_id"],
            notes="Stopped early", database_path=self.database_path,
        )
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(
            cancelled["exercises"][0]["sets"][0]["completed_reps"], 9
        )

    def test_listing_newest_first_and_filters(self) -> None:
        plan_a = str(uuid4())
        old = _finished_snapshot(
            _session("history-user", started_at="2026-07-18T10:00:00+00:00", plan_id=plan_a)
        )
        new = _finished_snapshot(
            _session("history-user", started_at="2026-07-19T10:00:00+00:00")
        )
        cancelled = _finished_snapshot(
            _session("history-user", started_at="2026-07-20T10:00:00+00:00"),
            status="cancelled",
        )
        for item in (old, new, cancelled):
            save_workout_session("history-user", item, database_path=self.database_path)
        all_sessions = list_workout_sessions(
            "history-user", database_path=self.database_path
        )
        self.assertEqual(
            [item["session_id"] for item in all_sessions],
            [cancelled["session_id"], new["session_id"], old["session_id"]],
        )
        completed = list_workout_sessions(
            "history-user", status="completed", database_path=self.database_path
        )
        self.assertEqual(len(completed), 2)
        plan_filtered = list_workout_sessions(
            "history-user", plan_id=plan_a, database_path=self.database_path
        )
        self.assertEqual([item["session_id"] for item in plan_filtered], [old["session_id"]])

    def test_list_limit_is_bounded(self) -> None:
        with self.assertRaisesRegex(ValueError, "limit"):
            list_workout_sessions(
                "user", limit=101, database_path=self.database_path
            )

    def test_transaction_rolls_back_on_insert_failure(self) -> None:
        session = _session("rollback-user")

        def fail_after_parent(connection, validated):
            connection.execute(
                """
                INSERT INTO workout_sessions (
                    session_id, user_id, plan_id, plan_title,
                    workout_day_number, workout_day_name, status,
                    started_at, updated_at, completed_at, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    validated["session_id"], validated["user_id"],
                    validated["plan_id"], validated["plan_title"],
                    validated["workout_day_number"],
                    validated["workout_day_name"], validated["status"],
                    validated["started_at"], validated["updated_at"],
                    validated["completed_at"], validated["notes"],
                ),
            )
            raise RuntimeError("synthetic insert failure")

        with patch("storage.workout_sessions._insert_session", side_effect=fail_after_parent):
            with self.assertRaisesRegex(RuntimeError, "synthetic"):
                save_workout_session(
                    "rollback-user", session, database_path=self.database_path
                )
        self.assertFalse(
            workout_session_exists(
                "rollback-user", session["session_id"],
                database_path=self.database_path,
            )
        )

    def test_corrupt_database_rows_are_rejected_safely(self) -> None:
        session = _session("corrupt-user")
        save_workout_session(
            "corrupt-user", session, database_path=self.database_path
        )
        exercise_id = session["exercises"][0]["exercise_log_id"]
        with database_connection(self.database_path) as connection:
            connection.execute(
                "UPDATE workout_exercise_logs SET equipment_json = ? WHERE exercise_log_id = ?",
                ("not-json-private-marker", exercise_id),
            )
        with self.assertRaisesRegex(ValueError, "Stored workout-session data is invalid") as caught:
            load_workout_session(
                "corrupt-user", session["session_id"],
                database_path=self.database_path,
            )
        self.assertNotIn("private-marker", str(caught.exception))

    def test_foreign_key_cascade_removes_children(self) -> None:
        session = _session("cascade-user")
        save_workout_session(
            "cascade-user", session, database_path=self.database_path
        )
        with database_connection(self.database_path) as connection:
            connection.execute(
                "DELETE FROM workout_sessions WHERE session_id = ?",
                (session["session_id"],),
            )
            exercise_count = connection.execute(
                "SELECT COUNT(*) FROM workout_exercise_logs WHERE session_id = ?",
                (session["session_id"],),
            ).fetchone()[0]
            set_count = connection.execute(
                "SELECT COUNT(*) FROM workout_set_logs"
            ).fetchone()[0]
        self.assertEqual(exercise_count, 0)
        self.assertEqual(set_count, 0)


if __name__ == "__main__":
    unittest.main()
