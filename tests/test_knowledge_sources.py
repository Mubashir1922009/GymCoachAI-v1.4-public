from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from core.knowledge_sources import (
    KnowledgeRegistryError,
    approved_source_paths,
    audit_knowledge_registry,
    discover_pdf_paths,
    load_knowledge_registry,
    parse_knowledge_source,
    sha256_file,
)


def valid_source(**overrides: object) -> dict[str, object]:
    source: dict[str, object] = {
        "source_id": "trusted-strength-guideline",
        "relative_path": "strength/guideline.pdf",
        "title": "Trusted Strength Guideline",
        "publisher": "Example Health Organisation",
        "publication_year": 2025,
        "category": "strength",
        "populations": ["adults", "beginners"],
        "evidence_type": "clinical_guideline",
        "review_status": "approved",
        "usage_permission": "confirmed",
        "notes": "Reviewed for local use.",
    }
    source.update(overrides)
    return source


class KnowledgeSourceParsingTests(unittest.TestCase):
    def test_valid_approved_source_is_indexable(self) -> None:
        source = parse_knowledge_source(valid_source())
        self.assertTrue(source.approved_for_indexing)
        self.assertEqual(source.category, "strength")
        self.assertEqual(source.populations, ("adults", "beginners"))

    def test_pending_source_is_not_indexable(self) -> None:
        source = parse_knowledge_source(
            valid_source(
                review_status="pending",
                evidence_type="unreviewed",
                usage_permission="needs_review",
                publication_year=None,
                publisher="Unknown — review required",
            )
        )
        self.assertFalse(source.approved_for_indexing)

    def test_source_id_requires_kebab_case(self) -> None:
        with self.assertRaisesRegex(KnowledgeRegistryError, "kebab-case"):
            parse_knowledge_source(valid_source(source_id="Bad Source ID"))

    def test_relative_path_rejects_parent_escape(self) -> None:
        with self.assertRaisesRegex(KnowledgeRegistryError, "inside data/pdfs"):
            parse_knowledge_source(valid_source(relative_path="../secret.pdf"))

    def test_relative_path_rejects_absolute_path(self) -> None:
        with self.assertRaisesRegex(KnowledgeRegistryError, "inside data/pdfs"):
            parse_knowledge_source(valid_source(relative_path="C:/secret.pdf"))

    def test_relative_path_requires_pdf(self) -> None:
        with self.assertRaisesRegex(KnowledgeRegistryError, "PDF"):
            parse_knowledge_source(valid_source(relative_path="strength/source.txt"))

    def test_unknown_category_is_rejected(self) -> None:
        with self.assertRaisesRegex(KnowledgeRegistryError, "category"):
            parse_knowledge_source(valid_source(category="influencer_tips"))

    def test_unknown_evidence_type_is_rejected(self) -> None:
        with self.assertRaisesRegex(KnowledgeRegistryError, "evidence_type"):
            parse_knowledge_source(valid_source(evidence_type="blog_post"))

    def test_unknown_review_status_is_rejected(self) -> None:
        with self.assertRaisesRegex(KnowledgeRegistryError, "review_status"):
            parse_knowledge_source(valid_source(review_status="trusted"))

    def test_unknown_usage_permission_is_rejected(self) -> None:
        with self.assertRaisesRegex(KnowledgeRegistryError, "usage_permission"):
            parse_knowledge_source(valid_source(usage_permission="probably"))

    def test_populations_must_be_nonempty_list(self) -> None:
        with self.assertRaisesRegex(KnowledgeRegistryError, "populations"):
            parse_knowledge_source(valid_source(populations=[]))

    def test_population_values_are_normalized_and_deduplicated(self) -> None:
        source = parse_knowledge_source(
            valid_source(populations=["Teen Athletes", "teen athletes", "Beginners"])
        )
        self.assertEqual(source.populations, ("teen_athletes", "beginners"))

    def test_publication_year_rejects_boolean(self) -> None:
        with self.assertRaisesRegex(KnowledgeRegistryError, "publication_year"):
            parse_knowledge_source(valid_source(publication_year=True))

    def test_publication_year_rejects_old_year(self) -> None:
        with self.assertRaisesRegex(KnowledgeRegistryError, "accepted range"):
            parse_knowledge_source(valid_source(publication_year=1899))

    def test_approved_source_requires_reviewed_evidence(self) -> None:
        with self.assertRaisesRegex(KnowledgeRegistryError, "cannot be unreviewed"):
            parse_knowledge_source(valid_source(evidence_type="unreviewed"))

    def test_approved_source_requires_confirmed_permission(self) -> None:
        with self.assertRaisesRegex(KnowledgeRegistryError, "confirmed"):
            parse_knowledge_source(valid_source(usage_permission="needs_review"))

    def test_approved_source_requires_year(self) -> None:
        with self.assertRaisesRegex(KnowledgeRegistryError, "publication year"):
            parse_knowledge_source(valid_source(publication_year=None))

    def test_approved_source_requires_known_publisher(self) -> None:
        with self.assertRaisesRegex(KnowledgeRegistryError, "known publisher"):
            parse_knowledge_source(valid_source(publisher="Unknown source"))

    def test_resolve_path_stays_inside_pdf_root(self) -> None:
        source = parse_knowledge_source(valid_source())
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            resolved = source.resolve_path(root)
            self.assertEqual(resolved, (root / "strength/guideline.pdf").resolve())


