from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import NoReturn


_SOURCE_INDEX = Path("/app/immutable_vector_db")
_SOURCE_MANIFEST = Path("/app/immutable_data/knowledge_index_manifest.json")
_RUNTIME_ROOT = Path("/tmp/gymcoach")
_RUNTIME_INDEX = _RUNTIME_ROOT / "vector_db"
_RUNTIME_DATA = _RUNTIME_ROOT / "data"
_EXPECTED_SOURCE_COUNT = 25
_EXPECTED_CHUNK_COUNT = 7_541


def _fail() -> NoReturn:
    sys.stderr.write(
        "GymCoachAI startup failed: approved evidence data is unavailable or invalid.\n"
    )
    raise SystemExit(1)


def _validate_manifest() -> None:
    payload = json.loads(_SOURCE_MANIFEST.read_text(encoding="utf-8"))
    if (
        payload.get("schema_version") != 1
        or payload.get("source_count") != _EXPECTED_SOURCE_COUNT
        or payload.get("chunk_count") != _EXPECTED_CHUNK_COUNT
        or not str(payload.get("active_collection") or "").strip()
    ):
        _fail()


def _prepare_runtime_copy() -> None:
    if not _SOURCE_INDEX.is_dir() or not any(_SOURCE_INDEX.iterdir()):
        _fail()
    _validate_manifest()

    if _RUNTIME_ROOT.exists():
        shutil.rmtree(_RUNTIME_ROOT)
    _RUNTIME_DATA.mkdir(parents=True)
    shutil.copytree(_SOURCE_INDEX, _RUNTIME_INDEX)
    shutil.copy2(
        _SOURCE_MANIFEST,
        _RUNTIME_DATA / "knowledge_index_manifest.json",
    )


def _port() -> int:
    try:
        value = int(str(os.getenv("PORT", "8080")).strip())
    except ValueError:
        return 8080
    return value if 1 <= value <= 65_535 else 8080


def main() -> NoReturn:
    try:
        _prepare_runtime_copy()
    except SystemExit:
        raise
    except Exception:
        _fail()

    os.environ["GYMCOACH_RUNTIME_DATA_DIR"] = str(_RUNTIME_DATA)
    os.environ["GYMCOACH_VECTOR_DB_DIR"] = str(_RUNTIME_INDEX)
    os.environ.setdefault("PYTHON_DOTENV_DISABLED", "1")
    os.environ.setdefault("ANONYMIZED_TELEMETRY", "FALSE")

    os.execv(
        sys.executable,
        [
            sys.executable,
            "-m",
            "uvicorn",
            "api.index:app",
            "--host",
            "0.0.0.0",
            "--port",
            str(_port()),
            "--proxy-headers",
        ],
    )


if __name__ == "__main__":
    main()
