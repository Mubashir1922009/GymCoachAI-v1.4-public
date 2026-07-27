from __future__ import annotations

import sys
import types
import unittest
from unittest.mock import Mock, patch

from core import resources
from tools import rag, search


class LazyResearchResourceTests(unittest.TestCase):
    def tearDown(self) -> None:
        resources.reset_resources_for_tests()

    def test_resources_start_uninitialized(self) -> None:
        resources.reset_resources_for_tests()

        self.assertIsNone(resources._embedding_function)
        self.assertIsNone(resources._chroma_client)
        self.assertIsNone(resources._knowledge_base)

    def test_blank_rag_query_does_not_initialize_model(self) -> None:
        resources.reset_resources_for_tests()

        self.assertEqual(rag.search_documents("   "), [])
        self.assertIsNone(resources._embedding_function)
        self.assertIsNone(resources._chroma_client)

    def test_getters_initialize_once_and_cache_resources(self) -> None:
        resources.reset_resources_for_tests()

        fake_collection = object()
        fake_client = Mock()
        fake_client.get_collection.return_value = fake_collection

        fake_chromadb = types.ModuleType("chromadb")
        fake_chromadb.PersistentClient = Mock(return_value=fake_client)
        fake_utils = types.ModuleType("chromadb.utils")
        fake_embeddings = types.ModuleType(
            "chromadb.utils.embedding_functions"
        )
        fake_embedding = object()
        fake_embeddings.SentenceTransformerEmbeddingFunction = Mock(
            return_value=fake_embedding
        )

        with patch.dict(
            sys.modules,
            {
                "chromadb": fake_chromadb,
                "chromadb.utils": fake_utils,
                "chromadb.utils.embedding_functions": fake_embeddings,
            },
        ):
            first = resources.get_knowledge_base()
            second = resources.get_knowledge_base()

        self.assertIs(first, fake_collection)
        self.assertIs(second, fake_collection)
        fake_chromadb.PersistentClient.assert_called_once()
        fake_embeddings.SentenceTransformerEmbeddingFunction.assert_called_once()
        fake_client.get_collection.assert_called_once()

    def test_rag_normalizes_and_reranks_trusted_result_shape(self) -> None:
        collection = Mock()
        collection.query.return_value = {
            "documents": [[" useful strength text ", "", "second strength result"]],
            "ids": [["a", "b", "c"]],
            "metadatas": [[
                {
                    "trusted_source": True,
                    "source_id": "source-a",
                    "title": "Strength Guide",
                    "publisher": "Trusted Publisher",
                    "publication_year": 2024,
                    "category": "strength",
                    "populations": "beginners",
                    "evidence_type": "position_stand",
                    "relative_path": "strength/guide.pdf",
                    "page_number": 4,
                    "content_sha256": "a" * 64,
                },
                {},
                {
                    "trusted_source": True,
                    "source_id": "source-b",
                    "title": "Strength Review",
                    "publisher": "Trusted Publisher",
                    "publication_year": 2023,
                    "category": "strength",
                    "populations": "beginners",
                    "evidence_type": "systematic_review",
                    "relative_path": "strength/review.pdf",
                    "page_number": 8,
                    "content_sha256": "c" * 64,
                },
            ]],
            "distances": [[0.1, 0.2, 0.3]],
        }

        with patch.object(rag, "get_knowledge_base", return_value=collection):
            result = rag.search_documents(" strength question ", k=2)

        self.assertEqual([item["id"] for item in result], ["a", "c"])
        self.assertEqual(result[0]["title"], "Strength Guide")
        self.assertEqual(result[0]["page_number"], 4)
        self.assertIn("Strength Guide", result[0]["citation_label"])
        collection.query.assert_called_once_with(
            query_texts=["strength question"],
            n_results=8,
            include=["documents", "metadatas", "distances"],
        )


class LazyInternetSearchTests(unittest.TestCase):
    def tearDown(self) -> None:
        search.reset_search_client_for_tests()

    def test_missing_key_returns_empty_without_creating_client(self) -> None:
        with (
            patch.object(search, "TAVILY_API_KEY", ""),
            patch.object(search, "_create_client") as create_client,
        ):
            self.assertEqual(search.internet_search("latest research"), [])

        create_client.assert_not_called()

    def test_blank_query_returns_empty_without_creating_client(self) -> None:
        with patch.object(search, "_create_client") as create_client:
            self.assertEqual(search.internet_search("  "), [])

        create_client.assert_not_called()

    def test_search_filters_invalid_and_empty_results(self) -> None:
        client = Mock()
        client.search.return_value = {
            "results": [
                {
                    "title": " Study ",
                    "content": " Evidence ",
                    "url": " https://example.test ",
                },
                {"title": "Empty", "content": ""},
                "invalid",
            ]
        }

        with (
            patch.object(search, "TAVILY_API_KEY", "configured"),
            patch.object(search, "_get_client", return_value=client),
        ):
            result = search.internet_search(" current evidence ")

        self.assertEqual(
            result,
            [
                {
                    "title": "Study",
                    "content": "Evidence",
                    "url": "https://example.test",
                }
            ],
        )

    def test_search_failure_does_not_log_private_exception_text(self) -> None:
        private_marker = "PRIVATE_PROVIDER_RESPONSE"
        client = Mock()
        client.search.side_effect = RuntimeError(private_marker)

        with (
            patch.object(search, "TAVILY_API_KEY", "configured"),
            patch.object(search, "_get_client", return_value=client),
            self.assertLogs("tools.search", level="WARNING") as captured,
        ):
            result = search.internet_search("latest research")

        self.assertEqual(result, [])
        self.assertNotIn(private_marker, " ".join(captured.output))
        self.assertIn("RuntimeError", " ".join(captured.output))


if __name__ == "__main__":
    unittest.main()
