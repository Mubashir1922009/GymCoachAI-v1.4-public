"""Typed workout-session snapshots and deterministic validation.

Workout sessions are created locally from a validated workout-plan day. They
store only the plan details needed to understand historical performance, so a
completed session remains meaningful even when the active plan later changes
or is deleted.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from typing import Any, Literal, TypedDict
from uuid import UUID, uuid4

from core.workout_plan import WorkoutPlan, validate_workout_plan


SetLogStatus = Literal["pending", "completed", "skipped"]
SessionStatus = Literal["in_progress", "completed", "cancelled"]


class WorkoutSetLog(TypedDict):
    """One planned set and its optional recorded performance."""

    set_log_id: str
    set_number: int
    target_rep_min: int
    target_rep_max: int
    target_rir: int
    status: SetLogStatus
    weight_kg: float | None
    completed_reps: int | None
    actual_rir: int | None
    notes: str
    completed_at: str | None
    updated_at: str


class WorkoutExerciseLog(TypedDict):
    """A historical snapshot of one prescribed exercise."""

    exercise_log_id: str
    exercise_order: int
    exercise_name: str
    movement_pattern: str
    equipment: list[str]
    planned_sets: int
    rep_min: int
    rep_max: int
    target_rir: int
    rest_seconds: int
    substitutions: list[str]
    sets: list[WorkoutSetLog]


class WorkoutSession(TypedDict):
    """A complete workout session created from one workout-plan day."""

    session_id: str
    user_id: str
    plan_id: str
    plan_title: str
    workout_day_number: int
    workout_day_name: str
    status: SessionStatus
    started_at: str
    updated_at: str
    completed_at: str | None
    notes: str
    exercises: list[WorkoutExerciseLog]


class WorkoutSessionValidationError(ValueError):
    """Raised when workout-session content is malformed or inconsistent."""


_SET_FIELDS = {
    "set_log_id",
    "set_number",
    "target_rep_min",
    "target_rep_max",
    "target_rir",
    "status",
    "weight_kg",
    "completed_reps",
    "actual_rir",
    "notes",
    "completed_at",
    "updated_at",
}

_EXERCISE_FIELDS = {
    "exercise_log_id",
    "exercise_order",
    "exercise_name",
    "movement_pattern",
    "equipment",
    "planned_sets",
    "rep_min",
    "rep_max",
    "target_rir",
    "rest_seconds",
    "substitutions",
    "sets",
}

_SESSION_FIELDS = {
    "session_id",
    "user_id",
    "plan_id",
    "plan_title",
    "workout_day_number",
    "workout_day_name",
    "status",
    "started_at",
    "updated_at",
    "completed_at",
    "notes",
    "exercises",
}

_SET_STATUSES = {"pending", "completed", "skipped"}
_SESSION_STATUSES = {"in_progress", "completed", "cancelled"}

_MAX_SESSION_EXERCISES = 12
_MAX_SETS_PER_EXERCISE = 6
_MAX_TARGET_REPETITIONS = 50
_MAX_COMPLETED_REPETITIONS = 500
_MAX_WEIGHT_KG = 2_000.0
_MAX_NOTE_LENGTH = 2_000


def _mapping(value: Any, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise WorkoutSessionValidationError(f"{context} must be an object.")
    return value


def _require_fields(
    value: dict[str, Any],
    required: set[str],
    context: str,
) -> None:
    missing = sorted(required.difference(value))
    if missing:
        raise WorkoutSessionValidationError(
            f"{context} is missing required field(s): {', '.join(missing)}."
        )
    unexpected = sorted(set(value).difference(required))
    if unexpected:
        raise WorkoutSessionValidationError(
            f"{context} contains unsupported field(s)."
        )


def _text(
    value: Any,
    field: str,
    *,
    maximum_length: int,
    allow_empty: bool = False,
) -> str:
    if not isinstance(value, str):
        raise WorkoutSessionValidationError(f"{field} must be a string.")
    cleaned = value.strip()
    if not cleaned and not allow_empty:
        raise WorkoutSessionValidationError(f"{field} must not be empty.")
    if len(cleaned) > maximum_length:
        raise WorkoutSessionValidationError(f"{field} is too long.")
    return cleaned


def _integer(
    value: Any,
    field: str,
    *,
    minimum: int,
    maximum: int,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise WorkoutSessionValidationError(f"{field} must be an integer.")
    if not minimum <= value <= maximum:
        raise WorkoutSessionValidationError(
            f"{field} must be between {minimum} and {maximum}."
        )
    return value


def _optional_integer(
    value: Any,
    field: str,
    *,
    minimum: int,
    maximum: int,
) -> int | None:
    if value is None:
        return None
    return _integer(value, field, minimum=minimum, maximum=maximum)


def _optional_weight(value: Any, field: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WorkoutSessionValidationError(
            f"{field} must be a number or null."
        )
    converted = float(value)
    if not math.isfinite(converted):
        raise WorkoutSessionValidationError(f"{field} must be finite.")
    if not 0 <= converted <= _MAX_WEIGHT_KG:
        raise WorkoutSessionValidationError(
            f"{field} must be between 0 and {_MAX_WEIGHT_KG:g}."
        )
    return converted


def _uuid(value: Any, field: str) -> str:
    cleaned = _text(value, field, maximum_length=64)
    try:
        parsed = UUID(cleaned)
    except (ValueError, AttributeError) as exc:
        raise WorkoutSessionValidationError(
            f"{field} must be a valid UUID."
        ) from exc
    return str(parsed)


def _iso_timestamp(value: Any, field: str) -> str:
    cleaned = _text(value, field, maximum_length=64)
    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise WorkoutSessionValidationError(
            f"{field} must be a valid ISO-8601 timestamp."
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise WorkoutSessionValidationError(
            f"{field} must include a timezone offset."
        )
    if parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise WorkoutSessionValidationError(
            f"{field} must use the UTC timezone."
        )
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


def _optional_timestamp(value: Any, field: str) -> str | None:
    if value is None:
        return None
    return _iso_timestamp(value, field)


def _new_timestamp(timestamp: str | datetime | None) -> str:
    if timestamp is None:
        parsed = datetime.now(timezone.utc)
    elif isinstance(timestamp, datetime):
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise WorkoutSessionValidationError(
                "timestamp must include a timezone offset."
            )
        parsed = timestamp
    elif isinstance(timestamp, str):
        parsed = datetime.fromisoformat(_iso_timestamp(timestamp, "timestamp"))
    else:
        raise WorkoutSessionValidationError(
            "timestamp must be an ISO-8601 string or datetime."
        )
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


def _text_list(
    value: Any,
    field: str,
    *,
    minimum_items: int = 0,
    maximum_items: int,
    maximum_item_length: int = 200,
) -> list[str]:
    if not isinstance(value, list):
        raise WorkoutSessionValidationError(f"{field} must be a list.")
    if not minimum_items <= len(value) <= maximum_items:
        raise WorkoutSessionValidationError(
            f"{field} must contain between {minimum_items} and "
            f"{maximum_items} items."
        )
    return [
        _text(
            item,
            f"{field} item {index}",
            maximum_length=maximum_item_length,
        )
        for index, item in enumerate(value, start=1)
    ]


def _validate_set_log(raw: Any, *, set_index: int) -> WorkoutSetLog:
    value = _mapping(raw, f"Set log {set_index}")
    _require_fields(value, _SET_FIELDS, f"Set log {set_index}")

    status = _text(
        value["status"],
        f"Set log {set_index} status",
        maximum_length=20,
    )
    if status not in _SET_STATUSES:
        raise WorkoutSessionValidationError(
            f"Set log {set_index} status is unsupported."
        )

    target_rep_min = _integer(
        value["target_rep_min"],
        f"Set log {set_index} target_rep_min",
        minimum=1,
        maximum=_MAX_TARGET_REPETITIONS,
    )
    target_rep_max = _integer(
        value["target_rep_max"],
        f"Set log {set_index} target_rep_max",
        minimum=1,
        maximum=_MAX_TARGET_REPETITIONS,
    )
    if target_rep_min > target_rep_max:
        raise WorkoutSessionValidationError(
            f"Set log {set_index} target repetition range is invalid."
        )

    completed_reps = _optional_integer(
        value["completed_reps"],
        f"Set log {set_index} completed_reps",
        minimum=1,
        maximum=_MAX_COMPLETED_REPETITIONS,
    )
    actual_rir = _optional_integer(
        value["actual_rir"],
        f"Set log {set_index} actual_rir",
        minimum=0,
        maximum=10,
    )
    completed_at = _optional_timestamp(
        value["completed_at"],
        f"Set log {set_index} completed_at",
    )
    updated_at = _iso_timestamp(
        value["updated_at"],
        f"Set log {set_index} updated_at",
    )
    if (
        completed_at is not None
        and datetime.fromisoformat(updated_at)
        < datetime.fromisoformat(completed_at)
    ):
        raise WorkoutSessionValidationError(
            f"Set log {set_index} updated_at must not be earlier "
            "than completed_at."
        )
    weight_kg = _optional_weight(
        value["weight_kg"],
        f"Set log {set_index} weight_kg",
    )

    if status == "pending":
        if completed_reps is not None or actual_rir is not None:
            raise WorkoutSessionValidationError(
                f"Pending set log {set_index} must not contain completed performance."
            )
        if completed_at is not None:
            raise WorkoutSessionValidationError(
                f"Pending set log {set_index} must not contain a completion timestamp."
            )
    elif status == "completed":
        if completed_reps is None:
            raise WorkoutSessionValidationError(
                f"Completed set log {set_index} must contain completed_reps."
            )
        if completed_at is None:
            raise WorkoutSessionValidationError(
                f"Completed set log {set_index} must contain completed_at."
            )
    else:  # skipped
        if (
            weight_kg is not None
            or completed_reps is not None
            or actual_rir is not None
        ):
            raise WorkoutSessionValidationError(
                f"Skipped set log {set_index} must not contain performance data."
            )
        if completed_at is None:
            raise WorkoutSessionValidationError(
                f"Skipped set log {set_index} must contain completed_at."
            )

    return {
        "set_log_id": _uuid(
            value["set_log_id"],
            f"Set log {set_index} set_log_id",
        ),
        "set_number": _integer(
            value["set_number"],
            f"Set log {set_index} set_number",
            minimum=1,
            maximum=_MAX_SETS_PER_EXERCISE,
        ),
        "target_rep_min": target_rep_min,
        "target_rep_max": target_rep_max,
        "target_rir": _integer(
            value["target_rir"],
            f"Set log {set_index} target_rir",
            minimum=0,
            maximum=5,
        ),
        "status": status,  # type: ignore[typeddict-item]
        "weight_kg": weight_kg,
        "completed_reps": completed_reps,
        "actual_rir": actual_rir,
        "notes": _text(
            value["notes"],
            f"Set log {set_index} notes",
            maximum_length=_MAX_NOTE_LENGTH,
            allow_empty=True,
        ),
        "completed_at": completed_at,
        "updated_at": updated_at,
    }


def _validate_exercise_log(
    raw: Any,
    *,
    exercise_index: int,
) -> WorkoutExerciseLog:
    value = _mapping(raw, f"Exercise log {exercise_index}")
    _require_fields(value, _EXERCISE_FIELDS, f"Exercise log {exercise_index}")

    planned_sets = _integer(
        value["planned_sets"],
        f"Exercise log {exercise_index} planned_sets",
        minimum=1,
        maximum=_MAX_SETS_PER_EXERCISE,
    )
    rep_min = _integer(
        value["rep_min"],
        f"Exercise log {exercise_index} rep_min",
        minimum=1,
        maximum=_MAX_TARGET_REPETITIONS,
    )
    rep_max = _integer(
        value["rep_max"],
        f"Exercise log {exercise_index} rep_max",
        minimum=1,
        maximum=_MAX_TARGET_REPETITIONS,
    )
    if rep_min > rep_max:
        raise WorkoutSessionValidationError(
            f"Exercise log {exercise_index} repetition range is invalid."
        )
    target_rir = _integer(
        value["target_rir"],
        f"Exercise log {exercise_index} target_rir",
        minimum=0,
        maximum=5,
    )

    raw_sets = value["sets"]
    if not isinstance(raw_sets, list):
        raise WorkoutSessionValidationError(
            f"Exercise log {exercise_index} sets must be a list."
        )
    if len(raw_sets) != planned_sets:
        raise WorkoutSessionValidationError(
            f"Exercise log {exercise_index} planned_sets must match its set logs."
        )
    sets = [
        _validate_set_log(item, set_index=index)
        for index, item in enumerate(raw_sets, start=1)
    ]
    if [item["set_number"] for item in sets] != list(
        range(1, planned_sets + 1)
    ):
        raise WorkoutSessionValidationError(
            f"Exercise log {exercise_index} set numbers must start at 1 "
            "and remain consecutive."
        )

    set_ids: set[str] = set()
    for set_log in sets:
        if set_log["set_log_id"] in set_ids:
            raise WorkoutSessionValidationError(
                f"Exercise log {exercise_index} contains duplicate set IDs."
            )
        set_ids.add(set_log["set_log_id"])
        if (
            set_log["target_rep_min"] != rep_min
            or set_log["target_rep_max"] != rep_max
        ):
            raise WorkoutSessionValidationError(
                f"Exercise log {exercise_index} set targets do not match "
                "the exercise repetition range."
            )
        if set_log["target_rir"] != target_rir:
            raise WorkoutSessionValidationError(
                f"Exercise log {exercise_index} set targets do not match "
                "the exercise target RIR."
            )

    return {
        "exercise_log_id": _uuid(
            value["exercise_log_id"],
            f"Exercise log {exercise_index} exercise_log_id",
        ),
        "exercise_order": _integer(
            value["exercise_order"],
            f"Exercise log {exercise_index} exercise_order",
            minimum=1,
            maximum=_MAX_SESSION_EXERCISES,
        ),
        "exercise_name": _text(
            value["exercise_name"],
            f"Exercise log {exercise_index} exercise_name",
            maximum_length=160,
        ),
        "movement_pattern": _text(
            value["movement_pattern"],
            f"Exercise log {exercise_index} movement_pattern",
            maximum_length=160,
        ),
        "equipment": _text_list(
            value["equipment"],
            f"Exercise log {exercise_index} equipment",
            minimum_items=1,
            maximum_items=12,
            maximum_item_length=100,
        ),
        "planned_sets": planned_sets,
        "rep_min": rep_min,
        "rep_max": rep_max,
        "target_rir": target_rir,
        "rest_seconds": _integer(
            value["rest_seconds"],
            f"Exercise log {exercise_index} rest_seconds",
            minimum=30,
            maximum=300,
        ),
        "substitutions": _text_list(
            value["substitutions"],
            f"Exercise log {exercise_index} substitutions",
            maximum_items=20,
            maximum_item_length=200,
        ),
        "sets": sets,
    }


def validate_workout_session(session: dict[str, Any]) -> WorkoutSession:
    """Validate and return a fresh, trimmed workout-session dictionary."""

    value = _mapping(session, "Workout session")
    _require_fields(value, _SESSION_FIELDS, "Workout session")

    status = _text(value["status"], "status", maximum_length=20)
    if status not in _SESSION_STATUSES:
        raise WorkoutSessionValidationError("Workout session status is unsupported.")

    started_at = _iso_timestamp(value["started_at"], "started_at")
    updated_at = _iso_timestamp(value["updated_at"], "updated_at")
    completed_at = _optional_timestamp(value["completed_at"], "completed_at")

    started_dt = datetime.fromisoformat(started_at)
    updated_dt = datetime.fromisoformat(updated_at)
    if updated_dt < started_dt:
        raise WorkoutSessionValidationError(
            "updated_at must not be earlier than started_at."
        )

    if status == "in_progress":
        if completed_at is not None:
            raise WorkoutSessionValidationError(
                "An in-progress workout session must not contain completed_at."
            )
    else:
        if completed_at is None:
            raise WorkoutSessionValidationError(
                "A completed or cancelled workout session must contain completed_at."
            )
        completed_dt = datetime.fromisoformat(completed_at)
        if completed_dt < started_dt:
            raise WorkoutSessionValidationError(
                "completed_at must not be earlier than started_at."
            )
        if updated_dt < completed_dt:
            raise WorkoutSessionValidationError(
                "updated_at must not be earlier than completed_at."
            )

    raw_exercises = value["exercises"]
    if not isinstance(raw_exercises, list):
        raise WorkoutSessionValidationError("exercises must be a list.")
    if not 1 <= len(raw_exercises) <= _MAX_SESSION_EXERCISES:
        raise WorkoutSessionValidationError(
            f"exercises must contain between 1 and {_MAX_SESSION_EXERCISES} items."
        )
    exercises = [
        _validate_exercise_log(item, exercise_index=index)
        for index, item in enumerate(raw_exercises, start=1)
    ]
    if [item["exercise_order"] for item in exercises] != list(
        range(1, len(exercises) + 1)
    ):
        raise WorkoutSessionValidationError(
            "Exercise order must start at 1 and remain consecutive."
        )

    exercise_ids: set[str] = set()
    set_ids: set[str] = set()
    pending_sets = 0
    latest_set_update = started_dt
    for exercise in exercises:
        if exercise["exercise_log_id"] in exercise_ids:
            raise WorkoutSessionValidationError(
                "Workout session contains duplicate exercise IDs."
            )
        exercise_ids.add(exercise["exercise_log_id"])
        for set_log in exercise["sets"]:
            if set_log["set_log_id"] in set_ids:
                raise WorkoutSessionValidationError(
                    "Workout session contains duplicate set IDs."
                )
            set_ids.add(set_log["set_log_id"])
            if set_log["status"] == "pending":
                pending_sets += 1
            set_updated = datetime.fromisoformat(set_log["updated_at"])
            if set_updated < started_dt:
                raise WorkoutSessionValidationError(
                    "Set updated_at must not be earlier than session started_at."
                )
            latest_set_update = max(latest_set_update, set_updated)

    if updated_dt < latest_set_update:
        raise WorkoutSessionValidationError(
            "Session updated_at must not be earlier than a set updated_at."
        )
    if status == "completed" and pending_sets:
        raise WorkoutSessionValidationError(
            "A completed workout session cannot contain pending sets."
        )

    return {
        "session_id": _uuid(value["session_id"], "session_id"),
        "user_id": _text(value["user_id"], "user_id", maximum_length=200),
        "plan_id": _text(value["plan_id"], "plan_id", maximum_length=200),
        "plan_title": _text(
            value["plan_title"],
            "plan_title",
            maximum_length=200,
        ),
        "workout_day_number": _integer(
            value["workout_day_number"],
            "workout_day_number",
            minimum=1,
            maximum=366,
        ),
        "workout_day_name": _text(
            value["workout_day_name"],
            "workout_day_name",
            maximum_length=160,
        ),
        "status": status,  # type: ignore[typeddict-item]
        "started_at": started_at,
        "updated_at": updated_at,
        "completed_at": completed_at,
        "notes": _text(
            value["notes"],
            "notes",
            maximum_length=_MAX_NOTE_LENGTH,
            allow_empty=True,
        ),
        "exercises": exercises,
    }


def build_workout_session_from_plan(
    plan: dict[str, Any],
    workout_day_number: int,
    *,
    session_id: str | None = None,
    timestamp: str | datetime | None = None,
) -> WorkoutSession:
    """Create an unsaved in-progress session from one validated plan day."""

    validated_plan: WorkoutPlan = validate_workout_plan(plan)
    requested_day = _integer(
        workout_day_number,
        "workout_day_number",
        minimum=1,
        maximum=366,
    )
    day = next(
        (
            item
            for item in validated_plan["days"]
            if item["day_number"] == requested_day
        ),
        None,
    )
    if day is None:
        raise WorkoutSessionValidationError(
            "The requested workout day does not exist in the plan."
        )

    trusted_timestamp = _new_timestamp(timestamp)
    exercises: list[WorkoutExerciseLog] = []
    for exercise in day["exercises"]:
        set_logs: list[WorkoutSetLog] = []
        for set_number in range(1, exercise["sets"] + 1):
            set_logs.append(
                {
                    "set_log_id": str(uuid4()),
                    "set_number": set_number,
                    "target_rep_min": exercise["rep_min"],
                    "target_rep_max": exercise["rep_max"],
                    "target_rir": exercise["target_rir"],
                    "status": "pending",
                    "weight_kg": None,
                    "completed_reps": None,
                    "actual_rir": None,
                    "notes": "",
                    "completed_at": None,
                    "updated_at": trusted_timestamp,
                }
            )
        exercises.append(
            {
                "exercise_log_id": str(uuid4()),
                "exercise_order": exercise["order"],
                "exercise_name": exercise["name"],
                "movement_pattern": exercise["movement_pattern"],
                "equipment": list(exercise["equipment"]),
                "planned_sets": exercise["sets"],
                "rep_min": exercise["rep_min"],
                "rep_max": exercise["rep_max"],
                "target_rir": exercise["target_rir"],
                "rest_seconds": exercise["rest_seconds"],
                "substitutions": list(exercise["substitutions"]),
                "sets": set_logs,
            }
        )

    candidate: dict[str, Any] = {
        "session_id": session_id or str(uuid4()),
        "user_id": validated_plan["user_id"],
        "plan_id": validated_plan["plan_id"],
        "plan_title": validated_plan["title"],
        "workout_day_number": day["day_number"],
        "workout_day_name": day["name"],
        "status": "in_progress",
        "started_at": trusted_timestamp,
        "updated_at": trusted_timestamp,
        "completed_at": None,
        "notes": "",
        "exercises": exercises,
    }
    return validate_workout_session(candidate)


def workout_session_to_json(session: dict[str, Any]) -> str:
    """Serialize a structurally validated workout session."""

    validated = validate_workout_session(session)
    try:
        return json.dumps(
            validated,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise WorkoutSessionValidationError(
            "Workout session could not be serialized."
        ) from exc


def workout_session_from_json(payload: str) -> WorkoutSession:
    """Parse and validate serialized session JSON without echoing it."""

    if not isinstance(payload, str):
        raise WorkoutSessionValidationError(
            "Workout session JSON must be a string."
        )
    try:
        decoded = json.loads(payload)
    except (json.JSONDecodeError, TypeError) as exc:
        raise WorkoutSessionValidationError(
            "Workout session JSON is invalid."
        ) from exc
    return validate_workout_session(_mapping(decoded, "Workout session JSON"))


def workout_session_summary(session: dict[str, Any] | None) -> str:
    """Return compact session context without internal identifiers or raw JSON."""

    if session is None:
        return ""
    validated = validate_workout_session(session)
    total_sets = sum(
        len(exercise["sets"]) for exercise in validated["exercises"]
    )
    completed_sets = sum(
        1
        for exercise in validated["exercises"]
        for set_log in exercise["sets"]
        if set_log["status"] == "completed"
    )
    skipped_sets = sum(
        1
        for exercise in validated["exercises"]
        for set_log in exercise["sets"]
        if set_log["status"] == "skipped"
    )
    exercise_names = ", ".join(
        exercise["exercise_name"] for exercise in validated["exercises"]
    )
    lines = [
        (
            f"Workout session: {validated['plan_title']} — "
            f"Day {validated['workout_day_number']}: "
            f"{validated['workout_day_name']}"
        ),
        f"Status: {validated['status']}",
        (
            f"Set progress: {completed_sets} completed, "
            f"{skipped_sets} skipped, {total_sets} total"
        ),
        f"Exercises: {exercise_names}",
    ]
    if validated["notes"]:
        lines.append(f"Session notes: {validated['notes']}")
    return "\n".join(lines)[:2_000]
