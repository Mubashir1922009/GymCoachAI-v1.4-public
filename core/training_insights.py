"""Deterministic weekly training and recovery insights.

The analytics in this module summarize local workout-session and readiness
history. They are descriptive coaching signals, not medical diagnoses, and
they never modify a saved plan or workout session.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, TypedDict

from core.readiness import ReadinessCheckIn
from core.workout_session import WorkoutSession


ExerciseTrendStatus = Literal[
    "baseline",
    "improving",
    "stable",
    "possible_plateau",
    "struggling",
]
VolumeTrendStatus = Literal[
    "increased",
    "stable",
    "decreased",
    "new_baseline",
    "insufficient_data",
]
RecoveryStatus = Literal[
    "supportive",
    "watch_recovery",
    "recovery_priority",
    "insufficient_data",
]
WeeklyStatus = Literal[
    "building_momentum",
    "on_track",
    "needs_consistency",
    "recovery_priority",
    "insufficient_data",
]


class ExercisePerformanceTrend(TypedDict):
    """A recent within-exercise work trend from completed sessions."""

    exercise_name: str
    status: ExerciseTrendStatus
    sessions_analyzed: int
    metric: Literal["external_volume_kg", "completed_reps"]
    latest_value: float
    previous_value: float | None
    change_percent: float | None
    summary: str


class WeeklyTrainingInsights(TypedDict):
    """A transparent seven-day training and recovery summary."""

    period_start: str
    period_end: str
    previous_period_start: str
    previous_period_end: str
    target_workouts: int
    completed_workouts: int
    cancelled_workouts: int
    in_progress_workouts: int
    adherence_percent: int
    completed_sets: int
    skipped_sets: int
    completed_reps: int
    external_volume_kg: float
    previous_external_volume_kg: float
    volume_change_percent: float | None
    volume_trend: VolumeTrendStatus
    readiness_check_ins: int
    average_sleep: float | None
    average_energy: float | None
    average_soreness: float | None
    average_stress: float | None
    recovery_status: RecoveryStatus
    recovery_message: str
    overall_status: WeeklyStatus
    headline: str
    coaching_note: str
    exercise_trends: list[ExercisePerformanceTrend]


class TrainingInsightsError(ValueError):
    """Raised when analytics inputs are malformed."""


_WINDOW_DAYS = 7
_EXERCISE_LOOKBACK_DAYS = 28
_MAX_EXERCISE_TRENDS = 8


def _parse_timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise TrainingInsightsError(f"{field} must be an ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError as exc:
        raise TrainingInsightsError(
            f"{field} must be an ISO-8601 timestamp."
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise TrainingInsightsError(f"{field} must include a timezone offset.")
    return parsed.astimezone(timezone.utc)


def _reference_datetime(value: str | datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if isinstance(value, str):
        return _parse_timestamp(value, "reference_time")
    if not isinstance(value, datetime):
        raise TrainingInsightsError(
            "reference_time must be a datetime, timestamp string, or null."
        )
    if value.tzinfo is None or value.utcoffset() is None:
        raise TrainingInsightsError("reference_time must include a timezone offset.")
    return value.astimezone(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def _session_time(session: WorkoutSession) -> datetime:
    timestamp = session.get("completed_at") or session.get("started_at")
    return _parse_timestamp(timestamp, "session timestamp")


def _check_in_time(check_in: ReadinessCheckIn) -> datetime:
    return _parse_timestamp(check_in.get("checked_at"), "checked_at")


def _in_window(value: datetime, start: datetime, end: datetime) -> bool:
    return start <= value <= end


def _normalize_exercise_name(value: Any) -> str:
    return " ".join(str(value).strip().casefold().split())


def _completed_set_metrics(session: WorkoutSession) -> tuple[int, int, int, float]:
    completed_sets = 0
    skipped_sets = 0
    completed_reps = 0
    external_volume = 0.0
    for exercise in session.get("exercises", []):
        for set_log in exercise.get("sets", []):
            status = set_log.get("status")
            if status == "completed":
                completed_sets += 1
                repetitions = set_log.get("completed_reps")
                if isinstance(repetitions, int) and not isinstance(repetitions, bool):
                    completed_reps += repetitions
                    weight = set_log.get("weight_kg")
                    if isinstance(weight, (int, float)) and not isinstance(weight, bool):
                        external_volume += float(weight) * repetitions
            elif status == "skipped":
                skipped_sets += 1
    return completed_sets, skipped_sets, completed_reps, external_volume


def _weekly_totals(sessions: list[WorkoutSession]) -> tuple[int, int, int, float]:
    completed_sets = 0
    skipped_sets = 0
    repetitions = 0
    external_volume = 0.0
    for session in sessions:
        if session.get("status") != "completed":
            continue
        set_count, skipped_count, reps, volume = _completed_set_metrics(session)
        completed_sets += set_count
        skipped_sets += skipped_count
        repetitions += reps
        external_volume += volume
    return completed_sets, skipped_sets, repetitions, external_volume


def _percent_change(current: float, previous: float) -> float | None:
    if previous <= 0:
        return None
    return round(((current - previous) / previous) * 100.0, 1)


def _volume_trend(
    current: float,
    previous: float,
) -> tuple[VolumeTrendStatus, float | None]:
    change = _percent_change(current, previous)
    if previous <= 0:
        if current > 0:
            return "new_baseline", None
        return "insufficient_data", None
    if change is None:
        return "insufficient_data", None
    if change >= 10.0:
        return "increased", change
    if change <= -10.0:
        return "decreased", change
    return "stable", change


def _average(values: list[int]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 1)


def _recovery_signal(
    check_ins: list[ReadinessCheckIn],
) -> tuple[RecoveryStatus, str, float | None, float | None, float | None, float | None]:
    if not check_ins:
        return (
            "insufficient_data",
            "Add readiness check-ins to compare recovery with training.",
            None,
            None,
            None,
            None,
        )

    average_sleep = _average([item["sleep_quality"] for item in check_ins])
    average_energy = _average([item["energy_level"] for item in check_ins])
    average_soreness = _average([item["soreness_level"] for item in check_ins])
    average_stress = _average([item["stress_level"] for item in check_ins])

    pain_or_illness = any(item["has_pain_or_illness"] for item in check_ins)
    recovery_days = sum(
        item["recommendation"]["action"] == "recovery_day"
        for item in check_ins
    )
    severe_signals = sum(
        (
            average_sleep is not None and average_sleep <= 2.5,
            average_energy is not None and average_energy <= 2.5,
            average_soreness is not None and average_soreness >= 4.0,
            average_stress is not None and average_stress >= 4.0,
        )
    )

    if pain_or_illness:
        return (
            "recovery_priority",
            (
                "A recent check-in reported pain or illness. Pause hard training "
                "and seek qualified guidance when symptoms are concerning."
            ),
            average_sleep,
            average_energy,
            average_soreness,
            average_stress,
        )
    if severe_signals >= 2 or recovery_days >= 2:
        return (
            "recovery_priority",
            (
                "Several recent recovery signals are low. Prioritise normal meals, "
                "hydration, sleep, and easier training until readiness improves."
            ),
            average_sleep,
            average_energy,
            average_soreness,
            average_stress,
        )
    watch_signal = any(
        (
            average_sleep is not None and average_sleep < 3.0,
            average_energy is not None and average_energy < 3.0,
            average_soreness is not None and average_soreness > 3.0,
            average_stress is not None and average_stress > 3.5,
            recovery_days >= 1,
        )
    )
    if watch_signal:
        return (
            "watch_recovery",
            (
                "Recovery is mixed. Keep effort controlled and use the daily "
                "readiness recommendation before training."
            ),
            average_sleep,
            average_energy,
            average_soreness,
            average_stress,
        )
    return (
        "supportive",
        "Recent readiness check-ins generally support normal training.",
        average_sleep,
        average_energy,
        average_soreness,
        average_stress,
    )


def _exercise_exposures(
    sessions: list[WorkoutSession],
) -> dict[str, list[dict[str, Any]]]:
    exposures: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for session in sorted(sessions, key=_session_time):
        if session.get("status") != "completed":
            continue
        session_time = _session_time(session)
        for exercise in session.get("exercises", []):
            normalized = _normalize_exercise_name(exercise.get("exercise_name", ""))
            if not normalized:
                continue
            completed_reps = 0
            external_volume = 0.0
            completed_sets = 0
            for set_log in exercise.get("sets", []):
                if set_log.get("status") != "completed":
                    continue
                repetitions = set_log.get("completed_reps")
                if not isinstance(repetitions, int) or isinstance(repetitions, bool):
                    continue
                completed_sets += 1
                completed_reps += repetitions
                weight = set_log.get("weight_kg")
                if isinstance(weight, (int, float)) and not isinstance(weight, bool):
                    external_volume += float(weight) * repetitions
            if completed_sets:
                exposures[normalized].append(
                    {
                        "exercise_name": str(exercise.get("exercise_name", "")).strip(),
                        "session_time": session_time,
                        "completed_reps": float(completed_reps),
                        "external_volume_kg": round(external_volume, 2),
                    }
                )
    return exposures


def _exercise_trend(
    values: list[dict[str, Any]],
) -> ExercisePerformanceTrend:
    weighted = all(item["external_volume_kg"] > 0 for item in values)
    metric: Literal["external_volume_kg", "completed_reps"] = (
        "external_volume_kg" if weighted else "completed_reps"
    )
    scores = [float(item[metric]) for item in values]
    latest = scores[-1]
    previous = scores[-2] if len(scores) >= 2 else None
    change = None if previous is None else _percent_change(latest, previous)

    if previous is None:
        status: ExerciseTrendStatus = "baseline"
        summary = "One completed session establishes a starting point."
    elif change is not None and change >= 5.0:
        status = "improving"
        summary = "Recent completed work increased compared with the prior session."
    elif change is not None and change <= -8.0:
        status = "struggling"
        summary = (
            "Recent completed work dropped. Repeat conservatively and review "
            "readiness before progressing."
        )
    elif len(scores) >= 3 and min(scores[-3:]) > 0 and (
        (max(scores[-3:]) - min(scores[-3:])) / min(scores[-3:]) <= 0.03
    ):
        status = "possible_plateau"
        summary = (
            "The last three sessions are very similar. This may be normal, so "
            "confirm the pattern before changing the plan."
        )
    else:
        status = "stable"
        summary = "Recent completed work is broadly stable."

    return {
        "exercise_name": values[-1]["exercise_name"],
        "status": status,
        "sessions_analyzed": len(values),
        "metric": metric,
        "latest_value": round(latest, 1),
        "previous_value": None if previous is None else round(previous, 1),
        "change_percent": change,
        "summary": summary,
    }


def build_exercise_performance_trends(
    sessions: list[WorkoutSession],
    *,
    reference_time: str | datetime | None = None,
    limit: int = _MAX_EXERCISE_TRENDS,
) -> list[ExercisePerformanceTrend]:
    """Build recent exercise trends from completed sessions only."""

    if not isinstance(sessions, list):
        raise TrainingInsightsError("sessions must be a list.")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
        raise TrainingInsightsError("limit must be between 1 and 20.")
    reference = _reference_datetime(reference_time)
    lookback_start = reference - timedelta(days=_EXERCISE_LOOKBACK_DAYS)
    eligible = [
        session
        for session in sessions
        if session.get("status") == "completed"
        and _in_window(_session_time(session), lookback_start, reference)
    ]
    trends = [
        _exercise_trend(values)
        for values in _exercise_exposures(eligible).values()
    ]
    priority = {
        "struggling": 0,
        "possible_plateau": 1,
        "improving": 2,
        "stable": 3,
        "baseline": 4,
    }
    trends.sort(
        key=lambda item: (
            priority[item["status"]],
            -item["sessions_analyzed"],
            item["exercise_name"].casefold(),
        )
    )
    return trends[:limit]


def _overall_coaching(
    *,
    completed_workouts: int,
    target_workouts: int,
    adherence_percent: int,
    recovery_status: RecoveryStatus,
    exercise_trends: list[ExercisePerformanceTrend],
    has_any_data: bool,
) -> tuple[WeeklyStatus, str, str]:
    if not has_any_data:
        return (
            "insufficient_data",
            "Your weekly baseline is not ready yet",
            "Log a workout or readiness check-in to start building trends.",
        )
    if recovery_status == "recovery_priority":
        return (
            "recovery_priority",
            "Recovery deserves priority this week",
            (
                "Use today’s readiness guidance and avoid forcing progression "
                "while recovery signals remain low."
            ),
        )
    if completed_workouts >= target_workouts and any(
        item["status"] == "improving" for item in exercise_trends
    ):
        return (
            "building_momentum",
            "You are building consistent momentum",
            (
                "Keep the plan steady and use progressive-overload suggestions "
                "instead of adding unplanned extra work."
            ),
        )
    if adherence_percent >= 75:
        return (
            "on_track",
            "Your training week is on track",
            "Continue logging sets and let several sessions confirm each trend.",
        )
    return (
        "needs_consistency",
        "Consistency is the main opportunity",
        (
            "Focus on completing the next planned session rather than trying to "
            "make up missed work all at once."
        ),
    )


def build_weekly_training_insights(
    sessions: list[WorkoutSession],
    readiness_check_ins: list[ReadinessCheckIn],
    *,
    target_workouts_per_week: int,
    reference_time: str | datetime | None = None,
) -> WeeklyTrainingInsights:
    """Summarize the latest seven days against the preceding seven days."""

    if not isinstance(sessions, list):
        raise TrainingInsightsError("sessions must be a list.")
    if not isinstance(readiness_check_ins, list):
        raise TrainingInsightsError("readiness_check_ins must be a list.")
    if (
        isinstance(target_workouts_per_week, bool)
        or not isinstance(target_workouts_per_week, int)
        or not 1 <= target_workouts_per_week <= 7
    ):
        raise TrainingInsightsError(
            "target_workouts_per_week must be between 1 and 7."
        )

    reference = _reference_datetime(reference_time)
    current_start = reference - timedelta(days=_WINDOW_DAYS)
    previous_start = current_start - timedelta(days=_WINDOW_DAYS)

    current_sessions = [
        item
        for item in sessions
        if _in_window(_session_time(item), current_start, reference)
    ]
    previous_sessions = [
        item
        for item in sessions
        if previous_start <= _session_time(item) < current_start
    ]
    current_check_ins = [
        item
        for item in readiness_check_ins
        if _in_window(_check_in_time(item), current_start, reference)
    ]

    completed_workouts = sum(
        item.get("status") == "completed" for item in current_sessions
    )
    cancelled_workouts = sum(
        item.get("status") == "cancelled" for item in current_sessions
    )
    in_progress_workouts = sum(
        item.get("status") == "in_progress" for item in current_sessions
    )
    adherence_percent = min(
        100,
        round((completed_workouts / target_workouts_per_week) * 100),
    )

    completed_sets, skipped_sets, repetitions, external_volume = _weekly_totals(
        current_sessions
    )
    _, _, _, previous_external_volume = _weekly_totals(previous_sessions)
    volume_trend, volume_change = _volume_trend(
        external_volume,
        previous_external_volume,
    )

    (
        recovery_status,
        recovery_message,
        average_sleep,
        average_energy,
        average_soreness,
        average_stress,
    ) = _recovery_signal(current_check_ins)

    exercise_trends = build_exercise_performance_trends(
        sessions,
        reference_time=reference,
    )
    has_any_data = bool(current_sessions or current_check_ins)
    overall_status, headline, coaching_note = _overall_coaching(
        completed_workouts=completed_workouts,
        target_workouts=target_workouts_per_week,
        adherence_percent=adherence_percent,
        recovery_status=recovery_status,
        exercise_trends=exercise_trends,
        has_any_data=has_any_data,
    )

    return {
        "period_start": _iso(current_start),
        "period_end": _iso(reference),
        "previous_period_start": _iso(previous_start),
        "previous_period_end": _iso(current_start),
        "target_workouts": target_workouts_per_week,
        "completed_workouts": completed_workouts,
        "cancelled_workouts": cancelled_workouts,
        "in_progress_workouts": in_progress_workouts,
        "adherence_percent": adherence_percent,
        "completed_sets": completed_sets,
        "skipped_sets": skipped_sets,
        "completed_reps": repetitions,
        "external_volume_kg": round(external_volume, 1),
        "previous_external_volume_kg": round(previous_external_volume, 1),
        "volume_change_percent": volume_change,
        "volume_trend": volume_trend,
        "readiness_check_ins": len(current_check_ins),
        "average_sleep": average_sleep,
        "average_energy": average_energy,
        "average_soreness": average_soreness,
        "average_stress": average_stress,
        "recovery_status": recovery_status,
        "recovery_message": recovery_message,
        "overall_status": overall_status,
        "headline": headline,
        "coaching_note": coaching_note,
        "exercise_trends": exercise_trends,
    }


__all__ = [
    "ExercisePerformanceTrend",
    "ExerciseTrendStatus",
    "RecoveryStatus",
    "TrainingInsightsError",
    "VolumeTrendStatus",
    "WeeklyStatus",
    "WeeklyTrainingInsights",
    "build_exercise_performance_trends",
    "build_weekly_training_insights",
]
