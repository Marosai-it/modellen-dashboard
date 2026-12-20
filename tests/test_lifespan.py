"""Tests voor levensduur/flapping (WO-4.4)."""
from __future__ import annotations

from modellen_dashboard.lifespan import compute_lifespans
from modellen_dashboard.model import HistoryEvent, ModelInfo, Snapshot


def _events() -> list[HistoryEvent]:
    return [
        HistoryEvent(ts="2026-12-20T10:00:00+00:00", route="api", event="model_new", model="stable-1"),
        HistoryEvent(ts="2026-12-20T10:00:00+00:00", route="oidc", event="model_new", model="stable-1"),
        HistoryEvent(ts="2026-12-20T11:00:00+00:00", route="api", event="model_new", model="flap-1"),
        HistoryEvent(ts="2026-12-20T11:30:00+00:00", route="api", event="model_removed", model="flap-1"),
        HistoryEvent(ts="2026-12-20T12:00:00+00:00", route="oidc", event="model_new", model="flap-1"),  # terug = flapping
        HistoryEvent(ts="2026-12-20T12:10:00+00:00", route="api", event="model_new", model="short-1"),
        HistoryEvent(ts="2026-12-20T12:12:00+00:00", route="api", event="model_removed", model="short-1"),  # 2 min levend
        HistoryEvent(ts="2026-12-20T09:00:00+00:00", route="api", event="route_down", model=""),
    ]


def test_lifespans_basic():
    rows = {r.model: r for r in compute_lifespans(_events(), None)}
    assert set(rows) == {"stable-1", "flap-1", "short-1"}
    stable = rows["stable-1"]
    assert stable.appearances == 2 and stable.removals == 0 and stable.flapping is False
    assert stable.route_first == {
        "api": "2026-12-20T10:00:00+00:00",
        "oidc": "2026-12-20T10:00:00+00:00",
    }
    flap = rows["flap-1"]
    assert flap.appearances == 2 and flap.removals == 1 and flap.flapping is True
    assert flap.duration_s == 3600  # 11:00 → 12:00
    short = rows["short-1"]
    assert short.appearances == 1 and short.removals == 1 and short.flapping is False
    assert short.duration_s == 120 and short.duration_text() == "2m"


def test_lifespans_status_and_order():
    latest = Snapshot(
        ts="2026-12-20T13:00:00+00:00",
        models={"stable-1": ModelInfo(id="stable-1", routes=["api"])},
        routes_ok={"api": True},
    )
    rows = compute_lifespans(_events(), latest)
    by_model = {r.model: r for r in rows}
    assert by_model["stable-1"].status == "actief"
    assert by_model["flap-1"].status == "verdwenen"
    assert by_model["short-1"].status == "verdwenen"
    # flapping eerst in de sortering
    assert rows[0].model == "flap-1"


def test_lifespans_route_propagation():
    events = [
        HistoryEvent(ts="2026-12-20T10:00:00+00:00", route="api", event="model_new", model="x"),
        HistoryEvent(ts="2026-12-20T10:07:00+00:00", route="oidc", event="model_new", model="x"),
    ]
    rows = compute_lifespans(events, None)
    assert rows[0].route_first["api"] < rows[0].route_first["oidc"]  # api was 7 min eerder
