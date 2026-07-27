from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from config.settings import (
    COLLECTION_NAME,
    KNOWLEDGE_INDEX_BATCH_SIZE,
    KNOWLEDGE_INDEX_MANIFEST_PATH,
)
from core.knowledge_ingestion import KnowledgeIngestionError, PreparedKnowledgeIndex


INDEX_MANIFEST_SCHEMA_VERSION = 1
EMPTY_TRUSTED_COLLECTION_NAME = f"{COLLECTION_NAME}_trusted_empty"
_COLLECTION_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,510}[A-Za-z0-9]$")


@dataclass(frozen=True, slots=True)
class KnowledgeIndexManifest:
    schema_version: int
    active_collection: str
    built_at: str
    source_count: int
    chunk_count: int
    fingerprint: str


@dataclass(frozen=True, slots=True)
class KnowledgeIndexBuildResult:
    manifest: KnowledgeIndexManifest
    previous_collection: str | None


Clock = Callable[[], datetime]


def _validate_collection_name(value: Any) -> str:
    name = str(value or "").strip()
    if not _COLLECTION_NAME_PATTERN.fullmatch(name):
        raise KnowledgeIngestionError("Knowledge index manifest has an invalid collection name.")
    return name


def parse_index_manifest(payload: Any) -> KnowledgeIndexManifest:
    if not isinstance(payload, dict):
        raise KnowledgeIngestionError("Knowledge index manifest must be a JSON object.")
    if payload.get("schema_version") != INDEX_MANIFEST_SCHEMA_VERSION:
        raise KnowledgeIngestionError("Unsupported knowledge index manifest version.")

    try:
        source_count = int(payload["source_count"])
        chunk_count = int(payload["chunk_count"])
    except (KeyError, TypeError, ValueError) as exc:
        raise KnowledgeIngestionError("Knowledge index manifest counts are invalid.") from exc
    if source_count < 0 or chunk_count < 0:
        raise KnowledgeIngestionError("Knowledge index manifest counts cannot be negative.")

    built_at = str(payload.get("built_at") or "").strip()
    fingerprint = str(payload.get("fingerprint") or "").strip()
    if not built_at or not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
        raise KnowledgeIngestionError("Knowledge index manifest metadata is invalid.")

    return KnowledgeIndexManifest(
        schema_version=INDEX_MANIFEST_SCHEMA_VERSION,
        active_collection=_validate_collection_name(payload.get("active_collection")),
        built_at=built_at,
        source_count=source_count,
        chunk_count=chunk_count,
        fingerprint=fingerprint,
    )


def load_index_manifest(
    path: Path = KNOWLEDGE_INDEX_MANIFEST_PATH,
) -> KnowledgeIndexManifest | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise KnowledgeIngestionError("Knowledge index manifest is not valid UTF-8 JSON.") from exc
    return parse_index_manifest(payload)


def active_collection_name(
    path: Path = KNOWLEDGE_INDEX_MANIFEST_PATH,
) -> str:
    """Use an empty trusted collection when no valid trusted index is active."""

    try:
        manifest = load_index_manifest(path)
    except KnowledgeIngestionError:
        return EMPTY_TRUSTED_COLLECTION_NAME
    if manifest is None:
        return EMPTY_TRUSTED_COLLECTION_NAME
    return manifest.active_collection


def _manifest_payload(manifest: KnowledgeIndexManifest) -> dict[str, Any]:
    return {
        "schema_version": manifest.schema_version,
        "active_collection": manifest.active_collection,
        "built_at": manifest.built_at,
        "source_count": manifest.source_count,
        "chunk_count": manifest.chunk_count,
        "fingerprint": manifest.fingerprint,
    }


def write_index_manifest_atomic(
    manifest: KnowledgeIndexManifest,
    path: Path = KNOWLEDGE_INDEX_MANIFEST_PATH,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temp_path.write_text(
            json.dumps(_manifest_payload(manifest), indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temp_path, path)
    finally:
        if temp_path.exists():
            temp_path.unlink(missing_ok=True)


def _new_collection_name(base_name: str, fingerprint: str, build_token: str | None) -> str:
    token = (build_token or uuid.uuid4().hex[:10]).strip().casefold()
    token = re.sub(r"[^a-z0-9]", "", token)[:16] or uuid.uuid4().hex[:10]
    suffix = "empty" if fingerprint == "" else fingerprint[:10]
    return _validate_collection_name(f"{base_name}_build_{suffix}_{token}")


def _safe_delete_collection(client: Any, name: str) -> None:
    try:
        client.delete_collection(name=name)
    except Exception:
        return


def build_trusted_index(
    prepared: PreparedKnowledgeIndex,
    *,
    client: Any,
    embedding_function: Any,
    manifest_path: Path = KNOWLEDGE_INDEX_MANIFEST_PATH,
    base_collection_name: str = COLLECTION_NAME,
    batch_size: int = KNOWLEDGE_INDEX_BATCH_SIZE,
    clock: Clock | None = None,
    build_token: str | None = None,
) -> KnowledgeIndexBuildResult:
    """Build a new collection and switch the manifest only after verification."""

    if batch_size < 1:
        raise ValueError("batch_size must be at least 1.")

    fingerprint = prepared.fingerprint
    collection_name = _new_collection_name(
        base_collection_name,
        "" if prepared.chunk_count == 0 else fingerprint,
        build_token,
    )
    previous_manifest = load_index_manifest(manifest_path)
    previous_collection = (
        previous_manifest.active_collection if previous_manifest is not None else None
    )

    try:
        collection = client.get_or_create_collection(
            name=collection_name,
            embedding_function=embedding_function,
            metadata={
                "trusted_only": True,
                "fingerprint": fingerprint,
            },
        )

        for start in range(0, prepared.chunk_count, batch_size):
            batch = prepared.chunks[start : start + batch_size]
            collection.add(
                ids=[chunk.chunk_id for chunk in batch],
                documents=[chunk.text for chunk in batch],
                metadatas=[chunk.metadata for chunk in batch],
            )

        count_method = getattr(collection, "count", None)
        if callable(count_method):
            stored_count = int(count_method())
            if stored_count != prepared.chunk_count:
                raise KnowledgeIngestionError(
                    "Knowledge index verification failed after writing chunks."
                )

        now = (clock or (lambda: datetime.now(timezone.utc)))()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        manifest = KnowledgeIndexManifest(
            schema_version=INDEX_MANIFEST_SCHEMA_VERSION,
            active_collection=collection_name,
            built_at=now.astimezone(timezone.utc).isoformat(),
            source_count=prepared.source_count,
            chunk_count=prepared.chunk_count,
            fingerprint=fingerprint,
        )
        write_index_manifest_atomic(manifest, manifest_path)
        return KnowledgeIndexBuildResult(
            manifest=manifest,
            previous_collection=previous_collection,
        )
    except Exception as exc:
        _safe_delete_collection(client, collection_name)
        if isinstance(exc, KnowledgeIngestionError):
            raise
        raise KnowledgeIngestionError(
            "Knowledge index build failed; the previous active index was preserved."
        ) from exc
