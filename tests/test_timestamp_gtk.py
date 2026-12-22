from __future__ import annotations

import os
import time
from collections.abc import Iterator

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

from modellen_dashboard.detail_view import _chart_date  # noqa: E402
from modellen_dashboard.gtk_view import _timestamp_key  # noqa: E402

UTC_MIN = "0001-01-01T00:00:00+00:00"
UTC_MAX = "9999-12-31T23:59:59+00:00"
MIN_OFFSET = "0001-01-01T00:00:00+23:59"
MAX_OFFSET = "9999-12-31T23:59:59-14:00"


@pytest.fixture
def new_york_timezone() -> Iterator[None]:
    previous = os.environ.get("TZ")
    os.environ["TZ"] = "America/New_York"
    time.tzset()
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = previous
        time.tzset()


def test_chart_date_falls_back_at_utc_minimum(new_york_timezone: None):
    assert _chart_date(UTC_MIN) == "onbekend"
    assert _chart_date(UTC_MAX) == "31-12-9999"


def test_timestamp_key_handles_boundaries():
    assert _timestamp_key(MIN_OFFSET) == (0, MIN_OFFSET.lower())
    assert _timestamp_key(MAX_OFFSET) == (0, MAX_OFFSET.lower())
    assert _timestamp_key(UTC_MIN) == (1, -62135596800.0)
    assert _timestamp_key(UTC_MAX) == (1, 253402300799.0)
