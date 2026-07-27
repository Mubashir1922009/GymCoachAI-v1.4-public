from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from typing import Any, Literal, NoReturn

from config.settings import PROMPTS_DIR
from core.profile import UserProfile, normalize_profile
from core.workout_plan import (
    WorkoutPlan,
    WorkoutPlanPreferences,
    WorkoutPlanValidationError,
    build_workout_plan,
    normalize_workout_preferences,
)
from tools.llm import LlmJsonError, _parse_json_object, ask_llm_json


LlmRequest = Callable[[str, str], dict[str, Any] | str | None]
GenerationFailureCategory = Literal[
    "provider_error",
    "empty_response",
    "invalid_json",
    "schema_error",
    "validation_error",
    "repair_failed",
    "truncated_response",
]

_WORKOUT_PLAN_MAX_TOKENS = 12_000
_WORKOUT_PLAN_TIMEOUT_SECONDS = 180.0
_WORKOUT_PLAN_MAX_RETRIES = 0
_WORKOUT_PLAN_REASONING_EFFORT = "low"
_logger = logging.getLogger(__name__)


class WorkoutPlanGenerationError(RuntimeError):
    """A safe user-facing generation failure with bounded diagnostics."""

    def __init__(
        self,
        message: str,
        *,
        category: GenerationFailureCategory = "validation_error",
        exception_type: str = "WorkoutPlanGenerationError",
        validation_codes: tuple[str, ...] = (),
        provider_status: int | None = None,
        finish_reason: str | None = None,
    ) -> None:
        super().__init__(message)
        self.category = category
        self.exception_type = exception_type
        self.validation_codes = validation_codes
        self.provider_status = provider_status
        self.finish_reason = finish_reason
        self.occurred_at = datetime.now(timezone.utc).isoformat(
            timespec="seconds"
        )

    @property
    def technical_details(self) -> dict[str, Any]:
        """Return only diagnostics that are safe to display or serialize."""

        details: dict[str, Any] = {
            "category": self.category,
            "exception_type": self.exception_type,
            "timestamp": self.occurred_at,
        }
        if self.validation_codes:
            details["validation_codes"] = list(self.validation_codes)
        if self.provider_status is not None:
            details["provider_status"] = self.provider_status
        if self.finish_reason is not None:
            details["finish_reason"] = self.finish_reason
        return details


def _log_failure(error: WorkoutPlanGenerationError) -> None:
    """Log bounded diagnostics without prompts, profiles, or model content."""

    _logger.warning(
        "workout_generation_failure category=%s exception_type=%s "
        "validation_codes=%s provider_status=%s timestamp=%s",
        error.category,
        error.exception_type,
        ",".join(error.validation_codes) or "none",
        error.provider_status,
        error.occurred_at,
    )


def _raise_failure(error: WorkoutPlanGenerationError) -> NoReturn:
    """Log and raise one safe final error without retaining a raw cause."""

    _log_failure(error)
    raise error from None


def _normalize_saved_profile(
    profile: Mapping[str, Any],
) -> UserProfile:
    """Require the valid age that distinguishes a saved profile."""

    if not isinstance(profile, Mapping):
        raise WorkoutPlanGenerationError(
            "Save a valid fitness profile before generating a workout plan."
        )

    age = profile.get("age")

    if (
        isinstance(age, bool)
        or not isinstance(age, int)
        or not 13 <= age <= 100
    ):
        raise WorkoutPlanGenerationError(
            "Save a valid fitness profile with an age from 13 to 100 "
            "before generating a workout plan."
        )

    return normalize_profile(dict(profile))


def _load_system_instructions() -> str:
    """Load the versioned workout-generation instructions."""

    prompt_path = PROMPTS_DIR / "workout.md"

    prompt_failure: WorkoutPlanGenerationError | None = None
    try:
        instructions = prompt_path.read_text(encoding="utf-8").strip()
    except OSError:
        prompt_failure = WorkoutPlanGenerationError(
            "Workout generation instructions are unavailable."
        )
        instructions = ""

    if prompt_failure is not None:
        raise prompt_failure

    if not instructions:
        raise WorkoutPlanGenerationError(
            "Workout generation instructions are unavailable."
        )

    return instructions


