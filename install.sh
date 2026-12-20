#!/usr/bin/env bash
# install.sh — installeer de desktop-launcher en systemd user units éénmalig.
# Genereert beide vanuit templates met het werkelijke repo-pad, zodat code-
# updates vanzelf werken zonder hardcoded checkout-locatie.
#
# Gebruik: ./install.sh [pad-naar-repo]   (default: de map van dit script)
set -euo pipefail
repo_arg="${1:-$(cd "$(dirname "$(readlink -f "$0")")" && pwd -P)}"
repo="$(cd "$repo_arg" && pwd -P)"

desktop_dst="$HOME/.local/share/applications/modellen-dashboard.desktop"
units_dst="$HOME/.config/systemd/user"
mkdir -p "$HOME/.local/share/applications" "$units_dst"

python3 - "$repo" "$desktop_dst" "$units_dst" <<'PY'
from pathlib import Path
import sys

repo = Path(sys.argv[1])
desktop_dst = Path(sys.argv[2])
units_dst = Path(sys.argv[3])
# Templates zetten het pad tussen double quotes. Desktop en systemd hebben
# verschillende regels voor dollar, backtick, backslash en percent.
def escape_desktop(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("`", "\\\\`")
        .replace("$", "\\\\$")
        .replace("%", "%%")
    )


def escape_systemd(value: str) -> str:
    # Het executable-pad is het eerste argument; systemd expandert geen
    # variabele daar. Literal dollars en backticks blijven daarom ongemoeid.
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("%", "%%")
    )


def render(source: Path, destination: Path, escape) -> None:
    text = source.read_text(encoding="utf-8")
    destination.write_text(text.replace("@REPO@", escape(str(repo))), encoding="utf-8")


render(repo / "modellen-dashboard.desktop.in", desktop_dst, escape_desktop)
for source in sorted((repo / "systemd").glob("modellen-dashboard-*")):
    if source.suffix in {".service", ".timer"}:
        render(source, units_dst / source.name, escape_systemd)
PY

chmod +x "$desktop_dst"
# GNOME blokkeert .desktop-bestanden zonder trust-flag → klik doet niets.
# Headless systemen mogen gio laten falen; de installatie zelf blijft dan bruikbaar.
if command -v gio >/dev/null 2>&1; then
  if ! gio set "$desktop_dst" metadata::trusted true; then
    echo "Warning: GNOME trust flag could not be set; trust $desktop_dst manually before launching." >&2
  fi
fi
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo "OK: $desktop_dst en systemd user units geïnstalleerd voor $repo."
echo "Draai systemctl --user daemon-reload en enable de gewenste timers. Pin de app daarna eenmalig in je dock."
