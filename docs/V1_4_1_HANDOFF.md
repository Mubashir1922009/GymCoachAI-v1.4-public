# GymCoachAI v1.4.1 continuation handoff

## Checkpoint status

This is a tested experimental checkpoint on
`feature/v1.4.1-lightweight-vercel`. It is not a v1.4.1 release and has not
been deployed. The working branch now uses pre-release identity 1.4.1, but it
must not be tagged or called launched until every release gate passes.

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
- Preserved and verified the follow-up strength-intent fix: “How do I get
  stronger?” now maps to the strength category through the whole-word terms
  `stronger` and `strengthen`.
- Added a Vercel-only requirements file that does not list Torch,
  Transformers, SentenceTransformers, or ChromaDB.
- Proved the production query path does not import those four heavy packages.
- Implemented server-proxied feedback, manual static review moderation,
  property-free analytics events, privacy/terms updates, and v1.4.1
  pre-release identity.

## Working-tree reconciliation

The accidental nested `GymCoachAI-v1.4-public` directory was reconciled before
any commit:

- All 38 nested files were compared against the real repository root by path
  and SHA-256.
- 37 intended newer or missing files were merged into the root: the feedback,
  moderation, approved-review, analytics, privacy, terms, version, release
  documentation, tests, frontend lockfile, and workflow patches.
- The nested `core/knowledge_retrieval.py` was an exact duplicate of the
  already-modified root file, including the strength-intent fix, so it was not
  copied.
- No nested file was silently discarded as conflicting source. The reconciled
  nested container and the temporary 140,507,533-byte
  `.vercel-python-test` dependency-measurement directory were then removed.
- The root knowledge-retrieval file retained SHA-256
  `47d59bbee993e78d9c235127cb95bde34d42a40451937b94755bee802c0373d2`.

No source work was lost, and the original private development repository was
not read from, written to, committed, or otherwise changed during the repair.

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

`requirements-local.txt` preserves the heavyweight local/development,
container, CI, and index-building environment.

Root `requirements.txt` and the audit mirror `requirements-vercel.txt` list the
same direct lightweight runtime dependencies:

- FastAPI
- LangGraph
- NumPy
- ONNX Runtime
- OpenAI
- Pydantic
- python-dotenv
- Tavily
- tokenizers

A clean Windows Python 3.14 target installation contained 4,736 files and
140,507,618 uncompressed bytes. It contained no Torch, Transformers,
SentenceTransformers, or ChromaDB distribution. An isolated production-path
smoke imported the app, loaded the index, returned three complete citations,
and imported none of those four packages.

## Feedback architecture

Implemented as a same-origin Next.js server route backed by Formspree when
`FORMSPREE_FORM_ID` is configured. The browser can send only rating, category,
optional comment, optional display name, and an explicit
`allow_public_review` choice. The route enforces JSON/body limits, validation,
plain-text handling, a provider timeout, sanitized errors, and a per-warm-instance
hashed-client throttle. It never attaches chat, profile, workout, body, health,
request-header, or provider content.

The verified no-billing candidate is Formspree Free. The owner still needs to
create the form and configure its identifier in Vercel. Provider quota and
retention limits must be rechecked immediately before launch.

## Moderated review workflow

Implemented with `web/data/approved_reviews.json` and a strict schema validator.
The file starts empty and the UI shows the honest empty state. Nothing is
published automatically. A quote may be added only when the submission's
`allow_public_review` value is true and the quote contains no sensitive or
identifying information. Exact steps are in `docs/FEEDBACK_MODERATION.md`.

## Analytics architecture

Implemented with an allow-listed, property-free Umami helper. Automatic page
tracking is disabled; only the ten documented event names can be sent. The
script is configured to respect Do Not Track and exclude URL query strings and
hashes. Analytics failure never blocks the product. No chat, AI answer, profile,
workout, body, health, name, email, provider payload, or credential fields are
sent as event properties.

The owner still needs to create a no-billing Umami Cloud site and configure:

- `NEXT_PUBLIC_UMAMI_WEBSITE_ID`
- `NEXT_PUBLIC_UMAMI_SCRIPT_URL`

## Test results

Completed in the v1.4.1 checkpoint and follow-up patch with provider
credentials disabled:

- 8 lightweight retrieval unit tests passed.
- 9 feedback/analytics/review/version static contract tests passed.
- Initial handoff command: **17/17 passed**.
- Expanded retrieval, RAG, grounding, routing, safety, API, bridge, lazy
  services, feedback/analytics, and release-readiness suite: **151/151 passed**.
- Post-dependency-split focused suite: **36/36 passed**.
- Final single-entrypoint Vercel contract suite: **10/10 passed**.
- Ten-case retrieval relevance/fallback gate: **10/10 passed**.
- Mean final-result overlap with Chroma: **0.85**.
- Citation metadata failures: **0**.
- Raw-passage API leakage failures: **0**.
- Repository Python compilation passed with generated/dependency directories
  excluded.
