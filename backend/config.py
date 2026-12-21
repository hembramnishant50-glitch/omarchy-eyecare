"""XDG paths, default configuration, validation, and safe text helpers."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Allowed preset/custom bounds
MIN_WORK_SECONDS = 60          # 1 minute (keeps timers sane)
MAX_WORK_SECONDS = 4 * 3600    # 4 hours
MIN_BREAK_SECONDS = 5          # 5 seconds
MAX_BREAK_SECONDS = 30 * 60    # 30 minutes
MIN_WARNING_SECONDS = 0
MAX_WARNING_SECONDS = 15 * 60
MIN_IDLE_SECONDS = 15
MAX_IDLE_SECONDS = 3600
MIN_DAILY_GOAL = 1
MAX_DAILY_GOAL = 100
MIN_POSTPONE_SECONDS = 30
MAX_POSTPONE_SECONDS = 15 * 60

VALID_BREAK_MODES = ("strict", "flexible", "reminder")
VALID_THEMES = ("omarchy", "midnight", "paper", "dark", "light")
VALID_IDLE_BEHAVIORS = ("pause", "continue")

TIME_RE = re.compile(r"^([01][0-9]|2[0-3]):([0-5][0-9])$")
CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

DEFAULT_SETTINGS: dict[str, Any] = {
    "work_duration": 20 * 60,        # 20 minutes
    "break_duration": 20,            # 20 seconds
    "break_mode": "strict",          # strict | flexible | reminder
    "warning_seconds": 60,           # 1 minute warning before break
    "pre_warning_seconds": 300,      # 5 minute warning before break (0 to disable)
    "auto_lock": True,               # show full-screen break overlay
    "overlay_opacity": 84,           # 20..100 (% opacity of break overlay backdrop)
    "use_system_lock": False,        # optionally invoke omarchy-system-lock (real WlSessionLock)
    "auto_pause_media": True,        # MPRIS pause/resume
    "auto_resume_media": True,       # resume paused media after break ends
    "media_mute_fallback": True,     # mute non-MPRIS audio streams (e.g. some browser tabs) via PipeWire/PulseAudio
    "notifications_enabled": True,   # desktop notifications
    "sound_enabled": True,           # subtle sound cue via pw-play/paplay
    "idle_detection": True,          # listen to idle/lock/suspend
    "idle_timeout_seconds": 120,     # mark user idle after 2 min of inactivity
    "idle_behavior": "pause",        # pause | continue
    "continue_when_idle": False,     # mirrored convenience flag kept in sync with idle_behavior
    "startup_enabled": True,         # systemd user service autostart
    "daily_goal": 15,                # daily completed breaks goal
    "schedule_enabled": False,       # restrict monitoring to daily schedule
    "schedule_start": "09:00",
    "schedule_end": "18:00",
    "postpone_seconds": 180,         # 3 minutes in flexible mode
    "theme": "omarchy",              # omarchy | midnight | paper
}

WORK_PRESETS = [600, 900, 1200, 1500, 1800, 2700, 3600]
BREAK_PRESETS = [10, 15, 20, 30, 45, 60]


@dataclass(frozen=True)
class AppPaths:
    config_dir: Path
    data_dir: Path
    runtime_dir: Path
    config_file: Path
    db_file: Path
    socket_file: Path
    lock_file: Path
    state_file: Path
    log_file: Path


def get_paths(
    config_home: Path | None = None,
    data_home: Path | None = None,
    runtime_dir: Path | None = None,
) -> AppPaths:
    xdg_config = Path(config_home or os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    xdg_data = Path(data_home or os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
    env_runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime_dir is not None:
        xdg_runtime = Path(runtime_dir)
    elif env_runtime and os.path.isdir(env_runtime):
        xdg_runtime = Path(env_runtime)
    else:
        xdg_runtime = Path(f"/tmp/omarchy-eyecare-{os.getuid()}")

    cdir = xdg_config / "omarchy-eyecare"
    ddir = xdg_data / "omarchy-eyecare"
    return AppPaths(
        config_dir=cdir,
        data_dir=ddir,
        runtime_dir=xdg_runtime,
        config_file=cdir / "config.json",
        db_file=ddir / "eyecare.db",
        socket_file=xdg_runtime / "omarchy-eyecare.sock",
        lock_file=xdg_runtime / "omarchy-eyecare.lock",
        state_file=xdg_runtime / "omarchy-eyecare-state.json",
        log_file=ddir / "eyecare.log",
    )


def ensure_dirs(paths: AppPaths) -> None:
    paths.config_dir.mkdir(parents=True, exist_ok=True)
    paths.data_dir.mkdir(parents=True, exist_ok=True)
    paths.runtime_dir.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(paths.runtime_dir, 0o700)
    except OSError:
        pass


def sanitize_text(value: Any, max_len: int = 200) -> str:
    """Strip control characters and bound length for untrusted strings."""
    if value is None:
        return ""
    text = str(value)
    text = CTRL_RE.sub("", text)
    if len(text) > max_len:
        text = text[:max_len]
    return text


def _as_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("true", "1", "yes", "on"):
            return True
        if low in ("false", "0", "no", "off"):
            return False
    return default


def _as_int(value: Any, default: int, lo: int, hi: int) -> int:
    try:
        if isinstance(value, bool):
            return default
        num = int(round(float(value)))
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, num))


def _as_hhmm(value: Any, default: str) -> str:
    if isinstance(value, str) and TIME_RE.match(value.strip()):
        return value.strip()
    return default


def validate_settings(raw: dict[str, Any] | None, base: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return a clean, clamped settings dictionary merged on top of base/defaults."""
    result = dict(DEFAULT_SETTINGS)
    if base:
        result.update(base)
    if not isinstance(raw, dict):
        return result

    if "work_duration" in raw:
        result["work_duration"] = _as_int(
            raw["work_duration"], result["work_duration"], MIN_WORK_SECONDS, MAX_WORK_SECONDS
        )
    if "break_duration" in raw:
        result["break_duration"] = _as_int(
            raw["break_duration"], result["break_duration"], MIN_BREAK_SECONDS, MAX_BREAK_SECONDS
        )
    if "break_mode" in raw:
        mode = str(raw["break_mode"]).strip().lower()
        if mode in VALID_BREAK_MODES:
            result["break_mode"] = mode
    if "warning_seconds" in raw:
        result["warning_seconds"] = _as_int(
            raw["warning_seconds"], result["warning_seconds"], MIN_WARNING_SECONDS, MAX_WARNING_SECONDS
        )
    if "pre_warning_seconds" in raw:
        result["pre_warning_seconds"] = _as_int(
            raw["pre_warning_seconds"], result["pre_warning_seconds"], 0, MAX_WORK_SECONDS
        )
    for bkey in (
        "auto_lock",
        "use_system_lock",
        "auto_pause_media",
        "auto_resume_media",
        "media_mute_fallback",
        "notifications_enabled",
        "sound_enabled",
        "idle_detection",
        "startup_enabled",
        "schedule_enabled",
    ):
        if bkey in raw:
            result[bkey] = _as_bool(raw[bkey], result[bkey])

    if "idle_timeout_seconds" in raw:
        result["idle_timeout_seconds"] = _as_int(
            raw["idle_timeout_seconds"], result["idle_timeout_seconds"], MIN_IDLE_SECONDS, MAX_IDLE_SECONDS
        )

    # Keep continue_when_idle and idle_behavior strictly synchronized
    if "continue_when_idle" in raw and "idle_behavior" not in raw:
        cont = _as_bool(raw["continue_when_idle"], result["continue_when_idle"])
        result["continue_when_idle"] = cont
        result["idle_behavior"] = "continue" if cont else "pause"
    elif "idle_behavior" in raw:
        beh = str(raw["idle_behavior"]).strip().lower()
        if beh in VALID_IDLE_BEHAVIORS:
            result["idle_behavior"] = beh
            result["continue_when_idle"] = beh == "continue"
    else:
        result["continue_when_idle"] = result["idle_behavior"] == "continue"

    if "daily_goal" in raw:
        result["daily_goal"] = _as_int(raw["daily_goal"], result["daily_goal"], MIN_DAILY_GOAL, MAX_DAILY_GOAL)
    if "overlay_opacity" in raw:
        result["overlay_opacity"] = _as_int(raw["overlay_opacity"], result["overlay_opacity"], 20, 100)
    if "schedule_start" in raw:
        result["schedule_start"] = _as_hhmm(raw["schedule_start"], result["schedule_start"])
    if "schedule_end" in raw:
        result["schedule_end"] = _as_hhmm(raw["schedule_end"], result["schedule_end"])
    if "postpone_seconds" in raw:
        result["postpone_seconds"] = _as_int(
            raw["postpone_seconds"], result["postpone_seconds"], MIN_POSTPONE_SECONDS, MAX_POSTPONE_SECONDS
        )
    if "theme" in raw:
        theme = str(raw["theme"]).strip().lower()
        if theme in VALID_THEMES:
            result["theme"] = theme

    # Ensure warning lead time doesn't exceed work duration
    if result["warning_seconds"] >= result["work_duration"]:
        result["warning_seconds"] = max(0, min(60, result["work_duration"] // 4))
    if result["pre_warning_seconds"] >= result["work_duration"]:
        result["pre_warning_seconds"] = 0

    return result


def atomic_write_json(path: Path, data: dict[str, Any], mode: int = 0o600) -> None:
    """Write JSON atomically via temp file + rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def load_config_file(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return dict(DEFAULT_SETTINGS)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return validate_settings(raw)
    except (OSError, json.JSONDecodeError, TypeError):
        return dict(DEFAULT_SETTINGS)
