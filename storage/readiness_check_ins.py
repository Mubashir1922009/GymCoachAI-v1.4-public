"""SQLite persistence for daily readiness check-ins."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from config.settings import DATABASE_PATH
from core.readiness import (
    ReadinessCheckIn,
    ReadinessValidationError,
    validate_readiness_check_in,
)
from storage.database import database_connection, initialize_database


def _require_text(value: Any, field: str) -> str:
    cleaned = str(value).strip()
    if not cleaned:
        raise ValueError(f"A non-empty {field} is required.")
    return cleaned


def _encode_recommendation(value: dict[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _decode_recommendation(value: Any) -> dict[str, Any]:
    if not isinstance(value, str):
        raise ValueError("Stored readiness data is invalid.")
    try:
        decoded = json.loads(value)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("Stored readiness data is invalid.") from exc
    if not isinstance(decoded, dict):
        raise ValueError("Stored readiness data is invalid.")
    return decoded


def _row_to_check_in(row: sqlite3.Row) -> ReadinessCheckIn:
    candidate: dict[str, Any] = {
        "check_in_id": row["check_in_id"],
        "user_id": row["user_id"],
        "checked_at": row["checked_at"],
        "sleep_quality": row["sleep_quality"],
        "energy_level": row["energy_level"],
        "soreness_level": row["soreness_level"],
        "stress_level": row["stress_level"],
        "available_minutes": row["available_minutes"],
        "has_pain_or_illness": bool(row["has_pain_or_illness"]),
        "notes": row["notes"],
        "planned_session_minutes": row["planned_session_minutes"],
        "recommendation": _decode_recommendation(row["recommendation_json"]),
    }
    try:
        return validate_readiness_check_in(candidate)
    except ReadinessValidationError as exc:
        raise ValueError("Stored readiness data is invalid.") from exc


def save_readiness_check_in(
    user_id: str,
    check_in: ReadinessCheckIn,
    *,
    database_path: str | Path = DATABASE_PATH,
) -> ReadinessCheckIn:
    """Validate and save one immutable readiness snapshot."""

    cleaned_user_id = _require_text(user_id, "user_id")
    validated = validate_readiness_check_in(check_in)
    if validated["user_id"] != cleaned_user_id:
        raise ValueError("The readiness check-in does not belong to this user.")

    initialize_database(database_path)
    try:
        with database_connection(database_path) as connection:
            connection.execute(
                """
                INSERT INTO readiness_check_ins (
                    check_in_id, user_id, checked_at,
                    sleep_quality, energy_level, soreness_level,
                    stress_level, available_minutes,
                    has_pain_or_illness, notes,
                    planned_session_minutes, recommendation_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    validated["check_in_id"],
                    validated["user_id"],
                    validated["checked_at"],
                    validated["sleep_quality"],
                    validated["energy_level"],
                    validated["soreness_level"],
                    validated["stress_level"],
                    validated["available_minutes"],
                    int(validated["has_pain_or_illness"]),
                    validated["notes"],
                    validated["planned_session_minutes"],
                    _encode_recommendation(validated["recommendation"]),
                ),
            )
    except sqlite3.IntegrityError as exc:
        raise ValueError(
            "A readiness check-in with this check_in_id already exists."
        ) from exc
    return validated


def load_readiness_check_in(
    user_id: str,
    check_in_id: str,
    *,
    database_path: str | Path = DATABASE_PATH,
) -> ReadinessCheckIn | None:
    """Load one check-in only when it belongs to the requested user."""

    cleaned_user_id = str(user_id).strip()
    cleaned_check_in_id = str(check_in_id).strip()
    if not cleaned_user_id or not cleaned_check_in_id:
        return None
    initialize_database(database_path)
    with database_connection(database_path) as connection:
        row = connection.execute(
            """
            SELECT * FROM readiness_check_ins
            WHERE user_id = ? AND check_in_id = ?
            """,
            (cleaned_user_id, cleaned_check_in_id),
        ).fetchone()
    return None if row is None else _row_to_check_in(row)


def load_latest_readiness_check_in(
    user_id: str,
    *,
    database_path: str | Path = DATABASE_PATH,
) -> ReadinessCheckIn | None:
    """Return the newest readiness check-in for a user."""

    cleaned_user_id = str(user_id).strip()
    if not cleaned_user_id:
        return None
    initialize_database(database_path)
    with database_connection(database_path) as connection:
        row = connection.execute(
            """
            SELECT * FROM readiness_check_ins
            WHERE user_id = ?
            ORDER BY checked_at DESC, rowid DESC
            LIMIT 1
            """,
            (cleaned_user_id,),
        ).fetchone()
    return None if row is None else _row_to_check_in(row)


def list_readiness_check_ins(
    user_id: str,
    *,
    limit: int = 20,
    database_path: str | Path = DATABASE_PATH,
) -> list[ReadinessCheckIn]:
    """List a user's readiness history newest first."""

    cleaned_user_id = str(user_id).strip()
    if not cleaned_user_id:
        return []
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be an integer between 1 and 100.")
    initialize_database(database_path)
    with database_connection(database_path) as connection:
        rows = connection.execute(
            """
            SELECT * FROM readiness_check_ins
            WHERE user_id = ?
            ORDER BY checked_at DESC, rowid DESC
            LIMIT ?
            """,
            (cleaned_user_id, limit),
        ).fetchall()
    return [_row_to_check_in(row) for row in rows]


def readiness_check_in_exists(
    user_id: str,
    check_in_id: str,
    *,
    database_path: str | Path = DATABASE_PATH,
) -> bool:
    """Return whether a user owns the selected readiness check-in."""

    cleaned_user_id = str(user_id).strip()
    cleaned_check_in_id = str(check_in_id).strip()
    if not cleaned_user_id or not cleaned_check_in_id:
        return False
    initialize_database(database_path)
    with database_connection(database_path) as connection:
        row = connection.execute(
            """
            SELECT 1 FROM readiness_check_ins
            WHERE user_id = ? AND check_in_id = ?
            """,
            (cleaned_user_id, cleaned_check_in_id),
        ).fetchone()
    return row is not None


__all__ = [
    "list_readiness_check_ins",
    "load_latest_readiness_check_in",
    "load_readiness_check_in",
    "readiness_check_in_exists",
    "save_readiness_check_in",
]
