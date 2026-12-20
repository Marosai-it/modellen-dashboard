"""GTK-tests voor instellingen op de geïsoleerde testdisplay."""
from __future__ import annotations

import os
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
from modellen_dashboard.gtk_view import SettingsMenu  # noqa: E402
from modellen_dashboard.model import ModelInfo, Snapshot  # noqa: E402
from modellen_dashboard.settings import load_theme  # noqa: E402
from modellen_dashboard.sources import ROUTES  # noqa: E402
from modellen_dashboard.view import Row  # noqa: E402


def _drain() -> None:
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)


def _select(menu: SettingsMenu, theme: str) -> None:
    menu.theme_buttons[theme].set_active(True)
    _drain()


def test_settings_menu_radio_choices_retry_and_close():
    changes = []
    save_ok = True
    menu = None

    def record(theme: str) -> bool:
        changes.append(theme)
        menu.set_save_failed(not save_ok)
        return save_ok

    menu = SettingsMenu("light", record)
    window = Gtk.Window()
    window.set_child(menu)
    try:
        window.present()
        _drain()
        assert changes == []
        assert menu.theme == "light"
        assert not hasattr(menu, "theme_dropdown")
        assert {value: button.get_active() for value, button in menu.theme_buttons.items()} == {
            "system": False, "light": True, "dark": False,
        }
        assert [button.get_label() for button in menu.theme_buttons.values()] == ["Systeem", "Licht", "Donker"]
        assert Gtk.test_accessible_has_property(menu, Gtk.AccessibleProperty.LABEL)
        assert Gtk.test_accessible_has_property(menu.settings_popover, Gtk.AccessibleProperty.LABEL)
        assert menu.theme_buttons["system"].get_tooltip_text() == "Systeem volgt de thema-instelling van je desktop."
        assert menu.settings_popover.get_autohide()

        menu.popup()
        _drain()
        assert menu.settings_popover.get_visible()
        _select(menu, "system")
        assert changes == ["system"]
        assert not menu.settings_popover.get_visible()

        menu.popup()
        _drain()
        _select(menu, "dark")
        assert changes == ["system", "dark"]
        assert not menu.settings_popover.get_visible()

        save_ok = False
        menu.popup()
        _drain()
        _select(menu, "light")
        assert menu.settings_popover.get_visible()
        assert menu.error_label.get_visible()
        assert menu.retry_button.get_visible()
        menu.retry_button.emit("clicked")
        _drain()
        assert changes == ["system", "dark", "light", "light"]
        assert menu.settings_popover.get_visible()

        save_ok = True
        menu.retry_button.emit("clicked")
        _drain()
        assert changes == ["system", "dark", "light", "light", "light"]
        assert not menu.error_label.get_visible()
        assert not menu.retry_button.get_visible()
        assert not menu.settings_popover.get_visible()

        menu.popup()
        _drain()
        menu.close_button.emit("clicked")
        _drain()
        assert not menu.settings_popover.get_visible()
        assert changes == ["system", "dark", "light", "light", "light"]
    finally:
        menu.settings_popover.popdown()
        menu.set_popover(None)
        window.destroy()
        _drain()


def _snapshot() -> Snapshot:
    ts = "2026-12-20T10:00:00+00:00"
    info = ModelInfo(
        id="m", routes=["api"], first_seen=ts, last_seen=ts,
        catalog={"label": "Model"},
    )
    return Snapshot(
        ts=ts, models={"m": info},
        routes_ok={route: True for route in ROUTES},
        routes_error={route: "" for route in ROUTES},
        routes_checked=list(ROUTES), routes_with_prior_data=[],
    )


def _destroy_dashboard(dashboard) -> None:
    handler = getattr(dashboard, "_theme_handler", 0)
    if handler:
        dashboard.style_manager.disconnect(handler)
        dashboard._theme_handler = 0
    detail = getattr(dashboard, "detail_dialog", None)
    if detail is not None:
        detail.close()
        GLib.usleep(250000)
        _drain()
        dashboard.detail_dialog = None
    settings = getattr(dashboard, "settings_menu", None)
    if settings is not None:
        settings.settings_popover.popdown()
        settings.set_popover(None)
    window = getattr(dashboard, "window", None)
    if window is not None:
        dashboard.window = None
        window.destroy()
        _drain()
    provider = getattr(dashboard, "css_provider", None)
    if provider is not None:
        Gtk.StyleContext.remove_provider_for_display(Gdk.Display.get_default(), provider)
        dashboard.css_provider = None


