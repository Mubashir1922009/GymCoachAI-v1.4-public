# GymCoachAI v1.4.1 deployment

## Chosen launch topology

The v1.4.1 candidate targets two Vercel Hobby projects from the same sanitized
repository:

- **Frontend project:** Next.js, root directory `web/`.
- **Backend project:** FastAPI, repository root, using the lightweight root
  `requirements.txt`, the static index in `data/lightweight_rag`, and
  the ONNX model in `models/all-MiniLM-L6-v2-onnx`.
- **User data:** stateless public API; no public SQLite mount.
- **Feedback:** same-origin Next.js route forwarding only allow-listed fields to
  a free Formspree form.
- **Analytics:** optional Umami Cloud configuration using public site metadata
  and property-free custom events.

This topology is not considered deployable until a clean Vercel build measures
the complete uncompressed Python function below the current platform limit and
confirms the build-time limit. No paid fallback is authorised. The local
Chroma/SentenceTransformer workflow remains the development and index-export
path; it is not installed in the Vercel production function.

## Optional heavyweight container fallback (not authorised for this release)

Build locally:

```powershell
docker build -f Dockerfile.api -t gymcoachai-api:1.4.1 .
```

Run a credential-free degraded check:

```powershell
docker run --rm -p 8000:8000 `
  -e PYTHON_DOTENV_DISABLED=1 `
  -e GYMCOACH_PUBLIC_DEMO=0 `
  gymcoachai-api:1.4.1
