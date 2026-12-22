from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

from modellen_dashboard.latency import LATENCY_ERROR_CODES, load_latency

T1 = "2026-12-22T10:00:00+00:00"
T2 = "2026-12-22T11:00:00+00:00"
EXPECTED_ERROR_CODES = ("timeout", "network", "invalid_response", "credential_unavailable", "unavailable")


def _payload(**changes):
    data = {
        "model": "model-a",
        "route": "api",
        "measured_at": T1,
        "metric_scope": "standard",
        "protocol_id": "protocol-v1",
        "model_version": "build-1",
        "run_index": 0,
        "runs": 2,
        "max_tokens": 100,
        "status": "ok",
        "error": None,
        "ttft_s": "0.1",
        "first_output_s": "0.2",
        "total_s": "1",
        "tokens_per_s": "10",
        "tokens": 100,
        "tokens_estimated": False,
    }
    data.update(changes)
    return data


def _error_payload(**changes):
    data = _payload(
        status="error",
        error="network",
        ttft_s=None,
        first_output_s=None,
        total_s=None,
        tokens_per_s=None,
        tokens=None,
        tokens_estimated=None,
    )
    data.update(changes)
    return data


def _import(measurements):
    return {"version": 1, "imported_at": T2, "measurements": measurements}


def _write(tmp_path: Path, payload) -> Path:
    path = tmp_path / "latency.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_missing_file_is_explicit_and_creates_nothing(tmp_path: Path):
    path = tmp_path / "state" / "latency.json"
    result = load_latency(path)
    assert result.status == "missing"
    assert result.error is None
    assert result.measurements == ()
    assert not path.exists()
    assert not path.parent.exists()


def test_corrupt_json_is_a_fixed_invalid_state_without_overwrite(tmp_path: Path):
    path = tmp_path / "latency.json"
    path.write_text("not json", encoding="utf-8")
    result = load_latency(path)
    assert result.status == "invalid"
    assert result.error == "invalid_state"
    assert result.measurements == ()
    assert path.read_text(encoding="utf-8") == "not json"


def test_deeply_nested_json_is_invalid_without_raising(tmp_path: Path):
    path = tmp_path / "latency.json"
    path.write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
    result = load_latency(path)
    assert result.status == "invalid"
    assert result.error == "invalid_state"


def test_read_oserror_is_invalid(tmp_path: Path):
    path = tmp_path / "latency.json"
    path.mkdir()
    result = load_latency(path)
    assert result.status == "invalid"
    assert result.error == "invalid_state"


def test_invalid_utf8_is_invalid_without_overwrite(tmp_path: Path):
    path = tmp_path / "latency.json"
    path.write_bytes(b"\xff")
    result = load_latency(path)
    assert result.status == "invalid"
    assert result.error == "invalid_state"
    assert path.read_bytes() == b"\xff"


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {},
        {"version": True, "imported_at": T1, "measurements": []},
        {"version": 1.0, "imported_at": T1, "measurements": []},
        {"version": "1", "imported_at": T1, "measurements": []},
        {"version": 2, "imported_at": T1, "measurements": []},
        {"version": 1, "imported_at": "bad", "measurements": []},
        {"version": 1, "measurements": []},
        {"version": 1, "imported_at": T1},
        {"version": 1, "imported_at": T1, "measurements": {}},
    ],
)
def test_invalid_top_level_is_rejected(tmp_path: Path, payload):
    result = load_latency(_write(tmp_path, payload))
    assert result.status == "invalid"
    assert result.error == "invalid_state"
    assert result.imported_at is None


@pytest.mark.parametrize(
    "measurement",
    [
        [],
        _payload(model=""),
        _payload(route="catalog"),
        _payload(measured_at="bad"),
        _payload(metric_scope=None),
        _payload(protocol_id=""),
        _payload(status="unknown"),
        _payload(model_version=""),
        _payload(run_index=True),
        _payload(run_index=-1),
        _payload(runs=0),
        _payload(max_tokens=-1),
        _payload(ttft_s=0.1),
        _payload(ttft_s="NaN"),
        _payload(first_output_s="Infinity"),
        _payload(total_s="-0.1"),
        _payload(tokens=True),
        _payload(tokens=-1),
        _payload(tokens_estimated="false"),
        _payload(error="timeout"),
        _error_payload(error="raw exception"),
        _error_payload(ttft_s="0.1"),
    ],
)
def test_invalid_measurement_rejects_the_whole_import(tmp_path: Path, measurement):
    result = load_latency(_write(tmp_path, _import([_payload(), measurement])))
    assert result.status == "invalid"
    assert result.error == "invalid_state"
    assert result.measurements == ()


def test_invalid_known_field_does_not_leak_its_value(tmp_path: Path):
    result = load_latency(_write(tmp_path, _import([_payload(ttft_s="credential-fragment")])))
    assert result.status == "invalid"
    assert "credential-fragment" not in repr(result)


def test_valid_import_is_whitelisted_and_uses_decimals(tmp_path: Path):
    measurement = _payload(raw_response="secret-marker")
    payload = _import([measurement])
    payload["raw"] = "secret-marker"
    result = load_latency(_write(tmp_path, payload))
    assert result.status == "ok"
    assert result.imported_at == T2
    assert len(result.measurements) == 1
    loaded = result.measurements[0]
    assert loaded.ttft_s == Decimal("0.1")
    assert loaded.first_output_s == Decimal("0.2")
    assert loaded.total_s == Decimal("1")
    assert loaded.tokens_per_s == Decimal("10")
    assert loaded.tokens == 100
    assert loaded.tokens_estimated is False
    assert "secret-marker" not in repr(result)
    assert "raw_response" not in repr(result)


def test_empty_import_is_valid(tmp_path: Path):
    result = load_latency(_write(tmp_path, _import([])))
    assert result.status == "ok"
    assert result.imported_at == T2
    assert result.measurements == ()


def test_minimal_ok_measurement_uses_optional_nulls(tmp_path: Path):
    required = ("model", "route", "measured_at", "metric_scope", "protocol_id", "status")
    full = _payload()
    minimal = {key: full[key] for key in required}
    result = load_latency(_write(tmp_path, _import([minimal])))
    assert result.status == "ok"
    loaded = result.measurements[0]
    assert loaded.model_version is None
    assert loaded.ttft_s is None
    assert loaded.tokens is None
    assert loaded.tokens_estimated is None
    assert loaded.error is None


def test_error_code_contract_is_exact():
    assert LATENCY_ERROR_CODES == EXPECTED_ERROR_CODES


@pytest.mark.parametrize("code", EXPECTED_ERROR_CODES)
def test_error_measurements_use_fixed_codes(tmp_path: Path, code):
    result = load_latency(_write(tmp_path, _import([_error_payload(error=code)])))
    assert result.status == "ok"
    assert result.measurements[0].status == "error"
    assert result.measurements[0].error == code
    assert result.measurements[0].ttft_s is None
