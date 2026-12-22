# ARCHITECTURE — modellen-dashboard

Last updated: 2026-12-22

## Componenten

```
bin/modellen-dashboard          launcher UI (system python3, GTK4)
bin/modellen-dashboard-collect  collector (vibe-python; kan los/systemd-timer draaien)
src/modellen_dashboard/
├── collector.py                data ophalen + snapshots + history (draait onder vibe-python)
├── sources.py                  per-route model-ID's: api (env key), oidc (Vibe), catalog cache
├── prices.py                   prijzen laden/ refreshen (data/prices.json + docs.mistral.ai)
├── history.py                  snapshot-diff → events (new/removed/price-change)
├── model.py                    datamodel: ModelInfo, Snapshot, HistoryEvent (schema v3)
├── readstate.py                geleerde event-ID's en prune (read.json)
├── lifespan.py                 levensduur en flapping per alias
├── latency.py                  read-only latency-import en compatibele medianen; nog niet aan de UI gekoppeld
├── view.py                     pure presentatie: rijen, summaries, details en prijsreeksen
├── detail_view.py              GTK modeldetail-dialoog en prijs-stapgrafiek
├── settings.py                 private, niet-geheime UI-voorkeuren (thema)
├── updater.py                  git update via expliciete remote en huidige branch
├── app.py                      GTK4/Adw UI (system python3) + --dump (headless/CLI)
├── gtk_view.py                 herbruikbare GTK-componenten en tabellen
├── style.css                   zes semantische licht/donker-tokens via root-classes
└── __main__.py                 `python3 -m modellen_dashboard`
data/prices.json                gecachte prijzen (source + last_updated per entry)
tests/                          pytest: diff/history/prices parsing/snapshot schema
systemd/                        user units: collect (5 min), quick (30 s), prices (dagelijks)
```

## Twee interpreters — dit is expres

| Proces | Interpreter | Waarom |
|---|---|---|
| collector | **vibe-python** (`~/.local/share/uv/tools/mistral-vibe/bin/python`, val terug op `python3` met `import vibe`) | OIDC-route gebruikt `vibe.core.platform_auth` / `CliOidcPlatformCredentialProvider` via de bestaande credentialroute |
| UI | **system python3** | heeft pygobject/GTK4 (`gi`); de vibe-python heeft geen `gi` |

De UI leest alleen lokale JSON-state (snapshots, history, read-state en settings) uit de state-dir — nooit live credentials. De collector is het enige proces dat credentials aanraakt, via `~/.local/lib/mistral_route.py` (hergebruik, niet kopiëren). De launcher kan daarnaast een lokaal beheerde env-bron buiten de repo laden; agenten lezen die bron nooit.

## Dataflow

```
collector (vibe-python)
  ├─ sources.catalog_entries()  → ~/.vibe/model_catalog_cache.json (read-only; per-credential entries)
  ├─ sources.api_models()       → GET /v1/models met MISTRAL_BUDGET_KEY|MISTRAL_API_KEY (via mistral_route)
  ├─ sources.oidc_models()      → GET /v1/models via Vibe OIDC (via mistral_route)
  ├─ history: diff vs vorige snapshot → events (model_new / model_removed / price_changed)
  └─ schrijft: state-dir/snapshots/<ts>.json (change-only: alleen bij events of dag-heartbeat), latest.json (altijd), history.json (append, dedup op event-id, geroteerde events → history-archive.jsonl)
  └─ `--quick`: alleen /v1/models api+oidc — voor de 30 s systemd-timer (vangt kortlevende aliases)

UI (system python3, GTK4)
  ├─ leest state-dir/latest.json + history.json + read.json + settings.json
  ├─ auto-refresh elke 5 min: spawnt collector via bin/modellen-dashboard-collect (subprocess)
  └─ rendert tabellen, events, modeldetails en prijs-historiek; --dump print een platte tabel (headless/CI)
```

## State-dir (buiten de repo, zoals mistral-model-watch)

