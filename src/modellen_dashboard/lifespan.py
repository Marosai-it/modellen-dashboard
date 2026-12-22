"""Levensduur/flapping per alias (WO-4.4) — pure logica uit history-events + latest snapshot.

Juist voor kortlevende test-aliases: een alias die even verschijnt en weer verdwijnt
krijgt appearances>=1, removals>=1; flapping = vaker dan eens verschenen.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from .history import parse_ts
from .model import HistoryEvent, Snapshot


def _compare_ts(left: str, right: str) -> int:
    left_parsed = parse_ts(left)
    right_parsed = parse_ts(right)
    if left_parsed is None or right_parsed is None:
        left_key, right_key = left, right
    else:
        left_key, right_key = left_parsed, right_parsed
    return (left_key > right_key) - (left_key < right_key)


@dataclass
class LifespanRow:
    model: str
    status: str  # "actief" | "verdwenen"
    first_seen: str = ""  # eerste model_new (willekeurige route)
    last_seen: str = ""  # laatste event-ts
    appearances: int = 0  # aantal model_new events
    removals: int = 0  # aantal model_removed events
    flapping: bool = False  # vaker dan eens erschienen
    duration_s: float | None = None  # last - first
    route_first: dict[str, str] = field(default_factory=dict)  # route → eerste model_new ts

    def duration_text(self) -> str:
        if self.duration_s is None:
            return ""
        s = int(self.duration_s)
        if s < 60:
            return f"{s}s"
        if s < 3600:
            return f"{s // 60}m"
        if s < 86400:
            return f"{s // 3600}u{(s % 3600) // 60}m"
        return f"{s // 86400}d{(s % 86400) // 3600}u"


def compute_lifespans(history: list[HistoryEvent], latest: Snapshot | None) -> list[LifespanRow]:
    """Per model een LifespanRow, gesorteerd: flapping eerst, dan recentste event eerst."""
    rows: dict[str, LifespanRow] = {}
    for event in history:
        if event.event not in ("model_new", "model_removed") or not event.model:
            continue
        row = rows.setdefault(event.model, LifespanRow(model=event.model, status="onbekend"))
        if event.event == "model_new":
            row.appearances += 1
            if not row.first_seen or _compare_ts(event.ts, row.first_seen) < 0:
                row.first_seen = event.ts
            if event.route not in row.route_first or _compare_ts(event.ts, row.route_first[event.route]) < 0:
                row.route_first[event.route] = event.ts
        else:
            row.removals += 1
        if not row.last_seen or _compare_ts(event.ts, row.last_seen) > 0:
            row.last_seen = event.ts
    for row in rows.values():
        row.flapping = row.appearances >= 2 and row.removals >= 1  # weg én opnieuw erschienen
        first = parse_ts(row.first_seen)
        last = parse_ts(row.last_seen)
        if first and last:
            row.duration_s = max(0.0, (last - first).total_seconds())
        if latest is not None:
            row.status = "actief" if row.model in latest.models else "verdwenen"
    # flapping eerst, dan verdwenen, daarbinnen recentste event eerst (stabiele sort)
    # sorteer op geparsede ts (string-compare breekt bij tz-wissel UTC→lokaal)
    def _ts_key(row: LifespanRow):
        parsed = parse_ts(row.last_seen)
        return (parsed or datetime.min.replace(tzinfo=timezone.utc), row.last_seen)

    result = sorted(rows.values(), key=_ts_key, reverse=True)
    result.sort(key=lambda r: (not r.flapping, r.status != "verdwenen"))
    return result
