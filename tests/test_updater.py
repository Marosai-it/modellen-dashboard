"""Tests voor updater.update_repo — met lokale git-fixtures (geen netwerk)."""
from __future__ import annotations

import subprocess
from pathlib import Path

from modellen_dashboard import updater
from modellen_dashboard.updater import has_remote, update_repo


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def _make_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-q")
    _commit(path, "init")


def _commit(repo: Path, message: str) -> None:
    _git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", message)


def _head(repo: Path) -> str:
    return _git(repo, "rev-parse", "HEAD")


def _clone(origin: Path, clone: Path) -> None:
    subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True, capture_output=True)


def test_update_repo_zonder_git(tmp_path: Path):
    assert "geen git-repo" in update_repo(tmp_path / "leeg")


def test_update_repo_zonder_remote(tmp_path: Path):
    repo = tmp_path / "repo"
    _make_repo(repo)
    assert has_remote(repo) is False
    assert "geen remote" in update_repo(repo)


def test_update_repo_fast_forwards_to_origin_head(tmp_path: Path):
    origin = tmp_path / "origin"
    _make_repo(origin)
    clone = tmp_path / "clone"
    _clone(origin, clone)
    _commit(origin, "remote update")
    assert _head(clone) != _head(origin)

    update_repo(clone)

    assert _head(clone) == _head(origin)


def test_update_repo_fast_forwards_without_upstream(tmp_path: Path):
    origin = tmp_path / "origin"
    _make_repo(origin)
    clone = tmp_path / "clone"
    _clone(origin, clone)
    branch = _git(clone, "branch", "--show-current")
    _git(clone, "config", "--unset", f"branch.{branch}.remote")
    _git(clone, "config", "--unset", f"branch.{branch}.merge")
    _commit(origin, "remote update")

    msg = update_repo(clone)

    assert "git pull geslaagd" in msg
    assert _head(clone) == _head(origin)


def test_update_repo_redacts_hostile_git_output(tmp_path: Path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    hostile = "https://user:secret@example.com/private"
    for returncode in (0, 1):
        def fake_git(_repo, *args, _rc=returncode):
            if args == ("remote",):
                return subprocess.CompletedProcess(args, 0, stdout="origin\n", stderr="")
            if args == ("branch", "--show-current"):
                return subprocess.CompletedProcess(args, 0, stdout="main\n", stderr="")
            if args[:2] == ("pull", "--ff-only"):
                assert args[2:] == ("origin", "main")
            return subprocess.CompletedProcess(args, _rc, stdout=hostile, stderr=hostile)

        monkeypatch.setattr(updater, "_git", fake_git)
        msg = updater.update_repo(repo)
        assert "secret" not in msg and "example.com" not in msg and "/private" not in msg
        if returncode == 0:
            assert msg == "git pull geslaagd"
        else:
            assert "exit 1" in msg


def test_update_repo_detached_head_returns_safe_error(tmp_path: Path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)

    def fake_git(_repo, *args):
        if args == ("remote",):
            return subprocess.CompletedProcess(args, 0, stdout="origin\n", stderr="")
        if args == ("branch", "--show-current"):
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
        raise AssertionError("pull mag niet starten zonder branch")

    monkeypatch.setattr(updater, "_git", fake_git)
    assert update_repo(repo) == "git pull mislukt (exit 1)"


def test_update_repo_rejects_diverged_heads_without_merging(tmp_path: Path):
    origin = tmp_path / "origin"
    _make_repo(origin)
    clone = tmp_path / "clone"
    _clone(origin, clone)
    _commit(origin, "remote change")
    _commit(clone, "local change")
    origin_head, clone_head = _head(origin), _head(clone)

    msg = update_repo(clone)

    assert "git pull mislukt" in msg
    assert _head(origin) == origin_head
    assert _head(clone) == clone_head
