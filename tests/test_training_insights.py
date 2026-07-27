"""Deterministic tests for v0.9 weekly training insights."""

from __future__ import annotations

import copy
import unittest
from datetime import datetime
from uuid import uuid4

from core.readiness import create_readiness_check_in
from core.training_insights import (
    TrainingInsightsError,
    build_exercise_performance_trends,
    build_weekly_training_insights,
)
from core.workout_session import (
    build_workout_session_from_plan,
    validate_workout_session,
)
from tests.test_workout_plan import build_valid_plan


REFERENCE = "2026-07-28T12:00:00+00:00"


def _session(
    timestamp: str,
    *,
    status: str = "completed",
    exercise_name: str = "Dumbbell Bench Press",
    weight_kg: float | None = 10.0,
    reps: int = 10,
    completed_sets: int = 1,
):
    plan = build_valid_plan()
    plan["plan_id"] = str(uuid4())
    plan["created_at"] = timestamp
    plan["updated_at"] = timestamp
    session = build_workout_session_from_plan(
        plan,
        1,
        session_id=str(uuid4()),
        timestamp=timestamp,
    )
    session["exercises"][0]["exercise_name"] = exercise_name

    if status == "in_progress":
        return session

    for exercise in session["exercises"]:
        for set_log in exercise["sets"]:
            set_log["status"] = "skipped"
            set_log["weight_kg"] = None
            set_log["completed_reps"] = None
            set_log["actual_rir"] = None
            set_log["completed_at"] = timestamp
            set_log["updated_at"] = timestamp

    for set_log in session["exercises"][0]["sets"][:completed_sets]:
        set_log["status"] = "completed"
        set_log["weight_kg"] = weight_kg
        set_log["completed_reps"] = reps
        set_log["actual_rir"] = 2
        set_log["completed_at"] = timestamp
        set_log["updated_at"] = timestamp

    session["status"] = status
    session["completed_at"] = timestamp
    session["updated_at"] = timestamp
    return validate_workout_session(session)


def _readiness(
    timestamp: str,
    *,
    sleep: int = 4,
    energy: int = 4,
    soreness: int = 1,
    stress: int = 2,
    pain: bool = False,
):
    return create_readiness_check_in(
        user_id="test-user",
        sleep_quality=sleep,
        energy_level=energy,
        soreness_level=soreness,
        stress_level=stress,
        available_minutes=60,
        planned_session_minutes=60,
        has_pain_or_illness=pain,
        checked_at=timestamp,
        check_in_id=str(uuid4()),
    )


