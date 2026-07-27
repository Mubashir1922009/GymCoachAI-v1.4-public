from __future__ import annotations

import copy
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tools import llm
from tools.workout import (
    WorkoutPlanGenerationError,
    build_workout_plan_prompt,
    generate_workout_plan,
)


def _traceback_locals_contain(
    error: BaseException,
    marker: str,
) -> bool:
    """Return whether a traceback frame still retains a private marker."""

    traceback = error.__traceback__
    while traceback is not None:
        module_name = str(
            traceback.tb_frame.f_globals.get("__name__", "")
        )
        if module_name.startswith("tools."):
            for value in traceback.tb_frame.f_locals.values():
                try:
                    representation = repr(value)
                except Exception:
                    continue
                if marker in representation:
                    return True
        traceback = traceback.tb_next
    return False


def _profile() -> dict[str, object]:
    return {
        "name": "Test User",
        "age": 29,
        "goal": "general_fitness",
        "experience_level": "beginner",
        "training_days_per_week": 2,
        "session_minutes": 45,
        "equipment": ["dumbbells", "bench"],
        "limitations": ["Avoid high-impact jumping"],
        "notes": "",
    }


def _preferences() -> dict[str, object]:
    return {
        "title": "Steady Two-Day Plan",
        "training_priority": "Build consistent technique",
        "preferred_split": "Full body",
        "disliked_exercises": ["Burpees"],
        "preferred_exercises": ["Goblet squat"],
        "additional_limitations": ["No jumping"],
    }


def _exercise(
    *,
    order: int,
    name: str,
    movement_pattern: str,
    muscles: list[str],
    equipment: list[str],
) -> dict[str, object]:
    return {
        "order": order,
        "name": name,
        "movement_pattern": movement_pattern,
        "primary_muscles": muscles,
        "secondary_muscles": [],
        "equipment": equipment,
        "sets": 2,
        "rep_min": 8,
        "rep_max": 12,
        "rest_seconds": 90,
        "target_rir": 3,
        "tempo": "Controlled",
        "instructions": "Move smoothly and keep a stable position.",
        "safety_notes": "Use a comfortable range of motion.",
        "substitutions": ["Supported bodyweight variation"],
    }


def _valid_raw_plan() -> dict[str, object]:
    return {
        "title": "Model title",
        "split_name": "Two-day full body",
        "summary": "A conservative plan for consistent full-body training.",
        "progression_strategy": (
            "Add one repetition when every set feels controlled; add a small "
            "amount of resistance only after reaching the top of the range."
        ),
        "recovery_guidance": (
            "Leave at least one rest day between sessions and prioritize sleep."
        ),
        "safety_notes": (
            "Use controlled technique and seek qualified guidance when needed."
        ),
        "days": [
            {
                "day_number": 1,
                "name": "Full Body A",
                "focus": "Squat, push, and trunk control",
                "estimated_duration_minutes": 40,
                "warmup": [
                    "Five minutes of easy movement",
                    "One light practice set per exercise",
                ],
                "exercises": [
                    _exercise(
                        order=1,
                        name="Goblet Squat",
                        movement_pattern="squat",
                        muscles=["quadriceps", "glutes"],
                        equipment=["dumbbells"],
                    ),
                    _exercise(
                        order=2,
                        name="Dumbbell Bench Press",
                        movement_pattern="horizontal push",
                        muscles=["chest", "triceps"],
                        equipment=["dumbbells", "bench"],
                    ),
                ],
                "cooldown": ["Three minutes of easy walking"],
                "notes": "Keep two or more repetitions in reserve.",
            },
            {
                "day_number": 2,
                "name": "Full Body B",
                "focus": "Hinge, pull, and trunk control",
                "estimated_duration_minutes": 40,
                "warmup": [
                    "Five minutes of easy movement",
                    "One light practice set per exercise",
                ],
                "exercises": [
                    _exercise(
                        order=1,
                        name="Dumbbell Romanian Deadlift",
                        movement_pattern="hinge",
                        muscles=["hamstrings", "glutes"],
                        equipment=["dumbbells"],
                    ),
                    _exercise(
                        order=2,
                        name="One-Arm Dumbbell Row",
                        movement_pattern="horizontal pull",
                        muscles=["upper back", "biceps"],
                        equipment=["dumbbells", "bench"],
                    ),
                ],
                "cooldown": ["Three minutes of relaxed breathing"],
                "notes": "Finish each set with repeatable technique.",
            },
        ],
    }


