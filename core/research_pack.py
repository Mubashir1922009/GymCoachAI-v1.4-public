from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from pypdf import PdfReader

from config.settings import (
    APP_VERSION,
    KNOWLEDGE_REGISTRY_PATH,
    PDF_DIR,
    RESEARCH_PACK_MAX_DOWNLOAD_BYTES,
    RESEARCH_PACK_PATH,
    RESEARCH_PACK_TIMEOUT_SECONDS,
)
from core.knowledge_sources import (
    KnowledgeRegistryError,
    audit_knowledge_registry,
    sha256_file,
)


RESEARCH_PACK_SCHEMA_VERSION = 1
RESEARCH_PACK_USER_AGENT = (
    f"Mozilla/5.0 GymCoachAI/{APP_VERSION} research-pack installer"
)
_ALLOWED_DOWNLOAD_HOSTS = frozenset(
    {
        "odphp.health.gov",
        "cdn.realfood.gov",
        "europepmc.org",
        "pmc.ncbi.nlm.nih.gov",
        "iris.who.int",
    }
)
_ALLOWED_LICENSES = frozenset(
    {
        "cc by 4.0",
        "cc by-nc 4.0",
        "cc by-nc-sa 3.0 igo",
        "public domain (u.s. federal government work)",
    }
)
_SOURCE_ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class ResearchPackError(RuntimeError):
    """Raised when the curated research pack cannot be installed safely."""


@dataclass(frozen=True, slots=True)
class ResearchPackSource:
    source_id: str
    relative_path: str
    title: str
    publisher: str
    publication_year: int
    category: str
    populations: tuple[str, ...]
    evidence_type: str
    source_url: str
    download_urls: tuple[str, ...]
    doi: str
    license_name: str
    license_url: str
    reviewed_by: str
    reviewed_at: str
    expected_sha256: str
    bundled: bool
    notes: str

    @property
    def download_url(self) -> str:
        """Backward-compatible first URL."""
        return self.download_urls[0] if self.download_urls else ""


@dataclass(frozen=True, slots=True)
class ResearchPack:
    schema_version: int
    sources: tuple[ResearchPackSource, ...]


@dataclass(frozen=True, slots=True)
class PackSourceStatus:
    source_id: str
    installed: bool
    registered: bool
    approved: bool
    hash_matches: bool | None
    relative_path: str


@dataclass(frozen=True, slots=True)
class ResearchPackStatus:
    sources: tuple[PackSourceStatus, ...]

    @property
    def installed_count(self) -> int:
        return sum(1 for item in self.sources if item.installed)

    @property
    def approved_count(self) -> int:
        return sum(1 for item in self.sources if item.approved)

    @property
    def ready_count(self) -> int:
        return sum(
            1
            for item in self.sources
            if item.installed
            and item.registered
            and item.approved
            and item.hash_matches is not False
        )


@dataclass(frozen=True, slots=True)
class ResearchPackInstallResult:
    installed_source_ids: tuple[str, ...]
    registry_path: Path


@dataclass(frozen=True, slots=True)
class ResearchPackBatchResult:
    installed_source_ids: tuple[str, ...]
    already_ready_source_ids: tuple[str, ...]
    failed_sources: Mapping[str, str]
    registry_path: Path

    @property
    def failed_count(self) -> int:
        return len(self.failed_sources)


Downloader = Callable[[str, Path, int, int], None]


def _require_text(raw: dict[str, Any], field: str, label: str) -> str:
    value = str(raw.get(field) or "").strip()
    if not value:
        raise ResearchPackError(f"{label}: {field} must be non-empty text.")
    return value


