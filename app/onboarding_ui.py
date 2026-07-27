"""Streamlit presentation for the GymCoachAI setup journey."""

from __future__ import annotations

import streamlit as st

from app.dashboard_ui import WORKOUT_PLAN_SECTION, open_section
from core.onboarding import OnboardingProgress, OnboardingStep


def _render_step(step: OnboardingStep, position: int) -> None:
    icon = "✅" if step["completed"] else str(position)
    state = "Complete" if step["completed"] else "Not complete"

    with st.container(border=True):
        st.markdown(f"**{icon} · {step['title']}**")
        st.caption(step["description"])
        st.caption(state)


def _render_next_action(progress: OnboardingProgress) -> None:
    next_step = progress["next_step"]

    if next_step is None:
        st.success(
            "Setup complete. Your profile, plan, readiness history, and "
            "workout tracking are ready."
        )
        st.button(
            "Open training workspace",
            type="primary",
            use_container_width=True,
            key="onboarding_complete_action",
            on_click=open_section,
            kwargs={"section": WORKOUT_PLAN_SECTION},
        )
        return

    st.info(f"Next step: {next_step['title']}")

    if next_step["action_section"] is None:
        st.caption(
            "Use the Fitness profile form in the sidebar. Coaching tools "
            "unlock after a valid profile is saved."
        )
        return

    st.button(
        next_step["action_label"],
        type="primary",
        use_container_width=True,
        key="onboarding_next_action",
        on_click=open_section,
        kwargs={
            "section": next_step["action_section"],
            "open_workout_builder": next_step["open_workout_builder"],
        },
    )


def render_onboarding_progress(progress: OnboardingProgress) -> None:
    """Render setup progress and one clear next action."""

    with st.container(border=True):
        title_columns = st.columns([3, 1])
        title_columns[0].subheader(
            "Your coaching setup"
            if not progress["is_complete"]
            else "Coaching setup complete"
        )
        title_columns[0].caption(
            "Complete these steps once to unlock the full training workflow."
        )
        title_columns[1].metric(
            "Progress",
            f"{progress['completed_steps']} / {progress['total_steps']}",
        )

        st.progress(
            progress["completion_percent"] / 100,
            text=f"{progress['completion_percent']}% complete",
        )

        columns = st.columns(2)
        for index, step in enumerate(progress["steps"], start=1):
            with columns[(index - 1) % 2]:
                _render_step(step, index)

        _render_next_action(progress)


__all__ = ["render_onboarding_progress"]
