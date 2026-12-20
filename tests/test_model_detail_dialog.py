from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

gi = pytest.importorskip("gi")
try:
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, GLib, Gtk
except (ImportError, ValueError) as exc:
    pytest.skip(f"GTK4/libadwaita niet beschikbaar: {exc}", allow_module_level=True)

if os.environ.get("MODELLEN_DASHBOARD_SKIP_GTK"):
    pytest.skip("Geen geïsoleerde display voor GTK-widgettests", allow_module_level=True)
if not Gtk.init_check():
    pytest.skip("Geen display voor GTK-widgettests", allow_module_level=True)
Adw.init()

from modellen_dashboard.detail_view import ModelDetailDialog  # noqa: E402
from modellen_dashboard.lifespan import LifespanRow  # noqa: E402
from modellen_dashboard.model import HistoryEvent, ModelInfo, Snapshot  # noqa: E402
from modellen_dashboard.sources import ROUTES  # noqa: E402
from modellen_dashboard.view import build_model_detail  # noqa: E402

TS = "2026-12-20T10:00:00+00:00"
T2 = "2026-12-21T10:00:00+00:00"
CSS_PATH = Path(__file__).parents[1] / "src" / "modellen_dashboard" / "style.css"


def _drain() -> None:
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)


def _labels(widget) -> list[str]:
    result = [widget.get_text() or ""] if isinstance(widget, Gtk.Label) else []
    child = widget.get_first_child()
    while child is not None:
        result.extend(_labels(child))
        child = child.get_next_sibling()
    return result


def _wrap_states(widget) -> list[tuple[str, bool]]:
    result = [(widget.get_text() or "", widget.get_wrap())] if isinstance(widget, Gtk.Label) else []
    child = widget.get_first_child()
    while child is not None:
        result.extend(_wrap_states(child))
        child = child.get_next_sibling()
    return result


def _children(widget) -> int:
    count = 0
    child = widget.get_first_child()
    while child is not None:
        count += 1
        child = child.get_next_sibling()
    return count


def _rgb(widget: Gtk.Widget) -> tuple[int, int, int]:
    color = widget.get_color()
    return tuple(round(channel * 255) for channel in (color.red, color.green, color.blue))


def _info(full: bool = True) -> ModelInfo:
    if not full:
        return ModelInfo(id="api-only", routes=["api"], first_seen=TS, last_seen=TS)
    return ModelInfo(
        id="mistral-large-4-0",
        routes=list(ROUTES),
        first_seen=TS,
        last_seen=TS,
        catalog={
            "label": "Mistral Large 4",
            "description": "Flagship model",
            "publisher": "mistral",
            "max_context_length": 1048576,
            "vision": True,
            "function_calling": True,
            "reasoning": ["low", "high"],
            "recommended": True,
            "catalog_sources": ["credential-fragment"],
        },
        price={"input": 0.7, "output": 2.1, "cached_input": 0.07, "currency": "USD"},
    )


def _snapshot(info: ModelInfo, ts=TS) -> Snapshot:
    return Snapshot(
        ts=ts,
        models={info.id: info},
        routes_ok={route: True for route in ROUTES},
        routes_error={route: "" for route in ROUTES},
        routes_checked=list(ROUTES),
        routes_with_prior_data=[],
    )


def _detail(info: ModelInfo, event_count: int = 1):
    events = [
        HistoryEvent(ts=f"2026-12-20T10:00:{index:02d}+00:00", route="api", event="model_new", model=info.id)
        for index in range(event_count)
    ]
    if event_count:
        events.append(HistoryEvent(
            ts="2026-12-20T11:00:00+00:00",
            route="prices",
            event="price_changed",
            model=info.id,
            detail=json.dumps({"old": {"input": 1.0}, "new": {"input": 0.7}}),
        ))
    lifespan = LifespanRow(model=info.id, status="actief", first_seen=TS, last_seen=TS, duration_s=60)
    return build_model_detail(info, lifespan, events, _snapshot(info))


def _price_event(ts: str, metric: str, old, new, old_currency="USD", new_currency=None) -> HistoryEvent:
    new_currency = new_currency or old_currency
    return HistoryEvent(
        ts=ts,
        route="prices",
        event="price_changed",
        model="m",
        detail=json.dumps({
            "old": {metric: old, "currency": old_currency},
            "new": {metric: new, "currency": new_currency},
        }),
    )


def _chart_info() -> ModelInfo:
    return ModelInfo(
        id="m",
        routes=["api"],
        first_seen=TS,
        last_seen=T2,
        catalog={"label": "Model"},
        price={"input": 0.7, "output": 0.8, "cached_input": 0.1, "currency": "EUR"},
    )


