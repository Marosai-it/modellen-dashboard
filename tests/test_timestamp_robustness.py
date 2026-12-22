from __future__ import annotations

import os
import time
from collections.abc import Iterator

import pytest

from modellen_dashboard.history import parse_ts, sort_events
from modellen_dashboard.lifespan import compute_lifespans
from modellen_dashboard.model import HistoryEvent
from modellen_dashboard.view import _format_timestamp

UTC_MIN = "0001-01-01T00:00:00+00:00"
UTC_MAX = "9999-12-31T23:59:59+00:00"
MIN_OFFSET = "0001-01-01T00:00:00+23:59"
MAX_OFFSET = "9999-12-31T23:59:59-14:00"


@pytest.fixture
def new_york_timezone() -> Iterator[None]:
    previous = os.environ.get("TZ")
    os.environ["TZ"] = "America/New_York"
    time.tzset()
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = previous
        time.tzset()


@pytest.mark.parametrize("value", [MIN_OFFSET, MAX_OFFSET])
def test_parse_ts_returns_none_for_utc_overflow(value: str):
    assert parse_ts(value) is None


def test_sort_events_uses_legacy_fallback_for_extreme_timestamp():
    first = HistoryEvent(ts="2026-12-20T10:00:00+00:00", route="api", event="model_new", model="first")
    extreme = HistoryEvent(ts=MIN_OFFSET, route="api", event="model_new", model="extreme")
    assert sort_events([first, extreme]) == [extreme, first]


def test_view_format_falls_back_at_utc_minimum(new_york_timezone: None):
    assert _format_timestamp(UTC_MIN, full=True) == "onbekende tijd"
    assert "9999" in _format_timestamp(UTC_MAX, full=True)


def test_lifespan_mixed_naive_and_aware_duration_uses_utc():
    events = [
        HistoryEvent(ts="2026-12-20T10:00:00", route="api", event="model_new", model="x"),
        HistoryEvent(ts="2026-12-20T11:00:00+00:00", route="api", event="model_removed", model="x"),
    ]
    row = compute_lifespans(events, None)[0]
    assert row.duration_s == 3600


def test_lifespan_mixed_naive_and_aware_sort_uses_normalized_time():
    events = [
        HistoryEvent(ts="2026-12-20T10:00:00", route="api", event="model_new", model="naive"),
        HistoryEvent(ts="2026-12-20T11:00:00", route="api", event="model_removed", model="naive"),
        HistoryEvent(ts="2026-12-20T09:30:00+00:00", route="api", event="model_new", model="aware"),
        HistoryEvent(ts="2026-12-20T10:30:00+00:00", route="api", event="model_removed", model="aware"),
    ]
    rows = compute_lifespans(events, None)
    assert [row.model for row in rows] == ["naive", "aware"]
    assert [row.duration_s for row in rows] == [3600, 3600]


def test_lifespan_mixed_offsets_choose_chronological_boundaries():
    first = "2026-12-20T10:00:00+01:00"
    last = "2026-12-20T10:15:00+00:00"
    events = [
        HistoryEvent(ts=first, route="api", event="model_new", model="x"),
        HistoryEvent(ts="2026-12-20T09:30:00+00:00", route="api", event="model_new", model="x"),
        HistoryEvent(ts=last, route="api", event="model_removed", model="x"),
    ]
    row = compute_lifespans(events, None)[0]
    assert row.first_seen == first
    assert row.route_first == {"api": first}
    assert row.last_seen == last
    assert row.duration_s == 4500
    assert row.appearances == 2
    assert row.removals == 1
    assert row.flapping is True


def test_lifespan_invalid_timestamp_preserves_string_fallback():
    valid = "2026-12-20T10:00:00+00:00"
    events = [
        HistoryEvent(ts=valid, route="api", event="model_new", model="x"),
        HistoryEvent(ts="bad", route="api", event="model_new", model="x"),
    ]
    row = compute_lifespans(events, None)[0]
    assert row.first_seen == valid
    assert row.last_seen == "bad"
    assert row.duration_s is None


def test_lifespan_naive_only_duration_is_preserved():
    events = [
        HistoryEvent(ts="2026-12-20T10:00:00", route="api", event="model_new", model="x"),
        HistoryEvent(ts="2026-12-20T11:00:00", route="api", event="model_removed", model="x"),
    ]
    assert compute_lifespans(events, None)[0].duration_s == 3600


def test_lifespan_extreme_timestamp_has_no_duration():
    events = [HistoryEvent(ts=MIN_OFFSET, route="api", event="model_new", model="x")]
    assert compute_lifespans(events, None)[0].duration_s is None
