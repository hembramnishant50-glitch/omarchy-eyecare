# Installation Guide

No install scripts (`.sh`) or manual systemd units are required. Omarchy manages the plugin directly from Git, and `Service.qml` runs the bundled Python backend daemon automatically inside your session.

## 1. Install Runtime Requirements

On Omarchy / Arch Linux:

```bash
sudo pacman -S --needed python python-dbus python-gobject libpulse pipewire-audio sound-theme-freedesktop
```

What each package provides:
- `python` — core backend daemon and CLI (`sqlite3` stdlib)
- `python-dbus` — MPRIS media pause/resume, desktop notifications, and `systemd-logind` sleep integration
- `python-gobject` — GLib main loop for `systemd-logind` `PrepareForSleep`
- `libpulse` *(optional)* — `pactl` mute fallback for non-MPRIS audio streams
- `pipewire-audio` & `sound-theme-freedesktop` *(optional)* — gentle break sound cues via `pw-play`

## 2. Add & Enable the Plugin

```bash
omarchy plugin add https://github.com/hembramnishant50-glitch/omarchy-eyecare.git --enable
```

This clones the plugin to `~/.config/omarchy/plugins/io.github.hembramnishant50-glitch.omarchy-eyecare/`, validates `manifest.json`, enables the service and bar widget, and starts EyeCare automatically.

## 3. Optional: Put `eyecare` CLI on Your `PATH`

```bash
ln -s ~/.config/omarchy/plugins/io.github.hembramnishant50-glitch.omarchy-eyecare/cli/eyecare ~/.local/bin/eyecare
```

## Update

```bash
omarchy plugin update io.github.hembramnishant50-glitch.omarchy-eyecare
```

## Uninstall

```bash
omarchy plugin remove io.github.hembramnishant50-glitch.omarchy-eyecare
```

To also remove saved SQLite history, logs, and config:

```bash
rm -rf ~/.local/share/omarchy-eyecare ~/.config/omarchy-eyecare ~/.local/bin/eyecare
```
