# DESIGN_REVIEW — header en visuele hiërarchie

Laatste update: 2026-12-20

**Status: eerste increment geïmplementeerd (WO-6.19 t/m WO-6.23) en onafhankelijk reviewed. Visuele acceptatie is afzonderlijk geregistreerd voor model-details (WO-6.28) en het instellingenmenu (WO-6.29); die latere UI is afgerond en gepusht.**

## Uitgangspunt

De gebruiker heeft de huidige UI visueel beoordeeld en vindt de presentatie te technisch. Met name de header toont een ruwe regel zoals `snapshot <ts> — N modellen — routes: {'api': True, ...}`. Dat is een logregel, geen begrijpelijk statusoverzicht. Snapshot-, collector- en updatemeldingen concurreren bovendien in één label.

Het doel is een rustiger scherm waarin een gebruiker binnen vijf seconden ziet:

1. Hoe actueel zijn de gegevens?
2. Welke routes zijn beschikbaar of hebben een probleem?
3. Wat is de belangrijkste actie?
4. Waar staan de modellen?

## 1. Aanbevolen eerste increment

### Header en acties

- Behoud in `Adw.HeaderBar` alleen de titel en acties.
- Maak **Verversen** de primaire actie rechts: verversingsicoon plus tekst, `suggested-action`, met spinner en disabled-state tijdens het ophalen.
- Houd **Update** eerst zichtbaar maar visueel secundair, zodat de functie vindbaar blijft. Geef vanwege de codewijziging een korte bevestiging. Een overflowmenu is een latere optie.

### Samenvattingsband

Plaats direct onder de header een platte samenvattingsband, zonder geneste cards:

- Actualiteit en aantal unieke model-ID’s over alle routes samen, niet de som van de routes.
- Drie compacte, toetsenbord bereikbare routestatussen voor **Catalogus**, **API** en **OIDC**, elk met icoon plus tekst en een tooltip of popover.
- Collector- en updatemeldingen in een afzonderlijke meldingsbalk, niet in de snapshotregel.

De exacte actualiteitscopy volgt de regels in sectie 2; ‘Bijgewerkt’ wordt niet gebruikt bij een gedeeltelijke run of legacy-data.

### Navigatie en hoofdinhoud

- Zet de viewswitcher in een eigen navigatierij.
- Voeg een echte stackpagina **Alle routes** toe en vul die in `reload()`. `build_rows(..., route=None)` dekt alleen de data laag en is niet genoeg.
- Maak **Alle routes** de standaardweergave.
- Klap ongelezen events niet meer automatisch open boven het modellenoverzicht.
- Bereken het ongelezen aantal voor de Geschiedenis-tab uit `all_events`, niet uit de begrensde 50-event inbox.

## 2. Statuslogica en copy

### Globale actualiteit

| Situatie | Copy |
|---|---|
| Alle routes zijn in de nieuwste run geprobeerd en geen route is mislukt | **Bijgewerkt:** `<datum/tijd>` · `<N>` modellen |
| Gedeeltelijke run of routefout, met meegedragen routegegevens in `routes_with_prior_data` | **Laatste controle:** `<datum/tijd>` · `<N>` modellen. **Sommige gegevens kunnen ouder zijn.** |
| Gedeeltelijke run of routefout, zonder meegedragen routegegevens (`routes_with_prior_data=[]`) | **Laatste controle:** `<datum/tijd>` · `<N>` modellen. **Er zijn geen eerdere routegegevens meegedragen in deze momentopname.** |
| Legacy met `routes_with_prior_data=None` | **Laatste controle:** `<datum/tijd>` · `<N>` modellen. **Gegevens kunnen ontbreken of ouder zijn.** |
| Geen snapshot | **Geen actuele gegevens beschikbaar.** Kies ‘Verversen’ om een nieuwe momentopname op te halen. |

Gebruik bij overgenomen routestatussen geen per-route timestamp: die is niet afzonderlijk geregistreerd. De snapshot-timestamp mag alleen voor de daadwerkelijk geprobeerd routes als controletijd worden gebruikt.

