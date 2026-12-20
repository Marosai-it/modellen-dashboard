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
# Templates zetten het pad tussen double quotes. Escape de inhoud voor zowel
# desktop-entry als systemd, inclusief literal percent tekens.
escaped_repo = str(repo).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")


def render(source: Path, destination: Path) -> None:
    text = source.read_text(encoding="utf-8")
    destination.write_text(text.replace("@REPO@", escaped_repo), encoding="utf-8")


render(repo / "modellen-dashboard.desktop.in", desktop_dst)
for source in sorted((repo / "systemd").glob("modellen-dashboard-*")):
    if source.suffix in {".service", ".timer"}:
        render(source, units_dst / source.name)
PY

chmod +x "$desktop_dst"
# GNOME blokkeert .desktop-bestanden zonder trust-flag → klik doet niets
if command -v gio >/dev/null 2>&1; then
  gio set "$desktop_dst" metadata::trusted true
fi
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo "OK: $desktop_dst en systemd user units geïnstalleerd voor $repo."
echo "Draai systemctl --user daemon-reload en enable de gewenste timers. Pin de app daarna eenmalig in je dock."
