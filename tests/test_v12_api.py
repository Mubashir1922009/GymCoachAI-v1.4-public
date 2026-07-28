from __future__ import annotations

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from api.index import app
from api.service import public_sources


class V12ApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_health_endpoint_has_no_secret_values(self) -> None:
        with patch(
            "api.index.health_response",
            return_value={
                "status": "ok",
                "app_name": "GymCoachAI",
                "app_version": "1.4.1",
                "ai_provider_configured": True,
                "web_search_configured": True,
                "trusted_index_present": True,
            },
        ):
            response = self.client.get("/api/v1/health")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "ok")
        self.assertNotIn("api_key", body)
        self.assertNotIn("OPENROUTER", response.text)

    def test_coach_endpoint_calls_safe_service_boundary(self) -> None:
        expected = {
            "answer": "Use a dumbbell floor press.",
            "route": "direct",
            "safety_level": "standard",
            "safety_categories": [],
            "sources": [],
            "error": None,
        }
        with patch("api.index.coach_response", return_value=expected) as mocked:
            response = self.client.post(
                "/api/v1/coach",
                json={"question": "Replace bench press without a barbell."},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)
        mocked.assert_called_once()
        self.assertIsNone(mocked.call_args.kwargs["profile"])

    def test_empty_question_is_rejected_before_agent(self) -> None:
        with patch("api.index.coach_response") as mocked:
            response = self.client.post("/api/v1/coach", json={"question": " "})
        self.assertEqual(response.status_code, 422)
        mocked.assert_not_called()

    def test_extra_request_fields_are_rejected(self) -> None:
        response = self.client.post(
            "/api/v1/coach",
            json={"question": "Hello", "provider_key": "must-not-be-accepted"},
        )
        self.assertEqual(response.status_code, 422)

    def test_public_sources_include_only_referenced_metadata(self) -> None:
        sources = public_sources(
            {
                "answer": "Technique matters [RAG 1]. Current guidance agrees [WEB 1].",
                "rag_results": [
                    {
                        "title": "Youth Review",
                        "publisher": "Sports Medicine",
                        "publication_year": 2020,
                        "page_number": 19,
                        "evidence_type": "systematic_review",
                        "score": 0.72,
                        "text": "Private long excerpt should not leave the API.",
                    },
                    {
                        "title": "Unused Review",
                        "page_number": 4,
                        "text": "Not cited.",
                    },
                ],
                "web_results": [
                    {
                        "title": "Official guidance",
                        "url": "https://example.org/guidance",
                        "content": "Full search snippet should not leave the API.",
                    }
                ],
            }
        )
        self.assertEqual([item["label"] for item in sources], ["RAG 1", "WEB 1"])
        self.assertNotIn("text", sources[0])
        self.assertNotIn("content", sources[1])

    def test_unreferenced_retrieval_results_are_not_exposed(self) -> None:
        sources = public_sources(
            {
                "answer": "This answer contains no citation marker.",
                "rag_results": [{"title": "A paper", "page_number": 2}],
                "web_results": [{"title": "A page", "url": "https://example.org"}],
            }
        )
        self.assertEqual(sources, [])


if __name__ == "__main__":
    unittest.main()
