from __future__ import annotations

from threading import RLock
from typing import Any

from config.settings import (
    EMBEDDING_MODEL,
    KNOWLEDGE_INDEX_MANIFEST_PATH,
    VECTOR_DB_DIR,
)
from core.knowledge_index import active_collection_name


_resource_lock = RLock()
_embedding_function: Any | None = None
_chroma_client: Any | None = None
_knowledge_base: Any | None = None


def get_embedding_function() -> Any:
    """Load the sentence-transformer embedding model only when first needed."""

    global _embedding_function

    with _resource_lock:
        if _embedding_function is None:
            from chromadb.utils.embedding_functions import (
                SentenceTransformerEmbeddingFunction,
            )

            _embedding_function = SentenceTransformerEmbeddingFunction(
                model_name=EMBEDDING_MODEL
            )

        return _embedding_function


def get_chroma_client() -> Any:
    """Create the local Chroma client only when research retrieval is used."""

    global _chroma_client

    with _resource_lock:
        if _chroma_client is None:
            import chromadb

            _chroma_client = chromadb.PersistentClient(
                path=str(VECTOR_DB_DIR)
            )

        return _chroma_client


def get_knowledge_base() -> Any:
    """Return the lazily initialized local research collection."""

    global _knowledge_base

    with _resource_lock:
        if _knowledge_base is None:
            _knowledge_base = get_chroma_client().get_collection(
                name=active_collection_name(KNOWLEDGE_INDEX_MANIFEST_PATH),
                embedding_function=get_embedding_function(),
            )

        return _knowledge_base


def reset_resources_for_tests() -> None:
    """Clear cached resource references without deleting local data."""

    global _embedding_function, _chroma_client, _knowledge_base

    with _resource_lock:
        _embedding_function = None
        _chroma_client = None
        _knowledge_base = None
