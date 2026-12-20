# BACKLOG — modellen-dashboard

Last updated: 2026-12-20

Ideeën, nog niet gepland. Prioriteit P0 (risico/nu) → P4 (nice-to-have).

- P2 — **Budget-tile**: output van `~/.local/bin/mistral-budget -j` tonen in de header (API-pot vs VIBE-pot, rest, reset). Bron: bestaand script, read-only.
- P2 — **Speedcheck-koppeling**: knop "speedcheck" die `speedcheck4` draait voor het geselecteerde model en de latency in de tabel zet (cache in state-dir).
- P3 — **Probe-on-demand**: voor een model dat in `/v1/models` staat maar niet in de catalogus (bv. `mistral-large-latest`): een 1-token completion via de route om te checken of hij écht antwoordt + eventueel `base_model` uit de response. Let op: dit is wél een POST (NORMS regel 2handhaven: alleen met expliciete mens-approval per actie).
- P3 — **Filter/search** in de tabel (op ID, route, capability).
- P3 — **Export**: snapshot exporteren naar CSV/JSON.
- P4 — **Notificatie bij nieuwe alias** (notify-send), zelfde als mistral-model-watch doet — of integreer die state als extra bron.
- P4 — **Dark/light** automatisch via Adw style manager (nu: volg systeem, default).
- P3 — **Vergelijking**: twee modellen side-by-side (ctx, prijs, capabilities, reasoning levels).
