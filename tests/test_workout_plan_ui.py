from __future__ import annotations

import unittest

from streamlit.testing.v1 import AppTest


class WorkoutPlanUiTests(unittest.TestCase):
    def test_valid_plan_renders_without_streamlit_exceptions(self) -> None:
        source = """
from app.workout_plan_ui import render_workout_plan
from tests.test_workout_plan import build_valid_plan

render_workout_plan(build_valid_plan())
"""

        app = AppTest.from_string(source).run(timeout=30)

        self.assertEqual(list(app.exception), [])
        self.assertGreaterEqual(len(app.subheader), 1)
        self.assertGreaterEqual(len(app.expander), 1)

    def test_builder_inputs_render_once_with_explicit_keys(self) -> None:
        source = """
import app.workout_plan_ui as workout_ui
from tests.test_workout_plan import fake_profile

workout_ui.load_active_workout_plan = lambda user_id: None
workout_ui.render_workout_plan_section(
    user_id="test-user",
    profile=fake_profile(),
    profile_is_saved=True,
)
"""

        app = AppTest.from_string(source).run(timeout=30)

        self.assertEqual(list(app.exception), [])
        self.assertEqual(len(app.get("form")), 1)
        self.assertEqual(
            [widget.key for widget in app.text_input],
            [
                "workout_plan_title_input",
                "workout_plan_training_priority_input",
                "workout_plan_preferred_split_input",
            ],
        )
        self.assertEqual(
            [widget.key for widget in app.text_area],
            [
                "workout_plan_preferred_exercises_input",
                "workout_plan_disliked_exercises_input",
                "workout_plan_additional_limitations_input",
            ],
        )
        self.assertEqual(
            app.session_state["workout_plan_ui_state"],
            "builder",
        )

    def test_generating_state_has_one_status_and_no_form(self) -> None:
        source = """
import streamlit as st
import app.workout_plan_ui as workout_ui
from tests.test_workout_plan import fake_profile

workout_ui.load_active_workout_plan = lambda user_id: None

def held_generation(**kwargs):
    st.session_state["mock_generation_calls"] = (
        st.session_state.get("mock_generation_calls", 0) + 1
    )
    st.write("MOCK_GENERATION_HELD")
    st.stop()

workout_ui.generate_workout_plan = held_generation
workout_ui.render_workout_plan_section(
    user_id="test-user",
    profile=fake_profile(),
    profile_is_saved=True,
)
"""

        app = AppTest.from_string(source).run(timeout=30)
        next(
            button
            for button in app.button
            if button.label == "Generate draft plan"
        ).click().run(timeout=30)

        self.assertEqual(list(app.exception), [])
        self.assertEqual(len(app.status), 1)
        self.assertEqual(len(app.get("form")), 0)
        self.assertEqual(app.session_state["mock_generation_calls"], 1)
        self.assertEqual(
            app.session_state["workout_plan_ui_state"],
            "generating",
        )

    def test_one_submit_snapshots_inputs_and_produces_one_draft(
        self,
    ) -> None:
        source = """
import streamlit as st
import app.workout_plan_ui as workout_ui
from tests.test_workout_plan import build_valid_plan, fake_profile

workout_ui.load_active_workout_plan = lambda user_id: None

def successful_generation(**kwargs):
    st.session_state["mock_generation_calls"] = (
        st.session_state.get("mock_generation_calls", 0) + 1
    )
    st.session_state["mock_preferences"] = kwargs["preferences"]
    return build_valid_plan()

workout_ui.generate_workout_plan = successful_generation
workout_ui.render_workout_plan_section(
    user_id="test-user",
    profile=fake_profile(),
    profile_is_saved=True,
)
"""

        app = AppTest.from_string(source).run(timeout=30)
        app.text_input(
            key="workout_plan_title_input"
        ).input("Snapshot Title")
        app.text_area(
            key="workout_plan_disliked_exercises_input"
        ).input("Burpees")
        next(
            button
            for button in app.button
            if button.label == "Generate draft plan"
        ).click().run(timeout=30)

        self.assertEqual(list(app.exception), [])
        self.assertEqual(app.session_state["mock_generation_calls"], 1)
        self.assertEqual(
            app.session_state["mock_preferences"]["title"],
            "Snapshot Title",
        )
        self.assertEqual(
            app.session_state["mock_preferences"][
                "disliked_exercises"
            ],
            "Burpees",
        )
        self.assertEqual(
            app.session_state["workout_plan_ui_state"],
            "draft",
        )
        self.assertEqual(len(app.get("form")), 0)
        self.assertEqual(
            sum(
                heading.value == "Review your draft"
                for heading in app.subheader
            ),
            1,
        )

    def test_generation_failure_keeps_active_plan_and_is_retryable(
        self,
    ) -> None:
        source = """
import streamlit as st
import app.workout_plan_ui as workout_ui
from tests.test_workout_plan import build_valid_plan, fake_profile
from tools.workout import WorkoutPlanGenerationError

active_plan = build_valid_plan()
workout_ui.load_active_workout_plan = lambda user_id: active_plan

if "workout_plan_ui_state" not in st.session_state:
    st.session_state["workout_plan_ui_state"] = "builder"
if "mock_save_calls" not in st.session_state:
    st.session_state["mock_save_calls"] = 0

def forbidden_save(**kwargs):
    st.session_state["mock_save_calls"] += 1
    raise AssertionError("A generation failure must not save.")

def failed_generation(**kwargs):
    st.session_state["mock_generation_calls"] = (
        st.session_state.get("mock_generation_calls", 0) + 1
    )
    raise WorkoutPlanGenerationError(
        "The provider returned invalid JSON after one safe repair.",
        category="invalid_json",
        exception_type="JSONDecodeError",
        validation_codes=("json.invalid",),
        finish_reason="stop",
    )

workout_ui.save_workout_plan = forbidden_save
workout_ui.generate_workout_plan = failed_generation
workout_ui.render_workout_plan_section(
    user_id="test-user",
    profile=fake_profile(),
    profile_is_saved=True,
)
"""

        app = AppTest.from_string(source).run(timeout=30)
        next(
            button
            for button in app.button
            if button.label == "Generate draft plan"
        ).click().run(timeout=30)

        self.assertEqual(list(app.exception), [])
        self.assertEqual(app.session_state["mock_generation_calls"], 1)
        self.assertEqual(app.session_state["mock_save_calls"], 0)
        self.assertEqual(
            app.session_state["workout_plan_ui_state"],
            "builder",
        )
        self.assertEqual(len(app.get("form")), 1)
        self.assertEqual(
            [error.value for error in app.error],
            [
                "The provider returned invalid JSON after one safe "
                "repair."
            ],
        )
        self.assertIn(
            "Your active plan",
            [heading.value for heading in app.subheader],
        )
        self.assertIn(
            "Foundational Strength",
            [heading.value for heading in app.subheader],
        )
        self.assertIn(
            "Retry generation",
            [button.label for button in app.button],
        )
        self.assertIn(
            "Technical details",
            [expander.label for expander in app.expander],
        )
        self.assertTrue(
            any(
                "Failure category: invalid_json" in markdown.value
                for markdown in app.markdown
            )
        )

    def test_interrupted_rerun_does_not_repeat_provider_request(
        self,
    ) -> None:
        source = """
import streamlit as st
import app.workout_plan_ui as workout_ui
from tests.test_workout_plan import fake_profile

workout_ui.load_active_workout_plan = lambda user_id: None

def interrupted_generation(**kwargs):
    st.session_state["mock_generation_calls"] = (
        st.session_state.get("mock_generation_calls", 0) + 1
    )
    st.rerun()

workout_ui.generate_workout_plan = interrupted_generation
workout_ui.render_workout_plan_section(
    user_id="test-user",
    profile=fake_profile(),
    profile_is_saved=True,
)
"""

        app = AppTest.from_string(source).run(timeout=30)
        next(
            button
            for button in app.button
            if button.label == "Generate draft plan"
        ).click().run(timeout=30)

        self.assertEqual(list(app.exception), [])
        self.assertEqual(app.session_state["mock_generation_calls"], 1)
        self.assertEqual(
            app.session_state["workout_plan_ui_state"],
            "builder",
        )
        self.assertEqual(len(app.get("form")), 1)
        self.assertEqual(len(app.status), 0)
        self.assertIn(
            "Retry generation",
            [button.label for button in app.button],
        )
        self.assertTrue(
            any(
                "interrupted" in error.value.casefold()
                for error in app.error
            )
        )

    def test_discard_transitions_out_of_draft_without_saving(
        self,
    ) -> None:
        source = """
import streamlit as st
import app.workout_plan_ui as workout_ui
from tests.test_workout_plan import build_valid_plan, fake_profile

workout_ui.load_active_workout_plan = lambda user_id: None
if "mock_save_calls" not in st.session_state:
    st.session_state["mock_save_calls"] = 0

def successful_generation(**kwargs):
    return build_valid_plan()

def forbidden_save(**kwargs):
    st.session_state["mock_save_calls"] += 1

workout_ui.generate_workout_plan = successful_generation
workout_ui.save_workout_plan = forbidden_save
workout_ui.render_workout_plan_section(
    user_id="test-user",
    profile=fake_profile(),
    profile_is_saved=True,
)
"""

        app = AppTest.from_string(source).run(timeout=30)
        next(
            button
            for button in app.button
            if button.label == "Generate draft plan"
        ).click().run(timeout=30)
        next(
            button
            for button in app.button
            if button.label == "Discard draft"
        ).click().run(timeout=30)

        self.assertEqual(list(app.exception), [])
        self.assertEqual(app.session_state["mock_save_calls"], 0)
        self.assertEqual(
            app.session_state["workout_plan_ui_state"],
            "active_plan",
        )
        self.assertEqual(len(app.get("form")), 0)
        self.assertIn(
            "Build my workout",
            [button.label for button in app.button],
        )


if __name__ == "__main__":
    unittest.main()
