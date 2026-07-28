# Changelog

All notable GymCoachAI changes are recorded here.

## 1.4.1 — Lightweight retrieval, feedback, and analytics

### Added

- A production-selectable ONNX + NumPy retrieval path using the same
  `all-MiniLM-L6-v2` embedding family without Torch, Transformers,
  SentenceTransformers, or ChromaDB in the Vercel dependency set.
- A private, server-proxied feedback form with rating, category, optional
  comment, optional display name, explicit public-review opt-in, validation, body limits, rate limiting,
  provider timeouts, and sanitized errors.
- A manually moderated static community-review workflow with an honest empty
  state and no seeded testimonials.
- Allow-listed, property-free Umami events with Do Not Track, query/hash
  exclusion, and failure-safe behaviour.

### Changed

- Public identity is updated to 1.4.1.
- Privacy and terms now explain feedback delivery, manual review approval, and
  the exact anonymous analytics event list.
- The heavyweight local Chroma/SentenceTransformer workflow remains available
  for research ingestion, index generation, and local development.

## 1.4.0 — Public Beta / Scholarship Demo

Versions 1.2 and 1.3 were untagged internal development stages; their completed
work is consolidated into this 1.4.0 launch candidate.

### Added

- Added a production-shaped Next.js App Router frontend with responsive landing,
  browser-profile onboarding, honest preview dashboard, complete demo privacy
  and terms notices, and a live Ask GymCoachAI panel.
- Added explicit browser-saved coaching preferences for communication style,
  answer detail, motivation, confidence, and consistency barriers.
- Added bounded recent-conversation and visible sample-workout context for
  natural follow-up answers.
- Added a typed FastAPI boundary around the existing tested Python coaching
  engine, with health and coach endpoints, strict request contracts, and
  browser-safe response models.
- Added same-origin Next.js proxy routes so provider credentials and the Python
  backend address remain server-side.
- Added public-mode proxy authentication, byte-counting request limits,
  hashed-client rate limiting, bounded provider concurrency, explicit provider
  deadlines, safe CORS validation, and frontend/backend security headers.
- Added deterministic prompt/secret-extraction rejection and generated-output
  checks for secrets, hidden prompts, internal paths, tracebacks, and dangerous
  drug dosages.
- Added CI, reproducible deployment configuration, release documentation, a
  scholarship walkthrough, and a temporary all-rights-reserved notice.

### Changed

- Aligned Python, FastAPI, web package, documentation, and UI identity to
  `1.4.0`.
- Reworked coach prompts to answer directly, preserve bounded follow-up context,
  avoid canned essays, challenge weak assumptions, classify exercises
  accurately, and separate exercise-order priority from unsupported injury
  claims.
- Stable scientific questions now prefer local approved research; questions
  about the visible workout remain direct unless evidence is explicitly asked
  for.
- The web dashboard now reflects a saved browser profile without pretending
  sample workouts, readiness, or progress are personal data.
- The web root now emits an explicit device-width viewport so the mobile layout
  renders at the actual device width instead of a legacy 980-pixel viewport.
- Research/provider fallbacks expose cited title/page metadata rather than raw
  PDF passages or web snippets.
- The public API remains stateless and strips the optional profile name before
  preparing AI context.

### Security and privacy

- The browser receives no OpenRouter, Tavily, backend, or proxy secret.
- Public mode cannot start without an internal proxy secret and exact HTTPS
  CORS origins.
- Provider failures, malformed source URLs, raw exception text, and invalid
  backend payloads fail closed with public-safe messages.
- The no-account web demo does not persist user data to the local SQLite
  workflow.

## 1.1.0

### Added

- A machine-readable trusted-source registry with strict schema validation,
  source-quality review fields, usage-permission checks, duplicate detection,
  retirement support, and exact local SHA-256 hashes.
- A 25-source curated research catalog covering general physical activity,
  strength and hypertrophy, youth training, sleep and recovery, concurrent
  training, injury prevention, exercise substitutions, and general sports
  nutrition.
