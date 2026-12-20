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
import os
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

from .history import ensure_private_dir, load_history, load_latest, load_previous
from .lifespan import compute_lifespans
from .readstate import filter_unread, load_read, mark_read
from .updater import update_repo
from .view import build_rows, dump_text, event_slices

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


def run_collector(state_dir: Path) -> subprocess.Popen | None:
    """Start de collector en geef het proces terug; log bevat alleen deze run."""
    if not COLLECT_CMD.exists():
        return None
    try:
        ensure_private_dir(state_dir)
        log_path = state_dir / "collector.log"
        fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as log:
            os.chmod(log_path, 0o600)
            return subprocess.Popen(  # noqa: S603 — eigen launcher, geen user input
                [str(COLLECT_CMD), "--state-dir", str(state_dir)],
                stdout=log,
                stderr=log,
            )
    except OSError:
        return None


class CollectorMonitor:
    """Houd één collectorproces bij, los van GTK."""

    def __init__(self, state_dir: Path):
        self.state_dir = state_dir
        self.process: subprocess.Popen | None = None

    def start(self) -> str:
        if self.process is not None:
            status = self.poll()
            if status != "missing":
                return status  # terminale status eerst melden; nieuwe start bij volgende aanroep
        self.process = run_collector(self.state_dir)
        return "missing" if self.process is None else "started"

    def poll(self) -> str:
        if self.process is None:
            return "missing"
        returncode = self.process.poll()
        if returncode is None:
            return "running"
        self.process = None
        return "ok" if returncode == 0 else f"error:{returncode}"


def start_monitored_collector(monitor: CollectorMonitor, on_terminal: Callable[[str], None]) -> str:
    """Meld een terminale run en start daarna de explicitement gevraagde nieuwe run."""
    status = monitor.start()
    if status == "ok" or status.startswith("error:"):
        on_terminal(status)
        status = monitor.start()
    return status


class StatusBoard:
    """Onafhankelijke statusregels die een reload overleven."""

    def __init__(self):
        self.snapshot = ""
        self.collector = ""
        self.collector_result = ""
        self.update = ""

    def text(self) -> str:
        return "  |  ".join(
            part for part in (self.snapshot, self.collector, self.collector_result, self.update) if part
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mistral modellen-dashboard (GTK4)")
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    parser.add_argument("--dump", action="store_true", help="print platte tabel en exit (headless)")
    parser.add_argument("--route", choices=[r for r, _ in ROUTE_VIEWS], help="alleen deze route dumpen")
    parser.add_argument("--refresh", action="store_true", help="collector nu draaien vóór tonen")
    args = parser.parse_args(argv)

    if args.refresh:
        process = run_collector(args.state_dir)
        if process is None:
            print("Collector niet gevonden", file=sys.stderr)
            return 1
        returncode = process.wait()
        if returncode != 0:
            print(f"Collector mislukt (exit {returncode}); zie {args.state_dir / 'collector.log'}", file=sys.stderr)
            return returncode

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
            self.collector = CollectorMonitor(state_dir)
            self.status = StatusBoard()
            self.updating = False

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
            GLib.timeout_add_seconds(1, self._poll_collector)
            GLib.timeout_add_seconds(REFRESH_SECONDS, self._auto_refresh)
            win.present()

        def _on_events_change(self, new_read: set[str], rebuild: bool = False):
            """Read-state wegschrijven (prune gebeurt in load_read). De expander update zichzelf in-place;
            alleen bij rebuild=True (auto-refresh) herbouwen we 'm."""
            history = load_history(self.state_dir / "history.json")
            mark_read(self.state_dir / "read.json", history, new_read)
            if rebuild:
                self.reload()

        def _set_status(self):
            self.status_label.set_text(self.status.text())

        def reload(self):
            snapshot, previous, history = load_state(self.state_dir)
            if snapshot is None:
                self.status.snapshot = "nog geen data — draai de collector"
                self._set_status()
                return
            events, all_events = event_slices(history)
            for route, _title in ROUTE_VIEWS:
                self.tables[route].set_rows(build_rows(snapshot, history, route=route, previous=previous))
            # Lebensdauer-tab uit history + latest
            self.lifespan_table.set_rows(compute_lifespans(history, snapshot))
            # events-expander vervangen door een verse, met read-state (gepruned tegen history);
            # open/dicht-status van de expander behouden (anders klapt 'ie dicht bij elke refresh)
            was_expanded = self.events_expander.get_expanded()
            read_ids = load_read(self.state_dir / "read.json", {e.id for e in history})
            unread = filter_unread(events, read_ids)  # event_slices sorteerde al; niet nogmaals sorteren
            self.content.remove(self.events_expander)
            self.events_expander = build_events_expander(unread, total_count=len(events), read_ids=read_ids,
                                                        on_change=self._on_events_change)
            self.events_expander.set_expanded(was_expanded or len(unread) > 0)
            self.content.prepend(self.events_expander)
            # geschiedenis-tab: álle events (gelezen dim, ongelezen gekleurd)
            self.history_view.set_events(all_events, read_ids)
            errors = {k: v for k, v in snapshot.routes_error.items() if v}
            status = f"snapshot {snapshot.ts[:19]} — {len(snapshot.models)} modellen — routes: {snapshot.routes_ok}"
            if errors:
                status += "  ⚠ " + "; ".join(f"{k}: {str(v)[:70]}" for k, v in errors.items())
            self.status.snapshot = status
            self._set_status()

        def _start_collector(self):
            status = start_monitored_collector(self.collector, self._collector_finished)
            if status == "missing":
                self.status.collector = "collector niet gevonden"
            else:
                self.status.collector = "collector draait…"
            self._set_status()

        def _collector_finished(self, status: str):
            self.status.collector = ""
            self.status.collector_result = "collector ok" if status == "ok" else (
                f"collector mislukt (exit {status.split(':')[1]}); zie collector.log"
            )
            self.reload()

        def _poll_collector(self):
            status = self.collector.poll()
            if status in ("running", "missing"):
                return True
            self._collector_finished(status)
            return True

        def refresh(self):
            self._start_collector()

        def update(self):
            if self.updating:
                return
            self.updating = True
            self.status.update = "update: git pull draait…"
            self._set_status()

            def worker():
                try:
                    msg = update_repo(REPO_ROOT)
                except Exception as exc:  # UI-boundary: toon een veilig type, geen credentials of paden
                    msg = f"update mislukt: {type(exc).__name__}"
                GLib.idle_add(self._update_done, msg)

            threading.Thread(target=worker, daemon=True).start()

        def _update_done(self, msg: str):
            self.updating = False
            self.status.update = f"update: {msg}"
            self._start_collector()
            self._set_status()
            return False

        def _auto_refresh(self):
            self._start_collector()
            return True  # timer blijft lopen

    app = DashboardApp(args.state_dir)
    return app.run(None)


if __name__ == "__main__":
    raise SystemExit(main())
