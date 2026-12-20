"""GTK4/libadwaita wiring voor het dashboard. Import gi NIET vanuit tests/headless code —
alleen app.py importeert dit (binnen main(), ná gi.require_version).

Componenten:
- RowObject: GObject wrapper rond view.Row (voor ListStore/sorters)
- ModelTable: zoekveld + capability-dropdown + sorteerbare ColumnView (één per route-frame)
- build_events_expander: Adw.ExpanderRow met gekleurde event-labels
"""
from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GObject, Gtk, Pango  # noqa: E402

from .model import HistoryEvent  # noqa: E402
from .view import CAP_KEYS, Row, fmt_event, row_matches  # noqa: E402

CAP_LABELS = [("vision", "vision"), ("tools", "tools"), ("reasoning", "reasoning"), ("zonder catalogus", "zonder catalogus")]

EVENT_CSS = {
    "model_new": "success",       # groen
    "model_removed": "error",     # rood
    "route_up": "success",
    "route_down": "warning",      # oranje
    "price_changed": "warning",
}


class RowObject(GObject.Object):
    """ListStore-item; sorters lezen .row."""

    def __init__(self, row: Row):
        super().__init__()
        self.row = row


def _cmp(a, b) -> int:
    """None sorteert áchteraan."""
    if a == b:
        return 0
    if a is None:
        return 1
    if b is None:
        return -1
    return -1 if a < b else 1


def _sorter(attr: str, numeric: bool = False) -> Gtk.CustomSorter:
    def compare(x: RowObject, y: RowObject, _user_data=None) -> int:
        a, b = getattr(x.row, attr), getattr(y.row, attr)
        if not numeric:
            a, b = str(a or "").lower(), str(b or "").lower()
        return _cmp(a, b)

    return Gtk.CustomSorter.new(compare)


