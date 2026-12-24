"""Budgetproducer: GET-only billing-endpoint → gesanitiseerde budget.json (WO-6.42, MD-001).

Draait onder de vibe-python (OIDC), net als de modelcollector. Alleen GET;
uitsluitend MISTRAL_BUDGET_KEY (budgetcredential) of Vibe OIDC — nooit de
algemene API-key-fallback. Schrijft state-contract v1 (zie budget.py) atomisch
0600. Raw responses en exceptionteksten verlaten dit proces nooit: fouten
worden vaste codes en stdout bevat geen bedragen.
"""
from __future__ import annotations

import argparse
import asyncio
import fcntl
import json
import math
import os
import sys
import tempfile
from contextlib import contextmanager
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from .budget import AMOUNT_FIELDS, BUDGET_ERROR_CODES, BUDGET_VERSION, BudgetState, load_budget
from .history import ensure_private_dir, parse_ts
from .prices import now_iso

DEFAULT_STATE_DIR = Path.home() / ".local" / "state" / "modellen-dashboard"

API_BASE = "https://api.mistral.ai/v1"
BILLING_PATH = "billing/budget"
FETCH_TIMEOUT = 10.0
CENT = Decimal("0.01")
# response-sleutel per interne route
ROUTE_KEYS = {"api": "api_budget", "vibe": "vibe_budget"}


class BudgetError(Exception):
    """Fout met vaste code; de tekst bevat nooit response- of exceptiondetails."""

    def __init__(self, code: str):
        if code not in BUDGET_ERROR_CODES:
            raise ValueError("onbekende foutcode")
        super().__init__(code)
        self.code = code


def fetch_billing() -> Any:
    """GET /v1/billing/budget via de vibe-credentialroute. Alleen onder vibe-python."""
    try:
        from vibe.core.platform_auth import MistralPlatformHTTPClient
        from vibe.core.platform_auth._api_key import ApiKeyPlatformCredentialProvider
        from vibe.core.platform_auth._http import PlatformCredentialUnavailable
        from vibe.setup.auth._cli_oidc_platform_credentials import (
            CliOidcPlatformCredentialProvider,
            default_cli_tenant_resolver,
        )
    except Exception as exc:
        raise BudgetError("unavailable") from exc

    api_key = os.environ.get("MISTRAL_BUDGET_KEY", "")
    try:
        credentials = (
            ApiKeyPlatformCredentialProvider.from_api_key(api_key)
            if api_key
            else CliOidcPlatformCredentialProvider(default_cli_tenant_resolver())
        )

        async def _fetch() -> Any:
            async with MistralPlatformHTTPClient(
                base_url=API_BASE, credentials=credentials, timeout=FETCH_TIMEOUT
            ) as client:
                return await client.get(BILLING_PATH)

        response = asyncio.run(_fetch())
    except PlatformCredentialUnavailable as exc:
        raise BudgetError("credential_unavailable") from exc
    except BudgetError:
        raise
    except Exception as exc:
        raise BudgetError("network") from exc
    if not getattr(response, "is_success", False):
        raise BudgetError("invalid_response")
    try:
        data = response.json()
    except Exception as exc:
        raise BudgetError("invalid_response") from exc
    if not isinstance(data, dict):
        raise BudgetError("invalid_response")
    return data


def _number(value: Any, *, minimum: float | None = None) -> Decimal:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise BudgetError("invalid_response")
    number = Decimal(str(value))
    if minimum is not None and number < Decimal(str(minimum)):
        raise BudgetError("invalid_response")
    return number


