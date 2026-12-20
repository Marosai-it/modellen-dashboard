#!/usr/bin/env python3
"""pre_tool guard voor Vibe hooks.

Leest het hook-payload (JSON) van stdin en print een deny-JSON op stdout
als het shell-commando mogelijk destructief is. Print niets (exit 0) om
toe te staan. Fail-open bij parse-fouten, maar logt naar stderr.

Gebruik in .vibe/hooks.toml:
  [[hooks]]
  name = "guard-destructive-commands"
  type = "pre_tool"
  match = "re:bash|process_start"
  strict = true
  command = "python3 .vibe/scripts/guard.py"
"""
import json
import re
import sys

# Patronen die altijd een deny geven (ongeacht verdere argumenten)
ALWAYS_DENY = [
    re.compile(r"\bmkfs(?:\.\w+)?\b", re.IGNORECASE),
    re.compile(r"\b(?:shutdown|reboot|halt|poweroff)\b", re.IGNORECASE),
    re.compile(r"\bchmod\s+-R\s+[0-7]{3,4}\s+/", re.IGNORECASE),
    # git force-push, ook met globale opties ertussen (bijv. git -C <pad> push -f)
    re.compile(r"\bgit\b[^|;&]*\bpush\b[^|;&]*(?:--force(?:-with-lease)?\b|-f\b)", re.IGNORECASE),
    re.compile(r"\bgit\s+reset\s+--hard\b", re.IGNORECASE),
    re.compile(r"\bgit\s+clean\s+-[A-Za-z]*f", re.IGNORECASE),
    # dd naar een block device (behalve /dev/null) of redirect naar /dev/*
    re.compile(r"\bdd\b[^|;&]*\bof=/dev/(?!null\b)\S*", re.IGNORECASE),
    re.compile(r">\s*/dev/(?!null\b)\S+", re.IGNORECASE),
]

# rm -r (met of zonder -f) op root, home, $HOME, glob, . of .. — blokkeert elk absoluut pad
_RM = re.compile(r"\brm\b(?P<args>[^|;&]*)", re.IGNORECASE)
_DANGEROUS_RM_TARGET = re.compile(
    r"^(?:/|~(?:/|$)|\$\{?HOME\}?(/|$)|\*(?:/|$)|\.(?:/)?$|\.\.(?:/|$))"
)


def _dangerous_rm(cmd: str) -> bool:
    for m in _RM.finditer(cmd):
        tokens = m.group("args").split()
        flags = "".join(
            t.lstrip("-")
            for t in tokens
            if t.startswith("-") and t != "-" and not t.startswith("--")
        ).lower()
        if "r" not in flags:
            continue
        for target in (t for t in tokens if not t.startswith("-")):
            if _DANGEROUS_RM_TARGET.match(target):
                return True
    return False


def check_command(cmd: str):
    """Geeft een deny-dict terug als het commando destructief lijkt, anders None."""
    if not cmd:
        return None
    if _dangerous_rm(cmd):
        return {
            "decision": "deny",
            "reason": "geblokkeerd door guard (rm -r op root/home/absoluut pad): " + cmd[:160],
        }
    for pattern in ALWAYS_DENY:
        if pattern.search(cmd):
            return {
                "decision": "deny",
                "reason": "geblokkeerd door guard (mogelijk destructief): " + cmd[:160],
            }
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception as exc:
        print(f"guard: payload niet te parsen, fail-open: {exc}", file=sys.stderr)
        return 0
    cmd = str(payload.get("tool_input", {}).get("command", ""))
    if not cmd:
        print("guard: geen tool_input.command in payload, fail-open", file=sys.stderr)
        return 0
    deny = check_command(cmd)
    if deny:
        print(json.dumps(deny))
    return 0


if __name__ == "__main__":
    sys.exit(main())
