"""Unix domain socket server with single-instance flock and live state push."""

from __future__ import annotations

import fcntl
import json
import logging
import os
import socket
import threading
from pathlib import Path
from typing import Any

from .engine import EyeCareEngine

log = logging.getLogger("eyecare.server")

MAX_REQUEST_BYTES = 64 * 1024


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

    def __init__(self, socket_path: Path, engine: EyeCareEngine):
        self.socket_path = Path(socket_path)
        self.engine = engine
        self._sock: socket.socket | None = None
        self._stop = threading.Event()
        self._accept_thread: threading.Thread | None = None
        self._sub_lock = threading.Lock()
        self._subscribers: list[socket.socket] = []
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
        self._accept_thread = threading.Thread(target=self._accept_loop, name="eyecare-ipc", daemon=True)
        self._accept_thread.start()
        log.info("IPC socket listening on %s", self.socket_path)

    def stop(self) -> None:
        self._stop.set()
        self.engine.remove_listener(self._broadcast_state)
        with self._sub_lock:
            for conn in self._subscribers:
                try:
                    conn.close()
                except OSError:
                    pass
            self._subscribers.clear()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._accept_thread is not None:
            self._accept_thread.join(timeout=2.0)
        try:
            if self.socket_path.exists():
                self.socket_path.unlink()
        except OSError:
            pass

    def _broadcast_state(self, snapshot: dict[str, Any]) -> None:
        payload = (json.dumps({"event": "state", "data": snapshot}, separators=(",", ":")) + "\n").encode("utf-8")
        dead: list[socket.socket] = []
        with self._sub_lock:
            for conn in self._subscribers:
                try:
                    conn.sendall(payload)
                except OSError:
                    dead.append(conn)
            for conn in dead:
                try:
                    self._subscribers.remove(conn)
                except ValueError:
                    pass
                try:
                    conn.close()
                except OSError:
                    pass

    def _accept_loop(self) -> None:
        while not self._stop.is_set() and self._sock is not None:
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            t = threading.Thread(target=self._handle_client, args=(conn,), daemon=True)
            t.start()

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
                # Keep socket open and push initial state + live updates
                conn.settimeout(None)
                initial = json.dumps({"event": "state", "data": self.engine.get_state()}, separators=(",", ":")) + "\n"
                conn.sendall(initial.encode("utf-8"))
                with self._sub_lock:
                    self._subscribers.append(conn)
                return

            result = self._dispatch(cmd, args)
            resp = json.dumps({"ok": True, "data": result}, separators=(",", ":")) + "\n"
            conn.sendall(resp.encode("utf-8"))
            conn.close()
        except Exception as exc:
            try:
                err = json.dumps({"ok": False, "error": str(exc)}, separators=(",", ":")) + "\n"
                conn.sendall(err.encode("utf-8"))
            except OSError:
                pass
            try:
                conn.close()
            except OSError:
                pass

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
