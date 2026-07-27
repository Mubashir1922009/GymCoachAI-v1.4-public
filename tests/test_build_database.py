from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

import build_database
from core.knowledge_index import KnowledgeIndexBuildResult, KnowledgeIndexManifest
from core.knowledge_ingestion import PreparedKnowledgeIndex


class BuildDatabaseTests(unittest.TestCase):
    def prepared(self, chunks: int = 0) -> PreparedKnowledgeIndex:
        return PreparedKnowledgeIndex(chunks=(), reports=(), fingerprint="a" * 64)

    def test_format_preparation_reports_empty_policy(self) -> None:
        output = build_database.format_preparation(self.prepared())
        self.assertIn("Approved sources prepared: 0", output)
        self.assertIn("trusted index will be empty", output)

    def test_dry_run_does_not_load_chroma_resources(self) -> None:
        with (
            patch.object(build_database, "prepare_knowledge_index", return_value=self.prepared()),
            patch("builtins.print"),
            patch("core.resources.get_chroma_client") as get_client,
        ):
            count = build_database.build_knowledge_database(dry_run=True)
        self.assertEqual(count, 0)
        get_client.assert_not_called()

    def test_build_uses_injected_resources(self) -> None:
        manifest = KnowledgeIndexManifest(
            schema_version=1,
            active_collection="gym_knowledge_build_test_123",
            built_at="2026-07-25T00:00:00+00:00",
            source_count=0,
            chunk_count=0,
            fingerprint="a" * 64,
        )
        with (
            patch.object(build_database, "prepare_knowledge_index", return_value=self.prepared()),
            patch.object(
                build_database,
                "build_trusted_index",
                return_value=KnowledgeIndexBuildResult(manifest=manifest, previous_collection=None),
            ) as build_index,
            patch("builtins.print"),
        ):
            count = build_database.build_knowledge_database(
                client="client",
                embedding_function="embedding",
            )
        self.assertEqual(count, 0)
        build_index.assert_called_once()
        self.assertEqual(build_index.call_args.kwargs["client"], "client")

    def test_parser_defaults_to_real_build(self) -> None:
        args = build_database.build_parser().parse_args([])
        self.assertFalse(args.dry_run)

    def test_parser_accepts_dry_run(self) -> None:
        args = build_database.build_parser().parse_args(["--dry-run"])
        self.assertTrue(args.dry_run)


if __name__ == "__main__":
    unittest.main()
