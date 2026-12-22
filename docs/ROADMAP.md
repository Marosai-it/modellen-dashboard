# ROADMAP — modellen-dashboard

Last updated: 2026-12-22

## Plan

| Fase | Work orders | Status |
|---|---|---|
| 0. Scaffold | project volgens projects-quickstart, docs, hooks, git init | ✅ 2026-12-20 |
| 1. Collector (vertical slice) | WO-1.1 sources (catalog/api/oidc), WO-1.2 history diff, WO-1.3 CLI + snapshots, WO-1.4 tests | ✅ 2026-12-20 |
| 2. UI (vertical slice) | WO-2.1 GTK4 tabel + routes/prijzen/capabilities, WO-2.2 nieuw/verdwenen sectie, WO-2.3 auto-refresh + --dump, WO-2.4 tests | ✅ 2026-12-20; latere visuele acceptatie is vastgelegd in fase 5 |
| 3. Periodieke updates | WO-3.1 systemd user timer (collector elke 5 min), WO-3.2 prijs-refresh (dagelijks, docs.mistral.ai), WO-3.3 .desktop launcher | ✅ 2026-12-20, inclusief installatie- en CI-follow-ups |
| 4. Review en robustness | WO-6.1 t/m WO-6.17: reviewbevindingen, state-integriteit, parser, UI, security en installatie | ✅ 2026-12-20 |
| 5. UI-verfijning en publicatie | WO-6.18 t/m WO-6.30: designreview, model-details, veilige instellingen, updater en backlog met stabiele ID's | ✅ 2026-12-20; visuele acceptatie specifiek voor WO-6.28 en WO-6.29, groene CI |
| 6. Integratie-ontwerpen (optioneel) | MD-001 budgetoverzicht (WO-6.31) en MD-002 handmatige latency-import (WO-6.32) | 🟡 MD-001 implementatie open; MD-002 loader, aggregatie, CLI en GTK afgerond in WO-6.34–6.38, producer open |

## Decision log

- 2026-12-20 — **UI-uitbreiding: Adw.ViewStack met per-route tabellen (Catalogus/API/OIDC).** Reden: "meerdere frames in één app" = views, niet losse windows; switcher in de header houdt context. Sorting via Gtk.SortListModel + per-kolom CustomSorter (klik kolomkop sorteert automatisch), filtering via FilterListModel + CustomFilter (zoekveld + capability-dropdown). Events in Adw.ExpanderRow met Adw css-klassen success/error/warning (geen eigen CSS nodig). Verdwenen modellen = rijen uit de vorige snapshot, rood gemarkeerd. Pure logica (route-filter, removed) zit in view.py → headless testbaar; GTK-wiring in gtk_view.py.

- 2026-12-20 — **Stack: Python + GTK4/libadwaita (system python3) voor de UI; collector onder de vibe-python.** Reden: pygobject+GTK4.22 aanwezig op system python; vibe-python heeft `vibe.*` (nodig voor OIDC) maar geen `gi`. Tauri/Electron niet geïnstalleerd; native GTK is lichter en "desktop ui voor op linux".
- 2026-12-20 — **Hergebruik `~/.local/lib/mistral_route.py` ipv kopiëren.** Reden: credential-logica (OIDC provider, key-volgorde) leeft daar al en is in lokale tools bewezen. Wel caveat: private Vibe-API — controleer na elke Vibe-upgrade.
- 2026-12-20 — **State buiten de repo: `~/.local/state/modellen-dashboard/`.** Reden: zelfde patroon als mistral-model-watch; snapshots zijn runtime-data, geen code.
- 2026-12-20 — **New-alias detectie via snapshot-diff in de collector (elke 5 min via timer), niet alleen in de UI.** Reden: "kort een nieuwe alias bereikbaar" wil je ook vangen als de UI dicht is.
- 2026-12-20 — **Prijzen: seed in `data/prices.json` + best-effort refresh van docs.mistral.ai (dagelijks).** Reden: er is geen machine-readable pricing API; docs scrappen is brittle → bij falen behouden we de seed en loggen een event. Te evalueren na fase 3.
- 2026-12-20 — **Nano-review (mistral-5-0-nano)**: oordeel AANPASSINGEN GEWENST; majors = route-herstel-storm (67 valse model_new, live bevestigd), catalog-falen stil, ts-collisies, retentie zonder archief. Goedgekeurd door de mens: quick poll 30 s + change-only snapshots, route-storm fix, schema v2, archief+prune.

- 2026-12-20 — **Stabiele backlog-ID's en automatische close-out (WO-6.29/6.30).** Reden: MD-### ID's maken het verwijzen tussen ideeën en work orders eenvoudig; NORMS regel 11 laat een goedgekeurde push gevolgd worden door CI-controle en een docs-only statusupdate, zonder amend of force-push.
- 2026-12-20 — **Private trust boundaries voor budget en latency (WO-6.31/6.32).** Reden: budgetdata komt via een GET-only collector met gewhitelist en gevalideerde state; latency komt alleen via handmatige import. Raw responses worden alleen in de collector gewhitelist; private helpers en echte bedragen blijven buiten de GTK-UI, git en CI; raw measurements blijven buiten git, CI, logs en screenshots. Sinds WO-6.37/6.38 mogen uitsluitend gesanitiseerde latency-imports lokaal in de GTK-UI en CLI worden getoond.

- 2026-12-22 — **Latency-presentatie en GTK (WO-6.37/6.38).** Reden: handmatige latency-import moest ook in de app zichtbaar worden zonder benchmarks of credentials in de UI. `ModelDetail.latency` is optioneel, de CLI laadt `latency.json` apart en de dialoog toont groepen, unaggregated samples, errors, provenance en veroudering. De gebruiker keurde de dialoog visueel goed.
- 2026-12-22 — **Native events-expander (WO-6.39).** Reden: `Adw.ExpanderRow` alloceerde de eventinhoud niet en de hoofdcontent had geen scroller, waardoor het venster bij Laatste events kon verplaatsen. Native `Gtk.Expander` plus een scroller behoudt de 50-eventlimiet, read-state, reload en contentvolgorde. De gebruiker bevestigde op externe monitoren dat het venster blijft staan en dat hele-content-scroll en padding acceptabel zijn.

## Metrics (criterium 20)

- Te meten in volgende sessies: startup-tijd UI, aantal events per dag in history.json en prijs-refresh success-rate.
- CI: feature-run 50683782343 is via de GitHub API geverifieerd als **completed success**. Docs-only close-out runs worden lokaal gelogd volgens NORMS regel 11.
- CI: de push `77e6a13..3013a55` (feature-commits plus lokale docs-close-outs; `3013a55` zelf is docs-only) is door de gebruiker gerapporteerd als Actions **Success** voor head `3013a55` (niet onafhankelijk geverifieerd). De docs-only follow-up-push `3013a55..2e47f1f` is gepusht zonder nieuwe gedeelde statusronde volgens NORMS regel 11.
- Visuele review: acceptatie is specifiek geregistreerd voor model-details (WO-6.28) en het instellingenmenu (WO-6.29). De header/statusdesign uit WO-6.18 t/m WO-6.23 is geïmplementeerd; oudere WO-2.x-checklists zijn niet stilzwijgend als afzonderlijk visueel geaccepteerd gemarkeerd.
- Visuele review: de latency-dialoog (WO-6.38) is visueel geaccepteerd en de Laatste events-fix (WO-6.39) is op externe monitoren geaccepteerd, inclusief whole-content-scroll en padding.
