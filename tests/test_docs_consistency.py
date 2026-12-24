"""Docs-consistency guard (WO-6.44): README/INDEX mogen niet stilletjes rotten.

Elke Änderung aan bin/, systemd/ of de CLI-flags moet de README meepicken;
deze test faalt in CI als dat niet gebeurt.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from modellen_dashboard import app

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
INDEX = (ROOT / "docs" / "INDEX.md").read_text(encoding="utf-8")


def test_every_bin_script_is_in_readme_and_executable():
    bin_scripts = {p.name for p in (ROOT / "bin").iterdir() if p.is_file()}
    readme_scripts = set(re.findall(r"bin/(modellen-dashboard[\w-]*)", README))
    assert readme_scripts == bin_scripts, (
        f"README en bin/ lopen auseinander: alleen in README={readme_scripts - bin_scripts}, "
        f"alleen in bin/={bin_scripts - readme_scripts}"
    )
    for name in bin_scripts:
        assert os.access(ROOT / "bin" / name, os.X_OK), f"bin/{name} is niet executable"


def test_every_readme_timer_has_matching_unit_files():
    readme_timers = set(re.findall(r"systemctl --user enable --now (modellen-dashboard-[\w-]+)\.timer", README))
    unit_timers = {p.name[: -len(".timer")] for p in (ROOT / "systemd").glob("modellen-dashboard-*.timer")}
    assert readme_timers == unit_timers, (
        f"README-timers vs systemd/ lopen uiteen: alleen in README={readme_timers - unit_timers}, "
        f"alleen in systemd/={unit_timers - readme_timers}"
    )
    for timer in readme_timers:
        assert (ROOT / "systemd" / f"{timer}.service").is_file(), f"{timer}.service ontbreekt"


def test_readme_quickstart_flags_still_exist_in_cli(capsys):
    with pytest.raises(SystemExit) as excinfo:
        app.main(["--help"])
    assert excinfo.value.code == 0
    help_text = capsys.readouterr().out
    quickstart_flags = set()
    for line in README.splitlines():
        if "bin/modellen-dashboard " in line:  # de UI-launcher, niet -collect/-budget
            quickstart_flags.update(re.findall(r"--[\w-]+", line))
    assert quickstart_flags, "geen CLI-flags in de README-quickstart gevonden"
    missing = {flag for flag in quickstart_flags if flag not in help_text}
    assert not missing, f"flags in README maar niet in --help: {sorted(missing)}"


def test_readme_secret_scan_command_points_at_real_script():
    assert "scripts/check_secrets.py" in README
    assert (ROOT / "scripts" / "check_secrets.py").is_file()


def test_index_lists_every_src_module():
    modules = {
        p.stem
        for p in (ROOT / "src" / "modellen_dashboard").glob("*.py")
        if p.stem not in {"__init__", "__main__"}
    }
    missing = sorted(name for name in modules if name not in INDEX)
    assert not missing, f"modules ontbreken in docs/INDEX.md: {missing}"
