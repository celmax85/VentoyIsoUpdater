"""
Ctrl K palette (V2-Moments "Recherche partout"): ISOs on the drive,
systems to add, profiles, drives, actions and settings, in one list.

`results` is grouped by section; `activate(i)` does what the result says.
What only the interface can do (change page, open a window) comes back as
a command string that Main.qml carries out:
  "page:<name>", "page:customize-app", "create", "rename", "downloads",
  "shortcuts", "about", or "" when everything was done here.
"""

from typing import Callable, Optional

from PySide6.QtCore import Property, QObject, Signal, Slot

from core.version_checker import MANUAL_CHECKERS
from gui_qt.bridge.addisos import fold, matches
from gui_qt.i18n import translate_text

MB = 1024 ** 2
SECTIONS = ("iso", "add", "profile", "drive", "action", "setting")
LIMITS = {"iso": 5, "add": 5, "profile": 3, "drive": 3, "action": 6, "setting": 5}
CATEGORIES = {"linux": "Linux", "windows": "Windows", "tools": "Outils", "server": "Serveur",
              "security": "Sécurité", "gaming": "Jeux", "bsd": "BSD"}


def tr(text: str, lang: str) -> str:
    return translate_text(text, lang)


def _hit(query: str, *texts) -> bool:
    """Every word of the query is found; a word shorter than 3 letters must
    start a word ("p" finds Pop!_OS, not Ubuntu Desktop)."""
    import re
    hay = fold(" ".join(t for t in texts if t))
    words = re.split(r"[^0-9a-z]+", hay)
    for q in fold(query).split():
        if len(q) < 3:
            if not any(w.startswith(q) for w in words):
                return False
        elif q not in hay:
            return False
    return True


