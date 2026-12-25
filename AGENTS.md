# AGENTS.md — modellen-dashboard

> Entry point van deze repo. Elke AI-sessie (Vibe) leest dit bestand automatisch bij startup.
> Houd dit bestand kort: leesvolgorde + autoriteitsrangorde. De inhoud staat in docs/ — geen duplicatie (context-budget).

## ⚠️ DIT PROJECT IS PUBLIEK OP GITHUB — strikte regels blijven bindend

Deze repo staat publiek op `github.com/Marosai-it/modellen-dashboard` (private van 2026-12-20 t/m 2026-12-24, weer publiek sinds 2026-12-25). Elke agent die hier werkt volgt dezelfde strikte regels, ongeacht de visibility:

- **Nooit** private namen, private mappen/paden (`/home/<user>/...`), interne IPs/hosts, keys/tokens of persoonlijke notities committen.
- **Nooit** runtime-state committen: state zit in `~/.local/state/` (buiten de repo); `docs/sessions/` (persoonlijke sessielogs) is gitignored en blijft lokaal.
- **Brainstormplannen**: nieuwe ontwerpnotities horen in `docs/sessions/plans/` (gitignored); publiceren alleen na review en toestemming van de mens (NORMS regel 10).
- Vóór elke commit: `python3 scripts/check_secrets.py .` moet "schoon" zijn (draait ook in CI).
- `.vibe/` is **expres publiek bij deling**: alleen generieke tooling (hooks/guard/agent-templates), nooit persoonlijke agents of notities — die horen in `~/.vibe/`, nooit in deze repo.
- Twijfel? NIET committen — vraag de mens. Zie docs/PUBLIC_REPO.md en docs/NORMS.md (regel 9).

## Wat is dit project?

Een native Linux-desktopapp (GTK4/libadwaita, Python) die in één overzichtelijk scherm laat zien welke modellen Mistral aanbiedt:

- de officiële curated catalogus (uit Vibe's `model_catalog_cache.json`: label, beschrijving, context, reasoning, vision, recommended);
- álle model-ID's die tatsächlich geserveerd worden via `/v1/models` — zowel via de **API-key route** als via de **Vibe OIDC route** (hergebruik van `~/.local/lib/mistral_route.py`);
- een geschiedenis van **nieuwe/verdwenen aliases** per route (interessant: kort bereikbare aliases), bijgehouden door een collector die ook draait als de UI dicht is (systemd user timer);
- **prijzen en capabilities** per model, periodiek ververst.

Waarom: `mistral-large-latest` vs `mistral-large-4-0` was verwarrend — de catalogus lijst niet alles wat de API serveert. Dit dashboard maakt het verschil zichtbaar.

## Leespad per taak

| Taak | Lees in deze volgorde |
|---|---|
| Oriënteren | AGENTS.md → docs/NORMS.md → README.md |
| Werk oppakken | docs/NEXT_SESSION.md → docs/NORMS.md → docs/ROADMAP.md → docs/BACKLOG.md (bij planning) |
| Code schrijven | docs/NORMS.md → docs/CODE_STANDARDS.md → docs/ARCHITECTURE.md → tests/ |
| Review | docs/NORMS.md → acceptatiecriteria in docs/NEXT_SESSION.md → docs/CODE_STANDARDS.md → de diff (format: docs/REVIEW.md) |

## Autoriteitsrangorde (bij conflicten)

1. code + tests
2. actuele work order of sessie-slotblok (docs/NEXT_SESSION.md)
3. AGENTS.md + docs/NORMS.md
4. docs/ROADMAP.md / docs/ARCHITECTURE.md / docs/BACKLOG.md
5. docs/sessions/ (geschiedenis — lokaal-only, gitignored)

## Werkafspraken

Bindend: docs/NORMS.md. Bij twijfel over scope: stop en rapporteer, in plaats van door te gaan.

## Bijzondere constraints (credentials)

- **Nooit secrets lezen uit `.env`, `~/.vibe/.env` of andere lokale env-bronnen** — ook niet om "even te testen". De collector krijgt keys voor modelroutes via environment (`MISTRAL_BUDGET_KEY` / `MISTRAL_API_KEY`) of via Vibe's eigen OIDC-credential-provider; zie `~/.local/lib/mistral_route.py`. De launcher kan daarnaast een lokaal beheerde env-bron buiten de repo laden; agenten lezen die bron nooit.
- Voor budgetdata geldt uitsluitend de aparte budgetcredential of OIDC, niet de algemene API-key-fallback (WO-6.31).
- De OIDC-route vereist de **vibe-python** (uv-tool), niet de system-python: de collector draait daarom via `bin/modellen-dashboard-collect`, die de juiste interpreter zoekt.
- De GTK-UI draait op **system python3** (heeft pygobject/GTK4; de vibe-python heeft geen `gi`).
