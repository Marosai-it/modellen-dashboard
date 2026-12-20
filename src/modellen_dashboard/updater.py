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


def has_remote(repo: Path) -> bool:
    result = _git(repo, "remote")
    return bool(result.returncode == 0 and result.stdout.strip())


def update_repo(repo: Path) -> str:
    """Pull --ff-only als er een remote is. Retourneert een korte, veilige melding."""
    if not (repo / ".git").exists():
        return "geen git-repo — code draait live vanuit deze map"
    if not has_remote(repo):
        return "geen remote geconfigureerd — herstart de app na code-wijzigingen"
    result = _git(repo, "pull", "--ff-only")
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip().splitlines()
        return "git pull mislukt: " + (detail[0] if detail else f"exit {result.returncode}")
    out = (result.stdout or "").strip().splitlines()
    return out[0] if out else "al up-to-date"
