"""SQLite storage with WAL mode, event-derived analytics, and midnight handling."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from .config import DEFAULT_SETTINGS, validate_settings

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    work_duration INTEGER NOT NULL,
    break_duration INTEGER NOT NULL,
    break_mode TEXT NOT NULL,
    auto_lock INTEGER NOT NULL,
    auto_pause_media INTEGER NOT NULL,
    idle_detection INTEGER NOT NULL,
    startup_enabled INTEGER NOT NULL,
    daily_goal INTEGER NOT NULL,
    extra_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS work_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    duration INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active'
);

CREATE INDEX IF NOT EXISTS idx_work_sessions_started ON work_sessions(started_at);

CREATE TABLE IF NOT EXISTS breaks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    duration INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    break_type TEXT NOT NULL DEFAULT 'scheduled'
);

CREATE INDEX IF NOT EXISTS idx_breaks_started ON breaks(started_at);

CREATE TABLE IF NOT EXISTS daily_statistics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL UNIQUE,
    total_work_time INTEGER NOT NULL DEFAULT 0,
    completed_breaks INTEGER NOT NULL DEFAULT 0,
    skipped_breaks INTEGER NOT NULL DEFAULT 0,
    missed_breaks INTEGER NOT NULL DEFAULT 0,
    total_break_time INTEGER NOT NULL DEFAULT 0
);
"""


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts)
        if dt.tzinfo is not None:
            dt = dt.astimezone()
        return dt
    except ValueError:
        return None


def _local_now() -> datetime:
    return datetime.now().astimezone()


def _day_bounds(target: date) -> tuple[datetime, datetime]:
    tz = _local_now().tzinfo
    start = datetime(target.year, target.month, target.day, 0, 0, 0, tzinfo=tz)
    end = start + timedelta(days=1)
    return start, end


def _overlap_seconds(
    start: datetime,
    end: datetime,
    win_start: datetime,
    win_end: datetime,
) -> int:
    s = max(start, win_start)
    e = min(end, win_end)
    if e <= s:
        return 0
    return int((e - s).total_seconds())


