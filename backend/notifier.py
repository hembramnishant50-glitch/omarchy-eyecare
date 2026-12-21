"""Safe Linux desktop notifications (D-Bus) and audio cues."""

from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path

from . import APP_NAME
from .config import sanitize_text

log = logging.getLogger("eyecare.notifier")

SOUND_FILES = {
    "warning": [
        "/usr/share/sounds/freedesktop/stereo/message.oga",
        "/usr/share/sounds/freedesktop/stereo/bell.oga",
    ],
    "break_start": [
        "/usr/share/sounds/freedesktop/stereo/dialog-information.oga",
        "/usr/share/sounds/freedesktop/stereo/bell.oga",
    ],
    "break_complete": [
        "/usr/share/sounds/freedesktop/stereo/complete.oga",
        "/usr/share/sounds/freedesktop/stereo/message-new-instant.oga",
    ],
}


def _escape_markup(text: str) -> str:
    """Escape XML/markup characters so notification daemons never interpret markup."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


class Notifier:
    """Sends desktop notifications via org.freedesktop.Notifications and plays sounds."""

    def __init__(self) -> None:
        self._bus: object | None = None
        self._dbus: object | None = None
        self._last_id: int = 0
        self._audio_player: str | None = shutil.which("pw-play") or shutil.which("paplay")

    def _get_iface(self):
        try:
            import dbus  # type: ignore[import-not-found]

            if self._bus is None:
                self._dbus = dbus
                self._bus = dbus.SessionBus()
            obj = self._bus.get_object(  # type: ignore[attr-defined]
                "org.freedesktop.Notifications",
                "/org/freedesktop/Notifications",
            )
            return dbus.Interface(obj, "org.freedesktop.Notifications")
        except Exception as exc:
            log.debug("Notification D-Bus interface unavailable: %s", exc)
            self._bus = None
            return None

    def notify(
        self,
        title: str,
        body: str,
        urgency: str = "normal",
        timeout_ms: int = 5000,
        replace: bool = False,
        transient: bool = True,
    ) -> bool:
        clean_title = sanitize_text(title, 120)
        clean_body = _escape_markup(sanitize_text(body, 300))
        urgency_byte = {"low": 0, "normal": 1, "critical": 2}.get(urgency, 1)

        iface = self._get_iface()
        if iface is not None and self._dbus is not None:
            try:
                dbus = self._dbus
                hints = {
                    "urgency": dbus.Byte(urgency_byte),  # type: ignore[attr-defined]
                    "transient": dbus.Boolean(transient),  # type: ignore[attr-defined]
                }
                replaces_id = dbus.UInt32(self._last_id if replace else 0)  # type: ignore[attr-defined]
                nid = iface.Notify(
                    APP_NAME,
                    replaces_id,
                    "",
                    clean_title,
                    clean_body,
                    dbus.Array([], signature="s"),  # type: ignore[attr-defined]
                    dbus.Dictionary(hints, signature="sv"),  # type: ignore[attr-defined]
                    dbus.Int32(timeout_ms),  # type: ignore[attr-defined]
                )
                self._last_id = int(nid)
                return True
            except Exception as exc:
                log.warning("D-Bus Notify failed: %s", exc)
                self._bus = None

        # Fallback: busctl typed call (no shell interpolation, never notify-send flags)
        if shutil.which("busctl"):
            try:
                cmd = [
                    "busctl", "--user", "--", "call",
                    "org.freedesktop.Notifications",
                    "/org/freedesktop/Notifications",
                    "org.freedesktop.Notifications",
                    "Notify", "susssasa{sv}i",
                    APP_NAME,
                    str(self._last_id if replace else 0),
                    "",
                    clean_title,
                    clean_body,
                    "0",
                    "2",
                    "urgency", "y", str(urgency_byte),
                    "transient", "b", "true" if transient else "false",
                    str(timeout_ms),
                ]
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3, check=False)
                if proc.returncode == 0:
                    return True
                log.warning("busctl Notify exited %d: %s", proc.returncode, proc.stderr.strip())
            except Exception as exc:
                log.warning("busctl Notify failed: %s", exc)
        return False

    def play_sound(self, kind: str) -> bool:
        if not self._audio_player:
            return False
        candidates = SOUND_FILES.get(kind, [])
        sound_path = next((p for p in candidates if Path(p).is_file()), None)
        if not sound_path:
            return False
        try:
            subprocess.Popen(
                [self._audio_player, sound_path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return True
        except Exception as exc:
            log.debug("Sound playback failed: %s", exc)
            return False
