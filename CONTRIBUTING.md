# Contributing

Bedankt dat je wilt bijdragen! Dit project volgt zijn eigen werkafspraken (zie `AGENTS.md` en `docs/NORMS.md`):

- **Tests zijn de spec**: voeg tests toe vóór of mét je change; `python3 -m pytest -q` moet groen zijn (CI draait mee).
- **Read-only naar Mistral**: geen POST/PUT/DELETE naar de API vanuit de tool (alleen GET: `/v1/models`, catalogus, prijzen).
- **Nooit secrets** in code, docs, logs of commits (`.env` is gitignored; CI scant op secrets).
- **Dit is een private repo**: ook geen private namen, `/home/<user>/`-paden, interne IP's/hosts of persoonlijke notities (sessielogs in `docs/sessions/` blijven lokaal, gitignored). Dezelfde regels blijven bij latere publieke deling bindend.
- **Kleine PRs**: één change per PR, met een duidelijke titel; verwijs naar een issue als die er is.
- Werk in het Nederlands of Engels — beide mag.

## Development setup

```bash
git clone <repo-url> && cd modellen-dashboard
python3 -m pytest -q          # tests (system python3, geen display nodig)
bin/modellen-dashboard-collect # eerste data (zet MISTRAL_API_KEY in env)
bin/modellen-dashboard --dump  # headless tabel
bin/modellen-dashboard         # GTK4 UI (Linux desktop)
```

Zie `docs/ARCHITECTURE.md` voor de module-contracten en `docs/NEXT_SESSION.md` voor work orders en het actuele sessie-slotblok.
