"""
"Créer une clé Ventoy" wizard (V2-CreerCle): 1. the USB drive, 2. settings,
3. check, 4. installation, then "Ta clé est prête".

USB drives come from core.ventoy_installer.find_usb_drives() (removable
disks only, Ventoy drives left out: updating Ventoy is done from Ma clé).
The latest Ventoy release is fetched and checked (SHA-256) in the background
as soon as the wizard opens; it is checked again and run from a fresh copy
at install time (prepare_verified_ventoy). Everything that touches the
system is injected, so tests and the demo never run the real installer.
"""

import os
import re
import shutil
from typing import Callable, Optional

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from core import ventoy_installer as vi
from core.logger import logger
from core.ventoy_scanner import nominal_size_gb
from gui_qt.bridge.listmodel import DictListModel
from gui_qt.bridge.workers import run_task

BIG_DRIVE = 256 * 1000 ** 3      # above this it is probably an external disk
GENERIC_MODELS = re.compile(r"^(vendorco|productcode|generic|usb|mass|storage|disk|flash|\s)+$", re.I)
AFTERS = ("none", "profile", "pick")
WAIT_DRIVE_MS = 25000            # how long we wait for the new drive to show up


def vi_manual(cfg: dict) -> bool:
    from core.version_checker import is_manual
    return is_manual(cfg)


class UsbListModel(DictListModel):
    ROLES = ("device", "name", "sizeBytes", "nominalGb", "files", "usedBytes", "big", "mountPoint")


def drive_name(usb) -> str:
    """"SanDisk Ultra", else the volume label, else ""."""
    model = (getattr(usb, "model", "") or "").strip()
    if model and not GENERIC_MODELS.match(model):
        return model
    return usb.label or ""


def drive_content(mountpoints) -> tuple[int, float]:
    """(number of files and folders at the top, used bytes) of a mounted
    drive; (-1, 0) when nothing is mounted (content unknown)."""
    for mp in mountpoints or []:
        try:
            names = [n for n in os.listdir(mp) if not n.startswith(".")
                     and n not in ("System Volume Information", "$RECYCLE.BIN")]
            used = sum(os.path.getsize(os.path.join(mp, n)) if os.path.isfile(os.path.join(mp, n))
                       else 0 for n in names)
            if names and not used:
                used = shutil.disk_usage(mp).used
            return len(names), float(used)
        except OSError:
            continue
    return -1, 0.0


def default_scan() -> list[dict]:
    rows = []
    for usb in vi.find_usb_drives(exclude_ventoy=True):
        files, used = drive_content(usb.mountpoints)
        rows.append({
            "device": usb.device, "name": drive_name(usb), "sizeBytes": float(usb.size_bytes),
            "nominalGb": nominal_size_gb(usb.size_bytes),
            "files": files, "usedBytes": used, "big": usb.size_bytes > BIG_DRIVE,
            "mountPoint": usb.mountpoints[0] if usb.mountpoints else "",
        })
    return rows


def version_of(script: Optional[str]) -> str:
    m = re.search(r"ventoy-([\d.]+)", script or "")
    return m.group(1) if m else ""


def default_prepare(ctx) -> dict:
    """Latest Ventoy, downloaded into the cache when needed (checked against
    the official SHA-256 by download_ventoy)."""
    latest = vi.get_ventoy_latest_version()
    script = vi.find_cached_ventoy()
    if latest and version_of(script) != latest:
        ctx.progress(0.0)
        folder = vi.download_ventoy(latest, vi.get_ventoy_cache_dir(),
                                    on_progress=lambda d, t: ctx.progress(d / t if t else 0.0))
        if folder:
            script = vi.find_ventoy_in_dir(folder) or script
    if not script:
        script = vi.find_ventoy_binary()
    return {"script": script or "", "version": version_of(script),
            "latest": bool(latest) and version_of(script) == latest, "offline": not latest}


def default_install(device, script, options, on_line) -> tuple[bool, str]:
    prepared = vi.prepare_verified_ventoy(script)
    if not prepared:
        return False, "verify"
    run_script, tmp_dir = prepared
    try:
        return vi.install_ventoy(device, run_script, options=options, on_line=on_line)
    finally:
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)


