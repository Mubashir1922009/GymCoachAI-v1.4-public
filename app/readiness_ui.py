"""Streamlit daily-readiness check-in for GymCoachAI v0.9."""

from __future__ import annotations

from datetime import datetime

import streamlit as st

from core.readiness import (
    ReadinessCheckIn,
    ReadinessValidationError,
    create_readiness_check_in,
)
from storage.readiness_check_ins import (
    load_latest_readiness_check_in,
    save_readiness_check_in,
)


READINESS_NOTICE_KEY = "readiness_notice"
READINESS_ERROR_KEY = "readiness_error"

_ACTION_LABELS = {
    "train_as_planned": "Train as planned",
    "reduce_volume": "Reduced volume",
    "light_session": "Light session",
    "recovery_day": "Recovery day",
}


def _format_timestamp(value: str) -> str:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return "Unknown time"
    return parsed.strftime("%b %d, %Y at %H:%M UTC")


def _show_notice() -> None:
    notice = st.session_state.pop(READINESS_NOTICE_KEY, None)
    error = st.session_state.pop(READINESS_ERROR_KEY, None)
    if notice:
        st.success(notice)
    if error:
        st.error(error)


def _safe_rerun_notice(message: str) -> None:
    st.session_state[READINESS_NOTICE_KEY] = message
    st.rerun()


def _safe_rerun_error(message: str) -> None:
    st.session_state[READINESS_ERROR_KEY] = message
    st.rerun()


def _save_check_in(
    *,
    user_id: str,
    planned_session_minutes: int,
    sleep_quality: int,
    energy_level: int,
    soreness_level: int,
    stress_level: int,
    available_minutes: int,
    has_pain_or_illness: bool,
    notes: str,
) -> None:
    try:
        check_in = create_readiness_check_in(
            user_id=user_id,
            sleep_quality=sleep_quality,
            energy_level=energy_level,
            soreness_level=soreness_level,
            stress_level=stress_level,
            available_minutes=available_minutes,
            planned_session_minutes=planned_session_minutes,
            has_pain_or_illness=has_pain_or_illness,
            notes=notes,
        )
        save_readiness_check_in(user_id, check_in)
    except (ValueError, ReadinessValidationError):
        _safe_rerun_error(
            "The readiness check-in could not be saved. Review the values and try again."
        )
        return
    except Exception:
        _safe_rerun_error("Readiness storage is temporarily unavailable.")
        return
    _safe_rerun_notice("Readiness check-in saved and recommendation updated.")


def _render_recommendation(check_in: ReadinessCheckIn) -> None:
    recommendation = check_in["recommendation"]
    action = recommendation["action"]

    with st.container(border=True):
        st.caption(
            "LATEST READINESS RECOMMENDATION · "
            f"{_format_timestamp(check_in['checked_at'])}"
        )
        if action == "train_as_planned":
            st.success(recommendation["title"])
        elif action == "recovery_day":
            st.warning(recommendation["title"])
        else:
            st.info(recommendation["title"])

        st.write(recommendation["summary"])

        metrics = st.columns(3)
        metrics[0].metric(
            "Session",
            (
                "Recovery"
                if recommendation["recommended_minutes"] == 0
                else f"{recommendation['recommended_minutes']} min"
            ),
        )
        metrics[1].metric(
            "Planned volume",
            f"{round(recommendation['volume_scale'] * 100)}%",
        )
        metrics[2].metric(
            "Extra RIR",
            (
                "No change"
                if recommendation["rir_adjustment"] == 0
                else f"+{recommendation['rir_adjustment']}"
            ),
        )

        st.markdown("**Why this recommendation**")
        for reason in recommendation["reasons"]:
            st.write(f"• {reason}")

        st.caption(f"Safety: {recommendation['safety_note']}")
        st.caption(
            "This suggestion applies only to the next session and does not "
            "change your saved workout plan."
        )


def render_readiness_section(
    *,
    user_id: str,
    profile_is_saved: bool,
    planned_session_minutes: int,
) -> ReadinessCheckIn | None:
    """Render the readiness form and newest adaptive recommendation."""

    st.header("Daily Readiness")
    st.caption(
        "Check sleep, energy, soreness, stress, and available time before training."
    )
    _show_notice()

    if not profile_is_saved:
        st.info("Save a fitness profile before using readiness coaching.")
        return None

    try:
        latest = load_latest_readiness_check_in(user_id)
    except (ValueError, ReadinessValidationError):
        st.error("The latest readiness check-in could not be loaded safely.")
        latest = None
    except Exception:
        st.error("Readiness storage is temporarily unavailable.")
        latest = None

    with st.form("daily_readiness_form"):
        first_row = st.columns(2)
        sleep_quality = first_row[0].slider(
            "Sleep quality",
            min_value=1,
            max_value=5,
            value=3,
            help="1 = very poor, 5 = excellent",
        )
        energy_level = first_row[1].slider(
            "Energy level",
            min_value=1,
            max_value=5,
            value=3,
            help="1 = very low, 5 = very high",
        )

        second_row = st.columns(2)
        soreness_level = second_row[0].slider(
            "Muscle soreness",
            min_value=0,
            max_value=5,
            value=2,
            help="0 = none, 5 = severe",
        )
        stress_level = second_row[1].slider(
            "Stress level",
            min_value=1,
            max_value=5,
            value=3,
            help="1 = low, 5 = very high",
        )

        available_default = max(10, min(int(planned_session_minutes), 180))
        available_minutes = st.slider(
            "Time available today",
            min_value=10,
            max_value=180,
            value=available_default,
            step=5,
            format="%d minutes",
        )
        has_pain_or_illness = st.checkbox(
            "I have new, sharp, or worsening pain, or I feel unwell",
            help=(
                "GymCoachAI will recommend pausing training rather than "
                "trying to diagnose the problem."
            ),
        )
        notes = st.text_area(
            "Optional readiness notes",
            placeholder="Example: poor sleep after studying late",
            max_chars=1_000,
        )
        submitted = st.form_submit_button(
            "Get today’s recommendation",
            type="primary",
            use_container_width=True,
        )

    if submitted:
        _save_check_in(
            user_id=user_id,
            planned_session_minutes=planned_session_minutes,
            sleep_quality=sleep_quality,
            energy_level=energy_level,
            soreness_level=soreness_level,
            stress_level=stress_level,
            available_minutes=available_minutes,
            has_pain_or_illness=has_pain_or_illness,
            notes=notes,
        )

    if latest is None:
        st.caption("Complete the check-in to receive today’s recommendation.")
    else:
        _render_recommendation(latest)

    return latest


__all__ = ["render_readiness_section"]
