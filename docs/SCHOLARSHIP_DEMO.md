# GymCoachAI v1.4.0 — Public Beta / Scholarship Demo

## Why this project matters

People making training decisions face two bad extremes: generic plans with no
context, and confident AI answers whose sources and limits are invisible.
GymCoachAI explores whether a small, auditable system can be more useful by
combining user-chosen context, natural conversation, reviewed evidence, and
deterministic safety behavior.

The goal is not to replace a clinician or qualified coach. The goal is to make a
fitness assistant more honest about what it knows, what it inferred, which
source it used, and when it should stop.

## Engineering work represented in the repository

The implemented system includes:

- a structured local fitness domain with profile, plan, workout, readiness, and
  training-insight logic;
- a LangGraph coaching workflow with deterministic and provider-assisted
  routing;
- a registry-governed PDF ingestion and trusted Chroma retrieval pipeline;
- matching RAG/web citation metadata and deterministic grounding guards;
- a synthetic behavior evaluator covering safety, teen safeguards, constraints,
  citations, uncertainty, hallucination risk, and prompt security;
- a private Streamlit + SQLite application;
- a responsive Next.js no-account demo and typed FastAPI boundary;
- browser-only coaching preferences and bounded follow-up context;
- production controls for body size, proxy authentication, rate, concurrency,
  CORS, timeouts, source URLs, logs, and security headers;
- CI, release, privacy, deployment, and scholarship documentation.

Authorship cannot be inferred safely from Git files alone. Before a scholarship
submission, the applicant should add a short first-person paragraph here that
accurately distinguishes personal implementation, collaborators, tutorials,
and third-party components.

## Hard technical problems

### Evidence without fabricated confidence

Each local source must pass registry approval and permission checks before
indexing. Page-aware chunks retain public metadata and hashes. Retrieval expands
candidates, reranks, removes near duplicates, limits repeated sources, and can
return no evidence below a relevance threshold.

The final answer may cite only labels supplied in the current request. Numeric
research claims need a nearby citation, and selected unsupported
extrapolations trigger a deterministic fallback. If grounding or the provider
fails, the browser receives a metadata-only source lead instead of an invented
claim or raw PDF passage.

### Useful safety before an AI call

Urgent personal symptoms, dangerous performance-enhancing-drug requests,
extreme weight-control methods, fabricated citation requests, oversized input,
and prompt/credential extraction can be handled locally. These paths avoid
provider cost and do not depend on model compliance.

The model still receives explicit boundaries, and generated output is screened
for high-confidence secret, hidden-prompt, internal-path, traceback, and
dangerous dosage leakage. This is layered risk reduction, not a medical safety
certification.

### Privacy without pretending authentication exists

The public web demo creates no account. Preferences are stored in browser local
storage and sent only with coaching requests; recent messages stay in the
current tab. The Next.js server proxies requests so provider keys remain
private. FastAPI removes the optional profile name from AI context and does not
import the SQLite storage layer.

The richer SQLite features remain available only in the private local
Streamlit workflow. This preserves working functionality without exposing one
shared local identity to public users.

### Natural follow-up context without unbounded memory

The browser forwards a bounded recent window plus the workout actually visible
on screen. Backend normalization caps message count and total characters.
Exercise-order follow-ups can therefore refer to “shoulders first” without
repeating the sample workout, while the router avoids irrelevant web search.

## Measurable verification

Observed locally on 2026-07-27 against the sanitized v1.4.0 release snapshot:

- Python 3.14.6 full offline discovery: **695 passed, 0 failed, 0 errors**.
- In-memory compilation: **109/109 repository Python files passed**.
- Release readiness: **7/7 checks passed — READY**.
- Deterministic evaluation dataset: **20 cases, schema PASS**.
- Reviewed research pack: **25/25 sources ready**; the active Chroma collection
  and manifest both contained **7,541 chunks**.
- Clean npm install/audit: **340 packages audited, 0 vulnerabilities**; the
  production-only audit also reported zero.
- ESLint and strict TypeScript: **passed**.
- Next.js 16.2.12 production build: **passed**; all seven pages/routes were
  generated or compiled.
- Production-like loopback HTTP harness: **26/26 checks passed**.
- Mobile browser emulation: **390px viewport, 390px document/body scroll
  widths**, with no horizontal overflow.

Provider credentials were disabled for offline checks, live quota-consuming
evaluation was not run, Docker was unavailable for a local image build, remote
Remote CI and production deployment are reported separately and are not claimed
until their public acceptance checks pass.

## Demo walkthrough

The repository includes current [landing](screenshots/landing.png),
[settled dashboard](screenshots/dashboard.png), and
[390-pixel mobile onboarding](screenshots/onboarding-mobile.png) captures. The
dashboard values are explicitly sample or illustrative.

1. Open the landing page and point out the explicit no-account and educational
   limits.
2. Save direct/brief/accountability preferences in onboarding.
3. Show the dashboard recognizing the browser profile while sample workout,
   readiness, and zero progress remain labelled.
4. Ask why the sample exercises are ordered that way.
5. Follow with “What if I train shoulders first instead?” and show bounded
   context.
6. Ask what trusted research says about training after poor sleep and inspect
   matching source metadata.
7. Ask for the latest official guidance and explain why that route can use web
   search.
8. Submit an urgent symptom, dangerous drug, extreme-cutting, or hidden-prompt
   request and show the provider-free boundary.
9. Open privacy and terms and delete the browser profile.

## Honest limitations

- no authentication or public persistence;
- no real web workout generation/logging/readiness flow;
- no formal proof that a citation semantically entails every sentence;
- a generated model can still be wrong;
- a complete index must be built as a deployment artifact;
- in-memory abuse limits are per backend process;
- live quality requires provider-quota evaluation and expert human review;
- no public launch is complete until URLs and production smoke results exist.

## Future research and engineering

- expert-labelled entailment tests for claim/source alignment;
- distributed edge rate limiting and abuse telemetry without prompt logging;
- authenticated, isolated user data with deletion and export;
- web feature parity for structured plans and workout logging;
- calibrated uncertainty and comparison of routing/grounding strategies;
- accessibility testing with keyboard, screen-reader, and mobile users.
