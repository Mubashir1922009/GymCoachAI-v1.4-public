from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

from config.settings import (
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    KNOWLEDGE_REGISTRY_PATH,
    MIN_PDF_PAGE_CHARS,
    PDF_DIR,
)
from core.knowledge_sources import (
    KnowledgeRegistryError,
    KnowledgeSource,
    approved_source_paths,
    audit_knowledge_registry,
    sha256_file,
)


class KnowledgeIngestionError(RuntimeError):
    """Raised when an approved source cannot be prepared safely."""


@dataclass(frozen=True, slots=True)
class ExtractedPage:
    page_number: int
    text: str


@dataclass(frozen=True, slots=True)
class PdfExtractionResult:
    total_pages: int
    pages: tuple[ExtractedPage, ...]
    skipped_pages: tuple[int, ...]
    warnings: tuple[str, ...]

    @property
    def extracted_page_count(self) -> int:
        return len(self.pages)


@dataclass(frozen=True, slots=True)
class KnowledgeChunk:
    chunk_id: str
    text: str
    metadata: dict[str, str | int | float | bool]


@dataclass(frozen=True, slots=True)
class SourceIngestionReport:
    source_id: str
    relative_path: str
    total_pages: int
    extracted_pages: int
    skipped_pages: tuple[int, ...]
    chunk_count: int
    document_sha256: str
    warnings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PreparedKnowledgeIndex:
    chunks: tuple[KnowledgeChunk, ...]
    reports: tuple[SourceIngestionReport, ...]
    fingerprint: str

    @property
    def source_count(self) -> int:
        return len(self.reports)

    @property
    def chunk_count(self) -> int:
        return len(self.chunks)


ReaderFactory = Callable[[Path], Any]

_SOFT_HYPHEN = "\u00ad"
_LINE_HYPHEN_PATTERN = re.compile(r"(?<=\w)-[ \t]*\n[ \t]*(?=\w)")
_HORIZONTAL_SPACE_PATTERN = re.compile(r"[ \t\f\v]+")
_EXCESS_NEWLINES_PATTERN = re.compile(r"\n{3,}")
_SENTENCE_BOUNDARY_PATTERN = re.compile(r"(?<=[.!?])\s+")


def clean_pdf_text(value: Any) -> str:
    """Normalize extracted PDF text while preserving useful paragraph breaks."""

    text = unicodedata.normalize("NFKC", str(value or ""))
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace(_SOFT_HYPHEN, "")
    text = _LINE_HYPHEN_PATTERN.sub("", text)

    cleaned_lines = [_HORIZONTAL_SPACE_PATTERN.sub(" ", line).strip() for line in text.split("\n")]
    text = "\n".join(cleaned_lines)
    text = _EXCESS_NEWLINES_PATTERN.sub("\n\n", text)
    return text.strip()


def _default_reader_factory(path: Path) -> Any:
    from pypdf import PdfReader

    return PdfReader(str(path))


