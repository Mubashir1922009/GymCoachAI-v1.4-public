"""Deterministic tests for v0.9 daily-readiness coaching."""

from __future__ import annotations

import copy
import unittest
from datetime import datetime, timezone
from uuid import uuid4

from core.readiness import (
    ReadinessValidationError,
    build_adaptive_recommendation,
    create_readiness_check_in,
    validate_readiness_check_in,
    validate_recommendation,
)


CHECKED_AT = "2026-07-25T06:00:00+00:00"


def build_valid_check_in() -> dict[str, object]:
    return create_readiness_check_in(
        user_id="test-user",
        sleep_quality=4,
        energy_level=4,
        soreness_level=1,
        stress_level=2,
        available_minutes=60,
        planned_session_minutes=60,
        notes="Ready to train",
        checked_at=CHECKED_AT,
        check_in_id="11111111-2222-3333-4444-555555555555",
    )


class AdaptiveRecommendationTests(unittest.TestCase):
    def test_high_readiness_trains_as_planned(self) -> None:
        result = build_adaptive_recommendation(
            sleep_quality=5,
            energy_level=5,
            soreness_level=0,
            stress_level=1,
            available_minutes=75,
            planned_session_minutes=60,
        )
        self.assertEqual(result["action"], "train_as_planned")
        self.assertEqual(result["recommended_minutes"], 60)
        self.assertEqual(result["volume_scale"], 1.0)
        self.assertEqual(result["rir_adjustment"], 0)

    def test_moderate_readiness_reduces_volume(self) -> None:
        result = build_adaptive_recommendation(
            sleep_quality=3,
            energy_level=3,
            soreness_level=3,
            stress_level=3,
            available_minutes=60,
            planned_session_minutes=60,
        )
        self.assertEqual(result["action"], "reduce_volume")
        self.assertEqual(result["recommended_minutes"], 45)
        self.assertEqual(result["volume_scale"], 0.75)
        self.assertEqual(result["rir_adjustment"], 1)

    def test_low_readiness_uses_light_session(self) -> None:
        result = build_adaptive_recommendation(
            sleep_quality=2,
            energy_level=3,
            soreness_level=3,
            stress_level=4,
            available_minutes=45,
            planned_session_minutes=60,
        )
        self.assertEqual(result["action"], "light_session")
        self.assertEqual(result["recommended_minutes"], 30)
        self.assertEqual(result["volume_scale"], 0.5)
        self.assertEqual(result["rir_adjustment"], 2)

    def test_very_low_energy_recommends_recovery(self) -> None:
        result = build_adaptive_recommendation(
            sleep_quality=4,
            energy_level=1,
            soreness_level=1,
            stress_level=2,
            available_minutes=60,
            planned_session_minutes=60,
        )
        self.assertEqual(result["action"], "recovery_day")
        self.assertEqual(result["recommended_minutes"], 0)
        self.assertEqual(result["volume_scale"], 0.0)

    def test_pain_or_illness_has_safety_priority(self) -> None:
        result = build_adaptive_recommendation(
            sleep_quality=5,
            energy_level=5,
            soreness_level=0,
            stress_level=1,
            available_minutes=60,
            planned_session_minutes=60,
            has_pain_or_illness=True,
        )
        self.assertEqual(result["action"], "recovery_day")
        self.assertIn("trusted adult", result["safety_note"])

    def test_short_time_window_uses_light_session(self) -> None:
        result = build_adaptive_recommendation(
            sleep_quality=5,
            energy_level=5,
            soreness_level=0,
            stress_level=1,
            available_minutes=20,
            planned_session_minutes=60,
        )
        self.assertEqual(result["action"], "light_session")
        self.assertEqual(result["recommended_minutes"], 20)

    def test_available_time_caps_reduced_session(self) -> None:
        result = build_adaptive_recommendation(
            sleep_quality=4,
            energy_level=4,
            soreness_level=2,
            stress_level=3,
            available_minutes=35,
            planned_session_minutes=60,
        )
        self.assertEqual(result["action"], "reduce_volume")
        self.assertEqual(result["recommended_minutes"], 35)

    def test_boolean_is_not_accepted_as_score(self) -> None:
        with self.assertRaises(ReadinessValidationError):
            build_adaptive_recommendation(
                sleep_quality=True,  # type: ignore[arg-type]
                energy_level=4,
                soreness_level=1,
                stress_level=2,
                available_minutes=60,
                planned_session_minutes=60,
            )

    def test_out_of_range_value_is_rejected(self) -> None:
        with self.assertRaisesRegex(ReadinessValidationError, "sleep_quality"):
            build_adaptive_recommendation(
                sleep_quality=6,
                energy_level=4,
                soreness_level=1,
                stress_level=2,
                available_minutes=60,
                planned_session_minutes=60,
            )


