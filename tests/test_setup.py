"""Setup-smoke zonder de echte gebruikersconfiguratie of het netwerk aan te raken (WO-6.45)."""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _copy_checkout(repo: Path) -> None:
    repo.mkdir(parents=True)
    for name in ("setup.sh", "install.sh", "modellen-dashboard.desktop.in"):
        shutil.copy2(ROOT / name, repo / name)
    shutil.copytree(ROOT / "systemd", repo / "systemd")
    shutil.copytree(ROOT / "bin", repo / "bin")


def _make_stubs(home: Path) -> Path:
    """Stub-bin met een loggende systemctl en een falende gio (headless-pad)."""
    stub = home / "stub-bin"
    stub.mkdir()
    log = home / "systemctl.log"
    (stub / "systemctl").write_text(
        f'#!/bin/sh\necho "$@" >> "{log}"\nexit 0\n', encoding="utf-8"
    )
    (stub / "gio").write_text('#!/bin/sh\necho "simulated headless gio failure" >&2\nexit 1\n', encoding="utf-8")
    for name in ("systemctl", "gio"):
        (stub / name).chmod(0o755)
    return stub


def _run_setup(repo: Path, home: Path, *args: str, stdin: bytes = b"", interactive: bool = False) -> subprocess.CompletedProcess:
    home.mkdir(exist_ok=True)
    stub = _make_stubs(home)
    env = os.environ.copy()
    env["HOME"] = str(home)
    env["PATH"] = str(stub) + os.pathsep + env["PATH"]
    env.pop("MISTRAL_API_KEY", None)
    env.pop("MISTRAL_BUDGET_KEY", None)
    env["SETUP_NO_OIDC"] = "1"  # tests raken nooit het netwerk/OIDC
    if interactive:
        env["SETUP_INTERACTIVE"] = "1"
    return subprocess.run(
        ["bash", str(repo / "setup.sh"), *args, str(repo)],
        cwd=repo,
        env=env,
        input=stdin.decode(),
        text=True,
        capture_output=True,
        timeout=60,
    )


def test_setup_non_interactive_installs_launcher_units_and_core_timers(tmp_path: Path):
    repo = tmp_path / "repo"
    _copy_checkout(repo)
    home = tmp_path / "home"
    result = _run_setup(repo, home, "--skip-deps", "--no-collect")
    assert result.returncode == 0, result.stdout + result.stderr
    assert (home / ".local/share/applications/modellen-dashboard.desktop").is_file()
    units = home / ".config/systemd/user"
    for name in ("collect", "quick", "prices", "budget"):
        assert (units / f"modellen-dashboard-{name}.service").is_file()
        assert (units / f"modellen-dashboard-{name}.timer").is_file()
    log = (home / "systemctl.log").read_text(encoding="utf-8")
    assert "--user daemon-reload" in log
    assert "--user enable --now modellen-dashboard-collect.timer" in log
    assert "--user enable --now modellen-dashboard-quick.timer" in log
    assert "prices.timer" not in log
    assert "budget.timer" not in log
    # non-interactief: env-bron onaangeroerd
    assert not (home / ".config/mistral/env").exists()


def test_setup_with_prices_and_budget_flags_enables_optional_timers(tmp_path: Path):
    repo = tmp_path / "repo"
    _copy_checkout(repo)
    home = tmp_path / "home"
    result = _run_setup(repo, home, "--skip-deps", "--no-collect", "--with-prices", "--with-budget")
    assert result.returncode == 0, result.stdout + result.stderr
    log = (home / "systemctl.log").read_text(encoding="utf-8")
    assert "modellen-dashboard-prices.timer" in log
    assert "modellen-dashboard-budget.timer" in log


def test_setup_skip_timers_enables_nothing(tmp_path: Path):
    repo = tmp_path / "repo"
    _copy_checkout(repo)
    home = tmp_path / "home"
    result = _run_setup(repo, home, "--skip-deps", "--no-collect", "--skip-timers")
    assert result.returncode == 0, result.stdout + result.stderr
    log_path = home / "systemctl.log"
    if log_path.exists():  # bij --skip-timers wordt systemctl nooit aangeroepen
        assert "enable --now" not in log_path.read_text(encoding="utf-8")
    assert "timers overgeslagen" in result.stdout


def test_setup_interactive_writes_key_to_private_env_file(tmp_path: Path):
    repo = tmp_path / "repo"
    _copy_checkout(repo)
    home = tmp_path / "home"
    result = _run_setup(repo, home, "--skip-deps", "--no-collect", stdin=b"testkey-123\n", interactive=True)
    assert result.returncode == 0, result.stdout + result.stderr
    env_file = home / ".config/mistral/env"
    assert env_file.is_file()
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    assert stat.S_IMODE((home / ".config/mistral").stat().st_mode) == 0o700
    content = env_file.read_text(encoding="utf-8")
    assert "MISTRAL_API_KEY='testkey-123'" in content
    # key staat in geen stdout/stderr van het script
    assert "testkey-123" not in result.stdout
    assert "testkey-123" not in result.stderr


def test_setup_interactive_empty_answer_leaves_env_untouched(tmp_path: Path):
    repo = tmp_path / "repo"
    _copy_checkout(repo)
    home = tmp_path / "home"
    result = _run_setup(repo, home, "--skip-deps", "--no-collect", stdin=b"\n", interactive=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not (home / ".config/mistral/env").exists()


def test_setup_script_passes_bash_syntax_check():
    result = subprocess.run(["bash", "-n", str(ROOT / "setup.sh")], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_setup_interactive_preserves_existing_env_lines(tmp_path: Path):
    """WO-6.50: een bestaande MISTRAL_BUDGET_KEY mag niet gewist worden bij key-invoer."""
    repo = tmp_path / "repo"
    _copy_checkout(repo)
    home = tmp_path / "home"
    env_dir = home / ".config/mistral"
    env_dir.mkdir(parents=True)
    env_file = env_dir / "env"
    env_file.write_text("MISTRAL_BUDGET_KEY='budget-key-456'\n", encoding="utf-8")
    result = _run_setup(repo, home, "--skip-deps", "--no-collect", stdin=b"testkey-123\n", interactive=True)
    assert result.returncode == 0, result.stdout + result.stderr
    content = env_file.read_text(encoding="utf-8")
    assert "MISTRAL_BUDGET_KEY='budget-key-456'" in content
    assert "MISTRAL_API_KEY='testkey-123'" in content
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600


def test_setup_interactive_replaces_existing_api_key_line(tmp_path: Path):
    """WO-6.50: een bestaande (export-)API-key-regel wordt vervangen, niet gedupliceerd."""
    repo = tmp_path / "repo"
    _copy_checkout(repo)
    home = tmp_path / "home"
    env_dir = home / ".config/mistral"
    env_dir.mkdir(parents=True)
    env_file = env_dir / "env"
    env_file.write_text(
        "export MISTRAL_API_KEY='oud'\nMISTRAL_BUDGET_KEY='budget-key-456'\n", encoding="utf-8"
    )
    result = _run_setup(repo, home, "--skip-deps", "--no-collect", stdin=b"nieuw-123\n", interactive=True)
    assert result.returncode == 0, result.stdout + result.stderr
    content = env_file.read_text(encoding="utf-8")
    assert content.count("MISTRAL_API_KEY=") == 1
    assert "MISTRAL_API_KEY='nieuw-123'" in content
    assert "oud" not in content
    assert "MISTRAL_BUDGET_KEY='budget-key-456'" in content
