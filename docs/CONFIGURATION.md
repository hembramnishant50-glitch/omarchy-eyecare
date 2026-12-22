# Configuration Guide

Settings are persisted in **both**:
- SQLite database: `~/.local/share/omarchy-eyecare/eyecare.db` (source of truth)
- Mirror JSON file: `~/.config/omarchy-eyecare/config.json`

Changes made in the **More** tab or via `eyecare set-json '{...}'` take effect immediately without restarting the daemon.

| Key | Default | Description |
| --- | --- | --- |
| `work_duration` | `1200` | Work interval in seconds (60–14400) |
| `break_duration` | `20` | Break duration in seconds (5–1800) |
| `break_mode` | `"strict"` | `"strict"`, `"flexible"`, or `"reminder"` |
| `overlay_opacity` | `84` | Break screen opacity % (20–100) |
| `warning_seconds` | `60` | Short warning lead time before break (`0` to disable) |
| `pre_warning_seconds` | `300` | Early warning lead time (`0` to disable) |
| `auto_lock` | `true` | Cover all monitors with break overlay |
| `use_system_lock` | `false` | Also call `omarchy-system-lock` (real `WlSessionLock`) |
| `auto_pause_media` | `true` | Pause playing MPRIS players when a break starts |
| `auto_resume_media` | `true` | Resume EyeCare-paused MPRIS players after break ends |
| `media_mute_fallback` | `true` | Mute non-MPRIS PipeWire/PulseAudio streams during breaks |
| `notifications_enabled` | `true` | Send desktop notifications via D-Bus |
| `sound_enabled` | `true` | Play subtle audio cues |
| `idle_detection` | `true` | Pause on idle, lock, and suspend |
| `idle_timeout_seconds` | `120` | Seconds before Wayland idle triggers |
| `idle_behavior` | `"pause"` | `"pause"` or `"continue"` |
| `continue_when_idle` | `false` | Mirrored convenience flag synced with `idle_behavior` |
| `daily_goal` | `15` | Daily completed break goal |
| `schedule_enabled` | `false` | Restrict tracking to daily hours |
| `schedule_start` | `"09:00"` | Schedule start (`HH:MM`, 24h) |
| `schedule_end` | `"18:00"` | Schedule end (`HH:MM`, 24h, supports overnight) |
| `postpone_seconds` | `180` | Postpone duration in flexible mode |
| `theme` | `"omarchy"` | `"omarchy"`, `"midnight"`, or `"paper"` |
