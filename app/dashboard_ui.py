from __future__ import annotations

from typing import Any

import streamlit as st


OVERVIEW_SECTION = "Overview"
WORKOUT_PLAN_SECTION = "Workout Plan"
ASK_COACH_SECTION = "Ask Coach"
MAIN_SECTION_KEY = "main_section"
WORKOUT_UI_STATE_KEY = "workout_plan_ui_state"

MAIN_SECTIONS = (
    OVERVIEW_SECTION,
    WORKOUT_PLAN_SECTION,
    ASK_COACH_SECTION,
)

NAVIGATION_LABELS = {
    OVERVIEW_SECTION: "🏠 Overview",
    WORKOUT_PLAN_SECTION: "🏋️ Training",
    ASK_COACH_SECTION: "💬 Ask Coach",
}

PROGRESSION_QUESTION = (
    "Explain how I should use progressive overload safely based on my "
    "saved profile, active workout plan, and training schedule."
)
RECOVERY_QUESTION = (
    "Give me a practical recovery checklist based on my saved goal, "
    "experience, active workout plan, and weekly training schedule."
)
RESEARCH_QUESTION = (
    "Teach me one important evidence-based fitness principle that would "
    "help me reach my saved goal."
)

STARTER_QUESTIONS = (
    "Explain my Day 1 workout.",
    "How should I progress next week?",
    "How much rest should I take between sets?",
    "Which exercise can replace an exercise I dislike?",
)


def initialize_main_section() -> str:
    """Initialize and return the selected top-level application section."""

    selected = st.session_state.get(
        MAIN_SECTION_KEY,
        OVERVIEW_SECTION,
    )

    if selected not in MAIN_SECTIONS:
        selected = OVERVIEW_SECTION

    st.session_state[MAIN_SECTION_KEY] = selected
    return selected


def open_section(
    section: str,
    *,
    pending_question: str | None = None,
    open_workout_builder: bool = False,
) -> None:
    """Navigate from a widget callback without coupling the three sections."""

    if section not in MAIN_SECTIONS:
        raise ValueError("Unknown application section.")

    st.session_state[MAIN_SECTION_KEY] = section

    if pending_question is not None:
        st.session_state.pending_question = pending_question

    if open_workout_builder:
        st.session_state[WORKOUT_UI_STATE_KEY] = "builder"


def render_main_tabs() -> tuple[Any, Any, Any]:
    """Render stateful, lazily evaluated top-level application tabs."""

    selected = initialize_main_section()
    tabs = st.tabs(
        list(MAIN_SECTIONS),
        default=selected,
        key=MAIN_SECTION_KEY,
        on_change="rerun",
    )
    return tabs[0], tabs[1], tabs[2]




def render_sidebar_navigation() -> None:
    """Render compact sidebar navigation that mirrors the main tabs."""

    selected = initialize_main_section()
    st.caption("WORKSPACE")

    for section in MAIN_SECTIONS:
        st.button(
            NAVIGATION_LABELS[section],
            use_container_width=True,
            type="primary" if selected == section else "secondary",
            key=f"sidebar_nav_{section.casefold().replace(' ', '_')}",
            on_click=open_section,
            kwargs={"section": section},
        )


def render_quick_actions(*, profile_is_saved: bool) -> None:
    """Render overview actions that route to the correct top-level section."""

    st.subheader("Quick actions")
    columns = st.columns(4)
    actions = (
        (
            "🏋️ Build my workout",
            WORKOUT_PLAN_SECTION,
            None,
            True,
        ),
        (
            "📈 Improve progression",
            ASK_COACH_SECTION,
            PROGRESSION_QUESTION,
            False,
        ),
        (
            "🛌 Review recovery",
            ASK_COACH_SECTION,
            RECOVERY_QUESTION,
            False,
        ),
        (
            "🔎 Explain research",
            ASK_COACH_SECTION,
            RESEARCH_QUESTION,
            False,
        ),
    )

    for index, (label, section, question, open_builder) in enumerate(
        actions
    ):
        columns[index].button(
            label,
            use_container_width=True,
            disabled=not profile_is_saved,
            key=f"quick_action_{index}",
            on_click=open_section,
            kwargs={
                "section": section,
                "pending_question": question,
                "open_workout_builder": open_builder,
            },
        )


def render_ask_coach_intro() -> None:
    """Render the prominent coach heading and capability summary."""

    st.subheader("Ask your GymCoachAI")
    st.write(
        "Ask about your active plan, exercise technique, progression, "
        "recovery, nutrition education, or fitness research."
    )


def render_starter_questions(
    messages: list[dict[str, Any]],
    *,
    profile_is_saved: bool,
) -> None:
    """Offer useful coach prompts until the user starts a conversation."""

    has_user_message = any(
        str(message.get("role", "")) == "user"
        for message in messages
    )

    if has_user_message:
        return

    st.caption("Try a starter question")
    columns = st.columns(2)

    for index, question in enumerate(STARTER_QUESTIONS):
        columns[index % 2].button(
            question,
            use_container_width=True,
            disabled=not profile_is_saved,
            key=f"coach_starter_{index}",
            on_click=open_section,
            kwargs={
                "section": ASK_COACH_SECTION,
                "pending_question": question,
            },
        )


__all__ = [
    "ASK_COACH_SECTION",
    "MAIN_SECTION_KEY",
    "NAVIGATION_LABELS",
    "OVERVIEW_SECTION",
    "STARTER_QUESTIONS",
    "WORKOUT_PLAN_SECTION",
    "initialize_main_section",
    "open_section",
    "render_ask_coach_intro",
    "render_main_tabs",
    "render_quick_actions",
    "render_sidebar_navigation",
    "render_starter_questions",
]
