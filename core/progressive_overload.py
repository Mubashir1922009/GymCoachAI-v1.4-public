"""Deterministic, conservative progressive-overload guidance.

This module never calls an AI provider. It reviews completed workout-session
snapshots and produces a small, explainable next-session suggestion. The
suggestion is educational guidance, not an automatic plan mutation or a
medical assessment.
"""

from __future__ import annotations

from typing import Any, Literal, TypedDict

from core.workout_session import WorkoutSession


ProgressionAction = Literal[
    "establish_baseline",
    "repeat",
    "reduce_difficulty",
    "add_reps",
    "increase_load",
    "progress_bodyweight",
]
ProgressionConfidence = Literal["low", "moderate", "high"]


class ProgressiveOverloadSuggestion(TypedDict):
    """Safe, compact progression guidance for one exercise."""

    exercise_name: str
    action: ProgressionAction
    title: str
    guidance: str
    rationale: str
    confidence: ProgressionConfidence
    evidence_sessions: int
    safety_note: str


_MAX_EVIDENCE_SESSIONS = 3


def _normalize_name(value: Any) -> str:
    return " ".join(str(value).strip().casefold().split())


def _clean_name(value: Any) -> str:
    cleaned = " ".join(str(value).strip().split())
    if not cleaned:
        raise ValueError("exercise_name must not be empty.")
    if len(cleaned) > 200:
        raise ValueError("exercise_name is too long.")
    return cleaned


def _exercise_name(exercise: dict[str, Any]) -> str:
    if not isinstance(exercise, dict):
        raise ValueError("exercise must be an object.")
    if "exercise_name" in exercise:
        return _clean_name(exercise["exercise_name"])
    if "name" in exercise:
        return _clean_name(exercise["name"])
    raise ValueError("exercise must contain exercise_name or name.")


def _target_integer(
    exercise: dict[str, Any],
    field: str,
    *,
    minimum: int,
    maximum: int,
) -> int:
    value = exercise.get(field)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"exercise {field} must be an integer.")
    if not minimum <= value <= maximum:
        raise ValueError(
            f"exercise {field} must be between {minimum} and {maximum}."
        )
    return value


def _matching_exercises(
    sessions: list[WorkoutSession],
    exercise_name: str,
    *,
    exclude_session_id: str | None,
    max_evidence_sessions: int,
) -> list[tuple[WorkoutSession, dict[str, Any]]]:
    normalized = _normalize_name(exercise_name)
    matches: list[tuple[WorkoutSession, dict[str, Any]]] = []
    for session in sessions:
        if not isinstance(session, dict) or session.get("status") != "completed":
            continue
        if exclude_session_id and session.get("session_id") == exclude_session_id:
            continue
        for historical_exercise in session.get("exercises", []):
            if not isinstance(historical_exercise, dict):
                continue
            if _normalize_name(historical_exercise.get("exercise_name", "")) != normalized:
                continue
            completed_sets = [
                item
                for item in historical_exercise.get("sets", [])
                if isinstance(item, dict) and item.get("status") == "completed"
            ]
            if completed_sets:
                matches.append((session, historical_exercise))
                break
        if len(matches) >= max_evidence_sessions:
            break
    return matches


def _confidence(evidence_sessions: int) -> ProgressionConfidence:
    if evidence_sessions >= 3:
        return "high"
    if evidence_sessions == 2:
        return "moderate"
    return "low"


def _base_suggestion(
    *,
    exercise_name: str,
    action: ProgressionAction,
    title: str,
    guidance: str,
    rationale: str,
    evidence_sessions: int,
    target_rir: int,
) -> ProgressiveOverloadSuggestion:
    return {
        "exercise_name": exercise_name,
        "action": action,
        "title": title,
        "guidance": guidance,
        "rationale": rationale,
        "confidence": _confidence(evidence_sessions),
        "evidence_sessions": evidence_sessions,
        "safety_note": (
            "Change only one variable at a time, keep at least "
            f"RIR {target_rir}, use controlled technique, and stop if pain "
            "or technique breakdown occurs."
        ),
    }


