# User Guide

## Bar Widget

Displays a minimal eye glyph + tabular countdown (`󰈈 18:42`):
- **Normal color**: Working normally.
- **Warning color**: Break approaching (warning window).
- **Urgent color**: Currently on an eye break.
- **Dimmed**: Paused, idle, session locked, sleeping, or outside working schedule.

### Mouse Actions
- **Left click**: Toggle the side-anchored EyeCare panel (`Now` / `Stats` / `More`).
- **Right click**: Pause / resume monitoring.
- **Middle click**: Start a break immediately.

## Break Overlay

When a break starts (Strict or Flexible mode with Overlay enabled):
- Full-screen blurred break interface appears on all connected monitors.
- Follow the 20-20-20 rule: look at something approximately 20 feet away until the countdown finishes.
- **Up / Down arrows**: Extend or shrink the active break by 20s (never below the base duration).
- **Flexible mode** lets you skip with `Esc` or the Skip button.
- **Emergency recovery**: press **`Ctrl+Alt+Shift+Esc`** at any time to immediately exit the break overlay. If the background daemon stops or crashes, the overlay auto-dismisses within 8 seconds.

## Panel Shortcuts

- `Esc`: Close panel (or dismiss confirmation modal).
- `Ctrl+1` / `Ctrl+2` / `Ctrl+3`: Switch to `Now` / `Stats` / `More`.
- `p` / `b` / `s`: Pause-resume / Start break / Skip break.
- `i` / `m` / `a`: Toggle idle pause / strict mode / sound.
- `+` / `-`: Focus cycle `±5 min`.
- `]` / `[`: Break length `±5 sec`.
