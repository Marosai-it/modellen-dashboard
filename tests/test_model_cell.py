from __future__ import annotations

import os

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

from modellen_dashboard.gtk_view import ModelCell, ModelTable  # noqa: E402
from modellen_dashboard.view import Row  # noqa: E402


def test_model_cell_buttons_emit_the_bound_row():
    calls = []
    cell = ModelCell(calls.append)
    row = Row(model="m", label="Model", routes="api", is_new=False)
    cell.row = row

    cell.model_button.emit("clicked")
    cell.details.emit("clicked")

    assert calls == [row, row]
    assert cell.details.get_label() == "Details"


def test_model_cell_rebinding_refreshes_row_and_tooltips():
    class Item:
        def __init__(self, child):
            self.child = child

        def get_child(self):
            return self.child

    table = ModelTable(on_details=lambda _row: None)
    cell = ModelCell(lambda _row: None)
    item = Item(cell)
    first = Row(model="first", label="First", routes="api", is_new=False)
    second = Row(model="second", label="Second", routes="api", is_new=False)

    assert table._bind_optional_model_cell(item, first, "Model")
    assert table._bind_optional_model_cell(item, second, "Model")

    assert cell.row is second
    assert cell.label.get_text() == "second"
    assert cell.model_button.get_tooltip_text() == "Details voor second"
    assert cell.details.get_tooltip_text() == "Details voor second"
