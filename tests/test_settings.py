"""Tests voor private UI-voorkeuren (WO-6.29)."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from modellen_dashboard.settings import DEFAULT_THEME, THEMES, load_theme, save_theme


def test_missing_settings_default_to_system_without_creating_files(tmp_path: Path):
    path = tmp_path / "state" / "settings.json"
    assert load_theme(path) == DEFAULT_THEME == "system"
    assert not path.exists()
    assert not path.parent.exists()


@pytest.mark.parametrize("theme", THEMES)
def test_theme_round_trip_uses_versioned_json(tmp_path: Path, theme: str):
    path = tmp_path / "settings.json"
    save_theme(path, theme)
    assert load_theme(path) == theme
    assert json.loads(path.read_text(encoding="utf-8")) == {"version": 1, "theme": theme}


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "[]",
        '{"version": true, "theme": "dark"}',
        '{"version": 2, "theme": "dark"}',
        '{"version": 1, "theme": "blue"}',
        '{"version": 1, "theme": ["dark"]}',
    ],
)
def test_invalid_settings_fall_back_without_overwrite(tmp_path: Path, content: str):
    path = tmp_path / "settings.json"
    path.write_text(content, encoding="utf-8")
    assert load_theme(path) == "system"
    assert path.read_text(encoding="utf-8") == content


def test_unknown_fields_are_ignored_and_not_copied_on_save(tmp_path: Path):
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps({"version": 1, "theme": "dark", "unknown": {"raw": "not shown"}}),
        encoding="utf-8",
    )
    assert load_theme(path) == "dark"
    save_theme(path, "light")
    assert json.loads(path.read_text(encoding="utf-8")) == {"version": 1, "theme": "light"}


def test_save_forces_private_directory_and_file_modes(tmp_path: Path):
    state = tmp_path / "state"
    state.mkdir()
    state.chmod(0o755)
    path = state / "settings.json"
    save_theme(path, "dark")
    assert state.stat().st_mode & 0o777 == 0o700
    assert path.stat().st_mode & 0o777 == 0o600


def test_failed_atomic_replace_preserves_old_file_and_cleans_temp(tmp_path: Path, monkeypatch):
    path = tmp_path / "settings.json"
    save_theme(path, "dark")
    original = path.read_bytes()

    def fail_replace(_source, _destination):
        raise OSError("replace failed")

    monkeypatch.setattr(os, "replace", fail_replace)
    with pytest.raises(OSError, match="replace failed"):
        save_theme(path, "light")
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("theme", ["blue", "", None, 1, ["dark"]])
def test_save_rejects_unknown_theme_without_creating_file(tmp_path: Path, theme):
    path = tmp_path / "settings.json"
    with pytest.raises(ValueError, match="onbekend thema"):
        save_theme(path, theme)
    assert not path.exists()
