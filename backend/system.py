"""Omarchy, Hyprland, session lock, idle, and suspend/resume integration."""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from typing import Any

log = logging.getLogger("eyecare.system")


def detect_environment() -> dict[str, Any]:
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "")
    session_type = os.environ.get("XDG_SESSION_TYPE", "")
    hypr_sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "")
    has_hyprctl = bool(shutil.which("hyprctl"))
    has_omarchy_shell = bool(shutil.which("omarchy-shell"))
    has_dbus = bool(os.environ.get("DBUS_SESSION_BUS_ADDRESS")) or os.path.exists(
        f"/run/user/{os.getuid()}/bus"
    )
    has_system_lock = bool(shutil.which("omarchy-system-lock"))
    hyprland_running = False
    hyprland_version = ""
    monitor_count = 0

    if has_hyprctl and hypr_sig:
        try:
            proc = subprocess.run(
                ["hyprctl", "version"],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            if proc.returncode == 0:
                hyprland_running = True
                first = proc.stdout.splitlines()[0] if proc.stdout else ""
                hyprland_version = first.strip()[:80]
        except Exception:
            pass
        try:
            mproc = subprocess.run(
                ["hyprctl", "monitors", "-j"],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            if mproc.returncode == 0:
                mons = json.loads(mproc.stdout or "[]")
                if isinstance(mons, list):
                    monitor_count = len([m for m in mons if not m.get("disabled")])
        except Exception:
            pass

    return {
        "desktop": desktop,
        "session_type": session_type,
        "is_wayland": session_type.lower() == "wayland",
        "is_omarchy": bool(os.environ.get("OMARCHY_PATH")) or os.path.isdir("/usr/share/omarchy"),
        "hyprland_running": hyprland_running,
        "hyprland_version": hyprland_version,
        "monitor_count": monitor_count,
        "has_omarchy_shell": has_omarchy_shell,
        "has_system_lock": has_system_lock,
        "has_dbus": has_dbus,
    }


def is_session_locked() -> bool:
    """Check whether the compositor/lock screen is genuinely locked."""
    # Prefer Omarchy's native lock service state
    if shutil.which("omarchy-shell"):
        try:
            proc = subprocess.run(
                ["omarchy-shell", "lock", "isLocked"],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            out = proc.stdout.strip().lower()
            if proc.returncode == 0 and out in ("true", "false"):
                return out == "true"
        except Exception:
            pass

    # Secondary check: Omarchy's Hyprland solitary LOCK blocker check
    if shutil.which("omarchy-hyprland-session-locked"):
        try:
            proc = subprocess.run(
                ["omarchy-hyprland-session-locked"],
                capture_output=True,
                timeout=1.5,
                check=False,
            )
            if proc.returncode == 0:
                return True
            if proc.returncode == 1:
                return False
        except Exception:
            pass

    return False


def trigger_system_lock() -> bool:
    """Invoke Omarchy's genuine WlSessionLock (with PAM/fingerprint)."""
    cmd = shutil.which("omarchy-system-lock")
    if not cmd:
        return False
    try:
        subprocess.Popen(
            [cmd],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True
    except Exception as exc:
        log.debug("Failed to trigger omarchy-system-lock: %s", exc)
        return False


def set_systemd_autostart(enabled: bool, unit_name: str = "omarchy-eyecare.service") -> bool:
    """Enable or disable the systemd user service autostart symlink."""
    if not shutil.which("systemctl"):
        return False
    action = "enable" if enabled else "disable"
    try:
        proc = subprocess.run(
            ["systemctl", "--user", action, unit_name],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return proc.returncode == 0
    except Exception as exc:
        log.debug("systemctl --user %s failed: %s", action, exc)
        return False


class LogindMonitor:
    """Listens to systemd-logind PrepareForSleep signal when GLib/D-Bus is active."""

    def __init__(self, on_sleep_change):
        self._on_sleep_change = on_sleep_change
        self._bus = None
        self._match = None

    def start(self) -> bool:
        try:
            import dbus  # type: ignore[import-not-found]
            from dbus.mainloop.glib import DBusGMainLoop  # type: ignore[import-not-found]

            DBusGMainLoop(set_as_default=True)
            self._bus = dbus.SystemBus()
            self._match = self._bus.add_signal_receiver(
                self._handle_sleep,
                signal_name="PrepareForSleep",
                dbus_interface="org.freedesktop.login1.Manager",
                bus_name="org.freedesktop.login1",
            )
            return True
        except Exception as exc:
            log.debug("PrepareForSleep listener unavailable: %s", exc)
            return False

    def _handle_sleep(self, sleeping: bool) -> None:
        try:
            self._on_sleep_change(bool(sleeping))
        except Exception as exc:
            log.debug("PrepareForSleep callback error: %s", exc)

    def stop(self) -> None:
        if self._match is not None:
            try:
                self._match.remove()
            except Exception:
                pass
            self._match = None
