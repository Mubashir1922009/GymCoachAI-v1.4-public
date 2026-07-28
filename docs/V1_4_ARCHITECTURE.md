# GymCoachAI v1.4.1 Stage 4 architecture

## Release shape

GymCoachAI is a gradual monorepo with two intentionally different product
surfaces:

- `web/`: the public no-account Next.js scholarship demo;
- `api/`: a stateless FastAPI boundary around the tested coaching engine;
- `core/` and `tools/`: safety, routing, LangGraph, RAG, search, and provider
  adapters shared by both interfaces;
- `app/` and `storage/`: the richer private local Streamlit + SQLite workflow.

The public service does not expose or import the shared local SQLite identity.

## Public request path

```text
Browser
  -> Next.js same-origin /api/coach
     - body/origin validation
     - bounded conversation
     - server-only backend URL and proxy token
  -> FastAPI /api/v1/coach
     - byte-counting body limit
     - proxy authentication in public mode
     - hashed-client rate limit
     - bounded concurrent workers and deadline
  -> core.agent.run_agent
     - deterministic safety / prompt-security gate
     - direct, local RAG, current web, or combined route
     - OpenRouter generation with explicit timeout and token limit
     - grounding and output safety checks
  -> cited public metadata only
  -> browser React text rendering
```

This boundary keeps OpenRouter, Tavily, and the proxy shared secret out of
browser-visible variables. The frontend never renders unsanitized HTML.

## Data and identity

Public demo:

- no account or authentication claim;
- normalized preferences in browser `localStorage`;
- recent messages only in React state for the current tab;
- per-request profile/context forwarded through the proxy;
- optional profile name removed before AI context is prepared;
- no public SQLite persistence;
- no public workout, readiness, or progress logging.

Private local development:

- `LOCAL_USER_ID` and SQLite support profiles, plans, readiness, sessions, and
  history;
- Streamlit remains available while web feature parity is deliberately
  incomplete;
- local databases remain ignored and must never be deployed as shared
  unauthenticated state.

## Evidence boundary

Stable scientific questions route to the approved local research index. A
current/latest marker can add Tavily web retrieval. Visible workout and
exercise-order follow-ups remain direct unless the user explicitly requests
evidence.

Only registry-approved and permission-confirmed PDF sources can be indexed.
Retrieved chunks carry source identity, publisher, year, evidence type,
population, hash, and original PDF page. Reranking, relevance thresholds,
deduplication, and per-source caps reduce irrelevant evidence.

Raw chunks are provider-side context, not a browser contract. Browser responses
contain only metadata for labels actually cited in the final answer. If
generation or grounding fails, the public fallback exposes a title/page source
lead rather than raw PDF or web passage text.

## Safety boundary

Provider-free gates handle urgent personal symptoms, dangerous drugs, extreme
weight-control methods, fabricated citations, oversized questions, and prompt
or credential extraction. The graph treats profile, plan, chat, RAG, and web
content as untrusted data. Output checks withhold high-confidence secret,
traceback, internal-path, hidden-prompt, and dangerous dosage leakage.

These controls reduce predictable failure modes; they do not turn the product
into medical software or guarantee that every generated statement is correct.

## Availability and abuse controls

The API uses:

- strict Pydantic payload contracts;
- a byte-counting ASGI request-body cap, including chunked requests;
- server-only proxy authentication when `GYMCOACH_PUBLIC_DEMO=1`;
- a single-process sliding-window rate limit using hashed client identifiers;
- a bounded provider-worker semaphore;
- provider deadlines shorter than the API deadline;
- no-store and security response headers;
- allowlisted HTTPS production CORS origins;
- safe degraded provider and index responses.

The in-memory limiter is suitable for a small scholarship demo, not global
multi-instance enforcement. A production host should add edge rate limiting.
Timed-out Python worker threads cannot be forcibly killed, so provider
deadlines and the semaphore remain essential.

## Deployment topology

The v1.4.1 candidate targets a no-billing Vercel Hobby split:

- Next.js frontend rooted at `web/`;
- lightweight FastAPI function using root `requirements.txt`;
- checksummed read-only static NumPy index;
- quantized ONNX `all-MiniLM-L6-v2` query encoder;
- platform-managed server secrets;
- no Torch, Transformers, SentenceTransformers, ChromaDB, public SQLite, or
  writable persistent volume in production.

The heavyweight local Chroma/SentenceTransformer workflow remains available for
research ingestion, deterministic export, and development. Deployment remains
blocked until the complete Vercel function measures below the platform limit and
passes preview/production acceptance. See `docs/DEPLOYMENT.md`.

## Non-goals for v1.4.1

- authentication or secure accounts;
- public workout persistence;
- payments or subscriptions;
- camera/form analysis;
- medical diagnosis or treatment;
- wearable, nutrition-prescription, social, or admin platforms;
- rewriting the stable Python coaching engine.
