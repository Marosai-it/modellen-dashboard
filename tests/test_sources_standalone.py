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


class _RecConnection(_FakeConnection):
    """Registreert de laatste connectie zodat tests de Authorization-header kunnen asserten."""

    last = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _RecConnection.last = self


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


def test_api_models_verkiest_api_key_boven_budget_key(monkeypatch):
    """WO-6.51: bij beide keys wint MISTRAL_API_KEY; de budget-key is fallback."""
    monkeypatch.setenv("MISTRAL_API_KEY", "api-key-123")
    monkeypatch.setenv("MISTRAL_BUDGET_KEY", "budget-key-456")
    monkeypatch.setattr(sources, "_mistral_route", lambda: None)
    monkeypatch.setattr(sources.http.client, "HTTPSConnection", _RecConnection)
    _ids, error = sources.api_models()
    assert error == ""
    assert _RecConnection.last.requested[2]["Authorization"] == "Bearer api-key-123"


def test_api_models_budget_key_als_fallback(monkeypatch):
    """WO-6.51: zonder MISTRAL_API_KEY wordt de budget-key gebruikt."""
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.setenv("MISTRAL_BUDGET_KEY", "budget-key-456")
    monkeypatch.setattr(sources, "_mistral_route", lambda: None)
    monkeypatch.setattr(sources.http.client, "HTTPSConnection", _RecConnection)
    _ids, error = sources.api_models()
    assert error == ""
    assert _RecConnection.last.requested[2]["Authorization"] == "Bearer budget-key-456"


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


def test_unexpected_route_exceptions_return_type_only(monkeypatch):
    secret = "Bearer fake-secret-token"

    class _FakeRoute:
        def api_catalog(self):
            raise RuntimeError(secret)

        def catalog(self, _route):
            raise RuntimeError(secret)

    monkeypatch.setenv("MISTRAL_API_KEY", "test-key-123")
    monkeypatch.setattr(sources, "_mistral_route", lambda: _FakeRoute())
    for call in (sources.api_models, sources.oidc_models):
        ids, error = call()
        assert ids == [] and error == "RuntimeError" and secret not in error


def test_stdlib_and_catalog_errors_do_not_leak_exception_text(monkeypatch):
    secret = "private-marker-123"
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key-123")
    monkeypatch.setattr(sources, "_mistral_route", lambda: None)

    class _SecretConnection:
        def __init__(self, *_args, **_kwargs):
            raise RuntimeError(secret)

    monkeypatch.setattr(sources.http.client, "HTTPSConnection", _SecretConnection)
    _ids, error = sources.api_models()
    assert error == "RuntimeError" and secret not in error

    def _fail_read(*_args, **_kwargs):
        raise OSError(secret)

    monkeypatch.setattr(sources.Path, "read_text", _fail_read)
    entries, error = sources.catalog_entries(sources.Path("catalog.json"))
    assert entries == {} and error == "OSError" and secret not in error
