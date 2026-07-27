from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from config import settings
from core.runtime import (
    build_runtime_status,
    directory_is_writable,
    format_runtime_status,
)


class EnvironmentConfigurationTests(unittest.TestCase):
    def test_environment_flag_accepts_common_true_values(self) -> None:
        for value in ("1", "true", "YES", "on", "enabled"):
            with self.subTest(value=value):
                self.assertTrue(
                    settings.environment_flag(
                        "FLAG",
                        environ={"FLAG": value},
                    )
                )

    def test_environment_flag_accepts_common_false_values(self) -> None:
        for value in ("0", "false", "NO", "off", "disabled"):
            with self.subTest(value=value):
                self.assertFalse(
                    settings.environment_flag(
                        "FLAG",
                        default=True,
                        environ={"FLAG": value},
                    )
                )

    def test_environment_flag_uses_default_for_unknown_value(self) -> None:
        self.assertTrue(
            settings.environment_flag(
                "FLAG",
                default=True,
                environ={"FLAG": "maybe"},
            )
        )

    def test_dotenv_can_be_explicitly_disabled(self) -> None:
        loader = Mock()

        loaded = settings.load_environment_file(
            environ={"PYTHON_DOTENV_DISABLED": "1"},
            loader=loader,
        )

        self.assertFalse(loaded)
        loader.assert_not_called()

    def test_dotenv_never_overrides_process_environment(self) -> None:
        loader = Mock()

        loaded = settings.load_environment_file(
            environ={"PYTHON_DOTENV_DISABLED": "0"},
            loader=loader,
        )

        self.assertTrue(loaded)
        loader.assert_called_once_with(
            dotenv_path=settings.ENV_FILE,
            override=False,
        )

    def test_secret_configuration_rejects_empty_and_placeholder_values(self) -> None:
        for value in (
            "",
            "   ",
            "change-me",
            "YOUR_API_KEY",
            "<paste-key-here>",
        ):
            with self.subTest(value=value):
                self.assertFalse(settings.secret_is_configured(value))

    def test_secret_configuration_accepts_non_placeholder_value(self) -> None:
        self.assertTrue(settings.secret_is_configured("configured-value"))

    def test_public_configuration_contains_booleans_not_keys(self) -> None:
        public = settings.get_runtime_configuration()
        serialized = repr(public)

        self.assertIsInstance(public.openrouter_configured, bool)
        self.assertIsInstance(public.tavily_configured, bool)
        self.assertNotIn("OPENROUTER_API_KEY", serialized)
        self.assertNotIn("TAVILY_API_KEY", serialized)


class RuntimeStatusTests(unittest.TestCase):
    def test_runtime_status_detects_local_resources(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            data_dir = root / "data"
            pdf_dir = data_dir / "pdfs"
            vector_dir = root / "vector_db"
            data_dir.mkdir()
            pdf_dir.mkdir()
            vector_dir.mkdir()
            (pdf_dir / "study.pdf").write_bytes(b"pdf")
            (pdf_dir / "ignore.txt").write_text("text", encoding="utf-8")
            (vector_dir / "chroma.sqlite3").write_bytes(b"db")

            status = build_runtime_status(
                database_path=data_dir / "gymcoach.db",
                vector_db_dir=vector_dir,
                pdf_dir=pdf_dir,
            )

            self.assertTrue(status.local_storage_ready)
            self.assertTrue(status.research_database_ready)
            self.assertEqual(status.research_document_count, 1)

    def test_empty_vector_directory_is_not_reported_as_built(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            data_dir = root / "data"
            pdf_dir = data_dir / "pdfs"
            vector_dir = root / "vector_db"
            data_dir.mkdir()
            pdf_dir.mkdir()
            vector_dir.mkdir()

            status = build_runtime_status(
                database_path=data_dir / "gymcoach.db",
                vector_db_dir=vector_dir,
                pdf_dir=pdf_dir,
            )

            self.assertFalse(status.research_database_ready)
            self.assertEqual(status.research_document_count, 0)

    def test_missing_storage_directory_is_not_ready(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            missing = Path(temporary_directory) / "missing"
            self.assertFalse(directory_is_writable(missing))

    def test_public_status_dictionary_contains_no_secret_fields(self) -> None:
        status = build_runtime_status()
        public = status.to_public_dict()

        self.assertNotIn("api_key", " ".join(public.keys()).casefold())
        self.assertNotIn("secret", " ".join(public.keys()).casefold())

    def test_formatted_status_is_safe_and_readable(self) -> None:
        status = build_runtime_status()
        rendered = format_runtime_status(status)

        self.assertIn("startup check", rendered)
        self.assertIn("Local storage:", rendered)
        self.assertIn("AI coach:", rendered)
        self.assertIn("Web research:", rendered)
        self.assertNotIn(settings.OPENROUTER_API_KEY, rendered) if settings.OPENROUTER_API_KEY else None
        self.assertNotIn(settings.TAVILY_API_KEY, rendered) if settings.TAVILY_API_KEY else None


if __name__ == "__main__":
    unittest.main()