class WeeklyTrainingInsightsTests(unittest.TestCase):
    def test_target_workouts_must_be_between_one_and_seven(self) -> None:
        with self.assertRaisesRegex(TrainingInsightsError, "between 1 and 7"):
            build_weekly_training_insights(
                [], [], target_workouts_per_week=0, reference_time=REFERENCE
            )

    def test_boolean_target_is_rejected(self) -> None:
        with self.assertRaises(TrainingInsightsError):
            build_weekly_training_insights(
                [], [], target_workouts_per_week=True, reference_time=REFERENCE
            )

    def test_reference_time_must_include_timezone(self) -> None:
        with self.assertRaisesRegex(TrainingInsightsError, "timezone"):
            build_weekly_training_insights(
                [],
                [],
                target_workouts_per_week=3,
                reference_time=datetime(2026, 7, 28, 12, 0),
            )

    def test_empty_history_returns_baseline_message(self) -> None:
        result = build_weekly_training_insights(
            [], [], target_workouts_per_week=3, reference_time=REFERENCE
        )
        self.assertEqual(result["overall_status"], "insufficient_data")
        self.assertEqual(result["completed_workouts"], 0)
        self.assertEqual(result["exercise_trends"], [])

    def test_completed_workouts_and_adherence_are_counted(self) -> None:
        sessions = [
            _session("2026-07-27T10:00:00+00:00"),
            _session("2026-07-25T10:00:00+00:00"),
        ]
        result = build_weekly_training_insights(
            sessions, [], target_workouts_per_week=4, reference_time=REFERENCE
        )
        self.assertEqual(result["completed_workouts"], 2)
        self.assertEqual(result["adherence_percent"], 50)

    def test_adherence_is_capped_at_one_hundred_percent(self) -> None:
        sessions = [
            _session(f"2026-07-{day:02d}T10:00:00+00:00")
            for day in (22, 23, 24, 25)
        ]
        result = build_weekly_training_insights(
            sessions, [], target_workouts_per_week=3, reference_time=REFERENCE
        )
        self.assertEqual(result["adherence_percent"], 100)

    def test_cancelled_and_in_progress_workouts_are_reported_separately(self) -> None:
        sessions = [
            _session("2026-07-27T10:00:00+00:00", status="cancelled"),
            _session("2026-07-26T10:00:00+00:00", status="in_progress"),
        ]
        result = build_weekly_training_insights(
            sessions, [], target_workouts_per_week=3, reference_time=REFERENCE
        )
        self.assertEqual(result["cancelled_workouts"], 1)
        self.assertEqual(result["in_progress_workouts"], 1)
        self.assertEqual(result["completed_workouts"], 0)

    def test_completed_sets_reps_and_external_volume_are_summed(self) -> None:
        sessions = [
            _session(
                "2026-07-27T10:00:00+00:00",
                weight_kg=12.5,
                reps=8,
                completed_sets=2,
            )
        ]
        result = build_weekly_training_insights(
            sessions, [], target_workouts_per_week=3, reference_time=REFERENCE
        )
        self.assertEqual(result["completed_sets"], 2)
        self.assertEqual(result["completed_reps"], 16)
        self.assertEqual(result["external_volume_kg"], 200.0)
        self.assertGreater(result["skipped_sets"], 0)

    def test_external_volume_increase_is_detected(self) -> None:
        sessions = [
            _session("2026-07-27T10:00:00+00:00", weight_kg=12.0),
            _session("2026-07-18T10:00:00+00:00", weight_kg=10.0),
        ]
        result = build_weekly_training_insights(
            sessions, [], target_workouts_per_week=3, reference_time=REFERENCE
        )
        self.assertEqual(result["volume_trend"], "increased")
        self.assertEqual(result["volume_change_percent"], 20.0)

    def test_external_volume_stability_is_detected(self) -> None:
        sessions = [
            _session("2026-07-27T10:00:00+00:00", weight_kg=10.5),
            _session("2026-07-18T10:00:00+00:00", weight_kg=10.0),
        ]
        result = build_weekly_training_insights(
            sessions, [], target_workouts_per_week=3, reference_time=REFERENCE
        )
        self.assertEqual(result["volume_trend"], "stable")
        self.assertEqual(result["volume_change_percent"], 5.0)

    def test_external_volume_drop_is_detected(self) -> None:
        sessions = [
            _session("2026-07-27T10:00:00+00:00", weight_kg=8.0),
            _session("2026-07-18T10:00:00+00:00", weight_kg=10.0),
        ]
        result = build_weekly_training_insights(
            sessions, [], target_workouts_per_week=3, reference_time=REFERENCE
        )
        self.assertEqual(result["volume_trend"], "decreased")
        self.assertEqual(result["volume_change_percent"], -20.0)

    def test_first_weighted_week_creates_new_baseline(self) -> None:
        result = build_weekly_training_insights(
            [_session("2026-07-27T10:00:00+00:00")],
            [],
            target_workouts_per_week=3,
            reference_time=REFERENCE,
        )
        self.assertEqual(result["volume_trend"], "new_baseline")
        self.assertIsNone(result["volume_change_percent"])

    def test_readiness_averages_are_calculated(self) -> None:
        check_ins = [
            _readiness(
                "2026-07-27T06:00:00+00:00",
                sleep=5,
                energy=4,
                soreness=1,
                stress=2,
            ),
            _readiness(
                "2026-07-26T06:00:00+00:00",
                sleep=3,
                energy=2,
                soreness=3,
                stress=4,
            ),
        ]
        result = build_weekly_training_insights(
            [], check_ins, target_workouts_per_week=3, reference_time=REFERENCE
        )
        self.assertEqual(result["readiness_check_ins"], 2)
        self.assertEqual(result["average_sleep"], 4.0)
        self.assertEqual(result["average_energy"], 3.0)
        self.assertEqual(result["average_soreness"], 2.0)
        self.assertEqual(result["average_stress"], 3.0)

    def test_pain_or_illness_prioritises_recovery(self) -> None:
        result = build_weekly_training_insights(
            [],
            [_readiness("2026-07-27T06:00:00+00:00", pain=True)],
            target_workouts_per_week=3,
            reference_time=REFERENCE,
        )
        self.assertEqual(result["recovery_status"], "recovery_priority")
        self.assertEqual(result["overall_status"], "recovery_priority")

    def test_mixed_recovery_signal_is_flagged_for_attention(self) -> None:
        result = build_weekly_training_insights(
            [],
            [
                _readiness(
                    "2026-07-27T06:00:00+00:00",
                    sleep=2,
                    energy=3,
                    soreness=3,
                    stress=3,
                )
            ],
            target_workouts_per_week=3,
            reference_time=REFERENCE,
        )
        self.assertEqual(result["recovery_status"], "watch_recovery")

    def test_supportive_recovery_signal_is_detected(self) -> None:
        result = build_weekly_training_insights(
            [],
            [_readiness("2026-07-27T06:00:00+00:00")],
            target_workouts_per_week=3,
            reference_time=REFERENCE,
        )
        self.assertEqual(result["recovery_status"], "supportive")

    def test_old_and_future_entries_are_ignored_from_weekly_counts(self) -> None:
        sessions = [
            _session("2026-07-27T10:00:00+00:00"),
            _session("2026-07-10T10:00:00+00:00"),
            _session("2026-07-30T10:00:00+00:00"),
        ]
        result = build_weekly_training_insights(
            sessions, [], target_workouts_per_week=3, reference_time=REFERENCE
        )
        self.assertEqual(result["completed_workouts"], 1)

    def test_input_history_is_not_mutated(self) -> None:
        sessions = [_session("2026-07-27T10:00:00+00:00")]
        check_ins = [_readiness("2026-07-27T06:00:00+00:00")]
        original_sessions = copy.deepcopy(sessions)
        original_check_ins = copy.deepcopy(check_ins)
        build_weekly_training_insights(
            sessions, check_ins, target_workouts_per_week=3, reference_time=REFERENCE
        )
        self.assertEqual(sessions, original_sessions)
        self.assertEqual(check_ins, original_check_ins)


