"""Tests voor snapshot-diff → history-events."""
from __future__ import annotations

from pathlib import Path

from modellen_dashboard.history import append_events, diff, load_history, load_latest, save_snapshot
from modellen_dashboard.model import HistoryEvent, ModelInfo, Snapshot


def _snap(
    ts: str,
    models: dict[str, ModelInfo],
    routes_ok: dict[str, bool] | None = None,
    routes_error: dict[str, str] | None = None,
) -> Snapshot:
    return Snapshot(ts=ts, models=models, routes_ok=routes_ok or {"api": True}, routes_error=routes_error or {})


def test_diff_new_and_removed_models():
    old = _snap("2026-12-20T10:00:00+00:00", {"mistral-large-4-0": ModelInfo(id="mistral-large-4-0", routes=["api"])})
    new = _snap(
        "2026-12-20T10:05:00+00:00",
        {
            "mistral-large-4-0": ModelInfo(id="mistral-large-4-0", routes=["api"]),
            "mistral-large-4-1": ModelInfo(id="mistral-large-4-1", routes=["api", "oidc"]),
        },
    )
    events = diff(old, new)
    assert {(e.event, e.model, e.route) for e in events} == {
        ("model_new", "mistral-large-4-1", "api"),
        ("model_new", "mistral-large-4-1", "oidc"),
    }


def test_diff_removed_model():
    old = _snap("t1", {"x-old": ModelInfo(id="x-old", routes=["oidc"])})
    new = _snap("t2", {})
    events = diff(old, new)
    assert [(e.event, e.model) for e in events] == [("model_removed", "x-old")]


def test_diff_route_down_up():
    old = _snap("t1", {}, routes_ok={"api": True})
    new = _snap("t2", {}, routes_ok={"api": False}, routes_error={"api": "HTTP 401"})
    events = diff(old, new)
    assert [(e.event, e.detail) for e in events] == [("route_down", "HTTP 401")]
    back = _snap("t3", {}, routes_ok={"api": True})
    assert [e.event for e in diff(new, back)] == ["route_up"]


def test_diff_price_changed():
    old = _snap("t1", {"m": ModelInfo(id="m", routes=["api"], price={"input": 1.0})})
    new = _snap("t2", {"m": ModelInfo(id="m", routes=["api"], price={"input": 0.5})})
    events = diff(old, new)
    assert [e.event for e in events] == ["price_changed"]
    assert events[0].model == "m"


def test_first_snapshot_has_no_model_events():
    new = _snap("t1", {"a": ModelInfo(id="a", routes=["api"])})
    assert diff(None, new) == []


def test_save_and_load_snapshot_roundtrip(tmp_path: Path):
    snap = _snap("2026-12-20T10:00:00+00:00", {"m": ModelInfo(id="m", routes=["api", "oidc"], first_seen="x")})
    save_snapshot(tmp_path, snap)
    loaded = load_latest(tmp_path)
    assert loaded is not None and loaded.models["m"].routes == ["api", "oidc"]
    assert (tmp_path / "snapshots").is_dir()


def test_append_events_trims_and_persists(tmp_path: Path):
    path = tmp_path / "history.json"
    events = [HistoryEvent(ts="t", route="api", event="model_new", model=f"m{i}") for i in range(5)]
    assert append_events(path, events, max_events=3) == 3
    loaded = load_history(path)
    assert [e.model for e in loaded] == ["m2", "m3", "m4"]


def test_load_previous_returns_second_newest(tmp_path: Path):
    from modellen_dashboard.history import load_previous  # noqa: F401
    assert load_previous(tmp_path) is None  # geen snapshots
    save_snapshot(tmp_path, _snap("2026-12-20T10:00:00+00:00", {}))
    assert load_previous(tmp_path) is None  # nog maar één
    save_snapshot(tmp_path, _snap("2026-12-20T10:05:00+00:00", {}))
    prev = load_previous(tmp_path)
    assert prev is not None and prev.ts == "2026-12-20T10:00:00+00:00"