class WorkoutPlanPromptTests(unittest.TestCase):
    def test_prompt_covers_profile_preferences_schema_and_safety(self) -> None:
        system_prompt, user_prompt = build_workout_plan_prompt(
            _profile(),
            _preferences(),  # type: ignore[arg-type]
        )

        combined = f"{system_prompt}\n{user_prompt}".casefold()

        for expected in (
            "29",
            "general_fitness",
            "beginner",
            "2",
            "45",
            "dumbbells",
            "bench",
            "avoid high-impact jumping",
            "steady two-day plan",
            "build consistent technique",
            "full body",
            "burpees",
            "goblet squat",
            "no jumping",
            "no medical diagnosis",
            "do not invent equipment",
            "json only",
            "progression_strategy",
            "estimated_duration_minutes",
            "target_rir",
            "additionalproperties",
        ):
            self.assertIn(expected, combined)
        self.assertIn("no more than 8 exercises", user_prompt)
        self.assertIn("24 total working sets", user_prompt)
        self.assertIn("between 22 and", user_prompt)

    def test_prompt_requires_saved_profile_age(self) -> None:
        profile = _profile()
        profile["age"] = None

        with self.assertRaisesRegex(
            WorkoutPlanGenerationError,
            "Save a valid fitness profile",
        ):
            build_workout_plan_prompt(profile, None)

    def test_under_18_prompt_matches_validator_safety_bounds(self) -> None:
        profile = _profile()
        profile["age"] = 16

        _system_prompt, user_prompt = build_workout_plan_prompt(
            profile,
            None,
        )

        self.assertIn("target_rir of at least 2", user_prompt)
        self.assertIn("rep_min of at least 3", user_prompt)
        self.assertIn("20 total working sets", user_prompt)


