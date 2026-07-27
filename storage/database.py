from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from config.settings import DATABASE_PATH
from core.profile import UserProfile, normalize_profile


DATABASE_SCHEMA_VERSION = 5


def utc_timestamp() -> str:
    """Return the current UTC time in ISO format."""

    return datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    )


@contextmanager
def database_connection(
    database_path: str | Path = DATABASE_PATH,
) -> Iterator[sqlite3.Connection]:
    """
    Open a SQLite connection safely.

    Successful operations are committed.
    Failed operations are rolled back.
    """

    path = Path(database_path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    connection = sqlite3.connect(
        path,
        timeout=10,
    )

    connection.row_factory = sqlite3.Row

    connection.execute(
        "PRAGMA foreign_keys = ON"
    )

    connection.execute(
        "PRAGMA journal_mode = WAL"
    )

    try:
        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def initialize_database(
    database_path: str | Path = DATABASE_PATH,
) -> None:
    """Create or migrate the required database tables."""

    with database_connection(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                user_id TEXT PRIMARY KEY,

                name TEXT NOT NULL DEFAULT '',
                age INTEGER NOT NULL
                    CHECK(age BETWEEN 13 AND 100),

                goal TEXT NOT NULL,
                experience_level TEXT NOT NULL,

                training_days_per_week INTEGER NOT NULL
                    CHECK(training_days_per_week BETWEEN 1 AND 7),

                session_minutes INTEGER NOT NULL
                    CHECK(session_minutes BETWEEN 15 AND 180),

                equipment_json TEXT NOT NULL DEFAULT '[]',
                limitations_json TEXT NOT NULL DEFAULT '[]',

                notes TEXT NOT NULL DEFAULT '',

                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS workout_plans (
                plan_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                goal TEXT NOT NULL,
                experience_level TEXT NOT NULL,
                days_per_week INTEGER NOT NULL
                    CHECK(days_per_week BETWEEN 1 AND 7),
                session_minutes INTEGER NOT NULL
                    CHECK(session_minutes BETWEEN 15 AND 180),
                split_name TEXT NOT NULL,
                summary TEXT NOT NULL,
                progression_strategy TEXT NOT NULL,
                recovery_guidance TEXT NOT NULL,
                safety_notes TEXT NOT NULL,
                plan_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1
                    CHECK(is_active IN (0, 1))
            )
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS
                idx_workout_plans_user_id
            ON workout_plans(user_id)
            """
        )

        connection.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS
                idx_workout_plans_one_active_per_user
            ON workout_plans(user_id)
            WHERE is_active = 1
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS workout_sessions (
                session_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                plan_id TEXT NOT NULL,
                plan_title TEXT NOT NULL,
                workout_day_number INTEGER NOT NULL
                    CHECK(workout_day_number >= 1),
                workout_day_name TEXT NOT NULL,
                status TEXT NOT NULL
                    CHECK(status IN (
                        'in_progress',
                        'completed',
                        'cancelled'
                    )),
                started_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                completed_at TEXT,
                notes TEXT NOT NULL DEFAULT ''
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS workout_exercise_logs (
                exercise_log_id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                exercise_order INTEGER NOT NULL
                    CHECK(exercise_order >= 1),
                exercise_name TEXT NOT NULL,
                movement_pattern TEXT NOT NULL,
                equipment_json TEXT NOT NULL,
                planned_sets INTEGER NOT NULL
                    CHECK(planned_sets BETWEEN 1 AND 6),
                rep_min INTEGER NOT NULL
                    CHECK(rep_min BETWEEN 1 AND 50),
                rep_max INTEGER NOT NULL
                    CHECK(rep_max BETWEEN 1 AND 50),
                target_rir INTEGER NOT NULL
                    CHECK(target_rir BETWEEN 0 AND 5),
                rest_seconds INTEGER NOT NULL
                    CHECK(rest_seconds BETWEEN 30 AND 300),
                substitutions_json TEXT NOT NULL,
                FOREIGN KEY(session_id)
                    REFERENCES workout_sessions(session_id)
                    ON DELETE CASCADE,
                UNIQUE(session_id, exercise_order)
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS workout_set_logs (
                set_log_id TEXT PRIMARY KEY,
                exercise_log_id TEXT NOT NULL,
                set_number INTEGER NOT NULL
                    CHECK(set_number BETWEEN 1 AND 6),
                target_rep_min INTEGER NOT NULL
                    CHECK(target_rep_min BETWEEN 1 AND 50),
                target_rep_max INTEGER NOT NULL
                    CHECK(target_rep_max BETWEEN 1 AND 50),
                target_rir INTEGER NOT NULL
                    CHECK(target_rir BETWEEN 0 AND 5),
                status TEXT NOT NULL
                    CHECK(status IN ('pending', 'completed', 'skipped')),
                weight_kg REAL
                    CHECK(weight_kg IS NULL OR
                        (weight_kg >= 0 AND weight_kg <= 2000)),
                completed_reps INTEGER
                    CHECK(completed_reps IS NULL OR
                        completed_reps BETWEEN 1 AND 500),
                actual_rir INTEGER
                    CHECK(actual_rir IS NULL OR actual_rir BETWEEN 0 AND 10),
                notes TEXT NOT NULL DEFAULT '',
                completed_at TEXT,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(exercise_log_id)
                    REFERENCES workout_exercise_logs(exercise_log_id)
                    ON DELETE CASCADE,
                UNIQUE(exercise_log_id, set_number)
            )
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS
                idx_workout_sessions_user_status_started
            ON workout_sessions(user_id, status, started_at DESC)
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS
                idx_workout_sessions_user_started
            ON workout_sessions(user_id, started_at DESC)
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS
                idx_workout_sessions_plan_day
            ON workout_sessions(
                plan_id,
                workout_day_number,
                started_at DESC
            )
            """
        )

        connection.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS
                idx_workout_sessions_one_in_progress_per_user
            ON workout_sessions(user_id)
            WHERE status = 'in_progress'
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS
                idx_workout_exercise_logs_name
            ON workout_exercise_logs(exercise_name)
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS
                idx_workout_set_logs_exercise_status
            ON workout_set_logs(exercise_log_id, status)
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS readiness_check_ins (
                check_in_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                checked_at TEXT NOT NULL,
                sleep_quality INTEGER NOT NULL
                    CHECK(sleep_quality BETWEEN 1 AND 5),
                energy_level INTEGER NOT NULL
                    CHECK(energy_level BETWEEN 1 AND 5),
                soreness_level INTEGER NOT NULL
                    CHECK(soreness_level BETWEEN 0 AND 5),
                stress_level INTEGER NOT NULL
                    CHECK(stress_level BETWEEN 1 AND 5),
                available_minutes INTEGER NOT NULL
                    CHECK(available_minutes BETWEEN 10 AND 180),
                has_pain_or_illness INTEGER NOT NULL
                    CHECK(has_pain_or_illness IN (0, 1)),
                notes TEXT NOT NULL DEFAULT '',
                planned_session_minutes INTEGER NOT NULL
                    CHECK(planned_session_minutes BETWEEN 15 AND 180),
                recommendation_json TEXT NOT NULL
            )
            """
        )

        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS
                idx_readiness_check_ins_user_checked
            ON readiness_check_ins(user_id, checked_at DESC)
            """
        )

        current_version_row = connection.execute(
            "PRAGMA user_version"
        ).fetchone()
        current_version = int(current_version_row[0])

        if current_version < DATABASE_SCHEMA_VERSION:
            connection.execute(
                f"PRAGMA user_version = {DATABASE_SCHEMA_VERSION}"
            )


