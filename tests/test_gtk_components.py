from __future__ import annotations

import gc
import os
import weakref
from pathlib import Path

import pytest

gi = pytest.importorskip("gi")
try:
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, Gio, GLib, Gtk
except (ImportError, ValueError) as exc:
    pytest.skip(f"GTK4/libadwaita niet beschikbaar: {exc}", allow_module_level=True)

if os.environ.get("MODELLEN_DASHBOARD_SKIP_GTK"):
    pytest.skip("Geen geïsoleerde display voor GTK-widgettests", allow_module_level=True)
if not Gtk.init_check():
    pytest.skip("Geen display voor GTK-widgettests", allow_module_level=True)
Adw.init()

from modellen_dashboard import app as app_module  # noqa: E402
from modellen_dashboard.gtk_view import ModelTable, OperationBanner, RouteStatusButton, SnapshotSummary  # noqa: E402
from modellen_dashboard.gtk_view import LifespanTable, build_events_expander  # noqa: E402
from modellen_dashboard.lifespan import LifespanRow  # noqa: E402
from modellen_dashboard.model import HistoryEvent, ModelInfo, Snapshot  # noqa: E402
from modellen_dashboard.sources import ROUTES  # noqa: E402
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


def _label_widgets(widget) -> list[Gtk.Label]:
    if isinstance(widget, Gtk.Expander):
        widget = widget.get_child()
        if widget is None:
            return []
    labels = [widget] if isinstance(widget, Gtk.Label) else []
    child = widget.get_first_child()
    while child is not None:
        labels.extend(_label_widgets(child))
        child = child.get_next_sibling()
    return labels


def _labels(widget) -> list[str]:
    return [label.get_text() or "" for label in _label_widgets(widget)]


def _find_button(widget, label: str) -> Gtk.Button | None:
    if isinstance(widget, Gtk.Expander):
        widget = widget.get_child()
        if widget is None:
            return None
    if isinstance(widget, Gtk.Button) and widget.get_label() == label:
        return widget
    child = widget.get_first_child()
    while child is not None:
        found = _find_button(child, label)
        if found is not None:
            return found
        child = child.get_next_sibling()
    return None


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


def test_events_expander_counts_full_unread_and_stays_closed():
    events = [
        HistoryEvent(ts=f"2026-12-20T10:01:{i:02d}+00:00", route="api", event="model_new", model=f"m{i}")
        for i in range(60)
    ]
    expander = build_events_expander(events[:50], total_count=60, unread_count=60)
    assert not expander.get_expanded()
    assert "60 ongelezen (van 60)" in expander.get_label()
    assert sum("model_new" in text for text in _labels(expander)) == 50


def test_scrolled_events_expander_has_scrollable_viewport():
    events = [
        HistoryEvent(ts=f"2026-12-20T10:01:{i:02d}+00:00", route="api", event="model_new", model=f"m{i}")
        for i in range(60)
    ]
    expander = build_events_expander(events[:50], total_count=60, unread_count=60)
    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    content.append(expander)
    scroller = Gtk.ScrolledWindow()
    scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    scroller.set_vexpand(True)
    scroller.set_child(content)
    window = Gtk.Window()
    window.set_default_size(400, 300)
    window.set_child(scroller)
    window.present()
    expander.set_expanded(True)
    for _ in range(10):
        GLib.usleep(50000)
        _drain_events()
    try:
        adjustment = scroller.get_vadjustment()
        assert expander.get_height() > 0
        assert adjustment.get_upper() > adjustment.get_page_size()
    finally:
        window.destroy()
        _drain_events()


