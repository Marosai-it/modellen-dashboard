from __future__ import annotations

import json

from modellen_dashboard import app as app_module
from modellen_dashboard.lifespan import LifespanRow
from modellen_dashboard.model import HistoryEvent, ModelInfo, Snapshot
from modellen_dashboard.sources import ROUTES
from modellen_dashboard.view import build_model_detail, dump_model_detail, model_initials

TS = "2026-12-20T10:00:00+00:00"
LATER = "2026-12-20T11:00:00+00:00"


def _full_info() -> ModelInfo:
    return ModelInfo(
        id="mistral-large-4-0",
        routes=["catalog", "api", "oidc"],
        first_seen=TS,
        last_seen=TS,
        catalog={
            "label": "Mistral Large 4",
            "description": "Flagship model",
            "publisher": "mistral",
            "max_context_length": 1048576,
            "vision": True,
            "function_calling": True,
            "reasoning": ["low", "high"],
            "recommended": True,
            "catalog_sources": ["credential-fragment"],
        },
        price={"input": 0.7, "output": 2.1, "cached_input": 0.07, "currency": "USD"},
    )


def _snapshot(info: ModelInfo) -> Snapshot:
    return Snapshot(
        ts=TS,
        models={info.id: info},
        routes_ok={route: True for route in ROUTES},
        routes_error={route: "" for route in ROUTES},
        routes_checked=list(ROUTES),
        routes_with_prior_data=[],
    )


def _lifespan(info: ModelInfo) -> LifespanRow:
    return LifespanRow(
        model=info.id,
        status="actief",
        first_seen=TS,
        last_seen=TS,
        appearances=2,
        removals=1,
        flapping=True,
        duration_s=60,
        route_first={"api": TS},
    )


def test_model_detail_formats_identity_capabilities_prices_and_routes():
    info = _full_info()
    lifespan = _lifespan(info)
    events = [
        HistoryEvent(ts=TS, route="api", event="model_new", model=info.id, detail="credential-fragment"),
        HistoryEvent(
            ts=LATER,
            route="prices",
            event="price_changed",
            model=info.id,
            detail=json.dumps({"old": {"input": 1.0}, "new": {"input": 0.7}}),
        ),
    ]

    detail = build_model_detail(info, lifespan, events, _snapshot(info))

    assert detail.model_id == info.id
    assert detail.name == "Mistral Large 4"
    assert detail.initials == "ML"
    assert detail.publisher == "Mistral"
    assert detail.description == "Flagship model"
    assert detail.context == "Context: 1.048.576 tokens"
    assert detail.capabilities == ["Vision: ja", "Tools: ja", "Reasoning: low, high"]
    assert [price.metric for price in detail.prices] == ["input", "output", "cached_input"]
    assert [price.display for price in detail.prices] == ["$0.7/Mtok", "$2.1/Mtok", "$0.07/Mtok"]
    assert [price.value for price in detail.prices] == [0.7, 2.1, 0.07]
    assert all(price.currency == "USD" for price in detail.prices)
    assert [route.route for route in detail.routes] == list(ROUTES)
    assert all(route.present is True for route in detail.routes)
    assert all(route.status is not None and route.status.kind == "success" for route in detail.routes)
    assert detail.status == "actief"
    assert detail.recommended is True
    assert detail.lifespan is lifespan
    assert detail.summary is not None and detail.summary.headline.startswith("Bijgewerkt:")
    assert len(detail.events) == 2
    assert "price_changed" in detail.events[0] and "model_new" in detail.events[1]
    assert "credential-fragment" not in repr(detail)
    assert "catalog_sources" not in repr(detail)
    assert all("{" not in text for text in detail.events)


def test_model_detail_distinguishes_removed_model_from_healthy_route():
    info = _full_info()
    snapshot = _snapshot(info)
    snapshot.models = {}

    detail = build_model_detail(info, None, [], snapshot)

    assert detail.status == "verdwenen"
    api = next(route for route in detail.routes if route.route == "api")
    assert api.present is False
    assert api.status is not None and api.status.kind == "success"
    assert detail.prices[0].display == "$0.7/Mtok"  # laatste bekende prijs blijft zichtbaar


