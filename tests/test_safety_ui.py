from __future__ import annotations

import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class SafetyUiWiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = (
            PROJECT_ROOT / "app" / "streamlit_app.py"
        ).read_text(encoding="utf-8")

    def test_chat_input_enforces_local_question_limit(self) -> None:
        self.assertIn(
            "from core.safety import MAX_QUESTION_CHARS",
            self.source,
        )
        self.assertIn("max_chars=MAX_QUESTION_CHARS", self.source)

    def test_answer_metadata_contains_safety_level(self) -> None:
        self.assertIn(
            '"safety_level": result.get("safety_level", "standard")',
            self.source,
        )
        self.assertIn('info_col_4.metric("Safety"', self.source)

    def test_ui_keeps_raw_exception_rendering_disabled(self) -> None:
        self.assertNotIn("st.exception(", self.source)
        self.assertIn("The coach request failed safely.", self.source)

    def test_chat_uses_central_agent_boundary(self) -> None:
        self.assertIn("result = run_agent(", self.source)
        self.assertEqual(self.source.count("st.chat_input("), 1)


if __name__ == "__main__":
    unittest.main()
