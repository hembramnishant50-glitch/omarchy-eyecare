"""Comprehensive automated tests for Omarchy EyeCare backend."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import tempfile
import time
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from backend.config import get_paths, sanitize_text, validate_settings
from backend.database import EyeCareDatabase
from backend.engine import EyeCareEngine, is_within_schedule
from backend.media import MediaController
from backend.notifier import _escape_markup
from backend.server import EyeCareServer, SingleInstanceLock


class FakeClock:
    def __init__(self, start: datetime | None = None):
        self.wall = start or datetime(2026, 12, 21, 10, 0, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))
        self.mono = 1000.0

    def now(self) -> datetime:
        return self.wall

    def monotonic(self) -> float:
        return self.mono

    def advance(self, seconds: float) -> None:
        self.wall = self.wall + timedelta(seconds=seconds)
        self.mono += seconds


class FakeNotifier:
    def __init__(self) -> None:
        self.notifications: list[tuple[str, str, str]] = []
        self.sounds: list[str] = []

    def notify(self, title: str, body: str, urgency: str = "normal", **kwargs: Any) -> bool:
        self.notifications.append((title, body, urgency))
        return True

    def play_sound(self, kind: str) -> bool:
        self.sounds.append(kind)
        return True


class FakeMprisBackend:
    def __init__(self, players: dict[str, tuple[str, str]]):
        # bus_name -> (identity, status)
        self.players = dict(players)
        self.pause_calls: list[str] = []
        self.play_calls: list[str] = []

    def list_players(self) -> list[str]:
        return sorted(self.players.keys())

    def get_playback_status(self, bus_name: str) -> str | None:
        entry = self.players.get(bus_name)
        return entry[1] if entry else None

    def get_identity(self, bus_name: str) -> str:
        entry = self.players.get(bus_name)
        return entry[0] if entry else bus_name

    def pause(self, bus_name: str) -> bool:
        if bus_name not in self.players:
            return False
        self.pause_calls.append(bus_name)
        ident, _ = self.players[bus_name]
        self.players[bus_name] = (ident, "Paused")
        return True

    def play(self, bus_name: str) -> bool:
        if bus_name not in self.players:
            return False
        self.play_calls.append(bus_name)
        ident, _ = self.players[bus_name]
        self.players[bus_name] = (ident, "Playing")
        return True


class EyeCareTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.paths = get_paths(
            config_home=root / "config",
            data_home=root / "data",
            runtime_dir=root / "run",
        )
        self.paths.runtime_dir.mkdir(parents=True, exist_ok=True)
        self.clock = FakeClock()
        self.notifier = FakeNotifier()
        self.mpris = FakeMprisBackend(
            {
                "org.mpris.MediaPlayer2.spotify": ("Spotify", "Playing"),
                "org.mpris.MediaPlayer2.vlc": ("VLC", "Paused"),
            }
        )
        self.media = MediaController(self.mpris)
        self.db = EyeCareDatabase(self.paths.db_file)
        self.locked_flag = False
        self.system_lock_calls = 0
        self.autostart_calls: list[bool] = []

        def fake_sys_lock() -> bool:
            self.system_lock_calls += 1
            return True

        self.engine = EyeCareEngine(
            paths=self.paths,
            db=self.db,
            media=self.media,
            notifier=self.notifier,
            now_fn=self.clock.now,
            mono_fn=self.clock.monotonic,
            lock_check_fn=lambda: self.locked_flag,
            system_lock_fn=fake_sys_lock,
            autostart_fn=lambda en: self.autostart_calls.append(en) or True,
        )

    def tearDown(self) -> None:
        self.db.close()
        self.tmp.cleanup()


class TestConfigAndSafety(unittest.TestCase):
    def test_validate_settings_clamps_invalid_values(self) -> None:
        clean = validate_settings(
            {
                "work_duration": 10,          # below min 60
                "break_duration": 99999,      # above max 1800
                "break_mode": "chaos",        # invalid
                "schedule_start": "99:99",    # invalid HH:MM
                "daily_goal": -5,             # below min 1
                "overlay_opacity": 5,         # below min 20
                "theme": "invalid",
            }
        )
        self.assertEqual(clean["work_duration"], 60)
        self.assertEqual(clean["break_duration"], 1800)
        self.assertEqual(clean["break_mode"], "strict")
        self.assertEqual(clean["schedule_start"], "09:00")
        self.assertEqual(clean["daily_goal"], 1)
        self.assertEqual(clean["overlay_opacity"], 20)
        self.assertEqual(clean["theme"], "omarchy")
        self.assertEqual(validate_settings({"overlay_opacity": 250})["overlay_opacity"], 100)

    def test_markup_and_control_sanitization(self) -> None:
        raw = "Player\x00\x07 <img src=\"https://evil.invalid/x\">"
        san = sanitize_text(raw, 100)
        self.assertNotIn("\x00", san)
        self.assertNotIn("\x07", san)
        esc = _escape_markup(san)
        self.assertNotIn("<img", esc)
        self.assertIn("&lt;img", esc)

    def test_schedule_windows(self) -> None:
        tz = timezone.utc
        self.assertTrue(is_within_schedule(datetime(2026, 1, 1, 10, 0, tzinfo=tz), "09:00", "18:00"))
        self.assertFalse(is_within_schedule(datetime(2026, 1, 1, 20, 0, tzinfo=tz), "09:00", "18:00"))
        # Overnight range
        self.assertTrue(is_within_schedule(datetime(2026, 1, 1, 23, 30, tzinfo=tz), "22:00", "06:00"))
        self.assertTrue(is_within_schedule(datetime(2026, 1, 1, 3, 0, tzinfo=tz), "22:00", "06:00"))
        self.assertFalse(is_within_schedule(datetime(2026, 1, 1, 12, 0, tzinfo=tz), "22:00", "06:00"))


class TestMediaController(unittest.TestCase):
    def test_smart_pause_and_selective_resume(self) -> None:
        clock = [100.0]
        backend = FakeMprisBackend(
            {
                "org.mpris.MediaPlayer2.spotify": ("Spotify", "Playing"),
                "org.mpris.MediaPlayer2.firefox": ("Firefox", "Playing"),
                "org.mpris.MediaPlayer2.mpv": ("MPV", "Paused"),
            }
        )
        mc = MediaController(backend, mono_fn=lambda: clock[0], sleep_fn=lambda _s: None, verify_timeout=0.0, grace_seconds=2.0)
        paused = mc.pause_active()
        self.assertEqual(set(paused), {"Firefox", "Spotify"})
        self.assertEqual(backend.players["org.mpris.MediaPlayer2.mpv"][1], "Paused")
        self.assertNotIn("org.mpris.MediaPlayer2.mpv", backend.pause_calls)

        # User manually resumes Firefox AFTER the grace window
        clock[0] += 3.0
        backend.players["org.mpris.MediaPlayer2.firefox"] = ("Firefox", "Playing")
        mc.observe_during_break()

        resumed = mc.resume_paused()
        self.assertEqual(resumed, ["Spotify"])
        self.assertEqual(backend.players["org.mpris.MediaPlayer2.spotify"][1], "Playing")

    def test_delayed_dbus_pause_still_tracked_and_resumed(self) -> None:
        class SlowPauseBackend(FakeMprisBackend):
            def __init__(self):
                super().__init__({"org.mpris.MediaPlayer2.ayugram": ("AyuGram", "Playing")})
                self.polls = 0

            def pause(self, bus_name: str) -> bool:
                self.pause_calls.append(bus_name)
                return True  # Status stays Playing briefly!

            def get_playback_status(self, bus_name: str) -> str | None:
                self.polls += 1
                if self.pause_calls and self.polls >= 4:
                    self.players[bus_name] = ("AyuGram", "Paused")
                return super().get_playback_status(bus_name)

        clock = [50.0]
        def advance_sleep(dt: float) -> None:
            clock[0] += dt

        backend = SlowPauseBackend()
        mc = MediaController(backend, mono_fn=lambda: clock[0], sleep_fn=advance_sleep, verify_timeout=0.5, grace_seconds=2.0)
        paused = mc.pause_active()
        self.assertEqual(paused, ["AyuGram"])
        # Even if still settling during grace window, not blacklisted
        mc.observe_during_break()
        backend.players["org.mpris.MediaPlayer2.ayugram"] = ("AyuGram", "Paused")
        resumed = mc.resume_paused()
        self.assertEqual(resumed, ["AyuGram"])

    def test_player_closed_during_break(self) -> None:
        backend = FakeMprisBackend({"org.mpris.MediaPlayer2.vlc": ("VLC", "Playing")})
        mc = MediaController(backend)
        self.assertEqual(mc.pause_active(), ["VLC"])
        del backend.players["org.mpris.MediaPlayer2.vlc"]
        self.assertEqual(mc.resume_paused(), [])

    def test_non_mpris_mute_fallback_and_selective_unmute(self) -> None:
        class FakeMuteBackend:
            def __init__(self):
                self.streams = [
                    {"id": "10", "name": "Google Chrome", "muted": False, "corked": False},
                    {"id": "11", "name": "Spotify", "muted": False, "corked": False},   # matches MPRIS
                    {"id": "12", "name": "quickshell", "muted": False, "corked": False}, # excluded
                    {"id": "13", "name": "AlreadyMuted", "muted": True, "corked": False},
                ]
                self.actions: list[tuple[str, bool]] = []

            def list_streams(self):
                return self.streams

            def set_mute(self, sid: str, muted: bool) -> bool:
                self.actions.append((sid, muted))
                return True

        mpris = FakeMprisBackend({"org.mpris.MediaPlayer2.spotify": ("Spotify", "Playing")})
        mute = FakeMuteBackend()
        mc = MediaController(mpris, mute_backend=mute, sleep_fn=lambda _s: None, verify_timeout=0.0)
        paused = mc.pause_active(mute_fallback=True)
        self.assertIn("Spotify", paused)
        self.assertIn("Google Chrome (muted)", paused)
        # Spotify was paused via MPRIS (not muted), quickshell & AlreadyMuted skipped
        self.assertEqual(mute.actions, [("10", True)])

        # resume_paused(resume_mpris=False) must still unmute Chrome!
        mc.resume_paused(resume_mpris=False)
        self.assertEqual(mute.actions, [("10", True), ("10", False)])
        self.assertEqual(mpris.play_calls, [])

    def test_repeated_pause_does_not_leak_muted_streams(self) -> None:
        class StatefulMuteBackend:
            def __init__(self):
                self.streams = [
                    {
                        "id": "20",
                        "name": "Google Chrome",
                        "app_name": "Google Chrome",
                        "restore_id": "sink-input-by-application-name:Google Chrome",
                        "binary": "chrome",
                        "muted": False,
                        "corked": False,
                    }
                ]
                self.actions: list[tuple[str, bool]] = []

            def list_streams(self):
                return list(self.streams)

            def set_mute(self, sid: str, muted: bool) -> bool:
                self.actions.append((sid, muted))
                for s in self.streams:
                    if s["id"] == sid:
                        s["muted"] = muted
                return True

        mpris = FakeMprisBackend({})
        mute = StatefulMuteBackend()
        mc = MediaController(mpris, mute_backend=mute, sleep_fn=lambda _s: None, verify_timeout=0.0)
        first = mc.pause_active(mute_fallback=True)
        second = mc.pause_active(mute_fallback=True)
        self.assertEqual(first, ["Google Chrome (muted)"])
        self.assertEqual(second, ["Google Chrome (muted)"])
        self.assertEqual(mute.actions, [("20", True)])

        mc.resume_paused()
        self.assertFalse(mute.streams[0]["muted"])
        self.assertEqual(mute.actions, [("20", True), ("20", False)])

    def test_persisted_mute_recovers_after_crash_and_reused_id(self) -> None:
        class StatefulMuteBackend:
            def __init__(self, streams):
                self.streams = streams
                self.actions: list[tuple[str, bool]] = []

            def list_streams(self):
                return list(self.streams)

            def set_mute(self, sid: str, muted: bool) -> bool:
                self.actions.append((sid, muted))
                for s in self.streams:
                    if s["id"] == sid:
                        s["muted"] = muted
                return True

        with tempfile.TemporaryDirectory() as tmp:
            state_file = Path(tmp) / "muted_streams.json"
            mute1 = StatefulMuteBackend(
                [
                    {
                        "id": "42",
                        "name": "Google Chrome",
                        "app_name": "Google Chrome",
                        "restore_id": "sink-input-by-application-name:Google Chrome",
                        "binary": "chrome",
                        "muted": False,
                        "corked": False,
                    }
                ]
            )
            mc1 = MediaController(FakeMprisBackend({}), mute_backend=mute1, muted_state_file=state_file, sleep_fn=lambda _s: None, verify_timeout=0.0)
            mc1.pause_active(mute_fallback=True)
            self.assertTrue(state_file.is_file())
            self.assertTrue(mute1.streams[0]["muted"])

            # Simulate crash + reboot where numeric ID 42 was reused by VLC (muted manually)
            # and Chrome reopened later on ID 99 still muted by WirePlumber.
            mute2 = StatefulMuteBackend(
                [
                    {
                        "id": "42",
                        "name": "VLC",
                        "app_name": "VLC",
                        "restore_id": "sink-input-by-application-name:VLC",
                        "binary": "vlc",
                        "muted": True,
                        "corked": False,
                    },
                    {
                        "id": "99",
                        "name": "Google Chrome",
                        "app_name": "Google Chrome",
                        "restore_id": "sink-input-by-application-name:Google Chrome",
                        "binary": "chrome",
                        "muted": True,
                        "corked": False,
                    },
                ]
            )
            mc2 = MediaController(FakeMprisBackend({}), mute_backend=mute2, muted_state_file=state_file, sleep_fn=lambda _s: None, verify_timeout=0.0)
            recovered = mc2.recover_muted_streams()
            self.assertEqual(recovered, ["Google Chrome"])
            self.assertTrue(mute2.streams[0]["muted"])   # VLC untouched!
            self.assertFalse(mute2.streams[1]["muted"])  # Chrome unmuted!
            self.assertFalse(state_file.exists())        # State file cleaned up!

    def test_persisted_mute_waits_for_closed_app_then_drops_if_already_unmuted(self) -> None:
        class StatefulMuteBackend:
            def __init__(self):
                self.streams: list[dict[str, Any]] = [
                    {
                        "id": "55",
                        "name": "Google Chrome",
                        "app_name": "Google Chrome",
                        "restore_id": "sink-input-by-application-name:Google Chrome",
                        "binary": "chrome",
                        "muted": False,
                        "corked": False,
                    }
                ]
                self.actions: list[tuple[str, bool]] = []

            def list_streams(self):
                return list(self.streams)

            def set_mute(self, sid: str, muted: bool) -> bool:
                self.actions.append((sid, muted))
                for s in self.streams:
                    if s["id"] == sid:
                        s["muted"] = muted
                return True

        with tempfile.TemporaryDirectory() as tmp:
            state_file = Path(tmp) / "muted_streams.json"
            mute = StatefulMuteBackend()
            mc = MediaController(FakeMprisBackend({}), mute_backend=mute, muted_state_file=state_file, sleep_fn=lambda _s: None, verify_timeout=0.0)
            mc.pause_active(mute_fallback=True)
            # Chrome closes during break
            mute.streams.clear()
            mc.resume_paused()
            self.assertTrue(mc.has_pending_unmute)
            self.assertTrue(state_file.is_file())

            # User already unmuted Chrome externally before reopening
            mute.streams.append(
                {
                    "id": "77",
                    "name": "Google Chrome",
                    "app_name": "Google Chrome",
                    "restore_id": "sink-input-by-application-name:Google Chrome",
                    "binary": "chrome",
                    "muted": False,
                    "corked": False,
                }
            )
            mc.recover_muted_streams()
            self.assertFalse(mc.has_pending_unmute)
            self.assertFalse(state_file.exists())
            self.assertEqual(mute.actions, [("55", True)])

    def test_short_mpris_name_does_not_skip_unrelated_stream(self) -> None:
        class FakeMuteBackend:
            def __init__(self):
                self.streams = [
                    {"id": "1", "name": "Google Chrome", "app_name": "Google Chrome", "muted": False, "corked": False}
                ]
                self.actions: list[tuple[str, bool]] = []

            def list_streams(self):
                return self.streams

            def set_mute(self, sid: str, muted: bool) -> bool:
                self.actions.append((sid, muted))
                return True

        mpris = FakeMprisBackend({"org.mpris.MediaPlayer2.x": ("e", "Paused")})
        mute = FakeMuteBackend()
        mc = MediaController(mpris, mute_backend=mute, sleep_fn=lambda _s: None, verify_timeout=0.0)
        paused = mc.pause_active(mute_fallback=True)
        self.assertEqual(paused, ["Google Chrome (muted)"])
        self.assertEqual(mute.actions, [("1", True)])


class TestEngineAndStats(EyeCareTestBase):
    def test_default_20_20_20_cycle_and_media(self) -> None:
        st = self.engine.get_state()
        self.assertEqual(st["work_total"], 1200)
        self.assertEqual(st["break_total"], 20)
        self.assertEqual(st["phase"], "working")

        # Advance in 4s steps to 1200s (triggers 5m pre-warning, 1m warning, then break)
        for _ in range(300):
            self.clock.advance(4.0)
            self.engine.tick()

        self.assertEqual(self.engine.phase, "break")
        # Spotify was paused; VLC was already paused
        self.assertEqual(self.mpris.players["org.mpris.MediaPlayer2.spotify"][1], "Paused")
        self.assertEqual(self.mpris.players["org.mpris.MediaPlayer2.vlc"][1], "Paused")
        self.assertGreaterEqual(len(self.notifier.notifications), 3)

        # Advance through the 20s break
        for _ in range(5):
            self.clock.advance(4.0)
            self.engine.tick()

        self.assertEqual(self.engine.phase, "working")
        # Spotify resumed, VLC untouched
        self.assertEqual(self.mpris.players["org.mpris.MediaPlayer2.spotify"][1], "Playing")
        self.assertNotIn("org.mpris.MediaPlayer2.vlc", self.mpris.play_calls)

        today = self.engine.get_state()["today"]
        self.assertEqual(today["completed_breaks"], 1)
        self.assertEqual(today["compliance"], 100.0)
        self.assertGreaterEqual(today["total_work_time"], 1190)

    def test_custom_intervals_and_settings_persistence(self) -> None:
        self.engine.update_settings({"work_duration": 300, "break_duration": 30, "daily_goal": 8, "startup_enabled": False})
        self.assertEqual(self.autostart_calls, [False])

        # Re-open DB and confirm persistence
        reloaded = self.db.load_settings()
        self.assertEqual(reloaded["work_duration"], 300)
        self.assertEqual(reloaded["break_duration"], 30)
        self.assertEqual(reloaded["daily_goal"], 8)
        self.assertFalse(reloaded["startup_enabled"])

    def test_strict_vs_flexible_postpone(self) -> None:
        self.engine.start_break("scheduled", force_overlay=True)
        self.assertEqual(self.engine.phase, "break")
        # Strict mode ignores postpone
        self.engine.postpone_break(180)
        self.assertEqual(self.engine.phase, "break")

        # Switch to flexible mode: postpone succeeds and resumes media
        self.engine.update_settings({"break_mode": "flexible"})
        self.engine.postpone_break(180)
        self.assertEqual(self.engine.phase, "working")
        self.assertEqual(int(self.engine.work_remaining), 180)
        self.assertEqual(self.mpris.players["org.mpris.MediaPlayer2.spotify"][1], "Playing")

    def test_skip_and_pause_respect_auto_resume_media_false(self) -> None:
        self.engine.update_settings({"auto_resume_media": False})
        self.engine.start_break("manual", force_overlay=True)
        self.assertEqual(self.mpris.players["org.mpris.MediaPlayer2.spotify"][1], "Paused")
        self.engine.skip_break()
        self.assertEqual(self.mpris.players["org.mpris.MediaPlayer2.spotify"][1], "Paused")
        self.assertEqual(self.mpris.play_calls, [])

    def test_extend_and_shrink_active_break(self) -> None:
        self.engine.start_break("manual", force_overlay=True)
        base = int(self.engine.break_total)
        self.engine.extend_break(20)
        self.assertEqual(int(self.engine.break_total), base + 20)
        self.assertEqual(int(self.engine.break_remaining), base + 20)
        # Cannot shrink below base duration
        self.engine.extend_break(-60)
        self.assertEqual(int(self.engine.break_total), base)

    def test_idle_detection_and_continue_option(self) -> None:
        self.engine.set_idle(True)
        self.assertEqual(self.engine.phase, "idle")
        rem_before = self.engine.work_remaining
        self.clock.advance(5.0)
        self.engine.tick()
        self.assertEqual(self.engine.work_remaining, rem_before)

        # Allow counting while idle
        self.engine.update_settings({"continue_when_idle": True})
        self.assertEqual(self.engine.phase, "working")
        self.clock.advance(5.0)
        self.engine.tick()
        self.assertLess(self.engine.work_remaining, rem_before)

    def test_manual_lock_and_suspend_jump(self) -> None:
        self.clock.advance(4.0)
        self.engine.tick()
        rem_before = self.engine.work_remaining

        # Manual screen lock pauses timer
        self.locked_flag = True
        self.clock.advance(4.0)
        self.engine.tick()
        self.assertEqual(self.engine.phase, "locked")
        rem_locked = self.engine.work_remaining
        self.clock.advance(4.0)
        self.engine.tick()
        self.assertEqual(self.engine.work_remaining, rem_locked)

        # Unlock
        self.locked_flag = False
        self.clock.advance(4.0)
        self.engine.tick()
        self.assertEqual(self.engine.phase, "working")

        # Simulate suspend (wall clock jumps +1 hour while monotonic advances 2s)
        self.clock.wall += timedelta(hours=1)
        self.clock.mono += 2.0
        self.engine.tick()
        # Timer reset cleanly, sleep time NOT counted as work
        self.assertEqual(int(self.engine.work_remaining), self.engine.settings["work_duration"])
        self.assertLess(self.engine.get_state()["today"]["total_work_time"], 60)

    def test_midnight_rollover_and_analytics(self) -> None:
        # Insert historical data across 2 days
        y = self.clock.now() - timedelta(days=1)
        self.db.record_work_session(y, y + timedelta(minutes=25), 1500, "completed")
        self.db.record_break(y + timedelta(minutes=25), y + timedelta(minutes=25, seconds=20), 20, "completed")
        self.db.record_break(y + timedelta(minutes=50), y + timedelta(minutes=50), 0, "skipped")

        analytics = self.engine.get_analytics("7d")
        self.assertEqual(analytics["total_breaks"], 1)
        self.assertEqual(analytics["total_skipped"], 1)
        self.assertEqual(analytics["compliance"], 50.0)
        self.assertEqual(analytics["total_work_time"], 1500)

        # Advance across midnight
        midnight_next = self.clock.now().replace(hour=0, minute=1, second=0) + timedelta(days=1)
        self.clock.wall = midnight_next
        self.clock.mono += 2.0
        self.engine.tick()
        self.assertEqual(self.engine.get_state()["date"], midnight_next.date().isoformat())

    def test_crash_recovery_closes_stale_sessions(self) -> None:
        fresh_db = EyeCareDatabase(self.paths.data_dir / "recovery_test.db")
        try:
            sid = fresh_db.start_work_session(self.clock.now() - timedelta(minutes=10))
            fresh_db.update_work_session(sid, 300, status="active")
            recovered = fresh_db.close_stale_sessions(self.clock.now())
            self.assertEqual(recovered, 1)
            stats = fresh_db.compute_day_stats(self.clock.now().date(), now=self.clock.now())
            self.assertEqual(stats["total_work_time"], 300)
        finally:
            fresh_db.close()


class TestServerAndSingleInstance(EyeCareTestBase):
    def test_unix_socket_rpc_and_subscribe(self) -> None:
        lock1 = SingleInstanceLock(self.paths.lock_file)
        lock2 = SingleInstanceLock(self.paths.lock_file)
        self.assertTrue(lock1.acquire())
        self.assertFalse(lock2.acquire())

        server = EyeCareServer(self.paths.socket_file, self.engine)
        server.start()
        try:
            # Subscriber receives live push on state change
            sub = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sub.settimeout(2.0)
            sub.connect(str(self.paths.socket_file))
            sub.sendall(b'{"cmd":"subscribe"}\n')
            first = sub.recv(65536).decode("utf-8").splitlines()[0]
            self.assertEqual(json.loads(first)["event"], "state")

            # RPC pause
            rpc = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            rpc.settimeout(2.0)
            rpc.connect(str(self.paths.socket_file))
            rpc.sendall(b'{"cmd":"pause"}\n')
            resp = json.loads(rpc.recv(65536).decode("utf-8").splitlines()[0])
            rpc.close()
            self.assertTrue(resp["ok"])
            self.assertEqual(resp["data"]["phase"], "paused")

            # Subscriber got push
            pushed = sub.recv(65536).decode("utf-8").splitlines()[0]
            self.assertEqual(json.loads(pushed)["data"]["phase"], "paused")
            sub.close()
        finally:
            server.stop()
            lock1.release()

    def test_stalled_subscriber_does_not_block_engine_or_shutdown(self) -> None:
        import threading

        server = EyeCareServer(
            self.paths.socket_file,
            self.engine,
            max_subscriber_buffer_bytes=8192,
            subscriber_write_timeout=0.2,
            initial_write_timeout=0.5,
        )
        server.start()
        stalled = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        healthy = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        stop_reader = threading.Event()
        saw_paused = threading.Event()
        try:
            stalled.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
            stalled.settimeout(2.0)
            stalled.connect(str(self.paths.socket_file))
            stalled.sendall(b'{"cmd":"subscribe"}\n')

            healthy.settimeout(0.5)
            healthy.connect(str(self.paths.socket_file))
            healthy.sendall(b'{"cmd":"subscribe"}\n')
            # Drain initial snapshot on healthy subscriber
            h_buf = healthy.recv(65536)
            self.assertIn(b'"event":"state"', h_buf)

            def _drain_healthy() -> None:
                acc = b""
                while not stop_reader.is_set():
                    try:
                        chunk = healthy.recv(65536)
                    except socket.timeout:
                        continue
                    except OSError:
                        break
                    if not chunk:
                        break
                    acc += chunk
                    while b"\n" in acc:
                        line, acc = acc.split(b"\n", 1)
                        if b'"phase":"paused"' in line:
                            saw_paused.set()

            reader = threading.Thread(target=_drain_healthy, daemon=True)
            reader.start()

            # Wait briefly for both subscribers to register
            deadline = time.monotonic() + 1.0
            while time.monotonic() < deadline:
                with server._sub_lock:
                    if len(server._subscribers) == 2:
                        break
                time.sleep(0.01)
            with server._sub_lock:
                self.assertEqual(len(server._subscribers), 2)

            # Flood broadcasts while `stalled` never reads and `healthy` drains continuously
            start = time.monotonic()
            base_state = self.engine.get_state()
            base_state["padding"] = "x" * 2048
            for i in range(250):
                base_state["seq"] = i + 100
                server._broadcast_state(base_state)
                time.sleep(0.002)
            elapsed = time.monotonic() - start
            self.assertLess(elapsed, 2.0, f"broadcast loop blocked for {elapsed:.2f}s")

            # Stalled subscriber should be dropped while healthy remains connected
            deadline = time.monotonic() + 1.5
            while time.monotonic() < deadline:
                with server._sub_lock:
                    if len(server._subscribers) == 1:
                        break
                time.sleep(0.02)
            with server._sub_lock:
                self.assertEqual(len(server._subscribers), 1)

            # Engine RPC pause still works immediately and healthy subscriber receives it
            rpc = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            rpc.settimeout(1.0)
            rpc.connect(str(self.paths.socket_file))
            rpc.sendall(b'{"cmd":"pause"}\n')
            resp = json.loads(rpc.recv(65536).decode("utf-8").splitlines()[0])
            rpc.close()
            self.assertTrue(resp["ok"])
            self.assertEqual(resp["data"]["phase"], "paused")

            self.assertTrue(saw_paused.wait(timeout=1.5))

            # Shutdown completes promptly even with stalled socket open
            stop_start = time.monotonic()
            server.stop()
            self.assertLess(time.monotonic() - stop_start, 1.0)
        finally:
            stop_reader.set()
            stalled.close()
            healthy.close()
            server.stop()

    def test_subscriber_limit_enforced(self) -> None:
        server = EyeCareServer(self.paths.socket_file, self.engine, max_subscribers=2)
        server.start()
        subs: list[socket.socket] = []
        extra = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        replacement = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            for _ in range(2):
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.settimeout(2.0)
                s.connect(str(self.paths.socket_file))
                s.sendall(b'{"cmd":"subscribe"}\n')
                line = s.recv(65536).decode("utf-8").splitlines()[0]
                self.assertEqual(json.loads(line)["event"], "state")
                subs.append(s)

            # Wait for both subscribers to be registered
            deadline = time.monotonic() + 1.0
            while time.monotonic() < deadline:
                with server._sub_lock:
                    if len(server._subscribers) == 2:
                        break
                time.sleep(0.01)
            with server._sub_lock:
                self.assertEqual(len(server._subscribers), 2)

            # Third subscriber is rejected cleanly without replacing existing ones
            extra.settimeout(2.0)
            extra.connect(str(self.paths.socket_file))
            extra.sendall(b'{"cmd":"subscribe"}\n')
            resp = json.loads(extra.recv(65536).decode("utf-8").splitlines()[0])
            self.assertFalse(resp["ok"])
            self.assertIn("too many subscribers", resp["error"])
            with server._sub_lock:
                self.assertEqual(len(server._subscribers), 2)

            # Closing one subscriber frees a slot once the next broadcast detects EOF
            subs.pop(0).close()
            deadline = time.monotonic() + 1.5
            while time.monotonic() < deadline:
                server._broadcast_state(self.engine.get_state())
                with server._sub_lock:
                    if len(server._subscribers) == 1:
                        break
                time.sleep(0.02)
            with server._sub_lock:
                self.assertEqual(len(server._subscribers), 1)

            replacement.settimeout(2.0)
            replacement.connect(str(self.paths.socket_file))
            replacement.sendall(b'{"cmd":"subscribe"}\n')
            line = replacement.recv(65536).decode("utf-8").splitlines()[0]
            self.assertEqual(json.loads(line)["event"], "state")
        finally:
            for s in subs:
                s.close()
            extra.close()
            replacement.close()
            server.stop()

    def test_active_client_limit_enforced(self) -> None:
        server = EyeCareServer(self.paths.socket_file, self.engine, max_active_clients=2)
        server.start()
        holders: list[socket.socket] = []
        overflow = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        ok_client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            for _ in range(2):
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.settimeout(2.0)
                s.connect(str(self.paths.socket_file))
                holders.append(s)

            deadline = time.monotonic() + 1.0
            while time.monotonic() < deadline:
                with server._client_lock:
                    if server._active_clients == 2:
                        break
                time.sleep(0.01)
            with server._client_lock:
                self.assertEqual(server._active_clients, 2)

            # Third concurrent client is rejected immediately without blocking
            start = time.monotonic()
            overflow.settimeout(1.0)
            overflow.connect(str(self.paths.socket_file))
            resp = json.loads(overflow.recv(65536).decode("utf-8").splitlines()[0])
            self.assertLess(time.monotonic() - start, 0.5)
            self.assertFalse(resp["ok"])
            self.assertIn("too many concurrent connections", resp["error"])

            # Releasing holders allows normal RPC again
            for s in holders:
                s.close()
            holders.clear()
            deadline = time.monotonic() + 1.0
            while time.monotonic() < deadline:
                with server._client_lock:
                    if server._active_clients == 0:
                        break
                time.sleep(0.01)
            with server._client_lock:
                self.assertEqual(server._active_clients, 0)

            ok_client.settimeout(2.0)
            ok_client.connect(str(self.paths.socket_file))
            ok_client.sendall(b'{"cmd":"status"}\n')
            resp_ok = json.loads(ok_client.recv(65536).decode("utf-8").splitlines()[0])
            self.assertTrue(resp_ok["ok"])
        finally:
            for s in holders:
                s.close()
            overflow.close()
            ok_client.close()
            server.stop()

    def test_aggregate_subscriber_buffer_limit_evicts_largest_backlog(self) -> None:
        from backend.server import _Subscriber

        server = EyeCareServer(
            self.paths.socket_file,
            self.engine,
            max_subscribers=4,
            max_subscriber_buffer_bytes=16384,
            max_total_subscriber_buffer_bytes=20000,
        )
        # Prevent background flush loop from draining pre-filled buffers during the assertion
        server._stop.clear()
        pairs: list[tuple[socket.socket, socket.socket]] = [socket.socketpair() for _ in range(3)]
        try:
            slow_a = _Subscriber(conn=pairs[0][0], pending=bytearray(b"a" * 8000))
            slow_b = _Subscriber(conn=pairs[1][0], pending=bytearray(b"b" * 7000))
            healthy = _Subscriber(conn=pairs[2][0], pending=bytearray())
            with server._sub_lock:
                server._subscribers = [slow_a, slow_b, healthy]

            payload_state = self.engine.get_state()
            payload_state["padding"] = "x" * 3500
            server._broadcast_state(payload_state)

            with server._sub_lock:
                remaining = list(server._subscribers)
                total_pending = sum(len(s.pending) for s in remaining)

            self.assertLessEqual(total_pending, 20000)
            self.assertIn(healthy, remaining)
            self.assertTrue(slow_a.closed)
            self.assertFalse(slow_b.closed)
            self.assertGreater(len(healthy.pending), 0)
            self.assertEqual(len(remaining), 2)
        finally:
            for a, b in pairs:
                a.close()
                b.close()
            server.stop()


class TestPluginPackagingAndCli(unittest.TestCase):
    REPO_ROOT = Path(__file__).resolve().parent.parent

    def test_no_shell_install_scripts_remain(self) -> None:
        sh_files = [
            p for p in self.REPO_ROOT.rglob("*.sh") if ".git" not in p.parts
        ]
        self.assertEqual(sh_files, [], f"unexpected shell scripts: {sh_files}")
        self.assertTrue((self.REPO_ROOT / "manifest.json").is_file())
        self.assertFalse((self.REPO_ROOT / "systemd").exists())

    def test_cli_runs_directly_from_plugin_dir(self) -> None:
        cli = self.REPO_ROOT / "cli" / "eyecare"
        res_help = subprocess.run(
            ["python3", "-B", str(cli), "--help"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        self.assertEqual(res_help.returncode, 0, res_help.stderr)
        self.assertIn("daemon", res_help.stdout)

        res_un = subprocess.run(
            ["python3", "-B", str(cli), "uninstall"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        self.assertEqual(res_un.returncode, 0, res_un.stderr)
        self.assertIn("omarchy plugin remove io.github.hembramnishant50-glitch.omarchy-eyecare", res_un.stdout)


if __name__ == "__main__":
    unittest.main()
