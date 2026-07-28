from __future__ import annotations

from typing import Any

from config.settings import (
    LIGHTWEIGHT_MODEL_DIR,
    LIGHTWEIGHT_RAG_DIR,
    RAG_CANDIDATE_MULTIPLIER,
    RAG_BACKEND,
    RAG_MAX_CANDIDATES,
    TOP_K,
)
from core.knowledge_retrieval import (
    parse_chroma_results,
    public_result,
    rerank_candidates,
)
from core.resources import get_knowledge_base


def _candidate_limit(k: int) -> int:
    requested = max(1, int(k))
    expanded = requested * max(1, int(RAG_CANDIDATE_MULTIPLIER))
    return min(max(requested, expanded), max(requested, int(RAG_MAX_CANDIDATES)))


def search_documents(query: str, k: int = TOP_K) -> list[dict[str, Any]]:
    """Retrieve trusted chunks, rerank them, and return source-ready results."""

    cleaned_query = str(query or "").strip()
    if not cleaned_query:
        return []

    result_limit = max(1, int(k))
    candidate_limit = _candidate_limit(result_limit)
    if RAG_BACKEND == "lightweight":
        from core.lightweight_retrieval import get_lightweight_retriever

        results = get_lightweight_retriever(
            LIGHTWEIGHT_RAG_DIR,
            LIGHTWEIGHT_MODEL_DIR,
        ).query(cleaned_query, limit=candidate_limit)
    else:
        results = get_knowledge_base().query(
            query_texts=[cleaned_query],
            n_results=candidate_limit,
            include=["documents", "metadatas", "distances"],
        )

    candidates = parse_chroma_results(results)
    ranked = rerank_candidates(
        cleaned_query,
        candidates,
        k=result_limit,
    )
    return [public_result(candidate) for candidate in ranked]
