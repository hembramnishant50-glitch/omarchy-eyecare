"""MPRIS/D-Bus media control + optional PipeWire/PulseAudio mute fallback.

Supports browsers (Firefox, Chrome, Chromium, Brave, Zen), Spotify, VLC, MPV,
AyuGram, and any other MPRIS-compatible app. For apps/tabs that play audio
without exposing MPRIS, an optional `pactl` fallback temporarily mutes only
those active sink-inputs during a break and unmutes strictly the ones EyeCare
muted when the break finishes.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Protocol

from .config import atomic_write_json, sanitize_text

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

GENERIC_STREAM_NAMES = {"audio", "playback", "playback stream", "output"}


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
        env = dict(os.environ)
        env["LC_ALL"] = "C"
        env["LANG"] = "C"
        try:
            proc = subprocess.run(
                [self._pactl, "list", "sink-inputs"],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
                env=env,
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
                current = {
                    "id": m.group(1),
                    "name": "",
                    "app_name": "",
                    "restore_id": "",
                    "binary": "",
                    "muted": False,
                    "corked": False,
                }
                continue
            if current is None:
                continue
            s = raw.strip()
            if s.startswith("Mute:"):
                current["muted"] = s.split(":", 1)[1].strip().lower() == "yes"
            elif s.startswith("Corked:"):
                current["corked"] = s.split(":", 1)[1].strip().lower() == "yes"
            elif s.startswith("application.name ="):
                val = sanitize_text(s.split("=", 1)[1].strip().strip('"'), 64)
                current["app_name"] = val
                current["name"] = val
            elif not current["name"] and s.startswith("media.name ="):
                val = sanitize_text(s.split("=", 1)[1].strip().strip('"'), 64)
                current["name"] = val
            elif s.startswith("module-stream-restore.id ="):
                val = sanitize_text(s.split("=", 1)[1].strip().strip('"'), 160)
                current["restore_id"] = val
            elif s.startswith("application.process.binary ="):
                val = sanitize_text(s.split("=", 1)[1].strip().strip('"'), 64)
                current["binary"] = val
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


def _stream_identity_matches(stream: dict[str, Any], rec: dict[str, Any], *, strict_name: bool = True) -> bool:
    """Return True if a live sink-input matches a saved muted-stream record."""
    s_rid = str(stream.get("restore_id") or "").strip().lower()
    r_rid = str(rec.get("restore_id") or "").strip().lower()
    if s_rid and r_rid:
        return s_rid == r_rid

    s_name = str(stream.get("app_name") or stream.get("name") or "").strip().lower()
    r_name = str(rec.get("app_name") or rec.get("name") or "").strip().lower()
    if s_name and r_name:
        if strict_name and r_name in GENERIC_STREAM_NAMES:
            return False
        if len(r_name) >= 3 and s_name == r_name:
            return True

    s_bin = str(stream.get("binary") or "").strip().lower()
    r_bin = str(rec.get("binary") or "").strip().lower()
    if s_bin and r_bin and not r_rid:
        return s_bin == r_bin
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
        muted_state_file: Path | None = None,
    ):
        self.backend: MprisBackend = backend or DbusMprisBackend()
        self.mute_backend: AudioMuteBackend = mute_backend or PactlMuteBackend()
        self._mono = mono_fn or time.monotonic
        self._sleep = sleep_fn or time.sleep
        self._verify_timeout = verify_timeout
        self._grace_seconds = grace_seconds
        self._muted_state_file: Path | None = Path(muted_state_file) if muted_state_file else None
        self._paused_by_us: dict[str, str] = {}
        self._muted_by_us: list[dict[str, Any]] = []
        self._pending_unmute: list[dict[str, Any]] = []
        self._user_modified: set[str] = set()
        self._break_active = False
        self._pause_grace_until: float = 0.0
        self._load_muted_state()

    def _load_muted_state(self) -> None:
        if not self._muted_state_file or not self._muted_state_file.is_file():
            return
        try:
            raw = json.loads(self._muted_state_file.read_text(encoding="utf-8"))
            items = raw.get("muted_streams", []) if isinstance(raw, dict) else raw
            if not isinstance(items, list):
                return
            loaded: list[dict[str, Any]] = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                sid = str(item.get("id") or "").strip()
                name = sanitize_text(item.get("name") or "", 64)
                rid = sanitize_text(item.get("restore_id") or "", 160)
                if sid or rid or name:
                    loaded.append(
                        {
                            "id": sid,
                            "name": name or "Audio",
                            "app_name": sanitize_text(item.get("app_name") or "", 64),
                            "restore_id": rid,
                            "binary": sanitize_text(item.get("binary") or "", 64),
                            "muted_at": float(item.get("muted_at") or 0.0),
                        }
                    )
            self._pending_unmute = loaded
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
            log.debug("Failed to load muted stream state: %s", exc)

    def _save_muted_state(self) -> None:
        if not self._muted_state_file:
            return
        combined = self._dedupe_records(self._muted_by_us + self._pending_unmute)
        if not combined:
            try:
                if self._muted_state_file.exists():
                    self._muted_state_file.unlink()
            except OSError:
                pass
            return
        try:
            atomic_write_json(self._muted_state_file, {"muted_streams": combined}, mode=0o600)
        except OSError as exc:
            log.debug("Failed to persist muted stream state: %s", exc)

    @staticmethod
    def _record_key(rec: dict[str, Any]) -> tuple[str, str, str]:
        return (
            str(rec.get("id") or ""),
            str(rec.get("restore_id") or "").lower(),
            str(rec.get("app_name") or rec.get("name") or "").lower(),
        )

    def _dedupe_records(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen: set[tuple[str, str, str]] = set()
        out: list[dict[str, Any]] = []
        for rec in records:
            key = self._record_key(rec)
            if key in seen:
                continue
            seen.add(key)
            out.append(rec)
        return out

    @property
    def has_pending_unmute(self) -> bool:
        return bool(self._pending_unmute)

    @property
    def paused_players(self) -> list[dict[str, str]]:
        out = [
            {"bus_name": sanitize_text(b, 128), "identity": sanitize_text(i, 64), "kind": "mpris"}
            for b, i in sorted(self._paused_by_us.items())
            if b not in self._user_modified
        ]
        for rec in sorted(self._muted_by_us, key=lambda r: str(r.get("id") or "")):
            out.append(
                {
                    "bus_name": f"stream:{rec.get('id', '')}",
                    "identity": sanitize_text(rec.get("name") or "Audio", 64),
                    "kind": "mute",
                }
            )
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
        # Keep any already-muted records so repeated calls never leak muted streams.
        self._paused_by_us.clear()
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
            tracked_ids = {str(r.get("id") or "") for r in self._muted_by_us}
            for stream in self.mute_backend.list_streams():
                if stream.get("muted") or stream.get("corked"):
                    continue
                sid = str(stream.get("id", ""))
                if not sid or sid in tracked_ids:
                    continue
                sname = sanitize_text(stream.get("name") or "Audio", 64)
                low = sname.lower()
                if any(ex in low for ex in EXCLUDED_STREAM_APPS):
                    continue
                # Skip streams belonging to a player already exposed via MPRIS
                if any(
                    (ml == low) or (len(ml) >= 3 and len(low) >= 3 and (ml in low or low in ml))
                    for ml in mpris_lower
                    if ml
                ):
                    continue
                if self.mute_backend.set_mute(sid, True):
                    rec = {
                        "id": sid,
                        "name": sname,
                        "app_name": sanitize_text(stream.get("app_name") or "", 64),
                        "restore_id": sanitize_text(stream.get("restore_id") or "", 160),
                        "binary": sanitize_text(stream.get("binary") or "", 64),
                        "muted_at": time.time(),
                    }
                    self._muted_by_us.append(rec)
                    tracked_ids.add(sid)
                    self._save_muted_state()
                    log.info("Muted non-MPRIS audio stream: %s (#%s)", sname, sid)

        for rec in self._muted_by_us:
            label = f"{sanitize_text(rec.get('name') or 'Audio', 64)} (muted)"
            if label not in paused_identities:
                paused_identities.append(label)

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

    def _restore_records(self, records: list[dict[str, Any]], *, is_recovery: bool = False) -> tuple[list[str], list[dict[str, Any]]]:
        """Restore muted streams by exact ID+identity first, else by app/restore_id."""
        if not records:
            return [], []
        live_streams = self.mute_backend.list_streams()
        by_id = {str(s.get("id") or ""): s for s in live_streams if s.get("id") is not None}

        unmuted: list[str] = []
        still_pending: list[dict[str, Any]] = []

        for rec in self._dedupe_records(records):
            sid = str(rec.get("id") or "")
            name = sanitize_text(rec.get("name") or "Audio", 64)
            exact = by_id.get(sid) if sid else None

            # 1) Active session exact ID match (only if identity matches so reused IDs are safe)
            if not is_recovery and exact is not None and _stream_identity_matches(exact, rec, strict_name=False):
                if self.mute_backend.set_mute(sid, False):
                    unmuted.append(name)
                    log.info("Unmuted audio stream: %s (#%s)", name, sid)
                else:
                    still_pending.append(rec)
                continue

            # 2) Recovery or changed/missing stream ID: match by restore_id / app name
            matches = [s for s in live_streams if _stream_identity_matches(s, rec, strict_name=True)]
            if matches:
                muted_matches = [s for s in matches if s.get("muted")]
                if not muted_matches:
                    # Stream is already unmuted; drop record so we never fight the user later.
                    continue
                all_ok = True
                for s in muted_matches:
                    msid = str(s.get("id") or "")
                    if msid and self.mute_backend.set_mute(msid, False):
                        unmuted.append(name)
                        log.info("Unmuted audio stream (recovered): %s (#%s)", name, msid)
                    else:
                        all_ok = False
                if not all_ok:
                    still_pending.append(rec)
                continue

            # 3) Stream is not currently open (e.g. app closed or reboot mid-break):
            # keep persisted so WirePlumber's saved mute is cleared when the app reopens.
            still_pending.append(rec)

        return unmuted, still_pending

    def unmute_streams(self) -> list[str]:
        """Unmute only PipeWire/PulseAudio streams that EyeCare muted."""
        to_restore = list(self._muted_by_us)
        self._muted_by_us.clear()
        if not to_restore and not self._pending_unmute:
            return []
        unmuted_active, pending_active = self._restore_records(to_restore, is_recovery=False)
        unmuted_rec, pending_rec = self._restore_records(self._pending_unmute, is_recovery=True)
        self._pending_unmute = self._dedupe_records(pending_active + pending_rec)
        self._save_muted_state()
        return unmuted_active + unmuted_rec

    def recover_muted_streams(self) -> list[str]:
        """Unmute any persisted EyeCare-muted streams left behind by a crash or closed app."""
        if not self._pending_unmute:
            return []
        unmuted, still_pending = self._restore_records(self._pending_unmute, is_recovery=True)
        self._pending_unmute = self._dedupe_records(still_pending)
        self._save_muted_state()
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
