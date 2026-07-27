from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from core.knowledge_manager import run_command


class KnowledgeManagerTests(unittest.TestCase):
    def make_workspace(
        self,
        *,
        source_status: str = "pending",
        create_pdf: bool = True,
    ) -> tuple[Path, Path]:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        pdf_root = root / "pdfs"
        pdf_root.mkdir()
        if create_pdf:
            (pdf_root / "source.pdf").write_bytes(b"source")

        approved = source_status == "approved"
        payload = {
            "schema_version": 1,
            "sources": [
                {
                    "source_id": "example-source",
                    "relative_path": "source.pdf",
                    "title": "Example Source",
                    "publisher": (
                        "Example Health Organisation" if approved else "Unknown"
                    ),
                    "publication_year": 2025 if approved else None,
                    "category": "general_fitness",
                    "populations": ["general"],
                    "evidence_type": (
                        "clinical_guideline" if approved else "unreviewed"
                    ),
                    "review_status": source_status,
                    "usage_permission": (
                        "confirmed" if approved else "needs_review"
                    ),
                    "notes": "",
                }
            ],
        }
        registry = root / "knowledge_sources.json"
        registry.write_text(json.dumps(payload), encoding="utf-8")
        return registry, pdf_root

    def test_status_reports_counts_and_policy(self) -> None:
        registry, pdf_root = self.make_workspace()
        code, output = run_command(
            "status", registry_path=registry, pdf_root=pdf_root
        )
        self.assertEqual(code, 0)
        self.assertIn("PDFs found: 1", output)
        self.assertIn("Pending review: 1", output)
        self.assertIn("only approved sources", output)

    def test_list_reports_source_and_indexable_state(self) -> None:
        registry, pdf_root = self.make_workspace()
        code, output = run_command("list", registry_path=registry, pdf_root=pdf_root)
        self.assertEqual(code, 0)
        self.assertIn("example-source", output)
        self.assertIn("indexable=no", output)

    def test_list_marks_approved_source_indexable(self) -> None:
        registry, pdf_root = self.make_workspace(source_status="approved")
        code, output = run_command("list", registry_path=registry, pdf_root=pdf_root)
        self.assertEqual(code, 0)
        self.assertIn("indexable=yes", output)

    def test_validate_returns_valid_for_complete_registry(self) -> None:
        registry, pdf_root = self.make_workspace()
        code, output = run_command(
            "validate", registry_path=registry, pdf_root=pdf_root
        )
        self.assertEqual(code, 0)
        self.assertTrue(output.endswith("VALID"))

    def test_validate_returns_review_needed_for_missing_pdf(self) -> None:
        registry, pdf_root = self.make_workspace(create_pdf=False)
        code, output = run_command(
            "validate", registry_path=registry, pdf_root=pdf_root
        )
        self.assertEqual(code, 1)
        self.assertIn("Missing registered PDFs: 1", output)
        self.assertTrue(output.endswith("REVIEW NEEDED"))

    def test_status_lists_unregistered_pdf_warning(self) -> None:
        registry, pdf_root = self.make_workspace()
        (pdf_root / "extra.pdf").write_bytes(b"extra")
        code, output = run_command(
            "status", registry_path=registry, pdf_root=pdf_root
        )
        self.assertEqual(code, 0)
        self.assertIn("Unregistered PDFs: 1", output)
        self.assertIn("- extra.pdf", output)

    def test_invalid_json_returns_safe_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = root / "knowledge_sources.json"
            registry.write_text("broken", encoding="utf-8")
            pdf_root = root / "pdfs"
            pdf_root.mkdir()
            code, output = run_command(
                "status", registry_path=registry, pdf_root=pdf_root
            )
        self.assertEqual(code, 1)
        self.assertIn("Knowledge registry error", output)
        self.assertNotIn("Traceback", output)

    def test_empty_registry_list_is_clear(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = root / "knowledge_sources.json"
            registry.write_text(
                json.dumps({"schema_version": 1, "sources": []}),
                encoding="utf-8",
            )
            pdf_root = root / "pdfs"
            pdf_root.mkdir()
            code, output = run_command(
                "list", registry_path=registry, pdf_root=pdf_root
            )
        self.assertEqual(code, 0)
        self.assertEqual(output, "No knowledge sources are registered.")


if __name__ == "__main__":
    unittest.main()
