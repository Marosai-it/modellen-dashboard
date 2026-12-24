# BACKLOG — modellen-dashboard

Last updated: 2026-12-22

Open ideeën staan bovenaan, afgeronde onderdelen onderaan. Prioriteit loopt van P0 (risico/nu) naar P4 (nice-to-have); P2 zijn eerstvolgende features en P3 latere features. ID's blijven stabiel en worden niet hergebruikt. Status: 🔲 open, 🟡 in ontwerp of deels geïmplementeerd, ✅ afgerond of bestaand.

| ID | Idee | Prioriteit | Status |
|---|---|---|---|
| MD-001 | **Budgetoverzicht**: toon resterend budget, reset en PAYG-status voor API en Vibe via een read-only billing-bron. Gebruik gewhitelist en gevalideerde lokale JSON-state buiten de repo; geen raw responses, credentials of echte bedragen in git, CI of testfixtures. Refresh handmatig of laag-frequent, niet in de quick poll. | P2 | 🟡 WO-6.41 (lezer+CLI), WO-6.42 (producer + timer), WO-6.43 (GTK Budget-knop) — alleen visuele acceptatie door de mens open — design WO-6.31 |
| MD-002 | **Latency-historie**: toon handmatig gemeten latency per model en route uit gewhitelist lokale JSON-state buiten de repo. De app blijft GET-only en voert geen benchmark of private helper uit. Toon metric scope, timestamp, of tokenaantallen geschat zijn en verouderde data; geen raw logs of credentials. | P2 | 🟡 Loader, aggregatie, CLI en GTK in WO-6.34–6.38; producer open — design WO-6.32 |
| MD-003 | **Prijs-geschiedenis per model**: `price_changed` events omzetten naar prijs over tijd (grafiek). Ontwerp: kleine werkelijke-prijs-stapgrafieken per model met tekstuele deltas en expliciete datagrenzen; archief en een observatie-log zijn vervolgscope. | P3 | 🟡 Basis in WO-6.28; archief open |
| MD-004 | **Route-uptime**: beschikbaarheid per route berekenen uit `route_down`/`route_up` events. | P3 | 🔲 Open |
| MD-005 | **Timeline-overzicht**: events per week/maand in een grafiek (`Gtk.DrawingArea`), met filter op type/route en zoekveld in events. | P3 | 🔲 Open |
| MD-006 | **Probe-on-demand**: voor een model in `/v1/models` maar niet in de catalogus een 1-token completion doen om te controleren of het echt antwoordt, eventueel met `base_model` uit de response. Dit is een POST en is alleen toegestaan na een expliciete uitzondering op NORMS regel 2, met menselijke goedkeuring per actie. | P3 | 🔲 Open — POST-beleid nodig |
| MD-007 | **Export**: snapshot exporteren naar CSV/JSON. | P3 | 🔲 Open |
| MD-008 | **Vergelijking**: twee modellen side-by-side tonen (context, prijs, capabilities, reasoning levels). | P3 | 🔲 Open |
| MD-009 | **Eng/Nl-taalswitcher**: centrale vertaalcatalogus voor UI- en statuscopy, direct wisselen zonder herstart en een bewaarde voorkeur in de state-dir. De Nederlandse teksten staan nu hard-coded in `app.py`, `gtk_view.py` en `view.py`, dus dit is een cross-cutting feature. Open scope: alleen de GTK-UI, of ook `--dump` en documentatie. | P3 | 🔲 Open |
| MD-010 | **Vergelijkingen bij events**: bij verwante `model_new`/`model_removed` events een side-by-side diff van context, capabilities en prijs tonen (latest vs snapshot). | P4 | 🔲 Open |
| MD-011 | **Export**: history exporteren naar CSV/JSON. | P4 | 🔲 Open |
| MD-012 | **Notificatie bij nieuwe alias**: `notify-send`, zoals mistral-model-watch doet, of die state als extra bron integreren. | P4 | 🔲 Open |
| MD-013 | **Events-titel**: "(van 50)" is de limit en niet het totale aantal events. Toon alleen 'N ongelezen' of maak de limit instelbaar (30/50/100/alles). | P4 | 🔲 Open |
| MD-014 | **Andere providers (voorwaardelijk)**: alleen na een concrete provider en use case. Vereist schema/provider-registry, ToS/auth/GET-only-review, consistentie met timers, SSRF/redirect-bescherming en secret-scan-uitbreiding. Geen API-key-opslag of custom base-URL's in de UI zonder aparte security-beslissing. | P4 | 🔲 Voorwaardelijk |
| MD-015 | **Route-propagatie**: per-route `first_seen` en de kolommen 'Eerst op api'/'Eerst op oidc' bestaan al. Een expliciete delta-view die toont welke route een nieuwe alias als eerste kreeg, is nog open. | P3 | 🟡 Deel geïmplementeerd |
| MD-016 | **Basis filter/search**: zoeken op modelnaam/label, capability-filters en route-tabs zijn geïmplementeerd in WO-2.5 en WO-2.8. Uitgebreidere event-filters staan bij MD-005. | P3 | ✅ Bestaand — WO-2.5/2.8 |
| MD-017 | **Dark/light-override**: **Instellingen → Thema** biedt Systeem/Licht/Donker met bewaring in de private state-dir. Links in de header, zonder geneste popup en visueel geaccepteerd in WO-6.29. | P4 | ✅ WO-6.29 |
| MD-018 | **Model-detailweergave**: Details-knop opent een visueel beoordeelde dialoog met initialenavatar, gewhiteliste metadata, routes, capabilities, prijzen, lifespan, een prijs-stapgrafiek en een model-tijdlijn. Exact 180 tests collected en 180 passed, onafhankelijke review **SHIP** en visuele desktopacceptatie. Geen raw dictionaries of credential-fragmenten. | P2 | ✅ WO-6.28 |
| MD-019 | **Publiceren op GitHub**: publicatievoorbereiding en pushes zijn afgerond in WO-5.1 en vervolgsessies. De repo is sinds 2026-12-20 private; de sharing-regels blijven bindend. | P2 | ✅ WO-5.1 e.v. — nu private |
| MD-020 | **Gelezen/ongelezen**: stabiele event-ID's, read-state, per-event toggles, select-all, 'als gelesen markeren', ongelezen-teller en dimmen zijn afgerond in WO-4.3 en vervolgfixes. | P2 | ✅ WO-4.3 e.v. |
| MD-021 | **Levensduur per alias**: first_seen/removed, duur en flapping-detectie zijn afgerond in WO-4.4. De optionele `first_seen_range` blijft een mogelijk verfijning, geen blokkade. | P2 | ✅ WO-4.4 |
| MD-022 | **Retentie**: snapshots worden alleen bij echte wijzigingen plus één heartbeat per dag geschreven; genummerde snapshots roteren op 500 bestanden (WO-4.2 en WO-6.3). | P2 infra | ✅ WO-4.2/6.3 |
| MD-023 | **End-user setup**: één `setup.sh` (dependency-check, API-key eenmalig naar de lokale env-bron `~/.config/mistral/env` 0600 — nooit in de UI/repo, dan `install.sh` en systemd-timers) + Engelstalige README-sectie voor eindgebruikers + docs-consistency guard test (README vs `bin/`, `systemd/`, CLI-flags, INDEX) zodat docs niet stilletjes rotten. | P2 | ✅ WO-6.44 (guard) + WO-6.45 (setup.sh + README + NORMS-DoD) |