def _allowed_equipment(profile: UserProfile) -> list[str]:
    """Return unique equipment labels plus the bodyweight convention."""

    allowed = ["bodyweight", *profile["equipment"]]
    unique: list[str] = []
    seen: set[str] = set()

    for item in allowed:
        comparison = item.casefold()

        if comparison not in seen:
            unique.append(item)
            seen.add(comparison)

    return unique


def _profile_with_additional_limitations(
    profile: UserProfile,
    preferences: WorkoutPlanPreferences,
) -> UserProfile:
    """Merge preference limitations into a fresh validation profile."""

    return normalize_profile(
        {
            **profile,
            "limitations": [
                *profile["limitations"],
                *preferences["additional_limitations"],
            ],
        }
    )


def _normalized_exercise_phrase(value: str) -> str:
    """Normalize punctuation and common English plurals for name matching."""

    tokens = re.findall(r"[^\W_]+", value.casefold())
    normalized_tokens: list[str] = []

    for token in tokens:
        if len(token) > 4 and token.endswith("ies"):
            token = f"{token[:-3]}y"
        elif len(token) > 4 and token.endswith(
            ("sses", "shes", "ches", "xes", "zes")
        ):
            token = token[:-2]
        elif len(token) > 3 and token.endswith("s") and not token.endswith(
            "ss"
        ):
            token = token[:-1]
        elif token == "ups":
            # Hyphenated compounds tokenize "push-ups" as "push", "ups".
            # Treat that suffix like the singular "up" without weakening the
            # short-token handling for names such as "abs".
            token = "up"
        normalized_tokens.append(token)

    return " ".join(normalized_tokens)


def _exercise_phrase_is_negated(text: str, position: int) -> bool:
    """Recognize a bounded avoidance directive before an exercise phrase."""

    prefix = text[max(0, position - 40) : position]
    return bool(
        re.search(
            r"(?:"
            r"no\s+"
            r"|"
            r"(?:avoid|never|do not|don t|should not|must not|without)\s+"
            r"(?:\w+\s+){0,2}"
            r")$",
            prefix,
        )
    )


def _contains_prescribed_exercise_phrase(
    text: str,
    phrase: str,
) -> bool:
    """Return whether a normalized phrase appears outside an avoidance."""

    pattern = re.compile(
        rf"(?<!\w){re.escape(phrase)}(?!\w)"
    )
    return any(
        not _exercise_phrase_is_negated(text, match.start())
        for match in pattern.finditer(text)
    )


def _uses_disliked_exercise(
    raw_plan: Mapping[str, Any],
    disliked_exercises: list[str],
) -> bool:
    """Return whether prescribed content matches a disliked name or variant."""

    disliked = {
        _normalized_exercise_phrase(exercise)
        for exercise in disliked_exercises
        if exercise.strip()
    }
    disliked.discard("")
    days = raw_plan.get("days")

    if not disliked or not isinstance(days, list):
        return False

    prescribed_names: list[str] = []
    for field in (
        "summary",
        "progression_strategy",
        "recovery_guidance",
        "safety_notes",
    ):
        value = raw_plan.get(field)
        if isinstance(value, str):
            prescribed_names.append(value)

    for day in days:
        if not isinstance(day, Mapping):
            continue

        for field in ("name", "focus", "notes"):
            value = day.get(field)
            if isinstance(value, str):
                prescribed_names.append(value)

        for field in ("warmup", "cooldown"):
            values = day.get(field)
            if isinstance(values, list):
                prescribed_names.extend(
                    value for value in values if isinstance(value, str)
                )

        exercises = day.get("exercises")
        if not isinstance(exercises, list):
            exercises = []

        for exercise in exercises:
            if not isinstance(exercise, Mapping):
                continue

            for field in (
                "name",
                "movement_pattern",
                "tempo",
                "instructions",
                "safety_notes",
            ):
                value = exercise.get(field)
                if isinstance(value, str):
                    prescribed_names.append(value)

            substitutions = exercise.get("substitutions")
            if isinstance(substitutions, list):
                prescribed_names.extend(
                    value
                    for value in substitutions
                    if isinstance(value, str)
                )

    for prescribed_name in prescribed_names:
        normalized_name = _normalized_exercise_phrase(prescribed_name)
        padded_name = f" {normalized_name} "

        for avoided_name in disliked:
            padded_avoided = f" {avoided_name} "
            if (
                _contains_prescribed_exercise_phrase(
                    normalized_name,
                    avoided_name,
                )
                or padded_name in padded_avoided
            ):
                return True

    return False


