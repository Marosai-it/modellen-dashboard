"""Headless tests voor collectorprocessen en UI-state."""
from __future__ import annotations

from pathlib import Path

from modellen_dashboard import app
from modellen_dashboard.model import Snapshot


class FakeProcess:
    def __init__(self, returncode: int | None):
        self.returncode = returncode
        self.wait_called = False

    def poll(self):
        return self.returncode

    def wait(self):
        self.wait_called = True
        return self.returncode


def test_collector_monitor_start_running_success_and_error(tmp_path: Path, monkeypatch):
    process = FakeProcess(None)
    monkeypatch.setattr(app, "run_collector", lambda _state_dir: process)
    monitor = app.CollectorMonitor(tmp_path)
    assert monitor.start() == "started"
    assert monitor.start() == "running"
    assert monitor.poll() == "running"
    process.returncode = 0
    assert monitor.poll() == "ok"
    assert monitor.poll() == "missing"

    process = FakeProcess(2)
    monkeypatch.setattr(app, "run_collector", lambda _state_dir: process)
    assert monitor.start() == "started"
    assert monitor.poll() == "error:2"


def test_collector_monitor_reports_terminal_before_restart(tmp_path: Path, monkeypatch):
    terminal = FakeProcess(2)
    monitor = app.CollectorMonitor(tmp_path)
    monitor.process = terminal
    calls = []

    def start_new(_state_dir):
        calls.append("start")
        return FakeProcess(0)

    monkeypatch.setattr(app, "run_collector", start_new)
    assert monitor.start() == "error:2"
    assert monitor.process is None and calls == []
    assert monitor.start() == "started"
    assert calls == ["start"]


def test_app_start_helper_reports_terminal_then_starts_requested_run(tmp_path: Path, monkeypatch):
    terminal = FakeProcess(2)
    monitor = app.CollectorMonitor(tmp_path)
    monitor.process = terminal
    new_process = FakeProcess(None)
    monkeypatch.setattr(app, "run_collector", lambda _state_dir: new_process)
    reported = []

    status = app.start_monitored_collector(monitor, reported.append)

    assert reported == ["error:2"]
    assert status == "started"
    assert monitor.process is new_process


def test_ui_pipeline_does_not_sort_legacy_events_twice():
    from datetime import datetime, timedelta, timezone
    from modellen_dashboard.model import HistoryEvent
    from modellen_dashboard.readstate import filter_unread
    from modellen_dashboard.view import event_slices

    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    events = [
        HistoryEvent(ts=(base + timedelta(minutes=i)).isoformat(), route="api", event="model_new", model=f"m{i}")
        for i in range(50)
    ]
    events.append(HistoryEvent(ts="legacy", route="api", event="model_new", model="newest-legacy"))
    ordered, _all_events = event_slices(events)
    unread = filter_unread(ordered, set())
    assert unread[0].model == "newest-legacy"


def test_operation_banner_preserves_update_and_collector_messages():
    status = app.StatusBoard()
    status.snapshot_missing = False
    status.collector_state = "running"
    status.collector_exit_code = 2
    status.update_message = "Update: git pull mislukt (exit 1)"
    status.update_state = "error"
    messages, busy, error = app.operation_banner_model(status, True)
    text = "\n".join(messages)
    assert busy and error
    assert "Nieuwe gegevens ophalen" in text
    assert "foutcode 2" in text
    assert "Update: git pull mislukt" in text
    assert "routes_ok" not in text


def test_operation_banner_keeps_last_error_during_retry_until_success():
    status = app.StatusBoard()
    status.snapshot_missing = False
    status.collector_state = "running"
    status.collector_exit_code = 2
    messages, busy, error = app.operation_banner_model(status, True)
    assert busy and error
    assert any("foutcode 2" in message for message in messages)

    status.collector_state = "idle"
    status.collector_exit_code = None
    messages, busy, error = app.operation_banner_model(status, True)
    assert messages == [] and not busy and not error


