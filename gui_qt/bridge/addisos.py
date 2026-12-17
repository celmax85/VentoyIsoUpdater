"""
"Ajouter des ISO" (V2-Ajouter): needs, simple cards, ready-made selections,
search and the full catalogue, plus the version browser ("Choisir une autre
version") and the selection editor (which systems, which version of each).

Every card shows the version "+ Ajouter" will download: while the page is
shown (`active`), the latest version of the visible cards is asked once in
the background and kept for the session; the full catalogue is not asked
all at once.

The texts (summary, level, needs, selections) come from data/distros.json;
rows carry both languages, QML picks the current one. "+ Ajouter" asks the
distro's source for its latest version in the background, then queues the
download in the global queue (gui_qt.bridge.downloads) into the folder
core.iso_manager.suggest_dest_folder() picks on the current drive.
"""

import os
import unicodedata
from typing import Callable, Optional

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from core import profiles as core_profiles
from core.iso_manager import SUPPORTED_CHECKSUMS, get_download_path, suggest_dest_folder
from core.version_checker import fetch_all_versions, fetch_latest, is_manual
from gui_qt.bridge.listmodel import DictListModel
from gui_qt.bridge.session import parse_size_hint
from gui_qt.bridge.workers import run_task

LEVELS = ("beginner", "intermediate", "advanced")
PREFETCH = 12      # search results whose version is asked for
CATEGORIES = ("linux", "windows", "tools", "server", "security", "gaming", "bsd")
ACTIVE = ("queued", "running", "paused", "waiting")
MB = 1024 ** 2


class DistroListModel(DictListModel):
    # editions: the other desktops of the same system (data/distros.json
    # "families"), chosen after "+ Ajouter": [{distroId, labelFr, labelEn,
    # onDrive, addState, isDefault}], [] for a system with a single edition
    ROLES = ("distroId", "name", "summaryFr", "summaryEn", "level", "category", "arch",
             "sizeBytes", "logo", "color", "onDrive", "addState", "manual", "homepage",
             "version", "versionState", "editions")


class SelectionItemModel(DictListModel):
    """The systems of the selection being edited."""
    ROLES = ("distroId", "name", "logo", "tint", "include", "rule", "version", "latestVersion",
             "ltsVersion", "supportsLts", "onDrive", "localVersion", "sizeBytes", "manual", "loading",
             "addState")


class VersionListModel(DictListModel):
    ROLES = ("version", "label", "filename", "stable", "sizeBytes", "arch", "isLatest",
             "onDrive", "state")


def fold(text: str) -> str:
    """Lower case without accents: "Sécu" and "secu" are the same search."""
    return "".join(c for c in unicodedata.normalize("NFD", text.lower())
                   if not unicodedata.combining(c))


def matches(cfg: dict, query: str) -> bool:
    """Search over name, id, category, summaries and edition (desktop);
    every word must match."""
    hay = fold(" ".join([cfg.get("name", ""), cfg.get("id", "").replace("_", " "), cfg.get("category", ""),
                         *(cfg.get("summary") or {}).values(), *(cfg.get("edition") or {}).values()]))
    return all(word in hay for word in fold(query).split())


