# GymCoachAI v1.4.1 — Public Beta / Scholarship Demo

GymCoachAI is a no-account educational fitness-coaching demo that combines
human-style conversation, deterministic safety gates, and inspectable research
metadata without pretending to be medical software or a finished commercial
platform.

> **Release status:** history-free v1.4.1 pre-release candidate. Lightweight
> retrieval and focused feedback/analytics checks pass. A clean v1.4.1 frontend
> build, complete Vercel bundle measurement, public URLs, and production smoke
> results are still required before release.

## Product preview

The landing page presents the project as a no-account educational demo:

![GymCoachAI landing page](docs/screenshots/landing.png)

The settled no-profile dashboard labels every workout and readiness value as
sample or illustrative:

![GymCoachAI no-profile dashboard](docs/screenshots/dashboard.png)

The onboarding flow below was acceptance-tested at a true 390 CSS-pixel
viewport with no horizontal overflow:

<img src="docs/screenshots/onboarding-mobile.png" width="390" alt="GymCoachAI coaching-profile onboarding at a 390-pixel mobile viewport">

## The problem

Fitness advice is abundant, but it is often generic, overconfident, difficult
to verify, or disconnected from a person's real equipment and schedule.
GymCoachAI explores a more trustworthy interaction model:

- answer the exact question in natural language;
- use only preferences the user deliberately supplies;
- explain training trade-offs without inventing injury warnings;
- retrieve reviewed local evidence for stable scientific questions;
- use web search only for genuinely current information;
- expose matching citation metadata and admit evidence gaps;
- stop urgent, dangerous, or prompt-extraction requests before paid providers.

## What is implemented

- Responsive Next.js App Router landing, onboarding, dashboard, privacy, and
  terms pages.
- Browser-stored coaching preferences and bounded in-tab conversation context.
- A same-origin Next.js proxy; OpenRouter and Tavily keys never enter browser
  JavaScript.
- A stateless FastAPI public boundary with strict Pydantic contracts.
- Request-body, rate, concurrency, timeout, CORS, and server-to-server proxy
  controls for public demo mode.
- LangGraph coaching workflow with direct, local RAG, current web, and combined
  evidence routes.
- A reviewed 25-source research catalog, trusted-only index policy, page-level
  source metadata, relevance filtering, deduplication, and citation guards.
- A lightweight ONNX + NumPy production retriever using the same
  `all-MiniLM-L6-v2` embedding family, while preserving the heavyweight local
  Chroma/SentenceTransformer workflow for research ingestion and development.
- A private feedback form with validation, throttling, provider timeouts, and a
  manually moderated community-review section with no fake testimonials.
- Allow-listed, property-free Umami events that respect Do Not Track and never
  include chat, profile, workout, body, or health content.
- Deterministic urgent-symptom, dangerous-drug, extreme-weight-control,
  fabricated-citation, oversized-input, and prompt-extraction handling.
- Safe provider/index degradation without raw PDF passages, stack traces,
  secrets, or provider responses in browser output.
- The existing private Streamlit + SQLite workflow remains available for local
  profile, plan, readiness, session, and progress experimentation.

## Product truthfulness

The web experience is intentionally a public beta and scholarship demo:

- It does **not** create accounts or claim secure user identity.
- It does **not** save public workout history, readiness, or personal progress.
- Workout and readiness cards are explicitly illustrative.
- The optional coaching profile is stored in the browser, sent only with
  coaching requests, and can be deleted from that browser.
- The public API does not use the local SQLite identity.
- It is educational fitness software, not diagnosis, medical care, emergency
  support, a licensed coach, a physiotherapist, or a dietitian.

## Architecture

```mermaid
flowchart LR
    U[Browser] -->|profile + bounded chat<br/>same-origin JSON| N[Next.js]
    N -->|server-only URL + shared proxy token| A[FastAPI]
    A --> S[Deterministic safety]
    S --> G[LangGraph coach]
    G --> D[Direct coaching]
    G --> R[Trusted local RAG]
    G --> W[Tavily current search]
    G --> O[OpenRouter model]
    R --> M[Cited public metadata]
    W --> M
    O --> Q[Grounding + output guards]
    M --> Q
    Q --> N
    L[Private local Streamlit] --> DB[(Local SQLite)]
    L --> G
```

Why this split:

