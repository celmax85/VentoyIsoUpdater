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

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

import core.preferences as prefs
from core import hash_cache
from core import drive_layout
from core.downloader import download_logo
from core.iso_manager import (
    SUPPORTED_CHECKSUMS, IsoUsage, checksum_matches, compute_checksum, delete_iso, forget_cached_pages,
    get_download_path, suggest_space_to_free,
)
from core.logger import logger
from core.profiles import DriveIso
from core.version import APP_VERSION
from core.ventoy_scanner import IsoEntry, VentoyDrive, match_distro, scan_isos
from core.version_checker import CheckResult, UpdateStatus, check_all
from gui_qt.bridge.distros import DistroCatalog
from gui_qt.bridge.listmodel import DictListModel
from gui_qt.bridge.workers import run_task
from sources.base import drive_checksum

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
        "checksumType", "checksum", "checksumAlts", "manualVerifyUrl",
        "integrity", "integrityProgress", "integrityBasis", "copyChecksum",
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
        "checksumAlts": [],
        "manualVerifyUrl": "",
        "integrity": "unknown",
        "integrityProgress": 0.0,
        "integrityBasis": "",           # what it was compared with: see DriveSession._basis
        "copyChecksum": hash_cache.lookup(entry.path, hash_cache.RECEIVED) or "",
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
        # what a file already on the drive is compared with: the unwrapped
        # image's own hash (Memtest86+), the downloaded file's, or every
        # hash published for the release (Windows: one per language)
        single, alts = drive_checksum(info)
        values.update({
            "latestVersion": info.version or "",
            "latestFilename": info.filename or "",
            "latestSizeBytes": float(info.size_bytes or parse_size_hint(info.size_hint)),
            "checksumType": (info.checksum_type or "sha256").lower() if (single or alts) else "",
            "checksum": single or "",
            "checksumAlts": list(alts),
            "manualVerifyUrl": info.manual_verify_url or "",
        })
    return values


