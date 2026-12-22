from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from modellen_dashboard import app as app_module
from modellen_dashboard.latency import LatencyImport, LatencyMeasurement
from modellen_dashboard.model import ModelInfo, Snapshot
from modellen_dashboard.view import (
    _format_latency_decimal,
    build_latency_detail,
    build_model_detail,
    dump_latency_detail,
    dump_model_detail,
)

T0 = "2026-12-22T00:00:00+00:00"
T1 = "2026-12-22T10:00:00+00:00"
T2 = "2026-12-22T11:00:00+00:00"
NOW = datetime(2026, 12, 29, tzinfo=timezone.utc)


def _measurement(**changes) -> LatencyMeasurement:
    values = {
        "model": "m",
        "route": "api",
        "measured_at": T1,
        "metric_scope": "standard",
        "protocol_id": "p",
        "model_version": "v",
        "run_index": 0,
        "runs": 2,
        "max_tokens": 100,
        "status": "ok",
        "error": None,
        "ttft_s": Decimal("0.1"),
        "first_output_s": Decimal("0.2"),
        "total_s": Decimal("1"),
        "tokens_per_s": Decimal("10"),
        "tokens": 100,
        "tokens_estimated": False,
    }
    values.update(changes)
    return LatencyMeasurement(**values)


def _import(*measurements: LatencyMeasurement) -> LatencyImport:
    return LatencyImport(status="ok", imported_at=T0, measurements=tuple(measurements))


