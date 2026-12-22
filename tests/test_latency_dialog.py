from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

gi = pytest.importorskip("gi")
try:
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, Gio, GLib, Gtk
except (ImportError, ValueError) as exc:
    pytest.skip(f"GTK4/libadwaita niet beschikbaar: {exc}", allow_module_level=True)

if os.environ.get("MODELLEN_DASHBOARD_SKIP_GTK"):
    pytest.skip("Geen geïsoleerde display voor GTK-widgettests", allow_module_level=True)
if not Gtk.init_check():
    pytest.skip("Geen display voor GTK-widgettests", allow_module_level=True)
Adw.init()

from modellen_dashboard import app as app_module  # noqa: E402
from modellen_dashboard.detail_view import ModelDetailDialog  # noqa: E402
from modellen_dashboard.latency import LatencyImport, LatencyMeasurement  # noqa: E402
from modellen_dashboard.model import ModelInfo, Snapshot  # noqa: E402
from modellen_dashboard.view import Row, build_latency_detail, build_model_detail  # noqa: E402

T0 = "2026-12-22T00:00:00+00:00"
T1 = "2026-12-22T10:00:00+00:00"
T2 = "2026-12-22T11:00:00+00:00"
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def _drain() -> None:
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)


def _labels(widget) -> list[str]:
    result = [widget.get_text() or ""] if isinstance(widget, Gtk.Label) else []
    child = widget.get_first_child()
    while child is not None:
        result.extend(_labels(child))
        child = child.get_next_sibling()
    return result


def _find_button(widget, label: str):
    if isinstance(widget, Gtk.Button) and widget.get_label() == label:
        return widget
    child = widget.get_first_child()
    while child is not None:
        found = _find_button(child, label)
        if found is not None:
            return found
        child = child.get_next_sibling()
    return None


def _measurement(**changes) -> LatencyMeasurement:
    values = {
        "model": "m",
        "route": "api",
        "measured_at": T1,
        "metric_scope": "standard",
        "protocol_id": "p",
        "model_version": "v",
        "run_index": 0,
        "runs": 2,
        "max_tokens": 100,
        "status": "ok",
        "error": None,
        "ttft_s": Decimal("0.1"),
        "first_output_s": Decimal("0.2"),
        "total_s": Decimal("1"),
        "tokens_per_s": Decimal("10"),
        "tokens": 100,
        "tokens_estimated": False,
    }
    values.update(changes)
    return LatencyMeasurement(**values)


def _import(*measurements: LatencyMeasurement) -> LatencyImport:
    return LatencyImport(status="ok", imported_at=T0, measurements=tuple(measurements))


def _full_import() -> LatencyImport:
    return _import(
        _measurement(),
        _measurement(measured_at=T2, run_index=1, total_s=Decimal("3"), tokens_per_s=Decimal("30"), tokens=200),
        _measurement(model_version=None, tokens=50, tokens_per_s=Decimal("2.5"), tokens_estimated=None),
        _measurement(
            status="error",
            error="timeout",
            ttft_s=None,
            first_output_s=None,
            total_s=None,
            tokens_per_s=None,
            tokens=25,
            tokens_estimated=True,
        ),
        _measurement(protocol_id="precision", total_s=Decimal("1e999999999")),
        _measurement(protocol_id="precision", measured_at=T2, run_index=1, total_s=Decimal("1")),
    )


def _payload() -> dict:
    return {
        "model": "m",
        "route": "api",
        "measured_at": T1,
        "metric_scope": "standard",
        "protocol_id": "p",
        "model_version": "v",
        "run_index": 0,
        "runs": 1,
        "max_tokens": 100,
        "status": "ok",
        "error": None,
        "ttft_s": "0.1",
        "first_output_s": "0.2",
        "total_s": "1",
        "tokens_per_s": "10",
        "tokens": 100,
        "tokens_estimated": False,
    }


def _snapshot() -> Snapshot:
    info = ModelInfo(id="m", routes=["api"], first_seen=T0, last_seen=T0, catalog={"label": "Model"})
    return Snapshot(
        ts=T0,
        models={"m": info},
        routes_ok={"api": True},
        routes_error={"api": ""},
        routes_checked=["api"],
        routes_with_prior_data=[],
    )


def _detail(imported: LatencyImport):
    snapshot = _snapshot()
    latency = build_latency_detail(imported, "m", NOW)
    return build_model_detail(snapshot.models["m"], None, [], snapshot, latency=latency)