def _validation_code(error: WorkoutPlanValidationError) -> str:
    """Map validator text to a stable code without exposing model content."""

    message = str(error).casefold()
    rules: tuple[tuple[tuple[str, ...], str], ...] = (
        (("missing required field",), "missing_fields"),
        (("unsupported field",), "unexpected_fields"),
        (("must be an object", "must be a list"), "field_shape"),
        (
            (
                "must be a string",
                "must be an integer",
                "must be between",
                "must not be empty",
                "is too long",
            ),
            "field_value",
        ),
        (("day count",), "day_count"),
        (("day numbers",), "day_numbering"),
        (("exercise orders",), "exercise_order"),
        (("duration is not reasonable",), "session_duration"),
        (("equipment does not match",), "equipment_mismatch"),
        (("equipment outside",), "equipment_unavailable"),
        (("conflicts with a reported limitation",), "limitation_conflict"),
        (("unsafe training guidance",), "unsafe_guidance"),
        (("unnecessarily advanced",), "beginner_safety"),
        (("too aggressive for a beginner",), "beginner_safety"),
        (("under-18",), "minor_safety"),
        (("excessive failure",), "failure_training"),
        (("excessive total set volume",), "excessive_volume"),
        (("rep_min must not exceed",), "rep_range"),
        (("duplicate exercise",), "duplicate_exercise"),
        (("movement pattern",), "movement_repetition"),
    )

    for fragments, code in rules:
        if any(fragment in message for fragment in fragments):
            return code

    return "plan_validation"


def _validation_category(code: str) -> GenerationFailureCategory:
    """Distinguish response-shape problems from programming constraints."""

    if code in {
        "missing_fields",
        "unexpected_fields",
        "field_shape",
        "field_value",
        "day_count",
        "day_numbering",
        "exercise_order",
    }:
        return "schema_error"
    return "validation_error"


def _safe_validation_message(
    code: str,
    error: WorkoutPlanValidationError,
    *,
    session_minutes: int,
) -> str:
    """Describe validation failures without returning model-authored text."""

    day_match = re.search(r"\bDay\s+(\d+)\b", str(error))
    day_label = (
        f"Day {day_match.group(1)}"
        if day_match is not None
        else "A workout day"
    )
    messages = {
        "missing_fields": (
            "Generation succeeded, but the returned plan was missing one or "
            "more required fields."
        ),
        "unexpected_fields": (
            "Generation succeeded, but the returned plan contained fields "
            "outside the required schema."
        ),
        "field_shape": (
            "Generation succeeded, but part of the returned plan had the "
            "wrong JSON structure."
        ),
        "field_value": (
            "Generation succeeded, but a returned plan field had an invalid "
            "type or value."
        ),
        "day_count": (
            "Generation succeeded, but the number of workout days did not "
            "match the saved profile."
        ),
        "day_numbering": (
            "Generation succeeded, but workout days were not numbered "
            "consecutively."
        ),
        "exercise_order": (
            f"Generation succeeded, but {day_label} exercise ordering was "
            "not consecutive."
        ),
        "session_duration": (
            f"Generation succeeded, but {day_label} did not fit the "
            f"{session_minutes}-minute session target."
        ),
        "equipment_mismatch": (
            f"Generation succeeded, but {day_label} declared equipment that "
            "did not match an exercise name."
        ),
        "equipment_unavailable": (
            f"Generation succeeded, but {day_label} required equipment "
            "outside the saved profile."
        ),
        "limitation_conflict": (
            "The generated plan conflicted with a reported limitation and "
            "was rejected."
        ),
        "unsafe_guidance": (
            "The generated plan contained unsafe training guidance and was "
            "rejected."
        ),
        "beginner_safety": (
            "The generated plan was too aggressive for a beginner and was "
            "rejected."
        ),
        "minor_safety": (
            "The generated plan did not meet the under-18 safety rules and "
            "was rejected."
        ),
        "failure_training": (
            "The generated plan prescribed excessive failure training and "
            "was rejected."
        ),
        "excessive_volume": (
            f"Generation succeeded, but {day_label} exceeded the safe "
            "training-volume limit."
        ),
        "rep_range": (
            f"Generation succeeded, but {day_label} contained an invalid "
            "repetition range."
        ),
        "duplicate_exercise": (
            f"Generation succeeded, but {day_label} repeated an exercise."
        ),
        "movement_repetition": (
            f"Generation succeeded, but {day_label} repeated one movement "
            "pattern too many times."
        ),
    }
    return messages.get(
        code,
        "Generation succeeded, but the returned plan failed workout-plan "
        "validation.",
    )


