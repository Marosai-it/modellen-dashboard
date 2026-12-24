"""GTK4/libadwaita wiring voor het dashboard. Import gi NIET vanuit tests/headless code —
alleen app.py importeert dit (binnen main(), ná gi.require_version).

Componenten:
- RowObject: GObject wrapper rond view.Row (voor ListStore/sorters)
- SnapshotSummary/RouteStatusButton: statusband met toegankelijke detail-popovers
- OperationBanner/EmptyState: afzonderlijke operatie- en leegstaatmeldingen
- SettingsMenu: thema-override via een toegankelijke popover
- ModelTable: zoekveld + capability-checkboxes + sorteerbare ColumnView
- build_events_expander: Gtk.Expander met gekleurde event-labels
"""
from __future__ import annotations

from collections.abc import Callable, Collection

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GObject, Gtk, Pango  # noqa: E402

from .history import parse_ts  # noqa: E402
from .model import HistoryEvent  # noqa: E402
from .settings import DEFAULT_THEME, THEMES  # noqa: E402
from .view import CAP_KEYS, Row, RouteStatus, fmt_event, row_matches  # noqa: E402
from .view import BudgetSummary as BudgetSummaryModel  # noqa: E402
from .view import SnapshotSummary as SnapshotSummaryModel  # noqa: E402
from .view import _format_timestamp  # noqa: E402


class HistoryView(Gtk.ScrolledWindow):
    """Tab 'Geschiedenis': álle events (gelezen = dim, ongelezen = gekleurd)."""

    def __init__(self):
        super().__init__()
        self.set_vexpand(True)
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.set_child(self.listbox)

    def set_events(self, events: list[HistoryEvent], read_ids: set[str], limit: int | None = None) -> None:
        for child in list(self.listbox):
            self.listbox.remove(child)
        shown = events if limit is None else events[:limit]
        for event in shown:
            label = Gtk.Label.new(fmt_event(event))
            label.set_xalign(0)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            if event.id in read_ids:
                label.add_css_class("dim-label")
            else:
                css = EVENT_CSS.get(event.event)
                if css:
                    label.add_css_class(css)
            self.listbox.append(label)
        if not shown:
            self.listbox.append(Gtk.Label.new("nog geen events"))

CAP_LABELS = [("vision", "vision"), ("tools", "tools"), ("reasoning", "reasoning"), ("zonder catalogus", "zonder catalogus")]

EVENT_CSS = {
    "model_new": "success",       # groen
    "model_removed": "error",     # rood
    "route_up": "success",
    "route_down": "warning",      # oranje
    "price_changed": "warning",
}

THEME_LABELS = {"system": "Systeem", "light": "Licht", "dark": "Donker"}
THEME_OPTIONS = tuple((value, THEME_LABELS[value]) for value in THEMES)


