# NEXT_SESSION — modellen-dashboard (working memory)

Last updated: 2026-12-25

> Repository-visibility: **publiek** sinds 2026-12-25 (private van 2026-12-20 t/m 2026-12-24). De strikte secret- en sharing-regels blijven bindend.
>
> Voltooide work orders staan in `docs/archive/` (WO-1.1 t/m WO-6.39 in `NEXT_SESSION-2026-12-22.md`; WO-6.40 t/m WO-6.52 + slotblokken t/m 2026-12-25 in `NEXT_SESSION-2026-12-25.md`). Houd dit bestand kort: alleen open punten + het slotblok. Archiveer voltooide orders na elke sessie — dit bestand is de leeslijst van elke agent.

## Open punten (geen actieve work order)

- **Follow-up ontwerpvraag (nog geen WO)**: `setup.sh` `key_present` detecteert `MISTRAL_BUDGET_KEY` niet, en `bin/modellen-dashboard-collect` vereist vibe-python ook als Vibe ontbreekt — eerst met de mens bespreken.
- **Verificatiepunt**: key-volgorde binnen `~/.local/lib/mistral_route.py` zelf (buit de repo; het INDEX-weetje beschrijft die lib).
- **Backlog**: private latency-producer (MD-002, expliciete goedkeuring nodig voor werk buiten de repo met synthetische input); P3/P4 (MD-013, MD-004, MD-008, …); evt. verpakking (Flatpak/AppImage/.deb).

## Slotblok (sessie-afsluiting 2026-12-25, na push)

- Datum: 2026-12-25
- Status: publieke-review-vervolg afgerond. WO-6.50 (setup.sh behoudt bestaande env-regels), WO-6.51 (API-key vóór budget-key in `api_models()`) en WO-6.52 (visibility-docs) afgerond en gepusht. Historie herschreven (alle author/committer-e-mails → noreply; inhoud ongewijzigd geverifieerd) en eenmalig geforce-pusht door de mens (project-guard blokkeert force-push voor agents); remote PR-branch `vibe/speed-up-agents-01be27` en lokale `publish`-branch opgeruimd; lokale backup `backup/pre-public-rewrite` bewaard. Update-knop ongewijzigd en Vibe co-author trailers in commit-teksten blijven staan (beide mens-besluit 2026-12-25). Geen actieve work order.
- Wijziging: details in de WO-rows in `docs/archive/NEXT_SESSION-2026-12-25.md`; plan + sessielog lokaal in `docs/sessions/` (gitignored).
- Verificatie: 389 volledige tests groen vóór elke commit (incl. docs-consistency guard), secret-scan schoon vóór elke commit, `git diff --check` schoon, negatieve checks op de nieuwe regressietests (falen aantoonbaar op oude code), remote `main` == lokale HEAD geverifieerd na elke push (`git ls-remote`), onafhankelijke GitHub API-check op de e-mailadressen van steekproeven.
- Pushes: herschreven historie + WO-6.50/6.51 (force-push door mens, geverifieerd t/m `e2043ba`), close-out `59e435b`, WO-6.52 `0ee77d2` — telkens remote == lokaal geverifieerd. Deze close-out wordt direct hierna gepusht binnen dezelfde goedkeuring (NORMS regel 11) en daarna nogmaals geverifieerd. CI-status (Actions) is niet door de agent uit te lezen — de mens controleert de Actions-tab; bij rode CI: stop en rapporteer (NORMS regel 11).
- Open voor een volgende sessie: zie Open punten hierboven.
- Privacy: geen env-bestanden, credentials of live data gelezen; alle tests synthetisch/fake HOME; keys nooit in argv/logs/repo. Oude commits kunnen via GitHub PR #1-refs nog bereikbaar zijn (volledige purge vereist GitHub-support).
- Blokkades: geen.
