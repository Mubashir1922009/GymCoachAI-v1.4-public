from __future__ import annotations

import re
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from config.settings import APP_NAME, APP_VERSION, PROJECT_ROOT
_RELEASE_VERSION_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")
_EXPECTED_RELEASE_VERSION = "1.4.1"
_SECRET_PATTERNS = (
    re.compile(r"sk-or-v1-[A-Za-z0-9_-]{20,}"),
    re.compile(r"tvly-[A-Za-z0-9_-]{20,}"),
    re.compile(
        r"OPENROUTER_API_KEY\s*=\s*['\"](?P<value>[^'\"]{12,})['\"]",
        re.IGNORECASE,
    ),
    re.compile(
        r"TAVILY_API_KEY\s*=\s*['\"](?P<value>[^'\"]{12,})['\"]",
        re.IGNORECASE,
    ),
)

_REQUIRED_FILES = (
    "README.md",
    "CHANGELOG.md",
    "SECURITY.md",
    ".env.example",
    ".gitignore",
    ".github/workflows/ci.yml",
    "Dockerfile.api",
    "requirements.txt",
    "requirements-local.txt",
    "app/streamlit_app.py",
    "config/settings.py",
    "core/agent.py",
    "core/safety.py",
    "core/knowledge_ingestion.py",
    "core/knowledge_retrieval.py",
    "core/evaluation_runner.py",
    "data/research_pack.json",
    "data/evaluations/fitness_coach_cases.json",
    "docs/KNOWLEDGE_SOURCE_POLICY.md",
    "docs/RESEARCH_PACK.md",
    "docs/AI_EVALUATION.md",
    "docs/DEPLOYMENT.md",
    "docs/RELEASE_CHECKLIST.md",
    "docs/SCHOLARSHIP_DEMO.md",
    "api/index.py",
    "api/schemas.py",
    "api/security.py",
    "api/service.py",
    "web/package.json",
    "web/package-lock.json",
    "web/app/api/coach/route.ts",
    "web/app/api/feedback/route.ts",
    "web/app/privacy/page.tsx",
    "web/app/terms/page.tsx",
    "web/components/feedback-panel.tsx",
    "web/data/approved_reviews.json",
    "docs/FEEDBACK_MODERATION.md",
    ".vercelignore",
    "vercel.json",
    "requirements-vercel.txt",
)

_REQUIRED_GITIGNORE_ENTRIES = (
    ".env",
    ".venv/",
    "vector_db/",
    "evaluation_reports/",
    "logs/",
    "data/*.db",
    "data/knowledge_index_manifest.json",
    "data/pdfs/**/*.pdf",
)

_SCAN_DIRECTORIES = (
    "app",
    "config",
    "core",
    "storage",
    "tools",
    "prompts",
    "api",
    "web/app",
    "web/components",
    "web/lib",
)

_SCAN_SUFFIXES = frozenset(
    {".py", ".md", ".txt", ".toml", ".yaml", ".yml", ".ts", ".tsx", ".js", ".mjs"}
)


@dataclass(frozen=True, slots=True)
class ReleaseCheck:
    name: str
    passed: bool
    detail: str


@dataclass(frozen=True, slots=True)
class ReleaseReport:
    app_name: str
    app_version: str
    checks: tuple[ReleaseCheck, ...]

    @property
    def ready(self) -> bool:
        return all(check.passed for check in self.checks)

    @property
    def passed_count(self) -> int:
        return sum(1 for check in self.checks if check.passed)

    @property
    def failed_count(self) -> int:
        return len(self.checks) - self.passed_count


def _iter_production_files(project_root: Path) -> Iterable[Path]:
    for directory_name in _SCAN_DIRECTORIES:
        directory = project_root / directory_name

        if not directory.is_dir():
            continue

        for path in directory.rglob("*"):
            if path.is_file() and path.suffix.casefold() in _SCAN_SUFFIXES:
                yield path

    for top_level_name in ("README.md", "CHANGELOG.md", "SECURITY.md"):
        path = project_root / top_level_name
        if path.is_file():
            yield path


def scan_for_embedded_secrets(project_root: Path = PROJECT_ROOT) -> tuple[str, ...]:
    """Return relative production file paths containing likely real secrets.

    The scan deliberately skips .env, databases, generated data, tests, and
    the empty .env.example template. It detects known provider-key shapes and
    quoted hard-coded provider values without printing the matched secret.
    """

    findings: set[str] = set()

    for path in _iter_production_files(project_root):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue

        if any(pattern.search(text) for pattern in _SECRET_PATTERNS):
            findings.add(path.relative_to(project_root).as_posix())

    return tuple(sorted(findings))


def _check_version() -> ReleaseCheck:
    passed = bool(
        _RELEASE_VERSION_PATTERN.fullmatch(APP_VERSION)
        and APP_VERSION == _EXPECTED_RELEASE_VERSION
    )
    detail = (
        f"Version {APP_VERSION} matches the Stage 4 release target."
        if passed
        else (
            f"Version {APP_VERSION} does not match the required "
            f"{_EXPECTED_RELEASE_VERSION} release identity."
        )
    )
    return ReleaseCheck("Stable version", passed, detail)


