from __future__ import annotations

import importlib
import sys
import types
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch

from core.workout_plan import workout_plan_summary
from core.router import decide_route
from storage.database import (
    initialize_database,
    load_profile,
    profile_exists,
    save_profile,
)
from storage.workout_plans import (
    delete_workout_plan,
    load_active_workout_plan,
    save_workout_plan,
)
from tools.workout import (
    WorkoutPlanGenerationError,
    generate_workout_plan,
)


def _fake_profile() -> dict[str, Any]:
    return {
        "name": "Test Athlete",
        "age": 30,
        "goal": "general_fitness",
        "experience_level": "beginner",
        "training_days_per_week": 2,
        "session_minutes": 45,
        "equipment": ["Dumbbells", "Bench"],
        "limitations": [],
        "notes": "Synthetic integration-test profile.",
    }


def _exercise(
    *,
    order: int,
    name: str,
    pattern: str,
    equipment: list[str],
) -> dict[str, Any]:
    return {
        "order": order,
        "name": name,
        "movement_pattern": pattern,
        "primary_muscles": ["Test primary muscle"],
        "secondary_muscles": ["Test secondary muscle"],
        "equipment": equipment,
        "sets": 3,
        "rep_min": 8,
        "rep_max": 12,
        "rest_seconds": 90,
        "target_rir": 2,
        "tempo": "controlled",
        "instructions": (
            "Use a controlled range of motion and stop for pain."
        ),
        "safety_notes": (
            "Use a comfortable range and stable position."
        ),
        "substitutions": ["Supported bodyweight variation"],
    }


def _valid_model_response() -> dict[str, Any]:
    return {
        "title": "Synthetic Two-Day Plan",
        "split_name": "Full Body",
        "summary": (
            "A conservative synthetic plan used only for automated tests."
        ),
        "progression_strategy": (
            "Add one repetition when all sets remain controlled."
        ),
        "recovery_guidance": (
            "Leave recovery time between sessions and prioritize sleep."
        ),
        "safety_notes": (
            "Stop for significant pain and seek qualified help when needed."
        ),
        "days": [
            {
                "day_number": 1,
                "name": "Full Body A",
                "focus": "Squat and horizontal push",
                "estimated_duration_minutes": 40,
                "warmup": ["Walk at an easy pace for five minutes."],
                "exercises": [
                    _exercise(
                        order=1,
                        name="Goblet Squat",
                        pattern="squat",
                        equipment=["Dumbbells"],
                    ),
                    _exercise(
                        order=2,
                        name="Dumbbell Bench Press",
                        pattern="horizontal push",
                        equipment=["Dumbbells", "Bench"],
                    ),
                ],
                "cooldown": ["Walk slowly and breathe comfortably."],
                "notes": "Keep every repetition controlled.",
            },
            {
                "day_number": 2,
                "name": "Full Body B",
                "focus": "Hinge and horizontal pull",
                "estimated_duration_minutes": 40,
                "warmup": ["Use easy bodyweight movement for five minutes."],
                "exercises": [
                    _exercise(
                        order=1,
                        name="Dumbbell Romanian Deadlift",
                        pattern="hinge",
                        equipment=["Dumbbells"],
                    ),
                    _exercise(
                        order=2,
                        name="Bench-Supported Dumbbell Row",
                        pattern="horizontal pull",
                        equipment=["Dumbbells", "Bench"],
                    ),
                ],
                "cooldown": ["Finish with relaxed breathing."],
                "notes": "Use stable positions throughout the session.",
            },
        ],
    }