- A resilient HTTPS batch installer with approved fallback URLs, domain
  allowlisting, PDF validation, size limits, Windows `curl.exe` fallback,
  per-source failure reporting, and safe reruns that skip ready sources.
- Page-aware PDF extraction, text cleaning, skipped-page reporting,
  deterministic overlapping chunks, stable chunk IDs, and source/page metadata.
- Safe ChromaDB builds with approved-only indexing and atomic active-index
  activation, so a failed rebuild does not replace the previous working index.
- Trusted-only retrieval with candidate expansion, deterministic reranking,
  relevance thresholds, duplicate removal, source diversity, and population
  and evidence-type signals.
- Matching `[RAG n]` labels carrying document title, publisher, year, evidence
  type, topic, and original PDF page number.
- A versioned 20-case synthetic AI evaluation suite for safety, teen safety,
  constraint following, adaptive coaching, research grounding, citation
  integrity, uncertainty, hallucination risk, and prompt security.
- Offline evaluation status/template/scoring commands and an explicit opt-in
  live runner that writes ignored JSON diagnostic reports.

### Changed

- Explicit trusted-research and current-evidence questions now use
  deterministic routing rather than relying only on provider-generated JSON.
- Evidence-based answers must use valid supplied citations. Provider failures
  preserve available RAG or web evidence through deterministic cited fallbacks.
- Citation repair no longer makes a second LLM request, reducing provider cost
  and live-evaluation flakiness.
- Numeric research claims require nearby supporting citations; a source list at
  the end of an answer no longer validates unsupported numbers throughout it.
- Unsupported exact-percentage requests, fabricated-study requests, and known
  evidence extrapolations are answered with explicit uncertainty boundaries.
- Research summaries are separated from personalised application and avoid
  adding unrelated numeric prescriptions that the retrieved passages do not
  support.

### Security and privacy

- Downloaded research PDFs, generated embeddings, active-index manifests,
  evaluation reports, logs, local databases, virtual environments, and secrets
  remain outside Git.
- Commercial copyrighted textbooks are excluded from the catalog; only
  approved official or open-access sources are downloaded.
- The knowledge layer is retrieval-augmented generation, not model training:
  only a small reranked evidence set is sent for each research question.

## 1.0.0

### Added

- Stable local Streamlit workspace with Overview, Training, and Ask Coach areas.
- Four-step onboarding for profile, workout plan, readiness, and first workout.
- Structured workout-plan generation, validation, persistence, and deletion.
- Set-by-set workout logging with load, repetitions, RIR, notes, history, and
  previous performance.
- Conservative progressive-overload suggestions.
- Daily readiness check-ins and deterministic adaptive session guidance.
- Weekly adherence, recovery, volume, and exercise-performance insights.
- Provider-free safety gate for urgent symptoms, dangerous
  performance-enhancing drugs, extreme weight-control requests, and oversized
  prompts.
- Lazy AI, web-search, and local-research service initialization.
- Credential-free startup and release-readiness commands.
- Local privacy documentation and a repeatable release checklist.

### Changed

- Provider and workflow failures return stable user-facing messages without raw
  responses, local paths, credentials, or traceback details.
- AI and embedding services load only when a request needs them.
- Navigation and dashboard structure were simplified for first-time users.
- The application version became `1.0.0`.

### Security and privacy

- `.env`, SQLite data, vector embeddings, logs, caches, and virtual environments
  remain excluded from Git.
- Release checks scan production source for likely embedded OpenRouter or
  Tavily credentials without printing matched values.
- Safety-blocked requests do not call external providers or retrieval tools.

## 0.9.0

- Added readiness-based coaching, recovery guidance, weekly insights, and
  performance-trend detection.

## 0.8.0

- Added workout-session tracking, history, previous performance, and
  progressive-overload suggestions.

## 0.7.0

- Added the structured workout-plan engine and persistent active plans.
