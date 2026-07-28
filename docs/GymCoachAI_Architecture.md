# GymCoachAI architecture

This document is the stable architecture index for GymCoachAI v1.4.1.
The detailed Stage 4 design is in
[`V1_4_ARCHITECTURE.md`](V1_4_ARCHITECTURE.md).

## System responsibilities

| Area | Responsibility |
|---|---|
| `web/` | Public no-account Next.js interface and same-origin API proxy |
| `api/` | Stateless FastAPI validation, abuse control, and public response contract |
| `core/` | Safety, routing, LangGraph workflow, evidence, evaluation, local domain logic |
| `tools/` | OpenRouter, Tavily, RAG, workout, and nutrition adapters |
| `app/` | Private local Streamlit user interface |
| `storage/` | Private local SQLite repositories |
| `data/` | Reviewed registries, evaluation cases, and one licensed bundled source |
| `vector_db/` | Generated local Chroma index; never source controlled |
| `data/lightweight_rag/` | Checksummed read-only static production index |
| `models/all-MiniLM-L6-v2-onnx/` | Lightweight production query encoder assets |

## Design rules

- The browser never receives provider credentials.
- Public web requests never persist one shared local SQLite identity.
- Deterministic safety runs before paid providers.
- Current web search is reserved for time-sensitive questions.
- Stable research prefers reviewed local evidence.
- Browser citations expose matching metadata, not raw retrieved passages.
- Generated, private, downloaded, and credential-bearing files stay ignored.
- Streamlit remains supported until the public web surface has honest feature
  parity.

## Release boundary

v1.4.1 is a scholarship beta, not medical software or a full multi-user
platform. Authentication, public workout persistence, payments, camera
analysis, and wearable integrations are outside this release.
