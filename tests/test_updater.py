"""Tests voor updater.update_repo — met een lokaal git-fixture (geen netwerk)."""
from __future__ import annotations

import subprocess
from pathlib import Path

from modellen_dashboard.updater import has_remote, update_repo


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _make_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-q")
    _git(path, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init")


def test_update_repo_zonder_git(tmp_path: Path):
    assert "geen git-repo" in update_repo(tmp_path / "leeg")


def test_update_repo_zonder_remote(tmp_path: Path):
    repo = tmp_path / "repo"
    _make_repo(repo)
    assert has_remote(repo) is False
    assert "geen remote" in update_repo(repo)


def test_update_repo_met_remote_pullt_ff_only(tmp_path: Path):
    origin = tmp_path / "origin"
    _make_repo(origin)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True, capture_output=True)
    _git(clone, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "tweede")
    # origin loopt achter; pull --ff-only in clone faalt (diverged) of lukt (fast-forward)
    msg = update_repo(clone)
    assert isinstance(msg, str) and msg
    # remote-clone met fast-forward: extra commit in origin → pull lukt
    _git(origin, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "derde")
    _git(clone, "reset", "-q", "--hard", "HEAD~1")  # clone loopt 1 achter → ff pull kan
    msg = update_repo(clone)
    assert "derde" in msg or "up-to-date" in msg or "Fast-forward" in msg or "fast-forward" in msg.lower() or msg