def test_operation_banner_no_snapshot_copy_yields_to_collector_error():
    status = app.StatusBoard()
    messages, busy, error = app.operation_banner_model(status, None)
    assert not busy and not error
    assert len(messages) == 1 and "Geen actuele gegevens beschikbaar" in messages[0]

    status.collector_exit_code = 1
    messages, busy, error = app.operation_banner_model(status, None)
    assert error and not busy
    assert any("Verversen mislukt" in message for message in messages)
    assert any("kunnen ontbreken of ouder zijn" in message for message in messages)
    assert all("Geen actuele gegevens beschikbaar" not in message for message in messages)


def test_missing_collector_suppresses_stale_exit_copy():
    status = app.StatusBoard()
    status.collector_state = "missing"
    status.collector_exit_code = 2
    messages, _busy, error = app.operation_banner_model(status, None)
    assert error
    assert any("niet beschikbaar" in message for message in messages)
    assert all("foutcode 2" not in message for message in messages)


def test_collector_monitor_reports_missing_launcher(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(app, "run_collector", lambda _state_dir: None)
    monitor = app.CollectorMonitor(tmp_path)
    assert monitor.start() == "missing"
    assert monitor.poll() == "missing"


def test_run_collector_truncates_log_and_forces_private_modes(tmp_path: Path, monkeypatch):
    launcher = tmp_path / "collector"
    launcher.write_text("")
    monkeypatch.setattr(app, "COLLECT_CMD", launcher)
    state = tmp_path / "state"
    state.mkdir()
    state.chmod(0o755)
    log = state / "collector.log"
    log.write_text("old log")
    log.chmod(0o644)
    process = FakeProcess(0)

    def fake_popen(_cmd, stdout, stderr):
        assert stdout is stderr
        stdout.write(b"new log\n")
        return process

    monkeypatch.setattr(app.subprocess, "Popen", fake_popen)
    assert app.run_collector(state) is process
    assert log.read_text() == "new log\n"
    assert state.stat().st_mode & 0o777 == 0o700
    assert log.stat().st_mode & 0o777 == 0o600


def test_main_refresh_waits_before_loading(tmp_path: Path, monkeypatch, capsys):
    process = FakeProcess(0)
    calls = []
    monkeypatch.setattr(app, "run_collector", lambda _state_dir: process)

    def fake_load(_state_dir):
        calls.append("load")
        return Snapshot(ts="2026-12-20T10:00:00+00:00", models={}), None, []

    monkeypatch.setattr(app, "load_state", fake_load)
    original_wait = process.wait

    def wait():
        calls.append("wait")
        return original_wait()

    monkeypatch.setattr(process, "wait", wait)
    assert app.main(["--state-dir", str(tmp_path), "--dump", "--refresh"]) == 0
    assert calls == ["wait", "load"]
    assert process.wait_called
    assert "Laatste controle:" in capsys.readouterr().out


def test_main_refresh_propagates_collector_failure(tmp_path: Path, monkeypatch, capsys):
    process = FakeProcess(3)
    monkeypatch.setattr(app, "run_collector", lambda _state_dir: process)
    monkeypatch.setattr(app, "load_state", lambda _state_dir: (_ for _ in ()).throw(AssertionError("may not load")))
    assert app.main(["--state-dir", str(tmp_path), "--dump", "--refresh"]) == 3
    assert "collector.log" in capsys.readouterr().err


def test_main_dump_all_maps_to_unfiltered_route(tmp_path: Path, monkeypatch, capsys):
    snapshot = Snapshot(ts="2026-12-20T10:00:00+00:00", models={})
    monkeypatch.setattr(app, "load_state", lambda _state_dir: (snapshot, None, []))
    seen = {}

    def fake_dump(_snapshot, _history, *, route, previous):
        seen["route"] = route
        return "ok"

    monkeypatch.setattr(app, "dump_text", fake_dump)
    assert app.main(["--state-dir", str(tmp_path), "--dump", "--route", "all"]) == 0
    assert seen["route"] is None
    assert capsys.readouterr().out.strip() == "ok"
