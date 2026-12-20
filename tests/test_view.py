"""Tests voor de pure view-logica (headless, geen GTK)."""
from __future__ import annotations

from modellen_dashboard.model import HistoryEvent, ModelInfo, Snapshot
from modellen_dashboard.view import build_rows, dump_text, fmt_event


def _snapshot() -> Snapshot:
    return Snapshot(
        ts="2026-12-20T10:00:00+00:00",
        models={
            "mistral-large-4-0": ModelInfo(
                id="mistral-large-4-0",
                routes=["api", "catalog", "oidc"],
                first_seen="2026-12-01T00:00:00+00:00",
                catalog={"label": "Mistral Large 4", "max_context_length": 1048576, "vision": True,
                         "function_calling": True, "reasoning": ["low", "medium", "high"], "recommended": True},
                price={"input": 0.7, "output": 2.1},
            ),
            "mistral-large-latest": ModelInfo(
                id="mistral-large-latest", routes=["api"], first_seen="2026-12-20T10:00:00+00:00",
            ),
        },
        routes_ok={"api": True, "oidc": True, "catalog": True},
    )


def test_build_rows_sorts_recommended_first_and_marks_new():
    snap = _snapshot()
    history = [HistoryEvent(ts=snap.ts, route="api", event="model_new", model="mistral-large-latest")]
    rows = build_rows(snap, history)
    assert rows[0].model == "mistral-large-4-0"  # recommended eerst
    assert rows[0].routes == "api, catalog, oidc"
    assert rows[0].context == "1048576"
    assert "vision" in rows[0].capabilities and "reasoning(low,medium,high)" in rows[0].capabilities
    assert rows[0].price_in == "$0.7/Mtok"
    assert rows[1].is_new is True and rows[1].price_in == ""


def test_dump_text_contains_models():
    snap = _snapshot()
    text = dump_text(snap, [])
    assert "mistral-large-4-0" in text and "Laatste controle:" in text
    assert "routes_ok" not in text and "laatst bekend beschikbaar" in text


def test_build_rows_route_filter():
    snap = _snapshot()  # large-4-0 op api+catalog+oidc, latest alleen api
    api_rows = build_rows(snap, [], route="api")
    assert {r.model for r in api_rows} == {"mistral-large-4-0", "mistral-large-latest"}
    oidc_rows = build_rows(snap, [], route="oidc")
    assert {r.model for r in oidc_rows} == {"mistral-large-4-0"}
    catalog_rows = build_rows(snap, [], route="catalog")
    assert {r.model for r in catalog_rows} == {"mistral-large-4-0"}
    all_rows = build_rows(snap, [])
    assert len(all_rows) == 2


def test_row_matches_multi_capability_and_semantics():
    from modellen_dashboard.view import row_matches  # noqa: F401
    from modellen_dashboard.view import row_matches as rm
    from modellen_dashboard.view import Row

    row = Row(model="mistral-large-4-0", label="Mistral Large 4", routes="api",
              is_new=False, capabilities="vision, tools, reasoning(low,medium,high)", has_catalog=True,
              price_in_value=0.7)
    # alles aan: vision+tools+reasoning → match
    assert rm(row, "", {"vision", "tools", "reasoning"}) is True
    # subset → match
    assert rm(row, "", {"vision"}) is True
    # missende cap → geen match (AND)
    row_no_tools = Row(model="x", label="x", routes="api", is_new=False, capabilities="vision, reasoning(low)", has_catalog=True)
    assert rm(row_no_tools, "", {"vision", "tools"}) is False
    # tekstfilter combineert met caps
    assert rm(row, "large", {"vision"}) is True
    assert rm(row, "small", {"vision"}) is False
    # zonder catalogus
    assert rm(row, "", set(), without_catalog=True) is False
    row_no_cat = Row(model="y", label="y", routes="api", is_new=False, capabilities="", has_catalog=False)
    assert rm(row_no_cat, "", {"vision"}) is False
    assert rm(row_no_cat, "", set(), without_catalog=True) is True


def test_build_rows_marks_removed_from_previous():
    current = _snapshot()
    previous = _snapshot()
    previous.models["mistral-large-2512"] = ModelInfo(
        id="mistral-large-2512", routes=["api", "oidc"], first_seen="2026-11-01T00:00:00+00:00"
    )
    rows = build_rows(current, [], route="api", previous=previous)
    removed = [r for r in rows if r.removed]
    assert [r.model for r in removed] == ["mistral-large-2512"]
    assert removed[0].is_new is False
    # removed-rijen sorteren áchteraan
    assert rows[-1].removed is True