class SettingsMenu(Gtk.MenuButton):
    """Klein settingsmenu zonder geneste popup; toepassen en bewaren gebeurt door de caller."""

    def __init__(self, theme: str, on_theme_change: Callable[[str], bool]):
        super().__init__()
        self.on_theme_change = on_theme_change
        self.theme = theme if theme in THEMES else DEFAULT_THEME
        self.add_css_class("secondary-action")
        self.set_tooltip_text("Instellingen")
        self.update_property([Gtk.AccessibleProperty.LABEL], ["Instellingen"])
        button_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        button_box.append(Gtk.Image.new_from_icon_name("open-menu-symbolic"))
        button_box.append(Gtk.Label.new("Instellingen"))
        self.set_child(button_box)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        content.set_margin_top(20)
        content.set_margin_bottom(20)
        content.set_margin_start(20)
        content.set_margin_end(20)
        title = Gtk.Label.new("Instellingen")
        title.add_css_class("section-title")
        title.set_xalign(0)
        content.append(title)
        label = Gtk.Label.new("Thema")
        label.set_xalign(0)
        content.append(label)

        choices = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        self.theme_buttons = {}
        group = None
        for value, text in THEME_OPTIONS:
            button = Gtk.CheckButton(label=text)
            if group is None:
                group = button
            else:
                button.set_group(group)
            button.set_active(value == self.theme)
            if value == DEFAULT_THEME:
                button.set_tooltip_text("Systeem volgt de thema-instelling van je desktop.")
            self.theme_buttons[value] = button
            choices.append(button)
        for value, button in self.theme_buttons.items():
            button.connect("toggled", self._on_theme_toggled, value)
        content.append(choices)

        self.error_label = Gtk.Label.new("Opslaan mislukt; deze keuze geldt alleen voor deze sessie.")
        self.error_label.add_css_class("error")
        self.error_label.set_xalign(0)
        self.error_label.set_wrap(True)
        self.error_label.set_max_width_chars(38)
        self.error_label.set_visible(False)
        content.append(self.error_label)
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        actions.set_halign(Gtk.Align.END)
        self.retry_button = Gtk.Button.new_with_label("Opnieuw opslaan")
        self.retry_button.add_css_class("secondary-action")
        self.retry_button.connect("clicked", self._on_retry_save)
        self.retry_button.set_visible(False)
        actions.append(self.retry_button)
        self.close_button = Gtk.Button.new_with_label("Sluiten")
        self.close_button.add_css_class("secondary-action")
        self.close_button.connect("clicked", self._on_close)
        actions.append(self.close_button)
        content.append(actions)

        self.settings_popover = Gtk.Popover()
        self.settings_popover.set_autohide(True)
        self.settings_popover.update_property([Gtk.AccessibleProperty.LABEL], ["Instellingen"])
        self.settings_popover.set_child(content)
        self.set_popover(self.settings_popover)

    def _on_theme_toggled(self, button: Gtk.CheckButton, theme: str) -> None:
        if button.get_active():
            self._select_theme(theme)

    def _on_retry_save(self, *_args) -> None:
        self._select_theme(self.theme)

    def _on_close(self, *_args) -> None:
        self.settings_popover.popdown()

    def _select_theme(self, theme: str) -> None:
        self.theme = theme
        if self.on_theme_change(theme):
            self.settings_popover.popdown()

    def set_save_failed(self, failed: bool) -> None:
        self.error_label.set_visible(failed)
        self.retry_button.set_visible(failed)


class RouteStatusButton(Gtk.Button):
    """Readable route state with details available by keyboard or pointer."""

    def __init__(self, status: RouteStatus):
        super().__init__()
        self.status = status
        self.add_css_class("route-status")
        self.add_css_class(f"status-{status.kind}")
        self.set_tooltip_text(status.detail)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.set_halign(Gtk.Align.CENTER)
        if status.kind == "busy":
            indicator = Gtk.Spinner()
            indicator.start()
        else:
            icon_name = {
                "success": "emblem-ok-symbolic",
                "carried_success": "emblem-ok-symbolic",
                "error": "dialog-warning-symbolic",
                "carried_error": "dialog-warning-symbolic",
            }.get(status.kind, "dialog-information-symbolic")
            indicator = Gtk.Image.new_from_icon_name(icon_name)
        label = Gtk.Label.new(status.label)
        box.append(indicator)
        box.append(label)
        self.set_child(box)
        accessible_label = f"{status.label}. {status.detail}"
        self.update_property([Gtk.AccessibleProperty.LABEL], [accessible_label])
        self._popover: Gtk.Popover | None = Gtk.Popover()
        self._popover.set_parent(self)
        detail = Gtk.Label.new(status.detail)
        detail.set_wrap(True)
        detail.set_max_width_chars(42)
        detail.set_xalign(0)
        detail.add_css_class("route-detail")
        self._popover.set_child(detail)
        self.connect("clicked", RouteStatusButton._show_detail)

    def _show_detail(self) -> None:
        if self._popover is not None:
            self._popover.popup()

    def close_popover(self) -> None:
        if self._popover is not None:
            self._popover.popdown()
            self._popover.unparent()
            self._popover = None

    def do_dispose(self) -> None:
        self.close_popover()


