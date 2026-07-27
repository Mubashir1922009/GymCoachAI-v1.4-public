from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Iterable

from config.settings import KNOWLEDGE_REGISTRY_PATH, PDF_DIR


REGISTRY_SCHEMA_VERSION = 1

SOURCE_CATEGORIES = frozenset(
    {
        "general_fitness",
        "strength",
        "hypertrophy",
        "cardio",
        "recovery_sleep",
        "nutrition_general",
        "beginner_safety",
        "teen_training",
        "exercise_substitutions",
        "injuries_limitations",
    }
)

EVIDENCE_TYPES = frozenset(
    {
        "clinical_guideline",
        "systematic_review",
        "meta_analysis",
        "position_stand",
        "randomized_trial",
        "observational_study",
        "government_guidance",
        "textbook_reference",
        "unreviewed",
    }
)

REVIEW_STATUSES = frozenset({"approved", "pending", "rejected", "retired"})
USAGE_PERMISSIONS = frozenset({"confirmed", "needs_review", "restricted"})

_SOURCE_ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_HTTPS_URL_PATTERN = re.compile(r"^https://[^\s]+$")


class KnowledgeRegistryError(ValueError):
    """Raised when the knowledge-source registry cannot be trusted."""


@dataclass(frozen=True, slots=True)
class KnowledgeSource:
    source_id: str
    relative_path: str
    title: str
    publisher: str
    publication_year: int | None
    category: str
    populations: tuple[str, ...]
    evidence_type: str
    review_status: str
    usage_permission: str
    source_url: str = ""
    doi: str = ""
    license_name: str = ""
    license_url: str = ""
    file_sha256: str = ""
    reviewed_by: str = ""
    reviewed_at: str = ""
    notes: str = ""

    @property
    def approved_for_indexing(self) -> bool:
        return (
            self.review_status == "approved"
            and self.usage_permission == "confirmed"
            and self.evidence_type != "unreviewed"
        )

    def resolve_path(self, pdf_root: Path = PDF_DIR) -> Path:
        root = pdf_root.resolve()
        candidate = (root / self.relative_path).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise KnowledgeRegistryError(
                f"Source {self.source_id!r} points outside data/pdfs."
            ) from exc
        return candidate


@dataclass(frozen=True, slots=True)
class KnowledgeRegistry:
    schema_version: int
    sources: tuple[KnowledgeSource, ...]

    @property
    def approved_sources(self) -> tuple[KnowledgeSource, ...]:
        return tuple(source for source in self.sources if source.approved_for_indexing)


@dataclass(frozen=True, slots=True)
class RegistryAudit:
    registry: KnowledgeRegistry
    discovered_pdfs: tuple[str, ...]
    unregistered_pdfs: tuple[str, ...]
    missing_registered_pdfs: tuple[str, ...]
    duplicate_groups: tuple[tuple[str, ...], ...]
    hash_mismatch_sources: tuple[str, ...] = ()

    @property
    def approved_count(self) -> int:
        return len(self.registry.approved_sources)

    @property
    def pending_count(self) -> int:
        return sum(
            1 for source in self.registry.sources if source.review_status == "pending"
        )

    @property
    def rejected_or_retired_count(self) -> int:
        return sum(
            1
            for source in self.registry.sources
            if source.review_status in {"rejected", "retired"}
        )

    @property
    def structurally_valid(self) -> bool:
        return (
            not self.missing_registered_pdfs
            and not self.duplicate_groups
            and not self.hash_mismatch_sources
        )


def _require_text(raw: dict[str, Any], field: str, source_label: str) -> str:
    value = raw.get(field)
    cleaned = str(value or "").strip()
    if not cleaned:
        raise KnowledgeRegistryError(
            f"{source_label}: field {field!r} must be non-empty text."
        )
    return cleaned



def _optional_text(raw: dict[str, Any], field: str) -> str:
    return str(raw.get(field) or "").strip()


def _validate_optional_https_url(value: str, source_label: str, field: str) -> str:
    if value and not _HTTPS_URL_PATTERN.fullmatch(value):
        raise KnowledgeRegistryError(
            f"{source_label}: {field} must be an HTTPS URL or blank."
        )
    return value


def _validate_optional_sha256(value: str, source_label: str) -> str:
    cleaned = value.casefold()
    if cleaned and not _SHA256_PATTERN.fullmatch(cleaned):
        raise KnowledgeRegistryError(
            f"{source_label}: file_sha256 must be a 64-character SHA-256 hash or blank."
        )
    return cleaned

