#!/usr/bin/env bash
set -euo pipefail

# Omarchy EyeCare Uninstaller
# Removes only files belonging to Omarchy EyeCare.
# Pass --purge to also delete the SQLite history database and config.

PLUGIN_ID="io.github.hembramnishant50-glitch.omarchy-eyecare"
APP_ROOT="${XDG_DATA_HOME:-$HOME/.local/share}/omarchy-eyecare"
PLUGIN_DEST="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/plugins/$PLUGIN_ID"
BIN_FILE="$HOME/.local/bin/eyecare"
SYSTEMD_FILE="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/omarchy-eyecare.service"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy-eyecare"
PURGE=0

if [[ "${1:-}" == "--purge" ]]; then
  PURGE=1
fi

echo "==> Uninstalling Omarchy EyeCare..."

if command -v systemctl >/dev/null 2>&1; then
  systemctl --user disable --now omarchy-eyecare.service >/dev/null 2>&1 || true
  rm -f "$SYSTEMD_FILE"
  systemctl --user daemon-reload >/dev/null 2>&1 || true
fi

if command -v omarchy >/dev/null 2>&1; then
  omarchy plugin disable "$PLUGIN_ID" >/dev/null 2>&1 || true
fi

rm -rf "$PLUGIN_DEST"
rm -f "$BIN_FILE"
rm -rf "$APP_ROOT/app"

if (( PURGE )); then
  rm -rf "$APP_ROOT" "$CONFIG_DIR"
  echo "    Removed database and configuration."
else
  echo "    Kept history database in $APP_ROOT and config in $CONFIG_DIR."
  echo "    Pass --purge to remove them too."
fi

omarchy-shell shell reloadPlugins >/dev/null 2>&1 || true
echo "==> Omarchy EyeCare uninstalled."
