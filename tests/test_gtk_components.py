from __future__ import annotations

import gc
import weakref
from pathlib import Path

import pytest

gi = pytest.importorskip("gi")
try:
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, GLib, Gtk
except (ImportError, ValueError) as exc:
    pytest.skip(f"GTK4/libadwaita niet beschikbaar: {exc}", allow_module_level=True)

if not Gtk.init_check():
    pytest.skip("Geen display voor GTK-widgettests", allow_module_level=True)
Adw.init()

from modellen_dashboard.gtk_view import ModelTable, OperationBanner, RouteStatusButton, SnapshotSummary  # noqa: E402
from modellen_dashboard.view import Row, RouteStatus, SnapshotSummary as SummaryModel  # noqa: E402

CSS_PATH = Path(__file__).parents[1] / "src" / "modellen_dashboard" / "style.css"


def _status(kind: str = "success", route: str = "api") -> RouteStatus:
    return RouteStatus(route, kind, f"{route}: status {kind}", f"Details voor {route}")


def _summary(*routes: RouteStatus) -> SummaryModel:
    return SummaryModel("Bijgewerkt: 1 model", "Details", 1, list(routes), True, "20 dec 2026 · 10:00 UTC")


def _drain_events() -> None:
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)


def _rgb(widget: Gtk.Widget) -> tuple[int, int, int]:
    color = widget.get_color()
    return tuple(round(channel * 255) for channel in (color.red, color.green, color.blue))


def test_route_button_has_accessible_name_and_clicked_opens_popover(monkeypatch):
    original = Gtk.Button.update_property
    calls = []
    def capture(_self, properties, values):
        calls.append((properties, values))
        return original(_self, properties, values)
    monkeypatch.setattr(Gtk.Button, "update_property", capture)
    button = RouteStatusButton(_status())
    assert calls == [([Gtk.AccessibleProperty.LABEL], ["api: status success. Details voor api"])]
    assert Gtk.test_accessible_has_property(button, Gtk.AccessibleProperty.LABEL)
    assert button.get_focusable()
    assert button.get_tooltip_text() == "Details voor api"
    assert "status-success" in button.get_css_classes()
    window = Gtk.Window()
    window.set_child(button)
    window.present()
    try:
        button.emit("clicked")  # Enter/spatie zenden hetzelfde signaal.
        _drain_events()
        assert button._popover.get_visible()
    finally:
        window.destroy()


def test_summary_cleanup_and_popover_tokens():
    errors = []
    provider = Gtk.CssProvider()
    provider.connect("parsing-error", lambda _p, _section, error: errors.append(error.message))
    provider.load_from_path(str(CSS_PATH))
    display = Gdk.Display.get_default()
    Gtk.StyleContext.add_provider_for_display(display, provider, 800)
    root = Gtk.Box()
    root.add_css_class("dashboard")
    band = SnapshotSummary()
    root.append(band)
    window = Gtk.Window()
    window.set_child(root)
    try:
        band.set_summary(_summary(_status()))
        window.present()
        old_button = band._route_buttons[0]
        old_popover = old_button._popover
        button_ref = weakref.ref(old_button)
        popover_ref = weakref.ref(old_popover)
        old_button.emit("clicked")
        _drain_events()
        detail = old_popover.get_child()
        assert old_popover.get_visible()
        assert _rgb(detail) == (36, 33, 31)
        root.add_css_class("dark")
        _drain_events()
        assert _rgb(detail) == (245, 242, 239)
        band.set_summary(_summary(_status(route="oidc")))
        _drain_events()
        del old_button, old_popover, detail
        gc.collect()
        _drain_events()
        assert button_ref() is None
        assert popover_ref() is None
        assert errors == []
    finally:
        window.destroy()
        _drain_events()
        Gtk.StyleContext.remove_provider_for_display(display, provider)


def test_busy_route_uses_spinner_and_summary_replaces_old_buttons():
    busy = RouteStatusButton(_status("busy"))
    indicator = busy.get_child().get_first_child()
    assert isinstance(indicator, Gtk.Spinner)
    assert indicator.get_property("spinning")
    band = SnapshotSummary()
    assert not band.get_visible()
    band.set_summary(_summary(_status(), _status(route="oidc"), _status(route="catalog")))
    assert band.get_visible()
    assert band.headline.get_text() == "Bijgewerkt: 1 model"
    assert band.headline.get_tooltip_text() == "20 dec 2026 · 10:00 UTC"
    assert len(band._route_buttons) == 3
    band.set_summary(_summary(_status(route="oidc")))
    assert len(band._route_buttons) == 1
    assert band._route_buttons[0].status.route == "oidc"
    band.set_summary(None)
    assert not band.get_visible()


def test_operation_banner_keeps_busy_and_error_independent():
    banner = OperationBanner()
    banner.set_messages([])
    assert not banner.get_visible()
    banner.set_messages(["Nieuwe gegevens ophalen…"], busy=True)
    assert banner.get_visible()
    assert "operation-busy" in banner.get_css_classes()
    assert banner._spinner.get_visible() and banner._spinner.get_property("spinning")
    assert not banner._icon.get_visible()
    banner.set_messages(["Ophalen…", "Update mislukt"], busy=True, error=True)
    assert "operation-error" in banner.get_css_classes()
    assert banner._spinner.get_visible() and banner._icon.get_visible()
    assert banner._label.get_text() == "Ophalen…  |  Update mislukt"
    banner.set_messages(["Update gereed"])
    assert "operation-info" in banner.get_css_classes()
    assert not banner._spinner.get_visible()
    assert banner._icon.get_visible()


def test_model_table_distinguishes_no_data_from_filtered_empty():
    table = ModelTable()
    assert table.empty_state.get_visible()
    assert not table._scroll.get_visible()
    assert table.empty_state._title.get_text() == "Geen modellen in deze weergave."
    assert not table.empty_state._action.get_visible()
    row = Row(model="m", label="Model", routes="api", is_new=False)
    table.set_rows([row])
    assert not table.empty_state.get_visible()
    assert table._scroll.get_visible()
    table.search.set_text("geen-match")
    table.filter.changed(Gtk.FilterChange.DIFFERENT)
    _drain_events()
    assert table.empty_state.get_visible()
    assert table.empty_state._title.get_text() == "Geen modellen passen bij deze filters."
    assert table.empty_state._action.get_visible()
    table.empty_state._action.emit("clicked")
    _drain_events()
    assert table.search.get_text() == ""
    assert table.sort_model.get_n_items() == 1
    assert table._scroll.get_visible()
    table.search.set_text("geen-match")
    table.filter.changed(Gtk.FilterChange.DIFFERENT)
    table.set_rows([])
    _drain_events()
    assert table.empty_state._title.get_text() == "Geen modellen in deze weergave."
    assert not table.empty_state._action.get_visible()
