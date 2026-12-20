from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

_PROCESS: subprocess.Popen | None = None


def _free_display() -> tuple[int, int] | None:
    for number in range(88, 99):
        port = 8080 + number
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
        return number, port
    return None


def _ready(process: subprocess.Popen, port: int) -> bool:
    for _ in range(40):
        if process.poll() is not None:
            return False
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                return True
        except OSError:
            time.sleep(0.05)
    return False


def _stop(process: subprocess.Popen | None) -> None:
    if process is None:
        return
    process.terminate()
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def pytest_sessionstart(session) -> None:
    global _PROCESS
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return
    executable = shutil.which("gtk4-broadwayd")
    available = _free_display() if executable else None
    if available is None:
        os.environ["MODELLEN_DASHBOARD_SKIP_GTK"] = "1"
        return
    number, port = available
    try:
        process = subprocess.Popen(
            [executable, "--address", "127.0.0.1", f":{number}"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        os.environ["MODELLEN_DASHBOARD_SKIP_GTK"] = "1"
        return
    if not _ready(process, port):
        _stop(process)
        os.environ["MODELLEN_DASHBOARD_SKIP_GTK"] = "1"
        return
    os.environ["GDK_BACKEND"] = "broadway"
    os.environ["BROADWAY_DISPLAY"] = f":{number}"
    _PROCESS = process


def pytest_sessionfinish(session, exitstatus) -> None:
    global _PROCESS
    _stop(_PROCESS)
    _PROCESS = None
