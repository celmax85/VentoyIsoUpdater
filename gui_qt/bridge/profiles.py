"""
Drive profiles (V2-Profils and the sidebar list), stored by core.profiles
next to the preferences and compared with the drive currently open.

The file is watched: a profile created, imported or edited elsewhere shows
up without a restart. The selected profile has one row per ISO with its
rule (latest / LTS / pinned), its state on the drive and the action that
makes it conform (update, add, or the download page for manual systems).
"""

import os
from typing import Callable, Optional

from PySide6.QtCore import Property, QFileSystemWatcher, QObject, QUrl, Signal, Slot

from core import profiles as core_profiles
from core.version_checker import MANUAL_CHECKERS, fetch_all_versions
from gui_qt.bridge.listmodel import DictListModel
from gui_qt.bridge.workers import run_task

MB = 1024 ** 2
ACTIVE = ("queued", "running", "paused", "waiting")


def local_path(url_or_path: str) -> str:
    if url_or_path.startswith("file:"):
        return QUrl(url_or_path).toLocalFile()
    return url_or_path


class ProfileListModel(DictListModel):
    ROLES = ("profileId", "name", "state", "total", "conform", "outdated", "missing", "sizeBytes")


class ProfileItemModel(DictListModel):
    ROLES = ("distroId", "name", "logo", "tint", "rule", "version", "status", "localVersion",
             "target", "sizeBytes", "busy", "manual", "supportsLts", "pinTo")


