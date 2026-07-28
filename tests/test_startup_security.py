from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from core import router


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class OfflineRouterFallbackTests(unittest.TestCase):
    def test_simple_question_falls_back_to_direct(self) -> None:
        self.assertEqual(
            router.fallback_route("How much rest between sets?"),
            "direct",
        )

    def test_current_question_falls_back_to_web(self) -> None:
        self.assertEqual(
            router.fallback_route("What is the latest creatine research?"),
            "web",
        )

    def test_uploaded_document_question_falls_back_to_rag(self) -> None:
        self.assertEqual(
            router.fallback_route("What does my uploaded PDF say?"),
            "rag",
        )

    def test_current_uploaded_document_comparison_uses_both(self) -> None:
        self.assertEqual(
            router.fallback_route(
                "Compare my uploaded research with current evidence."
            ),
            "both",
        )

    def test_ai_router_failure_uses_deterministic_fallback(self) -> None:
        private_marker = "PRIVATE_ROUTER_RESPONSE"

        with (
            patch.object(
                router,
                "_ask_llm_json",
                side_effect=RuntimeError(private_marker),
            ),
            self.assertLogs("core.router", level="WARNING") as captured,
        ):
            route = router.decide_route("Hello coach")

        self.assertEqual(route, "direct")
        self.assertNotIn(private_marker, " ".join(captured.output))


class SourceSecurityTests(unittest.TestCase):
    def test_streamlit_app_does_not_render_raw_exceptions(self) -> None:
        source = (
            PROJECT_ROOT / "app" / "streamlit_app.py"
        ).read_text(encoding="utf-8")

        self.assertNotIn("st.exception(", source)
        self.assertIn("System status", source)
        self.assertIn("never displays API keys", source)

    def test_secret_files_are_ignored(self) -> None:
        source = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")

        self.assertIn(".env", source)
        self.assertIn(".streamlit/secrets.toml", source)

    def test_requirements_file_is_utf8_without_null_bytes(self) -> None:
        for name in ("requirements.txt", "requirements-local.txt"):
            raw = (PROJECT_ROOT / name).read_bytes()
            self.assertNotIn(b"\x00", raw)
            raw.decode("utf-8")


if __name__ == "__main__":
    unittest.main()
