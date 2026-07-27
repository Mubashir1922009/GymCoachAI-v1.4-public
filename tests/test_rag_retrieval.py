from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from tools import rag


def trusted_metadata(
    *,
    source_id: str,
    title: str,
    page: int,
    category: str = "strength",
    evidence_type: str = "systematic_review",
    digest: str = "a",
):
    return {
        "trusted_source": True,
        "source_id": source_id,
        "title": title,
        "publisher": "Research Publisher",
        "publication_year": 2024,
        "category": category,
        "populations": "beginners",
        "evidence_type": evidence_type,
        "relative_path": f"{category}/{source_id}.pdf",
        "page_number": page,
        "content_sha256": digest * 64,
    }


class RagRetrievalTests(unittest.TestCase):
    def test_blank_query_does_not_load_database(self):
        with patch.object(rag, "get_knowledge_base") as getter:
            self.assertEqual(rag.search_documents("  "), [])
        getter.assert_not_called()

    def test_expands_candidate_pool_before_reranking(self):
        collection = Mock()
        collection.query.return_value = {
            "documents": [[]],
            "ids": [[]],
            "metadatas": [[]],
            "distances": [[]],
        }
        with patch.object(rag, "get_knowledge_base", return_value=collection):
            rag.search_documents("strength", k=3)
        collection.query.assert_called_once_with(
            query_texts=["strength"],
            n_results=12,
            include=["documents", "metadatas", "distances"],
        )

    def test_candidate_pool_is_capped(self):
        collection = Mock()
        collection.query.return_value = {
            "documents": [[]],
            "ids": [[]],
            "metadatas": [[]],
            "distances": [[]],
        }
        with patch.object(rag, "get_knowledge_base", return_value=collection):
            rag.search_documents("strength", k=10)
        self.assertEqual(collection.query.call_args.kwargs["n_results"], 20)

    def test_untrusted_chunks_never_reach_public_results(self):
        collection = Mock()
        collection.query.return_value = {
            "documents": [["trusted strength evidence", "legacy unreviewed text"]],
            "ids": [["trusted", "legacy"]],
            "metadatas": [[
                trusted_metadata(source_id="trusted", title="Trusted Review", page=3),
                {"trusted_source": False, "source_id": "legacy", "title": "Legacy", "page_number": 1},
            ]],
            "distances": [[0.1, 0.01]],
        }
        with patch.object(rag, "get_knowledge_base", return_value=collection):
            result = rag.search_documents("strength", k=3)
        self.assertEqual([item["id"] for item in result], ["trusted"])

    def test_returns_real_citation_metadata(self):
        collection = Mock()
        collection.query.return_value = {
            "documents": [["Resistance training improves strength."]],
            "ids": [["review-1"]],
            "metadatas": [[trusted_metadata(source_id="review", title="Strength Review", page=9)]],
            "distances": [[0.08]],
        }
        with patch.object(rag, "get_knowledge_base", return_value=collection):
            result = rag.search_documents("strength training", k=1)
        self.assertEqual(result[0]["title"], "Strength Review")
        self.assertEqual(result[0]["page_number"], 9)
        self.assertEqual(result[0]["citation_label"], "Strength Review · 2024 · p. 9")

    def test_reranking_can_promote_topic_match(self):
        collection = Mock()
        collection.query.return_value = {
            "documents": [[
                "General meal information.",
                "Progressive resistance training for strength.",
            ]],
            "ids": [["nutrition", "strength"]],
            "metadatas": [[
                trusted_metadata(
                    source_id="nutrition",
                    title="Nutrition Guide",
                    page=2,
                    category="nutrition_general",
                    digest="b",
                ),
                trusted_metadata(
                    source_id="strength",
                    title="Strength Guide",
                    page=4,
                    category="strength",
                    digest="c",
                ),
            ]],
            "distances": [[0.02, 0.20]],
        }
        with patch.object(rag, "get_knowledge_base", return_value=collection):
            result = rag.search_documents("strength progression", k=2)
        self.assertEqual(result[0]["id"], "strength")

    def test_duplicate_chunks_are_removed(self):
        same_text = "Progressive strength training improves performance in beginners."
        collection = Mock()
        collection.query.return_value = {
            "documents": [[same_text, same_text]],
            "ids": [["first", "second"]],
            "metadatas": [[
                trusted_metadata(source_id="guide", title="Guide", page=4, digest="d"),
                trusted_metadata(source_id="guide", title="Guide", page=5, digest="d"),
            ]],
            "distances": [[0.1, 0.2]],
        }
        with patch.object(rag, "get_knowledge_base", return_value=collection):
            result = rag.search_documents("strength", k=3)
        self.assertEqual(len(result), 1)


if __name__ == "__main__":
    unittest.main()
