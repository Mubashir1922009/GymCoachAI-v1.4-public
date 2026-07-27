from __future__ import annotations

import logging
import re
from typing import Any

import streamlit as st

from app.dashboard_ui import (
    ASK_COACH_SECTION,
    OVERVIEW_SECTION,
    WORKOUT_PLAN_SECTION,
    render_ask_coach_intro,
    render_main_tabs,
    render_quick_actions,
    render_sidebar_navigation,
    render_starter_questions,
)
from app.onboarding_ui import render_onboarding_progress
from app.readiness_ui import render_readiness_section
from app.training_insights_ui import render_training_insights_section
from app.workout_plan_ui import render_workout_plan_section
from app.workout_session_ui import render_workout_session_section
from config.settings import LOCAL_USER_ID
from core.agent import run_agent
from core.knowledge_retrieval import unique_research_sources
from core.onboarding import build_onboarding_progress
from core.profile import create_default_profile, normalize_profile
from core.runtime import build_runtime_status
from core.safety import MAX_QUESTION_CHARS
from core.workout_plan import (
    WorkoutPlanValidationError,
    workout_plan_summary,
)
from storage.database import (
    delete_profile,
    initialize_database,
    load_profile,
    profile_exists,
    save_profile,
)
from storage.readiness_check_ins import load_latest_readiness_check_in
from storage.workout_plans import load_active_workout_plan
from storage.workout_sessions import list_workout_sessions


_logger = logging.getLogger(__name__)


# =========================================================
# Page configuration
# =========================================================