class KnowledgeRegistryTests(unittest.TestCase):
    def write_registry(self, root: Path, sources: list[dict[str, object]]) -> Path:
        path = root / "knowledge_sources.json"
        path.write_text(
            json.dumps({"schema_version": 1, "sources": sources}),
            encoding="utf-8",
        )
        return path

    def test_load_registry_accepts_valid_json(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self.write_registry(Path(directory), [valid_source()])
            registry = load_knowledge_registry(path)
            self.assertEqual(registry.schema_version, 1)
            self.assertEqual(len(registry.approved_sources), 1)

    def test_load_registry_rejects_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(KnowledgeRegistryError, "not found"):
                load_knowledge_registry(Path(directory) / "missing.json")

    def test_load_registry_rejects_invalid_json(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "knowledge_sources.json"
            path.write_text("{not-json", encoding="utf-8")
            with self.assertRaisesRegex(KnowledgeRegistryError, "UTF-8 JSON"):
                load_knowledge_registry(path)

    def test_load_registry_rejects_wrong_schema_version(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "knowledge_sources.json"
            path.write_text(
                json.dumps({"schema_version": 2, "sources": []}),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(KnowledgeRegistryError, "schema_version"):
                load_knowledge_registry(path)

    def test_load_registry_rejects_duplicate_source_ids(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self.write_registry(
                Path(directory),
                [valid_source(), valid_source(relative_path="strength/other.pdf")],
            )
            with self.assertRaisesRegex(KnowledgeRegistryError, "duplicate source_id"):
                load_knowledge_registry(path)

    def test_load_registry_rejects_duplicate_paths_case_insensitively(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self.write_registry(
                Path(directory),
                [
                    valid_source(),
                    valid_source(
                        source_id="other-source",
                        relative_path="STRENGTH/GUIDELINE.PDF",
                    ),
                ],
            )
            with self.assertRaisesRegex(KnowledgeRegistryError, "same PDF path"):
                load_knowledge_registry(path)

    def test_discover_pdf_paths_is_recursive_and_sorted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "strength").mkdir()
            (root / "strength" / "b.pdf").write_bytes(b"b")
            (root / "a.pdf").write_bytes(b"a")
            (root / "ignore.txt").write_text("x", encoding="utf-8")
            self.assertEqual(discover_pdf_paths(root), ("a.pdf", "strength/b.pdf"))

    def test_sha256_file_is_stable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "source.pdf"
            path.write_bytes(b"same content")
            self.assertEqual(sha256_file(path), sha256_file(path))

    def test_audit_reports_unregistered_and_missing_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pdf_root = root / "pdfs"
            pdf_root.mkdir()
            (pdf_root / "extra.pdf").write_bytes(b"extra")
            registry_path = self.write_registry(root, [valid_source()])

            audit = audit_knowledge_registry(
                registry_path=registry_path,
                pdf_root=pdf_root,
            )
            self.assertEqual(audit.unregistered_pdfs, ("extra.pdf",))
            self.assertEqual(
                audit.missing_registered_pdfs, ("strength/guideline.pdf",)
            )
            self.assertFalse(audit.structurally_valid)

    def test_audit_detects_duplicate_pdf_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pdf_root = root / "pdfs"
            (pdf_root / "strength").mkdir(parents=True)
            (pdf_root / "strength" / "guideline.pdf").write_bytes(b"duplicate")
            (pdf_root / "copy.pdf").write_bytes(b"duplicate")
            registry_path = self.write_registry(root, [valid_source()])

            audit = audit_knowledge_registry(
                registry_path=registry_path,
                pdf_root=pdf_root,
            )
            self.assertEqual(len(audit.duplicate_groups), 1)
            self.assertIn("copy.pdf", audit.duplicate_groups[0])
            self.assertFalse(audit.structurally_valid)

    def test_approved_source_paths_returns_existing_approved_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pdf_root = root / "pdfs"
            path = pdf_root / "strength" / "guideline.pdf"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"approved")
            registry_path = self.write_registry(root, [valid_source()])

            approved = approved_source_paths(
                registry_path=registry_path,
                pdf_root=pdf_root,
            )
            self.assertEqual(len(approved), 1)
            self.assertEqual(approved[0][1], path.resolve())

    def test_approved_source_paths_rejects_missing_approved_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pdf_root = root / "pdfs"
            pdf_root.mkdir()
            registry_path = self.write_registry(root, [valid_source()])

            with self.assertRaisesRegex(KnowledgeRegistryError, "missing"):
                approved_source_paths(
                    registry_path=registry_path,
                    pdf_root=pdf_root,
                )


if __name__ == "__main__":
    unittest.main()