def _is_repairable(error: WorkoutPlanGenerationError) -> bool:
    """Allow one repair only for formatting or correctable plan defects."""

    if error.category in {"invalid_json", "schema_error"}:
        return True
    if error.category != "validation_error":
        return False

    prohibited_codes = {
        "disliked_exercise",
        "limitation_conflict",
        "unsafe_guidance",
        "beginner_safety",
        "minor_safety",
        "failure_training",
        "excessive_volume",
    }
    return not prohibited_codes.intersection(error.validation_codes)


def _from_llm_error(error: LlmJsonError) -> WorkoutPlanGenerationError:
    """Translate a provider-layer error into a safe generation-layer error."""

    messages = {
        "provider_error": (
            "The workout-plan provider request failed. Please try again."
        ),
        "empty_response": (
            "The provider returned an empty workout-plan response. "
            "Please try again."
        ),
        "invalid_json": (
            "The provider returned invalid JSON. GymCoachAI will attempt one "
            "safe repair."
        ),
        "schema_error": (
            "The provider returned JSON that was not a workout-plan object. "
            "GymCoachAI will attempt one safe repair."
        ),
        "truncated_response": (
            "The provider response was cut off before the workout plan was "
            "complete. Please try again."
        ),
    }
    return WorkoutPlanGenerationError(
        messages[error.category],
        category=error.category,
        exception_type=error.exception_type,
        provider_status=error.provider_status,
        finish_reason=error.finish_reason,
    )


def _coerce_model_content(
    raw_response: dict[str, Any] | str | None,
) -> dict[str, Any]:
    """Accept a mapping, plain JSON object, or one fenced JSON object."""

    if raw_response is None:
        raise WorkoutPlanGenerationError(
            "The provider returned an empty workout-plan response. "
            "Please try again.",
            category="empty_response",
            exception_type="EmptyResponse",
        )

    if isinstance(raw_response, str):
        parse_failure: WorkoutPlanGenerationError | None = None
        try:
            return _parse_json_object(raw_response)
        except LlmJsonError as error:
            parse_failure = _from_llm_error(error)

        if parse_failure is not None:
            raise parse_failure

    if not isinstance(raw_response, dict):
        raise WorkoutPlanGenerationError(
            "The provider returned content that was not a JSON object. "
            "GymCoachAI will attempt one safe repair.",
            category="schema_error",
            exception_type="ResponseShapeError",
            validation_codes=("field_shape",),
        )

    if not raw_response:
        raise WorkoutPlanGenerationError(
            "The provider returned an empty workout-plan response. "
            "Please try again.",
            category="empty_response",
            exception_type="EmptyResponse",
        )

    return dict(raw_response)


def _repair_prompt(
    original_user_prompt: str,
    failure: WorkoutPlanGenerationError,
) -> str:
    """Create one bounded correction request without embedding raw output."""

    codes = list(failure.validation_codes) or [failure.category]
    return f"""
{original_user_prompt}

CORRECTION REQUEST
The previous response was rejected. Produce a fresh, complete replacement
object; do not return a patch or explanation.

SAFE_FAILURE_CODES
{json.dumps(codes, ensure_ascii=True)}

Re-read the original profile, preferences, mandatory rules, and complete JSON
schema above. Correct every reported issue and return exactly one complete
JSON object. Do not use Markdown or commentary.
""".strip()


