# VISION — modellen-dashboard

Last updated: 2026-12-20

## Wat

Een native Linux-desktopapp (GTK4/libadwaita) met één overzichtelijk scherm waarop je ziet welke modellen Mistral aanbiedt — niet alleen de officiële catalogus, maar ook alles wat er écht via de API bereikbaar is per credential-route (API-key en Vibe OIDC), plus prijzen, capabilities en een geschiedenis van kort/new bereikte aliases.

## Waarom

Tijdens het debuggen van `mistral-large-4-0` vs `mistral-large-latest` bleek: de curated catalogus (Vibe's `model_catalog_cache.json`) lijst `mistral-large-latest` helemaal niet, terwijl `/v1/models` hem wél serveert (mogelijk als float naar een ouder model). Welke aliases er op een gegeven moment wél/niet bereikbaar zijn — en wanneer er een nieuwe bijkomt — is nu niet zichtbaar. Dit dashboard maakt dat wel zichtbaar.

## Voor wie

De gebruiker zelf (single-user, local desktop, Linux). Geen server, geen multi-user, geen auth-laag in de app zelf — credentials regelt de collector via env/Vibe-OIDC.

## Wat het NIET is

- geen replacement voor `mistral-budget` (budget blijft die CLI; zie BACKLOG voor een optionele integratie);
- geen model-benchmark-tool (speedcheck4 blijft daarvoor bestaan);
- geen write-acties naar Mistral (read-only: models list, catalog, prijzen).

## Success-criteria

1. Na opstarten zie je binnen 2 seconden een tabel met alle modellen, gemarkeerd per route (API/OIDC/catalogus).
2. Een "Nieuw sinds <datum>"-sectie toont aliases die nieuw zijn erschienen sinds de vorige snapshot (ook als de UI dicht was — de collector draait via systemd timer).
3. Per model zie je prijs (in/out per Mtok), context window en capabilities (vision/reasoning) als die bekend zijn.
4. `bin/modellen-dashboard-collect` draait los van de UI en logt elke change in `history.json`.
