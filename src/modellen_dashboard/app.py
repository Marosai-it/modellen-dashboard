"""GTK4/libadwaita desktop-UI. Draait op system python3 (heeft pygobject).

Frames: Adw.ViewStack met drie tabellen — Catalogus / API / OIDC — elk met
zoekveld + capability-filter en sorteerbare kolommen (prijs, context, caps).
Bovenaan een uitklapbaar "Laatste events"-blok (nieuw=groen, verdwenen=rood).

Gebruik:
    python3 -m modellen_dashboard.app            # GUI
    python3 -m modellen_dashboard.app --dump     # platte tabel (headless/CI)
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from .history import load_history, load_latest, load_previous
from .lifespan import compute_lifespans
from .readstate import inbox, load_read, mark_read
from .updater import update_repo
from .view import build_rows, dump_text, recent_events

DEFAULT_STATE_DIR = Path.home() / ".local" / "state" / "modellen-dashboard"
REPO_ROOT = Path(__file__).resolve().parents[2]
COLLECT_CMD = REPO_ROOT / "bin" / "modellen-dashboard-collect"
REFRESH_SECONDS = 300

ROUTE_VIEWS = [("catalog", "Catalogus"), ("api", "API"), ("oidc", "OIDC")]


def load_state(state_dir: Path):
    snapshot = load_latest(state_dir)
    previous = load_previous(state_dir)
    history = load_history(state_dir / "history.json")
    return snapshot, previous, history


def run_collector(state_dir: Path) -> None:
    """Draai de collector op de achtergrond (vibe-python via launcher).

    Output gaat naar state-dir/collector.log (laatste run) — zo zie je in de UI
    waarom een route down is (bv. OIDC reauthentication_required).
    """
    if not COLLECT_CMD.exists():
        return
    state_dir.mkdir(parents=True, exist_ok=True)
    log = open(state_dir / "collector.log", "ab")  # noqa: SIM115 — leeft tijdens de app
    subprocess.Popen(  # noqa: S603 — eigen launcher, geen user input
        [str(COLLECT_CMD), "--state-dir", str(state_dir)],
        stdout=log,
        stderr=log,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mistral modellen-dashboard (GTK4)")
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    parser.add_argument("--dump", action="store_true", help="print platte tabel en exit (headless)")
    parser.add_argument("--route", choices=[r for r, _ in ROUTE_VIEWS], help="alleen deze route dumpen")
    parser.add_argument("--refresh", action="store_true", help="collector nu draaien vóór tonen")
    args = parser.parse_args(argv)

    if args.refresh:
        run_collector(args.state_dir)

    snapshot, previous, history = load_state(args.state_dir)
    if snapshot is None:
        print("Geen snapshot gevonden — draai eerst bin/modellen-dashboard-collect", file=sys.stderr)
        return 1
    if args.dump:
        print(dump_text(snapshot, history, route=args.route, previous=previous))
        return 0

    import gi  # noqa: PLC0415 — alleen in GUI-modus

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk  # noqa: PLC0415

    from .gtk_view import HistoryView, LifespanTable, ModelTable, build_events_expander  # noqa: PLC0415

    class DashboardApp(Adw.Application):
        def __init__(self, state_dir: Path):
            super().__init__(application_id="ai.mistral.modellen-dashboard")
            self.state_dir = state_dir

        def do_activate(self):
            win = Adw.ApplicationWindow(application=self, title="Modellen-dashboard")
            win.set_default_size(1200, 700)
            self.window = win

            header = Adw.HeaderBar()
            refresh_btn = Gtk.Button.new_with_label("Verversen")
            refresh_btn.set_tooltip_text("Nieuwe data ophalen (collector) + scherm herladen")
            refresh_btn.connect("clicked", lambda *_: self.refresh())
            header.pack_start(refresh_btn)
            update_btn = Gtk.Button.new_with_label("Update")
            update_btn.set_tooltip_text("Code updaten (git pull als er een remote is) + data verversen + herladen")
            update_btn.connect("clicked", lambda *_: self.update())
            header.pack_start(update_btn)
            self.status_label = Gtk.Label.new("")
            self.status_label.add_css_class("dim-label")
            header.pack_end(self.status_label)

            # ViewStack met per-route frames + Lebensdauer-frame + switcher in de header
            self.stack = Adw.ViewStack.new()
            self.tables = {}
            for route, title in ROUTE_VIEWS:
                table = ModelTable()  # Box-subclass: constructor gebruiken, niet .new()
                self.tables[route] = table
                self.stack.add_titled(table, route, title)
            self.lifespan_table = LifespanTable()
            self.stack.add_titled(self.lifespan_table, "levensduur", "Levensduur")
            self.history_view = HistoryView()
            self.stack.add_titled(self.history_view, "geschiedenis", "Geschiedenis")
            switcher = Adw.ViewSwitcher.new()  # Adw.ViewStack hoort bij Adw.ViewSwitcher
            switcher.set_stack(self.stack)
            header.set_title_widget(switcher)

            self.events_expander = build_events_expander([], total_count=0, read_ids=set(), on_change=self._on_events_change)

            content = Gtk.Box.new(Gtk.Orientation.VERTICAL, 6)
            content.set_margin_top(6)
            content.set_margin_bottom(6)
            content.set_margin_start(6)
            content.set_margin_end(6)
            content.append(self.events_expander)
            self.stack.set_vexpand(True)
            content.append(self.stack)
            self.content = content

            outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 0)
            outer.append(header)
            outer.append(content)
            win.set_content(outer)

            self.reload()
            GLib.timeout_add_seconds(REFRESH_SECONDS, self._auto_refresh)
            win.present()

        def _on_events_change(self, new_read: set[str], rebuild: bool = False):
            """Read-state wegschrijven (prune gebeurt in load_read). De expander update zichzelf in-place;
            alleen bij rebuild=True (auto-refresh) herbouwen we 'm."""
            history = load_history(self.state_dir / "history.json")
            mark_read(self.state_dir / "read.json", history, new_read)
            if rebuild:
                self.reload()

        def reload(self):
            snapshot, previous, history = load_state(self.state_dir)
            if snapshot is None:
                self.status_label.set_text("nog geen data — draai de collector")
                return
            events = recent_events(self.state_dir, limit=50)
            for route, _title in ROUTE_VIEWS:
                self.tables[route].set_rows(build_rows(snapshot, history, route=route, previous=previous))
            # Lebensdauer-tab uit history + latest
            self.lifespan_table.set_rows(compute_lifespans(history, snapshot))
            # events-expander vervangen door een verse, met read-state (gepruned tegen history);
            # open/dicht-status van de expander behouden (anders klapt 'ie dicht bij elke refresh)
            was_expanded = self.events_expander.get_expanded()
            read_ids = load_read(self.state_dir / "read.json", {e.id for e in history})
            unread = inbox(events, read_ids)  # inbox = alleen ongelezen
            self.content.remove(self.events_expander)
            self.events_expander = build_events_expander(unread, total_count=len(events), read_ids=read_ids,
                                                        on_change=self._on_events_change)
            self.events_expander.set_expanded(was_expanded or len(unread) > 0)
            self.content.prepend(self.events_expander)
            # geschiedenis-tab: álle events (gelezen dim, ongelezen gekleurd)
            self.history_view.set_events(events, read_ids)
            errors = {k: v for k, v in snapshot.routes_error.items() if v}
            status = f"snapshot {snapshot.ts[:19]} — {len(snapshot.models)} modellen — routes: {snapshot.routes_ok}"
            if errors:
                status += "  ⚠ " + "; ".join(f"{k}: {v[:70]}" for k, v in errors.items())
            self.status_label.set_text(status)

        def refresh(self):
            run_collector(self.state_dir)
            GLib.timeout_add_seconds(8, lambda: (self.reload(), False)[1])

        def update(self):
            msg = update_repo(REPO_ROOT)
            run_collector(self.state_dir)
            GLib.timeout_add_seconds(8, lambda: (self.reload(), False)[1])
            self.status_label.set_text(f"update: {msg}")

        def _auto_refresh(self):
            run_collector(self.state_dir)
            GLib.timeout_add_seconds(20, lambda: (self.reload(), False)[1])
            return True  # timer blijft lopen

    app = DashboardApp(args.state_dir)
    return app.run(None)


if __name__ == "__main__":
    raise SystemExit(main())
