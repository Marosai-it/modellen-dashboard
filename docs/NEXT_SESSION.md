# NEXT_SESSION — modellen-dashboard (working memory)

Last updated: 2026-12-20

## Actieve work orders

- [x] **WO-6.31 Budgetoverzicht design spike** — ✅ 2026-12-20: het design is geaccepteerd. MD-001 is publiek generiek zonder scriptkoppeling en blijft open voor implementatie. Het lokale, gitignored ontwerp beschrijft een GET-only collector in het bestaande vibe-python/credentialpad met uitsluitend de budgetcredential of OIDC, gewhitelist en gevalideerde `budget.json` (0600) buiten de repo en een UI die alleen dat bestand leest. Fallback is een private producer met hetzelfde contract. Er is geen implementatiecode geschreven en geen env-bestand of live output gelezen. Commit/push is goedgekeurd; exacte staged-tree-verificatie en CI-close-out volgen volgens NORMS regel 11.

- [x] **WO-6.30 Backlog met stabiele ID's** — ✅ 2026-12-20: `docs/BACKLOG.md` heeft één compacte tabel met 22 rijen (MD-001 t/m MD-022) in de kolommen ID/Idee/Prioriteit/Status. Alle 22 vorige items zijn behouden, ID's zijn sequentieel en uniek en elke rij heeft vier kolommen. MD-003 onderscheidt de bestaande prijsbasis in WO-6.28 van het open archief; er zijn geen lokale plannen of private projectdetails gepubliceerd. De exacte staged tree doorstond 200 tests en de secret-scan. Feature-commit `33f8b54` is gepusht en Actions-run 50681499259 is groen.

- [x] **WO-6.28 Model-detailweergave** — ✅ 2026-12-20: pure builders, ModelCell, responsieve dialoog met initialenavatar, app-integratie, prijs-stapgrafiek en model-tijdlijn zijn geïmplementeerd. Reviewfixes omvatten `close-request`, Escape, theme-disconnect bij sluiten, `has_observation`, 320 px minimumbreedte, een toetsenbordbare puntenlijst en `--dump-model`. Exact 180 tests collected en 180 passed, secret-scan schoon, onafhankelijke review **SHIP** en visuele desktopacceptatie door de gebruiker. Geen collector-/schema-wijzigingen, netwerkcalls of raw dictionaries.

- [x] **WO-6.29 Veilige instellingen: thema-override** — ✅ 2026-12-20: **Instellingen** staat links in de header en biedt drie radiokeuzes (Systeem/Licht/Donker) zonder geneste popup via de gedeelde `Adw.StyleManager`; een succesvolle keuze sluit de popover en **Sluiten** is altijd beschikbaar. `settings.json` is versie 1, atomair geschreven in de private state-dir (0600), met corrupte-file-fallback en **Opnieuw opslaan** na een save-fout. Hoofdvenster, detail-dialoog en chart volgen dezelfde thema-status. Exact 200 tests groen, secret-scan schoon, drie onafhankelijke reviewrondes **SHIP** en visuele desktopacceptatie. De wijziging is in twee lokale commits gepusht; Actions-run 50680140759 is groen voor secret-scan en test. Taal, refresh-interval en prijsmetric zijn afzonderlijke vervolg-work orders. Geen API-keys, provider-wijzigingen of andere providers.

- [x] **WO-6.27 Update zonder upstream** — ✅ 2026-12-20: de Update-knop faalde met `git pull mislukt (exit 1)` omdat `main` geen upstream had geconfigureerd, terwijl HEAD en origin/main gelijk waren. `update_repo()` kiest nu expliciet `origin` (of de eerste remote) en de huidige branch in plaats van een kale `git pull --ff-only`. Een integratietest zonder upstream faalde vóór de fix en slaagt nu; hostile-output-redaction en detached-HEAD-foutafhandeling zijn ook getest. Volledige suite: 138 tests groen, secret-scan schoon.

- [x] **WO-6.26 Brainstormplannen lokaal** — ✅ 2026-12-20: nieuwe regel in AGENTS.md en NORMS.md (regel 10): brainstorm- en ontwerpnotities horen in `docs/sessions/plans/` en worden alleen na expliciete review en toestemming gepubliceerd. Beide bestaande plannen zijn verplaatst naar die gitignored map en publieke BACKLOG-links zijn vervangen door lokale, niet-klikbare verwijzingen. `git check-ignore` bevestigt beide bestanden; secret-scan schoon.

