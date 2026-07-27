"""Deterministic Streamlit tests for v0.8 workout tracking UI."""

from __future__ import annotations

import copy
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _finish_session(session: dict[str, object], *, status: str = "completed") -> dict[str, object]:
    finished = copy.deepcopy(session)
    for exercise in finished["exercises"]:  # type: ignore[index]
        for set_log in exercise["sets"]:
            set_log["status"] = "completed"
            set_log["weight_kg"] = 12.5
            set_log["completed_reps"] = 10
            set_log["actual_rir"] = 2
            set_log["completed_at"] = "2026-07-23T13:00:00+00:00"
            set_log["updated_at"] = "2026-07-23T13:00:00+00:00"
    finished["status"] = status
    finished["completed_at"] = "2026-07-23T13:00:00+00:00"
    finished["updated_at"] = "2026-07-23T13:00:00+00:00"
    return finished


class WorkoutSessionUiTests(unittest.TestCase):
    def test_no_active_plan_explains_requirement(self) -> None:
        source = """
import app.workout_session_ui as session_ui
session_ui.load_in_progress_workout_session = lambda user_id: None
session_ui.list_workout_sessions = lambda user_id, limit=5: []
session_ui.render_workout_session_section(
    user_id="test-user",
    profile_is_saved=True,
    active_plan=None,
)
"""
        app = AppTest.from_string(source).run(timeout=30)

        self.assertEqual(list(app.exception), [])
        self.assertTrue(
            any("Save a workout plan first" in item.value for item in app.info)
        )
        self.assertNotIn(
            "Start workout",
            [button.label for button in app.button],
        )

    def test_active_plan_can_start_and_render_session(self) -> None:
        source = """
import streamlit as st
import app.workout_session_ui as session_ui
from tests.test_workout_plan import build_valid_plan

session_ui.load_in_progress_workout_session = (
    lambda user_id: st.session_state.get("mock_session")
)
session_ui.list_workout_sessions = lambda user_id, limit=5: []

def fake_save(user_id, session):
    st.session_state["mock_session"] = session
    st.session_state["mock_save_user"] = user_id
    return session

session_ui.save_workout_session = fake_save
session_ui.render_workout_session_section(
    user_id="test-user",
    profile_is_saved=True,
    active_plan=build_valid_plan(),
)
"""
        app = AppTest.from_string(source).run(timeout=30)
        app.button(key="start_workout_session").click().run(timeout=30)

        self.assertEqual(list(app.exception), [])
        self.assertEqual(app.session_state["mock_save_user"], "test-user")
        self.assertTrue(
            any("Day 1: Full Body A" in item.value for item in app.subheader)
        )
        self.assertGreater(len(app.get("form")), 0)
        self.assertIn(
            "Complete workout",
            [button.label for button in app.button],
        )

    def test_pending_session_disables_completion(self) -> None:
        source = """
import app.workout_session_ui as session_ui
from tests.test_workout_session import build_valid_session

session = build_valid_session()
session_ui.load_in_progress_workout_session = lambda user_id: session
session_ui.list_workout_sessions = lambda user_id, limit=5: []
session_ui.render_workout_session_section(
    user_id="test-user",
    profile_is_saved=True,
    active_plan=None,
)
"""
        app = AppTest.from_string(source).run(timeout=30)
        complete = next(
            button for button in app.button
            if button.label == "Complete workout"
        )

        self.assertTrue(complete.disabled)
        self.assertTrue(
            any("Complete or skip every remaining set" in item.value for item in app.info)
        )

    def test_set_save_sends_completed_performance(self) -> None:
        import app.workout_session_ui as session_ui
        from tests.test_workout_session import build_valid_session

        session = build_valid_session()
        exercise = session["exercises"][0]
        set_log = exercise["sets"][0]

        with (
            patch.object(session_ui, "update_workout_set") as mock_update,
            patch.object(session_ui, "_safe_rerun_notice") as mock_notice,
        ):
            session_ui._save_set(
                user_id="test-user",
                session=session,
                exercise=exercise,
                set_log=set_log,
                status_label="Completed",
                no_external_weight=False,
                weight_kg=20.0,
                completed_reps=10,
                actual_rir=2,
                notes="Controlled reps",
            )

        mock_update.assert_called_once_with(
            "test-user",
            session["session_id"],
            exercise["exercise_log_id"],
            set_log["set_log_id"],
            status="completed",
            weight_kg=20.0,
            completed_reps=10,
            actual_rir=2,
            notes="Controlled reps",
        )
        mock_notice.assert_called_once()

    def test_previous_performance_matches_normalized_name(self) -> None:
        import app.workout_session_ui as session_ui
        from tests.test_workout_session import build_valid_session

        completed = _finish_session(build_valid_session())
        completed["exercises"][0]["exercise_name"] = "  DUMBBELL   SQUAT  "  # type: ignore[index]

        result = session_ui._find_previous_exercise_performance(
            [completed],
            "dumbbell squat",
        )

        self.assertIsNotNone(result)
        self.assertEqual(
            result[1]["exercise_name"],  # type: ignore[index]
            "  DUMBBELL   SQUAT  ",
        )

    def test_cancelled_session_is_not_previous_performance(self) -> None:
        import app.workout_session_ui as session_ui
        from tests.test_workout_session import build_valid_session

        cancelled = _finish_session(
            build_valid_session(),
            status="cancelled",
        )
        exercise_name = cancelled["exercises"][0]["exercise_name"]  # type: ignore[index]

        result = session_ui._find_previous_exercise_performance(
            [cancelled],
            exercise_name,
        )

        self.assertIsNone(result)

    def test_external_volume_uses_completed_loaded_sets_only(self) -> None:
        import app.workout_session_ui as session_ui
        from tests.test_workout_session import build_valid_session

        completed = _finish_session(build_valid_session())
        first_set = completed["exercises"][0]["sets"][0]  # type: ignore[index]
        second_set = completed["exercises"][0]["sets"][1]  # type: ignore[index]
        first_set["weight_kg"] = 20.0
        first_set["completed_reps"] = 8
        second_set["weight_kg"] = None
        for exercise in completed["exercises"]:  # type: ignore[index]
            for set_log in exercise["sets"]:
                if set_log is not first_set and set_log is not second_set:
                    set_log["status"] = "skipped"
                    set_log["weight_kg"] = None
                    set_log["completed_reps"] = None
                    set_log["actual_rir"] = None

        self.assertEqual(
            session_ui._external_volume_kg(completed),
            160.0,
        )

    def test_history_summary_and_details_render(self) -> None:
        source = """
import app.workout_session_ui as session_ui
from tests.test_workout_session import build_valid_session
from tests.test_workout_session_ui import _finish_session

completed = _finish_session(build_valid_session())
session_ui.load_in_progress_workout_session = lambda user_id: None
session_ui.list_workout_sessions = lambda user_id, limit=20: [completed]
session_ui.render_workout_session_section(
    user_id="test-user",
    profile_is_saved=True,
    active_plan=None,
)
"""
        app = AppTest.from_string(source).run(timeout=30)

        self.assertEqual(list(app.exception), [])
        self.assertTrue(
            any(item.value == "Workout history" for item in app.subheader)
        )
        metric_values = {item.label: item.value for item in app.metric}
        self.assertEqual(metric_values["Completed workouts"], "1")
        self.assertEqual(metric_values["Cancelled workouts"], "0")
        self.assertTrue(
            any("Completed · Day 1" in item.label for item in app.expander)
        )

    def test_active_session_shows_previous_performance(self) -> None:
        source = """
import app.workout_session_ui as session_ui
from tests.test_workout_session import build_valid_session
from tests.test_workout_session_ui import _finish_session

current = build_valid_session()
previous = _finish_session(build_valid_session())
previous["session_id"] = "11111111-2222-3333-4444-555555555555"
session_ui.load_in_progress_workout_session = lambda user_id: current
session_ui.list_workout_sessions = lambda user_id, limit=20: [current, previous]
session_ui.render_workout_session_section(
    user_id="test-user",
    profile_is_saved=True,
    active_plan=None,
)
"""
        app = AppTest.from_string(source).run(timeout=30)

        self.assertEqual(list(app.exception), [])
        self.assertTrue(
            any(
                "PREVIOUS PERFORMANCE" in item.value
                for item in app.caption
            )
        )

    def test_active_session_shows_progression_suggestion(self) -> None:
        source = """
import app.workout_session_ui as session_ui
from tests.test_workout_session import build_valid_session
from tests.test_workout_session_ui import _finish_session

current = build_valid_session()
previous = _finish_session(build_valid_session())
previous["session_id"] = "11111111-2222-3333-4444-555555555555"
session_ui.load_in_progress_workout_session = lambda user_id: current
session_ui.list_workout_sessions = lambda user_id, limit=20: [current, previous]
session_ui.render_workout_session_section(
    user_id="test-user",
    profile_is_saved=True,
    active_plan=None,
)
"""
        app = AppTest.from_string(source).run(timeout=30)

        self.assertEqual(list(app.exception), [])
        self.assertTrue(
            any(
                "NEXT SESSION SUGGESTION" in item.value
                for item in app.caption
            )
        )
        self.assertTrue(
            any("Add one controlled repetition" in item.value for item in app.markdown)
        )

    def test_progression_engine_is_wired_into_session_ui(self) -> None:
        source = (
            PROJECT_ROOT / "app" / "workout_session_ui.py"
        ).read_text(encoding="utf-8")

        self.assertIn(
            "from core.progressive_overload import build_progressive_overload_suggestion",
            source,
        )
        self.assertIn("NEXT SESSION SUGGESTION", source)

    def test_production_app_wires_tracking_below_workout_plan(self) -> None:
        source = (
            PROJECT_ROOT / "app" / "streamlit_app.py"
        ).read_text(encoding="utf-8")

        self.assertIn(
            "from app.workout_session_ui import render_workout_session_section",
            source,
        )
        workout_start = source.index("elif workout_tab.open:")
        coach_start = source.index("elif coach_tab.open:")
        workout_block = source[workout_start:coach_start]
        self.assertIn("render_workout_plan_section", workout_block)
        self.assertIn("render_workout_session_section", workout_block)
        self.assertNotIn("st.chat_input", workout_block)
        self.assertIn('[data-testid="stNumberInput"]', source)


if __name__ == "__main__":
    unittest.main()
