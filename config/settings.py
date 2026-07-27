from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from dotenv import load_dotenv


# =========================================================
# Application identity
# =========================================================

APP_NAME = "GymCoachAI"
APP_VERSION = "1.4.0"


# =========================================================
# Project paths
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BASE_DIR = PROJECT_ROOT

ENV_FILE = PROJECT_ROOT / ".env"

SOURCE_DATA_DIR = PROJECT_ROOT / "data"
DATA_DIR = Path(
    os.getenv("GYMCOACH_RUNTIME_DATA_DIR", str(SOURCE_DATA_DIR))
).expanduser()
DATABASE_PATH = DATA_DIR / "gymcoach.db"

PDF_DIR = DATA_DIR / "pdfs"
KNOWLEDGE_REGISTRY_PATH = SOURCE_DATA_DIR / "knowledge_sources.json"
RESEARCH_PACK_PATH = SOURCE_DATA_DIR / "research_pack.json"
KNOWLEDGE_INDEX_MANIFEST_PATH = DATA_DIR / "knowledge_index_manifest.json"
EVALUATION_CASES_PATH = (
    SOURCE_DATA_DIR / "evaluations" / "fitness_coach_cases.json"
)
EVALUATION_REPORTS_DIR = PROJECT_ROOT / "evaluation_reports"
VECTOR_DB_DIR = Path(
    os.getenv("GYMCOACH_VECTOR_DB_DIR", str(PROJECT_ROOT / "vector_db"))
).expanduser()
LOGS_DIR = PROJECT_ROOT / "logs"
PROMPTS_DIR = PROJECT_ROOT / "prompts"


# Compatibility aliases used by existing project files
PDFS_DIR = PDF_DIR
PDF_DIRECTORY = PDF_DIR

VECTOR_DB_PATH = VECTOR_DB_DIR
CHROMA_PATH = VECTOR_DB_DIR
PERSIST_DIRECTORY = str(VECTOR_DB_DIR)


# =========================================================
# Environment helpers
# =========================================================

_TRUE_VALUES = frozenset({"1", "true", "yes", "on", "enabled"})
_FALSE_VALUES = frozenset({"0", "false", "no", "off", "disabled"})
_PLACEHOLDER_SECRETS = frozenset(
    {
        "change-me",
        "changeme",
        "replace-me",
        "replace_me",
        "your-api-key",
        "your_api_key",
        "your-key-here",
        "your_key_here",
    }
)


def environment_flag(
    name: str,
    *,
    default: bool = False,
    environ: Mapping[str, str] | None = None,
) -> bool:
    """Read one predictable boolean environment flag."""

    source = os.environ if environ is None else environ
    raw_value = str(source.get(name, "")).strip().casefold()

    if not raw_value:
        return default
    if raw_value in _TRUE_VALUES:
        return True
    if raw_value in _FALSE_VALUES:
        return False
    return default


def should_load_dotenv(
    environ: Mapping[str, str] | None = None,
) -> bool:
    """Return whether the local .env file may be loaded."""

    return not environment_flag(
        "PYTHON_DOTENV_DISABLED",
        default=False,
        environ=environ,
    )


def load_environment_file(
    *,
    environ: Mapping[str, str] | None = None,
    loader: Callable[..., object] = load_dotenv,
) -> bool:
    """
    Load the project .env without overriding explicit process variables.

    Returning a boolean makes startup behavior easy to verify without ever
    exposing credentials.
    """

    if not should_load_dotenv(environ):
        return False

    loader(dotenv_path=ENV_FILE, override=False)
    return True


def clean_environment_value(
    name: str,
    *,
    default: str = "",
    environ: Mapping[str, str] | None = None,
) -> str:
    """Read and trim one text environment value."""

    source = os.environ if environ is None else environ
    return str(source.get(name, default)).strip()


def secret_is_configured(value: str | None) -> bool:
    """Check a secret without logging, returning, or partially displaying it."""

    cleaned = str(value or "").strip()
    return bool(
        cleaned
        and cleaned.casefold() not in _PLACEHOLDER_SECRETS
        and not cleaned.startswith("<")
        and not cleaned.endswith(">")
    )


DOTENV_LOADED = load_environment_file()

OPENROUTER_API_KEY = clean_environment_value("OPENROUTER_API_KEY")
TAVILY_API_KEY = clean_environment_value("TAVILY_API_KEY")


