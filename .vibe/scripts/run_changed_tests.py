#!/usr/bin/env python3
"""post_agent test-hook: draai alleen de tests die bij de huidige wijzigingen
horen; val terug op de volledige suite als er geen mapping is.

Mapping: src/modellen_dashboard/<module>.py -> tests/test_<module>*.py.
Wijzigingen in tests/ zelf -> die testbestanden.
Wijzigingen in .vibe/, docs/, systemd/, bin/ of geen bronwijziging -> volledige suite.
Volledige suite blijft altijd draaien in CI (.github/workflows/ci.yml).
"""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "modellen_dashboard"
TESTS = ROOT / "tests"


def changed_files() -> list[pathlib.Path]:
    out = subprocess.run(
        ["git", "status", "--porcelain", "-z"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout
    files = []
    for entry in out.split("\0"):
        if not entry:
            continue
        path = entry[3:] if entry.startswith(("R ", "C ")) else entry[3:]
        path = path.split(" -> ")[-1]
        files.append(ROOT / path)
    return files


def main() -> int:
    changed = changed_files()
    test_files: set[pathlib.Path] = set()
    src_changed = False
    for path in changed:
        try:
            rel = path.relative_to(ROOT)
        except ValueError:
            continue
        if rel.parts[0] == "tests" and rel.suffix == ".py":
            test_files.add(path)
        elif rel.parts[:2] == ("src", "modellen_dashboard") and rel.suffix == ".py":
            src_changed = True
            module = rel.stem
            if module in {"__init__", "__main__"}:
                continue
            matches = sorted(TESTS.glob(f"test_{module}*.py"))
            test_files.update(matches)

    if src_changed and not test_files:
        print("[run_changed_tests] geen testmapping gevonden, draai volledige suite", file=sys.stderr)
        return subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT).returncode
    if not test_files:
        print("[run_changed_tests] geen bronwijziging, draai volledige suite", file=sys.stderr)
        return subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT).returncode

    args = [sys.executable, "-m", "pytest", "-q", *[str(p.relative_to(ROOT)) for p in sorted(test_files)]]
    print(f"[run_changed_tests] {len(test_files)} testbestand(en): "
          + ", ".join(p.name for p in sorted(test_files)), file=sys.stderr)
    return subprocess.run(args, cwd=ROOT).returncode


if __name__ == "__main__":
    raise SystemExit(main())
