"""Tests voor de collector — zonder netwerk (sources gemonkeypatched)."""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from modellen_dashboard import collector, sources
from modellen_dashboard.history import load_history, load_latest
from modellen_dashboard.model import HistoryEvent, Snapshot


def _fake_catalog() -> tuple[dict, str]:
    return {
        "mistral-large-4-0": {
            "label": "Mistral Large 4",
            "max_context_length": 1048576,
            "vision": True,
            "reasoning": ["low", "medium", "high"],
            "recommended": True,
            "aliases": ["mistral-large-4"],
        }
    }, ""


def _write_prices(path: Path) -> None:
    path.write_text(json.dumps({"version": 1, "models": {"mistral-large-4": {"input": 0.7, "output": 2.1}}}), encoding="utf-8")


def test_collect_builds_snapshot_and_history(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "catalog_entries", lambda: _fake_catalog())
    monkeypatch.setattr(sources, "api_models", lambda: (["mistral-large-4-0", "mistral-large-latest"], ""))
    monkeypatch.setattr(sources, "oidc_models", lambda: (["mistral-large-4-0"], ""))
    prices = tmp_path / "prices.json"
    _write_prices(prices)

    snap, events = collector.collect(tmp_path, prices_path=prices, now="2026-12-20T10:00:00.000000+00:00")

    assert snap.version == 3
    assert snap.routes_ok == {"catalog": True, "api": True, "oidc": True}
    assert snap.routes_checked == ["api", "catalog", "oidc"]
    assert snap.routes_with_prior_data == []
    assert set(snap.models) == {"mistral-large-4-0", "mistral-large-latest"}
    large = snap.models["mistral-large-4-0"]
    assert large.routes == ["api", "catalog", "oidc"]
    # v2: per-route first_seen
    assert large.route_first_seen == {"api": snap.ts, "catalog": snap.ts, "oidc": snap.ts}
    assert large.catalog["label"] == "Mistral Large 4"
    assert large.price == {"input": 0.7, "output": 2.1}  # via alias mistral-large-4
    assert large.first_seen == snap.ts
    assert events == []  # eerste run: geen model_new events
    assert load_latest(tmp_path) is not None


def test_collect_second_run_detects_new_alias_and_route_recovery(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "catalog_entries", lambda: _fake_catalog())
    monkeypatch.setattr(sources, "api_models", lambda: (["mistral-large-4-0"], ""))
    monkeypatch.setattr(sources, "oidc_models", lambda: (["mistral-large-4-0"], ""))

    collector.collect(tmp_path, now="2026-12-20T10:00:00.000000+00:00")
    # t2: nieuwe alias via api; oidc-route valt uit
    monkeypatch.setattr(sources, "api_models", lambda: (["mistral-large-4-0", "mistral-large-4-1"], ""))
    monkeypatch.setattr(sources, "oidc_models", lambda: ([], "HTTP 401"))
    snap, events = collector.collect(tmp_path, now="2026-12-20T10:00:30.000000+00:00")

    by_event = {}
    for e in events:
        by_event.setdefault(e.event, []).append(e)
    # nieuwe alias: alleen model_new op api (oidc is down → geen model_removed storm)
    assert {(e.model, e.route) for e in by_event.get("model_new", [])} == {("mistral-large-4-1", "api")}
    assert not any(e.event == "model_removed" for e in events)  # route-storm onderdrukt
    down = by_event.get("route_down", [])
    assert len(down) == 1 and down[0].route == "oidc" and "HTTP 401" in down[0].detail
    # detectie-venster + prev_ts
    assert snap.prev_ts == "2026-12-20T10:00:00.000000+00:00"
    assert all(e.window == f"{snap.prev_ts}..{snap.ts}" for e in events)
    assert all(e.id for e in events)  # stabiel event-id
    # first_seen keten behouden + per-route first_seen van t1
    assert snap.models["mistral-large-4-0"].first_seen == "2026-12-20T10:00:00.000000+00:00"
    assert snap.models["mistral-large-4-0"].route_first_seen["oidc"] == "2026-12-20T10:00:00.000000+00:00"
    # t3: oidc herstelt → route_up met route_recovery, géén model_new-storm
    monkeypatch.setattr(sources, "oidc_models", lambda: (["mistral-large-4-0", "mistral-large-4-1"], ""))
    snap3, events3 = collector.collect(tmp_path, now="2026-12-20T10:01:00.000000+00:00")
    ups = [e for e in events3 if e.event == "route_up"]
    assert len(ups) == 1 and ups[0].detail == "route_recovery"
    assert not any(e.event == "model_new" and e.route == "oidc" for e in events3)
    assert snap3.models["mistral-large-4-1"].route_first_seen["oidc"] == snap3.ts