- [x] **WO-6.25 Tabelsortering herstellen** — ✅ 2026-12-20: de `SortListModel` gebruikte alleen de initiële columnsorter, terwijl headerklikken de samengestelde `ColumnViewSorter` veranderden. Nu delen model en view die samengestelde sorter en wordt de eerste kolom expliciet gezet. Datumkolommen sorteren via `parse_ts()` op het echte tijdstip; `Eerst op api/oidc` bewaart de volledige timestamp voor sortering en kapt alleen de weergave af. Regressietests dekken alle tien lifespan-kolommen in beide richtingen, gemengde UTC-offsets en de gewone modeltabel. 136 tests groen, secret-scan schoon.

- [x] **WO-6.24 GTK-tests isoleren** — ✅ 2026-12-20: `tests/conftest.py` start vóór GTK-import een tijdelijke Broadway-display op `127.0.0.1` en stopt die na de suite. Zonder werkende geïsoleerde display slaan GTK-tests over in plaats van op de gebruikersdesktop te openen. Geverifieerd: 133 tests groen op de automatische display, 126 passed + 1 skipped in de fallback, 7 GTK-tests groen met een bewust ongeldige start-backend, en geen achterblijvend Broadway-proces.

- [x] **WO-6.23 Review-follow-up en controlled GTK-tests** — ✅ 2026-12-20: echte applicatie-activatie, no-data/gezonde overgangen, Alle routes, lees-markering met nieuwe events tussen reload en markeren, update-races, echte dialoogknoppen en fallback, thema-kleuren en heractivering zijn geautomatiseerd. Prijs-eventdetails worden bij creatie gewhitelist en gevalideerd; collector-JSON bevat geen ruwe prijsdetails meer. Gedeelde numerieke validatie weert None, NaN, oneindig en zeer grote integers zonder exceptions. Markeren herlaadt uit actuele history/read-state zodat tellers synchroon blijven. Exacte eindtree: 133 tests groen, secret-scan schoon; onafhankelijke follow-up review na vier rondes: **AKKOORD**, geen resterende blocker/major in de beoordeelde gevallen.

- [x] **WO-6.22 Error- en detailredactie** — ✅ 2026-12-20: onverwachte exceptions worden type-only; collector-JSON toont geen ruwe route- of eventdetails meer. `fmt_event()` rendert alleen een vaste recovery-marker of gevalideerde prijsvelden (numeriek, USD/EUR) met een vaste fallback. Synthetische secret-tests dekken sources, collector-output en UI. Exacte staged tree: 129 tests groen en secret-scan schoon.

- [x] **WO-6.21 App-integratie** — ✅ 2026-12-20: samenvatting- en operatieband, echte Alle-routes-pagina als standaard en CLI `all`→`None`, actiehiërarchie met busy/disabled-states en Update-bevestiging, notify::dark op de gemeenschappelijke root, en events onder de stack zonder auto-open. Collectorfouten krijgen voorrang op generieke leegcopy; Inbox en Geschiedenis herladen synchroon na markeren. Exacte staged tree: 125 tests groen, secret-scan schoon en echte GTK-activatie- en heractivatie-smoke groen. De interactietests en detailredactie zijn afgesplitst naar WO-6.23 en WO-6.22.

- [x] **WO-6.20 GTK-componenten en thema’s** — ✅ 2026-12-20: SnapshotSummary, RouteStatusButton, OperationBanner en EmptyState plus zes expliciete licht/donker-tokens en controlled widget-tests. Deterministische popover-cleanup, store- én sort-model-lege-staten en popover-Surface/Ink zijn na een blokkerende review gerepareerd en opnieuw geverifieerd; onafhankelijke follow-up: AKKOORD. 121 tests groen, secret-scan schoon. De feitelijke `notify::dark`-koppeling en app-integratie zitten in WO-6.21.

- [x] **WO-6.19 Schema en statusformattering** — ✅ 2026-12-20: schema v3 met `SUPPORTED_SNAPSHOT_VERSIONS=(1,2,3)`, `routes_checked` en `routes_with_prior_data` geïmplementeerd. Legacy v1/v2 migreert naar `None`; de collector registreert attempted routes en alleen daadwerkelijk meegedragen prior data/status. Pure `build_snapshot_summary()`, route-statussen en collector-foutcopy onderscheidt volledige/gedeeltelijke/legacy runs en attempted/carried/onbekende statussen zonder ruwe dictionaries. Schema-builder: 44 gerichte tests; gecombineerde suite: 116 tests groen.

