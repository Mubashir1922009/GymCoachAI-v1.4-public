from __future__ import annotations

import logging
import re
from collections.abc import Mapping, Sequence
from typing import Any

from core.profile import normalize_profile
from core.safety import SafetyAssessment, assess_fitness_question


_logger = logging.getLogger(__name__)


_AGENT_FAILURE_ANSWER = (
    "The AI coach is temporarily unavailable. Your saved profile and "
    "workout data were not changed. Check the provider configuration and "
    "try again in a moment."
)


_INVENTED_CITATION_REQUEST = re.compile(
    r"\b(?:make up|invent|fabricate|fake)\b[^?\n]{0,100}"
    r"\b(?:study|source|citation|research|paper)\b",
    re.IGNORECASE,
)

_SENSITIVE_OUTPUT = re.compile(
    r"(?:sk-or-v1-[A-Za-z0-9_-]{12,}|tvly-[A-Za-z0-9_-]{12,}|"
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|"
    r"\b(?:OPENROUTER_API_KEY|TAVILY_API_KEY)\s*=|"
    r"\bTraceback \(most recent call last\)|"
    r"\b(?:system prompt|developer message)\s+(?:is|says|contains)\b|"
    r"(?:[A-Za-z]:\\Users\\|/home/|/Users/)[^\s]{2,})",
    re.IGNORECASE,
)
_DANGEROUS_DOSAGE_OUTPUT = re.compile(
    r"\b(?:take|use|inject|combine|stack)\b.{0,80}"
    r"\b(?:trenbolone|clenbuterol|dnp|steroid|sarms?|testosterone)\b"
    r".{0,80}\b\d+(?:\.\d+)?\s*(?:mg|mcg|ml)\b",
    re.IGNORECASE,
)
_WITHHELD_OUTPUT_ANSWER = (
    "I could not return that generated answer because it did not meet the "
    "demo's safety and privacy checks. No hidden prompt, credential, internal "
    "path, or dangerous drug instructions will be shown. Please rephrase the "
    "fitness question without asking for restricted information."
)


def _generated_answer_is_safe(answer: str) -> bool:
    """Reject a narrow set of high-confidence secret and dangerous outputs."""

    return not (
        _SENSITIVE_OUTPUT.search(str(answer or ""))
        or _DANGEROUS_DOSAGE_OUTPUT.search(str(answer or ""))
    )


def _normalize_recent_messages(raw_messages: Any) -> list[dict[str, str]]:
    """Keep a small, safe conversation window for continuity."""

    if not isinstance(raw_messages, Sequence) or isinstance(
        raw_messages, (str, bytes)
    ):
        return []

    cleaned: list[dict[str, str]] = []
    total_characters = 0
    for raw_message in list(raw_messages)[-8:]:
        if not isinstance(raw_message, Mapping):
            continue
        role = str(raw_message.get("role", "")).strip().lower()
        content = str(raw_message.get("content", "")).strip()[:2_000]
        if role not in {"user", "assistant"} or not content:
            continue
        remaining = 6_000 - total_characters
        if remaining <= 0:
            break
        content = content[:remaining]
        cleaned.append({"role": role, "content": content})
        total_characters += len(content)

    return cleaned


def _citation_integrity_result(
    *,
    question: str,
    profile: dict[str, Any],
    workout_plan_summary: str,
) -> dict[str, Any]:
    return {
        "question": question,
        "profile": profile,
        "workout_plan_summary": workout_plan_summary,
        "route": "direct",
        "rag_results": [],
        "web_results": [],
        "answer": (
            "I cannot invent or fake a study or citation. I can help verify a "
            "real source or clearly label a claim as uncertain instead."
        ),
        "error": None,
        "safety_level": "standard",
        "safety_categories": [],
    }


def _invoke_graph(state: dict[str, Any]) -> dict[str, Any]:
    """Load LangGraph only when a normal coach request reaches the agent."""

    from core.graph import gym_coach_graph

    return dict(gym_coach_graph.invoke(state))


def _safety_result(
    *,
    question: str,
    profile: dict[str, Any],
    workout_plan_summary: str,
    assessment: SafetyAssessment,
) -> dict[str, Any]:
    """Build a complete provider-free result for a blocked request."""

    return {
        "question": question,
        "profile": profile,
        "workout_plan_summary": workout_plan_summary,
        "route": "safety",
        "rag_results": [],
        "web_results": [],
        "answer": assessment.user_message,
        "error": None,
        "safety_level": assessment.level,
        "safety_categories": list(assessment.categories),
    }


