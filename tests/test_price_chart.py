from __future__ import annotations

import os

import pytest

gi = pytest.importorskip("gi")
try:
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk
except (ImportError, ValueError) as exc:
    pytest.skip(f"GTK4/libadwaita niet beschikbaar: {exc}", allow_module_level=True)

if os.environ.get("MODELLEN_DASHBOARD_SKIP_GTK"):
    pytest.skip("Geen geïsoleerde display voor GTK-widgettests", allow_module_level=True)
if not Gtk.init_check():
    pytest.skip("Geen display voor GTK-widgettests", allow_module_level=True)
Adw.init()

from modellen_dashboard.detail_view import PriceChart  # noqa: E402
from modellen_dashboard.view import PricePoint, PriceSeries  # noqa: E402

T1 = "2026-12-20T10:00:00+00:00"
T2 = "2026-12-21T10:00:00+00:00"
T3 = "2026-12-22T10:00:00+00:00"


def _drain() -> None:
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)


class FakeCairo:
    def __init__(self):
        self.operations = []

    def __getattr__(self, name):
        def record(*args):
            self.operations.append((name, args))
            if name == "text_extents":
                return (0, 0, 10, 10, 10, 10)
            return None
        return record


def _series(points, *, status="ok", gap_after=False) -> PriceSeries:
    baseline = points[0].value if points else None
    current = points[-1].value if points else None
    delta = current - baseline if baseline is not None and current is not None else None
    series = PriceSeries(
        metric="input",
        currency="USD",
        points=points,
        status=status,
        baseline_value=baseline,
        current_value=current,
        absolute_delta=delta,
        percent_delta=(delta / baseline * 100) if baseline else None,
        start_ts=points[0].ts if points else "",
        end_ts=points[-1].ts if points else "",
        is_current=True,
        baseline_estimated=False,
        gap_after=gap_after,
    )
    series.has_observation = True
    return series


def _point(ts: str, value: float, kind="change", gap=False) -> PricePoint:
    return PricePoint(ts, value, "input", "USD", kind, gap)


def test_chart_draws_step_segments_markers_and_accessible_summary():
    series = _series([
        _point(T1, 1.0, "baseline"),
        _point(T2, 0.85),
        _point(T3, 0.7, "current"),
    ])
    chart = PriceChart()
    chart.set_series(series)
    cr = FakeCairo()

    chart._draw(chart, cr, 640, 240)

    names = [name for name, _args in cr.operations]
    assert names.count("move_to") >= 1
    assert names.count("line_to") >= 4
    assert names.count("arc") == 3
    assert names.count("stroke") >= 1
    assert "show_text" in names
    assert Gtk.test_accessible_has_property(chart, Gtk.AccessibleProperty.LABEL)
    tooltip = chart.get_tooltip_text()
    assert "Input" in tooltip and "USD" in tooltip and "30" in tooltip


def test_chart_breaks_the_line_at_gaps_and_marks_unknown_tail():
    series = _series([
        _point(T1, 1.0, "baseline"),
        _point(T2, 0.8, gap=True),
        _point(T3, 0.7, "current"),
    ], gap_after=True)
    chart = PriceChart()
    chart.set_series(series)
    cr = FakeCairo()

    chart._draw(chart, cr, 640, 240)

    names = [name for name, _args in cr.operations]
    assert names.count("move_to") >= 2
    assert names.count("stroke") >= 2
    assert "set_dash" in names
    assert any(name == "set_dash" and args and args[0] for name, args in cr.operations)


def test_chart_handles_no_series_and_a_single_observation():
    chart = PriceChart()
    chart.set_series(None)
    empty_cr = FakeCairo()
    chart._draw(chart, empty_cr, 640, 240)
    empty_names = [name for name, _args in empty_cr.operations]
    assert "line_to" not in empty_names
    assert "arc" not in empty_names

    series = _series([_point(T1, 0.5, "current")], status="no_changes")
    chart.set_series(series)
    cr = FakeCairo()
    chart._draw(chart, cr, 640, 240)
    names = [name for name, _args in cr.operations]
    assert names.count("arc") == 1
    assert "line_to" not in names
    assert "Geen prijswijzigingen" in chart.get_tooltip_text()


def test_chart_uses_light_and_dark_surface_colors():
    style_manager = Adw.StyleManager.get_default()
    original = style_manager.get_color_scheme()
    chart = PriceChart()
    chart.set_series(_series([_point(T1, 0.5, "current")], status="no_changes"))
    try:
        style_manager.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
        light_cr = FakeCairo()
        chart._draw(chart, light_cr, 640, 240)
        style_manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        dark_cr = FakeCairo()
        chart._draw(chart, dark_cr, 640, 240)
    finally:
        style_manager.set_color_scheme(original)

    light_colors = [args for name, args in light_cr.operations if name == "set_source_rgba"]
    dark_colors = [args for name, args in dark_cr.operations if name == "set_source_rgba"]
    assert any(args[:3] == (1.0, 1.0, 1.0) for args in light_colors)
    assert any(
        abs(args[0] - 40 / 255) < 0.001
        and abs(args[1] - 37 / 255) < 0.001
        and abs(args[2] - 35 / 255) < 0.001
        for args in dark_colors
    )


def test_chart_draws_with_real_gtk_on_broadway(monkeypatch):
    calls = []
    original = PriceChart._draw

    def counted(self, area, cr, width, height):
        calls.append((width, height))
        return original(self, area, cr, width, height)

    monkeypatch.setattr(PriceChart, "_draw", counted)
    chart = PriceChart()
    chart.set_series(_series([
        _point(T1, 1.0, "baseline"),
        _point(T2, 0.85),
        _point(T3, 0.7, "current"),
    ]))
    window = Gtk.Window()
    window.set_child(chart)
    window.present()
    _drain()
    try:
        assert calls
        assert calls[-1][0] > 0 and calls[-1][1] > 0
    finally:
        window.destroy()
        _drain()


def test_chart_shrinks_to_a_narrow_window():
    chart = PriceChart()
    chart.set_series(_series([_point(T1, 0.5, "current")], status="no_changes"))
    window = Gtk.Window()
    window.set_default_size(360, 480)
    window.set_child(chart)
    window.present()
    _drain()
    try:
        assert 0 < chart.get_width() <= 360
        assert chart.get_height() > 0
    finally:
        window.destroy()
        _drain()


def test_chart_does_not_present_stale_value_as_current():
    series = _series([
        _point(T1, 1.0, "baseline"),
        _point(T2, 0.85),
        _point(T3, 0.7, "current"),
    ])
    series.has_observation = False
    series.is_current = False
    chart = PriceChart()
    chart.set_series(series)

    tooltip = chart.get_tooltip_text()

    assert "Niet bekend" in tooltip
    assert "$0.7/Mtok" not in tooltip
    assert "niet beschikbaar" in tooltip


def test_chart_labels_last_known_price_when_model_is_removed():
    series = _series([
        _point(T1, 1.0, "baseline"),
        _point(T2, 0.85),
        _point(T3, 0.7, "current"),
    ])
    series.has_observation = True
    series.is_current = False
    chart = PriceChart()
    chart.set_series(series)

    tooltip = chart.get_tooltip_text()

    assert "Laatst bekend" in tooltip
    assert "$0.7/Mtok" in tooltip
    assert "Historische delta" in tooltip
