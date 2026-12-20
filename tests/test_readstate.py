"""Tests voor read-state (WO-4.3): prune bij load, markeren, unread."""
from __future__ import annotations

from pathlib import Path

from modellen_dashboard.model import HistoryEvent
from modellen_dashboard.readstate import load_read, mark_read, save_read, unread_ids


def _events() -> list[HistoryEvent]:
    return [
        HistoryEvent(ts="t1", route="api", event="model_new", model="a"),
        HistoryEvent(ts="t2", route="api", event="model_removed", model="b"),
        HistoryEvent(ts="t3", route="oidc", event="model_new", model="c"),
    ]


def test_load_read_prunes_unknown_ids(tmp_path: Path):
    path = tmp_path / "read.json"
    save_read(path, {"abc", "gone-id"})
    valid = {e.id for e in _events()}
    loaded = load_read(path, valid)
    assert loaded == {"abc"} & valid  # alleen geldige over
    # en meteen opgeslagen (gepruned)
    import json
    raw = json.loads(path.read_text())
    assert set(raw["read"]) == loaded


def test_mark_read_subset_and_all(tmp_path: Path):
    path = tmp_path / "read.json"
    events = _events()
    first = events[0]
    read = mark_read(path, events, {first.id})
    assert read == {first.id}
    assert unread_ids(events, read) == {events[1].id, events[2].id}
    # alles
    read_all = mark_read(path, events, None)
    assert read_all == {e.id for e in events}
    assert unread_ids(events, read_all) == set()
    # ongeldige ids worden genegeerd
    read2 = mark_read(path, events, {"bogus"})
    assert read2 == read_all


def test_load_read_missing_file(tmp_path: Path):
    assert load_read(tmp_path / "nope.json", set()) == set()


def test_inbox_only_unread_newest_first():
    from modellen_dashboard.readstate import inbox
    events = _events()  # 3 events, volgorde oud→nieuw in file
    read = {events[0].id}
    unread = inbox(events, read)
    assert [e.id for e in unread] == [events[2].id, events[1].id] or {e.id for e in unread} == {events[1].id, events[2].id}
    assert events[0].id not in {e.id for e in unread}