class ReadinessCheckInValidationTests(unittest.TestCase):
    def test_create_check_in_is_deterministic_with_fixed_ids(self) -> None:
        check_in = build_valid_check_in()
        self.assertEqual(
            check_in["check_in_id"],
            "11111111-2222-3333-4444-555555555555",
        )
        self.assertEqual(check_in["checked_at"], CHECKED_AT)
        self.assertEqual(check_in["recommendation"]["action"], "train_as_planned")

    def test_datetime_is_normalized_to_utc(self) -> None:
        check_in = create_readiness_check_in(
            user_id="test-user",
            sleep_quality=4,
            energy_level=4,
            soreness_level=1,
            stress_level=2,
            available_minutes=60,
            planned_session_minutes=60,
            checked_at=datetime(2026, 7, 25, 8, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(check_in["checked_at"], "2026-07-25T08:00:00+00:00")

    def test_generated_id_is_valid_uuid(self) -> None:
        check_in = create_readiness_check_in(
            user_id="test-user",
            sleep_quality=4,
            energy_level=4,
            soreness_level=1,
            stress_level=2,
            available_minutes=60,
            planned_session_minutes=60,
        )
        self.assertIsNotNone(uuid4().__class__(check_in["check_in_id"]))

    def test_missing_field_is_rejected(self) -> None:
        check_in = build_valid_check_in()
        del check_in["energy_level"]
        with self.assertRaisesRegex(ReadinessValidationError, "missing required"):
            validate_readiness_check_in(check_in)

    def test_unknown_field_is_rejected(self) -> None:
        check_in = build_valid_check_in()
        check_in["extra"] = "not allowed"
        with self.assertRaisesRegex(ReadinessValidationError, "unsupported"):
            validate_readiness_check_in(check_in)

    def test_naive_timestamp_is_rejected(self) -> None:
        check_in = build_valid_check_in()
        check_in["checked_at"] = "2026-07-25T08:00:00"
        with self.assertRaisesRegex(ReadinessValidationError, "timezone"):
            validate_readiness_check_in(check_in)

    def test_non_utc_timestamp_is_rejected(self) -> None:
        check_in = build_valid_check_in()
        check_in["checked_at"] = "2026-07-25T08:00:00+05:00"
        with self.assertRaisesRegex(ReadinessValidationError, "UTC"):
            validate_readiness_check_in(check_in)

    def test_long_notes_are_rejected(self) -> None:
        check_in = build_valid_check_in()
        check_in["notes"] = "x" * 1001
        with self.assertRaisesRegex(ReadinessValidationError, "too long"):
            validate_readiness_check_in(check_in)

    def test_invalid_recommendation_action_is_rejected(self) -> None:
        recommendation = copy.deepcopy(build_valid_check_in()["recommendation"])
        recommendation["action"] = "push_harder"
        with self.assertRaisesRegex(ReadinessValidationError, "not supported"):
            validate_recommendation(recommendation)

    def test_recovery_recommendation_must_have_zero_volume(self) -> None:
        recommendation = copy.deepcopy(build_valid_check_in()["recommendation"])
        recommendation["action"] = "recovery_day"
        recommendation["recommended_minutes"] = 30
        recommendation["volume_scale"] = 0.5
        with self.assertRaisesRegex(ReadinessValidationError, "zero minutes"):
            validate_recommendation(recommendation)

    def test_check_in_validation_returns_clean_copy(self) -> None:
        original = build_valid_check_in()
        original["notes"] = "  Ready to train  "
        validated = validate_readiness_check_in(original)
        self.assertEqual(validated["notes"], "Ready to train")
        self.assertIsNot(validated, original)


if __name__ == "__main__":
    unittest.main()