### Per route

| Situatie | Zichtbare tekst | Tooltip of detail |
|---|---|---|
| Route geprobeerd en geslaagd | `API: beschikbaar` | De nieuwste poging is geslaagd op `<snapshot-tijd>`. |
| Route geprobeerd en mislukt, met meegedragen gegevens voor deze route | `API: controle mislukt` | Bestaande gegevens blijven zichtbaar en kunnen ouder zijn. Kies ‘Verversen’ om opnieuw te proberen. |
| Route geprobeerd en mislukt, zonder meegedragen gegevens voor deze route | `API: controle mislukt` | **Er zijn geen gegevens voor deze route in deze momentopname.** Kies ‘Verversen’ om opnieuw te proberen. |
| Route geprobeerd en mislukt, eerdere gegevens onbekend (`None`) | `API: controle mislukt` | Gegevens voor deze route kunnen ontbreken of ouder zijn. Kies ‘Verversen’ om opnieuw te proberen. |
| Route niet geprobeerd, eerdere status succesvol | `API: laatst bekend beschikbaar` | Het tijdstip van deze routecontrole is niet afzonderlijk geregistreerd. |
| Route niet geprobeerd, eerdere status mislukt | `API: eerder mislukt` | De eerdere fout blijft zichtbaar; gegevens kunnen ouder zijn. |
| Route niet geprobeerd en geen status bekend | `OIDC: niet gecontroleerd` | Deze route deed niet mee aan de laatste controle en heeft geen eerdere status. |
| Oudere snapshot met `routes_checked=None` en een bekende status | Gebruik de vorm ‘laatst bekend …’ | Doe geen uitspraak over een nieuwe poging. |
| Operatie bezig | `API: controleren…` | Nieuwe gegevens worden opgehaald. Bestaande gegevens blijven zichtbaar, als die er zijn. |

Een niet-lege `routes_error` heeft voorrang op `routes_ok` voor de betreffende route. Een ontbrekende routesleutel betekent niet automatisch ‘stuk’.

### Overige statussen

| Situatie | Copy |
|---|---|
| Gegevens laden | **Gegevens worden geladen.** Dit kan even duren. |
| Snapshot zonder modellen | **Geen modellen gevonden in de laatste momentopname.** Kies ‘Verversen’ om opnieuw te controleren. |
| Leeg filterresultaat | **Geen modellen passen bij deze filters.** Kies ‘Filters wissen’ om weer alle modellen te tonen. |
| Collector mislukt, met weergavegegevens (`has_displayable_data=True`) | **Verversen mislukt (foutcode `<N>`).** De beschikbare gegevens blijven zichtbaar; sommige kunnen ouder zijn. Kies ‘Verversen’ om opnieuw te proberen. |
| Collector mislukt, zonder weergavegegevens (`has_displayable_data=False`) | **Verversen mislukt (foutcode `<N>`).** Er zijn geen weergavegegevens in deze momentopname. Controleer de installatie en probeer het opnieuw. |
| Collector mislukt, weergavegegevens onbekend (`None`) | **Verversen mislukt (foutcode `<N>`).** Gegevens kunnen ontbreken of ouder zijn. Controleer de installatie en het log van de betreffende run. |
| Collector ontbreekt | **Verversen is niet beschikbaar: de collector ontbreekt.** Beschikbare gegevens blijven zichtbaar, als die er zijn. Controleer de installatie. |

Bij een collector-fout heeft de foutbanner voorrang op de copy voor een snapshot zonder modellen of een leeg filterresultaat.

Voor routefouten wordt geen logbestand beloofd: foutdetails staan in de momentopname en worden alleen in een expliciete, op credentials gescreende detailweergave getoond. Bij een collector-fout komt de code uit `Popen`. Technische details staan in het log van de betreffende run, voor zover bewaard: `collector.log` bij een app-start of de user-journal bij een systemd-timer. De app kapt `collector.log` bij elke eigen start af en systemd-services schrijven niet standaard naar dat bestand.

