<div align="center">

<img src="assets/banner.svg" alt="Omarchy EyeCare — Work Better. Rest Your Eyes." width="100%"/>

<br/><br/>

<h1>👁️ Omarchy EyeCare</h1>
<p><em><strong>Work Better. Rest Your Eyes.</strong></em></p>

<p>
  <a href="#-installation"><img src="https://img.shields.io/badge/Omarchy-Linux-7aa2f7?style=for-the-badge&logo=archlinux&logoColor=white" alt="Omarchy Linux"/></a>
  <a href="#-architecture"><img src="https://img.shields.io/badge/Hyprland-Wayland-56b6c2?style=for-the-badge&logo=wayland&logoColor=white" alt="Hyprland Wayland"/></a>
  <a href="#-features"><img src="https://img.shields.io/badge/Quickshell-QML-ad8ee6?style=for-the-badge&logo=qt&logoColor=white" alt="Quickshell QML"/></a>
  <a href="#-testing"><img src="https://img.shields.io/badge/Tests-24%20Passing-78d99c?style=for-the-badge&logo=pytest&logoColor=111318" alt="24 Passing Tests"/></a>
  <a href="#-license"><img src="https://img.shields.io/badge/License-MIT-e0af68?style=for-the-badge" alt="MIT License"/></a>
</p>

<p>
  <strong>A native, lightweight, theme-reactive eye health &amp; screen break manager for Omarchy Linux.</strong><br/>
  No Electron &nbsp;·&nbsp; No accounts &nbsp;·&nbsp; No network tracking &nbsp;·&nbsp; Local SQLite history
</p>

<p>
  <a href="#-installation">Installation</a> &nbsp;•&nbsp;
  <a href="#-features">Features</a> &nbsp;•&nbsp;
  <a href="#-interface--controls">Interface</a> &nbsp;•&nbsp;
  <a href="#-media-control">Media Control</a> &nbsp;•&nbsp;
  <a href="#-cli-reference">CLI</a> &nbsp;•&nbsp;
  <a href="#-configuration">Configuration</a>
</p>

</div>

---

## 🖼️ Preview

<div align="center">
  <img src="preview.png" alt="Omarchy EyeCare — Animated Break Orb &amp; Side-Anchored Panel" width="100%"/>
  <br/>
  <sub><em>GPU-blurred breathing-orb break sanctuary &amp; side-anchored control panel following your live Omarchy theme (<code>20m · 20s</code>)</em></sub>
</div>

---

## 🚀 Installation

No `.sh` install scripts or manual systemd setup required — Omarchy manages the plugin directly from Git, and `Service.qml` launches the bundled Python daemon automatically inside your session.

### 1. Install Requirements

```bash
sudo pacman -S --needed python python-dbus python-gobject libpulse pipewire-audio sound-theme-freedesktop
```

*(Required: `python`. Recommended for MPRIS, notifications, and sleep detection: `python-dbus`, `python-gobject`. Optional for mute fallback and chimes: `libpulse`, `pipewire-audio`, `sound-theme-freedesktop`.)*

### 2. Add & Enable Plugin

```bash
omarchy plugin add https://github.com/hembramnishant50-glitch/omarchy-eyecare.git --enable
```

> Move it anytime with `omarchy bar move io.github.hembramnishant50-glitch.omarchy-eyecare --section left` — the popup panel automatically anchors beneath the new side.

### 3. Optional: Add `eyecare` CLI to `PATH`

```bash
ln -s ~/.config/omarchy/plugins/io.github.hembramnishant50-glitch.omarchy-eyecare/cli/eyecare ~/.local/bin/eyecare
```

### Update & Uninstall

```bash
omarchy plugin update io.github.hembramnishant50-glitch.omarchy-eyecare
omarchy plugin remove io.github.hembramnishant50-glitch.omarchy-eyecare

# Optional: remove saved SQLite history, config, and CLI symlink
rm -rf ~/.local/share/omarchy-eyecare ~/.config/omarchy-eyecare ~/.local/bin/eyecare
```

---

## ✨ Features

