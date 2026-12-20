"""Tests voor scripts/check_secrets.py."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_secrets.py"


def _run(tmp_path: Path) -> tuple[int, str]:
    subprocess.run(["git", "-C", str(tmp_path), "init", "-q"], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A"],
        check=True, capture_output=True,
    )
    proc = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path)], capture_output=True, text=True)
    return proc.returncode, proc.stdout


def test_clean_repo_passes(tmp_path: Path):
    (tmp_path / "main.py").write_text("print('hello')\n")
    rc, out = _run(tmp_path)
    assert rc == 0 and "schoon" in out


def test_detects_api_key(tmp_path: Path):
    fake = "sk-" + "abcdefghijklmnopqrstuvwxyz0123456789"  # dynamisch: het testbestand zelf mag geen letterlijke key bevatten
    (tmp_path / "leak.py").write_text(f"KEY = '{fake}'\n")
    rc, out = _run(tmp_path)
    assert rc == 1 and "MOGELIJK SECRET" in out


def test_ignores_env_files(tmp_path: Path):
    fake = "sk-" + "abcdefghijklmnopqrstuvwxyz0123456789"
    (tmp_path / ".env").write_text(f"MISTRAL_API_KEY={fake}\n")
    rc, out = _run(tmp_path)
    assert rc == 0
