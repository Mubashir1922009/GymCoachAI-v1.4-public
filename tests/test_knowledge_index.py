from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

from core.knowledge_index import (
    EMPTY_TRUSTED_COLLECTION_NAME,
    KnowledgeIndexManifest,
    active_collection_name,
    build_trusted_index,
    load_index_manifest,
    parse_index_manifest,
    write_index_manifest_atomic,
)
from core.knowledge_ingestion import (
    KnowledgeChunk,
    KnowledgeIngestionError,
    PreparedKnowledgeIndex,
    SourceIngestionReport,
)


def prepared_index(chunk_count: int = 2) -> PreparedKnowledgeIndex:
    chunks = tuple(
        KnowledgeChunk(
            chunk_id=f"source:p0001:c{i:04d}:abcdef{i}",
            text=f"chunk text {i}",
            metadata={"source_id": "source", "page_number": 1, "trusted_source": True},
        )
        for i in range(1, chunk_count + 1)
    )
    reports = ()
    if chunk_count:
        reports = (
            SourceIngestionReport(
                source_id="source",
                relative_path="source.pdf",
                total_pages=1,
                extracted_pages=1,
                skipped_pages=(),
                chunk_count=chunk_count,
                document_sha256="a" * 64,
                warnings=(),
            ),
        )
    return PreparedKnowledgeIndex(
        chunks=chunks,
        reports=reports,
        fingerprint="b" * 64,
    )


