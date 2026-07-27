from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

from config.settings import KNOWLEDGE_REGISTRY_PATH, PDF_DIR
from core.knowledge_index import build_trusted_index
from core.knowledge_ingestion import (
    KnowledgeIngestionError,
    PreparedKnowledgeIndex,
    prepare_knowledge_index,
)
from core.knowledge_sources import KnowledgeRegistryError


def format_preparation(prepared: PreparedKnowledgeIndex) -> str:
    lines = ["GymCoachAI trusted knowledge preparation"]
    lines.append(f"Approved sources prepared: {prepared.source_count}")
    lines.append(f"Chunks prepared: {prepared.chunk_count}")
    for report in prepared.reports:
        lines.append(
            f"- {report.source_id}: pages={report.extracted_pages}/{report.total_pages}; "
            f"chunks={report.chunk_count}; skipped={len(report.skipped_pages)}"
        )
    if prepared.source_count == 0:
        lines.append("No approved PDFs are eligible; the trusted index will be empty.")
    return "\n".join(lines)


def build_knowledge_database(
    *,
    registry_path: Path = KNOWLEDGE_REGISTRY_PATH,
    pdf_root: Path = PDF_DIR,
    dry_run: bool = False,
    client: object | None = None,
    embedding_function: object | None = None,
) -> int:
    """Prepare approved sources and safely activate a fresh trusted index."""

    prepared = prepare_knowledge_index(
        registry_path=registry_path,
        pdf_root=pdf_root,
    )
    print(format_preparation(prepared))

    if dry_run:
        print("DRY RUN: ChromaDB was not changed.")
        return prepared.chunk_count

    if client is None or embedding_function is None:
        from core.resources import get_chroma_client, get_embedding_function

        client = client or get_chroma_client()
        embedding_function = embedding_function or get_embedding_function()

    result = build_trusted_index(
        prepared,
        client=client,
        embedding_function=embedding_function,
    )
    print(f"Active collection: {result.manifest.active_collection}")
    print(f"Trusted sources indexed: {result.manifest.source_count}")
    print(f"Chunks stored: {result.manifest.chunk_count}")
    print("INDEX READY")
    return result.manifest.chunk_count


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build GymCoachAI's approved, page-aware research index."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Extract and chunk approved PDFs without changing ChromaDB.",
    )
    parser.add_argument(
        "--registry",
        type=Path,
        default=KNOWLEDGE_REGISTRY_PATH,
    )
    parser.add_argument(
        "--pdf-root",
        type=Path,
        default=PDF_DIR,
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    try:
        build_knowledge_database(
            registry_path=args.registry,
            pdf_root=args.pdf_root,
            dry_run=args.dry_run,
        )
    except (KnowledgeRegistryError, KnowledgeIngestionError, OSError) as exc:
        print(f"Knowledge build error: {exc}")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
