from __future__ import annotations

import logging
from threading import RLock
from typing import Any
from urllib.parse import urlsplit

from config.settings import (
    TAVILY_API_KEY,
    TAVILY_MAX_RESULTS,
    TAVILY_SEARCH_DEPTH,
    TAVILY_TIMEOUT_SECONDS,
    secret_is_configured,
)


_logger = logging.getLogger(__name__)
_client: Any | None = None
_client_lock = RLock()


def _create_client() -> Any:
    """Create Tavily only for an actual configured search request."""

    if not secret_is_configured(TAVILY_API_KEY):
        raise RuntimeError(
            "Internet search is not configured. Add a Tavily API key first."
        )

    from tavily import TavilyClient

    return TavilyClient(api_key=TAVILY_API_KEY)


def _get_client() -> Any:
    global _client

    with _client_lock:
        if _client is None:
            _client = _create_client()

    return _client


def _safe_https_url(value: Any) -> str:
    cleaned = str(value or "").strip()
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


def internet_search(query: str) -> list[dict[str, str]]:
    """Search Tavily and return a stable, minimal result shape."""

    cleaned_query = str(query or "").strip()
    if not cleaned_query or not secret_is_configured(TAVILY_API_KEY):
        return []

    try:
        response = _get_client().search(
            query=cleaned_query,
            search_depth=TAVILY_SEARCH_DEPTH,
            max_results=TAVILY_MAX_RESULTS,
            timeout=TAVILY_TIMEOUT_SECONDS,
        )
    except Exception as error:
        _logger.warning(
            "Tavily search failed safely (category=%s).",
            type(error).__name__,
        )
        return []

    results: list[dict[str, str]] = []
    raw_results = response.get("results", []) if isinstance(response, dict) else []

    for item in raw_results:
        if not isinstance(item, dict):
            continue

        title = str(item.get("title", "")).strip()[:300]
        content = str(item.get("content", "")).strip()[:4_000]
        url = _safe_https_url(item.get("url"))
        if not title or not content or not url:
            continue

        results.append(
            {
                "title": title,
                "content": content,
                "url": url,
            }
        )

    return results


def reset_search_client_for_tests() -> None:
    global _client
    _client = None
