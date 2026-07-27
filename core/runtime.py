from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from config.settings import (
    DATABASE_PATH,
    PDF_DIR,
    VECTOR_DB_DIR,
    get_runtime_configuration,
)


@dataclass(frozen=True, slots=True)
class RuntimeStatus:
    """A credential-free startup status snapshot."""

    app_name: str
    app_version: str
    local_storage_ready: bool
    openrouter_configured: bool
    tavily_configured: bool
    research_database_ready: bool
    research_document_count: int

    def to_public_dict(self) -> dict[str, Any]:
        """Return only safe values suitable for a terminal or UI."""

        return asdict(self)


def directory_is_writable(path: Path) -> bool:
    """Check whether an existing directory is writable without creating data."""

    try:
        return path.is_dir() and os.access(path, os.W_OK)
    except OSError:
        return False


def build_runtime_status(
    *,
    database_path: Path = DATABASE_PATH,
    vector_db_dir: Path = VECTOR_DB_DIR,
    pdf_dir: Path = PDF_DIR,
) -> RuntimeStatus:
    """Build startup diagnostics without initializing AI models or clients."""

    configuration = get_runtime_configuration()
    database_parent = database_path.parent

    try:
        research_document_count = sum(
            1 for item in pdf_dir.glob("*.pdf") if item.is_file()
        )
    except OSError:
        research_document_count = 0

    try:
        research_database_ready = (
            vector_db_dir.is_dir()
            and any(vector_db_dir.iterdir())
        )
    except OSError:
        research_database_ready = False

    return RuntimeStatus(
        app_name=configuration.app_name,
        app_version=configuration.app_version,
        local_storage_ready=directory_is_writable(database_parent),
        openrouter_configured=configuration.openrouter_configured,
        tavily_configured=configuration.tavily_configured,
        research_database_ready=research_database_ready,
        research_document_count=research_document_count,
    )


def format_runtime_status(status: RuntimeStatus) -> str:
    """Format a small secret-free terminal report."""

    def service_label(value: bool) -> str:
        return "ready" if value else "not configured"

    storage_label = (
        "ready" if status.local_storage_ready else "check permissions"
    )
    research_label = (
        "ready" if status.research_database_ready else "not built"
    )

    return "\n".join(
        (
            f"{status.app_name} {status.app_version} startup check",
            f"Local storage: {storage_label}",
            f"AI coach: {service_label(status.openrouter_configured)}",
            f"Web research: {service_label(status.tavily_configured)}",
            f"Local research database: {research_label}",
            f"Research PDFs found: {status.research_document_count}",
        )
    )


def main() -> None:
    print(format_runtime_status(build_runtime_status()))


if __name__ == "__main__":
    main()
