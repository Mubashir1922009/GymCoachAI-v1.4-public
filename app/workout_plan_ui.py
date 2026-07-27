from __future__ import annotations

from datetime import datetime
from typing import Any

import streamlit as st

from core.workout_plan import (
    WorkoutPlan,
    WorkoutPlanValidationError,
    validate_workout_plan,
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


GOAL_LABELS: dict[str, str] = {
    "general_fitness": "General Fitness",
    "muscle_gain": "Muscle Gain",
    "fat_loss": "Fat Loss",
    "strength": "Strength",
    "endurance": "Endurance",
}

WORKOUT_PLAN_UI_STATE_KEY = "workout_plan_ui_state"
WORKOUT_PLAN_DRAFT_KEY = "workout_plan_draft"
WORKOUT_PLAN_PREFERENCES_KEY = "workout_plan_generation_preferences"
WORKOUT_PLAN_ERROR_KEY = "workout_plan_generation_error"
WORKOUT_PLAN_ATTEMPT_KEY = "workout_plan_generation_attempt"
WORKOUT_PLAN_ATTEMPT_CLAIMED_KEY = (
    "workout_plan_generation_attempt_claimed"
)
WORKOUT_PLAN_ATTEMPT_PRIMED_KEY = "workout_plan_generation_attempt_primed"

WORKOUT_PLAN_UI_STATES = frozenset(
    {
        "builder",
        "generating",
        "draft",
        "active_plan",
    }
)

WORKOUT_PLAN_FORM_KEYS: dict[str, str] = {
    "title": "workout_plan_title_input",
    "training_priority": "workout_plan_training_priority_input",
    "preferred_split": "workout_plan_preferred_split_input",
    "preferred_exercises": "workout_plan_preferred_exercises_input",
    "disliked_exercises": "workout_plan_disliked_exercises_input",
    "additional_limitations": "workout_plan_additional_limitations_input",
}

SAFE_FAILURE_CATEGORIES = frozenset(
    {
        "provider_error",
        "empty_response",
        "invalid_json",
        "schema_error",
        "validation_error",
        "repair_failed",
        "truncated_response",
        "unexpected_error",
    }
)


def _set_ui_state(state: str) -> None:
    """Set the canonical workout workspace state."""

    if state not in WORKOUT_PLAN_UI_STATES:
        raise ValueError(f"Unsupported workout-plan UI state: {state}")

    st.session_state[WORKOUT_PLAN_UI_STATE_KEY] = state
    # Keep older callers harmless while the canonical key owns rendering.
    st.session_state["workout_builder_open"] = state == "builder"


def _initialize_ui_state(active_plan: WorkoutPlan | None) -> str:
    """Resolve legacy flags and establish one canonical workspace state."""

    draft = st.session_state.get(WORKOUT_PLAN_DRAFT_KEY)
    requested_builder = bool(
        st.session_state.get("workout_builder_open", False)
    )
    state = st.session_state.get(WORKOUT_PLAN_UI_STATE_KEY)

    if requested_builder:
        state = "builder"
    elif draft is not None:
        state = "draft"
    elif state not in WORKOUT_PLAN_UI_STATES:
        state = "active_plan" if active_plan is not None else "builder"
    elif state == "draft":
        state = "active_plan" if active_plan is not None else "builder"
    elif (
        state == "generating"
        and not st.session_state.get(WORKOUT_PLAN_PREFERENCES_KEY)
    ):
        state = "builder"

    _set_ui_state(str(state))
    return str(state)


def _snapshot_generation_preferences() -> None:
    """Snapshot the submitted form before the generating rerun renders."""

    st.session_state[WORKOUT_PLAN_PREFERENCES_KEY] = {
        field: str(st.session_state.get(widget_key, ""))
        for field, widget_key in WORKOUT_PLAN_FORM_KEYS.items()
    }
    st.session_state.pop(WORKOUT_PLAN_ERROR_KEY, None)
    _start_generation_attempt()
    _set_ui_state("generating")


def _start_generation_attempt() -> int:
    """Create one idempotent generation attempt for the next script run."""

    current = st.session_state.get(WORKOUT_PLAN_ATTEMPT_KEY, 0)
    attempt = current + 1 if isinstance(current, int) else 1
    st.session_state[WORKOUT_PLAN_ATTEMPT_KEY] = attempt
    st.session_state[WORKOUT_PLAN_ATTEMPT_CLAIMED_KEY] = False
    st.session_state[WORKOUT_PLAN_ATTEMPT_PRIMED_KEY] = False
    return attempt


def _retry_generation() -> None:
    """Retry the last immutable preference snapshot exactly once."""

    st.session_state.pop(WORKOUT_PLAN_ERROR_KEY, None)
    _start_generation_attempt()
    _set_ui_state("generating")


def _open_builder() -> None:
    """Open the sole builder workspace."""

    st.session_state.pop(WORKOUT_PLAN_ERROR_KEY, None)
    _set_ui_state("builder")


def _safe_text(value: Any, *, maximum: int = 120) -> str | None:
    """Return a compact single-line diagnostic value."""

    if value is None:
        return None

    text = " ".join(str(value).split())
    if not text:
        return None

    return text[:maximum]


def _failure_category(error: Exception) -> str:
    """Return a safe, supported generation failure category."""

    explicit = _safe_text(getattr(error, "category", None))
    if explicit in SAFE_FAILURE_CATEGORIES:
        return str(explicit)

    message = str(error).casefold()

    if "empty" in message:
        return "empty_response"
    if "json" in message:
        return "invalid_json"
    if "schema" in message:
        return "schema_error"
    if "truncat" in message:
        return "truncated_response"
    if "validat" in message or isinstance(
        error,
        WorkoutPlanValidationError,
    ):
        return "validation_error"
    if "repair" in message:
        return "repair_failed"
    if isinstance(error, WorkoutPlanGenerationError):
        return "provider_error"

    return "unexpected_error"


def _safe_generation_failure(error: Exception) -> dict[str, Any]:
    """Build browser-safe failure details without retaining raw output."""

    is_expected = isinstance(
        error,
        (WorkoutPlanGenerationError, WorkoutPlanValidationError),
    )
    message = (
        str(error).strip()
        if is_expected and str(error).strip()
        else (
            "The workout plan could not be generated. Your existing "
            "saved plan was not changed."
        )
    )

    validation_codes: list[str] = []
    for code in getattr(error, "validation_codes", ()) or ():
        safe_code = _safe_text(code, maximum=80)
        if safe_code and safe_code not in validation_codes:
            validation_codes.append(safe_code)
        if len(validation_codes) == 12:
            break

    details: dict[str, Any] = {
        "category": _failure_category(error),
        "exception_type": (
            _safe_text(
                getattr(error, "exception_type", None),
                maximum=80,
            )
            or type(error).__name__
        ),
        "validation_codes": validation_codes,
    }

    provider_status = _safe_text(
        getattr(error, "provider_status", None),
        maximum=40,
    )
    finish_reason = _safe_text(
        getattr(error, "finish_reason", None),
        maximum=80,
    )
    technical_details = getattr(error, "technical_details", {})
    timestamp = None
    if isinstance(technical_details, dict):
        timestamp = _safe_text(
            technical_details.get("timestamp"),
            maximum=50,
        )

    if provider_status:
        details["provider_status"] = provider_status
    if finish_reason:
        details["finish_reason"] = finish_reason
    if timestamp:
        details["timestamp"] = timestamp

    return {
        "message": message,
        "details": details,
    }


def _render_generation_failure() -> None:
    """Render one safe error, retry action, and collapsed diagnostics."""

    failure = st.session_state.get(WORKOUT_PLAN_ERROR_KEY)
    if not isinstance(failure, dict):
        return

    message = failure.get("message")
    details = failure.get("details")
    st.error(
        str(message)
        if message
        else (
            "The workout plan could not be generated. Your existing "
            "saved plan was not changed."
        )
    )

    if st.button(
        "Retry generation",
        key="retry_workout_plan_generation",
        type="primary",
        use_container_width=True,
        on_click=_retry_generation,
    ):
        # State transitions in the callback before the next script run.
        pass

    with st.expander("Technical details", expanded=False):
        if isinstance(details, dict):
            st.write(
                f"Failure category: "
                f"{details.get('category', 'unexpected_error')}"
            )
            st.write(
                f"Exception type: "
                f"{details.get('exception_type', 'UnknownError')}"
            )

            codes = details.get("validation_codes")
            if isinstance(codes, list) and codes:
                st.write(
                    "Validation codes: "
                    + ", ".join(str(code) for code in codes)
                )

            if details.get("provider_status"):
                st.write(
                    f"Provider status: {details['provider_status']}"
                )
            if details.get("finish_reason"):
                st.write(
                    f"Finish reason: {details['finish_reason']}"
                )
            if details.get("timestamp"):
                st.write(f"Timestamp: {details['timestamp']}")


def _format_timestamp(value: Any) -> str:
    """Format an ISO timestamp for the workout-plan header."""

    try:
        parsed = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return "Unknown"

    return parsed.strftime("%b %d, %Y at %H:%M UTC")


def _render_string_list(title: str, values: list[str]) -> None:
    """Render a small titled list with native Streamlit components."""

    st.markdown(f"**{title}**")

    for value in values:
        st.write(f"- {value}")


def _render_exercise(exercise: dict[str, Any]) -> None:
    """Render one validated exercise as a readable card."""

    with st.container(border=True):
        st.markdown(
            f"**{exercise['order']}. {exercise['name']}**"
        )

        detail_col_1, detail_col_2, detail_col_3, detail_col_4 = (
            st.columns(4)
        )

        detail_col_1.metric(
            "Sets × reps",
            (
                f"{exercise['sets']} × "
                f"{exercise['rep_min']}-{exercise['rep_max']}"
            ),
        )
        detail_col_2.metric(
            "Rest",
            f"{exercise['rest_seconds']} sec",
        )
        detail_col_3.metric(
            "Target RIR",
            exercise["target_rir"],
        )
        detail_col_4.metric(
            "Tempo",
            exercise["tempo"],
        )

        equipment = ", ".join(exercise["equipment"])
        primary_muscles = ", ".join(exercise["primary_muscles"])
        secondary_muscles = ", ".join(
            exercise["secondary_muscles"]
        )

        st.caption(
            f"Movement: {exercise['movement_pattern']} · "
            f"Equipment: {equipment}"
        )
        st.write(f"**Primary muscles:** {primary_muscles}")

        if secondary_muscles:
            st.write(f"**Secondary muscles:** {secondary_muscles}")

        st.write(f"**How to perform it:** {exercise['instructions']}")

        if exercise["safety_notes"]:
            st.write(
                f"**Safety note:** {exercise['safety_notes']}"
            )

        if exercise["substitutions"]:
            st.write(
                "**Substitutions:** "
                + ", ".join(exercise["substitutions"])
            )


def render_workout_plan(
    plan: WorkoutPlan,
    *,
    heading: str | None = None,
    expand_first_day: bool = False,
) -> None:
    """Render a complete validated workout plan."""

    if heading:
        st.subheader(heading)

    with st.container(border=True):
        st.subheader(plan["title"])
        st.write(plan["summary"])

        header_col_1, header_col_2, header_col_3, header_col_4 = (
            st.columns(4)
        )
        header_col_1.metric(
            "Goal",
            GOAL_LABELS.get(plan["goal"], plan["goal"]),
        )
        header_col_2.metric("Split", plan["split_name"])
        header_col_3.metric(
            "Schedule",
            f"{plan['days_per_week']} days/week",
        )
        header_col_4.metric(
            "Session target",
            f"{plan['session_minutes']} min",
        )

        st.caption(
            f"Updated {_format_timestamp(plan['updated_at'])} · "
            f"Source: {plan['generation_source']}"
        )
        st.write(
            f"**Progression strategy:** "
            f"{plan['progression_strategy']}"
        )
        st.write(
            f"**Recovery guidance:** {plan['recovery_guidance']}"
        )
        st.write(f"**Safety notes:** {plan['safety_notes']}")

    for day in plan["days"]:
        label = (
            f"Day {day['day_number']}: {day['name']} — "
            f"{day['focus']} ({day['estimated_duration_minutes']} min)"
        )

        with st.expander(
            label,
            expanded=(
                expand_first_day
                and day["day_number"] == 1
            ),
        ):
            _render_string_list("Warm-up", day["warmup"])
            st.markdown("**Exercises**")

            for exercise in day["exercises"]:
                _render_exercise(exercise)

            _render_string_list("Cool-down", day["cooldown"])

            if day["notes"]:
                st.write(f"**Day notes:** {day['notes']}")


def _render_generation_form(
) -> None:
    """Render the sole editable builder form for this script run."""

    with st.form("workout_plan_generation_form"):
        st.write(
            "Use your saved profile as the foundation, then add any "
            "optional preferences below."
        )

        st.text_input(
            "Plan title",
            key=WORKOUT_PLAN_FORM_KEYS["title"],
            placeholder="Example: My 4-Day Strength Plan",
        )
        st.text_input(
            "Training priority",
            key=WORKOUT_PLAN_FORM_KEYS["training_priority"],
            placeholder="Example: improve pull-ups or build stronger legs",
        )
        st.text_input(
            "Preferred training split",
            key=WORKOUT_PLAN_FORM_KEYS["preferred_split"],
            placeholder="Example: upper/lower, full body, or no preference",
        )
        st.text_area(
            "Exercises you prefer",
            key=WORKOUT_PLAN_FORM_KEYS["preferred_exercises"],
            placeholder="Separate exercises with commas or new lines",
        )
        st.text_area(
            "Exercises you dislike",
            key=WORKOUT_PLAN_FORM_KEYS["disliked_exercises"],
            placeholder="Separate exercises with commas or new lines",
        )
        st.text_area(
            "Additional limitations",
            key=WORKOUT_PLAN_FORM_KEYS["additional_limitations"],
            placeholder=(
                "Add only relevant movement constraints. "
                "This is not a medical assessment."
            ),
        )

        st.form_submit_button(
            "Generate draft plan",
            use_container_width=True,
            on_click=_snapshot_generation_preferences,
        )


def _render_generating_state(
    *,
    user_id: str,
    profile: dict[str, Any],
) -> None:
    """Run one generation attempt inside the sole workspace status area."""

    preferences = st.session_state.get(WORKOUT_PLAN_PREFERENCES_KEY)
    if not isinstance(preferences, dict):
        st.session_state[WORKOUT_PLAN_ERROR_KEY] = {
            "message": (
                "Generation preferences were unavailable. "
                "Please review the builder and retry."
            ),
            "details": {
                "category": "schema_error",
                "exception_type": "MissingPreferenceSnapshot",
                "validation_codes": [],
            },
        }
        _set_ui_state("builder")
        st.rerun()

    attempt = st.session_state.get(WORKOUT_PLAN_ATTEMPT_KEY)
    if not isinstance(attempt, int) or isinstance(attempt, bool):
        attempt = _start_generation_attempt()

    if not st.session_state.get(WORKOUT_PLAN_ATTEMPT_PRIMED_KEY, False):
        # Complete one loading-only run before entering the synchronous
        # provider call. Streamlit prunes the prior builder DOM when this run
        # completes, so the following blocked run cannot leave a ghost form.
        with st.status(
            "Building and validating your personalized workout plan...",
            expanded=True,
        ):
            st.write(
                "Using your saved profile and the submitted preferences. "
                "Your active plan will remain unchanged until you save."
            )
        st.session_state[WORKOUT_PLAN_ATTEMPT_PRIMED_KEY] = True
        st.rerun()

    if st.session_state.get(WORKOUT_PLAN_ATTEMPT_CLAIMED_KEY, False):
        # A new Streamlit run reached the same synchronous attempt before the
        # original run completed. Invalidate it instead of issuing a duplicate
        # provider request; the immutable preference snapshot remains retryable.
        st.session_state[WORKOUT_PLAN_ATTEMPT_KEY] = attempt + 1
        st.session_state[WORKOUT_PLAN_ATTEMPT_CLAIMED_KEY] = False
        st.session_state[WORKOUT_PLAN_ERROR_KEY] = {
            "message": (
                "The previous generation run was interrupted before it "
                "finished. Your saved plan was not changed. Please retry."
            ),
            "details": {
                "category": "provider_error",
                "exception_type": "GenerationInterrupted",
                "validation_codes": [],
            },
        }
        _set_ui_state("builder")
        st.rerun()

    st.session_state[WORKOUT_PLAN_ATTEMPT_CLAIMED_KEY] = True

    with st.status(
        "Building and validating your personalized workout plan...",
        expanded=True,
    ) as generation_status:
        st.write(
            "Using your saved profile and the submitted preferences. "
            "Your active plan will remain unchanged until you save."
        )

        try:
            draft = generate_workout_plan(
                user_id=user_id,
                profile=profile,
                preferences=dict(preferences),
            )
        except (
            WorkoutPlanGenerationError,
            WorkoutPlanValidationError,
        ) as generation_error:
            if st.session_state.get(WORKOUT_PLAN_ATTEMPT_KEY) != attempt:
                st.stop()
            generation_status.update(
                label="Workout-plan generation needs attention",
                state="error",
                expanded=True,
            )
            st.session_state[WORKOUT_PLAN_ERROR_KEY] = (
                _safe_generation_failure(generation_error)
            )
            st.session_state.pop(
                WORKOUT_PLAN_ATTEMPT_CLAIMED_KEY,
                None,
            )
            st.session_state.pop(
                WORKOUT_PLAN_ATTEMPT_PRIMED_KEY,
                None,
            )
            _set_ui_state("builder")
            st.rerun()
        except Exception as generation_error:
            if st.session_state.get(WORKOUT_PLAN_ATTEMPT_KEY) != attempt:
                st.stop()
            generation_status.update(
                label="Workout-plan generation needs attention",
                state="error",
                expanded=True,
            )
            st.session_state[WORKOUT_PLAN_ERROR_KEY] = (
                _safe_generation_failure(generation_error)
            )
            st.session_state.pop(
                WORKOUT_PLAN_ATTEMPT_CLAIMED_KEY,
                None,
            )
            st.session_state.pop(
                WORKOUT_PLAN_ATTEMPT_PRIMED_KEY,
                None,
            )
            _set_ui_state("builder")
            st.rerun()

        if st.session_state.get(WORKOUT_PLAN_ATTEMPT_KEY) != attempt:
            st.stop()
        st.session_state[WORKOUT_PLAN_DRAFT_KEY] = draft
        st.session_state.pop(WORKOUT_PLAN_ERROR_KEY, None)
        st.session_state.pop(WORKOUT_PLAN_ATTEMPT_CLAIMED_KEY, None)
        st.session_state.pop(WORKOUT_PLAN_ATTEMPT_PRIMED_KEY, None)
        _set_ui_state("draft")
        st.session_state.workout_plan_notice = (
            "Draft generated successfully. Review it before saving."
        )
        generation_status.update(
            label="Draft generated and validated",
            state="complete",
            expanded=False,
        )
        st.rerun()


def _render_draft_actions(
    *,
    user_id: str,
    profile: dict[str, Any],
    draft: WorkoutPlan,
) -> None:
    """Allow a validated draft to be saved or discarded."""

    st.info(
        "This is a draft. It will not replace your active plan until "
        "you choose Save this plan."
    )
    render_workout_plan(
        draft,
        heading="Review your draft",
        expand_first_day=True,
    )

    save_col, regenerate_col, discard_col = st.columns(3)

    if save_col.button(
        "Save this plan",
        type="primary",
        use_container_width=True,
        key="save_workout_plan_draft",
    ):
        try:
            save_workout_plan(
                user_id=user_id,
                plan=draft,
                profile=profile,
            )
            st.session_state[WORKOUT_PLAN_DRAFT_KEY] = None
            st.session_state.pop(WORKOUT_PLAN_ERROR_KEY, None)
            _set_ui_state("active_plan")
            st.session_state.workout_plan_notice = (
                "Workout plan saved locally."
            )
            st.rerun()
        except (
            ValueError,
            WorkoutPlanValidationError,
        ) as save_error:
            st.error(str(save_error))
        except Exception:
            st.error(
                "The draft could not be saved. "
                "Your existing plan was not changed."
            )

    if regenerate_col.button(
        "Generate another",
        use_container_width=True,
        key="regenerate_workout_plan_draft",
    ):
        st.session_state[WORKOUT_PLAN_DRAFT_KEY] = None
        st.session_state.pop(WORKOUT_PLAN_ERROR_KEY, None)
        _set_ui_state("builder")
        st.rerun()

    if discard_col.button(
        "Discard draft",
        use_container_width=True,
        key="discard_workout_plan_draft",
    ):
        st.session_state[WORKOUT_PLAN_DRAFT_KEY] = None
        st.session_state.pop(WORKOUT_PLAN_ERROR_KEY, None)
        _set_ui_state("active_plan")
        st.rerun()


def _render_active_plan_actions(
    *,
    user_id: str,
    plan: WorkoutPlan,
) -> None:
    """Render regeneration and confirmed deletion controls."""

    action_col_1, action_col_2 = st.columns(2)

    if action_col_1.button(
        "Regenerate plan",
        use_container_width=True,
        key="open_workout_plan_regeneration",
    ):
        st.session_state.pop(WORKOUT_PLAN_ERROR_KEY, None)
        _set_ui_state("builder")
        st.rerun()

    if action_col_2.button(
        "Delete options",
        use_container_width=True,
        key="open_workout_plan_delete",
    ):
        st.session_state.workout_delete_open = not bool(
            st.session_state.get("workout_delete_open", False)
        )
        st.rerun()

    if not st.session_state.get("workout_delete_open", False):
        return

    with st.container(border=True):
        st.warning(
            "Deleting this workout plan does not delete your fitness "
            "profile or conversation."
        )
        confirmed = st.checkbox(
            "I understand this permanently deletes the active plan.",
            key=(
                "confirm_workout_plan_delete_"
                f"{plan['plan_id']}"
            ),
        )

        if st.button(
            "Delete active workout plan",
            disabled=not confirmed,
            use_container_width=True,
            key="delete_active_workout_plan",
        ):
            try:
                deleted = delete_workout_plan(
                    user_id=user_id,
                    plan_id=plan["plan_id"],
                )

                if not deleted:
                    st.error(
                        "The active workout plan was not found."
                    )
                    return

                st.session_state.workout_delete_open = False
                st.session_state[WORKOUT_PLAN_DRAFT_KEY] = None
                st.session_state.pop(WORKOUT_PLAN_ERROR_KEY, None)
                _set_ui_state("active_plan")
                st.session_state.workout_plan_notice = (
                    "Workout plan deleted. Your profile is unchanged."
                )
                st.rerun()
            except Exception:
                st.error(
                    "The workout plan could not be deleted. "
                    "Your profile was not changed."
                )


def _plan_matches_profile(
    plan: WorkoutPlan,
    profile: dict[str, Any],
) -> bool:
    """Return whether the saved plan still validates for this profile."""

    try:
        validate_workout_plan(
            plan,
            profile=profile,
        )
    except WorkoutPlanValidationError:
        return False

    return True


def render_workout_plan_section(
    *,
    user_id: str,
    profile: dict[str, Any],
    profile_is_saved: bool,
) -> WorkoutPlan | None:
    """
    Render the complete v0.7 workflow and return the active saved plan.

    Returning the plan lets the conversational agent receive a compact
    summary without coupling the core agent to SQLite.
    """

    st.subheader("Structured workout plan")

    notice = st.session_state.pop(
        "workout_plan_notice",
        None,
    )

    if notice:
        st.success(str(notice))

    if not profile_is_saved:
        st.info(
            "Save a valid fitness profile before generating a workout "
            "plan."
        )
        return None

    try:
        active_plan = load_active_workout_plan(user_id)
    except (ValueError, WorkoutPlanValidationError):
        st.error(
            "The saved workout plan could not be loaded safely. "
            "Generate and save a replacement plan."
        )
        active_plan = None
    except Exception:
        st.error(
            "Workout-plan storage is temporarily unavailable. "
            "Your profile and conversation are unchanged."
        )
        return None

    ui_state = _initialize_ui_state(active_plan)
    draft = st.session_state.get(WORKOUT_PLAN_DRAFT_KEY)

    if ui_state == "draft" and draft is not None:
        _render_draft_actions(
            user_id=user_id,
            profile=profile,
            draft=draft,
        )
        return active_plan

    if active_plan is not None:
        if not _plan_matches_profile(active_plan, profile):
            st.warning(
                "This plan was created from older profile settings. "
                "Review it carefully and regenerate it to match your "
                "current goal, schedule, equipment, and limitations."
            )

        render_workout_plan(
            active_plan,
            heading="Your active plan",
        )
    else:
        st.info(
            "You do not have a saved workout plan yet. "
            "Generate a draft, review it, and save it when ready."
        )

    # The same placeholder owns builder, loading, and active actions. Creating
    # it before the synchronous provider call clears the prior form immediately
    # instead of leaving stale builder DOM beneath the loading status.
    workspace = st.empty()

    if ui_state == "generating":
        with workspace.container():
            _render_generating_state(
                user_id=user_id,
                profile=profile,
            )
        return active_plan

    if ui_state == "builder":
        with workspace.container():
            st.subheader(
                (
                    "Build a replacement plan"
                    if active_plan is not None
                    else "Build my workout"
                )
            )
            _render_generation_failure()
            with st.container(border=True):
                _render_generation_form()
        return active_plan

    if active_plan is not None:
        with workspace.container():
            _render_active_plan_actions(
                user_id=user_id,
                plan=active_plan,
            )
    else:
        with workspace.container():
            st.button(
                "Build my workout",
                type="primary",
                use_container_width=True,
                key="open_workout_plan_builder",
                on_click=_open_builder,
            )

    return active_plan
