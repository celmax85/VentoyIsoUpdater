"""
Global download queue: one download at a time, the others wait.

Built on core.downloader.download_resumable: pause keeps the ".part" file
and resumes it with an HTTP Range request, a lost connection is retried
automatically (5 s, 10 s, 20 s, 30 s, then every minute), the rate limit
can change while a download runs. The UI only sees `model` (one row per
download), `current` (what the sidebar card shows) and a few slots.

`fetch` (the function doing the actual download) is injectable: tests and
the demo use a local fake.
"""

import itertools
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

import core.preferences as prefs
from core.downloader import (
    DownloadCancelled, DownloadError, DownloadInterrupted, NotEnoughSpace,
    RateLimiter, ReceivedDigest, download_resumable, partial_path,
)
from core.logger import logger
from gui_qt.bridge.listmodel import DictListModel
from gui_qt.bridge.workers import run_task

# queued: waiting its turn · running · paused (by the user) · waiting: the
# connection was lost, retried at retryAt · done · failed
STATES = ("queued", "running", "paused", "waiting", "done", "failed")
ACTIVE = ("queued", "running", "paused", "waiting")
RETRY_DELAYS = (5, 10, 20, 30, 60)
MAX_RETRIES = 12
PROGRESS_EVERY = 0.2   # s between two progress updates sent to the UI


