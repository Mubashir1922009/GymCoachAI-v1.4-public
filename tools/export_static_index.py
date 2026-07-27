from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from core.lightweight_retrieval import (
    STATIC_INDEX_SCHEMA_VERSION,
    SUPPORTED_EMBEDDING_MODEL,
)
from core.knowledge_index import load_index_manifest


EMBEDDING_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
VECTOR_DIMENSION = 384
_SAFE_METADATA_FIELDS = frozenset(
    {
        "category",
        "content_sha256",
        "evidence_type",
        "page_number",
        "populations",
        "publication_year",
        "publisher",
        "source_id",
        "title",
        "trusted_source",
    }
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _safe_metadata(raw: Any) -> dict[str, str | int | float | bool]:
    if not isinstance(raw, Mapping):
        return {}
    scalar = (str, int, float, bool)
    return {
        str(key): value
        for key, value in raw.items()
        if key in _SAFE_METADATA_FIELDS and isinstance(value, scalar)
    }


def _load_rows(
    vector_db: Path,
    manifest_path: Path,
) -> tuple[list[tuple[str, str, dict[str, Any], np.ndarray]], str]:
    import chromadb

    source_manifest = load_index_manifest(manifest_path)
    if source_manifest is None:
        raise RuntimeError("The approved Chroma manifest is missing.")
    collection = chromadb.PersistentClient(path=str(vector_db)).get_collection(
        name=source_manifest.active_collection
    )
    if collection.count() != source_manifest.chunk_count:
        raise RuntimeError("Chroma count does not match its approved manifest.")
    rows: list[tuple[str, str, dict[str, Any], np.ndarray]] = []
    batch_size = 500
    for offset in range(0, source_manifest.chunk_count, batch_size):
        payload = collection.get(
            limit=min(batch_size, source_manifest.chunk_count - offset),
            offset=offset,
            include=["documents", "metadatas", "embeddings"],
        )
        embeddings = payload.get("embeddings")
        if embeddings is None:
            raise RuntimeError("Chroma did not return document embeddings.")
        for document_id, text, metadata, vector in zip(
            payload["ids"],
            payload["documents"],
            payload["metadatas"],
            embeddings,
            strict=True,
        ):
            safe_metadata = _safe_metadata(metadata)
            if safe_metadata.get("trusted_source") is not True:
                raise RuntimeError("The source index contains an untrusted chunk.")
            array = np.asarray(vector, dtype=np.float32)
            if array.shape != (VECTOR_DIMENSION,) or not np.isfinite(array).all():
                raise RuntimeError("The source index contains an invalid vector.")
            norm = float(np.linalg.norm(array))
            if norm <= 0.0:
                raise RuntimeError("The source index contains a zero vector.")
            rows.append(
                (
                    str(document_id).strip(),
                    " ".join(str(text or "").split()),
                    safe_metadata,
                    np.asarray(array / norm, dtype=np.float32),
                )
            )
    rows.sort(key=lambda row: row[0])
    if len(rows) != source_manifest.chunk_count:
        raise RuntimeError("The exported chunk count is incomplete.")
    if len({row[0] for row in rows}) != len(rows):
        raise RuntimeError("The source index contains duplicate identifiers.")
    return rows, source_manifest.fingerprint


def export_static_index(
    *,
    vector_db: Path,
    manifest_path: Path,
    output_dir: Path,
) -> dict[str, Any]:
    if output_dir.exists():
        raise RuntimeError("Refusing to replace an existing static index directory.")
    rows, source_fingerprint = _load_rows(vector_db, manifest_path)
    output_parent = output_dir.resolve().parent
    output_parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(
        tempfile.mkdtemp(prefix=".static-index-", dir=str(output_parent))
    )
    try:
        vectors_path = temporary / "vectors.npy"
        chunks_path = temporary / "chunks.jsonl"
        vectors = np.stack([row[3] for row in rows]).astype(np.float32)
        np.save(vectors_path, vectors, allow_pickle=False)
        with chunks_path.open("w", encoding="utf-8", newline="\n") as handle:
            for position, (document_id, text, metadata, _vector) in enumerate(rows):
                payload = {
                    "id": document_id,
                    "metadata": metadata,
                    "row": position,
                    "text": text,
                }
                handle.write(
                    json.dumps(
                        payload,
                        ensure_ascii=False,
                        separators=(",", ":"),
                        sort_keys=True,
                    )
                    + "\n"
                )
        manifest = {
            "schema_version": STATIC_INDEX_SCHEMA_VERSION,
            "index_version": "1.4.1-1",
            "chunk_count": len(rows),
            "source_count": 25,
            "vector_dimension": VECTOR_DIMENSION,
            "vector_dtype": "float32",
            "distance_metric": "cosine",
            "vectors_normalized": True,
            "embedding_model": SUPPORTED_EMBEDDING_MODEL,
            "embedding_revision": EMBEDDING_REVISION,
            "source_index_fingerprint": source_fingerprint,
            "vectors_file": vectors_path.name,
            "vectors_sha256": _sha256(vectors_path),
            "chunks_file": chunks_path.name,
            "chunks_sha256": _sha256(chunks_path),
        }
        (temporary / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        temporary.replace(output_dir)
        return manifest
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Export an approved Chroma copy into a deterministic static index."
    )
    parser.add_argument("--vector-db", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser


def main() -> int:
    arguments = _parser().parse_args()
    manifest = export_static_index(
        vector_db=arguments.vector_db,
        manifest_path=arguments.manifest,
        output_dir=arguments.output,
    )
    print(
        "Exported "
        f"{manifest['chunk_count']} chunks at "
        f"{manifest['vector_dimension']} dimensions."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
