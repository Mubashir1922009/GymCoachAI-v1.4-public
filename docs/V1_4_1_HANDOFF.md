# GymCoachAI v1.4.1 continuation handoff

## Checkpoint status

This is a tested experimental checkpoint on
`feature/v1.4.1-lightweight-vercel`. It is not a v1.4.1 release and has not
been deployed. Application identity intentionally remains 1.4.0 until every
release gate passes.

The v1.4.0 public baseline remains recoverable on `main` at
`6eda9c24e158a27826975898501aa26996afb835`. The original private development
repository was not modified.

## Completed work

- Added a separate `lightweight` retrieval backend selected by
  `GYMCOACH_RAG_BACKEND`; `local` remains the default.
- Preserved ChromaDB, SentenceTransformers, Transformers, Torch, ingestion,
  research-pack installation, and local index-building code.
- Exported the approved 7,541-chunk Chroma index from a temporary copy into a
  deterministic, read-only static index.
- Added an ONNX Runtime query encoder using the same
  `sentence-transformers/all-MiniLM-L6-v2` model family.
- Added checksum, schema, model, dimension, finite-value, row-order, and safe
  artifact-path validation.
- Added cosine ranking with bounded candidate selection and retained the
  existing reranking, citation, grounding, and public-source contracts.
- Fixed a whole-word category-matching defect (`paint` no longer matches
  `pain`) and added a conservative fallback for uncategorized questions with
  less than 25% lexical support.
- Added a Vercel-only requirements file that does not list Torch,
  Transformers, SentenceTransformers, or ChromaDB.
- Proved the production query path does not import those four heavy packages.

## Embedding architecture

- Production model: `sentence-transformers/all-MiniLM-L6-v2`
- Approved document-vector model revision:
  `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`
- ONNX export revision:
  `94ea1512acaefbfe2e255b2d2ea4bf0d9d7b3dc3`
- ONNX runtime file: `model_quint8_avx2.onnx`
- ONNX SHA-256:
  `b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21`
- Dimension: 384
- Token limit: 256
- Pooling: attention-mask mean pooling
- Normalization: L2
- Numerical compatibility: five representative queries produced cosine
  similarity from 0.990714 to 0.994206 against the existing PyTorch encoder.

This is a local ONNX runtime. It requires no embedding provider, credential,
quota, billing account, network call, or persistent write.

## Static index

Directory: `data/lightweight_rag`

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `vectors.npy` | 11,583,104 | `41e67eae94896beabea597ff6ac4ba9ad9761b71a24b460021db7bc122a8e53a` |
| `chunks.jsonl` | 11,141,525 | `56cf87d70b619bb9d58da0b2fe0683af0600f004478969bb1db9e2a9d5567714` |
| `manifest.json` | 688 | `ff1ce8c3c61684bb6eccd679d080b4302168535ea026de340a1635321f2267d4` |

The matrix is row-major NumPy float32, shape `(7541, 384)`, L2-normalized.
Each JSONL record has the aligned row number, stable chunk ID, passage text,
and a deliberately reduced trusted metadata set. The manifest records model,
revision, dimension, metric, source fingerprint, and artifact checksums.
Two independent exports were byte-for-byte identical for all three files.

Passages are used only as internal grounded prompt context. Browser/API source
responses continue to expose citation metadata, not raw passages.

## Retrieval-quality results

Ten focused cases covered hypertrophy, strength, exercise order, progressive
overload, recovery, protein, citation use, an ambiguous training question, and
two unsupported non-fitness questions.

- Relevance/fallback gate: 10/10 after the whole-word and weak-overlap fixes.
- Required threshold: at least 90%.
- Mean final-result ID overlap with Chroma in the comparison run: 0.85.
- Citation metadata failures: 0.
- Raw-passage API leakage failures: 0.
- ONNX embedding dimension failures: 0.
- Median lightweight retrieval latency after warm startup: approximately
  49 ms on the local test machine.
- Production smoke: 3/3 protein results were `nutrition_general`, with complete
  citation fields.

Do not claim identical Chroma ranking. The quantized ONNX path passed the
defined relevance floor but intentionally has small numeric differences.

## Production dependency split

`requirements.txt` remains the heavyweight local/development and index-building
environment.

`requirements-vercel.txt` currently lists the direct lightweight runtime
dependencies:

- FastAPI
- LangGraph
- NumPy
- ONNX Runtime
- OpenAI
- Pydantic
- python-dotenv
- Tavily
- tokenizers

Before deployment, install this file into an empty target, inspect the full
transitive dependency tree, and verify that no Torch, Transformers,
SentenceTransformers, or ChromaDB package is present.

## Feedback architecture

Not implemented in this checkpoint.

The verified no-billing candidate is Formspree Free, called only through a
server-side Next.js route. Current documented limits are 50 submissions per
month and 30 days of dashboard submission history. It requires the owner to
create the free form and configure its identifier in Vercel. Implement:

- 1–5 rating, approved category enum, optional 1,000-character comment, and
  optional 60-character display name.
- Server-side trimming, plain-text handling, allow-list validation, body limit,
  in-memory abuse throttling, timeout, and sanitized errors.
- A fixed outbound payload containing only those four fields. Never attach
  chat, answers, profile, workout, body, health, IP, headers, or provider data.
- Clear success/failure UI in dashboard and footer.
- Documentation of the provider's retention and quota limitations.

Required server-only environment name: `FORMSPREE_FORM_ID`.

## Moderated review workflow

