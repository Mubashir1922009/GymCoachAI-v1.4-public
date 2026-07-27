# GymCoachAI v1.4.0 — Public Beta / Scholarship Demo

GymCoachAI is a no-account educational fitness-coaching demo that combines
human-style conversation, deterministic safety gates, and inspectable research
metadata without pretending to be medical software or a finished commercial
platform.

> **Release status:** history-free v1.4.0 public-beta release candidate. Local
> code, security, build, and mobile gates pass. Hosting URLs and production
> smoke results will be added only after the deployed services pass acceptance.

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

- Python 3.14.6
- Node.js 20.9 or newer
- Git

```powershell
git clone https://github.com/Mubashir1922009/GymCoachAI.git
cd GymCoachAI

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

Copy-Item .env.example .env
Copy-Item web\.env.example web\.env.local
```

Add provider credentials only to the ignored root `.env`. Do not add
`NEXT_PUBLIC_` provider variables.

Terminal 1:

```powershell
.\.venv\Scripts\python.exe -m uvicorn api.main:app `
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

The catalog contains 25 reviewed entries, but generated PDFs and the Chroma
index are intentionally ignored. A deployment must build and verify its own
approved index or report a degraded research state honestly. See
[the source policy](docs/KNOWLEDGE_SOURCE_POLICY.md).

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

Read the [privacy notice](web/app/privacy/page.tsx),
[demo terms](web/app/terms/page.tsx), and [security policy](SECURITY.md).

## Verification

Latest local acceptance on 2026-07-27 against the sanitized v1.4.0 release
snapshot:

- Python 3.14.6 offline discovery: **695 passed, 0 failed, 0 errors**.
- In-memory Python compilation: **109/109 repository files passed**.
- Release readiness: **7/7 checks passed — READY**.
- Evaluation dataset: **20 cases, schema PASS**; live provider evaluation was
  deliberately not run.
- ESLint and strict TypeScript: **passed**.
- Next.js 16.2.12 production build: **passed**, with all seven app pages/routes
  generated or compiled.
- Production-like loopback HTTP smoke harness: **26/26 checks passed**.
- True mobile emulation: **390px layout and scroll widths matched**, with no
  horizontal overflow.

These are local results, not remote CI or production-deployment claims.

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

Secrets, local databases, downloaded PDFs, vector indexes, logs, evaluation
reports, virtual environments, dependencies, and build output are ignored.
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
- The complete 25-source RAG index is a deployment artifact, not committed data.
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