## 3. Data nodig voor eerlijke statussen

`routes_ok` en `routes_error` worden bij quick polls en overgeslagen routes uit de vorige snapshot overgenomen. De huidige code kan daarom niet onderscheiden tussen een nieuwe poging, een overgenomen oude status en een volledig onbekende route.

**Aanbevolen datamodel: schema v3 met twee optionele lijsten.**

- `routes_checked: list[str] | None`: routes die in de nieuwste collect daadwerkelijk zijn geprobeerd, inclusief mislukte pogingen. Bij `--quick` is dat bijvoorbeeld `['api', 'oidc']`.
- `routes_with_prior_data: list[str] | None`: routes waarvan eerdere modelgegevens of een routestatus **daadwerkelijk wordt meegedragen en zichtbaar blijft in de nieuwe snapshot**. Dit is dus niet simpelweg elke route uit de vorige snapshot:
  - Bij een niet-geprobeerde route worden eerdere modelgegevens en de routestatus overgenomen; neem die route op als die data of status bestaat.
  - Bij een mislukte poging worden eerdere modelgegevens behouden, maar de oude routestatus wordt door de nieuwe fout overschreven. Neem de route alleen op als eerdere modelgegevens voor die route behouden blijven; een oude status alleen telt niet.
  - Bij een geslaagde poging vervangt de nieuwe routestatus de oude en wordt de routelijst autoritatief vernieuwd. Een oude status alleen telt niet als meegedragen data.
  - Leid de lijst tijdens of na het mergen af uit de werkelijk behouden model-routecombinaties en overgenomen statuskeys, niet alleen uit `previous.routes_ok` en `previous.routes_error`.
- `None` bij een van beide velden bij gemigreerde v1/v2-snapshots betekent: niet geregistreerd. Gebruik dan uitsluitend voorzichtige copy zoals ‘gegevens kunnen ontbreken of ouder zijn’ en vermijd de globale claim ‘Bijgewerkt’.
- Route in `routes_checked`: toon de status van de nieuwste poging.
- Route niet in `routes_checked` maar wél in `routes_ok`/`routes_error`: toon ‘laatst bekende’ met de eerdere status, niet ‘niet gecontroleerd’.
- Geen status bekend: toon ‘niet gecontroleerd’.
- Alleen als de betreffende route in `routes_with_prior_data` staat, mag de UI claimen dat bestaande of mogelijk oudere gegevens zichtbaar zijn. Bij een lege lijst gebruikt de UI ‘Er zijn geen gegevens voor deze route in deze momentopname’ en laat de globale verouderingszin weg. Bij `None` blijft de copy voorzichtig zonder bestaan te claimen.
- Leid `has_displayable_data` af als `None if routes_with_prior_data is None and not snapshot.models else bool(snapshot.models) or bool(routes_with_prior_data)`. Zo blijft `None` onbekende legacy-data, wordt een lege lijst mét huidige modellen `True`, en wordt een lege lijst zonder modellen `False`. **Alleen de aanwezigheid van een snapshot is niet voldoende:** een mislukte eerste collect schrijft ook een lege snapshot. Bij `has_displayable_data=False` gebruikt elke meldingsbalk de no-data copy; bij `None` blijft de copy voorzichtig.

**Voorbeeld van het onderscheid:** bij `t1` slaagt API met nul modellen en alleen `routes_ok={'api': True}`. Als API bij `t2` vervolgens mislukt, wordt die oude status overschreven en is er geen modelgegevens om mee te dragen. Dan is `routes_with_prior_data=[]` en volgt de no-data copy. Als `t1` wél modellen bevatte en die bij de mislukte `t2`-poging behouden blijven, staat `api` wél in de lijst en is de verouderingscopy gerechtvaardigd.

