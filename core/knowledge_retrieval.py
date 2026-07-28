from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace
from typing import Any, Iterable, Mapping, Sequence

from config.settings import (
    RAG_DUPLICATE_SIMILARITY,
    RAG_MAX_RESULTS_PER_SOURCE,
    RAG_MIN_RELEVANCE_SCORE,
)


_WORD_PATTERN = re.compile(r"[a-z0-9]+(?:'[a-z0-9]+)?")
_SPACE_PATTERN = re.compile(r"\s+")
_MIN_UNCATEGORIZED_LEXICAL_SUPPORT = 0.25

_STOP_WORDS = frozenset(
    {
        "a",
        "about",
        "and",
        "are",
        "as",
        "at",
        "be",
        "best",
        "can",
        "do",
        "for",
        "from",
        "how",
        "i",
        "in",
        "is",
        "it",
        "me",
        "my",
        "of",
        "on",
        "or",
        "should",
        "that",
        "the",
        "this",
        "to",
        "what",
        "when",
        "which",
        "with",
        "you",
    }
)

_CATEGORY_TERMS: dict[str, frozenset[str]] = {
    "strength": frozenset(
        {
            "strength",
            "strong",
            "stronger",
            "strengthen",
            "powerlifting",
            "one rep max",
            "1rm",
            "heavy",
            "maximal force",
        }
    ),
    "hypertrophy": frozenset(
        {
            "hypertrophy",
            "muscle gain",
            "build muscle",
            "muscle growth",
            "mass",
            "bodybuilding",
        }
    ),
    "cardio": frozenset(
        {
            "cardio",
            "aerobic",
            "running",
            "cycling",
            "endurance",
            "vo2",
            "heart health",
        }
    ),
    "recovery_sleep": frozenset(
        {
            "recovery",
            "sleep",
            "fatigue",
            "soreness",
            "rest day",
            "stress",
            "deload",
        }
    ),
    "nutrition_general": frozenset(
        {
            "nutrition",
            "protein",
            "calorie",
            "carbohydrate",
            "fat loss",
            "diet",
            "meal",
            "hydration",
        }
    ),
    "beginner_safety": frozenset(
        {
            "beginner",
            "new to gym",
            "first workout",
            "starting gym",
            "safe training",
        }
    ),
    "teen_training": frozenset(
        {
            "teen",
            "teenager",
            "adolescent",
            "under 18",
            "youth",
            "school athlete",
        }
    ),
    "exercise_substitutions": frozenset(
        {
            "substitute",
            "alternative exercise",
            "replace exercise",
            "no machine",
            "equipment unavailable",
        }
    ),
    "injuries_limitations": frozenset(
        {
            "injury",
            "injured",
            "pain",
            "limitation",
            "rehab",
            "medical condition",
        }
    ),
    "general_fitness": frozenset(
        {
            "fitness",
            "exercise",
            "exercises",
            "health",
            "workout",
            "physical activity",
        }
    ),
}

_POPULATION_TERMS: dict[str, frozenset[str]] = {
    "teen_athletes": frozenset({"teen athlete", "school athlete", "youth athlete"}),
    "adolescents": frozenset({"teen", "teenager", "adolescent", "under 18", "youth"}),
    "beginners": frozenset({"beginner", "new to gym", "starting gym", "novice"}),
    "older_adults": frozenset({"older adult", "senior", "elderly"}),
    "women": frozenset({"woman", "women", "female"}),
    "men": frozenset({"man", "men", "male"}),
}

_EVIDENCE_PRIORITY: dict[str, float] = {
    "clinical_guideline": 1.0,
    "systematic_review": 0.98,
    "meta_analysis": 0.98,
    "position_stand": 0.93,
    "government_guidance": 0.92,
    "randomized_trial": 0.85,
    "observational_study": 0.70,
    "textbook_reference": 0.68,
    "unreviewed": 0.0,
}


@dataclass(frozen=True, slots=True)
class RetrievalCandidate:
    document_id: str
    text: str
    metadata: dict[str, str | int | float | bool]
    distance: float | None
    semantic_score: float = 0.0
    lexical_score: float = 0.0
    metadata_score: float = 0.0
    final_score: float = 0.0


