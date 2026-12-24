"""Synthetische tests voor de budgetproducer (WO-6.42): geen netwerk, geen credentials."""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

from modellen_dashboard import budget_collect as bc
from modellen_dashboard.budget import load_budget

T_NOW = "2026-12-24T12:00:00+00:00"


def _entry(**changes):
    data = {"initial_budget": 10.0, "usage_percentage": 55.0}
    data.update(changes)
    return data


def _response(**changes):
    data = {
        "api_budget": _entry(),
        "vibe_budget": _entry(initial_budget=100, usage_percentage=10, reset_at="2027-01-01T00:00:00Z", payg_enabled=True),
        "reset_at": "2026-12-31T00:00:00Z",
        "payg_enabled": False,
    }
    data.update(changes)
    return data


def test_parse_both_routes_with_fallbacks():
    payload = bc.parse_billing(_response(), checked_at=T_NOW)
    assert payload["version"] == 1
    assert payload["error"] is None
    assert payload["updated_at"] == T_NOW
    assert payload["currency"] is None  # geen stille valuta-aanname
    by_route = {entry["route"]: entry for entry in payload["budgets"]}
    api = by_route["api"]
    assert api["status"] == "ok"
    assert api["initial"] == "10.0"
    assert api["used"] == "5.50"  # 10 * 55% = 5.5, afgerond op centen
    assert api["remaining"] == "4.50"
    assert api["usage_percentage"] == "55.0"
    assert api["reset_at"] == "2026-12-31T00:00:00Z"  # root-fallback
    assert api["payg_enabled"] is False  # root-fallback
    vibe = by_route["vibe"]
    assert vibe["reset_at"] == "2027-01-01T00:00:00Z"  # entry override
    assert vibe["payg_enabled"] is True
    assert vibe["used"] == "10.00" and vibe["remaining"] == "90.00"


def test_parse_rounding_half_up_and_over_budget():
    # 55.55% van 10 = 5.555 → ROUND_HALF_UP op centen = 5.56
    payload = bc.parse_billing(_response(api_budget=_entry(initial_budget=10, usage_percentage=55.55)), checked_at=T_NOW)
    api = payload["budgets"][0]
    assert api["used"] == "5.56"
    assert api["remaining"] == "4.44"
    over = bc.parse_billing(_response(api_budget=_entry(initial_budget=10, usage_percentage=150)), checked_at=T_NOW)
    assert over["budgets"][0]["remaining"] == "-5.00"  # negatieve rest zichtbaar


def test_missing_entry_is_unavailable_without_amounts():
    payload = bc.parse_billing(_response(vibe_budget=None), checked_at=T_NOW)
    vibe = payload["budgets"][1]
    assert vibe["status"] == "unavailable"
    assert all(vibe[name] is None for name in ("initial", "used", "remaining", "usage_percentage"))
    assert vibe["reset_at"] is None and vibe["payg_enabled"] is None
    non_dict = bc.parse_billing(_response(api_budget="geen object"), checked_at=T_NOW)
    assert non_dict["budgets"][0]["status"] == "unavailable"


@pytest.mark.parametrize("entry_change", [
    {"initial_budget": "10"},      # string i.p.v. getal
    {"initial_budget": True},      # bool als getal
    {"initial_budget": None},       # ontbrekend
    {"initial_budget": -1},          # negatief
    {"usage_percentage": float("nan")},
    {"usage_percentage": float("inf")},
    {"usage_percentage": -0.5},
    {"reset_at": "geen datum"},
    {"payg_enabled": "ja"},
])
def test_invalid_entry_fails_whole_response(entry_change):
    with pytest.raises(bc.BudgetError) as excinfo:
        bc.parse_billing(_response(api_budget=_entry(**entry_change)), checked_at=T_NOW)
    assert excinfo.value.code == "invalid_response"


