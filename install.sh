#!/usr/bin/env bash
set -euo pipefail

# Omarchy EyeCare Installer
# Installs the Python backend, CLI, systemd user service, and Omarchy shell plugin
# without modifying existing Omarchy configuration files unnecessarily.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ID="nishant.eyecare"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/omarchy-eyecare/app"
PLUGIN_DEST="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/plugins/$PLUGIN_ID"
BIN_DIR="$HOME/.local/bin"
SYSTEMD_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy-eyecare"

echo "==> Installing Omarchy EyeCare..."

# 1. Check required runtime dependencies
for cmd in python3 systemctl omarchy-shell; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Error: required command '$cmd' not found." >&2
    exit 1
  fi
done

# 2. Copy backend application + uninstall helper (clean copies, no symlinks)
mkdir -p "$APP_DIR" "$CONFIG_DIR" "$BIN_DIR" "$SYSTEMD_DIR"
rm -rf "$APP_DIR/backend"
cp -r "$SCRIPT_DIR/backend" "$APP_DIR/backend"
cp "$SCRIPT_DIR/uninstall.sh" "$APP_DIR/uninstall.sh"
chmod +x "$APP_DIR/uninstall.sh"

# 3. Install CLI executable
cp "$SCRIPT_DIR/cli/eyecare" "$BIN_DIR/eyecare"
chmod +x "$BIN_DIR/eyecare"

# 4. Install Omarchy shell plugin (strictly no symlinks inside plugin folder)
rm -rf "$PLUGIN_DEST"
mkdir -p "$PLUGIN_DEST"
cp -r "$SCRIPT_DIR/plugin/." "$PLUGIN_DEST/"

# Double-check manifest validity
if command -v omarchy >/dev/null 2>&1; then
  omarchy plugin validate "$PLUGIN_DEST"
fi

# 5. Install and enable systemd user service
cp "$SCRIPT_DIR/systemd/omarchy-eyecare.service" "$SYSTEMD_DIR/omarchy-eyecare.service"
systemctl --user daemon-reload
systemctl --user enable --now omarchy-eyecare.service

# 6. Enable plugin in Omarchy shell and put widget on the bar (right section)
if command -v omarchy >/dev/null 2>&1; then
  omarchy-shell shell reloadPlugins >/dev/null 2>&1 || true
  sleep 1
  omarchy plugin enable "$PLUGIN_ID" --section right || true
  omarchy bar put "$PLUGIN_ID" --section right || true
fi

echo "==> Omarchy EyeCare installed successfully!"
echo "    CLI:       eyecare status | eyecare dashboard | eyecare break"
echo "    Service:   systemctl --user status omarchy-eyecare.service"
echo "    Plugin:    $PLUGIN_DEST"
