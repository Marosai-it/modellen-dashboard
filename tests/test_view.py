"""Tests voor de pure view-logica (headless, geen GTK)."""
from __future__ import annotations

from modellen_dashboard.model import HistoryEvent, ModelInfo, Snapshot
from modellen_dashboard.view import build_rows, dump_text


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
    assert "mistral-large-4-0" in text and "Snapshot 2026-12-20T10:00:00" in text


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
