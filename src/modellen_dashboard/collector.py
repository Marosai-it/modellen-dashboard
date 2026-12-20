"""Collector: ophalen van modellen per route + snapshots + history schrijven.

Draait onder de vibe-python (OIDC-route). CLI:

    python3 -m modellen_dashboard.collector [--state-dir DIR] [--routes catalog,api,oidc]
                                            [--prices PATH] [--refresh-prices]

Exit 0 bij succes (ook als een route faalt — dan routes_ok[route]=false + event),
exit 1 bij totale failure. Print een JSON-summary op stdout. Logt NOOIT credentials.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import prices as prices_mod
from . import sources
from .history import append_events, diff, load_latest, save_snapshot
from .model import HistoryEvent, ModelInfo, Snapshot

DEFAULT_STATE_DIR = Path.home() / ".local" / "state" / "modellen-dashboard"
DEFAULT_PRICES = Path(__file__).resolve().parents[2] / "data" / "prices.json"


def collect(
    state_dir: Path,
    routes: tuple[str, ...] = sources.ROUTES,
    prices_path: Path | None = None,
    refresh_prices: bool = False,
    now: str | None = None,
) -> tuple[Snapshot, list[HistoryEvent]]:
    """ Bouw een Snapshot uit de gevraagde routes + prijzen; schrijf state weg."""
    ts = now or prices_mod.now_iso()
    catalog = sources.catalog_entries() if "catalog" in routes else {}
    route_models: dict[str, tuple[list[str], str]] = {}
    if "api" in routes:
        route_models["api"] = sources.api_models()
    if "oidc" in routes:
        route_models["oidc"] = sources.oidc_models()

    price_table: dict[str, dict] = {}
    if prices_path is not None:
        if refresh_prices:
            prices_mod.refresh(prices_path)
        price_table = prices_mod.load(prices_path)

    previous = load_latest(state_dir)

    # catalog-route: model-ID's = catalog keys
    if "catalog" in routes:
        route_models["catalog"] = (sorted(catalog.keys()), "")

    seen: dict[str, ModelInfo] = {}
    routes_ok: dict[str, bool] = {}
    routes_error: dict[str, str] = {}
    for route, (ids, error) in route_models.items():
        routes_ok[route] = not error
        routes_error[route] = error
        for mid in ids:
            info = seen.setdefault(mid, ModelInfo(id=mid))
            if route not in info.routes:
                info.routes.append(route)
            info.last_seen = ts
            if previous is not None and mid in previous.models:
                info.first_seen = previous.models[mid].first_seen
            else:
                info.first_seen = ts
    for mid, info in seen.items():
        info.catalog = catalog.get(mid)
        # prijs koppelen op id of alias
        info.price = price_table.get(mid)
        if info.price is None and info.catalog:
            for alias in info.catalog.get("aliases", []):
                if alias in price_table:
                    info.price = price_table[alias]
                    break
        info.routes.sort()

    snapshot = Snapshot(ts=ts, models=seen, routes_ok=routes_ok, routes_error=routes_error)
    events = diff(previous, snapshot)
    save_snapshot(state_dir, snapshot)
    if events:
        append_events(state_dir / "history.json", events)
    return snapshot, events


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verzamel Mistral-modellen per route en schrijf snapshots/history.")
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    parser.add_argument("--routes", default=",".join(sources.ROUTES), help="bijv. catalog,api,oidc")
    parser.add_argument("--prices", type=Path, default=DEFAULT_PRICES)
    parser.add_argument("--refresh-prices", action="store_true", help="prijs-pagina eerst verversen (dagelijkse timer)")
    args = parser.parse_args(argv)

    routes = tuple(r.strip() for r in args.routes.split(",") if r.strip())
    unknown = set(routes) - set(sources.ROUTES)
    if unknown:
        print(f"onbekende route(s): {sorted(unknown)}", file=sys.stderr)
        return 1

    try:
        snapshot, events = collect(args.state_dir, routes, args.prices, args.refresh_prices)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}))
        return 1

    summary = {
        "ok": True,
        "ts": snapshot.ts,
        "models": len(snapshot.models),
        "routes_ok": snapshot.routes_ok,
        "routes_error": {k: v for k, v in snapshot.routes_error.items() if v},
        "events": [e.to_dict() for e in events],
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