class ManifestTests(unittest.TestCase):
    def payload(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            "active_collection": "gym_knowledge_build_abc_123",
            "built_at": "2026-07-25T00:00:00+00:00",
            "source_count": 1,
            "chunk_count": 10,
            "fingerprint": "a" * 64,
        }

    def test_parse_valid_manifest(self) -> None:
        manifest = parse_index_manifest(self.payload())
        self.assertEqual(manifest.chunk_count, 10)

    def test_rejects_wrong_schema(self) -> None:
        payload = self.payload()
        payload["schema_version"] = 2
        with self.assertRaises(KnowledgeIngestionError):
            parse_index_manifest(payload)

    def test_rejects_bad_collection_name(self) -> None:
        payload = self.payload()
        payload["active_collection"] = "bad name"
        with self.assertRaises(KnowledgeIngestionError):
            parse_index_manifest(payload)

    def test_rejects_negative_counts(self) -> None:
        payload = self.payload()
        payload["chunk_count"] = -1
        with self.assertRaises(KnowledgeIngestionError):
            parse_index_manifest(payload)

    def test_rejects_bad_fingerprint(self) -> None:
        payload = self.payload()
        payload["fingerprint"] = "short"
        with self.assertRaises(KnowledgeIngestionError):
            parse_index_manifest(payload)

    def test_missing_manifest_returns_none(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            self.assertIsNone(load_index_manifest(Path(directory) / "missing.json"))

    def test_atomic_write_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            manifest = KnowledgeIndexManifest(
                schema_version=1,
                active_collection="gym_knowledge_build_abc_123",
                built_at="2026-07-25T00:00:00+00:00",
                source_count=1,
                chunk_count=2,
                fingerprint="c" * 64,
            )
            write_index_manifest_atomic(manifest, path)
            self.assertEqual(load_index_manifest(path), manifest)
            self.assertEqual(list(Path(directory).glob("*.tmp")), [])

    def test_active_collection_defaults_to_empty_when_missing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            name = active_collection_name(Path(directory) / "missing.json")
        self.assertEqual(name, EMPTY_TRUSTED_COLLECTION_NAME)

    def test_active_collection_defaults_to_empty_when_corrupt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            path.write_text("broken", encoding="utf-8")
            self.assertEqual(active_collection_name(path), EMPTY_TRUSTED_COLLECTION_NAME)


class SafeIndexBuildTests(unittest.TestCase):
    def make_client(self, *, count: int = 2) -> tuple[Mock, Mock]:
        collection = Mock()
        collection.count.return_value = count
        client = Mock()
        client.get_or_create_collection.return_value = collection
        return client, collection

    def test_build_adds_chunks_and_writes_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            client, collection = self.make_client(count=2)
            result = build_trusted_index(
                prepared_index(2),
                client=client,
                embedding_function="embedding",
                manifest_path=path,
                batch_size=1,
                build_token="testtoken",
                clock=lambda: datetime(2026, 7, 25, tzinfo=timezone.utc),
            )
            self.assertEqual(collection.add.call_count, 2)
            self.assertEqual(result.manifest.chunk_count, 2)
            self.assertEqual(load_index_manifest(path), result.manifest)
            self.assertIn("testtoken", result.manifest.active_collection)

    def test_build_uses_scalar_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            client, collection = self.make_client(count=2)
            build_trusted_index(
                prepared_index(2),
                client=client,
                embedding_function="embedding",
                manifest_path=Path(directory) / "manifest.json",
                build_token="metadata",
            )
            kwargs = collection.add.call_args.kwargs
            self.assertIsInstance(kwargs["metadatas"][0]["page_number"], int)
            self.assertIsInstance(kwargs["metadatas"][0]["trusted_source"], bool)

    def test_empty_prepared_index_activates_verified_empty_collection(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            client, collection = self.make_client(count=0)
            result = build_trusted_index(
                prepared_index(0),
                client=client,
                embedding_function="embedding",
                manifest_path=Path(directory) / "manifest.json",
                build_token="empty",
            )
            collection.add.assert_not_called()
            self.assertEqual(result.manifest.chunk_count, 0)
            self.assertEqual(result.manifest.source_count, 0)

    def test_previous_manifest_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            previous = KnowledgeIndexManifest(
                schema_version=1,
                active_collection="gym_knowledge_build_old_123",
                built_at="2026-07-24T00:00:00+00:00",
                source_count=1,
                chunk_count=1,
                fingerprint="d" * 64,
            )
            write_index_manifest_atomic(previous, path)
            client, _collection = self.make_client(count=2)
            result = build_trusted_index(
                prepared_index(2),
                client=client,
                embedding_function="embedding",
                manifest_path=path,
                build_token="new",
            )
            self.assertEqual(result.previous_collection, previous.active_collection)

    def test_add_failure_preserves_previous_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            previous_payload = {
                "schema_version": 1,
                "active_collection": "gym_knowledge_build_old_123",
                "built_at": "2026-07-24T00:00:00+00:00",
                "source_count": 1,
                "chunk_count": 1,
                "fingerprint": "e" * 64,
            }
            path.write_text(json.dumps(previous_payload), encoding="utf-8")
            client, collection = self.make_client(count=2)
            collection.add.side_effect = RuntimeError("write failed")
            with self.assertRaisesRegex(KnowledgeIngestionError, "previous active index"):
                build_trusted_index(
                    prepared_index(2),
                    client=client,
                    embedding_function="embedding",
                    manifest_path=path,
                    build_token="failed",
                )
            self.assertEqual(json.loads(path.read_text()), previous_payload)
            client.delete_collection.assert_called_once()

    def test_count_mismatch_preserves_previous_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            client, _collection = self.make_client(count=1)
            with self.assertRaisesRegex(KnowledgeIngestionError, "verification failed"):
                build_trusted_index(
                    prepared_index(2),
                    client=client,
                    embedding_function="embedding",
                    manifest_path=path,
                    build_token="mismatch",
                )
            self.assertFalse(path.exists())

    def test_invalid_batch_size_is_rejected_before_client_use(self) -> None:
        client, _collection = self.make_client()
        with self.assertRaises(ValueError):
            build_trusted_index(
                prepared_index(2),
                client=client,
                embedding_function="embedding",
                batch_size=0,
            )
        client.get_or_create_collection.assert_not_called()


if __name__ == "__main__":
    unittest.main()
