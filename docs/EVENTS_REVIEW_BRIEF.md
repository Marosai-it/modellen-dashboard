# Review-brief — events-feature (historisch ontwerp)

> Historisch document uit WO-4.x. De ideeën zijn deels geïmplementeerd; de actuele status staat bij MD-003, MD-004, MD-005, MD-015, MD-020, MD-021 en MD-022 in `docs/BACKLOG.md`. Onderstaande tekst is niet meer leidend.

Oorspronkelijke context: het dashboard bewaart events in `~/.local/state/modellen-dashboard/history.json`
(eventlog: `model_new`, `model_removed`, `route_up`, `route_down`, `price_changed`, met ts/route/model/detail; nu gemaxd op 2000 events) en snapshots elke 5 min in `snapshots/` (rotatie 500 bestanden).

De mens verwacht dat sommige aliases maar kort bereikbaar zijn (test-deploys) en daarna weer verdwijnen — dat moet het dashboard goed kunnen volgen.

## Oorspronkelijke reviewideeën (historie; huidige ID's in BACKLOG)

1. **Gelezen/ongelezen**: stabiel event-ID (hash ts+route+event+model) op HistoryEvent; read-state in `state/read.json`; per-event toggle + select-all + "als gelezen markeren"; ongelezen badge in de expander-titel.
2. **Levensduur per alias**: per model first_seen → removed; duur "bereikbaar"; flapping-detectie (verdwijnt en komt terug). Eventueel `first_seen_range` per event (detectietijd ≠ echte verschijn-tijd bij 5-min polling).
3. **Prijs-geschiedenis per model** uit price_changed events.
4. **Route-propagatie**: first_seen per route (api vs oidc) → welke route kreeg een alias als eerste.
5. **Route-uptime** uit route_down/up.
6. **Timeline-overzicht** (events per week/maand, filter op type/route).
7. **Retentie**: snapshot alleen wegschrijven bij echte change + 1 heartbeat/dag (oorspronkelijke aanname: elke 5 min, rotatie 500 → ~3,5 dag; inmiddels is change-only + heartbeat/dag geïmplementeerd in MD-022).

## Review-vragen

1. Is het event-ID-ontwerp (hash van ts+route+event+model) robuust genoeg voor read-state? Wat als history.json gerotateerd wordt (events verdwijnen) — hoe gedraagt read-state zich dan?
2. Is "levensduur per alias" + flapping-detectie volledig uit de huidige events af te leiden, of missen we data (bv. een alias die binnen één 5-min interval verschijnt én verdwijnt — valt nu tussen de mazen)? Zo ja: wat is de minimale dataverrijking om dat te vangen?
3. Welke van de 7 ideeën heeft de beste waarde/moeite-ratio voor de use-case "kortlevende test-aliases volgen"? Is er een goedkoper alternatief dat hetzelfde oplevert?
4. Retentie (historische vraag): klopte de oorspronkelijke rekensom (288 snapshots/dag, rotatie 500 ≈ 3,5 dag)? Is "alleen bij change + heartbeat" veilig genoeg voor reconstructie achteraf, of verlies je dan te veel?
5. Zie je gaps/risico's in de huidige collector/history-code (history.py, collector.py, model.py) die deze features in de weg staan? (bv. events zonder stabiele id, snapshots zonder diff-ankers)
6. Iets dat we NU al anders moeten doen zodat maanden-later-analyse makkelijk blijft?

## Te reviewen code

`src/modellen_dashboard/model.py` (HistoryEvent/Snapshot), `history.py` (diff/append_events/load_previous), `collector.py` (collect/main), `view.py` (build_rows/recent_events).