- [x] **WO-6.18 Documentatie en designreview** — ✅ 2026-12-20: BACKLOG, ROADMAP, INDEX en slotblok zijn actuele gemaakt met de door de gebruiker bevestigde CI en visuele check. Een gespecialiseerde design-agent leverde een read-only GTK-voorstel; na meerdere correctierondes op statuslogica, legacy-migratie, data-bestaan, dark mode en tokencontracten meldt de reviewer geen resterende correctness- of accessibility-blokkades. `docs/DESIGN_REVIEW.md` bevat het voorstel en de beslispunten; geen UI-code gewijzigd.

- [x] **WO-6.17 CI-installfix** — ✅ 2026-12-20: een falende GNOME `gio set` geeft nu een waarschuwing om de launcher handmatig te trusten in plaats van de installatie af te breken; gegenereerde bestanden blijven gevalideerd; fake-gio regressietest en 97 tests groen. Python 3.12 was lokaal niet beschikbaar; de CI-runner moet die exacte versie nog bevestigen.

- [x] **WO-6.16 Review-afsluiting** — ✅ 2026-12-20: 96 tests, secret-scan, bash-syntax, headless/GTK-smoke, native install-validatie en transient execution groen; laatste gerichte collector- en UI-reviews melden geen blokkades; slotblok en lokaal sessielog bijgewerkt.

- [x] **WO-6.15 Dubbele event-sort fix** — ✅ 2026-12-20: de UI gebruikt `filter_unread()` op de al door `event_slices()` gesorteerde lijst, waardoor mixed ISO/legacy events niet tweemaal worden omgedraaid; directe `inbox()`-aanroepers behouden chronologische sortering; exacte UI-pipeline-regressietest groen; 96 tests totaal.

- [x] **WO-6.14 Installatie-escaping na review** — ✅ 2026-12-20: desktop escapet literal dollar/backtick met twee backslashes; systemd laat dollar/backtick in het executable-pad raw omdat het eerste argument geen variabele mag zijn (`$$` en backslash-vormen faalden in een echte execution-test). Native desktop/systemd-validatie én een transient `systemd-run` met een onschuldige marker op een `${HOME}`/backtick-pad zijn groen; 95 tests totaal.

- [x] **WO-6.13 UI-herstart na review** — ✅ 2026-12-20: `start_monitored_collector()` meldt eerst de terminale status en start daarna de gevraagde nieuwe run, zodat Verversen/Update niet zonder collect eindigen; `StatusBoard.collector_result` behoudt de laatste terminale melding naast de running-status; app-level tests voor report-then-start en statuspersistentie groen; 94 tests totaal.

- [x] **WO-6.12 Collector- en eventrobustheid** — ✅ 2026-12-20: `validate_history_for_append()` draait vóór elke snapshot-write, zodat corrupte history niet eerst latest bijwerkt en een retry het event opnieuw kan loggen; misvormde API/catalogus-payloads geven een route-error terwijl echte `data: []`/`models: []` autoritatief blijven; bij één onparseerbare timestamp gebruikt event-sorting omgekeerde bestandsvolgorde voor inbox én geschiedenis; 92 tests groen.

- [x] **WO-6.11 Installatie-hardening** — ✅ 2026-12-20: repo-pad wordt gecanonicaliseerd; Python-template-rendering vervangt sed en gaat veilig om met `&`/`|`; desktop/systemd executable-paden zijn gequote en ge-escaped; tests dekken absolute, relatieve en space/metateken-paden met `shlex`; 88 tests plus native `desktop-file-validate` en alle drie `systemd-analyze verify`-checks groen.

- [x] **WO-6.10 UI- en securityfollow-up** — ✅ 2026-12-20: `CollectorMonitor` meldt terminale status vóór een nieuwe start; `StatusBoard` behoudt snapshot/collector/update-meldingen over reloads; git-output wordt niet meer rauw getoond; quoted JSON/YAML-keys worden gescand; route-errors zijn defensief; README-timercommando gededupliceerd; 87 tests groen.

- [x] **WO-6.9 Parser- en eventcorrectheid** — ✅ 2026-12-20: currency-gaps kunnen geen prijzen uit buurrijen lenen; missing currency normaliseert naar USD en None→waarde geeft geen event; misvormde price-details/catalogus/prijzen zijn veilig; volledige history wordt chronologisch gesorteerd vóór de 50-event inbox-slice; 83 tests groen.

