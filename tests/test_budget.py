"""Synthetische tests voor de read-only budgetstate-lezer en presentatie (WO-6.41)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from modellen_dashboard import app
from modellen_dashboard.budget import BUDGET_ERROR_CODES, load_budget
from modellen_dashboard.view import build_budget_summary, dump_budget

T_CHECKED = "2026-12-24T10:00:00+00:00"
T_UPDATED = "2026-12-24T09:00:00+00:00"
T_RESET = "2027-01-01T00:00:00+01:00"
NOW = datetime(2026, 12, 24, 12, 0, 0, tzinfo=timezone.utc)


def _route(**changes):
    data = {
        "route": "api",
        "status": "ok",
        "initial": "10.00",
        "used": "5.50",
        "remaining": "4.50",
        "usage_percentage": "55.0",
        "reset_at": T_RESET,
        "payg_enabled": True,
    }
    data.update(changes)
    return data


def _payload(**changes):
    data = {
        "version": 1,
        "checked_at": T_CHECKED,
        "updated_at": T_UPDATED,
        "currency": "USD",
        "error": None,
        "budgets": [_route(), _route(route="vibe", payg_enabled=None, reset_at=None)],
        "unknown_top_field": {"anything": True},
    }
    data.update(changes)
    return data


def _write(tmp_path: Path, payload) -> Path:
    path = tmp_path / "budget.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _load(tmp_path: Path, payload):
    return load_budget(_write(tmp_path, payload))


def test_missing_file_is_explicit_and_creates_nothing(tmp_path: Path):
    path = tmp_path / "state" / "budget.json"
    result = load_budget(path)
    assert result.status == "missing"
    assert result.error is None
    assert result.routes == ()
    assert not path.exists()


def test_broken_json_is_invalid_without_raw_details(tmp_path: Path):
    path = tmp_path / "budget.json"
    path.write_text("{nope", encoding="utf-8")
    result = load_budget(path)
    assert result.status == "invalid"
    assert result.error == "invalid_state"


@pytest.mark.parametrize("change", [
    {"version": 2},
    {"version": "1"},
    {"version": True},
    {"checked_at": "not-a-timestamp"},
    {"checked_at": None},
    {"updated_at": "nope"},
    {"currency": 123},
    {"currency": ""},
    {"error": "boom"},
    {"budgets": {}},
    {"budgets": "api"},
    {"budgets": [_route(route="oidc")]},
    {"budgets": [_route(), _route()]},
    {"budgets": [_route(status="weird")]},
    {"budgets": [_route(initial=None)]},
    {"budgets": [_route(initial=10)]},
    {"budgets": [_route(initial=True)]},
    {"budgets": [_route(initial="NaN")]},
    {"budgets": [_route(initial="Infinity")]},
    {"budgets": [_route(initial="-0.01")]},
    {"budgets": [_route(usage_percentage="-1")]},
    {"budgets": [_route(reset_at="gisteren")]},
    {"budgets": [_route(payg_enabled="yes")]},
    {"budgets": [_route(status="unavailable")]},
    {"budgets": [_route(status="unavailable", initial=None, used=None, remaining=None, usage_percentage=None, reset_at=None, payg_enabled=None)] + [_route(status="unavailable", remaining="1.00")]},
])
def test_invalid_payloads(tmp_path: Path, change):
    result = _load(tmp_path, _payload(**change))
    assert result.status == "invalid"
    assert result.error == "invalid_state"


def test_valid_full_payload_is_whitelisted(tmp_path: Path):
    result = _load(tmp_path, _payload())
    assert result.status == "ok"
    assert result.checked_at == T_CHECKED
    assert result.updated_at == T_UPDATED
    assert result.currency == "USD"
    assert result.error is None
    assert [route.route for route in result.routes] == ["api", "vibe"]
    api = result.routes[0]
    assert api.status == "ok"
    assert api.initial == Decimal("10.00")
    assert api.used == Decimal("5.50")
    assert api.remaining == Decimal("4.50")
    assert api.usage_percentage == Decimal("55.0")
    assert api.reset_at == T_RESET
    assert api.payg_enabled is True
    vibe = result.routes[1]
    assert vibe.payg_enabled is None
    assert vibe.reset_at is None


def test_unavailable_route_without_amounts_is_valid(tmp_path: Path):
    entry = _route(status="unavailable", initial=None, used=None, remaining=None, usage_percentage=None, reset_at=None, payg_enabled=None)
    result = _load(tmp_path, _payload(budgets=[entry]))
    assert result.status == "ok"
    assert result.routes[0].status == "unavailable"
    assert result.routes[0].remaining is None


def test_usage_above_100_keeps_negative_remaining(tmp_path: Path):
    result = _load(tmp_path, _payload(budgets=[_route(usage_percentage="150.0", used="15.00", remaining="-5.00", payg_enabled=False)]))
    assert result.status == "ok"
    assert result.routes[0].remaining == Decimal("-5.00")
    assert result.routes[0].usage_percentage == Decimal("150.0")


def test_naive_timestamps_are_accepted_as_utc(tmp_path: Path):
    result = _load(tmp_path, _payload(checked_at="2026-12-24T10:00:00", updated_at=None, currency=None, error=None))
    assert result.status == "ok"
    assert result.checked_at == "2026-12-24T10:00:00"
    assert result.updated_at is None
    assert result.currency is None


@pytest.mark.parametrize("code", BUDGET_ERROR_CODES)
def test_fixed_error_codes_accepted(tmp_path: Path, code: str):
    result = _load(tmp_path, _payload(error=code, budgets=[], updated_at=None))
    assert result.status == "ok"
    assert result.error == code


def test_unknown_currency_is_kept_without_eur_assumption(tmp_path: Path):
    result = _load(tmp_path, _payload(currency="XYZ"))
    assert result.status == "ok"
    assert result.currency == "XYZ"


def _summary(tmp_path: Path, payload, now=NOW):
    return build_budget_summary(_load(tmp_path, payload), now)


def test_summary_missing_and_invalid(tmp_path: Path):
    missing = build_budget_summary(load_budget(tmp_path / "budget.json"), NOW)
    assert missing.status == "missing"
    assert "ontbreekt" in missing.message
    invalid = build_budget_summary(_load(tmp_path, {"version": 9}), NOW)
    assert invalid.status == "invalid"
    assert "invalid_state" in invalid.message


def test_summary_ok_formats_amounts(tmp_path: Path):
    summary = _summary(tmp_path, _payload())
    assert summary.status == "ok"
    assert summary.stale is False
    api = summary.routes[0]
    assert api.label == "API" and api.available
    assert api.headline == "Rest 4.50 USD van 10.00 USD"
    assert api.details[0] == "Gebruikt 5.50 USD · 55.0%"
    assert api.details[1].startswith("Reset: ") and api.details[1].endswith("PAYG aan")
    assert "Resetmoment onbekend" not in api.details[1]
    vibe = summary.routes[1]
    assert vibe.label == "Vibe"
    assert vibe.details[1].endswith("PAYG onbekend")
    assert "Resetmoment onbekend" in vibe.details[1]


def test_summary_formats_money_to_cents_and_percent_to_one_decimal(tmp_path: Path):
    payload = _payload(budgets=[_route(initial="25.5", used="13.18", remaining="12.32", usage_percentage="51.70073417")])
    route = _summary(tmp_path, payload).routes[0]
    assert route.headline == "Rest 12.32 USD van 25.50 USD"
    assert route.details[0] == "Gebruikt 13.18 USD · 51.7%"


def test_summary_warning_only_when_low_and_no_payg(tmp_path: Path):
    low_no_payg = _payload(budgets=[_route(remaining="0.50", used="9.50", usage_percentage="95.0", payg_enabled=False)])
    warning = _summary(tmp_path, low_no_payg).routes[0].warning
    assert "PAYG" in warning and "402" in warning
    at_threshold = _payload(budgets=[_route(remaining="1.00", used="9.00", usage_percentage="90.0", payg_enabled=False)])
    assert _summary(tmp_path, at_threshold).routes[0].warning == ""
    above = _payload(budgets=[_route(remaining="5.00", payg_enabled=False)])
    assert _summary(tmp_path, above).routes[0].warning == ""
    payg_true = _payload(budgets=[_route(remaining="0.50", payg_enabled=True)])
    assert _summary(tmp_path, payg_true).routes[0].warning == ""
    payg_none = _payload(budgets=[_route(remaining="0.50", payg_enabled=None)])
    assert _summary(tmp_path, payg_none).routes[0].warning == ""


def test_summary_over_budget_shows_negative_remaining(tmp_path: Path):
    payload = _payload(budgets=[_route(usage_percentage="150.0", used="15.00", remaining="-5.00", payg_enabled=False)])
    route = _summary(tmp_path, payload).routes[0]
    assert "-5.00 USD" in route.headline
    assert route.warning != ""


def test_summary_stale_and_error_message(tmp_path: Path):
    old = "2026-12-20T09:00:00+00:00"
    stale = _summary(tmp_path, _payload(updated_at=old, error="network"))
    assert stale.stale is True
    assert "network" in stale.message
    assert "verouderd" in stale.message
    never = _summary(tmp_path, _payload(updated_at=None))
    assert never.stale is True
    fresh = _summary(tmp_path, _payload())
    assert fresh.stale is False
    assert fresh.message == ""


def test_summary_unknown_currency_has_no_eur(tmp_path: Path):
    route = _summary(tmp_path, _payload(currency=None)).routes[0]
    assert "valuta onbekend" in route.headline
    assert "EUR" not in route.headline


def test_dump_budget_ok_and_missing(tmp_path: Path, capsys):
    text = dump_budget(_summary(tmp_path, _payload(budgets=[_route(remaining="0.50", payg_enabled=False)])))
    assert text.startswith("Budget:")
    assert "API:" in text and "PAYG uit" in text
    assert "Waarschuwing:" in text
    assert "Verouderd" not in text
    missing = dump_budget(build_budget_summary(load_budget(tmp_path / "leeg" / "budget.json"), NOW))
    assert "ontbreekt" in missing


def test_main_dump_budget_headless(tmp_path: Path, capsys):
    _write(tmp_path, _payload())
    assert app.main(["--state-dir", str(tmp_path), "--dump-budget"]) == 0
    out = capsys.readouterr().out
    assert "Budget:" in out
    assert "API:" in out and "Vibe:" in out
    assert "4.50 USD" in out


def test_main_dump_budget_missing_file_still_exit_0(tmp_path: Path, capsys):
    assert app.main(["--state-dir", str(tmp_path), "--dump-budget"]) == 0
    assert "ontbreekt" in capsys.readouterr().out