def test_model_detail_missing_metadata_uses_honest_fallbacks():
    info = ModelInfo(id="api-only", routes=["api"], first_seen=TS, last_seen=TS)

    detail = build_model_detail(info, None, [], _snapshot(info))

    assert detail.name == "api-only"
    assert detail.description == "Geen beschrijving beschikbaar."
    assert detail.publisher == "Uitgever onbekend"
    assert detail.context == "Context: niet bekend"
    assert detail.capabilities == ["Vision: niet bekend", "Tools: niet bekend", "Reasoning: niet bekend"]
    assert all(price.display == "Niet bekend" for price in detail.prices)
    assert detail.status == "actief"
    assert detail.events == []
    api = next(route for route in detail.routes if route.route == "api")
    assert api.present is True


def test_model_detail_includes_price_history_and_timeline():
    info = _full_info()
    event = HistoryEvent(
        ts=LATER,
        route="prices",
        event="price_changed",
        model=info.id,
        detail=json.dumps({"old": {"input": 1.0}, "new": {"input": 0.7}}),
    )

    detail = build_model_detail(info, None, [event], _snapshot(info))

    assert [history.metric for history in detail.price_history] == ["input", "output", "cached_input"]
    input_history = detail.price_history[0]
    assert input_history.series[0].current_value == 0.7
    assert input_history.series[0].baseline_value == 1.0
    assert [event.kind for event in detail.timeline] == ["price_down"]
    assert detail.timeline[0].text == "Prijs gedaald"


def test_model_detail_excludes_unknown_event_types():
    info = _full_info()
    event = HistoryEvent(
        ts=LATER,
        route="api",
        event="raw_secret_event",
        model=info.id,
        detail="credential-fragment",
    )

    detail = build_model_detail(info, None, [event], _snapshot(info))

    assert detail.events == []
    assert detail.timeline == []
    assert "credential-fragment" not in repr(detail)
    assert "raw_secret_event" not in repr(detail)


def test_dump_model_detail_contains_history_without_raw_details():
    info = _full_info()
    events = [
        HistoryEvent(ts=TS, route="api", event="model_new", model=info.id, detail="credential-fragment"),
        HistoryEvent(
            ts=LATER,
            route="prices",
            event="price_changed",
            model=info.id,
            detail=json.dumps({"old": {"input": 1.0}, "new": {"input": 0.7}}),
        ),
    ]
    detail = build_model_detail(info, _lifespan(info), events, _snapshot(info))

    text = dump_model_detail(detail)

    assert "Mistral Large 4" in text
    assert "Prijsverloop input" in text
    assert "Tijdlijn:" in text
    assert "Prijs gedaald" in text
    assert "credential-fragment" not in text
    assert "catalog_sources" not in text
    assert "{" not in text


def test_main_dump_model_outputs_detail_and_rejects_missing_model(tmp_path, monkeypatch, capsys):
    info = _full_info()
    monkeypatch.setattr(app_module, "load_state", lambda _state_dir: (_snapshot(info), None, []))

    assert app_module.main(["--state-dir", str(tmp_path), "--dump-model", info.id]) == 0
    output = capsys.readouterr()
    assert "Mistral Large 4" in output.out
    assert "Prijsverloop input" in output.out

    assert app_module.main(["--state-dir", str(tmp_path), "--dump-model", "missing"]) == 1
    error = capsys.readouterr()
    assert "Model niet gevonden" in error.err


def test_model_initials_are_deterministic_and_readable():
    cases = [
        (("Mistral Large 4", ""), "ML"),
        (("Mistral 5 Flash (Preview)", ""), "M5"),
        (("GLM 5.3 (Mistral Hosted)", ""), "G5"),
        (("DeepSeek V4.1 Flash", ""), "DV"),
        (("", "mistral-large-4-0"), "ML"),
        (("Nano", ""), "NA"),
        (("", ""), "?"),
    ]
    for (name, model_id), expected in cases:
        assert model_initials(name, model_id) == expected
        assert model_initials(name, model_id) == expected