| | Feature | Details |
| :---: | :--- | :--- |
| ⏱️ | **Smart Break Scheduler** | Default **20 min focus / 20 sec rest**, customizable via capsule sliders, presets, or custom inputs. |
| 🌌 | **Animated Break Sanctuary** | Multi-monitor GPU-blurred live wallpaper (`MultiEffect`), 3-layer breathing orb, orbital stardust ring, pulsing progress arc, gentle eye-blink cue, and live **`breathe in` / `breathe out`** guidance. |
| 🎚️ | **Adjustable Transparency** | Control break-screen tint/opacity live (`20%`–`100%`, default `84%`) with a tactile slider and one-click **Preview lock screen**. |
| 🎵 | **Intelligent Media Control** | Automatically pauses playing **MPRIS** apps (Firefox, Chrome, Chromium, Brave, Spotify, VLC, MPV, AyuGram) with settle polling & selective resume — plus an optional **PipeWire/PulseAudio mute fallback** for non-MPRIS browser tabs. |
| 🎨 | **Live Omarchy Theming** | Follows `omarchy theme set` automatically via `qs.Commons.Color`, with high-contrast token derivation plus **Midnight** and **Paper** presets. |
| 📊 | **Stats & Historical Analytics** | Local SQLite (WAL) database tracking screen time, completed/skipped/missed breaks, compliance %, rolling 12h sparkline, 7d/30d/custom trends, and daily timeline. |
| 🧠 | **Idle, Lock & Sleep Aware** | Wayland `ext-idle-notify-v1` (`IdleMonitor`), native `omarchy.lock` awareness, `systemd-logind` `PrepareForSleep` listener, wall-clock jump detection, and midnight rollover. |
| 🛡️ | **Safe Recovery & Real Lock Option** | Emergency exit **`Ctrl+Alt+Shift+Esc`**, automatic daemon-death watchdog dismissal (8s), stale-session recovery, and optional native **`omarchy-system-lock`** (real `WlSessionLock` with PAM). |
| ⌨️ | **Keyboard-First Panel** | Compact side-anchored panel opening directly beneath whichever side of the bar (`left`, `center`, or `right`) holds the widget. |

---

## 🏗️ Architecture

```mermaid
flowchart LR
    subgraph Shell["omarchy-shell (Quickshell / QML)"]
        BW["BarWidget.qml\nGlyph + Countdown"]
        SV["Service.qml\nIPC + IdleMonitor + Watchdog"]
        DB["Dashboard.qml\nNow · Stats · More"]
        BO["BreakOverlay.qml\nBlurred Orb Sanctuary"]
    end

    subgraph Daemon["Managed Python 3 Daemon (launched by Service.qml)"]
        ENG["engine.py\nTimer & State Machine"]
        MED["media.py\nMPRIS + pactl Fallback"]
        NOT["notifier.py\nD-Bus + pw-play"]
        SYS["system.py\nHyprland + logind + Lock"]
        SQL[("eyecare.db\nSQLite WAL")]
    end

    CLI["eyecare CLI"] <-->|"AF_UNIX 0600 JSON-RPC"| ENG
    SV <-->|"eyecare watch stream"| ENG
    SV --> BO
    DB --> SV
    BW --> DB
    ENG --- MED & NOT & SYS & SQL
```

---

## 🎛️ Interface & Controls

### 1. Bar Widget

Displays a single clean glyph + tabular countdown: **`󰈈 18:42`** — dimmed when paused/away, warning amber when approaching, and urgent color during a break.

| Input | Action |
| :--- | :--- |
| **Left click** | Toggle the side-anchored EyeCare panel |
| **Right click** | Pause / resume monitoring |
| **Middle click** | Start a break immediately |

### 2. Control Panel (`Now` · `Stats` · `More`)

- **Now:** Split countdown hero + mini cycle dial, 3-up toggle tiles (**Timer**, **Media**, **Idle**), rolling 12-hour sparkline pulse card, capsule sliders (**Focus cycle**, **Look away for**), 2×2 rule tiles (**Overlay**, **Strict**, **Alerts**, **Sound**), action pills, and keycap footer.
- **Stats:** Range pills (`Today`, `Yest`, `7d`, `30d`, `Custom`), summary tiles, pill-bar trend chart, and color-coded daily timeline.
- **More:** Theme switcher (**Omarchy**, **Midnight**, **Paper**), break mode (**Strict**, **Flexible**, **Notify only**), **`Lock screen opacity`** slider + **`Preview lock screen`** button, custom intervals, daily goal stepper, pre-warning selector, real OS session lock toggle, idle/schedule options, **Media control** card, **Test alert**, and confirmed history clear.

