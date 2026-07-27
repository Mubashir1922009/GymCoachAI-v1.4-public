from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

from config.settings import KNOWLEDGE_REGISTRY_PATH, PDF_DIR
from core.knowledge_sources import (
    KnowledgeRegistryError,
    RegistryAudit,
    audit_knowledge_registry,
)


def format_status(audit: RegistryAudit) -> str:
    lines = ["GymCoachAI knowledge source status"]
    lines.append(f"PDFs found: {len(audit.discovered_pdfs)}")
    lines.append(f"Registry entries: {len(audit.registry.sources)}")
    lines.append(f"Approved for indexing: {audit.approved_count}")
    lines.append(f"Pending review: {audit.pending_count}")
    lines.append(f"Rejected or retired: {audit.rejected_or_retired_count}")
    lines.append(f"Unregistered PDFs: {len(audit.unregistered_pdfs)}")
    lines.append(f"Missing registered PDFs: {len(audit.missing_registered_pdfs)}")
    lines.append(f"Duplicate file groups: {len(audit.duplicate_groups)}")
    lines.append(f"Reviewed file hash mismatches: {len(audit.hash_mismatch_sources)}")
    lines.append(
        "Registry validation: PASS"
        if audit.structurally_valid
        else "Registry validation: REVIEW NEEDED"
    )
    lines.append("Indexing policy: only approved sources are eligible.")
    return "\n".join(lines)


def format_source_list(audit: RegistryAudit) -> str:
    if not audit.registry.sources:
        return "No knowledge sources are registered."

    lines = ["Registered knowledge sources"]
    for source in audit.registry.sources:
        indexable = "yes" if source.approved_for_indexing else "no"
        lines.append(
            f"- {source.source_id}: {source.review_status}; "
            f"category={source.category}; indexable={indexable}; "
            f"file={source.relative_path}"
        )
    return "\n".join(lines)


def format_warnings(audit: RegistryAudit) -> str:
    lines: list[str] = []
    if audit.unregistered_pdfs:
        lines.append("Unregistered PDFs:")
        lines.extend(f"- {path}" for path in audit.unregistered_pdfs)
    if audit.missing_registered_pdfs:
        lines.append("Missing registered PDFs:")
        lines.extend(f"- {path}" for path in audit.missing_registered_pdfs)
    if audit.duplicate_groups:
        lines.append("Duplicate PDF groups:")
        for group in audit.duplicate_groups:
            lines.append("- " + ", ".join(group))
    if audit.hash_mismatch_sources:
        lines.append("Reviewed PDF hash mismatches:")
        lines.extend(f"- {source_id}" for source_id in audit.hash_mismatch_sources)
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Inspect GymCoachAI's local PDF source registry."
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="status",
        choices=("status", "list", "validate"),
    )
    parser.add_argument(
        "--registry",
        type=Path,
        default=KNOWLEDGE_REGISTRY_PATH,
        help="Path to the source registry JSON file.",
    )
    parser.add_argument(
        "--pdf-root",
        type=Path,
        default=PDF_DIR,
        help="Root folder containing local research PDFs.",
    )
    return parser


def run_command(
    command: str,
    *,
    registry_path: Path = KNOWLEDGE_REGISTRY_PATH,
    pdf_root: Path = PDF_DIR,
) -> tuple[int, str]:
    try:
        audit = audit_knowledge_registry(
            registry_path=registry_path,
            pdf_root=pdf_root,
        )
    except KnowledgeRegistryError as exc:
        return 1, f"Knowledge registry error: {exc}"

    if command == "list":
        return 0, format_source_list(audit)

    status = format_status(audit)
    warnings = format_warnings(audit)
    output = status if not warnings else f"{status}\n\n{warnings}"

    if command == "validate":
        final = "VALID" if audit.structurally_valid else "REVIEW NEEDED"
        output = f"{output}\n{final}"
        return (0 if audit.structurally_valid else 1), output

    return 0, output


def main(argv: Sequence[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    exit_code, output = run_command(
        args.command,
        registry_path=args.registry,
        pdf_root=args.pdf_root,
    )
    print(output)
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
