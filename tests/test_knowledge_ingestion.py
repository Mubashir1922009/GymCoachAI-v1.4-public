from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from core.knowledge_ingestion import (
    KnowledgeIngestionError,
    clean_pdf_text,
    extract_pdf_pages,
    prepare_knowledge_index,
    prepare_source,
    split_page_text,
)
from core.knowledge_sources import KnowledgeSource


class FakePage:
    def __init__(self, text: str | None = None, *, error: bool = False) -> None:
        self.text = text
        self.error = error

    def extract_text(self) -> str | None:
        if self.error:
            raise RuntimeError("bad page")
        return self.text


class FakeReader:
    def __init__(
        self,
        pages: list[FakePage],
        *,
        encrypted: bool = False,
        decrypt_result: int = 1,
    ) -> None:
        self.pages = pages
        self.is_encrypted = encrypted
        self.decrypt_result = decrypt_result

    def decrypt(self, _password: str) -> int:
        return self.decrypt_result


def approved_source(relative_path: str = "strength/source.pdf") -> KnowledgeSource:
    return KnowledgeSource(
        source_id="trusted-strength-source",
        relative_path=relative_path,
        title="Trusted Strength Guidance",
        publisher="Example Health Organisation",
        publication_year=2025,
        category="strength",
        populations=("general", "beginners"),
        evidence_type="clinical_guideline",
        review_status="approved",
        usage_permission="confirmed",
        notes="",
    )


def pending_source(relative_path: str = "source.pdf") -> dict[str, object]:
    return {
        "source_id": "pending-source",
        "relative_path": relative_path,
        "title": "Pending Source",
        "publisher": "Unknown — review required",
        "publication_year": None,
        "category": "general_fitness",
        "populations": ["general"],
        "evidence_type": "unreviewed",
        "review_status": "pending",
        "usage_permission": "needs_review",
        "notes": "",
    }


def approved_registry_source(relative_path: str = "strength/source.pdf") -> dict[str, object]:
    return {
        "source_id": "trusted-strength-source",
        "relative_path": relative_path,
        "title": "Trusted Strength Guidance",
        "publisher": "Example Health Organisation",
        "publication_year": 2025,
        "category": "strength",
        "populations": ["general", "beginners"],
        "evidence_type": "clinical_guideline",
        "review_status": "approved",
        "usage_permission": "confirmed",
        "notes": "",
    }


class PdfTextCleaningTests(unittest.TestCase):
    def test_blank_text_cleans_to_empty(self) -> None:
        self.assertEqual(clean_pdf_text(None), "")

    def test_normalizes_line_endings_and_spaces(self) -> None:
        self.assertEqual(clean_pdf_text(" A   B\r\nC\t D "), "A B\nC D")

    def test_removes_soft_hyphens(self) -> None:
        self.assertEqual(clean_pdf_text("train\u00ading"), "training")

    def test_joins_hyphenated_line_breaks(self) -> None:
        self.assertEqual(clean_pdf_text("progres-\nsion"), "progression")

    def test_limits_excess_blank_lines(self) -> None:
        self.assertEqual(clean_pdf_text("one\n\n\n\nthree"), "one\n\nthree")