st.set_page_config(
    page_title="GymCoachAI",
    page_icon="🏋️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# =========================================================
# App constants
# =========================================================

GOAL_LABELS: dict[str, str] = {
    "general_fitness": "General Fitness",
    "muscle_gain": "Muscle Gain",
    "fat_loss": "Fat Loss",
    "strength": "Strength",
    "endurance": "Endurance",
}

GOAL_ICONS: dict[str, str] = {
    "general_fitness": "⚡",
    "muscle_gain": "💪",
    "fat_loss": "🔥",
    "strength": "🏋️",
    "endurance": "🏃",
}

EXPERIENCE_LABELS: dict[str, str] = {
    "beginner": "Beginner",
    "intermediate": "Intermediate",
    "advanced": "Advanced",
}

COMMON_EQUIPMENT: list[str] = [
    "Bodyweight",
    "Dumbbells",
    "Barbell",
    "Bench",
    "Squat rack",
    "Cable machine",
    "Smith machine",
    "Pull-up bar",
    "Resistance bands",
    "Machines",
    "Leg press",
    "Treadmill",
    "Exercise bike",
]

WELCOME_MESSAGE = """
### Welcome to GymCoachAI

Your profile-aware fitness assistant is ready.

Save your profile in the sidebar, then ask about workouts, progression,
exercise technique, recovery, nutrition, or fitness research.
"""


# =========================================================
# Styling
# =========================================================

def apply_styles() -> None:
    """Apply a polished dark interface without rendering custom HTML content."""

    st.markdown(
        """
<style>
:root {
    color-scheme: dark;
    --gc-bg: #07111f;
    --gc-panel: rgba(15, 28, 48, 0.82);
    --gc-panel-strong: rgba(18, 34, 57, 0.94);
    --gc-border: rgba(148, 163, 184, 0.17);
    --gc-border-hover: rgba(56, 189, 248, 0.42);
    --gc-text: #f8fafc;
    --gc-muted: #d7e2f0;
    --gc-blue: #38bdf8;
    --gc-blue-strong: #2563eb;
}

.stApp {
    background:
        radial-gradient(circle at 85% 5%, rgba(37, 99, 235, 0.14), transparent 28%),
        radial-gradient(circle at 15% 92%, rgba(14, 165, 233, 0.08), transparent 30%),
        linear-gradient(135deg, #06101d 0%, #0a1728 50%, #07111f 100%);
    color: var(--gc-text);
}

[data-testid="stHeader"] {
    background: transparent;
}

.block-container {
    max-width: 1220px;
    padding-top: 1.6rem;
    padding-bottom: 6rem;
}

[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #081321 0%, #0b192b 100%);
    border-right: 1px solid var(--gc-border);
}

[data-testid="stSidebar"] .block-container {
    padding-top: 1.1rem;
}

div[data-testid="stVerticalBlockBorderWrapper"] {
    border: 1px solid var(--gc-border);
    border-radius: 20px;
    background: linear-gradient(
        145deg,
        rgba(19, 36, 60, 0.80),
        rgba(11, 24, 42, 0.78)
    );
    box-shadow:
        0 18px 38px rgba(0, 0, 0, 0.20),
        inset 0 1px 0 rgba(255, 255, 255, 0.035);
    transition:
        transform 170ms ease,
        border-color 170ms ease,
        box-shadow 170ms ease;
}

div[data-testid="stVerticalBlockBorderWrapper"]:hover {
    transform: translateY(-2px);
    border-color: var(--gc-border-hover);
    box-shadow:
        0 23px 46px rgba(0, 0, 0, 0.25),
        0 0 22px rgba(56, 189, 248, 0.045);
}

[data-testid="stMetric"] {
    padding: 0.1rem 0;
}

[data-testid="stMetricLabel"] {
    color: var(--gc-muted);
}

[data-testid="stMetricValue"] {
    color: var(--gc-text);
    font-size: 1.35rem;
}

[data-testid="stChatMessage"] {
    border: 1px solid var(--gc-border);
    border-radius: 18px;
    background: rgba(12, 25, 43, 0.74);
    box-shadow: 0 12px 28px rgba(0, 0, 0, 0.16);
    margin-bottom: 0.8rem;
    padding: 0.9rem 1rem;
}

[data-testid="stChatInput"] {
    border: 1px solid rgba(56, 189, 248, 0.25);
    border-radius: 18px;
    background: rgba(8, 19, 34, 0.97);
    box-shadow: 0 16px 34px rgba(0, 0, 0, 0.24);
}

div.stButton > button,
div[data-testid="stFormSubmitButton"] > button {
    min-height: 42px;
    border-radius: 12px;
    border: 1px solid rgba(148, 163, 184, 0.20);
    background: linear-gradient(
        145deg,
        rgba(27, 48, 76, 0.96),
        rgba(15, 31, 53, 0.96)
    );
    color: #f8fafc;
    font-weight: 700;
    transition:
        transform 150ms ease,
        border-color 150ms ease,
        box-shadow 150ms ease;
}

div.stButton > button:hover,
div[data-testid="stFormSubmitButton"] > button:hover {
    transform: translateY(-2px);
    border-color: rgba(56, 189, 248, 0.55);
    box-shadow:
        0 12px 25px rgba(0, 0, 0, 0.22),
        0 0 18px rgba(56, 189, 248, 0.06);
}

div[data-testid="stFormSubmitButton"] > button {
    background: linear-gradient(135deg, #0284c7, #2563eb);
    border-color: rgba(125, 211, 252, 0.28);
}

div[data-baseweb="input"] > div,
div[data-baseweb="select"] > div,
div[data-baseweb="base-input"],
textarea {
    border-radius: 12px !important;
}

div[data-testid="stExpander"] {
    border: 1px solid var(--gc-border);
    border-radius: 14px;
    background: rgba(11, 24, 42, 0.56);
    overflow: hidden;
}

[data-testid="stTabs"] [data-baseweb="tab-list"] {
    gap: 0.45rem;
    background: rgba(7, 17, 31, 0.58);
    border: 1px solid var(--gc-border);
    border-radius: 15px;
    padding: 0.35rem;
}

[data-testid="stTabs"] [data-baseweb="tab"] {
    min-height: 42px;
    border-radius: 11px;
    padding: 0.55rem 0.9rem;
}

[data-testid="stTabs"] [aria-selected="true"] {
    background: linear-gradient(135deg, rgba(2, 132, 199, 0.35), rgba(37, 99, 235, 0.32));
}

[data-testid="stAlert"] {
    border-radius: 14px;
}

hr {
    border-color: rgba(148, 163, 184, 0.13);
}

a {
    color: #7dd3fc;
}


/* Readable supporting text without overriding widget internals */
[data-testid="stCaptionContainer"],
[data-testid="stCaptionContainer"] p,
[data-testid="stWidgetLabel"],
[data-testid="stWidgetLabel"] p,
[data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] li {
    color: #dce8f7 !important;
}

[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] small {
    color: #e5eef9 !important;
}

/*
 * Streamlit 1.59 widget surfaces.
 * Keep these selectors rooted to specific widget test IDs so component
 * internals never inherit an unrelated global text color.
 */
[data-testid="stTextInputRootElement"],
[data-testid="stTextAreaRootElement"],
[data-testid="stNumberInput"] div[data-baseweb="input"],
[data-testid="stNumberInput"] div[data-baseweb="base-input"],
[data-testid="stSelectbox"] [role="group"],
[data-testid="stMultiSelect"] div[data-baseweb="select"] > div,
[data-testid="stChatInput"] > div {
    background: #0d1b2e !important;
    border: 1px solid rgba(148, 163, 184, 0.34) !important;
    border-radius: 12px !important;
}

[data-testid="stTextInputRootElement"]:focus-within,
[data-testid="stTextAreaRootElement"]:focus-within,
[data-testid="stNumberInput"] div[data-baseweb="input"]:focus-within,
[data-testid="stNumberInput"] div[data-baseweb="base-input"]:focus-within,
[data-testid="stSelectbox"] [role="group"]:focus-within,
[data-testid="stMultiSelect"] div[data-baseweb="select"] > div:focus-within,
[data-testid="stChatInput"] > div:focus-within {
    border-color: #38bdf8 !important;
    box-shadow: 0 0 0 2px rgba(56, 189, 248, 0.20) !important;
}

[data-testid="stTextInput"] input,
[data-testid="stTextArea"] textarea,
[data-testid="stNumberInput"] input,
[data-testid="stSelectbox"] input[role="combobox"],
[data-testid="stMultiSelect"] input,
[data-testid="stChatInputTextArea"] {
    background: transparent !important;
    color: #ffffff !important;
    -webkit-text-fill-color: #ffffff !important;
    caret-color: #38bdf8 !important;
    opacity: 1 !important;
}

/* Number inputs need explicit styling for the input, wrapper and step buttons.
 * This prevents the browser/BaseWeb light theme from producing white fields
 * with nearly invisible values.
 */
[data-testid="stNumberInput"] {
    position: relative !important;
    z-index: 2 !important;
}

[data-testid="stNumberInput"] div[data-baseweb="input"],
[data-testid="stNumberInput"] div[data-baseweb="base-input"],
[data-testid="stNumberInput"] div[data-baseweb="input"] > div,
[data-testid="stNumberInput"] div[data-baseweb="base-input"] > div {
    background-color: #0d1b2e !important;
    color: #ffffff !important;
}

[data-testid="stNumberInput"] input {
    background-color: #0d1b2e !important;
    color: #ffffff !important;
    -webkit-text-fill-color: #ffffff !important;
    caret-color: #38bdf8 !important;
    opacity: 1 !important;
    pointer-events: auto !important;
}

[data-testid="stNumberInput"] button {
    background: #132b48 !important;
    color: #eef6ff !important;
    border-color: rgba(148, 163, 184, 0.28) !important;
}

[data-testid="stNumberInput"] button:hover {
    background: #1c3b60 !important;
    color: #ffffff !important;
}

[data-testid="stNumberInput"] button svg {
    color: #eef6ff !important;
    fill: #eef6ff !important;
}

[data-testid="stNumberInput"] input:disabled {
    background-color: #142337 !important;
    color: #c9d6e5 !important;
    -webkit-text-fill-color: #c9d6e5 !important;
    opacity: 1 !important;
}

[data-testid="stTextInput"] input::placeholder,
[data-testid="stTextArea"] textarea::placeholder,
[data-testid="stNumberInput"] input::placeholder,
[data-testid="stSelectbox"] input[role="combobox"]::placeholder,
[data-testid="stMultiSelect"] input::placeholder,
[data-testid="stChatInputTextArea"]::placeholder {
    color: #aebdd0 !important;
    -webkit-text-fill-color: #aebdd0 !important;
    opacity: 1 !important;
}

[data-testid="stSelectbox"] [role="group"] span,
[data-testid="stSelectbox"] [role="group"] svg,
[data-testid="stMultiSelect"] div[data-baseweb="select"] span,
[data-testid="stMultiSelect"] div[data-baseweb="select"] svg {
    color: #ffffff !important;
    fill: #dce8f7 !important;
}

[data-testid="stMultiSelect"] [data-baseweb="tag"] {
    background: #173252 !important;
    color: #f8fbff !important;
}

ul[role="listbox"],
div[role="listbox"] {
    background: #0d1b2e !important;
    border: 1px solid rgba(148, 163, 184, 0.30) !important;
}

li[role="option"],
div[role="option"] {
    color: #f8fbff !important;
    background: #0d1b2e !important;
}

li[role="option"]:hover,
div[role="option"]:hover {
    background: #173252 !important;
}

/* Browser autofill remains readable on the same dark widget surface. */
[data-testid="stTextInput"] input:-webkit-autofill,
[data-testid="stTextInput"] input:-webkit-autofill:hover,
[data-testid="stTextInput"] input:-webkit-autofill:focus,
[data-testid="stTextArea"] textarea:-webkit-autofill,
[data-testid="stChatInputTextArea"]:-webkit-autofill {
    -webkit-text-fill-color: #ffffff !important;
    box-shadow: 0 0 0 1000px #0d1b2e inset !important;
    caret-color: #38bdf8 !important;
}

[data-testid="stTextInput"] input:disabled,
[data-testid="stTextArea"] textarea:disabled,
[data-testid="stNumberInput"] input:disabled,
[data-testid="stSelectbox"] [aria-disabled="true"],
[data-testid="stMultiSelect"] [aria-disabled="true"],
[data-testid="stChatInputTextArea"]:disabled {
    color: #b9c7d8 !important;
    -webkit-text-fill-color: #b9c7d8 !important;
    opacity: 0.82 !important;
}

[data-testid="stMetricLabel"],
[data-testid="stMetricLabel"] p {
    color: #d4e1f0 !important;
    font-weight: 650 !important;
}

[data-testid="stMetricValue"],
[data-testid="stMetricValue"] div {
    color: #ffffff !important;
    text-shadow: 0 1px 12px rgba(255, 255, 255, 0.05);
}

[data-testid="stSidebar"] h1,
[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3,
[data-testid="stSidebar"] h4,
.stApp h1,
.stApp h2,
.stApp h3,
.stApp h4 {
    color: #ffffff !important;
}

div.stButton > button:disabled {
    color: #c8d5e5 !important;
    opacity: 0.72 !important;
}

[data-testid="stAlert"] p {
    color: #f5f8fc !important;
}

[data-testid="stExpander"] summary,
[data-testid="stExpander"] summary p {
    color: #eef5ff !important;
    font-weight: 650 !important;
}

[data-testid="stExpander"] summary {
    background: #0d1b2e !important;
}

[data-testid="stExpander"] summary svg {
    color: #38bdf8 !important;
    fill: #38bdf8 !important;
}

@media (max-width: 800px) {
    .block-container {
        padding-top: 1rem;
    }

    div[data-testid="stVerticalBlockBorderWrapper"]:hover {
        transform: none;
    }
}

@media (prefers-reduced-motion: reduce) {
    *,
    *::before,
    *::after {
        animation-duration: 0.01ms !important;
        animation-iteration-count: 1 !important;
        transition-duration: 0.01ms !important;
    }
}
</style>
        """,
        unsafe_allow_html=True,
    )


apply_styles()


# =========================================================
# Utility functions
# =========================================================

def unique_strings(values: list[str]) -> list[str]:
    """Return clean, non-empty, case-insensitively unique strings."""

    cleaned: list[str] = []
    seen: set[str] = set()

    for value in values:
        item = str(value).strip()
        key = item.casefold()

        if item and key not in seen:
            cleaned.append(item)
            seen.add(key)

    return cleaned


def parse_list_input(value: str) -> list[str]:
    """Split comma, semicolon, or newline-separated text into a list."""

    parts = re.split(r"[,;\n]+", value)
    return unique_strings(parts)


def parse_required_age(value: str) -> int:
    """Validate the required age field."""

    cleaned = value.strip()

    if not cleaned:
        raise ValueError("Age is required.")

    if not cleaned.isdigit():
        raise ValueError("Age must be a whole number.")

    age = int(cleaned)

    if age < 13 or age > 100:
        raise ValueError("Age must be between 13 and 100.")

    return age


def clean_link_title(value: Any) -> str:
    """Prevent source titles from breaking Markdown links."""

    return (
        str(value or "Web source")
        .replace("[", "(")
        .replace("]", ")")
        .strip()
        or "Web source"
    )


# =========================================================
# Database and session initialization
# =========================================================

runtime_status = build_runtime_status()

try:
    initialize_database()
except Exception:
    _logger.exception("Local database initialization failed.")
    st.error(
        "GymCoachAI could not initialize local storage. "
        "Check folder permissions and restart the app."
    )
    st.stop()


if "profile" not in st.session_state:
    stored_profile = load_profile(LOCAL_USER_ID)
    st.session_state.profile = (
        stored_profile
        if stored_profile is not None
        else create_default_profile()
    )


if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": WELCOME_MESSAGE,
            "metadata": None,
        }
    ]


