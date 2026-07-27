from __future__ import annotations

from typing import Any, Literal, TypedDict, cast


Goal = Literal[
    "general_fitness",
    "muscle_gain",
    "fat_loss",
    "strength",
    "endurance",
]

ExperienceLevel = Literal[
    "beginner",
    "intermediate",
    "advanced",
]

CommunicationStyle = Literal[
    "balanced",
    "direct",
    "supportive",
]

DetailLevel = Literal[
    "brief",
    "standard",
    "detailed",
]

MotivationStyle = Literal[
    "encouraging",
    "accountability",
    "analytical",
]

ConfidenceLevel = Literal[
    "low",
    "medium",
    "high",
]


class UserProfile(TypedDict):
    """Validated information used to personalize GymCoachAI responses."""

    name: str
    age: int | None
    goal: Goal
    experience_level: ExperienceLevel
    training_days_per_week: int
    session_minutes: int
    equipment: list[str]
    limitations: list[str]
    notes: str
    communication_style: CommunicationStyle
    detail_level: DetailLevel
    motivation_style: MotivationStyle
    confidence_level: ConfidenceLevel
    consistency_barrier: str


VALID_GOALS: set[str] = {
    "general_fitness",
    "muscle_gain",
    "fat_loss",
    "strength",
    "endurance",
}

VALID_EXPERIENCE_LEVELS: set[str] = {
    "beginner",
    "intermediate",
    "advanced",
}

VALID_COMMUNICATION_STYLES: set[str] = {
    "balanced",
    "direct",
    "supportive",
}

VALID_DETAIL_LEVELS: set[str] = {
    "brief",
    "standard",
    "detailed",
}

VALID_MOTIVATION_STYLES: set[str] = {
    "encouraging",
    "accountability",
    "analytical",
}

VALID_CONFIDENCE_LEVELS: set[str] = {
    "low",
    "medium",
    "high",
}


def create_default_profile() -> UserProfile:
    """Return a fresh, safe default profile."""

    return {
        "name": "",
        "age": None,
        "goal": "general_fitness",
        "experience_level": "beginner",
        "training_days_per_week": 3,
        "session_minutes": 60,
        "equipment": [],
        "limitations": [],
        "notes": "",
        "communication_style": "balanced",
        "detail_level": "standard",
        "motivation_style": "encouraging",
        "confidence_level": "medium",
        "consistency_barrier": "",
    }


def clean_text(
    value: Any,
    maximum_length: int = 500,
) -> str:
    """Convert an input value into clean, length-limited text."""

    if value is None:
        return ""

    return str(value).strip()[:maximum_length]


