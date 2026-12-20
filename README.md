# modellen-dashboard

Native Linux desktop app (GTK4/libadwaita, Python) that shows in one clear screen which models Mistral offers — not just the official curated catalog, but everything actually served via `/v1/models` per credential route (**API key** and, if you use Vibe, **OIDC**) — with prices, capabilities, and a history of new/disappeared aliases (including short-lived test aliases).

De documentatie in `docs/` is in het Nederlands.

## Quickstart

```bash
# requirements: Linux desktop, python3 with PyGObject (GTK4 + libadwaita), pytest for tests
export MISTRAL_API_KEY=...        # API route; the OIDC route additionally needs Vibe installed
python3 -m pytest -q              # tests
bin/modellen-dashboard-collect    # collect first snapshot
bin/modellen-dashboard --dump     # headless table
bin/modellen-dashboard            # GTK4 UI
```

- State (snapshots, history, read-state) lives in `~/.local/state/modellen-dashboard/` — outside the repo.
- Periodic updates via systemd user timers (below); a 30 s quick poll catches short-lived aliases.
- **Privacy**: the app is read-only towards Mistral (GET only), never logs or prints keys/tokens, and sends nothing anywhere. All data stays local. See `SECURITY.md`.
- The OIDC route is optional: it uses Vibe's credential provider (`~/.local/lib/mistral_route.py`); without Vibe it is disabled with a clear message and the API-key route works standalone.
- Price refresh scrapes `docs.mistral.ai/pricing` and is **opt-in** (`--refresh-prices`) — check Mistral's ToS before scheduling it.

## Desktop launcher (once, the right way)

```bash
./install.sh
```

Generates the `.desktop` from `modellen-dashboard.desktop.in` (with your `$HOME`), sets the GNOME trust flag and runs `update-desktop-database`. Then pin the app once in your dock.

## Periodic updates (systemd user timers)

```bash
cp systemd/modellen-dashboard-*.service systemd/modellen-dashboard-*.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now modellen-dashboard-collect.timer   # every 5 min: full collect
systemctl --user enable --now modellen-dashboard-quick.timer      # every 30 s: quick poll
systemctl --user enable --now modellen-dashboard-prices.timer 2>/dev/null || systemctl --user enable --now modellen-dashboard-prices.timer
```

## Updates

The app runs live from the repo: code changes apply after a restart. The **Update** button in the app does `git pull --ff-only` (if a remote exists) + data refresh + reload. **Verversen** = data refresh only.

## Tests & CI

```bash
python3 -m pytest -q
python3 scripts/check_secrets.py .   # secret scan (also runs in CI)
```

## Layout

See `docs/ARCHITECTURE.md` (components, the two interpreters, contracts), `docs/INDEX.md`, `SECURITY.md`, `CONTRIBUTING.md`.
