from __future__ import annotations

import math
from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gtk, Pango  # noqa: E402

from .history import parse_ts  # noqa: E402
from .view import (  # noqa: E402
    BudgetSummary,
    ModelDetail,
    PriceHistory,
    PriceSeries,
    TimelineEvent,
    _fmt_price,
    _format_timestamp,
    _point_kind_label,
    dump_latency_detail,
    format_price_series_summary,
)


_HAS_ADW_DIALOG = hasattr(Adw, "Dialog")
_DIALOG_BASE = Adw.Dialog if _HAS_ADW_DIALOG else Gtk.Window
_TIMELINE_ICONS = {
    "model_new": "★",
    "model_removed": "✕",
    "price_down": "▼",
    "price_up": "▲",
    "price_change": "◆",
    "currency": "⇄",
    "route_up": "↻",
    "route_down": "!",
}


def _rgba(value: str) -> tuple[float, float, float, float]:
    value = value.lstrip("#")
    return tuple(int(value[index:index + 2], 16) / 255 for index in (0, 2, 4)) + (1.0,)


def _chart_date(ts: str) -> str:
    parsed = parse_ts(ts)
    if parsed is None:
        return "onbekend"
    try:
        return parsed.astimezone().strftime("%d-%m-%Y")
    except OverflowError:
        return "onbekend"