class BudgetButton(Gtk.Button):
    """Eén rustige budgetknop in de samenvattingsband; per-route details in een popover."""

    def __init__(self):
        super().__init__()
        self.add_css_class("route-status")
        self._icon = Gtk.Image.new_from_icon_name("dialog-information-symbolic")
        label = Gtk.Label.new("Budget")
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.set_halign(Gtk.Align.CENTER)
        box.append(self._icon)
        box.append(label)
        self.set_child(box)
        self._popover: Gtk.Popover | None = Gtk.Popover()
        self._popover.set_parent(self)
        self._content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._popover.set_child(self._content)
        self.connect("clicked", BudgetButton._show_detail)

    def _show_detail(self) -> None:
        if self._popover is not None:
            self._popover.popup()

    def close_popover(self) -> None:
        if self._popover is not None:
            self._popover.popdown()
            self._popover.unparent()
            self._popover = None

    def do_dispose(self) -> None:
        self.close_popover()

    def set_budget(self, summary: BudgetSummaryModel) -> None:
        self.close_popover()
        self._popover = Gtk.Popover()
        self._popover.set_parent(self)
        self._popover.set_child(self._content)
        warning = any(route.warning for route in summary.routes)
        if summary.status == "invalid" or warning:
            self._icon.set_from_icon_name("dialog-warning-symbolic")
            self.remove_css_class("status-success")
            self.add_css_class("status-error")
        elif summary.status == "ok":
            self._icon.set_from_icon_name("emblem-ok-symbolic")
            self.add_css_class("status-success")
            self.remove_css_class("status-error")
        else:
            self._icon.set_from_icon_name("dialog-information-symbolic")
            self.remove_css_class("status-success")
            self.remove_css_class("status-error")
        while (child := self._content.get_first_child()) is not None:
            self._content.remove(child)
        lines: list[str] = []  # platte tekst voor tooltip en accessible label

        def add_label(text: str, *, bold: bool = False, indent: bool = False) -> None:
            item = Gtk.Label.new(("    " if indent else "") + text)
            item.set_xalign(0)
            item.set_wrap(True)
            item.set_max_width_chars(46)
            if bold:
                attrs = Pango.AttrList()
                attrs.insert(Pango.attr_weight_new(Pango.Weight.BOLD))
                item.set_attributes(attrs)
            self._content.append(item)

        if summary.status != "ok":
            add_label(summary.message)
            lines.append(summary.message)
        else:
            if summary.message:
                add_label(summary.message)
                lines.append(summary.message)
            for route in summary.routes:
                headline = f"{route.label}: {route.headline}"
                add_label(headline, bold=True)
                lines.append(headline)
                for detail in route.details:
                    add_label(detail, indent=True)
                    lines.append(detail)
                if route.warning:
                    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                    row.append(Gtk.Image.new_from_icon_name("dialog-warning-symbolic"))
                    warning_label = Gtk.Label.new(route.warning)
                    warning_label.set_xalign(0)
                    warning_label.set_wrap(True)
                    warning_label.set_max_width_chars(44)
                    row.append(warning_label)
                    self._content.append(row)
                    lines.append("Waarschuwing: " + route.warning)
            if summary.checked_at:
                line = f"Laatste check: {_format_timestamp(summary.checked_at, full=True)}"
                add_label(line)
                lines.append(line)
            updated = _format_timestamp(summary.updated_at, full=True) if summary.updated_at else "nooit"
            line = f"Laatste write: {updated}" + (" · verouderd" if summary.stale else "")
            add_label(line)
            lines.append(line)
        self.set_tooltip_text(lines[0] if lines else "Budget")
        self.update_property([Gtk.AccessibleProperty.LABEL], ["Budget. " + " ".join(lines[:3])])