`~/.local/state/modellen-dashboard/`

- `latest.json` — meest recente snapshot (schema versie 3; v1/v2 migreren bij laden)
- `snapshots/<ts>.json` — history (geroteerd, max 500 bestanden)
- `history.json` — eventlog: `{ts, route, event, model, detail, id, window}`
- `history-archive.jsonl` — geroteerde events (append-only archief)
- `read.json` — geleerde event-ID's, gepruned tegen actuele history-ID's
- `settings.json` — niet-geheime UI-voorkeur voor thema (versie 1: `system`, `light` of `dark`)
- `latency.json` — gereserveerd contract voor gesanitiseerde handmatige latency-imports (versie 1); producer en UI-koppeling zijn nog open
- `collector.log` — alleen de laatste collectorrun (0600)
- `.collect.lock` — serialisatie van de collector (0600)

State-directories worden geforceerd op mode 0700 en state-bestanden op 0600. `load_previous()` kiest de nieuwste genummerde snapshot met een geparste timestamp ouder dan `latest.json`; ook als latest zelf geen genummerd bestand heeft (change-only). Ongeldige JSON-vormen worden als lege state of route-error behandeld. Afzonderlijke corrupte history/model-entries worden overgeslagen als er geldige entries overblijven; een volledig corrupte `history.json` of `latest.json` wordt nooit stilzwijgend overschreven — de collector stopt met een error om dataverlies te voorkomen.

## Contracten (interfaces)

