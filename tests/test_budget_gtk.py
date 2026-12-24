"""GTK-tests voor de Budget-knop en -popover (WO-6.43) op de geïsoleerde display."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

gi = pytest.importorskip("gi")
try:
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk
except (ImportError, ValueError) as exc:
    pytest.skip(f"GTK4/libadwaita niet beschikbaar: {exc}", allow_module_level=True)

if os.environ.get("MODELLEN_DASHBOARD_SKIP_GTK"):
    pytest.skip("Geen geïsoleerde display voor GTK-widgettests", allow_module_level=True)
if not Gtk.init_check():
    pytest.skip("Geen display voor GTK-widgettests", allow_module_level=True)
Adw.init()

from modellen_dashboard.budget import BudgetRoute, BudgetState  # noqa: E402
from modellen_dashboard.gtk_view import BudgetButton, SnapshotSummary  # noqa: E402
from modellen_dashboard.view import build_budget_summary  # noqa: E402

NOW = datetime(2026, 12, 24, 12, 0, 0, tzinfo=timezone.utc)


def _state(**changes) -> BudgetState:
    routes = (
        BudgetRoute(
            route="api", status="ok",
            initial=Decimal("10.00"), used=Decimal("9.70"), remaining=Decimal("0.30"),
            usage_percentage=Decimal("97.0"), reset_at="2027-01-01T00:00:00+01:00", payg_enabled=False,
        ),
        BudgetRoute(route="vibe", status="unavailable"),
    )
    data = dict(status="ok", checked_at="2026-12-24T10:00:00+00:00", updated_at="2026-12-24T09:00:00+00:00",
                currency="USD", error=None, routes=routes)
    data.update(changes)
    return BudgetState(**data)


def _labels(widget) -> list[str]:
    texts = []
    child = widget.get_first_child() if hasattr(widget, "get_first_child") else None
    while child is not None:
        if isinstance(child, Gtk.Label):
            texts.append(child.get_text())
        else:
            texts.extend(_labels(child))
        child = child.get_next_sibling()
    return texts


def test_missing_state_shows_message_without_error_style():
    button = BudgetButton()
    button.set_budget(build_budget_summary(BudgetState(status="missing"), NOW))
    assert "ontbreekt" in button.get_tooltip_text()
    assert any("ontbreekt" in text for text in _labels(button._content))
    assert not button.has_css_class("status-error")
    assert button._icon.get_icon_name() == "dialog-information-symbolic"


def test_ok_state_with_low_remaining_warns_with_icon_and_text():
    button = BudgetButton()
    button.set_budget(build_budget_summary(_state(), NOW))
    assert button.has_css_class("status-error")
    assert button._icon.get_icon_name() == "dialog-warning-symbolic"
    texts = _labels(button._content)
    assert any(text == "API: Rest 0.30 USD van 10.00 USD" for text in texts)
    assert any(text.startswith("    Gebruikt 9.70 USD · 97.0%") for text in texts)
    assert any("PAYG uit" in text for text in texts)
    assert any("402" in text for text in texts)  # waarschuwingsrij met icoon
    assert any(text == "Vibe: Niet beschikbaar." for text in texts)
    assert any("Laatste check:" in text for text in texts)


def test_ok_state_without_warning_is_success_styled():
    state = _state(routes=(BudgetRoute(
        route="api", status="ok", initial=Decimal("10.00"), used=Decimal("5.00"), remaining=Decimal("5.00"),
        usage_percentage=Decimal("50.0"), reset_at=None, payg_enabled=True,
    ),))
    button = BudgetButton()
    button.set_budget(build_budget_summary(state, NOW))
    assert button.has_css_class("status-success")
    assert button._icon.get_icon_name() == "emblem-ok-symbolic"
    texts = _labels(button._content)
    assert any("PAYG aan" in text for text in texts)
    assert not any("Waarschuwing:" in text for text in texts)
    assert any("Resetmoment onbekend" in text for text in texts)


def test_stale_state_is_marked():
    state = _state(updated_at="2026-12-20T09:00:00+00:00", error="network")
    button = BudgetButton()
    button.set_budget(build_budget_summary(state, NOW))
    texts = _labels(button._content)
    assert any("network" in text for text in texts)
    assert any("verouderd" in text for text in texts)


def test_invalid_state_warns():
    button = BudgetButton()
    button.set_budget(build_budget_summary(BudgetState(status="invalid", error="invalid_state"), NOW))
    assert button.has_css_class("status-error")
    assert any("onleesbaar" in text for text in _labels(button._content))


def test_repeated_updates_rebuild_popover_cleanly():
    button = BudgetButton()
    button.set_budget(build_budget_summary(_state(), NOW))
    button.set_budget(build_budget_summary(BudgetState(status="missing"), NOW))
    assert any("ontbreekt" in text for text in _labels(button._content))
    button.close_popover()
    button.close_popover()  # idempotent
    button.set_budget(build_budget_summary(_state(), NOW))
    assert button._popover is not None


def test_summary_band_visible_with_budget_only():
    band = SnapshotSummary()
    assert not band.get_visible()
    band.set_budget(build_budget_summary(_state(), NOW))
    assert band.get_visible()
    band.set_summary(None)
    assert band.get_visible()  # budget houdt de band zichtbaar
    band.set_budget(None)
    assert not band.get_visible()


def test_summary_band_hidden_when_budget_missing_and_no_snapshot():
    band = SnapshotSummary()
    band.set_budget(build_budget_summary(BudgetState(status="missing"), NOW))
    assert not band.get_visible()  # "missing" is geen toonbare data
    band.set_summary(None)
    assert not band.get_visible()


def test_budget_button_sits_in_top_row_not_in_homogeneous_routes_box():
    from modellen_dashboard.view import RouteStatus, SnapshotSummary as SummaryModel
    band = SnapshotSummary()
    assert band.budget_button.get_parent() is band.top_box
    assert band.headline.get_parent() is band.top_box
    band.set_summary(SummaryModel("kop", "detail", 1, [RouteStatus("api", "success", "API: ok", "d")], True, "ts"))
    band.set_budget(build_budget_summary(_state(), NOW))
    route_children = []
    child = band.routes_box.get_first_child()
    while child is not None:
        route_children.append(child)
        child = child.get_next_sibling()
    assert band.budget_button not in route_children
    assert len(route_children) == 1  # alleen de route-knop; de budgetknop staat in de kopregel
