# INDEX — modellen-dashboard (llm-wiki)

Last updated: 2026-12-20

| Doc | Wat erin staat |
|---|---|
| AGENTS.md | entry point: leesvolgorde + autoriteit + credential-constraints |
| docs/VISION.md | wat & waarom, success-criteria |
| docs/DESIGN_REVIEW.md | voorstel voor header, statusweergave, visuele tokens en GTK-implementatie (nog niet geïmplementeerd) |
| docs/ARCHITECTURE.md | componenten, twee interpreters, dataflow, contracten, state-dir |
| docs/ROADMAP.md | fasen + decision log + metrics |
| docs/BACKLOG.md | ideeën P0–P4 |
| docs/NORMS.md | bindende werkafspraken (secrets, read-only, tests, commits) |
| docs/CODE_STANDARDS.md | C1–C8 code-regels |
| docs/NEXT_SESSION.md | actieve work orders + slotblok |
| docs/REVIEW.md | review-rapportformat (sjabloon) |
| docs/sessions/ | sessielogs per dag — lokaal-only (gitignored, publiek repo) |
| README.md | korte intro + run |
| src/modellen_dashboard/ | code (collector/sources/prices/history/model/app) |
| tests/ | pytest spec |
| data/prices.json | gecachte prijzen (seed + refresh) |
| systemd/ | user units voor periodieke collector |

## Weetjes (semantic memory)

- `mistral-large-latest` staat NIET in Vibe's curated catalogus, wél in `/v1/models`; waar hij naar float is onzeker (zie sessielog 2026-12-20).
- Catalogus cache: `~/.vibe/model_catalog_cache.json`, per-credential keys (api-key hash + `oidc:v1:...`).
- Watch-state bestaande tool: `~/.local/state/mistral-model-watch/models.json` (per route model-ID's, door `~/.local/lib/mistral_model_watch.py`).
- Routes: `~/.local/lib/mistral_route.py` — `catalog("api"|"oidc")`, key via `MISTRAL_BUDGET_KEY`/`MISTRAL_API_KEY`, OIDC via vibe-python.
