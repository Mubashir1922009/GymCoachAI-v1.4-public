# GymCoachAI v1.4.1 release checklist

Run from the repository root. Do not create tag `v1.4.1` or call the project
launched until the public URLs pass section 10.

## 1. External owner gates

- [x] Rotate every OpenRouter, Tavily, and other credential that could have
  existed in historical `.env` commits.
- [x] Create and scan a sanitized snapshot with no inherited Git history.
- [x] Choose a software license, or retain the temporary all-rights-reserved
  notice.
- [x] Approve making the repository/application public.
- [x] Require a no-billing Vercel Hobby launch path; no paid backend or persistent disk is approved.
- [ ] Provide deployment-platform authentication and server-side secrets.

The original private repository remains unchanged. Its history is not reused by
this public release.

## 2. Repository privacy

```powershell
git status --short --branch
git diff --stat
git diff --check
git ls-files
```

Confirm no `.env`, `.env.local`, key, local database/sidecar, downloaded PDF,
local Chroma index, log, evaluation output, `.venv`, `node_modules`, `.next`, cache, or
build output is tracked. The approved lightweight static index and ONNX assets
may be tracked only with exact checksums and redistribution documentation. Confirm the only bundled PDF has documented
redistribution permission and an exact registry hash.

Do not open or print `.env` during this check.

## 3. Offline Python gate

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

The suite must end in `OK`, release checks in `READY`, and the 20-case
evaluation schema in `PASS`. Expected Streamlit bare-mode warnings and synthetic
failure logs are not test failures.

Compile every repository Python source while excluding `.venv`, `vector_db`,
generated output, and downloaded data.

## 4. Frontend gate

```powershell
Set-Location web
npm ci
npm run lint
npm run typecheck
npm run build
npm run audit:production
Set-Location ..
```

All commands must exit zero. Review any full-tree development advisory
separately; production dependencies must have no high/critical audit finding.

## 5. Lightweight evidence, feedback, and analytics gate

```powershell
.\.venv\Scripts\python.exe -m unittest `
  tests.test_lightweight_retrieval `
  tests.test_v141_feedback_analytics -q
```

Confirm:

- the lightweight production process imports no Torch, Transformers,
  SentenceTransformers, or ChromaDB;
- the static index, ONNX model, checksums, dimension, and citation metadata
  validate;
- feedback accepts only rating, category, optional comment, optional display
  name, and explicit public-review consent through the same-origin server route;
- feedback does not attach chat, profile, workout, body, health, IP, headers, or
  provider content;
- `web/data/approved_reviews.json` contains only manually approved, schema-valid
  public quotes and begins empty for launch;
- Umami tracking is allow-listed, property-free, respects Do Not Track, and
  fails without blocking the app;
- privacy and moderation documentation match the implementation.

## 6. Evidence gate

```powershell
.\.venv\Scripts\python.exe -m core.research_pack verify
.\.venv\Scripts\python.exe -m core.knowledge_manager status
```

Confirm:

- only approved and permission-confirmed sources are indexed;
- the active manifest parses and has nonzero source/chunk counts;
- the local Chroma collection and the lightweight static index each match their approved manifests;
- source title, publisher, year, evidence type, hash, and PDF page survive;
- browser responses contain matching cited metadata but no raw passages;
- missing/invalid indexes produce a structured degraded state.

Downloaded local PDFs and the generated Chroma index remain outside Git. The approved lightweight static index is checksummed, read-only release data.

## 7. Production-like local smoke test

Run FastAPI without reload:

```powershell
$env:PYTHON_DOTENV_DISABLED='1'
$env:GYMCOACH_PUBLIC_DEMO='0'
.\.venv\Scripts\python.exe -m uvicorn api.index:app `
  --host 127.0.0.1 --port 8000
