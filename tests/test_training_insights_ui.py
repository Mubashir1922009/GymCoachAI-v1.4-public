"""Focused Streamlit tests for v0.9 weekly training insights UI."""

from __future__ import annotations

import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _insights(*, recovery: bool = False, trends: bool = True):
    exercise_trends = []
    if trends:
        exercise_trends = [
            {
                "exercise_name": "Dumbbell Bench Press",
                "status": "improving",
                "sessions_analyzed": 2,
                "metric": "external_volume_kg",
                "latest_value": 220.0,
                "previous_value": 200.0,
                "change_percent": 10.0,
                "summary": "Recent completed work increased.",
            }
        ]
    return {
        "period_start": "2026-07-21T12:00:00+00:00",
        "period_end": "2026-07-28T12:00:00+00:00",
        "previous_period_start": "2026-07-14T12:00:00+00:00",
        "previous_period_end": "2026-07-21T12:00:00+00:00",
        "target_workouts": 4,
        "completed_workouts": 3,
        "cancelled_workouts": 1,
        "in_progress_workouts": 0,
        "adherence_percent": 75,
        "completed_sets": 18,
        "skipped_sets": 2,
        "completed_reps": 144,
        "external_volume_kg": 2200.0,
        "previous_external_volume_kg": 2000.0,
        "volume_change_percent": 10.0,
        "volume_trend": "increased",
        "readiness_check_ins": 3,
        "average_sleep": 4.0,
        "average_energy": 4.0,
        "average_soreness": 1.7,
        "average_stress": 2.0,
        "recovery_status": "recovery_priority" if recovery else "supportive",
        "recovery_message": (
            "Several recovery signals are low."
            if recovery
            else "Recent readiness supports normal training."
        ),
        "overall_status": "recovery_priority" if recovery else "on_track",
        "headline": (
            "Recovery deserves priority this week"
            if recovery
            else "Your training week is on track"
        ),
        "coaching_note": "Keep the plan steady and review several sessions.",
        "exercise_trends": exercise_trends,
    }


class TrainingInsightsUiTests(unittest.TestCase):
    def test_unsaved_profile_explains_requirement(self) -> None:
        source = """
import app.training_insights_ui as insights_ui
insights_ui.render_training_insights_section(
    user_id="test-user",
    profile_is_saved=False,
    target_workouts_per_week=4,
)
"""
        app = AppTest.from_string(source).run(timeout=30)
        self.assertEqual(list(app.exception), [])
        self.assertTrue(
            any("Save a fitness profile" in item.value for item in app.info)
        )
        self.assertEqual(len(app.metric), 0)

    def test_weekly_metrics_and_success_message_render(self) -> None:
        source = f"""
import app.training_insights_ui as insights_ui
insights = {repr(_insights())}
insights_ui.list_workout_sessions = lambda user_id, limit=100: []
insights_ui.list_readiness_check_ins = lambda user_id, limit=30: []
insights_ui.build_weekly_training_insights = lambda *args, **kwargs: insights
insights_ui.render_training_insights_section(
    user_id="test-user",
    profile_is_saved=True,
    target_workouts_per_week=4,
)
"""
        app = AppTest.from_string(source).run(timeout=30)
        self.assertEqual(list(app.exception), [])
        self.assertTrue(
            any("training week is on track" in item.value for item in app.success)
        )
        metrics = {item.label: item.value for item in app.metric}
        self.assertEqual(metrics["Workouts completed"], "3 / 4")
        self.assertEqual(metrics["Weekly adherence"], "75%")
        self.assertEqual(metrics["Completed sets"], "18")
        self.assertEqual(metrics["External volume"], "2,200 kg")

    def test_recovery_priority_uses_warning(self) -> None:
        source = f"""
import app.training_insights_ui as insights_ui
insights = {repr(_insights(recovery=True))}
insights_ui.list_workout_sessions = lambda user_id, limit=100: []
insights_ui.list_readiness_check_ins = lambda user_id, limit=30: []
insights_ui.build_weekly_training_insights = lambda *args, **kwargs: insights
insights_ui.render_training_insights_section(
    user_id="test-user",
    profile_is_saved=True,
    target_workouts_per_week=4,
)
"""
        app = AppTest.from_string(source).run(timeout=30)
        self.assertEqual(list(app.exception), [])
        self.assertTrue(
            any("Recovery deserves priority" in item.value for item in app.warning)
        )

    def test_empty_exercise_trends_show_baseline_guidance(self) -> None:
        source = f"""
import app.training_insights_ui as insights_ui
insights = {repr(_insights(trends=False))}
insights_ui.list_workout_sessions = lambda user_id, limit=100: []
insights_ui.list_readiness_check_ins = lambda user_id, limit=30: []
insights_ui.build_weekly_training_insights = lambda *args, **kwargs: insights
insights_ui.render_training_insights_section(
    user_id="test-user",
    profile_is_saved=True,
    target_workouts_per_week=4,
)
"""
        app = AppTest.from_string(source).run(timeout=30)
        self.assertEqual(list(app.exception), [])
        captions = [item.value for item in app.caption]
        self.assertTrue(
            any("establish performance baselines" in value for value in captions)
        )

    def test_storage_failure_is_safe(self) -> None:
        source = """
import app.training_insights_ui as insights_ui
def fail(*args, **kwargs):
    raise RuntimeError("database unavailable")
insights_ui.list_workout_sessions = fail
insights_ui.render_training_insights_section(
    user_id="test-user",
    profile_is_saved=True,
    target_workouts_per_week=4,
)
"""
        app = AppTest.from_string(source).run(timeout=30)
        self.assertEqual(list(app.exception), [])
        self.assertTrue(
            any("temporarily unavailable" in item.value for item in app.warning)
        )

    def test_streamlit_app_integrates_insights_between_readiness_and_logging(self) -> None:
        source = (PROJECT_ROOT / "app" / "streamlit_app.py").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            "from app.training_insights_ui import render_training_insights_section",
            source,
        )
        readiness_position = source.index("render_readiness_section(")
        insights_position = source.index("render_training_insights_section(")
        session_position = source.index("render_workout_session_section(")
        self.assertLess(readiness_position, insights_position)
        self.assertLess(insights_position, session_position)
        self.assertIn(
            'target_workouts_per_week=active_profile["training_days_per_week"]',
            source,
        )


if __name__ == "__main__":
    unittest.main()
