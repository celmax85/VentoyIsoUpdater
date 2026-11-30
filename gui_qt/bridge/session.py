"""
The drive currently shown in "Ma clé": its ISOs, the automatic version
check, the summary banner and the detail panel (V2-MaCle).

Flow: drive selected -> ISOs scanned (core.ventoy_scanner.scan_isos, in
the background) -> versions checked (core.version_checker.check_all, in
the background, rows update one by one). Results are kept per drive for
CHECK_TTL so going back and forth between drives doesn't hit the network
again; "Vérifier" (Ctrl R) always re-checks.

Updates (step 3): "Mettre à jour" / "Tout mettre à jour" add downloads to
the global queue (gui_qt.bridge.downloads) next to the old file; once a
download is done the drive is scanned again and the user is offered to
delete the old version. When the drive lacks space, `spaceRequest` lists
what could be removed (core.iso_manager.suggest_space_to_free): nothing is
deleted without the user's choice.
"""

import os
import re
import time
from typing import Callable, Optional

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from core.downloader import download_logo
from core.iso_manager import (
    SUPPORTED_CHECKSUMS, IsoUsage, checksum_matches, compute_checksum, delete_iso,
    get_download_path, suggest_space_to_free,
)
from core.logger import logger
from core.profiles import DriveIso
from core.ventoy_scanner import IsoEntry, VentoyDrive, scan_isos
from core.version_checker import CheckResult, UpdateStatus, check_all
from gui_qt.bridge.distros import DistroCatalog
from gui_qt.bridge.listmodel import DictListModel
from gui_qt.bridge.workers import run_task

CHECK_TTL = 15 * 60  # seconds

# Order of the list once checked: what needs attention first (as in V2-MaCle)
# "superseded": an old version whose latest version is also on the drive
# (typically right after an update): nothing to download, it can be deleted.
STATUS_ORDER = {"outdated": 0, "error": 1, "superseded": 2, "ok": 3, "manual": 4, "unknown": 5,
                "checking": 6}


def mark_superseded(rows: list[dict]) -> None:
    """Outdated rows whose distro's latest version is also on the drive."""
    latest_present = {(r["distroId"], r["localVersion"]) for r in rows
                      if r["status"] == "ok" and r["distroId"]}
    for r in rows:
        if r["status"] == "outdated" and (r["distroId"], r["latestVersion"]) in latest_present:
            r["status"] = "superseded"


def sort_rows(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (STATUS_ORDER.get(r["status"], 9), r["name"].lower(), r["filename"]))

STATUS_KEYS = {
    UpdateStatus.UP_TO_DATE: "ok",
    UpdateStatus.OUTDATED: "outdated",
    UpdateStatus.UNKNOWN: "unknown",
    UpdateStatus.MANUAL: "manual",
    UpdateStatus.ERROR: "error",
    UpdateStatus.CHECKING: "checking",
}

_SIZE_RE = re.compile(r"([\d.,]+)\s*([KMGT]i?B|[KMGT]o|[KMGT])", re.IGNORECASE)
_UNITS = {"k": 1024, "m": 1024 ** 2, "g": 1024 ** 3, "t": 1024 ** 4}


def parse_size_hint(hint: Optional[str]) -> int:
    """"2.5 GB" / "2,5 Go" / "800 MiB" -> bytes (0 if unparsable)."""
    if not hint:
        return 0
    m = _SIZE_RE.search(hint)
    if not m:
        return 0
    try:
        value = float(m.group(1).replace(",", "."))
    except ValueError:
        return 0
    return int(value * _UNITS[m.group(2)[0].lower()])


class IsoListModel(DictListModel):
    ROLES = (
        "path", "filename", "folder", "name", "distroId", "category",
        "sizeBytes", "localVersion", "latestVersion", "latestFilename", "latestSizeBytes",
        "status", "errorMsg", "logo", "color", "homepage", "addedAt",
        "checksumType", "checksum", "manualVerifyUrl",
        "integrity", "integrityProgress",
             "downloadId", "downloadState", "downloadProgress")


