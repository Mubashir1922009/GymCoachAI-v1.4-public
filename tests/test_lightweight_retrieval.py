from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from core.knowledge_retrieval import (
    RetrievalCandidate,
    infer_query_categories,
    rerank_candidates,
)
from core.lightweight_retrieval import (
    LightweightRetrievalError,
    LightweightRetriever,
    StaticVectorIndex,
)


class _FakeEmbedder:
    dimension = 3
    model_name = "sentence-transformers/all-MiniLM-L6-v2"

    def __init__(self, vector: list[float]) -> None:
        self.vector = np.asarray(vector, dtype=np.float32)

    def embed(self, _text: str) -> np.ndarray:
        return self.vector


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_index(root: Path) -> None:
    vectors = np.asarray(
        [
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.7, 0.7, 0.0],
        ],
        dtype=np.float32,
    )
    vectors[2] /= np.linalg.norm(vectors[2])
    vectors_path = root / "vectors.npy"
    chunks_path = root / "chunks.jsonl"
    np.save(vectors_path, vectors, allow_pickle=False)
    chunks = [
        {
            "id": f"source-{row}",
            "metadata": {
                "source_id": f"source-{row}",
                "title": f"Source {row}",
                "page_number": 1,
                "trusted_source": True,
            },
            "row": row,
            "text": f"Passage {row}",
        }
        for row in range(3)
    ]
    chunks_path.write_text(
        "".join(
            json.dumps(item, separators=(",", ":"), sort_keys=True) + "\n"
            for item in chunks
        ),
        encoding="utf-8",
    )
    (root / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "chunk_count": 3,
                "vector_dimension": 3,
                "embedding_model": _FakeEmbedder.model_name,
                "embedding_revision": "test-revision",
                "source_index_fingerprint": "f" * 64,
                "vectors_file": vectors_path.name,
                "vectors_sha256": _sha256(vectors_path),
                "chunks_file": chunks_path.name,
                "chunks_sha256": _sha256(chunks_path),
            }
        ),
        encoding="utf-8",
    )


class LightweightRetrievalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        _write_index(self.root)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_cosine_ranking_is_bounded_and_stable(self) -> None:
        index = StaticVectorIndex.load(self.root)
        result = index.query(np.asarray([1.0, 0.0, 0.0]), limit=2)
        self.assertEqual(result["ids"][0], ["source-0", "source-2"])
        self.assertEqual(len(result["documents"][0]), 2)

    def test_checksum_tampering_is_rejected(self) -> None:
        with (self.root / "chunks.jsonl").open("a", encoding="utf-8") as handle:
            handle.write("{}\n")
        with self.assertRaisesRegex(
            LightweightRetrievalError, "checksum verification failed"
        ):
            StaticVectorIndex.load(self.root)

    def test_query_dimension_is_validated(self) -> None:
        index = StaticVectorIndex.load(self.root)
        with self.assertRaisesRegex(
            LightweightRetrievalError, "dimension is invalid"
        ):
            index.query(np.asarray([1.0, 0.0]), limit=1)

    def test_document_and_query_model_must_match(self) -> None:
        index = StaticVectorIndex.load(self.root)
        embedder = _FakeEmbedder([1.0, 0.0, 0.0])
        embedder.model_name = "different-model"
        with self.assertRaisesRegex(LightweightRetrievalError, "models do not match"):
            LightweightRetriever(index, embedder)

    def test_retriever_returns_chroma_compatible_contract(self) -> None:
        retriever = LightweightRetriever(
            StaticVectorIndex.load(self.root),
            _FakeEmbedder([0.0, 1.0, 0.0]),
        )
        result = retriever.query("strength", limit=1)
        self.assertEqual(result["ids"], [["source-1"]])
        self.assertNotIn("embeddings", result)

    def test_substrings_do_not_create_injury_categories(self) -> None:
        self.assertEqual(
            infer_query_categories("What color should I paint my gym walls?"),
            (),
        )
        self.assertIn(
            "general_fitness",
            infer_query_categories(
                "Should compound or isolation exercises come first?"
            ),
        )

    def test_zero_lexical_evidence_falls_back_to_no_results(self) -> None:
        candidate = RetrievalCandidate(
            document_id="strength-source",
            text="Progressive overload supports strength development.",
            metadata={
                "source_id": "strength-source",
                "title": "Strength source",
                "page_number": 1,
                "trusted_source": True,
            },
            distance=0.4,
        )
        self.assertEqual(
            rerank_candidates(
                "What color should I paint the walls?",
                [candidate],
                k=1,
            ),
            (),
        )

    def test_weak_generic_overlap_falls_back_to_no_results(self) -> None:
        candidate = RetrievalCandidate(
            document_id="unrelated-source",
            text="An international consensus statement about training.",
            metadata={
                "source_id": "unrelated-source",
                "title": "Unrelated source",
                "page_number": 1,
                "trusted_source": True,
            },
            distance=0.4,
        )
        self.assertEqual(
            rerank_candidates(
                "Who won the latest international football match?",
                [candidate],
                k=1,
            ),
            (),
        )


if __name__ == "__main__":
    unittest.main()
