#!/usr/bin/env bash
# install.sh — installeer de desktop-launcher éénmalig (goed).
# Daarna NOOIT meer handmatig de .desktop kopiëren: de Exec wijst naar het
# stabiele launcher-pad in de repo, dus code-updates gaan vanzelf.
#
# Gebruik: ./install.sh   (vanuit de repo-root)
set -euo pipefail
repo="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
desktop_src="$repo/modellen-dashboard.desktop"
desktop_dst="$HOME/.local/share/applications/modellen-dashboard.desktop"

mkdir -p "$HOME/.local/share/applications"
cp "$desktop_src" "$desktop_dst"
chmod +x "$desktop_dst"
# GNOME blokkeert .desktop-bestanden zonder trust-flag → klik doet niets
if command -v gio >/dev/null 2>&1; then
  gio set "$desktop_dst" metadata::trusted true
fi
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo "OK: $desktop_dst geïnstalleerd en trusted."
echo "Pin 'm nu één keer in je dock (rechtermuisknop in het app-menu → 'Pin'/'Vastzetten')."
echo "Daarna: code-wijzigingen in $repo werken vanzelf — herstart de app (of klik Update in de app)."