class ExercisePerformanceTrendTests(unittest.TestCase):
    def test_one_session_establishes_baseline(self) -> None:
        trends = build_exercise_performance_trends(
            [_session("2026-07-27T10:00:00+00:00")],
            reference_time=REFERENCE,
        )
        self.assertEqual(trends[0]["status"], "baseline")
        self.assertIsNone(trends[0]["previous_value"])

    def test_weighted_work_increase_is_improving(self) -> None:
        trends = build_exercise_performance_trends(
            [
                _session("2026-07-24T10:00:00+00:00", weight_kg=10.0),
                _session("2026-07-27T10:00:00+00:00", weight_kg=11.0),
            ],
            reference_time=REFERENCE,
        )
        self.assertEqual(trends[0]["metric"], "external_volume_kg")
        self.assertEqual(trends[0]["status"], "improving")
        self.assertEqual(trends[0]["change_percent"], 10.0)

    def test_bodyweight_work_uses_completed_repetitions(self) -> None:
        trends = build_exercise_performance_trends(
            [
                _session(
                    "2026-07-24T10:00:00+00:00",
                    exercise_name="Push-up",
                    weight_kg=None,
                    reps=10,
                ),
                _session(
                    "2026-07-27T10:00:00+00:00",
                    exercise_name=" push-UP ",
                    weight_kg=None,
                    reps=12,
                ),
            ],
            reference_time=REFERENCE,
        )
        self.assertEqual(trends[0]["metric"], "completed_reps")
        self.assertEqual(trends[0]["status"], "improving")

    def test_small_change_is_stable(self) -> None:
        trends = build_exercise_performance_trends(
            [
                _session("2026-07-24T10:00:00+00:00", weight_kg=10.0),
                _session("2026-07-27T10:00:00+00:00", weight_kg=10.4),
            ],
            reference_time=REFERENCE,
        )
        self.assertEqual(trends[0]["status"], "stable")

    def test_three_similar_sessions_are_possible_plateau(self) -> None:
        trends = build_exercise_performance_trends(
            [
                _session("2026-07-22T10:00:00+00:00", weight_kg=10.0),
                _session("2026-07-24T10:00:00+00:00", weight_kg=10.1),
                _session("2026-07-27T10:00:00+00:00", weight_kg=10.0),
            ],
            reference_time=REFERENCE,
        )
        self.assertEqual(trends[0]["status"], "possible_plateau")

    def test_clear_drop_is_struggling(self) -> None:
        trends = build_exercise_performance_trends(
            [
                _session("2026-07-24T10:00:00+00:00", weight_kg=10.0),
                _session("2026-07-27T10:00:00+00:00", weight_kg=8.0),
            ],
            reference_time=REFERENCE,
        )
        self.assertEqual(trends[0]["status"], "struggling")

    def test_cancelled_session_is_excluded(self) -> None:
        trends = build_exercise_performance_trends(
            [
                _session("2026-07-24T10:00:00+00:00", weight_kg=10.0),
                _session(
                    "2026-07-27T10:00:00+00:00",
                    status="cancelled",
                    weight_kg=20.0,
                ),
            ],
            reference_time=REFERENCE,
        )
        self.assertEqual(trends[0]["sessions_analyzed"], 1)
        self.assertEqual(trends[0]["status"], "baseline")

    def test_old_exercise_sessions_are_excluded(self) -> None:
        trends = build_exercise_performance_trends(
            [_session("2026-06-01T10:00:00+00:00")],
            reference_time=REFERENCE,
        )
        self.assertEqual(trends, [])

    def test_limit_is_validated(self) -> None:
        with self.assertRaisesRegex(TrainingInsightsError, "limit"):
            build_exercise_performance_trends(
                [], reference_time=REFERENCE, limit=0
            )


if __name__ == "__main__":
    unittest.main()
