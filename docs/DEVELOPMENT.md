# Development Guide

## Project Structure

- `backend/` — Python 3 daemon, SQLite WAL database, state machine, MPRIS, D-Bus notifications, Hyprland/logind integration, and AF_UNIX JSON-RPC/stream server.
- `plugin/` — Omarchy shell QML plugin (`service`, `overlay`, `bar-widget`) with no symlinks.
- `cli/eyecare` — CLI communicating over `$XDG_RUNTIME_DIR/omarchy-eyecare.sock` (`0600`).
- `systemd/omarchy-eyecare.service` — User service unit.
- `tests/` — Automated stdlib `unittest` suite covering timers, modes, MPRIS, idle/lock/suspend, midnight rollover, SQLite recovery, sanitization, and socket streaming.

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## Plugin Validation & Visual Preview

```bash
omarchy plugin validate plugin
omarchy agent look plugin plugin --set phase=working --set workRemaining=1122
omarchy agent look plugin plugin --set phase=warning --set workRemaining=45
omarchy agent look plugin plugin --set phase=break --set breakRemaining=17
omarchy agent look plugin plugin --set phase=paused
```
