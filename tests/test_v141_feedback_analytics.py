from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


class V141FeedbackAnalyticsTests(unittest.TestCase):
    def read(self, relative: str) -> str:
        return (WEB / relative).read_text(encoding="utf-8")

    def test_feedback_route_is_same_origin_bounded_and_server_proxied(self) -> None:
        route = self.read("app/api/feedback/route.ts")
        self.assertIn('contentType.startsWith("application/json")', route)
        self.assertIn("MAX_BODY_BYTES", route)
        self.assertIn("Cross-origin feedback is not accepted", route)
        self.assertIn("MAX_SUBMISSIONS_PER_WINDOW", route)
        self.assertIn("FORMSPREE_TIMEOUT_MS", route)
        self.assertIn("process.env.FORMSPREE_FORM_ID", route)
        self.assertIn("allowedInputKeys", route)
        self.assertIn('typeof rawRating === "number"', route)
        self.assertIn("https://formspree.io/f/", route)
        self.assertNotIn("NEXT_PUBLIC_FORMSPREE", route)

    def test_feedback_payload_contains_only_deliberate_fields(self) -> None:
        route = self.read("app/api/feedback/route.ts")
        contracts = self.read("lib/feedback-contracts.ts")
        for field in ("rating", "category", "comment", "display_name", "allow_public_review"):
            self.assertIn(field, route + contracts)
        for forbidden in (
            "chat_history",
            "ai_answer",
            "body_measurements",
            "health_information",
            "email_address",
        ):
            self.assertNotIn(forbidden, route)

    def test_feedback_ui_has_rating_categories_limits_and_clear_states(self) -> None:
        panel = self.read("components/feedback-panel.tsx")
        self.assertIn("1,000", panel)
        self.assertIn("maxLength={60}", panel)
        self.assertIn("General feedback", self.read("lib/feedback-contracts.ts"))
        self.assertIn("Bug report", self.read("lib/feedback-contracts.ts"))
        self.assertIn("Feature request", self.read("lib/feedback-contracts.ts"))
        self.assertIn("Coaching quality", self.read("lib/feedback-contracts.ts"))
        self.assertIn("your feedback was sent for private review", self.read("app/api/feedback/route.ts"))
        self.assertIn("Feedback could not be", panel)
        self.assertIn("Nothing is published automatically", panel)
        self.assertIn("allow_public_review", panel)

    def test_public_reviews_are_empty_and_manually_moderated(self) -> None:
        reviews = json.loads(self.read("data/approved_reviews.json"))
        validator = self.read("lib/reviews.ts")
        panel = self.read("components/feedback-panel.tsx")
        moderation = (ROOT / "docs" / "FEEDBACK_MODERATION.md").read_text(encoding="utf-8")
        self.assertEqual(reviews, [])
        self.assertIn("allowedKeys", validator)
        self.assertIn("htmlLike", validator)
        self.assertIn("No community reviews yet", panel)
        self.assertIn("never publishes a submission automatically", moderation)
        self.assertIn("allow_public_review", moderation)
        self.assertNotIn("fake testimonial", panel.casefold())

    def test_analytics_is_allowlisted_property_free_and_failure_safe(self) -> None:
        analytics = self.read("lib/analytics.ts")
        expected_events = (
            "homepage_viewed",
            "onboarding_started",
            "onboarding_completed",
            "dashboard_viewed",
            "coach_question_submitted",
            "coach_answer_succeeded",
            "coach_answer_failed",
            "evidence_panel_opened",
            "feedback_form_opened",
            "feedback_submitted",
        )
        for event in expected_events:
            self.assertIn(event, analytics)
        self.assertIn("allowedEvents", analytics)
        self.assertIn("window.umami?.track(eventName)", analytics)
        self.assertNotIn("identify", analytics)
        self.assertNotIn("eventProperties", analytics)

    def test_umami_configuration_respects_privacy_controls(self) -> None:
        layout = self.read("app/layout.tsx")
        config = self.read("next.config.ts")
        env = self.read(".env.example")
        for setting in (
            'data-auto-track="false"',
            'data-do-not-track="true"',
            'data-exclude-search="true"',
            'data-exclude-hash="true"',
        ):
            self.assertIn(setting, layout)
        self.assertIn("NEXT_PUBLIC_UMAMI_WEBSITE_ID", env)
        self.assertIn("NEXT_PUBLIC_UMAMI_SCRIPT_URL", env)
        self.assertIn("umamiOrigin", config)

    def test_privacy_page_lists_events_and_excludes_sensitive_payloads(self) -> None:
        privacy = self.read("app/privacy/page.tsx")
        self.assertIn("feedback form sends only", privacy)
        self.assertIn("properties are sent", privacy)
        self.assertIn("chat text", privacy)
        self.assertIn("body measurements", privacy)
        self.assertIn("respects Do", privacy)
        self.assertIn("Not Track", privacy)
        self.assertIn("never published automatically", privacy)

    def test_lightweight_requirements_exclude_heavy_rag_packages(self) -> None:
        requirements = (ROOT / "requirements-vercel.txt").read_text(encoding="utf-8").casefold()
        root_requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8").casefold()
        local_requirements = (ROOT / "requirements-local.txt").read_text(encoding="utf-8").casefold()
        for forbidden in ("torch", "transformers", "sentence-transformers", "chromadb"):
            self.assertNotIn(forbidden, requirements)
            self.assertNotIn(forbidden, root_requirements)
        self.assertIn("onnxruntime", requirements)
        self.assertIn("numpy", requirements)
        self.assertEqual(root_requirements, requirements)
        self.assertIn("sentence-transformers", local_requirements)
        self.assertIn("chromadb", local_requirements)

    def test_vercel_backend_uses_only_lightweight_dependencies_and_assets(self) -> None:
        config = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
        function = config["functions"]["api/index.py"]
        install = config["installCommand"]
        ignored = (ROOT / ".vercelignore").read_text(encoding="utf-8")

        self.assertIn("requirements.txt", install)
        self.assertIn("data/lightweight_rag/**", function["includeFiles"])
        self.assertIn("models/all-MiniLM-L6-v2-onnx/**", function["includeFiles"])
        self.assertNotIn("requirements.txt", function["excludeFiles"])
        self.assertNotIn("\nrequirements.txt\n", f"\n{ignored}\n")
        self.assertIn("vector_db/", ignored)
        self.assertTrue((ROOT / "api" / "index.py").exists())
        self.assertFalse((ROOT / "api" / "main.py").exists())
        self.assertEqual(
            config["rewrites"],
            [{"source": "/api/v1/:path*", "destination": "/api/index"}],
        )

    def test_v141_identity_is_consistent(self) -> None:
        package = json.loads(self.read("package.json"))
        settings = (ROOT / "config" / "settings.py").read_text(encoding="utf-8")
        landing = self.read("app/page.tsx")
        self.assertEqual(package["version"], "1.4.1")
        self.assertIn('APP_VERSION = "1.4.1"', settings)
        self.assertIn("GymCoachAI v1.4.1", landing)


if __name__ == "__main__":
    unittest.main()
