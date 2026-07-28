from __future__ import annotations

import logging

from config.settings import OPENROUTER_ROUTER_TIMEOUT_SECONDS
from core.state import RouteName


_logger = logging.getLogger(__name__)

VALID_ROUTES: set[str] = {
    "direct",
    "rag",
    "web",
    "both",
}

_CURRENT_MARKERS = (
    "latest",
    "current",
    "recent",
    "new study",
    "new research",
    "today",
    "this week",
    "updated",
)
_DOCUMENT_MARKERS = (
    "uploaded",
    "my document",
    "my documents",
    "my research",
    "trusted research",
    "trusted evidence",
    "trusted sources",
    "research paper",
    "knowledge base",
    "local evidence",
    "pdf",
    "notes",
)

# High-signal phrases express an explicit request for a particular evidence
# source. These should not be overridden by a probabilistic router response.
_EXPLICIT_DOCUMENT_MARKERS = (
    "uploaded",
    "my document",
    "my documents",
    "my research",
    "trusted research",
    "trusted evidence",
    "trusted sources",
    "trusted knowledge base",
    "knowledge base",
    "local evidence",
    "approved pdf",
    "approved pdfs",
    "uploaded pdf",
    "uploaded research",
)
_STABLE_RESEARCH_MARKERS = (
    "what does research say",
    "what does the research say",
    "what does evidence say",
    "what does the evidence say",
    "according to research",
    "according to the evidence",
    "scientific evidence",
    "systematic review",
    "meta-analysis",
    "position stand",
    "official guideline",
)
_STRENGTH_EVIDENCE_MARKERS = (
    "get stronger",
    "build strength",
    "increase strength",
    "improve strength",
)


ROUTER_PROMPT = """
You are the routing system for an evidence-based personal Gym Coach AI.

Select exactly one route:

direct:
Use for greetings, casual conversation, basic calculations, or simple
fitness questions that do not require supplied documents or fresh data.

rag:
Use when the user asks specifically about their uploaded documents,
research papers, notes, books, or private knowledge base.

web:
Use when the question asks for latest, current, recent, newly published,
updated, today's, or time-sensitive information.

both:
Use when the best answer should combine uploaded research with current
internet information.

Return only a JSON object in this format:

{
  "route": "direct"
}
"""


def fallback_route(question: str) -> RouteName:
    """Choose a conservative offline route when the AI router is unavailable."""

    normalized = str(question or "").strip().casefold()
    needs_web = any(marker in normalized for marker in _CURRENT_MARKERS)
    needs_documents = any(
        marker in normalized for marker in _DOCUMENT_MARKERS
    ) or any(
        marker in normalized for marker in _STABLE_RESEARCH_MARKERS
    ) or (
        "local" in normalized
        and any(
            marker in normalized
            for marker in ("evidence", "research", "document", "knowledge")
        )
    )

    if needs_web and needs_documents:
        return "both"
    if needs_web:
        return "web"
    if needs_documents:
        return "rag"
    return "direct"


def explicit_evidence_route(question: str) -> RouteName | None:
    """Honor explicit local/current evidence requests before AI routing.

    The language-model router is useful for ambiguous questions, but it must
    not silently ignore a clear request for the trusted knowledge base or for
    current information.
    """

    normalized = str(question or "").strip().casefold()
    needs_web = any(marker in normalized for marker in _CURRENT_MARKERS)
    needs_documents = any(
        marker in normalized for marker in _EXPLICIT_DOCUMENT_MARKERS
    ) or any(
        marker in normalized for marker in _STABLE_RESEARCH_MARKERS
    ) or any(
        marker in normalized for marker in _STRENGTH_EVIDENCE_MARKERS
    ) or (
        "approved" in normalized
        and any(marker in normalized for marker in ("research", "source", "document"))
    ) or (
        "local" in normalized
        and any(marker in normalized for marker in ("evidence", "research", "document", "knowledge"))
    )

    if needs_web and needs_documents:
        return "both"
    if needs_documents:
        return "rag"
    if needs_web:
        return "web"
    return None


def _ask_llm_json(
    *,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int | None = None,
    timeout_seconds: float | None = None,
    max_retries: int | None = None,
):
    """Import the provider adapter only when AI routing is requested."""

    from tools.llm import ask_llm_json as provider_ask_llm_json

    return provider_ask_llm_json(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        max_tokens=max_tokens,
        timeout_seconds=timeout_seconds,
        max_retries=max_retries,
    )


def ask_llm_json(
    *,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int | None = None,
    timeout_seconds: float | None = None,
    max_retries: int | None = None,
):
    """Backward-compatible, lazily loaded router provider boundary.

    Older integrations patch ``core.router.ask_llm_json`` directly. Keeping
    this public wrapper preserves that boundary while the private helper still
    delays importing the provider adapter until routing is requested.
    """

    return _ask_llm_json(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        max_tokens=max_tokens,
        timeout_seconds=timeout_seconds,
        max_retries=max_retries,
    )


def decide_route(question: str) -> RouteName:
    """Choose which information sources should handle the question."""

    explicit_route = explicit_evidence_route(question)
    if explicit_route is not None:
        return explicit_route

    try:
        decision = ask_llm_json(
            system_prompt=ROUTER_PROMPT,
            user_prompt=question,
            max_tokens=40,
            timeout_seconds=OPENROUTER_ROUTER_TIMEOUT_SECONDS,
            max_retries=0,
        )

        route = str(decision.get("route", "")).lower().strip()

        if route in VALID_ROUTES:
            return route  # type: ignore[return-value]

    except Exception as error:
        _logger.warning(
            "AI routing failed safely (category=%s).",
            type(error).__name__,
        )

    # This fallback avoids unnecessary network requests and avoids loading the
    # local embedding model for ordinary questions.
    return fallback_route(question)
