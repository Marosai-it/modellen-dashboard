"""Pure tests voor de goedgekeurde snapshot- en operatiestatussen."""
from __future__ import annotations

from modellen_dashboard.model import ModelInfo, Snapshot
from modellen_dashboard.sources import ROUTES
from modellen_dashboard.view import (
    build_snapshot_summary,
    collector_failure_message,
    dump_text,
)

TS = "2026-12-20T10:00:00+00:00"


def _model(route: str = "api", mid: str = "m") -> ModelInfo:
    return ModelInfo(id=mid, routes=[route], first_seen=TS, last_seen=TS)


def _snapshot(
    *,
    checked=None,
    prior=None,
    models=None,
    routes_ok=None,
    routes_error=None,
    ts: str = TS,
) -> Snapshot:
    return Snapshot(
        ts=ts,
        models=models or {},
        routes_ok=routes_ok or {},
        routes_error=routes_error or {},
        routes_checked=checked,
        routes_with_prior_data=prior,
    )


def _healthy(**kwargs) -> Snapshot:
    options = {
        "checked": list(ROUTES),
        "prior": [],
        "models": {"m": _model()},
        "routes_ok": {route: True for route in ROUTES},
        "routes_error": {},
    }
    options.update(kwargs)
    return _snapshot(**options)


def test_full_fresh_summary_is_plain_and_singular():
    summary = build_snapshot_summary(_healthy())
    assert summary is not None
    assert summary.headline.startswith("Bijgewerkt:")
    assert "1 model" in summary.headline and "1 modellen" not in summary.headline
    assert summary.has_displayable_data is True
    assert [status.kind for status in summary.routes] == ["success", "success", "success"]
    assert all("beschikbaar" in status.label for status in summary.routes)
    assert "2026" in summary.timestamp_detail
    for text in (summary.headline, summary.detail, *(status.label for status in summary.routes)):
        assert "routes_ok" not in text and "True" not in text and "{" not in text


def test_full_fresh_summary_accepts_collectors_empty_error_strings():
    snapshot = _healthy(routes_error={route: "" for route in ROUTES})
    summary = build_snapshot_summary(snapshot)
    assert summary is not None
    assert summary.headline.startswith("Bijgewerkt:")


def test_full_fresh_empty_snapshot_has_zero_models_copy():
    summary = build_snapshot_summary(_healthy(models={}))
    assert summary is not None
    assert "0 modellen" in summary.headline
    assert summary.detail == "Geen modellen gevonden in de laatste momentopname."


def test_partial_and_legacy_summaries_do_not_claim_full_refresh():
    partial = build_snapshot_summary(_healthy(checked=["api"], prior=[]))
    assert partial is not None
    assert partial.headline.startswith("Laatste controle:")
    assert partial.detail == "Er zijn geen eerdere routegegevens meegedragen in deze momentopname."
    routes = {status.route: status for status in partial.routes}
    assert routes["api"].kind == "success"
    assert routes["catalog"].kind == "unknown"
    assert routes["catalog"].label == "Catalogus: niet gecontroleerd"

    legacy = build_snapshot_summary(_healthy(checked=None, prior=None, models={}))
    assert legacy is not None
    assert legacy.headline.startswith("Laatste controle:")
    assert legacy.detail == "Gegevens kunnen ontbreken of ouder zijn."
    assert legacy.has_displayable_data is None
    assert all(status.kind == "carried_success" for status in legacy.routes)


def test_first_failed_collect_uses_no_data_copy():
    snapshot = _snapshot(
        checked=list(ROUTES),
        prior=[],
        models={},
        routes_ok={route: False for route in ROUTES},
        routes_error={route: "down" for route in ROUTES},
    )
    summary = build_snapshot_summary(snapshot)
    assert summary is not None
    assert summary.headline.startswith("Laatste controle:")
    assert summary.detail == "Er zijn geen eerdere routegegevens meegedragen in deze momentopname."
    assert summary.has_displayable_data is False
    assert all(status.kind == "error" for status in summary.routes)
    assert all("Er zijn geen gegevens voor deze route in deze momentopname" in status.detail for status in summary.routes)
    message = collector_failure_message(1, summary.has_displayable_data)
    assert "Er zijn geen weergavegegevens in deze momentopname" in message
    assert "De beschikbare gegevens blijven zichtbaar" not in message


def test_failed_route_with_carried_models_marks_staleness():
    snapshot = _snapshot(
        checked=["api"],
        prior=["api"],
        models={"m": _model()},
        routes_ok={"api": False},
        routes_error={"api": "down"},
    )
    summary = build_snapshot_summary(snapshot)
    assert summary is not None
    assert summary.detail == "Sommige gegevens kunnen ouder zijn."
    assert summary.has_displayable_data is True
    api = next(status for status in summary.routes if status.route == "api")
    assert api.kind == "error"
    assert "Bestaande gegevens blijven zichtbaar" in api.detail
    assert "De beschikbare gegevens blijven zichtbaar" in collector_failure_message(2, True)


def test_unrequested_status_only_route_can_be_carried():
    snapshot = _snapshot(
        checked=["oidc"],
        prior=["api"],
        models={},
        routes_ok={"api": True, "oidc": True},
        routes_error={},
    )
    summary = build_snapshot_summary(snapshot)
    assert summary is not None
    api = next(status for status in summary.routes if status.route == "api")
    assert api.kind == "carried_success"
    assert api.label == "API: laatst bekend beschikbaar"
    assert summary.has_displayable_data is True


def test_busy_route_uses_conditional_copy():
    summary = build_snapshot_summary(_healthy(), busy_routes=["api"])
    assert summary is not None
    api = next(status for status in summary.routes if status.route == "api")
    catalog = next(status for status in summary.routes if status.route == "catalog")
    assert api.kind == "busy"
    assert api.label == "API: controleren…"
    assert "als die er zijn" in api.detail
    assert catalog.kind == "success"


def test_invalid_timestamp_is_safe():
    summary = build_snapshot_summary(_snapshot(ts="not-a-time"))
    assert summary is not None
    assert "onbekende tijd" in summary.headline
    assert summary.timestamp_detail == "onbekende tijd"
    assert summary.detail == "Gegevens kunnen ontbreken of ouder zijn."


def test_collector_failure_message_tri_state():
    assert "beschikbare gegevens blijven zichtbaar" in collector_failure_message(1, True)
    assert "geen weergavegegevens in deze momentopname" in collector_failure_message(1, False)
    assert "kunnen ontbreken of ouder zijn" in collector_failure_message(1, None)


def test_dump_text_uses_summary_instead_of_raw_dictionary():
    text = dump_text(_healthy(), [])
    assert "Bijgewerkt:" in text
    assert "API: beschikbaar" in text
    assert "routes_ok" not in text
    assert "{'api'" not in text