def iso_row(entry: IsoEntry, catalog: DistroCatalog, icons_dir: Optional[str]) -> dict:
    cfg = catalog.get(entry.distro_id)
    try:
        added = os.path.getmtime(entry.path)
    except OSError:
        added = 0
    name = entry.distro_name or os.path.splitext(entry.filename)[0]
    return {
        "path": entry.path,
        "filename": entry.filename,
        "folder": entry.folder,
        "name": name,
        "distroId": entry.distro_id or "",
        "category": cfg.get("category", ""),
        "sizeBytes": float(entry.size_bytes),
        "localVersion": entry.local_version or "",
        "latestVersion": "",
        "latestFilename": "",
        "latestSizeBytes": 0.0,
        "status": "checking" if entry.distro_id else "unknown",
        "errorMsg": "",
        "logo": catalog.logo_url(entry.distro_id, icons_dir),
        "color": catalog.color(entry.distro_id, icons_dir),
        "homepage": cfg.get("homepage", ""),
        "addedAt": added * 1000.0,   # ms, for QML Date
        "checksumType": "",
        "checksum": "",
        "manualVerifyUrl": "",
        "integrity": "unknown",
        "integrityProgress": 0.0,
        "downloadId": 0,
        "downloadState": "",
        "downloadProgress": 0.0,
    }


def result_values(result: CheckResult) -> dict:
    info = result.latest_info
    values = {
        "status": STATUS_KEYS.get(result.status, "unknown"),
        "errorMsg": result.error_msg or "",
    }
    if result.iso.local_version:
        values["localVersion"] = result.iso.local_version
    if info is not None:
        values.update({
            "latestVersion": info.version or "",
            "latestFilename": info.filename or "",
            "latestSizeBytes": float(parse_size_hint(info.size_hint)),
            "checksumType": (info.checksum_type or "").lower() if info.checksum else "",
            "checksum": info.checksum or "",
            "manualVerifyUrl": info.manual_verify_url or "",
        })
    return values