class DriveSession(QObject):
    changed = Signal()            # state / summary / timestamps
    selectionChanged = Signal()
    resultsChanged = Signal()     # every row has a final status (profiles listen)
    offersChanged = Signal()      # "delete the old version?" proposals
    spaceRequestChanged = Signal()
    layoutChanged = Signal()      # "this drive was organized by another version" offer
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
        self._hash_queue: list = []          # paths waiting for the automatic integrity check
        self._hash_path = ""                 # the one being hashed
        self._entries: list[IsoEntry] = []
        self._infos: dict = {}               # path -> VersionInfo of the latest version
        self._offers: list[dict] = []
        self._space_request: dict = {}
        self._space_pending: list[dict] = []  # rows waiting for the space dialog
        self._layout: dict = {}               # offer to reorganize the drive (see core.drive_layout)
        self._layout_plan = []                 # (moves, cleanups) behind the offer
        self._layout_busy = False
        self._app_version = APP_VERSION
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
        self._set_layout({}, [])
        if drive is None:
            self._state, self._checked_at = "idle", 0.0
            self.changed.emit()
            self.selectionChanged.emit()
            return
        cached = self._cache.get(self._drive_id)
        if cached and self._clock() - cached[0] < CHECK_TTL:
            self._checked_at = cached[0]
            self._model.reset([dict(r, integrity="unknown", integrityProgress=0.0)
                               if r.get("integrity") == "checking" else r for r in cached[1]])
            self._entries = list(cached[2])
            self._infos = dict(cached[3])
            gen, drive_id, entries = self._generation, self._drive_id, list(self._entries)
            keep = self._partial_downloads()
            run_task(lambda _c: self._layout_check(drive, drive_id, entries, keep),
                     on_done=lambda r: self._set_layout(*r) if gen == self._generation else None)
            self._sync_downloads()
            self._state = "done"
            self._select_default()
            self.changed.emit()
            self.resultsChanged.emit()
            self._schedule_integrity()
            return
        self.rescan()

    @Slot()
    def rescan(self):
        """Lists the ISOs again, then checks them."""
        if self._drive is None:
            return
        self._cancel_hash()
        gen = self._generation = self._generation + 1
        drive = self._drive
        self._state = "scanning"
        self.changed.emit()
        icons = drive.theme_icons_dir

        drive_id = self._drive_id
        keep = self._partial_downloads()

        def scan_job(_ctx):
            entries = self._scan(drive)
            self._complete_icons(drive, entries)
            return entries, [iso_row(e, self.catalog, icons) for e in entries], \
                self._layout_check(drive, drive_id, entries, keep)

        def done(value):
            if gen != self._generation:
                return
            entries, rows, (offer, moves) = value
            self._set_layout(offer, moves)
            self._entries = entries
            self._model.reset(rows)
            self._sync_downloads()
            self._select_default()
            self._start_check()

        run_task(scan_job, on_done=done, on_failed=lambda _m: self._scan_failed(gen))

    # -- which version organized the drive (core.drive_layout) ------------------------------
    def _complete_icons(self, drive, entries, rules: bool = True) -> list:
        """In the scan worker: every recognized system on the drive gets its
        icon in the GRUB theme (ventoy/theme/icons/<class>.png) when the
        theme has an icons folder and lacks it, from the catalogue's logo
        (downloaded if needed), with the menu_class rule that shows it.
        Returns the classes added."""
        icons_dir = drive.theme_icons_dir
        if not icons_dir or not os.path.isdir(icons_dir):
            return []
        from core.grub_theme import find_file
        added, seen = [], set()
        for e in entries:
            cfg = self.catalog.get(e.distro_id)
            cls = cfg.get("grub_class")
            if not cls or cls in seen:
                continue
            seen.add(cls)
            if find_file(icons_dir, cls + ".png"):
                continue
            dest = os.path.join(icons_dir, cls + ".png")
            src = self.catalog.logo_path(e.distro_id)
            try:
                if src:
                    from PIL import Image
                    im = Image.open(src).convert("RGBA")
                    im.thumbnail((128, 128))
                    im.save(dest, "PNG")
                    ok = True
                else:
                    ok = bool(cfg.get("logo_url")) and download_logo(cfg["logo_url"], dest, size=(128, 128))[0]
            except Exception as exc:
                logger.debug("Icon %s not written: %s", cls, exc)
                ok = False
            if ok:
                added.append(cls)
                logger.info("GRUB icon added: %s", dest)
        if added and rules and drive.ventoy_json_path:
            try:
                from core.theme_manager import apply_menu_classes
                apply_menu_classes(drive.ventoy_json_path, entries, self.catalog.db, set(added))
            except Exception as exc:
                logger.warning("menu_class not updated: %s", exc)
        return added

    def _partial_downloads(self) -> list:
        """".part" files of downloads still queued, running or paused: never
        taken for leftovers."""
        if self.downloads is None:
            return []
        from gui_qt.bridge.downloads import ACTIVE
        return [j.dest_path + ".part" for j in self.downloads._jobs if j.state in ACTIVE]

    def _layout_check(self, drive, drive_id, entries, keep=()):
        """(offer, plan), in the scan worker. A drive this app already
        marked, with nothing to do, just gets the current version noted."""
        try:
            mount = drive.mount_point
            marker = drive_layout.read_marker(mount)
            rel = lambda p: os.path.relpath(p, mount).replace("\\", "/")
            # drive already organized: only files added since under a cryptic name
            names_only = not drive_layout.needs_update(marker, self._app_version)
            moves = drive_layout.plan_layout(mount, entries, self.catalog.db, names_only)
            if names_only:
                known = (prefs.get("rename_dismissed") or {}).get(drive_id) or []
                moves = [m for m in moves if rel(m.src) not in known]
                if not moves:
                    return {}, []
            cleanups = [] if names_only else drive_layout.plan_cleanup(mount, self.catalog.db, moves, keep)
            if not moves and not cleanups:
                if marker:
                    drive_layout.write_marker(mount, self._app_version)
                return {}, []
            dismissed = (prefs.get("layout_dismissed") or {}).get(drive_id)
            if dismissed == self._app_version and not names_only:
                return {}, []
            return {
                "namesOnly": names_only,
                "keyVersion": (marker or {}).get("app_version", ""),
                "createdWith": (marker or {}).get("created_with", ""),
                "appVersion": self._app_version,
                "count": len(moves),
                "renamed": sum(1 for m in moves if m.renamed),
                "moves": [{"name": m.name, "from": rel(m.src), "to": rel(m.dst)} for m in moves[:300]],
                "folders": len(cleanups),
                "cleanup": [{"folder": rel(c.folder), "size": c.size, "emptied": c.emptied,
                             "files": [os.path.relpath(f, c.folder).replace("\\", "/") for f in c.files[:20]],
                             "more": max(0, len(c.files) - 20)} for c in cleanups[:200]],
            }, (moves, cleanups)
        except Exception as exc:     # never breaks the scan
            logger.warning("Drive layout check failed: %s", exc)
            return {}, []

    def _set_layout(self, offer: dict, plan):
        if offer != self._layout or plan != self._layout_plan:
            self._layout, self._layout_plan = offer, plan
            self.layoutChanged.emit()

    @Slot()
    def dismissLayout(self):
        """"Plus tard": not offered again for this drive until the next
        version (for these files, when only names were to change)."""
        if self._drive_id and self._layout.get("namesOnly"):
            d = dict(prefs.get("rename_dismissed") or {})
            d[self._drive_id] = sorted({*(d.get(self._drive_id) or []), *(m["from"] for m in self._layout["moves"])})
            prefs.set_key("rename_dismissed", d)
        elif self._drive_id:
            d = dict(prefs.get("layout_dismissed") or {})
            d[self._drive_id] = self._app_version
            prefs.set_key("layout_dismissed", d)
        self._set_layout({}, [])

    @Slot()
    def reorganizeDrive(self):
        """Moves the drive's ISOs to the current layout, removes the unused
        folders, then notes the version."""
        drive = self._drive
        moves, cleanups = self._layout_plan if self._layout_plan else ([], [])
        if drive is None or not (moves or cleanups) or self._layout_busy or \
                (self.downloads is not None and self.downloads.has_active(self._drive_id)):
            return
        self._layout_busy = True
        self._cancel_hash()
        self.layoutChanged.emit()
        db, version, keep = self.catalog.db, self._app_version, self._partial_downloads()
        drive_id = self._drive_id

        def job(_ctx):
            done, failed = drive_layout.apply_layout(drive.mount_point, moves, drive.ventoy_json_path)
            for m in done:
                if m.renamed:
                    hash_cache.renamed(os.path.basename(m.src), m.dst)
            removed = drive_layout.apply_cleanup(drive.mount_point, cleanups, keep)
            drive_layout.tidy_ventoy_json(drive.mount_point, drive.ventoy_json_path)
            if drive.ventoy_json_path and done:
                from core.theme_manager import apply_menu_classes
                apply_menu_classes(drive.ventoy_json_path, self._scan(drive), db)
            if not failed:
                drive_layout.write_marker(drive.mount_point, version)
            return len(done), len(failed), removed

        def finished(res):
            self._layout_busy = False
            moved, failed, removed = res
            self.message.emit("error" if failed else "info", "layout:%d:%d:%d" % (moved, failed, removed))
            self._cache.pop(drive_id, None)
            if drive_id == self._drive_id:
                self._set_layout({}, [])
                self.rescan()
            else:                        # another drive was chosen meanwhile
                self.layoutChanged.emit()
                self._next_integrity()

        run_task(job, on_done=finished, on_failed=lambda m: finished((0, len(moves), 0)))

    def _get_layout(self):
        return dict(self._layout, busy=self._layout_busy) if self._layout else {}

    layoutOffer = Property("QVariantMap", _get_layout, notify=layoutChanged)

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
        self._schedule_integrity()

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

    # -- integrity, checked by itself -------------------------------------------------------
    # Once the versions are known, every ISO whose published hash applies is
    # hashed in the background, one at a time (the selected one first, then
    # the smallest), and the result shown without anything to click. Digests
    # are remembered (core.hash_cache): a drive plugged in again shows them
    # at once. Paused while a download or a reorganization writes to the drive.
    @Slot(int)
    def verifyIntegrity(self, index):
        """Checks this ISO now (before the others waiting)."""
        row = self._model.row(index)
        if not row or not self._can_verify(row) or row["path"] == self._hash_path:
            return
        path = row["path"]
        if path in self._hash_queue:
            self._hash_queue.remove(path)
        self._hash_queue.insert(0, path)
        if self._hash_ctx is not None:            # the current one goes back in the queue
            current = self._hash_path
            self._stop_hash()
            if current:
                self._hash_queue.insert(1, current)
        self._next_integrity()

    def _schedule_integrity(self):
        """Fills the queue with the rows to verify (those known from the
        cache get their result right away) and starts it."""
        todo = []
        for row in list(self._model.rows()):
            i = self._index_of_path(row["path"])     # a proven row changes place
            if not self._can_verify(row):
                continue
            if row["integrityBasis"] == "copy" and self._basis(row)[0] == "published":
                self._model.update_row(i, integrity="unknown", integrityBasis="")   # better proof now
            elif row["integrity"] != "unknown":
                if row["status"] == "manual":        # versions checked again
                    self._apply_cached_digest(i, row)
                continue
            if self._apply_cached_digest(i, row):
                continue
            if row["path"] != self._hash_path and row["path"] not in self._hash_queue:
                todo.append(row)
        selected = self._model.row(self._selected).get("path") if self._selected >= 0 else None
        todo.sort(key=lambda r: (r["path"] != selected, r["sizeBytes"]))
        self._hash_queue += [r["path"] for r in todo]
        self.selectionChanged.emit()
        self.changed.emit()
        self._next_integrity()

    @staticmethod
    def _basis(row: dict) -> tuple:
        """What this file can be compared with: (kind, algorithm, hashes).
        "published": the publisher's hash, which only applies to the latest
        version: rows up to date, or (Windows) whose version is unknown but
        where any of the release's hashes would prove the file genuine.
        "copy": none applies, but the app downloaded the file and kept the
        hash of what it received: tells a faithful copy, not a genuine file.
        Kind "": nothing to compare with."""
        status = row.get("status")
        if not row or status == "checking":
            return "", "", []
        alts = row.get("checksumAlts") or []
        hashes = [c for c in [row.get("checksum"), *alts] if c]
        if row.get("checksumType") in SUPPORTED_CHECKSUMS and hashes and \
                (status == "ok" or (status == "manual" and alts)):
            return "published", row["checksumType"], hashes
        if row.get("copyChecksum"):
            return "copy", "sha256", [row["copyChecksum"]]
        return "", "", []

    def _apply_cached_digest(self, i, row) -> bool:
        basis, algo, expected = self._basis(row)
        digest = hash_cache.lookup(row["path"], algo)
        if not digest:
            return False
        ok = any(checksum_matches(digest, e) for e in expected)
        self._set_integrity(i, "ok" if ok else "bad", basis)
        return True

    def _set_integrity(self, i, state: str, basis: str):
        """Shows the result. A file whose version couldn't be told from its
        name but whose hash is one published for the latest release (Windows)
        is that release: it is up to date."""
        self._model.update_row(i, integrity=state, integrityProgress=1.0, integrityBasis=basis)
        row = self._model.row(i)
        if state != "ok" or basis != "published" or row["status"] != "manual" or not row["latestVersion"]:
            return
        self._model.update_row(i, status="ok", localVersion=row["latestVersion"])
        rows = self._model.rows()
        mark_superseded(rows)
        self._resort(rows)
        self._store_cache()
        self.changed.emit()
        self.resultsChanged.emit()

    def _hash_paused(self) -> bool:
        return self._layout_busy or (self.downloads is not None and self.downloads.has_active(self._drive_id))

    def _next_integrity(self):
        if self._hash_ctx is not None or self._drive is None or self._state == "scanning" \
                or self._hash_paused():
            return
        while self._hash_queue:
            path = self._hash_queue.pop(0)
            i = self._index_of_path(path)
            row = self._model.row(i) if i >= 0 else {}
            if row and row["integrity"] == "unknown" and self._can_verify(row):
                if self._apply_cached_digest(i, row):
                    continue
                self._hash_row(path, row)
                return
        self.selectionChanged.emit()
        self.changed.emit()

    def _hash_row(self, path, row):
        basis, algo, expected = self._basis(row)
        self._hash_path = path
        self._model.update_row(self._index_of_path(path), integrity="checking", integrityProgress=0.0)
        self.selectionChanged.emit()
        self.changed.emit()

        def job(ctx):
            if basis == "copy":
                forget_cached_pages(path)        # just written: read the drive, not the memory
            return self._hash(path, algo, progress=lambda d, t: ctx.progress((d, t)),
                              cancelled=ctx.cancelled)

        def progress(value):
            done, total = value
            i = self._index_of_path(path)
            if i >= 0 and self._hash_path == path:
                self._model.update_row(i, integrityProgress=done / total if total else 0.0)
                if i == self._selected:
                    self.selectionChanged.emit()

        def finish(state):
            if self._hash_path != path:
                return                           # stopped meanwhile
            self._hash_ctx, self._hash_path = None, ""
            i = self._index_of_path(path)
            if i >= 0 and state:
                self._set_integrity(i, state, basis)
            self.selectionChanged.emit()
            self.changed.emit()
            if self._state == "done":
                self._store_cache()
            QTimer.singleShot(0, self._next_integrity)

        def done(digest):
            if digest is None:
                return
            hash_cache.store(path, algo, digest)
            finish("ok" if any(checksum_matches(digest, e) for e in expected) else "bad")

        self._hash_ctx = run_task(job, on_done=done, on_failed=lambda _m: finish("error"),
                                  on_progress=progress)

    def _stop_hash(self):
        """Stops the file being hashed (it gets back to "unknown")."""
        if self._hash_ctx is not None:
            self._hash_ctx.cancel()
            self._hash_ctx = None
        path, self._hash_path = self._hash_path, ""
        i = self._index_of_path(path) if path else -1
        if i >= 0 and self._model.row(i)["integrity"] == "checking":
            self._model.update_row(i, integrity="unknown", integrityProgress=0.0)

    def _cancel_hash(self):
        """Stops the automatic check and forgets its queue (drive changed…)."""
        self._hash_queue = []
        self._stop_hash()

    @classmethod
    def _can_verify(cls, row: dict) -> bool:
        return bool(cls._basis(row)[0])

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
            self._complete_icons(drive, [IsoEntry(filename=os.path.basename(final_path), path=final_path,
                                                  folder="", size_bytes=0, distro_id=distro_id)],
                                 rules=False)    # written just above, with the real folder
        return step

    def _on_download_finished(self, info: dict):
        drive_id = info.get("driveId", "")
        path = info.get("path") or ""
        if info.get("verified") and info.get("checksum") and path and path == info.get("destPath"):
            # the download was checked against the published hash: no need to read it again
            hash_cache.store(path, info.get("checksumType") or "sha256", info["checksum"])
        elif info.get("receivedSha256") and path and path == info.get("destPath"):
            hash_cache.store(path, hash_cache.RECEIVED, info["receivedSha256"])
        old = info.get("replaces") or ""
        if old and os.path.exists(old) and old != info.get("path"):
            self._offers.append(dict(info))
            self.offersChanged.emit()
        self._cache.pop(drive_id, None)
        if self.drives is not None:
            self.drives.rescan()   # free space changed
        if drive_id != self._drive_id:
            return
        if not self.downloads.has_active(drive_id):
            self.rescan()          # the queue is done: full scan and check
        else:
            # more files still to come: show this one right away, without
            # re-listing (and re-checking) the whole drive each time
            self._add_downloaded(info.get("path") or "")

    def _add_downloaded(self, path: str):
        """Adds the row of a file that just finished downloading, then checks it."""
        if not path or self._drive is None or not os.path.isfile(path) \
                or self._index_of_path(path) >= 0 or self._state == "scanning":
            return
        mount = self._drive.mount_point
        folder = os.path.relpath(os.path.dirname(path), mount)
        entry = IsoEntry(filename=os.path.basename(path), path=path,
                         folder="/" if folder == "." else folder.replace("\\", "/"),
                         size_bytes=os.path.getsize(path))
        match_distro(entry, self.catalog.db)
        self._entries.append(entry)
        self._resort(self._model.rows() + [iso_row(entry, self.catalog, self._drive.theme_icons_dir)])
        self._sync_downloads()
        self.changed.emit()
        if not entry.distro_id:
            return
        gen = self._generation
        self._pending += 1

        def on_result(result):
            self._on_result(gen, result)

        def done(_r):
            if gen != self._generation:
                return
            rows = self._model.rows()
            for r in rows:
                if r["path"] == path and r["status"] == "checking":
                    r["status"] = "unknown"
            mark_superseded(rows)      # the version it replaces is now "superseded"
            self._resort(rows)
            self._store_cache()
            self.changed.emit()
            self.resultsChanged.emit()
            self._schedule_integrity()

        run_task(lambda ctx: self._check([entry], ctx.progress),
                 on_progress=on_result, on_done=done, on_failed=lambda _m: done(None))

    def _resort(self, rows: list[dict]):
        """Puts `rows` in the model in display order, keeping the selected ISO."""
        selected = self._model.row(self._selected).get("path") if self._selected >= 0 else None
        self._model.reset(sort_rows(rows))
        i = self._index_of_path(selected) if selected and self._user_selected else -1
        self._selected = i if i >= 0 else (0 if self._model.rowCount() else -1)
        self.selectionChanged.emit()

    def _store_cache(self):
        if self._state == "done":
            self._cache[self._drive_id] = (self._checked_at, [dict(r) for r in self._model.rows()],
                                           list(self._entries), dict(self._infos))
            if self.drives is not None:
                self.drives.set_check_info(self._drive_id, self._count("outdated"),
                                           "warn" if self._count("outdated") else "ok")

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
            "corrupt": sum(1 for r in self._model.rows() if r["integrity"] == "bad"),
            "intact": sum(1 for r in self._model.rows() if r["integrity"] == "ok"),
            "verifying": len(self._hash_queue) + (1 if self._hash_path else 0),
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
