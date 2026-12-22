"""Read-only latency-importvalidatie en compatibele medianen (WO-6.34/WO-6.35).

De publieke app leest alleen gesanitiseerde lokale state. Deze module voert nooit
metingen, netwerkcalls of writes uit en geeft geen raw JSON of exceptiondetails terug.
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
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
MAX_MEDIAN_DIGITS = 4000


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


@dataclass(frozen=True)
class LatencyMedian:
    value: Decimal | None
    count: int
    error: str | None = None  # alleen "precision_limit"


@dataclass(frozen=True)
class LatencyGroup:
    model: str
    route: str
    metric_scope: str
    protocol_id: str
    model_version: str
    samples: tuple[LatencyMeasurement, ...]
    ttft_s: LatencyMedian
    first_output_s: LatencyMedian
    total_s: LatencyMedian
    tokens_per_s: LatencyMedian

    @property
    def sample_count(self) -> int:
        return len(self.samples)


@dataclass(frozen=True)
class LatencyAggregation:
    groups: tuple[LatencyGroup, ...] = ()
    unaggregated: tuple[LatencyMeasurement, ...] = ()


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


def _sample_key(sample: LatencyMeasurement) -> tuple:
    parsed = parse_ts(sample.measured_at)
    fallback = datetime.max.replace(tzinfo=timezone.utc)
    return (parsed is None, parsed or fallback, sample.run_index is None, sample.run_index or 0)


def _parts(value: Decimal) -> tuple[list[int], int]:
    parts = value.as_tuple()
    digits = list(parts.digits)
    exponent = parts.exponent
    while len(digits) > 1 and digits[-1] == 0:
        digits.pop()
        exponent += 1
    return digits, exponent


def _coefficient(digits: list[int]) -> int:
    return int("".join(str(digit) for digit in digits))


def _from_coefficient(coefficient: int, exponent: int) -> Decimal | None:
    text = str(coefficient)
    if len(text) > MAX_MEDIAN_DIGITS:
        return None
    return Decimal((0, tuple(int(digit) for digit in text), exponent))


def _half(value: Decimal) -> Decimal | None:
    digits, exponent = _parts(value)
    if len(digits) > MAX_MEDIAN_DIGITS:
        return None
    coefficient = _coefficient(digits)
    if coefficient == 0:
        return Decimal(0)
    if coefficient % 2:
        coefficient *= 5
        exponent -= 1
    else:
        coefficient //= 2
    return _from_coefficient(coefficient, exponent)


def _average(left: Decimal, right: Decimal) -> Decimal | None:
    """Exact gemiddelde; None betekent dat de vaste precisiegrens geldt."""
    try:
        if left == right:
            return left
        left_digits, left_exponent = _parts(left)
        right_digits, right_exponent = _parts(right)
        if not any(left_digits):
            return _half(right)
        if not any(right_digits):
            return _half(left)
        exponent = min(left_exponent, right_exponent)
        left_shift = left_exponent - exponent
        right_shift = right_exponent - exponent
        left_size = len(left_digits) + left_shift
        right_size = len(right_digits) + right_shift
        if max(left_size, right_size) + 2 > MAX_MEDIAN_DIGITS:
            return None
        total = (
            _coefficient(left_digits) * 10**left_shift
            + _coefficient(right_digits) * 10**right_shift
        )
        if total % 2:
            return _from_coefficient(total * 5, exponent - 1)
        return _from_coefficient(total // 2, exponent)
    except (ArithmeticError, ValueError, TypeError):
        return None


def _median(values: list[Decimal]) -> LatencyMedian:
    if not values:
        return LatencyMedian(value=None, count=0)
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return LatencyMedian(value=ordered[middle], count=len(values))
    value = _average(ordered[middle - 1], ordered[middle])
    if value is None:
        return LatencyMedian(value=None, count=len(values), error="precision_limit")
    return LatencyMedian(value=value, count=len(values))


def _metric(
    samples: tuple[LatencyMeasurement, ...],
    name: str,
    *,
    actual_tokens: bool = False,
) -> LatencyMedian:
    values: list[Decimal] = []
    for sample in samples:
        value = getattr(sample, name)
        if value is None:
            continue
        if actual_tokens and (type(sample.tokens) is not int or sample.tokens_estimated is not False):
            continue
        values.append(value)
    return _median(values)


def aggregate_latency(measurements: Iterable[LatencyMeasurement]) -> LatencyAggregation:
    """Aggregeer alleen exacte protocol-/versiegroepen; onbekende versies blijven apart."""
    grouped: dict[tuple[str, str, str, str, str], list[LatencyMeasurement]] = {}
    unaggregated: list[LatencyMeasurement] = []
    for sample in measurements:
        if sample.status != "ok":
            continue
        if not sample.model_version:
            unaggregated.append(sample)
            continue
        key = (sample.model, sample.route, sample.metric_scope, sample.protocol_id, sample.model_version)
        grouped.setdefault(key, []).append(sample)
    groups: list[LatencyGroup] = []
    for key in sorted(grouped):
        samples = tuple(sorted(grouped[key], key=_sample_key))
        groups.append(LatencyGroup(
            *key,
            samples=samples,
            ttft_s=_metric(samples, "ttft_s"),
            first_output_s=_metric(samples, "first_output_s"),
            total_s=_metric(samples, "total_s"),
            tokens_per_s=_metric(samples, "tokens_per_s", actual_tokens=True),
        ))
    return LatencyAggregation(
        groups=tuple(groups),
        unaggregated=tuple(sorted(unaggregated, key=_sample_key)),
    )