def test_detail_dialog_shows_identity_routes_prices_and_timeline():
    dialog = ModelDetailDialog(_detail(_info()))
    dialog.present()
    _drain()
    try:
        assert dialog.get_mapped()
        assert dialog.title_label.get_text() == "Mistral Large 4"
        assert dialog.avatar.get_text() == "ML"
        assert len(dialog.route_chips) == len(ROUTES)
        assert len(dialog.price_rows) == 3
        assert not dialog.events_button.get_visible()
        texts = _labels(dialog)
        assert any("Flagship model" in text for text in texts)
        assert any("$0.7/Mtok" in text for text in texts)
        assert any("Prijs gedaald" in text for text in texts)
        assert any("Bijgewerkt:" in text for text in texts)
        assert Gtk.test_accessible_has_property(dialog.events_box, Gtk.AccessibleProperty.LABEL)
        assert not any("credential-fragment" in text or "catalog_sources" in text for text in texts)
    finally:
        dialog.close()
        GLib.usleep(250000)
        _drain()
    assert not dialog.get_mapped()


def test_detail_dialog_missing_metadata_and_show_all():
    dialog = ModelDetailDialog(_detail(_info(full=False), event_count=7))
    dialog.present()
    _drain()
    try:
        texts = _labels(dialog)
        assert "Geen beschrijving beschikbaar." in texts
        assert "Uitgever onbekend" in texts
        assert "Niet bekend" in texts
        assert dialog.events_button.get_visible()
        assert dialog.events_button.get_label() == "Toon alle"
        assert _children(dialog.events_box) == 5

        dialog.events_button.emit("clicked")
        _drain()
        assert dialog.events_button.get_label() == "Toon minder"
        assert _children(dialog.events_box) == 8  # 7 model-events + 1 prijs-event

        dialog.events_button.emit("clicked")
        _drain()
        assert dialog.events_button.get_label() == "Toon alle"
        assert _children(dialog.events_box) == 5
    finally:
        dialog.close()
        GLib.usleep(250000)
        _drain()


def test_detail_dialog_avatar_contrast_in_light_and_dark():
    style_manager = Adw.StyleManager.get_default()
    original_scheme = style_manager.get_color_scheme()
    provider = Gtk.CssProvider()
    provider.load_from_path(str(CSS_PATH))
    display = Gdk.Display.get_default()
    Gtk.StyleContext.add_provider_for_display(display, provider, 800)
    style_manager.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
    dialog = ModelDetailDialog(_detail(_info()))
    dialog.present()
    _drain()
    draws = []
    dialog.price_chart.queue_draw = lambda: draws.append(True)
    try:
        assert _rgb(dialog.avatar) == (247, 245, 242)
        style_manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        _drain()
        assert dialog.theme_root.has_css_class("dark")
        assert _rgb(dialog.avatar) == (28, 26, 25)
        assert draws
    finally:
        dialog.close()
        GLib.usleep(250000)
        _drain()
        Gtk.StyleContext.remove_provider_for_display(display, provider)
        style_manager.set_color_scheme(original_scheme)
        _drain()


def test_dialog_price_chart_metric_and_currency_selection():
    info = _chart_info()
    events = [
        _price_event(TS, "input", 1.0, 0.9),
        _price_event(T2, "input", 0.9, 0.7, new_currency="EUR"),
        _price_event(TS, "output", 2.0, 2.1),
        _price_event(T2, "output", 2.1, 0.8, new_currency="EUR"),
    ]
    detail = build_model_detail(info, None, events, _snapshot(info, T2))
    dialog = ModelDetailDialog(detail)
    dialog.present()
    _drain()
    try:
        assert dialog.metric_drop.get_selected() == 0
        assert dialog.currency_drop.get_model().get_n_items() == 2
        assert dialog.price_chart.series.metric == "input"
        assert dialog.price_chart.series.currency == "EUR"

        dialog.metric_drop.set_selected(1)
        _drain()
        assert dialog.price_chart.series.metric == "output"
        assert dialog.price_chart.series.currency == "EUR"

        dialog.currency_drop.set_selected(1)
        _drain()
        assert dialog.price_chart.series.currency == "USD"
        assert dialog.price_chart.series.is_current is False
    finally:
        dialog.close()
        GLib.usleep(250000)
        _drain()


def test_dialog_price_chart_empty_and_warning_states():
    dialog = ModelDetailDialog(_detail(_chart_info(), event_count=0))
    dialog.present()
    _drain()
    try:
        assert dialog.price_chart.get_visible()
        assert not dialog.chart_empty.get_visible()
        assert "Geen prijswijzigingen" in dialog.chart_summary.get_text()
    finally:
        dialog.close()
        GLib.usleep(250000)
        _drain()

    info = _chart_info()
    info.price = None
    info.catalog = None
    dialog = ModelDetailDialog(build_model_detail(info, None, [], _snapshot(info, T2)))
    dialog.present()
    _drain()
    try:
        assert not dialog.price_chart.get_visible()
        assert dialog.chart_empty.get_visible()
        assert "Geen prijsdata" in dialog.chart_empty.get_text()
    finally:
        dialog.close()
        GLib.usleep(250000)
        _drain()

    info = _chart_info()
    event = _price_event(T2, "input", None, 0.7, old_currency="EUR")
    dialog = ModelDetailDialog(build_model_detail(info, None, [event], _snapshot(info, T2)))
    dialog.present()
    _drain()
    try:
        assert dialog.chart_warnings.get_visible()
        assert "Basis" in dialog.chart_warnings.get_text()
    finally:
        dialog.close()
        GLib.usleep(250000)
        _drain()