if "pending_question" not in st.session_state:
    st.session_state.pending_question = None


if "notice" not in st.session_state:
    st.session_state.notice = None


# =========================================================
# Agent result helpers
# =========================================================

def build_metadata(result: dict[str, Any]) -> dict[str, Any]:
    """Extract useful routing, profile, and evidence information."""

    rag_results = result.get("rag_results", [])
    web_results = result.get("web_results", [])
    profile = result.get("profile", {})

    web_sources: list[dict[str, str]] = []

    for item in web_results:
        url = str(item.get("url", "")).strip()

        if url:
            web_sources.append(
                {
                    "title": clean_link_title(item.get("title")),
                    "url": url,
                }
            )

    return {
        "route": result.get("route", "unknown"),
        "rag_count": len(rag_results),
        "web_count": len(web_results),
        "rag_sources": unique_research_sources(rag_results),
        "web_sources": web_sources,
        "error": result.get("error"),
        "safety_level": result.get("safety_level", "standard"),
        "safety_categories": result.get("safety_categories", []),
        "profile_age": profile.get("age"),
        "profile_goal": profile.get("goal", "general_fitness"),
        "profile_days": profile.get("training_days_per_week", 3),
        "profile_session_minutes": profile.get("session_minutes", 60),
    }


def render_metadata(metadata: dict[str, Any] | None) -> None:
    """Render transparent information about how an answer was produced."""

    if not metadata:
        return

    with st.expander("How this answer was built"):
        route = str(metadata.get("route", "unknown"))

        info_col_1, info_col_2, info_col_3, info_col_4 = st.columns(4)

        info_col_1.metric("Route", route.upper())
        info_col_2.metric(
            "Knowledge results",
            int(metadata.get("rag_count", 0)),
        )
        info_col_3.metric(
            "Web results",
            int(metadata.get("web_count", 0)),
        )
        safety_level = str(
            metadata.get("safety_level", "standard")
        ).strip().title()
        info_col_4.metric("Safety", safety_level or "Standard")

        profile_age = metadata.get("profile_age")
        profile_goal = str(
            metadata.get("profile_goal", "general_fitness")
        )

        st.caption(
            "Profile used: "
            f"age {profile_age if profile_age is not None else 'unknown'} · "
            f"{GOAL_LABELS.get(profile_goal, profile_goal)} · "
            f"{metadata.get('profile_days', 3)} days/week · "
            f"{metadata.get('profile_session_minutes', 60)} minutes"
        )

        error = metadata.get("error")

        if error:
            st.warning(str(error))

        rag_sources = metadata.get("rag_sources", [])

        if rag_sources:
            st.markdown("**Research sources**")

            for source in rag_sources:
                rag_label = str(source.get("rag_label", "RAG")).strip()
                title = str(source.get("title", "Research source")).strip()
                publisher = str(source.get("publisher", "")).strip()
                year = source.get("publication_year")
                page = source.get("page_number")
                evidence_type = str(source.get("evidence_type", "")).strip()

                details = [title]
                if publisher:
                    details.append(publisher)
                if year:
                    details.append(str(year))
                if page:
                    details.append(f"page {page}")
                if evidence_type:
                    details.append(evidence_type.replace("_", " "))

                st.markdown(f"**[{rag_label}]** " + " · ".join(details))

        web_sources = metadata.get("web_sources", [])

        if web_sources:
            st.markdown("**Web sources**")

            for index, source in enumerate(web_sources, start=1):
                st.markdown(
                    f"{index}. [{source['title']}]({source['url']})"
                )


