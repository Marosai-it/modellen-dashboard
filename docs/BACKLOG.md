# BACKLOG — modellen-dashboard

Last updated: 2026-12-20

Ideeën, nog niet gepland. Prioriteit P0 (risico/nu) → P4 (nice-to-have).

## Publiceren op GitHub

- P2 — **modellen-dashboard publiek op GitHub**: analyse + checklist in docs/PUBLIC_REPO.md. Beslissen + uitvoeren (secrets-guard CI, paden parameteriseren, OIDC-route optioneel, prijs-scraping opt-in, LICENSE/SECURITY/CONTRIBUTING, schone history, remote+push).

## Events-feature (brainstorm 2026-12-20, nog niets gebouwd)

- P2 — **Gelezen/ongelezen**: stabiel event-ID (hash ts+route+event+model) op HistoryEvent; read-state in `state/read.json`; per-event toggle + "alles selecteren" + "als gelezen markeren"; ongelezen badge in expander-titel; ongelezen vet, gelezen gedimd.
- P2 — **Levensduur per alias**: per model first_seen → removed; duur "bereikbaar"; flapping-detectie (verdwijnt + komt terug). Eventueel `first_seen_range` (interval tussen vorige/huidige snapshot) omdat de 5-min timer detectietijd ≠ echte verschijn-tijd.
- P3 — **Prijs-geschiedenis per model**: price_changed events → prijs over tijd (grafiek).
- P3 — **Route-propagatie**: first_seen per route (api vs oidc) → delta wie als eerste een nieuwe alias kreeg.
- P3 — **Route-uptime** uit route_down/up events.
- P3 — **Timeline-overzicht**: events per week/maand grafiek (Gtk.DrawingArea), filter op type/route, zoekveld in events.
- P4 — **Vergelijkingen**: bij verwante model_new/model_removed (latest vs snapshot) side-by-side diff van ctx/caps/prijs.
- P4 — **Export** history → CSV/JSON.
- P2 (infra) — **retentie**: snapshot alleen wegschrijven bij echte change + 1 heartbeat/dag (nu elke 5 min → rotatie op 500 bestanden dekt maar ~3,5 dag).

- P2 — **Budget-tile**: output van `~/.local/bin/mistral-budget -j` tonen in de header (API-pot vs VIBE-pot, rest, reset). Bron: bestaand script, read-only.
- P2 — **Speedcheck-koppeling**: knop "speedcheck" die `speedcheck4` draait voor het geselecteerde model en de latency in de tabel zet (cache in state-dir).
- P3 — **Probe-on-demand**: voor een model dat in `/v1/models` staat maar niet in de catalogus (bv. `mistral-large-latest`): een 1-token completion via de route om te checken of hij écht antwoordt + eventueel `base_model` uit de response. Let op: dit is wél een POST (NORMS regel 2handhaven: alleen met expliciete mens-approval per actie).
- P3 — **Filter/search** in de tabel (op ID, route, capability).
- P3 — **Export**: snapshot exporteren naar CSV/JSON.
- P4 — **Notificatie bij nieuwe alias** (notify-send), zelfde als mistral-model-watch doet — of integreer die state als extra bron.
- P4 — **Dark/light** automatisch via Adw style manager (nu: volg systeem, default).
- P3 — **Vergelijking**: twee modellen side-by-side (ctx, prijs, capabilities, reasoning levels).

- P4 — **Events-titel shows '(van 50)'**: dat is de limit, niet het aantal events; evt. titel alleen 'N ongelezen' tonen of limit Instelbaar maken (30/50/100/alles).