def test_gtk_window_fallback_closes_with_escape_and_disconnects_theme():
    script = r'''
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw as RealAdw, Gdk, GLib, Gtk
import gi.repository

class AdwWithoutDialog:
    StyleManager = RealAdw.StyleManager

gi.repository.Adw = AdwWithoutDialog()
from modellen_dashboard.detail_view import ModelDetailDialog
from modellen_dashboard.model import ModelInfo, Snapshot
from modellen_dashboard.view import build_model_detail

info = ModelInfo(id="m", routes=["api"])
snapshot = Snapshot(
    ts="2026-12-20T10:00:00+00:00",
    models={"m": info},
    routes_ok={"api": True},
    routes_checked=["api"],
    routes_with_prior_data=[],
)
detail = build_model_detail(info, None, [], snapshot)
dialog = ModelDetailDialog(detail)
handler = dialog._theme_handler
dialog.present()
context = GLib.MainContext.default()
while context.pending():
    context.iteration(False)
assert dialog.get_mapped()
assert dialog.key_controller is not None
assert handler > 0
dialog.key_controller.emit("key-pressed", Gdk.KEY_Escape, 0, 0)
while context.pending():
    context.iteration(False)
assert not dialog.get_mapped()
assert dialog._theme_handler == 0
print("fallback-ok")
'''
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).parents[1] / "src")
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "fallback-ok" in result.stdout


def test_dialog_price_points_can_be_shown_with_keyboard():
    dialog = ModelDetailDialog(_detail(_info()))
    dialog.present()
    _drain()
    try:
        button = dialog.points_button
        assert button.get_visible() and button.get_focusable()
        assert not dialog.points_box.get_visible()
        button.emit("clicked")
        _drain()
        assert dialog.points_box.get_visible()
        assert _children(dialog.points_box) == len(dialog.price_chart.series.points)
        assert any(
            "basis" in text or "wijziging" in text or "actueel" in text
            for text in _labels(dialog.points_box)
        )
        button.emit("clicked")
        _drain()
        assert not dialog.points_box.get_visible()
    finally:
        dialog.close()
        GLib.usleep(250000)
        _drain()


def test_dialog_does_not_headline_stale_price_as_current():
    info = _chart_info()
    info.price = None
    events = [
        _price_event(TS, "input", 1.0, 0.9, old_currency="EUR"),
        _price_event(T2, "input", 0.9, 0.7, old_currency="EUR"),
    ]
    detail = build_model_detail(info, None, events, _snapshot(info, T2))
    dialog = ModelDetailDialog(detail)
    dialog.present()
    _drain()
    try:
        summary = dialog.chart_summary.get_text()
        assert "Niet bekend" in summary
        assert "$0.7/Mtok" not in summary
        assert "niet beschikbaar" in summary
    finally:
        dialog.close()
        GLib.usleep(250000)
        _drain()


def test_dialog_marks_carried_route_status():
    info = _info()
    snapshot = _snapshot(info)
    snapshot.routes_checked = ["api"]
    snapshot.routes_with_prior_data = ["catalog"]
    snapshot.routes_ok = {"catalog": True, "api": False, "oidc": True}
    snapshot.routes_error = {"catalog": "", "api": "down", "oidc": ""}
    dialog = ModelDetailDialog(build_model_detail(info, None, [], snapshot))
    dialog.present()
    _drain()
    try:
        catalog = next(chip for chip in dialog.route_chips if chip.get_text().startswith("Catalogus"))
        assert "status-carried_success" in catalog.get_css_classes()
        assert "niet afzonderlijk" in catalog.get_tooltip_text()
        api = next(chip for chip in dialog.route_chips if chip.get_text().startswith("API"))
        assert "status-error" in api.get_css_classes()
    finally:
        dialog.close()
        GLib.usleep(250000)
        _drain()


def test_dialog_wraps_long_descriptions():
    info = _info()
    info.catalog["description"] = "Lange beschrijving " * 40
    dialog = ModelDetailDialog(build_model_detail(info, None, [], _snapshot(info)))
    dialog.present()
    _drain()
    try:
        assert any(len(text) > 500 and wrap for text, wrap in _wrap_states(dialog))
    finally:
        dialog.close()
        GLib.usleep(250000)
        _drain()