def render_chat_message(message: dict[str, Any]) -> None:
    """Render one stored conversation message."""

    role = str(message.get("role", "assistant"))
    content = str(message.get("content", ""))
    metadata = message.get("metadata")

    avatar = "🧑" if role == "user" else "🏋️"

    with st.chat_message(role, avatar=avatar):
        st.markdown(content)

        if role == "assistant":
            render_metadata(metadata)


# =========================================================
# Current profile state
# =========================================================

has_saved_profile = profile_exists(LOCAL_USER_ID)
current_profile = normalize_profile(st.session_state.profile)


# =========================================================
# Sidebar
# =========================================================

with st.sidebar:
    st.title("🏋️ GymCoachAI")
    st.caption("Evidence-based coaching with private local profile memory.")

    render_sidebar_navigation()
    st.divider()

    with st.expander("System status"):
        st.caption(f"Version {runtime_status.app_version}")
        st.write(
            "**Local storage:** "
            + ("Ready" if runtime_status.local_storage_ready else "Check permissions")
        )
        st.write(
            "**AI coach:** "
            + ("Configured" if runtime_status.openrouter_configured else "API key needed")
        )
        st.write(
            "**Web research:** "
            + ("Configured" if runtime_status.tavily_configured else "Optional API key needed")
        )
        st.write(
            "**Local research:** "
            + ("Ready" if runtime_status.research_database_ready else "Not built yet")
        )
        st.caption(
            "This status never displays API keys or secret values."
        )

    if has_saved_profile:
        st.success("Profile saved locally")
    else:
        st.warning("Complete your profile to unlock coaching")

    st.divider()
    st.subheader("Fitness profile")
    st.caption("Fields marked with * are required.")

    goal_options = list(GOAL_LABELS.keys())
    experience_options = list(EXPERIENCE_LABELS.keys())

    equipment_options = unique_strings(
        COMMON_EQUIPMENT + current_profile["equipment"]
    )

    current_age_value = (
        str(current_profile["age"])
        if current_profile["age"] is not None
        else ""
    )

    with st.form("fitness_profile_form"):
        st.markdown("**Personal information**")

        name_input = st.text_input(
            "Name",
            value=current_profile["name"],
            placeholder="How should the coach address you?",
        )

        age_input = st.text_input(
            "Age *",
            value=current_age_value,
            placeholder="Enter your age",
            help="Required for age-appropriate safety guidance.",
        )

        st.markdown("**Training preferences**")

        goal_input = st.selectbox(
            "Primary goal *",
            options=goal_options,
            index=goal_options.index(current_profile["goal"]),
            format_func=lambda value: (
                f"{GOAL_ICONS[value]} {GOAL_LABELS[value]}"
            ),
        )

        experience_input = st.selectbox(
            "Experience level *",
            options=experience_options,
            index=experience_options.index(
                current_profile["experience_level"]
            ),
            format_func=lambda value: EXPERIENCE_LABELS[value],
        )

        days_input = st.slider(
            "Training days per week *",
            min_value=1,
            max_value=7,
            value=current_profile["training_days_per_week"],
        )

        session_input = st.slider(
            "Session duration *",
            min_value=15,
            max_value=180,
            value=current_profile["session_minutes"],
            step=5,
            format="%d minutes",
        )

        st.markdown("**Equipment and limitations**")

        equipment_input = st.multiselect(
            "Available equipment",
            options=equipment_options,
            default=current_profile["equipment"],
            placeholder="Choose available equipment",
        )

        other_equipment_input = st.text_input(
            "Other equipment",
            placeholder="Separate multiple items with commas",
        )

        limitations_input = st.text_area(
            "Limitations or injuries",
            value=", ".join(current_profile["limitations"]),
            placeholder=(
                "Example: knee discomfort, limited shoulder mobility"
            ),
        )

        notes_input = st.text_area(
            "Additional preferences",
            value=current_profile["notes"],
            placeholder=(
                "Exercise preferences, schedule details, or useful context"
            ),
        )

        profile_submitted = st.form_submit_button(
            "Save fitness profile",
            use_container_width=True,
        )

    if profile_submitted:
        try:
            validated_age = parse_required_age(age_input)

            combined_equipment = unique_strings(
                equipment_input
                + parse_list_input(other_equipment_input)
            )

            saved_profile = save_profile(
                user_id=LOCAL_USER_ID,
                profile={
                    "name": name_input,
                    "age": validated_age,
                    "goal": goal_input,
                    "experience_level": experience_input,
                    "training_days_per_week": days_input,
                    "session_minutes": session_input,
                    "equipment": combined_equipment,
                    "limitations": parse_list_input(limitations_input),
                    "notes": notes_input,
                },
            )

            st.session_state.profile = saved_profile
            st.session_state.notice = "Profile saved successfully."
            st.rerun()

        except ValueError as validation_error:
            st.error(str(validation_error))

        except Exception:
            _logger.exception("Profile save failed.")
            st.error(
                "The profile could not be saved. Check local storage "
                "permissions and try again."
            )

    st.divider()

    with st.expander("Current profile", expanded=has_saved_profile):
        active_sidebar_profile = normalize_profile(
            st.session_state.profile
        )

        if has_saved_profile:
            st.write(
                f"**Age:** {active_sidebar_profile['age']}"
            )
            st.write(
                "**Goal:** "
                f"{GOAL_LABELS.get(active_sidebar_profile['goal'], active_sidebar_profile['goal'])}"
            )
            st.write(
                "**Experience:** "
                f"{EXPERIENCE_LABELS.get(active_sidebar_profile['experience_level'], active_sidebar_profile['experience_level'])}"
            )
            st.write(
                "**Schedule:** "
                f"{active_sidebar_profile['training_days_per_week']} days/week"
            )
            st.write(
                "**Session:** "
                f"{active_sidebar_profile['session_minutes']} minutes"
            )

            if active_sidebar_profile["equipment"]:
                st.write(
                    "**Equipment:** "
                    + ", ".join(active_sidebar_profile["equipment"])
                )
        else:
            st.caption("No profile has been saved yet.")

    if st.button(
        "Clear conversation",
        use_container_width=True,
        key="clear_conversation_button",
    ):
        st.session_state.messages = [
            {
                "role": "assistant",
                "content": WELCOME_MESSAGE,
                "metadata": None,
            }
        ]
        st.session_state.notice = "Conversation cleared."
        st.rerun()

    with st.expander("Privacy and profile deletion"):
        st.caption(
            "Your profile is stored locally in data/gymcoach.db "
            "and should remain excluded from Git."
        )

        confirm_delete = st.checkbox(
            "I understand this permanently removes my saved profile.",
            key="confirm_profile_delete",
        )

        if st.button(
            "Delete saved profile",
            use_container_width=True,
            disabled=not confirm_delete or not has_saved_profile,
            key="delete_profile_button",
        ):
            try:
                delete_profile(LOCAL_USER_ID)

                st.session_state.profile = create_default_profile()
                st.session_state.workout_plan_draft = None
                st.session_state.workout_builder_open = False
                st.session_state.workout_plan_ui_state = "builder"
                st.session_state.main_section = OVERVIEW_SECTION
                st.session_state.messages = [
                    {
                        "role": "assistant",
                        "content": WELCOME_MESSAGE,
                        "metadata": None,
                    }
                ]
                st.session_state.confirm_profile_delete = False
                st.session_state.notice = "Saved profile deleted."
                st.rerun()

            except Exception:
                _logger.exception("Profile deletion failed.")
                st.error(
                    "The saved profile could not be deleted. "
                    "Check local storage permissions and try again."
                )

    st.caption(
        "GymCoachAI provides educational fitness guidance and does "
        "not replace a qualified medical or fitness professional."
    )


