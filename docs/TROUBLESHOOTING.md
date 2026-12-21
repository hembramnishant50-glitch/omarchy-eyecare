# Troubleshooting

## Service not running
```bash
systemctl --user status omarchy-eyecare.service
journalctl --user -u omarchy-eyecare.service -n 50 --no-pager
eyecare start
```
Log file: `~/.local/share/omarchy-eyecare/eyecare.log`

## Plugin not visible on the bar
```bash
omarchy plugin validate ~/.config/omarchy/plugins/nishant.eyecare
omarchy-shell shell reloadPlugins
omarchy bar put nishant.eyecare --section right
```

## Stuck break overlay
Press **`Ctrl+Alt+Shift+Esc`**, or stop the daemon (`eyecare stop`) — the watchdog automatically dismisses the overlay within 8 seconds.

## Media not pausing/resuming
Check what MPRIS players are visible on the session bus:
```bash
eyecare media
```
Ensure `auto_pause_media` is `true` in Settings. EyeCare intentionally does **not** resume players that were already paused or that you manually changed during the break.

## Verify QML syntax and bar rendering
```bash
omarchy agent look plugin ~/.config/omarchy/plugins/nishant.eyecare --set phase=working --set workRemaining=1122
```