class WorkoutPlanIntegrationTests(unittest.TestCase):
    """Exercise the profile, generation, storage, and agent boundaries."""

    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.database_path = (
            Path(self.temporary_directory.name)
            / "integration_gymcoach.db"
        )
        self.user_id = "synthetic-integration-user"
        initialize_database(self.database_path)
        self.saved_profile = save_profile(
            user_id=self.user_id,
            profile=_fake_profile(),
            database_path=self.database_path,
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def _generate(self) -> dict[str, Any]:
        def fake_llm_request(
            system_prompt: str,
            user_prompt: str,
        ) -> dict[str, Any]:
            self.assertIn("JSON", system_prompt)
            self.assertIn("PROFILE_DATA", user_prompt)
            return deepcopy(_valid_model_response())

        return generate_workout_plan(
            user_id=self.user_id,
            profile=self.saved_profile,
            llm_request=fake_llm_request,
        )

    def test_saved_profile_generates_saves_and_reloads_plan(self) -> None:
        plan = self._generate()
        save_workout_plan(
            user_id=self.user_id,
            plan=plan,
            profile=self.saved_profile,
            database_path=self.database_path,
        )

        reloaded = load_active_workout_plan(
            self.user_id,
            database_path=self.database_path,
        )

        self.assertIsNotNone(reloaded)
        self.assertEqual(reloaded, plan)
        self.assertEqual(reloaded["user_id"], self.user_id)

    def test_invalid_replacement_does_not_change_active_plan(self) -> None:
        original = self._generate()
        save_workout_plan(
            user_id=self.user_id,
            plan=original,
            profile=self.saved_profile,
            database_path=self.database_path,
        )
        invalid_response = _valid_model_response()
        del invalid_response["days"]

        with self.assertRaises(WorkoutPlanGenerationError):
            generate_workout_plan(
                user_id=self.user_id,
                profile=self.saved_profile,
                llm_request=lambda _system, _user: invalid_response,
            )

        active = load_active_workout_plan(
            self.user_id,
            database_path=self.database_path,
        )
        self.assertIsNotNone(active)
        self.assertEqual(active["plan_id"], original["plan_id"])

    def test_deleting_plan_does_not_delete_profile(self) -> None:
        plan = self._generate()
        save_workout_plan(
            user_id=self.user_id,
            plan=plan,
            profile=self.saved_profile,
            database_path=self.database_path,
        )

        self.assertTrue(
            delete_workout_plan(
                self.user_id,
                plan["plan_id"],
                database_path=self.database_path,
            )
        )
        self.assertIsNone(
            load_active_workout_plan(
                self.user_id,
                database_path=self.database_path,
            )
        )
        self.assertTrue(
            profile_exists(
                self.user_id,
                database_path=self.database_path,
            )
        )
        self.assertEqual(
            load_profile(
                self.user_id,
                database_path=self.database_path,
            ),
            self.saved_profile,
        )

    def test_agent_receives_only_compact_plan_summary(self) -> None:
        plan = self._generate()
        summary = workout_plan_summary(plan)
        self.assertIn(plan["title"], summary)
        self.assertNotIn(plan["plan_id"], summary)
        self.assertNotIn(
            "Use a controlled range of motion",
            summary,
        )

        class FakeGraph:
            def __init__(self) -> None:
                self.state: dict[str, Any] | None = None

            def invoke(
                self,
                state: dict[str, Any],
            ) -> dict[str, Any]:
                self.state = state
                return {
                    **state,
                    "route": "direct",
                    "answer": "Synthetic response",
                }

        fake_graph = FakeGraph()
        fake_graph_module = types.ModuleType("core.graph")
        fake_graph_module.gym_coach_graph = fake_graph
        previous_agent = sys.modules.pop("core.agent", None)

        try:
            with patch.dict(
                sys.modules,
                {"core.graph": fake_graph_module},
            ):
                agent_module = importlib.import_module("core.agent")
                legacy_result = agent_module.run_agent(
                    question="Does the existing call still work?",
                    profile=self.saved_profile,
                )
                self.assertEqual(
                    legacy_result["answer"],
                    "Synthetic response",
                )
                self.assertEqual(
                    fake_graph.state["workout_plan_summary"],
                    "",
                )

                result = agent_module.run_agent(
                    question="How should I progress?",
                    profile=self.saved_profile,
                    workout_plan_summary=summary,
                )
        finally:
            sys.modules.pop("core.agent", None)

            if previous_agent is not None:
                sys.modules["core.agent"] = previous_agent

        self.assertEqual(result["answer"], "Synthetic response")
        self.assertIsNotNone(fake_graph.state)
        self.assertEqual(
            fake_graph.state["workout_plan_summary"],
            summary,
        )

    @patch(
        "core.router.ask_llm_json",
        return_value={"route": "web"},
    )
    def test_existing_router_accepts_valid_route(
        self,
        _mock_request: Any,
    ) -> None:
        self.assertEqual(
            decide_route("What is the latest fitness research?"),
            "web",
        )

    @patch("builtins.print")
    @patch(
        "core.router.ask_llm_json",
        side_effect=RuntimeError("Synthetic provider failure"),
    )
    def test_existing_router_keeps_safe_fallback(
        self,
        _mock_request: Any,
        _mock_print: Any,
    ) -> None:
        self.assertEqual(
            decide_route("Compare local and current evidence."),
            "both",
        )


if __name__ == "__main__":
    unittest.main()