class AddIsos(QObject):
    changed = Signal()            # need / query / filters / drive / queue
    versionsChanged = Signal()
    selectionChanged = Signal()   # the selection being edited
    message = Signal(str, str)    # kind, text (QML shows a toast)

    def __init__(self, catalog, session=None, downloads=None, profiles=None,
                 latest: Optional[Callable] = None, all_versions: Optional[Callable] = None,
                 parent=None):
        super().__init__(parent)
        self.catalog = catalog
        self.session = session
        self.downloads = downloads
        self.profiles = profiles
        self._latest = latest or fetch_latest
        self._all_versions = all_versions or fetch_all_versions
        db = catalog.db
        self._distros = [d for d in db.get("distros", []) if "id" in d]
        self._by_id = {d["id"]: d for d in self._distros}
        # families: one card per system, its desktops chosen after "+ Ajouter"
        self._families = {f["id"]: f for f in db.get("families", []) if f.get("id")}
        self._needs = [n for n in db.get("needs", []) if n.get("items")]
        self._selections = [s for s in db.get("selections", []) if s.get("items")]
        self._need = self._needs[0]["id"] if self._needs else ""
        self._query = ""
        self._category = ""          # catalogue filter ("" = all)
        self._arch = "amd64"
        self._fetching: dict[str, bool] = {}   # distro id -> latest version being fetched
        self._suggestions = DistroListModel(self)
        self._results = DistroListModel(self)
        self._catalog_model = DistroListModel(self)
        self._versions = VersionListModel(self)
        self._versions_for = ""
        self._versions_state = "idle"     # idle | loading | done
        self._versions_replaces = ""
        self._version_infos: list = []
        self._active = False                   # the page is shown: versions may be asked
        self._latest_info: dict = {}           # distro id -> VersionInfo (None: unavailable)
        self._latest_loading: set = set()
        self._all_cache: dict = {}             # distro id -> every published version
        self._all_loading: set = set()
        self._all_waiting: dict = {}           # distro id -> callbacks waiting for that list
        self._sel_id = ""                      # selection being edited
        self._sel: list = []                   # [{distroId, include, rule, version}]
        self._sel_model = SelectionItemModel(self)
        self._pinned_info: dict = {}           # distro id -> VersionInfo picked in the browser
        self._pick_for = ""                    # system whose precise version is being picked
        self._pick_target = "selection"        # "selection" (row being edited) | "profile" (current profile)
        if session is not None:
            session.resultsChanged.connect(self.refresh)
            session.changed.connect(self._on_session_changed)
        if downloads is not None:
            downloads.changed.connect(self.refresh)
        catalog.logosChanged.connect(self.refresh)
        self.refresh()

    # -- rows ------------------------------------------------------------------------------
    def _on_drive(self) -> set:
        if self.session is None:
            return set()
        return {r["distroId"] for r in self.session.model.rows() if r["distroId"]}

    def _states(self) -> dict:
        """distro id -> download state for the current drive."""
        out = {did: "fetching" for did in self._fetching}
        if self.downloads is not None:
            drive_id = getattr(self.session, "_drive_id", "")
            for r in self.downloads.model.rows():
                if r["distroId"] and r["state"] in ACTIVE + ("done",) and r["driveId"] == drive_id \
                        and not r["replaces"]:
                    out.setdefault(r["distroId"], "done" if r["state"] == "done" else "queued")
        return out

    def _manual(self, cfg: dict) -> bool:
        return is_manual(cfg)

    def _size(self, cfg: dict, info=None) -> float:
        size = parse_size_hint(info.size_hint) if info is not None and info.size_hint else 0
        return float(size or cfg.get("approx_size_mb", 0) * MB)

    def _version_state(self, distro_id: str) -> str:
        if distro_id in self._latest_loading:
            return "loading"
        if distro_id in self._latest_info and self._latest_info[distro_id] is None:
            return "none"
        return ""

    # -- families (one card per system, the desktop picked after "+ Ajouter") ------------
    def _editions_of(self, cfg: dict) -> list:
        """The catalogue entries of cfg's family, same architecture, in
        catalogue order ([cfg] for a system without editions)."""
        fid = cfg.get("family")
        if not fid or fid not in self._families:
            return [cfg]
        arch = cfg.get("checker_arch", "amd64")
        return [d for d in self._distros
                if d.get("family") == fid and d.get("checker_arch", "amd64") == arch] or [cfg]

    def _representative(self, cfg: dict) -> dict:
        """The entry a family's card stands for: the family's default edition."""
        fam = self._families.get(cfg.get("family") or "")
        if fam is None:
            return cfg
        default = self._by_id.get(fam.get("default", ""))
        if default is None or default.get("checker_arch", "amd64") != cfg.get("checker_arch", "amd64"):
            return cfg
        return default

    def _one_per_family(self, cfgs, keep_given: bool = False) -> list:
        """One entry per family, at the place of its first member. The card
        stands for the family's default edition, or (keep_given: the needs'
        suggestions) for the edition the list names."""
        out, seen = [], set()
        for cfg in cfgs:
            fid = cfg.get("family")
            if fid and fid in self._families:
                key = (fid, cfg.get("checker_arch", "amd64"))
                if key in seen:
                    continue
                seen.add(key)
                cfg = cfg if keep_given else self._representative(cfg)
            out.append(cfg)
        return out

    def _row(self, cfg: dict, on_drive: set, states: dict) -> dict:
        summary = cfg.get("summary") or {}
        info = self._latest_info.get(cfg["id"])
        editions = self._editions_of(cfg)
        fam = self._families.get(cfg.get("family") or "") if len(editions) > 1 else None
        eds = []
        if fam is not None:
            for d in editions:
                label = d.get("edition") or {}
                eds.append({"distroId": d["id"], "labelFr": label.get("fr", d.get("name", d["id"])),
                            "labelEn": label.get("en", label.get("fr", d.get("name", d["id"]))),
                            "onDrive": d["id"] in on_drive, "addState": states.get(d["id"], ""),
                            "isDefault": d["id"] == cfg["id"]})
        return {
            "distroId": cfg["id"],
            "name": fam.get("name", cfg.get("name", cfg["id"])) if fam else cfg.get("name", cfg["id"]),
            "summaryFr": summary.get("fr", ""), "summaryEn": summary.get("en", summary.get("fr", "")),
            "level": cfg.get("level", ""), "category": cfg.get("category", ""),
            "arch": cfg.get("checker_arch", "amd64"),
            "sizeBytes": self._size(cfg, info),
            "logo": self.catalog.logo_url(cfg["id"]), "color": self.catalog.color(cfg["id"]),
            "onDrive": cfg["id"] in on_drive, "addState": states.get(cfg["id"], ""),
            "manual": self._manual(cfg),
            "homepage": cfg.get("homepage", ""),
            "version": (info.version or "") if info is not None else "",
            "versionState": self._version_state(cfg["id"]),
            "editions": eds,
        }

    @Slot(str, result="QVariantMap")
    def detailsOf(self, distro_id):
        """Everything the detail window of a catalogue card shows: the whole
        description, its editions (desktops), the ISOs of this system already
        on the drive. The published versions come from loadVersions()."""
        cfg = self._by_id.get(distro_id)
        if cfg is None:
            return {}
        on_drive = self._on_drive()
        row = self._row(cfg, on_drive, self._states())
        editions = self._editions_of(cfg)
        ids = {d["id"] for d in editions} | {cfg["id"]}
        installed = []
        if self.session is not None:
            for r in self.session.model.rows():
                if r["distroId"] in ids:
                    installed.append({
                        "distroId": r["distroId"], "name": r["name"], "filename": r["filename"],
                        "folder": r.get("folder", ""), "version": r["localVersion"],
                        "latestVersion": r["latestVersion"], "status": r["status"],
                        "sizeBytes": r["sizeBytes"], "integrity": r["integrity"],
                        "integrityBasis": r["integrityBasis"]})
        info = self._latest_info.get(cfg["id"])
        edition = cfg.get("edition") or {}
        row.update({
            "editionFr": edition.get("fr", ""), "editionEn": edition.get("en", edition.get("fr", "")),
            "familyName": row["name"], "installed": installed,
            "needs": list(cfg.get("needs") or []),
            "latestVersion": (info.version or "") if info is not None else "",
            "manualVerifyUrl": cfg.get("homepage", "") if self._manual(cfg) else "",
        })
        return row

    @Slot()
    def refresh(self):
        need = next((n for n in self._needs if n["id"] == self._need), None)
        ids = need["items"] if need else []
        if self._query.strip():
            found = self._one_per_family(d for d in self._distros if matches(d, self._query))
            found.sort(key=lambda d: (not self._card_name(d).lower().startswith(self._query.lower().strip()),
                                      self._card_name(d).lower()))
        else:
            found = []
        if self._active:      # before building the rows: they show "loading" at once
            self._want_latest(ids + [d["id"] for d in found[:PREFETCH]])
        on_drive, states = self._on_drive(), self._states()
        self._set(self._suggestions, [self._row(d, on_drive, states) for d in self._one_per_family(
            [self._by_id[i] for i in ids if i in self._by_id], keep_given=True)])
        self._set(self._results, [self._row(d, on_drive, states) for d in found[:40]])
        cat = self._one_per_family(
            d for d in self._distros
            if (not self._category or d.get("category") == self._category)
            and d.get("checker_arch", "amd64") == self._arch)
        cat.sort(key=lambda d: self._card_name(d).lower())
        self._set(self._catalog_model, [self._row(d, on_drive, states) for d in cat])
        if self._sel_id:
            self._fill_selection()
        self.changed.emit()

    def _card_name(self, cfg: dict) -> str:
        fam = self._families.get(cfg.get("family") or "")
        if fam is not None and len(self._editions_of(cfg)) > 1:
            return fam.get("name", cfg.get("name", cfg["id"]))
        return cfg.get("name", cfg["id"])

    @staticmethod
    def _set(model, rows):
        if rows != model.rows():
            if len(rows) == model.rowCount() and \
                    [r["distroId"] for r in rows] == [r["distroId"] for r in model.rows()]:
                for i, row in enumerate(rows):
                    if row != model.row(i):
                        model.update_row(i, **row)
            else:
                model.reset(rows)

    def _on_session_changed(self):
        self.changed.emit()   # hasDrive

    # -- versions, asked once per session ---------------------------------------------------
    def _want_latest(self, ids):
        """Asks the latest version of these systems (not yet known) in the background."""
        for distro_id in dict.fromkeys(ids):
            cfg = self._by_id.get(distro_id)
            if cfg is None or self._manual(cfg) or distro_id in self._latest_info \
                    or distro_id in self._latest_loading or distro_id in self._fetching:
                continue
            self._latest_loading.add(distro_id)

            def done(info, distro_id=distro_id):
                self._latest_loading.discard(distro_id)
                self._latest_info[distro_id] = info if info is not None and info.download_url else None
                self.refresh()

            run_task(lambda _ctx, cfg=cfg: self._latest(cfg), on_done=done,
                     on_failed=lambda _m, distro_id=distro_id: done(None, distro_id))

    def _with_versions(self, distro_id, then=None):
        """Every published version of a system (cached), then then(list)."""
        cfg = self._by_id.get(distro_id)
        if cfg is None:
            if then:
                then([])
            return
        if distro_id in self._all_cache:
            if then:
                then(self._all_cache[distro_id])
            return
        waiting = self._all_waiting
        waiting.setdefault(distro_id, [])
        if then:
            waiting[distro_id].append(then)
        if distro_id in self._all_loading:
            return
        self._all_loading.add(distro_id)

        def done(infos):
            self._all_loading.discard(distro_id)
            infos = [i for i in infos or [] if i.download_url]
            if infos:
                self._all_cache[distro_id] = infos
            for cb in waiting.pop(distro_id, []):
                cb(infos)
            if self._sel_id:
                self._fill_selection()

        run_task(lambda _ctx: self._all_versions(cfg), on_done=done, on_failed=lambda _m: done([]))

    def _get_active(self):
        return self._active

    def _set_active(self, value):
        if bool(value) != self._active:
            self._active = bool(value)
            if self._active:
                self.refresh()

    active = Property(bool, _get_active, _set_active, notify=changed)

    # -- adding ------------------------------------------------------------------------------
    def _drive(self):
        return getattr(self.session, "_drive", None) if self.session is not None else None

    @Slot(str)
    def add(self, distro_id):
        cfg = self._by_id.get(distro_id)
        if cfg is None or distro_id in self._fetching:
            return
        if is_manual(cfg):
            self.openHomepage(distro_id)
            return
        if self._drive() is None:
            self.message.emit("error", "nodrive")
            return
        known = self._latest_info.get(distro_id)
        if known is not None:            # version already shown on the card
            self._enqueue(cfg, known)
            self.refresh()
            return
        self._fetching[distro_id] = True
        self.refresh()

        def done(info):
            self._fetching.pop(distro_id, None)
            if info is None or not info.download_url:
                self.message.emit("error", "unavailable:" + cfg.get("name", distro_id))
            else:
                self._latest_info[distro_id] = info
                self._enqueue(cfg, info)
            self.refresh()

        def failed(_msg):
            self._fetching.pop(distro_id, None)
            self.message.emit("error", "unavailable:" + cfg.get("name", distro_id))
            self.refresh()

        run_task(lambda _ctx: self._latest(cfg), on_done=done, on_failed=failed)

    def _enqueue(self, cfg: dict, info, replaces: str = "", old_version: str = "") -> bool:
        drive = self._drive()
        if drive is None or self.downloads is None:
            return False
        entries = getattr(self.session, "_entries", [])
        folder = suggest_dest_folder(drive.mount_point, cfg, entries)
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            folder = drive.mount_point
        dest = get_download_path(folder, info.filename)
        plain = os.path.join(folder, info.filename)
        if os.path.exists(plain + ".part") and not os.path.exists(plain):
            dest = plain    # resume a previous attempt
        ctype = (info.checksum_type or "sha256").lower()
        after = self.session._after_download_step(cfg["id"]) if self.session is not None else None
        self.downloads.enqueue(
            "%s %s" % (cfg.get("name", cfg["id"]), info.version), info.download_url, dest,
            distro_id=cfg["id"], logo=self.catalog.logo_url(cfg["id"]),
            total=float(parse_size_hint(info.size_hint) or cfg.get("approx_size_mb", 0) * MB),
            checksum=info.checksum if info.checksum and ctype in SUPPORTED_CHECKSUMS else "",
            checksum_type=ctype, replaces=replaces, old_version=old_version,
            drive_id=getattr(self.session, "_drive_id", ""), after=after,
        )
        return True

    @Slot(str)
    def addSelection(self, selection_id):
        sel = next((s for s in self._selections if s["id"] == selection_id), None)
        if sel is None:
            return
        on_drive, states = self._on_drive(), self._states()
        for distro_id in sel["items"]:
            if distro_id not in on_drive and distro_id not in states:
                self.add(distro_id)

    @Slot(str, result=str)
    def profileFromSelection(self, selection_id):
        """Creates a profile with the selection's systems; returns its id."""
        sel = next((s for s in self._selections if s["id"] == selection_id), None)
        if sel is None or self.profiles is None:
            return ""
        return self.profiles.create(sel["label"].get("fr", selection_id), sel["items"])

    @Slot(str)
    def openHomepage(self, distro_id):
        url = (self._by_id.get(distro_id) or {}).get("homepage", "")
        if url.startswith(("https://", "http://")):
            QDesktopServices.openUrl(QUrl(url))

    # -- version browser ------------------------------------------------------------------
    @Slot(str, str)
    def loadVersions(self, distro_id, replaces=""):
        cfg = self._by_id.get(distro_id)
        if cfg is None:
            return
        self._versions_for, self._versions_replaces = distro_id, replaces or ""
        self._pick_for = ""
        self._versions_state = "loading"
        self._version_infos = []
        self._versions.reset([])
        self.versionsChanged.emit()

        def done(infos):
            if distro_id != self._versions_for:
                return
            self._version_infos = list(infos or [])
            self._fill_versions()
            self._versions_state = "done"
            self.versionsChanged.emit()

        self._with_versions(distro_id, done)

    def _fill_versions(self):
        local = set()
        if self.session is not None:
            local = {r["localVersion"] for r in self.session.model.rows()
                     if r["distroId"] == self._versions_for}
        rows = []
        for i, v in enumerate(self._version_infos):
            rows.append({
                "version": v.version or "", "label": v.variant_label or "",
                "filename": v.filename or "", "stable": bool(getattr(v, "stable", True)),
                "sizeBytes": float(parse_size_hint(v.size_hint)), "arch": v.arch or "amd64",
                "isLatest": i == 0, "onDrive": (v.version or "") in local, "state": "",
            })
        self._versions.reset(rows)

    @Slot(str)
    @Slot(str, str)
    def pickVersionFor(self, distro_id, target="selection"):
        """Opens the version browser to choose a precise version: for a row of
        the selection being edited, or for an ISO of the current profile."""
        self.loadVersions(distro_id, "")
        self._pick_for = distro_id
        self._pick_target = target if target in ("selection", "profile") else "selection"

    @Slot(int)
    def pickVersion(self, index):
        """The version chosen in the browser becomes the version (pinned) of
        the selection row, or of the profile's ISO."""
        if not self._pick_for or not 0 <= index < len(self._version_infos):
            return
        info = self._version_infos[index]
        version = info.version or ""
        if self._pick_target == "profile":
            if self.profiles is not None and version:
                self.profiles.setRule(self._pick_for, "pinned", version)
        else:
            self._pinned_info[self._pick_for] = info
            self._set_sel(self._pick_for, rule="pinned", version=version)
        self._pick_for = ""

    @Slot(int)
    def addVersion(self, index):
        if not 0 <= index < len(self._version_infos):
            return
        cfg = self._by_id.get(self._versions_for)
        info = self._version_infos[index]
        if cfg is None or not info.download_url:
            return
        old = ""
        if self._versions_replaces and self.session is not None:
            row = next((r for r in self.session.model.rows() if r["path"] == self._versions_replaces), None)
            old = row["localVersion"] if row else ""
        if self._enqueue(cfg, info, replaces=self._versions_replaces, old_version=old):
            self._versions.update_row(index, state="queued")

    # -- selection editor ----------------------------------------------------------------------
    def _selection(self, selection_id):
        return next((s for s in self._selections if s["id"] == selection_id), None)

    @Slot(str)
    def openSelection(self, selection_id):
        """Starts editing a selection: every system it lists, its latest version,
        ticked unless it is already on the drive."""
        sel = self._selection(selection_id)
        if sel is None:
            return
        on_drive = self._on_drive()
        self._sel_id = selection_id
        self._sel = [{"distroId": d, "include": d not in on_drive, "rule": "latest", "version": ""}
                     for d in sel["items"] if d in self._by_id]
        self._want_latest([it["distroId"] for it in self._sel])
        for it in self._sel:
            if core_profiles.supports_lts(it["distroId"]) and not self._manual(self._by_id[it["distroId"]]):
                self._with_versions(it["distroId"])
        self._fill_selection()

    @Slot()
    def closeSelection(self):
        self._sel_id = ""
        self._sel = []
        self._sel_model.reset([])
        self.selectionChanged.emit()

    def _lts_of(self, distro_id):
        infos = self._all_cache.get(distro_id) or []
        return core_profiles.newest_lts(distro_id, [i.version for i in infos
                                                    if i.version and getattr(i, "stable", True)])

    def _sel_info(self, it):
        """The VersionInfo this row would download, when already known."""
        d, rule = it["distroId"], it["rule"]
        if rule == "latest":
            return self._latest_info.get(d)
        target = it["version"] if rule == "pinned" else self._lts_of(d)
        if rule == "pinned" and self._pinned_info.get(d) is not None \
                and self._pinned_info[d].version == target:
            return self._pinned_info[d]
        return next((i for i in self._all_cache.get(d) or [] if i.version == target), None) if target else None

    def _fill_selection(self):
        on_drive, states = self._on_drive(), self._states()
        local = {}
        if self.session is not None:
            for r in self.session.model.rows():
                if r["distroId"] and r["localVersion"]:
                    local.setdefault(r["distroId"], r["localVersion"])
        rows = []
        for it in self._sel:
            d = it["distroId"]
            cfg = self._by_id[d]
            latest = self._latest_info.get(d)
            rows.append({
                "distroId": d, "name": cfg.get("name", d), "logo": self.catalog.logo_url(d),
                "tint": self.catalog.color(d), "include": it["include"], "rule": it["rule"],
                "version": it["version"],
                "latestVersion": (latest.version or "") if latest is not None else "",
                "ltsVersion": self._lts_of(d) or "",
                "supportsLts": core_profiles.supports_lts(d) and not self._manual(cfg),
                "onDrive": d in on_drive, "localVersion": local.get(d, ""),
                "sizeBytes": self._size(cfg, self._sel_info(it)),
                "manual": self._manual(cfg),
                "loading": d in self._latest_loading or d in self._all_loading,
                "addState": states.get(d, ""),
            })
        if [r["distroId"] for r in rows] == [r["distroId"] for r in self._sel_model.rows()]:
            for i, row in enumerate(rows):
                if row != self._sel_model.row(i):
                    self._sel_model.update_row(i, **row)
        else:
            self._sel_model.reset(rows)
        self.selectionChanged.emit()

    def _set_sel(self, distro_id, **values):
        for it in self._sel:
            if it["distroId"] == distro_id:
                it.update(values)
                if it["rule"] == "lts":
                    self._with_versions(distro_id)
                self._fill_selection()
                return

    @Slot(str, bool)
    def setSelectionInclude(self, distro_id, include):
        self._set_sel(distro_id, include=bool(include))

    @Slot(str, str)
    def setSelectionRule(self, distro_id, rule):
        """"latest" or "lts" ("pinned" comes from pickVersion)."""
        if rule in ("latest", "lts"):
            self._set_sel(distro_id, rule=rule, version="", include=True)

    @Slot()
    def addSelectionItems(self):
        """Queues the ticked systems, each in its chosen version."""
        if self._drive() is None:
            self.message.emit("error", "nodrive")
            return
        states = self._states()
        for it in [dict(x) for x in self._sel if x["include"]]:
            d = it["distroId"]
            cfg = self._by_id[d]
            if self._manual(cfg) or states.get(d) in ("queued", "fetching"):
                continue
            if it["rule"] == "latest":
                self.add(d)
                continue
            info = self._sel_info(it)
            if info is not None:
                self._enqueue(cfg, info)
                continue
            self._fetching[d] = True

            def resolved(_infos, it=it, cfg=cfg):
                self._fetching.pop(it["distroId"], None)
                info = self._sel_info(it)
                if info is None:
                    self.message.emit("error", "unavailable:" + cfg.get("name", it["distroId"]))
                else:
                    self._enqueue(cfg, info)
                self.refresh()

            self._with_versions(d, resolved)
        self.refresh()

    @Slot(result=str)
    def profileFromEditedSelection(self):
        """A profile with the ticked systems and their version rules; returns its id."""
        sel = self._selection(self._sel_id)
        if sel is None or self.profiles is None:
            return ""
        items = [(it["distroId"], it["rule"], it["version"] or None) for it in self._sel if it["include"]]
        return self.profiles.create_items(sel["label"].get("fr", self._sel_id), items)

    def _get_sel_model(self):
        return self._sel_model

    selectionItems = Property(QObject, _get_sel_model, constant=True)

    def _get_edited(self):
        sel = self._selection(self._sel_id)
        if sel is None:
            return {}
        rows = self._sel_model.rows()
        chosen = [r for r in rows if r["include"]]
        addable = [r for r in chosen if not r["manual"] and r["addState"] not in ("queued", "fetching")]
        return {
            "id": sel["id"], "icon": sel.get("icon", "layers"),
            "labelFr": sel["label"]["fr"], "labelEn": sel["label"].get("en", sel["label"]["fr"]),
            "count": len(chosen), "sizeBytes": float(sum(r["sizeBytes"] for r in chosen)),
            "addable": len(addable), "addBytes": float(sum(r["sizeBytes"] for r in addable)),
            "manual": sum(1 for r in chosen if r["manual"]),
        }

    editedSelection = Property("QVariantMap", _get_edited, notify=selectionChanged)

    # -- QML properties --------------------------------------------------------------------
    def _get_needs(self):
        return [{"id": n["id"], "icon": n.get("icon", "plus"), "labelFr": n["label"]["fr"],
                 "labelEn": n["label"].get("en", n["label"]["fr"]), "subFr": n["sub"]["fr"],
                 "subEn": n["sub"].get("en", n["sub"]["fr"])} for n in self._needs]

    needs = Property("QVariantList", _get_needs, constant=True)

    def _get_selections(self):
        on_drive = self._on_drive()
        out = []
        for s in self._selections:
            items = [self._by_id[i] for i in s["items"] if i in self._by_id]
            out.append({
                "id": s["id"], "icon": s.get("icon", "layers"),
                "labelFr": s["label"]["fr"], "labelEn": s["label"].get("en", s["label"]["fr"]),
                "names": ", ".join(d.get("name", d["id"]) for d in items),
                "count": len(items),
                "sizeBytes": float(sum(d.get("approx_size_mb", 0) for d in items) * MB),
                "missing": sum(1 for d in items if d["id"] not in on_drive),
            })
        return out

    selections = Property("QVariantList", _get_selections, notify=changed)

    def _get_need(self):
        return self._need

    def _set_need(self, value):
        if value != self._need and any(n["id"] == value for n in self._needs):
            self._need = value
            self.refresh()

    need = Property(str, _get_need, _set_need, notify=changed)

    def _get_query(self):
        return self._query

    def _set_query(self, value):
        if value != self._query:
            self._query = value or ""
            self.refresh()

    query = Property(str, _get_query, _set_query, notify=changed)

    def _get_category(self):
        return self._category

    def _set_category(self, value):
        if value != self._category and (value == "" or value in CATEGORIES):
            self._category = value
            self.refresh()

    category = Property(str, _get_category, _set_category, notify=changed)

    def _get_arch(self):
        return self._arch

    def _set_arch(self, value):
        if value != self._arch and value in ("amd64", "arm64"):
            self._arch = value
            self.refresh()

    arch = Property(str, _get_arch, _set_arch, notify=changed)

    def _get_count(self):
        """Systems in the catalogue, a system's desktops counting once."""
        return len(self._one_per_family(self._distros))

    distroCount = Property(int, _get_count, constant=True)

    def _get_has_drive(self):
        return self._drive() is not None

    hasDrive = Property(bool, _get_has_drive, notify=changed)

    def _get_suggestions(self):
        return self._suggestions

    suggestions = Property(QObject, _get_suggestions, constant=True)

    def _get_results(self):
        return self._results

    results = Property(QObject, _get_results, constant=True)

    def _get_catalog(self):
        return self._catalog_model

    catalogModel = Property(QObject, _get_catalog, constant=True)

    def _get_versions(self):
        return self._versions

    versions = Property(QObject, _get_versions, constant=True)

    def _get_versions_state(self):
        return self._versions_state

    versionsState = Property(str, _get_versions_state, notify=versionsChanged)

    def _get_versions_name(self):
        return (self._by_id.get(self._versions_for) or {}).get("name", "")

    versionsName = Property(str, _get_versions_name, notify=versionsChanged)
