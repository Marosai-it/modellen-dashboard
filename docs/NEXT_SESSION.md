# NEXT_SESSION — modellen-dashboard (working memory)

Last updated: 2026-12-20

## Actieve work orders

- [ ] **WO-1.1–1.4 Collector**: `src/modellen_dashboard/` met sources (catalog cache, api route, oidc route via mistral_route), history-diff (new/removed events), CLI `bin/modellen-dashboard-collect`, snapshots in `~/.local/state/modellen-dashboard/`, tests groen.
  - DoD: `bin/modellen-dashboard-collect` draait exit 0, schrijft `latest.json` + history; `python3 -m pytest -q` groen; geen secrets in output.
- [ ] **WO-2.1–2.4 UI**: GTK4/Adw app `bin/modellen-dashboard`: tabel met per-model routes/prijzen/capabilities/first-seen, sectie "nieuw/verdwenen", auto-refresh (5 min) via collector-subprocess, `--dump` headless mode.
  - DoD: `python3 -m modellen_dashboard.app --dump` print tabel vanuit latest.json; pytest groen; UI-code importeerbaar zonder display.
- [ ] **WO-3.1–3.3 Periodiek**: systemd user timer `modellen-dashboard-collect.timer` (5 min), `modellen-dashboard-prices.timer` (dagelijks), `.desktop` launcher.
  - DoD: unit-files in `systemd/`, installatie-stappen in README; timer ges Contract-test: collector CLI idempotent.

## Slotblok (einde sessie)

- Datum: 2026-12-20
- Waar gebleven: scaffold + docs done (fase 0); fase 1 (collector) start in deze sessie.
- Volgende: collector implementeren, dan UI.
- Blokkades: geen.