def test_app_applies_saves_and_reloads_theme_without_init_write(tmp_path: Path, monkeypatch):
    style_manager = Adw.StyleManager.get_default()
    original_scheme = style_manager.get_color_scheme()
    apps = []
    writes = []
    snapshot = _snapshot()
    settings_path = tmp_path / "settings.json"
    real_save = app_module.save_theme

    def counting_save(path, theme):
        writes.append(theme)
        real_save(path, theme)

    original_run = Adw.Application.run
    original_init = Adw.Application.__init__

    def non_unique_init(application, *args, **kwargs):
        kwargs["flags"] = Gio.ApplicationFlags.NON_UNIQUE
        return original_init(application, *args, **kwargs)

    def run_and_quit(application, args):
        apps.append(application)

        def quit_loop():
            application.quit()
            return False

        GLib.timeout_add(50, quit_loop)
        return original_run(application, args)

    monkeypatch.setattr(Adw.Application, "__init__", non_unique_init)
    monkeypatch.setattr(Adw.Application, "run", run_and_quit)
    monkeypatch.setattr(GLib, "timeout_add_seconds", lambda *_: 0)
    monkeypatch.setattr(app_module, "load_state", lambda _state_dir: (snapshot, None, []))
    monkeypatch.setattr(app_module, "save_theme", counting_save)

    try:
        assert app_module.main(["--state-dir", str(tmp_path)]) == 0
        first = apps[-1]
        assert first.settings_menu.theme_buttons["system"].get_active()
        assert writes == []
        assert style_manager.get_color_scheme() == Adw.ColorScheme.DEFAULT

        first._open_model_detail(Row(model="m", label="Model", routes="api", is_new=False))
        _drain()
        assert first.detail_dialog is not None
        first.settings_menu.popup()
        _drain()
        _select(first.settings_menu, "dark")
        assert not first.settings_menu.settings_popover.get_visible()
        assert writes == ["dark"]
        assert load_theme(settings_path) == "dark"
        assert style_manager.get_color_scheme() == Adw.ColorScheme.FORCE_DARK
        assert first.theme_root.has_css_class("dark")
        assert first.detail_dialog.theme_root.has_css_class("dark")

        handler = first._theme_handler
        menu = first.settings_menu
        first.do_activate()
        assert first._theme_handler == handler
        assert first.settings_menu is menu
        _destroy_dashboard(first)

        assert app_module.main(["--state-dir", str(tmp_path)]) == 0
        second = apps[-1]
        assert writes == ["dark"]
        assert second.settings_menu.theme_buttons["dark"].get_active()
        assert style_manager.get_color_scheme() == Adw.ColorScheme.FORCE_DARK
        assert second.theme_root.has_css_class("dark")
        second._open_model_detail(Row(model="m", label="Model", routes="api", is_new=False))
        _drain()
        assert second.detail_dialog.theme_root.has_css_class("dark")

        def fail_save(_path, _theme):
            raise OSError("private path must not appear")

        monkeypatch.setattr(app_module, "save_theme", fail_save)
        second.settings_menu.popup()
        _drain()
        _select(second.settings_menu, "light")
        assert second.settings_menu.settings_popover.get_visible()
        assert style_manager.get_color_scheme() == Adw.ColorScheme.FORCE_LIGHT
        assert not second.theme_root.has_css_class("dark")
        assert not second.detail_dialog.theme_root.has_css_class("dark")
        assert second.settings_menu.error_label.get_visible()
        assert second.settings_menu.retry_button.get_visible()
        assert str(tmp_path) not in second.settings_menu.error_label.get_text()
        assert load_theme(settings_path) == "dark"

        monkeypatch.setattr(app_module, "save_theme", counting_save)
        second.settings_menu.retry_button.emit("clicked")
        _drain()
        assert not second.settings_menu.settings_popover.get_visible()
        assert not second.settings_menu.error_label.get_visible()
        assert not second.settings_menu.retry_button.get_visible()
        assert load_theme(settings_path) == "light"
        assert writes == ["dark", "light"]

        def fail_validation(_path, _theme):
            raise ValueError("invalid theme")

        monkeypatch.setattr(app_module, "save_theme", fail_validation)
        second.settings_menu.popup()
        _drain()
        _select(second.settings_menu, "dark")
        assert second.settings_menu.settings_popover.get_visible()
        assert second.settings_menu.error_label.get_visible()
        assert second.settings_menu.retry_button.get_visible()
        assert second.detail_dialog.theme_root.has_css_class("dark")
        assert load_theme(settings_path) == "light"

        monkeypatch.setattr(app_module, "save_theme", counting_save)
        second.settings_menu.retry_button.emit("clicked")
        _drain()
        assert not second.settings_menu.settings_popover.get_visible()
        assert not second.settings_menu.error_label.get_visible()
        assert load_theme(settings_path) == "dark"
        assert writes == ["dark", "light", "dark"]

        second.settings_menu.popup()
        _drain()
        _select(second.settings_menu, "system")
        assert not second.settings_menu.settings_popover.get_visible()
        assert style_manager.get_color_scheme() == Adw.ColorScheme.DEFAULT
        assert load_theme(settings_path) == "system"
        assert writes == ["dark", "light", "dark", "system"]
    finally:
        for dashboard in apps:
            _destroy_dashboard(dashboard)
        style_manager.set_color_scheme(original_scheme)
        _drain()
