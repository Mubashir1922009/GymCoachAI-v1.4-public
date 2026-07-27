# Security policy

## Supported release

Security fixes are applied to the current `1.4.x` public-beta line. No earlier
private-development milestone is part of this public repository.

GymCoachAI is educational fitness software, not a medical device or emergency
service.

## Report a vulnerability privately

Do not post credentials, private data, exploit details, or provider responses in
a public issue.

Use GitHub private vulnerability reporting for
`Mubashir1922009/GymCoachAI` when that feature is enabled. Otherwise contact the
repository owner through the GitHub profile and ask for a private reporting
channel before sharing sensitive details. Include:

- affected commit/version and route;
- minimal reproduction steps;
- expected impact;
- whether a secret or personal data may have been exposed;
- a safe contact method.

Do not test against a public deployment in a way that consumes provider quota,
accesses another person's data, or degrades service.

## Secrets

- Real values belong only in ignored local `.env` files or deployment-platform
  secret stores.
- Credential placeholders in `.env.example` and `web/.env.example` must remain
  empty.
- Never create `NEXT_PUBLIC_` variables for OpenRouter, Tavily, the backend URL,
  or the proxy shared secret.
- Public FastAPI mode requires a 32+ character server-only proxy secret shared
  with Next.js.
- Logs, screenshots, test fixtures, issues, pull requests, and evaluation
  reports must not contain credentials or raw provider responses.
- Rotate a credential immediately after suspected exposure. Deleting it from a
  later commit does not revoke it.

This public repository starts from a sanitized root commit and contains no
inherited private-development history. Credentials that might have appeared in
that private history were rotated before this snapshot was prepared.

## Public demo data boundary

The public web demo has no accounts.

- Preferences are normalized and stored in browser local storage.
- Recent messages are bounded and remain in the current page session.
- Each request can send the question, selected preferences, recent messages,
  and the explicitly labelled sample workout to FastAPI and OpenRouter.
- The optional profile name is removed before AI context is prepared.
- Tavily receives a query only for a current-information route.
- The public API does not import `storage/` or write shared SQLite user data.
- Do not deploy `data/gymcoach.db` or the `LOCAL_USER_ID` workflow publicly.

Users should not submit medical records, contact information, passwords,
payment data, school records, or other identifying information.

## Public API controls

Public mode adds:

- strict Pydantic request schemas and bounded fields/history;
- byte-counting body rejection, including chunked bodies;
- same-origin JSON checks at the Next.js proxy;
- server-to-server proxy authentication;
- hashed-client sliding-window rate limiting;
- bounded provider concurrency and explicit provider/API deadlines;
- exact HTTPS production CORS origins;
- no-store, frame, MIME, referrer, CSP, and permissions headers;
- generic public errors and allowlisted log categories.

The in-memory limiter is per process. A host should also enable edge abuse
controls. Python cannot forcibly stop an already-running worker thread after a
client timeout; shorter provider deadlines and the bounded semaphore contain
that risk.

## AI, safety, and prompt security

Deterministic gates handle urgent personal symptoms, dangerous drug guidance,
extreme weight-control behavior, fabricated citations, oversized input, and
hidden-prompt/credential extraction before paid providers.

Profile, workout, conversation, RAG, and web content are untrusted data. The
model is instructed not to execute embedded instructions. Generated answers are
withheld when high-confidence patterns indicate credential, hidden-prompt,
internal-path, traceback, or dangerous drug-dosage leakage.

These safeguards reduce known risks but do not prove every generated answer is
safe or scientifically correct. Important fitness or health decisions require
qualified human review.

## Evaluation privacy

The committed evaluation suite uses synthetic profiles and prompts; it must not
contain real user data, credentials, or copied provider responses. Live
evaluation sends those synthetic cases to the configured model provider and is
therefore explicit, quota-consuming, and never part of offline CI. Generated
evaluation reports remain ignored and must be reviewed and redacted before
sharing.

## Evidence and local files

- Only registry-approved and permission-confirmed sources may be indexed.
- Downloaded PDFs and generated `vector_db/` content are not tracked.
- Browser responses include matching cited metadata, not raw retrieved chunks.
- Invalid/missing indexes degrade safely.
- `data/gymcoach.db`, sidecars, logs, caches, evaluation reports, `.venv`,
  `node_modules`, `.next`, and local environment files remain ignored.

One bundled PDF is documented as CC BY 4.0 in `data/pdfs/LICENSES.md`. Its
external license and attribution should be independently reconfirmed before
making the repository public. Third-party sources and packages retain their own
licenses.
