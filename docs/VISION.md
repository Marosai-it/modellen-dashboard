# VISION — modellen-dashboard

Last updated: 2026-12-22

## Wat

Een native Linux-desktopapp (GTK4/libadwaita) met één overzichtelijk scherm waarop je ziet welke modellen Mistral aanbiedt — niet alleen de officiële catalogus, maar ook alles wat er écht via de API bereikbaar is per credential-route (API-key en Vibe OIDC), plus prijzen, capabilities, optioneel handmatig geïmporteerde latency-metingen en een geschiedenis van kortlevende aliassen.

## Waarom

Tijdens het debuggen van `mistral-large-4-0` vs `mistral-large-latest` bleek: de curated catalogus (Vibe's `model_catalog_cache.json`) lijst `mistral-large-latest` helemaal niet, terwijl `/v1/models` hem wél serveert (mogelijk als alias naar een ouder model). Welke aliassen er op een gegeven moment wél/niet bereikbaar zijn — en wanneer er een nieuwe bijkomt — is nu niet zichtbaar. Dit dashboard maakt dat wel zichtbaar.

## Voor wie

De gebruiker zelf (single-user, local desktop, Linux). Geen server, geen multi-user, geen auth-laag in de app zelf — credentials regelt de collector via env/Vibe-OIDC.

## Wat het NIET is

- geen budgetbeheerder; MD-001 is alleen een read-only budgetoverzicht in design, met implementatie nog open;
- geen model-benchmark-tool; MD-002 is handmatige latency-import. Loader, aggregatie, CLI en GTK zijn geïmplementeerd; alleen de private producer is nog open en de app blijft GET-only;
- geen write-acties naar Mistral (read-only: models list, catalogus, prijzen).

## Success-criteria

1. Na opstarten zie je binnen 2 seconden een tabel met alle modellen, gemarkeerd per route (API/OIDC/catalogus).
2. Een events-inbox toont nieuwe/verdwenen aliassen en ongelezen events, ook als de UI dicht was — de collector draait via systemd timer.
3. Per model zie je prijs (in/out per Mtok), context window en capabilities (vision/reasoning) als die bekend zijn.
4. `bin/modellen-dashboard-collect` draait los van de UI en logt elke change in `history.json`.