- The browser receives a narrow, validated contract.
- Provider credentials and the backend address remain server-side.
- The public demo remains stateless for user data.
- Tested Python coaching modules are reused instead of rewritten.
- The private local SQLite workflow is isolated from unauthenticated visitors.

More detail: [architecture](docs/V1_4_ARCHITECTURE.md),
[deployment](docs/DEPLOYMENT.md), and
[scholarship walkthrough](docs/SCHOLARSHIP_DEMO.md).

## Five-minute local setup

Prerequisites:

- Python 3.14.x
- Node.js 20.9 or newer
- Git

```powershell
git clone https://github.com/Mubashir1922009/GymCoachAI-v1.4-public.git
cd GymCoachAI-v1.4-public

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-local.txt

Copy-Item .env.example .env
Copy-Item web\.env.example web\.env.local
```

Add provider credentials only to the ignored root `.env`. Do not add
`NEXT_PUBLIC_` provider variables.

Terminal 1:

```powershell
.\.venv\Scripts\python.exe -m uvicorn api.index:app `
  --host 127.0.0.1 --port 8000
```

Terminal 2:

```powershell
cd web
npm ci
npm run dev
```

Open `http://localhost:3000`. FastAPI health is available locally at
`http://127.0.0.1:8000/api/v1/health`.

### Environment variables

| Variable | Scope | Purpose |
|---|---|---|
| `OPENROUTER_API_KEY` | FastAPI only | AI provider credential |
| `TAVILY_API_KEY` | FastAPI only | Current web-search credential |
| `GYMCOACH_API_URL` | Next.js server only | FastAPI base URL |
| `GYMCOACH_PROXY_SHARED_SECRET` | Both servers | Authenticates the Next.js proxy in public mode |
| `GYMCOACH_PUBLIC_DEMO` | FastAPI | Enables public-mode startup and abuse controls |
| `GYMCOACH_CORS_ORIGINS` | FastAPI | Exact allowed HTTPS frontend origins |
| `GYMCOACH_RUNTIME_DATA_DIR` | FastAPI/local tools | Writable PDF/manifest data root |
| `GYMCOACH_VECTOR_DB_DIR` | FastAPI/local tools | Chroma index path |
| `GYMCOACH_RAG_BACKEND` | FastAPI | `local` or `lightweight` retrieval mode |
| `GYMCOACH_LIGHTWEIGHT_RAG_DIR` | FastAPI | Static vector/index directory |
| `GYMCOACH_LIGHTWEIGHT_MODEL_DIR` | FastAPI | ONNX model/tokenizer directory |
| `FORMSPREE_FORM_ID` | Next.js server only | Private feedback delivery form ID |
| `NEXT_PUBLIC_UMAMI_WEBSITE_ID` | Browser, non-secret | Anonymous Umami site ID |
| `NEXT_PUBLIC_UMAMI_SCRIPT_URL` | Browser, non-secret | HTTPS Umami tracker URL |

The example files document all supported non-secret limits and placeholders.

## Research and evidence

`data/research_pack.json` is a reviewed catalog, not a general downloader.
Only sources marked approved and permission-confirmed can enter the trusted
index. Retrieved items retain source ID, title, publisher, year, evidence type,
population, document hash, and original PDF page.

The browser receives only source metadata that is actually cited in the answer.
It does not receive raw Chroma chunks or raw PDF fallback passages. Numeric
research claims require a nearby matching citation; unsupported citation labels
and known overclaims trigger a conservative source-lead response.

The catalog contains 25 reviewed entries. Local development can continue to
use Chroma, while the Vercel production candidate uses a deterministic static
index and exact-family ONNX query encoder. Both paths preserve the same public
citation metadata contract. See [the source policy](docs/KNOWLEDGE_SOURCE_POLICY.md)
and [the v1.4.1 handoff](docs/V1_4_1_HANDOFF.md).

## Safety and privacy model

- Safety classification runs before routing, retrieval, or paid providers.
- Urgent personal symptoms receive a conservative provider-free response.
- PED dosing, starvation, purging, dehydration, fake citations, and hidden
  prompt/credential extraction are rejected locally.
- Profile, workout, conversation, RAG, and web context are all treated as
  untrusted data.
- Generated answers are checked for high-confidence secret, traceback, internal
  path, hidden-prompt, and dangerous drug-dosage leakage.
