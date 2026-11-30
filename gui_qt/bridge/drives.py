"""
Ventoy drives seen by the app: detection (core.ventoy_scanner), plug /
unplug watching, current selection and user-chosen names.

Detection shells out to lsblk/findmnt/udisksctl or PowerShell, so it
always runs in the background. A cheap fingerprint of the mounted
volumes is polled every 2 s; a full scan runs when it changes, and every
30 s as a safety net.
"""

import os
import shutil
import sys
from dataclasses import dataclass
from typing import Callable, Optional

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

import core.preferences as prefs
from core.ventoy_scanner import (
    DriveHardware, VentoyDrive, _get_ventoy_version, _find_theme_dir,
    drive_brand, find_ventoy_drives, get_drive_hardware, nominal_size_gb,
)
from gui_qt.bridge.listmodel import DictListModel
from gui_qt.bridge.workers import run_task

POLL_MS = 2000
FULL_SCAN_MS = 30000


@dataclass
class DetectedDrive:
    drive: VentoyDrive
    hardware: DriveHardware
    total: int = 0
    free: int = 0

    @property
    def id(self) -> str:
        return self.hardware.volume_id


def mounts_fingerprint() -> str:
    """Changes whenever a volume is mounted or unmounted."""
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/mounts", encoding="utf-8", errors="replace") as f:
                return f.read()
        except OSError:
            return ""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            return str(ctypes.windll.kernel32.GetLogicalDrives())
        except Exception:
            return ""
    return ""


def drive_from_folder(path: str) -> Optional[VentoyDrive]:
    """A folder used as a drive (`--drive`): development and demos."""
    path = os.path.abspath(path)
    if not os.path.isdir(path):
        return None
    theme_dir, icons_dir = _find_theme_dir(path)
    vjson = os.path.join(path, "ventoy", "ventoy.json")
    return VentoyDrive(
        mount_point=path,
        label=os.path.basename(path.rstrip(os.sep)) or path,
        ventoy_version=_get_ventoy_version(path),
        theme_dir=theme_dir,
        theme_icons_dir=icons_dir,
        ventoy_json_path=vjson if os.path.isfile(vjson) else None,
    )


def default_detect(extra_folders=()) -> list[DetectedDrive]:
    drives = list(find_ventoy_drives())
    seen = {os.path.normpath(d.mount_point) for d in drives}
    for folder in extra_folders:
        d = drive_from_folder(folder)
        if d and os.path.normpath(d.mount_point) not in seen:
            drives.append(d)
    out = []
    for d in drives:
        if os.path.normpath(d.mount_point) in {os.path.abspath(f) for f in extra_folders}:
            hw = DriveHardware(volume_id="folder:" + os.path.normpath(d.mount_point))
        else:
            hw = get_drive_hardware(d.mount_point)
        try:
            usage = shutil.disk_usage(d.mount_point)
            total, free = usage.total, usage.free
        except OSError:
            total = free = 0
        out.append(DetectedDrive(drive=d, hardware=hw, total=total, free=free))
    return out


class DriveListModel(DictListModel):
    # name = the user's name for the drive ("" = none): the UI then shows
    # "Clé <brand> <nominalGb> Go", translated.
    ROLES = ("driveId", "name", "brand", "nominalGb", "label", "mountPoint", "ventoyVersion",
             "totalBytes", "freeBytes", "usedBytes", "updates", "checkState", "shortcut")


