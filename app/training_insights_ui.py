"""Streamlit presentation for deterministic weekly training insights."""

from __future__ import annotations

from datetime import datetime

import streamlit as st

from core.training_insights import (
    ExercisePerformanceTrend,
    TrainingInsightsError,
    WeeklyTrainingInsights,
    build_weekly_training_insights,
)
from storage.readiness_check_ins import list_readiness_check_ins
from storage.workout_sessions import list_workout_sessions


_STATUS_LABELS = {
    "baseline": "Baseline",
    "improving": "Improving",
    "stable": "Stable",
    "possible_plateau": "Possible plateau",
    "struggling": "Needs attention",
}

_STATUS_ICONS = {
    "baseline": "•",
    "improving": "↗",
    "stable": "→",
    "possible_plateau": "≈",
    "struggling": "↘",
}

_VOLUME_LABELS = {
    "increased": "Increased",
    "stable": "Stable",
    "decreased": "Decreased",
    "new_baseline": "New baseline",
    "insufficient_data": "Not enough data",
}


def _format_volume(value: float) -> str:
    return f"{value:,.0f} kg" if value else "0 kg"


def _format_average(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f} / 5"


def _format_trend_value(trend: ExercisePerformanceTrend, value: float) -> str:
    if trend["metric"] == "external_volume_kg":
        return f"{value:,.0f} kg"
    return f"{value:,.0f} reps"


def _render_overall_status(insights: WeeklyTrainingInsights) -> None:
    message = f"**{insights['headline']}** — {insights['coaching_note']}"
    if insights["overall_status"] in {"building_momentum", "on_track"}:
        st.success(message)
    elif insights["overall_status"] == "recovery_priority":
        st.warning(message)
    else:
        st.info(message)


def _render_exercise_trend(trend: ExercisePerformanceTrend) -> None:
    icon = _STATUS_ICONS[trend["status"]]
    label = _STATUS_LABELS[trend["status"]]
    st.markdown(f"**{icon} {trend['exercise_name']} · {label}**")

    latest = _format_trend_value(trend, trend["latest_value"])
    if trend["previous_value"] is None:
        comparison = f"Latest: {latest}"
    else:
        previous = _format_trend_value(trend, trend["previous_value"])
        change = trend["change_percent"]
        change_text = "" if change is None else f" · {change:+.1f}%"
        comparison = f"Latest: {latest} · Previous: {previous}{change_text}"
    st.caption(
        f"{comparison} · {trend['sessions_analyzed']} session(s) analysed"
    )
    st.write(trend["summary"])


def render_training_insights_section(
    *,
    user_id: str,
    profile_is_saved: bool,
    target_workouts_per_week: int,
    reference_time: str | datetime | None = None,
) -> WeeklyTrainingInsights | None:
    """Render the user's latest weekly training and recovery summary."""

    st.subheader("Weekly training insights")
    st.caption(
        "A descriptive seven-day summary from completed workouts and readiness "
        "check-ins. Trends do not automatically change your plan."
    )

    if not profile_is_saved:
        st.info("Save a fitness profile to build weekly training insights.")
        return None

    try:
        sessions = list_workout_sessions(user_id, limit=100)
        check_ins = list_readiness_check_ins(user_id, limit=30)
        insights = build_weekly_training_insights(
            sessions,
            check_ins,
            target_workouts_per_week=target_workouts_per_week,
            reference_time=reference_time,
        )
    except (ValueError, TrainingInsightsError):
        st.warning(
            "Weekly insights could not be calculated safely from the saved data."
        )
        return None
    except Exception:
        st.warning("Weekly training history is temporarily unavailable.")
        return None

    _render_overall_status(insights)

    metric_columns = st.columns(4)
    metric_columns[0].metric(
        "Workouts completed",
        f"{insights['completed_workouts']} / {insights['target_workouts']}",
    )
    metric_columns[1].metric(
        "Weekly adherence",
        f"{insights['adherence_percent']}%",
    )
    metric_columns[2].metric(
        "Completed sets",
        str(insights["completed_sets"]),
    )
    metric_columns[3].metric(
        "External volume",
        _format_volume(insights["external_volume_kg"]),
    )

    st.caption(
        f"Also recorded: {insights['cancelled_workouts']} cancelled workout(s), "
        f"{insights['in_progress_workouts']} in progress, "
        f"{insights['skipped_sets']} skipped set(s), and "
        f"{insights['completed_reps']} completed repetition(s)."
    )

    with st.expander("Volume and recovery detail", expanded=False):
        st.markdown(
            f"**External-load volume trend:** "
            f"{_VOLUME_LABELS[insights['volume_trend']]}"
        )
        if insights["volume_change_percent"] is not None:
            st.caption(
                f"{insights['volume_change_percent']:+.1f}% compared with the "
                "preceding seven days. Bodyweight work is counted in repetitions, "
                "not estimated as kilograms."
            )
        else:
            st.caption(
                "A comparison will appear after both seven-day periods contain "
                "recorded external-load work."
            )

        st.markdown(f"**Recovery signal:** {insights['recovery_status'].replace('_', ' ').title()}")
        st.write(insights["recovery_message"])
        if insights["readiness_check_ins"]:
            readiness_columns = st.columns(4)
            readiness_columns[0].metric(
                "Average sleep", _format_average(insights["average_sleep"])
            )
            readiness_columns[1].metric(
                "Average energy", _format_average(insights["average_energy"])
            )
            readiness_columns[2].metric(
                "Average soreness", _format_average(insights["average_soreness"])
            )
            readiness_columns[3].metric(
                "Average stress", _format_average(insights["average_stress"])
            )
            st.caption(
                f"Based on {insights['readiness_check_ins']} readiness check-in(s)."
            )

    with st.expander("Exercise performance trends", expanded=False):
        if not insights["exercise_trends"]:
            st.caption(
                "Complete and log exercises in at least one workout to establish "
                "performance baselines."
            )
        else:
            for index, trend in enumerate(insights["exercise_trends"]):
                if index:
                    st.divider()
                _render_exercise_trend(trend)

    st.caption(
        "Treat a plateau or drop as a pattern to watch, not proof that something "
        "is wrong. Readiness, exercise technique, and normal day-to-day variation "
        "can affect a single session."
    )
    return insights


__all__ = ["render_training_insights_section"]
