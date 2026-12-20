# ROADMAP — modellen-dashboard

Last updated: 2026-12-20

## Plan

| Fase | Work orders | Status |
|---|---|---|
| 0. Scaffold | project volgens projects-quickstart, docs, hooks, git init | ✅ 2026-12-20 |
| 1. Collector (vertical slice) | WO-1.1 sources (catalog/api/oidc), WO-1.2 history diff, WO-1.3 CLI + snapshots, WO-1.4 tests | ✅ 2026-12-20 |
| 2. UI (vertical slice) | WO-2.1 GTK4 tabel + routes/prijzen/capabilities, WO-2.2 nieuw/verdwenen sectie, WO-2.3 auto-refresh + --dump, WO-2.4 tests | ✅ 2026-12-20, inclusief visuele check door de gebruiker |
| 3. Periodieke updates | WO-3.1 systemd user timer (collector elke 5 min), WO-3.2 prijs-refresh (dagelijks, docs.mistral.ai), WO-3.3 .desktop launcher | ✅ 2026-12-20, inclusief installatie- en CI-follow-ups |
| 4. Review en robustness | WO-6.1 t/m WO-6.17: reviewbevindingen, state-integriteit, parser, UI, security en installatie | ✅ 2026-12-20 |
| 5. Integratie (optioneel) | BACKLOG P2: budget-tile uit mistral-budget en speedcheck-koppeling | ⬜ (zie BACKLOG) |

## Decision log

- 2026-12-20 — **UI-uitbreiding: Adw.ViewStack met per-route tabellen (Catalogus/API/OIDC).** Reden: "meerdere frames in één app" = views, niet losse windows; switcher in de header houdt context. Sorting via Gtk.SortListModel + per-kolom CustomSorter (klik kolomkop sorteert automatisch), filtering via FilterListModel + CustomFilter (zoekveld + capability-dropdown). Events in Adw.ExpanderRow met Adw css-klassen success/error/warning (geen eigen CSS nodig). Verdwenen modellen = rijen uit de vorige snapshot, rood gemarkeerd. Pure logica (route-filter, removed) zit in view.py → headless testbaar; GTK-wiring in gtk_view.py.

- 2026-12-20 — **Stack: Python + GTK4/libadwaita (system python3) voor de UI; collector onder de vibe-python.** Reden: pygobject+GTK4.22 aanwezig op system python; vibe-python heeft `vibe.*` (nodig voor OIDC) maar geen `gi`. Tauri/Electron niet geïnstalleerd; native GTK is lichter en "desktop ui voor op linux".
- 2026-12-20 — **Hergebruik `~/.local/lib/mistral_route.py` ipv kopiëren.** Reden: credential-logica (OIDC provider, key-volgorde) leeft daar al en is battle-tested (speedcheck4/mistral-budget). Wel caveat: private Vibe-API — na elke Vibe-upgrade checken (zie mistral-budget header).
- 2026-12-20 — **State buiten de repo: `~/.local/state/modellen-dashboard/`.** Reden: zelfde patroon als mistral-model-watch; snapshots zijn runtime-data, geen code.
- 2026-12-20 — **New-alias detectie via snapshot-diff in de collector (elke 5 min via timer), niet alleen in de UI.** Reden: "kort een nieuwe alias bereikbaar" wil je ook vangen als de UI dicht is.
- 2026-12-20 — **Prijzen: seed in `data/prices.json` + best-effort refresh van docs.mistral.ai (dagelijks).** Reden: er is geen machine-readable pricing API; docs scrappen is brittle → bij falen behouden we de seed en loggen een event. Te evalueren na fase 3.
- 2026-12-20 — **Nano-review (mistral-5-0-nano)**: oordeel AANPASSINGEN GEWENST; majors = route-herstel-storm (67 valse model_new, live bevestigd), catalog-falen stil, ts-collisies, retentie zonder archief. Goedgekeurd door de mens: quick poll 30 s + change-only snapshots, route-storm fix, schema v2, archief+prune. Zie docs/sessions/2026-12-20.md.

## Metrics (criterium 20)

- Te meten in volgende sessies: startup-tijd UI, aantal events per dag in history.json en prijs-refresh success-rate.
- CI: de nieuwste run is door de gebruiker bevestigd na de `gio`-fix en de Node.js 24 action-updates.
- Visuele review: door de gebruiker bevestigd. De technische snapshot/routes-status in de header wordt in WO-6.18 opnieuw ontworpen.
