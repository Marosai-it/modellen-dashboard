"""Snapshot-diff → history-events (nieuwe/verdwenen aliases, route down/up, prijswijzigingen)."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .model import HistoryEvent, Snapshot

MAX_EVENTS = 2000


def diff(old: Snapshot | None, new: Snapshot) -> list[HistoryEvent]:
    """Events tussen twee snapshots. old=None → alleen route-status events."""
    events: list[HistoryEvent] = []
    for route, ok in sorted(new.routes_ok.items()):
        was_ok = old.routes_ok.get(route) if old else None
        if was_ok is not None and was_ok != ok:
            events.append(
                HistoryEvent(
                    ts=new.ts,
                    route=route,
                    event="route_up" if ok else "route_down",
                    detail="" if ok else new.routes_error.get(route, ""),
                )
            )
    if old is None:
        return events
    old_models, new_models = old.models, new.models
    for mid in sorted(set(new_models) - set(old_models)):
        for route in new_models[mid].routes:
            events.append(HistoryEvent(ts=new.ts, route=route, event="model_new", model=mid))
    for mid in sorted(set(old_models) - set(new_models)):
        for route in old_models[mid].routes:
            events.append(HistoryEvent(ts=new.ts, route=route, event="model_removed", model=mid))
    for mid in sorted(set(old_models) & set(new_models)):
        old_routes, new_routes = set(old_models[mid].routes), set(new_models[mid].routes)
        for route in sorted(new_routes - old_routes):
            events.append(HistoryEvent(ts=new.ts, route=route, event="model_new", model=mid))
        for route in sorted(old_routes - new_routes):
            events.append(HistoryEvent(ts=new.ts, route=route, event="model_removed", model=mid))
        old_price, new_price = old_models[mid].price, new_models[mid].price
        if old_price != new_price and (old_price or new_price):
            events.append(
                HistoryEvent(
                    ts=new.ts,
                    route="prices",
                    event="price_changed",
                    model=mid,
                    detail=f"{old_price} -> {new_price}",
                )
            )
    return events


def load_history(path: Path) -> list[HistoryEvent]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return [HistoryEvent.from_dict(e) for e in raw.get("events", [])]
    except (OSError, ValueError):
        return []


def append_events(path: Path, events: list[HistoryEvent], max_events: int = MAX_EVENTS) -> int:
    """Append events atomisch (0600). Retourneert aantal events in file na append."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    current = load_history(path)
    current.extend(events)
    trimmed = current[-max_events:]
    fd, tmp = tempfile.mkstemp(prefix=".history-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "events": [e.to_dict() for e in trimmed]}, handle, ensure_ascii=False, indent=1)
            handle.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return len(trimmed)


def load_latest(state_dir: Path) -> Snapshot | None:
    latest = state_dir / "latest.json"
    try:
        return Snapshot.from_dict(json.loads(latest.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def load_previous(state_dir: Path) -> Snapshot | None:
    """Op een na nieuwste snapshot (voor 'verdwenen' rijen), of None."""
    snap_dir = state_dir / "snapshots"
    try:
        files = sorted(snap_dir.glob("*.json"))
    except OSError:
        return None
    if len(files) < 2:
        return None
    try:
        return Snapshot.from_dict(json.loads(files[-2].read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def save_snapshot(state_dir: Path, snapshot: Snapshot) -> Path:
    """Schrijf snapshots/<ts>.json + werk latest.json bij. Retourneert snapshot-pad."""
    state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    (state_dir / "snapshots").mkdir(exist_ok=True)
    snap_path = state_dir / "snapshots" / f"{snapshot.ts.replace(':', '')}.json"
    _write_json(snap_path, snapshot.to_dict())
    _write_json(state_dir / "latest.json", snapshot.to_dict())
    return snap_path


def _write_json(path: Path, data: dict[str, Any]) -> None:
    fd, tmp = tempfile.mkstemp(prefix=".snap-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=1)
            handle.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