class KnowledgeRetrievalError(RuntimeError):
    """Raised when local retrieval output cannot be interpreted safely."""


def _clean_text(value: Any) -> str:
    return _SPACE_PATTERN.sub(" ", str(value or "").strip())


def _tokens(value: Any) -> frozenset[str]:
    return frozenset(
        token
        for token in _WORD_PATTERN.findall(str(value or "").casefold())
        if len(token) > 1 and token not in _STOP_WORDS
    )


def _normalized_text(value: Any) -> str:
    return " ".join(_WORD_PATTERN.findall(str(value or "").casefold()))


def _boolish(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().casefold() in {"1", "true", "yes", "on"}


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return parsed


def _safe_distance(value: Any) -> float | None:
    if value is None:
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(parsed):
        return None
    return max(0.0, parsed)


def _scalar_metadata(raw: Any) -> dict[str, str | int | float | bool]:
    if not isinstance(raw, Mapping):
        return {}
    allowed = (str, int, float, bool)
    return {
        str(key): value
        for key, value in raw.items()
        if isinstance(value, allowed)
    }


def infer_query_categories(query: str) -> tuple[str, ...]:
    cleaned = f" {_normalized_text(query)} "
    matches: list[tuple[int, str]] = []
    for category, phrases in _CATEGORY_TERMS.items():
        hits = sum(
            1
            for phrase in phrases
            if f" {_normalized_text(phrase)} " in cleaned
        )
        if hits:
            matches.append((hits, category))
    matches.sort(key=lambda item: (-item[0], item[1]))
    return tuple(category for _hits, category in matches)


def infer_query_populations(query: str) -> tuple[str, ...]:
    cleaned = f" {_normalized_text(query)} "
    matches: list[str] = []
    for population, phrases in _POPULATION_TERMS.items():
        if any(
            f" {_normalized_text(phrase)} " in cleaned
            for phrase in phrases
        ):
            matches.append(population)
    return tuple(matches)


def _first_group(payload: Mapping[str, Any], key: str) -> Sequence[Any]:
    groups = payload.get(key) or []
    if not isinstance(groups, Sequence) or isinstance(groups, (str, bytes)):
        return ()
    if not groups:
        return ()
    first = groups[0]
    if not isinstance(first, Sequence) or isinstance(first, (str, bytes)):
        return ()
    return first


def parse_chroma_results(payload: Any) -> tuple[RetrievalCandidate, ...]:
    """Normalize one-query Chroma output and reject untrusted source rows."""

    if not isinstance(payload, Mapping):
        raise KnowledgeRetrievalError("Knowledge search returned an invalid result object.")

    documents = _first_group(payload, "documents")
    ids = _first_group(payload, "ids")
    metadatas = _first_group(payload, "metadatas")
    distances = _first_group(payload, "distances")

    candidates: list[RetrievalCandidate] = []
    for index, raw_text in enumerate(documents):
        text = _clean_text(raw_text)
        if not text:
            continue

        metadata = _scalar_metadata(
            metadatas[index] if index < len(metadatas) else None
        )
        if not _boolish(metadata.get("trusted_source")):
            continue

        source_id = _clean_text(metadata.get("source_id"))
        title = _clean_text(metadata.get("title"))
        page_number = _safe_int(metadata.get("page_number"), 0)
        if not source_id or not title or page_number < 1:
            continue

        document_id = _clean_text(ids[index] if index < len(ids) else "")
        if not document_id:
            document_id = f"{source_id}:result-{index + 1}"

        candidates.append(
            RetrievalCandidate(
                document_id=document_id,
                text=text,
                metadata=metadata,
                distance=_safe_distance(
                    distances[index] if index < len(distances) else None
                ),
            )
        )

    return tuple(candidates)


def _semantic_score(distance: float | None) -> float:
    if distance is None:
        return 0.50
    return 1.0 / (1.0 + distance)


def _lexical_score(query_tokens: frozenset[str], candidate: RetrievalCandidate) -> float:
    if not query_tokens:
        return 0.0
    metadata = candidate.metadata
    searchable = " ".join(
        (
            candidate.text,
            str(metadata.get("title", "")),
            str(metadata.get("category", "")),
            str(metadata.get("populations", "")),
        )
    )
    candidate_tokens = _tokens(searchable)
    if not candidate_tokens:
        return 0.0
    overlap = len(query_tokens & candidate_tokens)
    return min(1.0, overlap / max(1, len(query_tokens)))


def _metadata_score(
    candidate: RetrievalCandidate,
    query_categories: tuple[str, ...],
    query_populations: tuple[str, ...],
) -> float:
    metadata = candidate.metadata
    category = _clean_text(metadata.get("category")).casefold()
    populations = {
        item.strip().casefold()
        for item in str(metadata.get("populations", "")).split("|")
        if item.strip()
    }
    evidence_type = _clean_text(metadata.get("evidence_type")).casefold()

    category_score = 0.0
    if query_categories:
        category_score = 1.0 if category in query_categories else 0.0
    elif category:
        category_score = 0.45

    population_score = 0.0
    if query_populations:
        population_score = 1.0 if populations.intersection(query_populations) else 0.0
    elif populations:
        population_score = 0.45

    evidence_score = _EVIDENCE_PRIORITY.get(evidence_type, 0.40)
    return min(1.0, 0.45 * category_score + 0.20 * population_score + 0.35 * evidence_score)


def _token_jaccard(first: str, second: str) -> float:
    first_tokens = _tokens(first)
    second_tokens = _tokens(second)
    if not first_tokens or not second_tokens:
        return 0.0
    union = first_tokens | second_tokens
    return len(first_tokens & second_tokens) / len(union)


def _is_duplicate(
    candidate: RetrievalCandidate,
    selected: Sequence[RetrievalCandidate],
    *,
    similarity_threshold: float,
) -> bool:
    content_hash = _clean_text(candidate.metadata.get("content_sha256"))
    normalized = _normalized_text(candidate.text)

    for existing in selected:
        existing_hash = _clean_text(existing.metadata.get("content_sha256"))
        if content_hash and existing_hash and content_hash == existing_hash:
            return True
        if normalized and normalized == _normalized_text(existing.text):
            return True
        if _token_jaccard(candidate.text, existing.text) >= similarity_threshold:
            return True
    return False


def rerank_candidates(
    query: str,
    candidates: Iterable[RetrievalCandidate],
    *,
    k: int,
    min_relevance_score: float = RAG_MIN_RELEVANCE_SCORE,
    max_results_per_source: int = RAG_MAX_RESULTS_PER_SOURCE,
    duplicate_similarity: float = RAG_DUPLICATE_SIMILARITY,
) -> tuple[RetrievalCandidate, ...]:
    """Combine semantic, lexical, source, population, and evidence signals."""

    if k < 1:
        return ()
    if not 0.0 <= min_relevance_score <= 1.0:
        raise ValueError("min_relevance_score must be between 0 and 1.")
    if max_results_per_source < 1:
        raise ValueError("max_results_per_source must be at least 1.")
    if not 0.0 <= duplicate_similarity <= 1.0:
        raise ValueError("duplicate_similarity must be between 0 and 1.")

    query_tokens = _tokens(query)
    query_categories = infer_query_categories(query)
    query_populations = infer_query_populations(query)
    scored: list[RetrievalCandidate] = []

    for candidate in candidates:
        semantic = _semantic_score(candidate.distance)
        lexical = _lexical_score(query_tokens, candidate)
        metadata = _metadata_score(candidate, query_categories, query_populations)
        final = 0.55 * semantic + 0.30 * lexical + 0.15 * metadata

        candidate_category = _clean_text(candidate.metadata.get("category")).casefold()
        if query_categories and candidate_category not in query_categories:
            final *= 0.82

        scored.append(
            replace(
                candidate,
                semantic_score=semantic,
                lexical_score=lexical,
                metadata_score=metadata,
                final_score=final,
            )
        )

    if (
        scored
        and not query_categories
        and not query_populations
        and max(candidate.lexical_score for candidate in scored)
        < _MIN_UNCATEGORIZED_LEXICAL_SUPPORT
    ):
        return ()

    scored.sort(key=lambda item: (-item.final_score, item.document_id))

    selected: list[RetrievalCandidate] = []
    source_counts: dict[str, int] = {}
    for candidate in scored:
        if candidate.final_score < min_relevance_score:
            continue
        source_id = _clean_text(candidate.metadata.get("source_id"))
        if source_counts.get(source_id, 0) >= max_results_per_source:
            continue
        if _is_duplicate(
            candidate,
            selected,
            similarity_threshold=duplicate_similarity,
        ):
            continue
        selected.append(candidate)
        source_counts[source_id] = source_counts.get(source_id, 0) + 1
        if len(selected) >= k:
            break

    return tuple(selected)


def citation_label(metadata: Mapping[str, Any]) -> str:
    title = _clean_text(metadata.get("title")) or "Untitled source"
    year = _safe_int(metadata.get("publication_year"), 0)
    page = _safe_int(metadata.get("page_number"), 0)
    parts = [title]
    if year:
        parts.append(str(year))
    if page:
        parts.append(f"p. {page}")
    return " · ".join(parts)


def public_result(candidate: RetrievalCandidate) -> dict[str, Any]:
    metadata = candidate.metadata
    return {
        "id": candidate.document_id,
        "text": candidate.text,
        "score": round(candidate.final_score, 4),
        "source_id": _clean_text(metadata.get("source_id")),
        "title": _clean_text(metadata.get("title")),
        "publisher": _clean_text(metadata.get("publisher")),
        "publication_year": _safe_int(metadata.get("publication_year"), 0) or None,
        "category": _clean_text(metadata.get("category")),
        "populations": _clean_text(metadata.get("populations")),
        "evidence_type": _clean_text(metadata.get("evidence_type")),
        "relative_path": _clean_text(metadata.get("relative_path")),
        "page_number": _safe_int(metadata.get("page_number"), 0),
        "citation_label": citation_label(metadata),
    }


def format_rag_evidence_item(index: int, item: Mapping[str, Any]) -> str:
    """Create prompt context whose citation label is tied to retrieved metadata."""

    text = _clean_text(item.get("text"))
    title = _clean_text(item.get("title"))
    source_id = _clean_text(item.get("source_id"))
    page = _safe_int(item.get("page_number"), 0)
    if index < 1 or not text or not title or not source_id or page < 1:
        return ""

    publisher = _clean_text(item.get("publisher")) or "Not recorded"
    year = _safe_int(item.get("publication_year"), 0)
    evidence_type = _clean_text(item.get("evidence_type")) or "Not recorded"
    category = _clean_text(item.get("category")) or "Not recorded"

    return (
        f"[RAG {index}]\n"
        f"Source: {title}\n"
        f"Publisher: {publisher}\n"
        f"Year: {year if year else 'Not recorded'}\n"
        f"Page: {page}\n"
        f"Evidence type: {evidence_type}\n"
        f"Topic: {category}\n"
        f"Excerpt: {text}"
    )


def unique_research_sources(items: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Build a stable, deduplicated source list for the chat transparency panel."""

    sources: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()
    for index, item in enumerate(items, start=1):
        source_id = _clean_text(item.get("source_id"))
        title = _clean_text(item.get("title"))
        page = _safe_int(item.get("page_number"), 0)
        if not source_id or not title or page < 1:
            continue
        key = (source_id, page)
        if key in seen:
            continue
        seen.add(key)
        sources.append(
            {
                "rag_label": f"RAG {index}",
                "source_id": source_id,
                "title": title,
                "publisher": _clean_text(item.get("publisher")),
                "publication_year": _safe_int(item.get("publication_year"), 0) or None,
                "page_number": page,
                "evidence_type": _clean_text(item.get("evidence_type")),
                "citation_label": _clean_text(item.get("citation_label"))
                or citation_label(item),
            }
        )
    return sources


__all__ = [
    "KnowledgeRetrievalError",
    "RetrievalCandidate",
    "citation_label",
    "format_rag_evidence_item",
    "infer_query_categories",
    "infer_query_populations",
    "parse_chroma_results",
    "public_result",
    "rerank_candidates",
    "unique_research_sources",
]
