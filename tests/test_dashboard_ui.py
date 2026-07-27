from __future__ import annotations

import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

from app.dashboard_ui import NAVIGATION_LABELS, STARTER_QUESTIONS


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class DashboardNavigationTests(unittest.TestCase):

    def test_sidebar_navigation_routes_to_training(self) -> None:
        source = """
import streamlit as st
from app.dashboard_ui import render_main_tabs, render_sidebar_navigation

with st.sidebar:
    render_sidebar_navigation()
overview, workout, coach = render_main_tabs()
if overview.open:
    with overview:
        st.write("OVERVIEW CONTENT")
elif workout.open:
    with workout:
        st.write("TRAINING CONTENT")
elif coach.open:
    with coach:
        st.write("COACH CONTENT")
"""
        app = AppTest.from_string(source).run(timeout=30)
        app.button(key="sidebar_nav_workout_plan").click().run(timeout=30)

        self.assertEqual(app.session_state["main_section"], "Workout Plan")
        self.assertTrue(
            any("TRAINING CONTENT" in item.value for item in app.markdown)
        )

    def test_sidebar_navigation_labels_are_clear(self) -> None:
        self.assertEqual(
            NAVIGATION_LABELS,
            {
                "Overview": "🏠 Overview",
                "Workout Plan": "🏋️ Training",
                "Ask Coach": "💬 Ask Coach",
            },
        )

    def test_build_action_routes_to_workout_section(self) -> None:
        source = """
import streamlit as st
from app.dashboard_ui import render_main_tabs, render_quick_actions

overview, workout, coach = render_main_tabs()
if overview.open:
    with overview:
        render_quick_actions(profile_is_saved=True)
        st.write("OVERVIEW CONTENT")
elif workout.open:
    with workout:
        st.write("WORKOUT CONTENT")
elif coach.open:
    with coach:
        st.write("COACH CONTENT")
"""
        app = AppTest.from_string(source).run(timeout=30)

        self.assertTrue(
            any("OVERVIEW CONTENT" in item.value for item in app.markdown)
        )
        app.button(key="quick_action_0").click().run(timeout=30)

        self.assertTrue(
            any("WORKOUT CONTENT" in item.value for item in app.markdown)
        )
        self.assertEqual(
            app.session_state["workout_plan_ui_state"],
            "builder",
        )

    def test_coach_quick_action_routes_and_queues_question(self) -> None:
        source = """
import streamlit as st
from app.dashboard_ui import render_main_tabs, render_quick_actions

overview, workout, coach = render_main_tabs()
if overview.open:
    with overview:
        render_quick_actions(profile_is_saved=True)
elif workout.open:
    with workout:
        st.write("WORKOUT CONTENT")
elif coach.open:
    with coach:
        st.write("COACH CONTENT")
"""
        app = AppTest.from_string(source).run(timeout=30)

        app.button(key="quick_action_1").click().run(timeout=30)

        self.assertTrue(
            any("COACH CONTENT" in item.value for item in app.markdown)
        )
        self.assertIn(
            "progressive overload",
            app.session_state["pending_question"],
        )

    def test_ask_coach_is_prominent_and_owns_chat_input(self) -> None:
        source = """
import streamlit as st
from app.dashboard_ui import (
    ASK_COACH_SECTION,
    render_ask_coach_intro,
    render_main_tabs,
)

if "main_section" not in st.session_state:
    st.session_state.main_section = ASK_COACH_SECTION

overview, workout, coach = render_main_tabs()
if overview.open:
    with overview:
        st.write("OVERVIEW CONTENT")
elif workout.open:
    with workout:
        st.write("WORKOUT CONTENT")
elif coach.open:
    with coach:
        render_ask_coach_intro()
        with st.container(border=True):
            st.chat_input("Ask the coach", key="test_coach_input")
"""
        app = AppTest.from_string(source).run(timeout=30)

        self.assertEqual(len(app.chat_input), 1)
        self.assertTrue(
            any(
                "Ask your GymCoachAI" in item.value
                for item in app.subheader
            )
        )
        self.assertFalse(
            any("WORKOUT CONTENT" in item.value for item in app.markdown)
        )

    def test_workout_section_has_no_chat_input(self) -> None:
        source = """
import streamlit as st
from app.dashboard_ui import (
    WORKOUT_PLAN_SECTION,
    render_main_tabs,
)

if "main_section" not in st.session_state:
    st.session_state.main_section = WORKOUT_PLAN_SECTION

overview, workout, coach = render_main_tabs()
if overview.open:
    with overview:
        st.write("OVERVIEW CONTENT")
elif workout.open:
    with workout:
        st.write("WORKOUT CONTENT")
elif coach.open:
    with coach:
        st.chat_input("Ask the coach")
"""
        app = AppTest.from_string(source).run(timeout=30)

        self.assertEqual(len(app.chat_input), 0)
        self.assertTrue(
            any("WORKOUT CONTENT" in item.value for item in app.markdown)
        )

    def test_production_app_wires_sections_once_and_preserves_chat(self) -> None:
        app_source = (
            PROJECT_ROOT / "app" / "streamlit_app.py"
        ).read_text(encoding="utf-8")
        workout_source = (
            PROJECT_ROOT / "app" / "workout_plan_ui.py"
        ).read_text(encoding="utf-8")
        workout_start = app_source.index("elif workout_tab.open:")
        coach_start = app_source.index("elif coach_tab.open:")
        workout_branch = app_source[workout_start:coach_start]
        coach_branch = app_source[coach_start:]

        self.assertEqual(
            app_source.count("render_workout_plan_section("),
            1,
        )
        self.assertEqual(
            app_source.count("render_onboarding_progress("),
            1,
        )
        self.assertIn("render_sidebar_navigation()", app_source)
        self.assertIn('"1 · Workout plan"', workout_branch)
        self.assertIn('"2 · Readiness"', workout_branch)
        self.assertIn('"3 · Weekly insights"', workout_branch)
        self.assertIn('"4 · Workout tracker"', workout_branch)
        self.assertEqual(app_source.count("st.chat_input("), 1)
        self.assertNotIn("st.chat_input(", workout_branch)
        self.assertIn("render_workout_plan_section(", workout_branch)
        self.assertIn("render_ask_coach_intro()", coach_branch)
        self.assertIn("st.chat_input(", coach_branch)
        self.assertIn("Clear conversation", coach_branch)
        self.assertNotIn("messages", workout_source)

    def test_starter_questions_match_acceptance_prompts(self) -> None:
        self.assertEqual(
            STARTER_QUESTIONS,
            (
                "Explain my Day 1 workout.",
                "How should I progress next week?",
                "How much rest should I take between sets?",
                "Which exercise can replace an exercise I dislike?",
            ),
        )


class DashboardCssTests(unittest.TestCase):
    def test_input_contrast_css_uses_scoped_streamlit_selectors(self) -> None:
        source = (
            PROJECT_ROOT / "app" / "streamlit_app.py"
        ).read_text(encoding="utf-8")

        for selector in (
            '[data-testid="stTextInputRootElement"]',
            '[data-testid="stTextAreaRootElement"]',
            '[data-testid="stChatInputTextArea"]',
            '[data-testid="stSelectbox"] [role="group"]',
            '[data-testid="stMultiSelect"]',
        ):
            self.assertIn(selector, source)

        self.assertNotIn(".stApp span", source)
        self.assertNotIn("\ninput,\ntextarea,", source)
        self.assertIn("caret-color: #38bdf8", source)
        self.assertIn("input:-webkit-autofill", source)
        self.assertIn("input:disabled", source)
        self.assertIn(
            '[data-testid="stExpander"] summary {\n'
            "    background: #0d1b2e !important;",
            source,
        )
        self.assertEqual(source.count("unsafe_allow_html=True"), 1)
        self.assertIn("<style>", source)


if __name__ == "__main__":
    unittest.main()
