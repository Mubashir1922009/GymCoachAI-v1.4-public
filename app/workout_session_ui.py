"""Streamlit workout-session tracking for GymCoachAI v0.8."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import streamlit as st

from core.progressive_overload import build_progressive_overload_suggestion
from core.workout_plan import WorkoutPlan, WorkoutPlanValidationError
from core.workout_session import (
    WorkoutSession,
    WorkoutSessionValidationError,
    build_workout_session_from_plan,
    validate_workout_session,
)
from storage.workout_sessions import (
    cancel_workout_session,
    complete_workout_session,
    list_workout_sessions,
    load_in_progress_workout_session,
    save_workout_session,
    update_workout_set,
)


WORKOUT_SESSION_NOTICE_KEY = "workout_session_notice"
WORKOUT_SESSION_ERROR_KEY = "workout_session_error"


def _format_timestamp(value: str | None) -> str:
    if not value:
        return "Unknown"
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return "Unknown"
    return parsed.strftime("%b %d, %Y at %H:%M UTC")


def _progress_counts(session: WorkoutSession) -> tuple[int, int, int, int]:
    total = 0
    completed = 0
    skipped = 0
    pending = 0
    for exercise in session["exercises"]:
        for set_log in exercise["sets"]:
            total += 1
            if set_log["status"] == "completed":
                completed += 1
            elif set_log["status"] == "skipped":
                skipped += 1
            else:
                pending += 1
    return total, completed, skipped, pending


BODYWEIGHT_EQUIPMENT_ALIASES = {
    "bodyweight",
    "body weight",
    "no equipment",
    "none",
    "unloaded",
}




def _normalize_exercise_name(value: str) -> str:
    """Normalize an exercise name for stable history matching."""

    return " ".join(str(value).strip().casefold().split())


def _format_load(weight_kg: float | None) -> str:
    if weight_kg is None:
        return "Bodyweight / no external load"
    return f"{weight_kg:g} kg"


def _format_completed_set(set_log: dict[str, Any]) -> str:
    return (
        f"Set {set_log['set_number']}: {_format_load(set_log['weight_kg'])} "
        f"× {set_log['completed_reps']} reps · RIR {set_log['actual_rir']}"
    )


def _find_previous_exercise_performance(
    sessions: list[WorkoutSession],
    exercise_name: str,
    *,
    exclude_session_id: str | None = None,
) -> tuple[WorkoutSession, dict[str, Any]] | None:
    """Return the newest completed matching exercise with recorded sets."""

    normalized_name = _normalize_exercise_name(exercise_name)
    if not normalized_name:
        return None

    for session in sessions:
        if session["status"] != "completed":
            continue
        if exclude_session_id and session["session_id"] == exclude_session_id:
            continue
        for exercise in session["exercises"]:
            if _normalize_exercise_name(exercise["exercise_name"]) != normalized_name:
                continue
            if any(item["status"] == "completed" for item in exercise["sets"]):
                return session, exercise
    return None


def _external_volume_kg(session: WorkoutSession) -> float:
    """Calculate simple external-load volume without estimating bodyweight."""

    total = 0.0
    for exercise in session["exercises"]:
        for set_log in exercise["sets"]:
            if (
                set_log["status"] == "completed"
                and set_log["weight_kg"] is not None
                and set_log["completed_reps"] is not None
            ):
                total += float(set_log["weight_kg"]) * int(
                    set_log["completed_reps"]
                )
    return total


def _render_previous_performance(
    *,
    sessions: list[WorkoutSession],
    current_session_id: str,
    exercise: dict[str, Any],
) -> None:
    previous = _find_previous_exercise_performance(
        sessions,
        exercise["exercise_name"],
        exclude_session_id=current_session_id,
    )
    if previous is not None:
        previous_session, previous_exercise = previous
        completed_sets = [
            set_log
            for set_log in previous_exercise["sets"]
            if set_log["status"] == "completed"
        ]
        with st.container(border=True):
            st.caption(
                "PREVIOUS PERFORMANCE · "
                f"{_format_timestamp(previous_session['completed_at'])}"
            )
            for set_log in completed_sets:
                st.write(_format_completed_set(set_log))

    try:
        suggestion = build_progressive_overload_suggestion(
            sessions,
            exercise,
            exclude_session_id=current_session_id,
        )
    except (TypeError, ValueError):
        return

    with st.container(border=True):
        st.caption("NEXT SESSION SUGGESTION")
        st.markdown(f"**{suggestion['title']}**")
        st.write(suggestion["guidance"])
        st.caption(
            f"Why: {suggestion['rationale']} · "
            f"Confidence: {suggestion['confidence']} "
            f"({suggestion['evidence_sessions']} completed session(s))"
        )
        st.caption(suggestion["safety_note"])


def _is_bodyweight_only(equipment: list[str]) -> bool:
    """Return True when an exercise needs no external resistance by default."""

    cleaned = {str(item).strip().casefold() for item in equipment if str(item).strip()}
    return bool(cleaned) and cleaned.issubset(BODYWEIGHT_EQUIPMENT_ALIASES)


def _show_notice() -> None:
    notice = st.session_state.pop(WORKOUT_SESSION_NOTICE_KEY, None)
    if notice:
        st.success(str(notice))
    error = st.session_state.pop(WORKOUT_SESSION_ERROR_KEY, None)
    if error:
        st.error(str(error))


def _safe_rerun_notice(message: str) -> None:
    st.session_state[WORKOUT_SESSION_NOTICE_KEY] = message
    st.rerun()


def _safe_rerun_error(message: str) -> None:
    st.session_state[WORKOUT_SESSION_ERROR_KEY] = message
    st.rerun()


def _start_workout(
    *,
    user_id: str,
    active_plan: WorkoutPlan,
    workout_day_number: int,
) -> None:
    try:
        session = build_workout_session_from_plan(
            active_plan,
            workout_day_number,
        )
        save_workout_session(user_id, session)
    except (ValueError, WorkoutSessionValidationError):
        _safe_rerun_error(
            "The workout could not be started safely. No session was saved."
        )
        return
    except Exception:
        _safe_rerun_error(
            "Workout-session storage is temporarily unavailable."
        )
        return
    _safe_rerun_notice("Workout started. Your progress is saved locally.")


def _save_set(
    *,
    user_id: str,
    session: WorkoutSession,
    exercise: dict[str, Any],
    set_log: dict[str, Any],
    status_label: str,
    no_external_weight: bool,
    weight_kg: float,
    completed_reps: int,
    actual_rir: int,
    notes: str,
) -> None:
    status_map = {
        "Pending": "pending",
        "Completed": "completed",
        "Skipped": "skipped",
    }
    status = status_map[status_label]
    try:
        if status == "completed":
            update_workout_set(
                user_id,
                session["session_id"],
                exercise["exercise_log_id"],
                set_log["set_log_id"],
                status="completed",
                weight_kg=None if no_external_weight else weight_kg,
                completed_reps=completed_reps,
                actual_rir=actual_rir,
                notes=notes,
            )
        elif status == "skipped":
            update_workout_set(
                user_id,
                session["session_id"],
                exercise["exercise_log_id"],
                set_log["set_log_id"],
                status="skipped",
                notes=notes,
            )
        else:
            update_workout_set(
                user_id,
                session["session_id"],
                exercise["exercise_log_id"],
                set_log["set_log_id"],
                status="pending",
                weight_kg=None if no_external_weight else weight_kg,
                notes=notes,
            )
    except (ValueError, WorkoutSessionValidationError):
        _safe_rerun_error(
            "This set could not be saved. Check the entered values and try again."
        )
        return
    except Exception:
        _safe_rerun_error("Workout progress could not be saved right now.")
        return
    _safe_rerun_notice(
        f"{exercise['exercise_name']} — Set {set_log['set_number']} saved."
    )


def _finish_session(
    *,
    user_id: str,
    session_id: str,
    notes: str,
    action: str,
) -> None:
    try:
        if action == "complete":
            complete_workout_session(user_id, session_id, notes=notes)
            message = "Workout completed and added to your history."
        else:
            cancel_workout_session(user_id, session_id, notes=notes)
            message = "Workout cancelled. Completed set data was preserved."
    except (ValueError, WorkoutSessionValidationError):
        _safe_rerun_error(
            "The workout could not be finished safely. Resolve pending sets first."
        )
        return
    except Exception:
        _safe_rerun_error("Workout-session storage is temporarily unavailable.")
        return
    _safe_rerun_notice(message)


def _render_set_form(
    *,
    user_id: str,
    session: WorkoutSession,
    exercise: dict[str, Any],
    set_log: dict[str, Any],
) -> None:
    prefix = set_log["set_log_id"]
    label_map = {
        "pending": "Pending",
        "completed": "Completed",
        "skipped": "Skipped",
    }
    options = ["Pending", "Completed", "Skipped"]
    current_label = label_map[set_log["status"]]

    with st.form(key=f"set_form_{prefix}"):
        st.markdown(
            f"**Set {set_log['set_number']}** · Target "
            f"{set_log['target_rep_min']}-{set_log['target_rep_max']} reps · "
            f"RIR {set_log['target_rir']}"
        )
        status_label = st.selectbox(
            "Set status",
            options,
            index=options.index(current_label),
            key=f"set_status_{prefix}",
        )

        bodyweight_only = _is_bodyweight_only(exercise["equipment"])
        no_external_weight = st.checkbox(
            "Bodyweight or no external load",
            value=(
                set_log["weight_kg"] is None
                and bodyweight_only
            ),
            key=f"set_no_weight_{prefix}",
            help=(
                "Keep this selected for bodyweight or unloaded work. "
                "Clear it to record an external load."
            ),
        )

        field_columns = st.columns(3)
        weight_kg = field_columns[0].number_input(
            "Weight (kg)",
            min_value=0.0,
            max_value=2000.0,
            value=float(set_log["weight_kg"] or 0.0),
            step=0.5,
            disabled=no_external_weight,
            key=f"set_weight_{prefix}",
        )
        completed_reps = field_columns[1].number_input(
            "Completed reps",
            min_value=1,
            max_value=500,
            value=int(
                set_log["completed_reps"]
                or set_log["target_rep_min"]
            ),
            step=1,
            key=f"set_reps_{prefix}",
        )
        actual_rir = field_columns[2].number_input(
            "Actual RIR",
            min_value=0,
            max_value=10,
            value=int(
                set_log["actual_rir"]
                if set_log["actual_rir"] is not None
                else set_log["target_rir"]
            ),
            step=1,
            key=f"set_rir_{prefix}",
        )
        if no_external_weight:
            field_columns[0].caption(
                "Uncheck ‘Bodyweight or no external load’ to enter weight."
            )
        notes = st.text_input(
            "Set notes",
            value=set_log["notes"],
            placeholder="Optional technique or difficulty note",
            key=f"set_notes_{prefix}",
        )
        submitted = st.form_submit_button(
            "Save set",
            use_container_width=True,
        )

    if submitted:
        _save_set(
            user_id=user_id,
            session=session,
            exercise=exercise,
            set_log=set_log,
            status_label=status_label,
            no_external_weight=no_external_weight,
            weight_kg=float(weight_kg),
            completed_reps=int(completed_reps),
            actual_rir=int(actual_rir),
            notes=notes,
        )


def _render_active_session(
    *,
    user_id: str,
    session: WorkoutSession,
    history: list[WorkoutSession],
) -> None:
    validated = validate_workout_session(session)
    total, completed, skipped, pending = _progress_counts(validated)

    st.subheader(
        f"Day {validated['workout_day_number']}: "
        f"{validated['workout_day_name']}"
    )
    st.caption(
        f"Started {_format_timestamp(validated['started_at'])} · "
        f"Plan: {validated['plan_title']}"
    )

    metrics = st.columns(4)
    metrics[0].metric("Total sets", total)
    metrics[1].metric("Completed", completed)
    metrics[2].metric("Skipped", skipped)
    metrics[3].metric("Remaining", pending)
    if total:
        st.progress((completed + skipped) / total)

    for exercise in validated["exercises"]:
        with st.expander(
            f"{exercise['exercise_order']}. {exercise['exercise_name']}",
            expanded=any(
                set_log["status"] == "pending"
                for set_log in exercise["sets"]
            ),
        ):
            st.caption(
                f"{exercise['planned_sets']} sets · "
                f"{exercise['rep_min']}-{exercise['rep_max']} reps · "
                f"RIR {exercise['target_rir']} · "
                f"Rest {exercise['rest_seconds']} sec"
            )
            st.write("Equipment: " + ", ".join(exercise["equipment"]))
            _render_previous_performance(
                sessions=history,
                current_session_id=validated["session_id"],
                exercise=exercise,
            )
            for set_log in exercise["sets"]:
                _render_set_form(
                    user_id=user_id,
                    session=validated,
                    exercise=exercise,
                    set_log=set_log,
                )

    st.divider()
    session_notes = st.text_area(
        "Workout notes",
        value=validated["notes"],
        placeholder="Optional overall workout notes",
        key=f"workout_session_notes_{validated['session_id']}",
    )

    action_columns = st.columns(2)
    if action_columns[0].button(
        "Complete workout",
        type="primary",
        use_container_width=True,
        disabled=pending > 0,
        key=f"complete_session_{validated['session_id']}",
    ):
        _finish_session(
            user_id=user_id,
            session_id=validated["session_id"],
            notes=session_notes,
            action="complete",
        )

    confirm_cancel = st.checkbox(
        "I want to cancel this workout",
        key=f"confirm_cancel_{validated['session_id']}",
    )
    if action_columns[1].button(
        "Cancel workout",
        use_container_width=True,
        disabled=not confirm_cancel,
        key=f"cancel_session_{validated['session_id']}",
    ):
        _finish_session(
            user_id=user_id,
            session_id=validated["session_id"],
            notes=session_notes,
            action="cancel",
        )

    if pending:
        st.info(
            "Complete or skip every remaining set before completing the workout."
        )


def _render_start_session(
    *,
    user_id: str,
    active_plan: WorkoutPlan | None,
) -> None:
    if active_plan is None:
        st.info(
            "Save a workout plan first. Then return here to start and track a session."
        )
        return

    try:
        day_options = {
            f"Day {day['day_number']}: {day['name']}": day["day_number"]
            for day in active_plan["days"]
        }
    except (KeyError, TypeError, WorkoutPlanValidationError):
        st.error("The active plan could not be used to start a workout safely.")
        return

    selected_label = st.selectbox(
        "Choose today’s workout",
        list(day_options),
        key="workout_session_day_selection",
    )
    selected_day = day_options[selected_label]

    if st.button(
        "Start workout",
        type="primary",
        use_container_width=True,
        key="start_workout_session",
    ):
        _start_workout(
            user_id=user_id,
            active_plan=active_plan,
            workout_day_number=selected_day,
        )


def _render_history_session(session: WorkoutSession) -> None:
    total, completed, skipped, _ = _progress_counts(session)
    status_label = session["status"].replace("_", " ").title()
    title = (
        f"{status_label} · Day {session['workout_day_number']}: "
        f"{session['workout_day_name']} · "
        f"{_format_timestamp(session['completed_at'])}"
    )

    with st.expander(title):
        st.caption(f"Plan: {session['plan_title']}")
        metrics = st.columns(4)
        metrics[0].metric("Exercises", len(session["exercises"]))
        metrics[1].metric("Completed sets", completed)
        metrics[2].metric("Skipped sets", skipped)
        metrics[3].metric(
            "External volume",
            f"{_external_volume_kg(session):g} kg",
            help=(
                "Weight × repetitions for externally loaded completed sets. "
                "Bodyweight work is not estimated."
            ),
        )
        if session["notes"]:
            st.write(f"**Workout notes:** {session['notes']}")

        for exercise in session["exercises"]:
            st.markdown(f"**{exercise['exercise_order']}. {exercise['exercise_name']}**")
            recorded = False
            for set_log in exercise["sets"]:
                if set_log["status"] == "completed":
                    st.write(_format_completed_set(set_log))
                    if set_log["notes"]:
                        st.caption(f"Set note: {set_log['notes']}")
                    recorded = True
                elif set_log["status"] == "skipped":
                    st.write(f"Set {set_log['set_number']}: Skipped")
                    if set_log["notes"]:
                        st.caption(f"Set note: {set_log['notes']}")
                    recorded = True
            if not recorded:
                st.caption("No completed or skipped sets were recorded.")

        st.caption(f"{completed} completed · {skipped} skipped · {total} total sets")


def _render_workout_history(
    *,
    sessions: list[WorkoutSession],
) -> None:
    st.subheader("Workout history")
    finished = [
        session for session in sessions if session["status"] != "in_progress"
    ]
    if not finished:
        st.caption("Completed and cancelled workouts will appear here.")
        return

    completed_count = sum(
        session["status"] == "completed" for session in finished
    )
    cancelled_count = sum(
        session["status"] == "cancelled" for session in finished
    )
    total_completed_sets = sum(
        _progress_counts(session)[1] for session in finished
    )

    summary = st.columns(3)
    summary[0].metric("Completed workouts", completed_count)
    summary[1].metric("Cancelled workouts", cancelled_count)
    summary[2].metric("Completed sets", total_completed_sets)

    controls = st.columns(2)
    status_label = controls[0].selectbox(
        "History filter",
        ["All finished", "Completed", "Cancelled"],
        key="workout_history_status_filter",
    )
    visible_limit = controls[1].selectbox(
        "Show latest",
        [5, 10, 20],
        key="workout_history_limit",
    )

    status_map = {
        "Completed": "completed",
        "Cancelled": "cancelled",
    }
    selected_status = status_map.get(status_label)
    visible = [
        session
        for session in finished
        if selected_status is None or session["status"] == selected_status
    ][: int(visible_limit)]

    if not visible:
        st.caption("No workouts match this history filter.")
        return

    for session in visible:
        _render_history_session(session)


def render_workout_session_section(
    *,
    user_id: str,
    profile_is_saved: bool,
    active_plan: WorkoutPlan | None,
) -> WorkoutSession | None:
    """Render start, resume, set logging, completion and recent history."""

    st.header("Train & Log")
    st.caption(
        "Start a plan day, record each set, resume later, and preserve workout history."
    )
    _show_notice()

    if not profile_is_saved:
        st.info("Save a fitness profile before tracking workouts.")
        return None

    try:
        in_progress = load_in_progress_workout_session(user_id)
        history = list_workout_sessions(user_id, limit=20)
    except (ValueError, WorkoutSessionValidationError):
        st.error("Workout history could not be loaded safely.")
        return None
    except Exception:
        st.error("Workout-session storage is temporarily unavailable.")
        return None

    if in_progress is None:
        _render_start_session(user_id=user_id, active_plan=active_plan)
    else:
        _render_active_session(
            user_id=user_id,
            session=in_progress,
            history=history,
        )

    st.divider()
    _render_workout_history(sessions=history)
    return in_progress


__all__ = ["render_workout_session_section"]