class EyeCareDatabase:
    """Thread-safe SQLite repository for EyeCare settings and event history."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            str(self.db_path),
            timeout=10.0,
            check_same_thread=False,
        )
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA_SQL)
            self._conn.commit()
            self._ensure_settings_row()

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.commit()
            finally:
                self._conn.close()

    # -------------------------------------------------------------- settings

    def _ensure_settings_row(self) -> None:
        row = self._conn.execute("SELECT id FROM settings WHERE id = 1").fetchone()
        if row is None:
            self._write_settings_unlocked(DEFAULT_SETTINGS)

    def _write_settings_unlocked(self, settings: dict[str, Any]) -> None:
        core_keys = {
            "work_duration",
            "break_duration",
            "break_mode",
            "auto_lock",
            "auto_pause_media",
            "idle_detection",
            "startup_enabled",
            "daily_goal",
        }
        extra = {k: v for k, v in settings.items() if k not in core_keys}
        self._conn.execute(
            """
            INSERT INTO settings (
                id, work_duration, break_duration, break_mode,
                auto_lock, auto_pause_media, idle_detection,
                startup_enabled, daily_goal, extra_json
            ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                work_duration = excluded.work_duration,
                break_duration = excluded.break_duration,
                break_mode = excluded.break_mode,
                auto_lock = excluded.auto_lock,
                auto_pause_media = excluded.auto_pause_media,
                idle_detection = excluded.idle_detection,
                startup_enabled = excluded.startup_enabled,
                daily_goal = excluded.daily_goal,
                extra_json = excluded.extra_json
            """,
            (
                int(settings["work_duration"]),
                int(settings["break_duration"]),
                str(settings["break_mode"]),
                1 if settings["auto_lock"] else 0,
                1 if settings["auto_pause_media"] else 0,
                1 if settings["idle_detection"] else 0,
                1 if settings["startup_enabled"] else 0,
                int(settings["daily_goal"]),
                json.dumps(extra, sort_keys=True),
            ),
        )
        self._conn.commit()

    def load_settings(self, fallback: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM settings WHERE id = 1").fetchone()
            if row is None:
                return validate_settings(fallback or DEFAULT_SETTINGS)
            extra: dict[str, Any] = {}
            try:
                parsed = json.loads(row["extra_json"] or "{}")
                if isinstance(parsed, dict):
                    extra = parsed
            except json.JSONDecodeError:
                extra = {}
            merged = dict(extra)
            merged.update(
                {
                    "work_duration": row["work_duration"],
                    "break_duration": row["break_duration"],
                    "break_mode": row["break_mode"],
                    "auto_lock": bool(row["auto_lock"]),
                    "auto_pause_media": bool(row["auto_pause_media"]),
                    "idle_detection": bool(row["idle_detection"]),
                    "startup_enabled": bool(row["startup_enabled"]),
                    "daily_goal": row["daily_goal"],
                }
            )
            return validate_settings(merged, base=fallback)

    def save_settings(self, settings: dict[str, Any]) -> dict[str, Any]:
        clean = validate_settings(settings)
        with self._lock:
            self._write_settings_unlocked(clean)
        return clean

    # --------------------------------------------------------- event logging

    def close_stale_sessions(self, ended_at: datetime | None = None) -> int:
        """Close any sessions left 'active' after a crash/unclean shutdown."""
        ts = ended_at or _local_now()
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, started_at, duration FROM work_sessions WHERE status = 'active'"
            ).fetchall()
            count = 0
            for row in rows:
                start = _parse_iso(row["started_at"])
                dur = max(0, int(row["duration"] or 0))
                end_iso = (start + timedelta(seconds=dur)).isoformat() if start else ts.isoformat()
                self._conn.execute(
                    "UPDATE work_sessions SET ended_at = ?, status = 'recovered' WHERE id = ?",
                    (end_iso, row["id"]),
                )
                count += 1
            brows = self._conn.execute(
                "SELECT id, started_at, duration FROM breaks WHERE status = 'active'"
            ).fetchall()
            for row in brows:
                start = _parse_iso(row["started_at"])
                dur = max(0, int(row["duration"] or 0))
                end_iso = (start + timedelta(seconds=dur)).isoformat() if start else ts.isoformat()
                self._conn.execute(
                    "UPDATE breaks SET ended_at = ?, status = 'missed' WHERE id = ?",
                    (end_iso, row["id"]),
                )
            self._conn.commit()
            return count

    def start_work_session(self, started_at: datetime | None = None) -> int:
        ts = started_at or _local_now()
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO work_sessions (started_at, ended_at, duration, status) VALUES (?, NULL, 0, 'active')",
                (ts.isoformat(),),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def update_work_session(
        self,
        session_id: int,
        duration_seconds: int,
        status: str = "active",
        ended_at: datetime | None = None,
    ) -> None:
        dur = max(0, int(duration_seconds))
        with self._lock:
            end_iso = ended_at.isoformat() if ended_at else None
            self._conn.execute(
                "UPDATE work_sessions SET duration = ?, status = ?, ended_at = COALESCE(?, ended_at) WHERE id = ?",
                (dur, status, end_iso, session_id),
            )
            self._conn.commit()
        if ended_at is not None:
            self.refresh_daily_cache(ended_at.date())

    def record_work_session(
        self,
        started_at: datetime,
        ended_at: datetime,
        duration_seconds: int,
        status: str = "completed",
    ) -> int:
        dur = max(0, int(duration_seconds))
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO work_sessions (started_at, ended_at, duration, status) VALUES (?, ?, ?, ?)",
                (started_at.isoformat(), ended_at.isoformat(), dur, status),
            )
            self._conn.commit()
            row_id = int(cur.lastrowid)
        # Refresh every calendar day touched (handles midnight crossing)
        cur_day = started_at.date()
        end_day = ended_at.date()
        while cur_day <= end_day:
            self.refresh_daily_cache(cur_day)
            cur_day += timedelta(days=1)
        return row_id

    def record_break(
        self,
        started_at: datetime,
        ended_at: datetime,
        duration_seconds: int,
        status: str,
        break_type: str = "scheduled",
    ) -> int:
        if status not in ("completed", "skipped", "missed", "active"):
            status = "missed"
        dur = max(0, int(duration_seconds))
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO breaks (started_at, ended_at, duration, status, break_type) VALUES (?, ?, ?, ?, ?)",
                (started_at.isoformat(), ended_at.isoformat(), dur, status, break_type),
            )
            self._conn.commit()
            row_id = int(cur.lastrowid)
        cur_day = started_at.date()
        end_day = ended_at.date()
        while cur_day <= end_day:
            self.refresh_daily_cache(cur_day)
            cur_day += timedelta(days=1)
        return row_id

    # ------------------------------------------------------------ statistics

    def compute_day_stats(
        self,
        target: date,
        now: datetime | None = None,
        daily_goal: int = 15,
    ) -> dict[str, Any]:
        """Compute exact statistics for `target` directly from recorded events."""
        ref_now = now or _local_now()
        win_start, win_end = _day_bounds(target)
        # Look back 2 days to catch sessions/breaks spanning midnight
        fetch_start = (win_start - timedelta(days=2)).isoformat()
        fetch_end = (win_end + timedelta(days=1)).isoformat()

        total_work = 0
        longest_session = 0
        hourly_work = [0] * 24
        hourly_breaks = [0] * 24
        completed_breaks = 0
        skipped_breaks = 0
        missed_breaks = 0
        total_break_time = 0
        timeline: list[dict[str, Any]] = []

        with self._lock:
            ws_rows = self._conn.execute(
                """
                SELECT id, started_at, ended_at, duration, status
                FROM work_sessions
                WHERE started_at >= ? AND started_at < ?
                ORDER BY started_at ASC
                """,
                (fetch_start, fetch_end),
            ).fetchall()

            br_rows = self._conn.execute(
                """
                SELECT id, started_at, ended_at, duration, status, break_type
                FROM breaks
                WHERE started_at >= ? AND started_at < ?
                ORDER BY started_at ASC
                """,
                (fetch_start, fetch_end),
            ).fetchall()

        for row in ws_rows:
            s = _parse_iso(row["started_at"])
            if s is None:
                continue
            tracked_dur = max(0, int(row["duration"] or 0))
            if row["ended_at"]:
                e = _parse_iso(row["ended_at"]) or s
            elif row["status"] == "active":
                e = max(s, ref_now)
            else:
                e = s + timedelta(seconds=tracked_dur)

            wall_span = max(0, (e - s).total_seconds())
            overlap_wall = _overlap_seconds(s, e, win_start, win_end)
            if overlap_wall <= 0:
                continue

            # Scale tracked active duration proportionally when a session spans midnight
            # so paused/idle gaps aren't counted as work time.
            if wall_span > 0:
                ratio = min(1.0, tracked_dur / wall_span) if tracked_dur <= wall_span else 1.0
                active_overlap = int(round(overlap_wall * ratio)) if row["status"] != "active" else min(tracked_dur, overlap_wall)
            else:
                active_overlap = 0

            # Wait: for a session fully inside today, use exact tracked_dur
            if s >= win_start and e <= win_end:
                active_overlap = tracked_dur

            total_work += active_overlap
            if active_overlap > longest_session:
                longest_session = active_overlap

            # Distribute across hourly buckets proportionally
            if active_overlap > 0:
                cs = max(s, win_start)
                ce = min(e, win_end)
                span_total = max(1.0, (ce - cs).total_seconds())
                for hour in range(24):
                    hs = win_start + timedelta(hours=hour)
                    he = hs + timedelta(hours=1)
                    hov = _overlap_seconds(cs, ce, hs, he)
                    if hov > 0:
                        hourly_work[hour] += int(round(active_overlap * (hov / span_total)))

            if s >= win_start and s < win_end:
                timeline.append(
                    {
                        "time": s.strftime("%H:%M"),
                        "iso": s.isoformat(),
                        "kind": "work",
                        "status": row["status"],
                        "duration": active_overlap,
                    }
                )

        for row in br_rows:
            s = _parse_iso(row["started_at"])
            if s is None:
                continue
            e = _parse_iso(row["ended_at"]) or s
            dur = max(0, int(row["duration"] or 0))
            status = row["status"]

            # Count break on the day it ends if crossing midnight, else day it starts
            # (or started_at within window). Ensure single-counting per break.
            event_day = e.date() if (e.date() != s.date() and row["status"] == "completed") else s.date()
            if event_day != target:
                continue

            if status == "completed":
                completed_breaks += 1
                total_break_time += dur
            elif status == "skipped":
                skipped_breaks += 1
            elif status == "missed":
                missed_breaks += 1

            hour_idx = min(23, max(0, (e if event_day == e.date() else s).hour))
            if status == "completed":
                hourly_breaks[hour_idx] += 1

            timeline.append(
                {
                    "time": s.strftime("%H:%M"),
                    "iso": s.isoformat(),
                    "kind": "break",
                    "status": status,
                    "break_type": row["break_type"],
                    "duration": dur,
                }
            )

        timeline.sort(key=lambda item: item["iso"])

        total_scheduled = completed_breaks + skipped_breaks + missed_breaks
        compliance = round((completed_breaks / total_scheduled) * 100.0, 1) if total_scheduled > 0 else 0.0

        if total_work == 0 and total_scheduled == 0:
            health_status = "No Activity"
        elif total_scheduled == 0:
            health_status = "Good"
        elif compliance >= 80.0:
            health_status = "Excellent"
        elif compliance >= 50.0:
            health_status = "Good"
        else:
            health_status = "Needs Improvement"

        goal = max(1, int(daily_goal))
        return {
            "date": target.isoformat(),
            "total_work_time": total_work,
            "completed_breaks": completed_breaks,
            "skipped_breaks": skipped_breaks,
            "missed_breaks": missed_breaks,
            "total_break_time": total_break_time,
            "longest_session": longest_session,
            "compliance": compliance,
            "daily_goal": goal,
            "goal_progress": min(1.0, completed_breaks / goal),
            "health_status": health_status,
            "hourly_work": hourly_work,
            "hourly_breaks": hourly_breaks,
            "timeline": timeline[-120:],
        }

    def refresh_daily_cache(self, target: date, now: datetime | None = None) -> dict[str, Any]:
        stats = self.compute_day_stats(target, now=now)
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO daily_statistics (
                    date, total_work_time, completed_breaks,
                    skipped_breaks, missed_breaks, total_break_time
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(date) DO UPDATE SET
                    total_work_time = excluded.total_work_time,
                    completed_breaks = excluded.completed_breaks,
                    skipped_breaks = excluded.skipped_breaks,
                    missed_breaks = excluded.missed_breaks,
                    total_break_time = excluded.total_break_time
                """,
                (
                    stats["date"],
                    stats["total_work_time"],
                    stats["completed_breaks"],
                    stats["skipped_breaks"],
                    stats["missed_breaks"],
                    stats["total_break_time"],
                ),
            )
            self._conn.commit()
        return stats

    def compute_range_analytics(
        self,
        start_date: date,
        end_date: date,
        now: datetime | None = None,
        daily_goal: int = 15,
    ) -> dict[str, Any]:
        """Compute aggregate analytics and daily breakdown across [start_date, end_date]."""
        if end_date < start_date:
            start_date, end_date = end_date, start_date
        # Guard against huge ranges
        if (end_date - start_date).days > 365:
            start_date = end_date - timedelta(days=365)

        days: list[dict[str, Any]] = []
        total_work = 0
        total_completed = 0
        total_skipped = 0
        total_missed = 0
        total_break_time = 0
        longest_session = 0
        active_days = 0

        cur = start_date
        while cur <= end_date:
            ds = self.compute_day_stats(cur, now=now, daily_goal=daily_goal)
            days.append(
                {
                    "date": ds["date"],
                    "label": cur.strftime("%a") if (end_date - start_date).days <= 7 else cur.strftime("%m/%d"),
                    "total_work_time": ds["total_work_time"],
                    "completed_breaks": ds["completed_breaks"],
                    "skipped_breaks": ds["skipped_breaks"],
                    "missed_breaks": ds["missed_breaks"],
                    "total_break_time": ds["total_break_time"],
                    "compliance": ds["compliance"],
                    "longest_session": ds["longest_session"],
                }
            )
            total_work += ds["total_work_time"]
            total_completed += ds["completed_breaks"]
            total_skipped += ds["skipped_breaks"]
            total_missed += ds["missed_breaks"]
            total_break_time += ds["total_break_time"]
            if ds["longest_session"] > longest_session:
                longest_session = ds["longest_session"]
            if ds["total_work_time"] > 0 or ds["completed_breaks"] > 0:
                active_days += 1
            cur += timedelta(days=1)

        total_scheduled = total_completed + total_skipped + total_missed
        avg_compliance = round((total_completed / total_scheduled) * 100.0, 1) if total_scheduled > 0 else 0.0
        avg_break_dur = round(total_break_time / total_completed, 1) if total_completed > 0 else 0.0
        num_days = max(1, len(days))
        daily_avg_work = round(total_work / (active_days if active_days > 0 else num_days))

        return {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "num_days": len(days),
            "active_days": active_days,
            "total_work_time": total_work,
            "total_breaks": total_completed,
            "total_skipped": total_skipped,
            "total_missed": total_missed,
            "total_break_time": total_break_time,
            "avg_break_duration": avg_break_dur,
            "compliance": avg_compliance,
            "longest_session": longest_session,
            "daily_avg_work": daily_avg_work,
            "days": days,
        }

    # -------------------------------------------------------- destructive ops

    def reset_day(self, target: date) -> None:
        win_start, win_end = _day_bounds(target)
        s_iso = win_start.isoformat()
        e_iso = win_end.isoformat()
        with self._lock:
            self._conn.execute(
                "DELETE FROM work_sessions WHERE started_at >= ? AND started_at < ?",
                (s_iso, e_iso),
            )
            self._conn.execute(
                "DELETE FROM breaks WHERE started_at >= ? AND started_at < ?",
                (s_iso, e_iso),
            )
            self._conn.execute("DELETE FROM daily_statistics WHERE date = ?", (target.isoformat(),))
            self._conn.commit()

    def clear_history(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM work_sessions")
            self._conn.execute("DELETE FROM breaks")
            self._conn.execute("DELETE FROM daily_statistics")
            self._conn.commit()