def extract_pdf_pages(
    path: Path,
    *,
    reader_factory: ReaderFactory | None = None,
    min_page_chars: int = MIN_PDF_PAGE_CHARS,
) -> PdfExtractionResult:
    """Extract clean page text and preserve the original 1-based page numbers."""

    pdf_path = Path(path)
    if not pdf_path.is_file():
        raise KnowledgeIngestionError(f"PDF file is missing: {pdf_path.name}")
    if pdf_path.suffix.casefold() != ".pdf":
        raise KnowledgeIngestionError(f"Expected a PDF file: {pdf_path.name}")
    if min_page_chars < 1:
        raise ValueError("min_page_chars must be at least 1.")

    factory = reader_factory or _default_reader_factory
    try:
        reader = factory(pdf_path)
    except Exception as exc:
        raise KnowledgeIngestionError(
            f"Could not open approved PDF: {pdf_path.name}"
        ) from exc

    if getattr(reader, "is_encrypted", False):
        try:
            unlocked = reader.decrypt("")
        except Exception as exc:
            raise KnowledgeIngestionError(
                f"Approved PDF is encrypted and cannot be read: {pdf_path.name}"
            ) from exc
        if not unlocked:
            raise KnowledgeIngestionError(
                f"Approved PDF is encrypted and cannot be read: {pdf_path.name}"
            )

    try:
        raw_pages = tuple(reader.pages)
    except Exception as exc:
        raise KnowledgeIngestionError(
            f"Could not enumerate pages in approved PDF: {pdf_path.name}"
        ) from exc

    extracted: list[ExtractedPage] = []
    skipped: list[int] = []
    warnings: list[str] = []

    for page_number, page in enumerate(raw_pages, start=1):
        try:
            raw_text = page.extract_text()
        except Exception:
            skipped.append(page_number)
            warnings.append(f"Page {page_number} could not be extracted.")
            continue

        text = clean_pdf_text(raw_text)
        if len(text) < min_page_chars:
            skipped.append(page_number)
            warnings.append(
                f"Page {page_number} was skipped because it contained too little text."
            )
            continue
        extracted.append(ExtractedPage(page_number=page_number, text=text))

    return PdfExtractionResult(
        total_pages=len(raw_pages),
        pages=tuple(extracted),
        skipped_pages=tuple(skipped),
        warnings=tuple(warnings),
    )


def _preferred_split(text: str, start: int, hard_end: int, minimum_end: int) -> int:
    """Choose a readable split point without exceeding hard_end."""

    window = text[start:hard_end]
    candidates: list[int] = []
    for marker in ("\n\n", ". ", "? ", "! ", "; ", ", ", " "):
        position = window.rfind(marker)
        if position >= 0:
            split_at = start + position + len(marker.rstrip())
            if split_at >= minimum_end:
                candidates.append(split_at)
    return max(candidates, default=hard_end)


def _safe_next_start(text: str, target: int, current_start: int) -> int:
    target = max(current_start + 1, target)
    while target < len(text) and not text[target - 1].isspace() and not text[target].isspace():
        target += 1
    return min(target, len(text))


