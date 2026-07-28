from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from typing import Any, Mapping, Protocol

import numpy as np


STATIC_INDEX_SCHEMA_VERSION = 1
SUPPORTED_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


class LightweightRetrievalError(RuntimeError):
    """Raised when the production index or embedding runtime fails safely."""


class QueryEmbedder(Protocol):
    dimension: int
    model_name: str

    def embed(self, text: str) -> np.ndarray: ...


@dataclass(frozen=True, slots=True)
class StaticIndexManifest:
    chunk_count: int
    vector_dimension: int
    embedding_model: str
    embedding_revision: str
    source_index_fingerprint: str
    vectors_file: str
    vectors_sha256: str
    chunks_file: str
    chunks_sha256: str


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _required_string(payload: Mapping[str, Any], key: str) -> str:
    value = str(payload.get(key, "")).strip()
    if not value:
        raise LightweightRetrievalError(f"Static index manifest is missing {key}.")
    return value


def load_static_manifest(index_dir: Path) -> StaticIndexManifest:
    manifest_path = index_dir / "manifest.json"
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise LightweightRetrievalError(
            "Static index manifest could not be loaded."
        ) from error
    if not isinstance(payload, Mapping):
        raise LightweightRetrievalError("Static index manifest is invalid.")
    if payload.get("schema_version") != STATIC_INDEX_SCHEMA_VERSION:
        raise LightweightRetrievalError("Static index schema is unsupported.")
    try:
        chunk_count = int(payload["chunk_count"])
        vector_dimension = int(payload["vector_dimension"])
    except (KeyError, TypeError, ValueError) as error:
        raise LightweightRetrievalError(
            "Static index dimensions are invalid."
        ) from error
    if chunk_count < 1 or vector_dimension < 1:
        raise LightweightRetrievalError("Static index dimensions are invalid.")
    embedding_model = _required_string(payload, "embedding_model")
    if embedding_model != SUPPORTED_EMBEDDING_MODEL:
        raise LightweightRetrievalError("Static index embedding model is unsupported.")
    return StaticIndexManifest(
        chunk_count=chunk_count,
        vector_dimension=vector_dimension,
        embedding_model=embedding_model,
        embedding_revision=_required_string(payload, "embedding_revision"),
        source_index_fingerprint=_required_string(
            payload, "source_index_fingerprint"
        ),
        vectors_file=_required_string(payload, "vectors_file"),
        vectors_sha256=_required_string(payload, "vectors_sha256"),
        chunks_file=_required_string(payload, "chunks_file"),
        chunks_sha256=_required_string(payload, "chunks_sha256"),
    )


def _artifact_path(index_dir: Path, relative_name: str) -> Path:
    candidate = (index_dir / relative_name).resolve()
    root = index_dir.resolve()
    if candidate.parent != root:
        raise LightweightRetrievalError("Static index artifact path is unsafe.")
    return candidate


class StaticVectorIndex:
    """Read-only, checksum-verified cosine index for the Vercel runtime."""

    def __init__(
        self,
        manifest: StaticIndexManifest,
        vectors: np.ndarray,
        chunks: tuple[dict[str, Any], ...],
    ) -> None:
        self.manifest = manifest
        self.vectors = vectors
        self.chunks = chunks

    @classmethod
    def load(cls, index_dir: Path) -> "StaticVectorIndex":
        manifest = load_static_manifest(index_dir)
        vectors_path = _artifact_path(index_dir, manifest.vectors_file)
        chunks_path = _artifact_path(index_dir, manifest.chunks_file)
        try:
            if _sha256(vectors_path) != manifest.vectors_sha256:
                raise LightweightRetrievalError(
                    "Static vector checksum verification failed."
                )
            if _sha256(chunks_path) != manifest.chunks_sha256:
                raise LightweightRetrievalError(
                    "Static metadata checksum verification failed."
                )
            vectors = np.load(vectors_path, allow_pickle=False, mmap_mode="r")
            chunks = tuple(
                json.loads(line)
                for line in chunks_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            )
        except LightweightRetrievalError:
            raise
        except (OSError, ValueError, json.JSONDecodeError) as error:
            raise LightweightRetrievalError(
                "Static index artifacts could not be loaded."
            ) from error
        expected_shape = (manifest.chunk_count, manifest.vector_dimension)
        if vectors.dtype != np.float32 or vectors.shape != expected_shape:
            raise LightweightRetrievalError("Static vector shape or type is invalid.")
        if len(chunks) != manifest.chunk_count:
            raise LightweightRetrievalError("Static chunk count is invalid.")
        if not np.isfinite(vectors).all():
            raise LightweightRetrievalError("Static vectors contain invalid values.")
        for position, chunk in enumerate(chunks):
            if not isinstance(chunk, dict):
                raise LightweightRetrievalError("Static chunk metadata is invalid.")
            if chunk.get("row") != position:
                raise LightweightRetrievalError("Static chunk ordering is invalid.")
            if not str(chunk.get("id", "")).strip():
                raise LightweightRetrievalError("Static chunk identifier is invalid.")
        return cls(manifest, vectors, chunks)

    def query(self, vector: np.ndarray, *, limit: int) -> dict[str, list[list[Any]]]:
        query = np.asarray(vector, dtype=np.float32)
        if query.shape != (self.manifest.vector_dimension,):
            raise LightweightRetrievalError("Query embedding dimension is invalid.")
        if not np.isfinite(query).all():
            raise LightweightRetrievalError("Query embedding contains invalid values.")
        norm = float(np.linalg.norm(query))
        if not math.isfinite(norm) or norm <= 0.0:
            raise LightweightRetrievalError("Query embedding has no usable magnitude.")
        query = query / norm
        requested = min(max(1, int(limit)), self.manifest.chunk_count)
        scores = np.asarray(self.vectors @ query, dtype=np.float32)
        candidate_rows = np.argpartition(scores, -requested)[-requested:]
        ranked_rows = sorted(
            (int(row) for row in candidate_rows),
            key=lambda row: (-float(scores[row]), str(self.chunks[row]["id"])),
        )
        ids: list[str] = []
        documents: list[str] = []
        metadatas: list[dict[str, Any]] = []
        distances: list[float] = []
        for row in ranked_rows:
            chunk = self.chunks[row]
            ids.append(str(chunk["id"]))
            documents.append(str(chunk.get("text", "")))
            metadata = chunk.get("metadata", {})
            metadatas.append(dict(metadata) if isinstance(metadata, Mapping) else {})
            distances.append(max(0.0, 1.0 - float(scores[row])))
        return {
            "ids": [ids],
            "documents": [documents],
            "metadatas": [metadatas],
            "distances": [distances],
        }


