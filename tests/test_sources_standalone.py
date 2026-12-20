"""Tests: de API-route werkt standalone (zonder Vibe/mistral_route), OIDC degradeert gracieus."""
from __future__ import annotations

import json

import pytest

from modellen_dashboard import sources


class _FakeResponse:
    def __init__(self, status: int, payload: dict):
        self.status = status
        self._payload = payload

    def read(self) -> bytes:
        return json.dumps(self._payload).encode()


class _FakeConnection:
    def __init__(self, *args, **kwargs):
        self.requested = None

    def request(self, method, path, headers=None):
        self.requested = (method, path, headers)

    def getresponse(self):
        return _FakeResponse(200, {"data": [{"id": "mistral-large-4-0"}, {"id": "mistral-small-latest"}, {"id": "x"}]})

    def close(self):
        pass


def test_api_models_standalone_met_env_key(monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key-123")
    monkeypatch.delenv("MISTRAL_BUDGET_KEY", raising=False)
    monkeypatch.setattr(sources, "_mistral_route", lambda: None)  # simuleer: geen Vibe
    monkeypatch.setattr(sources.http.client, "HTTPSConnection", _FakeConnection)
    ids, error = sources.api_models()
    assert error == ""
    assert ids == ["mistral-large-4-0", "mistral-small-latest", "x"]


def test_api_models_zonder_key(monkeypatch):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.delenv("MISTRAL_BUDGET_KEY", raising=False)
    ids, error = sources.api_models()
    assert ids == [] and "API-key ontbreekt" in error


def test_oidc_zonder_vibe_degradeert(monkeypatch):
    monkeypatch.setattr(sources, "_mistral_route", lambda: None)
    ids, error = sources.oidc_models()
    assert ids == [] and "niet beschikbaar" in error


def test_catalog_malformed_shape_returns_route_error(tmp_path):
    cache = tmp_path / "catalog.json"
    cache.write_text('{"credential":{"payload":[]}}', encoding="utf-8")
    entries, error = sources.catalog_entries(cache)
    assert entries == {} and "cacheformaat" in error


def test_catalog_rejects_nested_malformed_values(tmp_path):
    for field, value in (("reasoning", True), ("aliases", {}), ("label", {})):
        model = {"id": "m", field: value}
        if field == "reasoning":
            model["parameters"] = {"reasoning": value}
            del model["reasoning"]
        cache = tmp_path / "catalog.json"
        cache.write_text(json.dumps({"credential": {"payload": {"models": [model]}}}), encoding="utf-8")
        entries, error = sources.catalog_entries(cache)
        assert entries == {} and "cacheformaat" in error


def test_model_ids_rejects_invalid_entries_but_allows_genuine_empty():
    for payload in ({"data": [None]}, {"data": [{"id": 123}]}, {"data": [{"name": "missing-id"}]}):
        with pytest.raises(ValueError):
            sources._model_ids(payload)
    assert sources._model_ids({"data": []}) == []


def test_catalog_rejects_malformed_containers_but_allows_genuine_empty(tmp_path):
    cache = tmp_path / "catalog.json"
    for raw in (
        {},
        {"credential": 42},
        {"credential": {}},
        {"credential": {"payload": {}}},
        {"credential": {"payload": {"models": [{"id": 123}]}}},
    ):
        cache.write_text(json.dumps(raw), encoding="utf-8")
        entries, error = sources.catalog_entries(cache)
        assert entries == {} and error

    cache.write_text(json.dumps({"credential": {"payload": {"models": []}}}), encoding="utf-8")
    entries, error = sources.catalog_entries(cache)
    assert entries == {} and error == ""


def test_api_models_http_error(monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key-123")
    monkeypatch.setattr(sources, "_mistral_route", lambda: None)

    class _ErrConn(_FakeConnection):
        def getresponse(self):
            return _FakeResponse(401, {})

    monkeypatch.setattr(sources.http.client, "HTTPSConnection", _ErrConn)
    ids, error = sources.api_models()
    assert ids == [] and "401" in error
