"""Collector: ophalen van modellen per route + snapshots + history schrijven.

Draait onder de vibe-python (OIDC-route). CLI:

    python3 -m modellen_dashboard.collector [--state-dir DIR] [--routes catalog,api,oidc]  # noqa: D301
                                            [--prices PATH] [--refresh-prices] [--quick]

--quick: alleen /v1/models via api+oidc (geen catalogus/prijzen) — voor de 30 s poll.
Snapshots worden change-only weggeschreven (bij events of dag-heartbeat), plus latest.json.

Exit 0 bij succes (ook als een route faalt — dan routes_ok[route]=false + event),
exit 1 bij totale failure. Print een JSON-summary op stdout. Logt NOOIT credentials.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path

from . import prices as prices_mod
from . import sources
from .history import append_events, diff, ensure_private_dir, load_latest, save_snapshot, validate_history_for_append
from .model import HistoryEvent, ModelInfo, Snapshot

DEFAULT_STATE_DIR = Path.home() / ".local" / "state" / "modellen-dashboard"
DEFAULT_PRICES = Path(__file__).resolve().parents[2] / "data" / "prices.json"


def _heartbeat_due(state_dir: Path, ts: str) -> bool:
    """True als er vandaag nog geen snapshot is — één heartbeat per dag."""
    day = ts[:10]  # "2026-12-20"; bestandsnaam begint met de ts incl. streepjes
    snap_dir = state_dir / "snapshots"
    try:
        return not any(f.name.startswith(day) for f in snap_dir.glob("*.json"))
    except OSError:
        return True


@contextmanager
def _collect_lock(state_dir: Path):
    ensure_private_dir(state_dir)
    lock_path = state_dir / ".collect.lock"
    fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        os.chmod(lock_path, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def collect(
    state_dir: Path,
    routes: tuple[str, ...] = sources.ROUTES,
    prices_path: Path | None = None,
    refresh_prices: bool = False,
    now: str | None = None,
) -> tuple[Snapshot, list[HistoryEvent]]:
    """Bouw een Snapshot uit de gevraagde routes + prijzen; schrijf state weg."""
    with _collect_lock(state_dir):
        return _collect_unlocked(state_dir, routes, prices_path, refresh_prices, now)


def _collect_unlocked(
    state_dir: Path,
    routes: tuple[str, ...],
    prices_path: Path | None,
    refresh_prices: bool,
    now: str | None,
) -> tuple[Snapshot, list[HistoryEvent]]:
    ts = now or prices_mod.now_iso()
    catalog, catalog_error = sources.catalog_entries() if "catalog" in routes else ({}, "")
    route_models: dict[str, tuple[list[str], str]] = {}
    if "api" in routes:
        route_models["api"] = sources.api_models()
    if "oidc" in routes:
        route_models["oidc"] = sources.oidc_models()
    if "catalog" in routes:
        route_models["catalog"] = (sorted(catalog.keys()), catalog_error)

    price_table: dict[str, dict] = {}
    price_events: list[HistoryEvent] = []
    if prices_path is not None:
        if refresh_prices and not prices_mod.refresh(prices_path):
            price_events.append(
                HistoryEvent(ts=ts, route="prices", event="price_refresh_failed", detail="parse of fetch mislukt; seed behouden")
            )
        price_table = prices_mod.load(prices_path)

    latest_path = state_dir / "latest.json"
    previous = load_latest(state_dir)
    if previous is None and latest_path.exists():
        raise ValueError("corrupt latest.json; collect stopped to preserve state")

    # Start UIT de vorige snapshot: routes die deze run niet meedoet (bv. catalog bij
    # --quick) behouden hun modellen/routes_ok — anders flappert alles weg+terug.
    seen: dict[str, ModelInfo] = {}
    routes_ok: dict[str, bool] = dict(previous.routes_ok) if previous else {}
    routes_error: dict[str, str] = dict(previous.routes_error) if previous else {}
    if previous is not None:
        for mid, info in previous.models.items():
            seen[mid] = ModelInfo.from_dict(info.to_dict())
    for route, (ids, error) in route_models.items():
        routes_ok[route] = not error
        routes_error[route] = error
        if error:
            continue  # een mislukte route is niet autoritatief; bewaar vorige data
        current = set(ids)
        for mid, info in seen.items():
            if mid not in current and route in info.routes:
                info.routes.remove(route)
        for mid in ids:
            info = seen.setdefault(mid, ModelInfo(id=mid))
            if route not in info.routes:
                info.routes.append(route)
            # v2: per-route first_seen
            if route not in info.route_first_seen:
                info.route_first_seen[route] = ts
            if previous is None or mid not in previous.models:
                info.first_seen = ts
            info.last_seen = ts
    seen = {mid: info for mid, info in seen.items() if info.routes}
    for mid, info in seen.items():
        if "catalog" in routes and not catalog_error:  # bij outage vorige metadata behouden
            info.catalog = catalog.get(mid)
        if prices_path is not None:
            info.price = price_table.get(mid)
            if info.price is None and info.catalog:
                for alias in info.catalog.get("aliases", []):
                    if alias in price_table:
                        info.price = price_table[alias]
                        break
        info.routes.sort()

    attempted_routes = set(route_models)
    failed_routes = {route for route, (_ids, error) in route_models.items() if error}
    previous_status_routes = set(previous.routes_ok) | set(previous.routes_error) if previous else set()
    current_status_routes = set(routes_ok) | set(routes_error)
    carried_status_routes = (previous_status_routes - attempted_routes) & current_status_routes
    carried_model_routes: set[str] = set()
    if previous is not None:
        for mid, old_info in previous.models.items():
            new_info = seen.get(mid)
            if new_info is None:
                continue
            retained = set(old_info.routes) & set(new_info.routes)
            carried_model_routes |= (retained - attempted_routes) | (retained & failed_routes)

    snapshot = Snapshot(
        ts=ts,
        prev_ts=previous.ts if previous else "",
        models=seen,
        routes_ok=routes_ok,
        routes_error=routes_error,
        routes_checked=sorted(route_models),
        routes_with_prior_data=sorted(carried_model_routes | carried_status_routes),
    )
    events = diff(previous, snapshot) + price_events
    # change-only: snapshot-bestand alleen bij events, eerste run of dag-heartbeat; latest.json altijd
    write_file = bool(events) or previous is None or _heartbeat_due(state_dir, ts)
    history_path = state_dir / "history.json"
    if events:
        validate_history_for_append(history_path)  # valideer vóór latest wordt geschreven
    save_snapshot(state_dir, snapshot, write_file=write_file)
    if events:
        append_events(history_path, events)
    return snapshot, events


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verzamel Mistral-modellen per route en schrijf snapshots/history.")
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    parser.add_argument("--routes", default=",".join(sources.ROUTES), help="bijv. catalog,api,oidc")
    parser.add_argument("--prices", type=Path, default=DEFAULT_PRICES)
    parser.add_argument("--refresh-prices", action="store_true", help="prijs-pagina eerst verversen (dagelijkse timer)")
    parser.add_argument("--quick", action="store_true", help="alleen /v1/models api+oidc, geen catalogus/prijzen (30 s poll)")
    args = parser.parse_args(argv)

    routes = ("api", "oidc") if args.quick else tuple(r.strip() for r in args.routes.split(",") if r.strip())
    unknown = set(routes) - set(sources.ROUTES)
    if unknown:
        print(f"onbekende route(s): {sorted(unknown)}", file=sys.stderr)
        return 1

    try:
        snapshot, events = collect(
            args.state_dir,
            routes,
            None if args.quick else args.prices,
            args.refresh_prices and not args.quick,
        )
    except Exception as exc:
        print(json.dumps({"ok": False, "error": type(exc).__name__}))
        return 1

    ok = any(snapshot.routes_ok.get(route, False) for route in routes)
    summary = {
        "ok": ok,
        "ts": snapshot.ts,
        "models": len(snapshot.models),
        "routes_ok": snapshot.routes_ok,
        "routes_error": {k: "zie latest.json" for k, v in snapshot.routes_error.items() if v},
        "events": [
            {**e.to_dict(), "detail": e.detail if e.event == "price_changed" or e.detail == "route_recovery" else ""}
            for e in events
        ],
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
