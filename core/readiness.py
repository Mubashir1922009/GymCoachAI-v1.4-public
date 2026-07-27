"""Deterministic daily-readiness check-ins and adaptive session guidance.

The readiness engine uses a small, transparent rule set. It does not diagnose
injury or illness and it never edits a saved workout plan. The output is a
single-session suggestion that the user may review before training.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, TypedDict
from uuid import UUID, uuid4


ReadinessAction = Literal[
    "train_as_planned",
    "reduce_volume",
    "light_session",
    "recovery_day",
]


class AdaptiveWorkoutRecommendation(TypedDict):
    """A conservative suggestion for one upcoming workout."""

    action: ReadinessAction
    title: str
    summary: str
    recommended_minutes: int
    volume_scale: float
    rir_adjustment: int
    reasons: list[str]
    safety_note: str


class ReadinessCheckIn(TypedDict):
    """A validated readiness snapshot and its recommendation."""

    check_in_id: str
    user_id: str
    checked_at: str
    sleep_quality: int
    energy_level: int
    soreness_level: int
    stress_level: int
    available_minutes: int
    has_pain_or_illness: bool
    notes: str
    planned_session_minutes: int
    recommendation: AdaptiveWorkoutRecommendation


class ReadinessValidationError(ValueError):
    """Raised when readiness data is malformed or inconsistent."""


_RECOMMENDATION_FIELDS = {
    "action",
    "title",
    "summary",
    "recommended_minutes",
    "volume_scale",
    "rir_adjustment",
    "reasons",
    "safety_note",
}

_CHECK_IN_FIELDS = {
    "check_in_id",
    "user_id",
    "checked_at",
    "sleep_quality",
    "energy_level",
    "soreness_level",
    "stress_level",
    "available_minutes",
    "has_pain_or_illness",
    "notes",
    "planned_session_minutes",
    "recommendation",
}

_VALID_ACTIONS = {
    "train_as_planned",
    "reduce_volume",
    "light_session",
    "recovery_day",
}

_MAX_NOTES_LENGTH = 1_000
_MAX_REASON_COUNT = 6


def _mapping(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ReadinessValidationError(f"{field} must be an object.")
    return value


def _require_fields(
    value: dict[str, Any],
    required: set[str],
    field: str,
) -> None:
    missing = sorted(required.difference(value))
    if missing:
        raise ReadinessValidationError(
            f"{field} is missing required field(s): {', '.join(missing)}."
        )
    unexpected = sorted(set(value).difference(required))
    if unexpected:
        raise ReadinessValidationError(
            f"{field} contains unsupported field(s)."
        )


def _text(
    value: Any,
    field: str,
    *,
    maximum_length: int,
    allow_empty: bool = False,
) -> str:
    if not isinstance(value, str):
        raise ReadinessValidationError(f"{field} must be a string.")
    cleaned = value.strip()
    if not cleaned and not allow_empty:
        raise ReadinessValidationError(f"{field} must not be empty.")
    if len(cleaned) > maximum_length:
        raise ReadinessValidationError(f"{field} is too long.")
    return cleaned


def _integer(
    value: Any,
    field: str,
    *,
    minimum: int,
    maximum: int,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ReadinessValidationError(f"{field} must be an integer.")
    if not minimum <= value <= maximum:
        raise ReadinessValidationError(
            f"{field} must be between {minimum} and {maximum}."
        )
    return value


def _number(
    value: Any,
    field: str,
    *,
    minimum: float,
    maximum: float,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ReadinessValidationError(f"{field} must be a number.")
    converted = float(value)
    if not minimum <= converted <= maximum:
        raise ReadinessValidationError(
            f"{field} must be between {minimum:g} and {maximum:g}."
        )
    return converted


def _uuid(value: Any, field: str) -> str:
    cleaned = _text(value, field, maximum_length=64)
    try:
        parsed = UUID(cleaned)
    except (ValueError, AttributeError) as exc:
        raise ReadinessValidationError(
            f"{field} must be a valid UUID."
        ) from exc
    return str(parsed)


def _utc_timestamp(value: Any, field: str) -> str:
    cleaned = _text(value, field, maximum_length=64)
    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ReadinessValidationError(
            f"{field} must be a valid ISO-8601 timestamp."
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ReadinessValidationError(
            f"{field} must include a timezone offset."
        )
    if parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ReadinessValidationError(
            f"{field} must use the UTC timezone."
        )
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


def _new_timestamp(value: str | datetime | None) -> str:
    if value is None:
        parsed = datetime.now(timezone.utc)
    elif isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        return _utc_timestamp(value, "checked_at")
    else:
        raise ReadinessValidationError(
            "checked_at must be a datetime, timestamp string, or null."
        )
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ReadinessValidationError(
            "checked_at must include a timezone offset."
        )
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


def _reason_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        raise ReadinessValidationError("recommendation.reasons must be a list.")
    if not 1 <= len(value) <= _MAX_REASON_COUNT:
        raise ReadinessValidationError(
            "recommendation.reasons must contain between 1 and 6 items."
        )
    return [
        _text(
            item,
            f"recommendation.reasons[{index}]",
            maximum_length=200,
        )
        for index, item in enumerate(value)
    ]


def _safe_minutes(
    *,
    available_minutes: int,
    planned_session_minutes: int,
    scale: float,
    minimum: int,
) -> int:
    proposed = round(planned_session_minutes * scale)
    return max(minimum, min(available_minutes, proposed))


def build_adaptive_recommendation(
    *,
    sleep_quality: int,
    energy_level: int,
    soreness_level: int,
    stress_level: int,
    available_minutes: int,
    planned_session_minutes: int,
    has_pain_or_illness: bool = False,
) -> AdaptiveWorkoutRecommendation:
    """Build one transparent, conservative readiness recommendation."""

    sleep = _integer(
        sleep_quality, "sleep_quality", minimum=1, maximum=5
    )
    energy = _integer(
        energy_level, "energy_level", minimum=1, maximum=5
    )
    soreness = _integer(
        soreness_level, "soreness_level", minimum=0, maximum=5
    )
    stress = _integer(
        stress_level, "stress_level", minimum=1, maximum=5
    )
    available = _integer(
        available_minutes, "available_minutes", minimum=10, maximum=180
    )
    planned = _integer(
        planned_session_minutes,
        "planned_session_minutes",
        minimum=15,
        maximum=180,
    )
    if not isinstance(has_pain_or_illness, bool):
        raise ReadinessValidationError(
            "has_pain_or_illness must be true or false."
        )

    reasons: list[str] = []
    if sleep <= 2:
        reasons.append("Sleep quality is below your usual training target.")
    if energy <= 2:
        reasons.append("Energy is low today.")
    if soreness >= 4:
        reasons.append("Muscle soreness is high.")
    if stress >= 4:
        reasons.append("Stress is high today.")
    if available < planned:
        reasons.append("Available time is shorter than the planned session.")

    readiness_score = sleep + energy + (6 - stress) + (5 - soreness)

    if has_pain_or_illness:
        return {
            "action": "recovery_day",
            "title": "Pause training today",
            "summary": (
                "Do not push through new, sharp, or worsening pain or when "
                "you feel unwell. Choose recovery and reassess later."
            ),
            "recommended_minutes": 0,
            "volume_scale": 0.0,
            "rir_adjustment": 0,
            "reasons": [
                "You reported pain or illness that should not be trained through."
            ],
            "safety_note": (
                "Tell a trusted adult and seek qualified medical guidance when "
                "symptoms are severe, worsening, or concerning."
            ),
        }

    if sleep == 1 or energy == 1 or soreness == 5 or readiness_score <= 7:
        if not reasons:
            reasons.append("Overall readiness is very low today.")
        return {
            "action": "recovery_day",
            "title": "Take a recovery day",
            "summary": (
                "Skip hard training today. Prioritise normal meals, hydration, "
                "sleep, and gentle movement that feels comfortable."
            ),
            "recommended_minutes": 0,
            "volume_scale": 0.0,
            "rir_adjustment": 0,
            "reasons": reasons[:_MAX_REASON_COUNT],
            "safety_note": (
                "This is a training recommendation, not a medical diagnosis."
            ),
        }

    if available < 25 or readiness_score <= 10:
        if not reasons:
            reasons.append("Overall readiness is limited today.")
        return {
            "action": "light_session",
            "title": "Use a short, light session",
            "summary": (
                "Complete about half the planned work, keep every set well away "
                "from failure, and stop if readiness gets worse."
            ),
            "recommended_minutes": _safe_minutes(
                available_minutes=available,
                planned_session_minutes=planned,
                scale=0.50,
                minimum=10,
            ),
            "volume_scale": 0.50,
            "rir_adjustment": 2,
            "reasons": reasons[:_MAX_REASON_COUNT],
            "safety_note": (
                "Do not use a light session to train through pain or illness."
            ),
        }

    time_ratio = available / planned
    if readiness_score <= 14 or time_ratio < 0.75:
        if not reasons:
            reasons.append("Readiness is acceptable but not fully recovered.")
        return {
            "action": "reduce_volume",
            "title": "Train with reduced volume",
            "summary": (
                "Keep the main exercises, perform roughly three quarters of the "
                "planned sets, and leave one extra repetition in reserve."
            ),
            "recommended_minutes": _safe_minutes(
                available_minutes=available,
                planned_session_minutes=planned,
                scale=0.75,
                minimum=15,
            ),
            "volume_scale": 0.75,
            "rir_adjustment": 1,
            "reasons": reasons[:_MAX_REASON_COUNT],
            "safety_note": (
                "Stop or change the session if pain, dizziness, or illness appears."
            ),
        }

    if not reasons:
        reasons.append("Sleep, energy, soreness, stress, and time are supportive.")
    return {
        "action": "train_as_planned",
        "title": "Train as planned",
        "summary": (
            "Your readiness supports the scheduled workout. Use the programmed "
            "sets, repetitions, and RIR without adding unplanned extra work."
        ),
        "recommended_minutes": min(available, planned),
        "volume_scale": 1.0,
        "rir_adjustment": 0,
        "reasons": reasons[:_MAX_REASON_COUNT],
        "safety_note": (
            "Readiness can change during training; reduce or stop if needed."
        ),
    }


def validate_recommendation(
    raw_recommendation: Any,
) -> AdaptiveWorkoutRecommendation:
    """Validate and normalize a stored recommendation snapshot."""

    raw = _mapping(raw_recommendation, "recommendation")
    _require_fields(raw, _RECOMMENDATION_FIELDS, "recommendation")
    action = _text(raw["action"], "recommendation.action", maximum_length=40)
    if action not in _VALID_ACTIONS:
        raise ReadinessValidationError(
            "recommendation.action is not supported."
        )
    recommended_minutes = _integer(
        raw["recommended_minutes"],
        "recommendation.recommended_minutes",
        minimum=0,
        maximum=180,
    )
    volume_scale = _number(
        raw["volume_scale"],
        "recommendation.volume_scale",
        minimum=0.0,
        maximum=1.0,
    )
    rir_adjustment = _integer(
        raw["rir_adjustment"],
        "recommendation.rir_adjustment",
        minimum=0,
        maximum=3,
    )
    if action == "recovery_day" and (
        recommended_minutes != 0 or volume_scale != 0.0
    ):
        raise ReadinessValidationError(
            "Recovery-day recommendations must use zero minutes and volume."
        )
    if action != "recovery_day" and recommended_minutes == 0:
        raise ReadinessValidationError(
            "Training recommendations must include session minutes."
        )
    return {
        "action": action,  # type: ignore[typeddict-item]
        "title": _text(
            raw["title"], "recommendation.title", maximum_length=120
        ),
        "summary": _text(
            raw["summary"], "recommendation.summary", maximum_length=600
        ),
        "recommended_minutes": recommended_minutes,
        "volume_scale": volume_scale,
        "rir_adjustment": rir_adjustment,
        "reasons": _reason_list(raw["reasons"]),
        "safety_note": _text(
            raw["safety_note"],
            "recommendation.safety_note",
            maximum_length=400,
        ),
    }


def create_readiness_check_in(
    *,
    user_id: str,
    sleep_quality: int,
    energy_level: int,
    soreness_level: int,
    stress_level: int,
    available_minutes: int,
    planned_session_minutes: int,
    has_pain_or_illness: bool = False,
    notes: str = "",
    checked_at: str | datetime | None = None,
    check_in_id: str | None = None,
) -> ReadinessCheckIn:
    """Create and validate one readiness check-in snapshot."""

    recommendation = build_adaptive_recommendation(
        sleep_quality=sleep_quality,
        energy_level=energy_level,
        soreness_level=soreness_level,
        stress_level=stress_level,
        available_minutes=available_minutes,
        planned_session_minutes=planned_session_minutes,
        has_pain_or_illness=has_pain_or_illness,
    )
    candidate: dict[str, Any] = {
        "check_in_id": str(uuid4()) if check_in_id is None else check_in_id,
        "user_id": user_id,
        "checked_at": _new_timestamp(checked_at),
        "sleep_quality": sleep_quality,
        "energy_level": energy_level,
        "soreness_level": soreness_level,
        "stress_level": stress_level,
        "available_minutes": available_minutes,
        "has_pain_or_illness": has_pain_or_illness,
        "notes": notes,
        "planned_session_minutes": planned_session_minutes,
        "recommendation": recommendation,
    }
    return validate_readiness_check_in(candidate)


def validate_readiness_check_in(raw_check_in: Any) -> ReadinessCheckIn:
    """Validate and normalize a readiness check-in snapshot."""

    raw = _mapping(raw_check_in, "readiness_check_in")
    _require_fields(raw, _CHECK_IN_FIELDS, "readiness_check_in")
    if not isinstance(raw["has_pain_or_illness"], bool):
        raise ReadinessValidationError(
            "has_pain_or_illness must be true or false."
        )
    return {
        "check_in_id": _uuid(raw["check_in_id"], "check_in_id"),
        "user_id": _text(raw["user_id"], "user_id", maximum_length=120),
        "checked_at": _utc_timestamp(raw["checked_at"], "checked_at"),
        "sleep_quality": _integer(
            raw["sleep_quality"], "sleep_quality", minimum=1, maximum=5
        ),
        "energy_level": _integer(
            raw["energy_level"], "energy_level", minimum=1, maximum=5
        ),
        "soreness_level": _integer(
            raw["soreness_level"], "soreness_level", minimum=0, maximum=5
        ),
        "stress_level": _integer(
            raw["stress_level"], "stress_level", minimum=1, maximum=5
        ),
        "available_minutes": _integer(
            raw["available_minutes"],
            "available_minutes",
            minimum=10,
            maximum=180,
        ),
        "has_pain_or_illness": raw["has_pain_or_illness"],
        "notes": _text(
            raw["notes"],
            "notes",
            maximum_length=_MAX_NOTES_LENGTH,
            allow_empty=True,
        ),
        "planned_session_minutes": _integer(
            raw["planned_session_minutes"],
            "planned_session_minutes",
            minimum=15,
            maximum=180,
        ),
        "recommendation": validate_recommendation(raw["recommendation"]),
    }


__all__ = [
    "AdaptiveWorkoutRecommendation",
    "ReadinessAction",
    "ReadinessCheckIn",
    "ReadinessValidationError",
    "build_adaptive_recommendation",
    "create_readiness_check_in",
    "validate_readiness_check_in",
    "validate_recommendation",
]
