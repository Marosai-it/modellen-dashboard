"""Tests voor de collector — zonder netwerk (sources gemonkeypatched)."""
from __future__ import annotations

import json
from pathlib import Path

from modellen_dashboard import collector, sources
from modellen_dashboard.history import load_history, load_latest


def _fake_catalog() -> dict:
    return {
        "mistral-large-4-0": {
            "label": "Mistral Large 4",
            "max_context_length": 1048576,
            "vision": True,
            "reasoning": ["low", "medium", "high"],
            "recommended": True,
            "aliases": ["mistral-large-4"],
        }
    }


def _write_prices(path: Path) -> None:
    path.write_text(json.dumps({"version": 1, "models": {"mistral-large-4": {"input": 0.7, "output": 2.1}}}), encoding="utf-8")


def test_collect_builds_snapshot_and_history(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "catalog_entries", lambda: _fake_catalog())
    monkeypatch.setattr(sources, "api_models", lambda: (["mistral-large-4-0", "mistral-large-latest"], ""))
    monkeypatch.setattr(sources, "oidc_models", lambda: (["mistral-large-4-0"], ""))
    prices = tmp_path / "prices.json"
    _write_prices(prices)

    snap, events = collector.collect(tmp_path, prices_path=prices, now="2026-12-20T10:00:00+00:00")

    assert snap.routes_ok == {"catalog": True, "api": True, "oidc": True}
    assert set(snap.models) == {"mistral-large-4-0", "mistral-large-latest"}
    large = snap.models["mistral-large-4-0"]
    assert large.routes == ["api", "catalog", "oidc"]
    assert large.catalog["label"] == "Mistral Large 4"
    assert large.price == {"input": 0.7, "output": 2.1}  # via alias mistral-large-4
    assert large.first_seen == "2026-12-20T10:00:00+00:00"
    # eerste run: geen model_new events
    assert events == []
    assert load_latest(tmp_path) is not None


def test_collect_second_run_detects_new_alias(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "catalog_entries", lambda: _fake_catalog())
    monkeypatch.setattr(sources, "api_models", lambda: (["mistral-large-4-0"], ""))
    monkeypatch.setattr(sources, "oidc_models", lambda: (["mistral-large-4-0"], ""))

    collector.collect(tmp_path, now="t1")
    # t2: nieuwe alias via api, oidc-route valt uit
    monkeypatch.setattr(sources, "api_models", lambda: (["mistral-large-4-0", "mistral-large-4-1"], ""))
    monkeypatch.setattr(sources, "oidc_models", lambda: ([], "HTTP 401"))
    snap, events = collector.collect(tmp_path, now="t2")

    new_events = [e for e in events if e.event == "model_new"]
    assert {(e.model, e.route) for e in new_events} == {("mistral-large-4-1", "api")}
    assert any(e.event == "route_down" and e.route == "oidc" for e in events)
    # first_seen van bestaand model wordt behouden
    assert snap.models["mistral-large-4-0"].first_seen == "t1"
    assert any(e.event == "model_new" for e in load_history(tmp_path / "history.json"))


def test_collect_route_failure_is_not_fatal(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "catalog_entries", lambda: ({}))
    monkeypatch.setattr(sources, "api_models", lambda: ([], "API-key ontbreekt"))
    monkeypatch.setattr(sources, "oidc_models", lambda: (["mistral-large-4-0"], ""))
    snap, _ = collector.collect(tmp_path, now="t1")
    assert snap.routes_ok == {"catalog": True, "api": False, "oidc": True}
    assert "API-key ontbreekt" in snap.routes_error["api"]


def test_main_cli_exit_codes(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setattr(sources, "catalog_entries", lambda: (_fake_catalog()))
    monkeypatch.setattr(sources, "api_models", lambda: (["mistral-large-4-0"], ""))
    monkeypatch.setattr(sources, "oidc_models", lambda: (["mistral-large-4-0"], ""))
    rc = collector.main(["--state-dir", str(tmp_path), "--prices", str(tmp_path / "p.json")])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["models"] == 1
    assert collector.main(["--state-dir", str(tmp_path), "--routes", "bogus"]) == 1