def test_dialog_latency_groups_samples_errors_and_accessibility():
    dialog = ModelDetailDialog(_detail(_full_import()))
    dialog.present()
    _drain()
    try:
        assert dialog.latency_box is not None
        assert len(dialog.latency_expanders) == 4
        assert all(expander.get_focusable() for expander in dialog.latency_expanders)
        assert not any(expander.get_expanded() for expander in dialog.latency_expanders)
        for expander in dialog.latency_expanders:
            expander.set_expanded(True)
        assert all(expander.get_expanded() for expander in dialog.latency_expanders)
        assert Gtk.test_accessible_has_property(dialog.latency_box, Gtk.AccessibleProperty.LABEL)
        texts = _labels(dialog)
        assert any("Groep api/standard/p/v" in text for text in texts)
        assert any("Groep api/standard/precision/v" in text for text in texts)
        assert any("aliasversie onbekend" in text for text in texts)
        assert any("precision_limit" in text for text in texts)
        assert any("timeout" in text for text in texts)
        assert any("?50" in text for text in texts)
        assert any("?2.5" in text for text in texts)
        assert any("~25" in text for text in texts)
        assert "Provenance" in texts
        assert "onbekend" in texts
        assert "geschat" in texts
        assert not any("credential-fragment" in text for text in texts)
    finally:
        dialog.close()
        GLib.usleep(250000)
        _drain()


@pytest.mark.parametrize(
    ("imported", "expected"),
    [
        (LatencyImport(status="missing"), "Geen latency-import gevonden."),
        (LatencyImport(status="invalid", error="invalid_state"), "Latency-import onleesbaar."),
        (_import(), "Geen latency-metingen voor dit model."),
    ],
)
def test_dialog_latency_missing_invalid_and_empty(imported, expected):
    dialog = ModelDetailDialog(_detail(imported))
    dialog.present()
    _drain()
    try:
        assert dialog.latency_box is not None
        assert dialog.latency_expanders == []
        assert expected in _labels(dialog)
    finally:
        dialog.close()
        GLib.usleep(250000)
        _drain()


def test_dialog_without_latency_has_no_latency_section():
    snapshot = _snapshot()
    detail = build_model_detail(snapshot.models["m"], None, [], snapshot)
    dialog = ModelDetailDialog(detail)
    dialog.present()
    _drain()
    try:
        assert dialog.latency_box is None
        assert dialog.latency_expanders == []
        assert "Latency" not in _labels(dialog)
    finally:
        dialog.close()
        GLib.usleep(250000)
        _drain()


@pytest.mark.parametrize(
    ("state", "expected_status", "expected_text", "expected_expanders"),
    [
        ("ok", "ok", "Groep api/standard/p/v", 1),
        ("missing", "missing", "Geen latency-import gevonden.", 0),
        ("invalid", "invalid", "Latency-import onleesbaar.", 0),
    ],
)
def test_app_open_model_detail_loads_latency(
    tmp_path: Path, monkeypatch, state, expected_status, expected_text, expected_expanders
):
    captured = {}
    dashboard = None
    original_run = Adw.Application.run
    original_init = Adw.Application.__init__
    original_scheme = Adw.StyleManager.get_default().get_color_scheme()

    def non_unique_init(application, *args, **kwargs):
        kwargs["flags"] = Gio.ApplicationFlags.NON_UNIQUE
        return original_init(application, *args, **kwargs)

    def run_and_quit(application, args):
        captured["app"] = application
        def quit_loop():
            application.quit()
            return False
        GLib.timeout_add(50, quit_loop)
        return original_run(application, args)

    monkeypatch.setattr(Adw.Application, "__init__", non_unique_init)
    monkeypatch.setattr(Adw.Application, "run", run_and_quit)
    monkeypatch.setattr(GLib, "timeout_add_seconds", lambda *_: 0)
    snapshot = _snapshot()
    monkeypatch.setattr(app_module, "load_state", lambda _state_dir: (snapshot, None, []))
    if state == "ok":
        payload = {"version": 1, "imported_at": T0, "measurements": [_payload()]}
        (tmp_path / "latency.json").write_text(json.dumps(payload), encoding="utf-8")
    elif state == "invalid":
        (tmp_path / "latency.json").write_text("not json", encoding="utf-8")

    try:
        assert app_module.main(["--state-dir", str(tmp_path)]) == 0
        dashboard = captured["app"]
        _drain()
        button = _find_button(dashboard.tables["all"], "Details")
        assert button is not None
        button.emit("clicked")
        _drain()
        dialog = dashboard.detail_dialog
        assert dialog is not None
        assert dialog.detail.latency is not None
        assert dialog.detail.latency.status == expected_status
        assert len(dialog.latency_expanders) == expected_expanders
        assert any(expected_text in text for text in _labels(dialog))
    finally:
        if dashboard is not None and dashboard.window is not None:
            if dashboard.detail_dialog is not None:
                dashboard.detail_dialog.close()
                GLib.usleep(250000)
                _drain()
            handler = getattr(dashboard, "_theme_handler", 0)
            if handler:
                dashboard.style_manager.disconnect(handler)
                dashboard._theme_handler = 0
            dashboard.window.destroy()
            _drain()
            Gtk.StyleContext.remove_provider_for_display(Gdk.Display.get_default(), dashboard.css_provider)
        Adw.StyleManager.get_default().set_color_scheme(original_scheme)
        _drain()