def split_page_text(
    text: str,
    *,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> tuple[str, ...]:
    """Split one page into deterministic, overlapping, readable chunks."""

    cleaned = clean_pdf_text(text)
    if not cleaned:
        return ()
    if chunk_size < 200:
        raise ValueError("chunk_size must be at least 200 characters.")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be between 0 and chunk_size - 1.")
    if len(cleaned) <= chunk_size:
        return (cleaned,)

    chunks: list[str] = []
    start = 0
    minimum_fraction = max(80, int(chunk_size * 0.55))

    while start < len(cleaned):
        hard_end = min(len(cleaned), start + chunk_size)
        if hard_end == len(cleaned):
            end = hard_end
        else:
            end = _preferred_split(
                cleaned,
                start,
                hard_end,
                min(hard_end, start + minimum_fraction),
            )

        chunk = cleaned[start:end].strip()
        if chunk and (not chunks or chunk != chunks[-1]):
            chunks.append(chunk)

        if end >= len(cleaned):
            break
        next_target = end - chunk_overlap
        next_start = _safe_next_start(cleaned, next_target, start)
        if next_start <= start:
            next_start = end
        start = next_start

    return tuple(chunks)


def _chunk_id(
    source_id: str,
    page_number: int,
    page_chunk_index: int,
    text: str,
) -> str:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    return (
        f"{source_id}:p{page_number:04d}:"
        f"c{page_chunk_index:04d}:{digest}"
    )


def _source_metadata(
    source: KnowledgeSource,
    *,
    page_number: int,
    page_chunk_index: int,
    document_sha256: str,
    content_sha256: str,
) -> dict[str, str | int | float | bool]:
    return {
        "source_id": source.source_id,
        "title": source.title,
        "publisher": source.publisher,
        "publication_year": int(source.publication_year or 0),
        "category": source.category,
        "populations": "|".join(source.populations),
        "evidence_type": source.evidence_type,
        "relative_path": source.relative_path,
        "page_number": page_number,
        "page_chunk_index": page_chunk_index,
        "document_sha256": document_sha256,
        "content_sha256": content_sha256,
        "source_url": source.source_url,
        "doi": source.doi,
        "license_name": source.license_name,
        "license_url": source.license_url,
        "reviewed_by": source.reviewed_by,
        "reviewed_at": source.reviewed_at,
        "trusted_source": True,
    }


def prepare_source(
    source: KnowledgeSource,
    path: Path,
    *,
    reader_factory: ReaderFactory | None = None,
    min_page_chars: int = MIN_PDF_PAGE_CHARS,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> tuple[tuple[KnowledgeChunk, ...], SourceIngestionReport]:
    """Prepare one approved PDF for indexing without touching ChromaDB."""

    if not source.approved_for_indexing:
        raise KnowledgeIngestionError(
            f"Source is not approved for indexing: {source.source_id}"
        )

    extraction = extract_pdf_pages(
        path,
        reader_factory=reader_factory,
        min_page_chars=min_page_chars,
    )
    document_digest = sha256_file(path)
    chunks: list[KnowledgeChunk] = []

    for page in extraction.pages:
        page_chunks = split_page_text(
            page.text,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        for page_chunk_index, text in enumerate(page_chunks, start=1):
            content_digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            chunks.append(
                KnowledgeChunk(
                    chunk_id=_chunk_id(
                        source.source_id,
                        page.page_number,
                        page_chunk_index,
                        text,
                    ),
                    text=text,
                    metadata=_source_metadata(
                        source,
                        page_number=page.page_number,
                        page_chunk_index=page_chunk_index,
                        document_sha256=document_digest,
                        content_sha256=content_digest,
                    ),
                )
            )

    if not chunks:
        raise KnowledgeIngestionError(
            f"Approved PDF produced no usable text chunks: {source.relative_path}"
        )

    report = SourceIngestionReport(
        source_id=source.source_id,
        relative_path=source.relative_path,
        total_pages=extraction.total_pages,
        extracted_pages=extraction.extracted_page_count,
        skipped_pages=extraction.skipped_pages,
        chunk_count=len(chunks),
        document_sha256=document_digest,
        warnings=extraction.warnings,
    )
    return tuple(chunks), report


def _index_fingerprint(chunks: Iterable[KnowledgeChunk]) -> str:
    digest = hashlib.sha256()
    count = 0
    for chunk in chunks:
        digest.update(chunk.chunk_id.encode("utf-8"))
        digest.update(b"\0")
        count += 1
    if count == 0:
        digest.update(b"trusted-empty-index")
    return digest.hexdigest()


def prepare_knowledge_index(
    *,
    registry_path: Path = KNOWLEDGE_REGISTRY_PATH,
    pdf_root: Path = PDF_DIR,
    reader_factory: ReaderFactory | None = None,
    min_page_chars: int = MIN_PDF_PAGE_CHARS,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> PreparedKnowledgeIndex:
    """Prepare all approved sources; pending and rejected PDFs are ignored."""

    audit = audit_knowledge_registry(
        registry_path=registry_path,
        pdf_root=pdf_root,
    )
    if not audit.structurally_valid:
        raise KnowledgeRegistryError(
            "Knowledge registry must pass validation before indexing."
        )

    chunks: list[KnowledgeChunk] = []
    reports: list[SourceIngestionReport] = []

    for source, path in approved_source_paths(
        registry_path=registry_path,
        pdf_root=pdf_root,
    ):
        source_chunks, report = prepare_source(
            source,
            path,
            reader_factory=reader_factory,
            min_page_chars=min_page_chars,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        chunks.extend(source_chunks)
        reports.append(report)

    chunk_ids = [chunk.chunk_id for chunk in chunks]
    if len(chunk_ids) != len(set(chunk_ids)):
        raise KnowledgeIngestionError("Prepared knowledge chunks contain duplicate IDs.")

    prepared_chunks = tuple(chunks)
    return PreparedKnowledgeIndex(
        chunks=prepared_chunks,
        reports=tuple(reports),
        fingerprint=_index_fingerprint(prepared_chunks),
    )
