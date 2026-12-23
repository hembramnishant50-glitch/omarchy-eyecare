"""Unix domain socket server with single-instance flock and live state push."""

from __future__ import annotations

import errno
import fcntl
import json
import logging
import os
import socket
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .engine import EyeCareEngine

log = logging.getLogger("eyecare.server")

MAX_REQUEST_BYTES = 64 * 1024
MAX_ACTIVE_CLIENTS = 32
MAX_SUBSCRIBERS = 16
MAX_SUBSCRIBER_BUFFER_BYTES = 128 * 1024
MAX_TOTAL_SUBSCRIBER_BUFFER_BYTES = 1024 * 1024
SUBSCRIBER_WRITE_TIMEOUT = 1.0
INITIAL_WRITE_TIMEOUT = 1.0


@dataclass
class _Subscriber:
    """Non-blocking push subscriber with bounded unsent buffer."""

    conn: socket.socket
    pending: bytearray = field(default_factory=bytearray)
    stalled_since: float | None = None
    closed: bool = False


class SingleInstanceLock:
    """Prevents duplicate EyeCare daemon processes using flock."""

    def __init__(self, lock_path: Path):
        self.lock_path = lock_path
        self._fd: int | None = None

    def acquire(self) -> bool:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(self.lock_path), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.ftruncate(fd, 0)
            os.write(fd, f"{os.getpid()}\n".encode("ascii"))
            self._fd = fd
            return True
        except BlockingIOError:
            os.close(fd)
            return False

    def release(self) -> None:
        if self._fd is not None:
            try:
                fcntl.flock(self._fd, fcntl.LOCK_UN)
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None