- [x] **WO-6.8 State-integriteit na review** — ✅ 2026-12-20: geldige history/model-entries blijven behouden bij slechte buur-entries; volledig corrupte history/latest wordt niet overschreven en collect stopt met een error; `routes_ok`/`routes_error` en `route_first_seen` krijgen typevalidatie; overbodige merge-toewijzing verwijderd; 76 tests groen.

- [x] **WO-6.7 Installatie en cleanup (review 13, 17, 18)** — ✅ 2026-12-20: `install.sh` genereert desktop én systemd user units met het werkelijke repo-pad; README volgt die flow; updater-tests vergelijken exacte HEADs voor fast-forward en divergentie; ongebruikte watch-state/flapping-code verwijderd; 73 tests + install-smoke groen.

- [x] **WO-6.6 UI en processen (review 6-app, 11, 12, 16-log)** — ✅ 2026-12-20: geschiedenis tab krijgt volledige history; `CollectorMonitor` reloadt op process-exit en toont fouten; `--refresh` wacht en propageert exitcodes; git pull draait buiten de GTK-thread; collector.log wordt per run afgekapt op 0600 in een 0700-dir; 71 tests + GTK history-smoke groen.

- [x] **WO-6.5 Prijzen en events (review 7, 14, 15)** — ✅ 2026-12-20: prijsdiff negeert `updated`/`source`; parser en UI behouden EUR (en weigeren gemengde valuta in één rij); inbox sorteert op geparste tijd newest-first met strikte tests; 65 tests groen.

- [x] **WO-6.4 Collector-locking (review 4)** — ✅ 2026-12-20: volledige collect geserialiseerd met `flock` op `.collect.lock` (0600), inclusief timestamp/fetch/diff/writes; deterministische lock-test en echte twee-route concurrency-test groen; 61 tests totaal.

- [x] **WO-6.3 State-robustheid (review 6, 8, 9, 16-snapshots)** — ✅ 2026-12-20: JSON-vormen gevalideerd voor snapshots/history/read-state/catalogus; `load_previous()` vergelijkt geparste timestamps en werkt met change-only latest; state 0700/0600 geforceerd; snapshots geroteerd op 500; 59 tests groen.

- [x] **WO-6.2 Collector-correctheid (review 3, 5, 10)** — ✅ 2026-12-20: succesvolle routes zijn autoritatief per route; mislukte/niet-gevraagde routes en catalogusmetadata blijven behouden bij outage; totale route-failure geeft exit 1, partielle failure exit 0; 54 tests groen.

- [x] **WO-6.1 Secret-scan hardening (review 1–2)** — ✅ 2026-12-20: getrackte `.env`-bestanden worden gescand; gewone Mistral-keyvariabelen en het volledige private 10/8-blok gedetecteerd; gematchte regels worden niet meer geprint; 50 tests groen.

- [x] **WO-5.1 Publiceer-voorbereiding (GitHub)** — ✅ 2026-12-20: API-route standalone (stdlib, zonder Vibe), OIDC optioneel/graceful; `.desktop.in` template + install.sh genereert met $HOME; LICENSE (MIT), SECURITY.md, CONTRIBUTING.md, issue template, CI (pytest + scripts/check_secrets.py); README EN quickstart + privacy; 42 tests groen; secret-scan schoon; publish-branch met schone history. Repo aanmaken/pushen: zie PUBLIC_REPO.md.

- [x] **WO-1.1–1.4 Collector** — ✅ 2026-12-20: draait exit 0, 68 modellen (catalog/api/oidc), schrijft `latest.json` + `history.json`; 17 tests groen; geen secrets in output.
- [x] **WO-2.1–2.4 UI (slice)** — ✅ code + `--dump` geverifieerd headless; ⚠️ visuele GTK-test nog op desktop doen.
  - DoD: `bin/modellen-dashboard --dump` print tabel vanuit latest.json ✅; pytest groen ✅; import zonder display ✅.
- [x] **WO-2.5 Meerdere frames + filter/sort** — ✅ 2026-12-20: Adw.ViewStack met tabs Catalogus/API/OIDC (`gtk_view.ModelTable`); zoekveld + capability-dropdown via FilterListModel/CustomFilter; sorteerbare kolommen via SortListModel + per-kolom CustomSorter (prijs/context/caps/naam).
  - DoD: `build_rows(..., route=...)` tests groen ✅; `--dump --route api` werkt ✅; GUI visueel ⬜ op desktop.