class DriveCreator(QObject):
    changed = Signal()
    logChanged = Signal()
    finished = Signal(str)          # after: "none" | "profile" | "pick"
    failed = Signal()               # the installation failed (error sound)

    def __init__(self, drives=None, session=None, add_isos=None, profiles=None, catalog=None,
                 scan: Optional[Callable] = None, prepare: Optional[Callable] = None,
                 install: Optional[Callable] = None, mount: Optional[Callable] = None,
                 parent=None):
        super().__init__(parent)
        self.drives, self.session, self.add_isos = drives, session, add_isos
        self.profiles, self.catalog = profiles, catalog
        self._scan = scan or default_scan
        self._prepare = prepare or default_prepare
        self._install = install or default_install
        self._mount = mount or vi.mount_first_partition_linux
        self._usb = UsbListModel(self)
        self._scanning = False
        self._poll = QTimer(self)
        self._poll.setInterval(2500)
        self._poll.timeout.connect(self.refreshUsb)
        self._listening = False
        self._wait = QTimer(self)
        self._wait.setInterval(1500)
        self._wait.timeout.connect(self._look_for_new_drive)
        self._reset()

    def _reset(self):
        self._open = False
        self._step = 1
        self._device = ""
        self._label = "Ventoy"
        self._after = "none"
        self._profile = ""
        self._gpt = False
        self._secure_boot = True
        self._reserve_gb = 0
        self._ack = False
        self._ventoy = {"state": "idle", "version": "", "progress": 0.0, "latest": False, "script": ""}
        self._phase = ""
        self._log: list[str] = []
        self._result = ""          # "" | "ok" | "failed" | "waiting"
        self._error = ""
        self._before_ids: set = set()
        self._waited = 0
        self._mount_tried = False

    # -- opening / USB drives ----------------------------------------------------------
    @Slot()
    def start(self):
        """Opens the wizard from scratch."""
        if self._step == 4 and self._result == "":
            return        # an installation is running: never reset it
        self._reset()
        self._open = True
        self._usb.reset([])
        self.changed.emit()
        self.logChanged.emit()
        self.refreshUsb()
        self._poll.start()
        self._prepare_ventoy()

    @Slot()
    def close(self):
        if self._step == 4 and self._result == "":
            return
        self._open = False
        self._poll.stop()
        self._wait.stop()
        self.changed.emit()

    @Slot()
    def refreshUsb(self):
        if self._scanning or self._step > 1:
            return
        self._scanning = True

        def done(rows):
            self._scanning = False
            rows = list(rows or [])
            if rows != self._usb.rows():
                self._usb.reset(rows)
            if self._device not in [r["device"] for r in rows]:
                self._device = rows[0]["device"] if len(rows) == 1 else ""
                self._ack = False
            self.changed.emit()

        def failed(_m):
            self._scanning = False

        run_task(lambda _ctx: self._scan(), on_done=done, on_failed=failed)

    def _prepare_ventoy(self):
        self._ventoy.update(state="checking", progress=0.0)

        def progress(p):
            self._ventoy.update(state="downloading", progress=float(p))
            self.changed.emit()

        def done(info):
            info = info or {}
            ok = bool(info.get("script"))
            self._ventoy.update(state="ready" if ok else "error", version=info.get("version", ""),
                                latest=bool(info.get("latest")), script=info.get("script", ""),
                                offline=bool(info.get("offline")))
            self.changed.emit()

        def failed(_m):
            self._ventoy.update(state="error")
            self.changed.emit()

        run_task(self._prepare, on_done=done, on_failed=failed, on_progress=progress)

    @Slot()
    def retryVentoy(self):
        self._prepare_ventoy()
        self.changed.emit()

    # -- navigation ----------------------------------------------------------------------
    def _current_row(self) -> dict:
        return next((r for r in self._usb.rows() if r["device"] == self._device), {})

    def _can_next(self) -> bool:
        if self._step == 1:
            return bool(self._current_row())
        if self._step == 2:
            return self._ventoy["state"] == "ready" and (self._after != "profile" or bool(self._profile))
        if self._step == 3:
            return self._ack and self._ventoy["state"] == "ready" and bool(self._current_row())
        return False

    @Slot()
    def next(self):
        if not self._can_next():
            return
        if self._step == 3:
            self._run_install()
            return
        self._step += 1
        self.changed.emit()

    @Slot()
    def back(self):
        if self._step in (2, 3):
            self._step -= 1
            self._ack = False
            self.changed.emit()

    @Slot(str)
    def pick(self, device):
        if self._step == 1 and any(r["device"] == device for r in self._usb.rows()):
            self._device = device
            self._ack = False
            self.changed.emit()

    # -- installation -------------------------------------------------------------------
    def _options(self) -> vi.InstallOptions:
        return vi.InstallOptions(label=self._label, gpt=self._gpt, secure_boot=self._secure_boot,
                                 reserve_mb=self._reserve_gb * 1024)

    def commandPreview(self) -> str:
        args = vi.install_option_args(self._options(), "Linux")
        return " ".join(["Ventoy2Disk.sh", "-i", *[('"%s"' % a if " " in a else a) for a in args],
                         self._device])

    def _append(self, line: str):
        line = line.rstrip()
        if not line:
            return
        self._log.append(line)
        phase = vi.install_phase(line)
        if phase and phase != "done":
            self._phase = phase
            self.changed.emit()
        self.logChanged.emit()

    def _run_install(self):
        device, script, options = self._device, self._ventoy["script"], self._options()
        self._poll.stop()
        self._step, self._phase, self._result, self._error = 4, "unmount", "", ""
        self._log = ["$ " + self.commandPreview()]
        if self.drives is not None:
            self._before_ids = {r["driveId"] for r in self.drives.model.rows()}
        self.changed.emit()
        self.logChanged.emit()
        logger.info("Installing Ventoy on %s (%s)", device, script)

        def work(ctx):
            return self._install(device, script, options, ctx.progress)

        def done(res):
            ok, output = res
            if ok:
                self._phase = "done"
                self._result = "waiting"
                self._waited = 0
                self._mount_tried = False
                self._wait.start()
                if self.drives is not None and not self._listening:
                    self.drives.drivesChanged.connect(self._on_drives_changed)
                    self._listening = True
                self._look_for_new_drive()
            else:
                self._result = "failed"
                self._error = self._explain(output)
                if output and output != "verify" and output.strip() not in "\n".join(self._log):
                    self._log += output.strip().splitlines()[-30:]
            self.changed.emit()
            self.logChanged.emit()
            if not ok:
                self.failed.emit()

        def failed(msg):
            self._result, self._error = "failed", msg
            self.changed.emit()
            self.failed.emit()

        run_task(work, on_done=done, on_failed=failed, on_progress=lambda l: self._append(str(l)))

    @staticmethod
    def _explain(output: str) -> str:
        """Error kinds QML turns into a sentence."""
        low = (output or "").lower()
        if output == "verify":
            return "verify"
        if "not authorized" in low or "dismissed" in low or "authentication" in low:
            return "auth"
        if "démonter" in low or "umount" in low or "busy" in low or "occupé" in low:
            return "busy"
        if "already contains a ventoy" in low:
            return "already"
        return "other"

    def _look_for_new_drive(self):
        """After the install: the drive comes back as a Ventoy drive once the
        system mounts it. We mount it ourselves if it doesn't."""
        if self._result != "waiting":
            return
        if self.drives is None:
            self._finish(True)
            return
        new = [r for r in self.drives.model.rows() if r["driveId"] not in self._before_ids]
        if new:
            self._stop_waiting()
            idx = self.drives.model.rows().index(new[0])
            self.drives.select(idx)
            if self._label and self._label != "Ventoy":
                self.drives.rename(self._label)
            self._finish(True)
            return
        if self.sender() is self._wait:
            self._waited += self._wait.interval()
        if self._waited >= 4000 and not self._mount_tried:
            self._mount_tried = True
            device = self._device
            run_task(lambda _c: self._mount(device), on_done=lambda _r: self.drives.rescan())
        elif not self.drives.scanning:
            self.drives.rescan()
        if self._waited >= WAIT_DRIVE_MS:
            self._finish(False)   # installed fine; the drive will show up when replugged

    def _on_drives_changed(self):
        if self._result == "waiting":
            self._look_for_new_drive()

    def _stop_waiting(self):
        self._wait.stop()
        if self._listening:
            self.drives.drivesChanged.disconnect(self._on_drives_changed)
            self._listening = False

    def _finish(self, found: bool):
        self._stop_waiting()
        self._result = "ok" if found else "replug"
        self._step = 5
        if found:
            self._mark_new_drive()
        if self._after == "profile" and self.add_isos is not None and self.profiles is not None and found:
            for distro_id in self._fillable(self.profiles.distroIds(self._profile)):
                self.add_isos.add(distro_id)
        self.changed.emit()
        self.finished.emit(self._after)

    def _mark_new_drive(self):
        """Writes on the new drive which version of the app created it
        (core.drive_layout): a later version offers to reorganize it."""
        det = self.drives.current_detected() if self.drives is not None else None
        mount = getattr(getattr(det, "drive", None), "mount_point", "")
        if not mount:
            return
        from core import drive_layout
        from core.version import APP_VERSION
        run_task(lambda _c: drive_layout.write_marker(mount, APP_VERSION))

    def _fillable(self, ids) -> list:
        """Systems downloaded on their own: Windows (manual download from
        Microsoft's site) is left out instead of opening the browser."""
        if self.catalog is None:
            return list(ids)
        db = {d["id"]: d for d in self.catalog.db.get("distros", []) if "id" in d}
        return [i for i in ids if i in db and not vi_manual(db[i])]

    # -- QML properties -----------------------------------------------------------------
    def _prop(name, kind, convert=None, check=None, reset_ack=False, notify=changed):
        attr = "_" + name

        def get(self):
            return getattr(self, attr)

        def set_(self, value):
            value = convert(value) if convert else value
            if check is not None and not check(value):
                return
            if value != getattr(self, attr):
                setattr(self, attr, value)
                if reset_ack:
                    self._ack = False
                self.changed.emit()
        return Property(kind, get, set_, notify=notify)

    label = _prop("label", str, convert=lambda v: "".join(
        ch for ch in (v or "") if ch.isprintable() and ch not in '"*/:<>?\\|')[:15])
    after = _prop("after", str, check=lambda v: v in AFTERS)
    profile = _prop("profile", str)
    gpt = _prop("gpt", bool, reset_ack=True)
    secureBoot = _prop("secure_boot", bool, reset_ack=True)
    reserveGb = _prop("reserve_gb", int, convert=lambda v: max(0, min(int(v or 0), 4096)), reset_ack=True)
    ack = _prop("ack", bool)
    del _prop

    def _get_open(self):
        return self._open

    isOpen = Property(bool, _get_open, notify=changed)

    def _get_step(self):
        return self._step

    step = Property(int, _get_step, notify=changed)

    def _get_device(self):
        return self._device

    device = Property(str, _get_device, notify=changed)

    def _get_current(self):
        return self._current_row()

    current = Property("QVariantMap", _get_current, notify=changed)

    def _get_can_next(self):
        return self._can_next()

    canNext = Property(bool, _get_can_next, notify=changed)

    def _get_ventoy(self):
        return dict(self._ventoy)

    ventoy = Property("QVariantMap", _get_ventoy, notify=changed)

    def _get_phase(self):
        return self._phase

    phase = Property(str, _get_phase, notify=changed)

    def _get_result(self):
        return self._result

    result = Property(str, _get_result, notify=changed)

    def _get_error(self):
        return self._error

    error = Property(str, _get_error, notify=changed)

    def _get_log(self):
        return "\n".join(self._log)

    log = Property(str, _get_log, notify=logChanged)

    def _get_usb(self):
        return self._usb

    usbDrives = Property(QObject, _get_usb, constant=True)

    def _get_command(self):
        return self.commandPreview()

    command = Property(str, _get_command, notify=changed)

    def _get_profiles(self):
        if self.profiles is None:
            return []
        out = []
        for r in self.profiles.model.rows():
            ids = self._fillable(self.profiles.distroIds(r["profileId"]))
            size = 0.0
            if self.catalog is not None:
                db = {d["id"]: d for d in self.catalog.db.get("distros", []) if "id" in d}
                size = float(sum((db.get(i) or {}).get("approx_size_mb", 0) for i in ids) * 1024 ** 2)
            out.append({"profileId": r["profileId"], "name": r["name"], "count": len(ids), "sizeBytes": size})
        return out

    profileList = Property("QVariantList", _get_profiles, notify=changed)