class EyeCareServer:
    """Newline-delimited JSON RPC and streaming server over AF_UNIX."""

    def __init__(
        self,
        socket_path: Path,
        engine: EyeCareEngine,
        *,
        max_active_clients: int = MAX_ACTIVE_CLIENTS,
        max_subscribers: int = MAX_SUBSCRIBERS,
        max_subscriber_buffer_bytes: int = MAX_SUBSCRIBER_BUFFER_BYTES,
        max_total_subscriber_buffer_bytes: int = MAX_TOTAL_SUBSCRIBER_BUFFER_BYTES,
        subscriber_write_timeout: float = SUBSCRIBER_WRITE_TIMEOUT,
        initial_write_timeout: float = INITIAL_WRITE_TIMEOUT,
    ):
        self.socket_path = Path(socket_path)
        self.engine = engine
        self._max_active_clients = max(1, int(max_active_clients))
        self._max_subscribers = max(1, int(max_subscribers))
        self._max_sub_buffer = max(1024, int(max_subscriber_buffer_bytes))
        self._max_total_sub_buffer = max(self._max_sub_buffer, int(max_total_subscriber_buffer_bytes))
        self._sub_write_timeout = max(0.05, float(subscriber_write_timeout))
        self._initial_write_timeout = max(0.05, float(initial_write_timeout))
        self._sock: socket.socket | None = None
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._accept_thread: threading.Thread | None = None
        self._broadcast_thread: threading.Thread | None = None
        self._client_lock = threading.Lock()
        self._active_clients = 0
        self._sub_lock = threading.Lock()
        self._pending_subscribers = 0
        self._subscribers: list[_Subscriber] = []
        self.engine.add_listener(self._broadcast_state)

    def start(self) -> None:
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        if self.socket_path.exists():
            try:
                self.socket_path.unlink()
            except OSError:
                pass
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(self.socket_path))
        os.chmod(self.socket_path, 0o600)
        sock.listen(16)
        sock.settimeout(0.5)
        self._sock = sock
        self._stop.clear()
        self._wake.clear()
        self._broadcast_thread = threading.Thread(target=self._broadcast_loop, name="eyecare-broadcast", daemon=True)
        self._broadcast_thread.start()
        self._accept_thread = threading.Thread(target=self._accept_loop, name="eyecare-ipc", daemon=True)
        self._accept_thread.start()
        log.info("IPC socket listening on %s", self.socket_path)

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        self.engine.remove_listener(self._broadcast_state)
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        with self._sub_lock:
            to_close = list(self._subscribers)
            self._subscribers.clear()
        for sub in to_close:
            self._close_subscriber(sub)
        if self._broadcast_thread is not None:
            self._broadcast_thread.join(timeout=2.0)
            self._broadcast_thread = None
        if self._accept_thread is not None:
            self._accept_thread.join(timeout=2.0)
            self._accept_thread = None
        try:
            if self.socket_path.exists():
                self.socket_path.unlink()
        except OSError:
            pass

    @staticmethod
    def _close_subscriber(sub: _Subscriber) -> None:
        sub.closed = True
        sub.pending.clear()
        try:
            sub.conn.close()
        except OSError:
            pass

    @staticmethod
    def _reject_connection(conn: socket.socket, message: str) -> None:
        """Send a best-effort non-blocking error reply and close the socket."""
        try:
            conn.setblocking(False)
            payload = (json.dumps({"ok": False, "error": message}, separators=(",", ":")) + "\n").encode("utf-8")
            conn.send(payload)
        except OSError:
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def _broadcast_state(self, snapshot: dict[str, Any]) -> None:
        """Enqueue state update without doing blocking socket I/O in engine callback."""
        if self._stop.is_set():
            return
        payload = (json.dumps({"event": "state", "data": snapshot}, separators=(",", ":")) + "\n").encode("utf-8")
        if len(payload) > self._max_sub_buffer or len(payload) > self._max_total_sub_buffer:
            log.warning(
                "Skipping state broadcast of %d bytes (exceeds buffer limit %d/%d)",
                len(payload),
                self._max_sub_buffer,
                self._max_total_sub_buffer,
            )
            return
        dropped: list[_Subscriber] = []
        with self._sub_lock:
            if not self._subscribers:
                return
            keep: list[_Subscriber] = []
            for sub in self._subscribers:
                if sub.closed:
                    dropped.append(sub)
                    continue
                if len(sub.pending) + len(payload) > self._max_sub_buffer:
                    log.debug("Dropping slow subscriber (pending buffer exceeded %d bytes)", self._max_sub_buffer)
                    dropped.append(sub)
                    continue
                keep.append(sub)

            total_pending = sum(len(s.pending) for s in keep)
            while keep and (total_pending + len(keep) * len(payload) > self._max_total_sub_buffer):
                # Evict the subscriber with the largest backlog first (oldest on ties)
                worst_idx = max(range(len(keep)), key=lambda i: (len(keep[i].pending), -i))
                victim = keep.pop(worst_idx)
                total_pending -= len(victim.pending)
                log.debug(
                    "Dropping subscriber to enforce aggregate buffer ceiling (%d bytes)",
                    self._max_total_sub_buffer,
                )
                dropped.append(victim)

            for sub in keep:
                sub.pending.extend(payload)
            self._subscribers = keep
            should_wake = bool(keep)
        for sub in dropped:
            self._close_subscriber(sub)
        if should_wake:
            self._wake.set()

    def _flush_subscribers(self) -> bool:
        """Attempt non-blocking writes for all subscribers; return True if any data remains."""
        now = time.monotonic()
        has_pending = False
        dropped: list[_Subscriber] = []

        with self._sub_lock:
            keep: list[_Subscriber] = []
            for sub in self._subscribers:
                if sub.closed:
                    dropped.append(sub)
                    continue
                if not sub.pending:
                    keep.append(sub)
                    continue

                dead = False
                while sub.pending:
                    try:
                        sent = sub.conn.send(sub.pending)
                    except BlockingIOError:
                        if sub.stalled_since is None:
                            sub.stalled_since = now
                        elif (now - sub.stalled_since) >= self._sub_write_timeout:
                            log.debug("Dropping stalled subscriber after %.2fs", now - sub.stalled_since)
                            dead = True
                        break
                    except OSError as exc:
                        if exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                            if sub.stalled_since is None:
                                sub.stalled_since = now
                            elif (now - sub.stalled_since) >= self._sub_write_timeout:
                                log.debug("Dropping stalled subscriber after %.2fs", now - sub.stalled_since)
                                dead = True
                            break
                        dead = True
                        break
                    if sent <= 0:
                        dead = True
                        break
                    del sub.pending[:sent]
                    sub.stalled_since = None

                if dead:
                    dropped.append(sub)
                else:
                    if sub.pending:
                        has_pending = True
                    keep.append(sub)
            self._subscribers = keep

        for sub in dropped:
            self._close_subscriber(sub)
        return has_pending

    def _broadcast_loop(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            has_pending = self._flush_subscribers()
            if self._stop.is_set():
                break
            if has_pending:
                self._wake.wait(timeout=min(0.1, self._sub_write_timeout / 4.0))
            else:
                self._wake.wait()

    def _accept_loop(self) -> None:
        while not self._stop.is_set() and self._sock is not None:
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with self._client_lock:
                if self._active_clients >= self._max_active_clients:
                    reject = True
                else:
                    self._active_clients += 1
                    reject = False
            if reject:
                log.debug("Rejecting client connection (active limit %d reached)", self._max_active_clients)
                self._reject_connection(conn, "too many concurrent connections")
                continue
            try:
                t = threading.Thread(target=self._handle_client, args=(conn,), daemon=True)
                t.start()
            except Exception as exc:
                log.debug("Failed to start client thread: %s", exc)
                with self._client_lock:
                    self._active_clients -= 1
                self._reject_connection(conn, "server busy")

    def _handle_client(self, conn: socket.socket) -> None:
        try:
            conn.settimeout(5.0)
            chunks = bytearray()
            while b"\n" not in chunks and len(chunks) < MAX_REQUEST_BYTES:
                part = conn.recv(4096)
                if not part:
                    break
                chunks.extend(part)
            if not chunks:
                conn.close()
                return
            line = chunks.split(b"\n", 1)[0].decode("utf-8", errors="replace")
            req = json.loads(line)
            if not isinstance(req, dict):
                raise ValueError("request must be a JSON object")

            cmd = str(req.get("cmd", "status")).strip().lower()
            args = req.get("args") if isinstance(req.get("args"), dict) else {}

            if cmd == "subscribe":
                pending_reserved = False
                sub: _Subscriber | None = None
                try:
                    with self._sub_lock:
                        if self._stop.is_set():
                            conn.close()
                            return
                        if len(self._subscribers) + self._pending_subscribers >= self._max_subscribers:
                            raise RuntimeError(f"too many subscribers (max {self._max_subscribers})")
                        self._pending_subscribers += 1
                        pending_reserved = True

                    initial = (
                        json.dumps({"event": "state", "data": self.engine.get_state()}, separators=(",", ":")) + "\n"
                    ).encode("utf-8")
                    conn.settimeout(self._initial_write_timeout)
                    conn.sendall(initial)
                    conn.setblocking(False)
                    sub = _Subscriber(conn=conn)
                    registered = False
                    with self._sub_lock:
                        if pending_reserved:
                            self._pending_subscribers -= 1
                            pending_reserved = False
                        if not self._stop.is_set() and len(self._subscribers) < self._max_subscribers:
                            self._subscribers.append(sub)
                            registered = True
                    if not registered:
                        self._close_subscriber(sub)
                    return
                except Exception:
                    if sub is not None:
                        self._close_subscriber(sub)
                    raise
                finally:
                    if pending_reserved:
                        with self._sub_lock:
                            self._pending_subscribers -= 1

            result = self._dispatch(cmd, args)
            resp = json.dumps({"ok": True, "data": result}, separators=(",", ":")) + "\n"
            conn.sendall(resp.encode("utf-8"))
            conn.close()
        except Exception as exc:
            try:
                conn.settimeout(self._initial_write_timeout)
                err = json.dumps({"ok": False, "error": str(exc)}, separators=(",", ":")) + "\n"
                conn.sendall(err.encode("utf-8"))
            except OSError:
                pass
            try:
                conn.close()
            except OSError:
                pass
        finally:
            with self._client_lock:
                self._active_clients -= 1

    def _dispatch(self, cmd: str, args: dict[str, Any]) -> Any:
        if cmd == "status" or cmd == "ping":
            return self.engine.get_state()
        if cmd == "break" or cmd == "start_break":
            return self.engine.start_break(
                break_type=str(args.get("type", "manual")),
                force_overlay=bool(args.get("force_overlay", True)),
            )
        if cmd == "complete_break":
            return self.engine.complete_break()
        if cmd == "skip" or cmd == "skip_break":
            return self.engine.skip_break(reason=str(args.get("reason", "skipped")))
        if cmd == "postpone":
            sec = args.get("seconds")
            return self.engine.postpone_break(int(sec) if sec is not None else None)
        if cmd == "extend_break":
            sec = int(args.get("seconds", 20))
            return self.engine.extend_break(sec)
        if cmd == "pause":
            return self.engine.pause_monitoring()
        if cmd == "resume":
            return self.engine.resume_monitoring()
        if cmd == "toggle_pause":
            if self.engine.manual_paused:
                return self.engine.resume_monitoring()
            return self.engine.pause_monitoring()
        if cmd == "restart_timer":
            return self.engine.restart_work_timer()
        if cmd == "idle":
            return self.engine.set_idle(bool(args.get("idle", False)))
        if cmd == "locked":
            return self.engine.set_locked(bool(args.get("locked", False)))
        if cmd == "settings":
            return self.engine.update_settings(args)
        if cmd == "analytics":
            return self.engine.get_analytics(
                range_name=str(args.get("range", "7d")),
                start_iso=str(args.get("start", "")),
                end_iso=str(args.get("end", "")),
            )
        if cmd == "test_notification":
            ok = self.engine.notifier.notify(
                "Omarchy EyeCare",
                "Notifications are working! You'll get gentle reminders before breaks.",
                urgency="normal",
            )
            if self.engine.settings.get("sound_enabled", True):
                self.engine.notifier.play_sound("warning")
            return {"sent": ok}
        if cmd == "media":
            return self.engine.media.list_status()
        if cmd == "media_pause":
            paused = self.engine.media.pause_active(
                mute_fallback=bool(self.engine.settings.get("media_mute_fallback", True))
            )
            self.engine.paused_media_names = paused
            self.engine._emit_state(force_disk=True)
            return {"paused": paused}
        if cmd == "media_resume":
            resumed = self.engine.media.resume_paused(resume_mpris=True)
            self.engine.paused_media_names = []
            self.engine._emit_state(force_disk=True)
            return {"resumed": resumed}
        if cmd == "media_toggle_player":
            res = self.engine.media.toggle_player(str(args.get("bus_name", "")))
            return res
        if cmd == "reset_today":
            return self.engine.reset_today_stats()
        if cmd == "clear_history":
            return self.engine.clear_all_history()
        raise ValueError(f"unknown command: {cmd}")