class PdfExtractionTests(unittest.TestCase):
    def make_pdf(self) -> tuple[tempfile.TemporaryDirectory[str], Path]:
        temp = tempfile.TemporaryDirectory()
        path = Path(temp.name) / "source.pdf"
        path.write_bytes(b"%PDF-fake")
        return temp, path

    def test_missing_pdf_is_rejected(self) -> None:
        with self.assertRaisesRegex(KnowledgeIngestionError, "missing"):
            extract_pdf_pages(Path("missing.pdf"), reader_factory=lambda _p: None)

    def test_non_pdf_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "source.txt"
            path.write_text("text")
            with self.assertRaisesRegex(KnowledgeIngestionError, "Expected a PDF"):
                extract_pdf_pages(path, reader_factory=lambda _p: None)

    def test_reader_failure_is_wrapped(self) -> None:
        temp, path = self.make_pdf()
        self.addCleanup(temp.cleanup)
        with self.assertRaisesRegex(KnowledgeIngestionError, "Could not open"):
            extract_pdf_pages(
                path,
                reader_factory=lambda _p: (_ for _ in ()).throw(RuntimeError()),
            )

    def test_encrypted_pdf_without_empty_password_is_rejected(self) -> None:
        temp, path = self.make_pdf()
        self.addCleanup(temp.cleanup)
        reader = FakeReader([], encrypted=True, decrypt_result=0)
        with self.assertRaisesRegex(KnowledgeIngestionError, "encrypted"):
            extract_pdf_pages(path, reader_factory=lambda _p: reader)

    def test_extracts_pages_with_original_page_numbers(self) -> None:
        temp, path = self.make_pdf()
        self.addCleanup(temp.cleanup)
        reader = FakeReader(
            [FakePage("short"), FakePage("A" * 100), FakePage("B" * 120)]
        )
        result = extract_pdf_pages(
            path,
            reader_factory=lambda _p: reader,
            min_page_chars=80,
        )
        self.assertEqual(result.total_pages, 3)
        self.assertEqual([page.page_number for page in result.pages], [2, 3])
        self.assertEqual(result.skipped_pages, (1,))

    def test_page_extraction_error_is_reported_and_skipped(self) -> None:
        temp, path = self.make_pdf()
        self.addCleanup(temp.cleanup)
        reader = FakeReader([FakePage(error=True), FakePage("A" * 100)])
        result = extract_pdf_pages(
            path,
            reader_factory=lambda _p: reader,
            min_page_chars=20,
        )
        self.assertEqual(result.skipped_pages, (1,))
        self.assertIn("could not be extracted", result.warnings[0])

    def test_minimum_page_chars_must_be_positive(self) -> None:
        temp, path = self.make_pdf()
        self.addCleanup(temp.cleanup)
        with self.assertRaises(ValueError):
            extract_pdf_pages(
                path,
                reader_factory=lambda _p: FakeReader([]),
                min_page_chars=0,
            )


class PageChunkingTests(unittest.TestCase):
    def test_blank_page_has_no_chunks(self) -> None:
        self.assertEqual(split_page_text("   "), ())

    def test_short_page_stays_one_chunk(self) -> None:
        text = "A useful paragraph " * 20
        self.assertEqual(split_page_text(text, chunk_size=500, chunk_overlap=50), (text.strip(),))

    def test_long_page_splits_with_size_limit(self) -> None:
        text = "Sentence about progressive training. " * 80
        chunks = split_page_text(text, chunk_size=400, chunk_overlap=80)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 400 for chunk in chunks))

    def test_chunks_overlap(self) -> None:
        text = " ".join(f"word{i}" for i in range(300))
        chunks = split_page_text(text, chunk_size=300, chunk_overlap=80)
        first_words = set(chunks[0].split()[-15:])
        second_words = set(chunks[1].split()[:20])
        self.assertTrue(first_words & second_words)

    def test_chunking_is_deterministic(self) -> None:
        text = "Repeatable sentence. " * 100
        first = split_page_text(text, chunk_size=350, chunk_overlap=50)
        second = split_page_text(text, chunk_size=350, chunk_overlap=50)
        self.assertEqual(first, second)

    def test_rejects_tiny_chunk_size(self) -> None:
        with self.assertRaises(ValueError):
            split_page_text("text", chunk_size=100, chunk_overlap=10)

    def test_rejects_negative_overlap(self) -> None:
        with self.assertRaises(ValueError):
            split_page_text("text", chunk_size=200, chunk_overlap=-1)

    def test_rejects_overlap_equal_to_chunk(self) -> None:
        with self.assertRaises(ValueError):
            split_page_text("text", chunk_size=200, chunk_overlap=200)