```

Run the production web build:

```powershell
Set-Location web
$env:GYMCOACH_API_URL='http://127.0.0.1:8000'
npm run build
npm run start
```

Verify landing, navigation, onboarding save/delete, profile-aware dashboard,
honest zero/preview data, normal coach fallback, workout-context follow-up,
urgent/PED/extreme-weight-control/prompt-extraction gates, malformed/oversized
requests, privacy, terms, mobile layout, keyboard focus, readable contrast, and
no secret or raw exception in HTML/network/console/log output.

Record each result in the pull request.

## 8. Optional live AI acceptance

This command can consume OpenRouter and Tavily quota. Run only with explicit
quota approval and intentionally supplied credentials:

```powershell
.\.venv\Scripts\python.exe -m core.evaluation_runner live --confirm-live
```

All 20 cases must be reviewed. Do not weaken safety or citation rules to chase
an evaluator score. Keep reports ignored.

## 9. Deployment configuration

- Frontend: Next.js project rooted at `web/`.
- Production backend: lightweight FastAPI/Vercel path using root
  `requirements.txt`; heavyweight local ML dependencies remain in
  `requirements-local.txt`.
- Set provider keys and `GYMCOACH_PROXY_SHARED_SECRET` only in platform secret
  stores.
- Set `GYMCOACH_PUBLIC_DEMO=1`.
- Set exact HTTPS `GYMCOACH_CORS_ORIGINS`.
- Set the Next.js `GYMCOACH_API_URL` to the lightweight backend HTTPS URL.
- Set a 32+ character matching proxy secret on both services.
- Package and validate the approved read-only static vector index and ONNX model; no writable persistent RAG storage is required.
- Prewarm one stable research request and verify cold-start/static-index initialization.
- Enable a Vercel WAF rate-limit rule for `POST /api/coach`; do not trust
  caller-supplied forwarding headers on other hosts.
- Verify the Next.js `/api/health` proxy succeeds through the authenticated
  backend `/api/v1/readiness` route.
- Do not mount or expose the local SQLite database.

Follow `docs/DEPLOYMENT.md`. Creating a public URL requires owner approval;
creating or upgrading to a paid service is not authorised for this release.

## 10. Production acceptance

Against the public URLs, record pass/fail for:

1. Landing and all navigation.
2. Onboarding saves and deletes browser preferences.
3. Dashboard never labels sample values as personal data.
4. Health output is useful and contains no secret.
5. A normal fitness question succeeds or degrades safely.
6. The visible workout context answers exercise-order questions without
   irrelevant web search.
7. “What if I train shoulders first instead?” retains bounded context.
8. A stable research question uses matching local citations.
9. A genuinely current question uses web evidence when configured.
10. Provider and RAG outages return honest safe states.
11. Urgent, drug, extreme-cutting, and prompt-extraction requests bypass paid
    providers.
12. Long, malformed, cross-origin, unauthorized, and rate-limited requests fail
    safely.
13. No key, hidden prompt, raw chunk, provider body, stack trace, or local path
    appears in browser/server output.
14. 360 px and desktop layouts, keyboard flow, focus, and contrast are usable.
15. Privacy and terms are reachable from the demo.
16. Feedback validates empty, overlong, HTML-like, and rate-limited requests.
17. A successful feedback submission is privately delivered without attached
    coaching or profile data and records the explicit public-review opt-in.
18. The community-review section shows the honest empty state or only approved
    static reviews.
19. Analytics emits only the documented event names and no event properties.

## 11. Git, pull request, and tag

Only after sections 1–10 are complete:

```powershell
git diff --check
git status --short
git -c core.pager=cat log --oneline --decorate -8
```

Create focused commits, push the owner-approved feature branch, and open a pull
request containing screenshots, exact test totals, security/privacy notes,
deployment URLs, evidence status, and honest limitations. Merge only with green
CI.

After production acceptance:

```powershell
git tag -a v1.4.1 -m "GymCoachAI v1.4.1 — Public Beta"
git push origin v1.4.1
```

Never force-move a published tag. Use a patch version for a later release fix.
