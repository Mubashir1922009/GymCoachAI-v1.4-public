from __future__ import annotations

import importlib
import sys
import types
import unittest
from unittest.mock import patch


class _FakeStateGraph:
    def __init__(self, _state_type):
        self.nodes = {}

    def add_node(self, name, node):
        self.nodes[name] = node

    def add_edge(self, *_args):
        return None

    def add_conditional_edges(self, *_args):
        return None

    def compile(self):
        return object()


def _load_graph_module():
    fake_langgraph = types.ModuleType("langgraph")
    fake_graph = types.ModuleType("langgraph.graph")
    fake_graph.END = "END"
    fake_graph.START = "START"
    fake_graph.StateGraph = _FakeStateGraph

    fake_llm = types.ModuleType("tools.llm")
    fake_llm.ask_llm = lambda **_kwargs: "answer"
    fake_rag = types.ModuleType("tools.rag")
    fake_rag.search_documents = lambda _question: []
    fake_search = types.ModuleType("tools.search")
    fake_search.internet_search = lambda _question: []

    previous = sys.modules.pop("core.graph", None)
    patcher = patch.dict(
        sys.modules,
        {
            "langgraph": fake_langgraph,
            "langgraph.graph": fake_graph,
            "tools.llm": fake_llm,
            "tools.rag": fake_rag,
            "tools.search": fake_search,
        },
    )
    patcher.start()
    try:
        module = importlib.import_module("core.graph")
    finally:
        patcher.stop()
        sys.modules.pop("core.graph", None)
        if previous is not None:
            sys.modules["core.graph"] = previous
    return module


class RagEvidenceIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = _load_graph_module()

    def rag_item(self):
        return {
            "id": "review:p0004:c0001",
            "text": "Progressive resistance training supports strength development.",
            "source_id": "review",
            "title": "Strength Review",
            "publisher": "Research Publisher",
            "publication_year": 2024,
            "category": "strength",
            "evidence_type": "systematic_review",
            "page_number": 4,
        }

    def test_format_evidence_includes_real_source_metadata(self):
        result = self.graph.format_evidence(
            {"rag_results": [self.rag_item()], "web_results": []}
        )
        self.assertIn("[RAG 1]", result)
        self.assertIn("Source: Strength Review", result)
        self.assertIn("Publisher: Research Publisher", result)
        self.assertIn("Page: 4", result)
        self.assertIn("Excerpt:", result)

    def test_invalid_rag_metadata_is_not_formatted(self):
        item = self.rag_item()
        item["page_number"] = 0
        result = self.graph.format_evidence(
            {"rag_results": [item], "web_results": []}
        )
        self.assertEqual(result, "No external evidence was retrieved.")

    def test_web_evidence_format_is_preserved(self):
        result = self.graph.format_evidence(
            {
                "rag_results": [],
                "web_results": [
                    {
                        "title": "Current guidance",
                        "url": "https://example.test",
                        "content": "Current evidence.",
                    }
                ],
            }
        )
        self.assertIn("[WEB 1]", result)
        self.assertIn("https://example.test", result)

    def test_rag_and_web_labels_remain_separate(self):
        result = self.graph.format_evidence(
            {
                "rag_results": [self.rag_item()],
                "web_results": [
                    {
                        "title": "Web source",
                        "url": "https://example.test",
                        "content": "Web evidence.",
                    }
                ],
            }
        )
        self.assertIn("[RAG 1]", result)
        self.assertIn("[WEB 1]", result)


if __name__ == "__main__":
    unittest.main()
