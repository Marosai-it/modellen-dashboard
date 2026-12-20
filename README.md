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
systemctl --user enable --now modellen-dashboard-collect.timer   # elke 5 min: snapshot + nieuwe aliases
systemctl --user enable --now modellen-dashboard-prices.timer      # dagelijks: prijzen verversen
```

Pas `%h/projects/modellen-dashboard` in de units aan als je de repo verplaatst.

## Desktop-launcher

```bash
cp modellen-dashboard.desktop ~/.local/share/applications/
```

## Tests

```bash
python3 -m pytest -q
```

## Structuur

Zie `docs/ARCHITECTURE.md` (componenten, twee interpreters, contracten) en `docs/INDEX.md`.
Werkafspraken: `docs/NORMS.md` (o.a. **nooit secrets uit .env lezen**, read-only naar Mistral).
