"""Deterministic onboarding progress for the GymCoachAI dashboard."""

from __future__ import annotations

from typing import Literal, TypedDict


OnboardingStepId = Literal[
    "profile",
    "workout_plan",
    "readiness",
    "first_workout",
]


class OnboardingStep(TypedDict):
    """One ordered setup step shown on the local dashboard."""

    step_id: OnboardingStepId
    title: str
    description: str
    completed: bool
    action_label: str
    action_section: str | None
    open_workout_builder: bool


class OnboardingProgress(TypedDict):
    """A compact, presentation-ready setup summary."""

    steps: list[OnboardingStep]
    completed_steps: int
    total_steps: int
    completion_percent: int
    is_complete: bool
    next_step: OnboardingStep | None


_STEP_DEFINITIONS: tuple[
    tuple[OnboardingStepId, str, str, str, str | None, bool],
    ...,
] = (
    (
        "profile",
        "Save your fitness profile",
        "Add age, goal, experience, schedule, equipment, and limitations.",
        "Complete profile in sidebar",
        None,
        False,
    ),
    (
        "workout_plan",
        "Create an active workout plan",
        "Build and save a structured plan matched to your profile.",
        "Build workout plan",
        "Workout Plan",
        True,
    ),
    (
        "readiness",
        "Complete a readiness check-in",
        "Record sleep, energy, soreness, stress, and available time.",
        "Open readiness check-in",
        "Workout Plan",
        False,
    ),
    (
        "first_workout",
        "Log your first completed workout",
        "Track sets, repetitions, load, RIR, and session notes.",
        "Open workout tracker",
        "Workout Plan",
        False,
    ),
)


def _require_non_negative_count(value: int, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field} must be a non-negative integer.")
    return value


def build_onboarding_progress(
    *,
    profile_is_saved: bool,
    active_plan_is_saved: bool,
    readiness_check_in_count: int,
    completed_workout_count: int,
) -> OnboardingProgress:
    """Build the four-step local setup journey without changing user data.

    Later steps only count as complete when their required earlier context is
    still available. This prevents a deleted profile or plan from leaving a
    misleading fully-complete setup state.
    """

    readiness_count = _require_non_negative_count(
        readiness_check_in_count,
        "readiness_check_in_count",
    )
    workout_count = _require_non_negative_count(
        completed_workout_count,
        "completed_workout_count",
    )

    profile_complete = bool(profile_is_saved)
    plan_complete = profile_complete and bool(active_plan_is_saved)
    readiness_complete = profile_complete and readiness_count > 0
    workout_complete = plan_complete and workout_count > 0

    completion_by_step: dict[OnboardingStepId, bool] = {
        "profile": profile_complete,
        "workout_plan": plan_complete,
        "readiness": readiness_complete,
        "first_workout": workout_complete,
    }

    steps: list[OnboardingStep] = []
    for (
        step_id,
        title,
        description,
        action_label,
        action_section,
        open_workout_builder,
    ) in _STEP_DEFINITIONS:
        steps.append(
            {
                "step_id": step_id,
                "title": title,
                "description": description,
                "completed": completion_by_step[step_id],
                "action_label": action_label,
                "action_section": action_section,
                "open_workout_builder": open_workout_builder,
            }
        )

    completed_steps = sum(1 for step in steps if step["completed"])
    total_steps = len(steps)
    next_step = next(
        (step for step in steps if not step["completed"]),
        None,
    )

    return {
        "steps": steps,
        "completed_steps": completed_steps,
        "total_steps": total_steps,
        "completion_percent": round((completed_steps / total_steps) * 100),
        "is_complete": completed_steps == total_steps,
        "next_step": next_step,
    }


__all__ = [
    "OnboardingProgress",
    "OnboardingStep",
    "OnboardingStepId",
    "build_onboarding_progress",
]