def _validate_https_url(value: str, label: str, field: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ResearchPackError(f"{label}: {field} must be an HTTPS URL.")
    return value


def _validate_relative_pdf_path(value: str, label: str) -> str:
    path = Path(value)
    windows_absolute = bool(re.match(r"^[A-Za-z]:[\\/]", value))
    if path.is_absolute() or windows_absolute or ".." in path.parts:
        raise ResearchPackError(f"{label}: relative_path must stay inside data/pdfs.")
    if path.suffix.casefold() != ".pdf":
        raise ResearchPackError(f"{label}: relative_path must point to a PDF.")
    return path.as_posix()


def _parse_download_urls(raw: dict[str, Any], *, bundled: bool, label: str) -> tuple[str, ...]:
    values: list[str] = []
    raw_urls = raw.get("download_urls")
    if raw_urls is not None:
        if not isinstance(raw_urls, list):
            raise ResearchPackError(f"{label}: download_urls must be a list.")
        values.extend(str(item or "").strip() for item in raw_urls)
    legacy = str(raw.get("download_url") or "").strip()
    if legacy:
        values.append(legacy)
    values = list(dict.fromkeys(value for value in values if value))

    if bundled:
        for value in values:
            _validate_https_url(value, label, "download_urls")
        return tuple(values)
    if not values:
        raise ResearchPackError(f"{label}: at least one download URL is required.")

    validated: list[str] = []
    for value in values:
        value = _validate_https_url(value, label, "download_urls")
        host = (urlparse(value).hostname or "").casefold()
        if host not in _ALLOWED_DOWNLOAD_HOSTS:
            raise ResearchPackError(f"{label}: download host is not allowlisted.")
        validated.append(value)
    return tuple(validated)


def parse_research_pack_source(raw: Any) -> ResearchPackSource:
    if not isinstance(raw, dict):
        raise ResearchPackError("Each research-pack source must be a JSON object.")

    source_id = _require_text(raw, "source_id", "source").casefold()
    label = f"source {source_id!r}"
    if not _SOURCE_ID_PATTERN.fullmatch(source_id):
        raise ResearchPackError(f"{label}: source_id must use lowercase kebab-case.")

    try:
        publication_year = int(raw["publication_year"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ResearchPackError(f"{label}: publication_year must be an integer.") from exc
    if publication_year < 1900 or publication_year > 2100:
        raise ResearchPackError(f"{label}: publication_year is outside the accepted range.")

    populations_raw = raw.get("populations")
    if not isinstance(populations_raw, list) or not populations_raw:
        raise ResearchPackError(f"{label}: populations must be a non-empty list.")
    populations = tuple(
        dict.fromkeys(str(item or "").strip().casefold().replace(" ", "_") for item in populations_raw)
    )
    if any(not value for value in populations):
        raise ResearchPackError(f"{label}: populations cannot contain blank values.")

    bundled = bool(raw.get("bundled"))
    source_url = _validate_https_url(
        _require_text(raw, "source_url", label), label, "source_url"
    )
    download_urls = _parse_download_urls(raw, bundled=bundled, label=label)

    license_name = _require_text(raw, "license_name", label)
    if license_name.casefold() not in _ALLOWED_LICENSES:
        raise ResearchPackError(f"{label}: licence is not approved for this research pack.")

    expected_sha256 = str(raw.get("expected_sha256") or "").strip().casefold()
    if expected_sha256 and not _SHA256_PATTERN.fullmatch(expected_sha256):
        raise ResearchPackError(f"{label}: expected_sha256 is invalid.")
    if bundled and not expected_sha256:
        raise ResearchPackError(f"{label}: bundled sources require an expected SHA-256 hash.")

    return ResearchPackSource(
        source_id=source_id,
        relative_path=_validate_relative_pdf_path(
            _require_text(raw, "relative_path", label), label
        ),
        title=_require_text(raw, "title", label),
        publisher=_require_text(raw, "publisher", label),
        publication_year=publication_year,
        category=_require_text(raw, "category", label).casefold(),
        populations=populations,
        evidence_type=_require_text(raw, "evidence_type", label).casefold(),
        source_url=source_url,
        download_urls=download_urls,
        doi=str(raw.get("doi") or "").strip(),
        license_name=license_name,
        license_url=_validate_https_url(
            _require_text(raw, "license_url", label), label, "license_url"
        ),
        reviewed_by=_require_text(raw, "reviewed_by", label),
        reviewed_at=_require_text(raw, "reviewed_at", label),
        expected_sha256=expected_sha256,
        bundled=bundled,
        notes=str(raw.get("notes") or "").strip(),
    )


def load_research_pack(path: Path = RESEARCH_PACK_PATH) -> ResearchPack:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ResearchPackError(f"Research pack not found: {path}") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ResearchPackError("Research pack is not valid UTF-8 JSON.") from exc

    if not isinstance(payload, dict):
        raise ResearchPackError("Research pack root must be a JSON object.")
    if payload.get("schema_version") != RESEARCH_PACK_SCHEMA_VERSION:
        raise ResearchPackError("Unsupported research-pack schema version.")
    raw_sources = payload.get("sources")
    if not isinstance(raw_sources, list) or not raw_sources:
        raise ResearchPackError("Research pack must contain at least one source.")

    sources = tuple(parse_research_pack_source(item) for item in raw_sources)
    ids = [source.source_id for source in sources]
    paths = [source.relative_path.casefold() for source in sources]
    if len(ids) != len(set(ids)):
        raise ResearchPackError("Research pack contains duplicate source IDs.")
    if len(paths) != len(set(paths)):
        raise ResearchPackError("Research pack contains duplicate PDF paths.")
    return ResearchPack(schema_version=RESEARCH_PACK_SCHEMA_VERSION, sources=sources)


def _read_registry_payload(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"schema_version": 1, "sources": []}
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ResearchPackError("Knowledge registry is not valid UTF-8 JSON.") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("sources"), list):
        raise ResearchPackError("Knowledge registry has an invalid structure.")
    return payload


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f".{path.name}.tmp")
    try:
        temp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def validate_pdf_file(path: Path, *, max_bytes: int = RESEARCH_PACK_MAX_DOWNLOAD_BYTES) -> None:
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ResearchPackError(f"Cannot inspect downloaded PDF: {path.name}") from exc
    if size < 100 or size > max_bytes:
        raise ResearchPackError(f"PDF size is outside the accepted range: {path.name}")
    try:
        with path.open("rb") as handle:
            if handle.read(5) != b"%PDF-":
                raise ResearchPackError(f"Downloaded file is not a PDF: {path.name}")
        reader = PdfReader(str(path), strict=False)
        if reader.is_encrypted:
            raise ResearchPackError(f"Encrypted PDFs are not accepted: {path.name}")
        if len(reader.pages) < 1:
            raise ResearchPackError(f"PDF has no readable pages: {path.name}")
    except ResearchPackError:
        raise
    except Exception as exc:
        raise ResearchPackError(f"PDF validation failed: {path.name}") from exc


def _download_with_urllib(url: str, destination: Path, timeout_seconds: int, max_bytes: int) -> None:
    request = Request(
        url,
        headers={
            "User-Agent": RESEARCH_PACK_USER_AGENT,
            "Accept": "application/pdf,*/*;q=0.8",
        },
    )
    total = 0
    with urlopen(request, timeout=timeout_seconds) as response, destination.open("wb") as handle:
        while True:
            block = response.read(1024 * 1024)
            if not block:
                break
            total += len(block)
            if total > max_bytes:
                raise ResearchPackError("Research PDF exceeds the maximum download size.")
            handle.write(block)


def _download_with_curl(url: str, destination: Path, timeout_seconds: int, max_bytes: int) -> None:
    executable = shutil.which("curl.exe") or shutil.which("curl")
    if not executable:
        raise ResearchPackError("curl is not available for the fallback download.")
    completed = subprocess.run(
        [
            executable,
            "-L",
            "--fail",
            "--silent",
            "--show-error",
            "--retry",
            "3",
            "--connect-timeout",
            str(timeout_seconds),
            "--max-time",
            str(max(timeout_seconds * 4, 120)),
            "--max-filesize",
            str(max_bytes),
            "-A",
            RESEARCH_PACK_USER_AGENT,
            url,
            "-o",
            str(destination),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        destination.unlink(missing_ok=True)
        raise ResearchPackError("curl fallback download failed.")


def download_pdf(
    url: str,
    destination: Path,
    timeout_seconds: int = RESEARCH_PACK_TIMEOUT_SECONDS,
    max_bytes: int = RESEARCH_PACK_MAX_DOWNLOAD_BYTES,
) -> None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or host not in _ALLOWED_DOWNLOAD_HOSTS:
        raise ResearchPackError("Research download URL is not allowlisted.")

    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.unlink(missing_ok=True)
    try:
        _download_with_urllib(url, destination, timeout_seconds, max_bytes)
        validate_pdf_file(destination, max_bytes=max_bytes)
        return
    except Exception:
        destination.unlink(missing_ok=True)

    try:
        _download_with_curl(url, destination, timeout_seconds, max_bytes)
        validate_pdf_file(destination, max_bytes=max_bytes)
    except Exception as exc:
        destination.unlink(missing_ok=True)
        raise ResearchPackError(
            "Research PDF download failed. The installer tried Python and curl."
        ) from exc


def _registry_entry(source: ResearchPackSource, file_sha256: str) -> dict[str, Any]:
    return {
        "source_id": source.source_id,
        "relative_path": source.relative_path,
        "title": source.title,
        "publisher": source.publisher,
        "publication_year": source.publication_year,
        "category": source.category,
        "populations": list(source.populations),
        "evidence_type": source.evidence_type,
        "review_status": "approved",
        "usage_permission": "confirmed",
        "source_url": source.source_url,
        "doi": source.doi,
        "license_name": source.license_name,
        "license_url": source.license_url,
        "file_sha256": file_sha256,
        "reviewed_by": source.reviewed_by,
        "reviewed_at": source.reviewed_at,
        "notes": source.notes,
    }


def _select_sources(pack: ResearchPack, source_ids: Iterable[str] | None) -> tuple[ResearchPackSource, ...]:
    requested = tuple(dict.fromkeys(str(item).strip().casefold() for item in (source_ids or ())))
    if not requested:
        return pack.sources
    by_id = {source.source_id: source for source in pack.sources}
    missing = [source_id for source_id in requested if source_id not in by_id]
    if missing:
        raise ResearchPackError("Unknown research-pack source: " + ", ".join(missing))
    return tuple(by_id[source_id] for source_id in requested)


def _download_source(
    source: ResearchPackSource,
    candidate: Path,
    downloader: Downloader,
) -> None:
    failures: list[str] = []
    last_error: Exception | None = None
    for url in source.download_urls:
        try:
            downloader(
                url,
                candidate,
                RESEARCH_PACK_TIMEOUT_SECONDS,
                RESEARCH_PACK_MAX_DOWNLOAD_BYTES,
            )
            return
        except Exception as exc:
            last_error = exc
            candidate.unlink(missing_ok=True)
            failures.append((urlparse(url).hostname or "unknown").casefold())
    if len(source.download_urls) == 1 and isinstance(last_error, ResearchPackError):
        raise last_error
    tried = ", ".join(dict.fromkeys(failures)) or "no hosts"
    raise ResearchPackError(f"Download failed for {source.source_id}; tried: {tried}.")


def install_research_pack(
    *,
    pack_path: Path = RESEARCH_PACK_PATH,
    registry_path: Path = KNOWLEDGE_REGISTRY_PATH,
    pdf_root: Path = PDF_DIR,
    source_ids: Iterable[str] | None = None,
    downloader: Downloader = download_pdf,
) -> ResearchPackInstallResult:
    """Strict atomic installer used by tests and single-source operations."""
    pack = load_research_pack(pack_path)
    selected = _select_sources(pack, source_ids)
    registry_payload = _read_registry_payload(registry_path)
    existing_entries = {
        str(item.get("source_id") or "").casefold(): item
        for item in registry_payload["sources"]
        if isinstance(item, dict)
    }

    pdf_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="gymcoach-research-pack-") as temp_dir:
        staging_root = Path(temp_dir)
        prepared: list[tuple[ResearchPackSource, Path, str, bool]] = []

        for source in selected:
            target = (pdf_root / source.relative_path).resolve()
            try:
                target.relative_to(pdf_root.resolve())
            except ValueError as exc:
                raise ResearchPackError("Research-pack path escapes data/pdfs.") from exc

            created_in_staging = False
            candidate = target
            if not target.is_file():
                if source.bundled:
                    raise ResearchPackError(
                        f"Bundled research PDF is missing: {source.relative_path}"
                    )
                candidate = staging_root / source.relative_path
                _download_source(source, candidate, downloader)
                created_in_staging = True

            validate_pdf_file(candidate)
            digest = sha256_file(candidate)
            if source.expected_sha256 and digest != source.expected_sha256:
                raise ResearchPackError(
                    f"Reviewed PDF hash mismatch for {source.source_id}."
                )
            prepared.append((source, candidate, digest, created_in_staging))

        for source, candidate, _digest, created_in_staging in prepared:
            if created_in_staging:
                target = pdf_root / source.relative_path
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(candidate, target)

        for source, _candidate, digest, _created in prepared:
            existing_entries[source.source_id] = _registry_entry(source, digest)

        registry_payload["schema_version"] = 1
        registry_payload["sources"] = sorted(
            existing_entries.values(),
            key=lambda item: str(item.get("source_id") or ""),
        )
        _write_json_atomic(registry_path, registry_payload)

    try:
        audit = audit_knowledge_registry(registry_path=registry_path, pdf_root=pdf_root)
    except KnowledgeRegistryError as exc:
        raise ResearchPackError(f"Installed registry failed validation: {exc}") from exc
    if not audit.structurally_valid:
        raise ResearchPackError("Installed research pack requires review before indexing.")

    return ResearchPackInstallResult(
        installed_source_ids=tuple(source.source_id for source in selected),
        registry_path=registry_path,
    )


def install_research_pack_batch(
    *,
    pack_path: Path = RESEARCH_PACK_PATH,
    registry_path: Path = KNOWLEDGE_REGISTRY_PATH,
    pdf_root: Path = PDF_DIR,
    source_ids: Iterable[str] | None = None,
    downloader: Downloader = download_pdf,
) -> ResearchPackBatchResult:
    """Install sources independently so one dead link does not lose the whole batch."""
    pack = load_research_pack(pack_path)
    selected = _select_sources(pack, source_ids)
    before = research_pack_status(
        pack_path=pack_path,
        registry_path=registry_path,
        pdf_root=pdf_root,
    )
    ready_before = {
        item.source_id
        for item in before.sources
        if item.installed and item.approved and item.hash_matches is not False
    }
    installed: list[str] = []
    already_ready: list[str] = []
    failed: dict[str, str] = {}
    for source in selected:
        if source.source_id in ready_before:
            already_ready.append(source.source_id)
            continue
        try:
            install_research_pack(
                pack_path=pack_path,
                registry_path=registry_path,
                pdf_root=pdf_root,
                source_ids=[source.source_id],
                downloader=downloader,
            )
            installed.append(source.source_id)
        except ResearchPackError as exc:
            failed[source.source_id] = str(exc)
    return ResearchPackBatchResult(
        installed_source_ids=tuple(installed),
        already_ready_source_ids=tuple(already_ready),
        failed_sources=failed,
        registry_path=registry_path,
    )


def research_pack_status(
    *,
    pack_path: Path = RESEARCH_PACK_PATH,
    registry_path: Path = KNOWLEDGE_REGISTRY_PATH,
    pdf_root: Path = PDF_DIR,
) -> ResearchPackStatus:
    pack = load_research_pack(pack_path)
    registry_payload = _read_registry_payload(registry_path)
    registry_by_id = {
        str(item.get("source_id") or "").casefold(): item
        for item in registry_payload["sources"]
        if isinstance(item, dict)
    }
    statuses: list[PackSourceStatus] = []
    for source in pack.sources:
        path = pdf_root / source.relative_path
        installed = path.is_file()
        entry = registry_by_id.get(source.source_id)
        registered = entry is not None
        approved = bool(
            entry
            and entry.get("review_status") == "approved"
            and entry.get("usage_permission") == "confirmed"
        )
        hash_matches: bool | None = None
        if installed and entry and entry.get("file_sha256"):
            hash_matches = sha256_file(path) == str(entry["file_sha256"]).casefold()
        statuses.append(
            PackSourceStatus(
                source_id=source.source_id,
                installed=installed,
                registered=registered,
                approved=approved,
                hash_matches=hash_matches,
                relative_path=source.relative_path,
            )
        )
    return ResearchPackStatus(sources=tuple(statuses))


def format_status(status: ResearchPackStatus) -> str:
    lines = ["GymCoachAI curated research pack"]
    lines.append(f"Sources in pack: {len(status.sources)}")
    lines.append(f"PDFs installed: {status.installed_count}")
    lines.append(f"Approved in registry: {status.approved_count}")
    lines.append(f"Ready for trusted indexing: {status.ready_count}")
    lines.append("Sources:")
    for item in status.sources:
        if item.hash_matches is False:
            state = "HASH MISMATCH"
        elif item.installed and item.approved:
            state = "READY"
        elif item.installed:
            state = "INSTALLED, NOT APPROVED"
        else:
            state = "NOT INSTALLED"
        lines.append(f"- {item.source_id}: {state}")
    return "\n".join(lines)


def format_batch_result(result: ResearchPackBatchResult) -> str:
    lines = ["GymCoachAI research-pack batch result"]
    lines.append(f"Installed and approved: {len(result.installed_source_ids)}")
    lines.append(f"Already ready: {len(result.already_ready_source_ids)}")
    lines.append(f"Failed: {result.failed_count}")
    if result.installed_source_ids:
        lines.append("Installed:")
        lines.extend(f"- {source_id}" for source_id in result.installed_source_ids)
    if result.failed_sources:
        lines.append("Failed sources:")
        lines.extend(
            f"- {source_id}: {message}"
            for source_id, message in result.failed_sources.items()
        )
    lines.append("Rerun the same command later; ready sources will be skipped.")
    return "\n".join(lines)


def verify_research_pack(
    *,
    pack_path: Path = RESEARCH_PACK_PATH,
    registry_path: Path = KNOWLEDGE_REGISTRY_PATH,
    pdf_root: Path = PDF_DIR,
) -> tuple[bool, str]:
    status = research_pack_status(
        pack_path=pack_path,
        registry_path=registry_path,
        pdf_root=pdf_root,
    )
    problems = [
        item.source_id
        for item in status.sources
        if item.installed and (not item.approved or item.hash_matches is False)
    ]
    output = format_status(status)
    if problems:
        return False, output + "\nVERIFY: REVIEW NEEDED"
    return True, output + "\nVERIFY: PASS"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Install and verify GymCoachAI's curated open research pack."
    )
    parser.add_argument("command", nargs="?", default="status", choices=("status", "install", "verify"))
    parser.add_argument("--source", action="append", default=[], help="Install only one source ID. May be repeated.")
    parser.add_argument("--build", action="store_true", help="Build the trusted ChromaDB index after installation.")
    parser.add_argument("--strict", action="store_true", help="Stop at the first failed source instead of continuing the batch.")
    parser.add_argument("--pack", type=Path, default=RESEARCH_PACK_PATH)
    parser.add_argument("--registry", type=Path, default=KNOWLEDGE_REGISTRY_PATH)
    parser.add_argument("--pdf-root", type=Path, default=PDF_DIR)
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "status":
            print(
                format_status(
                    research_pack_status(
                        pack_path=args.pack,
                        registry_path=args.registry,
                        pdf_root=args.pdf_root,
                    )
                )
            )
            return

        if args.command == "verify":
            passed, output = verify_research_pack(
                pack_path=args.pack,
                registry_path=args.registry,
                pdf_root=args.pdf_root,
            )
            print(output)
            raise SystemExit(0 if passed else 1)

        if args.strict:
            strict_result = install_research_pack(
                pack_path=args.pack,
                registry_path=args.registry,
                pdf_root=args.pdf_root,
                source_ids=args.source,
            )
            print(f"Installed and approved: {len(strict_result.installed_source_ids)}")
            for source_id in strict_result.installed_source_ids:
                print(f"- {source_id}")
        else:
            result = install_research_pack_batch(
                pack_path=args.pack,
                registry_path=args.registry,
                pdf_root=args.pdf_root,
                source_ids=args.source,
            )
            print(format_batch_result(result))

        if args.build:
            from build_database import build_knowledge_database

            build_knowledge_database(registry_path=args.registry, pdf_root=args.pdf_root)
    except ResearchPackError as exc:
        print(f"Research pack error: {exc}")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