def _validate_relative_pdf_path(value: str, source_label: str) -> str:
    path = Path(value)
    windows_absolute = bool(re.match(r"^[A-Za-z]:[\\/]", value))
    network_absolute = value.startswith(("\\", "//"))
    if path.is_absolute() or windows_absolute or network_absolute or ".." in path.parts:
        raise KnowledgeRegistryError(
            f"{source_label}: relative_path must stay inside data/pdfs."
        )
    if path.suffix.casefold() != ".pdf":
        raise KnowledgeRegistryError(
            f"{source_label}: relative_path must point to a PDF file."
        )
    return path.as_posix()


def _validate_publication_year(value: Any, source_label: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise KnowledgeRegistryError(
            f"{source_label}: publication_year must be an integer or null."
        )
    if value < 1900 or value > date.today().year + 1:
        raise KnowledgeRegistryError(
            f"{source_label}: publication_year is outside the accepted range."
        )
    return value


def _validate_choice(
    value: Any,
    *,
    field: str,
    allowed: frozenset[str],
    source_label: str,
) -> str:
    cleaned = str(value or "").strip().casefold()
    if cleaned not in allowed:
        choices = ", ".join(sorted(allowed))
        raise KnowledgeRegistryError(
            f"{source_label}: {field} must be one of: {choices}."
        )
    return cleaned


def _parse_populations(value: Any, source_label: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise KnowledgeRegistryError(
            f"{source_label}: populations must be a non-empty list of text values."
        )

    populations: list[str] = []
    for item in value:
        cleaned = str(item or "").strip().casefold().replace(" ", "_")
        if not cleaned:
            raise KnowledgeRegistryError(
                f"{source_label}: populations cannot contain blank values."
            )
        populations.append(cleaned)

    return tuple(dict.fromkeys(populations))


def parse_knowledge_source(raw: Any) -> KnowledgeSource:
    if not isinstance(raw, dict):
        raise KnowledgeRegistryError("Each source entry must be a JSON object.")

    source_id = _require_text(raw, "source_id", "source").casefold()
    source_label = f"source {source_id!r}"
    if not _SOURCE_ID_PATTERN.fullmatch(source_id):
        raise KnowledgeRegistryError(
            f"{source_label}: source_id must use lowercase kebab-case."
        )

    source = KnowledgeSource(
        source_id=source_id,
        relative_path=_validate_relative_pdf_path(
            _require_text(raw, "relative_path", source_label), source_label
        ),
        title=_require_text(raw, "title", source_label),
        publisher=_require_text(raw, "publisher", source_label),
        publication_year=_validate_publication_year(
            raw.get("publication_year"), source_label
        ),
        category=_validate_choice(
            raw.get("category"),
            field="category",
            allowed=SOURCE_CATEGORIES,
            source_label=source_label,
        ),
        populations=_parse_populations(raw.get("populations"), source_label),
        evidence_type=_validate_choice(
            raw.get("evidence_type"),
            field="evidence_type",
            allowed=EVIDENCE_TYPES,
            source_label=source_label,
        ),
        review_status=_validate_choice(
            raw.get("review_status"),
            field="review_status",
            allowed=REVIEW_STATUSES,
            source_label=source_label,
        ),
        usage_permission=_validate_choice(
            raw.get("usage_permission"),
            field="usage_permission",
            allowed=USAGE_PERMISSIONS,
            source_label=source_label,
        ),
        source_url=_validate_optional_https_url(
            _optional_text(raw, "source_url"), source_label, "source_url"
        ),
        doi=_optional_text(raw, "doi"),
        license_name=_optional_text(raw, "license_name"),
        license_url=_validate_optional_https_url(
            _optional_text(raw, "license_url"), source_label, "license_url"
        ),
        file_sha256=_validate_optional_sha256(
            _optional_text(raw, "file_sha256"), source_label
        ),
        reviewed_by=_optional_text(raw, "reviewed_by"),
        reviewed_at=_optional_text(raw, "reviewed_at"),
        notes=str(raw.get("notes") or "").strip(),
    )

    if source.review_status == "approved":
        if source.evidence_type == "unreviewed":
            raise KnowledgeRegistryError(
                f"{source_label}: approved sources cannot be unreviewed."
            )
        if source.usage_permission != "confirmed":
            raise KnowledgeRegistryError(
                f"{source_label}: approved sources require confirmed usage permission."
            )
        if source.publication_year is None:
            raise KnowledgeRegistryError(
                f"{source_label}: approved sources require a publication year."
            )
        if source.publisher.casefold().startswith("unknown"):
            raise KnowledgeRegistryError(
                f"{source_label}: approved sources require a known publisher."
            )

    return source


def load_knowledge_registry(
    registry_path: Path = KNOWLEDGE_REGISTRY_PATH,
) -> KnowledgeRegistry:
    try:
        payload = json.loads(registry_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise KnowledgeRegistryError(
            f"Knowledge registry not found: {registry_path}"
        ) from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise KnowledgeRegistryError(
            f"Knowledge registry is not valid UTF-8 JSON: {registry_path}"
        ) from exc

    if not isinstance(payload, dict):
        raise KnowledgeRegistryError("Knowledge registry root must be a JSON object.")

    schema_version = payload.get("schema_version")
    if schema_version != REGISTRY_SCHEMA_VERSION:
        raise KnowledgeRegistryError(
            f"Unsupported knowledge registry schema_version: {schema_version!r}."
        )

    raw_sources = payload.get("sources")
    if not isinstance(raw_sources, list):
        raise KnowledgeRegistryError("Knowledge registry sources must be a list.")

    sources = tuple(parse_knowledge_source(raw) for raw in raw_sources)
    source_ids = [source.source_id for source in sources]
    relative_paths = [source.relative_path.casefold() for source in sources]

    if len(source_ids) != len(set(source_ids)):
        raise KnowledgeRegistryError("Knowledge registry contains duplicate source_id values.")
    if len(relative_paths) != len(set(relative_paths)):
        raise KnowledgeRegistryError(
            "Knowledge registry contains the same PDF path more than once."
        )

    return KnowledgeRegistry(schema_version=schema_version, sources=sources)


def discover_pdf_paths(pdf_root: Path = PDF_DIR) -> tuple[str, ...]:
    if not pdf_root.is_dir():
        return ()
    return tuple(
        sorted(
            path.relative_to(pdf_root).as_posix()
            for path in pdf_root.rglob("*.pdf")
            if path.is_file()
        )
    )


def sha256_file(path: Path, *, block_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(block_size):
            digest.update(block)
    return digest.hexdigest()


def _find_duplicate_groups(paths: Iterable[Path]) -> tuple[tuple[str, ...], ...]:
    by_digest: dict[str, list[str]] = {}
    for path in paths:
        digest = sha256_file(path)
        by_digest.setdefault(digest, []).append(path.as_posix())

    groups = [tuple(sorted(group)) for group in by_digest.values() if len(group) > 1]
    return tuple(sorted(groups))


def audit_knowledge_registry(
    *,
    registry_path: Path = KNOWLEDGE_REGISTRY_PATH,
    pdf_root: Path = PDF_DIR,
) -> RegistryAudit:
    registry = load_knowledge_registry(registry_path)
    discovered = discover_pdf_paths(pdf_root)
    discovered_set = {path.casefold() for path in discovered}
    registered_set = {source.relative_path.casefold() for source in registry.sources}

    unregistered = tuple(
        path for path in discovered if path.casefold() not in registered_set
    )
    missing = tuple(
        source.relative_path
        for source in registry.sources
        if source.relative_path.casefold() not in discovered_set
    )

    existing_paths = [
        pdf_root / relative_path
        for relative_path in discovered
        if (pdf_root / relative_path).is_file()
    ]
    raw_duplicate_groups = _find_duplicate_groups(existing_paths)
    duplicate_groups = tuple(
        tuple(Path(path).relative_to(pdf_root).as_posix() for path in group)
        for group in raw_duplicate_groups
    )

    hash_mismatches: list[str] = []
    for source in registry.sources:
        if not source.file_sha256:
            continue
        path = source.resolve_path(pdf_root)
        if path.is_file() and sha256_file(path) != source.file_sha256:
            hash_mismatches.append(source.source_id)

    return RegistryAudit(
        registry=registry,
        discovered_pdfs=discovered,
        unregistered_pdfs=unregistered,
        missing_registered_pdfs=missing,
        duplicate_groups=duplicate_groups,
        hash_mismatch_sources=tuple(sorted(hash_mismatches)),
    )


def approved_source_paths(
    *,
    registry_path: Path = KNOWLEDGE_REGISTRY_PATH,
    pdf_root: Path = PDF_DIR,
) -> tuple[tuple[KnowledgeSource, Path], ...]:
    registry = load_knowledge_registry(registry_path)
    approved: list[tuple[KnowledgeSource, Path]] = []

    for source in registry.approved_sources:
        path = source.resolve_path(pdf_root)
        if not path.is_file():
            raise KnowledgeRegistryError(
                f"Approved source file is missing: {source.relative_path}"
            )
        if source.file_sha256 and sha256_file(path) != source.file_sha256:
            raise KnowledgeRegistryError(
                f"Approved source file hash does not match the reviewed copy: "
                f"{source.relative_path}"
            )
        approved.append((source, path))

    return tuple(approved)