class ProfileManager(QObject):
    changed = Signal()             # list, selection, states
    pickerChanged = Signal()
    message = Signal(str, str)     # kind, key (QML turns it into a sentence)

    def __init__(self, session=None, path: str = "", parent=None, catalog=None, downloads=None,
                 add_isos=None, all_versions: Optional[Callable] = None):
        super().__init__(parent)
        self._path = path or core_profiles.profiles_path()
        self._session = session
        self.catalog = catalog
        self.downloads = downloads
        self.add_isos = add_isos          # set by the app once created (it needs us first)
        self._all_versions = all_versions or fetch_all_versions
        self._model = ProfileListModel(self)
        self._items = ProfileItemModel(self)
        self._profiles: list = []
        self._current = ""
        self._lts: dict[str, Optional[str]] = {}     # distro id -> newest LTS (None: unknown)
        self._lts_loading: set = set()
        self._fetching: set = set()                  # distro ids whose version list is loading
        self._picker_query = ""
        self._watcher = QFileSystemWatcher(self)
        self._watcher.fileChanged.connect(lambda _p: self.reload())
        self._watcher.directoryChanged.connect(lambda _p: self.reload())
        if session is not None:
            session.resultsChanged.connect(self.refresh)
            session.changed.connect(self._on_session_changed)
        if downloads is not None:
            downloads.changed.connect(self.refresh)
        self.reload()

    # -- storage ----------------------------------------------------------------------------
    def _watch(self):
        for p in (self._path, os.path.dirname(self._path)):
            if os.path.exists(p) and p not in self._watcher.files() + self._watcher.directories():
                self._watcher.addPath(p)

    @Slot()
    def reload(self):
        self._profiles = core_profiles.load_profiles(self._path)
        if not any(p.id == self._current for p in self._profiles):
            self._current = self._profiles[0].id if self._profiles else ""
        self._watch()
        self.refresh()

    def _save(self):
        core_profiles.save_profiles(self._profiles, self._path)
        self._watch()
        self.refresh()

    def _profile(self, profile_id=None):
        pid = self._current if profile_id is None else profile_id
        return next((p for p in self._profiles if p.id == pid), None)

    def _on_session_changed(self):
        # a drive was removed / opened: states go back to "unknown"
        if self._session is not None and not self._session.has_results():
            self.refresh()

    # -- catalog helpers ------------------------------------------------------------------------
    def _cfg(self, distro_id) -> dict:
        if self.catalog is None:
            return {"id": distro_id}
        return self.catalog.get(distro_id) or {"id": distro_id}

    def _approx(self, distro_id) -> float:
        return float(self._cfg(distro_id).get("approx_size_mb", 0) * MB)

    def _drive_rows(self, distro_id):
        if self._session is None or not self._session.has_results():
            return []
        return [r for r in self._session.model.rows() if r["distroId"] == distro_id]

    def _latest(self) -> dict:
        out = {}
        if self._session is not None and self._session.has_results():
            for r in self._session.model.rows():
                if r["distroId"] and r["latestVersion"]:
                    out[r["distroId"]] = r["latestVersion"]
        return out

    def _busy(self) -> dict:
        out = {d: "fetching" for d in self._fetching}
        if self.downloads is not None and self._session is not None:
            drive_id = getattr(self._session, "_drive_id", "")
            for r in self.downloads.model.rows():
                if r["distroId"] and r["state"] in ACTIVE and r["driveId"] == drive_id:
                    out.setdefault(r["distroId"], "queued")
        return out

    # -- comparison ---------------------------------------------------------------------------------
    def _statuses(self, prof):
        if self._session is None or not self._session.has_results():
            return None
        lts = {k: v for k, v in self._lts.items() if v}
        return core_profiles.item_statuses(prof, self._session.drive_isos(), self._latest(), lts)

    def _need_lts(self):
        """Loads the version list of every LTS item once (newest LTS)."""
        for prof in self._profiles:
            for it in prof.items:
                d = it.distro_id
                if it.rule != "lts" or d in self._lts or d in self._lts_loading:
                    continue
                cfg = self._cfg(d)
                if "checker" not in cfg and self.catalog is not None:
                    continue
                self._lts_loading.add(d)

                def done(infos, d=d):
                    self._lts_loading.discard(d)
                    self._lts[d] = core_profiles.newest_lts(d, [i.version for i in infos or [] if i.version
                                                                and getattr(i, "stable", True)])
                    self.refresh()

                run_task(lambda _c, cfg=cfg: self._all_versions(cfg), on_done=done,
                         on_failed=lambda _m, d=d: done([], d))

    def _size(self, prof) -> float:
        total = 0.0
        for it in prof.items:
            rows = self._drive_rows(it.distro_id)
            total += max((r["sizeBytes"] for r in rows), default=0.0) or self._approx(it.distro_id)
        return total

    @Slot()
    def refresh(self):
        self._need_lts()
        rows = []
        for p in self._profiles:
            st = self._statuses(p)
            if st is None:
                state, counts = "unknown", (0, 0, 0)
            else:
                cmp = core_profiles.comparison_from_statuses(st)
                state = cmp.state
                counts = (len(cmp.conform), len(cmp.outdated), len(cmp.missing))
            rows.append({
                "profileId": p.id, "name": p.name, "state": state, "total": len(p.items),
                "conform": counts[0], "outdated": counts[1], "missing": counts[2],
                "sizeBytes": self._size(p),
            })
        if rows != self._model.rows():
            self._model.reset(rows)
        self._fill_items()
        self.changed.emit()

    def _fill_items(self):
        prof = self._profile()
        if prof is None:
            self._items.reset([])
            return
        st = self._statuses(prof)
        by_id = {s.item.distro_id: s for s in st} if st is not None else {}
        busy = self._busy()
        latest = self._latest()
        rows = []
        for it in prof.items:
            cfg = self._cfg(it.distro_id)
            s = by_id.get(it.distro_id)
            drive = self._drive_rows(it.distro_id)
            if s is not None and s.status == "outdated":
                size = max((r["latestSizeBytes"] for r in drive), default=0.0) or self._approx(it.distro_id)
            else:
                size = self._approx(it.distro_id)
            local = s.local_version if s else None
            rows.append({
                "distroId": it.distro_id, "name": cfg.get("name", it.distro_id),
                "logo": self.catalog.logo_url(it.distro_id) if self.catalog is not None else "",
                "tint": self.catalog.color(it.distro_id) if self.catalog is not None else "",
                "rule": it.rule, "version": it.version or "",
                "status": s.status if s else "unknown",
                "localVersion": local or "", "target": (s.target if s else None) or "",
                "sizeBytes": float(size), "busy": busy.get(it.distro_id, ""),
                "manual": cfg.get("checker") in MANUAL_CHECKERS,
                "supportsLts": core_profiles.supports_lts(it.distro_id),
                "pinTo": it.version or local or latest.get(it.distro_id, ""),
            })
        if rows != self._items.rows():
            if [r["distroId"] for r in rows] == [r["distroId"] for r in self._items.rows()]:
                for i, row in enumerate(rows):
                    if row != self._items.row(i):
                        self._items.update_row(i, **row)
            else:
                self._items.reset(rows)

    # -- selection and editing --------------------------------------------------------------------
    @Slot(str)
    def select(self, profile_id):
        if profile_id != self._current and self._profile(profile_id) is not None:
            self._current = profile_id
            self.refresh()

    @Slot(str, "QVariantList", result=str)
    def create(self, name, distro_ids):
        """New profile with these systems (latest version of each); saved at
        once. A name already used gets " (2)", " (3)"..."""
        return self.create_items(name, [(i, "latest", None) for i in distro_ids])

    def create_items(self, name, items):
        """New profile from (distro id, rule, version) triples; returns its id."""
        seen, out = set(), []
        for distro_id, rule, version in items:
            if distro_id in seen:
                continue
            seen.add(distro_id)
            if rule not in core_profiles.RULES or (rule == "pinned" and not version):
                rule, version = "latest", None
            out.append(core_profiles.ProfileItem(distro_id, rule, version if rule == "pinned" else None))
        prof = core_profiles.Profile(self._free_name(name), out)
        self._profiles.append(prof)
        if not self._current:
            self._current = prof.id
        self._save()
        return prof.id

    def _free_name(self, name, ignore=None):
        names = {p.name for p in self._profiles if p.id != ignore}
        base = (name or "").strip() or "Profil"
        final, n = base, 2
        while final in names:
            final, n = "%s (%d)" % (base, n), n + 1
        return final

    @Slot(str, result=str)
    def newProfile(self, name):
        pid = self.create(name, [])
        self.select(pid)
        return pid

    @Slot(str, str)
    def rename(self, profile_id, name):
        prof = self._profile(profile_id)
        if prof is not None and name.strip() and name.strip() != prof.name:
            prof.name = self._free_name(name, ignore=profile_id)
            self._save()

    @Slot(str)
    def remove(self, profile_id):
        prof = self._profile(profile_id)
        if prof is None:
            return
        i = self._profiles.index(prof)
        self._profiles.remove(prof)
        if self._current == profile_id:
            nxt = self._profiles[min(i, len(self._profiles) - 1)] if self._profiles else None
            self._current = nxt.id if nxt else ""
        self._save()

    @Slot("QVariantList")
    def addItems(self, distro_ids):
        prof = self._profile()
        if prof is None:
            return
        have = {it.distro_id for it in prof.items}
        new = [core_profiles.ProfileItem(d) for d in dict.fromkeys(distro_ids) if d not in have]
        if new:
            prof.items.extend(new)
            self._save()
            self.pickerChanged.emit()

    @Slot(str)
    def removeItem(self, distro_id):
        prof = self._profile()
        if prof is None:
            return
        before = len(prof.items)
        prof.items = [it for it in prof.items if it.distro_id != distro_id]
        if len(prof.items) != before:
            self._save()
            self.pickerChanged.emit()

    @Slot(str, str, str)
    def setRule(self, distro_id, rule, version=""):
        prof = self._profile()
        if prof is None or rule not in core_profiles.RULES:
            return
        for i, it in enumerate(prof.items):
            if it.distro_id != distro_id:
                continue
            if rule == "pinned" and not version:
                return
            new = core_profiles.ProfileItem(distro_id, rule, version if rule == "pinned" else None)
            if new != it:
                prof.items[i] = new
                self._save()
            return

    @Slot(str, result="QVariantList")
    def distroIds(self, profile_id):
        """The systems of a profile (to fill a new drive with it)."""
        prof = self._profile(profile_id)
        return [it.distro_id for it in prof.items] if prof else []

    # -- making the drive conform -----------------------------------------------------------------
    @Slot(str)
    def fixItem(self, distro_id):
        prof = self._profile()
        st = self._statuses(prof) if prof is not None else None
        s = next((x for x in st or [] if x.item.distro_id == distro_id), None)
        if s is None or s.status == "conform" or distro_id in self._busy():
            return
        self._fix(s)

    @Slot()
    def fixAll(self):
        prof = self._profile()
        st = self._statuses(prof) if prof is not None else None
        busy = self._busy()
        todo = [s for s in st or [] if s.status != "conform" and s.item.distro_id not in busy
                and self._cfg(s.item.distro_id).get("checker") not in MANUAL_CHECKERS]
        latest_updates = [s for s in todo if s.status == "outdated" and s.item.rule == "latest"]
        if latest_updates and self._session is not None:
            # one request: the session checks the free space for all of them at once
            paths = {r["path"] for s in latest_updates for r in self._drive_rows(s.item.distro_id)
                     if r["status"] == "outdated"}
            rows = [i for i, r in enumerate(self._session.model.rows()) if r["path"] in paths]
            self._session._request_updates([self._session.model.row(i) for i in rows])
        for s in todo:
            if s not in latest_updates:
                self._fix(s)

    def _fix(self, s):
        d = s.item.distro_id
        cfg = self._cfg(d)
        if cfg.get("checker") in MANUAL_CHECKERS:
            if self.add_isos is not None:
                self.add_isos.openHomepage(d)
            return
        if s.item.rule == "latest":
            if s.status == "outdated" and self._session is not None:
                for i, r in enumerate(self._session.model.rows()):
                    if r["distroId"] == d and r["status"] == "outdated":
                        self._session.updateIso(i)
                        return
            if s.status == "missing" and self.add_isos is not None:
                self.add_isos.add(d)
            return
        # LTS / pinned: a specific version, picked from the version list
        target = s.target
        if not target:
            self.message.emit("error", "unavailable:" + cfg.get("name", d))
            return
        replaces, old = "", ""
        if s.status == "outdated":
            rows = sorted(self._drive_rows(d), key=lambda r: core_profiles.version_key(r["localVersion"]))
            if rows:
                replaces, old = rows[0]["path"], rows[0]["localVersion"]
        self._fetching.add(d)
        self.refresh()

        def done(infos):
            self._fetching.discard(d)
            info = next((i for i in infos or [] if i.version == target and i.download_url), None)
            if info is None or self.add_isos is None or not self.add_isos._enqueue(cfg, info, replaces, old):
                self.message.emit("error", "unavailable:" + cfg.get("name", d))
            self.refresh()

        run_task(lambda _c: self._all_versions(cfg), on_done=done, on_failed=lambda _m: done([]))

    # -- import / export ------------------------------------------------------------------------------
    @Slot(str)
    def exportCurrent(self, url):
        prof = self._profile()
        if prof is None:
            return
        path = local_path(url)
        if not path.endswith(core_profiles.PROFILE_EXTENSION):
            path += core_profiles.PROFILE_EXTENSION
        try:
            core_profiles.export_profile(prof, path)
        except OSError:
            self.message.emit("error", "export")
            return
        self.message.emit("info", "exported:" + os.path.basename(path))

    @Slot(str)
    def importFile(self, url):
        try:
            prof = core_profiles.import_profile(local_path(url))
        except (OSError, ValueError, TypeError):
            self.message.emit("error", "import")
            return
        prof.name = self._free_name(prof.name)
        self._profiles.append(prof)
        self._current = prof.id
        self._save()
        self.message.emit("info", "imported:" + prof.name)

    # -- "add an ISO to the profile" picker ---------------------------------------------------------
    def _get_picker_query(self):
        return self._picker_query

    def _set_picker_query(self, value):
        if value != self._picker_query:
            self._picker_query = value
            self.pickerChanged.emit()

    pickerQuery = Property(str, _get_picker_query, _set_picker_query, notify=pickerChanged)

    def _get_picker(self):
        if self.catalog is None:
            return []
        from gui_qt.bridge.addisos import matches
        prof = self._profile()
        have = {it.distro_id for it in prof.items} if prof else set()
        distros = [d for d in self.catalog.db.get("distros", []) if "id" in d]
        q = self._picker_query.strip()
        found = [d for d in distros if matches(d, q)] if q else distros
        found.sort(key=lambda d: d.get("name", "").lower())
        return [{"distroId": d["id"], "name": d.get("name", d["id"]), "category": d.get("category", ""),
                 "logo": self.catalog.logo_url(d["id"]), "color": self.catalog.color(d["id"]),
                 "inProfile": d["id"] in have} for d in found[:60]]

    picker = Property("QVariantList", _get_picker, notify=pickerChanged)

    # -- QML properties ---------------------------------------------------------------------------
    def _get_model(self):
        return self._model

    model = Property(QObject, _get_model, constant=True)

    def _get_items(self):
        return self._items

    items = Property(QObject, _get_items, constant=True)

    def _get_count(self):
        return self._model.rowCount()

    count = Property(int, _get_count, notify=changed)

    def _get_current_id(self):
        return self._current

    currentId = Property(str, _get_current_id, notify=changed)

    def _get_current(self):
        prof = self._profile()
        if prof is None:
            return {}
        row = next((r for r in self._model.rows() if r["profileId"] == prof.id), {})
        items = self._items.rows()
        todo = [r for r in items if r["status"] in ("outdated", "missing") and not r["manual"] and not r["busy"]]
        return {**row, "fixCount": len(todo), "fixBytes": float(sum(r["sizeBytes"] for r in todo)),
                "manualTodo": sum(1 for r in items if r["status"] in ("outdated", "missing") and r["manual"]),
                "busyCount": sum(1 for r in items if r["busy"])}

    current = Property("QVariantMap", _get_current, notify=changed)