### 3. Keyboard Shortcuts

| Context | Key | Action |
| :--- | :--- | :--- |
| **Panel** | `p` | Pause / resume monitoring |
| **Panel** | `b` | Take a break now |
| **Panel** | `s` | Skip current/next break |
| **Panel** | `i` / `m` / `a` | Toggle idle pause / strict mode / sound |
| **Panel** | `+` / `-` | Focus cycle `±5 min` |
| **Panel** | `]` / `[` | Break length `±5 sec` |
| **Panel** | `Ctrl+1` `2` `3` | Switch to **Now** / **Stats** / **More** |
| **Panel** | `Esc` | Close panel |
| **Break Screen** | `↑` / `↓` | Add / remove `20s` (never below base duration) |
| **Break Screen** | `Esc` | Skip break *(flexible mode or preview only)* |
| **Break Screen** | `Ctrl+Alt+Shift+Esc` | **Emergency exit** *(works in every mode)* |

---

## 🎧 Media Control

- **Automatic MPRIS pause & resume:** Detects active players (Firefox, Chrome, Chromium, Brave, Spotify, VLC, MPV, AyuGram, etc.), waits briefly for D-Bus status to settle, tracks manual playback changes during breaks, and resumes **only** what EyeCare paused.
- **Non-MPRIS fallback:** Optionally mutes active PipeWire/PulseAudio streams during breaks (`pactl`) for browser tabs that don't expose MPRIS, then unmutes only the streams EyeCare muted. Never touches `quickshell` / `pw-play` / `paplay` chimes and never kills processes.
- **Manual controls:** Toggle **Pause media on break**, **Auto-resume after break**, **Mute non-MPRIS audio**, control individual detected players (**Pause / Play**), or click **Pause all / Resume / Scan** inside **More**.

---

## 💻 CLI Reference

```bash
# Service lifecycle
eyecare start | stop | restart
eyecare status [--json]

# Interface
eyecare dashboard                  # Open Now view
eyecare analytics                  # Open Stats view
eyecare settings                   # Open More view
omarchy-shell io.github.hembramnishant50-glitch.omarchy-eyecare previewOverlay   # Preview break screen safely

# Timer & break controls
eyecare break                      # Start a break immediately
eyecare pause | resume | toggle-pause
eyecare skip                       # Skip current or next break
eyecare postpone [seconds]         # Postpone break (flexible mode)
eyecare extend-break <±seconds>    # Adjust an active break
eyecare restart-timer              # Reset focus countdown

# Media & diagnostics
eyecare media                      # List detected MPRIS players
eyecare media-pause                # Pause active media now
eyecare media-resume               # Resume/unmute paused media
eyecare media-toggle <bus_name>    # Toggle one MPRIS player
eyecare test-notification          # Send a test notification & chime

# Data & settings
eyecare analytics --json --range 7d|30d|today|yesterday|custom [--start YYYY-MM-DD --end YYYY-MM-DD]
eyecare set-json '{"work_duration":1200,"break_duration":20,"overlay_opacity":84}'
eyecare reset-today
eyecare clear-history
eyecare uninstall                  # Prints the omarchy plugin remove command
```

---

## ⚙️ Configuration

Settings persist in SQLite (`~/.local/share/omarchy-eyecare/eyecare.db`) and mirror to `~/.config/omarchy-eyecare/config.json`.