def test_app_integrates_no_data_healthy_routes_actions_events_and_theme(tmp_path, monkeypatch):
    style_manager = Adw.StyleManager.get_default()
    original_scheme = style_manager.get_color_scheme()
    captured = {}
    dashboard = None

    original_run = Adw.Application.run
    original_init = Adw.Application.__init__

    def non_unique_init(application, *args, **kwargs):
        kwargs["flags"] = Gio.ApplicationFlags.NON_UNIQUE
        return original_init(application, *args, **kwargs)

    monkeypatch.setattr(Adw.Application, "__init__", non_unique_init)

    def run_and_quit(application, args):
        captured["app"] = application
        def quit_loop():
            application.quit()
            return False
        GLib.timeout_add(50, quit_loop)
        return original_run(application, args)

    monkeypatch.setattr(Adw.Application, "run", run_and_quit)
    monkeypatch.setattr(GLib, "timeout_add_seconds", lambda *_: 0)
    monkeypatch.setattr(app_module, "load_state", lambda _state_dir: (None, None, []))
    try:
        assert app_module.main(["--state-dir", str(tmp_path)]) == 0
        dashboard = captured["app"]
        _drain_events()
        assert dashboard.content.get_parent().get_parent() is dashboard.scroller
        assert dashboard.scroller.get_parent() is dashboard.theme_root
        assert dashboard.scroller.get_vexpand()
        assert dashboard.window is not None
        assert dashboard.stack.get_visible_child_name() == "all"
        assert not dashboard.summary_band.get_visible()
        assert "Geen actuele gegevens beschikbaar" in dashboard.operation_banner._label.get_text()
        first_window = dashboard.window
        dashboard.do_activate()
        assert dashboard.window is first_window

        ts = "2026-12-20T10:00:00+00:00"
        info = ModelInfo(id="m", routes=["api"], first_seen=ts, last_seen=ts, catalog={"label": "Model"})
        snapshot = Snapshot(
            ts=ts, models={"m": info}, routes_ok={route: True for route in ROUTES},
            routes_error={route: "" for route in ROUTES},
            routes_checked=list(ROUTES), routes_with_prior_data=[],
        )
        events = [
            HistoryEvent(
                ts=f"2026-12-20T10:01:{i:02d}+00:00",
                route="api",
                event="model_new",
                model="m" if i == 0 else f"m{i}",
            )
            for i in range(60)
        ]
        monkeypatch.setattr(app_module, "load_state", lambda _state_dir: (snapshot, None, events))
        monkeypatch.setattr(app_module, "load_history", lambda _path: events)
        dashboard.reload()
        _drain_events()
        assert dashboard.summary_band.get_visible()
        assert dashboard.summary_band.headline.get_text().startswith("Bijgewerkt:")
        assert not dashboard.operation_banner.get_visible()
        assert dashboard.tables["all"].store.get_n_items() == 1
        assert dashboard.tables["api"].store.get_n_items() == 1
        assert dashboard.tables["oidc"].store.get_n_items() == 0
        assert dashboard.stack.get_visible_child_name() == "all"
        assert dashboard.switcher.get_parent() is dashboard.nav_row
        assert dashboard.header.get_title_widget() is not dashboard.switcher
        assert not hasattr(dashboard, "status_label")
        dashboard.events_expander.set_expanded(True)
        GLib.usleep(250000)
        _drain_events()
        dashboard.reload()
        _drain_events()
        assert dashboard.events_expander.get_expanded()
        assert dashboard.content.get_parent().get_parent() is dashboard.scroller
        dashboard.events_expander.set_expanded(False)
        _drain_events()
        assert not dashboard.events_expander.get_expanded()
        assert "60 ongelezen (van 60)" in dashboard.events_expander.get_label()
        assert sum("model_new" in text for text in _labels(dashboard.events_expander)) == 50
        assert dashboard.stack.get_page(dashboard.history_view).get_title() == "Geschiedenis — 60 ongelezen"
        details_button = _find_button(dashboard.tables["all"], "Details")
        assert details_button is not None
        details_button.emit("clicked")
        _drain_events()
        assert dashboard.detail_dialog is not None
        assert dashboard.detail_dialog.detail.model_id == "m"
        assert dashboard.detail_dialog.detail.timeline
        first_dialog = dashboard.detail_dialog
        dashboard._open_model_detail(Row(model="m", label="Model", routes="api", is_new=False))
        second_dialog = dashboard.detail_dialog
        assert second_dialog is not None and second_dialog is not first_dialog
        first_dialog.close()
        GLib.usleep(250000)
        _drain_events()
        assert dashboard.detail_dialog is second_dialog
        second_dialog.close()
        GLib.usleep(250000)
        _drain_events()
        assert dashboard.detail_dialog is None
        dashboard._open_model_detail(Row(model="missing", label="Missing", routes="api", is_new=False))
        assert "Model niet gevonden" in dashboard.operation_banner._label.get_text()
        dashboard._set_status()
        assert not dashboard.operation_banner.get_visible()
        mark_read = _find_button(dashboard.events_expander, "Als gelezen markeren")
        assert mark_read is not None
        events.extend(
            HistoryEvent(ts=f"2026-12-20T10:02:{i:02d}+00:00", route="api", event="model_new", model=f"new{i}")
            for i in range(10)
        )
        mark_read.emit("clicked")
        _drain_events()
        assert "20 ongelezen (van 70)" in dashboard.events_expander.get_label()
        assert dashboard.stack.get_page(dashboard.history_view).get_title() == "Geschiedenis — 20 ongelezen"
        assert sum("model_new" in text for text in _labels(dashboard.events_expander)) == 20
        dimmed = [label for label in _label_widgets(dashboard.history_view) if "dim-label" in label.get_css_classes()]
        assert len(dimmed) == 50
        children = []
        child = dashboard.content.get_first_child()
        while child is not None:
            children.append(child)
            child = child.get_next_sibling()
        assert children.index(dashboard.stack) < children.index(dashboard.events_expander)

        table = dashboard.tables["all"]
        table.search.set_text("geen-match")
        table.filter.changed(Gtk.FilterChange.DIFFERENT)
        _drain_events()
        assert table.empty_state.get_visible()
        dashboard.status.collector_exit_code = 1
        dashboard._set_status()
        assert not table.empty_state.get_visible()
        dashboard.status.collector_exit_code = None
        dashboard._set_status()
        assert table.empty_state.get_visible()
        table._clear_filters()

        dashboard.status.collector_state = "running"
        dashboard._set_status()
        assert not dashboard.refresh_btn.get_sensitive() and not dashboard.update_btn.get_sensitive()
        assert dashboard.refresh_spinner.get_visible() and dashboard.refresh_spinner.get_property("spinning")
        assert all(button.status.kind == "busy" for button in dashboard.summary_band._route_buttons)
        dashboard.status.collector_state = "idle"
        dashboard._set_status()
        assert dashboard.refresh_btn.get_sensitive() and dashboard.update_btn.get_sensitive()
        assert not dashboard.refresh_spinner.get_visible()

        assert _rgb(dashboard.refresh_btn) == (247, 245, 242)
        assert _rgb(dashboard.update_btn) == (36, 33, 31)
        style_manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        _drain_events()
        assert dashboard.theme_root.has_css_class("dark")
        assert _rgb(dashboard.refresh_btn) == (28, 26, 25)
        assert _rgb(dashboard.update_btn) == (245, 242, 239)
        style_manager.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
        _drain_events()
        assert not dashboard.theme_root.has_css_class("dark")

        collector_starts = []
        monkeypatch.setattr(
            app_module, "start_monitored_collector",
            lambda *_: collector_starts.append(True) or "running",
        )
        monkeypatch.setattr(
            app_module.threading, "Thread",
            lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("worker mag niet starten")),
        )
        dashboard.update()
        dashboard._auto_refresh()
        assert collector_starts == []
        dashboard.status.collector_state = "running"
        dialog = dashboard.update_dialog
        _find_button(dialog, "Update").emit("clicked")
        GLib.usleep(250000)
        _drain_events()
        assert not dialog.get_mapped()
        assert not dashboard.updating
        assert "Update niet gestart" in dashboard.status.update_message
        dashboard.status.collector_state = "idle"
        dashboard.status.update_message = ""
        dashboard.status.update_state = "idle"
        dashboard._set_status()

        confirmed = []
        dashboard._start_update = lambda: confirmed.append(True)
        dashboard.update()
        dialog = dashboard.update_dialog
        _find_button(dialog, "Update").emit("clicked")
        GLib.usleep(250000)
        _drain_events()
        assert confirmed == [True]
        assert dashboard.update_dialog is None
        assert not dialog.get_mapped()

        dashboard.update()
        dialog = dashboard.update_dialog
        _find_button(dialog, "Annuleren").emit("clicked")
        GLib.usleep(250000)
        _drain_events()
        assert confirmed == [True]
        assert dashboard.update_dialog is None
        assert not dialog.get_mapped()

        monkeypatch.setattr(Adw, "AlertDialog", None)
        with pytest.warns(DeprecationWarning):
            dashboard.update()
            dialog = dashboard.update_dialog
            _find_button(dialog, "Annuleren").emit("clicked")
            _drain_events()
        assert dashboard.update_dialog is None
        assert not dialog.get_mapped()
    finally:
        if dashboard is not None and dashboard.window is not None:
            if dashboard.detail_dialog is not None:
                dashboard.detail_dialog.close()
                GLib.usleep(250000)
                _drain_events()
            if dashboard.update_dialog is not None:
                if isinstance(dashboard.update_dialog, Adw.MessageDialog):
                    dashboard.update_dialog.destroy()
                else:
                    dashboard.update_dialog.close()
            dashboard.window.destroy()
            _drain_events()
            Gtk.StyleContext.remove_provider_for_display(Gdk.Display.get_default(), dashboard.css_provider)
        style_manager.set_color_scheme(original_scheme)
        _drain_events()


