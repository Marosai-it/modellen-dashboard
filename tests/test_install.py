"""Install-smoke zonder de echte gebruikersconfiguratie aan te raken."""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _copy_checkout(repo: Path) -> None:
    repo.mkdir(parents=True)
    shutil.copy2(ROOT / "install.sh", repo / "install.sh")
    shutil.copy2(ROOT / "modellen-dashboard.desktop.in", repo / "modellen-dashboard.desktop.in")
    shutil.copytree(ROOT / "systemd", repo / "systemd")


def _run_install(repo: Path, home: Path, *, relative: bool = False) -> None:
    home.mkdir()
    env = os.environ.copy()
    env["HOME"] = str(home)
    subprocess.run(
        ["bash", str(repo / "install.sh"), repo.name if relative else str(repo)],
        cwd=repo.parent if relative else repo,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


def _executable(path: Path, prefix: str) -> str:
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(prefix):
            return shlex.split(line[len(prefix):], posix=True)[0]
    raise AssertionError(f"geen {prefix} in {path}")


def _assert_installed(repo: Path, home: Path) -> None:
    desktop = home / ".local/share/applications/modellen-dashboard.desktop"
    assert _executable(desktop, "Exec=") == str(repo / "bin/modellen-dashboard")
    assert "@REPO@" not in desktop.read_text(encoding="utf-8")
    units = home / ".config/systemd/user"
    for name in ("collect", "prices", "quick"):
        service_path = units / f"modellen-dashboard-{name}.service"
        assert _executable(service_path, "ExecStart=") == str(repo / "bin/modellen-dashboard-collect")
        assert "@REPO@" not in service_path.read_text(encoding="utf-8")
        assert (units / f"modellen-dashboard-{name}.timer").is_file()


def test_install_uses_actual_repo_path_for_desktop_and_systemd(tmp_path: Path):
    repo = tmp_path / "custom-checkout"
    _copy_checkout(repo)
    home = tmp_path / "home"
    _run_install(repo, home)
    _assert_installed(repo, home)


def test_install_canonicalizes_relative_path_and_escapes_exec(tmp_path: Path):
    repo = tmp_path / "relative & | checkout"
    _copy_checkout(repo)
    home = tmp_path / "home"
    _run_install(repo, home, relative=True)
    _assert_installed(repo.resolve(), home)