**Migratie is expliciet:** zet `SNAPSHOT_VERSION` op 3 en accepteer versies **1, 2 én 3** in `Snapshot.from_dict()`. Migreer ontbrekende `routes_checked` en `routes_with_prior_data` bij v1/v2 naar `None` en valideer beide velden als `None` of een lijst van strings. Behoud bestaande v1/v2-fixtures en voeg v3-fixtures toe; verander niet alle legacy-fixtures in v3.

**Alternatief zonder schema-wijziging:** noem elke routestatus ‘laatst bekende’, gebruik globaal alleen ‘Laatste controle’, nooit ‘Bijgewerkt’, en claim bij routefouten nooit dat bestaande gegevens zichtbaar zijn. Dat is eerlijk maar minder informatief.

## 4. Ontwerptokens en thema’s

Gebruik zes eigen semantische tokens, inclusief een expliciete Surface. Wissel al deze hextokens via `notify::dark` of een root-class; `Adw.StyleManager` wisselt eigen CSS-hextokens niet automatisch. Laat `color-scheme` op de systeemstand staan. **On primary is een semantische alias van Canvas**, geen zevende hextoken.

| Token | Licht | Donker | Gebruik |
|---|---|---|---|
| Canvas | `#F7F5F2` | `#1C1A19` | Applicatieachtergrond |
| Surface | `#FFFFFF` | `#282523` | Samenvattingsband en tabellen |
| Ink | `#24211F` | `#F5F2EF` | Primaire tekst en iconen |
| Primary | `#9C3D12` | `#F2A65A` | Primaire actie, focus en links |
| Success tint | `#E7F3EB` | `#23402E` | Geslaagde status |
| Attention tint | `#FBEAE7` | `#4A2D28` | Waarschuwingen en fouten |

**On primary is een semantische alias van Canvas, geen extra hextoken.** Gebruik Canvas voor tekst en iconen op Primary in beide thema’s: licht `#F7F5F2` op `#9C3D12` haalt **6,25:1**, donker `#1C1A19` op `#F2A65A` haalt **8,57:1**. Wit op de donkere Primary heeft slechts **2,02:1** en is onbruikbaar. De standaardvoorgrond van `suggested-action` mag deze keuze niet overschrijven; koppel die expliciet aan de Canvas-alias.

| Contrastcombinatie | Licht | Donker |
|---|---:|---:|
| Ink op Surface | 16,00:1 | 13,65:1 |
| Ink op Canvas | 14,70:1 | 15,55:1 |
| Canvas als On primary op Primary | 6,25:1 | 8,57:1 |
| Primary op Surface | 6,80:1 | 7,52:1 |
| Primary op Canvas | 6,25:1 | 8,57:1 |
| Ink op Success tint | 14,03:1 | 10,21:1 |
| Ink op Attention tint | 13,73:1 | 11,09:1 |

Alle combinaties voldoen aan WCAG AA voor normale tekst (minimaal 4,5:1) en bedieningselementen (minimaal 3:1).

### Typografie en ruimte

- **Inter** voor UI en cijfers, met systeemfallback; **JetBrains Mono** alleen voor model-ID’s en technische details, eveneens met systeemfallback. Geen webfonts downloaden.
- Broodtekst 16 px, secundaire tekst 15 px, regelhoogte circa 1,55 en tabulaire cijfers voor datums en numerieke kolommen.
- Buitenpadding 32 px, sectieafstand 32 px, padding van samenvattingsband en tabellen 24 px, raster- en filterafstanden 16–20 px.
- Rijen minimaal 48 px waar praktisch; bedieningselementen minimaal 40 px en de primaire knop bij voorkeur 44 px.
- Maximaal drie routestatussen naast elkaar en één inhoudskolom. Geen gradiënten, stapeling van cards of decoratieve animaties. Volg `gtk-enable-animations`.

## 5. Implementatieplan na akkoord