def _payload(**changes):
    data = {
        "model": "m",
        "route": "api",
        "measured_at": T1,
        "metric_scope": "standard",
        "protocol_id": "p",
        "model_version": "v",
        "run_index": 0,
        "runs": 1,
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


def _snapshot() -> Snapshot:
    info = ModelInfo(id="m", routes=["api"])
    return Snapshot(
        ts=T0,
        models={"m": info},
        routes_ok={"api": True},
        routes_error={"api": ""},
        routes_checked=["api"],
        routes_with_prior_data=[],
    )


def _text(detail) -> str:
    return "\n".join(dump_latency_detail(detail))


def test_missing_and_invalid_have_fixed_states():
    missing = build_latency_detail(LatencyImport(status="missing"), "m", NOW)
    assert missing.status == "missing"
    assert missing.message == "Geen latency-import gevonden."
    assert not missing.stale

    invalid = build_latency_detail(LatencyImport(status="invalid", error="invalid_state"), "m", NOW)
    assert invalid.status == "invalid"
    assert invalid.message == "Latency-import onleesbaar."
    assert "onleesbaar" in _text(invalid)


def test_empty_import_is_distinct_from_missing():
    detail = build_latency_detail(_import(), "m", NOW)
    assert detail.status == "ok"
    assert not detail.stale
    assert detail.groups == []
    assert detail.samples == []
    assert detail.errors == []
    text = _text(detail)
    assert "Geen latency-metingen voor dit model." in text
    assert "Geen latency-import gevonden." not in text


def test_groups_unaggregated_and_errors_are_all_visible():
    first = _measurement()
    second = _measurement(
        measured_at=T2,
        run_index=1,
        total_s=Decimal("3"),
        tokens_per_s=Decimal("30"),
        tokens=200,
    )
    unaggregated = _measurement(
        model_version=None,
        total_s=Decimal("5"),
        tokens_per_s=Decimal("2.5"),
        tokens=50,
        tokens_estimated=True,
    )
    error = _measurement(
        status="error",
        error="timeout",
        ttft_s=None,
        first_output_s=None,
        total_s=None,
        tokens_per_s=None,
        tokens=None,
        tokens_estimated=None,
    )
    detail = build_latency_detail(_import(first, second, unaggregated, error, _measurement(model="other")), "m", NOW)

    assert len(detail.groups) == 1
    assert len(detail.samples) == 1
    assert len(detail.errors) == 1
    group = detail.groups[0]
    assert group.sample_count == 2
    assert group.latest_measured_at == T2
    metrics = {metric.label: metric for metric in group.metrics}
    assert (metrics["Totaal (s)"].display, metrics["Totaal (s)"].count) == ("2", 2)
    assert (metrics["Tokens/s"].display, metrics["Tokens/s"].count) == ("20", 2)

    sample = detail.samples[0]
    assert sample.model_version is None
    assert sample.provenance == "geschat"
    assert sample.tokens == "~50"
    sample_metrics = {metric.label: metric for metric in sample.metrics}
    assert sample_metrics["Tokens/s"].display == "~2.5"
    assert detail.errors[0].error == "timeout"
    assert detail.errors[0].provenance == "onbekend"

    text = _text(detail)
    assert "Groep api/standard/p/v" in text
    assert "aliasversie onbekend" in text
    assert "~50" in text
    assert "~2.5" in text
    assert "timeout" in text
    assert "Provenance: onbekend" in text
    assert "Provenance: geschat" in text
    assert "other" not in text


def test_token_provenance_markers():
    exact = _measurement(model_version=None, tokens_estimated=False)
    unknown = _measurement(
        model_version=None,
        measured_at=T2,
        run_index=1,
        tokens=50,
        tokens_per_s=Decimal("2.5"),
        tokens_estimated=None,
    )
    detail = build_latency_detail(_import(exact, unknown), "m", NOW)
    assert [sample.provenance for sample in detail.samples] == ["exact", "onbekend"]
    assert detail.samples[0].tokens == "100"
    assert detail.samples[1].tokens == "?50"
    exact_metrics = {metric.label: metric for metric in detail.samples[0].metrics}
    unknown_metrics = {metric.label: metric for metric in detail.samples[1].metrics}
    assert exact_metrics["Tokens/s"].display == "10"
    assert unknown_metrics["Tokens/s"].display == "?2.5"
    text = _text(detail)
    assert "Provenance: exact" in text
    assert "Provenance: onbekend" in text
    assert "?50" in text
    assert "?2.5" in text


def test_precision_limit_is_explicit():
    detail = build_latency_detail(
        _import(
            _measurement(total_s=Decimal("1e999999999")),
            _measurement(measured_at=T2, run_index=1, total_s=Decimal("1")),
        ),
        "m",
        NOW,
    )
    metric = next(metric for metric in detail.groups[0].metrics if metric.label == "Totaal (s)")
    assert metric.display == "Niet beschikbaar"
    assert metric.count == 2
    assert metric.error == "precision_limit"
    text = _text(detail)
    assert "precision_limit" in text
    assert "Niet beschikbaar" in text


def test_staleness_uses_imported_at_and_injected_now():
    exact = build_latency_detail(_import(_measurement()), "m", NOW)
    assert not exact.stale
    assert exact.message == ""

    later = build_latency_detail(_import(_measurement()), "m", NOW + timedelta(microseconds=1))
    assert later.stale
    assert "7 dagen" in later.message
    assert later.imported_at == T0
    text = _text(later)
    assert "Import:" in text
    assert "7 dagen" in text


def test_now_normalization_and_overflow(monkeypatch):
    with monkeypatch.context() as patch:
        patch.setenv("TZ", "America/New_York")
        time.tzset()
        try:
            build = lambda value: build_latency_detail(_import(_measurement()), "m", value)
            naive = datetime(2026, 12, 29)
            assert not build(naive).stale
            assert build(naive + timedelta(microseconds=1)).stale
            offset = datetime(2026, 12, 29, 1, tzinfo=timezone(timedelta(hours=1)))
            assert not build(offset).stale
            extreme = datetime.max.replace(tzinfo=timezone(timedelta(hours=-14)))
            with pytest.raises(ValueError, match="ongeldige now"):
                build(extreme)
        finally:
            patch.undo()
            time.tzset()


def test_decimal_labels_are_bounded():
    assert _format_latency_decimal(Decimal("0.1")) == "0.1"
    assert _format_latency_decimal(Decimal("1e999999999")) == "1e999999999"

    huge_coefficient = Decimal("1" * 100000)
    long_fixed = Decimal((0, tuple(int(digit) for digit in "123456789012345678901234"), -47))
    for value in (huge_coefficient, Decimal("1e999999999"), long_fixed):
        assert len(_format_latency_decimal(value)) <= 40
    huge_text = _format_latency_decimal(huge_coefficient)
    mantissa, exponent = huge_text.rsplit("e", 1)
    assert "…" in mantissa
    assert exponent == "99999"
    long_text = _format_latency_decimal(long_fixed)
    assert long_text == "1.23456789012345678901234e-24"
    assert Decimal(long_text) == long_fixed
    assert _format_latency_decimal(Decimal("1.234567e999999999")) == "1.234567e999999999"
    assert _format_latency_decimal(Decimal("1.000001e999999999")) == "1.000001e999999999"
    assert _format_latency_decimal(Decimal("1.230000e999999999")) == "1.23e999999999"


@pytest.mark.parametrize(("marker", "estimated", "provenance"), [("~", True, "geschat"), ("?", None, "onbekend")])
def test_estimated_marker_stays_within_label_limit(marker, estimated, provenance):
    boundary = Decimal("1.2345678901234567890123456789e999999999")
    base = _format_latency_decimal(boundary)
    assert base == "1.2345678901234567890123456789e999999999"
    assert len(base) == 40
    detail = build_latency_detail(
        _import(_measurement(model_version=None, tokens_per_s=boundary, tokens_estimated=estimated)),
        "m",
        NOW,
    )
    sample = detail.samples[0]
    assert sample.provenance == provenance
    metric = next(metric for metric in sample.metrics if metric.label == "Tokens/s")
    assert metric.display.startswith(marker)
    assert len(metric.display) <= 40
    mantissa, exponent = metric.display.rsplit("e", 1)
    assert "…" in mantissa
    assert exponent == "999999999"


def test_model_detail_latency_is_optional():
    snapshot = _snapshot()
    info = snapshot.models["m"]
    detail = build_model_detail(info, None, [], snapshot)
    assert detail.latency is None
    assert "Latency:" not in dump_model_detail(detail)


def test_dump_model_cli_includes_latency_and_missing_state(tmp_path: Path, monkeypatch, capsys):
    snapshot = _snapshot()
    monkeypatch.setattr(app_module, "load_state", lambda _state_dir: (snapshot, None, []))
    arguments = ["--state-dir", str(tmp_path), "--dump-model", "m"]

    assert app_module.main(arguments) == 0
    missing = capsys.readouterr().out
    assert "Geen latency-import gevonden." in missing

    payload = {"version": 1, "imported_at": T0, "measurements": [_payload()]}
    (tmp_path / "latency.json").write_text(json.dumps(payload), encoding="utf-8")
    assert app_module.main(arguments) == 0
    output = capsys.readouterr().out
    assert "Latency:" in output
    assert "Groep api/standard/p/v" in output
    assert "Totaal (s): 1" in output