class PriceChart(Gtk.DrawingArea):
    """Stapgrafiek voor één prijsreeks, met gaps en een tekstueel alternatief."""

    def __init__(self):
        super().__init__()
        self.series: PriceSeries | None = None
        self.add_css_class("price-chart")
        self.set_focusable(True)
        self.set_size_request(320, 240)
        self.set_hexpand(True)
        self.set_draw_func(self._draw)
        self._update_accessible()

    def set_series(self, series: PriceSeries | None) -> None:
        self.series = series
        self._update_accessible()
        self.queue_draw()

    def _update_accessible(self) -> None:
        text = self._summary()
        self.update_property([Gtk.AccessibleProperty.LABEL], [text])
        self.set_tooltip_text(text)

    def _summary(self) -> str:
        series = self.series
        if series is None or not series.points:
            return "Geen prijsdata voor deze metric en valuta."
        status = {
            "ok": "Volledige reeks.",
            "partial": "Deels beschikbare historie.",
        }.get(series.status, "")
        gaps = " Gaps in de reeks." if series.has_gaps else ""
        summary = format_price_series_summary(series, series.metric)
        return f"{summary} {status}{gaps}".strip()

    def _text(self, cr, text: str, x: float, y: float, color, size: float = 10) -> None:
        cr.select_font_face("Sans", 0, 0)
        cr.set_font_size(size)
        cr.set_source_rgba(*color)
        cr.move_to(x, y)
        cr.show_text(text)

    def _draw(self, _area, cr, width: int, height: int) -> None:
        dark = Adw.StyleManager.get_default().get_dark()
        ink = _rgba("#F5F2EF" if dark else "#24211F")
        primary = _rgba("#F2A65A" if dark else "#9C3D12")
        grid = (*ink[:3], 0.14)
        cr.set_source_rgba(*_rgba("#282523" if dark else "#FFFFFF"))
        cr.rectangle(0, 0, width, height)
        cr.fill()
        series = self.series
        if series is None or not series.points:
            return

        left, right, top, bottom = 64, 16, 16, 36
        plot_width = max(1, width - left - right)
        plot_height = max(1, height - top - bottom)
        points = series.points
        times = []
        for index, point in enumerate(points):
            parsed = parse_ts(point.ts)
            times.append(parsed.timestamp() if parsed else float(index))
        min_time, max_time = min(times), max(times)
        time_span = max_time - min_time
        values = [point.value for point in points]
        low, high = min(values), max(values)
        padding = (high - low) * 0.15 or max(high * 0.1, 1.0)
        y_min = max(0.0, low - padding)
        y_max = high + padding
        if y_max == y_min:
            y_max = y_min + 1

        def x_at(index: int) -> float:
            if time_span == 0:
                return left + plot_width / 2
            return left + (times[index] - min_time) / time_span * plot_width

        def y_at(value: float) -> float:
            return top + (y_max - value) / (y_max - y_min) * plot_height

        cr.set_line_width(1)
        for fraction in (0, 0.25, 0.5, 0.75, 1):
            y = top + fraction * plot_height
            cr.set_source_rgba(*grid)
            cr.rectangle(left, y, plot_width, 0.7)
            cr.fill()
            value = y_max - fraction * (y_max - y_min)
            self._text(cr, f"{value:g}", 4, y + 4, ink)
        cr.rectangle(left, top, 1, plot_height)
        cr.fill()
        cr.rectangle(left, top + plot_height, plot_width, 1)
        cr.fill()

        for index in sorted({0, len(points) // 2, len(points) - 1}):
            self._text(cr, _chart_date(points[index].ts), max(0, x_at(index) - 24), height - 8, ink)

        cr.set_source_rgba(*primary)
        cr.set_line_width(2.5)
        previous_y = None
        for index, point in enumerate(points):
            x, y = x_at(index), y_at(point.value)
            if index == 0 or point.gap_before:
                if index > 0:
                    cr.stroke()
                cr.move_to(x, y)
            else:
                cr.line_to(x, previous_y)
                cr.line_to(x, y)
            previous_y = y
        cr.stroke()

        for index, point in enumerate(points):
            x, y = x_at(index), y_at(point.value)
            radius = 5 if point.kind == "current" else 3.5
            if point.gap_before:
                cr.set_source_rgba(*ink)
                cr.set_line_width(1.5)
                cr.arc(x, y, radius + 1, 0, 2 * math.pi)
                cr.stroke()
            else:
                cr.set_source_rgba(*primary)
                cr.arc(x, y, radius, 0, 2 * math.pi)
                cr.fill()

        if series.gap_after:
            x = left + plot_width
            cr.set_source_rgba(*ink)
            cr.set_line_width(1)
            cr.set_dash([4.0, 4.0])
            cr.move_to(x, top)
            cr.line_to(x, top + plot_height)
            cr.stroke()
            cr.set_dash([])
            self._text(cr, "?", min(x + 4, width - 12), top + 12, ink, 12)


class ModelDetailDialog(_DIALOG_BASE):
    """Modal model-detailweergave met lokale data en responsieve secties."""

    def __init__(self, detail: ModelDetail, on_close: Callable | None = None):
        super().__init__()
        self.detail = detail
        self.on_close = on_close
        self._events_expanded = False
        self._points_expanded = False
        self.latency_box = None
        self.latency_expanders = []
        self._theme_handler = 0
        self.set_title(detail.name)
        if _HAS_ADW_DIALOG:
            self.set_content_width(1040)
            self.set_content_height(760)
        else:
            self.set_default_size(1040, 760)
            self.set_modal(True)

        self.theme_root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.theme_root.add_css_class("dashboard")
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        content.add_css_class("dashboard-content")
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_child(content)
        scrolled.set_vexpand(True)
        self.theme_root.append(scrolled)
        self.set_child(self.theme_root)
        content.append(self._build_header())
        content.append(self._build_routes())
        content.append(self._build_overview())
        if self.detail.latency is not None:
            content.append(self._build_latency())
        content.append(self._build_price_history())
        content.append(self._build_events())

        self.style_manager = Adw.StyleManager.get_default()
        self._theme_handler = self.style_manager.connect("notify::dark", self._sync_theme)
        self._sync_theme()
        self.key_controller = None
        if _HAS_ADW_DIALOG:
            self.connect("closed", self._notify_closed)
        else:
            self.connect("close-request", self._notify_closed)
            self.key_controller = Gtk.EventControllerKey.new()
            self.key_controller.connect("key-pressed", self._on_key_pressed)
            self.add_controller(self.key_controller)

    def present(self, parent=None) -> None:
        if _HAS_ADW_DIALOG:
            super().present(parent)
        else:
            if parent is not None:
                self.set_transient_for(parent)
            super().present()

    def _notify_closed(self, *_args) -> None:
        self._disconnect_theme()
        if self.on_close is not None:
            self.on_close(self)

    def _disconnect_theme(self) -> None:
        if self._theme_handler:
            self.style_manager.disconnect(self._theme_handler)
            self._theme_handler = 0

    def _on_key_pressed(self, _controller, keyval, _keycode, _state) -> bool:
        if keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def do_dispose(self) -> None:
        self._disconnect_theme()

    def _sync_theme(self, *_args) -> None:
        if self.style_manager.get_dark():
            self.theme_root.add_css_class("dark")
        else:
            self.theme_root.remove_css_class("dark")
        chart = getattr(self, "price_chart", None)
        if chart is not None:
            chart.queue_draw()

    def _section(self, title: str) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.add_css_class("detail-section")
        label = Gtk.Label.new(title)
        label.add_css_class("section-title")
        label.set_xalign(0)
        box.append(label)
        return box

    def _text_label(self, text: str, css_class: str | None = None) -> Gtk.Label:
        label = Gtk.Label.new(text)
        label.set_xalign(0)
        label.set_wrap(True)
        if css_class:
            label.add_css_class(css_class)
        return label

    def _badge(self, text: str, css_class: str = "") -> Gtk.Label:
        label = self._text_label(text, "detail-badge")
        if css_class:
            label.add_css_class(css_class)
        return label

    def _kv(self, section: Gtk.Box, key: str, value: str) -> None:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        key_label = self._text_label(key)
        key_label.set_hexpand(True)
        value_label = self._text_label(str(value), "numeric")
        value_label.set_xalign(1)
        row.append(key_label)
        row.append(value_label)
        section.append(row)

    def _build_header(self) -> Gtk.Box:
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        self.avatar = Gtk.Label.new(self.detail.initials)
        self.avatar.add_css_class("model-avatar")
        self.avatar.set_size_request(56, 56)
        self.avatar.set_xalign(0.5)
        self.avatar.set_yalign(0.5)
        if hasattr(Gtk.AccessibleRole, "PRESENTATION"):
            self.avatar.set_accessible_role(Gtk.AccessibleRole.PRESENTATION)
        header.append(self.avatar)

        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        title_box.set_hexpand(True)
        self.title_label = self._text_label(self.detail.name, "detail-title")
        title_box.append(self.title_label)
        subtitle = self._text_label(self.detail.model_id, "detail-subtitle")
        subtitle.set_ellipsize(Pango.EllipsizeMode.END)
        subtitle.set_tooltip_text(self.detail.model_id)
        title_box.append(subtitle)
        badges = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        badges.append(self._badge(self.detail.publisher))
        if self.detail.recommended:
            badges.append(self._badge("Aanbevolen", "detail-recommended"))
        badges.append(self._badge(self.detail.status, f"detail-status-{self.detail.status}"))
        title_box.append(badges)
        header.append(title_box)

        self.close_button = Gtk.Button.new_with_label("Sluiten")
        self.close_button.add_css_class("secondary-action")
        self.close_button.set_halign(Gtk.Align.END)
        self.close_button.set_valign(Gtk.Align.START)
        self.close_button.connect("clicked", lambda _button: self.close())
        header.append(self.close_button)
        return header

    def _build_routes(self) -> Gtk.Box:
        section = self._section("Routes en actualiteit")
        section.append(self._text_label("Aanwezig in deze momentopname", "detail-subtitle"))
        if self.detail.summary is not None:
            section.append(self._text_label(self.detail.summary.headline, "detail-subtitle"))
            if self.detail.summary.detail:
                section.append(self._text_label(self.detail.summary.detail, "detail-subtitle"))
        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(False)
        flow.set_column_spacing(8)
        flow.set_row_spacing(8)
        flow.set_max_children_per_line(3)
        flow.set_min_children_per_line(1)
        self.route_chips = []
        for route in self.detail.routes:
            if route.present is None:
                presence = "onbekend"
            else:
                presence = "aanwezig" if route.present else "niet aanwezig"
            status = route.status.label if route.status else "Status onbekend"
            chip = self._text_label(f"{route.label}: {presence}\n{status}", "route-chip")
            if route.status:
                chip.add_css_class(f"status-{route.status.kind}")
                chip.set_tooltip_text(route.status.detail)
            flow.append(chip)
            self.route_chips.append(chip)
        section.append(flow)
        return section

    def _build_overview(self) -> Gtk.FlowBox:
        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(False)
        flow.set_column_spacing(24)
        flow.set_row_spacing(24)
        flow.set_max_children_per_line(2)
        flow.set_min_children_per_line(1)

        about = self._section("Over dit model")
        about.append(self._text_label(self.detail.description))
        about.append(self._text_label(self.detail.context))
        for capability in self.detail.capabilities:
            about.append(self._text_label(capability))
        flow.append(about)

        prices = self._section("Prijs per Mtok")
        self.price_rows = []
        for price in self.detail.prices:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            name = self._text_label(price.metric.replace("_", " ").capitalize())
            name.set_hexpand(True)
            value = self._text_label(price.display, "numeric")
            value.set_xalign(1)
            value.set_tooltip_text(f"{price.metric} in {price.currency}")
            row.append(name)
            row.append(value)
            prices.append(row)
            self.price_rows.append(row)
        flow.append(prices)

        lifespan = self._section("Levensduur")
        row = self.detail.lifespan
        if row is None:
            lifespan.append(self._text_label("Levensduur niet bekend.", "detail-subtitle"))
        else:
            self._kv(lifespan, "Eerste", _format_timestamp(row.first_seen, full=True))
            self._kv(lifespan, "Laatste", _format_timestamp(row.last_seen, full=True))
            self._kv(lifespan, "Duur", row.duration_text() or "Niet bekend")
            self._kv(lifespan, "# nieuw", str(row.appearances))
            self._kv(lifespan, "# weg", str(row.removals))
            self._kv(lifespan, "Flapping", "Ja" if row.flapping else "Nee")
            for route in self.detail.routes:
                timestamp = row.route_first.get(route.route, "")
                value = _format_timestamp(timestamp, full=True) if timestamp else "Niet bekend"
                self._kv(lifespan, f"Eerst op {route.label}", value)
        flow.append(lifespan)
        return flow

    def _latency_sample_widget(self, sample, heading: str) -> Gtk.Expander:
        expander = Gtk.Expander.new(f"{heading} · {_format_timestamp(sample.measured_at, full=True)}")
        expander.set_focusable(True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._kv(box, "Route", f"{sample.route}/{sample.metric_scope}/{sample.protocol_id}")
        self._kv(box, "Aliasversie", sample.model_version or "onbekend")
        if sample.error:
            self._kv(box, "Code", sample.error)
        for metric in sample.metrics:
            self._kv(box, metric.label, metric.display)
        self._kv(box, "Tokens", sample.tokens)
        self._kv(box, "Provenance", sample.provenance)
        expander.set_child(box)
        self.latency_expanders.append(expander)
        return expander

    def _build_latency(self) -> Gtk.Box:
        detail = self.detail.latency
        section = self._section("Latency")
        if detail.imported_at:
            self._kv(section, "Import", _format_timestamp(detail.imported_at, full=True))
        if detail.message:
            section.append(self._text_label(detail.message, "detail-subtitle"))
        self.latency_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        accessible = " ".join(dump_latency_detail(detail))
        self.latency_box.update_property([Gtk.AccessibleProperty.LABEL], [accessible])
        section.append(self.latency_box)
        if detail.status != "ok":
            return section
        if not detail.groups and not detail.samples and not detail.errors:
            self.latency_box.append(self._text_label(
                "Geen latency-metingen voor dit model.",
                "detail-subtitle",
            ))
            return section
        for group in detail.groups:
            expander = Gtk.Expander.new(
                f"Groep {group.route}/{group.metric_scope}/{group.protocol_id}/{group.model_version}: "
                f"{group.sample_count} samples"
            )
            expander.set_focusable(True)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            self._kv(box, "Laatste meting", _format_timestamp(group.latest_measured_at, full=True))
            for metric in group.metrics:
                value = metric.display
                if metric.error:
                    value = f"{value} ({metric.error})"
                self._kv(box, metric.label, f"{value} · n={metric.count}")
            expander.set_child(box)
            self.latency_expanders.append(expander)
            self.latency_box.append(expander)
        for sample in detail.samples:
            self.latency_box.append(self._latency_sample_widget(sample, "Unaggregated (aliasversie onbekend)"))
        for sample in detail.errors:
            self.latency_box.append(self._latency_sample_widget(sample, "Error-meting"))
        return section

    def _build_price_history(self) -> Gtk.Box:
        section = self._section("Prijsverloop en historie")
        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        controls.append(self._text_label("Metric"))
        self.metric_drop = Gtk.DropDown.new_from_strings([
            history.metric.replace("_", " ").capitalize()
            for history in self.detail.price_history
        ])
        self.metric_drop.set_hexpand(True)
        self.metric_drop.set_selected(0)
        self.metric_drop.connect("notify::selected", self._on_metric_changed)
        controls.append(self.metric_drop)
        controls.append(self._text_label("Valuta"))
        self.currency_drop = Gtk.DropDown.new_from_strings([])
        self.currency_drop.set_hexpand(True)
        self.currency_drop.connect("notify::selected", self._on_currency_changed)
        controls.append(self.currency_drop)
        section.append(controls)
        self.chart_summary = self._text_label("", "detail-subtitle")
        section.append(self.chart_summary)
        self.price_chart = PriceChart()
        section.append(self.price_chart)
        self.chart_empty = self._text_label("", "detail-subtitle")
        section.append(self.chart_empty)
        self.chart_warnings = self._text_label("", "detail-subtitle")
        section.append(self.chart_warnings)
        self.points_button = Gtk.Button.new_with_label("Toon prijspunten")
        self.points_button.add_css_class("secondary-action")
        self.points_button.set_halign(Gtk.Align.START)
        self.points_button.connect("clicked", self._toggle_price_points)
        section.append(self.points_button)
        self.points_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.points_box.set_visible(False)
        section.append(self.points_box)
        self._on_metric_changed()
        return section

    def _selected_history(self) -> PriceHistory | None:
        index = self.metric_drop.get_selected()
        if index < 0 or index >= len(self.detail.price_history):
            return None
        return self.detail.price_history[index]

    def _on_metric_changed(self, *_args) -> None:
        history = self._selected_history()
        if history is None:
            return
        currencies = [series.currency for series in history.series]
        self.currency_drop.set_model(Gtk.StringList.new(currencies or ["Onbekend"]))
        selected = next(
            (index for index, series in enumerate(history.series) if series.is_current),
            0,
        )
        self.currency_drop.set_selected(selected)
        self._on_currency_changed()

    def _on_currency_changed(self, *_args) -> None:
        history = self._selected_history()
        if history is None:
            return
        index = self.currency_drop.get_selected()
        series = history.series[index] if 0 <= index < len(history.series) else None
        self.price_chart.set_series(series)
        self.chart_summary.set_text(self._series_summary(history, series))
        warnings = list(history.warnings)
        if series is not None and series.has_gaps and not warnings:
            warnings.append("De reeks bevat gaps of onvolledige data.")
        self.chart_warnings.set_text("\n".join(warnings))
        self.chart_warnings.set_visible(bool(warnings))
        empty = series is None or not series.points
        self.price_chart.set_visible(not empty)
        self.chart_empty.set_visible(empty)
        if empty:
            self.chart_empty.set_text("Geen prijsdata voor deze metric en valuta in de bewaarde historie.")
        self._points_expanded = False
        self._populate_price_points(series)

    def _toggle_price_points(self, *_args) -> None:
        self._points_expanded = not self._points_expanded
        self._populate_price_points(self.price_chart.series)

    def _populate_price_points(self, series: PriceSeries | None) -> None:
        child = self.points_box.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self.points_box.remove(child)
            child = next_child
        has_points = series is not None and bool(series.points)
        self.points_button.set_visible(has_points)
        self.points_box.set_visible(self._points_expanded and has_points)
        self.points_button.set_label("Verberg prijspunten" if self._points_expanded else "Toon prijspunten")
        if not has_points or not self._points_expanded:
            return
        for point in series.points:
            text = (
                f"{_format_timestamp(point.ts, full=True)} · "
                f"{_point_kind_label(point.kind)} · {_fmt_price(point.value, series.currency)}"
            )
            if point.gap_before:
                text += " · gap"
            self.points_box.append(self._text_label(text, "detail-subtitle"))

    def _series_summary(self, history: PriceHistory, series: PriceSeries | None) -> str:
        if series is None:
            metric = history.metric.replace("_", " ").capitalize()
            return f"{metric}: geen prijsdata in de bewaarde historie."
        return format_price_series_summary(series, history.metric)

    def _build_events(self) -> Gtk.Box:
        section = self._section("Tijdlijn voor dit model")
        self.events_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        section.append(self.events_box)
        self.events_button = Gtk.Button.new_with_label("Toon alle")
        self.events_button.add_css_class("secondary-action")
        self.events_button.set_halign(Gtk.Align.START)
        self.events_button.connect("clicked", self._toggle_events)
        section.append(self.events_button)
        self._populate_events()
        return section

    def _populate_events(self) -> None:
        child = self.events_box.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self.events_box.remove(child)
            child = next_child
        events = self.detail.timeline
        accessible = " ".join(self.detail.events) or "Geen events voor dit model in de bewaarde historie."
        self.events_box.update_property([Gtk.AccessibleProperty.LABEL], [accessible])
        if not events:
            self.events_box.append(self._text_label(
                "Geen events voor dit model in de bewaarde historie.",
                "detail-subtitle",
            ))
            self.events_button.set_visible(False)
            return
        visible = events if self._events_expanded else events[:5]
        for event in visible:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            icon = self._text_label(_TIMELINE_ICONS.get(event.kind, "●"), "timeline-icon")
            icon.add_css_class(f"timeline-{event.kind}")
            row.append(icon)
            text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            text_box.set_hexpand(True)
            text_box.append(self._text_label(event.text, "timeline-text"))
            meta = event.display_ts + (f" · {event.detail}" if event.detail else "")
            text_box.append(self._text_label(meta, "detail-subtitle"))
            row.append(text_box)
            self.events_box.append(row)
        self.events_button.set_visible(len(events) > 5)
        self.events_button.set_label("Toon minder" if self._events_expanded else "Toon alle")

    def _toggle_events(self, *_args) -> None:
        self._events_expanded = not self._events_expanded
        self._populate_events()


class BudgetDialog(_DIALOG_BASE):
    """Centraal budgetvenster (WO-6.48): midden op het scherm, te sluiten via X, Sluiten of Escape.

    Zelfde shell als ModelDetailDialog; de inhoud komt uit het pure BudgetSummary-model.
    """

    def __init__(self, summary: BudgetSummary, on_close: Callable | None = None):
        super().__init__()
        self.on_close = on_close
        self.set_title("Budget")
        if _HAS_ADW_DIALOG:
            self.set_content_width(560)
            self.set_content_height(520)
        else:
            self.set_default_size(560, 520)
            self.set_modal(True)

        self.theme_root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.theme_root.add_css_class("dashboard")
        header = Adw.HeaderBar()
        header.set_title_widget(Adw.WindowTitle.new("Budget", ""))
        close_button = Gtk.Button.new_with_label("✕")
        close_button.set_tooltip_text("Sluiten")
        close_button.set_valign(Gtk.Align.CENTER)
        close_button.connect("clicked", lambda *_args: self.close())
        header.pack_end(close_button)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        content.add_css_class("dashboard-content")
        texts = self._fill(content, summary)
        bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        bottom.set_halign(Gtk.Align.END)
        sluiten = Gtk.Button.new_with_label("Sluiten")
        sluiten.connect("clicked", lambda *_args: self.close())
        bottom.append(sluiten)
        content.append(bottom)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_child(content)
        scrolled.set_vexpand(True)
        if _HAS_ADW_DIALOG:
            toolbar = Adw.ToolbarView()
            toolbar.add_top_bar(header)
            toolbar.set_content(scrolled)
            self.theme_root.append(toolbar)
        else:
            self.set_titlebar(header)
            self.theme_root.append(scrolled)
        self.set_child(self.theme_root)
        self.update_property([Gtk.AccessibleProperty.LABEL], ["Budget. " + " ".join(texts[:4])])

        self.style_manager = Adw.StyleManager.get_default()
        self._theme_handler = self.style_manager.connect("notify::dark", self._sync_theme)
        self._sync_theme()
        self.key_controller = None
        if _HAS_ADW_DIALOG:
            self.connect("closed", self._notify_closed)
        else:
            self.connect("close-request", self._notify_closed)
            self.key_controller = Gtk.EventControllerKey.new()
            self.key_controller.connect("key-pressed", self._on_key_pressed)
            self.add_controller(self.key_controller)

    def _fill(self, content: Gtk.Box, summary: BudgetSummary) -> list[str]:
        texts: list[str] = []

        def add_label(text: str, *, bold: bool = False, indent: bool = False, parent: Gtk.Box | None = None) -> None:
            item = Gtk.Label.new(("    " if indent else "") + text)
            item.set_xalign(0)
            item.set_wrap(True)
            item.set_max_width_chars(52)
            if bold:
                attrs = Pango.AttrList()
                attrs.insert(Pango.attr_weight_new(Pango.Weight.BOLD))
                item.set_attributes(attrs)
            (parent or content).append(item)
            texts.append(text)

        if summary.status != "ok":
            add_label(summary.message)
        else:
            if summary.message:
                add_label(summary.message)
            for route in summary.routes:
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                add_label(f"{route.label}: {route.headline}", bold=True, parent=box)
                for detail in route.details:
                    add_label(detail, indent=True, parent=box)
                if route.warning:
                    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                    row.append(Gtk.Image.new_from_icon_name("dialog-warning-symbolic"))
                    add_label(route.warning, parent=row)
                    box.append(row)
                content.append(box)
            if summary.checked_at:
                add_label(f"Laatste check: {_format_timestamp(summary.checked_at, full=True)}")
            updated = _format_timestamp(summary.updated_at, full=True) if summary.updated_at else "nooit"
            add_label(f"Laatste write: {updated}" + (" · verouderd" if summary.stale else ""))
        return texts

    def present(self, parent=None) -> None:
        if _HAS_ADW_DIALOG:
            super().present(parent)
        else:
            if parent is not None:
                self.set_transient_for(parent)
            super().present()

    def _notify_closed(self, *_args) -> None:
        self._disconnect_theme()
        if self.on_close is not None:
            self.on_close(self)

    def _disconnect_theme(self) -> None:
        if self._theme_handler:
            self.style_manager.disconnect(self._theme_handler)
            self._theme_handler = 0

    def _on_key_pressed(self, _controller, keyval, _keycode, _state) -> bool:
        if keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def do_dispose(self) -> None:
        self._disconnect_theme()

    def _sync_theme(self, *_args) -> None:
        if self.style_manager.get_dark():
            self.theme_root.add_css_class("dark")
        else:
            self.theme_root.remove_css_class("dark")
