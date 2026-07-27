"""Transactional SQLite persistence for workout-session snapshots."""

from __future__ import annotations

import copy
import json
import sqlite3
from pathlib import Path
from typing import Any

from config.settings import DATABASE_PATH
from core.workout_session import (
    SessionStatus,
    SetLogStatus,
    WorkoutSession,
    WorkoutSessionValidationError,
    validate_workout_session,
)
from storage.database import database_connection, initialize_database, utc_timestamp


_MAX_LIST_LIMIT = 100
_VALID_SESSION_STATUSES = {"in_progress", "completed", "cancelled"}
_VALID_SET_STATUSES = {"pending", "completed", "skipped"}


def _require_text(value: Any, field: str) -> str:
    cleaned = str(value).strip()
    if not cleaned:
        raise ValueError(f"A non-empty {field} is required.")
    return cleaned


def _decode_text_list(payload: Any) -> list[str]:
    if not isinstance(payload, str):
        raise ValueError("Stored workout-session data is invalid.")
    try:
        value = json.loads(payload)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("Stored workout-session data is invalid.") from exc
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError("Stored workout-session data is invalid.")
    return value


def _encode_text_list(values: list[str]) -> str:
    return json.dumps(values, ensure_ascii=False, separators=(",", ":"))


def _load_session_with_connection(
    connection: sqlite3.Connection,
    user_id: str,
    session_id: str,
) -> WorkoutSession | None:
    session_row = connection.execute(
        """
        SELECT *
        FROM workout_sessions
        WHERE user_id = ? AND session_id = ?
        """,
        (user_id, session_id),
    ).fetchone()
    if session_row is None:
        return None

    exercise_rows = connection.execute(
        """
        SELECT *
        FROM workout_exercise_logs
        WHERE session_id = ?
        ORDER BY exercise_order ASC
        """,
        (session_id,),
    ).fetchall()

    exercises: list[dict[str, Any]] = []
    for exercise_row in exercise_rows:
        set_rows = connection.execute(
            """
            SELECT *
            FROM workout_set_logs
            WHERE exercise_log_id = ?
            ORDER BY set_number ASC
            """,
            (exercise_row["exercise_log_id"],),
        ).fetchall()
        sets = [
            {
                "set_log_id": row["set_log_id"],
                "set_number": row["set_number"],
                "target_rep_min": row["target_rep_min"],
                "target_rep_max": row["target_rep_max"],
                "target_rir": row["target_rir"],
                "status": row["status"],
                "weight_kg": row["weight_kg"],
                "completed_reps": row["completed_reps"],
                "actual_rir": row["actual_rir"],
                "notes": row["notes"],
                "completed_at": row["completed_at"],
                "updated_at": row["updated_at"],
            }
            for row in set_rows
        ]
        exercises.append(
            {
                "exercise_log_id": exercise_row["exercise_log_id"],
                "exercise_order": exercise_row["exercise_order"],
                "exercise_name": exercise_row["exercise_name"],
                "movement_pattern": exercise_row["movement_pattern"],
                "equipment": _decode_text_list(exercise_row["equipment_json"]),
                "planned_sets": exercise_row["planned_sets"],
                "rep_min": exercise_row["rep_min"],
                "rep_max": exercise_row["rep_max"],
                "target_rir": exercise_row["target_rir"],
                "rest_seconds": exercise_row["rest_seconds"],
                "substitutions": _decode_text_list(
                    exercise_row["substitutions_json"]
                ),
                "sets": sets,
            }
        )

    candidate: dict[str, Any] = {
        "session_id": session_row["session_id"],
        "user_id": session_row["user_id"],
        "plan_id": session_row["plan_id"],
        "plan_title": session_row["plan_title"],
        "workout_day_number": session_row["workout_day_number"],
        "workout_day_name": session_row["workout_day_name"],
        "status": session_row["status"],
        "started_at": session_row["started_at"],
        "updated_at": session_row["updated_at"],
        "completed_at": session_row["completed_at"],
        "notes": session_row["notes"],
        "exercises": exercises,
    }
    try:
        return validate_workout_session(candidate)
    except WorkoutSessionValidationError as exc:
        raise ValueError("Stored workout-session data is invalid.") from exc