class SourcePreparationTests(unittest.TestCase):
    def make_pdf(self) -> tuple[tempfile.TemporaryDirectory[str], Path]:
        temp = tempfile.TemporaryDirectory()
        path = Path(temp.name) / "source.pdf"
        path.write_bytes(b"trusted pdf bytes")
        return temp, path

    def test_unapproved_source_is_rejected(self) -> None:
        temp, path = self.make_pdf()
        self.addCleanup(temp.cleanup)
        source = approved_source()
        source = KnowledgeSource(
            source_id=source.source_id,
            relative_path=source.relative_path,
            title=source.title,
            publisher=source.publisher,
            publication_year=source.publication_year,
            category=source.category,
            populations=source.populations,
            evidence_type=source.evidence_type,
            review_status="pending",
            usage_permission="confirmed",
        )
        with self.assertRaisesRegex(KnowledgeIngestionError, "not approved"):
            prepare_source(source, path, reader_factory=lambda _p: FakeReader([]))

    def test_source_chunks_keep_page_and_registry_metadata(self) -> None:
        temp, path = self.make_pdf()
        self.addCleanup(temp.cleanup)
        reader = FakeReader([FakePage("Training evidence. " * 80)])
        chunks, report = prepare_source(
            approved_source(),
            path,
            reader_factory=lambda _p: reader,
            min_page_chars=20,
            chunk_size=300,
            chunk_overlap=50,
        )
        self.assertGreater(len(chunks), 1)
        metadata = chunks[0].metadata
        self.assertEqual(metadata["source_id"], "trusted-strength-source")
        self.assertEqual(metadata["page_number"], 1)
        self.assertEqual(metadata["publication_year"], 2025)
        self.assertEqual(metadata["populations"], "general|beginners")
        self.assertTrue(metadata["trusted_source"])
        self.assertEqual(report.chunk_count, len(chunks))

    def test_chunk_ids_are_stable(self) -> None:
        temp, path = self.make_pdf()
        self.addCleanup(temp.cleanup)
        factory = lambda _p: FakeReader([FakePage("Evidence sentence. " * 60)])
        first, _ = prepare_source(
            approved_source(), path, reader_factory=factory, min_page_chars=20
        )
        second, _ = prepare_source(
            approved_source(), path, reader_factory=factory, min_page_chars=20
        )
        self.assertEqual([item.chunk_id for item in first], [item.chunk_id for item in second])

    def test_no_usable_text_is_rejected(self) -> None:
        temp, path = self.make_pdf()
        self.addCleanup(temp.cleanup)
        with self.assertRaisesRegex(KnowledgeIngestionError, "no usable text"):
            prepare_source(
                approved_source(),
                path,
                reader_factory=lambda _p: FakeReader([FakePage("tiny")]),
                min_page_chars=80,
            )


class FullPreparationTests(unittest.TestCase):
    def write_registry(self, root: Path, sources: list[dict[str, object]]) -> Path:
        path = root / "knowledge_sources.json"
        path.write_text(json.dumps({"schema_version": 1, "sources": sources}), encoding="utf-8")
        return path

    def test_pending_sources_are_not_read(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pdf_root = root / "pdfs"
            pdf_root.mkdir()
            (pdf_root / "source.pdf").write_bytes(b"pending")
            registry = self.write_registry(root, [pending_source()])
            calls: list[Path] = []
            prepared = prepare_knowledge_index(
                registry_path=registry,
                pdf_root=pdf_root,
                reader_factory=lambda path: calls.append(path),
            )
        self.assertEqual(prepared.source_count, 0)
        self.assertEqual(prepared.chunk_count, 0)
        self.assertEqual(calls, [])
        self.assertEqual(len(prepared.fingerprint), 64)

    def test_approved_source_is_prepared(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pdf_root = root / "pdfs"
            pdf_path = pdf_root / "strength" / "source.pdf"
            pdf_path.parent.mkdir(parents=True)
            pdf_path.write_bytes(b"approved")
            registry = self.write_registry(root, [approved_registry_source()])
            prepared = prepare_knowledge_index(
                registry_path=registry,
                pdf_root=pdf_root,
                reader_factory=lambda _path: FakeReader([FakePage("Evidence. " * 80)]),
                min_page_chars=20,
                chunk_size=300,
                chunk_overlap=50,
            )
        self.assertEqual(prepared.source_count, 1)
        self.assertGreater(prepared.chunk_count, 0)
        self.assertEqual(prepared.reports[0].source_id, "trusted-strength-source")

    def test_invalid_registry_structure_blocks_preparation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pdf_root = root / "pdfs"
            pdf_root.mkdir()
            registry = self.write_registry(root, [approved_registry_source()])
            with self.assertRaisesRegex(Exception, "validation"):
                prepare_knowledge_index(registry_path=registry, pdf_root=pdf_root)


if __name__ == "__main__":
    unittest.main()