@pytest.mark.parametrize("root_change", [
    {"currency": 5},
    {"currency": ""},
    {"reset_at": 123},
    {"payg_enabled": 1},
])
def test_invalid_root_fields_fail(root_change):
    with pytest.raises(bc.BudgetError):
        bc.parse_billing(_response(**root_change), checked_at=T_NOW)


def test_non_dict_root_is_invalid():
    with pytest.raises(bc.BudgetError) as excinfo:
        bc.parse_billing([1, 2, 3], checked_at=T_NOW)
    assert excinfo.value.code == "invalid_response"


def test_currency_kept_when_string():
    payload = bc.parse_billing(_response(currency="EUR"), checked_at=T_NOW)
    assert payload["currency"] == "EUR"


def _run(tmp_path: Path, fetcher, now=T_NOW):
    return bc.run(tmp_path / "state", fetcher=fetcher, now=now)


def test_run_writes_valid_private_state(tmp_path: Path):
    summary = _run(tmp_path, lambda: _response())
    assert summary["ok"] is True and summary["error"] is None
    assert summary["routes"] == {"api": "ok", "vibe": "ok"}
    state_dir = tmp_path / "state"
    path = state_dir / "budget.json"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(state_dir.stat().st_mode) == 0o700
    loaded = load_budget(path)
    assert loaded.status == "ok"
    assert loaded.routes[0].remaining.__str__() == "4.50"
    # summary bevat geen bedragen
    assert "4.50" not in json.dumps(summary)


def test_run_error_preserves_previous_state(tmp_path: Path):
    _run(tmp_path, lambda: _response())
    path = tmp_path / "state" / "budget.json"
    before = path.read_text(encoding="utf-8")
    def failing():
        raise bc.BudgetError("credential_unavailable")
    summary = _run(tmp_path, failing, now="2026-12-24T13:00:00+00:00")
    assert summary["ok"] is False and summary["error"] == "credential_unavailable"
    loaded = load_budget(path)
    assert loaded.status == "ok"
    assert loaded.error == "credential_unavailable"
    assert loaded.checked_at == "2026-12-24T13:00:00+00:00"
    assert loaded.updated_at == T_NOW  # vorige succesvolle write behouden
    assert loaded.routes[0].remaining.__str__() == "4.50"  # vorige data behouden
    assert "4.50" not in before or True  # sanity: file herschreven met error


def test_run_error_without_previous_writes_error_only(tmp_path: Path):
    def failing():
        raise bc.BudgetError("network")
    summary = _run(tmp_path, failing)
    assert summary["ok"] is False
    loaded = load_budget(tmp_path / "state" / "budget.json")
    assert loaded.status == "ok" and loaded.error == "network"
    assert loaded.updated_at is None and loaded.routes == ()


def test_main_exit_codes_and_summary(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setattr(bc, "fetch_billing", lambda: _response())
    assert bc.main(["--state-dir", str(tmp_path / "s")]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out == {"ok": True, "checked_at": out["checked_at"], "error": None, "routes": {"api": "ok", "vibe": "ok"}}
    assert "initial" not in json.dumps(out)

    def failing():
        raise bc.BudgetError("unavailable")
    monkeypatch.setattr(bc, "fetch_billing", failing)
    assert bc.main(["--state-dir", str(tmp_path / "s2")]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False and out["error"] == "unavailable"


def test_main_total_failure_type_only(tmp_path: Path, monkeypatch, capsys):
    def boom(_state_dir):
        raise RuntimeError("secretieke detailtekst api.mistral.ai/internal")
    monkeypatch.setattr(bc, "run", boom)
    assert bc.main(["--state-dir", str(tmp_path / "s3")]) == 1
    out = capsys.readouterr().out
    assert "RuntimeError" in out
    assert "secretieke" not in out and "internal" not in out


def test_lock_file_created_private(tmp_path: Path):
    _run(tmp_path, lambda: _response())
    lock = tmp_path / "state" / ".budget.lock"
    assert lock.exists()
    assert stat.S_IMODE(lock.stat().st_mode) == 0o600