class DataTable(Gtk.Box):
    """Generieke sorteerbare tabel: COLUMNS = [(titel, attr, numeric)]; items hebben .row."""

    COLUMNS: list[tuple[str, str | None, bool]] = [("Model", "model", False)]
    FIRST_SORT_COLUMN = "Model"

    def __init__(self, with_filter: bool = False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        self.store = Gio.ListStore.new(RowObject)  # Gio.ListStore! (Gtk.ListStore faalt de Gio.ListModel-check)
        self.filter = Gtk.CustomFilter.new(lambda item, _ud=None: self._predicate(item))
        self.filter_model = Gtk.FilterListModel()
        self.filter_model.set_model(self.store)
        self.filter_model.set_filter(self.filter)
        self.sort_model = Gtk.SortListModel()
        self.sort_model.set_model(self.filter_model)

        if with_filter:
            toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            self.search = Gtk.SearchEntry()
            self.search.set_placeholder_text("filter op modelnaam…")
            self.search.set_hexpand(True)
            self.search.connect("search-changed", lambda *_: self.filter.changed(Gtk.FilterChange.DIFFERENT))
            toolbar.append(self.search)
            # multi-select capabilities: checkboxes, AND-semantiek
            self.cap_checks: dict[str, Gtk.CheckButton] = {}
            for key, label_text in CAP_LABELS:
                btn = Gtk.CheckButton.new_with_label(label_text)
                btn.connect("toggled", lambda *_: self.filter.changed(Gtk.FilterChange.DIFFERENT))
                self.cap_checks[key] = btn
                toolbar.append(btn)
            self.append(toolbar)
        else:
            self.search = None
            self.cap_checks = {}

        selection = Gtk.SingleSelection()
        selection.set_model(self.sort_model)
        self.column_view = Gtk.ColumnView()
        self.column_view.set_model(selection)
        for title, attr, numeric in self.COLUMNS:
            factory = Gtk.SignalListItemFactory()
            factory.connect("setup", self._setup_cell)
            factory.connect("bind", self._bind_cell, title)
            col = Gtk.ColumnViewColumn.new(title, factory)
            col.set_resizable(True)
            if attr is not None:
                col.set_sorter(_sorter(attr, numeric))
                if title == self.FIRST_SORT_COLUMN:
                    self.sort_model.set_sorter(col.get_sorter())
            self.column_view.append_column(col)

        scroll = Gtk.ScrolledWindow()
        scroll.set_child(self.column_view)
        scroll.set_vexpand(True)
        self.append(scroll)

    def _predicate(self, item: RowObject) -> bool:
        if self.search is None:
            return True
        caps = {key for key, btn in self.cap_checks.items() if key in CAP_KEYS and btn.get_active()}
        without_catalog = self.cap_checks["zonder catalogus"].get_active()
        return row_matches(item.row, self.search.get_text(), caps, without_catalog)

    def _setup_cell(self, factory, item):
        label = Gtk.Label.new("")
        label.set_xalign(0)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        item.set_child(label)

    def _bind_cell(self, factory, item, title):
        row = item.get_item().row  # item uit het (gesorteerde) view-model
        label = item.get_child()
        label.remove_css_class("success")
        label.remove_css_class("error")
        label.remove_css_class("dim-label")
        label.set_markup(self._cell_text(row, title))

    def _cell_text(self, row, title: str) -> str:
        return str(getattr(row, self._attr_for(title), ""))

    def _attr_for(self, title: str) -> str:
        for t, attr, _numeric in self.COLUMNS:
            if t == title:
                return attr or ""
        return ""

    def set_rows(self, rows: list) -> None:
        objects = [RowObject(r) for r in rows]
        self.store.splice(0, self.store.get_n_items(), objects)


class ModelTable(DataTable):
    """Eén route-frame: filter-balk + sorteerbare modeltabel."""

    COLUMNS = [
        ("Model", "model", False),
        ("Status", None, False),  # nieuw/verdwenen marker (niet sorteerbaar)
        ("Routes", "routes", False),
        ("Sinds", "first_seen", False),
        ("Context", "context_value", True),
        ("Capabilities", "capabilities", False),
        ("Prijs in", "price_in_value", True),
        ("Prijs uit", "price_out_value", True),
    ]

    def __init__(self):
        super().__init__(with_filter=True)

    def _cell_text(self, row: Row, title: str) -> str:
        if title == "Model":
            return row.model + ("  ★" if row.recommended else "")
        if title == "Status":
            return ""  # aparte afhandeling in _bind_cell
        mapping = {"Routes": "routes", "Sinds": "first_seen", "Context": "context",
                   "Capabilities": "capabilities", "Prijs in": "price_in", "Prijs uit": "price_out"}
        return str(getattr(row, mapping.get(title, ""), ""))

    def _bind_cell(self, factory, item, title):
        row: Row = item.get_item().row
        label = item.get_child()
        label.remove_css_class("success")
        label.remove_css_class("error")
        if title == "Status":
            if row.is_new:
                label.set_text("★ nieuw")
                label.add_css_class("success")  # groen
            elif row.removed:
                label.set_text("✕ verdwenen")
                label.add_css_class("error")  # rood
            else:
                label.set_text("")
        else:
            label.set_text(self._cell_text(row, title))


class LifespanTable(DataTable):
    """Vierde frame: levensduur/flapping per alias (uit history-events)."""

    COLUMNS = [
        ("Model", "model", False),
        ("Status", "status", False),
        ("Eerste keer", "first_seen", False),
        ("Laatste keer", "last_seen", False),
        ("Duur", "duration_s", True),
        ("# nieuw", "appearances", True),
        ("# weg", "removals", True),
        ("Flapping", "flapping", False),
        ("Eerst op api", "route_api", False),
        ("Eerst op oidc", "route_oidc", False),
    ]
    FIRST_SORT_COLUMN = "Model"

    def __init__(self):
        super().__init__(with_filter=False)

    def set_rows(self, rows) -> None:
        # route_first dict plat slaan naar route_api / route_oidc velden
        for r in rows:
            r.route_api = r.route_first.get("api", "")[:19]
            r.route_oidc = r.route_first.get("oidc", "")[:19]
            r.flapping_text = "ja" if r.flapping else ""
        objects = [RowObject(r) for r in rows]
        self.store.splice(0, self.store.get_n_items(), objects)

    _flap_attr = "flapping_text"

    def _cell_text(self, row, title: str) -> str:
        if title == "Flapping":
            return "★ ja" if row.flapping else ""
        if title == "Eerst op api":
            return row.route_first.get("api", "")[:19]
        if title == "Eerst op oidc":
            return row.route_first.get("oidc", "")[:19]
        if title == "Duur":
            return row.duration_text()
        if title in ("Eerste keer", "Laatste keer"):
            return getattr(row, {"Eerste keer": "first_seen", "Laatste keer": "last_seen"}[title])[:19]
        return super()._cell_text(row, title)

    def _bind_cell(self, factory, item, title):
        row = item.get_item().row
        label = item.get_child()
        label.remove_css_class("success")
        label.remove_css_class("error")
        label.remove_css_class("warning")
        if title == "Status" and row.status == "verdwenen":
            label.set_text("✕ verdwenen")
            label.add_css_class("error")
        elif title == "Flapping" and row.flapping:
            label.set_text("★ ja")
            label.add_css_class("warning")
        else:
            label.set_text(self._cell_text(row, title))


def build_events_expander(
    events: list[HistoryEvent],
    read_ids: set[str] | None = None,
    on_change=None,
    limit: int = 30,
) -> Adw.ExpanderRow:
    """Uitklapbaar 'Laatste events'-blok met gelezen/ongelezen.

    - kleuren: nieuw groen, verdwenen rood, route/prijs warning (EVENT_CSS); gelezen = dim-label
    - titel toont ongelezen: 'Laatste events (N) — M ongelezen'; expander klapt open bij ongelezen
    - header: select-all checkbox + 'Als gelezen markeren' knop
    - on_change(new_read_ids, rebuild=False): bij elke wijziging; rebuild=True → hele expander herbouwen
    """
    read_ids = read_ids or set()
    shown = events[:limit]
    unread = sum(1 for e in shown if e.id not in read_ids)
    title = f"Laatste events — {unread} ongelezen (van {len(events)})" if unread else f"Laatste events ({len(events)}, alles gelezen)"
    expander = Adw.ExpanderRow(title=title)
    expander.set_expanded(unread > 0)

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)

    header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    select_all = Gtk.CheckButton.new_with_label("alles selecteren")
    mark_btn = Gtk.Button.new_with_label("Als gelezen markeren")
    header.append(select_all)
    header.append(mark_btn)
    box.append(header)

    current_read = set(read_ids)
    row_widgets: list[tuple[Gtk.CheckButton, Gtk.Label, str]] = []  # (check, label, event_id)

    def _set_title():
        n = sum(1 for e in shown if e.id not in current_read)
        expander.set_title(
            f"Laatste events — {n} ongelezen (van {len(events)})" if n else f"Laatste events ({len(events)}, alles gelezen)"
        )

    def emit():
        if on_change:
            on_change(set(current_read))  # in-place: géén rebuild, scherm blijft staan
        _set_title()

    def _apply_row(check, label, event_id):
        is_read = event_id in current_read
        check.set_active(is_read)
        if is_read:
            label.add_css_class("dim-label")
        else:
            label.remove_css_class("dim-label")

    def on_toggle(btn, event_id, label):
        if btn.get_active():
            current_read.add(event_id)
        else:
            current_read.discard(event_id)
        _apply_row(btn, label, event_id)
        emit()

    def on_mark_all(*_):
        current_read.update(e.id for e in shown)
        for check, label, event_id in row_widgets:
            _apply_row(check, label, event_id)
        emit()

    def on_select_all(btn, *_):
        if btn.get_active():
            current_read.update(e.id for e in shown)
        else:
            current_read.difference_update(e.id for e in shown)
        for check, label, event_id in row_widgets:
            _apply_row(check, label, event_id)
        emit()

    mark_btn.connect("clicked", on_mark_all)
    select_all.connect("toggled", on_select_all)

    for event in shown:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        is_read = event.id in current_read
        check = Gtk.CheckButton()
        check.set_active(is_read)
        label = Gtk.Label.new(fmt_event(event))
        label.set_xalign(0)
        label.set_hexpand(True)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        css = EVENT_CSS.get(event.event)
        if css and not is_read:
            label.add_css_class(css)
        if is_read:
            label.add_css_class("dim-label")
        check.connect("toggled", on_toggle, event.id, label)
        row_widgets.append((check, label, event.id))
        row.append(check)
        row.append(label)
        box.append(row)

    if not shown:
        box.append(Gtk.Label.new("nog geen events"))
    expander.add_row(box)
    return expander
