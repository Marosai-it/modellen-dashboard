from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from modellen_dashboard.latency import LATENCY_ERROR_CODES, aggregate_latency, load_latency

T1 = "2026-12-22T10:00:00+00:00"
T2 = "2026-12-22T11:00:00+00:00"
T3 = "2026-12-22T12:00:00+00:00"
T4 = "2026-12-22T13:00:00+00:00"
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


def _aggregate(tmp_path: Path, *measurements):
    loaded = load_latency(_write(tmp_path, _import(list(measurements))))
    assert loaded.status == "ok"
    return aggregate_latency(loaded.measurements)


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


def test_aggregation_splits_every_group_key_and_sorts_groups(tmp_path: Path):
    base = _payload()
    same_group = _payload(measured_at=T2, run_index=1, ttft_s="0.3")
    variants = [
        _payload(model="model-b"),
        _payload(route="oidc"),
        _payload(metric_scope="other"),
        _payload(protocol_id="protocol-v2"),
        _payload(model_version="build-2"),
    ]
    result = _aggregate(tmp_path, base, same_group, *variants)
    keys = [
        (group.model, group.route, group.metric_scope, group.protocol_id, group.model_version)
        for group in result.groups
    ]
    assert len(result.groups) == 6
    assert keys == sorted(keys)
    assert result.unaggregated == ()
    base_key = ("model-a", "api", "standard", "protocol-v1", "build-1")
    base_group = next(
        group for group in result.groups
        if (group.model, group.route, group.metric_scope, group.protocol_id, group.model_version) == base_key
    )
    assert base_group.sample_count == 2
    assert sum(group.sample_count for group in result.groups) == 7


def test_missing_model_version_is_explicitly_unaggregated(tmp_path: Path):
    result = _aggregate(
        tmp_path,
        _payload(model_version=None, run_index=1, measured_at=T2),
        _payload(model_version=None),
    )
    assert result.groups == ()
    assert [sample.run_index for sample in result.unaggregated] == [0, 1]


def test_error_measurements_are_not_aggregated(tmp_path: Path):
    result = _aggregate(tmp_path, _error_payload())
    assert result.groups == ()
    assert result.unaggregated == ()


def test_decimal_medians_metric_counts_and_estimated_tokens(tmp_path: Path):
    samples = [
        _payload(),
        _payload(
            measured_at=T2,
            run_index=1,
            ttft_s="0.2",
            first_output_s=None,
            total_s="2",
            tokens_per_s="20",
            tokens_estimated=True,
        ),
        _payload(
            measured_at=T3,
            run_index=2,
            ttft_s=None,
            first_output_s="0.4",
            total_s="3",
            tokens_per_s="30",
            tokens=None,
            tokens_estimated=None,
        ),
        _payload(
            measured_at=T4,
            run_index=3,
            ttft_s="0.4",
            first_output_s="0.6",
            total_s="4",
            tokens_per_s="40",
            tokens=200,
        ),
        _error_payload(measured_at=T4, run_index=4),
    ]
    result = _aggregate(tmp_path, *samples)
    assert len(result.groups) == 1
    assert result.unaggregated == ()
    group = result.groups[0]
    assert group.sample_count == 4
    assert (group.ttft_s.value, group.ttft_s.count) == (Decimal("0.2"), 3)
    assert (group.first_output_s.value, group.first_output_s.count) == (Decimal("0.4"), 3)
    assert (group.total_s.value, group.total_s.count) == (Decimal("2.5"), 4)
    assert (group.tokens_per_s.value, group.tokens_per_s.count) == (Decimal("25"), 2)
    for metric in (group.ttft_s, group.first_output_s, group.total_s, group.tokens_per_s):
        assert isinstance(metric.value, Decimal)


def test_samples_sort_by_instant_then_run_index(tmp_path: Path):
    earlier = "2026-12-22T14:05:03+01:00"
    later = "2026-12-22T13:30:00+00:00"
    result = _aggregate(
        tmp_path,
        _payload(measured_at=later, run_index=0),
        _payload(measured_at=earlier, run_index=1),
        _payload(measured_at=earlier, run_index=0),
    )
    group = result.groups[0]
    assert [(sample.measured_at, sample.run_index) for sample in group.samples] == [
        (earlier, 0),
        (earlier, 1),
        (later, 0),
    ]


def test_even_median_preserves_full_decimal_precision(tmp_path: Path):
    result = _aggregate(
        tmp_path,
        _payload(total_s="0.123456789012345678901234567890"),
        _payload(total_s="0.123456789012345678901234567892", run_index=1),
    )
    median = result.groups[0].total_s
    assert median.value == Decimal("0.123456789012345678901234567891")
    assert median.count == 2
    assert median.error is None


def test_identical_huge_exponential_values_have_exact_median(tmp_path: Path):
    result = _aggregate(
        tmp_path,
        _payload(total_s="1e999999999"),
        _payload(total_s="1e999999999", run_index=1),
    )
    median = result.groups[0].total_s
    assert median.value == Decimal("1e999999999")
    assert median.count == 2
    assert median.error is None


def test_even_median_precision_limit_is_explicit(tmp_path: Path):
    result = _aggregate(
        tmp_path,
        _payload(total_s="1e999999999"),
        _payload(total_s="1", run_index=1),
    )
    median = result.groups[0].total_s
    assert median.value is None
    assert median.count == 2
    assert median.error == "precision_limit"


def test_zero_with_huge_exponent_does_not_force_precision_limit(tmp_path: Path):
    result = _aggregate(
        tmp_path,
        _payload(total_s="0e999999999"),
        _payload(total_s="1", run_index=1),
    )
    median = result.groups[0].total_s
    assert median.value == Decimal("0.5")
    assert median.count == 2
    assert median.error is None


def test_empty_metrics_have_zero_count_and_no_error(tmp_path: Path):
    result = _aggregate(
        tmp_path,
        _payload(
            ttft_s=None,
            first_output_s=None,
            total_s=None,
            tokens_per_s=None,
            tokens=None,
            tokens_estimated=None,
        ),
    )
    group = result.groups[0]
    assert group.sample_count == 1
    for metric in (group.ttft_s, group.first_output_s, group.total_s, group.tokens_per_s):
        assert (metric.count, metric.value, metric.error) == (0, None, None)


@pytest.mark.parametrize("tokens", [True, 1.0, "100"])
def test_tokens_per_s_rejects_non_integer_direct_values(tmp_path: Path, tokens):
    loaded = load_latency(_write(tmp_path, _import([_payload()])))
    assert loaded.status == "ok"
    sample = replace(loaded.measurements[0], tokens=tokens)
    group = aggregate_latency([sample]).groups[0]
    assert (group.tokens_per_s.count, group.tokens_per_s.value, group.tokens_per_s.error) == (0, None, None)


def test_median_estimated_precision_bound_is_explicit(tmp_path: Path):
    for size, expected_error in ((3998, None), (3999, "precision_limit")):
        left = "1" * size
        right = "2" + "1" * (size - 1)
        result = _aggregate(
            tmp_path,
            _payload(total_s=left),
            _payload(total_s=right, run_index=1),
        )
        median = result.groups[0].total_s
        assert median.count == 2
        assert median.error == expected_error
        if expected_error is None:
            assert median.value is not None
        else:
            assert median.value is None