def _row_models(table) -> list[str]:
    return [table.sort_model.get_item(i).row.model for i in range(table.sort_model.get_n_items())]


def test_lifespan_header_sorting_reorders_every_column():
    table = LifespanTable()
    table.set_rows([
        LifespanRow(model="beta", status="actief", first_seen="2026-01-02", last_seen="2026-01-03",
                    appearances=2, removals=1, flapping=True, duration_s=20,
                    route_first={"api": "2026-01-02", "oidc": ""}),
        LifespanRow(model="alpha", status="verdwenen", first_seen="2026-01-01", last_seen="2026-01-05",
                    appearances=3, removals=2, flapping=True, duration_s=100,
                    route_first={"api": "", "oidc": "2026-01-01"}),
        LifespanRow(model="gamma", status="onbekend", first_seen="2026-01-03", last_seen="2026-01-04",
                    appearances=1, removals=0, flapping=False, duration_s=60,
                    route_first={"api": "2026-01-03", "oidc": "2026-01-02"}),
    ])
    assert _row_models(table) == ["alpha", "beta", "gamma"]
    expectations = [
        (["alpha", "beta", "gamma"], ["gamma", "beta", "alpha"]),
        (["beta", "gamma", "alpha"], ["alpha", "gamma", "beta"]),
        (["alpha", "beta", "gamma"], ["gamma", "beta", "alpha"]),
        (["beta", "gamma", "alpha"], ["alpha", "gamma", "beta"]),
        (["beta", "gamma", "alpha"], ["alpha", "gamma", "beta"]),
        (["gamma", "beta", "alpha"], ["alpha", "beta", "gamma"]),
        (["gamma", "beta", "alpha"], ["alpha", "beta", "gamma"]),
        (None, None),
        (["alpha", "beta", "gamma"], ["gamma", "beta", "alpha"]),
        (["beta", "alpha", "gamma"], ["gamma", "alpha", "beta"]),
    ]
    columns = table.column_view.get_columns()
    for index, (ascending, descending) in enumerate(expectations):
        column = columns.get_item(index)
        table.column_view.sort_by_column(column, Gtk.SortType.ASCENDING)
        if index == 7:
            assert _row_models(table)[0] == "gamma"
            assert set(_row_models(table)[1:]) == {"alpha", "beta"}
        else:
            assert _row_models(table) == ascending, column.get_title()
        table.column_view.sort_by_column(column, Gtk.SortType.DESCENDING)
        if index == 7:
            assert _row_models(table)[-1] == "gamma"
            assert set(_row_models(table)[:-1]) == {"alpha", "beta"}
        else:
            assert _row_models(table) == descending, column.get_title()