def _check_version_consistency(project_root: Path) -> ReleaseCheck:
    try:
        package = json.loads(
            (project_root / "web" / "package.json").read_text(encoding="utf-8")
        )
        readme = (project_root / "README.md").read_text(encoding="utf-8")
        changelog = (project_root / "CHANGELOG.md").read_text(encoding="utf-8")
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ReleaseCheck(
            "Version consistency",
            False,
            "README, changelog, or web package metadata could not be validated.",
        )
    expected_label = f"v{_EXPECTED_RELEASE_VERSION}"
    passed = (
        str(package.get("version", "")) == _EXPECTED_RELEASE_VERSION
        and expected_label in readme
        and _EXPECTED_RELEASE_VERSION in changelog
    )
    detail = (
        f"Python, API, web package, README, and changelog use {_EXPECTED_RELEASE_VERSION}."
        if passed
        else f"One or more public release surfaces do not use {_EXPECTED_RELEASE_VERSION}."
    )
    return ReleaseCheck("Version consistency", passed, detail)


def _check_required_files(project_root: Path) -> ReleaseCheck:
    missing = [
        relative_path
        for relative_path in _REQUIRED_FILES
        if not (project_root / relative_path).is_file()
    ]
    passed = not missing
    detail = (
        "All release documentation and entry points are present."
        if passed
        else "Missing: " + ", ".join(missing)
    )
    return ReleaseCheck("Required files", passed, detail)


def _check_gitignore(project_root: Path) -> ReleaseCheck:
    gitignore_path = project_root / ".gitignore"

    try:
        text = gitignore_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return ReleaseCheck(
            "Private data exclusions",
            False,
            ".gitignore could not be read as UTF-8.",
        )

    missing = [entry for entry in _REQUIRED_GITIGNORE_ENTRIES if entry not in text]
    passed = not missing
    detail = (
        "Secrets, local databases, environments, logs, and vector data are excluded."
        if passed
        else "Missing ignore entries: " + ", ".join(missing)
    )
    return ReleaseCheck("Private data exclusions", passed, detail)


def _check_requirements(project_root: Path) -> ReleaseCheck:
    production_path = project_root / "requirements.txt"
    local_path = project_root / "requirements-local.txt"

    try:
        production_text = production_path.read_text(encoding="utf-8")
        local_text = local_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return ReleaseCheck(
            "Requirements encoding",
            False,
            "Production or local requirements are missing or not valid UTF-8.",
        )

    production_lines = [
        line.strip()
        for line in production_text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    local_lines = [
        line.strip()
        for line in local_text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    forbidden = ("torch", "transformers", "sentence-transformers", "chromadb")
    normalized_production = "\n".join(production_lines).casefold()
    passed = bool(production_lines and local_lines) and not any(
        package in normalized_production for package in forbidden
    )
    detail = (
        (
            "Production requirements are lightweight "
            f"({len(production_lines)} direct entries); local requirements "
            f"preserve {len(local_lines)} development entries."
        )
        if passed
        else "The production/local requirements split is missing or contains a forbidden production package."
    )
    return ReleaseCheck("Requirements encoding", passed, detail)


def _check_embedded_secrets(project_root: Path) -> ReleaseCheck:
    findings = scan_for_embedded_secrets(project_root)
    passed = not findings
    detail = (
        "No likely provider credentials were found in production source files."
        if passed
        else "Possible embedded credentials in: " + ", ".join(findings)
    )
    return ReleaseCheck("Embedded secret scan", passed, detail)


def _check_public_api_stateless(project_root: Path) -> ReleaseCheck:
    api_dir = project_root / "api"
    try:
        text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in api_dir.glob("*.py")
            if path.is_file()
        ).casefold()
    except (OSError, UnicodeError):
        text = ""
    forbidden = ("from storage", "import storage", "database_path", "sqlite3")
    passed = bool(text) and not any(item in text for item in forbidden)
    detail = (
        "The public API does not import or persist shared SQLite user state."
        if passed
        else "The public API appears to depend on local database persistence."
    )
    return ReleaseCheck("Stateless public API", passed, detail)


def run_release_checks(project_root: Path = PROJECT_ROOT) -> ReleaseReport:
    """Run fast offline checks that do not call AI or web providers."""

    checks = (
        _check_version(),
        _check_version_consistency(project_root),
        _check_required_files(project_root),
        _check_gitignore(project_root),
        _check_requirements(project_root),
        _check_embedded_secrets(project_root),
        _check_public_api_stateless(project_root),
    )
    return ReleaseReport(
        app_name=APP_NAME,
        app_version=APP_VERSION,
        checks=checks,
    )


def format_release_report(report: ReleaseReport) -> str:
    lines = [f"{report.app_name} {report.app_version} release readiness"]

    for check in report.checks:
        marker = "PASS" if check.passed else "FAIL"
        lines.append(f"[{marker}] {check.name}: {check.detail}")

    lines.append(
        f"Release checks: {report.passed_count} passed, "
        f"{report.failed_count} failed"
    )
    lines.append("READY" if report.ready else "NOT READY")
    return "\n".join(lines)


def main() -> None:
    report = run_release_checks()
    print(format_release_report(report))
    raise SystemExit(0 if report.ready else 1)


if __name__ == "__main__":
    main()


__all__ = [
    "ReleaseCheck",
    "ReleaseReport",
    "format_release_report",
    "run_release_checks",
    "scan_for_embedded_secrets",
]