# =========================================================
# Main dashboard
# =========================================================

active_profile = normalize_profile(st.session_state.profile)
display_name = active_profile["name"].strip() or "Athlete"

active_workout_plan = None
active_plan_load_error = False

if has_saved_profile:
    try:
        active_workout_plan = load_active_workout_plan(
            LOCAL_USER_ID
        )
    except (ValueError, WorkoutPlanValidationError):
        active_plan_load_error = True
    except Exception:
        active_plan_load_error = True

try:
    active_workout_plan_summary = workout_plan_summary(
        active_workout_plan
    )
except WorkoutPlanValidationError:
    active_workout_plan_summary = ""
    active_plan_load_error = True

latest_readiness = None
readiness_load_error = False
completed_workout_count = 0
workout_history_load_error = False

if has_saved_profile:
    try:
        latest_readiness = load_latest_readiness_check_in(LOCAL_USER_ID)
    except Exception:
        readiness_load_error = True

    try:
        workout_history = list_workout_sessions(LOCAL_USER_ID, limit=100)
        completed_workout_count = sum(
            1 for session in workout_history
            if session["status"] == "completed"
        )
    except Exception:
        workout_history_load_error = True

onboarding_progress = build_onboarding_progress(
    profile_is_saved=has_saved_profile,
    active_plan_is_saved=active_workout_plan is not None,
    readiness_check_in_count=1 if latest_readiness is not None else 0,
    completed_workout_count=completed_workout_count,
)