Not implemented in this checkpoint.

1. Feedback arrives privately in Formspree.
2. The owner manually reviews it.
3. The owner manually copies only an approved display name, rating, category,
   short review text, and approval date into `data/approved_reviews.json`.
4. A schema validator rejects unknown/private fields and HTML-like content.
5. The frontend renders only that reviewed static file.
6. With an empty array it must show:
   `No community reviews yet — be the first to share feedback.`

Never copy email, IP, profile, body, health, chat, workout, or hidden provider
fields. Do not seed testimonials.

## Analytics architecture

Not implemented in this checkpoint.

Vercel Hobby Web Analytics was rejected for this release because the current
Hobby plan does not include custom events. The verified candidate is Umami
Cloud Hobby: it is free, supports custom events, uses no cookies, and documents
anonymous collection. Owner account/site creation is required.

Implement a single allow-listed helper that accepts only:

- `homepage_viewed`
- `onboarding_started`
- `onboarding_completed`
- `dashboard_viewed`
- `coach_question_submitted`
- `coach_answer_succeeded`
- `coach_answer_failed`
- `evidence_panel_opened`
- `feedback_form_opened`
- `feedback_submitted`

Send event names only—no event properties. Never call `identify`. Configure
Do Not Track, exclude query strings/hashes, and fail silently if unavailable.
The Umami website ID and script URL are public client configuration, not
credentials:

- `NEXT_PUBLIC_UMAMI_WEBSITE_ID`
- `NEXT_PUBLIC_UMAMI_SCRIPT_URL`

Update the privacy page with the exact anonymous event list, Umami's
cookie-free behavior, aggregate browser/device/country limitations, Do Not
Track behavior, and the fact that analytics failure never blocks the app.

## Test results

Completed:

- 8 lightweight-specific unit tests.
- 37 focused retrieval, grounding, RAG-contract, and lazy-service tests before
  the final two threshold assertions; rerun the combined command below.
- Exact-model ONNX/PyTorch numerical comparison.
- Ten-case focused relevance/fallback gate.
- Static export determinism.
- Lightweight production-path smoke.
- Confirmed no Chroma, Torch, Transformers, or SentenceTransformers import in
  the production retrieval process.

The full 695-test suite was not run, as instructed.

## Bundle measurement

Not yet measured. Do not deploy until a clean `requirements-vercel.txt`
installation and `vercel build` produce a complete uncompressed Python
function below 500 MB. The preferred acceptance target is below 400 MB.
Measure the actual `.vercel/output/functions/**/*.func` contents, including
code, model, index, and transitive dependencies.

## Remaining work

1. Run the exact focused commands below and commit this retrieval checkpoint.
2. Implement feedback and its focused tests.
3. Implement the empty approved-review file, validator, UI, and moderation
   documentation.
4. Implement allow-listed Umami events and privacy documentation.
5. Run focused backend/frontend safety, API, follow-up-memory, lint, strict
   TypeScript, compilation, and release-readiness checks.
6. Only after all feature gates pass, update identity consistently to 1.4.1.
7. Install slim dependencies into a clean target and inspect the dependency
   closure.
8. Run `vercel build`, measure the uncompressed function, and inspect output
   for secrets and excluded heavy packages.
9. Deploy only if all gates pass and owner-supplied provider/Vercel
   configuration is available.
10. Do not merge, tag, or create a release before live acceptance passes.

## Known risks

- AVX2 support must be confirmed in Vercel's Python runtime during preview.
- The final transitive bundle size is unknown.
- Formspree and Umami require owner-created free accounts/configuration.
- Formspree Free retention is not permanent archive storage; owner email
  delivery/manual moderation is the durable workflow.
- Umami Cloud's exact Hobby usage ceiling should be rechecked immediately
  before enabling it.
- In-memory feedback rate limiting is per warm function instance and is only
  one abuse-control layer.

## Exact next commands

PowerShell, from the public repository:

```powershell
$env:PYTHON_DOTENV_DISABLED='1'
$env:OPENROUTER_API_KEY=''
$env:TAVILY_API_KEY=''

C:\Users\HP\Downloads\GymCoachAI\.venv\Scripts\python.exe -m unittest `
  tests.test_lightweight_retrieval `
  tests.test_rag_retrieval `
  tests.test_rag `
  tests.test_grounding_guards `
  tests.test_lazy_services `
  -q

C:\Users\HP\Downloads\GymCoachAI\.venv\Scripts\python.exe -m py_compile `
  core/lightweight_retrieval.py `
  core/knowledge_retrieval.py `
  tools/export_static_index.py `
  tools/rag.py `
  api/service.py `
  config/settings.py

git diff --check
git status --short --branch
```

## Exact continuation prompt

> Continue GymCoachAI v1.4.1 from the latest commit on
> `feature/v1.4.1-lightweight-vercel`. Read
> `docs/V1_4_1_HANDOFF.md` completely before acting. Preserve `main` at the
> v1.4.0 rollback point and do not modify the original private development
> repository. Do not redo the retrieval migration or full audit. Verify the
> recorded focused checks, then implement the remaining work in order:
> server-proxied Formspree Free feedback, static manually approved reviews,
> allow-listed property-free Umami Cloud Hobby events, focused tests, version
> 1.4.1 identity, clean slim-dependency inspection, and Vercel bundle
> measurement. Stop for owner account/site identifiers when required. Do not
> deploy, merge, tag, release, enable billing, or purchase anything unless every
> documented gate passes.