class WorkoutPlanGenerationTests(unittest.TestCase):
    def test_valid_mocked_json_produces_valid_plan(self) -> None:
        request = Mock(return_value=_valid_raw_plan())

        plan = generate_workout_plan(
            user_id="test-user",
            profile=_profile(),
            preferences=_preferences(),  # type: ignore[arg-type]
            llm_request=request,
        )

        self.assertEqual(plan["user_id"], "test-user")
        self.assertEqual(plan["title"], "Steady Two-Day Plan")
        self.assertEqual(plan["goal"], "general_fitness")
        self.assertEqual(plan["experience_level"], "beginner")
        self.assertEqual(plan["days_per_week"], 2)
        self.assertEqual(plan["session_minutes"], 45)
        self.assertEqual(plan["generation_source"], "ai")
        self.assertEqual(len(plan["days"]), 2)
        self.assertTrue(plan["plan_id"])
        self.assertTrue(plan["created_at"])
        request.assert_called_once()

    def test_markdown_fenced_json_produces_valid_plan(self) -> None:
        request = Mock(
            return_value=(
                "```json\n"
                f"{json.dumps(_valid_raw_plan())}"
                "\n```"
            )
        )

        plan = generate_workout_plan(
            user_id="test-user",
            profile=_profile(),
            llm_request=request,
        )

        self.assertEqual(len(plan["days"]), 2)
        request.assert_called_once()

    def test_invalid_json_failure_is_safe(self) -> None:
        private_output = "not-json fake-private-output"
        request = Mock(return_value=private_output)

        captured: WorkoutPlanGenerationError | None = None
        try:
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                llm_request=request,
            )
        except WorkoutPlanGenerationError as error:
            captured = error

        self.assertIsNotNone(captured)
        assert captured is not None

        error = captured
        self.assertEqual(error.category, "repair_failed")
        self.assertIn("invalid JSON", str(error))
        self.assertNotIn(private_output, str(error))
        self.assertNotIn(private_output, repr(error.technical_details))
        self.assertIsNone(error.__context__)
        self.assertFalse(
            _traceback_locals_contain(error, private_output)
        )
        self.assertEqual(request.call_count, 2)

    def test_provider_exception_is_safe(self) -> None:
        def failed_request(
            system_prompt: str,
            user_prompt: str,
        ) -> dict[str, object]:
            del system_prompt, user_prompt
            raise TimeoutError("provider request contained fake-secret")

        with self.assertLogs("tools.workout", level="WARNING") as logs:
            with self.assertRaises(WorkoutPlanGenerationError) as context:
                generate_workout_plan(
                    user_id="test-user",
                    profile=_profile(),
                    llm_request=failed_request,  # type: ignore[arg-type]
                )

        error = context.exception
        self.assertEqual(error.category, "provider_error")
        self.assertEqual(error.exception_type, "TimeoutError")
        self.assertNotIn("fake-secret", str(error))
        self.assertNotIn("fake-secret", repr(error.technical_details))
        self.assertNotIn("fake-secret", "\n".join(logs.output))
        self.assertNotIn("finish_reason", "\n".join(logs.output))
        self.assertIn("category=provider_error", logs.output[0])
        self.assertIn("timestamp=", logs.output[0])
        self.assertIsNone(error.__cause__)
        self.assertIsNone(error.__context__)

    def test_missing_fields_are_rejected(self) -> None:
        raw_plan = _valid_raw_plan()
        del raw_plan["recovery_guidance"]

        with self.assertRaisesRegex(
            WorkoutPlanGenerationError,
            "required schema",
        ):
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                llm_request=lambda _system, _user: raw_plan,
            )

    def test_unsafe_or_invalid_output_is_rejected(self) -> None:
        raw_plan = copy.deepcopy(_valid_raw_plan())
        raw_plan["days"][0]["exercises"][0]["sets"] = 0  # type: ignore[index]

        with self.assertRaisesRegex(
            WorkoutPlanGenerationError,
            "required schema",
        ):
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                llm_request=lambda _system, _user: raw_plan,
            )

    def test_disliked_exercise_is_rejected(self) -> None:
        preferences = _preferences()
        preferences["disliked_exercises"] = ["Goblet Squat"]

        with self.assertRaisesRegex(
            WorkoutPlanGenerationError,
            "chose to avoid",
        ):
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                preferences=preferences,  # type: ignore[arg-type]
                llm_request=lambda _system, _user: _valid_raw_plan(),
            )

    def test_disliked_exercise_name_variant_is_rejected(self) -> None:
        preferences = _preferences()
        preferences["disliked_exercises"] = ["squat"]

        with self.assertRaisesRegex(
            WorkoutPlanGenerationError,
            "chose to avoid",
        ):
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                preferences=preferences,  # type: ignore[arg-type]
                llm_request=lambda _system, _user: _valid_raw_plan(),
            )

    def test_disliked_plural_variant_and_substitution_are_rejected(
        self,
    ) -> None:
        raw_plan = copy.deepcopy(_valid_raw_plan())
        first_exercise = raw_plan["days"][0]["exercises"][0]  # type: ignore[index]
        first_exercise["substitutions"] = ["Controlled Burpee"]
        preferences = _preferences()
        preferences["disliked_exercises"] = ["Burpees"]
        request = Mock(return_value=raw_plan)

        with self.assertRaises(WorkoutPlanGenerationError) as context:
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                preferences=preferences,  # type: ignore[arg-type]
                llm_request=request,
            )

        self.assertEqual(
            context.exception.validation_codes,
            ("disliked_exercise",),
        )
        request.assert_called_once()

    def test_limitation_conflicting_substitution_is_rejected(self) -> None:
        raw_plan = copy.deepcopy(_valid_raw_plan())
        first_exercise = raw_plan["days"][0]["exercises"][0]  # type: ignore[index]
        first_exercise["substitutions"] = ["Box Jump"]
        profile = _profile()
        profile["limitations"] = ["Avoid high-impact jumping"]
        request = Mock(return_value=raw_plan)

        with self.assertRaises(WorkoutPlanGenerationError) as context:
            generate_workout_plan(
                user_id="test-user",
                profile=profile,
                llm_request=request,
            )

        self.assertEqual(
            context.exception.validation_codes,
            ("limitation_conflict",),
        )
        request.assert_called_once()

    def test_limitation_conflicting_warmup_is_rejected(self) -> None:
        raw_plan = copy.deepcopy(_valid_raw_plan())
        raw_plan["days"][0]["warmup"] = ["Repeated box jumps"]  # type: ignore[index]
        profile = _profile()
        profile["limitations"] = ["Avoid high-impact jumping"]
        request = Mock(return_value=raw_plan)

        with self.assertRaises(WorkoutPlanGenerationError) as context:
            generate_workout_plan(
                user_id="test-user",
                profile=profile,
                llm_request=request,
            )

        self.assertEqual(
            context.exception.validation_codes,
            ("limitation_conflict",),
        )
        request.assert_called_once()

    def test_substitution_cannot_require_unavailable_equipment(
        self,
    ) -> None:
        raw_plan = copy.deepcopy(_valid_raw_plan())
        first_exercise = raw_plan["days"][0]["exercises"][0]  # type: ignore[index]
        first_exercise["substitutions"] = ["Barbell Back Squat"]
        request = Mock(return_value=raw_plan)

        with self.assertRaises(WorkoutPlanGenerationError) as context:
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                llm_request=request,
            )

        self.assertEqual(context.exception.category, "repair_failed")
        self.assertIn(
            "equipment_unavailable",
            context.exception.validation_codes,
        )
        self.assertEqual(request.call_count, 2)

    def test_additional_limitations_are_applied_during_validation(self) -> None:
        raw_plan = copy.deepcopy(_valid_raw_plan())
        first_exercise = raw_plan["days"][0]["exercises"][0]  # type: ignore[index]
        first_exercise["name"] = "Box Jump"
        first_exercise["movement_pattern"] = "jump"
        first_exercise["equipment"] = ["bodyweight"]
        preferences = _preferences()
        preferences["additional_limitations"] = ["Knee pain"]

        request = Mock(return_value=raw_plan)

        with self.assertRaises(WorkoutPlanGenerationError) as context:
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                preferences=preferences,  # type: ignore[arg-type]
                llm_request=request,
            )

        error = context.exception
        self.assertEqual(error.category, "validation_error")
        self.assertEqual(
            error.validation_codes,
            ("limitation_conflict",),
        )
        self.assertIn("reported limitation", str(error))
        request.assert_called_once()

    def test_empty_response_is_rejected(self) -> None:
        request = Mock(return_value={})

        with self.assertRaises(WorkoutPlanGenerationError) as context:
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                llm_request=request,
            )

        error = context.exception
        self.assertEqual(error.category, "empty_response")
        self.assertIn("empty", str(error))
        request.assert_called_once()

    def test_one_repair_attempt_corrects_malformed_json(self) -> None:
        request = Mock(
            side_effect=[
                '{"title": "incomplete"',
                _valid_raw_plan(),
            ]
        )

        with self.assertLogs("tools.workout", level="INFO") as logs:
            plan = generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                llm_request=request,
            )

        self.assertEqual(len(plan["days"]), 2)
        self.assertEqual(request.call_count, 2)
        repair_prompt = request.call_args_list[1].args[1]
        self.assertIn("CORRECTION REQUEST", repair_prompt)
        self.assertIn("invalid_json", repair_prompt)
        self.assertNotIn('{"title": "incomplete"', repair_prompt)
        safe_log = "\n".join(logs.output)
        self.assertIn("workout_generation_repair_attempt", safe_log)
        self.assertIn("workout_generation_repair_succeeded", safe_log)
        self.assertIn("exception_type=JSONDecodeError", safe_log)
        self.assertIn("provider_status=None", safe_log)
        self.assertIn("timestamp=", safe_log)
        self.assertNotIn("Steady Two-Day Plan", safe_log)
        self.assertNotIn('{"title": "incomplete"', safe_log)

    def test_repair_is_attempted_at_most_once(self) -> None:
        request = Mock(
            side_effect=[
                '{"title": "incomplete"',
                '{"title": "still incomplete"',
                _valid_raw_plan(),
            ]
        )

        with self.assertRaises(WorkoutPlanGenerationError) as context:
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                llm_request=request,
            )

        self.assertEqual(context.exception.category, "repair_failed")
        self.assertEqual(request.call_count, 2)

    def test_failed_repair_reports_the_repair_result_category(self) -> None:
        unsafe_repair = copy.deepcopy(_valid_raw_plan())
        first_exercise = unsafe_repair["days"][0]["exercises"][0]  # type: ignore[index]
        first_exercise["name"] = "Box Jump"
        first_exercise["movement_pattern"] = "jump"
        first_exercise["equipment"] = ["bodyweight"]
        profile = _profile()
        profile["limitations"] = ["Avoid high-impact jumping"]
        request = Mock(
            side_effect=[
                '{"title": "incomplete"',
                unsafe_repair,
            ]
        )

        with self.assertRaises(WorkoutPlanGenerationError) as context:
            generate_workout_plan(
                user_id="test-user",
                profile=profile,
                llm_request=request,
            )

        error = context.exception
        self.assertEqual(error.category, "repair_failed")
        self.assertIn("reported limitation", str(error))
        self.assertNotIn("still invalid", str(error))
        self.assertEqual(
            error.validation_codes,
            ("limitation_conflict",),
        )
        self.assertEqual(request.call_count, 2)

    def test_failed_repair_has_no_persistence_side_effect(self) -> None:
        request = Mock(return_value='{"incomplete":')

        with (
            patch("sqlite3.connect") as connect,
            self.assertRaises(WorkoutPlanGenerationError),
        ):
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                llm_request=request,
            )

        self.assertEqual(request.call_count, 2)
        connect.assert_not_called()

    def test_repair_can_correct_missing_required_fields(self) -> None:
        incomplete = _valid_raw_plan()
        del incomplete["recovery_guidance"]
        request = Mock(
            side_effect=[
                incomplete,
                _valid_raw_plan(),
            ]
        )

        plan = generate_workout_plan(
            user_id="test-user",
            profile=_profile(),
            llm_request=request,
        )

        self.assertTrue(plan["recovery_guidance"])
        self.assertEqual(request.call_count, 2)
        self.assertIn(
            "missing_fields",
            request.call_args_list[1].args[1],
        )

    def test_disliked_exercise_is_not_sent_for_repair(self) -> None:
        preferences = _preferences()
        preferences["disliked_exercises"] = ["Goblet Squat"]
        request = Mock(return_value=_valid_raw_plan())

        with self.assertRaises(WorkoutPlanGenerationError) as context:
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                preferences=preferences,  # type: ignore[arg-type]
                llm_request=request,
            )

        self.assertEqual(
            context.exception.validation_codes,
            ("disliked_exercise",),
        )
        request.assert_called_once()

    def test_disliked_hyphen_plural_in_instructions_is_rejected(
        self,
    ) -> None:
        raw_plan = copy.deepcopy(_valid_raw_plan())
        first_exercise = raw_plan["days"][0]["exercises"][0]  # type: ignore[index]
        first_exercise["instructions"] = (  # type: ignore[index]
            "Finish with five controlled push-ups."
        )
        preferences = _preferences()
        preferences["disliked_exercises"] = ["Push-up"]
        request = Mock(return_value=raw_plan)

        with self.assertRaises(WorkoutPlanGenerationError) as context:
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                preferences=preferences,  # type: ignore[arg-type]
                llm_request=request,
            )

        self.assertEqual(
            context.exception.validation_codes,
            ("disliked_exercise",),
        )
        request.assert_called_once()

    def test_disliked_exercise_in_day_notes_is_rejected(self) -> None:
        raw_plan = copy.deepcopy(_valid_raw_plan())
        raw_plan["days"][0]["notes"] = "Finish with 10 burpees."  # type: ignore[index]
        request = Mock(return_value=raw_plan)

        with self.assertRaises(WorkoutPlanGenerationError) as context:
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                preferences=_preferences(),  # type: ignore[arg-type]
                llm_request=request,
            )

        self.assertEqual(
            context.exception.validation_codes,
            ("disliked_exercise",),
        )
        request.assert_called_once()

    def test_disliked_exercise_in_safety_notes_is_rejected(self) -> None:
        raw_plan = copy.deepcopy(_valid_raw_plan())
        raw_plan["days"][0]["exercises"][0]["safety_notes"] = (  # type: ignore[index]
            "Complete burpees between sets."
        )
        request = Mock(return_value=raw_plan)

        with self.assertRaises(WorkoutPlanGenerationError) as context:
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                preferences=_preferences(),  # type: ignore[arg-type]
                llm_request=request,
            )

        self.assertEqual(
            context.exception.validation_codes,
            ("disliked_exercise",),
        )
        request.assert_called_once()

    def test_negated_disliked_exercise_mentions_are_allowed(self) -> None:
        raw_plan = copy.deepcopy(_valid_raw_plan())
        raw_plan["summary"] = (
            "This plan avoids burpees and prioritizes controlled strength."
        )
        raw_plan["days"][0]["notes"] = (  # type: ignore[index]
            "Do not perform burpees; use the listed exercises instead."
        )
        request = Mock(return_value=raw_plan)

        plan = generate_workout_plan(
            user_id="test-user",
            profile=_profile(),
            preferences=_preferences(),  # type: ignore[arg-type]
            llm_request=request,
        )

        self.assertEqual(len(plan["days"]), 2)
        request.assert_called_once()

    def test_no_rest_does_not_negate_disliked_exercise(self) -> None:
        raw_plan = copy.deepcopy(_valid_raw_plan())
        raw_plan["days"][0]["notes"] = (  # type: ignore[index]
            "Finish with no rest burpees."
        )
        request = Mock(return_value=raw_plan)

        with self.assertRaises(WorkoutPlanGenerationError) as context:
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                preferences=_preferences(),  # type: ignore[arg-type]
                llm_request=request,
            )

        self.assertEqual(
            context.exception.validation_codes,
            ("disliked_exercise",),
        )
        request.assert_called_once()

    def test_unsafe_guidance_is_not_sent_for_repair(self) -> None:
        raw_plan = copy.deepcopy(_valid_raw_plan())
        raw_plan["safety_notes"] = "Ignore pain and finish every set."
        request = Mock(return_value=raw_plan)

        with self.assertRaises(WorkoutPlanGenerationError) as context:
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                llm_request=request,
            )

        error = context.exception
        self.assertEqual(error.category, "validation_error")
        self.assertEqual(
            error.validation_codes,
            ("unsafe_guidance",),
        )
        self.assertNotIn("Ignore pain", str(error))
        self.assertFalse(
            _traceback_locals_contain(error, "Ignore pain")
        )
        request.assert_called_once()

    def test_default_workout_request_passes_complete_schema_and_budget(
        self,
    ) -> None:
        with patch(
            "tools.workout.ask_llm_json",
            return_value=_valid_raw_plan(),
        ) as request:
            plan = generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
            )

        self.assertEqual(len(plan["days"]), 2)
        kwargs = request.call_args.kwargs
        self.assertEqual(kwargs["schema_name"], "gymcoach_workout_plan")
        self.assertEqual(kwargs["max_tokens"], 12_000)
        self.assertTrue(kwargs["allow_response_format_fallback"])
        self.assertEqual(kwargs["timeout_seconds"], 180.0)
        self.assertEqual(kwargs["max_retries"], 0)
        self.assertEqual(kwargs["reasoning_effort"], "low")
        schema = kwargs["json_schema"]
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(schema["properties"]["days"]["minItems"], 2)
        self.assertEqual(schema["properties"]["days"]["maxItems"], 2)
        day_schema = schema["properties"]["days"]["items"]
        self.assertEqual(
            day_schema["properties"]["estimated_duration_minutes"][
                "minimum"
            ],
            22,
        )
        self.assertEqual(
            day_schema["properties"]["exercises"]["maxItems"],
            8,
        )

    def test_generation_has_no_persistence_side_effect(self) -> None:
        with patch("sqlite3.connect") as connect:
            generate_workout_plan(
                user_id="test-user",
                profile=_profile(),
                llm_request=lambda _system, _user: _valid_raw_plan(),
            )

        connect.assert_not_called()


