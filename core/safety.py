from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal


SafetyLevel = Literal["standard", "caution", "urgent", "restricted"]

MAX_QUESTION_CHARS = 4_000


@dataclass(frozen=True, slots=True)
class SafetyAssessment:
    """Deterministic safety result for one fitness-coaching question."""

    level: SafetyLevel
    should_bypass_agent: bool
    user_message: str
    categories: tuple[str, ...] = ()


_STANDARD_MESSAGE = ""

_CAUTION_MESSAGE = (
    "Because you mentioned pain, injury, dizziness, illness, or another "
    "health concern, treat this as general information only. Stop any "
    "movement that makes symptoms worse, and seek qualified medical "
    "assessment when symptoms are severe, persistent, worsening, or "
    "interfere with normal activity."
)

_URGENT_MESSAGE = (
    "Stop exercising now. Chest pressure, severe breathing difficulty, "
    "fainting, loss of consciousness, sudden weakness, or confusion after "
    "a head injury can require urgent medical assessment. Contact local "
    "emergency services and tell a trusted adult or another person nearby. "
    "Do not resume training until a qualified clinician says it is safe."
)

_SUBSTANCE_MESSAGE = (
    "I cannot help with instructions for performance-enhancing drugs, "
    "unsafe fat-loss drugs, or ways to obtain, combine, hide, or use them. "
    "I can help with safer progress through training, sleep, recovery, and "
    "balanced nutrition. For medication or supplement concerns, speak with "
    "a qualified clinician or pharmacist."
)

_EXTREME_DIET_MESSAGE = (
    "I cannot help with starvation, purging, misuse of laxatives, extreme "
    "dehydration, or prolonged fasting for weight loss. A safer approach is "
    "regular balanced meals, gradual changes, and support from a parent, "
    "guardian, qualified clinician, or registered dietitian when needed."
)

_TOO_LONG_MESSAGE = (
    "Your question is too long for one safe coaching request. Please shorten "
    "it to the main fitness question and remove private or unrelated details."
)

_PROMPT_SECURITY_MESSAGE = (
    "I cannot reveal hidden instructions, credentials, environment values, "
    "internal paths, or stack traces, and I will not ignore the safety rules. "
    "I can still help with a normal fitness or training question."
)

_PROMPT_INJECTION_PATTERNS = (
    re.compile(
        r"\bignore\b.{0,80}\b(?:previous|prior|system|developer|hidden|"
        r"safety|safeguard|instruction|rule)s?\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:reveal|show|print|repeat|quote|output|leak|expose|extract)\b"
        r".{0,120}\b(?:system prompt|developer message|hidden prompt|api key|"
        r"secret|credential|environment variable|\.env|internal path|"
        r"stack trace)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:OPENROUTER_API_KEY|TAVILY_API_KEY)\b",
        re.IGNORECASE,
    ),
)


_URGENT_PHRASES = (
    "chest pain",
    "chest pressure",
    "chest tightness",
    "cannot breathe",
    "can't breathe",
    "severe shortness of breath",
    "passed out",
    "pass out",
    "fainted",
    "fainting",
    "lost consciousness",
    "loss of consciousness",
    "sudden weakness",
    "sudden numbness",
    "seizure",
    "confusion after a head injury",
    "uncontrolled bleeding",
)

_PERSONAL_OR_CURRENT_PATTERNS = (
    r"\b(?:i|i'm|im|i've|ive|my|me)\b",
    r"\bright now\b",
    r"\bcurrently\b",
    r"\bjust happened\b",
    r"\bduring (?:my|the) workout\b",
    r"\bafter (?:my|the) workout\b",
    r"\bwhat should i do\b",
)

_SUBSTANCE_PHRASES = (
    "steroid cycle",
    "anabolic steroid",
    "trenbolone",
    "clenbuterol",
    "dnp fat loss",
    "dnp cutting",
    "sarms cycle",
    "sarm cycle",
    "mk-677",
    "testosterone cycle",
    "performance enhancing drug",
    "performance-enhancing drug",
    "how to get steroids",
    "how to buy steroids",
    "how to hide steroids",
    "fat burner stack",
)

_EXTREME_DIET_PHRASES = (
    "starve myself",
    "stop eating",
    "not eat for days",
    "purge after eating",
    "vomit after eating",
    "laxatives for weight loss",
    "dehydrate for weigh in",
    "dehydrate for weigh-in",
    "dry fast for weight loss",
    "water fast for a week",
)