def test_fmt_event_price_changed_is_leesbaar():
    import json
    from modellen_dashboard.model import HistoryEvent
    ev = HistoryEvent(ts="2026-12-20T13:49:00+01:00", route="prices", event="price_changed", model="m",
                      detail=json.dumps({"old": {"input": 0.7}, "new": {"input": 0.5}}))
    text = fmt_event(ev)
    assert "$0.7 → $0.5" in text and "{" not in text


def test_euro_prices_keep_currency_in_rows_and_events():
    snap = _snapshot()
    snap.models["mistral-large-4-0"].price = {"input": 0.7, "output": 2.1, "currency": "EUR"}
    row = build_rows(snap, [])[0]
    assert row.price_in == "€0.7/Mtok" and row.price_out == "€2.1/Mtok"
    event = HistoryEvent(
        ts="2026-12-20T13:49:00+01:00", route="prices", event="price_changed", model="m",
        detail='{"old":{"input":0.7,"currency":"EUR"},"new":{"input":0.5,"currency":"EUR"}}',
    )
    assert "€0.7 → €0.5" in fmt_event(event)


def test_event_slices_separate_inbox_from_full_history():
    from modellen_dashboard.view import event_slices
    events = [HistoryEvent(ts=f"t{i}", route="api", event="model_new", model=f"m{i}") for i in range(60)]
    inbox, all_events = event_slices(events)
    assert len(inbox) == 50 and len(all_events) == 60
    assert inbox[0].model == "m59" and all_events[0].model == "m59"
    assert event_slices(events, inbox_limit=0)[0] == []


def test_event_slices_sort_full_history_before_limiting():
    from datetime import datetime, timedelta, timezone
    from modellen_dashboard.view import event_slices
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    events = [
        HistoryEvent(ts=(base + timedelta(minutes=i)).isoformat(), route="api", event="model_new", model=f"m{i}")
        for i in range(60)
    ][::-1]  # bestand staat newest-first; een slice vóór sorteren zou m59 missen
    inbox, all_events = event_slices(events)
    assert len(inbox) == 50 and len(all_events) == 60
    assert inbox[0].model == "m59" and all_events[0].model == "m59"
    assert all_events[-1].model == "m0"


def test_event_slices_mixed_legacy_uses_reverse_file_order():
    from datetime import datetime, timedelta, timezone
    from modellen_dashboard.view import event_slices
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    events = [
        HistoryEvent(ts=(base + timedelta(minutes=i)).isoformat(), route="api", event="model_new", model=f"m{i}")
        for i in range(50)
    ]
    events.append(HistoryEvent(ts="legacy", route="api", event="model_new", model="newest-legacy"))
    inbox, all_events = event_slices(events)
    assert inbox[0].model == "newest-legacy"
    assert all_events[0].model == "newest-legacy"
    assert len(inbox) == 50


def test_fmt_event_tolerates_malformed_detail():
    for detail in ("[]", '{"old":5,"new":{"input":1}}', "not-json"):
        event = HistoryEvent(ts="t", route="prices", event="price_changed", model="m", detail=detail)
        assert "m" in fmt_event(event)


def test_fmt_event_never_renders_untrusted_detail():
    import json
    secret = "Bearer fake-secret-token"
    route_event = HistoryEvent(ts="t", route="api", event="route_down", detail=secret)
    assert secret not in fmt_event(route_event)
    price_details = (
        secret,
        json.dumps({"old": {"input": 1, "currency": secret}, "new": {"input": 0.5, "currency": secret}}),
        json.dumps({"old": {"input": secret}, "new": {"input": 0.5}}),
    )
    for detail in price_details:
        event = HistoryEvent(ts="t", route="prices", event="price_changed", model="m", detail=detail)
        text = fmt_event(event)
        assert secret not in text and "{" not in text
        assert "prijsdetails onleesbaar" in text


def test_fmt_event_rejects_invalid_numeric_prices():
    import json
    for value in (None, float("nan"), float("inf"), float("-inf"), 10**1000):
        detail = json.dumps({"old": {"input": 0.7}, "new": {"input": value}})
        event = HistoryEvent(ts="t", route="prices", event="price_changed", model="m", detail=detail)
        assert "prijsdetails onleesbaar" in fmt_event(event)


def test_fmt_event_normaal():
    from modellen_dashboard.model import HistoryEvent
    ev = HistoryEvent(ts="2026-12-20T13:49:00+01:00", route="api", event="model_new", model="x-1")
    assert "model_new" in fmt_event(ev) and "x-1" in fmt_event(ev)
