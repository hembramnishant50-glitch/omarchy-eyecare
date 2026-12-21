# Installation Guide

## Prerequisites

Omarchy Linux with:
- Hyprland (Wayland)
- `omarchy-shell` / Quickshell
- `python3` with stdlib `sqlite3`, `dbus-python`, and PyGObject (`gi`)
- `systemd --user`
- Optional: `pw-play` or `paplay` for subtle sound cues

## Install

```bash
cd /home/nishant/Work/omarchy-eyecare
./install.sh
```

What `install.sh` installs (without modifying unrelated Omarchy configs):
1. Backend daemon → `~/.local/share/omarchy-eyecare/app/backend/`
2. CLI command → `~/.local/bin/eyecare`
3. Omarchy shell plugin → `~/.config/omarchy/plugins/io.github.hembramnishant50-glitch.omarchy-eyecare/` (validated via `omarchy plugin validate`)
4. Systemd user service → `~/.config/systemd/user/omarchy-eyecare.service` (enabled and started)
5. Enables `io.github.hembramnishant50-glitch.omarchy-eyecare` in `omarchy-shell` and places the bar widget in the `right` section.

## Uninstall

Keep history and settings:
```bash
eyecare uninstall
```

Remove everything including SQLite database and configuration:
```bash
eyecare uninstall --purge
```
