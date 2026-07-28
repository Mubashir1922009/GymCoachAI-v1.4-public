# Curated Research Pack

GymCoachAI v1.4.1 uses a reviewable 25-source catalog instead of collecting random
fitness files. The catalog is stored in `data/research_pack.json`.

## What is included

The pack combines:

- book-length WHO and U.S. government guidelines and scientific reports;
- systematic reviews and meta-analyses on resistance training, youth training,
  concurrent training, sleep, recovery, protein, equipment substitutions, and
  youth injury prevention;
- recognised open-access position stands on sports nutrition.

The pack is intentionally broad but not unlimited. More documents are not
automatically better: duplicate, outdated, low-quality, or population-mismatched
material can reduce retrieval quality. Commercial books are not downloaded or
redistributed. Only public-domain or approved Creative Commons material is in
the catalog.

## One batch command

```powershell
python -m core.research_pack install
```

The installer:

1. skips sources already installed and hash-verified;
2. downloads every remaining source in one batch;
3. tries approved fallback URLs for open-access papers;
4. falls back to `curl.exe` on Windows when Python HTTPS fails;
5. validates that each file is a readable, unencrypted PDF;
6. records the exact SHA-256 hash and source metadata;
7. continues after individual failures and prints a final report.

Rerun the same command after a network problem. Ready sources are not downloaded
again. To stop on the first failure, use `--strict`.

```powershell
python -m core.research_pack install --strict
```

Install selected sources only:

```powershell
python -m core.research_pack install `
  --source who-physical-activity-sedentary-guidelines-2020 `
  --source sleep-interventions-athletic-performance-2023
```

Install and rebuild the trusted local index:

```powershell
python -m core.research_pack install --build
```

## Why this does not overtrain the AI

The PDFs do not change the base language model. They are indexed for retrieval.
For each question, GymCoachAI retrieves a small candidate pool, reranks it,
removes duplicates, limits repeated passages from one document, and sends only
the most relevant evidence to the model.

## Trust rules

- Downloads use a fixed HTTPS host allowlist.
- Licences must be approved before a source enters the catalog.
- Bundled sources require a pre-reviewed SHA-256 hash.
- Remote sources are pinned to their first validated local hash.
- Every chunk preserves title, publisher, year, evidence type, population, DOI,
  licence, PDF page, and document hash.
- Adult evidence is not silently presented as youth-specific evidence.
- The knowledge base remains educational and cannot diagnose injuries or medical
  conditions.