class OnnxMiniLMEmbedder:
    """Exact-model MiniLM query encoder without Torch or Transformers."""

    model_name = SUPPORTED_EMBEDDING_MODEL
    dimension = 384

    def __init__(self, model_dir: Path) -> None:
        model_path = model_dir / "model_quint8_avx2.onnx"
        tokenizer_path = model_dir / "tokenizer.json"
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer

            self._tokenizer = Tokenizer.from_file(str(tokenizer_path))
            self._tokenizer.enable_truncation(max_length=256)
            self._session = ort.InferenceSession(
                str(model_path),
                providers=["CPUExecutionProvider"],
            )
        except (OSError, RuntimeError, ValueError) as error:
            raise LightweightRetrievalError(
                "The lightweight embedding runtime is unavailable."
            ) from error
        self._input_names = {item.name for item in self._session.get_inputs()}

    def embed(self, text: str) -> np.ndarray:
        cleaned = str(text or "").strip()
        if not cleaned:
            raise LightweightRetrievalError("A non-empty query is required.")
        try:
            encoded = self._tokenizer.encode(cleaned)
            inputs: dict[str, np.ndarray] = {
                "input_ids": np.asarray([encoded.ids], dtype=np.int64),
                "attention_mask": np.asarray(
                    [encoded.attention_mask], dtype=np.int64
                ),
            }
            if "token_type_ids" in self._input_names:
                inputs["token_type_ids"] = np.asarray(
                    [encoded.type_ids], dtype=np.int64
                )
            outputs = self._session.run(None, inputs)
            token_embeddings = np.asarray(outputs[0], dtype=np.float32)
            attention = inputs["attention_mask"].astype(np.float32)[..., None]
            pooled = (token_embeddings * attention).sum(axis=1) / np.maximum(
                attention.sum(axis=1), 1e-9
            )
            vector = pooled[0]
            norm = float(np.linalg.norm(vector))
        except (RuntimeError, ValueError, IndexError) as error:
            raise LightweightRetrievalError(
                "The query could not be embedded safely."
            ) from error
        if vector.shape != (self.dimension,) or not np.isfinite(vector).all():
            raise LightweightRetrievalError(
                "The embedding provider returned an invalid vector."
            )
        if not math.isfinite(norm) or norm <= 0.0:
            raise LightweightRetrievalError(
                "The embedding provider returned an unusable vector."
            )
        return np.asarray(vector / norm, dtype=np.float32)


class LightweightRetriever:
    def __init__(self, index: StaticVectorIndex, embedder: QueryEmbedder) -> None:
        if index.manifest.embedding_model != embedder.model_name:
            raise LightweightRetrievalError(
                "Document and query embedding models do not match."
            )
        if index.manifest.vector_dimension != embedder.dimension:
            raise LightweightRetrievalError(
                "Document and query embedding dimensions do not match."
            )
        self.index = index
        self.embedder = embedder

    def query(self, text: str, *, limit: int) -> dict[str, list[list[Any]]]:
        return self.index.query(self.embedder.embed(text), limit=limit)


_resource_lock = RLock()
_retriever: LightweightRetriever | None = None


def get_lightweight_retriever(
    index_dir: Path, model_dir: Path
) -> LightweightRetriever:
    global _retriever
    with _resource_lock:
        if _retriever is None:
            _retriever = LightweightRetriever(
                StaticVectorIndex.load(index_dir),
                OnnxMiniLMEmbedder(model_dir),
            )
        return _retriever


def reset_lightweight_resources_for_tests() -> None:
    global _retriever
    with _resource_lock:
        _retriever = None


__all__ = [
    "LightweightRetrievalError",
    "LightweightRetriever",
    "OnnxMiniLMEmbedder",
    "StaticVectorIndex",
    "get_lightweight_retriever",
    "load_static_manifest",
    "reset_lightweight_resources_for_tests",
]
