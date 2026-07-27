from __future__ import annotations

import sqlite3
from pathlib import Path

from config.settings import DATABASE_PATH
from core.profile import UserProfile
from core.workout_plan import (
    WorkoutPlan,
    validate_workout_plan,
    workout_plan_from_json,
    workout_plan_to_json,
)
from storage.database import (
    database_connection,
    initialize_database,
)


_PLAN_METADATA_FIELDS = (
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
    "created_at",
    "updated_at",
)


def _require_user_id(user_id: str) -> str:
    """Return a clean user identifier or raise a safe error."""

    cleaned_user_id = str(user_id).strip()

    if not cleaned_user_id:
        raise ValueError(
            "A non-empty user_id is required."
        )

    return cleaned_user_id


def _clean_plan_id(plan_id: str) -> str:
    """Return a plan identifier stripped of surrounding whitespace."""

    return str(plan_id).strip()


def _deactivate_for_user(
    connection: sqlite3.Connection,
    user_id: str,
) -> int:
    """Deactivate active plans using an existing transaction."""

    cursor = connection.execute(
        """
        UPDATE workout_plans
        SET is_active = 0
        WHERE user_id = ?
          AND is_active = 1
        """,
        (user_id,),
    )

    return cursor.rowcount


def _deserialize_plan(row: sqlite3.Row) -> WorkoutPlan:
    """Deserialize and verify one stored plan row."""

    deserialization_error: ValueError | None = None

    try:
        plan = workout_plan_from_json(
            row["plan_json"]
        )

    except (TypeError, ValueError):
        deserialization_error = ValueError(
            "Stored workout plan data is invalid."
        )

    if deserialization_error is not None:
        # Raise only after leaving the handler so Python does not retain the
        # parser exception as ``__context__``. Remove the row first so the
        # corrupt serialized value is not exposed through traceback locals.
        del row
        raise deserialization_error

    for field in _PLAN_METADATA_FIELDS:
        if plan[field] != row[field]:
            raise ValueError(
                "Stored workout plan data is inconsistent."
            )

    return plan


