"""Read-only validatie van gesanitiseerde latency-imports (WO-6.34).

De publieke app leest alleen gesanitiseerde lokale state. Deze module voert nooit
metingen, netwerkcalls of writes uit en geeft geen raw JSON of exceptiondetails terug.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from .history import parse_ts

LATENCY_VERSION = 1
LATENCY_ROUTES = ("api", "oidc")
LATENCY_ERROR_CODES = (
    "timeout",
    "network",
    "invalid_response",
    "credential_unavailable",
    "unavailable",
)
METRIC_FIELDS = ("ttft_s", "first_output_s", "total_s", "tokens_per_s")


@dataclass(frozen=True)
class LatencyMeasurement:
    model: str
    route: str
    measured_at: str
    metric_scope: str
    protocol_id: str
    status: str
    model_version: str | None = None
    run_index: int | None = None
    runs: int | None = None
    max_tokens: int | None = None
    error: str | None = None
    ttft_s: Decimal | None = None
    first_output_s: Decimal | None = None
    total_s: Decimal | None = None
    tokens_per_s: Decimal | None = None
    tokens: int | None = None
    tokens_estimated: bool | None = None


@dataclass(frozen=True)
class LatencyImport:
    status: str  # "ok" | "missing" | "invalid"
    imported_at: str | None = None
    measurements: tuple[LatencyMeasurement, ...] = ()
    error: str | None = None  # alleen "invalid_state" bij invalid


def _text(raw: dict[str, Any], key: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError("invalid text field")
    return value


def _timestamp(value: Any) -> str:
    if not isinstance(value, str) or parse_ts(value) is None:
        raise ValueError("invalid timestamp")
    return value


def _integer(raw: dict[str, Any], key: str, minimum: int) -> int | None:
    value = raw.get(key)
    if value is None:
        return None
    if type(value) is not int or value < minimum:
        raise ValueError("invalid integer field")
    return value


def _decimal(raw: dict[str, Any], key: str) -> Decimal | None:
    value = raw.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError("invalid decimal field")
    try:
        number = Decimal(value)
    except (InvalidOperation, ValueError, OverflowError):
        raise ValueError("invalid decimal field") from None
    if not number.is_finite() or number < 0:
        raise ValueError("invalid decimal field")
    return number


def _optional_bool(raw: dict[str, Any], key: str) -> bool | None:
    value = raw.get(key)
    if value is not None and type(value) is not bool:
        raise ValueError("invalid boolean field")
    return value


def _measurement(raw: Any) -> LatencyMeasurement:
    if not isinstance(raw, dict):
        raise ValueError("invalid measurement")
    route = _text(raw, "route")
    status = _text(raw, "status")
    if route not in LATENCY_ROUTES or status not in ("ok", "error"):
        raise ValueError("invalid route or status")
    model_version = raw.get("model_version")
    if model_version is not None and (
        not isinstance(model_version, str) or not model_version.strip()
    ):
        raise ValueError("invalid model version")
    error = raw.get("error")
    if status == "ok":
        if error is not None:
            raise ValueError("unexpected error field")
        metrics = {name: _decimal(raw, name) for name in METRIC_FIELDS}
    else:
        if not isinstance(error, str) or error not in LATENCY_ERROR_CODES:
            raise ValueError("invalid error code")
        metrics = {}
        for name in METRIC_FIELDS:
            if raw.get(name) is not None:
                raise ValueError("error measurement has metrics")
            metrics[name] = None
    return LatencyMeasurement(
        model=_text(raw, "model"),
        route=route,
        measured_at=_timestamp(raw.get("measured_at")),
        metric_scope=_text(raw, "metric_scope"),
        protocol_id=_text(raw, "protocol_id"),
        status=status,
        model_version=model_version,
        run_index=_integer(raw, "run_index", 0),
        runs=_integer(raw, "runs", 1),
        max_tokens=_integer(raw, "max_tokens", 1),
        error=error,
        **metrics,
        tokens=_integer(raw, "tokens", 0),
        tokens_estimated=_optional_bool(raw, "tokens_estimated"),
    )


def _parse_import(raw: Any) -> tuple[str, tuple[LatencyMeasurement, ...]]:
    if (
        not isinstance(raw, dict)
        or type(raw.get("version")) is not int
        or raw["version"] != LATENCY_VERSION
    ):
        raise ValueError("invalid import version")
    imported_at = _timestamp(raw.get("imported_at"))
    measurements = raw.get("measurements")
    if not isinstance(measurements, list):
        raise ValueError("invalid measurements")
    return imported_at, tuple(_measurement(item) for item in measurements)


def load_latency(path: Path) -> LatencyImport:
    """Laad één gesanitiseerd bestand zonder writes of ruwe foutdetails."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        imported_at, measurements = _parse_import(raw)
    except FileNotFoundError:
        return LatencyImport(status="missing")
    except (OSError, ValueError, TypeError, AttributeError, OverflowError, RecursionError):
        return LatencyImport(status="invalid", error="invalid_state")
    return LatencyImport(status="ok", imported_at=imported_at, measurements=measurements)