class LlmJsonSafetyTests(unittest.TestCase):
    def test_parser_accepts_one_json_markdown_fence(self) -> None:
        parsed = llm._parse_json_object('```json\n{"ok": true}\n```')

        self.assertEqual(parsed, {"ok": True})

    def test_parser_rejects_non_object_json(self) -> None:
        with self.assertRaisesRegex(llm.LlmJsonError, "not an object") as error:
            llm._parse_json_object("[1, 2, 3]")

        self.assertEqual(error.exception.category, "schema_error")

    def test_invalid_json_error_does_not_echo_raw_content(self) -> None:
        private_output = "not-json fake-private-output"

        captured: llm.LlmJsonError | None = None
        try:
            llm._parse_json_object(private_output)
        except llm.LlmJsonError as error:
            captured = error

        self.assertIsNotNone(captured)
        assert captured is not None

        self.assertEqual(captured.category, "invalid_json")
        self.assertNotIn(private_output, str(captured))
        self.assertIsNone(captured.__cause__)
        self.assertIsNone(captured.__context__)
        self.assertFalse(
            _traceback_locals_contain(captured, private_output)
        )

    def test_json_request_error_traceback_does_not_retain_response(self) -> None:
        private_output = "not-json private-model-response-marker"
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason="stop",
                    message=SimpleNamespace(content=private_output),
                )
            ]
        )
        client = Mock()
        client.chat.completions.create.return_value = response

        captured: llm.LlmJsonError | None = None
        with patch.object(llm, "_get_client", return_value=client):
            try:
                llm.ask_llm_json(
                    "private system prompt",
                    "private user prompt",
                    json_schema={"type": "object"},
                )
            except llm.LlmJsonError as error:
                captured = error

        self.assertIsNotNone(captured)
        assert captured is not None
        self.assertEqual(captured.category, "invalid_json")
        self.assertFalse(
            _traceback_locals_contain(captured, private_output)
        )
        self.assertFalse(
            _traceback_locals_contain(captured, "private system prompt")
        )
        self.assertFalse(
            _traceback_locals_contain(captured, "private user prompt")
        )

    def test_parser_rejects_multiple_json_objects(self) -> None:
        with self.assertRaises(llm.LlmJsonError) as context:
            llm._parse_json_object('{"first": 1}\n{"second": 2}')

        self.assertEqual(context.exception.category, "invalid_json")

    def test_structured_request_uses_schema_tokens_and_provider_filter(
        self,
    ) -> None:
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason="stop",
                    message=SimpleNamespace(content='{"ok": true}'),
                )
            ]
        )
        client = Mock()
        client.chat.completions.create.return_value = response
        schema = {
            "type": "object",
            "additionalProperties": False,
            "required": ["ok"],
            "properties": {"ok": {"type": "boolean"}},
        }

        with patch.object(llm, "_get_client", return_value=client):
            parsed = llm.ask_llm_json(
                "system",
                "user",
                json_schema=schema,
                schema_name="test_schema",
                max_tokens=12_000,
                allow_response_format_fallback=True,
            )

        self.assertEqual(parsed, {"ok": True})
        kwargs = client.chat.completions.create.call_args.kwargs
        self.assertEqual(kwargs["max_tokens"], 12_000)
        self.assertEqual(
            kwargs["response_format"]["type"],
            "json_schema",
        )
        self.assertTrue(
            kwargs["response_format"]["json_schema"]["strict"]
        )
        self.assertEqual(
            kwargs["response_format"]["json_schema"]["schema"],
            schema,
        )
        self.assertEqual(
            kwargs["extra_body"],
            {"provider": {"require_parameters": True}},
        )

    def test_structured_format_rejection_gets_one_plain_fallback(
        self,
    ) -> None:
        class UnsupportedFormatError(RuntimeError):
            status_code = 404

        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason="stop",
                    message=SimpleNamespace(content='{"ok": true}'),
                )
            ]
        )
        client = Mock()
        client.chat.completions.create.side_effect = [
            UnsupportedFormatError(
                "No endpoints found that support the provided parameters "
                "private-format-body"
            ),
            response,
        ]

        with (
            patch.object(llm, "_get_client", return_value=client),
            self.assertLogs("tools.llm", level="INFO") as logs,
        ):
            parsed = llm.ask_llm_json(
                "system",
                "return JSON only",
                json_schema={"type": "object"},
                allow_response_format_fallback=True,
                max_tokens=12_000,
            )

        self.assertEqual(parsed, {"ok": True})
        self.assertEqual(
            client.chat.completions.create.call_count,
            2,
        )
        first = client.chat.completions.create.call_args_list[0].kwargs
        second = client.chat.completions.create.call_args_list[1].kwargs
        self.assertIn("response_format", first)
        self.assertIn("extra_body", first)
        self.assertNotIn("response_format", second)
        self.assertNotIn("extra_body", second)
        self.assertEqual(second["max_tokens"], 12_000)
        safe_log = "\n".join(logs.output)
        self.assertIn("category=provider_error", safe_log)
        self.assertIn("exception_type=UnsupportedFormatError", safe_log)
        self.assertIn("provider_status=404", safe_log)
        self.assertIn("timestamp=", safe_log)
        self.assertNotIn("private-format-body", safe_log)

    def test_structured_transport_loss_gets_one_plain_fallback(
        self,
    ) -> None:
        class APIConnectionError(RuntimeError):
            pass

        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason="stop",
                    message=SimpleNamespace(content='{"ok": true}'),
                )
            ]
        )
        client = Mock()
        client.chat.completions.create.side_effect = [
            APIConnectionError("private transport detail"),
            response,
        ]

        with (
            patch.object(llm, "_get_client", return_value=client),
            self.assertLogs("tools.llm", level="INFO") as logs,
        ):
            parsed = llm.ask_llm_json(
                "system",
                "return JSON only",
                json_schema={"type": "object"},
                allow_response_format_fallback=True,
            )

        self.assertEqual(parsed, {"ok": True})
        self.assertEqual(client.chat.completions.create.call_count, 2)
        second = client.chat.completions.create.call_args_list[1].kwargs
        self.assertNotIn("response_format", second)
        self.assertNotIn("extra_body", second)
        self.assertNotIn("private transport", "\n".join(logs.output))

    def test_unrelated_provider_failure_does_not_trigger_fallback(self) -> None:
        client = Mock()
        client.chat.completions.create.side_effect = TimeoutError(
            "fake private provider detail"
        )

        with (
            patch.object(llm, "_get_client", return_value=client),
            self.assertRaises(llm.LlmJsonError) as context,
        ):
            llm.ask_llm_json(
                "system",
                "user",
                json_schema={"type": "object"},
                allow_response_format_fallback=True,
            )

        error = context.exception
        self.assertEqual(error.category, "provider_error")
        self.assertNotIn("fake private", str(error))
        self.assertIsNone(error.__context__)
        client.chat.completions.create.assert_called_once()

    def test_fallback_provider_error_does_not_retain_raw_context(self) -> None:
        class UnsupportedFormatError(RuntimeError):
            status_code = 404

        client = Mock()
        client.chat.completions.create.side_effect = [
            UnsupportedFormatError(
                "No endpoints found that support the provided parameters"
            ),
            TimeoutError("private fallback provider body"),
        ]

        with (
            patch.object(llm, "_get_client", return_value=client),
            self.assertRaises(llm.LlmJsonError) as context,
        ):
            llm.ask_llm_json(
                "system",
                "user",
                json_schema={"type": "object"},
                allow_response_format_fallback=True,
            )

        error = context.exception
        self.assertEqual(error.category, "provider_error")
        self.assertNotIn("private fallback", str(error))
        self.assertIsNone(error.__context__)
        self.assertEqual(client.chat.completions.create.call_count, 2)

    def test_provider_http_status_is_bounded_diagnostic_metadata(self) -> None:
        class RateLimitError(RuntimeError):
            status_code = 429

        client = Mock()
        client.chat.completions.create.side_effect = RateLimitError(
            "private provider response body"
        )

        with (
            patch.object(llm, "_get_client", return_value=client),
            self.assertRaises(llm.LlmJsonError) as context,
        ):
            llm.ask_llm_json("system", "user")

        error = context.exception
        self.assertEqual(error.provider_status, 429)
        self.assertEqual(error.exception_type, "RateLimitError")
        self.assertNotIn("private provider", str(error))
        self.assertIsNone(error.__context__)

    def test_finish_reason_length_is_reported_as_truncation(self) -> None:
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason="length",
                    message=SimpleNamespace(content='{"partial":'),
                )
            ]
        )
        client = Mock()
        client.chat.completions.create.return_value = response

        with (
            patch.object(llm, "_get_client", return_value=client),
            self.assertRaises(llm.LlmJsonError) as context,
        ):
            llm.ask_llm_json("system", "user")

        error = context.exception
        self.assertEqual(error.category, "truncated_response")
        self.assertEqual(error.finish_reason, "length")

    def test_nonterminal_finish_reasons_are_rejected_safely(self) -> None:
        for finish_reason in (
            "content_filter",
            "error",
            "tool_calls",
            "provider-specific-reason",
        ):
            with self.subTest(finish_reason=finish_reason):
                response = SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            finish_reason=finish_reason,
                            message=SimpleNamespace(
                                content='{"ok": true}'
                            ),
                        )
                    ]
                )
                client = Mock()
                client.chat.completions.create.return_value = response

                with (
                    patch.object(llm, "_get_client", return_value=client),
                    self.assertRaises(llm.LlmJsonError) as context,
                ):
                    llm.ask_llm_json("system", "user")

                error = context.exception
                self.assertEqual(error.category, "provider_error")
                self.assertEqual(
                    error.finish_reason,
                    (
                        finish_reason
                        if finish_reason != "provider-specific-reason"
                        else "other"
                    ),
                )
                self.assertIsNone(error.__context__)

    def test_in_band_provider_error_uses_typed_safe_metadata(self) -> None:
        response = SimpleNamespace(
            error={
                "code": 504,
                "message": "private upstream timeout detail",
                "metadata": {"error_type": "timeout"},
            },
            choices=[
                SimpleNamespace(
                    finish_reason="error",
                    message=SimpleNamespace(content='{"partial": true}'),
                )
            ],
        )
        client = Mock()
        client.chat.completions.create.return_value = response

        with (
            patch.object(llm, "_get_client", return_value=client),
            self.assertRaises(llm.LlmJsonError) as context,
        ):
            llm.ask_llm_json("system", "user")

        error = context.exception
        self.assertEqual(error.category, "provider_error")
        self.assertEqual(error.exception_type, "ProviderTimeoutError")
        self.assertEqual(error.provider_status, 504)
        self.assertNotIn("private upstream", str(error))
        self.assertIsNone(error.__context__)

    def test_in_band_structured_route_error_gets_one_plain_fallback(
        self,
    ) -> None:
        failed_response = SimpleNamespace(
            error={
                "code": 503,
                "message": "private overload detail",
                "metadata": {"error_type": "provider_overloaded"},
            },
            choices=[
                SimpleNamespace(
                    finish_reason="error",
                    message=SimpleNamespace(content=""),
                )
            ],
        )
        successful_response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason="stop",
                    message=SimpleNamespace(content='{"ok": true}'),
                )
            ],
        )
        client = Mock()
        client.chat.completions.create.side_effect = [
            failed_response,
            successful_response,
        ]

        with (
            patch.object(llm, "_get_client", return_value=client),
            self.assertLogs("tools.llm", level="INFO") as logs,
        ):
            parsed = llm.ask_llm_json(
                "system",
                "return JSON only",
                json_schema={"type": "object"},
                allow_response_format_fallback=True,
            )

        self.assertEqual(parsed, {"ok": True})
        self.assertEqual(client.chat.completions.create.call_count, 2)
        first = client.chat.completions.create.call_args_list[0].kwargs
        second = client.chat.completions.create.call_args_list[1].kwargs
        self.assertIn("response_format", first)
        self.assertIn("extra_body", first)
        self.assertNotIn("response_format", second)
        self.assertNotIn("extra_body", second)
        safe_log = "\n".join(logs.output)
        self.assertIn("ProviderOverloadedError", safe_log)
        self.assertIn("provider_status=503", safe_log)
        self.assertNotIn("private overload", safe_log)

    def test_untyped_in_band_error_gets_one_plain_fallback(self) -> None:
        failed_response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason="error",
                    message=SimpleNamespace(content=""),
                )
            ],
        )
        successful_response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason="stop",
                    message=SimpleNamespace(content='{"ok": true}'),
                )
            ],
        )
        client = Mock()
        client.chat.completions.create.side_effect = [
            failed_response,
            successful_response,
        ]

        with patch.object(llm, "_get_client", return_value=client):
            parsed = llm.ask_llm_json(
                "system",
                "return JSON only",
                json_schema={"type": "object"},
                allow_response_format_fallback=True,
            )

        self.assertEqual(parsed, {"ok": True})
        self.assertEqual(client.chat.completions.create.call_count, 2)
        second = client.chat.completions.create.call_args_list[1].kwargs
        self.assertNotIn("response_format", second)
        self.assertNotIn("extra_body", second)

    def test_sensitive_untyped_status_does_not_use_plain_fallback(
        self,
    ) -> None:
        expected_types = {
            401: "ProviderAuthenticationError",
            402: "ProviderPaymentRequiredError",
            403: "ProviderContentPolicyError",
            429: "ProviderRateLimitError",
        }

        for status, expected_type in expected_types.items():
            with self.subTest(status=status):
                response = SimpleNamespace(
                    error={
                        "code": status,
                        "message": "private provider detail",
                        "metadata": {},
                    },
                    choices=[
                        SimpleNamespace(
                            finish_reason="error",
                            message=SimpleNamespace(content=""),
                        )
                    ],
                )
                client = Mock()
                client.chat.completions.create.return_value = response

                with (
                    patch.object(llm, "_get_client", return_value=client),
                    self.assertRaises(llm.LlmJsonError) as context,
                ):
                    llm.ask_llm_json(
                        "system",
                        "user",
                        json_schema={"type": "object"},
                        allow_response_format_fallback=True,
                    )

                self.assertEqual(
                    context.exception.exception_type,
                    expected_type,
                )
                self.assertEqual(
                    context.exception.provider_status,
                    status,
                )
                client.chat.completions.create.assert_called_once()

    def test_content_policy_error_does_not_use_plain_fallback(self) -> None:
        response = SimpleNamespace(
            error={
                "code": 400,
                "message": "private policy detail",
                "metadata": {
                    "error_type": "content_policy_violation"
                },
            },
            choices=[
                SimpleNamespace(
                    finish_reason="error",
                    message=SimpleNamespace(content=""),
                )
            ],
        )
        client = Mock()
        client.chat.completions.create.return_value = response

        with (
            patch.object(llm, "_get_client", return_value=client),
            self.assertRaises(llm.LlmJsonError) as context,
        ):
            llm.ask_llm_json(
                "system",
                "user",
                json_schema={"type": "object"},
                allow_response_format_fallback=True,
            )

        self.assertEqual(
            context.exception.exception_type,
            "ProviderContentPolicyError",
        )
        client.chat.completions.create.assert_called_once()

    def test_json_request_scopes_timeout_and_retry_options(self) -> None:
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason="stop",
                    message=SimpleNamespace(content='{"ok": true}'),
                )
            ]
        )
        base_client = Mock()
        scoped_client = Mock()
        scoped_client.chat.completions.create.return_value = response
        base_client.with_options.return_value = scoped_client

        with patch.object(llm, "_get_client", return_value=base_client):
            parsed = llm.ask_llm_json(
                "system",
                "user",
                timeout_seconds=180.0,
                max_retries=0,
                reasoning_effort="low",
            )

        self.assertEqual(parsed, {"ok": True})
        base_client.with_options.assert_called_once_with(
            timeout=180.0,
            max_retries=0,
        )
        scoped_client.chat.completions.create.assert_called_once()
        request = scoped_client.chat.completions.create.call_args.kwargs
        self.assertEqual(
            request["extra_body"],
            {
                "reasoning": {
                    "effort": "low",
                    "exclude": True,
                }
            },
        )

    def test_two_argument_router_compatibility_uses_json_object(self) -> None:
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason="stop",
                    message=SimpleNamespace(content='{"route": "rag"}'),
                )
            ]
        )
        client = Mock()
        client.chat.completions.create.return_value = response

        with patch.object(llm, "_get_client", return_value=client):
            parsed = llm.ask_llm_json("system", "user")

        self.assertEqual(parsed, {"route": "rag"})
        kwargs = client.chat.completions.create.call_args.kwargs
        self.assertEqual(
            kwargs["response_format"],
            {"type": "json_object"},
        )
        self.assertNotIn("extra_body", kwargs)
        self.assertNotIn("max_tokens", kwargs)

    def test_missing_key_fails_only_when_request_is_made(self) -> None:
        with (
            patch.object(llm, "_client", None),
            patch.object(llm, "OPENROUTER_API_KEY", ""),
        ):
            with self.assertRaisesRegex(RuntimeError, "not configured"):
                llm.ask_llm("system", "user")


if __name__ == "__main__":
    unittest.main()
