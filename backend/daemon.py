"""Omarchy EyeCare background daemon entry point."""

from __future__ import annotations

import logging
import signal
import sys
import threading

from .config import ensure_dirs, get_paths
from .database import EyeCareDatabase
from .engine import EyeCareEngine
from .server import EyeCareServer, SingleInstanceLock
from .system import LogindMonitor


def _setup_logging(log_file) -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    try:
        fh = logging.FileHandler(log_file, encoding="utf-8")
        handlers.append(fh)
    except OSError:
        pass
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
    )


def main() -> int:
    paths = get_paths()
    ensure_dirs(paths)
    _setup_logging(paths.log_file)
    log = logging.getLogger("eyecare.daemon")

    inst_lock = SingleInstanceLock(paths.lock_file)
    if not inst_lock.acquire():
        log.error("Another Omarchy EyeCare daemon instance is already running.")
        return 1

    stop_event = threading.Event()
    db = EyeCareDatabase(paths.db_file)
    engine = EyeCareEngine(paths=paths, db=db)
    server = EyeCareServer(paths.socket_file, engine)
    logind = LogindMonitor(on_sleep_change=engine.set_sleeping)

    def _handle_signal(signum, _frame) -> None:
        log.info("Received signal %s; shutting down cleanly.", signum)
        stop_event.set()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    # Optional GLib mainloop thread so logind PrepareForSleep D-Bus signals arrive
    glib_loop = None
    if logind.start():
        try:
            from gi.repository import GLib  # type: ignore[import-not-found]

            glib_loop = GLib.MainLoop()
            t = threading.Thread(target=glib_loop.run, name="eyecare-glib", daemon=True)
            t.start()
            log.info("systemd-logind sleep monitor active.")
        except Exception as exc:
            log.debug("GLib MainLoop unavailable: %s", exc)
            glib_loop = None

    try:
        server.start()
        log.info(
            "Omarchy EyeCare started (work=%ds break=%ds mode=%s).",
            engine.settings["work_duration"],
            engine.settings["break_duration"],
            engine.settings["break_mode"],
        )
        # Emit initial state immediately
        engine.tick()
        while not stop_event.wait(1.0):
            try:
                engine.tick()
            except Exception as exc:
                log.exception("Tick error: %s", exc)
    finally:
        logind.stop()
        if glib_loop is not None:
            try:
                glib_loop.quit()
            except Exception:
                pass
        server.stop()
        engine.shutdown()
        db.close()
        inst_lock.release()
        log.info("Omarchy EyeCare stopped cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