def _insert_session(
    connection: sqlite3.Connection,
    session: WorkoutSession,
) -> None:
    connection.execute(
        """
        INSERT INTO workout_sessions (
            session_id, user_id, plan_id, plan_title,
            workout_day_number, workout_day_name, status,
            started_at, updated_at, completed_at, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            session["session_id"],
            session["user_id"],
            session["plan_id"],
            session["plan_title"],
            session["workout_day_number"],
            session["workout_day_name"],
            session["status"],
            session["started_at"],
            session["updated_at"],
            session["completed_at"],
            session["notes"],
        ),
    )
    for exercise in session["exercises"]:
        connection.execute(
            """
            INSERT INTO workout_exercise_logs (
                exercise_log_id, session_id, exercise_order,
                exercise_name, movement_pattern, equipment_json,
                planned_sets, rep_min, rep_max, target_rir,
                rest_seconds, substitutions_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                exercise["exercise_log_id"],
                session["session_id"],
                exercise["exercise_order"],
                exercise["exercise_name"],
                exercise["movement_pattern"],
                _encode_text_list(exercise["equipment"]),
                exercise["planned_sets"],
                exercise["rep_min"],
                exercise["rep_max"],
                exercise["target_rir"],
                exercise["rest_seconds"],
                _encode_text_list(exercise["substitutions"]),
            ),
        )
        for set_log in exercise["sets"]:
            connection.execute(
                """
                INSERT INTO workout_set_logs (
                    set_log_id, exercise_log_id, set_number,
                    target_rep_min, target_rep_max, target_rir,
                    status, weight_kg, completed_reps, actual_rir,
                    notes, completed_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    set_log["set_log_id"],
                    exercise["exercise_log_id"],
                    set_log["set_number"],
                    set_log["target_rep_min"],
                    set_log["target_rep_max"],
                    set_log["target_rir"],
                    set_log["status"],
                    set_log["weight_kg"],
                    set_log["completed_reps"],
                    set_log["actual_rir"],
                    set_log["notes"],
                    set_log["completed_at"],
                    set_log["updated_at"],
                ),
            )


def save_workout_session(
    user_id: str,
    session: WorkoutSession,
    *,
    database_path: str | Path = DATABASE_PATH,
) -> WorkoutSession:
    """Validate and transactionally save one complete session snapshot."""

    cleaned_user_id = _require_text(user_id, "user_id")
    validated = validate_workout_session(session)
    if validated["user_id"] != cleaned_user_id:
        raise ValueError("The workout session does not belong to this user.")

    initialize_database(database_path)
    try:
        with database_connection(database_path) as connection:
            if connection.execute(
                "SELECT 1 FROM workout_sessions WHERE session_id = ?",
                (validated["session_id"],),
            ).fetchone() is not None:
                raise ValueError(
                    "A workout session with this session_id already exists."
                )
            if validated["status"] == "in_progress" and connection.execute(
                """
                SELECT 1 FROM workout_sessions
                WHERE user_id = ? AND status = 'in_progress'
                LIMIT 1
                """,
                (cleaned_user_id,),
            ).fetchone() is not None:
                raise ValueError("This user already has an in-progress workout.")
            _insert_session(connection, validated)
    except sqlite3.IntegrityError as exc:
        raise ValueError("The workout session could not be saved safely.") from exc
    return validated


def load_workout_session(
    user_id: str,
    session_id: str,
    *,
    database_path: str | Path = DATABASE_PATH,
) -> WorkoutSession | None:
    """Load one complete session only when it belongs to the requested user."""

    cleaned_user_id = str(user_id).strip()
    cleaned_session_id = str(session_id).strip()
    if not cleaned_user_id or not cleaned_session_id:
        return None
    initialize_database(database_path)
    with database_connection(database_path) as connection:
        return _load_session_with_connection(
            connection, cleaned_user_id, cleaned_session_id
        )


def load_in_progress_workout_session(
    user_id: str,
    *,
    database_path: str | Path = DATABASE_PATH,
) -> WorkoutSession | None:
    """Return the user's sole in-progress session, when present."""

    cleaned_user_id = str(user_id).strip()
    if not cleaned_user_id:
        return None
    initialize_database(database_path)
    with database_connection(database_path) as connection:
        row = connection.execute(
            """
            SELECT session_id FROM workout_sessions
            WHERE user_id = ? AND status = 'in_progress'
            ORDER BY started_at DESC LIMIT 1
            """,
            (cleaned_user_id,),
        ).fetchone()
        if row is None:
            return None
        return _load_session_with_connection(
            connection, cleaned_user_id, row["session_id"]
        )


def list_workout_sessions(
    user_id: str,
    *,
    status: SessionStatus | None = None,
    plan_id: str | None = None,
    limit: int = 20,
    database_path: str | Path = DATABASE_PATH,
) -> list[WorkoutSession]:
    """List a user's sessions newest first with optional safe filters."""

    cleaned_user_id = str(user_id).strip()
    if not cleaned_user_id:
        return []
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= _MAX_LIST_LIMIT:
        raise ValueError(f"limit must be between 1 and {_MAX_LIST_LIMIT}.")
    if status is not None and status not in _VALID_SESSION_STATUSES:
        raise ValueError("Unsupported workout-session status filter.")
    cleaned_plan_id = str(plan_id).strip() if plan_id is not None else None
    if plan_id is not None and not cleaned_plan_id:
        raise ValueError("plan_id must not be empty when provided.")

    initialize_database(database_path)
    clauses = ["user_id = ?"]
    parameters: list[Any] = [cleaned_user_id]
    if status is not None:
        clauses.append("status = ?")
        parameters.append(status)
    if cleaned_plan_id is not None:
        clauses.append("plan_id = ?")
        parameters.append(cleaned_plan_id)
    parameters.append(limit)
    query = (
        "SELECT session_id FROM workout_sessions WHERE "
        + " AND ".join(clauses)
        + " ORDER BY started_at DESC, updated_at DESC, session_id DESC LIMIT ?"
    )
    with database_connection(database_path) as connection:
        rows = connection.execute(query, tuple(parameters)).fetchall()
        return [
            session
            for row in rows
            if (
                session := _load_session_with_connection(
                    connection, cleaned_user_id, row["session_id"]
                )
            ) is not None
        ]


def update_workout_set(
    user_id: str,
    session_id: str,
    exercise_log_id: str,
    set_log_id: str,
    *,
    status: SetLogStatus,
    weight_kg: float | None = None,
    completed_reps: int | None = None,
    actual_rir: int | None = None,
    notes: str = "",
    database_path: str | Path = DATABASE_PATH,
) -> WorkoutSession:
    """Update one owned set and validate the complete session atomically."""

    cleaned_user_id = _require_text(user_id, "user_id")
    cleaned_session_id = _require_text(session_id, "session_id")
    cleaned_exercise_id = _require_text(exercise_log_id, "exercise_log_id")
    cleaned_set_id = _require_text(set_log_id, "set_log_id")
    if status not in _VALID_SET_STATUSES:
        raise ValueError("Unsupported workout-set status.")

    initialize_database(database_path)
    with database_connection(database_path) as connection:
        current = _load_session_with_connection(
            connection, cleaned_user_id, cleaned_session_id
        )
        if current is None:
            raise ValueError("The workout session was not found for this user.")
        if current["status"] != "in_progress":
            raise ValueError("A finished workout session cannot be changed.")

        candidate = copy.deepcopy(current)
        selected: dict[str, Any] | None = None
        for exercise in candidate["exercises"]:
            if exercise["exercise_log_id"] != cleaned_exercise_id:
                continue
            for set_log in exercise["sets"]:
                if set_log["set_log_id"] == cleaned_set_id:
                    selected = set_log
                    break
            break
        if selected is None:
            raise ValueError("The requested set was not found in this workout.")

        timestamp = utc_timestamp()
        selected["status"] = status
        selected["notes"] = notes
        selected["updated_at"] = timestamp
        if status == "pending":
            selected["weight_kg"] = weight_kg
            selected["completed_reps"] = None
            selected["actual_rir"] = None
            selected["completed_at"] = None
        elif status == "completed":
            selected["weight_kg"] = weight_kg
            selected["completed_reps"] = completed_reps
            selected["actual_rir"] = actual_rir
            selected["completed_at"] = timestamp
        else:
            if any(value is not None for value in (weight_kg, completed_reps, actual_rir)):
                raise ValueError("A skipped set cannot contain performance data.")
            selected["weight_kg"] = None
            selected["completed_reps"] = None
            selected["actual_rir"] = None
            selected["completed_at"] = timestamp
        candidate["updated_at"] = timestamp
        validated = validate_workout_session(candidate)

        connection.execute(
            """
            UPDATE workout_set_logs
            SET status = ?, weight_kg = ?, completed_reps = ?,
                actual_rir = ?, notes = ?, completed_at = ?, updated_at = ?
            WHERE set_log_id = ? AND exercise_log_id = ?
            """,
            (
                selected["status"], selected["weight_kg"],
                selected["completed_reps"], selected["actual_rir"],
                selected["notes"], selected["completed_at"],
                selected["updated_at"], cleaned_set_id, cleaned_exercise_id,
            ),
        )
        connection.execute(
            "UPDATE workout_sessions SET updated_at = ? WHERE session_id = ? AND user_id = ?",
            (validated["updated_at"], cleaned_session_id, cleaned_user_id),
        )
        return validated


def _finish_workout_session(
    user_id: str,
    session_id: str,
    *,
    final_status: SessionStatus,
    notes: str | None,
    database_path: str | Path,
) -> WorkoutSession:
    cleaned_user_id = _require_text(user_id, "user_id")
    cleaned_session_id = _require_text(session_id, "session_id")
    initialize_database(database_path)
    with database_connection(database_path) as connection:
        current = _load_session_with_connection(
            connection, cleaned_user_id, cleaned_session_id
        )
        if current is None:
            raise ValueError("The workout session was not found for this user.")
        if current["status"] != "in_progress":
            raise ValueError("The workout session has already finished.")
        timestamp = utc_timestamp()
        candidate = copy.deepcopy(current)
        candidate["status"] = final_status
        candidate["completed_at"] = timestamp
        candidate["updated_at"] = timestamp
        if notes is not None:
            candidate["notes"] = notes
        validated = validate_workout_session(candidate)
        connection.execute(
            """
            UPDATE workout_sessions
            SET status = ?, completed_at = ?, updated_at = ?, notes = ?
            WHERE session_id = ? AND user_id = ?
            """,
            (
                validated["status"], validated["completed_at"],
                validated["updated_at"], validated["notes"],
                cleaned_session_id, cleaned_user_id,
            ),
        )
        return validated


def complete_workout_session(
    user_id: str,
    session_id: str,
    *,
    notes: str | None = None,
    database_path: str | Path = DATABASE_PATH,
) -> WorkoutSession:
    """Complete an owned session after every set is completed or skipped."""

    return _finish_workout_session(
        user_id, session_id, final_status="completed", notes=notes,
        database_path=database_path,
    )


def cancel_workout_session(
    user_id: str,
    session_id: str,
    *,
    notes: str | None = None,
    database_path: str | Path = DATABASE_PATH,
) -> WorkoutSession:
    """Cancel an owned session while preserving completed-set history."""

    return _finish_workout_session(
        user_id, session_id, final_status="cancelled", notes=notes,
        database_path=database_path,
    )


def workout_session_exists(
    user_id: str,
    session_id: str | None = None,
    *,
    database_path: str | Path = DATABASE_PATH,
) -> bool:
    """Return whether a user owns any session or one specific session."""

    cleaned_user_id = str(user_id).strip()
    if not cleaned_user_id:
        return False
    cleaned_session_id = str(session_id).strip() if session_id is not None else None
    if session_id is not None and not cleaned_session_id:
        return False
    initialize_database(database_path)
    with database_connection(database_path) as connection:
        if cleaned_session_id is None:
            row = connection.execute(
                "SELECT 1 FROM workout_sessions WHERE user_id = ? LIMIT 1",
                (cleaned_user_id,),
            ).fetchone()
        else:
            row = connection.execute(
                """
                SELECT 1 FROM workout_sessions
                WHERE user_id = ? AND session_id = ? LIMIT 1
                """,
                (cleaned_user_id, cleaned_session_id),
            ).fetchone()
    return row is not None


__all__ = [
    "cancel_workout_session",
    "complete_workout_session",
    "list_workout_sessions",
    "load_in_progress_workout_session",
    "load_workout_session",
    "save_workout_session",
    "update_workout_set",
    "workout_session_exists",
]