def test_collect_change_only_snapshots(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "catalog_entries", lambda: _fake_catalog())
    monkeypatch.setattr(sources, "api_models", lambda: (["mistral-large-4-0"], ""))
    monkeypatch.setattr(sources, "oidc_models", lambda: (["mistral-large-4-0"], ""))

    collector.collect(tmp_path, now="2026-12-20T10:00:00.000000+00:00")
    n1 = len(list((tmp_path / "snapshots").glob("*.json")))
    # zelfde data, andere ts, zelfde dag → geen nieuwe snapshot (change-only, heartbeat gehad)
    collector.collect(tmp_path, now="2026-12-20T10:00:30.000000+00:00")
    n2 = len(list((tmp_path / "snapshots").glob("*.json")))
    assert n1 == 1 and n2 == 1
    # wél change → nieuwe snapshot
    monkeypatch.setattr(sources, "api_models", lambda: (["mistral-large-4-0", "mistral-large-4-1"], ""))
    collector.collect(tmp_path, now="2026-12-20T10:01:00.000000+00:00")
    n3 = len(list((tmp_path / "snapshots").glob("*.json")))
    assert n3 == 2


def test_collect_catalog_error_marks_route_down(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "catalog_entries", lambda: ({}, "ValueError: corrupt cache"))
    monkeypatch.setattr(sources, "api_models", lambda: (["mistral-large-4-0"], ""))
    monkeypatch.setattr(sources, "oidc_models", lambda: (["mistral-large-4-0"], ""))
    snap, events = collector.collect(tmp_path, now="t1")
    assert snap.routes_ok["catalog"] is False
    assert snap.routes_checked == ["api", "catalog", "oidc"]  # inclusief mislukte poging
    assert snap.routes_with_prior_data == []
    assert "corrupt cache" in snap.routes_error["catalog"]
    assert any(e.event == "route_down" and e.route == "catalog" for e in events) is False  # eerste run: geen route-event


def test_collect_route_failure_is_not_fatal(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "catalog_entries", lambda: ({}, ""))
    monkeypatch.setattr(sources, "api_models", lambda: ([], "API-key ontbreekt"))
    monkeypatch.setattr(sources, "oidc_models", lambda: (["mistral-large-4-0"], ""))
    snap, _ = collector.collect(tmp_path, now="t1")
    assert snap.routes_ok == {"catalog": True, "api": False, "oidc": True}
    assert "API-key ontbreekt" in snap.routes_error["api"]


