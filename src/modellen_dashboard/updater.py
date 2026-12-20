"""Update-logica voor de 'Update'-knop in de UI.

De app draait live vanuit de repo, dus code-updates hoeft je NIET te installeren —
een herstart van de app is genoeg. Deze module doet wél een `git pull --ff-only`
als er een remote is, en de caller draait daarna de collector + reload.
"""
from __future__ import annotations

import subprocess
from pathlib import Path


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        timeout=30,
    )


def _remote_names(repo: Path) -> list[str]:
    result = _git(repo, "remote")
    return result.stdout.split() if result.returncode == 0 else []


def has_remote(repo: Path) -> bool:
    return bool(_remote_names(repo))


def update_repo(repo: Path) -> str:
    """Pull expliciet de huidige branch; upstream-config is niet nodig."""
    if not (repo / ".git").exists():
        return "geen git-repo — code draait live vanuit deze map"
    remotes = _remote_names(repo)
    if not remotes:
        return "geen remote geconfigureerd — herstart de app na code-wijzigingen"
    remote = "origin" if "origin" in remotes else remotes[0]
    branch_result = _git(repo, "branch", "--show-current")
    branch = branch_result.stdout.strip()
    if branch_result.returncode != 0 or not branch:
        return f"git pull mislukt (exit {branch_result.returncode or 1})"
    result = _git(repo, "pull", "--ff-only", remote, branch)
    if result.returncode != 0:
        return f"git pull mislukt (exit {result.returncode})"
    return "git pull geslaagd" if result.stdout.strip() else "al up-to-date"
