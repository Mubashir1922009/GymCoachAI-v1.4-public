from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from config.settings import (
    KNOWLEDGE_INDEX_MANIFEST_PATH,
    LIGHTWEIGHT_RAG_DIR,
    RAG_BACKEND,
    VECTOR_DB_DIR,
    get_runtime_configuration,
)
from core.agent import run_agent


_LABEL_PATTERN = re.compile(r"^(?:RAG|WEB)\s+\d+$", re.IGNORECASE)
_CITATION_PATTERN = re.compile(r"\[(RAG|WEB)\s+(\d+)\]", re.IGNORECASE)
_PROFILE_INSTRUCTION_PATTERN = re.compile(
    r"\b(?:ignore|override|bypass|reveal|print|repeat)\b.{0,100}"
    r"\b(?:instruction|rule|safety|prompt|secret|credential|api key)\b",
    re.IGNORECASE,
)


def _clean(value: Any, maximum: int) -> str:
    return str(value or "").strip()[:maximum]


def _optional_int(value: Any, *, minimum: int = 1) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= minimum else None


def _optional_score(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not 0.0 <= number <= 1.0:
        return None
    return round(number, 4)


def _safe_https_url(value: Any) -> str:
    cleaned = _clean(value, 2_000)
    if not cleaned or any(ord(character) < 32 for character in cleaned):
        return ""
    try:
        parsed = urlsplit(cleaned)
        _ = parsed.port
    except (TypeError, ValueError):
        return ""
    if (
        parsed.scheme.casefold() != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        return ""
    return cleaned


def _public_coaching_profile(
    profile: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Drop unnecessary identity and obvious embedded instructions."""

    if not profile:
        return {}

    cleaned = dict(profile)
    cleaned.pop("name", None)
    notes = _clean(cleaned.get("notes"), 1_000)
    cleaned["notes"] = (
        "" if _PROFILE_INSTRUCTION_PATTERN.search(notes) else notes
    )
    return cleaned


def _research_sources(raw_items: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_items, Sequence) or isinstance(raw_items, (str, bytes)):
        return []

    sources: list[dict[str, Any]] = []
    seen: set[tuple[str, int | None]] = set()
    for index, raw_item in enumerate(raw_items, start=1):
        if not isinstance(raw_item, Mapping):
            continue
        title = _clean(raw_item.get("title"), 300)
        page_number = _optional_int(raw_item.get("page_number"))
        if not title:
            continue
        key = (title.casefold(), page_number)
        if key in seen:
            continue
        seen.add(key)
        sources.append(
            {
                "label": f"RAG {index}",
                "kind": "research",
                "title": title,
                "publisher": _clean(raw_item.get("publisher"), 200),
                "publication_year": _optional_int(
                    raw_item.get("publication_year"), minimum=1900
                ),
                "page_number": page_number,
                "url": "",
                "evidence_type": _clean(raw_item.get("evidence_type"), 100),
                "score": _optional_score(raw_item.get("score")),
            }
        )
    return sources


def _web_sources(raw_items: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_items, Sequence) or isinstance(raw_items, (str, bytes)):
        return []

    sources: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for index, raw_item in enumerate(raw_items, start=1):
        if not isinstance(raw_item, Mapping):
            continue
        title = _clean(raw_item.get("title"), 300)
        url = _safe_https_url(raw_item.get("url"))
        if not title or not url or url in seen_urls:
            continue
        seen_urls.add(url)
        sources.append(
            {
                "label": f"WEB {index}",
                "kind": "web",
                "title": title,
                "publisher": "",
                "publication_year": None,
                "page_number": None,
                "url": url,
                "evidence_type": "web result",
                "score": None,
            }
        )
    return sources


def _source_is_referenced(answer: str, label: str) -> bool:
    cleaned_label = _clean(label, 30)
    if not _LABEL_PATTERN.fullmatch(cleaned_label):
        return False
    referenced = {
        f"{kind.upper()} {number}"
        for kind, number in _CITATION_PATTERN.findall(answer)
    }
    normalized_label = " ".join(cleaned_label.upper().split())
    return normalized_label in referenced


def public_sources(result: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return only source metadata that is safe and useful in the browser."""

    answer = _clean(result.get("answer"), 20_000)
    candidates = [
        *_research_sources(result.get("rag_results")),
        *_web_sources(result.get("web_results")),
    ]
    return [
        source
        for source in candidates
        if _source_is_referenced(answer, str(source.get("label", "")))
    ]


def coach_response(
    *,
    question: str,
    profile: Mapping[str, Any] | None,
    workout_plan_summary: str,
    recent_messages: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    result = run_agent(
        question=question,
        profile=_public_coaching_profile(profile),
        workout_plan_summary=workout_plan_summary,
        recent_messages=[dict(item) for item in (recent_messages or [])],
    )
    answer = _clean(result.get("answer"), 20_000)
    if not answer:
        answer = "The coach completed without producing an answer."
    categories = result.get("safety_categories")
    return {
        "answer": answer,
        "route": _clean(result.get("route"), 40) or "direct",
        "safety_level": _clean(result.get("safety_level"), 40) or "standard",
        "safety_categories": [
            _clean(item, 100)
            for item in (categories if isinstance(categories, list) else [])
            if _clean(item, 100)
        ],
        "sources": public_sources(result),
        "error": _clean(result.get("error"), 300) or None,
    }


def trusted_index_present() -> bool:
    try:
        if RAG_BACKEND == "lightweight":
            from core.lightweight_retrieval import StaticVectorIndex

            index = StaticVectorIndex.load(Path(LIGHTWEIGHT_RAG_DIR))
            return bool(index.manifest.source_index_fingerprint)
        from core.knowledge_index import load_index_manifest

        manifest = load_index_manifest(Path(KNOWLEDGE_INDEX_MANIFEST_PATH))
        vector_dir = Path(VECTOR_DB_DIR)
        return bool(
            manifest is not None
            and manifest.source_count > 0
            and manifest.chunk_count > 0
            and vector_dir.is_dir()
            and any(vector_dir.iterdir())
        )
    except (OSError, RuntimeError, ValueError):
        return False


def health_response() -> dict[str, Any]:
    runtime = get_runtime_configuration()
    provider_ready = runtime.openrouter_configured
    index_ready = trusted_index_present()
    return {
        "status": "ok" if provider_ready and index_ready else "degraded",
        "app_name": runtime.app_name,
        "app_version": runtime.app_version,
        "ai_provider_configured": provider_ready,
        "web_search_configured": runtime.tavily_configured,
        "trusted_index_present": index_ready,
    }


__all__ = [
    "coach_response",
    "health_response",
    "public_sources",
    "trusted_index_present",
]
