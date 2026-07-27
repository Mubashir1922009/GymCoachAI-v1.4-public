# GymCoachAI Knowledge Source Policy

## Purpose

GymCoachAI should ground research answers in a small, reviewed collection rather
than a large pile of unverified fitness files. The registry at
`data/knowledge_sources.json` is the source of truth for every local PDF.

## Accepted source types

Preferred sources are current clinical or public-health guidelines, systematic
reviews, meta-analyses, recognised professional position stands, and relevant
peer-reviewed studies. High-quality textbooks may be used for stable background
concepts.

Marketing pages, anonymous articles, influencer posts, supplement sales pages,
unverified summaries, and documents that promote dangerous or extreme methods
must not be approved.

## Review requirements

Before approval, record and verify:

1. Title, publisher or organisation, and publication year.
2. Evidence type and topic category.
3. The population studied, especially age and training experience.
4. Whether the source applies to teenagers, adults, beginners, or a special
   clinical group.
5. Whether local processing and storage are permitted.
6. Whether a newer guideline or review has replaced the document.
7. Any conflicts of interest or important limitations.

## Approval rule

Only a source with all of the following is eligible for indexing:

- `review_status` is `approved`.
- `usage_permission` is `confirmed`.
- `evidence_type` is not `unreviewed`.
- Publisher and publication year are known.
- The registered PDF exists and is not a duplicate.

Pending, rejected, retired, missing, unregistered, or duplicate documents must
not be treated as trusted evidence.

## Conflicting evidence

When trusted sources disagree, prefer newer high-level evidence that matches the
user population. The assistant should describe uncertainty instead of silently
choosing the most convenient claim.

## Medical boundary

The knowledge base supports general fitness education. It must not be used to
diagnose conditions, replace a clinician, or provide unsafe drug, injury, or
extreme weight-control instructions.

## Ingestion and index activation

Approved PDFs are extracted page by page so retrieved passages can later cite a
real page number. Pages with no usable text are reported and skipped. Every
chunk stores the source ID, title, publisher, year, category, population,
evidence type, relative path, page number, and content hashes.

A fresh ChromaDB collection is built and verified before the active-index
manifest is replaced. Failed builds must not replace the previously active
trusted index. Legacy collections created before the registry policy are not
used when no valid trusted index manifest exists.

## Retrieval and citation policy

Only chunks with `trusted_source=true`, a registered source ID, a non-empty
document title, and a valid original PDF page number may be returned to the
coach. Retrieval expands beyond the final result count, reranks candidates,
removes duplicate passages, and limits repeated results from one source.

The `[RAG n]` label in an answer refers to the exact metadata shown in the
answer-transparency panel. A missing or incomplete metadata record is excluded;
the system must not invent a title, year, publisher, page, or evidence type.
A relevance threshold may return no local evidence when the indexed material
does not adequately match the question.
## Curated research-pack downloads

`data/research_pack.json` is a reviewed catalog, not a general web downloader.
The installer accepts only HTTPS URLs from its fixed host allowlist and only
licences approved for this non-commercial research workflow. Bundled sources
require a pre-reviewed hash; remote sources are pinned to the first validated
local hash. Any later mismatch blocks trusted indexing.

Catalog approval does not remove population limits. Adult evidence must not be
presented as youth-specific, and youth-athlete evidence must not automatically
be applied to untrained adolescents. Commercial books are excluded unless the
project receives explicit lawful permission. The pack size is controlled because
retrieval quality, source diversity, and evidence fit matter more than raw file
count.