def _remove(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


class DownloadListModel(DictListModel):
    ROLES = ("downloadId", "name", "distroId", "logo", "doneBytes", "totalBytes",
             "speed", "etaSeconds", "state", "error", "errorKind", "retryAt",
             "destPath", "replaces", "driveId", "verified")


@dataclass
class Job:
    id: int
    name: str
    url: str
    dest_path: str
    distro_id: str = ""
    logo: str = ""
    total: float = 0.0
    checksum: str = ""
    checksum_type: str = ""
    replaces: str = ""          # path of the version this download replaces
    old_version: str = ""
    drive_id: str = ""
    after: Optional[Callable[[str], None]] = None   # runs in the worker once done
    state: str = "queued"
    done: float = 0.0
    speed: float = 0.0
    error: str = ""
    error_kind: str = ""        # network | space | checksum | http | disk
    retries: int = 0
    retry_at: float = 0.0
    final_path: str = ""
    ctx: object = None
    discard: bool = False       # cancelled: the worker removes its .part file
    idle: threading.Event = field(default_factory=threading.Event)
    samples: list = field(default_factory=list)
    received: ReceivedDigest = field(default_factory=ReceivedDigest)

    def __post_init__(self):
        self.idle.set()

    def row(self) -> dict:
        eta = -1
        if self.state == "running" and self.speed > 0 and self.total > 0:
            eta = int(max(0.0, self.total - self.done) / self.speed)
        return {
            "downloadId": self.id, "name": self.name, "distroId": self.distro_id,
            "logo": self.logo, "doneBytes": float(self.done), "totalBytes": float(self.total),
            "speed": float(self.speed if self.state == "running" else 0.0), "etaSeconds": eta,
            "state": self.state, "error": self.error, "errorKind": self.error_kind,
            "retryAt": self.retry_at * 1000.0, "destPath": self.dest_path,
            "replaces": self.replaces, "driveId": self.drive_id,
            "verified": bool(self.checksum),
        }


class DownloadQueue(QObject):
    changed = Signal()
    finished = Signal("QVariantMap")   # a download completed (see _finished_info)
    failed = Signal("QVariantMap")

    def __init__(self, fetch: Optional[Callable] = None, clock: Callable[[], float] = time.time,
                 parent=None):
        super().__init__(parent)
        self._fetch = fetch or download_resumable
        self._clock = clock
        self._model = DownloadListModel(self)
        self._ids = itertools.count(1)
        self._jobs: list[Job] = []
        self._held = False   # the whole queue is paused (sidebar card / tray)
        self._rate_limit = int(prefs.get("download_rate_limit") or 0)
        self._limiter = RateLimiter(self._rate_limit)
        self._retry_timer = QTimer(self)
        self._retry_timer.setSingleShot(True)
        self._retry_timer.timeout.connect(self._pump)

    # -- adding ------------------------------------------------------------------------
    def enqueue(self, name: str, url: str, dest_path: str, **kw) -> int:
        """Adds a download (ignored if the same file is already queued)."""
        for job in self._jobs:
            if job.dest_path == dest_path and job.state in ACTIVE:
                return job.id
        job = Job(id=next(self._ids), name=name, url=url, dest_path=dest_path, **kw)
        self._jobs.append(job)
        logger.info("Download queued: %s -> %s", url, dest_path)
        self._publish()
        self._pump()
        return job.id

    def add(self, name: str, distro_id: str = "", logo: str = "", total_bytes: float = 0) -> int:
        """A display-only row (demo): never started."""
        job = Job(id=next(self._ids), name=name, url="", dest_path="", distro_id=distro_id,
                  logo=logo, total=float(total_bytes))
        self._jobs.append(job)
        self._publish()
        return job.id

    def update(self, item_id: int, **values) -> None:
        """Demo / tests: sets row values directly."""
        job = self._job(item_id)
        if job is None:
            return
        if "state" in values and values["state"] not in STATES:
            raise ValueError(values["state"])
        names = {"doneBytes": "done", "totalBytes": "total", "speed": "speed",
                 "state": "state", "error": "error", "etaSeconds": None}
        for key, value in values.items():
            if names.get(key):
                setattr(job, names[key], value)
        self._publish()

    def remove(self, item_id: int) -> None:
        self._jobs = [j for j in self._jobs if j.id != item_id]
        self._publish()

    # -- engine ------------------------------------------------------------------------
    def _job(self, item_id) -> Optional[Job]:
        return next((j for j in self._jobs if j.id == item_id), None)

    def _running(self) -> Optional[Job]:
        return next((j for j in self._jobs if j.state == "running"), None)

    @Slot()
    def _pump(self):
        if self._held or self._running() is not None:
            return
        now = self._clock()
        nxt = None
        for job in self._jobs:
            if not job.url:
                continue
            if job.state == "queued" or (job.state == "waiting" and job.retry_at <= now):
                nxt = job
                break
        if nxt is None:
            self._arm_retry_timer()
            return
        if not nxt.idle.is_set():
            # the previous attempt is still closing its file: try again shortly
            self._retry_timer.start(100)
            return
        self._start(nxt)

    def _arm_retry_timer(self):
        waits = [j.retry_at for j in self._jobs if j.state == "waiting"]
        if waits:
            delay = max(0.0, min(waits) - self._clock())
            self._retry_timer.start(int(delay * 1000) + 50)

    def _start(self, job: Job):
        job.state, job.error, job.error_kind = "running", "", ""
        job.samples = []
        job.idle.clear()
        fetch, limiter = self._fetch, self._limiter
        last = [0.0]

        def work(ctx):
            try:
                def progress(done, total):
                    now = time.monotonic()
                    if now - last[0] >= PROGRESS_EVERY or (total and done >= total):
                        last[0] = now
                        ctx.progress((done, total))
                try:
                    path = fetch(job.url, job.dest_path, on_progress=progress,
                                 checksum=job.checksum or None,
                                 checksum_type=job.checksum_type or "sha256",
                                 cancel_event=ctx.event, rate_limiter=limiter,
                                 received=None if job.checksum else job.received)
                except DownloadCancelled:
                    return ("cancelled", "", "")
                except NotEnoughSpace as e:
                    return ("error", "space", str(e))
                except DownloadInterrupted as e:
                    return ("error", "network", str(e))
                except DownloadError as e:
                    kind = "checksum" if "hecksum" in str(e) else "http"
                    return ("error", kind, str(e))
                except OSError as e:   # drive removed, read-only, …
                    return ("error", "disk", str(e))
                if job.after:
                    try:
                        job.after(path)
                    except Exception as e:  # menu classes / logo: never fatal
                        logger.warning("After-download step failed: %s", e)
                return ("done", path, "")
            finally:
                if job.discard:
                    _remove(partial_path(job.dest_path))
                job.idle.set()

        job.ctx = run_task(work, on_progress=lambda v: self._on_progress(job, v),
                           on_done=lambda r: self._on_result(job, r),
                           on_failed=lambda m: self._on_result(job, ("error", "http", m)))
        self._publish()

    def _on_progress(self, job: Job, value):
        if job.state != "running":
            return
        done, total = value
        now = self._clock()
        job.samples.append((now, done))
        job.samples = [s for s in job.samples if now - s[0] <= 5.0]
        if len(job.samples) >= 2 and job.samples[-1][0] > job.samples[0][0]:
            (t0, d0), (t1, d1) = job.samples[0], job.samples[-1]
            job.speed = max(0.0, (d1 - d0) / (t1 - t0))
        if done > job.done or done == 0:
            job.retries = 0 if done > job.done else job.retries
        job.done, job.total = float(done), float(total or job.total)
        self._publish()

    def _on_result(self, job: Job, result):
        if job.state != "running":       # paused / cancelled meanwhile
            return
        outcome, a, b = result
        if outcome == "done":
            job.state, job.final_path, job.speed = "done", a, 0.0
            if job.total:
                job.done = job.total
            logger.info("Download complete: %s", a)
            self.finished.emit(self._info(job))
        elif outcome == "cancelled":
            job.state = "paused"
        elif a == "network" and job.retries < MAX_RETRIES and prefs.get("auto_resume"):
            delay = RETRY_DELAYS[min(job.retries, len(RETRY_DELAYS) - 1)]
            job.retries += 1
            job.state, job.error, job.error_kind = "waiting", b, a
            job.retry_at = self._clock() + delay
            logger.warning("Download interrupted (%s), retry in %d s", b, delay)
        else:
            job.state, job.error, job.error_kind, job.speed = "failed", b, a, 0.0
            logger.warning("Download failed: %s", b)
            self.failed.emit(self._info(job))
        self._publish()
        self._pump()

    def _info(self, job: Job) -> dict:
        size = 0.0
        if job.replaces:
            try:
                size = float(os.path.getsize(job.replaces))
            except OSError:
                size = 0.0
        return {"downloadId": job.id, "name": job.name, "path": job.final_path,
                "replaces": job.replaces, "replacesBytes": size, "oldVersion": job.old_version,
                "driveId": job.drive_id, "verified": bool(job.checksum),
                "receivedSha256": (not job.checksum and job.received.hexdigest()) or "",
                "checksum": job.checksum, "checksumType": job.checksum_type, "destPath": job.dest_path,
                "error": job.error, "errorKind": job.error_kind}

    # -- user actions ------------------------------------------------------------------
    @Slot(int)
    def pause(self, item_id):
        job = self._job(item_id)
        if job is None or job.state not in ("running", "queued", "waiting"):
            return
        was_running = job.state == "running"
        job.state, job.speed = "paused", 0.0
        if was_running and job.ctx is not None:
            job.ctx.cancel()
        self._publish()
        self._pump()

    @Slot(int)
    def resume(self, item_id):
        job = self._job(item_id)
        if job is None or job.state not in ("paused", "waiting", "failed"):
            return
        self._held = False
        if job.state == "failed":
            job.retries = 0
        job.state, job.retry_at, job.error, job.error_kind = "queued", 0.0, "", ""
        # a resumed download goes first in line
        self._jobs.remove(job)
        first = next((i for i, j in enumerate(self._jobs) if j.state in ("queued", "waiting")),
                     len(self._jobs))
        self._jobs.insert(first, job)
        running = self._running()
        if running is not None and running is not job:
            self.pause(running.id)
            running.state = "queued"
        self._publish()
        self._pump()

    @Slot(int)
    def retry(self, item_id):
        self.resume(item_id)

    @Slot(int)
    def cancel(self, item_id):
        """Stops and forgets a download (its partial file is removed)."""
        job = self._job(item_id)
        if job is None:
            return
        self._jobs.remove(job)
        if job.state == "running" and job.ctx is not None:
            job.discard = True       # the worker removes the .part once stopped
            job.ctx.cancel()
            if job.idle.is_set():    # it had already finished
                _remove(partial_path(job.dest_path))
        elif job.dest_path and job.state != "done":
            _remove(partial_path(job.dest_path))
        self._publish()
        self._pump()

    @Slot()
    def togglePause(self):
        """The sidebar card's button: pauses the whole queue (the current
        download and what waits after it), or resumes it."""
        if self._current_job() is None:
            return
        if self._get_all_paused():
            self._held = False
            for job in self._jobs:
                if job.state == "paused":
                    job.state = "queued"
            self._publish()
            self._pump()
        else:
            self._held = True
            running = self._running()
            if running is not None:
                running.state, running.speed = "paused", 0.0
                if running.ctx is not None:
                    running.ctx.cancel()
            self._publish()

    def _get_all_paused(self):
        cur = self._current_job()
        return cur is not None and (self._held or cur.state == "paused") and self._running() is None

    allPaused = Property(bool, _get_all_paused, notify=changed)

    @Slot()
    def clearFinished(self):
        self._jobs = [j for j in self._jobs if j.state in ACTIVE]
        self._publish()

    def cancel_all(self):
        for job in self._jobs:
            if job.state == "running" and job.ctx is not None:
                job.ctx.cancel()

    # -- derived values ----------------------------------------------------------------
    def _current_job(self) -> Optional[Job]:
        order = ("paused", "running", "waiting", "queued") if self._held else \
                ("running", "waiting", "paused", "queued")
        for wanted in order:
            for job in self._jobs:
                if job.state == wanted:
                    return job
        return None

    def _publish(self):
        rows = [j.row() for j in self._jobs]
        if len(rows) == self._model.rowCount() and \
                [r["downloadId"] for r in rows] == [r["downloadId"] for r in self._model.rows()]:
            for i, row in enumerate(rows):
                if row != self._model.row(i):
                    self._model.update_row(i, **row)
        else:
            self._model.reset(rows)
        self.changed.emit()

    def jobs_for(self, path: str) -> Optional[dict]:
        """The active download replacing `path`, if any (session rows)."""
        for job in self._jobs:
            if job.replaces == path and job.state in ACTIVE:
                return job.row()
        return None

    def has_active(self, drive_id: str = "") -> bool:
        return any(j.state in ACTIVE and j.url and (not drive_id or j.drive_id == drive_id)
                   for j in self._jobs)

    def _get_current(self):
        job = self._current_job()
        return job.row() if job else {}

    current = Property("QVariantMap", _get_current, notify=changed)

    def _get_active(self):
        return self._current_job() is not None

    active = Property(bool, _get_active, notify=changed)

    def _get_queued(self):
        cur = self._current_job()
        return sum(1 for j in self._jobs if j.state in ("queued", "waiting") and j is not cur)

    queuedCount = Property(int, _get_queued, notify=changed)

    def _get_count(self):
        return len(self._jobs)

    count = Property(int, _get_count, notify=changed)

    def _get_finished(self):
        return sum(1 for j in self._jobs if j.state in ("done", "failed"))

    finishedCount = Property(int, _get_finished, notify=changed)

    def _get_rate_limit(self):
        return float(self._rate_limit)

    def _set_rate_limit(self, value):
        value = max(0, int(value))
        if value != self._rate_limit:
            self._rate_limit = value
            self._limiter.set_rate(value)
            prefs.set_key("download_rate_limit", value)
            self.changed.emit()

    rateLimit = Property(float, _get_rate_limit, _set_rate_limit, notify=changed)

    def _get_model(self):
        return self._model

    model = Property(QObject, _get_model, constant=True)
