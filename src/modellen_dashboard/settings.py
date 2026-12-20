"""Private, niet-geheime UI-voorkeuren buiten de repo."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from .history import ensure_private_dir

SETTINGS_VERSION = 1
DEFAULT_THEME = "system"
THEMES = ("system", "light", "dark")


def load_theme(path: Path) -> str:
    """Lees alleen een bekend thema; corrupte voorkeuren vallen terug op Systeem."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return DEFAULT_THEME
    if not isinstance(raw, dict) or type(raw.get("version")) is not int:
        return DEFAULT_THEME
    if raw["version"] != SETTINGS_VERSION:
        return DEFAULT_THEME
    theme = raw.get("theme")
    if not isinstance(theme, str) or theme not in THEMES:
        return DEFAULT_THEME
    return theme


def save_theme(path: Path, theme: str) -> None:
    """Schrijf atomair en privacy-vriendelijk; een mislukte write behoudt de oude file."""
    if not isinstance(theme, str) or theme not in THEMES:
        raise ValueError("onbekend thema")
    ensure_private_dir(path.parent)
    fd, tmp = tempfile.mkstemp(prefix=".settings-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"version": SETTINGS_VERSION, "theme": theme}, handle, ensure_ascii=False, indent=1)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
