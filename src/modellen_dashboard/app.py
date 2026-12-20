"""GTK4/libadwaita desktop-UI. Draait op system python3 (heeft pygobject).

Gebruik:
    python3 -m modellen_dashboard.app            # GUI
    python3 -m modellen_dashboard.app --dump     # platte tabel (headless/CI)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from .history import load_history, load_latest
from .view import build_rows, dump_text, recent_events

DEFAULT_STATE_DIR = Path.home() / ".local" / "state" / "modellen-dashboard"
REPO_ROOT = Path(__file__).resolve().parents[2]
COLLECT_CMD = REPO_ROOT / "bin" / "modellen-dashboard-collect"
REFRESH_SECONDS = 300


def load_state(state_dir: Path):
    snapshot = load_latest(state_dir)
    history = load_history(state_dir / "history.json")
    return snapshot, history


def run_collector(state_dir: Path) -> None:
    """Draai de collector op de achtergrond (vibe-python via launcher)."""
    if not COLLECT_CMD.exists():
        return
    subprocess.Popen(  # noqa: S603 — eigen launcher, geen user input
        [str(COLLECT_CMD), "--state-dir", str(state_dir)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mistral modellen-dashboard (GTK4)")
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    parser.add_argument("--dump", action="store_true", help="print platte tabel en exit (headless)")
    parser.add_argument("--refresh", action="store_true", help="collector nu draaien vóór tonen")
    args = parser.parse_args(argv)

    if args.refresh:
        run_collector(args.state_dir)

    snapshot, history = load_state(args.state_dir)
    if snapshot is None:
        print("Geen snapshot gevonden — draai eerst bin/modellen-dashboard-collect", file=sys.stderr)
        if args.dump:
            return 1
    if args.dump:
        if snapshot is not None:
            print(dump_text(snapshot, history))
        return 0 if snapshot is not None else 1

    import gi  # noqa: PLC0415 — alleen in GUI-modus

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gio, GLib, Gtk  # noqa: PLC0415

    class DashboardApp(Adw.Application):
        def __init__(self, state_dir: Path):
            super().__init__(application_id="ai.mistral.modellen-dashboard")
            self.state_dir = state_dir

        def do_activate(self):
            win = Adw.ApplicationWindow(application=self, title="Modellen-dashboard")
            win.set_default_size(1100, 640)
            self.window = win

            header = Adw.HeaderBar()
            refresh_btn = Gtk.Button(label="Verversen")
            refresh_btn.connect("clicked", lambda *_: self.refresh())
            header.pack_start(refresh_btn)
            self.status_label = Gtk.Label(label="")
            self.status_label.add_css_class("dim-label")
            header.pack_end(self.status_label)
            win.set_content(self._build_content(header))

            self.reload()
            GLib.timeout_add_seconds(REFRESH_SECONDS, self._auto_refresh)
            win.present()

        def _build_content(self, header: Adw.HeaderBar) -> Gtk.Widget:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            box.append(header)

            self.events_box = Gtk.ListBox()
            self.events_box.set_selection_mode(Gtk.SelectionMode.NONE)
            events_frame = Gtk.Frame(label="Nieuw / verdwenen (laatste events)")
            events_frame.set_child(self.events_box)

            columns = ["Model", "Routes", "Nieuw", "Sinds", "Context", "Capabilities", "Prijs in", "Prijs uit"]
            self.store = Gio.ListStore(item_type=Gtk.StringObject)
            self.column_view = Gtk.ColumnView()
            for title in columns:
                factory = Gtk.SignalListItemFactory()
                factory.connect("setup", self._setup_cell)
                factory.connect("bind", self._bind_cell, title)
                col = Gtk.ColumnViewColumn(title=title, factory=factory)
                col.set_resizable(True)
                self.column_view.append_column(col)
            self.column_view.set_model(Gtk.SingleSelection(model=self.store))
            scroll = Gtk.ScrolledWindow(child=self.column_view)
            scroll.set_vexpand(True)

            box.append(events_frame)
            box.append(scroll)
            return box

        def _setup_cell(self, factory, item):
            item.set_child(Gtk.Label(xalign=0))

        def _bind_cell(self, factory, item, title):
            row = self._current_rows[item.get_position()]
            values = {
                "Model": row.model + ("  ★" if row.recommended else ""),
                "Routes": row.routes,
                "Nieuw": "★ nieuw" if row.is_new else "",
                "Sinds": row.first_seen,
                "Context": row.context,
                "Capabilities": row.capabilities,
                "Prijs in": row.price_in,
                "Prijs uit": row.price_out,
            }
            label = item.get_child()
            label.set_text(values.get(title, ""))
            if row.is_new:
                label.add_css_class("success")

        def reload(self):
            snapshot, history = load_state(self.state_dir)
            if snapshot is None:
                self.status_label.set_text("nog geen data — draai de collector")
                return
            self._current_rows = build_rows(snapshot, history)
            self.store.splice(0, self.store.get_n_items(), [Gtk.StringObject.new(r.model) for r in self._current_rows])
            self.status_label.set_text(f"snapshot {snapshot.ts} — {len(snapshot.models)} modellen — routes: {snapshot.routes_ok}")
            for child in list(self.events_box):
                self.events_box.remove(child)
            for event in recent_events(self.state_dir, limit=10):
                self.events_box.append(
                    Gtk.Label(xalign=0, label=f"{event.ts[:19]}  [{event.route}] {event.event}  {event.model} {event.detail}")
                )

        def refresh(self):
            run_collector(self.state_dir)
            # herlaad na korte vertraging (collector is async gestart)
            GLib.timeout_add_seconds(8, lambda: (self.reload(), False)[1])

        def _auto_refresh(self):
            run_collector(self.state_dir)
            GLib.timeout_add_seconds(20, lambda: (self.reload(), False)[1])
            return True  # timer blijft lopen

    app = DashboardApp(args.state_dir)
    return app.run(None)


if __name__ == "__main__":
    raise SystemExit(main())