- Clean frontend `npm ci`, ESLint, strict TypeScript, Next.js production build,
  and production dependency audit all passed; the audit reported 0
  vulnerabilities.
- Release readiness: **7/7 passed — READY** in the verified slim inspection
  environment.

The full 695-test suite was not rerun, as instructed.
The prior 695-test result belongs to the v1.4.0 baseline and remains rollback
evidence, not a claim about the complete v1.4.1 candidate.

## Bundle measurement

Vercel CLI 58.0.0 with `@vercel/python` 6.53.0 completed a local production
build successfully after the duplicate `api/index.py` entrypoint was removed
and the include/exclude configuration was applied directly to the existing
supported `api/index.py` catch-all entrypoint.

- Pre-optimization closure reported by the successful build: **295.44 MiB**.
- Final `api/index.func`: **216,959,182 bytes (206.91 MiB)** across 1,255 files.
- Acceptance: below the project’s preferred 400 MB target, below Vercel’s
  documented 500 MB uncompressed limit, and accepted by the builder’s internal
  225 MiB standard-function packing ceiling.
- Runtime: Python 3.14, x86_64, 60-second maximum duration.
- The builder externalized compatible public dependencies and bundled NumPy,
  ONNX Runtime, and Tiktoken; therefore preview acceptance must measure cold
  start and confirm runtime dependency installation is reliable.
- Exact top-level package scan found no Torch, Transformers,
  SentenceTransformers, or ChromaDB distribution. The only directory named
  `transformers` is ONNX Runtime’s own internal utility subdirectory.
- No database, SQLite/WAL/SHM file, log, PDF corpus, `.env`, vector database,
  virtual environment, `node_modules`, or `.next` artifact was present.
- Recognizable credential-prefix scanning found only the intentional regular
  expressions in secret-redaction/release-check source; no credential value
  was found.

Local post-index-query memory observation was 169,603,072 peak bytes
(approximately 161.7 MiB), well below the 2 GiB Hobby function memory limit.
Live Vercel memory and cold-start behavior remain preview gates.

## Remaining work

1. Owner creates the no-billing Formspree form and Umami Cloud site and
   supplies/configures their identifiers through Vercel environment controls.
2. Configure the required provider keys and proxy secret through Vercel
   protected environment controls; never put their values in files or chat.
3. Deploy a preview only after those environment gates are complete.
4. Verify AVX2/ONNX startup, runtime dependency installation, readiness,
   authenticated proxy behavior, safety/refusal behavior, feedback, analytics,
   and mobile acceptance in preview.
5. Inspect preview logs for secret values, authorization data, raw prompts,
   provider payloads, tracebacks, local paths, and private information.
6. Promote to production only after preview passes; then run the documented
   minimal live acceptance.
7. Merge, tag, and release only after every live gate passes.

## Known risks

- AVX2 support must be confirmed in Vercel's Python runtime during preview.
- The build uses Vercel runtime dependency installation to remain within the
  builder’s standard-function packing ceiling; cold-start duration and network
  reliability must be verified in preview.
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

python -m unittest `
  tests.test_lightweight_retrieval `
  tests.test_v141_feedback_analytics -q
python -m core.release_check

Set-Location web
npm ci
npm run lint
npm run typecheck
npm run build
npm run audit:production
Set-Location ..
```

These commands already passed at this checkpoint. Next, create the no-billing
Formspree form and Umami site and configure identifiers and provider secrets
only through Vercel environment controls. Then deploy a preview and run the
focused live acceptance and log review. Do not deploy with missing production
configuration.

## Exact continuation prompt

> Continue GymCoachAI v1.4.1 from the latest commit on
> `feature/v1.4.1-lightweight-vercel`. Read
> `docs/V1_4_1_HANDOFF.md` completely. Preserve the v1.4.0 rollback and original
> private repository. Do not redo the retrieval migration, feedback, reviews,
> analytics, dependency measurement, local Vercel build, or full audit. The
> reconciled source, focused suites, clean frontend build, 206.91 MiB Vercel
> function, and 161.7 MiB local peak-memory observation are recorded as passed.
> First confirm a clean branch and rerun only checks affected by any new change.
> Obtain owner-created no-billing Formspree and Umami identifiers and configure
> them plus provider/proxy secrets only through Vercel protected environment
> controls. Then deploy a preview, verify cold start/runtime dependency install,
> readiness, authenticated coaching, evidence, follow-up, safety, extraction
> refusal, feedback, analytics, mobile layout, and sanitized logs. Promote,
> merge, tag, and release only after every preview/live gate passes. Never expose
> secrets, enable billing, approve an upgrade, buy a domain, or create paid
> infrastructure.
