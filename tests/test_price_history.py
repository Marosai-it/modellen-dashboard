from __future__ import annotations

import json

import pytest

from modellen_dashboard.model import HistoryEvent, ModelInfo, Snapshot
from modellen_dashboard.sources import ROUTES
from modellen_dashboard.view import build_price_history

T1 = "2026-12-20T10:00:00+00:00"
T2 = "2026-12-21T10:00:00+00:00"
T3 = "2026-12-22T10:00:00+00:00"


def _info(value=0.7, currency="USD", last_seen=T3) -> ModelInfo:
    return ModelInfo(
        id="m",
        routes=["api"],
        first_seen=T1,
        last_seen=last_seen,
        price={"input": value, "currency": currency},
    )


def _snapshot(info: ModelInfo, ts=T3) -> Snapshot:
    return Snapshot(
        ts=ts,
        models={info.id: info},
        routes_ok={route: True for route in ROUTES},
        routes_error={route: "" for route in ROUTES},
        routes_checked=list(ROUTES),
        routes_with_prior_data=[],
    )


def _event(ts: str, old: dict, new: dict) -> HistoryEvent:
    return HistoryEvent(
        ts=ts,
        route="prices",
        event="price_changed",
        model="m",
        detail=json.dumps({"old": old, "new": new}),
    )


def test_price_history_two_drops_and_current_observation():
    info = _info(0.7)
    events = [
        _event(T1, {"input": 1.0, "currency": "USD"}, {"input": 0.85, "currency": "USD"}),
        _event(T2, {"input": 0.85, "currency": "USD"}, {"input": 0.7, "currency": "USD"}),
    ]

    history = build_price_history(info, events, _snapshot(info), "input")

    assert history.metric == "input"
    assert history.warnings == []
    assert len(history.series) == 1
    series = history.series[0]
    assert series.currency == "USD"
    assert [point.kind for point in series.points] == ["baseline", "change", "change", "current"]
    assert [point.value for point in series.points] == [1.0, 0.85, 0.7, 0.7]
    assert series.baseline_value == 1.0
    assert series.current_value == 0.7
    assert series.absolute_delta == pytest.approx(-0.3)
    assert series.percent_delta == pytest.approx(-30.0)
    assert series.start_ts == T1
    assert series.end_ts == T3
    assert series.status == "ok"
    assert series.is_current is True
    assert series.baseline_estimated is False
    assert series.has_gaps is False


def test_price_history_without_events_has_one_observation_not_a_flat_line():
    info = _info(0.5, last_seen=T1)

    history = build_price_history(info, [], _snapshot(info, T1), "input")

    series = history.series[0]
    assert len(series.points) == 1
    assert series.points[0].kind == "current"
    assert series.status == "no_changes"
    assert series.baseline_value == series.current_value == 0.5
    assert series.absolute_delta == series.percent_delta == 0
    assert series.start_ts == series.end_ts == T1


def test_price_history_missing_baseline_is_partial():
    info = _info(0.8, last_seen=T1)
    event = _event(T1, {}, {"input": 0.8, "currency": "USD"})

    history = build_price_history(info, [event], _snapshot(info, T1), "input")

    series = history.series[0]
    assert series.status == "partial"
    assert series.baseline_estimated is True
    assert series.points[0].kind == "change"
    assert series.points[0].gap_before is True
    assert series.has_gaps is True
    assert any("Basis" in warning for warning in history.warnings)


def test_price_history_currency_change_splits_series():
    info = _info(0.8, currency="EUR", last_seen=T2)
    events = [
        _event(T1, {"input": 1.0, "currency": "USD"}, {"input": 0.9, "currency": "USD"}),
        _event(T2, {"input": 0.9, "currency": "USD"}, {"input": 0.8, "currency": "EUR"}),
    ]

    history = build_price_history(info, events, _snapshot(info, T2), "input")

    assert [series.currency for series in history.series] == ["EUR", "USD"]
    eur, usd = history.series
    assert eur.is_current is True
    assert usd.is_current is False
    assert usd.gap_after is True
    assert eur.points[0].gap_before is True
    assert any("Valuta" in warning for warning in history.warnings)
    assert all(point.currency == "EUR" for point in eur.points)
    assert all(point.currency == "USD" for point in usd.points)


def test_price_history_invalid_values_and_timestamps_become_gaps():
    info = _info(0.6, last_seen=T3)
    events = [
        _event(T1, {"input": 1.0}, {"input": 0.9}),
        _event("not-a-time", {"input": 0.9}, {"input": 0.8}),
        _event(T2, {"input": 0.8}, {"input": "credential-fragment"}),
        _event(T2, {"input": 0.8}, {"input": 10**1000}),
        _event(T3, {"input": 0.7}, {"input": 0.6}),
    ]

    history = build_price_history(info, events, _snapshot(info), "input")

    series = history.series[0]
    assert series.status == "partial"
    assert series.has_gaps is True
    assert any(point.gap_before for point in series.points)
    assert len(history.warnings) >= 2
    assert "credential-fragment" not in repr(history)


def test_price_history_rejects_unknown_metric():
    with pytest.raises(ValueError, match="metric"):
        build_price_history(_info(), [], _snapshot(_info()), "unknown")


def test_price_history_marks_missing_current_observation():
    info = _info(0.7)
    events = [
        _event(T1, {"input": 1.0, "currency": "USD"}, {"input": 0.85, "currency": "USD"}),
        _event(T2, {"input": 0.85, "currency": "USD"}, {"input": 0.7, "currency": "USD"}),
    ]
    info.price = None

    history = build_price_history(info, events, _snapshot(info), "input")

    series = history.series[0]
    assert series.has_observation is False
    assert series.current_value == 0.7  # historische waarde blijft voor de grafiek behouden


def test_price_history_marks_last_known_observation_for_removed_model():
    info = _info(0.7, last_seen=T2)
    event = _event(T2, {"input": 0.85, "currency": "USD"}, {"input": 0.7, "currency": "USD"})
    snapshot = _snapshot(info, T2)
    snapshot.models = {}

    history = build_price_history(info, [event], snapshot, "input")

    series = history.series[0]
    assert series.has_observation is True
    assert series.is_current is False


def test_price_history_sorts_mixed_timezones_by_instant():
    earlier = "2026-12-20T14:05:03+01:00"  # 13:05 UTC
    later = "2026-12-20T13:30:00+00:00"  # 13:30 UTC
    info = _info(0.6, last_seen=T3)
    events = [
        _event(later, {"input": 0.8, "currency": "USD"}, {"input": 0.7, "currency": "USD"}),
        _event(earlier, {"input": 1.0, "currency": "USD"}, {"input": 0.8, "currency": "USD"}),
    ]

    history = build_price_history(info, events, _snapshot(info), "input")

    series = history.series[0]
    assert [point.value for point in series.points] == [1.0, 0.8, 0.7, 0.6]
    assert series.start_ts == earlier
