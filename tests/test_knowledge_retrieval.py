from __future__ import annotations

import unittest

from core.knowledge_retrieval import (
    KnowledgeRetrievalError,
    RetrievalCandidate,
    citation_label,
    format_rag_evidence_item,
    infer_query_categories,
    infer_query_populations,
    parse_chroma_results,
    public_result,
    rerank_candidates,
    unique_research_sources,
)


def metadata(**overrides):
    value = {
        "trusted_source": True,
        "source_id": "strength-guide",
        "title": "Evidence-Based Strength Guide",
        "publisher": "Trusted Institute",
        "publication_year": 2024,
        "category": "strength",
        "populations": "beginners|adolescents",
        "evidence_type": "position_stand",
        "relative_path": "strength/guide.pdf",
        "page_number": 12,
        "content_sha256": "a" * 64,
    }
    value.update(overrides)
    return value


def candidate(
    document_id="doc-1",
    text="Progressive resistance training can improve strength in beginners.",
    distance=0.2,
    **metadata_overrides,
):
    return RetrievalCandidate(
        document_id=document_id,
        text=text,
        metadata=metadata(**metadata_overrides),
        distance=distance,
    )


class QueryIntentTests(unittest.TestCase):
    def test_detects_strength(self):
        self.assertIn("strength", infer_query_categories("How do I get stronger?"))

    def test_detects_hypertrophy(self):
        self.assertIn("hypertrophy", infer_query_categories("How can I build muscle?"))

    def test_detects_recovery(self):
        self.assertIn("recovery_sleep", infer_query_categories("Poor sleep and soreness"))

    def test_detects_multiple_topics(self):
        result = infer_query_categories("Teen strength and recovery advice")
        self.assertIn("strength", result)
        self.assertIn("recovery_sleep", result)

    def test_unknown_topic_returns_empty(self):
        self.assertEqual(infer_query_categories("Explain this idea"), ())

    def test_detects_adolescent_population(self):
        self.assertIn("adolescents", infer_query_populations("Advice for a teenager"))

    def test_detects_beginner_population(self):
        self.assertIn("beginners", infer_query_populations("I am new to gym"))


class ChromaNormalizationTests(unittest.TestCase):
    def payload(self):
        return {
            "documents": [[" useful text "]],
            "ids": [["doc-1"]],
            "metadatas": [[metadata()]],
            "distances": [[0.25]],
        }

    def test_rejects_non_mapping_payload(self):
        with self.assertRaises(KnowledgeRetrievalError):
            parse_chroma_results([])

    def test_parses_valid_trusted_result(self):
        result = parse_chroma_results(self.payload())
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].document_id, "doc-1")
        self.assertEqual(result[0].text, "useful text")
        self.assertEqual(result[0].distance, 0.25)

    def test_skips_blank_document(self):
        payload = self.payload()
        payload["documents"] = [["   "]]
        self.assertEqual(parse_chroma_results(payload), ())

    def test_skips_untrusted_result(self):
        payload = self.payload()
        payload["metadatas"] = [[metadata(trusted_source=False)]]
        self.assertEqual(parse_chroma_results(payload), ())

    def test_skips_missing_title(self):
        payload = self.payload()
        payload["metadatas"] = [[metadata(title="")]]
        self.assertEqual(parse_chroma_results(payload), ())

    def test_skips_missing_page(self):
        payload = self.payload()
        payload["metadatas"] = [[metadata(page_number=0)]]
        self.assertEqual(parse_chroma_results(payload), ())

    def test_generates_fallback_id(self):
        payload = self.payload()
        payload["ids"] = [[""]]
        result = parse_chroma_results(payload)
        self.assertTrue(result[0].document_id.startswith("strength-guide:"))

    def test_ignores_non_scalar_metadata(self):
        payload = self.payload()
        payload["metadatas"][0][0]["unsafe_list"] = ["private"]
        result = parse_chroma_results(payload)
        self.assertNotIn("unsafe_list", result[0].metadata)


