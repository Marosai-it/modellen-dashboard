"""GTK4/libadwaita desktop-UI. Draait op system python3 (heeft pygobject).

Frames: Alle routes + Catalogus / API / OIDC, met zoekveld, capability-filter
en sorteerbare kolommen; daarnaast Levensduur en Geschiedenis.
Bovenaan samenvattings- en operatiebanden; "Laatste events" staat onder het modellenoverzicht.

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
from datetime import datetime, timezone
from pathlib import Path

from .budget import load_budget
from .history import ensure_private_dir, load_history, load_latest, load_previous
from .latency import load_latency
from .lifespan import compute_lifespans
from .readstate import filter_unread, load_read, mark_read
from .settings import load_theme, save_theme
from .sources import ROUTES
from .updater import update_repo
from .view import (
    build_budget_summary,
    build_latency_detail,
    build_model_detail,
    build_rows,
    build_snapshot_summary,
    collector_busy_message,
    collector_failure_message,
    collector_unavailable_message,
    dump_budget,
    dump_model_detail,
    dump_text,
    event_slices,
)

DEFAULT_STATE_DIR = Path.home() / ".local" / "state" / "modellen-dashboard"
REPO_ROOT = Path(__file__).resolve().parents[2]
COLLECT_CMD = REPO_ROOT / "bin" / "modellen-dashboard-collect"
REFRESH_SECONDS = 300

ROUTE_VIEWS = [("catalog", "Catalogus"), ("api", "API"), ("oidc", "OIDC")]
STACK_VIEWS = [("all", "Alle routes"), *ROUTE_VIEWS]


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
    """Gestructureerde operatiestatus die een reload overleeft."""

    def __init__(self):
        self.snapshot_missing = True
        self.collector_state = "idle"  # idle/running/missing
        self.collector_exit_code: int | None = None  # laatste fout blijft bij een nieuwe run zichtbaar
        self.update_message = ""
        self.update_state = "idle"  # idle/busy/info/error


def has_collector_error(status: StatusBoard) -> bool:
    return status.collector_state == "missing" or status.collector_exit_code is not None


def operation_banner_model(status: StatusBoard, has_displayable_data: bool | None) -> tuple[list[str], bool, bool]:
    """Geef berichten, busy en error zonder uit meldingstekst een staat af te leiden."""
    messages: list[str] = []
    collector_error = has_collector_error(status)
    busy = status.collector_state == "running" or status.update_state == "busy"
    error = collector_error or status.update_state == "error"
    if status.collector_state == "missing":
        messages.append(collector_unavailable_message())
    elif status.collector_state == "running":
        messages.append(collector_busy_message())
    if status.collector_exit_code is not None and status.collector_state != "missing":
        messages.append(collector_failure_message(status.collector_exit_code, has_displayable_data))
    if status.update_message:
        messages.append(status.update_message)
    if status.snapshot_missing and not collector_error:
        messages.append(
            "Geen actuele gegevens beschikbaar. Kies ‘Verversen’ om een nieuwe momentopname op te halen."
        )
    return messages, busy, error


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mistral modellen-dashboard (GTK4)")
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    parser.add_argument("--dump", action="store_true", help="print platte tabel en exit (headless)")
    parser.add_argument("--dump-model", metavar="MODEL_ID", help="print detail, prijsreeksen, latency en tijdlijn voor één model")
    parser.add_argument("--dump-budget", action="store_true", help="print budgetoverzicht uit budget.json en exit (headless)")
    parser.add_argument("--route", choices=[r for r, _ in STACK_VIEWS], help="route om te dumpen (standaard: all)")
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
    if args.dump_model is not None:
        if snapshot is None:
            print("Geen snapshot gevonden — draai eerst bin/modellen-dashboard-collect", file=sys.stderr)
            return 1
        info = snapshot.models.get(args.dump_model)
        if info is None and previous is not None:
            info = previous.models.get(args.dump_model)
        if info is None:
            print("Model niet gevonden in de beschikbare snapshots.", file=sys.stderr)
            return 1
        lifespan = next(
            (item for item in compute_lifespans(history, snapshot) if item.model == args.dump_model),
            None,
        )
        imported = load_latency(args.state_dir / "latency.json")
        latency = build_latency_detail(imported, args.dump_model, datetime.now(timezone.utc))
        detail = build_model_detail(info, lifespan, history, snapshot, latency=latency)
        print(dump_model_detail(detail))
        return 0
    if args.dump:
        if snapshot is None:
            print("Geen snapshot gevonden — draai eerst bin/modellen-dashboard-collect", file=sys.stderr)
            return 1
        route = None if args.route in (None, "all") else args.route
        print(dump_text(snapshot, history, route=route, previous=previous))
        return 0
    if args.dump_budget:
        state = load_budget(args.state_dir / "budget.json")
        print(dump_budget(build_budget_summary(state, datetime.now(timezone.utc))))
        return 0

    import gi  # noqa: PLC0415 — alleen in GUI-modus

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: PLC0415

    from .gtk_view import (  # noqa: PLC0415
        HistoryView,
        LifespanTable,
        ModelTable,
        OperationBanner,
        SettingsMenu,
        SnapshotSummary,
        build_events_expander,
    )
    from .detail_view import BudgetDialog, ModelDetailDialog  # noqa: PLC0415

    class DashboardApp(Adw.Application):
        def __init__(self, state_dir: Path):
            super().__init__(application_id="ai.mistral.modellen-dashboard")
            self.state_dir = state_dir
            self.theme = load_theme(state_dir / "settings.json")
            self.collector = CollectorMonitor(state_dir)
            self.status = StatusBoard()
            self.snapshot = None
            self.window = None
            self.updating = False
            self.update_dialog = None
            self.detail_dialog = None
            self.budget_dialog = None

        def do_activate(self):
            if self.window is not None:
                self.window.present()
                return
            self.style_manager = Adw.StyleManager.get_default()
            self._apply_theme(self.theme)
            win = Adw.ApplicationWindow(application=self, title="Modellen-dashboard")
            win.set_default_size(1200, 800)
            self.window = win
            self.header = header = Adw.HeaderBar()

            self.refresh_btn = refresh_btn = Gtk.Button()
            refresh_btn.add_css_class("primary-action")
            refresh_btn.add_css_class("suggested-action")
            refresh_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.refresh_icon = Gtk.Image.new_from_icon_name("view-refresh-symbolic")
            self.refresh_spinner = Gtk.Spinner()
            refresh_box.append(self.refresh_icon)
            refresh_box.append(self.refresh_spinner)
            refresh_box.append(Gtk.Label.new("Verversen"))
            refresh_btn.set_child(refresh_box)
            refresh_btn.connect("clicked", lambda *_: self.refresh())

            self.update_btn = update_btn = Gtk.Button.new_with_label("Update")
            update_btn.add_css_class("secondary-action")
            update_btn.connect("clicked", lambda *_: self.update())
            actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            self.settings_menu = SettingsMenu(self.theme, on_theme_change=self._on_theme_changed)
            header.pack_start(self.settings_menu)
            actions.append(update_btn)
            actions.append(refresh_btn)
            header.pack_end(actions)

            self.stack = Adw.ViewStack.new()
            self.tables = {}
            for route, title in STACK_VIEWS:
                table = ModelTable(on_details=self._open_model_detail)
                self.tables[route] = table
                self.stack.add_titled(table, route, title)
            self.lifespan_table = LifespanTable(on_details=self._open_model_detail)
            self.stack.add_titled(self.lifespan_table, "levensduur", "Levensduur")
            self.history_view = HistoryView()
            self.stack.add_titled(self.history_view, "geschiedenis", "Geschiedenis")
            self.stack.set_visible_child_name("all")
            self.switcher = switcher = Adw.ViewSwitcher.new()
            switcher.set_stack(self.stack)
            switcher.set_halign(Gtk.Align.CENTER)

            self.summary_band = SnapshotSummary()
            self.summary_band.budget_button.connect("clicked", self._open_budget)
            self.operation_banner = OperationBanner()
            self.events_expander = build_events_expander(
                [], total_count=0, read_ids=set(), on_change=self._on_events_change
            )
            self.content = Gtk.Box.new(Gtk.Orientation.VERTICAL, 32)
            self.content.add_css_class("dashboard-content")
            self.nav_row = nav_row = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 16)
            nav_row.append(switcher)
            self.content.append(self.summary_band)
            self.content.append(self.operation_banner)
            self.content.append(nav_row)
            self.stack.set_vexpand(True)
            self.content.append(self.stack)
            self.content.append(self.events_expander)

            self.scroller = Gtk.ScrolledWindow()
            self.scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            self.scroller.set_hexpand(True)
            self.scroller.set_vexpand(True)
            self.scroller.set_child(self.content)

            outer = Gtk.Box.new(Gtk.Orientation.VERTICAL, 0)
            outer.add_css_class("dashboard")
            self.theme_root = outer
            outer.append(header)
            outer.append(self.scroller)
            win.set_content(outer)
            self.css_provider = Gtk.CssProvider()
            self.css_provider.load_from_path(str(Path(__file__).with_name("style.css")))
            Gtk.StyleContext.add_provider_for_display(
                Gdk.Display.get_default(), self.css_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
            self._theme_handler = self.style_manager.connect("notify::dark", self._sync_theme)
            self._sync_theme()
            self.reload()
            GLib.timeout_add_seconds(1, self._poll_collector)
            GLib.timeout_add_seconds(REFRESH_SECONDS, self._auto_refresh)
            win.present()

        def _apply_theme(self, theme: str) -> None:
            schemes = {
                "system": Adw.ColorScheme.DEFAULT,
                "light": Adw.ColorScheme.FORCE_LIGHT,
                "dark": Adw.ColorScheme.FORCE_DARK,
            }
            self.style_manager.set_color_scheme(schemes.get(theme, Adw.ColorScheme.DEFAULT))

        def _on_theme_changed(self, theme: str) -> bool:
            self.theme = theme
            self._apply_theme(theme)
            try:
                save_theme(self.state_dir / "settings.json", theme)
            except (OSError, ValueError):
                self.settings_menu.set_save_failed(True)
                return False
            self.settings_menu.set_save_failed(False)
            return True

        def _sync_theme(self, *_args):
            if self.style_manager.get_dark():
                self.theme_root.add_css_class("dark")
            else:
                self.theme_root.remove_css_class("dark")

        def _open_model_detail(self, row) -> None:
            model_id = row.model
            snapshot, previous, history = load_state(self.state_dir)
            info = snapshot.models.get(model_id) if snapshot else None
            if info is None and previous is not None:
                info = previous.models.get(model_id)
            if info is None:
                self.operation_banner.set_messages(
                    ["Model niet gevonden in de beschikbare snapshots."],
                    error=True,
                )
                return
            lifespan = next(
                (item for item in compute_lifespans(history, snapshot) if item.model == model_id),
                None,
            )
            imported = load_latency(self.state_dir / "latency.json")
            latency = build_latency_detail(imported, model_id, datetime.now(timezone.utc))
            detail = build_model_detail(info, lifespan, history, snapshot, latency=latency)
            if self.detail_dialog is not None:
                self.detail_dialog.close()
            self.detail_dialog = ModelDetailDialog(detail, on_close=self._detail_closed)
            self.detail_dialog.present(self.window)

        def _detail_closed(self, dialog) -> None:
            if self.detail_dialog is dialog:
                self.detail_dialog = None

        def _open_budget(self, *_args) -> None:
            """Budget opent als centraal dialog, zoals de model-Details-knop."""
            state = load_budget(self.state_dir / "budget.json")
            summary = build_budget_summary(state, datetime.now(timezone.utc))
            if self.budget_dialog is not None:
                self.budget_dialog.close()
            self.budget_dialog = BudgetDialog(summary, on_close=self._budget_closed)
            self.budget_dialog.present(self.window)

        def _budget_closed(self, dialog) -> None:
            if self.budget_dialog is dialog:
                self.budget_dialog = None

        def _on_events_change(self, new_read: set[str]):
            """Herlaad inbox en Geschiedenis uit dezelfde actuele history en read-state."""
            history = load_history(self.state_dir / "history.json")
            mark_read(self.state_dir / "read.json", history, new_read)
            self.reload()

        def _set_status(self):
            collector_error = has_collector_error(self.status)
            busy_routes = ROUTES if self.status.collector_state == "running" else ()
            summary = build_snapshot_summary(self.snapshot, busy_routes=busy_routes)
            self.summary_band.set_summary(summary)
            budget = build_budget_summary(load_budget(self.state_dir / "budget.json"), datetime.now(timezone.utc))
            self.summary_band.set_budget(budget)
            if collector_error:
                self.summary_band.detail.set_visible(False)
            for table in self.tables.values():
                table.set_operation_error(collector_error)
            has_data = summary.has_displayable_data if summary is not None else None
            messages, busy, error = operation_banner_model(self.status, has_data)
            self.operation_banner.set_messages(messages, busy=busy, error=error)
            self._set_action_states()

        def _set_action_states(self):
            collector_busy = self.status.collector_state == "running"
            blocked = collector_busy or self.updating
            self.refresh_btn.set_sensitive(not blocked)
            self.update_btn.set_sensitive(not blocked)
            self.refresh_icon.set_visible(not collector_busy)
            self.refresh_spinner.set_visible(collector_busy)
            if collector_busy:
                self.refresh_spinner.start()
            else:
                self.refresh_spinner.stop()
            refresh_tip = "Nieuwe data ophalen en het scherm herladen"
            update_tip = "Code bijwerken en daarna de gegevens verversen"
            if collector_busy:
                refresh_tip = "Nieuwe gegevens ophalen…"
                update_tip = "Wacht tot het verversen klaar is."
            elif self.updating:
                refresh_tip = "Wacht tot de update klaar is."
                update_tip = "Code bijwerken…"
            self.refresh_btn.set_tooltip_text(refresh_tip)
            self.update_btn.set_tooltip_text(update_tip)

        def reload(self):
            snapshot, previous, history = load_state(self.state_dir)
            self.snapshot = snapshot
            self.status.snapshot_missing = snapshot is None
            _, all_events = event_slices(history)
            for route, _title in STACK_VIEWS:
                route_filter = None if route == "all" else route
                rows = (
                    build_rows(snapshot, history, route=route_filter, previous=previous)
                    if snapshot is not None else []
                )
                self.tables[route].set_rows(rows)
            self.lifespan_table.set_rows(compute_lifespans(history, snapshot) if snapshot is not None else [])
            was_expanded = self.events_expander.get_expanded()
            read_ids = load_read(self.state_dir / "read.json", {e.id for e in history})
            unread = filter_unread(all_events, read_ids)
            self.content.remove(self.events_expander)
            self.events_expander = build_events_expander(
                unread[:50], total_count=len(all_events), read_ids=read_ids,
                on_change=self._on_events_change, unread_count=len(unread),
            )
            self.events_expander.set_expanded(was_expanded)
            self.content.append(self.events_expander)
            self.history_view.set_events(all_events, read_ids)
            history_title = f"Geschiedenis — {len(unread)} ongelezen" if unread else "Geschiedenis"
            self.stack.get_page(self.history_view).set_title(history_title)
            self._set_status()

        def _start_collector(self):
            if self.updating or self.update_dialog is not None:
                return
            status = start_monitored_collector(self.collector, self._collector_finished)
            self.status.collector_state = "missing" if status == "missing" else "running"
            self._set_status()

        def _collector_finished(self, status: str):
            self.status.collector_state = "idle"
            self.status.collector_exit_code = None if status == "ok" else int(status.split(":")[1])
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
            if self.updating or self.update_dialog is not None or self.status.collector_state == "running":
                return
            heading = "Code bijwerken?"
            body = "Dit haalt de nieuwste code op met git pull --ff-only en ververst daarna de gegevens."
            if getattr(Adw, "AlertDialog", None) is not None:
                dialog = Adw.AlertDialog.new(heading, body)
            else:
                dialog = Adw.MessageDialog.new(self.window, heading, body)
            dialog.add_response("cancel", "Annuleren")
            dialog.add_response("update", "Update")
            dialog.set_response_appearance("update", Adw.ResponseAppearance.SUGGESTED)
            dialog.set_default_response("cancel")
            dialog.set_close_response("cancel")
            dialog.connect("response", self._update_response)
            self.update_dialog = dialog
            if isinstance(dialog, Adw.MessageDialog):
                dialog.present()
            else:
                dialog.present(self.window)

        def _update_response(self, dialog, response: str):
            if isinstance(dialog, Adw.MessageDialog):
                dialog.destroy()
            self.update_dialog = None  # AlertDialog sluit zichzelf na response
            if response == "update":
                self._start_update()

        def _start_update(self):
            if self.updating:
                return
            if self.status.collector_state == "running":
                self.status.update_message = (
                    "Update niet gestart: verversen is nog bezig. Kies Update opnieuw nadat dit klaar is."
                )
                self.status.update_state = "info"
                self._set_status()
                return
            self.updating = True
            self.status.update_message = "Code bijwerken…"
            self.status.update_state = "busy"
            self._set_status()

            def worker():
                try:
                    msg = update_repo(REPO_ROOT)
                    error = msg.startswith("git pull mislukt")
                except Exception as exc:  # UI-boundary: geen credentials of paden in de melding
                    msg = f"Update mislukt: {type(exc).__name__}"
                    error = True
                GLib.idle_add(self._update_done, msg, error)

            threading.Thread(target=worker, daemon=True).start()

        def _update_done(self, msg: str, error: bool):
            self.updating = False
            self.status.update_message = f"Update: {msg}"
            self.status.update_state = "error" if error else "info"
            self._start_collector()
            return False

        def _auto_refresh(self):
            self._start_collector()
            return True  # timer blijft lopen

    app = DashboardApp(args.state_dir)
    return app.run(None)


if __name__ == "__main__":
    raise SystemExit(main())
