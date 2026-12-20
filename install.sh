#!/usr/bin/env bash
# install.sh — installeer de desktop-launcher éénmalig (goed).
# Genereert de .desktop vanuit modellen-dashboard.desktop.in met jouw $HOME.
# Daarna NOOIT meer handmatig de .desktop kopiëren: de Exec wijst naar het
# stabiele launcher-pad in de repo, dus code-updates gaan vanzelf.
#
# Gebruik: ./install.sh [pad-naar-repo]   (default: de map van dit script)
set -euo pipefail
repo="${1:-$(cd "$(dirname "$(readlink -f "$0")")" && pwd)}"

desktop_dst="$HOME/.local/share/applications/modellen-dashboard.desktop"
mkdir -p "$HOME/.local/share/applications"
sed "s|@HOME@|$HOME|g; s|@REPO@|$repo|g" "$repo/modellen-dashboard.desktop.in" > "$desktop_dst"
chmod +x "$desktop_dst"
# GNOME blokkeert .desktop-bestanden zonder trust-flag → klik doet niets
if command -v gio >/dev/null 2>&1; then
  gio set "$desktop_dst" metadata::trusted true
fi
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo "OK: $desktop_dst geïnstalleerd en trusted (Exec=$repo/bin/modellen-dashboard)."
echo "Pin 'm nu één keer in je dock. Code-wijzigingen in $repo werken vanzelf — herstart de app (of klik Update in de app)."
