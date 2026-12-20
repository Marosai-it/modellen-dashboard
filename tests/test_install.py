"""Install-smoke zonder de echte gebruikersconfiguratie aan te raken."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_install_uses_actual_repo_path_for_desktop_and_systemd(tmp_path: Path):
    repo = tmp_path / "custom-checkout"
    repo.mkdir()
    shutil.copy2(ROOT / "install.sh", repo / "install.sh")
    shutil.copy2(ROOT / "modellen-dashboard.desktop.in", repo / "modellen-dashboard.desktop.in")
    shutil.copytree(ROOT / "systemd", repo / "systemd")
    home = tmp_path / "home"
    home.mkdir()
    env = os.environ.copy()
    env["HOME"] = str(home)

    subprocess.run(["bash", str(repo / "install.sh"), str(repo)], env=env, check=True, capture_output=True, text=True)

    desktop = home / ".local/share/applications/modellen-dashboard.desktop"
    assert f"Exec={repo}/bin/modellen-dashboard" in desktop.read_text(encoding="utf-8")
    units = home / ".config/systemd/user"
    for name in ("collect", "prices", "quick"):
        service = (units / f"modellen-dashboard-{name}.service").read_text(encoding="utf-8")
        assert f"ExecStart={repo}/bin/modellen-dashboard-collect" in service
        assert "@REPO@" not in service
    for name in ("collect", "prices", "quick"):
        assert (units / f"modellen-dashboard-{name}.timer").is_file()
