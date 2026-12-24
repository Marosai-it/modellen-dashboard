# NEXT_SESSION — modellen-dashboard (working memory)

Last updated: 2026-12-24

> Repository-visibility: **private** sinds 2026-12-20. Oudere vermeldingen van een publieke repo zijn historisch; de strikte secret- en sharing-regels blijven bindend.
>
> Voltooide work orders zijn gearchiveerd in `docs/archive/` (zie `docs/archive/NEXT_SESSION-2026-12-22.md` voor WO-1.1 t/m WO-6.39). Houd dit bestand kort: alleen de actieve work order + het slotblok. Archiveer voltooide orders na elke sessie — dit bestand is de leeslijst van elke agent.

## Work orders

- [x] **WO-6.40 Documentatie-actualisatie** — ✅ 2026-12-22: bestaande docs gecorrigeerd voor push-/CI-status, latency-loader/aggregatie/CLI/GTK, visuele acceptatie, modulelijst en README/SECURITY-state-informatie. De architectuurdataflow bevat nu optionele gesanitiseerde latency-imports; push ranges en close-outcommits zijn exact gemaakt en WO-6.32 is tijdgebonden. Geen featurewijziging of nieuw Voxtral-backlogitem. Verificatie: statement-audit, `git diff --check`, 294 volledige tests, secret-scan schoon en onafhankelijke re-review **SHIP** nadat vijf reviewbevindingen zijn opgelost. Diff: 41 toevoegingen/35 verwijderingen = 76 regels. Feature-commit `da7e14c` en deze docs-only close-out zijn lokaal; niets is gepusht.

- [ ] **WO-6.41 MD-001 budgetstate-lezer + CLI (publieke read-only slice)** — actief. Scope: `src/modellen_dashboard/budget.py` met read-only `load_budget(path) -> BudgetState` voor state-contract v1 (`budget.json` in de state-dir), pure presentatie `build_budget_summary()` + `dump_budget()` in `view.py`, en `--dump-budget` in `app.py`. Geen netwerk, geen credentials, geen writes, geen GTK; alle tests synthetisch. Acceptatiecriteria: missing file → `missing` zonder write; ongeldige JSON/versie/veld → `invalid` met vaste code `invalid_state` zonder raw details; routes beperkt tot `api`/`vibe`, maximaal één entry per route; `ok`-route vereist decimale-stringbedragen ≥ 0 (percentage mag > 100), `reset_at` ISO|None en `payg_enabled` bool|None; `unavailable`-route heeft alle bedragen None; valuta is string of None zonder stille EUR-aanname; `checked_at`/`updated_at` ISO (`updated_at` nullable); onbekende velden genegeerd; bools/NaN/inf als getallen geweigerd. View: expliciete states voor missing/invalid/unavailable/verouderd, waarschuwing alleen bij rest onder de drempel én `payg_enabled == false`. CLI: `--dump-budget` headless exit 0. Verificatie: `python3 -m pytest -q` groen, secret-scan schoon, `git diff --check` schoon. Follow-ups (aparte WOs): producer (WO-6.42, vibe-python GET-only via budgetcredential/OIDC — interface-spike + goedkeuring nodig), GTK Budget-knop (WO-6.43, visuele acceptatie nodig).

Na WO-6.41 is de private latency-producer (MD-002) de volgende kandidaat en vereist expliciete goedkeuring voor werk buiten de repo met uitsluitend synthetische input. MD-013 blijft een afzonderlijk backlogpunt.

## Slotblok (na WO-6.40 en merge PR #1)

- Datum: 2026-12-24
- Status: WO-6.40 is lokaal afgerond met docs-commit `da7e14c` en close-out `235e6e5`. Daarnaast is PR #1 (`vibe/speed-up-agents-01be27`, commit `626c7ef`) op GitHub gemerged als `a26d2aa`; deze merge voegt die wijzigingen samen met de lokale WO-6.40-docs. Er is geen actieve work order.
- Wijziging: WO-6.40 corrigeerde stale docs (push-/CI-status, latency-dataflow, modulelijst, README/SECURITY). PR #1 archiveerde WO-1.1 t/m WO-6.39 in `docs/archive/NEXT_SESSION-2026-12-22.md`, kortte dit bestand in, voegde `.vibe/scripts/run_changed_tests.py` toe voor de post_agent-hook en capte reviewrondes op maximaal 1 review + 1 re-review per work order. Geen featurewijziging.
- Verificatie: WO-6.40: statement-audit en `git diff --check` schoon, 294 volledige tests passed, secret-scan schoon en onafhankelijke re-review **SHIP**. De merge had alleen een content-conflict in dit bestand, handmatig opgelost; alle overige bestanden mergeiden automatisch.
- Open voor een volgende sessie: de private producer is de volgende kandidaat en vereist expliciete goedkeuring voor werk buiten de repo met uitsluitend synthetische input. MD-001 vereist een eigen credential-scope. MD-013 blijft een afzonderlijk backlogpunt.
- Privacy: geen env-bestanden, credentials of live state gelezen; alleen bestaande docs, code en git-historie gebruikt.
- Blokkades: geen. Pushen vereist afzonderlijke goedkeuring.
