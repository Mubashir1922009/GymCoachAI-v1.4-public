from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from config.settings import APP_VERSION, PROJECT_ROOT
from core.release_check import (
    format_release_report,
    run_release_checks,
    scan_for_embedded_secrets,
)
from core.research_pack import RESEARCH_PACK_USER_AGENT


class ReleaseReadinessTests(unittest.TestCase):
    def test_application_version_is_stable_semver(self) -> None:
        self.assertEqual(APP_VERSION, "1.4.1")

    def test_research_downloader_identifies_current_version(self) -> None:
        self.assertIn(f"GymCoachAI/{APP_VERSION}", RESEARCH_PACK_USER_AGENT)
        self.assertNotIn("GymCoachAI/1.1", RESEARCH_PACK_USER_AGENT)

    def test_current_project_passes_release_checks(self) -> None:
        report = run_release_checks(PROJECT_ROOT)

        self.assertTrue(
            report.ready,
            msg=format_release_report(report),
        )
        self.assertEqual(report.failed_count, 0)

    def test_formatted_report_has_summary_and_no_secret_values(self) -> None:
        report = run_release_checks(PROJECT_ROOT)
        rendered = format_release_report(report)

        self.assertIn("release readiness", rendered)
        self.assertIn("Release checks:", rendered)
        self.assertTrue(rendered.endswith("READY"))
        self.assertNotIn("OPENROUTER_API_KEY=", rendered)
        self.assertNotIn("TAVILY_API_KEY=", rendered)

    def test_required_release_documents_exist(self) -> None:
        for relative_path in (
            "README.md",
            "CHANGELOG.md",
            "SECURITY.md",
            "docs/RELEASE_CHECKLIST.md",
        ):
            self.assertTrue((PROJECT_ROOT / relative_path).is_file())

    def test_current_source_has_no_likely_embedded_secrets(self) -> None:
        self.assertEqual(scan_for_embedded_secrets(PROJECT_ROOT), ())

    def test_secret_scan_detects_openrouter_key_shape_without_returning_value(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source_dir = root / "core"
            source_dir.mkdir(parents=True)
            secret = "sk-or-v1-" + "abcdefghijklmnopqrstuvwxyz123456"
            (source_dir / "bad.py").write_text(
                f'KEY = "{secret}"\n',
                encoding="utf-8",
            )

            findings = scan_for_embedded_secrets(root)

        self.assertEqual(findings, ("core/bad.py",))
        self.assertNotIn(secret, repr(findings))

    def test_secret_scan_detects_tavily_key_shape(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source_dir = root / "tools"
            source_dir.mkdir(parents=True)
            fake_tavily_key = "tvly-" + "abcdefghijklmnopqrstuvwxyz123456"
            (source_dir / "bad.py").write_text(
                f'KEY = "{fake_tavily_key}"\n',
                encoding="utf-8",
            )

            findings = scan_for_embedded_secrets(root)

        self.assertEqual(findings, ("tools/bad.py",))

    def test_secret_scan_skips_tests_and_env_template(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            tests_dir = root / "tests"
            tests_dir.mkdir(parents=True)
            fake_openrouter_key = "sk-or-v1-" + "abcdefghijklmnopqrstuvwxyz123456"
            (tests_dir / "test_fake.py").write_text(
                f'FAKE = "{fake_openrouter_key}"\n',
                encoding="utf-8",
            )
            (root / ".env.example").write_text(
                "OPENROUTER_API_KEY=\n",
                encoding="utf-8",
            )

            findings = scan_for_embedded_secrets(root)

        self.assertEqual(findings, ())

    def test_missing_project_files_make_report_not_ready(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / ".gitignore").write_text(".env\n", encoding="utf-8")
            (root / "requirements.txt").write_text(
                "streamlit\n",
                encoding="utf-8",
            )

            report = run_release_checks(root)

        self.assertFalse(report.ready)
        self.assertGreater(report.failed_count, 0)
        self.assertIn("Missing:", format_release_report(report))

    def test_changelog_mentions_major_release_features(self) -> None:
        changelog = (PROJECT_ROOT / "CHANGELOG.md").read_text(
            encoding="utf-8"
        )

        self.assertIn("## 1.1.0", changelog)
        self.assertIn("25-source", changelog.casefold())
        self.assertIn("trusted-only retrieval", changelog.casefold())
        self.assertIn("20-case", changelog.casefold())
        self.assertIn("## 1.0.0", changelog)

    def test_security_document_covers_secrets_and_local_data(self) -> None:
        security = (PROJECT_ROOT / "SECURITY.md").read_text(
            encoding="utf-8"
        ).casefold()

        self.assertIn(".env", security)
        self.assertIn("gymcoach.db", security)
        self.assertIn("rotate", security)

    def test_release_checklist_contains_test_and_tag_commands(self) -> None:
        checklist = (
            PROJECT_ROOT / "docs" / "RELEASE_CHECKLIST.md"
        ).read_text(encoding="utf-8")

        self.assertIn("unittest discover", checklist)
        self.assertIn("-m core.release_check", checklist)
        self.assertIn("git tag -a v1.4.1", checklist)
        self.assertIn("npm run typecheck", checklist)

    def test_gitignore_protects_private_runtime_paths(self) -> None:
        gitignore = (PROJECT_ROOT / ".gitignore").read_text(
            encoding="utf-8"
        )

        for entry in (
            ".env",
            ".venv/",
            "data/*.db",
            "data/pdfs/**/*.pdf",
            "vector_db/",
            "evaluation_reports/",
            "logs/",
        ):
            self.assertIn(entry, gitignore)


if __name__ == "__main__":
    unittest.main()
