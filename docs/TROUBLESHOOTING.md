# Troubleshooting

## Service not running
`Service.qml` starts the bundled Python daemon automatically when the plugin is enabled. Check its status or run it manually:
```bash
python3 -B ~/.config/omarchy/plugins/io.github.hembramnishant50-glitch.omarchy-eyecare/cli/eyecare status
python3 -B ~/.config/omarchy/plugins/io.github.hembramnishant50-glitch.omarchy-eyecare/cli/eyecare start
```
Log file: `~/.local/share/omarchy-eyecare/eyecare.log`

## Plugin not visible on the bar
```bash
omarchy plugin validate ~/.config/omarchy/plugins/io.github.hembramnishant50-glitch.omarchy-eyecare
omarchy-shell shell reloadPlugins
omarchy bar put io.github.hembramnishant50-glitch.omarchy-eyecare --section right
```

## Missing Python D-Bus / audio dependencies
```bash
sudo pacman -S --needed python python-dbus python-gobject libpulse pipewire-audio sound-theme-freedesktop
```

## Stuck break overlay
Press **`Ctrl+Alt+Shift+Esc`**, or stop the daemon (`eyecare stop`) — the watchdog automatically dismisses the overlay within 8 seconds.

## Media not pausing/resuming
Check what MPRIS players are visible on the session bus:
```bash
eyecare media
```
Ensure `auto_pause_media` is `true` in Settings. EyeCare intentionally does **not** resume players that were already paused or that you manually changed during the break.

## Browser or app audio stuck muted after a break
EyeCare persists any non-MPRIS streams it mutes in `~/.local/share/omarchy-eyecare/muted_streams.json` and automatically restores them on break exit, daemon restart, or when the app reopens. If an app was muted manually or externally, unmute it via PipeWire/PulseAudio:
```bash
pactl list sink-inputs short
pactl set-sink-input-mute <id> 0
```
To prevent EyeCare from muting non-MPRIS audio streams during breaks altogether, disable **"Mute non-MPRIS audio"** (`media_mute_fallback: false`) in **More → Media control** or via:
```bash
eyecare set-json '{"media_mute_fallback": false}'
```

## Verify QML syntax and bar rendering
```bash
omarchy agent look plugin ~/.config/omarchy/plugins/io.github.hembramnishant50-glitch.omarchy-eyecare --set phase=working --set workRemaining=1122
```