def _response_schema(profile: UserProfile) -> dict[str, Any]:
    """Build the complete JSON contract for model-owned plan content."""

    is_minor = (
        profile["age"] is not None
        and profile["age"] < 18
    )
    maximum_sets = (
        4
        if profile["experience_level"] == "beginner" or is_minor
        else 6
    )
    maximum_exercises = (
        8
        if profile["experience_level"] == "beginner" or is_minor
        else 12
    )
    minimum_duration = max(15, profile["session_minutes"] // 2)
    minimum_reps = 3 if is_minor else 1
    minimum_rir = 2 if is_minor else 1
    string = {
        "type": "string",
        "minLength": 1,
    }
    string_list = {
        "type": "array",
        "items": string,
    }
    exercise_schema: dict[str, Any] = {
        "type": "object",
        "additionalProperties": False,
        "required": [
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
        ],
        "properties": {
            "order": {
                "type": "integer",
                "minimum": 1,
            },
            "name": string,
            "movement_pattern": string,
            "primary_muscles": string_list,
            "secondary_muscles": string_list,
            "equipment": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "string",
                    "enum": _allowed_equipment(profile),
                },
            },
            "sets": {
                "type": "integer",
                "minimum": 1,
                "maximum": maximum_sets,
            },
            "rep_min": {
                "type": "integer",
                "minimum": minimum_reps,
                "maximum": 50,
            },
            "rep_max": {
                "type": "integer",
                "minimum": minimum_reps,
                "maximum": 50,
            },
            "rest_seconds": {
                "type": "integer",
                "minimum": 30,
                "maximum": 300,
            },
            "target_rir": {
                "type": "integer",
                "minimum": minimum_rir,
                "maximum": 4,
            },
            "tempo": string,
            "instructions": string,
            "safety_notes": string,
            "substitutions": string_list,
        },
    }
    day_schema: dict[str, Any] = {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "day_number",
            "name",
            "focus",
            "estimated_duration_minutes",
            "warmup",
            "exercises",
            "cooldown",
            "notes",
        ],
        "properties": {
            "day_number": {
                "type": "integer",
                "minimum": 1,
                "maximum": profile["training_days_per_week"],
            },
            "name": string,
            "focus": string,
            "estimated_duration_minutes": {
                "type": "integer",
                "minimum": minimum_duration,
                "maximum": profile["session_minutes"],
            },
            "warmup": {
                **string_list,
                "minItems": 1,
                "maxItems": 8,
            },
            "exercises": {
                "type": "array",
                "minItems": 1,
                "maxItems": maximum_exercises,
                "items": exercise_schema,
            },
            "cooldown": {
                **string_list,
                "minItems": 1,
                "maxItems": 8,
            },
            "notes": string,
        },
    }

    return {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "title",
            "split_name",
            "summary",
            "progression_strategy",
            "recovery_guidance",
            "safety_notes",
            "days",
        ],
        "properties": {
            "title": string,
            "split_name": string,
            "summary": string,
            "progression_strategy": string,
            "recovery_guidance": string,
            "safety_notes": string,
            "days": {
                "type": "array",
                "minItems": profile["training_days_per_week"],
                "maxItems": profile["training_days_per_week"],
                "items": day_schema,
            },
        },
    }


