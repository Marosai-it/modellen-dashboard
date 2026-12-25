# modellen-dashboard

Native Linux desktop app (GTK4/libadwaita, Python) that shows in one clear screen which models Mistral offers — not just the official curated catalog, but everything actually served via `/v1/models` per credential route (**API key** and, if you use Vibe, **OIDC**) — with prices, capabilities, optional manually imported latency measurements, and a history of new/disappeared aliases (including short-lived test aliases).

De documentatie in `docs/` is in het Nederlands.

> **Repository visibility:** public again since 2026-12-25 (private from 2026-12-20 until 2026-12-24). The strict secret and sharing rules remain applicable regardless of visibility.

## Quickstart

```bash
# requirements: Linux desktop, python3 with PyGObject (GTK4 + libadwaita), pytest for tests
export MISTRAL_API_KEY=...        # API route; the OIDC route additionally needs Vibe installed
python3 -m pytest -q              # tests
bin/modellen-dashboard-collect    # collect first snapshot
bin/modellen-dashboard --dump     # headless table
bin/modellen-dashboard --dump-model mistral-large-4-0  # model detail, price history, optional latency and timeline
bin/modellen-dashboard --dump-budget  # headless budget overview from budget.json
bin/modellen-dashboard-budget         # budget producer: GET /v1/billing/budget (MISTRAL_BUDGET_KEY or OIDC only)
bin/modellen-dashboard            # GTK4 UI
```

- State (snapshots, history, read-state, settings, `budget.json`, and optional manually supplied `latency.json`) lives in `~/.local/state/modellen-dashboard/` — outside the repo. The app reads, validates, aggregates, and presents latency imports; it never runs benchmarks or writes measurements. `budget.json` is written only by the budget producer (sanitized whitelist, 0600); the UI reads that file only.
- Periodic updates via systemd user timers (below); a 30 s quick poll catches short-lived aliases.
- **Privacy**: the app is read-only towards Mistral (GET only) and never logs or prints keys/tokens. Runtime data stays local; network use is limited to the documented Mistral, pricing, OIDC and git update flows, with no telemetry. See `SECURITY.md`.
- The OIDC route is optional: it uses Vibe's credential provider (`~/.local/lib/mistral_route.py`); without Vibe it is disabled with a clear message and the API-key route works standalone.
- Price refresh scrapes `docs.mistral.ai/pricing` and is **opt-in** (`--refresh-prices`) — check Mistral's ToS before scheduling it.

## End-user setup (one command)

For a desktop install without manual steps:

```bash
git clone <repo-url> modellen-dashboard && cd modellen-dashboard
./setup.sh
```

`setup.sh` checks the dependencies (Python 3 + PyGObject, GTK4/libadwaita, git, a systemd user session), asks once for your Mistral API key and stores it in `~/.config/mistral/env` (mode 0600, outside the repo — never committed, logged, or shown), then runs `install.sh` (desktop launcher + systemd units) and enables the collect (every 5 min) and quick-poll (every 30 s) timers. It is idempotent: re-run it any time, e.g. after moving the repo. Useful flags: `--with-prices` (daily price refresh from docs.mistral.ai — check Mistral's ToS first), `--with-budget` (daily `GET /v1/billing/budget`, needs `MISTRAL_BUDGET_KEY` in the env file or Vibe OIDC), `--skip-deps`, `--skip-timers`, `--no-collect`.

## Desktop launcher (once, the right way)

```bash
./install.sh
```

Generates the `.desktop` and systemd user units with the canonicalized checkout path and safely quoted executable paths, attempts to set the GNOME trust flag and runs `update-desktop-database`. If the trust flag cannot be set (for example on a headless system), installation continues with a warning to trust the launcher manually. Relative paths, spaces and shell metacharacters are supported. Then pin the app once in your dock.

## Periodic updates (systemd user timers)

```bash
./install.sh  # ook nodig na een verplaatsing van de repo
systemctl --user daemon-reload
systemctl --user enable --now modellen-dashboard-collect.timer   # every 5 min: full collect
systemctl --user enable --now modellen-dashboard-quick.timer      # every 30 s: quick poll
systemctl --user enable --now modellen-dashboard-prices.timer
systemctl --user enable --now modellen-dashboard-budget.timer    # daily: GET billing/budget → budget.json
```

## Updates

The app runs live from the repo: code changes apply after a restart. The **Update** button in the app does `git pull --ff-only` (if a remote exists) + data refresh + reload. **Verversen** = data refresh only.

The **Instellingen** menu offers **Systeem / Licht / Donker**. **Systeem** follows the desktop theme; a manual choice applies immediately and is saved as `settings.json` in the private state directory.

## Tests & CI

```bash
python3 -m pytest -q
python3 scripts/check_secrets.py .   # secret scan (also runs in CI)
```

GTK widget tests automatically use a temporary Broadway display bound to `127.0.0.1`, so they do not open windows on your desktop. If no isolated display can be started, GTK tests skip instead of using the desktop display.

## Layout

See `docs/ARCHITECTURE.md` (components, the two interpreters, contracts), `docs/INDEX.md`, `SECURITY.md`, `CONTRIBUTING.md`.