def build_progressive_overload_suggestion(
    sessions: list[WorkoutSession],
    exercise: dict[str, Any],
    *,
    exclude_session_id: str | None = None,
    max_evidence_sessions: int = _MAX_EVIDENCE_SESSIONS,
) -> ProgressiveOverloadSuggestion:
    """Return a conservative next-session suggestion for one exercise.

    ``sessions`` must be ordered newest first, matching the storage layer.
    Cancelled sessions are ignored. The function never mutates session or plan
    data and never changes a saved workout automatically.
    """

    if not isinstance(sessions, list):
        raise ValueError("sessions must be a list.")
    if isinstance(max_evidence_sessions, bool) or not isinstance(
        max_evidence_sessions, int
    ):
        raise ValueError("max_evidence_sessions must be an integer.")
    if not 1 <= max_evidence_sessions <= 10:
        raise ValueError("max_evidence_sessions must be between 1 and 10.")

    exercise_name = _exercise_name(exercise)
    rep_min = _target_integer(exercise, "rep_min", minimum=1, maximum=50)
    rep_max = _target_integer(exercise, "rep_max", minimum=1, maximum=50)
    target_rir = _target_integer(exercise, "target_rir", minimum=0, maximum=10)
    if rep_min > rep_max:
        raise ValueError("exercise rep_min must not exceed rep_max.")

    matches = _matching_exercises(
        sessions,
        exercise_name,
        exclude_session_id=exclude_session_id,
        max_evidence_sessions=max_evidence_sessions,
    )
    evidence_count = len(matches)
    if not matches:
        return _base_suggestion(
            exercise_name=exercise_name,
            action="establish_baseline",
            title="Establish a baseline",
            guidance=(
                "Complete the prescribed sets inside the target rep range and "
                "record load, repetitions, and RIR before progressing."
            ),
            rationale="No completed matching exercise is available yet.",
            evidence_sessions=0,
            target_rir=target_rir,
        )

    _, latest_exercise = matches[0]
    all_sets = [
        item for item in latest_exercise.get("sets", []) if isinstance(item, dict)
    ]
    completed_sets = [item for item in all_sets if item.get("status") == "completed"]
    skipped_sets = [item for item in all_sets if item.get("status") == "skipped"]
    planned_sets = latest_exercise.get("planned_sets", len(all_sets))
    if isinstance(planned_sets, bool) or not isinstance(planned_sets, int):
        planned_sets = len(all_sets)

    reps = [
        int(item["completed_reps"])
        for item in completed_sets
        if isinstance(item.get("completed_reps"), int)
        and not isinstance(item.get("completed_reps"), bool)
    ]
    rirs = [
        int(item["actual_rir"])
        for item in completed_sets
        if isinstance(item.get("actual_rir"), int)
        and not isinstance(item.get("actual_rir"), bool)
    ]
    weights = [
        float(item["weight_kg"])
        for item in completed_sets
        if isinstance(item.get("weight_kg"), (int, float))
        and not isinstance(item.get("weight_kg"), bool)
    ]

    if (
        len(completed_sets) < planned_sets
        or skipped_sets
        or len(reps) != len(completed_sets)
        or len(rirs) != len(completed_sets)
    ):
        return _base_suggestion(
            exercise_name=exercise_name,
            action="repeat",
            title="Repeat before progressing",
            guidance=(
                "Repeat the current prescription and complete more of the "
                "planned sets before increasing repetitions or load."
            ),
            rationale=(
                f"The latest record contains {len(completed_sets)} completed "
                f"and {len(skipped_sets)} skipped set(s)."
            ),
            evidence_sessions=evidence_count,
            target_rir=target_rir,
        )

    minimum_rir = min(rirs)
    if any(value < rep_min for value in reps) or minimum_rir < max(1, target_rir - 1):
        bodyweight_only = len(weights) == 0
        return _base_suggestion(
            exercise_name=exercise_name,
            action="reduce_difficulty",
            title="Reduce difficulty or repeat",
            guidance=(
                "Use an easier variation or slightly reduce the load, then "
                "complete every set inside the target rep range."
                if bodyweight_only
                else "Keep the same load or reduce it by about 2.5–5%, then "
                "complete every set inside the target rep range."
            ),
            rationale=(
                "At least one set fell below the target rep range or ended "
                "closer to failure than planned."
            ),
            evidence_sessions=evidence_count,
            target_rir=target_rir,
        )

    reached_top = all(value >= rep_max for value in reps)
    rir_supported = minimum_rir >= target_rir
    bodyweight_only = len(weights) == 0

    if reached_top and rir_supported:
        if bodyweight_only:
            return _base_suggestion(
                exercise_name=exercise_name,
                action="progress_bodyweight",
                title="Use a small bodyweight progression",
                guidance=(
                    "Keep the same number of sets and use one slightly harder, "
                    "stable variation. Do not also add extra sets or train to failure."
                ),
                rationale=(
                    f"All completed sets reached at least {rep_max} reps while "
                    f"maintaining at least RIR {target_rir}."
                ),
                evidence_sessions=evidence_count,
                target_rir=target_rir,
            )
        return _base_suggestion(
            exercise_name=exercise_name,
            action="increase_load",
            title="Consider a small load increase",
            guidance=(
                "Use the smallest available increase, roughly 2.5–5%, and "
                f"return toward {rep_min} reps per set."
            ),
            rationale=(
                f"All completed sets reached at least {rep_max} reps while "
                f"maintaining at least RIR {target_rir}."
            ),
            evidence_sessions=evidence_count,
            target_rir=target_rir,
        )

    if all(value >= rep_min for value in reps) and rir_supported:
        lowest_rep = min(reps)
        next_rep = min(rep_max, lowest_rep + 1)
        return _base_suggestion(
            exercise_name=exercise_name,
            action="add_reps",
            title="Add one controlled repetition",
            guidance=(
                f"Keep the same load and aim for about {next_rep} reps on the "
                "lowest-rep set, without exceeding the programmed range."
            ),
            rationale=(
                "The latest sets stayed inside the target range with the planned "
                "repetitions in reserve."
            ),
            evidence_sessions=evidence_count,
            target_rir=target_rir,
        )

    return _base_suggestion(
        exercise_name=exercise_name,
        action="repeat",
        title="Repeat the current prescription",
        guidance=(
            "Repeat the same sets, load, and rep target. Progress only after the "
            "full prescription is completed with stable technique."
        ),
        rationale="The latest performance does not yet support a clear increase.",
        evidence_sessions=evidence_count,
        target_rir=target_rir,
    )


def build_session_progression_suggestions(
    sessions: list[WorkoutSession],
    current_session: WorkoutSession,
) -> list[ProgressiveOverloadSuggestion]:
    """Build one suggestion for each exercise in an active session."""

    if not isinstance(current_session, dict):
        raise ValueError("current_session must be an object.")
    session_id = str(current_session.get("session_id", "")).strip()
    exercises = current_session.get("exercises")
    if not session_id:
        raise ValueError("current_session must contain session_id.")
    if not isinstance(exercises, list):
        raise ValueError("current_session exercises must be a list.")
    return [
        build_progressive_overload_suggestion(
            sessions,
            exercise,
            exclude_session_id=session_id,
        )
        for exercise in exercises
    ]


__all__ = [
    "ProgressiveOverloadSuggestion",
    "build_progressive_overload_suggestion",
    "build_session_progression_suggestions",
]