1. **`model.py` en `collector.py`**: implementeer schema v3 met `routes_checked` én `routes_with_prior_data` volgens sectie 3, met tests voor quick, full, mislukte routes, een eerste collect zonder eerdere data en een eerdere status zonder modellen die door een nieuwe uitslag wordt overschreven.
2. **`view.py`**: voeg pure `build_snapshot_summary()` en routestatusformattering toe; laat `dump_text()` dezelfde gewone taal gebruiken in plaats van `routes_ok=...`.
3. **`gtk_view.py`**: bouw `SnapshotSummary`, `RouteStatusButton`, `OperationBanner` en `EmptyState` met bestaande GTK/libadwaita-componenten en volledige tooltips voor afgekapte tekst.
4. **`app.py`**: plaats samenvattingsband en meldingsbalk buiten de header, gebruik gestructureerde statussen, koppel busy/disabled-states, voeg de echte Alle-routes-pagina toe, gebruik `all_events` voor de ongelezen-teller en kies bestaan- en verouderingscopy op basis van `has_displayable_data`, niet op snapshot-aanwezigheid.
5. **`style.css`**: leg de zes tokens inclusief expliciete Surface en de Canvas-alias voor On primary, afstanden, focus-toestanden en minimale afmetingen van bedieningselementen vast via `Gtk.CssProvider`, met expliciete wisseling bij `notify::dark`.
6. **Tests**:
   - Werk bestaande tests die schema v2, ruwe `Snapshot`-uitvoer of de samengevoegde `StatusBoard.text()` verwachten in dezelfde work order expliciet bij naar de nieuwe contracten. Behoud v1/v2-fixtures voor migratietests.
   - Houd pure logica- en formatteringstests in de huidige CI. CI installeert alleen `pytest`, zonder PyGObject, GTK/libadwaita of display.
   - Plaats widget-rooktests in een expliciet ingerichte GTK/Xvfb-omgeving of laat ze gecontroleerd worden overgeslagen; voeg ze niet onvoorwaardelijk toe aan `python3 -m pytest -q`.
   - Controleer licht én donker thema, focusvolgorde, tooltips, afkapping en minimale afmetingen, inclusief een applicatiestart waarop systemd al eerdere snapshots heeft geschreven.

## 6. Latere verfijning, niet in het eerste increment

- Context met duizenden scheidingstekens en uitleg over tokens.
- Prijs- en capability-weergave met betere uitlijning en tabulaire cijfers.
- Eventnamen vertalen naar zinnen zoals ‘Nieuw model: `<model>`’ en ‘Prijs gewijzigd: `<model>`’.
- Gelezen/ongelezen ook met icoon en tekst onderscheiden, niet alleen met kleur.
- ‘Selectie als gelezen markeren’ disabled zonder selectie en ‘Alles als gelezen markeren’ als afzonderlijke expliciete actie.
- Detailrijen of popovers voor lange waarden in plaats van afkappen zonder alternatief.

## 7. Vijf-seconden-controle en beslispunten

Toon een gezonde, een deels mislukte en een collector-fout fixture telkens vijf seconden. Een niet-technische gebruiker moet zonder hover kunnen beantwoorden:

1. Hoe actueel zijn deze gegevens?
2. Is elke route in orde?
3. Wat is de belangrijkste actie?
4. Waar vind ik de modellen?

Slaagcriterium: de modellen zijn direct zichtbaar, de primaire actie is duidelijk, en nergens verschijnen `snapshot`, `routes_ok`, dictionaries of Python-achtige waarden. Alle statussen en details zijn ook met het toetsenbord bereikbaar.

**Beslispunten vóór implementatie:**

1. **Schema v3 met `routes_checked` en `routes_with_prior_data`** (aanbevolen) of zonder schema-wijziging uitsluitend ‘laatst bekende’, nooit ‘Bijgewerkt’ en geen bestaansclaim bij routefouten?
2. **Alle routes als echte standaardpagina** (aanbevolen) of de bestaande Catalogus-start behouden?
3. **Update zichtbaar maar secundair** (aanbevolen voor vindbaarheid) of direct naar een overflowmenu?
