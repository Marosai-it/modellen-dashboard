#!/usr/bin/env python3
"""Eenvoudige secret-scan voor CI: scant getrackte bestanden op patronen die op keys/tokens lijken.

Geen vervanging voor gitleaks, maar vangt de classics (Mistral/Bearer/OpenAI-achtige keys).
Exit 1 bij hit, met bestand:regel. .env-bestanden zijn uitgesloten (gitignored).
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"mistral[_-]?[a-z]*key\s*[:=]\s*[\"']?[A-Za-z0-9_-]{16,}", re.IGNORECASE),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{20,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    # dit project is PUBLIEK: absolute home-paden van een user zijn privé
    re.compile(r"/home/[a-z0-9_-]{3,}/"),
    # interne IPs
    re.compile(r"\b(192\.168\.|10\.0\.|172\.(1[6-9]|2\d|3[01])\.)\d{1,3}\.\d{1,3}\b"),
]

SKIP_NAMES = {".env", ".env.local"}
SKIP_PATHS = {"tests/test_secret_scan.py"}  # bevat expres fake-voorbeelden
SKIP_SUFFIXES = {".pyc"}


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    tracked = subprocess.run(
        ["git", "-C", str(root), "ls-files"], capture_output=True, text=True, check=True
    ).stdout.splitlines()
    hits = 0
    for rel in tracked:
        path = root / rel
        if path.name in SKIP_NAMES or rel in SKIP_PATHS or path.suffix in SKIP_SUFFIXES:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for pattern in PATTERNS:
                if pattern.search(line):
                    print(f"MOGELIJK SECRET: {rel}:{lineno}: {line.strip()[:80]}")
                    hits += 1
    if hits:
        print(f"\n{hits} hit(s) — draai dit NIET in git. Rotate de key eerst.")
        return 1
    print("secret-scan: schoon")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