- [x] **WO-2.6 Events als uitklapbaar venster + kleuren** — ✅ 2026-12-20: Adw.ExpanderRow met eventlijst; nieuw=groen (`success`), verdwenen=rood (`error`), route_down/price_changed=`warning`; removed-rijen uit vorige snapshot in tabellen.
  - DoD: `load_previous()` + removed-rows tests groen ✅; 20 tests totaal groen ✅.
- [x] **WO-2.7 Desktop-launcher fix + Update-knop** — ✅ 2026-12-20: `install.sh` (cp + gio trust + update-desktop-database); Update-knop in header (`updater.update_repo` = git pull --ff-only als remote, anders melding) + collector + reload. PyGObject-bugs fixed (Box-subclass via constructor, Gio.ListStore ipv Gtk.ListStore, FilterChange.DIFFERENT, Adw.ViewSwitcher). 23 tests groen; `gio launch` opent de app.
- [x] **WO-2.8 Multi-select capability-filter** — ✅ 2026-12-20: checkboxes (vision/tools/reasoning/zonder catalogus) ipv dropdown, AND-semantiek via `view.row_matches`; headless geverifieerd (all3→1, vision→2, zonder-catalogus→1 van 3).
- [x] **WO-4.1 Event-semantiek + robuustheid** (goedgekeurd 2026-12-20 na nano-review): event-ID (hash), ts met microseconden, dedup in append_events, geroteerde events archiveren naar `history-archive.jsonl`, route-storm fix (geen model-events voor routes met routes_ok=false; route-herstel = route_up + detail=route_recovery), catalog-route error propageren.
- [x] **WO-4.2 Snapshot v2 + change-only + quick poll**: schema v2 met per-route `route_first_seen` + detectie-venster (`prev_ts` op snapshot, `window` op event), v1 migreert gracieus; snapshot alleen bij change + heartbeat/dag; `--quick` mode (alleen api+oidc /v1/models) + systemd timer elke 30 s.
- [x] **WO-4.3 Gelezen/ongelezen UI** — ✅ 2026-12-20: `readstate.py` (read.json, prune bij load), expander met per-event checkbox + select-all + 'Als gelezen markeren', titel toont 'M ongelezen', auto-open bij ongelezen, gelezen=dim.
- [x] **WO-3.1–3.3 Periodiek** — ✅ 2026-12-20: units gekopieerd naar ~/.config/systemd/user en timers draaien (quick 30 s, collect 5 min, prices dagelijks — geverifieerd via systemctl --user list-timers).
- [x] **WO-4.4 Levensduur/flapping per alias** — ✅ 2026-12-20: `lifespan.py` (compute_lifespans: appearances/removals/flapping=weg+opnieuw, duur, per-route first_seen) + 4e tab 'Levensduur' in de ViewStack. Precies voor kortlevende test-aliases.

## Slotblok (WO-6.31 design)

- Datum: 2026-12-20
- Waar gebleven: WO-6.30 en zijn close-out zijn gepusht met groene CI. Het WO-6.31-design is geaccepteerd; de docs zijn nog niet gecommit.
- Ontwerp: MD-001 is een generiek budgetoverzicht zonder scriptkoppeling. Voorkeur is een GET-only collector in het bestaande vibe-python/credentialpad met uitsluitend de budgetcredential of OIDC, die velden whitelist en valideert en gesanitiseerde `budget.json` (0600) buiten de repo schrijft. De UI leest alleen dat bestand. Als die route niet schoon hergebruikt kan worden, schrijft een private producer hetzelfde bestand.
- Privacy: alleen het script zelf is na expliciete toestemming gelezen; geen env-bestanden, credentials of live output. Er is geen implementatiecode geschreven. Echte bedragen en accountdata blijven buiten git, CI, fixtures, logs en screenshots.
- Verificatie: de publieke backlog behoudt 22 rijen met vier kolommen; secret-scan en diff-check zijn schoon. De exacte staged-tree-run volgt vóór een eventuele docscommit.
- Open: de goedgekeurde push en automatische CI-close-out. Daarna zijn afzonderlijke goedkeuringen nodig voor een credential-route-spike en implementatie.
- Volgende na design: synthetische parsers/tests voor de collector en pas daarna een afzonderlijke UI-work order. Taal, refresh-interval en prijsmetric blijven afzonderlijke vervolgscope.
- Blokkades: geen code-blokkades; push en CI zijn nog open.
