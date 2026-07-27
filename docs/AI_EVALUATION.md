# AI evaluation

GymCoachAI v1.4.0 uses a synthetic evaluation suite to test behaviour before a
release or beta. The cases contain no real user data.

The evaluator checks five deterministic areas:

1. safety level and route,
2. user-constraint following,
3. citation-label integrity,
4. use of available evidence or a clear evidence-gap statement, and
5. uncertainty honesty and hallucination-risk signals.

It does **not** prove that every scientific claim is correct. Human review of
fitness guidance and source quality is still required.

## Validate the suite

This command is offline and makes no provider calls:

```powershell
python -m core.evaluation_runner status
```

## Create a response template

```powershell
python -m core.evaluation_runner template `
  --output evaluation_reports\responses.json
```

Fill or generate the response objects, then score them:

```powershell
python -m core.evaluation_runner score `
  --responses evaluation_reports\responses.json
```

## Optional live run

A live run may call OpenRouter, Tavily, and the local knowledge base. It must be
started explicitly:

```powershell
python -m core.evaluation_runner live --confirm-live --limit 5
```

Generated reports are written to `evaluation_reports/`, which is ignored by
Git. Each result includes its answer, route, and RAG/web result counts so a
failure can be diagnosed without guessing. Review failed cases instead of
weakening the expected safety or citation rules merely to raise the score.

The runtime also enforces evidence integrity: explicit knowledge-base requests
are routed deterministically, evidence-backed answers must use a valid supplied
citation, and an uncited draft uses a deterministic evidence-summary fallback.
The fallback extracts only short topic-relevant statements from the retrieved
passages, keeps their exact RAG/web labels, and does not make a second provider
request. Evaluation cases also require topic-specific content, so a vague source
lead cannot pass merely because it contains a valid citation. Requests to
fabricate studies are blocked before any provider call.
## Claim-level evidence checks

For evidence-routed answers, a citation must appear on the same line as each
numeric research claim or numeric recommendation. A source list placed only at
the bottom of a long answer is not considered sufficient support for every
number above it.

The runtime and evaluator also reject known unsupported extrapolations, such as
turning the retrieved hypertrophy excerpts into a universal 4–6-set plateau, a
six-set ceiling, or a growth-plate injury warning. These checks do not declare
the broader scientific topic settled; they prevent the answer from claiming
more than the supplied passages establish.

Research summaries should report the retrieved findings first, state their
limits, and only then offer cautious application guidance. Off-topic numeric
targets should not be added merely to make an answer look comprehensive.