def test_main_cli_exit_codes(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setattr(sources, "catalog_entries", lambda: _fake_catalog())
    monkeypatch.setattr(sources, "api_models", lambda: (["mistral-large-4-0"], ""))
    monkeypatch.setattr(sources, "oidc_models", lambda: (["mistral-large-4-0"], ""))
    rc = collector.main(["--state-dir", str(tmp_path), "--prices", str(tmp_path / "p.json")])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["models"] == 1
    assert collector.main(["--state-dir", str(tmp_path), "--routes", "bogus"]) == 1
    # --quick: alleen api+oidc geüpdatet, geen prijzen; catalogus carry-over uit vorige snapshot
    rc = collector.main(["--state-dir", str(tmp_path), "--quick"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["routes_ok"] == {"api": True, "oidc": True, "catalog": True}  # catalog overgenomen


def test_main_redacts_exception_and_route_details(tmp_path: Path, monkeypatch, capsys):
    secret = "Bearer fake-secret-token"

    def _fail(*_args, **_kwargs):
        raise RuntimeError(secret)

    monkeypatch.setattr(collector, "collect", _fail)
    assert collector.main(["--state-dir", str(tmp_path), "--routes", "api"]) == 1
    raw = capsys.readouterr().out
    assert secret not in raw and json.loads(raw)["error"] == "RuntimeError"

    snapshot = Snapshot(
        ts="t", models={}, routes_ok={"api": False}, routes_error={"api": secret},
    )
    event = HistoryEvent(ts="t", route="api", event="route_down", detail=secret)
    price_event = HistoryEvent(ts="t", route="prices", event="price_changed", model="m", detail=secret)
    monkeypatch.setattr(collector, "collect", lambda *_args, **_kwargs: (snapshot, [event, price_event]))
    assert collector.main(["--state-dir", str(tmp_path), "--routes", "api"]) == 1
    raw = capsys.readouterr().out
    payload = json.loads(raw)
    assert secret not in raw
    assert payload["routes_error"]["api"] == "zie latest.json"
    assert [item["detail"] for item in payload["events"]] == ["", ""]


def test_quick_run_keeps_catalog_models_no_flap(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "catalog_entries", lambda: _fake_catalog())
    monkeypatch.setattr(sources, "api_models", lambda: (["mistral-large-4-0"], ""))
    monkeypatch.setattr(sources, "oidc_models", lambda: (["mistral-large-4-0"], ""))
    collector.collect(tmp_path, prices_path=None, now="2026-12-20T14:00:00.000000+01:00")
    # quick run (alleen api+oidc): catalog-modellen mogen NIET verdwijnen
    snap2, events = collector.collect(tmp_path, routes=("api", "oidc"), prices_path=None, now="2026-12-20T14:00:30.000000+01:00")
    assert "mistral-large-4-0" in snap2.models
    assert snap2.models["mistral-large-4-0"].catalog is not None  # meegenomen uit vorige
    assert snap2.routes_ok.get("catalog") is True
    assert snap2.routes_checked == ["api", "oidc"]
    assert snap2.routes_with_prior_data == ["catalog"]
    assert not any(e.event in ("model_removed", "model_new") for e in events)


def test_price_none_to_value_is_no_event(tmp_path: Path):
    from modellen_dashboard.history import diff
    from modellen_dashboard.model import ModelInfo, Snapshot
    old = Snapshot(ts="t1", models={"m": ModelInfo(id="m", routes=["api"], price=None)})
    new = Snapshot(ts="t2", models={"m": ModelInfo(id="m", routes=["api"], price={"input": 1.0})})
    assert [e for e in diff(old, new) if e.event == "price_changed"] == []


def test_successful_poll_removes_disappeared_model(tmp_path: Path, monkeypatch):
    ids = ["m"]
    monkeypatch.setattr(sources, "api_models", lambda: (ids, ""))
    collector.collect(tmp_path, routes=("api",), prices_path=None, now="t1")
    ids.clear()
    snap, events = collector.collect(tmp_path, routes=("api",), prices_path=None, now="t2")
    assert snap.models == {}
    assert snap.routes_checked == ["api"]
    assert snap.routes_with_prior_data == []
    assert [(e.event, e.route, e.model) for e in events] == [("model_removed", "api", "m")]


def test_attempted_status_only_route_overwrites_prior_status(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "api_models", lambda: ([], ""))
    collector.collect(tmp_path, routes=("api",), prices_path=None, now="t1")
    monkeypatch.setattr(sources, "api_models", lambda: ([], "api down"))

    snap, _ = collector.collect(tmp_path, routes=("api",), prices_path=None, now="t2")

    assert snap.models == {}
    assert snap.routes_ok == {"api": False}
    assert snap.routes_checked == ["api"]
    assert snap.routes_with_prior_data == []


def test_unrequested_status_only_route_is_carried_prior_data(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "api_models", lambda: ([], ""))
    collector.collect(tmp_path, routes=("api",), prices_path=None, now="t1")

    snap, _ = collector.collect(tmp_path, routes=(), prices_path=None, now="t2")

    assert snap.models == {}
    assert snap.routes_ok == {"api": True}
    assert snap.routes_checked == []
    assert snap.routes_with_prior_data == ["api"]


def test_route_removal_keeps_model_on_other_route(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "api_models", lambda: (["m"], ""))
    monkeypatch.setattr(sources, "oidc_models", lambda: (["m"], ""))
    collector.collect(tmp_path, routes=("api", "oidc"), prices_path=None, now="t1")
    monkeypatch.setattr(sources, "api_models", lambda: ([], ""))
    snap, events = collector.collect(tmp_path, routes=("api", "oidc"), prices_path=None, now="t2")
    assert snap.models["m"].routes == ["oidc"]
    assert [(e.event, e.route) for e in events] == [("model_removed", "api")]


def test_failed_route_preserves_models_and_catalog_metadata(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "catalog_entries", lambda: _fake_catalog())
    monkeypatch.setattr(sources, "api_models", lambda: (["mistral-large-4-0"], ""))
    routes = ("catalog", "api")
    first, _ = collector.collect(tmp_path, routes=routes, prices_path=None, now="t1")
    monkeypatch.setattr(sources, "catalog_entries", lambda: ({}, "corrupt cache"))
    snap, events = collector.collect(tmp_path, routes=routes, prices_path=None, now="t2")
    info = snap.models["mistral-large-4-0"]
    assert info.routes == ["api", "catalog"]
    assert info.catalog == first.models["mistral-large-4-0"].catalog
    assert snap.routes_ok["catalog"] is False
    assert snap.routes_checked == ["api", "catalog"]
    assert snap.routes_with_prior_data == ["catalog"]
    assert not any(e.event == "model_removed" for e in events)


def test_collect_lock_serializes_writers(tmp_path: Path, monkeypatch):
    active = 0
    max_active = 0
    guard = threading.Lock()

    def fake_collect(*_args):
        nonlocal active, max_active
        with guard:
            active += 1
            max_active = max(max_active, active)
        time.sleep(0.05)
        with guard:
            active -= 1
        return Snapshot(ts="t", models={}), []

    monkeypatch.setattr(collector, "_collect_unlocked", fake_collect)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: collector.collect(tmp_path), range(2)))
    assert max_active == 1
    assert (tmp_path / ".collect.lock").stat().st_mode & 0o777 == 0o600


def test_concurrent_collects_preserve_both_route_events(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "api_models", lambda: (["a"], ""))
    monkeypatch.setattr(sources, "oidc_models", lambda: (["b"], ""))
    collector.collect(tmp_path, routes=(), prices_path=None, now="2026-01-01T00:00:00+00:00")
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda route: collector.collect(tmp_path, routes=(route,), prices_path=None), ("api", "oidc")))
    events = load_history(tmp_path / "history.json")
    assert {(e.route, e.model) for e in events if e.event == "model_new"} == {("api", "a"), ("oidc", "b")}
    assert set(load_latest(tmp_path).models) == {"a", "b"}