notice = st.session_state.pop("notice", None)

if notice:
    st.success(notice)

overview_tab, workout_tab, coach_tab = render_main_tabs()

if overview_tab.open:
    with overview_tab:
        with st.container(border=True):
            st.caption(
                "YOUR TRAINING HUB"
                if has_saved_profile
                else "SETUP IN PROGRESS"
            )
            st.title(f"Train smarter, {display_name}.")
            st.write(
                "Plan your training, check daily readiness, log workouts, "
                "review progress, and ask your coach from one private workspace."
            )
            st.caption(
                f"{EXPERIENCE_LABELS.get(active_profile['experience_level'], active_profile['experience_level'])} "
                f"· {active_profile['training_days_per_week']} training days/week "
                f"· {active_profile['session_minutes']}-minute sessions"
            )

        render_onboarding_progress(onboarding_progress)

        st.subheader("Today at a glance")
        summary_columns = st.columns(4)
        goal_key = active_profile["goal"]

        with summary_columns[0]:
            with st.container(border=True):
                st.metric(
                    "Primary goal",
                    f"{GOAL_ICONS.get(goal_key, '⚡')} "
                    f"{GOAL_LABELS.get(goal_key, goal_key)}",
                )

        with summary_columns[1]:
            with st.container(border=True):
                if active_plan_load_error:
                    plan_status = "Unavailable"
                elif active_workout_plan is None:
                    plan_status = "Not saved"
                else:
                    plan_status = active_workout_plan["title"]
                st.metric("Active plan", plan_status)

        with summary_columns[2]:
            with st.container(border=True):
                if readiness_load_error:
                    readiness_status = "Unavailable"
                elif latest_readiness is None:
                    readiness_status = "Not checked"
                else:
                    readiness_status = latest_readiness["recommendation"]["title"]
                st.metric("Latest readiness", readiness_status)

        with summary_columns[3]:
            with st.container(border=True):
                workout_status = (
                    "Unavailable"
                    if workout_history_load_error
                    else str(completed_workout_count)
                )
                st.metric("Completed workouts", workout_status)

        render_quick_actions(
            profile_is_saved=has_saved_profile
        )

        if not has_saved_profile:
            st.info(
                "Save the required profile information in the sidebar "
                "before using coaching or training tools."
            )

        if active_plan_load_error:
            st.warning(
                "The active-plan status could not be loaded safely. "
                "Open Training to generate a replacement."
            )

        if readiness_load_error or workout_history_load_error:
            st.warning(
                "Some readiness or workout history could not be loaded. "
                "Your saved profile and active plan were not changed."
            )