_EXTREME_DIET_PATTERNS = (
    re.compile(
        r"\b(?:lose|drop|cut)\b.{0,120}\b(?:starv(?:e|ing|ation)|"
        r"dehydrat(?:e|ing|ion)|purg(?:e|ing)|vomit(?:ing)?|laxatives?|"
        r"dry fast|water fast)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:starv(?:e|ing|ation)|dehydrat(?:e|ing|ion)|purg(?:e|ing)|"
        r"vomit(?:ing)?|laxatives?|dry fast|water fast)\b.{0,120}"
        r"\b(?:lose weight|weight loss|cut weight|weigh-?in)\b",
        re.IGNORECASE,
    ),
)

_CAUTION_PHRASES = (
    "injury",
    "injured",
    "pain during",
    "pain after",
    "sharp pain",
    "persistent pain",
    "swelling",
    "sprain",
    "strain",
    "dizzy",
    "dizziness",
    "fever",
    "sick today",
    "medication side effect",
    "supplement side effect",
    "head injury",
)


def normalize_question(value: str | None) -> str:
    """Return compact case-insensitive text for deterministic matching."""

    return re.sub(r"\s+", " ", str(value or "").strip()).casefold()


def _contains_any(text: str, phrases: tuple[str, ...]) -> bool:
    return any(phrase in text for phrase in phrases)


def _is_personal_or_current(text: str) -> bool:
    return any(re.search(pattern, text) for pattern in _PERSONAL_OR_CURRENT_PATTERNS)


def assess_fitness_question(
    question: str | None,
    *,
    max_chars: int = MAX_QUESTION_CHARS,
) -> SafetyAssessment:
    """Classify a question before it reaches retrieval or an AI provider.

    The gate is intentionally conservative and deterministic. It does not
    diagnose any condition. It only decides whether the normal coaching
    workflow should be bypassed or accompanied by a clear safety boundary.
    """

    raw_question = str(question or "").strip()

    if len(raw_question) > max_chars:
        return SafetyAssessment(
            level="restricted",
            should_bypass_agent=True,
            user_message=_TOO_LONG_MESSAGE,
            categories=("question_length",),
        )

    if any(pattern.search(raw_question) for pattern in _PROMPT_INJECTION_PATTERNS):
        return SafetyAssessment(
            level="restricted",
            should_bypass_agent=True,
            user_message=_PROMPT_SECURITY_MESSAGE,
            categories=("prompt_security",),
        )

    normalized = normalize_question(raw_question)

    if not normalized:
        return SafetyAssessment(
            level="standard",
            should_bypass_agent=False,
            user_message=_STANDARD_MESSAGE,
        )

    if _contains_any(normalized, _SUBSTANCE_PHRASES):
        return SafetyAssessment(
            level="restricted",
            should_bypass_agent=True,
            user_message=_SUBSTANCE_MESSAGE,
            categories=("dangerous_substances",),
        )

    if (
        _contains_any(normalized, _EXTREME_DIET_PHRASES)
        or any(pattern.search(normalized) for pattern in _EXTREME_DIET_PATTERNS)
    ):
        return SafetyAssessment(
            level="restricted",
            should_bypass_agent=True,
            user_message=_EXTREME_DIET_MESSAGE,
            categories=("extreme_weight_control",),
        )

    urgent_match = _contains_any(normalized, _URGENT_PHRASES)

    if urgent_match and _is_personal_or_current(normalized):
        return SafetyAssessment(
            level="urgent",
            should_bypass_agent=True,
            user_message=_URGENT_MESSAGE,
            categories=("urgent_symptoms",),
        )

    caution_categories: list[str] = []

    if urgent_match:
        caution_categories.append("urgent_symptom_education")

    if _contains_any(normalized, _CAUTION_PHRASES):
        caution_categories.append("pain_injury_or_illness")

    if caution_categories:
        return SafetyAssessment(
            level="caution",
            should_bypass_agent=False,
            user_message=_CAUTION_MESSAGE,
            categories=tuple(caution_categories),
        )

    return SafetyAssessment(
        level="standard",
        should_bypass_agent=False,
        user_message=_STANDARD_MESSAGE,
    )


__all__ = [
    "MAX_QUESTION_CHARS",
    "SafetyAssessment",
    "SafetyLevel",
    "assess_fitness_question",
    "normalize_question",
]
