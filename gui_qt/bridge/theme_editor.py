"""
"Personnaliser → Menu de démarrage": GRUB theme editor of the current drive.

Changes stay in memory (theme.txt text + new image/font files + ventoy.json
keys) until "Enregistrer sur la clé", which writes them with a .bak of every
replaced file (core.grub_theme.save_theme). The preview is rendered by
core.grub_theme.render() in Qt's image thread (ThemePreviewProvider).
"""

import os
import threading
from typing import Optional

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider

from core import grub_presets
from core import grub_theme as gt
from core.logger import logger
from core.theme_manager import create_default_theme, load_ventoy_json, save_ventoy_json
from gui_qt.bridge.workers import run_task

RESOLUTIONS = ("1920x1080", "1366x768", "1024x768")
PREVIEW_W = 1280


def local_path(url_or_path: str) -> str:
    if url_or_path.startswith("file:"):
        return QUrl(url_or_path).toLocalFile()
    return url_or_path


class ThemeEditor(QObject):
    changed = Signal()          # structure, selection, values, changes count
    previewChanged = Signal()   # the preview must be redrawn
    message = Signal(str, str)  # kind, text key (QML turns it into a sentence)

    def __init__(self, session=None, language=lambda: "fr", parent=None):
        super().__init__(parent)
        self.session = session
        self._lang = language
        self._lock = threading.Lock()
        self._mount = ""
        self._busy = ""
        self._res = RESOLUTIONS[0]
        self._sel_item = 1
        self._current = "menu"
        self._reset_state()
        if session is not None:
            session.changed.connect(self._follow_drive)
            session.resultsChanged.connect(self._items_changed)
        self._follow_drive()

    def _reset_state(self):
        self._theme_rel = ""        # "ventoy/theme/theme.txt" (relative to the drive)
        self._doc = gt.ThemeDoc("")
        self._saved_text = ""
        self._overlay: dict[str, bytes] = {}
        self._json: dict = {}
        self._json_saved: dict = {}
        self._changes: set = set()
        self._rev = getattr(self, "_rev", 0)

    # -- drive / loading ---------------------------------------------------------------
    def _follow_drive(self):
        drive = getattr(self.session, "_drive", None) if self.session is not None else None
        mount = drive.mount_point if drive else ""
        if mount != self._mount:
            self._mount = mount
            self.reload()

    def _json_path(self) -> str:
        return os.path.join(self._mount, "ventoy", "ventoy.json") if self._mount else ""

    def _theme_dir(self) -> str:
        if not self._mount or not self._theme_rel:
            return ""
        return os.path.dirname(os.path.join(self._mount, self._theme_rel))

    @Slot()
    def reload(self):
        with self._lock:
            self._reset_state()
            if self._mount:
                self._json_saved = load_ventoy_json(self._json_path())
                self._json = dict(self._json_saved.get("theme") or {})
                tfile = self._json.get("file", "")
                if isinstance(tfile, list):
                    tfile = tfile[0] if tfile else ""
                path = os.path.join(self._mount, str(tfile).lstrip("/")) if tfile else ""
                if path and os.path.isfile(path):
                    self._theme_rel = os.path.relpath(path, self._mount)
                    try:
                        with open(path, encoding="utf-8", errors="replace") as f:
                            text = f.read()
                    except OSError:
                        text = ""
                    self._doc, self._saved_text = gt.ThemeDoc(text), text
        self._bump()

    def _bump(self):
        self.changed.emit()
        self._redraw()

    def _redraw(self):
        self._rev += 1
        self.previewChanged.emit()

    def _items_changed(self):
        self._redraw()

    # -- preview ------------------------------------------------------------------------
    def _size(self):
        w, h = self._res.split("x")
        return int(w), int(h)

    def _items(self):
        rows = self.session.model.rows() if self.session is not None else []
        menu_class = self._json_saved.get("menu_class", [])
        out = []
        for r in rows[:40]:
            folder = os.path.relpath(os.path.dirname(r["path"]), self._mount) \
                if self._mount and r.get("path") else ""
            cls = gt.menu_class_for(r["filename"], folder, menu_class)
            out.append((r["filename"], "icons/%s.png" % cls))
        if not out:
            sample = ["ubuntu-24.04.3-desktop-amd64.iso", "debian-13.2.0-amd64-netinst.iso",
                      "Fedora-Workstation-Live-x86_64-44-1.7.iso"]
            out = [(n, "icons/vtoyiso.png") for n in sample]
        return out

    def render_image(self) -> QImage:
        """Called from Qt's image thread."""
        with self._lock:
            text, overlay, theme_dir = self._doc.text, dict(self._overlay), self._theme_dir()
            res, sel = self._size(), self._sel_item
            items = self._items()
        W, H = res
        if not theme_dir:
            img = QImage(PREVIEW_W, int(PREVIEW_W * H / W), QImage.Format.Format_RGB32)
            img.fill(0x0c1220)
            return img
        try:
            pil = gt.render(gt.ThemeDoc(text), theme_dir, W, H, items, selected=sel % max(1, len(items)),
                            overlay=overlay, out_w=PREVIEW_W,
                            countdown_text="Démarrage dans 8 s" if self._lang() == "fr" else "Boot in 8 s")
        except Exception as exc:   # a broken theme must never break the page
            logger.warning("Theme preview failed: %s", exc)
            img = QImage(PREVIEW_W, int(PREVIEW_W * H / W), QImage.Format.Format_RGB32)
            img.fill(0x401010)
            return img
        data = pil.tobytes("raw", "RGB")
        return QImage(data, pil.width, pil.height, pil.width * 3, QImage.Format.Format_RGB888).copy()

    def _zones(self):
        W, H = self._size()
        lay = gt.layout(self._doc, W, H, len(self._items()))
        out = []
        for eid in gt.ELEMENT_IDS:
            r = lay.get(eid)
            if r and eid != "background":
                x, y, w, h = r
                out.append({"id": eid, "x": x / W, "y": y / H, "w": max(w, 4) / W, "h": max(h, 4) / H,
                            "label": self._label(gt.element(eid))})
        return out

    # -- elements -----------------------------------------------------------------------
    def _label(self, e) -> str:
        return e["label"][1] if self._lang() == "en" else e["label"][0]

    def _exists(self, path) -> bool:
        rel = os.path.relpath(path, self._theme_dir()).replace(os.sep, "/") if self._theme_dir() else path
        return rel in self._overlay or os.path.isfile(path) or \
            bool(self._theme_dir() and gt.find_file(self._theme_dir(), rel))

    def _icon_classes(self):
        return sorted({os.path.basename(icon)[:-4] for _n, icon in self._items()})

    def _fonts(self):
        fonts = self._json.get("fonts") or []
        return [os.path.join(self._mount, f.lstrip("/")) for f in fonts if isinstance(f, str)]

    def _elements(self):
        out = []
        for e in gt.ELEMENTS:
            status, missing = gt.element_status(self._doc, self._theme_dir(), e["id"], exists=self._exists,
                                                icon_classes=self._icon_classes(), fonts=self._fonts())
            out.append({"id": e["id"], "label": self._label(e), "icon": e["icon"], "status": status,
                        "missing": missing})
        return out

    def _detail(self):
        e = gt.element(self._current)
        en = self._lang() == "en"
        theme_dir = self._theme_dir()
        files = []
        if self._current == "fonts":
            for f in self._json.get("fonts") or []:
                files.append({"name": os.path.basename(f), "short": "", "ok": self._exists(
                    os.path.join(self._mount, f.lstrip("/")))})
        else:
            for name, short in gt.element_files(self._doc, self._current, self._icon_classes()):
                files.append({"name": name, "short": short,
                              "ok": bool(theme_dir) and self._exists(os.path.join(theme_dir, name))})
        props = []
        for key, kind, lfr, len_ in e["props"]:
            value = gt.get_value(self._doc, self._current, key) or ""
            props.append({"key": key, "kind": kind, "label": len_ if en else lfr, "value": value,
                          "hex": gt.color_hex(value, "") if kind == "color" else ""})
        if self._current == "background":
            props.append({"key": "json:gfxmode", "kind": "text",
                          "label": "Resolution (ventoy.json)" if en else "Résolution (ventoy.json)",
                          "value": self._json.get("gfxmode", ""), "hex": ""})
        nine = bool(e.get("nine"))
        # files the theme expects but lacks can be replaced by a plain set;
        # a 9-piece box with no picture at all can get one too (its pattern
        # is then written in theme.txt)
        can_default = bool(theme_dir) and self._current != "fonts" and (
            any(not f["ok"] for f in files) or (nine and not files) or
            (nine and not any(f["ok"] for f in files)))
        return {"id": e["id"], "label": self._label(e), "desc": e["desc"][1 if en else 0], "key": e["key"],
                "icon": e["icon"], "nine": nine, "files": files,
                "okCount": sum(1 for f in files if f["ok"]), "props": props,
                "code": gt.element_code(self._doc, self._current),
                "canDefault": can_default,
                "missing": sum(1 for f in files if not f["ok"]),
                "accepts": "ttf" if self._current == "fonts" else "png"}

    @Slot(str)
    def select(self, eid):
        if eid in gt.ELEMENT_IDS and eid != self._current:
            self._current = eid
            self.changed.emit()

    @Slot(str, str)
    def setValue(self, key, value):
        value = value.strip()
        with self._lock:
            if key.startswith("json:"):
                k = key[5:]
                if value:
                    self._json[k] = value
                else:
                    self._json.pop(k, None)
                self._changes.add(("json", k))
            else:
                if gt.get_value(self._doc, self._current, key) == value:
                    return
                gt.set_value(self._doc, self._current, key, value)
                self._changes.add(("prop", self._current, key))
        self._bump()

    @Slot(int)
    def moveSelection(self, delta):
        n = max(1, len(self._items()))
        self._sel_item = (self._sel_item + delta) % n
        self._redraw()

    # -- files ------------------------------------------------------------------------------
    def _nine_prefix(self) -> Optional[str]:
        e = gt.element(self._current)
        key = e.get("nine")
        if not key:
            return None
        pattern = gt.get_value(self._doc, self._current, key) if e["scope"] != "global" \
            else self._doc.get_global(key)
        if not pattern or "*" not in pattern:
            pattern = gt.DEFAULT_PATTERNS[key]
            with self._lock:
                if e["scope"] == "global":
                    self._doc.set_global(key, pattern)
                else:
                    self._doc.set_prop(self._doc.boot_menu(create=True), key, pattern)
                self._changes.add(("prop", self._current, key))
        return pattern.split("*", 1)[0].rstrip("_")

    @Slot(str, int)
    def sliceImage(self, url, border):
        prefix = self._nine_prefix()
        if prefix is None:
            return
        try:
            with open(local_path(url), "rb") as f:
                pieces = gt.slice_nine(f.read(), prefix, border if border > 0 else None)
        except Exception as exc:
            logger.warning("Slicing failed: %s", exc)
            self.message.emit("error", "image")
            return
        with self._lock:
            self._overlay.update(pieces)
            self._changes.add(("slice", self._current))   # one action, one change
        self._bump()

    @Slot("QVariantList")
    def dropFiles(self, urls):
        """Files dropped on the inspector: renamed and put in place for the
        current element."""
        paths = [local_path(str(u)) for u in urls]
        if self._current == "fonts":
            self._add_fonts([p for p in paths if p.lower().endswith((".ttf", ".otf"))])
            return
        pngs = [p for p in paths if p.lower().endswith(".png")]
        if not pngs:
            self.message.emit("error", "png")
            return
        e = gt.element(self._current)
        added = {}
        if self._current == "background":
            added["background.png"] = pngs[0]
            with self._lock:
                self._doc.set_global("desktop-image", "background.png")
                self._changes.add(("prop", "background", "desktop-image"))
        elif self._current == "icons":
            for p in pngs:
                added["icons/" + os.path.basename(p).lower()] = p
        elif e.get("nine"):
            prefix = self._nine_prefix()
            parts = {}
            for p in pngs:
                stem = os.path.splitext(os.path.basename(p))[0].lower()
                part = stem.rsplit("_", 1)[-1] if "_" in stem else ""
                if part in gt.NINE:
                    parts[part] = p
            if not parts and len(pngs) == 1:
                self.sliceImage(pngs[0], 0)
                return
            for part, p in parts.items():
                added["%s_%s.png" % (prefix, part)] = p
            if added:
                # the pieces of one box count as one change
                with self._lock:
                    for name, src in added.items():
                        try:
                            with open(src, "rb") as f:
                                self._overlay[name] = f.read()
                        except OSError:
                            pass
                    self._changes.add(("pieces", self._current))
                self._bump()
                return
        else:
            self.message.emit("error", "noimage")
            return
        with self._lock:
            for name, src in added.items():
                try:
                    with open(src, "rb") as f:
                        self._overlay[name] = f.read()
                    self._changes.add(("file", name))
                except OSError:
                    pass
        self._bump()

    def _icon_bytes(self, cls: str):
        """A real logo for a menu class: the catalogue's distribution logo
        whose GRUB class it is, resized like Ventoy's own icons."""
        catalog = getattr(self.session, "catalog", None)
        if catalog is None:
            return None
        for d in catalog.db.get("distros", []):
            if d.get("grub_class") == cls:
                path = catalog.logo_path(d.get("id"))
                if path:
                    try:
                        import io
                        from PIL import Image
                        im = Image.open(path).convert("RGBA")
                        im.thumbnail((128, 128))
                        buf = io.BytesIO()
                        im.save(buf, "PNG")
                        return buf.getvalue()
                    except Exception:
                        return None
        return None

    @Slot()
    def installDefaults(self):
        """"Installer un jeu par défaut": plain pictures for every file the
        current element expects and lacks (kept in memory like any change
        until "Enregistrer sur la clé")."""
        if not self._theme_dir() or self._current == "fonts":
            return
        if gt.element(self._current).get("nine"):
            self._nine_prefix()      # writes the default pattern when there is none
        try:
            files = gt.default_files(self._doc, self._current, self._theme_dir(), exists=self._exists,
                                     icon_classes=self._icon_classes(), icon_for=self._icon_bytes,
                                     screen=self._size())
        except Exception as exc:
            logger.warning("Default theme pictures failed: %s", exc)
            self.message.emit("error", "image")
            return
        if not files:
            return
        with self._lock:
            self._overlay.update(files)
            self._changes.add(("defaults", self._current))   # one action, one change
        self._bump()
        self.message.emit("info", "defaults:%d" % len(files))

    def _font_sizes(self):
        specs = [self._doc.get_global("title-font"), self._doc.get_global("terminal-font")]
        for c in self._doc.all_components():
            specs += [c.get("item_font"), c.get("selected_item_font"), c.get("font")]
        return sorted({gt.parse_font(s)[2] for s in specs if s} or {16})

    def _add_fonts(self, ttfs):
        if not ttfs:
            self.message.emit("error", "ttf")
            return
        if not gt.grub_mkfont():
            self.message.emit("error", "mkfont")
            return
        sizes = self._font_sizes()
        theme_rel_dir = os.path.dirname(self._theme_rel).replace(os.sep, "/")
        self._busy = "fonts"
        self.changed.emit()

        def work(_ctx):
            import tempfile
            out = {}
            with tempfile.TemporaryDirectory(prefix="vtoy-pf2-") as tmp:
                for ttf in ttfs:
                    for size in sizes:
                        name = gt.pf2_name(ttf, size)
                        dest = os.path.join(tmp, name)
                        if gt.ttf_to_pf2(ttf, size, dest):
                            with open(dest, "rb") as f:
                                out[name] = f.read()
            return out

        def done(files):
            self._busy = ""
            if not files:
                self.message.emit("error", "mkfont")
            with self._lock:
                fonts = list(self._json.get("fonts") or [])
                for name, data in files.items():
                    self._overlay[name] = data
                    self._changes.add(("file", name))
                    ref = "/%s/%s" % (theme_rel_dir, name)
                    if ref not in fonts:
                        fonts.append(ref)
                if files:
                    self._json["fonts"] = fonts
                    self._changes.add(("json", "fonts"))
            self._bump()

        run_task(work, on_done=done, on_failed=lambda _m: done({}))

    # -- ready-made themes (core/grub_presets.py) ---------------------------------------------
    def _get_presets(self):
        en = self._lang() == "en"
        out = []
        for p in grub_presets.PRESETS + [grub_presets.BLANK]:
            out.append({"id": p["id"], "name": p["name"][1 if en else 0],
                        "desc": p["desc"][1 if en else 0], "blank": p["id"] == "blank"})
        return out

    presets = Property("QVariantList", _get_presets, notify=changed)

    def preset_image(self, pid: str) -> QImage:
        """Thumbnail of a ready-made theme (image://themepreset/<id>), with
        this drive's ISOs when there are some."""
        with self._lock:
            items, theme_dir = self._items()[:8], self._theme_dir()
        try:
            pil = grub_presets.preview(pid, items, out_w=480, theme_dir=theme_dir)
        except Exception as exc:
            logger.warning("Preset preview failed: %s", exc)
            img = QImage(480, 270, QImage.Format.Format_RGB32)
            img.fill(0x202020)
            return img
        pil = pil.convert("RGB")
        data = pil.tobytes("raw", "RGB")
        return QImage(data, pil.width, pil.height, pil.width * 3, QImage.Format.Format_RGB888).copy()

    @Slot(str)
    def applyPreset(self, pid):
        """Replaces the theme being edited by a ready-made one (or an empty
        one, "blank"): kept in memory like any change until "Enregistrer sur
        la clé". The drive's icons stay."""
        if not self._mount or self._busy or grub_presets.preset(pid) is None:
            return
        self._busy = "preset"
        self.changed.emit()

        def done(res):
            self._busy = ""
            if not res:
                self.message.emit("error", "preset")
                self.changed.emit()
                return
            text, files = res
            with self._lock:
                if not self._theme_rel:
                    self._theme_rel = os.path.join("ventoy", "theme", "theme.txt")
                    self._json["file"] = "/ventoy/theme/theme.txt"
                    self._changes.add(("json", "file"))
                self._doc = gt.ThemeDoc(text)
                self._overlay = {k: v for k, v in self._overlay.items() if k.startswith("icons/")}
                self._overlay.update(files)
                self._changes.add(("preset", pid))
                self._changes.update(("file", n) for n in files)
            self._bump()
            self.message.emit("info", "preset")

        run_task(lambda _c: grub_presets.build(pid), on_done=done, on_failed=lambda _m: done(None))

    # -- import / export / save -----------------------------------------------------------
    @Slot(str)
    def importZip(self, url):
        try:
            files = gt.read_theme_zip(local_path(url))
        except Exception as exc:
            logger.warning("Theme import failed: %s", exc)
            self.message.emit("error", "zip")
            return
        text = files.pop("theme.txt").decode("utf-8", errors="replace")
        with self._lock:
            if not self._theme_rel:
                self._theme_rel = os.path.join("ventoy", "theme", "theme.txt")
                self._json["file"] = "/ventoy/theme/theme.txt"
                self._changes.add(("json", "file"))
            self._doc = gt.ThemeDoc(text)
            self._overlay.update(files)
            self._changes.add(("import", ""))
            self._changes.update(("file", n) for n in files)
        self._bump()
        self.message.emit("info", "imported")

    @Slot(str)
    def exportZip(self, url):
        path = local_path(url)
        if not path.lower().endswith(".zip"):
            path += ".zip"
        try:
            n = gt.write_theme_zip(self._theme_dir(), path, self._overlay, self._doc.text)
        except Exception as exc:
            logger.warning("Theme export failed: %s", exc)
            self.message.emit("error", "export")
            return
        self.message.emit("info", "exported:%d" % n)

    @Slot()
    def save(self):
        if not self._theme_dir() or self._busy:
            return
        theme_dir, text, files = self._theme_dir(), self._doc.text, dict(self._overlay)
        json_changed = any(c[0] == "json" for c in self._changes)
        data = dict(self._json_saved)
        data["theme"] = dict(self._json)
        json_path = self._json_path()
        self._busy = "saving"
        self.changed.emit()

        def work(_ctx):
            gt.save_theme(theme_dir, text, files)
            if json_changed and not save_ventoy_json(json_path, data):
                raise OSError("ventoy.json")
            return True

        def done(_ok):
            self._busy = ""
            self.reload()
            self.message.emit("info", "saved")

        def failed(msg):
            self._busy = ""
            self.changed.emit()
            self.message.emit("error", "save")

        run_task(work, on_done=done, on_failed=failed)

    @Slot()
    def revert(self):
        self.reload()

    @Slot()
    def createTheme(self):
        """A drive without theme: installs Ventoy's own sample theme."""
        if not self._mount or self._busy:
            return
        mount = self._mount
        self._busy = "creating"
        self.changed.emit()

        def done(res):
            self._busy = ""
            if not res or not res[1]:
                self.message.emit("error", "create")
            self.reload()

        run_task(lambda _c: create_default_theme(mount), on_done=done,
                 on_failed=lambda _m: done(None))

    # -- QML properties -----------------------------------------------------------------------
    hasDrive = Property(bool, lambda self: bool(self._mount), notify=changed)
    hasTheme = Property(bool, lambda self: bool(self._theme_dir()), notify=changed)
    themeDir = Property(str, lambda self: (os.path.dirname(self._theme_rel).replace(os.sep, "/") + "/")
                        if self._theme_rel else "", notify=changed)
    changeCount = Property(int, lambda self: len(self._changes), notify=changed)
    busy = Property(str, lambda self: self._busy, notify=changed)
    current = Property(str, lambda self: self._current, notify=changed)
    elements = Property("QVariantList", lambda self: self._elements(), notify=changed)
    detail = Property("QVariantMap", lambda self: self._detail(), notify=changed)
    zones = Property("QVariantList", lambda self: self._zones(), notify=changed)
    canConvertFonts = Property(bool, lambda self: bool(gt.grub_mkfont()), constant=True)

    def _get_res(self):
        return self._res

    def _set_res(self, value):
        if value in RESOLUTIONS and value != self._res:
            self._res = value
            self.changed.emit()
            self._redraw()

    resolution = Property(str, _get_res, _set_res, notify=changed)
    previewRev = Property(int, lambda self: self._rev, notify=previewChanged)


class PresetPreviewProvider(QQuickImageProvider):
    """image://themepreset/<preset id>[/<anything>]: a ready-made theme's thumbnail."""

    def __init__(self, editor: ThemeEditor):
        super().__init__(QQuickImageProvider.ImageType.Image,
                         QQuickImageProvider.Flag.ForceAsynchronousImageLoading)
        self.editor = editor

    def requestImage(self, ident, size, requested):
        img = self.editor.preset_image(ident.split("/")[0])
        if size is not None:
            size.setWidth(img.width())
            size.setHeight(img.height())
        return img


class ThemePreviewProvider(QQuickImageProvider):
    """image://themepreview/<anything>: the current preview."""

    def __init__(self, editor: ThemeEditor):
        super().__init__(QQuickImageProvider.ImageType.Image,
                         QQuickImageProvider.Flag.ForceAsynchronousImageLoading)
        self.editor = editor

    def requestImage(self, _id, size, requested):
        img = self.editor.render_image()
        if size is not None:
            size.setWidth(img.width())
            size.setHeight(img.height())
        return img
