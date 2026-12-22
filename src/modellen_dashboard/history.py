"""Snapshot-diff → history-events + lezen/schrijven van state.

Wijzigingen 2026-12-20 (na nano-review, WO-4.1/4.2):
- model-events alleen voor routes die in de betreffende snapshot ok waren
  (route-herstel geeft anders een model_new/model_removed-storm);
- events krijgen een stabiel id en een detectie-venster (window);
- append_events dedupet op id en archiveert geroteerde events naar history-archive.jsonl.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .model import HistoryEvent, Snapshot
from .prices import valid_price_currency, valid_price_number

MAX_EVENTS = 2000
MAX_SNAPSHOTS = 500
ARCHIVE_NAME = "history-archive.jsonl"
PRICE_FIELDS = ("input", "output", "cached_input", "currency")


def ensure_private_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)


def parse_ts(ts: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(ts)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def sort_events(events: list[HistoryEvent]) -> list[HistoryEvent]:
    """Sorteer newest-first; bij legacy-ts is omgekeerde bestandsvolgorde de fallback."""
    parsed_events = [(index, event, parse_ts(event.ts)) for index, event in enumerate(events)]
    if any(parsed is None for _index, _event, parsed in parsed_events):
        return events[::-1]
    fallback = datetime.min.replace(tzinfo=timezone.utc)
    ordered = sorted(parsed_events, key=lambda item: (item[2] or fallback, item[0]), reverse=True)
    return [event for _index, event, _parsed in ordered]


def _price_values(price: dict[str, Any] | None) -> dict[str, Any] | None:
    if not price:
        return None
    return {
        key: (price.get(key) or "USD") if key == "currency" else price.get(key)
        for key in PRICE_FIELDS
    }


def _price_detail(price: Any) -> dict[str, Any] | None:
    """Whitelist en valideer prijsdetail vóór het in een event wordt geserialiseerd."""
    if not isinstance(price, dict):
        return None
    detail: dict[str, Any] = {}
    for key in PRICE_FIELDS:
        if key not in price:
            continue
        value = price[key]
        if key == "currency":
            if value is None:
                continue
            if not valid_price_currency(value):
                return None
        elif not valid_price_number(value, allow_none=True):
            return None
        detail[key] = value
    return detail


def diff(old: Snapshot | None, new: Snapshot) -> list[HistoryEvent]:
    """Events tussen twee snapshots. old=None → alleen route-status events."""
    window = f"{old.ts}..{new.ts}" if old and old.ts else ""
    events: list[HistoryEvent] = []
    for route, ok in sorted(new.routes_ok.items()):
        was_ok = old.routes_ok.get(route) if old else None
        if was_ok is not None and was_ok != ok:
            detail = "" if ok else new.routes_error.get(route, "")
            if ok and was_ok is False:
                detail = "route_recovery"  # herstel na outage, geen echte nieuwe modellen
            events.append(
                HistoryEvent(
                    ts=new.ts,
                    route=route,
                    event="route_up" if ok else "route_down",
                    detail=detail,
                    window=window,
                )
            )
    if old is None:
        return events
    old_models, new_models = old.models, new.models

    def _route_ok(snap: Snapshot, route: str) -> bool:
        # ontbrekende key = route was onbekend in die snapshot (eerste keer) → treat as ok;
        # expliciete False = outage → model-events onderdrukken
        return bool(snap.routes_ok.get(route, True))

    def _healthy_both(route: str) -> bool:
        # alleen als de route in OUDE én NIEUWE snapshot up was, is een model echt weg/nieuw;
        # bij een outage (down in één van beide) is het route-ruis, geen alias-event
        return _route_ok(old, route) and _route_ok(new, route)

    # nieuw model: alleen voor routes die in beide snapshots ok waren
    for mid in sorted(set(new_models) - set(old_models)):
        for route in new_models[mid].routes:
            if _healthy_both(route):
                events.append(HistoryEvent(ts=new.ts, route=route, event="model_new", model=mid, window=window))
    # model weg: idem
    for mid in sorted(set(old_models) - set(new_models)):
        for route in old_models[mid].routes:
            if _healthy_both(route):
                events.append(HistoryEvent(ts=new.ts, route=route, event="model_removed", model=mid, window=window))
    # route-onderscheid binnen een model
    for mid in sorted(set(old_models) & set(new_models)):
        old_routes, new_routes = set(old_models[mid].routes), set(new_models[mid].routes)
        for route in sorted(new_routes - old_routes):
            if _healthy_both(route):
                events.append(HistoryEvent(ts=new.ts, route=route, event="model_new", model=mid, window=window))
        for route in sorted(old_routes - new_routes):
            if _healthy_both(route):
                events.append(HistoryEvent(ts=new.ts, route=route, event="model_removed", model=mid, window=window))
        old_price, new_price = old_models[mid].price, new_models[mid].price
        old_values, new_values = _price_values(old_price), _price_values(new_price)
        # Metadata telt niet; een veld dat van onbekend (None) naar bekend gaat, is geen prijswijziging.
        changed = old_values is not None and new_values is not None and any(
            old_values[key] != new_values[key]
            and not (old_values[key] is None and new_values[key] is not None)
            for key in PRICE_FIELDS
        )
        if changed:
            old_detail, new_detail = _price_detail(old_price), _price_detail(new_price)
            if old_detail is None or new_detail is None:
                continue
            events.append(
                HistoryEvent(
                    ts=new.ts,
                    route="prices",
                    event="price_changed",
                    model=mid,
                    detail=json.dumps({"old": old_detail, "new": new_detail}, sort_keys=True),
                    window=window,
                )
            )
    return events


def _read_history(path: Path) -> tuple[list[HistoryEvent], bool, bool]:
    """Geef events, geldige container en aanwezigheid van ruwe entries."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, AttributeError):
        return [], False, False
    if not isinstance(raw, dict) or not isinstance(raw.get("events", []), list):
        return [], False, False
    raw_events = raw.get("events", [])
    events: list[HistoryEvent] = []
    for entry in raw_events:
        try:
            events.append(HistoryEvent.from_dict(entry))
        except (ValueError, TypeError, AttributeError):
            continue
    return events, True, bool(raw_events)