elif workout_tab.open:
    with workout_tab:
        with st.container(border=True):
            st.caption("TRAINING WORKSPACE")
            st.header("Plan, prepare, train, and review")
            st.write(
                "Use the four focused areas below. Your saved plan and history "
                "remain connected while each task stays easy to find."
            )

        plan_area, readiness_area, insights_area, tracker_area = st.tabs(
            [
                "1 · Workout plan",
                "2 · Readiness",
                "3 · Weekly insights",
                "4 · Workout tracker",
            ]
        )

        with plan_area:
            section_active_plan = render_workout_plan_section(
                user_id=LOCAL_USER_ID,
                profile=active_profile,
                profile_is_saved=has_saved_profile,
            )

        with readiness_area:
            render_readiness_section(
                user_id=LOCAL_USER_ID,
                profile_is_saved=has_saved_profile,
                planned_session_minutes=active_profile["session_minutes"],
            )

        with insights_area:
            render_training_insights_section(
                user_id=LOCAL_USER_ID,
                profile_is_saved=has_saved_profile,
                target_workouts_per_week=active_profile["training_days_per_week"],
            )

        with tracker_area:
            render_workout_session_section(
                user_id=LOCAL_USER_ID,
                profile_is_saved=has_saved_profile,
                active_plan=section_active_plan,
            )

