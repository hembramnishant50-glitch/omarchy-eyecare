"""Core 20-20-20 EyeCare timer and state-machine engine."""

from __future__ import annotations

import logging
import threading
import time
from datetime import date, datetime, timedelta
from typing import Any, Callable

from .config import AppPaths, atomic_write_json, sanitize_text, validate_settings
from .database import EyeCareDatabase
from .media import MediaController
from .notifier import Notifier
from .system import detect_environment, is_session_locked, set_systemd_autostart, trigger_system_lock

log = logging.getLogger("eyecare.engine")


def _hhmm_to_minutes(value: str) -> int:
    try:
        h, m = value.split(":", 1)
        return int(h) * 60 + int(m)
    except Exception:
        return 0


def is_within_schedule(now: datetime, start_hhmm: str, end_hhmm: str) -> bool:
    """Return True if `now` falls inside [start_hhmm, end_hhmm), supporting overnight ranges."""
    cur = now.hour * 60 + now.minute
    start = _hhmm_to_minutes(start_hhmm)
    end = _hhmm_to_minutes(end_hhmm)
    if start == end:
        return True
    if start < end:
        return start <= cur < end
    # Overnight window (e.g. 22:00 - 06:00)
    return cur >= start or cur < end


class EyeCareEngine:
    """State machine managing work countdowns, breaks, media, idle, and stats.

    All clocks are injected (`now_fn`, `mono_fn`) so tests can run fast and
    deterministically across midnight, suspend/resume, and long work sessions.
    """

    def __init__(
        self,
        paths: AppPaths,
        db: EyeCareDatabase,
        media: MediaController | None = None,
        notifier: Notifier | None = None,
        now_fn: Callable[[], datetime] | None = None,
        mono_fn: Callable[[], float] | None = None,
        lock_check_fn: Callable[[], bool] | None = None,
        system_lock_fn: Callable[[], bool] | None = None,
        autostart_fn: Callable[[bool], bool] | None = None,
    ):
        self.paths = paths
        self.db = db
        self.media = media or MediaController(muted_state_file=paths.data_dir / "muted_streams.json")
        self.notifier = notifier or Notifier()
        self._now = now_fn or (lambda: datetime.now().astimezone())
        self._mono = mono_fn or time.monotonic
        self._lock_check = lock_check_fn or is_session_locked
        self._system_lock = system_lock_fn or trigger_system_lock
        self._autostart = autostart_fn or set_systemd_autostart
        self._lock = threading.RLock()
        self._listeners: list[Callable[[dict[str, Any]], None]] = []

        self.env = detect_environment()
        self.settings: dict[str, Any] = self.db.load_settings()
        atomic_write_json(self.paths.config_file, self.settings)

        # Recover any sessions left 'active' from a prior crash
        recovered = self.db.close_stale_sessions(self._now())
        if recovered:
            log.info("Recovered %d stale active session(s) on startup", recovered)

        # Recover any non-MPRIS audio streams left muted from a prior crash/reboot
        recovered_audio = self.media.recover_muted_streams()
        if recovered_audio:
            log.info("Recovered %d muted audio stream(s) on startup: %s", len(recovered_audio), ", ".join(recovered_audio))

        # Runtime state
        now = self._now()
        mono = self._mono()
        self._started_at: datetime = now
        self._last_mono: float = mono
        self._last_wall: datetime = now
        self._current_day: date = now.date()

        # Phase: working | warning | break | reminder | paused | idle | locked | sleeping | outside_schedule
        self.phase: str = "working"
        self.manual_paused: bool = False
        self.is_idle: bool = False
        self.is_locked: bool = False
        self.is_sleeping: bool = False

        self.work_remaining: float = float(self.settings["work_duration"])
        self.break_remaining: float = 0.0
        self.break_total: float = float(self.settings["break_duration"])
        self.break_type: str = "scheduled"
        self.break_started_at: datetime | None = None
        self.break_base_total: float = float(self.settings["break_duration"])
        self.break_complete_banner_until: float = 0.0
        self.last_completed_message: str = ""
        self.paused_media_names: list[str] = []

        self._pre_warning_sent: bool = False
        self._warning_sent: bool = False
        self._active_work_session_id: int | None = None
        self._active_work_session_started: datetime | None = None
        self._active_work_session_seconds: float = 0.0
        self._last_flushed_work_seconds: float = 0.0
        self._cached_flushed_work_seconds: float = 0.0
        self._last_db_flush_mono: float = mono
        self._last_lock_check_mono: float = 0.0
        self._last_state_write_mono: float = 0.0
        self._last_unmute_retry_mono: float = 0.0

        self._stats_cache: dict[str, Any] = self.db.compute_day_stats(
            self._current_day, now=now, daily_goal=self.settings["daily_goal"]
        )
        self._last_stats_refresh_mono: float = mono
        self._last_seq: int = 0

        # Start initial work session if within schedule
        if self._in_schedule(now):
            self._ensure_work_session(now)
        else:
            self.phase = "outside_schedule"

    # ------------------------------------------------------------- listeners

    def add_listener(self, cb: Callable[[dict[str, Any]], None]) -> None:
        with self._lock:
            self._listeners.append(cb)

    def remove_listener(self, cb: Callable[[dict[str, Any]], None]) -> None:
        with self._lock:
            try:
                self._listeners.remove(cb)
            except ValueError:
                pass

    def _emit_state(self, force_disk: bool = False) -> dict[str, Any]:
        snap = self.get_state()
        now_mono = self._mono()
        if force_disk or (now_mono - self._last_state_write_mono >= 1.0):
            try:
                atomic_write_json(self.paths.state_file, snap, mode=0o600)
            except OSError:
                pass
            self._last_state_write_mono = now_mono
        listeners = list(self._listeners)
        for cb in listeners:
            try:
                cb(snap)
            except Exception as exc:
                log.debug("State listener error: %s", exc)
        return snap

    # -------------------------------------------------------------- helpers

    def _in_schedule(self, now: datetime) -> bool:
        if not self.settings.get("schedule_enabled"):
            return True
        return is_within_schedule(
            now,
            self.settings["schedule_start"],
            self.settings["schedule_end"],
        )

    def _ensure_work_session(self, now: datetime) -> None:
        if self._active_work_session_id is None:
            self._active_work_session_id = self.db.start_work_session(now)
            self._active_work_session_started = now
            self._active_work_session_seconds = 0.0
            self._last_flushed_work_seconds = 0.0
            self._last_db_flush_mono = self._mono()

    def _flush_work_session(self, close: bool = False, status: str = "completed") -> None:
        if self._active_work_session_id is None:
            return
        dur = max(0, int(round(self._active_work_session_seconds)))
        ended_at = self._now() if close else None
        if close and dur == 0:
            # Close zero-length session cleanly
            self.db.update_work_session(self._active_work_session_id, 0, status="cancelled", ended_at=ended_at)
        else:
            self.db.update_work_session(
                self._active_work_session_id,
                dur,
                status=status if close else "active",
                ended_at=ended_at,
            )
        if close:
            self._active_work_session_id = None
            self._active_work_session_started = None
            self._active_work_session_seconds = 0.0
            self._last_flushed_work_seconds = 0.0
        else:
            self._last_flushed_work_seconds = float(dur)
        self._last_db_flush_mono = self._mono()

    def _refresh_stats(self, now: datetime | None = None, force: bool = False) -> None:
        mono = self._mono()
        if not force and (mono - self._last_stats_refresh_mono) < 5.0:
            return
        ref = now or self._now()
        self._stats_cache = self.db.compute_day_stats(
            ref.date(), now=ref, daily_goal=self.settings["daily_goal"]
        )
        self._cached_flushed_work_seconds = self._last_flushed_work_seconds
        self._last_stats_refresh_mono = mono

    def _reset_work_countdown(self) -> None:
        self.work_remaining = float(self.settings["work_duration"])
        self._pre_warning_sent = False
        self._warning_sent = False

    def _send_notification(self, title: str, body: str, urgency: str = "normal", sound: str | None = None) -> None:
        if self.settings.get("notifications_enabled", True):
            self.notifier.notify(title, body, urgency=urgency)
        if sound and self.settings.get("sound_enabled", True):
            self.notifier.play_sound(sound)

    def _update_effective_phase(self, now: datetime) -> str:
        if self.is_sleeping:
            return "sleeping"
        if self.is_locked:
            return "locked"
        if self.manual_paused:
            return "paused"
        if self.phase == "break":
            return "break"
        if self.phase == "reminder":
            return "reminder"
        if not self._in_schedule(now):
            return "outside_schedule"
        if self.is_idle and self.settings.get("idle_detection", True) and not self.settings.get("continue_when_idle", False):
            return "idle"
        warn = int(self.settings.get("warning_seconds", 0))
        if warn > 0 and self.work_remaining <= warn:
            return "warning"
        return "working"

    # ----------------------------------------------------------- break flow

    def start_break(self, break_type: str = "scheduled", force_overlay: bool = False) -> dict[str, Any]:
        with self._lock:
            now = self._now()
            if self.phase == "break":
                return self.get_state()

            # Flush current work session before break
            self._flush_work_session(close=True, status="completed")

            mode = self.settings["break_mode"]
            if mode == "reminder" and not force_overlay:
                self.phase = "reminder"
                self.break_started_at = now
                self.break_type = break_type
                self.break_total = float(self.settings["break_duration"])
                self.break_remaining = float(self.settings["break_duration"])
                self._send_notification(
                    "Time to relax your eyes!",
                    "Look at something approximately 20 feet away for a short break.",
                    urgency="normal",
                    sound="break_start",
                )
                self._refresh_stats(now, force=True)
                return self._emit_state(force_disk=True)

            # Active full-screen or countdown break
            self.phase = "break"
            self.break_type = break_type
            self.break_started_at = now
            self.break_total = float(self.settings["break_duration"])
            self.break_base_total = self.break_total
            self.break_remaining = float(self.settings["break_duration"])
            self.last_completed_message = ""

            # Smart MPRIS pause (+ optional non-MPRIS audio mute fallback)
            if self.settings.get("auto_pause_media", True):
                self.paused_media_names = self.media.pause_active(
                    mute_fallback=bool(self.settings.get("media_mute_fallback", True))
                )
            else:
                self.paused_media_names = []

            self._send_notification(
                "Time to relax your eyes!",
                f"Look approximately 20 feet away. Give your eyes a {int(self.break_total)}-second break.",
                urgency="normal",
                sound="break_start",
            )

            # Optionally engage Omarchy's genuine WlSessionLock
            if self.settings.get("use_system_lock", False):
                self._system_lock()

            self._refresh_stats(now, force=True)
            return self._emit_state(force_disk=True)

    def complete_break(self) -> dict[str, Any]:
        with self._lock:
            now = self._now()
            if self.phase not in ("break", "reminder"):
                return self.get_state()

            started = self.break_started_at or now
            elapsed = max(0, int(round(self.break_total - max(0.0, self.break_remaining))))
            if self.phase == "reminder":
                elapsed = max(int(round(self.break_total)), 1)
            dur = max(1, elapsed) if elapsed > 0 else int(round(self.break_total))

            self.db.record_break(started, now, dur, status="completed", break_type=self.break_type)

            # Resume only players EyeCare paused (and always unmute any muted streams)
            if self.paused_media_names or self.settings.get("auto_pause_media", True):
                self.media.resume_paused(
                    resume_mpris=bool(self.settings.get("auto_resume_media", True))
                )
            self.paused_media_names = []

            self.break_started_at = None
            self.break_remaining = 0.0
            self.break_complete_banner_until = self._mono() + 4.0
            self.last_completed_message = "Great! Your eye break is complete."
            self._reset_work_countdown()
            self.phase = "working"
            self.phase = self._update_effective_phase(now)
            if self.phase in ("working", "warning"):
                self._ensure_work_session(now)

            self._send_notification(
                "Eye break complete",
                "Great! Your eye break is complete. Back to work.",
                urgency="low",
                sound="break_complete",
            )
            self._refresh_stats(now, force=True)
            return self._emit_state(force_disk=True)

    def skip_break(self, reason: str = "skipped") -> dict[str, Any]:
        with self._lock:
            now = self._now()
            status = "missed" if reason == "missed" else "skipped"
            if self.phase in ("break", "reminder"):
                started = self.break_started_at or now
                elapsed = max(0, int(round(self.break_total - max(0.0, self.break_remaining))))
                self.db.record_break(started, now, elapsed, status=status, break_type=self.break_type)
                # Always restore media we paused when exiting break
                self.media.resume_paused(resume_mpris=bool(self.settings.get("auto_resume_media", True)))
                self.paused_media_names = []
                self.break_started_at = None
                self.break_remaining = 0.0
            else:
                # Skipping upcoming scheduled break directly
                self.db.record_break(now, now, 0, status=status, break_type="scheduled")

            self._reset_work_countdown()
            self.phase = "working"
            self.phase = self._update_effective_phase(now)
            if self.phase in ("working", "warning"):
                self._ensure_work_session(now)
            self._refresh_stats(now, force=True)
            return self._emit_state(force_disk=True)

    def postpone_break(self, seconds: int | None = None) -> dict[str, Any]:
        with self._lock:
            now = self._now()
            delay = int(seconds if seconds is not None else self.settings.get("postpone_seconds", 180))
            delay = max(30, min(900, delay))

            if self.phase in ("break", "reminder"):
                if self.settings["break_mode"] == "strict":
                    # Strict mode refuses casual postpone
                    return self.get_state()
                self.media.resume_paused(resume_mpris=bool(self.settings.get("auto_resume_media", True)))
                self.paused_media_names = []
                self.break_started_at = None
                self.break_remaining = 0.0

            self.work_remaining = float(delay)
            self._warning_sent = False
            self._pre_warning_sent = True
            self.phase = "working"
            self.phase = self._update_effective_phase(now)
            if self.phase in ("working", "warning"):
                self._ensure_work_session(now)
            self._refresh_stats(now, force=True)
            return self._emit_state(force_disk=True)

    def extend_break(self, delta_seconds: int) -> dict[str, Any]:
        """Add or remove time from an active break (never shrinks below base duration)."""
        with self._lock:
            if self.phase != "break":
                return self.get_state()
            delta = int(delta_seconds)
            if delta > 0:
                delta = min(delta, 300)
                self.break_remaining += delta
                self.break_total += delta
            elif delta < 0:
                removable = max(0.0, self.break_total - self.break_base_total)
                take = min(abs(delta), removable, max(0.0, self.break_remaining - 1.0))
                self.break_remaining -= take
                self.break_total -= take
            return self._emit_state(force_disk=True)

    # -------------------------------------------------------- user controls

    def pause_monitoring(self) -> dict[str, Any]:
        with self._lock:
            if not self.manual_paused:
                self.manual_paused = True
                if self.phase == "break":
                    self.media.resume_paused(resume_mpris=bool(self.settings.get("auto_resume_media", True)))
                    self.paused_media_names = []
                    self.break_started_at = None
                    self.break_remaining = 0.0
                self._flush_work_session(close=True, status="paused")
                self.phase = "paused"
            self._refresh_stats(force=True)
            return self._emit_state(force_disk=True)

    def resume_monitoring(self) -> dict[str, Any]:
        with self._lock:
            now = self._now()
            self.manual_paused = False
            self.phase = self._update_effective_phase(now)
            if self.phase in ("working", "warning"):
                self._ensure_work_session(now)
            self._refresh_stats(now, force=True)
            return self._emit_state(force_disk=True)

    def restart_work_timer(self) -> dict[str, Any]:
        with self._lock:
            now = self._now()
            if self.phase == "break":
                self.media.resume_paused(resume_mpris=bool(self.settings.get("auto_resume_media", True)))
                self.paused_media_names = []
                self.break_started_at = None
                self.break_remaining = 0.0
            self._reset_work_countdown()
            self.phase = "working"
            self.phase = self._update_effective_phase(now)
            if self.phase in ("working", "warning"):
                self._ensure_work_session(now)
            self._refresh_stats(now, force=True)
            return self._emit_state(force_disk=True)

    def set_idle(self, idle: bool) -> dict[str, Any]:
        with self._lock:
            idle = bool(idle)
            if idle == self.is_idle:
                return self.get_state()
            now = self._now()
            self.is_idle = idle
            if idle and self.settings.get("idle_detection", True) and not self.settings.get("continue_when_idle", False):
                self._flush_work_session(close=True, status="idle")
            elif not idle and self._update_effective_phase(now) in ("working", "warning"):
                self._ensure_work_session(now)
            self.phase = self._update_effective_phase(now)
            self._refresh_stats(now, force=True)
            return self._emit_state(force_disk=True)

    def set_locked(self, locked: bool) -> dict[str, Any]:
        with self._lock:
            locked = bool(locked)
            if locked == self.is_locked:
                return self.get_state()
            now = self._now()
            self.is_locked = locked
            if locked:
                # If a break overlay was showing while the user manually locked,
                # record it gracefully as completed/skipped without leaving media stuck.
                if self.phase == "break" and not self.settings.get("use_system_lock", False):
                    self.media.resume_paused(resume_mpris=bool(self.settings.get("auto_resume_media", True)))
                    self.paused_media_names = []
                    self.break_started_at = None
                    self.break_remaining = 0.0
                    self._reset_work_countdown()
                    self.phase = "working"
                self._flush_work_session(close=True, status="locked")
            else:
                if self._update_effective_phase(now) in ("working", "warning"):
                    self._ensure_work_session(now)
            self.phase = self._update_effective_phase(now)
            self._refresh_stats(now, force=True)
            return self._emit_state(force_disk=True)

    def set_sleeping(self, sleeping: bool) -> dict[str, Any]:
        with self._lock:
            sleeping = bool(sleeping)
            if sleeping == self.is_sleeping:
                return self.get_state()
            now = self._now()
            self.is_sleeping = sleeping
            if sleeping:
                if self.phase == "break":
                    self.media.resume_paused(resume_mpris=bool(self.settings.get("auto_resume_media", True)))
                    self.paused_media_names = []
                    self.break_started_at = None
                    self.break_remaining = 0.0
                self.phase = "working"
                self._flush_work_session(close=True, status="suspended")
            else:
                # Reset clocks cleanly on wake so sleep duration never counts as work
                self._last_mono = self._mono()
                self._last_wall = now
                self._reset_work_countdown()
                if self._update_effective_phase(now) in ("working", "warning"):
                    self._ensure_work_session(now)
            self.phase = self._update_effective_phase(now)
            self._refresh_stats(now, force=True)
            return self._emit_state(force_disk=True)

    def update_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            old_startup = self.settings.get("startup_enabled", True)
            old_work = self.settings["work_duration"]
            old_break = self.settings["break_duration"]
            merged = validate_settings(patch, base=self.settings)
            self.settings = self.db.save_settings(merged)
            atomic_write_json(self.paths.config_file, self.settings)

            if self.settings["work_duration"] != old_work:
                # Adapt remaining time smoothly without discarding elapsed progress
                elapsed = max(0.0, float(old_work) - self.work_remaining)
                new_rem = float(self.settings["work_duration"]) - elapsed
                self.work_remaining = max(10.0, new_rem)
                self._pre_warning_sent = False
                self._warning_sent = False

            if self.settings["break_duration"] != old_break and self.phase != "break":
                self.break_total = float(self.settings["break_duration"])

            if self.settings.get("startup_enabled") != old_startup:
                self._autostart(bool(self.settings["startup_enabled"]))

            now = self._now()
            self.phase = self._update_effective_phase(now)
            self._refresh_stats(now, force=True)
            return self._emit_state(force_disk=True)

    def reset_today_stats(self) -> dict[str, Any]:
        with self._lock:
            now = self._now()
            self._flush_work_session(close=True, status="cancelled")
            self.db.reset_day(now.date())
            if self.phase in ("working", "warning"):
                self._ensure_work_session(now)
            self._refresh_stats(now, force=True)
            return self._emit_state(force_disk=True)

    def clear_all_history(self) -> dict[str, Any]:
        with self._lock:
            now = self._now()
            self._flush_work_session(close=True, status="cancelled")
            self.db.clear_history()
            if self.phase in ("working", "warning"):
                self._ensure_work_session(now)
            self._refresh_stats(now, force=True)
            return self._emit_state(force_disk=True)

    # ------------------------------------------------------------ tick loop

    def tick(self) -> dict[str, Any]:
        """Advance timer state by the elapsed monotonic interval."""
        with self._lock:
            now = self._now()
            mono = self._mono()
            wall_dt = (now - self._last_wall).total_seconds()
            mono_dt = mono - self._last_mono
            self._last_mono = mono
            self._last_wall = now

            # Detect suspend/resume via unexpected wall-clock jump (> 15s more than monotonic delta)
            if wall_dt > max(15.0, mono_dt + 15.0) or wall_dt < -15.0:
                log.info("Detected clock jump/suspend (wall_dt=%.1fs mono_dt=%.1fs); resetting active delta", wall_dt, mono_dt)
                self._flush_work_session(close=True, status="suspended")
                if self.phase == "break":
                    self.media.resume_paused(resume_mpris=bool(self.settings.get("auto_resume_media", True)))
                    self.paused_media_names = []
                    self.break_started_at = None
                    self.break_remaining = 0.0
                self._reset_work_countdown()
                self.phase = "working"
                self.phase = self._update_effective_phase(now)
                if self.phase in ("working", "warning"):
                    self._ensure_work_session(now)
                self._refresh_stats(now, force=True)
                return self._emit_state(force_disk=True)

            # Handle midnight rollover cleanly
            if now.date() != self._current_day:
                log.info("Day rolled over: %s -> %s", self._current_day, now.date())
                self._flush_work_session(close=True, status="completed")
                self.db.refresh_daily_cache(self._current_day, now=now)
                self._current_day = now.date()
                if self._update_effective_phase(now) in ("working", "warning"):
                    self._ensure_work_session(now)
                self._refresh_stats(now, force=True)

            # Retry unmuting any persisted EyeCare-muted streams if apps were closed earlier
            if self.media.has_pending_unmute and (mono - self._last_unmute_retry_mono) >= 3.0:
                self._last_unmute_retry_mono = mono
                self.media.recover_muted_streams()

            # Poll compositor lock state every 3s when idle detection is enabled
            if self.settings.get("idle_detection", True) and (mono - self._last_lock_check_mono) >= 3.0:
                self._last_lock_check_mono = mono
                # Skip auto-unlock confusion if EyeCare itself engaged system lock
                if not (self.phase == "break" and self.settings.get("use_system_lock", False)):
                    locked = self._lock_check()
                    if locked != self.is_locked:
                        self.set_locked(locked)

            dt = max(0.0, min(5.0, mono_dt))

            # Clear transient completion banner
            if self.last_completed_message and mono >= self.break_complete_banner_until:
                self.last_completed_message = ""

            # Advance based on effective phase
            eff = self._update_effective_phase(now)
            if eff == "outside_schedule" and self._active_work_session_id is not None:
                self._flush_work_session(close=True, status="completed")
            self.phase = eff

            if self.phase == "break":
                # Observe user manually resuming/stopping media
                self.media.observe_during_break()
                self.break_remaining -= dt
                if self.break_remaining <= 0:
                    return self.complete_break()
            elif self.phase in ("working", "warning"):
                self._ensure_work_session(now)
                self._active_work_session_seconds += dt
                self.work_remaining -= dt

                # Pre-warning (e.g. 5 minutes before break)
                pre_w = int(self.settings.get("pre_warning_seconds", 0))
                if pre_w > 0 and not self._pre_warning_sent and self.work_remaining <= pre_w and self.work_remaining > int(self.settings.get("warning_seconds", 60)):
                    self._pre_warning_sent = True
                    mins = max(1, int(round(pre_w / 60)))
                    self._send_notification(
                        "EyeCare reminder",
                        f"Your next eye break is in {mins} minute{'s' if mins != 1 else ''}.",
                        urgency="low",
                    )

                # Short warning (e.g. 1 minute before break)
                warn = int(self.settings.get("warning_seconds", 0))
                if warn > 0 and not self._warning_sent and self.work_remaining <= warn and self.work_remaining > 0:
                    self._warning_sent = True
                    if warn >= 60:
                        mins = int(round(warn / 60))
                        msg = f"{mins} minute{'s' if mins != 1 else ''} until your eye break."
                    else:
                        msg = f"{warn} seconds until your eye break."
                    self._send_notification(
                        "EyeCare: Break approaching",
                        msg,
                        urgency="normal",
                        sound="warning",
                    )

                # Periodically flush active work session to SQLite (every 15s)
                if (mono - self._last_db_flush_mono) >= 15.0:
                    self._flush_work_session(close=False)

                if self.work_remaining <= 0:
                    return self.start_break("scheduled")

            self._refresh_stats(now, force=False)
            return self._emit_state(force_disk=False)

    def shutdown(self) -> None:
        with self._lock:
            self.media.resume_paused(resume_mpris=bool(self.settings.get("auto_resume_media", True)))
            self.paused_media_names = []
            self._flush_work_session(close=True, status="completed")
            self.db.refresh_daily_cache(self._current_day, now=self._now())
            self._emit_state(force_disk=True)

    # -------------------------------------------------------- state snapshot

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            now = self._now()
            self._last_seq += 1
            live_stats = dict(self._stats_cache)
            # Add live unsaved seconds from active work session so dashboard ticks smoothly
            if self._active_work_session_id is not None and self.phase in ("working", "warning"):
                unsaved = max(0, int(round(self._active_work_session_seconds - self._cached_flushed_work_seconds)))
                live_stats["total_work_time"] = live_stats.get("total_work_time", 0) + unsaved

            return {
                "seq": self._last_seq,
                "timestamp": now.isoformat(),
                "mono": round(self._mono(), 2),
                "date": now.date().isoformat(),
                "time_str": now.strftime("%H:%M"),
                "phase": self.phase,
                "manual_paused": self.manual_paused,
                "is_idle": self.is_idle,
                "is_locked": self.is_locked,
                "is_sleeping": self.is_sleeping,
                "in_schedule": self._in_schedule(now),
                "work_remaining": max(0, int(round(self.work_remaining))),
                "work_total": int(self.settings["work_duration"]),
                "break_remaining": max(0, int(round(self.break_remaining))),
                "break_total": int(self.break_total),
                "break_base_total": int(self.break_base_total),
                "break_type": self.break_type,
                "break_mode": self.settings["break_mode"],
                "auto_lock": bool(self.settings["auto_lock"]),
                "use_system_lock": bool(self.settings.get("use_system_lock", False)),
                "paused_media": [sanitize_text(x, 64) for x in self.paused_media_names],
                "completion_message": self.last_completed_message,
                "settings": dict(self.settings),
                "today": live_stats,
                "env": dict(self.env),
            }

    def get_analytics(self, range_name: str = "7d", start_iso: str = "", end_iso: str = "") -> dict[str, Any]:
        with self._lock:
            now = self._now()
            today = now.date()
            rn = (range_name or "7d").lower().strip()
            if rn == "today":
                s, e = today, today
            elif rn == "yesterday":
                y = today - timedelta(days=1)
                s, e = y, y
            elif rn == "30d":
                s, e = today - timedelta(days=29), today
            elif rn == "custom" and start_iso and end_iso:
                try:
                    s = date.fromisoformat(start_iso)
                    e = date.fromisoformat(end_iso)
                except ValueError:
                    s, e = today - timedelta(days=6), today
            else:
                s, e = today - timedelta(days=6), today
            return self.db.compute_range_analytics(s, e, now=now, daily_goal=self.settings["daily_goal"])
