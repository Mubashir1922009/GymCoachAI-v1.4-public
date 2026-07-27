from __future__ import annotations

import unittest

from streamlit.testing.v1 import AppTest


class OnboardingUiTests(unittest.TestCase):
    def test_profile_step_points_to_sidebar_without_navigation_button(self) -> None:
        source = """
from core.onboarding import build_onboarding_progress
from app.onboarding_ui import render_onboarding_progress

progress = build_onboarding_progress(
    profile_is_saved=False,
    active_plan_is_saved=False,
    readiness_check_in_count=0,
    completed_workout_count=0,
)
render_onboarding_progress(progress)
"""
        app = AppTest.from_string(source).run(timeout=30)

        self.assertTrue(
            any("Your coaching setup" in item.value for item in app.subheader)
        )
        self.assertTrue(
            any("Fitness profile form" in item.value for item in app.caption)
        )
        self.assertEqual(len(app.button), 0)

    def test_plan_action_routes_to_training_builder(self) -> None:
        source = """
import streamlit as st
from app.dashboard_ui import render_main_tabs
from app.onboarding_ui import render_onboarding_progress
from core.onboarding import build_onboarding_progress

progress = build_onboarding_progress(
    profile_is_saved=True,
    active_plan_is_saved=False,
    readiness_check_in_count=0,
    completed_workout_count=0,
)
render_onboarding_progress(progress)
overview, workout, coach = render_main_tabs()
if workout.open:
    with workout:
        st.write("TRAINING OPEN")
"""
        app = AppTest.from_string(source).run(timeout=30)
        app.button(key="onboarding_next_action").click().run(timeout=30)

        self.assertEqual(app.session_state["main_section"], "Workout Plan")
        self.assertEqual(
            app.session_state["workout_plan_ui_state"],
            "builder",
        )
        self.assertTrue(
            any("TRAINING OPEN" in item.value for item in app.markdown)
        )

    def test_readiness_action_routes_without_forcing_builder(self) -> None:
        source = """
import streamlit as st
from app.onboarding_ui import render_onboarding_progress
from core.onboarding import build_onboarding_progress

st.session_state.workout_plan_ui_state = "active"
progress = build_onboarding_progress(
    profile_is_saved=True,
    active_plan_is_saved=True,
    readiness_check_in_count=0,
    completed_workout_count=0,
)
render_onboarding_progress(progress)
"""
        app = AppTest.from_string(source).run(timeout=30)
        app.button(key="onboarding_next_action").click().run(timeout=30)

        self.assertEqual(app.session_state["main_section"], "Workout Plan")
        self.assertEqual(
            app.session_state["workout_plan_ui_state"],
            "active",
        )

    def test_complete_setup_has_training_workspace_action(self) -> None:
        source = """
from app.onboarding_ui import render_onboarding_progress
from core.onboarding import build_onboarding_progress

progress = build_onboarding_progress(
    profile_is_saved=True,
    active_plan_is_saved=True,
    readiness_check_in_count=1,
    completed_workout_count=1,
)
render_onboarding_progress(progress)
"""
        app = AppTest.from_string(source).run(timeout=30)

        self.assertTrue(
            any("Coaching setup complete" in item.value for item in app.subheader)
        )
        self.assertEqual(
            app.button(key="onboarding_complete_action").label,
            "Open training workspace",
        )

    def test_progress_renders_all_four_steps(self) -> None:
        source = """
from app.onboarding_ui import render_onboarding_progress
from core.onboarding import build_onboarding_progress

progress = build_onboarding_progress(
    profile_is_saved=True,
    active_plan_is_saved=True,
    readiness_check_in_count=1,
    completed_workout_count=0,
)
render_onboarding_progress(progress)
"""
        app = AppTest.from_string(source).run(timeout=30)
        rendered = "\n".join(item.value for item in app.markdown)

        for title in (
            "Save your fitness profile",
            "Create an active workout plan",
            "Complete a readiness check-in",
            "Log your first completed workout",
        ):
            self.assertIn(title, rendered)


if __name__ == "__main__":
    unittest.main()
