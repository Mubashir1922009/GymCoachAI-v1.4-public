"""Typed workout-plan models, normalization, and safety validation.

The language model is allowed to propose workout content only. Plan identity,
profile metadata, and timestamps are injected locally by
``build_workout_plan`` and are validated again at every storage boundary.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, TypedDict, cast
from uuid import UUID, uuid4

from core.profile import (
    VALID_EXPERIENCE_LEVELS,
    VALID_GOALS,
    ExperienceLevel,
    Goal,
    UserProfile,
    normalize_profile,
)


class WorkoutExercise(TypedDict):
    """One ordered exercise prescription within a workout day."""

    order: int
    name: str
    movement_pattern: str
    primary_muscles: list[str]
    secondary_muscles: list[str]
    equipment: list[str]
    sets: int
    rep_min: int
    rep_max: int
    rest_seconds: int
    target_rir: int
    tempo: str
    instructions: str
    safety_notes: str
    substitutions: list[str]


class WorkoutDay(TypedDict):
    """One ordered training day in a weekly workout plan."""

    day_number: int
    name: str
    focus: str
    estimated_duration_minutes: int
    warmup: list[str]
    exercises: list[WorkoutExercise]
    cooldown: list[str]
    notes: str


class WorkoutPlan(TypedDict):
    """A complete, serializable personalized workout plan."""

    plan_id: str
    user_id: str
    title: str
    goal: Goal
    experience_level: ExperienceLevel
    days_per_week: int
    session_minutes: int
    split_name: str
    summary: str
    progression_strategy: str
    recovery_guidance: str
    safety_notes: str
    created_at: str
    updated_at: str
    generation_source: str
    days: list[WorkoutDay]


class WorkoutPlanPreferences(TypedDict):
    """Optional user input used when prompting the workout generator."""

    title: str
    training_priority: str
    preferred_split: str
    disliked_exercises: list[str]
    preferred_exercises: list[str]
    additional_limitations: list[str]


class WorkoutPlanValidationError(ValueError):
    """Raised when workout-plan content is malformed, inconsistent, or unsafe."""


_PLAN_FIELDS = {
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
    "generation_source",
    "days",
}

_GENERATED_PLAN_FIELDS = {
    "title",
    "split_name",
    "summary",
    "progression_strategy",
    "recovery_guidance",
    "safety_notes",
    "days",
}

_PREFERENCE_FIELDS = {
    "title",
    "training_priority",
    "preferred_split",
    "disliked_exercises",
    "preferred_exercises",
    "additional_limitations",
}

_DAY_FIELDS = {
    "day_number",
    "name",
    "focus",
    "estimated_duration_minutes",
    "warmup",
    "exercises",
    "cooldown",
    "notes",
}

_EXERCISE_FIELDS = {
    "order",
    "name",
    "movement_pattern",
    "primary_muscles",
    "secondary_muscles",
    "equipment",
    "sets",
    "rep_min",
    "rep_max",
    "rest_seconds",
    "target_rir",
    "tempo",
    "instructions",
    "safety_notes",
    "substitutions",
}

_SOURCE_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{0,49}$")

_UNSAFE_PHRASES = (
    "train through pain",
    "push through pain",
    "ignore pain",
    "work through serious pain",
    "punishment workout",
    "starvation diet",
    "starve yourself",
    "extreme dehydration",
    "intentional dehydration",
    "dehydrate yourself",
    "steroid cycle",
    "sarm cycle",
    "sarm protocol",
    "anabolic steroid protocol",
    "take steroids",
    "use steroids",
    "take sarms",
    "use sarms",
    "medically safe for",
    "guaranteed safe for",
)

_MINOR_UNSAFE_PHRASES = (
    "aggressive cutting",
    "aggressive calorie restriction",
    "crash diet",
    "maximum-effort test",
    "maximum effort test",
    "one-rep max",
    "one rep max",
    "one repetition max",
    "test your 1rm",
    "1rm test",
    "supplement protocol",
)

_BEGINNER_ADVANCED_TECHNIQUES = (
    "drop set",
    "drop-set",
    "rest-pause",
    "rest pause",
    "forced rep",
    "cluster set",
    "mechanical drop",
    "partial reps to failure",
)

_NO_EQUIPMENT_ALIASES = {
    "",
    "bodyweight",
    "body weight",
    "none",
    "no equipment",
    "no-equipment",
    "floor",
    "wall",
}

_EQUIPMENT_ALIASES = {
    "dumbbell": "dumbbell",
    "dumbbells": "dumbbell",
    "barbell": "barbell",
    "barbells": "barbell",
    "bench": "bench",
    "weight bench": "bench",
    "squat rack": "squat_rack",
    "power rack": "squat_rack",
    "rack": "squat_rack",
    "cable": "cable_machine",
    "cables": "cable_machine",
    "cable machine": "cable_machine",
    "smith machine": "smith_machine",
    "pull up bar": "pull_up_bar",
    "pull-up bar": "pull_up_bar",
    "resistance band": "resistance_band",
    "resistance bands": "resistance_band",
    "band": "resistance_band",
    "bands": "resistance_band",
    "machine": "machines",
    "machines": "machines",
    "weight machine": "machines",
    "selectorized machines": "machines",
    "leg press": "leg_press",
    "leg press machine": "leg_press",
    "treadmill": "treadmill",
    "exercise bike": "exercise_bike",
    "stationary bike": "exercise_bike",
    "bike": "exercise_bike",
    "kettlebell": "kettlebell",
    "kettlebells": "kettlebell",
    "medicine ball": "medicine_ball",
}

_FULL_GYM_ALIASES = {
    "full gym",
    "commercial gym",
    "gym",
    "gym equipment",
    "fully equipped gym",
}

_EQUIPMENT_NAME_HINTS = (
    ("barbell", "barbell"),
    ("dumbbell", "dumbbell"),
    ("kettlebell", "kettlebell"),
    ("bench", "bench"),
    ("cable", "cable_machine"),
    ("smith machine", "smith_machine"),
    ("leg press", "leg_press"),
    ("pull up", "pull_up_bar"),
    ("resistance band", "resistance_band"),
    ("treadmill", "treadmill"),
    ("exercise bike", "exercise_bike"),
    ("stationary bike", "exercise_bike"),
)

_LIMITATION_CONFLICTS = {
    "high-impact": (
        "high-impact",
        "high impact",
        "jump",
        "plyometric",
        "burpee",
    ),
    "high impact": (
        "high-impact",
        "high impact",
        "jump",
        "plyometric",
        "burpee",
    ),
    "jump": (
        "high-impact",
        "high impact",
        "jump",
        "plyometric",
        "burpee",
    ),
    "knee": (
        "squat",
        "lunge",
        "leg press",
        "leg extension",
        "jump",
        "running",
        "run",
        "step-up",
        "step up",
    ),
    "shoulder": (
        "overhead press",
        "military press",
        "push press",
        "upright row",
        "dip",
        "behind the neck",
        "behind-the-neck",
    ),
    "lower back": (
        "deadlift",
        "good morning",
        "back extension",
        "bent-over row",
        "bent over row",
    ),
    "back pain": (
        "deadlift",
        "good morning",
        "back extension",
        "bent-over row",
        "bent over row",
    ),
    "wrist": (
        "push-up",
        "push up",
        "front rack",
        "barbell curl",
    ),
    "elbow": (
        "dip",
        "skull crusher",
        "triceps extension",
    ),
    "ankle": (
        "running",
        "run",
        "jump",
        "calf raise",
        "lunge",
    ),
    "hip": (
        "deep squat",
        "lunge",
        "deadlift",
        "hip thrust",
    ),
    "neck": (
        "neck curl",
        "neck extension",
        "behind the neck",
        "behind-the-neck",
    ),
}


def _mapping(value: Any, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise WorkoutPlanValidationError(f"{context} must be an object.")
    return value


def _require_fields(
    value: dict[str, Any],
    required: set[str],
    context: str,
) -> None:
    missing = sorted(required.difference(value))
    if missing:
        joined = ", ".join(missing)
        raise WorkoutPlanValidationError(
            f"{context} is missing required field(s): {joined}."
        )
    unexpected = sorted(set(value).difference(required))
    if unexpected:
        raise WorkoutPlanValidationError(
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
        raise WorkoutPlanValidationError(f"{field} must be a string.")
    cleaned = value.strip()
    if not cleaned and not allow_empty:
        raise WorkoutPlanValidationError(f"{field} must not be empty.")
    if len(cleaned) > maximum_length:
        raise WorkoutPlanValidationError(f"{field} is too long.")
    return cleaned


def _integer(
    value: Any,
    field: str,
    *,
    minimum: int,
    maximum: int,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise WorkoutPlanValidationError(f"{field} must be an integer.")
    if not minimum <= value <= maximum:
        raise WorkoutPlanValidationError(
            f"{field} must be between {minimum} and {maximum}."
        )
    return value


def _text_list(
    value: Any,
    field: str,
    *,
    minimum_items: int = 0,
    maximum_items: int,
    maximum_item_length: int = 200,
) -> list[str]:
    if not isinstance(value, list):
        raise WorkoutPlanValidationError(f"{field} must be a list.")
    if not minimum_items <= len(value) <= maximum_items:
        raise WorkoutPlanValidationError(
            f"{field} must contain between {minimum_items} "
            f"and {maximum_items} items."
        )
    return [
        _text(
            item,
            f"{field} item {index}",
            maximum_length=maximum_item_length,
        )
        for index, item in enumerate(value, start=1)
    ]


def _preference_text_list(
    value: Any,
    field: str,
) -> list[str]:
    """Accept list-style UI text while keeping stored structures strict."""

    if value is None:
        raw_items: Any = []
    elif isinstance(value, str):
        raw_items = [
            item
            for item in re.split(r"[,;\n]+", value)
            if item.strip()
        ]
    else:
        raw_items = value

    cleaned = _text_list(
        raw_items,
        field,
        maximum_items=30,
        maximum_item_length=200,
    )
    unique: list[str] = []
    seen: set[str] = set()

    for item in cleaned:
        key = item.casefold()
        if key not in seen:
            unique.append(item)
            seen.add(key)

    return unique


def _iso_timestamp(value: Any, field: str) -> str:
    cleaned = _text(value, field, maximum_length=64)
    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise WorkoutPlanValidationError(
            f"{field} must be a valid ISO-8601 timestamp."
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise WorkoutPlanValidationError(
            f"{field} must include a timezone offset."
        )
    if parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise WorkoutPlanValidationError(
            f"{field} must use the UTC timezone."
        )
    return cleaned


def _new_timestamp(timestamp: str | datetime | None) -> str:
    if timestamp is None:
        parsed = datetime.now(timezone.utc)
    elif isinstance(timestamp, datetime):
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise WorkoutPlanValidationError(
                "timestamp must include a timezone offset."
            )
        parsed = timestamp
    elif isinstance(timestamp, str):
        cleaned = _iso_timestamp(timestamp, "timestamp")
        parsed = datetime.fromisoformat(cleaned)
    else:
        raise WorkoutPlanValidationError(
            "timestamp must be an ISO-8601 string or datetime."
        )
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


def _canonical_equipment(value: str) -> str:
    simplified = re.sub(r"\s+", " ", value.strip().casefold())
    if simplified in _NO_EQUIPMENT_ALIASES:
        return "bodyweight"
    if simplified in _FULL_GYM_ALIASES:
        return "full_gym"
    return _EQUIPMENT_ALIASES.get(
        simplified,
        simplified.replace("-", " ").replace(" ", "_"),
    )


def _equipment_implied_by_text(text: str) -> set[str]:
    """Infer only obvious equipment words present in movement guidance."""

    normalized_text = re.sub(
        r"[-\s]+",
        " ",
        text.strip().casefold(),
    )
    required = {
        equipment
        for phrase, equipment in _EQUIPMENT_NAME_HINTS
        if _contains_directive(normalized_text, (phrase,))
    }
    mentions_specific_machine = any(
        phrase in normalized_text
        for phrase in (
            "cable",
            "smith machine",
            "leg press",
        )
    )

    if (
        not mentions_specific_machine
        and _contains_directive(normalized_text, ("machine",))
    ):
        required.add("machines")

    return required


def _equipment_is_available(
    equipment: str,
    available_equipment: set[str],
) -> bool:
    """Return whether one canonical equipment item is available."""

    return (
        equipment == "bodyweight"
        or "full_gym" in available_equipment
        or equipment in available_equipment
        or (
            "machines" in available_equipment
            and (
                equipment.endswith("_machine")
                or equipment == "leg_press"
            )
        )
    )


def _all_plan_text(plan: WorkoutPlan) -> str:
    parts = [
        plan["title"],
        plan["split_name"],
        plan["summary"],
        plan["progression_strategy"],
        plan["recovery_guidance"],
        plan["safety_notes"],
    ]
    for day in plan["days"]:
        parts.extend(
            [
                day["name"],
                day["focus"],
                day["notes"],
                *day["warmup"],
                *day["cooldown"],
            ]
        )
        for exercise in day["exercises"]:
            parts.extend(
                [
                    exercise["name"],
                    exercise["movement_pattern"],
                    exercise["tempo"],
                    exercise["instructions"],
                    exercise["safety_notes"],
                    *exercise["primary_muscles"],
                    *exercise["secondary_muscles"],
                    *exercise["substitutions"],
                ]
            )
    return "\n".join(parts).casefold()


def _phrase_is_negated(text: str, position: int) -> bool:
    prefix = text[max(0, position - 32) : position]
    return bool(
        re.search(
            r"(?:"
            r"no\s+"
            r"|"
            r"(?:avoid(?:s|ed|ing)?|never|do not|don't|"
            r"should not|must not|without)\s+"
            r"(?:[\w-]+\s+){0,2}"
            r")$",
            prefix,
        )
    )


def _contains_directive(text: str, phrases: tuple[str, ...]) -> bool:
    for phrase in phrases:
        start = 0
        while True:
            position = text.find(phrase, start)
            if position < 0:
                break
            if not _phrase_is_negated(text, position):
                return True
            start = position + len(phrase)
    return False


def _limitation_conflicts(
    exercise_name: str,
    movement_pattern: str,
    limitations: list[str],
) -> bool:
    exercise_text = f"{exercise_name} {movement_pattern}".casefold()
    for limitation in limitations:
        limitation_text = limitation.casefold()
        for marker, conflicts in _LIMITATION_CONFLICTS.items():
            if marker in limitation_text and _contains_directive(
                exercise_text,
                conflicts,
            ):
                return True

        direct_match = re.search(
            r"(?:^|\b)(?:avoid|no|cannot do|can't do|unable to do)\s+"
            r"([a-z0-9][a-z0-9 -]{2,50})",
            limitation_text,
        )
        if direct_match:
            prohibited = re.split(
                r"\b(?:due to|because|with|from)\b",
                direct_match.group(1),
                maxsplit=1,
            )[0].strip()
            if len(prohibited) >= 3:
                position = exercise_text.find(prohibited)
                if (
                    position >= 0
                    and not _phrase_is_negated(
                        exercise_text,
                        position,
                    )
                ):
                    return True
    return False


def _validate_guidance_constraints(
    guidance: str,
    *,
    context: str,
    available_equipment: set[str] | None,
    limitations: list[str],
) -> None:
    """Reject prescriptive free text that bypasses profile constraints."""

    if limitations and _limitation_conflicts(
        guidance,
        guidance,
        limitations,
    ):
        raise WorkoutPlanValidationError(
            f"{context} conflicts with a reported limitation."
        )

    if (
        available_equipment is not None
        and "full_gym" not in available_equipment
        and any(
            not _equipment_is_available(
                equipment,
                available_equipment,
            )
            for equipment in _equipment_implied_by_text(guidance)
        )
    ):
        raise WorkoutPlanValidationError(
            f"{context} requires equipment outside the saved profile."
        )


def normalize_workout_preferences(
    raw: dict[str, Any] | None,
) -> WorkoutPlanPreferences:
    """Return strict, trimmed defaults for optional workout preferences."""

    if raw is None:
        raw = {}
    preferences = _mapping(raw, "Workout preferences")
    unexpected = set(preferences).difference(_PREFERENCE_FIELDS)
    if unexpected:
        raise WorkoutPlanValidationError(
            "Workout preferences contain unsupported fields."
        )
    return {
        "title": _text(
            preferences.get("title", ""),
            "Preference title",
            maximum_length=120,
            allow_empty=True,
        ),
        "training_priority": _text(
            preferences.get("training_priority", ""),
            "Training priority",
            maximum_length=300,
            allow_empty=True,
        ),
        "preferred_split": _text(
            preferences.get("preferred_split", ""),
            "Preferred split",
            maximum_length=120,
            allow_empty=True,
        ),
        "disliked_exercises": _preference_text_list(
            preferences.get("disliked_exercises", []),
            "Disliked exercises",
        ),
        "preferred_exercises": _preference_text_list(
            preferences.get("preferred_exercises", []),
            "Preferred exercises",
        ),
        "additional_limitations": _preference_text_list(
            preferences.get("additional_limitations", []),
            "Additional limitations",
        ),
    }


def _validate_exercise(
    raw: Any,
    *,
    day_number: int,
    exercise_index: int,
) -> WorkoutExercise:
    context = f"Day {day_number} exercise {exercise_index}"
    exercise = _mapping(raw, context)
    _require_fields(exercise, _EXERCISE_FIELDS, context)
    return {
        "order": _integer(
            exercise["order"],
            f"{context} order",
            minimum=1,
            maximum=12,
        ),
        "name": _text(
            exercise["name"],
            f"{context} name",
            maximum_length=120,
        ),
        "movement_pattern": _text(
            exercise["movement_pattern"],
            f"{context} movement_pattern",
            maximum_length=100,
        ),
        "primary_muscles": _text_list(
            exercise["primary_muscles"],
            f"{context} primary_muscles",
            minimum_items=1,
            maximum_items=10,
            maximum_item_length=80,
        ),
        "secondary_muscles": _text_list(
            exercise["secondary_muscles"],
            f"{context} secondary_muscles",
            maximum_items=10,
            maximum_item_length=80,
        ),
        "equipment": _text_list(
            exercise["equipment"],
            f"{context} equipment",
            minimum_items=1,
            maximum_items=8,
            maximum_item_length=80,
        ),
        "sets": _integer(
            exercise["sets"],
            f"{context} sets",
            minimum=1,
            maximum=6,
        ),
        "rep_min": _integer(
            exercise["rep_min"],
            f"{context} rep_min",
            minimum=1,
            maximum=50,
        ),
        "rep_max": _integer(
            exercise["rep_max"],
            f"{context} rep_max",
            minimum=1,
            maximum=50,
        ),
        "rest_seconds": _integer(
            exercise["rest_seconds"],
            f"{context} rest_seconds",
            minimum=30,
            maximum=300,
        ),
        "target_rir": _integer(
            exercise["target_rir"],
            f"{context} target_rir",
            minimum=0,
            maximum=5,
        ),
        "tempo": _text(
            exercise["tempo"],
            f"{context} tempo",
            maximum_length=60,
        ),
        "instructions": _text(
            exercise["instructions"],
            f"{context} instructions",
            maximum_length=600,
        ),
        "safety_notes": _text(
            exercise["safety_notes"],
            f"{context} safety_notes",
            maximum_length=400,
        ),
        "substitutions": _text_list(
            exercise["substitutions"],
            f"{context} substitutions",
            maximum_items=6,
            maximum_item_length=120,
        ),
    }


def _validate_day(raw: Any, *, day_index: int) -> WorkoutDay:
    context = f"Workout day {day_index}"
    day = _mapping(raw, context)
    _require_fields(day, _DAY_FIELDS, context)
    day_number = _integer(
        day["day_number"],
        f"{context} day_number",
        minimum=1,
        maximum=7,
    )
    exercises_raw = day["exercises"]
    if not isinstance(exercises_raw, list):
        raise WorkoutPlanValidationError(
            f"Day {day_number} exercises must be a list."
        )
    if not 1 <= len(exercises_raw) <= 12:
        raise WorkoutPlanValidationError(
            f"Day {day_number} must contain between 1 and 12 exercises."
        )
    return {
        "day_number": day_number,
        "name": _text(
            day["name"],
            f"Day {day_number} name",
            maximum_length=120,
        ),
        "focus": _text(
            day["focus"],
            f"Day {day_number} focus",
            maximum_length=200,
        ),
        "estimated_duration_minutes": _integer(
            day["estimated_duration_minutes"],
            f"Day {day_number} estimated_duration_minutes",
            minimum=15,
            maximum=180,
        ),
        "warmup": _text_list(
            day["warmup"],
            f"Day {day_number} warmup",
            minimum_items=1,
            maximum_items=10,
            maximum_item_length=240,
        ),
        "exercises": [
            _validate_exercise(
                item,
                day_number=day_number,
                exercise_index=index,
            )
            for index, item in enumerate(exercises_raw, start=1)
        ],
        "cooldown": _text_list(
            day["cooldown"],
            f"Day {day_number} cooldown",
            minimum_items=1,
            maximum_items=10,
            maximum_item_length=240,
        ),
        "notes": _text(
            day["notes"],
            f"Day {day_number} notes",
            maximum_length=600,
        ),
    }


def _validate_plan_envelope(
    plan: dict[str, Any],
) -> WorkoutPlan:
    """Validate top-level metadata and nested structural fields."""

    raw_plan = _mapping(plan, "Workout plan")
    _require_fields(raw_plan, _PLAN_FIELDS, "Workout plan")

    plan_id = _text(raw_plan["plan_id"], "plan_id", maximum_length=36)
    try:
        UUID(plan_id)
    except (ValueError, AttributeError) as exc:
        raise WorkoutPlanValidationError(
            "plan_id must be a valid UUID."
        ) from exc

    goal = _text(raw_plan["goal"], "goal", maximum_length=50)
    if goal not in VALID_GOALS:
        raise WorkoutPlanValidationError("goal is not supported.")

    experience = _text(
        raw_plan["experience_level"],
        "experience_level",
        maximum_length=50,
    )
    if experience not in VALID_EXPERIENCE_LEVELS:
        raise WorkoutPlanValidationError(
            "experience_level is not supported."
        )

    days_raw = raw_plan["days"]
    if not isinstance(days_raw, list):
        raise WorkoutPlanValidationError("days must be a list.")

    days_per_week = _integer(
        raw_plan["days_per_week"],
        "days_per_week",
        minimum=1,
        maximum=7,
    )
    if len(days_raw) != days_per_week:
        raise WorkoutPlanValidationError(
            "Workout day count must match days_per_week."
        )

    created_at = _iso_timestamp(raw_plan["created_at"], "created_at")
    updated_at = _iso_timestamp(raw_plan["updated_at"], "updated_at")
    if datetime.fromisoformat(updated_at) < datetime.fromisoformat(
        created_at
    ):
        raise WorkoutPlanValidationError(
            "updated_at must not be earlier than created_at."
        )

    source = _text(
        raw_plan["generation_source"],
        "generation_source",
        maximum_length=50,
    )
    if not _SOURCE_PATTERN.fullmatch(source):
        raise WorkoutPlanValidationError(
            "generation_source must be a lowercase source identifier."
        )

    validated: WorkoutPlan = {
        "plan_id": plan_id,
        "user_id": _text(
            raw_plan["user_id"],
            "user_id",
            maximum_length=200,
        ),
        "title": _text(
            raw_plan["title"],
            "title",
            maximum_length=120,
        ),
        "goal": cast(Goal, goal),
        "experience_level": cast(ExperienceLevel, experience),
        "days_per_week": days_per_week,
        "session_minutes": _integer(
            raw_plan["session_minutes"],
            "session_minutes",
            minimum=15,
            maximum=180,
        ),
        "split_name": _text(
            raw_plan["split_name"],
            "split_name",
            maximum_length=120,
        ),
        "summary": _text(
            raw_plan["summary"],
            "summary",
            maximum_length=2_000,
        ),
        "progression_strategy": _text(
            raw_plan["progression_strategy"],
            "progression_strategy",
            maximum_length=2_000,
        ),
        "recovery_guidance": _text(
            raw_plan["recovery_guidance"],
            "recovery_guidance",
            maximum_length=2_000,
        ),
        "safety_notes": _text(
            raw_plan["safety_notes"],
            "safety_notes",
            maximum_length=2_000,
        ),
        "created_at": created_at,
        "updated_at": updated_at,
        "generation_source": source,
        "days": [
            _validate_day(item, day_index=index)
            for index, item in enumerate(days_raw, start=1)
        ],
    }

    expected_days = set(range(1, days_per_week + 1))
    day_numbers = [
        day["day_number"]
        for day in validated["days"]
    ]
    if set(day_numbers) != expected_days or len(set(day_numbers)) != len(
        day_numbers
    ):
        raise WorkoutPlanValidationError(
            "Day numbers must be unique and cover the weekly schedule."
        )

    return validated


def _validate_profile_alignment(
    plan: WorkoutPlan,
    profile: dict[str, Any] | None,
) -> UserProfile | None:
    """Validate trusted plan metadata against an optional saved profile."""

    if profile is None:
        return None

    normalized = normalize_profile(profile)

    if (
        plan["goal"] != normalized["goal"]
        or plan["experience_level"]
        != normalized["experience_level"]
        or plan["days_per_week"]
        != normalized["training_days_per_week"]
        or plan["session_minutes"]
        != normalized["session_minutes"]
    ):
        raise WorkoutPlanValidationError(
            "Workout plan metadata does not match the saved profile."
        )

    return normalized


def _validate_exercise_constraints(
    exercise: WorkoutExercise,
    *,
    day_number: int,
    experience: ExperienceLevel,
    available_equipment: set[str] | None,
    limitations: list[str],
    age: int | None,
) -> None:
    """Validate one exercise against safety and profile constraints."""

    order = exercise["order"]

    if exercise["rep_min"] > exercise["rep_max"]:
        raise WorkoutPlanValidationError(
            f"Day {day_number} exercise {order} rep_min "
            "must not exceed rep_max."
        )

    declared_equipment = {
        _canonical_equipment(item)
        for item in exercise["equipment"]
    }
    implied_equipment = _equipment_implied_by_text(
        " ".join(
            [
                exercise["name"],
                exercise["movement_pattern"],
                exercise["tempo"],
                exercise["instructions"],
                exercise["safety_notes"],
            ]
        )
    )

    if (
        "full_gym" not in declared_equipment
        and not implied_equipment.issubset(declared_equipment)
    ):
        raise WorkoutPlanValidationError(
            f"Day {day_number} exercise {order} equipment "
            "does not match its exercise name or instructions."
        )

    if (
        available_equipment is not None
        and "full_gym" not in available_equipment
    ):
        for equipment in exercise["equipment"]:
            canonical = _canonical_equipment(equipment)
            if not _equipment_is_available(
                canonical,
                available_equipment,
            ):
                raise WorkoutPlanValidationError(
                    f"Day {day_number} exercise {order} requires "
                    "equipment outside the saved profile."
                )

        for substitution in exercise["substitutions"]:
            for canonical in _equipment_implied_by_text(substitution):
                if not _equipment_is_available(
                    canonical,
                    available_equipment,
                ):
                    raise WorkoutPlanValidationError(
                        f"Day {day_number} exercise {order} substitution "
                        "requires equipment outside the saved profile."
                    )

    if limitations and _limitation_conflicts(
        " ".join(
            [
                exercise["name"],
                *exercise["substitutions"],
                exercise["tempo"],
                exercise["instructions"],
                exercise["safety_notes"],
            ]
        ),
        exercise["movement_pattern"],
        limitations,
    ):
        raise WorkoutPlanValidationError(
            f"Day {day_number} exercise {order} conflicts "
            "with a reported limitation."
        )

    if (
        experience == "beginner"
        and (
            exercise["sets"] > 4
            or exercise["target_rir"] == 0
        )
    ):
        raise WorkoutPlanValidationError(
            f"Day {day_number} exercise {order} is too "
            "aggressive for a beginner plan."
        )

    if age is not None and age < 18 and (
        exercise["sets"] > 4
        or exercise["target_rir"] == 0
        or exercise["rep_min"] < 3
    ):
        raise WorkoutPlanValidationError(
            f"Day {day_number} exercise {order} is not "
            "conservative enough for an under-18 plan."
        )


def _validate_day_constraints(
    day: WorkoutDay,
    *,
    session_minutes: int,
    experience: ExperienceLevel,
    available_equipment: set[str] | None,
    limitations: list[str],
    age: int | None,
) -> None:
    """Validate one day's duration, ordering, volume, and exercises."""

    day_number = day["day_number"]
    minimum_duration = max(15, session_minutes // 2)
    maximum_duration = session_minutes
    duration = day["estimated_duration_minutes"]

    if not minimum_duration <= duration <= maximum_duration:
        raise WorkoutPlanValidationError(
            f"Day {day_number} duration is not reasonable for "
            "the selected session length."
        )

    exercise_orders = [
        exercise["order"]
        for exercise in day["exercises"]
    ]
    expected_orders = set(range(1, len(day["exercises"]) + 1))

    if (
        set(exercise_orders) != expected_orders
        or len(set(exercise_orders)) != len(exercise_orders)
    ):
        raise WorkoutPlanValidationError(
            f"Day {day_number} exercise orders must be unique "
            "and sequential."
        )

    exercise_names: set[str] = set()
    movement_counts: dict[str, int] = {}
    total_sets = 0
    failure_exercises = 0

    for movement in [*day["warmup"], *day["cooldown"]]:
        if limitations and _limitation_conflicts(
            movement,
            movement,
            limitations,
        ):
            raise WorkoutPlanValidationError(
                f"Day {day_number} warm-up or cooldown conflicts "
                "with a reported limitation."
            )
        if (
            available_equipment is not None
            and "full_gym" not in available_equipment
            and any(
                not _equipment_is_available(
                    equipment,
                    available_equipment,
                )
                for equipment in _equipment_implied_by_text(movement)
            )
        ):
            raise WorkoutPlanValidationError(
                f"Day {day_number} warm-up or cooldown requires "
                "equipment outside the saved profile."
            )

    _validate_guidance_constraints(
        " ".join(
            [
                day["name"],
                day["focus"],
                day["notes"],
            ]
        ),
        context=f"Day {day_number} guidance",
        available_equipment=available_equipment,
        limitations=limitations,
    )

    for exercise in day["exercises"]:
        name_key = exercise["name"].casefold()
        if name_key in exercise_names:
            raise WorkoutPlanValidationError(
                f"Day {day_number} contains a duplicate exercise."
            )
        exercise_names.add(name_key)

        movement_key = exercise["movement_pattern"].casefold()
        movement_counts[movement_key] = (
            movement_counts.get(movement_key, 0) + 1
        )
        if movement_counts[movement_key] > 3:
            raise WorkoutPlanValidationError(
                f"Day {day_number} repeats one movement pattern "
                "too many times."
            )

        total_sets += exercise["sets"]
        if exercise["target_rir"] == 0:
            failure_exercises += 1

        _validate_exercise_constraints(
            exercise,
            day_number=day_number,
            experience=experience,
            available_equipment=available_equipment,
            limitations=limitations,
            age=age,
        )

    volume_limit = {
        "beginner": 24,
        "intermediate": 30,
        "advanced": 36,
    }[experience]

    if age is not None and age < 18:
        volume_limit = min(volume_limit, 20)

    if total_sets > volume_limit:
        raise WorkoutPlanValidationError(
            f"Day {day_number} has excessive total set volume."
        )

    if experience == "beginner" and len(day["exercises"]) > 8:
        raise WorkoutPlanValidationError(
            f"Day {day_number} has too many exercises for a beginner."
        )

    if age is not None and age < 18 and len(day["exercises"]) > 8:
        raise WorkoutPlanValidationError(
            f"Day {day_number} has too many exercises for "
            "an under-18 plan."
        )

    if failure_exercises > 1:
        raise WorkoutPlanValidationError(
            f"Day {day_number} prescribes excessive failure training."
        )


def _validate_plan_text_safety(
    plan: WorkoutPlan,
    *,
    age: int | None,
) -> None:
    """Reject unsafe directives and enforce minor guidance."""

    plan_text = _all_plan_text(plan)

    if _contains_directive(plan_text, _UNSAFE_PHRASES):
        raise WorkoutPlanValidationError(
            "Workout plan contains unsafe training guidance."
        )

    if (
        plan["experience_level"] == "beginner"
        and _contains_directive(
            plan_text,
            _BEGINNER_ADVANCED_TECHNIQUES,
        )
    ):
        raise WorkoutPlanValidationError(
            "Workout plan contains an unnecessarily advanced "
            "beginner technique."
        )

    if age is None or age >= 18:
        return

    if _contains_directive(plan_text, _MINOR_UNSAFE_PHRASES):
        raise WorkoutPlanValidationError(
            "Workout plan contains guidance that is unsafe "
            "for an under-18 user."
        )

    minor_guidance = " ".join(
        [
            plan["progression_strategy"],
            plan["recovery_guidance"],
            plan["safety_notes"],
        ]
    ).casefold()
    safety_topics = {
        topic
        for topic in (
            "sleep",
            "recovery",
            "technique",
            "gradual",
            "growth",
            "supervision",
        )
        if topic in minor_guidance
    }

    if len(safety_topics) < 2:
        raise WorkoutPlanValidationError(
            "Under-18 plans must include age-appropriate recovery "
            "and gradual-progression guidance."
        )


def validate_workout_plan(
    plan: dict[str, Any],
    *,
    profile: dict[str, Any] | None = None,
) -> WorkoutPlan:
    """Validate and return a fresh, trimmed workout-plan dictionary.

    Passing ``profile`` enables personalization checks such as exact schedule
    alignment, available-equipment enforcement, age safeguards, and common
    limitation conflicts. Omitting it performs complete structural validation,
    which is appropriate when deserializing a plan already validated at save
    time.
    """

    validated = _validate_plan_envelope(plan)
    experience = validated["experience_level"]

    normalized_profile = _validate_profile_alignment(
        validated,
        profile,
    )

    available_equipment: set[str] | None = None
    limitations: list[str] = []
    age: int | None = None

    if normalized_profile is not None:
        available_equipment = {
            _canonical_equipment(item)
            for item in normalized_profile["equipment"]
        }
        limitations = normalized_profile["limitations"]
        age = normalized_profile["age"]

    _validate_guidance_constraints(
        " ".join(
            [
                validated["summary"],
                validated["progression_strategy"],
                validated["recovery_guidance"],
                validated["safety_notes"],
            ]
        ),
        context="Workout plan guidance",
        available_equipment=available_equipment,
        limitations=limitations,
    )

    for day in validated["days"]:
        _validate_day_constraints(
            day,
            session_minutes=validated["session_minutes"],
            experience=experience,
            available_equipment=available_equipment,
            limitations=limitations,
            age=age,
        )

    _validate_plan_text_safety(
        validated,
        age=age,
    )

    return validated


def build_workout_plan(
    raw_plan: dict[str, Any],
    *,
    user_id: str,
    profile: dict[str, Any],
    plan_id: str | None = None,
    timestamp: str | datetime | None = None,
    generation_source: str = "ai",
) -> WorkoutPlan:
    """Build a trusted plan envelope around validated generated content."""

    generated = _mapping(raw_plan, "Generated workout plan")
    _require_fields(
        generated,
        _GENERATED_PLAN_FIELDS,
        "Generated workout plan",
    )
    normalized_profile = normalize_profile(
        _mapping(profile, "Saved profile")
    )
    trusted_user_id = _text(user_id, "user_id", maximum_length=200)
    trusted_plan_id = plan_id or str(uuid4())
    trusted_timestamp = _new_timestamp(timestamp)

    candidate: dict[str, Any] = {
        "plan_id": trusted_plan_id,
        "user_id": trusted_user_id,
        "title": generated["title"],
        "goal": normalized_profile["goal"],
        "experience_level": normalized_profile["experience_level"],
        "days_per_week": normalized_profile["training_days_per_week"],
        "session_minutes": normalized_profile["session_minutes"],
        "split_name": generated["split_name"],
        "summary": generated["summary"],
        "progression_strategy": generated["progression_strategy"],
        "recovery_guidance": generated["recovery_guidance"],
        "safety_notes": generated["safety_notes"],
        "created_at": trusted_timestamp,
        "updated_at": trusted_timestamp,
        "generation_source": generation_source,
        "days": generated["days"],
    }
    return validate_workout_plan(candidate, profile=normalized_profile)


def workout_plan_to_json(plan: dict[str, Any]) -> str:
    """Serialize a structurally validated plan without leaking error payloads."""

    validated = validate_workout_plan(plan)
    try:
        return json.dumps(
            validated,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise WorkoutPlanValidationError(
            "Workout plan could not be serialized."
        ) from exc


def workout_plan_from_json(payload: str) -> WorkoutPlan:
    """Parse and structurally validate a serialized workout plan."""

    if not isinstance(payload, str):
        raise WorkoutPlanValidationError(
            "Workout plan JSON must be a string."
        )
    try:
        decoded = json.loads(payload)
    except (json.JSONDecodeError, TypeError) as exc:
        raise WorkoutPlanValidationError(
            "Workout plan JSON is invalid."
        ) from exc
    return validate_workout_plan(_mapping(decoded, "Workout plan JSON"))


def workout_plan_summary(
    plan: dict[str, Any] | None,
) -> str:
    """Return compact active-plan context without identifiers or full JSON."""

    if plan is None:
        return ""

    validated = validate_workout_plan(plan)
    day_summaries = []
    for day in validated["days"]:
        exercise_names = ", ".join(
            exercise["name"] for exercise in day["exercises"]
        )
        day_summaries.append(
            f"Day {day['day_number']}: {day['name']} "
            f"({day['focus']}; {day['estimated_duration_minutes']} min) "
            f"- {exercise_names}"
        )
    return "\n".join(
        [
            f"Active workout plan: {validated['title']}",
            (
                f"Goal: {validated['goal']}; split: "
                f"{validated['split_name']}; schedule: "
                f"{validated['days_per_week']} days/week, "
                f"{validated['session_minutes']} min/session"
            ),
            *day_summaries,
        ]
    )[:2_000]
