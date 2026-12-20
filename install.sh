#!/usr/bin/env bash
# install.sh — installeer de desktop-launcher en systemd user units éénmalig.
# Genereert beide vanuit templates met het werkelijke repo-pad, zodat code-
# updates vanzelf werken zonder hardcoded checkout-locatie.
#
# Gebruik: ./install.sh [pad-naar-repo]   (default: de map van dit script)
set -euo pipefail
repo="${1:-$(cd "$(dirname "$(readlink -f "$0")")" && pwd)}"

desktop_dst="$HOME/.local/share/applications/modellen-dashboard.desktop"
mkdir -p "$HOME/.local/share/applications"
sed "s|@REPO@|$repo|g" "$repo/modellen-dashboard.desktop.in" > "$desktop_dst"
chmod +x "$desktop_dst"

units_dst="$HOME/.config/systemd/user"
mkdir -p "$units_dst"
for unit in "$repo"/systemd/modellen-dashboard-*.service "$repo"/systemd/modellen-dashboard-*.timer; do
  sed "s|@REPO@|$repo|g" "$unit" > "$units_dst/$(basename "$unit")"
done
# GNOME blokkeert .desktop-bestanden zonder trust-flag → klik doet niets
if command -v gio >/dev/null 2>&1; then
  gio set "$desktop_dst" metadata::trusted true
fi
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo "OK: $desktop_dst en systemd user units geïnstalleerd voor $repo."
echo "Draai systemctl --user daemon-reload en enable de gewenste timers. Pin de app daarna eenmalig in je dock."
