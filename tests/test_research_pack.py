from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfWriter

from core.research_pack import (
    ResearchPackError,
    format_status,
    install_research_pack,
    load_research_pack,
    parse_research_pack_source,
    research_pack_status,
    validate_pdf_file,
    verify_research_pack,
)


def make_pdf(path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    with path.open("wb") as handle:
        writer.write(handle)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "source_id": "trusted-source",
        "relative_path": "strength/trusted.pdf",
        "title": "Trusted Source",
        "publisher": "Example Publisher",
        "publication_year": 2025,
        "category": "strength",
        "populations": ["adults"],
        "evidence_type": "systematic_review",
        "source_url": "https://example.org/source",
        "download_url": "https://europepmc.org/articles/PMC123?pdf=render",
        "doi": "10.1000/example",
        "license_name": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "reviewed_by": "Test reviewer",
        "reviewed_at": "2026-07-25",
        "expected_sha256": "",
        "bundled": False,
        "notes": "Reviewed test source.",
    }
    payload.update(overrides)
    return payload


def write_pack(path: Path, sources: list[dict[str, object]]) -> None:
    path.write_text(
        json.dumps({"schema_version": 1, "sources": sources}),
        encoding="utf-8",
    )


def write_registry(path: Path, sources: list[dict[str, object]] | None = None) -> None:
    path.write_text(
        json.dumps({"schema_version": 1, "sources": sources or []}),
        encoding="utf-8",
    )