class RerankingTests(unittest.TestCase):
    def test_returns_empty_for_zero_k(self):
        self.assertEqual(rerank_candidates("strength", [candidate()], k=0), ())

    def test_rejects_bad_threshold(self):
        with self.assertRaises(ValueError):
            rerank_candidates("strength", [candidate()], k=1, min_relevance_score=2)

    def test_topic_match_beats_mismatch_with_similar_distance(self):
        matching = candidate(document_id="matching", category="strength")
        mismatch = candidate(
            document_id="mismatch",
            text="General advice about training habits.",
            category="nutrition_general",
            distance=0.1,
            content_sha256="b" * 64,
        )
        result = rerank_candidates("strength training", [mismatch, matching], k=2)
        self.assertEqual(result[0].document_id, "matching")

    def test_better_semantic_distance_scores_higher(self):
        close = candidate(document_id="close", distance=0.05)
        far = candidate(
            document_id="far",
            text="Heavy resistance exercise may support maximal force development.",
            distance=1.5,
            content_sha256="b" * 64,
            page_number=13,
        )
        result = rerank_candidates("strength", [far, close], k=2)
        self.assertGreater(result[0].final_score, result[-1].final_score)
        self.assertEqual(result[0].document_id, "close")

    def test_systematic_review_gets_evidence_bonus(self):
        review = candidate(
            document_id="review",
            evidence_type="systematic_review",
            content_sha256="b" * 64,
        )
        observational = candidate(
            document_id="observational",
            evidence_type="observational_study",
            content_sha256="c" * 64,
            page_number=13,
        )
        result = rerank_candidates("strength", [observational, review], k=2)
        self.assertEqual(result[0].document_id, "review")

    def test_filters_below_minimum_score(self):
        weak = candidate(
            text="Unrelated material.",
            distance=10.0,
            category="nutrition_general",
            evidence_type="unreviewed",
        )
        result = rerank_candidates(
            "strength progression",
            [weak],
            k=1,
            min_relevance_score=0.5,
        )
        self.assertEqual(result, ())

    def test_deduplicates_same_content_hash(self):
        first = candidate(document_id="first")
        second = candidate(document_id="second", page_number=13)
        result = rerank_candidates("strength", [first, second], k=2)
        self.assertEqual(len(result), 1)

    def test_deduplicates_near_identical_text(self):
        first = candidate(document_id="first", content_sha256="a" * 64)
        second = candidate(
            document_id="second",
            text="Progressive resistance training can improve strength for beginners.",
            content_sha256="b" * 64,
            page_number=13,
        )
        result = rerank_candidates(
            "strength",
            [first, second],
            k=2,
            duplicate_similarity=0.7,
        )
        self.assertEqual(len(result), 1)

    def test_limits_results_per_source(self):
        distinct_texts = [
            "Strength programming can use gradual load progression.",
            "Resistance exercise frequency affects weekly practice exposure.",
            "Heavy lifting develops maximal force through specific loading.",
            "Beginner programmes benefit from consistent technique practice.",
        ]
        items = [
            candidate(
                document_id=f"doc-{index}",
                text=distinct_texts[index - 1],
                page_number=index + 1,
                content_sha256=str(index) * 64,
            )
            for index in range(1, 5)
        ]
        result = rerank_candidates(
            "strength",
            items,
            k=4,
            max_results_per_source=2,
            duplicate_similarity=1.0,
        )
        self.assertEqual(len(result), 2)

    def test_allows_multiple_sources(self):
        first = candidate(document_id="first", source_id="source-a")
        second = candidate(
            document_id="second",
            text="A separate review discusses loading and exercise frequency for strength.",
            source_id="source-b",
            title="Second Guide",
            content_sha256="b" * 64,
            page_number=2,
        )
        result = rerank_candidates("strength", [first, second], k=2)
        self.assertEqual({item.document_id for item in result}, {"first", "second"})


class CitationTests(unittest.TestCase):
    def test_citation_label_contains_title_year_and_page(self):
        label = citation_label(metadata())
        self.assertEqual(label, "Evidence-Based Strength Guide · 2024 · p. 12")

    def test_public_result_preserves_source_metadata(self):
        ranked = rerank_candidates("strength", [candidate()], k=1)[0]
        result = public_result(ranked)
        self.assertEqual(result["title"], "Evidence-Based Strength Guide")
        self.assertEqual(result["page_number"], 12)
        self.assertTrue(result["score"] > 0)

    def test_evidence_block_contains_exact_rag_label(self):
        item = public_result(rerank_candidates("strength", [candidate()], k=1)[0])
        block = format_rag_evidence_item(1, item)
        self.assertIn("[RAG 1]", block)
        self.assertIn("Source: Evidence-Based Strength Guide", block)
        self.assertIn("Page: 12", block)
        self.assertIn("Excerpt:", block)

    def test_evidence_block_rejects_missing_page(self):
        item = public_result(rerank_candidates("strength", [candidate()], k=1)[0])
        item["page_number"] = 0
        self.assertEqual(format_rag_evidence_item(1, item), "")

    def test_unique_sources_deduplicate_same_source_and_page(self):
        item = public_result(rerank_candidates("strength", [candidate()], k=1)[0])
        result = unique_research_sources([item, dict(item)])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["rag_label"], "RAG 1")

    def test_unique_sources_keep_different_pages(self):
        first = public_result(rerank_candidates("strength", [candidate()], k=1)[0])
        second = dict(first)
        second["page_number"] = 13
        second["citation_label"] = "Evidence-Based Strength Guide · 2024 · p. 13"
        result = unique_research_sources([first, second])
        self.assertEqual(len(result), 2)

    def test_unique_sources_drop_incomplete_rows(self):
        self.assertEqual(unique_research_sources([{"title": "Missing page"}]), [])


if __name__ == "__main__":
    unittest.main()