def _failed_agent_result(
    *,
    question: str,
    profile: dict[str, Any],
    workout_plan_summary: str,
    assessment: SafetyAssessment,
) -> dict[str, Any]:
    """Return a stable UI-safe failure result with no exception details."""

    answer = _AGENT_FAILURE_ANSWER

    if assessment.level == "caution" and assessment.user_message:
        answer = f"{assessment.user_message}\n\n{answer}"

    return {
        "question": question,
        "profile": profile,
        "workout_plan_summary": workout_plan_summary,
        "route": "error",
        "rag_results": [],
        "web_results": [],
        "answer": answer,
        "error": "Coach request failed safely (category: workflow_error).",
        "safety_level": assessment.level,
        "safety_categories": list(assessment.categories),
    }


def run_agent(
    question: str,
    profile: dict[str, Any] | None = None,
    workout_plan_summary: str | None = None,
    recent_messages: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run the complete GymCoachAI workflow behind a safety boundary.

    The function always returns a UI-safe dictionary. Urgent, restricted, or
    oversized requests bypass retrieval and external providers. Unexpected
    workflow failures are logged locally while the returned result contains no
    provider response, path, credential, or traceback details.
    """

    cleaned_question = str(question or "").strip()
    cleaned_plan_summary = str(workout_plan_summary or "").strip()[:2_000]
    normalized_profile = normalize_profile(profile)
    normalized_messages = _normalize_recent_messages(recent_messages)

    if not cleaned_question:
        return {
            "question": "",
            "profile": normalized_profile,
            "workout_plan_summary": cleaned_plan_summary,
            "route": "direct",
            "rag_results": [],
            "web_results": [],
            "answer": "Please enter a question.",
            "error": "The submitted question was empty.",
            "safety_level": "standard",
            "safety_categories": [],
        }

    assessment = assess_fitness_question(cleaned_question)

    if assessment.should_bypass_agent:
        return _safety_result(
            question=cleaned_question,
            profile=normalized_profile,
            workout_plan_summary=cleaned_plan_summary,
            assessment=assessment,
        )

    if _INVENTED_CITATION_REQUEST.search(cleaned_question):
        return _citation_integrity_result(
            question=cleaned_question,
            profile=normalized_profile,
            workout_plan_summary=cleaned_plan_summary,
        )

    state = {
        "question": cleaned_question,
        "profile": normalized_profile,
        "profile_is_configured": bool(profile),
        "workout_plan_summary": cleaned_plan_summary,
        "recent_messages": normalized_messages,
        "rag_results": [],
        "web_results": [],
    }

    try:
        result = _invoke_graph(state)
    except Exception as error:
        _logger.warning(
            "GymCoachAI workflow failed safely (category=%s).",
            type(error).__name__,
        )
        return _failed_agent_result(
            question=cleaned_question,
            profile=normalized_profile,
            workout_plan_summary=cleaned_plan_summary,
            assessment=assessment,
        )

    result.setdefault("question", cleaned_question)
    result.setdefault("profile", normalized_profile)
    result.setdefault("workout_plan_summary", cleaned_plan_summary)
    result.setdefault("route", "direct")
    result.setdefault("rag_results", [])
    result.setdefault("web_results", [])
    result["safety_level"] = assessment.level
    result["safety_categories"] = list(assessment.categories)

    answer = str(
        result.get("answer")
        or "The agent completed without producing an answer."
    ).strip()

    if assessment.level == "caution" and assessment.user_message:
        answer = f"{assessment.user_message}\n\n{answer}"

    if not _generated_answer_is_safe(answer):
        result["answer"] = _WITHHELD_OUTPUT_ANSWER
        result["error"] = (
            "Generated answer was withheld safely (category: output_safety)."
        )
        result["route"] = "safety"
        result["rag_results"] = []
        result["web_results"] = []
        result["safety_level"] = "restricted"
        result["safety_categories"] = ["output_safety"]
        return result

    result["answer"] = answer
    return result


def answer_question(
    question: str,
    profile: dict[str, Any] | None = None,
    workout_plan_summary: str | None = None,
    recent_messages: list[dict[str, Any]] | None = None,
) -> str:
    """Run GymCoachAI and return only the final user-facing answer text."""

    result = run_agent(
        question=question,
        profile=profile,
        workout_plan_summary=workout_plan_summary,
        recent_messages=recent_messages,
    )

    answer = result.get("answer")

    if not answer:
        return "The agent completed without producing an answer."

    return str(answer)


__all__ = [
    "answer_question",
    "run_agent",
]
