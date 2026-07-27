from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfWriter

from core.research_pack import (
    ResearchPackError,
    format_batch_result,
    install_research_pack_batch,
    load_research_pack,
    parse_research_pack_source,
)


def _make_pdf(path: Path, marker: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    with path.open("wb") as handle:
        writer.write(handle)
    if marker:
        path.write_bytes(path.read_bytes() + ("\n% " + marker).encode("utf-8"))


def _source(source_id: str, relative_path: str, urls: list[str]) -> dict[str, object]:
    return {
        "source_id": source_id,
        "relative_path": relative_path,
        "title": source_id,
        "publisher": "Test publisher",
        "publication_year": 2025,
        "category": "strength",
        "populations": ["adults"],
        "evidence_type": "systematic_review",
        "source_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC123/",
        "download_urls": urls,
        "doi": "",
        "license_name": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "reviewed_by": "Test reviewer",
        "reviewed_at": "2026-07-25",
        "expected_sha256": "",
        "bundled": False,
        "notes": "",
    }


class ResearchPack25ManifestTests(unittest.TestCase):
    def test_pack_contains_25_reviewed_sources(self) -> None:
        pack = load_research_pack()
        self.assertEqual(len(pack.sources), 25)

    def test_pack_contains_books_guidelines_and_research(self) -> None:
        pack = load_research_pack()
        official = [
            source
            for source in pack.sources
            if source.evidence_type in {"clinical_guideline", "government_guidance"}
            or "Scientific Report" in source.title
            or "Evidence Profiles" in source.title
        ]
        reviews = [
            source
            for source in pack.sources
            if source.evidence_type in {"systematic_review", "meta_analysis", "position_stand"}
        ]
        self.assertGreaterEqual(len(official), 5)
        self.assertGreaterEqual(len(reviews), 18)
        categories = {source.category for source in pack.sources}
        self.assertIn("exercise_substitutions", categories)
        self.assertIn("injuries_limitations", categories)

    def test_remote_sources_have_only_allowlisted_https_urls(self) -> None:
        pack = load_research_pack()
        for source in pack.sources:
            if source.bundled:
                continue
            self.assertGreaterEqual(len(source.download_urls), 1)
            for url in source.download_urls:
                self.assertTrue(url.startswith("https://"))

    def test_parser_accepts_fallback_download_urls(self) -> None:
        parsed = parse_research_pack_source(
            _source(
                "fallback-source",
                "strength/fallback.pdf",
                [
                    "https://europepmc.org/articles/PMC123?pdf=render",
                    "https://pmc.ncbi.nlm.nih.gov/articles/PMC123/pdf/",
                ],
            )
        )
        self.assertEqual(len(parsed.download_urls), 2)
        self.assertEqual(parsed.download_url, parsed.download_urls[0])


class ResearchPack25BatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.pdf_root = self.root / "pdfs"
        self.pdf_root.mkdir()
        self.pack_path = self.root / "pack.json"
        self.registry_path = self.root / "registry.json"
        self.registry_path.write_text(
            json.dumps({"schema_version": 1, "sources": []}),
            encoding="utf-8",
        )

    def _write_pack(self) -> None:
        sources = [
            _source(
                "first-source",
                "strength/first.pdf",
                ["https://europepmc.org/articles/PMC111?pdf=render"],
            ),
            _source(
                "second-source",
                "strength/second.pdf",
                ["https://europepmc.org/articles/PMC222?pdf=render"],
            ),
        ]
        self.pack_path.write_text(
            json.dumps({"schema_version": 1, "sources": sources}),
            encoding="utf-8",
        )

    def test_batch_continues_after_one_source_fails(self) -> None:
        self._write_pack()

        def downloader(url: str, destination: Path, timeout: int, max_bytes: int) -> None:
            if "PMC111" in url:
                raise ResearchPackError("temporary network failure")
            _make_pdf(destination, url)

        result = install_research_pack_batch(
            pack_path=self.pack_path,
            registry_path=self.registry_path,
            pdf_root=self.pdf_root,
            downloader=downloader,
        )
        self.assertEqual(result.installed_source_ids, ("second-source",))
        self.assertIn("first-source", result.failed_sources)
        self.assertTrue((self.pdf_root / "strength" / "second.pdf").is_file())

    def test_rerun_skips_ready_sources(self) -> None:
        self._write_pack()

        def downloader(url: str, destination: Path, timeout: int, max_bytes: int) -> None:
            _make_pdf(destination, url)

        first = install_research_pack_batch(
            pack_path=self.pack_path,
            registry_path=self.registry_path,
            pdf_root=self.pdf_root,
            downloader=downloader,
        )
        self.assertEqual(len(first.installed_source_ids), 2)

        def fail_if_called(*args: object) -> None:
            raise AssertionError("ready files should not be downloaded again")

        second = install_research_pack_batch(
            pack_path=self.pack_path,
            registry_path=self.registry_path,
            pdf_root=self.pdf_root,
            downloader=fail_if_called,
        )
        self.assertEqual(second.installed_source_ids, ())
        self.assertEqual(set(second.already_ready_source_ids), {"first-source", "second-source"})

    def test_batch_summary_is_clear(self) -> None:
        self._write_pack()

        def downloader(url: str, destination: Path, timeout: int, max_bytes: int) -> None:
            if "PMC111" in url:
                raise ResearchPackError("failed")
            _make_pdf(destination, url)

        result = install_research_pack_batch(
            pack_path=self.pack_path,
            registry_path=self.registry_path,
            pdf_root=self.pdf_root,
            downloader=downloader,
        )
        rendered = format_batch_result(result)
        self.assertIn("Installed and approved: 1", rendered)
        self.assertIn("Failed: 1", rendered)
        self.assertIn("Rerun the same command", rendered)


if __name__ == "__main__":
    unittest.main()
