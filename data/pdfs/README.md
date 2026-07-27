# Local research PDFs

Store only documents that you are permitted to use locally. New PDFs should be
placed in the matching topic folder and registered in
`data/knowledge_sources.json`.

A PDF is eligible for indexing only when its registry entry has:

- `review_status: "approved"`
- `usage_permission: "confirmed"`
- a reviewed evidence type, known publisher, and publication year

Run these checks before rebuilding the research database:

```powershell
python -m core.knowledge_manager status
python -m core.knowledge_manager list
python -m core.knowledge_manager validate
```

Do not mark a source approved merely because it appears scientific. Confirm the
publisher, authorship, date, population, evidence type, relevance, and usage
permission first.

## Ingestion checks

Use `python build_database.py --dry-run` to verify extraction and chunk counts
before loading the embedding model. Page numbers and registry metadata are
stored with every chunk. Pending, rejected, retired, unregistered, missing, and
duplicate sources are never indexed as trusted evidence.
## Curated starter pack

The bundled PDF is approved and pinned to its reviewed SHA-256 hash. Install
additional reviewed PDFs without adding arbitrary internet documents:

```powershell
python -m core.research_pack status
python -m core.research_pack install
python -m core.research_pack verify
```

Downloaded PDFs must come from the catalog allowlist, parse as unencrypted
PDFs, and are pinned to the exact downloaded hash before indexing.