class DriveManager(QObject):
    currentChanged = Signal()
    scanningChanged = Signal()
    drivesChanged = Signal()
    readyChanged = Signal()

    def __init__(self, detect: Optional[Callable[[], list]] = None,
                 extra_folders=(), watch: bool = True, default_names=None, parent=None):
        super().__init__(parent)
        self._default_names = dict(default_names or {})
        self._detect = detect or (lambda: default_detect(extra_folders))
        self._model = DriveListModel(self)
        self._detected: list[DetectedDrive] = []
        self._current_id = ""
        self._scanning = False
        self._ready = False         # first detection finished
        self._rescan_again = False
        self._fingerprint = None
        self._check_info: dict[str, tuple[int, str]] = {}   # id -> (updates, state)

        self._poll = QTimer(self)
        self._poll.setInterval(POLL_MS)
        self._poll.timeout.connect(self._on_poll)
        self._full = QTimer(self)
        self._full.setInterval(FULL_SCAN_MS)
        self._full.timeout.connect(self.rescan)
        if watch:
            self._poll.start()
            self._full.start()

    # -- detection ------------------------------------------------------------------
    def _on_poll(self):
        fp = mounts_fingerprint()
        if self._fingerprint is not None and fp != self._fingerprint:
            self.rescan()
        self._fingerprint = fp

    @Slot()
    def rescan(self):
        if self._scanning:
            self._rescan_again = True
            return
        self._set_scanning(True)
        run_task(lambda _ctx: self._detect(), on_done=self._apply, on_failed=self._failed)

    def _failed(self, _message):
        self._set_scanning(False)
        self._mark_ready()

    def _mark_ready(self):
        if not self._ready:
            self._ready = True
            self.readyChanged.emit()

    def _apply(self, detected):
        self._set_scanning(False)
        self._detected = list(detected or [])
        self._rebuild()
        self._mark_ready()
        if self._rescan_again:
            self._rescan_again = False
            self.rescan()

    def _set_scanning(self, value):
        if value != self._scanning:
            self._scanning = value
            self.scanningChanged.emit()

    def _name_for(self, d: DetectedDrive) -> str:
        custom = (prefs.get("drive_names") or {}).get(d.id)
        if custom:
            return custom
        return self._default_names.get(d.id, "")

    def _rebuild(self):
        rows = []
        for i, d in enumerate(self._detected):
            updates, state = self._check_info.get(d.id, (0, "unknown"))
            rows.append({
                "driveId": d.id,
                "name": self._name_for(d),
                "brand": drive_brand(d.hardware, d.drive.label),
                "nominalGb": nominal_size_gb(d.hardware.disk_size),
                "label": d.drive.label,
                "mountPoint": d.drive.mount_point,
                "ventoyVersion": d.drive.ventoy_version or "",
                "totalBytes": float(d.total),
                "freeBytes": float(d.free),
                "usedBytes": float(max(0, d.total - d.free)),
                "updates": updates,
                "checkState": state,
                "shortcut": i + 1 if i < 9 else 0,
            })
        self._model.reset(rows)
        ids = [r["driveId"] for r in rows]
        if self._current_id not in ids:
            last = prefs.get("last_drive_id") or ""
            self._current_id = last if last in ids else (ids[0] if ids else "")
        self.drivesChanged.emit()
        self.currentChanged.emit()   # also when only the name / free space changed

    # -- selection ------------------------------------------------------------------
    def _index_of(self, drive_id) -> int:
        for i, r in enumerate(self._model.rows()):
            if r["driveId"] == drive_id:
                return i
        return -1

    @Slot(int)
    def select(self, index):
        row = self._model.row(index)
        if row and row["driveId"] != self._current_id:
            self._current_id = row["driveId"]
            prefs.set_key("last_drive_id", self._current_id)
            self.currentChanged.emit()

    @Slot(str)
    def rename(self, name):
        if not self._current_id:
            return
        names = dict(prefs.get("drive_names") or {})
        name = (name or "").strip()[:60]
        if name:
            names[self._current_id] = name
        else:
            names.pop(self._current_id, None)
        prefs.set_key("drive_names", names)
        self._rebuild()

    def set_check_info(self, drive_id: str, updates: int, state: str) -> None:
        """Called by the session once a drive's ISOs have been checked."""
        self._check_info[drive_id] = (updates, state)
        i = self._index_of(drive_id)
        if i >= 0:
            self._model.update_row(i, updates=updates, checkState=state)
            if drive_id == self._current_id:
                self.currentChanged.emit()

    def current_detected(self) -> Optional[DetectedDrive]:
        return next((d for d in self._detected if d.id == self._current_id), None)

    # -- QML properties -------------------------------------------------------------
    def _get_model(self):
        return self._model

    model = Property(QObject, _get_model, constant=True)

    def _get_count(self):
        return self._model.rowCount()

    count = Property(int, _get_count, notify=drivesChanged)

    def _get_current_index(self):
        return self._index_of(self._current_id)

    currentIndex = Property(int, _get_current_index, notify=currentChanged)

    def _get_current(self):
        i = self._index_of(self._current_id)
        return dict(self._model.row(i)) if i >= 0 else {}

    current = Property("QVariantMap", _get_current, notify=currentChanged)

    def _get_has_drive(self):
        return bool(self._current_id)

    hasDrive = Property(bool, _get_has_drive, notify=currentChanged)

    def _get_scanning(self):
        return self._scanning

    scanning = Property(bool, _get_scanning, notify=scanningChanged)

    def _get_ready(self):
        return self._ready

    ready = Property(bool, _get_ready, notify=readyChanged)