def test_lifespan_timestamp_sorting_uses_instants():
    earlier = "2026-12-20T14:05:03+01:00"  # 13:05 UTC
    later = "2026-12-20T13:30:00+00:00"  # 13:30 UTC; de ruwe tekst sorteert anders
    table = LifespanTable()
    table.set_rows([
        LifespanRow(model="later-utc", status="actief", first_seen=later, last_seen=later,
                    route_first={"api": later, "oidc": later}),
        LifespanRow(model="earlier-local", status="actief", first_seen=earlier, last_seen=earlier,
                    route_first={"api": earlier, "oidc": earlier}),
    ])
    columns = table.column_view.get_columns()
    for index in (2, 3, 8, 9):
        column = columns.get_item(index)
        table.column_view.sort_by_column(column, Gtk.SortType.ASCENDING)
        assert _row_models(table) == ["earlier-local", "later-utc"], column.get_title()
        table.column_view.sort_by_column(column, Gtk.SortType.DESCENDING)
        assert _row_models(table) == ["later-utc", "earlier-local"], column.get_title()


def test_model_table_header_sorting_still_works():
    table = ModelTable()
    table.set_rows([
        Row(model="b", label="B", routes="api", is_new=False, price_in_value=1),
        Row(model="a", label="A", routes="api", is_new=False, price_in_value=2),
    ])
    assert _row_models(table) == ["a", "b"]
    columns = table.column_view.get_columns()
    table.column_view.sort_by_column(columns.get_item(6), Gtk.SortType.ASCENDING)
    assert _row_models(table) == ["b", "a"]
    table.column_view.sort_by_column(columns.get_item(0), Gtk.SortType.DESCENDING)
    assert _row_models(table) == ["b", "a"]
    table.column_view.sort_by_column(columns.get_item(0), Gtk.SortType.ASCENDING)
    assert _row_models(table) == ["a", "b"]
