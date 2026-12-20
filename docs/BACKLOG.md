# BACKLOG — modellen-dashboard

Last updated: 2026-12-20

Open ideeën, nog niet gepland. Prioriteit P0 (risico/nu) → P4 (nice-to-have). Afgeronde onderdelen staan onderaan om het overzicht actueel te houden.

## P2 — eerstvolgende features

- **Budget-tile**: output van `~/.local/bin/mistral-budget -j` tonen in de header (API-pot vs VIBE-pot, rest, reset). Bron: bestaand script, read-only.
- **Speedcheck-koppeling**: knop "speedcheck" die `speedcheck4` draait voor het geselecteerde model en de latency in de tabel zet (cache in state-dir).

## P3 — latere features

- **Prijs-geschiedenis per model**: `price_changed` events omzetten naar prijs over tijd (grafiek). Lokaal ontwerp: `docs/sessions/plans/plan-price-trends.md` (gitignored): voorstel voor kleine werkelijke-prijs-step-grafieken per model met tekstuele deltas en expliciete datagrenzen; archief en een observatie-log zijn vervolgscope.
- **Route-uptime**: beschikbaarheid per route berekenen uit `route_down`/`route_up` events.
- **Timeline-overzicht**: events per week/maand in een grafiek (`Gtk.DrawingArea`), met filter op type/route en zoekveld in events.
- **Probe-on-demand**: voor een model in `/v1/models` maar niet in de catalogus een 1-token completion doen om te controleren of het echt antwoordt, eventueel met `base_model` uit de response. Dit is een POST en vereist expliciete menselijke goedkeuring per actie (NORMS regel 2).
- **Export**: snapshot exporteren naar CSV/JSON.
- **Vergelijking**: twee modellen side-by-side tonen (context, prijs, capabilities, reasoning levels).
- **Eng/Nl-taalswitcher**: centrale vertaalcatalogus voor UI- en statuscopy, direct wisselen zonder herstart en een bewaarde voorkeur in de state-dir. De Nederlandse teksten staan nu hard-coded in `app.py`, `gtk_view.py` en `view.py`, dus dit is een cross-cutting feature. Open scope: alleen de GTK-UI, of ook `--dump` en documentatie.

## P4 — nice-to-have

- **Vergelijkingen bij events**: bij verwante `model_new`/`model_removed` events een side-by-side diff van context, capabilities en prijs tonen (latest vs snapshot).
- **Export**: history exporteren naar CSV/JSON.
- **Notificatie bij nieuwe alias**: `notify-send`, zoals mistral-model-watch doet, of die state als extra bron integreren.
- **Events-titel**: "(van 50)" is de limit en niet het totale aantal events. Toon alleen 'N ongelezen' of maak de limit instelbaar (30/50/100/alles).
- **Andere providers (voorwaardelijk)**: alleen na een concrete provider en use case. Vereist schema/provider-registry, ToS/auth/GET-only-review, consistentie met timers, SSRF/redirect-bescherming en secret-scan-uitbreiding. Lokaal ontwerp: `docs/sessions/plans/plan-dashboard-ideas.md` (gitignored); geen API-key-opslag of custom base-URL's in de UI zonder aparte security-beslissing.

## Gedeeltelijk geïmplementeerd

- **Model-detailweergave (implementatie klaar, visuele review volgt)**: Details-knop opent een dialoog met initialenavatar, gewhiteliste metadata, routes, capabilities, prijzen, lifespan, een prijs-stapgrafiek en een model-tijdlijn. Lokaal ontwerp: `docs/sessions/plans/plan-model-detail.md` (gitignored); 180 tests groen. Geen raw dictionaries of credential-fragmenten.
- **Route-propagatie (P3)**: per-route `first_seen` en de kolommen 'Eerst op api'/'Eerst op oidc' bestaan al. Een expliciete delta-view die toont welke route een nieuwe alias als eerste kreeg, is nog open.

## Bestaand gedrag — geen actie nodig, tenzij een override gewenst is

- **Dark/light (P4)**: de app volgt het systeem al via libadwaita. Alleen een eigen handmatige override is nog niet geïmplementeerd.
- **Basis filter/search (P3)**: zoeken op modelnaam/label, capability-filters en route-tabs zijn geïmplementeerd in WO-2.5 en WO-2.8. Uitgebreidere event-filters staan bij de timeline hierboven.

## Afgerond — niet meer open

- **Publiceren op GitHub (P2)**: publicatievoorbereiding, publieke repo en pushes zijn afgerond in WO-5.1 en vervolgsessies.
- **Gelezen/ongelezen (P2)**: stabiele event-ID's, read-state, per-event toggles, select-all, 'als gelesen markeren', ongelezen-teller en dimmen zijn afgerond in WO-4.3 en vervolgfixes.
- **Levensduur per alias (P2)**: first_seen/removed, duur en flapping-detectie zijn afgerond in WO-4.4. De optionele `first_seen_range` blijft een mogelijk verfijning, geen blokkade.
- **Retentie (P2 infra)**: snapshots worden alleen bij echte wijzigingen plus één heartbeat per dag geschreven; genummerde snapshots roteren op 500 bestanden (WO-4.2 en WO-6.3).
