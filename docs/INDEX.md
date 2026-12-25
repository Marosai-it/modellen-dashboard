# INDEX — modellen-dashboard (llm-wiki)

Last updated: 2026-12-25

> Repository-visibility: **publiek** sinds 2026-12-25; secret- en sharing-regels blijven bindend.

| Doc | Wat erin staat |
|---|---|
| AGENTS.md | entry point: leesvolgorde + autoriteit + credential-constraints |
| docs/VISION.md | wat & waarom, success-criteria |
| docs/DESIGN_REVIEW.md | ontwerp voor header, statusweergave en visuele tokens; eerste increment geïmplementeerd in WO-6.19 t/m WO-6.23, latere UI in WO-6.28/6.29 |
| docs/ARCHITECTURE.md | componenten, twee interpreters, dataflow, contracten, state-dir |
| docs/ROADMAP.md | fasen + decision log + metrics |
| docs/BACKLOG.md | ideeën met stabiele MD-ID's, prioriteit en status |
| docs/NORMS.md | bindende werkafspraken (secrets, read-only, tests, commits, push-close-out) |
| docs/CODE_STANDARDS.md | C1–C8 code-regels |
| docs/NEXT_SESSION.md | work orders + sessie-slotblok |
| docs/REVIEW.md | review-rapportformat (sjabloon) |
| docs/PUBLIC_REPO.md | publicatieanalyse, beslissing en push-workflow |
| docs/EVENTS_REVIEW_BRIEF.md | historisch events-ontwerp; actuele status via MD-ID's in BACKLOG |
| docs/sessions/ | sessielogs en ontwerpplannen — lokaal-only (gitignored; sharing-regels zie NORMS regel 9) |
| README.md | korte intro + run |
| src/modellen_dashboard/ | code: collector/sources/prices/history/latency/budget/budget_collect/model/readstate/lifespan/view/detail_view/settings/updater/app/gtk_view |
| tests/ | pytest spec |
| data/prices.json | gecachte prijzen (seed + refresh) |
| systemd/ | user units voor collect (5 min), quick poll (30 s), prices (dagelijks) en budget (dagelijks) |

## Weetjes (semantic memory)

- `mistral-large-latest` staat NIET in Vibe's curated catalogus, wél in `/v1/models`; of het een alias naar een ouder model is, is onzeker.
- Catalogus cache: `~/.vibe/model_catalog_cache.json`, per-credential keys (api-key hash + `oidc:v1:...`).
- Watch-state bestaande tool: `~/.local/state/mistral-model-watch/models.json` (per route model-ID's, door `~/.local/lib/mistral_model_watch.py`).
- Routes: `~/.local/lib/mistral_route.py` — `catalog("api"|"oidc")`, key via `MISTRAL_BUDGET_KEY`/`MISTRAL_API_KEY`, OIDC via vibe-python.
