# CODE_STANDARDS — modellen-dashboard

Last updated: 2026-12-20

## C1 — Leeslijst bij start
Elke code-sessie begint met: AGENTS.md → docs/NORMS.md → docs/CODE_STANDARDS.md → docs/ARCHITECTURE.md → actuele work order (of sessie-slotblok als er geen actieve WO is) → tests/. Noem in je eerste bericht wat je las.

## C2 — Kleinste change die de work order haalt
Geen refactors "voor de zekerheid", geen extra features. YAGNI.

## C3 — Eén variabele per iteratie
Iteratief: kleine edit → test → commit. Bij >500 lines diff: split de work order.

## C4 — Tests zijn de spec
Test eerst (of tegelijk). Tests mogen geen netwerk raken (fixtures/mocks); de collector test gebruikt een fake fetcher.

## C5 — Contracten in docs/ARCHITECTURE.md leidend
Wijzig je een interface? Update ARCHITECTURE.md in dezelfde commit.

## C6 — Fouten: expliciet en veilig
- Collector: route faalt → `routes_ok[route]=false` + history-event, géén crash; exit 1 alleen bij totale failure.
- UI: missende/corrupte snapshot → toon lege state met melding, geen traceback naar het scherm.
- Geen secrets in foutmeldingen/logs.

## C7 — Style
Python 3.14 lokaal en Python 3.12 in CI; schrijf compatible code voor beide totdat de mens een andere standaard kiest. Verder stdlib + GTK4/Adw (UI) + vibe-package (alleen collector). Type hints, `from __future__ import annotations`. Geen onnodige dependencies; als je iets nieuws nodig hebt: overleg eerst (NORMS: mens beslist scope).

## C8 — Stop-condition
Bij scope-twijfel of 3× dezelfde fout: stop, rapporteer wat je hebt.
