# NEXT_SESSION — modellen-dashboard (working memory)

Last updated: 2026-12-23

> Repository-visibility: **private** sinds 2026-12-20. Oudere vermeldingen van een publieke repo zijn historisch; de strikte secret- en sharing-regels blijven bindend.
>
> Voltooide work orders zijn gearchiveerd in `docs/archive/` (zie `docs/archive/NEXT_SESSION-2026-12-22.md` voor WO-1.1 t/m WO-6.39). Houd dit bestand kort: alleen de actieve work order + het slotblok. Archiveer voltooide orders na elke sessie — dit bestand is de leeslijst van elke agent.

## Work orders

Er is geen actieve work order. De private producer is de volgende kandidaat en vereist expliciete goedkeuring voor werk buiten de repo met uitsluitend synthetische input. MD-001 blijft een alternatief met een eigen credential-scope; MD-013 blijft een afzonderlijk backlogpunt.

## Slotblok (na WO-6.39)

- Datum: 2026-12-22
- Status: de push `77e6a13..3013a55` is als fast-forward geverifieerd en `HEAD` was gelijk aan `origin/main`. De gebruiker rapporteert Actions **Success** voor `3013a55`; de agent kon dit niet onafhankelijk verifiëren omdat `gh` en check-runs-toegang ontbreken en de browser een private-repo-404 gaf. De oude CI-status van `9b3ed82` blijft onverifieerd.
- Wijziging: WO-6.36–6.39 leverden timestamp-robustheid, latency-presentatie en CLI, latency-hardening en GTK, en native `Gtk.Expander` plus een scroller voor de volledige hoofdcontent. Geen producer, netwerk, credentials of echte measurements.
- Verificatie: de feature-trees doorstonden gerichte en volledige tests, no-gi-simulaties en secret-scans; onafhankelijke reviews zijn **SHIP**. WO-6.38 en WO-6.39 hebben ook visuele acceptatie door de gebruiker. Diffs: 202/19 (WO-6.36), 495/4 (WO-6.37), 163 en 380 (WO-6.38) en 76/18 (WO-6.39), telkens toevoegingen/verwijderingen.
- Open voor een volgende sessie: zie "Work orders" hierboven.
- Privacy: alleen synthetische data en tijdelijke probes gebruikt; geen env-bestanden, credentials of live output gelezen en geen benchmarks uitgevoerd. De push gebruikte de bestaande SSH-remote; de private repo is niet anoniem omzeild.
- Blokkades: geen voor de door de gebruiker gemelde close-out. Onafhankelijke Actions-verificatie blijft een beperking; de oude `9b3ed82`-status is nog steeds niet opgehaald.