class ResearchPackParsingTests(unittest.TestCase):
    def test_valid_remote_source_parses(self) -> None:
        source = parse_research_pack_source(source_payload())
        self.assertEqual(source.source_id, "trusted-source")
        self.assertFalse(source.bundled)

    def test_valid_bundled_source_requires_hash(self) -> None:
        source = parse_research_pack_source(
            source_payload(
                bundled=True,
                download_url="",
                expected_sha256="a" * 64,
            )
        )
        self.assertTrue(source.bundled)

    def test_bundled_source_without_hash_is_rejected(self) -> None:
        with self.assertRaisesRegex(ResearchPackError, "require an expected"):
            parse_research_pack_source(
                source_payload(bundled=True, download_url="")
            )

    def test_source_id_must_be_kebab_case(self) -> None:
        with self.assertRaisesRegex(ResearchPackError, "kebab-case"):
            parse_research_pack_source(source_payload(source_id="Bad Source"))

    def test_relative_path_cannot_escape(self) -> None:
        with self.assertRaisesRegex(ResearchPackError, "inside data/pdfs"):
            parse_research_pack_source(source_payload(relative_path="../bad.pdf"))

    def test_relative_path_must_be_pdf(self) -> None:
        with self.assertRaisesRegex(ResearchPackError, "point to a PDF"):
            parse_research_pack_source(source_payload(relative_path="bad.txt"))

    def test_source_url_must_use_https(self) -> None:
        with self.assertRaisesRegex(ResearchPackError, "HTTPS"):
            parse_research_pack_source(source_payload(source_url="http://example.org"))

    def test_download_url_must_use_https(self) -> None:
        with self.assertRaisesRegex(ResearchPackError, "HTTPS"):
            parse_research_pack_source(source_payload(download_url="http://europepmc.org/x"))

    def test_download_host_must_be_allowlisted(self) -> None:
        with self.assertRaisesRegex(ResearchPackError, "allowlisted"):
            parse_research_pack_source(
                source_payload(download_url="https://untrusted.example/file.pdf")
            )

    def test_unapproved_license_is_rejected(self) -> None:
        with self.assertRaisesRegex(ResearchPackError, "licence"):
            parse_research_pack_source(source_payload(license_name="All rights reserved"))

    def test_invalid_expected_hash_is_rejected(self) -> None:
        with self.assertRaisesRegex(ResearchPackError, "expected_sha256"):
            parse_research_pack_source(source_payload(expected_sha256="bad"))

    def test_populations_must_be_nonempty(self) -> None:
        with self.assertRaisesRegex(ResearchPackError, "populations"):
            parse_research_pack_source(source_payload(populations=[]))

    def test_population_values_are_normalized(self) -> None:
        source = parse_research_pack_source(
            source_payload(populations=["Teen Athletes", "teen athletes", "Adults"])
        )
        self.assertEqual(source.populations, ("teen_athletes", "adults"))

    def test_load_rejects_duplicate_ids(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pack.json"
            write_pack(
                path,
                [source_payload(), source_payload(relative_path="other.pdf")],
            )
            with self.assertRaisesRegex(ResearchPackError, "duplicate source IDs"):
                load_research_pack(path)

    def test_load_rejects_duplicate_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pack.json"
            write_pack(
                path,
                [
                    source_payload(),
                    source_payload(source_id="other-source"),
                ],
            )
            with self.assertRaisesRegex(ResearchPackError, "duplicate PDF paths"):
                load_research_pack(path)

    def test_load_rejects_wrong_schema(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pack.json"
            path.write_text(json.dumps({"schema_version": 2, "sources": []}))
            with self.assertRaisesRegex(ResearchPackError, "schema"):
                load_research_pack(path)


class ResearchPackPdfTests(unittest.TestCase):
    def test_valid_pdf_passes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "valid.pdf"
            make_pdf(path)
            validate_pdf_file(path)

    def test_non_pdf_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.pdf"
            path.write_bytes(b"not a pdf" * 20)
            with self.assertRaisesRegex(ResearchPackError, "not a PDF"):
                validate_pdf_file(path)

    def test_tiny_file_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tiny.pdf"
            path.write_bytes(b"%PDF-")
            with self.assertRaisesRegex(ResearchPackError, "size"):
                validate_pdf_file(path)

    def test_oversized_file_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "large.pdf"
            path.write_bytes(b"%PDF-" + b"x" * 200)
            with self.assertRaisesRegex(ResearchPackError, "size"):
                validate_pdf_file(path, max_bytes=100)


class ResearchPackInstallTests(unittest.TestCase):
    def make_workspace(self) -> tuple[Path, Path, Path]:
        root = Path(self.temp.name)
        pdf_root = root / "pdfs"
        pdf_root.mkdir()
        pack_path = root / "research_pack.json"
        registry_path = root / "knowledge_sources.json"
        write_registry(registry_path)
        return pack_path, registry_path, pdf_root

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def test_install_bundled_source_approves_and_pins_hash(self) -> None:
        pack_path, registry_path, pdf_root = self.make_workspace()
        pdf_path = pdf_root / "strength" / "trusted.pdf"
        digest = make_pdf(pdf_path)
        write_pack(
            pack_path,
            [
                source_payload(
                    bundled=True,
                    download_url="",
                    expected_sha256=digest,
                )
            ],
        )

        result = install_research_pack(
            pack_path=pack_path,
            registry_path=registry_path,
            pdf_root=pdf_root,
        )
        self.assertEqual(result.installed_source_ids, ("trusted-source",))
        registry = json.loads(registry_path.read_text())
        entry = registry["sources"][0]
        self.assertEqual(entry["review_status"], "approved")
        self.assertEqual(entry["file_sha256"], digest)
        self.assertEqual(entry["doi"], "10.1000/example")

    def test_install_remote_source_uses_downloader(self) -> None:
        pack_path, registry_path, pdf_root = self.make_workspace()
        write_pack(pack_path, [source_payload()])
        calls: list[str] = []

        def fake_downloader(url: str, destination: Path, timeout: int, max_bytes: int) -> None:
            calls.append(url)
            make_pdf(destination)

        install_research_pack(
            pack_path=pack_path,
            registry_path=registry_path,
            pdf_root=pdf_root,
            downloader=fake_downloader,
        )
        self.assertEqual(len(calls), 1)
        self.assertTrue((pdf_root / "strength" / "trusted.pdf").is_file())

    def test_existing_remote_file_is_not_redownloaded(self) -> None:
        pack_path, registry_path, pdf_root = self.make_workspace()
        write_pack(pack_path, [source_payload()])
        make_pdf(pdf_root / "strength" / "trusted.pdf")

        def fail_downloader(*args: object) -> None:
            raise AssertionError("downloader should not run")

        install_research_pack(
            pack_path=pack_path,
            registry_path=registry_path,
            pdf_root=pdf_root,
            downloader=fail_downloader,
        )

    def test_install_can_select_one_source(self) -> None:
        pack_path, registry_path, pdf_root = self.make_workspace()
        first = source_payload(source_id="first", relative_path="first.pdf")
        second = source_payload(source_id="second", relative_path="second.pdf")
        write_pack(pack_path, [first, second])

        def fake_downloader(url: str, destination: Path, timeout: int, max_bytes: int) -> None:
            make_pdf(destination)

        result = install_research_pack(
            pack_path=pack_path,
            registry_path=registry_path,
            pdf_root=pdf_root,
            source_ids=["second"],
            downloader=fake_downloader,
        )
        self.assertEqual(result.installed_source_ids, ("second",))
        self.assertFalse((pdf_root / "first.pdf").exists())
        self.assertTrue((pdf_root / "second.pdf").exists())

    def test_unknown_selected_source_is_rejected(self) -> None:
        pack_path, registry_path, pdf_root = self.make_workspace()
        write_pack(pack_path, [source_payload()])
        with self.assertRaisesRegex(ResearchPackError, "Unknown"):
            install_research_pack(
                pack_path=pack_path,
                registry_path=registry_path,
                pdf_root=pdf_root,
                source_ids=["missing"],
            )

    def test_missing_bundled_source_is_rejected(self) -> None:
        pack_path, registry_path, pdf_root = self.make_workspace()
        write_pack(
            pack_path,
            [source_payload(bundled=True, download_url="", expected_sha256="a" * 64)],
        )
        with self.assertRaisesRegex(ResearchPackError, "Bundled research PDF is missing"):
            install_research_pack(
                pack_path=pack_path,
                registry_path=registry_path,
                pdf_root=pdf_root,
            )

    def test_bundled_hash_mismatch_is_rejected(self) -> None:
        pack_path, registry_path, pdf_root = self.make_workspace()
        make_pdf(pdf_root / "strength" / "trusted.pdf")
        write_pack(
            pack_path,
            [source_payload(bundled=True, download_url="", expected_sha256="a" * 64)],
        )
        with self.assertRaisesRegex(ResearchPackError, "hash mismatch"):
            install_research_pack(
                pack_path=pack_path,
                registry_path=registry_path,
                pdf_root=pdf_root,
            )

    def test_download_failure_preserves_registry_and_target(self) -> None:
        pack_path, registry_path, pdf_root = self.make_workspace()
        write_pack(pack_path, [source_payload()])
        before = registry_path.read_text()

        def failing_downloader(*args: object) -> None:
            raise ResearchPackError("network failed")

        with self.assertRaisesRegex(ResearchPackError, "network failed"):
            install_research_pack(
                pack_path=pack_path,
                registry_path=registry_path,
                pdf_root=pdf_root,
                downloader=failing_downloader,
            )
        self.assertEqual(registry_path.read_text(), before)
        self.assertFalse((pdf_root / "strength" / "trusted.pdf").exists())

    def test_invalid_download_preserves_registry(self) -> None:
        pack_path, registry_path, pdf_root = self.make_workspace()
        write_pack(pack_path, [source_payload()])
        before = registry_path.read_text()

        def invalid_downloader(url: str, destination: Path, timeout: int, max_bytes: int) -> None:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(b"not a pdf" * 20)

        with self.assertRaisesRegex(ResearchPackError, "not a PDF"):
            install_research_pack(
                pack_path=pack_path,
                registry_path=registry_path,
                pdf_root=pdf_root,
                downloader=invalid_downloader,
            )
        self.assertEqual(registry_path.read_text(), before)

    def test_install_replaces_same_source_registry_entry(self) -> None:
        pack_path, registry_path, pdf_root = self.make_workspace()
        digest = make_pdf(pdf_root / "strength" / "trusted.pdf")
        write_pack(
            pack_path,
            [source_payload(bundled=True, download_url="", expected_sha256=digest)],
        )
        write_registry(
            registry_path,
            [
                {
                    "source_id": "trusted-source",
                    "relative_path": "old.pdf",
                    "title": "Old",
                }
            ],
        )
        install_research_pack(
            pack_path=pack_path,
            registry_path=registry_path,
            pdf_root=pdf_root,
        )
        registry = json.loads(registry_path.read_text())
        self.assertEqual(len(registry["sources"]), 1)
        self.assertEqual(registry["sources"][0]["title"], "Trusted Source")


class ResearchPackStatusTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.pdf_root = self.root / "pdfs"
        self.pdf_root.mkdir()
        self.pack_path = self.root / "pack.json"
        self.registry_path = self.root / "registry.json"

    def test_status_reports_not_installed(self) -> None:
        write_pack(self.pack_path, [source_payload()])
        write_registry(self.registry_path)
        status = research_pack_status(
            pack_path=self.pack_path,
            registry_path=self.registry_path,
            pdf_root=self.pdf_root,
        )
        self.assertEqual(status.installed_count, 0)
        self.assertIn("NOT INSTALLED", format_status(status))

    def test_status_reports_ready(self) -> None:
        digest = make_pdf(self.pdf_root / "strength" / "trusted.pdf")
        write_pack(
            self.pack_path,
            [source_payload(bundled=True, download_url="", expected_sha256=digest)],
        )
        write_registry(
            self.registry_path,
            [
                {
                    "source_id": "trusted-source",
                    "relative_path": "strength/trusted.pdf",
                    "title": "Trusted Source",
                    "publisher": "Example Publisher",
                    "publication_year": 2025,
                    "category": "strength",
                    "populations": ["adults"],
                    "evidence_type": "systematic_review",
                    "review_status": "approved",
                    "usage_permission": "confirmed",
                    "file_sha256": digest,
                    "notes": "",
                }
            ],
        )
        status = research_pack_status(
            pack_path=self.pack_path,
            registry_path=self.registry_path,
            pdf_root=self.pdf_root,
        )
        self.assertEqual(status.ready_count, 1)
        self.assertIn("READY", format_status(status))

    def test_status_detects_hash_mismatch(self) -> None:
        digest = make_pdf(self.pdf_root / "strength" / "trusted.pdf")
        write_pack(self.pack_path, [source_payload()])
        write_registry(
            self.registry_path,
            [
                {
                    "source_id": "trusted-source",
                    "relative_path": "strength/trusted.pdf",
                    "review_status": "approved",
                    "usage_permission": "confirmed",
                    "file_sha256": "a" * 64,
                }
            ],
        )
        status = research_pack_status(
            pack_path=self.pack_path,
            registry_path=self.registry_path,
            pdf_root=self.pdf_root,
        )
        self.assertNotEqual(digest, "a" * 64)
        self.assertIn("HASH MISMATCH", format_status(status))

    def test_verify_passes_when_no_installed_source_has_problem(self) -> None:
        write_pack(self.pack_path, [source_payload()])
        write_registry(self.registry_path)
        passed, output = verify_research_pack(
            pack_path=self.pack_path,
            registry_path=self.registry_path,
            pdf_root=self.pdf_root,
        )
        self.assertTrue(passed)
        self.assertTrue(output.endswith("VERIFY: PASS"))

    def test_verify_fails_for_installed_unapproved_source(self) -> None:
        make_pdf(self.pdf_root / "strength" / "trusted.pdf")
        write_pack(self.pack_path, [source_payload()])
        write_registry(self.registry_path)
        passed, output = verify_research_pack(
            pack_path=self.pack_path,
            registry_path=self.registry_path,
            pdf_root=self.pdf_root,
        )
        self.assertFalse(passed)
        self.assertTrue(output.endswith("VERIFY: REVIEW NEEDED"))


if __name__ == "__main__":
    unittest.main()