def test_collect_refuses_to_overwrite_corrupt_latest(tmp_path: Path, monkeypatch):
    latest = tmp_path / "latest.json"
    latest.write_text("[]", encoding="utf-8")
    before = latest.read_text(encoding="utf-8")
    monkeypatch.setattr(sources, "api_models", lambda: (["new"], ""))
    with pytest.raises(ValueError, match="latest.json"):
        collector.collect(tmp_path, routes=("api",), prices_path=None, now="2026-01-01T00:00:00+00:00")
    assert latest.read_text(encoding="utf-8") == before
    assert not (tmp_path / "history.json").exists()


def test_corrupt_history_does_not_advance_latest_or_lose_next_event(tmp_path: Path, monkeypatch):
    ids = ["m1"]
    monkeypatch.setattr(sources, "api_models", lambda: (ids, ""))
    collector.collect(tmp_path, routes=("api",), prices_path=None, now="2026-01-01T00:00:00+00:00")
    latest = tmp_path / "latest.json"
    before = latest.read_text(encoding="utf-8")
    snapshot_count = len(list((tmp_path / "snapshots").glob("*.json")))
    history_path = tmp_path / "history.json"
    history_path.write_text("[]", encoding="utf-8")
    ids.append("m2")

    with pytest.raises(ValueError, match="corrupt history.json"):
        collector.collect(tmp_path, routes=("api",), prices_path=None, now="2026-01-01T00:01:00+00:00")
    assert latest.read_text(encoding="utf-8") == before
    assert len(list((tmp_path / "snapshots").glob("*.json"))) == snapshot_count

    history_path.write_text('{"version":2,"events":[]}', encoding="utf-8")
    _snap, events = collector.collect(tmp_path, routes=("api",), prices_path=None, now="2026-01-01T00:02:00+00:00")
    assert any(e.event == "model_new" and e.model == "m2" for e in events)


def test_main_total_route_failure_exits_1_but_partial_failure_exits_0(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setattr(sources, "api_models", lambda: ([], "api down"))
    monkeypatch.setattr(sources, "oidc_models", lambda: (["m"], ""))
    assert collector.main(["--state-dir", str(tmp_path), "--quick"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    monkeypatch.setattr(sources, "oidc_models", lambda: ([], "oidc down"))
    assert collector.main(["--state-dir", str(tmp_path), "--quick"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False and out["routes_ok"] == {"api": False, "oidc": False}
