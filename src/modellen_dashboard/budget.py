"""Read-only budgetstate-validatie (WO-6.41, MD-001 publieke read-only slice).

De publieke app leest alleen gesanitiseerde lokale state. Deze module voert nooit
netwerkcalls of writes uit en geeft geen raw JSON of exceptiondetails terug.
De producer (vibe-python, GET-only via budgetcredential of OIDC) is een
afzonderlijke work order en schrijft hetzelfde contract.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from .history import parse_ts

BUDGET_VERSION = 1
BUDGET_ROUTES = ("api", "vibe")
BUDGET_ERROR_CODES = ("credential_unavailable", "network", "invalid_response", "unavailable")
AMOUNT_FIELDS = ("initial", "used", "remaining", "usage_percentage")


@dataclass(frozen=True)
class BudgetRoute:
    route: str
    status: str  # "ok" | "unavailable"
    initial: Decimal | None = None
    used: Decimal | None = None
    remaining: Decimal | None = None
    usage_percentage: Decimal | None = None
    reset_at: str | None = None
    payg_enabled: bool | None = None


@dataclass(frozen=True)
class BudgetState:
    status: str  # "ok" | "missing" | "invalid"
    checked_at: str | None = None
    updated_at: str | None = None
    currency: str | None = None
    error: str | None = None  # "invalid_state" bij invalid, anders vaste producer-code of None
    routes: tuple[BudgetRoute, ...] = ()


def _text(raw: dict[str, Any], key: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError("invalid text field")
    return value


def _timestamp(value: Any) -> str:
    if not isinstance(value, str) or parse_ts(value) is None:
        raise ValueError("invalid timestamp")
    return value


def _optional_timestamp(raw: dict[str, Any], key: str) -> str | None:
    value = raw.get(key)
    if value is None:
        return None
    return _timestamp(value)


def _amount(raw: dict[str, Any], key: str, *, minimum: Decimal | None = None) -> Decimal:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError("invalid amount field")
    try:
        number = Decimal(value)
    except (InvalidOperation, ValueError, OverflowError):
        raise ValueError("invalid amount field") from None
    if not number.is_finite() or (minimum is not None and number < minimum):
        raise ValueError("invalid amount field")
    return number


def _optional_bool(raw: dict[str, Any], key: str) -> bool | None:
    value = raw.get(key)
    if value is not None and type(value) is not bool:
        raise ValueError("invalid boolean field")
    return value


def _currency(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError("invalid currency")
    return value


def _route(raw: Any) -> BudgetRoute:
    if not isinstance(raw, dict):
        raise ValueError("invalid budget entry")
    route = _text(raw, "route")
    if route not in BUDGET_ROUTES:
        raise ValueError("invalid route")
    status = _text(raw, "status")
    if status not in ("ok", "unavailable"):
        raise ValueError("invalid status")
    reset_at = _optional_timestamp(raw, "reset_at")
    payg_enabled = _optional_bool(raw, "payg_enabled")
    if status == "ok":
        # initial en percentage zijn minstens 0; used/remaining mogen negatief zijn
        # (usage boven 100% toont een negatieve rest als over budget).
        amounts = {
            "initial": _amount(raw, "initial", minimum=Decimal(0)),
            "used": _amount(raw, "used"),
            "remaining": _amount(raw, "remaining"),
            "usage_percentage": _amount(raw, "usage_percentage", minimum=Decimal(0)),
        }
    else:
        if any(raw.get(name) is not None for name in AMOUNT_FIELDS):
            raise ValueError("unavailable route has amounts")
        if reset_at is not None or payg_enabled is not None:
            raise ValueError("unavailable route has details")
        amounts = {name: None for name in AMOUNT_FIELDS}
    return BudgetRoute(
        route=route,
        status=status,
        reset_at=reset_at,
        payg_enabled=payg_enabled,
        initial=amounts["initial"],
        used=amounts["used"],
        remaining=amounts["remaining"],
        usage_percentage=amounts["usage_percentage"],
    )


def _parse(raw: Any) -> BudgetState:
    if (
        not isinstance(raw, dict)
        or type(raw.get("version")) is not int
        or raw["version"] != BUDGET_VERSION
    ):
        raise ValueError("invalid budget version")
    checked_at = _timestamp(raw.get("checked_at"))
    updated_at = _optional_timestamp(raw, "updated_at")
    currency = _currency(raw.get("currency"))
    error = raw.get("error")
    if error is not None and (not isinstance(error, str) or error not in BUDGET_ERROR_CODES):
        raise ValueError("invalid error code")
    budgets = raw.get("budgets")
    if not isinstance(budgets, list):
        raise ValueError("invalid budgets")
    routes: list[BudgetRoute] = []
    seen: set[str] = set()
    for item in budgets:
        route = _route(item)
        if route.route in seen:
            raise ValueError("duplicate route")
        seen.add(route.route)
        routes.append(route)
    return BudgetState(
        status="ok",
        checked_at=checked_at,
        updated_at=updated_at,
        currency=currency,
        error=error,
        routes=tuple(routes),
    )


def load_budget(path: Path) -> BudgetState:
    """Laad één gesanitiseerd bestand zonder writes of ruwe foutdetails."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return _parse(raw)
    except FileNotFoundError:
        return BudgetState(status="missing")
    except (OSError, ValueError, TypeError, AttributeError, OverflowError, RecursionError):
        return BudgetState(status="invalid", error="invalid_state")
