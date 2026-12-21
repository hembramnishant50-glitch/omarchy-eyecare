"""MPRIS/D-Bus media control + optional PipeWire/PulseAudio mute fallback.

Supports browsers (Firefox, Chrome, Chromium, Brave, Zen), Spotify, VLC, MPV,
AyuGram, and any other MPRIS-compatible app. For apps/tabs that play audio
without exposing MPRIS, an optional `pactl` fallback temporarily mutes only
those active sink-inputs during a break and unmutes strictly the ones EyeCare
muted when the break finishes.
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import time
from typing import Any, Protocol

from .config import sanitize_text

log = logging.getLogger("eyecare.media")

MPRIS_PREFIX = "org.mpris.MediaPlayer2."
MPRIS_PATH = "/org/mpris/MediaPlayer2"
PLAYER_IFACE = "org.mpris.MediaPlayer2.Player"
PROPS_IFACE = "org.freedesktop.DBus.Properties"

# Never mute notification/shell sound effects
EXCLUDED_STREAM_APPS = {
    "quickshell",
    "omarchy-shell",
    "pw-play",
    "paplay",
    "canberra-gtk-play",
    "speech-dispatcher",
}


class MprisBackend(Protocol):
    def list_players(self) -> list[str]: ...
    def get_playback_status(self, bus_name: str) -> str | None: ...
    def get_identity(self, bus_name: str) -> str: ...
    def pause(self, bus_name: str) -> bool: ...
    def play(self, bus_name: str) -> bool: ...


class DbusMprisBackend:
    """Real MPRIS backend using dbus-python over the user session bus."""

    def __init__(self) -> None:
        self._dbus: Any = None
        self._bus: Any = None

    def _connect(self) -> Any | None:
        if self._bus is not None:
            return self._bus
        try:
            import dbus  # type: ignore[import-not-found]

            self._dbus = dbus
            self._bus = dbus.SessionBus()
            return self._bus
        except Exception as exc:
            log.debug("MPRIS session bus unavailable: %s", exc)
            return None

    def list_players(self) -> list[str]:
        bus = self._connect()
        if bus is None:
            return []
        try:
            names = bus.list_names()
            return sorted(str(n) for n in names if str(n).startswith(MPRIS_PREFIX))
        except Exception as exc:
            log.debug("Failed to list MPRIS players: %s", exc)
            self._bus = None
            return []

    def get_playback_status(self, bus_name: str) -> str | None:
        bus = self._connect()
        if bus is None or not bus_name.startswith(MPRIS_PREFIX):
            return None
        try:
            obj = bus.get_object(bus_name, MPRIS_PATH)
            props = self._dbus.Interface(obj, PROPS_IFACE)
            return str(props.Get(PLAYER_IFACE, "PlaybackStatus"))
        except Exception:
            return None

    def get_identity(self, bus_name: str) -> str:
        bus = self._connect()
        if bus is None or not bus_name.startswith(MPRIS_PREFIX):
            return sanitize_text(bus_name.removeprefix(MPRIS_PREFIX), 64)
        try:
            obj = bus.get_object(bus_name, MPRIS_PATH)
            props = self._dbus.Interface(obj, PROPS_IFACE)
            ident = str(props.Get("org.mpris.MediaPlayer2", "Identity"))
            if ident:
                return sanitize_text(ident, 64)
        except Exception:
            pass
        return sanitize_text(bus_name.removeprefix(MPRIS_PREFIX), 64)

    def pause(self, bus_name: str) -> bool:
        bus = self._connect()
        if bus is None or not bus_name.startswith(MPRIS_PREFIX):
            return False
        try:
            obj = bus.get_object(bus_name, MPRIS_PATH)
            iface = self._dbus.Interface(obj, PLAYER_IFACE)
            iface.Pause()
            return True
        except Exception as exc:
            log.debug("Failed to pause %s: %s", bus_name, exc)
            return False

    def play(self, bus_name: str) -> bool:
        bus = self._connect()
        if bus is None or not bus_name.startswith(MPRIS_PREFIX):
            return False
        try:
            obj = bus.get_object(bus_name, MPRIS_PATH)
            iface = self._dbus.Interface(obj, PLAYER_IFACE)
            iface.Play()
            return True
        except Exception as exc:
            log.debug("Failed to resume %s: %s", bus_name, exc)
            return False


class AudioMuteBackend(Protocol):
    def list_streams(self) -> list[dict[str, Any]]: ...
    def set_mute(self, stream_id: str, muted: bool) -> bool: ...


class PactlMuteBackend:
    """PipeWire/PulseAudio sink-input mute backend via `pactl` (argv only)."""

    def __init__(self) -> None:
        self._pactl = shutil.which("pactl")

    def list_streams(self) -> list[dict[str, Any]]:
        if not self._pactl:
            return []
        try:
            proc = subprocess.run(
                [self._pactl, "list", "sink-inputs"],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            if proc.returncode != 0:
                return []
        except Exception as exc:
            log.debug("pactl list sink-inputs failed: %s", exc)
            return []

        streams: list[dict[str, Any]] = []
        current: dict[str, Any] | None = None
        for raw in proc.stdout.splitlines():
            m = re.match(r"^Sink Input #(\d+)", raw)
            if m:
                if current is not None:
                    streams.append(current)
                current = {"id": m.group(1), "name": "", "muted": False, "corked": False}
                continue
            if current is None:
                continue
            s = raw.strip()
            if s.startswith("Mute:"):
                current["muted"] = s.split(":", 1)[1].strip().lower() == "yes"
            elif s.startswith("Corked:"):
                current["corked"] = s.split(":", 1)[1].strip().lower() == "yes"
            elif s.startswith("application.name ="):
                val = s.split("=", 1)[1].strip().strip('"')
                current["name"] = sanitize_text(val, 64)
            elif not current["name"] and s.startswith("media.name ="):
                val = s.split("=", 1)[1].strip().strip('"')
                current["name"] = sanitize_text(val, 64)
        if current is not None:
            streams.append(current)
        return streams

    def set_mute(self, stream_id: str, muted: bool) -> bool:
        if not self._pactl or not str(stream_id).isdigit():
            return False
        try:
            proc = subprocess.run(
                [self._pactl, "set-sink-input-mute", str(stream_id), "1" if muted else "0"],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            return proc.returncode == 0
        except Exception as exc:
            log.debug("pactl set-sink-input-mute failed: %s", exc)
            return False


class MediaController:
    """Tracks media paused/muted by EyeCare and restores only valid sessions."""

    def __init__(
        self,
        backend: MprisBackend | None = None,
        mute_backend: AudioMuteBackend | None = None,
        mono_fn=None,
        sleep_fn=None,
        verify_timeout: float = 0.45,
        grace_seconds: float = 2.0,
    ):
        self.backend: MprisBackend = backend or DbusMprisBackend()
        self.mute_backend: AudioMuteBackend = mute_backend or PactlMuteBackend()
        self._mono = mono_fn or time.monotonic
        self._sleep = sleep_fn or time.sleep
        self._verify_timeout = verify_timeout
        self._grace_seconds = grace_seconds
        self._paused_by_us: dict[str, str] = {}
        self._muted_by_us: dict[str, str] = {}
        self._user_modified: set[str] = set()
        self._break_active = False
        self._pause_grace_until: float = 0.0

    @property
    def paused_players(self) -> list[dict[str, str]]:
        out = [
            {"bus_name": sanitize_text(b, 128), "identity": sanitize_text(i, 64), "kind": "mpris"}
            for b, i in sorted(self._paused_by_us.items())
            if b not in self._user_modified
        ]
        for sid, name in sorted(self._muted_by_us.items()):
            out.append({"bus_name": f"stream:{sid}", "identity": sanitize_text(name, 64), "kind": "mute"})
        return out

    def list_status(self) -> list[dict[str, str]]:
        result: list[dict[str, str]] = []
        for name in self.backend.list_players():
            status = self.backend.get_playback_status(name) or "Unknown"
            result.append(
                {
                    "bus_name": sanitize_text(name, 128),
                    "identity": self.backend.get_identity(name),
                    "status": sanitize_text(status, 32),
                    "kind": "mpris",
                }
            )
        return result

    def toggle_player(self, bus_name: str) -> dict[str, Any]:
        """Pause or play a specific MPRIS player by bus name."""
        if not bus_name or not bus_name.startswith(MPRIS_PREFIX):
            return {"ok": False, "error": "invalid player bus name"}
        status = self.backend.get_playback_status(bus_name)
        if status == "Playing":
            ok = self.backend.pause(bus_name)
            return {"ok": ok, "bus_name": bus_name, "action": "pause"}
        ok = self.backend.play(bus_name)
        return {"ok": ok, "bus_name": bus_name, "action": "play"}

    def pause_active(self, mute_fallback: bool = False) -> list[str]:
        """Pause all currently Playing MPRIS players (+ optional non-MPRIS mute fallback)."""
        self._paused_by_us.clear()
        self._muted_by_us.clear()
        self._user_modified.clear()
        self._break_active = True
        self._pause_grace_until = self._mono() + self._grace_seconds
        paused_identities: list[str] = []
        mpris_lower: set[str] = set()

        for name in self.backend.list_players():
            ident = self.backend.get_identity(name)
            mpris_lower.add(ident.lower())
            status = self.backend.get_playback_status(name)
            if status != "Playing":
                continue
            if not self.backend.pause(name):
                continue

            deadline = self._mono() + self._verify_timeout
            after = self.backend.get_playback_status(name)
            while after == "Playing" and self._mono() < deadline:
                self._sleep(0.05)
                after = self.backend.get_playback_status(name)

            if after in ("Paused", "Playing", "Stopped", None):
                self._paused_by_us[name] = ident
                paused_identities.append(ident)
                log.info("Paused media player: %s (%s) [after=%s]", ident, name, after)

        if mute_fallback:
            for stream in self.mute_backend.list_streams():
                if stream.get("muted") or stream.get("corked"):
                    continue
                sname = sanitize_text(stream.get("name") or "Audio", 64)
                low = sname.lower()
                if any(ex in low for ex in EXCLUDED_STREAM_APPS):
                    continue
                # Skip streams belonging to a player we already paused via MPRIS
                if any((ml and (ml in low or low in ml)) for ml in mpris_lower if ml):
                    continue
                sid = str(stream.get("id", ""))
                if sid and self.mute_backend.set_mute(sid, True):
                    self._muted_by_us[sid] = sname
                    paused_identities.append(f"{sname} (muted)")
                    log.info("Muted non-MPRIS audio stream: %s (#%s)", sname, sid)

        return paused_identities

    def observe_during_break(self) -> None:
        """Detect if user manually resumed or stopped a player we paused."""
        if not self._break_active or not self._paused_by_us:
            return
        in_grace = self._mono() < self._pause_grace_until
        for name in list(self._paused_by_us.keys()):
            if name in self._user_modified:
                continue
            status = self.backend.get_playback_status(name)
            if status is None:
                self._user_modified.add(name)
            elif status == "Stopped":
                self._user_modified.add(name)
                log.info("User stopped playback on %s; will not auto-resume", name)
            elif status == "Playing" and not in_grace:
                self._user_modified.add(name)
                log.info("User changed playback on %s to %s; will not auto-resume", name, status)

    def unmute_streams(self) -> list[str]:
        """Unmute only PipeWire/PulseAudio streams that EyeCare muted."""
        unmuted: list[str] = []
        for sid, name in list(self._muted_by_us.items()):
            if self.mute_backend.set_mute(sid, False):
                unmuted.append(name)
                log.info("Unmuted audio stream: %s (#%s)", name, sid)
        self._muted_by_us.clear()
        return unmuted

    def resume_paused(self, resume_mpris: bool = True) -> list[str]:
        """Resume MPRIS players EyeCare paused (when enabled) and always unmute streams."""
        resumed: list[str] = []
        if resume_mpris:
            self.observe_during_break()
            for name, identity in list(self._paused_by_us.items()):
                if name in self._user_modified:
                    continue
                status = self.backend.get_playback_status(name)
                if status != "Paused":
                    continue
                if self.backend.play(name):
                    resumed.append(identity)
                    log.info("Resumed media player: %s (%s)", identity, name)
        resumed.extend(self.unmute_streams())
        self._paused_by_us.clear()
        self._user_modified.clear()
        self._break_active = False
        return resumed

    def clear(self) -> None:
        self.unmute_streams()
        self._paused_by_us.clear()
        self._user_modified.clear()
        self._break_active = False