def encode_list(values: list[str]) -> str:
    """Convert a Python list into JSON."""

    return json.dumps(
        values,
        ensure_ascii=False,
    )


def decode_list(value: str | None) -> list[str]:
    """Convert stored JSON into a clean Python list."""

    if not value:
        return []

    try:
        decoded = json.loads(value)

    except (
        json.JSONDecodeError,
        TypeError,
    ):
        return []

    if not isinstance(decoded, list):
        return []

    cleaned_items: list[str] = []

    for item in decoded:
        cleaned_item = str(item).strip()

        if cleaned_item:
            cleaned_items.append(cleaned_item)

    return cleaned_items


def normalize_saved_profile(
    profile: dict[str, Any],
) -> UserProfile:
    """
    Validate a profile before permanent storage.

    Age is mandatory for every saved profile.
    """

    raw_age = profile.get("age")

    if raw_age is None:
        raise ValueError(
            "Age is required before the profile can be saved."
        )

    if isinstance(raw_age, str) and not raw_age.strip():
        raise ValueError(
            "Age is required before the profile can be saved."
        )

    normalized = normalize_profile(profile)

    if normalized["age"] is None:
        raise ValueError(
            "Age is required before the profile can be saved."
        )

    return normalized


def save_profile(
    user_id: str,
    profile: dict[str, Any],
    database_path: str | Path = DATABASE_PATH,
) -> UserProfile:
    """
    Insert or update one user's profile.

    A profile cannot be saved without age.
    """

    cleaned_user_id = str(user_id).strip()

    if not cleaned_user_id:
        raise ValueError(
            "A non-empty user_id is required."
        )

    normalized = normalize_saved_profile(profile)
    timestamp = utc_timestamp()

    initialize_database(database_path)

    with database_connection(database_path) as connection:
        connection.execute(
            """
            INSERT INTO profiles (
                user_id,
                name,
                age,
                goal,
                experience_level,
                training_days_per_week,
                session_minutes,
                equipment_json,
                limitations_json,
                notes,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(user_id) DO UPDATE SET
                name = excluded.name,
                age = excluded.age,
                goal = excluded.goal,
                experience_level =
                    excluded.experience_level,
                training_days_per_week =
                    excluded.training_days_per_week,
                session_minutes =
                    excluded.session_minutes,
                equipment_json =
                    excluded.equipment_json,
                limitations_json =
                    excluded.limitations_json,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                cleaned_user_id,
                normalized["name"],
                normalized["age"],
                normalized["goal"],
                normalized["experience_level"],
                normalized["training_days_per_week"],
                normalized["session_minutes"],
                encode_list(normalized["equipment"]),
                encode_list(normalized["limitations"]),
                normalized["notes"],
                timestamp,
                timestamp,
            ),
        )

    return normalized


def load_profile(
    user_id: str,
    database_path: str | Path = DATABASE_PATH,
) -> UserProfile | None:
    """Load one user's saved profile."""

    cleaned_user_id = str(user_id).strip()

    if not cleaned_user_id:
        return None

    initialize_database(database_path)

    with database_connection(database_path) as connection:
        row = connection.execute(
            """
            SELECT
                name,
                age,
                goal,
                experience_level,
                training_days_per_week,
                session_minutes,
                equipment_json,
                limitations_json,
                notes
            FROM profiles
            WHERE user_id = ?
            """,
            (cleaned_user_id,),
        ).fetchone()

    if row is None:
        return None

    return normalize_profile(
        {
            "name": row["name"],
            "age": row["age"],
            "goal": row["goal"],
            "experience_level": row[
                "experience_level"
            ],
            "training_days_per_week": row[
                "training_days_per_week"
            ],
            "session_minutes": row[
                "session_minutes"
            ],
            "equipment": decode_list(
                row["equipment_json"]
            ),
            "limitations": decode_list(
                row["limitations_json"]
            ),
            "notes": row["notes"],
        }
    )


def profile_exists(
    user_id: str,
    database_path: str | Path = DATABASE_PATH,
) -> bool:
    """Return whether a saved profile exists."""

    cleaned_user_id = str(user_id).strip()

    if not cleaned_user_id:
        return False

    initialize_database(database_path)

    with database_connection(database_path) as connection:
        row = connection.execute(
            """
            SELECT 1
            FROM profiles
            WHERE user_id = ?
            LIMIT 1
            """,
            (cleaned_user_id,),
        ).fetchone()

    return row is not None


def delete_profile(
    user_id: str,
    database_path: str | Path = DATABASE_PATH,
) -> bool:
    """Delete one user's saved profile."""

    cleaned_user_id = str(user_id).strip()

    if not cleaned_user_id:
        return False

    initialize_database(database_path)

    with database_connection(database_path) as connection:
        cursor = connection.execute(
            """
            DELETE FROM profiles
            WHERE user_id = ?
            """,
            (cleaned_user_id,),
        )

        return cursor.rowcount > 0