class Search(QObject):
    changed = Signal()

    def __init__(self, settings=None, session=None, drives=None, catalog=None, add_isos=None,
                 profiles=None, downloads=None, language: Optional[Callable[[], str]] = None, parent=None):
        super().__init__(parent)
        self.settings, self.session, self.drives = settings, session, drives
        self.catalog, self.add_isos, self.profiles, self.downloads = catalog, add_isos, profiles, downloads
        self._lang = language or (lambda: getattr(settings, "language", "fr") if settings is not None else "fr")
        self._query = ""
        self._results: list = []
        self._actions: list = []     # callables, same order as _results

    # -- data -----------------------------------------------------------------------------------
    def _t(self, text):
        return tr(text, self._lang())

    def _iso_rows(self, q):
        if self.session is None:
            return []
        out = []
        for i, r in enumerate(self.session.model.rows()):
            if q and not _hit(q, r["name"], r["filename"], r["distroId"].replace("_", " "), r["folder"]):
                continue
            if not q and r["status"] != "outdated":
                continue
            badge, kind = "", ""
            if r["status"] == "outdated":
                badge, kind = self._t("Mise à jour dispo"), "warn"
            sub = r["localVersion"] or r["filename"]
            out.append(({"section": "iso", "title": r["name"] or r["filename"], "subtitle": sub,
                         "logo": r["logo"], "tint": r["color"], "icon": "", "shortcut": "",
                         "badge": badge, "badgeKind": kind, "sizeBytes": float(r["sizeBytes"])},
                        lambda i=i: self._open_iso(i)))
        return out

    def _open_iso(self, index):
        self.session.select(index)
        return "page:drive"

    def _add_rows(self, q):
        if not q or self.catalog is None:
            return []
        on_drive = set()
        if self.session is not None:
            on_drive = {r["distroId"] for r in self.session.model.rows() if r["distroId"]}
        distros = [d for d in self.catalog.db.get("distros", []) if "id" in d and d["id"] not in on_drive]
        found = [d for d in distros if (matches(d, q) if len(q) >= 3 else
                 _hit(q, d.get("name", ""), d.get("id", "").replace("_", " "), d.get("category", "")))]
        found.sort(key=lambda d: (not fold(d.get("name", "")).startswith(fold(q).strip()), d.get("name", "").lower()))
        out = []
        for d in found:
            cat = self._t(CATEGORIES.get(d.get("category", ""), "")) if d.get("category") in CATEGORIES else ""
            manual = d.get("checker") in MANUAL_CHECKERS
            out.append(({"section": "add", "title": d.get("name", d["id"]), "subtitle": cat,
                         "logo": self.catalog.logo_url(d["id"]), "tint": self.catalog.color(d["id"]),
                         "icon": "", "shortcut": "", "badge": "", "badgeKind": "manual" if manual else "add",
                         "sizeBytes": float(d.get("approx_size_mb", 0) * MB)},
                        lambda d=d: self._add(d["id"])))
        return out

    def _add(self, distro_id):
        if self.add_isos is not None:
            self.add_isos.add(distro_id)
        return ""

    def _profile_rows(self, q):
        if self.profiles is None or not q:
            return []
        out = []
        for r in self.profiles.model.rows():
            if _hit(q, r["name"], self._t("Profils")):
                n = r["total"]
                out.append(({"section": "profile", "title": r["name"],
                             "subtitle": self._t("1 ISO") if n == 1 else self._t("%1 ISO").replace("%1", str(n)),
                             "logo": "", "tint": "", "icon": "profiles", "shortcut": "", "badge": "",
                             "badgeKind": "", "sizeBytes": 0.0},
                            lambda pid=r["profileId"]: self._open_profile(pid)))
        return out

    def _open_profile(self, pid):
        self.profiles.select(pid)
        return "page:profiles"

    def _drive_rows(self, q):
        if self.drives is None or not q:
            return []
        out = []
        for i, r in enumerate(self.drives.model.rows()):
            if _hit(q, r.get("name", ""), r.get("brand", ""), r.get("label", ""), self._t("Clé")):
                # the title is built by QML (Fmt.driveName) from name / brand / nominalGb
                out.append(({"section": "drive", "title": r.get("name", ""), "brand": r.get("brand", ""),
                             "nominalGb": r.get("nominalGb", 0),
                             "subtitle": "Ventoy " + (r.get("ventoyVersion") or ""),
                             "logo": "", "tint": "", "icon": "usb",
                             "shortcut": "Ctrl %d" % (i + 1) if i < 9 else "", "badge": "", "badgeKind": "",
                             "sizeBytes": 0.0},
                            lambda i=i: self._open_drive(i)))
        return out

    def _open_drive(self, index):
        self.drives.select(index)
        return "page:drive"

    # actions: (label, extra keywords, icon, shortcut, run)
    def _action_specs(self):
        s = self.session
        outdated = s is not None and any(r["status"] == "outdated" for r in s.model.rows())
        specs = [
            ("Vérifier les mises à jour", "check refresh", "refresh", "Ctrl R", self._check),
            ("Tout mettre à jour", "update", "download", "", self._update_all) if outdated else None,
            ("Créer une clé Ventoy", "nouvelle installer usb", "usb", "", lambda: "create"),
            ("Ajouter des ISO", "télécharger distribution", "plus", "Ctrl N", lambda: "page:add"),
            ("Ma clé", "iso liste", "usb", "", lambda: "page:drive"),
            ("Personnaliser le menu de démarrage", "thème grub fond", "brush", "", lambda: "page:customize"),
            ("Profils de clé", "liste", "profiles", "", lambda: "page:profiles"),
            ("Voir les téléchargements", "file pause", "download", "", lambda: "downloads"),
            ("Renommer cette clé", "nom", "text", "", lambda: "rename") if self.drives is not None
            and getattr(self.drives, "hasDrive", False) else None,
            ("Rechercher les clés à nouveau", "détecter brancher", "refresh", "F5", self._rescan),
            ("Raccourcis clavier", "clavier aide", "keyboard", "?", lambda: "shortcuts"),
            ("À propos", "version licence github", "info", "", lambda: "about"),
        ]
        return [x for x in specs if x is not None]

    def _check(self):
        if self.session is not None:
            self.session.check()
        return "page:drive"

    def _update_all(self):
        if self.session is not None:
            self.session.updateAll()
        return "page:drive"

    def _rescan(self):
        if self.drives is not None:
            self.drives.rescan()
        return ""

    def _setting_specs(self):
        st = self.settings
        if st is None:
            return []
        app = st.appearance
        specs = []
        for value, label in (("dark", "Thème sombre"), ("light", "Thème clair"), ("system", "Thème du système")):
            specs.append((label, "apparence couleur mode", "moon" if value == "dark" else "sun",
                          app == value, lambda v=value: self._set(st, "appearance", v)))
        for value, label in (("normal", "Texte de taille normale"), ("large", "Texte plus grand"),
                             ("xlarge", "Texte très grand")):
            specs.append((label, "taille police lisibilité", "text", st.textScale == value,
                          lambda v=value: self._set(st, "textScale", v)))
        specs.append(("Couper les animations" if st.animations else "Activer les animations",
                      "mouvement", "pulse", False, lambda: self._set(st, "animations", not st.animations)))
        specs.append(("Passer en anglais (English)" if st.language == "fr" else "Passer en français (Français)",
                      "langue language", "globe", False,
                      lambda: self._set(st, "language", "en" if st.language == "fr" else "fr")))
        specs.append(("Couper les sons" if (st.soundDone or st.soundError) else "Activer les sons",
                      "son bruit", "volume", False, self._toggle_sounds))
        specs.append(("Limiter le débit des téléchargements", "vitesse réseau", "gauge", False,
                      lambda: "page:customize-app"))
        specs.append(("Tous les réglages de l'appli", "préférences options", "wrench", False,
                      lambda: "page:customize-app"))
        return specs

    @staticmethod
    def _set(obj, name, value):
        setattr(obj, name, value)
        return ""

    def _toggle_sounds(self):
        on = not (self.settings.soundDone or self.settings.soundError)
        self.settings.soundDone = on
        self.settings.soundError = on
        return ""

    def _static_rows(self, q):
        out = []
        actions = [(self._t(label), kw, icon, sc, run) for label, kw, icon, sc, run in self._action_specs()]
        if q:
            actions = [a for a in actions if _hit(q, a[0], a[1], self._t(a[0]))]
        else:
            actions = actions[:4]
        for label, _kw, icon, sc, run in actions:
            out.append(({"section": "action", "title": label, "subtitle": "", "logo": "", "tint": "",
                         "icon": icon, "shortcut": sc, "badge": "", "badgeKind": "", "sizeBytes": 0.0}, run))
        if q:
            for label, kw, icon, current, run in self._setting_specs():
                tl = self._t(label)
                if _hit(q, tl, kw, self._t("Réglages")):
                    out.append(({"section": "setting", "title": tl, "subtitle": "", "logo": "", "tint": "",
                                 "icon": icon, "shortcut": "", "badge": self._t("Actif") if current else "",
                                 "badgeKind": "ok" if current else "", "sizeBytes": 0.0}, run))
        return out

    # -- query -------------------------------------------------------------------------------------
    def _rebuild(self):
        q = self._query.strip()
        rows = self._iso_rows(q) + self._add_rows(q) + self._profile_rows(q) + self._drive_rows(q) \
            + self._static_rows(q)
        by_section = {s: [] for s in SECTIONS}
        for row, run in rows:
            if len(by_section[row["section"]]) < LIMITS[row["section"]]:
                by_section[row["section"]].append((row, run))
        ordered = [x for s in SECTIONS for x in by_section[s]]
        self._results = [dict(r, index=i) for i, (r, _run) in enumerate(ordered)]
        self._actions = [run for _r, run in ordered]
        self.changed.emit()

    def _get_query(self):
        return self._query

    def _set_query(self, value):
        if value != self._query:
            self._query = value
            self._rebuild()

    query = Property(str, _get_query, _set_query, notify=changed)

    def _get_results(self):
        return self._results

    results = Property("QVariantList", _get_results, notify=changed)

    @Slot()
    def refresh(self):
        """Called when the palette opens: the drive, profiles… may have changed."""
        self._rebuild()

    @Slot(int, result=str)
    def activate(self, index):
        if not 0 <= index < len(self._actions):
            return ""
        return self._actions[index]() or ""
