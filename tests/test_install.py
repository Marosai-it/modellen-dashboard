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
    shutil.copytree(ROOT / "bin", repo / "bin")


def _run_install(repo: Path, home: Path, *, relative: bool = False, gio_fails: bool = False) -> subprocess.CompletedProcess:
    home.mkdir()
    env = os.environ.copy()
    env["HOME"] = str(home)
    if gio_fails:
        fake_bin = home / "fake-bin"
        fake_bin.mkdir()
        fake_gio = fake_bin / "gio"
        fake_gio.write_text("#!/bin/sh\necho 'simulated headless gio failure' >&2\nexit 1\n")
        fake_gio.chmod(0o755)
        env["PATH"] = str(fake_bin) + os.pathsep + env["PATH"]
    result = subprocess.run(
        ["bash", str(repo / "install.sh"), repo.name if relative else str(repo)],
        cwd=repo.parent if relative else repo,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result


def _executable(path: Path, prefix: str) -> str:
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(prefix):
            value = shlex.split(line[len(prefix):], posix=True)[0]
            return value.replace("%%", "%")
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
    budget_service = units / "modellen-dashboard-budget.service"
    assert _executable(budget_service, "ExecStart=") == str(repo / "bin/modellen-dashboard-budget")
    assert "@REPO@" not in budget_service.read_text(encoding="utf-8")
    assert (units / "modellen-dashboard-budget.timer").is_file()


def test_install_uses_actual_repo_path_for_desktop_and_systemd(tmp_path: Path):
    repo = tmp_path / "custom-checkout"
    _copy_checkout(repo)
    home = tmp_path / "home"
    _run_install(repo, home)
    _assert_installed(repo, home)


def test_install_warns_but_succeeds_when_gio_trust_fails(tmp_path: Path):
    repo = tmp_path / "custom-checkout"
    _copy_checkout(repo)
    home = tmp_path / "home"
    result = _run_install(repo, home, gio_fails=True)
    _assert_installed(repo, home)
    assert "simulated headless gio failure" in result.stderr
    assert "warning" in result.stderr.lower()
    assert "manually" in result.stderr.lower()


def test_install_canonicalizes_relative_path_and_escapes_exec(tmp_path: Path):
    repo = tmp_path / "relative & | checkout"
    _copy_checkout(repo)
    home = tmp_path / "home"
    _run_install(repo, home, relative=True)
    _assert_installed(repo.resolve(), home)


def _assert_native_validators(desktop: Path, units: Path) -> None:
    if shutil.which("desktop-file-validate"):
        result = subprocess.run(["desktop-file-validate", str(desktop)], capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
    if shutil.which("systemd-analyze"):
        for service in units.glob("*.service"):
            result = subprocess.run(["systemd-analyze", "verify", str(service)], capture_output=True, text=True)
            assert result.returncode == 0, result.stdout + result.stderr


def test_install_escapes_literal_dollar_and_backtick_paths(tmp_path: Path):
    repo = tmp_path / "dollar ${HOME} `tick` & |"
    _copy_checkout(repo)
    home = tmp_path / "home"
    _run_install(repo, home)
    desktop = home / ".local/share/applications/modellen-dashboard.desktop"
    units = home / ".config/systemd/user"
    assert "@REPO@" not in desktop.read_text(encoding="utf-8")
    for service in units.glob("*.service"):
        assert "@REPO@" not in service.read_text(encoding="utf-8")
    _assert_native_validators(desktop, units)