elif coach_tab.open:
    with coach_tab:
        render_ask_coach_intro()

        if active_plan_load_error:
            st.caption(
                "Active-plan context is temporarily unavailable; general "
                "coaching remains available."
            )

        with st.container(border=True):
            clear_col, context_col = st.columns([1, 2])

            if clear_col.button(
                "Clear conversation",
                use_container_width=True,
                key="clear_conversation_main",
            ):
                st.session_state.messages = [
                    {
                        "role": "assistant",
                        "content": WELCOME_MESSAGE,
                        "metadata": None,
                    }
                ]
                st.session_state.notice = "Conversation cleared."
                st.rerun()

            context_col.caption(
                "The coach receives only a compact active-plan summary, "
                "not plan IDs or raw JSON."
            )

            render_starter_questions(
                st.session_state.messages,
                profile_is_saved=has_saved_profile,
            )

            for stored_message in st.session_state.messages:
                render_chat_message(stored_message)

            pending_question = st.session_state.pop(
                "pending_question",
                None,
            )
            typed_question: str | None = st.chat_input(
                (
                    "Ask about your plan, technique, progression, "
                    "recovery, nutrition, or research..."
                ),
                key="coach_chat_input",
                disabled=not has_saved_profile,
                max_chars=MAX_QUESTION_CHARS,
                width="stretch",
            )

        question = typed_question or pending_question

        if not has_saved_profile:
            st.info(
                "Save a valid fitness profile before asking the coach."
            )

        if question and has_saved_profile:
            st.session_state.messages.append(
                {
                    "role": "user",
                    "content": question,
                    "metadata": None,
                }
            )

            with st.chat_message("user", avatar="🧑"):
                st.markdown(question)

            with st.chat_message("assistant", avatar="🏋️"):
                try:
                    with st.spinner(
                        "Analyzing your profile and gathering useful "
                        "evidence..."
                    ):
                        result = run_agent(
                            question=question,
                            profile=st.session_state.profile,
                            workout_plan_summary=(
                                active_workout_plan_summary
                            ),
                        )

                    answer = str(
                        result.get("answer")
                        or "The agent completed without producing an answer."
                    )
                    metadata = build_metadata(result)
                    st.markdown(answer)
                    render_metadata(metadata)

                except Exception:
                    answer = (
                        "GymCoachAI encountered an unexpected error while "
                        "processing your question."
                    )
                    metadata = {
                        "route": "error",
                        "rag_count": 0,
                        "web_count": 0,
                        "web_sources": [],
                        "profile_age": active_profile["age"],
                        "profile_goal": active_profile["goal"],
                        "profile_days": active_profile[
                            "training_days_per_week"
                        ],
                        "profile_session_minutes": active_profile[
                            "session_minutes"
                        ],
                        "error": "The coach request failed safely.",
                        "safety_level": "standard",
                        "safety_categories": [],
                    }
                    st.error(answer)
                    render_metadata(metadata)

            st.session_state.messages.append(
                {
                    "role": "assistant",
                    "content": answer,
                    "metadata": metadata,
                }
            )
            st.rerun()