def _timestamp_or_none(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or parse_ts(value) is None:
        raise BudgetError("invalid_response")
    return value


def _bool_or_none(value: Any) -> bool | None:
    if value is None:
        return None
    if type(value) is not bool:
        raise BudgetError("invalid_response")
    return value


def _route_entry(entry: Any, root: dict[str, Any], route: str) -> dict[str, Any]:
    """Whitelist één route-entry; ontbrekend entry → unavailable zonder bedragen."""
    if entry is None or not isinstance(entry, dict):
        return {"route": route, "status": "unavailable", **{name: None for name in AMOUNT_FIELDS}, "reset_at": None, "payg_enabled": None}
    initial = _number(entry.get("initial_budget"), minimum=0)
    percentage = _number(entry.get("usage_percentage"), minimum=0)
    used = (initial * percentage / Decimal(100)).quantize(CENT, rounding=ROUND_HALF_UP)
    remaining = initial - used  # mag negatief zijn bij usage boven 100%
    reset_at = _timestamp_or_none(entry.get("reset_at", root.get("reset_at")))
    payg_source = entry["payg_enabled"] if "payg_enabled" in entry else root.get("payg_enabled")
    return {
        "route": route,
        "status": "ok",
        "initial": str(initial),
        "used": str(used),
        "remaining": str(remaining),
        "usage_percentage": str(percentage),
        "reset_at": reset_at,
        "payg_enabled": _bool_or_none(payg_source),
    }


def parse_billing(data: Any, *, checked_at: str) -> dict[str, Any]:
    """Pure whitelist van de billing-response naar state-contract v1."""
    if not isinstance(data, dict):
        raise BudgetError("invalid_response")
    currency = data.get("currency")
    if currency is not None and (not isinstance(currency, str) or not currency.strip()):
        raise BudgetError("invalid_response")
    budgets = [_route_entry(data.get(key), data, route) for route, key in ROUTE_KEYS.items()]
    return {
        "version": BUDGET_VERSION,
        "checked_at": checked_at,
        "updated_at": checked_at,
        "currency": currency,
        "error": None,
        "budgets": budgets,
    }


def _error_payload(checked_at: str, previous: BudgetState, code: str) -> dict[str, Any]:
    """Behoud vorige succesvolle data; alleen checked_at en error zijn nieuw."""
    budgets = []
    if previous.status == "ok":
        for route in previous.routes:
            budgets.append({
                "route": route.route,
                "status": route.status,
                **{name: (str(value) if value is not None else None) for name, value in (
                    ("initial", route.initial), ("used", route.used),
                    ("remaining", route.remaining), ("usage_percentage", route.usage_percentage),
                )},
                "reset_at": route.reset_at,
                "payg_enabled": route.payg_enabled,
            })
    return {
        "version": BUDGET_VERSION,
        "checked_at": checked_at,
        "updated_at": previous.updated_at if previous.status == "ok" else None,
        "currency": previous.currency if previous.status == "ok" else None,
        "error": code,
        "budgets": budgets,
    }


def save_budget(state_dir: Path, payload: dict[str, Any]) -> Path:
    """Atomische write; mislukte replace behoudt de oude file. Dir 0700, bestand 0600."""
    ensure_private_dir(state_dir)
    path = state_dir / "budget.json"
    fd, tmp = tempfile.mkstemp(prefix=".budget-", dir=state_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=1)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return path


@contextmanager
def _budget_lock(state_dir: Path):
    ensure_private_dir(state_dir)
    lock_path = state_dir / ".budget.lock"
    fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        os.chmod(lock_path, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def run(state_dir: Path, fetcher: Any = None, now: str | None = None) -> dict[str, Any]:
    """Haal budget op en schrijf budget.json; geef een summary zonder bedragen terug."""
    fetcher = fetcher or fetch_billing
    checked_at = now or now_iso()
    with _budget_lock(state_dir):
        previous = load_budget(state_dir / "budget.json")
        try:
            payload = parse_billing(fetcher(), checked_at=checked_at)
            error = None
        except BudgetError as exc:
            error = exc.code
            payload = _error_payload(checked_at, previous, error)
        save_budget(state_dir, payload)
    return {
        "ok": error is None,
        "checked_at": checked_at,
        "error": error,
        "routes": {entry["route"]: entry["status"] for entry in payload["budgets"]},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Budgetproducer: GET billing/budget → gesanitiseerde budget.json.")
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    args = parser.parse_args(argv)
    try:
        summary = run(args.state_dir)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": type(exc).__name__}, ensure_ascii=False))
        return 1
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