- `settings.py`: `load_theme(path) -> str` leest alleen versie 1 met `system`, `light` of `dark`; een ontbrekende of corrupte file geeft `system` zonder te schrijven. `save_theme(path, theme)` weigert andere waarden en schrijft via een tijdelijk bestand in dezelfde map, `fsync`, mode 0600 en atomische `os.replace()`; de state-dir wordt 0700 en een mislukte replace behoudt de oude file. Onbekende JSON-velden worden niet overgenomen.
- `readstate.py`: read-state in state-dir/read.json (prune bij load tegen history-IDs); `mark_read(path, events, ids|None=all)`; `inbox()` sorteert ongelezen events newest-first op geparste timestamp voor directe aanroepers. De UI gebruikt `filter_unread()` op de al gesorteerde `event_slices()`-lijst, zodat er niet tweemaal wordt gesorteerd. Als minstens één timestamp onparseerbaar is, gebruiken inbox en geschiedenis omgekeerde bestandsvolgorde als expliciete legacy-fallback.
- `latency.py` (WO-6.34, nog niet aan de app gekoppeld): `load_latency(path) -> LatencyImport` leest alleen het meegegeven JSON-pad en schrijft nooit. `status` is `ok`, `missing` of `invalid`; alleen `invalid` heeft de vaste error `invalid_state`. Topniveau vereist versie exact integer 1, een geldige ISO-`imported_at` via `parse_ts()` (naive timestamps worden als UTC gelezen) en een `measurements`-lijst. Onbekende velden worden genegeerd; één misvormd bekend veld maakt de hele import `invalid` zonder raw JSON of exceptiondetails in het resultaat. Metingen worden naar `LatencyMeasurement` gewhitelist met verplichte model/route/measured_at/metric_scope/protocol_id/status, route alleen `api`/`oidc`, en optionele model_version, run-context, tokens en tokens_estimated; run_index≥0, runs≥1, max_tokens≥1 en tokens≥0. Metriekwaarden zijn decimale strings of null en moeten eindig en niet-negatief zijn; integers en bools worden strikt op type gevalideerd. Er is geen aanvullende magnitude- of veldlengtelimiet. Bij error zijn `ttft_s`/`first_output_s`/`total_s`/`tokens_per_s` verplicht null; tokens en tokens_estimated blijven optionele context. Error-metingen gebruiken alleen `timeout`, `network`, `invalid_response`, `credential_unavailable` of `unavailable`. De loader handhaaft geen bestandsrechten; 0700/0600 en atomic writes zijn producer-scope. Producer en UI zijn afzonderlijke work orders.
- `latency.py`-aggregatie (WO-6.35, nog niet aan de app gekoppeld): `aggregate_latency(measurements) -> LatencyAggregation` levert `groups` en `unaggregated`. Alleen `ok`-metingen met een expliciete `model_version` en exact dezelfde `model`/`route`/`metric_scope`/`protocol_id`/`model_version` vormen een `LatencyGroup`; ontbrekende versies blijven unaggregated en error-metingen worden overgeslagen. Groepen sorteren op de volledige sleutel en samples op `parse_ts()`-tijdstip gevolgd door `run_index`; volledige ties behouden de inputvolgorde. `sample_count` telt de ok-samples in de groep; elke `LatencyMedian` heeft een eigen `count` voor niet-null waarden. `tokens_per_s` gebruikt alleen samples met `tokens` als integer én `tokens_estimated is False`.
- `LatencyMedian` (WO-6.35): `value` is een `Decimal` of `None`, `count` behoudt het aantal gebruikte invoerwaarden en `error` is standaard `None`. Oneven medianen en identieke middelste waarden worden direct teruggegeven zonder rekenwerk. Even medianen gebruiken exacte integer-coëfficiënten zonder float-conversie of Decimal-context-afronding. Als de geschatte coëfficiënt meer dan `MAX_MEDIAN_DIGITS = 4000` cijfers vereist of het resultaat niet representeerbaar is, dan is `value=None`, `error="precision_limit"` en blijft `count` behouden. Een lege metric heeft `count=0` en `value`/`error` gelijk aan `None`. Er is geen p95 of ranking.
- `app.py`: `run_collector()` geeft een `Popen` of `None`; `CollectorMonitor` voorkomt dubbele start en `start_monitored_collector()` meldt een terminale status vóór een nieuwe run. `StatusBoard` houdt `snapshot_missing`, `collector_state`, `collector_exit_code`, `update_message` en `update_state` gestructureerd bij; `operation_banner_model()` levert berichten plus expliciete busy/error-vlaggen. Een eerdere collectorfout blijft tijdens een retry zichtbaar, maar een ontbrekende collector onderdrukt de oude exitcopy. De GUI opent zonder snapshot met een lege staat; `--dump` geeft dan exit 1. `STACK_VIEWS` begint met `all` (Alle routes), dat in de CLI en `build_rows()` naar `route=None` mapt. Update vraagt bevestiging via `AlertDialog` met een `MessageDialog`-fallback en start niet naast een collector. De GUI laadt `settings.json` en past Systeem/Licht/Donker vóór de eerste `present()` toe via de gedeelde `Adw.StyleManager` (`DEFAULT`/`FORCE_LIGHT`/`FORCE_DARK`). **Instellingen** staat via `pack_start()` links in de header; Update en Verversen blijven rechts. De gemeenschappelijke outer is de thema-root voor `notify::dark`; dezelfde signaalstroom werkt hoofdvenster, detail-dialoog en chart bij. Een save-fout toont een vaste melding met **Opnieuw opslaan**, zonder exceptiontekst of paden. Heractivatie presenteert het bestaande venster in plaats van providers en timers te dupliceren. `collector.log` wordt per start afgekapt (0600).
- `updater.py`: `update_repo()` kiest expliciet `origin` (of de eerste remote) en de huidige branch, zodat `git pull --ff-only` ook zonder upstream-config werkt. Een detached HEAD geeft een vaste veilige fout. Meldingen bevatten geen ruwe git-output, zodat remote-URLs, credentials en lokale paden niet in de UI terechtkomen.
- `history.parse_ts(ts) -> datetime | None` (WO-6.36): parse ISO-timestamps, wijs naive waarden UTC toe en normaliseer aware waarden naar UTC. `TypeError`, `ValueError` en `OverflowError` geven `None`, inclusief conversies buiten het representeerbare datumbereik; aanroepers gebruiken hun bestaande fallback. `view._format_timestamp()` en `detail_view._chart_date()` vangen ook een `OverflowError` bij de lokale `astimezone()`-conversie af en tonen respectievelijk `onbekende tijd` en `onbekend`.
- `lifespan.py`: `compute_lifespans(history, latest) -> list[LifespanRow]` — per alias: status, first/last, appearances, removals, flapping (≥2 nieuw én ≥1 weg), duur, per-route first_seen. Tab 'Levensduur' in de UI. Sinds WO-6.36 gebruikt lifespan de gedeelde `parse_ts()` voor duur en sortering. Geldige timestamp-paren voor `first_seen`, `last_seen` en `route_first` worden chronologisch vergeleken op het genormaliseerde tijdstip; bij een ongeldig paar blijft de bestaande string-vergelijking als fallback gelden. Naive timestamps volgen daarbij de gedeelde UTC-interpretatie.
- `model.py` (schema v3 sinds 2026-12-20): `ModelInfo(..., route_first_seen: dict[route, ts])`, `Snapshot(version=3, ts, prev_ts, models, routes_ok, routes_error, routes_checked, routes_with_prior_data)`. Versies 1, 2 en 3 worden geaccepteerd via `SUPPORTED_SNAPSHOT_VERSIONS`; ontbrekende trackingvelden bij v1/v2 migreren naar `None`. `HistoryEvent(ts, route, event, model, detail, id, window)` blijft ongewijzigd — `id` = sha1(ts|route|event|model)[:12], `window` = detectie-venster `prev_ts..ts`.
- `collector.collect(state_dir, routes=sources.ROUTES, prices_path=None, refresh_prices=False, now=None) -> tuple[Snapshot, list[HistoryEvent]]`; serialiseert de volledige collect met `flock` op `state-dir/.collect.lock` (0600), inclusief timestamp, fetch, diff en state-writes. `routes_checked` registreert alle geprobeerde routes inclusief fouten. `routes_with_prior_data` bevat alleen eerdere model-routecombinaties en statuskeys die daadwerkelijk in de nieuwe snapshot zichtbaar blijven; succesvolle vervangingen en overschreven status-only routes tellen niet mee. Vóór een snapshot-write valideert de collector de history met `validate_history_for_append()`, zodat corrupte history niet eerst latest bijwerkt en een retry het event opnieuw kan loggen. `sources.py` verwerpt misvormde payloads en ongeldige model-entries; onverwachte exceptions leveren alleen de typenaam op, zonder exceptiontekst of paden. Een echte lege `data`/`models`-lijst blijft een succesvolle, autoritatieve meting.
- `history.diff(old: Snapshot | None, new: Snapshot) -> list[HistoryEvent]`: `price_changed`-details worden vóór serialisatie gewhitelist tot `input`/`output`/`cached_input`/`currency`. Alleen eindige numerieke waarden en USD/EUR zijn toegestaan; ongeldige bekende velden onderdrukken het event en extra metadata komt niet in de detail-JSON.
- `view.build_snapshot_summary(snapshot, busy_routes=()) -> SnapshotSummary | None`: pure presentatie-logica voor actualiteit, modelltelling en route-statussen zonder ruwe dictionaries. Onderscheidt volledige versus gedeeltelijke/legacy runs en attempted/carried/onbekende routes; lege error-strings bij een geslaagde route tellen niet als fout. `collector_failure_message()` en `collector_unavailable_message()` gebruiken dezelfde tri-state voor weergavegegevens; `dump_text()` gebruikt deze samenvatting in plaats van ruwe `routes_ok`. `fmt_event()` toont geen onbetrouwbare detailtekst: alleen de vaste `route_recovery`-marker of prijsvelden met eindige numerieke waarden en USD/EUR. None, NaN, oneindig, zeer grote integers en misvormde details krijgen de vaste fallback `prijsdetails onleesbaar`.
- `view.build_model_detail(info, lifespan, events, snapshot) -> ModelDetail`: gewhitelist presentatiemodel met identiteit, deterministische initialen, publisher, beschrijving, context, capabilities, prijzen, route-aanwezigheid versus routeconditie, lifespan en recente eventtekst. Het huidige snapshotmodel bepaalt aanwezigheid; bij een verwijderd model blijven laatste bekende metadata en prijzen zichtbaar met status `verdwenen`. `catalog_sources`, credentials en ruwe details zijn uitgesloten. `model_initials()` levert lokale avatar-initialen zonder netwerk.
- `view.build_price_history(info, events, snapshot, metric) -> PriceHistory`: prijsreeksen per metric en valuta met `PricePoint`-stappen (`baseline`/`change`/`current`), echte timestamps, een observatie uit de actuele snapshot en absolute/percentuele deltas met positieve basis. Ontbrekende of ongeldige waarden, valuta-wissels en onbekende tijden geven expliciete gaps en warnings; er wordt geen vlakke historie verzonnen. `ModelDetail.price_history` bevat input, output en cached input.
- `view.format_price_series_summary(series, metric)`: gedeelde eerlijke samenvatting voor chart, dialoog en CLI. `PriceSeries.has_observation` onderscheidt een actuele observatie van alleen historische punten; zonder actuele observatie toont de samenvatting `Niet bekend` en geen delta, en bij een verwijderd model `Laatst bekend` met een historische delta.
- `view.dump_model_detail(detail)` en `app --dump-model MODEL_ID`: platte tekst voor identiteit, routes, capabilities, prijzen, levensduur, prijsreeksen met afzonderlijke punten en de model-tijdlijn. Gebruikt dezelfde samenvatting en whitelist als de UI, zonder raw JSON of credential-fragmenten.
- `view.build_model_timeline(info, events) -> list[TimelineEvent]: gefilterde model- en route-events met bekende types, UTC-sortering en ongeldige tijden achteraan. Plain Dutch labels voor model-, route- en prijs-events; gemengde prijsrichtingen blijven generiek en ontbrekende waarden, valuta-wijzigingen en onleesbare details krijgen veilige tekst zonder raw JSON of exceptions. `ModelDetail.timeline` en `price_history` worden door `build_model_detail()` gevuld; onbekende eventtypes zijn ook uit de teksthistory geweerd.
- `gtk_view.py`: `SnapshotSummary`, `RouteStatusButton`, `OperationBanner` en `EmptyState` presenteren die pure modellen met toegankelijke labels, toetsenbordbediende detail-popovers en expliciete busy/error-vlaggen. `SettingsMenu` is een toegankelijke **Instellingen**-popover met drie radioknoppen zonder geneste popup; de waarden komen uit `settings.THEMES`. Een succesvolle keuze sluit de popover, een mislukte save houdt hem open met een vaste foutmelding plus **Opnieuw opslaan**, en **Sluiten** sluit hem altijd expliciet. `RouteStatusButton.close_popover()` ruimt popovers deterministisch op vóór vervanging. `DataTable` onderscheidt geen data van een leeg filterresultaat via zowel store- als sort-model-`items-changed`. `style.css` definieert Canvas, Surface, Ink, Primary, Success tint en Attention tint expliciet voor root `.dashboard` en `.dashboard.dark`; Canvas is ook On primary. De app koppelt deze root-class aan `notify::dark` en gebruikt `.dashboard-content` voor de buitenpadding. `DataTable.set_operation_error()` onderdrukt generieke leegcopy tijdens een collector-fout. `build_events_expander(..., unread_count=...)` scheidt de volledige ongelezen-telling van de zichtbare 50 rijen en start dicht; de app herlaadt na markeren uit dezelfde actuele history en read-state, zodat inbox en Geschiedenis niet uit elkaar lopen. `DataTable` deelt de samengestelde `ColumnViewSorter` met de `SortListModel`, zodat headerklikken en richting ook echt de rijen herordenen. Datumkolommen gebruiken `parse_ts()` voor chronologie over tijdzones heen; route-timestamps blijven volledig voor sortering en worden alleen voor weergave afgekapt.
- `gtk_view.ModelCell`: modelnaam en Details-knop alleen wanneer een callback is meegegeven; bestaande tabellen zonder callback behouden gewone labels en hun sorteergedrag.
- `detail_view.ModelDetailDialog`: gebruikt `Adw.Dialog` met een modale `Gtk.Window`-fallback, een initialenavatar, responsieve secties, route-chips, prijsrijen, levensduur en een inline uitklapbare tijdlijn. De dialoog volgt `notify::dark` en ontkoppelt die handler zowel bij sluiten als bij dispose. De `Gtk.Window`-fallback gebruikt `close-request` en een Escape-controller.
- `detail_view.PriceChart`: een `Gtk.DrawingArea` voor één `PriceSeries`, met staplijnen, assen en raster, observatie-markers, gap-onderbrekingen en een gestippelde onbekende staart. De minimale breedte is 320 px voor smalle vensters. `set_series()` werkt het accessible label en de tooltip bij met metric, valuta, actuele prijs, delta, status en gaps. Kleuren volgen `Adw.StyleManager`; er zijn geen gradiënten of animaties.
- `ModelDetailDialog` prijssectie: metric- en valutakeuze via `Gtk.DropDown` en `Gtk.StringList`, met voorkeur voor de actuele reeks. Toont `PriceChart`, een tekstuele samenvatting met prijs en deltas, warnings en een expliciete empty state. De samenvatting deelt `format_price_series_summary` en markeert ontbrekende actuele observaties als `Niet bekend` of `Laatst bekend`. Met **Toon prijspunten** zijn alle observaties ook met toetsenbord beschikbaar. `_sync_theme()` plant een chart-redraw; missende basis en gaps blijven zichtbaar in plaats van een verzonnen lijn.
- `app._open_model_detail()`: laadt actuele of vorige snapshotdata, bouwt het detailmodel met `build_model_detail()`, houdt maximaal één dialoog bij en toont een veilige melding als het model ontbreekt.
- `prices.load(path) -> dict[str, dict[str, Any]]`; `prices.refresh(path, fetcher=...) -> bool`. Parser en loader valideren valuta en numerieke velden; een rij mag geen valutasymbolen uit een buurrij overnemen. `valid_price_number()` en `valid_price_currency()` delen validatie met history en view: bools, niet-eindige floats en integers die `math.isfinite()` laten overlopen worden veilig geweigerd. Prijsdiffs vergelijken alleen `input`/`output`/`cached_input`/genormaliseerde `currency`, met ontbrekende valuta als USD en zonder events voor None→waarde.
- CLI-contract collector: exit 0 bij succes (ook als een route faalt — dan `routes_ok[route]=false` + event `route_down`), exit 1 bij totale failure. Output: JSON summary op stdout. `routes_error` behoudt zijn dict-vorm maar waarden zijn vastgezet op `zie latest.json`; alleen de vaste `route_recovery`-marker blijft in eventdetails behouden; alle andere eventdetails, inclusief `price_changed`, zijn leeg in deze JSON-output. Onverwachte hoofd-exceptions rapporteren alleen de typenaam.

## Prijzen (periodiek updaten)

`data/prices.json` in de repo = seed/curated (prijzen zoals op docs.mistral.ai, plus eigen config). `prices.refresh()` fetcht `https://docs.mistral.ai/pricing` (best effort, timeout 15s) en parseert model + in/out-prijzen; bij parse-falen: behoud bestaande file, wel event `price_refresh_failed`. De systemd-timer draait de collector elke 5 min; de prijs-refresh draait los daarvan (dagelijks) via `collector --refresh-prices` — zie ROADMAP.

## Security

- Geen secrets in repo, logs of snapshots. `.env` in `.gitignore`. Collector logt NOOIT de key (mistral_route print geen key).
- State-dir mode 0700, bestanden 0600 (zelfde als mistral_model_watch).