# =========================================================
# OpenRouter language model
# =========================================================

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
MODEL_NAME = clean_environment_value(
    "GYMCOACH_MODEL_NAME",
    default="openai/gpt-oss-20b:free",
)

TEMPERATURE = 0.2
MAX_CONTEXT_CHARS = 12_000
OPENROUTER_ROUTER_TIMEOUT_SECONDS = 10.0
OPENROUTER_ANSWER_TIMEOUT_SECONDS = 55.0
OPENROUTER_MAX_ANSWER_TOKENS = 1_200


# =========================================================
# Tavily internet search
# =========================================================

TAVILY_SEARCH_DEPTH = "advanced"
TAVILY_MAX_RESULTS = 5
TAVILY_TIMEOUT_SECONDS = 18.0


# =========================================================
# Embeddings and ChromaDB
# =========================================================

EMBEDDING_MODEL = clean_environment_value(
    "GYMCOACH_EMBEDDING_MODEL",
    default="all-MiniLM-L6-v2",
)
RAG_BACKEND = clean_environment_value(
    "GYMCOACH_RAG_BACKEND",
    default="local",
).casefold()
if RAG_BACKEND not in {"local", "lightweight"}:
    raise RuntimeError("GYMCOACH_RAG_BACKEND must be local or lightweight.")
LIGHTWEIGHT_RAG_DIR = Path(
    os.getenv(
        "GYMCOACH_LIGHTWEIGHT_RAG_DIR",
        str(PROJECT_ROOT / "data" / "lightweight_rag"),
    )
).expanduser()
LIGHTWEIGHT_MODEL_DIR = Path(
    os.getenv(
        "GYMCOACH_LIGHTWEIGHT_MODEL_DIR",
        str(PROJECT_ROOT / "models" / "all-MiniLM-L6-v2-onnx"),
    )
).expanduser()

COLLECTION_NAME = "gym_knowledge"
CHROMA_COLLECTION_NAME = COLLECTION_NAME

TOP_K = 3
RAG_CANDIDATE_MULTIPLIER = 4
RAG_MAX_CANDIDATES = 20
RAG_MIN_RELEVANCE_SCORE = 0.22
RAG_MAX_RESULTS_PER_SOURCE = 2
RAG_DUPLICATE_SIMILARITY = 0.88


# =========================================================
# Document chunking
# =========================================================

CHUNK_SIZE = 1_000
CHUNK_OVERLAP = 200
MIN_PDF_PAGE_CHARS = 80
KNOWLEDGE_INDEX_BATCH_SIZE = 64
RESEARCH_PACK_MAX_DOWNLOAD_BYTES = 60 * 1024 * 1024
RESEARCH_PACK_TIMEOUT_SECONDS = 45


# =========================================================
# Local profile identity
# =========================================================

# This represents the current local user.
# A real authenticated account ID will replace this later.
LOCAL_USER_ID = "local-default"


# =========================================================
# Public runtime configuration
# =========================================================

@dataclass(frozen=True, slots=True)
class RuntimeConfiguration:
    """Non-secret configuration that is safe to show in diagnostics."""

    app_name: str
    app_version: str
    dotenv_loaded: bool
    openrouter_configured: bool
    tavily_configured: bool
    model_name: str
    embedding_model: str


def get_runtime_configuration() -> RuntimeConfiguration:
    """Return a safe configuration snapshot containing no credential text."""

    return RuntimeConfiguration(
        app_name=APP_NAME,
        app_version=APP_VERSION,
        dotenv_loaded=DOTENV_LOADED,
        openrouter_configured=secret_is_configured(OPENROUTER_API_KEY),
        tavily_configured=secret_is_configured(TAVILY_API_KEY),
        model_name=MODEL_NAME,
        embedding_model=EMBEDDING_MODEL,
    )


def ensure_local_directories() -> None:
    """Create writable runtime directories for explicit local workflows.

    Importing settings is intentionally side-effect free so the public API can
    start in a read-only container. Database, ingestion, and evaluation
    commands create their own output parents when they actually write.
    """

    for directory in (
        DATA_DIR,
        PDF_DIR,
        VECTOR_DB_DIR,
        LOGS_DIR,
        EVALUATION_REPORTS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)