class DriveSession(QObject):
    changed = Signal()            # state / summary / timestamps
    selectionChanged = Signal()
    resultsChanged = Signal()     # every row has a final status (profiles listen)
    offersChanged = Signal()      # "delete the old version?" proposals
    spaceRequestChanged = Signal()
    message = Signal(str, str)    # kind ("error" | "info"), text: shown as a toast

    def __init__(self, catalog: DistroCatalog, drives=None,
                 scanner: Optional[Callable] = None, checker: Optional[Callable] = None,
                 hasher: Optional[Callable] = None, clock: Callable[[], float] = time.time,
                 downloads=None, parent=None):
        super().__init__(parent)
        self.catalog = catalog
        self.drives = drives
        self._scan = scanner or (lambda drive: scan_isos(drive, catalog.db))
        self._check = checker or (lambda isos, on_result: check_all(isos, catalog.db, on_result=on_result))
        self._hash = hasher or compute_checksum
        self._clock = clock
        self._model = IsoListModel(self)
        self._drive: Optional[VentoyDrive] = None
        self._drive_id = ""
        self._free = 0.0
        self._total = 0.0
        self._state = "idle"      # idle | scanning | checking | done
        self._checked_at = 0.0
        self._pending = 0
        self._selected = -1
        self._user_selected = False   # the user picked a row: keep it
        self._generation = 0      # discards results of a previous drive / run
        self._cache: dict[str, tuple] = {}   # drive id -> (time, rows, entries)
        self._hash_ctx = None
        self._entries: list[IsoEntry] = []
        self._infos: dict = {}               # path -> VersionInfo of the latest version
        self._offers: list[dict] = []
        self._space_request: dict = {}
        self._space_pending: list[dict] = []  # rows waiting for the space dialog
        self.downloads = downloads
        if downloads is not None:
            downloads.changed.connect(self._sync_downloads)
            downloads.finished.connect(self._on_download_finished)
        catalog.logosChanged.connect(self._refresh_logos)
        if drives is not None:
            drives.currentChanged.connect(self._on_current_drive)

    # -- drive changes ----------------------------------------------------------------
    def _on_current_drive(self):
        det = self.drives.current_detected()
        if det is None:
            self.open(None)
            return
        self._free, self._total = float(det.free), float(det.total)
        if det.id == self._drive_id:
            self.changed.emit()   # only space / name changed
            return
        self.open(det.drive, det.id)

    def open(self, drive: Optional[VentoyDrive], drive_id: str = "") -> None:
        self._generation += 1
        self._cancel_hash()
        self._drive, self._drive_id = drive, drive_id or (drive.mount_point if drive else "")
        self._selected = -1
        self._user_selected = False
        self._model.reset([])
        self._entries = []
        self._infos = {}
        self._space_request, self._space_pending = {}, []
        self.spaceRequestChanged.emit()
        if drive is None:
            self._state, self._checked_at = "idle", 0.0
            self.changed.emit()
            self.selectionChanged.emit()
            return
        cached = self._cache.get(self._drive_id)
        if cached and self._clock() - cached[0] < CHECK_TTL:
            self._checked_at = cached[0]
            self._model.reset(cached[1])
            self._entries = list(cached[2])
            self._infos = dict(cached[3])
            self._sync_downloads()
            self._state = "done"
            self._select_default()
            self.changed.emit()
            self.resultsChanged.emit()
            return
        self.rescan()

    @Slot()
    def rescan(self):
        """Lists the ISOs again, then checks them."""
        if self._drive is None:
            return
        gen = self._generation = self._generation + 1
        drive = self._drive
        self._state = "scanning"
        self.changed.emit()
        icons = drive.theme_icons_dir

        def scan_job(_ctx):
            entries = self._scan(drive)
            return entries, [iso_row(e, self.catalog, icons) for e in entries]

        def done(value):
            if gen != self._generation:
                return
            entries, rows = value
            self._entries = entries
            self._model.reset(rows)
            self._sync_downloads()
            self._select_default()
            self._start_check()

        run_task(scan_job, on_done=done, on_failed=lambda _m: self._scan_failed(gen))

    def _scan_failed(self, gen):
        if gen == self._generation:
            self._state = "done"
            self.changed.emit()

    @Slot()
    def check(self):
        """Checks the versions of the ISOs already listed (Ctrl R)."""
        if self._drive is None or self._state == "scanning":
            return
        self._start_check()

    def _start_check(self):
        entries = [e for e in self._entries if e.distro_id]
        gen = self._generation = self._generation + 1
        for i, row in enumerate(self._model.rows()):
            if row["distroId"]:
                self._model.update_row(i, status="checking", errorMsg="")
        self._pending = len(entries)
        if not entries:
            self._finish(gen)
            return
        self._state = "checking"
        self.changed.emit()

        def job(ctx):
            return self._check(entries, ctx.progress)

        run_task(job,
                 on_progress=lambda r: self._on_result(gen, r),
                 on_done=lambda _r: self._finish(gen),
                 on_failed=lambda _m: self._finish(gen, failed=True))

    def _on_result(self, gen, result: CheckResult):
        if gen != self._generation:
            return
        for i, row in enumerate(self._model.rows()):
            if row["path"] == result.iso.path:
                self._model.update_row(i, **result_values(result))
                if result.latest_info is not None:
                    self._infos[row["path"]] = result.latest_info
                break
        self._pending = max(0, self._pending - 1)
        self.changed.emit()
        if self._selected >= 0:
            self.selectionChanged.emit()

    def _finish(self, gen, failed=False):
        if gen != self._generation:
            return
        for i, row in enumerate(self._model.rows()):
            if row["status"] == "checking":
                self._model.update_row(i, status="error" if failed else "unknown")
        selected_path = self._model.row(self._selected).get("path") if self._user_selected else None
        rows = self._model.rows()
        mark_superseded(rows)
        self._model.reset(sort_rows(rows))
        if selected_path:
            self._selected = self._index_of_path(selected_path)
        else:
            self._selected = 0 if self._model.rowCount() else -1   # first = most urgent
        self._state = "done"
        self._pending = 0
        self._checked_at = self._clock()
        self._cache[self._drive_id] = (self._checked_at, [dict(r) for r in self._model.rows()],
                                       list(self._entries), dict(self._infos))
        if self.drives is not None:
            self.drives.set_check_info(self._drive_id, self._count("outdated"),
                                       "warn" if self._count("outdated") else "ok")
        self.changed.emit()
        self.selectionChanged.emit()
        self.resultsChanged.emit()

    def _refresh_logos(self):
        icons = self._drive.theme_icons_dir if self._drive else None
        for i, row in enumerate(self._model.rows()):
            if row["distroId"] and not row["logo"]:
                self._model.update_row(i, logo=self.catalog.logo_url(row["distroId"], icons),
                                       color=self.catalog.color(row["distroId"], icons))

    # -- selection / actions ---------------------------------------------------------------
    def _select_default(self):
        rows = self._model.rows()
        if not rows:
            self._selected = -1
        elif not 0 <= self._selected < len(rows):
            first_outdated = next((i for i, r in enumerate(rows) if r["status"] == "outdated"), 0)
            self._selected = first_outdated
        self.selectionChanged.emit()

    @Slot(int)
    def select(self, index):
        if 0 <= index < self._model.rowCount() and index != self._selected:
            self._selected = index
            self._user_selected = True
            self.selectionChanged.emit()

    @Slot(int)
    def openFolder(self, index):
        row = self._model.row(index)
        if row:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(row["path"])))

    @Slot(int)
    def openHomepage(self, index):
        row = self._model.row(index)
        url = row.get("manualVerifyUrl") or row.get("homepage") if row else ""
        if url and url.startswith(("https://", "http://")):
            QDesktopServices.openUrl(QUrl(url))

    @Slot(int)
    def verifyIntegrity(self, index):
        """Hashes the ISO and compares with the checksum published for its
        version (only possible when the file *is* the latest version)."""
        row = self._model.row(index)
        if not row or not self._can_verify(row):
            return
        self._cancel_hash()
        path, algo, expected = row["path"], row["checksumType"], row["checksum"]
        self._model.update_row(index, integrity="checking", integrityProgress=0.0)
        self.selectionChanged.emit()

        def job(ctx):
            return self._hash(path, algo, progress=lambda d, t: ctx.progress((d, t)),
                              cancelled=ctx.cancelled)

        def progress(value):
            done, total = value
            i = self._index_of_path(path)
            if i >= 0:
                self._model.update_row(i, integrityProgress=done / total if total else 0.0)
                if i == self._selected:
                    self.selectionChanged.emit()

        def done(digest):
            i = self._index_of_path(path)
            if i >= 0 and digest is not None:
                self._model.update_row(i, integrity="ok" if checksum_matches(digest, expected) else "bad",
                                       integrityProgress=1.0)
                self.selectionChanged.emit()

        def failed(_msg):
            i = self._index_of_path(path)
            if i >= 0:
                self._model.update_row(i, integrity="error")
                self.selectionChanged.emit()

        self._hash_ctx = run_task(job, on_done=done, on_failed=failed, on_progress=progress)

    def _cancel_hash(self):
        if self._hash_ctx is not None:
            self._hash_ctx.cancel()
            self._hash_ctx = None
            for i, row in enumerate(self._model.rows()):
                if row["integrity"] == "checking":
                    self._model.update_row(i, integrity="unknown", integrityProgress=0.0)

    @staticmethod
    def _can_verify(row: dict) -> bool:
        return (row.get("status") == "ok" and bool(row.get("checksum"))
                and row.get("checksumType") in SUPPORTED_CHECKSUMS)

    def _index_of_path(self, path) -> int:
        for i, row in enumerate(self._model.rows()):
            if row["path"] == path:
                return i
        return -1

    # -- updates (step 3) ---------------------------------------------------------------
    def _sync_downloads(self):
        """Mirrors the queue on the rows: progress of the file replacing each ISO."""
        if self.downloads is None:
            return
        for i, row in enumerate(self._model.rows()):
            job = self.downloads.jobs_for(row["path"])
            values = {"downloadId": 0, "downloadState": "", "downloadProgress": 0.0}
            if job:
                values = {"downloadId": job["downloadId"], "downloadState": job["state"],
                          "downloadProgress": job["doneBytes"] / job["totalBytes"] if job["totalBytes"] else 0.0}
            if any(row[k] != v for k, v in values.items()):
                self._model.update_row(i, **values)
                if i == self._selected:
                    self.selectionChanged.emit()
        self.changed.emit()

    def _updatable(self, row: dict) -> bool:
        info = self._infos.get(row.get("path"))
        return (row.get("status") == "outdated" and info is not None and bool(info.download_url)
                and not row.get("downloadState"))

    def _update_size(self, row: dict) -> float:
        return row["latestSizeBytes"] or row["sizeBytes"]

    def _committed_bytes(self) -> float:
        """Space already promised to downloads queued for this drive."""
        if self.downloads is None:
            return 0.0
        total = 0.0
        for r in self.downloads.model.rows():
            if r["driveId"] == self._drive_id and r["state"] in ("queued", "running", "paused", "waiting"):
                total += max(0.0, r["totalBytes"] - r["doneBytes"])
        return total

    @Slot(int)
    def updateIso(self, index):
        row = self._model.row(index)
        if row and self._updatable(row):
            self._request_updates([row])

    @Slot()
    def updateAll(self):
        rows = [r for r in self._model.rows() if self._updatable(r)]
        if rows:
            self._request_updates(rows)

    def _request_updates(self, rows: list[dict]):
        needed = sum(self._update_size(r) for r in rows)
        available = self._free - self._committed_bytes()
        if needed > available:
            self._open_space_request(rows, needed, available)
            return
        for row in rows:
            self._enqueue(row)

    def _open_space_request(self, rows, needed, available):
        usages = [IsoUsage(r["path"], int(r["sizeBytes"]), r["status"] == "outdated", r["addedAt"] / 1000.0)
                  for r in self._model.rows()]
        missing = int(needed - available)
        # the files being replaced are proposed too: "replace directly"
        candidates = suggest_space_to_free(usages, missing, limit=4)
        by_path = {r["path"]: r for r in self._model.rows()}
        self._space_pending = rows
        self._space_request = {
            "name": rows[0]["name"] if len(rows) == 1 else "",
            "version": rows[0]["latestVersion"] if len(rows) == 1 else "",
            "count": len(rows),
            "neededBytes": float(needed),
            "freeBytes": float(max(0.0, available)),
            "missingBytes": float(missing),
            "candidates": [{
                "path": c.path, "reason": c.reason, "sizeBytes": float(c.size_bytes),
                "name": by_path[c.path]["name"], "version": by_path[c.path]["localVersion"],
                "addedAt": by_path[c.path]["addedAt"], "replaced": c.path in {r["path"] for r in rows},
            } for c in candidates],
        }
        self.spaceRequestChanged.emit()

    @Slot("QVariantList")
    def freeSpaceAndUpdate(self, paths):
        """Deletes the files the user ticked in the space dialog, then queues."""
        rows, self._space_pending = self._space_pending, []
        infos = {r["path"]: self._infos.get(r["path"]) for r in rows}
        self._space_request = {}
        self.spaceRequestChanged.emit()
        allowed = {r["path"] for r in self._model.rows()}
        freed = 0.0
        for path in paths or []:
            if path in allowed:
                size = next((r["sizeBytes"] for r in self._model.rows() if r["path"] == path), 0.0)
                if self._delete_path(path):
                    freed += size
        self._free += freed
        for row in rows:
            self._enqueue(row, infos.get(row["path"]))
        self.changed.emit()

    @Slot()
    def cancelSpaceRequest(self):
        self._space_request, self._space_pending = {}, []
        self.spaceRequestChanged.emit()

    def _enqueue(self, row: dict, info=None):
        info = info or self._infos.get(row["path"])
        if self.downloads is None or info is None or self._drive is None:
            return
        folder = os.path.dirname(row["path"])
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            folder = self._drive.mount_point
        dest = get_download_path(folder, info.filename)
        # get_download_path() avoids existing files only: reuse a partial
        # download of the same file if there is one (resume).
        plain = os.path.join(folder, info.filename)
        if os.path.exists(plain + ".part") and not os.path.exists(plain):
            dest = plain
        ctype = (info.checksum_type or "sha256").lower()
        self.downloads.enqueue(
            "%s %s" % (row["name"], info.version), info.download_url, dest,
            distro_id=row["distroId"], logo=row["logo"], total=self._update_size(row),
            checksum=info.checksum if info.checksum and ctype in SUPPORTED_CHECKSUMS else "",
            checksum_type=ctype,
            replaces=row["path"] if row["path"] != dest and os.path.exists(row["path"]) else "",
            old_version=row["localVersion"], drive_id=self._drive_id,
            after=self._after_download_step(row["distroId"]),
        )

    def _after_download_step(self, distro_id: str):
        """What the old interface did after each download, run in the worker:
        ventoy.json menu class and the distro's icon in the GRUB theme."""
        drive, db, entries = self._drive, self.catalog.db, list(self._entries)

        def step(final_path: str):
            if not distro_id or drive is None:
                return
            if drive.ventoy_json_path:
                from core.theme_manager import apply_menu_classes
                folder = os.path.dirname(final_path)
                new_entry = IsoEntry(
                    filename=os.path.basename(final_path), path=final_path,
                    folder=os.path.relpath(folder, drive.mount_point).replace("\\", "/"),
                    size_bytes=0, distro_id=distro_id,
                )
                siblings = [e for e in entries
                            if os.path.dirname(e.path) == folder and e.filename != new_entry.filename]
                apply_menu_classes(drive.ventoy_json_path, siblings + [new_entry], db)
            cfg = self.catalog.get(distro_id)
            if drive.theme_icons_dir and cfg.get("grub_class") and cfg.get("logo_url"):
                logo = os.path.join(drive.theme_icons_dir, cfg["grub_class"] + ".png")
                if not os.path.isfile(logo):
                    download_logo(cfg["logo_url"], logo, size=(128, 128))
        return step

    def _on_download_finished(self, info: dict):
        drive_id = info.get("driveId", "")
        old = info.get("replaces") or ""
        if old and os.path.exists(old) and old != info.get("path"):
            self._offers.append(dict(info))
            self.offersChanged.emit()
        self._cache.pop(drive_id, None)
        if self.drives is not None:
            self.drives.rescan()   # free space changed
        if drive_id == self._drive_id and not self.downloads.has_active(drive_id):
            self.rescan()

    def _get_offer(self):
        return dict(self._offers[0]) if self._offers else {}

    cleanupOffer = Property("QVariantMap", _get_offer, notify=offersChanged)

    @Slot()
    def keepOld(self):
        if self._offers:
            self._offers.pop(0)
            self.offersChanged.emit()

    @Slot()
    def deleteOld(self):
        if not self._offers:
            return
        offer = self._offers.pop(0)
        self.offersChanged.emit()
        if not self._delete_path(offer["replaces"]):
            self.message.emit("error", offer["replaces"])
        if self.drives is not None:
            self.drives.rescan()

    @Slot(int)
    def deleteIso(self, index):
        row = self._model.row(index)
        if not row:
            return
        if not self._delete_path(row["path"]):
            self.message.emit("error", row["path"])
            return
        if self.drives is not None:
            self.drives.rescan()

    def _delete_path(self, path: str) -> bool:
        """Deletes an ISO of this drive and removes its row (no new scan)."""
        if not path or not delete_iso(path):
            return False
        logger.info("ISO deleted: %s", path)
        i = self._index_of_path(path)
        if i >= 0:
            rows = self._model.rows()
            size = rows[i]["sizeBytes"]
            del rows[i]
            self._model.reset(rows)
            self._entries = [e for e in self._entries if e.path != path]
            self._infos.pop(path, None)
            self._free += size
            if self._selected >= len(rows):
                self._selected = len(rows) - 1
            elif self._selected > i:
                self._selected -= 1
            if self._state == "done":
                self._cache[self._drive_id] = (self._checked_at, [dict(r) for r in rows],
                                               list(self._entries), dict(self._infos))
                if self.drives is not None:
                    self.drives.set_check_info(self._drive_id, self._count("outdated"),
                                               "warn" if self._count("outdated") else "ok")
            self.changed.emit()
            self.selectionChanged.emit()
            self.resultsChanged.emit()
        return True

    def _get_space_request(self):
        return dict(self._space_request)

    spaceRequest = Property("QVariantMap", _get_space_request, notify=spaceRequestChanged)

    # -- data for profiles -------------------------------------------------------------------
    def drive_isos(self) -> list[DriveIso]:
        return [DriveIso(r["distroId"] or None, r["localVersion"] or None, r["status"] == "outdated",
                         r["filename"] or None)
                for r in self._model.rows()]

    def has_results(self) -> bool:
        return self._drive is not None and self._state == "done"

    # -- summary -------------------------------------------------------------------------------
    def _count(self, status) -> int:
        return sum(1 for r in self._model.rows() if r["status"] == status)

    def _update_bytes(self) -> tuple[float, bool]:
        total, approx = 0.0, False
        for r in self._model.rows():
            if r["status"] == "outdated":
                if r["latestSizeBytes"]:
                    total += r["latestSizeBytes"]
                else:
                    total += r["sizeBytes"]
                    approx = True
        return total, approx

    def _get_summary(self):
        update_bytes, approx = self._update_bytes()
        used = sum(r["sizeBytes"] for r in self._model.rows())
        return {
            "state": self._state,
            "isoCount": self._model.rowCount(),
            "outdated": self._count("outdated"),
            "upToDate": self._count("ok"),
            "manual": self._count("manual"),
            "unknown": self._count("unknown"),
            "errors": self._count("error"),
            "checking": self._count("checking"),
            "pending": self._pending,
            "updateBytes": update_bytes,
            "updateBytesApprox": approx,
            "enoughSpace": update_bytes <= self._free,
            "isoBytes": used,
            "freeBytes": self._free,
            "totalBytes": self._total,
            "checkedAt": self._checked_at * 1000.0,
            "updatable": sum(1 for r in self._model.rows() if self._updatable(r)),
            "superseded": self._count("superseded"),
            "supersededBytes": sum(r["sizeBytes"] for r in self._model.rows() if r["status"] == "superseded"),
            "downloading": sum(1 for r in self._model.rows() if r["downloadState"]),
        }

    summary = Property("QVariantMap", _get_summary, notify=changed)

    def _get_model(self):
        return self._model

    model = Property(QObject, _get_model, constant=True)

    def _get_selected_index(self):
        return self._selected

    selectedIndex = Property(int, _get_selected_index, notify=selectionChanged)

    def _get_selected(self):
        row = dict(self._model.row(self._selected))
        if row:
            row["canVerify"] = self._can_verify(row)
            row["canUpdate"] = self._updatable(row)
        return row

    selected = Property("QVariantMap", _get_selected, notify=selectionChanged)

    def _get_busy(self):
        return self._state in ("scanning", "checking")

    busy = Property(bool, _get_busy, notify=changed)