def save_workout_plan(
    user_id: str,
    plan: WorkoutPlan,
    *,
    profile: UserProfile | None = None,
    database_path: str | Path = DATABASE_PATH,
) -> WorkoutPlan:
    """
    Validate and atomically save one active workout plan.

    Any prior active plan for the same user is retained as inactive
    history. A failed insert rolls the deactivation back.
    """

    cleaned_user_id = _require_user_id(user_id)
    validated_plan = validate_workout_plan(
        plan,
        profile=profile,
    )

    if validated_plan["user_id"] != cleaned_user_id:
        raise ValueError(
            "The workout plan does not belong to this user."
        )

    plan_json = workout_plan_to_json(
        validated_plan
    )

    initialize_database(database_path)

    with database_connection(database_path) as connection:
        existing_owner = connection.execute(
            """
            SELECT user_id
            FROM workout_plans
            WHERE plan_id = ?
            """,
            (validated_plan["plan_id"],),
        ).fetchone()

        if existing_owner is not None:
            raise ValueError(
                "A workout plan with this plan_id already exists."
            )

        _deactivate_for_user(
            connection,
            cleaned_user_id,
        )

        connection.execute(
            """
            INSERT INTO workout_plans (
                plan_id,
                user_id,
                title,
                goal,
                experience_level,
                days_per_week,
                session_minutes,
                split_name,
                summary,
                progression_strategy,
                recovery_guidance,
                safety_notes,
                plan_json,
                created_at,
                updated_at,
                is_active
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                validated_plan["plan_id"],
                cleaned_user_id,
                validated_plan["title"],
                validated_plan["goal"],
                validated_plan["experience_level"],
                validated_plan["days_per_week"],
                validated_plan["session_minutes"],
                validated_plan["split_name"],
                validated_plan["summary"],
                validated_plan["progression_strategy"],
                validated_plan["recovery_guidance"],
                validated_plan["safety_notes"],
                plan_json,
                validated_plan["created_at"],
                validated_plan["updated_at"],
            ),
        )

    return validated_plan


def load_active_workout_plan(
    user_id: str,
    database_path: str | Path = DATABASE_PATH,
) -> WorkoutPlan | None:
    """Load a user's active workout plan, if one exists."""

    cleaned_user_id = str(user_id).strip()

    if not cleaned_user_id:
        return None

    initialize_database(database_path)

    with database_connection(database_path) as connection:
        row = connection.execute(
            """
            SELECT *
            FROM workout_plans
            WHERE user_id = ?
              AND is_active = 1
            ORDER BY updated_at DESC, created_at DESC
            LIMIT 1
            """,
            (cleaned_user_id,),
        ).fetchone()

    if row is None:
        return None

    public_error: ValueError | None = None

    try:
        plan = _deserialize_plan(row)

    except ValueError as error:
        # Copy only the already-sanitized public message. The caught
        # exception's traceback may include the database row, so it must not
        # be attached to the exception returned to callers.
        public_error = ValueError(str(error))

    if public_error is not None:
        del row
        raise public_error

    return plan


def list_workout_plans(
    user_id: str,
    database_path: str | Path = DATABASE_PATH,
) -> list[WorkoutPlan]:
    """List a user's saved plans with the active plan first."""

    cleaned_user_id = str(user_id).strip()

    if not cleaned_user_id:
        return []

    initialize_database(database_path)

    with database_connection(database_path) as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM workout_plans
            WHERE user_id = ?
            ORDER BY
                is_active DESC,
                updated_at DESC,
                created_at DESC,
                plan_id DESC
            """,
            (cleaned_user_id,),
        ).fetchall()

    public_error: ValueError | None = None

    try:
        plans = [
            _deserialize_plan(row)
            for row in rows
        ]

    except ValueError as error:
        # Copy only the sanitized message and raise after the handler has
        # cleared the caught exception and its private traceback.
        public_error = ValueError(str(error))

    if public_error is not None:
        del rows
        raise public_error

    return plans


def delete_workout_plan(
    user_id: str,
    plan_id: str,
    database_path: str | Path = DATABASE_PATH,
) -> bool:
    """Delete one plan only when it belongs to the requested user."""

    cleaned_user_id = str(user_id).strip()
    cleaned_plan_id = _clean_plan_id(plan_id)

    if not cleaned_user_id or not cleaned_plan_id:
        return False

    initialize_database(database_path)

    with database_connection(database_path) as connection:
        cursor = connection.execute(
            """
            DELETE FROM workout_plans
            WHERE user_id = ?
              AND plan_id = ?
            """,
            (
                cleaned_user_id,
                cleaned_plan_id,
            ),
        )

        return cursor.rowcount > 0


def deactivate_existing_plans(
    user_id: str,
    database_path: str | Path = DATABASE_PATH,
) -> int:
    """Deactivate all currently active plans for one user."""

    cleaned_user_id = str(user_id).strip()

    if not cleaned_user_id:
        return 0

    initialize_database(database_path)

    with database_connection(database_path) as connection:
        return _deactivate_for_user(
            connection,
            cleaned_user_id,
        )


def workout_plan_exists(
    user_id: str,
    plan_id: str | None = None,
    database_path: str | Path = DATABASE_PATH,
) -> bool:
    """Return whether the user has any plan or a specific plan."""

    cleaned_user_id = str(user_id).strip()

    if not cleaned_user_id:
        return False

    cleaned_plan_id = (
        _clean_plan_id(plan_id)
        if plan_id is not None
        else None
    )

    if plan_id is not None and not cleaned_plan_id:
        return False

    initialize_database(database_path)

    with database_connection(database_path) as connection:
        if cleaned_plan_id is None:
            row = connection.execute(
                """
                SELECT 1
                FROM workout_plans
                WHERE user_id = ?
                LIMIT 1
                """,
                (cleaned_user_id,),
            ).fetchone()

        else:
            row = connection.execute(
                """
                SELECT 1
                FROM workout_plans
                WHERE user_id = ?
                  AND plan_id = ?
                LIMIT 1
                """,
                (
                    cleaned_user_id,
                    cleaned_plan_id,
                ),
            ).fetchone()

    return row is not None


__all__ = [
    "deactivate_existing_plans",
    "delete_workout_plan",
    "list_workout_plans",
    "load_active_workout_plan",
    "save_workout_plan",
    "workout_plan_exists",
]
