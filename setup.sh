#!/usr/bin/env bash
# setup.sh — end-user setup in één commando (MD-023 / WO-6.45).
#
# 1. controleert dependencies (python3 + PyGObject met GTK4/libadwaita, git, systemd user session)
# 2. vraagt interactief eenmalig om een Mistral API-key en schrijft die naar
#    ~/.config/mistral/env (0600, buiten de repo — de launchers sourcen die bron;
#    de key komt nooit in argv, logs of de repo; bestaande regels zoals
#    MISTRAL_BUDGET_KEY blijven behouden). Non-interactief (geen tty)
#    prompt het script niet en raakt de env-bron niet aan.
# 3. draait install.sh (desktop-launcher + systemd user units)
# 4. systemctl --user daemon-reload + enable --now van collect + quick timers;
#    prices en budget alleen met --with-prices / --with-budget (of interactieve bevestiging)
# 5. doet een eerste collect als er een key of OIDC beschikbaar is (--no-collect slaat dit over)
#
# Gebruik: ./setup.sh [--skip-deps] [--skip-timers] [--no-collect] [--with-prices] [--with-budget] [pad-naar-repo]
set -euo pipefail

skip_deps=0
skip_timers=0
no_collect=0
with_prices=0
with_budget=0
repo_arg=""
while [ $# -gt 0 ]; do
  case "$1" in
    --skip-deps) skip_deps=1 ;;
    --skip-timers) skip_timers=1 ;;
    --no-collect) no_collect=1 ;;
    --with-prices) with_prices=1 ;;
    --with-budget) with_budget=1 ;;
    *) repo_arg="$1" ;;
  esac
  shift
done
if [ -z "$repo_arg" ]; then
  repo_arg="$(cd "$(dirname "$(readlink -f "$0")")" && pwd -P)"
fi
repo="$(cd "$repo_arg" && pwd -P)"

env_dir="$HOME/.config/mistral"
env_file="$env_dir/env"
interactive=0
[ -t 0 ] && interactive=1
[ "${SETUP_INTERACTIVE:-0}" = "1" ] && interactive=1
oidc_available=0
if [ "${SETUP_NO_OIDC:-0}" != "1" ] && command -v vibe >/dev/null 2>&1; then
  oidc_available=1
fi

echo "== modellen-dashboard setup =="

if [ "$skip_deps" -eq 0 ]; then
  echo "-- dependencies"
  command -v python3 >/dev/null 2>&1 || { echo "python3 ontbreekt" >&2; exit 1; }
  if ! python3 -c 'import gi; gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1")' >/dev/null 2>&1; then
    echo "PyGObject/GTK4/libadwaita ontbreken. Debian/Ubuntu: sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1" >&2
    echo "Fedora: sudo dnf install python3-gobject gtk4 libadwaita" >&2
    exit 1
  fi
  command -v git >/dev/null 2>&1 || echo "Waarschuwing: git ontbreekt — de Update-knop werkt dan niet." >&2
  command -v systemctl >/dev/null 2>&1 || echo "Waarschuwing: systemctl ontbreekt — timers worden overgeslagen." >&2
fi

key_present=0
[ -n "${MISTRAL_API_KEY:-}" ] && key_present=1
if [ "$key_present" -eq 0 ] && [ -f "$env_file" ] && grep -q '^MISTRAL_API_KEY=' "$env_file"; then
  key_present=1
fi

if [ "$key_present" -eq 0 ] && [ "$oidc_available" -eq 0 ] && [ "$interactive" -eq 1 ]; then
  echo "-- API-key"
  printf 'Mistral API-key (leeg = overslaan, dan is alleen de OIDC-route beschikbaar als Vibe is geïnstalleerd): '
  read -rs api_key || true
  echo
  if [ -n "$api_key" ]; then
    umask 077
    mkdir -p "$env_dir"
    chmod 700 "$env_dir"
    # enkele quotes in de key escapen; de key zelf komt nooit in argv of logs
    escaped="${api_key//\'/\'\\\'\'}"
    # bestaande regels behouden (o.a. MISTRAL_BUDGET_KEY); alleen een oude
    # API-key-regel vervangen, nooit het hele bestand overschrijven
    tmp_env="$env_file.tmp"
    if [ -f "$env_file" ]; then
      grep -vE '^(export )?MISTRAL_API_KEY=' "$env_file" > "$tmp_env" || true
    else
      : > "$tmp_env"
    fi
    printf 'MISTRAL_API_KEY='"'"'%s'"'"'\n' "$escaped" >> "$tmp_env"
    mv "$tmp_env" "$env_file"
    chmod 600 "$env_file"
    echo "OK: key weggeschreven naar $env_file (0600)."
    key_present=1
  else
    echo "Geen key opgegeven; de API-route is dan uitgeschakeld tot je MISTRAL_API_KEY zet in $env_file."
  fi
elif [ "$key_present" -eq 0 ]; then
  echo "-- API-key: geen key in env en non-interactief; zet MISTRAL_API_KEY in $env_file (0600) of export de variabele."
fi

echo "-- install.sh (desktop-launcher + systemd units)"
bash "$repo/install.sh" "$repo"

if [ "$skip_timers" -eq 0 ] && command -v systemctl >/dev/null 2>&1; then
  echo "-- systemd user timers"
  systemctl --user daemon-reload
  systemctl --user enable --now modellen-dashboard-collect.timer
  systemctl --user enable --now modellen-dashboard-quick.timer
  if [ "$with_prices" -eq 1 ] || { [ "$interactive" -eq 1 ] && { printf 'Ook de dagelijkse prijs-refresh inschakelen (scrapt docs.mistral.ai — check de ToS)? [j/N] '; read -r answer; [ "$answer" = "j" ] || [ "$answer" = "J" ]; }; }; then
    systemctl --user enable --now modellen-dashboard-prices.timer
  fi
  if [ "$with_budget" -eq 1 ] || { [ "$interactive" -eq 1 ] && { printf 'Ook de dagelijkse budget-refresh inschakelen (GET /v1/billing/budget; MISTRAL_BUDGET_KEY of OIDC)? [j/N] '; read -r answer; [ "$answer" = "j" ] || [ "$answer" = "J" ]; }; }; then
    systemctl --user enable --now modellen-dashboard-budget.timer
  fi
else
  echo "-- timers overgeslagen (--skip-timers of geen systemctl)"
fi

if [ "$no_collect" -eq 0 ] && { [ "$key_present" -eq 1 ] || [ "$oidc_available" -eq 1 ]; }; then
  echo "-- eerste collect"
  if ! "$repo/bin/modellen-dashboard-collect"; then
    echo "Waarschuwing: eerste collect mislukt (zie ~/.local/state/modellen-dashboard/collector.log); de app toont dit als routestatus." >&2
  fi
else
  echo "-- eerste collect overgeslagen (--no-collect of geen key/OIDC)"
fi

echo "Klaar. Start de app via het desktop-menu (modellen-dashboard) of: $repo/bin/modellen-dashboard"
echo "State staat in ~/.local/state/modellen-dashboard/ — buiten de repo."
