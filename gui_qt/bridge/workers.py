"""
Background work for the Qt interface.

`run_task(fn, ...)` runs `fn(ctx)` on Qt's global thread pool. The
callbacks (on_done / on_failed / on_progress) are always invoked on the
thread that called run_task (the UI thread): results travel through a
queued signal of a small relay QObject living there. `ctx.progress(x)`
reports progress, `ctx.cancelled()` tells the function to stop.
"""

import threading
import traceback

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot

from core.logger import logger

_alive: set = set()   # relays of running tasks (keeps them from being collected)


class TaskContext:
    def __init__(self, relay: "_Relay"):
        self._relay = relay
        self._cancel = threading.Event()

    def progress(self, value) -> None:
        if not self._cancel.is_set():
            _safe_emit(self._relay.progressed, value)

    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def event(self) -> threading.Event:
        """Set when the task is cancelled (for code that waits on an Event)."""
        return self._cancel


def _safe_emit(signal, value) -> None:
    # The relay can be gone when the app quits while a task still runs.
    try:
        signal.emit(value)
    except RuntimeError:
        pass


class _Relay(QObject):
    finished_ok = Signal(object)
    failed = Signal(str)
    progressed = Signal(object)

    def __init__(self, on_done, on_failed, on_progress):
        super().__init__()
        self._on_done, self._on_failed, self._on_progress = on_done, on_failed, on_progress
        self.ctx = TaskContext(self)
        conn = Qt.ConnectionType.QueuedConnection
        self.finished_ok.connect(self._done, conn)
        self.failed.connect(self._fail, conn)
        self.progressed.connect(self._progress, conn)

    @Slot(object)
    def _done(self, value):
        _alive.discard(self)
        if self._on_done and not self.ctx.cancelled():
            self._on_done(value)

    @Slot(str)
    def _fail(self, message):
        _alive.discard(self)
        if self._on_failed and not self.ctx.cancelled():
            self._on_failed(message)

    @Slot(object)
    def _progress(self, value):
        if self._on_progress and not self.ctx.cancelled():
            self._on_progress(value)


class _Runnable(QRunnable):
    def __init__(self, fn, relay: _Relay):
        super().__init__()
        self.setAutoDelete(True)
        self._fn, self._relay = fn, relay

    def run(self):
        try:
            value = self._fn(self._relay.ctx)
        except Exception as exc:  # reported to the UI, never crashes the pool
            logger.error("Background task failed: %s\n%s", exc, traceback.format_exc())
            _safe_emit(self._relay.failed, str(exc) or exc.__class__.__name__)
        else:
            _safe_emit(self._relay.finished_ok, value)


def run_task(fn, on_done=None, on_failed=None, on_progress=None) -> TaskContext:
    relay = _Relay(on_done, on_failed, on_progress)
    _alive.add(relay)
    QThreadPool.globalInstance().start(_Runnable(fn, relay))
    return relay.ctx


def cancel_all() -> None:
    """On quit: ask every running task to stop and drop their results."""
    for relay in list(_alive):
        relay.ctx.cancel()


def wait_for_tasks(app=None, timeout_ms: int = 10000) -> bool:
    """Tests/tools: wait until the pool is idle and deliver pending results."""
    done = QThreadPool.globalInstance().waitForDone(timeout_ms)
    if app is not None:
        for _ in range(5):
            app.processEvents()
    return done