class SnapshotSummary(Gtk.Box):
    """Summary band; route details stay one keyboard action away."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.add_css_class("summary-band")
        self.headline = Gtk.Label.new("")
        self.headline.set_xalign(0)
        self.headline.set_wrap(True)
        self.headline.add_css_class("summary-headline")
        self.detail = Gtk.Label.new("")
        self.detail.set_xalign(0)
        self.detail.set_wrap(True)
        self.detail.add_css_class("summary-detail")
        self.routes_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        self.routes_box.set_homogeneous(True)
        self.append(self.headline)
        self.append(self.detail)
        self.append(self.routes_box)
        self._route_buttons: list[RouteStatusButton] = []
        self._summary: SnapshotSummaryModel | None = None
        self._budget: BudgetSummaryModel | None = None
        self.budget_button = BudgetButton()
        self.routes_box.append(self.budget_button)
        self.set_visible(False)

    def set_summary(self, summary: SnapshotSummaryModel | None) -> None:
        self._summary = summary
        has_budget = self._budget is not None and self._budget.status != "missing"
        self.set_visible(summary is not None or has_budget)
        if summary is None:
            return
        self.headline.set_text(summary.headline)
        self.headline.set_tooltip_text(summary.timestamp_detail)
        self.detail.set_text(summary.detail)
        self.detail.set_visible(bool(summary.detail))
        for button in self._route_buttons:
            button.close_popover()
            self.routes_box.remove(button)
        self._route_buttons = []
        for status in summary.routes:
            button = RouteStatusButton(status)
            button.set_hexpand(True)
            self.routes_box.append(button)
            self._route_buttons.append(button)
        # budgetknop blijft rechtsachter in de rij
        if self.budget_button.get_parent() is self.routes_box:
            self.routes_box.remove(self.budget_button)
        self.routes_box.append(self.budget_button)

    def set_budget(self, summary: BudgetSummaryModel | None) -> None:
        self._budget = summary
        if summary is not None:
            self.budget_button.set_budget(summary)
        if self.budget_button.get_parent() is None:
            self.routes_box.append(self.budget_button)
        # "missing" is geen toonbare data: de band blijft dan verborgen zonder snapshot
        has_budget = summary is not None and summary.status != "missing"
        self.set_visible(self._summary is not None or has_budget)


class OperationBanner(Gtk.Box):
    """Collector state kept separate from the data summary."""

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.add_css_class("operation-banner")
        self._icon = Gtk.Image.new_from_icon_name("dialog-information-symbolic")
        self._spinner = Gtk.Spinner()
        self._label = Gtk.Label.new("")
        self._label.set_xalign(0)
        self._label.set_wrap(True)
        self._label.set_hexpand(True)
        self.append(self._icon)
        self.append(self._spinner)
        self.append(self._label)
        self.set_visible(False)

    def set_messages(self, messages: Collection[str], *, busy: bool = False, error: bool = False) -> None:
        visible_messages = [message for message in messages if message]
        self.set_visible(bool(visible_messages))
        if not visible_messages:
            self._spinner.stop()
            return
        kind = "error" if error else "busy" if busy else "info"
        for name in ("info", "busy", "error"):
            self.remove_css_class(f"operation-{name}")
        self.add_css_class(f"operation-{kind}")
        self._icon.set_visible(not busy or error)
        self._spinner.set_visible(busy)
        if busy:
            self._spinner.start()
        else:
            self._spinner.stop()
        self._icon.set_from_icon_name(
            "dialog-warning-symbolic" if error else "dialog-information-symbolic"
        )
        text = "  |  ".join(visible_messages)
        self._label.set_text(text)
        self.set_tooltip_text(text)


class EmptyState(Gtk.Box):
    """Plain empty-state copy with an optional direct next action."""

    def __init__(
        self, title: str = "", detail: str = "", action_label: str | None = None,
        on_action: Callable[[], None] | None = None,
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.add_css_class("empty-state")
        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        icon = Gtk.Image.new_from_icon_name("dialog-information-symbolic")
        icon.set_pixel_size(48)
        self._title = Gtk.Label.new(title)
        self._title.set_wrap(True)
        self._title.set_justify(Gtk.Justification.CENTER)
        self._title.add_css_class("empty-title")
        self._detail = Gtk.Label.new(detail)
        self._detail.set_wrap(True)
        self._detail.set_justify(Gtk.Justification.CENTER)
        self._detail.add_css_class("summary-detail")
        self.append(icon)
        self.append(self._title)
        self.append(self._detail)
        self._action: Gtk.Button | None = None
        if action_label is not None and on_action is not None:
            self._action = Gtk.Button.new_with_label(action_label)
            self._action.add_css_class("secondary-action")
            self._action.set_halign(Gtk.Align.CENTER)
            self._action.connect("clicked", lambda _button: on_action())
            self.append(self._action)

    def set_state(self, title: str, detail: str) -> None:
        self._title.set_text(title)
        self._detail.set_text(detail)
        self.set_tooltip_text(detail)

    def set_action_visible(self, visible: bool) -> None:
        if self._action is not None:
            self._action.set_visible(visible)


class RowObject(GObject.Object):
    """ListStore-item; sorters lezen .row."""

    def __init__(self, row: Row):
        super().__init__()
        self.row = row


class ModelCell(Gtk.Box):
    """Modelnaam en Details-knop met één callback voor de gebonden rij."""

    def __init__(self, on_details: Callable):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.row = None
        self.on_details = on_details
        self.model_button = Gtk.Button()
        self.model_button.add_css_class("model-link")
        self.model_button.set_hexpand(True)
        self.label = Gtk.Label.new("")
        self.label.set_hexpand(True)
        self.label.set_xalign(0)
        self.label.set_ellipsize(Pango.EllipsizeMode.END)
        self.model_button.set_child(self.label)
        self.append(self.model_button)
        self.details = Gtk.Button.new_with_label("Details")
        self.details.add_css_class("secondary-action")
        self.details.set_valign(Gtk.Align.CENTER)
        self.append(self.details)
        self.model_button.connect("clicked", self._open)
        self.details.connect("clicked", self._open)

    def _open(self, *_args) -> None:
        if self.row is not None:
            self.on_details(self.row)


def _cmp(a, b) -> int:
    """None sorteert áchteraan."""
    if a == b:
        return 0
    if a is None:
        return 1
    if b is None:
        return -1
    return -1 if a < b else 1


def _timestamp_key(value) -> tuple:
    parsed = parse_ts(str(value or ""))
    if parsed is None:
        return (0, str(value or "").lower())
    return (1, parsed.timestamp())


def _sorter(attr: str, numeric: bool = False, key: Callable | None = None) -> Gtk.CustomSorter:
    def compare(x: RowObject, y: RowObject, _user_data=None) -> int:
        a, b = getattr(x.row, attr), getattr(y.row, attr)
        if key is not None:
            if a is None or b is None:
                return _cmp(a, b)
            a, b = key(a), key(b)
        elif not numeric:
            a, b = str(a or "").lower(), str(b or "").lower()
        return _cmp(a, b)

    return Gtk.CustomSorter.new(compare)


class DataTable(Gtk.Box):
    """Generieke sorteerbare tabel: COLUMNS = [(titel, attr, numeric)]; items hebben .row."""

    COLUMNS: list[tuple[str, str | None, bool]] = [("Model", "model", False)]
    FIRST_SORT_COLUMN = "Model"
    SORT_KEYS: dict[str, Callable] = {
        "first_seen": _timestamp_key,
        "last_seen": _timestamp_key,
        "route_api": _timestamp_key,
        "route_oidc": _timestamp_key,
    }

    def __init__(self, with_filter: bool = False, on_details: Callable | None = None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.on_details = on_details

        self.store = Gio.ListStore.new(RowObject)  # Gio.ListStore! (Gtk.ListStore faalt de Gio.ListModel-check)
        self.filter = Gtk.CustomFilter.new(lambda item, _ud=None: self._predicate(item))
        self.filter_model = Gtk.FilterListModel()
        self.filter_model.set_model(self.store)
        self.filter_model.set_filter(self.filter)
        self.sort_model = Gtk.SortListModel()
        self.sort_model.set_model(self.filter_model)

        if with_filter:
            toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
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
        first_column: Gtk.ColumnViewColumn | None = None
        for title, attr, numeric in self.COLUMNS:
            factory = Gtk.SignalListItemFactory()
            factory.connect("setup", self._setup_cell, title)
            factory.connect("bind", self._bind_cell, title)
            col = Gtk.ColumnViewColumn.new(title, factory)
            col.set_resizable(True)
            if attr is not None:
                col.set_sorter(_sorter(attr, numeric, self.SORT_KEYS.get(attr)))
            if title == self.FIRST_SORT_COLUMN:
                first_column = col
            self.column_view.append_column(col)
        self.sort_model.set_sorter(self.column_view.get_sorter())
        if first_column is not None:
            self.column_view.sort_by_column(first_column, Gtk.SortType.ASCENDING)

        scroll = Gtk.ScrolledWindow()
        scroll.set_child(self.column_view)
        scroll.set_vexpand(True)
        self._scroll = scroll
        self.append(scroll)
        self.empty_state: EmptyState | None = None
        self.operation_error = False
        if with_filter:
            self.empty_state = EmptyState(action_label="Filters wissen", on_action=self._clear_filters)
            self.append(self.empty_state)
            self.store.connect("items-changed", self._on_items_changed)
            self.sort_model.connect("items-changed", self._on_items_changed)
            self._on_items_changed()

    def set_operation_error(self, error: bool) -> None:
        self.operation_error = error
        self._on_items_changed()

    def _clear_filters(self) -> None:
        self.search.set_text("")
        for button in self.cap_checks.values():
            button.set_active(False)
        self.filter.changed(Gtk.FilterChange.DIFFERENT)

    def _on_items_changed(self, *_args) -> None:
        if self.empty_state is None:
            return
        visible_rows = self.sort_model.get_n_items()
        total_rows = self.store.get_n_items()
        is_empty = visible_rows == 0
        if is_empty and self.operation_error:
            self._scroll.set_visible(False)
            self.empty_state.set_visible(False)
            return
        self._scroll.set_visible(not is_empty)
        self.empty_state.set_visible(is_empty)
        if not is_empty:
            return
        if total_rows == 0:
            self.empty_state.set_state(
                "Geen modellen in deze weergave.",
                "Kies Verversen om de gegevens opnieuw op te halen.",
            )
            self.empty_state.set_action_visible(False)
        else:
            self.empty_state.set_state(
                "Geen modellen passen bij deze filters.",
                "Kies ‘Filters wissen’ om weer alle modellen te tonen.",
            )
            self.empty_state.set_action_visible(True)

    def _predicate(self, item: RowObject) -> bool:
        if self.search is None:
            return True
        caps = {key for key, btn in self.cap_checks.items() if key in CAP_KEYS and btn.get_active()}
        without_catalog = self.cap_checks["zonder catalogus"].get_active()
        return row_matches(item.row, self.search.get_text(), caps, without_catalog)

    def _setup_cell(self, factory, item, title):
        if title == "Model" and self.on_details is not None:
            item.set_child(ModelCell(self.on_details))
            return
        label = Gtk.Label.new("")
        label.set_xalign(0)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        item.set_child(label)

    def _bind_optional_model_cell(self, item, row, title: str) -> bool:
        child = item.get_child()
        if not isinstance(child, ModelCell):
            return False
        child.row = row
        child.label.set_text(self._cell_text(row, title))
        tooltip = f"Details voor {row.model}"
        child.model_button.set_tooltip_text(tooltip)
        child.details.set_tooltip_text(tooltip)
        child.model_button.update_property([Gtk.AccessibleProperty.LABEL], [tooltip])
        child.details.update_property([Gtk.AccessibleProperty.LABEL], [tooltip])
        return True

    def _bind_cell(self, factory, item, title):
        row = item.get_item().row  # item uit het (gesorteerde) view-model
        if self._bind_optional_model_cell(item, row, title):
            return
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

    def __init__(self, on_details: Callable | None = None):
        super().__init__(with_filter=True, on_details=on_details)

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
        if self._bind_optional_model_cell(item, row, title):
            return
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

    def __init__(self, on_details: Callable | None = None):
        super().__init__(with_filter=False, on_details=on_details)

    def set_rows(self, rows) -> None:
        # route_first dict plat slaan naar route_api / route_oidc velden
        for r in rows:
            r.route_api = r.route_first.get("api", "")
            r.route_oidc = r.route_first.get("oidc", "")
        objects = [RowObject(r) for r in rows]
        self.store.splice(0, self.store.get_n_items(), objects)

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
        if self._bind_optional_model_cell(item, row, title):
            return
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
    unread_events: list[HistoryEvent],
    total_count: int,
    read_ids: set[str] | None = None,
    on_change=None,
    unread_count: int | None = None,
) -> Gtk.Expander:
    """Inbox 'Laatste events': toont ALLEEN ongelezen events.

    - per-event checkbox = selectie; 'alles selecteren' = alles selecteren
    - 'Als gelezen markeren' markeert de selectie (of alles als niets geselecteerd) als gelezen
      en verwijdert die rijen direct uit de inbox (in-place, geen rebuild)
    - titel: 'Laatste events — N ongelezen (van M)'; N komt uit unread_count (standaard zichtbare rijen)
    - start dicht; oude ongelezen buiten de 50-rijen-inbox worden expliciet in de leegtekst gemeld
    - on_change(new_read_ids): app slaat read-state op
    """
    read_ids = read_ids or set()
    expander = Gtk.Expander(label="")  # opent nooit automatisch; de app bewaart de gebruikersstaat
    remaining_unread = len(unread_events) if unread_count is None else unread_count

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    select_all = Gtk.CheckButton.new_with_label("alles selecteren")
    mark_btn = Gtk.Button.new_with_label("Als gelezen markeren")
    header.append(select_all)
    header.append(mark_btn)
    box.append(header)

    current_read = set(read_ids)
    selected: set[str] = set()
    rows: dict[str, Gtk.Box] = {}  # event_id → row
    checks: dict[str, Gtk.CheckButton] = {}

    def _set_title():
        expander.set_label(
            f"Laatste events — {remaining_unread} ongelezen (van {total_count})"
            if remaining_unread
            else f"Laatste events ({total_count}, alles gelezen)"
        )

    def _empty_text():
        if remaining_unread:
            return f"geen ongelezen events in deze inbox; {remaining_unread} oudere ongelezen in Geschiedenis"
        return "geen ongelezen events 🎉"

    def emit():
        if on_change:
            on_change(set(current_read))
        _set_title()
        if not rows:
            w = box.get_first_child()
            has_ph = False
            while w:
                if isinstance(w, Gtk.Label) and "geen ongelezen" in (w.get_text() or ""):
                    has_ph = True
                w = w.get_next_sibling()
            if not has_ph:
                box.append(Gtk.Label.new(_empty_text()))

    def on_toggle(btn, event_id):
        if btn.get_active():
            selected.add(event_id)
        else:
            selected.discard(event_id)

    def on_select_all(btn, *_):
        for event_id, check in checks.items():
            check.set_active(btn.get_active())

    def on_mark_all(*_):
        nonlocal remaining_unread
        targets = selected if selected else set(rows)  # niets geselecteerd → alles markeren
        for event_id in targets:
            current_read.add(event_id)
            row = rows.pop(event_id, None)
            if row is not None:
                box.remove(row)
        remaining_unread = max(0, remaining_unread - len(targets))
        selected.clear()
        select_all.set_active(False)
        emit()

    mark_btn.connect("clicked", on_mark_all)
    select_all.connect("toggled", on_select_all)

    for event in unread_events:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        check = Gtk.CheckButton()
        label = Gtk.Label.new(fmt_event(event))
        label.set_xalign(0)
        label.set_hexpand(True)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        css = EVENT_CSS.get(event.event)
        if css:
            label.add_css_class(css)
        check.connect("toggled", on_toggle, event.id)
        row.append(check)
        row.append(label)
        rows[event.id] = row
        checks[event.id] = check
        box.append(row)

    _set_title()
    if not rows:
        box.append(Gtk.Label.new(_empty_text()))
    expander.set_child(box)
    return expander