- Public API logs use allowlisted categories and request IDs, not full prompts,
  profiles, responses, or exception text.
- The browser profile uses local storage; the no-account API does not persist
  it to SQLite.
- Feedback sends only the fields the user types plus the explicit public-review
  opt-in, and never attaches chat, profile, workout, body, health,
  request-header, or provider data.
- Community reviews are manually approved from a static file and are never
  published automatically.
- Analytics uses an allow-list of event names only, with no event properties,
  cookies, or cross-site identity.

Read the [privacy notice](web/app/privacy/page.tsx),
[demo terms](web/app/terms/page.tsx), and [security policy](SECURITY.md).

## Verification

The verified v1.4.0 baseline passed 695 offline Python tests, Python
compilation, release readiness, ESLint, strict TypeScript, the Next.js
production build, a 26-check loopback smoke harness, and true 390px mobile
acceptance. Those baseline results remain the rollback evidence; they are not a
claim that every v1.4.1 change has passed the same full suite.

The current v1.4.1 checkpoint has passed:

- **37/37** focused lightweight-retrieval, feedback/analytics, API, and release-readiness tests;
- **10/10** focused retrieval relevance/fallback cases;
- changed Python-file compilation;
- TypeScript syntax transpilation for changed TypeScript/TSX sources.

A clean local `npm ci`, ESLint, strict TypeScript, Next.js production build,
production dependency audit, Vercel function-bundle measurement, and live smoke
test remain release gates.

Offline Python:

```powershell
$env:PYTHON_DOTENV_DISABLED='1'
$env:OPENROUTER_API_KEY=''
$env:TAVILY_API_KEY=''
$env:PYTHONDONTWRITEBYTECODE='1'

.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -q
.\.venv\Scripts\python.exe -m core.runtime
.\.venv\Scripts\python.exe -m core.release_check
.\.venv\Scripts\python.exe -m core.evaluation_runner status
```

Frontend:

```powershell
cd web
npm ci
npm run lint
npm run typecheck
npm run build
npm run audit:production
```

The included CI workflow is configured to run the same offline Python and
frontend gates without provider keys.
Live evaluation is quota-consuming and never automatic:

```powershell
.\.venv\Scripts\python.exe -m core.evaluation_runner live --confirm-live
```

## Repository privacy and licensing

Secrets, local databases, downloaded PDFs, the heavyweight Chroma index, logs,
evaluation reports, virtual environments, dependencies, and build output are
ignored. The approved lightweight static index and ONNX assets are tracked with
checksums and model/source documentation.
One approved CC BY 4.0 research PDF is tracked with attribution in
`data/pdfs/LICENSES.md`; every other downloaded research file stays local.

This public repository starts from a sanitized root commit and contains no
inherited private-development history. Credentials that might have appeared in
that private history were rotated before publication.

No open-source license has been chosen. The project is temporarily marked
**all rights reserved**; third-party components retain their own licenses.

## Honest limitations

- No authentication, public accounts, or server-side user persistence.
- Web plan generation, readiness check-ins, workout logging, and progress
  analytics are not implemented; those cards are demonstrations.
- In-memory rate limiting is per backend process and should be paired with
  hosting-platform edge controls.
- A timeout cannot forcibly terminate an already-running Python worker thread;
  provider deadlines and a bounded semaphore limit the impact.
- Citation guards validate labels and selected claim patterns; they are not a
  formal proof of scientific entailment.
- The heavyweight local Chroma index is not committed; the approved lightweight static index and its checksummed manifest are deployment assets in the release candidate.
- Live AI quality still requires the explicit 20-case provider evaluation and
  human fitness/safety review.
- Legacy Streamlit is richer than the web demo and remains a private local tool.

## Roadmap

1. Complete owner-approved production deployment and smoke testing.
2. Add durable distributed edge rate limiting if public traffic grows.
3. Add authentication only with real user isolation, deletion, and privacy
   controls.
4. Bring structured plan generation and logging to the web without shared
   SQLite state.
5. Expand evaluator coverage and expert review rather than making medical or
   performance guarantees.

See [the release checklist](docs/RELEASE_CHECKLIST.md) for the exact launch
gate and [CHANGELOG.md](CHANGELOG.md) for shipped behavior.