```

The container runs one Uvicorn process without reload and listens on
`0.0.0.0:8000`.

## Optional container secret/configuration values

Set in the hosting platform, never in source:

```text
PYTHON_DOTENV_DISABLED=1
OPENROUTER_API_KEY=<secret>
TAVILY_API_KEY=<secret>
GYMCOACH_PUBLIC_DEMO=1
GYMCOACH_PROXY_SHARED_SECRET=<same random 32+ character secret as Next.js>
GYMCOACH_CORS_ORIGINS=https://<frontend-host>
GYMCOACH_API_TIMEOUT_SECONDS=90
GYMCOACH_MAX_REQUEST_BODY_BYTES=32768
GYMCOACH_RATE_LIMIT_REQUESTS=12
GYMCOACH_RATE_LIMIT_WINDOW_SECONDS=60
GYMCOACH_MAX_CONCURRENT_REQUESTS=4
GYMCOACH_RUNTIME_DATA_DIR=/var/lib/gymcoach/data
GYMCOACH_VECTOR_DB_DIR=/var/lib/gymcoach/vector_db
```

Generate the proxy secret using a trusted password/secret generator. Do not
paste it into logs, tickets, screenshots, or `NEXT_PUBLIC_` variables.

Use the host's `PORT` override if required:

```text
python -m uvicorn api.index:app --host 0.0.0.0 --port $PORT
```

## Optional heavyweight Chroma volume initialization

This section applies only to a future owner-approved heavyweight container
deployment. It is not used by the no-billing v1.4.1 Vercel candidate. For that
fallback, mount persistent storage at `/var/lib/gymcoach` and run a controlled
one-off initialization in the same runtime/volume:

```text
python -m core.research_pack install --build
python -m core.research_pack verify
python -m core.knowledge_manager status
```

Before doing so:

1. independently confirm each deployed source's download/processing permission;
2. do not add downloaded PDFs or the generated index to Git;
3. confirm the manifest has nonzero source/chunk counts;
4. restart the API and verify `/api/v1/health` reports the trusted index;
5. prewarm one stable research query and confirm model/index initialization
   completes within the deployment watchdog;
6. ask one research question and confirm the response labels match its public
   metadata;
7. configure the host to restart an unhealthy or stuck single API process.

If the index is absent or invalid, the service remains safely degraded but does
not meet the full launch acceptance criteria.

## Vercel lightweight FastAPI backend

Create a separate Vercel project rooted at the repository root only after the
bundle gate passes. The production dependency installation uses root
`requirements.txt`, which is byte-identical to the auditable
`requirements-vercel.txt`. Heavy local, index-building, CI, and container
dependencies live in `requirements-local.txt` and are excluded from Vercel.

The Vercel path selects the supported Python 3.14 minor with
`.python-version`. Do not pin an exact 3.14 patch: Vercel's build and function
images can carry different installed patch releases, and runtime-managed
Python downloads are disabled. The heavyweight container remains
independently pinned to Python 3.14.6.

`vercel.json` rewrites `/api/v1/:path*` to the single `api/index.py` function
so FastAPI receives the original versioned API path while Vercel retains one
auditable function bundle.

The default 50-second API envelope and 25-second answer-provider deadline keep
safe provider fallback inside the 60-second Hobby function duration.

Required server-only configuration:

```text
PYTHON_DOTENV_DISABLED=1
OPENROUTER_API_KEY=<secret>
TAVILY_API_KEY=<secret>
GYMCOACH_PUBLIC_DEMO=1
GYMCOACH_RAG_BACKEND=lightweight
GYMCOACH_PROXY_SHARED_SECRET=<same random 32+ character secret as Next.js>
GYMCOACH_CORS_ORIGINS=https://<frontend-host>
```

Measure the generated function, including transitive dependencies, source,
model, tokenizer, and static index. Do not deploy if it exceeds the platform
limit or imports any heavyweight local-RAG package.

## Vercel frontend

Create a Vercel project only after public-deployment approval.

Configuration:

```text
Root Directory: web
Framework: Next.js
Install Command: npm ci
Build Command: npm run build
Node.js: 20.9 or newer
```

Server-only environment variables:

```text
GYMCOACH_API_URL=https://<backend-host>
GYMCOACH_PROXY_SHARED_SECRET=<same backend secret>
FORMSPREE_FORM_ID=<private form identifier>
```

Optional public, non-secret analytics configuration:

```text
NEXT_PUBLIC_UMAMI_WEBSITE_ID=<website UUID>
NEXT_PUBLIC_UMAMI_SCRIPT_URL=https://cloud.umami.is/script.js
```

Never create `NEXT_PUBLIC_OPENROUTER_API_KEY`,
`NEXT_PUBLIC_TAVILY_API_KEY`, `NEXT_PUBLIC_GYMCOACH_API_URL`, or a public proxy
token.

The Next.js function needs enough duration for the configured backend timeout.
Review current Vercel function limits before launch:
<https://vercel.com/docs/functions/limitations>.

Create a Vercel WAF rate-limit rule for `POST /api/coach` before making the demo
public. The application forwards `X-Forwarded-For` only when Vercel's trusted
runtime marker is present; Vercel documents that it overwrites this header to
prevent spoofing. Other frontend hosts deliberately share one conservative
backend bucket until an equivalent trusted edge identity is configured.

The Next.js health proxy calls the authenticated `/api/v1/readiness` route.
This prevents a green UI state when the frontend and backend proxy secrets do
not match; `/api/v1/health` remains a non-secret service/status endpoint.

## Production verification

Before adding live URLs to the README:

1. Confirm backend health is HTTPS and contains only readiness booleans/version.
2. Confirm a direct public `/api/v1/coach` call without the proxy token returns
   `401`.
3. Confirm the browser calls only the same-origin Next.js `/api/coach` route.
4. Confirm provider keys and the proxy secret do not appear in HTML, JavaScript,
   network responses, console output, or logs.
5. Run every item in `docs/RELEASE_CHECKLIST.md` section 9.
6. Record the public frontend and backend health URLs only after all smoke checks
   pass.
7. Verify a feedback submission is privately delivered and records the explicit
   public-review consent choice.
8. Verify analytics sends only allow-listed event names and no custom properties.

## Rollback

- Vercel: redeploy the last known-good saved deployment.
- Backend: redeploy the previous immutable Git commit/container tag.
- Index: preserve the previous validated lightweight index/model artifacts and
  checksums until a new build completes; never activate a partial export.
- Credentials: rotate immediately if exposure is suspected. A code rollback
  does not revoke a leaked key.
