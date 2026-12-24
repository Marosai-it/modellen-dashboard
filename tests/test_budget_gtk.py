"""GTK-tests voor de Budget-knop en het centrale BudgetDialog (WO-6.43/6.47/6.48)."""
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
from modellen_dashboard.detail_view import BudgetDialog  # noqa: E402
from modellen_dashboard.gtk_view import BudgetButton, SnapshotSummary  # noqa: E402
from modellen_dashboard.view import RouteStatus  # noqa: E402
from modellen_dashboard.view import BudgetSummary as BudgetSummaryModel  # noqa: E402
from modellen_dashboard.view import SnapshotSummary as SummaryModel  # noqa: E402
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


def _summary(**changes) -> BudgetSummaryModel:
    return build_budget_summary(_state(**changes), NOW)


def _texts(widget) -> list[str]:
    texts = []
    child = widget.get_first_child() if hasattr(widget, "get_first_child") else None
    while child is not None:
        if isinstance(child, Gtk.Label):
            texts.append(child.get_text())
        elif isinstance(child, Gtk.Button):
            texts.append(child.get_label() or "")
        else:
            texts.extend(_texts(child))
        child = child.get_next_sibling()
    return texts


# --- knop: statuskleuren, icoon, tooltip (inhoud zit in het dialog) ---

def test_missing_state_shows_message_in_tooltip_without_error_style():
    button = BudgetButton()
    button.set_budget(build_budget_summary(BudgetState(status="missing"), NOW))
    assert "ontbreekt" in button.get_tooltip_text()
    assert not button.has_css_class("status-error")
    assert button._icon.get_icon_name() == "dialog-information-symbolic"


def test_ok_state_with_low_remaining_warns_with_icon():
    button = BudgetButton()
    button.set_budget(_summary())
    assert button.has_css_class("status-error")
    assert button._icon.get_icon_name() == "dialog-warning-symbolic"
    assert "API: Rest 0.30 USD van 10.00 USD" in button.get_tooltip_text()


def test_ok_state_without_warning_is_success_styled():
    state = _state(routes=(BudgetRoute(
        route="api", status="ok", initial=Decimal("10.00"), used=Decimal("5.00"), remaining=Decimal("5.00"),
        usage_percentage=Decimal("50.0"), reset_at=None, payg_enabled=True,
    ),))
    button = BudgetButton()
    button.set_budget(build_budget_summary(state, NOW))
    assert button.has_css_class("status-success")
    assert button._icon.get_icon_name() == "emblem-ok-symbolic"
    assert "PAYG" not in button.get_tooltip_text()


def test_invalid_state_warns():
    button = BudgetButton()
    button.set_budget(build_budget_summary(BudgetState(status="invalid", error="invalid_state"), NOW))
    assert button.has_css_class("status-error")
    assert "onleesbaar" in button.get_tooltip_text()


# --- dialog: gecentreerde inhoud met kopregels, details, waarschuwing, sluitknoppen ---

def test_budget_dialog_content_and_close_buttons():
    dialog = BudgetDialog(_summary())
    texts = _texts(dialog.theme_root)
    assert "API: Rest 0.30 USD van 10.00 USD" in texts
    assert any(t.startswith("    Gebruikt 9.70 USD · 97.0%") for t in texts)
    assert any("PAYG uit" in t for t in texts)
    assert any("402" in t for t in texts)  # waarschuwingsrij
    assert "Vibe: Niet beschikbaar." in texts
    assert any(t.startswith("Laatste check:") for t in texts)
    assert any(t.startswith("Laatste write:") for t in texts)
    assert "Sluiten" in texts  # bottom-knop; de dialog heeft zelf al een X (WO-6.49)
    assert "✕" not in texts
    dialog.present()
    dialog.close()


def test_budget_dialog_missing_and_stale():
    dialog = BudgetDialog(build_budget_summary(BudgetState(status="missing"), NOW))
    assert any("ontbreekt" in t for t in _texts(dialog.theme_root))
    dialog.present()
    dialog.close()
    stale = BudgetDialog(_summary(updated_at="2026-12-20T09:00:00+00:00", error="network"))
    texts = _texts(stale.theme_root)
    assert any("network" in t for t in texts)
    assert any("verouderd" in t for t in texts)
    stale.present()
    stale.close()


def test_budget_dialog_close_notifies_callback():
    closed = []
    dialog = BudgetDialog(_summary(), on_close=closed.append)
    dialog.present()
    dialog.close()
    assert closed == [dialog]


# --- samenvattingsband: knop in de kopregel, niet in de route-rij ---

def test_budget_button_sits_in_top_row_not_in_homogeneous_routes_box():
    band = SnapshotSummary()
    assert band.budget_button.get_parent() is band.top_box
    assert band.headline.get_parent() is band.top_box
    band.set_summary(SummaryModel("kop", "detail", 1, [RouteStatus("api", "success", "API: ok", "d")], True, "ts"))
    band.set_budget(_summary())
    route_children = []
    child = band.routes_box.get_first_child()
    while child is not None:
        route_children.append(child)
        child = child.get_next_sibling()
    assert band.budget_button not in route_children
    assert len(route_children) == 1


def test_summary_band_visible_with_budget_only():
    band = SnapshotSummary()
    assert not band.get_visible()
    band.set_budget(_summary())
    assert band.get_visible()
    band.set_summary(None)
    assert band.get_visible()
    band.set_budget(None)
    assert not band.get_visible()


def test_summary_band_hidden_when_budget_missing_and_no_snapshot():
    band = SnapshotSummary()
    band.set_budget(build_budget_summary(BudgetState(status="missing"), NOW))
    assert not band.get_visible()
    band.set_summary(None)
    assert not band.get_visible()