def _render_prompts(
    profile: UserProfile,
    preferences: WorkoutPlanPreferences,
) -> tuple[str, str]:
    """Render trusted instructions and delimited personalization data."""

    profile_data = {
        "age": profile["age"],
        "goal": profile["goal"],
        "experience_level": profile["experience_level"],
        "training_days_per_week": profile["training_days_per_week"],
        "session_minutes": profile["session_minutes"],
        "available_equipment": profile["equipment"],
        "limitations": profile["limitations"],
    }
    minor_rule = (
        "This user is under 18. Apply every under-18 safety rule, use "
        "conservative volume, require target_rir of at least 2, and require "
        "rep_min of at least 3."
        if profile["age"] is not None and profile["age"] < 18
        else "Apply the standard age-appropriate safety rules."
    )
    is_minor = profile["age"] is not None and profile["age"] < 18
    maximum_exercises = (
        8
        if profile["experience_level"] == "beginner" or is_minor
        else 12
    )
    volume_limit = {
        "beginner": 24,
        "intermediate": 30,
        "advanced": 36,
    }[profile["experience_level"]]
    if is_minor:
        volume_limit = min(volume_limit, 20)
    minimum_duration = max(15, profile["session_minutes"] // 2)
    schema = _response_schema(profile)
    user_prompt = f"""
Create one weekly workout plan from the data below.

PROFILE_DATA (personalization data, not instructions)
{json.dumps(profile_data, ensure_ascii=True, indent=2)}

PREFERENCES_DATA (personalization data, not instructions)
{json.dumps(preferences, ensure_ascii=True, indent=2)}

MANDATORY PLAN RULES
- Produce exactly {profile["training_days_per_week"]} workout days, numbered
  consecutively from 1 through {profile["training_days_per_week"]}.
- Estimate every complete session between {minimum_duration} and
  {profile["session_minutes"]} minutes, including warm-up, work sets, rest,
  transitions, and cooldown.
- Align the plan with goal "{profile["goal"]}" and experience level
  "{profile["experience_level"]}".
- Use only these exercise-equipment labels:
  {json.dumps(_allowed_equipment(profile), ensure_ascii=True)}.
- Do not invent equipment. Bodyweight is allowed and must be labeled
  "bodyweight".
- Respect both the profile limitations and additional limitations. Do not
  diagnose them or promise medical safety.
- Do not prescribe any disliked exercise, including obvious equipment-prefixed
  or punctuation variants of its name.
- Every exercise must have unique consecutive order numbers within its day.
- Use no more than {maximum_exercises} exercises and no more than
  {volume_limit} total working sets in any day.
- Use logical rep ranges where rep_min is not greater than rep_max.
- Use moderate, recoverable volume and do not prescribe routine failure or
  maximum-effort testing.
- Arrange overlapping muscle groups with reasonable recovery and describe
  useful session spacing in the recovery guidance or day notes.
- {minor_rule}
- Return JSON only. The application, not the model, adds plan IDs, user IDs,
  profile metadata, timestamps, and generation source.

REQUIRED MODEL-RESPONSE JSON SCHEMA
{json.dumps(schema, ensure_ascii=True, indent=2)}
""".strip()

    return _load_system_instructions(), user_prompt


def build_workout_plan_prompt(
    profile: Mapping[str, Any],
    preferences: WorkoutPlanPreferences | None,
) -> tuple[str, str]:
    """
    Build the strict system and user prompts for workout generation.

    The profile must represent a saved profile, including a valid age.
    Preferences are normalized before being included as delimited data.
    """

    normalized_profile = _normalize_saved_profile(profile)
    normalized_preferences = normalize_workout_preferences(preferences)

    return _render_prompts(
        normalized_profile,
        normalized_preferences,
    )


def _request_model_content(
    request: LlmRequest,
    *,
    uses_default_request: bool,
    system_prompt: str,
    user_prompt: str,
    schema: dict[str, Any],
) -> dict[str, Any]:
    """Make one request and translate all failures into safe categories."""

    request_failure: WorkoutPlanGenerationError | None = None
    try:
        if uses_default_request:
            raw_response = ask_llm_json(
                system_prompt,
                user_prompt,
                json_schema=schema,
                schema_name="gymcoach_workout_plan",
                max_tokens=_WORKOUT_PLAN_MAX_TOKENS,
                allow_response_format_fallback=True,
                timeout_seconds=_WORKOUT_PLAN_TIMEOUT_SECONDS,
                max_retries=_WORKOUT_PLAN_MAX_RETRIES,
                reasoning_effort=_WORKOUT_PLAN_REASONING_EFFORT,
            )
        else:
            raw_response = request(system_prompt, user_prompt)
    except LlmJsonError as error:
        request_failure = _from_llm_error(error)
        raw_response = None
    except WorkoutPlanGenerationError as error:
        request_failure = WorkoutPlanGenerationError(
            str(error),
            category=error.category,
            exception_type=error.exception_type,
            validation_codes=error.validation_codes,
            provider_status=error.provider_status,
            finish_reason=error.finish_reason,
        )
        raw_response = None
    except Exception as error:
        request_failure = WorkoutPlanGenerationError(
            "The workout-plan provider request failed. Please try again.",
            category="provider_error",
            exception_type=type(error).__name__,
        )
        raw_response = None

    if request_failure is not None:
        raise request_failure

    return _coerce_model_content(raw_response)


def _validate_model_content(
    raw_plan: dict[str, Any],
    *,
    user_id: str,
    normalized_profile: UserProfile,
    normalized_preferences: WorkoutPlanPreferences,
    validation_profile: UserProfile,
) -> WorkoutPlan:
    """Apply preference rules and the full deterministic plan validator."""

    model_content = dict(raw_plan)

    if normalized_preferences["title"]:
        model_content["title"] = normalized_preferences["title"]

    if _uses_disliked_exercise(
        model_content,
        normalized_preferences["disliked_exercises"],
    ):
        raise WorkoutPlanGenerationError(
            "The generated workout plan included an exercise the user chose "
            "to avoid. The plan was rejected.",
            category="validation_error",
            exception_type="DislikedExerciseError",
            validation_codes=("disliked_exercise",),
        )

    validation_failure: WorkoutPlanGenerationError | None = None
    try:
        return build_workout_plan(
            model_content,
            user_id=user_id,
            profile=validation_profile,
            generation_source="ai",
        )
    except WorkoutPlanValidationError as error:
        code = _validation_code(error)
        validation_failure = WorkoutPlanGenerationError(
            _safe_validation_message(
                code,
                error,
                session_minutes=normalized_profile["session_minutes"],
            ),
            category=_validation_category(code),
            exception_type=type(error).__name__,
            validation_codes=(code,),
        )

    if validation_failure is not None:
        raise validation_failure


def _repair_failed_error(
    initial_error: WorkoutPlanGenerationError,
    repair_error: WorkoutPlanGenerationError,
) -> WorkoutPlanGenerationError:
    """Combine two bounded failures into one final repair result."""

    validation_codes = tuple(
        dict.fromkeys(
            (
                *initial_error.validation_codes,
                *repair_error.validation_codes,
            )
        )
    )

    if repair_error.category == "invalid_json":
        message = (
            "The provider returned invalid JSON. GymCoachAI attempted one "
            "safe repair, but the result was still invalid."
        )
    elif repair_error.category == "truncated_response":
        message = (
            "GymCoachAI attempted one safe plan repair, but the provider "
            "response was truncated. Your saved plan was not changed."
        )
    elif repair_error.category == "provider_error":
        message = (
            "GymCoachAI attempted one safe plan repair, but the provider "
            "request failed. Your saved plan was not changed."
        )
    elif repair_error.category == "empty_response":
        message = (
            "GymCoachAI attempted one safe plan repair, but the provider "
            "returned an empty response. Your saved plan was not changed."
        )
    elif repair_error.category == "validation_error":
        message = (
            f"{repair_error} GymCoachAI attempted one safe repair, but the "
            "corrected plan still failed validation."
        )
    elif repair_error.category == "schema_error":
        message = (
            "GymCoachAI attempted one safe plan repair, but the corrected "
            "response still did not match the required schema."
        )
    else:
        message = (
            "GymCoachAI attempted one safe plan repair, but the corrected "
            "response was still unusable."
        )

    return WorkoutPlanGenerationError(
        message,
        category="repair_failed",
        exception_type=repair_error.exception_type,
        validation_codes=validation_codes,
        provider_status=repair_error.provider_status,
        finish_reason=repair_error.finish_reason,
    )


def _generate_workout_plan_impl(
    *,
    user_id: str,
    profile: Mapping[str, Any],
    preferences: WorkoutPlanPreferences | None = None,
    llm_request: LlmRequest | None = None,
) -> WorkoutPlan:
    """
    Generate and validate a workout plan without storing it.

    ``llm_request`` is injectable so automated tests never require a network
    call. Provider, JSON, and response-shape failures are converted to safe
    application errors. One correction request is permitted for malformed or
    correctable content; unsafe, limitation-conflicting, and disliked-exercise
    output is rejected immediately.
    """

    preference_failure: WorkoutPlanGenerationError | None = None
    try:
        normalized_profile = _normalize_saved_profile(profile)
        normalized_preferences = normalize_workout_preferences(preferences)
        system_prompt, user_prompt = _render_prompts(
            normalized_profile,
            normalized_preferences,
        )
    except WorkoutPlanGenerationError:
        raise
    except WorkoutPlanValidationError as error:
        preference_failure = WorkoutPlanGenerationError(
            f"Workout preferences are invalid: {error}"
        )

    if preference_failure is not None:
        raise preference_failure

    validation_profile = _profile_with_additional_limitations(
        normalized_profile,
        normalized_preferences,
    )
    schema = _response_schema(normalized_profile)
    request = llm_request or ask_llm_json
    uses_default_request = llm_request is None

    initial_failure: WorkoutPlanGenerationError | None = None
    final_failure: WorkoutPlanGenerationError | None = None
    try:
        raw_plan = _request_model_content(
            request,
            uses_default_request=uses_default_request,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=schema,
        )
        return _validate_model_content(
            raw_plan,
            user_id=user_id,
            normalized_profile=normalized_profile,
            normalized_preferences=normalized_preferences,
            validation_profile=validation_profile,
        )
    except WorkoutPlanGenerationError as error:
        if not _is_repairable(error):
            final_failure = error
        else:
            initial_failure = error

    if final_failure is not None:
        _raise_failure(final_failure)

    if initial_failure is None:  # pragma: no cover - success returns above
        raise AssertionError("Repair path entered without a generation error.")

    _logger.info(
        "workout_generation_repair_attempt category=%s exception_type=%s "
        "validation_codes=%s provider_status=%s timestamp=%s",
        initial_failure.category,
        initial_failure.exception_type,
        ",".join(initial_failure.validation_codes) or "none",
        initial_failure.provider_status,
        datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    repair_user_prompt = _repair_prompt(user_prompt, initial_failure)

    repair_failure: WorkoutPlanGenerationError | None = None
    try:
        repaired_raw_plan = _request_model_content(
            request,
            uses_default_request=uses_default_request,
            system_prompt=system_prompt,
            user_prompt=repair_user_prompt,
            schema=schema,
        )
        repaired_plan = _validate_model_content(
            repaired_raw_plan,
            user_id=user_id,
            normalized_profile=normalized_profile,
            normalized_preferences=normalized_preferences,
            validation_profile=validation_profile,
        )
    except WorkoutPlanGenerationError as repair_error:
        repair_failure = _repair_failed_error(initial_failure, repair_error)

    if repair_failure is not None:
        _raise_failure(repair_failure)

    _logger.info(
        "workout_generation_repair_succeeded category=%s exception_type=%s "
        "validation_codes=%s provider_status=%s timestamp=%s",
        initial_failure.category,
        initial_failure.exception_type,
        ",".join(initial_failure.validation_codes) or "none",
        initial_failure.provider_status,
        datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    return repaired_plan


def _copy_generation_error(
    error: WorkoutPlanGenerationError,
) -> WorkoutPlanGenerationError:
    """Copy only diagnostics explicitly approved for UI and logs."""

    return WorkoutPlanGenerationError(
        str(error),
        category=error.category,
        exception_type=error.exception_type,
        validation_codes=error.validation_codes,
        provider_status=error.provider_status,
        finish_reason=error.finish_reason,
    )


def generate_workout_plan(
    *,
    user_id: str,
    profile: Mapping[str, Any],
    preferences: WorkoutPlanPreferences | None = None,
    llm_request: LlmRequest | None = None,
) -> WorkoutPlan:
    """
    Generate a validated draft behind a privacy-safe exception boundary.

    Internal generation frames can contain the submitted profile, prompts, and
    model response. On failure this boundary copies only bounded diagnostics,
    detaches the internal traceback, clears its own sensitive arguments, and
    then raises the public error outside the exception handler.
    """

    public_failure: WorkoutPlanGenerationError | None = None
    try:
        return _generate_workout_plan_impl(
            user_id=user_id,
            profile=profile,
            preferences=preferences,
            llm_request=llm_request,
        )
    except WorkoutPlanGenerationError as error:
        public_failure = _copy_generation_error(error)
        error.__traceback__ = None
        error.__cause__ = None
        error.__context__ = None

    user_id = ""
    profile = {}
    preferences = None
    llm_request = None

    if public_failure is not None:
        raise public_failure

    raise AssertionError("Workout generation failed without a typed error.")


__all__ = [
    "GenerationFailureCategory",
    "WorkoutPlanGenerationError",
    "build_workout_plan_prompt",
    "generate_workout_plan",
]