| Key | Default | Description |
| :--- | :---: | :--- |
| `work_duration` | `1200` | Focus interval in seconds (`60`–`14400`) |
| `break_duration` | `20` | Rest duration in seconds (`5`–`1800`) |
| `break_mode` | `"strict"` | `"strict"`, `"flexible"`, or `"reminder"` |
| `overlay_opacity` | `84` | Break screen opacity % (`20`–`100`) |
| `auto_lock` | `true` | Show the multi-monitor break screen |
| `use_system_lock` | `false` | Also trigger native `omarchy-system-lock` (PAM) |
| `auto_pause_media` | `true` | Pause playing media when a break starts |
| `auto_resume_media` | `true` | Resume EyeCare-paused media after break ends |
| `media_mute_fallback` | `true` | Mute non-MPRIS audio streams during breaks |
| `notifications_enabled` | `true` | Send desktop notifications via D-Bus |
| `sound_enabled` | `true` | Play gentle sound cues via PipeWire/PulseAudio |
| `idle_detection` | `true` | Pause tracking on idle, lock, and suspend |
| `continue_when_idle` | `false` | Keep countdown running while idle |
| `daily_goal` | `15` | Daily completed break target |
| `warning_seconds` | `60` | Pre-break warning lead time (`0` to disable) |
| `schedule_enabled` | `false` | Restrict tracking to daily working hours |
| `schedule_start` / `end` | `"09:00"` / `"18:00"` | 24-hour range (supports overnight windows) |
| `theme` | `"omarchy"` | `"omarchy"`, `"midnight"`, or `"paper"` |

---

## 🧪 Testing

```bash
python3 -m unittest discover -s tests -v
omarchy plugin validate .
/usr/lib/qt6/bin/qmllint -I "$OMARCHY_PATH/shell" ./*.qml
```

Automated coverage includes: 20-20-20 cycle calculations, custom intervals, persistence, strict/flexible/postpone modes, live break extend/shrink, delayed D-Bus MPRIS pause/resume, player exit mid-break, non-MPRIS mute fallback & selective unmute, idle/lock/suspend clock-jump handling, midnight rollover, analytics, crash recovery, markup sanitization, single-instance locking, and AF_UNIX streaming.

---

## 📁 Project Structure

```text
omarchy-eyecare/
├── manifest.json                  # Omarchy plugin manifest (service + overlay + bar-widget)
├── preview.png                    # Marketplace preview (dashboard + animated break orb)
├── Service.qml                    # Stream bridge, IdleMonitor, watchdog, IPC
├── BarWidget.qml                  # Minimal bar glyph + countdown
├── Dashboard.qml                  # Side-anchored control panel
├── BreakOverlay.qml               # Blurred-wallpaper animated breathing orb
├── Theme.js / Format.js           # High-contrast theme tokens & helpers
├── components/                    # CapsuleSlider, ToggleTile, KeyCap, Charts…
├── tabs/                          # NowTab, StatsTab, MoreTab
├── i18n/en.json                   # Translations catalog
├── assets/                        # banner.svg & dashboard.png
├── backend/                       # Python daemon (SQLite WAL + non-blocking IPC)
│   ├── config.py                  # XDG paths, defaults, clamping, sanitization
│   ├── daemon.py                  # Main event loop & signal handling
│   ├── database.py                # Event-derived stats & crash recovery
│   ├── engine.py                  # Timer & state machine
│   ├── media.py                   # MPRIS + PipeWire/PulseAudio mute fallback
│   ├── notifier.py                # D-Bus notifications & audio cues
│   ├── server.py                  # Non-blocking AF_UNIX JSON-RPC & push stream server
│   └── system.py                  # Hyprland, logind sleep, & lock detection
├── cli/eyecare                    # Self-contained CLI & daemon launcher
├── tests/test_eyecare.py          # 24 automated unittest checks
└── docs/                          # Full guides (install, user, config, dev)
```

---

## 📚 Documentation

- 📖 [Installation Guide](docs/INSTALLATION.md)
- 🧭 [User Guide](docs/USER_GUIDE.md)
- ⚙️ [Configuration Guide](docs/CONFIGURATION.md)
- 🛠️ [Troubleshooting Guide](docs/TROUBLESHOOTING.md)
- 👨‍💻 [Development Guide](docs/DEVELOPMENT.md)

---

## 📄 License

Released under the [MIT License](LICENSE).

<div align="center">
  <br/>
  <sub>Built with care for <strong>Omarchy Linux</strong> · Hyprland · Quickshell</sub>
</div>