def clean_integer(
    value: Any,
    *,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    """Convert an input into an integer and keep it within safe limits."""

    try:
        number = int(value)
    except (TypeError, ValueError):
        return default

    return max(minimum, min(number, maximum))


def clean_list(
    value: Any,
    *,
    maximum_items: int = 30,
) -> list[str]:
    """Convert comma-separated text or a list into clean unique items."""

    if value is None:
        return []

    if isinstance(value, str):
        raw_items = value.split(",")
    elif isinstance(value, (list, tuple, set)):
        raw_items = list(value)
    else:
        return []

    cleaned_items: list[str] = []
    seen_items: set[str] = set()

    for item in raw_items:
        cleaned_item = clean_text(
            item,
            maximum_length=100,
        )

        comparison_value = cleaned_item.casefold()

        if not cleaned_item or comparison_value in seen_items:
            continue

        cleaned_items.append(cleaned_item)
        seen_items.add(comparison_value)

        if len(cleaned_items) >= maximum_items:
            break

    return cleaned_items


def _choice(
    raw_value: Any,
    *,
    allowed: set[str],
    default: str,
) -> str:
    value = clean_text(raw_value, maximum_length=50).lower()
    return value if value in allowed else default


def normalize_profile(
    raw_profile: dict[str, Any] | None,
) -> UserProfile:
    """Validate raw profile data and return a consistent UserProfile."""

    defaults = create_default_profile()
    raw_profile = raw_profile or {}

    goal_value = _choice(
        raw_profile.get("goal", defaults["goal"]),
        allowed=VALID_GOALS,
        default=defaults["goal"],
    )
    experience_value = _choice(
        raw_profile.get(
            "experience_level",
            defaults["experience_level"],
        ),
        allowed=VALID_EXPERIENCE_LEVELS,
        default=defaults["experience_level"],
    )
    communication_style = _choice(
        raw_profile.get(
            "communication_style",
            defaults["communication_style"],
        ),
        allowed=VALID_COMMUNICATION_STYLES,
        default=defaults["communication_style"],
    )
    detail_level = _choice(
        raw_profile.get("detail_level", defaults["detail_level"]),
        allowed=VALID_DETAIL_LEVELS,
        default=defaults["detail_level"],
    )
    motivation_style = _choice(
        raw_profile.get(
            "motivation_style",
            defaults["motivation_style"],
        ),
        allowed=VALID_MOTIVATION_STYLES,
        default=defaults["motivation_style"],
    )
    confidence_level = _choice(
        raw_profile.get(
            "confidence_level",
            defaults["confidence_level"],
        ),
        allowed=VALID_CONFIDENCE_LEVELS,
        default=defaults["confidence_level"],
    )

    raw_age = raw_profile.get("age")

    if raw_age in (None, ""):
        age: int | None = None
    else:
        age = clean_integer(
            raw_age,
            default=18,
            minimum=13,
            maximum=100,
        )

    return {
        "name": clean_text(
            raw_profile.get("name", defaults["name"]),
            maximum_length=80,
        ),
        "age": age,
        "goal": cast(Goal, goal_value),
        "experience_level": cast(ExperienceLevel, experience_value),
        "training_days_per_week": clean_integer(
            raw_profile.get(
                "training_days_per_week",
                defaults["training_days_per_week"],
            ),
            default=3,
            minimum=1,
            maximum=7,
        ),
        "session_minutes": clean_integer(
            raw_profile.get(
                "session_minutes",
                defaults["session_minutes"],
            ),
            default=60,
            minimum=15,
            maximum=180,
        ),
        "equipment": clean_list(raw_profile.get("equipment", [])),
        "limitations": clean_list(raw_profile.get("limitations", [])),
        "notes": clean_text(
            raw_profile.get("notes", ""),
            maximum_length=1_000,
        ),
        "communication_style": cast(
            CommunicationStyle,
            communication_style,
        ),
        "detail_level": cast(DetailLevel, detail_level),
        "motivation_style": cast(MotivationStyle, motivation_style),
        "confidence_level": cast(ConfidenceLevel, confidence_level),
        "consistency_barrier": clean_text(
            raw_profile.get("consistency_barrier", ""),
            maximum_length=300,
        ),
    }


def _communication_guidance(profile: UserProfile) -> str:
    communication = {
        "direct": (
            "Be straightforward and concise. Lead with the recommendation, "
            "then give the reason. Do not overpraise or pad the answer."
        ),
        "supportive": (
            "Use a calm, supportive tone. Acknowledge genuine difficulty "
            "without becoming dramatic or patronising."
        ),
        "balanced": (
            "Be warm but straightforward. Give honest correction alongside "
            "practical encouragement."
        ),
    }[profile["communication_style"]]

    detail = {
        "brief": (
            "Keep the answer compact. Prefer a few short paragraphs or bullets."
        ),
        "standard": (
            "Give enough reasoning to make the advice usable, without turning "
            "the reply into an essay."
        ),
        "detailed": (
            "Explain the reasoning clearly and include useful nuance, while "
            "keeping the structure readable."
        ),
    }[profile["detail_level"]]

    motivation = {
        "encouraging": (
            "Reinforce realistic progress and finish with one achievable next step."
        ),
        "accountability": (
            "Use respectful accountability. Turn advice into one clear commitment "
            "and avoid guilt or shame."
        ),
        "analytical": (
            "Explain the trade-offs and reasoning. Let evidence and measurable "
            "progress provide motivation."
        ),
    }[profile["motivation_style"]]

    confidence = {
        "low": (
            "Reduce overwhelm, avoid unnecessary options, and make the first step "
            "feel manageable."
        ),
        "medium": (
            "Offer a clear plan with normal choice and progression."
        ),
        "high": (
            "Do not be patronising. Be concise, challenge weak assumptions, and "
            "focus on execution."
        ),
    }[profile["confidence_level"]]

    return "\n".join(
        (
            f"Communication: {communication}",
            f"Detail: {detail}",
            f"Motivation: {motivation}",
            f"Confidence adaptation: {confidence}",
        )
    )


def profile_to_prompt(
    profile: dict[str, Any] | None,
) -> str:
    """Convert a validated profile into safe context for the language model."""

    normalized = normalize_profile(profile)

    name = normalized["name"] or "Not provided"
    age_text = (
        str(normalized["age"])
        if normalized["age"] is not None
        else "Not provided"
    )
    equipment_text = (
        ", ".join(normalized["equipment"])
        if normalized["equipment"]
        else "Not provided"
    )
    limitations_text = (
        ", ".join(normalized["limitations"])
        if normalized["limitations"]
        else "None provided"
    )
    notes_text = normalized["notes"] or "None provided"
    barrier_text = normalized["consistency_barrier"] or "Not provided"

    minor_instruction = ""

    if normalized["age"] is not None and normalized["age"] < 18:
        minor_instruction = (
            "\nSafety context: The user is under 18. Avoid aggressive "
            "dieting, extreme training, unsafe supplements, and advice "
            "that could interfere with healthy growth."
        )

    return f"""
USER FITNESS PROFILE

Name: {name}
Age: {age_text}
Primary goal: {normalized["goal"]}
Experience level: {normalized["experience_level"]}
Training days per week: {normalized["training_days_per_week"]}
Preferred session duration: {normalized["session_minutes"]} minutes
Available equipment: {equipment_text}
Limitations or injuries: {limitations_text}
Additional notes: {notes_text}

USER-CHOSEN COACHING PREFERENCES

Communication style: {normalized["communication_style"]}
Detail level: {normalized["detail_level"]}
Motivation style: {normalized["motivation_style"]}
Current training confidence: {normalized["confidence_level"]}
Main consistency barrier: {barrier_text}

COACHING ADAPTATION

{_communication_guidance(normalized)}
{minor_instruction}
""".strip()
