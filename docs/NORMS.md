# NORMS — modellen-dashboard (bindend)

Last updated: 2026-12-20

## Wie beslist wat

- **Mens**: visie, scope, prioriteiten, acceptatiecriteria, security-beslissingen, pushen.
- **Agent**: implementeert alléén de actieve work order uit docs/NEXT_SESSION.md, binnen de acceptatiecriteria. Beslist NOOIT zelf dat iets "klaar" is.

## Harde regels

1. **Geen secrets in git, logs, snapshots of screenshots.** `.env` staat in `.gitignore` en wordt nooit gelezen door agents (ook niet "om te testen"). Credentials voor modelroutes gaan via env (`MISTRAL_BUDGET_KEY`/`MISTRAL_API_KEY`) of Vibe-OIDC (`mistral_route.py`). De launcher kan daarnaast een lokaal beheerde env-bron buiten de repo laden; agenten lezen die bron nooit. Voor budgetdata geldt uitsluitend de aparte budgetcredential of OIDC, niet de algemene API-key-fallback. Check vóór elke commit: `git diff --cached` bevat geen key-materiaal.
2. **Read-only naar Mistral.** De app/collector doet nóóit POST/PUT/DELETE tegen de API. Alleen GET (`/v1/models`, catalogus, pricing-docs).
3. **Tests zijn de spec.** Schrijf/uitbreid tests vóór of mét code. Nooit een bestaande test aanpassen om groen te krijgen.
4. **Eén work order per commit**, max diff ~500 lines; ref in commit message (`WO-1.2: ...`).
5. **Geen force-push**, clean checkout, commit zo snel mogelijk. Push alleen door de mens/orchestrator.
6. **post_agent hook** draait na elke main-turn alleen de tests die bij de gewijzigde bronbestanden horen (`.vibe/scripts/run_changed_tests.py`, fallback = volledige suite); rood = stoppen en onderzoeken. De volledige suite (`python3 -m pytest -q`) blijft leidend in de Definition of Done en in CI.
7. **pre_tool guard** blokkeert destructieve commando's (strict).
8. Bij twijfel over scope: stop en rapporteer. Na 3× dezelfde fout: stop en rapporteer.
9. **Dit project is PRIVATE op GitHub** (`github.com/Marosai-it/modellen-dashboard`, visibility gewijzigd op 2026-12-20): nooit private namen, `/home/<user>/`-paden, interne hosts/IP's, keys/tokens of persoonlijke notities in een commit. `docs/sessions/` is gitignored (lokaal blijven). Deze regels blijven ook bij latere publieke deling bindend. Vóór elke commit: `python3 scripts/check_secrets.py .` groen. Bij twijfel: niet committen, mens vragen.
10. **Brainstormplannen blijven lokaal.** Nieuwe ideeën en ontwerpnotities gaan in `docs/sessions/plans/` (gitignored), niet in de gedeelde `docs/`-root. Publiceer een plan alleen na expliciete review en toestemming van de mens; verwijder dan lokale paden en links naar niet-publieke bestanden.
11. **Push-close-out hoort bij de pushgoedkeuring.** Na een goedgekeurde work-order-push: verifieer de fast-forward, wacht op CI en werk de daadwerkelijke push-/CI-status bij in `NEXT_SESSION.md` en het lokale sessielog. Als gedeelde docs die status bevatten, commit en push dan binnen dezelfde goedkeuring één docs-only follow-up na staged-tree-verificatie en secret-scan. Bij rode CI: geen successtatus zetten, stop en rapporteer. De docs-only close-out zelf wordt alleen lokaal gelogd en start geen nieuwe gedeelde statusronde. Nooit amenden of force-pushen.

## Definition of done (per work order)

- acceptatiecriteria uit docs/NEXT_SESSION.md aantoonbaar gehaald (test groen + commando draait);
- `python3 -m pytest -q` groen, inclusief de docs-consistency guard (`tests/test_docs_consistency.py`: README ↔ `bin/`, `systemd/`, CLI-flags, INDEX — houd de README-quickstart actueel);
- docs/NEXT_SESSION.md afgevinkt + sessielog in docs/sessions/ (lokaal-only, gitignored — regel 9: repo is private; NEXT_SESSION.md is wél in git als gedeelde working memory);
- na een goedgekeurde push: daadwerkelijke push-/CI-status volgens regel 11 bijgewerkt;
- geen secrets in de diff.
