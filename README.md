# modellen-dashboard

Native Linux-desktopapp (GTK4/libadwaita) met één overzicht van alle Mistral-modellen:
officiële catalogus + alles wat écht via `/v1/models` bereikbaar is per route
(**API-key** en **Vibe OIDC**), met prijzen, capabilities en een geschiedenis van
nieuwe/verdwenen aliases (handig voor kort bereikbare aliases).

## Snel starten

```bash
# 1. eerste data ophalen (vibe-python; OIDC-route gebruikt Vibe-login)
bin/modellen-dashboard-collect

# 2. UI starten (system python3, GTK4)
bin/modellen-dashboard

# headless/CI: platte tabel
bin/modellen-dashboard --dump
```

State (snapshots + history) staat in `~/.local/state/modellen-dashboard/`.

## Periodieke updates (systemd user timers)

```bash
cp systemd/modellen-dashboard-*.service systemd/modellen-dashboard-*.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now modellen-dashboard-collect.timer   # elke 5 min: volledige collect
systemctl --user enable --now modellen-dashboard-quick.timer      # elke 30 s: quick poll (vangt kortlevende aliases)
systemctl --user enable --now modellen-dashboard-prices.timer      # dagelijks: prijzen verversen
```

Pas `%h/projects/modellen-dashboard` in de units aan als je de repo verplaatst.

## Desktop-launcher (eenmalig, de goede manier)

```bash
./install.sh
```

`install.sh` kopieert de `.desktop` naar `~/.local/share/applications/`, zet de
**trust-flag** (`gio set … metadata::trusted true` — zonder die flag blokkeert GNOME
de klik en lijkt het alsof de app "niet meer opent") en draait `update-desktop-database`.

Daarna **nooit meer handmatig kopiëren**: de `Exec=` in de .desktop wijst naar het
stabiele launcher-pad in de repo, dus code-wijzigingen werken vanzelf.

- Pin de app **één keer** in je dock (app-menu → rechtermuisknop → Pin/Vastzetten).
- Wil je toch de .desktop verversen? Dan `./install.sh` opnieuw — en daarna de pin
  heel even los- en weer vastzetten als het dock-icon "plakt".

## Updates

De app draait live vanuit de repo: **code-wijzigingen hoef je niet te installeren**,
alleen de app herstarten. In de app zit daarom een **Update**-knop: die doet
`git pull --ff-only` (als er een remote is), draait de collector opnieuw en herlaadt
het scherm. Data verversen zonder update: **Verversen**-knop (of auto elke 5 min).

## Tests

```bash
python3 -m pytest -q
```

## Structuur

Zie `docs/ARCHITECTURE.md` (componenten, twee interpreters, contracten) en `docs/INDEX.md`.
Werkafspraken: `docs/NORMS.md` (o.a. **nooit secrets uit .env lezen**, read-only naar Mistral).
