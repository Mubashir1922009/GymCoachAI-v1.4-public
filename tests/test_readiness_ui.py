"""Focused Streamlit tests for v0.9 daily-readiness UI."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class ReadinessUiTests(unittest.TestCase):
    def test_unsaved_profile_explains_requirement(self) -> None:
        source = """
import app.readiness_ui as readiness_ui
readiness_ui.render_readiness_section(
    user_id="test-user",
    profile_is_saved=False,
    planned_session_minutes=60,
)
"""
        app = AppTest.from_string(source).run(timeout=30)

        self.assertEqual(list(app.exception), [])
        self.assertTrue(
            any("Save a fitness profile" in item.value for item in app.info)
        )
        self.assertEqual(len(app.get("form")), 0)

    def test_latest_recommendation_renders(self) -> None:
        source = """
import app.readiness_ui as readiness_ui
from core.readiness import create_readiness_check_in

check_in = create_readiness_check_in(
    user_id="test-user",
    sleep_quality=5,
    energy_level=5,
    soreness_level=0,
    stress_level=1,
    available_minutes=60,
    planned_session_minutes=60,
    checked_at="2026-07-25T06:00:00+00:00",
)
readiness_ui.load_latest_readiness_check_in = lambda user_id: check_in
readiness_ui.render_readiness_section(
    user_id="test-user",
    profile_is_saved=True,
    planned_session_minutes=60,
)
"""
        app = AppTest.from_string(source).run(timeout=30)

        self.assertEqual(list(app.exception), [])
        self.assertTrue(
            any(item.value == "Train as planned" for item in app.success)
        )
        metric_values = {item.label: item.value for item in app.metric}
        self.assertEqual(metric_values["Session"], "60 min")
        self.assertEqual(metric_values["Planned volume"], "100%")
        self.assertEqual(metric_values["Extra RIR"], "No change")

    def test_recovery_recommendation_uses_warning(self) -> None:
        source = """
import app.readiness_ui as readiness_ui
from core.readiness import create_readiness_check_in

check_in = create_readiness_check_in(
    user_id="test-user",
    sleep_quality=5,
    energy_level=5,
    soreness_level=0,
    stress_level=1,
    available_minutes=60,
    planned_session_minutes=60,
    has_pain_or_illness=True,
    checked_at="2026-07-25T06:00:00+00:00",
)
readiness_ui.load_latest_readiness_check_in = lambda user_id: check_in
readiness_ui.render_readiness_section(
    user_id="test-user",
    profile_is_saved=True,
    planned_session_minutes=60,
)
"""
        app = AppTest.from_string(source).run(timeout=30)

        self.assertEqual(list(app.exception), [])
        self.assertTrue(
            any(item.value == "Pause training today" for item in app.warning)
        )
        metric_values = {item.label: item.value for item in app.metric}
        self.assertEqual(metric_values["Session"], "Recovery")
        self.assertEqual(metric_values["Planned volume"], "0%")

    def test_save_check_in_persists_valid_snapshot(self) -> None:
        import app.readiness_ui as readiness_ui

        with (
            patch.object(readiness_ui, "save_readiness_check_in") as mock_save,
            patch.object(readiness_ui, "_safe_rerun_notice") as mock_notice,
        ):
            readiness_ui._save_check_in(
                user_id="test-user",
                planned_session_minutes=60,
                sleep_quality=4,
                energy_level=4,
                soreness_level=1,
                stress_level=2,
                available_minutes=55,
                has_pain_or_illness=False,
                notes="Ready",
            )

        mock_save.assert_called_once()
        saved_user_id, saved_check_in = mock_save.call_args.args
        self.assertEqual(saved_user_id, "test-user")
        self.assertEqual(saved_check_in["user_id"], "test-user")
        self.assertEqual(saved_check_in["available_minutes"], 55)
        self.assertEqual(
            saved_check_in["recommendation"]["action"],
            "train_as_planned",
        )
        mock_notice.assert_called_once()

    def test_streamlit_app_integrates_readiness_before_logging(self) -> None:
        source = (PROJECT_ROOT / "app" / "streamlit_app.py").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            "from app.readiness_ui import render_readiness_section",
            source,
        )
        readiness_position = source.index("render_readiness_section(")
        session_position = source.index("render_workout_session_section(")
        self.assertLess(readiness_position, session_position)
        self.assertIn(
            'planned_session_minutes=active_profile["session_minutes"]',
            source,
        )


if __name__ == "__main__":
    unittest.main()
