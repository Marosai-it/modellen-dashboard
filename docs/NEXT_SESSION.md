# NEXT_SESSION — modellen-dashboard (working memory)

Last updated: 2026-12-24

> Repository-visibility: **private** sinds 2026-12-20. Oudere vermeldingen van een publieke repo zijn historisch; de strikte secret- en sharing-regels blijven bindend.
>
> Voltooide work orders zijn gearchiveerd in `docs/archive/` (zie `docs/archive/NEXT_SESSION-2026-12-22.md` voor WO-1.1 t/m WO-6.39). Houd dit bestand kort: alleen de actieve work order + het slotblok. Archiveer voltooide orders na elke sessie — dit bestand is de leeslijst van elke agent.

## Work orders

- [x] **WO-6.40 Documentatie-actualisatie** — ✅ 2026-12-22: bestaande docs gecorrigeerd voor push-/CI-status, latency-loader/aggregatie/CLI/GTK, visuele acceptatie, modulelijst en README/SECURITY-state-informatie. De architectuurdataflow bevat nu optionele gesanitiseerde latency-imports; push ranges en close-outcommits zijn exact gemaakt en WO-6.32 is tijdgebonden. Geen featurewijziging of nieuw Voxtral-backlogitem. Verificatie: statement-audit, `git diff --check`, 294 volledige tests, secret-scan schoon en onafhankelijke re-review **SHIP** nadat vijf reviewbevindingen zijn opgelost. Diff: 41 toevoegingen/35 verwijderingen = 76 regels. Feature-commit `da7e14c` en deze docs-only close-out zijn lokaal; niets is gepusht.

- [x] **WO-6.41 MD-001 budgetstate-lezer + CLI (publieke read-only slice)** — ✅ 2026-12-24: Scope: `src/modellen_dashboard/budget.py` met read-only `load_budget(path) -> BudgetState` voor state-contract v1 (`budget.json` in de state-dir), pure presentatie `build_budget_summary()` + `dump_budget()` in `view.py`, en `--dump-budget` in `app.py`. Geen netwerk, geen credentials, geen writes, geen GTK; alle tests synthetisch. Acceptatiecriteria: missing file → `missing` zonder write; ongeldige JSON/versie/veld → `invalid` met vaste code `invalid_state` zonder raw details; routes beperkt tot `api`/`vibe`, maximaal één entry per route; `ok`-route vereist decimale-stringbedragen ≥ 0 (percentage mag > 100), `reset_at` ISO|None en `payg_enabled` bool|None; `unavailable`-route heeft alle bedragen None; valuta is string of None zonder stille EUR-aanname; `checked_at`/`updated_at` ISO (`updated_at` nullable); onbekende velden genegeerd; bools/NaN/inf als getallen geweigerd. View: expliciete states voor missing/invalid/unavailable/verouderd, waarschuwing alleen bij rest onder de drempel én `payg_enabled == false`. CLI: `--dump-budget` headless exit 0. Verificatie: `python3 -m pytest -q` groen, secret-scan schoon, `git diff --check` schoon. Resultaat: `budget.py` (read-only `load_budget`, contract v1), `build_budget_summary()`/`dump_budget()` in `view.py`, `--dump-budget` in `app.py`; 45 synthetische tests, 339 volledig groen, secret-scan schoon, echte CLI-probe exit 0 (synthetische budget.json én ontbrekend bestand). Diff: 556 toevoegingen/4 verwijderingen = 560 regels. Feature-commit `ad696fb` is lokaal; niets is gepusht. Follow-ups (aparte WOs): producer (WO-6.42, vibe-python GET-only via budgetcredential/OIDC — interface-spike + goedkeuring nodig), GTK Budget-knop (WO-6.43, visuele acceptatie nodig).

Na WO-6.41 is de private latency-producer (MD-002) de volgende kandidaat en vereist expliciete goedkeuring voor werk buiten de repo met uitsluitend synthetische input. MD-013 blijft een afzonderlijk backlogpunt.

## Slotblok (na WO-6.41)

- Datum: 2026-12-24
- Status: WO-6.41 (MD-001 budgetstate-lezer + `--dump-budget` CLI) is lokaal afgerond in feature-commit `ad696fb`; deze docs-only close-out is eveneens lokaal. Er is geen actieve work order. Lokale head is `ad696fb` (merge `6dccb53` + WO-6.41); niets is gepusht sinds `a26d2aa`.
- Wijziging: nieuwe read-only `budget.py` (state-contract v1), pure budgetpresentatie + `dump_budget()` in `view.py`, `--dump-budget` in `app.py`, 45 synthetische tests en docs (ARCHITECTURE-contract, INDEX, BACKLOG MD-001 → 🟡). Geen netwerk, credentials, writes of GTK; producer (WO-6.42) en GTK (WO-6.43) blijven open.
- Verificatie: 45 gerichte tests en 339 volledige tests groen, secret-scan schoon, `git diff --check` schoon, echte headless CLI-probe (`--dump-budget`) exit 0 met synthetische state en met ontbrekend bestand. Diff WO-6.41: 556 toevoegingen/4 verwijderingen = 560 regels.
- Open voor een volgende sessie: WO-6.42 budgetproducer (vibe-python, GET-only, budgetcredential of OIDC — interface-spike en expliciete goedkeuring nodig), WO-6.43 GTK Budget-knop (visuele acceptatie nodig), of een P3/P4-backlogitem (MD-013, MD-004, MD-008, …). De private latency-producer (MD-002) vereist expliciete goedkeuring voor werk buiten de repo met uitsluitend synthetische input. MD-013 blijft een afzonderlijk backlogpunt.
- Privacy: geen env-bestanden, credentials of live state gelezen; alleen synthetische testdata en bestaande code/docs gebruikt.
- Blokkades: geen. Pushen (merge `6dccb53` + `ad696fb`) vereist afzonderlijke goedkeuring.
