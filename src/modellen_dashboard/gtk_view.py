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
from .view import CAP_KEYS, Row, row_matches  # noqa: E402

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


class ModelTable(Gtk.Box):
    """Eén frame: filter-balk + sorteerbare tabel. set_rows() vult 'm."""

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
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("filter op modelnaam…")
        self.search.set_hexpand(True)
        self.search.connect("search-changed", lambda *_: self.filter.changed(Gtk.FilterChange.DIFFERENT))
        toolbar.append(self.search)
        # multi-select capabilities: checkboxes, AND-semantiek (alles aangevinkt = alles vereist)
        self.cap_checks: dict[str, Gtk.CheckButton] = {}
        for key, label_text in CAP_LABELS:
            btn = Gtk.CheckButton.new_with_label(label_text)
            btn.connect("toggled", lambda *_: self.filter.changed(Gtk.FilterChange.DIFFERENT))
            self.cap_checks[key] = btn
            toolbar.append(btn)
        self.append(toolbar)

        # Gio.ListStore (NIET Gtk.ListStore — de Gtk-override faalt PyGObject's Gio.ListModel-check)
        self.store = Gio.ListStore.new(RowObject)
        self.filter = Gtk.CustomFilter.new(lambda item, _ud=None: self._predicate(item))
        self.filter_model = Gtk.FilterListModel()
        self.filter_model.set_model(self.store)
        self.filter_model.set_filter(self.filter)
        self.sort_model = Gtk.SortListModel()
        self.sort_model.set_model(self.filter_model)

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
                if title == "Model":
                    self.sort_model.set_sorter(col.get_sorter())
            self.column_view.append_column(col)

        scroll = Gtk.ScrolledWindow.new()
        scroll.set_child(self.column_view)
        scroll.set_vexpand(True)
        self.append(scroll)

    def _predicate(self, item: RowObject) -> bool:
        caps = {key for key, btn in self.cap_checks.items() if key in CAP_KEYS and btn.get_active()}
        without_catalog = self.cap_checks["zonder catalogus"].get_active()
        return row_matches(item.row, self.search.get_text(), caps, without_catalog)

    def _setup_cell(self, factory, item):
        label = Gtk.Label.new("")
        label.set_xalign(0)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        item.set_child(label)

    def _bind_cell(self, factory, item, title):
        row: Row = item.get_item().row  # item uit het (gesorteerde) view-model
        label = item.get_child()
        label.remove_css_class("success")
        label.remove_css_class("error")
        if title == "Model":
            label.set_text(row.model + ("  ★" if row.recommended else ""))
        elif title == "Status":
            if row.is_new:
                label.set_text("★ nieuw")
                label.add_css_class("success")  # groen
            elif row.removed:
                label.set_text("✕ verdwenen")
                label.add_css_class("error")  # rood
            else:
                label.set_text("")
        else:
            label.set_text(str(getattr(row, {"Routes": "routes", "Sinds": "first_seen", "Context": "context",
                                            "Capabilities": "capabilities", "Prijs in": "price_in",
                                            "Prijs uit": "price_out"}[title], "")))

    def set_rows(self, rows: list[Row]) -> None:
        self._rows = [RowObject(r) for r in rows]
        self.store.splice(0, self.store.get_n_items(), self._rows)


def build_events_expander(events: list[HistoryEvent], limit: int = 30) -> Adw.ExpanderRow:
    """Uitklapbaar 'Laatste events'-blok; nieuw groen, verdwenen rood, warnings oranje."""
    expander = Adw.ExpanderRow(title=f"Laatste events ({len(events)})")
    listbox = Gtk.ListBox.new()
    listbox.set_selection_mode(Gtk.SelectionMode.NONE)
    for event in events[:limit]:
        text = f"{event.ts[:19]}  [{event.route}] {event.event}  {event.model} {event.detail}".rstrip()
        label = Gtk.Label.new(text)
        label.set_xalign(0)
        label.set_ellipsize(3)
        css = EVENT_CSS.get(event.event)
        if css:
            label.add_css_class(css)
        listbox.append(label)
    if not events:
        listbox.append(Gtk.Label.new("nog geen events"))
    expander.add_row(listbox)
    return expander
