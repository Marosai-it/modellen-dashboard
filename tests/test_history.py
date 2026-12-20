"""Tests voor snapshot-diff → history-events + state lezen/schrijven."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from modellen_dashboard.history import (
    ARCHIVE_NAME,
    append_events,
    diff,
    load_history,
    load_latest,
    load_previous,
    save_snapshot,
)
from modellen_dashboard.model import HistoryEvent, ModelInfo, Snapshot, event_id


def _snap(
    ts: str,
    models: dict[str, ModelInfo],
    routes_ok: dict[str, bool] | None = None,
    routes_error: dict[str, str] | None = None,
) -> Snapshot:
    return Snapshot(ts=ts, models=models, routes_ok=routes_ok or {"api": True}, routes_error=routes_error or {})


def test_diff_new_and_removed_models():
    old = _snap("t1", {"mistral-large-4-0": ModelInfo(id="mistral-large-4-0", routes=["api"])})
    new = _snap(
        "t2",
        {
            "mistral-large-4-0": ModelInfo(id="mistral-large-4-0", routes=["api"]),
            "mistral-large-4-1": ModelInfo(id="mistral-large-4-1", routes=["api", "oidc"]),
        },
        routes_ok={"api": True, "oidc": True},
    )
    events = diff(old, new)
    assert {(e.event, e.model, e.route) for e in events} == {
        ("model_new", "mistral-large-4-1", "api"),
        ("model_new", "mistral-large-4-1", "oidc"),
    }
    assert all(e.window == "t1..t2" for e in events)
    assert all(e.id for e in events)


def test_diff_removed_model():
    old = _snap("t1", {"x-old": ModelInfo(id="x-old", routes=["oidc"])}, routes_ok={"oidc": True})
    new = _snap("t2", {}, routes_ok={"oidc": True})
    events = diff(old, new)
    assert [(e.event, e.model) for e in events] == [("model_removed", "x-old")]


def test_diff_route_down_up_and_recovery():
    old = _snap("t1", {}, routes_ok={"api": True})
    new = _snap("t2", {}, routes_ok={"api": False}, routes_error={"api": "HTTP 401"})
    events = diff(old, new)
    assert [(e.event, e.detail) for e in events] == [("route_down", "HTTP 401")]
    back = _snap("t3", {}, routes_ok={"api": True})
    events = diff(new, back)
    assert [e.event for e in events] == ["route_up"]
    assert events[0].detail == "route_recovery"  # herstel na outage


def test_diff_suppresses_model_events_for_down_routes():
    # route api was ok in t1, down in t2 → géén model_removed storm
    old = _snap("t1", {"m": ModelInfo(id="m", routes=["api"])}, routes_ok={"api": True})
    new = _snap("t2", {}, routes_ok={"api": False}, routes_error={"api": "down"})
    events = diff(old, new)
    assert [e.event for e in events] == ["route_down"]
    # en andersom: route up in t2 → geen model_new storm
    back = _snap("t3", {"m": ModelInfo(id="m", routes=["api"])}, routes_ok={"api": True})
    events = diff(new, back)
    assert [e.event for e in events] == ["route_up"]


def test_diff_price_changed_structured_detail():
    old = _snap("t1", {"m": ModelInfo(id="m", routes=["api"], price={"input": 1.0})})
    new = _snap("t2", {"m": ModelInfo(id="m", routes=["api"], price={"input": 0.5})})
    events = diff(old, new)
    assert [e.event for e in events] == ["price_changed"]
    detail = json.loads(events[0].detail)
    assert detail == {"old": {"input": 1.0}, "new": {"input": 0.5}}


def test_price_detail_whitelists_fields_and_rejects_invalid_values():
    secret = "fake-secret-marker"
    old = _snap("t1", {"m": ModelInfo(id="m", routes=["api"], price={"input": 1.0, "source": secret})})
    new = _snap("t2", {"m": ModelInfo(id="m", routes=["api"], price={"input": 0.5, "extra": secret})})
    events = diff(old, new)
    assert [event.event for event in events] == ["price_changed"]
    assert json.loads(events[0].detail) == {"old": {"input": 1.0}, "new": {"input": 0.5}}
    assert secret not in events[0].detail

    invalid_prices = (
        {"input": secret},
        {"input": float("nan")},
        {"input": float("inf")},
        {"input": 10**1000},
        {"input": True},
        {"input": 0.5, "currency": secret},
    )
    for price in invalid_prices:
        old = _snap("t3", {"m": ModelInfo(id="m", routes=["api"], price={"input": 2.0})})
        new = _snap("t4", {"m": ModelInfo(id="m", routes=["api"], price=price)})
        assert not [event for event in diff(old, new) if event.event == "price_changed"]


def test_diff_ignores_price_refresh_metadata():
    old = _snap("t1", {"m": ModelInfo(id="m", routes=["api"], price={"input": 1.0, "output": 2.0, "currency": "USD", "updated": "t1", "source": "a"})})
    new = _snap("t2", {"m": ModelInfo(id="m", routes=["api"], price={"input": 1.0, "output": 2.0, "currency": "USD", "updated": "t2", "source": "b"})})
    assert [e for e in diff(old, new) if e.event == "price_changed"] == []


def test_price_diff_normalizes_currency_and_ignores_none_to_value():
    old = _snap("t1", {"m": ModelInfo(id="m", routes=["api"], price={"input": None, "output": 1.0})})
    new = _snap("t2", {"m": ModelInfo(id="m", routes=["api"], price={"input": 2.0, "output": 1.0, "currency": "USD"})})
    assert [e for e in diff(old, new) if e.event == "price_changed"] == []

    old = _snap("t3", {"m": ModelInfo(id="m", routes=["api"], price={"input": 1.0})})
    new = _snap("t4", {"m": ModelInfo(id="m", routes=["api"], price={"input": None})})
    assert [e.event for e in diff(old, new) if e.event == "price_changed"] == ["price_changed"]


def test_first_snapshot_has_no_model_events():
    new = _snap("t1", {"a": ModelInfo(id="a", routes=["api"])})
    assert diff(None, new) == []


def test_event_id_stable_and_distinct():
    a = HistoryEvent(ts="t", route="api", event="model_new", model="m")
    b = HistoryEvent(ts="t", route="api", event="model_new", model="m")
    c = HistoryEvent(ts="t2", route="api", event="model_new", model="m")
    assert a.id == b.id == event_id("t", "api", "model_new", "m")
    assert a.id != c.id


@pytest.mark.parametrize("version", [1, 2])
def test_snapshot_legacy_versions_migrate_to_v3(tmp_path: Path, version: int):
    legacy = {
        "version": version,
        "ts": "2026-12-20T10:00:00+00:00",
        "models": {"m": {"id": "m", "routes": ["api"], "first_seen": "x", "last_seen": "y", "catalog": None, "price": None}},
        "routes_ok": {"api": True},
        "routes_error": {},
    }
    path = tmp_path / "latest.json"
    path.write_text(json.dumps(legacy))
    snap = load_latest(tmp_path)
    assert snap is not None and snap.version == 3
    assert snap.prev_ts == ""
    assert snap.models["m"].route_first_seen == {}
    assert snap.routes_checked is None
    assert snap.routes_with_prior_data is None


def test_save_and_load_snapshot_roundtrip(tmp_path: Path):
    snap = _snap("2026-12-20T10:00:00.000000+00:00", {"m": ModelInfo(id="m", routes=["api", "oidc"], first_seen="x")})
    snap.routes_checked = ["oidc", "api"]
    snap.routes_with_prior_data = ["oidc", "api"]
    save_snapshot(tmp_path, snap)
    loaded = load_latest(tmp_path)
    assert loaded is not None and loaded.models["m"].routes == ["api", "oidc"]
    assert loaded.version == 3
    assert loaded.routes_checked == ["api", "oidc"]
    assert loaded.routes_with_prior_data == ["api", "oidc"]
    raw = json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))
    assert raw["routes_checked"] == ["api", "oidc"]
    assert raw["routes_with_prior_data"] == ["api", "oidc"]
    assert (tmp_path / "snapshots").is_dir()
    # change-only: write_file=False → geen nieuw bestand
    snap2 = _snap("2026-12-20T10:00:30.000000+00:00", {"m": ModelInfo(id="m", routes=["api"])})
    assert save_snapshot(tmp_path, snap2, write_file=False) is None
    assert len(list((tmp_path / "snapshots").glob("*.json"))) == 1
    assert load_latest(tmp_path).ts == snap2.ts  # latest.json wel bijgewerkt
    raw = json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))
    assert raw["routes_checked"] is None and raw["routes_with_prior_data"] is None


@pytest.mark.parametrize("field", ["routes_checked", "routes_with_prior_data"])
@pytest.mark.parametrize("value", ["api", ["api", 1], 42])
def test_snapshot_v3_validates_route_tracking_lists(field: str, value):
    with pytest.raises(ValueError, match=field):
        Snapshot.from_dict({"version": 3, field: value})


def test_load_previous_returns_second_newest(tmp_path: Path):
    assert load_previous(tmp_path) is None
    save_snapshot(tmp_path, _snap("2026-12-20T10:00:00.000000+00:00", {}))
    assert load_previous(tmp_path) is None
    save_snapshot(tmp_path, _snap("2026-12-20T10:05:00.000000+00:00", {}))
    prev = load_previous(tmp_path)
    assert prev is not None and prev.ts == "2026-12-20T10:00:00.000000+00:00"


def test_load_previous_with_change_only_latest(tmp_path: Path):
    save_snapshot(tmp_path, _snap("2026-12-20T10:00:00+00:00", {}))
    save_snapshot(tmp_path, _snap("2026-12-20T10:05:00+00:00", {}))
    save_snapshot(tmp_path, _snap("2026-12-20T10:10:00+00:00", {}), write_file=False)
    prev = load_previous(tmp_path)
    assert prev is not None and prev.ts == "2026-12-20T10:05:00+00:00"


def test_load_rejects_wrong_json_shapes(tmp_path: Path):
    latest = tmp_path / "latest.json"
    for raw in ([], {"version": 2, "models": []}, {"version": 2, "models": {"m": []}}):
        latest.write_text(json.dumps(raw), encoding="utf-8")
        assert load_latest(tmp_path) is None
    history = tmp_path / "history.json"
    for raw in ([], {"events": {}}, {"events": [[]]}):
        history.write_text(json.dumps(raw), encoding="utf-8")
        assert load_history(history) == []


def test_history_preserves_valid_entries_and_refuses_corrupt_overwrite(tmp_path: Path):
    path = tmp_path / "history.json"
    keep = HistoryEvent(ts="t1", route="api", event="model_new", model="keep")
    path.write_text(json.dumps({"version": 2, "events": [keep.to_dict(), 42]}), encoding="utf-8")
    assert [e.id for e in load_history(path)] == [keep.id]

    new = HistoryEvent(ts="t2", route="api", event="model_new", model="new")
    append_events(path, [new])
    assert {e.model for e in load_history(path)} == {"keep", "new"}

    for raw in ([], {"events": [42]}):
        path.write_text(json.dumps(raw), encoding="utf-8")
        before = path.read_text(encoding="utf-8")
        with pytest.raises(ValueError, match="corrupt"):
            append_events(path, [new])
        assert path.read_text(encoding="utf-8") == before

    path.write_text('{"version":2,"events":[]}', encoding="utf-8")
    append_events(path, [new])
    assert [e.model for e in load_history(path)] == ["new"]


def test_latest_skips_bad_model_and_validates_route_value_types(tmp_path: Path):
    latest = tmp_path / "latest.json"
    raw = {
        "version": 2,
        "models": {
            "good": {"id": "good", "routes": ["api"]},
            "bad": {"id": "bad", "routes": "api"},
        },
        "routes_ok": {"api": True},
        "routes_error": {},
    }
    latest.write_text(json.dumps(raw), encoding="utf-8")
    snap = load_latest(tmp_path)
    assert snap is not None and set(snap.models) == {"good"}

    for field, value in (("routes_ok", {"api": "yes"}), ("routes_error", {"api": 123})):
        raw["models"] = {}
        raw[field] = value
        latest.write_text(json.dumps(raw), encoding="utf-8")
        assert load_latest(tmp_path) is None


def test_latest_skips_nested_malformed_model_values(tmp_path: Path):
    latest = tmp_path / "latest.json"
    for field, value in (("catalog", {"reasoning": True}), ("price", {"input": {"bad": "shape"}})):
        raw = {
            "version": 2,
            "models": {
                "good": {"id": "good", "routes": ["api"]},
                "bad": {"id": "bad", "routes": ["api"], field: value},
            },
            "routes_ok": {"api": True},
            "routes_error": {},
        }
        latest.write_text(json.dumps(raw), encoding="utf-8")
        snap = load_latest(tmp_path)
        assert snap is not None and set(snap.models) == {"good"}


def test_snapshot_retention_and_private_permissions(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("modellen_dashboard.history.MAX_SNAPSHOTS", 2)
    state = tmp_path / "state"
    state.mkdir()
    state.chmod(0o755)
    for ts in ("2026-12-20T10:00:00+00:00", "2026-12-20T10:05:00+00:00", "2026-12-20T10:10:00+00:00"):
        save_snapshot(state, _snap(ts, {}))
    files = list((state / "snapshots").glob("*.json"))
    assert len(files) == 2
    assert load_latest(state).ts == "2026-12-20T10:10:00+00:00"
    assert load_previous(state).ts == "2026-12-20T10:05:00+00:00"
    assert state.stat().st_mode & 0o777 == 0o700
    assert (state / "snapshots").stat().st_mode & 0o777 == 0o700
    assert (state / "latest.json").stat().st_mode & 0o777 == 0o600
    append_events(state / "history.json", [HistoryEvent(ts="t", route="api", event="model_new", model="m")])
    assert (state / "history.json").stat().st_mode & 0o777 == 0o600


def test_append_events_dedups_and_archives(tmp_path: Path):
    path = tmp_path / "history.json"
    e1 = HistoryEvent(ts="t1", route="api", event="model_new", model="m1")
    e1_dup = HistoryEvent(ts="t1", route="api", event="model_new", model="m1")
    assert append_events(path, [e1, e1_dup]) == 1  # dedup op id
    many = [HistoryEvent(ts=f"x{i}", route="api", event="model_new", model=f"m{i}") for i in range(5)]
    total = append_events(path, many, max_events=3)
    assert total == 3
    loaded = load_history(path)
    assert len(loaded) == 3  # laatste 3
    # archief bevat de geroteerde events
    archive = tmp_path / ARCHIVE_NAME
    assert archive.exists()
    archived = [json.loads(line) for line in archive.read_text().splitlines()]
    assert all("id" in a for a in archived)
    assert len(archived) == 6 - 3
