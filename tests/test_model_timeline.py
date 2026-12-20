from __future__ import annotations

import json

from modellen_dashboard.model import HistoryEvent, ModelInfo
from modellen_dashboard.view import build_model_timeline

T1 = "2026-12-20T10:00:00+00:00"
T2 = "2026-12-20T11:00:00+00:00"
T3 = "2026-12-20T12:00:00+00:00"
T4 = "2026-12-20T13:00:00+00:00"


def _info() -> ModelInfo:
    return ModelInfo(id="m", routes=["api"], first_seen=T1, last_seen=T4)


def _price(ts: str, old: dict, new: dict, model="m") -> HistoryEvent:
    return HistoryEvent(
        ts=ts,
        route="prices",
        event="price_changed",
        model=model,
        detail=json.dumps({"old": old, "new": new}),
    )


def test_timeline_orders_and_formats_model_events():
    info = _info()
    events = [
        HistoryEvent(ts=T1, route="api", event="model_new", model="m"),
        _price(T2, {"input": 0.9}, {"input": 1.1}),
        _price(T3, {"input": 1.0}, {"input": 0.8}),
        HistoryEvent(ts=T4, route="api", event="route_down", model="", detail="credential-fragment"),
        HistoryEvent(ts="legacy", route="api", event="model_removed", model="m"),
        HistoryEvent(ts=T4, route="api", event="model_new", model="other"),
    ]

    timeline = build_model_timeline(info, events)

    assert [event.kind for event in timeline] == [
        "route_down",
        "price_down",
        "price_up",
        "model_new",
        "model_removed",
    ]
    assert timeline[0].text == "Route niet beschikbaar"
    assert timeline[0].detail == "Route: API"
    assert timeline[1].text == "Prijs gedaald"
    assert "$1/Mtok → $0.8/Mtok" in timeline[1].detail
    assert timeline[2].text == "Prijs gestegen"
    assert timeline[-1].display_ts == "onbekende tijd"
    assert all(event.event_id for event in timeline)
    assert "credential-fragment" not in repr(timeline)


def test_timeline_currency_change_and_invalid_details_are_safe():
    info = _info()
    events = [
        _price(T1, {"input": 1.0, "currency": "USD"}, {"input": 0.8, "currency": "EUR"}),
        HistoryEvent(ts=T2, route="prices", event="price_changed", model="m", detail="credential-fragment"),
    ]

    timeline = build_model_timeline(info, events)
    by_kind = {event.kind: event for event in timeline}

    assert by_kind["currency"].text == "Valuta gewijzigd"
    assert by_kind["currency"].detail == "USD → EUR"
    assert by_kind["price_change"].text == "Prijs gewijzigd"
    assert by_kind["price_change"].detail == "Details niet beschikbaar"
    assert "credential-fragment" not in repr(timeline)


def test_timeline_missing_prices_do_not_show_none():
    info = _info()
    events = [
        _price(T1, {"input": 0.7}, {"input": None}),
        _price(T2, {"input": None}, {"input": 0.5}),
    ]

    timeline = build_model_timeline(info, events)
    by_text = {event.text: event for event in timeline}

    assert "Prijs niet meer bekend" in by_text
    assert "Nieuwe prijs waargenomen" in by_text
    assert "None" not in by_text["Prijs niet meer bekend"].detail
    assert "$0.5/Mtok" in by_text["Nieuwe prijs waargenomen"].detail


def test_timeline_mixed_price_directions_stays_generic():
    info = _info()
    event = _price(T1, {"input": 1.0, "output": 1.0}, {"input": 0.8, "output": 1.2})

    timeline = build_model_timeline(info, [event])

    assert len(timeline) == 1
    assert timeline[0].kind == "price_change"
    assert timeline[0].text == "Prijs gewijzigd"


def test_timeline_ignores_unknown_event_types():
    info = _info()
    events = [HistoryEvent(ts=T1, route="api", event="raw_secret_event", model="m", detail="credential-fragment")]

    assert build_model_timeline(info, events) == []