def load_history(path: Path) -> list[HistoryEvent]:
    return _read_history(path)[0]


def _append_archive(archive_path: Path, events: list[HistoryEvent]) -> None:
    """Geroteerde events archiveren (append-only jsonl, 0600)."""
    if not events:
        return
    ensure_private_dir(archive_path.parent)
    with archive_path.open("a", encoding="utf-8") as handle:
        for event in events:
            handle.write(json.dumps(event.to_dict(), ensure_ascii=False, sort_keys=True) + "\n")
    os.chmod(archive_path, 0o600)


def validate_history_for_append(path: Path) -> None:
    """Weiger een corrupte history voordat een caller andere state wijzigt."""
    current, valid_container, has_entries = _read_history(path)
    if path.exists() and (not valid_container or (has_entries and not current)):
        raise ValueError("corrupt history.json; refusing to overwrite")


def append_events(path: Path, events: list[HistoryEvent], max_events: int = MAX_EVENTS) -> int:
    """Append events atomisch (0600), dedup op event-id; geroteerde events → archief.

    Retourneert aantal events in history.json na append.
    """
    ensure_private_dir(path.parent)
    validate_history_for_append(path)
    current, _valid_container, _has_entries = _read_history(path)
    known_ids = {e.id for e in current}
    fresh: list[HistoryEvent] = []
    for event in events:  # dedup tegen file én binnen de batch zelf
        if event.id not in known_ids:
            known_ids.add(event.id)
            fresh.append(event)
    current.extend(fresh)
    if len(current) > max_events:
        rotated, current = current[: len(current) - max_events], current[-max_events:]
        _append_archive(path.parent / ARCHIVE_NAME, rotated)
    fd, tmp = tempfile.mkstemp(prefix=".history-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"version": 2, "events": [e.to_dict() for e in current]}, handle, ensure_ascii=False, indent=1)
            handle.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return len(current)


def load_latest(state_dir: Path) -> Snapshot | None:
    latest = state_dir / "latest.json"
    try:
        return Snapshot.from_dict(json.loads(latest.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def load_previous(state_dir: Path) -> Snapshot | None:
    """Nieuwste genummerde snapshot ouder dan latest.json, of None."""
    latest = load_latest(state_dir)
    latest_ts = parse_ts(latest.ts) if latest else None
    if latest_ts is None:
        return None
    candidates: list[tuple[datetime, Snapshot]] = []
    try:
        files = list((state_dir / "snapshots").glob("*.json"))
    except OSError:
        return None
    for path in files:
        try:
            snapshot = Snapshot.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
        ts = parse_ts(snapshot.ts)
        if ts is not None and ts < latest_ts:
            candidates.append((ts, snapshot))
    return max(candidates, key=lambda item: item[0])[1] if candidates else None


def save_snapshot(state_dir: Path, snapshot: Snapshot, write_file: bool = True) -> Path | None:
    """Schrijf snapshots/<ts>.json (als write_file) + werk altijd latest.json bij.

    write_file=False = change-only mode: geen nieuw snapshot-bestand, wel latest.json.
    Als er al een bestand met deze ts is, wordt het niet overschreven (ts-collisie-guard).
    Retourneert het snapshot-pad, of None als het bestand niet is geschreven.
    """
    ensure_private_dir(state_dir)
    snap_dir = state_dir / "snapshots"
    ensure_private_dir(snap_dir)
    name = snapshot.ts.replace(":", "").replace("+", "p")
    snap_path = snap_dir / f"{name}.json"
    wrote = False
    if write_file and not snap_path.exists():
        _write_json(snap_path, snapshot.to_dict())
        wrote = True
    _write_json(state_dir / "latest.json", snapshot.to_dict())
    if wrote:
        _prune_snapshots(snap_dir)
    return snap_path if wrote else None


def _prune_snapshots(snap_dir: Path) -> None:
    files = list(snap_dir.glob("*.json"))
    if len(files) <= MAX_SNAPSHOTS:
        return
    dated: list[tuple[datetime, Path]] = []
    fallback = datetime.min.replace(tzinfo=timezone.utc)
    for path in files:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            ts = parse_ts(str(raw.get("ts", ""))) if isinstance(raw, dict) else None
        except (OSError, ValueError):
            ts = None
        dated.append((ts or fallback, path))
    dated.sort(key=lambda item: item[0])
    for _ts, path in dated[: len(files) - MAX_SNAPSHOTS]:
        path.unlink()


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
