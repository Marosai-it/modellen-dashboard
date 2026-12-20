"""Read-state voor events (WO-4.3): welke event-IDs zijn al gelezen.

State: state-dir/read.json {"version":1, "read": [ids]}. Bij het laden prunen we
op IDs die nog in history.json voorkomen (nano-review: geen orphan-groei bij rotatie).
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Iterable

from .history import ensure_private_dir, sort_events
from .model import HistoryEvent

READ_VERSION = 1


def save_read(path: Path, ids: Iterable[str]) -> None:
    ensure_private_dir(path.parent)
    fd, tmp = tempfile.mkstemp(prefix=".read-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"version": READ_VERSION, "read": sorted(ids)}, handle, ensure_ascii=False, indent=1)
            handle.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def load_read(path: Path, valid_ids: set[str]) -> set[str]:
    """Lees read-state; prune IDs die niet meer in history voorkomen (en sla dan meteen op)."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or not isinstance(raw.get("read", []), list):
            raise ValueError("ongeldige read-state-vorm")
        ids = {str(i) for i in raw.get("read", [])}
    except (OSError, ValueError):
        ids = set()
    pruned = ids & valid_ids
    if pruned != ids:
        save_read(path, pruned)
    return pruned


def mark_read(path: Path, events: list[HistoryEvent], ids: Iterable[str] | None = None) -> set[str]:
    """Markeer events als gelezen (ids=None → alles). Retourneert de nieuwe read-set."""
    valid = {e.id for e in events}
    current = load_read(path, valid)
    to_mark = valid if ids is None else (set(ids) & valid)
    new = current | to_mark
    save_read(path, new)
    return new


def unread_ids(events: list[HistoryEvent], read: set[str]) -> set[str]:
    return {e.id for e in events if e.id not in read}


def filter_unread(events: list[HistoryEvent], read: set[str]) -> list[HistoryEvent]:
    """Filter zonder de binnenkomende volgorde te wijzigen."""
    return [e for e in events if e.id not in read]


def inbox(events: list[HistoryEvent], read: set[str]) -> list[HistoryEvent]:
    """Alleen ongelezen events, nieuwste eerst (de 'meldingen-inbox')."""
    return sort_events(filter_unread(events, read))
